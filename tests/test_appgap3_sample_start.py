"""Round APPGAP3 (d6, d7 of the /app gap analysis): where the synthetic shop sample sits at the start tool's first step,
and how a sample answer says which steps the sample skips. Both are answers of the start tool, which the MCP server and
/app share, so each is pinned in both places.

d6: the sample is its own offer, never one of the workspaces. It carries its hint ("A synthetic shop: ..."). Where no
workspace can be used (the list is empty, or no workspace is on a capacity) it is the first action and the primary one;
with usable workspaces it comes after them, under Details as before. /app draws it in a group of its own under the
workspaces (`apart`), or first and primary where the start answer puts it first.

d7: every sample answer has `skipped` ({steps: [1], line}); the path's note for step 1 says "nothing to choose". /app
says the line once, on the sample's Check. The sample's own facts are unchanged: 6 of 6 keys, 6 of 6 links, and one
link to decide (orders.ship_to_id -> addresses).

No switch: a wording and ordering change. Everything runs on synthetic data, with no network."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import coach, guided_app, server, start_flow as sf

STATIC = Path(sf.__file__).with_name("static")
WORKSPACES = {"step": "workspace", "items": [{"name": "demo"}, {"name": "build"}]}
EMPTY = {"step": "workspace", "items": []}
NO_CAPACITY = {"step": "workspace", "items": [{"name": "demo", "hint": "no capacity: assign one"},
                                              {"name": "build", "hint": "no capacity: assign one"}]}
BANNED = re.compile(r"\b(proven|integrated with|works with|partner|certified|GA|validated|the only|seamless|one-click|"
                    r"self-learning|stores nothing|verified|official|endorsed)\b", re.I)


def _sample_actions(a: dict) -> list[dict]:
    return [x for x in a["actions"] if x.get("kind") == "sample"]


# ------------------------------------------------------------------ d6: the MCP start tool -----------------------------

@pytest.mark.parametrize("options", [EMPTY, NO_CAPACITY], ids=["empty", "no-capacity"])
def test_without_a_usable_workspace_the_sample_is_first_and_primary(options):
    a = sf.guide(options=options)
    first = a["actions"][0]
    assert first["kind"] == "sample" and first["primary"] is True and first["arguments"] == {"sample": True}
    assert first["hint"] == sf.SAMPLE_HINT and not first.get("more")
    assert len(_sample_actions(a)) == 1


def test_with_workspaces_the_sample_comes_after_them_apart_and_under_details():
    a = sf.guide(options=WORKSPACES)
    kinds = [x["kind"] for x in a["actions"]]
    assert kinds == ["choose", "choose", "sample"]
    sample = a["actions"][-1]
    assert sample["more"] is True and not sample.get("primary") and sample["hint"] == sf.SAMPLE_HINT


def test_without_a_list_the_sample_follows_list_my_workspaces_and_is_not_primary():
    a = sf.guide()
    assert [x["label"] for x in a["actions"]] == ["List my workspaces", "Show me on the synthetic shop sample"]
    assert not a["actions"][1].get("primary") and a["actions"][1]["hint"] == sf.SAMPLE_HINT


def test_the_coach_names_the_sample_first_where_no_workspace_can_be_used():
    a = sf.guide(options=EMPTY)
    c = coach.coach("start", {}, a)
    assert c["primary"]["label"] == "Show me on the synthetic shop sample"
    assert "Possible next step for the user: Show me on the synthetic shop sample" in c["text"]
    assert coach.coach("start", {}, sf.guide())["primary"]["label"] == "List my workspaces"      # as before


# ------------------------------------------------------------------ d7: the MCP start tool -----------------------------

@pytest.mark.parametrize("step", [None, "decide", "dry_run", "create"])
def test_every_sample_answer_says_which_steps_it_skips(step):
    a = json.loads(server.start(sample=True, step=step or ""))
    assert a["skipped"] == {"steps": [1], "line": sf.SKIPPED_LINE}
    one = a["path"][0]
    assert one["state"] == "skipped" and one["note"] == sf.SKIPPED_NOTE
    assert "skipped on the sample: 1" in a["done_line"].lower()


def test_your_own_data_has_no_skipped_steps():
    for a in (sf.guide(), sf.guide(workspace="demo", source="demo_lh", schema="dbo", step="check")):
        assert "skipped" not in a and all(p["state"] != "skipped" for p in a["path"])


def test_the_samples_facts_are_unchanged():
    a = json.loads(server.start(sample=True))
    proof = a["found"]["proof"]
    assert (proof["keys_unique"], proof["keys"]) == (6, 6)
    assert (proof["links_holding"], proof["links"]) == (6, 6)
    assert a["say"] == "7 tables, 6 links, 1 needs you."
    d = json.loads(server.start(sample=True, step="decide"))
    open_ = [x for x in d["found"]["decisions"] if x["state"] == "open"]
    assert len(open_) == 1 and open_[0]["item"] == "rel:orders.ship_to_id>addresses"


def test_the_new_words_hold_the_text_rules():
    for words in (sf.SKIPPED_LINE, sf.SKIPPED_NOTE, sf.SAMPLE_HINT, guided_app.SAMPLE_APART):
        assert not BANNED.search(words), words


# ------------------------------------------------------------------ /app -----------------------------------------------

def test_app_draws_the_sample_apart_from_listed_workspaces():
    v = guided_app.view(sf.guide(options=WORKSPACES))
    assert [c["label"] for c in v["choices"]] == ["demo", "build"]
    assert v["sample"]["apart"] == guided_app.SAMPLE_APART and "first" not in v["sample"]
    assert v["sample"]["hint"] == sf.SAMPLE_HINT


@pytest.mark.parametrize("options", [EMPTY, NO_CAPACITY], ids=["empty", "no-capacity"])
def test_app_puts_the_sample_first_where_the_start_answer_does(options):
    v = guided_app.view(sf.guide(options=options))
    assert v["sample"]["first"] is True and v["sample"]["primary"] is True and "apart" not in v["sample"]
    assert v["sample"]["arguments"] == {"sample": True}


def test_app_says_the_skipped_steps_once_on_the_samples_check():
    v = guided_app.view(sf.guide(sample=True))
    assert v["stage"] == "check" and v["skipped_line"] == sf.SKIPPED_LINE
    for step in ("decide", "dry_run"):
        assert "skipped_line" not in guided_app.view(sf.guide(sample=True, step=step))
    assert "skipped_line" not in guided_app.view(sf.guide(workspace="demo", source="demo_lh", schema="dbo", step="check"))


def test_app_page_draws_the_apart_group_and_the_skipped_line():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function offer(legend, buttons, typed, apart)" in js
    assert "app-chips app-apart" in js and "v.sample.first" in js
    assert "offer(back[0], back[1], back[2], back[3])" in js        # the group comes back after the review file's links
    assert "v.skipped_line" in js
    assert ".app-apart" in (STATIC / "app.css").read_text(encoding="utf-8")


def test_the_mcp_card_says_the_skipped_line_on_the_samples_check():
    from fabric_backend import mcp_apps_start
    src = Path(mcp_apps_start.__file__).read_text(encoding="utf-8")
    assert 'd.sample && key === "check" && isObj(d.skipped) && readable(d.skipped.line)' in src


def test_app_through_the_step_endpoint():
    pytest.importorskip("jwt")
    pytest.importorskip("starlette")
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.testclient import TestClient

    import ap1_support as s
    mp = pytest.MonkeyPatch()
    try:
        priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        hosted, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
        s.data(mp)
        guided_app.LAST.clear()
        guided_app.SAMPLE.clear()
        c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
        s.sign_in(c, fake, s.tok(priv))
        first = s.step(c, {}).json()
        assert first["stage"] == "workspace" and first["sample"]["apart"] == guided_app.SAMPLE_APART
        shop = s.step(c, {"sample": True}).json()
        assert shop["mode"] == "sample" and shop["skipped_line"] == sf.SKIPPED_LINE
    finally:
        mp.undo()
        guided_app.LAST.clear()
        guided_app.SAMPLE.clear()
