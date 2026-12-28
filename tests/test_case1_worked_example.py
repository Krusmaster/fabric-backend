"""CASE1 (24 December 2026): the docs page "A worked example: from seven tables to a checked plan"
(/docs/concepts/worked-example, in "How it works" after the mathematics page).

The page walks the synthetic shop of fabric_backend/seed.py through the plan, the column no naming rule places, the
check, the total that would double and the dry run of one creating tool. What must hold: every number on the page is
recomputed here from the engine (the names rules, the server's plan_backend, validate_plan and create_semantic_model run
on seed.py's rows in SQLite, with no network and no Fabric), every table row and every quoted answer on the page is the
one the engine gives, and no other number stands on the page. A change of the rules, the sample or a tool's answer
fails here until the page says the new thing."""
from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

import pytest
import requests
from starlette.testclient import TestClient

from fabric_backend import demo, pages, seed, server, start_flow
from fabric_backend.infer import RULES, plan
from fabric_backend.platforms.local import sample_source
from fabric_backend.schema import Column, Schema, Table

PATH = "/docs/concepts/worked-example"
TITLE = "A worked example: from seven tables to a checked plan"
WS = "11111111-1111-1111-1111-111111111111"
SECTIONS = ["How the numbers on this page were made", "The seven tables", "The plan from the names",
            "The column no naming rule places", "What an ambiguous column looks like", "The check against the rows",
            "The total that would double", "The dry run of one creating tool", "What a person decides",
            "Try it yourself"]
# the round's text rules (docs_lint has its own, wider list for the whole site)
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"stores nothing", r"\bverified\b", r"\bofficial\w*", r"\bmakers?\b",
          r"every tool", r"without a dry run", r"works with", r"integrated with", r"\bfaster\b", r"\bquick\w*", r"\bfast\b",
          r"\bsav(?:es?|ings?)\b", r"\binstant\w*", r"\bin (?:seconds|minutes)\b", r"\bbetter than\b", r"\bcompetitors?\b",
          r"\blicen[cs]e\w*", r"\bMIT\b", r"(?:€|\$|£)\s?\d", r"\b\d[\d ,.]*\s?(?:EUR|USD|SEK|kr\b)"]
WORDS = {7: "seven", 6: "six", 5: "five", 1: "one", 0: "none"}


# ------------------------------------------------------------------ the engine, run on the sample -------------------

@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


@pytest.fixture(scope="module")
def page(client):          # after the client, so the product name is set when the page text is read
    return next(x for x in pages.docs_pages() if x["path"] == PATH)


@pytest.fixture(scope="module")
def names():
    """The plan from the names alone: plan() on the schema, no rows (what /check shows for the sample)."""
    return plan(seed.schema("shop"))


@pytest.fixture(scope="module")
def tools():
    """plan_backend, validate_plan and create_semantic_model's dry run as the hosted server answers them, with the
    sign-in and the source lookups replaced, the schema read from seed.py and the SQL run on seed.py's rows in SQLite
    (the doubles of tests/test_creating_tools.py). Nothing is posted: a POST would fail the test."""
    from conftest import FabricNotReached
    mp = pytest.MonkeyPatch()
    src = sample_source()
    deploy = importlib.import_module("fabric_backend.deploy")
    posted: list[str] = []

    def not_reached(*a, **k):
        raise FabricNotReached("CASE1: the worked example does not reach Fabric")

    mp.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    mp.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    mp.setattr(server.auth, "sql", lambda ctx: "sql-token")
    mp.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    mp.setattr(server, "_resolve_source", lambda ws, s, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": s, "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": s})
    mp.setattr(server, "_execute_factory", lambda item, tok: src.execute)
    mp.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: seed.schema(schema)))
    mp.setattr(deploy.time, "sleep", lambda s: None)
    mp.setattr(server, "_live_model", lambda workspace_id, name, headers: {
        "item": None, "parts": None, "listed": False, "error": FabricNotReached("CASE1: no Fabric")})
    mp.setattr(server, "_workspace_items", not_reached)
    mp.setattr(requests, "post", lambda url, **k: posted.append(url) or not_reached())
    try:
        out = {"plan": json.loads(server.plan_backend("demo", "demo_lh", schema="shop")),
               "check": json.loads(server.validate_plan("demo", "demo_lh", schema="shop")),
               "full": json.loads(server.validate_plan("demo", "demo_lh", schema="shop", detail="full")),
               "model": json.loads(server.create_semantic_model("demo", "demo_lh", name="shop_model", schema="shop")),
               "posted": posted}
    finally:
        mp.undo()
        src.close()
    return out


@pytest.fixture(scope="module")
def ambiguous():
    """The shop with one table and one column added, to show what the plan reports for a column two tables answer to."""
    s = seed.schema("shop")
    s.tables["producers"] = Table("producers", [Column("producer_id", "int"), Column("name", "string")], schema="shop")
    s.tables["order_items"].columns.append(Column("prod_id", "int"))
    return plan(s)


def _norm(s: str) -> str:
    return " ".join(s.split())


def has(page, *items) -> None:
    text = _norm(page["md"])
    for x in items:
        assert _norm(str(x)) in text, f"not on the page: {x!r}"


def _sections(md: str) -> dict:
    out = {}
    for block in md.split("\n#### ")[1:]:
        title, _, body = block.partition("\n")
        out[title.strip()] = body
    return out


# ------------------------------------------------------------------ where the page is ----------------------------------

def test_the_page_renders_in_how_it_works_after_the_mathematics_page(page, client):
    assert page["title"] == TITLE and page["group"] == "How it works" and page["depth"] == 2
    titles = [x["title"] for x in pages.docs_pages() if x["group"] == "How it works" and x["depth"] == 2]
    assert titles[titles.index(TITLE) - 1] == "The mathematics behind the rules and checks"
    r = client.get(PATH)
    assert r.status_code == 200 and "{{" not in r.text and TITLE in r.text
    assert list(_sections(page["md"])) == SECTIONS
    for s in SECTIONS:
        assert f'<h2 id="{pages._slug(s)}">{s}</h2>' in r.text, s        # a #### is the page's h2
    assert client.get(PATH + ".md").status_code == 200
    long = "/docs/concepts/" + pages._slug(TITLE)                         # the short address is the page's one address
    assert all(x["path"] != long for x in pages.docs_pages())


def test_it_is_linked_where_the_rules_and_the_sample_are_introduced(client):
    by = {x["path"]: x for x in pages.docs_pages()}
    for src in ("/docs", "/docs/concepts", "/docs/concepts/how-relationships-are-inferred"):
        assert f"]({PATH})" in by[src]["md"], src
        assert f'href="{PATH}"' in client.get(src).text, src
    assert PATH in client.get("/sitemap.xml").text
    assert PATH in client.get("/llms.txt").text or TITLE in client.get("/llms-full.txt").text


# ------------------------------------------------------------------ the tables ---------------------------------------

def test_the_seven_tables_with_their_columns_and_rows(page, names):
    rows = {t: len(r) for t, r in seed.rows().items()}
    s = seed.schema("shop")
    assert len(s.tables) == 7 and WORDS[len(s.tables)] in TITLE
    for t, table in s.tables.items():
        cols = ", ".join(c.name for c in table.columns)                    # one code span: docs_lint reads `list_price` alone as a tool
        has(page, f"| `{t}` | `{cols}` | {rows[t]} |")
    has(page, f"{sum(len(t.columns) for t in s.tables.values())} columns and {sum(rows.values())} rows in all")
    assert seed.rows() == seed.rows()                                      # the same rows every run
    assert all(t.keys == [] and t.foreign_keys == [] for t in s.tables.values())   # "no table declares a key"


# ------------------------------------------------------------------ the plan from the names -------------------------

def test_the_keys_and_relationships_with_their_rules(page, names):
    has(page, "> " + names.summary().splitlines()[0])
    for t, (cols, rule) in names.keys.items():
        has(page, f"| `{t}` | {' + '.join(f'`{c}`' for c in cols)} | {rule} |")
    for t in names.keyless:
        has(page, f"| `{t}` | no key | K3 |")
    assert names.keyless == ["audit_log"]
    for r in names.relationships:
        has(page, f"| `{r.source}.{'+'.join(r.source_cols)}` | `{r.target}.{'+'.join(r.target_cols)}` | {r.rule} |")
    by_rule: dict[str, int] = {}
    for _t, (_c, rule) in names.keys.items():
        by_rule[rule] = by_rule.get(rule, 0) + 1
    assert by_rule == {"K2": 5, "K5": 1} and {r.rule for r in names.relationships} == {"R1"}
    has(page, f"{WORDS[by_rule['K2']].capitalize()} keys come from rule K2", f"{WORDS[by_rule['K5']]} from K5",
        f"All {WORDS[len(names.relationships)]} relationships come from rule R1")
    for rule in ("K3", "K5", "R1", "R5"):                                  # the rules the page explains exist as such
        assert rule in RULES
    assert RULES["K1"] == "`keys` override from the caller"
    assert plan(seed.schema("shop"), keys=demo.DEMO_KEYS).keys["order_items"][1] == "K1"     # "the rule then reads K1"


def test_the_column_no_naming_rule_places(page, names, tools):
    assert names.ambiguous == [] and names.proposed == []
    linked = {(r.source, c) for r in names.relationships for c in r.source_cols}
    assert ("orders", "ship_to_id") not in linked
    d = demo.demo_plan()
    assert d["unlinked"] == [{"table": "orders", "column": "ship_to_id", "note": d["unlinked"][0]["note"]}]
    has(page, d["unlinked"][0]["note"])
    (sg,) = demo.demo_suggestions()
    ev = sg["evidence"]
    assert (sg["target"], sg["target_cols"]) == ("addresses", ["address_id"])
    has(page, f"| `addresses.address_id` | {ev['matched']} of {ev['rows_with_value']} | {ev['distinct_values']} |",
        f"| `{sg['runner_up']['target']}.customer_id` | {sg['runner_up']['matched']} of {sg['runner_up']['rows_with_value']} |")
    # recounted from the rows, not only read from the suggestion
    rows = seed.rows()
    ship = [o[3] for o in rows["orders"]]
    assert sum(v in {a[0] for a in rows["addresses"]} for v in ship) == ev["matched"] == len(ship)
    assert sum(v in {c[0] for c in rows["customers"]} for v in ship) == sg["runner_up"]["matched"]
    assert len(set(ship)) == ev["distinct_values"]
    # with a connection the plan counts the role column itself (R5) and says what it counted
    p = tools["plan"]
    r5 = [r for r in p["relationships"] if r["rule"] == "R5"]
    assert len(r5) == 1 and (r5[0]["source"], r5[0]["source_cols"], r5[0]["target"]) == ("orders", ["ship_to_id"], "addresses")
    has(page, "> " + r5[0]["note"], "> " + p["summary"].splitlines()[0], "> " + p["summary"].splitlines()[1],
        "> " + p["coverage"]["headline"])
    assert p["ambiguous"] == [] and not p.get("proposed")
    assert 2 * sg["runner_up"]["matched"] > sg["runner_up"]["rows_with_value"]          # "more than half"
    q = start_flow.guide(step="decide", sample=True)["found"]
    assert q["question"] == q["decisions"][0]["question"] + " Accept or reject."
    has(page, "> " + q["decisions"][0]["question"])
    assert len(p["relationships"]) == len(names.relationships) + 1


def test_what_an_ambiguous_column_looks_like(page, ambiguous, names):
    assert ambiguous.ambiguous == [{"table": "order_items", "column": "prod_id", "candidates": ["products", "producers"], "rule": "R4"}]
    has(page, "`" + json.dumps(ambiguous.ambiguous[0]) + "`", "> " + ambiguous.summary().splitlines()[-1])
    assert len(ambiguous.relationships) == len(names.relationships)       # reported, and not applied
    assert not any("prod_id" in r.source_cols for r in ambiguous.relationships)


# ------------------------------------------------------------------ the check --------------------------------------

def test_the_check_counts(page, tools):
    v, full = tools["check"], tools["full"]
    has(page, "> " + v["summary"], "> " + v["note"])
    t = v["totals"]
    assert t["keys"] == {"checked": 6, "passed": 6, "failed": 0} and t["relationships"] == {"checked": 7, "passed": 7, "failed": 0}
    assert v["time_budget"]["counted"] == t["keys"]["checked"] + t["relationships"]["checked"] and not v["time_budget"]["ran_out"]
    has(page, f"{v['time_budget']['counted']} counts")
    keys = full.get("keys") or full.get("validation", {}).get("keys")
    rels = full.get("relationships") or full.get("validation", {}).get("relationships")
    assert len(keys) == 6 and len(rels) == 7
    for k in keys:
        has(page, f"| `{k['table']}` | {k['rows']} | {k['distinct']} | {k['nulls']} |")
        assert k["rows"] == k["distinct"] == len(seed.rows()[k["table"]])
    for r in rels:
        has(page, f"| `{r['source']}.{'+'.join(r['columns'])}` → `{r['target']}` | {r['rule']} | {r['rows_with_value']} | {r['orphans']} |")
    proof = start_flow.sample_proof()
    assert proof["rows"] == sum(k["rows"] for k in keys)
    has(page, f"{proof['rows']} rows in the six tables with a key")
    # the one open question is the table without a key
    assert "1 open question" in v["summary"] and tools["plan"]["keyless"] == ["audit_log"]


# ------------------------------------------------------------------ the total that would double ---------------------

def test_the_total_that_would_double(page, tools):
    (f,) = tools["check"]["attention"]["amount_levels"]
    assert (f["header"], f["line"], f["amount_columns"]) == ("products", "order_items", ["list_price"])
    per = f["rows_per_header"]
    has(page, f"{per['avg_lines']} `order_items` rows for each `products` row on average, between {per['min_lines']} and {per['max_lines']}",
        "> " + f["do_instead"])
    found = start_flow.guide(sample=True)["found"]
    (line,) = found["doubled"]
    has(page, "> " + line, "> " + found["proof"]["grain"])
    # the two sums, recomputed from the rows
    rows = seed.rows()
    price = {p[0]: p[3] for p in rows["products"]}
    joined = round(sum(price[i[2]] for i in rows["order_items"]), 2)
    once = round(sum(price.values()), 2)
    assert f"{joined:,.2f}".replace(",", "\u202f") in line and f"{once:,.2f}".replace(",", "\u202f") in line
    assert f"about {round(joined / once, 1)}x" in line
    by = {}
    for i in rows["order_items"]:
        by[i[2]] = by.get(i[2], 0) + 1
    assert (min(by.values()), max(by.values()), sum(by.values()) / len(by)) == (per["min_lines"], per["max_lines"], per["avg_lines"])
    assert tools["check"]["totals"]["amount_levels"] == {"checked": 1, "passed": 0, "failed": 1}


# ------------------------------------------------------------------ the dry run ------------------------------------

def test_the_dry_run_of_the_semantic_model(page, tools):
    m = tools["model"]
    s = m["summary"]
    assert m["dry_run"] is True and tools["posted"] == [] and "error" not in m
    assert m["rest"]["method"] == "POST" and m["rest"]["url"].endswith(f"/workspaces/{WS}/semanticModels")
    assert m["rest"]["body_preview"]["displayName"] == "shop_model"
    parts = m["rest"]["parts"]
    table_files = [p for p in parts if p.startswith("definition/tables/")]
    assert len(table_files) == s["tables"] + 1 and "definition/tables/Calendar.tmdl" in table_files
    has(page, f"{len(parts)} definition files", f"{len(table_files)} of them table files",
        f"| Tables | {s['tables']}, and a date table named `{s['date_table']['name']}` |",
        f"| Relationships, active | {s['relationships_active']} |",
        f"| Relationships, inactive | {s['relationships_inactive']} |",
        f"| Measures | {len(s['measures'])}: {', '.join(x['name'] for x in s['measures'])} |",
        f"| Tables without a key | {len(s['keyless'])}: `{s['keyless'][0]}` |",
        f"| Storage mode | {s['storage_mode']} |")
    (inactive,) = s["inactive"]
    assert (inactive["source"], inactive["columns"], inactive["target"], inactive["rule"]) == ("orders", ["ship_to_id"], "addresses", "R5")
    has(page, "> " + inactive["why"])
    (h,) = s["header_amounts"]
    assert (h["table"], h["column"], h["summarize_by"]) == ("products", "list_price", "none")
    (oa,) = s["order_amount"]["measures"]
    has(page, f"`{oa['expression']}`", "> " + oa["price_note"])
    has(page, f"| Date table range | {s['date_table']['range']} |")
    for line in m["read_from_rows"]:
        has(page, "> " + line)
    (nr,) = s["date_table"]["not_related"]
    assert (nr["fact"], nr["column"]) == ("audit_log", "happened_at")
    has(page, m["rest"]["delegated_scope"])
    # the sample path of the start tool names the same item
    built = {x["tool"]: x["name"] for x in start_flow.guide(step="dry_run", sample=True)["found"]["would_build"]}
    assert built["create_semantic_model"] == "shop_model"


# ------------------------------------------------------------------ nothing else on the page ------------------------

def _quoted(tools, names, ambiguous) -> list[str]:
    """Every answer the page quotes word for word (a line starting with '> ')."""
    p, v, m = tools["plan"], tools["check"], tools["model"]
    found = start_flow.guide(sample=True)["found"]
    r5 = next(r for r in p["relationships"] if r["rule"] == "R5")
    return ([names.summary().splitlines()[0], r5["note"],
             start_flow.guide(step="decide", sample=True)["found"]["decisions"][0]["question"], *p["summary"].splitlines()[:2], p["coverage"]["headline"],
             ambiguous.summary().splitlines()[-1], v["summary"], v["note"], v["attention"]["amount_levels"][0]["do_instead"],
             found["doubled"][0], found["proof"]["grain"], m["summary"]["inactive"][0]["why"],
             m["summary"]["order_amount"]["measures"][0]["price_note"], *m["read_from_rows"]])


def test_every_quoted_line_is_an_answer_of_the_engine(page, tools, names, ambiguous):
    quoted = {_norm(q) for q in _quoted(tools, names, ambiguous)}
    blocks = re.findall(r"(?m)^> (.+(?:\n> .+)*)", page["md"])
    assert blocks
    for b in blocks:
        assert _norm(b.replace("\n> ", " ")) in quoted, b


def test_no_number_on_the_page_that_the_engine_did_not_give(page, tools, names, ambiguous):
    """Outside the quoted answers, code and links, every figure on the page is one of the engine's."""
    v, m, p = tools["check"], tools["model"], tools["plan"]
    full = tools["full"]
    keys = full.get("keys") or full.get("validation", {}).get("keys")
    rels = full.get("relationships") or full.get("validation", {}).get("relationships")
    (sg,) = demo.demo_suggestions()
    per = v["attention"]["amount_levels"][0]["rows_per_header"]
    s = seed.schema("shop")
    rows = {t: len(r) for t, r in seed.rows().items()}
    allowed = {str(x) for x in (
        *rows.values(), sum(rows.values()), sum(len(t.columns) for t in s.tables.values()),
        *(k[f] for k in keys for f in ("rows", "distinct", "nulls")),
        *(r[f] for r in rels for f in ("rows_with_value", "orphans")),
        sg["evidence"]["matched"], sg["evidence"]["rows_with_value"], sg["evidence"]["distinct_values"],
        sg["runner_up"]["matched"], sg["runner_up"]["rows_with_value"],
        v["time_budget"]["counted"], start_flow.sample_proof()["rows"],
        per["avg_lines"], per["min_lines"], per["max_lines"],
        m["summary"]["tables"], m["summary"]["relationships_active"], m["summary"]["relationships_inactive"],
        len(m["summary"]["measures"]), len(m["summary"]["keyless"]), len(m["rest"]["parts"]),
        m["summary"]["tables"] + 1)}
    text = page["md"]
    text = re.sub(r"(?m)^> .*$", " ", text)                                # the quoted answers (checked above)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)                    # the code to run it yourself
    text = re.sub(r"`[^`\n]*`", " ", text)                                # names and expressions
    text = re.sub(r"\]\([^)]*\)", "] ", text)                              # link targets
    text = text.replace(m["summary"]["date_table"]["range"], " ").replace(m["summary"]["storage_mode"], " ")
    text = re.sub(r"\b[KR][0-9]\b", " ", text)                             # rule ids
    figures = re.findall(r"(?<![A-Za-z])\d+(?:[.,]\d+)*", text)
    assert figures
    assert [f for f in figures if f not in allowed] == []


def test_the_page_says_how_the_numbers_were_made_and_on_which_rows(page):
    how = _sections(page["md"])["How the numbers on this page were made"]
    assert "`fabric_backend/seed.py`" in how and "SQLite" in how and "A source of your own gives other numbers" in " ".join(how.split())
    assert "`tests/test_case1_worked_example.py`" in how
    assert "synthetic" in page["md"].split("####")[0]
    live = (Path(__file__).resolve().parents[1] / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert "CASE1" in live and PATH in live


def test_what_a_person_decides_has_one_row_per_step(page):
    part = _sections(page["md"])["What a person decides"]
    steps = re.findall(r"(?m)^\| \*\*([^*]+)\*\* \|", part)
    assert steps == ["The plan from the names", "The column no naming rule places", "The check against the rows",
                     "The total that would double", "The dry run"]
    for line in re.findall(r"(?m)^\| \*\*.*$", part):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert len(cells) == 3 and all(len(c) > 20 for c in cells[1:]), line


def test_the_page_keeps_the_text_rules(page):
    prose = re.sub(r"```.*?```", " ", page["md"], flags=re.S)
    prose = re.sub(r"(?m)^> .*$", " ", prose)                             # the engine's own answers, quoted as they are
    prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", prose)                    # not code, not link targets
    for b in BANNED:
        assert not re.search(b, prose, flags=re.I if b not in (r"\bGA\b", r"\bMIT\b") else 0), b
    assert not re.search(r"\b(?:minutes?|hours?|days?|weeks?) (?:instead|less)\b", prose, flags=re.I)    # no time claims
