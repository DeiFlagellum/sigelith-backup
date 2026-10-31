"""Płyty archiwalne: zawartość płyty przygotowana z wersji kopii (cleanvault/disc).

Najważniejsze: na płycie leżą zwykłe pliki — odszyfrowane, złożone z fragmentów
i zgodne z oznakowanym spisem — a nie formaty programu; pieczęć wersji przechodzi
bez zmian i każdy plik z płyty ma dowód, który sprawdza się jak dowód z kopii;
``SHA256SUMS`` obejmuje całą płytę; uszkodzona albo podmieniona kopia nie trafia
na płytę po cichu.
"""

from __future__ import annotations

import codecs
import datetime
import hashlib
import json
import os
import shutil
import stat
import tempfile
import uuid
from pathlib import Path

import pytest
from test_proof import FakeBeatTime

from cleanvault import chunks, cosign, engine, fileproof, proof, sigelith
from cleanvault.crypto import OperationCancelled, PasswordKeyring
from cleanvault.disc import export, layout, media, readme
from cleanvault.engine import BackupConfig, Reporter

PASSWORD = "Bardzo-dlugie-haslo-kopii-2026!"
NOW = 1_793_000_000.0  # 2026-10-26, stała data w opisie płyty
LABEL = "SGL-20261026-001"


def short_folder():
    """Krótki folder roboczy zamiast folderu pytesta — dla fixture ``tmp_path`` w testach płyt.

    Folder płyty ma limit długości ścieżki (``layout.MAX_ROOT``) — przy długim folderze
    bazowym pytesta testy padałyby tylko z tego powodu. Zwykłe uprawnienia: z folderu
    pytesta (tylko właściciel) Windows montuje obraz bez litery napędu.
    """
    folder = Path(tempfile.gettempdir()) / f"sgl-{uuid.uuid4().hex[:10]}"
    folder.mkdir()
    yield folder

    def unlock(function, path, _error):  # pliki skopiowane z płyty mają atrybut „tylko do odczytu”
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        function(path)

    shutil.rmtree(folder, onexc=unlock)


@pytest.fixture()
def tmp_path():
    yield from short_folder()


@pytest.fixture()
def beattime(monkeypatch):
    fake = FakeBeatTime()
    monkeypatch.setattr(proof, "BASE_URL", fake.url)
    monkeypatch.setattr(proof, "PINNED_KEYS", ({"public_key": fake.public_b64, "active_from": "2026-09-21"},))
    monkeypatch.setattr(cosign, "COSIGNERS", fake.cosigners)
    yield fake
    fake.server.shutdown()


@pytest.fixture()
def small_chunks(monkeypatch):
    monkeypatch.setattr(chunks, "DELTA_MIN_SIZE", 1024 * 1024)
    monkeypatch.setattr(chunks, "MIN_CHUNK", 16 * 1024)
    monkeypatch.setattr(chunks, "AVG_CHUNK", 64 * 1024)
    monkeypatch.setattr(chunks, "MAX_CHUNK", 256 * 1024)
    monkeypatch.setattr(chunks, "WINDOW", 1024 * 1024)


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "Dokumenty"
    (source / "Umowy").mkdir(parents=True)
    (source / "Umowy" / "umowa najmu żółw.txt").write_text("treść umowy", encoding="utf-8")
    (source / "faktura.txt").write_text("faktura 2026/09", encoding="utf-8")
    (source / "notatka.txt").write_text("notatka", encoding="utf-8")
    return source


def _backup(source: Path, destination: Path, keyring=None, timestamp: bool = True) -> str:
    config = BackupConfig(sources=[str(source)], destination=str(destination), structure="dated",
                          excludes=[], stamp_updates=False, catchup_passes=0, timestamp=timestamp,
                          encrypt=keyring is not None)
    plan = engine.plan_backup(config, Reporter())
    result = engine.run_backup(plan, keyring, Reporter())
    assert result.ok, result.errors
    return plan.version


def _complete(fake: FakeBeatTime, folder: Path) -> None:
    """Pełna pieczęć: tydzień zamknięty i podpisany, kotwica w Bitcoinie potwierdzona."""
    fake.close_week()
    original = fake.payload

    def payload(digest):
        body = original(digest)
        body["ots_status"] = "bitcoin"
        return body

    fake.payload = payload
    assert proof.refresh(folder, proof.BeatTimeClient()).status == "signed"


def _writable(path: Path) -> Path:
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    return path


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ drzewo


@pytest.mark.parametrize("count", [1, 2, 3, 5, 8, 13, 33, 70])
def test_levels_give_the_same_paths_as_merkle_path(count):
    leaves = [hashlib.sha256(bytes([i])).digest() for i in range(count)]
    levels = fileproof.merkle_levels(leaves)
    assert levels[-1][0] == fileproof.merkle_root(leaves)
    for i in range(count):
        assert fileproof.path_from_levels(levels, i) == fileproof.merkle_path(leaves, i)


# ------------------------------------------------------------------- układ


def test_label_has_the_date_and_a_global_number():
    assert layout.label(datetime.date(2026, 10, 26), 7) == "SGL-20261026-007"
    assert layout.label(datetime.date(2026, 10, 26), 1234) == "SGL-20261026-1234"


def test_media_table_matches_the_disc_standards():
    """BD-R z domyślnym obszarem zapasowym — tyle podał SE-506 z czystą M-DISC BD-R (27.10.2026)."""
    assert media.by_key("bd-r").capacity == 11_826_176 * 2048
    assert media.by_key("bd-r-dl").capacity == 23_652_352 * 2048
    assert media.by_key("bd-r-xl").bdxl and not media.by_key("bd-r").bdxl
    assert all(m.usable < m.capacity and m.usable % media.SECTOR == 0 for m in media.MEDIA)


def test_names_longer_than_udf_allows_are_reported():
    fits = ["Dokumenty/" + "a" * 127, "Dokumenty/" + "ż" * 127, "krótka.txt"]
    assert layout.too_long_names(fits) == []
    long = "Dokumenty/" + "b" * 128
    emoji = "Dokumenty/" + "😀" * 64  # 128 jednostek UTF-16
    assert layout.too_long_names([long, emoji, *fits]) == [long, emoji]


def test_footprint_rounds_to_sectors_and_counts_entries():
    one = layout.footprint([("data/a.txt", 1)])
    assert one >= 2 * media.SECTOR
    assert layout.footprint([("data/a.bin", 10 * media.SECTOR + 1)]) - one == 10 * media.SECTOR
    many = layout.footprint((f"data/x/{i:04d}.txt", 1) for i in range(1000))
    assert many - one >= 999 * 2 * media.SECTOR  # sektor danych i sektor wpisu na każdy drobny plik


def test_sums_cover_every_file_except_themselves(tmp_path):
    (tmp_path / "data" / "żółw").mkdir(parents=True)
    (tmp_path / "data" / "żółw" / "plik.txt").write_bytes(b"abc")
    (tmp_path / "README.txt").write_bytes(b"x")
    assert layout.write_sums(tmp_path) == 2
    raw = (tmp_path / "SHA256SUMS").read_bytes()
    assert not raw.startswith(codecs.BOM_UTF8) and b"\r" not in raw
    assert raw.decode("utf-8").splitlines() == [f"{_sha(b'x')}  README.txt", f"{_sha(b'abc')}  data/żółw/plik.txt"]
    assert layout.read_sums(raw) == {"README.txt": _sha(b"x"), "data/żółw/plik.txt": _sha(b"abc")}
    layout.write_sums(tmp_path)  # drugi raz: SHA256SUMS nie wpisuje samego siebie
    assert "SHA256SUMS" not in layout.read_sums((tmp_path / "SHA256SUMS").read_bytes())


# ------------------------------------------------------------- z wersji kopii


def test_disc_from_a_version_with_a_complete_seal(tmp_path, beattime):
    source = _source(tmp_path)
    destination = tmp_path / "kopia"
    version = _backup(source, destination)
    folder = destination / version
    _complete(beattime, folder)

    plan = export.plan_version(destination, version)
    assert plan.seal.complete and len(plan.files) == 3 and not plan.missing and not plan.long_names
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter(), now=NOW)
    root = staged.root

    # zwykłe pliki w układzie z kopii, bez żadnego formatu programu
    data = root / "data" / "Dokumenty"
    assert (data / "Umowy" / "umowa najmu żółw.txt").read_text(encoding="utf-8") == "treść umowy"
    assert (data / "faktura.txt").read_text(encoding="utf-8") == "faktura 2026/09"
    leftovers = [p for p in layout.walk(root) if ".cleanvault" in p or p.endswith((".cvlt", ".cvrecipe", ".tmp", ".part"))]
    assert leftovers == []
    assert abs(os.stat(data / "notatka.txt").st_mtime - os.stat(source / "notatka.txt").st_mtime) < 2

    # SHA256SUMS obejmuje całą płytę i się zgadza
    sums = layout.read_sums((root / "SHA256SUMS").read_bytes())
    assert set(sums) == set(layout.walk(root)) - {"SHA256SUMS"}
    assert all(_sha((root / rel).read_bytes()) == digest for rel, digest in sums.items())

    info = layout.read_info(root)
    assert info["label"] == LABEL and info["files"] == staged.files == 3
    assert info["created"] == "2026-10-26T07:33:20Z"
    assert info["seal"]["kind"] == "statement" and info["seal"]["status"] == "complete"

    # pieczęć wersji bez zmian, potwierdzenie sprawdza się samo
    assert (root / "seal" / "SEAL-STATEMENT.txt").read_bytes() == (folder / proof.STATEMENT_NAME).read_bytes()
    assert (root / "seal" / "INDEX.txt").read_bytes() == (folder / proof.INDEX_NAME).read_bytes()
    beatproof = json.loads((root / "seal" / "SEAL-STATEMENT.txt.beatproof").read_text(encoding="utf-8"))
    assert beatproof["digest"] == _sha((root / "seal" / "SEAL-STATEMENT.txt").read_bytes())
    assert sigelith.proof_problems(beatproof) == []

    # każdy plik z płyty ma dowód — ten sam, który wystawia kopia
    statement = (root / "seal" / "SEAL-STATEMENT.txt").read_text(encoding="utf-8")
    lines = [json.loads(line) for line in (root / "seal" / "file-proofs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [line["path"] for line in lines] == sorted(f.key for f in plan.files)
    for line in lines:
        content = (root / "data" / line["path"]).read_bytes()
        doc = export.file_proof_document(line, statement, beatproof)
        assert fileproof.problems(doc, _sha(content), len(content)) == []
        reference = fileproof.build(folder, line["path"])
        assert doc["merkle_path"] == reference["merkle_path"] and doc["leaf"] == reference["leaf"]

    raw = (root / "README.txt").read_bytes()
    assert raw.startswith(codecs.BOM_UTF8)
    text = raw.decode("utf-8-sig")
    for phrase in (LABEL, "istniały już w chwili stempla", "already existed at the time of the stamp",
                   "existierten bereits zum Zeitpunkt des"):
        assert phrase in text
    assert "nie była jeszcze pełna" not in text


def test_a_part_of_a_version_carries_proofs_only_for_its_files(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version, select=lambda key: key.startswith("Dokumenty/Umowy/"))
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    lines = (staged.root / "seal" / "file-proofs.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["path"] for line in lines] == ["Dokumenty/Umowy/umowa najmu żółw.txt"]
    assert not (staged.root / "data" / "Dokumenty" / "faktura.txt").exists()
    # spisu całej wersji nie ma: zdradzałby nazwy i sumy plików spoza płyty
    assert not (staged.root / "seal" / "INDEX.txt").exists()
    assert layout.read_info(staged.root)["seal"]["index"] is None
    everything = b"".join(p.read_bytes() for p in staged.root.rglob("*") if p.is_file() and "tools" not in p.parts)
    assert b"faktura" not in everything and b"notatka" not in everything


@pytest.mark.skipif(not chunks.AVAILABLE, reason="brak skompilowanego FastCDC")
@pytest.mark.parametrize("encrypted", [False, True])
def test_plan_reads_each_folder_once_and_finds_what_the_audit_finds(tmp_path, beattime, small_chunks, monkeypatch,
                                                                    encrypted):
    # pytanie dysku o każdy plik osobno to minuty przed listą folderów w kreatorze (instalacja próbna 3.1.0)
    from cleanvault import audit

    source = _source(tmp_path)
    (source / "Umowy" / "duży.bin").write_bytes(os.urandom(3 * 1024 * 1024))  # przepis z fragmentami
    keyring = PasswordKeyring(PASSWORD) if encrypted else None
    destination = tmp_path / "kopia"
    version = _backup(source, destination, keyring)
    _complete(beattime, destination / version)
    folder = destination / version
    keys = [key for key, _size, _sha in fileproof.read_index(folder)]
    # nazwa na dysku różna od spisu wielkością liter — Windows ją znajdzie, słownik z folderu nie
    renamed = audit._stored(folder, keys[0])[0]
    _writable(renamed).rename(renamed.with_name(renamed.name.upper()))
    listed = []
    real_scandir = os.scandir
    monkeypatch.setattr(os, "scandir", lambda path: listed.append(str(path)) or real_scandir(path))
    plan = export.plan_version(destination, version, keyring=keyring)
    monkeypatch.setattr(os, "scandir", real_scandir)
    assert {f.key: (f.stored, f.kind) for f in plan.files} == {key: audit._stored(folder, key) for key in keys}
    assert {f.kind for f in plan.files} == ({"encrypted", "chunked"} if encrypted else {"plain", "chunked"})
    assert all(f.mtime == os.stat(f.stored).st_mtime for f in plan.files) and not plan.missing
    folders = 1 + sum(1 for p in folder.rglob("*") if p.is_dir())
    assert len(listed) == len(set(listed)) <= folders


def test_loading_a_version_stops_when_asked(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path / "z-pieczecia"), destination)
    with pytest.raises(OperationCancelled):
        export.plan_version(destination, version, cancel=lambda: True)
    plain = _backup(_source(tmp_path / "bez-pieczeci"), tmp_path / "kopia-bez", timestamp=False)
    with pytest.raises(OperationCancelled):
        export.plan_version(tmp_path / "kopia-bez", plain, cancel=lambda: True)


@pytest.mark.skipif(not chunks.AVAILABLE, reason="brak skompilowanego FastCDC")
def test_encrypted_and_chunked_files_come_out_plain(tmp_path, beattime, small_chunks):
    source = _source(tmp_path)
    big = os.urandom(3 * 1024 * 1024)
    (source / "duży.bin").write_bytes(big)
    keyring = PasswordKeyring(PASSWORD)
    destination = tmp_path / "kopia"
    version = _backup(source, destination, keyring)
    _complete(beattime, destination / version)

    plan = export.plan_version(destination, version)
    assert plan.needs_password and {f.kind for f in plan.files} == {"encrypted", "chunked"}
    with pytest.raises(export.DiscError):
        export.stage(plan, tmp_path / "bez-hasla", LABEL, None, Reporter())
    with pytest.raises(export.DiscError):
        export.stage(plan, tmp_path / "zle-haslo", LABEL, PasswordKeyring("zupelnie-inne-haslo-2026"), Reporter())

    staged = export.stage(plan, tmp_path / "plyta", LABEL, keyring, Reporter())
    data = staged.root / "data" / "Dokumenty"
    assert (data / "duży.bin").read_bytes() == big
    assert (data / "faktura.txt").read_text(encoding="utf-8") == "faktura 2026/09"
    sums = layout.read_sums((staged.root / "SHA256SUMS").read_bytes())
    assert sums["data/Dokumenty/duży.bin"] == _sha(big)


def test_a_damaged_file_in_the_backup_stops_the_disc(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    _writable(destination / version / "Dokumenty" / "faktura.txt").write_text("podmieniona", encoding="utf-8")
    plan = export.plan_version(destination, version)
    with pytest.raises(export.DiscError, match=r"faktura\.txt"):
        export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())


def test_a_missing_file_stops_the_disc(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    _writable(destination / version / "Dokumenty" / "notatka.txt").unlink()
    plan = export.plan_version(destination, version)
    assert plan.missing == ["Dokumenty/notatka.txt"]
    with pytest.raises(export.DiscError, match=r"notatka\.txt"):
        export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())


def test_a_forged_version_list_is_refused(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    _complete(beattime, destination / version)
    index = _writable(destination / version / proof.INDEX_NAME)
    index.write_bytes(index.read_bytes().replace(b"faktura", b"fakturA"))
    with pytest.raises(export.DiscError):
        export.plan_version(destination, version)


def test_the_target_folder_must_be_empty(tmp_path, beattime):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    target = tmp_path / "plyta"
    target.mkdir()
    (target / "cudzy.txt").write_text("x", encoding="utf-8")
    with pytest.raises(export.DiscError):
        export.stage(export.plan_version(destination, version), target, LABEL, None, Reporter())


def test_a_version_without_a_seal_goes_on_disc_with_computed_sums(tmp_path):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination, timestamp=False)
    plan = export.plan_version(destination, version)
    assert plan.seal.kind == "" and len(plan.files) == 3
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    assert layout.read_info(staged.root)["seal"] is None and not (staged.root / "seal").exists()
    sums = layout.read_sums((staged.root / "SHA256SUMS").read_bytes())
    assert sums["data/Dokumenty/notatka.txt"] == _sha(b"notatka")
    text = (staged.root / "README.txt").read_text(encoding="utf-8-sig")
    assert "PIECZĘĆ SIGELITH" not in text
    assert "3. JAK NAPRAWIĆ USZKODZONE PLIKI" in text and "4. PRZECHOWYWANIE I KONTROLA" in text


def test_a_seal_waiting_for_sigelith_is_described_with_its_page(tmp_path, monkeypatch):
    monkeypatch.setattr(proof, "BASE_URL", "http://127.0.0.1:9")  # Sigelith nieosiągalny: pieczęć odłożona
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    plan = export.plan_version(destination, version)
    assert plan.seal.status == "pending"
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    seal = layout.read_info(staged.root)["seal"]
    assert seal["beatproof"] is None and not (staged.root / "seal" / "SEAL-STATEMENT.txt.beatproof").exists()
    text = (staged.root / "README.txt").read_text(encoding="utf-8-sig")
    assert seal["proof_page"] in text and "czekała jeszcze na zapis" in text


# --------------------------------------------------------------------- README

SEAL = {
    "kind": "statement", "status": "complete", "digest": "ab" * 32, "stamped_utc": "2026-10-20T12:17:00Z",
    "stamped": "seal/SEAL-STATEMENT.txt", "index": "seal/INDEX.txt",
    "beatproof": "seal/SEAL-STATEMENT.txt.beatproof", "file_proofs": "seal/file-proofs.jsonl",
    "proof_page": "https://sigelith.org/proof/?h=" + "ab" * 32,
}


def _info(**seal) -> dict:
    return {
        "format": layout.FORMAT, "label": LABEL, "created": "2026-10-26T14:03:00Z",
        "generator": "Sigelith Backup 3.0.0", "source": {"kind": "version", "version": "2026-10-20_@512"},
        "files": 1234, "bytes": 12_345_678_901, "data": "data", "sums": "SHA256SUMS",
        "seal": {**SEAL, **seal} if seal else None,
    }


def test_readme_is_in_three_languages_and_fits_a_text_window():
    text = readme.readme_text(_info(status="complete"))
    for marker in ("PL — POLSKI", "EN — ENGLISH", "DE — DEUTSCH", "2026-10-20 12:17 UTC"):
        assert marker in text
    assert "1 234 pliki" in text and "1,234 files" in text and "1.234 Dateien" in text
    assert "12,3 GB" in text and "12.3 GB" in text
    too_wide = [line for line in text.splitlines() if len(line) > 80 and "https://" not in line]
    assert too_wide == []


def test_readme_explains_the_two_of_three_signatures_in_every_language():
    index_seal = {"kind": "index", "stamped": "seal/INDEX.txt", "beatproof": "seal/INDEX.txt.beatproof",
                  "file_proofs": None}
    for seal in ({}, index_seal):
        text = readme.readme_text(_info(cosign="seal/SEAL-STATEMENT.txt.cosign.json", **seal))
        for marker in ("„2 z 3”", '"2 of 3"', "„2 von 3“", "https://sigelith.org/spec/#cosigners"):
            assert marker in text, marker
        assert [line for line in text.splitlines() if len(line) > 80 and "https://" not in line] == []
    assert "cosign" not in readme.readme_text(_info(status="complete"))


def test_readme_explains_an_incomplete_seal():
    text = readme.readme_text(_info(status="signed"))
    assert "nie była jeszcze pełna" in text and "not yet complete" in text and "noch nicht vollständig" in text
    assert SEAL["proof_page"] in text


def test_readme_for_a_seal_from_before_3_0():
    text = readme.readme_text(_info(kind="index", stamped="seal/INDEX.txt",
                                    beatproof="seal/INDEX.txt.beatproof", file_proofs=None))
    assert "INDEX.txt.beatproof" in text and "file-proofs.jsonl" not in text


def test_readme_counts_in_polish_grammar():
    assert readme._pl_files(1) == "1 plik"
    assert readme._pl_files(3) == "3 pliki"
    assert readme._pl_files(12) == "12 plików"
    assert readme._pl_files(22) == "22 pliki"
    assert readme._pl_files(25) == "25 plików"


def test_disc_contents_go_by_content_not_by_name(tmp_path):
    # na płytę nie mogą trafić zaszyfrowane bajty pod jawną nazwą (kopie z 3.0.0 ze zmienionym szyfrowaniem)
    import io

    from cleanvault import crypto

    key = PasswordKeyring(PASSWORD)
    plain = tmp_path / "jawny.txt.cvlt"
    plain.write_bytes(b"jawna tresc")
    source = tmp_path / "zrodlo.txt"
    source.write_bytes(b"zaszyfrowana tresc")
    hidden = tmp_path / "ukryty.txt"
    crypto.encrypt_file(source, hidden, key)
    for item, expected in ((export.SourceFile("a/jawny.txt", plain, "encrypted", 11), b"jawna tresc"),
                           (export.SourceFile("a/ukryty.txt", hidden, "plain", 18), b"zaszyfrowana tresc")):
        out = io.BytesIO()
        export._pour(item, out, key, None, Reporter())
        assert out.getvalue() == expected
    with pytest.raises(export.DiscError):
        export._pour(export.SourceFile("a/ukryty.txt", hidden, "plain", 18), io.BytesIO(), None, None, Reporter())
