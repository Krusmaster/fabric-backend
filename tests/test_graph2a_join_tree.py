"""Round GRAPH2a: join_path's tables=[...] (KRUSGRAPH_JOIN_TREE=1), the smallest join tree over three or more tables
(fabric_backend/join_tree.py, docs/INFERENCE.md "More than two tables: the join tree")."""
from __future__ import annotations

import asyncio
import inspect
import itertools
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from fabric_backend import join_tree as jt, mill, paths, sap_demo, server
from fabric_backend.infer import Plan, PlanInputError, Relationship, plan
from fabric_backend.platforms.local import sample_source
from fabric_backend.schema import Column, Schema, Table

ROOT = Path(__file__).resolve().parents[1]
MEASURE = ROOT / "examples" / "graph_map_measure"


@pytest.fixture(autouse=True)
def switch_on(monkeypatch):
    monkeypatch.setenv(jt.ENV, "1")


@pytest.fixture(scope="module")
def shop():
    src = sample_source()
    try:
        return plan(src.schema)
    finally:
        src.close()


@pytest.fixture(scope="module")
def sap():
    s, _ = sap_demo.sqlite()
    return plan(s)


@pytest.fixture(scope="module")
def mill_plan():
    src = mill.source()
    try:
        return plan(src.schema)
    finally:
        src.close()


def _made(tables: dict[str, list[str]], links: list[tuple[str, str, str, str, str]]) -> Plan:
    """An invented plan: {table: columns} (first column the key) and (source, column, target, target column, rule)."""
    s = Schema(schema="dbo")
    for name, cols in tables.items():
        s.tables[name] = Table(name, [Column(c, "int") for c in cols], schema="dbo")
    keys = {name: ([cols[0]], "K0") for name, cols in tables.items()}
    return Plan(s, keys, [Relationship(a, [ac], b, [bc], rule) for a, ac, b, bc, rule in links])


def _links(out: dict) -> set:
    return {(st["from"], st["to"]) if st["direction"] == "many-to-one" else (st["to"], st["from"]) for st in out["edges"]}


# ------------------------------------------------------------------ the worked example (docs) ----------------------

def test_the_worked_example_on_the_shop_has_the_numbers_the_docs_give(shop):
    out = jt.tree(shop, ["customers", "products", "categories"])
    t = out["tree"]
    assert t["algorithm"] == "exact (Dreyfus-Wagner)" and t["cost"] == 5.0 == 4 * 1.25 and t["links"] == 4
    assert t["through"] == ["order_items", "orders"] and t["ties"] == "none: no other tree of the same cost"
    assert "5 tables can lie on a tree no dearer than the approximate one (cost 5)" in t["why"]
    assert _links(out) == {("orders", "customers"), ("order_items", "orders"), ("order_items", "products"),
                           ("products", "categories")}
    assert out["grain"]["table"] == "order_items" and "fan_out" not in out
    assert out["amounts"] == [{"table": "order_items", "columns": ["quantity"], "repeated": False,
                               "why": "no row of it repeats in this join"}]
    # the distances and the split values of the docs' table
    g = jt.Graph(shop, set(), False, [], {})
    d = {t: g.dijkstra({g.index[t]: 0})[0] for t in ("categories", "customers", "products")}
    row = lambda t: [d[t][g.index[x]] / jt.UNIT for x in ("categories", "products", "order_items", "orders",   # noqa: E731
                                                          "customers", "addresses", "audit_log")]
    assert row("categories") == [0, 1.25, 2.5, 3.75, 5, 6.25, 6.25]
    assert row("customers") == [5, 3.75, 2.5, 1.25, 0, 1.25, 1.25]
    split = {x: (d["categories"][g.index[x]] + d["customers"][g.index[x]]) / jt.UNIT for x in g.names}
    assert {x for x, v in split.items() if v == 5} == {"categories", "products", "order_items", "orders", "customers"}
    assert split["addresses"] == split["audit_log"] == 7.5
    assert min(split[x] + d["products"][g.index[x]] / jt.UNIT for x in g.names) == 5
    doc = (ROOT / "docs" / "INFERENCE.md").read_text(encoding="utf-8")
    sec = doc.split("## More than two tables: the join tree", 1)[1].split("\n## ", 1)[0]
    assert "= 5 + 0 = 5 = 4 \\times 1.25" in sec and "| 0 | 1.25 | 2.5 | 3.75 | 5 | 6.25 | 6.25 |" in sec
    assert "| 5 | 3.75 | 2.5 | 1.25 | 0 | 1.25 | 1.25 |" in sec and "5 of the 7 tables" in sec
    assert out["sql"] in sec                                                   # the SQL in the docs is the answer's


def test_the_fan_out_example_of_the_docs(shop):
    out = jt.tree(shop, ["audit_log", "orders", "customers"])
    assert out["tree"]["cost"] == 2.5 and "grain" not in out
    assert [(f["at"], f["branches"]) for f in out["fan_out"]] == [("customers", ["audit_log", "orders"])]
    assert "sum each side to the key of customers first" in out["fan_out"][0]["instead"]
    assert [p["between"] for p in out["paths"] if p.get("fan_out")] == [["audit_log", "orders"]]
    sec = (ROOT / "docs" / "INFERENCE.md").read_text(encoding="utf-8")
    assert "cost $2 \\times 1.25 = 2.5$" in sec


def test_amounts_say_where_rows_repeat(shop):
    out = jt.tree(shop, ["addresses", "orders", "products"])      # no rows read: addresses only through customers
    assert [f["at"] for f in out["fan_out"]] == ["customers"]
    assert out["amounts"][0]["table"] == "order_items" and out["amounts"][0]["repeated"] is True
    assert "once per matching addresses row" in out["amounts"][0]["why"]


def test_the_sql_joins_in_a_valid_order_and_runs_on_the_rows():
    src = sample_source()
    try:
        p = plan(src.schema)
        for tables in (["customers", "products", "categories"], ["audit_log", "orders", "customers"],
                       ["order_items", "customers", "categories"]):
            sql = jt.tree(p, tables, top=None)["sql"]
            seen = {m.group(1) for m in re.finditer(r"AS (t\d+)", sql.split("\nJOIN", 1)[0])}
            for line in sql.splitlines()[2:]:
                alias = re.search(r"AS (t\d+) ON", line).group(1)
                assert set(re.findall(r"(t\d+)\.", line.split(" ON ", 1)[1])) - {alias} <= seen, line
                seen.add(alias)
            rows = src.execute(sql)
            assert rows, tables
    finally:
        src.close()


def test_the_sql_of_the_grain_has_at_most_one_row_per_grain_row():
    src = sample_source()
    try:
        p = plan(src.schema)
        sql = jt.tree(p, ["customers", "products", "categories"], top=None)["sql"]
        n = src.execute("SELECT COUNT(*) AS n FROM [shop].[order_items]")[0]["n"]
        assert 0 < len(src.execute(sql)) <= n
    finally:
        src.close()


# ------------------------------------------------------------------ exact against approximate ----------------------

def _star() -> Plan:
    """Three tables joined to a hub by declared links (cost 1) and to each other by R2 links (cost 1.6667): the
    approximation takes two R2 links (3.3334), the cheapest tree is the star (3)."""
    return _made({"hub": ["hub_id"], "a": ["a_id", "hub_id", "b_id", "c_id"], "b": ["b_id", "hub_id", "c_id"],
                  "c": ["c_id", "hub_id"]},
                 [("a", "hub_id", "hub", "hub_id", "R0"), ("b", "hub_id", "hub", "hub_id", "R0"),
                  ("c", "hub_id", "hub", "hub_id", "R0"),
                  ("a", "b_id", "b", "b_id", "R2"), ("a", "c_id", "c", "c_id", "R2"), ("b", "c_id", "c", "c_id", "R2")])


def test_exact_finds_the_star_the_approximation_misses_inside_its_bound():
    p = _star()
    exact = jt.tree(p, ["a", "b", "c"])
    approx = jt.tree(p, ["a", "b", "c"], method="approximate")
    assert exact["tree"]["algorithm"].startswith("exact") and exact["tree"]["cost"] == 3.0
    assert exact["tree"]["through"] == ["hub"] and [f["at"] for f in exact["fan_out"]] == ["hub"]
    assert approx["tree"]["algorithm"].startswith("approximate") and approx["tree"]["cost"] == 3.3334
    assert approx["tree"]["cost"] <= 2 * (1 - 1 / 3) * exact["tree"]["cost"]
    assert "at most 2(1 - 1/l) times the cheapest tree" in approx["tree"]["bound"]
    assert approx["tree"]["ties"].startswith("not looked for")


def _brute(g: jt.Graph, terms: set[int]) -> int:
    """The cheapest tree by trying every set of edges (small graphs only)."""
    best = jt.INF
    for r in range(len(terms) - 1, len(g.names)):
        for es in itertools.combinations(range(len(g.edges)), r):
            parent: dict = {}

            def find(x, parent=parent):
                while parent.setdefault(x, x) != x:
                    x = parent[x]
                return x
            ok = True
            for e in es:
                a, b = find(g.edges[e]["a"]), find(g.edges[e]["b"])
                if a == b:
                    ok = False
                    break
                parent[a] = b
            if ok and len({find(t) for t in terms}) == 1:
                nodes = {x for e in es for x in (g.edges[e]["a"], g.edges[e]["b"])} or terms
                if terms <= nodes:
                    best = min(best, sum(g.edges[e]["cost"] for e in es))
    return best


@pytest.mark.parametrize("seed", range(12))
def test_dreyfus_wagner_equals_trying_every_tree_and_kmb_stays_inside_its_bound(seed):
    rnd = random.Random(seed)
    n = 7
    names = [f"t{i}" for i in range(n)]
    rules = ["R0", "R1", "R2", "R4"]
    links = []
    for i in range(1, n):                                       # connected: a random spanning tree, then extra links
        j = rnd.randrange(i)
        links.append((names[i], f"r{j}", names[j], "id", rnd.choice(rules)))
    for _ in range(4):
        i, j = rnd.sample(range(n), 2)
        if not any({a, b} == {names[i], names[j]} for a, _, b, _, _ in links):
            links.append((names[i], f"r{j}", names[j], "id", rnd.choice(rules)))
    cols = {t: ["id"] + sorted({c for a, c, _, _, _ in links if a == t}) for t in names}
    p = _made(cols, links)
    g = jt.Graph(p, set(), False, [], {})
    k = rnd.randint(3, 4)
    terms = sorted(g.index[t] for t in rnd.sample(names, k))
    cost, eids = jt.dreyfus_wagner(g, terms)
    assert cost == _brute(g, set(terms)) and sum(g.edges[e]["cost"] for e in eids) == cost
    dists = {t: g.dijkstra({t: 0}) for t in terms}
    approx, _ = jt.kmb(g, terms, dists)
    assert cost <= approx <= 2 * (1 - 1 / k) * cost + 1


def test_more_than_eight_tables_are_approximate_and_say_so():
    sys.path.insert(0, str(MEASURE))
    from measure import synth
    p = plan(synth(300))
    names = sorted(t.name for t in p.schema)
    out = jt.tree(p, random.Random(3).sample(names, 9))
    assert out["tree"]["algorithm"] == "approximate (shortest-path metric closure, minimum spanning tree)"
    assert "more than the exact limit of 8 tables over 300" in out["tree"]["why"]
    with pytest.raises(PlanInputError, match="more than 30; split the question"):
        jt.tree(p, names[:31])


def test_eight_tables_over_synth300_exact_within_a_fixed_time():
    sys.path.insert(0, str(MEASURE))
    from measure import synth
    p = plan(synth(300))
    names = sorted(t.name for t in p.schema)
    t0 = time.perf_counter()
    out = jt.tree(p, random.Random(3).sample(names, 8))
    assert time.perf_counter() - t0 < 60                       # about 3 s on the build machine, ties searched included
    assert out["tree"]["algorithm"] == "exact (Dreyfus-Wagner)" and out["tree"]["cost"] == 17.5
    approx = jt.tree(p, random.Random(3).sample(names, 8), method="approximate")
    assert approx["tree"]["cost"] == 20.0


# ------------------------------------------------------------------ ties ---------------------------------------------

def test_equal_trees_are_found_ordered_by_a_stated_rule_and_stable(mill_plan):
    tables = ["inventory_transactions", "purchase_orders", "production_orders", "items"]
    out = jt.tree(mill_plan, tables)
    assert out["tree"]["cost"] == 3.75 and out["grain"]["table"] == "inventory_transactions"
    assert out["ties"]["line"].startswith("3 trees of cost 3.75 connect these tables")
    assert "no repeated rows, then the words of role, then fewer conditional links, then the links' names" in out["ties"]["line"]
    assert len(out["ties"]["others"]) == 2
    assert "inventory_transactions.item_id = items.item_id" in out["reads"]
    assert json.dumps(jt.tree(mill_plan, list(reversed(tables)))["edges"]) == json.dumps(out["edges"])


def test_a_tie_between_two_trees_prefers_the_one_without_repeated_rows():
    """{a, b, c}: a, b and c all point at h (cost 3, rows repeat at h), and x points at all three (cost 3, grain x).
    By name alone the tree through h would come first; the one with a grain does."""
    p = _made({"a": ["a_id", "h_id"], "b": ["b_id", "h_id"], "c": ["c_id", "h_id"], "h": ["h_id"],
               "x": ["x_id", "a_id", "b_id", "c_id"]},
              [("a", "h_id", "h", "h_id", "R0"), ("b", "h_id", "h", "h_id", "R0"), ("c", "h_id", "h", "h_id", "R0"),
               ("x", "a_id", "a", "a_id", "R0"), ("x", "b_id", "b", "b_id", "R0"), ("x", "c_id", "c", "c_id", "R0")])
    out = jt.tree(p, ["a", "b", "c"])
    assert out["tree"]["cost"] == 3.0 and out["tree"]["through"] == ["x"] and out["grain"]["table"] == "x"
    assert out["ties"]["others"] == ["a.h_id = h.h_id; b.h_id = h.h_id; c.h_id = h.h_id"]


def test_equally_cheap_links_between_two_tables_are_said_and_role_picks(sap):
    out = jt.tree(sap, ["sap_vbrp", "sap_kna1", "sap_mara"])
    assert "sap_vbrk.KUNAG = sap_kna1.KUNNR (sold_to)" in out["reads"]
    assert "sap_vbrk - sap_kna1: also sap_vbrk.MANDT+KUNRG -> sap_kna1" in out["choose"]
    payer = jt.tree(sap, ["sap_vbrp", "sap_kna1", "sap_mara"], role="payer")
    assert "sap_vbrk.KUNRG = sap_kna1.KUNNR (payer)" in payer["reads"] and "choose" not in payer


def test_the_design_case_on_sap(sap):
    out = jt.tree(sap, ["sap_vbap", "sap_vbak", "sap_kna1", "sap_mara"])
    assert out["tree"]["cost"] == 6.0 and out["grain"]["table"] == "sap_vbap" and out["tree"]["through"] == []
    assert re.search(r"\nFROM \S*\[sap_vbap\] AS t0\n", out["sql"]) and out["sql"].count("\nJOIN ") == 3


def test_conditional_links_only_when_the_key_joins_do_not_connect(sap):
    out = jt.tree(sap, ["sap_adrc", "sap_vbak", "sap_mara"])
    assert "conditional links were walked too" in out["tree"]["conditional"]
    assert any(st.get("conditional") for st in out["edges"]) and "BETWEEN" in out["sql"]
    assert "conditional" not in jt.tree(sap, ["sap_vbap", "sap_vbak", "sap_mara"])["tree"]


# ------------------------------------------------------------------ errors ---------------------------------------------

def test_disconnected_tables_are_a_clear_error():
    p = _made({"a": ["a_id"], "b": ["b_id", "a_id"], "island": ["island_id"]}, [("b", "a_id", "a", "a_id", "R1")])
    with pytest.raises(PlanInputError) as e:
        jt.tree(p, ["a", "b", "island"])
    msg = str(e.value)
    assert msg.startswith("tables: no chain of relationships connects {a, b} with {island}")
    assert "join_path(start='a', end='island') suggests the missing link" in msg and "`confirmed`" in msg


def test_unknown_tables_and_too_few_are_errors(shop):
    with pytest.raises(PlanInputError, match="not in the schema: 'nope'"):
        jt.tree(shop, ["orders", "nope", "customers"])
    with pytest.raises(PlanInputError, match="at least two different tables"):
        jt.tree(shop, ["orders", "ORDERS"])


# ------------------------------------------------------------------ the switch ---------------------------------------

def test_two_tables_or_the_switch_off_give_join_paths_answer_unchanged(shop, monkeypatch):
    before = json.dumps(paths.join_path(shop, "orders", "products", compact=True), indent=2)
    assert json.dumps(jt.answer(shop, "orders", "products", None), indent=2) == before
    assert json.dumps(jt.answer(shop, "orders", "products", ["Orders", "products"]), indent=2) == before
    monkeypatch.delenv(jt.ENV)
    assert json.dumps(jt.answer(shop, "orders", "products", ["categories"]), indent=2) == before
    monkeypatch.setenv(jt.ENV, "1")
    assert "tree" in jt.answer(shop, "orders", "products", ["categories"])


def _listing(env: dict) -> str:
    code = ("import asyncio, inspect, json; from fabric_backend import server, mcp_server\n"
            "def dump(m):\n"
            "    out = []\n"
            "    for t in asyncio.run(m.list_tools()):\n"
            "        d = t.model_dump(by_alias=True, exclude_none=True, mode='json')\n"
            "        d['description'] = inspect.cleandoc(d.get('description', ''))\n"
            "        out.append(d)\n"
            "    return out\n"
            "print(json.dumps({'hosted': dump(server.mcp), 'local': dump(mcp_server.mcp)}))")
    full = {**os.environ, "KRUSGRAPH_ADVANCED_TOOLS": "1", **env}
    if jt.ENV not in env:
        full.pop(jt.ENV, None)
    out = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True, cwd=ROOT)
    return out.stdout.strip().splitlines()[-1]


def test_off_the_listing_is_byte_for_byte_as_without_the_round_and_on_it_gains_only_tables():
    off = json.loads(_listing({}))
    on = json.loads(_listing({jt.ENV: "1"}))
    assert [t["name"] for t in off["hosted"]] == [t["name"] for t in on["hosted"]]
    for side in ("hosted", "local"):
        a = {t["name"]: t for t in off[side]}
        b = {t["name"]: t for t in on[side]}
        assert {n for n in a if a[n] != b[n]} == {"join_path"}
        assert "tables" not in a["join_path"]["inputSchema"]["properties"]
        assert list(b["join_path"]["inputSchema"]["properties"]) == list(a["join_path"]["inputSchema"]["properties"]) + ["tables"]
    # the read-only listing with the switch on stays under the cap of tests/test_tool_descriptions.py
    ro = [t for t in on["hosted"] if t.get("annotations", {}).get("readOnlyHint")]
    assert len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False)) <= 86_250
    # off, this process's own server (the switch is read at start, off here) is the same as the subprocess's
    assert "tables" not in inspect.signature(server.join_path).parameters


def test_off_the_hosted_tool_ignores_tables_and_answers_as_before():
    sys.path.insert(0, str(MEASURE))
    import measure
    s, execute, close = measure.load("shop")
    try:
        with measure.offline(s, execute):
            plain = server.join_path(measure.WORKSPACE, measure.SOURCE, "orders", "products", schema=s.schema)
            from mcp import Client
            args = {"workspace": measure.WORKSPACE, "source": measure.SOURCE, "start": "orders", "end": "products",
                    "schema": s.schema, "tables": ["categories"]}

            async def go():
                async with Client(server.mcp) as c:
                    return await c.call_tool("join_path", args)
            r = asyncio.run(go())
            got = " ".join(getattr(part, "text", "") for part in r.content)
    finally:
        close()
    assert got == plain and "tree" not in json.loads(got)


def test_on_the_hosted_tool_answers_the_measured_questions_as_the_key():
    """examples/graph_map_measure/trees.py in a process of its own (it sets KRUSGRAPH_JOIN_TREE=1 before the server
    starts), the questions only: 15 of 16 match the hand-written key, shop-t03 does not (docs/INFERENCE.md says why)."""
    out = subprocess.run([sys.executable, str(MEASURE / "trees.py"), "--print", "--no-synth"], capture_output=True,
                         text=True, check=True, cwd=ROOT, env={**os.environ, "KRUSGRAPH_USAGE_LOG": "0"})
    res = json.loads(out.stdout[out.stdout.index("{"):])
    assert res["questions"] == 16 and res["matches"] == {"tree": 15, "grain": 15, "fan_out": 15}
    assert res["misses"] == ["shop-t03"]
    by = {r["id"]: r for r in res["per_question"]}
    assert by["shop-t03"]["cost"] == 4.5 and "orders.ship_to_id = addresses.address_id" in by["shop-t03"]["reads"]
    saved = json.loads((MEASURE / "results_trees.json").read_text(encoding="utf-8"))
    assert saved["matches"] == res["matches"] and saved["misses"] == res["misses"]
    assert saved["synth300"]["approximate_dearer"] == 10 and saved["synth300"]["of"] == 18
    assert saved["synth300"]["worst_ratio"] == 1.2308
