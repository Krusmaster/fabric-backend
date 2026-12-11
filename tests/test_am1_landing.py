"""Round AM1 (backlog I-41), 30 November 2026: after-landing detection.

Each shape in tests/fixtures/landing/shapes.json is a synthetic schema (names only, from the packs' public names and the
change and system columns the repository cites). Detection reads the item type and the names, says the shape in plain
words, names the pack and the metadata file that fit it, reports ambiguous shapes as ambiguous, and changes nothing in
the plan. Also: plan_backend's answer and the Krusgraph item's review carry it (on the fake mirrored database of n201).
Not run against a real mirrored database, Datasphere replication, content package, Business Central or Dataverse landing.
"""
import json
from pathlib import Path

import pytest

from fabric_backend import landing
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "landing" / "shapes.json").read_text(encoding="utf-8"))


def schema(tables: dict) -> Schema:
    return Schema.from_information_schema([("dbo", t, c, "varchar", i) for t, cols in tables.items()
                                           for i, c in enumerate(cols, 1)], schema="dbo")


@pytest.mark.parametrize("name", sorted(FIXTURES["shapes"]))
def test_each_shape_is_named_in_plain_words(name):
    case = FIXTURES["shapes"][name]
    s = schema(case["tables"])
    p = plan(s)
    got = landing.detect(s, case["item_type"], p.pack, None)
    want = case["expect"]
    assert got is not None
    assert want["words"] in got["words"], got["words"]
    assert [x["shape"] for x in got["shapes"] if x["shape"] != "datasphere_replication"] == \
        [x for x in want["shapes"] if x != "datasphere_replication"]
    assert ("datasphere_replication" in want["shapes"]) == any(x["shape"] == "datasphere_replication" for x in got["shapes"])
    assert bool(got["ambiguous"]) is want["ambiguous"]
    assert ("Ambiguous:" in got["words"]) is want["ambiguous"]
    assert got.get("pack", {}).get("suggested") == want["pack"]
    kinds = [m["kind"] for m in ([got["metadata"]] if isinstance(got.get("metadata"), dict) else got.get("metadata") or [])]
    assert (kinds[0] if kinds else None) == want["metadata"]
    applied = want.get("applied", False)          # DV1: only Link to Fabric's ordinary-word Dataverse tables are applied
    assert got["applied"] is applied and got["note"] == (landing.NOTE_APPLIED if applied else landing.NOTE)


def test_the_hint_is_never_applied_the_plan_is_the_same():
    for case in FIXTURES["shapes"].values():
        s = schema(case["tables"])
        before = plan(s)
        landing.detect(s, case["item_type"], before.pack)
        after = plan(s)
        assert after.keys == before.keys
        assert [(r.source, r.source_cols, r.target, r.rule) for r in after.relationships] == \
            [(r.source, r.source_cols, r.target, r.rule) for r in before.relationships]


def test_a_plain_lakehouse_gets_no_hint():
    case = FIXTURES["plain_lakehouse"]
    assert landing.detect(schema(case["tables"]), case["item_type"]) is None


def test_a_mirror_keeps_the_tables_folder_unverified():
    case = FIXTURES["shapes"]["mirrored_sap_without_mandt"]
    got = landing.detect(schema(case["tables"]), case["item_type"], plan(schema(case["tables"])).pack)
    assert got["words"].startswith("These look like mirrored SAP tables without MANDT")
    assert landing.TABLES_LAYOUT in got["unverified"]
    assert "Unverified" in landing.TABLES_LAYOUT
    sap = next(x for x in got["shapes"] if x["shape"] == "sap")
    assert sap["client"] == "without"
    assert got["metadata"]["state"] == "optional" and "mirrored database has no Files area" in got["metadata"]["words"]


def test_csn_in_use_is_said():
    case = FIXTURES["shapes"]["datasphere_replication"]
    got = landing.detect(schema(case["tables"]), case["item_type"], None, {"keys": {"VBAK": ["VBELN"]}})
    assert got["metadata"] == {"kind": "CSN", "state": "in use",
                               "words": "A CSN file was read; its keys and links come first in the plan."}
    assert "replicated by an SAP Datasphere replication flow" in got["words"]


def test_cds_views_are_not_called_without_mandt():
    s = schema({"I_SalesDocument": ["SalesDocument", "SoldToParty", "SalesOrganization", "TotalNetAmount"],
                "I_SalesDocumentItem": ["SalesDocument", "SalesDocumentItem", "Product", "NetAmount"]})
    got = landing.detect(s, "Lakehouse", plan(s).pack)
    assert got and "without MANDT" not in got["words"] and "CDS views" in got["words"]


def test_content_package_unverified_and_pack_by_key_columns():
    case = FIXTURES["shapes"]["content_package"]
    got = landing.detect(schema(case["tables"]), case["item_type"], None)
    assert "What a particular content package creates is not documented here." in got["unverified"]
    assert got["pack"]["engine"] is None and "key columns" in got["pack"]["words"]


def test_detection_never_breaks_a_plan():
    class Broken:
        schema = None
    assert landing.for_plan(Broken(), "MirroredDatabase") is None


def test_no_vendor_product_names_in_the_module():
    text = (Path(landing.__file__)).read_text(encoding="utf-8") + json.dumps(FIXTURES)
    for word in ("BPS", "Business Process Solutions", "Striim", "BC2Fab", "Birds BI"):
        assert word not in text


# ------------------------------------------------------------------ in the answers ----------------------------------

def _hosted(monkeypatch, case: dict, item_type: str):
    """The hosted server over a fixture's tables (empty, in SQLite) as the given item type: no Fabric call."""
    import sqlite3
    from fabric_backend import server
    from fabric_backend.platforms.local import _sqlite_execute
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS [dbo]")
    for t, cols in case["tables"].items():
        con.execute(f"CREATE TABLE [dbo].[{t}] ({', '.join(f'[{c}] TEXT' for c in cols)})")
    run = _sqlite_execute(con)
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer fabric"})
    monkeypatch.setattr(server, "_workspace_id", lambda w, h: "ws")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, h: {"type": item_type, "id": "item", "displayName": src,
                                                                       "sql_host": "x", "sql_db": src})
    monkeypatch.setattr(server, "_lakehouse_csn", lambda *a, **k: None)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql")
    monkeypatch.setattr(server, "_execute_factory", lambda it, tok: run)
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", lambda execute, name: schema(case["tables"]))
    monkeypatch.setattr(server, "limiter", None)
    return server


@pytest.mark.parametrize("detail", ["summary", "full"])
def test_plan_backend_names_the_shape_of_the_sap_mirror(monkeypatch, detail):
    server = _hosted(monkeypatch, FIXTURES["shapes"]["mirrored_sap_without_mandt"], "MirroredDatabase")
    out = json.loads(server.plan_backend("ws", "sap_mirror", "dbo", detail=detail))
    assert out["landing"]["words"].startswith("These look like mirrored SAP tables without MANDT")
    assert out["landing"]["applied"] is False and out["landing"]["pack"]["engine"] == "sap"


def test_plan_backend_on_a_plain_lakehouse_has_no_landing(monkeypatch):
    server = _hosted(monkeypatch, FIXTURES["plain_lakehouse"], "Lakehouse")
    assert "landing" not in json.loads(server.plan_backend("ws", "shop", "dbo", detail="full"))


def test_the_review_names_the_shape_beside_the_sap_offer():
    from fabric_backend import workload_api
    case = FIXTURES["shapes"]["mirrored_sap_without_mandt"]
    p = plan(schema(case["tables"]))

    class Exec:
        source_item = {"type": "MirroredDatabase"}
    out = workload_api._with_source({}, p, Exec())
    assert out["source_kind"] == "MirroredDatabase" and out["sap"]["client_dropped"] is True
    assert out["landing"]["words"].startswith("These look like mirrored SAP tables without MANDT")
    assert out["landing"]["applied"] is False
