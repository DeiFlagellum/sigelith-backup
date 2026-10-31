"""Przywracanie z płyty (cleanvault/disc/restore.py): zawartość, pliki, części z zestawu, dowód pliku.

Najważniejsze: z płyty wraca dokładnie to, co oznakowano — plik niezgodny z pieczęcią nie powstaje
pod swoją nazwą; pliki z archiwów tar i z części na kilku płytach wracają w całości, w dowolnej
kolejności płyt; podrobione archiwum nie zapisze niczego poza folderem docelowym; płyta szyfrowana
wymaga hasła; dowód pliku z płyty sprawdza się jak dowód z kopii.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import tarfile
from pathlib import Path

import pytest
from test_disc import _backup, _complete, beattime, short_folder  # noqa: F401 — fixture
from test_disc_sets import FILM, _capacity, _files, _random, _stage_set, _write, few_tools  # noqa: F401

from cleanvault import fileproof, proof
from cleanvault.disc import DiscError, encryption, export, layout, register, restore, sets
from cleanvault.engine import Reporter

BD = 24_775_061_504
DISC_PASSWORD = "7KQ2M-9XRPW-4THN6-A3VJF-8DCYE"


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


def _mixed() -> dict[str, bytes]:
    """Pliki luzem, długa nazwa (archiwum długich ścieżek) i folder drobnych plików (archiwum folderu)."""
    files = {f"Poczta/INBOX/{n:03d}.eml": f"list {n}".encode() for n in range(300)}
    files["umowa.pdf"] = _random(12_000_000, 5)
    files["Zdjęcia/żółw.jpg"] = _random(300_000, 6)
    files["ż" * 130 + ".txt"] = b"dluga nazwa"
    files["pusty.txt"] = b""
    return files


def _disc(tmp_path: Path, fake, files: dict[str, bytes], encrypted: bool = False, complete: bool = True,
          timestamp: bool = True) -> tuple[export.StagedDisc, encryption.DiscEncryption | None]:
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination, timestamp=timestamp)
    if complete and timestamp:
        _complete(fake, destination / version)
    planned = sets.plan_discs(export.plan_version(destination, version), BD, encrypted=encrypted)
    assert planned.count == 1
    disc_key = encryption.DiscEncryption(DISC_PASSWORD) if encrypted else None
    staged = export.stage(planned.discs[0], tmp_path / "p1", "SGL-20261027-001", None, Reporter(),
                          encryption=disc_key)
    return staged, disc_key


def _restored(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_every_file_comes_back_from_a_plain_disc(tmp_path, beattime):  # noqa: F811
    files = _mixed()
    staged, _key = _disc(tmp_path, beattime, files)
    reader = restore.DiscReader(staged.root)
    items = {item.key: item for item in reader.items()}
    assert sorted(items) == sorted(f"Dokumenty/{rel}" for rel in files)
    assert items["Dokumenty/Poczta/INBOX/007.eml"].where == restore.TAR
    assert items["Dokumenty/Poczta/INBOX/007.eml"].path == "data/Dokumenty/Poczta.tar"
    assert items["Dokumenty/" + "ż" * 130 + ".txt"].path == "data/LONG-PATHS.tar"
    assert items["Dokumenty/umowa.pdf"].where == restore.FILE and items["Dokumenty/umowa.pdf"].sha256
    target = tmp_path / "odzysk"
    job = restore.DiscRestore(target)
    result = job.run(reader, list(items), Reporter())
    assert result.ok and result.files_done == len(files) and job.remaining == [], result.errors
    assert _restored(target) == {f"Dokumenty/{rel}": data for rel, data in files.items()}
    source = os.stat(staged.root / "data" / "Dokumenty" / "umowa.pdf").st_mtime
    assert abs(os.stat(target / "Dokumenty" / "umowa.pdf").st_mtime - source) < 2


def test_an_encrypted_disc_needs_its_password(tmp_path, beattime):  # noqa: F811
    files = _mixed()
    staged, _key = _disc(tmp_path, beattime, files, encrypted=True)
    with pytest.raises(DiscError, match="Hasło płyty się nie zgadza"):
        restore.DiscReader(staged.root, "ZLE-HASLO-PLYTY-1234")
    with pytest.raises(DiscError, match="podaj hasło płyty"):
        restore.DiscReader(staged.root).items()
    reader = restore.DiscReader(staged.root, DISC_PASSWORD)
    target = tmp_path / "odzysk"
    result = restore.DiscRestore(target).run(reader, [item.key for item in reader.items()], Reporter())
    assert result.ok and result.files_done == len(files), result.errors
    assert _restored(target) == {f"Dokumenty/{rel}": data for rel, data in files.items()}


def test_a_file_larger_than_a_disc_comes_back_from_the_discs_in_any_order(tmp_path, beattime, few_tools):  # noqa: F811
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    staged = _stage_set(tmp_path, planned, register.Register(tmp_path / "rejestr"))
    readers = [restore.DiscReader(disc.root) for disc in staged]
    holders = [reader for reader in readers if any(item.where == restore.PARTS for item in reader.items())]
    assert len(holders) >= 2
    target = tmp_path / "odzysk"
    job = restore.DiscRestore(target)
    wanted = [f"Dokumenty/{rel}" for rel in files]
    job.run(holders[-1], wanted, Reporter())  # ostatnia płyta z częścią najpierw
    assert job.needed_discs() == [reader.disc for reader in holders[:-1]]
    assert not (target / FILM).exists() and (target / (FILM + restore.WORK_SUFFIX)).exists()
    for reader in reversed([reader for reader in readers if reader is not holders[-1]]):
        result = job.run(reader, wanted, Reporter())
        assert result.ok, result.errors
    assert job.needed_discs() == [] and job.remaining == []
    assert _restored(target) == {f"Dokumenty/{rel}": data for rel, data in files.items()}

    other = tmp_path / "inny"
    shutil.copytree(staged[0].root, other)
    info = layout.read_info(other)
    info["set"]["id"] = "SGL-20261027-099"
    os.chmod(other / layout.INFO_NAME, 0o600)
    layout.write_info(other, info)
    with pytest.raises(DiscError, match="nie należy do zestawu"):
        job.run(restore.DiscReader(other), wanted, Reporter())


def test_the_set_check_reads_parts_in_order_and_names_the_next_disc(tmp_path, beattime, few_tools):  # noqa: F811
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    planned = sets.plan_discs(plan, _capacity(plan, 3_000_000))
    staged = _stage_set(tmp_path, planned, register.Register(tmp_path / "rejestr"))
    readers = {disc.info["set"]["disc"]: restore.DiscReader(disc.root) for disc in staged}
    check = restore.SetCheck()
    order = []
    disc = max(readers)  # zaczynamy od ostatniej płyty — potem płyty, które wskaże sprawdzanie
    while disc is not None:
        order.append(disc)
        check.feed(readers[disc], Reporter())
        disc = check.next_disc()
    assert check.results == {FILM: True} and sorted(set(order)) == sorted(readers)

    # część podmieniona (ten sam rozmiar, przeliczone sumy) — płyta sama jej nie wykryje, zestaw tak
    holder = next(d for d in staged if FILM in d.parts and d.parts[FILM][0] == 2)
    part = holder.root / "data" / (FILM + ".002")
    os.chmod(part, 0o600)
    part.write_bytes(_random(part.stat().st_size, 77))
    layout.write_sums(holder.root)
    for damage in ("podmiana", "brak"):  # podmieniona część, potem część, której nie da się przeczytać
        if damage == "brak":
            part.unlink()
        check = restore.SetCheck()
        disc = 1
        while disc is not None:
            check.feed(restore.DiscReader(next(d.root for d in staged if d.info["set"]["disc"] == disc)),
                       Reporter())
            disc = check.next_disc()
        assert check.results == {FILM: False}, damage


def test_discs_missing_from_the_register_are_added_from_themselves(tmp_path, beattime, few_tools):  # noqa: F811
    """Rejestr odtworzony z samych płyt zestawu ma te same płyty, listy plików i części."""
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    reg = register.Register(tmp_path / "rejestr")
    staged = _stage_set(tmp_path, sets.plan_discs(plan, _capacity(plan, 3_000_000)), reg)
    fresh = register.Register(tmp_path / "z-plyt")
    for disc in reversed(staged):
        record = fresh.add_from_disc(restore.DiscReader(disc.root), disc.sums_sha256)
        mine = reg.find(record.label)
        assert (record.number, record.created, record.files, record.bytes, record.set, record.sums_sha256) == (
            mine.number, mine.created, mine.files, mine.bytes, mine.set, mine.sums_sha256)
        assert record.seal["status"] == "complete" and not record.media
        assert fresh.entries(record.label) == reg.entries(record.label)
        assert fresh.parts(record.label) == reg.parts(record.label)
    assert fresh.locate(FILM) == reg.locate(FILM) and len(fresh.locate(FILM)) >= 2
    # nośnik i suma obrazu dochodzą później z pełnej kopii rejestru
    mine = reg.find(staged[0].info["label"])
    mine.media, mine.image_sha256, mine.image_size = "bd-r", "e" * 64, 123
    reg.save()
    reg.export(tmp_path / "kopia-rejestru")
    assert fresh.merge(tmp_path / "kopia-rejestru") == 0
    again = fresh.find(staged[0].info["label"])
    assert (again.media, again.image_sha256, again.image_size) == ("bd-r", "e" * 64, 123)


def test_an_encrypted_disc_is_added_to_the_register_only_with_its_password(tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, _mixed(), encrypted=True)
    reg = register.Register(tmp_path / "rejestr")
    with pytest.raises(DiscError):
        reg.add_from_disc(restore.DiscReader(staged.root), staged.sums_sha256)
    assert not reg.records
    reg.add_from_disc(restore.DiscReader(staged.root, DISC_PASSWORD), staged.sums_sha256)
    assert reg.entries(staged.info["label"]) == sorted(staged.entries)
    broken = dict(staged.info, created="wczoraj")
    reader = restore.DiscReader(staged.root, DISC_PASSWORD)
    reader.info, reader.label = broken, "SGL-20261027-002"
    with pytest.raises(DiscError, match="niepełny"):
        reg.add_from_disc(reader, staged.sums_sha256)


def test_a_file_missing_from_a_disc_copy_is_named(tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, {"a.txt": b"a", "b.txt": b"b"})
    gone = staged.root / "data" / "Dokumenty" / "b.txt"
    os.chmod(gone, 0o600)
    gone.unlink()
    reader = restore.DiscReader(staged.root)
    assert [item.key for item in reader.items()] == ["Dokumenty/a.txt"]
    assert any("Dokumenty/b.txt" in note and "nie ma na płycie" in note for note in reader.notes)


def test_a_damaged_file_does_not_come_back_under_its_name(tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, _mixed())
    damaged = staged.root / "data" / "Dokumenty" / "umowa.pdf"
    os.chmod(damaged, 0o600)
    data = bytearray(damaged.read_bytes())
    data[1000] ^= 0xFF
    damaged.write_bytes(bytes(data))
    reader = restore.DiscReader(staged.root)
    target = tmp_path / "odzysk"
    result = restore.DiscRestore(target).run(reader, ["Dokumenty/umowa.pdf", "Dokumenty/pusty.txt"], Reporter())
    assert not result.ok and len(result.errors) == 1 and "umowa.pdf" in result.errors[0]
    assert sorted(_restored(target)) == ["Dokumenty/pusty.txt"]  # bez uszkodzonego i bez pliku roboczego


def test_damaged_file_proofs_leave_the_files_restorable_without_their_reference(tmp_path, beattime):  # noqa: F811
    files = _mixed()
    staged, _key = _disc(tmp_path, beattime, files)
    proofs = staged.root / "seal" / "file-proofs.jsonl"
    os.chmod(proofs, 0o600)
    lines = proofs.read_text(encoding="utf-8").splitlines()
    broken = json.loads(lines[0])
    broken["sha256"] = "0" * 64  # dowód już nie prowadzi do korzenia pieczęci
    proofs.write_text("\n".join([json.dumps(broken), *lines[1:]]) + "\n", encoding="utf-8")
    reader = restore.DiscReader(staged.root)
    items = {item.key: item for item in reader.items()}
    assert sorted(items) == sorted(f"Dokumenty/{rel}" for rel in files)  # lista z płyty, z archiwami
    assert items[broken["path"]].sha256 == "" and items["Dokumenty/umowa.pdf"].sha256
    assert any("nie prowadzi do pieczęci (1)" in note for note in reader.notes)
    target = tmp_path / "odzysk"
    result = restore.DiscRestore(target).run(reader, list(items), Reporter())
    assert result.ok and result.files_done == len(files) and any("Sprawdź płytę" in n for n in result.notes)


def test_a_forged_archive_cannot_write_outside_the_target(tmp_path):
    files = {"ż" * 130 + ".txt": b"dluga nazwa", "a.txt": b"a"}
    staged, _key = _disc(tmp_path, None, files, timestamp=False)  # płyta bez pieczęci: spis z archiwów
    archive_path = staged.root / "data" / "LONG-PATHS.tar"
    os.chmod(archive_path, 0o600)
    with tarfile.open(archive_path, "a") as archive:
        for name in ("../poza.txt", "Dokumenty/../../poza2.txt", "C:/Windows/poza3.txt"):
            info = tarfile.TarInfo(name)
            info.size = 4
            archive.addfile(info, io.BytesIO(b"zlo!"))
    reader = restore.DiscReader(staged.root)
    keys = [item.key for item in reader.items()]
    assert sorted(keys) == sorted(f"Dokumenty/{rel}" for rel in files)
    assert any("niedozwolone" in note for note in reader.notes)
    target = tmp_path / "cel" / "odzysk"
    result = restore.DiscRestore(target).run(reader, [*keys, "../poza.txt"], Reporter())
    assert result.files_done == 2
    assert sorted(path.name for path in (tmp_path / "cel").rglob("*") if path.is_file()) == sorted(
        ["a.txt", "ż" * 130 + ".txt"])


def test_collisions_rename_skip_or_overwrite_and_flat_layout(tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, {"a.txt": b"nowe", "Zdjęcia/b.jpg": b"zdjecie"})
    reader = restore.DiscReader(staged.root)
    target = tmp_path / "odzysk"
    (target / "Dokumenty").mkdir(parents=True)
    (target / "Dokumenty" / "a.txt").write_bytes(b"stare")
    restore.DiscRestore(target).run(reader, ["Dokumenty/a.txt"], Reporter())
    assert (target / "Dokumenty" / "a.txt").read_bytes() == b"stare"
    assert (target / "Dokumenty" / "a (1).txt").read_bytes() == b"nowe"
    result = restore.DiscRestore(target, collision="skip").run(reader, ["Dokumenty/a.txt"], Reporter())
    assert result.skipped == 1 and result.files_done == 0
    restore.DiscRestore(target, collision="overwrite").run(reader, ["Dokumenty/a.txt"], Reporter())
    assert (target / "Dokumenty" / "a.txt").read_bytes() == b"nowe"
    flat = tmp_path / "plasko"
    restore.DiscRestore(flat, layout="flat").run(reader, ["Dokumenty/Zdjęcia/b.jpg"], Reporter())
    assert (flat / "b.jpg").read_bytes() == b"zdjecie"


@pytest.mark.parametrize("encrypted", [False, True])
def test_a_file_proof_from_the_disc_checks_like_one_from_the_backup(tmp_path, beattime, encrypted):  # noqa: F811
    files = _mixed()
    staged, _key = _disc(tmp_path, beattime, files, encrypted=encrypted)
    reader = restore.DiscReader(staged.root, DISC_PASSWORD if encrypted else None)
    key = "Dokumenty/Zdjęcia/żółw.jpg"
    saved = restore.save_file_proof(reader, key, tmp_path / "zolw")
    assert saved.name == "zolw" + fileproof.SUFFIX
    document = json.loads(saved.read_text(encoding="utf-8"))
    data = files["Zdjęcia/żółw.jpg"]
    import hashlib

    assert fileproof.problems(document, hashlib.sha256(data).hexdigest(), len(data)) == []
    assert document["file"]["path"] == key and document["beatproof"]["root_signature"]
    with pytest.raises(DiscError, match="nie ma w dowodach"):
        reader.file_proof("Dokumenty/nie-ma.txt")


def test_without_the_weekly_signature_the_proof_points_to_the_proof_page(tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, {"a.txt": b"a"}, complete=False)
    reader = restore.DiscReader(staged.root)
    with pytest.raises(DiscError, match="podpisu tygodnia") as caught:
        reader.file_proof("Dokumenty/a.txt")
    assert proof.BeatTimeClient().page_url(staged.info["seal"]["digest"]) in str(caught.value)
    assert [item.key for item in reader.items()] == ["Dokumenty/a.txt"]  # przywracanie działa i tak
