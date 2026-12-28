"""Tests for the auth primitive — no real key, no hardware.

Run:  python -m pytest -q    (from the repo root)
"""
import hmac
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from nb1 import auth  # noqa: E402


def test_proof_shape():
    k = auth.demo_key()
    a, b = auth.generate_nonce(), auth.generate_nonce()
    assert len(a) == auth.NONCE_LEN == 8
    p = auth.compute_proof(k, a, b)
    assert len(p) == auth.PROOF_LEN == 10


def test_proof_is_truncated_hmac_sha1_over_concatenation():
    k, a, b = b"an-arbitrary-test-key", bytes(range(8)), bytes(range(8, 16))
    expected = hmac.new(k, a + b, hashlib.sha1).digest()[:10]
    assert auth.compute_proof(k, a, b) == expected


def test_order_matters():
    k, a, b = auth.demo_key(), auth.generate_nonce(), auth.generate_nonce()
    assert auth.compute_proof(k, a, b) != auth.compute_proof(k, b, a)


def test_mutual_handshake_accepts():
    k = auth.demo_key()
    hu, box = auth.generate_nonce(), auth.generate_nonce()
    proof_box = auth.compute_proof(k, hu, box)          # box answers HU's challenge
    assert auth.verify_proof(k, hu, box, proof_box)     # HU accepts
    proof_hu = auth.compute_proof(k, box, hu)           # HU proves back
    assert auth.verify_proof(k, box, hu, proof_hu)      # box accepts (mutual)


def test_wrong_key_is_rejected():
    k = auth.demo_key()
    hu, box = auth.generate_nonce(), auth.generate_nonce()
    forged = auth.compute_proof(auth.demo_key(), hu, box)  # different key
    assert not auth.verify_proof(k, hu, box, forged)


def test_no_key_is_shipped():
    """Guard: the module must not contain a hard-coded key constant."""
    assert not hasattr(auth, "PSK")
    src = open(auth.__file__, "r", encoding="utf-8").read()
    assert "PSK =" not in src and "PSK=" not in src
