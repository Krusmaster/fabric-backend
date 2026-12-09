"""2026-12-09, round CF1: the admin consent's return to /consent/done from the Marketplace getting-started guide, the next
step after it (the AI assistant first, Microsoft Fabric after it, the founder's decision of 9 December 2026), and the
guide's layout.

From a live Marketplace test purchase on 9 December 2026: after "Approve as administrator" on the purchase page,
/consent/done said "Admin consent granted" in the generic wording, step 1 of the list stayed "To do", and the test tenant
had no enterprise application for the app the link targets. Microsoft's error answer carries admin_consent=True as well
(Microsoft Learn, "Admin consent on the Microsoft identity platform", the error response), and the page said "granted"
whenever admin_consent was True. Now: granted only without an error; the step is marked from the link's signed state or,
when Microsoft brings no usable state back, from the browser's signed guide cookie; a reason code is logged when nothing
is marked. Fakes only: nothing here calls Entra, Azure or Fabric."""
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import marketplace as mp, pages, server  # noqa: E402
from test_marketplace import APP_ID, BUYER_TID, OTHER_TID, OUR_TID, SITE_APP, FakeAPI  # noqa: E402
from test_ob1_getting_started_guide import _consent_link, subscribed_landing  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "fabric_backend" / "static"


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def subs():
    return mp.Subscriptions(mp.MemoryStore())


def _guide(api, subs, monkeypatch):
    c, page = subscribed_landing(api, subs, monkeypatch)
    state = parse_qs(urlsplit(_consent_link(page.text)).query)["state"][0]
    return c, page, state, {mp.GUIDE_COOKIE: c.cookies.get(mp.GUIDE_COOKIE)}


# ------------------------------------------------------------------ item 1: the return marks step 1 ---------------

def test_microsofts_error_answer_is_not_a_grant(api, subs, monkeypatch, caplog):
    """The failing case: admin_consent=True with an error (the documented error answer). Nothing is marked, the page
    says not granted and offers to try again."""
    _, _, state, cookies = _guide(api, subs, monkeypatch)
    err = {"admin_consent": "True", "error": "consent_required", "state": state, "tenant": BUYER_TID,
           "error_description": "AADSTS65004: The resource owner or authorization server denied the request."}
    assert not mp.consent_granted(err)
    with caplog.at_level(logging.INFO, logger="krusgraph.marketplace"):
        got = mp.consent_return(err, cookies)
    assert got == {"list": mp.TRIAL_WELCOME_PATH, "marked": False}
    assert not subs.tenant(BUYER_TID, cached=False).get("consented")
    assert "step 1 not marked (not_granted)" in caplog.text and BUYER_TID not in caplog.text
    html = pages.consent_done_html(err, guide=got["list"], marked=False)
    assert "<h1>Admin consent was not granted.</h1>" in html and "<code>consent_required</code>" in html
    assert "Admin consent granted" not in html and "Step 1" not in html
    assert '<a class="btn primary" href="/welcome#step-1">Try again from your list</a>' in html
    plain = pages.consent_done_html({"admin_consent": "True", "error": "access_denied"})
    assert "Admin consent was not granted." in plain
    assert re.search(r'<a class="btn primary" href="https://login\.microsoftonline\.com/organizations/adminconsent\?client_id=[^"]+'
                     r'redirect_uri=[^"]+consent%2Fdone">Try again</a>', plain)                      # /start's own link


def test_state_marks_its_tenant_case_insensitively_and_without_a_tenant(api, subs, monkeypatch, caplog):
    _, _, state, _ = _guide(api, subs, monkeypatch)
    with caplog.at_level(logging.INFO, logger="krusgraph.marketplace"):
        assert mp.consent_return({"admin_consent": "True", "tenant": OTHER_TID, "state": state}) == \
            {"list": "", "marked": False}
        assert "(tenant_differs)" in caplog.text
        got = mp.consent_return({"admin_consent": "true", "tenant": BUYER_TID.upper(), "state": state})
    assert got == {"list": mp.WELCOME_PATH, "marked": True} and subs.tenant(BUYER_TID, cached=False)["consented"] is True
    assert "step 1 marked (state)" in caplog.text and BUYER_TID not in caplog.text and state not in caplog.text
    subs2 = mp.Subscriptions(mp.MemoryStore())
    _, _, state2, _ = _guide(FakeAPI(), subs2, monkeypatch)
    assert mp.consent_returned({"admin_consent": "True", "state": state2}) == mp.WELCOME_PATH   # no tenant named


def test_without_a_usable_state_the_guide_cookie_marks_step_one(api, subs, monkeypatch, caplog):
    """Microsoft brings no state back (or one that does not verify): the browser that opened the guide carries its
    signed cookie on the redirect (SameSite=Lax, a top-level GET), and that tenant's step 1 is marked."""
    _, _, _, cookies = _guide(api, subs, monkeypatch)
    assert cookies[mp.GUIDE_COOKIE]
    with caplog.at_level(logging.INFO, logger="krusgraph.marketplace"):
        assert not mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID})                 # no state, no cookie
        assert "(no_state)" in caplog.text
        assert not mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID}, {mp.GUIDE_COOKIE: "forged.x"})
        assert not mp.consent_returned({"admin_consent": "True", "tenant": OTHER_TID}, cookies)       # another tenant
        assert "(cookie_other_tenant)" in caplog.text
        assert not mp.consent_returned({"admin_consent": "True", "state": "mp.forged.AAAA", "tenant": OTHER_TID}, cookies)
        assert not subs.tenant(BUYER_TID, cached=False).get("consented")
        assert mp.consent_returned({"admin_consent": "True", "state": "mp.forged.AAAA", "tenant": BUYER_TID},
                                   cookies) == mp.WELCOME_PATH
    assert subs.tenant(BUYER_TID, cached=False)["consented"] is True and "step 1 marked (cookie)" in caplog.text
    assert BUYER_TID not in caplog.text


def test_a_store_failure_still_renders_and_names_the_list(api, subs, monkeypatch, caplog):
    _, _, state, _ = _guide(api, subs, monkeypatch)

    def broken(*a, **k):
        raise mp.MarketplaceError("the store is down")
    monkeypatch.setattr(subs, "mark_progress", broken)
    with caplog.at_level(logging.INFO, logger="krusgraph.marketplace"):
        got = mp.consent_return({"admin_consent": "True", "tenant": BUYER_TID, "state": state})
    assert got == {"list": mp.TRIAL_WELCOME_PATH, "marked": False} and "(store_failed)" in caplog.text
    html = pages.consent_done_html({"admin_consent": "True"}, guide=got["list"], marked=False)
    assert "Step 1 could not be marked just now" in html and 'href="/welcome#step-1"' in html
    assert '<a class="btn primary" href="/' in html.split('id="next"', 1)[1] and "app.fabric.microsoft.com" not in html


def _built(monkeypatch):
    for k, v in (("KRUSGRAPH_MARKETPLACE", "1"), ("KRUSGRAPH_MARKETPLACE_TENANT_ID", OUR_TID),
                 ("KRUSGRAPH_MARKETPLACE_CLIENT_ID", APP_ID), ("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "x")):
        monkeypatch.setenv(k, v)
    return TestClient(server.build_app(), base_url="https://testserver")


def test_consent_done_route_passes_the_cookie_and_tells_the_truth(monkeypatch):
    c = _built(monkeypatch)
    seen = []
    monkeypatch.setattr(mp, "consent_return", lambda params, cookies: seen.append((dict(params), dict(cookies)))
                        or {"list": mp.WELCOME_PATH, "marked": True})
    r = c.get("/consent/done", params={"admin_consent": "True", "tenant": BUYER_TID},        # no state: the cookie
              headers={"cookie": f"{mp.GUIDE_COOKIE}=sealed"})
    assert r.status_code == 200 and seen and seen[0][1] == {mp.GUIDE_COOKIE: "sealed"}
    assert "Step 1 of your getting-started list is marked done" in r.text
    assert re.search(r'<a class="btn primary" href="(/mcp/connect|/start#step-3)">Connect your AI assistant</a>', r.text)
    plain = c.get("/consent/done", params={"admin_consent": "True", "tenant": BUYER_TID})    # /start's own link
    assert len(seen) == 1 and "getting-started list" not in plain.text
    assert '<a class="btn primary" href="/start#step-3">Connect to my Fabric</a>' in plain.text     # unchanged
    err = c.get("/consent/done", params={"admin_consent": "True", "error": "consent_required"})
    assert "Admin consent was not granted." in err.text and "Admin consent granted" not in err.text


# ------------------------------------------------------------------ item 2: from the guide, the assistant first ---

@pytest.mark.parametrize("registration", ["", "1"])
def test_from_the_guide_the_assistant_is_the_way_in_and_fabric_is_one_plain_line(monkeypatch, registration):
    """The founder's decision of 9 December 2026: while Krusgraph for Fabric is published per tenant on request, a buyer
    sent straight to Fabric would not find the item, so the assistant comes first and Fabric follows in one line."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    html = pages.consent_done_html({"admin_consent": "True", "tenant": BUYER_TID}, guide="/marketplace/welcome")
    nxt = html.split('id="next"', 1)[1].split("</section>", 1)[0]
    w = mp._ways()
    ctas = re.search(r'<div class="ctas">(.*?)</div>', nxt, re.S).group(1)
    assert ctas.startswith(f'<a class="btn primary" href="{w["assistant"]}">Connect your AI assistant</a>')
    assert 'data-copy-text="Start Krusgraph">Copy the words</button>' in ctas
    assert f"<code>{w['address']}</code>" in nxt and "<code>Start Krusgraph</code>" in nxt
    assert "<code>start Krusgraph with the sample</code>" in nxt
    assert ("GitHub Copilot" in nxt) is bool(registration)
    fabric = nxt.split('id="fabric-next"', 1)[1].split("</p>", 1)[0]
    assert "public preview" in fabric and "published to an\norganisation's tenant on request" in fabric
    assert f'href="{mp.FABRIC_ADMIN_TUTORIAL}"' in fabric
    assert "app.fabric.microsoft.com" not in html and "Step 1 of your getting-started list is marked done" in html
    assert nxt.index("Connect your AI assistant") < nxt.index('id="fabric-next"')
    words = re.sub(r"<[^>]+>", " ", nxt).lower()                                    # no time or claim words
    assert not re.search(r"\b(seconds?|minutes?|instantly|quickly|certified|endorsed|guarantee[sd]?)\b", words)


def test_step_two_puts_the_assistant_first_and_says_how_fabric_is_published(api, subs, monkeypatch):
    c, page, _, _ = _guide(api, subs, monkeypatch)
    step2 = page.text.split('<li id="step-2">', 1)[1].split('<li id="step-3">', 1)[0]
    assert step2.index("<h4>With your AI assistant</h4>") < step2.index("<h4>In Microsoft Fabric</h4>")
    assert '<button type="submit" class="btn primary">Connect your assistant</button>' in step2
    fabric = step2.split("<h4>In Microsoft Fabric</h4>", 1)[1]
    assert '<button type="submit" class="btn secondary">Add the Krusgraph item</button>' in fabric
    assert "public preview" in fabric and f'href="{mp.FABRIC_ADMIN_TUTORIAL}"' in fabric
    assert step2.count('class="btn primary"') == 1
    assert "form-action 'self';" in page.headers["content-security-policy"]


# ------------------------------------------------------------------ item 3: the steps never overlap ---------------

def test_guide_css_overrides_the_sites_step_picker_grid():
    """site.css styles .guide-steps as the chat's four-column step picker; on the Marketplace pages (site.css, then
    oauth.css) the guide's steps are one list, one step under the other."""
    site = (STATIC / "site.css").read_text(encoding="utf-8")
    oauth = (STATIC / "oauth.css").read_text(encoding="utf-8")
    assert ".guide-steps{" in site and "grid-template-columns:repeat(4" in site      # the collision this guards
    rule = re.search(r"\.oauth \.guide-steps \{([^}]*)\}", oauth).group(1)
    assert "display: block" in rule and "list-style: decimal" in rule
    assert re.search(r"\.oauth \.guide \{[^}]*background: none", oauth)
    assert "minmax(min(15rem, 100%), 1fr)" in oauth
    assert "/static/site.css" in mp._page("x", "").body.decode().split("/static/oauth.css")[0]   # oauth.css comes last


CHROMIUM = os.environ.get("PLAYWRIGHT_CHROMIUM") or ""


def _playwright() -> bool:
    if not shutil.which("node"):
        return False
    return subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="node + playwright not available")
def test_guide_steps_do_not_overlap_in_a_browser(tmp_path):
    """The founder's window: about 1400 px wide, deviceScaleFactor 1; also a laptop and a phone width."""
    body = mp.guide_html(BUYER_TID, {"way_chosen": True}, "c", SITE_APP, "mp.s")
    doc = tmp_path / "guide.html"
    doc.write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="{(STATIC / 'site.css').as_uri()}"><link rel="stylesheet" href="{(STATIC / 'oauth.css').as_uri()}">
</head><body class="oauth"><main class="wrap"><h1>Get started</h1>{body}</main></body></html>""", encoding="utf-8")
    script = tmp_path / "measure.js"
    script.write_text("""const { chromium } = require('playwright');
(async () => {
  const [file, exe] = process.argv.slice(2);
  const b = await chromium.launch(exe ? { executablePath: exe } : {});
  const out = {};
  for (const w of [1400, 1024, 390]) {
    const p = await b.newPage({ viewport: { width: w, height: 900 }, deviceScaleFactor: 1 });
    await p.goto(file);
    out[w] = await p.evaluate(() => {
      const r = e => e.getBoundingClientRect();
      const steps = [...document.querySelectorAll('.guide-steps > li')].map(r);
      const cards = [...document.querySelectorAll('.guide-card')].map(c => [r(c), r(c.closest('li'))]);
      return { steps: steps.map(s => [s.left, s.top, s.right, s.bottom]),
               cardsInside: cards.every(([c, li]) => c.left >= li.left - 1 && c.right <= li.right + 1),
               scroll: document.documentElement.scrollWidth <= window.innerWidth };
    });
    await p.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})();""", encoding="utf-8")
    env = os.environ.copy()
    npm_root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() if shutil.which("npm") else ""
    if npm_root:
        env["NODE_PATH"] = os.pathsep.join(x for x in (env.get("NODE_PATH", ""), npm_root) if x)
    out = subprocess.run(["node", str(script), doc.as_uri()] + ([CHROMIUM] if CHROMIUM else []),
                         capture_output=True, text=True, timeout=120, env=env)
    if out.returncode != 0 and "Executable doesn't exist" in out.stderr:
        pytest.skip("no Chromium for Playwright")
    assert out.returncode == 0, out.stderr[-2000:]
    import json
    for width, got in json.loads(out.stdout.strip().splitlines()[-1]).items():
        steps = got["steps"]
        assert len(steps) == 3, width
        for (l1, t1, r1, b1), (l2, t2, r2, b2) in zip(steps, steps[1:]):
            assert b1 <= t2 + 0.5, (width, steps)                     # each step starts below the one before
        assert got["cardsInside"] and got["scroll"], (width, got)
