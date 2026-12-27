# 27 December 2026, round MLC2FIX1.
"""Round MLC2FIX1: every column the ontology definition names is a column of the table it is bound to.

The rule, read off the parts alone (no knowledge of how they were built): in relationships.tmdl each fromColumn and
toColumn is `<table>.<column>` of a `tables/<table>.tmdl` part that has that column; in entities/<e>.tmdl the
keyProperty and every valueColumn is a column of the entity's own backing table; each entity relationship's fromEntity
and toEntity and its relationship are defined. It is checked on every demo plan (the shop schema, the shop with the
demo keys, the benchmark fixtures, the ON1 shared ontology over SAP + Dynamics 365) and on the MLC2 demo with the
customer shared across four systems.

The MLC2 case broke it before this round: n226 (combined_keys) gives M3's composite keys one combined column each
(CONO_ORNO_key, CONO_ORNO_PONR_key), which only the silver step writes, while MLC2 binds OOHEAD and OOLINE to the
re-keyed gold tables, built from the source tables, which have no such column. The relationship on it was already left
out; the key was not, so keyProperty named a column the gold table does not have. Round M3KEY1 puts silver's combined
columns into those gold tables (gold_keys.py), so the keys and the relationship are back and the rule still holds.
Synthetic data only; nothing is sent to Fabric."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fixtures import multi_system as F
from fixtures import sap_dynamics as sd

from fabric_backend import infer, ontology, seed
from fabric_backend import server as S
from fabric_backend import shared_ontology as so
from fabric_backend import workload_api as W
from fabric_backend.schema import Schema

INFO = {"workspace_id": "ws-1", "item_id": "lh-1", "item_name": "src", "item_kind": "Lakehouse", "sql_endpoint": "x"}
BENCH = Path(__file__).parent / "fixtures" / "schemas"
BENCHMARKS = ("northwind", "chinook", "tpch", "adventureworks", "sakila", "wideworldimporters", "wideworldimportersdw",
              "nordic_sv", "nordic_de", "dw_names", "app_names")
MLC2 = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}


def broken(parts: dict[str, str]) -> list[str]:
    """Every name in the definition that points at a column or an item the definition does not have."""
    def name(x: str) -> str:
        return x[1:-1].replace("''", "'") if x.startswith("'") and x.endswith("'") else x

    def split(ref: str) -> tuple[str, str]:
        m = re.fullmatch(r"('(?:[^']|'')*'|[^.]+)\.('(?:[^']|'')*'|.+)", ref.strip())
        return (name(m.group(1)), name(m.group(2))) if m else (ref, "")

    cols: dict[str, set[str]] = {}
    for path, text in parts.items():
        m = re.fullmatch(r"tables/(.+)\.tmdl", path)
        if m:
            table = name(re.search(r"^table (.+)$", text, re.M).group(1))
            cols[table] = {name(c) for c in re.findall(r"^\tcolumn (.+)$", text, re.M)}
    out: list[str] = []
    rel_names = {name(n) for n in re.findall(r"^relationship (.+)$", parts.get("relationships.tmdl", ""), re.M)}
    for kind, ref in re.findall(r"^\t(fromColumn|toColumn): (.+)$", parts.get("relationships.tmdl", ""), re.M):
        t, c = split(ref)
        if c not in cols.get(t, ()):
            out.append(f"relationships.tmdl {kind} {t}.{c}")
    entities = set()
    for path, text in parts.items():
        m = re.fullmatch(r"entities/(.+)\.tmdl", path)
        if not m:
            continue
        e = name(re.search(r"^entity (.+)$", text, re.M).group(1))
        entities.add(e)
        backing = name(re.search(r"^\tbackingTable: (.+)$", text, re.M).group(1))
        have = cols.get(backing)
        if have is None:
            out.append(f"{path} backingTable {backing}")
            continue
        for k in re.findall(r"^\tkeyProperty: (.+)$", text, re.M):
            if name(k) not in have:
                out.append(f"{path} keyProperty {name(k)}")
        for ref in re.findall(r"^\t\t\tvalueColumn: (.+)$", text, re.M):
            t, c = split(ref)
            if t != backing or c not in have:
                out.append(f"{path} valueColumn {t}.{c}")
    erel = parts.get("entityRelationships.tmdl", "")
    for kind, ref in re.findall(r"^\t(fromEntity|toEntity): (.+)$", erel, re.M):
        if name(ref) not in entities:
            out.append(f"entityRelationships.tmdl {kind} {name(ref)}")
    for ref in re.findall(r"^\t\trelationship: (.+)$", erel, re.M):
        if name(ref) not in rel_names:
            out.append(f"entityRelationships.tmdl relationship {name(ref)}")
    return out


def test_the_check_itself_finds_a_missing_column():
    parts = ontology.ontology_parts(infer.plan(seed.schema("shop")), "o", schema="shop", **INFO)
    assert broken(parts) == [] and "keyProperty: customer_id" in parts["entities/Customers.tmdl"]
    bad = {**parts, "entities/Customers.tmdl": parts["entities/Customers.tmdl"].replace("keyProperty: customer_id",
                                                                                        "keyProperty: customer_id_key")}
    bad["relationships.tmdl"] = parts["relationships.tmdl"].replace("toColumn: Customers.customer_id",
                                                                    "toColumn: Customers.nope", 1)
    assert broken(bad) == ["relationships.tmdl toColumn Customers.nope", "entities/Customers.tmdl keyProperty customer_id_key"]


# ------------------------------------------------------------------------------------------------ the demo plans
def _bench(n: str) -> Schema:
    fx = json.loads((BENCH / f"{n}.json").read_text(encoding="utf-8"))
    rows = [("dbo", t["name"], col, typ, i) for t in fx["tables"] for i, (col, typ) in enumerate(t["columns"], 1)]
    return Schema.from_information_schema(rows, schema="dbo")


@pytest.mark.parametrize("composite", [False, True], ids=["plain", "demo_keys"])
def test_the_shop_definition_names_only_columns_it_has(composite):
    from fabric_backend import demo
    p = infer.plan(seed.schema("shop"), keys=demo.DEMO_KEYS if composite else None)
    for silver in (None, "silver"):
        assert broken(ontology.ontology_parts(p, "o", schema="shop", silver_schema=silver, **INFO)) == []


@pytest.mark.parametrize("name", BENCHMARKS)
def test_every_benchmark_definition_names_only_columns_it_has(name):
    p = infer.plan(_bench(name))
    assert broken(ontology.ontology_parts(p, "o", schema="dbo", **INFO)) == []


def test_the_on1_shared_ontology_names_only_columns_it_has(monkeypatch):
    sd.install(monkeypatch)
    p, found = S._combine_concepts(sd.WORKSPACE, sd.SOURCE, sd.SCHEMA, None)
    for decided in ([], [{"item": sd.CUSTOMER, "review": "accepted"}],
                    [{"item": sd.CUSTOMER, "review": "accepted"}, {"item": sd.PRODUCT, "review": "accepted"}]):
        parts = so.parts(so.draft(p, found, decided), "sales_360", workspace_id="w", item_id="i", item_name=sd.SOURCE)
        assert broken(parts) == [], decided


# ------------------------------------------------------------------------------------------------ the MLC2 demo
@pytest.fixture
def mlc2(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(S, "MAX_RESULT_CHARS", 10_000_000)                    # every part, none omitted
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def _ontology(decide: str) -> dict:
    rv = W.run_review(W.review_request(MLC2))
    c = W.run_check(W.check_request({**MLC2, "review": rv["review"], "max_items": 200}))
    ids = {"all": c["matches"]["accept"], "m2": ["match:d365.account.accountnumber>m3.OCUSMA.CUNO"], "none": []}[decide]
    review = c["review"] if not ids else W.run_review(W.review_request(
        {**MLC2, "previous": c["review"], "decisions": [{"item": i, "review": "accepted"} for i in ids]}))["review"]
    out = W.run_build_many(W.build_request({**MLC2, "review": review, "dry_run": True,
                                            "outputs": [{"kind": "gold_views", "name": "g"}, {"kind": "ontology", "name": "o"}]}))
    return next(x["answer"] for x in out["outputs"] if x["output"] == "ontology")


@pytest.mark.parametrize("decide", ["all", "m2", "none"])
def test_the_mlc2_definition_names_only_columns_its_tables_have(mlc2, decide):
    o = _ontology(decide)
    assert broken(o["parts"]) == []
    if decide == "none":
        assert "tables/Customer.tmdl" not in o["parts"]
        return
    # the M3 order tables are bound to gold; M3KEY1: the re-keyed tables carry silver's combined key columns, so the
    # entity types are keyed on them and the line points at its header again (before M3KEY1: keyless, R6 left out)
    for e, key in (("M3OOHEAD", "CONO_ORNO_key"), ("M3OOLINE", "CONO_ORNO_PONR_key")):
        assert "schemaName: gold" in o["parts"][f"tables/{e}.tmdl"]
        assert f"\tcolumn {key}\n" in o["parts"][f"tables/{e}.tmdl"]
        assert f"\tkeyProperty: {key}\n" in o["parts"][f"entities/{e}.tmdl"]
    assert o["parts"]["entities/M3OOHEAD.tmdl"].startswith("/// m3_OOHEAD: key CONO_ORNO_key by rule K6")
    assert "fromColumn: M3OOHEAD.customer_key\n\ttoColumn: Customer.customer_key" in o["parts"]["relationships.tmdl"]
    assert "fromColumn: M3OOLINE.CONO_ORNO_key\n\ttoColumn: M3OOHEAD.CONO_ORNO_key" in o["parts"]["relationships.tmdl"]
    # the M3 customer record still reads silver, where its combined key column is
    assert "keyProperty: CONO_CUNO_key" in o["parts"]["entities/M3OCUSMA.tmdl"]
    s = o["summary"]
    assert s["entity_types"] == o["parts"]["model.tmdl"].count("ref entity ")
    assert s["with_key"] == s["entity_types"]                                 # M3KEY1: before, entity_types - 2
    assert s["relationship_types"] == o["parts"].get("relationships.tmdl", "").count("relationship ")
    said = "\n".join(s["notes"])
    assert "bound to gold.fact_m3_oo" not in said and "Not related: m3_OOLINE" not in said   # nothing changed by gold
