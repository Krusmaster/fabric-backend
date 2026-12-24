"""SU2 (14 December 2026): automatic onboarding e-mails and the personal onboarding page on top of SU1's signup
(fabric_backend/mail.py, mail_texts.py, onboarding.py).

No e-mail is sent and nothing goes over the network: the sender is a fake that records what it was given, the store is
in memory, Microsoft Entra's discovery is mocked and the clock is fixed. Invented organisations (alpha.example,
beta.example) and invented tenant ids only."""
import json
import re
import time
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from fabric_backend import billing, mail, mail_texts, marketplace as mp, onboarding, server, signup, tenant_access
from test_a11y1_axe import axe  # noqa: F401 — the pinned axe-core fixture (installed with npm ci when missing)
from test_su1_signup import ENV, T0, TID, TID2, Clock, entra

DAY = 86400
TOKEN = "t" * 40 + "-metrics-token-for-tests"          # 32+ characters, invented


class FakeSender:
    """Records each e-mail; `answers` is a list of what the next sends do: an operation id, or a SendError."""

    def __init__(self):
        self.sent, self.answers, self.states = [], [], {}

    def send(self, to, subject, text, html, operation_id, headers=None):
        self.sent.append(SimpleNamespace(to=to, subject=subject, text=text, html=html, op=operation_id,
                                         headers=headers or {}))
        if self.answers:
            a = self.answers.pop(0)
            if isinstance(a, Exception):
                raise a
        return operation_id

    def status(self, op):
        return self.states.get(op, "Running")


@pytest.fixture
def world(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    for k in ("KRUSGRAPH_SIGNUP_TRIAL_DAYS", "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_TRIAL_EXEMPT_TENANTS",
              "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "KRUSGRAPH_SIGNUP_AUTO_ALLOW", "KRUSGRAPH_MARKETPLACE_OFFER_URL",
              "KRUSGRAPH_MAIL_RATE", "KRUSGRAPH_MAIL_RATE_TENANT", "KRUSGRAPH_ONBOARD_TOKEN_DAYS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    monkeypatch.setenv("KRUSGRAPH_MAIL", "1")
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", "c3c3c3c3-0000-4000-8000-000000000003")
    store = mp.MemoryStore()
    clock, events = Clock(), []
    mp.set_store(mp.Subscriptions(store))
    billing.set_trials(billing.Trials(store, clock=clock, emit=events.append, salt="test-salt-not-secret"))
    signup.set_limiter(None)
    mail.set_limiter(None)
    mail.forget_logged()
    onboarding.forget_notes()
    onboarding.forget_allowed()
    sender = FakeSender()
    mail.set_sender(sender)
    monkeypatch.setattr(signup, "_http_get", entra({"alpha.example": TID, "beta.example": TID2}))
    monkeypatch.setattr(billing, "_default_emit", events.append)
    monkeypatch.setattr(onboarding, "_background", lambda fn: fn())
    monkeypatch.setattr(onboarding, "_rows", lambda: store)
    yield SimpleNamespace(store=store, clock=clock, events=events, sender=sender)
    mp.set_store(None)
    billing.set_trials(None)
    mail.set_sender(None)
    mail.set_limiter(None)
    signup.set_limiter(None)


def sign_up(world, email, ip="192.0.2.10"):
    out = signup.handle({"email": email, "consent": "yes", "source": "home"}, ip, rows=world.store, clock=world.clock)
    assert out["ok"], out
    return world.store.get(signup.PARTITION, signup.row_key(out["tid"], email.strip().lower()))[0]


def outbox(world):
    return {r["RowKey"].rsplit(".", 1)[1] + ":" + r["RowKey"].split(".")[1]: r for r in world.store.query(mail.PARTITION)}


def token_in(text, path):
    m = re.search(re.escape(path) + r"/([A-Za-z0-9_-]{40,64})", text)
    return m.group(1) if m else None


def start_trial(world, tid=TID):
    billing.trials().touch(tid, None, "mcp")


# ------------------------------------------------------------------ the welcome and idempotency ------------------------

def test_a_new_signup_gets_one_welcome_with_an_onboarding_link_and_a_second_signup_gets_none(world):
    person = sign_up(world, "ann@alpha.example")
    [w] = world.sender.sent
    assert w.to == "ann@alpha.example" and w.subject == "Your Krusgraph trial: the next steps"
    assert token_in(w.text, "/onboard") and "List-Unsubscribe" not in w.headers      # (a) is no reminder
    assert "https://krusgraph.test/privacy" in w.text and "Kruse Consulting AB · Org. no." in w.text
    world.clock.t += 60
    sign_up(world, "ann@alpha.example")                                          # the same person again: not new
    assert len(world.sender.sent) == 1
    [row] = world.store.query(mail.PARTITION)
    assert row["RowKey"] == f"{person['RowKey']}.welcome" and row["status"] == "accepted"
    assert "email" not in row and "ann" not in json.dumps(row)                    # the address stays in the signup row


def test_the_outbox_never_sends_one_step_twice_to_one_person(world):
    person = sign_up(world, "ann@alpha.example")
    for _ in range(3):
        assert onboarding.send(world.store, person, "welcome", world.clock) == "duplicate"
    assert mail.deliver(world.store, tenant=TID, signup_key=person["RowKey"], step="welcome", to=person["email"],
                        build=lambda: pytest.fail("built again"), clock=world.clock) == "duplicate"
    assert len(world.sender.sent) == 1


def test_one_operation_id_per_outbox_row_so_communication_services_takes_it_once():
    assert mail.operation_id("x.y.welcome") == mail.operation_id("x.y.welcome") != mail.operation_id("x.y.trial_ended")


def test_a_colleague_gets_their_own_welcome(world):
    sign_up(world, "ann@alpha.example")
    sign_up(world, "bo@alpha.example")
    assert [m.to for m in world.sender.sent] == ["ann@alpha.example", "bo@alpha.example"]


# ------------------------------------------------------------------ the switch off -------------------------------------

def test_with_the_mail_switch_off_nothing_is_sent_or_written_and_each_would_be_send_is_logged_masked(world, monkeypatch,
                                                                                                     capsys):
    monkeypatch.setenv("KRUSGRAPH_MAIL", "0")
    person = sign_up(world, "ann.berg@alpha.example")
    assert world.sender.sent == [] and world.store.query(mail.PARTITION) == []
    assert world.store.query(onboarding.TOKEN_PARTITION) == []                     # no token is made either
    onboarding.send(world.store, person, "welcome", world.clock)                   # logged once per replica
    out = capsys.readouterr().out
    lines = [json.loads(x) for x in out.splitlines() if x.startswith('{"krusgraph":"mail"')]
    assert lines == [{"krusgraph": "mail", "event": "mail_not_sent", "reason": "switch_off", "step": "welcome",
                      "tenant": TID, "to": "a…@alpha.example"}]
    assert "ann.berg" not in out
    assert "This site sends no e-mail" in signup.thanks_page("alpha.example")      # SU1's words, unchanged


def test_with_the_mail_switch_off_the_sweep_and_the_publish_mark_send_nothing(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MAIL", "0")
    sign_up(world, "ann@alpha.example")
    onboarding.mark_published(world.store, TID, clock=world.clock)
    world.clock.t += 6 * DAY
    onboarding.sweep(world.store, world.clock)
    assert world.sender.sent == [] and world.store.query(mail.PARTITION) == []


def test_with_the_signup_switch_off_the_routes_are_the_sites_404_and_nothing_is_recorded(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KRUSGRAPH_SIGNUP", raising=False)
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    with TestClient(server.build_app()) as c:
        unknown = c.get("/no-such-page-su2", headers={"accept": "text/html"})
        for path in ("/onboard/" + "a" * 43, "/unsubscribe/" + "a" * 43, "/admin/onboarding"):
            r = c.get(path, headers={"accept": "text/html", "authorization": f"Bearer {TOKEN}"})
            assert r.status_code == 404 and r.text == unknown.text.replace("/no-such-page-su2", path), path
    assert onboarding.enabled() is False and onboarding.sweep() == {"polled": 0, "retried": 0, "reminders": 0}
    store = mp.MemoryStore()
    onboarding.note(TID, "consented", store=store)
    assert store.rows == {}


# ------------------------------------------------------------------ failures, retries, rate limits ---------------------

def test_a_temporary_failure_waits_with_backoff_and_a_later_sweep_sends_it(world):
    world.sender.answers = [mail.SendError("HTTP 503", True, 503)]
    person = sign_up(world, "ann@alpha.example")
    row = world.store.get(mail.PARTITION, f"{person['RowKey']}.welcome")[0]
    assert row["status"] == "retry" and row["attempts"] == "1"
    assert mail._parse(row["next_try_at"]) == T0 + mail.BACKOFF[0]
    onboarding.sweep(world.store, world.clock)                       # not yet
    assert len(world.sender.sent) == 1
    world.clock.t += mail.BACKOFF[0]
    assert onboarding.sweep(world.store, world.clock)["retried"] == 1
    row = world.store.get(mail.PARTITION, f"{person['RowKey']}.welcome")[0]
    assert row["status"] == "accepted" and row["attempts"] == "2" and len(world.sender.sent) == 2
    # the first try's token was replaced by the second's: only the link in the e-mail that went out works
    first, second = (token_in(m.text, "/onboard") for m in world.sender.sent)
    assert onboarding.lookup(world.store, first, "onboard", world.clock) is None
    assert onboarding.lookup(world.store, second, "onboard", world.clock) is not None


def test_retries_inside_one_send_grow_and_honour_retry_after():
    waits, calls = [], []

    class R:
        def __init__(self, status, retry_after=None):
            self.status_code, self.headers = status, ({"Retry-After": retry_after} if retry_after else {})

        def json(self):
            return {"id": "op-1"}

    answers = [R(503), R(429, "7"), R(202)]

    def http(method, url, **kw):
        calls.append((method, url, kw["headers"]))
        return answers.pop(0)
    s = mail.AcsSender("https://acs.example.communication.azure.com", key=b"k" * 32, http=http, sleep=waits.append)
    assert s.send("ann@alpha.example", "s", "t", "<p>t</p>", "op-1") == "op-1"
    assert waits == [1.0, 7.0] and len(calls) == 3
    assert calls[0][1] == "https://acs.example.communication.azure.com/emails:send?api-version=2023-03-31"
    assert calls[0][2]["Operation-Id"] == "op-1" and calls[0][2]["Authorization"].startswith("HMAC-SHA256 SignedHeaders=")


def test_a_hard_failure_marks_the_row_and_tells_the_founder_with_the_address_masked(world, capsys):
    world.sender.answers = [mail.SendError("HTTP 400", False, 400)]
    person = sign_up(world, "ann.berg@alpha.example")
    row = world.store.get(mail.PARTITION, f"{person['RowKey']}.welcome")[0]
    assert row["status"] == "failed" and row["reason"] == "HTTP 400"
    [failed] = [e for e in world.events if e["event"] == "mail_failed"]
    assert failed == {"event": "mail_failed", "tenant": TID, "step": "welcome", "reason": "HTTP 400",
                      "to": "a…@alpha.example"}
    assert "could not be delivered" in json.dumps(billing.founder_card(failed))
    assert "ann.berg" not in json.dumps(world.events) + capsys.readouterr().out
    world.clock.t += 30 * DAY
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == 1                                 # a failed row is never tried again


def test_after_max_attempts_a_row_is_failed(world):
    world.sender.answers = [mail.SendError("HTTP 500", True, 500)] * mail.MAX_ATTEMPTS
    person = sign_up(world, "ann@alpha.example")
    for _ in range(mail.MAX_ATTEMPTS):
        world.clock.t += max(mail.BACKOFF) + 1
        onboarding.sweep(world.store, world.clock)
    row = world.store.get(mail.PARTITION, f"{person['RowKey']}.welcome")[0]
    assert row["status"] == "failed" and int(row["attempts"]) == mail.MAX_ATTEMPTS
    assert len(world.sender.sent) == mail.MAX_ATTEMPTS
    assert [e["event"] for e in world.events].count("mail_failed") == 1


def test_an_operation_that_fails_after_it_was_accepted_is_marked_and_the_founder_hears(world):
    person = sign_up(world, "ann@alpha.example")
    sign_up(world, "bo@alpha.example")
    ann, bo = world.sender.sent
    world.sender.states = {ann.op: "Failed", bo.op: "Succeeded"}
    assert onboarding.sweep(world.store, world.clock)["polled"] == 2
    assert world.store.get(mail.PARTITION, f"{person['RowKey']}.welcome")[0]["status"] == "failed"
    assert {r["status"] for r in world.store.query(mail.PARTITION)} == {"failed", "sent"}
    assert [e["reason"] for e in world.events if e["event"] == "mail_failed"] == ["operation Failed"]


def test_the_rate_limit_keeps_the_row_for_the_sweep(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MAIL_RATE", "1/hour")
    mail.set_limiter(None)
    sign_up(world, "ann@alpha.example")
    bo = sign_up(world, "bo@alpha.example")
    assert len(world.sender.sent) == 1
    row = world.store.get(mail.PARTITION, f"{bo['RowKey']}.welcome")[0]
    assert row["status"] == "retry" and row["reason"] == "rate limited" and row["attempts"] == "0"


# ------------------------------------------------------------------ the sender's request -------------------------------

def test_the_request_has_the_sender_reply_to_no_tracking_and_list_unsubscribe_only_for_reminders(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KRUSGRAPH_MAIL_SENDER", raising=False)
    sent = []

    class R:
        status_code, headers = 202, {}

        def json(self):
            return {"id": "op"}

    def http(method, url, **kw):
        sent.append(json.loads(kw["data"]))
        return R()
    s = mail.AcsSender("https://acs.example.communication.azure.com", token=lambda: "bearer-x", http=http)
    s.send("ann@alpha.example", "S", "T", "<p>T</p>", "op", {"List-Unsubscribe": "<https://x/unsubscribe/t>",
                                                              "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
    [body] = sent
    assert body["senderAddress"] == "hello@krusgraph.com" and body["replyTo"] == [{"address": "hello@krusgraph.test"}]
    assert body["userEngagementTrackingDisabled"] is True and body["recipients"] == {"to": [{"address": "ann@alpha.example"}]}
    assert body["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    monkeypatch.setenv("KRUSGRAPH_MAIL_SENDER", "onboarding@krusgraph.test")
    assert mail.sender() == "onboarding@krusgraph.test"


def test_the_connection_string_is_parsed_and_the_signature_follows_the_documented_string():
    import base64
    import hashlib
    import hmac as _hmac
    key = base64.b64encode(b"secret-key-for-tests").decode()
    endpoint, raw = mail.parse_connection_string(f"endpoint=https://acs.example.communication.azure.com/;accesskey={key}")
    assert endpoint == "https://acs.example.communication.azure.com" and raw == b"secret-key-for-tests"
    h = mail.hmac_headers("POST", endpoint + "/emails:send?api-version=2023-03-31", b"{}", raw, now=T0)
    content = base64.b64encode(hashlib.sha256(b"{}").digest()).decode()
    to_sign = f"POST\n/emails:send?api-version=2023-03-31\n{h['x-ms-date']};acs.example.communication.azure.com;{content}"
    sig = base64.b64encode(_hmac.new(raw, to_sign.encode(), hashlib.sha256).digest()).decode()
    assert h["Authorization"] == f"HMAC-SHA256 SignedHeaders=x-ms-date;host;x-ms-content-sha256&Signature={sig}"
    with pytest.raises(ValueError):
        mail.parse_connection_string("endpoint=http://plain;accesskey=x")


def test_no_secret_default_and_a_missing_setting_is_a_clear_error(monkeypatch):
    for k in ("KRUSGRAPH_MAIL_CONNECTION_STRING", "KRUSGRAPH_MAIL_ENDPOINT"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(LookupError):
        mail.AcsSender.from_env()
    monkeypatch.setenv("KRUSGRAPH_MAIL_ENDPOINT", "https://acs.example.communication.azure.com")
    assert mail.AcsSender.from_env().key is None                     # the managed identity


# ------------------------------------------------------------------ tokens ---------------------------------------------

def test_tokens_are_random_stored_only_as_a_hash_and_expire(world):
    sign_up(world, "ann@alpha.example")
    token = token_in(world.sender.sent[0].text, "/onboard")
    assert len(token) >= 43
    [row] = world.store.query(onboarding.TOKEN_PARTITION)
    assert row["RowKey"] == onboarding.token_hash(token) != token
    assert token not in json.dumps(list(world.store.rows.values()), default=str)
    assert mail._parse(row["expires_at"]) == T0 + onboarding.DEFAULT_TOKEN_DAYS * DAY
    assert onboarding.lookup(world.store, token, "onboard", world.clock) is not None
    assert onboarding.lookup(world.store, token, "unsubscribe", world.clock) is None    # a token is for one use only
    world.clock.t = T0 + onboarding.DEFAULT_TOKEN_DAYS * DAY
    assert onboarding.lookup(world.store, token, "onboard", world.clock) is None
    assert onboarding.page_html(world.store, token, world.clock) is None
    for bad in ("", "short", token + "x" * 30, "../" + token[3:], token.upper() + "!"):
        assert onboarding.lookup(world.store, bad, "onboard", world.clock) is None


def test_the_token_days_are_a_setting(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_ONBOARD_TOKEN_DAYS", "30")
    sign_up(world, "ann@alpha.example")
    [row] = world.store.query(onboarding.TOKEN_PARTITION)
    assert mail._parse(row["expires_at"]) == T0 + 30 * DAY


# ------------------------------------------------------------------ the checklist and the page -------------------------

def states(world, tid=TID, signed="2026-12-14T00:00:00Z"):
    return {s["id"]: ("done" if s["done"] else "waiting" if s.get("waiting") else "todo")
            for s in onboarding.checklist(world.store, tid, signed)}


def test_the_checklist_follows_what_the_server_knows(world, monkeypatch):
    sign_up(world, "ann@alpha.example")
    assert states(world) == {"signed-up": "done", "available": "waiting", "consented": "todo", "opened": "todo",
                             "built": "todo"}
    onboarding.mark_published(world.store, TID, clock=world.clock)
    assert states(world)["available"] == "done"                       # no static list: the backend answers everyone
    monkeypatch.setenv("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", TID2)
    assert states(world)["available"] == "waiting"                    # marked, but the backend does not answer it yet
    monkeypatch.setenv("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", f"{TID2},{TID}")
    assert states(world)["available"] == "done"
    for step in onboarding.PROGRESS:
        onboarding.note(TID, step, store=world.store, clock=world.clock)
    assert set(states(world).values()) == {"done"}


def test_a_first_call_counts_as_approved_from_the_trial_row_too(world):
    sign_up(world, "ann@alpha.example")
    start_trial(world)
    assert states(world)["consented"] == "done"


def test_progress_is_written_once_per_replica_and_only_for_signed_up_tenants(world):
    calls = []

    class Counting(mp.MemoryStore):
        def get(self, pk, rk):
            calls.append((pk, rk))
            return super().get(pk, rk)
    store = Counting()
    onboarding.note(TID, "consented", store=store, clock=world.clock)           # no signup: nothing written
    assert store.rows == {}
    onboarding.note(TID, "consented", store=store, clock=world.clock)           # remembered: no second read
    assert len(calls) == 1
    onboarding.note("not-a-tenant", "consented", store=store)
    onboarding.note(TID, "deleted_everything", store=store)
    assert len(calls) == 1


def page(world, token):
    return onboarding.page_html(world.store, token, world.clock)


def test_the_page_has_the_consent_links_with_the_tenant_id_and_the_fabric_steps(world):
    sign_up(world, "ann.berg@alpha.example")
    text = page(world, token_in(world.sender.sent[0].text, "/onboard"))
    assert f"https://login.microsoftonline.com/{TID}/adminconsent?client_id=853a0cf0-7d35-42b7-b384-26178755a72a" in text
    assert f"https://login.microsoftonline.com/{TID}/adminconsent?client_id=cid-123" in text
    assert "Users can see and work with additional workloads not validated by Microsoft" in text
    assert "Capacity admins and contributors can add and remove additional workloads" in text
    assert "We are making Krusgraph available for your organisation" in text and "preview" in text
    assert "ann.berg" not in text and "noindex" in text and "<script" not in text.split("<main", 1)[1].split("</main>")[0]
    assert 'href="/privacy"' in text


def test_tenant_isolation_one_token_shows_one_organisation(world):
    sign_up(world, "ann@alpha.example")
    sign_up(world, "cy@beta.example")
    onboarding.mark_published(world.store, TID2, clock=world.clock)
    onboarding.note(TID2, "built", store=world.store, clock=world.clock)
    a_token = token_in(world.sender.sent[0].text, "/onboard")
    text = page(world, a_token)
    assert TID in text and "alpha.example" in text
    assert TID2 not in text and "beta.example" not in text and "cy@" not in text
    assert 'id="step-built" data-state="todo"' in text and 'id="step-available" data-state="waiting"' in text
    # a token whose row names another tenant than its person's is refused (a row cannot be stitched together)
    tok = world.store.get(onboarding.TOKEN_PARTITION, onboarding.token_hash(a_token))[0]
    world.store.rows[(onboarding.TOKEN_PARTITION, tok["RowKey"])]["tenant"] = TID2
    assert page(world, a_token) is None
    # (b) went only to beta's person
    assert [m.to for m in world.sender.sent if m.subject.startswith("Krusgraph is now available")] == ["cy@beta.example"]


def test_the_routes_answer_the_page_with_no_referrer_and_an_unknown_token_with_404(world, monkeypatch):
    sign_up(world, "ann@alpha.example")
    token = token_in(world.sender.sent[0].text, "/onboard")
    with TestClient(server.build_app()) as c:
        r = c.get(f"/onboard/{token}")
        assert r.status_code == 200 and r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
        assert "form-action 'self'" in r.headers["content-security-policy"] and "set-cookie" not in r.headers
        assert token not in r.text                            # the token is in the address only, never on the page
        bad = c.get("/onboard/" + "b" * 43)
        assert bad.status_code == 404 and "This link is not valid" in bad.text


# ------------------------------------------------------------------ unsubscribe -----------------------------------------

def reminder_world(world):
    person = sign_up(world, "ann@alpha.example")
    onboarding.mark_published(world.store, TID, clock=world.clock)
    world.clock.t += onboarding.CONSENT_REMINDER_DAYS * DAY
    onboarding.sweep(world.store, world.clock)
    return person, world.sender.sent[-1]


def test_a_reminder_carries_the_unsubscribe_link_and_header_and_the_post_stops_the_rest(world):
    person, rem = reminder_world(world)
    assert rem.subject.startswith("Krusgraph for Fabric: waiting for approval")
    token = token_in(rem.text, "/unsubscribe")
    assert rem.headers["List-Unsubscribe"] == f"<https://krusgraph.test/unsubscribe/{token}>"
    assert rem.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    with TestClient(server.build_app()) as c:
        g = c.get(f"/unsubscribe/{token}")                    # a link checker that opens the link stops nothing
        assert g.status_code == 200 and f'action="/unsubscribe/{token}"' in g.text
        assert not world.store.get(signup.PARTITION, person["RowKey"])[0].get("unsubscribed_at")
        p = c.post(f"/unsubscribe/{token}", content=b"List-Unsubscribe=One-Click",
                   headers={"content-type": "application/x-www-form-urlencoded"})
        assert p.status_code == 200 and "Reminders stopped" in p.text
        assert c.post("/unsubscribe/" + "x" * 43).status_code == 404
    assert world.store.get(signup.PARTITION, person["RowKey"])[0]["unsubscribed_at"]
    start_trial(world)
    trial = world.store.get(billing.PARTITION, TID)[0]
    world.clock.t = billing._parse(trial["trial_ends"]) - DAY
    n = len(world.sender.sent)
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == n                       # (d) is a reminder: not sent


def test_unsubscribe_does_not_stop_the_fabric_available_mail(world):
    person = sign_up(world, "ann@alpha.example")
    tok, _ = onboarding.new_token(world.store, "unsubscribe", TID, person["RowKey"], world.clock)
    assert onboarding.unsubscribe(world.store, tok, world.clock) is True
    onboarding.mark_published(world.store, TID, clock=world.clock)
    assert world.sender.sent[-1].subject == "Krusgraph is now available in Fabric for your organisation"
    assert "List-Unsubscribe" not in world.sender.sent[-1].headers


# ------------------------------------------------------------------ the reminders' timing -------------------------------

def subjects(world):
    return [m.subject for m in world.sender.sent]


def test_the_consent_reminder_comes_5_days_after_publishing_once_and_not_after_a_sign_in(world):
    sign_up(world, "ann@alpha.example")
    sign_up(world, "cy@beta.example")
    onboarding.mark_published(world.store, TID, clock=world.clock)
    onboarding.mark_published(world.store, TID2, clock=world.clock)
    onboarding.note(TID2, "consented", store=world.store, clock=world.clock)          # beta signed in
    world.clock.t += onboarding.CONSENT_REMINDER_DAYS * DAY - 60
    onboarding.sweep(world.store, world.clock)
    assert not any("waiting for approval" in s for s in subjects(world))
    world.clock.t += 60
    onboarding.sweep(world.store, world.clock)
    world.clock.t += DAY
    onboarding.sweep(world.store, world.clock)
    reminders = [m for m in world.sender.sent if "waiting for approval" in m.subject]
    assert [m.to for m in reminders] == ["ann@alpha.example"]


def test_no_consent_reminder_without_the_publish_mark_or_long_after_it(world):
    sign_up(world, "ann@alpha.example")
    world.clock.t += 10 * DAY
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == 1
    onboarding.mark_published(world.store, TID, clock=world.clock)
    world.clock.t += onboarding.CONSENT_REMINDER_UNTIL * DAY
    onboarding.sweep(world.store, world.clock)
    assert not any("waiting for approval" in s for s in subjects(world))


def test_the_trial_reminders_7_days_before_and_after_the_end_once_each(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", "https://marketplace.example/krusgraph-offer")
    sign_up(world, "ann@alpha.example")
    start_trial(world)
    ends = billing._parse(world.store.get(billing.PARTITION, TID)[0]["trial_ends"])
    assert ends - T0 == 90 * DAY                                      # SU1's 90 days from first use
    world.clock.t = ends - 8 * DAY
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == 1
    world.clock.t = ends - 7 * DAY
    onboarding.sweep(world.store, world.clock)
    onboarding.sweep(world.store, world.clock)
    soon = [m for m in world.sender.sent if m.subject.startswith("Your Krusgraph trial ends on")]
    assert len(soon) == 1 and billing.date_words(billing._iso(ends)) in soon[0].subject
    assert "https://marketplace.example/krusgraph-offer" in soon[0].text
    world.clock.t = ends + 60
    onboarding.sweep(world.store, world.clock)
    world.clock.t = ends + DAY
    onboarding.sweep(world.store, world.clock)
    ended = [m for m in world.sender.sent if m.subject == "Your Krusgraph trial has ended"]
    assert len(ended) == 1 and "https://marketplace.example/krusgraph-offer" in ended[0].text


def test_the_ended_mail_without_an_offer_link_says_to_reply_and_none_long_after_the_end(world):
    sign_up(world, "ann@alpha.example")
    start_trial(world)
    ends = billing._parse(world.store.get(billing.PARTITION, TID)[0]["trial_ends"])
    world.clock.t = ends + (onboarding.ENDED_WITHIN + 1) * DAY
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == 1
    world.clock.t = ends + DAY
    onboarding.sweep(world.store, world.clock)
    ended = world.sender.sent[-1]
    assert ended.subject == "Your Krusgraph trial has ended" and "reply to this e-mail" in ended.text
    assert "marketplace" not in ended.text.lower() and "/pricing" not in ended.text


def test_no_trial_reminders_for_a_subscribed_or_exempt_tenant_or_with_the_trial_off(world, monkeypatch):
    sign_up(world, "ann@alpha.example")
    start_trial(world)
    ends = billing._parse(world.store.get(billing.PARTITION, TID)[0]["trial_ends"])
    world.clock.t = ends - DAY
    monkeypatch.setattr(billing, "_subscribed", lambda tid: True)
    onboarding.sweep(world.store, world.clock)
    monkeypatch.undo()
    for k, v in {**ENV, "KRUSGRAPH_SIGNUP": "1", "KRUSGRAPH_MAIL": "1"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(onboarding, "_background", lambda fn: fn())
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "0")
    onboarding.sweep(world.store, world.clock)
    assert len(world.sender.sent) == 1


def test_the_billing_sweep_runs_the_onboarding_sweep(world, monkeypatch):
    ran = []
    monkeypatch.setattr(onboarding, "sweep", lambda *a, **k: ran.append(1))
    monkeypatch.setattr(billing.trials(), "sweep", lambda: ran.append(2))
    billing.sweep_once()
    assert sorted(ran) == [1, 2]
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "0")
    ran.clear()
    billing.sweep_once()
    assert ran == [1]


# ------------------------------------------------------------------ auto-allow ------------------------------------------

def test_the_auto_allow_switch(world, monkeypatch):
    sign_up(world, "ann@alpha.example")
    assert tenant_access.workload_answered(TID) is False                         # off by default
    monkeypatch.setenv("KRUSGRAPH_SIGNUP_AUTO_ALLOW", "1")
    onboarding.forget_allowed()
    assert tenant_access.workload_answered(TID) is True
    assert tenant_access.workload_answered(TID2) is False                        # no signup
    assert tenant_access.workload_answered("not-a-tenant") is False
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "0")
    assert tenant_access.workload_answered(TID) is False                         # needs the signup switch too


def test_auto_allow_in_the_workload_validator_next_to_the_static_list(world, monkeypatch):
    from fabric_backend import entra, workload_api
    seen = {}

    class V(entra.Validator):
        def __init__(self, cfg, jwks_client=None, subscribed=None):
            seen["subscribed"] = subscribed
    monkeypatch.setattr(entra, "Validator", V)
    cfg = SimpleNamespace(client_id="wl", allowed_tenants={TID2})
    workload_api.routes(cfg, obo=object())
    assert seen["subscribed"] is tenant_access.workload_answered
    sign_up(world, "ann@alpha.example")
    v = entra.Validator.__new__(entra.Validator)
    v.cfg, v._subscribed = cfg, tenant_access.workload_answered
    assert v.subscribed(TID) is False
    monkeypatch.setenv("KRUSGRAPH_SIGNUP_AUTO_ALLOW", "1")
    onboarding.forget_allowed()
    assert v.subscribed(TID) is True


def test_auto_allow_fails_closed_when_the_store_cannot_be_read(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP_AUTO_ALLOW", "1")

    class Broken(mp.MemoryStore):
        def get(self, pk, rk):
            raise mp.MarketplaceError("HTTP 503", 503)
    assert onboarding.signup_allowed(TID, store=Broken()) is False


def test_the_signup_event_says_to_publish_to_the_tenant_in_fabric(world):
    sign_up(world, "ann@alpha.example")
    [event] = [e for e in world.events if e["event"] == "signup"]
    assert "publish to this tenant in Fabric" in event["next"] and TID in event["next"]
    assert "Selected tenants" in event["next"] and "20" in event["next"]


# ------------------------------------------------------------------ the admin route --------------------------------------

@pytest.fixture
def admin(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    with TestClient(server.build_app()) as c:
        yield c


def test_the_admin_route_needs_the_operator_token(world, monkeypatch, admin):
    sign_up(world, "ann@alpha.example")
    assert admin.get("/admin/onboarding").status_code == 401
    assert admin.get("/admin/onboarding", headers={"authorization": "Bearer wrong"}).status_code == 401
    assert admin.post("/admin/onboarding", json={"action": "published", "tenant": TID}).status_code == 401
    assert admin.post("/admin/onboarding", json={"action": "delete", "email": "ann@alpha.example"},
                      headers={"authorization": "Bearer " + TOKEN[:-1] + "X"}).status_code == 401
    assert not (onboarding.tenant_row(world.store, TID) or {}).get("published_at")
    assert len(world.store.query(signup.PARTITION)) == 1
    monkeypatch.delenv("KRUSGRAPH_METRICS_TOKEN")
    assert admin.get("/admin/onboarding", headers={"authorization": f"Bearer {TOKEN}"}).status_code == 404


def test_the_admin_route_marks_published_and_lists_without_addresses(world, admin):
    sign_up(world, "ann.berg@alpha.example")
    auth = {"authorization": f"Bearer {TOKEN}"}
    r = admin.post("/admin/onboarding", json={"action": "published", "tenant": TID}, headers=auth)
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["published_at"]
    assert list(r.json()["mail"].values()) == ["accepted"]
    assert world.sender.sent[-1].subject == "Krusgraph is now available in Fabric for your organisation"
    again = admin.post("/admin/onboarding", json={"action": "published", "tenant": TID}, headers=auth)
    assert list(again.json()["mail"].values()) == ["duplicate"] and len(world.sender.sent) == 2
    listing = admin.get("/admin/onboarding", headers=auth)
    assert listing.status_code == 200 and "ann.berg" not in listing.text and "@" not in listing.text
    [org] = listing.json()["tenants"]
    assert org["tenant"] == TID and org["domain"] == "alpha.example" and org["people"] == 1
    assert org["mail"] == {"welcome:accepted": 1, "fabric_available:accepted": 1}
    assert admin.post("/admin/onboarding", json={"action": "published", "tenant": TID2}, headers=auth).status_code == 400
    assert admin.post("/admin/onboarding", json={"action": "nope"}, headers=auth).status_code == 400
    assert admin.post("/admin/onboarding", content=b"[", headers=auth).status_code == 400
    off = admin.post("/admin/onboarding", json={"action": "unpublished", "tenant": TID}, headers=auth)
    assert off.json()["published_at"] == ""


# ------------------------------------------------------------------ deletion on request --------------------------------

def test_deletion_removes_the_signup_the_outbox_and_the_tokens_of_that_person_only(world, admin):
    ann = sign_up(world, "ann@alpha.example")
    bo = sign_up(world, "bo@alpha.example")
    onboarding.mark_published(world.store, TID, clock=world.clock)
    ann_token = token_in(world.sender.sent[0].text, "/onboard")
    r = admin.post("/admin/onboarding", json={"action": "delete", "email": " Ann@Alpha.example "},
                   headers={"authorization": f"Bearer {TOKEN}"})
    assert r.json() == {"ok": True, "signup": 1, "outbox": 2, "tokens": 2}
    assert world.store.get(signup.PARTITION, ann["RowKey"])[0] is None
    assert not [x for x in world.store.query(mail.PARTITION) if x["signup"] == ann["RowKey"]]
    assert not [x for x in world.store.query(onboarding.TOKEN_PARTITION) if x["signup"] == ann["RowKey"]]
    assert onboarding.page_html(world.store, ann_token, world.clock) is None
    assert world.store.get(signup.PARTITION, bo["RowKey"])[0] is not None          # a colleague is untouched
    assert len([x for x in world.store.query(mail.PARTITION) if x["signup"] == bo["RowKey"]]) == 2
    assert onboarding.tenant_row(world.store, TID) is not None                    # the organisation row has no address
    assert "ann" not in json.dumps(list(world.store.rows.values()), default=str)


def test_the_table_store_deletes_with_if_match_star():
    calls = []

    def http(method, url, **kw):
        calls.append((method, url, kw["headers"].get("If-Match")))
        return SimpleNamespace(status_code=204 if len(calls) == 1 else 404, headers={})
    t = mp.TableStore("https://acct.table.core.windows.net/entitlements", http=http, token=lambda: "x")
    assert t.delete("signup", "a.b") is True and t.delete("signup", "a.b") is False
    assert calls[0] == ("DELETE", "https://acct.table.core.windows.net/entitlements(PartitionKey='signup',RowKey='a.b')", "*")


# ------------------------------------------------------------------ the texts -------------------------------------------

BANNED = ("one-click", "one click", "seamless", "the only", "integrated with", "proven", "partner", "certified",
          "endorsed", "in minutes", "instantly", "quick", "fast", "save", "saving", "guarantee", "€", "$", "sek",
          "price", "per month", "cheaper", "better than", "best", "magic", "effortless", "revolutionary")


@pytest.mark.parametrize("step", list(mail_texts.STEPS))
def test_every_text_is_plain_has_the_company_line_and_privacy_and_no_ruled_out_words(step):
    values = mail_texts.sample_values() | {"offer_url": "https://marketplace.example/offer"}
    m = mail_texts.render(step, values)
    low = (m.subject + "\n" + m.text).lower()
    for word in BANNED:
        assert not re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", low), (step, word)
    assert "Kruse Consulting AB · Org. no. 559174-8719 · Svartmangatan 4 D, 753 12 Uppsala" in m.text
    assert "https://krusgraph.com/privacy" in m.text and 'href="https://krusgraph.com/privacy"' in m.html
    assert ("Stop these reminders: https://krusgraph.com/unsubscribe/" in m.text) == mail_texts.STEPS[step][1]
    assert len(m.text.split("\n--\n")[0].split()) < 170                # short
    assert "<img" not in m.html and "<script" not in m.html


def test_the_preview_is_named_where_a_product_is_described():
    for step in ("welcome", "fabric_available", "consent_reminder"):
        assert "preview" in mail_texts.render(step, mail_texts.sample_values()).text


def test_the_texts_are_in_the_one_template_module():
    import pathlib
    root = pathlib.Path(mail.__file__).parent
    for name in ("mail.py", "onboarding.py", "signup.py"):
        src = (root / name).read_text(encoding="utf-8")
        assert "Your Krusgraph trial" not in src and "Hello," not in src, name


# ------------------------------------------------------------------ axe-core on the new pages --------------------------

def test_the_onboarding_and_unsubscribe_pages_have_no_axe_violation(axe, monkeypatch):
    import socket
    import threading
    uvicorn = pytest.importorskip("uvicorn")
    import test_a11y1_axe as a11y
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    store = mp.MemoryStore()
    mp.set_store(mp.Subscriptions(store))
    try:
        clock = time.time
        store.put({"PartitionKey": signup.PARTITION, "RowKey": f"{TID}.0123456789abcdef", "email": "ann@alpha.example",
                   "domain": "alpha.example", "tenant": TID, "signed_up_at": billing._iso(clock())}, "")
        store.put({"PartitionKey": signup.TENANT_PARTITION, "RowKey": TID, "first_signup_at": billing._iso(clock()),
                   "consented_at": billing._iso(clock())}, "")
        token, _ = onboarding.new_token(store, "onboard", TID, f"{TID}.0123456789abcdef")
        unsub, _ = onboarding.new_token(store, "unsubscribe", TID, f"{TID}.0123456789abcdef")
        app = server.build_app()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
        t = threading.Thread(target=srv.run, daemon=True)
        t.start()
        for _ in range(200):
            if srv.started:
                break
            time.sleep(0.05)
        try:
            paths = [f"/onboard/{token}", f"/unsubscribe/{unsub}", "/onboard/" + "z" * 43]
            report = a11y._run("a11y1_site_axe.js", f"http://127.0.0.1:{port}", json.dumps(paths), str(axe), timeout=900)
        finally:
            srv.should_exit = True
            t.join(timeout=10)
    finally:
        mp.set_store(None)
    assert report["errors"] == [], report["errors"][:10]
    assert report["runs"] == 4 * 3
    assert report["violations"] == [], a11y._summary(report["violations"], "page")
