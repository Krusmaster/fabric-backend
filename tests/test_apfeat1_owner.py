"""Round APFEAT1 (18 December 2026): each stage of /app's map (the studio view, VL4c) says which mascot owns it, by the
stage's id and with VL5's mapping of the colours: Onto the Source, the Plan and Lineage, the Thinker the Decisions and
the Dry runs, the Builder the Built items and the Read-back. The name is text in the stage's ink; the figure is the
site's own still picture (static/mascots/<kind>.webp), decoration (aria-hidden), hidden by the site's mascot switch. A
still picture: nothing moves, with or without reduced motion.

In Chromium (tests/apfeat1_owner_browser.js, tests/test_vl6_split_agent.py's hosted app, driven to the dry run): at
1280 px light (the split) and 390 px dark with reduced motion (the Map choice): each stage's owner, its name, picture
and colour, the stage's button keeps its name, the pictures are served, the mascot switch, axe-core, no sideways scroll,
targets at least 44 px."""
from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

from fabric_backend import pages, studio_state as ss
from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APFEAT1_SHOTS", "")            # a folder for screenshots, when set
STUDIO = ROOT / "fabric_backend" / "static" / "studio"
JS = (STUDIO / "studio.js").read_text(encoding="utf-8")
CSS = (STUDIO / "studio.css").read_text(encoding="utf-8")
OWNERS = {"source": "onto", "plan": "onto", "decisions": "thinker", "dry_runs": "thinker", "built": "builder",
          "read_back": "builder", "lineage": "onto"}
NAMES = {"onto": "Onto", "thinker": "Thinker", "builder": "Builder"}


def test_the_owners_are_vl5s_mapping_of_the_colours():
    assert [sid for sid, _ in ss.STAGES] == list(OWNERS)
    js = dict(re.findall(r"(\w+): '(thinker|builder)'", JS.split("var OWNER = {", 1)[1].split("}", 1)[0]))
    assert js == {k: v for k, v in OWNERS.items() if v != "onto"} and "OWNER[id] || 'onto'" in JS
    for who in ("thinker", "builder"):                     # studio.css: the stages whose accent is that mascot
        rule = re.search(r'((?:\.studio-stage\[data-stage="[a-z_]+"\](?:, )?)+) \{ --studio-stage: var\(--studio-' + who, CSS).group(1)
        assert re.findall(r'data-stage="([a-z_]+)"', rule) == [k for k, v in OWNERS.items() if v == who]


def test_the_pictures_are_the_sites_own_and_the_switch_hides_them():
    for who in NAMES:
        assert f'.studio-owner[data-owner="{who}"] .studio-owner-fig {{ background-image: url(/static/mascots/{who}.webp) }}' in CSS
        assert (pages.STATIC_DIR / "mascots" / f"{who}.webp").is_file()
    assert 'html[data-mascots="off"] .studio-owner-fig { display: none }' in CSS
    assert "color: var(--studio-stage-ink)" in CSS.split(".studio-owner {", 1)[1].split("}", 1)[0]
    block = CSS.split("/* APFEAT1:", 1)[1].split(".studio-reason", 1)[0]
    assert "animation" not in block and "transition" not in block     # a still picture


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light", "0"), ("390-dark-reduce", 390, 844, "dark", "1")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme, reduce = request.param
    r = subprocess.run(["node", str(TESTS / "apfeat1_owner_browser.js"), served["origin"], str(w), str(h), scheme, reduce,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_each_stage_names_its_owner(run):
    assert run["errors"] == []
    st = run["stages"]
    assert [x["id"] for x in st] == list(OWNERS)
    for x in st:
        who = OWNERS[x["id"]]
        assert x["owner"] == who and x["text"] == f"{NAMES[who]}\u2019s stage"
        assert x["afterHeading"] and not x["inButton"]                  # the stage's button keeps its own name
        assert x["hidden"] == "true" and f"/static/mascots/{who}.webp" in x["bg"] and x["size"] == [28, 28]
        assert x["ink"] == x["accent"]                                  # the name in the stage's own ink
        assert x["motion"] == ["none", "0s"]
    assert not any("stage" in n.split(". ")[-1].lower() and "\u2019s" in n for n in run["nodeNames"])


def test_browser_the_pictures_are_served(run):
    assert run["pictures"] == {f"/static/mascots/{w}.webp": [200, "image/webp"] for w in NAMES}


def test_browser_the_mascot_switch_hides_the_pictures_not_the_names(run):
    assert run["off"]["display"] == "none" and run["off"]["shown"] and run["off"]["text"] == "Onto\u2019s stage"


def test_browser_axe_sideways_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["minTarget"] >= 44, run["minTarget"]
