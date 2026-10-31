"""Pomiar dla ``test_every_page_fits_the_smallest_window`` (tests/test_ui_smoke.py).

Szerokość tekstu zależy od czcionek, a platforma ``offscreen`` z testów mierzy je inaczej
niż Windows (strona „Ustawienia” wychodziła tam o 500 px za szeroka). Dlatego pomiar idzie
w osobnym procesie, na zwykłej platformie, z oknem niepokazywanym na ekranie
(``WA_DontShowOnScreen``) i bez ikony przy zegarze. Wypisuje JSON
``{język: {strona: o ile pikseli za szeroka}}`` — pusty, gdy wszystko się mieści.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from cleanvault import i18n, sigelith, state
from cleanvault.ui import main_window, qtlang


def measure(language: str, folder: Path, app: QApplication) -> dict[str, int]:
    qtlang.apply(language)
    i18n.set_language(language)
    store = state.StateStore(folder / f"{language}.msgpack")
    store.set_setting("language", language)
    store.set_setting("wizard_done", True)
    window = main_window.MainWindow(store)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.resize(window.minimumSize())
    window.show()
    window._set_retention(0, 7, 4, 12)  # „kalendarz”: trzy pola liczb
    too_wide = {}
    for index in range(window.stack.count()):
        window._go_to(index)
        for _ in range(10):
            app.processEvents()
        area = window.stack.widget(index)
        excess = area.widget().minimumSizeHint().width() - area.viewport().width()
        if excess > 0:
            too_wide[main_window.MainWindow.PAGES[index][1]] = excess
    window.browser.shutdown()
    window.close()
    window.deleteLater()
    app.processEvents()
    return too_wide


def main() -> int:
    sigelith.find_data_dir = lambda: None  # ten sam tekst na każdym komputerze
    main_window.Tray.available = staticmethod(lambda: False)
    app = QApplication([])
    with tempfile.TemporaryDirectory(prefix="cleanvault-widths-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        state.state_file = lambda: folder / "state.msgpack"
        results = {code: measure(code, folder, app) for code in i18n.LANGUAGES}
    print(json.dumps({code: pages for code, pages in results.items() if pages}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
