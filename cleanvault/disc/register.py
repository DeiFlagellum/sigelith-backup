"""Rejestr płyt archiwalnych — tylko u użytkownika (format ``sigelith-disc-register-v1``).

Rejestr mówi, jakie płyty istnieją, gdzie leżą, co na nich jest i kiedy były
sprawdzane. Do Sigelith nie trafia z niego nic. Żeby nie zginął razem z komputerem:

* po każdym przebiegu kopii leży też w katalogu kopii (folder ``Sigelith Discs``);
  w kopii szyfrowanej listy plików są zaszyfrowane jej hasłem, jawny jest tylko opis płyt;
* każda nowa płyta zabiera w ``catalog/`` rejestr wszystkich wcześniejszych.

Układ folderu (w danych programu, w katalogu kopii i w ``catalog/`` na płycie)::

    register.json             opis płyt: etykieta, numer, data, nośnik, sumy, pieczęć, zestaw, miejsce, sprawdzenia
    files/<etykieta>.tsv      pliki płyty: ścieżka⇥rozmiar⇥SHA-256 (jak spis wersji); część pliku
                              większego niż płyta: ścieżka⇥rozmiar⇥SHA-256 całości⇥numer/liczba części

Plik ``register.json`` zapisujemy atomowo, a poprzednią wersję zostawiamy jako
``register.json.bak`` — uszkodzony rejestr czyta się wtedy z kopii.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import crypto
from ..crypto import ENCRYPTED_SUFFIX, PasswordKeyring
from ..i18n import tr
from ..log import get_logger
from ..paths import DISCS_DIR, long_path
from . import DiscError, layout

log = get_logger("disc.register")

FORMAT = "sigelith-disc-register-v1"
REGISTER_DIR = DISCS_DIR
REGISTER_NAME = "register.json"
FILES_DIR = "files"
#: Płytę sprawdzamy co dwa lata (zalecenie z README płyty).
CHECK_INTERVAL_DAYS = 730
#: Etykieta trafia do nazwy pliku listy — z obcego rejestru (``catalog/`` z cudzej płyty)
#: mogłaby inaczej wskazać plik poza folderem rejestru.
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def valid_label(label: object) -> bool:
    return isinstance(label, str) and bool(_LABEL.match(label))


@dataclass
class DiscRecord:
    label: str
    number: int
    created: str                    # ISO 8601 UTC
    media: str                      # klucz z media.MEDIA albo opis napędu
    files: int
    bytes: int
    image_sha256: str = ""
    image_size: int = 0
    sums_sha256: str = ""           # SHA-256 pliku SHA256SUMS z płyty
    mdisc: bool = False
    source: dict = field(default_factory=dict)   # {"kind": "version", "version": …, "backup": …}
    seal: dict | None = None        # {"kind", "status", "digest"}
    set: dict | None = None         # {"id", "disc", "discs"}
    location: str = ""              # gdzie płyta leży — tekst użytkownika
    checks: list[dict] = field(default_factory=list)  # {"date", "ok", "summary"}

    @property
    def last_check(self) -> datetime.date:
        dates = [c["date"] for c in self.checks if c.get("date")] or [self.created[:10]]
        return datetime.date.fromisoformat(max(dates)[:10])

    @property
    def next_check(self) -> datetime.date:
        return self.last_check + datetime.timedelta(days=CHECK_INTERVAL_DAYS)

    @classmethod
    def from_dict(cls, raw: dict) -> DiscRecord:
        known = {name for name in cls.__dataclass_fields__}
        return cls(**{key: value for key, value in raw.items() if key in known})


class Register:
    """Rejestr w folderze (domyślnie w danych programu)."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.records: list[DiscRecord] = []
        #: płyty usunięte z rejestru: {"label", "number", "date"} — nie wracają przy ``merge``,
        #: a ich numerów nie dostaje następna płyta (``remove``)
        self.removed: list[dict] = []
        self.load()

    # -------------------------------------------------------- zapis i odczyt

    def load(self) -> None:
        for name in (REGISTER_NAME, REGISTER_NAME + ".bak"):
            path = self.folder / name
            if not Path(long_path(path)).exists():
                continue
            try:
                raw = json.loads(Path(long_path(path)).read_text(encoding="utf-8"))
                if raw.get("format") != FORMAT:
                    raise ValueError(f"not {FORMAT}")
                self.records = [DiscRecord.from_dict(item) for item in raw.get("discs", [])]
                self.removed = [item for item in raw.get("removed", []) if _removal(item)]
                return
            except (OSError, ValueError, TypeError, KeyError) as exc:
                log.error("Rejestr płyt %s nieczytelny: %s", path, exc)
        self.records = []

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / REGISTER_NAME
        if Path(long_path(target)).exists():
            os.replace(long_path(target), long_path(self.folder / (REGISTER_NAME + ".bak")))
        layout.write_file(target, self._document())

    def _document(self) -> bytes:
        payload: dict = {"format": FORMAT, "discs": [asdict(record) for record in self.records]}
        if self.removed:  # starsze wersje programu pomijają to pole
            payload["removed"] = self.removed
        return (json.dumps(payload, indent=1, ensure_ascii=False) + "\n").encode("utf-8")

    # ------------------------------------------------------------- płyty

    def next_number(self) -> int:
        numbers = [record.number for record in self.records] + [item["number"] for item in self.removed]
        return max(numbers, default=0) + 1

    def find(self, label: str) -> DiscRecord | None:
        return next((record for record in self.records if record.label == label), None)

    def add(self, record: DiscRecord, entries: Iterable[tuple[str, int, str]],
            parts: dict[str, tuple[int, int]] | None = None) -> None:
        """Dopisuje płytę i jej listę plików; etykieta musi być nowa. ``parts`` — pliki, których
        na płycie jest tylko część: klucz → (numer części, liczba części) (``StagedDisc.parts``)."""
        if not valid_label(record.label):
            raise DiscError(f"invalid disc label {record.label!r}")
        if self.find(record.label) is not None:
            raise DiscError(f"disc {record.label} is already registered")
        # płyta usunięta, a potem dopisana świadomie (np. odnaleziona i sprawdzona) wraca na stałe
        self.removed = [item for item in self.removed if item["label"] != record.label]
        parts = parts or {}
        self._write_rows(record.label, [(path, size, sha, _part_text(parts.get(path))) for path, size, sha in entries])
        self.records.append(record)
        self.records.sort(key=lambda r: r.number)  # płyty dopisane z nich samych przychodzą w dowolnej kolejności
        self.save()

    def remove(self, label: str, when: datetime.date | None = None) -> None:
        """Usuwa płytę z rejestru: zginęła albo zniszczała, albo obrazu ISO nigdy nie nagrano.

        Znika wpis i lista plików; zostaje znacznik z etykietą i numerem, żeby płyta nie wróciła
        przy wczytaniu starszej kopii rejestru (``merge``), a jej numer nie przypadł następnej
        płycie. Samej płyty to nie dotyczy.
        """
        record = self._get(label)
        self.records.remove(record)
        self.removed.append({"label": record.label, "number": record.number,
                             "date": (when or datetime.date.today()).isoformat()})
        self.save()
        with contextlib.suppress(OSError):
            os.remove(long_path(self.folder / FILES_DIR / f"{record.label}.tsv"))

    def set_location(self, label: str, location: str) -> None:
        record = self._get(label)
        record.location = location.strip()
        self.save()

    def record_check(self, label: str, ok: bool, summary: str, when: datetime.date | None = None) -> None:
        record = self._get(label)
        record.checks.append({"date": (when or datetime.date.today()).isoformat(), "ok": ok, "summary": summary})
        self.save()

    def due(self, today: datetime.date | None = None) -> list[DiscRecord]:
        """Płyty, którym minął termin sprawdzenia (co dwa lata od ostatniego)."""
        day = today or datetime.date.today()
        return [record for record in self.records if record.next_check <= day]

    def entries(self, label: str) -> list[tuple[str, int, str]]:
        """Pliki płyty: (klucz, rozmiar, SHA-256); plik podzielony — z rozmiarem i sumą całości."""
        return [(path, size, sha) for path, size, sha, _part in self._rows(label)]

    def parts(self, label: str) -> dict[str, tuple[int, int]]:
        """Pliki, których na płycie jest tylko część: klucz → (numer części, liczba części)."""
        return {path: _part_numbers(part) for path, _size, _sha, part in self._rows(label) if part}

    def search(self, text: str, limit: int = 200) -> list[tuple[str, str, str]]:
        """Pliki ze wszystkich płyt, których ścieżka zawiera ``text`` (bez względu na wielkość
        liter): (etykieta, klucz, część — ``"2/3"`` albo ``""``), najwyżej ``limit``."""
        needle = text.strip().casefold()
        found: list[tuple[str, str, str]] = []
        if not needle:
            return found
        for record in self.records:
            for path, _size, _sha, part in self._rows(record.label):
                if needle in path.casefold():
                    found.append((record.label, path, part))
                    if len(found) >= limit:
                        return found
        return found

    def locate(self, key: str) -> list[tuple[str, int, str, str]]:
        """Na których płytach leży plik o kluczu ``key``: (etykieta, rozmiar, SHA-256, część) —
        część ``"2/3"`` przy pliku większym niż płyta, ``""`` przy całym pliku."""
        found = []
        for record in self.records:
            for path, size, sha, part in self._rows(record.label):
                if path == key:
                    found.append((record.label, size, sha, part))
        return found

    def _rows(self, label: str) -> list[tuple[str, int, str, str]]:
        if not valid_label(label):
            return []
        path = self.folder / FILES_DIR / f"{label}.tsv"
        try:
            text = Path(long_path(path)).read_text(encoding="utf-8")
        except OSError:
            return []
        return _parse_rows(text, label)

    def _get(self, label: str) -> DiscRecord:
        record = self.find(label)
        if record is None:
            raise DiscError(f"disc {label} is not registered")
        return record

    def _write_rows(self, label: str, rows: Iterable[tuple[str, int, str, str]]) -> None:
        lines = "".join("\t".join((path, str(size), sha, *([part] if part else []))) + "\n"
                        for path, size, sha, part in sorted(rows))
        layout.write_file(self.folder / FILES_DIR / f"{label}.tsv", lines.encode("utf-8"))

    # -------------------------------------------------- kopie poza programem

    def export(self, target: Path, keyring: PasswordKeyring | None = None, recipients: list | None = None) -> None:
        """Kopia rejestru w ``target`` (katalog kopii albo ``catalog/`` na płycie).

        Przy kopii szyfrowanej (``keyring``) listy plików trafiają tam jako kontenery CVLT —
        w jawnej postaci zdradzałyby nazwy i sumy treści. Opis płyt zostaje jawny.
        Na płycie szyfrowanej (``recipients`` — klucz płyty age) cały katalog, także opis
        płyt z miejscami przechowywania, leży jako pliki ``.age``.
        Pliki, które się nie zmieniły, nie są przepisywane.
        """
        target = Path(target)
        if recipients:
            self._export_encrypted(target, recipients)
            return
        _write_if_changed(target / REGISTER_NAME, self._document())
        for record in self.records:
            if not valid_label(record.label):  # rejestr wczytany z dysku mógł zostać podmieniony
                continue
            source = self.folder / FILES_DIR / f"{record.label}.tsv"
            try:
                data = Path(long_path(source)).read_bytes()
            except OSError:
                continue
            name = f"{record.label}.tsv"
            if keyring is None:
                _write_if_changed(target / FILES_DIR / name, data)
            else:
                encrypted = target / FILES_DIR / (name + ENCRYPTED_SUFFIX)
                if not Path(long_path(encrypted)).exists():  # lista płyty się nie zmienia
                    layout.write_file(encrypted, crypto.encrypt_bytes(data, keyring))

    def _export_encrypted(self, target: Path, recipients: list) -> None:
        from .encryption import write_encrypted

        write_encrypted(target / (REGISTER_NAME + layout.AGE_SUFFIX), self._document(), recipients)
        for record in self.records:
            if not valid_label(record.label):
                continue
            source = self.folder / FILES_DIR / f"{record.label}.tsv"
            try:
                data = Path(long_path(source)).read_bytes()
            except OSError:
                continue
            Path(long_path(target / FILES_DIR)).mkdir(parents=True, exist_ok=True)
            write_encrypted(target / FILES_DIR / f"{record.label}.tsv{layout.AGE_SUFFIX}", data, recipients)

    def merge(self, folder: Path, keyring: PasswordKeyring | None = None) -> int:
        """Dołącza płyty z innej kopii rejestru (katalog kopii, ``catalog/`` z płyty).

        Nowe płyty dochodzą razem z listą plików; przy znanych dochodzą tylko sprawdzenia
        i to, czego tu brakowało: miejsce przechowywania, nośnik i suma obrazu (płyta dopisana
        z niej samej) albo lista plików (kopia wczytana bez hasła). Płyty usunięte — tu albo
        w wczytywanej kopii — nie wracają; płyt, które tu są, wczytanie nie usuwa. Zwraca
        liczbę nowych płyt.
        """
        other = Register(folder)
        gone = {item["label"] for item in self.removed}
        for item in other.removed:
            if item["label"] not in gone and self.find(item["label"]) is None:
                self.removed.append(item)
                gone.add(item["label"])
        added = 0
        for record in other.records:
            if not valid_label(record.label) or not _well_formed(record):
                log.warning("Pominięta płyta z nieprawidłowym wpisem w %s: %r", folder, record.label)
                continue
            mine = self.find(record.label)
            if mine is None and record.label in gone:
                continue
            if mine is None:
                rows = other._rows(record.label) or _encrypted_rows(folder, record.label, keyring)
                self._write_rows(record.label, rows)
                self.records.append(record)
                added += 1
                continue
            if not self._rows(mine.label):
                rows = other._rows(record.label) or _encrypted_rows(folder, record.label, keyring)
                if rows:
                    self._write_rows(mine.label, rows)
            known = {(c.get("date"), c.get("summary")) for c in mine.checks}
            mine.checks += [c for c in record.checks if (c.get("date"), c.get("summary")) not in known]
            if not mine.location and record.location:
                mine.location = record.location
            if not mine.media and record.media:
                mine.media, mine.mdisc = record.media, record.mdisc
            if not mine.image_sha256 and record.image_sha256:
                mine.image_sha256, mine.image_size = record.image_sha256, record.image_size
        self.records.sort(key=lambda r: r.number)
        self.save()
        return added

    def add_from_disc(self, reader, sums_sha256: str) -> DiscRecord:
        """Dopisuje płytę na podstawie jej samej: opisu i listy plików (``reader`` — otwarta
        ``restore.DiscReader``, płyta szyfrowana z hasłem; ``sums_sha256`` — z jej sprawdzenia).

        Tak trafia do rejestru płyta, której nie ma w żadnej jego kopii — np. najnowsza po utracie
        komputera i kopii: jej ``catalog/`` zna tylko płyty wcześniejsze. Nośnik i suma obrazu
        zostają nieznane.
        """
        tail = reader.label.rsplit("-", 1)[-1]
        try:
            record = record_from_info(reader.info, int(tail) if tail.isdigit() else self.next_number(),
                                      sums_sha256=sums_sha256)
        except KeyError:
            record = None
        if record is None or not _well_formed(record):
            raise DiscError(tr("Opis płyty {label} jest niepełny — płyty nie da się dopisać do rejestru.").format(
                label=reader.label))
        entries, parts = [], {}
        for item in reader.items():
            entries.append((item.key, item.size or 0, item.sha256))
            discs = [int(part["disc"]) for part in item.parts]
            if reader.disc in discs:
                parts[item.key] = (discs.index(reader.disc) + 1, len(discs))
        self.add(record, entries, parts)
        return record


def record_from_info(info: dict, number: int, **known) -> DiscRecord:
    """Wpis rejestru z opisu płyty (``sigelith-disc.json``). ``known`` — pola, które zna tylko
    nagrywający (nośnik, M-DISC, suma obrazu, suma ``SHA256SUMS``). Opis bez wymaganych pól → KeyError."""
    seal, source, position = info.get("seal"), info.get("source"), info.get("set")
    return DiscRecord(
        info["label"], number, info["created"], known.pop("media", ""), info["files"], info["bytes"],
        source=dict(source) if isinstance(source, dict) else {},
        seal={key: seal.get(key) for key in ("kind", "status", "digest")} if isinstance(seal, dict) else None,
        set=dict(position) if isinstance(position, dict) and position.get("discs") else None, **known)


def merge_encrypted_catalog(target: Register, folder: Path, identity) -> int:
    """Dołącza katalog z płyty szyfrowanej (``catalog/*.age``, klucz płyty z jej hasła):
    pliki odszyfrowane do folderu tymczasowego i scalone jak każda inna kopia rejestru."""
    import tempfile

    from .. import age

    folder = Path(folder)
    with tempfile.TemporaryDirectory(prefix="sigelith-catalog-") as temp:
        plain = Path(temp)
        try:
            document = age.decrypt_bytes(Path(long_path(folder / (REGISTER_NAME + layout.AGE_SUFFIX))).read_bytes(),
                                         [identity])
            layout.write_file(plain / REGISTER_NAME, document)
            for path in sorted((folder / FILES_DIR).glob(f"*.tsv{layout.AGE_SUFFIX}")):
                label = path.name[: -len(f".tsv{layout.AGE_SUFFIX}")]
                if valid_label(label):
                    layout.write_file(plain / FILES_DIR / f"{label}.tsv",
                                      age.decrypt_bytes(Path(long_path(path)).read_bytes(), [identity]))
        except (OSError, age.AgeError) as exc:
            raise DiscError(f"{folder}: {exc}") from exc
        return target.merge(plain)


def default_folder() -> Path:
    from ..paths import data_dir

    return data_dir() / REGISTER_DIR


def copy_to_backup(destination: Path, keyring: PasswordKeyring | None) -> None:
    """Kopia rejestru z danych programu w katalogu kopii — wołana po każdym przebiegu kopii.

    Dopóki nie ma żadnej płyty, nie zakładamy pustego folderu w każdym katalogu kopii.
    """
    folder = default_folder()
    if not Path(long_path(folder / REGISTER_NAME)).exists():
        return
    register = Register(folder)
    if register.records or register.removed:  # także po usunięciu ostatniej płyty — kopia nie może jej zwrócić
        register.export(Path(destination) / REGISTER_DIR, keyring)


def _removal(item: object) -> bool:
    """Znacznik usuniętej płyty z pliku rejestru (także obcego) ma etykietę, numer i datę."""
    return (isinstance(item, dict) and valid_label(item.get("label"))
            and isinstance(item.get("number"), int) and not isinstance(item.get("number"), bool)
            and isinstance(item.get("date"), str))


def _well_formed(record: DiscRecord) -> bool:
    """Wpis z obcego rejestru (``catalog/`` z cudzej płyty) ma pola takich typów, jakie
    zapisuje program — inaczej lista płyt i terminy sprawdzeń by się na nim wywracały."""
    try:
        record.next_check  # noqa: B018 - daty nagrania i sprawdzeń muszą się dać odczytać
    except (ValueError, TypeError, AttributeError):
        return False
    numbers = (record.number, record.files, record.bytes, record.image_size)
    texts = (record.created, record.media, record.image_sha256, record.sums_sha256, record.location)
    return (all(isinstance(value, int) and not isinstance(value, bool) for value in numbers)
            and all(isinstance(value, str) for value in texts)
            and isinstance(record.source, dict)
            and all(value is None or isinstance(value, dict) for value in (record.seal, record.set)))


def _parse_rows(text: str, label: str) -> list[tuple[str, int, str, str]]:
    """Wiersze listy plików: ścieżka⇥rozmiar⇥SHA-256[⇥numer/liczba części]. Ścieżka nie ma
    tabulatora — znaki sterujące w kluczu zatrzymują płytę (layout.unsafe_keys). Lista może
    pochodzić z cudzej płyty (``catalog/``): wiersz nie do odczytania pomijamy."""
    rows = []
    for line in text.splitlines():
        if not line:
            continue
        try:
            path, size, sha, *part = line.split("\t")
            if part:
                _part_numbers(part[0])
            rows.append((path, int(size), sha, part[0] if part else ""))
        except ValueError:
            log.warning("Lista plików płyty %s: pominięty wiersz %r", label, line[:80])
    return rows


def _part_text(part: tuple[int, int] | None) -> str:
    return f"{part[0]}/{part[1]}" if part else ""


def _part_numbers(text: str) -> tuple[int, int]:
    number, slash, count = text.partition("/")
    if not slash:
        raise ValueError(text)
    return int(number), int(count)


def _encrypted_rows(folder: Path, label: str, keyring: PasswordKeyring | None) -> list[tuple[str, int, str, str]]:
    path = Path(folder) / FILES_DIR / f"{label}.tsv{ENCRYPTED_SUFFIX}"
    if keyring is None or not valid_label(label) or not Path(long_path(path)).exists():
        return []
    try:
        text = crypto.decrypt_bytes(Path(long_path(path)).read_bytes(), keyring).decode("utf-8")
    except (OSError, crypto.CryptoError, UnicodeDecodeError) as exc:
        log.warning("Lista plików płyty %s nieczytelna: %s", label, exc)
        return []
    return _parse_rows(text, label)


def _write_if_changed(path: Path, data: bytes) -> None:
    try:
        if Path(long_path(path)).read_bytes() == data:
            return
    except OSError:
        pass
    layout.write_file(path, data)
