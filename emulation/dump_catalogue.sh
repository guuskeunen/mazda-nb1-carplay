#!/usr/bin/env bash
# Dump the NavCore reflection-RPC catalogue from a `ttn` binary (any NavCore device).
#
#   dump_catalogue.sh <path-to-ttn>
#
# Read-only and firmware-safe: it only runs `strings` over the file you name and
# never executes anything from it. `ttn` is a stripped C++ binary, but the
# generated reflection proxies keep RTTI/mangled symbols, so the interface list
# reads straight out of it. See FINDINGS.md and CATALOGUE-DIFF.md.
#
# Note on coverage across versions (found by diffing GO/Blue&Me/Carminat vs NB1):
#   * Interface list: recoverable from every build (proxy RTTI names Ci<Iface><sex>Proxy).
#   * Per-method catalogue: only the 10.x (NB1) build emits per-method
#     Ci...Proxy<n>OnUnmarshall<Method> symbols; 9.x and earlier expose the
#     interface classes but NOT the individual method handlers, so "methods" is
#     empty there. That is a property of the firmware, not a failure here.
#   * CMarshalLib: the wire-codec class (u16 iface id + typed AddParam/GetParam
#     scalars + byte-order negotiation) is RTTI-named "CMarshalLib" in the NB1 10.x
#     ttn AND in the Carminat 8.x vehicledaemon, but is NOT exposed in the Blue&Me
#     9.016 ttn — so its visibility tracks the specific binary/build, not a version
#     cutoff. The wire model itself is shared across the family.
# Sections that find nothing print "(none)" rather than aborting.
set -uo pipefail   # NB: no -e — a grep with zero matches must not kill the run

TTN="${1:?usage: dump_catalogue.sh <path-to-ttn>}"
[ -f "$TTN" ] || { echo "no such file: $TTN" >&2; exit 1; }

emit() { local out; out="$(cat)"; [ -n "$out" ] && printf '%s\n' "$out" || echo "(none)"; }

echo "== interfaces (each has a Male + Female proxy) =="
strings -- "$TTN" \
  | grep -oE "Ci[A-Za-z0-9]+(Male|Female)Proxy" \
  | sed -E 's/(Male|Female)Proxy//; s/^Ci//' | sort -u | emit

echo
echo "== methods (interface :: method) ==   [10.x builds only; see header]"
strings -- "$TTN" \
  | grep -oE "Ci[A-Za-z0-9]+(Male|Female)Proxy[0-9]+OnUnmarshall[A-Za-z0-9]+" \
  | sed -E 's/^Ci//; s/(Male|Female)Proxy[0-9]+OnUnmarshall/ :: /' \
  | grep -v ' :: EPhj$' | sort -u | emit   # EPhj = generic OnUnmarshall(u8*,u32) dispatcher

echo
echo "== CMarshalLib wire primitives (interface id = u16; typed scalar params) =="
strings -- "$TTN" \
  | grep -oE "11CMarshalLib[0-9]+[A-Za-z_]+" \
  | sed -E 's/^11CMarshalLib[0-9]+/CMarshalLib::/' | sort -u | emit

echo
echo "== map/content DRM (Trip encryption: Blowfish + RSA) =="
strings -- "$TTN" | grep -oE "CTripEncryption[A-Za-z]+" | sort -u | emit
