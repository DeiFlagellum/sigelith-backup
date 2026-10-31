"""Przypomnienie „nagraj, gdy pieczęć będzie pełna” dla wersji kopii.

Archiwum pamięta prośbę o przypomnienie samo (archive.set_remind). Wersja należy do
katalogu kopii, a ten bywa tylko do odczytu albo odłączony — prośby leżą więc w danych
programu, obok rejestru płyt. Pieczęcie wersji uzupełnia przebieg kopii; zaraz po nim
sprawdzamy prośby dla tego katalogu kopii (engine._refresh_archives) i każdą spełnioną
zgłaszamy raz. Działający program sprawdza prośby też sam, co kilka godzin (:func:`check_all`):
inaczej przypomnienie nie przyszłoby, gdy żadna kopia nie ma znaczników czasu.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .. import proof
from ..audit import version_folder
from ..i18n import tr
from ..log import get_logger
from ..paths import long_path
from . import layout, register
from .export import seal_info

log = get_logger("disc.reminders")

NAME = "reminders.json"


def _path() -> Path:
    return register.default_folder() / NAME


def _same_backup(path: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.abspath(path))


def _load() -> list[dict]:
    try:
        raw = json.loads(Path(long_path(_path())).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [item for item in raw if isinstance(item, dict) and isinstance(item.get("version"), str)
            and isinstance(item.get("backup"), str)] if isinstance(raw, list) else []


def _save(items: list[dict]) -> None:
    layout.write_file(_path(), (json.dumps(items, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def remind_version(destination: str | os.PathLike[str], version: str, label: str = "") -> None:
    """Prośba o przypomnienie, gdy pieczęć wersji ``version`` katalogu kopii ``destination`` będzie pełna."""
    backup = _same_backup(destination)
    items = [item for item in _load() if not (item["backup"] == backup and item["version"] == version)]
    items.append({"backup": backup, "version": version, "label": label or version})
    _save(items)


def pending(destination: str | os.PathLike[str]) -> list[str]:
    """Wersje tego katalogu kopii, o których przypomnienie poproszono."""
    backup = _same_backup(destination)
    return [item["version"] for item in _load() if item["backup"] == backup]


def versions_due(destination: str | os.PathLike[str]) -> list[str]:
    """Wersje z prośbą o przypomnienie, których pieczęć jest już pełna — zwraca ich opisy, a prośby
    spełnione (i dotyczące wersji, których już nie ma) znikają."""
    backup = _same_backup(destination)
    items = _load()
    due: list[str] = []
    left: list[dict] = []
    for item in items:
        if item["backup"] != backup:
            left.append(item)
            continue
        folder = version_folder(Path(destination), item["version"])
        if not Path(long_path(folder)).is_dir():
            continue  # wersję usunęły zasady przechowywania albo użytkownik
        if seal_info(folder).complete:
            due.append(str(item.get("label") or item["version"]))
        else:
            left.append(item)
    if len(left) != len(items):
        _save(left)
    return due


def version_reminder(label: str) -> str:
    return tr("Wersja kopii {version} ma już pełną pieczęć — można ją nagrać na płytę.").format(version=label)


def anything_waiting(root: Path | None = None) -> bool:
    """Czy czeka jakaś prośba o przypomnienie — bez niej sprawdzanie w tle nie łączy się z siecią."""
    from . import archive  # import tutaj: archiwum potrzebne tylko, gdy ktoś je tworzy

    return bool(_load()) or any(item.remind and not item.notified for item in archive.load_all(root))


def check_all(client: proof.BeatTimeClient | None = None, root: Path | None = None) -> list[str]:
    """Przypomnienia, których pieczęć jest już pełna — bez czekania na kopię ze znakowaniem czasem.

    Pieczęć archiwum leży w danych programu; pieczęć wersji w katalogu kopii, więc uzupełniamy ją
    tylko przy podłączonym dysku — inaczej spróbujemy przy następnym sprawdzeniu. Do Sigelith idzie
    sam skrót pieczęci, jak przy kopii.
    """
    from . import archive  # import tutaj: archiwum potrzebne tylko, gdy ktoś je tworzy

    client = client or proof.BeatTimeClient()
    texts = [archive.reminder(ready) for ready in archive.refresh_all(client, root)]
    for backup in sorted({item["backup"] for item in _load()}):
        base = Path(backup)
        if not Path(long_path(base)).is_dir():
            continue
        for version in pending(base):
            folder = version_folder(base, version)
            try:
                if Path(long_path(folder)).is_dir() and not seal_info(folder).complete:
                    proof.refresh(folder, client)
            except (OSError, proof.ProofError) as exc:
                log.info("Pieczęć wersji %s czeka: %s", version, exc)
        texts += [version_reminder(label) for label in versions_due(base)]
    return texts
