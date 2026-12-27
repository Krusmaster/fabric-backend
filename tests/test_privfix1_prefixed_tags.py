"""2026-12-27, round PRIVFIX1: a catalog tag with a leading prefix (`classification: pii`, `class.pii`) is read as the
same tag without it, for the kinds P1-P6 and for the words that only say personal data (finding of round TESTGAP2).

The tags are invented and Databricks is mocked at its REST API (tests/databricks_support.py), as in
tests/test_databricks.py; nothing calls a catalog or Fabric. The cases: the prefixed and unprefixed forms give the same
finding, tags that name no personal data still flag nothing, sample_rows masks a column tagged this way, the metric
view draft leaves it out, and a source without tags answers as before.
"""
from __future__ import annotations

import json

import pytest

import databricks_support as dx
from fabric_backend import mcp_server, privacy
from fabric_backend.platforms import databricks as adapter

AUTH = (dx.HOST, lambda: {"Authorization": "Bearer test-only"})


# ------------------------------------------------------------------ classify_tags --------------------------------------

def _same_finding(prefixed: dict, plain: dict) -> None:
    a, b = privacy.classify_tags(prefixed), privacy.classify_tags(plain)
    assert a is not None and b is not None and (a["rule"], a["what"]) == (b["rule"], b["what"]), (prefixed, a, plain, b)
    assert a["tag"] in a["why"]


@pytest.mark.parametrize("prefixed, plain", [
    ({"classification": "pii"}, {"pii": ""}),
    ({"class.pii": ""}, {"pii": ""}),
    ({"class.pii": "true"}, {"pii": "true"}),
    ({"Classification": "PII"}, {"PII": ""}),
    ({"classification": "personal_data"}, {"personal_data": ""}),
    ({"class.gdpr": ""}, {"gdpr": ""}),
    ({"data_classification": "personuppgift"}, {"personuppgift": ""}),
    ({"class.personally_identifiable_information": ""}, {"personally_identifiable_information": ""}),
])
def test_a_prefixed_generic_tag_is_flagged_as_the_tag_without_the_prefix(prefixed, plain):
    _same_finding(prefixed, plain)
    assert privacy.classify_tags(prefixed)["rule"] == "tag"


@pytest.mark.parametrize("prefixed, plain", [
    ({"classification": "email"}, {"pii": "email"}),
    ({"class.email_address": ""}, {"email_address": ""}),
    ({"classification": "phone"}, {"pii": "phone"}),
    ({"class.ssn": ""}, {"pii": "ssn"}),
    ({"classification": "birth_date"}, {"pii": "birth_date"}),
    ({"class.location": ""}, {"pii": "location"}),
])
def test_a_prefixed_kind_keeps_its_rule(prefixed, plain):
    _same_finding(prefixed, plain)


@pytest.mark.parametrize("tags", [
    {"classification": "public"}, {"classification": "confidential"}, {"data_classification": "confidential"},
    {"class": "true"}, {"classification": ""}, {"class.data": ""}, {"sensitivity": "pii"}, {"owner": "pii-team"},
    {"classification": "ip_address"},
])
def test_prefixed_tags_that_name_no_personal_data_still_flag_nothing(tags):
    assert privacy.classify_tags(tags) is None


@pytest.mark.parametrize("tags, label", [
    ({"pii": "true"}, "pii=true"), ({"PII": None}, "PII"), ({"gdpr": "yes"}, "gdpr=yes"),
    ({"personal_data": ""}, "personal_data"), ({"pii": "ip_address"}, "pii=ip_address"),
])
def test_the_unprefixed_forms_answer_as_before(tags, label):
    assert privacy.classify_tags(tags) == {"rule": "tag", "what": "personal data, by a catalog tag",
                                           "why": f"the catalog tags the column {label!r}", "tag": label}


# ------------------------------------------------------------------ sample_rows and drafts on Databricks ---------------

@pytest.fixture
def workspace(monkeypatch):
    import requests
    fake = dx.FakeDatabricks()
    for verb in ("get", "post", "put"):
        monkeypatch.setattr(requests, verb, getattr(fake, verb))
    monkeypatch.setattr(adapter, "sdk_auth", lambda host=None, profile=None: AUTH)
    monkeypatch.setenv("KRUSGRAPH_PLATFORM", "databricks")
    monkeypatch.setenv("DATABRICKS_CATALOG", dx.CATALOG)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", dx.WAREHOUSE)
    monkeypatch.setenv("DATABRICKS_HOST", dx.HOST)
    monkeypatch.delenv("FABRIC_ODBC", raising=False)
    return fake


def call(tool, **kw):
    return json.loads(getattr(mcp_server, tool)(**kw))


def _tag(table, column, name, value):
    return {"table_name": table, "column_name": column, "tag_name": name, "tag_value": value}


@pytest.mark.parametrize("name, value", [("classification", "pii"), ("class.pii", None)])
def test_sample_rows_masks_a_column_with_a_prefixed_generic_tag(workspace, name, value):
    workspace.tags = [_tag("orders", "order_date", name, value)]
    out = call("sample_rows", table="orders", schema="shop", n=2)
    flagged = {f["column"]: f for f in out["personal_data"]["columns"]}
    assert flagged["order_date"]["rule"] == "tag" and flagged["order_date"]["tag"].startswith(name)
    assert {r["order_date"] for r in out["rows"]} == {"***"} and len(out["rows"]) == 2
    shown = call("sample_rows", table="orders", schema="shop", n=2, show_personal_data=True)
    assert "***" not in {r["order_date"] for r in shown["rows"]}


def _metric_fields(out, fact):
    return {v["fact"]: v for v in out["views"]}[fact]["fields"]


def test_the_metric_view_draft_leaves_out_a_column_with_a_prefixed_generic_tag(workspace):
    plain = call("databricks_metric_view_draft", schema="shop")
    workspace.tags = [_tag("orders", "order_date", "classification", "pii")]
    out = call("databricks_metric_view_draft", schema="shop")
    omitted = {(o["table"], o["column"]): o for o in out["personal_data"]["omitted"]}
    assert omitted[("orders", "order_date")]["rule"] == "tag"
    assert ("orders", "order_date") not in {(o["table"], o["column"]) for o in plain["personal_data"]["omitted"]}
    for fact in {v["fact"] for v in out["views"]}:
        assert all("order_date" not in f for f in _metric_fields(out, fact)), fact
    assert any("order_date" in f for fact in {v["fact"] for v in plain["views"]} for f in _metric_fields(plain, fact))
    shown = call("databricks_metric_view_draft", schema="shop", show_personal_data=True)
    assert shown["personal_data"]["omitted"] == []


def test_a_source_without_tags_answers_as_before(workspace):
    out = call("sample_rows", table="orders", schema="shop", n=2)
    assert "personal_data" not in out                       # no column flagged: the answer carries no notice
    assert "***" not in {r["order_date"] for r in out["rows"]}
    customers = call("sample_rows", table="customers", schema="shop", n=2)
    assert [f["column"] for f in customers["personal_data"]["columns"]] == ["name"]
