"""2026-12-24, rounds GUID2 and CORP1: GUID keys and GUID references behind KRUSGRAPH_GUID2 (fabric_backend/guid_keys.py),
and the trap corpus (tests/corpus/traps_corpus.py) with the switch off and on.

Off (the default), the plan is what it was before on every corpus of tests/f2_corpus.py, the trap corpus' known misses
included. On, the trap corpus' customers table is keyed by customer_guid (step "K2 GUID tie-break") and
orders.customer_guid -> customers is planned; no other corpus changes. Synthetic schemas only, no network, no Fabric.
"""
from __future__ import annotations

import json

import f2_corpus as corpus
import pytest

from fabric_backend import graphs, guid_keys
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

SWITCH = guid_keys.SWITCH


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)


def _schema(tables: dict[str, list[tuple[str, str]]]) -> Schema:
    return Schema.from_information_schema([("s", t, c, ty, i) for t, cols in tables.items() for i, (c, ty) in enumerate(cols, 1)], schema="s")


def _links(p) -> list[str]:
    return sorted(f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} [{r.rule}]" for r in p.relationships)


SHOP = {"customers": [("customer_guid", "uniqueidentifier"), ("customer_no", "nvarchar"), ("name", "nvarchar")],
        "orders": [("order_id", "int"), ("customer_guid", "uniqueidentifier"), ("total", "decimal")]}


# ------------------------------------------------------------------ the switch ---------------------------------------

def test_the_switch_is_off_unless_set():
    assert guid_keys.enabled({}) is False
    assert guid_keys.enabled({SWITCH: ""}) is False
    assert guid_keys.enabled({SWITCH: "0"}) is False
    assert guid_keys.enabled({SWITCH: "off"}) is False
    for v in ("1", "true", "Yes", " on "):
        assert guid_keys.enabled({SWITCH: v}) is True


def test_off_the_plan_is_as_before_and_carries_nothing_new(off):
    p = plan(_schema(SHOP))
    assert p.keys["customers"] == (["customer_no"], "K2")
    assert _links(p) == []
    assert not hasattr(p, "guid_keys")
    assert "GUID" not in p.summary()


# ------------------------------------------------------------------ the steps, switch on -----------------------------

def test_tie_break_makes_the_guid_column_the_key_when_others_point_at_it(on):
    p = plan(_schema(SHOP))
    assert p.keys["customers"] == (["customer_guid"], "K2")
    assert _links(p) == ["orders.customer_guid -> customers.customer_guid [R2]"]
    rep = p.guid_keys
    assert [x["step"] for x in rep["keys"]] == ["K2 GUID tie-break"]
    assert rep["keys"][0]["instead_of"] == ["customer_no"]
    assert rep["alternate"] == {"customers": ["customer_no"]}
    assert "1 tie-break(s) to a GUID key" in p.summary()


def test_the_k2_column_stays_the_key_when_it_is_pointed_at_and_the_guid_link_is_extended(on):
    s = _schema({**SHOP, "invoices": [("invoice_id", "int"), ("customer_no", "nvarchar")]})
    p = plan(s)
    assert p.keys["customers"] == (["customer_no"], "K2")
    assert "invoices.customer_no -> customers.customer_no [R1]" in _links(p)
    assert not any(r.source == "orders" and r.target == "customers" for r in p.relationships)
    ext = [e for e in p.extended if e.source == "orders"]
    assert [(e.source_cols, e.target, e.target_cols, e.kind, e.rule) for e in ext] == [(["customer_guid"], "customers", ["customer_guid"], "unique", "R1")]
    assert p.guid_keys["alternate"] == {"customers": ["customer_guid"]}
    assert p.guid_keys["keys"][0]["step"] == "K2 GUID alternate key"


def test_suggest_offers_the_alternate_guid_key_only_with_the_switch_on(monkeypatch):
    s = _schema({**SHOP, "invoices": [("invoice_id", "int"), ("customer_no", "nvarchar")]})
    monkeypatch.delenv(SWITCH, raising=False)
    off = [(c["source"], c["source_cols"], c["target"], c["target_cols"]) for c in graphs.candidates(plan(s))]
    monkeypatch.setenv(SWITCH, "1")
    got = [(c["source"], c["source_cols"], c["target"], c["target_cols"]) for c in graphs.candidates(plan(s))]
    want = ("orders", ["customer_guid"], "customers", ["customer_guid"])
    assert want not in off and want in got
    assert [x for x in got if x != want] == off


def test_a_table_no_other_name_keys_is_keyed_by_its_guid_column(on):
    s = _schema({"devices": [("device_uuid", "uniqueidentifier"), ("label", "nvarchar")],
                 "readings": [("reading_id", "int"), ("device_uuid", "uniqueidentifier"), ("value", "decimal")]})
    p = plan(s)
    assert p.keys["devices"] == (["device_uuid"], "K2")
    assert p.guid_keys["keys"][0]["step"] == "K2 GUID key"
    assert _links(p) == ["readings.device_uuid -> devices.device_uuid [R2]"]


def test_r1_guid_links_another_spelling_of_the_guid_name(on):
    s = _schema({"customers": [("customer_guid", "uniqueidentifier"), ("name", "nvarchar")],
                 "orders": [("order_id", "int"), ("customer_uuid", "varchar"), ("total", "decimal")]})
    p = plan(s)
    assert p.keys["customers"] == (["customer_guid"], "K2")
    assert _links(p) == ["orders.customer_uuid -> customers.customer_guid [R1]"]
    assert "GUID2" in p.relationships[0].note
    assert p.guid_keys["links"][0]["applied"] is True


def test_r1_guid_does_not_link_a_number_and_does_not_touch_rowguid(on):
    s = _schema({"customers": [("customer_guid", "uniqueidentifier"), ("rowguid", "uniqueidentifier"), ("name", "nvarchar")],
                 "orders": [("order_id", "int"), ("customer_uuid", "int"), ("rowguid", "uniqueidentifier")]})
    p = plan(s)
    assert p.keys["customers"] == (["customer_guid"], "K2")
    assert p.keys["orders"] == (["order_id"], "K2")
    assert _links(p) == []                                     # an int is not a GUID; rowguid names no table


def test_declared_and_caller_keys_are_never_touched(on):
    p = plan(_schema(SHOP), keys={"customers": ["customer_no"]})
    assert p.keys["customers"] == (["customer_no"], "K1")
    assert p.guid_keys["keys"] == []


# ------------------------------------------------------------------ the corpus, off and on ---------------------------

@pytest.fixture(scope="module")
def guid2():
    return {n: corpus.run_guid2(n) for n in corpus.ORDER}


def test_the_off_and_on_numbers_are_the_expected_ones(guid2):
    assert json.loads(json.dumps(guid2, ensure_ascii=False)) == corpus.expected_guid2()


def test_the_switch_changes_the_trap_corpus_only(guid2):
    changed = sorted(n for n, r in guid2.items() if r["off"] != r["on"] or "plan_on" in r)
    assert changed == ["traps"]


def test_the_trap_corpus_off_keeps_its_known_misses(guid2):
    off = guid2["traps"]["off"]
    assert (off["links_true"], off["links_found"], off["links_missed"], off["links_wrong"]) == (9, 7, 2, 1)
    assert off["links_missed_list"] == ["invoices.ref_no -> orders", "orders.customer_guid -> customers"]
    assert off["links_wrong_list"] == ["returns.order_id -> orders"]
    assert off["keys_wrong_list"] == ["customers"]
    exp = corpus.expected("traps")
    assert exp["plan"]["keys"]["customers"] == {"columns": ["customer_no"], "rule": "K2"}
    assert exp["plan"]["keys"]["shipment_lines"] == {"columns": ["shipment_id", "order_id", "line_no"], "rule": "K6"}
    assert exp["row_results"]["links"]["order_lines.product_id -> products"].startswith("18 of 600 rows (3.0%) point at nothing")
    assert exp["row_results"]["links"]["returns.order_id -> orders"].startswith("60 of 60 rows (100.0%) point at nothing")


def test_the_trap_corpus_on_finds_the_guid_link(guid2):
    r = guid2["traps"]
    on = r["on"]
    assert (on["links_true"], on["links_found"], on["links_missed"], on["links_wrong"]) == (9, 8, 1, 1)
    assert on["links_missed_list"] == ["invoices.ref_no -> orders"]          # T5b: the name says nothing; suggest_relationships has it
    assert on["links_wrong_list"] == ["returns.order_id -> orders"]          # T5a: planned by name, validate_plan counts 60 of 60 orphans
    assert on["keys_wrong_list"] == [] and on["keys_right"] == 10
    assert r["plan_on"]["keys"]["customers"] == {"columns": ["customer_guid"], "rule": "K2"}
    assert "orders.customer_guid -> customers.customer_guid [R2]" in r["plan_on"]["links"]
    assert r["guid_keys"]["keys"][0]["step"] == "K2 GUID tie-break"
    assert r["row_results_on"]["links"]["orders.customer_guid -> customers"] == "holds for all 300 rows with a value"


def test_the_scores_page_shows_the_switch_off_and_on():
    md = (corpus.ROOT / "docs" / "SCORES.md").read_text(encoding="utf-8")
    assert "## GUID keys and references, with the switch off and on" in md
    assert "| Trap corpus, ten tables and seven traps (`traps`) | 9 | 7 / 2 / 1 | 8 / 1 / 1 | 9 / 10 |" in md
    js = json.loads((corpus.ROOT / "docs" / "scores.json").read_text(encoding="utf-8"))
    assert js["guid2"]["switch"] == SWITCH
    assert [c["name"] for c in js["guid2"]["corpora"]] == list(corpus.ORDER)


@pytest.mark.parametrize("name", sorted(p.stem for p in corpus.FIXTURES.glob("*.json")))
def test_no_schema_fixture_plans_differently_with_the_switch_on(monkeypatch, name):
    """The public schema fixtures (names only): the same keys, links and summary with the switch on as off."""
    import test_inference_quality as q
    s = q.names_only(q.load(name))
    monkeypatch.delenv(SWITCH, raising=False)
    a = plan(s)
    monkeypatch.setenv(SWITCH, "1")
    b = plan(s)
    assert a.keys == b.keys and _links(a) == _links(b) and a.ambiguous == b.ambiguous and a.summary() == b.summary()
    assert [(e.source, e.target) for e in a.extended] == [(e.source, e.target) for e in b.extended]
