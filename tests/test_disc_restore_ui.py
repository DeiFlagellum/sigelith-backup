"""Okno przywracania z płyty (cleanvault/ui/disc_restore.py).

Płyty powstają naprawdę (export.stage) w folderach — okno czyta je jak płytę w napędzie.
Wybór płyty, hasło i komunikaty są podmienione, przywracanie biegnie w wątku roboczym.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget
from test_disc import _backup, _complete, beattime, short_folder  # noqa: F401 — fixture
from test_disc_restore import DISC_PASSWORD, _disc
from test_disc_sets import FILM, _capacity, _files, _stage_set, _write, few_tools  # noqa: F401 — fixture

from cleanvault import __publisher__, fileproof, i18n
from cleanvault.disc import export, register, sets
from cleanvault.ui import disc_restore
from cleanvault.ui.disc_restore import DiscRestoreDialog

POLISH = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
YES = QMessageBox.StandardButton.Yes


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


@pytest.fixture()
def shown(monkeypatch):
    messages: list[tuple[str, str]] = []
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *rest, kind=kind:
                            messages.append((kind, text)))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: YES)
    return messages


def _wait(qapp, dialog: DiscRestoreDialog) -> None:
    assert dialog._worker is not None and dialog._worker.wait(300_000)
    for _ in range(3):  # sygnały z wątku roboczego przychodzą przez kolejkę zdarzeń
        qapp.processEvents()


def _uncheck(dialog: DiscRestoreDialog, name: str) -> None:
    items = dialog.tree.findItems(name, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive, 0)
    assert items, name
    items[0].setCheckState(0, Qt.CheckState.Unchecked)


def _restored(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_chosen_files_come_back_and_a_file_proof_is_saved(qapp, tmp_path, beattime, monkeypatch, shown):  # noqa: F811
    files = {"Umowy/umowa.txt": b"umowa najmu", "Umowy/aneks.txt": b"aneks", "Zdjecia/plaza.jpg": b"zdjecie"}
    staged, _key = _disc(tmp_path, beattime, files)
    dialog = DiscRestoreDialog(register.Register(tmp_path / "rejestr"), staged.root)
    _wait(qapp, dialog)
    assert dialog._reader is not None and "SGL-20261027-001" in dialog.info.text()
    assert sorted(dialog.checked_keys()) == sorted(f"Dokumenty/{rel}" for rel in files)
    _uncheck(dialog, "Zdjecia")
    dialog.destination.set_path(str(tmp_path / "odzysk"))
    dialog._restore()
    _wait(qapp, dialog)
    assert _restored(tmp_path / "odzysk") == {f"Dokumenty/{rel}": data for rel, data in files.items()
                                              if not rel.startswith("Zdjecia")}
    assert shown[-1][0] == "information" and str(tmp_path / "odzysk") in shown[-1][1]

    item = dialog.tree.findItems("umowa.txt", Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive, 0)[0]
    dialog.tree.setCurrentItem(item)
    assert dialog.proof_btn.isEnabled()
    target = tmp_path / "umowa.txt.sigelith-proof"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
    dialog._save_proof()
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["file"]["path"] == "Dokumenty/Umowy/umowa.txt" and not fileproof.problems(document)
    dialog.close()


def test_a_split_file_is_joined_disc_by_disc_and_the_set_checks(qapp, tmp_path, beattime, few_tools,  # noqa: F811
                                                                monkeypatch, shown):
    files = _files()
    destination = tmp_path / "kopia"
    version = _backup(_write(tmp_path / "Dokumenty", files), destination)
    _complete(beattime, destination / version)
    plan = export.plan_version(destination, version)
    reg = register.Register(tmp_path / "rejestr")
    staged = _stage_set(tmp_path, sets.plan_discs(plan, _capacity(plan, 3_000_000)), reg)
    labels = {disc.info["set"]["disc"]: disc.info["label"] for disc in staged}
    for number, label in labels.items():
        reg.set_location(label, f"szuflada {number}")
    roots = {disc.info["set"]["disc"]: disc.root for disc in staged}
    holders = sorted(disc.info["set"]["disc"] for disc in staged if FILM in disc.parts)
    last = holders[-1]

    dialog = DiscRestoreDialog(reg, roots[last])  # zaczynamy od płyty z ostatnią częścią filmu
    _wait(qapp, dialog)
    dialog.destination.set_path(str(tmp_path / "odzysk"))
    dialog._restore()
    _wait(qapp, dialog)
    needed = dialog._job.needed_discs()
    assert needed == holders[:-1] and not dialog.next_btn.isHidden()
    assert labels[needed[0]] in dialog.hint.text() and f"szuflada {needed[0]}" in dialog.hint.text()
    assert not dialog.restore_btn.isEnabled() and not dialog.destination.isEnabled()
    while dialog._job.needed_discs():
        disc = dialog._job.needed_discs()[0]
        monkeypatch.setattr(disc_restore, "choose_disc", lambda parent, title, disc=disc: roots[disc])
        dialog._open_next()
        _wait(qapp, dialog)  # płyta wczytana
        _wait(qapp, dialog)  # części z tej płyty
    assert (tmp_path / "odzysk" / FILM).read_bytes() == files["Wideo/film.bin"]
    assert dialog.next_btn.isHidden() and dialog.restore_btn.isEnabled()

    order = iter(sorted(roots))
    monkeypatch.setattr(disc_restore, "choose_disc", lambda parent, title: roots[next(order)])
    dialog._check_set()
    while dialog._running:
        _wait(qapp, dialog)
    assert shown[-1][0] == "information" and "1" in shown[-1][1]
    dialog.close()


def test_an_encrypted_disc_opens_only_with_its_password(qapp, tmp_path, beattime, monkeypatch, shown):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, {"a.txt": b"tajne"}, encrypted=True)
    answers = iter(["zle-haslo-plyty", None])
    monkeypatch.setattr(disc_restore, "ask_password", lambda *args: next(answers))
    dialog = DiscRestoreDialog(register.Register(tmp_path / "rejestr"), staged.root)
    _wait(qapp, dialog)
    assert dialog._reader is None and shown[-1][0] == "warning" and dialog._password is None
    dialog._open(staged.root, dialog._show_reader)  # rezygnacja z hasła — nic się nie dzieje
    assert dialog._reader is None
    monkeypatch.setattr(disc_restore, "ask_password", lambda *args: DISC_PASSWORD)
    dialog._open(staged.root, dialog._show_reader)
    _wait(qapp, dialog)
    assert dialog.checked_keys() == ["Dokumenty/a.txt"] and dialog._password == DISC_PASSWORD
    dialog.destination.set_path(str(tmp_path / "odzysk"))
    dialog._restore()
    _wait(qapp, dialog)
    assert _restored(tmp_path / "odzysk") == {"Dokumenty/a.txt": b"tajne"}
    dialog.close()


def test_english_restore_dialog_shows_no_polish_text(qapp, tmp_path, beattime):  # noqa: F811
    staged, _key = _disc(tmp_path, beattime, {"a.txt": b"a"})
    i18n.set_language("en")
    try:
        dialog = DiscRestoreDialog(register.Register(tmp_path / "rejestr"), staged.root)
        assert dialog._worker.wait(300_000)
        QApplication.processEvents()
        texts = [dialog.windowTitle(), *(dialog.tree.headerItem().text(c) for c in range(3))]
        for widget in dialog.findChildren(QWidget):
            for attribute in ("text", "toolTip", "placeholderText"):
                getter = getattr(widget, attribute, None)
                if callable(getter):
                    try:
                        texts.append(getter())
                    except TypeError:
                        continue
        texts += [dialog.layout_combo.itemText(i) for i in range(dialog.layout_combo.count())]
        texts += [dialog.collision_combo.itemText(i) for i in range(dialog.collision_combo.count())]
        dialog.close()
    finally:
        i18n.set_language("pl")
    leftovers = [text for text in texts if isinstance(text, str) and set(text.replace(__publisher__, "")) & POLISH]
    assert not leftovers, leftovers
