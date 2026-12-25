"""CASE2 (25 December 2026): the docs page "A worked example on SAP tables: from seventeen tables to a checked plan"
(/docs/concepts/sap-worked-example, in "How it works" after the SAP business rules page).

The SAP counterpart of CASE1's page. It walks the synthetic SAP-shaped tables of fabric_backend/sap_demo.py through
what the name rules find on their own, the plan with the SAP pack, what the pack does not recognise, the check against
the rows, the client in every join and the total that would double. What must hold: every number on the page is
recomputed here from the engine (plan(), and the server's plan_backend, sap_pack_draft and validate_plan run on
sap_demo.py's rows in SQLite, with no network, no Fabric and no SAP system), every table row and every quoted answer on
the page is the one the engine gives, the page's SQL gives the sums the page states, and no other number stands on the
page. A change of the pack, the rules, the sample or a tool's answer fails here until the page says the new thing."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import requests
from starlette.testclient import TestClient

from fabric_backend import pages, sap_demo, server
from fabric_backend.infer import RULES, plan
from fabric_backend.schema import Column, Schema, Table

PATH = "/docs/concepts/sap-worked-example"
TITLE = "A worked example on SAP tables: from seventeen tables to a checked plan"
CASE1 = "/docs/concepts/worked-example"
WS = "11111111-1111-1111-1111-111111111111"
PACK = "SAP pack"
ZTABLE = "sap_zsd_order_ext"
SECTIONS = ["How the numbers on this page were made", "The seventeen tables", "What the name rules find on their own",
            "The plan with the SAP pack", "What the pack does not recognise", "The check against the rows",
            "The client in every join", "The total that would double", "What a person decides", "Try it yourself"]
# the round's text rules (docs_lint has its own, wider list for the whole site)
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"stores nothing", r"\bverified\b", r"\bofficial\w*", r"\bmakers?\b",
          r"every tool", r"without a dry run", r"works with", r"integrated with", r"\bfaster\b", r"\bquick\w*", r"\bfast\b",
          r"\bsav(?:es?|ings?)\b", r"\binstant\w*", r"\bin (?:seconds|minutes)\b", r"\bbetter than\b", r"\bcompetitors?\b",
          r"\blicen[cs]e\w*", r"\bMIT\b", r"(?:€|\$|£)\s?\d", r"\b\d[\d ,.]*\s?(?:EUR|USD|SEK|kr\b)"]
WORDS = {17: "seventeen", 6: "six", 3: "three", 2: "two", 1: "one"}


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
    """The plan from the names alone, with the SAP pack switched off: what the general name rules find in SAP's names."""
    return plan(sap_demo.sqlite()[0], packs=False)


@pytest.fixture(scope="module")
def tools():
    """plan_backend, sap_pack_draft and validate_plan as the hosted server answers them, with the sign-in and the source
    lookups replaced, the schema read from sap_demo.py and the SQL run on sap_demo.py's rows in SQLite. Nothing leaves
    the machine: a request of any kind is recorded and fails, and the test below asserts that none was made."""
    from conftest import FabricNotReached
    mp = pytest.MonkeyPatch()
    _schema, execute = sap_demo.sqlite()
    reached: list[str] = []

    def not_reached(self, method, url, **k):
        reached.append(f"{method} {url}")
        raise FabricNotReached("CASE2: the worked example does not reach Fabric")

    mp.setattr(requests.sessions.Session, "request", not_reached)
    mp.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    mp.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    mp.setattr(server.auth, "sql", lambda ctx: "sql-token")
    mp.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    mp.setattr(server, "_resolve_source", lambda ws, s, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": s, "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": s})
    mp.setattr(server, "_execute_factory", lambda item, tok: execute)
    mp.setattr(server, "_table_gap_of", lambda *a, **k: None)      # as tests/conftest.py: the lakehouse's table list is a Fabric read
    mp.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: sap_demo.sqlite(schema=schema)[0]))
    try:
        out = {"plan": json.loads(server.plan_backend("demo", "sap_lh", schema="sap")),
               "pack": json.loads(server.sap_pack_draft("demo", "sap_lh", schema="sap")),
               "check": json.loads(server.validate_plan("demo", "sap_lh", schema="sap")),
               "full": json.loads(server.validate_plan("demo", "sap_lh", schema="sap", detail="full")),
               "execute": execute, "reached": reached}
    finally:
        mp.undo()
    return out


@pytest.fixture(scope="module")
def ztable():
    """The sample with one invented table of a company's own added, which the pack does not list."""
    s = sap_demo.sqlite()[0]
    s.tables[ZTABLE] = Table(ZTABLE, [Column("MANDT", "nvarchar"), Column("VBELN", "nvarchar"), Column("ZZ_PRIO", "nvarchar")], schema="sap")
    return plan(s)


@pytest.fixture(scope="module")
def sums(page, tools):
    """The page's own SQL, in the order it stands on the page, run on the sample's rows."""
    blocks = re.findall(r"```sql\n(.*?)```", page["md"], flags=re.S)
    assert len(blocks) == 4
    out = [tools["execute"](" ".join(b.split())) for b in blocks]
    assert all(len(rows) == 1 and len(rows[0]) == 1 for rows in out)
    return [next(iter(rows[0].values())) for rows in out]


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


def _rel(r: dict) -> tuple:
    return r["source"], tuple(r.get("source_cols") or r["columns"]), r["target"]


def _trap(tools, title: str) -> str:
    return next(t["text"] for t in tools["pack"]["traps"] if t["title"] == title)


# ------------------------------------------------------------------ where the page is ----------------------------------

def test_the_page_renders_in_how_it_works_after_the_sap_business_rules_page(page, client):
    assert page["title"] == TITLE and page["group"] == "How it works" and page["depth"] == 2
    paths = [x["path"] for x in pages.docs_pages() if x["group"] == "How it works" and x["depth"] == 2]
    assert paths[paths.index(PATH) - 1] == "/docs/concepts/sap-business-rules"
    r = client.get(PATH)
    assert r.status_code == 200 and "{{" not in r.text and TITLE in r.text
    assert list(_sections(page["md"])) == SECTIONS
    for s in SECTIONS:
        assert f'<h2 id="{pages._slug(s)}">{s}</h2>' in r.text, s        # a #### is the page's h2
    assert client.get(PATH + ".md").status_code == 200
    long = "/docs/concepts/" + pages._slug(TITLE)                         # the short address is the page's one address
    assert all(x["path"] != long for x in pages.docs_pages())


def test_it_is_in_the_menu_the_sitemap_and_the_llms_files(client):
    menu = client.get("/docs").text
    assert f'href="{PATH}"' in menu
    assert PATH in client.get("/sitemap.xml").text
    assert PATH in client.get("/llms.txt").text or TITLE in client.get("/llms-full.txt").text
    full = client.get("/llms-full.txt").text
    assert TITLE in full and "17 tables, 0 with keys, 0 relationships" in full


def test_it_is_linked_from_the_worked_example_and_from_the_sap_pages(client, page):
    by = {x["path"]: x for x in pages.docs_pages()}
    for src in (CASE1, "/docs/concepts/sap-on-fabric", "/docs/concepts/sap-business-rules"):
        assert f"]({PATH})" in by[src]["md"], src
        assert f'href="{PATH}"' in client.get(src).text, src
    for dst in (CASE1, "/docs/concepts/sap-on-fabric", "/docs/concepts/sap-business-rules"):     # and it links back
        assert f"]({dst})" in page["md"], dst
    for dst in set(re.findall(r"\]\((/[^)#]*)", page["md"])):
        assert client.get(dst).status_code == 200, dst


# ------------------------------------------------------------------ the tables ---------------------------------------

def test_the_seventeen_tables_with_their_columns_and_rows(page):
    t = sap_demo.tables()
    assert len(t) == 17 == sap_demo.EXPECTED["tables"] and WORDS[len(t)] in TITLE
    for name, (cols, _kinds, rows) in t.items():
        has(page, f"| `{sap_demo.PREFIX}{name.lower()}` | `{', '.join(cols)}` | {len(rows)} |")
    has(page, f"{sum(len(c) for c, _k, _r in t.values())} columns and {sum(len(r) for _c, _k, r in t.values())} rows in all")
    assert sap_demo.tables() == sap_demo.tables()                          # the same rows every run
    s = sap_demo.sqlite()[0]
    assert all(x.keys == [] and x.foreign_keys == [] for x in s.tables.values())   # "no table declares a key"
    # "two clients: client 100 with two orders, client 200 with one order that has the same number"
    orders = [(r[0], r[1]) for r in t["VBAK"][2]]
    assert sorted(orders) == [("100", "0000000001"), ("100", "0000000002"), ("200", "0000000001")]
    assert {r[0] for _n, (c, _k, rows) in t.items() if c[0] in ("MANDT", "CLIENT") for r in rows} == {"100", "200"}


def test_the_sample_is_synthetic_and_the_page_says_so(page):
    intro = page["md"].split("####")[0]
    assert intro.split("\n", 1)[1].lstrip().startswith("**Synthetic data.**")      # the first words under the title
    assert "No row comes from an SAP system" in _norm(intro) and "all made up" in intro
    doc = sap_demo.__doc__
    assert "Every value is made up" in doc and "Nothing comes from an SAP system" in doc
    names = [r[2] for r in sap_demo.tables()["KNA1"][2]]
    assert all(n.startswith(("Demo Customer", "Other Client Customer")) for n in names)
    mails = [r[5] for r in sap_demo.tables()["ADR6"][2]]
    assert all(m.endswith(".example.invalid") for m in mails)


# ------------------------------------------------------------------ the name rules on their own ---------------------

def test_the_name_rules_alone_find_no_key_and_no_relationship(page, names):
    assert names.keys == {} and names.relationships == [] and len(names.keyless) == 17
    has(page, "> " + names.summary().splitlines()[0])
    assert names.summary().splitlines()[0] == "17 tables, 0 with keys, 0 relationships"
    cols = {c.name.lower() for c in sap_demo.sqlite()[0].tables["sap_vbak"].columns}
    assert "vbak_id" not in cols and "id" not in cols


# ------------------------------------------------------------------ the plan with the pack --------------------------

def test_the_keys_and_relationships_of_the_plan_are_the_pack_s(page, tools):
    p = tools["plan"]
    lines = p["summary"].splitlines()
    has(page, "> " + lines[0], "> " + lines[1], "> " + lines[3])
    assert lines[0] == "17 tables, 17 with keys, 24 relationships" and "recognised by the sap pack" in lines[3]
    assert len(p["keys"]) == 17 and p["keyless"] == [] and p["ambiguous"] == []
    for t, k in p["keys"].items():
        assert k["rule"] == PACK
        has(page, f"| `{t}` | {' + '.join(f'`{c}`' for c in k['columns'])} | {k['rule']} |")
        assert k["columns"][0] in ("MANDT", "CLIENT")                     # "MANDT is in every key"; the address tables say CLIENT
    assert sorted(t for t, k in p["keys"].items() if k["columns"][0] == "CLIENT") == ["sap_adr6", "sap_adrc"]
    assert len(p["relationships"]) == 24
    for r in p["relationships"]:
        assert r["rule"] == PACK and r["source_cols"][0] == "MANDT" and r["target_cols"][0] == "MANDT"
        has(page, f"| `{r['source']}.{'+'.join(r['source_cols'])}` | `{r['target']}.{'+'.join(r['target_cols'])}` | {r['rule']} |")
    has(page, f"The {len(p['relationships'])} relationships, each with the rule `{PACK}`")
    assert PACK not in RULES                                              # a pack line is not one of the general K and R rules


def test_vbeln_and_posnr_as_the_page_explains_them(page, tools):
    keys = {t: k["columns"] for t, k in tools["plan"]["keys"].items()}
    # the same column name is the key of three kinds of document
    assert keys["sap_vbak"] == keys["sap_likp"] == keys["sap_vbrk"] == ["MANDT", "VBELN"]
    assert keys["sap_vbap"] == keys["sap_lips"] == keys["sap_vbrp"] == ["MANDT", "VBELN", "POSNR"]
    assert keys["sap_vbep"] == ["MANDT", "VBELN", "POSNR", "ETENR"]
    levels = {t["table"]: (t["level"], t["en"]) for t in tools["pack"]["tables"]}
    assert levels["sap_vbak"] == ("header", "Sales document, header") and levels["sap_likp"] == ("header", "Delivery, header")
    assert levels["sap_vbrk"] == ("header", "Billing document, header")
    rels = {_rel(r): r for r in tools["plan"]["relationships"]}
    assert ("sap_lips", ("MANDT", "VBELN"), "sap_likp") in rels           # on a delivery item VBELN is the delivery's number
    ref = rels[("sap_lips", ("MANDT", "VGBEL", "VGPOS"), "sap_vbap")]
    assert ("sap_vbrp", ("MANDT", "AUBEL", "AUPOS"), "sap_vbap") in rels
    has(page, "> " + ref["note"])


def test_what_the_pack_draft_says_it_recognises_and_what_it_holds_back(page, tools):
    d, p, v = tools["pack"], tools["plan"], tools["check"]
    has(page, "> " + d["summary"], "> " + d["status"])
    assert d["summary"].startswith("17 SAP table(s) recognised, 34 pack relationship(s) apply, 6 listed but not applied, 27 pack table(s) missing")
    assert len(d["tables"]) == 17 and len(d["relationships"]) == 34 and len(d["not_applied"]) == 6 and len(d["missing_tables"]) == 27
    ext = p["extended_relationships"]
    assert len(d["relationships"]) == len(p["relationships"]) + len(ext) and len(ext) == 10
    has(page, f"The {len(d['relationships'])} are the {len(p['relationships'])} above and {len(ext)} that hold only for some rows")
    assert all(r["rule"] == PACK for r in ext)
    valid_on = [r for r in ext if r["kind"] == "valid_on"]
    mail = [r for r in ext if r["source"] == "sap_adr6"]
    flow = [r for r in ext if r["source"] == "sap_vbfa"]
    assert (len(valid_on), len(mail), len(flow)) == (3, 1, 6) and len(valid_on) + len(mail) + len(flow) == len(ext)
    assert all(r["source_cols"][-1] == "ADRNR" and r["target"] == "sap_adrc" for r in valid_on)
    has(page, f"{WORDS[3]} from a table's address number", f"{WORDS[1]} from an e-mail address", f"{WORDS[6]} from the document flow `sap_vbfa`")
    assert {r["source"] for r in d["not_applied"]} == {"sap_vbpa"}
    has(page, f"The {len(d['not_applied'])} that are listed and not applied are all from `sap_vbpa`",
        f"marks each of the {len(d['not_applied'])} as conditional")
    for r in d["not_applied"]:                                            # the draft's own words, not quoted: docs_lint's word list
        assert r["why"].startswith("conditional: ") and r["why"].endswith("Listed, not applied; confirm it if your rows are of that kind.")
    assert d["not_applied"][0]["target"] == "sap_vbak" and "only rows of sales documents find a VBAK row" in d["not_applied"][0]["why"]
    assert not {_rel(r) for r in d["not_applied"]} & {_rel(r) for r in p["relationships"] + ext}      # "leaves it out of the plan"
    assert f"{len(p['relationships'])} in the plan, {len(ext)} the SAP pack lists with a condition" in v["summary"]
    assert "not verified against data" in d["status"] and d["missing_columns"] == [] and d["client_dropped"] == []


# ------------------------------------------------------------------ what the pack does not recognise ----------------

def test_a_table_of_one_s_own_gets_no_key_and_its_links_by_rule_r3(page, ztable, tools):
    lines = ztable.summary().splitlines()
    has(page, "> " + lines[0], "> " + lines[2])
    assert lines[0] == "18 tables, 17 with keys, 27 relationships" and lines[2].endswith(": " + ZTABLE)
    assert ztable.keyless == [ZTABLE] and ZTABLE not in ztable.keys
    mine = [r for r in ztable.relationships if ZTABLE in (r.source, r.target)]
    assert [(r.target, r.rule) for r in mine] == [("sap_vbak", "R3"), ("sap_likp", "R3"), ("sap_vbrk", "R3")]
    for r in mine:
        has(page, f"| `{r.source}.{'+'.join(r.source_cols)}` | `{r.target}.{'+'.join(r.target_cols)}` | {r.rule} |")
    assert len(ztable.relationships) == len(tools["plan"]["relationships"]) + len(mine)
    assert all(r.rule == PACK for r in ztable.relationships if r not in mine)      # the pack's lines stay the pack's
    assert RULES["R3"] == "all of B's composite key columns appear in A" and RULES["K3"].startswith("nothing")
    from fabric_backend import sap_pack
    d = sap_pack.draft(ztable, source_name="sap")
    assert ZTABLE not in {t["table"] for t in d["tables"]} and len(d["tables"]) == 17      # "the pack knows none of them"


def test_a_column_whose_table_has_not_landed_is_reported_unlinked(page, tools):
    for answer in (tools["plan"], tools["check"]):
        assert answer["coverage"]["unlinked_first"] == ["sap_knvk.LIFNR"] and answer["coverage"]["unlinked_reference_columns"] == 1
    linked = {(r["source"], c) for r in tools["plan"]["relationships"] + tools["plan"]["extended_relationships"] for c in r["source_cols"]}
    assert ("sap_knvk", "LIFNR") not in linked
    assert "LFA1" in tools["pack"]["missing_tables"] and "LFA1" not in sap_demo.tables()
    has(page, f"`LFA1` is one of the {len(tools['pack']['missing_tables'])} tables the draft lists as missing")


# ------------------------------------------------------------------ the check --------------------------------------

def test_the_check_counts(page, tools):
    v, full = tools["check"], tools["full"]
    has(page, "> " + v["summary"], "> " + v["note"])
    t = v["totals"]
    assert t["keys"] == {"checked": 17, "passed": 17, "failed": 0}
    assert t["relationships"] == {"checked": 34, "passed": 32, "failed": 1, "not_counted": 1}
    assert v["time_budget"]["counted"] == t["keys"]["checked"] + t["relationships"]["checked"] and not v["time_budget"]["ran_out"]
    has(page, f"{v['time_budget']['counted']} counts")
    keys, rels = full["keys"], full["relationships"]
    assert len(keys) == 17 and len(rels) == 34
    rows = {sap_demo.PREFIX + n.lower(): len(r) for n, (_c, _k, r) in sap_demo.tables().items()}
    for k in keys:                                                        # "as many distinct values as its table has rows and no NULL"
        assert k["rows"] == k["distinct"] == rows[k["table"]] and k["nulls"] == 0, k["table"]
    in_plan = {_rel(r) for r in tools["plan"]["relationships"]}
    shown = [r for r in rels if _rel(r) not in in_plan or r["orphans"]]
    assert len(shown) == 11 and shown[0]["orphans"] == 1                  # "the first line is the one that fails"
    for r in shown:
        has(page, f"| `{r['source']}.{'+'.join(r['columns'])}` → `{r['target']}` | {r['rows_with_value']} | {r['orphans']} |")
    rest = [r for r in rels if r not in shown]
    assert all(_rel(r) in in_plan and r["orphans"] == 0 and r["rows_with_value"] > 0 for r in rest)
    has(page, f"The other {len(rest)} relationships of the plan have no orphan")


def test_the_one_that_fails_and_the_one_with_no_rows(page, tools):
    failing, empty = tools["check"]["attention"]["relationships"]
    assert _rel(failing) == ("sap_vbap", ("MANDT", "VBELN"), "sap_vbak") and (failing["rows_with_value"], failing["orphans"]) == (6, 1)
    has(page, "> " + failing["verdict"])
    # recounted from the rows: the item of an order that does not exist
    t = sap_demo.tables()
    orders = {(r[0], r[1]) for r in t["VBAK"][2]}
    orphans = [r for r in t["VBAP"][2] if (r[0], r[1]) not in orders]
    assert [(r[0], r[1]) for r in orphans] == [("100", "0000000009")] and len(t["VBAP"][2]) == failing["rows_with_value"]
    has(page, "one item of order `0000000009`")
    assert sap_demo.EXPECTED["review"] == {("VBAP", "VBAK"): "the planted item of order 0000000009"}
    assert _rel(empty) == ("sap_vbfa", ("MANDT", "VBELN"), "sap_vbak") and empty["rows_with_value"] == 0
    assert empty["verdict"] == "no rows with a value: nothing to check"
    assert sap_demo.EXPECTED["no_evidence"] == [("VBFA", "VBAK")]
    ev = tools["check"]["evidence"]
    assert ev["counted, does not hold"] == ["rel:sap_vbap.MANDT+VBELN>sap_vbak"]
    assert ev["not counted: no rows with a value"] == ["rel:sap_vbfa.MANDT+VBELN>sap_vbak"]
    # the same order number in two clients does not break the key
    vbak = next(k for k in tools["full"]["keys"] if k["table"] == "sap_vbak")
    assert vbak["rows"] == vbak["distinct"] == 3 and len({r[1] for r in t["VBAK"][2]}) == 2


# ------------------------------------------------------------------ the client and the total -----------------------

def test_the_client_in_every_join(page, tools, sums):
    has(page, "> " + _trap(tools, "MANDT in every join"))
    with_client, without = sums[0], sums[1]
    t = sap_demo.tables()
    heads, items = t["VBAK"][2], t["VBAP"][2]
    assert with_client == sum(1 for h in heads for i in items if (i[0], i[1]) == (h[0], h[1])) == 5
    assert without == sum(1 for h in heads for i in items if i[1] == h[1]) == 9
    has(page, f"the three orders meet {with_client} item rows", f"the same query returns {without} rows")
    blocks = re.findall(r"```sql\n(.*?)```", page["md"], flags=re.S)
    assert "i.MANDT = h.MANDT" in blocks[0] and "MANDT" not in blocks[1]


def test_the_total_that_would_double(page, tools, sums):
    f = tools["check"]["attention"]["amount_levels"][0]
    assert (f["header"], f["line"], f["amount_columns"], f["rule"]) == ("sap_vbak", "sap_vbap", ["NETWR"], PACK)
    assert sap_demo.EXPECTED["header_amount"] == ("VBAK", "VBAP", "NETWR")
    per = f["rows_per_header"]
    has(page, f"{per['avg_lines']} `sap_vbap` rows for each `sap_vbak` row on average, between {per['min_lines']} and {per['max_lines']}",
        "> " + f["do_instead"], "> " + _trap(tools, "Header amounts and item amounts are different levels"))
    once, joined = sums[2], sums[3]
    # the two sums, recomputed from the rows
    t = sap_demo.tables()
    heads, items = t["VBAK"][2], t["VBAP"][2]
    assert once == sum(h[6] for h in heads) == 750.0
    assert joined == sum(h[6] for h in heads for i in items if (i[0], i[1]) == (h[0], h[1])) == 1950.0
    has(page, f"the net value of the three orders is {once:.2f}", f"the same column gives {joined:.2f}, which is {round(joined / once, 1)} times as much")
    first = next(h for h in heads if (h[0], h[1]) == ("100", "0000000001"))
    assert sum(1 for i in items if (i[0], i[1]) == (first[0], first[1])) == 3 == per["max_lines"]
    has(page, f"its {first[6]:.2f} is counted three times")
    no_client = sum(h[6] for h in heads for i in items if i[1] == h[1])
    assert tools["execute"]("SELECT SUM(h.NETWR) AS n FROM sap.sap_vbak AS h JOIN sap.sap_vbap AS i ON i.VBELN = h.VBELN")[0]["n"] == no_client
    has(page, f"Without `MANDT` in the join the sum is {no_client:.2f}")
    item_sum = sum(i[4] for i in items)
    orphan = sum(i[4] for i in items if (i[0], i[1]) not in {(h[0], h[1]) for h in heads})
    assert tools["execute"]("SELECT SUM(NETWR) AS n FROM sap.sap_vbap")[0]["n"] == item_sum and item_sum - orphan == once
    has(page, f"summed on the item table is {item_sum:.2f}, not {once:.2f}", f"the {orphan:.2f} of the item whose order does not exist")
    assert {r[t["VBAK"][0].index("WAERK")] for r in heads} == {"EUR"} == {r[t["VBAP"][0].index("WAERK")] for r in items}   # "one currency"
    assert tools["check"]["totals"]["amount_levels"]["failed"] >= 1


# ------------------------------------------------------------------ nothing else on the page ------------------------

def _quoted(tools, names, ztable) -> list[str]:
    """Every answer the page quotes word for word (a line starting with '> ')."""
    p, d, v = tools["plan"], tools["pack"], tools["check"]
    ref = next(r for r in p["relationships"] if _rel(r) == ("sap_lips", ("MANDT", "VGBEL", "VGPOS"), "sap_vbap"))
    lines, z = p["summary"].splitlines(), ztable.summary().splitlines()
    return [names.summary().splitlines()[0], lines[0], lines[1], lines[3], ref["note"], d["summary"], d["status"],
            z[0], z[2], v["summary"], v["note"], v["attention"]["relationships"][0]["verdict"],
            _trap(tools, "MANDT in every join"), _trap(tools, "Header amounts and item amounts are different levels"),
            v["attention"]["amount_levels"][0]["do_instead"]]


def test_every_quoted_line_is_an_answer_of_the_engine(page, tools, names, ztable):
    quoted = {_norm(q) for q in _quoted(tools, names, ztable)}
    blocks = re.findall(r"(?m)^> (.+(?:\n> .+)*)", page["md"])
    assert len(blocks) == len(quoted)
    for b in blocks:
        assert _norm(b.replace("\n> ", " ")) in quoted, b


def test_no_number_on_the_page_that_the_engine_did_not_give(page, tools, sums):
    """Outside the quoted answers, code and links, every figure on the page is one of the engine's."""
    p, d, v, full = tools["plan"], tools["pack"], tools["check"], tools["full"]
    t = sap_demo.tables()
    shown = [r for r in full["relationships"] if _rel(r) not in {_rel(x) for x in p["relationships"]} or r["orphans"]]
    per = v["attention"]["amount_levels"][0]["rows_per_header"]
    heads, items = t["VBAK"][2], t["VBAP"][2]
    once, joined = sums[2], sums[3]
    allowed = {str(x) for x in (
        *(len(r) for _c, _k, r in t.values()), sum(len(c) for c, _k, _r in t.values()), sum(len(r) for _c, _k, r in t.values()),
        len(p["relationships"]), len(p["extended_relationships"]), len(d["relationships"]), len(d["not_applied"]),
        len(d["missing_tables"]), v["time_budget"]["counted"],
        *(r[f] for r in shown for f in ("rows_with_value", "orphans")), len(full["relationships"]) - len(shown),
        sums[0], sums[1], per["avg_lines"], per["min_lines"], per["max_lines"], round(joined / once, 1))}
    allowed |= {f"{x:.2f}" for x in (once, joined, heads[0][6], sum(h[6] for h in heads for i in items if i[1] == h[1]),
                                     sum(i[4] for i in items), sum(i[4] for i in items) - once)}
    text = page["md"]
    text = re.sub(r"(?m)^> .*$", " ", text)                                # the quoted answers (checked above)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)                    # the SQL (run above) and the code to run it yourself
    text = re.sub(r"`[^`\n]*`", " ", text)                                # names and values
    text = re.sub(r"\]\([^)]*\)", "] ", text)                              # link targets
    text = re.sub(r"\b[KR][0-9]\b", " ", text)                             # rule ids
    figures = re.findall(r"(?<![A-Za-z])\d+(?:[.,]\d+)*", text)
    assert figures
    assert [f for f in figures if f not in allowed] == []


def test_nothing_left_the_machine(tools):
    assert tools["reached"] == []


def test_the_page_says_how_the_numbers_were_made_and_what_was_not_run(page):
    how = _norm(_sections(page["md"])["How the numbers on this page were made"])
    assert "`fabric_backend/sap_demo.py`" in how and "SQLite" in how
    assert "not run in Fabric and not on an SAP system" in how
    assert "It does not show that the pack is right about SAP" in how      # the rows are written from the pack
    assert "`tests/test_case2_sap_worked_example.py`" in how
    live = (Path(__file__).resolve().parents[1] / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert "CASE2" in live and PATH in live


def test_what_a_person_decides_has_one_row_per_step(page):
    part = _sections(page["md"])["What a person decides"]
    steps = re.findall(r"(?m)^\| \*\*([^*]+)\*\* \|", part)
    assert steps == ["The name rules on their own", "The plan with the SAP pack", "What the pack does not recognise",
                     "The check against the rows", "The total that would double"]
    for line in re.findall(r"(?m)^\| \*\*.*$", part):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert len(cells) == 3 and all(len(c) > 20 for c in cells[1:]), line
    assert page["md"].count("**What a person decides here.**") == 4


def test_the_page_keeps_the_text_rules(page, client):
    prose = re.sub(r"```.*?```", " ", page["md"], flags=re.S)
    prose = re.sub(r"(?m)^> .*$", " ", prose)                             # the engine's own answers, quoted as they are
    prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", prose)                    # not code, not link targets
    for b in BANNED:
        assert not re.search(b, prose, flags=re.I if b not in (r"\bGA\b", r"\bMIT\b") else 0), b
    assert not re.search(r"\b(?:minutes?|hours?|days?|weeks?) (?:instead|less)\b", prose, flags=re.I)    # no time claims
    html = client.get(PATH).text
    main = html.split("<main", 1)[1].split("</main>", 1)[0] if "<main" in html else html
    assert not re.search(r"<img[^>]*sap", main, flags=re.I)               # no logo and no figure of SAP's on the page
