"""LEFT1: columns named TABLE~FIELD (VBRK~WAERK beside VBRK~NETWR) are read as their fields wherever a module looks for a
column by its SAP name: the currency and the unit of an amount, the document header, the debit/credit mark, the client,
the counts the model draft follows, the analyses, the requirement and the drafted query. The full synthetic SAP set is
planned twice, with plain names and with TABLE~FIELD names; each answer has to be the same but for the names' prefix.
Default switches, SQLite, no Fabric."""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import (agent_context, amounts, analysis_plan, answers, change_numbers, code_lists, evidence, infer, requirements_draft,
                            sap_demo, sap_row_checks, semantic_model, server)
from fabric_backend.prefixed_names import safe_plan, safe_validation
from fabric_backend.schema import Schema

INFO = dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema="sap", schemas_enabled=True)


@pytest.fixture(scope="module")
def both():
    out = []
    for tilde in (False, True):
        s, execute, *_ = sap_demo.sqlite(tilde=tilde, full=True)
        p = server._hosted_plan(s, None, None, execute)
        v = evidence.validate(p, execute, max_items=400)
        v["unit_counts"] = amounts.unit_counts(p, execute, 100)
        out.append((p, execute, v))
    assert "sap_vbrk" in out[1][0].schema.tables and all("~" in c for c in out[1][0].schema["sap_vbrk"].column_names)
    return out


def _bare(x) -> str:
    text = json.dumps(x, default=lambda o: sorted(o, key=str) if isinstance(o, (set, frozenset)) else getattr(o, "__dict__", str(o)), ensure_ascii=False)
    return re.sub(r"\b[A-Za-z0-9_]+~", "", text)


def _labels(p, _ex, _v):
    return {f"{t.name}.{c.name}": [amounts.label_columns(p, t.name, c.name, k) for k in ("currency", "unit")] for t in p.schema for c in t.columns}


ANSWERS = {
    "currency and unit": _labels,
    "document headers": lambda p, _ex, _v: {t.name: amounts.document_headers(p, t.name) for t in p.schema},
    "debit or credit": lambda p, _ex, _v: {t.name: amounts.sign_column(p, t.name) for t in p.schema},
    "counted currencies": lambda _p, _ex, v: v["unit_counts"],
    "validate_plan": lambda _p, _ex, v: v,
    "code list columns": lambda p, _ex, _v: code_lists.columns(p),
    "accounting checks": lambda p, _ex, _v: sap_row_checks.candidates(p),
    "model": lambda p, _ex, v: semantic_model.draft(p, INFO, "m", validation=v),
    "analyses": lambda p, ex, _v: analysis_plan.recommend(p, ex),
    "requirement": lambda p, _ex, v: [requirements_draft.draft(p, q, v, "sap") for q in ("revenue per customer and month", "order value per material")],
    "drafted query": lambda p, _ex, _v: [answers.draft(p, q, t) for q, t in (
        ("total NETWR", ["sap_VBAK"]), ("total NETWR per material", ["sap_VBAP", "sap_MARA"]), ("total amount per material", ["sap_VBAP", "sap_MARA"]))],
    "amounts of a change": lambda p, _ex, _v: change_numbers.amount_sources(p),
    "example questions": lambda p, _ex, v: agent_context.build(p, "s", "sap", validation=v)["fewshots"],
}


@pytest.mark.parametrize("name", ANSWERS)
def test_the_answer_is_the_same_for_table_field_names(both, name):
    plain, tilde = (_bare(ANSWERS[name](*x)) for x in both)
    assert plain == tilde


def test_the_currency_of_a_billing_amount_is_found():
    """The defect as reported, on both the header's own amount and a line's."""
    cols = {"VBRK": ["MANDT", "VBELN", "WAERK", "NETWR"], "VBRP": ["MANDT", "VBELN", "POSNR", "VRKME", "FKIMG", "NETWR"],
            "EKBE": ["MANDT", "EBELN", "DMBTR", "WRBTR", "WAERS", "SHKZG"]}
    p = infer.plan(Schema.from_information_schema([("sap", t, f"{t}~{c}", "decimal" if c in ("NETWR", "FKIMG", "DMBTR", "WRBTR") else "nvarchar", i)
                                                   for t, cs in cols.items() for i, c in enumerate(cs, 1)], schema="sap"))
    find = lambda t, c, k="currency": amounts.label_columns(p, t, c, k)                       # noqa: E731
    assert find("VBRK", "VBRK~NETWR")["columns"] == [("VBRK", "VBRK~WAERK")]
    assert (find("VBRP", "VBRP~NETWR")["where"], find("VBRP", "VBRP~NETWR")["columns"]) == ("header", [("VBRK", "VBRK~WAERK")])
    assert find("VBRP", "VBRP~FKIMG", "unit")["columns"] == [("VBRP", "VBRP~VRKME")]
    assert find("EKBE", "EKBE~WRBTR")["columns"] == [("EKBE", "EKBE~WAERS")] and find("EKBE", "EKBE~DMBTR")["where"] == "missing"
    assert amounts.sign_column(p, "EKBE") == "EKBE~SHKZG"


def test_another_tables_name_is_still_not_guessed():
    p = infer.plan(Schema.from_information_schema([("sap", "VBRK", c, "nvarchar" if "WAE" in c else "decimal", i) for i, c in
                                                   enumerate(["VBRK~VBELN", "TCURR~WAERS", "VBRK~NETWR"], 1)], schema="sap"))
    assert amounts.label_columns(p, "VBRK", "VBRK~NETWR", "currency")["where"] == "none"


def test_only_whole_names_are_renamed_in_the_counts(both):
    p, _, v = both[1]
    _, back = safe_plan(p)
    got = safe_validation(v, back)
    assert got["unit_counts"] == both[0][2]["unit_counts"]
    sql = [x["sql"] for x in got["combined_relationship_queries"]]
    assert sql and sql == [x["sql"] for x in v["combined_relationship_queries"]] and "~" in sql[0]      # a statement is left as it ran
    assert safe_validation(v, {}) is v and safe_validation(None, back) is None
