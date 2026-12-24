"""2026-12-01, round TT1 (Opus), from film-docs2's prep/make_timeline.py. Usage: python3 -I make_timeline.py <work dir>.
Copies the shared lines (common/audio: s1-s4, e) into the film's audio/, then writes timeline.json / timeline.js (seconds;
each line starts GAP + its hold after the one before ends; the end card runs TAIL after the last line) and film.js
(window.FILM: title, hook, glyph, colour)."""
import json, os, re, shutil, sys
W = os.path.abspath(sys.argv[1]); C = os.path.dirname(os.path.abspath(__file__))
LEAD, GAP, TAIL, TEMPO = 0.4, 0.15, 2.4, 1.08   # voice played at 1.08x, pitch kept (mix.sh)
film = json.load(open(os.path.join(W, "film.json")))
for k in ("s1", "s2", "s3", "s4", "e"):
    for n in (f"{k}.mp3", f"stt_{k}.json"): shutil.copy(os.path.join(C, "audio", n), os.path.join(W, "audio", n))
for n in ("pop.mp3", "click.mp3", "music.mp3"): shutil.copy(os.path.join(C, "audio", n), os.path.join(W, "audio", n))
r = lambda x: round(x, 2)
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
t, voice, words, ends = LEAD, {}, {}, {}
for k, text, caps, hold in film["lines"]:
    d = json.load(open(os.path.join(W, "audio", f"stt_{k}.json"))); w = [x for x in d["words"] if x["type"] == "word"]
    t += hold; voice[k] = r(t - w[0]["start"]/TEMPO + 0.05)      # the first word lands at t
    words[k] = [[norm(x["text"]), r(voice[k] + x["start"]/TEMPO), r(voice[k] + x["end"]/TEMPO)] for x in w]
    ends[k] = r(voice[k] + w[-1]["end"]/TEMPO); t = ends[k] + GAP
end = r(ends["e"] + TAIL)
scenes = {k: r(max(0, voice[k] - 0.2)) for k in voice}; scenes["endcard"] = r(voice["e"] - 0.3)
TL = {"_note": "2026-12-01, round TT1. Written by common/make_timeline.py from the scribe timings; seconds.",
      "end": end, "tempo": TEMPO, "scenes": scenes, "voice": voice, "ends": ends, "words": words}
json.dump(TL, open(os.path.join(W, "timeline.json"), "w"))
open(os.path.join(W, "timeline.js"), "w").write("window.TL = " + json.dumps(TL) + ";\n")
open(os.path.join(W, "film.js"), "w").write("window.FILM = " + json.dumps({k: film[k] for k in ("n", "slug", "title", "hook", "glyph", "col")}) + ";\n")
print(os.path.basename(os.path.dirname(W)), "end", end, {k: (voice[k], ends[k]) for k in voice})
