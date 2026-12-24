"""Round TB3 (11 December 2026): columns named TABLE~FIELD (the TABLE~FIELD naming some SAP extraction tools use, `VBAK~VBELN`), tried on the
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

def test_own_table_prefix_is_read_as_the_field_and_a_foreign_one_is_not():
    assert prefixed_names.own_field("VBAK", "VBAK~VBELN") == "VBELN"
    assert prefixed_names.own_field("sap_vbak", "vbak~VBELN") == "VBELN"           # without case, after the landing prefix
    assert prefixed_names.own_field("P01_VBAK", "VBAK~VBELN") == "VBELN"           # BL8's prefix or suffix
    assert prefixed_names.own_field("VBAK", "KNA1~NAME1") is None                  # foreign: left as it is
    assert prefixed_names.own_field("VBAK", "VBELN") is None and prefixed_names.split("A~B~C") is None
    assert prefixed_names.plain("VBAK", "KNA1~NAME1") == "KNA1~NAME1"


def test_safe_names_never_hold_a_tilde_and_collide_into_table_field():
    names = prefixed_names.safe_names("VBAK", ["VBAK~MANDT", "VBAK~VBELN", "VBELN", "KNA1~NAME1", "NETWR"])
    assert names == {"VBAK~MANDT": "MANDT", "VBAK~VBELN": "VBAK_VBELN", "VBELN": "VBELN", "KNA1~NAME1": "KNA1_NAME1", "NETWR": "NETWR"}
    assert prefixed_names.safe_names("T", ["a", "b"]) == {"a": "a", "b": "b"}


def test_a_foreign_name_is_untouched_and_reported():
    info = [("dbo", "VBAK", c, "nvarchar", i) for i, c in enumerate(["VBAK~MANDT", "VBAK~VBELN", "KNA1~KUNNR"], 1)]
    info += [("dbo", "KNA1", c, "nvarchar", i) for i, c in enumerate(["KNA1~MANDT", "KNA1~KUNNR"], 1)]
    s = Schema.from_information_schema(info, schema="dbo")
    m = sap_pack.match(s)
    assert m.keys == {"VBAK": ["VBAK~MANDT", "VBAK~VBELN"], "KNA1": ["KNA1~MANDT", "KNA1~KUNNR"]}
    # VBAK's KUNNR is written KNA1~KUNNR: not VBAK's own, so the pack's VBAK -> KNA1 link does not find it
    assert not any(r["source"] == "VBAK" and r["target"] == "KNA1" for r in m.relationships)
    rep = prefixed_names.report(s)
    assert rep["own_columns"] == 4 and [f["column"] for f in rep["foreign"]] == ["KNA1~KUNNR"]
    assert "not matched as KUNNR" in rep["foreign"][0]["why"]
    assert compact.plan_summary(plan(s), [])["prefixed_names"]["foreign"][0]["table"] == "VBAK"


# ---------------------------------------------------------------- the 17 synthetic tables: same plan, same counts

def test_tilde_names_give_the_same_keys_links_and_counts(both):
    (_, p0, v0), (_, p1, v1) = both[False], both[True]
    assert p1.summary().splitlines()[0] == p0.summary().splitlines()[0] == "17 tables, 17 with keys, 24 relationships"
    assert len(p1.pack["tables"]) == 17
    assert {t: ([_field(c) for c in k], r) for t, (k, r) in p1.keys.items()} == p0.keys
    rels = lambda p: sorted((r.source, tuple(map(_field, r.source_cols)), r.target, tuple(map(_field, r.target_cols)), r.rule,  # noqa: E731
                             r.field_name, r.reverse_name) for r in p.relationships)
    assert rels(p1) == rels(p0)
    ext = lambda p: sorted((r.source, tuple(map(_field, r.source_cols)), r.target, r.kind) for r in p.extended)   # noqa: E731
    assert ext(p1) == ext(p0) and len(p1.extended) == 10
    counts = lambda v: sorted((r["source"], r["target"], r.get("rows_with_value"), r.get("orphans"), r.get("several"),  # noqa: E731
                               r.get("verdict")) for r in v["relationships"])
    assert counts(v1) == counts(v0)
    assert sorted((k["table"], k["verdict"]) for k in v1["keys"]) == sorted((k["table"], k["verdict"]) for k in v0["keys"])
    orphan = next(r for r in v1["relationships"] if (r["source"], r["target"]) == ("sap_vbap", "sap_vbak"))
    assert orphan["orphans"] == 1                                                     # the planted item, as with plain names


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


def test_ontology_views_and_notebooks_have_no_tilde_in_their_identifiers(both):
    p0, p1 = both[False][1], both[True][1]
    kw = dict(workspace_id=INFO["workspace_id"], item_id="lh-1", item_name="demo_lh", schema="sap", schemas_enabled=True)
    o0, o1 = ontology.ontology_parts(p0, "sap_onto", **kw), ontology.ontology_parts(p1, "sap_onto", **kw)
    for path, text in o1.items():
        assert all(line.strip().startswith("sourceColumn:") for line in text.splitlines() if "~" in line), path
        assert TILDE.sub("", text) == o0[path], path
    for b in ontology.bindings(p1, "demo_lh", "sap"):
        assert not any("~" in x["name"] for x in b["properties"]) and any("~" in x["column"] for x in b["properties"])
    assert "~" not in ontology.ontology_ttl(p1, "sap_onto", "sap") and "~" not in ontology.ontology_rdfxml(p1, "sap_onto", "sap")

    v0, v1 = views.statements(p0), views.statements(p1)
    for a, b in zip(v0["views"], v1["views"]):
        assert a["name"] == b["name"] and TILDE.sub("", b["sql"]) == a["sql"]
        assert not re.search(r"AS \[[^\]]*~", b["sql"]) and "[VBRP~NETWR] AS [NETWR]" in v1["views"][0]["sql"]

    g0, g1 = gold.spec(p0, INFO), gold.spec(p1, INFO)
    for a, b in zip(g0["views"], g1["views"]):
        assert [c["as"] for c in a["columns"]] == [c["as"] for c in b["columns"]]
        assert not any("~" in c["as"] for c in b["columns"]) and not any("~" in c["name"] for c in b["constraints"] + b["filters"])
    gnb = gold.notebook_source(g1)
    assert not re.search(r"AS `[^`]*~", gnb) and "f.`VBAP~NETWR` AS `NETWR`" in gnb
    assert TILDE.sub("", gnb) == gold.notebook_source(g0)

    s1 = silver.spec(p1, INFO)
    nb = silver.notebook_source(s1)
    assert TILDE.sub("", nb) == silver.notebook_source(silver.spec(p0, INFO))
    written = re.findall(r'withColumn\("([^"]+)"', nb)                  # the combined key columns silver writes
    assert written and not any("~" in w for w in written) and "MANDT_VBELN_key" in written
    assert "col('VBAK~VBELN')" in nb                                     # the source column, read under its own name


def test_mermaid_join_path_and_agent_topics_name_the_field(both):
    p1 = both[True][1]
    assert "~" not in p1.mermaid().split('"')[0] and not any("~" in line for line in p1.mermaid().splitlines())
    from fabric_backend import paths
    path = paths.join_path(p1, "sap_vbap", "sap_kna1")
    sql = path["paths"][0]["sql"] if "paths" in path else path["sql"]
    assert not re.search(r"AS \[[^\]]*~", sql)


def test_plain_names_are_unchanged():
    schema, _ = sap_demo.sqlite()
    p = plan(schema)
    assert prefixed_names.safe_plan(p) == (p, {}) and prefixed_names.report(schema) is None
    assert "prefixed_names" not in compact.plan_summary(p, [])
