"""SU1 (14 December 2026): the website's signup for a 90-day free trial (fabric_backend/signup.py, billing.py).

Consumer domains refused, Microsoft Entra discovery that fails, the limit per network and per domain, the honeypot, the
stored row (no IP address), the masked founder event, the 90 days from the organisation's first use, and the switch off
= nothing changes, byte for byte. Invented domains (alpha.example and the like), a mocked discovery call, an in-memory
store and a fake clock; nothing calls Entra or Azure."""
import json
import re
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from fabric_backend import billing, limits, marketplace as mp, pages, server, signup
from test_a11y1_axe import axe  # noqa: F401 — the pinned axe-core fixture (installed with npm ci when missing)

TID = "a1a1a1a1-0000-4000-8000-000000000001"           # invented tenant ids
TID2 = "b2b2b2b2-0000-4000-8000-000000000002"
PUB = "c3c3c3c3-0000-4000-8000-000000000003"
T0 = 1_797_000_000.0                                   # a fixed time in December 2026
DAY = 86400
SIGNUP_PAGES = ["/", "/start", "/docs/build-from-a-plan/measure-killer-and-krusgraph",
                "/docs/get-started/copilot-studio-joule-and-krusgraph",
                "/docs/concepts/business-process-solutions-and-krusgraph"]
BPS = "/docs/concepts/business-process-solutions-and-krusgraph"
REAL_EMIT = billing._default_emit
ENV = {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
       "ENTRA_CLIENT_ID": "cid-123"}


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class Answer:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def entra(tenants: dict):
    """A stand-in for the OpenID discovery call: domain -> tenant id; other domains answer 400 as Entra does."""
    asked = []

    def get(url):
        asked.append(url)
        domain = re.match(r"https://login\.microsoftonline\.com/([^/]+)/v2\.0/\.well-known/openid-configuration$", url).group(1)
        if domain in tenants:
            return Answer(200, {"issuer": f"https://login.microsoftonline.com/{tenants[domain]}/v2.0"})
        return Answer(400, {"error": "invalid_tenant"})
    get.asked = asked
    return get


@pytest.fixture
def world(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", PUB)
    monkeypatch.delenv("KRUSGRAPH_SIGNUP_TRIAL_DAYS", raising=False)
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    monkeypatch.delenv("KRUSGRAPH_TRIAL_EXEMPT_TENANTS", raising=False)
    store = mp.MemoryStore()
    clock, events = Clock(), []
    trials = billing.Trials(store, clock=clock, emit=events.append, salt="test-salt-not-secret")
    mp.set_store(mp.Subscriptions(store))
    billing.set_trials(trials)
    signup.set_limiter(None)
    get = entra({"alpha.example": TID, "beta.example": TID2})
    monkeypatch.setattr(signup, "_http_get", get)
    monkeypatch.setattr(billing, "_default_emit", events.append)
    yield SimpleNamespace(store=store, clock=clock, events=events, trials=trials, get=get)
    mp.set_store(None)
    billing.set_trials(None)
    signup.set_limiter(None)


def post(world, email, ip="192.0.2.10", **extra):
    form = {"email": email, "consent": "yes", "source": "home", **extra}
    return signup.handle(form, ip, rows=world.store, clock=world.clock)


def rows(world, pk):
    return world.store.query(pk)


# ------------------------------------------------------------------ the address ---------------------------------------

@pytest.mark.parametrize("email", ["ann@gmail.com", "ann@googlemail.com", "ann@outlook.com", "ann@hotmail.se",
                                   "ann@hotmail.co.uk", "ann@live.com", "ann@yahoo.co.uk", "ann@icloud.com", "ann@proton.me",
                                   "ann@protonmail.com", "ann@gmx.de", "ann@web.de", "ANN@GMAIL.COM "])
def test_consumer_domains_are_refused_in_plain_words(world, email):
    out = post(world, email)
    assert out["ok"] is False and out["code"] == "consumer"
    assert "work address" in out["words"]
    assert world.get.asked == [] and rows(world, signup.PARTITION) == [] and world.events == []


def test_a_company_domain_that_shares_a_first_label_with_a_provider_is_not_refused():
    assert not signup.consumer("live.alpha.example") and not signup.consumer("outlook-consulting.example")
    assert signup.consumer("gmx.ch") and signup.consumer("yahoo.com")


@pytest.mark.parametrize("email", ["", "ann", "ann@", "@alpha.example", "ann@@alpha.example", "a b@alpha.example",
                                   "ann@alpha", "ann@-alpha.example", "ann@alpha.example/../x", "ann@alpha..example",
                                   "x" * 65 + "@alpha.example"])
def test_what_is_not_one_plain_address_is_refused_before_entra_is_asked(world, email):
    out = post(world, email)
    assert out["ok"] is False and out["code"] == "invalid" and world.get.asked == []


def test_the_address_is_normalised_and_the_domain_taken():
    assert signup.normalise("  Ann.Berg@Alpha.Example ") == ("ann.berg@alpha.example", "alpha.example")
    assert signup.normalise("ann@bücher.example")[1] == "xn--bcher-kva.example"


def test_without_the_consent_box_nothing_is_stored(world):
    out = signup.handle({"email": "ann@alpha.example", "source": "home"}, "192.0.2.10", rows=world.store, clock=world.clock)
    assert out["ok"] is False and out["code"] == "consent" and rows(world, signup.PARTITION) == []


# ------------------------------------------------------------------ Microsoft Entra discovery --------------------------

def test_a_domain_without_an_entra_organisation_is_told_so_plainly(world):
    out = post(world, "ann@gamma.example")
    assert out["ok"] is False and out["code"] == "not_found"
    assert "not find an organisation for gamma.example in Microsoft Entra" in out["words"]
    assert world.get.asked == ["https://login.microsoftonline.com/gamma.example/v2.0/.well-known/openid-configuration"]
    assert rows(world, signup.PARTITION) == [] and world.events == []


@pytest.mark.parametrize("answer", [Answer(200, {"issuer": "https://sts.windows.net/not-a-guid/"}), Answer(200, ValueError("x")),
                                    Answer(200, {"issuer": "https://login.microsoftonline.com/" + mp.MSA_TENANT + "/v2.0"}),
                                    Answer(500, {})])
def test_an_answer_without_an_organisation_tenant_id_is_not_found_or_personal(world, monkeypatch, answer):
    monkeypatch.setattr(signup, "_http_get", lambda url: answer)
    out = post(world, "ann@alpha.example")
    assert out["ok"] is False and out["code"] in ("not_found", "consumer")
    assert rows(world, signup.PARTITION) == []


def test_a_discovery_timeout_saves_nothing_and_says_try_again(world, monkeypatch):
    def boom(url):
        raise TimeoutError("slow")
    monkeypatch.setattr(signup, "_http_get", boom)
    out = post(world, "ann@alpha.example")
    assert out == {"ok": False, "code": "discovery_failed", "status": 503, "value": "ann@alpha.example", "source": "home",
                   "words": out["words"]}
    assert "could not reach Microsoft Entra" in out["words"] and rows(world, signup.PARTITION) == []


def test_the_discovery_call_has_a_short_timeout_and_no_redirects(monkeypatch):
    seen = {}

    class Requests:
        @staticmethod
        def get(url, **kw):
            seen.update(kw, url=url)
            return Answer(200, {"issuer": f"https://login.microsoftonline.com/{TID}/v2.0"})
    import sys
    monkeypatch.setitem(sys.modules, "requests", Requests)
    assert signup.tenant_of("alpha.example") == TID
    assert seen["allow_redirects"] is False and max(seen["timeout"]) <= 5


# ------------------------------------------------------------------ the limits -----------------------------------------

def test_the_limit_per_network(world, monkeypatch):
    signup.set_limiter(limits.Limiter(limits.parse("2/hour"), limits.parse("100/day"), clock=world.clock))
    assert post(world, "a@alpha.example")["ok"] and post(world, "b@alpha.example")["ok"]
    third = post(world, "c@beta.example")
    assert third["ok"] is False and third["code"] == "rate_limited" and third["status"] == 429
    assert "try again in" in third["words"]
    assert post(world, "c@beta.example", ip="198.51.100.7")["ok"]          # another network is not held back


def test_the_limit_per_domain(world):
    signup.set_limiter(limits.Limiter(limits.parse("100/hour"), limits.parse("2/day"), clock=world.clock))
    assert post(world, "a@alpha.example", ip="192.0.2.1")["ok"] and post(world, "b@alpha.example", ip="192.0.2.2")["ok"]
    out = post(world, "c@alpha.example", ip="192.0.2.3")
    assert out["ok"] is False and out["code"] == "rate_limited"
    assert post(world, "c@beta.example", ip="192.0.2.3")["ok"]


def test_the_defaults_parse():
    assert limits.parse(signup.DEFAULT_RATE_IP) and limits.parse(signup.DEFAULT_RATE_DOMAIN)


# ------------------------------------------------------------------ the honeypot ---------------------------------------

def test_a_filled_honeypot_gets_the_thank_you_page_and_nothing_else(world):
    out = post(world, "ann@alpha.example", website="https://spam.example")
    assert out["ok"] is True and out.get("honeypot") is True
    assert world.get.asked == [] and world.store.rows == {} and world.events == []
    assert "Thank you" in signup.response_body(out)


# ------------------------------------------------------------------ the row and the event ------------------------------

def test_one_row_per_signup_with_what_the_founder_needs_and_no_ip_address(world):
    out = post(world, " Ann.Berg@Alpha.example", ip="203.0.113.77", source="docs-joule")
    assert out == {"ok": True, "domain": "alpha.example", "tid": TID, "new": True}
    [row] = rows(world, signup.PARTITION)
    assert {k: v for k, v in row.items() if not k.startswith("_")} == {
        "PartitionKey": "signup", "RowKey": signup.row_key(TID, "ann.berg@alpha.example"), "email": "ann.berg@alpha.example",
        "domain": "alpha.example", "tenant": TID, "source": "docs-joule", "consent_version": signup.CONSENT_VERSION,
        "signed_up_at": billing._iso(T0)}
    assert "203.0.113" not in json.dumps(list(world.store.rows.values()), default=str)
    [org] = rows(world, signup.TENANT_PARTITION)
    assert org["RowKey"] == TID and "email" not in org and "@" not in json.dumps(org)


def test_a_second_signup_with_the_same_address_keeps_one_row_and_a_colleague_gets_their_own(world):
    post(world, "ann@alpha.example")
    world.clock.t += 60
    assert post(world, "ann@alpha.example")["new"] is False
    post(world, "bo@alpha.example")
    assert len(rows(world, signup.PARTITION)) == 2 and len(rows(world, signup.TENANT_PARTITION)) == 1


def test_an_unknown_source_is_kept_as_unknown(world):
    post(world, "ann@alpha.example", source="<script>")
    assert rows(world, signup.PARTITION)[0]["source"] == "unknown"


def test_the_founder_event_masks_the_address_and_the_log_never_holds_it(world, caplog, capsys):
    post(world, "ann.berg@alpha.example", source="start")
    [event] = world.events
    assert event == {"event": "signup", "tenant": TID, "domain": "alpha.example", "source": "start",
                     "email": "a…@alpha.example", "new": True, "next": signup.NEXT_STEP.format(tid=TID)}   # SU2: next
    everything = json.dumps(world.events, ensure_ascii=False) + caplog.text + capsys.readouterr().out
    assert "ann.berg" not in everything
    card = json.dumps(billing.founder_card(event), ensure_ascii=False)
    assert "signed up" in card and "ann.berg" not in card


def test_the_default_channel_writes_one_masked_line(world, monkeypatch, capsys):
    monkeypatch.setattr(billing, "_default_emit", REAL_EMIT)
    monkeypatch.delenv("KRUSGRAPH_FOUNDER_WEBHOOK_URL", raising=False)
    post(world, "ann.berg@alpha.example")
    [line] = [x for x in capsys.readouterr().out.splitlines() if '"event":"signup"' in x]
    assert json.loads(line) == {"krusgraph": "billing", "event": "signup", "tenant": TID, "domain": "alpha.example",
                                "source": "home", "email": "a…@alpha.example", "new": True,
                                "next": signup.NEXT_STEP.format(tid=TID)}                       # SU2: the founder's step
    assert "ann.berg" not in line


def test_a_store_that_cannot_be_written_says_so_and_sends_no_event(world):
    class Broken(mp.MemoryStore):
        def put(self, row, etag=""):
            raise mp.MarketplaceError("the table answered HTTP 503", 503)
    out = signup.handle({"email": "ann@alpha.example", "consent": "yes"}, "192.0.2.10", rows=Broken(), clock=world.clock)
    assert out["ok"] is False and out["code"] == "store" and world.events == []


# ------------------------------------------------------------------ the trial: 90 days from first use -----------------

def test_a_signed_up_organisation_gets_90_days_from_its_first_use_not_from_the_signup(world):
    post(world, "ann@alpha.example")
    world.clock.t += 20 * DAY                                         # the admin's steps take 20 days
    d = billing.decide(TID, None, write=True, product="mcp")
    row = world.store.get(billing.PARTITION, TID)[0]
    assert row["first_seen"] == billing._iso(world.clock.t)
    assert row["trial_ends"] == billing._iso(world.clock.t + 90 * DAY) and row["trial_days"] == "90"
    assert d["state"] == "trial" and d["days_left"] == 90
    started = [e for e in world.events if e["event"] == "trial_started"]
    assert started and started[0]["trial_ends"] == row["trial_ends"]
    world.clock.t += 89 * DAY
    near = billing.decide(TID, None, write=True, product="mcp")
    assert near["allowed"] and "90-day" in near["notice"]
    world.clock.t += 2 * DAY
    ended = billing.decide(TID, None, write=True, product="mcp")
    assert not ended["allowed"] and "90-day" in ended["refusal"]["error"]


def test_the_length_is_a_setting(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP_TRIAL_DAYS", "60")
    post(world, "ann@alpha.example")
    billing.decide(TID, None, write=False, product="workload")
    row = world.store.get(billing.PARTITION, TID)[0]
    assert billing._parse(row["trial_ends"]) - billing._parse(row["first_seen"]) == 60 * DAY


def test_an_organisation_in_its_trial_gets_its_end_moved_to_first_use_plus_90(world):
    billing.decide(TID, None, write=False, product="mcp")             # first use, no signup: 30 days
    first = world.store.get(billing.PARTITION, TID)[0]
    assert billing._parse(first["trial_ends"]) - billing._parse(first["first_seen"]) == 30 * DAY
    world.clock.t += 10 * DAY
    post(world, "ann@alpha.example")
    row = world.store.get(billing.PARTITION, TID)[0]
    assert row["first_seen"] == first["first_seen"]
    assert row["trial_ends"] == billing._iso(billing._parse(first["first_seen"]) + 90 * DAY) and row["trial_days"] == "90"
    assert billing.decide(TID, None, write=True, product="mcp")["days_left"] == 80


def test_an_ended_trial_is_not_reopened_by_a_signup(world):
    billing.decide(TID, None, write=False, product="mcp")
    world.clock.t += 31 * DAY
    before = world.store.get(billing.PARTITION, TID)[0]
    post(world, "ann@alpha.example")
    after = world.store.get(billing.PARTITION, TID)[0]
    assert after["trial_ends"] == before["trial_ends"] and "trial_days" not in after


def test_exempt_and_subscribed_organisations_are_unchanged(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_TRIAL_EXEMPT_TENANTS", TID)
    post(world, "ann@alpha.example")
    assert billing.decide(TID, None, write=True, product="mcp")["state"] == "exempt"
    assert world.store.get(billing.PARTITION, TID)[0] is None
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    billing.decide(TID2, None, write=False, product="mcp")
    before = world.store.get(billing.PARTITION, TID2)[0]
    mp.store().record(TID2, "d4d4d4d4-0000-4000-8000-000000000004", {"status": "Subscribed", "plan": "p"})
    post(world, "bo@beta.example")
    assert world.store.get(billing.PARTITION, TID2)[0] == before


def test_with_the_signup_switch_off_a_signup_row_does_not_change_the_trial(world, monkeypatch):
    post(world, "ann@alpha.example")
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "0")
    billing.decide(TID, None, write=False, product="mcp")
    row = world.store.get(billing.PARTITION, TID)[0]
    assert billing._parse(row["trial_ends"]) - billing._parse(row["first_seen"]) == 30 * DAY and "trial_days" not in row


# ------------------------------------------------------------------ the pages ------------------------------------------

@pytest.fixture
def client(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KRUSGRAPH_SIGNUP", raising=False)
    with TestClient(server.build_app()) as c:
        yield c


@pytest.mark.parametrize("path", SIGNUP_PAGES)
def test_the_form_is_on_each_page_once_with_consent_linking_privacy(client, monkeypatch, path):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    text = client.get(path).text
    assert text.count('id="trial-signup"') == 1 and text.count('action="/signup"') == 1
    form = text[text.index('id="trial-signup"'):text.index("</form>")]
    assert '<a href="/privacy">privacy notice</a>' in form and 'name="website"' in form and 'type="email"' in form
    assert "<script" not in form and "90-day free trial for your organisation" in form
    assert f'value="{next(k for k, p in signup.SOURCES.items() if p == path)}"' in form


def test_on_the_bps_page_the_form_takes_the_place_of_the_offer_box(client, monkeypatch):
    off = client.get(BPS).text
    assert off.count('<aside class="bps-offer" id="bps-offer"') == 1 and "trial-signup" not in off
    assert "mailto:hello@krusgraph.test" in off[off.index('id="bps-offer"'):off.index("</aside>", off.index('id="bps-offer"'))]
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    on = client.get(BPS).text
    assert 'class="bps-offer"' not in on and on.count('id="trial-signup"') == 1
    assert 'name="source" value="bps"' in on
    # the form stands where the box stood: between the page's opening and "Krusgraph comes in two forms"
    assert on.index("want to go further?") < on.index('id="trial-signup"') < on.index("Krusgraph comes in two forms")
    before, after = off[:off.index('<aside class="bps-offer"')], off[off.index("</aside>", off.index('id="bps-offer"')) + 8:]
    assert on.startswith(before[:before.index("<main")]) and after[-2000:] in on


def test_the_anchors_the_form_is_placed_by_are_on_the_pages():
    for path, anchor in signup.PAGE_ANCHORS.items():
        assert anchor in pages._read(pages.PAGES[path][0]), path


def test_the_form_is_not_listed_under_on_this_page(client, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    text = client.get(SIGNUP_PAGES[2]).text
    otp = text[text.index('class="docs-otp"'):]
    assert "trial-signup" not in otp[:otp.index("</aside>")]


def test_the_wording_has_no_ruled_out_claims_and_no_price(client, monkeypatch, world):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    main = lambda t: t[t.index("<main"):t.index("</main>")]  # noqa: E731 — the page's own words, not the site's footer
    texts = [signup.form_html("home"), main(signup.thanks_page("alpha.example")), main(signup.form_page("x"))]
    low = " ".join(re.sub(r"<[^>]+>", " ", t) for t in texts).lower()
    for word in ("one-click", "one click", "seamless", "in minutes", "instantly", "the only", "integrated with", "works with",
                 "proven", "partner", "certified", "endorsed", "€", "$", "sek", "price", "per month", "guarantee"):
        assert word not in low, word
    assert "we will contact you" in low and "privacy" in low


def test_post_shows_the_thank_you_page_with_what_happens_next(client, monkeypatch, world):
    monkeypatch.setenv("KRUSGRAPH_SIGNUP", "1")
    r = client.post("/signup", data={"email": "ann@alpha.example", "consent": "yes", "source": "start"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert "noindex" in r.text and 'href="/start"' in r.text and 'href="/pilot/fabric"' in r.text
    assert "We will contact you" in r.text and "first use" in r.text
    assert "set-cookie" not in r.headers
    bad = client.post("/signup", data={"email": "ann@gmail.com", "consent": "yes"})
    assert bad.status_code == 400 and "work address" in bad.text and 'value="ann@gmail.com"' in bad.text
    assert client.post("/signup", content=b"email=" + b"a" * 5000,
                       headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 413


# ------------------------------------------------------------------ the switch off: nothing changes --------------------

def test_with_the_switch_off_every_page_is_byte_for_byte_what_it_was(client, monkeypatch):
    from fabric_backend.discovery import sitemap_paths
    paths = sitemap_paths() + ["/docs.md", "/start.md", "/llms.txt", "/llms-full.txt", "/sitemap.xml", "/robots.txt"]
    off = {p: client.get(p).content for p in paths}
    # the same pages with the signup hooks taken out of the code path altogether
    monkeypatch.setattr(signup, "inject_page", lambda path, body: body)
    monkeypatch.setattr(signup, "inject_docs", lambda path, body: body)
    without = {p: client.get(p).content for p in paths}
    assert off == without
    assert not any(b"/signup" in v or b"trial-signup" in v for v in off.values())
    assert BPS in paths and off[BPS].count(b'<aside class="bps-offer" id="bps-offer"') == 1   # the e-mail box stays


def test_with_the_switch_off_signup_is_the_sites_own_404(client):
    for method in ("GET", "POST"):
        r = client.request(method, "/signup", headers={"accept": "text/html"})
        unknown = client.request(method, "/signup-su1-no-such-page", headers={"accept": "text/html"})
        assert r.status_code == unknown.status_code == 404
        assert r.text == unknown.text.replace("/signup-su1-no-such-page", "/signup")
    assert client.post("/signup", data={"email": "ann@alpha.example", "consent": "yes"}).status_code == 404


def test_with_the_switch_off_nothing_is_written_and_the_trial_is_30_days(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_SIGNUP", raising=False)
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    store = mp.MemoryStore()
    clock = Clock()
    billing.set_trials(billing.Trials(store, clock=clock, emit=lambda e: None, salt="s"))
    try:
        billing.decide(TID, None, write=False, product="mcp")
    finally:
        billing.set_trials(None)
    row = store.get(billing.PARTITION, TID)[0]
    assert set(row) - {"_etag"} == {"PartitionKey", "RowKey", "first_seen", "trial_ends", "first_product", "users",
                                    "notice_sent", "cap_warned"}
    assert billing._parse(row["trial_ends"]) - billing._parse(row["first_seen"]) == 30 * DAY
    assert [k for k in store.rows if k[0].startswith("signup")] == []


# ------------------------------------------------------------------ axe-core with the switch on -----------------------
# tests/test_a11y1_axe.py runs every page with the switch off (the default); this runs the pages that carry the form,
# and the form page itself, with it on: 375 and 1280 px, light and dark, any violation fails.

def test_the_pages_with_the_form_have_no_axe_violation(axe):
    import os
    import socket
    import subprocess
    import sys
    import time
    import urllib.request
    import test_a11y1_axe as a11y
    axe_js = axe
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | ENV | {"ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                              "KRUSGRAPH_SIGNUP": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)],
                            env=env, cwd=a11y.ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    paths = SIGNUP_PAGES + [signup.PATH]
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        assert b'id="trial-signup"' in urllib.request.urlopen(base + "/").read()
        report = a11y._run("a11y1_site_axe.js", base, json.dumps(paths), str(axe_js), timeout=900)
    finally:
        proc.terminate(); proc.wait(timeout=10)
    assert report["errors"] == [], report["errors"][:10]
    assert report["runs"] == 4 * len(paths)
    assert report["violations"] == [], a11y._summary(report["violations"], "page")
