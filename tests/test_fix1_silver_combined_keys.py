"""FIX1: a plan made on Krusgraph's own silver layer reads the silver step's combined key columns back.

The silver step (silver.spec, combined_keys.columns) writes one text column per composite key and per composite link
(MANDT + KUNNR -> MANDT_KUNNR_key). A plan made on that silver schema saw those columns as references nobody pointed at.
combined_keys.read now takes a table's combined key column as its key and a carried link's combined column as a
one-column link to it, with the same rule, also where the pack maps different names (LIKP.KUNAG -> KNA1.KUNNR).

The fixture is generated from the generator: the synthetic SAP sample (fabric_backend/sap_sample.py, SAP-shaped, not
SAP data) is planned, silver.spec says which combined columns each silver table gets, and the silver tables are the
sample's tables with those columns, named `sap_<table>` in a schema `sap_silver`, their values made by
combined_keys.value (the same value the notebook's expression gives)."""
from __future__ import annotations

import sqlite3

import pytest

from fabric_backend import combined_keys as ck, coverage, evidence, multi_schema, sap_sample, seed, silver
from fabric_backend.infer import plan
from fabric_backend.platforms.local import _sqlite_execute
from fabric_backend.schema import Column, Schema, Table

SILVER = "sap_silver"
INFO = {"item_name": "lh", "item_kind": "Lakehouse", "item_id": "i", "workspace_id": "w", "schema": "sap_sd"}


def _silver(drop: tuple[str, ...] = (), extra: dict | None = None):
    """(schema, rows) of the silver tables the silver step writes for the sap_sd sample."""
    source = plan(sap_sample.schema("sap_sd"))
    spec = silver.spec(source, INFO, silver_schema=SILVER)
    combined = {t["table"]: t.get("combined", []) for t in spec["tables"]}
    raw = sap_sample.rows("sap_sd")
    s = Schema(schema=SILVER)
    rows: dict[str, tuple[list[str], list[tuple]]] = {}
    for t in source.schema:
        if t.name in drop:
            continue
        name = f"sap_{t.name.lower()}"
        cols = list(t.columns) + [Column(c["name"], "string") for c in combined.get(t.name, [])]
        cols += [Column(n, ty) for n, ty in (extra or {}).get(t.name, [])]
        s.tables[name] = Table(name, cols, schema=SILVER)
        data = []
        for r in raw.get(t.name, []):
            d = dict(zip(t.column_names, r))
            data.append(tuple(list(r) + [ck.value(d, c["columns"]) for c in combined.get(t.name, [])]
                              + [None for _ in (extra or {}).get(t.name, [])]))
        rows[name] = ([c.name for c in cols], data)
    return s, rows


def _db(rows):
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH DATABASE ':memory:' AS [{SILVER}]")
    for name, (cols, data) in rows.items():
        con.execute(f"CREATE TABLE [{SILVER}].[{name}] ({', '.join(f'[{c}] TEXT' for c in cols)})")
        con.executemany(f"INSERT INTO [{SILVER}].[{name}] VALUES ({','.join('?' * len(cols))})",
                        [tuple(v.isoformat() if hasattr(v, "isoformat") else v for v in r) for r in data])
    return con


def _links(p):
    return {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols), r.rule) for r in p.relationships}


@pytest.fixture(scope="module")
def silver_plan():
    s, rows = _silver()
    return plan(s), rows


def test_fixture_follows_the_generator(silver_plan):
    p, _ = silver_plan
    source = plan(sap_sample.schema("sap_sd"))
    written = {f"sap_{t.lower()}": {c.name for c in cs} for t, cs in ck.columns(source).items()}
    assert written and all({c for c in written[t]} <= set(p.schema[t].column_names) for t in written)


def test_combined_key_columns_are_the_keys(silver_plan):
    p, _ = silver_plan
    assert p.keys["sap_kna1"] == (["MANDT_KUNNR_key"], "SAP pack")
    assert p.keys["sap_makt"] == (["MANDT_MATNR_SPRAS_key"], "SAP pack")
    assert p.keys["sap_lips"] == (["MANDT_VBELN_POSNR_key"], "SAP pack")
    assert p.keys["sap_t001"] == (["MANDT_BUKRS_key"], "SAP pack")
    assert {c["column"] for c in p.combined_read["sap_kna1"]} == {"MANDT_KUNNR_key"}


def test_every_carried_link_is_read_on_the_combined_columns(silver_plan):
    p, _ = silver_plan
    source = plan(sap_sample.schema("sap_sd"))
    want = set()
    for r in source.relationships:
        parts = ck.carried_parts(source, r)
        assert parts is not None                         # on the sample every link is carried
        tgt = ck.column_name(source.keys[r.target][0])
        want.add((f"sap_{r.source.lower()}", (ck.column_name(parts),), f"sap_{r.target.lower()}", (tgt,), r.rule))
    assert _links(p) == want
    # the pack's own mapping where the names differ: LIKP.KUNAG -> KNA1.KUNNR
    assert ("sap_likp", ("MANDT_KUNAG_key",), "sap_kna1", ("MANDT_KUNNR_key",), "SAP pack") in _links(p)
    assert ("sap_lips", ("MANDT_VGBEL_VGPOS_key",), "sap_vbap", ("MANDT_VBELN_POSNR_key",), "SAP pack") in _links(p)
    r = next(r for r in p.relationships if r.source == "sap_likp" and r.source_cols == ["MANDT_KUNAG_key"])
    assert "combined key column of sap_likp.MANDT+KUNAG -> sap_kna1.MANDT+KUNNR" in r.note


def test_unlinked_drops_to_what_is_genuinely_unlinked(silver_plan):
    p, _ = silver_plan
    unlinked = coverage.unlinked_references(p)
    assert not any(c.endswith("_key") for c in unlinked)
    # the same as on the source tables: the Z table's custom column nothing in its name ties to KNA1
    assert unlinked == ["sap_zsd_kam_assign.ZZ_KUNDE_NR"]
    assert unlinked == [f"sap_{x.split('.')[0].lower()}.{x.split('.')[1]}"
                        for x in coverage.unlinked_references(plan(sap_sample.schema("sap_sd")))]


def test_no_false_links():
    # a target table that is not there: its links stay unlinked, never pointed elsewhere
    s, _ = _silver(drop=("VBAP",))
    p = plan(s)
    assert not any(r.target == "sap_vbap" for r in p.relationships)
    unlinked = coverage.unlinked_references(p)
    assert "sap_lips.MANDT_VGBEL_VGPOS_key" in unlinked and "sap_vbrp.MANDT_AUBEL_AUPOS_key" in unlinked
    assert not any(r.source == "sap_lips" and r.source_cols == ["MANDT_VGBEL_VGPOS_key"] for r in p.relationships)
    # a _key column that matches no link of the plan, and one that is not text, are not read
    s, _ = _silver(extra={"LIKP": [("MANDT_ERNAM_key", "string")], "VBAK": [("MANDT_AUART_key", "int")]})
    p = plan(s)
    assert "sap_likp.MANDT_ERNAM_key" in coverage.unlinked_references(p)
    assert not any("MANDT_ERNAM_key" in r.source_cols or "MANDT_AUART_key" in r.source_cols for r in p.relationships)


def test_not_text_or_a_given_key_is_left_alone():
    s, _ = _silver()
    for c in s.tables["sap_kna1"].columns:
        if c.name == "MANDT_KUNNR_key":
            c.data_type = "bigint"
    p = plan(s)
    assert p.keys["sap_kna1"][0] == ["MANDT", "KUNNR"]
    assert not any(r.target == "sap_kna1" and r.target_cols == ["MANDT_KUNNR_key"] for r in p.relationships)
    s, _ = _silver()
    p = plan(s, keys={"sap_kna1": ["MANDT", "KUNNR"]})                 # K1: the caller's key stays as given
    assert p.keys["sap_kna1"] == (["MANDT", "KUNNR"], "K1")


def test_plans_without_combined_columns_are_unchanged():
    for sample in ("sap_sd", "sap_mm"):
        p = plan(sap_sample.schema(sample))
        assert p.combined_read == {}
        assert all(len(k[0]) > 1 for k in p.keys.values())
        assert not any(c.endswith("_key") for r in p.relationships for c in r.source_cols)
    shop = plan(seed.schema("shop"))
    assert shop.combined_read == {}


def test_validate_counts_the_read_links_against_the_rows(silver_plan):
    p, rows = silver_plan
    con = _db(rows)
    v = evidence.validate(p, _sqlite_execute(con), 500)
    rels = {(r["source"], tuple(r["columns"]), r["target"]): r for r in v["relationships"]}
    r = rels[("sap_likp", ("MANDT_KUNAG_key",), "sap_kna1")]
    assert r["orphans"] == 0 and r["rows_with_value"] > 0
    keys = {k["table"]: k for k in v["keys"]}
    assert keys["sap_kna1"]["columns"] == ["MANDT_KUNNR_key"] and keys["sap_kna1"]["verdict"].startswith("unique")
    # the sample's planted orphan items (VBAP rows of orders that do not exist) are found on the combined column too
    assert rels[("sap_vbap", ("MANDT_VBELN_key",), "sap_vbak")]["orphans"] > 0
    con.close()


def test_multi_schema_silver_and_shop():
    s, _ = _silver()
    shop = seed.schema("shop")
    p = plan(multi_schema.combine([s, shop]))
    unlinked = coverage.unlinked_references(p)
    assert not any(c.startswith(f"{SILVER}.") and c.endswith("_key") for c in unlinked)
    assert (f"{SILVER}.sap_likp", ("MANDT_KUNAG_key",), f"{SILVER}.sap_kna1", ("MANDT_KUNNR_key",), "SAP pack") in _links(p)
