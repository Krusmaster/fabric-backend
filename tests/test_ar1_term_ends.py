"""Round AR1 (9 December 2026): the end of a customer's current term in the Marketplace row, and the operator's list of
terms that end within 60 days (marketplace.term_fields, activity.term_entry, /admin/customers).

The term comes from the subscription's `term` that the resolve, Get subscription and the webhook already carry: no new
call. The end day and the unit are kept per subscription and survive rewrites (ChangePlan without a term, a guide step,
an activity day); the row's term_end is the best subscription's. The list shows active subscriptions whose term (not a
one-month term) ends in 60 days or fewer, marked from 30 days on, for the operator only, and sends nothing. In-memory
store, invented tenant ids; nothing calls Entra, Azure or Fabric."""
import json
import time
import uuid

import pytest
from starlette.testclient import TestClient

from fabric_backend import activity, marketplace as mp, pages

T1 = "d1d1d1d1-0000-4000-8000-000000000001"
T2 = "d2d2d2d2-0000-4000-8000-000000000002"
SUB = "e0e0e0e0-0000-4000-8000-00000000000{}"
TOKEN = "ar1-test-token-" + "x" * 24
T0 = 1_796_774_400.0                                  # 9 December 2026, 00:00 UTC
DAY = 86400


def day(offset: int, base: float = T0) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(base + offset * DAY))


def sub_json(tid=T1, n=1, status="Subscribed", plan="team", term=None):
    return {"id": SUB.format(n), "offerId": "krusgraph", "planId": plan, "saasSubscriptionStatus": status,
            "isFreeTrial": False, "isTest": True,
            "beneficiary": {"emailId": "buyer@alpha.example", "objectId": "obj-1", "tenantId": tid, "puid": "123"},
            "purchaser": {"emailId": "buyer@alpha.example", "objectId": "obj-1", "tenantId": tid, "puid": "123"},
            "term": term if term is not None else {"termUnit": "P1Y", "startDate": "2026-12-09T00:00:00Z",
                                                   "endDate": "2027-12-08T00:00:00Z"}}


class FakeFulfilment:
    """Get operation and Get subscription only; acknowledge records the call. Never the network."""

    def __init__(self):
        self.ops, self.acks = {}, []

    def operation(self, sid, op_id, timeout=4):
        return self.ops[op_id]

    def subscription(self, sid):
        raise AssertionError("the webhook body carries the subscription; no extra call")

    def acknowledge(self, sid, op_id, success=True):
        self.acks.append(op_id)
        return 200


def webhook(f, subs, action, sub, plan="team", ts="2026-12-09T10:00:00Z"):
    op = str(uuid.uuid4())
    f.ops[op] = {"id": op, "subscriptionId": sub["id"], "action": action, "planId": plan, "status": "InProgress"}
    body = {"id": op, "subscriptionId": sub["id"], "action": action, "planId": plan, "quantity": None,
            "offerId": "krusgraph", "timeStamp": ts, "subscription": sub}
    return mp.handle_webhook(body, f, subs, run_later=lambda fn: fn())


@pytest.fixture
def subs():
    return mp.Subscriptions(mp.MemoryStore())


# ------------------------------------------------------------------ what is read and stored ------------------------

def test_term_fields_take_the_end_day_and_unit_only():
    assert mp.term_fields(sub_json()) == {"term_end": "2027-12-08", "term_unit": "P1Y"}
    assert mp.term_fields({"term": {"termUnit": "P1M"}}) == {"term_end": "", "term_unit": "P1M"}
    assert mp.term_fields({}) == {"term_end": "", "term_unit": ""}
    for bad in ("2027-13-40T00:00:00Z", "tomorrow", "<script>", 20271208):
        assert mp.term_fields({"term": {"endDate": bad, "termUnit": "P1Y"}})["term_end"] == "", bad
    assert mp.term_fields({"term": {"endDate": "2027-12-08", "termUnit": "1 year; drop"}})["term_unit"] == ""
    fields = mp.subscription_fields(sub_json())
    assert fields["term_end"] == "2027-12-08" and fields["term_unit"] == "P1Y"


def test_the_webhook_stores_the_term_end_and_keeps_it_across_rewrites(subs, monkeypatch):
    f = FakeFulfilment()
    assert webhook(f, subs, "Subscribe", sub_json())[0] == 200
    row = subs.tenant(T1, cached=False)
    assert row["term_end"] == "2027-12-08"
    stored = json.loads(row["subscriptions"])[SUB.format(1)]
    assert stored["term_end"] == "2027-12-08" and stored["term_unit"] == "P1Y"
    flat = json.dumps(row)
    for personal in ("buyer@alpha.example", "obj-1", "emailId", "objectId", "puid", "startDate"):
        assert personal not in flat, personal
    # a ChangePlan whose subscription carries no term keeps the end day
    assert webhook(f, subs, "ChangePlan", sub_json(term={}), plan="business", ts="2026-12-10T10:00:00Z")[0] == 200
    row = subs.tenant(T1, cached=False)
    assert row["plan"] == "business" and row["term_end"] == "2027-12-08"
    # a guide step (OB1) and an activity day (RT1) rewrite the row and keep it too
    subs.mark_step(T1, "consented")
    monkeypatch.setenv("KRUSGRAPH_ACTIVITY_DATES", "1")
    assert activity.Activity(subs.store, clock=lambda: T0).record(T1, "check") == "written"
    row = subs.tenant(T1, cached=False)
    assert row["term_end"] == "2027-12-08" and row["consented"] is True and row["first_check_at"] == "2026-12-09"
    # Renew brings the next term's end
    nxt = sub_json(term={"termUnit": "P1Y", "startDate": "2027-12-09T00:00:00Z", "endDate": "2028-12-08T00:00:00Z"})
    assert webhook(f, subs, "Renew", nxt, ts="2027-12-09T10:00:00Z")[0] == 200
    assert subs.tenant(T1, cached=False)["term_end"] == "2028-12-08"


def test_without_a_term_end_the_row_has_no_term_key(subs):
    subs.record(T1, SUB.format(1), mp.subscription_fields(sub_json(term={"termUnit": "P1M"})))
    row = subs.tenant(T1, cached=False)
    assert "term_end" not in row and json.loads(row["subscriptions"])[SUB.format(1)]["term_unit"] == "P1M"


def test_the_row_takes_the_best_subscriptions_term(subs):
    subs.record(T1, SUB.format(1), {**mp.subscription_fields(sub_json(n=1, status="Unsubscribed")), "status": "Unsubscribed"})
    later = sub_json(n=2, term={"termUnit": "P1Y", "endDate": "2027-06-30T00:00:00Z"})
    subs.record(T1, SUB.format(2), mp.subscription_fields(later))
    row = subs.tenant(T1, cached=False)
    assert row["subscription_id"] == SUB.format(2) and row["term_end"] == "2027-06-30"


# ------------------------------------------------------------------ the 60- and 30-day logic -----------------------

def _row(subs, tid, n, end_offset, unit="P1Y", status="Subscribed"):
    term = {"termUnit": unit, "endDate": day(end_offset) + "T00:00:00Z"} if end_offset is not None else {"termUnit": unit}
    subs.record(tid, SUB.format(n), {**mp.subscription_fields(sub_json(tid, n, status, term=term)), "status": status})


@pytest.mark.parametrize("offset,listed,notice", [
    (61, False, None), (60, True, ""), (31, True, ""), (30, True, "≤30 days"), (1, True, "≤30 days"),
    (0, True, "≤30 days"), (-3, True, "passed")])
def test_terms_within_60_days_are_listed_and_marked_from_30(subs, offset, listed, notice):
    _row(subs, T1, 1, offset)
    rep = activity.report(subs.store, now=T0 + 3600)
    assert [e["tenant"] for e in rep["term_ends"]] == ([T1] if listed else [])
    if listed:
        e = rep["term_ends"][0]
        assert e["days_left"] == offset and e["notice"] == notice and e["term_end"] == day(offset)
        assert e["term_unit"] == "1 year" and e["plan"] == "team"
    assert rep["counts"]["term_ends"] == (1 if listed else 0)


@pytest.mark.parametrize("unit,status,end", [("P1M", "Subscribed", 10), ("P1Y", "Suspended", 10),
                                             ("P1Y", "Unsubscribed", 10), ("P1Y", "Subscribed", None)])
def test_month_terms_inactive_subscriptions_and_unknown_ends_are_not_listed(subs, unit, status, end):
    _row(subs, T1, 1, end, unit=unit, status=status)
    assert activity.report(subs.store, now=T0 + 3600)["term_ends"] == []


def test_the_list_is_sorted_by_end_and_says_what_the_app_does_not_know(subs):
    _row(subs, T1, 1, 45)
    _row(subs, T2, 2, 12, unit="P3Y")
    rep = activity.report(subs.store, now=T0 + 3600)
    assert [(e["tenant"], e["term_unit"], e["notice"]) for e in rep["term_ends"]] == [(T2, "3 years", "≤30 days"),
                                                                                       (T1, "1 year", "")]
    assert "Partner Center" in rep["term_notice"] and "the app sends nothing" in rep["term_notice"]
    html = activity.report_html(rep)
    assert "Term ends within 60 days (2)" in html and "≤30 days" in html and "Partner Center" in html
    assert "introductory private offer is not known to the app" in html
    text = json.dumps(rep)
    assert "@" not in text and "obj-1" not in text


# ------------------------------------------------------------------ who may read it -------------------------------

@pytest.fixture
def client(subs, monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_MARKETPLACE"):
        monkeypatch.delenv(k, raising=False)
    mp.set_store(subs)
    now = time.time()
    for tid, n, left in ((T1, 1, 20), (T2, 2, 50)):
        subs.record(tid, SUB.format(n), mp.subscription_fields(
            sub_json(tid, n, term={"termUnit": "P1Y", "endDate": day(left, now) + "T00:00:00Z"})))
    from fabric_backend.server import build_app
    with TestClient(build_app()) as c:
        yield c
    mp.set_store(None)


def test_only_the_operator_reads_the_term_list(client, monkeypatch):
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Accept": "text/html"}):
        r = client.get("/admin/customers", headers=h)
        assert r.status_code == 403 and T1 not in r.text and "Term ends" not in r.text, h
    assert client.post("/admin/customers", data={"token": "wrong"}).status_code == 403
    r = client.get("/admin/customers", headers={"Authorization": "Bearer " + TOKEN})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert [(e["tenant"], e["notice"]) for e in r.json()["term_ends"]] == [(T1, "≤30 days"), (T2, "")]
    r = client.post("/admin/customers", data={"token": TOKEN})
    assert r.status_code == 200 and "Term ends within 60 days (2)" in r.text and T1 in r.text and TOKEN not in r.text
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", "")
    assert client.get("/admin/customers", headers={"Authorization": "Bearer " + TOKEN}).status_code == 404


def test_the_list_still_sends_nothing():
    src = open(activity.__file__, encoding="utf-8").read().lower()
    for word in ("urlopen", "import requests", "smtp", "webhook", ".emit(", "_http("):
        assert word not in src, word


# ------------------------------------------------------------------ the privacy page --------------------------------

def test_privacy_names_the_term_end():
    md = " ".join(pages.privacy_md().split())
    assert "the end day and unit of its current term" in md
    assert "terms that end within 60 days" in md
