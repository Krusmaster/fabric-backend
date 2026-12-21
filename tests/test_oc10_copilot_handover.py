"""OC10+OC2 (11 December 2026): the Hand-over lines to Microsoft's answer surfaces, from public Microsoft Learn pages only
(fabric_backend/handover.py), in verify_build's answer, in a Create's answer and on the card; and the docs page "Ask from
Copilot" under Get started.

A line appears for each built item of a kind with a route (semantic model, ontology, data agent) and for nothing else:
not for a report, a pipeline or an API, and not for an item that was not built. Synthetic data only (the shop of
seed.py); Fabric's REST API is replaced by test doubles. None of these routes has been tried by us, and every line says so.
"""
import json
import re

import pytest

from fabric_backend import handover, mcp_apps_words, server, verify_build as vb
from test_n229_verify_build import ALL, MODEL_ID, WS, fabric, rows, verify  # noqa: F401  (the fake Fabric of the shop)

ONTO_ID = "44444444-4444-4444-4444-444444444444"
AGENT_ID = "55555555-5555-5555-5555-555555555555"
MCP = f"https://api.fabric.microsoft.com/v1/mcp/dataPlane/workspaces/{WS}/items/{ONTO_ID}/ontologyEndpoint"
MODEL_LINK = f"https://app.fabric.microsoft.com/groups/{WS}/datasets/{MODEL_ID}/details"

SEMANTIC_LINE = (f"shop_model (semantic model): to ask it in Microsoft 365 Copilot Chat, open or paste this link into Copilot "
                 f"Chat: {MODEL_LINK}. Answers come from the model's last refresh. Microsoft's status: GA (Learn, Fabric IQ "
                 "in Microsoft 365 Copilot Chat, 15 September 2026). Not tried by us. For a named agent that answers from it, "
                 "the line has the text for Agent Builder and an app package for your admin; Krusgraph uploads nothing. "
                 "Microsoft's status: GA (Learn, Use Fabric IQ in Microsoft 365 Agent Builder, 3 December 2026). Not tried "
                 "by us.")                                             # OC13: the named agent after the link
ONTOLOGY_LINE = (f"shop_ontology (ontology): workspace id {WS}, ontology id {ONTO_ID}, MCP URL {MCP}. Microsoft's status: "
                 "preview (Learn, Use Ontology MCP Server (Preview), 6 November 2026). Learn says it needs an F2 or higher "
                 "capacity (or P1 or higher with Fabric enabled), Service Principal is not supported, and the URL can change. "
                 "An ontology answers in Copilot Chat only through a published Microsoft 365 agent. Not tried by us.")
AGENT_LINE = (f"shop_agent (data agent): its page in Fabric: https://app.fabric.microsoft.com/groups/{WS}/aiskills/{AGENT_ID}. "
              "In Fabric, open the agent → Publish → tick Publish to Agent Store → Publish. Krusgraph "
              "cannot do this step: Microsoft documents no API for it. Microsoft's status: the data agent is GA (Learn, Fabric "
              "data agent creation, 11 May 2026); the page on the Agent Store step (Consume a data agent from Microsoft "
              "Copilot, 26 October 2026) marks no preview. Not tried by us.")
# the wording rules of the round: nothing of these about Krusgraph, in any line or on the page
NEVER = re.compile(r"\bintegrated\b|\bpartner|\bcertified\b|validated by Microsoft|\bworks with\b|one-click|the only\b|"
                   r"\bfaster\b|\bsaves?\b|\bsaving|\bminutes?\b|\bseconds?\b|generally available", re.I)


# ------------------------------------------------------------------ the lines, per built kind -------------------------

def test_one_line_per_built_kind_with_its_exact_words():
    out = handover.block(WS, {"semantic_model": {"id": MODEL_ID, "name": "shop_model"},
                              "ontology": {"id": ONTO_ID, "name": "shop_ontology"},
                              "data_agent": [{"id": AGENT_ID, "displayName": "shop_agent"}]})
    assert out["title"] == "Hand-over"
    assert out["result_lines"] == [SEMANTIC_LINE, ONTOLOGY_LINE, AGENT_LINE]
    by = {ln["kind"]: ln for ln in out["lines"]}
    assert by["semantic_model"]["link"] == MODEL_LINK
    assert (by["ontology"]["workspace_id"], by["ontology"]["ontology_id"], by["ontology"]["mcp_url"]) == (WS, ONTO_ID, MCP)
    assert by["data_agent"]["step"].startswith("In Fabric, open the agent → Publish → tick Publish to Agent Store")
    assert all(ln["tried"] == "Not tried by us." for ln in out["lines"])
    assert [s["date"] for s in out["sources"]] == ["15 September 2026", "6 November 2026", "26 October 2026", "11 May 2026",
                                                   "3 December 2026", "30 November 2026", "10 December 2026"]   # OC13: three more
    assert all(s["url"].startswith("https://learn.microsoft.com/en-us/") for s in out["sources"])
    assert "read on 11 December 2026" in out["note"] and "/docs/get-started/ask-from-copilot" in out["note"]
    for text in out["result_lines"] + [out["note"]]:
        assert not NEVER.search(text), text


@pytest.mark.parametrize("kind,item,expected", [
    ("semantic_model", {"id": MODEL_ID, "name": "shop_model"}, SEMANTIC_LINE),
    ("ontology", {"id": ONTO_ID, "name": "shop_ontology"}, ONTOLOGY_LINE),
    ("data_agent", {"id": AGENT_ID, "name": "shop_agent"}, AGENT_LINE),
])
def test_each_kind_alone_gives_only_its_own_line(kind, item, expected):
    out = handover.block(WS, {kind: item})
    assert out["result_lines"] == [expected] and [ln["kind"] for ln in out["lines"]] == [kind]


@pytest.mark.parametrize("built", [
    {}, None,
    {"report": {"id": "r-1", "name": "shop_model_report"}, "pipeline": {"id": "p-1", "name": "pipeline_shop"},
     "api": {"id": "g-1", "name": "shop_api"}},
    {"semantic_model": None, "ontology": [], "data_agent": {"name": "shop_agent"}},     # not built: no item, or no id
])
def test_nothing_built_with_a_route_gives_no_block(built):
    assert handover.block(WS, built) is None


def test_the_ontology_mcp_url_is_learns_pattern():
    assert handover.ontology_mcp_url("w", "o") == "https://api.fabric.microsoft.com/v1/mcp/dataPlane/workspaces/w/items/o/ontologyEndpoint"


# ------------------------------------------------------------------ verify_build ------------------------------------

def test_verify_build_has_one_hand_over_block_for_the_built_model_and_ontology(fabric):
    out = verify()
    hand = out["handover"]
    assert hand["title"] == "Hand-over"
    assert [(ln["kind"], ln["item"]) for ln in hand["lines"]] == [("semantic_model", "shop_model"), ("ontology", "shop_ontology")]
    assert hand["result_lines"][0] == SEMANTIC_LINE
    assert hand["lines"][1]["mcp_url"] == MCP.replace(ONTO_ID, "o-1")
    assert out["counts"]["items"] == 8                          # the verdicts are as before; the block is beside them


def test_verify_build_names_no_hand_over_for_what_it_was_not_given_or_did_not_find(fabric):
    out = verify({"report": "shop_model_report", "pipeline": "pipeline_shop", "api": "shop_api"})
    assert "handover" not in out
    fabric.items[:] = [i for i in fabric.items if i["type"] != "Ontology"]
    out = verify({"ontology": "shop_ontology"})
    assert "handover" not in out and out["lines"][0]["state"] == "not checked"


def test_verify_build_adds_the_data_agent_krusgraph_built_from_this_source(fabric):
    fabric.items.append({"id": AGENT_ID, "displayName": "shop_agent", "type": "DataAgent",
                         "description": "Krusgraph data agent for demo_lh.shop"})
    fabric.items.append({"id": "x-1", "displayName": "someone_elses_agent", "type": "DataAgent", "description": "by hand"})
    out = verify({"semantic_model": "shop_model"})
    assert [ln["item"] for ln in out["handover"]["lines"]] == ["shop_model", "shop_agent"]
    assert out["handover"]["result_lines"][1] == AGENT_LINE


def test_result_leaves_the_block_out_when_there_is_none():
    assert "handover" not in vb.result([])
    assert vb.result([], handover={"title": "Hand-over", "lines": []})["handover"]["title"] == "Hand-over"


# ------------------------------------------------------------------ a Create's answer and the card -------------------

@pytest.fixture
def created(monkeypatch):
    from test_n229_after_create import INFO
    from fabric_backend import seed
    from fabric_backend.infer import plan
    p = plan(seed.schema("shop"))
    monkeypatch.setattr(server, "_source_inputs", lambda workspace, source, schema, keys, confirmed, ctx: (p, dict(INFO)))
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server, "_list_items", lambda ws, headers: [])
    monkeypatch.setattr(server, "_model_reads", lambda *a, **k: {"date_range": None, "whole": set(), "said": []})
    monkeypatch.setattr(server, "_model_replacement", lambda *a, **k: None)
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: [{"schema": "shop", "tables": 7}])
    monkeypatch.setattr(server, "_create_semantic_model", lambda body, ws, token_provider=None: {"status": "Succeeded", "id": MODEL_ID, "mode": "created"})
    monkeypatch.setattr(server, "_create_ontology", lambda body, ws, token_provider=None: {"status": "Succeeded", "id": ONTO_ID, "mode": "created"})


@pytest.mark.fabric_unreachable("find_item_by_name", "workspace_items")   # NET1
def test_a_created_model_and_ontology_carry_their_hand_over_and_a_dry_run_does_not(created):
    dry = json.loads(server.create_semantic_model("demo", "demo_lh", "shop_model", schema="shop"))
    assert "handover" not in dry
    model = json.loads(server.create_semantic_model("demo", "demo_lh", "shop_model", schema="shop", dry_run=False))
    assert model["handover"]["result_lines"] == [SEMANTIC_LINE]
    onto = json.loads(server.create_ontology("demo", "demo_lh", "shop_ontology", schema="shop", dry_run=False))
    assert onto["handover"]["result_lines"] == [ONTOLOGY_LINE]


@pytest.mark.fabric_unreachable("find_item_by_name", "workspace_items")   # NET1
def test_a_failed_create_has_no_hand_over(created, monkeypatch):
    monkeypatch.setattr(server, "_create_semantic_model", lambda body, ws, token_provider=None: {"status": "Failed", "http": 403, "body": "{}"})
    assert "handover" not in json.loads(server.create_semantic_model("demo", "demo_lh", "shop_model", schema="shop", dry_run=False))


def test_the_create_hand_over_by_kind():
    text = f'{{"url": "https://app.fabric.microsoft.com/groups/{WS}/aiskills/{AGENT_ID}"}}'
    ok = {"dry_run": False, "result": {"status": "Succeeded", "id": AGENT_ID}}
    assert server._create_handover("data_agent", ok, {"name": "shop_agent"}, text)["result_lines"] == [AGENT_LINE]
    for kind in ("report", "pipeline", "api", "drift_monitor"):
        assert server._create_handover(kind, ok, {"name": "x"}, text) is None
    assert server._create_handover("data_agent", {"result": {"status": "Succeeded"}}, {"name": "shop_agent"}, text) is None
    assert server._create_handover("data_agent", ok, {"name": "shop_agent"}, "{}") is None   # no workspace named


def test_the_card_shows_the_hand_over_as_one_note_after_a_create_and_on_verify():
    hand = handover.block(WS, {"ontology": {"id": ONTO_ID, "name": "shop_ontology"}})
    answer = {"dry_run": False, "result": {"status": "Succeeded", "id": ONTO_ID}, "handover": hand}
    card = mcp_apps_words.summary_card("create_ontology", answer, {"name": "shop_ontology"})
    note = card["notes"][-1]
    assert note["line"] == mcp_apps_words.HANDOVER_LINE
    assert note["items"] == [mcp_apps_words.plain(ONTOLOGY_LINE)] and MCP in note["items"][0]
    assert not mcp_apps_words.TOOL_NAME.search(" ".join(note["items"]))
    v = mcp_apps_words.verify_card({"summary": "1 item(s): 1 verified, 0 differ, 0 not checked.", "lines": [], "handover": hand})
    assert v["notes"][-1]["line"] == mcp_apps_words.HANDOVER_LINE
    assert "notes" not in mcp_apps_words.summary_card("create_report", {"dry_run": False, "result": {"status": "Succeeded", "id": "r"}})


# ------------------------------------------------------------------ the docs page ------------------------------------

def _docs_section(title: str) -> str:
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    start = text.index(f"\n### {title}\n")
    end = text.index("\n### ", start + 5)
    return text[start:end]


def test_the_page_ask_from_copilot_picks_a_route_by_what_you_have():
    page = _docs_section("Ask from Copilot")
    for route in ("#### You have a semantic model", "#### You have an ontology", "#### You have a data agent"):
        assert route in page
    assert page.count("Not tried by us") >= 3
    assert "Microsoft's status: GA" in page and "Microsoft's status: preview" in page
    for date in ("15 September 2026", "6 November 2026", "26 October 2026", "11 May 2026"):
        assert date in page
    for s in handover.SOURCES:
        assert s["url"] in page
    assert "/docs/get-started/krusgraph-in-copilot-studio" in page
    assert "/docs/build-from-a-plan/fabric-iq-the-same-graph-as-an-ontology" in page
    assert "Service Principal" in page and "ontologyEndpoint" not in page     # the URL's form is in the Fabric IQ section
    assert not NEVER.search(page.replace("Not tried by us", "")), NEVER.search(page)


def test_the_fabric_iq_section_points_at_the_new_page_and_is_not_copied():
    fiq = _docs_section("Fabric IQ: the same graph as an ontology")
    assert "/docs/get-started/ask-from-copilot" in fiq and "ontologyEndpoint" in fiq
    page = _docs_section("Ask from Copilot")
    assert "Why not just Fabric IQ" not in page and "binding checklist" not in page


def test_the_page_is_served_under_get_started(monkeypatch):
    from starlette.testclient import TestClient
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        r = c.get("/docs/get-started/ask-from-copilot", headers={"Accept": "text/html"})
        assert r.status_code == 200 and "Ask from Copilot" in r.text
        assert "/docs/get-started/ask-from-copilot" in c.get("/sitemap.xml").text
