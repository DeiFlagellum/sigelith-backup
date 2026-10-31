"""Układ płyty archiwalnej i pliki, które ją opisują (format ``sigelith-disc-v1``).

Układ::

    README.txt           opis płyty i odczytu ręcznego: PL, EN, DE (readme.py)
    SHA256SUMS           suma i ścieżka każdego pliku płyty w formacie sha256sum
    sigelith-disc.json   ten sam opis dla programów
    DISC-KEY.age         tylko płyta szyfrowana: klucz płyty zaszyfrowany hasłem (encryption.py)
    seal/                pieczęć Sigelith w formatach, które już sprawdzają
                         Sigelith Desktop i strona /proof/
    data/                pliki w układzie z kopii: <źródło>/<ścieżka>
    par2/                dane naprawcze PAR2
    catalog/             rejestr wcześniejszych płyt
    tools/               par2 i age dla Windows, Linuksa i macOS, ze źródłami

``SHA256SUMS`` powstaje na końcu i obejmuje wszystko poza sobą samym, także
``par2/``: wiersz to ``<suma>␣␣<ścieżka>`` (dwie spacje, ścieżka z ``/``, UTF-8
bez BOM), więc ``sha256sum -c SHA256SUMS`` działa wprost.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path

from ..paths import long_path
from ..snapshot import hash_file
from .media import SECTOR

FORMAT = "sigelith-disc-v1"
LABEL_PREFIX = "SGL"

README_NAME = "README.txt"
SUMS_NAME = "SHA256SUMS"
INFO_NAME = "sigelith-disc.json"
SEAL_DIR = "seal"
DATA_DIR = "data"
PAR2_DIR = "par2"
CATALOG_DIR = "catalog"
TOOLS_DIR = "tools"

#: Pliki pieczęci w ``seal/``. Oświadczenie i jego ``.beatproof`` to para, którą
#: przyjmuje strona /proof/ i Sigelith Desktop; przy pieczęci sprzed 3.0 oznakowany
#: jest sam spis, więc ``.beatproof`` leży obok ``INDEX.txt``.
STATEMENT_FILE = "SEAL-STATEMENT.txt"
INDEX_FILE = "INDEX.txt"
BEATPROOF_SUFFIX = ".beatproof"
#: Podpisy „2 z 3” obok ``.beatproof``: kwit dziennika i potwierdzenia strażników (cosign.py).
COSIGN_SUFFIX = ".cosign.json"
FILE_PROOFS_FILE = "file-proofs.jsonl"
#: Płyta szyfrowana (encryption.py): pliki age i klucz płyty zaszyfrowany hasłem płyty.
AGE_SUFFIX = ".age"
KEY_FILE = "DISC-KEY.age"

#: Najdłuższa nazwa pliku albo folderu (jeden człon ścieżki). UDF zapisuje nazwy ze
#: znakami spoza Latin-1 (ą, ł, ś…) w 16 bitach i mieści wtedy 127 znaków — tej
#: granicy trzymamy się dla każdej nazwy. Dłuższe nazwy trafiają do archiwum tar.
MAX_NAME = 127
#: Najdłuższa pełna ścieżka pliku w folderze roboczym płyty, w jednostkach UTF-16 (tak
#: liczy Windows). par2.exe i Eksplorator nie obsługują ścieżek dłuższych niż 260;
#: pliki, które by ją przekroczyły, trafiają do archiwum tar.
MAX_PATH = 250
#: Najdłuższa ścieżka pliku na płycie (``data/…``) w bajtach UTF-8. Naprawiając plik,
#: par2 zmienia jego nazwę i porównuje pełną ścieżkę w bajtach UTF-8 z 260 (sprawdzone
#: 26.10.2026) — zapas ok. 70 bajtów zostaje na folder, do którego ktoś skopiuje płytę.
MAX_DISC_PATH_BYTES = 190
#: Pliki i foldery robocze programu w folderze płyty — nie trafiają na płytę.
WORK_PREFIX = ".sigelith-"
#: Archiwum tar (pax, z pełnymi ścieżkami) w ``data/`` na pliki o za długich nazwach
#: albo ścieżkach. Rozpakowuje je ``tar -xf`` w Windows 10+, macOS i Linuksie.
LONG_PATHS_TAR = "LONG-PATHS.tar"
#: Folder z mnóstwem drobnych plików leży w archiwum ``<folder>.tar`` (sets.py), też z pełnymi ścieżkami.
TAR_SUFFIX = ".tar"
#: Folder roboczy płyty musi mieć krótką ścieżkę, inaczej za długie byłyby nawet
#: ścieżki opisu płyty i plików PAR2.
MAX_ROOT = 150

#: Narzut UDF niezależny od liczby plików: deskryptory wolumenu (z kopią zapasową),
#: kotwice, opis zbioru plików. Z dużym zapasem — to megabajty na płycie gigabajtów.
_FIXED_OVERHEAD = 2 * 1024 * 1024
#: Wpis pliku w folderze (File Identifier Descriptor) bez nazwy, z wyrównaniem.
_FID = 40


def label(day: datetime.date, number: int) -> str:
    """Etykieta wolumenu: data nagrania i globalny numer płyty, np. ``SGL-20261026-007``."""
    return f"{LABEL_PREFIX}-{day:%Y%m%d}-{number:03d}"


def disc_path(*parts: str) -> str:
    """Ścieżka na płycie, zawsze z ``/``."""
    return "/".join(p.strip("/") for p in parts if p)


# ------------------------------------------------------------ miejsce na płycie


def _round(size: int) -> int:
    return -(-size // SECTOR) * SECTOR


def footprint(files: Iterable[tuple[str, int]]) -> int:
    """Szacunek miejsca w UDF: dane wyrównane do sektora, wpis każdego pliku i folderu.

    ``files`` — pary (ścieżka na płycie z ``/``, rozmiar). Każdy plik zajmuje
    swoje dane zaokrąglone do sektora i sektor na wpis (File Entry); każdy folder —
    sektor na wpis i listę nazw. Przy dziesiątkach tysięcy drobnych plików to
    setki megabajtów, więc liczymy to, zamiast zgadywać.
    """
    total = _FIXED_OVERHEAD
    listing: dict[str, int] = defaultdict(int)
    known: set[str] = {""}

    def ensure(folder: str) -> None:
        while folder not in known:
            known.add(folder)
            parent, _, name = folder.rpartition("/")
            listing[parent] += _FID + 2 * len(name)
            folder = parent

    for path, size in files:
        total += _round(max(size, 1)) + SECTOR  # IMAPI daje sektor także pustemu plikowi
        parent, _, name = path.rpartition("/")
        ensure(parent)
        listing[parent] += _FID + 2 * len(name)
    # każdy folder: wpis + lista nazw (z wpisem rodzica)
    total += sum(SECTOR + _round(listing[folder] + _FID) for folder in known)
    return total


_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}
#: Znaki, które w ścieżce z kopii zdradzają próbę wyjścia poza folder albo strumień NTFS.
_DANGEROUS = set(":\\") | {chr(code) for code in range(32)}
#: Znaki niedozwolone w nazwach Windows — plik z Linuksa może je mieć, a na płycie
#: byłby nie do skopiowania Eksploratorem; taki plik idzie do archiwum tar.
_AWKWARD = set('<>"|?*')


def unsafe_keys(keys: Iterable[str]) -> list[str]:
    """Ścieżki, których nie wolno zapisać: wyjście poza folder, ścieżka bezwzględna, strumień NTFS.

    Spis wersji leży w katalogu kopii. Kto go podmieni razem z pieczęcią (która też leży
    lokalnie — podpis tygodnia sprawdzamy dopiero przy pełnej pieczęci), mógłby wpisać
    ``../../`` albo ``C:`` i kazać zapisać plik poza folderem roboczym płyty.
    """
    return [key for key in keys
            if any(not part or part in (".", "..") or set(part) & _DANGEROUS for part in key.split("/"))]


def awkward_keys(keys: Iterable[str]) -> list[str]:
    """Ścieżki bezpieczne, ale niewygodne w Windows: nazwy zastrzeżone (``nul``, ``CON.txt``),
    kropka albo spacja na końcu, znaki ``<>"|?*``. Na płycie trafiają do archiwum tar."""
    return [key for key in keys
            if any(set(part) & _AWKWARD or part != part.rstrip(". ") or part.split(".")[0].upper() in _RESERVED
                   for part in key.split("/"))]


def utf16_length(text: str) -> int:
    """Długość tak, jak liczy ją Windows (jednostki UTF-16 — emoji to dwie)."""
    return len(text.encode("utf-16-le")) // 2


def path_too_long(rel: str, root_length: int) -> bool:
    """Ścieżka na płycie (``data/…``) za długa: w folderze roboczym o ścieżce długości
    ``root_length`` przekroczy :data:`MAX_PATH` albo :data:`MAX_DISC_PATH_BYTES`."""
    return root_length + 1 + utf16_length(rel) > MAX_PATH or len(rel.encode("utf-8")) > MAX_DISC_PATH_BYTES


def too_long_names(keys: Iterable[str]) -> list[str]:
    """Ścieżki, w których któraś nazwa przekracza :data:`MAX_NAME` znaków UDF."""
    return [
        key for key in keys
        if any(len(part.encode("utf-16-le")) // 2 > MAX_NAME for part in key.split("/"))
    ]


# ------------------------------------------------------------- sumy kontrolne


def walk(root: Path) -> Iterator[str]:
    """Wszystkie pliki pod ``root`` jako ścieżki względne z ``/``."""
    stack = [""]
    while stack:
        rel = stack.pop()
        folder = root / rel if rel else root
        with os.scandir(long_path(folder)) as entries:
            for entry in entries:
                child = f"{rel}/{entry.name}" if rel else entry.name
                if entry.is_dir(follow_symlinks=False):
                    stack.append(child)
                else:
                    yield child


def par2_inputs(root: Path) -> list[tuple[str, int]]:
    """Pliki płyty objęte danymi naprawczymi: wszystko oprócz ``par2/``, ``SHA256SUMS``
    i plików roboczych programu (``.sigelith-…``), gdyby po przerwaniu zostały."""
    files = []
    for rel in walk(root):
        if rel == SUMS_NAME or rel.startswith((PAR2_DIR + "/", WORK_PREFIX)):
            continue
        files.append((rel, os.stat(long_path(root / rel)).st_size))
    return files


def write_sums(
    root: Path,
    known: Mapping[str, str] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> int:
    """Zapisuje ``SHA256SUMS`` dla wszystkich plików płyty poza nim samym.

    ``known`` — sumy policzone już przy zapisie (dane kopiowane z wersji), żeby nie
    czytać gigabajtów drugi raz. Zwraca liczbę plików w spisie.
    """
    known = known or {}
    lines = []
    for rel in sorted(walk(root)):
        if rel == SUMS_NAME:
            continue
        digest = known.get(rel) or hash_file(root / rel, cancel=cancel)
        lines.append(f"{digest}  {rel}\n")
    write_file(root / SUMS_NAME, "".join(lines).encode("utf-8"))
    return len(lines)


def read_sums(data: bytes) -> dict[str, str]:
    """``SHA256SUMS`` jako słownik ścieżka → suma (format ``sha256sum``)."""
    sums: dict[str, str] = {}
    for line in data.decode("utf-8").splitlines():
        if not line:
            continue
        digest, sep, rel = line.partition("  ")
        if not sep or len(digest) != 64:
            raise ValueError(f"bad SHA256SUMS line: {line[:80]!r}")
        sums[rel] = digest.lower()
    return sums


# ------------------------------------------------------------------- zapis


def write_file(path: Path, data: bytes) -> None:
    Path(long_path(path.parent)).mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(long_path(tmp), "wb") as handle:
            handle.write(data)
        os.replace(long_path(tmp), long_path(path))
    except BaseException:  # pełny dysk: nie zostawiamy „README.txt.tmp” w folderze płyty
        with contextlib.suppress(OSError):
            os.remove(long_path(tmp))
        raise


def write_info(root: Path, info: dict) -> None:
    write_file(root / INFO_NAME, (json.dumps(info, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def read_info(root: Path) -> dict:
    raw = json.loads(Path(long_path(root / INFO_NAME)).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise ValueError(f"not a {FORMAT} disc")
    return raw
