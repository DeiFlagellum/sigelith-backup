"""Kreator nagrania płyty (cleanvault/ui/disc_burn.py).

Obraz ISO powstaje naprawdę (IMAPI2FS) i jest sprawdzany po zamontowaniu; nagrywarkę
zastępuje atrapa funkcji modułu burn — zapis na płytę nie rusza w testach nigdy.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox, QWidget
from test_disc import _backup, beattime, short_folder  # noqa: F401 — fixture

from cleanvault import __publisher__, i18n, proof
from cleanvault.crypto import OperationCancelled, PasswordKeyring
from cleanvault.disc import archive, burn, hold, image, register, reminders, verify
from cleanvault.engine import Reporter
from cleanvault.ui import disc_burn
from cleanvault.ui.disc_burn import BurnWizard, group_of

PASSWORD = "Bardzo-dlugie-haslo-kopii-2026!"
POLISH = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


@pytest.fixture()
def boxes(monkeypatch):
    """Komunikaty i pytania bez okienek: ``shown`` — (rodzaj, treść), ``answers`` — kolejne odpowiedzi."""
    state = {"shown": [], "answers": []}
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *rest, kind=kind:
                            state["shown"].append((kind, text)))

    def question(parent, title, text, *rest):
        state["shown"].append(("question", text))
        return state["answers"].pop(0)

    monkeypatch.setattr(QMessageBox, "question", question)
    return state


def _files(root: Path) -> Path:
    source = root / "Dokumenty"
    for rel, text in {"Umowy/najem.txt": "umowa najmu", "Umowy/praca.txt": "umowa o pracę",
                      "Zdjecia/plaza.txt": "zdjęcie", "notatka.txt": "notatka"}.items():
        (source / rel).parent.mkdir(parents=True, exist_ok=True)
        (source / rel).write_text(text, encoding="utf-8")
    return source


def _legacy_seal(folder: Path) -> None:
    """Pieczęć sprzed 3.0: oznakowany jest sam spis wersji (bez oświadczenia i soli liści)."""
    entries = sorted((path.relative_to(folder).as_posix(), path.stat().st_size,
                      hashlib.sha256(path.read_bytes()).hexdigest())
                     for path in folder.rglob("*") if path.is_file() and not path.name.startswith(".cleanvault"))
    index = proof.version_index(entries)
    (folder / proof.INDEX_NAME).write_bytes(index)
    seal = proof.Seal(digest=proof.digest_of(index))
    (folder / proof.SEAL_NAME).write_text(json.dumps(seal.to_dict()), encoding="utf-8")


def _wait(qapp, wizard: BurnWizard) -> None:
    assert wizard._worker is not None and wizard._worker.wait(300_000)
    for _ in range(3):  # sygnały z wątku roboczego przychodzą przez kolejkę zdarzeń
        qapp.processEvents()


def _uncheck(wizard: BurnWizard, group: str) -> None:
    for index in range(wizard.groups.count()):
        item = wizard.groups.item(index)
        if item.data(Qt.ItemDataRole.UserRole) == group:
            item.setCheckState(Qt.CheckState.Unchecked)


def test_groups_are_the_first_two_folders():
    assert group_of("Dokumenty/Umowy/2026/najem.txt") == "Dokumenty/Umowy"
    assert group_of("Dokumenty/notatka.txt") == "Dokumenty"
    assert group_of("umowa.pdf") == "umowa.pdf"


def test_burning_waits_for_consent_and_the_disc_lands_in_the_register(qapp, tmp_path, monkeypatch, boxes):
    destination = tmp_path / "kopia"
    _backup(_files(tmp_path), destination, timestamp=False)
    drive = burn.Drive("drive-1", "TSSTcorp BDDVDW SE-506BB", letters=["X:\\"], media=["BD-R"])
    blank = burn.DiscState(True, 0x12, "BD-R", "bd-r", blank=True, free_sectors=11_826_176,
                           total_sectors=11_826_176)
    burned, written, problems = tmp_path / "nagrana", [], []

    def fake_burn(drive_, iso, checked, reporter):
        assert checked.ok and checked.intact
        written.append(iso.path)
        with image.mounted(iso.path) as root:  # „płyta” = zawartość obrazu
            shutil.copytree(root, burned)

    monkeypatch.setattr(burn, "drives", lambda: [drive])
    monkeypatch.setattr(burn, "inspect", lambda drive_: blank)
    monkeypatch.setattr(burn, "preflight", lambda drive_, sectors: burn.Preflight(blank, list(problems)))
    monkeypatch.setattr(burn, "burn", fake_burn)
    monkeypatch.setattr(burn, "close_tray", lambda drive_: False)
    monkeypatch.setattr(burn, "wait_for_disc", lambda drive_, label, reporter, **kwargs: burned)
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("sejf u rodziców", True))

    reg = register.Register(tmp_path / "rejestr")
    wizard = BurnWizard(str(destination), reg, archives_root=tmp_path / "archiwa")
    _wait(qapp, wizard)  # wczytanie wersji
    assert wizard.version_radio.isChecked() and wizard.next_btn.isEnabled()
    _uncheck(wizard, "Dokumenty/Zdjecia")
    wizard._next()
    assert wizard.pages.currentIndex() == wizard.DISC and wizard.drive_radio.isChecked()
    wizard._inspect()
    assert "BD-R" in wizard.disc_state.text()
    wizard.mdisc.setChecked(True)
    wizard._next()  # plan w tle
    _wait(qapp, wizard)
    assert wizard._set.count == 1 and wizard.next_btn.isEnabled()
    wizard.work.set_path(str(tmp_path / "robocze"))
    wizard._next()  # zawartość, obraz, sprawdzenie obrazu
    _wait(qapp, wizard)
    disc = wizard._disc()
    assert disc.checked.ok and disc.iso.path.is_file() and not (tmp_path / "robocze" / disc.label).exists()
    assert not reg.records and not wizard.burn_btn.isHidden()

    problems.append("W napędzie nie ma płyty — włóż czystą płytę.")
    wizard._burn()  # przeszkoda: bez pytania i bez zapisu
    assert not written and not any(kind == "question" for kind, _text in boxes["shown"])
    problems.clear()
    boxes["answers"].append(NO)
    wizard._burn()  # pytanie padło, odpowiedź „nie” — płyta nietknięta
    assert not written and not boxes["answers"] and not reg.records
    boxes["answers"].append(YES)
    wizard._burn()
    assert not wizard.close_btn.isEnabled() and not wizard.progress.cancel.isEnabled()  # zapisu nie przerwiemy
    _wait(qapp, wizard)  # nagrywanie
    assert written == [disc.iso.path]
    assert any("Wsuń ją z powrotem" in text for kind, text in boxes["shown"] if kind == "information")
    _wait(qapp, wizard)  # czekanie na płytę i jej sprawdzenie

    record = register.Register(tmp_path / "rejestr").find(disc.label)
    assert (record.media, record.mdisc, record.image_sha256, record.location) == (
        "bd-r", True, disc.iso.sha256, "sejf u rodziców")
    assert record.checks[-1]["ok"] is True and record.sums_sha256 == disc.staged.sums_sha256
    assert {key for key, _size, _sha in reg.entries(disc.label)} == {
        "Dokumenty/Umowy/najem.txt", "Dokumenty/Umowy/praca.txt", "Dokumenty/notatka.txt"}
    assert not disc.iso.path.exists()  # obraz znika po sprawdzeniu płyty (bez „zachowaj obrazy”)
    assert wizard.close_btn.isEnabled() and wizard.next_disc_btn.isHidden()
    wizard.close()


def test_iso_only_encrypted_disc_with_its_card(qapp, tmp_path, monkeypatch, boxes):
    destination = tmp_path / "kopia"
    version = _backup(_files(tmp_path), destination, timestamp=False)
    monkeypatch.setattr(burn, "drives", lambda: [])
    card = tmp_path / "karta.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(card), "PDF (*.pdf)"))
    reg = register.Register(tmp_path / "rejestr")
    wizard = BurnWizard(str(destination), reg, archives_root=tmp_path / "archiwa")
    _wait(qapp, wizard)
    wizard._next()
    assert wizard.iso_radio.isChecked() and not wizard.drive_radio.isEnabled()
    wizard.media_combo.setCurrentIndex(wizard.media_combo.findData("dvd-r"))
    wizard.encrypt.setChecked(True)
    wizard.use_own.setChecked(True)
    wizard.own_password.set_password("krotkie")
    wizard._next()  # za słabe hasło własne — zostajemy
    assert wizard.pages.currentIndex() == wizard.DISC and boxes["shown"][-1][0] == "warning"
    wizard.use_generated.setChecked(True)
    password = wizard.generated.text()
    wizard._next()
    _wait(qapp, wizard)
    wizard.work.set_path(str(tmp_path / "obrazy"))
    wizard._next()
    _wait(qapp, wizard)
    disc = wizard._disc()
    record = reg.find(disc.label)
    assert record is not None and record.media == "dvd-r" and record.image_sha256 == disc.iso.sha256
    assert disc.iso.path.is_file() and not wizard.print_btn.isHidden()  # obraz to wynik pracy — zostaje
    assert hold.held(destination) == {version}  # do zamknięcia kreatora zasady przechowywania jej nie ruszą

    boxes["answers"] += [NO, YES]
    wizard._save_card()  # ostrzeżenie: plik z hasłem — „nie”
    assert not card.exists() and not disc.card
    wizard._save_card()
    assert card.read_bytes().startswith(b"%PDF") and disc.card
    with image.mounted(disc.iso.path) as root:  # treść płyty otwiera tylko hasło płyty
        check = verify.verify_disc(root, Reporter(), sums_sha256=record.sums_sha256, password=password)
        assert check.ok and check.encrypted and check.seal is None
    wizard.reject()  # zamknięcie kreatora (okno w teście nie jest pokazane, więc close() nic by nie zrobiło)
    assert disc.iso.path.is_file() and hold.held(destination) == set()


def test_a_version_waiting_for_its_seal_can_ask_for_a_reminder(qapp, tmp_path, beattime, monkeypatch,  # noqa: F811
                                                               boxes):
    monkeypatch.setattr(register, "default_folder", lambda: tmp_path / "dane-programu")
    destination = tmp_path / "kopia"
    version = _backup(_files(tmp_path), destination)  # ze znacznikiem: pieczęć świeża, niepełna
    wizard = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    _wait(qapp, wizard)
    assert not wizard.remind_btn.isHidden()
    wizard._remind()
    assert reminders.pending(destination) == [version] and wizard.remind_btn.isHidden()
    wizard.close()
    again = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    _wait(qapp, again)
    assert again.remind_btn.isHidden()  # o tę wersję już poproszono
    again.close()


def test_an_encrypted_backup_needs_its_password_before_the_disc(qapp, tmp_path, monkeypatch, boxes):
    destination = tmp_path / "kopia"
    _backup(_files(tmp_path), destination, keyring=PasswordKeyring(PASSWORD), timestamp=False)
    monkeypatch.setattr(burn, "drives", lambda: [])
    wizard = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    _wait(qapp, wizard)
    assert not wizard.password.isHidden()
    wizard._next()  # bez hasła
    assert wizard.pages.currentIndex() == wizard.SOURCE and boxes["shown"][-1][0] == "warning"
    wizard.password.set_password("zle-haslo-kopii")
    wizard._next()
    _wait(qapp, wizard)
    assert wizard.pages.currentIndex() == wizard.SOURCE and boxes["shown"][-1][0] == "warning"
    wizard.password.set_password(PASSWORD)
    wizard._next()
    _wait(qapp, wizard)
    assert wizard.pages.currentIndex() == wizard.DISC and wizard._keyring is not None
    assert all(item.size is not None for item in wizard._source.files)
    wizard.close()


def test_closing_while_the_source_loads_does_not_freeze_the_window(qapp, tmp_path, monkeypatch, boxes):
    # „Przerwij” i „Zamknij” w trakcie wczytywania dużej wersji: okno czekało na koniec wczytywania
    # i Windows pokazywał „nie odpowiada” (instalacja próbna 3.1.0)
    destination = tmp_path / "kopia"
    _backup(_files(tmp_path), destination, timestamp=False)
    started = threading.Event()

    def endless(root, version, *, cancel, **_rest):  # bez „cancel” kreator nie przerwie wczytywania
        started.set()
        while not cancel():
            time.sleep(0.01)
        raise OperationCancelled("przerwane")

    monkeypatch.setattr(disc_burn.export, "plan_version", endless)
    wizard = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    assert started.wait(10)
    begin = time.monotonic()
    wizard.reject()
    assert time.monotonic() - begin < 5
    assert not any(worker.isRunning() for worker in wizard._workers)


def test_a_part_of_a_version_sealed_before_3_0_says_the_whole_list_goes_on_the_disc(qapp, tmp_path, monkeypatch,
                                                                                    boxes):
    # pieczęć sprzed 3.0 sprawdza tylko pełny spis — przy części wersji trafia on na płytę z nazwami
    # wszystkich plików; „ok. dwie płyty” czytane było jako liczba płyt (instalacja próbna 3.1.0)
    destination = tmp_path / "kopia"
    version = _backup(_files(tmp_path), destination, timestamp=False)
    _legacy_seal(destination / version)
    monkeypatch.setattr(burn, "drives", lambda: [])
    wizard = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    _wait(qapp, wizard)
    assert wizard._source.seal.kind == "index"
    _uncheck(wizard, "Dokumenty/Zdjecia")
    wizard._next()
    wizard._next()
    _wait(qapp, wizard)
    assert wizard.pages.currentIndex() == wizard.PLAN
    assert not wizard.index_hint.isHidden() and "(4)" in wizard.index_hint._plain_text
    assert wizard.space_text.text().startswith("Potrzebne miejsce w tym folderze: ok.")
    wizard._mark_groups(Qt.CheckState.Checked)
    wizard._plan()
    _wait(qapp, wizard)
    assert wizard.index_hint.isHidden()  # cała wersja: spis i tak jest jej częścią
    wizard.reject()


def test_one_folder_of_many_without_unticking_each(qapp, tmp_path, monkeypatch, boxes):
    # wersja dużej kopii ma setki podfolderów na liście — znalezione przy instalacji próbnej 3.1.0
    destination = tmp_path / "kopia"
    _backup(_files(tmp_path), destination, timestamp=False)
    monkeypatch.setattr(burn, "drives", lambda: [])
    wizard = BurnWizard(str(destination), register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "a")
    _wait(qapp, wizard)
    assert wizard.groups.count() == 3 and wizard.next_btn.isEnabled()
    wizard.uncheck_all_btn.click()
    assert not wizard._chosen_groups() and not wizard.next_btn.isEnabled()
    for index in range(wizard.groups.count()):
        item = wizard.groups.item(index)
        if item.data(Qt.ItemDataRole.UserRole) == "Dokumenty/Umowy":
            item.setCheckState(Qt.CheckState.Checked)
    assert wizard._chosen_groups() == {"Dokumenty/Umowy"} and wizard.next_btn.isEnabled()
    wizard.check_all_btn.click()
    assert len(wizard._chosen_groups()) == 3 and wizard.next_btn.isEnabled()
    wizard.close()


def test_a_new_archive_from_the_wizard_and_its_reminder(qapp, tmp_path, beattime, monkeypatch, boxes):  # noqa: F811
    folder = _files(tmp_path)

    class Chosen:
        def __init__(self, parent):
            pass

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selection(self):
            return [str(folder)], "Dokumenty 2026"

    monkeypatch.setattr(disc_burn, "NewArchiveDialog", Chosen)
    wizard = BurnWizard("", register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "archiwa")
    assert wizard.archive_radio.isChecked() and not wizard.version_radio.isEnabled()
    assert not wizard.next_btn.isEnabled()
    wizard._new_archive()
    _wait(qapp, wizard)  # tworzenie archiwum
    _wait(qapp, wizard)  # archiwum jako źródło
    assert wizard.archive_combo.count() == 1 and wizard._source.from_archive and wizard.next_btn.isEnabled()
    assert not wizard.remind_btn.isHidden()  # pieczęć świeża, jeszcze niepełna
    wizard._remind()
    assert archive.load_all(tmp_path / "archiwa")[0].remind and wizard.remind_btn.isHidden()
    wizard.close()


def test_english_wizard_shows_no_polish_text(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(burn, "drives", lambda: [])
    i18n.set_language("en")
    try:
        wizard = BurnWizard("", register.Register(tmp_path / "rejestr"), archives_root=tmp_path / "archiwa")
        wizard._go(wizard.DISC)
        wizard.encrypt.setChecked(True)
        texts = [wizard.windowTitle()]
        for widget in wizard.findChildren(QWidget):
            for attribute in ("text", "toolTip", "placeholderText", "suffix"):
                getter = getattr(widget, attribute, None)
                if callable(getter):
                    try:
                        texts.append(getter())
                    except TypeError:
                        continue
        texts += [wizard.media_combo.itemText(i) for i in range(wizard.media_combo.count())]
        wizard.close()
    finally:
        i18n.set_language("pl")
    leftovers = [text for text in texts if isinstance(text, str) and set(text.replace(__publisher__, "")) & POLISH]
    assert not leftovers, leftovers
