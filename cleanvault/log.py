"""Konfiguracja logowania.

Stara wersja gubiła wszystkie tracebacki (``except Exception as e: return str(e)``),
przez co błąd typu ``'sources'`` był nie do zdiagnozowania. Tutaj każdy wyjątek
trafia do pliku z pełnym stosem, a użytkownik dostaje czytelny komunikat.
"""

from __future__ import annotations

import contextlib
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import NamedTuple

from .paths import log_dir

_LOG_FORMAT = "%(asctime)s %(levelname)-8s [%(name)s] %(message)s"
_configured = False


class QtLogBridge(logging.Handler):
    """Przekazuje rekordy logu do GUI (panel „Dziennik")."""

    def __init__(self) -> None:
        super().__init__()
        self._sink = None
        self.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%H:%M:%S"))

    def set_sink(self, sink) -> None:
        self._sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        sink = self._sink
        if sink is None:
            return
        # Awaria kanału logowania nie może wywrócić aplikacji ani zapętlić
        # logowania błędu o błędzie logowania.
        with contextlib.suppress(Exception):
            sink(self.format(record), record.levelno)


bridge = QtLogBridge()


def setup(verbose: bool = False) -> Path:
    """Ustawia logowanie do pliku rotowanego i na konsolę. Zwraca ścieżkę pliku."""
    global _configured
    log_file = log_dir() / "cleanvault.log"
    if _configured:
        return log_file

    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)

    file_handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    file_handler.setLevel(logging.DEBUG)
    root.addHandler(file_handler)

    # W zamrożonym EXE (console=False) stdout bywa None — wtedy pomijamy konsolę.
    if sys.stderr is not None:
        # Polska konsola Windows używa cp1252/cp852 — bez tego każdy komunikat
        # ze znakiem diakrytycznym kończy się UnicodeEncodeError wewnątrz logging.
        with contextlib.suppress(AttributeError, ValueError):
            sys.stderr.reconfigure(errors="replace")
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(logging.Formatter(_LOG_FORMAT))
        stream.setLevel(logging.INFO)
        root.addHandler(stream)

    bridge.setLevel(logging.INFO)
    root.addHandler(bridge)

    def _hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logging.getLogger("cleanvault").critical(
            "Nieobsłużony wyjątek", exc_info=(exc_type, exc_value, exc_tb)
        )

    sys.excepthook = _hook
    _configured = True
    logging.getLogger("cleanvault").info("Logowanie uruchomione: %s", log_file)
    return log_file


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"cleanvault.{name}")


_GB = 1024**3


class MemoryState(NamedTuple):
    """Pamięć w GB: program (teraz i szczyt) oraz system (pamięć zadeklarowana i RAM)."""

    program: float
    program_peak: float
    commit_free: float
    commit_total: float
    ram_free: float
    ram_total: float


def memory_state() -> MemoryState | None:
    """Stan pamięci do dziennika przy ``MemoryError``: ile zajmuje program, a ile cały system.

    Przydział pamięci odmawia, gdy w systemie zabraknie pamięci zadeklarowanej (RAM
    i plik stronicowania razem), nawet przy dużej ilości wolnego RAM-u. Kopia z 9.12.2026
    dostała ``MemoryError`` przy pliku 58 KB, a przyczyny nie dało się już ustalić.
    Funkcja nie może sama zawieść, bo woła się ją właśnie przy braku pamięci: poza Windows
    i przy nieudanym odczycie zwraca ``None``.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):  # MEMORYSTATUSEX
            _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                        ("total_phys", ctypes.c_ulonglong), ("avail_phys", ctypes.c_ulonglong),
                        ("total_commit", ctypes.c_ulonglong), ("avail_commit", ctypes.c_ulonglong),
                        ("total_virtual", ctypes.c_ulonglong), ("avail_virtual", ctypes.c_ulonglong),
                        ("avail_extended", ctypes.c_ulonglong)]

        class ProcessCounters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
            _fields_ = [("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD),
                        ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                        ("quota_peak_paged", ctypes.c_size_t), ("quota_paged", ctypes.c_size_t),
                        ("quota_peak_nonpaged", ctypes.c_size_t), ("quota_nonpaged", ctypes.c_size_t),
                        ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t),
                        ("private", ctypes.c_size_t)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
        counters = ProcessCounters(cb=ctypes.sizeof(ProcessCounters))
        if not kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        return MemoryState(
            counters.private / _GB, counters.peak_pagefile / _GB,
            status.avail_commit / _GB, status.total_commit / _GB,
            status.avail_phys / _GB, status.total_phys / _GB,
        )
    except Exception:  # noqa: BLE001 - diagnostyka nie może przerwać obsługi błędu
        return None
