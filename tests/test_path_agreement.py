"""GRAPH2b, path agreement (fabric_backend/path_agreement.py): two paths between the same two tables, counted on the rows.

Every count runs on SQLite through dialects.sqlite_sql, on the synthetic shop (fabric_backend.seed) or on small invented
tables built here. Nothing calls Fabric."""
import json
import re
import sqlite3
from pathlib import Path

import pytest
import sqlglot
from test_golden import (  # noqa: F401  (the fixture of the golden answers)
    GOLDEN,
    fabric,
)

from fabric_backend import budget, evidence, graphs, seed, semantic_model
from fabric_backend import path_agreement as pa
from fabric_backend.dialects import DATABRICKS, TSQL, sqlite_sql
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table

SHIP_TO = {"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}
DOC = Path(__file__).resolve().parent.parent / "docs" / "INFERENCE.md"


# ------------------------------------------------------------------ helpers ------------------------------------------

def database(schema: str, tables: dict[str, tuple[str, list[tuple]]]):
    """An in-memory SQLite database with `schema` attached and the tables {name: (ddl, rows)}; (Schema, execute)."""
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH DATABASE ':memory:' AS {schema}")
    s = Schema(schema=schema)
    for name, (ddl, rows) in tables.items():
        con.execute(f"CREATE TABLE {schema}.[{name}] ({ddl})")
        if rows:
            con.executemany(f"INSERT INTO {schema}.[{name}] VALUES ({','.join('?' * len(rows[0]))})", rows)
        s.tables[name] = Table(name, [Column(c.split()[0], c.split()[1].lower()) for c in ddl.split(", ")], schema=schema)

    def execute(sql):
        cur = con.execute(sqlite_sql(sql))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    return s, execute


def counting(execute):
    """execute, plus the statements it ran."""
    seen = []

    def run(sql):
        seen.append(sql)
        return execute(sql)
    run.seen = seen
    return run


def shop(change=None):
    """The shop's seven tables, rows from seed.rows(); `change(rows)` edits them first."""
    rows = {k: [tuple(v.isoformat() if hasattr(v, "isoformat") else v for v in r) for r in vs] for k, vs in seed.rows().items()}
    if change:
        change(rows)
    return database("shop", {n: (ddl, rows[n]) for n, ddl in seed.SCHEMAS.items()})


def link(source, cols, target, tcols):
    return {"source": source, "source_cols": cols, "target": target, "target_cols": tcols}


def dates_case(n=1000, differ=0, null_second=0, links=("order_date_id", "ship_date_id")):
    """A fact `sales` with `links` to `dates`; the first `differ` rows get another date on the second link, the next
    `null_second` rows none."""
    rows = []
    for i in range(n):
        d = i % 50 + 1
        other = d if i >= differ else d % 50 + 1
        vals = [d] + [other if j == 1 else d for j in range(1, len(links))]
        if differ <= i < differ + null_second:
            vals[1] = None
        rows.append((i + 1, *vals, 1.0))
    s, execute = database("x", {"dates": ("date_id int, label varchar", [(d, f"d{d}") for d in range(1, 51)]),
                                "sales": ("sale_id int, " + ", ".join(f"{c} int" for c in links) + ", amount decimal", rows)})
    p = plan(s, keys={"dates": ["date_id"], "sales": ["sale_id"]}, confirmed=[link("sales", [c], "dates", ["date_id"]) for c in links])
    return p, execute


def counted(p, execute, **kw):
    v = evidence.validate(p, execute, max_items=200)
    return v, pa.check(p, execute, v, **kw)


# ------------------------------------------------------------------ 1. the shop -------------------------------------

def test_shop_one_pair_sixty_of_sixty_the_same_customer():
    s, execute = shop()
    p = plan(s, confirmed=[SHIP_TO])
    v, out = counted(p, execute)
    [e] = out["pairs"]
    assert e["id"] == "pair:orders>customers:customer_id|ship_to_id>addresses.customer_id"
    assert (e["rows"], e["compared"], e["same"], e["only_first"], e["only_second"]) == (60, 60, 60, 0, 0)
    assert (e["outcome"], e["few_rows"], e["agreement"]) == ("same", True, 1.0)
    assert out["summary"] == "1 pair of paths counted: 1 same, 0 mostly same, 0 differs; 0 not counted"
    # the inactive link is the one the active set (analyze_schema, the model) leaves inactive
    left = {f"{x['source']}.{'+'.join(x['columns'])} -> {x['target']}" for x in graphs.analyze(p, v)["inactive_relationships"]}
    assert e["inactive"] == ["addresses.customer_id -> customers"] and set(e["inactive"]) <= left
    assert "confirmed=[{source: addresses, source_cols: [customer_id], target: customers}]" in e["next"]


def test_the_confirmed_in_next_makes_the_long_path_active():
    s, execute = shop()
    p = plan(s, execute=execute)                                    # R5 finds orders.ship_to_id -> addresses on the rows
    _, out = counted(p, execute)
    [e] = out["pairs"]
    assert e["inactive"] == ["orders.ship_to_id -> addresses"]
    said = re.search(r"confirmed=\[(.*)\]; ", e["next"]).group(1)
    confirmed = [link(a, [c], b, [{"addresses": "address_id", "customers": "customer_id"}[b]])
                 for a, c, b in re.findall(r"\{source: (\w+), source_cols: \[(\w+)\], target: (\w+)\}", said)]
    assert len(confirmed) == 2
    p = plan(s, confirmed=confirmed, execute=execute)
    v = evidence.validate(p, execute, max_items=200)
    active = {f"{x['source']}.{'+'.join(x['columns'])} -> {x['target']}" for x in graphs.analyze(p, v)["active_relationships"]}
    assert {"orders.ship_to_id -> addresses", "addresses.customer_id -> customers"} <= active
    assert "orders.customer_id -> customers" not in active


# ------------------------------------------------------------------ 2.-4. outcomes -----------------------------------

def test_a_planted_role_differs_and_is_named_ship_to():
    def plant(rows):
        addr = {a[0]: a[1] for a in rows["addresses"]}
        other = {c: next(a for a, cc in addr.items() if cc != c) for c in set(addr.values())}
        rows["orders"] = [(o[0], o[1], o[2], other[o[1]]) if i < 12 else o for i, o in enumerate(rows["orders"])]
    s, execute = shop(plant)
    _, out = counted(plan(s, confirmed=[SHIP_TO]), execute)
    [e] = out["pairs"]
    assert (e["compared"], e["same"], e["differs"], e["outcome"], e["role"]) == (60, 48, 12, "differs", "ship_to")
    assert "few_rows" not in e


@pytest.mark.parametrize("differ, outcome", [(3, "mostly_same"), (10, "mostly_same"), (11, "differs")])
def test_the_threshold_of_mostly_same_on_both_sides(differ, outcome):
    p, execute = dates_case(1000, differ)
    _, out = counted(p, execute)
    [e] = out["pairs"]
    assert (e["compared"], e["differs"], e["outcome"]) == (1000, differ, outcome)
    assert e["agreement"] == round((1000 - differ) / 1000, 4)
    assert ("role" in e) == (outcome == "differs")
    if outcome == "differs":
        assert e["role"] in ("order_date", "ship_date")


def test_empty_values_are_coverage_not_comparison():
    p, execute = dates_case(400, differ=0, null_second=7)
    _, out = counted(p, execute)
    [e] = out["pairs"]
    assert (e["compared"], e["same"], e["only_first"], e["only_second"], e["outcome"]) == (393, 393, 7, 0, "same")
    assert "few_rows" not in e
    p, execute = dates_case(20, differ=0, null_second=20)
    _, out = counted(p, execute)
    [e] = out["pairs"]
    assert (e["compared"], e["outcome"]) == (0, "not_comparable") and "agreement" not in e


# ------------------------------------------------------------------ 5.-7. shapes -------------------------------------

def test_parallel_links_need_no_join_and_three_pairs_take_one_statement():
    p, execute = dates_case(100, links=("order_date_id", "ship_date_id", "due_date_id"))
    v = evidence.validate(p, execute, max_items=200)
    run = counting(execute)
    out = pa.check(p, run, v)
    assert len(out["pairs"]) == 3 and len(run.seen) == 1
    assert "JOIN" not in run.seen[0] and all(e["sql"] == run.seen[0] for e in out["pairs"])
    [single] = [pa.sql("x", x, TSQL) for x in pa.pairs(p)[:1]]
    assert "JOIN" not in single


def test_a_composite_key_compares_every_column():
    rows = [(1, 100, "A", "A"), (1, 101, "B", "C"), (2, 102, "A", "A")]
    s, execute = database("sap", {"KNA1": ("MANDT varchar, KUNNR varchar, NAME1 varchar", [(1, "A", "n"), (1, "B", "n"), (1, "C", "n"), (2, "A", "n")]),
                                  "VBAK": ("MANDT varchar, VBELN int, KUNNR varchar, KUNRG varchar", rows)})
    p = plan(s, keys={"KNA1": ["MANDT", "KUNNR"], "VBAK": ["MANDT", "VBELN"]},
             confirmed=[link("VBAK", ["MANDT", "KUNNR"], "KNA1", ["MANDT", "KUNNR"]),
                        link("VBAK", ["MANDT", "KUNRG"], "KNA1", ["MANDT", "KUNNR"])])
    _, out = counted(p, execute)
    [e] = out["pairs"]
    assert "s.[MANDT] = s.[MANDT]" in e["sql"] and "s.[KUNNR] = s.[KUNRG]" in e["sql"]
    assert (e["compared"], e["same"], e["outcome"]) == (3, 2, "differs")


def _shape_plan(links, extra=()):
    tables = {}
    for src, col, tgt in links:
        tables.setdefault(src, {"pk"}).add(col)
        tables.setdefault(tgt, {"pk"})
    for t in extra:
        tables.setdefault(t, {"pk"})
    s = Schema(schema="g")
    for name, cols in tables.items():
        s.tables[name] = Table(name, [Column(c, "int") for c in sorted(cols)], schema="g")
    return plan(s, keys={t: ["pk"] for t in tables}, confirmed=[link(a, [c], b, ["pk"]) for a, c, b in links])


def test_shapes_one_against_three_and_two_against_two_take_two_joins():
    p = _shape_plan([("ta", "l1", "tb"), ("tb", "l2", "tc"), ("tc", "l3", "td"), ("ta", "l4", "td")])
    [x] = pa.pairs(p)
    assert (len(x.first), len(x.second)) == (1, 3) and pa.sql("g", x).count("LEFT JOIN") == 2
    p = _shape_plan([("ta", "l1", "tb"), ("tb", "l2", "td"), ("ta", "l3", "tc"), ("tc", "l4", "td")])
    [x] = pa.pairs(p)
    assert (len(x.first), len(x.second)) == (2, 2) and pa.sql("g", x).count("LEFT JOIN") == 2


def test_five_tables_and_a_self_reference_give_no_pair():
    p = _shape_plan([("ta", "l1", "tb"), ("tb", "l2", "te"), ("ta", "l3", "tc"), ("tc", "l4", "td"), ("td", "l5", "te")])
    assert pa.pairs(p) == []
    p = _shape_plan([("ta", "l1", "ta"), ("ta", "l2", "tb")])
    assert pa.pairs(p) == []


# ------------------------------------------------------------------ 8.-9. blocks, budget ------------------------------

def test_an_inner_key_that_is_not_unique_blocks_the_pair_without_a_query():
    def dup(rows):
        rows["addresses"].append(rows["addresses"][0])
    s, execute = shop(dup)
    p = plan(s, confirmed=[SHIP_TO])
    v = evidence.validate(p, execute, max_items=200)
    run = counting(execute)
    out = pa.check(p, run, v)
    assert out["pairs"] == [] and run.seen == []
    [nc] = out["not_counted"]
    assert nc["evidence"].startswith("not counted: the key of addresses was not counted unique in this call")


def test_end_columns_of_different_kinds_are_not_compared():
    s, execute = database("x", {"dates": ("date_id int, label varchar", [(1, "a")]),
                                "sales": ("sale_id int, a_date int, b_date varchar", [(1, 1, "1")])})
    p = plan(s, keys={"dates": ["date_id"], "sales": ["sale_id"]},
             confirmed=[link("sales", ["a_date"], "dates", ["date_id"]), link("sales", ["b_date"], "dates", ["date_id"])])
    v = evidence.validate(p, execute, max_items=200)
    run = counting(execute)
    out = pa.check(p, run, v)
    assert run.seen == [] and out["not_counted"][0]["evidence"] == "not counted: the two end columns have different types"


def _many_sources(k):
    """k fact tables, each with two links to `dates`: k pairs, one statement each."""
    tables = {"dates": ("date_id int", [(1,)])}
    for i in range(k):
        tables[f"f{i}"] = ("fid int, d1 int, d2 int", [(1, 1, 1)])
    s, execute = database("x", tables)
    p = plan(s, keys={t: (["date_id"] if t == "dates" else ["fid"]) for t in tables},
             confirmed=[link(f"f{i}", [c], "dates", ["date_id"]) for i in range(k) for c in ("d1", "d2")])
    return p, execute


def test_the_time_budget_stops_before_the_next_statement():
    p, execute = _many_sources(3)
    v = evidence.validate(p, execute, max_items=200)
    now = [0.0]

    def run(sql):
        now[0] = 100.0                                          # the first statement uses up the call
        return execute(sql)
    with budget.call(10, clock=lambda: now[0]):
        out = pa.check(p, run, v)
    assert len(out["pairs"]) == 1
    assert [x["evidence"] for x in out["not_counted"]] == [budget.NOT_CHECKED] * 2


def test_three_failures_in_a_row_stop_the_rest():
    p, execute = _many_sources(5)
    v = evidence.validate(p, execute, max_items=200)
    calls = []

    def broken(sql):
        calls.append(sql)
        raise RuntimeError("endpoint gone")
    out = pa.check(p, broken, v)
    assert len(calls) == 3 and out["pairs"] == []
    said = [x["evidence"] for x in out["not_counted"]]
    assert said[:3] == ["not counted: the counting query failed (RuntimeError: endpoint gone)"] * 3
    assert said[3:] == ["not counted: 3 counting queries in a row failed (RuntimeError); the rest was not tried"] * 2


def test_the_cap_of_twenty_pairs_and_max_items():
    p, execute = _many_sources(25)
    _, out = counted(p, execute)
    assert len(out["pairs"]) == 20 and len(out["not_counted"]) == 5
    assert {x["evidence"] for x in out["not_counted"]} == {pa.BEYOND_LIMIT}
    assert out["limits"] == {"pairs_found": 25, "max_pairs": 20, "max_hops": 3, "max_tables": 4}
    _, out = counted(p, execute, limit=4)
    assert len(out["pairs"]) == 4 and out["limits"]["max_pairs"] == 4


# ------------------------------------------------------------------ 10.-12. SQL, order, no values ---------------------

def test_every_statement_parses_as_tsql_and_spark_sql():
    shapes = [_shape_plan([("ta", "l1", "tb"), ("tb", "l2", "tc"), ("tc", "l3", "td"), ("ta", "l4", "td")]),
              _shape_plan([("ta", "l1", "tb"), ("tb", "l2", "td"), ("ta", "l3", "tc"), ("tc", "l4", "td")]),
              plan(shop()[0], confirmed=[SHIP_TO]), dates_case(10, links=("a_id", "b_id", "c_id"))[0]]
    n = 0
    for p in shapes:
        for x in pa.pairs(p):
            for dialect, read in ((TSQL, "tsql"), (DATABRICKS, "spark")):
                sqlglot.parse_one(pa.sql(p.schema.schema, x, dialect), read=read)
                n += 1
        par = [x for x in pa.pairs(p) if x.parallel]
        if len(par) > 1:
            for dialect, read in ((TSQL, "tsql"), (DATABRICKS, "spark")):
                sqlglot.parse_one(pa.combined_sql(p.schema.schema, par[0].source, par, dialect), read=read)
    assert n >= 10
    spark = pa.sql("shop", pa.pairs(plan(shop()[0], confirmed=[SHIP_TO]))[0], DATABRICKS)
    assert spark.startswith("SELECT COUNT(*) AS rows_read") and "`shop`.`orders` AS s" in spark


def test_the_same_plan_gives_the_same_pairs_and_synth_300_gives_80():
    from test_compact_outputs import synth
    p = plan(synth(300))
    inactive = pa.inactive_keys(p, None)
    first, second = pa.pairs(p, inactive), pa.pairs(p, inactive)
    assert [x.id for x in first] == [x.id for x in second] and len(first) == 80
    assert all(any(r.key in inactive for r in x.links()) for x in first)


def test_no_row_value_in_the_answer_or_the_sql():
    s, execute = shop()
    _, out = counted(plan(s, confirmed=[SHIP_TO]), execute)
    text = json.dumps(out)
    for _, name, *_ in seed.CUSTOMERS:
        assert str(name) not in text
    for city in [c for cs in seed.CITIES.values() for c in cs]:
        assert city not in text
    for e in out["pairs"]:
        assert set(re.findall(r"\b\d+\b", e["sql"])) <= {"0", "1"}


# ------------------------------------------------------------------ 13.-14. switch, model text -----------------------

def test_without_path_agreement_the_model_and_the_analysis_are_unchanged_and_with_it_only_the_words():
    s, execute = shop()
    p = plan(s, confirmed=[SHIP_TO])
    v = evidence.validate(p, execute, max_items=200)
    before_analysis = graphs.analyze(p, v)
    before_model = semantic_model.draft(p, {"item_name": "shop", "item_kind": "Lakehouse", "schema": "shop"}, validation=v)
    with_pa = {**v, "path_agreement": pa.check(p, execute, v)}
    after_analysis = graphs.analyze(p, with_pa)
    after_model = semantic_model.draft(p, {"item_name": "shop", "item_kind": "Lakehouse", "schema": "shop"}, validation=with_pa)
    names = lambda xs: [(x["source"], x["columns"], x["target"]) for x in xs]
    assert names(after_analysis["active_relationships"]) == names(before_analysis["active_relationships"])
    assert names(after_analysis["inactive_relationships"]) == names(before_analysis["inactive_relationships"])
    [why] = [x["why"] for x in after_analysis["inactive_relationships"] if x["source"] == "addresses"]
    assert why.endswith("; path agreement: the same customers row as orders.customer_id -> customers on 60 of 60 rows "
                        "with a value on both (fewer than 300 rows compared)")
    [cycle] = [c for c in after_analysis["ambiguity"]["cycles"] if "path_agreement" in c]
    assert cycle["path_agreement"] == {"outcome": "same", "agreement": 1.0, "compared": 60}
    assert after_model["summary"]["relationships_active"] == before_model["summary"]["relationships_active"]
    [inactive] = [x for x in after_model["summary"]["inactive"] if x["source"] == "addresses"]
    assert inactive["agreement"]["outcome"] == "same" and "path agreement: the same customers row" in inactive["why"]
    assert "is a shortcut" in after_model["parts"]["README.generated.md"]
    assert "path agreement" not in json.dumps(before_model) and "path_agreement" not in json.dumps(before_analysis)


def test_the_summary_form_keeps_what_needs_attention_and_next_steps_point_at_the_model():
    def plant(rows):
        addr = {a[0]: a[1] for a in rows["addresses"]}
        other = {c: next(a for a, cc in addr.items() if cc != c) for c in set(addr.values())}
        rows["orders"] = [(o[0], o[1], o[2], other[o[1]]) if i < 12 else o for i, o in enumerate(rows["orders"])]
    s, execute = shop(plant)
    p = plan(s, confirmed=[SHIP_TO])
    v = evidence.validate(p, execute, max_items=200)
    plain = evidence.summarize(v, p)
    v["path_agreement"] = pa.check(p, execute, v)
    out = evidence.summarize(v, p)
    assert {k: x for k, x in out.items() if k not in ("path_agreement", "next_steps")} == \
           {k: x for k, x in plain.items() if k != "next_steps"}
    [e] = out["path_agreement"]["pairs"]
    assert e["outcome"] == "differs" and "sql" not in e and out["path_agreement"]["same_left_out"] == 0
    assert any(s_["tool"] == "semantic_model_draft" and "role ship_to" in s_["why"] for s_ in out["next_steps"])
    model = semantic_model.draft(p, {"item_name": "shop", "item_kind": "Lakehouse", "schema": "shop"}, validation=v)
    readme = model["parts"]["README.generated.md"]
    assert "has a second meaning (role `ship_to`)" in readme and "USERELATIONSHIP(" in readme


def test_the_switch_is_read_in_the_server_only(monkeypatch):
    from fabric_backend import server
    for off in ("", "0", "false", "no"):
        monkeypatch.setenv("KRUSGRAPH_PATH_AGREEMENT", off)
        assert not server._path_agreement_on()
    monkeypatch.delenv("KRUSGRAPH_PATH_AGREEMENT")
    assert not server._path_agreement_on()
    v = {"keys": [], "relationships": []}
    assert server._with_path_agreement(None, None, v) == {"keys": [], "relationships": []}
    for on in ("1", "true", "TRUE"):
        monkeypatch.setenv("KRUSGRAPH_PATH_AGREEMENT", on)
        assert server._path_agreement_on()
    src = Path(pa.__file__).read_text(encoding="utf-8")
    assert "environ" not in src.split('"""', 2)[2]


# ------------------------------------------------------------------ the hosted server, through the golden doubles -----


def _golden(name, args):
    calls = json.loads((GOLDEN / "hosted_tools.json").read_text(encoding="utf-8"))
    return next(c["answer"] for c in calls if isinstance(c, dict) and c.get("tool") == name and c.get("args") == args)


@pytest.mark.parametrize("args", [{"workspace": "demo", "source": "demo_lh", "schema": "shop", "detail": "full"},
                                  {"workspace": "demo", "source": "demo_lh", "schema": "shop"}])
def test_hosted_validate_plan_off_is_the_golden_answer_and_on_adds_one_field(fabric, monkeypatch, args):  # noqa: F811
    from fabric_backend import server
    monkeypatch.delenv("KRUSGRAPH_PATH_AGREEMENT", raising=False)
    off = json.loads(server.validate_plan(**args))
    assert off == _golden("validate_plan", args)
    monkeypatch.setenv("KRUSGRAPH_PATH_AGREEMENT", "1")
    on = json.loads(server.validate_plan(**args))
    assert "path_agreement" in on and "path_agreement" not in off
    rest = {k: x for k, x in on.items() if k not in ("path_agreement", "next_steps")}
    assert rest == {k: x for k, x in off.items() if k != "next_steps"}
    assert on["path_agreement"]["limits"]["max_pairs"] == 20


# ------------------------------------------------------------------ the documentation --------------------------------

def test_the_documentation_states_the_constants_and_the_shop_example_the_code_counts():
    text = DOC.read_text(encoding="utf-8")
    section = text[text.index("## Two paths, same answer?"):]
    section = section[:section.index("\n## ", 5)] if "\n## " in section[5:] else section
    for const in (f"MOSTLY = {pa.MOSTLY}", f"FEW_ROWS = {pa.FEW_ROWS}", f"MAX_PAIRS = {pa.MAX_PAIRS}",
                  f"MAX_HOPS = {pa.MAX_HOPS}", f"MAX_TABLES = {pa.MAX_TABLES}"):
        assert const in section, const
    for name in ("path_agreement.pairs", "path_agreement.sql", "path_agreement.outcome", "path_agreement.check",
                 "KRUSGRAPH_PATH_AGREEMENT"):
        assert name in section, name
    s, execute = shop()
    p = plan(s, confirmed=[SHIP_TO])
    _, out = counted(p, execute)
    [e] = out["pairs"]
    for field in ("rows", "compared", "same", "only_first", "only_second"):
        assert f'"{field}": {e[field]}' in section, field
    flat = " ".join(section.split())
    assert " ".join(pa.sql("shop", pa.pairs(p)[0], TSQL).split()) in flat
    assert e["reads"] in section
