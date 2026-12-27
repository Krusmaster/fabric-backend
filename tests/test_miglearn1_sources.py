"""MIGLEARN1: every rule in fabric_backend/migrate/ names its Microsoft Learn page and the day it was read, and the rules
changed after the pages were read again on 27 December 2026 give the new answer.

Synthetic exports only (written here); nothing connects to Snowflake, Databricks, Fabric or Learn.
"""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend.migrate import metadata, plan, sqlrules

LEARN = "https://learn.microsoft.com/"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _export(tmp_path, source, tables, columns, name="e.json"):
    f = tmp_path / name
    f.write_text(json.dumps({"tables": tables, "columns": columns}), encoding="utf-8")
    return metadata.read(f, source, "S" if source == "snowflake" else None)


def _sf_all(tmp_path):
    t = lambda n, typ="BASE TABLE", **k: {"table_schema": "S", "table_name": n, "table_type": typ, **k}
    c = lambda tn, n, typ, i=1: {"table_schema": "S", "table_name": tn, "column_name": n, "ordinal_position": i, "data_type": typ}
    tables = [t("M"), t("TR", is_transient="YES"), t("ICE", is_iceberg="YES"), t("V", "VIEW"), t("MV", "MATERIALIZED VIEW"),
              t("X", "EXTERNAL TABLE")]
    cols = [c("M", "ID", "NUMBER(10,0)"), c("M", "J", "VARIANT", 2), c("M", "TZ", "TIMESTAMP_TZ", 3), c("M", "G", "GEOGRAPHY", 4),
            c("TR", "ID", "TEXT"), c("ICE", "ID", "NUMBER(38,0)"), c("ICE", "AT", "TIME", 2), c("ICE", "AMT", "NUMBER(9,2)", 3),
            c("ICE", "F", "FLOAT", 4), c("ICE", "S", "TEXT", 5), c("V", "ID", "NUMBER"), c("MV", "ID", "NUMBER"), c("X", "ID", "TEXT")]
    return _export(tmp_path, "snowflake", tables, cols, "sf.json")


def _db_all(tmp_path):
    t = lambda n, typ="MANAGED", fmt="DELTA": {"table_catalog": "c", "table_schema": "s", "table_name": n, "table_type": typ,
                                               "data_source_format": fmt}
    c = lambda tn, n, typ, i=1: {"table_catalog": "c", "table_schema": "s", "table_name": tn, "column_name": n, "ordinal_position": i,
                                 "data_type": typ}
    tables = [t("d"), t("v", "VIEW"), t("mv", "METRIC_VIEW"), t("f", "FOREIGN"), t("p", "EXTERNAL", "PARQUET"), t("st", "STREAMING_TABLE")]
    cols = [c("d", "id", "BIGINT"), c("d", "ts", "TIMESTAMP_NTZ", 2), c("d", "iv", "INTERVAL", 3), c("v", "id", "BIGINT"),
            c("mv", "id", "BIGINT"), c("f", "id", "BIGINT"), c("p", "id", "BIGINT"), c("st", "id", "BIGINT")]
    return _export(tmp_path, "databricks", tables, cols, "db.json")


def _cited(x):
    assert x["source"].startswith(LEARN) and x["read"] == plan.READ_ON, x
    assert x["source"] == plan.DOCS[x["doc"]]["url"], x


# ------------------------------------------------------------------------------------------------------ every rule has a source and a date

def test_every_page_has_a_url_a_page_date_a_read_date_and_what_it_says():
    for k, d in plan.DOCS.items():
        assert d["url"].startswith(LEARN), k
        assert DATE.match(d["page_date"][:10]) and DATE.match(d["read"]) and d["read"] == plan.READ_ON == sqlrules.READ_ON, k
        assert d["says"].strip(), k


def test_every_landing_target_and_column_finding_names_its_page_and_the_read_date(tmp_path):
    for m in (_sf_all(tmp_path), _db_all(tmp_path)):
        for prefer in ("lakehouse", "warehouse"):
            _, r = plan.build(m, prefer)
            assert r["objects"]
            for o in r["objects"]:
                _cited(o["landing"])
                _cited({**o, "source": o["source"], "read": o["read"]})
                for f in o["column_findings"]:
                    _cited(f)
            for row in r["mirroring"] + r["microsoft_routes"]:
                _cited(row)
            assert r["docs"] == plan.DOCS


def test_beyond_a_thousand_tables_keeps_its_page_and_date(tmp_path):
    n = plan.MIRROR_TABLE_LIMIT + 1
    m = _export(tmp_path, "snowflake", [{"table_schema": "S", "table_name": f"T{i:04d}", "table_type": "BASE TABLE"} for i in range(n)],
                [{"table_schema": "S", "table_name": f"T{i:04d}", "column_name": "ID", "ordinal_position": 1, "data_type": "TEXT"}
                 for i in range(n)])
    _, r = plan.build(m)
    last = r["objects"][-1]["landing"]
    assert last["doc"] == "mirror_snowflake_limits"
    _cited(last)


def test_every_view_construct_has_a_learn_page_and_date_or_says_unverified():
    names = [x[0] for x in sqlrules.MANUAL] + [x[0] for x in sqlrules.SUPPORTED] + [x[0] for x in sqlrules._rewrites("snowflake", set())] + \
        [x[0] for x in sqlrules._rewrites("databricks", set())] + [x[0] for v in sqlrules.LEFTOVER.values() for x in v] + \
        [":: cast", ":: cast of an expression", "LIMIT", "user-defined function X"]
    for n in names:
        b = sqlrules.basis(n)
        if "unverified" in b:
            assert b["unverified"].strip() and "source" not in b, n
        else:
            assert b["source"] in (sqlrules.TSQL_PAGE, sqlrules.DATA_TYPES_PAGE) and b["read"] == plan.READ_ON, n
    assert set(sqlrules.BASIS) >= {n for n in names if not n.startswith("user-defined function ")}


def test_found_constructs_carry_their_basis():
    r = sqlrules.translate("select IFF(a, 1, 2), b from t where b rlike 'x' qualify row_number() over (order by b) = 1", "snowflake")
    by = {c["construct"]: c for c in r["constructs"]}
    assert by["QUALIFY"]["source"] == sqlrules.TSQL_PAGE and by["QUALIFY"]["read"] == plan.READ_ON
    assert by["RLIKE / REGEXP / regular expression"]["source"] == sqlrules.TSQL_PAGE
    assert "unverified" in by["IFF"] and "source" not in by["IFF"]
    r = sqlrules.translate("select myfn(a) from t", "snowflake", ["MYFN"])
    assert "unverified" in r["constructs"][0]


# ------------------------------------------------------------------------------------------------------ the changed rules

def test_snowflake_iceberg_lands_through_a_onelake_shortcut_and_its_columns_are_read_against_the_iceberg_page(tmp_path):
    _, r = plan.build(_sf_all(tmp_path))
    o = {x["object"]: x for x in r["objects"]}
    land = o["ICE"]["landing"]
    assert "Iceberg metadata is mirrored through shortcuts" in land["mirroring"]
    assert land["alternative"].startswith("OneLake table shortcut to the Iceberg table folder")
    f = {c["column"]: c for c in o["ICE"]["column_findings"]}
    assert set(f) == {"ID", "AT", "F"}                      # NUMBER(9,2) and TEXT are not affected
    assert f["AT"]["doc"] == "iceberg_onelake" and "dropped" in f["AT"]["finding"]
    assert "might not be consumable by all Fabric engines" in f["ID"]["finding"]
    assert not [c for c in o["M"]["column_findings"] if c["doc"] == "iceberg_onelake"]   # only Iceberg tables


def test_a_snowflake_materialized_view_is_rebuilt_because_fabric_has_none(tmp_path):
    _, r = plan.build(_sf_all(tmp_path))
    o = {x["object"]: x for x in r["objects"]}
    assert o["MV"]["landing"]["doc"] == "tsql" and "or as a table a pipeline refreshes" in o["MV"]["landing"]["how"]
    assert "materialized views as not supported" in o["MV"]["landing"]["note"]
    assert o["V"]["landing"]["how"] == "rebuild as a Fabric view from the translated SQL"
    r = sqlrules.translate("create materialized view mv as select a from t", "snowflake")
    assert r["status"] == "manual" and r["constructs"][0]["construct"] == "materialized view"


@pytest.mark.parametrize("sql,construct,status", [
    ("select a from t where a ilike 'x%'", "ILIKE", "manual"),
    ("select a from t where a rlike '^x'", "RLIKE / REGEXP / regular expression", "manual"),
    ("select a from t order by all", "ORDER BY ALL", "supported in Fabric"),
])
def test_regular_expressions_and_order_by_all(sql, construct, status):
    r = sqlrules.translate(sql, "snowflake")
    c = [x for x in r["constructs"] if x["construct"] == construct]
    assert c and c[0]["status"] == status, r["constructs"]
    if construct.startswith("RLIKE"):
        assert "scalar functions are a preview feature" in c[0]["note"] and "table-valued functions aren't available" in c[0]["note"]


def test_what_mirroring_carries_names_no_keys_no_views_no_row_or_column_security(tmp_path):
    _, sf = plan.build(_sf_all(tmp_path))
    _, db = plan.build(_db_all(tmp_path))
    s = {x["what"]: x["carried"] for x in sf["mirroring"]}
    d = {x["what"]: x["carried"] for x in db["mirroring"]}
    assert s["row-level and column-level security (RLS, CLS)"].startswith("no")
    assert s["primary, unique and foreign keys"].startswith("not stated") and d["primary, unique and foreign keys"].startswith("not stated")
    assert s["views and materialized views"].startswith("their data") and "not stated" in s["views and materialized views"]
    assert d["views and metric views"].startswith("no") and d["Unity Catalog policies and permissions"].startswith("no")
    assert d["tables with row filters or column masks (RLS/CLM), federated tables, Delta sharing tables"].startswith("no")
    assert any("Unity Catalog policies and permissions are not mirrored" in x for x in db["manual"])


def test_the_migration_assistant_is_not_listed_for_snowflake_or_databricks(tmp_path):
    _, r = plan.build(_sf_all(tmp_path))
    ma = [x for x in r["microsoft_routes"] if x["doc"] == "migration_assistant"][0]
    assert "Teradata metadata (preview)" in ma["says"] and "Snowflake and Azure Databricks are not listed" in ma["says"]
    assert "Snowflake and Azure Databricks are not listed" in plan.DOCS["migration_assistant"]["says"]


def test_no_claims_in_the_new_texts():
    text = json.dumps([plan.DOCS, plan.MIRRORING, plan.ROUTES, sqlrules.MANUAL, sqlrules.SUPPORTED, sqlrules.BASIS]).lower()
    for bad in ("integrated with", "works with", "partner", "certified", "official", "seamless", "faster", "saving", "cheaper",
                "better together", "verified"):
        assert bad not in text.replace("unverified", ""), bad
