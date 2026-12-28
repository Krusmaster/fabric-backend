"""SWALL2: the parts of /app that are behind switches, on the page at once. With KRUSGRAPH_STUDIO_SPLIT and
KRUSGRAPH_AUDIT or KRUSGRAPH_SWEEP on, the audit's buttons and the Clean up view took cells of the split view's grid:
the chat was about 200 px high and its buttons were cut off. And the Clean up view, which belongs below, came above the
audit the page opens on. Invented workspaces; Fabric is faked (tests/test_vl4c_studio_view.py's server)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from fabric_backend import guided_agent, guided_app, guided_audit, guided_cleanup, guided_studio
from test_vl4c_studio_view import served  # noqa: F401 - the hosted app on localhost, signed in through AP1's path

TESTS = Path(__file__).resolve().parent
TOGETHER = ("KRUSGRAPH_STUDIO_VIEW", "KRUSGRAPH_STUDIO_SPLIT", "KRUSGRAPH_AGENT_PANE", "KRUSGRAPH_AUDIT", "KRUSGRAPH_SWEEP")


@pytest.fixture
def together(monkeypatch):
    for name in TOGETHER:
        monkeypatch.setenv(name, "1")


def test_the_clean_up_view_comes_after_the_audit(together):
    page = guided_app.page_html("Alex Example")
    parts = [guided_studio.page_parts(), guided_audit.page_parts(), guided_cleanup.page_parts(), guided_agent.page_parts()]
    assert all(p and page.count(p["body"]) == 1 and page.count(p["script"]) == 1 for p in parts)
    chat, audit, cleanup = (page.index(x) for x in ('<div class="app-chat">', 'id="audit-root"', 'id="cleanup"'))
    assert chat < audit < cleanup < page.index("<noscript>")


def test_the_split_view_keeps_its_two_columns_beside_the_audit_and_the_clean_up_view(together, served):  # noqa: F811
    r = subprocess.run(["node", str(TESTS / "swall2_app_together_browser.js"), served["origin"]], capture_output=True,
                       text=True, timeout=300, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    assert out["errors"] == []
    opens, split = out["opens"], out["split"]
    assert opens["chat"] is None and opens["map"] is None and opens["audit"]["bottom"] <= opens["cleanup"]["top"]
    # the footer comes after them all: it lay over the audit's own buttons, which then could not be pressed
    assert opens["cleanup"]["bottom"] <= opens["footer"]["top"] and split["cleanup"]["bottom"] <= split["footer"]["top"]
    assert split["audit"] is None and not split["sideways"] and not opens["sideways"]
    assert split["modes"]["height"] <= 60 and split["modes"]["bottom"] <= split["chat"]["top"]
    # the chat on the left and the map on the right, level and tall; the first choice is inside the chat's own box
    assert split["chat"]["right"] <= split["map"]["left"] and abs(split["chat"]["top"] - split["map"]["top"]) <= 2
    assert split["chat"]["height"] >= 548 and split["map"]["height"] >= 548
    assert split["input"]["top"] <= split["chip"]["top"] and split["chip"]["bottom"] <= split["input"]["bottom"] <= split["chat"]["bottom"] + 1
    assert split["cleanup"]["top"] >= split["chat"]["bottom"]
    # the chat's log scrolls in its own box beside the map, so the keyboard reaches it there (WCAG 2.1.1), and only there
    assert out["logTab"] == ["0", None]
    assert out["printed"] == ["left out", "left out", "static"]          # they were printed over a care report's lines
    # on a phone the audit's card is scrolled to just under the site's header (80 px); the chat's also under the map's bar
    assert out["phoneAudit"] == 80 < out["phoneChat"]


def test_check_links_to_the_app_only_while_it_is_open(monkeypatch):
    from fabric_backend import check_chips
    monkeypatch.setenv(check_chips.ENV, "1")
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    assert 'href="/app"' in check_chips.page_parts()["card"]
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    assert check_chips.page_parts() is None
