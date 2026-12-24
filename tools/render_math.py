"""MATH1 (24 December 2026): typeset the docs' formulas with KaTeX ahead of time, so the site sends HTML and MathML and
no script (fabric_backend/math_render.py).

    npm install --prefix /tmp/katex katex@0.16.47        # once, in any folder outside the repository
    python3 tools/render_math.py --katex /tmp/katex/node_modules/katex
    python3 tools/render_math.py --check                 # no Node needed: the cache holds exactly the page's formulas

Reads fabric_backend/page_templates/ALGORITHMS.md, writes fabric_backend/page_templates/ALGORITHMS.math.json
({"D:<tex>" or "I:<tex>": html}, sorted). KaTeX runs with throwOnError, so a formula it cannot typeset fails here, not
on the site. The KaTeX version must be the one whose stylesheet and fonts are in fabric_backend/static/katex/
(VERSION below; tests/test_math1_docs.py compares them).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fabric_backend import math_render  # noqa: E402

PAGE = ROOT / "fabric_backend" / "page_templates" / "ALGORITHMS.md"
CACHE = ROOT / "fabric_backend" / "page_templates" / "ALGORITHMS.math.json"
VERSION = "0.16.47"

NODE = r"""
const katex = require(process.argv[1]);
if (katex.version !== process.argv[2]) { console.error(`KaTeX ${katex.version}, expected ${process.argv[2]}`); process.exit(2); }
let input = "";
process.stdin.on("data", d => input += d);
process.stdin.on("end", () => {
  const out = {};
  for (const [display, tex] of JSON.parse(input)) {
    out[(display ? "D:" : "I:") + tex] = katex.renderToString(tex, {displayMode: display, throwOnError: true,
      output: "htmlAndMathml", strict: "error", trust: false});
  }
  process.stdout.write(JSON.stringify(out));
});
"""


def wanted() -> list[tuple[bool, str]]:
    seen, out = set(), []
    for display, tex in math_render.formulas(PAGE.read_text(encoding="utf-8")):
        k = math_render.key(tex, display)
        if k not in seen:
            seen.add(k)
            out.append((display, tex.strip()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--katex", help="path of the katex npm package (its folder)")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    keys = {math_render.key(t, d) for d, t in wanted()}
    if a.check:
        have = set(json.loads(CACHE.read_text(encoding="utf-8"))) if CACHE.exists() else set()
        if have != keys:
            print(f"render_math: the cache is stale: {len(keys - have)} formula(s) missing, {len(have - keys)} unused; "
                  "run tools/render_math.py --katex <path>")
            return 1
        print(f"render_math: {len(keys)} formula(s), cache up to date")
        return 0
    if not a.katex:
        ap.error("--katex is needed to render")
    run = subprocess.run(["node", "-e", NODE, str(Path(a.katex).resolve()), VERSION], input=json.dumps(wanted()),
                         capture_output=True, text=True)
    if run.returncode:
        print(run.stderr, file=sys.stderr)
        return run.returncode
    out = json.loads(run.stdout)
    CACHE.write_text(json.dumps(dict(sorted(out.items())), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"render_math: {len(out)} formula(s) written to {CACHE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
