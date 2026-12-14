"""BL65 (23 November 2026): semantic_view_draft on the silver layer's combined key columns.

A Fabric semantic view relates tables on one column per side, with a unique `to` side (Microsoft Learn, "Semantic view
YAML syntax reference", MicrosoftDocs/fabric-docs docs/fundamentals/semantic-views-yaml-reference.md, ms.date
2026-10-20, read at commit 0374a4d). Every order-to-cash link of SAP uses MANDT plus a key, so BL64's view of sap_sd had
no relationship. With `combined=True` (the hosted tool's silver=true) the view reads the silver tables, where the silver
step writes one combined key column per composite key and link (n226, combined_keys.py), as the semantic model draft
does. Here, on the synthetic samples shop, sap_demo, sap_sd and shop_faults, with validate_plan counted on SQLite:

- without the option the file is BL64's, byte for byte (tests/golden/semantic_view_bl64.json, written by BL64's code);
- sap_sd with silver relates order to cash on combined columns, named and placed as the silver notebook draft names them;
- shop and shop_faults have no composite key, so silver changes nothing in their file;
- a composite key validate_plan did not count unique is listed, never a `to` side;
- the YAML parses and follows the reference; the relationships are the semantic model draft's own active set on silver;
- needs_key_column names the silver column that fixes each entry and the tools that build it;
- the answer says the silver notebook must run in Fabric before the view is published;
- personal data, the lakehouse gate, no HTTP call and no row value hold as in BL64.

SQLite only, synthetic rows only; nothing talks to Fabric, Azure or any service.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from fabric_backend import combined_keys, semantic_model, semantic_view, silver
from test_bl64_semantic_view import (DATASET_ALLOWED, DATASET_REQUIRED, LAKEHOUSE, METRIC_ALLOWED, METRIC_REQUIRED, REL_REQUIRED,
                                     ROOT_ALLOWED, ROOT_REQUIRED, SAMPLES, _rows, _sample)

GOLDEN = Path(__file__).parent / "golden" / "semantic_view_bl64.json"
ORDER_TO_CASH = {("VBAP", "MANDT_VBELN_key", "VBAK", "MANDT_VBELN_key"), ("LIPS", "MANDT_VBELN_key", "LIKP", "MANDT_VBELN_key"),
                 ("VBRP", "MANDT_VBELN_key", "VBRK", "MANDT_VBELN_key"), ("VBAK", "MANDT_KUNNR_key", "KNA1", "MANDT_KUNNR_key"),
                 ("VBRK", "MANDT_BUKRS_key", "T001", "MANDT_BUKRS_key")}


@pytest.fixture(scope="module")
def counted():
    return {n: _sample(n) for n in SAMPLES}


def _draft(counted, name, validation=True, combined=True, info=None, **kw):
    p, v, schema = counted[name]
    if validation is True:
        validation = v
    return semantic_view.draft(p, {**LAKEHOUSE, "schema": schema, **(info or {})}, f"{name}_view",
                               validation=validation or None, combined=combined, **kw)


def _text(d) -> str:
    (text,) = d["parts"].values()
    return text


def _doc(d) -> dict:
    return yaml.safe_load(_text(d))


def _rels(d) -> set[tuple[str, str, str, str]]:
    return {(r["from"], r["from_columns"][0], r["to"], r["to_columns"][0]) for r in _doc(d).get("relationships", [])}


# ------------------------------------------------------------------ without the option, BL64 byte for byte ----------


@pytest.mark.parametrize("name", ("shop", "shop_faults"))
def test_without_a_composite_key_silver_changes_nothing_in_the_file(counted, name):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    d = _draft(counted, name)
    assert _text(d) == golden[f"{name}|counted"]
    assert d["summary"]["reads"]["layer"] == "source" and "changes nothing" in d["summary"]["reads"]["said"]
    assert "before_publish" not in d and "combined_key_columns" not in d["summary"]


# ------------------------------------------------------------------ sap_sd on silver --------------------------------


# ------------------------------------------------------------------ uniqueness of the `to` side ---------------------

def _with_key(v: dict, table: str, verdict: str | None) -> dict:
    """validate_plan's answer with one key's count changed (verdict given) or left out (None)."""
    out = copy.deepcopy(v)
    keys = []
    for k in out["keys"]:
        if k["table"] == table:
            if verdict is None:
                continue
            k.update(verdict=verdict, distinct=k["rows"] - 1)
        keys.append(k)
    out["keys"] = keys
    return out


# ------------------------------------------------------------------ the reference, and the model's active set -------

@pytest.mark.parametrize("name", SAMPLES)
def test_the_yaml_parses_and_follows_the_reference(counted, name):
    d = _draft(counted, name)
    doc = _doc(d)
    assert ROOT_REQUIRED <= set(doc) <= ROOT_ALLOWED and str(doc["version"]) == "0.2.0.dev0"
    names = [ds["name"] for ds in doc["datasets"]]
    assert len({n.lower() for n in names}) == len(names)
    for ds in doc["datasets"]:
        assert DATASET_REQUIRED <= set(ds) <= DATASET_ALLOWED
        assert re.fullmatch(r"[^.\s]+\.[^.\s]+", ds["source"]), ds["source"]          # schema-qualified, no query
    for r in doc.get("relationships", []):
        assert set(r) == REL_REQUIRED and r["from"] in names and r["to"] in names
        assert len(r["from_columns"]) == 1 and len(r["to_columns"]) == 1
    assert len({r["name"] for r in doc.get("relationships", [])}) == len(doc.get("relationships", []))
    for m in doc.get("metrics", []):
        assert METRIC_REQUIRED <= set(m) <= METRIC_ALLOWED
        assert [x["dialect"] for x in m["expression"]["dialects"]] == ["DAX"]
        assert m["name"].lower() not in {n.lower() for n in names} | {"metrics"}
    assert d["written"] is False


@pytest.mark.parametrize("name", SAMPLES)
def test_the_relationships_are_the_model_drafts_active_set_on_silver(counted, name):
    """The semantic model draft reads silver by itself when a link needs a composite key (n226); the view with silver
    relates exactly its active relationships whose one side validate_plan counted unique, and lists the rest."""
    p, v, schema = counted[name]
    d = _draft(counted, name)
    tmdl = semantic_model.draft(p, {**LAKEHOUSE, "schema": schema}, "m", validation=v)["parts"]
    on = set()
    for block in tmdl.get("definition/relationships.tmdl", "").split("relationship ")[1:]:
        if "isActive: false" in block:
            continue
        frm = re.search(r"fromColumn: '?([^'.]+)'?\.'?([^'\n]+?)'?\n", block)
        to = re.search(r"toColumn: '?([^'.]+)'?\.'?([^'\n]+?)'?\n", block)
        if to.group(1) not in ("Calendar", "Krusgraph Calendar"):
            on.add((frm.group(1), frm.group(2), to.group(1), to.group(2)))
    unique = semantic_view.checked_unique(p, v, composite=True)
    got = _rels(d)
    assert got == {x for x in on if x[2] in unique}
    listed = {x["to"] for x in d["to_side_not_checked"]["relationships"] + d["not_in_view_personal_data"]}
    assert {x[2] for x in on} - {x[2] for x in got} <= listed


# ------------------------------------------------------------------ needs_key_column names the fix ------------------


# ------------------------------------------------------------------ what BL64 kept ----------------------------------


@pytest.mark.parametrize("name", SAMPLES)
def test_no_row_value_is_written(counted, name):
    p, d = counted[name][0], _draft(counted, name)
    text = json.dumps(d)
    names = ({t.name.lower() for t in p.schema} | {c.name.lower() for t in p.schema for c in t.columns}
             | {c["column"].lower() for c in d["summary"].get("combined_key_columns", [])})
    leaked = {s for s in _rows(name) if isinstance(s, str) and len(s) >= 4 and s.lower() not in names and not s.isdigit() and s in text}
    assert not leaked, sorted(leaked)[:5]


def test_nothing_is_sent(counted, monkeypatch):
    import socket
    import urllib.request

    import requests

    def refuse(*_a, **_k):
        raise AssertionError("semantic_view.draft tried to reach the network")
    for verb in ("get", "post", "put", "patch", "delete", "request"):
        monkeypatch.setattr(requests, verb, refuse)
    monkeypatch.setattr(requests.Session, "request", refuse)
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    for name in SAMPLES:
        assert _draft(counted, name)["written"] is False


def test_the_hosted_tool_takes_silver_and_stays_read_only():
    import asyncio
    import inspect

    from fabric_backend import server
    tool = next(t for t in asyncio.run(server.mcp.list_tools()) if t.name == "semantic_view_draft")
    assert tool.annotations.read_only_hint is True
    prop = tool.input_schema["properties"]["silver"]
    assert prop["type"] == "boolean" and prop["default"] is False
    assert inspect.signature(server.semantic_view_draft).parameters["silver"].default is False


# SAPX1: the cases that need the SAP pack are in the private krusgraph-sap-pack repository
@pytest.mark.parametrize("name", [v for v in (SAMPLES) if not (v in ('sap_demo', 'sap_sd'))])
@pytest.mark.parametrize("with_counts", (True, False))
def test_without_silver_the_file_is_bl64s_byte_for_byte(counted, name, with_counts):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    key = f"{name}|{'counted' if with_counts else 'not_counted'}"
    assert _text(_draft(counted, name, validation=with_counts, combined=False)) == golden[key]
    p, v, schema = counted[name]
    default = semantic_view.draft(p, {**LAKEHOUSE, "schema": schema}, f"{name}_view", validation=v if with_counts else None)
    assert _text(default) == golden[key] and "before_publish" not in default and "reads" not in default["summary"]
