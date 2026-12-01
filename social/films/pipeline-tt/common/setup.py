"""2026-12-01, round TT1 (Opus). films.json -> common/audio/lines.tsv (shared lines) and, per film, <n>-<slug>/work/
film.json (all lines in film order: h, s1-s4, r.., e), audio/lines.tsv (only the film's own lines) and film.html.
Run: python3 -I common/setup.py"""
import json, os
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = json.load(open(os.path.join(R, "films.json")))
com = {l[0]: l for l in S["common"]}
open(os.path.join(R, "common/audio/lines.tsv"), "w").write("".join(f"{l[0]}\t{l[1]}\n" for l in S["common"]))
HTML = open(os.path.join(R, "common/film.html")).read()
for f in S["films"]:
    w = os.path.join(R, f"{f['n']}-{f['slug']}", "work"); os.makedirs(os.path.join(w, "audio"), exist_ok=True)
    own = {l[0]: l for l in f["lines"]}
    order = ["h", "s1", "s2", "s3", "s4"] + [k for k in own if k.startswith("r")] + ["e"]
    lines = [own.get(k) or com[k] for k in order]
    if f.get('e_hold'): lines[-1] = lines[-1][:3] + [f['e_hold']]
    json.dump({"_note": "2026-12-01, round TT1 (Opus). Written by common/setup.py from films.json.", "n": f["n"], "slug": f["slug"],
               "title": f["title"], "hook": f["hook"], "glyph": f["glyph"], "col": f["col"], "lines": lines},
              open(os.path.join(w, "film.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(w, "audio/lines.tsv"), "w").write("".join(f"{l[0]}\t{l[1]}\n" for l in f["lines"]))
    open(os.path.join(w, "film.html"), "w").write(HTML)
    print(w, order)
