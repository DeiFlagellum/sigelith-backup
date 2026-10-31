"""Stempel „2 z 3”: kwit dziennika i podpisy strażników Sigelith (``sigelith-cosign-v1``).

Stempel Sigelith jest wiarygodny, gdy popierają go dowolne DWA z trzech podpisów: klucz
dziennika (kwit ``sigelith-receipt-v1``) i dwaj strażnicy. Strażnik to osobny program na
osobnej maszynie i osobnym koncie (AWS Lambda z kluczem w KMS; serwer niezależnego
operatora), który co minutę sam czyta publiczny dziennik, sprawdza go według WŁASNEGO
zegara i podpisuje stan drzewa (norma: github.com/DeiFlagellum/sigelith-cosigner,
PROTOCOL.md). Podrobienie albo przesunięcie stempla wymaga włamania do dwóch z trzech
osobnych systemów, a jeden z nich prowadzi niezależny operator.

Moduł to weryfikator strony /proof/ (``cosign-verify.js``) przeniesiony 1:1 — te same kody
wyników i te same wektory testowe. Klucze są przypięte tutaj, nie brane z odpowiedzi
serwera ani z podpisu: serwer dostarcza tylko dane, a gdyby je podmienił, podpis albo
ścieżka do podpisanego korzenia przestaną się zgadzać.

Lustra kluczy: klucz dziennika = :data:`proof.PINNED_KEYS`; strażnicy = beattime
``apps/tsa/cosign.py`` COSIGNERS = ``cosign-verify.js`` = ``sigelith-verify.php``. Nowy
strażnik albo rotacja klucza = wszystkie miejsca naraz.

Płyta archiwalna zapisuje kwit i potwierdzenia strażników w pliku :data:`PROOF_FORMAT`
obok ``.beatproof`` — dowód zostaje sprawdzalny także wtedy, gdyby serwera Sigelith już
nie było.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass, field

from . import proof

LOG_HOST = "sigelith.org"
#: Ilu podpisów trzeba (z trzech).
REQUIRED = 2
#: Plik na płycie (``<oznakowany plik>.cosign.json``): kwit i potwierdzenia strażników dla jednego skrótu.
PROOF_FORMAT = "sigelith-cosign-proof-v1"


@dataclass(frozen=True)
class Cosigner:
    name: str
    key: str
    operator: str


COSIGNERS: tuple[Cosigner, ...] = (
    Cosigner("aws-eu-central-1", "Ygye4iueq29lzAyJAOLnoIeQWOziNniUu7aOAJCfPEg=", "Sigelith"),
    Cosigner("konveria", "M4xZMLdCTHlh4jMmYBuE4/qHqRTSJcb/rGQousTYsCw=", "Konveria, an independent operator"),
)

RECEIPT_V1 = "sigelith-receipt-v1"
_RECEIPT_FIELDS = frozenset({"chain_hash", "digest", "key", "seq", "sig", "utc", "v"})
COSIGN_V1 = "sigelith-cosign-v1"
_COSIGN_FIELDS = frozenset({"cosigner", "key", "last_chain_hash", "last_seq", "log", "root", "sig", "since", "size",
                            "time", "v"})
_ENTRY_V1 = "beattime-entry-v1"
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_PRINTABLE = re.compile(r"[\x20-\x7e]*")
_MAX_PATH = 64
_SAFE = 2**53
#: Kody, które nie są niezgodnością: strażnik jeszcze nie podpisał albo nie ma czego sprawdzać.
_NOT_FAILED = ("pending", "missing")


class _Fail(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Signer:
    """Jeden z trzech podpisów. ``code``: ``None`` (zgodny), ``pending`` (strażnik jeszcze nie
    podpisał), ``missing``, ``structure``, ``key``, ``log``, ``signature``, ``digest``, ``path``."""

    kind: str  # "log" | "cosigner"
    name: str | None
    operator: str | None
    ok: bool = False
    code: str | None = None
    #: okno czasu z podpisanego dokumentu strażnika (PROTOCOL.md 5): wpisu jeszcze nie było
    #: o ``after`` (``None`` — strażnik nie widział wcześniejszego stanu), był najpóźniej o ``by``
    after: str | None = None
    by: str | None = None


@dataclass
class StampCheck:
    digest: str
    entry: dict | None
    signers: list[Signer] = field(default_factory=list)
    required: int = REQUIRED

    @property
    def valid(self) -> int:
        return sum(1 for signer in self.signers if signer.ok)

    @property
    def failed(self) -> int:
        """Podpisy obecne, ale NIEZGODNE — sygnał alarmowy niezależnie od wyniku."""
        return sum(1 for signer in self.signers if not signer.ok and signer.code not in _NOT_FAILED)

    @property
    def ok(self) -> bool:
        return self.valid >= self.required


def _log_keys() -> tuple[str, ...]:
    return tuple(pinned["public_key"] for pinned in proof.PINNED_KEYS)


def _is_int(value: object, minimum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and minimum <= value < _SAFE


def _hex64(value: object) -> bool:
    return isinstance(value, str) and _HEX64.fullmatch(value) is not None


def _utc(value: object) -> bool:
    return isinstance(value, str) and _UTC.fullmatch(value) is not None


def _b64(value: object, length: int, what: str) -> bytes:
    """Kanoniczne base64 o znanej długości (inny zapis tego samego klucza = odrzucenie)."""
    if not isinstance(value, str):
        raise _Fail("structure", f"{what}: not base64")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise _Fail("structure", f"{what}: not base64") from None
    if len(raw) != length or base64.b64encode(raw).decode("ascii") != value:
        raise _Fail("structure", f"{what}: {length} bytes, canonical base64")
    return raw


def jcs(value: object) -> str:
    """Kanoniczny JSON — podzbiór RFC 8785 używany przez Sigelith: klucze ASCII posortowane,
    bez spacji, liczby całkowite poniżej 2^53, napisy z drukowalnego ASCII. Wszystko spoza
    podzbioru odrzucamy, zamiast zgadywać bajty."""
    if value is None or isinstance(value, bool):
        return json.dumps(value)
    if isinstance(value, int):
        if not -_SAFE < value < _SAFE:
            raise _Fail("structure", "JCS: integers only")
        return str(value)
    if isinstance(value, str):
        if _PRINTABLE.fullmatch(value) is None:
            raise _Fail("structure", "JCS: printable ASCII strings only")
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ",".join(jcs(item) for item in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value)
        for key in keys:
            if not isinstance(key, str) or not key or _PRINTABLE.fullmatch(key) is None:
                raise _Fail("structure", "JCS: ASCII keys only")
        return "{" + ",".join(json.dumps(key) + ":" + jcs(value[key]) for key in keys) + "}"
    raise _Fail("structure", "JCS: unsupported value")


def _without_sig(document: dict) -> dict:
    return {key: item for key, item in document.items() if key != "sig"}


def _ed25519(key_b64: object, message: bytes, sig_b64: object) -> bool:
    from Cryptodome.Signature import eddsa

    key = _b64(key_b64, 32, "key")
    signature = _b64(sig_b64, 64, "sig")
    try:
        eddsa.new(eddsa.import_public_key(key), "rfc8032").verify(message, signature)
    except ValueError:
        return False
    return True


def leaf_hash(seq: int, digest: str, utc: str) -> bytes:
    """Liść drzewa globalnego (LOG.md 4): wpis z numerem, odciskiem i czasem."""
    return hashlib.sha256(b"\x00" + f"{_ENTRY_V1}|{seq}|{digest}|{utc}".encode()).digest()


def root_from_audit_path(leaf_index: object, tree_size: object, leaf: bytes, path: object) -> bytes:
    """Korzeń ze ścieżki audytowej — RFC 9162 2.1.3.2; błąd = ścieżka do niczego nie prowadzi."""
    if not _is_int(leaf_index, 0) or not _is_int(tree_size, 1) or leaf_index >= tree_size:  # type: ignore[operator]
        raise _Fail("path", "leaf index outside the tree")
    if not isinstance(path, list) or len(path) > _MAX_PATH or not all(_hex64(step) for step in path):
        raise _Fail("path", "audit path: up to 64 hashes, hex")
    fn, sn, node = int(leaf_index), int(tree_size) - 1, leaf  # type: ignore[call-overload]
    for step in path:
        if sn == 0:
            raise _Fail("path", "audit path too long")
        sibling = bytes.fromhex(step)
        if fn % 2 == 1 or fn == sn:
            node = hashlib.sha256(b"\x01" + sibling + node).digest()
            if fn % 2 == 0:
                while fn % 2 == 0 and fn != 0:
                    fn //= 2
                    sn //= 2
        else:
            node = hashlib.sha256(b"\x01" + node + sibling).digest()
        fn //= 2
        sn //= 2
    if sn != 0:
        raise _Fail("path", "audit path too short")
    return node


def check_receipt(
    receipt: object, digest: str, log_keys: tuple[str, ...] | None = None,
) -> tuple[bool, str | None, dict | None]:
    """Kwit ``sigelith-receipt-v1`` — podpis klucza dziennika pod wpisem.

    Wynik: (zgodny, kod, wpis ``{seq, digest, utc}``); kod ``None``, gdy wszystko się zgadza.
    """
    keys = _log_keys() if log_keys is None else log_keys
    try:
        if not isinstance(receipt, dict) or set(receipt) != _RECEIPT_FIELDS:
            raise _Fail("structure", "receipt fields")
        if (receipt["v"] != RECEIPT_V1 or not _is_int(receipt["seq"], 1) or not _hex64(receipt["digest"])
                or not _utc(receipt["utc"]) or not _hex64(receipt["chain_hash"])):
            raise _Fail("structure", "receipt fields")
        if receipt["digest"] != digest:
            raise _Fail("digest", "the receipt is for another digest")
        if receipt["key"] not in keys:
            raise _Fail("key", "not signed by a pinned log key")
        message = f"{RECEIPT_V1}|{jcs(_without_sig(receipt))}".encode("ascii")
        if not _ed25519(receipt["key"], message, receipt["sig"]):
            raise _Fail("signature", "the receipt signature does not verify")
    except _Fail as exc:
        return False, exc.code, None
    return True, None, {"seq": receipt["seq"], "digest": receipt["digest"], "utc": receipt["utc"]}


def check_cosignature(conf: object, entry: dict, cosigners: tuple[Cosigner, ...] | None = None) -> Signer:
    """Potwierdzenie strażnika (jeden element ``confirmations`` z GET /api/proof/cosign) dla
    wpisu ``{seq, digest, utc}``. Okno czasu liczone z PODPISANEGO dokumentu (PROTOCOL.md 5),
    nie z pól ``seen_after``/``seen_by`` odpowiedzi."""
    name = conf.get("cosigner") if isinstance(conf, dict) else None
    pinned = next((c for c in cosigners or COSIGNERS if c.name == name), None) if isinstance(name, str) else None
    out = Signer("cosigner", name if isinstance(name, str) else None, pinned.operator if pinned else None)
    try:
        if pinned is None or not isinstance(conf, dict):
            raise _Fail("key", "not a pinned cosigner")
        doc = conf.get("cosignature")
        if not isinstance(doc, dict) or set(doc) != _COSIGN_FIELDS or doc["v"] != COSIGN_V1:
            raise _Fail("structure", "cosignature fields")
        if doc["cosigner"] != pinned.name or doc["key"] != pinned.key:
            raise _Fail("key", "not the pinned cosigner key")
        if doc["log"] != LOG_HOST:
            raise _Fail("log", "a cosignature of another log")
        if not _is_int(doc["size"], 1) or not _hex64(doc["root"]) or not _utc(doc["time"]):
            raise _Fail("structure", "cosignature fields")
        since = doc["since"]
        if since is not None and not (isinstance(since, dict) and set(since) == {"size", "time"}
                                      and _is_int(since["size"], 0) and _utc(since["time"])):
            raise _Fail("structure", "cosignature since")
        message = f"{COSIGN_V1}|{jcs(_without_sig(doc))}".encode("ascii")
        if not _ed25519(pinned.key, message, doc["sig"]):
            raise _Fail("signature", "the cosignature does not verify")
        if not _is_int(conf.get("tree_size"), 1) or conf["tree_size"] != doc["size"]:
            raise _Fail("path", "tree size differs from the cosignature")
        leaf = leaf_hash(entry["seq"], entry["digest"], entry["utc"])
        if root_from_audit_path(conf.get("leaf_index"), doc["size"], leaf, conf.get("audit_path")).hex() != doc["root"]:
            raise _Fail("path", "the audit path does not lead to the signed root")
    except _Fail as exc:
        out.code = exc.code
        return out
    out.ok = True
    out.by = doc["time"]
    if since is not None and since["size"] <= conf["leaf_index"]:
        out.after = since["time"]
    return out


def check_stamp(
    digest: str,
    receipt: object,
    response: object,
    log_keys: tuple[str, ...] | None = None,
    cosigners: tuple[Cosigner, ...] | None = None,
) -> StampCheck:
    """Pełne sprawdzenie stempla: kwit (``receipt`` z GET /api/proof/verify albo ``None``)
    i odpowiedź GET /api/proof/cosign dla odcisku ``digest``."""
    if receipt is not None:
        ok, code, entry = check_receipt(receipt, digest, log_keys)
    else:
        ok, code, entry = False, "missing", None
    result = StampCheck(digest, entry, [Signer("log", "log", "Sigelith", ok, code)])
    # Liść liczymy z podpisanego kwitu; bez niego z odpowiedzi — ścieżka i tak musi trafić
    # w korzeń, który podpisał strażnik, więc podmieniony numer albo czas nie przejdzie.
    body = response if isinstance(response, dict) else {}
    if entry is None and _is_int(body.get("seq"), 1) and _utc(body.get("utc")):
        entry = {"seq": body["seq"], "digest": digest, "utc": body["utc"]}
        result.entry = entry
    for pinned in cosigners or COSIGNERS:
        conf = _confirmation(body, pinned)
        if conf is None:
            result.signers.append(Signer("cosigner", pinned.name, pinned.operator, code="pending"))
        elif entry is None:
            result.signers.append(Signer("cosigner", pinned.name, pinned.operator, code="missing"))
        else:
            result.signers.append(check_cosignature(conf, entry, cosigners))
    return result


def _confirmation(body: dict, pinned: Cosigner) -> dict | None:
    """Potwierdzenie przypiętego strażnika — pierwsze z jego nazwą, jak na stronie /proof/."""
    confirmations = body.get("confirmations") if isinstance(body.get("confirmations"), list) else []
    return next((item for item in confirmations if isinstance(item, dict) and item.get("cosigner") == pinned.name),
                None)


# ------------------------------------------------------------------- płyta

#: Przepis sprawdzenia w pliku na płycie — jak ``how_to_verify`` w ``.beatproof``.
HOW_TO_VERIFY = (
    "1) Take the keys from independent copies: the log key from https://sigelith.org/spec/#keys and "
    "the cosigner keys from https://sigelith.org/spec/#cosigners and github.com/DeiFlagellum/sigelith-cosigner "
    '— "pinned" only shows the keys this program used. 2) Receipt: SHA-256 of the stamped file = "digest"; '
    'Ed25519 signature "sig" over ASCII("sigelith-receipt-v1|") + JCS(receipt without "sig") with the log key. '
    '3) Each confirmation in "cosign": Ed25519 signature "sig" of "cosignature" over ASCII("sigelith-cosign-v1|") '
    '+ JCS(cosignature without "sig") with the key of that cosigner; leaf = SHA-256(0x00 || ASCII('
    '"beattime-entry-v1|" + seq + "|" + digest + "|" + utc)) with seq and utc from the receipt (or from "cosign"); '
    'fold "audit_path" as in RFC 9162 2.1.3.2 with "leaf_index" and the tree size "size" — the result must equal '
    '"root" in the cosignature. 4) The stamp holds when any 2 of these 3 signatures verify. Each cosigner saw the '
    'entry in the log no later than its "time"; when since.size <= leaf_index, the entry was not in the log yet at '
    "since.time. JCS here: keys sorted, no spaces, integers only (a subset of RFC 8785). Full rules: "
    "sigelith-cosigner PROTOCOL.md, section 7."
)


def fetch(client: proof.BeatTimeClient, digest: str) -> tuple[dict | None, object]:
    """Kwit i potwierdzenia strażników — pobierane wyłącznie po skrócie, jak na stronie /proof/.

    Zwraca (kwit albo ``None``, odpowiedź GET /api/proof/cosign). Błąd sieci → ``ProofError``.
    """
    found = client.verify(digest)
    receipt = found.get("receipt") if isinstance(found, dict) else None
    return (receipt if isinstance(receipt, dict) else None), client.cosign(digest)


def proof_document(check: StampCheck, receipt: object, response: object, generator: str, fetched: str) -> dict | None:
    """Plik :data:`PROOF_FORMAT` z SAMYMI zgodnymi podpisami; ``None``, gdy żaden się nie zgadza.

    Niezgodny podpis nie trafia na płytę — dowodem jest tylko to, co się sprawdza; alarm
    o niezgodności dostaje człowiek przygotowujący płytę. Z potwierdzeń zostają pola, które
    sprawdzenie liczy (bez ``seen_after``/``seen_by`` — okno czasu daje podpisany dokument).
    """
    body = response if isinstance(response, dict) else {}
    by_name = {signer.name: signer for signer in check.signers if signer.kind == "cosigner"}
    confirmations = []
    for pinned in COSIGNERS:
        conf = _confirmation(body, pinned)
        signer = by_name.get(pinned.name)
        if conf is not None and signer is not None and signer.ok:
            confirmations.append({key: conf[key] for key in
                                  ("cosigner", "leaf_index", "tree_size", "audit_path", "cosignature")})
    log_ok = check.signers[0].ok
    if check.entry is None or not (log_ok or confirmations):
        return None
    return {
        "format": PROOF_FORMAT,
        "generator": generator,
        "authority": proof.BASE_URL,
        "digest": check.digest,
        "fetched": fetched,
        "rule": "The stamp holds when any 2 of 3 signatures verify: the log key (receipt) and the cosigners.",
        "receipt": receipt if log_ok else None,
        "cosign": {"digest": check.digest, "seq": check.entry["seq"], "utc": check.entry["utc"],
                   "confirmations": confirmations},
        "pinned": {"log": list(_log_keys()),
                   "cosigners": [{"name": c.name, "key": c.key, "operator": c.operator} for c in COSIGNERS]},
        "how_to_verify": HOW_TO_VERIFY,
    }
