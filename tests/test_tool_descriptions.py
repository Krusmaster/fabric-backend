"""Round n18: how the tools describe themselves to agents. Every parameter of every tool carries a description in
tools/list (inputSchema.properties.*.description), and a tool's description describes rather than instructs (the
Claude directory's policy: "Returns …" and "Use when …" are fine, "Always call X first" and "You must" are not)."""
import asyncio
import inspect
import json
import re

import pytest

from fabric_backend import server

INSTRUCTING = ("always", "must", "start here", "use it before")


def _flat(text) -> str:
    return " ".join(str(text or "").split())


def _tools():
    return asyncio.run(server.mcp.list_tools())


TOOLS = _tools()


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t.name)
def test_every_parameter_has_a_description(tool):
    props = tool.input_schema.get("properties", {})
    missing = [name for name, p in props.items() if not str(p.get("description", "")).strip()]
    assert not missing, f"{tool.name}: no description for {missing}"


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t.name)
def test_description_describes_and_does_not_instruct(tool):
    text = _flat(tool.description).lower()
    found = [w for w in INSTRUCTING if re.search(r"\b" + re.escape(w) + r"\b", text)]
    assert not found, f"{tool.name}: instructing phrase {found}"
    for p in tool.input_schema.get("properties", {}).values():
        found = [w for w in INSTRUCTING if re.search(r"\b" + re.escape(w) + r"\b", p.get("description", "").lower())]
        assert not found, f"{tool.name}: instructing phrase {found} in a parameter"


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t.name)
def test_description_names_what_it_returns_and_the_error_shape(tool):
    text = _flat(tool.description)
    assert "Returns" in text and "{error, kind, hint}" in text, tool.name


def test_creating_tools_say_what_changes_in_fabric():
    by = {t.name: _flat(t.description) for t in TOOLS}
    for name in ("create_backend", "create_ontology", "create_semantic_model", "create_views", "create_data_agent",
                 "create_silver_notebook", "create_gold_views", "create_drift_monitor"):
        assert "Changes Fabric" in by[name] and ("deleted" in by[name] or "dropped" in by[name]), name
    assert "does not run validate_plan" in by["create_backend"]


def test_read_only_listing_stays_small():
    """Round n26: the tools an agent gets with read-only access, as compact JSON of list_tools(), stay under a cap a
    little above what n26 landed on (57 974 characters), so the listing does not grow again by accident.
    Round n102: descriptions are measured after inspect.cleandoc, so Python 3.12 (which keeps docstring indentation)
    and 3.13 (which strips it at compile time) give the same number."""
    ro = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in TOOLS
          if t.annotations and t.annotations.read_only_hint]
    for t in ro:
        t["description"] = inspect.cleandoc(t.get("description", ""))
    size = len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False))
    # 64 000: our own growth guard (n26), not an external limit; about 4 300 above the n102 size (59 680) for headroom
    # 64 500 since n155/n156: validate_plan's fixes, review and tables and the fixes of three tools took the last headroom
    # 66 500 since n219: the start tool (Start Krusgraph, about 1 900 characters) came on top of n218's listing at 64 482;
    # its descriptions and parameters were cut to the minimum first, and the guard stays tight above that
    # 66 700 since n226: validate_plan's resume_from and its words on evidence states and the time budget (66 390 before,
    # 66 637 after; the parameter descriptions were cut to one short sentence each first)
    # 69 000 since n229: the verify_build tool (2 271 characters, of which 1 459 are the parameters it shares with the plan
    # tools: it builds the dry run again from the same plan; its own words were cut to four sentences first): 66 637 before,
    # 68 972 after
    # 75 500 since Q2: the three Qlik tools (qlik_plan 2 078, qlik_measures_draft 1 816, qlik_reconcile_draft 2 574
    # characters; their descriptions were cut to five sentences and their parameters to one short sentence each first):
    # 68 930 before, 75 398 after
    # 69 400 since CSN2: csn_path on plan_backend and validate_plan (a SAP CSN file or folder in the lakehouse's Files; its
    # description cut to one short sentence first): 68 972 before, 69 312 after
    # 75 900 when Q2 met CSN2 and CA1 on main (M39): both together, 75 783
    # 81 000 since AP2: analysis_plan and analysis_notebook_draft (descriptions cut to two sentences, parameters to one short
    # sentence each first): 75 783 before, about 80 700 after
    # 81 500 since WB2 (#54): silver_schema on semantic_model_draft, ontology_draft and verify_build (about 450
    # characters; one short sentence each, and the pipeline= parameter left to the creating tools)
    # 83 000 since RQ1: requirements_draft (description cut to two sentences, parameters to one short sentence each, keys
    # and confirmed left out): 81 500 before, about 82 900 after
    # 84 600 since BL64: semantic_view_draft (two-sentence description, seven parameters of one short phrase each, keys
    # and confirmed left out): about 82 950 before, about 84 560 after
    # BL65: semantic_view_draft's silver (one short phrase), paid for by cutting its description and two parameter texts
    # (84 596 after; the cap is not raised)
    # 84 700 since W4: source_workspace on verify_build (a source in another workspace than the build; one short phrase),
    # partly paid for by cutting verify_build's description: 84 682 after
    # 84 850 since AG1: query on validate_plan (an agent's SELECT checked against the plan; one short phrase), partly
    # paid for by a shorter sql_sums text: 84 802 after
    # RCPT1: receipt on validate_plan (krusgraph-receipt.md; one short phrase), paid for by shorter max_items and profile
    # texts: 84 488 before, 84 451 after (84 803 with KRUSGRAPH_IGNITE=1); the cap is not raised
    # DESC1: comments on data_dictionary (a notebook draft of table and column comments; one short phrase), paid for by
    # dropping "Default none." from the shared confirmed text: 84 451 before, 84 311 after (84 663 with
    # KRUSGRAPH_IGNITE=1); the cap is not raised
    # 86 250 since MIGDL1: directlake_move_draft on by default (founder decision, 22 December 2026), about 1 400
    # characters after its own texts were cut to the minimum (no keys or confirmed, short model and tmdl texts): 85 859 after, 86 211 with
    # KRUSGRAPH_IGNITE=1 (test_igf1_ignite); no other tool's text was shortened for it
    # FIX6: domains on domain_draft (a person's own cut; one short phrase, 234 characters), paid for by dropping "added to
    # the plan" from the shared confirmed text: 85 747 before, 85 582 after; the cap is not raised
    assert size <= 86_250, f"read-only tools/list is {size} characters"
