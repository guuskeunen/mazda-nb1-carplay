#!/usr/bin/env python3
# Static recon of the (stripped, C++) NavCore `ttn` binary.
#
# `ttn` has no symbol table, but as a C++ program it keeps RTTI type-name strings. This
# recovers the Reflection-framework and authentication class/interface names from those
# strings and lightly demangles them — enough to validate the protocol catalogue without
# a device.
#
# Untrusted input -> run isolated:
#     python3 -I analyze_ttn.py <path-to-ttn> [out.md]
import collections
import re
import sys


def strings_iter(data, minlen=5):
    cur = bytearray()
    for b in data:
        if 32 <= b < 127:
            cur.append(b)
        else:
            if len(cur) >= minlen:
                yield cur.decode("ascii")
            cur = bytearray()
    if len(cur) >= minlen:
        yield cur.decode("ascii")


def demangle_type(tok):
    """Light Itanium RTTI demangle: N<len name><len name>E -> a::b; <len><name> -> name."""
    m = re.fullmatch(r"N(.*)E", tok)
    body = m.group(1) if m else tok
    parts, i = [], 0
    while i < len(body):
        j = i
        while j < len(body) and body[j].isdigit():
            j += 1
        if j == i:
            break
        n = int(body[i:j])
        parts.append(body[j:j + n])
        i = j + n
    if parts:
        tail = body[i:]
        return "::".join(parts) + (f" <{tail}>" if tail else "")
    return tok


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python3 -I analyze_ttn.py <ttn> [out.md]")
    data = open(sys.argv[1], "rb").read()
    keywords = ("reflection", "Reflection", "Authentication",
                "DRM", "Identity", "Crypt", "License")
    tok_re = re.compile(r"N(?:\d+[A-Za-z0-9_]+)+E|\d{1,3}[A-Z][A-Za-z0-9_]{3,}")

    toks = set()
    for s in strings_iter(data):
        if any(k in s for k in keywords):
            toks.update(tok_re.findall(s))

    names = sorted({demangle_type(t) for t in toks})

    def has(n, *subs):
        return any(s in n for s in subs)

    cats = collections.OrderedDict(
        authentication=[n for n in names if has(n, "Authentication")],
        drm_identity=[n for n in names
                      if has(n, "DRM", "Identity", "License", "Crypt")
                      and not has(n, "Authentication")],
        reflection=[n for n in names
                    if has(n, "reflection", "Reflection")
                    and not has(n, "Authentication")],
    )

    lines = [f"ttn static recon: {len(names)} reflection/auth type names\n"]
    for cat, items in cats.items():
        lines.append(f"## {cat} ({len(items)})")
        lines += [f"- {x}" for x in items]
        lines.append("")
    text = "\n".join(lines)
    print(text)
    if len(sys.argv) >= 3:
        open(sys.argv[2], "w").write(text)


if __name__ == "__main__":
    main()
