"""2026-12-11, round EN3: each administrator's steps on one page (fabric_backend/admin_steps.py), served at
/marketplace/admin-steps and, without purchase context, /welcome/admin-steps (marketplace.routes()).

One source of steps per role (Entra, Fabric, capacity or workspace); an anonymous visitor sees every step; a browser
with the getting-started list's guide cookie sees only what is left for its tenant, judged from what the service already
keeps (consented, fabric_published_at, first_check_at, first_create_at) and nothing new; opening the page writes
nothing. Fakes only: nothing here calls Entra, Azure or Fabric. Placeholder tenant ids only."""
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

pytest.importorskip("jwt")

from fabric_backend import access, admin_steps as ast, marketplace as mp, shortcut_plan, start_guide, tenant_settings  # noqa: E402
from test_marketplace import BUYER_TID, OTHER_TID, SITE_APP, SUB, FakeAPI, FakeSignIn, landing_app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATHS = (mp.ADMIN_STEPS_PATH, mp.TRIAL_ADMIN_STEPS_PATH)
TIMINGS = re.compile(r"\b(minutes?|hours?|seconds?|instantly|immediately|quickly|fast)\b", re.I)


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def subs():
    return mp.Subscriptions(mp.MemoryStore())


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for name in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_TRIAL_EXEMPT_TENANTS", "KRUSGRAPH_PUBLISHER_TENANT_ID",
                 "KRUSGRAPH_MARKETPLACE_TENANT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")


def _signed_in(api, subs, monkeypatch, path, tid=OTHER_TID):
    c = landing_app(api, subs, FakeSignIn(tid=tid), monkeypatch)
    r = c.get(path + "?signin=1", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith("https://login.microsoftonline.com/")
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    back = c.get("/marketplace/callback", params={"code": "c0de", "state": state}, follow_redirects=False)
    return c, back


def _set(subs, pk, tid, **fields):
    row, etag = subs.store.get(pk, tid)
    base = row or {"PartitionKey": pk, "RowKey": tid}
    assert subs.store.put({**{k: v for k, v in base.items() if k != "_etag"}, **fields}, etag)


def _snapshot(subs):
    return {k: {f: v for f, v in r.items() if f != "_etag"} for k, r in subs.store.rows.items()}


# ------------------------------------------------------------------ one source, the facts it holds -----------------

def test_every_role_has_steps_and_each_step_names_a_setting_and_a_path():
    steps = ast.steps(SITE_APP)
    assert {s.role for s in steps} == {r for r, _, _ in ast.ROLES}
    for s in steps:
        assert s.setting and len(s.path) >= 2 and s.way in ast.WAYS, s.id
    assert len({s.id for s in steps}) == len(steps)


def test_the_tenant_settings_come_from_the_dry_runs_source():
    names = {s.setting for s in ast.steps(SITE_APP) if s.id.startswith("setting-")}
    assert names == {a["setting"] for a in tenant_settings.for_outputs(list(tenant_settings.OUTPUTS))}
    shown = {s.setting for s in ast.steps(SITE_APP)}
    for name in ("Users can see and work with additional workloads not validated by Microsoft",
                 "Capacity admins and contributors can add and remove additional workloads", "Contributor"):
        assert name in shown


def test_the_permissions_come_from_the_code():
    by_id = {s.id: s for s in ast.steps(SITE_APP)}
    app = {p for p, _, _ in by_id["consent-app"].permissions}
    assert {g.scope for g in access.table_grants()} <= app
    work = {p for p, _, _ in by_id["consent-workload"].permissions}
    assert {shortcut_plan.SCOPE, "OneLake.ReadWrite.All", "Item.ReadWrite.All"} <= work


def test_the_workload_app_is_the_one_on_the_pilot_page():
    page = (ROOT / "fabric_backend/page_templates/pilot_fabric.html").read_text(encoding="utf-8")
    assert f"adminconsent?client_id={ast.WORKLOAD_APP_ID}" in page


def test_consent_links_carry_the_tenant_when_known():
    tid = "77777777-0000-0000-0000-000000000007"
    known = {s.id: s for s in ast.steps(SITE_APP, tid)}
    anon = {s.id: s for s in ast.steps(SITE_APP)}
    assert known["consent-app"].links[0][1].startswith(f"https://login.microsoftonline.com/{tid}/adminconsent?client_id={SITE_APP}")
    assert known["consent-workload"].links[0][1] == (f"https://login.microsoftonline.com/{tid}/adminconsent?"
                                                      f"client_id={ast.WORKLOAD_APP_ID}")
    assert anon["consent-app"].links[0][1].startswith("https://login.microsoftonline.com/organizations/adminconsent?")


def test_claims_publishing_on_request_and_no_timings():
    body = ast.page_body(ast.steps(SITE_APP), None, False, "/welcome", "/welcome/admin-steps?signin=1")
    text = re.sub(r"<[^>]+>", " ", body)
    assert "on request during the Preview" in text and "public preview" in text
    assert not TIMINGS.search(text), TIMINGS.search(text)
    for word in ("certified", "partner", "validated by Microsoft"):
        assert word not in text.replace("workloads not validated by Microsoft", ""), word


# ------------------------------------------------------------------ anonymous: every step ------------------------

@pytest.mark.parametrize("path", PATHS)
def test_anonymous_sees_every_step(api, subs, monkeypatch, path):
    c = landing_app(api, subs, FakeSignIn(), monkeypatch)
    before = _snapshot(subs)
    r = c.get(path)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    for s in ast.steps(SITE_APP):
        assert f'id="{s.id}"' in r.text, s.id
    for _, name, _ in ast.ROLES:
        assert name in r.text
    assert 'data-state="all"' in r.text and 'data-state="left"' not in r.text
    assert f'href="{path}?signin=1"' in r.text and "/organizations/adminconsent?" in r.text
    assert ('<span class="kicker">Microsoft Marketplace</span>' in r.text) == (path == mp.ADMIN_STEPS_PATH)
    assert _snapshot(subs) == before


# ------------------------------------------------------------------ signed in --------------------------------------

@pytest.mark.parametrize("path", PATHS)
def test_signed_in_comes_back_to_the_page(api, subs, monkeypatch, path):
    c, back = _signed_in(api, subs, monkeypatch, path)
    assert back.status_code == 303 and back.headers["location"] == path
    page = c.get(path)
    assert OTHER_TID in page.text and f"/{OTHER_TID}/adminconsent?" in page.text


def test_signed_in_with_steps_left(api, subs, monkeypatch):
    c, _ = _signed_in(api, subs, monkeypatch, mp.TRIAL_ADMIN_STEPS_PATH)
    subs.mark_guide(OTHER_TID, "consented")
    before = _snapshot(subs)
    page = c.get(mp.TRIAL_ADMIN_STEPS_PATH).text
    left = page.split('data-state="left"', 1)[1].split('data-state="unseen"', 1)[0]
    for sid in ("publish", "capacity", "workspace-role"):
        assert f'id="{sid}"' in left, sid
    assert 'id="consent-app"' not in page                                # done: not listed as a step
    assert 'data-step="consent-app"' in page.split('data-state="done"', 1)[1]
    assert '<details class="admin-unseen" data-state="unseen" open>' in page
    assert 'id="setting-fabric-items"' in page.split('data-state="unseen"', 1)[1]
    assert _snapshot(subs) == before                                      # opening the page writes nothing


def test_signed_in_with_all_done(api, subs, monkeypatch):
    subs.record(BUYER_TID, SUB, {"offer": "krusgraph-dev", "plan": "team", "status": "Subscribed"})
    _set(subs, mp.PARTITION, BUYER_TID, consented=True, consented_at="2026-12-01T10:00:00Z",
         fabric_published_at="2026-12-02", first_check_at="2026-12-03", first_create_at="2026-12-04")
    c, _ = _signed_in(api, subs, monkeypatch, mp.ADMIN_STEPS_PATH, tid=BUYER_TID)
    page = c.get(mp.ADMIN_STEPS_PATH).text
    assert 'data-state="none-left"' in page and "Nothing left that Krusgraph can see" in page
    assert 'data-state="left"' not in page
    done = page.split('data-state="done"', 1)[1]
    for sid, day in (("consent-app", "2026-12-01"), ("publish", "2026-12-02"), ("capacity", "2026-12-03"),
                     ("workspace-role", "2026-12-04")):
        assert f'data-step="{sid}"' in done and day in done, sid
    assert '<details class="admin-unseen" data-state="unseen">' in page          # closed: nothing seen is left


def test_the_trial_rows_activity_days_count(api, subs, monkeypatch):
    from fabric_backend import billing
    _set(subs, billing.PARTITION, OTHER_TID, first_check_at="2026-12-05")
    c, _ = _signed_in(api, subs, monkeypatch, mp.TRIAL_ADMIN_STEPS_PATH)
    page = c.get(mp.TRIAL_ADMIN_STEPS_PATH).text
    assert 'data-step="capacity"' in page and 'id="capacity"' not in page


def test_a_personal_account_gets_every_step_and_no_cookie(api, subs, monkeypatch):
    _, back = _signed_in(api, subs, monkeypatch, mp.TRIAL_ADMIN_STEPS_PATH, tid=mp.MSA_TENANT)
    assert back.status_code == 200 and "personal Microsoft account" in back.text
    assert mp.GUIDE_COOKIE not in back.headers.get("set-cookie", "")


# ------------------------------------------------------------------ where it is linked from ------------------------

def test_linked_from_the_getting_started_lists_and_the_start_guide(monkeypatch):
    assert f'href="{mp.ADMIN_STEPS_PATH}"' in mp.guide_html(BUYER_TID, None, "x", SITE_APP)
    assert f'href="{mp.TRIAL_ADMIN_STEPS_PATH}"' in mp.guide_html(BUYER_TID, None, "x", SITE_APP,
                                                                  welcome=mp.TRIAL_WELCOME_PATH)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    assert f'href="{mp.TRIAL_ADMIN_STEPS_PATH}"' in start_guide.it_box()
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "0")
    assert mp.TRIAL_ADMIN_STEPS_PATH not in start_guide.it_box()
