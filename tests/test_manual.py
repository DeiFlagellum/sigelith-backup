"""Przyciski „?” — adresy podręcznika na sigelith.org (cleanvault/manual.py).

Strona sigelith.org/backup/manual/ powstaje z ``docs/podrecznik``; tu pilnujemy, żeby każdy „?”
w programie prowadził do strony, która w podręczniku jest, i żeby adres miał właściwy język.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from cleanvault import i18n, manual

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "docs" / "podrecznik" / "pl"


def _pages() -> set[str]:
    """Adresy stron z polskiego podręcznika: wiersz ```adres``` pod tytułem ``## N. …``."""
    found = set()
    for path in MANUAL.glob("*.md"):
        lines = path.read_text(encoding="utf-8").splitlines()
        for index, line in enumerate(lines):
            if re.match(r"^## \d+\. ", line):
                slug = next(text for text in lines[index + 1:] if text.strip())
                found.add(slug.strip("`"))
    return found


def _used() -> dict[str, str]:
    """Adres strony → plik, w którym jest „?” (``manual="…"`` albo stała ``MANUAL_PAGE``)."""
    used = {}
    for path in (ROOT / "cleanvault" / "ui").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for slug in re.findall(r'manual="([a-z0-9-]*)"', text) + re.findall(r'^MANUAL_PAGE = "([a-z0-9-]+)"', text,
                                                                            re.MULTILINE):
            used[slug] = path.name
    return used


def test_every_help_button_leads_to_a_page_of_the_manual():
    pages = _pages()
    assert len(pages) == 50
    used = _used()
    assert len(used) >= 15, used  # strony okna i okna dialogowe
    missing = {slug: name for slug, name in used.items() if slug and slug not in pages}
    assert not missing, missing


@pytest.mark.parametrize(("language", "address"), [
    ("pl", "https://sigelith.org/pl/backup/manual/disc-register/"),
    ("en", "https://sigelith.org/backup/manual/disc-register/"),
    ("zh", "https://sigelith.org/zh-hans/backup/manual/disc-register/"),
    ("ar", "https://sigelith.org/ar/backup/manual/disc-register/"),
])
def test_address_follows_the_language_of_the_program(language, address):
    assert manual.url("disc-register", language) == address


def test_contents_page_and_the_current_language():
    assert manual.url("", "de") == "https://sigelith.org/de/backup/manual/"
    assert manual.url("glossary", "xx") == "https://sigelith.org/backup/manual/glossary/"
    i18n.set_language("ja")
    try:
        assert manual.url("first-backup") == "https://sigelith.org/ja/backup/manual/first-backup/"
    finally:
        i18n.set_language("pl")


def test_main_window_pages_open_their_manual_pages(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QPushButton

    from cleanvault.state import StateStore
    from cleanvault.ui import widgets
    from cleanvault.ui.main_window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setattr("cleanvault.state.state_file", lambda: tmp_path / "state.msgpack")
    opened = []
    monkeypatch.setattr(widgets.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    i18n.set_language("en")
    try:
        window = MainWindow(StateStore(tmp_path / "state.msgpack"))
        buttons = [b for b in window.findChildren(QPushButton) if b.objectName() == "HelpButton"]
        assert sorted(b.property("manual") for b in buttons) == sorted(
            ["manual-backup", "restore-all", "browse-versions", "templates", "language-theme", "app-log", ""])
        assert all(b.toolTip() and b.accessibleName() == "Help" for b in buttons)
        next(b for b in buttons if b.property("manual") == "restore-all").click()
        next(b for b in buttons if b.property("manual") == "").click()
        window.browser.shutdown()
        window.close()
    finally:
        i18n.set_language("pl")
    assert opened == ["https://sigelith.org/backup/manual/restore-all/", "https://sigelith.org/backup/manual/"]
