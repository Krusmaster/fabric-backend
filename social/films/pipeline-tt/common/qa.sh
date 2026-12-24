#!/bin/bash
# 2026-12-01, round TT1 (Opus), from film-docs2 qa.sh (DF2). qa.sh <work dir> [formats]: per format a 1 fps contact sheet
# (../<name>-<fmt>-sheet.png), the end-card frame (../<name>-<fmt>-endcard.png, 1.0 s before the end), ffprobe and loudness
# (ebur128 integrated and true peak) into ../qa.txt; the poster (../<name>-poster.jpg: the 9x16 frame in the result).
W=$(cd "$1" && pwd); shift; cd "$W"; C=$(cd "$(dirname "$0")" && pwd)
NAME=$(python3 -c "import json; f=json.load(open('film.json')); print(f'krusgraph-tt{f[\"n\"]}-{f[\"slug\"]}')")
END=$(python3 -c "import json; print(json.load(open('timeline.json'))['end'])")
PT=$(python3 -c "import json; t=json.load(open('timeline.json')); print(round(t['ends'][[k for k in t['voice'] if k.startswith('r')][-1]] - 0.3, 2))")
# (qa.txt is appended to; build.sh starts it for 9x16)
for f in ${@:-9x16}; do
  M=../$NAME-$f.mp4
  rm -rf qa/$f; mkdir -p qa/$f
  ffmpeg -v error -i $M -vf "fps=1" -start_number 0 qa/$f/f_%02d.png
  python3 $C/sheet.py qa/$f ../$NAME-$f-sheet.png $([ $f = 16x9 ] && echo 8 || echo 11)
  ffmpeg -v error -y -ss $(python3 -c "print($END-1.0)") -i $M -frames:v 1 ../$NAME-$f-endcard.png
  { echo "== $f"; ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels,bit_rate -show_entries format=duration -of compact $M
    ffmpeg -hide_banner -nostats -i $M -map 0:a -af ebur128=peak=true -f null - 2>&1 | grep -E "^\s+(I|Peak):" | tr -s ' ' | tr '\n' ' '; echo; } | tee -a ../qa.txt
  [ $f = 9x16 ] && ffmpeg -v error -y -ss $PT -i $M -frames:v 1 -q:v 2 ../$NAME-poster.jpg
done
