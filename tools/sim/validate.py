#!/usr/bin/env python3
"""
Validate the auth implementation.

(A) Golden-oracle check: tie nb1.auth to the head unit's OWN code (emulated).
    Requires a firmware binary YOU own + your extracted key. Skipped otherwise.
        python validate.py /path/to/ttdaemon
    (reads the key via nb1.auth.load_key(); see docs/LEGAL.md to provide it)

(B) Full mutual handshake with a DEMO key — proves the protocol works and an
    imposter is rejected, with no real key. Always runs.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from nb1 import auth  # noqa: E402

HERE = os.path.dirname(__file__)
ORACLE = os.path.join(HERE, "..", "verify", "oracle.py")

# ---------------------------------------------------------------- (A) oracle
firmware = sys.argv[1] if len(sys.argv) > 1 else None
print("=== (A) reference compute_proof  vs  firmware HMAC (emulated) ===")
if not firmware:
    print("  skipped: pass a firmware path you own, e.g.  python validate.py ./ttdaemon\n")
else:
    try:
        key = auth.load_key()
    except auth.KeyNotAvailable as e:
        print("  skipped: no key available.\n  " + str(e).replace("\n", "\n  ") + "\n")
        key = None
    if key:
        def oracle(k, msg):
            r = subprocess.run([sys.executable, "-I", ORACLE, firmware, k.hex(), msg.hex()],
                               capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(r.stderr[-200:])
            return bytes.fromhex(r.stdout.strip())

        ok = True
        for _ in range(6):
            a, b = auth.generate_nonce(), auth.generate_nonce()
            ref = auth.compute_proof(key, a, b)
            emu = oracle(key, a + b)[:auth.PROOF_LEN]
            match = ref == emu
            ok &= match
            print(f"  a={a.hex()} b={b.hex()}  ref={ref.hex()}  emu={emu.hex()}  "
                  f"{'OK' if match else 'FAIL'}")
        print("  => reference matches the firmware\n" if ok else "  => MISMATCH\n")

# ---------------------------------------------------------------- (B) handshake
print("=== (B) full mutual handshake (HU <-> board), DEMO key ===")
key = auth.demo_key()
hu_nonce = auth.generate_nonce()
board_nonce = auth.generate_nonce()
print(f"  HU nonce    : {hu_nonce.hex()}")
print(f"  board nonce : {board_nonce.hex()}")

proof_board = auth.compute_proof(key, hu_nonce, board_nonce)
hu_accepts = auth.verify_proof(key, hu_nonce, board_nonce, proof_board)
print(f"  board->HU proof : {proof_board.hex()}   HU verifies: "
      f"{'ACCEPT' if hu_accepts else 'REJECT'}")

proof_hu = auth.compute_proof(key, board_nonce, hu_nonce)
board_accepts = auth.verify_proof(key, board_nonce, hu_nonce, proof_hu)
print(f"  HU->board proof : {proof_hu.hex()}   board verifies: "
      f"{'ACCEPT' if board_accepts else 'REJECT'}")

bad = auth.compute_proof(auth.demo_key(), hu_nonce, board_nonce)
rej = auth.verify_proof(key, hu_nonce, board_nonce, bad)
print(f"  imposter (diff key): HU verifies: {'ACCEPT' if rej else 'REJECT (as expected)'}")

print("\nRESULT:", "mutual auth works, imposter blocked"
      if (hu_accepts and board_accepts and not rej) else "FAILED")
