"""Round APPOL3 (18 December 2026): /app's dry run fits a screen. A disclosure in a bubble ("The map", "Where exactly,
and why", "Show definition", "Item by item") is a row of the bubble, not the site's card inside it; an item of the dry
run that Create would make says so once, with its badge "New", not also with "Create will create it." under every
name; the dry run's list starts at the bubble's edge; and the confirm dialog's badges have the colours they have in
the list.

Without a browser: guided_build.card leaves the sentence out for a dry run's new item and keeps every other one (the
update in place, the item already built, "Created." after Create).

In Chromium (tests/appol3_rows_browser.js, the hosted app of tests/test_appol1_app_browser.py: a test Entra app, the
synthetic SAP demo, an in-memory Fabric) at 1280 px light and 390 px dark: each disclosure without border, padding or
background and its summary in the body font at 15 px and at least 44 px high; the six items of the dry run, none
with the sentence, each at most 100 px high while closed (125 px at 390 px, where the name and the kind take two
lines; at 1280 px an item was 156 px); the list at the bubble's edge; "Show
definition" still opens the definition; the dialog's badges as the list's; axe-core (WCAG 2.1 A and AA) and no
sideways scroll at each step. Set APPOL3_SHOTS to a folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from fabric_backend import guided_build
from fabric_backend.workload_api import DECISION_WORDS
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app, the build workspace empty)

SHOTS = os.environ.get("APPOL3_SHOTS", "")
SENTENCE = DECISION_WORDS["create"][0]


def _card(action: str, words: str, dry: bool) -> dict:
    return guided_build.card({"output": "pipeline", "label": "Pipeline", "name": "alpha_pipeline", "type": "DataPipeline",
                              "dry_run": dry, "decision": {"action": action, "words": words}, "answer": {"definition": {}}})


def test_a_new_item_of_the_dry_run_says_new_once():
    assert SENTENCE == "Create will create it."
    got = _card("create", SENTENCE, dry=True)
    assert got["badge"] == "New" and got["words"] == "" and "definition" in got


def test_every_other_card_keeps_its_words():
    assert _card("create", DECISION_WORDS["create"][1], dry=False)["words"] == "Created."
    assert _card("update", DECISION_WORDS["update"][0], dry=True)["words"] == "Create will update it in place."
    assert _card("skip", DECISION_WORDS["skip"][0], dry=True)["words"].startswith("Already built from this plan")
    refused = _card("refuse", "Creating a pipeline needs a permission. An admin grants it.", dry=True)
    assert refused["words"].startswith("Creating a pipeline needs") and "definition" not in refused


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL3-rows-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol3_rows_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["width"] = w
    return out


def test_browser_a_disclosure_is_a_row_of_the_bubble(run):
    assert run["errors"] == []
    seen = run["check"] + run["dry"]
    assert {"Where exactly, and why", "Show definition"} <= {d["text"] for d in seen}
    assert any(d["text"].startswith("The map: 17 tables") for d in run["check"])
    for d in seen:
        assert d["border"] == "0px" and d["padding"] == "0px 0px" and d["margin"] == "0px", d
        assert d["background"] == "rgba(0, 0, 0, 0)", d
        assert d["size"] == "15px" and d["weight"] == "700" and d["family"] == d["body"], d     # the body font, not the heading's
        assert d["height"] >= 44, d


def test_browser_the_dry_runs_items_say_new_once_and_fit(run):
    rows = run["items"]["rows"]
    assert [r["name"] for r in rows] == ["demo_lh_silver", "demo_lh_gold", "demo_lh_pipeline", "demo_lh_model", "demo_lh_report", "demo_lh_agent"]
    for r in rows:
        assert r["badge"] == "New" and "create" in r["cls"].split() and r["summary"] == "Show definition", r
        assert SENTENCE not in r["text"] and r["text"].count("New") == 1, r
        assert r["height"] <= (100 if run["width"] >= 1280 else 125), r     # at 390 px the name and its kind take two lines
    assert run["items"]["indent"] == 0                               # the list starts where the bubble's text starts
    assert run["open"]["pre"] > 100 and run["open"]["summary"] >= 44  # "Show definition" still shows it


def test_browser_the_dialogs_badges_are_the_lists(run):
    by = {r["name"]: r for r in run["items"]["rows"]}
    assert len(run["dialog"]) == 6
    for d in run["dialog"]:
        r = by[d["name"]]
        assert d["badge"] == r["badge"] == "New" and "create" in d["cls"].split(), d
        assert (d["bg"], d["ink"]) == (r["bg"], r["ink"]), (d, r)


def test_browser_axe_and_no_sideways_scroll(run):
    assert set(run["axe"]) == {"check", "dry-run", "definition", "confirm"}
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
