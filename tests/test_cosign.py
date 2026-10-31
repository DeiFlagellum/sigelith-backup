"""Stempel „2 z 3”: kwit dziennika i podpisy strażników (cleanvault/cosign.py).

Te same wektory i te same przypadki co weryfikator strony /proof/
(beattime ``apps/web/jstests/cosign_verify.test.mjs``): LOG.md 10, PROTOCOL.md 7 i prawdziwe
wpisy z produkcji. Wektory to kopia ``apps/tsa/cosign_vectors.json`` — test lustra pilnuje,
żeby kopia i klucze strażników nie rozjechały się z repozytorium Sigelith.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import re
from pathlib import Path

import pytest

from cleanvault import cosign, proof

VECTORS = json.loads((Path(__file__).with_name("cosign_vectors.json")).read_text(encoding="utf-8"))
REAL = VECTORS["real"][0]
#: Repozytorium Sigelith — domyślnie obok tego repozytorium (jak w test_capsule.py).
SIGELITH_REPO = Path(os.environ.get("SIGELITH_REPO", Path(__file__).resolve().parents[2] / "beattime"))


def _h(*parts: bytes) -> bytes:
    return hashlib.sha256(b"".join(parts)).digest()


def _leaf_of(number: int) -> bytes:
    return _h(b"\x00", f"leaf {number}".encode())


def _split(n: int) -> int:
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def _mth(leaves: list[bytes]) -> bytes:
    """Korzeń RFC 9162 wprost z definicji — niezależnie od sprawdzanego kodu."""
    if len(leaves) == 1:
        return leaves[0]
    k = _split(len(leaves))
    return _h(b"\x01", _mth(leaves[:k]), _mth(leaves[k:]))


def _path(m: int, leaves: list[bytes]) -> list[bytes]:
    if len(leaves) == 1:
        return []
    k = _split(len(leaves))
    if m < k:
        return [*_path(m, leaves[:k]), _mth(leaves[k:])]
    return [*_path(m - k, leaves[k:]), _mth(leaves[:k])]


def _flip(b64: str) -> str:
    raw = bytearray(base64.b64decode(b64))
    raw[5] ^= 1
    return base64.b64encode(bytes(raw)).decode()


def _codes(result: cosign.StampCheck) -> dict:
    return {signer.name: signer.code for signer in result.signers}


def _check(verify: dict, cosign_response: object) -> cosign.StampCheck:
    return cosign.check_stamp(REAL["digest"], verify.get("receipt"), cosign_response)


# ------------------------------------------------------------------ drzewo


def test_leaves_and_roots_from_log_md_section_10():
    log = VECTORS["log_section10"]
    for entry in log["entries"]:
        assert cosign.leaf_hash(entry["seq"], entry["digest"], entry["utc"]).hex() == entry["leaf"]
    path = log["path_seq4"]
    last = log["entries"][2]
    leaf = cosign.leaf_hash(last["seq"], last["digest"], last["utc"])
    assert cosign.root_from_audit_path(path["leaf_index"], path["tree_size"], leaf, path["audit_path"]).hex() == \
        log["root_3"]


def test_audit_paths_for_every_leaf_of_trees_up_to_33():
    for n in range(1, 34):
        leaves = [_leaf_of(i) for i in range(n)]
        root = _mth(leaves)
        for m in range(n):
            path = [step.hex() for step in _path(m, leaves)]
            assert cosign.root_from_audit_path(m, n, leaves[m], path) == root, (n, m)
            if path:
                with pytest.raises(cosign._Fail):
                    cosign.root_from_audit_path(m, n, leaves[m], path[1:])
                with pytest.raises(cosign._Fail):
                    cosign.root_from_audit_path(m, n, leaves[m], [*path, path[0]])
            if n > 1:
                try:
                    other = cosign.root_from_audit_path(m, n, leaves[(m + 1) % n], path)
                except cosign._Fail:
                    other = b""
                assert other != root, (n, m)
    with pytest.raises(cosign._Fail):
        cosign.root_from_audit_path(3, 3, bytes(32), [])
    with pytest.raises(cosign._Fail):
        cosign.root_from_audit_path(0, 1, bytes(32), ["zz"])
    with pytest.raises(cosign._Fail):
        cosign.root_from_audit_path(True, 2, bytes(32), ["00" * 32])  # bool to nie numer liścia


def test_jcs_is_the_sigelith_subset():
    assert cosign.jcs({"b": 1, "a": {"d": None, "c": "x"}}) == '{"a":{"c":"x","d":null},"b":1}'
    for bad in ({"a": 1.5}, {"a": "zażółć"}, {"a": 2**53}, {"a": "x\n"}):
        with pytest.raises(cosign._Fail):
            cosign.jcs(bad)
    vector = VECTORS["protocol_vector"]
    body = {key: value for key, value in vector["confirmation"]["cosignature"].items() if key != "sig"}
    assert "sigelith-cosign-v1|" + cosign.jcs(body) == vector["message"]


# --------------------------------------------------------------- podpisy


def test_protocol_vector_signature_path_and_time_window():
    vector = VECTORS["protocol_vector"]
    pinned = cosign.Cosigner(**vector["cosigner"])
    result = cosign.check_cosignature(vector["confirmation"], vector["entry"], (pinned,))
    assert result.ok, result.code
    assert (result.after, result.by) == (vector["expect"]["after"], vector["expect"]["by"])
    # bez przypięcia klucz z samego podpisu nie wystarcza
    assert cosign.check_cosignature(vector["confirmation"], vector["entry"]).code == "key"


@pytest.mark.parametrize("real", VECTORS["real"], ids=lambda real: real["digest"][:8])
def test_real_production_stamps(real):
    result = cosign.check_stamp(real["digest"], real["verify"]["receipt"], real["cosign"])
    expect = real["expect"]
    assert (result.valid, result.ok, result.failed) == (expect["valid"], expect["ok"], expect["failed"])
    assert result.entry == {"seq": real["verify"]["seq"], "digest": real["digest"], "utc": real["verify"]["utc"]}
    for signer in result.signers:
        if signer.kind == "cosigner":
            assert {"after": signer.after, "by": signer.by} == expect["windows"][signer.name], signer.name


def test_receipt_bad_signature_foreign_key_other_digest():
    verify = copy.deepcopy(REAL["verify"])
    verify["receipt"]["sig"] = _flip(verify["receipt"]["sig"])
    result = _check(verify, REAL["cosign"])
    assert _codes(result)["log"] == "signature"
    assert (result.valid, result.ok, result.failed) == (2, True, 1)  # 2 z 3 wystarcza, ale niezgodność widać
    receipt = copy.deepcopy(REAL["verify"]["receipt"])
    receipt["key"] = cosign.COSIGNERS[0].key
    assert cosign.check_receipt(receipt, REAL["digest"])[1] == "key"
    assert cosign.check_receipt(REAL["verify"]["receipt"], "0" * 64)[1] == "digest"
    extra = {**REAL["verify"]["receipt"], "note": "x"}
    assert cosign.check_receipt(extra, REAL["digest"])[1] == "structure"


@pytest.mark.parametrize(("change", "code"), [
    (lambda x: x["cosignature"].update(sig=_flip(x["cosignature"]["sig"])), "signature"),
    (lambda x: x["cosignature"].update(key=cosign._log_keys()[0]), "key"),
    (lambda x: x["cosignature"].update(log="example.org"), "log"),
    (lambda x: x["audit_path"].__setitem__(0, "0" * 64), "path"),
    (lambda x: x.update(leaf_index=x["leaf_index"] + 1), "path"),
    (lambda x: x.update(tree_size=x["tree_size"] + 1), "path"),
    (lambda x: x["cosignature"].update(time="2026-01-01T00:00:00.000000Z"), "signature"),
], ids=["podpis", "klucz", "dziennik", "sciezka", "indeks", "rozmiar", "czas"])
def test_cosigner_mutations(change, code):
    response = copy.deepcopy(REAL["cosign"])
    first = response["confirmations"][0]
    change(first)
    result = _check(REAL["verify"], response)
    assert _codes(result)[first["cosigner"]] == code
    assert result.valid == 2


def test_a_replaced_entry_time_does_not_pass_the_cosigners():
    verify = {key: value for key, value in REAL["verify"].items() if key != "receipt"}  # liść z odpowiedzi…
    response = {**copy.deepcopy(REAL["cosign"]), "utc": "2026-10-01T00:00:00.000000Z"}  # …więc podmiana tam
    result = _check(verify, response)
    assert _codes(result)["log"] == "missing"
    assert (result.valid, result.ok) == (0, False)
    assert all(signer.code == "path" for signer in result.signers if signer.kind == "cosigner")


def test_two_cosigners_without_the_receipt_are_two_of_three():
    verify = {key: value for key, value in REAL["verify"].items() if key != "receipt"}
    result = _check(verify, REAL["cosign"])
    assert (result.valid, result.ok, result.failed) == (2, True, 0)


def test_cosigners_that_have_not_signed_yet_are_not_an_error():
    result = _check(REAL["verify"], {**copy.deepcopy(REAL["cosign"]), "confirmations": []})
    assert (result.valid, result.ok, result.failed) == (1, False, 0)
    assert [s.code for s in result.signers if s.kind == "cosigner"] == ["pending", "pending"]
    assert _check(REAL["verify"], None).valid == 1


def test_an_unknown_cosigner_in_the_response_does_not_count():
    response = copy.deepcopy(REAL["cosign"])
    impostor = copy.deepcopy(response["confirmations"][0])
    impostor["cosigner"] = "impostor"
    response["confirmations"] = [impostor]
    result = _check(REAL["verify"], response)
    assert result.valid == 1 and len(result.signers) == 1 + len(cosign.COSIGNERS)
    assert cosign.REQUIRED == 2


def test_two_bad_cosignatures_fail_the_stamp():
    response = copy.deepcopy(REAL["cosign"])
    for item in response["confirmations"]:
        item["cosignature"]["sig"] = _flip(item["cosignature"]["sig"])
    result = _check(REAL["verify"], response)
    assert (result.valid, result.ok, result.failed) == (1, False, 2)


def test_malformed_data_from_a_foreign_disc_is_a_failure_not_a_crash():
    for response in ("x", [], {"confirmations": "x"}, {"confirmations": [None, 1, "x"]}):
        assert _check(REAL["verify"], response).valid == 1
    broken = copy.deepcopy(REAL["cosign"])
    broken["confirmations"][0]["cosignature"]["since"] = {"size": "1", "time": 2}
    broken["confirmations"][1]["audit_path"] = "abc"
    result = _check(REAL["verify"], broken)
    assert [s.code for s in result.signers if s.kind == "cosigner"] == ["structure", "path"]
    assert cosign.check_receipt({"v": 1}, REAL["digest"])[1] == "structure"
    assert cosign.check_receipt("x", REAL["digest"])[1] == "structure"


# ------------------------------------------------------------------ lustra


def test_log_key_is_the_pinned_program_key():
    assert cosign._log_keys() == tuple(key["public_key"] for key in proof.PINNED_KEYS)
    assert REAL["verify"]["receipt"]["key"] in cosign._log_keys()


@pytest.mark.skipif(not (SIGELITH_REPO / "apps" / "tsa" / "cosign.py").is_file(),
                    reason="repozytorium Sigelith nie leży obok (SIGELITH_REPO)")
def test_keys_and_vectors_mirror_the_sigelith_repository():
    """Nowy strażnik albo rotacja klucza = wszystkie miejsca naraz (COSIGN.md)."""
    server = (SIGELITH_REPO / "apps" / "tsa" / "cosign.py").read_text(encoding="utf-8")
    pairs = re.findall(r"'name': '([a-z0-9-]+)',\s*\n\s*'key': '([A-Za-z0-9+/=]+)'", server)
    assert pairs == [(c.name, c.key) for c in cosign.COSIGNERS]
    browser = (SIGELITH_REPO / "apps" / "web" / "static" / "web" / "cosign-verify.js").read_text(encoding="utf-8")
    assert re.findall(r"LOG_KEYS = Object\.freeze\(\['([A-Za-z0-9+/=]+)'\]\)", browser) == list(cosign._log_keys())
    copied = Path(__file__).with_name("cosign_vectors.json").read_bytes()
    assert copied == (SIGELITH_REPO / "apps" / "tsa" / "cosign_vectors.json").read_bytes()
