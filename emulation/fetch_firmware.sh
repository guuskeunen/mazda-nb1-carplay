#!/usr/bin/env bash
# Download one NB1 "Fuji" NavCore CAB from TomTom's CDN into its own isolated,
# git-ignored directory. The download is UNTRUSTED data: it is never executed, and
# unpack.py reads it with `python3 -I`, taking paths as arguments only.
#
# Usage:
#   ./fetch_firmware.sh <cab-filename>
#   ./fetch_firmware.sh 10.814.857040_ECR8.2.CAB-Fuji.cab
#
# Only download firmware for a device you own, for interoperability / preservation.
set -euo pipefail

BASE="${NB1_NAVCORE_BASE:-https://download.tomtom.com/sweet/navcore}"

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <cab-filename>   (e.g. 10.814.857040_ECR8.2.CAB-Fuji.cab)" >&2
  echo "set NB1_NAVCORE_BASE to override the base URL (default: $BASE)" >&2
  exit 2
fi

name="$1"
case "$name" in
  */*|..*) echo "refusing suspicious filename: $name" >&2; exit 2 ;;
esac

here="$(cd "$(dirname "$0")" && pwd)"
dest="$here/firmware/${name%.*}"        # own directory per image
mkdir -p "$dest"
out="$dest/$name"

echo ">> fetching $BASE/$name"
echo ">> into     $out"
curl -fL --proto '=https' --tlsv1.2 -o "$out" "$BASE/$name"

echo ">> sha256:"
if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$out"
else sha256sum "$out"; fi

echo ">> size:"
ls -lh "$out" | awk '{print $5"  "$9}'
echo ">> done. Next: python3 -I unpack.py \"$out\" build/${name%.*}"
