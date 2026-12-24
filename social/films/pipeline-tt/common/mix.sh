#!/bin/bash
# 2026-12-01, round TT1 (Opus), from film-docs2 mix.sh (DF2). Usage: mix.sh <work dir>. Local only (no API calls).
# audio/<k>.mp3 at timeline.json's tempo (1.08, pitch kept) + the series' bed + soft ticks -> audio/mix.wav (stereo 48 kHz).
# Voice loudnorm I=-16; bed -21, sidechain-ducked under the voice; pops/clicks at -16 dB and typing keys at -24 dB (times
# from cues.json); final loudnorm I=-14, TP=-3.6 (so the AAC file measures at or under -3 dBTP).
set -e; cd "$1"; A=audio
END=$(python3 -c "import json; print(json.load(open('timeline.json'))['end'])")
TEMPO=$(python3 -c "import json; print(json.load(open('timeline.json')).get('tempo', 1))")
SPL=22; CF=3; B0=$(python3 -c "print(max(0, round($SPL - $CF - ($END - 42.5), 3)))")
ln2(){ local M; M=$(ffmpeg -hide_banner -nostats -i "$1" -af "loudnorm=I=$3:TP=$4:LRA=11:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p')
  g(){ echo "$M" | python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"; }
  ffmpeg -v error -y -i "$1" -af "loudnorm=I=$3:TP=$4:LRA=11:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true" -ar 48000 -ac 2 "$2"; }
ARGS=(); FC=""; i=0
for k in $(python3 -c "import json; print(' '.join(json.load(open('timeline.json'))['voice']))"); do
  ms=$(python3 -c "import json; print(int(round(json.load(open('timeline.json'))['voice']['$k']*1000)))")
  ARGS+=(-i $A/$k.mp3); FC+="[$i:a]aresample=48000,aformat=channel_layouts=stereo,atempo=$TEMPO,adelay=${ms}|${ms}[a$i];"; i=$((i+1))
done
FC+="$(for j in $(seq 0 $((i-1))); do printf '[a%d]' $j; done)amix=inputs=$i:normalize=0,apad,atrim=0:$END[v]"
ffmpeg -v error -y "${ARGS[@]}" -filter_complex "$FC" -map "[v]" -ar 48000 $A/voice_raw.wav
ln2 $A/voice_raw.wav $A/voice.wav -16 -3
ffmpeg -v error -y -i $A/music.mp3 -i $A/music.mp3 -filter_complex \
 "[0:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:$SPL,asetpts=PTS-STARTPTS[m0];[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=start=$B0,asetpts=PTS-STARTPTS[m1];[m0][m1]acrossfade=d=$CF:c1=tri:c2=tri,apad,atrim=0:$END,asetpts=PTS-STARTPTS,afade=t=in:d=0.8,afade=t=out:st=$(python3 -c "print($END-2.0)"):d=2.0[b]" \
 -map "[b]" -ar 48000 -ac 2 $A/bed_raw.wav
ln2 $A/bed_raw.wav $A/bed.wav -21 -4
python3 - "$END" <<'PY'
import json, subprocess, sys
end = float(sys.argv[1]); cues = json.load(open("cues.json"))
args, fc = [], []
for i, (t, kind) in enumerate(cues):
    args += ["-i", f"audio/{'click' if kind == 'key' else kind}.mp3"]; ms = int(round(t*1000))
    fc.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={'-24dB' if kind == 'key' else '-16dB'},adelay={ms}|{ms}[s{i}]")
fc.append("".join(f"[s{i}]" for i in range(len(cues))) + f"amix=inputs={len(cues)}:normalize=0,apad,atrim=0:{end}[x]")
subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", ";".join(fc), "-map", "[x]", "-ar", "48000", "audio/sfx.wav"], check=True)
PY
ffmpeg -v error -y -i $A/bed.wav -i $A/voice.wav -i $A/sfx.wav -filter_complex \
 "[1:a]asplit=2[vs][vm];[0:a][vs]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=450:makeup=1[bd];[bd][vm][2:a]amix=inputs=3:normalize=0,atrim=0:$END[m]" \
 -map "[m]" -ar 48000 -ac 2 $A/mix_raw.wav
ln2 $A/mix_raw.wav $A/mix.wav -14 -3.6
ffmpeg -hide_banner -nostats -i $A/mix.wav -af ebur128=peak=true -f null - 2>&1 | grep -E "^\s+(I|Peak):" | tr -s ' ' | tr '\n' ' '; echo
