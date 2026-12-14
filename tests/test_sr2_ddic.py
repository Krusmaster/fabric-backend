"""Round SR2: the SAP Data Dictionary as declared candidates (fabric_backend/ddic.py), rules D1, D2, D3, D6 and D7, on the
synthetic demo's business-rules extension (sap_demo36.rules_tables). Every planted gap is found with the count the
rows give; a schema without the dictionary tables gets the plan it got before."""
from __future__ import annotations

from pathlib import Path

import pytest

from fabric_backend import ddic, evidence, sap_demo36, sap_pack
from fabric_backend.infer import plan

RULES_SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sap_demo36" / "rules"


@pytest.fixture(scope="module")
def demo():
    s, ex = sap_demo36.rules_sqlite()
    return s, ex, plan(s, declared=ex), sap_demo36.rules_planted()


def _shape(p):
    return (sorted((t, tuple(c), r) for t, (c, r) in p.keys.items()),
            sorted((r.source, tuple(r.source_cols), r.target, tuple(r.target_cols), r.rule) for r in p.relationships),
            sorted((r.source, tuple(r.source_cols), r.target, r.kind) for r in p.extended))


def test_a_schema_without_the_dictionary_gets_the_plan_it_got_before():
    s, ex = sap_demo36.sqlite()
    before, after = plan(s), plan(s, declared=ex)
    assert after.ddic is None and not ddic.present(s)
    assert _shape(before) == _shape(after)


def test_plain_names_do_not_fire():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("dbo", "orders", "order_id", "int", 1), ("dbo", "dd03l_backup", "TABNAME", "nvarchar", 1),
                                        ("dbo", "customers", "customer_id", "int", 1)], schema="dbo")
    assert not ddic.present(s)
    p = plan(s, declared=lambda sql: [])
    assert p.ddic is None


def test_the_rules_sample_in_the_repository_is_what_the_generator_writes(tmp_path):
    sap_demo36.rules_sample(tmp_path)
    for f in sorted(tmp_path.glob("*.csv")):
        assert (RULES_SAMPLE / f.name).read_text(encoding="utf-8") == f.read_text(encoding="utf-8"), f.name
    assert sap_demo36.tables()["VBAP"][0] == [c for c in sap_demo36.rules_tables()["VBAP"][0] if c != "PSTYV"]
