"""2026-12-01, round TT1 (Opus), from film-docs2 captions.py (DF2); usage: python3 -I captions.py <work dir>. Burned-in captions (one ASS per
format) and an SRT, timed from timeline.json. Caption chunks come from film.json (the script word for word, "Krusgraph"
where the voice says "Cruisegraph"); each chunk is matched to the spoken words by its share of the line's words.
Run from work/: python3 -I captions.py"""
import json, os
import sys; out = os.path.abspath(sys.argv[1])
TL = json.load(open(os.path.join(out, "timeline.json"))); film = json.load(open(os.path.join(out, "film.json")))
def fits(c, n=40): return len(c) <= n or any(len(" ".join(c.split()[:i])) <= n and len(" ".join(c.split()[i:])) <= n for i in range(1, len(c.split())))
def split(c):   # a chunk that does not fit two caption lines in every format is cut in two, at a comma if one is near the middle
    if fits(c): return [c]
    ws = c.split(); best = min(range(1, len(ws)), key=lambda i: abs(len(" ".join(ws[:i])) - len(c)/2) - (8 if ws[i-1].endswith(",") else 0))
    return split(" ".join(ws[:best])) + split(" ".join(ws[best:]))
CUT = []   # (line, first word index, last word index, text)
for k, text, caps, hold in film["lines"]:
    caps = [p for c in caps for p in split(c)]
    n = len(TL["words"][k]); tot = sum(len(c.split()) for c in caps); a = 0; acc = 0
    for i, c in enumerate(caps):
        acc += len(c.split()); b = n - 1 if i == len(caps) - 1 else max(a, round(acc*n/tot) - 1)
        CUT.append((k, a, b, c)); a = b + 1
CAPS = []
for i, (k, a, b, text) in enumerate(CUT):
    w = TL["words"][k]; s = w[a][1] - 0.12
    nxt = CUT[i + 1] if i + 1 < len(CUT) else None
    e = (TL["words"][k][nxt[1]][1] - 0.12) if nxt and nxt[0] == k else w[b][2] + 0.45
    CAPS.append((s, e, text))
CAPS = [(s, min(e, CAPS[n + 1][0] - 0.02) if n + 1 < len(CAPS) else e, t) for n, (s, e, t) in enumerate(CAPS)]
FMT = {  # PlayRes, font size, max chars per line, margin V, box padding (as film-vision4)
 "9x16": (1080, 1920, 44, 40, 262, 18),
 "4x5":  (1080, 1350, 40, 42, 38, 16),
 "16x9": (1920, 1080, 42, 64, 44, 16),
}
def wrap(text, n):
    if len(text) <= n: return [text]
    ws = text.split(" "); best = None
    for i in range(1, len(ws)):
        a, b = " ".join(ws[:i]), " ".join(ws[i:])
        if len(a) <= n and len(b) <= n:
            d = abs(len(a) - len(b))
            if a.endswith((".", "?", ":", ";")): d -= 200
            elif a.endswith(","): d -= 100
            if best is None or d < best[0]: best = (d, [a, b])
    assert best, (text, n)
    return best[1]
def ts_ass(s): h=int(s//3600); m=int(s%3600//60); return f"{h}:{m:02d}:{s%60:05.2f}"
def ts_srt(s): ms=int(round(s*1000)); return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
for f, (w, h, fs, n, mv, padb) in FMT.items():
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Nunito Caption,{fs},&H00FFFFFF,&H00FFFFFF,&HFF1F1B1B,&H001F1B1B,0,0,0,0,100,100,0,0,4,{padb},0,2,60,60,{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 0,{ts_ass(s)},{ts_ass(e-0.05)},Cap,,0,0,0,,{{\\fad(250,250)}}" + "\\N".join(wrap(t, n)) for s, e, t in CAPS]
    open(os.path.join(out, f"captions-{f}.ass"), "w", encoding="utf-8").write(hdr + "\n".join(ev) + "\n")
srt = [f"{i}\n{ts_srt(s)} --> {ts_srt(e)}\n" + "\n".join(wrap(t, 42)) + "\n" for i, (s, e, t) in enumerate(CAPS, 1)]
open(os.path.join(out, "captions.srt"), "w", encoding="utf-8").write("\n".join(srt))
for s, e, t in CAPS: print(f"{s:6.2f} {e:6.2f} {t}")
