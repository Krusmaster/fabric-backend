"""Round APFIX1: the map's "What was counted" says the links as the Plan stage does (APPOL2).

On the synthetic SAP demo (sap_demo36) the summary said "Links 32 of 34 hold; 1 fail, 1 without rows", the plan's links
and the SAP pack's joins with a condition together, while the Plan stage said "Links in the plan: 23 of 24 hold, 1 fails.
Joins the SAP pack lists with a condition: 9 of 10 hold, 1 has no rows to check.". The state now carries the two parts
(checks.link_parts, version 2 only) and studio.js says them in those words; the browser check is in
tests/test_vl6_split_agent.py (test_browser_the_counted_checks_show_with_their_rule).
"""
from __future__ import annotations

import pytest

from fabric_backend import demo, evidence, review, sap_demo36, seed, studio_state as ss
from fabric_backend.infer import plan

AT = "2026-12-13T09:00Z"


def _state(schema, execute, source, version=2):
    p = plan(schema)
    v = evidence.validate(p, execute, max_items=200)
    rv = review.build(p, plan(schema), source, checks=v, checked_at=AT)
    return ss.build(p, rv, validation=v, product="x", version=version)


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo36.sqlite(indexed=True)
    return _state(s, execute, {"platform": "lakehouse", "source": "sap_lh", "schema": "sap"})


def test_the_state_says_the_links_in_two_parts_in_the_plan_stages_words(sap):
    parts = sap["checks"]["link_parts"]
    assert [(x["name"], x["holds"], x["total"], x["fails"], x["no_rows"], x["not_counted"]) for x in parts] == [
        ("Links in the plan", 23, 24, 1, 0, 0), ("Joins the SAP pack lists with a condition", 9, 10, 0, 1, 0)]
    plan_line = next(s for s in sap["stages"] if s["id"] == "plan")["line"]
    assert plan_line.endswith(" ".join(f"{x['name']}: {x['said']}." for x in parts))
    links = sap["checks"]["links"]                      # the parts add up to counts.summary's links, no count of its own
    assert sum(x["total"] for x in parts) == links["total"] and sum(x["holds"] for x in parts) == links["holds"]


def test_no_parts_without_joins_with_a_condition_and_none_in_version_1():
    shop = _state(seed.schema("shop"), demo._demo_db(), {"platform": "lakehouse", "source": "demo_lh", "schema": "shop"})
    assert "link_parts" not in shop["checks"]
    s, execute = sap_demo36.sqlite(indexed=True)
    one = _state(s, execute, {"platform": "lakehouse", "source": "sap_lh", "schema": "sap"}, version=1)
    assert "link_parts" not in one["checks"]


def test_link_parts_words():
    links = {"total": 8, "holds": 7, "in_plan": 6, "extended": 2,
             "sentence": "7 of 8 hold, 1 not counted (6 in the plan, 2 other joins with a condition)"}
    assert ss.link_parts(links, [{"kind": "extended link", "state": "not_counted"}]) == [
        {"name": "Links in the plan", "total": 6, "holds": 6, "fails": 0, "no_rows": 0, "not_counted": 0, "said": "6 of 6 hold"},
        {"name": "Other joins with a condition", "total": 2, "holds": 1, "fails": 0, "no_rows": 0, "not_counted": 1,
         "said": "1 of 2 hold, 1 not counted"}]
    assert ss.link_parts({**links, "extended": 0}, []) == []
    assert ss.link_parts({"total": 0}, []) == []


def test_studio_js_reads_the_parts():
    js = (ss.__file__.rsplit("/", 1)[0] + "/static/studio/studio.js")
    text = open(js, encoding="utf-8").read()
    assert "c.link_parts" in text and "p.name + ': ' + said" in text
