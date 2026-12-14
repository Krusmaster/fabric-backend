"""The SAP pack: its files are valid and consistent, it recognises SAP tables however they are named, and the
exports built from it follow the formats they claim (Data API builder against its own published schema)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fabric_backend import exports, sap_pack
from fabric_backend.infer import plan
from fabric_backend.schema import Schema
from tests import sap_support

FILES = sorted((sap_pack.PACKS).glob("*/*.json"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_pack_file_follows_the_schema(path):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft7Validator.check_schema(schema)
    errors = sorted(jsonschema.Draft7Validator(schema).iter_errors(json.loads(path.read_text(encoding="utf-8"))), key=str)
    assert not errors, "\n".join(f"{'/'.join(map(str, e.path))}: {e.message}" for e in errors)


def test_the_merged_pack_is_consistent():
    assert sap_pack.problems(sap_pack.load("sap")) == []


def test_every_claim_has_a_source_and_every_client_specific_key_starts_with_the_client():
    p = sap_pack.load()
    views = {n for n, t in p["tables"].items() if t.get("source_name")}       # n230: a CDS view lists no client field
    for t in p["tables"].values():
        assert t["sources"], t["name"]
        assert (t["key"][0] in sap_pack.CLIENT_COLUMNS) == (t["name"] not in views), t["name"]
    for r in p["relationships"]:
        assert r["sources"], r
        assert (r["source"] in views) == (r["target"] in views), r               # a view is never joined to a table
        assert (r["source_cols"][0] in sap_pack.CLIENT_COLUMNS and r["target_cols"][0] in sap_pack.CLIENT_COLUMNS) == (r["source"] not in views), r


def test_no_customer_specific_tables():
    names = list(sap_pack.load()["tables"])
    assert not [n for n in names if n[:1] in "ZY"]


@pytest.mark.parametrize("name,expected", [("VBAK", "VBAK"), ("vbak", "VBAK"), ("sap_vbak", "VBAK"), ("SAP_VBAK", "VBAK"),
                                           ("bronze.sap_vbak", "VBAK"), ("stg_sap_vbap", "VBAP"), ("raw_T001", "T001"),
                                           ("orders", "ORDERS")])
def test_table_names(name, expected):
    assert sap_pack.table_name(name) == expected


def test_a_schema_without_sap_tables_does_not_match():
    from fabric_backend import seed
    assert sap_pack.match(seed.schema()) is None


# ---------------------------------------------------------------- exports

def _dab_schema():
    return json.loads((Path(__file__).parent / "fixtures" / "dab" / "dab.draft.schema.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("dab2", [False, True])
def test_dab_config_follows_the_published_schema(dab2):
    jsonschema = pytest.importorskip("jsonschema")
    cfg = exports.dab_config(plan(sap_support.schema()), dab2=dab2)
    errors = list(jsonschema.Draft7Validator(_dab_schema()).iter_errors(cfg))
    assert not errors, [e.message for e in errors][:5]
    assert cfg["data-source"]["database-type"] == "dwsql"
    for e in cfg["entities"].values():
        assert ("fields" in e) == dab2 and ("key-fields" in e["source"]) != dab2       # never both: DAB 2.0 refuses it


def test_dab_relationships_go_both_ways():
    from fabric_backend import seed
    cfg = exports.dab_config(plan(seed.schema()))
    rels = [(n, r["cardinality"], r["target.entity"]) for n, e in cfg["entities"].items() for r in e.get("relationships", {}).values()]
    assert any(c == "one" for _, c, _ in rels) and any(c == "many" for _, c, _ in rels)
    for e in cfg["entities"].values():
        for r in e.get("relationships", {}).values():
            assert r["target.entity"] in cfg["entities"] and len(r["source.fields"]) == len(r["target.fields"])


def test_krusgraph_plan_round_trips():
    from fabric_backend import seed
    p = plan(seed.schema())
    out = exports.krusgraph_plan(p)
    again = plan(seed.schema(), keys=out["keys"], confirmed=[{k: v for k, v in c.items() if k != "rule"} for c in out["confirmed"]])
    assert {r.key for r in again.relationships} == {r.key for r in p.relationships}


# ---------------------------------------------------------------- sap_pack_draft
