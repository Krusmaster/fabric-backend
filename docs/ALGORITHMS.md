# The mathematics behind the rules and checks

2026-12-24, round MATH1.

The page lives in one place, so the site and the repository show the same text:
[fabric_backend/page_templates/ALGORITHMS.md](../fabric_backend/page_templates/ALGORITHMS.md). It covers the key rules
K0 to K6, the relationship rules R0 to R6, the SAP pack lookup, the counts of `validate_plan`, the total that doubles,
`join_path`, `analyze_schema`, the active relationships of a semantic model, `suggest_relationships`, lineage, drift and
`match_records`: for each, the formulas, the code and SQL that compute them, and how Krusgraph uses the result.

The formulas are typeset on the site from `fabric_backend/page_templates/ALGORITHMS.math.json`; after a change to a
formula, run `python3 tools/render_math.py --katex <path to the katex npm package>` (the steps are at the top of
`tools/render_math.py`).
