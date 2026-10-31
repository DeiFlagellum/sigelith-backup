"""Archiwum ad hoc: dowolne pliki i foldery z pieczęcią Sigelith — na płytę od razu albo później.

Program liczy spis i oświadczenie pieczęci w tym samym formacie co wersja kopii
(``TVB-INDEX 1``, ``SIGELITH-BACKUP-SEAL 1`` — proof.py, fileproof.py), stempluje skrót
oświadczenia (do Sigelith idzie tylko suma kontrolna) i trzyma spis, ziarno soli i pieczęć
w danych programu: ``Sigelith Discs/archives/<id>/``. Pieczęć uzupełnia się w tle jak
pieczęci wersji — po każdej kopii ze znacznikiem czasu (engine.py) i przy otwarciu okna płyt.
Płytę nagrywa się od razu albo, na życzenie, gdy pieczęć będzie pełna (podpis tygodnia
i kotwica w Bitcoinie) — program raz o tym przypomni.

Przy nagraniu archiwum musi być tym, co oznakowano: brakujący plik albo inny rozmiar
zatrzymują płytę od razu (:class:`ArchiveChanged`), a zmienioną treść wykrywa suma SHA-256
liczona przy zapisie na płytę — pliki czytane są raz. Program proponuje wtedy nowe archiwum.
Nowe pliki w wybranych folderach tylko wymienia: nie należą do archiwum.

Klucz pliku w spisie to ``<etykieta>/<ścieżka>`` jak w kopii: etykieta folderu to jego
nazwa, etykieta pojedynczego pliku — nazwa pliku (powtórzone nazwy dostają ``_2``, ``_3``…).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import secrets
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .. import fileproof, locks, proof
from ..crypto import OperationCancelled
from ..engine import COPY_CHUNK, Reporter
from ..i18n import tr
from ..log import get_logger
from ..paths import long_path
from ..snapshot import ScanCancelled, SourceRoot, printable_name, scan_sources
from ..state import DEFAULT_EXCLUDES
from . import DiscError, layout, register
from .export import COMPLETE, DiscPlan, SourceFile, seal_info

log = get_logger("disc.archive")

ARCHIVES_DIR = "archives"
FORMAT = "sigelith-archive-v1"
INFO_NAME = "archive.json"
#: Najdłuższa nazwa archiwum — trafia do README, opisu płyty i na kartę płyty.
MAX_NAME = 100


class ArchiveChanged(DiscError):
    """Pliki archiwum zmieniły się od oznakowania — płyta z tego archiwum nie powstanie."""

    def __init__(self, message: str, missing: list[str], changed: list[str]) -> None:
        super().__init__(message)
        self.missing = missing
        self.changed = changed


@dataclass
class ArchiveSource:
    label: str   # pierwszy człon kluczy w spisie
    path: str    # pełna ścieżka na dysku przy tworzeniu
    folder: bool


@dataclass
class Archive:
    id: str
    name: str
    created: str
    sources: list[ArchiveSource]
    files: int
    bytes: int
    excludes: list[str] = field(default_factory=list)
    #: przypomnieć, gdy pieczęć będzie pełna; ``notified`` — przypomnienie już padło
    remind: bool = False
    notified: bool = False
    folder: Path = field(default=Path(), compare=False)
    #: uwagi przy tworzeniu (np. pliki pominięte przez uszkodzone nazwy) — nie zapisywane
    notes: list[str] = field(default_factory=list, compare=False)

    @property
    def seal(self):
        return seal_info(self.folder)

    def to_dict(self) -> dict:
        return {
            "format": FORMAT, "id": self.id, "name": self.name, "created": self.created,
            "sources": [vars(source) for source in self.sources], "files": self.files, "bytes": self.bytes,
            "excludes": self.excludes, "remind": self.remind, "notified": self.notified,
        }

    def save(self) -> None:
        layout.write_file(self.folder / INFO_NAME,
                          (json.dumps(self.to_dict(), indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def default_root() -> Path:
    return register.default_folder() / ARCHIVES_DIR


# ------------------------------------------------------------------ tworzenie


def create(
    paths: Iterable[str | os.PathLike[str]],
    name: str,
    client: proof.BeatTimeClient,
    reporter: Reporter,
    root: Path | None = None,
    excludes: list[str] | None = None,
    now: float | None = None,
) -> Archive:
    """Spis, oświadczenie i stempel dla wybranych plików i folderów.

    Brak sieci nie jest błędem: pieczęć czeka na połączenie i uzupełni się w tle.
    """
    sources = _sources([Path(p) for p in paths])
    patterns = list(DEFAULT_EXCLUDES if excludes is None else excludes)
    reporter.stage(tr("Archiwum: wyszukiwanie plików…"))
    files, rejected = _scan(sources, patterns, reporter)
    if not files:
        raise DiscError(tr("W wybranych miejscach nie ma żadnych plików."))
    reporter.stage(tr("Archiwum: liczenie sum kontrolnych…"))
    entries = _hash_all(files, reporter)
    moment = datetime.datetime.fromtimestamp(now if now is not None else datetime.datetime.now().timestamp(),
                                             datetime.UTC)
    archive_id = f"{moment:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    folder = (root or default_root()) / archive_id
    archive = Archive(
        archive_id, _name(name, sources, moment), moment.strftime("%Y-%m-%dT%H:%M:%SZ"), sources, len(entries),
        sum(size for _key, size, _sha in entries), patterns, folder=folder,
    )
    if rejected:
        archive.notes.append(tr("Tych plików nie ma w archiwum, bo ich nazwy zawierają uszkodzony znak: {files}. "
                                "Zmień ich nazwy i utwórz archiwum ponownie.").format(
            files=_names([printable_name(key) for key in rejected])))
    Path(long_path(folder)).mkdir(parents=True, exist_ok=True)
    try:
        archive.save()
        reporter.stage(tr("Archiwum: znakowanie czasem Sigelith (wysyłana jest tylko suma kontrolna)…"))
        proof.seal_version(folder, entries, client)
    except BaseException:
        shutil.rmtree(long_path(folder), ignore_errors=True)
        raise
    return archive


def _sources(paths: list[Path]) -> list[ArchiveSource]:
    if not paths:
        raise DiscError(tr("Nie wskazano plików ani folderów do archiwum."))
    resolved: list[Path] = []
    for path in paths:
        full = Path(os.path.abspath(path))
        if not Path(long_path(full)).exists():
            raise DiscError(tr("Nie ma takiego pliku ani folderu: {path}").format(path=full))
        resolved.append(full)
    for i, a in enumerate(resolved):
        for j, b in enumerate(resolved):
            if i != j and (a == b or a in b.parents):  # ten sam plik dwa razy w spisie
                raise DiscError(tr("Wybrane miejsca zachodzą na siebie: {paths}").format(paths=f"{a}, {b}"))
    sources: list[ArchiveSource] = []
    labels: set[str] = set()
    for path in resolved:
        base = SourceRoot.make(path).label
        label, suffix = base, 2
        while label.lower() in labels:  # Windows nie odróżnia wielkości liter
            label = f"{base}_{suffix}"
            suffix += 1
        labels.add(label.lower())
        sources.append(ArchiveSource(label, str(path), Path(long_path(path)).is_dir()))
    return sources


def _scan(sources: list[ArchiveSource], patterns: list[str],
          reporter: Reporter) -> tuple[dict[str, Path], list[str]]:
    """Klucz w spisie → plik na dysku; drugie — klucze pominięte przez uszkodzone nazwy."""
    files: dict[str, Path] = {}
    rejected: list[str] = []
    for source in sources:
        if not source.folder:
            files[source.label] = Path(source.path)
            continue
        try:
            found = scan_sources([SourceRoot(Path(source.path), source.label)], patterns,
                                 cancel=lambda: reporter.cancelled, rejected=rejected)
        except ScanCancelled as exc:
            raise OperationCancelled(tr("Operacja przerwana przez użytkownika.")) from exc
        for key in found:
            files[key] = Path(source.path) / key.partition("/")[2]
    return dict(sorted(files.items())), rejected


def _hash_all(files: dict[str, Path], reporter: Reporter) -> list[tuple[str, int, str]]:
    entries: list[tuple[str, int, str]] = []
    locked: dict[str, list[str]] = {}
    unreadable: list[str] = []
    total = len(files)
    for number, (key, path) in enumerate(files.items(), 1):
        reporter.check_cancel()
        reporter.file(key, number, total)
        digest = hashlib.sha256()
        size = 0
        try:
            with open(long_path(path), "rb") as handle:
                while chunk := handle.read(COPY_CHUNK):
                    reporter.check_cancel()
                    digest.update(chunk)
                    size += len(chunk)
                    reporter.advance(len(chunk))
        except OSError as exc:
            if locks.is_lock_error(exc, path):
                locked[key] = locks.who_locks(path)
            else:
                log.warning("Archiwum: %s nieczytelny: %s", path, exc)
                unreadable.append(key)
            continue
        entries.append((key, size, digest.hexdigest()))
    if locked:
        raise DiscError(tr("Tych plików nie da się teraz odczytać, bo są otwarte w innym programie: {files}. "
                           "Zamknij ten program i spróbuj ponownie.").format(files=locks.describe(locked)))
    if unreadable:
        raise DiscError(tr("Tych plików nie da się odczytać: {files}").format(files=_names(unreadable)))
    return entries


def _name(name: str, sources: list[ArchiveSource], moment: datetime.datetime) -> str:
    text = " ".join("".join(c if c.isprintable() else " " for c in name).split())
    if len(text) > MAX_NAME:
        raise DiscError(tr("Nazwa archiwum jest za długa (najwyżej {count} znaków).").format(count=MAX_NAME))
    return text or f"{sources[0].label} {moment:%Y-%m-%d}"


def _names(items: list[str], limit: int = 5) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" (+{len(items) - limit})" if len(items) > limit else "")


# ------------------------------------------------------------------ odczyt


def load(folder: Path) -> Archive:
    try:
        raw = json.loads(Path(long_path(folder / INFO_NAME)).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("format") != FORMAT:
            raise ValueError(f"not a {FORMAT} archive")
        sources = [ArchiveSource(str(s["label"]), str(s["path"]), bool(s["folder"])) for s in raw["sources"]]
        return Archive(
            str(raw["id"]), str(raw["name"]), str(raw["created"]), sources, int(raw["files"]), int(raw["bytes"]),
            [str(p) for p in raw.get("excludes") or []], bool(raw.get("remind")), bool(raw.get("notified")),
            folder=folder,
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DiscError(tr("Opis archiwum jest nieczytelny: {error}").format(error=exc)) from exc


def load_all(root: Path | None = None) -> list[Archive]:
    """Archiwa w danych programu, od najnowszego; uszkodzone pomijane (wpis w dzienniku)."""
    base = root or default_root()
    archives: list[Archive] = []
    try:
        folders = [entry.path for entry in os.scandir(long_path(base)) if entry.is_dir()]
    except OSError:
        return []
    for folder in folders:
        try:
            archives.append(load(Path(folder)))
        except DiscError as exc:
            log.warning("Archiwum %s pominięte: %s", folder, exc)
    return sorted(archives, key=lambda a: a.created, reverse=True)


def set_remind(archive: Archive, remind: bool) -> None:
    archive.remind = remind
    archive.notified = False
    archive.save()


def delete(archive: Archive) -> None:
    shutil.rmtree(long_path(archive.folder))


def refresh_all(client: proof.BeatTimeClient, root: Path | None = None) -> list[Archive]:
    """Uzupełnia pieczęcie archiwów; zwraca archiwa do przypomnienia — pełna pieczęć, a o nagranie
    proszono i jeszcze nie przypomniano (po zwróceniu oznaczone jako przypomniane)."""
    due: list[Archive] = []
    for archive in load_all(root):
        if not _same_service(archive, client):  # pieczęć z innej usługi (np. serwer testowy) — nie ruszamy
            continue
        if archive.seal.status != COMPLETE:
            try:
                proof.refresh(archive.folder, client)
            except (OSError, proof.ProofError) as exc:
                log.info("Pieczęć archiwum %s czeka: %s", archive.id, exc)
                continue
        if archive.remind and not archive.notified and archive.seal.status == COMPLETE:
            archive.notified = True
            archive.save()
            due.append(archive)
    return due


def _same_service(archive: Archive, client: proof.BeatTimeClient) -> bool:
    try:
        raw = json.loads(Path(long_path(archive.folder / proof.SEAL_NAME)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(raw, dict) and str(raw.get("service") or "").rstrip("/") == client.base_url.rstrip("/")


def reminder(archive: Archive) -> str:
    return tr("Archiwum „{name}” ma już pełną pieczęć — można je nagrać na płytę.").format(name=archive.name)


# ------------------------------------------------------------------ płyta


def plan_archive(archive: Archive, select: Callable[[str], bool] | None = None,
                 cancel: Callable[[], bool] | None = None) -> tuple[DiscPlan, list[str]]:
    """Plan płyty z archiwum (dla :func:`export.stage`) i uwagi (nowe pliki w folderach).

    Brakujący plik albo inny rozmiar niż przy oznakowaniu → :class:`ArchiveChanged`.
    Zmianę samej treści wykrywa suma liczona przy zapisie na płytę (export.py).
    ``cancel`` przerywa (:class:`OperationCancelled`), jak w ``export.plan_version``.
    """
    stop = cancel or (lambda: False)
    folder = archive.folder
    check = proof.check(folder)
    if not check.index_matches:
        raise DiscError(tr("Spis archiwum nie zgadza się z jego pieczęcią — z tego archiwum nie da się "
                           "przygotować płyty."))
    if check.inclusion_ok is False or check.signature_ok is False:
        raise DiscError(tr("Pieczęć archiwum się nie potwierdza: {problems}").format(problems="; ".join(check.problems)))
    by_label = {source.label: source for source in archive.sources}
    files: list[SourceFile] = []
    missing: list[str] = []
    changed: list[str] = []
    indexed: set[str] = set()
    for key, size, sha in fileproof.read_index(folder):
        if stop():
            raise OperationCancelled(tr("Operacja przerwana przez użytkownika."))
        indexed.add(key)
        if select is not None and not select(key):
            continue
        path = _path(by_label, key)
        try:
            stat = os.stat(long_path(path)) if path is not None else None
        except OSError:
            stat = None
        if stat is None:
            missing.append(key)
        elif stat.st_size != size:
            changed.append(key)
        else:
            files.append(SourceFile(key, path, "plain", size, sha, stat.st_mtime))  # type: ignore[arg-type]
    if missing or changed:
        parts = []
        if missing:
            parts.append(tr("Tych plików nie ma już tam, gdzie były przy tworzeniu archiwum: {files}.").format(
                files=_names(missing)))
        if changed:
            parts.append(tr("Te pliki zmieniły się od utworzenia archiwum: {files}.").format(files=_names(changed)))
        parts.append(tr("Utwórz nowe archiwum z obecnych plików."))
        raise ArchiveChanged(" ".join(parts), missing, changed)
    notes = []
    current, _rejected = _scan([s for s in archive.sources if s.folder], archive.excludes, Reporter(is_cancelled=stop))
    new = sorted(key for key in current if key not in indexed)
    if new:
        notes.append(tr("W wybranych folderach są nowe pliki, których to archiwum nie obejmuje: {files}").format(
            files=_names(new)))
    keys = [f.key for f in files]
    plan = DiscPlan(folder, "", seal_info(folder, check), files, [], layout.too_long_names(keys),
                    sorted(set(layout.unsafe_keys(keys))),
                    source={"kind": "archive", "id": archive.id, "name": archive.name})
    return plan, notes


def _path(by_label: dict[str, ArchiveSource], key: str) -> Path | None:
    label, _slash, rel = key.partition("/")
    source = by_label.get(label)
    if source is None:
        return None
    if not source.folder:
        return Path(source.path) if not rel else None
    return Path(source.path) / rel if rel else None
