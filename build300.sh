#!/bin/sh
# Build the modded image from FiiO's official V3.0.0 NANOV300.IMG.
#
#   ./build300.sh NANOV300.IMG [OUT_DIR]          (default OUT_DIR: out)
#
#   OUT_DIR/NANOV300_mod.IMG   nanitec300: Shuffle, Random Album, true shuffle, fixes, and
#                              navilib (titles from tags, albums by ALBUM + ALBUMARTIST,
#                              CUE sheets and Power saving switches in Settings)   dated $DATE
#
# (Power saving used to be a separate NANOV300_mod_power.IMG; it is a switch in
# System Settings now. turbo and opus are V2.0.0 only so far.)
# To go back to stock, flash the official NANOV300.IMG itself (same date, see README.md).
set -e
IN=${1:?usage: ./build300.sh NANOV300.IMG [OUT_DIR]}
OUT=${2:-out}
DATE=${DATE:-20261130}
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-python3}

mkdir -p "$OUT"
"$PY" "$HERE/mods/nanitec300.py" "$IN" "$OUT/NANOV300_mod.IMG" --date "$DATE"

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
