"""Round INV1 (22 December 2026): an organisation invoiced directly, besides Microsoft Marketplace
(fabric_backend/invoice_entitlements.py).

Off by default (KRUSGRAPH_INVOICES): with the switch off nothing is read and every gate answers as before. With it on,
an active invoiced row opens Create in the MCP server, the Fabric workload and /app exactly as an active Marketplace
subscription does, and stops at its end day. Best active wins, in a fixed order. The operator grants, extends, ends and
lists from the admin page under /app (KRUSGRAPH_APP_ADMINS, everyone else the site's 404) or from a terminal; every
change has an audit row naming the operator's object id. Invented tenant and object ids, an in-memory store; nothing
calls Entra or Azure."""
from __future__ import annotations

import base64
import io
import json
import re
import sys
import time
from pathlib import Path

import pytest

from tests.changelog_text import changelog_text
from fabric_backend import billing, entitlements, guided_app, invoice_entitlements as inv, marketplace as mp
from fabric_backend import tenant_access as ta, tenant_admin

ROOT = Path(__file__).resolve().parents[1]
ORG = "1a1a1a1a-0000-4000-8000-000000000001"         # invented: the invoiced organisation
OTHER = "2b2b2b2b-0000-4000-8000-000000000002"       # invented: nothing at all
OP = "3c3c3c3c-0000-4000-8000-000000000003"          # invented: the operator's object id
DAY = 86400
SWITCHES = (inv.ENV, "KRUSGRAPH_TRIAL", "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_ENTITLED_TENANTS",
            "KRUSGRAPH_ENTITLEMENTS_SOURCE", ta.TABLE_ENV, ta.AUTO_TRIAL_ENV, ta.BLOCK_ENV, tenant_admin.ADMINS_ENV,
            "KRUSGRAPH_APP_TENANTS", "KRUSGRAPH_PUBLISHER_TENANT_ID", "KRUSGRAPH_MARKETPLACE_TENANT_ID",
            "KRUSGRAPH_TRIAL_EXEMPT_TENANTS")


class CountingStore(mp.MemoryStore):
    def __init__(self):
        super().__init__()
        self.reads: list[str] = []

    def get(self, pk, rk):
        self.reads.append(pk)
        return super().get(pk, rk)


class BrokenStore:
    def get(self, pk, rk):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def put(self, row, etag=""):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def query(self, pk, limit=5000):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)


def day(offset: int = 0) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + offset * DAY))


@pytest.fixture
def store(monkeypatch):
    for k in SWITCHES:
        monkeypatch.delenv(k, raising=False)
    st = CountingStore()
    ta.use_store(st)
    mp.set_store(mp.Subscriptions(st))
    billing.set_trials(billing.Trials(st, emit=lambda e: None, salt="test-salt-not-secret"))
    monkeypatch.setattr(billing, "start_sweeper", lambda *a, **k: False)
    inv.forget()
    yield st
    inv.forget()
    ta.use_store(None)
    mp.set_store(None)
    billing.set_trials(None)


def grant(st, tid=ORG, plan="Team", until=None, **more):
    return inv.change("grant", {"tenant": tid, "plan": plan, "until": until or day(30), "ref": "INV-0001", **more}, OP, st)


# ------------------------------------------------------------------ off by default --------------------------------------

def test_with_the_switch_off_nothing_is_read_and_every_gate_answers_as_before(monkeypatch, store):
    grant(store)                                   # a row may be written while the switch is off; it is not read
    store.reads.clear()
    assert not inv.allows(ORG) and inv.active_row(ORG) is None
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    assert entitlements.check("create_views", False, ORG)["kind"] == "upgrade"
    assert not ta.subscribed(ORG)
    assert guided_app.write_refusal(ORG, "person-1", ("semantic_model",))["kind"] == "upgrade"
    assert inv.PARTITION not in store.reads
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    assert inv.decide(ORG, "person-1", write=True, product="mcp")["state"] == "trial"   # billing.decide, unchanged


# ------------------------------------------------------------------ the row ---------------------------------------------

def test_the_row_has_the_documented_fields_and_no_amount_or_personal_data(store):
    got = grant(store, plan="business", until=day(365), start=day(0), seats="12")
    row, _ = store.get(inv.PARTITION, f"entra:{ORG}")
    fields = {k for k in row if not k.startswith("_")}
    assert fields == {"PartitionKey", "RowKey", "org_kind", "org_id", "plan", "start", "end", "seats", "invoice_ref",
                      "updated_at", "updated_by"}
    assert row["RowKey"] == f"entra:{ORG}" and row["org_kind"] == "entra" and row["org_id"] == ORG
    assert row["plan"] == "Business" and row["seats"] == 12 and row["updated_by"] == OP
    assert not any(w in " ".join(fields).lower() for w in ("price", "amount", "sum", "name", "mail", "email"))
    assert got["active"] is True and got["org"] == f"entra:{ORG}"


@pytest.mark.parametrize("data, says", [
    ({"tenant": "snowflake:myorg-acct1"}, "reserved for later"),
    ({"tenant": "databricks:1234"}, "reserved for later"),
    ({"tenant": "not-a-tenant"}, "Entra tenant id"),
    ({"plan": "Enterprise"}, "Team, Business"),
    ({"until": "31/12/2027"}, "YYYY-MM-DD"),
    ({"until": "2027-02-30"}, "not a day"),
    ({"until": "2020-01-01"}, "has passed"),
    ({"until": "2099-01-01"}, "years ahead"),
    ({"ref": "someone@example.com"}, "e-mail"),
    ({"ref": ""}, "invoice reference"),
    ({"ref": "x" * 81}, "at most 80"),
    ({"seats": "0"}, "Seats"),
])
def test_bad_input_is_refused_with_a_plain_reason_and_writes_nothing(store, data, says):
    base = {"tenant": ORG, "plan": "Team", "until": day(30), "ref": "INV-1"}
    with pytest.raises(inv.InvoiceError) as e:
        inv.change("grant", {**base, **data}, OP, store)
    assert says in str(e.value)
    assert not store.query(inv.PARTITION) and not store.query(inv.AUDIT_PARTITION)


def test_a_change_needs_the_operators_object_id(store):
    with pytest.raises(inv.InvoiceError):
        inv.change("grant", {"tenant": ORG, "plan": "Team", "until": day(30), "ref": "INV-1"}, "Alex Example", store)


def test_active_through_its_end_day_and_not_after_and_not_once_ended():
    now = time.time()
    r = {"start": day(-1), "end": day(0)}
    assert inv.row_active(r, now)
    assert not inv.row_active(r, now + DAY)                          # the day after the end day
    assert not inv.row_active({"start": day(1), "end": day(5)}, now)  # not started
    assert not inv.row_active({**r, "ended_at": "2026-12-22T00:00:00Z"}, now)


# ------------------------------------------------------------------ the gates -------------------------------------------

def test_an_active_invoice_opens_create_in_every_gate_and_it_ends_at_its_end_day(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    grant(store)
    # MCP and the workload with KRUSGRAPH_ENTITLEMENTS=1 (Marketplace off: invoicing does not assume Azure Marketplace)
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    assert entitlements.check("create_views", False, ORG) is None
    assert entitlements.check("create_views", False, OTHER)["kind"] == "upgrade"
    # MCP, the workload and /app with KRUSGRAPH_TRIAL=1: subscribed, via invoice, and no trial row started
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    got = inv.decide(ORG, "person-1", write=True, product="mcp")
    assert got["allowed"] and got["state"] == "subscribed" and got["via"] == "invoice" and got["plan"] == "Team"
    assert store.get("trial", ORG)[0] is None
    assert guided_app.write_refusal(ORG, "person-1") is None
    # the workload's access: AU1's bypass of the static list, and TENANT1's access from the table
    assert ta.subscribed(ORG) and not ta.subscribed(OTHER)
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    assert ta.admit(ORG) == {"allowed": True, "via": "invoice"}
    assert {t["tenant"]: t["why"] for t in ta.tenants(store)} == {}  # an invoice is listed in its own section
    # past the end day: back to the decision it had before (a trial starts on the first write, as for anyone)
    later = time.time() + 31 * DAY
    assert inv.active_row(ORG, store, later) is None
    monkeypatch.setattr(inv.time, "time", lambda: later)
    inv.forget()
    assert not inv.allows(ORG)
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    monkeypatch.delenv("KRUSGRAPH_TRIAL")
    assert entitlements.check("create_views", False, ORG)["kind"] == "upgrade"


@pytest.mark.parametrize("trial,entitled", [(True, False), (False, True)])
def test_a_revoked_organisation_with_an_active_invoice_is_refused_in_app_and_through_mcp(monkeypatch, store, trial,
                                                                                         entitled):
    from fabric_backend import server
    monkeypatch.setenv(inv.ENV, "1")
    if trial:
        monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    if entitled:
        monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    grant(store)
    who = {"tid": ORG, "oid": "person-1"}
    assert inv.allows(ORG) and guided_app.write_refusal(ORG, "person-1", ("semantic_model",)) is None
    assert server.create_gate("create_semantic_model", False, who) == (None, None)
    ta.set_revoked(store, ORG, True, time.time())          # the operator turns the organisation off on the admin page
    assert inv.active_row(ORG) is None and not inv.allows(ORG) and not ta.subscribed(ORG)
    for kinds in ((), ("semantic_model",)):
        got = guided_app.write_refusal(ORG, "person-1", kinds)                     # /app
        assert got is not None and got["kind"] == "upgrade" and "Nothing was created or changed" in got["error"]
    for tool in ("create_backend", "create_semantic_model"):                      # MCP, before any licence decision
        refusal, notice = server.create_gate(tool, False, who)
        assert refusal["kind"] == "tenant_not_allowed" and refusal["reason"] == "revoked" and notice is None
    assert store.get("trial", ORG)[0] is None                                    # no trial was started for it
    assert server.create_gate("create_semantic_model", True, who)[0] is None             # a dry run is a read, never refused
    inv.forget()
    ta.set_revoked(store, ORG, False, time.time())         # restored: the invoice opens Create again
    assert inv.allows(ORG) and server.create_gate("create_semantic_model", False, who) == (None, None)


def test_an_unreadable_access_row_refuses_the_write_closed(monkeypatch, store):
    from fabric_backend import server
    monkeypatch.setenv(inv.ENV, "1")
    assert inv.revoked(ORG, BrokenStore()) is True
    monkeypatch.delenv(inv.ENV)
    assert inv.revoked(ORG, BrokenStore()) is False                              # switch off: nothing is read
    assert server.create_gate("create_semantic_model", False, {"tid": ORG}) == (None, None)


def test_ending_closes_create_and_extending_reopens_nothing_ended(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    grant(store)
    assert inv.allows(ORG)
    inv.change("end", {"tenant": ORG}, OP, store)
    assert not inv.allows(ORG)                      # seen at once on this replica
    with pytest.raises(inv.InvoiceError, match="grant a new one"):
        inv.change("extend", {"tenant": ORG, "until": day(60)}, OP, store)
    grant(store, plan="Business")                   # a new grant replaces the ended row
    assert inv.allows(ORG) and store.get(inv.PARTITION, f"entra:{ORG}")[0].get("ended_at") is None


def test_an_unreadable_store_never_hands_out_create(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    ta.use_store(BrokenStore())
    assert not inv.allows(ORG) and not ta.subscribed(ORG)
    got, status = inv.handle({"action": "list"}, OP, BrokenStore())
    assert status == 503 and got["kind"] == "unavailable"


# ------------------------------------------------------------------ best active wins ------------------------------------

def put_mp(st, plan, status="Subscribed", term_end="2027-06-30"):
    st.put({"PartitionKey": mp.PARTITION, "RowKey": ORG, "status": status, "plan": plan, "term_end": term_end,
            "subscriptions": "{}"})


def put_trial(st, days=10):
    st.put({"PartitionKey": "trial", "RowKey": ORG, "first_seen": billing._iso(time.time()),
            "trial_ends": billing._iso(time.time() + days * DAY), "first_product": "mcp", "users": "{}",
            "notice_sent": "", "cap_warned": ""})


@pytest.mark.parametrize("market, invoice, trial, via, plan", [
    (None, None, False, None, None),
    (None, None, True, "trial", "trial"),
    (None, "Team", True, "invoice", "Team"),                       # a paid invoice outranks a trial
    ("krusgraph-team-monthly", "Team", False, "marketplace", "krusgraph-team-monthly"),   # same plan: Marketplace first
    ("krusgraph-team-monthly", "Business", False, "invoice", "Business"),                 # the better plan wins
    ("krusgraph-business-yearly", "Team", True, "marketplace", "krusgraph-business-yearly"),
    ("krusgraph-business-yearly", "Business", False, "marketplace", "krusgraph-business-yearly"),
])
def test_best_active_wins_in_a_fixed_order(monkeypatch, store, market, invoice, trial, via, plan):
    monkeypatch.setenv(inv.ENV, "1")
    if market:
        put_mp(store, market)
    if invoice:
        grant(store, plan=invoice)
    if trial:
        put_trial(store)
    answers = [inv.best(ORG, store=store) for _ in range(3)]
    assert answers[0] == answers[1] == answers[2]               # deterministic
    assert (answers[0] or {}).get("via") == via and (answers[0] or {}).get("plan") == plan


def test_a_suspended_subscription_does_not_hide_an_active_invoice(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    put_mp(store, "krusgraph-business-yearly", status="Suspended")
    grant(store, plan="Team")
    assert inv.best(ORG, store=store)["via"] == "invoice"


def test_when_marketplace_is_best_the_decision_is_billings_own(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_MARKETPLACE"):
        monkeypatch.setenv(k, "1")
    put_mp(store, "krusgraph-business-yearly")
    grant(store, plan="Team")
    got = inv.decide(ORG, "person-1", write=True, product="mcp")
    assert got["state"] == "subscribed" and "via" not in got and got["plan"] == "krusgraph-business-yearly"


# ------------------------------------------------------------------ the cache ------------------------------------------

def test_a_grant_here_is_seen_at_once_and_a_grant_elsewhere_within_the_cache_time(monkeypatch, store):
    monkeypatch.setenv(inv.ENV, "1")
    assert not inv.allows(ORG)                      # the absence is now cached
    grant(store)
    assert inv.allows(ORG)                          # this replica's change cleared it
    # another replica (or the terminal) writes: the cached answer stands until CACHE_TTL has passed
    t = [1000.0]
    assert inv.row(OTHER, store, clock=lambda: t[0]) is None
    store.put({"PartitionKey": inv.PARTITION, "RowKey": f"entra:{OTHER}", "plan": "Team", "start": day(0),
               "end": day(5), "org_kind": "entra", "org_id": OTHER, "invoice_ref": "INV-2"})
    assert inv.row(OTHER, store, clock=lambda: t[0]) is None
    t[0] += inv.CACHE_TTL + 1
    assert inv.row(OTHER, store, clock=lambda: t[0])["plan"] == "Team"
    assert inv.CACHE_TTL <= 60


def test_the_cache_is_a_small_separate_function_from_the_marketplace_and_trial_caches():
    src = (ROOT / "fabric_backend" / "invoice_entitlements.py").read_text()
    assert "def forget(" in src and "_cache" in src
    for other in ("billing.py", "marketplace.py"):
        assert "invoice_entitlements" not in (ROOT / "fabric_backend" / other).read_text()   # left alone


# ------------------------------------------------------------------ audit ----------------------------------------------

def test_grant_extend_end_and_list_each_write_an_audit_row_with_the_operators_object_id(store):
    grant(store)
    inv.change("extend", {"tenant": ORG, "until": day(400), "ref": "INV-0002"}, OP, store)
    with pytest.raises(inv.InvoiceError, match="after the current one"):
        inv.change("extend", {"tenant": ORG, "until": day(100)}, OP, store)
    inv.change("end", {"tenant": ORG}, OP, store)
    got, status = inv.handle({"action": "list"}, OP, store)
    assert status == 200 and got["invoices"][0]["end"] == day(400) and got["invoices"][0]["invoice_ref"] == "INV-0002"
    assert got["invoices"][0]["active"] is False
    assert [a["action"] for a in got["audit"]] == ["end", "extend", "grant"]
    for a in got["audit"]:
        assert a["by"] == OP and a["org"] == f"entra:{ORG}" and a["outcome"].startswith("done") and a["at"]
    assert inv.handle({"action": "extend", "tenant": OTHER, "until": day(9)}, OP, store)[1] == 400   # no row yet


def test_nothing_changes_without_its_audit_row(store):
    class NoAudit(mp.MemoryStore):
        def put(self, row, etag=""):
            if row["PartitionKey"] == inv.AUDIT_PARTITION:
                raise mp.MarketplaceError("the table answered HTTP 503", 503)
            return super().put(row, etag)
    st = NoAudit()
    got, status = inv.handle({"action": "grant", "tenant": ORG, "plan": "Team", "until": day(9), "ref": "I-1"}, OP, st)
    assert status == 503 and st.get(inv.PARTITION, f"entra:{ORG}")[0] is None


# ------------------------------------------------------------------ the admin page -------------------------------------

def test_the_admin_api_and_page_grant_extend_end_and_list_for_the_operator_only(monkeypatch, store):
    pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.testclient import TestClient
    import ap1_support as s
    monkeypatch.setenv(inv.ENV, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = (priv, priv.public_key())
    app, _, fake = s.entra_app(monkeypatch, keys)
    monkeypatch.setenv(tenant_admin.ADMINS_ENV, f"{s.TID}:{OP}")

    def api(c, body):
        return c.post(guided_app.ADMIN_API, content=json.dumps(body),
                      headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})
    body = {"action": "invoice-grant", "tenant": ORG, "plan": "Business", "until": day(90), "ref": "INV-7"}
    with TestClient(app, base_url=s.ORIGIN, follow_redirects=False) as c:
        s.sign_in(c, fake, s.tok(keys[0], oid="4d4d4d4d-0000-4000-8000-000000000004"))   # someone else: the 404
        assert api(c, body).status_code == 404 and api(c, {"action": "invoice-list"}).status_code == 404
        assert not store.query(inv.PARTITION)
        c.cookies.clear()                                            # a new browser: the operator
        s.sign_in(c, fake, s.tok(keys[0], oid=OP), code="code-2")
        r = api(c, body)
        assert r.status_code == 200 and r.json()["invoice"]["active"] and r.json()["tenant"] == f"entra:{ORG}"
        assert inv.allows(ORG)
        assert api(c, {"action": "invoice-extend", "tenant": ORG, "until": day(120)}).status_code == 200
        assert api(c, {"action": "invoice-grant", "tenant": ORG, "plan": "Gold", "until": day(9), "ref": "x"}).status_code == 400
        page = c.get(guided_app.ADMIN, headers={"Accept": "text/html"})
        assert page.status_code == 200 and "Invoiced organisations" in page.text and "INV-7" in page.text
        assert "<script" not in page.text
        key = re.search(r'name="key" value="([0-9a-f]{32})"', page.text).group(1)
        r = c.post(guided_app.ADMIN_FORM, data={"action": "invoice-end", "tenant": f"entra:{ORG}", "key": key},
                   headers={"Origin": s.ORIGIN})
        assert r.status_code == 200 and f"Done: invoice-end for entra:{ORG}." in r.text
        assert not inv.allows(ORG)
        listed = api(c, {"action": "list"}).json()
        assert listed["invoiced"]["invoices"][0]["org"] == f"entra:{ORG}"
    audits = store.query(inv.AUDIT_PARTITION)
    assert [a["action"] for a in audits] == ["end", "extend", "grant"]
    assert all(a["by"] == OP for a in audits)
    assert s.NAME not in json.dumps(audits)                    # who is the object id, never the name


# ------------------------------------------------------------------ the terminal ---------------------------------------

def fake_token(oid: str) -> str:
    part = base64.urlsafe_b64encode(json.dumps({"oid": oid}).encode()).decode().rstrip("=")
    return f"e30.{part}.sig"


def test_the_terminal_grants_extends_ends_and_lists_without_deploy(store):
    out = io.StringIO()
    assert inv.main(["--by", OP, "grant", "--tenant", ORG, "--plan", "Team", "--until", day(30), "--ref", "INV-9"],
                    store=store, out=out) == 0
    assert json.loads(out.getvalue())["invoice"]["plan"] == "Team"
    assert inv.main(["--by", OP, "extend", "--tenant", ORG, "--until", day(60)], store=store, out=io.StringIO()) == 0
    assert inv.main(["--by", OP, "end", "--tenant", ORG], store=store, out=io.StringIO()) == 0
    out = io.StringIO()
    assert inv.main(["list"], store=store, out=out) == 0
    assert [a["action"] for a in json.loads(out.getvalue())["audit"]] == ["end", "extend", "grant"]
    assert inv.main(["grant", "--tenant", ORG, "--plan", "Team", "--until", day(30), "--ref", "I"],
                    store=store, out=io.StringIO()) == 1                        # no operator object id: refused
    import subprocess                                   # a fresh interpreter: other tests may have imported deploy
    code = ("import sys, fabric_backend.invoice_entitlements as m; "
            "print(any(k == 'deploy' or k.startswith('deploy.') for k in sys.modules))")
    got = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert got.returncode == 0 and got.stdout.strip() == "False", got.stderr


def test_the_terminal_needs_a_table_and_a_token_from_the_environment_never_an_argument(monkeypatch, capsys):
    monkeypatch.delenv("KRUSGRAPH_STORAGE_TOKEN", raising=False)
    monkeypatch.delenv("KRUSGRAPH_ENTITLEMENTS_TABLE", raising=False)
    assert inv.main(["list"]) == 2 and "KRUSGRAPH_STORAGE_TOKEN" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        inv.main(["--token", "x", "list"])
    assert inv._token_oid(fake_token(OP)) == OP and inv._token_oid("nonsense") == ""
    st = inv.terminal_store("https://acct.table.core.windows.net/entitlements", fake_token(OP))
    assert st._headers()["Authorization"] == "Bearer " + fake_token(OP)


# ------------------------------------------------------------------ docs and changelog ---------------------------------

def test_operations_has_the_section_without_prices_or_names():
    text = (ROOT / "docs" / "OPERATIONS.md").read_text()
    section = text.split("## Invoiced organisations", 1)[1].split("\n## ", 1)[0]
    for word in ("grant", "extend", "end", "list", "KRUSGRAPH_INVOICES", "KRUSGRAPH_STORAGE_TOKEN", "invoice-audit"):
        assert word in section
    assert not re.search(r"\b(SEK|EUR|USD|kr)\b|[$€£]\s?\d", section)
    for banned in ("one-click", "seamless", "proven", "certified", "partner", "official", "the only"):
        assert banned not in section.lower()


def test_the_changelog_names_the_round():
    assert "Round INV1:" in changelog_text()


# ------------------------------------------------------------------ invoices within Europe only -----------------------

def test_the_europe_list_is_the_eu_the_eea_switzerland_and_the_united_kingdom():
    eu = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU",
          "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}
    assert len(eu) == 27 and inv.EUROPE == eu | {"IS", "LI", "NO", "CH", "GB"}


@pytest.mark.parametrize("given, kept", [("se", "SE"), ("UK", "GB"), ("EL", "GR"), ("no", "NO"), ("ch", "CH")])
def test_a_european_country_is_granted_and_kept(store, given, kept):
    got, status = inv.handle({"action": "grant", "tenant": ORG, "plan": "Team", "until": day(9), "ref": "I-1",
                              "country": given}, OP, store)
    assert status == 200 and got["invoice"]["country"] == kept and "warnings" not in got
    assert store.get(inv.PARTITION, f"entra:{ORG}")[0]["country"] == kept


def test_a_country_outside_europe_is_refused_unless_forced_and_the_audit_says_so(store):
    base = {"action": "grant", "tenant": ORG, "plan": "Team", "until": day(9), "ref": "I-1", "country": "US"}
    got, status = inv.handle(base, OP, store)
    assert status == 400 and "within Europe" in got["error"] and "Marketplace" in got["error"]
    assert not store.query(inv.PARTITION) and not store.query(inv.AUDIT_PARTITION)
    got, status = inv.handle({**base, "force": "1"}, OP, store)
    assert status == 200 and got["invoice"]["country"] == "US" and "outside Europe" in got["warnings"][0]
    assert json.loads(store.query(inv.AUDIT_PARTITION)[0]["detail"])["forced_outside_europe"] is True
    assert inv.handle({**base, "country": "USA"}, OP, store)[1] == 400                   # not an ISO alpha-2 code


def test_a_grant_without_a_country_warns(store):
    got, status = inv.handle({"action": "grant", "tenant": ORG, "plan": "Team", "until": day(9), "ref": "I-1"}, OP, store)
    assert status == 200 and "No billing country" in got["warnings"][0]
    page = tenant_admin.page_html({"tenants": [], "audit": [], "invoiced": inv.listing(store)}, "0" * 32)
    assert "not recorded (invoices go only within Europe)" in page and 'name="force"' in page


def test_the_terminal_refuses_outside_europe_without_force(store, capsys):
    args = ["--by", OP, "grant", "--tenant", ORG, "--plan", "Team", "--until", day(9), "--ref", "I-1", "--country", "JP"]
    assert inv.main(args, store=store, out=io.StringIO()) == 1
    assert inv.main(args + ["--force"], store=store, out=io.StringIO()) == 0
    assert "outside Europe" in capsys.readouterr().err


def test_no_vat_logic_in_the_code():
    src = (ROOT / "fabric_backend" / "invoice_entitlements.py").read_text()
    code = "\n".join(l for l in src.splitlines() if not l.strip().startswith("#"))
    assert not re.search(r"\bvat\b|moms|reverse.charge", code.split('"""', 2)[2], re.I)
