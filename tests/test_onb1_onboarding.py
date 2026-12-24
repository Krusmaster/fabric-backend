"""Round ONB1 (18 December 2026): onboarding a new organisation.

1. /start opens with "Three steps for your organisation" (start_guide.org_steps_html): the IT admin approves once (the
   admin consent link from pages.consent_link(), the permissions from access.py, /it), an e-mail to that admin with
   Copy buttons (the site sends nothing), and sign in and run the first check, with the synthetic sample for people
   without Fabric data. The connector address and the client steps stay.
2. docs/ONBOARDING.md: the operator's turn-on order for self-serve trials, each step with what it does and its undo.
3. onboarding_funnel.py behind KRUSGRAPH_ONBOARDING_FUNNEL (off): per tenant id, the day of the first sign-in seen,
   the first successful tool call and the first validate_plan, on the admin page /app/admin/tenants for admins only.
   With the switch off nothing is read or written and the page and its API are as before.

Invented tenant and object ids, an in-memory store; nothing calls Entra, Fabric or Azure."""
from __future__ import annotations
import codecs as _codecs

from tests.changelog_text import changelog_text
import html as _html
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import access, marketplace as mp, onboarding_funnel as onb, pages, server, start_guide as sg
from fabric_backend import tenant_access as ta, tenant_admin

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
T1 = "f1f1f1f1-0000-4000-8000-0000000000f1"        # invented tenant ids
T2 = "f2f2f2f2-0000-4000-8000-0000000000f2"
DAY0 = 1765000000.0                                  # a fixed clock (December 2025)
BANNED = ("minutes", "instant", "fast", "proven", "seamless", "one-click", "one click", "the only", "partner",
          "certified", "generally available", "stores nothing", "nothing stored", "verified by microsoft", "saving",
          "saves", "cheaper", "cost", "speed", "quick")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    with TestClient(server.build_app()) as c:
        yield c


def _org(html: str) -> str:
    return html[html.index('<section class="wrap onb" id="organisation"'):html.index('id="guide"')]


def _step(html: str, sid: str) -> str:
    org = _org(html)
    return org[org.index(f'id="{sid}"'):]


# ------------------------------------------------------------------ 1. /start ------------------------------------------

def test_start_opens_with_three_steps_for_an_organisation_in_order(client):
    html = client.get("/start").text
    org = _org(html)
    assert html.index('id="organisation"') < html.index('id="guide"') < html.index('id="it-admin"')
    assert '<h2 id="onb-h">Three steps for your organisation</h2>' in org
    heads = re.findall(r'<h3 class="onb-step-h" id="([a-z-]+)-h"><span class="visually-hidden">Step (\d): </span>([^<]+)</h3>', org)
    assert heads == [("approve", "1", "Your IT admin approves Krusgraph once"),
                     ("it-email", "2", "Send your IT admin this e-mail"),
                     ("first-check", "3", "Sign in and run the first check")]
    assert org.count('<ol class="onb-steps">') == 1 and org.count('class="onb-step"') == 3
    for n in "123":                                                    # the number is decoration; the heading says it
        assert f'<span class="step-n coral" aria-hidden="true">{n}</span>' in org
    for sid in ("approve", "it-email", "first-check", "consent-url", "it-mail-subject", "it-mail-body"):
        assert html.count(f'id="{sid}"') == 1, sid                    # no id twice on the page


def test_step_1_has_the_consent_link_the_permissions_from_the_code_and_the_it_page(client):
    html = client.get("/start").text
    one = _step(html, "approve").split('id="it-email"', 1)[0]
    link = pages.consent_link()
    assert link == ("https://login.microsoftonline.com/organizations/adminconsent?client_id=cid-123"
                    "&redirect_uri=https%3A%2F%2Fkrusgraph.test%2Fconsent%2Fdone")
    assert f'<a class="btn primary" id="consent-link" href="{_html.escape(link, quote=True)}">' in one
    assert f'data-copy-text="{_html.escape(link, quote=True)}">Copy the link</button>' in one
    listed = re.findall(r'<li><code>([^<]+)</code> <span class="muted">\(([^)]+)\)</span></li>', one)
    expected = [(g.scope, g.resource) for g in access.table_grants()]
    assert listed[:-1] == expected and listed[-1][0] == "offline_access"
    for href in ("/it", "/it#permissions", "/it#stored", "#it-admin"):
        assert f'href="{href}"' in one, href


def test_step_1_follows_the_opt_in_permission(client, monkeypatch):
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    one = _step(client.get("/start").text, "approve").split('id="it-email"', 1)[0]
    assert "<code>DataPipeline.Execute.All</code>" in one


def test_step_2_is_the_email_to_copy_in_english_and_the_site_sends_nothing(client):
    html = client.get("/start").text
    two = _step(html, "it-email").split('id="first-check"', 1)[0]
    subject, body = sg.it_email()
    assert f'data-copy-text="{_html.escape(subject, quote=True)}">Copy the subject</button>' in two
    copied = _html.unescape(re.search(r'data-copy-text="([^"]+)">Copy the message</button>', two, re.S).group(1))
    assert copied == body and pages.consent_link() in body and "https://krusgraph.test/it" in body
    assert "This site never sends e-mail" in two and "mailto:" not in two and "<form" not in two
    assert body.startswith("Hi [IT admin's name],") and body.rstrip().endswith("[your name]")
    # the IT box no longer repeats the e-mail; it links to step 2
    it = html.split('id="it-admin"', 1)[1].split("</details>", 1)[0]
    assert 'href="#it-email"' in it and "Copy the message" not in it


def test_step_3_signs_in_runs_the_first_check_and_has_the_sample_path(client):
    three = _step(client.get("/start").text, "first-check")
    assert 'href="#guide"' in three and "Microsoft work account" in three and "<code>validate_plan</code>" in three
    assert f'data-copy-text="{sg.START_PHRASE}"' in three
    assert sg.SAMPLE_PHRASE in three and 'href="/check?example=sample&amp;guide=1"' in three
    assert "No Fabric data yet?" in three


def test_the_connector_address_and_the_claude_steps_stay(client):
    html = client.get("/start").text
    claude = html.split('id="claude"', 1)[1].split('id="cursor"', 1)[0]
    assert '<code id="mcp-url">https://krusgraph.test/mcp/connect</code>' in claude
    assert "Add custom connector" in claude and 'id="step-3"' in claude
    for n in "123":
        assert html.count(f'id="step-{n}"') == 1


def test_the_markdown_twin_has_the_three_steps(client):
    md = client.get("/start.md").text
    assert "## Three steps for your organisation" in md
    for h in ("### Step 1: Your IT admin approves Krusgraph once", "### Step 2: Send your IT admin this e-mail",
              "### Step 3: Sign in and run the first check"):
        assert h in md, h
    assert pages.consent_link() in md and "Approval request: Krusgraph" in md and "{{" not in md


def test_the_new_text_has_no_banned_claim_and_no_names(client):
    org = re.sub(r"<[^>]+>", " ", _org(client.get("/start").text)).lower()
    doc = (ROOT / "docs" / "ONBOARDING.md").read_text(encoding="utf-8").lower()
    for text in (org, doc):
        for w in BANNED:
            assert not re.search(r"\b" + re.escape(w) + r"\b", text), w
    from fabric_backend import legal
    company = [x for x in legal.company_vars().values() if x and len(x) > 3]
    for name in [_r("Thfgni"), _r("Xehfr"), "Krusmaster", "Erik", "Niels", "Josef", "Amit", *company]:
        assert name.lower() not in org and name.lower() not in doc, name


def test_the_open_source_line_stays_on_start(client):
    """ONB1 changes no footer: /start keeps its open-source line (the page has never said "not affiliated", which
    stays on the pages that carry it)."""
    html = client.get("/start").text
    assert "Open source under the MIT licence." in html


def test_the_new_section_fits_390_px_by_its_css():
    css = (ROOT / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")
    assert ".onb-step{display:grid;grid-template-columns:auto minmax(0,1fr)" in css and ".onb-step-body{min-width:0}" in css
    assert ".onb-step-body .cg-code pre{white-space:pre-wrap;overflow-wrap:anywhere}" in css   # the long consent link wraps


# ------------------------------------------------------------------ 2. docs/ONBOARDING.md --------------------------------

def test_the_operator_doc_gives_the_turn_on_order_with_an_undo_for_each():
    doc = (ROOT / "docs" / "ONBOARDING.md").read_text(encoding="utf-8")
    steps = re.findall(r"^### (\d)\. (.+)$", doc, re.M)
    assert [n for n, _ in steps] == list("12345")
    names = ["KRUSGRAPH_ENTITLEMENTS_TABLE", "KRUSGRAPH_APP_ADMINS", "/app/admin/tenants", "KRUSGRAPH_TENANT_ACCESS=table",
             "KRUSGRAPH_TENANT_AUTO_TRIAL=1"]
    for (_, title), name in zip(steps, names):
        assert name in title or (name == "/app/admin/tenants" and "trials" in title), title
    parts = re.split(r"^### \d\. ", doc, flags=re.M)[1:]
    for part in parts:
        part = part.split("\n## ", 1)[0]
        assert "**What it does.**" in part and "**Undo.**" in part
    assert "**Actions** → **App setting**" in doc and "AUTO-DEPLOY.md#changing-one-setting" in doc
    assert "KRUSGRAPH_ONBOARDING_FUNNEL" in doc


def test_the_operator_doc_has_no_tenant_id_email_or_secret():
    doc = (ROOT / "docs" / "ONBOARDING.md").read_text(encoding="utf-8")
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", doc, re.I)
    assert "@" not in doc and not re.search(r"(?i)(secret|password|token)\s*[:=]", doc)


# ------------------------------------------------------------------ 3. the funnel ----------------------------------------

@pytest.fixture
def store(monkeypatch):
    monkeypatch.delenv(onb.FLAG, raising=False)
    st = mp.MemoryStore()
    ta.use_store(st)
    onb.forget()
    monkeypatch.setattr(onb, "_background", lambda fn: fn())     # the write runs at once in the tests
    yield st
    ta.use_store(None)
    onb.forget()


def _rows(st):
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in st.query(onb.PARTITION)]


def test_the_switch_is_off_by_default_and_then_nothing_is_read_or_written(store, monkeypatch):
    assert not onb.enabled()
    calls = []
    monkeypatch.setattr(onb, "_store", lambda: calls.append(1) or store)
    onb.note(T1, "sign_in")
    onb.after_call(T1, "validate_plan", True)
    assert calls == [] and store.rows == {}


def test_each_step_keeps_one_day_and_a_later_step_fills_the_earlier_ones(store, monkeypatch):
    monkeypatch.setenv(onb.FLAG, "1")
    onb.note(T1, "sign_in", clock=lambda: DAY0)
    onb.note(T1, "sign_in", clock=lambda: DAY0 + 86400)              # the first day stays
    onb.note(T2, "validate_plan", clock=lambda: DAY0 + 2 * 86400)
    onb.forget()                                                     # another replica: the row already has the day
    onb.note(T1, "sign_in", clock=lambda: DAY0 + 3 * 86400)
    rows = {r["RowKey"]: r for r in _rows(store)}
    assert rows[T1] == {"PartitionKey": "onboarding", "RowKey": T1, "first_sign_in_at": onb.day_of(DAY0)}
    d2 = onb.day_of(DAY0 + 2 * 86400)
    assert rows[T2] == {"PartitionKey": "onboarding", "RowKey": T2, "first_sign_in_at": d2, "first_tool_ok_at": d2,
                        "first_validate_plan_at": d2}
    for r in rows.values():                                          # days only: no time, no person, no name
        assert set(r) <= {"PartitionKey", "RowKey", *onb.FIELDS}
        assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[f]) for f in onb.FIELDS if f in r)


def test_after_call_maps_the_outcome_to_the_step(store, monkeypatch):
    monkeypatch.setenv(onb.FLAG, "1")
    seen = []
    monkeypatch.setattr(onb, "note", lambda tid, step, clock=None: seen.append((tid, step)))
    onb.after_call(T1, "list_workspaces", False)
    onb.after_call(T1, "list_workspaces", True)
    onb.after_call(T1, "validate_plan", True)
    onb.after_call(T1, "validate_plan", False)
    onb.after_call(None, "validate_plan", True)
    assert seen == [(T1, "sign_in"), (T1, "tool_ok"), (T1, "validate_plan"), (T1, "sign_in")]


def test_no_tenant_id_and_a_broken_store_never_raise(store, monkeypatch):
    monkeypatch.setenv(onb.FLAG, "1")
    onb.note("not-a-tenant", "sign_in")
    onb.note("", "sign_in")
    assert store.rows == {}

    class Broken:
        def get(self, pk, rk):
            raise mp.MarketplaceError("the table answered HTTP 503", 503)
    ta.use_store(Broken())
    onb.note(T1, "sign_in")                                          # logged by type, nothing raised
    ta.use_store(store)
    onb.note(T1, "sign_in", clock=lambda: DAY0)                      # tried again after the failure
    assert _rows(store)[0]["first_sign_in_at"] == onb.day_of(DAY0)


def test_the_report_counts_tenants_per_step(store, monkeypatch):
    monkeypatch.setenv(onb.FLAG, "1")
    onb.note(T1, "tool_ok", clock=lambda: DAY0)
    onb.note(T2, "sign_in", clock=lambda: DAY0)
    rep = onb.report(store)
    assert [(c["step"], c["tenants"]) for c in rep["steps"]] == [("sign_in", 2), ("tool_ok", 1), ("validate_plan", 0)]
    assert {t["tenant"] for t in rep["tenants"]} == {T1, T2}


def _tool(monkeypatch, answer: str, name: str = "list_workspaces"):
    monkeypatch.setattr(server, "_identity", lambda ctx: {"oid": "0e0e0e0e-0000-4000-8000-00000000000e", "tid": T1})
    monkeypatch.setattr(server, "limiter", None)
    return server._instrumented(lambda ctx=None: answer, name)


def test_the_tool_wrapper_records_only_with_the_switch_on(store, monkeypatch):
    ok = _tool(monkeypatch, json.dumps({"workspaces": []}))
    seen = []
    real = onb.after_call
    monkeypatch.setattr(onb, "after_call", lambda *a: seen.append(a) or real(*a))
    ok()
    assert seen == [] and store.rows == {}                           # off: not even called
    monkeypatch.setenv(onb.FLAG, "1")
    ok()
    _tool(monkeypatch, json.dumps({"error": "x", "kind": "no_access", "hint": "y"}))()
    assert seen == [(T1, "list_workspaces", True), (T1, "list_workspaces", False)]
    assert _rows(store)[0].get("first_tool_ok_at") and not _rows(store)[0].get("first_validate_plan_at")


# ------------------------------------------------------------------ the admin page ---------------------------------------

def test_the_admin_list_and_page_are_unchanged_with_the_switch_off(store, monkeypatch):
    got, status = tenant_admin.handle({"action": "list"}, {"name": "x", "ref": "y"}, store=store)
    assert status == 200 and set(got) == {"tenants", "audit", "switches"}
    off = tenant_admin.page_html(got, "k" * 32)
    assert "Onboarding funnel" not in off and tenant_admin._funnel_html(None) == ""
    assert not any(pk == onb.PARTITION for pk, _ in store.rows)
    monkeypatch.setenv(onb.FLAG, "1")
    onb.note(T1, "validate_plan", clock=lambda: DAY0)
    got_on, _ = tenant_admin.handle({"action": "list"}, {"name": "x", "ref": "y"}, store=store)
    on = tenant_admin.page_html(got_on, "k" * 32)
    section = tenant_admin._funnel_html(got_on["funnel"])
    assert section and section in on and on.replace(section, "") == tenant_admin.page_html({**got_on, "funnel": None}, "k" * 32)
    assert got_on["funnel"]["steps"][2] == {"step": "validate_plan", "label": "First validate_plan", "tenants": 1}
    assert f"<code>{T1}</code>" in section and onb.day_of(DAY0) in section and "<script" not in section


def test_a_funnel_read_error_leaves_the_rest_of_the_page(store, monkeypatch):
    monkeypatch.setenv(onb.FLAG, "1")
    monkeypatch.setattr(onb, "report", lambda st: (_ for _ in ()).throw(RuntimeError("x")))
    got, status = tenant_admin.handle({"action": "list"}, {"name": "x", "ref": "y"}, store=store)
    assert status == 200 and "could not be read" in got["funnel"]["error"] and "tenants" in got


jwt = pytest.importorskip("jwt")


def test_on_the_app_only_an_admin_sees_the_funnel_and_the_app_sign_in_is_counted(store, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import rsa
    import ap1_support as s
    from fabric_backend import guided_app
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = (priv, priv.public_key())
    admin_oid, other_oid = "0c0c0c0c-0000-4000-8000-00000000000c", "0d0d0d0d-0000-4000-8000-00000000000d"
    monkeypatch.setenv(onb.FLAG, "1")
    app, _, fake = s.entra_app(monkeypatch, keys)
    monkeypatch.setenv(tenant_admin.ADMINS_ENV, f"{s.TID}:{admin_oid}")
    with TestClient(app, base_url=s.ORIGIN, follow_redirects=False) as c:
        s.sign_in(c, fake, s.tok(keys[0], oid=other_oid))
        assert c.get(guided_app.ADMIN).status_code == 404               # not an admin: the same 404 as before
        r = c.post(guided_app.ADMIN_API, content=json.dumps({"action": "list"}),
                   headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
        assert r.status_code == 404
        assert [r["RowKey"] for r in _rows(store)] == [s.TID]            # the /app sign-in was seen, as a day
        c.cookies.clear()
        s.sign_in(c, fake, s.tok(keys[0], oid=admin_oid), code="code-2")
        page = c.get(guided_app.ADMIN, headers={"Accept": "text/html"})
        assert page.status_code == 200 and "Onboarding funnel" in page.text and s.TID in page.text
        assert admin_oid not in page.text.split("Onboarding funnel", 1)[1]


def test_the_changelog_names_the_round():
    log = changelog_text()
    head = log.split("## ", 2)[1]
    rounds = [ln for ln in head.splitlines() if ln.startswith("- Round ")]
    assert any(ln.startswith("- Round ONB1: ") for ln in rounds)        # later rounds go above it
