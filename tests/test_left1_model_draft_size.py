"""LEFT1: semantic_model_draft on a source whose model does not fit in one answer. Before, 45 tables gave one file of
35 characters and "pass `tables` to get a few at a time"; the answer now says the limit and names tables that fit."""
from __future__ import annotations

import json

import pytest

from fabric_backend import draft_subset, sap_demo, server


def _on(monkeypatch, plan):
    info = dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema="sap", schemas_enabled=True)
    monkeypatch.setattr(server, "_source_inputs", lambda *a, **k: (plan, info))
    monkeypatch.setattr(server, "_layers", lambda *a, **k: {"silver": "silver", "from": {"silver": "the default"}})


@pytest.fixture(scope="module")
def plans():
    out = {}
    for full in (False, True):
        s, execute, *_ = sap_demo.sqlite(full=full)
        p = server._hosted_plan(s, None, None, execute)
        out[len(p.schema.tables)] = p
    return out


def _tables(out):
    return {k.split("/")[-1][:-5] for k in out["parts"] if k.startswith("definition/tables/")}


@pytest.mark.parametrize("n", [17, 45])
def test_the_answer_says_the_limit_and_names_tables_that_fit(monkeypatch, plans, n):
    _on(monkeypatch, plans[n])
    text = server.semantic_model_draft("w", "s", schema="sap", name="m")
    out = json.loads(text)
    said = out["one_answer"]
    assert len(text) <= server.MAX_RESULT_CHARS == said["limit_characters"] and said["tables_in_model"] == n
    assert "60,000 characters" in said["why"] and "60,000 characters" in out["note"]
    assert {"definition/model.tmdl", "definition/relationships.tmdl"} <= set(out["parts"])      # the model's own files stay
    ask = said["ask_for"]
    assert ask["tool"] == "semantic_model_draft" and ask["arguments"]["name"] == "m" and len(ask["arguments"]["tables"]) >= 5
    again = json.loads(server.semantic_model_draft(**ask["arguments"]))
    assert _tables(again) == set(ask["arguments"]["tables"])                                   # every asked table, as a file
    assert again.get("omitted", ["README.generated.md"]) == ["README.generated.md"]


def test_the_first_table_is_a_fact_and_the_rest_are_what_it_refers_to(monkeypatch, plans):
    from fabric_backend import graphs
    p = plans[45]
    _on(monkeypatch, p)
    said = json.loads(server.semantic_model_draft("w", "s", schema="sap"))["one_answer"]
    role = graphs.analyze(p)["roles"]
    tables = said["ask_for"]["arguments"]["tables"]
    assert role[tables[0]]["role"] == "fact"
    seen = tables[:1]
    for t in tables[1:]:
        assert any(r.target == t and r.source in seen for r in p.relationships)
        seen.append(t)
    assert all(role[x["table"]]["role"] == "fact" for x in said["start_from"]) and "sap_vbrk" in {x["table"] for x in said["start_from"]}
    for x in said["start_from"]:                                                               # each named start is a call that gives files
        got = json.loads(server.semantic_model_draft("w", "s", schema="sap", tables=[x["table"]]))
        assert _tables(got) == {x["table"]}


def test_too_many_named_tables_stay_among_the_named(monkeypatch, plans):
    p = plans[45]
    _on(monkeypatch, p)
    out = json.loads(server.semantic_model_draft("w", "s", schema="sap", tables=["sap_v*", "sap_l*"]))
    assert out["one_answer"]["tables_in_model"] < 45
    assert all(t.startswith(("sap_v", "sap_l")) for t in out["one_answer"]["ask_for"]["arguments"]["tables"])


def test_the_readme_goes_before_a_tables_file(monkeypatch, plans):
    p = plans[17]
    _on(monkeypatch, p)
    full = server.semantic_model_draft("w", "s", schema="sap", tables=["sap_vbrp", "sap_vbrk", "sap_vbap"])
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", len(full) - 3000)
    out = json.loads(server.semantic_model_draft("w", "s", schema="sap", tables=["sap_vbrp", "sap_vbrk", "sap_vbap"]))
    assert out["omitted"] == ["README.generated.md"] and _tables(out) == {"sap_vbrp", "sap_vbrk", "sap_vbap"} and "README" in out["one_answer"]["why"]


def test_a_draft_that_fits_is_the_draft(monkeypatch, plans):
    p = plans[17]
    _on(monkeypatch, p)
    out = json.loads(server.semantic_model_draft("w", "s", schema="sap", tables=["sap_vbrk", "sap_kna1"]))
    assert list(out) == ["parts", "summary", "note"] and "README.generated.md" in out["parts"]


def test_a_limit_no_table_fits_says_so(plans):
    p = plans[17]
    draft = {"parts": {"definition/model.tmdl": "m", **{f"definition/tables/{t.name}.tmdl": "x" * 5000 for t in p.schema}}, "summary": {}, "note": "n."}
    text = draft_subset.fit(draft, 4000, lambda ts: {**draft, "parts": {f"definition/tables/{t}.tmdl": "x" * 5000 for t in ts}}, p,
                            {t.name for t in p.schema}, {}, server._bounded)
    out = json.loads(text)
    assert len(text) <= 4000 and "ask_for" not in out["one_answer"] and "Not one table" in out["one_answer"]["how"]
