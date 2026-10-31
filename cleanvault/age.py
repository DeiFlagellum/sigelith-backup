"""Format szyfrowania age v1 (https://c2sp.org/age) — pliki na zaszyfrowanej płycie archiwalnej.

age to otwarty, prosty format szyfrowania plików (autor: Filippo Valsorda; program ``age``
na licencji BSD-3-Clause dla Windows, Linuksa i macOS). Płyta niesie ten program i jego
źródła, więc odszyfruje ją każdy, kto zna hasło — bez Sigelith Backup. Tu: własna
implementacja na pycryptodomex (ChaCha20-Poly1305, HKDF-SHA256, X25519) i bibliotece
standardowej (scrypt, HMAC-SHA256), bez nowych zależności.

Dwa rodzaje odbiorców, tak jak zaleca age przy wielu plikach („passphrase-encrypted
identity file”):

* ``X25519`` — klucz płyty. Każdy plik płyty jest zaszyfrowany do niego osobno: szybko
  i bez pytania o hasło przy każdym pliku.
* ``scrypt`` — hasło. Chroni sam klucz płyty (``DISC-KEY.age``): jedno hasło i jeden
  (celowo powolny) scrypt na całą płytę.

Parser jest ścisły jak w age (kanoniczne base64, długości linii, limity nagłówka, ścisła
kolejność kontroli) i przechodzi oficjalne wektory C2SP/CCTV (``tests/age_testkit``).
Zgodność szyfrowania sprawdza program ``age`` z narzędzi płyty (``tests/test_age.py``).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import re
import secrets
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import BinaryIO, Protocol

from Cryptodome.Cipher import ChaCha20_Poly1305
from Cryptodome.Hash import SHA256
from Cryptodome.Protocol import DH
from Cryptodome.Protocol.KDF import HKDF

INTRO = b"age-encryption.org/v1\n"
FOOTER = b"---"
STANZA_PREFIX = b"->"
FILE_KEY_SIZE = 16
NONCE_SIZE = 16
CHUNK_SIZE = 64 * 1024
TAG_SIZE = 16
_ENCRYPTED_CHUNK = CHUNK_SIZE + TAG_SIZE
COLUMNS = 64
BYTES_PER_LINE = COLUMNS // 4 * 3
#: Limity nagłówka jak w age 1.3.2 — obcy plik nie zajmie pamięci bez końca.
MAX_HEADER = 2 << 20
MAX_STANZAS = 1024
MAX_ARGS = 128
X25519_LABEL = b"age-encryption.org/v1/X25519"
SCRYPT_LABEL = b"age-encryption.org/v1/scrypt"
SCRYPT_SALT_SIZE = 16
#: Jak w age: ok. 1 s i 256 MB pamięci na nowym komputerze.
SCRYPT_LOG_N = 18
#: Jak w age przy odszyfrowaniu; więcej to minuty liczenia i gigabajty pamięci.
MAX_SCRYPT_LOG_N = 22
SECRET_KEY_HRP = "AGE-SECRET-KEY-"
RECIPIENT_HRP = "age"

_BASE64 = re.compile(rb"[A-Za-z0-9+/]*")
_DIGITS = re.compile(r"[1-9][0-9]*")


class AgeError(Exception):
    """Pliku age nie da się odszyfrować."""


class HeaderError(AgeError):
    """Nagłówek pliku jest nieprawidłowy albo uszkodzony."""


class NoMatchError(AgeError):
    """Żaden podany klucz ani hasło nie pasuje do pliku."""


class MacError(AgeError):
    """Nagłówek zmieniono po zaszyfrowaniu (HMAC się nie zgadza)."""


class PayloadError(AgeError):
    """Treść pliku jest uszkodzona, obcięta albo ma doklejone dane."""


# ----------------------------------------------------------------- base64, bech32


def b64encode(data: bytes) -> str:
    """Standardowe base64 bez wypełnienia ``=``."""
    return base64.b64encode(data).decode("ascii").rstrip("=")


def b64decode(text: str | bytes) -> bytes:
    """Kanoniczne base64 bez wypełnienia (jak ``base64.RawStdEncoding.Strict`` w Go)."""
    raw = text.encode("ascii") if isinstance(text, str) else bytes(text)
    if _BASE64.fullmatch(raw) is None or len(raw) % 4 == 1:
        raise ValueError("not canonical unpadded base64")
    data = base64.b64decode(raw + b"=" * (-len(raw) % 4))
    if b64encode(data).encode("ascii") != raw:  # niezerowe bity na końcu — inny zapis tych samych bajtów
        raise ValueError("not canonical unpadded base64")
    return data


_BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_GENERATOR = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)


def _polymod(values: Iterable[int]) -> int:
    check = 1
    for value in values:
        top = check >> 25
        check = (check & 0x1FFFFFF) << 5 ^ value
        for bit in range(5):
            if top >> bit & 1:
                check ^= _GENERATOR[bit]
    return check


def _hrp_expand(hrp: str) -> list[int]:
    low = hrp.lower()
    return [ord(c) >> 5 for c in low] + [0] + [ord(c) & 31 for c in low]


def _convert_bits(data: Iterable[int], source: int, target: int, pad: bool) -> list[int]:
    out: list[int] = []
    acc = bits = 0
    top = (1 << target) - 1
    for value in data:
        if value >> source:
            raise ValueError("invalid data range")
        acc = acc << source | value
        bits += source
        while bits >= target:
            bits -= target
            out.append(acc >> bits & top)
    if pad:
        if bits:
            out.append(acc << (target - bits) & top)
    elif bits >= source or acc << (target - bits) & top:
        raise ValueError("invalid padding")
    return out


def bech32_encode(hrp: str, data: bytes) -> str:
    """Bech32 (BIP 173) bez limitu długości — tak zapisuje klucze age."""
    if hrp.lower() != hrp and hrp.upper() != hrp:
        raise ValueError("mixed case HRP")
    values = _convert_bits(data, 8, 5, pad=True)
    checksum = _polymod([*_hrp_expand(hrp), *values, 0, 0, 0, 0, 0, 0]) ^ 1
    values += [checksum >> 5 * (5 - n) & 31 for n in range(6)]
    text = hrp.lower() + "1" + "".join(_BECH32[v] for v in values)
    return text if hrp.lower() == hrp else text.upper()


def bech32_decode(text: str) -> tuple[str, bytes]:
    if text.lower() != text and text.upper() != text:
        raise ValueError("mixed case")
    pos = text.rfind("1")
    if pos < 1 or pos + 7 > len(text):
        raise ValueError("separator at invalid position")
    hrp = text[:pos]
    if any(not 33 <= ord(c) <= 126 for c in hrp):
        raise ValueError("invalid character in human-readable part")
    try:
        values = [_BECH32.index(c) for c in text[pos + 1:].lower()]
    except ValueError:
        raise ValueError("invalid character in data part") from None
    if _polymod([*_hrp_expand(hrp), *values]) != 1:
        raise ValueError("invalid checksum")
    return hrp, bytes(_convert_bits(values[:-6], 5, 8, pad=False))


# ------------------------------------------------------------------- prymitywy


def _hkdf(key: bytes, salt: bytes | None, info: bytes) -> bytes:
    return HKDF(key, 32, salt, SHA256, context=info)  # type: ignore[return-value]


def _aead_encrypt(key: bytes, plaintext: bytes) -> bytes:
    """ChaCha20-Poly1305 z zerowym nonce — klucz jest jednorazowy (wyprowadzony ze świeżej losowości)."""
    ciphertext, tag = ChaCha20_Poly1305.new(key=key, nonce=bytes(12)).encrypt_and_digest(plaintext)
    return ciphertext + tag


def _aead_decrypt(key: bytes, size: int, ciphertext: bytes) -> bytes | None:
    """``None`` = zły klucz. Długość sprawdzana przed odszyfrowaniem — jak w age (ataki wieloma kluczami)."""
    if len(ciphertext) != size + TAG_SIZE:
        raise HeaderError("encrypted file key has unexpected length")
    try:
        return ChaCha20_Poly1305.new(key=key, nonce=bytes(12)).decrypt_and_verify(ciphertext[:-TAG_SIZE],
                                                                                 ciphertext[-TAG_SIZE:])
    except ValueError:
        return None


def _x25519(secret: bytes, public: bytes) -> bytes:
    try:
        shared = DH.key_agreement(static_priv=DH.import_x25519_private_key(secret),
                                  static_pub=DH.import_x25519_public_key(public), kdf=lambda z: z)
    except ValueError:  # punkt niskiego rzędu albo nieprawidłowy
        raise HeaderError("invalid X25519 share") from None
    if not any(shared):
        raise HeaderError("X25519 shared secret is all zero")
    return shared


def _public_from_secret(secret: bytes) -> bytes:
    return DH.import_x25519_private_key(secret).public_key().export_key(format="raw")


# ------------------------------------------------------------------- nagłówek


@dataclass
class Stanza:
    type: str
    args: list[str]
    body: bytes = b""

    def encode(self) -> bytes:
        for part in (self.type, *self.args):
            if not _valid_string(part):
                raise ValueError(f"invalid stanza argument: {part!r}")
        text = b64encode(self.body)
        lines = [text[n:n + COLUMNS] for n in range(0, len(text), COLUMNS)]
        if not lines or len(lines[-1]) == COLUMNS:  # treść zawsze kończy krótka (może pusta) linia
            lines.append("")
        return ("-> " + " ".join([self.type, *self.args]) + "\n" + "\n".join(lines) + "\n").encode("ascii")


def _valid_string(text: str) -> bool:
    return bool(text) and all(33 <= ord(c) <= 126 for c in text)


def _split_args(line: bytes) -> tuple[str, list[str] | None]:
    """Jak ``splitArgs`` w age: prefiks i argumenty oddzielone pojedynczą spacją."""
    text = line.removesuffix(b"\n").decode("latin-1")
    prefix, space, rest = text.partition(" ")
    if not space:
        return text, None
    args = rest.split(" ")
    if len(args) > MAX_ARGS + 1 or not all(_valid_string(arg) for arg in args):
        return text, None
    return prefix, args


class _HeaderReader:
    """Wiersze nagłówka z limitem 2 MiB; zbiera bajty nagłówka do HMAC."""

    def __init__(self, src: BinaryIO) -> None:
        self.src = src
        self.read = 0
        self.raw = bytearray()

    def line(self) -> bytes:
        data = self.src.readline(MAX_HEADER - self.read + 1)
        self.read += len(data)
        if self.read > MAX_HEADER:
            raise HeaderError("header exceeds 2 MiB")
        if not data.endswith(b"\n"):
            raise HeaderError("unexpected end of header")
        return data


def _parse_header(src: BinaryIO) -> tuple[list[Stanza], bytes, bytes]:
    """(stanze, HMAC, bajty nagłówka do HMAC — do ``---`` włącznie)."""
    reader = _HeaderReader(src)
    first = src.readline(len(INTRO))
    reader.read += len(first)
    if first != INTRO:
        raise HeaderError("not an age v1 file" if first else "file is empty")
    raw = bytearray(INTRO)
    stanzas: list[Stanza] = []
    while True:
        line = reader.line()
        if line.startswith(FOOTER):
            prefix, args = _split_args(line)
            if prefix != FOOTER.decode() or args is None or len(args) != 1:
                raise HeaderError("malformed closing line")
            try:
                mac = b64decode(args[0])
            except ValueError:
                raise HeaderError("malformed header MAC") from None
            if len(mac) != 32:
                raise HeaderError("malformed header MAC")
            raw += FOOTER
            break
        if len(stanzas) == MAX_STANZAS:
            raise HeaderError(f"header contains more than {MAX_STANZAS} recipient stanzas")
        if not line.startswith(STANZA_PREFIX):
            raise HeaderError("malformed stanza opening line")
        prefix, args = _split_args(line)
        if prefix != STANZA_PREFIX.decode() or not args:
            raise HeaderError("malformed stanza")
        raw += line
        body = bytearray()
        while True:
            body_line = reader.line()
            try:
                chunk = b64decode(body_line.removesuffix(b"\n"))
            except ValueError:
                raise HeaderError("malformed stanza body line") from None
            if len(chunk) > BYTES_PER_LINE:
                raise HeaderError("stanza body line too long")
            raw += body_line
            body += chunk
            if len(chunk) < BYTES_PER_LINE:  # krótka linia kończy treść stanzy
                break
        stanzas.append(Stanza(args[0], args[1:], bytes(body)))
    if not stanzas:
        raise HeaderError("no recipient stanzas")
    return stanzas, mac, bytes(raw)


# ----------------------------------------------------------------- odbiorcy


class Recipient(Protocol):
    def wrap(self, file_key: bytes) -> list[Stanza]: ...


class Identity(Protocol):
    def unwrap(self, stanzas: list[Stanza]) -> bytes | None: ...


@dataclass(frozen=True)
class X25519Recipient:
    public: bytes

    @classmethod
    def parse(cls, text: str) -> X25519Recipient:
        hrp, data = bech32_decode(text)
        if hrp != RECIPIENT_HRP or len(data) != 32:
            raise ValueError("malformed age recipient")
        return cls(data)

    def __str__(self) -> str:
        return bech32_encode(RECIPIENT_HRP, self.public)

    def __repr__(self) -> str:  # klucz publiczny płyty jest niejawny — nie trafia do dziennika
        return "X25519Recipient(<public key>)"

    def wrap(self, file_key: bytes) -> list[Stanza]:
        ephemeral = secrets.token_bytes(32)
        share = _public_from_secret(ephemeral)
        wrapping = _hkdf(_x25519(ephemeral, self.public), share + self.public, X25519_LABEL)
        return [Stanza("X25519", [b64encode(share)], _aead_encrypt(wrapping, file_key))]


@dataclass(frozen=True)
class X25519Identity:
    secret: bytes

    @classmethod
    def generate(cls) -> X25519Identity:
        return cls(secrets.token_bytes(32))

    @classmethod
    def parse(cls, text: str) -> X25519Identity:
        hrp, data = bech32_decode(text)
        if hrp != SECRET_KEY_HRP or len(data) != 32:
            raise ValueError("malformed age secret key")
        return cls(data)

    @property
    def public(self) -> bytes:
        return _public_from_secret(self.secret)

    def recipient(self) -> X25519Recipient:
        return X25519Recipient(self.public)

    def __str__(self) -> str:
        return bech32_encode(SECRET_KEY_HRP, self.secret).upper()

    def __repr__(self) -> str:  # klucz tajny nie trafia do dziennika ani do komunikatu błędu
        return "X25519Identity(<secret>)"

    def unwrap(self, stanzas: list[Stanza]) -> bytes | None:
        ours = self.public
        for stanza in stanzas:
            if stanza.type != "X25519":
                continue
            if len(stanza.args) != 1:
                raise HeaderError("invalid X25519 recipient stanza")
            try:
                share = b64decode(stanza.args[0])
            except ValueError:
                raise HeaderError("invalid X25519 share") from None
            if len(share) != 32:
                raise HeaderError("invalid X25519 share")
            wrapping = _hkdf(_x25519(self.secret, share), share + ours, X25519_LABEL)
            file_key = _aead_decrypt(wrapping, FILE_KEY_SIZE, stanza.body)
            if file_key is not None:
                return file_key
        return None


@dataclass(frozen=True)
class ScryptRecipient:
    passphrase: str
    log_n: int = SCRYPT_LOG_N

    def wrap(self, file_key: bytes) -> list[Stanza]:
        if not self.passphrase:
            raise ValueError("passphrase can't be empty")
        salt = secrets.token_bytes(SCRYPT_SALT_SIZE)
        key = _scrypt(self.passphrase, salt, self.log_n)
        return [Stanza("scrypt", [b64encode(salt), str(self.log_n)], _aead_encrypt(key, file_key))]

    def __repr__(self) -> str:
        return f"ScryptRecipient(<passphrase>, log_n={self.log_n})"


@dataclass(frozen=True)
class ScryptIdentity:
    passphrase: str
    max_log_n: int = MAX_SCRYPT_LOG_N

    def __repr__(self) -> str:
        return "ScryptIdentity(<passphrase>)"

    def unwrap(self, stanzas: list[Stanza]) -> bytes | None:
        if any(stanza.type == "scrypt" for stanza in stanzas) and len(stanzas) != 1:
            raise HeaderError("an scrypt stanza must be the only one in the header")
        for stanza in stanzas:
            if stanza.type != "scrypt":
                continue
            if len(stanza.args) != 2:
                raise HeaderError("invalid scrypt stanza")
            try:
                salt = b64decode(stanza.args[0])
            except ValueError:
                raise HeaderError("invalid scrypt salt") from None
            if len(salt) != SCRYPT_SALT_SIZE:
                raise HeaderError("invalid scrypt salt")
            if _DIGITS.fullmatch(stanza.args[1]) is None:
                raise HeaderError("invalid scrypt work factor")
            log_n = int(stanza.args[1])
            if log_n > self.max_log_n:
                raise HeaderError("scrypt work factor too large")
            if len(stanza.body) != FILE_KEY_SIZE + TAG_SIZE:
                raise HeaderError("encrypted file key has unexpected length")
            return _aead_decrypt(_scrypt(self.passphrase, salt, log_n), FILE_KEY_SIZE, stanza.body)
        return None


def _scrypt(passphrase: str, salt: bytes, log_n: int) -> bytes:
    n = 1 << log_n
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=SCRYPT_LABEL + salt, n=n, r=8, p=1,
                          maxmem=128 * 8 * n + 1024 * 1024, dklen=32)


# ------------------------------------------------------------------- szyfrowanie


class Writer:
    """Treść szyfrowana w kawałkach po 64 KiB (STREAM). ``close`` dopisuje ostatni kawałek;
    pliku docelowego nie zamyka."""

    def __init__(self, out: BinaryIO, key: bytes) -> None:
        self._out = out
        self._key = key
        self._buffer = bytearray()
        self._counter = 0
        self._closed = False

    def write(self, data: bytes | bytearray | memoryview) -> int:
        if self._closed:
            raise ValueError("age writer is closed")
        view = memoryview(data)
        total = len(view)
        while view:
            take = min(len(view), CHUNK_SIZE - len(self._buffer))
            self._buffer += view[:take]
            view = view[take:]
            # pełny kawałek wysyłamy dopiero, gdy wiadomo, że nie jest ostatni
            if len(self._buffer) == CHUNK_SIZE and view:
                self._flush(last=False)
        return total

    def close(self) -> None:
        if not self._closed:
            self._flush(last=True)
            self._closed = True

    def _flush(self, last: bool) -> None:
        cipher = ChaCha20_Poly1305.new(key=self._key, nonce=_chunk_nonce(self._counter, last))
        ciphertext, tag = cipher.encrypt_and_digest(bytes(self._buffer))
        self._out.write(ciphertext)
        self._out.write(tag)
        self._counter += 1
        self._buffer.clear()

    def __enter__(self) -> Writer:
        return self

    def __exit__(self, kind, _value, _traceback) -> None:
        if kind is None:  # po błędzie bez ostatniego kawałka: obcięty plik nie udaje całego
            self.close()


def _chunk_nonce(counter: int, last: bool) -> bytes:
    return counter.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


def encrypt(out: BinaryIO, recipients: Iterable[Recipient]) -> Writer:
    """Zapisuje nagłówek i zwraca :class:`Writer` treści."""
    file_key = secrets.token_bytes(FILE_KEY_SIZE)
    stanzas = [stanza for recipient in recipients for stanza in recipient.wrap(file_key)]
    if not stanzas:
        raise ValueError("no recipients")
    if any(stanza.type == "scrypt" for stanza in stanzas) and len(stanzas) != 1:
        raise ValueError("an scrypt recipient must be the only one")
    header = INTRO + b"".join(stanza.encode() for stanza in stanzas) + FOOTER
    mac = hmac.new(_hkdf(file_key, None, b"header"), header, hashlib.sha256).digest()
    out.write(header + b" " + b64encode(mac).encode("ascii") + b"\n")
    nonce = secrets.token_bytes(NONCE_SIZE)
    out.write(nonce)
    return Writer(out, _hkdf(file_key, nonce, b"payload"))


def encrypt_bytes(data: bytes, recipients: Iterable[Recipient]) -> bytes:
    out = io.BytesIO()
    with encrypt(out, recipients) as writer:
        writer.write(data)
    return out.getvalue()


# ----------------------------------------------------------------- odszyfrowanie


class Reader:
    """Nagłówek sprawdzony przy otwarciu; treść oddawana kawałkami po uwierzytelnieniu.

    Kolejność jak w age: nagłówek → klucz pliku z pierwszego pasującego klucza albo hasła →
    HMAC nagłówka → nonce → kawałki treści. Każdy oddany kawałek jest już uwierzytelniony;
    błąd w dalszej części pliku zgłasza :class:`PayloadError` przy kolejnym kawałku.
    """

    def __init__(self, src: BinaryIO, identities: Iterable[Identity]) -> None:
        stanzas, mac, header = _parse_header(src)
        file_key = None
        for identity in identities:
            file_key = identity.unwrap(stanzas)
            if file_key is not None:
                break
        if file_key is None:
            raise NoMatchError("no identity matched any of the recipients")
        expected = hmac.new(_hkdf(file_key, None, b"header"), header, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, mac):
            raise MacError("bad header MAC")
        nonce = _read_full(src, NONCE_SIZE)
        if len(nonce) != NONCE_SIZE:
            raise HeaderError("missing payload nonce")
        self._src = src
        self._key = _hkdf(file_key, nonce, b"payload")

    def __iter__(self) -> Iterator[bytes]:
        counter = 0
        while True:
            data = _read_full(self._src, _ENCRYPTED_CHUNK)
            if not data:
                raise PayloadError("truncated: the last chunk is missing")
            last = len(data) < _ENCRYPTED_CHUNK
            if last and counter and len(data) == TAG_SIZE:
                raise PayloadError("the last chunk is empty")
            plain = _open_chunk(self._key, counter, last, data)
            if plain is None and not last:  # pełny kawałek może być ostatnim
                last = True
                plain = _open_chunk(self._key, counter, True, data)
            if plain is None:
                raise PayloadError("failed to decrypt and authenticate a payload chunk")
            yield plain
            counter += 1
            if last:
                if self._src.read(1):
                    raise PayloadError("trailing data after the end of the encrypted file")
                return

    def read(self) -> bytes:
        return b"".join(self)


def _open_chunk(key: bytes, counter: int, last: bool, data: bytes) -> bytes | None:
    if len(data) < TAG_SIZE:
        return None
    try:
        cipher = ChaCha20_Poly1305.new(key=key, nonce=_chunk_nonce(counter, last))
        return cipher.decrypt_and_verify(data[:-TAG_SIZE], data[-TAG_SIZE:])
    except ValueError:
        return None


def _read_full(src: BinaryIO, size: int) -> bytes:
    parts = []
    while size:
        part = src.read(size)
        if not part:
            break
        parts.append(part)
        size -= len(part)
    return b"".join(parts)


def decrypt(src: BinaryIO, identities: Iterable[Identity]) -> Reader:
    return Reader(src, identities)


def decrypt_bytes(data: bytes, identities: Iterable[Identity]) -> bytes:
    return Reader(io.BytesIO(data), identities).read()


# --------------------------------------------------------------- plik klucza


def identity_file(identity: X25519Identity, created: str) -> bytes:
    """Plik klucza w formacie ``age-keygen`` (komentarze ``#``, potem klucz tajny)."""
    return (f"# created: {created}\n# public key: {identity.recipient()}\n{identity}\n").encode("ascii")


def parse_identity_file(data: bytes) -> list[X25519Identity]:
    """Klucze z pliku klucza age; komentarze i puste wiersze pomijane, CRLF dozwolone."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("identity file is not valid UTF-8") from None
    identities = []
    for line in text.split("\n"):
        line = line.removesuffix("\r")
        if not line or line.startswith("#"):
            continue
        if not line.startswith(SECRET_KEY_HRP + "1"):
            raise ValueError("unknown identity type")
        identities.append(X25519Identity.parse(line))
    if not identities:
        raise ValueError("no identities found")
    return identities

