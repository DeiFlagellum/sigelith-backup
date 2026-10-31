"""Nagrywanie płyty z obrazu ISO przez IMAPI2 (wbudowane w Windows) i sprawdzenie napędu bez zapisu.

Kolejność przy nagraniu: export.stage → image.build_iso → :func:`check_image` → :func:`preflight`
→ :func:`burn` → :func:`wait_for_disc` → verify.verify_disc i verify.raw_matches.

1. Obraz sprawdzony na zamontowanym obrazie (:func:`check_image`) — na płytę trafia dokładnie to,
   co już raz przeszło pełne sprawdzenie.
2. :func:`preflight` — napęd i płyta: rodzaj płyty, pusta, miejsce, zabezpieczenie przed zapisem,
   wyłączny dostęp do napędu. Wszystko przed ``Write``: błąd w tym miejscu nie zużywa płyty.
3. :func:`burn` — wyłączny dostęp, wyłączone powiadomienia o zmianie płyty (Eksplorator nie sięga
   wtedy po napęd), ``Write`` jedną zamkniętą sesją (``ForceMediaToBeClosed``), postęp ze zdarzeń
   ``Update``, wysunięcie płyty. Zapisu raz rozpoczętego nie przerywamy — przerwana płyta
   jednokrotnego zapisu jest stracona — a obsługa zdarzeń łapie i zapisuje w dzienniku każdy wyjątek.
4. :func:`wait_for_disc` — płyta z powrotem w napędzie i zamontowana.

Zdarzenia COM bez wygenerowanych opakowań typów (spakowany program nie zapisze ``comtypes.gen``):
interfejsy zdarzeń opisane tu ręcznie — identyfikatory i stałe z imapi2.idl i imapi2fs.idl
(Windows SDK 10.0.26100) — a odbiorca IDispatch pochodzi z comtypes. Nagrywanie idzie w COM
wielowątkowym (MTA): zdarzenia przychodzą z wątków IMAPI2 i nie czekają na pompowanie komunikatów
w wątku zablokowanym w ``Write``.

Sprawdzone 27.10.2026 bez nagrywarki: zdarzenia postępu ``MsftFileSystemImage`` docierają w wątku
roboczym w STA i w MTA; ``MsftDiscFormat2Data`` przyjmuje odbiorcę ``DDiscFormat2DataEvents``;
strumień pliku ISO z ``SHCreateStreamOnFileEx`` przyjmuje IMAPI2 (``AddFile``). Z napędem —
:func:`check_without_writing`: wszystko oprócz samego zapisu.
"""

from __future__ import annotations

import contextlib
import ctypes
import time
from collections.abc import Callable
from ctypes import POINTER, byref, c_long
from dataclasses import dataclass, field
from pathlib import Path

from ..engine import Reporter
from ..i18n import mark, tr
from ..log import get_logger
from . import DiscError, layout, verify
from .image import DiscImage, _com_text, _comtypes, _drop_frames, com_apartment, mounted
from .media import SECTOR

log = get_logger("disc.burn")

#: Nazwa programu dla IMAPI2 (``ClientName``) i przy wyłącznym dostępie do napędu.
CLIENT_NAME = "Sigelith Backup"

# IMAPI_MEDIA_PHYSICAL_TYPE → (klucz z media.py albo None, nazwa, wielokrotnego zapisu)
_KINDS: dict[int, tuple[str | None, str, bool]] = {
    0x06: ("dvd+r", "DVD+R", False),
    0x07: (None, "DVD+RW", True),
    0x08: ("dvd+r-dl", "DVD+R DL", False),
    0x09: ("dvd-r", "DVD-R", False),
    0x0A: (None, "DVD-RW", True),
    0x0B: ("dvd-r-dl", "DVD-R DL", False),
    0x0D: (None, "DVD+RW DL", True),
    0x12: ("bd-r", "BD-R", False),
    0x13: (None, "BD-RE", True),
}
#: Płyty, na których archiwum nie nagrywamy (CD za małe, ROM, DVD-RAM, HD DVD).
_OTHER = {0x01: "CD-ROM", 0x02: "CD-R", 0x03: "CD-RW", 0x04: "DVD-ROM", 0x05: "DVD-RAM", 0x0C: "DISK",
          0x0E: "HD DVD-ROM", 0x0F: "HD DVD-R", 0x10: "HD DVD-RAM", 0x11: "BD-ROM"}
#: BD-R ma jeden rodzaj w IMAPI2 — warstwy poznajemy po liczbie sektorów pustej płyty.
_BD_DL_SECTORS = 13_000_000
_BD_XL_SECTORS = 30_000_000

# IMAPI_FORMAT2_DATA_MEDIA_STATE
_BLANK = 0x0002
_UNSUPPORTED_MASK = 0xFC00
_WRITE_PROTECTED = 0x2000

# IMAPI_FORMAT2_DATA_WRITE_ACTION
_WRITING_DATA = 0x04
_ACTIONS = {
    0x00: mark("Płyta: przygotowanie napędu…"),
    0x01: mark("Płyta: przygotowanie napędu…"),
    0x02: mark("Płyta: przygotowanie napędu…"),
    0x03: mark("Płyta: przygotowanie napędu…"),
    0x04: mark("Płyta: nagrywanie…"),
    0x05: mark("Płyta: zamykanie płyty…"),
}

# HRESULT z imapi2error.h
E_NO_MEDIA = 0xC0AA0202
E_LOCKED = 0xC0AA0210
_ERRORS = {
    E_NO_MEDIA: mark("W napędzie nie ma płyty."),
    0xC0AA0203: mark("Napęd nie obsługuje tej płyty."),
    0xC0AA0204: mark("Płyta jest włożona odwrotnie."),
    0xC0AA0205: mark("Płyta jeszcze się nie przygotowała — spróbuj za chwilę."),
    0xC0AA0207: mark("Napęd jest zajęty przez inny program."),
    E_LOCKED: mark("Napęd jest zajęty przez inny program."),
    0xC0AA0209: mark("Płyta jest zabezpieczona przed zapisem."),
    0xC0AA020D: mark("Napęd nie odpowiedział w wyznaczonym czasie."),
    0xC0AA0402: mark("Tej płyty nie da się nagrać w tym napędzie."),
    0xC0AA0404: mark("Obraz nie zmieści się na tej płycie."),
    0xC0AA0405: mark("Płyta nie jest pusta."),
    0xC0AA0406: mark("Tej płyty nie da się nagrać w tym napędzie."),
    0xC0AA0407: mark("Windows nie nagrywa płyt z danymi w tym napędzie."),
}


def _events_interfaces():
    """Interfejsy zdarzeń IMAPI2 opisane ręcznie (IID i DISPID z Windows SDK) — bez ``comtypes.gen``."""
    _comtypes()
    from comtypes import BSTR, COMMETHOD, GUID, HRESULT, dispid
    from comtypes.automation import IDispatch

    class DDiscFormat2DataEvents(IDispatch):
        _iid_ = GUID("{2735413C-7F64-5B0F-8F00-5D77AFBE261E}")
        _methods_ = [  # noqa: RUF012 — opis interfejsu COM
            COMMETHOD([dispid(0x200)], HRESULT, "Update",
                      (["in"], POINTER(IDispatch), "object"), (["in"], POINTER(IDispatch), "progress")),
        ]

    class DFileSystemImageEvents(IDispatch):
        _iid_ = GUID("{2C941FDF-975B-59BE-A960-9A2A262853A5}")
        _methods_ = [  # noqa: RUF012 — opis interfejsu COM
            COMMETHOD([dispid(0x100)], HRESULT, "Update",
                      (["in"], POINTER(IDispatch), "object"), (["in"], BSTR, "currentFile"),
                      (["in"], c_long, "copiedSectors"), (["in"], c_long, "totalSectors")),
        ]

    return DDiscFormat2DataEvents, DFileSystemImageEvents


_INTERFACES: tuple | None = None


def interfaces() -> tuple:
    """(``DDiscFormat2DataEvents``, ``DFileSystemImageEvents``) — tworzone raz, przy pierwszym użyciu."""
    global _INTERFACES
    if _INTERFACES is None:
        _INTERFACES = _events_interfaces()
    return _INTERFACES


class Imapi:
    """Dostęp do IMAPI2 przez comtypes. Testy bez nagrywarki podmieniają go atrapą (:data:`IMAPI`)."""

    def apartment(self, multithreaded: bool = False):
        return com_apartment(multithreaded)

    def create(self, progid: str):
        import comtypes.client

        _comtypes()
        return comtypes.client.CreateObject(progid, dynamic=True)

    def events(self, source, handler, interface):
        """Odbiorca zdarzeń ``interface`` obiektu ``source``; połączenie trwa, póki żyje wynik."""
        import comtypes.client

        return comtypes.client.GetEvents(source._comobj, handler, interface=interface)

    def stream(self, path: Path):
        """Strumień COM pliku obrazu tylko do odczytu (``SHCreateStreamOnFileEx``)."""
        from comtypes import IUnknown

        stream = POINTER(IUnknown)()
        read_deny_write = 0x00000000 | 0x00000020  # STGM_READ | STGM_SHARE_DENY_WRITE
        result = ctypes.windll.shlwapi.SHCreateStreamOnFileEx(str(path), read_deny_write, 0x80, False, None,
                                                               byref(stream))
        if result != 0:
            raise OSError(f"SHCreateStreamOnFileEx 0x{result & 0xFFFFFFFF:08X}")
        return stream

    def dispatch(self, pointer):
        import comtypes.client.dynamic

        return comtypes.client.dynamic.Dispatch(pointer)

    def com_error(self) -> type[Exception]:
        from _ctypes import COMError

        return COMError


IMAPI = Imapi()


def _hresult(exc: Exception) -> int:
    return int(getattr(exc, "hresult", 0) or 0) & 0xFFFFFFFF


def _message(exc: Exception) -> str:
    """Opis błędu IMAPI2: znany kod — nasz komunikat, inny — opis z Windows i kod."""
    known = _ERRORS.get(_hresult(exc))
    if known:
        return tr(known)
    return f"{_com_text(exc)} (0x{_hresult(exc):08X})"


# ------------------------------------------------------------------- napędy


@dataclass
class Drive:
    """Nagrywarka widziana przez IMAPI2."""

    id: str                 # identyfikator napędu w IMAPI2
    name: str               # producent i model
    revision: str = ""
    letters: list[str] = field(default_factory=list)  # katalogi główne, np. ``E:\``
    media: list[str] = field(default_factory=list)    # rodzaje płyt, które Windows nagra w tym napędzie
    can_load: bool = False  # szuflada wsuwa się sama (napędy przenośne zwykle nie)

    @property
    def root(self) -> Path | None:
        return Path(self.letters[0]) if self.letters else None


@dataclass
class DiscState:
    """Płyta w napędzie."""

    present: bool
    kind: int = 0              # IMAPI_MEDIA_PHYSICAL_TYPE
    name: str = ""             # „BD-R”, „DVD+R DL”…
    media: str | None = None   # klucz z media.py; None — płyta wielokrotnego zapisu albo nie do archiwum
    rewritable: bool = False
    blank: bool = False
    write_protected: bool = False
    free_sectors: int = 0
    total_sectors: int = 0
    status: int = 0            # IMAPI_FORMAT2_DATA_MEDIA_STATE
    #: napęd rozpoznał płytę (``IsCurrentMediaSupported``); False tuż po włożeniu — płyta się
    #: jeszcze przygotowuje (sprawdzone 27.10.2026 na SE-506) — albo napęd jej nie obsługuje
    ready: bool = True

    @property
    def usable(self) -> bool:
        """Płyta, na której w ogóle nagrywamy archiwum (jednokrotnego albo wielokrotnego zapisu)."""
        return self.present and self.kind in _KINDS


@dataclass
class Preflight:
    """Sprawdzenie przed zapisem: ``problems`` blokują nagranie, ``warnings`` tylko ostrzegają."""

    state: DiscState
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _in_com(function: Callable, *args, multithreaded: bool = False):
    """Praca z IMAPI2 w osobnej funkcji: jej zmienne lokalne (obiekty COM) giną przy powrocie, przed
    ``CoUninitialize`` — tak jak w image.py; ramki błędu czyścimy z tego samego powodu."""
    with IMAPI.apartment(multithreaded):
        try:
            return function(*args)
        except BaseException as exc:
            _drop_frames(exc)
            raise


def drives() -> list[Drive]:
    """Nagrywarki w tym komputerze (bez nagrywarki — pusta lista)."""
    return _in_com(_drives)


def _drives() -> list[Drive]:
    master = IMAPI.create("IMAPI2.MsftDiscMaster2")
    found = []
    for index in range(int(master.Count)):
        recorder_id = str(master.Item(index))
        try:
            recorder = _recorder(recorder_id)
            data = IMAPI.create("IMAPI2.MsftDiscFormat2Data")
            supported = bool(data.IsRecorderSupported(recorder))
            kinds = [int(kind) for kind in (data.SupportedMediaTypes if supported else ())]
            found.append(Drive(
                recorder_id, f"{str(recorder.VendorId).strip()} {str(recorder.ProductId).strip()}".strip(),
                str(recorder.ProductRevision).strip(), [str(path) for path in recorder.VolumePathNames or ()],
                sorted({_KINDS[kind][1] for kind in kinds if kind in _KINDS}), bool(recorder.DeviceCanLoadMedia)))
        except IMAPI.com_error() as exc:
            log.warning("Nagrywarka %s: %s", recorder_id, _message(exc))
    return found


def _recorder(recorder_id: str):
    recorder = IMAPI.create("IMAPI2.MsftDiscRecorder2")
    recorder.InitializeDiscRecorder(recorder_id)
    return recorder


def _open(drive: Drive):
    recorder = _recorder(drive.id)
    data = IMAPI.create("IMAPI2.MsftDiscFormat2Data")
    data.Recorder = recorder
    data.ClientName = CLIENT_NAME
    return recorder, data


def _state(recorder, data) -> DiscState:
    """Stan płyty z ``MsftDiscFormat2Data``; brak płyty to stan, nie błąd."""
    try:
        if not bool(data.IsCurrentMediaSupported(recorder)):
            kind = int(data.CurrentPhysicalMediaType)
            media, name, rewritable = _KINDS.get(kind, (None, _name(kind), False))
            return DiscState(True, kind, name, media, rewritable, ready=False)
        kind = int(data.CurrentPhysicalMediaType)
        status = int(data.CurrentMediaStatus)
        total = int(data.TotalSectorsOnMedia)
        media, name, rewritable = _KINDS.get(kind, (None, _name(kind), False))
        if media == "bd-r" and total > _BD_XL_SECTORS:
            media, name = "bd-r-xl", "BD-R XL"
        elif media == "bd-r" and total > _BD_DL_SECTORS:
            media, name = "bd-r-dl", "BD-R DL"
        heuristic = protected = False
        with contextlib.suppress(IMAPI.com_error()):  # pola pomocnicze — stan płyty mówi o tym samym
            heuristic = bool(data.MediaHeuristicallyBlank)
        with contextlib.suppress(IMAPI.com_error()):
            protected = bool(int(data.WriteProtectStatus or 0))
        return DiscState(True, kind, name, media, rewritable, bool(status & _BLANK) and heuristic,
                         bool(status & _WRITE_PROTECTED) or protected, int(data.FreeSectorsOnMedia), total, status)
    except IMAPI.com_error() as exc:
        if _hresult(exc) == E_NO_MEDIA:
            return DiscState(False)
        raise


def _name(kind: int) -> str:
    return _KINDS[kind][1] if kind in _KINDS else _OTHER.get(kind, f"0x{kind:02X}")


def inspect(drive: Drive) -> DiscState:
    """Stan płyty w napędzie — nic nie zapisuje."""
    return _in_com(_inspect, drive)


def _inspect(drive: Drive) -> DiscState:
    try:
        recorder, data = _open(drive)
        return _state(recorder, data)
    except IMAPI.com_error() as exc:
        raise DiscError(tr("Napęd nie odpowiada: {error}").format(error=_message(exc))) from exc


# --------------------------------------------------------- przed zapisem


def _judge(state: DiscState, sectors: int) -> Preflight:
    found = Preflight(state)
    if not state.present:
        found.problems.append(tr("W napędzie nie ma płyty — włóż czystą płytę."))
        return found
    if not state.usable:
        found.problems.append(tr("Na tej płycie ({name}) nie nagramy archiwum — włóż czystą płytę DVD±R albo "
                                 "BD-R.").format(name=state.name))
        return found
    if not state.ready:
        found.problems.append(tr("Płyta jeszcze się nie przygotowała — spróbuj za chwilę."))
        return found
    if state.status & _UNSUPPORTED_MASK & ~_WRITE_PROTECTED:
        found.problems.append(tr("Napęd zgłasza, że płyta jest uszkodzona albo nieobsługiwana."))
    if state.write_protected:
        found.problems.append(tr("Płyta jest zabezpieczona przed zapisem."))
    if not state.blank:
        found.problems.append(tr("Płyta nie jest pusta — archiwum nagrywamy tylko na czystą płytę, jedną "
                                 "zamkniętą sesją."))
    if state.free_sectors < sectors:
        found.problems.append(tr("Obraz ({need} MB) nie zmieści się na tej płycie (wolne {free} MB).").format(
            need=sectors * SECTOR // 1_000_000, free=state.free_sectors * SECTOR // 1_000_000))
    if state.rewritable:
        found.warnings.append(tr("To płyta wielokrotnego zapisu — archiwum na niej da się nadpisać albo skasować. "
                                 "Na archiwum lepsza jest płyta jednokrotnego zapisu, najlepiej M-DISC."))
    if state.media == "bd-r-xl":
        found.warnings.append(tr("Płytę BD-R XL odczytają tylko napędy BDXL — starsze napędy Blu-ray już nie."))
    return found


def preflight(drive: Drive, sectors: int) -> Preflight:
    """Wszystko, co da się sprawdzić bez zapisu: płyta, miejsce na obraz ``sectors`` i wyłączny dostęp."""
    return _in_com(_preflight, drive, sectors)


def _preflight(drive: Drive, sectors: int) -> Preflight:
    try:
        recorder, data = _open(drive)
        found = _judge(_state(recorder, data), sectors)
        if found.ok:
            problem = _try_exclusive(recorder)
            if problem:
                found.problems.append(problem)
        return found
    except IMAPI.com_error() as exc:
        raise DiscError(tr("Napęd nie odpowiada: {error}").format(error=_message(exc))) from exc


def _try_exclusive(recorder) -> str | None:
    """Wyłączny dostęp na próbę (zaraz oddany); ``None`` — napęd wolny."""
    try:
        recorder.AcquireExclusiveAccess(False, CLIENT_NAME)
    except IMAPI.com_error() as exc:
        return _locked(recorder, exc)
    with contextlib.suppress(IMAPI.com_error()):
        recorder.ReleaseExclusiveAccess()
    return None


def _locked(recorder, exc: Exception) -> str:
    owner = ""
    with contextlib.suppress(IMAPI.com_error()):
        owner = str(recorder.ExclusiveAccessOwner or "")
    if owner:
        return tr("Napęd jest zajęty przez inny program ({owner}) — zamknij go i spróbuj ponownie.").format(
            owner=owner)
    return _message(exc)


def check_image(iso: DiscImage, reporter: Reporter, sums_sha256: str = "",
                password: str | None = None) -> verify.DiscCheck:
    """Obraz zamontowany jak płyta i sprawdzony w całości — przed włożeniem płyty do nagrywarki."""
    with mounted(iso.path) as root:
        return verify.verify_disc(root, reporter, sums_sha256=sums_sha256, password=password)


# ---------------------------------------------------------------- zapis


class _Progress:
    """Odbiorca zdarzeń ``Update`` nagrywania: etap i bajty zapisane. Nic w nim nie może przerwać
    trwającego zapisu — każdy wyjątek trafia tylko do dziennika."""

    def __init__(self, reporter: Reporter, total: int) -> None:
        self.reporter = reporter
        self.total = total
        self.action: int | None = None
        self.done = 0
        self.updates = 0

    def Update(self, this, source, progress) -> int:  # nazwa metody z interfejsu COM
        try:
            self.updates += 1
            args = IMAPI.dispatch(progress)
            action = int(args.CurrentAction)
            if action != self.action:
                self.action = action
                label = _ACTIONS.get(action)
                if label:
                    self.reporter.stage(tr(label))
            if action == _WRITING_DATA:
                done = min(self.total, max(0, int(args.LastWrittenLba) - int(args.StartLba)) * SECTOR)
                if done > self.done:
                    self.reporter.advance(done - self.done)
                    self.done = done
        except BaseException:  # wyjątek nie może wrócić do IMAPI2 w trakcie zapisu
            log.exception("Nagrywanie: błąd w obsłudze postępu — zapis trwa dalej")
        return 0


def burn(drive: Drive, iso: DiscImage, checked: verify.DiscCheck, reporter: Reporter, eject: bool = True) -> None:
    """Nagrywa obraz ``iso`` na płytę w napędzie ``drive`` jedną zamkniętą sesją.

    ``checked`` — wynik :func:`check_image` tego obrazu: nagrywamy tylko obraz, który przeszedł
    pełne sprawdzenie. Przed ``Write`` sprawdza płytę jeszcze raz i daje ostatnią szansę na
    rezygnację (``reporter.cancelled``). Od rozpoczęcia zapisu przerwać się nie da — płyta
    jednokrotnego zapisu przerwana w połowie jest stracona.
    """
    if not (checked.ok and checked.intact):
        raise DiscError(tr("Obraz płyty nie przeszedł sprawdzenia — nie nagram go: {details}").format(
            details=checked.describe()))
    reporter.stage(tr("Płyta: przygotowanie napędu…"))
    _in_com(_burn, drive, iso, reporter, eject, multithreaded=True)


def _burn(drive: Drive, iso: DiscImage, reporter: Reporter, eject: bool) -> None:
    error = IMAPI.com_error()
    try:
        recorder, data = _open(drive)
        found = _judge(_state(recorder, data), iso.sectors)
    except error as exc:
        raise DiscError(tr("Napęd nie odpowiada: {error}").format(error=_message(exc))) from exc
    if not found.ok:
        raise DiscError(" ".join(found.problems))
    data.ForceMediaToBeClosed = True
    try:
        stream = IMAPI.stream(iso.path)
    except OSError as exc:
        raise DiscError(tr("Nie udało się otworzyć obrazu płyty: {error}").format(error=exc)) from exc
    progress = _Progress(reporter, iso.size)
    try:
        connection = IMAPI.events(data, progress, interfaces()[0])
    except error as exc:  # bez postępu nagranie też się uda — pasek postępu stanie w miejscu
        log.warning("Nagrywanie bez zdarzeń postępu: %s", _message(exc))
        connection = None
    reporter.check_cancel()  # ostatnia chwila na rezygnację — potem zapis już trwa
    try:
        recorder.AcquireExclusiveAccess(False, CLIENT_NAME)
    except error as exc:
        raise DiscError(_locked(recorder, exc)) from exc
    try:
        with contextlib.suppress(error):  # bez wyłączenia powiadomień nagranie też się uda
            recorder.DisableMcn()
        try:
            log.info("Nagrywanie %s (%d B) w %s", iso.path.name, iso.size, drive.name)
            data.Write(stream)
        except error as exc:
            log.error("Nagrywanie przerwane przez napęd: %s (0x%08X)", _com_text(exc), _hresult(exc))
            raise DiscError(tr("Nagrywanie się nie udało: {error}").format(error=_message(exc))) from exc
        finally:
            with contextlib.suppress(error):
                recorder.EnableMcn()
    finally:
        with contextlib.suppress(error):
            recorder.ReleaseExclusiveAccess()
        del connection
    log.info("Nagrywanie zakończone: %s, zdarzeń postępu %d", iso.path.name, progress.updates)
    if eject:
        with contextlib.suppress(error):
            recorder.EjectMedia()


def eject(drive: Drive) -> None:
    _in_com(_eject, drive)


def _eject(drive: Drive) -> None:
    try:
        _recorder(drive.id).EjectMedia()
    except IMAPI.com_error() as exc:
        raise DiscError(tr("Napęd nie odpowiada: {error}").format(error=_message(exc))) from exc


def close_tray(drive: Drive) -> bool:
    """Wsuwa szufladę, jeśli napęd to umie; ``False`` — trzeba wsunąć płytę ręcznie."""
    return drive.can_load and bool(_in_com(_close_tray, drive))


def _close_tray(drive: Drive) -> bool:
    try:
        _recorder(drive.id).CloseTray()
    except IMAPI.com_error() as exc:
        log.warning("Napęd %s nie wsunął szuflady: %s", drive.name, _message(exc))
        return False
    return True


def wait_for_disc(drive: Drive, label: str, reporter: Reporter, timeout: float = 600.0,
                  interval: float = 2.0, clock: Callable[[], float] = time.monotonic) -> Path:
    """Czeka, aż system zamontuje płytę ``label`` w napędzie; zwraca jej katalog główny."""
    deadline = clock() + timeout
    while True:
        reporter.check_cancel()
        for letter in drive.letters:
            root = Path(letter)
            with contextlib.suppress(OSError, ValueError):
                if layout.read_info(root).get("label") == label:
                    return root
        if clock() >= deadline:
            raise DiscError(tr("Płyta {label} nie pojawiła się w napędzie — włóż ją i spróbuj ponownie.").format(
                label=label))
        time.sleep(interval)


# ------------------------------------------------------- napęd bez zapisu


@dataclass
class DriveCheck:
    """Sprawdzenie napędu bez zapisu: każdy krok nagrywania do ostatniego przed ``Write``."""

    drive: Drive
    state: DiscState | None = None
    preflight: Preflight | None = None
    events: bool = False        # odbiorca postępu przyjęty przez MsftDiscFormat2Data
    stream: bool | None = None  # strumień obrazu otwarty (gdy podano obraz)
    exclusive: bool = False     # wyłączny dostęp wzięty i oddany
    notifications: bool = False  # powiadomienia o zmianie płyty wyłączone i włączone z powrotem
    ejected: bool = False
    closed: bool | None = None  # szuflada wsunięta przez program; None — napęd tego nie umie
    errors: list[str] = field(default_factory=list)


def check_without_writing(drive: Drive, iso: DiscImage | None = None, close: bool = True) -> DriveCheck:
    """Wszystkie kroki nagrywania oprócz zapisu — na napędzie z czystą płytą. NIC nie jest zapisywane:
    ta funkcja nie woła ``Write``, a płyta po niej jest tak samo czysta jak przed nią."""
    return _in_com(_check, drive, iso, close, multithreaded=True)


def _check(drive: Drive, iso: DiscImage | None, close: bool) -> DriveCheck:
    result = DriveCheck(drive)
    error = IMAPI.com_error()
    try:
        recorder, data = _open(drive)
        result.state = _state(recorder, data)
        result.preflight = _judge(result.state, iso.sectors if iso is not None else 0)
        data.ForceMediaToBeClosed = True
        connection = IMAPI.events(data, _Progress(Reporter(), 0), interfaces()[0])
        result.events = connection is not None
        del connection
        if iso is not None:
            stream = IMAPI.stream(iso.path)
            result.stream = stream is not None
            del stream
        try:
            recorder.AcquireExclusiveAccess(False, CLIENT_NAME)
        except error as exc:
            result.errors.append(_locked(recorder, exc))
            return result
        try:
            recorder.DisableMcn()
            recorder.EnableMcn()
            result.notifications = True
        finally:
            recorder.ReleaseExclusiveAccess()
        result.exclusive = True
        recorder.EjectMedia()
        result.ejected = True
        if close and drive.can_load:
            recorder.CloseTray()
            result.closed = True
    except error as exc:
        result.errors.append(_message(exc))
    except OSError as exc:
        result.errors.append(str(exc))
    return result
