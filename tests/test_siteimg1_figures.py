"""SITEIMG1 (24 December 2026): five sketches on the docs pages, each an SVG file with a portrait version.

On "A worked example" (/docs/concepts/worked-example): the sample's tables and links, the two steps and a person's part,
and the total that would double. On "What is an MCP server for Microsoft Fabric?": what MCP is. On "Architecture": how
the hosted service runs. What must hold: each file is served as an SVG image and stands on its page with an alt text;
every number drawn in the worked example's three is recomputed here from fabric_backend/seed.py (the names plan,
plan_backend and validate_plan as tests/test_case1_worked_example.py runs them, with no network and no Fabric); the
bars are to scale; the words the text rules ban are absent; and the architecture sketch draws no statement about tokens."""
from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path

import pytest

from fabric_backend import pages, read_address, seed, server, start_flow
from test_case1_worked_example import BANNED, client, names, tools  # noqa: F401  (the engine run on the sample, as fixtures)

STATIC = Path(pages.__file__).parent / "static"
WORKED = "/docs/concepts/worked-example"
PLACES = {"worked-example-tables": WORKED, "worked-example-names-then-rows": WORKED, "worked-example-doubled-total": WORKED,
          "mcp-call": "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric",
          "hosted-architecture": "/docs/hosting-and-permissions/architecture"}
FILES = [f"{f}{p}.svg" for f in PLACES for p in ("", "-portrait")]
NUMBER = r"(?<![A-Za-z])\d+(?:[.,\u202f]\d+)*"


def _texts(name: str) -> list[str]:
    return [html.unescape(t) for t in re.findall(r"<text[^>]*>([^<]*)</text>", (STATIC / name).read_text(encoding="utf-8"))]


def _words(name: str) -> str:
    svg = (STATIC / name).read_text(encoding="utf-8")
    return html.unescape(" ".join([*re.findall(r"<text[^>]*>([^<]*)</text>", svg), re.search(r'aria-label="([^"]*)"', svg).group(1),
                                   re.search(r"<title>([^<]*)</title>", svg).group(1)]))


def _both(fid: str):
    return (f"{fid}.svg", f"{fid}-portrait.svg")


def test_the_figures_dict_is_the_five(client):
    assert set(pages.SITEIMG1) == set(PLACES) and set(pages.siteimg1_figures()) == set(PLACES)
    assert sorted(p.name for p in STATIC.glob("*.svg") if p.name.startswith(("worked-example-", "mcp-call", "hosted-architecture"))) == sorted(FILES)


@pytest.mark.parametrize("name", FILES)
def test_each_file_is_served_as_an_svg_image_and_loads_nothing(client, name):
    r = client.get(f"/static/{name}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    svg = r.text
    assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1 and 'role="img"' in svg
    for bad in ("<script", "<image", "href", "@font-face", "url(http", "data:", "<foreignObject", "<style"):
        assert bad not in svg, bad
    assert re.findall(r"url\(([^)]*)\)", svg) == [u for u in re.findall(r"url\(([^)]*)\)", svg) if u.startswith("#")]   # its own markers only
    assert len(svg) < 40_000
    w, h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg).groups())
    assert (w == 620 if "portrait" in name else 1200 <= w <= 1600) and h > 300
    shown = 340 if "portrait" in name else 732                            # the width the docs column gives the picture
    for size in map(float, re.findall(r'font-size="([\d.]+)"', svg)):
        assert size * shown / w >= 8.5, size                              # readable when the page scales it down


@pytest.mark.parametrize("fid,path", sorted(PLACES.items()))
def test_each_figure_stands_on_its_page_with_alt_text_and_words(client, fid, path):
    r = client.get(path)
    assert r.status_code == 200 and "{{" not in r.text
    at = r.text.index(f'<figure class="hs-figure" id="{fid}">')
    fig = r.text[at:r.text.index("</figure>", at)]
    wide, tall = _both(fid)
    assert f'<img src="/static/{wide}"' in fig and f'srcset="/static/{tall}"' in fig and 'media="(max-width: 640px)"' in fig
    alt = html.unescape(re.search(r'alt="([^"]*)"', fig).group(1))
    for name in (wide, tall):                                  # the page's alt text is the file's own description
        assert alt == html.unescape(re.search(r'aria-label="([^"]*)"', (STATIC / name).read_text(encoding="utf-8")).group(1))
    assert len(alt) > 150 and pages.SITEIMG1[fid][1] in html.unescape(fig)
    assert "<summary>The sketch in words</summary>" in fig and len(re.sub(r"<[^>]+>", "", fig.split("</summary>")[1])) > 200
    md = client.get(path + ".md")
    said = next(x for x in pages.docs_pages() if x["path"] == path)["md"].split(f"<!-- figure:{fid} -->\n")[1].split("\n<!-- /figure -->")[0]
    assert md.status_code == 200 and " ".join(said.split()[:12]) in " ".join(md.text.split())      # the words stay in the .md twin


def test_the_worked_example_s_figures_are_where_the_text_describes_them(client):
    text = client.get(WORKED).text
    order = [text.index(x) for x in ('id="the-column-no-naming-rule-places"', 'id="worked-example-tables"',
                                     'id="what-an-ambiguous-column-looks-like"', 'id="the-check-against-the-rows"',
                                     'id="worked-example-names-then-rows"', 'id="the-total-that-would-double"',
                                     'id="worked-example-doubled-total"', 'id="the-dry-run-of-one-creating-tool"')]
    assert order == sorted(order)
    assert "synthetic shop" in text                              # the page says what the sample is; the sketches need not


# ------------------------------------------------------------------ the numbers, from the engine ---------------------

@pytest.mark.parametrize("name", _both("worked-example-tables"))
def test_the_tables_sketch_draws_the_sample_as_the_plan_has_it(name, names, tools):
    t = _texts(name)
    s = seed.schema("shop")
    rows = {k: len(v) for k, v in seed.rows().items()}
    p = tools["plan"]
    title = " ".join(x for x in t if "tables" in x or "relationships" in x)
    assert f"{len(s.tables)} tables, {len(names.keys)} keys, {len(p['relationships'])} relationships" in " ".join(title.split())
    assert p["summary"].splitlines()[0] == f"{len(s.tables)} tables, {len(names.keys)} with keys, {len(p['relationships'])} relationships"
    for table in s.tables.values():                              # each table once, with its rows and its columns in order
        assert t.count(table.name) == 1 and t.count(f"{rows[table.name]} rows") >= 1
    drawn_cols = [x for x in t if any(x == c.name for tb in s.tables.values() for c in tb.columns)]
    wanted = [c.name for tb in s.tables.values() for c in tb.columns]
    assert Counter(drawn_cols) == Counter(wanted) + Counter(["order_id"])      # every column once; order_id also labels one arrow
    assert sorted(x for x in t if re.fullmatch(r"\d+ rows", x)) == sorted(f"{n} rows" for n in rows.values())
    badges = [x for x in t if re.fullmatch(r"K\d", x)]
    by_rule = [rule for _t, (cols, rule) in names.keys.items() for _c in cols]
    assert sorted(badges) == sorted(by_rule + ["K2", "K5"])      # one badge per key column, and the legend's two
    assert names.keyless == ["audit_log"] and "no key (K3)" in t
    links = [x for x in t if re.fullmatch(r"R\d", x)]
    assert sorted(links) == sorted(r["rule"] for r in p["relationships"]) and links.count("R5") == 1
    assert [(r["source"], r["source_cols"], r["target"]) for r in p["relationships"] if r["rule"] == "R5"] == [("orders", ["ship_to_id"], "addresses")]
    ncol = sum(len(tb.columns) for tb in s.tables.values())
    assert f"{ncol} columns, {sum(rows.values())} rows." in " ".join(t)
    alt = _words(name)
    for r in p["relationships"]:
        assert f"{r['source']}.{r['source_cols'][0]}" in alt or f"{r['source']}.customer_id" in alt, r
    assert f"{ncol} columns and {sum(rows.values())} rows in all" in alt


@pytest.mark.parametrize("name", _both("worked-example-names-then-rows"))
def test_the_steps_sketch_quotes_the_two_tools(name, names, tools):
    text = " ".join(_texts(name))
    v = tools["check"]
    assert names.summary().splitlines()[0] in text               # "7 tables, 6 with keys, 6 relationships"
    assert len(tools["plan"]["relationships"]) == len(names.relationships) + 1 and "+1 link counted in the rows (R5)" in text
    keys, links, question = v["summary"].split(". ")[0] + ".", v["summary"].split(". ")[1] + ".", v["summary"].split(". ")[2]
    assert keys in text and links in text and question.startswith("The plan also asks 1 open question")
    assert "The plan also asks 1 open question: one table has no key." in " ".join(text.split()) or (
        "The plan also asks 1 open question: one table" in text and "has no key." in text)
    assert f"{v['time_budget']['counted']} counts." in text
    assert "do not prove the meaning" in v["note"] and "They do not prove the meaning." in text
    rules = {rule for _t, (_c, rule) in names.keys.items()} | {r.rule for r in names.relationships}
    assert rules == {"K2", "K5", "R1"} and "K2, K5, R1." in text
    for tool in ("plan_backend", "validate_plan"):
        assert tool in text and callable(getattr(server, tool))


@pytest.mark.parametrize("name", _both("worked-example-doubled-total"))
def test_the_doubled_total_sketch_has_the_two_sums_and_bars_to_scale(name, tools):
    text = " ".join(_texts(name))
    rows = seed.rows()
    price = {p[0]: p[3] for p in rows["products"]}
    joined = round(sum(price[i[2]] for i in rows["order_items"]), 2)
    once = round(sum(price.values()), 2)
    fmt = lambda x: f"{x:,.2f}".replace(",", "\u202f")
    (line,) = start_flow.guide(sample=True)["found"]["doubled"]  # the start tool's own sentence has the same three figures
    for figure in (fmt(joined), fmt(once), f"about {round(joined / once, 1)}x"):
        assert figure in text and figure in line, figure
    (f,) = tools["check"]["attention"]["amount_levels"]
    per = f["rows_per_header"]
    assert (f["header"], f["line"], f["amount_columns"]) == ("products", "order_items", ["list_price"])
    assert f"{per['avg_lines']} order_items rows for each products row on average, between {per['min_lines']} and {per['max_lines']}." in " ".join(text.split()) \
        or (f"{per['avg_lines']} order_items rows for each products row" in text and f"between {per['min_lines']} and {per['max_lines']}." in text)
    assert f"{len(rows['products'])} rows" in text and f"{len(rows['order_items'])} rows" in text
    svg = (STATIC / name).read_text(encoding="utf-8")
    sage = float(re.search(r'<rect [^>]*width="([\d.]+)"[^>]*fill="#6F9775"', svg).group(1))
    coral = float(re.search(r'<rect [^>]*width="([\d.]+)"[^>]*fill="#F2735C"', svg).group(1))
    assert abs(sage / coral - once / joined) < 0.001 and "Both bars are drawn to scale" in text
    assert "Sum list_price on products" in " ".join(text.split()) and "Aggregate list_price on products" in f["do_instead"]


def test_no_number_in_the_worked_example_s_sketches_that_the_engine_did_not_give(names, tools):
    v, p = tools["check"], tools["plan"]
    rows = seed.rows()
    price = {x[0]: x[3] for x in rows["products"]}
    joined, once = round(sum(price[i[2]] for i in rows["order_items"]), 2), round(sum(price.values()), 2)
    per = v["attention"]["amount_levels"][0]["rows_per_header"]
    s = seed.schema("shop")
    allowed = {str(x) for x in (*(len(r) for r in rows.values()), sum(len(r) for r in rows.values()),
                                sum(len(t.columns) for t in s.tables.values()), len(s.tables), len(names.keys),
                                len(names.relationships), len(p["relationships"]), v["time_budget"]["counted"],
                                per["avg_lines"], per["min_lines"], per["max_lines"], round(joined / once, 1),
                                len(p["relationships"]) - len(names.relationships), len(p["keyless"]))}
    allowed |= {f"{x:,.2f}".replace(",", "\u202f") for x in (joined, once)} | {"1", "2", "3"}      # and the three step numbers
    for fid in ("worked-example-tables", "worked-example-names-then-rows", "worked-example-doubled-total"):
        for name in _both(fid):
            words = re.sub(r"\b[KR][0-9]\b", " ", _words(name))
            figures = re.findall(NUMBER, words)
            assert figures and [x for x in figures if x not in allowed] == [], name


# ------------------------------------------------------------------ MCP and how it runs ------------------------------

@pytest.mark.parametrize("name", _both("mcp-call"))
def test_the_mcp_sketch_names_tools_and_addresses_the_server_has(name):
    t = _texts(name)
    for tool in ("list_workspaces", "plan_backend", "validate_plan", "create_semantic_model"):
        assert tool in t and callable(getattr(server, tool)), tool
    assert "/mcp" in t and read_address.PATH in t and "READ-ONLY" in t
    assert read_address.why_not("create_semantic_model") == read_address.CREATES
    assert not re.findall(NUMBER, " ".join(t))
    assert "Krusgraph is independent and not affiliated with Microsoft." in " ".join(t)


@pytest.mark.parametrize("name", _both("hosted-architecture"))
def test_the_architecture_sketch_says_what_the_public_pages_say_and_nothing_about_tokens(name, client):
    words = _words(name)
    low = words.lower()
    for absent in ("token", "refresh", "encrypt", "secret", "password", "90 days", "in memory", "on disk"):
        assert absent not in low, absent                         # what a sign-in keeps is in the text of the pages, not drawn here
    t = _texts(name)
    for addr in ("/mcp", read_address.PATH, "workload.krusgraph.com", "krusgraph.com"):
        assert addr in t, addr
    assert "/app" not in t and not re.search(r"(?<![\w/.])/app\b", words)      # the app's address follows a switch (APP2); not drawn
    it = re.sub(r"<[^>]+>", " ", client.get("/it").text)
    assert "Hosted in Azure, Sweden Central" in it and "HOSTED IN AZURE, SWEDEN CENTRAL" in words
    net = next(x for x in pages.docs_pages() if x["path"] == "/docs/krusgraph-for-fabric/network-hosts")["md"]
    assert "`workload.krusgraph.com` | The Krusgraph editor in Fabric's frame, and the engine it calls" in net
    trust = (Path(pages.__file__).parent.parent / "docs" / "TRUST.md").read_text(encoding="utf-8")
    assert "No table contents are stored." in trust and "No table contents are stored." in " ".join(words.split())
    for field in ("tool's name", "outcome", "duration", "dry run", "salted hash"):
        assert field in trust and field in low, field
    assert "No user id, no IP address" in trust and "No user id, no IP address" in " ".join(" ".join(t).split()) or "no IP address" in low
    arch = next(x for x in pages.docs_pages() if x["path"] == PLACES["hosted-architecture"])["md"]
    assert "delegated permissions only" in arch and "Delegated permissions only" in " ".join(words.split()) or "delegated only" in low
    assert "What a sign-in keeps" in arch and "/docs/hosting-and-permissions/what-it-accesses" in arch
    assert not re.findall(NUMBER, re.sub(r"Fabric's|tool's", " ", " ".join(t)))


# ------------------------------------------------------------------ the text rules -----------------------------------

@pytest.mark.parametrize("name", FILES)
def test_the_sketches_keep_the_text_rules(name):
    words = _words(name)
    for b in BANNED:
        assert not re.search(b, words, flags=re.I if b not in (r"\bGA\b", r"\bMIT\b") else 0), (name, b)
    for b in (r"\bspeed\w*", r"time-saving", r"\bendorsed\b", r"\bcosts?\b", r"\bfree\b", r"AdventureWorks"):
        assert not re.search(b, words, flags=re.I), (name, b)
    assert "Synthetic data" not in words                         # the pages say what the sample is
    assert not re.search(r"\b(?:minutes?|hours?|days?|weeks?)\b", words, flags=re.I)


def test_the_home_page_is_as_before(client):
    home = client.get("/").text
    for fid in PLACES:
        assert f"{fid}.svg" not in home
