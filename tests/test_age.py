"""Format age v1 (cleanvault/age.py): oficjalne wektory C2SP/CCTV, szyfrowanie i zgodność z programem age.

Wektory w ``tests/age_testkit`` (kopia C2SP/CCTV, 0BSD/CC0) sprawdzają odszyfrowanie i ścisły
parser: każdy przypadek ma oczekiwany rodzaj błędu (nagłówek, brak pasującego klucza, HMAC,
treść) i sumę treści, którą program może oddać przed błędem. Zgodność szyfrowania sprawdza
program ``age`` z narzędzi płyty: jego pliki odszyfrowujemy my, nasze — on.
"""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from cleanvault import age
from cleanvault.paths import resource_path

TESTKIT = Path(__file__).with_name("age_testkit")
AGE_EXE = resource_path("assets", "disc-tools", "age", "windows-x64", "age.exe")
EXPECT = {
    "header failure": age.HeaderError,
    "no match": age.NoMatchError,
    "HMAC failure": age.MacError,
    "payload failure": age.PayloadError,
}


def _vector(path: Path) -> tuple[dict[str, list[str]], bytes]:
    data = path.read_bytes()
    head, _sep, body = data.partition(b"\n\n")
    fields: dict[str, list[str]] = {}
    for line in head.decode("utf-8").split("\n"):
        key, _colon, value = line.partition(": ")
        fields.setdefault(key, []).append(value)
    if fields.get("compressed") == ["zlib"]:
        body = zlib.decompress(body)
    return fields, body


def _vectors() -> list[Path]:
    """Wszystkie poza ASCII armor i kluczami postkwantowymi — tych funkcji płyta nie używa."""
    return sorted(p for p in TESTKIT.iterdir() if p.name != "README.txt" and not p.name.startswith(("armor", "hybrid")))


def _identities(fields: dict[str, list[str]]) -> list:
    return ([age.X25519Identity.parse(text) for text in fields.get("identity", [])]
            + [age.ScryptIdentity(text) for text in fields.get("passphrase", [])])


@pytest.mark.parametrize("path", _vectors(), ids=lambda p: p.name)
def test_official_vectors(path):
    fields, body = _vector(path)
    expect = fields["expect"][0]
    released = bytearray()
    try:
        for chunk in age.Reader(io.BytesIO(body), _identities(fields)):
            released += chunk
    except age.AgeError as exc:
        assert expect != "success", f"{path.name}: {exc!r}"
        assert isinstance(exc, EXPECT[expect]), f"{path.name}: oczekiwany {expect}, jest {exc!r}"
        if expect == "payload failure":  # oddana treść przed błędem musi się zgadzać
            assert hashlib.sha256(released).hexdigest() == fields["payload"][0]
        return
    assert expect == "success", f"{path.name}: odszyfrowany, a miał być {expect}"
    assert hashlib.sha256(released).hexdigest() == fields["payload"][0]


def test_the_testkit_is_complete():
    names = {p.name for p in TESTKIT.iterdir()}
    assert len(names) == 148 and {"x25519", "scrypt", "stream_257_chunks", "README.txt"} <= names
    assert len(_vectors()) == 92


@pytest.mark.parametrize("path", [p for p in _vectors() if _vector(p)[0]["expect"][0] != "header failure"],
                         ids=lambda p: p.name)
def test_headers_encode_back_to_the_same_bytes(path):
    """Ścisły parser: nagłówek zapisany od nowa ze stanz ma te same bajty (to one wchodzą do HMAC)."""
    _fields, body = _vector(path)
    stanzas, mac, header = age._parse_header(io.BytesIO(body))
    assert age.INTRO + b"".join(s.encode() for s in stanzas) + age.FOOTER == header
    assert body.startswith(header + b" " + age.b64encode(mac).encode() + b"\n")


@pytest.mark.parametrize("path", [p for p in _vectors() if _vector(p)[0]["expect"][0] == "success"],
                         ids=lambda p: p.name)
def test_stream_encrypts_to_the_same_bytes(path):
    """Ten sam klucz pliku i nonce → nasz STREAM daje bajt w bajt tę samą treść co age."""
    fields, body = _vector(path)
    source = io.BytesIO(body)
    age._parse_header(source)
    nonce = source.read(age.NONCE_SIZE)
    payload = source.read()
    plaintext = age.Reader(io.BytesIO(body), _identities(fields)).read()
    out = io.BytesIO()
    writer = age.Writer(out, age._hkdf(bytes.fromhex(fields["file key"][0]), nonce, b"payload"))
    for n in range(0, len(plaintext), 10_000):  # zapis porcjami innymi niż kawałki 64 KiB
        writer.write(plaintext[n:n + 10_000])
    writer.close()
    assert out.getvalue() == payload


# ------------------------------------------------------------------ nasze pliki


SIZES = [0, 1, age.CHUNK_SIZE - 1, age.CHUNK_SIZE, age.CHUNK_SIZE + 1, 3 * age.CHUNK_SIZE, 3 * age.CHUNK_SIZE + 7]


@pytest.mark.parametrize("size", SIZES)
def test_round_trip_with_the_disc_key(size):
    identity = age.X25519Identity.generate()
    data = os.urandom(size)
    encrypted = age.encrypt_bytes(data, [identity.recipient()])
    assert age.decrypt_bytes(encrypted, [identity]) == data
    payload = len(encrypted) - encrypted.index(b"\n---") - len(b"\n--- ") - 43 - 1 - age.NONCE_SIZE
    chunks = max(1, -(-size // age.CHUNK_SIZE))
    assert payload == size + chunks * age.TAG_SIZE  # ostatni kawałek może być pełny, pusty tylko przy 0 B
    with pytest.raises(age.NoMatchError):
        age.decrypt_bytes(encrypted, [age.X25519Identity.generate()])


def test_round_trip_with_a_passphrase():
    data = b"klucz plyty"
    encrypted = age.encrypt_bytes(data, [age.ScryptRecipient("Hasło-płyty 2026", log_n=10)])
    assert encrypted.startswith(b"age-encryption.org/v1\n-> scrypt ")
    assert age.decrypt_bytes(encrypted, [age.ScryptIdentity("Hasło-płyty 2026")]) == data
    with pytest.raises(age.NoMatchError):
        age.decrypt_bytes(encrypted, [age.ScryptIdentity("Hasło-płyty 2025")])


def test_default_work_factor_is_the_one_age_uses():
    stanza = age.ScryptRecipient("x").wrap(bytes(16))[0]
    assert stanza.args[1] == "18" and age.MAX_SCRYPT_LOG_N == 22


def test_a_changed_byte_anywhere_is_caught():
    identity = age.X25519Identity.generate()
    encrypted = bytearray(age.encrypt_bytes(os.urandom(150_000), [identity.recipient()]))
    for offset, error in ((30, age.HeaderError), (len(encrypted) // 2, age.PayloadError),
                          (len(encrypted) - 1, age.PayloadError)):
        damaged = bytearray(encrypted)
        damaged[offset] ^= 1
        with pytest.raises((error, age.MacError, age.NoMatchError)):
            age.decrypt_bytes(bytes(damaged), [identity])
    with pytest.raises(age.PayloadError):
        age.decrypt_bytes(bytes(encrypted[:-1]), [identity])
    with pytest.raises(age.PayloadError):
        age.decrypt_bytes(bytes(encrypted) + b"x", [identity])


def test_an_interrupted_writer_leaves_no_final_chunk():
    identity = age.X25519Identity.generate()
    out = io.BytesIO()
    with pytest.raises(RuntimeError), age.encrypt(out, [identity.recipient()]) as writer:
        writer.write(os.urandom(200_000))
        raise RuntimeError("przerwane")
    with pytest.raises(age.PayloadError):
        age.decrypt_bytes(out.getvalue(), [identity])


def test_identity_file_round_trips_and_matches_age_keygen_layout():
    identity = age.X25519Identity.generate()
    text = age.identity_file(identity, "2026-10-26T12:00:00Z")
    lines = text.decode().splitlines()
    assert lines[0] == "# created: 2026-10-26T12:00:00Z" and lines[1].startswith("# public key: age1")
    assert lines[2].startswith("AGE-SECRET-KEY-1") and lines[2] == lines[2].upper()
    assert age.parse_identity_file(text.replace(b"\n", b"\r\n")) == [identity]
    assert "SECRET" not in repr(identity) and str(identity) not in repr(identity)
    with pytest.raises(ValueError):
        age.parse_identity_file(b"# tylko komentarz\n")


def test_bech32_keys_from_the_vectors_round_trip():
    seen = 0
    for path in _vectors():
        for text in _vector(path)[0].get("identity", []):
            assert str(age.X25519Identity.parse(text)) == text
            seen += 1
    assert seen > 50
    identity = age.X25519Identity.generate()
    assert age.X25519Recipient.parse(str(identity.recipient())) == identity.recipient()
    text = str(identity)
    with pytest.raises(ValueError):
        age.X25519Identity.parse(text[:-1] + ("q" if text[-1] != "Q" else "P"))  # suma kontrolna
    with pytest.raises(ValueError):
        age.X25519Identity.parse(text.lower())  # klucz tajny pisany wielkimi literami, jak w age


# -------------------------------------------------------- zgodność z programem age


needs_age = pytest.mark.skipif(sys.platform != "win32" or not AGE_EXE.is_file(),
                               reason="program age z narzędzi płyty jest dla Windows w assets/disc-tools/age")


def _age(*args: str, data: bytes = b"") -> bytes:
    done = subprocess.run([str(AGE_EXE), *args], input=data, capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return done.stdout


@needs_age
def test_age_decrypts_our_files_and_we_decrypt_its_files(tmp_path):
    identity = age.X25519Identity.generate()
    key = tmp_path / "klucz.txt"
    key.write_bytes(age.identity_file(identity, "2026-10-26T12:00:00Z"))
    for size in (0, 5, age.CHUNK_SIZE, 2 * age.CHUNK_SIZE + 3):
        data = os.urandom(size)
        ours = tmp_path / f"nasz-{size}.age"
        ours.write_bytes(age.encrypt_bytes(data, [identity.recipient()]))
        assert _age("-d", "-i", str(key), str(ours)) == data
        theirs = _age("-e", "-r", str(identity.recipient()), data=data)
        assert age.decrypt_bytes(theirs, [identity]) == data
