"""Nagrywanie płyty (cleanvault/disc/burn.py) — bez nagrywarki: IMAPI2 tam, gdzie nie trzeba napędu,
a przebieg nagrania na atrapie napędu.

Najważniejsze: płyta, która nie przeszła sprawdzenia, nigdy nie trafia do ``Write``; zapis idzie
jedną zamkniętą sesją, z wyłącznym dostępem i wyłączonymi powiadomieniami, które zawsze wracają;
błąd w obsłudze postępu nie przerywa nagrywania; sprawdzenie napędu przechodzi każdy krok oprócz
zapisu; interfejsy zdarzeń opisane ręcznie zgadzają się z bibliotekami typów Windows, a zdarzenia
docierają w wątku roboczym.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import sys
import threading
from pathlib import Path

import pytest
from test_disc import LABEL, _backup, _complete, _source, beattime, short_folder  # noqa: F401 — fixture

from cleanvault.crypto import OperationCancelled
from cleanvault.disc import DiscError, burn, export, image, layout, media, par2, verify
from cleanvault.engine import Reporter

windows = pytest.mark.skipif(sys.platform != "win32", reason="IMAPI2 jest tylko w Windows")


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


# ------------------------------------------------------------- atrapa napędu


class FakeComError(Exception):
    def __init__(self, hresult: int) -> None:
        super().__init__(hresult - (1 << 32) if hresult >= 1 << 31 else hresult, "błąd atrapy", (None,) * 5)
        self.hresult = self.args[0]


class FakeDisc:
    """Płyta w atrapie napędu (domyślnie czysta BD-R 25 GB)."""

    def __init__(self, kind: int = 0x12, status: int = 0x6, free: int = 11_826_176, total: int = 11_826_176,
                 present: bool = True, blank: bool = True, protected: int = 0, ready: bool = True) -> None:
        self.kind, self.status, self.free, self.total = kind, status, free, total
        self.present, self.blank, self.protected, self.ready = present, blank, protected, ready


class FakeProgress:
    def __init__(self, action: int, start: int = 0, last: int = 0) -> None:
        self.CurrentAction, self.StartLba, self.LastWrittenLba = action, start, last


class FakeDrive:
    """Nagrywarka z płytą: zapisuje kolejność wywołań; ``Write`` odgrywa zdarzenia postępu."""

    def __init__(self, disc: FakeDisc | None = None, locked: str = "", can_load: bool = False,
                 write_error: int = 0, events: list | None = None) -> None:
        self.disc = disc or FakeDisc()
        self.locked = locked
        self.can_load = can_load
        self.write_error = write_error
        self.events = events
        self.calls: list[str] = []
        self.sink = None


class FakeRecorder:
    def __init__(self, drive: FakeDrive) -> None:
        self._drive = drive
        self.VendorId, self.ProductId, self.ProductRevision = "TSSTcorp", "BDDVDW SE-506CB", "TS00"
        self.VolumePathNames = ("E:\\",)

    @property
    def DeviceCanLoadMedia(self) -> bool:
        return self._drive.can_load

    @property
    def ExclusiveAccessOwner(self) -> str:
        return self._drive.locked

    def InitializeDiscRecorder(self, recorder_id: str) -> None:
        self._drive.calls.append(f"init {recorder_id}")

    def AcquireExclusiveAccess(self, force: bool, name: str) -> None:
        self._drive.calls.append(f"acquire {name}")
        if self._drive.locked:
            raise FakeComError(burn.E_LOCKED)

    def _call(self, name: str):
        return lambda: self._drive.calls.append(name)

    def __getattr__(self, name: str):
        if name in ("ReleaseExclusiveAccess", "DisableMcn", "EnableMcn", "EjectMedia", "CloseTray"):
            return self._call(name)
        raise AttributeError(name)


class FakeFormat:
    def __init__(self, drive: FakeDrive) -> None:
        self.__dict__["_drive"] = drive
        self.__dict__["settings"] = {}

    def __setattr__(self, name: str, value) -> None:
        self.settings[name] = value

    def _disc(self) -> FakeDisc:
        if not self._drive.disc.present:
            raise FakeComError(burn.E_NO_MEDIA)
        return self._drive.disc

    def IsRecorderSupported(self, recorder) -> bool:
        return True

    SupportedMediaTypes = (0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x12, 0x13)

    def IsCurrentMediaSupported(self, recorder) -> bool:
        disc = self._drive.disc
        return disc.present and disc.ready and disc.kind in burn._KINDS

    @property
    def CurrentPhysicalMediaType(self) -> int:
        return self._disc().kind

    @property
    def CurrentMediaStatus(self) -> int:
        return self._disc().status

    @property
    def FreeSectorsOnMedia(self) -> int:
        return self._disc().free

    @property
    def TotalSectorsOnMedia(self) -> int:
        return self._disc().total

    @property
    def MediaHeuristicallyBlank(self) -> bool:
        return self._disc().blank

    @property
    def WriteProtectStatus(self) -> int:
        return self._disc().protected

    def Write(self, stream) -> None:
        self._drive.calls.append(f"write {stream}")
        for progress in self._drive.events or ():
            self._drive.sink.Update(None, None, progress)
        if self._drive.write_error:
            raise FakeComError(self._drive.write_error)

    def CancelWrite(self) -> None:
        self._drive.calls.append("cancel")


class FakeImapi(burn.Imapi):
    def __init__(self, drive: FakeDrive) -> None:
        self.drive = drive

    def apartment(self, multithreaded: bool = False):
        self.drive.calls.append("mta" if multithreaded else "sta")
        return contextlib.nullcontext()

    def create(self, progid: str):
        if progid == "IMAPI2.MsftDiscRecorder2":
            return FakeRecorder(self.drive)
        if progid == "IMAPI2.MsftDiscFormat2Data":
            return FakeFormat(self.drive)
        if progid == "IMAPI2.MsftDiscMaster2":
            return type("Master", (), {"Count": 1, "Item": lambda self, i: "{nagrywarka}"})()
        raise AssertionError(progid)

    def events(self, source, handler, interface):
        assert interface is burn.interfaces()[0]
        self.drive.sink = handler
        self.drive.calls.append("advise")
        return object()

    def stream(self, path: Path):
        return f"strumien:{Path(path).name}"

    def dispatch(self, pointer):
        if isinstance(pointer, Exception):
            raise pointer
        return pointer

    def com_error(self) -> type[Exception]:
        return FakeComError


@pytest.fixture()
def fake(monkeypatch):
    def install(drive: FakeDrive | None = None) -> FakeDrive:
        drive = drive or FakeDrive()
        monkeypatch.setattr(burn, "IMAPI", FakeImapi(drive))
        return drive

    return install


class Recorded(Reporter):
    def __init__(self, cancelled: bool = False) -> None:
        super().__init__()
        self.stages: list[str] = []
        self.done = 0
        self.cancel = cancelled

    def stage(self, text: str) -> None:
        self.stages.append(text)

    def advance(self, delta: int) -> None:
        self.done += delta

    @property
    def cancelled(self) -> bool:
        return self.cancel


DRIVE = burn.Drive("{nagrywarka}", "TSSTcorp BDDVDW SE-506CB", "TS00", ["E:\\"], ["BD-R", "DVD+R"])
ISO = image.DiscImage(Path("C:/plyty/SGL-20261027-001.iso"), 20_000_000_000, "ab" * 32)
CHECKED = verify.DiscCheck(Path("G:/"), "SGL-20261027-001", checked=40)  # obraz sprawdzony na zamontowanym obrazie


def _writes(drive: FakeDrive) -> list[str]:
    return [call for call in drive.calls if call.startswith("write")]


# ------------------------------------------------------- przed zapisem (atrapa)


def test_drives_are_listed_with_their_disc_types(fake):
    fake(FakeDrive(can_load=True))
    [found] = burn.drives()
    assert found.name == "TSSTcorp BDDVDW SE-506CB" and found.letters == ["E:\\"] and found.can_load
    assert found.media == ["BD-R", "BD-RE", "DVD+R", "DVD+R DL", "DVD+RW", "DVD-R", "DVD-R DL", "DVD-RW"]


@pytest.mark.parametrize(("disc", "problem"), [
    (FakeDisc(present=False), "nie ma płyty"),
    (FakeDisc(ready=False), "jeszcze się nie przygotowała"),  # tuż po włożeniu (SE-506, 27.10.2026)
    (FakeDisc(kind=0x02), "(CD-R) nie nagramy archiwum"),
    (FakeDisc(status=0x4 | 0x1000, blank=False), "nie jest pusta"),
    (FakeDisc(status=0x2 | 0x2000), "zabezpieczona przed zapisem"),
    (FakeDisc(free=1_000_000), "nie zmieści się"),
])
def test_a_disc_that_cannot_take_the_archive_is_stopped_before_writing(fake, disc, problem):
    fake(FakeDrive(disc))
    found = burn.preflight(DRIVE, ISO.sectors)
    assert not found.ok and any(problem in text for text in found.problems), found.problems


def test_a_blank_disc_passes_and_rewritable_or_bdxl_discs_only_warn(fake):
    drive = fake()
    found = burn.preflight(DRIVE, ISO.sectors)
    assert found.ok and found.warnings == [] and found.state.media == "bd-r" and found.state.name == "BD-R"
    assert drive.calls.count("acquire Sigelith Backup") == 1 and "ReleaseExclusiveAccess" in drive.calls
    assert _writes(drive) == []
    fake(FakeDrive(FakeDisc(kind=0x13)))
    rewritable = burn.preflight(DRIVE, ISO.sectors)
    assert rewritable.ok and "wielokrotnego zapisu" in rewritable.warnings[0]
    fake(FakeDrive(FakeDisc(free=48_878_592, total=48_878_592)))
    bdxl = burn.preflight(DRIVE, ISO.sectors)
    assert bdxl.ok and bdxl.state.media == "bd-r-xl" and "BDXL" in bdxl.warnings[0]
    fake(FakeDrive(FakeDisc(free=24_438_784, total=24_438_784)))
    assert burn.preflight(DRIVE, ISO.sectors).state.name == "BD-R DL"


def test_a_drive_held_by_another_program_is_named(fake):
    fake(FakeDrive(locked="Nero Burning ROM"))
    found = burn.preflight(DRIVE, ISO.sectors)
    assert not found.ok and "Nero Burning ROM" in found.problems[0]


# ---------------------------------------------------------- zapis (atrapa)


def test_the_burn_writes_once_with_a_closed_session_and_puts_everything_back(fake):
    events = [burn_progress for burn_progress in (
        FakeProgress(0), FakeProgress(4, 100, 100), FakeProgress(4, 100, 5_000_100),
        FakeProgress(4, 100, 100 + ISO.sectors), FakeProgress(5), FakeProgress(6))]
    drive = fake(FakeDrive(events=events))
    reporter = Recorded()
    burn.burn(DRIVE, ISO, CHECKED, reporter)
    assert drive.calls[0] == "mta" and _writes(drive) == ["write strumien:SGL-20261027-001.iso"]
    order = [call for call in drive.calls if not call.startswith("init")]
    assert order == ["mta", "advise", "acquire Sigelith Backup", "DisableMcn", "write strumien:SGL-20261027-001.iso",
                     "EnableMcn", "ReleaseExclusiveAccess", "EjectMedia"]
    assert reporter.done == ISO.size
    assert reporter.stages == ["Płyta: przygotowanie napędu…", "Płyta: przygotowanie napędu…", "Płyta: nagrywanie…",
                               "Płyta: zamykanie płyty…"]


def test_the_format_is_set_for_one_closed_session_by_this_program(fake, monkeypatch):
    formats = []
    original = FakeImapi.create

    def create(self, progid):
        made = original(self, progid)
        if progid == "IMAPI2.MsftDiscFormat2Data":
            formats.append(made)
        return made

    monkeypatch.setattr(FakeImapi, "create", create)
    fake()
    burn.burn(DRIVE, ISO, CHECKED, Recorded(), eject=False)
    assert formats[0].settings["ClientName"] == burn.CLIENT_NAME
    assert formats[0].settings["ForceMediaToBeClosed"] is True


def test_an_image_that_did_not_pass_its_check_is_never_burned(fake):
    drive = fake()
    for check in (verify.DiscCheck(Path("G:/"), "SGL", checked=40, bad=["data/a.txt"]),
                  verify.DiscCheck(Path("G:/"), "SGL", checked=0), verify.DiscCheck(Path("G:/"), "SGL", checked=40,
                                                                                     cancelled=True)):
        with pytest.raises(DiscError, match="nie przeszedł sprawdzenia"):
            burn.burn(DRIVE, ISO, check, Recorded())
    assert drive.calls == []


def test_a_disc_that_fails_the_check_never_reaches_write(fake):
    drive = fake(FakeDrive(FakeDisc(status=0x4, blank=False)))
    with pytest.raises(DiscError, match="nie jest pusta"):
        burn.burn(DRIVE, ISO, CHECKED, Recorded())
    assert _writes(drive) == [] and not any(call.startswith("acquire") for call in drive.calls)


def test_cancelling_works_until_the_write_starts_and_not_after(fake):
    drive = fake()
    with pytest.raises(OperationCancelled):
        burn.burn(DRIVE, ISO, CHECKED, Recorded(cancelled=True))
    assert _writes(drive) == [] and not any(call.startswith("acquire") for call in drive.calls)
    reporter = Recorded()

    class Cancelling(FakeProgress):
        @property
        def LastWrittenLba(self):
            reporter.cancel = True  # ktoś kliknął „Przerwij” w trakcie zapisu
            return 100

        @LastWrittenLba.setter
        def LastWrittenLba(self, value):
            pass

    drive = fake(FakeDrive(events=[Cancelling(4, 0, 0), FakeProgress(6)]))
    burn.burn(DRIVE, ISO, CHECKED, reporter)
    assert len(_writes(drive)) == 1 and "cancel" not in drive.calls and "EjectMedia" in drive.calls


def test_a_broken_progress_event_cannot_stop_the_burn(fake, caplog):
    drive = fake(FakeDrive(events=[RuntimeError("zepsute zdarzenie"), FakeProgress(4, 0, 10), FakeProgress(6)]))
    with caplog.at_level(logging.ERROR, logger="cleanvault.disc.burn"):
        burn.burn(DRIVE, ISO, CHECKED, Recorded())
    assert len(_writes(drive)) == 1 and "EjectMedia" in drive.calls
    assert "zapis trwa dalej" in caplog.text


def test_a_write_error_is_named_and_the_drive_is_given_back(fake):
    drive = fake(FakeDrive(write_error=0xC0AA0405))
    with pytest.raises(DiscError, match="Nagrywanie się nie udało: Płyta nie jest pusta"):
        burn.burn(DRIVE, ISO, CHECKED, Recorded())
    assert drive.calls[-2:] == ["EnableMcn", "ReleaseExclusiveAccess"] and "EjectMedia" not in drive.calls
    drive = fake(FakeDrive(write_error=0xC0AA0999))
    with pytest.raises(DiscError, match="0xC0AA0999"):
        burn.burn(DRIVE, ISO, CHECKED, Recorded())


# ------------------------------------------------- napęd bez zapisu (atrapa)


def test_the_drive_check_goes_through_every_step_but_write(fake):
    drive = fake(FakeDrive(can_load=True))
    check = burn.check_without_writing(burn.Drive("{nagrywarka}", "SE-506", can_load=True), ISO)
    assert check.errors == [] and check.state.blank and check.preflight.ok
    assert check.events and check.stream and check.exclusive and check.notifications and check.ejected and check.closed
    assert _writes(drive) == [] and "cancel" not in drive.calls
    drive = fake(FakeDrive(locked="Inny program"))
    locked = burn.check_without_writing(DRIVE)
    assert not locked.exclusive and not locked.ejected and locked.events
    assert len(locked.errors) == 1 and "Inny program" in locked.errors[0]
    assert _writes(drive) == []


def test_waiting_for_the_disc_returns_its_root_or_gives_up(tmp_path, monkeypatch):
    root = tmp_path / "E"
    root.mkdir()
    drive = burn.Drive("{nagrywarka}", "SE-506", letters=[str(root)])
    ticks = iter(range(100))
    monkeypatch.setattr(burn.time, "sleep", lambda seconds: (
        layout.write_info(root, {"format": layout.FORMAT, "label": LABEL}) if next(ticks) == 3 else None))
    assert burn.wait_for_disc(drive, LABEL, Reporter()) == root
    clock = iter([0.0, 5.0, 11.0])
    with pytest.raises(DiscError, match="nie pojawiła się"):
        burn.wait_for_disc(drive, "SGL-20261027-999", Reporter(), timeout=10, clock=lambda: next(clock))


# ------------------------------------------------------ prawdziwe IMAPI2


@windows
def test_without_a_recorder_the_list_is_empty_and_imapi_answers():
    found = burn.drives()
    assert isinstance(found, list) and all(isinstance(drive, burn.Drive) for drive in found)


@windows
def test_the_hand_written_event_interfaces_match_the_windows_type_libraries():
    from comtypes.typeinfo import LoadTypeLibEx

    data_events, image_events = burn.interfaces()
    for library, interface, name, dispid in (("imapi2.dll", data_events, "DDiscFormat2DataEvents", 0x200),
                                             ("imapi2fs.dll", image_events, "DFileSystemImageEvents", 0x100)):
        info = LoadTypeLibEx(library).GetTypeInfoOfGuid(interface._iid_)
        assert info.GetDocumentation(-1)[0] == name
        assert info.GetFuncDesc(0).memid == dispid and info.GetNames(dispid)[0] == "Update"


def _image_events(multithreaded: bool, folder: Path) -> tuple[int, int]:
    received: list[int] = []

    class Sink:
        def Update(self, this, source, current, copied, total):
            received.append(threading.get_ident())
            return 0

    with burn.IMAPI.apartment(multithreaded):
        maker = burn.IMAPI.create("IMAPI2FS.MsftFileSystemImage")
        connection = burn.IMAPI.events(maker, Sink(), burn.interfaces()[1])
        maker.FileSystemsToCreate = image.FS_UDF
        maker.FreeMediaBlocks = 0
        maker.StageFiles = True
        maker.Root.AddTree(str(folder), False)
        del connection, maker
    return len(received), sum(1 for ident in received if ident != threading.get_ident())


@windows
@pytest.mark.parametrize("multithreaded", [False, True])
def test_progress_events_reach_a_worker_thread(tmp_path, multithreaded):
    """Ryzyko z planu sprawdzone bez nagrywarki: zdarzenia COM w wątku roboczym, STA i MTA."""
    for number in range(3):
        (tmp_path / f"plik{number}.bin").write_bytes(os.urandom(1_500_000))
    outcome: list = []
    worker = threading.Thread(target=lambda: outcome.append(_image_events(multithreaded, tmp_path)))
    worker.start()
    worker.join(60)
    [(count, elsewhere)] = outcome
    assert count >= 3 and elsewhere == 0


@windows
def test_the_burner_takes_the_progress_receiver_and_the_image_stream(tmp_path, beattime):  # noqa: F811
    """Do ostatniego kroku przed ``Write``: odbiorca zdarzeń przyjęty przez MsftDiscFormat2Data,
    strumień prawdziwego obrazu płyty przyjęty przez IMAPI2 (tu przez ``AddFile``)."""
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    staged = export.stage(export.plan_version(destination, version), tmp_path / "plyta", LABEL, None, Reporter())
    built = image.build_iso(staged.root, tmp_path / f"{LABEL}.iso", LABEL, media.by_key("bd-r").sectors, Reporter())

    def work() -> tuple[bool, int]:
        with burn.IMAPI.apartment(True):
            data = burn.IMAPI.create("IMAPI2.MsftDiscFormat2Data")
            data.ClientName = burn.CLIENT_NAME
            data.ForceMediaToBeClosed = True
            connection = burn.IMAPI.events(data, burn._Progress(Reporter(), 0), burn.interfaces()[0])
            maker = burn.IMAPI.create("IMAPI2FS.MsftFileSystemImage")
            maker.FreeMediaBlocks = 0
            maker.Root.AddFile(f"{LABEL}.iso", burn.IMAPI.stream(built.path))
            blocks = int(maker.CreateResultImage().TotalBlocks)
            accepted = connection is not None and bool(data.ForceMediaToBeClosed)
            del connection, data, maker
            return accepted, blocks

    outcome: list = []
    worker = threading.Thread(target=lambda: outcome.append(work()))
    worker.start()
    worker.join(120)
    [(accepted, blocks)] = outcome
    assert accepted and blocks >= built.sectors

    check = burn.check_image(built, Reporter(), sums_sha256=staged.sums_sha256)
    assert check.ok and check.checked > 0, check.describe()


# ------------------------------------------------------ naprawa w krótkim folderze


@windows
def test_a_disc_copy_in_a_long_folder_is_repaired_through_a_short_drive_letter(tmp_path):
    root = tmp_path / ("kopia płyty do naprawy " * 4).strip()
    deep = "/".join(["folder z długą polską nazwą żółć"] * 4)
    files = {f"data/Dokumenty/{deep}/plik.bin": os.urandom(300_000), "data/inny.bin": os.urandom(100_000)}
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    assert len(str(root).encode("utf-8")) > par2.SHORT_ROOT
    assert len(str(root / next(iter(files))).encode("utf-8")) > 260  # w tym folderze par2 by nie naprawił
    with pytest.raises(DiscError, match="PAR2 objął 1 z 2"):  # w długim folderze par2 nie otworzy pliku
        par2.create(root, par2.plan_sets(layout.par2_inputs(root), 15), Reporter())
    shutil.rmtree(root / "par2")
    with par2.short_root(root) as base:  # przez krótką literę — tak jak naprawa
        assert len(str(base)) == 3
        par2.create(base, par2.plan_sets(layout.par2_inputs(base), 15), Reporter())
        layout.write_sums(base)
    damaged = root / next(iter(files))
    data = bytearray(damaged.read_bytes())
    data[1000] ^= 0xFF
    damaged.write_bytes(bytes(data))
    before = __import__("ctypes").windll.kernel32.GetLogicalDrives()
    result = par2.repair(root, Reporter())
    assert result.lost == [] and damaged.read_bytes() == files[next(iter(files))]
    assert __import__("ctypes").windll.kernel32.GetLogicalDrives() == before  # litera zwolniona
