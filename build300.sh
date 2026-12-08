#!/bin/sh
# Build the modded images from FiiO's official V3.0.0 NANOV300.IMG.
#
#   ./build300.sh NANOV300.IMG [OUT_DIR]          (default OUT_DIR: out)
#
#   OUT_DIR/NANOV300_mod.IMG         nanitec300: Shuffle, Random Album, true shuffle, fixes   dated $DATE
#   OUT_DIR/NANOV300_mod_power.IMG   the same plus power saving (always on)                   dated $DATE
#
# Only nanitec is ported to V3.0.0 so far (navilib, turbo and opus are V2.0.0 only).
# To go back to stock, flash the official NANOV300.IMG itself (same date, see README.md).
set -e
IN=${1:?usage: ./build300.sh NANOV300.IMG [OUT_DIR]}
OUT=${2:-out}
DATE=${DATE:-20261130}
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PYTHON:-python3}

mkdir -p "$OUT"
"$PY" "$HERE/mods/nanitec300.py" "$IN" "$OUT/NANOV300_mod.IMG" --date "$DATE"
"$PY" "$HERE/mods/nanitec300.py" --power "$IN" "$OUT/NANOV300_mod_power.IMG" --date "$DATE"

# every byte the mod overwrites must be unused by live stock code (needs capstone)
if "$PY" -c 'import capstone' 2>/dev/null; then
    for f in "$OUT/NANOV300_mod.IMG" "$OUT/NANOV300_mod_power.IMG"; do
        if ! "$PY" "$HERE/tools/cavecheck.py" "$IN" "$f" > "$OUT/cavecheck.txt"; then
            cat "$OUT/cavecheck.txt" >&2
            echo "cavecheck: $f overwrites bytes that live code still uses" >&2
            exit 1
        fi
    done
    rm -f "$OUT/cavecheck.txt"
    echo "cavecheck: no live references to overwritten bytes"
else
    echo "(pip install capstone to verify the patch caves with tools/cavecheck.py)"
fi

echo
for f in "$OUT/NANOV300_mod.IMG" "$OUT/NANOV300_mod_power.IMG"; do
    "$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest(), sys.argv[1])' "$f"
done
echo "Flash one of them renamed to NANOV300.IMG (see README.md)."
