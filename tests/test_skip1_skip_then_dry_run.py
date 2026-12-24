"""Round SKIP1: "Skip for now" at Decide, then the dry run and Create in /app. The doubles are AP2's (tests/ap1_support.py,
the synthetic SAP demo; tests/ap2_support.py, Fabric's REST in memory).

flow_state keeps the decision as "skipped"; the review file (review.REVIEW) knows "open", so the guided path passes it as
"open" (FIX2, guided_build.recorded_decisions; before, the dry run answered a bad_input ReviewFileError). The option says
"the build leaves the link out until you decide": the dry run and Create leave that link out (guided_build.hold_open),
the downloaded review file keeps it open, and an accepted link is built as before."""
from __future__ import annotations

import base64
import json

import pytest

pytest.importorskip("jwt")

from test_ap2_guided_build import CH, ITEM, app, build, create_all, dry, keys  # noqa: E402,F401
import ap1_support as s  # noqa: E402
from fabric_backend import flow_state, guided_build, review, workload_api  # noqa: E402

WHO = flow_state.who_of({"oid": "person-1", "tid": s.TID}, None)
GUARD = "sap_vbap.MANDT+VBELN -> sap_vbak.MANDT+VBELN"


def _definition(v: dict, kind: str) -> str:
    return next(x["definition"] for x in v["items"] if x["kind"] == kind)


def _written(fabric) -> str:
    """Every definition Create sent, decoded, as one text."""
    out = []
    for d in fabric.definitions.values():
        for part in (d or {}).get("parts") or []:
            try:
                out.append(base64.b64decode(part.get("payload") or "").decode("utf-8", "replace"))
            except ValueError:
                out.append(str(part.get("payload")))
    return "\n".join(out)


def test_skip_then_dry_run_answers_and_leaves_the_link_out(app):
    c, fabric, _, _ = app
    after = s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "skipped"}}).json()
    card = after["decisions"][0]
    assert card["state"] == "skipped" and card["decided"] == "Decided by you: Skipped for now"
    skip = next(o for o in card["options"] if o["review"] == "skipped")
    assert skip["words"] == "Leaves it open: the build leaves the link out until you decide."

    v = dry(c)
    assert "error" not in v, v
    assert v.get("token") and fabric.writes == []                       # a dry run writes nothing
    assert GUARD not in _definition(v, "data_agent")                    # the agent's joins leave the link out
    assert v["decided"] == ["sap_vbap.MANDT+VBELN \u2192 sap_vbak: skipped for now; the next steps leave it out until you decide."]
    assert any("sap_vbap.MANDT+VBELN" in x and "sap_vbak" in x for x in v.get("left_out") or []), v.get("left_out")
    # the person's decision stays "skipped" in the flow state
    assert flow_state.state(WHO, "demo", "demo_lh", "dbo")["decisions"][0]["review"] == "skipped"

    create_all(c, v)
    written = _written(fabric)
    assert GUARD not in written and "sap_vbap" in written               # Create builds what the dry run showed
    model = [b for b in written.split("\n\n") if b.startswith("relationship ")]
    assert any("sap_vbap." in b and "sap_mara." in b for b in model)    # the other links of sap_vbap are built
    assert not any("sap_vbap." in b and "sap_vbak." in b for b in model)  # the skipped one is not


def test_an_accepted_link_is_still_built(app):
    c, *_ = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}})
    v = dry(c)
    assert "error" not in v, v
    assert GUARD in _definition(v, "data_agent")
    assert not any("sap_vbap.MANDT+VBELN" in x and "sap_vbak" in x for x in v.get("left_out") or [])


def test_the_downloaded_review_file_keeps_the_link_open(app):
    c, *_ = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "skipped"}})
    r = build(c, {"action": "review_file", **CH})                       # it answered bad_input too before SKIP1
    assert r.status_code == 200, r.text
    got = json.loads(r.json()["file"])
    it = next(x for x in got["items"] if x["id"] == ITEM)
    assert it["review"] == "open" and it.get("reason") != review.HELD_OPEN     # held out of the build only


def test_hold_open_changes_only_open_items_and_apply_review_names_why():
    rv = {"items": [{"id": "a", "review": "open"}, {"id": "b", "review": "proposed"}, {"id": "c", "review": "accepted"},
                    {"id": "d", "review": "rejected", "reason": "mine"}]}
    out = guided_build.hold_open(rv)
    assert [(x["review"], x.get("reason")) for x in out["items"]] == [
        ("rejected", review.HELD_OPEN), ("proposed", None), ("accepted", None), ("rejected", "mine")]
    assert json.dumps(rv) == json.dumps({"items": [{"id": "a", "review": "open"}, {"id": "b", "review": "proposed"},
                                                   {"id": "c", "review": "accepted"}, {"id": "d", "review": "rejected", "reason": "mine"}]})

