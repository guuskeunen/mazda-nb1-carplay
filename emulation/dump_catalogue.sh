#!/usr/bin/env bash
# Dump the NavCore reflection-RPC catalogue from a `ttn` binary.
#
#   dump_catalogue.sh <path-to-ttn>
#
# Read-only and firmware-safe: it only runs `strings` over the file you name and
# never executes anything from it. `ttn` is a stripped C++ binary, but the
# generated reflection proxies keep full mangled symbols, so the interface list,
# the per-method catalogue (one OnUnmarshall<Method> handler per RPC call) and the
# CMarshalLib wire primitives all read straight out of it. See FINDINGS.md.
set -euo pipefail
TTN="${1:?usage: dump_catalogue.sh <path-to-ttn>}"
[ -f "$TTN" ] || { echo "no such file: $TTN" >&2; exit 1; }

echo "== interfaces (each has a Male + Female proxy) =="
strings -- "$TTN" \
  | grep -oE "Ci[A-Za-z0-9]+(Male|Female)Proxy" \
  | sed -E 's/(Male|Female)Proxy//; s/^Ci//' | sort -u

echo
echo "== methods (interface :: method) =="
strings -- "$TTN" \
  | grep -oE "Ci[A-Za-z0-9]+(Male|Female)Proxy[0-9]+OnUnmarshall[A-Za-z0-9]+" \
  | sed -E 's/^Ci//; s/(Male|Female)Proxy[0-9]+OnUnmarshall/ :: /' \
  | grep -v ' :: EPhj$' | sort -u   # EPhj = the generic OnUnmarshall(u8*,u32) dispatcher

echo
echo "== CMarshalLib wire primitives (interface id = u16; typed scalar params) =="
strings -- "$TTN" \
  | grep -oE "11CMarshalLib[0-9]+[A-Za-z_]+" \
  | sed -E 's/^11CMarshalLib[0-9]+/CMarshalLib::/' | sort -u

echo
echo "== map/content DRM (Trip encryption: Blowfish + RSA) =="
strings -- "$TTN" | grep -oE "CTripEncryption[A-Za-z]+" | sort -u
