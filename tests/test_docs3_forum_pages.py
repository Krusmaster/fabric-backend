"""DOCS3 (25 December 2026): three docs pages that answer questions in the words people use, under Answers:

- "When does a many-to-many relationship need a bridge table?"   /docs/answers/bridge-table-many-to-many
- "Why does a merge give duplicate rows?"                         /docs/answers/merge-gives-duplicates
- "Why is the total not the sum of the rows?"                     /docs/answers/total-is-not-the-sum-of-the-rows

What must hold: the pages render and are linked, every SQL block on them runs on the synthetic shop of
fabric_backend/seed.py in SQLite and returns the numbers the text states, what the pages say Krusgraph does is what
the code does on that shop (the name rules, the check against the rows, the role of a junction table, the model
draft), every statement about Power BI, Power Query or Direct Lake links to learn.microsoft.com, and the round's
banned words are absent. No network and no Fabric. A change of the sample, the rules or a tool's wording fails here
until the page says the new thing."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import evidence, graphs, pages, seed, semantic_model, server, shop_faults
from fabric_backend.infer import plan
from fabric_backend.platforms.local import sample_source
from fabric_backend.schema import Column, Table

BRIDGE = "/docs/answers/bridge-table-many-to-many"
MERGE = "/docs/answers/merge-gives-duplicates"
TOTAL = "/docs/answers/total-is-not-the-sum-of-the-rows"
TITLES = {BRIDGE: "When does a many-to-many relationship need a bridge table?",
          MERGE: "Why does a merge give duplicate rows?",
          TOTAL: "Why is the total not the sum of the rows?"}
INFO = {"item_name": "demo_lh", "item_kind": "Lakehouse", "schema": "shop", "sql_endpoint": "x.datawarehouse.fabric.microsoft.com",
        "sql_db": "demo_lh", "schemas_enabled": True}
# the round's text rules (docs_lint has its own, wider list for the whole site)
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"\bverified\b", r"\bofficial\w*", r"integrated with", r"works with",
          r"stores nothing", r"\bmakers?\b", r"every tool", r"without a dry run", r"\bfaster\b", r"\bquick\w*", r"\bfast\b",
          r"\bsav(?:es?|ings?)\b", r"\binstant\w*", r"\bin (?:seconds|minutes)\b", r"\bbetter than\b", r"\bcompetitors?\b",
          r"\blicen[cs]e\w*", r"\bMIT\b", r"(?:€|\$|£)\s?\d", r"\b\d[\d ,.]*\s?(?:EUR|USD|SEK|kr\b)", r"\basked for\b"]


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


@pytest.fixture(scope="module")
def by(client):            # after the client, so the product name is set when the page text is read
    return {x["path"]: x for x in pages.docs_pages()}


@pytest.fixture(scope="module")
def shop():
    """The shop sample in SQLite, the plan from its names, and the check of that plan against its rows."""
    src = sample_source()
    p = plan(seed.schema("shop"))
    out = {"run": src.execute, "plan": p, "check": evidence.validate(p, src.execute),
           "counted": plan(seed.schema("shop"), execute=src.execute)}
    yield out
    src.close()


def _norm(s: str) -> str:
    return " ".join(s.split())


def has(page: dict, *items) -> None:
    text = _norm(page["md"])
    for x in items:
        assert _norm(str(x)) in text, f"not on the page: {x!r}"


def sql_blocks(page: dict) -> list[str]:
    return re.findall(r"```sql\n(.*?)```", page["md"], re.S)


def answers(page: dict, run) -> list[list[tuple]]:
    """Every SQL block of the page, run on the shop sample: the rows of each as tuples, in the page's order."""
    return [[tuple(r.values()) for r in run(b)] for b in sql_blocks(page)]


# ------------------------------------------------------------------ where the pages are -------------------------------

@pytest.mark.parametrize("path", [BRIDGE, MERGE, TOTAL])
def test_the_page_renders_under_answers_at_its_short_address(client, by, path):
    pg = by[path]
    assert pg["title"] == TITLES[path] and pg["group"] == "Answers" and pg["depth"] == 2
    r = client.get(path)
    assert r.status_code == 200 and "{{" not in r.text and TITLES[path] in r.text
    assert client.get(path + ".md").status_code == 200
    long = "/docs/answers/" + pages._slug(TITLES[path])                    # the short address is the page's one address
    assert long != path and long not in by
    assert pg["md"].count("**Short answer:**") == 1 and "**With Krusgraph:**" in pg["md"] and "**More:**" in pg["md"]
    assert "What it does not do:" in pg["md"]                              # each page says where Krusgraph stops
    for link in re.findall(r"\]\((/[^)#\s]*)", pg["md"]):                  # every internal link answers
        assert client.get(link).status_code == 200, (path, link)


def test_the_pages_are_linked_from_the_pages_they_belong_to(client, by):
    wanted = {"/docs/answers/why-is-my-power-bi-total-doubled": [BRIDGE, MERGE, TOTAL],
              "/docs/answers/how-do-i-find-primary-and-foreign-keys-in-a-fabric-lakehouse": [MERGE],
              "/docs/concepts/how-relationships-are-inferred": [BRIDGE],
              BRIDGE: [MERGE, TOTAL], MERGE: [BRIDGE], TOTAL: [BRIDGE, MERGE]}
    for src, targets in wanted.items():
        html = client.get(src).text
        for t in targets:
            assert f"]({t})" in by[src]["md"], (src, t)
            assert f'href="{t}"' in html, (src, t)
    menu = client.get("/docs").text
    sitemap = client.get("/sitemap.xml").text
    llms = client.get("/llms-full.txt").text
    for path, title in TITLES.items():
        assert f'href="{path}"' in menu, path
        assert f"<loc>https://krusgraph.test{path}</loc>" in sitemap, path
        assert title in llms, path
        assert f'href="{path}"' in client.get("/docs/answers").text, path


# ------------------------------------------------------------------ the bridge page ----------------------------------

def test_the_bridge_page_counts_what_its_sql_returns(by, shop):
    pg = by[BRIDGE]
    pairs, most, twice = answers(pg, shop["run"])
    assert pairs == [(134, 60, 8)] and most == [(3, 25)] and twice == [(12,)]
    rows = seed.rows()["order_items"]                                      # recounted from the rows, not only by the SQL
    assert len(rows) == 134 and len({(r[0], r[2]) for r in rows}) == 122
    has(pg, "134 rows that pair 60 orders with 8 products", "up to 3 different products", "up to 25 different orders",
        "12 pairs of order and product occur more than once: the 134 rows hold 122 different pairs")


def test_the_bridge_page_says_what_the_plan_reports(by, shop):
    pg = by[BRIDGE]
    s = seed.schema("shop")                                                # the shop with a table of pairs added, by name
    s.tables["tags"] = Table("tags", [Column("tag_id", "int"), Column("name", "string")], schema="shop")
    s.tables["product_tags"] = Table("product_tags", [Column("product_id", "int"), Column("tag_id", "int")], schema="shop")
    p = plan(s)
    assert p.keys["product_tags"] == (["product_id", "tag_id"], "K4")
    assert sorted((r.source_cols, r.target, r.rule) for r in p.relationships if r.source == "product_tags") == [
        (["product_id"], "products", "R1"), (["tag_id"], "tags", "R1")]
    assert shop["plan"].keys["order_items"] == (["order_id", "line_no"], "K5")
    has(pg, "gets the key `product_id` + `tag_id` by K4 and two relationships by R1", "`order_items` by `order_id` + `line_no`")
    role = graphs.analyze(p)["roles"]
    assert role["product_tags"]["role"] == "bridge" and role["order_items"]["role"] == "fact"
    why = role["product_tags"]["why"].split(";")[0]
    has(pg, f'the role `bridge`, with the reason "{why}"', "`order_items` gets the role `fact`")
    # the check: the key of the line table holds; the pair is counted only as a key the caller gives
    (k,) = [x for x in shop["check"]["keys"] if x["table"] == "order_items"]
    assert (k["columns"], k["rows"], k["distinct"], k["nulls"]) == (["order_id", "line_no"], 134, 134, 0)
    links = [x for x in shop["check"]["relationships"] if x["source"] == "order_items"]
    assert sorted(x["target"] for x in links) == ["orders", "products"] and all(x["orphans"] == 0 for x in links)
    has(pg, "134 rows, 134 distinct values of `order_id` + `line_no`, and no row without its order or its product")
    as_pair = plan(seed.schema("shop"), keys={"order_items": ["order_id", "product_id"]})
    (kp,) = [x for x in evidence.validate(as_pair, shop["run"])["keys"] if x["table"] == "order_items"]
    assert kp["rule"] == "K1"
    has(pg, f'the answer is "{kp["verdict"]}"')
    # the draft: the bridge as a table with its role, one relationship to each side, and nothing wider
    d = semantic_model.draft(p, INFO, name="shop_model", combined=False)
    assert d["summary"]["roles"]["product_tags"] == "bridge"
    assert "annotation Krusgraph_Role = bridge" in d["parts"]["definition/tables/product_tags.tmdl"]
    rel = d["parts"]["definition/relationships.tmdl"]
    assert "fromColumn: product_tags.product_id\n\ttoColumn: products.product_id" in rel
    assert "fromColumn: product_tags.tag_id\n\ttoColumn: tags.tag_id" in rel
    everything = "\n".join(d["parts"].values())
    for never in ("bothDirections", "crossFilteringBehavior", "toCardinality", "fromCardinality", "CROSSFILTER"):
        assert never not in everything, never                              # "never writes ... many-to-many ... both directions"
    assert sorted(t for t in s.tables) == sorted(n.split("/")[-1][:-5] for n in d["parts"]
                                                  if n.startswith("definition/tables/") and "Calendar" not in n)   # no table made up


# ------------------------------------------------------------------ the merge page -----------------------------------

def test_the_merge_page_counts_what_its_sql_returns(by, shop):
    pg = by[MERGE]
    merged, unique, predicted, fixed = answers(pg, shop["run"])
    assert merged == [(103,)] and unique == [(17, 10)] and predicted == [(103,)] and fixed == [(60,)]
    rows = seed.rows()
    per = {}
    for a in rows["addresses"]:
        per[a[1]] = per.get(a[1], 0) + 1
    assert len(rows["orders"]) == 60 and len(rows["addresses"]) == 17 and max(per.values()) == 2
    several = {c for c, n in per.items() if n > 1}
    twice = sum(1 for o in rows["orders"] if o[1] in several)
    assert (len(several), twice, 60 - twice) == (7, 43, 17) and 2 * twice + (60 - twice) == 103
    assert len({o[0] for o in rows["orders"]}) == 60 and len({a[0] for a in rows["addresses"]}) == 17
    has(pg, "`orders` has 60 rows and `addresses` has 17", "It returns 103 rows, not 60",
        "17 rows and 10 distinct values of `customer_id`", "7 customers have more than one address",
        "Here 103, the number the merge gave", "The 43 orders of the customers with two addresses come out twice, and the other 17 once",
        "so this merge keeps the 60 rows")


def test_the_merge_page_says_what_the_key_check_reports(by, shop):
    pg = by[MERGE]
    keys = shop["check"]["keys"]
    assert len(keys) == 6 and all(k["verdict"].startswith("unique in all") for k in keys)
    (a,) = [k for k in keys if k["table"] == "addresses"]
    assert (a["columns"], a["rows"], a["distinct"]) == (["address_id"], 17, 17)
    has(pg, "all six keys hold: `addresses.address_id` has 17 rows and 17 distinct values")
    to_addresses = [(r.source, r.source_cols, r.target_cols, r.rule) for r in shop["counted"].relationships if r.target == "addresses"]
    assert to_addresses == [("orders", ["ship_to_id"], ["address_id"], "R5")]        # through ship_to_id, never customer_id
    # the same shop with a second row for one customer
    faulty = shop_faults.check()
    (k,) = [x for x in faulty["validate"]["keys"] if x["table"] == "customers"]
    assert (k["rows"], k["distinct"]) == (11, 10)
    onto = [r for r in faulty["validate"]["relationships"] if r["target"] == "customers"]
    tail = "but the target key of customers is not unique, so a row can match more than one"
    assert len(onto) >= 3 and all(r["verdict"].endswith(tail) for r in onto)
    has(pg, f'the answer for the key of `customers` is "{k["verdict"]}"', f'carries "{tail}"')
    data = shop_faults.tables()
    run, close = shop_faults._sqlite(data, shop_faults.SCHEMA)
    try:
        (m,) = run(f"SELECT COUNT(*) AS n FROM {shop_faults.SCHEMA}.orders AS o JOIN {shop_faults.SCHEMA}.customers AS c ON c.customer_id = o.customer_id")
        (o,) = run(f"SELECT COUNT(*) AS n FROM {shop_faults.SCHEMA}.orders WHERE customer_id = {shop_faults.DUPLICATE_CUSTOMER[0]}")
    finally:
        close()
    assert (len(data["orders"][1]), m["n"], o["n"]) == (60, 68, 8)
    has(pg, "A merge of the 60 orders with those customers returns 68 rows, because the customer with two rows has 8 orders")
    # the draft sets no key on that table and relates nothing onto it, and its README says why
    p = plan(shop_faults.schema())
    d = semantic_model.draft(p, {**INFO, "schema": shop_faults.SCHEMA}, name="m", validation=faulty["validate"], combined=False)
    assert "isKey" not in d["parts"]["definition/tables/customers.tmdl"]
    assert "toColumn: customers." not in d["parts"]["definition/relationships.tmdl"]
    assert "not unique in the rows" in d["parts"]["README.generated.md"]
    assert "docs/PLANTED-FAULTS.md" in pg["md"] and (Path(__file__).resolve().parents[1] / "docs" / "PLANTED-FAULTS.md").exists()


# ------------------------------------------------------------------ the totals page ----------------------------------

def test_the_totals_page_counts_what_its_sql_returns(by, shop):
    pg = by[TOTAL]
    once, joined, per_category, all_orders, highest, highest_of_all = answers(pg, shop["run"])
    assert [round(v, 2) for v in once[0]] == [1666.6]
    assert (round(joined[0][0], 2), joined[0][1], joined[0][2]) == (22610.9, 134, 8)
    assert per_category == [("Accessories", 39), ("Bikes", 22), ("Tea", 44)] and all_orders == [(60,)]
    assert highest == [("Accessories", 59.0), ("Bikes", 899.0), ("Tea", 6.5)] and highest_of_all == [(899.0,)]
    has(pg, "`products` has 8 rows", "sum to 1666.6", "the answer is 22610.9", "134 joined rows for 8 products",
        "the three rows, 39, 22 and 44, add up to 105, and the shop has 60 orders",
        "The highest list price per category is 59, 899 and 6.5; the total row shows 899, the highest of all, and not 964.5",
        "would show all 60 orders on every row; we have not run that in Power BI", "gives 39, 22 and 44")
    assert 39 + 22 + 44 == 105 and 59 + 899 + 6.5 == 964.5
    # the two sums and the rows per product are the worked example's (CASE1), so the two pages cannot drift apart
    worked = _norm(by["/docs/concepts/worked-example"]["md"])                 # _norm: its thousands space is a plain one here
    assert "22 610.90" in worked and "1 666.60" in worked and "16.75 `order_items` rows for each `products` row" in worked


def test_the_totals_page_says_what_the_check_and_the_draft_do(by, shop):
    pg = by[TOTAL]
    (f,) = shop["check"]["amount_levels"]["findings"]
    assert (f["header"], f["line"], f["amount_columns"]) == ("products", "order_items", ["list_price"])
    per = f["rows_per_header"]
    has(pg, f"{per['avg_lines']} `order_items` rows for each `products` row on average, between {per['min_lines']} and {per['max_lines']}",
        f'reads "{f["do_instead"]}"')
    d = semantic_model.draft(shop["plan"], INFO, name="shop_model")
    (h,) = d["summary"]["header_amounts"]
    assert (h["table"], h["column"], h["summarize_by"]) == ("products", "list_price", "none")
    price = d["parts"]["definition/tables/products.tmdl"].split("column list_price")[1].split("\n\n")[0]
    assert "summarizeBy: none" in price
    (oa,) = d["summary"]["order_amount"]["measures"]
    assert "[quantity]" in oa["expression"] and "[list_price]" in oa["expression"]       # quantity times price, over the lines
    everything = "\n".join(d["parts"].values())
    for never in ("bothDirections", "crossFilteringBehavior"):                           # "no filter in both directions"
        assert never not in everything, never


# ------------------------------------------------------------------ the text rules -----------------------------------

@pytest.mark.parametrize("path", [BRIDGE, MERGE, TOTAL])
def test_every_sql_block_runs_on_the_shop_sample_and_reads_only(by, shop, path):
    blocks = sql_blocks(by[path])
    assert len(blocks) >= 3
    for b in blocks:
        assert b.lstrip().upper().startswith("SELECT") and "shop." in b, b
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|MERGE)\b", b, re.I), b
        assert shop["run"](b), b


@pytest.mark.parametrize("path", [BRIDGE, MERGE, TOTAL])
def test_what_is_said_about_power_bi_links_to_learn_and_says_what_was_not_run(by, path):
    md = by[path]["md"]
    learn = re.findall(r"\]\((https://learn\.microsoft\.com/[^)\s]+)\)", md)
    assert len(learn) >= 2 and "read 25 December 2026" in md
    outside = [u for u in re.findall(r"\]\((https?://[^)\s]+)\)", md)
               if not u.startswith(("https://learn.microsoft.com/", "https://github.com/Krusmaster/fabric-backend/"))]
    assert outside == []                                                   # no forum address, no other site
    assert "community.fabric" not in md and "stackoverflow" not in md.lower()
    assert "Nothing on this page was run in Fabric" in md and "`tests/test_docs3_forum_pages.py`" in md
    assert "`fabric_backend/seed.py`" in md and "synthetic" in md
    live = (Path(__file__).resolve().parents[1] / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert "DOCS3" in live and path in live


@pytest.mark.parametrize("path", [BRIDGE, MERGE, TOTAL])
def test_the_page_keeps_the_text_rules(client, by, path):
    prose = re.sub(r"```.*?```", " ", by[path]["md"], flags=re.S)
    prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", prose)                     # not code, not link targets
    for b in BANNED:
        assert not re.search(b, prose, flags=re.I if b not in (r"\bGA\b", r"\bMIT\b") else 0), b
    assert not re.search(r"\b(?:minutes?|hours?|days?|weeks?) (?:instead|less)\b", prose, flags=re.I)    # no time claims
    assert "$" not in by[path]["md"]                                       # no formula here: the mathematics page has it
    text = client.get(path).text.lower()
    for word in ("seamless", "effortless", "one-click", "self-learning"):
        assert word not in text, word
