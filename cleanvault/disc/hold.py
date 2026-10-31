"""Wersja kopii wstrzymana przed zasadami przechowywania na czas nagrywania jej na płytę.

Kreator płyt czyta wersję z katalogu kopii przez całe przygotowanie zestawu; kopia
uruchomiona w tym czasie (np. z harmonogramu) usunęłaby ją według zasad przechowywania.
Blokada leży w katalogu kopii (plik programu, jak spis treści) i wygasa sama — gdyby
program padł w trakcie, wersja nie zostałaby zablokowana na zawsze.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

from ..log import get_logger
from ..paths import long_path
from . import layout

log = get_logger("disc.hold")

#: Plik programu w katalogu kopii: wersja → koniec blokady (czas uniksowy).
NAME = ".cleanvault-disc-holds.json"
#: Kreator odnawia blokadę przy każdej płycie zestawu.
SECONDS = 24 * 3600


def hold(destination: str | os.PathLike[str], version: str, seconds: float = SECONDS,
         now: float | None = None) -> None:
    """Chroni wersję przed usunięciem przez zasady przechowywania (odnowienie przedłuża blokadę)."""
    moment = time.time() if now is None else now
    holds = _read(Path(destination), moment)
    holds[version] = moment + seconds
    _write(Path(destination), holds)


def release(destination: str | os.PathLike[str], version: str) -> None:
    holds = _read(Path(destination), time.time())
    if holds.pop(version, None) is not None or not holds:
        _write(Path(destination), holds)


def held(destination: str | os.PathLike[str], now: float | None = None) -> set[str]:
    """Wersje z ważną blokadą; brak pliku albo plik uszkodzony — żadnej."""
    return set(_read(Path(destination), time.time() if now is None else now))


def _read(destination: Path, moment: float) -> dict[str, float]:
    try:
        raw = json.loads(Path(long_path(destination / NAME)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(version): float(until) for version, until in raw.items()
            if isinstance(until, (int, float)) and not isinstance(until, bool) and until > moment}


def _write(destination: Path, holds: dict[str, float]) -> None:
    path = destination / NAME
    try:
        if holds:
            layout.write_file(path, (json.dumps(holds, indent=1) + "\n").encode("utf-8"))
        else:
            with contextlib.suppress(FileNotFoundError):
                os.remove(long_path(path))
    except OSError as exc:  # katalog kopii tylko do odczytu albo odłączony — nagrywanie i tak trwa
        log.warning("Blokada wersji na czas nagrywania płyty niezapisana (%s): %s", destination, exc)
