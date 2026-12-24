"""MATH1 (24 December 2026): the mathematics page (fabric_backend/page_templates/ALGORITHMS.md, on the site at
/docs/concepts/mathematics) says what the code computes.

What must hold: every worked example is recomputed here from the synthetic samples and its numbers are the page's;
every SQL excerpt is what the engine sends; the constants the formulas name are the code's; every formula is balanced
and typeset from the committed KaTeX cache (no TeX source left on the page); the equation numbers run 1..n and every
"(n)" the text refers to exists; the vendored KaTeX files are there with their licence and notice; text without a `$`
renders as before; and the page keeps the text rules (no claim words)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import (amounts, demo, drift, evidence, graphs, infer, lineage, math_render, model_compare, pages,
                            paths, propose, record_match, sap_sample, seed, server)
from fabric_backend.infer import plan

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "fabric_backend" / "page_templates" / "ALGORITHMS.md"
CACHE = ROOT / "fabric_backend" / "page_templates" / "ALGORITHMS.math.json"
KATEX = ROOT / "fabric_backend" / "static" / "katex"
TEXT = PAGE.read_text(encoding="utf-8")
PATH = "/docs/concepts/mathematics"


def _norm(s: str) -> str:
    return " ".join(s.split())


def has(*items) -> None:
    for x in items:
        assert str(x) in TEXT, f"{x!r} is not on the mathematics page"


def sql_blocks() -> list[str]:
    return [_norm(b) for b in re.findall(r"```sql\n(.*?)```", TEXT, re.S)]


def section(title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", TEXT, re.S | re.M)
    assert m, title
    return m.group(1)


@pytest.fixture(scope="module")
def shop():
    return plan(seed.schema("shop"))


@pytest.fixture(scope="module")
def db():
    return demo._demo_db()


# ------------------------------------------------------------------ every algorithm has its three parts -------------

ALGORITHMS = ["Keys by name: rules K0 to K5", "Relationships by name: rules R0 to R4", "The SAP pack lookup",
              "Keys and links counted in the rows: rules K6, R5 and R6", "Counting a plan against the rows: validate_plan",
              "The total that doubles: rows per header", "The plan as a graph: certainty and cost", "Join paths: join_path",
              "Roles, centrality and subject areas: analyze_schema", "Active and inactive relationships",
              "Candidate links: suggest_relationships", "Lineage and impact: lineage",
              "Drift: plan_drift, the drift monitor and compare_semantic_model", "Matching records across systems: match_records"]


@pytest.mark.parametrize("title", ALGORITHMS)
def test_each_algorithm_has_the_mathematics_the_code_and_how_krusgraph_uses_it(title):
    body = section(title)
    for part in ("**The mathematics.**", "**In code.**", "**How Krusgraph uses it.**"):
        assert part in body, (title, part)
    assert "$" in body.split("**In code.**")[0], f"{title}: no formula under The mathematics"
    assert re.search(r"`fabric_backend/\w+\.py`", body), f"{title}: no file named under In code"


def test_the_notation_is_defined_once_at_the_top():
    assert TEXT.index("## Notation") < TEXT.index("## " + ALGORITHMS[0])
    for sym in (r"G = (V, E)", r"\pi_X(T)", r"\sigma_\varphi(T)", r"S_F", r"c(e) = 1 / w(e)", r"\deg^{+}(v)"):
        assert sym in section("Notation"), sym


# ------------------------------------------------------------------ the worked examples, recomputed ------------------

def test_keys_by_name_on_the_shop(shop):
    assert shop.keys["orders"] == (["order_id"], "K2") and shop.keys["categories"] == (["id"], "K2")
    assert shop.keys["order_items"] == (["order_id", "line_no"], "K5")
    assert "audit_log" not in shop.keys
    assert len(list(shop.schema)) == 7 and len(shop.keys) == 6
    has("Of the 7 tables, 6 get a key", "`audit_log` matches no rule and gets no key (K3)")
    assert {"id", "no", "nr"} <= infer._key_candidates("orders") and "orderid" in infer._key_candidates("orders")
    assert infer._SUFFIXES == ("id", "key", "code", "nr", "no", "sk", "bk")
    has(r"\Sigma = \lbrace \text{id}, \text{key}, \text{code}, \text{nr}, \text{no}, \text{sk}, \text{bk} \rbrace")


def test_relationships_by_name_on_the_shop_and_r3_on_the_sap_sample(shop):
    assert len(shop.relationships) == 6 and {r.rule for r in shop.relationships} == {"R1"}
    assert any(r.source == "order_items" and r.source_cols == ["order_id"] and r.target == "orders" for r in shop.relationships)
    assert not any("ship_to_id" in r.source_cols for r in shop.relationships) and not shop.ambiguous
    assert "orderid" in infer._ref_candidates("orders")
    has("R1 gives 6 relationships")
    sd = plan(sap_sample.schema("sap_sd"))
    r3 = sorted(r.target for r in sd.relationships if r.source == "ZSD_ORDER_EXT" and r.rule == "R3")
    assert r3 == ["LIKP", "VBAK", "VBRK"] and graphs.WEIGHTS["R3"] == 0.5
    has("3 relationships at once, to `VBAK`, `LIKP` and `VBRK`", "($w = 0.5$)")


def test_the_sap_pack_lookup_on_the_sap_sample():
    s = sap_sample.schema("sap_sd")
    sd = plan(s)
    assert len(list(s)) == 12 and len(sd.pack["tables"]) == 10
    pack_rels = [r for r in sd.relationships if r.rule == infer.PACK_RULE]
    assert len(pack_rels) == 16
    assert any(r.source == "VBAP" and r.source_cols == ["MANDT", "VBELN"] and r.target == "VBAK" for r in pack_rels)
    has("10 of the 12 tables are in $M$", "the pack gives 16 relationships")


def test_validate_plan_numbers(db):
    v = demo.demo_validation()
    keys = {k["table"]: k for k in v["keys"]}
    assert (keys["orders"]["rows"], keys["orders"]["nulls"], keys["orders"]["distinct"]) == (60, 0, 60)
    assert (keys["order_items"]["rows"], keys["order_items"]["distinct"]) == (134, 134)
    row = db(evidence.key_sql("shop", "order_items", ["order_id"]).replace("COUNT_BIG(", "COUNT("))[0]
    assert (row["n"], row["distinct_keys"]) == (134, 60) and row["n"] - row["distinct_keys"] == 74
    assert evidence.key_verdict(134, 0, 60) == "not unique: 74 duplicate rows (60 distinct values in 134 rows)"
    rels = v["relationships"]
    assert len(rels) == 6 and all(r["orphans"] == 0 for r in rels)
    oi = next(r for r in rels if r["source"] == "order_items" and r["columns"] == ["order_id"])
    assert (oi["rows_with_value"], oi["orphans"]) == (134, 0)
    inc = db(evidence.inclusion_sql("shop", "orders", "ship_to_id", "customers", "customer_id").replace("COUNT_BIG(", "COUNT("))[0]
    assert (inc["with_value"], inc["matched"]) == (60, 35)
    assert evidence.relationship_verdict(60, 25) == "25 of 60 rows (41.7%) point at nothing"
    has("$n = 60$, $\\nu = 0$, $d = 60$", "$n = 134$", "$d = 60$", "$n - d = 134 - 60 = 74$", "$w = 134$, $m = 0$",
        "$w = 60$ and 35 matches", r"m = 60 - 35 = 25, \qquad o = \frac{25}{60} \approx 0.4167 = 41.7\,\%.")
    from fabric_backend import cross_links
    assert cross_links.HOLDS == 0.95
    has("(`cross_links.HOLDS`)", "$o \\le 0.05$")


def test_the_total_that_doubles_on_the_shop(db):
    f = next(x for x in demo.demo_validation()["amount_levels"]["findings"] if x["header"] == "products")
    per = f["rows_per_header"]
    assert f["amount_columns"] == ["list_price"] and (per["headers"], per["min_lines"], per["max_lines"]) == (8, 13, 27)
    assert per["avg_lines"] == 16.75 == 134 / 8
    total = db("SELECT SUM(list_price) AS s FROM shop.products")[0]["s"]
    joined = db("SELECT SUM(p.list_price) AS s FROM shop.order_items AS i JOIN shop.products AS p ON i.product_id = p.product_id")[0]["s"]
    assert round(total, 1) == 1666.6 and round(joined, 1) == 22610.9
    ratio = joined / total
    assert round(ratio, 2) == 13.57 and per["min_lines"] <= ratio <= per["max_lines"]          # (11)
    assert round(134 / 60, 2) == 2.23
    has("between 13 and 27", "$\\bar{n} = 134 / 8 = 16.75$", "add up to 1666.6", r"\sum_{h} n_h \, a_h = 22610.9",
        r"\frac{22610.9}{1666.6} \approx 13.57 \in [\, 13, 27 \,]", "$\\bar{n} = 134 / 60 \\approx 2.23$")


def test_certainty_cost_and_join_path(shop):
    assert graphs.WEIGHTS == {"R0": 1.0, "confirmed": 1.0, "verified": 0.9, "R1": 0.8, "R2": 0.6, "R3": 0.5, "R4": 0.5}
    assert graphs.DEFAULT_WEIGHT == 0.5
    for w in ("1.0 & \\text{R0, confirmed}", "0.9 & \\text{any rule, counted and holds}", "0.8 & \\text{R1}", "0.6 & \\text{R2}"):
        has(w)
    p = plan(seed.schema("shop"), keys=demo.DEMO_KEYS)
    jp = paths.join_path(p, "order_items", "customers")
    assert len(jp["paths"]) == 1 and jp["paths"][0]["tables"] == ["order_items", "orders", "customers"]
    assert jp["paths"][0]["hops"] == 2 and jp["paths"][0]["cost"] == 2.5 and jp["safest"]["tables"] == jp["paths"][0]["tables"]
    assert {s["cost"] for s in jp["paths"][0]["steps"]} == {1.25}
    assert _norm(jp["paths"][0]["sql"]) in sql_blocks()
    assert paths.CANDIDATES == 50
    import inspect
    assert inspect.signature(paths.join_path).parameters["limit"].default == 5
    has("`order_items → orders → customers`: 2 hops, cost $c(P) = 1.25 + 1.25 = 2.5$", "(up to 50, of which the answer shows 5)",
        "$w = 0.8$, $c = 1.25$")


def test_centrality_roles_and_areas_on_the_shop():
    a = graphs.analyze(plan(seed.schema("shop"), keys=demo.DEMO_KEYS))
    pr, bc = a["centrality"]["pagerank"], a["centrality"]["betweenness"]
    assert max(pr, key=pr.get) == "customers" and pr["customers"] == 0.3267
    assert max(bc.values()) == 0.6 and {t for t, x in bc.items() if x == 0.6} == {"customers", "orders"}
    roles = {t: r["role"] for t, r in a["roles"].items()}
    assert sorted(t for t, r in roles.items() if r == "fact") == ["audit_log", "order_items", "orders"]
    assert sum(1 for r in roles.values() if r == "dimension") == 4
    assert len(a["areas"]) == 1 and a["areas"][0]["central_table"] == "customers" and len(a["areas"][0]["tables"]) == 7
    assert (graphs.PAGERANK_DAMPING, graphs.PAGERANK_ROUNDS) == (0.85, 100)
    has("(0.3267)", "highest betweenness (0.6)", "3 fact tables", "and 4 dimensions", "all 7 tables fall into one area",
        "damping $\\delta = 0.85$", "100 rounds")


def test_active_and_inactive_relationships_and_the_cycle_count():
    p = plan(seed.schema("shop"), keys=demo.DEMO_KEYS)
    a = graphs.analyze(p)
    assert len(p.relationships) == 6 and not a["inactive_relationships"] and not a["ambiguity"]["cycles"]
    c = [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]
    p2 = plan(seed.schema("shop"), keys=demo.DEMO_KEYS, confirmed=c)
    a2 = graphs.analyze(p2)
    assert len(p2.relationships) == 7 and len(a2["inactive_relationships"]) == 1
    off = a2["inactive_relationships"][0]
    assert (off["source"], off["target"]) == ("addresses", "customers")
    assert a2["ambiguity"]["cycles"][0]["tables"] == ["addresses", "orders", "customers"]
    first = a2["active_relationships"][0]
    assert (first["source"], first["target"], first["certainty"]) == ("orders", "addresses", 1.0)
    # (16): |E \ F| = |E| - |V| + c(G), with one connected part
    assert len(a2["inactive_relationships"]) == 7 - 7 + 1 and 0 == 6 - 7 + 1
    has("c(G) = 6 - 7 + 1 = 0$", "\\rvert = 7 - 7 + 1 = 1$", "`addresses – orders – customers`")


def test_suggest_relationships_scores_on_the_shop(db):
    p = plan(seed.schema("shop"), keys=demo.DEMO_KEYS)
    s = graphs.suggest(p, db)["candidates"]
    best = s[0]
    assert (best["source"], best["source_cols"], best["target"]) == ("orders", ["ship_to_id"], "addresses")
    assert (best["name_similarity"], best["type_similarity"], best["closure"], best["score"]) == (0.6, 1.0, 0.64, 3.94)
    assert round(3 * 0.6 + 1.0 + 0.64 + 0.5, 2) == 3.94                                     # (17)
    ev = best["evidence"]
    assert (ev["rows_with_value"], ev["matched"], ev["distinct_values"], ev["inclusion"]) == (60, 60, 15, 1.0)
    assert best["final_score"] == 6.94 == round(3.94 + graphs.EVIDENCE_WEIGHT * graphs.evidence_strength(ev), 2)
    cust = next(x for x in s if x["target"] == "customers")
    assert cust["score"] == 1.25 and cust["evidence"]["matched"] == 35 and cust["evidence"]["inclusion"] == 0.5833
    assert cust["final_score"] == 3.0
    assert (graphs.EVIDENCE_WEIGHT, graphs.EVIDENCE_DISTINCT, graphs.SECOND_LINK_PENALTY) == (3.0, 10, 0.25)
    has("$s = 3 \\cdot 0.6 + 1.0 + 0.64 + 0.5 = 3.94$", "$\\gamma = 0.8 \\cdot 0.8 = 0.64$", "15 distinct values",
        "$s_{\\text{final}} = 3.94 + 3 = 6.94$", "$s = 1.0 + 0.5 - 0.25 = 1.25$", "($\\iota \\approx 0.5833$)",
        "$s_{\\text{final}} = 1.25 + 3 \\cdot 0.5833 \\approx 3.0$", "`EVIDENCE_WEIGHT = 3.0`", "`EVIDENCE_DISTINCT = 10`")


def test_lineage_impact_from_the_tests_recorded_example():
    tables = sorted(t.name for t in seed.schema("shop"))
    edges = [lineage.edge("orders", "graphql_api", "shop_api", "api-1", "type orders"),
             lineage.edge("customers", "graphql_api", "shop_api", "api-1", "type customers"),
             lineage.edge("orders", "semantic_model", "shop_model", "sm-1", "partition")]
    g = lineage.graph({"id": "lh-1", "displayName": "shop_lh"}, "shop", tables, edges)
    i = lineage.impact(g, "orders")
    assert [o["object"] for o in i["objects"]] == ["shop_api", "shop_model"] and i["tables_in_the_same_objects"] == ["customers"]
    assert len(g["unused_tables"]) == 5 and len(tables) == 7
    has(r"\operatorname{shared}(\texttt{orders}) = \lbrace \texttt{customers} \rbrace", "5 of the 7 shop")


def test_drift_and_compare_semantic_model_on_the_shop(shop):
    c = [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]
    d = drift.snapshot_diff(drift.plan_snapshot(shop), drift.plan_snapshot(plan(seed.schema("shop"), confirmed=c)))
    assert len(d["relationships_added"]) == 1 and not d["relationships_removed"] and d["changed"]
    fixture = ROOT / "tests" / "fixtures" / "semantic_model_shop"
    parts = {str(p.relative_to(fixture)).replace("\\", "/"): p.read_text(encoding="utf-8") for p in fixture.rglob("*.tmdl")}
    model = model_compare.from_tmdl(parts)
    out = model_compare.compare(shop, model)
    assert len(model["relationships"]) == 5
    assert (len(out["agrees"]), len(out["contradicted"]), len(out["missing_in_model"])) == (4, 1, 1)
    assert out["missing_in_model"][0]["plan"] == "products.category_id -> categories.id"
    assert out["contradicted"][0]["to"] == "Customer.customer_id"
    has("exactly 1 relationship\nadded and nothing removed", "has 5 relationships: 4 agree with the plan,\n1 is contradicted",
        "(`products.category_id → categories.id`)")


def test_match_records_buckets_on_the_sample(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MATCH_RECORDS", "1")
    out = json.loads(server.match_records(sample=True))
    pair = next(p for p in out["counts"]["pairs"] if (p["a"], p["b"]) == ("CRM", "ERP"))["counts"]
    assert (pair["keys_total"], pair["matched"], pair["only_in_a"], pair["only_in_b"], pair["duplicated"]) == (13, 8, 2, 1, 2)
    assert pair["keys_total"] == pair["matched"] + pair["only_in_a"] + pair["only_in_b"] + pair["duplicated"]   # (21)
    assert pair["conflicts"] == 2 and out["sides"][0]["key"][0]["rule"] == "N2"
    has("$\\lvert U \\rvert = 13 = 8 + 2 + 1 + 2$", "2 of the 8 matched keys differ")


# ------------------------------------------------------------------ the code excerpts are the code's ----------------

def test_the_sql_excerpts_are_what_the_engine_sends():
    blocks = sql_blocks()
    want = [evidence.inclusion_sql("schema", "S", "c", "B", "k"), amounts.lines_per_header_sql("schema", "L", ["F"]),
            evidence.key_sql("schema", "T", ["K"]), evidence.relationship_sql("schema", "S", ["F"], "T", ["K"])]
    for sql in want:
        assert _norm(sql) in blocks, sql
    pair = _norm(record_match.pair_sql({"key": ["k"], "rules": ["N1"], "ref": "[s].[A]", "compare": {}},
                                        {"key": ["k"], "rules": ["N1"], "ref": "[s].[B]", "compare": {}}))
    excerpt = next(b for b in blocks if "AS keys_total" in b)
    for piece in re.split(r",\s(?=SUM)|\s(?=FROM)", excerpt.replace("SELECT ", "", 1)):
        assert piece.strip().rstrip(",") in pair, piece


def test_the_python_excerpts_are_lines_of_the_code():
    import inspect
    sources = "".join(inspect.getsource(m) for m in (infer, evidence, graphs, drift, paths, propose))
    for block in re.findall(r"```python\n(.*?)```", TEXT, re.S):
        for line in block.splitlines():
            code = line.split("  #")[0].strip()
            if code and code != "...":
                assert code in sources, code


# ------------------------------------------------------------------ the formulas ------------------------------------

def _balanced(tex: str) -> bool:
    depth = 0
    for i, ch in enumerate(tex):
        if ch in "{}" and (i == 0 or tex[i - 1] != "\\"):
            depth += 1 if ch == "{" else -1
            if depth < 0:
                return False
    return depth == 0


def test_every_formula_is_balanced_and_in_the_cache():
    found = math_render.formulas(TEXT)
    assert len(found) > 100
    lines = [ln.strip() for ln in TEXT.splitlines()]
    assert lines.count("$$") % 2 == 0
    for display, tex in found:
        assert tex and _balanced(tex), tex
        assert tex.count(r"\begin{") == tex.count(r"\end{"), tex
        assert len(re.findall(r"\\left(?![a-z])", tex)) == len(re.findall(r"\\right(?![a-z])", tex)), tex
        assert tex.count(r"\lvert") == tex.count(r"\rvert") and tex.count(r"\lbrace") == tex.count(r"\rbrace"), tex
        assert not re.search(r"\{\{\w+\}\}", tex), tex                     # never read as a page variable
    cache = json.loads(CACHE.read_text(encoding="utf-8"))
    keys = {math_render.key(t, d) for d, t in found}
    assert set(cache) == keys, "run tools/render_math.py --katex <path>: the cache and the page differ"
    assert all('class="katex' in h and "<math" in h for h in cache.values())                 # typeset, with MathML
    assert all('class="katex-display"' in cache[math_render.key(t, True)] for d, t in found if d)
    # inline math is never written with a bare | (a table cell would split on it): \lvert \rvert instead
    assert not any("|" in t for d, t in found if not d)
    # no inline formula opens with a digit: "$13 = ..." in the raw Markdown (/docs.md, llms-full.txt) would read as a price
    assert not any(re.match(r"\d", t) for d, t in found if not d)


def test_the_equation_numbers_run_in_order_and_every_reference_exists():
    tags = [int(n) for n in re.findall(r"\\tag\{(\d+)\}", TEXT)]
    assert tags == list(range(1, len(tags) + 1)) and len(tags) == 21
    prose = re.sub(r"\$\$.*?\$\$", "", TEXT, flags=re.S)
    refs = {int(n) for n in re.findall(r"(?:with|of|in|cases of|by) \((\d+)\)", prose)}
    assert refs and refs <= set(tags), refs - set(tags)


def test_inline_math_follows_githubs_rule():
    assert math_render.formulas("costs 5 $ and 6 $ today") == []
    assert math_render.formulas("a `$x$` in code, and $y$ outside") == [(False, "y")]
    assert math_render.formulas("```\n$$\nx\n$$\n```") == []
    assert math_render.formulas("$$\na = b\n$$") == [(True, "a = b")]


def test_the_page_is_typeset_on_the_site_with_its_stylesheets_and_no_tex_left():
    with TestClient(server.build_app()) as c:
        r = c.get(PATH)
        assert r.status_code == 200
        h = r.text
        assert "math-raw" not in h and h.count('class="math-display"') == TEXT.count("\\tag{") + 5
        assert "$$" not in h and "\\lbrace" not in re.sub(r"<annotation.*?</annotation>", "", h, flags=re.S)
        for css in math_render.STYLESHEETS:
            assert f'href="{css}?v=' in h and c.get(css).status_code == 200
        csp = r.headers["content-security-policy"]
        assert "font-src 'self'" in csp and "cdn" not in csp.lower() and "script-src 'self'" in csp
        assert "katex.min.js" not in h and "<script src=\"/static/katex" not in h
        for font in re.findall(r"url\(fonts/([^)]+)\)", (KATEX / "katex.min.css").read_text(encoding="utf-8")):
            assert c.get(f"/static/katex/fonts/{font}").status_code == 200, font
        other = c.get("/docs/concepts/how-relationships-are-inferred").text
        assert "katex.min.css" not in other and f'href="{PATH}#keys-by-name-rules-k0-to-k5"' in other
        assert c.get(PATH + ".md").status_code == 200 and "\\tag{10}" in c.get(PATH + ".md").text


def test_text_without_a_dollar_renders_as_before():
    md = "A *word*, `code` and **bold** cost 5 $ here.\n\n- a list with [a link](/docs)\n\n| a | b |\n| --- | --- |\n| 1 | 2 |"
    out = pages._md_to_html(md)
    assert "katex" not in out and "<em>word</em>" in out and "5 $ here" in out
    for x in pages.docs_pages():
        if x["path"] != PATH:
            assert 'class="katex' not in pages._md_to_html(x["md"]), x["path"]


def test_the_vendored_katex_has_its_licence_readme_and_notice():
    import importlib.util
    spec = importlib.util.spec_from_file_location("render_math", ROOT / "tools" / "render_math.py")
    render_math = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render_math)
    readme = (KATEX / "README.txt").read_text(encoding="utf-8")
    assert f"KaTeX {render_math.VERSION}" in readme and "MIT" in readme
    assert "Khan Academy" in (KATEX / "LICENSE.txt").read_text(encoding="utf-8")
    fonts = sorted(p.name for p in (KATEX / "fonts").iterdir())
    assert len(fonts) == 20 and all(f.endswith(".woff2") for f in fonts)
    css = (KATEX / "katex.min.css").read_text(encoding="utf-8")
    assert ".woff)" not in css and ".ttf)" not in css and "http" not in css
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "KaTeX" in notices and "fabric_backend/static/katex/" in notices


BANNED = re.compile(r"\b(proven|validated|verified|seamless|one-click|certified|official|the only|every tool|partner)\b", re.I)


def test_the_page_keeps_the_text_rules():
    prose = re.sub(r"`[^`]*`", "", re.sub(r"```.*?```", "", TEXT, flags=re.S))
    prose = re.sub(r"\$\$.*?\$\$", "", prose, flags=re.S)
    assert not BANNED.search(prose), BANNED.search(prose)
    assert "What it does not tell you" in TEXT and TEXT.count("**What it does not tell you.**") >= 12
