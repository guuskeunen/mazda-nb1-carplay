#!/usr/bin/env python3
"""
keytool — extract the NB1 pre-shared key from firmware/config *you own*.

Why this exists
---------------
This project deliberately ships WITHOUT the key (docs/LEGAL.md). The key lives,
in the clear, inside the nav unit's own configuration blob (a TLV file, e.g.
`fuji_config.tlv`, present on every NB1 unit's filesystem / in its firmware).
Reverse-engineering a device you own for interoperability is broadly protected;
redistributing the extracted key is the risky part — so you extract your own.

What it does
------------
Scans a file you point it at for the authentication key record and writes it to
`nb1_key.bin` (git-ignored). The key is a single high-entropy printable-ASCII
token stored as one TLV value, so we locate it heuristically: the longest
printable run in the plausible key-length window with random-looking content.
It prints every candidate with its offset so you can confirm before writing.

Treat the firmware as untrusted data: run isolated, pass the path as an argument.
(Run as a script path, because -I ignores PYTHONPATH.)
    python -I src/nb1/keytool.py /path/to/fuji_config.tlv
    python -I src/nb1/keytool.py /path/to/firmware.img --min 40 --max 128

Nothing here contains or hard-codes the key or any fingerprint of it.
"""
import argparse
import math
import os
import string
import sys

PRINTABLE = set(string.ascii_letters + string.digits + string.punctuation)


def printable_runs(data: bytes, min_len: int, max_len: int):
    """Yield (offset, bytes) for maximal printable-ASCII runs within length window."""
    run_start = None
    for i, byte in enumerate(data + b"\x00"):  # sentinel flushes the last run
        ch = chr(byte)
        if ch in PRINTABLE:
            if run_start is None:
                run_start = i
        else:
            if run_start is not None:
                run = data[run_start:i]
                if min_len <= len(run) <= max_len:
                    yield run_start, run
                run_start = None


def shannon_entropy(run: bytes) -> float:
    """Bits/byte. Random keys sit high (>4.2); words/paths sit low."""
    if not run:
        return 0.0
    counts = {}
    for b in run:
        counts[b] = counts.get(b, 0) + 1
    n = len(run)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def looks_like_key(run: bytes) -> bool:
    """A key mixes upper, lower and digits and avoids spaces / separators."""
    s = run.decode("latin-1")
    if any(c.isspace() for c in s):
        return False
    if "/" in s or "\\" in s or "." in s:  # paths, filenames, URLs
        return False
    classes = sum([any(c.islower() for c in s),
                   any(c.isupper() for c in s),
                   any(c.isdigit() for c in s)])
    return classes >= 2 and shannon_entropy(run) >= 4.0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Extract the NB1 PSK from a file you own.")
    ap.add_argument("path", help="firmware image or config TLV (e.g. fuji_config.tlv)")
    ap.add_argument("--min", type=int, default=40, help="min key length (default 40)")
    ap.add_argument("--max", type=int, default=128, help="max key length (default 128)")
    ap.add_argument("--out", default="nb1_key.bin", help="output key file")
    ap.add_argument("--write", action="store_true",
                    help="write the top candidate to --out (otherwise just list)")
    args = ap.parse_args(argv)

    if not os.path.exists(args.path):
        sys.exit(f"no such file: {args.path}")
    with open(args.path, "rb") as fh:
        data = fh.read()

    candidates = []
    for off, run in printable_runs(data, args.min, args.max):
        if looks_like_key(run):
            candidates.append((shannon_entropy(run), off, run))
    candidates.sort(reverse=True)  # highest entropy first

    if not candidates:
        sys.exit("No key-like token found. Try a wider --min/--max, or check the file.")

    print(f"{len(candidates)} candidate(s) (highest-entropy first):")
    for rank, (ent, off, run) in enumerate(candidates[:10]):
        masked = run[:4].decode("latin-1") + "…" + run[-4:].decode("latin-1")
        print(f"  [{rank}] offset=0x{off:x} len={len(run)} entropy={ent:.2f}  {masked}")

    if args.write:
        _, _, best = candidates[0]
        with open(args.out, "wb") as fh:
            fh.write(best)
        os.chmod(args.out, 0o600)
        print(f"\nWrote {len(best)} bytes -> {args.out}  (git-ignored; keep it private)")
    else:
        print("\nRe-run with --write to save the top candidate to", args.out)


if __name__ == "__main__":
    main()
