KaTeX 0.16.47 (MIT, LICENSE.txt in this folder), from the npm package katex@0.16.47, for the typeset formulas of the
docs (round MATH1, 24 December 2026; fabric_backend/math_render.py, tools/render_math.py).

Files taken from the package's dist/ folder:
- katex.min.css: dist/katex.min.css (SHA-256 0289a02cf451a44dd73add683a09644252363871ac11713a647b732cee8b1ee3) with one
  change: each @font-face lists only its .woff2 file; the .woff and .ttf alternatives were removed from the src lists,
  because only the .woff2 files are shipped.
- fonts/*.woff2: the 20 dist/fonts/*.woff2 files, unmodified.

No KaTeX script is shipped or served: the formulas are typeset with KaTeX in Node ahead of time and the HTML is
committed in fabric_backend/page_templates/ALGORITHMS.math.json. math.css is Krusgraph's own (MIT).
