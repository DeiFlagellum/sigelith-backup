"""Dane naprawcze PAR2 na płycie: zestawy, tworzenie, sprawdzanie i naprawa.

PAR2 to otwarty format danych naprawczych (kody Reed-Solomona): z bloków naprawczych
da się odtworzyć uszkodzone fragmenty plików, dopóki uszkodzonych bloków jest mniej
niż naprawczych. Program par2 (par2cmdline-turbo, GPL-2.0-or-later) leży w paczce
programu i na każdej płycie — dla Windows, Linuksa i macOS, ze źródłami — więc płytę
naprawi się także bez tego programu.

Zestawy. W zestawie mieści się najwyżej 32 768 bloków, a plik zajmuje co najmniej
jeden; bloki naprawcze mają rozmiar bloku, więc przy dużym bloku każdy drobny plik
„kosztuje” cały blok danych naprawczych. Dlatego pliki dzielimy według wielkości:

* zwykłe — blok ok. 1/240 000 danych płyty, zestawy do 32 000 bloków (ok. 1/8 płyty);
* drobne (mniejsze niż zwykły blok) — blok 8 razy mniejszy;
* ogromne (więcej niż 30 000 zwykłych bloków) — każdy we własnym zestawie, z blokiem
  dobranym do niego.

W każdym zestawie 15% bloków naprawczych, rozłożonych równo na kilka plików: jedno
uszkodzone miejsce na płycie nie zabiera całej naprawy. Zestaw ``NNN`` to plik
``par2/NNN.par2`` i pliki ``par2/NNN.volXX+YY.par2``.

par2.exe nie obsługuje ścieżek dłuższych niż 260 znaków — uruchamiamy go w folderze
płyty na ścieżkach względnych, a pliki o za długich ścieżkach leżą w archiwum tar
(export.py).
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import subprocess
import threading
import time
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ..crypto import OperationCancelled
from ..engine import Reporter
from ..i18n import tr
from ..log import get_logger
from ..paths import long_path, resource_path
from ..snapshot import hash_file
from . import DiscError, layout

log = get_logger("disc.par2")

PROGRAM = "par2cmdline-turbo 1.5.0"
DEFAULT_REDUNDANCY = 15
#: Limit formatu to 32 768 bloków danych w zestawie; zapas na zaokrąglenia.
MAX_BLOCKS = 32_000
#: Plik większy niż tyle zwykłych bloków dostaje własny zestaw z większym blokiem.
HUGE_BLOCKS = 30_000
#: Mniej więcej tyle zestawów zwykłych plików na pełnej płycie.
TARGET_SETS = 8
#: Blok drobnych plików jest tyle razy mniejszy niż blok zwykłych.
SMALL_DIVISOR = 8
#: PAR2 wymaga wielokrotności 4 bajtów; wyrównujemy do sektora dysku.
BLOCK_ALIGN = 4096
#: Lista plików dla par2 — chwilowo w folderze płyty, nazwa tylko ASCII (zob. :func:`create`).
LIST_NAME = ".sigelith-par2-files.txt"
#: Folder, w którym powstają odtwarzane pliki naprawcze, zanim zastąpią stare.
REBUILD_DIR = ".sigelith-par2-new"
_SOURCE_COUNT = re.compile(rb"Source file count:\s*(\d+)")
#: Plików naprawczych na zestaw (par2 przyjmuje najwyżej 31). Każdy plik naprawczy powtarza
#: opis wszystkich plików zestawu (sumy każdego bloku) log2(bloków w pliku) razy — przy
#: 12 plikach na zestaw te powtórzenia kosztowały w symulacji pełnej płyty 2,5% danych,
#: przy 4 — 1,3%. Cztery pliki na zestaw to i tak kilkadziesiąt plików na pełnej płycie.
RECOVERY_FILES = 4
INDEX_PATTERN = re.compile(r"^\d{3}\.par2$")
_PERCENT = re.compile(rb"(\d{1,3}(?:\.\d+)?)%")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class Par2Set:
    name: str                     # "001" → par2/001.par2 i par2/001.volXX+YY.par2
    block_size: int
    files: list[tuple[str, int]]  # ścieżki na płycie z „/” i rozmiary
    source_blocks: int
    recovery_blocks: int
    recovery_files: int

    @property
    def index(self) -> str:
        return layout.disc_path(layout.PAR2_DIR, f"{self.name}.par2")

    @property
    def data_bytes(self) -> int:
        return sum(size for _path, size in self.files)

    def estimate(self) -> int:
        """Rozmiar plików zestawu — jak liczy go par2creator.cpp (par2cmdline-turbo 1.5.0).

        Pakiety krytyczne: główny (76 B + 16 B na plik), opis pliku (120 B + nazwa
        wyrównana do 4 B) i sumy bloków (80 B + 20 B na blok) — raz w pliku głównym,
        a w pliku naprawczym z ``c`` blokami ``c.bit_length()`` razy. Pakiet bloku
        naprawczego: 68 B + blok. Pakiet twórcy: do 128 B w każdym pliku.
        """
        return _estimate(_critical(self.files, self.block_size), self.block_size, self.recovery_blocks,
                         self.recovery_files)


def _critical(files: list[tuple[str, int]], block: int) -> int:
    """Pakiety krytyczne zestawu (zob. :meth:`Par2Set.estimate`) — nie zależą od plików naprawczych."""
    return 76 + 16 * len(files) + sum(
        120 + -(-len(path.encode("utf-8")) // 4) * 4 + 80 + 20 * _blocks(size, block) for path, size in files
    )


def _estimate(critical: int, block: int, recovery_blocks: int, recovery_files: int) -> int:
    per_file = recovery_blocks // recovery_files
    return critical + 128 + recovery_files * (per_file * (68 + block) + per_file.bit_length() * critical + 128)


def _blocks(size: int, block: int) -> int:
    return max(1, -(-size // block))


def _align(size: int) -> int:
    return max(BLOCK_ALIGN, -(-size // BLOCK_ALIGN) * BLOCK_ALIGN)


def plan_sets(files: Iterable[tuple[str, int]], redundancy: int = DEFAULT_REDUNDANCY) -> list[Par2Set]:
    """Podział plików płyty na zestawy PAR2 (pliki puste pomijamy — nie ma czego naprawiać)."""
    items = sorted((path, size) for path, size in files if size > 0)
    if not items or redundancy <= 0:
        return []
    total = sum(size for _path, size in items)
    normal = _align(-(-total // (TARGET_SETS * HUGE_BLOCKS)))
    small = _align(normal // SMALL_DIVISOR)
    huge_limit = HUGE_BLOCKS * normal
    groups: list[tuple[int, list[tuple[str, int]]]] = [
        (_align(-(-size // HUGE_BLOCKS)), [(path, size)]) for path, size in items if size > huge_limit
    ]
    groups += _split([item for item in items if normal <= item[1] <= huge_limit], normal)
    groups += _split([item for item in items if item[1] < normal], small)
    sets = []
    for number, (block, members) in enumerate(groups, 1):
        blocks = sum(_blocks(size, block) for _path, size in members)
        recovery = max(1, -(-blocks * redundancy // 100))
        sets.append(_best_layout(f"{number:03d}", block, members, blocks, recovery))
    return sets


def _best_layout(name: str, block: int, members: list[tuple[str, int]], blocks: int, recovery: int) -> Par2Set:
    """Najwięcej plików naprawczych (do RECOVERY_FILES), o ile kosztują najwyżej 15% więcej niż najmniej.

    Każdy plik naprawczy powtarza opis wszystkich plików zestawu; przy mnóstwie drobnych
    plików opisy ważą więcej niż bloki naprawcze (zestaw 17 tys. drobnych plików: PAR2 318%
    danych przy 4 plikach — przegląd stabilności 26.10.2026). Wtedy lepiej mniej plików.
    """
    critical = _critical(members, block)  # wspólne dla wszystkich układów — liczone raz
    options = []
    for count in sorted({min(n, recovery) for n in (RECOVERY_FILES, 2, 1)}, reverse=True):
        total = -(-recovery // count) * count  # równe pliki naprawcze (-u)
        options.append((Par2Set(name, block, members, blocks, total, count), _estimate(critical, block, total, count)))
    cheapest = min(size for _option, size in options)
    return next(option for option, size in options if size <= cheapest * 115 // 100)


def _split(items: list[tuple[str, int]], block: int) -> list[tuple[int, list[tuple[str, int]]]]:
    groups: list[tuple[int, list[tuple[str, int]]]] = []
    current: list[tuple[str, int]] = []
    used = 0
    for path, size in items:
        need = _blocks(size, block)
        if current and used + need > MAX_BLOCKS:
            groups.append((block, current))
            current, used = [], 0
        current.append((path, size))
        used += need
    if current:
        groups.append((block, current))
    return groups


# ------------------------------------------------------------------ program


def executable() -> Path:
    """par2 dla Windows x64 z paczki programu (na ARM64 działa w emulacji, jak cały program)."""
    return resource_path("assets", "disc-tools", "par2", "windows-x64", "par2.exe")


def create(root: Path, sets: list[Par2Set], reporter: Reporter, folder: str = layout.PAR2_DIR) -> None:
    """Tworzy pliki PAR2 wszystkich zestawów w ``folder`` (``par2/``); postęp w bajtach danych.

    Lista plików idzie przez plik o nazwie ASCII w folderze płyty, podany ścieżką
    względną: par2 otwiera plik listy w stronie kodowej ANSI, więc lista w %TEMP%
    użytkownika „Michał” albo „Jörg” była nie do otwarcia (sprawdzone 26.10.2026).
    Po każdym zestawie sprawdzamy, czy par2 objął wszystkie pliki — pliku, którego
    nie otworzy, po cichu nie bierze, a kończy się sukcesem.
    """
    if not sets:
        return
    (root / folder).mkdir(parents=True, exist_ok=True)
    listing = root / LIST_NAME
    try:
        for number, item in enumerate(sets, 1):
            reporter.check_cancel()
            reporter.stage(tr("Płyta: dane naprawcze PAR2, zestaw {number} z {count}…").format(
                number=number, count=len(sets)))
            # lista zamiast argumentów: wiersz poleceń Windows mieści ok. 32 000 znaków
            layout.write_file(listing, "".join(path + "\n" for path, _size in item.files).encode("utf-8"))
            code, output, counted = _run(
                [str(executable()), "create", f"-s{item.block_size}", f"-c{item.recovery_blocks}",
                 f"-n{item.recovery_files}", "-u", "-B.", layout.disc_path(folder, f"{item.name}.par2"),
                 f"@{LIST_NAME}"],
                root, reporter, item.data_bytes,
            )
            if code != 0:
                log.error("par2 create %s: kod %s\n%s", item.index, code, output)
                raise DiscError(tr("Nie udało się utworzyć danych naprawczych PAR2: {error}").format(
                    error=_last_line(output)))
            if counted != len(item.files):
                log.error("par2 create %s: %s z %s plików\n%s", item.index, counted, len(item.files), output)
                raise DiscError(tr("PAR2 objął {done} z {count} plików zestawu — dane naprawcze byłyby "
                                   "niepełne.").format(done=counted, count=len(item.files)))
    finally:
        with contextlib.suppress(OSError):
            os.remove(long_path(listing))


@dataclass
class Par2Check:
    """Wynik sprawdzenia albo naprawy: zestawy całe, do naprawy i nie do naprawy."""

    sets: int = 0
    intact: list[str] = field(default_factory=list)
    repairable: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Nic do naprawy — także gdy płyta nie ma danych naprawczych (0 zestawów)."""
        return not (self.repairable or self.lost)


def index_files(root: Path) -> list[str]:
    """Pliki główne zestawów (``par2/NNN.par2``) w kolejności numerów."""
    try:
        with os.scandir(long_path(root / layout.PAR2_DIR)) as entries:
            names = sorted(entry.name for entry in entries if INDEX_PATTERN.match(entry.name))
    except OSError:
        return []
    return [layout.disc_path(layout.PAR2_DIR, name) for name in names]


def verify(root: Path, reporter: Reporter) -> Par2Check:
    """Sprawdza pliki płyty (albo jej kopii) z danymi naprawczymi; niczego nie zapisuje."""
    result = Par2Check()
    indexes = index_files(root)
    result.sets = len(indexes)
    for number, index in enumerate(indexes, 1):
        reporter.check_cancel()
        reporter.stage(tr("Płyta: sprawdzanie danych naprawczych, zestaw {number} z {count}…").format(
            number=number, count=len(indexes)))
        code, output, _counted = _run([str(executable()), "verify", "-B.", index], root, reporter, 0)
        if code == 0:
            result.intact.append(index)
        elif code == 1:
            result.repairable.append(index)
        elif code == 2:  # uszkodzeń więcej niż danych naprawczych (albo plik nie do otwarcia)
            log.warning("par2 verify %s: kod %s\n%s", index, code, output)
            result.lost.append(index)
        else:
            raise _program_error(index, code, output)
    return result


def _program_error(index: str, code: int, output: str) -> DiscError:
    """Kody od 3 w górę to błąd programu (argumenty, wejście-wyjście, pamięć), nie stan płyty."""
    log.error("par2 %s: kod %s\n%s", index, code, output)
    return DiscError(tr("par2 zakończył się błędem (kod {code}): {error}").format(code=code, error=_last_line(output)))


#: Kopia płyty w folderze o ścieżce dłuższej niż tyle bajtów UTF-8 jest naprawiana przez krótką
#: literę dysku (``subst``): naprawiając plik, par2 zmienia jego nazwę i porównuje pełną ścieżkę
#: w bajtach UTF-8 z 260 (sprawdzone 26.10.2026), a ścieżki na płycie mają do 190 bajtów.
SHORT_ROOT = 60


@contextlib.contextmanager
def short_root(root: Path) -> Iterator[Path]:
    """Folder kopii płyty pod krótką ścieżką: wolna litera dysku przypisana poleceniem ``subst``
    na czas naprawy. Krótki folder (albo gdy ``subst`` się nie uda) — bez zmian."""
    if len(str(root).encode("utf-8")) <= SHORT_ROOT or os.name != "nt":
        yield root
        return
    letter = _free_letter()
    if letter is None or not _subst([f"{letter}:", str(root)]):
        log.warning("Naprawa w długim folderze %s — subst niedostępny", root)
        yield root
        return
    try:
        yield Path(f"{letter}:\\")
    finally:
        if not _subst([f"{letter}:", "/D"]):
            log.warning("Nie udało się zwolnić litery %s: po naprawie %s", letter, root)


def _free_letter() -> str | None:
    """Wolna litera dysku od końca alfabetu (litery napędów i udziałów zwykle są z początku)."""
    import ctypes

    used = ctypes.windll.kernel32.GetLogicalDrives()
    for letter in "ZYXWVUTSRQPONMLKJIHG":
        if not used & (1 << (ord(letter) - ord("A"))):
            return letter
    return None


def _subst(args: list[str]) -> bool:
    try:
        done = subprocess.run(["subst", *args], capture_output=True, text=True, creationflags=_NO_WINDOW, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("subst %s: %s", args, exc)
        return False
    if done.returncode != 0:
        log.warning("subst %s: kod %s %s", args, done.returncode, (done.stdout + done.stderr).strip())
    return done.returncode == 0


def repair(root: Path, reporter: Reporter) -> Par2Check:
    """Naprawia pliki w kopii płyty na dysku i sprząta kopie uszkodzonych plików („.1”).

    Kopia w długim folderze jest naprawiana przez krótką literę dysku (:func:`short_root`).
    """
    with short_root(root) as base:
        return _repair(base, reporter)


def _repair(root: Path, reporter: Reporter) -> Par2Check:
    before = set(layout.walk(root))
    result = Par2Check()
    indexes = index_files(root)
    result.sets = len(indexes)
    for number, index in enumerate(indexes, 1):
        reporter.check_cancel()
        reporter.stage(tr("Płyta: naprawa z danych naprawczych, zestaw {number} z {count}…").format(
            number=number, count=len(indexes)))
        code, output, _counted = _run([str(executable()), "repair", "-B.", index], root, reporter, 0)
        if code == 0:
            result.intact.append(index)
        elif code in (1, 2, 5):  # naprawa niemożliwa albo nieudana — uszkodzeń jest za dużo
            log.warning("par2 repair %s: kod %s\n%s", index, code, output)
            result.lost.append(index)
        else:
            raise _program_error(index, code, output)
    try:  # pliki płyty — nawet odtworzony „archiwum.001” to plik użytkownika, nie kopia par2
        listed = set(layout.read_sums(Path(long_path(root / layout.SUMS_NAME)).read_bytes()))
    except (OSError, ValueError):
        listed = set()
    for rel in set(layout.walk(root)) - before:
        found = re.search(r"\.\d+$", rel)  # par2 zostawia uszkodzony plik pod nazwą „plik.1”
        if (found and rel not in listed and rel != layout.SUMS_NAME
                and Path(long_path(root / rel[: found.start()])).is_file()):
            # pliki skopiowane z płyty mają atrybut „tylko do odczytu” (sprawdzone na obrazie
            # zamontowanym jak płyta) — par2 przemianowuje je bez kłopotu, usunąć trzeba odblokować
            os.chmod(long_path(root / rel), stat.S_IREAD | stat.S_IWRITE)
            Path(long_path(root / rel)).unlink()
    if not result.lost:
        _rebuild_recovery_files(root, reporter)
    return result


def _rebuild_recovery_files(root: Path, reporter: Reporter) -> None:
    """par2 nie naprawia własnych plików — po naprawie danych tworzymy je od nowa.

    Wynik par2 jest powtarzalny bajt w bajt (sprawdzone 26.10.2026), a zestawy wynikają
    z plików płyty, więc odtworzone pliki zgadzają się z ``SHA256SUMS`` — kopia płyty
    jest znów jej wierną repliką i nadaje się na płytę zastępczą.
    """
    try:
        sums = layout.read_sums(Path(long_path(root / layout.SUMS_NAME)).read_bytes())
        redundancy = int((layout.read_info(root).get("par2") or {}).get("redundancy") or 0)
    except (OSError, ValueError, TypeError):
        return
    recovery = {rel: digest for rel, digest in sums.items() if rel.startswith(layout.PAR2_DIR + "/")}
    damaged = [rel for rel, digest in recovery.items()
               if not Path(long_path(root / rel)).is_file() or hash_file(root / rel) != digest]
    if not damaged or redundancy <= 0:
        return
    # nowe pliki obok, w osobnym folderze — stare (choćby częściowo uszkodzone) znikają
    # dopiero po udanym utworzeniu nowych; gdyby par2 padł, kopia nie zostanie bez naprawy
    fresh = root / REBUILD_DIR
    shutil.rmtree(long_path(fresh), ignore_errors=True)
    try:
        create(root, plan_sets(layout.par2_inputs(root), redundancy), reporter, folder=REBUILD_DIR)
        for rel in layout.walk(root / layout.PAR2_DIR):
            path = root / layout.PAR2_DIR / rel
            os.chmod(long_path(path), stat.S_IREAD | stat.S_IWRITE)
            Path(long_path(path)).unlink()
        for rel in layout.walk(fresh):
            os.replace(long_path(fresh / rel), long_path(root / layout.PAR2_DIR / rel))
    finally:
        shutil.rmtree(long_path(fresh), ignore_errors=True)


def _run(args: list[str], cwd: Path, reporter: Reporter, total: int) -> tuple[int, str, int | None]:
    """Uruchamia par2 bez okna konsoli. Postęp („Processing: 38.8%”) → ``reporter.advance``.

    Zwraca (kod wyjścia, ostatnie wiersze wyjścia, liczbę plików ze „Source file count”).
    Wyjście czyta osobny wątek, a postęp do reportera przekazuje wątek wywołujący —
    ten sam, z którego reporter jest używany przy kopiowaniu plików.
    """
    try:
        process = subprocess.Popen(
            args, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, creationflags=_NO_WINDOW,
        )
    except OSError as exc:  # brak par2.exe w paczce, blokada przez program ochronny
        raise DiscError(tr("Nie udało się uruchomić programu par2: {error}").format(error=exc)) from exc
    tail: deque[str] = deque(maxlen=20)
    percent = [0.0]
    counted: list[int] = []

    def pump() -> None:
        pending = b""
        assert process.stdout is not None
        while chunk := process.stdout.read1(65536):
            pending += chunk
            *lines, pending = re.split(rb"[\r\n]", pending)
            for line in lines:
                found = _PERCENT.search(line)
                if found:
                    percent[0] = float(found.group(1))
                elif line.strip():
                    count = _SOURCE_COUNT.search(line)
                    if count:
                        counted.append(int(count.group(1)))
                    tail.append(line.decode("utf-8", "replace"))
        if pending.strip():
            tail.append(pending.decode("utf-8", "replace"))

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    reported = 0
    try:
        while process.poll() is None:
            if reporter.cancelled:
                raise OperationCancelled(tr("Operacja przerwana przez użytkownika."))
            done = int(total * min(percent[0], 100.0) / 100)
            if done > reported:
                reporter.advance(done - reported)
                reported = done
            time.sleep(0.1)
    finally:
        if process.poll() is None:  # przerwanie albo błąd w obsłudze postępu — par2 nie zostaje sierotą
            process.kill()
            process.wait()
        reader.join(timeout=5)
    if process.returncode == 0 and total > reported:
        reporter.advance(total - reported)
    return process.returncode, "\n".join(tail), (counted[-1] if counted else None)


def _last_line(output: str) -> str:
    lines = [line for line in output.splitlines() if line.strip()]
    return lines[-1] if lines else "?"
