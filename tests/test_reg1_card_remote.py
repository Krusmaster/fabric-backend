"""Round REG1: the server card lists /mcp/connect, the address in server.json, behind KRUSGRAPH_CARD_CONNECT_URL=1.

Off (the default) the card is byte for byte as before. On, it names /mcp/connect only while client registration is in
effect; /mcp/read is never listed. No network: the card is built in process."""
import json
from pathlib import Path

import pytest

from fabric_backend import card_remote, discovery

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    for name in (card_remote.SWITCH, "KRUSGRAPH_CLIENT_REGISTRATION"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize("registration", ["", "1"])
def test_off_the_card_is_byte_for_byte_as_before(env, registration):
    env.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    card = discovery.server_card()
    assert card["remotes"][0]["url"] == "https://krusgraph.test/mcp"
    env.setenv(card_remote.SWITCH, "0")
    assert json.dumps(discovery.server_card()) == json.dumps(card)


def test_on_with_registration_the_card_names_connect(env, monkeypatch):
    from fabric_backend import pages
    monkeypatch.setattr(pages, "_registration_on", lambda: True)
    before = discovery.server_card()
    env.setenv(card_remote.SWITCH, "1")
    card = discovery.server_card()
    assert card["remotes"][0]["url"] == "https://krusgraph.test/mcp/connect"
    assert card["remotes"][0]["supportedProtocolVersions"] == before["remotes"][0]["supportedProtocolVersions"]
    assert {k: v for k, v in card.items() if k != "remotes"} == {k: v for k, v in before.items() if k != "remotes"}
    assert "/mcp/read" not in json.dumps(card)


def test_on_without_registration_stays_at_mcp(env, monkeypatch):
    from fabric_backend import pages
    monkeypatch.setattr(pages, "_registration_on", lambda: False)
    env.setenv(card_remote.SWITCH, "yes")
    assert discovery.server_card()["remotes"][0]["url"] == "https://krusgraph.test/mcp"


def test_card_url_reads_only_the_switch_and_the_page_variables():
    v = {"MCP_URL": "https://a.test/mcp", "CONNECT_URL": "https://a.test/mcp/connect", "CLIENT_REGISTRATION": "1"}
    assert card_remote.card_url(v, environ={}) == "https://a.test/mcp"
    assert card_remote.card_url(v, environ={card_remote.SWITCH: "on"}) == "https://a.test/mcp/connect"
    assert card_remote.card_url({**v, "CLIENT_REGISTRATION": ""}, environ={card_remote.SWITCH: "1"}) == "https://a.test/mcp"


def test_server_json_lists_one_remote_and_not_the_read_address():
    sj = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert sj["remotes"] == [{"type": "streamable-http", "url": "https://krusgraph.com/mcp/connect"}]
    assert "/mcp/read" not in json.dumps(sj)
    doc = (ROOT / "docs" / "MCP-REGISTRY.md").read_text(encoding="utf-8")
    assert "State on 24 December 2026" in doc and card_remote.SWITCH in doc and "/mcp/read" in doc
