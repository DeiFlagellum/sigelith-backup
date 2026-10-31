"""Zestaw płyt: podział zawartości na płyty, części plików większych niż płyta, foldery w tar.

Planista dostaje plan całej zawartości (wersja kopii — :func:`export.plan_version`, archiwum
ad hoc — :func:`archive.plan_archive`) i pojemność płyty, a oddaje plany kolejnych płyt, gotowe
dla :func:`export.stage`. Każda płyta zestawu jest samodzielna: własne sumy, dane naprawcze
PAR2, pieczęć z dowodami swoich plików, narzędzia i opis — da się ją odczytać, sprawdzić
i naprawić bez pozostałych.

1. **Części.** Plik większy niż pusta płyta dzielimy na równe części ``plik.001``, ``plik.002``…,
   każdą na innej płycie, po kolei. Żadnego innego pliku nie dzielimy między płyty.
2. **Foldery w tar.** Przy mnóstwie drobnych plików opisy PAR2 i wpisy UDF ważą więcej niż same
   pliki (200 tys. plików po 20 kB — sam PAR2 to 39% danych). Gdy ten narzut przekracza
   :data:`PACK_THRESHOLD` procent danych ponad nadmiarowość PAR2, foldery z drobnymi plikami idą do
   archiwów ``data/<folder>.tar`` z pełnymi ścieżkami — najpierw te, które kosztują najwięcej,
   aż narzut spadnie poniżej progu.
3. **Przydział.** Pliki w kolejności ścieżek — płyta to w przybliżeniu ciągły zakres folderów.
   Plik, który się nie mieści, czeka na następną płytę, a za nim mogą wejść mniejsze. Każdą płytę
   sprawdza :func:`export.estimate_bytes` — ten sam szacunek, który przed zapisem pilnuje miejsca.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ..i18n import tr
from . import DiscError, layout, par2, register
from .export import (
    TAR_END,
    DiscPlan,
    FilePart,
    SourceFile,
    _age_size,
    _bad_part_names,
    _names,
    _part_name_problem,
    estimate_bytes,
    pack_folder,
    tar_member_size,
)
from .media import SECTOR

#: Foldery idą do tar, gdy opisy PAR2 i wpisy UDF ważą więcej niż tyle procent danych ponad
#: nadmiarowość PAR2 — przy domyślnych 15% narzut ponad 25% danych (plan, punkt 17).
PACK_THRESHOLD = 10
#: Folder do tar: co najmniej tyle plików…
MIN_PACK_FILES = 16
#: …a archiwum najwyżej taka część płyty — z większego folderu pakujemy jego podfoldery.
PACK_SHARE = 8
#: Części dużych plików wyrównane do 1 MiB, z zapasem (4 MiB, najwyżej 0,1% płyty) na różnice
#: w opisie płyty: więcej części w opisie, inna długość nazwy pliku.
PART_ALIGN = 1024 * 1024
PART_MARGIN = 4 * 1024 * 1024
#: Przy wypełnianiu płyty: po tylu plikach z rzędu, które się nie zmieściły, płyta jest pełna.
MAX_MISSES = 64
#: Płyta, na której zostało więcej niż 1/SLACK pojemności, próbuje przyjąć kolejne pliki.
SLACK = 200
#: Najwięcej przeliczeń jednej płyty (dokładny szacunek po przybliżonym wypełnieniu).
MAX_ROUNDS = 6
#: Nazwy archiwów i części sprawdzamy na najdłuższym folderze roboczym, jaki przyjmie export.stage.
_ROOT_LENGTH = layout.MAX_ROOT
#: Początek ścieżki danych na płycie (klucze nie mają „/” na brzegach) — bez layout.disc_path w pętlach.
_DATA = layout.DATA_DIR + "/"


@dataclass
class DiscSet:
    """Plan zestawu: płyty w kolejności nagrywania (zawartość na jedną płytę — zestaw jednej płyty)."""

    discs: list[DiscPlan]
    #: szacunek miejsca każdej płyty (export.estimate_bytes) — nie większy niż ``capacity``
    estimates: list[int]
    capacity: int
    #: foldery spakowane do archiwów tar (na wszystkich płytach)
    packed: list[str] = field(default_factory=list)
    #: pliki podzielone na części
    split: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.discs)


@dataclass
class _Item:
    """Jednostka przydziału: plik, część pliku albo spakowany folder."""

    order: int
    key: str
    cost: int  # przybliżone miejsce na płycie, z PAR2, dowodami i wpisem w sumach
    files: list[SourceFile]
    part: FilePart | None = None
    folder: str | None = None


def _order(item: _Item) -> int:
    return item.order


def plan_discs(
    plan: DiscPlan, capacity: int, redundancy: int = par2.DEFAULT_REDUNDANCY,
    catalog: register.Register | None = None, encrypted: bool = False,
) -> DiscSet:
    """Plan zestawu płyt o pojemności ``capacity`` bajtów (``Media.usable`` albo wolne miejsce płyty
    w napędzie) z całej zawartości ``plan``.

    ``catalog`` — rejestr płyt, którego kopia trafi na każdą płytę (z wcześniejszymi płytami
    zestawu); ``encrypted`` — zestaw szyfrowany (pliki age i program age na każdej płycie). Płyty
    zapisuje :func:`export.stage` z tą samą nadmiarowością i szyfrowaniem, a dla płyt od drugiej
    z etykietą pierwszej jako ``set_id``.
    """
    if plan.unsafe:
        raise DiscError(tr("Spis wersji zawiera ścieżki niedozwolone na płycie: {files}").format(
            files=_names(plan.unsafe)))
    if plan.missing:
        raise DiscError(tr("W kopii brakuje plików ze spisu wersji: {files}").format(files=_names(plan.missing)))
    if any(f.size is None for f in plan.files):
        raise DiscError(tr("Nie znam rozmiaru części plików — podaj hasło kopii, żeby policzyć miejsce na płycie."))
    files = sorted(plan.files, key=lambda f: f.key)
    budget = _Budget(plan, files, capacity, redundancy, catalog, encrypted)
    limit = budget.part_limit()
    big = [f for f in files if (f.size or 0) > limit]
    budget.parts = {f.key: _split(f, limit) for f in big}
    suffix = layout.AGE_SUFFIX if encrypted else ""
    bad = _bad_part_names(DiscPlan(plan.root, plan.version, plan.seal, big, parts=budget.parts), _ROOT_LENGTH, suffix)
    if bad:
        raise DiscError(_part_name_problem(bad))
    small = [f for f in files if f.key not in budget.parts]
    excess = _loose_excess(small, budget)
    blocked = {folder for f in big for folder in _folders(f.key)}  # folder z częściami nie idzie do tar
    packed = _choose_packs(small, files, excess, blocked, budget)
    groups, estimates = _assign(_items(files, excess, set(packed), budget), budget)
    count = len(groups)
    discs = [budget.disc(chosen, number, count) for number, chosen in enumerate(groups, 1)]
    return DiscSet(discs, estimates, capacity, packed, sorted(budget.parts))


def _split(item: SourceFile, limit: int) -> list[FilePart]:
    """Równe części (wyrównane do :data:`PART_ALIGN`), każda nie większa niż ``limit``."""
    size = item.size or 0
    count = -(-size // limit)
    even = -(-size // count)
    piece = min(limit, -(-even // PART_ALIGN) * PART_ALIGN)
    count = -(-size // piece)
    return [FilePart(item.key, number + 1, count, number * piece, min(piece, size - number * piece), disc=0)
            for number in range(count)]


def _folders(key: str) -> Iterator[str]:
    """Foldery nad plikiem (albo nad folderem): ``a/b/c.txt`` → ``a``, ``a/b``."""
    end = key.find("/")
    while end != -1:
        yield key[:end]
        end = key.find("/", end + 1)


# ------------------------------------------------------------------- koszty


class _Budget:
    """Pojemność płyty, ustawienia zestawu i szacunki: przybliżone (do wypełniania) i dokładne."""

    def __init__(self, plan: DiscPlan, files: list[SourceFile], capacity: int, redundancy: int,
                 catalog: register.Register | None, encrypted: bool) -> None:
        self.plan = plan
        self.files = files
        self.capacity = capacity
        self.redundancy = redundancy
        self.catalog = catalog
        self.encrypted = encrypted
        self.suffix = layout.AGE_SUFFIX if encrypted else ""
        self.parts: dict[str, list[FilePart]] = {}
        self.split_sums: dict[str, str] = {}
        total = sum(f.size or 0 for f in files)
        # blok zwykłych plików i powtórzenia opisów w pełnym zestawie PAR2 (par2.plan_sets)
        self.block = par2._align(-(-min(total, capacity) // (par2.TARGET_SETS * par2.HUGE_BLOCKS)))
        recovery = -(-par2.MAX_BLOCKS * redundancy // 100) // par2.RECOVERY_FILES
        self.repeats = 1 + par2.RECOVERY_FILES * recovery.bit_length()
        # wiersz dowodu pliku: jak w export._seal_estimate
        self.proof_line = 300 + 95 * math.ceil(math.log2(max(2, len(files)))) if plan.seal.kind else 0

    def stored(self, size: int) -> int:
        return _age_size(size) if self.encrypted else size

    def cost(self, size: int, rel: str, keys: Iterable[str], excess: int | None = None) -> int:
        """Przybliżone miejsce pliku ``rel`` (bez ``.age``) o treści ``size`` z plikami wersji ``keys``."""
        path = rel + self.suffix
        stored = self.stored(size)
        if excess is None:
            block = max(self.block, par2._align(-(-stored // par2.HUGE_BLOCKS)))
            excess = _excess(stored, path, block, self.repeats, self.redundancy)
        proofs = sum(self.proof_line + 2 * len(key.encode("utf-8")) for key in keys) if self.proof_line else 0
        return stored + stored * self.redundancy // 100 + excess + proofs + 80 + len(path.encode("utf-8"))

    def disc(self, items: Sequence[_Item], number: int, count: int) -> DiscPlan:
        """Plan płyty ``number`` z ``count`` (``count`` 1 — płyta pojedyncza)."""
        files: list[SourceFile] = []
        parts: dict[str, list[FilePart]] = {}
        packed: list[str] = []
        for item in items:
            if item.part is not None:
                item.part.disc = number
                parts[item.key] = self.parts[item.key]
            if item.folder is not None:
                packed.append(item.folder)
            files += item.files
        files.sort(key=lambda f: f.key)
        keys = {f.key for f in files}
        return DiscPlan(self.plan.root, self.plan.version, self.plan.seal, files,
                        long_names=[key for key in self.plan.long_names if key in keys], source=self.plan.source,
                        packed=sorted(packed), parts=parts, position=(number, count) if count > 1 else None,
                        planned=(self.redundancy, self.encrypted), split_sums=self.split_sums)

    def estimate(self, items: Sequence[_Item], number: int, earlier: Sequence[DiscPlan]) -> int:
        plan = self.disc(items, number, max(number, 2))
        return estimate_bytes(plan, self.redundancy, self.catalog, self.encrypted, earlier)

    def part_limit(self) -> int:
        """Największa część pliku, która mieści się na płycie z opisem, pieczęcią, narzędziami
        i katalogem — także z listami plików wszystkich wcześniejszych płyt zestawu."""
        key = "x" * 200
        whole = [self.plan]

        def fits(size: int) -> bool:
            pieces = [FilePart(key, 1, 2, 0, size, 1), FilePart(key, 2, 2, size, size, 2)]
            probe = DiscPlan(self.plan.root, self.plan.version, self.plan.seal,
                             [SourceFile(key, Path(), "plain", 2 * size)], parts={key: pieces}, position=(1, 2))
            return estimate_bytes(probe, self.redundancy, self.catalog, self.encrypted, whole) <= self.capacity

        if not fits(0):
            raise DiscError(tr("Na płycie tej pojemności nie zmieszczą się nawet opis płyty, pieczęć i narzędzia."))
        low, high = 0, self.capacity
        while low < high:
            middle = (low + high + 1) // 2
            if fits(middle):
                low = middle
            else:
                high = middle - 1
        margin = min(PART_MARGIN, self.capacity // 1000)  # płyty testowe mają kilka MB
        if low <= margin:
            raise DiscError(tr("Na płycie tej pojemności nie zmieszczą się nawet opis płyty, pieczęć i narzędzia."))
        return low - margin


def _excess(size: int, path: str, block: int, repeats: int, redundancy: int) -> int:
    """Narzut pliku na płycie ponad treść i nadmiarowość PAR2: sektor wpisu UDF, nazwa w folderze,
    opis pliku w zestawie PAR2 powtarzany ``repeats`` razy, dopełnienie bloku i nagłówki pakietów."""
    name = path.rsplit("/", 1)[-1]
    udf = layout._round(max(size, 1)) - size + SECTOR + layout._FID + 2 * len(name)
    if redundancy <= 0 or size == 0:
        return udf
    blocks = par2._blocks(size, block)
    description = (216 + -(-len(path.encode("utf-8")) // 4) * 4 + 20 * blocks) * repeats
    return udf + description + (blocks * block - size + 68 * blocks) * redundancy // 100


def _loose_excess(files: list[SourceFile], budget: _Budget) -> dict[str, int]:
    """Narzut każdego pliku leżącego luzem, z zestawów PAR2 takich, jakie powstaną na płycie.

    Zestawy liczy :func:`par2.plan_sets` na plikach po kolei ścieżek, porcjami po pojemności
    płyty: drobne pliki trafiają do zestawów z małym blokiem i jednym plikiem naprawczym, więc ich
    opisy powtarzają się rzadziej niż w zestawach dużych plików.
    """
    excess: dict[str, int] = {}
    chunk: list[SourceFile] = []
    used = 0

    def flush() -> None:
        paths = {_DATA + f.key + budget.suffix: f for f in chunk}
        stored = [(path, budget.stored(f.size or 0)) for path, f in paths.items()]
        for path, size in stored:
            excess[paths[path].key] = _excess(size, path, 1, 0, 0)  # sam UDF
        for item in par2.plan_sets(stored, budget.redundancy):
            repeats = 1 + item.recovery_files * (item.recovery_blocks // item.recovery_files).bit_length()
            for path, size in item.files:
                excess[paths[path].key] = _excess(size, path, item.block_size, repeats, budget.redundancy)

    for f in files:
        if chunk and used + (f.size or 0) > budget.capacity:
            flush()
            chunk, used = [], 0
        chunk.append(f)
        used += f.size or 0
    if chunk:
        flush()
    return excess


# ----------------------------------------------------------------- foldery w tar


def _choose_packs(files: list[SourceFile], every: list[SourceFile], excess: dict[str, int], blocked: set[str],
                  budget: _Budget) -> list[str]:
    """Foldery do archiwów tar, gdy narzut plików luzem przekracza próg — najdroższe najpierw.

    Kandydat: co najmniej :data:`MIN_PACK_FILES` plików, archiwum najwyżej 1/:data:`PACK_SHARE`
    płyty, narzut folderu co najmniej dwa razy ponad próg (folder naprawdę z drobnymi plikami),
    zysk dodatni i nazwa archiwum, która niczego nie zasłoni. Z kandydatów zagnieżdżonych bierzemy
    najwyższy — jedno archiwum na cały folder zamiast wielu na podfoldery.
    """
    total = sum(f.size or 0 for f in files)
    over = sum(excess[f.key] for f in files) - total * PACK_THRESHOLD // 100
    if over <= 0:
        return []
    stats: dict[str, list[int]] = {}
    for f in files:
        size = f.size or 0
        member = tar_member_size(f.key, size) - size
        for folder in _folders(f.key):
            entry = stats.setdefault(folder, [0, 0, 0, 0])
            entry[0] += 1
            entry[1] += size
            entry[2] += excess[f.key]
            entry[3] += member
    taken = {f.key for f in every}
    taken |= {folder for f in every for folder in _folders(f.key)}
    gains: dict[str, int] = {}
    for folder, (count, size, loose, members) in stats.items():
        archive = size + members + TAR_END
        if (count < MIN_PACK_FILES or folder in blocked or archive > budget.capacity // PACK_SHARE
                or loose * 100 < size * 2 * PACK_THRESHOLD):
            continue
        rel = layout.disc_path(layout.DATA_DIR, folder + layout.TAR_SUFFIX)
        gain = loose - members - (budget.cost(archive, rel, ()) - budget.stored(archive) * (100 + budget.redundancy) // 100)
        if gain > 0 and _tar_allowed(folder, taken, budget.suffix):
            gains[folder] = gain
    chosen = []
    for folder in sorted((f for f in gains if not any(a in gains for a in _folders(f))), key=lambda f: (-gains[f], f)):
        if over <= 0:
            break
        chosen.append(folder)
        over -= gains[folder]
    return sorted(chosen)


def _tar_allowed(folder: str, taken: set[str], suffix: str) -> bool:
    """Archiwum ``<folder>.tar`` może leżeć na płycie: nazwa i ścieżka w granicach, nie zastępuje
    pliku ani folderu z kopii i nie jest archiwum długich ścieżek."""
    name = folder + layout.TAR_SUFFIX
    if name == layout.LONG_PATHS_TAR or {name, name + layout.AGE_SUFFIX} & taken:
        return False
    return not (layout.too_long_names([name + suffix]) or layout.awkward_keys([name])
                or layout.path_too_long(layout.disc_path(layout.DATA_DIR, name + suffix), _ROOT_LENGTH))


# ------------------------------------------------------------------- przydział


def _items(files: list[SourceFile], excess: dict[str, int], packed: set[str], budget: _Budget) -> list[_Item]:
    """Jednostki przydziału w kolejności ścieżek: pliki, części i spakowane foldery (w miejscu
    pierwszego pliku folderu)."""
    items: list[_Item] = []
    folders: dict[str, _Item] = {}
    sizes: dict[str, int] = {}
    for f in files:
        size = f.size or 0
        if f.key in budget.parts:
            for piece in budget.parts[f.key]:
                rel = layout.disc_path(layout.DATA_DIR, piece.key_on_disc)
                items.append(_Item(len(items), f.key, budget.cost(piece.size, rel, [f.key]), [f], part=piece))
            continue
        folder = pack_folder(f.key, packed)
        if folder is None:
            rel = _DATA + f.key
            items.append(_Item(len(items), f.key, budget.cost(size, rel, [f.key], excess[f.key]), [f]))
            continue
        if folder not in folders:
            folders[folder] = _Item(len(items), folder, 0, [], folder=folder)
            items.append(folders[folder])
            sizes[folder] = TAR_END
        folders[folder].files.append(f)
        sizes[folder] += tar_member_size(f.key, size)
    for folder, item in folders.items():
        rel = layout.disc_path(layout.DATA_DIR, folder + layout.TAR_SUFFIX)
        item.cost = budget.cost(sizes[folder], rel, [f.key for f in item.files])
    return items


def _fill(pending: list[_Item], room: int, placed: dict[str, int]) -> tuple[list[_Item], list[_Item]]:
    """Pliki po kolei, dopóki się mieszczą; plik za duży czeka, a za nim mogą wejść mniejsze.

    Część pliku wchodzi dopiero wtedy, gdy poprzednia leży na jednej z poprzednich płyt — części
    idą po kolei, każda na innej płycie.
    """
    chosen: list[_Item] = []
    rest: list[_Item] = []
    used = misses = 0
    for index, item in enumerate(pending):
        if misses >= MAX_MISSES:
            rest += pending[index:]
            break
        if item.part is not None and placed.get(item.key, 0) != item.part.number - 1:
            rest.append(item)
        elif used + item.cost <= room:
            chosen.append(item)
            used += item.cost
            misses = 0
        else:
            rest.append(item)
            misses += 1
    return chosen, rest


def _assign(items: list[_Item], budget: _Budget) -> tuple[list[list[_Item]], list[int]]:
    """Płyty po kolei: przybliżone wypełnienie, potem dokładny szacunek i poprawki w obie strony."""
    capacity = budget.capacity
    empty = budget.estimate([], 1, [])
    groups: list[list[_Item]] = []
    estimates: list[int] = []
    earlier: list[DiscPlan] = []
    placed: dict[str, int] = {}
    pending = items
    while pending:
        number = len(groups) + 1
        chosen, rest = _fill(pending, capacity - empty, placed)
        if not chosen:  # pierwszy czekający zawsze może wejść (części po kolei) i mieści się sam
            chosen, rest = [pending[0]], pending[1:]
        shrunk = False
        for _round in range(MAX_ROUNDS):
            exact = budget.estimate(chosen, number, earlier)
            if exact > capacity:
                if len(chosen) == 1:
                    raise DiscError(f"disc planner: {chosen[0].key} does not fit on an empty disc")
                dropped = []
                over = exact - capacity
                while len(chosen) > 1 and over > 0:
                    dropped.append(chosen.pop())
                    over -= dropped[-1].cost
                _unplace(dropped)
                rest = list(heapq.merge(sorted(dropped, key=_order), rest, key=_order))
                shrunk = True
                continue
            if shrunk or not rest or capacity - exact <= capacity // SLACK:
                break
            more, rest = _fill(rest, capacity - exact, placed)
            if not more:
                break
            chosen = list(heapq.merge(chosen, more, key=_order))
        else:
            exact = budget.estimate(chosen, number, earlier)
            while exact > capacity and len(chosen) > 1:
                _unplace([chosen[-1]])
                rest = list(heapq.merge([chosen.pop()], rest, key=_order))
                exact = budget.estimate(chosen, number, earlier)
            if exact > capacity:
                raise DiscError(f"disc planner: {chosen[0].key} does not fit on an empty disc")
        for item in chosen:
            if item.part is not None:
                placed[item.key] = item.part.number
        earlier.append(budget.disc(chosen, number, max(number, 2)))
        groups.append(chosen)
        estimates.append(exact)
        pending = rest
    if not groups:  # pusta zawartość: jedna płyta z samym opisem
        groups, estimates = [[]], [empty]
    return groups, estimates


def _unplace(items: Iterable[_Item]) -> None:
    """Część zdjęta z płyty przy poprawce nie należy już do żadnej płyty."""
    for item in items:
        if item.part is not None:
            item.part.disc = 0
