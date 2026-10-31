"""Płyta szyfrowana (cleanvault/disc/encryption.py): pliki age, klucz płyty, hasło, sprawdzanie.

Najważniejsze: na płycie nie ma jawnej treści ani jawnego klucza publicznego płyty; sumy,
pieczęć i podpisy sprawdzają się bez hasła, treść — z hasłem; złe hasło i podmieniony plik
są wykrywane; pliki odszyfrowuje program age z płyty dokładnie poleceniami z README.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_disc import LABEL, PASSWORD, _backup, _complete, beattime, short_folder, small_chunks  # noqa: F401

from cleanvault import age, proof
from cleanvault.crypto import PasswordKeyring
from cleanvault.disc import DiscError, encryption, export, layout, readme, verify
from cleanvault.engine import Reporter
from cleanvault.paths import resource_path

DISC_PASSWORD = "7KQ2M-9XRPW-4THN6-A3VJF-8DCYE"
MARKER = b"TRESC-JAWNA-NIE-MOZE-TRAFIC-NA-PLYTE"
AGE_EXE = resource_path("assets", "disc-tools", "age", "windows-x64", "age.exe")


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "Dokumenty"
    (source / "Umowy").mkdir(parents=True)
    (source / "Umowy" / "umowa najmu żółw.txt").write_bytes(MARKER + b" umowa")
    (source / "duzy.bin").write_bytes(MARKER + os.urandom(3 * 1024 * 1024) + MARKER)
    (source / "pusty.txt").write_bytes(b"")
    (source / ("ż" * 130 + ".txt")).write_bytes(MARKER + b" dluga nazwa")  # trafi do tar
    return source


def _stage(tmp_path: Path, fake, keyring=None, **kwargs):
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination, keyring)
    _complete(fake, destination / version)
    plan = export.plan_version(destination, version, keyring=keyring)
    disc_key = encryption.DiscEncryption(DISC_PASSWORD)
    staged = export.stage(plan, tmp_path / "plyta", LABEL, keyring, Reporter(), encryption=disc_key,
                          client=proof.BeatTimeClient(), **kwargs)
    return plan, disc_key, staged


@pytest.fixture()
def disc(tmp_path, beattime, small_chunks):  # noqa: F811
    keyring = PasswordKeyring(PASSWORD)  # kopia szyfrowana, duży plik we fragmentach
    return _stage(tmp_path, beattime, keyring)


def test_nothing_on_the_disc_is_readable_without_the_password(disc):
    plan, disc_key, staged = disc
    root = staged.root
    files = set(layout.walk(root))
    data = {rel for rel in files if rel.startswith("data/")}
    assert data and all(rel.endswith(".age") for rel in data)
    assert "data/LONG-PATHS.tar.age" in data and "data/Dokumenty/Umowy/umowa najmu żółw.txt.age" in data
    assert {"seal/INDEX.txt.age", "seal/file-proofs.jsonl.age", "seal/SEAL-STATEMENT.txt",
            "seal/SEAL-STATEMENT.txt.beatproof", "seal/SEAL-STATEMENT.txt.cosign.json", layout.KEY_FILE} <= files
    assert "tools/age/windows-x64/age.exe" in files and "tools/src/age-v1.3.2-source.tar.gz" in files
    public = str(disc_key.identity.recipient())
    for rel in files:
        content = (root / rel).read_bytes()
        assert MARKER not in content, rel  # treść tylko zaszyfrowana
        assert public.encode() not in content, rel  # klucz publiczny płyty nigdzie jawnie
        assert DISC_PASSWORD.encode() not in content, rel
    info = layout.read_info(root)
    assert info["encryption"]["key"] == layout.KEY_FILE and info["encryption"]["program"] == "age 1.3.2"
    assert info["seal"]["index"] == "seal/INDEX.txt.age" and info["tar"][0]["path"] == "data/LONG-PATHS.tar.age"
    assert not (root / ".sigelith-packing").exists()
    sizes = [(rel, os.stat(root / rel).st_size) for rel in files]
    assert export.estimate_bytes(plan, encrypted=True) >= layout.footprint(sizes)


def test_without_the_password_the_disc_checks_sums_seal_and_signatures(disc):
    _plan, _key, staged = disc
    result = verify.verify_disc(staged.root, Reporter(), sums_sha256=staged.sums_sha256)
    assert result.ok and result.intact and result.encrypted
    assert result.seal.proven and result.seal.signatures == 3 and result.seal.needs_password
    assert result.seal.content_matches is None and result.seal.proofs_ok is None
    assert "po podaniu hasła płyty" in result.describe()


def test_with_the_password_the_content_is_checked_in_the_same_reading(disc):
    _plan, _key, staged = disc
    result = verify.verify_disc(staged.root, Reporter(), sums_sha256=staged.sums_sha256, password=DISC_PASSWORD)
    assert result.ok and not result.seal.needs_password
    assert result.seal.content_matches and result.seal.proofs_ok and result.seal.proven
    with pytest.raises(DiscError, match="Hasło płyty się nie zgadza"):
        verify.verify_disc(staged.root, Reporter(), password="ZLE-HASLO-PLYTY-2026")


def test_a_changed_encrypted_file_is_caught_even_with_recomputed_sums(disc, tmp_path):
    _plan, _key, staged = disc
    root = tmp_path / "kopia-plyty"
    shutil.copytree(staged.root, root)
    target = root / "data" / "Dokumenty" / "duzy.bin.age"
    os.chmod(target, 0o600)
    data = bytearray(target.read_bytes())
    data[len(data) // 2] ^= 1
    target.write_bytes(bytes(data))
    assert not verify.verify_disc(root, Reporter()).intact  # sumy płyty łapią zmianę bez hasła
    (root / "SHA256SUMS").unlink()
    layout.write_sums(root)  # ktoś przeliczył sumy — bez hasła tego nie widać…
    assert verify.verify_disc(root, Reporter()).ok
    result = verify.verify_disc(root, Reporter(), password=DISC_PASSWORD)  # …z hasłem już tak
    assert not result.ok and "duzy.bin" in result.describe()


def test_the_disc_key_opens_only_with_the_password(disc):
    _plan, disc_key, staged = disc
    identity = encryption.open_key(staged.root, DISC_PASSWORD)
    assert identity == disc_key.identity
    with pytest.raises(DiscError):
        encryption.open_key(staged.root, DISC_PASSWORD.lower())
    plain = age.decrypt_bytes((staged.root / "data" / "Dokumenty" / "Umowy" / "umowa najmu żółw.txt.age").read_bytes(),
                              [identity])
    assert plain == MARKER + b" umowa"
    catalog_free = age.decrypt_bytes((staged.root / "seal" / "INDEX.txt.age").read_bytes(), [identity])
    assert catalog_free.startswith(b"TVB-INDEX 1\n")


def test_readme_explains_the_encrypted_disc_in_three_languages(disc):
    _plan, _key, staged = disc
    text = (staged.root / "README.txt").read_text(encoding="utf-8-sig")
    for marker in ("Szyfrowanie:", "Encryption:", "Verschlüsselung:", layout.KEY_FILE, "c2sp.org/age",
                   "Kartę płyty z hasłem trzymaj osobno", "-d -i key.txt", "tar -xf data\\LONG-PATHS.tar"):
        assert marker in text, marker
    assert [line for line in text.replace("\r\n", "\n").splitlines()
            if len(line) > 80 and "https://" not in line] == []


def test_encrypted_catalog_of_earlier_discs(tmp_path, beattime):  # noqa: F811
    from cleanvault.disc import register

    reg = register.Register(tmp_path / "rejestr")
    reg.add(register.DiscRecord("SGL-20261020-001", 1, "2026-10-20T10:00:00Z", "bd-r", 1, 3, location="szafa"),
            [("Dokumenty/stary.txt", 3, "d" * 64)])
    _plan, disc_key, staged = _stage(tmp_path, beattime, catalog=reg)
    files = set(layout.walk(staged.root / "catalog"))
    assert files == {"register.json.age", "files/SGL-20261020-001.tsv.age"}
    document = age.decrypt_bytes((staged.root / "catalog" / "register.json.age").read_bytes(), [disc_key.identity])
    assert json.loads(document)["discs"][0]["location"] == "szafa"
    assert verify.verify_disc(staged.root, Reporter(), password=DISC_PASSWORD).ok


def test_password_generator_and_rules():
    password = encryption.generate_password()
    groups = password.split("-")
    assert len(groups) == 5 and all(len(g) == 5 and set(g) <= set(encryption.PASSWORD_ALPHABET) for g in groups)
    assert not set("01IO") & set(encryption.PASSWORD_ALPHABET) and len(encryption.PASSWORD_ALPHABET) == 32
    assert encryption.password_problem(password) is None
    assert encryption.password_problem("") and encryption.password_problem("krotkie-123")
    assert encryption.password_problem("zażółć gęślą jaźń 2026")  # polskie litery — nie na każdej klawiaturze
    assert encryption.password_problem(" Haslo-plyty-2026")
    assert encryption.password_problem("Haslo-plyty-2026-dlugie") is None
    assert "DISC" not in repr(encryption.DiscEncryption(password)) and password not in repr(
        encryption.DiscEncryption(password))


# -------------------------------------------- odczyt bez programu, poleceniami z README


needs_windows = pytest.mark.skipif(sys.platform != "win32" or not AGE_EXE.is_file(), reason="age.exe i PowerShell")


@needs_windows
def test_the_age_program_decrypts_the_disc_with_the_readme_commands(tmp_path, beattime):  # noqa: F811
    """Krok c z README (PowerShell), litera w literę, programem age z płyty; krok b zastępuje
    tu open_key — age pyta o hasło w okienku konsoli (sprawdzone ręcznie 26.10.2026)."""
    _plan, _key, staged = _stage(tmp_path, beattime)
    copy = tmp_path / "P"
    shutil.copytree(staged.root, copy)
    for path in copy.rglob("*"):
        os.chmod(path, 0o700 if path.is_dir() else 0o600)
    (copy / "key.txt").write_bytes(age.identity_file(encryption.open_key(copy, DISC_PASSWORD), "2026-10-26T12:00:00Z"))
    loop = readme._age_loop("key.txt")
    assert "\n".join(loop) in (copy / "README.txt").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    script = "\n".join(line[8:] for line in loop)
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], cwd=copy,
                          capture_output=True, text=True, timeout=120, creationflags=getattr(
                              subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    source = tmp_path / "Dokumenty"
    assert (copy / "data" / "Dokumenty" / "Umowy" / "umowa najmu żółw.txt").read_bytes() == \
        (source / "Umowy" / "umowa najmu żółw.txt").read_bytes()
    assert (copy / "data" / "Dokumenty" / "duzy.bin").read_bytes() == (source / "duzy.bin").read_bytes()
    assert (copy / "data" / "Dokumenty" / "pusty.txt").read_bytes() == b""
    import tarfile

    with tarfile.open(copy / "data" / "LONG-PATHS.tar") as archive:
        member = archive.getmember("Dokumenty/" + "ż" * 130 + ".txt")
        assert archive.extractfile(member).read() == MARKER + b" dluga nazwa"


def test_the_disc_card_carries_the_password_or_room_for_it(disc, tmp_path):
    from PySide6.QtWidgets import QApplication

    from cleanvault.ui import disc_card_pdf

    QApplication.instance() or QApplication([])
    _plan, _key, staged = disc
    html = disc_card_pdf.card_html(staged.info, DISC_PASSWORD)
    assert DISC_PASSWORD in html and LABEL in html and layout.KEY_FILE in html
    for marker in ("Karta płyty", "Disc card", "Disc-Karte", "Bez hasła nikt", "Without the password",
                   "Ohne Passwort", "README.txt"):
        assert marker in html, marker
    blank = disc_card_pdf.card_html(staged.info, None)
    assert DISC_PASSWORD not in blank and "____" in blank
    target = disc_card_pdf.write_card(staged.info, DISC_PASSWORD, tmp_path / "karta.pdf")
    assert target.read_bytes().startswith(b"%PDF") and target.stat().st_size > 5000
