#!/bin/bash
# 2026-12-01, round TT1 (Opus), from film-docs2/6-security audio/tts.sh. Usage: tts.sh <audio dir> [k ...]
# <dir>/lines.tsv -> <dir>/<k>.mp3 (Lucy bIoCL0WawJqLkKp9VM8G, eleven_v4, stability 0.5, similarity 0.8) and scribe_v1
# -> <dir>/stt_<k>.json. Characters sent are appended to film-tt/tts_chars.log. The API key is read from the environment variable ELEVENLABS_API_KEY
# and used only in the curl header; it is never printed or stored.
set -e; cd "$1"; shift
LOG=/tmp/claude-0/-home-user/089824d4-9687-5575-923e-c090600cb4a9/scratchpad/film-tt/tts_chars.log
K=${ELEVENLABS_API_KEY:?set ELEVENLABS_API_KEY in the environment}
want="$*"
while IFS=$'\t' read -r k text; do
  [ -n "$want" ] && [[ " $want " != *" $k "* ]] && continue
  body=$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1], "model_id": "eleven_v4", "voice_settings": {"stability": 0.5, "similarity_boost": 0.8}}))' "$text")
  code=$(curl -s -o $k.mp3 -w '%{http_code}' -X POST "https://api.elevenlabs.io/v1/text-to-speech/bIoCL0WawJqLkKp9VM8G?output_format=mp3_44100_128" \
    -H "xi-api-key: $K" -H "Content-Type: application/json" --data-binary "$body")
  [ "$code" = 200 ] || { echo "$k tts http $code: $(head -c 300 $k.mp3)"; exit 1; }
  echo "$(date -Is) $(pwd) $k ${#text}" >> $LOG
  curl -s -o stt_$k.json -X POST "https://api.elevenlabs.io/v1/speech-to-text" -H "xi-api-key: $K" \
    -F model_id=scribe_v1 -F file=@$k.mp3
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); w=[x for x in d["words"] if x["type"]=="word"]; print(sys.argv[2], round(w[0]["start"],2), round(w[-1]["end"],2), "|", d["text"])' stt_$k.json $k
done < lines.tsv
