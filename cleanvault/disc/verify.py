"""Sprawdzanie płyty archiwalnej: każdy plik, pieczęć bez sieci, dowody plików.

Ta sama procedura sprawdza płytę w napędzie, zamontowany obraz i kopię płyty w folderze:

1. ``SHA256SUMS`` — każdy plik czytany do końca i porównany z sumą. Tą drogą pójdzie każdy
   przyszły czytelnik płyty. Brakujące, nieczytelne i obce pliki liczymy osobno.
2. Pieczęć bez sieci — oświadczenie zgodne ze spisem, potwierdzenie Sigelith (droga
   w drzewie tygodnia i podpis tygodnia kluczem wpisanym w program), kotwica w Bitcoinie.
3. Treść — pliki z ``data/`` (także z archiwów tar) zgodne z oznakowanym spisem wersji,
   a każdy dowód z ``seal/file-proofs.jsonl`` prowadzi do korzenia z oświadczenia. Część pliku
   większego niż płyta (``plik.001`` — zestaw płyt, sets.py) sprawdzają tu sumy i rozmiar
   z opisu płyty; treść całości — dopiero po złożeniu części ze wszystkich płyt zestawu.

Płyta szyfrowana: bez hasła sprawdzamy sumy, pieczęć i podpisy (są jawne); z hasłem płyty
każdy zaszyfrowany plik danych jest przy tym samym czytaniu odszyfrowywany — treść porównana ze
spisem i dowodami bez drugiego czytania płyty.

Pliki PAR2 obejmuje ``SHA256SUMS``, więc całej płyty nie czytamy drugi raz programem par2.
Uszkodzenia naprawia się na kopii płyty w folderze (par2.py).

Surowy odczyt (:func:`raw_matches`) porównuje bajty z urządzenia z plikiem obrazu.
Zamontowany obraz oddaje przez urządzenie tylko część woluminu UDF (bez końcowych
deskryptorów zapasowych — sprawdzone 26.10.2026), dlatego wynik mówi też, ile bajtów
porównano.
"""

from __future__ import annotations

import hashlib
import json
import os
import tarfile
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from .. import age, cosign, fileproof, proof, sigelith
from ..engine import Reporter
from ..i18n import tr
from ..log import get_logger
from ..paths import contained_path, long_path
from . import DiscError, layout
from .encryption import AgeFile, Tee, open_key

log = get_logger("disc.verify")

_CHUNK = 1024 * 1024


@dataclass
class SealCheck:
    kind: str = ""                 # "statement", "index"
    status: str = ""               # stan z opisu płyty: "complete", "signed", "stamped", "pending"
    digest: str = ""
    proven: bool = False           # oświadczenie i spis zgodne, podpis tygodnia sprawdzony
    #: potwierdzenie bez podpisu tygodnia — płyta nagrana, zanim tydzień stempla się zamknął
    waiting: bool = False
    bitcoin: bool = False
    content_matches: bool | None = None   # pliki płyty zgodne z oznakowanym spisem
    proofs_ok: bool | None = None          # dowody plików prowadzą do korzenia pieczęci
    #: zgodne podpisy „2 z 3” z pliku obok potwierdzenia (kwit i strażnicy); None — płyta ich nie ma
    signatures: int | None = None
    #: płyta szyfrowana sprawdzona bez hasła: spis, dowody i treść czekają na hasło płyty
    needs_password: bool = False
    #: pliki, których na płycie jest tylko część — treść całości sprawdza się po złożeniu części
    split: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


@dataclass
class DiscCheck:
    root: Path
    label: str = ""
    info: dict = field(default_factory=dict)
    checked: int = 0
    bad: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    #: ścieżki z płyty wychodzące poza nią albo niedozwolone — nie czytamy ich (obca płyta)
    unsafe: list[str] = field(default_factory=list)
    sums_sha256: str = ""
    sums_differ: bool = False      # SHA256SUMS inny niż zapisany w rejestrze
    seal: SealCheck | None = None
    cancelled: bool = False
    encrypted: bool = False        # płyta szyfrowana (age)

    @property
    def intact(self) -> bool:
        """Każdy plik płyty czytelny i zgodny z sumą."""
        return (self.checked > 0 and not self.cancelled and not self.sums_differ
                and not (self.bad or self.missing or self.unreadable or self.extra or self.unsafe))

    @property
    def ok(self) -> bool:
        """Płyta cała, a jeśli ma pieczęć — pieczęć i treść się zgadzają."""
        if not self.intact:
            return False
        seal = self.seal
        return seal is None or (not seal.problems and seal.content_matches is not False
                                and seal.proofs_ok is not False)

    def describe(self) -> str:
        if self.cancelled:
            return tr("Sprawdzanie płyty przerwane.")
        parts = []
        if self.bad:
            parts.append(tr("zmienione: {files}").format(files=_names(self.bad)))
        if self.missing:
            parts.append(tr("brakujące: {files}").format(files=_names(self.missing)))
        if self.unreadable:
            parts.append(tr("nieczytelne albo uszkodzone: {files}").format(files=_names(self.unreadable)))
        if self.extra:
            parts.append(tr("pliki spoza spisu sum: {files}").format(files=_names(self.extra)))
        if self.unsafe:
            parts.append(tr("ścieżki niedozwolone: {files}").format(files=_names(self.unsafe)))
        if self.sums_differ:
            parts.append(tr("spis sum różni się od zapisanego w rejestrze płyt"))
        if self.seal is not None:
            parts.extend(self.seal.problems)
        if parts:
            return tr("Płyta {label} ma problemy — {details}.").format(label=self.label, details="; ".join(parts))
        lines = [tr("Płyta {label} jest cała: wszystkie pliki zgodne z sumami ({count}).").format(
            label=self.label, count=self.checked)]
        if self.seal is not None and self.seal.needs_password:
            lines.append(tr("Treść płyty szyfrowanej sprawdzisz po podaniu hasła płyty."))
        if self.seal is not None and self.seal.waiting:
            lines.append(tr("Potwierdzenie Sigelith na płycie nie ma jeszcze podpisu tygodnia — pełny dowód czasu "
                            "pokaże strona podana w README płyty."))
        return " ".join(lines)


def _names(items: list[str], limit: int = 5) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" (+{len(items) - limit})" if len(items) > limit else "")


# ------------------------------------------------------------------- płyta


def verify_disc(root: Path, reporter: Reporter, sums_sha256: str = "", password: str | None = None) -> DiscCheck:
    """Sprawdza płytę (napęd, zamontowany obraz albo folder z kopią płyty).

    ``sums_sha256`` — suma pliku SHA256SUMS z rejestru płyt; gdy podana, spis sum na
    płycie musi być tym samym spisem, który powstał przy nagraniu. ``password`` — hasło
    płyty szyfrowanej; złe hasło → :class:`DiscError` (zanim czytanie płyty ruszy).
    """
    root = Path(root)
    try:
        info = layout.read_info(root)
    except (OSError, ValueError) as exc:
        raise DiscError(tr("To nie jest płyta archiwalna Sigelith Backup (brak opisu {name}).").format(
            name=layout.INFO_NAME)) from exc
    result = DiscCheck(root, str(info.get("label") or ""), info)
    result.encrypted = isinstance(info.get("encryption"), dict)
    identity = open_key(root, password) if result.encrypted and password else None
    try:
        raw_sums = Path(long_path(root / layout.SUMS_NAME)).read_bytes()
        sums = layout.read_sums(raw_sums)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise DiscError(tr("Spis sum na płycie jest nieczytelny: {error}").format(error=exc)) from exc
    result.sums_sha256 = hashlib.sha256(raw_sums).hexdigest()
    result.sums_differ = bool(sums_sha256) and sums_sha256 != result.sums_sha256

    reporter.stage(tr("Płyta: sprawdzanie plików…"))
    digests: dict[str, str] = {}
    plain: dict[str, object] = {}  # płyta szyfrowana z hasłem: treść odszyfrowana przy tym samym czytaniu
    data = str(info.get("data") or layout.DATA_DIR) + "/"
    tars = {item.get("path") for item in info.get("tar") or [] if isinstance(item, dict)}
    result.unsafe = sorted(set(layout.unsafe_keys(sums)) | set(layout.awkward_keys(sums)))
    total = len(sums)
    for number, (rel, expected) in enumerate(sorted(sums.items()), 1):
        if reporter.cancelled:
            result.cancelled = True
            return result
        reporter.file(rel, number, total)
        path = _inside(root, rel)
        if path is None:
            continue  # już w ``unsafe``: ścieżki z obcej płyty nie czytamy
        if not Path(long_path(path)).is_file():
            result.missing.append(rel)
            continue
        try:
            if identity is not None and rel.startswith(data) and rel.endswith(layout.AGE_SUFFIX):
                digest, content = _hash_decrypting(path, identity, reporter, rel in tars)
                plain[rel] = content
            else:
                digest = _hash(path, reporter)
        except OSError as exc:
            log.warning("Płyta %s: %s nieczytelny: %s", result.label, rel, exc)
            result.unreadable.append(rel)
            continue
        if digest is None:
            result.cancelled = True
            return result
        result.checked += 1
        digests[rel] = digest
        if digest != expected:
            result.bad.append(rel)
    on_disc = set(layout.walk(root)) - {layout.SUMS_NAME}
    result.extra = sorted(on_disc - set(sums))

    if isinstance(info.get("seal"), dict):
        reporter.stage(tr("Płyta: sprawdzanie pieczęci…"))
        result.seal = check_seal(root, info, digests, reporter, identity, plain if result.encrypted else None)
    return result


def _inside(root: Path, rel: object) -> Path | None:
    """Plik płyty pod ścieżką z płyty — tylko bezpieczną i leżącą w obrębie płyty.

    Nazwy zastrzeżone Windows też odrzucamy: ``data/nul`` z obcej płyty otworzyłby
    urządzenie systemowe, nie plik. Na płytach programu takie pliki leżą w archiwum tar.
    """
    if not isinstance(rel, str) or layout.unsafe_keys([rel]) or layout.awkward_keys([rel]):
        return None
    return contained_path(root, rel)


def _hash(path: Path, reporter: Reporter) -> str | None:
    digest = hashlib.sha256()
    with open(long_path(path), "rb") as handle:
        while chunk := handle.read(_CHUNK):
            if reporter.cancelled:
                return None
            digest.update(chunk)
            reporter.advance(len(chunk))
    return digest.hexdigest()


def _hash_decrypting(path: Path, identity: age.X25519Identity, reporter: Reporter,
                     tar: bool) -> tuple[str | None, object]:
    """SHA-256 pliku z płyty i przy tym samym czytaniu jego odszyfrowana treść.

    Treść: (rozmiar, SHA-256), przy archiwum tar — słownik członków (ścieżka → rozmiar
    i SHA-256); błąd odszyfrowania — wyjątek (treść niezgodna); ``(None, None)`` — przerwane.
    """
    disc = hashlib.sha256()
    with open(long_path(path), "rb") as handle:
        tee = Tee(handle, disc)
        try:
            reader = age.Reader(tee, [identity])  # type: ignore[arg-type]
            content: object = _tar_members(AgeFile(reader), reporter) if tar else _plain_digest(reader, reporter)
        except (age.AgeError, tarfile.TarError, EOFError) as exc:
            log.warning("Płyta: %s nie do odszyfrowania: %s", path.name, exc)
            content = exc
        if content is None:
            return None, None
        tee.drain(_CHUNK)  # reszta pliku do sumy z SHA256SUMS
    return disc.hexdigest(), content


def _plain_digest(reader: age.Reader, reporter: Reporter) -> tuple[int, str] | None:
    digest = hashlib.sha256()
    size = 0
    for chunk in reader:
        if reporter.cancelled:
            return None
        digest.update(chunk)
        size += len(chunk)
        reporter.advance(len(chunk))
    return size, digest.hexdigest()


def _tar_members(stream: AgeFile, reporter: Reporter) -> dict[str, tuple[int, str]] | None:
    members: dict[str, tuple[int, str]] = {}
    with tarfile.open(fileobj=stream, mode="r|") as archive:  # type: ignore[call-overload]
        for member in archive:
            if reporter.cancelled:
                return None
            if not member.isfile():
                continue
            handle = archive.extractfile(member)
            digest = hashlib.sha256()
            while handle is not None and (chunk := handle.read(_CHUNK)):
                digest.update(chunk)
                reporter.advance(len(chunk))
            members[member.name] = (member.size, digest.hexdigest())
    return members


# ------------------------------------------------------------------ pieczęć


def _seal_file(root: Path, rel: object, identity: age.X25519Identity | None) -> bytes | None:
    """Plik pieczęci z płyty; zaszyfrowany (``.age``) — po odszyfrowaniu kluczem płyty.

    ``rel`` może być nazwą po odszyfrowaniu (oznakowany spis sprzed 3.0 na płycie
    szyfrowanej). ``None`` — plik jest zaszyfrowany, a hasła płyty nie podano.
    """
    if not isinstance(rel, str):
        raise OSError(str(rel))
    for name in (rel,) if rel.endswith(layout.AGE_SUFFIX) else (rel, rel + layout.AGE_SUFFIX):
        path = _inside(root, name)
        if path is None or not Path(long_path(path)).is_file():
            continue
        data = Path(long_path(path)).read_bytes()
        if not name.endswith(layout.AGE_SUFFIX):
            return data
        if identity is None:
            return None
        try:
            return age.decrypt_bytes(data, [identity])
        except age.AgeError as exc:
            raise OSError(f"{name}: {exc}") from exc
    raise OSError(rel)


def check_seal(root: Path, info: dict, digests: dict[str, str], reporter: Reporter,
               identity: age.X25519Identity | None = None, plain: dict[str, object] | None = None) -> SealCheck:
    """Pieczęć płyty bez sieci; ``digests`` — sumy plików przeczytanych przy sprawdzaniu sum.

    Płyta szyfrowana: ``identity`` — klucz płyty (z hasła), ``plain`` — treść odszyfrowana
    przy sprawdzaniu sum. Bez klucza spis, dowody i treść czekają na hasło (``needs_password``).
    """
    section = info["seal"]
    check = SealCheck(str(section.get("kind") or ""), str(section.get("status") or ""),
                      str(section.get("digest") or ""))
    try:
        stamped = _seal_file(root, section.get("stamped"), identity)
        # bez spisu, gdy płyta ma część wersji — wzorcem są wtedy dowody plików
        index_bytes = _seal_file(root, section.get("index"), identity) if section.get("index") else None
    except OSError as exc:
        check.problems.append(tr("Brak plików pieczęci na płycie: {error}").format(error=exc))
        return check
    check.needs_password = stamped is None or (bool(section.get("index")) and index_bytes is None)
    entries = _index_entries(index_bytes) if index_bytes is not None else None
    if index_bytes is not None and entries is None:
        check.problems.append(tr("Spis wersji na płycie ma nieznany format."))
        return check

    parsed = None
    consistent: bool | None
    if stamped is None:  # oznakowany spis sprzed 3.0, zaszyfrowany — sprawdzimy po podaniu hasła
        consistent = None
    elif check.kind == "statement":
        parsed = fileproof.parse_statement(stamped)
        consistent = parsed is not None and (index_bytes is None or parsed["index"] == proof.digest_of(index_bytes))
    else:
        consistent = index_bytes is not None  # pieczęć sprzed 3.0: oznakowany jest sam spis
    if consistent is False or (stamped is not None and proof.digest_of(stamped) != check.digest):
        check.problems.append(tr("Pieczęć na płycie nie zgadza się ze spisem plików."))

    beatproof_rel = section.get("beatproof")
    if beatproof_rel:
        beatproof_path = _inside(root, beatproof_rel)
        try:
            if beatproof_path is None:
                raise OSError(str(beatproof_rel))
            beatproof = json.loads(Path(long_path(beatproof_path)).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            check.problems.append(tr("Brak plików pieczęci na płycie: {error}").format(error=exc))
            beatproof = None
        if isinstance(beatproof, dict):
            # Kreator pozwala nagrać płytę przed pełną pieczęcią: potwierdzenie bez podpisu tygodnia
            # to wtedy jej stan, nie błąd — czas udowodni dopiero podpis (strona /proof/ z README).
            check.waiting = beatproof.get("format") == sigelith.BEATPROOF_FORMAT and not (
                beatproof.get("week_closed") and beatproof.get("week_root") and beatproof.get("root_signature"))
            wrong = [] if check.waiting else list(sigelith.proof_problems(beatproof))
            if beatproof.get("digest") != check.digest:
                wrong.append(tr("Potwierdzenie Sigelith nie dotyczy tej pieczęci."))
            if wrong:
                check.problems.append(tr("Potwierdzenie Sigelith na płycie się nie sprawdza: {problems}").format(
                    problems="; ".join(wrong)))
            check.proven = bool(consistent) and not wrong and not check.waiting
            check.bitcoin = beatproof.get("ots_status") == "bitcoin"
    if section.get("cosign"):
        check.signatures = _signatures(root, section["cosign"], check)

    indexed = {key: (size, sha) for key, size, sha in entries} if entries is not None else None
    proven_files: dict[str, tuple[int, str]] = {}
    if parsed is not None and section.get("file_proofs"):
        check.proofs_ok, proven_files = _proofs(root, section["file_proofs"], parsed, indexed, check, identity)
        if check.proofs_ok is None:
            check.needs_password = True
    known = indexed if indexed is not None else proven_files
    if plain is None:
        check.content_matches = _content_matches(root, info, known, digests, check)
    elif identity is not None:
        check.content_matches = _content_matches_plain(info, known, plain, check)
    else:
        check.needs_password = True
    return check


def _part_files(info: dict, known: dict[str, tuple[int, str]], packed: Collection[str]) -> dict[str, tuple[str, int]]:
    """Pliki części na płycie: ścieżka (``data/plik.001``, ``….001.age``) → (klucz całości, rozmiar
    części z opisu płyty).

    Opis płyty nie jest podpisany, więc częścią — omijaną przy porównaniu treści ze spisem — jest
    tylko plik nazwany jak klucz z pieczęci z numerem części. Gdy ta nazwa sama jest plikiem
    z pieczęci, plik ten musi leżeć w archiwum tar tej płyty (``packed`` — klucze porównane
    w archiwach), jak przy zapisie płyty. Inaczej podmieniony plik dałoby się ukryć, ogłaszając
    go w opisie płyty częścią.
    """
    data = str(info.get("data") or layout.DATA_DIR) + "/"
    found: dict[str, tuple[str, int]] = {}
    for entry in info.get("parts") or []:
        key = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(key, str) or key not in known:
            continue
        for part in entry.get("parts") or []:
            rel = part.get("file") if isinstance(part, dict) else None
            size = part.get("size") if isinstance(part, dict) else None
            if not isinstance(rel, str) or not isinstance(size, int) or not rel.startswith(data):
                continue
            name = rel[len(data):].removesuffix(layout.AGE_SUFFIX)
            number = name[len(key) + 1:]
            if (name.startswith(key + ".") and number.isascii() and number.isdigit()
                    and (name not in known or name in packed)):
                found[rel] = (key, size)
    return found


def _signatures(root: Path, rel: object, check: SealCheck) -> int | None:
    """Podpisy „2 z 3” z płyty, sprawdzone bez sieci kluczami wpisanymi w program (cosign.py)."""
    path = _inside(root, rel)
    try:
        if path is None:
            raise OSError(str(rel))
        document = json.loads(Path(long_path(path)).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        check.problems.append(tr("Brak plików pieczęci na płycie: {error}").format(error=exc))
        return None
    if (not isinstance(document, dict) or document.get("format") != cosign.PROOF_FORMAT
            or document.get("digest") != check.digest):
        check.problems.append(tr("Podpisy strażników dziennika na płycie nie dotyczą tej pieczęci."))
        return None
    result = cosign.check_stamp(check.digest, document.get("receipt"), document.get("cosign"))
    wrong = [str(s.name) for s in result.signers if not s.ok and s.code not in ("pending", "missing")]
    if wrong:
        check.problems.append(tr("Podpisy pod stempel zapisane na płycie się nie zgadzają: {names}.").format(
            names=", ".join(wrong)))
    return result.valid


def _index_entries(index: bytes) -> list[tuple[str, int, str]] | None:
    lines = index.decode("utf-8", "replace").split("\n")
    if not lines or lines[0] != proof.INDEX_HEADER:
        return None
    entries = []
    for line in lines[1:]:
        if line:
            try:
                key, size, sha = line.rsplit("\t", 2)
                entries.append((key, int(size), sha))
            except ValueError:
                return None
    return entries


def _content_matches(root: Path, info: dict, known: dict[str, tuple[int, str]],
                     digests: dict[str, str], check: SealCheck) -> bool | None:
    """Pliki z ``data/`` i z archiwów tar zgodne z oznakowanym spisem (rozmiar i SHA-256);
    części plików podzielonych — rozmiar zgodny z opisem płyty."""
    data = str(info.get("data") or layout.DATA_DIR) + "/"
    tars = {item.get("path") for item in info.get("tar") or [] if isinstance(item, dict)}
    differ: list[str] = []
    packed: set[str] = set()
    for rel in sorted(t for t in tars if t):
        archive_path = _inside(root, rel)
        try:
            if archive_path is None:
                raise OSError(rel)
            with tarfile.open(long_path(archive_path)) as archive:
                for member in archive:
                    if not member.isfile():
                        continue
                    handle = archive.extractfile(member)
                    digest = hashlib.sha256()
                    while handle is not None and (chunk := handle.read(_CHUNK)):
                        digest.update(chunk)
                    packed.add(member.name)
                    if known.get(member.name) != (member.size, digest.hexdigest()):
                        differ.append(member.name)
        except (OSError, tarfile.TarError) as exc:
            log.warning("Archiwum %s nieczytelne: %s", rel, exc)
            differ.append(rel)
    pieces = _part_files(info, known, packed)
    check.split = sorted({key for rel, (key, _size) in pieces.items() if rel in digests})
    for rel, digest in digests.items():
        if not rel.startswith(data) or rel in tars:
            continue
        key = rel[len(data):]
        size = os.stat(long_path(root / rel)).st_size
        if rel in pieces:
            if size != pieces[rel][1]:
                differ.append(key)
            continue
        expected = known.get(key)
        if expected is None or expected != (size, digest):
            differ.append(key)
    if differ:
        check.problems.append(tr("Pliki na płycie różnią się od oznakowanego spisu: {files}").format(
            files=_names(sorted(differ))))
    return not differ


def _content_matches_plain(info: dict, known: dict[str, tuple[int, str]], plain: dict[str, object],
                           check: SealCheck) -> bool:
    """Płyta szyfrowana: treść odszyfrowana przy czytaniu płyty zgodna z oznakowanym spisem;
    część pliku podzielonego — odszyfrowana i rozmiaru z opisu płyty."""
    data = str(info.get("data") or layout.DATA_DIR) + "/"
    tars = {item.get("path") for item in info.get("tar") or [] if isinstance(item, dict)}
    packed = {name for rel in tars if isinstance(plain.get(rel), dict) for name in plain[rel]}  # type: ignore[union-attr]
    pieces = _part_files(info, known, packed)
    check.split = sorted({key for rel, (key, _size) in pieces.items() if rel in plain})
    differ: list[str] = []
    for rel, content in plain.items():
        if rel in tars:
            if not isinstance(content, dict):
                differ.append(rel)
                continue
            differ += [name for name, value in content.items() if known.get(name) != value]
            continue
        key = rel[len(data):-len(layout.AGE_SUFFIX)]
        if rel in pieces:
            if not isinstance(content, tuple) or content[0] != pieces[rel][1]:
                differ.append(key)
            continue
        if not isinstance(content, tuple) or known.get(key) != content:
            differ.append(key)
    if differ:
        check.problems.append(tr("Pliki na płycie różnią się od oznakowanego spisu: {files}").format(
            files=_names(sorted(differ))))
    return not differ


def _proofs(root: Path, rel: str, parsed: dict, indexed: dict[str, tuple[int, str]] | None,
            check: SealCheck, identity: age.X25519Identity | None = None,
            ) -> tuple[bool | None, dict[str, tuple[int, str]]]:
    """Każdy wiersz dowodów prowadzi od liścia pliku do korzenia z oświadczenia.

    Zwraca (wszystkie dobre, pliki potwierdzone dowodem: klucz → rozmiar i SHA-256) — przy
    płycie z częścią wersji to one są wzorcem treści. Gdy spis jest na płycie, każdy
    dowód musi się też zgadzać z jego wierszem.
    """
    wrong: list[str] = []
    proven: dict[str, tuple[int, str]] = {}
    try:
        data = _seal_file(root, rel, identity)
        if data is None:
            return None, proven  # zaszyfrowane — sprawdzimy po podaniu hasła płyty
        lines = data.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        check.problems.append(tr("Brak plików pieczęci na płycie: {error}").format(error=exc))
        return False, proven
    for line in lines:
        try:
            item = json.loads(line)
            key, size, sha = str(item["path"]), int(item["size"]), str(item["sha256"])
            start = fileproof.leaf(bytes.fromhex(item["salt"]), sha, size, bytes.fromhex(item["path_sha256"]))
            reached = fileproof.fold(start, item["merkle_path"]).hex()
            good = (reached == parsed["root"] and fileproof.path_digest(key).hex() == item["path_sha256"]
                    and (indexed is None or indexed.get(key) == (size, sha)))
        except (ValueError, KeyError, TypeError):
            key, good = line[:60], False
        if good:
            proven[key] = (size, sha)
        else:
            wrong.append(key)
    if wrong:
        check.problems.append(tr("Dowody plików na płycie nie prowadzą do korzenia pieczęci: {files}").format(
            files=_names(wrong)))
    return not wrong, proven


# ------------------------------------------------------------ surowy odczyt


def raw_matches(device: str, iso: Path, reporter: Reporter) -> tuple[bool, int]:
    """Bajty z urządzenia (np. ``\\\\.\\E:``) porównane z początkiem pliku obrazu.

    Zwraca (zgodne, ile bajtów porównano). Urządzenie może oddać mniej niż obraz
    (zamontowany obraz kończy się na woluminie UDF) — wtedy porównujemy tyle, ile oddało.
    """
    compared = 0
    size = os.stat(long_path(iso)).st_size
    with open(device, "rb", buffering=0) as raw, open(long_path(iso), "rb") as image:
        while compared < size:
            reporter.check_cancel()
            chunk = raw.read(min(_CHUNK, size - compared))
            if not chunk:
                break
            if image.read(len(chunk)) != chunk:
                return False, compared
            compared += len(chunk)
            reporter.advance(len(chunk))
    return compared > 0, compared
