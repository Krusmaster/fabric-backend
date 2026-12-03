#!/bin/bash
# 2026-12-01, round TT1. stills.sh <work dir> <fmt> t1,t2,... [cols] -> <work>/st/<fmt>/t*.png and st/sheet_<fmt>.png
C=$(cd "$(dirname "$0")" && pwd); export NODE_PATH=/opt/node22/lib/node_modules
rm -rf $1/st/$2; nice -n 10 node $C/render.js $1 $2 stills $3 && python3 $C/sheet.py $1/st/$2 $1/st/sheet_$2.png ${4:-6}
