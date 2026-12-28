"""SWALL3: the knowledge packs an operator switch turns on have a manifest, held to what tests/test_pack_manifest.py holds
the others to. The switches are on only inside each test, so this runs in a plain CI run; rows are synthetic."""
from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from fabric_backend import data_product_catalog, evidence, gated_pack_demos, pack_manifest as pm, packs_together, sap_pack
from fabric_backend.infer import plan
from tests import test_pack_manifest as same

ROOT = Path(__file__).resolve().parents[1]
SWITCH = {"sie4": "KRUSGRAPH_SIE4", "bank_files": "KRUSGRAPH_BANK_FILES", "peppol_bis3": "KRUSGRAPH_PEPPOL",
          "zendesk": "KRUSGRAPH_SERVICE_DESKS", "fortnox": "KRUSGRAPH_FORTNOX_PAYMENTS",
          **dict.fromkeys(("odoo", "stripe", "woocommerce", "dolibarr"), "KRUSGRAPH_SOURCE_CARDS3")}      # SYS5: one switch, four packs
CHECKS = [same.test_the_manifest_follows_the_schema,
          same.test_every_rule_in_the_pack_files_has_a_row_in_the_manifest_and_the_other_way_round,
          same.test_the_file_is_in_the_canonical_layout_and_regenerating_changes_nothing,
          same.test_the_sources_say_what_was_read_and_nothing_is_reviewed_yet,
          same.test_the_fixtures_build_and_the_pack_recognises_every_fixture_table,
          same.test_the_benchmark_facit_and_the_candidate_relationships_agree]


@pytest.fixture
def only(monkeypatch):
    for flag in SWITCH.values():
        monkeypatch.delenv(flag, raising=False)
    return lambda pack: monkeypatch.setenv(SWITCH[pack], "1")


def test_every_pack_folder_in_the_package_is_one_of_these_or_read_with_every_switch_off(only):
    """A new pack behind a switch fails here until it has a manifest and a line in SWITCH."""
    folders = {p.parent.name for p in (ROOT / "fabric_backend").rglob("*.json")
               if p.parent.parent.name in ("packs", "gated_packs")}
    assert folders == set(SWITCH) | {p.name for p in sap_pack.PACKS.iterdir() if p.is_dir()}
    assert not set(SWITCH) & set(sap_pack.available()) and not set(SWITCH) & set(pm.available())
    for pack in dict(zip(SWITCH.values(), SWITCH)).values():        # one pack per switch turns every switch on
        only(pack)
    assert set(packs_together.gated_packs()) == set(SWITCH) <= set(pm.available())


@pytest.mark.parametrize("check", CHECKS, ids=lambda f: f.__name__.removeprefix("test_"))
@pytest.mark.parametrize("pack", SWITCH)
def test_the_manifest_passes_what_the_other_packs_pass(only, pack, check):
    only(pack)
    check(pack)


@pytest.mark.parametrize("pack", SWITCH)
def test_the_module_files_follow_the_pack_schema(only, pack):
    """The Fortnox file named its columns as the API does (CustomerNumber), which the schema refuses."""
    jsonschema = pytest.importorskip("jsonschema")
    only(pack)
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    for f in sap_pack.pack_dir(pack).glob("*.json"):
        errors = list(jsonschema.Draft7Validator(schema).iter_errors(json.loads(f.read_text(encoding="utf-8"))))
        assert errors == [], [e.message for e in errors]


@pytest.mark.parametrize("pack", SWITCH)
def test_the_rows_hold_what_the_fixture_says(only, pack):
    """Counted, not read from the pack: the keys are unique, no link has an orphan, and the plan has the facit's links."""
    only(pack)
    fx = pm.load(pack)["fixtures"]
    mod = importlib.import_module(fx["module"])
    assert mod is gated_pack_demos
    expected, tables = getattr(mod, fx["expected"]), getattr(mod, fx["tables"])()
    assert sum(len(rows) for _, _, rows in tables.values()) == expected["rows"]
    schema, execute = getattr(mod, fx["sqlite"])()
    p = plan(schema)
    assert p.pack["pack"] == pack
    v = evidence.validate(p, execute)
    assert all(k["verdict"].startswith("unique in all ") for k in v["keys"]) and len(v["keys"]) == len(tables)
    assert {(r["source"], *r["columns"]): r["orphans"] for r in v["relationships"] if r["orphans"]} == expected["orphans"]
    empty = [(r["source"], r["columns"][-1]) for r in v["relationships"] if not r["rows_with_value"]]
    assert empty == expected["no_value"]
    facit = json.loads((ROOT / fx["facit"]).read_text(encoding="utf-8"))[fx["facit_set"]]["relationships"]
    assert (sorted((r["source"], r["columns"], r["target"], r["target_columns"]) for r in v["relationships"])
            == sorted((r["source"], r["source_cols"], r["target"], r["target_cols"]) for r in facit))


def test_a_pack_without_traps_is_written_and_read_as_an_empty_list(only):
    yaml = pytest.importorskip("yaml")
    only("fortnox")
    text = pm.path("fortnox").read_text(encoding="utf-8")
    assert "\ntraps: []\n" in text and pm.load("fortnox")["traps"] == [] == yaml.safe_load(text)["traps"]


@pytest.mark.parametrize("pack", SWITCH)
def test_the_manifest_is_read_the_same_with_and_without_a_yaml_library(only, pack):
    yaml = pytest.importorskip("yaml")
    only(pack)
    assert pm.load(pack) == yaml.safe_load(pm.path(pack).read_text(encoding="utf-8"))


def test_the_data_product_mapping_does_not_change_with_the_switches(only):
    for pack in dict(zip(SWITCH.values(), SWITCH)).values():        # one pack per switch turns every switch on
        only(pack)
    assert data_product_catalog.mapping_problems(data_product_catalog.load_mapping()) == []
