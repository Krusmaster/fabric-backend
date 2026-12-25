"""Rounds SLASH1 and ONTO4 (25 December 2026).

SLASH1: /docs/ answered 404. A docs address with a trailing slash now answers 301 (the status of the site's other moved
addresses) to the same address without it, with its query string; /, /mcp/, /mcp/read/ and /healthz answer as before
(Starlette's own 307 for a trailing slash outside the docs, untouched by this round).

ONTO4: with KRUSGRAPH_ONTOLOGY_HONEST_CHECK=1, verify_build's fix for "graph items exist, none carries the ontology's
name" says what Microsoft Learn says: the graph is optional and is managed from the ontology under Home > Manage > Graph
(https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, page updated 2026-11-17, read
2026-12-25). Off (the default) the answer is byte for byte as before, so the goldens are unchanged.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import docs_slash, ontology_honest, server
from fabric_backend import verify_build as vb

TESTS = Path(__file__).parent
SWITCH = "KRUSGRAPH_ONTOLOGY_HONEST_CHECK"
OTHERS = [{"type": "GraphModel", "displayName": "wind"}, {"type": "graph", "displayName": "mill"}]


@pytest.fixture(scope="module")
def client():
    with TestClient(server.build_app()) as c:
        yield c


# ------------------------------------------------------------------ SLASH1 ---------------------------------------------

def test_docs_with_a_slash_redirects_to_docs(client):
    r = client.get("/docs/", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/docs"
    assert client.get("/docs/").status_code == 200


def test_a_docs_page_with_a_slash_redirects(client):
    r = client.get("/docs/concepts/worked-example/", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/docs/concepts/worked-example"
    assert client.get("/docs/concepts/worked-example/").status_code == 200


def test_the_query_string_is_kept(client):
    r = client.get("/docs/concepts/worked-example/?utm_source=x&a=1", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/docs/concepts/worked-example?utm_source=x&a=1"
    r = client.get("/docs/?q=keys", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/docs?q=keys"


def test_no_redirect_to_a_missing_page_and_moved_pages_still_move(client):
    assert client.get("/docs/no-such-page/", follow_redirects=False).status_code == 404
    r = client.get("/docs/concepts/how-it-works/", follow_redirects=False)          # DS1, as before
    assert r.status_code == 301 and r.headers["location"] == "/docs/concepts/the-short-version"
    assert client.get("/docs/concepts/worked-example", follow_redirects=False).status_code == 200


def test_mcp_healthz_and_root_behave_as_before(client):
    for path in ("/mcp/", "/mcp/read/"):
        r = client.post(path, json={}, follow_redirects=False)
        assert r.status_code == 307 and r.headers["location"].endswith(path.rstrip("/")), path   # Starlette's, not SLASH1's
    assert client.get("/healthz").status_code == 200
    r = client.get("/healthz/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"].endswith("/healthz")
    assert client.get("/", follow_redirects=False).status_code == 200


@pytest.mark.parametrize("path", ["/", "/mcp/", "/mcp/read/", "/healthz/", "/api/x/", "/docsx/", "/docs", "/docs/why"])
def test_the_rule_covers_only_docs_addresses_with_a_slash(path):
    assert docs_slash.slash_target(path, "a=1", lambda bare: True) is None


# ------------------------------------------------------------------ ONTO4 ----------------------------------------------

def test_off_the_fix_is_as_before(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)
    off = json.loads((TESTS / "fixtures" / "onto2" / "verify_off.json").read_text(encoding="utf-8"))
    assert vb.ontology_state("shop_ontology", OTHERS) == off["states"]["other"]
    assert vb.ontology_state("shop_ontology", OTHERS)["fix"] == vb.GRAPH_FIX


def test_on_the_new_fix_text_matches_learn(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")
    s = vb.ontology_state("shop_ontology", OTHERS)
    assert s["state"] == "not checked" and s["fix"] == ontology_honest.GRAPH_FIX
    assert s["fix"]["label"] == "Check the ontology's graph (optional)" and s["fix"]["action"] == "open_ontology"
    how = s["fix"]["how"]
    assert "The graph is optional." in how and "Home > Manage > Graph" in how
    assert "refresh its graph" not in how and "nothing else builds it" not in how
    assert "Build the ontology's graph" not in json.dumps(s)
    out = vb.result([vb.line("ontology", "shop_ontology", {"differences": [], "checked": {"entity_types": 7}}, state_check=s)], None)
    assert out["fixes"] == [{"item": "shop_ontology", **ontology_honest.GRAPH_FIX}]
    assert ontology_honest.LEARN_GRAPH in (Path(ontology_honest.__file__).read_text(encoding="utf-8"))
