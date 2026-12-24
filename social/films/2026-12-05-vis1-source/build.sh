#!/usr/bin/env bash
# VIS1 (2026-12-05): builds one film in one language, or all twelve (de, ch, dk; sv since round VIS2-SV). From the repository root:
#   bash social/films/2026-12-05-vis1-source/build.sh [film lang]
# Needs node with Playwright (Chromium), ffmpeg, python3 with numpy. Publishes nothing.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"; TMP="${TMPDIR:-/tmp}/vis1-build"; mkdir -p "$TMP"
one() { local f=$1 l=$2 d="$SRC/../2026-12-05-vis1-$1-$2" n="krusgraph-vis1-$1-$2-9x16"
  python3 "$SRC/sound.py" "$f" "$l" "$TMP/$f-$l-sound.wav"
  python3 "$SRC/mix_vo.py" "$f" "$l" "$TMP/$f-$l-sound.wav" "$d/vo-$l.mp3" "$TMP/$f-$l-vo.wav" "$TMP/$f-$l-silent.wav"
  node "$SRC/render.js" "$f" "$l" "$TMP/$f-$l.mp4"
  node "$SRC/render.js" "$f" "$l" "$TMP/$f-$l-v.mp4" --vo
  node "$SRC/render.js" "$f" "$l" "$TMP/$f-$l-cover.png" --cover
  ffmpeg -v error -y -i "$TMP/$f-$l.mp4" -i "$TMP/$f-$l-silent.wav" -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart "$d/$n.mp4"
  ffmpeg -v error -y -i "$TMP/$f-$l-v.mp4" -i "$TMP/$f-$l-vo.wav" -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart "$d/$n-vo.mp4"
  ffmpeg -v error -y -i "$TMP/$f-$l-cover.png" -q:v 2 "$d/cover-9x16.jpg"; }
[ -n "${SKIP_TIMINGS:-}" ] || python3 "$SRC/timings.py"
if [ $# -ge 2 ]; then one "$1" "$2"; else for f in vision why open; do for l in de ch dk sv; do one "$f" "$l"; done; done; fi
