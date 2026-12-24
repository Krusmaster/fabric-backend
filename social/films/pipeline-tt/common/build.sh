#!/bin/bash
# 2026-12-01, round TT1 (Opus). build.sh <work dir> [formats, default 9x16]: timeline -> captions -> cues -> mix -> frames
# piped into ffmpeg (assemble.sh) -> qa.sh -> poster. No API calls (the voice is made by tts.sh before).
set -e
C=$(cd "$(dirname "$0")" && pwd); W=$(cd "$1" && pwd); shift; export NODE_PATH=/opt/node22/lib/node_modules
python3 -I $C/make_timeline.py $W
python3 -I $C/captions.py $W > /dev/null
nice -n 10 node $C/render.js $W cues
nice -n 10 $C/mix.sh $W
$C/assemble.sh $W ${@:-9x16}
$C/qa.sh $W ${@:-9x16}
