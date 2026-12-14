"""Round TB3 (11 December 2026): columns named TABLE~FIELD (Theobald-style PrefixedCode names, `VBAK~VBELN`), tried on the
synthetic SAP tables only. The table's own TABLE~FIELD is matched as FIELD; a foreign X~Y is left as it is and reported;
queries read the original column, quoted; what Krusgraph builds names it FIELD (TABLE_FIELD on a collision)."""
from __future__ import annotations

import base64
import re

import pytest

from fabric_backend import (compact, evidence, gold, graphql, ontology, prefixed_names, sap_demo, sap_pack, semantic_model,
                            silver, views)
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="lh-1", item_name="demo_lh", item_kind="Lakehouse",
            schema="sap", schemas_enabled=True, sql_endpoint="x", sql_db="demo_lh")
TILDE = re.compile(r"\b[A-Z0-9_]+~")


def _field(c: str) -> str:
    return c.split("~")[-1]


@pytest.fixture(scope="module")
def both():
    out = {}
    for tilde in (False, True):
        schema, execute = sap_demo.sqlite(tilde=tilde)
        p = plan(schema)
        out[tilde] = (schema, p, evidence.validate(p, execute, max_items=200))
    return out


# ---------------------------------------------------------------- the rule


def test_safe_names_never_hold_a_tilde_and_collide_into_table_field():
    names = prefixed_names.safe_names("VBAK", ["VBAK~MANDT", "VBAK~VBELN", "VBELN", "KNA1~NAME1", "NETWR"])
    assert names == {"VBAK~MANDT": "MANDT", "VBAK~VBELN": "VBAK_VBELN", "VBELN": "VBELN", "KNA1~NAME1": "KNA1_NAME1", "NETWR": "NETWR"}
    assert prefixed_names.safe_names("T", ["a", "b"]) == {"a": "a", "b": "b"}


# ---------------------------------------------------------------- the 17 synthetic tables: same plan, same counts


def test_personal_data_is_found_under_tilde_names(both):
    from fabric_backend import privacy
    flagged = {(t, _field(c)) for t, c in privacy.personal_columns(both[True][0])}
    assert flagged == {(t, c) for t, c in privacy.personal_columns(both[False][0])}


# ---------------------------------------------------------------- no `~` in what Krusgraph builds

def _parts(env: dict) -> dict[str, str]:
    return {x["path"]: base64.b64decode(x["payload"]).decode() for x in env["definition"]["parts"]}


def test_graphql_fields_are_the_field_names_and_the_source_columns_stay(both):
    p0, p1 = both[False][1], both[True][1]
    d0 = graphql.decode(graphql.definition(p0, "sap_api", INFO["workspace_id"], "ep-1"))
    d1 = graphql.decode(graphql.definition(p1, "sap_api", INFO["workspace_id"], "ep-1"))
    o1 = {o["graphqlType"]: o for o in d1["datasources"][0]["objects"]}
    assert o1["sap_vbak"]["fieldMappings"]["VBAK~VBELN"] == "VBELN"
    for o in o1.values():
        assert not any("~" in v for v in o["fieldMappings"].values())
        assert all("~" not in r["field"] for r in o["relationships"])
    fields = lambda d: {o["graphqlType"]: (sorted(o["fieldMappings"].values()), sorted(r["field"] for r in o["relationships"]))  # noqa: E731
                        for o in d["datasources"][0]["objects"]}
    assert fields(d1) == fields(d0)


def test_semantic_model_names_the_field_and_reads_the_original_column(both):
    p0, p1 = both[False][1], both[True][1]
    m0 = semantic_model.draft(p0, INFO, "sap_model")["parts"]
    m1 = semantic_model.draft(p1, INFO, "sap_model")["parts"]
    assert set(m0) == set(m1)
    for path, text in m1.items():
        for line in text.splitlines():
            if "~" in line:
                assert line.strip().startswith(("sourceColumn:", "sourceLineageTag:")), (path, line)
        assert TILDE.sub("", text) == m0[path], path                       # the same model, only the source columns differ
    assert "sourceColumn: VBAK~NETWR" in m1["definition/tables/sap_vbak.tmdl"]
    assert "column NETWR" in m1["definition/tables/sap_vbak.tmdl"]


def test_plain_names_are_unchanged():
    schema, _ = sap_demo.sqlite()
    p = plan(schema)
    assert prefixed_names.safe_plan(p) == (p, {}) and prefixed_names.report(schema) is None
    assert "prefixed_names" not in compact.plan_summary(p, [])
