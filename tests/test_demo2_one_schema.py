"""Round DEMO2 (21 December 2026): multi_system_demo.sqlite over one schema counts rows.

Before this round, `multi_system_demo.sqlite(data={"m3": ...})` combined the one schema alone: the Schema was named `m3`
and its tables `m3.OCUSMA`, which Dialect.table quotes as `[m3].[m3.OCUSMA]`, so every counting statement failed
(`no such table: m3.m3.OCUSMA`) and the row profile counted nothing; the plan then looked like the names-only plan.
What must hold now, on the demo's synthetic rows only:
- one schema alone is read as a one-schema read gives it (tables keyed by their own name), and its statements count rows;
- each of the four schemas alone gives the same per-table row and key counts as the same tables in the four-system demo;
- a statement naming a table the demo does not have is an error (DemoTableMissing, listed on execute.missing), and a
  Schema whose names do not resolve is refused before any plan is made over it;
- the hosted plan_backend and validate_plan (row profile on) over the `m3` schema alone give the numbers
  docs/XSYS1-DESIGN.md and docs/M3-PACK-DESIGN.md quote.

Infor M3, Salesforce, Microsoft Dynamics 365 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is
independent.
"""
from __future__ import annotations

import json

import pytest
from fixtures import multi_system as F

from fabric_backend import evidence, infer
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import workload_api as W
from fabric_backend.dialects import TSQL


def _alone(name: str):
    return demo.sqlite(data={name: demo.tables()[name]})


def _rows(s, ex) -> dict[str, int]:
    return {t.name: ex(f"SELECT COUNT(*) AS n FROM {TSQL.table(s.schema, t.name)}")[0]["n"] for t in s}


def test_one_schema_is_read_as_one_schema_and_counts_rows():
    s, ex = _alone("m3")
    assert s.schema == "m3" and sorted(t.name for t in s) == ["OCUSMA", "OOHEAD", "OOLINE"]
    assert TSQL.table(s.schema, "OCUSMA") == "[m3].[OCUSMA]"
    assert _rows(s, ex) == {"OCUSMA": 49, "OOHEAD": 68, "OOLINE": 146}
    p = infer.plan(s, execute=ex, profile=True)
    assert p.profile.get("failed", 0) == 0
    assert "not_checked" not in p.profile and p.profile["keys_counted"] == 3 and ex.missing == []


@pytest.mark.parametrize("name", demo.SCHEMAS)
def test_each_schema_alone_counts_what_the_four_system_demo_counts(name):
    s4, ex4 = demo.sqlite()
    s1, ex1 = _alone(name)
    four = {k.split(".", 1)[1]: n for k, n in _rows(s4, ex4).items() if k.startswith(name + ".")}
    assert _rows(s1, ex1) == four == {k.split(".", 1)[1]: n for k, n in demo.counts().items() if k.startswith(name + ".")}
    k4 = infer.plan(s4, execute=ex4, profile=True).profile["key_counts"]
    k1 = infer.plan(s1, execute=ex1, profile=True).profile["key_counts"]
    assert k1, name
    for table, c in k1.items():
        assert k4.get(f"{name}.{table}") == c, (name, table)
    assert ex1.missing == [] and ex4.missing == []


def test_the_m3_schema_alone_gives_the_keys_and_link_of_the_four_system_demo():
    s, ex = _alone("m3")
    p = infer.plan(s, execute=ex, profile=True)
    assert {t: (k[0], k[1]) for t, k in p.keys.items()} == {
        "OCUSMA": (["CONO", "CUNO"], "K6"), "OOHEAD": (["CONO", "ORNO"], "K6"), "OOLINE": (["CONO", "ORNO", "PONR"], "K6")}
    assert [(r.source, r.source_cols, r.target, r.rule) for r in p.relationships] == [("OOLINE", ["CONO", "ORNO"], "OOHEAD", "R6")]
    assert [(r["source"], r["target"], r["rule"]) for r in p.proposed] == [("OOHEAD", "OCUSMA", "R6")]
    v = evidence.validate(p, ex, max_items=200)
    assert v["summary"] == "3 of 3 keys unique, 1 of 1 relationships hold without orphans"
    names_only = infer.plan(s)
    assert names_only.keys == {} and names_only.relationships == [] and sorted(names_only.keyless) == ["OCUSMA", "OOHEAD", "OOLINE"]


def test_a_missing_table_is_an_error_not_an_empty_answer():
    s, ex = _alone("m3")
    with pytest.raises(demo.DemoTableMissing, match="m3.m3.OCUSMA"):
        ex("SELECT COUNT(*) AS n FROM [m3].[m3.OCUSMA]")
    assert ex.missing == ["m3.m3.OCUSMA"]
    with pytest.raises(demo.DemoTableMissing):
        ex("SELECT COUNT(*) AS n FROM [m3].[MITMAS]")
    from fabric_backend.multi_schema import combine
    old = combine([s])                                       # the shape the helper returned before DEMO2
    p = infer.plan(old, execute=ex, profile=True)            # the engine answers "not counted"; the demo lists every one
    assert p.profile["failed"] == 3 and p.profile["keys_counted"] == 0
    assert sorted(set(ex.missing) - {"m3.MITMAS"}) == ["m3.m3.OCUSMA", "m3.m3.OOHEAD", "m3.m3.OOLINE"]


def test_a_schema_whose_names_do_not_resolve_is_refused(monkeypatch):
    from fabric_backend import multi_schema
    real = multi_schema.combine
    monkeypatch.setattr(multi_schema, "combine", lambda schemas: real(schemas[:1]))    # the pre-DEMO2 shape: `m3`, `m3.OCUSMA`
    with pytest.raises(demo.DemoTableMissing, match="m3.m3."):
        demo.sqlite(data={"m3": demo.tables()["m3"], "ebs": demo.tables()["ebs"]})


@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def test_hosted_plan_backend_and_validate_plan_on_the_m3_schema_alone(fixture_api):
    p = json.loads(S.plan_backend(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema="m3", detail="full"))
    assert "error" not in p, p
    keys = {t: (k["columns"], k["rule"]) for t, k in p["keys"].items()} if isinstance(next(iter(p["keys"].values())), dict) \
        else {t: (k[0], k[1]) for t, k in p["keys"].items()}
    assert keys == {"OCUSMA": (["CONO", "CUNO"], "K6"), "OOHEAD": (["CONO", "ORNO"], "K6"),
                    "OOLINE": (["CONO", "ORNO", "PONR"], "K6")}
    v = json.loads(S.validate_plan(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema="m3", max_items=200, profile=True,
                                   detail="full"))
    assert "error" not in v, v
    assert v["summary"] == "Keys: 3 of 3 hold. Links: 1 of 1 holds.", v["summary"]
    assert [(t["table"], t["rows"]) for t in v["column_profile"]["tables"]] == [("OCUSMA", 49), ("OOHEAD", 68), ("OOLINE", 146)]
    assert v["coverage"]["headline"].startswith("3 tables: 3 with a counted key, 0 with a key by name only, 0 without a key")
