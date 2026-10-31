"""Płyta szyfrowana: hasło płyty, klucz płyty (age) i pliki szyfrowane w locie.

Na zaszyfrowanej płycie pliki danych, spis wersji, dowody plików, archiwum tar i katalog
wcześniejszych płyt leżą jako pliki age (``nazwa.ext.age``) zaszyfrowane do KLUCZA PŁYTY
(X25519). Sam klucz leży w ``DISC-KEY.age``, zaszyfrowany HASŁEM PŁYTY (scrypt). Tak zaleca
age przy wielu plikach: jedno pytanie o hasło i jeden (celowo powolny) scrypt na płytę, a każdy
plik osobno — uszkodzone miejsce na płycie psuje jeden plik, nie całość.

Jawne zostają: README, ``SHA256SUMS`` (sumy plików zaszyfrowanych — nośnik sprawdza się bez
hasła), opis płyty, oświadczenie pieczęci z potwierdzeniem i podpisami strażników (nie zdradzają
treści), dane naprawcze PAR2 i narzędzia. Klucz publiczny płyty nie pojawia się nigdzie jawnie.

Odszyfrowana treść nie trafia na dysk: pliki kopii są odszyfrowywane i składane prosto do
szyfrowania age (:class:`DiscFile`).

Hasło płyty jest osobne od hasła kopii. Domyślnie generowane: 5 grup po 5 znaków z alfabetu bez
mylących się znaków (125 bitów). Karta płyty do wydruku (``card.py``) przechowuje je osobno.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from .. import age
from ..i18n import tr
from ..paths import long_path
from . import DiscError, layout

#: Znaki hasła generowanego: bez 0/O i 1/I, które na wydruku łatwo pomylić.
PASSWORD_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
PASSWORD_GROUPS = 5
PASSWORD_GROUP_SIZE = 5
#: Najkrótsze hasło własne. Płyta leży latami poza kontrolą właściciela, a ``DISC-KEY.age``
#: da się łamać bez końca na cudzym sprzęcie.
MIN_PASSWORD = 12
#: Program age na płycie i jego wydanie (narzędzia w ``tools/age``).
AGE_PROGRAM = "age 1.3.2"


def generate_password() -> str:
    """Hasło płyty do wydruku na karcie, np. ``7KQ2M-9XRPW-4THN6-A3VJF-8DCYE`` (kreski są częścią hasła)."""
    return "-".join("".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_GROUP_SIZE))
                    for _ in range(PASSWORD_GROUPS))


def password_problem(password: str) -> str | None:
    """Co jest nie tak z hasłem płyty; ``None`` — w porządku."""
    if not password:
        return tr("Podaj hasło płyty — bez niego nikt, także Ty, nie odczyta płyty.")
    if len(password) < MIN_PASSWORD:
        return tr("Hasło płyty powinno mieć co najmniej {count} znaków — płyta leży latami poza Twoją "
                  "kontrolą.").format(count=MIN_PASSWORD)
    if not all(32 <= ord(c) <= 126 for c in password) or password != password.strip():
        return tr("W haśle płyty używaj tylko znaków z angielskiej klawiatury, bez polskich liter i bez spacji "
                  "na początku i końcu — po latach wpiszesz je na każdym komputerze.")
    return None


@dataclass
class DiscEncryption:
    """Hasło i klucz jednej płyty — tylko na czas jej przygotowania i sprawdzenia."""

    password: str
    identity: age.X25519Identity = field(default_factory=age.X25519Identity.generate)

    def __repr__(self) -> str:  # hasło i klucz nie trafiają do dziennika ani do komunikatu błędu
        return "DiscEncryption(<password>, <key>)"

    @property
    def recipients(self) -> list[age.X25519Recipient]:
        return [self.identity.recipient()]

    def key_file(self, created: str) -> bytes:
        """``DISC-KEY.age``: plik klucza age (jak z ``age-keygen``) zaszyfrowany hasłem płyty."""
        return age.encrypt_bytes(age.identity_file(self.identity, created), [age.ScryptRecipient(self.password)])


def info_section() -> dict:
    """Opis szyfrowania w ``sigelith-disc.json``."""
    return {
        "format": "age",
        "spec": "https://c2sp.org/age",
        "key": layout.KEY_FILE,
        "key_protection": "scrypt",
        "recipient": "X25519",
        "suffix": layout.AGE_SUFFIX,
        "tools": layout.disc_path(layout.TOOLS_DIR, "age"),
        "program": AGE_PROGRAM,
    }


def open_key(root: Path, password: str) -> age.X25519Identity:
    """Klucz płyty z ``DISC-KEY.age``; złe hasło albo uszkodzony plik → :class:`DiscError`."""
    try:
        data = Path(long_path(root / layout.KEY_FILE)).read_bytes()
    except OSError as exc:
        raise DiscError(tr("Na płycie brakuje klucza płyty ({name}): {error}").format(
            name=layout.KEY_FILE, error=exc)) from exc
    try:
        text = age.decrypt_bytes(data, [age.ScryptIdentity(password)])
    except age.NoMatchError:
        raise DiscError(tr("Hasło płyty się nie zgadza.")) from None
    except age.AgeError as exc:
        raise DiscError(tr("Klucz płyty ({name}) jest uszkodzony: {error}").format(
            name=layout.KEY_FILE, error=exc)) from exc
    try:
        return age.parse_identity_file(text)[0]
    except ValueError as exc:
        raise DiscError(tr("Klucz płyty ({name}) jest uszkodzony: {error}").format(
            name=layout.KEY_FILE, error=exc)) from exc


# ----------------------------------------------------------- zapis na płycie


class _Hashing:
    """Strumień, który liczy SHA-256 wszystkiego, co przez niego przechodzi."""

    def __init__(self, out: BinaryIO, digest: hashlib._Hash) -> None:
        self._out = out
        self._digest = digest

    def write(self, data: bytes) -> int:
        self._digest.update(data)
        return self._out.write(data)


class DiscFile:
    """Plik na płycie: zapis przez plik ``.part``, suma treści i suma bajtów na płycie,
    szyfrowanie age, gdy podano odbiorców. Plik docelowy powstaje dopiero w :meth:`commit`."""

    def __init__(self, target: Path, recipients: list[age.X25519Recipient] | None) -> None:
        self.target = target
        self.part = target.with_name(target.name + ".part")
        self.plain_digest = hashlib.sha256()
        self.disc_digest = hashlib.sha256()
        self.size = 0
        Path(long_path(target.parent)).mkdir(parents=True, exist_ok=True)
        self._handle = open(long_path(self.part), "wb")  # noqa: SIM115 — zamykane w commit/discard
        self._hashing = _Hashing(self._handle, self.disc_digest)
        try:
            self._age = age.encrypt(self._hashing, recipients) if recipients else None  # type: ignore[arg-type]
        except BaseException:
            self.discard()
            raise

    def write(self, data: bytes) -> int:
        self.plain_digest.update(data)
        self.size += len(data)
        (self._age or self._hashing).write(data)
        return len(data)

    def commit(self) -> None:
        try:
            if self._age is not None:
                self._age.close()
            self._handle.flush()
            os.fsync(self._handle.fileno())
            self._handle.close()
            os.replace(long_path(self.part), long_path(self.target))
        except BaseException:
            self.discard()
            raise

    def discard(self) -> None:
        with contextlib.suppress(OSError):
            self._handle.close()
        with contextlib.suppress(OSError):
            os.remove(long_path(self.part))


def write_encrypted(target: Path, data: bytes, recipients: list[age.X25519Recipient]) -> str:
    """Mały plik zaszyfrowany age w całości z pamięci; zwraca SHA-256 pliku na płycie."""
    sink = DiscFile(target, recipients)
    sink.write(data)
    sink.commit()
    return sink.disc_digest.hexdigest()


# ------------------------------------------------------------ odczyt z płyty


class AgeFile(io.RawIOBase):
    """Odszyfrowana treść pliku age jako plik do czytania (np. dla ``tarfile``)."""

    def __init__(self, reader: age.Reader) -> None:
        self._chunks: Iterator[bytes] = iter(reader)
        self._buffer = b""

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:  # type: ignore[override]
        while not self._buffer:
            chunk = next(self._chunks, None)
            if chunk is None:
                return 0
            self._buffer = chunk
        size = min(len(buffer), len(self._buffer))
        buffer[:size] = self._buffer[:size]
        self._buffer = self._buffer[size:]
        return size


class Tee(io.RawIOBase):
    """Plik czytany przez :class:`age.Reader`, a przy okazji liczona suma jego bajtów —
    płyta czytana raz sprawdza i ``SHA256SUMS``, i odszyfrowaną treść."""

    def __init__(self, handle: BinaryIO, digest: hashlib._Hash) -> None:
        self._handle = handle
        self._digest = digest

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:  # type: ignore[override]
        data = self._handle.read(len(buffer))
        self._digest.update(data)
        buffer[:len(data)] = data
        return len(data)

    def readline(self, size: int = -1) -> bytes:  # nagłówek age czytany wierszami
        data = self._handle.readline(size)
        self._digest.update(data)
        return data

    def drain(self, chunk: int) -> None:
        """Doczytuje resztę pliku do sumy (po błędzie odszyfrowania suma nadal jest potrzebna)."""
        while data := self._handle.read(chunk):
            self._digest.update(data)
