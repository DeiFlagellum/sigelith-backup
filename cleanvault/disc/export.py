"""Przygotowanie płyty z wersji kopii: pliki w zwykłej postaci, pieczęć, opis i sumy.

Na płytę trafiają pliki w postaci, którą odczyta każdy system: odszyfrowane z CVLT,
złożone z fragmentów i sprawdzone sumą ze spisu wersji. Żadnego formatu tego
programu (``.cvlt``, ``.cvrecipe``, ``.cleanvault-*``) na płycie nie ma.

Pieczęć wersji przechodzi bez zmian — to samo oświadczenie, ten sam spis i to samo
potwierdzenie Sigelith — więc płytę sprawdzają Sigelith Desktop i strona /proof/.
Dowody pojedynczych plików leżą zbiorczo w ``seal/file-proofs.jsonl`` (wiersz =
plik): osobny plik dowodu przy każdym pliku podwoiłby liczbę plików na płycie.
Pełny dokument ``sigelith-file-proof-v1`` składa z wiersza
:func:`file_proof_document` — taki sam, jaki wystawia ``fileproof.build``.

Pliki o nazwach za długich dla UDF albo o ścieżkach za długich dla Windows (par2.exe
ich nie otworzy) trafiają do jednego archiwum ``data/LONG-PATHS.tar`` z pełnymi
ścieżkami — na płycie byłyby kłopotem także przy zwykłym kopiowaniu.

Plan z planisty zestawu (sets.py) może mieć foldery spakowane do tar (``data/<folder>.tar``,
też pełne ścieżki) i części plików większych niż płyta (``data/<plik>.001``…). Część powstaje
z całego pliku czytanego od początku do końca — suma całości jest sprawdzana przy każdej płycie
z częścią tego pliku, więc części z różnych płyt zawsze składają się w plik ze spisu.

Płyta szyfrowana (``encryption``): pliki danych, archiwa tar, części, spis wersji, dowody plików
i katalog płyt jako pliki age zaszyfrowane do klucza płyty, a klucz w ``DISC-KEY.age``
zaszyfrowany hasłem płyty (encryption.py). Odszyfrowana treść nie trafia na dysk — pliki
kopii płyną prosto do szyfrowania. Każda część to osobny plik age (``plik.001.age``).

Kolejność zapisu: ``data/`` → ``seal/`` → ``tools/`` → opis dla programów i README →
PAR2 (wszystko oprócz ``par2/``) → ``SHA256SUMS``, który obejmuje wszystko.
"""

from __future__ import annotations

import contextlib
import errno
import functools
import hashlib
import json
import math
import os
import shutil
import stat
import tarfile
import time
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .. import __app_name__, __version__, age, browse, chunks, cosign, crypto, fileproof, locks, proof
from ..audit import _STORED_FORMS, _stored, version_folder
from ..crypto import ENCRYPTED_SUFFIX, OperationCancelled, PasswordKeyring
from ..engine import _VERSION_NAME, COPY_CHUNK, Reporter
from ..evidence import EVIDENCE_DIR
from ..i18n import tr
from ..log import get_logger
from ..paths import CAPSULES_DIR, DISCS_DIR, contained_path, long_path, resource_path
from ..snapshot import ScanCancelled, hash_file
from . import DiscError, layout, par2, readme, register
from .encryption import AgeFile, DiscEncryption, DiscFile, info_section, write_encrypted

log = get_logger("disc")

__all__ = ["DiscError", "DiscPlan", "FilePart", "SealInfo", "SourceFile", "StagedDisc", "check_password",
           "data_files", "discard", "estimate_bytes", "file_proof_document", "pack_folder", "plan_version",
           "proof_lines", "refresh_seal", "seal_info", "stage", "tar_member_size"]

#: Pieczęć pełna: podpis tygodnia i kotwica w Bitcoinie — taka trafia na płytę w całości.
COMPLETE = "complete"
#: Rodzaje zapisu z przeglądania kopii → rodzaje z audytu (przepis zaszyfrowany to też przepis).
_KINDS = {
    browse.PLAIN: "plain",
    browse.ENCRYPTED: "encrypted",
    browse.CHUNKED: "chunked",
    browse.CHUNKED_ENCRYPTED: "chunked",
}
#: Folder na pliki czekające na spakowanie do archiwum tar — znika przed opisem płyty.
_PACKING_DIR = ".sigelith-packing"


@dataclass
class SealInfo:
    kind: str = ""    # "statement" (od 3.0), "index" (pieczęć sprzed 3.0); "" — wersja bez pieczęci
    status: str = ""  # "complete", "signed", "stamped", "pending"
    digest: str = ""
    utc: str = ""

    @property
    def complete(self) -> bool:
        return self.status == COMPLETE


def seal_info(folder: Path, check: proof.Check | None = None) -> SealInfo:
    """Stan pieczęci wersji ze sprawdzenia, nie z zapisanego pola ``status``.

    Pełna = podpis tygodnia sprawdzony kluczem wpisanym w program i kotwica w Bitcoinie.
    Pieczęć leży w katalogu kopii — kto ją podmieni, może wpisać tam dowolny status.
    """
    seal = proof.read_seal(folder)
    if seal is None:
        return SealInfo()
    check = check or proof.check(folder)
    if check.proven:
        status = COMPLETE if check.bitcoin else "signed"
    else:
        status = "stamped" if check.stamped else "pending"
    return SealInfo(
        "statement" if seal.salt_seed else "index", status, seal.digest, str(seal.receipt.get("utc") or "")
    )


@dataclass
class SourceFile:
    key: str            # ścieżka w kopii, z „/” — jak w spisie wersji
    stored: Path        # zapisana kopia w folderze wersji
    kind: str           # "plain", "encrypted", "chunked"
    size: int | None    # rozmiar treści; None — zaszyfrowany przepis, a hasła nie podano
    sha256: str = ""    # suma ze spisu wersji; "" — wersja bez pieczęci
    mtime: float = 0.0

    @property
    def needs_password(self) -> bool:
        return self.kind == "encrypted" or self.stored.name.endswith(ENCRYPTED_SUFFIX)


@dataclass
class FilePart:
    """Część pliku większego niż płyta: ``size`` bajtów od ``offset``, część ``number`` z ``count``."""

    key: str
    number: int
    count: int
    offset: int
    size: int
    disc: int = 1  # numer płyty w zestawie (od 1)

    @property
    def key_on_disc(self) -> str:
        """Ścieżka części w ``data/`` (bez ``.age``): ``plik.001``, ``plik.002``…"""
        return f"{self.key}.{self.number:0{max(3, len(str(self.count)))}d}"


@dataclass
class DiscPlan:
    """Co z wersji trafi na płytę — przed zapisaniem czegokolwiek."""

    root: Path
    version: str  # "" = kopia lustrzana
    seal: SealInfo
    files: list[SourceFile]
    #: pliki ze spisu wersji, których nie ma w kopii (wersja uszkodzona)
    missing: list[str] = field(default_factory=list)
    #: ścieżki z nazwą dłuższą, niż mieści UDF — trafią do archiwum tar
    long_names: list[str] = field(default_factory=list)
    #: ścieżki wychodzące poza płytę albo niedozwolone w Windows — płyta nie powstanie
    unsafe: list[str] = field(default_factory=list)
    #: źródło w opisie płyty; ``None`` — wersja kopii (archiwum ad hoc: archive.py)
    source: dict | None = None
    #: foldery spakowane do archiwów tar (``data/<folder>.tar``, pełne ścieżki) — sets.py
    packed: list[str] = field(default_factory=list)
    #: pliki większe niż płyta: klucz → wszystkie części, także z innych płyt zestawu (sets.py)
    parts: dict[str, list[FilePart]] = field(default_factory=dict)
    #: płyta zestawu: (numer płyty, liczba płyt); ``None`` — płyta pojedyncza
    position: tuple[int, int] | None = None
    #: ustawienia, z którymi planista zestawu liczył miejsce: (nadmiarowość PAR2, szyfrowanie);
    #: zapis z innymi mógłby się nie zmieścić na płycie
    planned: tuple[int, bool] | None = None
    #: sumy całości plików podzielonych z wersji bez pieczęci, policzone przy pierwszej płycie
    #: z ich częścią — wspólne dla płyt zestawu; kolejna płyta sprawdza nimi, że plik się nie zmienił
    split_sums: dict[str, str] = field(default_factory=dict)

    @property
    def from_archive(self) -> bool:
        return bool(self.source) and self.source.get("kind") == "archive"  # type: ignore[union-attr]

    @property
    def disc(self) -> int:
        """Numer płyty w zestawie (płyta pojedyncza — 1)."""
        return self.position[0] if self.position else 1

    def parts_here(self, key: str) -> list[FilePart]:
        """Części pliku ``key`` leżące na tej płycie."""
        return [part for part in self.parts.get(key, ()) if part.disc == self.disc]

    def size_here(self, item: SourceFile) -> int:
        """Ile bajtów pliku leży na tej płycie (plik podzielony — tylko jego części z tej płyty)."""
        if item.key in self.parts:
            return sum(part.size for part in self.parts_here(item.key))
        return item.size or 0

    @property
    def data_bytes(self) -> int:
        return sum(self.size_here(f) for f in self.files)

    @property
    def needs_password(self) -> bool:
        return any(f.needs_password for f in self.files)

    def footprint(self) -> int:
        """Miejsce danych na płycie w UDF (bez pieczęci, opisu i PAR2)."""
        return layout.footprint(data_files(self))

    @functools.cached_property
    def listing_bytes(self) -> int:
        """Szacunek listy plików płyty w rejestrze (``files/<etykieta>.tsv``): wiersz to
        ścieżka⇥rozmiar⇥SHA-256, przy części pliku jeszcze ⇥numer/liczba."""
        return sum(len(f.key.encode("utf-8")) + 90 for f in self.files)


def pack_folder(key: str, packed: Collection[str]) -> str | None:
    """Spakowany folder (z ``packed``), w którym leży plik ``key``; ``None`` — plik nie jest w tar folderu."""
    if not packed:
        return None
    end = key.find("/")
    while end != -1:
        if key[:end] in packed:
            return key[:end]
        end = key.find("/", end + 1)
    return None


def tar_member_size(name: str, size: int) -> int:
    """Miejsce pliku w archiwum tar pax tak, jak zapisuje go ``tarfile``: nagłówek, nagłówek pax
    (nazwa spoza ASCII albo dłuższa niż 100 znaków, rozmiar od 8 GiB) i treść do pełnego bloku."""
    block = tarfile.BLOCKSIZE
    records = 0
    if not name.isascii() or len(name) > tarfile.LENGTH_NAME:
        records += len(name.encode("utf-8")) + 16  # „NNN path=…\n”
    if size > 0o77777777777:
        records += 32
    pax = block + -(-records // block) * block if records else 0
    return block + pax + -(-size // block) * block


#: Koniec archiwum tar: dwa puste bloki, a ``tarfile`` dopełnia zapis do pełnego rekordu.
TAR_END = tarfile.RECORDSIZE


def data_files(plan: DiscPlan, encrypted: bool = False) -> list[tuple[str, int]]:
    """Pliki danych płyty do szacunku: (ścieżka na płycie, rozmiar) plików luzem, części
    i archiwów tar folderów. Pliki do archiwum długich ścieżek liczymy jak pliki luzem —
    w tar nie zajmują więcej. Płyta szyfrowana: ścieżki z ``.age`` i rozmiary plików age."""
    packed = set(plan.packed)
    data = layout.DATA_DIR + "/"  # klucze nie mają „/” na brzegach — bez disc_path w pętli
    tars: dict[str, int] = {}
    files: list[tuple[str, int]] = []
    for item in plan.files:
        if item.key in plan.parts:
            files += [(data + part.key_on_disc, part.size) for part in plan.parts_here(item.key)]
            continue
        folder = pack_folder(item.key, packed)
        if folder is not None:
            tars[folder] = tars.get(folder, TAR_END) + tar_member_size(item.key, item.size or 0)
        else:
            files.append((data + item.key, item.size or 0))
    files += [(layout.disc_path(layout.DATA_DIR, folder + layout.TAR_SUFFIX), size) for folder, size in tars.items()]
    if encrypted:
        files = [(path + layout.AGE_SUFFIX, _age_size(size)) for path, size in files]
    return files


@dataclass
class StagedDisc:
    """Gotowa zawartość płyty w folderze roboczym."""

    root: Path
    info: dict
    files: int
    data_bytes: int
    #: pliki z wersji na płycie (klucz, rozmiar, SHA-256) — do rejestru płyt; plik podzielony
    #: z rozmiarem i sumą całości
    entries: list[tuple[str, int, str]] = field(default_factory=list)
    #: SHA-256 pliku SHA256SUMS — rejestr pozna po nim, że płyta jest tą samą płytą
    sums_sha256: str = ""
    #: uwagi dla człowieka przygotowującego płytę (np. podpisy strażników niepobrane)
    notes: list[str] = field(default_factory=list)
    #: części plików podzielonych na tej płycie: klucz → (numer części, liczba części)
    parts: dict[str, tuple[int, int]] = field(default_factory=dict)


# --------------------------------------------------------------------- plan


def plan_version(
    root: str | os.PathLike[str],
    version: str,
    select: Callable[[str], bool] | None = None,
    keyring: PasswordKeyring | None = None,
    cancel: Callable[[], bool] | None = None,
) -> DiscPlan:
    """Pliki wersji do nagrania; ``select`` wybiera po kluczu (domyślnie wszystkie).

    Wersja z pieczęcią: wzorcem jest oznakowany spis — tylko wtedy, gdy zgadza się
    z pieczęcią. Wersja bez pieczęci: pliki z folderu wersji, sumy policzone przy
    zapisie. ``cancel`` przerywa (:class:`OperationCancelled`) — kreator czeka na to
    przy zamknięciu okna, a wersja dużej kopii to miliony plików.
    """
    stop = cancel or (lambda: False)
    base = Path(root)
    folder = version_folder(base, version)
    check = proof.check(folder) if proof.read_seal(folder) is not None else None
    info = seal_info(folder, check)
    files: list[SourceFile] = []
    missing: list[str] = []
    unsafe: list[str] = []
    if info.kind:
        assert check is not None
        if not check.index_matches:
            raise DiscError(_index_mismatch())
        if check.inclusion_ok is False or check.signature_ok is False:  # podrobiona, a nie niepełna
            raise DiscError(tr("Pieczęć wersji się nie potwierdza: {problems}").format(
                problems="; ".join(check.problems)))
        stored = _VersionFiles(folder)
        for key, size, sha in fileproof.read_index(folder):
            if stop():
                raise OperationCancelled(tr("Operacja przerwana przez użytkownika."))
            if select is not None and not select(key):
                continue
            if layout.unsafe_keys([key]):  # zanim cokolwiek dotknie dysku pod tą ścieżką
                unsafe.append(key)
                continue
            found = stored.find(key)
            if found is None:
                missing.append(key)
                continue
            path, kind, mtime = found
            files.append(SourceFile(key, path, kind, size, sha, mtime))
    else:
        for item in _walk(base, version):
            if stop():
                raise OperationCancelled(tr("Operacja przerwana przez użytkownika."))
            if select is not None and not select(item.key):
                continue
            assert item.stored is not None
            files.append(SourceFile(item.key, item.stored, _KINDS[item.kind], item.size, "", item.mtime))
    if keyring is not None:
        for entry in files:
            if stop():
                raise OperationCancelled(tr("Operacja przerwana przez użytkownika."))
            if entry.size is None and entry.kind == "chunked":
                with contextlib.suppress(OSError, crypto.CryptoError):
                    entry.size = chunks.read_recipe(entry.stored, keyring).size
    files.sort(key=lambda f: f.key)
    keys = [f.key for f in files]
    if not info.kind:  # klucze ze spisu sprawdzone w pętli, zanim cokolwiek dotknęło dysku
        unsafe += layout.unsafe_keys(keys)
    return DiscPlan(base, version, info, files, missing, layout.too_long_names(keys), sorted(unsafe))


def _walk(root: Path, version: str) -> Iterator[browse.Item]:
    """Pliki wersji bez pieczęci; pliki programu pomijamy tylko w głównym folderze wersji.

    ``browse.list_folder`` ukrywa pliki pomocnicze (notatkę ratunkową, ``*.part``,
    ``*.tmp``) na każdym poziomie — pliki użytkownika o takich nazwach głębiej
    zniknęłyby z płyty bez słowa.
    """
    base = root / version if version else root
    stack = [""]
    while stack:
        rel = stack.pop()
        try:
            with os.scandir(long_path(base / rel if rel else base)) as iterator:
                entries = list(iterator)
        except OSError:
            continue
        for entry in entries:
            if not rel and _program_entry(entry.name, version):
                continue
            child = f"{rel}/{entry.name}" if rel else entry.name
            if entry.is_dir(follow_symlinks=False):
                stack.append(child)
            else:
                yield browse._stored_item((base / rel if rel else base) / entry.name, rel, entry.name, entry.stat())


def _program_entry(name: str, version: str) -> bool:
    """Wpis w głównym folderze wersji (albo kopii lustrzanej), który nie jest danymi kopii."""
    if browse._is_program_file(name) or name.endswith((".part", ".tmp")):
        return True
    return not version and bool(_VERSION_NAME.match(name) or name in (EVIDENCE_DIR, CAPSULES_DIR, DISCS_DIR))


def refresh_seal(root: str | os.PathLike[str], version: str, client: proof.BeatTimeClient) -> None:
    """Podpis tygodnia i kotwica pieczęci wersji, zanim powstanie z niej płyta — po samej sumie.

    Po kopii program uzupełnia tylko pieczęci ostatnich wersji szablonów ze znacznikami czasu;
    wersja z szablonu, w którym je potem wyłączono, czekałaby na podpis tygodnia bez końca
    (instalacja próbna 3.1.0: pieczęć z 28.09). Pieczęci spoza dziennika (``pending``) nie wysyłamy.
    """
    folder = version_folder(Path(root), version)
    seal = proof.read_seal(folder)
    if seal is None or seal.status == "pending":
        return
    with contextlib.suppress(OSError, proof.ProofError):
        proof.refresh(folder, client)


def _mtime(path: Path) -> float:
    try:
        return os.stat(long_path(path)).st_mtime
    except OSError:
        return 0.0


class _VersionFiles:
    """Zapisane pliki wersji z odczytu całego folderu (``os.scandir``) zamiast ``audit._stored``.

    ``_stored`` pyta dysk o każdą z czterech postaci zapisu osobno, a potem jeszcze o czas
    zmiany — przy 1,5 mln plików kopii to ponad 8 minut, zanim kreator pokaże listę folderów
    (instalacja próbna 3.1.0). Spis wersji idzie po kluczach, więc wystarczy pamiętać ostatnie
    foldery. Nazwa na dysku różna od klucza (choćby wielkością liter) idzie przez ``_stored``.
    """

    KEEP = 256

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._root = str(folder).rstrip("\\/") + os.sep  # bez Path na każdy plik — to też sekundy
        self._listings: OrderedDict[str, dict[str, os.DirEntry]] = OrderedDict()
        self._last: tuple[str, dict[str, os.DirEntry]] | None = None

    def _listing(self, rel: str) -> dict[str, os.DirEntry]:
        if self._last is not None and self._last[0] == rel:  # kolejne klucze to zwykle ten sam folder
            return self._last[1]
        listing = self._listings.get(rel)
        if listing is not None:
            self._listings.move_to_end(rel)
            self._last = (rel, listing)
            return listing
        path = self.folder / rel.replace("/", os.sep) if rel else self.folder
        try:
            with os.scandir(long_path(path)) as iterator:
                listing = {entry.name: entry for entry in iterator}
        except OSError:
            listing = {}
        self._listings[rel] = listing
        if len(self._listings) > self.KEEP:
            self._listings.popitem(last=False)
        self._last = (rel, listing)
        return listing

    def find(self, key: str) -> tuple[Path, str, float] | None:
        """To samo co ``audit._stored`` i do tego czas zmiany zapisanego pliku."""
        rel, _sep, name = key.rpartition("/")
        listing = self._listing(rel)
        base = self._root + key.replace("/", os.sep)
        found = []
        for suffix, kind in _STORED_FORMS:
            entry = listing.get(name + suffix)
            if entry is not None and entry.is_file():
                found.append((Path(base + suffix), kind, entry))
        if not found:
            slow = _stored(self.folder, key)
            return None if slow is None else (slow[0], slow[1], _mtime(slow[0]))
        if len(found) > 1 and found[0][1] == "plain" and crypto.is_encrypted_file(found[0][0]):
            found = found[1:]
        path, kind, entry = found[0]
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            mtime = 0.0
        return path, kind, mtime


# --------------------------------------------------------------------- zapis


def stage(
    plan: DiscPlan,
    target: str | os.PathLike[str],
    label: str,
    keyring: PasswordKeyring | None,
    reporter: Reporter,
    now: float | None = None,
    redundancy: int = par2.DEFAULT_REDUNDANCY,
    catalog: register.Register | None = None,
    client: proof.BeatTimeClient | None = None,
    encryption: DiscEncryption | None = None,
    set_id: str = "",
) -> StagedDisc:
    """Zapisuje w pustym folderze ``target`` pełną zawartość płyty.

    Dane, pieczęć, narzędzia, katalog wcześniejszych płyt (``catalog``), opis, dane
    naprawcze PAR2 (``redundancy`` procent; 0 = bez PAR2) i na końcu ``SHA256SUMS``.
    ``client`` — połączenie z Sigelith po podpisy strażników dziennika („2 z 3”); bez
    niego (albo bez sieci) płyta ma pieczęć bez tych podpisów. ``encryption`` — płyta
    szyfrowana hasłem płyty (encryption.py). Płyta zestawu (sets.py): ``set_id`` — etykieta
    pierwszej płyty zestawu (przy pierwszej płycie domyślnie ``label``); każda płyta zestawu
    z tymi samymi ustawieniami i tym samym ``encryption``.
    """
    if plan.unsafe:
        raise DiscError(tr("Spis wersji zawiera ścieżki niedozwolone na płycie: {files}").format(
            files=_names(plan.unsafe)))
    if plan.missing:
        raise DiscError(tr("W kopii brakuje plików ze spisu wersji: {files}").format(files=_names(plan.missing)))
    if plan.needs_password and keyring is None:
        raise DiscError(tr("Kopia jest zaszyfrowana — podaj hasło, aby ją przywrócić."))
    if plan.planned is not None and plan.planned != (redundancy, encryption is not None):
        raise DiscError("disc plan made for other settings: redundancy and encryption must match the plan")
    if plan.position is not None and not set_id:
        if plan.position[0] != 1:
            raise DiscError("set_id is required for a later disc of a set")
        set_id = label
    root = Path(target)
    if len(str(root)) > layout.MAX_ROOT:
        raise DiscError(tr("Ścieżka folderu na zawartość płyty jest za długa ({length} znaków) — wybierz "
                           "folder bliżej katalogu głównego dysku.").format(length=len(str(root))))
    suffix = layout.AGE_SUFFIX if encryption is not None else ""
    long_parts = _bad_part_names(plan, layout.utf16_length(str(root)), suffix)
    if long_parts:
        raise DiscError(_part_name_problem(long_parts))
    if not _is_empty(root):
        raise DiscError(tr("Folder na zawartość płyty nie jest pusty: {path}").format(path=root))
    created = not Path(long_path(root)).exists()
    Path(long_path(root)).mkdir(parents=True, exist_ok=True)
    try:
        return _stage_contents(plan, root, label, keyring, reporter, now, redundancy, catalog, client, encryption,
                               set_id)
    except BaseException:
        # folder był pusty: wszystko w nim zapisał program — sprzątamy, żeby ponowna próba
        # nie trafiła na „folder nie jest pusty” (przerwanie, pełny dysk, błąd par2)
        _discard(root, created)
        raise


def discard(root: str | os.PathLike[str]) -> None:
    """Usuwa folder z zawartością płyty, gdy obraz jest już gotowy (pliki płyty są tylko do odczytu)."""
    _discard(Path(root), True)


def _discard(root: Path, created: bool) -> None:
    def unlock(function, path, _error):
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        function(path)

    try:
        if created:
            shutil.rmtree(long_path(root), onexc=unlock)
            return
        with os.scandir(long_path(root)) as entries:
            children = list(entries)
        for entry in children:
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, onexc=unlock)
            else:
                unlock(os.remove, entry.path, None)
    except OSError as exc:
        log.warning("Nie udało się posprzątać folderu płyty %s: %s", root, exc)


def _stage_contents(
    plan: DiscPlan, root: Path, label: str, keyring: PasswordKeyring | None, reporter: Reporter,
    now: float | None, redundancy: int, catalog: register.Register | None, client: proof.BeatTimeClient | None,
    encryption: DiscEncryption | None, set_id: str,
) -> StagedDisc:
    encrypted = encryption is not None
    _check_free_space(plan, root, redundancy, encrypted)
    if plan.needs_password:
        check_password(plan, keyring)  # type: ignore[arg-type]

    reporter.stage(tr("Płyta: zapisywanie plików…"))
    suffix = layout.AGE_SUFFIX if encrypted else ""
    written = _export_files(plan, root, keyring, reporter, _tar_targets(plan, root, suffix), encryption)

    reporter.stage(tr("Płyta: pieczęć, opis i sumy kontrolne…"))
    moment = time.time() if now is None else now
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment))
    notes: list[str] = []
    seal = _write_seal(plan, root, [key for key, _size, _sha in written.on_disc], reporter, client, moment, notes,
                       encryption)
    _copy_tools(root, encrypted)
    with_catalog = catalog is not None and bool(catalog.records)
    if with_catalog:
        catalog.export(root / layout.CATALOG_DIR,  # type: ignore[union-attr]
                       recipients=encryption.recipients if encryption else None)
    if encryption is not None:
        layout.write_file(root / layout.KEY_FILE, encryption.key_file(created))
    info = {
        "format": layout.FORMAT,
        "label": label,
        "created": created,
        "generator": f"{__app_name__} {__version__}",
        "source": plan.source or {"kind": "version", "version": plan.version},
        "set": ({"id": set_id, "disc": plan.position[0], "discs": plan.position[1]}
                if plan.position is not None else None),
        "files": len(written.on_disc),
        "bytes": written.data_bytes,
        "data": layout.DATA_DIR,
        "tar": written.tars,
        "parts": _parts_section(plan, written, suffix),
        "sums": layout.SUMS_NAME,
        "seal": seal,
        "par2": ({"dir": layout.PAR2_DIR, "redundancy": redundancy, "program": par2.PROGRAM,
                  "tools": layout.disc_path(layout.TOOLS_DIR, "par2")} if redundancy > 0 else None),
        "tools": layout.TOOLS_DIR,
        "catalog": layout.CATALOG_DIR if with_catalog else None,
        "encryption": info_section() if encrypted else None,
    }
    layout.write_info(root, info)
    # BOM i CRLF: Notatnik ze starszego Windows rozpozna wtedy UTF-8 i podział na wiersze
    text = readme.readme_text(info).replace("\n", "\r\n")
    layout.write_file(root / layout.README_NAME, text.encode("utf-8-sig"))

    sets = par2.plan_sets(layout.par2_inputs(root), redundancy)
    par2.create(root, sets, reporter)
    reporter.stage(tr("Płyta: pieczęć, opis i sumy kontrolne…"))
    try:
        layout.write_sums(root, written.known, cancel=lambda: reporter.cancelled)
    except ScanCancelled as exc:
        raise OperationCancelled(tr("Operacja przerwana przez użytkownika.")) from exc
    sums = hash_file(root / layout.SUMS_NAME)
    here = {key: (pieces[0][0].number, pieces[0][0].count) for key, pieces in written.parts.items()}
    return StagedDisc(root, info, info["files"], info["bytes"], written.on_disc, sums, notes, here)


def _parts_section(plan: DiscPlan, written: _Written, suffix: str) -> list[dict]:
    """Pliki podzielone na części w opisie płyty: każda część z numerem płyty zestawu.

    Suma całości tylko na płycie jawnej — na szyfrowanej sumy treści leżą wyłącznie
    w zaszyfrowanych dowodach plików.
    """
    section = []
    for key, size, sha in written.on_disc:
        if key not in written.parts:
            continue
        section.append({
            "path": key,
            "size": size,
            "sha256": None if suffix else sha,
            "parts": [{"file": layout.disc_path(layout.DATA_DIR, part.key_on_disc) + suffix, "disc": part.disc,
                       "offset": part.offset, "size": part.size} for part in plan.parts[key]],
        })
    return section


def _awkward_or_long(keys: Iterable[str], long_names: Collection[str], root_length: int, suffix: str) -> set[str]:
    """Pliki, które nie mogą leżeć luzem na płycie i idą do archiwum długich ścieżek.

    Nazwa dłuższa, niż mieści UDF; nazwa niewygodna w Windows (``nul``, ``notatka.``);
    pełna ścieżka w folderze płyty dłuższa niż ``MAX_PATH`` jednostek UTF-16 (par2.exe
    i Eksplorator); ścieżka na płycie dłuższa niż ``MAX_DISC_PATH_BYTES`` bajtów UTF-8
    (naprawa par2 w kopii płyty — sprawdzone 26.10.2026). ``suffix`` — ``.age`` na płycie
    szyfrowanej: wydłuża nazwę i ścieżkę każdego pliku.
    """
    keys = list(keys)
    packed = {key for key in keys if key in long_names} | set(layout.awkward_keys(keys))
    packed |= {key for key in keys if layout.too_long_names([key + suffix])}
    packed |= {key for key in keys if layout.path_too_long(layout.disc_path(layout.DATA_DIR, key) + suffix,
                                                            root_length)}
    return packed


def _tar_targets(plan: DiscPlan, root: Path, suffix: str) -> dict[str, str]:
    """Pliki w archiwach tar: klucz → archiwum na płycie (bez ``.age``).

    Pliki ze spakowanych folderów → ``data/<folder>.tar``. Do archiwum długich ścieżek idą
    pliki, które nie mogą leżeć luzem (:func:`_awkward_or_long`), i pliki, których ścieżka
    zderzyłaby się z archiwum albo z częścią dużego pliku — np. plik ``film.mov.001`` obok
    części pliku ``film.mov``.
    """
    packed = set(plan.packed)
    long_paths = layout.disc_path(layout.DATA_DIR, layout.LONG_PATHS_TAR)
    targets: dict[str, str] = {}
    loose: list[str] = []
    for item in plan.files:
        if item.key in plan.parts:
            continue
        folder = pack_folder(item.key, packed)
        if folder is not None:
            targets[item.key] = layout.disc_path(layout.DATA_DIR, folder + layout.TAR_SUFFIX)
        else:
            loose.append(item.key)
    reserved = {rel + suffix for rel in {long_paths, *targets.values()}}
    reserved |= {layout.disc_path(layout.DATA_DIR, part.key_on_disc) + suffix
                 for key in plan.parts for part in plan.parts_here(key)}
    aside = _awkward_or_long(loose, set(plan.long_names), layout.utf16_length(str(root)), suffix)
    for key in loose:
        rel = layout.disc_path(layout.DATA_DIR, key)
        if key in aside or rel + suffix in reserved or any(folder in reserved for folder in _folders(rel)):
            targets[key] = long_paths
    return targets


def _folders(path: str) -> Iterator[str]:
    """Foldery nad plikiem: ``a/b/c.txt`` → ``a``, ``a/b``."""
    end = path.find("/")
    while end != -1:
        yield path[:end]
        end = path.find("/", end + 1)


def _bad_part_names(plan: DiscPlan, root_length: int, suffix: str) -> list[str]:
    """Pliki podzielone, których części nie mogą leżeć na płycie pod swoją nazwą (części nie idą do tar)."""
    bad = []
    for key, pieces in plan.parts.items():
        names = [piece.key_on_disc + suffix for piece in pieces]
        if (layout.too_long_names(names) or layout.awkward_keys(names) or layout.unsafe_keys(names)
                or any(layout.path_too_long(layout.disc_path(layout.DATA_DIR, name), root_length) for name in names)):
            bad.append(key)
    return sorted(bad)


def _part_name_problem(keys: list[str]) -> str:
    return tr("Te pliki są większe niż płyta, a ich nazwa albo ścieżka jest za długa albo niedozwolona na płycie, "
              "więc nie da się ich podzielić na części: {files}. Wybierz pliki bez nich.").format(files=_names(keys))


def _check_free_space(plan: DiscPlan, root: Path, redundancy: int, encrypted: bool) -> None:
    """Na dysku z folderem płyty musi się zmieścić cała płyta (obraz ISO liczy się osobno)."""
    if any(f.size is None for f in plan.files):
        return  # bez hasła rozmiar części plików jest nieznany — zapis i tak poprosi o hasło
    need = estimate_bytes(plan, redundancy, encrypted=encrypted) * 105 // 100  # zapas na pliki robocze
    free = shutil.disk_usage(long_path(root)).free
    if free < need:
        raise DiscError(tr("Za mało miejsca na dysku z folderem płyty: potrzeba ok. {need} GB, wolne {free} GB.").format(
            need=f"{need / 1e9:.1f}", free=f"{free / 1e9:.1f}"))


def check_password(plan: DiscPlan, keyring: PasswordKeyring) -> None:
    """Hasło sprawdzone na dwóch najmniejszych zaszyfrowanych plikach, zanim ruszy zapis.

    Bez tego zły pierwszy plik wyglądałby jak złe hasło, a złe hasło kosztowałoby
    odszyfrowanie każdego pliku do końca, zanim tag GCM powie, że to na nic.
    """
    probes = sorted((f for f in plan.files if f.needs_password), key=lambda f: f.size or 0)[:2]
    errors: list[Exception] = []
    for item in probes:
        try:
            if item.kind == "chunked":
                chunks.read_recipe(item.stored, keyring)
            else:
                crypto.plaintext_sha256(item.stored, keyring)
            return
        except (crypto.CryptoError, OSError) as exc:
            errors.append(exc)
    if errors:
        raise DiscError(str(errors[0]))


def estimate_bytes(
    plan: DiscPlan, redundancy: int = par2.DEFAULT_REDUNDANCY, catalog: register.Register | None = None,
    encrypted: bool = False, earlier: Sequence[DiscPlan] = (),
) -> int:
    """Szacunek miejsca całej płyty w UDF: dane, pieczęć, narzędzia, katalog, opis, PAR2 i sumy.

    Do wyboru płyty i podziału na kilka płyt — zanim cokolwiek zostanie zapisane.
    Liczy z zapasem: plik ``SHA256SUMS`` i opis płyty przyjmujemy z górką, długości
    ścieżek w bajtach UTF-8 (tak leżą w plikach na płycie). Płyta szyfrowana: każdy
    plik age to nagłówek i 16 B na każde 64 KiB treści, plus program age w narzędziach.
    ``earlier`` — wcześniejsze płyty tego samego zestawu: do nagrania tej płyty trafią
    już do rejestru, więc i do jej katalogu.
    """
    if any(f.size is None for f in plan.files):
        raise DiscError(tr("Nie znam rozmiaru części plików — podaj hasło kopii, żeby policzyć miejsce na płycie."))
    files = data_files(plan)
    files += _seal_estimate(plan)
    files += _catalog_estimate(catalog, earlier)
    if encrypted:
        files = [(path + layout.AGE_SUFFIX, _age_size(size)) for path, size in files]
        files.append((layout.KEY_FILE, 1_024))
    tools = resource_path("assets", "disc-tools")
    files += [(layout.disc_path(layout.TOOLS_DIR, rel), os.stat(long_path(tools / rel)).st_size)
              for rel in _tool_files(encrypted)]
    split = [key for key in plan.parts if plan.parts_here(key)]
    described = sum(len(plan.parts[key]) for key in split)
    files += [(layout.README_NAME, 60_000 + 2_000 * len(split)),
              (layout.INFO_NAME, 8_000 + 300 * described + 200 * len(plan.packed))]
    sets = par2.plan_sets(files, redundancy)
    for item in sets:
        share = -(-item.estimate() // (item.recovery_files + 1))
        files += [(layout.disc_path(layout.PAR2_DIR, f"{item.name}.{n}.par2"), share)
                  for n in range(item.recovery_files + 1)]
    files.append((layout.SUMS_NAME, sum(70 + len(path.encode("utf-8")) for path, _size in files)))
    return layout.footprint(files)


def _age_size(size: int) -> int:
    """Plik age: nagłówek z jedną stanzą X25519 (ok. 170 B, liczymy 300), nonce i tagi kawałków."""
    return 300 + age.NONCE_SIZE + size + age.TAG_SIZE * max(1, -(-size // age.CHUNK_SIZE))


def _tool_files(encrypted: bool) -> list[str]:
    """Narzędzia na płytę (ścieżki względne w ``assets/disc-tools``); age tylko na płycie szyfrowanej."""
    rels = layout.walk(resource_path("assets", "disc-tools"))
    return sorted(rel for rel in rels if encrypted or not (rel.startswith("age/") or rel.startswith("src/age-")))


def _copy_tools(root: Path, encrypted: bool) -> None:
    tools = resource_path("assets", "disc-tools")
    for rel in _tool_files(encrypted):
        target = root / layout.TOOLS_DIR / rel
        Path(long_path(target.parent)).mkdir(parents=True, exist_ok=True)
        shutil.copy2(long_path(tools / rel), long_path(target))


def _catalog_estimate(catalog: register.Register | None, earlier: Sequence[DiscPlan]) -> list[tuple[str, int]]:
    """Katalog płyt: rejestr i listy plików płyt z ``catalog`` oraz wcześniejszych płyt zestawu."""
    records = catalog.records if catalog is not None else []
    if not records and not earlier:
        return []
    document = len(catalog._document()) if catalog is not None else 100  # type: ignore[union-attr]
    # wpis płyty w register.json: etykieta, daty, sumy, źródło, pieczęć, zestaw — ok. 1 kB
    files = [(layout.disc_path(layout.CATALOG_DIR, register.REGISTER_NAME), document + 1_500 * len(earlier))]
    for record in records:
        source = catalog.folder / register.FILES_DIR / f"{record.label}.tsv"  # type: ignore[union-attr]
        with contextlib.suppress(OSError):
            files.append((layout.disc_path(layout.CATALOG_DIR, register.FILES_DIR, source.name),
                          os.stat(long_path(source)).st_size))
    for number, disc in enumerate(earlier, 1):
        files.append((layout.disc_path(layout.CATALOG_DIR, register.FILES_DIR, f"SGL-00000000-{number:03d}.tsv"),
                      disc.listing_bytes))
    return files


def _seal_estimate(plan: DiscPlan) -> list[tuple[str, int]]:
    if not plan.seal.kind:
        return []
    folder = version_folder(plan.root, plan.version)
    try:
        index = os.stat(long_path(folder / proof.INDEX_NAME)).st_size
    except OSError:
        index = 0
    entries = max(2, len(plan.files), index // 60)
    # wiersz dowodu: pola pliku (ok. 260 B) i krok drogi w drzewie (ok. 87 B — liczymy 95)
    line = 300 + 95 * math.ceil(math.log2(entries))
    seal = layout.SEAL_DIR
    return [
        (layout.disc_path(seal, layout.INDEX_FILE), index),
        (layout.disc_path(seal, layout.STATEMENT_FILE), 256),
        (layout.disc_path(seal, layout.STATEMENT_FILE + layout.BEATPROOF_SUFFIX), 8_000),
        # dwa potwierdzenia ze ścieżką do 64 kroków, kwit i przepis — najwyżej ok. 16 kB
        (layout.disc_path(seal, layout.STATEMENT_FILE + layout.COSIGN_SUFFIX), 32_000),
        (layout.disc_path(seal, layout.FILE_PROOFS_FILE),
         sum(line + 2 * len(f.key.encode("utf-8")) for f in plan.files)),
    ]


def _is_empty(folder: Path) -> bool:
    try:
        with os.scandir(long_path(folder)) as entries:
            return next(entries, None) is None
    except FileNotFoundError:
        return True


@dataclass
class _Written:
    """Pliki zapisane w ``data/``."""

    #: ścieżka na płycie → SHA-256 pliku na płycie (do ``SHA256SUMS`` bez drugiego czytania)
    known: dict[str, str] = field(default_factory=dict)
    #: pliki wersji na płycie: klucz, rozmiar i SHA-256 treści (plik podzielony — całości)
    on_disc: list[tuple[str, int, str]] = field(default_factory=list)
    #: archiwa tar w opisie płyty
    tars: list[dict] = field(default_factory=list)
    #: części zapisane na tej płycie: klucz → (część, rozmiar treści)
    parts: dict[str, list[tuple[FilePart, int]]] = field(default_factory=dict)
    #: bajty treści na tej płycie (plik podzielony — tylko jego części z tej płyty)
    data_bytes: int = 0


def _export_files(
    plan: DiscPlan, root: Path, keyring: PasswordKeyring | None, reporter: Reporter, targets: dict[str, str],
    encryption: DiscEncryption | None = None,
) -> _Written:
    """Odtwarza pliki wersji w ``data/``; pliki z ``targets`` pakuje do archiwów tar, a z pliku
    podzielonego zapisuje części leżące na tej płycie.

    Na płycie szyfrowanej pliki czekające na tar leżą w folderze roboczym zaszyfrowane
    jednorazowym kluczem z pamięci programu.
    """
    recipients = encryption.recipients if encryption is not None else None
    suffix = layout.AGE_SUFFIX if encryption is not None else ""
    staging = age.X25519Identity.generate() if encryption is not None else None
    try:
        store = chunks.ChunkStore(plan.root, keyring) if any(f.kind == "chunked" for f in plan.files) else None
    except crypto.CryptoError as exc:  # magazyn fragmentów sprawdza hasło od razu
        raise DiscError(str(exc)) from exc
    written = _Written()
    to_pack: dict[str, list[tuple[SourceFile, Path, int]]] = {}
    waiting = 0
    damaged: list[str] = []
    changed: list[str] = []
    locked: dict[str, list[str]] = {}
    total = len(plan.files)
    for number, item in enumerate(plan.files, 1):
        reporter.check_cancel()
        reporter.file(item.key, number, total)
        rel = layout.disc_path(layout.DATA_DIR, item.key)
        inside = contained_path(root / layout.DATA_DIR, item.key)  # druga zapora, po unsafe_keys
        if inside is None:
            raise DiscError(tr("Spis wersji zawiera ścieżki niedozwolone na płycie: {files}").format(files=item.key))
        pieces = plan.parts_here(item.key) if item.key in plan.parts else []
        tar = targets.get(item.key)
        if tar is not None:
            path = root / _PACKING_DIR / f"{waiting:06d}"
            waiting += 1
            seal_for = [staging.recipient()] if staging is not None else None
        else:
            path = inside.with_name(inside.name + suffix)
            seal_for = recipients
        try:
            Path(long_path(path.parent)).mkdir(parents=True, exist_ok=True)
            if pieces:
                digest, size, made = _export_parts(item, pieces, root, keyring, store, reporter, recipients, suffix)
            else:
                digest, size, disc_digest = _export(item, path, keyring, store, reporter, seal_for)
        except OperationCancelled:
            raise
        except OSError as exc:
            if _target_failed(exc, root):  # pełny dysk albo brak dostępu do folderu płyty — nie wina kopii
                raise DiscError(tr("Zapis w folderze płyty się nie udał: {error}").format(error=exc)) from exc
            held = exc.filename or item.stored  # przy pliku z fragmentów blokada dotyczy fragmentu
            if locks.is_lock_error(exc, held):  # plik kopii otwarty przez inny program
                locked[item.key] = locks.who_locks(held)
                continue
            log.warning("Płyta: %s nie do odtworzenia: %s", item.key, exc)
            damaged.append(item.key)
            continue
        except (crypto.CryptoError, ValueError) as exc:  # hasło sprawdzone wcześniej: to uszkodzenie
            log.warning("Płyta: %s nie do odtworzenia: %s", item.key, exc)
            damaged.append(item.key)
            continue
        if item.sha256 and (digest != item.sha256 or (item.size is not None and size != item.size)):
            damaged.append(item.key)
            continue
        if pieces and size != item.size:  # części liczone od rozmiaru z planu — inny rozmiar to inny plik
            damaged.append(item.key)
            continue
        # wersja bez pieczęci: wzorcem dla części jest suma całości z pierwszej płyty zestawu
        if pieces and not item.sha256 and plan.split_sums.setdefault(item.key, digest) != digest:
            changed.append(item.key)
            continue
        written.on_disc.append((item.key, size, digest))
        if pieces:
            written.parts[item.key] = [(piece, piece_size) for piece, piece_size, _sha in made]
            for piece, piece_size, piece_digest in made:
                part_rel = layout.disc_path(layout.DATA_DIR, piece.key_on_disc) + suffix
                with contextlib.suppress(OSError):
                    os.utime(long_path(root / part_rel), (item.mtime, item.mtime))
                written.known[part_rel] = piece_digest
                written.data_bytes += piece_size
            continue
        written.data_bytes += size
        if tar is not None:
            to_pack.setdefault(tar, []).append((item, path, size))
            continue
        with contextlib.suppress(OSError):
            os.utime(long_path(path), (item.mtime, item.mtime))
        written.known[rel + suffix] = disc_digest
    if changed:
        raise DiscError(tr("Te pliki zmieniły się od zapisu poprzedniej płyty zestawu, więc ich części nie "
                           "złożyłyby się w całość: {files}. Przygotuj zestaw od nowa.").format(files=_names(changed)))
    if damaged and plan.from_archive:  # plik zmienił się po oznakowaniu albo zniknął w trakcie
        raise DiscError(tr("Te pliki zmieniły się od utworzenia archiwum: {files}.").format(files=_names(damaged))
                        + " " + tr("Utwórz nowe archiwum z obecnych plików."))
    if damaged:
        raise DiscError(
            tr("Tych plików nie da się odtworzyć z kopii w postaci zgodnej ze spisem wersji: {files}").format(
                files=_names(damaged))
        )
    if locked and plan.from_archive:
        raise DiscError(tr("Tych plików nie da się teraz odczytać, bo są otwarte w innym programie: {files}. "
                           "Zamknij ten program i spróbuj ponownie.").format(files=locks.describe(locked)))
    if locked:
        raise DiscError(tr("Tych plików z kopii nie da się teraz odczytać, bo są otwarte w innym programie: "
                           "{files}. Zamknij ten program i spróbuj ponownie.").format(files=locks.describe(locked)))
    long_paths = layout.disc_path(layout.DATA_DIR, layout.LONG_PATHS_TAR)
    for tar in sorted(to_pack, key=lambda rel: (rel != long_paths, rel)):  # archiwum długich ścieżek pierwsze
        folder = None if tar == long_paths else tar[len(layout.DATA_DIR) + 1: -len(layout.TAR_SUFFIX)]
        written.known[tar + suffix], entry = _write_tar(root, tar + suffix, to_pack[tar], reporter, recipients,
                                                        staging)
        written.tars.append({**entry, "folder": folder} if folder is not None else entry)
    if to_pack:
        shutil.rmtree(long_path(root / _PACKING_DIR))
    return written


#: Błędy zapisu po stronie folderu płyty: dysk pełny (ENOSPC, Windows 39 i 112), plik za duży.
_FULL_DISK = {errno.ENOSPC, errno.EFBIG}
_FULL_DISK_WINDOWS = {39, 112}


def _target_failed(exc: OSError, root: Path) -> bool:
    if exc.errno in _FULL_DISK or getattr(exc, "winerror", None) in _FULL_DISK_WINDOWS:
        return True
    name = str(exc.filename or "")
    return any(name == base or name.startswith(base.rstrip(os.sep) + os.sep) for base in (str(root), long_path(root)))


def _write_tar(
    root: Path, rel: str, entries: list[tuple[SourceFile, Path, int]], reporter: Reporter,
    recipients: list[age.X25519Recipient] | None = None, staging: age.X25519Identity | None = None,
) -> tuple[str, dict]:
    """Archiwum tar ``rel`` (pax: pełne ścieżki UTF-8 bez limitu długości) z plikami z ``entries``.

    Plik roboczy znika zaraz po dopisaniu do archiwum — miejsce nie jest zajęte podwójnie.
    Na płycie szyfrowanej archiwum powstaje od razu w szyfrowaniu age (``….tar.age``),
    a pliki robocze odszyfrowuje jednorazowy klucz ``staging``. Zwraca SHA-256 archiwum
    na płycie i jego opis.
    """
    sink = DiscFile(root / rel, recipients)
    try:
        with tarfile.open(fileobj=sink, mode="w|", format=tarfile.PAX_FORMAT) as archive:  # type: ignore[call-overload]
            for item, path, size in entries:
                reporter.check_cancel()
                info = tarfile.TarInfo(item.key)
                info.size = size
                info.mtime = int(item.mtime)
                info.mode = 0o644
                with open(long_path(path), "rb") as handle:
                    archive.addfile(info, AgeFile(age.Reader(handle, [staging])) if staging is not None else handle)
                os.remove(long_path(path))
        sink.commit()
    except BaseException:
        sink.discard()
        raise
    return sink.disc_digest.hexdigest(), {"path": rel, "files": len(entries)}


def _export(
    item: SourceFile,
    target: Path,
    keyring: PasswordKeyring | None,
    store: chunks.ChunkStore | None,
    reporter: Reporter,
    recipients: list[age.X25519Recipient] | None = None,
) -> tuple[str, int, str]:
    """Jeden plik na płycie — w zwykłej postaci albo zaszyfrowany age do ``recipients``.

    Zwraca (SHA-256 treści, rozmiar treści, SHA-256 pliku na płycie). Sumy liczone przy
    zapisie — bez drugiego czytania pliku; plik docelowy powstaje dopiero po sprawdzeniu
    tagu kopii szyfrowanej albo sumy pliku złożonego z fragmentów.
    """
    sink = DiscFile(target, recipients)
    try:
        digest = _pour(item, sink, keyring, store, reporter) or sink.plain_digest.hexdigest()
        sink.commit()
    except BaseException:
        sink.discard()
        raise
    return digest, sink.size, sink.disc_digest.hexdigest()


def _pour(
    item: SourceFile, out: DiscFile | _Splitter, keyring: PasswordKeyring | None, store: chunks.ChunkStore | None,
    reporter: Reporter,
) -> str | None:
    """Treść pliku z kopii do ``out``: odszyfrowana z CVLT, złożona z fragmentów albo wprost.

    Zwraca sumę z przepisu pliku złożonego z fragmentów (``restore_into`` ją sprawdził);
    ``None`` — sumę treści liczy ``out``.
    """
    def cancel() -> bool:
        return reporter.cancelled

    if item.kind != "chunked" and crypto.is_encrypted_file(item.stored):
        # po treści, nie po postaci z nazwy: w kopiach, w których zmieniano szyfrowanie (do 3.0.0),
        # nazwa pliku nie zawsze pasuje do treści — na płytę nie mogą trafić zaszyfrowane bajty
        if keyring is None:
            raise DiscError(tr("Plik {key} jest w kopii zaszyfrowany: podaj hasło do kopii.").format(key=item.key))
        crypto.decrypt_into(item.stored, out, keyring, progress=reporter.advance, cancel=cancel)
        return None
    if item.kind != "chunked":
        with open(long_path(item.stored), "rb") as source:
            while chunk := source.read(COPY_CHUNK):
                reporter.check_cancel()
                out.write(chunk)
                reporter.advance(len(chunk))
        return None
    recipe = chunks.read_recipe(item.stored, keyring)
    chunks.restore_into(recipe, store, out, reporter.advance, cancel)  # type: ignore[arg-type]
    return recipe.sha256


class _Splitter:
    """Cały plik czytany po kolei; do części z tej płyty trafiają tylko ich bajty, a suma liczona jest z całości."""

    def __init__(self, sinks: list[tuple[FilePart, DiscFile]]) -> None:
        self.digest = hashlib.sha256()
        self.size = 0
        self._sinks = sinks

    def write(self, data: bytes) -> int:
        start, end = self.size, self.size + len(data)
        view = memoryview(data)
        for piece, sink in self._sinks:
            low, high = max(start, piece.offset), min(end, piece.offset + piece.size)
            if low < high:
                sink.write(bytes(view[low - start: high - start]))
        self.digest.update(data)
        self.size = end
        return len(data)


def _export_parts(
    item: SourceFile, pieces: list[FilePart], root: Path, keyring: PasswordKeyring | None,
    store: chunks.ChunkStore | None, reporter: Reporter, recipients: list[age.X25519Recipient] | None, suffix: str,
) -> tuple[str, int, list[tuple[FilePart, int, str]]]:
    """Części pliku podzielonego leżące na tej płycie (``data/<plik>.001``…), każda osobno
    zaszyfrowana, gdy podano ``recipients``.

    Plik czytany w całości — suma całości porównana ze spisem przy każdej płycie z częścią
    tego pliku, więc części z różnych płyt pochodzą z tej samej treści. Zwraca (SHA-256
    całości, rozmiar całości, [(część, rozmiar części, SHA-256 pliku części na płycie)]).
    """
    sinks: list[tuple[FilePart, DiscFile]] = []
    try:
        for piece in pieces:
            sinks.append((piece, DiscFile(root / layout.DATA_DIR / (piece.key_on_disc + suffix), recipients)))
        splitter = _Splitter(sinks)
        digest = _pour(item, splitter, keyring, store, reporter) or splitter.digest.hexdigest()
        for _piece, sink in sinks:
            sink.commit()
    except BaseException:
        for _piece, sink in sinks:
            sink.discard()
        raise
    return digest, splitter.size, [(piece, sink.size, sink.disc_digest.hexdigest()) for piece, sink in sinks]


def _names(keys: list[str], limit: int = 5) -> str:
    shown = ", ".join(keys[:limit])
    return shown + (f" (+{len(keys) - limit})" if len(keys) > limit else "")


def _index_mismatch() -> str:
    return tr("Spis wersji nie zgadza się z jej pieczęcią, więc z tej wersji nie da się przygotować płyty. "
              "Sprawdź wersję audytem treści.")


# ------------------------------------------------------------------ pieczęć


def _write_seal(
    plan: DiscPlan, root: Path, keys: list[str], reporter: Reporter, client: proof.BeatTimeClient | None,
    moment: float, notes: list[str], encryption: DiscEncryption | None = None,
) -> dict | None:
    """Kopiuje pieczęć wersji do ``seal/``, dopisuje dowody plików z płyty i podpisy „2 z 3”.

    Płyta szyfrowana: spis wersji i dowody plików zaszyfrowane (zawierają sumy treści);
    oświadczenie, potwierdzenie i podpisy jawne — nie zdradzają treści. Przy pieczęci sprzed
    3.0 oznakowany jest sam spis: ``stamped`` to jego nazwa po odszyfrowaniu.
    """
    recipients = encryption.recipients if encryption is not None else None
    suffix = layout.AGE_SUFFIX if encryption is not None else ""
    if not plan.seal.kind:
        return None
    folder = version_folder(plan.root, plan.version)
    seal = proof.read_seal(folder)
    if seal is None:
        return None
    # stan z tej samej chwili co potwierdzenie zapisywane niżej — pieczęć mogła się w tle
    # uzupełnić od chwili planu (opis płyty mówiłby „czeka”, a .beatproof już by leżał)
    state = seal_info(folder)
    seal_dir = root / layout.SEAL_DIR
    index = Path(long_path(folder / proof.INDEX_NAME)).read_bytes()
    whole = len(set(keys)) == len(_parse_index(index))
    section: dict = {
        "kind": state.kind,
        "status": state.status,
        "digest": seal.digest,
        "stamped_utc": state.utc,
        "index": None,
        "beatproof": None,
        "cosign": None,
        "file_proofs": None,
        "proof_page": proof.BeatTimeClient().page_url(seal.digest),
    }
    # Przy części wersji pełny spis zdradzałby nazwy i sumy plików, których na płycie nie ma —
    # pliki płyty sprawdza wtedy dowód każdego z nich (droga do korzenia z oświadczenia).
    # Pieczęć sprzed 3.0 nie ma dowodów plików: bez spisu nie dałoby się jej sprawdzić.
    if whole or plan.seal.kind != "statement":
        if recipients:
            write_encrypted(seal_dir / (layout.INDEX_FILE + suffix), index, recipients)
        else:
            layout.write_file(seal_dir / layout.INDEX_FILE, index)
        section["index"] = layout.disc_path(layout.SEAL_DIR, layout.INDEX_FILE + suffix)
    if plan.seal.kind == "statement":
        statement = Path(long_path(folder / proof.STATEMENT_NAME)).read_bytes()
        stamped = layout.STATEMENT_FILE
        layout.write_file(seal_dir / stamped, statement)
        _write_lines(seal_dir / (layout.FILE_PROOFS_FILE + suffix), proof_lines(seal, statement, index, keys),
                     reporter, recipients)
        section["file_proofs"] = layout.disc_path(layout.SEAL_DIR, layout.FILE_PROOFS_FILE + suffix)
    else:
        stamped = layout.INDEX_FILE
    section["stamped"] = layout.disc_path(layout.SEAL_DIR, stamped)
    if seal.status in ("stamped", "signed") and seal.receipt:
        beatproof = fileproof.beatproof_from_receipt(
            seal.digest, seal.receipt, f"{__app_name__} {__version__}", file_name=stamped)
        name = stamped + layout.BEATPROOF_SUFFIX
        layout.write_file(seal_dir / name, json.dumps(beatproof, indent=1, ensure_ascii=False).encode("utf-8"))
        section["beatproof"] = layout.disc_path(layout.SEAL_DIR, name)
    if client is not None and state.status != "pending":
        section["cosign"] = _write_cosign(seal_dir, stamped, seal.digest, client, moment, notes)
    return section


def _write_cosign(
    seal_dir: Path, stamped: str, digest: str, client: proof.BeatTimeClient, moment: float, notes: list[str],
) -> str | None:
    """Podpisy „2 z 3” obok ``.beatproof``: kwit dziennika i potwierdzenia strażników.

    Pobierane wyłącznie po skrócie pieczęci (jak na stronie /proof/) i sprawdzane tutaj
    kluczami wpisanymi w program. Na płytę trafiają tylko zgodne podpisy — dowód zostaje
    sprawdzalny, nawet gdyby serwera Sigelith kiedyś nie było.
    """
    try:
        receipt, response = cosign.fetch(client, digest)
    except proof.ProofError as exc:
        notes.append(tr("Podpisów strażników dziennika nie udało się pobrać ({error}) — płyta ma pieczęć "
                        "bez nich.").format(error=exc))
        return None
    check = cosign.check_stamp(digest, receipt, response)
    if check.failed:
        wrong = [str(s.name) for s in check.signers if not s.ok and s.code not in ("pending", "missing")]
        log.critical("Płyta: niezgodne podpisy pod stempel %s: %s", digest, wrong)
        notes.append(tr("UWAGA: część podpisów pod stempel pobranych z Sigelith się nie zgadza ({names}) — "
                        "na płytę trafiły tylko zgodne. Sprawdź stempel na stronie {page}").format(
            names=", ".join(wrong), page=client.page_url(digest)))
    elif not check.ok:
        notes.append(tr("Stempel ma na razie {valid} z 3 podpisów — strażnicy dziennika podpisują go zwykle "
                        "w ciągu minuty. Płytę można przygotować ponownie później.").format(valid=check.valid))
    fetched = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment))
    document = cosign.proof_document(check, receipt, response, f"{__app_name__} {__version__}", fetched)
    if document is None:
        return None
    name = stamped + layout.COSIGN_SUFFIX
    layout.write_file(seal_dir / name, json.dumps(document, indent=1, ensure_ascii=False).encode("utf-8"))
    return layout.disc_path(layout.SEAL_DIR, name)


def _write_lines(
    path: Path, lines: Iterable[str], reporter: Reporter, recipients: list[age.X25519Recipient] | None = None,
) -> None:
    """Zapis wiersz po wierszu (UTF-8, LF) przez plik roboczy, opcjonalnie szyfrowany age;
    przerwanie sprawdzane co tysiąc wierszy."""
    Path(long_path(path.parent)).mkdir(parents=True, exist_ok=True)
    sink = DiscFile(path, recipients)
    try:
        batch: list[str] = []
        for number, line in enumerate(lines):
            if number % 1000 == 0:
                reporter.check_cancel()
                sink.write("".join(batch).encode("utf-8"))
                batch.clear()
            batch.append(line + "\n")
        sink.write("".join(batch).encode("utf-8"))
        sink.commit()
    except BaseException:
        sink.discard()
        raise


def proof_lines(seal: proof.Seal, statement: bytes, index: bytes, keys: Iterable[str]) -> Iterator[str]:
    """Wiersze ``file-proofs.jsonl``: droga w drzewie plików wersji dla każdego klucza.

    Drzewo liczone raz dla całej wersji — dowody wszystkich plików płyty kosztują
    tyle, co jedno drzewo, a nie tyle drzew, ile jest plików. Wiersze powstają po
    jednym (generator): przy milionie plików gotowa lista zajmowała ok. 9 GB pamięci.
    """
    parsed = fileproof.parse_statement(statement)
    entries = sorted(_parse_index(index))
    if (parsed is None or proof.digest_of(statement) != seal.digest
            or proof.digest_of(proof.version_index(entries)) != parsed["index"]):
        raise DiscError(_index_mismatch())
    seed = bytes.fromhex(seal.salt_seed)
    ordered, leaves = fileproof.leaves_for(entries, seed)
    levels = fileproof.merkle_levels(leaves)
    if levels[-1][0].hex() != parsed["root"] or len(leaves) != parsed["files"]:
        raise DiscError(_index_mismatch())
    position = {key: number for number, key in enumerate(ordered)}
    for key in sorted(keys):
        number = position[key]
        _key, size, sha = entries[number]
        yield json.dumps({
            "path": key,
            "size": size,
            "sha256": sha,
            "salt": fileproof.file_salt(seed, key).hex(),
            "path_sha256": fileproof.path_digest(key).hex(),
            "merkle_path": fileproof.path_from_levels(levels, number),
        }, ensure_ascii=False, separators=(",", ":"))


def _parse_index(index: bytes) -> list[tuple[str, int, str]]:
    lines = index.decode("utf-8").split("\n")
    if not lines or lines[0] != proof.INDEX_HEADER:
        raise DiscError(_index_mismatch())
    entries = []
    for line in lines[1:]:
        if line:
            key, size, sha = line.rsplit("\t", 2)
            entries.append((key, int(size), sha))
    return entries


def file_proof_document(line: dict, statement: str, beatproof: dict | None) -> dict:
    """Pełny dowód ``sigelith-file-proof-v1`` z wiersza ``file-proofs.jsonl`` — jak z ``fileproof.build``."""
    parsed = fileproof.parse_statement(statement)
    if parsed is None:
        raise ValueError("bad seal statement")
    key = str(line["path"])
    return {
        "format": fileproof.FORMAT,
        "generator": f"{__app_name__} {__version__}",
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "file": {"name": key.rsplit("/", 1)[-1], "size": int(line["size"]), "sha256": str(line["sha256"]),
                 "path": key},
        "leaf": {"salt": str(line["salt"]), "path_sha256": str(line["path_sha256"])},
        "files_root": parsed["root"],
        "files": parsed["files"],
        "merkle_path": list(line["merkle_path"]),
        "statement": statement,
        "beatproof": beatproof,
        "how_to_verify": fileproof.HOW_TO_VERIFY,
    }
