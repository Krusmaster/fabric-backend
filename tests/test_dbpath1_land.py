"""DBPATH1 (27 December 2026): how each table of a database export can land (Azure SQL Database, Azure SQL Managed
Instance, the editions, PostgreSQL's keys and types), and the source cards for PostgreSQL, Oracle, MySQL and Db2. Both
behind KRUSGRAPH_DB_EXPORT (off by default). The rules and facts are Microsoft Learn's, read on 27 December 2026; the
tests read recorded and invented exports and call nothing."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import ingest_plan as ip, source_databases as sd
from fabric_backend.migrate import dbexport as dbx, dbland
from fabric_backend.migrate import plan_migration

ROOT = Path(__file__).resolve().parent.parent
MS = ROOT / "tests" / "fixtures" / "dbexp1" / "sqlserver2022.json"
PG = ROOT / "tests" / "fixtures" / "dbpath1" / "count16.json"
CARDS = {"postgresql", "oracle_database", "mysql", "db2"}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dbx.ENV, "1")


def _ms(edition: int | None, **server) -> dict:
    doc = json.loads(MS.read_text(encoding="utf-8"))
    doc["server_edition"] = edition
    return {**doc, **server}


def _report(doc: dict, engine="sqlserver", schema="sales") -> dict:
    return plan_migration(json.dumps(doc), engine, schema)["report"]


def _land(doc: dict, *a) -> dict:
    return {o["object"]: o["landing"] for o in _report(doc, *a)["objects"] if o["kind"] != "view"}


def _column(doc: dict, table: str, column: str, **change) -> dict:
    next(c for c in doc["columns"] if (c["table_name"], c["column_name"]) == (table, column)).update(change)
    return doc


# ------------------------------------------------------------------ Azure SQL --------------------------------------

def test_azure_sql_database_mirrors_a_table_without_a_primary_key(on):
    land, onprem = _land(_ms(dbland.SQL_DB)), _land(_ms(3))
    assert any("no primary key" in x["mirroring"] for x in onprem.values())
    free = [t for t, x in land.items() if "without a primary key too, since April 2025" in x["mirroring"]]
    assert free and all("no primary key" in onprem[t]["mirroring"] for t in free)
    for x in land.values():
        assert x["source"].endswith("/azure-sql-database-limitations") and x["read"] == "2026-12-27"
        assert x["rule"] in ("I4", "I5") and "Azure SQL DB source" in (x["how"] if x["rule"] == "I5" else x["alternative"])
    assert not any("read" in x["note"] and "page first" in x["note"] for x in land.values())       # DBEXP1's advice is replaced
    assert all("under 100 DTU" in x["note"] for x in land.values() if x["rule"] == "I4")


def test_managed_instance_depends_on_its_update_policy(on):
    r = _report(_ms(dbland.MANAGED_INSTANCE))
    land = {o["object"]: o["landing"] for o in r["objects"]}
    tables = [x for o, x in land.items() if x["rule"] == "I4"]
    assert tables and all("ProductUpdateType" in x["note"] and "Azure SQL Managed Instance source" in x["alternative"] for x in tables)
    assert any("on SQL Server 2022 it needs one, so a Copy job there" in x["mirroring"] for x in tables)
    assert any("not on the update policy SQL Server 2022" in m["carried"] for m in r["mirroring"])
    assert all(m["doc"] == "mirror_azure_mi_limits" for m in r["mirroring"])


def test_a_json_or_vector_column_keeps_an_azure_table_out_of_mirroring(on):
    doc = _ms(dbland.SQL_DB)
    table = next(t for t, x in _land(doc).items() if x["rule"] == "I4")
    col = [c for c in doc["columns"] if c["table_name"] == table][-1]["column_name"]
    for kind in ("json", "vector"):
        x = _land(_column(_ms(dbland.SQL_DB), table, col, data_type=kind))[table]
        assert x["rule"] == "I5" and f"a {kind} column" in x["mirroring"]
    x = _land(_column(_ms(dbland.MANAGED_INSTANCE), table, col, data_type="vector"))[table]
    assert x["rule"] == "I4" and "does not mention vector" in x["mirroring"]                 # said, not guessed


@pytest.mark.parametrize("edition, words", [(4, "SQL Server Express"), (9, "Azure SQL Edge"), (6, "Azure Synapse")])
def test_an_edition_the_page_does_not_list_takes_a_copy_job(on, edition, words):
    land = _land(_ms(edition))
    assert {x["rule"] for x in land.values()} == {"I5"} and all(words in x["mirroring"] for x in land.values())


def test_a_sql_database_in_fabric_has_nothing_to_land(on):
    assert all(x["how"].startswith("nothing to land") for x in _land(_ms(12)).values())


# ------------------------------------------------------------------ PostgreSQL -------------------------------------

def _pg() -> dict:
    return json.loads(PG.read_text(encoding="utf-8"))


def test_postgres_tells_rows_apart_by_a_key_or_a_unique_index_without_null(on):
    land = _land(_pg(), "postgres", "shop")
    assert land["orders"]["rule"] == "I4" and "on Azure Database for PostgreSQL flexible server mirror it" in land["orders"]["note"]
    assert land["suppliers"]["rule"] == "I5" and "allow NULL" in land["suppliers"]["mirroring"]
    assert "REPLICA IDENTITY FULL" in land["payments"]["note"]
    assert land["Kund's Rader"]["rule"] == "I5" and "a space" in land["Kund's Rader"]["mirroring"]
    doc = _column(_pg(), "suppliers", "supplier_code", is_nullable=False)
    x = _land(doc, "postgres", "shop")["suppliers"]
    assert x["rule"] == "I4" and "a unique index without NULLs" in x["note"]


def test_postgres_primary_key_and_column_types(on):
    x = _land(_column(_pg(), "orders", "order_id", data_type="jsonb"), "postgres", "shop")["orders"]
    assert x["rule"] == "I5" and "of a type mirroring does not take in a key" in x["mirroring"]
    r = _report(_pg(), "postgres", "shop")
    o = next(o for o in r["objects"] if o["object"] == "order_lines")
    assert "tags: of a type that is not mirrored" in o["landing"]["note"]
    for v in ("130010", "190001"):
        x = _land({**_pg(), "server_version": v}, "postgres", "shop")["orders"]
        assert x["rule"] == "I5" and "the page lists 14 to 18" in x["mirroring"]


def test_every_page_the_rules_cite_has_its_url_dates_and_words(on):
    for d in dbland.DOCS.values():
        assert d["url"].startswith("https://learn.microsoft.com/") and d["read"] == "2026-12-27" and d["says"]
        assert re.match(r"20\d\d-\d\d-\d\d \(updated 20\d\d-\d\d-\d\d\)$", d["page_date"])
    text = (ROOT / "docs" / "DB-EXPORT.md").read_text(encoding="utf-8")
    assert all(d["url"] in text for d in dbland.DOCS.values())


# ------------------------------------------------------------------ the source cards -------------------------------

def test_off_no_card_and_no_word(monkeypatch):
    monkeypatch.delenv(dbx.ENV, raising=False)
    assert not CARDS & set(ip.cards()) and ip._has() is ip.HAS and sd.cards() == {}
    plan = ip.build("orders", systems=["PostgreSQL"], has=["postgres_azure"])
    assert plan["systems"] == [] and plan["said"] == []
    assert any(q.startswith("No source card for: PostgreSQL") for q in plan["questions"])


def test_on_the_cards_are_sound_and_every_fact_has_a_page_and_a_date(on):
    assert CARDS < set(ip.cards()) and ip.problems() == []
    for cid in CARDS:
        c = ip.cards()[cid]
        assert c["objects"] == [] and c["generic"] and c["category"] == "database" and "switch" not in c
        for name, f in c["facts"].items():
            assert f["says"] and f["read"] in ("learn", "repo", "general"), (cid, name)
            if f["read"] == "learn" and name != "connection":
                assert f["url"].startswith("https://learn.microsoft.com/") and f["read_on"] == "2026-12-27" and f["page_updated"], (cid, name)
            if f["read"] == "general":
                assert f["unverified"], (cid, name)
        used = json.dumps([c["routes"], c["limits"], c["traps"], c["credentials"]])
        assert all(k in c["facts"] for k in re.findall(r'"fact": "(\w+)"', used))


@pytest.mark.parametrize("need, has, card, rule", [
    ("orders from PostgreSQL", [], "postgresql", "I5"),
    ("orders from Postgres", ["postgres_azure"], "postgresql", "I4"),
    ("orders from the Oracle database", [], "oracle_database", "I5"),
    ("orders from the Oracle database", ["oracle_log_mining"], "oracle_database", "I4"),
    ("orders from MySQL", [], "mysql", "I5"),
    ("orders from IBM Db2", [], "db2", "I5"),
])
def test_the_route_is_mirroring_only_when_its_condition_is_said(on, need, has, card, rule):
    assert ip.detect(need) == [card]
    s = ip.build(need, has=has)["systems"][0]
    assert s["route"]["rule"] == rule and s["questions"]


def test_preview_and_absent_mirroring_is_said_not_chosen(on):
    cards = ip.cards()
    assert "in preview" in json.dumps(cards["mysql"]["limits"]) and [r["route"] for r in cards["mysql"]["routes"]] == ["copy_job"]
    assert "not on Fabric's mirroring list" in json.dumps(cards["db2"]["limits"]) and [r["route"] for r in cards["db2"]["routes"]] == ["copy_job"]
    assert cards["db2"]["facts"]["db2_versions"]["unverified"]
    s = ip.build("orders", systems=["mysql"], has=["postgres_azure", "oracle_log_mining"])["systems"][0]
    assert s["route"]["rule"] == "I5"                                 # another system's word opens nothing


def test_the_card_files_are_packaged():
    assert '"sources/databases/*.json"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert {p.stem for p in sd.DIR.glob("*.json")} == CARDS
