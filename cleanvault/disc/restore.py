"""Przywracanie z płyty archiwalnej: zawartość płyty, przywracanie plików, dowód pliku.

Płytę czytamy tak, jak ją opisuje ``sigelith-disc.json`` — w napędzie, z zamontowanego obrazu albo
z kopii płyty w folderze. Wzorcem treści jest pieczęć: dowody plików z płyty (``seal/file-proofs.jsonl``)
albo spis wersji. Przywrócony plik powstaje pod właściwą nazwą dopiero wtedy, gdy jego suma zgadza
się z oznakowaną — wcześniej leży jako plik roboczy ``….sigelith-part``.

* Pliki luzem — kopiowane albo odszyfrowywane w locie (age) do pliku roboczego.
* Pliki w archiwach tar — jedno przejście przez archiwum na wszystkie wybrane pliki z niego. Nazwa
  w archiwum nigdy nie wyznacza ścieżki zapisu: porównujemy ją tylko z wybranymi kluczami, a ścieżkę
  składamy z klucza (zapora przed wyjściem poza folder docelowy, jak przy przywracaniu kopii).
* Plik większy niż płyta (zestaw płyt, sets.py) — części z kolejnych płyt trafiają na swoje miejsce
  w pliku roboczym, w dowolnej kolejności płyt; po ostatniej części suma całości decyduje, czy plik
  powstaje. :class:`DiscRestore` pamięta, których płyt zestawu jeszcze brakuje.

:class:`SetCheck` sprawdza pliki podzielone całego zestawu bez zapisu: części czytane po kolei płyt,
suma całości porównana z pieczęcią. Dowód pliku (:meth:`DiscReader.file_proof`) to
``sigelith-file-proof-v1`` — ten sam, który wystawia kopia i sprawdzają Sigelith Desktop oraz /proof/.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tarfile
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from .. import age, fileproof, proof
from ..crypto import OperationCancelled
from ..engine import COPY_CHUNK, OperationResult, Reporter, _apply_collision_policy, _contained
from ..i18n import tr
from ..log import get_logger
from ..paths import long_path
from . import DiscError, layout
from .encryption import AgeFile, open_key
from .export import file_proof_document, pack_folder
from .verify import _inside

log = get_logger("disc.restore")

#: Gdzie leży plik na płycie.
FILE = "file"
TAR = "tar"
PARTS = "parts"
#: Plik roboczy przy przywracaniu — znika po sprawdzeniu sumy (albo przy przerwaniu).
WORK_SUFFIX = ".sigelith-part"


@dataclass
class DiscItem:
    """Plik z płyty, tak jak wygląda w kopii."""

    key: str
    size: int | None          # rozmiar treści; None — nieznany (płyta bez pieczęci, plik zaszyfrowany)
    sha256: str = ""          # suma treści z pieczęci (albo z opisu płyty przy pliku podzielonym)
    where: str = FILE         # FILE — luzem, TAR — w archiwum, PARTS — części na płytach zestawu
    path: str = ""            # plik albo archiwum na płycie (``data/…``, z ``.age`` na płycie szyfrowanej)
    #: PARTS: wszystkie części po kolei — plik na płycie, numer płyty zestawu, przesunięcie, rozmiar
    parts: list[dict] = field(default_factory=list)

    @property
    def discs(self) -> list[int]:
        """Płyty zestawu z częściami tego pliku."""
        return sorted({int(part["disc"]) for part in self.parts})


class DiscReader:
    """Płyta otwarta do odczytu: napęd, zamontowany obraz albo folder z kopią płyty.

    Płyta szyfrowana wymaga hasła płyty (``password``) — złe hasło to :class:`DiscError` od razu.
    """

    def __init__(self, root: str | os.PathLike[str], password: str | None = None) -> None:
        self.root = Path(root)
        try:
            self.info = layout.read_info(self.root)
        except (OSError, ValueError) as exc:
            raise DiscError(tr("To nie jest płyta archiwalna Sigelith Backup (brak opisu {name}).").format(
                name=layout.INFO_NAME)) from exc
        self.encrypted = isinstance(self.info.get("encryption"), dict)
        self.identity = open_key(self.root, password) if self.encrypted and password else None
        self.label = str(self.info.get("label") or "")
        position = self.info.get("set")
        self.set: dict | None = position if isinstance(position, dict) and position.get("discs") else None
        #: uwagi z czytania płyty (np. wiersz dowodu, który nie prowadzi do pieczęci)
        self.notes: list[str] = []
        self._known: dict[str, tuple[int, str]] | None = None
        #: dowody plików kompletne i zgodne z pieczęcią — wymieniają dokładnie pliki tej płyty
        self._proofs_whole = False
        self._items: list[DiscItem] | None = None
        self._members: dict[str, dict[str, tuple[int, float]]] = {}

    @property
    def disc(self) -> int:
        """Numer płyty w zestawie (płyta pojedyncza — 1)."""
        return int(self.set["disc"]) if self.set else 1

    @property
    def data(self) -> str:
        return str(self.info.get("data") or layout.DATA_DIR) + "/"

    def _need_key(self) -> None:
        if self.encrypted and self.identity is None:
            raise DiscError(tr("Płyta jest zaszyfrowana — podaj hasło płyty."))

    # ----------------------------------------------------------- pieczęć i spis

    def _seal_bytes(self, rel: object) -> bytes:
        """Plik pieczęci z płyty; zaszyfrowany — po odszyfrowaniu kluczem płyty."""
        if not isinstance(rel, str):
            raise OSError(str(rel))
        path = _inside(self.root, rel)
        if path is None:
            raise OSError(rel)
        data = Path(long_path(path)).read_bytes()
        if rel.endswith(layout.AGE_SUFFIX):
            self._need_key()
            try:
                return age.decrypt_bytes(data, [self.identity])  # type: ignore[list-item]
            except age.AgeError as exc:
                raise OSError(f"{rel}: {exc}") from exc
        return data

    def statement(self) -> tuple[bytes, dict] | None:
        """Oświadczenie pieczęci z płyty, jeśli jego suma zgadza się z pieczęcią w opisie płyty."""
        seal = self.info.get("seal")
        if not isinstance(seal, dict) or seal.get("kind") != "statement":
            return None
        try:
            text = self._seal_bytes(seal.get("stamped"))
        except OSError:
            return None
        parsed = fileproof.parse_statement(text)
        if parsed is None or proof.digest_of(text) != seal.get("digest"):
            return None
        return text, parsed

    def known(self) -> dict[str, tuple[int, str]]:
        """Pliki według pieczęci: klucz → (rozmiar, SHA-256).

        Dowody plików z płyty (tylko wiersze, które prowadzą do korzenia z oświadczenia); przy
        pieczęci sprzed 3.0 — spis wersji. Płyta bez pieczęci — pusty słownik.
        """
        if self._known is not None:
            return self._known
        seal = self.info.get("seal")
        known: dict[str, tuple[int, str]] = {}
        if isinstance(seal, dict) and seal.get("file_proofs"):
            stated = self.statement()
            try:
                lines = self._seal_bytes(seal["file_proofs"]).decode("utf-8").splitlines()
            except (OSError, UnicodeDecodeError) as exc:
                log.warning("Płyta %s: dowody plików nieczytelne: %s", self.label, exc)
                lines = []
            wrong = 0
            for line in lines:
                try:
                    item = json.loads(line)
                    key, size, sha = str(item["path"]), int(item["size"]), str(item["sha256"])
                    start = fileproof.leaf(bytes.fromhex(item["salt"]), sha, size, bytes.fromhex(item["path_sha256"]))
                    good = (stated is not None and fileproof.fold(start, item["merkle_path"]).hex() == stated[1]["root"]
                            and fileproof.path_digest(key).hex() == item["path_sha256"])
                except (ValueError, KeyError, TypeError):
                    good = False
                if good:
                    known[key] = (size, sha)
                else:
                    wrong += 1
            if wrong:
                self.notes.append(tr("Część dowodów plików na płycie nie prowadzi do pieczęci ({count}) — te pliki "
                                     "przywrócę bez porównania z pieczęcią. Sprawdź płytę.").format(count=wrong))
            self._proofs_whole = bool(lines) and not wrong
        elif isinstance(seal, dict) and seal.get("index"):
            try:
                text = self._seal_bytes(seal["index"]).decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                log.warning("Płyta %s: spis wersji nieczytelny: %s", self.label, exc)
                text = ""
            lines = text.split("\n")
            if lines and lines[0] == proof.INDEX_HEADER:
                for line in lines[1:]:
                    with contextlib.suppress(ValueError):
                        key, size, sha = line.rsplit("\t", 2)
                        known[key] = (int(size), sha)
        self._known = known
        return known

    # ------------------------------------------------------------ zawartość

    def items(self) -> list[DiscItem]:
        """Pliki z tej płyty (z plikami podzielonymi, których część tu leży), w kolejności kluczy."""
        if self._items is not None:
            return self._items
        self._need_key()
        known = self.known()
        data = self.data
        tars = [entry for entry in self.info.get("tar") or [] if isinstance(entry, dict)
                and isinstance(entry.get("path"), str)]
        folders = {str(entry["folder"]): str(entry["path"]) for entry in tars if entry.get("folder")}
        long_paths = next((str(entry["path"]) for entry in tars if not entry.get("folder")), None)
        split = self._split_entries(known)
        reserved = {entry["path"] for entry in tars} | {part["file"] for item in split for part in item.parts}
        loose: dict[str, str] = {}
        folder = self.root / data
        for rel in sorted(layout.walk(folder)) if Path(long_path(folder)).is_dir() else ():
            disc_rel = data + rel
            if disc_rel in reserved or rel.startswith(layout.WORK_PREFIX):
                continue
            if self.encrypted:
                if not rel.endswith(layout.AGE_SUFFIX):
                    continue
                rel = rel[: -len(layout.AGE_SUFFIX)]
            loose[rel] = disc_rel
        found: dict[str, DiscItem] = {item.key: item for item in split}
        if self._proofs_whole:
            # dowody wymieniają dokładnie pliki tej płyty — archiwów nie trzeba czytać
            absent = []
            for key, (size, sha) in known.items():
                if key in found:
                    continue
                packed = pack_folder(key, folders)
                if packed is not None:
                    found[key] = DiscItem(key, size, sha, TAR, folders[packed])
                elif key in loose:
                    found[key] = DiscItem(key, size, sha, FILE, loose[key])
                elif long_paths is not None:
                    found[key] = DiscItem(key, size, sha, TAR, long_paths)
                else:
                    absent.append(key)
            if absent:
                log.warning("Płyta %s: pliki z dowodów nie leżą na płycie: %s", self.label, absent[:20])
                self.notes.append(tr("Tych plików z dowodów nie ma na płycie: {files}. Sprawdź płytę.").format(
                    files=", ".join(sorted(absent)[:5]) + (f" (+{len(absent) - 5})" if len(absent) > 5 else "")))
        else:
            for key, rel in loose.items():
                if key not in found:
                    size, sha = known.get(key, (None, ""))  # type: ignore[assignment]
                    if size is None and not self.encrypted:
                        size = os.stat(long_path(self.root / rel)).st_size
                    found[key] = DiscItem(key, size, sha, FILE, rel)
            for entry in tars:
                for name, (size, _mtime) in self._tar_members(str(entry["path"])).items():
                    if name not in found:
                        found[name] = DiscItem(name, size, known.get(name, (size, ""))[1], TAR, str(entry["path"]))
        unsafe = set(layout.unsafe_keys(found))
        if unsafe:
            self.notes.append(tr("Płyta zawiera ścieżki niedozwolone — tych plików nie przywrócę: {files}").format(
                files=", ".join(sorted(unsafe)[:5])))
        self._items = [found[key] for key in sorted(found) if key not in unsafe]
        return self._items

    def _split_entries(self, known: dict[str, tuple[int, str]]) -> list[DiscItem]:
        """Pliki podzielone z opisu płyty, których część leży na tej płycie."""
        items = []
        for entry in self.info.get("parts") or []:
            if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                continue
            parts = [part for part in entry.get("parts") or [] if isinstance(part, dict)
                     and isinstance(part.get("file"), str) and isinstance(part.get("disc"), int)
                     and isinstance(part.get("offset"), int) and isinstance(part.get("size"), int)]
            if not parts or not any(part["disc"] == self.disc for part in parts):
                continue
            key = str(entry["path"])
            size, sha = known.get(key, (entry.get("size"), str(entry.get("sha256") or "")))
            items.append(DiscItem(key, int(size) if isinstance(size, int) else None, sha, PARTS, "", parts))
        return items

    def _tar_members(self, rel: str) -> dict[str, tuple[int, float]]:
        """Pliki w archiwum tar na płycie: nazwa → (rozmiar, czas zmiany)."""
        if rel in self._members:
            return self._members[rel]
        members: dict[str, tuple[int, float]] = {}
        try:
            with self._open_tar(rel) as archive:
                for member in archive:
                    if member.isfile():
                        members.setdefault(member.name, (member.size, float(member.mtime)))
        except (OSError, tarfile.TarError, age.AgeError) as exc:
            log.warning("Płyta %s: archiwum %s nieczytelne: %s", self.label, rel, exc)
            self.notes.append(tr("Archiwum {name} na płycie jest nieczytelne: {error}").format(name=rel, error=exc))
        self._members[rel] = members
        return members

    @contextlib.contextmanager
    def _open_tar(self, rel: str) -> Iterator[tarfile.TarFile]:
        """Archiwum z płyty: jawne — z przeskakiwaniem treści, szyfrowane — strumieniem (age)."""
        path = _inside(self.root, rel)
        if path is None:
            raise OSError(rel)
        with open(long_path(path), "rb") as handle:
            if rel.endswith(layout.AGE_SUFFIX):
                self._need_key()
                stream = AgeFile(age.Reader(handle, [self.identity]))  # type: ignore[list-item]
                with tarfile.open(fileobj=stream, mode="r|") as archive:  # type: ignore[call-overload]
                    yield archive
            else:
                with tarfile.open(fileobj=handle, mode="r:") as archive:
                    yield archive

    def open_file(self, rel: str) -> Iterator[bytes]:
        """Treść pliku z płyty kawałkami: jawny — wprost, szyfrowany — odszyfrowany kluczem płyty."""
        path = _inside(self.root, rel)
        if path is None:
            raise OSError(rel)
        with open(long_path(path), "rb") as handle:
            if rel.endswith(layout.AGE_SUFFIX):
                self._need_key()
                yield from age.Reader(handle, [self.identity])  # type: ignore[list-item]
            else:
                while chunk := handle.read(COPY_CHUNK):
                    yield chunk

    def mtime(self, rel: str) -> float:
        path = _inside(self.root, rel)
        try:
            return os.stat(long_path(path)).st_mtime if path is not None else time.time()
        except OSError:
            return time.time()

    # ----------------------------------------------------------- dowód pliku

    def file_proof(self, key: str) -> dict:
        """Dowód pliku ``key`` (``sigelith-file-proof-v1``) z dowodów i pieczęci na płycie."""
        seal = self.info.get("seal")
        if not isinstance(seal, dict) or not seal.get("file_proofs"):
            raise DiscError(tr("Ta płyta nie ma dowodów pojedynczych plików (płyta bez pieczęci albo z kopii "
                               "sprzed wersji 3.0)."))
        stated = self.statement()
        if stated is None:
            raise DiscError(tr("Oświadczenie pieczęci na płycie nie zgadza się z pieczęcią płyty."))
        beatproof = None
        if seal.get("beatproof"):
            with contextlib.suppress(OSError, ValueError):
                beatproof = json.loads(self._seal_bytes(seal["beatproof"]).decode("utf-8"))
        if not isinstance(beatproof, dict) or not beatproof.get("root_signature"):
            raise DiscError(tr("Gdy nagrywano płytę, pieczęć nie miała jeszcze podpisu tygodnia — pełny dowód "
                               "pobierzesz po skrócie pieczęci: {page}").format(page=seal.get("proof_page") or ""))
        try:
            lines = self._seal_bytes(seal["file_proofs"]).decode("utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise DiscError(tr("Brak plików pieczęci na płycie: {error}").format(error=exc)) from exc
        for line in lines:
            with contextlib.suppress(ValueError):
                item = json.loads(line)
                if isinstance(item, dict) and item.get("path") == key:
                    document = file_proof_document(item, stated[0].decode("utf-8"), beatproof)
                    if fileproof.problems(document):
                        raise DiscError(tr("Dowód pliku z płyty się nie sprawdza: {problems}").format(
                            problems="; ".join(fileproof.problems(document))))
                    return document
        raise DiscError(tr("Tego pliku nie ma w dowodach plików tej płyty: {file}").format(file=key))


def save_file_proof(reader: DiscReader, key: str, target: str | os.PathLike[str]) -> Path:
    """Zapisuje dowód pliku jako ``.sigelith-proof`` (dopisuje końcówkę, gdy jej brak)."""
    path = Path(target)
    if not path.name.endswith(fileproof.SUFFIX):
        path = path.with_name(path.name + fileproof.SUFFIX)
    document = reader.file_proof(key)
    layout.write_file(path, (json.dumps(document, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return path


# ------------------------------------------------------------- przywracanie


@dataclass
class _Joining:
    """Plik podzielony w trakcie składania z części z kolejnych płyt."""

    item: DiscItem
    target: Path
    work: Path
    done: set[int] = field(default_factory=set)  # numery części (od 1) już zapisane

    def missing(self) -> list[int]:
        return sorted({int(part["disc"]) for number, part in enumerate(self.item.parts, 1)
                       if number not in self.done})


class DiscRestore:
    """Przywracanie wybranych plików z płyty albo kolejnych płyt zestawu do folderu.

    ``layout`` — ``"tree"`` (ścieżki jak w kopii) albo ``"flat"`` (same nazwy plików); ``collision``
    — ``"rename"``, ``"skip"`` albo ``"overwrite"``, jak przy przywracaniu kopii. Ten sam obiekt
    przyjmuje kolejne płyty zestawu (:meth:`run`); :meth:`needed_discs` mówi, których płyt
    zestawu brakuje plikom podzielonym, a :attr:`remaining` — które wybrane pliki nie są jeszcze
    przywrócone.
    """

    def __init__(self, destination: str | os.PathLike[str], layout: str = "tree", collision: str = "rename") -> None:
        self.destination = Path(destination)
        self.layout = layout
        self.collision = collision
        self.set_id = ""
        self.wanted: set[str] = set()
        self.restored: set[str] = set()
        self._joining: dict[str, _Joining] = {}

    @property
    def remaining(self) -> list[str]:
        return sorted(self.wanted - self.restored)

    def needed_discs(self) -> list[int]:
        """Płyty zestawu z brakującymi częściami plików w trakcie składania."""
        return sorted({disc for joining in self._joining.values() for disc in joining.missing()})

    def run(self, reader: DiscReader, keys: Iterable[str], reporter: Reporter) -> OperationResult:
        """Przywraca z płyty ``reader`` te z ``keys``, które na niej leżą (części — te z tej płyty)."""
        started = time.monotonic()
        result = OperationResult(ok=True, output_path=str(self.destination))
        set_id = str(reader.set["id"]) if reader.set else ""
        if self.set_id and set_id != self.set_id:
            raise DiscError(tr("Ta płyta nie należy do zestawu {set} — włóż płytę z tego zestawu.").format(
                set=self.set_id))
        self.set_id = self.set_id or set_id
        self.wanted |= set(keys)
        items = {item.key: item for item in reader.items()}
        result.notes += reader.notes
        chosen = [items[key] for key in sorted(self.wanted - self.restored) if key in items]
        total = len(chosen)
        by_tar: dict[str, list[DiscItem]] = {}
        try:
            for number, item in enumerate(chosen, 1):
                reporter.check_cancel()
                if item.where == TAR:
                    by_tar.setdefault(item.path, []).append(item)
                    continue
                reporter.file(item.key, number, total)
                if item.where == PARTS:
                    self._guarded(item, result, lambda item=item: self._parts(reader, item, reporter, result))
                else:
                    self._guarded(item, result, lambda item=item: self._file(reader, item, reporter, result))
            for rel, group in by_tar.items():
                self._tar(reader, rel, group, reporter, result)
        except OperationCancelled:
            result.cancelled = True
            result.ok = False
            reporter.stage(tr("Przywracanie przerwane."))
        finally:
            result.duration = time.monotonic() - started
        if result.errors:
            result.ok = False
        return result

    def discard(self) -> None:
        """Usuwa pliki robocze plików podzielonych, których składania nie dokończono."""
        for joining in self._joining.values():
            with contextlib.suppress(OSError):
                os.remove(long_path(joining.work))
        self._joining.clear()

    # ---------------------------------------------------------------- pliki

    def _target(self, item: DiscItem) -> Path:
        if self.layout == "flat":
            return self.destination / item.key.rsplit("/", 1)[-1]
        return _contained(self.destination, item.key, item.key)

    def _guarded(self, item: DiscItem, result: OperationResult, action) -> None:
        """Jeden plik: błąd zapisuje się w wyniku, przerwanie idzie dalej."""
        try:
            action()
        except OperationCancelled:
            raise
        except Exception as exc:  # błąd jednego pliku nie zatrzymuje pozostałych
            log.exception("Płyta: błąd przy przywracaniu %s", item.key)
            result.errors.append(f"{item.key}: {exc}")
            result.skipped += 1

    def _place(self, item: DiscItem, result: OperationResult) -> Path | None:
        target = self._target(item)
        Path(long_path(target.parent)).mkdir(parents=True, exist_ok=True)
        placed = _apply_collision_policy(target, self.collision)
        if placed is None:
            result.skipped += 1
            self.restored.add(item.key)  # pominięty z wyboru — nie czeka na kolejne płyty
        return placed

    def _file(self, reader: DiscReader, item: DiscItem, reporter: Reporter, result: OperationResult) -> None:
        target = self._place(item, result)
        if target is None:
            return
        self._write(item, target, reader.open_file(item.path), reporter, result, reader.mtime(item.path))

    def _write(self, item: DiscItem, target: Path, chunks: Iterable[bytes], reporter: Reporter,
               result: OperationResult, mtime: float) -> None:
        """Treść do pliku roboczego; właściwa nazwa dopiero po zgodnej sumie."""
        work = target.with_name(target.name + WORK_SUFFIX)
        digest = hashlib.sha256()
        size = 0
        try:
            with open(long_path(work), "wb") as handle:
                for chunk in chunks:
                    reporter.check_cancel()
                    handle.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                    reporter.advance(len(chunk))
            _check(item, size, digest.hexdigest())
            os.replace(long_path(work), long_path(target))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(long_path(work))
            raise
        with contextlib.suppress(OSError):
            os.utime(long_path(target), (mtime, mtime))
        self.restored.add(item.key)
        result.files_done += 1
        result.bytes_done += size

    def _tar(self, reader: DiscReader, rel: str, group: list[DiscItem], reporter: Reporter,
             result: OperationResult) -> None:
        """Wybrane pliki z jednego archiwum — jedno przejście przez archiwum."""
        wanted = {item.key: item for item in group}
        try:
            with reader._open_tar(rel) as archive:
                for member in archive:
                    reporter.check_cancel()
                    item = wanted.pop(member.name, None) if member.isfile() else None
                    if item is None:
                        continue
                    reporter.file(item.key, len(group) - len(wanted), len(group))
                    handle = archive.extractfile(member)

                    def write(item: DiscItem = item, handle: BinaryIO | None = handle, mtime: float = member.mtime) -> None:
                        target = self._place(item, result)
                        if target is not None:
                            self._write(item, target, _chunks(handle), reporter, result, float(mtime))

                    self._guarded(item, result, write)
                    if not wanted:
                        break
        except OperationCancelled:
            raise
        except (OSError, tarfile.TarError, age.AgeError) as exc:
            log.warning("Płyta %s: archiwum %s nieczytelne: %s", reader.label, rel, exc)
            result.errors += [f"{key}: {exc}" for key in sorted(wanted)]
            result.skipped += len(wanted)
            return
        for key in sorted(wanted):  # opis płyty wskazał archiwum, a pliku w nim nie ma
            result.errors.append(tr("{file}: brak w archiwum {archive} na płycie").format(file=key, archive=rel))
            result.skipped += 1

    def _parts(self, reader: DiscReader, item: DiscItem, reporter: Reporter, result: OperationResult) -> None:
        """Części pliku podzielonego z tej płyty, na swoje miejsce w pliku roboczym; po ostatniej — suma."""
        joining = self._joining.get(item.key)
        if joining is None:
            target = self._place(item, result)
            if target is None:
                return
            joining = _Joining(item, target, target.with_name(target.name + WORK_SUFFIX))
            self._joining[item.key] = joining
        for number, part in enumerate(joining.item.parts, 1):
            if part["disc"] != reader.disc or number in joining.done:
                continue
            reporter.check_cancel()
            size = 0
            try:
                mode = "r+b" if Path(long_path(joining.work)).exists() else "wb"
                with open(long_path(joining.work), mode) as handle:
                    handle.seek(int(part["offset"]))
                    for chunk in reader.open_file(str(part["file"])):
                        reporter.check_cancel()
                        handle.write(chunk)
                        size += len(chunk)
                        reporter.advance(len(chunk))
            except OperationCancelled:
                raise
            except (OSError, age.AgeError) as exc:
                result.errors.append(tr("{file}: część {number} nieczytelna: {error}").format(
                    file=item.key, number=number, error=exc))
                result.skipped += 1
                continue
            if size != part["size"]:
                result.errors.append(tr("{file}: część {number} ma inny rozmiar niż w opisie płyty.").format(
                    file=item.key, number=number))
                result.skipped += 1
                continue
            joining.done.add(number)
        if len(joining.done) == len(joining.item.parts):
            self._guarded(item, result, lambda: self._finish(joining, reader, result))

    def _finish(self, joining: _Joining, reader: DiscReader, result: OperationResult) -> None:
        """Wszystkie części na miejscu: suma całości, potem właściwa nazwa."""
        del self._joining[joining.item.key]
        try:
            digest = hashlib.sha256()
            size = 0
            with open(long_path(joining.work), "rb") as handle:
                while chunk := handle.read(COPY_CHUNK):
                    digest.update(chunk)
                    size += len(chunk)
            _check(joining.item, size, digest.hexdigest())
            target = _apply_collision_policy(joining.target, self.collision)
            if target is None:
                os.remove(long_path(joining.work))
                result.skipped += 1
                self.restored.add(joining.item.key)
                return
            os.replace(long_path(joining.work), long_path(target))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(long_path(joining.work))
            raise
        here = next(part for part in joining.item.parts if part["disc"] == reader.disc)  # każda część ma czas pliku
        mtime = reader.mtime(str(here["file"]))
        with contextlib.suppress(OSError):
            os.utime(long_path(target), (mtime, mtime))
        self.restored.add(joining.item.key)
        result.files_done += 1
        result.bytes_done += size


def _chunks(handle: BinaryIO | None) -> Iterator[bytes]:
    while handle is not None and (chunk := handle.read(COPY_CHUNK)):
        yield chunk


def _check(item: DiscItem, size: int, digest: str) -> None:
    """Przywrócony plik zgodny z pieczęcią (albo z opisem płyty) — inaczej nie powstaje."""
    if (item.size is not None and size != item.size) or (item.sha256 and digest != item.sha256):
        raise DiscError(tr("Treść pliku z płyty nie zgadza się z pieczęcią — plik jest uszkodzony albo "
                           "podmieniony. Sprawdź płytę i napraw ją danymi naprawczymi PAR2."))


# --------------------------------------------------------- sprawdzenie zestawu


@dataclass
class _Hashing:
    item: DiscItem
    digest: hashlib._Hash = field(default_factory=hashlib.sha256)
    size: int = 0
    next: int = 1  # numer następnej części do przeczytania (od 1)


class SetCheck:
    """Pliki podzielone całego zestawu sprawdzone bez zapisu: części czytane po kolei płyt.

    Kolejne płyty podaje :meth:`feed`; :meth:`next_disc` mówi, którą płytę włożyć — część pliku
    da się doliczyć do sumy dopiero po poprzedniej. Wynik każdego pliku w :attr:`results`:
    ``True`` — całość zgodna z pieczęcią, ``False`` — niezgodna, ``None`` — płyta nie ma sumy całości
    (płyta szyfrowana bez pieczęci).
    """

    def __init__(self) -> None:
        self.set_id = ""
        self.discs = 0
        self.seen: set[int] = set()
        self.results: dict[str, bool | None] = {}
        self._open: dict[str, _Hashing] = {}

    def feed(self, reader: DiscReader, reporter: Reporter) -> None:
        set_id = str(reader.set["id"]) if reader.set else ""
        if self.set_id and set_id != self.set_id:
            raise DiscError(tr("Ta płyta nie należy do zestawu {set} — włóż płytę z tego zestawu.").format(
                set=self.set_id))
        self.set_id = self.set_id or set_id
        self.discs = int(reader.set["discs"]) if reader.set else 1
        self.seen.add(reader.disc)
        for item in reader.items():
            if item.where != PARTS or item.key in self.results:
                continue
            state = self._open.setdefault(item.key, _Hashing(item))
            try:
                while state.next <= len(item.parts) and item.parts[state.next - 1]["disc"] == reader.disc:
                    part = item.parts[state.next - 1]
                    reporter.check_cancel()
                    for chunk in reader.open_file(str(part["file"])):
                        reporter.check_cancel()
                        state.digest.update(chunk)
                        state.size += len(chunk)
                        reporter.advance(len(chunk))
                    state.next += 1
            except (OSError, age.AgeError) as exc:  # nieczytelna część: plik niezgodny, reszta zestawu dalej
                log.warning("Płyta %s: część pliku %s nieczytelna: %s", reader.label, item.key, exc)
                del self._open[item.key]
                self.results[item.key] = False
                continue
            if state.next > len(item.parts):
                del self._open[item.key]
                self.results[item.key] = (None if not item.sha256 else
                                          (item.size is None or state.size == item.size)
                                          and state.digest.hexdigest() == item.sha256)

    def next_disc(self) -> int | None:
        """Płyta zestawu do włożenia: z następną częścią pliku w trakcie sprawdzania, a gdy takich
        nie ma — pierwsza jeszcze niewidziana. ``None`` — zestaw sprawdzony."""
        needed = [int(state.item.parts[state.next - 1]["disc"]) for state in self._open.values()]
        if needed:
            return min(needed)
        unseen = [disc for disc in range(1, self.discs + 1) if disc not in self.seen]
        return unseen[0] if unseen else None
