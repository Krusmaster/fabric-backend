"""NUMBERS1 (26 December 2026): the synthetic shop's figures, wherever the public text quotes them, are the ones the code
computes from fabric_backend/seed.py.

The pages are fabric_backend/page_templates/ (the site, the blog and the generated examples), docs/ and the films'
captions in fabric_backend/static/media/*.vtt. The figures are recomputed through the code paths the start tool's sample
uses (start_flow._sample_counted, demo.demo_plan, number_words), and through the plan with the rows (plan(execute=...)),
which is what a run on the demo workspace's lakehouse makes of the same rows:

- the map: 7 tables, 6 with a key, and 6 relationships by name (the sample, which reads the names only) or 7 with the
  rows (rule R5 counts `orders.ship_to_id` and links it to `addresses`);
- the check: 6 of 6 keys and 6 of 6 links on the sample, 6 of 6 and 7 of 7 with the rows; a quote that names R5 next
  to its count is the second;
- the open decision: `orders.ship_to_id` values found in `addresses.address_id` 60 of 60 (15 distinct), and in the next
  candidate, `customers`, 35 of 60;
- the doubled total: `products.list_price` over the joined order lines 22 610.90, once per product 1 666.60, about 13.6x.

Each figure is found by the words around it, not by its value, so a change in seed.py or in the engine that moves a
figure makes this test name every page that still quotes the old one. A page that states a figure of another dataset or
another context is left out below, narrowly and with the reason. tests/test_math1_docs.py pins the mathematics page's
derivations and tests/test_docs2_role_paths.py the start path page's sentences; this test is the net over all pages."""
from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

from fabric_backend import counts, demo, evidence, number_words, seed, start_flow
from fabric_backend.infer import plan

ROOT = Path(__file__).resolve().parent.parent


def _corpus() -> dict[str, str]:
    files = [p for p in (ROOT / "fabric_backend" / "page_templates").rglob("*") if p.suffix in (".md", ".html")]
    files += sorted((ROOT / "fabric_backend" / "static" / "media").glob("*.vtt"))
    files += [p for p in (ROOT / "docs").rglob("*") if p.suffix in (".md", ".html")]
    out = {}
    for p in sorted(set(files)):
        t = p.read_text(encoding="utf-8")
        if p.suffix == ".vtt":                                   # the cues as one text: a sentence may span two cues
            t = re.sub(r"^\d\d:\d\d:\d\d\.\d+ --> .*$", "", t, flags=re.M)
            t = re.sub(r"\n\s*\n", " ", t)
        t = re.sub(r'src="data:[^"]*"', "", t)                   # inline pictures in the design mock-ups
        out[str(p.relative_to(ROOT))] = t.replace("\u202f", " ").replace("\u00a0", " ")
    return out


CORPUS = _corpus()


def _block(t: str, start: int, end: int) -> str:
    """The table row a match sits in, or its paragraph (up to the match's end and on to the paragraph's end)."""
    ls = t.rfind("\n", 0, start) + 1
    le = t.find("\n", end)
    le = len(t) if le < 0 else le
    if t[ls:le].lstrip().startswith("|"):
        return t[ls:le]
    ps = t.rfind("\n\n", 0, start)
    pe = t.find("\n\n", end)
    return t[max(ps, 0):len(t) if pe < 0 else pe]


def _find(patterns: list[str], flags=re.I):
    for path, t in CORPUS.items():
        for pat in patterns:
            for m in re.finditer(pat, t, flags):
                yield path, m, _block(t, m.start(), m.end())


@pytest.fixture(scope="module")
def shop() -> dict:
    s = seed.schema("shop")
    db = demo._demo_db()
    names = plan(s, keys=demo.DEMO_KEYS)                       # the start tool's sample: the names only
    v_names = start_flow._sample_counted()
    rows = plan(s, execute=db)                                 # the same rows read as a lakehouse: R5 counts ship_to_id
    v_rows = evidence.validate(rows, db, max_items=200)
    assert [(r.source, r.source_cols, r.target, r.rule) for r in rows.relationships if r.rule != "R1"] == \
        [("orders", ["ship_to_id"], "addresses", "R5")]
    p = demo.demo_plan()
    (sug,) = [x for x in p["suggestions"] if (x["table"], x["column"]) == ("orders", "ship_to_id")]
    (dbl,) = [x for x in p["drafts"]["as_is"]["fixes"]["findings"] if x.get("sums")]

    def held(v):
        k = sum(1 for x in v["keys"] if x.get("nulls") == 0 and x.get("distinct") == x.get("rows"))
        r = sum(1 for x in v["relationships"] if x.get("orphans") == 0)
        return (k, len(v["keys"])), (r, len(v["relationships"]))

    return {"tables": len(list(s)), "keys": len(names.keys), "names": names, "rows": rows,
            "check": {"names": held(v_names), "rows": held(v_rows)},
            "sentence": {"names": counts.summary(names, v_names)["sentence"], "rows": counts.summary(rows, v_rows)["sentence"]},
            "summary": {"names": names.summary().splitlines()[0], "rows": rows.summary().splitlines()[0]},
            "ship_to": sug, "doubled": dbl}


def test_the_figures_the_pages_quote_are_the_codes(shop):
    """The figures themselves, once: if one of these moves, the pages below say the old one."""
    assert shop["tables"] == 7 and shop["keys"] == 6 and len(shop["rows"].keys) == 6
    assert (len(shop["names"].relationships), len(shop["rows"].relationships)) == (6, 7)
    assert shop["check"] == {"names": ((6, 6), (6, 6)), "rows": ((6, 6), (7, 7))}
    assert shop["sentence"]["names"] == "Keys: 6 of 6 hold. Links: 6 of 6 hold. The plan also asks 1 open question."
    assert shop["sentence"]["rows"] == "Keys: 6 of 6 hold. Links: 7 of 7 hold. The plan also asks 1 open question."
    ev, ru = shop["ship_to"]["evidence"], shop["ship_to"]["runner_up"]
    assert (ev["matched"], ev["rows_with_value"], ev["distinct_values"]) == (60, 60, 15)
    assert (ru["target"], ru["matched"], ru["rows_with_value"]) == ("customers", 35, 60)
    d = shop["doubled"]
    assert (d["table"], d["column"], d["joined_with"]) == ("products", "list_price", "order_items")
    over, once = d["sums"]["summed_over_lines"], d["sums"]["summed_per_header"]
    assert (number_words.amount(over), number_words.amount(once)) == ("22\u202f610.90", "1\u202f666.60")
    assert number_words.factor(over, once) == "about 13.6x"
    # the start tool's own answer on the sample carries the same figures
    check = start_flow.guide(sample=True, step="check")["found"]
    assert check["summary"] == shop["summary"]["names"] == "7 tables, 6 with keys, 6 relationships"
    assert shop["summary"]["rows"] == "7 tables, 6 with keys, 7 relationships"
    assert "about 13.6x" in check["doubled"][0]
    decide = start_flow.guide(sample=True, step="decide")["found"]["decisions"][0]
    assert decide["evidence"][0].startswith("60 of 60 orders.ship_to_id values found in addresses.address_id")


# ------------------------------------------------------------------ the map and the check ----------------------------

R5_WORDS = re.compile(r"\bR5\b")

PAIRS = [r"(\d+) of (\d+) keys (?:are )?(?:unique|hold|held)\b[^.\n|]{0,40}?(\d+) of (\d+) (?:links|relationships)",
         r"Keys: (\d+) of (\d+) hold\. Links: (\d+) of (\d+) hold",
         r"keys (\d+) of (\d+) hold[,;] links (\d+) of (\d+) hold",
         r"(\d+) of (\d+) keys hold\. (\d+) of (\d+) links hold"]


def _shop_pairs():
    """Every "k of K keys … l of L links" whose K is the shop's 6 keys. No other dataset in the pages has 6 keys
    (SAP 10, 12, 17, 45; sap_mm and the planted-faults shop 7; Dynamics 33), so this is the shop's quote."""
    for path, m, b in _find(PAIRS):
        k, kk, l, ll = map(int, m.groups())
        if kk == 6:
            yield path, m.group(0), b, (k, kk), (l, ll)


def test_every_quoted_key_and_link_count_of_the_shop_is_the_checks(shop):
    found = list(_shop_pairs())
    assert len(found) >= 25, len(found)                       # the net still catches the quotes it was written for
    bad = []
    for path, said, b, keys, links in found:
        ok = {v for v, (ck, cl) in shop["check"].items() if (keys, links) == (ck, cl)}
        if not ok:
            bad.append((path, said))
        elif R5_WORDS.search(b) and "rows" not in ok:          # a quote that names R5 next to it counts with the rows
            bad.append((path, said, "says R5 but gives the names-only count"))
    assert not bad, bad


SUMMARIES = [r"\b(\d+) tables, (\d+) with (?:keys|a key),? (\d+) relationships",
             r"\b(\d+) tables, (\d+) keys,? (?:and )?(\d+) (?:links|relationships)"]


def test_every_quoted_map_of_the_shop_is_the_plans(shop):
    """"7 tables, 6 with keys, 6 relationships" (names only) or "… 7 relationships" (with the rows). The SAP pages quote
    other maps (17 or 18 tables), which this leaves out by their table count; the shop is the only 7-table dataset with
    6 keys in the pages."""
    found = [(p, m.group(0), b, tuple(map(int, m.groups()))) for p, m, b in _find(SUMMARIES)]
    found = [x for x in found if x[3][0] == 7 and x[3][1] in (6, 7)]
    assert len(found) >= 29, len(found)
    allowed = {(shop["tables"], shop["keys"], len(shop["names"].relationships)): "names",
               (shop["tables"], len(shop["rows"].keys), len(shop["rows"].relationships)): "rows"}
    bad = [(p, s) for p, s, b, n in found if n not in allowed]
    bad += [(p, s, "says R5 but gives the names-only map") for p, s, b, n in found
            if allowed.get(n) == "names" and re.search(r"\bR5\b", b[:b.find(s) + len(s)] if s in b else b)]
    assert not bad, bad


def test_the_one_count_sentences_are_the_counts_summary(shop):
    """The sentence counts.summary writes ("Keys: 6 of 6 hold. Links: … The plan also asks 1 open question.") where a page
    quotes it whole."""
    said = [(p, m.group(0)) for p, m, _ in _find([r"Keys: \d+ of 6 hold\. Links: \d+ of \d+ hold\.[^\"\n<]*?question\."])]
    assert len(said) >= 4, said
    bad = [(p, s) for p, s in said if s not in shop["sentence"].values()]
    assert not bad, bad


# ------------------------------------------------------------------ the open decision: orders.ship_to_id -------------

ADDRESSES = [r"(\d+) of (\d+) (?:orders\.ship_to_id )?values (?:are )?(?:found in|exist in) `?addresses",
             r"addresses\.address_id`? \| (\d+) of (\d+)(?: \| (\d+))?",
             r"addresses\.address_id`?, (\d+) of (\d+) rows with a value found",
             r"found in `addresses\.address_id` \((\d+) rows, (\d+) different values\)",
             r"Only `addresses` holds all\s+(\d+) of (\d+)"]
CUSTOMERS = [r"customers`?(?:,|:)? (?:has |with )?(\d+) of (\d+)(?! rows \()",
             r"customers\.customer_id`? \| (\d+) of (\d+)(?: \| (\d+))?",
             r"and (\d+) of (\d+) is not a relationship"]


def test_every_quoted_count_of_the_ship_to_decision_is_the_suggestions(shop):
    ev, ru = shop["ship_to"]["evidence"], shop["ship_to"]["runner_up"]
    want_a = (ev["matched"], ev["rows_with_value"])
    want_c = (ru["matched"], ru["rows_with_value"])
    bad, seen = [], {"a": 0, "c": 0}
    for path, m, b in _find(ADDRESSES):
        if "shop_lfd" in b or "sap" in b.lower():              # the LFD copy of the shop has its own rows (docs/SAMPLE-LFD.md)
            continue
        g = [int(x) for x in m.groups() if x is not None]
        seen["a"] += 1
        if m.re.pattern.startswith("found in `addresses"):    # "(60 rows, 15 different values)"
            ok = (g[0], g[1]) == (ev["rows_with_value"], ev["distinct_values"])
        else:
            ok = (g[0], g[1]) == want_a and (len(g) < 3 or g[2] == ev["distinct_values"])
        if not ok:
            bad.append((path, m.group(0)))
    for path, m, b in _find(CUSTOMERS):
        if not b.lstrip().startswith("|") and "ship_to" not in b and "next candidate" not in b.lower():
            continue                                           # customers counted on another column (orders.customer_id)
        g = [int(x) for x in m.groups() if x is not None]
        seen["c"] += 1
        if (g[0], g[1]) != want_c or (len(g) > 2 and g[2] != ev["distinct_values"]):
            bad.append((path, m.group(0)))
    assert seen["a"] >= 6 and seen["c"] >= 5, seen
    assert not bad, bad


# ------------------------------------------------------------------ the doubled total --------------------------------

NUM = r"(?<![\d.])(\d{1,3}(?: \d{3})+\.\d+|\d{4,}\.\d+)(?!\d)"
TOTAL_WORDS = re.compile(r"list_price|list price|once per product|header amount", re.I)
QUOTED = re.compile(r"^(?:22 ?610|1 ?666)\.")                 # the values as quoted today, wherever else they stand


def _amounts(x: float) -> set[str]:
    return {number_words.amount(x).replace("\u202f", " "), f"{round(x, 1)}", f"{round(x, 2):.2f}"}


def test_every_quoted_doubled_total_of_the_shop_is_the_checks(shop):
    """Each amount in a paragraph about products.list_price over the order lines, and each amount that reads as one of
    the two sums anywhere, is one of the two sums; each factor said next to them is the ratio."""
    over, once = shop["doubled"]["sums"]["summed_over_lines"], shop["doubled"]["sums"]["summed_per_header"]
    ok = _amounts(over) | _amounts(once)
    ratio = over / once
    found, bad = 0, []
    for path, m, b in _find([NUM], 0):
        if not (TOTAL_WORDS.search(b) or QUOTED.match(m.group(1))):
            continue
        if path == "docs/PERF1.md":                            # "22,610 gzipped": a file size in bytes, not a sum
            continue
        found += 1
        if m.group(1) not in ok:
            bad.append((path, m.group(0)))
    factors = 0
    for path, m, b in _find([r"about (\d+(?:\.\d+)?) ?(x|×| times)"], 0):
        if not TOTAL_WORDS.search(b):
            continue                                           # other doubled totals (orders over order items, SAP)
        factors += 1
        said = float(m.group(1))
        if "." in m.group(1):
            good = m.group(0).replace("×", "x") == number_words.factor(over, once)
        else:
            # krusgraph-tutorial-doubled-totals.en.vtt speaks "about 13 times": the whole times the sum is repeated
            # (13.57 rounded down), as narrated in the film; listed in the PR for a decision on the narration
            good = said == math.floor(ratio)
        if not good:
            bad.append((path, m.group(0)))
    assert found >= 14 and factors >= 4, (found, factors)
    assert not bad, bad
