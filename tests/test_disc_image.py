"""Obraz płyty UDF 2.01 przez IMAPI2 wbudowane w Windows (cleanvault/disc/image.py).

Najważniejsze: obraz to UDF 2.01 z etykietą płyty; zamontowany w Windows pokazuje
dokładnie te pliki, które były w folderze roboczym (zgadza się każdy wiersz
SHA256SUMS); suma obrazu policzona przy zapisie zgadza się z plikiem; za duża
zawartość i za długie nazwy nie dają po cichu złego obrazu; budowa działa też
w wątku roboczym, w którym program nie zainicjował COM.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

import pytest
from test_disc import LABEL, _backup, _complete, _sha, beattime, short_folder  # noqa: F401 — fixture

from cleanvault.disc import DiscError, export, image, layout, media
from cleanvault.engine import Reporter

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="IMAPI2 jest tylko w Windows")
BD_R = media.by_key("bd-r").sectors


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


@pytest.fixture()
def plain_dir():
    """Folder ze zwykłymi uprawnieniami: z folderu tymczasowego pytesta (dostęp tylko dla
    właściciela) Windows montuje obraz bez litery napędu — tak samo jak z ``mkdtemp``."""
    folder = Path(tempfile.gettempdir()) / f"sigelith-disc-test-{uuid.uuid4().hex[:12]}"
    folder.mkdir()
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def _staged(tmp_path: Path, fake) -> Path:
    source = tmp_path / "Dokumenty"
    (source / "Zdjęcia z wakacji").mkdir(parents=True)
    (source / "Zdjęcia z wakacji" / "żółw na plaży.bin").write_bytes(os.urandom(200_000))
    (source / "faktura 2026.txt").write_text("faktura", encoding="utf-8")
    destination = tmp_path / "kopia"
    version = _backup(source, destination)
    _complete(fake, destination / version)
    plan = export.plan_version(destination, version)
    return export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter()).root


def test_image_is_udf_2_01_with_the_disc_label_and_the_exact_files(tmp_path, beattime, plain_dir):  # noqa: F811
    root = _staged(tmp_path, beattime)
    built = image.build_iso(root, plain_dir / "plyta.iso", LABEL, BD_R, Reporter())
    data = built.path.read_bytes()
    assert built.sha256 == _sha(data) and built.size == len(data) and built.size % media.SECTOR == 0
    assert not (plain_dir / "plyta.iso.part").exists()
    assert image.udf_info(built.path) == {"domain": "*OSTA UDF Compliant", "revision": 0x201, "label": LABEL}

    with image.mounted(built.path) as drive:
        sums = layout.read_sums((drive / "SHA256SUMS").read_bytes())
        assert set(sums) == set(layout.walk(drive)) - {"SHA256SUMS"}
        for rel, digest in sums.items():
            assert _sha((drive / rel).read_bytes()) == digest, rel
        rel = "data/Dokumenty/faktura 2026.txt"
        assert abs(os.stat(drive / rel).st_mtime - os.stat(root / rel).st_mtime) < 2


def test_contents_larger_than_the_disc_are_refused(tmp_path):
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "a.bin").write_bytes(os.urandom(300_000))
    with pytest.raises(DiscError):
        image.build_iso(root, tmp_path / "plyta.iso", LABEL, 100, Reporter())
    assert not (tmp_path / "plyta.iso").exists() and not (tmp_path / "plyta.iso.part").exists()


def test_a_name_longer_than_udf_keeps_is_refused_before_imapi_cuts_it(tmp_path):
    """IMAPI2 bez ostrzeżenia obcina nazwy do 127 znaków (sprawdzone 26.10) — obraz nie powstaje."""
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / ("a" * 124 + ".txt")).write_text("x", encoding="utf-8")  # 128 znaków
    with pytest.raises(DiscError, match="127"):
        image.build_iso(root, tmp_path / "plyta.iso", LABEL, BD_R, Reporter())


def test_cancel_leaves_no_partial_image(tmp_path):
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "a.bin").write_bytes(os.urandom(10_000_000))
    read: list[int] = []
    reporter = Reporter(on_bytes=read.append, is_cancelled=lambda: bool(read))
    with pytest.raises(Exception, match="przerwana"):
        image.build_iso(root, tmp_path / "plyta.iso", LABEL, BD_R, reporter)
    assert not (tmp_path / "plyta.iso").exists() and not (tmp_path / "plyta.iso.part").exists()


_EXIT_PROBE = r"""
import sys, threading
from pathlib import Path
from PySide6.QtWidgets import QApplication
from cleanvault.disc import image
from cleanvault.engine import Reporter

app = QApplication([])
if sys.argv[3] == "prepare":
    image.prepare()
errors = []

def work():
    try:
        image.build_iso(Path(sys.argv[1]), Path(sys.argv[2]), "SGL-EXIT", 12_219_392, Reporter())
    except Exception as exc:
        errors.append(repr(exc))

worker = threading.Thread(target=work)
worker.start()
worker.join()
print("zbudowany" if not errors else errors)
"""


@pytest.mark.parametrize("mode", ["prepare", "bez-prepare"])
def test_program_closes_cleanly_after_a_disc_image_built_in_the_background(tmp_path, mode):
    """Pierwszy import comtypes w wątku roboczym wywracał program przy zamknięciu
    (0xC0000005 w qwindows.dll) — tylko z prawdziwą wtyczką okien Qt, nie „offscreen”."""
    import subprocess

    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "a.txt").write_text("a", encoding="utf-8")
    probe = tmp_path / "probe.py"
    probe.write_text(_EXIT_PROBE, encoding="utf-8")
    repo = Path(__file__).resolve().parents[1]
    env = {**os.environ, "QT_QPA_PLATFORM": "windows", "PYTHONPATH": str(repo)}
    done = subprocess.run([sys.executable, str(probe), str(root), str(tmp_path / "plyta.iso"), mode],
                          cwd=repo, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, f"kod {done.returncode:#x}: {done.stdout} {done.stderr[-500:]}"
    assert "zbudowany" in done.stdout


def test_image_builds_in_a_worker_thread_without_com(tmp_path):
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "a.txt").write_text("a", encoding="utf-8")
    outcome: list[object] = []

    def work() -> None:
        try:
            outcome.append(image.build_iso(root, tmp_path / "plyta.iso", LABEL, BD_R, Reporter()))
        except Exception as exc:  # noqa: BLE001 — błąd z wątku sprawdza test
            outcome.append(exc)

    worker = threading.Thread(target=work)
    worker.start()
    worker.join(timeout=60)
    assert len(outcome) == 1 and isinstance(outcome[0], image.DiscImage), outcome
    assert image.udf_info(outcome[0].path)["label"] == LABEL


def _powershell(command: str, iso: Path) -> str:
    """PowerShell po stronie testu — tak montuje obraz użytkownik (dwuklik w Eksploratorze);
    program montuje go sam przez virtdisk, bez PowerShell."""
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                          env={**os.environ, "SIGELITH_ISO": str(iso)}, capture_output=True, text=True, timeout=120)
    return done.stdout.strip()


def _attached(iso: Path) -> bool:
    return _powershell("(Get-DiskImage -ImagePath $env:SIGELITH_ISO).Attached", iso) == "True"


def _mount(iso: Path) -> None:
    _powershell("Mount-DiskImage -ImagePath $env:SIGELITH_ISO | Out-Null", iso)


def test_an_image_mounts_without_powershell_even_from_an_owner_only_folder(monkeypatch):
    """Montowanie przez virtdisk: bez PowerShell (zablokowany w trybie S i przez AppLocker)
    i także z folderu tylko dla właściciela (``mkdtemp``), z którego Mount-DiskImage montował
    obraz bez litery napędu."""
    import subprocess as process

    def no_processes(*args, **kwargs):
        raise AssertionError(f"program uruchomił proces: {args[0] if args else kwargs}")

    folder = Path(tempfile.mkdtemp(prefix="sgl-700-"))
    try:
        (folder / "plyta" / "data").mkdir(parents=True)
        (folder / "plyta" / "data" / "żółw.txt").write_text("treść", encoding="utf-8")
        built = image.build_iso(folder / "plyta", folder / "plyta.iso", LABEL, BD_R, Reporter())
        monkeypatch.setattr(process, "run", no_processes)
        monkeypatch.setattr(process, "Popen", no_processes)
        with image.mounted(built.path) as drive:
            assert (drive / "data" / "żółw.txt").read_text(encoding="utf-8") == "treść"
        monkeypatch.undo()
        assert not _attached(built.path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_an_image_the_user_mounted_is_checked_and_then_replaced(tmp_path, plain_dir):
    """Dwuklik w Eksploratorze montuje obraz. Sprawdzenie korzysta z tego montowania
    i odmontowuje obraz do końca; nowy obraz pod tą samą nazwą zastępuje zamontowany."""
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "a.txt").write_text("a", encoding="utf-8")
    built = image.build_iso(root, plain_dir / "plyta.iso", LABEL, BD_R, Reporter())
    try:
        _mount(built.path)
        with image.mounted(built.path) as drive:
            assert (drive / "data" / "a.txt").read_text(encoding="utf-8") == "a"
        assert not _attached(built.path)
        _mount(built.path)
        (root / "data" / "b.txt").write_text("b", encoding="utf-8")
        again = image.build_iso(root, built.path, LABEL, BD_R, Reporter())
        assert not _attached(again.path)
        assert hashlib.sha256(again.path.read_bytes()).hexdigest() == again.sha256 != built.sha256
    finally:
        image._detach(built.path)
