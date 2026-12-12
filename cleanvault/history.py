"""Historia zmian lustra: poprzednie postacie plików i opis tego, co zmienił każdy przebieg.

Układ „lustro z historią zmian” trzyma w katalogu kopii aktualne lustro źródeł. Zanim przebieg
nadpisze zmieniony plik albo usunie plik skasowany w źródle, przenosi jego dotychczasową postać
tutaj. To zmiana nazwy na tym samym woluminie, bez kopiowania danych::

    <katalog kopii>/Sigelith History/
        2026-12-11_@612/                       przebieg, który zmienił pliki
            <etykieta źródła>/sciezka/plik     postać pliku sprzed tego przebiegu
            <etykieta źródła>.changes.jsonl    co przebieg zmienił w tym źródle

Opis zmian to jawny plik tekstowy, wyłącznie dopisywany, po jednym rekordzie JSON w wierszu:

``replaced``
    plik zmieniony; rekord podaje ścieżkę poprzedniej postaci (``stored``), jej rozmiar,
    czas modyfikacji i SHA-256 (pusty, gdy postać nie zgadzała się ze spisem treści);
``removed``
    plik skasowany w źródle; pola jak wyżej;
``added``
    plik, którego przed przebiegiem w kopii nie było;
``root``
    całe źródło trafiło do kopii pierwszy raz (zamiast rekordu ``added`` dla każdego pliku);
``end``
    przebieg doszedł do końca, także przerwany przez użytkownika. Opis bez tego rekordu na
    końcu urwała awaria: odczyt uzupełnia go wtedy przeglądem folderu.

Stan kopii sprzed przebiegu X składa się tak: plik ma postać z najstarszego folderu od X wzwyż,
który go wymienia; plik dodany w X albo później wtedy nie istniał; reszta leży w lustrze.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from . import beat, chunks
from .log import get_logger
from .paths import HISTORY_DIR, MANIFEST_NAME, long_path
from .snapshot import ManifestEntry

log = get_logger("history")

CHANGES_SUFFIX = ".changes.jsonl"
#: Znak, że źródło jest w trakcie pierwszego kopiowania: jego pliki nie dostają rekordów
#: ``added`` (byłyby ich miliony), bo całe źródło opisuje jeden rekord ``root``.
FILLING_SUFFIX = ".filling"

#: Plik w folderze historii, który jest pełnym obrazem dnia (dawną wersją z datą), a nie
#: zmianami jednego przebiegu. Nazwa zaczyna się jak spis treści, więc przeglądanie
#: i przywracanie bez spisu pomijają go tak samo.
SNAPSHOT_MARK = MANIFEST_NAME + ".snapshot"

REPLACED = "replaced"
REMOVED = "removed"
ADDED = "added"
ROOT = "root"
END = "end"

#: Folder historii nosi znacznik przebiegu; folder wersji z datą przeniesiony tu przy zmianie
#: układu zachowuje swoją nazwę. Jedno i drugie zaczyna się datą.
_FOLDER = re.compile(r"^\d{4}-\d{2}-\d{2}_")
_SAME_BEAT = re.compile(r"^\d{4}-\d{2}-\d{2}_@\d{3}_(\d+)$")


def base(destination: str | os.PathLike[str]) -> Path:
    return Path(destination) / HISTORY_DIR


def folder_time(name: str) -> float:
    return beat.unix_from_stamp(name) or 0.0


def folders(destination: str | os.PathLike[str]) -> list[str]:
    """Foldery historii od najstarszego."""
    try:
        with os.scandir(long_path(base(destination))) as entries:
            names = [e.name for e in entries if _FOLDER.match(e.name) and e.is_dir(follow_symlinks=False)]
    except OSError:
        return []
    return sorted(names, key=_order)


def _order(name: str) -> tuple[float, int, str]:
    """Kolejność przebiegów: chwila ze znacznika, potem numer dopisany w tym samym beacie."""
    match = _SAME_BEAT.match(name)
    return folder_time(name), int(match.group(1)) if match else 1, name


def new_folder(destination: str | os.PathLike[str], now: float | None = None) -> str:
    """Nazwa folderu historii dla nowego przebiegu. Sam folder powstaje przy pierwszej zmianie."""
    stamp = beat.stamp(now)
    unique, counter = stamp, 1
    while Path(long_path(base(destination) / unique)).exists():
        counter += 1
        unique = f"{stamp}_{counter}"
    return unique


def todays_folder(destination: str | os.PathLike[str], now: float | None = None) -> str:
    """Najnowszy folder historii z dzisiejszą datą (UTC, jak w znaczniku) albo pusty napis.

    Tryb „na bieżąco” robi wiele małych przebiegów dziennie. Dogrywają do jednego folderu,
    więc z całego dnia zostaje stan pliku sprzed pierwszej zmiany, a nie każda pośrednia postać.
    Pełny obraz dnia (dawna wersja z datą) nie jest folderem zmian i nigdy nie jest wybierany.
    """
    day = beat.stamp(now).partition("_")[0] + "_"
    todays = [
        name for name in folders(destination) if name.startswith(day) and not is_snapshot(destination, name)
    ]
    return todays[-1] if todays else ""


def is_snapshot(destination: str | os.PathLike[str], folder: str) -> bool:
    """Czy folder historii to pełny obraz dnia, a nie zmiany jednego przebiegu.

    Pełnym obrazem jest folder wersji z datą przeniesiony tu przy zmianie układu: zawiera
    wszystkie pliki tamtej wersji i nie ma opisu zmian.
    """
    return Path(long_path(base(destination) / folder / SNAPSHOT_MARK)).exists()


def mark_snapshot(folder: str | os.PathLike[str]) -> None:
    """Oznacza folder wersji z datą jako pełny obraz dnia, zanim trafi do historii."""
    Path(long_path(Path(folder) / SNAPSHOT_MARK)).write_bytes(b"")


def changes_path(destination: str | os.PathLike[str], folder: str, label: str) -> Path:
    return base(destination) / folder / (label + CHANGES_SUFFIX)


def _filling_path(destination: str | os.PathLike[str], label: str) -> Path:
    return base(destination) / (label + FILLING_SUFFIX)


def read_changes(destination: str | os.PathLike[str], folder: str, label: str) -> tuple[list[dict], bool]:
    """Rekordy opisu zmian w kolejności zapisu i to, czy opis jest domknięty rekordem ``end``."""
    try:
        raw = Path(long_path(changes_path(destination, folder, label))).read_bytes()
    except OSError:
        return [], False
    records: list[dict] = []
    complete = False
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            complete = False  # wiersz urwany przez awarię
            continue
        if not isinstance(record, dict):
            continue
        complete = record.get("op") == END
        if not complete:
            records.append(record)
    return records, complete


def has_history(destination: str | os.PathLike[str], label: str) -> bool:
    """Czy którykolwiek folder historii dotyczy tego źródła."""
    root = base(destination)
    for name in folders(destination):
        if Path(long_path(root / name / label)).exists() or Path(long_path(root / name / (label + CHANGES_SUFFIX))).exists():
            return True
    return False


class Recorder:
    """Historia jednego przebiegu: przenosi poprzednie postacie plików i dopisuje opis zmian.

    Wywoływany z wielu wątków naraz. Rekordy czekają w pamięci do punktu kontrolnego
    (:meth:`flush`), tak jak wpisy spisu treści. Awaria może więc zgubić rekordy z ostatnich
    sekund, ale nie pliki: postać przeniesioną bez rekordu odnajduje przegląd folderu.
    """

    def __init__(self, destination: Path, folder: str, tolerance: float = 2.0) -> None:
        self.destination = Path(destination)
        self.folder = folder
        #: ścieżka folderu przebiegu względem katalogu kopii, z „/”
        self.rel = f"{HISTORY_DIR}/{folder}"
        self.path = base(destination) / folder
        self.tolerance = tolerance
        #: ile poprzednich postaci plików ten przebieg odłożył do historii
        self.kept = 0
        self._lock = threading.Lock()
        self._pending: dict[str, list[dict]] = {}
        self._touched: set[str] = set()
        #: pliki, których postać sprzed pierwszej zmiany ten folder już trzyma
        self._held: dict[str, set[str]] = {}
        self._dirs: set[str] = set()
        self._filling: set[str] = set()
        self._recipe_list_dropped = False

    # ------------------------------------------------------------ pierwsze kopiowanie źródła

    def begin(self, labels: Iterable[str], known: Iterable[str]) -> None:
        """Rozpoznaje źródła, które trafiają do kopii pierwszy raz albo wciąż się w niej zapełniają.

        ``known`` to źródła, o których spis treści wiedział przed tym przebiegiem.
        """
        known = set(known)
        for label in labels:
            marker = _filling_path(self.destination, label)
            if label in known:
                if Path(long_path(marker)).exists():
                    self._filling.add(label)
                continue
            self._filling.add(label)
            fresh = not has_history(self.destination, label)
            try:
                Path(long_path(marker.parent)).mkdir(parents=True, exist_ok=True)
                Path(long_path(marker)).write_bytes(b"")
            except OSError as exc:
                log.warning("Nie udało się oznaczyć pierwszego kopiowania źródła %s: %s", label, exc)
            if fresh:
                self._record(label, {"op": ROOT, "key": label})
        self.flush()

    def filled(self, labels: Iterable[str]) -> None:
        """Przebieg przeszedł przez całe źródło: od teraz nowe pliki dostają rekordy ``added``."""
        for label in labels:
            if label in self._filling:
                self._filling.discard(label)
                with contextlib.suppress(OSError):
                    os.unlink(long_path(_filling_path(self.destination, label)))

    # ------------------------------------------------------------------------- zmiany plików

    def added(self, key: str) -> None:
        label = key.partition("/")[0]
        if label not in self._filling:
            self._record(label, {"op": ADDED, "key": key})

    def displace(self, key: str, previous: ManifestEntry, op: str = REPLACED) -> bool:
        """Przenosi dotychczasową postać pliku z lustra do folderu tego przebiegu.

        ``True``: plik jest w historii, a jego miejsce w lustrze jest wolne. ``False``: nie było
        czego przenieść (brak pliku w lustrze) albo folder trzyma już starszą postać tego pliku
        i bieżącą wolno nadpisać. Błąd przeniesienia wychodzi jako ``OSError``: bez miejsca
        w historii poprzedniej postaci nie wolno zniszczyć.
        """
        source = self.destination / previous.stored
        try:
            st = os.stat(long_path(source))
        except OSError:
            return False
        label = key.partition("/")[0]
        with self._lock:
            held = self._held_for(label)
            if key in held:
                return False
            held.add(key)
        # Postać niezgodna ze spisem treści (np. plik urwany przez awarię) też idzie do historii,
        # tylko bez sumy kontrolnej: nie wiemy, co to jest, więc nie nam to niszczyć.
        size_ok = not previous.stored_size or st.st_size == previous.stored_size
        known = size_ok and abs(st.st_mtime - previous.mtime) <= self.tolerance
        target = self.path / previous.stored
        record = {
            "op": op,
            "key": key,
            "stored": previous.stored,
            "size": previous.size if known else st.st_size,
            "mtime": previous.mtime if known else st.st_mtime,
            "sha256": previous.sha256 if known else "",
        }
        if previous.chunked:
            record["chunked"] = True
            self._drop_recipe_list()
        if not known:
            log.warning("Plik %s w lustrze nie zgadza się ze spisem treści. Trafia do historii bez sumy.", key)
        try:
            self._ensure(target.parent)
            if os.name != "nt" and os.path.lexists(long_path(target)):  # poza Windows rename nadpisuje
                raise FileExistsError(str(target))
            os.rename(long_path(source), long_path(target))
        except FileExistsError:
            # Postać przeniesiona przed awarią, której rekord przepadł: zostaje ta starsza.
            with contextlib.suppress(OSError):
                older = os.stat(long_path(target))
                record.update(size=older.st_size, mtime=older.st_mtime, sha256="")
            self._record(label, record)
            return False
        except OSError:
            # Nic nie przeniesiono: ponowna próba w tym samym przebiegu ma znów chronić ten plik.
            with self._lock:
                held.discard(key)
            raise
        self._record(label, record)
        with self._lock:
            self.kept += 1
        return True

    # --------------------------------------------------------------------------------- zapis

    def flush(self, end: bool = False) -> None:
        """Dopisuje czekające rekordy do opisów zmian i utrwala je na nośniku.

        ``end`` domyka opisy źródeł, których ten przebieg dotknął.
        """
        with self._lock:
            pending, self._pending = self._pending, {}
            labels = set(pending) | (self._touched if end else set())
        for label in sorted(labels):
            records = list(pending.get(label, []))
            if end:
                records.append({"op": END, "time": time.time()})
            if not records:
                continue
            payload = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records).encode("utf-8")
            path = changes_path(self.destination, self.folder, label)
            try:
                self._ensure(path.parent)
                with open(long_path(path), "ab+") as handle:
                    # Wiersz urwany przez awarię nie może skleić się z pierwszym nowym rekordem.
                    if handle.tell() > 0:
                        handle.seek(-1, os.SEEK_END)
                        if handle.read(1) != b"\n":
                            payload = b"\n" + payload
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                log.warning("Nie udało się zapisać opisu zmian %s: %s", path, exc)

    # ------------------------------------------------------------------------------ wnętrze

    def _record(self, label: str, record: dict) -> None:
        with self._lock:
            self._pending.setdefault(label, []).append(record)
            self._touched.add(label)

    def _held_for(self, label: str) -> set[str]:
        """Pliki źródła, które ten folder już trzyma. Wołane pod blokadą."""
        held = self._held.get(label)
        if held is None:
            records, _complete = read_changes(self.destination, self.folder, label)
            held = self._held[label] = {
                str(record.get("key")) for record in records if record.get("op") in (REPLACED, REMOVED)
            }
        return held

    def _ensure(self, folder: Path) -> None:
        key = str(folder)
        if key in self._dirs:
            return
        Path(long_path(folder)).mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._dirs.add(key)

    def _drop_recipe_list(self) -> None:
        """Lista przepisów tego folderu w magazynie fragmentów przestaje być aktualna.

        Sprzątanie magazynu ufa listom. Lista bez przeniesionego właśnie przepisu pozwoliłaby
        usunąć fragmenty, z których składa się poprzednia postać dużego pliku. Bez listy
        sprzątanie przegląda folder, więc usuwamy ją, zanim przepis zmieni miejsce.
        """
        with self._lock:
            if self._recipe_list_dropped:
                return
            self._recipe_list_dropped = True
        with contextlib.suppress(OSError):
            os.unlink(long_path(chunks.list_file(self.destination, self.rel)))


# ------------------------------------------------------------------------------- sprzątanie


def prune(
    destination: str | os.PathLike[str],
    labels: Iterable[str],
    days: int,
    remove_tree: Callable[[Path], None],
    keep: Iterable[str] = (),
    now: float | None = None,
) -> list[str]:
    """Usuwa historię wskazanych źródeł starszą niż ``days`` dni. Zwraca foldery usunięte w całości.

    Folder przebiegu X trzyma postacie plików sprzed X, potrzebne tylko do cofnięcia kopii
    przed X. Po ``days`` dniach nikt nie cofnie jej tak daleko. Do jednego katalogu kopii
    piszą czasem różne zadania, każde z własnym okresem, dlatego znika tylko historia
    własnych źródeł, a folder dopiero wtedy, gdy nic w nim nie zostało.
    """
    if days <= 0:
        return []
    cutoff = (time.time() if now is None else now) - days * 86400.0
    root = base(destination)
    labels = sorted(set(labels))
    keep = set(keep)
    gone: list[str] = []
    for name in folders(destination):
        moment = folder_time(name)
        if name in keep or not moment or moment >= cutoff:
            continue
        for label in labels:
            tree = root / name / label
            try:
                if Path(long_path(tree)).is_dir():
                    remove_tree(tree)
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(long_path(root / name / (label + CHANGES_SUFFIX)))
            except OSError as exc:
                log.warning("Nie udało się usunąć historii %s z %s: %s", label, name, exc)
        try:
            with os.scandir(long_path(root / name)) as entries:
                left = list(entries)
            if any(entry.is_dir(follow_symlinks=False) or entry.name.endswith(CHANGES_SUFFIX) for entry in left):
                continue  # zostały w nim źródła innych zadań
            # same pliki programu (np. pieczęć dawnej wersji z datą): bez danych nic nie znaczą
            remove_tree(root / name)
        except OSError as exc:
            log.warning("Nie udało się usunąć folderu historii %s: %s", name, exc)
            continue
        gone.append(name)
        log.info("Usunięto folder historii starszy niż %d dni: %s", days, name)
    return gone


# ----------------------------------------------------------------------------------- odczyt


@dataclass
class Form:
    """Poprzednia postać pliku leżąca w historii."""

    key: str
    folder: str
    #: ścieżka względem katalogu kopii, z „/”
    stored: str
    size: int
    mtime: float
    sha256: str = ""
    chunked: bool = False
    op: str = REPLACED


def _form(folder: str, record: dict) -> Form | None:
    key, stored = record.get("key"), record.get("stored")
    if not isinstance(key, str) or not isinstance(stored, str) or not key or not stored:
        return None
    return Form(
        key=key,
        folder=folder,
        stored=f"{HISTORY_DIR}/{folder}/{stored}",
        size=int(record.get("size") or 0),
        mtime=float(record.get("mtime") or 0.0),
        sha256=str(record.get("sha256") or ""),
        chunked=bool(record.get("chunked", False)),
        op=str(record.get("op")),
    )


def _unrecorded(destination: str | os.PathLike[str], folder: str, label: str, recorded: set[str]) -> list[Form]:
    """Postacie plików leżące w folderze bez rekordu: zostały po przebiegu urwanym awarią."""
    from .crypto import ENCRYPTED_SUFFIX  # tylko tu: przyrostki zapisu

    root = base(destination) / folder
    found: list[Form] = []
    for current, _dirs, names in os.walk(long_path(root / label)):
        for name in names:
            full = Path(current) / name
            stored = os.path.relpath(str(full), long_path(root)).replace(os.sep, "/")
            if stored in recorded:
                continue
            key = stored
            if key.endswith(ENCRYPTED_SUFFIX):
                key = key[: -len(ENCRYPTED_SUFFIX)]
            chunked = key.endswith(chunks.RECIPE_SUFFIX)
            if chunked:
                key = key[: -len(chunks.RECIPE_SUFFIX)]
            try:
                st = os.stat(str(full))
            except OSError:
                continue
            found.append(Form(key, folder, f"{HISTORY_DIR}/{folder}/{stored}", st.st_size, st.st_mtime,
                              chunked=chunked))
    return found


def changes(destination: str | os.PathLike[str], folder: str, label: str) -> list[dict | Form]:
    """Zmiany przebiegu w kolejności zapisu: :class:`Form` dla pliku z postacią w historii,
    rekord (słownik) dla ``added`` i ``root``."""
    records, complete = read_changes(destination, folder, label)
    result: list[dict | Form] = []
    recorded: set[str] = set()
    for record in records:
        if record.get("op") in (REPLACED, REMOVED):
            form = _form(folder, record)
            if form is not None:
                recorded.add(str(record["stored"]))
                result.append(form)
        elif record.get("op") in (ADDED, ROOT):
            result.append(record)
    if not complete:
        result.extend(_unrecorded(destination, folder, label, recorded))
    return result


def counts(destination: str | os.PathLike[str], folder: str, labels: Iterable[str]) -> dict[str, int]:
    """Ile plików przebieg zmienił, usunął i dodał. Do opisu folderu na liście."""
    total = {REPLACED: 0, REMOVED: 0, ADDED: 0}
    for label in labels:
        for change in changes(destination, folder, label):
            op = change.op if isinstance(change, Form) else str(change.get("op"))
            if op in total:
                total[op] += 1
    return total


def labels_in(destination: str | os.PathLike[str], folder: str) -> list[str]:
    """Źródła, których dotyczy folder historii."""
    found: set[str] = set()
    try:
        with os.scandir(long_path(base(destination) / folder)) as entries:
            for entry in entries:
                if entry.name.endswith(CHANGES_SUFFIX):
                    found.add(entry.name[: -len(CHANGES_SUFFIX)])
                elif entry.is_dir(follow_symlinks=False):
                    found.add(entry.name)
    except OSError:
        return []
    return sorted(found)


def started_in(destination: str | os.PathLike[str], folder: str) -> set[str]:
    """Źródła, które weszły do kopii w tym przebiegu: ich opis zmian zaczyna rekord ``root``.

    Czyta pierwszy wiersz każdego opisu, więc nadaje się do listy w oknie (bez wczytywania
    tysięcy rekordów). Sprzed takiego przebiegu źródła w kopii nie było wcale.
    """
    began: set[str] = set()
    for label in labels_in(destination, folder):
        try:
            with open(long_path(changes_path(destination, folder, label)), "rb") as handle:
                record = json.loads(handle.readline())
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and record.get("op") == ROOT:
            began.add(label)
    return began


def state_before(
    destination: str | os.PathLike[str], folder: str, labels: Iterable[str]
) -> tuple[dict[str, Form | None], set[str]]:
    """Czym stan kopii sprzed przebiegu ``folder`` różnił się od dzisiejszego lustra.

    Zwraca ``(pliki, źródła)``: dla pliku jego postać z historii albo ``None``, gdy wtedy nie
    istniał; oraz źródła, których wtedy w kopii nie było wcale. Każdy inny plik miał postać,
    która leży dziś w lustrze.
    """
    labels = sorted(set(labels))
    decided: dict[str, Form | None] = {}
    absent: set[str] = set()
    names = folders(destination)
    if folder not in names:
        return decided, absent
    for name in names[names.index(folder):]:
        if is_snapshot(destination, name):
            continue  # pełny obraz dnia to nie są zmiany przebiegu
        for label in labels:
            if label in absent:
                continue
            for change in changes(destination, name, label):
                if isinstance(change, Form):
                    decided.setdefault(change.key, change)
                elif change.get("op") == ROOT:
                    absent.add(label)
                    break
                else:
                    decided.setdefault(str(change.get("key")), None)
    return decided, absent
