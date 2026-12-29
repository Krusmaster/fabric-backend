"""Round RENEW1 (29 December 2026): the renewal watch (fabric_backend/renewal_watch.py, KRUSGRAPH_RENEWAL_WATCH).

A Marketplace subscription whose renewal is off gives the founder one event per term, across replicas and restarts; on
again clears it with one event; anything the answer does not say changes nothing; off, no call, no row and no byte
changes. /admin/customers lists it and /admin/customers/renewal holds the draft, both behind the metrics token. A fake
Marketplace API with the shape Microsoft Learn shows for Get subscription; invented ids; nothing reaches the network."""
import json
import re
import time

import pytest
from starlette.testclient import TestClient

from fabric_backend import activity, billing, marketplace as mp, renewal_watch as rw

T1 = "d1d1d1d1-0000-4000-8000-000000000001"
T2 = "d2d2d2d2-0000-4000-8000-000000000002"
S1 = "e0e0e0e0-0000-4000-8000-000000000001"
S2 = "e0e0e0e0-0000-4000-8000-000000000002"
OUR = "f0f0f0f0-0000-4000-8000-000000000001"
TOKEN = "renew1-test-token-" + "x" * 24
AUTH = {"Authorization": "Bearer " + TOKEN}
DAY = 86400
T0 = 1_798_545_600.0                                    # 29 December 2026, 12:00 UTC
END, NEXT_END = "2027-01-09", "2027-02-09"
MAIL = "buyer@alpha.example"


class Reply:
    def __init__(self, status, body=None):
        self.status_code, self._body, self.headers = status, body, {}

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeAPI:
    """The token endpoint and Get subscription; every other call fails the test."""

    def __init__(self):
        self.subs, self.status, self.got, self.token_status = {}, {}, [], 200

    def __call__(self, method, url, **kw):
        if url.endswith("/oauth2/v2.0/token"):
            return Reply(self.token_status, {"access_token": "t", "expires_in": 3600} if self.token_status == 200 else {"error": "x"})
        m = re.fullmatch(r"https://marketplaceapi\.microsoft\.com/api/saas/subscriptions/([0-9a-f-]+)\?api-version=2018-08-31", url)
        assert method == "GET" and m, f"unexpected call {method} {url}"
        self.got.append(m[1])
        what = self.status.get(m[1], 200)
        if isinstance(what, Exception):
            raise what
        return Reply(what, self.subs.get(m[1]) if what == 200 else None)


def answer(sid=S1, tid=T1, renew=False, end=END, **over):
    who = {"emailId": MAIL, "objectId": "obj-1", "tenantId": tid, "puid": "123"}
    out = {"id": sid, "name": "Alpha AB", "offerId": "krusgraph", "planId": "team", "quantity": None, "beneficiary": who,
           "purchaser": who, "isFreeTrial": False, "isTest": False, "autoRenew": renew, "saasSubscriptionStatus": "Subscribed",
           "term": {"startDate": "2026-12-09T00:00:00Z", "endDate": end + "T00:00:00Z", "termUnit": "P1M"}}
    out.update(over)
    return {k: v for k, v in out.items() if v is not ...}


class World:
    def __init__(self):
        self.store, self.api, self.events, self.now = mp.MemoryStore(), FakeAPI(), [], T0
        self.replicas = [self.fulfilment(), self.fulfilment()]

    def fulfilment(self):
        return mp.Fulfilment(mp.Config(OUR, OUR, "s"), http=self.api)

    def buy(self, tid=T1, sid=S1, status="Subscribed", **fields):
        mp.Subscriptions(self.store).record(tid, sid, {"offer": "krusgraph", "plan": "team", "status": status, **fields})

    def sweep(self, replica=0):
        before = len(self.events)
        n = rw.sweep(self.store, self.replicas[replica], self.now, self.events.append)
        assert n == len(self.events) - before
        return [e["event"] for e in self.events[before:]]

    def sub(self, tid=T1, sid=S1):
        return json.loads(self.store.get(mp.PARTITION, tid)[0]["subscriptions"])[sid]

    def rows(self):
        return json.dumps(sorted(self.store.rows.values(), key=lambda r: r["RowKey"]), sort_keys=True)     # etags included


@pytest.fixture
def world(monkeypatch):
    for v in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_SIGNUP", "KRUSGRAPH_ACTIVITY_DATES", "KRUSGRAPH_FOUNDER_WEBHOOK_URL"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv(rw.FLAG, "1")
    w = World()
    mp.set_store(mp.Subscriptions(w.store))
    rw.set_api(w.replicas[0])
    yield w
    mp.set_store(None)
    rw.set_api(None)


# ------------------------------------------------------------------ the sweep ------------------------------------------

def test_off_gives_one_event_and_stores_days_only(world):
    world.buy()
    world.api.subs[S1] = answer()
    assert world.sweep() == ["renewal_off"]
    e = world.events[0]
    assert (e["tenant"], e["subscription"], e["plan"], e["kind"], e["ends"], e["days_left"]) == (T1, S1, "team", "paid", END, 11)
    assert "may never have turned it on" in e["note"] and "test" not in e
    s = world.sub()
    assert {k: v for k, v in s.items() if k.startswith("renewal")} == {
        "renewal_off": END, "renewal_off_seen": "2026-12-29", "renewal_told": END}
    for private in (MAIL, "obj-1", "Alpha AB", "123"):
        assert private not in world.rows() and private not in json.dumps(world.events)
    after = world.rows()
    for _ in range(2):
        world.now += 5 * 3600
        assert world.sweep() == []
    assert world.rows() == after                                    # the same day, nothing new: no write either
    world.now += DAY
    assert world.sweep() == [] and world.sub() == {**s, "ms_checked": "2026-12-30"}      # one write a day: the day it was read


def test_on_off_on_and_off_again_in_one_term(world):
    world.buy()
    for renew, events in ((True, []), (False, ["renewal_off"]), (True, ["renewal_on_again"]), (False, []), (True, [])):
        world.api.subs[S1] = answer(renew=renew)
        assert world.sweep() == events, (renew, events)
        listed = activity.report(world.store, now=world.now)["renewal_off"]
        assert len(listed) == (0 if renew else 1)                   # the page always shows how it is now
    assert "renewal_off" not in world.sub() and world.sub()["renewal_told"] == END


def test_a_new_term_is_told_again_and_its_marks_replace_the_old(world):
    world.buy()
    world.api.subs[S1] = answer()
    assert world.sweep() == ["renewal_off"]
    world.api.subs[S1] = answer(renew=True, end=NEXT_END)            # turned on and renewed between two sweeps
    world.now += 15 * DAY
    assert world.sweep() == ["renewal_on_again"]
    assert not [k for k in world.sub() if k.startswith("renewal")]
    world.api.subs[S1] = answer(end=NEXT_END)
    assert world.sweep() == ["renewal_off"] and world.events[-1]["ends"] == NEXT_END
    assert world.sub()["renewal_told"] == NEXT_END


def test_two_replicas_and_a_restart_send_one(world):
    world.buy()
    world.api.subs[S1] = answer()
    seen = rw.reading(answer(), S1, "2026-12-29")
    assert world.sweep(0) == ["renewal_off"] and world.sweep(1) == []
    world.replicas[0] = world.fulfilment()                          # a restart
    assert world.sweep(0) == []
    assert rw.apply(world.store, T1, S1, seen, world.now) is None   # a replica that had read before the first one wrote


def test_the_replica_whose_write_comes_second_sends_nothing(world):
    world.buy()
    world.api.subs[S1] = answer()
    real, other = world.store.put, []

    def put(row, etag=""):
        if not other:
            other.append(None)
            other[0] = rw.apply(world.store, T1, S1, rw.reading(answer(), S1, "2026-12-29"), world.now)
        return real(row, etag)
    world.store.put = put
    assert world.sweep() == [] and other[0]["event"] == "renewal_off"


@pytest.mark.parametrize("over", [
    {"autoRenew": ...}, {"autoRenew": None}, {"autoRenew": "false"}, {"term": ...}, {"term": {"termUnit": "P1M"}},
    {"term": {"endDate": "2026-12-28T00:00:00Z"}}, {"term": {"endDate": "soon"}}, {"id": S2},
    {"saasSubscriptionStatus": "Suspended"}, {"saasSubscriptionStatus": ...}])
@pytest.mark.parametrize("stored_off", [False, True])
def test_an_answer_that_does_not_say_changes_nothing(world, over, stored_off):
    world.buy()
    if stored_off:
        world.api.subs[S1] = answer()
        world.sweep()
    kept = lambda: {k: v for k, v in world.sub().items() if k not in rw.MS_KEYS}  # noqa: E731
    before, row = kept(), world.rows()
    world.api.subs[S1] = answer(renew=stored_off, **over) if "autoRenew" not in over else answer(**over)
    assert world.sweep() == [] and kept() == before
    if "id" in over or over.get("saasSubscriptionStatus") is ...:   # not an answer about this subscription at all
        assert world.rows() == row


@pytest.mark.parametrize("failure", [404, 500, 429, 401, 403, TimeoutError("x")])
def test_an_error_changes_nothing_and_a_throttle_ends_the_pass(world, failure, caplog):
    world.buy()
    world.buy(T2, S2)
    world.api.subs[S2] = answer(S2, T2)
    world.api.status[S1] = failure
    before = world.sub()
    assert world.sweep() == ([] if failure in rw.STOP else ["renewal_off"])
    assert world.api.got == ([S1] if failure in rw.STOP else [S1, S2]) and world.sub() == before
    assert T1 not in caplog.text and S1 not in caplog.text
    world.api.status.clear()
    world.api.subs[S1] = answer()
    assert "renewal_off" in world.sweep()                           # the next sweep starts over


def test_three_failures_in_a_row_or_a_refused_token_end_the_pass(world):
    sids = [f"e0e0e0e0-0000-4000-8000-0000000000{i:02d}" for i in range(10, 16)]
    for s in sids:
        world.buy(sid=s)
        world.api.status[s] = 503
    assert world.sweep() == [] and world.api.got == sids[:3]
    world.api.got.clear()
    world.api.token_status = 400
    world.replicas[0] = world.fulfilment()
    assert world.sweep() == [] and world.api.got == []


def test_unsubscribed_is_not_asked_for_and_suspended_gives_no_event(world):
    world.buy(status="Unsubscribed")
    world.buy(T2, S2, status="Suspended")
    world.api.subs[S2] = answer(S2, T2)
    assert world.sweep() == [] and world.api.got == [S2] and "renewal_off" not in world.sub(T2, S2)


# ------------------------------------------------------------------ Microsoft's last answer ----------------------------

def _answers(world):
    rep = activity.report(world.store, now=world.now)
    return rep["microsoft_answers"], activity.report_html(rep, key="k"), rep["renewal_off"]


def test_the_page_shows_the_last_answer_and_marks_nothing_that_agrees(world):
    world.buy()
    assert "At Microsoft: not read yet." in _answers(world)[1]
    world.api.subs[S1] = answer()
    world.sweep()
    (e,), text, _ = _answers(world)
    assert (e["status_here"], e["status_microsoft"], e["renewal"], e["ends"], e["last_checked"], e["marks"]) == (
        "Subscribed", "Subscribed", "off", END, "2026-12-29", [])
    assert "Last checked 2026-12-29." in text and "Look at this" not in text


def test_a_missed_unsubscribe_is_marked_and_closes_nothing(world):
    world.buy()
    world.api.subs[S1] = answer()
    world.sweep()
    world.now += 12 * DAY                                           # 10 January: the end day has passed, no webhook came
    (e,), text, off = _answers(world)
    assert e["marks"] == ["end day passed"] and "Look at this: end day passed" in text and off == []
    world.api.subs[S1] = answer(saasSubscriptionStatus="Unsubscribed")
    assert world.sweep() == []
    (e,), text, off = _answers(world)
    assert e["marks"] == ["status differs", "end day passed"] and e["status_microsoft"] == "Unsubscribed" and off == []
    assert world.sub()["status"] == "Subscribed" and mp.features(T1) == {"*"}               # access is as before
    world.api.status[S1] = 500
    world.now += DAY
    world.sweep()
    assert _answers(world)[0][0]["last_checked"] == "2027-01-10"    # an error does not count as a check


def test_a_renewal_or_a_suspension_the_webhook_brought(world):
    world.buy()
    world.api.subs[S1] = answer(renew=True)
    world.sweep()
    world.now += 12 * DAY
    world.buy(term_end=NEXT_END)                                    # Renew came; the sweep has not run since
    assert _answers(world)[0][0]["marks"] == []
    world.buy(status="Suspended")
    assert _answers(world)[0][0]["marks"] == ["status differs"]


def test_a_free_trial_and_a_test_purchase_are_told_apart(world):
    world.buy()
    world.buy(T2, S2)
    world.api.subs = {S1: answer(isFreeTrial=True, isTest=True), S2: answer(S2, T2, isFreeTrial=...)}
    assert world.sweep() == ["renewal_off"] * 2
    assert [(e["kind"], e.get("test")) for e in world.events] == [("free trial", True), ("paid", None)]
    assert world.sub()["renewal_off_trial"] is True and "renewal_off_trial" not in world.sub(T2, S2)


def test_a_webhook_after_the_sweep_keeps_the_marks_and_renew_takes_it_off_the_list(world):
    world.buy()
    world.api.subs[S1] = answer()
    world.sweep()
    world.buy(term_end=END)
    assert world.sub()["renewal_told"] == END and len(activity.report(world.store, now=world.now)["renewal_off"]) == 1
    world.buy(term_end=NEXT_END)                                    # Renew, before the next sweep
    assert activity.report(world.store, now=world.now)["renewal_off"] == []


# ------------------------------------------------------------------ the 6-hour sweep and the switch --------------------

def test_the_sweeper_starts_with_this_switch_alone_and_not_without_it(world, monkeypatch):
    started = []

    class Thread:
        def __init__(self, **kw):
            started.append(kw["name"])

        def start(self):
            pass

        def is_alive(self):
            return False
    monkeypatch.setattr(billing.threading, "Thread", Thread)
    monkeypatch.setattr(billing, "_sweeper", None)
    assert billing.start_sweeper() is True and started == ["krusgraph-trial-sweep"]
    monkeypatch.setattr(billing, "_sweeper", None)
    monkeypatch.setenv(rw.FLAG, "0")
    assert billing.start_sweeper() is False and len(started) == 1


def test_sweep_once_sends_on_the_founder_channel_and_a_failure_does_not_stop_the_others(world, monkeypatch, capsys):
    world.buy()
    world.api.subs[S1] = answer(end=time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * DAY)))
    billing.sweep_once()
    line = json.loads(capsys.readouterr().out.strip())
    assert line["krusgraph"] == "billing" and line["event"] == "renewal_off" and MAIL not in json.dumps(line)
    assert "renewal off and will end" in json.dumps(billing.founder_card(line))
    ran = []
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    monkeypatch.setattr(billing, "trials", lambda: type("T", (), {"sweep": lambda self: ran.append("trials")})())
    monkeypatch.setattr(rw, "sweep", lambda: 1 / 0)
    billing.sweep_once()
    assert ran == ["trials"]


def test_without_marketplace_nothing_is_read(world, monkeypatch, caplog):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "0")
    world.buy()
    assert world.sweep() == [] and world.api.got == [] and "needs KRUSGRAPH_MARKETPLACE=1" in caplog.text


def test_off_there_is_no_call_no_change_and_no_route(world, monkeypatch):
    world.buy()
    world.api.subs[S1] = answer()
    world.sweep()                                                   # what an earlier "on" left in the row
    world.api.got.clear()
    before = world.rows()
    monkeypatch.setenv(rw.FLAG, "0")
    monkeypatch.setattr(rw, "sweep", lambda *a, **k: pytest.fail("no sweep while the switch is off"))
    billing.sweep_once()
    assert world.api.got == [] and world.rows() == before and rw.routes() == []
    rep = activity.report(world.store, now=world.now)
    assert "renewal_off" not in json.dumps(rep) and "microsoft_answers" not in rep and "Renewal off" not in activity.report_html(rep, key="k")


# ------------------------------------------------------------------ the page and the draft -----------------------------

@pytest.fixture
def client(world, monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    for k, v in (("TENANT_ID", OUR), ("CLIENT_ID", OUR), ("CLIENT_SECRET", "s")):
        monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_" + k, v)
    monkeypatch.setattr(billing, "start_sweeper", lambda *a, **k: False)
    world.now = time.time()
    world.end = time.strftime("%Y-%m-%d", time.gmtime(world.now + 11 * DAY))
    world.buy()
    world.api.subs[S1] = answer(end=world.end)
    world.sweep()
    from fabric_backend.server import build_app
    with TestClient(build_app()) as c:
        yield c


def test_the_list_shows_it_and_opens_the_draft(client, world):
    r = client.get("/admin/customers", headers=AUTH)
    assert [(e["tenant"], e["ends"], e["how_far"], e["last_use"]) for e in r.json()["renewal_off"]] == [
        (T1, world.end, "no step recorded", None)]
    r = client.post("/admin/customers", data={"token": TOKEN})
    assert f"Renewal off, ends {rw.day_words(world.end)}" in r.text and f'action="{rw.PATH}"' in r.text
    key = re.search(r'name="publish_key" value="([0-9a-f]+)"', r.text)[1]
    r = client.post(rw.PATH, data={"publish_key": key, "tenant": T1, "subscription": S1})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"
    assert "script-src 'self'" in r.headers["content-security-policy"] and '<script src="/static/guide.js"' in r.text
    assert 'data-copy="body-en"' in r.text and 'data-copy="body-sv"' in r.text and "[name]" in r.text
    assert TOKEN not in r.text and MAIL not in r.text and "Alpha AB" not in r.text
    assert client.get("/static/guide.js").status_code == 200
    assert client.post("/admin/customers", data={"publish_key": key}).status_code == 200          # Back to the list


def test_nobody_reads_the_draft_without_the_token(client, monkeypatch):
    ids = {"tenant": T1, "subscription": S1}
    for h, extra in (({}, {}), ({"Authorization": "Bearer wrong"}, {}), ({}, {"publish_key": "0" * 40}), ({}, {"token": "wrong"})):
        r = client.post(rw.PATH, headers=h, data={**ids, **extra})
        assert r.status_code == 403 and T1 not in r.text
    assert client.get(rw.PATH, headers=AUTH).status_code == 405
    assert client.post(rw.PATH, headers=AUTH, data=ids).status_code == 200
    for wrong in ({"tenant": T2, "subscription": S1}, {"tenant": T1, "subscription": S2}, {"tenant": "'", "subscription": "x"}, {}):
        assert client.post(rw.PATH, headers=AUTH, data=wrong).status_code == 404
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", "")
    assert client.post(rw.PATH, headers=AUTH, data=ids).status_code == 404


def test_no_value_of_a_row_reaches_a_page_unescaped(client, world):
    bad = '"><script>alert(1)</script>'
    row, etag = world.store.get(mp.PARTITION, T1)
    subs = json.loads(row["subscriptions"])
    subs[S1].update({"plan": bad, "renewal_off_seen": '"><i>x', "ms_checked": "<i>z", "ms_renews": "<i>z"})
    subs[bad] = {**subs[S1]}
    assert world.store.put({**row, "subscriptions": json.dumps(subs), "last_activity_at": "<b>x</b>", "first_check_at": "<u>y</u>"}, etag)
    lst = client.post("/admin/customers", data={"token": TOKEN}).text
    one = client.post(rw.PATH, headers=AUTH, data={"tenant": T1, "subscription": S1}).text
    for text in (lst, one):
        assert "&lt;script&gt;" in text and "alert(1)</script>" not in text
        for tag in ("<b>", "<u>", "<i>"):
            assert tag not in text


@pytest.mark.parametrize("trial", [False, True])
def test_the_draft_asks_offers_help_and_promises_nothing(trial):
    en, sv = rw.draft(END, trial), rw.draft(END, trial, "sv")
    assert ("free trial" in en["subject"]) is trial and ("provperiod" in sv["subject"]) is trial
    assert en["subject"].endswith("9 January 2027") and sv["subject"].endswith("9 januari 2027")
    for words in ("Was something missing", "help with anything", "no thanks"):
        assert words in en["body"]
    for words in ("saknade", "hjälp med något", "nej tack"):
        assert words in sv["body"]
    for d in (en, sv):
        text = (d["subject"] + d["body"]).lower()
        assert "you turned" not in text and "ni stängde" not in text                      # Microsoft does not say who did
        assert not re.search(r"%|discount|rabatt|price|pris\b|offer\b|erbjud|sek\b|eur\b|kr\b|minut|faster|snabb|save|spar", text)
