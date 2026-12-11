#!/bin/bash
# 2026-12-01, round TT1 (Opus), from film-docs2 assemble.sh (DF2). Usage: assemble.sh <work dir> [formats].
# Playwright frames piped into ffmpeg under nice -n 10 (one format, one film at a time) + captions-<fmt>.ass + audio/mix.wav
# -> ../krusgraph-tt<n>-<slug>-<fmt>.mp4 (H.264 30 fps, tagged bt709/tv range, AAC 192k stereo 48 kHz) and the srt.
set -e
W=$(cd "$1" && pwd); OUT="$W/.."; shift; cd "$W"; export NODE_PATH=/opt/node22/lib/node_modules
C=/tmp/claude-0/-home-user/089824d4-9687-5575-923e-c090600cb4a9/scratchpad/film-tt/common
CF=/tmp/claude-0/-home-user/089824d4-9687-5575-923e-c090600cb4a9/scratchpad/capfonts
NAME=$(python3 -c "import json; f=json.load(open('film.json')); print(f'krusgraph-tt{f[\"n\"]}-{f[\"slug\"]}')")
END=$(python3 -c "import json; print(json.load(open('timeline.json'))['end'])")
for f in ${@:-9x16}; do
  nice -n 10 node $C/render.js "$W" $f pipe 2> render_$f.log | nice -n 10 ffmpeg -v error -y -f image2pipe -c:v png -framerate 30 -i - -i audio/mix.wav \
    -vf "unsharp=5:5:0.35:5:5:0.0,subtitles=captions-$f.ass:fontsdir=$CF,format=yuv420p" \
    -map 0:v -map 1:a -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -r 30 -threads 2 \
    -bsf:v h264_metadata=video_full_range_flag=0:colour_primaries=1:transfer_characteristics=1:matrix_coefficients=6 -color_range tv -color_primaries bt709 -color_trc bt709 -colorspace smpte170m \
    -c:a aac -b:a 192k -ar 48000 -ac 2 -t $END -movflags +faststart "$OUT/$NAME-$f.mp4"
  cat render_$f.log; echo "built $NAME-$f.mp4"
done
cp captions.srt "$OUT/$NAME.srt"
