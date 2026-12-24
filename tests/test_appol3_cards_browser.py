"""Round APPOL3 (4) (18 December 2026): /app's check and verify cards say each count once and each step on its own
lines. The check's card draws "40 of 41 checks hold against the rows" and "3 totals would count twice" as tiles and
then said "40 of 41 checks hold." and "3 header amounts would count twice." again as the first two lines under them;
the card now leaves out a line whose count its tile shows (guided_app._not_on_a_tile; the start tool's own answer is
unchanged, and a line stays when its tile is not drawn). verify's four tiles share one row where the bubble has room
(they were three and one alone), and a next step is its name with the reason on the line under it (it ran on as
"Run the pipeline once In Fabric, open the pipeline and choose Run.").

Without a browser: the rule, on the synthetic SAP demo through /app's own step endpoint and on plain lists.

In Chromium (tests/appol3_cards_browser.js; the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and
390 px dark: the check's tiles and lines, verify's tiles in one row (two rows of two at 390 px), each next step's
name and reason, axe-core (WCAG 2.1 A and AA) and no sideways scroll. Set APPOL3_SHOTS to keep the screenshots."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, start_flow  # noqa: E402
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: E402,F401  (APPOL1's hosted app)

SHOTS = os.environ.get("APPOL3_SHOTS", "")
CHECK = {"workspace": "demo", "source": "demo_lh", "schema": "dbo", "step": "check"}


def test_a_line_is_left_out_only_when_its_tile_is_drawn():
    lines = ["40 of 41 checks hold.", "3 header amounts would count twice.", "Data products: Order to cash: 5 of 7 products present."]
    both = {"checks": 41, "hold": 40, "doubled_totals": 3}
    assert guided_app._not_on_a_tile(lines, both) == lines[2:]
    assert guided_app._not_on_a_tile(lines, {"checks": 41, "hold": 40}) == lines[1:]        # no tile for the totals: its line stays
    assert guided_app._not_on_a_tile(lines, {"tables": 2, "links": 1}) == lines               # no tile, nothing left out
    assert guided_app._not_on_a_tile(["1 header amount would count twice.", "No total counts twice."], both) == []
    kept = ["17 of the 18 tables have a key the rules could prove; 1 has none (sap_notes).", "40 of 41 checks hold, said twice."]
    assert guided_app._not_on_a_tile(kept, both) == kept                                      # only the exact sentences


def test_on_the_sap_demo_the_card_says_each_count_once_and_the_start_tool_as_before(monkeypatch):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    a, _, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    said = {}
    guide = start_flow.guide

    def recording(*args, **kw):
        out = guide(*args, **kw)
        if isinstance(out, dict) and out.get("stage") == "check":
            said["lines"] = list(out.get("lines") or [])
        return out
    monkeypatch.setattr(start_flow, "guide", recording)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        assert s.sign_in(c, fake, s.tok(priv)).status_code == 302
        v = s.step(c, CHECK).json()
    assert v["stage"] == "check" and v["counts"]["checks"] == 41 and v["counts"]["hold"] == 40 and v["counts"]["doubled_totals"] == 3
    assert v["say"] == "17 tables, 24 links, 1 needs you."
    assert not any("checks hold" in x or "count twice" in x for x in v["lines"]), v["lines"]
    assert len(v["lines"]) == 1 and v["lines"][0].startswith("Data products: ")
    # the start tool's own answer still has both lines
    assert said["lines"][:2] == ["40 of 41 checks hold.", "3 header amounts would count twice."]


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL3-cards-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol3_cards_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["width"] = w
    return out


def test_browser_the_check_says_each_count_once(run):
    assert run["errors"] == []
    c = run["check"]
    assert [(t["value"], t["label"]) for t in c["tiles"]] == [
        ("17", "tables read"), ("24", "links proposed"), ("40 of 41", "checks hold against the rows"), ("1", "needs you"),
        ("3", "totals would count twice")]
    assert c["line"] == "17 tables, 24 links, 1 needs you."
    assert len(c["lines"]) == 1 and c["lines"][0].startswith("Data products: "), c["lines"]


def test_browser_verifys_tiles_share_a_row(run):
    t = run["verify"]["tiles"]
    assert [x["label"] for x in t] == ["items read back", "match the dry run", "differ", "not checked"]
    rows = sorted({x["top"] for x in t})
    if run["width"] >= 1280:
        assert len(rows) == 1, t
    else:
        assert [sum(1 for x in t if x["top"] == r) for r in rows] == [2, 2], t      # no tile alone on a row


def test_browser_a_next_step_is_its_name_and_the_reason_under_it(run):
    steps = run["verify"]["steps"]
    assert steps and steps[0]["name"] == "Run the pipeline once"
    assert steps[0]["why"] == "In Fabric, open the pipeline and choose Run."
    assert run["verify"]["marker"] == "list-item"                     # still a numbered list
    for x in steps:
        assert x["why"] and x["under"] and x["left"], x
        assert x["text"].split("\n")[0] == x["name"] and x["ink"] != x["muted"], x


def test_browser_axe_and_no_sideways_scroll(run):
    assert set(run["axe"]) == {"check", "verify", "next-steps"}
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
