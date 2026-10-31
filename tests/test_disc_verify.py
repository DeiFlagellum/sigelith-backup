"""Płyty archiwalne: sprawdzanie płyty, rejestr płyt, zapory na ścieżki (cleanvault/disc).

Najważniejsze: każda zmiana na płycie jest wykryta — także taka, przy której ktoś
poprawił spis sum (wtedy zdradza ją pieczęć); rejestr nie ginie (kopia ``.bak``, kopia
w katalogu kopii, katalog na każdej nowej płycie) i w kopii szyfrowanej nie ujawnia
list plików; spis wersji ze ścieżką ``../`` nie wyprowadzi zapisu poza folder płyty.
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import stat
import sys
import tempfile
import uuid
from pathlib import Path

import pytest
from test_disc import LABEL, _backup, _complete, _sha, beattime, short_folder  # noqa: F401 — fixture

from cleanvault import browse, cosign, engine, proof, rescue
from cleanvault.crypto import OperationCancelled, PasswordKeyring
from cleanvault.disc import DiscError, export, image, layout, media, par2, register, verify
from cleanvault.engine import BackupConfig, Reporter
from cleanvault.paths import DISCS_DIR


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()

PASSWORD = "Bardzo-dlugie-haslo-kopii-2026!"


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "Dokumenty"
    (source / "Umowy").mkdir(parents=True)
    (source / "Umowy" / "umowa najmu żółw.txt").write_text("treść umowy", encoding="utf-8")
    (source / "faktura.txt").write_text("faktura 2026/09", encoding="utf-8")
    (source / ("ż" * 130 + ".txt")).write_text("długa nazwa", encoding="utf-8")  # trafi do tar
    return source


@pytest.fixture()
def disc(tmp_path, beattime):  # noqa: F811
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    return export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter(), client=proof.BeatTimeClient())


def _copy(staged, tmp_path: Path, name: str = "kopia-plyty") -> Path:
    target = tmp_path / name
    shutil.copytree(staged.root, target)
    return target


def _resum(root: Path) -> None:
    """Podmiana „z premedytacją”: spis sum przeliczony po zmianie plików."""
    (root / "SHA256SUMS").unlink()
    layout.write_sums(root)


# --------------------------------------------------------------- sprawdzanie


def test_intact_disc_passes_every_check(disc):
    result = verify.verify_disc(disc.root, Reporter(), sums_sha256=disc.sums_sha256)
    assert result.ok and result.intact and result.checked == len(layout.read_sums((disc.root / "SHA256SUMS").read_bytes()))
    seal = result.seal
    assert seal.proven and seal.bitcoin and seal.content_matches and seal.proofs_ok and not seal.problems
    assert seal.signatures == 3 and not disc.notes
    assert "jest cała" in result.describe()


# ------------------------------------------------------- podpisy „2 z 3”

COSIGN_FILE = "seal/SEAL-STATEMENT.txt" + layout.COSIGN_SUFFIX


def _sealed_plan(tmp_path: Path, fake) -> export.DiscPlan:
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(fake, destination / version)
    return export.plan_version(destination, version)


def test_the_disc_keeps_the_two_of_three_signatures_and_checks_them_offline(disc, beattime):  # noqa: F811
    """Kwit dziennika i podpisy obu strażników leżą obok .beatproof; płyta sprawdza je bez
    sieci — dowód zostaje, nawet gdyby serwera Sigelith już nie było."""
    info = layout.read_info(disc.root)
    assert info["seal"]["cosign"] == COSIGN_FILE
    document = json.loads((disc.root / COSIGN_FILE).read_text(encoding="utf-8"))
    assert document["format"] == cosign.PROOF_FORMAT and document["digest"] == info["seal"]["digest"]
    assert document["receipt"]["v"] == "sigelith-receipt-v1"
    assert [c["cosigner"] for c in document["cosign"]["confirmations"]] == ["aws-eu-central-1", "konveria"]
    assert all("seen_after" not in c for c in document["cosign"]["confirmations"])  # okno tylko z podpisu
    readme_text = (disc.root / "README.txt").read_text(encoding="utf-8-sig")
    assert readme_text.count("SEAL-STATEMENT.txt.cosign.json") >= 6 and "2 von 3" in readme_text
    beattime.server.shutdown()  # serwera już nie ma
    assert verify.verify_disc(disc.root, Reporter()).seal.signatures == 3


def test_a_forged_signature_in_the_cosign_file_is_caught(disc, tmp_path):
    root = _copy(disc, tmp_path)
    path = root / COSIGN_FILE
    document = json.loads(path.read_text(encoding="utf-8"))
    first = document["cosign"]["confirmations"][0]["cosignature"]
    first["time"] = "2026-01-01T00:00:00.000000Z"  # „wcześniej” — podpis przestaje pasować
    path.write_text(json.dumps(document), encoding="utf-8")
    _resum(root)
    result = verify.verify_disc(root, Reporter())
    assert not result.ok and result.intact
    assert result.seal.signatures == 2 and any("aws-eu-central-1" in p for p in result.seal.problems)


def test_a_bad_signature_from_the_server_stays_off_the_disc(tmp_path, beattime):  # noqa: F811
    beattime.cosign_mode = "broken"
    staged = export.stage(_sealed_plan(tmp_path, beattime), tmp_path / "plyta", LABEL, None, Reporter(),
                          client=proof.BeatTimeClient())
    assert any("UWAGA" in note and "aws-eu-central-1" in note for note in staged.notes)
    document = json.loads((staged.root / COSIGN_FILE).read_text(encoding="utf-8"))
    assert [c["cosigner"] for c in document["cosign"]["confirmations"]] == ["konveria"]
    result = verify.verify_disc(staged.root, Reporter())
    assert result.ok and result.seal.signatures == 2


@pytest.mark.parametrize(("mode", "note", "signatures"), [
    ("offline", "nie udało się pobrać", None),
    ("pending", "na razie 1 z 3", 1),
])
def test_without_cosigners_the_disc_has_the_seal_alone(tmp_path, beattime, mode, note, signatures):  # noqa: F811
    beattime.cosign_mode = mode
    staged = export.stage(_sealed_plan(tmp_path, beattime), tmp_path / "plyta", LABEL, None, Reporter(),
                          client=proof.BeatTimeClient())
    assert any(note in text for text in staged.notes), staged.notes
    assert (staged.info["seal"]["cosign"] is not None) == (signatures is not None)
    result = verify.verify_disc(staged.root, Reporter())
    assert result.ok and result.seal.signatures == signatures and result.seal.proven


def test_no_connection_object_means_no_network_and_no_cosign_file(tmp_path, beattime):  # noqa: F811
    staged = export.stage(_sealed_plan(tmp_path, beattime), tmp_path / "plyta", LABEL, None, Reporter())
    assert staged.info["seal"]["cosign"] is None and not (staged.root / COSIGN_FILE).exists() and not staged.notes
    assert "cosign" not in (staged.root / "README.txt").read_text(encoding="utf-8-sig")


def test_changed_file_is_caught_by_the_sums(disc, tmp_path):
    root = _copy(disc, tmp_path)
    (root / "data" / "Dokumenty" / "faktura.txt").write_text("podmieniona", encoding="utf-8")
    result = verify.verify_disc(root, Reporter())
    assert result.bad == ["data/Dokumenty/faktura.txt"] and not result.ok


def test_changed_file_with_recomputed_sums_is_caught_by_the_seal(disc, tmp_path):
    root = _copy(disc, tmp_path)
    (root / "data" / "Dokumenty" / "faktura.txt").write_text("podmieniona", encoding="utf-8")
    _resum(root)
    result = verify.verify_disc(root, Reporter())
    assert result.intact  # spis sum zgadza się z podmienionymi plikami…
    assert result.seal.content_matches is False and not result.ok  # …ale oznakowany spis już nie
    assert "Dokumenty/faktura.txt" in result.describe()


def test_changed_file_inside_the_tar_is_caught_by_the_seal(disc, tmp_path):
    import tarfile

    root = _copy(disc, tmp_path)
    archive = root / "data" / "LONG-PATHS.tar"
    with tarfile.open(archive) as old:
        members = [(m, old.extractfile(m).read()) for m in old.getmembers()]
    with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT) as new:
        for member, _data in members:
            import io
            member.size = len(b"podmiana")
            new.addfile(member, io.BytesIO(b"podmiana"))
    _resum(root)
    result = verify.verify_disc(root, Reporter())
    assert result.intact and result.seal.content_matches is False


def test_missing_and_extra_files_are_listed(disc, tmp_path):
    root = _copy(disc, tmp_path)
    (root / "README.txt").unlink()
    (root / "data" / "obcy.txt").write_text("x", encoding="utf-8")
    result = verify.verify_disc(root, Reporter())
    assert result.missing == ["README.txt"] and result.extra == ["data/obcy.txt"] and not result.ok


def test_forged_file_proof_is_caught(disc, tmp_path):
    root = _copy(disc, tmp_path)
    proofs = root / "seal" / "file-proofs.jsonl"
    lines = proofs.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["sha256"] = "0" * 64
    proofs.write_text("\n".join([json.dumps(first), *lines[1:]]) + "\n", encoding="utf-8")
    _resum(root)
    result = verify.verify_disc(root, Reporter())
    assert result.seal.proofs_ok is False and not result.ok


def test_forged_sigelith_receipt_is_caught(disc, tmp_path):
    root = _copy(disc, tmp_path)
    path = root / "seal" / "SEAL-STATEMENT.txt.beatproof"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    receipt["root_signature"] = receipt["root_signature"][::-1]
    path.write_text(json.dumps(receipt), encoding="utf-8")
    _resum(root)
    result = verify.verify_disc(root, Reporter())
    assert not result.seal.proven and result.seal.problems and not result.ok


def test_another_disc_with_the_same_label_is_noticed(disc, tmp_path):
    root = _copy(disc, tmp_path)
    (root / "README.txt").write_text("inny opis", encoding="utf-8")
    _resum(root)
    result = verify.verify_disc(root, Reporter(), sums_sha256=disc.sums_sha256)
    assert result.sums_differ and not result.ok


def test_a_folder_that_is_not_a_disc_is_refused(tmp_path):
    with pytest.raises(DiscError):
        verify.verify_disc(tmp_path, Reporter())


def test_cancel_marks_the_check(disc):
    result = verify.verify_disc(disc.root, Reporter(is_cancelled=lambda: True))
    assert result.cancelled and not result.ok and "przerwane" in result.describe()


@pytest.mark.skipif(sys.platform != "win32", reason="IMAPI2 i montowanie obrazu są tylko w Windows")
def test_mounted_image_passes_and_raw_bytes_match(disc):
    folder = Path(tempfile.gettempdir()) / f"sigelith-disc-test-{uuid.uuid4().hex[:12]}"
    folder.mkdir()  # zwykłe uprawnienia — z folderu pytesta Windows nie da obrazowi litery
    try:
        built = image.build_iso(disc.root, folder / "plyta.iso", LABEL, media.by_key("bd-r").sectors, Reporter())
        with image.mounted(built.path) as drive:
            result = verify.verify_disc(drive, Reporter(), sums_sha256=disc.sums_sha256)
            assert result.ok, result.describe()
            same, compared = verify.raw_matches("\\\\.\\" + str(drive)[:2], built.path, Reporter())
            assert same and compared >= built.size // 2
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ------------------------------------------------------------------- rejestr


def _record(label: str, number: int, **extra) -> register.DiscRecord:
    return register.DiscRecord(label, number, "2026-10-26T10:00:00Z", "bd-r", 2, 20, **extra)


def test_register_numbers_finds_and_reminds(tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    assert reg.next_number() == 1
    reg.add(_record("SGL-20261026-001", 1), [("Dokumenty/a.txt", 1, "a" * 64)])
    reg.add(_record("SGL-20261027-002", 2), [("Dokumenty/b.txt", 2, "b" * 64), ("Dokumenty/a.txt", 1, "a" * 64)])
    assert reg.next_number() == 3
    assert [x[0] for x in reg.locate("Dokumenty/a.txt")] == ["SGL-20261026-001", "SGL-20261027-002"]
    with pytest.raises(DiscError):
        reg.add(_record("SGL-20261026-001", 3), [])
    reg.set_location("SGL-20261026-001", "  sejf w piwnicy ")
    reg.record_check("SGL-20261026-001", True, "cała", datetime.date(2028, 11, 1))
    again = register.Register(tmp_path / "rejestr")
    first = again.find("SGL-20261026-001")
    assert first.location == "sejf w piwnicy" and first.next_check == datetime.date(2030, 11, 1)
    assert [r.label for r in again.due(datetime.date(2028, 12, 1))] == ["SGL-20261027-002"]


def test_removed_disc_stays_removed(tmp_path):
    """„Usuń z rejestru…” (3.1.0): wpis i lista plików znikają; płyta nie wraca ze starszej kopii
    rejestru, jej numer nie przypada następnej płycie, a świadome dopisanie przywraca ją na stałe."""
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20261026-001", 1), [("Dokumenty/a.txt", 1, "a" * 64)])
    reg.add(_record("SGL-20261027-002", 2), [("Dokumenty/b.txt", 2, "b" * 64)])
    reg.export(tmp_path / "stara-kopia")
    reg.remove("SGL-20261027-002", datetime.date(2026, 10, 29))
    assert not (tmp_path / "rejestr" / "files" / "SGL-20261027-002.tsv").exists()
    again = register.Register(tmp_path / "rejestr")
    assert [r.label for r in again.records] == ["SGL-20261026-001"] and not again.locate("Dokumenty/b.txt")
    assert again.removed == [{"label": "SGL-20261027-002", "number": 2, "date": "2026-10-29"}]
    assert again.next_number() == 3
    assert again.merge(tmp_path / "stara-kopia") == 0 and again.find("SGL-20261027-002") is None
    with pytest.raises(DiscError):
        again.remove("SGL-20261027-002")

    fresh = register.Register(tmp_path / "nowy-komputer")  # najpierw nowszy rejestr, potem stary katalog
    again.export(tmp_path / "nowa-kopia")
    assert fresh.merge(tmp_path / "nowa-kopia") == 1 and fresh.merge(tmp_path / "stara-kopia") == 0
    assert fresh.find("SGL-20261027-002") is None and fresh.next_number() == 3

    again.add(_record("SGL-20261027-002", 2), [("Dokumenty/b.txt", 2, "b" * 64)])  # odnaleziona i sprawdzona
    assert not again.removed and register.Register(tmp_path / "rejestr").find("SGL-20261027-002") is not None


def test_backup_copy_follows_removal_of_the_last_disc(tmp_path, monkeypatch):
    reg_folder = tmp_path / "dane-programu" / DISCS_DIR
    reg = register.Register(reg_folder)
    reg.add(_record("SGL-20261026-001", 1), [("Dokumenty/a.txt", 1, "a" * 64)])
    monkeypatch.setattr(register, "default_folder", lambda: reg_folder)
    register.copy_to_backup(tmp_path / "kopia", None)
    reg.remove("SGL-20261026-001")
    register.copy_to_backup(tmp_path / "kopia", None)
    copied = register.Register(tmp_path / "kopia" / DISCS_DIR)
    assert not copied.records and [item["label"] for item in copied.removed] == ["SGL-20261026-001"]


def test_strange_removal_marks_from_a_foreign_register_are_skipped(tmp_path):
    folder = tmp_path / "obcy"
    folder.mkdir()
    (folder / "register.json").write_text(json.dumps({"format": register.FORMAT, "discs": [], "removed": [
        {"label": "../zly", "number": 1, "date": "2026-10-29"}, {"label": "SGL-20261026-001", "number": "1"},
        "tekst"]}), encoding="utf-8")
    assert register.Register(folder).removed == []


def test_damaged_register_is_read_from_the_previous_copy(tmp_path):
    reg = register.Register(tmp_path)
    reg.add(_record("SGL-20261026-001", 1), [])
    reg.add(_record("SGL-20261026-002", 2), [])  # zapis przeniósł poprzednią wersję do .bak
    (tmp_path / "register.json").write_text("{zepsuty", encoding="utf-8")
    assert [r.label for r in register.Register(tmp_path).records] == ["SGL-20261026-001"]


def test_register_copy_in_an_encrypted_backup_hides_file_lists(tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20261026-001", 1, location="sejf"), [("Dokumenty/tajne.txt", 5, "c" * 64)])
    keyring = PasswordKeyring(PASSWORD)
    reg.export(tmp_path / "kopia" / DISCS_DIR, keyring)
    copied = tmp_path / "kopia" / DISCS_DIR
    assert not list(copied.rglob("*.tsv"))
    assert "tajne" not in b"".join(p.read_bytes() for p in copied.rglob("*") if p.is_file()).decode("latin-1")
    fresh = register.Register(tmp_path / "nowy-komputer")
    assert fresh.merge(copied, keyring) == 1
    assert fresh.entries("SGL-20261026-001") == [("Dokumenty/tajne.txt", 5, "c" * 64)]
    assert fresh.find("SGL-20261026-001").location == "sejf"


def test_backup_run_copies_the_register_and_browse_skips_it(tmp_path, monkeypatch):
    reg_folder = tmp_path / "dane-programu" / DISCS_DIR
    register.Register(reg_folder).add(_record("SGL-20261026-001", 1), [("Dokumenty/a.txt", 1, "a" * 64)])
    monkeypatch.setattr(register, "default_folder", lambda: reg_folder)
    source = tmp_path / "Dokumenty"
    source.mkdir()
    (source / "a.txt").write_text("a", encoding="utf-8")
    destination = tmp_path / "kopia"
    config = BackupConfig(sources=[str(source)], destination=str(destination), structure="mirror",
                          excludes=[], stamp_updates=False, catchup_passes=0, timestamp=False)
    plan = engine.plan_backup(config, Reporter())
    assert engine.run_backup(plan, None, Reporter()).ok
    assert (destination / DISCS_DIR / "register.json").is_file()
    assert (destination / DISCS_DIR / "files" / "SGL-20261026-001.tsv").is_file()
    assert DISCS_DIR not in [item.name for item in browse.list_folder(destination, "")]
    note = (destination / rescue.NOTE_NAME).read_text(encoding="utf-8-sig")
    assert f"„{DISCS_DIR}”" in note and f"“{DISCS_DIR}”" in note


def test_new_disc_carries_the_catalog_of_earlier_discs(tmp_path, beattime):  # noqa: F811
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20261020-001", 1, location="szafa"), [("Dokumenty/stary.txt", 3, "d" * 64)])
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    plan = export.plan_version(destination, version)
    staged = export.stage(plan, tmp_path / "plyta", "SGL-20261026-002", None, Reporter(), catalog=reg)
    catalog = staged.root / "catalog"
    assert json.loads((catalog / "register.json").read_text(encoding="utf-8"))["discs"][0]["location"] == "szafa"
    assert (catalog / "files" / "SGL-20261020-001.tsv").read_text(encoding="utf-8").startswith("Dokumenty/stary.txt")
    assert layout.read_info(staged.root)["catalog"] == "catalog"
    assert "catalog/register.json" in layout.read_sums((staged.root / "SHA256SUMS").read_bytes())
    assert "rejestr wcześniejszych płyt" in (staged.root / "README.txt").read_text(encoding="utf-8-sig")
    assert staged.entries and len(staged.sums_sha256) == 64


def test_a_part_of_a_version_is_checked_with_its_file_proofs(tmp_path, beattime):  # noqa: F811
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version, select=lambda key: key.startswith("Dokumenty/Umowy/"))
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    result = verify.verify_disc(staged.root, Reporter(), sums_sha256=staged.sums_sha256)
    assert result.ok and result.seal.proven and result.seal.content_matches and result.seal.proofs_ok
    root = _copy(staged, tmp_path)
    (root / "data" / "Dokumenty" / "Umowy" / "umowa najmu żółw.txt").write_text("podmiana", encoding="utf-8")
    _resum(root)
    assert verify.verify_disc(root, Reporter()).seal.content_matches is False


def test_a_forged_week_signature_in_the_backup_stops_the_disc(tmp_path, beattime):  # noqa: F811
    from cleanvault import proof

    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    seal_file = destination / version / proof.SEAL_NAME
    os.chmod(seal_file, 0o600)
    raw = json.loads(seal_file.read_text(encoding="utf-8"))
    raw["receipt"]["root_signature"] = raw["receipt"]["root_signature"][::-1]
    seal_file.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(DiscError, match="nie potwierdza"):
        export.plan_version(destination, version)


def test_a_seal_that_only_claims_to_be_complete_is_not_complete(tmp_path, beattime):  # noqa: F811
    from cleanvault import proof

    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)  # stempel jest, podpisu tygodnia jeszcze nie ma
    seal_file = destination / version / proof.SEAL_NAME
    os.chmod(seal_file, 0o600)
    raw = json.loads(seal_file.read_text(encoding="utf-8"))
    raw["status"] = "signed"
    raw["receipt"]["ots_status"] = "bitcoin"
    seal_file.write_text(json.dumps(raw), encoding="utf-8")
    assert export.plan_version(destination, version).seal.status == "stamped"


def test_a_foreign_disc_cannot_make_the_check_read_outside_it(disc, tmp_path):
    root = _copy(disc, tmp_path)
    secret = tmp_path / "sekret.txt"
    secret.write_text("nie czytać", encoding="utf-8")
    with open(root / "SHA256SUMS", "a", encoding="utf-8") as sums:
        sums.write(f"{_sha('nie czytać'.encode())}  ../sekret.txt\n")
    result = verify.verify_disc(root, Reporter())
    assert result.unsafe == ["../sekret.txt"] and not result.ok and "../sekret.txt" not in result.bad


def test_a_foreign_register_with_a_strange_label_is_skipped(tmp_path):
    foreign = tmp_path / "obcy"
    foreign.mkdir()
    (foreign / "register.json").write_text(json.dumps({"format": register.FORMAT, "discs": [
        {"label": "../../poza", "number": 1, "created": "2026-10-26T10:00:00Z", "media": "bd-r", "files": 1,
         "bytes": 1},
        {"label": "SGL-20261026-005", "number": 5, "created": "2026-10-26T10:00:00Z", "media": "bd-r",
         "files": 1, "bytes": 1},
    ]}), encoding="utf-8")
    mine = register.Register(tmp_path / "moj")
    assert mine.merge(foreign) == 1 and [r.label for r in mine.records] == ["SGL-20261026-005"]
    assert not (tmp_path / "poza.tsv").exists()
    with pytest.raises(DiscError):
        mine.add(_record("..\\poza", 9), [])


def test_a_foreign_register_with_broken_fields_is_skipped(tmp_path):
    good = {"label": "SGL-20261026-005", "number": 5, "created": "2026-10-26T10:00:00Z", "media": "bd-r",
            "files": 1, "bytes": 1}
    broken = [dict(good, label="SGL-20261026-006", created=7), dict(good, label="SGL-20261026-007", number="7"),
              dict(good, label="SGL-20261026-008", checks=["wczoraj"]),
              dict(good, label="SGL-20261026-009", set=[1, 2]), dict(good, label="SGL-20261026-010", location=None)]
    foreign = tmp_path / "obcy"
    foreign.mkdir()
    (foreign / "register.json").write_text(json.dumps({"format": register.FORMAT, "discs": [*broken, good]}),
                                           encoding="utf-8")
    mine = register.Register(tmp_path / "moj")
    assert mine.merge(foreign) == 1 and [r.label for r in mine.records] == ["SGL-20261026-005"]


def test_a_file_list_missing_after_a_merge_without_the_password_comes_later(tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20261026-001", 1), [("Dokumenty/tajne.txt", 5, "c" * 64)])
    copied = tmp_path / "kopia" / DISCS_DIR
    reg.export(copied, PasswordKeyring(PASSWORD))
    fresh = register.Register(tmp_path / "nowy-komputer")
    assert fresh.merge(copied) == 1 and fresh.entries("SGL-20261026-001") == []
    assert fresh.merge(copied, PasswordKeyring(PASSWORD)) == 0
    assert fresh.entries("SGL-20261026-001") == [("Dokumenty/tajne.txt", 5, "c" * 64)]
    assert fresh.search("TAJNE") == [("SGL-20261026-001", "Dokumenty/tajne.txt", "")]
    assert fresh.search(" ") == [] and fresh.search("brak") == []


# ------------------------------------------------------------------- zapory


def test_unsafe_and_awkward_keys_are_recognised():
    unsafe = ["../poza.txt", "Dokumenty/../../poza.txt", "/bezwzgledna.txt", "C:/Windows/x.txt", "Dokumenty/a:b",
              "Dokumenty//x", "Dokumenty/a\\b"]
    awkward = ["Dokumenty/CON", "Dokumenty/nul.txt", "Dokumenty/kropka.", "Dokumenty/spacja ", "Dokumenty/a?b"]
    good = ["Dokumenty/umowa.txt", "Dokumenty/.ukryty", "Dokumenty/console.log", "Dokumenty/żółw.txt"]
    assert layout.unsafe_keys(unsafe + awkward + good) == unsafe
    assert layout.awkward_keys(awkward + good) == awkward


def test_names_awkward_in_windows_go_into_the_tar(tmp_path):
    """„nul” i „notatka.” (np. z Linuksa) nie blokują płyty — leżą w archiwum tar."""
    stored = tmp_path / "zrodlo.txt"
    stored.write_text("x", encoding="utf-8")
    items = [export.SourceFile(key, stored, "plain", 1, mtime=0.0)
             for key in ("Dokumenty/nul", "Dokumenty/notatka.", "Dokumenty/zwykly.txt")]
    planned = export.DiscPlan(tmp_path, "", export.SealInfo(), items)
    staged = export.stage(planned, tmp_path / "plyta", LABEL, None, Reporter(), redundancy=0)
    assert staged.info["tar"] == [{"path": "data/LONG-PATHS.tar", "files": 2}]
    assert (staged.root / "data" / "Dokumenty" / "zwykly.txt").is_file()
    assert verify.verify_disc(staged.root, Reporter()).ok


def test_unsealed_version_keeps_files_named_like_program_files(tmp_path):
    """Notatka ratunkowa i pliki *.tmp są plikami programu tylko w głównym folderze kopii."""
    source = tmp_path / "Dokumenty"
    (source / "skrypty").mkdir(parents=True)
    for name in ("odzyskaj.py", "JAK ODZYSKAC DANE - HOW TO RECOVER.txt", "notatki.tmp", "zwykly.txt"):
        (source / "skrypty" / name).write_text(name, encoding="utf-8")
    destination = tmp_path / "kopia"
    version = _backup(source, destination, timestamp=False)
    plan = export.plan_version(destination, version)
    assert sorted(f.key for f in plan.files) == sorted(
        f"Dokumenty/skrypty/{name}" for name in ("odzyskaj.py", "JAK ODZYSKAC DANE - HOW TO RECOVER.txt",
                                                 "notatki.tmp", "zwykly.txt"))


def test_estimate_needs_known_sizes(tmp_path):
    item = export.SourceFile("Dokumenty/a.bin", tmp_path / "a.bin.cvrecipe.cvlt", "chunked", None)
    with pytest.raises(DiscError):
        export.estimate_bytes(export.DiscPlan(tmp_path, "", export.SealInfo(), [item]))


def test_a_full_disc_folder_is_not_reported_as_a_damaged_backup(tmp_path, monkeypatch):
    import errno

    stored = tmp_path / "zrodlo.txt"
    stored.write_text("x", encoding="utf-8")
    items = [export.SourceFile(f"Dokumenty/{n}.txt", stored, "plain", 1) for n in range(3)]

    def full(*_args, **_kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(export, "_export", full)
    with pytest.raises(DiscError, match="Zapis w folderze płyty"):
        export.stage(export.DiscPlan(tmp_path, "", export.SealInfo(), items), tmp_path / "plyta", LABEL, None,
                     Reporter(), redundancy=0)


def test_a_path_out_of_the_disc_folder_never_gets_written(tmp_path):
    stored = tmp_path / "zrodlo.txt"
    stored.write_text("x", encoding="utf-8")
    item = export.SourceFile("../../poza.txt", stored, "plain", 1)
    root = tmp_path / "plyty" / "plyta"
    planned = export.DiscPlan(tmp_path, "", export.SealInfo(), [item], unsafe=layout.unsafe_keys([item.key]))
    with pytest.raises(DiscError):
        export.stage(planned, root, LABEL, None, Reporter())
    unguarded = export.DiscPlan(tmp_path, "", export.SealInfo(), [item])  # sama druga zapora
    with pytest.raises(DiscError):
        export.stage(unguarded, root, LABEL, None, Reporter())
    assert not (tmp_path / "poza.txt").exists() and not (tmp_path / "plyty" / "poza.txt").exists()


def test_par2_repair_keeps_a_restored_file_whose_name_ends_in_digits(tmp_path):
    root = tmp_path / "plyta"
    (root / "data").mkdir(parents=True)
    (root / "data" / "archiwum.001").write_bytes(os.urandom(50_000))
    (root / "data" / "archiwum.002").write_bytes(os.urandom(50_000))
    files = [("data/archiwum.001", 50_000), ("data/archiwum.002", 50_000)]
    sets = par2.plan_sets(files, redundancy=100)
    par2.create(root, sets, Reporter())
    layout.write_sums(root)
    original = (root / "data" / "archiwum.001").read_bytes()
    (root / "data" / "archiwum.001").unlink()
    assert par2.repair(root, Reporter()).lost == []
    assert (root / "data" / "archiwum.001").read_bytes() == original
    assert _sha(original) == layout.read_sums((root / "SHA256SUMS").read_bytes())["data/archiwum.001"]


@pytest.mark.parametrize("existed", [True, False], ids=["folder-byl", "folder-nowy"])
def test_an_interrupted_disc_leaves_the_folder_ready_for_another_try(tmp_path, monkeypatch, existed):
    """Po przerwaniu (albo pełnym dysku, błędzie par2) folder płyty jest znów pusty — ponowna
    próba nie trafia na „folder nie jest pusty”, choć pliki z płyty bywają tylko do odczytu."""
    stored = tmp_path / "zrodlo.txt"
    stored.write_text("x", encoding="utf-8")
    items = [export.SourceFile(f"Dokumenty/{n}.txt", stored, "plain", 1) for n in range(3)]
    planned = export.DiscPlan(tmp_path, "", export.SealInfo(), items)
    root = tmp_path / "plyta"
    if existed:
        root.mkdir()
    real = export._export
    done: list[Path] = []

    def interrupted(item, target, *args):
        if done:
            raise OperationCancelled("Operacja przerwana przez użytkownika.")
        result = real(item, target, *args)
        os.chmod(target, stat.S_IREAD)
        done.append(target)
        return result

    monkeypatch.setattr(export, "_export", interrupted)
    with pytest.raises(OperationCancelled):
        export.stage(planned, root, LABEL, None, Reporter(), redundancy=0)
    assert done and root.is_dir() == existed and (not existed or not any(root.iterdir()))
    monkeypatch.setattr(export, "_export", real)
    staged = export.stage(planned, root, LABEL, None, Reporter(), redundancy=0)
    assert verify.verify_disc(staged.root, Reporter()).ok


@pytest.mark.skipif(sys.platform != "win32", reason="blokady plików Windows")
def test_a_backup_file_open_in_another_program_is_named_and_not_called_damaged(tmp_path):
    import ctypes
    from ctypes import wintypes

    stored = tmp_path / "archiwum.pst"
    stored.write_bytes(b"x" * 4096)
    planned = export.DiscPlan(tmp_path, "", export.SealInfo(), [export.SourceFile("Poczta/archiwum.pst", stored,
                                                                                    "plain", 4096)])
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateFileW(str(stored), 0x80000000, 0, None, 3, 0x80, None)  # bez współdzielenia
    try:
        with pytest.raises(DiscError, match="otwarte w innym programie") as caught:
            export.stage(planned, tmp_path / "plyta", LABEL, None, Reporter(), redundancy=0)
    finally:
        kernel32.CloseHandle(handle)
    assert "archiwum.pst" in str(caught.value) and "odtworzyć" not in str(caught.value)
    assert not (tmp_path / "plyta").exists()


def test_a_failed_write_leaves_no_temporary_file(tmp_path):
    (tmp_path / layout.README_NAME).mkdir()  # w miejscu pliku folder — podmiana się nie uda
    with pytest.raises(OSError):
        layout.write_file(tmp_path / layout.README_NAME, b"opis")
    assert [path.name for path in tmp_path.iterdir()] == [layout.README_NAME]


def test_a_disc_made_before_the_week_closes_is_whole_and_waits_for_the_signature(tmp_path, beattime):  # noqa: F811
    # Kreator pozwala nagrać płytę przed pełną pieczęcią, a sprawdzenie obrazu ją odrzucało
    # („tydzień stempla jeszcze się nie zamknął”) — instalacja próbna 3.1.0.
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)  # stempel jest, podpisu tygodnia jeszcze nie ma
    plan = export.plan_version(destination, version)
    assert plan.seal.status == "stamped"
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    result = verify.verify_disc(staged.root, Reporter(), sums_sha256=staged.sums_sha256)
    assert result.ok and result.seal.waiting and not result.seal.proven, result.describe()
    assert "podpisu tygodnia" in result.describe()


def test_the_wizard_fetches_the_week_signature_before_the_disc(tmp_path, beattime):  # noqa: F811
    # pieczęć wersji z szablonu bez znaczników czasu nie dostaje podpisu tygodnia po kopii
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    beattime.close_week()
    stamped = list(beattime.digests)
    export.refresh_seal(destination, version, proof.BeatTimeClient())
    assert export.plan_version(destination, version).seal.status == "signed"
    assert beattime.digests == stamped  # tylko podpis po sumie — nic nowego do dziennika


def test_a_seal_outside_the_log_is_not_sent_by_the_wizard(tmp_path, beattime, monkeypatch):  # noqa: F811
    destination = tmp_path / "kopia"
    real_client = proof.BeatTimeClient
    monkeypatch.setattr(proof, "BeatTimeClient", lambda *args: real_client("http://127.0.0.1:9"))
    version = _backup(_source(tmp_path), destination)  # bez połączenia: pieczęć czeka (pending)
    monkeypatch.setattr(proof, "BeatTimeClient", real_client)
    export.refresh_seal(destination, version, proof.BeatTimeClient())
    assert export.plan_version(destination, version).seal.status == "pending" and beattime.digests == []
