#!/usr/bin/env python3
"""
Mazda NB1 (TomTom 'Fuji') head-unit authentication — reference implementation.

The nav box and the head unit (HU) authenticate each other with a mutual
challenge/response built on a pre-shared key (PSK):

    proof = HMAC_SHA1(key = PSK, message = nonce_a || nonce_b)[:10]

    - nonce   : 8 bytes
    - key     : the PSK, used as RAW bytes (no hex/base64 decode)
    - message : 16 bytes = the two 8-byte nonces concatenated, in the order the
                firmware builds them: the nonce that ARRIVED first, then the local one.
    - proof   : first 10 bytes (80 bits) of the 20-byte HMAC-SHA1 digest

This primitive was verified bit-identical to the head unit's own code (see
tools/verify/oracle.py, which runs the firmware's real HMAC under emulation).

-------------------------------------------------------------------------------
NO KEY SHIPS WITH THIS PROJECT.  See docs/LEGAL.md.
The PSK is TomTom's. This file never contains it. The key is loaded at RUNTIME
from the user's own device/firmware via load_key(); extract it with
`python -m nb1.keytool` against a firmware image or config file you own.
For protocol *demonstrations* (the emulators/tests), use demo_key(): any shared
random key proves the handshake works and involves no TomTom material.
-------------------------------------------------------------------------------
"""
import hmac
import hashlib
import os

NONCE_LEN = 8
PROOF_LEN = 10  # 80-bit truncated HMAC-SHA1


class KeyNotAvailable(RuntimeError):
    """Raised when no real PSK has been provided by the user."""


def load_key() -> bytes:
    """
    Load the REAL pre-shared key from the user's own environment — never from
    this repository. Resolution order:

      1. env  NB1_PSK        : the key as raw text, or as "hex:<hexdigits>"
      2. env  NB1_PSK_FILE   : path to a file whose bytes are the key
      3. file ./nb1_key.bin  : local, git-ignored key file (what keytool writes)

    Raises KeyNotAvailable with guidance if none is present.
    """
    env = os.environ.get("NB1_PSK")
    if env:
        if env.startswith("hex:"):
            return bytes.fromhex(env[4:])
        return env.encode("latin-1")

    path = os.environ.get("NB1_PSK_FILE")
    if not path and os.path.exists("nb1_key.bin"):
        path = "nb1_key.bin"
    if path and os.path.exists(path):
        with open(path, "rb") as fh:
            data = fh.read().strip()
        return data

    raise KeyNotAvailable(
        "No PSK found. This project ships without the key (see docs/LEGAL.md).\n"
        "Extract it from firmware/config you own:\n"
        "    python -m nb1.keytool <your-firmware-or-config-file>\n"
        "or set NB1_PSK / NB1_PSK_FILE in your environment."
    )


def demo_key() -> bytes:
    """A random, throwaway key for protocol demonstrations only (NOT the PSK).

    The handshake is symmetric: as long as both simulated parties share the same
    key, the math is identical to the real thing — which is exactly what the
    emulators and tests need to prove communication works, with no real key.
    """
    return os.urandom(32)


def generate_nonce() -> bytes:
    return os.urandom(NONCE_LEN)


def build_message(first_nonce: bytes, second_nonce: bytes) -> bytes:
    assert len(first_nonce) == NONCE_LEN and len(second_nonce) == NONCE_LEN
    return first_nonce + second_nonce  # 16 bytes


def compute_proof(key: bytes, first_nonce: bytes, second_nonce: bytes) -> bytes:
    msg = build_message(first_nonce, second_nonce)
    return hmac.new(key, msg, hashlib.sha1).digest()[:PROOF_LEN]


def verify_proof(key: bytes, first_nonce: bytes, second_nonce: bytes,
                 received_proof: bytes) -> bool:
    expected = compute_proof(key, first_nonce, second_nonce)
    return hmac.compare_digest(expected, received_proof[:PROOF_LEN])
