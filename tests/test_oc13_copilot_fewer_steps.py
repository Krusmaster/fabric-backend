"""OC13 (11 December 2026): fewer steps from a Krusgraph data product to Microsoft's Copilot, from public sources only.

- create_data_agent's `ontology`: the ontology of the workspace as another data source of the agent (the staging API's
  FabricItem data source; DataAgentSupportedItemType lists Ontology in microsoft/fabric-rest-api-specs). Present only when
  asked for; a dry run first; a missing permission is kind consent; an ontology that is not there changes nothing.
- The semantic model's Hand-over line: a named agent with the Fabric capability, as text for Agent Builder and as an app
  package for the admin (declarative agent schema 1.9, app manifest 1.31). Present only for a semantic model.
- The data agent's Hand-over line starts at the agent's own page.

Synthetic data only (the shop of seed.py); Fabric's REST API is replaced by test doubles; no network. None of these
routes has been tried by us, and every line says so.
"""
import base64
import io
import json
import re
import struct
import zipfile

import pytest

from fabric_backend import data_agent, handover, server
from test_creating_tools import FakeFabric, Resp, WS, fake, shop  # noqa: F401  (the staging API in memory)

MODEL_ID = "33333333-3333-3333-3333-333333333333"
ONTO = {"id": "44444444-4444-4444-4444-444444444444", "displayName": "shop_ontology", "type": "Ontology",
        "description": "Created by Krusgraph from shop_lh (shop)"}
NEVER = re.compile(r"\bintegrated\b|\bpartner|\bcertified\b|validated by Microsoft|\bworks with\b|one-click|the only\b|"
                   r"\bfaster\b|\bsaves?\b|\bsaving|\bminutes?\b|\bseconds?\b|generally available|seamless", re.I)


# ------------------------------------------------------------------ (a) the ontology as a data source -----------------

class WithOntology(FakeFabric):
    """The staging API, with the ontology's data source given its own id."""

    def _hit(self, method, url, **k):
        if method == "post" and url.endswith("/staging/datasources") and (k.get("json") or {}).get("type") == "FabricItem":
            self.calls.append((method, url.split("/v1/")[1], k.get("json"), k.get("params")))
            for needle, resp in self.fail.items():
                if needle == "ontology":
                    return resp
            ds = {"id": "ds-onto", **k["json"], "fabricItemType": "Ontology"}
            self.datasources.append(ds)
            return Resp(201, ds)
        return super()._hit(method, url, **k)


@pytest.fixture
def onto_fake(monkeypatch):
    import requests

    def install(items=(ONTO,), **kw):
        f = WithOntology(**kw)
        for m in ("get", "post", "patch", "put"):
            monkeypatch.setattr(requests, m, (lambda method: lambda url, **k: f._hit(method, url, **k))(m))
        monkeypatch.setattr(server, "_list_items", lambda ws, headers: [dict(i) for i in items])
        return f
    return install


def test_the_ontology_source_is_the_specifications_fabric_item_reference():
    assert data_agent.ontology_source({"id": "o-1", "workspaceId": "w-1"}) == {
        "type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": "o-1", "workspaceId": "w-1"}}


def test_without_ontology_nothing_about_it_is_said_or_sent(shop, onto_fake):  # noqa: F811
    f = onto_fake()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop"))
    assert "ontology" not in out and not any("FabricItem" in r for r in out["rest"])
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Succeeded" and "ontology" not in out["result"]
    assert not [c for c in f.calls if c[0] == "post" and (c[2] or {}).get("type") == "FabricItem"]


def test_the_dry_run_names_the_ontology_and_sends_nothing(shop, onto_fake):  # noqa: F811
    f = onto_fake()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="shop_ontology"))
    o = out["ontology"]
    assert o["found"] is True and o["id"] == ONTO["id"] and o["from_this_plan"] is True
    assert o["words"].startswith("Adds the ontology shop_ontology as another data source of the agent.")
    assert "preview" in o["status"] and o["status"].endswith("Not tried by us.")
    assert o["source"]["url"] == "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-ontology-sources"
    assert any("FabricItem" in r and "the ontology" in r for r in out["rest"])
    assert not [c for c in f.calls if c[0] != "get"]                    # a dry run writes nothing


def test_create_adds_the_ontology_before_publishing_and_reuses_it_after(shop, onto_fake):  # noqa: F811
    f = onto_fake()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology=ONTO["id"], dry_run=False))
    res = out["result"]
    assert res["status"] == "Succeeded" and res["ontology"]["state"] == "added" and res["ontology"]["datasource_id"] == "ds-onto"
    posts = [c for c in f.calls if c[0] == "post"]
    onto_at = next(i for i, c in enumerate(posts) if (c[2] or {}).get("type") == "FabricItem")
    publish_at = next(i for i, c in enumerate(posts) if c[1].endswith("/staging/publish"))
    assert onto_at < publish_at
    assert posts[onto_at][2] == {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": ONTO["id"], "workspaceId": WS}}
    assert not [c for c in f.calls if "ds-onto" in c[1]]                # no examples, topics or selection on the ontology
    f.calls.clear()
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="shop_ontology", dry_run=False))
    assert out["result"]["ontology"]["state"] == "reused"
    assert not [c for c in f.calls if c[0] == "post" and (c[2] or {}).get("type") == "FabricItem"]


def test_an_ontology_krusgraph_did_not_build_from_this_plan_is_said(shop, onto_fake):  # noqa: F811
    onto_fake(items=({**ONTO, "description": "made by hand"},))
    o = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="shop_ontology"))["ontology"]
    assert o["found"] is True and o["from_this_plan"] is False and "did not build it from this source and schema" in o["words"]


def test_no_such_ontology_the_dry_run_says_so_and_create_changes_nothing(shop, onto_fake):  # noqa: F811
    f = onto_fake(items=())
    dry = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="nope"))
    assert dry["ontology"]["found"] is False and "create_ontology" in dry["ontology"]["words"]
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="nope", dry_run=False))
    assert out["kind"] == "not_found" and "result" not in out
    assert not [c for c in f.calls if c[0] != "get"]


def test_a_refused_ontology_is_said_and_the_agent_stands_a_missing_permission_is_consent(shop, onto_fake):  # noqa: F811
    onto_fake(fail={"ontology": Resp(400, {"errorCode": "InvalidRequest", "message": "no"})})
    res = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="shop_ontology", dry_run=False))["result"]
    assert res["status"] == "Succeeded" and res["ontology"]["state"] == "refused" and res["ontology"]["http"] == 400
    assert "Add an ontology" in res["ontology"]["words"] and "published" in res["log"]
    onto_fake(fail={"ontology": Resp(403, {"errorCode": "InsufficientScopes", "message": "scope"})})
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", ontology="shop_ontology", dry_run=False))
    assert out["kind"] == "consent" and out["result"]["step"] == "adding the ontology as a data source"


def test_the_parameter_is_described():
    from fabric_backend import tool_params
    text = tool_params.AgentOntology.__metadata__[0].description
    assert "preview" in text and 'Default ""' in text


# ------------------------------------------------------------------ (b) a named agent for the semantic model ----------

def _png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_only_the_semantic_model_line_carries_the_named_agent():
    out = handover.block(WS, {"semantic_model": {"id": MODEL_ID, "name": "shop_model"},
                              "ontology": {"id": ONTO["id"], "name": "shop_ontology"},
                              "data_agent": {"id": "a-1", "name": "shop_agent"}})
    by = {ln["kind"]: ln for ln in out["lines"]}
    assert "copilot_agent" in by["semantic_model"]
    assert "copilot_agent" not in by["ontology"] and "copilot_agent" not in by["data_agent"]
    assert handover.block(WS, {"ontology": {"id": ONTO["id"], "name": "o"}})["lines"][0].get("copilot_agent") is None


def test_agent_builder_text_and_steps():
    a = handover.copilot_agent(WS, MODEL_ID, "shop_model")
    assert a["status"] == "Microsoft's status: GA (Learn, Use Fabric IQ in Microsoft 365 Agent Builder, 3 December 2026)."
    assert a["tried"] == "Not tried by us." and "Krusgraph uploads nothing." in a["words"]
    ab = a["agent_builder"]
    assert ab["name"] == "Ask shop_model" and "shop_model" in ab["instructions"] and len(ab["starters"]) == 3
    assert ab["steps"][0].startswith("In Microsoft 365 Copilot, select New agent, then Skip")
    assert any("turn on Fabric" in s for s in ab["steps"])
    assert "http" not in ab["instructions"]                         # Learn: no endpoint URLs in the instructions
    assert [s["date"] for s in a["sources"]] == ["3 December 2026", "30 November 2026", "10 December 2026"]
    for text in [a["words"], a["needs"], ab["description"], ab["instructions"], *ab["steps"], *a["package"]["admin_steps"]]:
        assert not NEVER.search(text), text


def test_the_package_is_a_declarative_agent_with_the_fabric_capability():
    p = handover.agent_package(WS, MODEL_ID, "shop_model")
    files = p["files"]
    assert set(files) == {"manifest.json", "declarativeAgent.json", "color.png", "outline.png"} and p["base64"] == ["color.png", "outline.png"]
    da = json.loads(files["declarativeAgent.json"])
    assert da["version"] == "v1.9" and da["$schema"].endswith("/declarative-agent/v1.9/schema.json")
    assert da["capabilities"] == [{"name": "Fabric"}] and "actions" not in da
    assert len(da["name"]) <= 100 and len(da["description"]) <= 1000 and len(da["instructions"]) <= 8000
    assert 1 <= len(da["conversation_starters"]) <= 6
    m = json.loads(files["manifest.json"])
    assert m["manifestVersion"] == "1.31" and m["$schema"].endswith("/teams/v1.31/MicrosoftTeams.schema.json")
    assert m["copilotAgents"] == {"declarativeAgents": [{"id": "declarativeAgent", "file": "declarativeAgent.json"}]}
    for key in ("manifestVersion", "version", "id", "developer", "name", "description", "icons", "accentColor"):
        assert key in m
    assert len(m["name"]["short"]) <= 30 and len(m["description"]["short"]) <= 80
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}", m["id"])
    assert _png_size(base64.b64decode(files["color.png"])) == (192, 192)
    assert _png_size(base64.b64decode(files["outline.png"])) == (32, 32)


def test_the_zip_holds_the_same_four_files_and_the_same_model_gives_the_same_package():
    p = handover.agent_package(WS, MODEL_ID, "shop_model")
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(p["zip_base64"])))
    assert z.namelist() == ["manifest.json", "declarativeAgent.json", "color.png", "outline.png"]
    assert z.read("declarativeAgent.json").decode("utf-8") == p["files"]["declarativeAgent.json"]
    assert base64.b64encode(z.read("color.png")).decode("ascii") == p["files"]["color.png"]
    assert p == handover.agent_package(WS, MODEL_ID, "shop_model")
    other = json.loads(handover.agent_package(WS, "m-2", "other_model")["files"]["manifest.json"])
    assert other["id"] != json.loads(p["files"]["manifest.json"])["id"]
    assert p["zip_name"] == "copilot_agent_shop_model.zip"


def test_a_long_model_name_stays_within_the_limits():
    long = "x" * 200
    p = handover.agent_package(WS, MODEL_ID, long)
    m, da = json.loads(p["files"]["manifest.json"]), json.loads(p["files"]["declarativeAgent.json"])
    assert len(m["name"]["short"]) <= 30 and len(m["name"]["full"]) <= 100 and len(da["name"]) <= 100
    assert len(m["description"]["short"]) <= 80


# ------------------------------------------------------------------ (c) the data agent's page -------------------------

def test_the_data_agent_line_starts_at_its_page():
    ln = handover.line("data_agent", "shop_agent", WS, "a-1")
    assert ln["link"] == f"https://app.fabric.microsoft.com/groups/{WS}/aiskills/a-1"
    assert ln["said"].startswith(f"shop_agent (data agent): its page in Fabric: {ln['link']}. In Fabric, open the agent")


# ------------------------------------------------------------------ the docs page ------------------------------------

def test_the_page_lists_the_shortest_route_first_and_the_new_ones():
    from test_oc10_copilot_handover import _docs_section
    page = _docs_section("Ask from Copilot")
    order = [page.index(h) for h in ("#### You have a semantic model", "#### You want a named agent for the semantic model",
                                     "#### You have a data agent", "#### You have an ontology",
                                     "#### You build your own agent in Copilot Studio")]
    assert order == sorted(order)
    assert "Agents** → **All agents** → **Add agent**" in page and '{"name": "Fabric"}' in page
    assert 'ontology="shop_ontology"' in page and "never uploads or publishes it" in page
    for date in ("3 December 2026", "30 November 2026", "10 December 2026"):
        assert date in page
    assert data_agent.ONTOLOGY_DOC["url"] in page
    assert not NEVER.search(page.replace("Not tried by us", "")), NEVER.search(page)
