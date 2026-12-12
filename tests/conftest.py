"""Wspólne narzędzia testów."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest


def _bind_af_unix(name: str) -> None:
    """Tworzy w bieżącym katalogu plik gniazda AF_UNIX (Winsock, przez ctypes)."""
    import ctypes
    import socket  # noqa: F401 - import inicjuje Winsock (WSAStartup)

    ws2 = ctypes.WinDLL("ws2_32")
    ws2.socket.restype = ctypes.c_size_t
    ws2.socket.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    ws2.bind.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_int]
    ws2.closesocket.argtypes = [ctypes.c_size_t]

    class SockaddrUn(ctypes.Structure):
        _fields_ = [("sun_family", ctypes.c_ushort), ("sun_path", ctypes.c_char * 108)]

    af_unix, sock_stream = 1, 1
    handle = ws2.socket(af_unix, sock_stream, 0)
    if handle == ctypes.c_size_t(-1).value:
        pytest.skip("Windows bez gniazd AF_UNIX")
    try:
        address = SockaddrUn(af_unix, name.encode("ascii"))
        if ws2.bind(handle, ctypes.byref(address), ctypes.sizeof(address)) != 0:
            pytest.skip("nie udało się utworzyć pliku gniazda AF_UNIX")
    finally:
        ws2.closesocket(handle)


@pytest.fixture()
def af_unix_socket():
    """Funkcja tworząca plik gniazda AF_UNIX: ``af_unix_socket(folder, nazwa) -> ścieżka``.

    Taki plik zostawiają np. narzędzia Darta w ``AppData\\Local\\Dart\\perf``: ``scandir`` widzi
    go jak zwykły plik, a odczyt kończy się błędem „Invalid argument” (Errno 22).
    Ścieżka w adresie gniazda ma najwyżej 108 bajtów, więc gniazdo powstaje pod krótką
    nazwą względną w katalogu docelowym.
    """
    if sys.platform != "win32":
        pytest.skip("gniazda AF_UNIX jako pliki z punktem ponownej analizy są tylko w Windows")

    def make(folder: Path, name: str = "gniazdo.sock") -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        previous = os.getcwd()
        os.chdir(folder)
        try:
            _bind_af_unix(name)
        finally:
            os.chdir(previous)
        path = folder / name
        assert path.exists()
        return path

    return make
