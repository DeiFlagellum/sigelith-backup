"""Płyty archiwalne: dane naprawcze PAR2, narzędzia na płycie, archiwum tar (cleanvault/disc).

Najważniejsze: uszkodzony plik na płycie da się odtworzyć dołączonym programem par2;
zestawy mieszczą się w limitach formatu i nie marnują miejsca na drobnych plikach;
szacunek miejsca nigdy nie jest mniejszy niż to, co naprawdę trafia na płytę; pliki
o za długich nazwach albo ścieżkach nie zatrzymują płyty, tylko trafiają do tar.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from test_disc import LABEL, _backup, _complete, _sha, beattime, short_folder  # noqa: F401 — fixture

from cleanvault.disc import DiscError, export, layout, par2, readme
from cleanvault.engine import Reporter
from cleanvault.paths import long_path, resource_path


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()

TOOLS = resource_path("assets", "disc-tools")


def _files(root: Path, sizes: dict[str, int]) -> list[tuple[str, int]]:
    for rel, size in sizes.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(os.urandom(size))
    return list(sizes.items())


def _flip(path: Path, offset: int) -> None:
    data = bytearray(path.read_bytes())
    data[offset] ^= 0xFF
    path.write_bytes(bytes(data))


# ------------------------------------------------------------------ narzędzia


def test_disc_tools_are_the_verified_release_files():
    """Sumy z SOURCES.txt — pliki pobrane z wydania i sprawdzone z sumami opublikowanymi przy nim;
    linuksowe par2 zbudowane przez nas statycznie z musl (src/build-par2-linux.sh), bez glibc."""
    text = (TOOLS / "SOURCES.txt").read_text(encoding="utf-8")
    listed = {}
    for section in text.split("SHA-256 of the files in this folder:")[1:]:  # par2, age, specyfikacje formatów
        for line in section.split("\n\n", 1)[0].splitlines():
            parts = line.split()
            if len(parts) == 2:
                listed[parts[1]] = parts[0]
    assert set(listed) == {"par2/windows-x64/par2.exe", "par2/windows-arm64/par2.exe", "par2/linux-x64/par2",
                           "par2/linux-arm64/par2", "par2/macos/par2", "src/par2cmdline-turbo-1.5.0.tar.xz",
                           "src/par2cmdline-turbo-1.5.0-tag.tar.gz",
                           "par2/MUSL-COPYRIGHT", "src/build-par2-linux.sh", "src/musl-1.2.6.tar.gz",
                           *(f"src/musl-1.2.6-alpine/{name}" for name in (
                               "APKBUILD", "handle-aux-at_base.patch",
                               "0001-add-stub-for-pthread_mutexattr_setprioceiling.patch",
                               "fix-loongarch64-zero-len-extcontext.patch", "CVE-2026-6042.patch", "CVE-2026-40200.patch",
                               "CVE-2026-107891.patch", "__stack_chk_fail_local.c")),
                           "age/windows-x64/age.exe", "age/linux-x64/age", "age/linux-arm64/age", "age/macos-arm64/age",
                           "age/macos-x64/age", "age/LICENSE", "age/THIRD-PARTY.txt", "src/age-v1.3.2-source.tar.gz",
                           "par2/PAR2-SPECIFICATION-2.0.html", "age/AGE-SPECIFICATION-v1.1.0.md"}
    for rel, digest in listed.items():
        assert _sha((TOOLS / rel).read_bytes()) == digest, rel
    on_disk = {rel for rel in layout.walk(TOOLS) if rel != "SOURCES.txt"} - {"par2/COPYING", "par2/AUTHORS"}
    assert on_disk == set(listed)  # nic poza sprawdzonymi plikami
    assert (TOOLS / "par2" / "COPYING").read_text(encoding="utf-8").lstrip().startswith("GNU GENERAL PUBLIC LICENSE")
    assert (TOOLS / "age" / "LICENSE").read_text(encoding="utf-8").startswith("Copyright 2019 The age Authors")
    for name in ("linux-x64", "linux-arm64"):  # bez glibc: ani GLIBC_TUNABLES, ani gconv
        program = (TOOLS / "par2" / name / "par2").read_bytes()
        assert program.startswith(b"\x7fELF") and b"GLIBC_TUNABLES" not in program and b"gconv" not in program
    assert "MIT license" in (TOOLS / "par2" / "MUSL-COPYRIGHT").read_text(encoding="utf-8")
    # specyfikacje formatów: dokumenty z licencją pozwalającą je rozpowszechniać (FDL — tekst w dokumencie)
    spec = (TOOLS / "par2" / "PAR2-SPECIFICATION-2.0.html").read_bytes()
    assert b"Parity Volume Set Specification 2.0" in spec and b"GNU Free Documentation License" in spec
    assert (TOOLS / "age" / "AGE-SPECIFICATION-v1.1.0.md").read_text(encoding="utf-8").startswith("# age")


def test_public_snapshot_lets_through_only_the_verified_par2_programs(tmp_path):
    """Migawka publiczna zakazuje .exe — wyjątek tylko dla par2 i age o sumie z SOURCES.txt."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import publish_public

    tools = tmp_path / "assets" / "disc-tools"
    shutil.copytree(TOOLS, tools)
    (tmp_path / "obcy.exe").write_bytes(b"MZ")

    def forbidden() -> list[str]:
        return [p for p in publish_public.check(tmp_path) if p.startswith("zakazany typ pliku")]

    assert forbidden() == ["zakazany typ pliku: obcy.exe"]
    (tools / "par2" / "windows-x64" / "par2.exe").write_bytes(b"MZ podmieniony")
    (tools / "age" / "windows-x64" / "age.exe").write_bytes(b"MZ podmieniony")
    problems = forbidden()
    assert len(problems) == 3 and [p for p in problems if p.endswith(("par2.exe", "age.exe"))] == problems[:2]


# --------------------------------------------------------------------- zestawy


def test_sets_respect_the_block_limit_and_alignment():
    files = [(f"data/f{i:05d}.bin", 3_000_000 + i) for i in range(9_000)]  # ok. 27 GB
    sets = par2.plan_sets(files)
    assert sum(len(s.files) for s in sets) == len(files)
    for item in sets:
        assert item.source_blocks <= par2.MAX_BLOCKS
        assert item.block_size % 4 == 0 and item.block_size % par2.BLOCK_ALIGN == 0
        assert item.recovery_blocks >= item.source_blocks * par2.DEFAULT_REDUNDANCY / 100
        assert item.recovery_blocks % item.recovery_files == 0 and item.recovery_files <= 31
    # dane naprawcze to ok. 15% danych — bloki nie marnują miejsca na każdym pliku
    data = sum(size for _path, size in files)
    recovery = sum(s.recovery_blocks * s.block_size for s in sets)
    assert recovery < data * 0.17


def test_huge_files_get_their_own_set_and_small_files_a_smaller_block():
    files = [("data/film.mkv", 20_000_000_000)] + [(f"data/maly/{i}.txt", 900) for i in range(5_000)]
    files += [(f"data/zdjecia/{i}.jpg", 4_000_000) for i in range(500)]
    sets = par2.plan_sets(files)
    huge = [s for s in sets if [p for p, _ in s.files] == ["data/film.mkv"]]
    assert len(huge) == 1 and huge[0].source_blocks <= par2.HUGE_BLOCKS
    small = [s for s in sets if all(p.startswith("data/maly/") for p, _ in s.files)]
    normal = [s for s in sets if all(p.startswith("data/zdjecia/") for p, _ in s.files)]
    assert small and normal and small[0].block_size < normal[0].block_size
    # 5000 drobnych plików nie kosztuje 5000 dużych bloków
    assert sum(s.recovery_blocks * s.block_size for s in small) < 200_000_000


def test_empty_files_and_zero_redundancy_need_no_sets():
    assert par2.plan_sets([("data/pusty.txt", 0)]) == []
    assert par2.plan_sets([("data/a.txt", 10)], redundancy=0) == []


# --------------------------------------------------------- tworzenie i naprawa


def test_damaged_file_is_found_and_repaired(tmp_path):
    root = tmp_path / "plyta"
    files = _files(root, {"data/Zdjęcia/żółw.bin": 300_000, "data/faktura.bin": 70_000,
                          "README.txt": 500, "data/pusty.txt": 0})
    sets = par2.plan_sets(files)
    par2.create(root, sets, Reporter())
    assert par2.verify(root, Reporter()).ok
    # szacunek miejsca nie jest mniejszy niż to, co powstało
    actual = sum(os.stat(root / rel).st_size for rel in layout.walk(root) if rel.startswith("par2/"))
    assert actual <= sum(s.estimate() for s in sets)

    original = (root / "data/Zdjęcia/żółw.bin").read_bytes()
    _flip(root / "data/Zdjęcia/żółw.bin", 5_000)
    _flip(root / "data/Zdjęcia/żółw.bin", 200_000)
    check = par2.verify(root, Reporter())
    assert not check.ok and check.repairable and not check.lost
    assert par2.repair(root, Reporter()).lost == []
    assert (root / "data/Zdjęcia/żółw.bin").read_bytes() == original
    assert not [rel for rel in layout.walk(root) if rel.endswith(".1")], "kopie uszkodzonych plików sprzątnięte"
    assert par2.verify(root, Reporter()).ok


def test_damage_beyond_the_recovery_data_is_reported(tmp_path):
    root = tmp_path / "plyta"
    files = _files(root, {"data/a.bin": 400_000})
    par2.create(root, par2.plan_sets(files), Reporter())
    (root / "data/a.bin").write_bytes(os.urandom(400_000))
    check = par2.verify(root, Reporter())
    assert check.lost and not check.ok


def test_cancel_stops_par2(tmp_path):
    root = tmp_path / "plyta"
    files = _files(root, {"data/a.bin": 2_000_000})
    reporter = Reporter(is_cancelled=lambda: True)
    with pytest.raises(Exception, match="przerwana"):
        par2.create(root, par2.plan_sets(files), reporter)


# ------------------------------------------------------------- cała płyta


def test_disc_carries_par2_tools_and_sums_over_everything(tmp_path, beattime):  # noqa: F811
    destination = tmp_path / "kopia"
    source = tmp_path / "Dokumenty"
    (source / "Umowy").mkdir(parents=True)
    (source / "Umowy" / "umowa.bin").write_bytes(os.urandom(250_000))
    (source / "notatka.txt").write_text("notatka", encoding="utf-8")
    version = _backup(source, destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    root = staged.root

    # narzędzia: te same pliki co w programie; age tylko na płycie szyfrowanej
    on_disc = set(layout.walk(root / "tools"))
    assert on_disc == {rel for rel in layout.walk(TOOLS) if not rel.startswith(("age/", "src/age-"))}
    for rel in on_disc:
        assert (root / "tools" / rel).read_bytes() == (TOOLS / rel).read_bytes()
    # PAR2 obejmuje dane, pieczęć, opis i narzędzia; SHA256SUMS — wszystko
    assert par2.index_files(root) and par2.verify(root, Reporter()).ok
    sums = layout.read_sums((root / "SHA256SUMS").read_bytes())
    assert set(sums) == set(layout.walk(root)) - {"SHA256SUMS"}
    assert any(rel.startswith("par2/") for rel in sums) and "tools/par2/windows-x64/par2.exe" in sums
    info = layout.read_info(root)
    assert info["par2"]["redundancy"] == par2.DEFAULT_REDUNDANCY and info["tar"] == []

    # szacunek przed zapisem nie jest mniejszy niż płyta po zapisie
    sizes = [(rel, os.stat(root / rel).st_size) for rel in layout.walk(root)]
    assert export.estimate_bytes(plan) >= layout.footprint(sizes)

    # uszkodzony plik z płyty wraca z danych naprawczych
    damaged = root / "data" / "Dokumenty" / "Umowy" / "umowa.bin"
    original = damaged.read_bytes()
    _flip(damaged, 1_000)
    assert par2.repair(root, Reporter()).lost == []
    assert damaged.read_bytes() == original

    text = (root / "README.txt").read_text(encoding="utf-8-sig")
    assert "JAK NAPRAWIĆ USZKODZONE PLIKI" in text and "HOW TO REPAIR DAMAGED FILES" in text
    assert "& .\\tools\\par2\\windows-x64\\par2.exe repair -B. $_.FullName }" in text
    assert "(punkt 3) i nagraj dane na nową płytę" in text


def test_long_names_and_paths_go_into_a_tar_archive(tmp_path, beattime):  # noqa: F811
    destination = tmp_path / "kopia"
    source = tmp_path / "Dokumenty"
    long_name = "ż" * 130 + ".txt"                      # za długa nazwa dla UDF
    deep = "/".join(["folder-" + "x" * 50] * 4)           # każda nazwa krótka, ścieżka za długa dla Windows
    files = {long_name: b"dluga nazwa", f"{deep}/plik.txt": b"gleboko", "zwykly.txt": b"zwykly"}
    for rel, data in files.items():
        path = Path(long_path(source / rel))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    version = _backup(source, destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    assert plan.long_names == [f"Dokumenty/{long_name}"]

    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    root = staged.root
    info = layout.read_info(root)
    assert info["tar"] == [{"path": "data/LONG-PATHS.tar", "files": 2}] and info["files"] == 3
    with tarfile.open(root / "data" / "LONG-PATHS.tar") as archive:
        members = {m.name: archive.extractfile(m).read() for m in archive.getmembers()}
    assert members == {f"Dokumenty/{long_name}": b"dluga nazwa", f"Dokumenty/{deep}/plik.txt": b"gleboko"}
    assert (root / "data" / "Dokumenty" / "zwykly.txt").read_bytes() == b"zwykly"
    assert not (root / ".sigelith-packing").exists()
    assert all(len(str(root)) + 1 + len(rel) <= 260 for rel in layout.walk(root))
    # dowody obejmują też pliki z archiwum — klucze jak w spisie wersji
    keys = [json.loads(line)["path"] for line in (root / "seal" / "file-proofs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(keys) == sorted(f"Dokumenty/{rel}" for rel in files)
    assert par2.verify(root, Reporter()).ok
    text = (root / "README.txt").read_text(encoding="utf-8-sig")
    assert "tar -xf E:\\data\\LONG-PATHS.tar" in text and "(2 pliki)" in text and "(2 files)" in text
    assert b"\r\n" in (root / "README.txt").read_bytes()  # Notatnik ze starszego Windows nie zna samego LF


def test_par2_works_when_the_disc_folder_has_polish_letters(tmp_path):
    """par2 otwiera plik listy w stronie kodowej ANSI — lista leży więc w folderze płyty
    pod nazwą ASCII i jest podana ścieżką względną (profil „Michał” psuł %TEMP%)."""
    root = tmp_path / "Płyta Michała"
    files = _files(root, {"data/Zdjęcia/żółw.bin": 120_000, "data/faktura.bin": 30_000})
    par2.create(root, par2.plan_sets(files), Reporter())
    assert par2.verify(root, Reporter()).ok and not (root / par2.LIST_NAME).exists()


def test_a_file_par2_does_not_take_stops_the_disc(tmp_path):
    """par2 pomija plik, którego nie otworzy, i kończy się sukcesem — liczymy objęte pliki."""
    root = tmp_path / "plyta"
    files = _files(root, {"data/a.bin": 40_000, "data/b.bin": 40_000})
    sets = par2.plan_sets(files)
    (root / "data" / "b.bin").unlink()
    with pytest.raises(DiscError, match="1 z 2"):
        par2.create(root, sets, Reporter())


def test_cancel_kills_a_running_par2(tmp_path):
    root = tmp_path / "plyta"
    files = _files(root, {"data/duzy.bin": 60_000_000})
    calls = []

    def cancelled() -> bool:  # pierwsze pytanie przed uruchomieniem par2, kolejne w trakcie
        calls.append(1)
        return len(calls) > 2

    with pytest.raises(Exception, match="przerwana"):
        par2.create(root, par2.plan_sets(files), Reporter(is_cancelled=cancelled))
    assert len(calls) > 2


def test_failed_rebuild_keeps_the_old_recovery_files(tmp_path, monkeypatch):
    root = tmp_path / "plyta"
    files = _files(root, {"data/a.bin": 200_000})
    par2.create(root, par2.plan_sets(files), Reporter())
    layout.write_info(root, {"format": layout.FORMAT, "par2": {"redundancy": 15}})
    layout.write_sums(root)
    first = next(p for p in (root / "par2").iterdir() if ".vol" in p.name)
    _flip(first, 100)  # uszkodzony plik naprawczy → program chce odtworzyć dane naprawcze
    before = sorted(p.name for p in (root / "par2").iterdir())

    def broken(*_args, **_kwargs):
        raise DiscError("par2 padł")

    monkeypatch.setattr(par2, "create", broken)
    with pytest.raises(DiscError):
        par2._rebuild_recovery_files(root, Reporter())
    assert sorted(p.name for p in (root / "par2").iterdir()) == before
    assert not (root / par2.REBUILD_DIR).exists()


def test_a_long_working_folder_is_refused(tmp_path, beattime):  # noqa: F811
    destination = tmp_path / "kopia"
    source = tmp_path / "Dokumenty"
    source.mkdir()
    (source / "a.txt").write_text("a", encoding="utf-8")
    version = _backup(source, destination)
    target = tmp_path / ("x" * (layout.MAX_ROOT - len(str(tmp_path)) + 1))
    with pytest.raises(DiscError):
        export.stage(export.plan_version(destination, version), target, LABEL, None, Reporter())


def test_readme_with_par2_fits_a_text_window_in_every_language():
    info = {
        "format": layout.FORMAT, "label": LABEL, "created": "2026-10-26T14:03:00Z",
        "generator": "Sigelith Backup 3.0.0", "source": {"kind": "version", "version": "2026-10-20_@512"},
        "files": 1234, "bytes": 12_345_678_901, "data": "data", "sums": "SHA256SUMS", "seal": None,
        "tar": [{"path": "data/LONG-PATHS.tar", "files": 1234}],
        "par2": {"dir": "par2", "redundancy": 15, "program": par2.PROGRAM, "tools": "tools/par2"},
    }
    text = readme.readme_text(info)
    # polecenia naprawy dla Windows i dla Linuksa/macOS w każdym z trzech języków
    assert text.count("par2\\[0-9][0-9][0-9].par2") == 3 and text.count("par2/[0-9][0-9][0-9].par2") == 3
    assert "15 % der" in text and "(15% danych płyty)" in text
    assert [line for line in text.splitlines() if len(line) > 80 and "https://" not in line] == []


def test_par2_is_the_bundled_windows_program():
    assert par2.executable().is_file()
    assert hashlib.sha256(par2.executable().read_bytes()).hexdigest() == _sha(
        (TOOLS / "par2" / "windows-x64" / "par2.exe").read_bytes())


def test_par2_program_errors_are_not_taken_for_the_state_of_the_disc(tmp_path, monkeypatch):
    """Kody 0–2 opisują płytę (cała, do naprawy, nie do naprawy); od 3 w górę to błąd
    samego programu (argumenty, pamięć, dysk) — nie wolno go podać jako stanu płyty."""
    root = tmp_path / "plyta"
    (root / "par2").mkdir(parents=True)
    for name in ("001.par2", "002.par2", "003.par2"):
        (root / "par2" / name).write_bytes(b"")
    codes = iter([0, 1, 2])
    monkeypatch.setattr(par2, "_run", lambda *_args: (next(codes), "", None))
    check = par2.verify(root, Reporter())
    assert (check.intact, check.repairable, check.lost) == (["par2/001.par2"], ["par2/002.par2"], ["par2/003.par2"])
    assert not check.ok
    codes = iter([0, 5, 0])  # 5: naprawa nieudana
    assert par2.repair(root, Reporter()).lost == ["par2/002.par2"]
    monkeypatch.setattr(par2, "_run", lambda *_args: (3, "Out of memory", None))
    with pytest.raises(DiscError, match="kod 3"):
        par2.verify(root, Reporter())
    with pytest.raises(DiscError, match="kod 3"):
        par2.repair(root, Reporter())


def test_recovery_files_per_set_follow_the_cost_of_repeated_descriptions():
    """Każdy plik naprawczy powtarza opis wszystkich plików zestawu: przy tysiącach drobnych
    plików cztery pliki naprawcze ważyły trzy razy więcej niż same dane — wtedy jeden plik."""
    small = par2.plan_sets([(f"data/listy/{n:05d}.txt", 2048) for n in range(17_000)])
    assert len(small) == 1 and small[0].recovery_files == 1
    item = small[0]
    four = par2.Par2Set(item.name, item.block_size, item.files, item.source_blocks,
                        -(-item.recovery_blocks // 4) * 4, 4)
    assert item.estimate() * 2 < four.estimate()
    films = par2.plan_sets([(f"data/filmy/{n:02d}.mp4", 1_000_000_000) for n in range(24)])
    assert films and all(film.recovery_files == par2.RECOVERY_FILES for film in films)


def test_an_error_while_par2_runs_does_not_leave_it_running(tmp_path, monkeypatch):
    """Nie tylko przerwanie: każdy wyjątek w pętli postępu musi zamknąć par2."""
    root = tmp_path / "plyta"
    files = _files(root, {"data/duzy.bin": 60_000_000})
    started: list[subprocess.Popen] = []
    real = subprocess.Popen

    def spy(*args, **kwargs):
        started.append(real(*args, **kwargs))
        return started[-1]

    calls = []

    def broken() -> bool:  # pierwsze pytanie przed uruchomieniem par2, drugie w trakcie
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("okno postępu już zamknięte")
        return False

    monkeypatch.setattr(par2.subprocess, "Popen", spy)
    with pytest.raises(RuntimeError):
        par2.create(root, par2.plan_sets(files), Reporter(is_cancelled=broken))
    assert len(started) == 1 and started[0].returncode is not None
