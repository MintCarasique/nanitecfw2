#!/bin/sh
# Build the modded image from FiiO's official V3.0.0 NANOV300.IMG.
#
#   ./build300.sh NANOV300.IMG [OUT_DIR]          (default OUT_DIR: out)
#
#   OUT_DIR/NANOV300_mod.IMG   nanitec300: Shuffle, Random Album, true shuffle, fixes, and
#                              navilib (titles from tags, albums by ALBUM + ALBUMARTIST,
#                              CUE sheets and Power saving switches in Settings)
#                              + turbo300 (faster library refresh and boot logo)
#                              + opus300 (.opus playback)                         dated $DATE
#
# (Power saving used to be a separate NANOV300_mod_power.IMG; it is a switch in
# System Settings now.)
# To go back to stock, flash the official NANOV300.IMG itself (same date, see README.md).
set -e
IN=${1:?usage: ./build300.sh NANOV300.IMG [OUT_DIR]}
OUT=${2:-out}
DATE=${DATE:-20261130}
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-python3}

mkdir -p "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
"$PY" "$HERE/mods/nanitec300.py" "$IN" "$TMP/nanitec.IMG" --date "$DATE"
"$PY" "$HERE/mods/turbo300.py" "$TMP/nanitec.IMG" "$TMP/turbo.IMG"
"$PY" "$HERE/mods/opus300.py" "$TMP/turbo.IMG" "$OUT/NANOV300_mod.IMG"

# every byte the mod overwrites must be unused by live stock code (needs capstone)
if "$PY" -c 'import capstone' 2>/dev/null; then
    if ! "$PY" "$HERE/tools/cavecheck.py" "$IN" "$OUT/NANOV300_mod.IMG" > "$OUT/cavecheck.txt"; then
        cat "$OUT/cavecheck.txt" >&2
        echo "cavecheck: $OUT/NANOV300_mod.IMG overwrites bytes that live code still uses" >&2
        exit 1
    fi
    rm -f "$OUT/cavecheck.txt"
    echo "cavecheck: no live references to overwritten bytes"
else
    echo "(pip install capstone to verify the patch caves with tools/cavecheck.py)"
fi

echo
"$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest(), sys.argv[1])' "$OUT/NANOV300_mod.IMG"
echo "Flash it renamed to NANOV300.IMG (see README.md), then run Update media library once."
