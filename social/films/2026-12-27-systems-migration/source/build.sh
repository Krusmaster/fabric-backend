#!/usr/bin/env bash
# 2026-12-27, round FILMSYS1. Builds the films: bash build.sh [FILM FMT]  (all six without arguments).
# FILM: migration | one-customer | systems; FMT: wide (16:9, 1920x1080) | tall (9:16, 1080x1920).
# Needs node with Playwright (Chromium; KG_PLAYWRIGHT can name its folder), ffmpeg and python3 with numpy.
# Writes ../krusgraph-<film>-16x9.mp4 or -9x16.mp4. No voice; the music and sounds are synthesized by sound.py.
# Publishes nothing.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"; OUT="$SRC/.."; TMP="${TMPDIR:-/tmp}/filmsys1-build"; mkdir -p "$TMP"
one() { local f=$1 m=$2 r; r=$([ "$m" = wide ] && echo 16x9 || echo 9x16)
  node "$SRC/render.js" "$f" "$m" times > "$TMP/$f-$m.json"
  python3 "$SRC/sound.py" "$TMP/$f-$m.json" "$TMP/$f-$m.wav"
  node "$SRC/render.js" "$f" "$m" video "$TMP/$f-$m.mp4"
  ffmpeg -v error -y -i "$TMP/$f-$m.mp4" -i "$TMP/$f-$m.wav" -c:v copy -c:a aac -b:a 128k -shortest -movflags +faststart "$OUT/krusgraph-$f-$r.mp4"
  rm -f "$TMP/$f-$m.mp4" "$TMP/$f-$m.wav"; }
if [ $# -ge 2 ]; then one "$1" "$2"; else for f in migration one-customer systems; do for m in wide tall; do one "$f" "$m"; done; done; fi
