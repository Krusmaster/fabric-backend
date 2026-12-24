"""Round FD1 (20 December 2026): "Use it in Foundry" in /app after Create (fabric_backend/foundry_step.py,
docs/FOUNDRY-DESIGN.md direction C with A).

Checked: the step is there only when the build has a data agent, a semantic model or an ontology, and names them exactly
as built, with their ids and the endpoint in Learn's pattern; it says the Fabric IQ tool is in preview and that Krusgraph
has not tested it; it states the prerequisites (a published data agent, F2 or P1, the same region and tenant, read
access, admin consent for DataAgent.Execute.All, the Foundry roles) and links the Learn pages; its words hold to the
product's rules (no "works with", no banned words); the read-back of a real Create in /app carries it, and the sample
shop's dry run carries it marked as the sample, with no ids; the page draws it with textContent only and sends nothing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import foundry_step as F

pytest.importorskip("jwt")
from test_ap2_guided_build import app, build, create_all, dry, keys  # noqa: E402,F401  (AP2's /app with the in-memory Fabric)

ROOT = Path(__file__).parents[1]
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
WS = "11111111-1111-4111-8111-111111111111"
AGENT = {"type": "DataAgent", "name": "sales_agent", "id": "22222222-2222-4222-8222-222222222222", "workspace": WS}
MODEL = {"type": "SemanticModel", "name": "sales_model", "id": "33333333-3333-4333-8333-333333333333", "workspace": WS}
ONTO = {"type": "Ontology", "name": "sales_ontology", "id": "44444444-4444-4444-8444-444444444444", "workspace": WS}
NOTEBOOK = {"type": "Notebook", "name": "sales_silver", "id": "55555555-5555-4555-8555-555555555555", "workspace": WS}
RUN = {"c": {"workspace": "w", "source": "sales_lh", "schema": "dbo"}, "workspace_id": WS,
       "rv": {"snapshot": {"tables": {"orders": {}, "customers": {}}}}}
BANNED = ["fast", "quick", "saves", "proven", "seamless", "one-click", "the only", "self-learning", "verified",
          "official", "integrated with", "works with", "partner", "certified", "stores nothing", "lovable"]


def words(step: dict) -> str:
    return json.dumps(step, ensure_ascii=False)


def test_no_step_without_an_item_the_fabric_iq_tool_names():
    assert F.from_run(RUN, [NOTEBOOK]) is None
    assert F.from_run(RUN, []) is None


def test_the_step_names_each_item_exactly_as_built_with_its_ids_data_agent_first():
    got = F.from_run(RUN, [NOTEBOOK, ONTO, MODEL, AGENT, AGENT])
    assert [x["name"] for x in got["items"]] == ["sales_agent", "sales_model", "sales_ontology"]
    agent = got["items"][0]
    assert agent["id"] == AGENT["id"] and agent["workspace"] == WS
    assert agent["endpoint"] == f"https://api.fabric.microsoft.com/v1/mcp/workspaces/{WS}/dataagents/{AGENT['id']}/agent"
    assert got["items"][2]["endpoint"].endswith(f"/workspaces/{WS}/items/{ONTO['id']}/ontologyEndpoint")
    for x in (AGENT, MODEL, ONTO):
        assert x["name"] in got["ids"] and x["id"] in got["ids"]
    assert "sales_silver" not in words(got)
    assert "wins over it" in got["endpoint_note"]


def test_a_model_alone_is_enough_and_its_steps_do_not_name_a_data_agent_to_publish():
    got = F.from_run(RUN, [MODEL])
    assert [x["kind"] for x in got["items"]] == ["semantic_model"]
    assert "published version" not in " ".join(got["steps"])
    assert not any("DataAgent.Execute.All" in p for p in got["prerequisites"])


def test_the_instruction_text_names_the_items_and_the_tables_by_rules():
    got = F.from_run(RUN, [AGENT, MODEL])
    text = got["instruction"]
    assert text.startswith("You answer questions about the data of sales_lh (schema dbo) in Microsoft Fabric")
    assert "sales_agent is a Fabric data agent" in text and "the tables customers and orders" in text
    assert "sales_model is a Power BI semantic model" in text
    assert "do not guess a figure" in text
    many = F.instruction([{"kind": "data_agent", "name": "a"}], "s", "s", [f"t{i}" for i in range(15)])
    assert "and 3 more" in many


def test_it_says_preview_and_not_tested_and_that_krusgraph_does_nothing_in_foundry():
    got = F.from_run(RUN, [AGENT])
    assert "in preview" in got["preview"]
    assert got["tested"] == "Not tested by Krusgraph yet; the steps follow Microsoft Learn (read 20 December 2026)."
    assert "does nothing in Foundry and calls no model" in got["nothing"]
    assert "compliance boundary or region" in got["leaves"]


def test_the_steps_follow_learn_in_order():
    s = F.from_run(RUN, [AGENT, MODEL])["steps"]
    assert s[0].startswith("In Fabric, confirm that sales_agent has a published version")
    assert "Browse all tools, Fabric IQ (OneLake Catalog), then Add tool" in s[1]
    assert "filter by Data agent, select sales_agent, then Add" in s[2]
    assert "sales_model (semantic model)" in s[3]
    assert any("Paste the instruction text" in x for x in s)
    assert any("an administrator grants DataAgent.Execute.All" in x for x in s)
    assert any("Foundry User" in x and "Foundry Agent Consumer" in x for x in s)
    assert "a person without" in s[-1]


def test_the_prerequisites_are_stated():
    p = " ".join(F.from_run(RUN, [AGENT, MODEL, ONTO])["prerequisites"])
    for needed in ("A published data agent", "F2 or higher", "P1 or higher", "same tenant", "same region",
                   "Read access for each person", "Admin consent for the delegated scope DataAgent.Execute.All",
                   "https://analysis.windows.net/powerbi/api/DataAgent.Execute.All", "Foundry User",
                   "Foundry Project Manager", "Global Administrator", "OneLake integration"):
        assert needed in p, needed


def test_the_learn_pages_are_linked_and_all_on_learn():
    got = F.from_run(RUN, [AGENT])
    urls = [x["url"] for x in got["learn"]]
    assert "https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric-iq" in urls
    assert "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-foundry" in urls
    assert all(u.startswith("https://learn.microsoft.com/en-us/") for u in urls)
    # the retired data agent tool is not the one the step uses
    assert "fabric_dataagent_preview" not in words(got) and "tools/fabric\"" not in words(got)


@pytest.mark.parametrize("step", [F.from_run(RUN, [AGENT, MODEL, ONTO]), F.for_sample()], ids=["built", "sample"])
def test_the_words_hold_to_the_products_rules(step):
    low = words(step).lower()
    for w in BANNED:
        assert not re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low), w
    assert not re.search(r"\bga\b", low)
    assert "€" not in low and "sek" not in low and "$" not in low


def test_the_sample_is_marked_and_has_no_ids():
    got = F.for_sample()
    assert got["sample"] is True and "sample shop" in got["sample_line"]
    assert [x["name"] for x in got["items"]] == ["shop_agent", "shop_model"]
    assert all(x["id"] == F.NO_ID and "endpoint" not in x for x in got["items"])
    assert "shop_agent" in got["instruction"] and "orders" in got["instruction"]


def test_the_sample_dry_run_carries_the_step():
    from fabric_backend import guided_app
    v = {"stage": "dry_run"}
    guided_app._sample_view({"found": {"dry_runs": [{"name": "shop_agent", "line": "x"}]}}, v)
    assert v["foundry"]["sample"] is True
    v = {"stage": "check"}
    guided_app._sample_view({"found": {}}, v)
    assert "foundry" not in v


def test_the_page_draws_it_with_text_only_and_sends_nothing():
    body = JS.split("function foundryStep(", 1)[1].split("\n  function foundryChip(", 1)[0]
    assert "innerHTML" not in body and "fetch(" not in body and "api(" not in body
    assert "copyButton(f.instruction, text, 'Copy instruction text'" in body
    assert "copyButton(f.ids, ids, 'Copy names and ids'" in body
    assert "h.focus(" in body and "'aria-labelledby': id" in body
    assert "if (v.foundry)" in JS.split("function verify()", 1)[1].split("// ---", 1)[0]
    assert "v.foundry ? [foundryChip(v.foundry, next)]" in JS


def test_the_read_back_after_a_create_in_app_carries_the_step_named_as_built(app):  # noqa: F811
    c, fabric = app[0], app[1]
    create_all(c, dry(c))
    v = build(c, {"action": "verify"}).json()
    f = v["foundry"]
    assert [x["name"] for x in f["items"]] == ["demo_lh_agent", "demo_lh_model"]
    made = {i["displayName"]: i for i in fabric.created()}
    for x in f["items"]:
        assert x["id"] == made[x["name"]]["id"] and x["workspace"] == made[x["name"]]["workspace"]
    assert f["sample"] is False and "demo_lh_agent" in f["instruction"]
