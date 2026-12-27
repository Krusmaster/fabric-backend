# 27 December 2026, round M3KEY1.
"""Round M3KEY1: the re-keyed gold order tables of the shared customer (MLC2) carry the combined key columns, computed
exactly as the silver step computes them, so the shared ontology keys M3's order tables on them and relates the line
to its header again.

Checked here: the gold SQL's combined columns are the silver step's (names, parts, order: one helper,
combined_keys.columns and combined_keys.sql_expr); evaluated with Spark's rules (CAST to text, `concat` NULL when a
part is NULL) the gold value equals the silver step's value for the same row, edge cases included (NULL parts, empty
text, numbers, values that would collide with a printable separator); on the synthetic four-system demo built in
SQLite the key is unique and never NULL; and the ontology definition has the keys and the relationship
OOLINE.CONO_ORNO_key -> OOHEAD. A plan with nothing combined builds the gold it built before. Synthetic data only;
nothing is sent to Fabric."""
from __future__ import annotations

import re

import pytest
from fixtures import multi_system as F

from fabric_backend import combined_keys as ck
from fabric_backend import cross_match as X
from fabric_backend import gold_keys as gk
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import silver
from fabric_backend import workload_api as W

MLC2 = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
INFO = {"workspace_id": "ws-1", "item_id": "lh-1", "item_name": "src", "item_kind": "Lakehouse", "sql_endpoint": "x"}


@pytest.fixture
def mlc2(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(S, "MAX_RESULT_CHARS", 10_000_000)
    F.install(monkeypatch)
    seen: list = []
    real = S.shared_customer_spec

    def spy(p, gold_schema="gold"):
        out = real(p, gold_schema)
        seen.append((p, out))
        return out
    monkeypatch.setattr(S, "shared_customer_spec", spy)
    yield seen
    assert F.WRITES == []


def _build(outputs: list[str]) -> dict:
    rv = W.run_review(W.review_request(MLC2))
    c = W.run_check(W.check_request({**MLC2, "review": rv["review"], "max_items": 200}))
    review = W.run_review(W.review_request({**MLC2, "previous": c["review"],
                                            "decisions": [{"item": i, "review": "accepted"} for i in c["matches"]["accept"]]}))["review"]
    return W.run_build_many(W.build_request({**MLC2, "review": review, "dry_run": True,
                                             "outputs": [{"kind": k, "name": k[:2]} for k in outputs]}))


def _answer(out: dict, kind: str) -> dict:
    return next(x["answer"] for x in out["outputs"] if x["output"] == kind)


def _gold_columns(sql: str, alias: str) -> list[tuple[str, list[str]]]:
    """[(column, parts)] of the combined columns in one re-keyed table's SELECT, read off the SQL text."""
    return [(name, re.findall(rf"CAST\({alias}\.`([^`]+)` AS STRING\)", expr))
            for expr, name in re.findall(r"(concat\((?:CAST\([^()]*\)|char\(31\)|, )+\)) AS `([^`]+)`", sql)]


def _spark(row: dict, parts: list[str]):
    """Spark SQL's concat(CAST(a AS STRING), char(31), ...), written apart from combined_keys.value: NULL when any
    argument is NULL; an integer cast to STRING is its digits, a string is itself."""
    out = []
    for p in parts:
        v = row.get(p)
        if v is None:
            return None
        out.append(v if isinstance(v, str) else str(v))
        out.append(chr(31))
    return "".join(out[:-1])


def test_the_gold_sql_adds_the_silver_steps_columns(mlc2):
    out = _build(["gold_views", "silver_notebook"])
    p, spec = mlc2[-1]
    sil = {t["table"]: t for t in silver.spec(p, INFO)["tables"]}
    sql = dict(spec["statements"])
    for fact, table, alias in (("fact_m3_oohead", "m3_OOHEAD", "f"), ("fact_m3_ooline", "m3_OOLINE", "l")):
        want = [(c["name"], c["columns"]) for c in sil[table]["combined"]]
        assert want and _gold_columns(sql[fact], alias) == want                 # same names, parts and order as silver
        for name, parts in want:
            assert f"{ck.sql_expr(parts, lambda c: f'`{c}`', alias)} AS `{name}`" in sql[fact]   # the one helper
    assert [c["name"] for c in sil["m3_OOLINE"]["combined"]] == ["CONO_ORNO_PONR_key", "CONO_ORNO_key"]
    assert spec["combined"] == {"m3_OOHEAD": [["CONO_ORNO_key", ["CONO", "ORNO"]]],
                                "m3_OOLINE": [["CONO_ORNO_PONR_key", ["CONO", "ORNO", "PONR"]], ["CONO_ORNO_key", ["CONO", "ORNO"]]]}
    # the build's own dry run shows the SQL the gold notebook runs
    assert out["shared_customer"]["gold_sql"]["fact_m3_ooline"] == sql["fact_m3_ooline"]
    # no other system's order table has a composite key that is carried: their gold SQL is as before
    for name, text in sql.items():
        if not name.startswith("fact_m3_"):
            assert "char(31)" not in text, name


EDGES = [
    {"CONO": 1, "ORNO": "23", "PONR": 1},          # ('1', '23') and ('12', '3') must differ
    {"CONO": 12, "ORNO": "3", "PONR": 1},
    {"CONO": 1, "ORNO": "2|3", "PONR": 10},        # a printable separator inside a value
    {"CONO": 1, "ORNO": "2", "PONR": None},        # a NULL part: NULL, never a shorter key
    {"CONO": None, "ORNO": "2", "PONR": 1},
    {"CONO": 1, "ORNO": "", "PONR": 0},            # empty text and zero are values like any other
    {"CONO": 100, "ORNO": "  7 ", "PONR": 3},      # spaces kept (silver does not trim the key)
]


def test_gold_and_silver_give_the_same_value_for_the_same_row(mlc2):
    _build(["gold_views"])
    p, spec = mlc2[-1]
    sil = {t["table"]: t for t in silver.spec(p, INFO)["tables"]}
    cols = dict(spec["statements"])
    gold = _gold_columns(cols["fact_m3_ooline"], "l")
    rows = [dict(r) for r in EDGES]
    from_silver = [{c["name"]: ck.value(r, c["columns"]) for c in sil["m3_OOLINE"]["combined"]} for r in rows]
    from_gold = [{name: _spark(r, parts) for name, parts in gold} for r in rows]
    assert from_gold == from_silver
    keys = [x["CONO_ORNO_PONR_key"] for x in from_gold]
    assert keys[0] != keys[1] and keys[3] is None and keys[4] is None and keys[5] == "1\x1f\x1f0"
    assert keys[2] == "1\x1f2|3\x1f10" and keys[6] == "100\x1f  7 \x1f3"
    # silver's notebook writes the same value with F.concat (not concat_ws, which would skip a NULL)
    assert ck.spark_expr(["CONO", "ORNO"]) == "F.concat(col('CONO').cast('string'), F.lit(chr(31)), col('ORNO').cast('string'))"


def _lite(sql: str) -> str:
    """The gold SQL in SQLite, Spark's rules kept: SQLite's concat() skips a NULL, so the combined columns' lowercase
    concat(...) becomes `||`, which is NULL when a part is; the rest as tests/test_mlc2_shared_customer.py does it."""
    def bar(m):
        return "(" + " || ".join(re.findall(r"CAST\([^()]*\)|char\(31\)", m.group(1))) + ")"
    sql = re.sub(r"concat\(((?:CAST\([^()]*\)|char\(31\)|, )+)\)", bar, sql)
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def test_on_the_demo_the_combined_key_is_unique_and_the_line_finds_its_header(mlc2):
    _build(["gold_views"])
    p, spec = mlc2[-1]
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.decide(X.merge([X.card(c) for c in r["candidates"]], None),
                     [{"item": i, "review": "accepted"} for i in spec["links"]])
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for sql in X.gold_sql(X.accepted(items), s, combined=spec["combined"]).values():
        con.execute(_lite(sql))
    for table, key in (("fact_m3_oohead", "CONO_ORNO_key"), ("fact_m3_ooline", "CONO_ORNO_PONR_key")):
        n, distinct, nulls = con.execute(f"SELECT COUNT(*), COUNT(DISTINCT {key}), SUM({key} IS NULL) FROM gold.{table}").fetchone()
        assert n > 0 and distinct == n and nulls == 0, table                    # K6's key, counted unique on the rows
    orphans = con.execute("SELECT COUNT(*) FROM gold.fact_m3_ooline AS l LEFT JOIN gold.fact_m3_oohead AS h "
                          "ON h.CONO_ORNO_key = l.CONO_ORNO_key WHERE h.CONO_ORNO_key IS NULL").fetchone()[0]
    assert orphans == 0
    # each gold value is the silver step's value of the same source row
    con.row_factory = None
    src = [dict(zip(("CONO", "ORNO", "PONR"), x)) for x in con.execute("SELECT CONO, ORNO, PONR FROM [m3].[OOLINE] ORDER BY 1, 2, 3")]
    got = [x[0] for x in con.execute("SELECT CONO_ORNO_PONR_key FROM gold.fact_m3_ooline ORDER BY CONO, ORNO, PONR")]
    assert got == [ck.value(x, ["CONO", "ORNO", "PONR"]) for x in src]


def test_the_shared_ontology_keys_the_order_tables_and_relates_the_line_to_its_header(mlc2):
    o = _answer(_build(["gold_views", "ontology"]), "ontology")
    parts = o["parts"]
    assert "\tkeyProperty: CONO_ORNO_key\n" in parts["entities/M3OOHEAD.tmdl"]
    assert "\tkeyProperty: CONO_ORNO_PONR_key\n" in parts["entities/M3OOLINE.tmdl"]
    rel = parts["relationships.tmdl"]
    assert "fromColumn: M3OOLINE.CONO_ORNO_key\n\ttoColumn: M3OOHEAD.CONO_ORNO_key" in rel
    assert "fromEntity: M3OOLINE" in parts["entityRelationships.tmdl"]
    assert "column CONO_ORNO_key\n" in parts["tables/M3OOLINE.tmdl"] and "schemaName: gold" in parts["tables/M3OOLINE.tmdl"]
    assert o["summary"]["with_key"] == o["summary"]["entity_types"] == 17


def test_nothing_combined_builds_the_gold_it_built_before():
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.merge([X.card(c) for c in r["candidates"]], None)
    acc = X.accepted(X.decide(items, [{"item": m["id"], "review": "accepted"} for m in items if m["offer"] == "accept"]))
    assert X.gold_sql(acc, s, combined={}) == X.gold_sql(acc, s, combined=None) == X.gold_sql(acc, s)
    assert X.build_spec(acc, s, combined={}) == X.build_spec(acc, s) and "combined" not in X.build_spec(acc, s)
    assert X.conformed_tables(acc, s, None) == X.conformed_tables(acc, s)
    assert gk.select([], "f", lambda c: f"`{c}`") == "" and gk.carried(object()) == {}
