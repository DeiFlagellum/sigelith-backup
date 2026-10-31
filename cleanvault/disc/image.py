"""Obraz płyty: UDF 2.01 z folderu roboczego, przez IMAPI2 wbudowane w Windows.

IMAPI2FS (``MsftFileSystemImage``) buduje obraz bez kopiowania plików
(``StageFiles = False``): czyta je z folderu roboczego dopiero przy zapisie obrazu.
Obraz trafia do pliku ``.iso`` z SHA-256 liczonym po drodze — tę sumę porównuje
sprawdzenie po nagraniu, a plik można zamontować w Windows (:func:`mounted`) i sprawdzić,
zanim płyta trafi do nagrywarki.

Sprawdzone 26.10.2026 na Windows 11:

* UDF 2.01 (``*OSTA UDF Compliant``, NSR03), który Windows montuje jako UDF, a jądro
  Linuksa przez ``mount -t udf``; polskie nazwy i daty plików zostają;
* etykieta wolumenu = etykieta płyty;
* plik większy niż 4 GiB (4,4 GB) wraca bajt w bajt;
* IMAPI2 BEZ OSTRZEŻENIA obcina każdą nazwę dłuższą niż 127 znaków, także łacińską —
  dlatego obraz nie powstaje, gdy w folderze jest dłuższa nazwa (export.py pakuje takie
  pliki do archiwum tar, więc w praktyce to tylko zabezpieczenie).

COM przez comtypes i IDispatch — bez generowania modułów typów, których spakowany
program nie mógłby zapisać. Strumień obrazu czytamy metodą ``Read`` interfejsu
``IStream``: obiekt IMAPI nie odpowiada na ``ISequentialStream``, choć ``IStream``
z niego dziedziczy.
"""

from __future__ import annotations

import atexit
import contextlib
import ctypes
import functools
import hashlib
import os
import shutil
import struct
import sys
import threading
import time
import traceback
import uuid
from collections.abc import Iterator
from ctypes import POINTER, byref, c_ulong, c_void_p
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from ..engine import Reporter
from ..i18n import tr
from ..log import get_logger
from ..paths import long_path
from . import DiscError, layout
from .media import SECTOR

log = get_logger("disc.image")

FS_UDF = 4  # FsiFileSystemUDF
UDF_REVISION = 0x201
_READ_CHUNK = 4 * 1024 * 1024
#: Zapas wolnego miejsca ponad sam obraz — pełny dysk w trakcie zapisu obrazu to stracona praca.
_SPARE = 64 * 1024 * 1024


@dataclass
class DiscImage:
    path: Path
    size: int
    sha256: str

    @property
    def sectors(self) -> int:
        return self.size // SECTOR


def _istream():
    """Definicja ``IStream`` z dwiema pierwszymi metodami — tyle wystarcza do czytania."""
    import comtypes
    from comtypes import GUID, HRESULT, IUnknown

    class IStream(IUnknown):
        _iid_ = GUID("{0000000C-0000-0000-C000-000000000046}")
        _methods_: ClassVar[list] = [
            comtypes.STDMETHOD(HRESULT, "Read", [c_void_p, c_ulong, POINTER(c_ulong)]),
            comtypes.STDMETHOD(HRESULT, "Write", [c_void_p, c_ulong, POINTER(c_ulong)]),
        ]

    return IStream


def prepare() -> None:
    """Wczytuje comtypes w wątku interfejsu — wołać przed pierwszą pracą z płytą w tle.

    Pierwszy import comtypes inicjuje COM w bieżącym wątku i rejestruje w ``atexit``
    ``CoUninitialize``, które przy zamknięciu programu wykona się w wątku głównym.
    W wątku głównym to para z inicjalizacją z importu; z wątku roboczego zdjęłoby COM,
    który w wątku głównym trzyma Qt — program padał wtedy przy każdym zamknięciu
    (0xC0000005 w qwindows.dll; sprawdzone 26.10.2026 przy przeglądzie integracji).
    """
    _comtypes()


def _comtypes():
    first = "comtypes" not in sys.modules
    try:
        import comtypes
    except OSError as exc:  # wątek ma już COM w innym trybie (np. MTA), a comtypes chce STA
        raise DiscError(tr("Windows nie zbudował obrazu płyty: {error}").format(error=exc)) from exc
    if first and threading.current_thread() is not threading.main_thread():
        # zabezpieczenie, gdyby prepare() nie zostało wywołane: sprzątanie comtypes przy
        # wyjściu dotyczyłoby wątku głównego, a COM tego wątku zdejmie com_apartment()
        from comtypes._post_coinit import _shutdown

        atexit.unregister(_shutdown)
    return comtypes


@contextlib.contextmanager
def com_apartment(multithreaded: bool = False) -> Iterator[None]:
    """COM w bieżącym wątku — wątki robocze programu nie mają go zainicjowanego.

    Obiekty COM muszą zniknąć przed wyjściem z bloku, dlatego cała praca z nimi
    dzieje się w funkcjach wywoływanych wewnątrz (ich zmienne lokalne giną przy powrocie).
    ``multithreaded`` — COM wielowątkowy (MTA): zdarzenia postępu nagrywania przychodzą
    wtedy prosto z wątków IMAPI2, bez pompowania komunikatów w wątku zablokowanym w ``Write``.
    """
    comtypes = _comtypes()

    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED if multithreaded else comtypes.COINIT_APARTMENTTHREADED)
    except OSError:  # wątek ma już COM w innym trybie — korzystamy z tego, co jest
        yield
        return
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def build_iso(root: Path, target: Path, label: str, sectors: int, reporter: Reporter) -> DiscImage:
    """Obraz UDF 2.01 zawartości ``root`` w pliku ``target``; ``sectors`` — pojemność płyty."""
    too_long = layout.too_long_names(layout.walk(root))
    if too_long:  # IMAPI2 obciąłby je po cichu
        raise DiscError(tr("Nazwy za długie dla płyty (najwyżej {limit} znaków w jednej nazwie): {files}").format(
            limit=layout.MAX_NAME, files=", ".join(too_long[:5])))
    reporter.stage(tr("Płyta: obraz płyty (UDF)…"))
    if Path(long_path(target)).exists():
        _detach(target)  # stary obraz pod tą nazwą bywa zamontowany (dwuklik, awaria programu)
    with com_apartment():
        try:
            digest, size = _write_image(root, target, label, sectors, reporter)
        except BaseException as exc:
            _drop_frames(exc)  # obiekty COM z ramek błędu muszą zniknąć przed CoUninitialize
            raise
    return DiscImage(target, size, digest)


def _drop_frames(exc: BaseException) -> None:
    """Czyści zmienne lokalne ramek z wyjątku (i jego przyczyn) — tam żyją obiekty COM."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        traceback.clear_frames(current.__traceback__)
        current = current.__cause__ or current.__context__


def _write_image(root: Path, target: Path, label: str, sectors: int, reporter: Reporter) -> tuple[str, int]:
    from _ctypes import COMError

    _comtypes()
    import comtypes.client

    try:
        image = comtypes.client.CreateObject("IMAPI2FS.MsftFileSystemImage", dynamic=True)
        image.FileSystemsToCreate = FS_UDF
        image.UDFRevision = UDF_REVISION
        image.VolumeName = label
        # bez limitu IMAPI (domyślnie 332 800 sektorów — płyta CD): przekroczenie pojemności
        # IMAPI zgłasza przez IDispatch tylko opisem w języku systemu, więc sprawdzamy sami
        image.FreeMediaBlocks = 0
        image.StageFiles = False
        image.Root.AddTree(str(root), False)
        result = image.CreateResultImage()
        total = int(result.TotalBlocks) * int(result.BlockSize)
        if total > sectors * SECTOR:
            raise DiscError(tr("Zawartość nie mieści się na płycie: {need} MB, a płyta mieści {capacity} MB.").format(
                need=total // 1_000_000, capacity=sectors * SECTOR // 1_000_000))
        try:
            free = shutil.disk_usage(long_path(target.parent)).free
        except OSError:  # nieznane — zapis obrazu i tak zgłosi pełny dysk
            free = total + _SPARE
        if free < total + _SPARE:
            raise DiscError(tr("Za mało miejsca na dysku na obraz płyty: potrzeba ok. {need} GB, wolne {free} GB.").format(
                need=f"{(total + _SPARE) / 1e9:.1f}", free=f"{free / 1e9:.1f}"))
        stream = result.ImageStream.QueryInterface(_istream())
    except COMError as exc:
        log.error("IMAPI2FS: %s", exc)
        raise DiscError(tr("Windows nie zbudował obrazu płyty: {error}").format(error=_com_text(exc))) from exc
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    buffer = ctypes.create_string_buffer(_READ_CHUNK)
    view = memoryview(buffer)  # bez kopiowania 4 MB przy każdej porcji
    got = c_ulong()
    written = 0
    try:
        with open(long_path(partial), "wb") as out:
            while written < total:
                reporter.check_cancel()
                stream.Read(ctypes.addressof(buffer), _READ_CHUNK, byref(got))
                if not got.value:
                    break
                chunk = view[: got.value]
                digest.update(chunk)
                out.write(chunk)
                written += got.value
                reporter.advance(got.value)
            out.flush()
            os.fsync(out.fileno())  # suma obrazu ma dotyczyć bajtów, które naprawdę są na dysku
        if written != total:
            raise DiscError(tr("Windows nie zbudował obrazu płyty: {error}").format(
                error=f"{written} / {total} B"))
        os.replace(long_path(partial), long_path(target))
    except COMError as exc:
        with contextlib.suppress(OSError):
            os.remove(long_path(partial))
        raise DiscError(tr("Windows nie zbudował obrazu płyty: {error}").format(error=_com_text(exc))) from exc
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.remove(long_path(partial))
        raise DiscError(tr("Zapis w folderze płyty się nie udał: {error}").format(error=exc)) from exc
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(long_path(partial))
        raise
    return digest.hexdigest(), written


def _com_text(exc: Exception) -> str:
    """Opis błędu COM: przez IDispatch właściwy opis leży w EXCEPINFO (trzeci argument)."""
    args = getattr(exc, "args", ())
    details = args[2] if len(args) >= 3 and isinstance(args[2], tuple) else ()
    if details and details[0]:
        return str(details[0]).strip()
    if len(args) >= 2 and args[1]:
        return f"{args[1]} (0x{args[0] & 0xFFFFFFFF:08X})"
    return str(exc)


# ----------------------------------------------------------- odczyt obrazu


def udf_info(path: Path) -> dict:
    """Wersja UDF i etykieta z obrazu: kotwica w sektorze 256 → deskryptor woluminu logicznego."""
    with open(long_path(path), "rb") as handle:
        handle.seek(256 * SECTOR)
        anchor = handle.read(SECTOR)
        if len(anchor) < 24 or struct.unpack_from("<H", anchor, 0)[0] != 2:
            raise ValueError("no UDF anchor at sector 256")
        length, location = struct.unpack_from("<II", anchor, 16)
        handle.seek(location * SECTOR)
        for _ in range(length // SECTOR):
            descriptor = handle.read(SECTOR)
            if struct.unpack_from("<H", descriptor, 0)[0] != 6:  # Logical Volume Descriptor
                continue
            domain = descriptor[217:240].rstrip(b"\0").decode("ascii", "replace")
            revision = struct.unpack_from("<H", descriptor, 240)[0]
            name = descriptor[84:212]
            raw = name[1: name[127]]
            label = raw.decode("latin-1") if name[0] == 8 else raw.decode("utf-16-be")
            return {"domain": domain, "revision": revision, "label": label}
    raise ValueError("no logical volume descriptor")


@contextlib.contextmanager
def mounted(iso: Path) -> Iterator[Path]:
    """Obraz zamontowany w Windows jak płyta w napędzie; zwraca katalog główny (``X:\\``).

    Wprost przez virtdisk (``AttachVirtualDisk``, tylko do odczytu), bez PowerShell — działa
    także tam, gdzie PowerShell jest zablokowany (tryb S Windows, AppLocker), i bez uprawnień
    administratora (sprawdzone 27.10.2026). Nasze zamontowanie znika razem z uchwytem;
    zamontowanie wcześniejsze (dwuklik w Eksploratorze, awaria programu) zdejmujemy potem
    do końca, jak dotąd.
    """
    kernel32, virtdisk = _win()
    try:
        handle = _open_disk(iso)
    except OSError as exc:
        log.error("Montowanie obrazu %s: %s", iso, exc)
        raise DiscError(tr("Windows nie zamontował obrazu płyty.")) from exc
    try:
        code = virtdisk.AttachVirtualDisk(handle, None, _ATTACH_READ_ONLY, 0, byref(_AttachParameters(1, 0)), None)
        root = None if code else _mounted_root(handle)
        if root is None:
            log.error("Montowanie obrazu %s: kod %s, litera napędu nieznana", iso, code)
            raise DiscError(tr("Windows nie zamontował obrazu płyty."))
        yield root
    finally:
        kernel32.CloseHandle(handle)
        _detach(iso)


def _detach(iso: Path) -> None:
    """Zdejmuje obraz zamontowany wcześniej (np. dwuklikiem) — inaczej plik obrazu jest zajęty.
    Do skutku: każde zamontowanie (dwuklik, Mount-DiskImage) liczy się w Windows osobno.
    Obraz niezamontowany to nic złego; błąd tylko w dzienniku — nie przykrywa pierwotnego błędu."""
    kernel32, virtdisk = _win()
    for _attempt in range(_DETACH_TRIES):
        try:
            handle = _open_disk(iso)
        except OSError as exc:
            log.warning("Nie udało się otworzyć obrazu %s do odmontowania: %s", iso, exc)
            return
        try:
            if _physical_path(handle) is None:
                return
            code = virtdisk.DetachVirtualDisk(handle, 0, 0)
        finally:
            kernel32.CloseHandle(handle)
        if code:
            log.warning("Nie udało się odmontować obrazu %s (kod %s)", iso, code)
            return
    log.warning("Obraz %s jest nadal zamontowany", iso)


# ----------------------------------------------------- virtdisk (montowanie)

_STORAGE_ISO = 1  # VIRTUAL_STORAGE_TYPE_DEVICE_ISO
_VENDOR_MICROSOFT = "EC984AEC-A0F9-47e9-901F-71415A66345B"  # VIRTUAL_STORAGE_TYPE_VENDOR_MICROSOFT
_ACCESS_READ = 0x000D0000  # VIRTUAL_DISK_ACCESS_READ
_ATTACH_READ_ONLY = 0x1  # ATTACH_VIRTUAL_DISK_FLAG_READ_ONLY; bez PERMANENT_LIFETIME
_IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080
_FILE_DEVICE_CD_ROM = 2
_DRIVE_CDROM = 5
#: Litera napędu pojawia się zwykle od razu, czasem chwilę po zamontowaniu.
_LETTER_WAIT = 10.0
_DETACH_TRIES = 8


class _Guid(ctypes.Structure):
    _fields_: ClassVar[list] = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]


class _StorageType(ctypes.Structure):
    _fields_: ClassVar[list] = [("DeviceId", ctypes.c_uint32), ("VendorId", _Guid)]


class _AttachParameters(ctypes.Structure):
    _fields_: ClassVar[list] = [("Version", ctypes.c_int), ("Reserved", ctypes.c_uint32)]


class _DeviceNumber(ctypes.Structure):
    _fields_: ClassVar[list] = [("DeviceType", ctypes.c_uint32), ("DeviceNumber", ctypes.c_uint32),
                                ("PartitionNumber", ctypes.c_uint32)]


@functools.cache
def _win():
    """Własne instancje kernel32 i virtdisk z prototypami — prototyp ustawiony na wspólnym
    ``ctypes.windll.kernel32`` zmieniłby te funkcje w całym programie."""
    from ctypes import c_uint32, c_wchar_p

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = c_void_p
    kernel32.CreateFileW.argtypes = [c_wchar_p, c_uint32, c_uint32, c_void_p, c_uint32, c_uint32, c_void_p]
    kernel32.DeviceIoControl.argtypes = [c_void_p, c_uint32, c_void_p, c_uint32, c_void_p, c_uint32,
                                         POINTER(c_ulong), c_void_p]
    kernel32.CloseHandle.argtypes = [c_void_p]
    kernel32.GetDriveTypeW.argtypes = [c_wchar_p]
    kernel32.GetLogicalDrives.restype = c_uint32
    virtdisk = ctypes.WinDLL("virtdisk")
    virtdisk.OpenVirtualDisk.argtypes = [POINTER(_StorageType), c_wchar_p, c_uint32, c_uint32, c_void_p,
                                         POINTER(c_void_p)]
    virtdisk.AttachVirtualDisk.argtypes = [c_void_p, c_void_p, c_uint32, c_uint32, POINTER(_AttachParameters),
                                           c_void_p]
    virtdisk.DetachVirtualDisk.argtypes = [c_void_p, c_uint32, c_uint32]
    virtdisk.GetVirtualDiskPhysicalPath.argtypes = [c_void_p, POINTER(c_ulong), c_wchar_p]
    for function in (virtdisk.OpenVirtualDisk, virtdisk.AttachVirtualDisk, virtdisk.DetachVirtualDisk,
                     virtdisk.GetVirtualDiskPhysicalPath):
        function.restype = c_uint32
    return kernel32, virtdisk


def _open_disk(iso: Path) -> c_void_p:
    vendor = uuid.UUID(_VENDOR_MICROSOFT)
    guid = _Guid(*vendor.fields[:3])
    guid.Data4[:] = vendor.bytes[8:]
    handle = c_void_p()
    code = _win()[1].OpenVirtualDisk(byref(_StorageType(_STORAGE_ISO, guid)), os.path.abspath(iso),
                                     _ACCESS_READ, 0, None, byref(handle))
    if code:
        raise OSError(code, ctypes.FormatError(code).strip(), str(iso))
    return handle


def _physical_path(handle: c_void_p) -> str | None:
    """Urządzenie zamontowanego obrazu (``\\\\.\\CDROM1``); ``None`` — obraz niezamontowany
    (virtdisk zwraca wtedy ERROR_DEV_NOT_EXIST)."""
    size = c_ulong(1024)
    buffer = ctypes.create_unicode_buffer(512)
    if _win()[1].GetVirtualDiskPhysicalPath(handle, byref(size), buffer):
        return None
    return buffer.value or None


def _mounted_root(handle: c_void_p) -> Path | None:
    """Napęd zamontowanego obrazu: numer urządzenia CD-ROM z virtdisk porównany z numerem
    urządzenia za literą każdego napędu optycznego."""
    kernel32 = _win()[0]
    device = (_physical_path(handle) or "").upper().rpartition("CDROM")[2]
    if not device.isdigit():
        return None
    deadline = time.monotonic() + _LETTER_WAIT
    while True:
        used = kernel32.GetLogicalDrives()
        for index in range(26):
            root = f"{chr(ord('A') + index)}:\\"
            if used & (1 << index) and kernel32.GetDriveTypeW(root) == _DRIVE_CDROM \
                    and _device_number(root) == int(device):
                return Path(root)
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.2)


def _device_number(root: str) -> int | None:
    kernel32 = _win()[0]
    handle = kernel32.CreateFileW(f"\\\\.\\{root[:2]}", 0, 3, None, 3, 0, None)  # bez dostępu do danych
    if handle in (None, c_void_p(-1).value):
        return None
    try:
        found = _DeviceNumber()
        returned = c_ulong()
        ok = kernel32.DeviceIoControl(handle, _IOCTL_STORAGE_GET_DEVICE_NUMBER, None, 0, byref(found),
                                      ctypes.sizeof(found), byref(returned), None)
        return found.DeviceNumber if ok and found.DeviceType == _FILE_DEVICE_CD_ROM else None
    finally:
        kernel32.CloseHandle(handle)
