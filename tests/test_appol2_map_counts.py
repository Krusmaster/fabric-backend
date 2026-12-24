"""Round APPOL2: the studio map's Plan and Built stages agree with the chat, each count said with what it counts.

On the synthetic SAP demo (sap_demo36) the chat's Check said "17 tables, 24 links" and "40 of 41 checks hold" (the review
file's keys and the plan's own links), while the map said "Links 32 of 34 hold, 1 fails, 1 has no rows to check (24 in the
plan, 10 the SAP pack lists with a condition)" (counts.summary adds the pack's joins with a condition). Both come from the
same review file; the map now says the plan's links apart from the pack's joins, so its numbers add up to the chat's.
The Built stage said "9 items built" next to the dry run's "8 items": Create also makes the pipeline's check notebook,
which no dry-run card lists; the line names it.
"""
from __future__ import annotations

import re

import pytest

from fabric_backend import evidence, review, sap_demo36, start_flow, studio_state as ss
from fabric_backend.infer import plan

AT = "2026-12-13T09:00Z"


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo36.sqlite(indexed=True)
    p = plan(s)
    v = evidence.validate(p, execute, max_items=200)
    rv = review.build(p, plan(s), {"platform": "lakehouse", "source": "sap_lh", "schema": "sap"}, checks=v, checked_at=AT)
    return p, v, rv


def _stage(state: dict, sid: str) -> dict:
    return next(s for s in state["stages"] if s["id"] == sid)


def test_the_maps_plan_counts_add_up_to_the_chats(sap):
    p, v, rv = sap
    chat = start_flow._check({"workspace": "w", "source": "sap_lh", "schema": "sap"}, rv)["counts"]
    line = _stage(ss.build(p, rv, validation=v, product="sap", version=2), "plan")["line"]
    assert line == ("Keys 17 of 17 hold. Links in the plan: 23 of 24 hold, 1 fails. "
                    "Joins the SAP pack lists with a condition: 9 of 10 hold, 1 has no rows to check.")
    keys = re.search(r"Keys (\d+) of (\d+) hold", line)
    links = re.search(r"Links in the plan: (\d+) of (\d+) hold", line)
    assert int(links.group(2)) == chat["links"]                               # "24 links"
    assert int(keys.group(1)) + int(links.group(1)) == chat["hold"]           # "40 of ..."
    assert int(keys.group(2)) + int(links.group(2)) == chat["checks"]         # "... of 41 checks hold"


def test_links_line_without_pack_joins_is_the_counts_sentence():
    links = {"total": 6, "holds": 6, "fails": 0, "no_rows": 0, "not_counted": 0, "in_plan": 6, "extended": 0,
             "sentence": "6 of 6 hold"}
    assert ss.links_line(links, []) == "Links 6 of 6 hold."
    assert ss.links_line({"total": 0, "sentence": "no links"}, []) == "Links no links."
    other = {**links, "total": 8, "extended": 2, "holds": 7, "not_counted": 1,
             "sentence": "7 of 8 hold, 1 not counted (6 in the plan, 2 other joins with a condition)"}
    assert ss.links_line(other, [{"kind": "extended link", "state": "not_counted"}]) == \
        "Links in the plan: 6 of 6 hold. Other joins with a condition: 1 of 2 hold, 1 not counted."


def test_built_line_names_what_the_dry_run_did_not_list():
    cards = [{"name": n} for n in ("demo_lh_silver", "demo_lh_pipeline")]
    built = [{"name": "demo_lh_silver"}, {"name": "demo_lh_pipeline"}, {"name": "demo_lh_pipeline_check"}]
    assert ss.built_line(built, cards) == "3 items built: 2 the dry run listed, and demo_lh_pipeline_check"
    assert ss.built_line(built[:2], cards) == "2 items built"
    assert ss.built_line(built[:1], []) == "1 item built"
