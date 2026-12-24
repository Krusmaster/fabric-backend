"""Round APDL2 (21 December 2026): the links between two systems' documents (rules D0 and D1,
fabric_backend/document_links.py) in two more places, read-only: the dry run (/app's, guided_build.dry_run, and the start
tool's dry_run step) and the review file (review_plan and /app's review download).

What must hold, on synthetic rows only (the multi-system demo, multi_system_demo.py, and a world built here from its
own sqlite(data=...); company codes and numbers invented):
- the dry run says in one line which document links the plan holds; with a link accepted in the Krusgraph item's Decide
  step (kept in the review file) it names the bridge table the build would add in gold, and without one it says each
  link is shown and can be accepted in Decide in the Krusgraph item, ending with APDL1's APP_NOTE;
- /app still cannot accept a link: no button or argument carries a link id, and a tap on one is not offered;
- the review file's Markdown report has a "Document links" section: per link the rule, the counts (the total and per
  company by rank label, never by code), COMPANY_RULE's verdict and the state (proposed, accepted in Decide);
- one schema and the sample shop show nothing.

Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is independent.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import apdl1_fake
import pytest

from fabric_backend import cross_match as X
from fabric_backend import document_links as DL
from fabric_backend import guided_app, server, start_flow
from fabric_backend import multi_system_demo as demo
from fabric_backend import review as R

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
M3_LINK = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
ALL = "d365+ebs+m3+sfdc"
BRIDGE = "gold.link_sfdc_order_m3_order"
BANNED = ("faster", "speed", "saving", "proven", "verified", "validated", "integrated with", "seamless", "one-click",
          "partner", "certified", "official", " ga ", "the only", "self-learning", "stores nothing")


def _cards(s, ex) -> list[dict]:
    return DL.merge([DL.card(c) for c in DL.count(X.dotted(s), ex)["candidates"]], [])


def _accepted(cards: list[dict]) -> list[dict]:
    """The tap the Krusgraph item's Decide step keeps in the review file (workload_api.with_document_links)."""
    return DL.decide(cards, [{"item": M3_LINK, "review": "accepted", "reason": "decided in the item"}])


def _world(big: int, small_unique: int, small_shared: int) -> dict:
    """Made-up rows (as APDL1's): company XQ1 holds `big` order numbers, company ZZ9 `small_unique` of its own and
    `small_shared` that XQ1 holds too. The codes must never reach the review file's report."""
    refs = [f"{7000000 + i}" for i in range(1, big + small_unique + 1)]
    a, b = refs[:big], refs[big:]
    orders = [("XQ1", r) for r in a] + [("ZZ9", r) for r in b] + [("ZZ9", r) for r in a[:small_shared]]
    sf = {"Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber", "TotalAmount"], ["string"] * 4 + ["decimal(15,2)"],
                    [(f"8015g0000{i:09d}", "0015g0000aaaaaaaaa", f"{100 + i:08d}", r, Decimal("100.00"))
                     for i, r in enumerate(refs, 1)])}
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, [(co, no, "0000100100", "20260101") for co, no in orders])}
    return {"sfdc": sf, "m3": m3}


def _clean(text: str) -> None:
    low = f" {text.lower()} "
    assert not [w for w in BANNED if w in low], text


# ------------------------------------------------------------------ the dry run's line, pure ---------------------------

def test_the_dry_run_line_without_an_accepted_link_points_to_decide_in_the_item():
    v = DL.dry_run_view(_cards(*demo.sqlite()))
    assert v["line"] == ("Document links in this plan: 6 (1 D0 declared, 5 D1 reference field). None is accepted in the "
                         "Krusgraph item's Decide step, so the build adds no bridge. Each link is shown, and a link that "
                         "holds in the rows can be accepted in Decide in the Krusgraph item (1 does now). "
                         + DL.APP_NOTE)
    assert v["accepted"] == 0 and v["builds"] == []
    assert {m["state"] for m in v["links"]} == {"proposed"} and not any("bridge" in m for m in v["links"])
    _clean(v["line"])


def test_the_dry_run_line_with_an_accepted_link_names_the_bridge_the_build_would_add():
    v = DL.dry_run_view(_accepted(_cards(*demo.sqlite())))
    assert v["line"].startswith("Document links in this plan: 6 (1 D0 declared, 5 D1 reference field). 1 accepted in the "
                                f"Krusgraph item's Decide step: the build would add the bridge table {BRIDGE} (one row "
                                "per pair, no amount).")
    assert "The other 5 are shown" in v["line"] and v["line"].endswith(DL.APP_NOTE)
    assert v["builds"] == [BRIDGE]
    m = next(x for x in v["links"] if x["id"] == M3_LINK)
    assert m == {"id": M3_LINK, "rule": "D1", "documents": "Salesforce sfdc.Order.OrderReferenceNumber \u2192 Infor M3 m3.OOHEAD",
                 "state": "accepted in Decide", "bridge": BRIDGE}
    # the same bridge the build's own dry run names (document_links.dry_run, workload_api.document_links_dry_run)
    assert DL.dry_run(_accepted(_cards(*demo.sqlite())))["builds"] == v["builds"]
    _clean(v["line"])


def test_an_accepted_link_the_rows_no_longer_hold_is_proposed_and_builds_nothing():
    cards = [{**m, "review": "accepted", "offer": "finding"} if m["id"] == M3_LINK else m for m in _cards(*demo.sqlite())]
    v = DL.dry_run_view(cards)
    assert v["accepted"] == 0 and v["builds"] == [] and "None is accepted" in v["line"]


def test_names_only_candidates_say_check_counts_them_first():
    s, _ = demo.sqlite()
    v = DL.dry_run_view([{**c, "type": "document_link", "review": "proposed"} for c in DL.candidates(X.dotted(s))])
    assert "(Check counts each first)." in v["line"] and v["line"].endswith(DL.APP_NOTE)


def test_no_link_no_line():
    assert DL.dry_run_view(None) is None and DL.dry_run_view([]) is None
    assert DL.dry_run_view([{"id": "m:1", "type": "match"}]) is None
    assert DL.review_section(None) == [] and DL.review_section([]) == []


# ------------------------------------------------------------------ the review section, pure ---------------------------

def test_the_review_section_lists_each_link_with_rule_counts_verdict_and_state():
    lines = DL.review_section(_accepted(_cards(*demo.sqlite())))
    text = "\n".join(lines)
    assert lines[0] == "## Document links"
    assert "6 links between two systems' documents (1 D0 declared, 5 D1 reference field); 1 accepted" in text
    block = text.split("### D1 (reference field): Salesforce sfdc.Order.OrderReferenceNumber \u2192 Infor M3 m3.OOHEAD", 1)[1].split("###", 1)[0]
    assert "- State: accepted in Decide (decided in the item)." in block
    assert "- Total: 15 of 15 distinct values (100 %) and 15 of 15 filled rows (100 %) find exactly one document." in block
    assert "- CONO company 1: " in block and "- CONO company 2: " in block
    assert (f"- Rule per company: {DL.COMPANY_RULE}: met, the total holds and no company with 10 or more values is "
            "below 95 %.") in block
    assert f"- Offer: Accept is offered; the bridge would be {BRIDGE}." in block
    assert text.count("### D0 (declared)") == 1 and text.count("### D1 (reference field)") == 5
    assert text.count("- State: proposed.") == 5
    _clean(text)


def test_a_company_below_the_bar_is_said_by_rank_never_by_code():
    s, ex = demo.sqlite(data=_world(200, 8, 2))
    cards = _cards(s, ex)
    text = "\n".join(DL.review_section(cards))
    m = next(c for c in cards if c["id"] == M3_LINK)
    assert DL.company_verdict(m) == f"{DL.COMPANY_RULE}: not met, CONO company 2 is below 95 % although the total holds"
    assert "CONO company 2" in text and "XQ1" not in text and "ZZ9" not in text and "7000001" not in text


def test_the_review_reports_markdown_carries_the_section_only_with_links():
    rv = {"source": {"workspace": "w", "source": "s", "schema": ALL}, "plan_id": "p", "schema_fingerprint": "f",
          "scope": "all", "items": []}
    assert "## Document links" not in R.markdown(rv)
    md = R.markdown({**rv, "document_links": _cards(*demo.sqlite())})
    assert "## Document links" in md and md.rstrip().endswith("(`keys`, `confirmed`) to the other tools.")


# ------------------------------------------------------------------ the start tool -------------------------------------

@pytest.fixture
def fake(monkeypatch):
    apdl1_fake.install(monkeypatch)
    monkeypatch.setattr(server, "_flow_who", lambda ctx: "apdl2-test")


def _review(schema: str = ALL, previous=None) -> dict:
    return json.loads(server.review_plan(workspace="demo", source="demo_lh", schema=schema, validate=True, previous=previous))


def test_start_dry_run_says_the_links_and_that_none_is_accepted(fake):
    out = json.loads(server.start(workspace="demo", source="demo_lh", schema=ALL, step="dry_run"))
    assert out["stage"] == "dry_run"
    d = out["document_links"]
    assert d["line"].startswith("Document links in this plan: 6 (1 D0 declared, 5 D1 reference field). None is accepted")
    assert d["line"].endswith(DL.APP_NOTE) and d["builds"] == []
    assert "dlink:" not in json.dumps(out["actions"]) and "dlink:" not in json.dumps(out.get("after"))


def test_start_dry_run_with_the_items_review_file_names_the_bridge(fake):
    rv = _review()["review"]
    rv["document_links"] = _accepted(rv["document_links"])          # as the item's Decide step keeps it in the file
    out = json.loads(server.start(workspace="demo", source="demo_lh", schema=ALL, step="dry_run", plan={"previous": rv}))
    d = out["document_links"]
    assert d["builds"] == [BRIDGE] and f"the build would add the bridge table {BRIDGE}" in d["line"]
    assert "dlink:" not in json.dumps(out["actions"])


def test_start_dry_run_on_one_schema_and_on_the_sample_has_no_line(fake):
    assert "document_links" not in json.loads(server.start(workspace="demo", source="demo_lh", schema="sfdc", step="dry_run"))
    assert "document_links" not in json.loads(server.start(sample=True, step="dry_run"))
    assert "document_links" not in start_flow.guide(workspace="w", source="s", schema=ALL, step="dry_run")


def test_a_failed_read_leaves_the_dry_run_as_it_was(fake, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("the endpoint went away")
    monkeypatch.setattr(server, "_connected", boom)
    out = json.loads(server.start(workspace="demo", source="demo_lh", schema=ALL, step="dry_run"))
    assert out["stage"] == "dry_run" and "document_links" not in out and out["would_build"]


# ------------------------------------------------------------------ review_plan ----------------------------------------

def test_review_plan_counts_the_links_and_reports_them(fake):
    got = _review()
    assert len(got["review"]["document_links"]) == 6
    assert "## Document links" in got["report"] and "- State: proposed." in got["report"]
    assert "CONO company 1" in got["report"] and "accepted in Decide" not in got["report"]


def test_review_plan_keeps_the_items_accept_from_previous(fake):
    rv = _review()["review"]
    rv["document_links"] = _accepted(rv["document_links"])
    again = _review(previous=rv)
    m = next(x for x in again["review"]["document_links"] if x["id"] == M3_LINK)
    assert m["review"] == "accepted"
    assert "- State: accepted in Decide (decided in the item)." in again["report"]


def test_review_plan_on_one_schema_has_no_section(fake):
    got = _review("sfdc")
    assert "document_links" not in got["review"] and "## Document links" not in got["report"]


def test_review_plan_below_the_bar_no_company_code(monkeypatch):
    apdl1_fake.install(monkeypatch, data=_world(200, 8, 2))
    monkeypatch.setattr(server, "_flow_who", lambda ctx: "apdl2-test")
    got = _review("m3+sfdc")
    assert "CONO company 2 is below 95 % although the total holds" in got["report"]
    text = json.dumps(got)
    assert "XQ1" not in text and "ZZ9" not in text


# ------------------------------------------------------------------ /app: the dry run and the review download -----------

@pytest.fixture(scope="module")
def keys():
    pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def app(monkeypatch, keys):
    import ap1_support as s
    import ap2_support as s2
    from starlette.testclient import TestClient

    from fabric_backend import flow_state, guided_build
    flow_state.clear()
    guided_build.BUILDS.clear()
    a, _auth, fake_entra = s.entra_app(monkeypatch, keys)
    s2.data(monkeypatch)
    apdl1_fake.swap(monkeypatch)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake_entra, s.tok(keys[0])).status_code == 302
    yield c, s
    c.__exit__(None, None, None)
    guided_app.SESSIONS.clear()
    flow_state.clear()


def _build(app, body: dict):
    c, s = app
    r = c.post(guided_app.BUILD, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
    assert r.status_code == 200, r.text
    return r.json()


CH = {"workspace": "demo", "source": "demo_lh", "schema": ALL}


def test_app_dry_run_says_the_links_and_cannot_accept(app):
    v = _build(app, {"action": "dry_run", **CH})
    d = v["document_links"]
    assert d["line"].startswith("Document links in this plan: 6 (1 D0 declared, 5 D1 reference field). None is accepted")
    assert "(1 does now)" in d["line"] and d["line"].endswith(DL.APP_NOTE)
    for m in d["links"]:
        assert set(m) <= {"id", "rule", "documents", "state", "bridge"}
    assert "dlink:" not in json.dumps([v.get("creates"), v.get("items")])
    # no link is written: the build's own dry run builds no bridge without an accepted one
    assert not any("link_" in str(x.get("name")) for x in v.get("items") or [])


def test_app_dry_run_with_a_link_accepted_in_the_items_decide_names_the_bridge(app, monkeypatch):
    from fabric_backend import guided_build
    real = guided_build.review

    def from_item(c, kept, previous=None):                          # as AP3's basis brings the item's review file
        rv = real(c, kept, previous)
        rv["document_links"] = _accepted(rv["document_links"])
        return rv
    monkeypatch.setattr(guided_build, "review", from_item)
    d = _build(app, {"action": "dry_run", **CH})["document_links"]
    assert d["builds"] == [BRIDGE] and f"the build would add the bridge table {BRIDGE}" in d["line"]


def test_app_decide_still_cannot_accept_a_document_link(app):
    from fabric_backend.guided_build import decide_action
    out = json.loads(server.start(workspace="demo", source="demo_lh", schema=ALL, step="decide"))
    assert decide_action(out, M3_LINK, "accepted") is None
    c, s = app
    r = c.post(guided_app.STEP, content=json.dumps({**CH, "step": "decide", "decide": {"item": M3_LINK, "review": "accepted"}}),
               headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
    assert r.status_code == 200
    assert r.json()["match"]["say"] == "That choice is not offered here now. Here is the step again."
    from fabric_backend import flow_state
    kept = flow_state.state(flow_state.who_of({"oid": "person-1", "tid": s.TID}, None), "demo", "demo_lh", ALL) or {}
    assert "dlink:" not in json.dumps(kept)                          # nothing recorded for the link


def test_app_review_download_has_the_section(app):
    v = _build(app, {"action": "review_file", **CH})
    assert "## Document links" in v["report"] and "CONO company 1" in v["report"]
    assert len(json.loads(v["file"])["document_links"]) == 6


# ------------------------------------------------------------------ the page's code ------------------------------------

def _fn(name: str) -> str:
    return JS.split(f"function {name}(", 1)[1].split("\n  }\n", 1)[0]


def test_the_page_draws_the_dry_run_line_as_text_with_no_button():
    body = _fn("docLinksDry")
    assert "'button'" not in body and "addEventListener" not in body and "run(" not in body and "innerHTML" not in body
    assert "if (!d || !d.line) return null;" in body
    dry = JS.split("function showDry(v) {", 1)[1].split("\n  }\n", 1)[0]
    assert "docLinksDry(v.document_links)" in dry
