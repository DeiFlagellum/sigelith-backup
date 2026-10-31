"""Archiwum ad hoc (cleanvault/disc/archive.py): dowolne pliki i foldery z pieczęcią na płytę.

Najważniejsze: archiwum ma pieczęć w tym samym formacie co wersja kopii i daje taką samą
płytę (pieczęć, dowody plików, podpisy, szyfrowanie); płyta powstaje tylko z dokładnie tych
plików, które oznakowano — zmieniony albo brakujący plik ją zatrzymuje, a nowe pliki są tylko
wymieniane; pieczęć uzupełnia się w tle i program raz przypomina, że archiwum można nagrać.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from test_disc import LABEL, _complete, beattime, short_folder  # noqa: F401 — fixture

from cleanvault import engine, fileproof, proof
from cleanvault.crypto import OperationCancelled
from cleanvault.disc import DiscError, archive, encryption, export, layout, verify
from cleanvault.engine import BackupConfig, Reporter


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


def _selection(tmp_path: Path) -> list[Path]:
    docs = tmp_path / "dysk" / "Dokumenty"
    (docs / "Zdjęcia").mkdir(parents=True)
    (docs / "Zdjęcia" / "żółw na plaży.jpg").write_bytes(os.urandom(200_000))
    (docs / "faktura.txt").write_text("faktura 2026", encoding="utf-8")
    (docs / "Thumbs.db").write_bytes(b"miniatury")  # wykluczony jak w kopii
    other = tmp_path / "drugi" / "Dokumenty"  # ta sama nazwa folderu → osobna etykieta
    other.mkdir(parents=True)
    (other / "list.txt").write_text("list", encoding="utf-8")
    contract = tmp_path / "pulpit" / "umowa.pdf"
    contract.parent.mkdir(parents=True)
    contract.write_bytes(os.urandom(50_000))
    return [docs, other, contract]


def _create(tmp_path: Path, name: str = "Umowy 2026") -> archive.Archive:
    return archive.create(_selection(tmp_path), name, proof.BeatTimeClient(), Reporter(), root=tmp_path / "archiwa")


def test_an_archive_of_folders_and_files_is_sealed_like_a_version(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    keys = [key for key, _size, _sha in fileproof.read_index(made.folder)]
    assert keys == ["Dokumenty/Zdjęcia/żółw na plaży.jpg", "Dokumenty/faktura.txt", "Dokumenty_2/list.txt",
                    "umowa.pdf"]
    assert made.files == 4 and made.name == "Umowy 2026" and made.seal.status == "stamped"
    assert {proof.INDEX_NAME, proof.STATEMENT_NAME, proof.SEAL_NAME, archive.INFO_NAME} <= {
        p.name for p in made.folder.iterdir()}
    assert archive.load_all(tmp_path / "archiwa") == [made]
    assert beattime.digests == [made.seal.digest]  # do Sigelith poszła tylko suma oświadczenia


def test_loading_an_archive_stops_when_asked(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    with pytest.raises(OperationCancelled):
        archive.plan_archive(made, cancel=lambda: True)


def test_a_complete_archive_makes_a_verified_disc(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    _complete(beattime, made.folder)
    plan, notes = archive.plan_archive(made)
    assert not notes and plan.seal.status == "complete" and plan.source["name"] == "Umowy 2026"
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter(), client=proof.BeatTimeClient())
    info = layout.read_info(staged.root)
    assert info["source"] == {"kind": "archive", "id": made.id, "name": "Umowy 2026"}
    assert (staged.root / "data" / "umowa.pdf").read_bytes() == (tmp_path / "pulpit" / "umowa.pdf").read_bytes()
    result = verify.verify_disc(staged.root, Reporter(), sums_sha256=staged.sums_sha256)
    assert result.ok and result.seal.proven and result.seal.content_matches and result.seal.signatures == 3
    readme_text = (staged.root / "README.txt").read_text(encoding="utf-8-sig")
    assert "archiwum „Umowy 2026”" in readme_text and 'archive "Umowy 2026"' in readme_text


def test_an_archive_can_go_on_an_encrypted_disc(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    _complete(beattime, made.folder)
    plan, _notes = archive.plan_archive(made)
    disc_key = encryption.DiscEncryption(encryption.generate_password())
    staged = export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter(), encryption=disc_key)
    result = verify.verify_disc(staged.root, Reporter(), password=disc_key.password)
    assert result.ok and result.seal.content_matches and result.seal.proofs_ok


def test_a_changed_or_missing_file_stops_the_disc_and_says_which(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    (tmp_path / "dysk" / "Dokumenty" / "faktura.txt").write_text("faktura 2026 — poprawiona", encoding="utf-8")
    (tmp_path / "drugi" / "Dokumenty" / "list.txt").unlink()
    with pytest.raises(archive.ArchiveChanged) as caught:
        archive.plan_archive(made)
    assert caught.value.changed == ["Dokumenty/faktura.txt"] and caught.value.missing == ["Dokumenty_2/list.txt"]
    assert "Utwórz nowe archiwum" in str(caught.value)


def test_same_size_content_change_is_caught_while_writing_the_disc(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    contract = tmp_path / "pulpit" / "umowa.pdf"
    contract.write_bytes(os.urandom(50_000))  # ten sam rozmiar, inna treść
    plan, _notes = archive.plan_archive(made)
    with pytest.raises(DiscError, match="zmieniły się od utworzenia archiwum") as caught:
        export.stage(plan, tmp_path / "plyta", LABEL, None, Reporter())
    assert "umowa.pdf" in str(caught.value) and not (tmp_path / "plyta").exists()


def test_new_files_in_the_folders_are_only_mentioned(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    (tmp_path / "dysk" / "Dokumenty" / "nowy.txt").write_text("nowy", encoding="utf-8")
    plan, notes = archive.plan_archive(made)
    assert len(notes) == 1 and "Dokumenty/nowy.txt" in notes[0]
    assert "Dokumenty/nowy.txt" not in [f.key for f in plan.files]


def test_the_owner_is_reminded_once_when_the_seal_is_complete(tmp_path, beattime):  # noqa: F811
    made = _create(tmp_path)
    archive.set_remind(made, True)
    client = proof.BeatTimeClient()
    assert archive.refresh_all(client, tmp_path / "archiwa") == []  # tydzień jeszcze otwarty
    _complete(beattime, made.folder)
    due = archive.refresh_all(client, tmp_path / "archiwa")
    assert [a.id for a in due] == [made.id] and "Umowy 2026" in archive.reminder(due[0])
    assert archive.refresh_all(client, tmp_path / "archiwa") == []  # przypomnienie tylko raz
    other = proof.BeatTimeClient("https://example.invalid")  # pieczęć z innej usługi — nie ruszamy
    assert archive.refresh_all(other, tmp_path / "archiwa") == []


def test_a_backup_run_completes_archive_seals_and_reminds(tmp_path, beattime, monkeypatch):  # noqa: F811
    monkeypatch.setattr(archive, "default_root", lambda: tmp_path / "archiwa")
    made = _create(tmp_path)
    archive.set_remind(made, True)
    original = beattime.payload

    def closed_week(digest):  # tydzień zamknięty przy każdej odpowiedzi: kopia dokłada swój stempel
        beattime.close_week()
        return {**original(digest), "ots_status": "bitcoin"}

    monkeypatch.setattr(beattime, "payload", closed_week)
    source = tmp_path / "zrodlo"
    source.mkdir()
    (source / "a.txt").write_text("a", encoding="utf-8")
    config = BackupConfig(sources=[str(source)], destination=str(tmp_path / "kopia"), structure="dated",
                          excludes=[], stamp_updates=False, catchup_passes=0, timestamp=True)
    plan = engine.plan_backup(config, Reporter())
    result = engine.run_backup(plan, None, Reporter())
    assert result.ok and any("Umowy 2026" in note for note in result.notes)
    assert archive.load(made.folder).seal.status == "complete"


def test_bad_selections_and_names_are_refused(tmp_path, beattime):  # noqa: F811
    client = proof.BeatTimeClient()
    folder = tmp_path / "Dokumenty"
    (folder / "pod").mkdir(parents=True)
    (folder / "pod" / "a.txt").write_text("a", encoding="utf-8")
    root = tmp_path / "archiwa"
    with pytest.raises(DiscError, match="Nie wskazano"):
        archive.create([], "x", client, Reporter(), root=root)
    with pytest.raises(DiscError, match="Nie ma takiego"):
        archive.create([tmp_path / "brak"], "x", client, Reporter(), root=root)
    with pytest.raises(DiscError, match="zachodzą na siebie"):
        archive.create([folder, folder / "pod"], "x", client, Reporter(), root=root)
    with pytest.raises(DiscError, match="zachodzą na siebie"):
        archive.create([folder, tmp_path / "Dokumenty"], "x", client, Reporter(), root=root)
    with pytest.raises(DiscError, match="za długa"):
        archive.create([folder], "x" * (archive.MAX_NAME + 1), client, Reporter(), root=root)
    empty = tmp_path / "pusty"
    empty.mkdir()
    with pytest.raises(DiscError, match="nie ma żadnych plików"):
        archive.create([empty], "x", client, Reporter(), root=root)
    named = archive.create([folder], "  Moje\tdokumenty \n", client, Reporter(), root=root)
    assert named.name == "Moje dokumenty"
    unnamed = archive.create([folder / "pod"], "", client, Reporter(), root=root)
    assert unnamed.name.startswith("pod ")
    assert not [p for p in root.iterdir() if not (p / archive.INFO_NAME).is_file()]  # nic po nieudanych


def test_without_a_connection_the_seal_waits(tmp_path, beattime):  # noqa: F811
    offline = proof.BeatTimeClient("http://127.0.0.1:9")
    made = archive.create(_selection(tmp_path), "", offline, Reporter(), root=tmp_path / "archiwa")
    assert made.seal.status == "pending" and beattime.digests == []
    plan, _notes = archive.plan_archive(made)  # „Nagraj teraz”: płyta z pieczęcią czekającą na dziennik
    assert plan.seal.status == "pending"


@pytest.mark.skipif(sys.platform != "win32", reason="nazwy z niesparowanym znakiem tylko w Windows")
def test_a_file_with_a_broken_name_is_left_out_with_a_note(tmp_path, beattime):  # noqa: F811
    folder = tmp_path / "Dokumenty"
    folder.mkdir()
    (folder / "dobry.txt").write_text("ok", encoding="utf-8")
    (folder / "zly\udc80.txt").write_text("zly", encoding="utf-8")
    made = archive.create([folder], "", proof.BeatTimeClient(), Reporter(), root=tmp_path / "archiwa")
    assert made.files == 1 and made.notes and "zly\\udc80.txt" in made.notes[0]
