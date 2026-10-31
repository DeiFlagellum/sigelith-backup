"""Testy emulacyjne: cały cykl płyty archiwalnej na obrazie zamontowanym jak płyta w napędzie.

Nagrywarka jest tylko w końcowym teście (jedna płyta M-DISC), więc wszystko poza samym
zapisem sprawdzamy tutaj, na możliwie prawdziwym przebiegu:

kopia szyfrowana z dużym plikiem we fragmentach, tysiącem drobnych plików, polskimi
nazwami, pustym plikiem i za długą nazwą → pełna pieczęć z podpisami „2 z 3” → płyta
z katalogiem wcześniejszej płyty → obraz BD-R → zamontowanie → sprawdzenie → wpis do rejestru →
„starzenie” obrazu (zepsute bajty w danych i w danych naprawczych) → zamontowanie →
wykrycie → kopia płyty do folderu (jak w README) → naprawa PAR2 → sprawdzenie kopii.
"""

from __future__ import annotations

import os
import random
import shutil
import stat
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from test_disc import _backup, _complete, _sha, beattime, short_folder, small_chunks  # noqa: F401 — fixture

from cleanvault import chunks, fileproof, proof
from cleanvault.crypto import PasswordKeyring
from cleanvault.disc import export, image, layout, media, par2, register, restore, verify
from cleanvault.engine import Reporter


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="IMAPI2 i montowanie obrazu są tylko w Windows"),
    pytest.mark.skipif(not chunks.AVAILABLE, reason="brak skompilowanego FastCDC"),
]
PASSWORD = "Bardzo-dlugie-haslo-kopii-2026!"
LABEL = "SGL-20261026-002"


@pytest.fixture()
def plain_dir():
    """Folder ze zwykłymi uprawnieniami — z folderu pytesta Windows montuje obraz bez litery."""
    folder = Path(tempfile.gettempdir()) / f"sigelith-emulation-{uuid.uuid4().hex[:12]}"
    folder.mkdir()
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def _realistic_source(tmp_path: Path) -> tuple[Path, dict[str, bytes]]:
    rng = random.Random(2026)
    source = tmp_path / "Dokumenty"
    files: dict[str, bytes] = {
        "Zdjęcia z wakacji/żółw na plaży.jpg": rng.randbytes(700_000),
        "Umowy/umowa najmu – kopia.pdf": rng.randbytes(120_000),
        "Film/nagranie.mp4": rng.randbytes(3 * 1024 * 1024),     # zapis fragmentami
        "Notatki/pusty.txt": b"",
        "ż" * 130 + ".txt": b"dluga nazwa",                      # trafi do archiwum tar
    }
    for number in range(1_000):
        files[f"Projekty/kod/moduł_{number:04d}.py"] = rng.randbytes(rng.randint(50, 4_000))
    for rel, data in files.items():
        path = source / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return source, files


def _damage(iso: Path, offsets: list[int]) -> None:
    """„Starzenie” płyty: każdy wskazany bajt odwrócony (jak zły odczyt sektora po latach)."""
    os.chmod(iso, stat.S_IREAD | stat.S_IWRITE)
    with open(iso, "r+b") as handle:
        for offset in offsets:
            handle.seek(offset)
            value = handle.read(1)
            handle.seek(offset)
            handle.write(bytes([value[0] ^ 0xFF]))


def _offset_of(iso: Path, content: bytes) -> int:
    data = iso.read_bytes()
    found = data.find(content[:256])
    assert found > 0, "treść pliku nie leży w obrazie w jednym kawałku"
    return found


def test_disc_lifecycle_on_an_emulated_drive(tmp_path, beattime, small_chunks, plain_dir):  # noqa: F811
    # 1. kopia szyfrowana z pełną pieczęcią
    source, files = _realistic_source(tmp_path)
    keyring = PasswordKeyring(PASSWORD)
    destination = tmp_path / "kopia"
    version = _backup(source, destination, keyring)
    _complete(beattime, destination / version)

    # 2. płyta z katalogiem wcześniejszej płyty; szacunek nie mniejszy niż wynik
    reg = register.Register(tmp_path / "rejestr")
    reg.add(register.DiscRecord("SGL-20261020-001", 1, "2026-10-20T10:00:00Z", "bd-r", 1, 3),
            [("Dokumenty/stary.txt", 3, "d" * 64)])
    plan = export.plan_version(destination, version, keyring=keyring)
    estimate = export.estimate_bytes(plan)
    staged = export.stage(plan, tmp_path / "plyta", LABEL, keyring, Reporter(), catalog=reg,
                          client=proof.BeatTimeClient())
    assert estimate >= layout.footprint((rel, os.stat(staged.root / rel).st_size) for rel in layout.walk(staged.root))
    assert staged.info["tar"] == [{"path": "data/LONG-PATHS.tar", "files": 1}]

    # 3. obraz BD-R, zamontowany jak płyta: wszystko się zgadza
    capacity = media.by_key("bd-r").sectors
    built = image.build_iso(staged.root, plain_dir / f"{LABEL}.iso", LABEL, capacity, Reporter())
    assert image.udf_info(built.path)["label"] == LABEL
    with image.mounted(built.path) as drive:
        check = verify.verify_disc(drive, Reporter(), sums_sha256=staged.sums_sha256)
        assert check.ok, check.describe()
        assert check.seal.proven and check.seal.bitcoin and check.seal.content_matches and check.seal.proofs_ok
        assert check.seal.signatures == 3
        for rel, data in list(files.items())[:20]:
            if len(rel.rsplit("/", 1)[-1]) <= layout.MAX_NAME:
                assert (drive / "data" / "Dokumenty" / rel).read_bytes() == data
        # przywracanie prosto z napędu: plik luzem, plik z archiwum długich nazw, dowód pliku
        reader = restore.DiscReader(drive)
        wanted = [f"Dokumenty/{rel}" for rel in ("Film/nagranie.mp4", "ż" * 130 + ".txt", "Notatki/pusty.txt")]
        result = restore.DiscRestore(tmp_path / "odzysk").run(reader, wanted, Reporter())
        assert result.ok and result.files_done == 3, result.errors
        for key in wanted:
            assert (tmp_path / "odzysk" / key).read_bytes() == files[key.partition("/")[2]]
        document = reader.file_proof("Dokumenty/Film/nagranie.mp4")
        assert fileproof.problems(document, _sha(files["Film/nagranie.mp4"]), len(files["Film/nagranie.mp4"])) == []

    # 4. wpis do rejestru
    reg.add(register.DiscRecord(LABEL, reg.next_number(), staged.info["created"], "bd-r", staged.files,
                                staged.data_bytes, built.sha256, built.size, staged.sums_sha256, mdisc=True,
                                source={"kind": "version", "version": version},
                                seal={"kind": "statement", "status": "complete"}), staged.entries)
    assert reg.find(LABEL).next_check.year == int(staged.info["created"][:4]) + 2

    # 5. „starzenie”: zepsute bajty w zdjęciu, w filmie i w pliku danych naprawczych
    photo = files["Zdjęcia z wakacji/żółw na plaży.jpg"]
    movie = files["Film/nagranie.mp4"]
    recovery = sorted(p for p in (staged.root / "par2").iterdir() if ".vol" in p.name)[0].read_bytes()
    _damage(built.path, [_offset_of(built.path, photo) + 1_000, _offset_of(built.path, photo) + 400_000,
                         _offset_of(built.path, movie) + 2_000_000, _offset_of(built.path, recovery) + 5_000])

    # 6. sprawdzenie wykrywa uszkodzenia; kopia płyty do folderu i naprawa jak w README
    copy = tmp_path / "kopia-plyty"
    with image.mounted(built.path) as drive:
        damaged = verify.verify_disc(drive, Reporter(), sums_sha256=staged.sums_sha256)
        assert not damaged.ok and "data/Dokumenty/Zdjęcia z wakacji/żółw na plaży.jpg" in damaged.bad
        assert "data/Dokumenty/Film/nagranie.mp4" in damaged.bad
        assert any(rel.startswith("par2/") for rel in damaged.bad)
        shutil.copytree(drive, copy)
    repaired = par2.repair(copy, Reporter())
    assert repaired.lost == [], repaired
    again = verify.verify_disc(copy, Reporter(), sums_sha256=staged.sums_sha256)
    assert again.intact and again.ok, again.describe()
    assert (copy / "data" / "Dokumenty" / "Zdjęcia z wakacji" / "żółw na plaży.jpg").read_bytes() == photo
    reg.record_check(LABEL, again.ok, again.describe())
    assert reg.find(LABEL).checks[-1]["ok"] is True


def test_contents_bigger_than_a_dvd_are_refused_before_burning(tmp_path, plain_dir):
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "duzy.bin").write_bytes(b"\0")
    with open(root / "data" / "duzy.bin", "r+b") as handle:  # 5 GB bez zapisywania 5 GB na dysk
        handle.truncate(5_000_000_000)
    with pytest.raises(image.DiscError):
        image.build_iso(root, plain_dir / "dvd.iso", "SGL-DVD", media.by_key("dvd+r").sectors, Reporter())
    assert not (plain_dir / "dvd.iso").exists()


def test_encrypted_disc_on_an_emulated_drive(tmp_path, beattime, small_chunks, plain_dir):  # noqa: F811
    """Płyta szyfrowana z kopii szyfrowanej: obraz BD-R zamontowany jak płyta — bez hasła cała
    i z pieczęcią, z hasłem także treść; plik prosto z napędu odszyfrowuje program age z płyty."""
    import subprocess

    from cleanvault import age, proof
    from cleanvault.disc import encryption

    source, files = _realistic_source(tmp_path)
    destination = tmp_path / "kopia"
    keyring = PasswordKeyring(PASSWORD)
    version = _backup(source, destination, keyring)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version, keyring=keyring)
    disc_key = encryption.DiscEncryption(encryption.generate_password())
    staged = export.stage(plan, tmp_path / "plyta", LABEL, keyring, Reporter(), encryption=disc_key,
                          client=proof.BeatTimeClient())
    built = image.build_iso(staged.root, plain_dir / f"{LABEL}.iso", LABEL, media.by_key("bd-r").sectors, Reporter())
    with image.mounted(built.path) as drive:
        locked = verify.verify_disc(drive, Reporter(), sums_sha256=staged.sums_sha256)
        assert locked.ok and locked.seal.needs_password and locked.seal.signatures == 3
        opened = verify.verify_disc(drive, Reporter(), sums_sha256=staged.sums_sha256, password=disc_key.password)
        assert opened.ok and opened.seal.content_matches and opened.seal.proofs_ok, opened.describe()
        key = plain_dir / "key.txt"
        key.write_bytes(age.identity_file(encryption.open_key(drive, disc_key.password), "2026-10-26T12:00:00Z"))
        out = plain_dir / "nagranie.mp4"
        tool = drive / "tools" / "age" / "windows-x64" / "age.exe"
        subprocess.run([str(tool), "-d", "-i", str(key), "-o", str(out),
                        str(drive / "data" / "Dokumenty" / "Film" / "nagranie.mp4.age")],
                       check=True, capture_output=True, timeout=60)
        assert out.read_bytes() == files["Film/nagranie.mp4"]
        # przywracanie z napędu programem, z hasłem płyty
        reader = restore.DiscReader(drive, disc_key.password)
        wanted = [f"Dokumenty/{rel}" for rel in ("Film/nagranie.mp4", "ż" * 130 + ".txt")]
        result = restore.DiscRestore(plain_dir / "odzysk").run(reader, wanted, Reporter())
        assert result.ok and result.files_done == 2, result.errors
        for key in wanted:
            assert (plain_dir / "odzysk" / key).read_bytes() == files[key.partition("/")[2]]
