"""Okno „Płyty archiwalne” (cleanvault/ui/disc_dialog.py).

Platforma ``offscreen``: okno buduje się bez pulpitu, okna wyboru i komunikaty są
podmienione, a sprawdzenie płyty biegnie w prawdziwym wątku roboczym.
"""

from __future__ import annotations

import datetime
import hashlib
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox, QWidget

from cleanvault import __publisher__, i18n
from cleanvault.crypto import PasswordKeyring
from cleanvault.disc import DiscError, encryption, layout, register
from cleanvault.paths import DISCS_DIR
from cleanvault.ui import disc_dialog
from cleanvault.ui.disc_dialog import DiscsDialog

LABEL = "SGL-20261026-001"
PASSWORD = "Bardzo-dlugie-haslo-kopii-2026!"
DISC_PASSWORD = "Haslo-plyty-2026-x"
POLISH = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def shown(monkeypatch):
    """Komunikaty zamiast okienek: (rodzaj, treść)."""
    messages: list[tuple[str, str]] = []
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *rest, kind=kind:
                            messages.append((kind, text)))
    return messages


def _record(label: str, number: int, created: str = "2026-10-26T10:00:00Z", **extra) -> register.DiscRecord:
    return register.DiscRecord(label, number, created, "bd-r", 1, 11, **extra)


def _disc(folder: Path, label: str = LABEL, catalog: register.Register | None = None) -> Path:
    """Najprostsza płyta bez pieczęci: opis, jeden plik danych, katalog wcześniejszych płyt i spis sum."""
    root = folder / "plyta"
    (root / "data" / "Dokumenty").mkdir(parents=True)
    data = "treść umowy".encode()
    (root / "data" / "Dokumenty" / "umowa.txt").write_bytes(data)
    if catalog is not None:
        catalog.export(root / layout.CATALOG_DIR)
    layout.write_info(root, {"format": layout.FORMAT, "label": label, "created": "2026-10-26T10:00:00Z",
                             "files": 1, "bytes": len(data), "catalog": layout.CATALOG_DIR if catalog else None})
    layout.write_sums(root)
    return root


def _finish(qapp, dialog: DiscsDialog) -> None:
    assert dialog._worker is not None and dialog._worker.wait(60_000)
    for _ in range(3):  # sygnały z wątku roboczego przychodzą przez kolejkę zdarzeń
        qapp.processEvents()


def test_empty_register_says_how_discs_get_there(qapp, tmp_path):
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    assert dialog.table.topLevelItemCount() == 0
    assert "nie ma jeszcze płyt" in dialog.details.text()
    assert not dialog.location_btn.isEnabled() and dialog.due.isHidden() and dialog.progress.isHidden()
    dialog.close()


def test_list_shows_media_seal_set_and_discs_due_for_a_check(qapp, tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20240105-001", 1, "2024-01-05T09:00:00Z", mdisc=True,
                    seal={"kind": "statement", "status": "complete", "digest": "d" * 64}), [])
    reg.add(_record(LABEL, 2, set={"id": "SGL-20261026-002", "disc": 1, "discs": 2}, location="sejf"), [])
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    old, new = (dialog.table.topLevelItem(index) for index in range(2))
    assert [old.text(column) for column in range(3)] == ["SGL-20240105-001", "2024-01-05", "BD-R 25 GB M-DISC"]
    assert old.text(3).startswith("1 plik") and old.text(4) == "pełna" and old.text(5) == "—"
    assert old.text(6) == "2026-01-04" and old.font(6).bold() and not new.font(6).bold()
    assert "zestaw 1/2" in new.text(3) and new.text(4) == "—" and new.text(5) == "sejf"
    assert not dialog.due.isHidden() and "SGL-20240105-001" in dialog.due.text() and LABEL not in dialog.due.text()
    dialog.table.setCurrentItem(new)
    assert "Płyta 1 z 2 zestawu SGL-20261026-002" in dialog.details.text()
    assert dialog.location_btn.isEnabled()
    dialog.close()


def test_location_and_file_search(qapp, tmp_path, monkeypatch):
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record(LABEL, 1), [("Wideo/film.mov", 9, "f" * 64), ("Dokumenty/umowa.txt", 11, "a" * 64)],
            {"Wideo/film.mov": (1, 2)})
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    dialog.table.setCurrentItem(dialog.table.topLevelItem(0))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("  sejf u rodziców ", True))
    dialog._location()
    assert register.Register(tmp_path / "rejestr").find(LABEL).location == "sejf u rodziców"
    assert dialog.table.topLevelItem(0).text(5) == "sejf u rodziców"

    dialog.search.setText("FILM")
    assert [dialog.found.item(i).text() for i in range(dialog.found.count())] == [
        f"{LABEL}  —  Wideo/film.mov  (część 1/2)"]
    dialog.search.setText("nie-ma-takiego")
    assert dialog.found.count() == 1 and "nie ma takiego pliku" in dialog.found.item(0).text()
    dialog.search.setText("")
    assert dialog.found.isHidden()
    dialog.close()


def test_remove_from_register_asks_first(qapp, tmp_path, monkeypatch):
    """„Usuń z rejestru…” (3.1.0): domyślnie „Nie”; po „Tak” płyta znika z listy i z wyników szukania."""
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20240105-001", 1, "2024-01-05T09:00:00Z"), [("Dokumenty/umowa.txt", 11, "a" * 64)])
    reg.add(_record(LABEL, 2), [("Dokumenty/umowa.txt", 11, "a" * 64)])
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    assert not dialog.remove_btn.isEnabled() and LABEL not in dialog.due.text()
    dialog.table.setCurrentItem(dialog.table.topLevelItem(0))  # płyta po terminie sprawdzenia
    assert dialog.remove_btn.isEnabled() and not dialog.due.isHidden()
    dialog.search.setText("umowa")
    assert dialog.found.count() == 2
    questions = []

    def answer(reply):
        def ask(parent, title, text, buttons, default):
            questions.append((text, default))
            return reply
        return ask

    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.StandardButton.No))
    dialog._remove()
    assert dialog.table.topLevelItemCount() == 2
    assert "SGL-20240105-001" in questions[0][0] and questions[0][1] == QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", answer(QMessageBox.StandardButton.Yes))
    dialog._remove()
    assert [dialog.table.topLevelItem(i).text(0) for i in range(dialog.table.topLevelItemCount())] == [LABEL]
    assert dialog.due.isHidden(), "usunięta płyta nie przypomina o sprawdzeniu"
    assert [dialog.found.item(i).text() for i in range(dialog.found.count())] == [f"{LABEL}  —  Dokumenty/umowa.txt"]
    assert register.Register(tmp_path / "rejestr").find("SGL-20240105-001") is None
    dialog.close()


def test_check_reads_the_disc_and_records_the_result(qapp, tmp_path, monkeypatch, shown):
    root = _disc(tmp_path)
    reg = register.Register(tmp_path / "rejestr")
    sums = hashlib.sha256((root / layout.SUMS_NAME).read_bytes()).hexdigest()
    reg.add(_record(LABEL, 1, sums_sha256=sums), [("Dokumenty/umowa.txt", 11, "a" * 64)])
    monkeypatch.setattr(disc_dialog, "choose_disc", lambda parent, title: root)
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    dialog._check()
    assert not dialog.check_btn.isEnabled()  # jedno sprawdzenie naraz
    _finish(qapp, dialog)
    record = register.Register(tmp_path / "rejestr").find(LABEL)
    assert record.checks[-1]["ok"] is True and "jest cała" in record.checks[-1]["summary"]
    assert record.next_check == datetime.date.today() + datetime.timedelta(days=register.CHECK_INTERVAL_DAYS)
    assert shown[-1][0] == "information" and dialog.check_btn.isEnabled() and dialog.progress.isHidden()

    # zmieniony plik: zły wynik też trafia do rejestru
    (root / "data" / "Dokumenty" / "umowa.txt").write_text("podmiana", encoding="utf-8")
    dialog._check()
    _finish(qapp, dialog)
    assert register.Register(tmp_path / "rejestr").find(LABEL).checks[-1]["ok"] is False
    assert shown[-1][0] == "warning" and "zmienione" in shown[-1][1]
    dialog.close()


def test_an_unregistered_disc_is_added_from_its_own_data(qapp, tmp_path, monkeypatch, shown):
    """Najnowsza płyta po utracie komputera: jej katalog zna tylko płyty wcześniejsze."""
    earlier = register.Register(tmp_path / "stary-komputer")
    earlier.add(_record("SGL-20261020-001", 1, location="szafa"), [("Dokumenty/stary.txt", 3, "d" * 64)])
    root = _disc(tmp_path, "SGL-20261026-002", catalog=earlier)
    monkeypatch.setattr(disc_dialog, "choose_disc", lambda parent, title: root)
    answers = iter([QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes])
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(answers))
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    dialog._check()
    _finish(qapp, dialog)
    assert not dialog.register.records  # „nie” — rejestr bez zmian

    dialog._check()
    _finish(qapp, dialog)
    added = register.Register(tmp_path / "rejestr").find("SGL-20261026-002")
    assert (added.number, added.files, added.media) == (2, 1, "") and added.checks[-1]["ok"] is True
    assert dialog.register.entries("SGL-20261026-002") == [("Dokumenty/umowa.txt", len("treść umowy".encode()), "")]
    assert dialog.register.find("SGL-20261020-001").location == "szafa"  # z katalogu płyty
    assert [dialog.table.topLevelItem(i).text(0) for i in range(2)] == ["SGL-20261020-001", "SGL-20261026-002"]
    assert dialog.table.topLevelItem(1).text(2) == "—" and "jest już w rejestrze" in shown[-1][1]

    monkeypatch.setattr(disc_dialog, "choose_disc", lambda parent, title: tmp_path)  # folder bez opisu płyty
    dialog._check()
    assert dialog._worker is None or not dialog._worker.isRunning()
    assert shown[-1][0] == "warning" and layout.INFO_NAME in shown[-1][1]
    dialog.close()


def test_register_is_read_from_a_disc_and_from_an_encrypted_backup(qapp, tmp_path, monkeypatch, shown):
    old = register.Register(tmp_path / "stary-komputer")
    old.add(_record(LABEL, 1, location="sejf"), [("Dokumenty/umowa.txt", 11, "a" * 64)])
    entries = old.entries(LABEL)

    # katalog na zwykłej płycie — przez okno, bez hasła
    old.export(tmp_path / "plyta" / layout.CATALOG_DIR)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(tmp_path / "plyta"))
    dialog = DiscsDialog("", None, tmp_path / "rejestr")
    dialog._merge()
    assert shown[-1] == ("information", "Rejestr wczytany — nowych płyt: 1.")
    assert dialog.table.topLevelItemCount() == 1 and dialog.register.entries(LABEL) == entries
    dialog.close()

    # kopia szyfrowana: listy plików tylko z hasłem kopii; złe hasło nic nie dopisuje
    old.export(tmp_path / "kopia" / DISCS_DIR, PasswordKeyring(PASSWORD))
    fresh = register.Register(tmp_path / "nowy")
    answers = iter([None, "zle-haslo-kopii", PASSWORD])
    monkeypatch.setattr(disc_dialog, "ask_password", lambda *args: next(answers))
    assert disc_dialog.merge_from(None, fresh, tmp_path / "kopia") is None
    with pytest.raises(DiscError):
        disc_dialog.merge_from(None, fresh, tmp_path / "kopia")
    assert not fresh.records
    assert disc_dialog.merge_from(None, fresh, tmp_path / "kopia") == 1
    assert fresh.entries(LABEL) == entries and fresh.find(LABEL).location == "sejf"

    # płyta szyfrowana: cały katalog otwiera dopiero hasło płyty
    key = encryption.DiscEncryption(DISC_PASSWORD)
    secret = tmp_path / "plyta-szyfrowana"
    old.export(secret / layout.CATALOG_DIR, recipients=key.recipients)
    layout.write_file(secret / layout.KEY_FILE, key.key_file("2026-10-26T10:00:00Z"))
    assert not list((secret / layout.CATALOG_DIR).rglob("*.tsv")) and not list(secret.rglob("register.json"))
    third = register.Register(tmp_path / "trzeci")
    monkeypatch.setattr(disc_dialog, "ask_password", lambda *args: DISC_PASSWORD)
    assert disc_dialog.merge_from(None, third, secret) == 1
    assert third.entries(LABEL) == entries and third.find(LABEL).location == "sejf"

    with pytest.raises(DiscError):
        disc_dialog.merge_from(None, third, tmp_path / "pusto")


def test_main_window_reminds_about_discs_due_and_relays_scheduled_reminders(qapp, tmp_path, monkeypatch):
    from cleanvault.engine import OperationResult
    from cleanvault.state import StateStore
    from cleanvault.ui.main_window import MainWindow

    monkeypatch.setattr("cleanvault.state.state_file", lambda: tmp_path / "state.msgpack")
    monkeypatch.setattr("cleanvault.ui.main_window.StateStore", lambda: StateStore(tmp_path / "state.msgpack"))
    folder = tmp_path / "rejestr"
    register.Register(folder).add(_record("SGL-20240105-001", 1, "2024-01-05T09:00:00Z"), [])
    monkeypatch.setattr(register, "default_folder", lambda: folder)
    window = MainWindow()
    notes: list[str] = []
    monkeypatch.setattr(window, "_notify", lambda title, text, warning=False: notes.append(text))
    window._remind_discs()
    window._remind_discs()  # ten sam tydzień — bez drugiego powiadomienia
    assert len(notes) == 1 and "SGL-20240105-001" in notes[0]
    reminder = "Archiwum „Umowy” ma już pełną pieczęć — można je nagrać na płytę."
    window._report_result(OperationResult(ok=True, notes=[reminder], reminders=[reminder]), "Kopia zapasowa",
                          unattended=True)
    assert reminder in notes
    window.close()


def test_english_dialog_shows_no_polish_text(qapp, tmp_path):
    reg = register.Register(tmp_path / "rejestr")
    reg.add(_record("SGL-20240105-001", 1, "2024-01-05T09:00:00Z", mdisc=True,
                    seal={"kind": "statement", "status": "signed", "digest": "d" * 64},
                    set={"id": "SGL-20240105-001", "disc": 1, "discs": 2}, source={"kind": "archive", "name": "Foto"}),
            [("Foto/a.jpg", 1, "a" * 64)], {"Foto/a.jpg": (1, 2)})
    i18n.set_language("en")
    try:
        dialog = DiscsDialog("", None, tmp_path / "rejestr")
        dialog.table.setCurrentItem(dialog.table.topLevelItem(0))
        dialog.search.setText("foto")
        texts = [dialog.windowTitle(), *(dialog.table.headerItem().text(c) for c in range(len(disc_dialog.COLUMNS)))]
        texts += [dialog.table.topLevelItem(0).text(c) for c in range(len(disc_dialog.COLUMNS))]
        texts += [dialog.found.item(i).text() for i in range(dialog.found.count())]
        for widget in dialog.findChildren(QWidget):
            for attribute in ("text", "toolTip", "placeholderText"):
                getter = getattr(widget, attribute, None)
                if callable(getter):
                    try:
                        texts.append(getter())
                    except TypeError:
                        continue
        dialog.close()
    finally:
        i18n.set_language("pl")
    leftovers = [text for text in texts if isinstance(text, str) and set(text.replace(__publisher__, "")) & POLISH]
    assert not leftovers, leftovers
