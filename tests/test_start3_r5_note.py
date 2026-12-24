"""Round START3 (2026-12-24): the start tool's note on the shop sample says what the code does.

The sample's check step is built from demo.demo_plan(), the plan by names alone: no rows are read, so
orders.ship_to_id -> addresses is not among its links and the decide step asks about it. The hosted plan
(server._hosted_plan, what plan_backend and start use on a user's own data) also counts role columns (rule R5): where
the rows support the link it is applied, and where they do not it stays in plan.proposed, never applied. The note said
the hosted plan "would already propose" the link; it applies it. These tests run the sample path and the hosted plan
on the same seed rows (SQLite, no network) and hold the note to what each does.
"""
from __future__ import annotations

import json

import golden_support as gs
from fabric_backend import seed, server, start_flow
from fabric_backend.demo import DEMO_KEYS

LINK = ("orders", ("ship_to_id",), "addresses")


def _execute(db):
    def execute(sql):
        cur = db.execute(gs._sqlite(sql))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    return execute


def _hosted(db):
    return server._hosted_plan(seed.schema("shop"), DEMO_KEYS, None, _execute(db))


def _has(rels) -> bool:
    return any((r.source, tuple(r.source_cols), r.target) == LINK for r in rels)


def _note() -> str:
    return json.loads(server.start(sample=True))["found"]["note"]


def test_the_sample_reads_names_only_and_the_note_says_so(monkeypatch):
    monkeypatch.setattr(server, "limiter", None)
    check = json.loads(server.start(sample=True))
    assert check["step"]["key"] == "check"
    links = check["found"]["links"]
    applied_in_sample = any(x.startswith("orders.ship_to_id") for x in links)
    assert not applied_in_sample and not any("(R5)" in x for x in links)
    note = check["found"]["note"]
    assert note.startswith("This sample plan reads the names only.")
    assert note.endswith("The sample asks you about it in step 3.")
    decide = start_flow.guide(sample=True, step="decide")                 # and it does ask
    assert [d["item"] for d in decide["found"]["decisions"]] == ["rel:orders.ship_to_id>addresses"]
    assert decide["found"]["decisions"][0]["state"] == "open"
    assert "would already propose" not in note


def test_the_hosted_plan_applies_the_link_where_the_rows_support_it(monkeypatch):
    monkeypatch.setattr(server, "limiter", None)
    p = _hosted(gs.shop_database())
    r5 = [r for r in p.relationships if r.rule == "R5"]
    assert _has(r5) and len(p.relationships) == 7 and not p.proposed       # applied, not only proposed
    assert "counts columns like orders.ship_to_id against the rows and applies that link (rule R5) when the rows support it" in _note()


def test_the_hosted_plan_leaves_the_link_proposed_where_the_rows_do_not(monkeypatch):
    monkeypatch.setattr(server, "limiter", None)
    db = gs.shop_database()
    db.execute("UPDATE shop.[orders] SET ship_to_id = ship_to_id + 100000")   # no address has such an id
    p = _hosted(db)
    assert not _has(p.relationships) and len(p.relationships) == 6
    assert [(x["source"], tuple(x["source_cols"]), x["target"], x["rule"]) for x in p.proposed] == [LINK + ("R5",)]
    assert "otherwise it stays proposed, not applied." in _note()
