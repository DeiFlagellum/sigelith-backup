"""Tłumaczenie tekstów samego Qt — przycisków okien standardowych („Tak”, „Nie”, „Anuluj”).

Bez tego polski interfejs pokazywał w oknach pytań angielskie „Yes” i „No”, bo te
napisy dostarcza Qt, a nie nasz katalog tłumaczeń. Pliki ``qtbase_<język>.qm``
przychodzą z PySide6 (do paczki trafiają tylko te dla języków programu — patrz
``cleanvault.spec``). Pojedyncze napisy Qt, które brzmią inaczej niż w Windows i w naszym
katalogu, zastępuje osobny tłumacz (``QT_OVERRIDES``). Tu też ustawiamy kierunek okien:
po arabsku układ idzie od prawej do lewej.
"""

from __future__ import annotations

from pathlib import Path

import PySide6
from PySide6.QtCore import QCoreApplication, Qt, QTranslator
from PySide6.QtGui import QGuiApplication

from cleanvault import i18n

#: nazwa pliku Qt różni się od naszego kodu tylko dla chińskiego (uproszczony = zh_CN)
QT_NAMES = {"zh": "zh_CN"}

#: napisy Qt zastępowane własnymi, (kontekst, tekst) → napis: po arabsku Qt podpisuje
#: przycisk OK „حسنًا”, a Windows i nasze komunikaty („…وانقر «موافق»”) — „موافق”;
#: Anuluj Qt to „ألغِ”, a nasze własne przyciski i katalog — „إلغاء”
QT_OVERRIDES: dict[str, dict[tuple[str, str], str]] = {
    "ar": {("QPlatformTheme", "OK"): "موافق", ("QPlatformTheme", "Cancel"): "إلغاء"},
}

_installed: list[QTranslator] = []


class _Overrides(QTranslator):
    """Tłumacz instalowany po pliku Qt, więc pytany przed nim; zna tylko zastąpione napisy."""

    def __init__(self, texts: dict[tuple[str, str], str], parent: QCoreApplication) -> None:
        super().__init__(parent)
        self._texts = texts

    def translate(self, context: str, source_text: str, disambiguation: str | None = None,
                  n: int = -1) -> str | None:
        # None znaczy „nie znam” — Qt pyta wtedy następnego tłumacza, czyli plik qtbase
        return self._texts.get((context, source_text))

    def isEmpty(self) -> bool:
        return False


def apply(language: str) -> bool:
    """Ustawia tłumaczenie Qt i kierunek okien dla języka; ``True``, gdy teksty Qt są w tym języku."""
    app = QCoreApplication.instance()
    if app is None:
        return False
    if isinstance(app, QGuiApplication):
        app.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if i18n.is_rtl(language) else Qt.LayoutDirection.LeftToRight
        )
    for installed in _installed:
        app.removeTranslator(installed)
    _installed.clear()
    if language == "en":
        return True  # Qt mówi po angielsku bez tłumaczenia
    translator = QTranslator(app)
    name = f"qtbase_{QT_NAMES.get(language, language)}"
    if not translator.load(name, str(Path(PySide6.__file__).parent / "translations")):
        return False
    app.installTranslator(translator)
    _installed.append(translator)
    if language in QT_OVERRIDES:
        overrides = _Overrides(QT_OVERRIDES[language], app)
        app.installTranslator(overrides)  # zainstalowany później = pytany wcześniej
        _installed.append(overrides)
    return True
