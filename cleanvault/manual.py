"""Podręcznik Sigelith Backup na sigelith.org — adresy dla przycisków „?” w oknach programu.

Strona zadania ma stały adres (angielski, np. ``disc-register``), ten sam w każdym języku;
przycisk otwiera ją w języku programu. Treść podręcznika powstaje w ``docs/podrecznik``,
a strona sigelith.org buduje się z niej (repo beattime, ``apps/web/backup_manual``).
"""

from __future__ import annotations

from . import i18n

SITE = "https://sigelith.org"
#: prefiks języka w adresach strony tam, gdzie różni się od kodu języka programu
#: (angielski bez prefiksu, chiński uproszczony to na stronie ``zh-hans``)
_PREFIXES = {"en": "", "zh": "/zh-hans"}


def url(page: str = "", language: str | None = None) -> str:
    """Adres strony podręcznika: ``page`` — adres zadania, pusty — spis treści."""
    code = language or i18n.language()
    if code not in i18n.LANGUAGES:
        code = "en"
    prefix = _PREFIXES.get(code, f"/{code}")
    return f"{SITE}{prefix}/backup/manual/" + (f"{page}/" if page else "")
