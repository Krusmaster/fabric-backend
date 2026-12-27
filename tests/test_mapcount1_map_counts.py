"""Round MAPCOUNT1 (27 December 2026): the map beside the chat counts the sample shop's links as the chat does.

Before: after the sample's Check the map said "Keys 6 of 6 hold. Links 6 of 7 hold, 1 not counted." while the chat said
"6 of 6 links hold." and "7 tables, 6 links, 1 needs you."; after Accept on orders.ship_to_id -> addresses (the chat's
Decide: "60 of 60 found (100%)") the map still said "not counted". The facts: the check counted 6 links and all 6 hold
(R1); one link, proposed by R5 apart from the check, is to decide; once accepted it is your decision with R5's count.
fabric_backend/studio_counts.py says that link apart, from the same review file and the same R5 count the chat reads.

Through the routes (/app/api/step and /app/api/studio): Check, then Decide, then Accept, with the map's words read
against the chat's counts at each step. In Chromium at 1280 px (tests/mapcount1_map_counts_browser.js): the Plan stage's
line, "What was counted" and the drawn map's caption at the same three stops.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, guided_studio, studio_counts, studio_state  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
PROPOSED = "rel:orders.ship_to_id>addresses"
CHECK_LINE = "Keys 6 of 6 hold. Links 6 of 6 hold, 1 to decide."
ACCEPT_LINE = "Keys 6 of 6 hold. Links 6 of 6 hold, 1 accepted by you (60 of 60 found, 100%)."


def _signed_in(monkeypatch):
    monkeypatch.setenv(guided_studio.ENV, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hosted, auth, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    guided_studio.STUDIO.clear()
    c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    return c


def _studio(c):
    return c.post("/app/api/studio", json={"action": "state"}, headers={"Origin": s.ORIGIN}).json()


def _stage(st, sid):
    return next(x for x in st["stages"] if x["id"] == sid)


def _of(text, what):
    """(held, total) from "6 of 6 links hold" (the chat) or "Links 6 of 6 hold" (the map)."""
    m = re.search(r"(\d+) of (\d+) " + what, text) or re.search(what.capitalize() + r" (\d+) of (\d+) hold", text)
    assert m, text
    return int(m.group(1)), int(m.group(2))


def test_check_decide_accept_through_the_routes_the_map_says_the_chats_counts(monkeypatch):
    c = _signed_in(monkeypatch)
    # Check
    v = s.step(c, {"sample": True}).json()
    assert v["say"] == "7 tables, 6 links, 1 needs you."
    chat_links = next(x for x in v["lines"] if x.endswith("links hold."))
    assert chat_links == "6 of 6 links hold."
    st = _studio(c)
    plan = _stage(st, "plan")["line"]
    assert plan == CHECK_LINE
    assert _of(plan, "links") == _of(chat_links, "links hold") == (6, 6)
    assert "not counted" not in plan and "7 of 7" not in plan and "of 7" not in plan
    lc = st["checks"]["links_counted"]
    assert (lc["holds"], lc["total"], lc["to_decide"], lc["not_counted"]) == (6, 6, 1, 0)
    n_tables = sum(1 for n in st["graph"]["nodes"] if n["type"] == "table")
    assert n_tables == 7 and lc["total"] == 6 and lc["to_decide"] == 1           # "7 tables, 6 links, 1 needs you"
    edge = next(e for e in st["graph"]["edges"] if e["id"] == PROPOSED)
    assert edge["decision"] == {"state": "to_decide", "said": "to decide", "count": "60 of 60 found (100%)"}
    assert _stage(st, "decisions")["line"] == "1 waits for you. 0 decided."

    # Decide
    v = s.step(c, {"sample": True, "step": "decide"}).json()
    assert v["say"] == "One link needs you."
    dec = v["decisions"][0]
    assert dec["item"] == PROPOSED and dec["count"] == "60 of 60 found (100%).", dec
    st = _studio(c)
    assert _stage(st, "plan")["line"] == CHECK_LINE
    edge = next(e for e in st["graph"]["edges"] if e["id"] == PROPOSED)
    assert edge["decision"]["count"] + "." == dec["count"]                       # the same count, the same source

    # Accept
    v = s.step(c, {"sample": True, "step": "decide", "decide": {"item": PROPOSED, "review": "accepted"}}).json()
    assert v["say"] == "Every decision is answered. Go on to the dry run."
    assert v["decisions"][0]["state"] == "accepted"
    st = _studio(c)
    plan = _stage(st, "plan")["line"]
    assert plan == ACCEPT_LINE
    assert dec["count"].rstrip(".").replace(" (", ", ").rstrip(")") in plan       # "60 of 60 found, 100%"
    assert "not counted" not in plan and "7 of 7" not in plan
    assert _stage(st, "decisions")["line"] == "Nothing waits for you. 1 decided."
    edge = next(e for e in st["graph"]["edges"] if e["id"] == PROPOSED)
    assert edge["decision"]["state"] == "accepted" and "open" not in edge


def test_reject_says_rejected_and_never_seven_of_seven(monkeypatch):
    c = _signed_in(monkeypatch)
    s.step(c, {"sample": True})
    s.step(c, {"sample": True, "step": "decide"})
    s.step(c, {"sample": True, "step": "decide", "decide": {"item": PROPOSED, "review": "rejected"}})
    st = _studio(c)
    assert _stage(st, "plan")["line"] == "Keys 6 of 6 hold. Links 6 of 6 hold, 1 rejected by you."
    assert "7 of 7" not in json.dumps(st)


def test_a_review_of_your_own_data_has_no_link_said_apart():
    """Nothing on your own data carries check.proposed today: the state is as before (golden files unchanged)."""
    review = {"items": [{"id": "rel:a.b_id>b", "type": "relationship", "review": "open", "check": {"status": "not_checked"}}],
              "counts": {"links": {"total": 1, "holds": 0, "not_counted": 1, "sentence": "0 of 1 hold, 1 not counted"},
                         "open": [{"id": "rel:a.b_id>b", "kind": "link", "state": "not_counted"}]}}
    assert studio_counts.apart(review) == [] and studio_counts.links(review) is None
    out = studio_state.checks({**review, "items": review["items"]})
    assert "links_counted" not in out


def test_the_found_words_are_the_chats():
    assert studio_counts.found({"rows_with_value": 60, "matched": 60}) == "60 of 60 found (100%)"
    assert studio_counts.found({"rows_with_value": 0, "matched": 0}) == ""


def test_the_view_says_the_decision_from_the_state_and_counts_nothing():
    js = (ROOT / "fabric_backend" / "static" / "studio" / "studio.js").read_text(encoding="utf-8")
    assert "tally(c.links_counted || c.links)" in js
    assert "if (e.decision && e.decision.state === 'accepted') return 'decided';" in js
    assert "['decided', 'accepted by you']" in js
    css = (ROOT / "fabric_backend" / "static" / "studio" / "studio.css").read_text(encoding="utf-8")
    assert ".studio-graph-svg .g-edge.g-decided { stroke: var(--studio-success); stroke-dasharray: 10 3 }" in css


# ------------------------------------------------------------------ in Chromium ----------------------------------------

import test_appgap1_sample_map as appgap1  # noqa: E402
import test_vl4c_studio_view as vl4c  # noqa: E402

served = appgap1.served


@pytest.fixture(scope="module")
def walked(served):
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    r = subprocess.run(["node", str(TESTS / "mapcount1_map_counts_browser.js"), served["origin"], "1280", "900", "light"],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_at_1280_the_map_says_the_chats_counts(walked):
    assert walked["errors"] == [] and walked["split"] is True
    check, decide, accepted = walked["stops"]["check"], walked["stops"]["decide"], walked["stops"]["accepted"]
    seen = json.dumps({k: {f: v for f, v in x.items() if f not in ("chat", "map")} for k, x in walked["stops"].items()})
    assert "6 of 6 links hold." in check["chat"], check["chat"][-800:]
    assert "7 tables, 6 links, 1 needs you." in check["chat"], seen
    assert check["plan"] == CHECK_LINE and decide["plan"] == CHECK_LINE and accepted["plan"] == ACCEPT_LINE, seen
    assert check["brief"] == "Keys 6 of 6 hold. Links 6 of 6 hold; 1 to decide.", seen
    assert accepted["brief"] == "Keys 6 of 6 hold. Links 6 of 6 hold; 1 accepted by you.", seen
    assert re.search(r"60 of 60 (found|orders\.ship_to_id values found)", decide["chat"]), decide["chat"][-600:]
    assert check["caption"] == "Tables and links7 tables, 6 links that hold, 1 that waits for you.", seen
    assert accepted["caption"] == "Tables and links7 tables, 6 links that hold, 1 accepted by you.", seen
    assert accepted["legend"] == ["holds", "accepted by you"], seen
    for stop in (check, decide, accepted):
        assert "not counted" not in stop["plan"] + stop["brief"] + stop["caption"]
        assert not re.search(r"\d of 7 (hold|link)", stop["map"]), stop["map"]   # "Stage 7 of 7" names a stage, not a count
