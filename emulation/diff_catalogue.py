#!/usr/bin/env python3
# Diff the NavCore reflection catalogue across several `ttn` binaries.
#
# Untrusted firmware input -> run isolated, paths as arguments only:
#     python3 -I diff_catalogue.py <label>=<path-to-ttn> [<label>=<path> ...]
#
# e.g.  python3 -I diff_catalogue.py \
#          NB1-10.814=build/10.814/content/rootfs/bin/ttn \
#          BlueMe-9.016=build/9.016.../rootfs/bin/ttn
#
# It only READS the bytes of each binary and scans them for ASCII symbol strings.
# Nothing from the firmware is imported, executed, or written back.
#
# What it recovers per image (see FINDINGS.md / CATALOGUE-DIFF.md):
#   * the set of reflection interfaces (proxy RTTI names Ci<Iface><sex>Proxy)
#   * whether per-method OnUnmarshall<Method> symbols are present (10.x only)
#   * whether the wire-codec class is RTTI-named "CMarshalLib" (10.x only)
#   * the Trip map-DRM classes (CTripEncryption*)
import re
import sys

IFACE = re.compile(rb"Ci([A-Za-z0-9]+?)(?:Male|Female)Proxy")
METHOD = re.compile(rb"Ci[A-Za-z0-9]+(?:Male|Female)Proxy[0-9]+OnUnmarshall[A-Za-z0-9]+")
CMARSHAL = re.compile(rb"11CMarshalLib[0-9]")
TRIP = re.compile(rb"CTripEncryption[A-Za-z]+")


def scan(path):
    data = open(path, "rb").read()
    interfaces = {m.decode() for m in IFACE.findall(data)}
    methods = {m for m in METHOD.findall(data) if not m.endswith(b"EPhj")}
    trip = sorted({m.decode() for m in TRIP.findall(data)})
    return {
        "interfaces": interfaces,
        "n_methods": len(methods),
        "cmarshal": bool(CMARSHAL.search(data)),
        "trip": trip,
        "size": len(data),
    }


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python3 -I diff_catalogue.py <label>=<ttn> [<label>=<ttn> ...]")
    imgs = []  # (label, info)
    for arg in sys.argv[1:]:
        if "=" not in arg:
            sys.exit(f"expected <label>=<path>, got: {arg!r}")
        label, path = arg.split("=", 1)
        try:
            imgs.append((label, scan(path)))
        except OSError as e:
            sys.exit(f"cannot read {path}: {e}")

    labels = [l for l, _ in imgs]
    width = max(len(l) for l in labels)

    # Interface presence matrix (union of all, sorted).
    union = sorted(set().union(*[i["interfaces"] for _, i in imgs]))
    print("# NavCore reflection catalogue — cross-image diff\n")
    print("## Interface presence  (✓ = Ci<Iface>Proxy RTTI present)\n")
    hdr = "interface".ljust(22) + "  " + "  ".join(l.ljust(width) for l in labels)
    print(hdr)
    print("-" * len(hdr))
    for iface in union:
        cells = []
        for _, info in imgs:
            mark = "✓" if iface in info["interfaces"] else "·"
            cells.append(mark.ljust(width))
        print(iface.ljust(22) + "  " + "  ".join(cells))

    # Shared vs unique.
    common = set.intersection(*[i["interfaces"] for _, i in imgs])
    print(f"\nShared by ALL {len(imgs)} images ({len(common)}): "
          + ", ".join(sorted(common)))
    for label, info in imgs:
        others = set().union(*[i["interfaces"] for l, i in imgs if l != label]) \
            if len(imgs) > 1 else set()
        only = sorted(info["interfaces"] - others)
        if only:
            print(f"Only in {label} ({len(only)}): " + ", ".join(only))

    # Feature table.
    print("\n## Symbol/feature coverage\n")
    print("image".ljust(width) + "  ifaces  methods  CMarshalLib  Trip-DRM")
    for label, info in imgs:
        print(label.ljust(width)
              + f"  {len(info['interfaces']):>6}"
              + f"  {info['n_methods']:>7}"
              + f"  {str(info['cmarshal']):>11}"
              + f"  {('+'.join(t.replace('CTripEncryption', '') for t in info['trip']) or '-')}")


if __name__ == "__main__":
    main()
