#!/bin/bash
# 2026-12-01, round TT1 (Opus), from film-docs2 stt_check.sh (DF2). stt_check.sh <work dir>: the finished 9x16 film's audio ->
# scribe_v1 (audio/stt_final.json), compared word by word with the voice script (film.json); appended to ../qa.txt.
# The API key is read from the environment variable ELEVENLABS_API_KEY and used only in the curl header; it is never printed or stored.
set -e; cd "$1"
NAME=$(python3 -c "import json; f=json.load(open('film.json')); print(f'krusgraph-tt{f[\"n\"]}-{f[\"slug\"]}')")
ffmpeg -v error -y -i ../$NAME-9x16.mp4 -vn -ac 1 -b:a 128k audio/final_check.mp3
K=${ELEVENLABS_API_KEY:?set ELEVENLABS_API_KEY in the environment}
curl -s -o audio/stt_final.json -X POST "https://api.elevenlabs.io/v1/speech-to-text" -H "xi-api-key: $K" -F model_id=scribe_v1 -F file=@audio/final_check.mp3
python3 - <<'PY' | tee -a ../qa.txt
import json, re, difflib
f = json.load(open("film.json")); d = json.load(open("audio/stt_final.json"))
nums = {"six": "6", "seven": "7", "thirteen": "13", "fourteen": "14"}
n = lambda s: re.sub(r"(cruise|crews|cruz|kruze|crew|krus)\s*(graph|craft)", "krusgraph", s.lower().replace("-", " ").replace("/", " / ")).replace("dot com", ".com").replace("lake house", "lakehouse")
tok = lambda s: [nums.get(w, w) for w in re.sub(r"[^a-z0-9 ]", " ", n(s).replace(".com", " com")).split()]
want = tok(" ".join(l[1] for l in f["lines"])); got = tok(re.sub(r"\[[^]]*\]", " ", d["text"]))
sm = difflib.SequenceMatcher(a=want, b=got, autojunk=False)
diffs = [(op, " ".join(want[a:b]), " ".join(got[c:e])) for op, a, b, c, e in sm.get_opcodes() if op != "equal"]
print("STT:", d["text"]); print(f"match {sm.ratio():.3f}; words {len(want)} script / {len(got)} heard; differences: {diffs}")
PY
