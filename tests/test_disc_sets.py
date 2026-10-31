"""Zestawy płyt (cleanvault/disc/sets.py): podział na płyty, części dużych plików, foldery w tar.

Najważniejsze: każda płyta zestawu mieści się na płycie i sprawdza się sama — własne sumy,
PAR2 i pieczęć z dowodami swoich plików; plik większy niż płyta wraca w całości ze swoich
części, a części z różnych płyt pochodzą z tej samej treści; folder z mnóstwem drobnych plików
idzie do tar tylko wtedy, gdy narzut naprawdę przekracza próg, i nigdy nie zasłania pliku
z kopii; rejestr wie, który plik leży na której płycie.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import random
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from test_disc import _backup, _complete, beattime, short_folder  # noqa: F401 — fixture

from cleanvault import age, proof
from cleanvault.disc import (
    DiscError,
    archive,
    encryption,
    export,
    layout,
    media,
    readme,
    register,
    sets,
    verify,
)
from cleanvault.engine import Reporter

BD = media.by_key("bd-r").usable
DISC_PASSWORD = "7KQ2M-9XRPW-4THN6-A3VJF-8DCYE"
FILM = "Dokumenty/Wideo/film.bin"


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


@pytest.fixture()
def few_tools(monkeypatch):
    """Na płytach testowych z narzędzi tylko SOURCES.txt — płyta testowa ma kilka MB, a nie 25 GB."""
    monkeypatch.setattr(export, "_tool_files", lambda encrypted: ["SOURCES.txt"])


def _synthetic(sizes: dict[str, int], seal: export.SealInfo | None = None) -> export.DiscPlan:
    """Plan bez plików na dysku — planista potrzebuje tylko kluczy i rozmiarów."""
    files = [export.SourceFile(key, Path(key), "plain", size) for key, size in sorted(sizes.items())]
    return export.DiscPlan(Path("C:/brak"), "", seal or export.SealInfo(), files)


def _keys(planned: sets.DiscSet) -> list[str]:
    return [f.key for disc in planned.discs for f in disc.files]


# ------------------------------------------------------------------- planista


def test_contents_that_fit_stay_on_one_disc():
    plan = _synthetic({f"Dokumenty/plik{n:03d}.bin": 50_000_000 for n in range(100)})
    planned = sets.plan_discs(plan, BD)
    assert planned.count == 1 and planned.discs[0].position is None
    assert planned.packed == [] and planned.split == []
    assert _keys(planned) == [f.key for f in plan.files] and planned.estimates[0] <= BD
    assert planned.discs[0].planned == (15, False)


def test_a_version_larger_than_a_disc_fills_discs_in_path_order():
    sizes = {f"Filmy/{n:03d}.mp4": 700_000_000 + n * 1_000_000 for n in range(80)}  # ok. 59 GB, z PAR2 69 GB
    planned = sets.plan_discs(_synthetic(sizes), BD)
    assert planned.count == 3 and [d.position for d in planned.discs] == [(1, 3), (2, 3), (3, 3)]
    assert all(estimate <= BD for estimate in planned.estimates)
    assert all(estimate > BD * 0.96 for estimate in planned.estimates[:-1])  # płyty pełne
    keys = _keys(planned)
    assert sorted(keys) == sorted(sizes) and len(keys) == len(set(keys))
    firsts = [disc.files[0].key for disc in planned.discs]
    assert firsts == sorted(firsts)


def test_a_file_larger_than_a_disc_is_split_into_equal_parts_on_consecutive_discs():
    sizes = {"Dokumenty/a.txt": 1_000, "Wideo/surowe.mov": 60_000_000_000, "Zdjęcia/b.jpg": 5_000_000}
    planned = sets.plan_discs(_synthetic(sizes), BD)
    assert planned.split == ["Wideo/surowe.mov"] and planned.count == 3
    parts = planned.discs[0].parts["Wideo/surowe.mov"]
    assert [p.disc for p in parts] == [1, 2, 3] and [p.number for p in parts] == [1, 2, 3]
    assert sum(p.size for p in parts) == 60_000_000_000 and parts[0].size % sets.PART_ALIGN == 0
    assert [p.offset for p in parts] == [0, parts[0].size, 2 * parts[0].size]
    assert [p.key_on_disc for p in parts] == [f"Wideo/surowe.mov.00{n}" for n in (1, 2, 3)]
    for number, disc in enumerate(planned.discs, 1):
        assert [p.number for p in disc.parts_here("Wideo/surowe.mov")] == [number]
        assert disc.data_bytes <= BD
    assert all(estimate <= BD for estimate in planned.estimates)
    assert sorted(set(_keys(planned))) == sorted(sizes)


def test_many_small_files_go_into_tar_only_when_they_cost_more_than_the_threshold():
    small = {f"Poczta/INBOX/{n:05d}.eml": 2_000 for n in range(12_000)}
    small |= {f"Poczta/Wysłane/{n:05d}.eml": 3_000 for n in range(8_000)}
    sizes = small | {"Dokumenty/umowa.pdf": 100_000_000}
    planned = sets.plan_discs(_synthetic(sizes), BD)
    assert planned.packed == ["Poczta"] and planned.discs[0].packed == ["Poczta"]
    assert planned.estimates[0] < export.estimate_bytes(_synthetic(sizes)) * 0.7
    # te same drobne pliki obok 20 GB filmów — narzut znikomy, pliki zostają luzem
    films = {f"Filmy/{n:02d}.mp4": 1_000_000_000 for n in range(20)}
    assert sets.plan_discs(_synthetic(small | films), BD).packed == []


def test_an_archive_never_takes_the_name_of_a_file_or_folder_from_the_backup():
    small = {f"Poczta/{n:04d}.eml": 500 for n in range(500)}
    assert sets.plan_discs(_synthetic(small), BD).packed == ["Poczta"]
    assert sets.plan_discs(_synthetic(small | {"Poczta.tar": 10}), BD).packed == []
    assert sets.plan_discs(_synthetic(small | {"Poczta.tar.age/x.txt": 10}), BD, encrypted=True).packed == []
    long_paths = {f"LONG-PATHS/{n:04d}.txt": 500 for n in range(500)}
    assert sets.plan_discs(_synthetic(long_paths), BD).packed == []
    # folder z częścią dużego pliku nie idzie do tar
    assert sets.plan_discs(_synthetic(small | {"Poczta/kopia.pst": 60_000_000_000}), BD).packed == []


def test_a_large_file_with_a_name_too_long_for_its_parts_is_refused():
    with pytest.raises(DiscError, match="nie da się ich podzielić"):
        sets.plan_discs(_synthetic({"Wideo/" + "ż" * 125 + ".mov": 60_000_000_000}), BD)


def test_a_disc_too_small_for_the_description_and_tools_is_refused():
    with pytest.raises(DiscError, match="nie zmieszczą się nawet"):
        sets.plan_discs(_synthetic({"a.txt": 1}), 1_000_000)
    with pytest.raises(DiscError, match="podaj hasło"):
        sets.plan_discs(export.DiscPlan(Path("C:/brak"), "", export.SealInfo(),
                                        [export.SourceFile("a", Path("a"), "chunked", None)]), BD)


def test_an_encrypted_set_counts_age_files_and_the_age_program():
    sizes = {f"Filmy/{n:03d}.mp4": 700_000_000 for n in range(30)}
    plain = sets.plan_discs(_synthetic(sizes), BD)
    secret = sets.plan_discs(_synthetic(sizes), BD, encrypted=True)
    assert secret.discs[0].planned == (15, True) and secret.estimates[0] > plain.estimates[0]
    assert all(estimate <= BD for estimate in secret.estimates)


# ---------------------------------------------------------------- zapis zestawu


def _random(size: int, seed: int) -> bytes:
    return random.Random(seed).randbytes(size)


def _files() -> dict[str, bytes]:
    return {
        "Wideo/film.bin": _random(5_000_000, 1),            # większy niż płyta testowa
        "Zdjęcia/a.jpg": _random(1_100_000, 2),
        "Zdjęcia/b.jpg": _random(900_000, 3),
        "Umowy/umowa najmu żółw.pdf": _random(600_000, 4),
        "notatka.txt": b"notatka",
    }


def _write(folder: Path, files: dict[str, bytes]) -> Path:
    for rel, data in files.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
    return folder


def _capacity(plan: export.DiscPlan, data: int, encrypted: bool = False) -> int:
    """Płyta testowa: pusta płyta z opisem i pieczęcią plus ``data`` bajtów."""
    return export.estimate_bytes(dataclasses.replace(plan, files=[]), encrypted=encrypted) + data


def _stage_set(tmp_path: Path, planned: sets.DiscSet, reg: register.Register, **kwargs) -> list[export.StagedDisc]:
    staged = []
    for number, disc in enumerate(planned.discs, 1):
        label = f"SGL-20261026-{number:03d}"
        done = export.stage(disc, tmp_path / f"p{number}", label, None, Reporter(), catalog=reg,
                            set_id=staged[0].info["label"] if staged else "", **kwargs)
        on_disc = layout.footprint((rel, os.stat(done.root / rel).st_size) for rel in layout.walk(done.root))
        assert on_disc <= planned.estimates[number - 1] <= planned.capacity
        reg.add(register.DiscRecord(label, reg.next_number(), done.info["created"], "test", done.files,
                                    done.data_bytes, sums_sha256=done.sums_sha256, set=done.info["set"]),
                done.entries, done.parts)
        staged.append(done)
    return staged


def test_a_set_of_discs_from_a_version_checks_disc_by_disc_and_joins_the_large_file(
        tmp_path, beattime, few_tools):  # noqa: F811
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    assert planned.split == [FILM] and planned.count >= 3
    reg = register.Register(tmp_path / "rejestr")
    staged = _stage_set(tmp_path, planned, reg, client=proof.BeatTimeClient())

    for number, disc in enumerate(staged, 1):
        assert disc.info["set"] == {"id": "SGL-20261026-001", "disc": number, "discs": planned.count}
        check = verify.verify_disc(disc.root, Reporter(), sums_sha256=disc.sums_sha256)
        assert check.ok, check.describe()
        assert check.seal.proven and check.seal.content_matches and check.seal.proofs_ok
        assert disc.info["seal"]["index"] is None  # część wersji: zamiast spisu dowody plików z płyty
        text = (disc.root / "README.txt").read_text(encoding="utf-8-sig")
        assert f"Zestaw:          płyta {number} z {planned.count}, zestaw SGL-20261026-001" in text
        assert f"Set:         disc {number} of {planned.count}" in text
        assert [line for line in text.splitlines() if len(line) > 80 and "https://" not in line] == []

    # każdy plik wersji na dokładnie jednej płycie, duży — w częściach na kolejnych płytach
    whole = {f"Dokumenty/{rel}": data for rel, data in files.items()}
    holders = [disc for disc in staged if FILM in disc.parts]
    assert [disc.parts[FILM] for disc in holders] == [(n, len(holders)) for n in range(1, len(holders) + 1)]
    pieces = b"".join((disc.root / "data" / (FILM + f".00{n}")).read_bytes() for n, disc in enumerate(holders, 1))
    assert pieces == whole[FILM]
    entry = holders[0].info["parts"][0]
    assert entry["path"] == FILM and entry["sha256"] == hashlib.sha256(whole[FILM]).hexdigest()
    assert [p["disc"] for p in entry["parts"]] == [int(d.info["set"]["disc"]) for d in holders]
    for disc in staged:
        for key in {key for key, _size, _sha in disc.entries} - {FILM}:
            assert (disc.root / "data" / key).read_bytes() == whole[key]
    assert sorted({key for disc in staged for key, _s, _h in disc.entries}) == sorted(whole)
    assert sum(1 for disc in staged for key, _s, _h in disc.entries if key != FILM) == len(whole) - 1
    check = verify.verify_disc(holders[1].root, Reporter())
    assert check.seal.split == [FILM]

    # rejestr: który plik na której płycie; katalog na kolejnych płytach zestawu
    assert [(label, part) for label, _size, _sha, part in reg.locate(FILM)] == [
        (disc.info["label"], f"{n}/{len(holders)}") for n, disc in enumerate(holders, 1)]
    last = staged[-1].root / "catalog" / "files"
    assert {path.name for path in last.iterdir()} == {f"SGL-20261026-{n:03d}.tsv" for n in range(1, len(staged))}
    records = json.loads((staged[-1].root / "catalog" / "register.json").read_text(encoding="utf-8"))["discs"]
    assert records[0]["set"] == {"id": "SGL-20261026-001", "disc": 1, "discs": planned.count}


def test_the_readme_commands_join_the_parts(tmp_path, beattime, few_tools):  # noqa: F811
    """Sklejenie części poleceniem z README (cmd, ``copy /b``), litera w literę."""
    if sys.platform != "win32":
        pytest.skip("copy /b tylko w Windows")
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    staged = _stage_set(tmp_path, planned, register.Register(tmp_path / "rejestr"))
    folder = tmp_path / "sklejanie"
    folder.mkdir()
    for disc in staged:  # folder „data” każdej płyty do jednego folderu — tu tylko folder z częściami
        videos = disc.root / "data" / "Dokumenty" / "Wideo"
        for rel in layout.walk(videos) if videos.is_dir() else ():
            (folder / rel).write_bytes((videos / rel).read_bytes())
    holder = next(disc for disc in staged if disc.info["parts"])
    command = readme._join_commands(holder.info["parts"][0])[0].strip()
    text = (holder.root / "README.txt").read_text(encoding="utf-8-sig")
    assert command in text and 'cat "film.bin".[0-9][0-9][0-9] > "film.bin"' in text
    # wiersz polecenia jako tekst: z listy argumentów Python zamieniłby cudzysłowy na \", których cmd nie zna
    done = subprocess.run("cmd.exe /c " + command, cwd=folder, capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stdout + done.stderr
    assert (folder / "film.bin").read_bytes() == files["Wideo/film.bin"]


def test_an_encrypted_set_shares_the_password_and_its_parts_decrypt(tmp_path, beattime, few_tools):  # noqa: F811
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000, encrypted=True), encrypted=True)
    disc_key = encryption.DiscEncryption(DISC_PASSWORD)
    with pytest.raises(DiscError):  # plan liczony dla płyt szyfrowanych
        export.stage(planned.discs[0], tmp_path / "zle", "SGL-20261026-001", None, Reporter())
    staged = _stage_set(tmp_path, planned, register.Register(tmp_path / "rejestr"), encryption=disc_key)
    pieces = b""
    for disc in staged:
        check = verify.verify_disc(disc.root, Reporter(), password=DISC_PASSWORD)
        assert check.ok and check.seal.content_matches and check.seal.proofs_ok, check.describe()
        identity = encryption.open_key(disc.root, DISC_PASSWORD)
        assert identity.recipient() == disc_key.identity.recipient()  # jeden klucz na cały zestaw
        if FILM in disc.parts:
            number = disc.parts[FILM][0]
            data = (disc.root / "data" / (FILM + f".00{number}.age")).read_bytes()
            pieces += age.decrypt_bytes(data, [identity])
            assert disc.info["parts"][0]["sha256"] is None  # suma treści tylko w zaszyfrowanych dowodach
        text = (disc.root / "README.txt").read_text(encoding="utf-8-sig")
        assert "Hasło i klucz płyty są wspólne dla całego zestawu." in text
    assert pieces == files["Wideo/film.bin"]


def test_a_tampered_part_is_caught_by_the_sums_and_a_cut_one_by_its_size(tmp_path, beattime, few_tools):  # noqa: F811
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    first = next(disc for disc in planned.discs if disc.parts_here(FILM))
    disc = export.stage(first, tmp_path / "p1", "SGL-20261026-002", None, Reporter(), set_id="SGL-20261026-001")
    part = disc.root / "data" / (FILM + ".001")
    os.chmod(part, 0o600)
    part.write_bytes(part.read_bytes()[:-10])
    assert verify.verify_disc(disc.root, Reporter()).bad == ["data/" + FILM + ".001"]
    layout.write_sums(disc.root)  # ktoś przeliczył sumy — rozmiar z opisu płyty i tak się nie zgadza
    check = verify.verify_disc(disc.root, Reporter())
    assert not check.ok and check.seal.content_matches is False


def test_a_changed_file_cannot_hide_as_a_part_in_the_disc_description(tmp_path, beattime, few_tools):  # noqa: F811
    """Opis płyty nie jest podpisany: plik z pieczęci ogłoszony w nim częścią i tak jest porównany ze spisem."""
    files = {"duzy.bin": _random(3_000, 7), "duzy.bin.001": b"zwykly plik", "inny.txt": b"inny"}
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    disc = export.stage(export.plan_version(destination, version), tmp_path / "p1", "SGL-20261026-001", None,
                        Reporter())
    for name, key in (("duzy.bin.001", "Dokumenty/duzy.bin"), ("inny.txt", "Dokumenty/inny")):
        for rel, data in files.items():  # każda próba na płycie z oryginalnymi plikami
            os.chmod(disc.root / "data" / "Dokumenty" / rel, 0o600)
            (disc.root / "data" / "Dokumenty" / rel).write_bytes(data)
        (disc.root / "data" / "Dokumenty" / name).write_bytes(b"podmieniony")
        info = layout.read_info(disc.root)
        info["parts"] = [{"path": key, "size": 3_000, "sha256": None,
                          "parts": [{"file": f"data/Dokumenty/{name}", "disc": 1, "offset": 0, "size": 11}]}]
        os.chmod(disc.root / layout.INFO_NAME, 0o600)
        layout.write_info(disc.root, info)
        layout.write_sums(disc.root)
        check = verify.verify_disc(disc.root, Reporter())
        assert not check.ok and check.seal.content_matches is False and check.seal.split == [], name


def test_a_folder_of_small_files_goes_into_a_tar_and_is_checked_through_it(tmp_path, beattime, few_tools):  # noqa: F811
    files = {f"Poczta/INBOX/{n:03d}.eml": f"list {n}".encode() for n in range(300)}
    files["Poczta/nazwa " + "x" * 140 + ".eml"] = b"za dluga nazwa dla UDF"  # w tar folderu, nie w LONG-PATHS
    files["umowa.pdf"] = _random(12_000_000, 5)  # narzut całości 10–20% danych: do tar tylko „Poczta”
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, BD)
    assert planned.packed == ["Dokumenty/Poczta"] and planned.count == 1
    disc = export.stage(planned.discs[0], tmp_path / "p1", "SGL-20261026-001", None, Reporter())
    assert disc.info["tar"] == [{"path": "data/Dokumenty/Poczta.tar", "files": 301, "folder": "Dokumenty/Poczta"}]
    assert not (disc.root / "data" / "Dokumenty" / "Poczta").exists()
    with tarfile.open(disc.root / "data" / "Dokumenty" / "Poczta.tar") as packed:
        members = {m.name: packed.extractfile(m).read() for m in packed.getmembers()}
    assert members == {f"Dokumenty/{rel}": data for rel, data in files.items() if rel.startswith("Poczta/")}
    check = verify.verify_disc(disc.root, Reporter())
    assert check.ok and check.seal.content_matches and check.seal.proofs_ok
    text = (disc.root / "README.txt").read_text(encoding="utf-8-sig")
    assert "Foldery z mnóstwem drobnych plików (1, razem 301 plików)" in text
    assert "tar -xf E:\\data\\Dokumenty\\Poczta.tar" in text and "Ordner mit sehr vielen kleinen" in text
    if sys.platform == "win32":  # wszystkie archiwa naraz poleceniem z README (PowerShell)
        target = tmp_path / "odzysk"
        target.mkdir()
        script = "\n".join(line.strip() for line in readme._TARS_PLAIN).replace("E:", str(disc.root))
        # tar z Windows (System32), jak u czytelnika płyty; GNU tar z Gita brałby „C:” za nazwę serwera
        windows = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
        done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], cwd=target,
                              env={**os.environ, "PATH": windows + os.pathsep + os.environ.get("PATH", "")},
                              capture_output=True, text=True, timeout=120,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert done.returncode == 0, done.stderr
        assert (target / "Dokumenty" / "Poczta" / "INBOX" / "007.eml").read_bytes() == b"list 7"


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell i tar z Windows")
def test_folder_archives_of_an_encrypted_disc_unpack_with_the_readme_command(tmp_path, beattime, few_tools):  # noqa: F811
    """Krok c (odszyfrowanie) zastępuje tu age z biblioteki — polecenie age.exe sprawdza
    test_disc_encrypted; potem wszystkie archiwa poleceniem z README, do folderu „data”."""
    files = {f"Poczta/INBOX/{n:03d}.eml": f"list {n}".encode() for n in range(300)}
    files["umowa.pdf"] = _random(12_000_000, 5)
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    planned = sets.plan_discs(export.plan_version(destination, version), BD, encrypted=True)
    assert planned.packed == ["Dokumenty/Poczta"]
    disc_key = encryption.DiscEncryption(DISC_PASSWORD)
    disc = export.stage(planned.discs[0], tmp_path / "p1", "SGL-20261026-001", None, Reporter(), encryption=disc_key)
    assert disc.info["tar"] == [{"path": "data/Dokumenty/Poczta.tar.age", "files": 300, "folder": "Dokumenty/Poczta"}]
    copy = tmp_path / "P"
    copy.mkdir()
    (copy / layout.INFO_NAME).write_bytes((disc.root / layout.INFO_NAME).read_bytes())
    for rel in layout.walk(disc.root / "data"):
        target = copy / "data" / rel.removesuffix(layout.AGE_SUFFIX)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(age.decrypt_bytes((disc.root / "data" / rel).read_bytes(), [disc_key.identity]))
    script = "\n".join(line.strip() for line in readme._TARS_ENCRYPTED)
    assert "\n".join(readme._TARS_ENCRYPTED) in (disc.root / "README.txt").read_text(encoding="utf-8-sig").replace(
        "\r\n", "\n")
    windows = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], cwd=copy,
                          env={**os.environ, "PATH": windows + os.pathsep + os.environ.get("PATH", "")},
                          capture_output=True, text=True, timeout=120,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    assert (copy / "data" / "Dokumenty" / "Poczta" / "INBOX" / "042.eml").read_bytes() == b"list 42"
    assert (copy / "data" / "Dokumenty" / "umowa.pdf").read_bytes() == files["umowa.pdf"]


def test_a_file_changed_between_discs_of_an_archive_set_stops_the_next_disc(tmp_path, beattime, few_tools):  # noqa: F811
    folder = _write(tmp_path / "Dokumenty", _files())
    made = archive.create([folder], "Wideo", proof.BeatTimeClient(), Reporter(), root=tmp_path / "archiwa")
    plan, _notes = archive.plan_archive(made)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    holders = [disc for disc in planned.discs if disc.parts_here(FILM)]
    export.stage(holders[0], tmp_path / "p1", "SGL-20261026-002", None, Reporter(), set_id="SGL-20261026-001")
    (folder / "Wideo" / "film.bin").write_bytes(_random(5_000_000, 99))  # ten sam rozmiar, inna treść
    with pytest.raises(DiscError, match="zmieniły się od utworzenia archiwum"):
        export.stage(holders[1], tmp_path / "p2", "SGL-20261026-003", None, Reporter(), set_id="SGL-20261026-001")


def test_a_file_changed_between_discs_of_an_unsealed_set_stops_the_next_disc(tmp_path, few_tools):
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", _files()), destination, timestamp=False)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    holders = [disc for disc in planned.discs if disc.parts_here(FILM)]
    first = export.stage(holders[0], tmp_path / "p1", "SGL-20261026-002", None, Reporter(), set_id="SGL-20261026-001")
    assert first.info["parts"][0]["sha256"] == hashlib.sha256(_files()["Wideo/film.bin"]).hexdigest()
    stored = destination / version / FILM
    os.chmod(stored, 0o600)
    stored.write_bytes(_random(5_000_000, 99))
    with pytest.raises(DiscError, match="zmieniły się od zapisu poprzedniej płyty zestawu"):
        export.stage(holders[1], tmp_path / "p2", "SGL-20261026-003", None, Reporter(), set_id="SGL-20261026-001")


def test_a_file_named_like_a_part_goes_into_the_long_paths_archive(tmp_path, beattime, few_tools):  # noqa: F811
    files = {"duzy.bin": _random(3_000, 6), "duzy.bin.001": b"nie czesc"}
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    key = "Dokumenty/duzy.bin"
    pieces = [export.FilePart(key, 1, 2, 0, 1_500, 1), export.FilePart(key, 2, 2, 1_500, 1_500, 2)]
    disc = export.stage(dataclasses.replace(plan, parts={key: pieces}, position=(1, 2)), tmp_path / "p1",
                        "SGL-20261026-001", None, Reporter())
    assert (disc.root / "data" / "Dokumenty" / "duzy.bin.001").read_bytes() == files["duzy.bin"][:1_500]
    with tarfile.open(disc.root / "data" / "LONG-PATHS.tar") as packed:
        assert packed.extractfile("Dokumenty/duzy.bin.001").read() == b"nie czesc"
    assert verify.verify_disc(disc.root, Reporter()).ok
    with pytest.raises(DiscError, match="set_id"):
        export.stage(dataclasses.replace(plan, parts={key: pieces}, position=(2, 2)), tmp_path / "p2",
                     "SGL-20261026-002", None, Reporter())


# -------------------------------------------------------------------- rejestr


def _record(label: str, number: int, disc: int) -> register.DiscRecord:
    return register.DiscRecord(label, number, "2026-10-26T10:00:00Z", "bd-r", 2, 20,
                               set={"id": "SGL-20261026-001", "disc": disc, "discs": 2})


def test_the_register_knows_which_disc_holds_which_part(tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    film = ("Wideo/film.mov", 9, "f" * 64)
    reg.add(_record("SGL-20261026-001", 1, 1), [film, ("a.txt", 1, "a" * 64)], {"Wideo/film.mov": (1, 2)})
    reg.add(_record("SGL-20261026-002", 2, 2), [film], {"Wideo/film.mov": (2, 2)})
    assert reg.locate("Wideo/film.mov") == [("SGL-20261026-001", 9, "f" * 64, "1/2"),
                                            ("SGL-20261026-002", 9, "f" * 64, "2/2")]
    assert reg.locate("a.txt") == [("SGL-20261026-001", 1, "a" * 64, "")]
    assert reg.entries("SGL-20261026-001") == [film, ("a.txt", 1, "a" * 64)]  # trzy pola jak dotąd
    assert reg.parts("SGL-20261026-002") == {"Wideo/film.mov": (2, 2)}
    reg.export(tmp_path / "kopia")
    fresh = register.Register(tmp_path / "nowy")
    assert fresh.merge(tmp_path / "kopia") == 2
    assert fresh.locate("Wideo/film.mov") == reg.locate("Wideo/film.mov")
    assert fresh.find("SGL-20261026-002").set == {"id": "SGL-20261026-001", "disc": 2, "discs": 2}
    # wiersz nie do odczytania z cudzej płyty jest pomijany, reszta listy zostaje
    broken = tmp_path / "kopia" / "files" / "SGL-20261026-001.tsv"
    broken.write_text("zly wiersz\nb.txt\t2\t" + "b" * 64 + "\tx/y\n" + "a.txt\t1\t" + "a" * 64 + "\n",
                      encoding="utf-8")
    other = register.Register(tmp_path / "trzeci")
    other.merge(tmp_path / "kopia")
    assert other.entries("SGL-20261026-001") == [("a.txt", 1, "a" * 64)]


# --------------------------------------------------------------------- README


def _info(encrypted: bool = False) -> dict:
    part = "data/Wideo/film.mov.{:03d}" + (".age" if encrypted else "")
    return {
        "format": layout.FORMAT, "label": "SGL-20261026-008", "created": "2026-10-26T14:03:00Z",
        "generator": "Sigelith Backup 3.0.0", "source": {"kind": "version", "version": "2026-10-20_@512"},
        "set": {"id": "SGL-20261026-007", "disc": 2, "discs": 3},
        "files": 1240, "bytes": 24_000_000_000, "data": "data", "sums": "SHA256SUMS", "seal": None,
        "tar": [{"path": "data/LONG-PATHS.tar" + (".age" if encrypted else ""), "files": 2},
                {"path": "data/Poczta/INBOX.tar" + (".age" if encrypted else ""), "files": 1234,
                 "folder": "Poczta/INBOX"}],
        "parts": [{"path": "Wideo/film.mov", "size": 61_000_000_000, "sha256": None if encrypted else "ab" * 32,
                   "parts": [{"file": part.format(n), "disc": n, "offset": 0, "size": 1} for n in (1, 2, 3)]}],
        "par2": {"dir": "par2", "redundancy": 15, "program": "par2cmdline-turbo 1.5.0", "tools": "tools/par2"},
        "encryption": encryption.info_section() if encrypted else None,
    }


def test_the_disc_card_names_the_set_and_the_shared_password():
    from cleanvault.ui import disc_card_pdf

    html = disc_card_pdf.card_html(_info(encrypted=True), DISC_PASSWORD)
    assert "płyta 2 z 3 · disc 2 of 3 · Disc 2 von 3 — SGL-20261026-007" in html
    assert "Hasło jest wspólne dla wszystkich płyt zestawu" in html
    single = _info(encrypted=True) | {"set": None}
    assert "Zestaw" not in disc_card_pdf.card_html(single, DISC_PASSWORD)


@pytest.mark.parametrize("encrypted", [False, True])
def test_readme_of_a_disc_in_a_set_explains_parts_and_folder_archives(encrypted):
    text = readme.readme_text(_info(encrypted))
    for marker in ("Zestaw:          płyta 2 z 3, zestaw SGL-20261026-007", "Set:         disc 2 of 3, set",
                   "Satz:              Disc 2 von 3, Satz", "zestawu 3 płyt", "set of 3 discs", "Satz aus 3 Discs",
                   'copy /b "film.mov.001" + "film.mov.002" + "film.mov.003" "film.mov"',
                   'cat "film.mov".[0-9][0-9][0-9] > "film.mov"', ".002 – płyta 2", ".002 – disc 2", ".002 – Disc 2",
                   "61,0 GB", "61.0 GB", "ConvertFrom-Json", "(2/3)", "INBOX.tar"):
        assert marker in text, marker
    assert ("ab" * 32 in text) is not encrypted
    assert ("Hasło i klucz płyty są wspólne dla całego zestawu." in text) is encrypted
    if encrypted:
        assert "tar -xf data\\Poczta\\INBOX.tar -C data" in text and "tar -xf data\\LONG-PATHS.tar -C data" in text
    else:
        assert "tar -xf E:\\data\\Poczta\\INBOX.tar" in text
    assert [line for line in text.splitlines() if len(line) > 80 and "https://" not in line] == []
