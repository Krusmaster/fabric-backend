"""n149: the home page and /check lead with the problem (the UX review of 7 November 2026, desktop and 375 px).

One primary and one secondary way in with the same labels everywhere ("Check my tables" for /check, "Connect to my
Fabric" for /start), the client chooser on /start, one guided-demo
button after the total that doubles, the test status said once by the tools list, a card after a /check result that
leads to /start, a jump to step 3 on /start for people coming from /check, and the blog in the main navigation.

n154 (the founder's feedback of 8 November 2026) put the replay back in the hero, above the small before and after, and
the floating demo button back on the home page and /check (tests/test_n154_replay_and_widget.py)."""
import json
import re
import subprocess

import pytest

from fabric_backend import pages
from fabric_backend.discovery import PUBLIC_PAGES
from tests.test_site import client  # noqa: F401  (the site's test client)
from test_browser import CHROMIUM, ROOT, _playwright_available, site  # noqa: F401

CHECK, CONNECT = "Check my tables", "Connect to my Fabric"
ARTICLE = "/blog/fabric-totals-double-after-join"


def _buttons(html):
    return re.findall(r'<a class="btn [^"]*" href="([^"#?]+)(?:#[^"]*)?">([^<]+)</a>', html)


def test_the_labels_are_constants_the_pages_render():
    assert (pages.CHECK_LABEL, pages.CONNECT_LABEL) == (CHECK, CONNECT)


@pytest.mark.parametrize("path", ["/", "/check", "/pricing"])
def test_the_two_ways_in_have_one_label_each(client, path):
    html = client.get(path).text
    main = html[html.index("<main"):html.index("</main>")]
    buttons = _buttons(main)
    assert ("/check", CHECK) in buttons or path == "/check"                       # /check itself has no button to /check
    assert ("/start", CONNECT) in buttons or ("/start", CONNECT + " →") in buttons
    for href, text in buttons:
        if href == "/check":
            assert text == CHECK, (path, text)
        if href == "/start":
            assert text.rstrip(" →") == CONNECT, (path, text)
    nav = re.search(r'<nav id="site-nav".*?</nav>', html, re.S).group(0)
    assert f'<a href="/check"{" aria-current=page" if path == "/check" else ""}>{CHECK}</a>' in nav
    foot = re.search(r'<nav class="footer-links".*?</nav>', html, re.S).group(0)
    assert f'<a href="/check">{CHECK}</a>' in foot and f'<a href="/start">{CONNECT}</a>' in foot and "#connect" not in foot


def test_the_hero_says_the_problem_and_shows_the_small_before_and_after(client):
    html = client.get("/").text
    hero = re.search(r'<section class="hero">.*?</section>', html, re.S).group(0)
    assert "<h1>Loose notes in. Checked connections out.</h1>" in hero                                  # HERO1
    assert ('<p class="lede">Krusgraph works out how your Fabric tables belong together, and counts it against your rows '
            'before anything is built.</p>') in hero
    ctas = re.search(r'<div class="ctas hero-ctas" id="connect">(.*?)</div>', hero, re.S).group(1)
    from fabric_backend.offering import MARKETPLACE_LISTING_URL
    # HERO1: one primary button; HOME2: the Marketplace listing beside it, no "Connect to my Fabric"
    assert _buttons(ctas) == [("/check", CHECK)] and "<details" not in ctas and 'href="/start"' not in ctas
    assert f'<a class="btn ghost" href="{MARKETPLACE_LISTING_URL}" rel="noopener">Krusgraph on Microsoft Marketplace</a>' in ctas
    # n196: the small before and after left the home page; the film is directly under the buttons, then (YT1) the
    # YouTube film where the replay was; the replay is on the docs page "What you can ask"
    assert 'class="ba-mini"' not in html
    assert hero.index("hero-ctas") < hero.index('id="film"') < hero.index('id="demo-film"')
    assert '<figure class="session"' not in html and 'class="wrap replay"' not in html


def test_no_guided_demo_card_or_total_that_doubles_on_the_home_page(client):
    # HOME2: the founder took both boxes off the home page; the guided demo stays on /check
    html = client.get("/").text
    main = html[html.index("<main"):html.index("</main>")]
    assert not re.search(r'<a class="btn [^"]*" href="/check\?example=sample&amp;guide=1">Try the guided demo</a>', main)
    assert 'id="example"' not in main and 'id="demo"' not in main and "The order total, doubled" not in main


@pytest.mark.parametrize("path", ["/", "/check", "/use-cases", "/docs", "/pricing", "/start"])
def test_the_floating_demo_button_is_on_the_home_page_check_and_deeper_pages(client, path):
    assert 'class="kgc-launch"' in client.get(path).text          # n154: back on / and /check


def test_the_status_is_said_once_by_the_tools_list(client):
    """n183: the home page says the status once, in one line linking the test status per tool; the long status (the
    live run, experimental tools) is in the docs."""
    html = client.get("/").text
    main = html[html.index("<main"):html.index("</main>")]
    pitch = main[:main.index('id="offering"')]                 # the hub further down keeps its own sources' status
    for word in ("xperimental", "Tested end to end on", "created live", "session-status", "status-tag"):
        assert word not in pitch, word
    assert "Tested end to end on" not in main
    # n196: the one status line moved from the home page to the footer of every page
    assert "home-status" not in main
    foot = html[html.index('<footer class="site-footer">'):]
    assert re.findall(r'<a href="/docs#tool-reference">The tools</a>', foot) and foot.count("is a preview service") == 1   # n234


def test_the_client_chooser_is_on_start_in_the_step_that_adds_the_connector(client):
    """CN1: the chooser on /start became the guide's client picker; the Claude tab carries #step-3, and the IT box the
    consent link and an e-mail to copy (the note to the admin, with a subject)."""
    home, start = client.get("/").text, client.get("/start").text
    assert "data-connect" not in home and "connect-pop" not in home
    claude = start.split('id="claude"', 1)[1].split('id="cursor"', 1)[0]
    assert 'id="step-3"' in claude and '<code id="mcp-url">' in claude and "Add custom connector" in claude
    it = start.split('id="it-admin"', 1)[1].split("</details>", 1)[0]
    assert "Grant admin consent in Entra" in it and 'href="#it-email"' in it      # ONB1: the e-mail is step 2 at the top
    assert "Copy the message" in start.split('id="it-email"', 1)[1].split('id="first-check"', 1)[0]


def test_start_has_no_check_line_and_no_what_you_need_box_and_step_3_still_works(client):
    """n234: the founder marked the /check line and the What you need box for removal (12 November 2026). The
    requirements stay in the steps a user meets before failing (admin approval in step 1, a workspace on a capacity in
    step 2, the work account in step 3), and #step-3 still opens the step that adds the connector."""
    html = client.get("/start").text
    hero = re.search(r'<section class="hero wrap".*?</section>', html, re.S).group(0)
    assert "Coming from /check?" not in html and "start-from-check" not in html
    assert "start-needs" not in html and "What you need</summary>" not in html
    assert 'id="step-3"' in html and "Add a custom connector" in html            # CN1: the Claude tab's step 2
    steps = html.split('id="guide"', 1)[1].split('<details id="access"', 1)[0]           # CN1: the guide
    assert "admin" in steps and "capacity" in steps and "Microsoft work account" in steps
    assert "start-from-check" not in CSS_TEXT() and "start-needs" not in CSS_TEXT()


def CSS_TEXT() -> str:
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")


def test_check_offers_the_live_lakehouse_after_a_result(client):
    html = client.get("/check").text
    result = html[html.index('id="check-result"'):html.index("</section>\n\n<section", html.index('id="check-result"'))]
    card = re.search(r'<div class="card soft check-live" id="check-live">(.*?)\n  </div>', result, re.S).group(1)
    assert "Run the same check on your live lakehouse" in card and f'<a class="btn primary" href="/start">{CONNECT} →</a>' in card
    assert "Microsoft work account" in card and "admin approves" in card and 'href="/it"' in card
    assert ' hidden>' in html[html.index('id="check-result"') - 80:html.index('id="check-result"') + 80]   # shown with a result


def test_the_check_footer_has_a_text_link_to_run_locally_and_no_demo_button(client):
    html = client.get("/check").text
    foot = html[html.index('id="check-next-h"'):html.index("</section>", html.index('id="check-next-h"'))]
    assert '<a href="/local">Run it locally</a>' in foot and 'class="btn' not in foot.split("/local")[0][-60:]
    assert not re.search(r'<a class="btn[^"]*" href="/check\?example=sample', foot)


@pytest.mark.parametrize("path", PUBLIC_PAGES)
def test_blog_is_in_the_main_navigation(client, path):
    nav = re.search(r'<nav id="site-nav".*?</nav>', client.get(path).text, re.S).group(0)
    assert re.search(r'<a href="/blog"( aria-current=page)?>Blog</a>', nav), path


def test_the_article_is_linked_from_the_home_page_and_the_check_example(client):
    home = client.get("/").text
    assert 'id="example"' not in home and "Read the full walkthrough" not in home      # HOME2: the box left the home page
    check = client.get("/check").text
    examples = check[check.index('class="check-examples"'):check.index('class="check-box"')]
    assert 'data-example="sample"' in examples and f'href="{ARTICLE}"' in examples.split("</div>", 1)[1] and "A total that doubles" in examples
    assert client.get("/join-validation").status_code == 404          # no such page; nothing to link there
    assert client.get(ARTICLE).status_code == 200
    assert "/blog</loc>" in client.get("/sitemap.xml").text and ARTICLE + "</loc>" in client.get("/sitemap.xml").text
    llms = client.get("/llms.txt").text
    assert "/blog)" in llms and ARTICLE in llms


@pytest.mark.parametrize("path", ["/docs", "/pricing"])               # n196: the home page's data line moved to /docs
def test_the_self_hosting_wording_is_n146s(client, path):
    from tests.test_site import DATA_STAYS
    html = client.get(path).text
    assert DATA_STAYS in html and "everything in your tenant" not in html.lower() and "stays in your tenant" not in html.lower()


@pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")
def test_in_a_browser_check_puts_the_drop_area_first_on_a_phone(site):
    out = subprocess.run(["node", str(ROOT / "tests" / "n149_browser.js"), site] + ([CHROMIUM] if CHROMIUM else []),
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["errors"] == []
    phone = r["check375"]
    assert phone["drop"] < phone["priv"] < phone["examples"] and phone["columns"] == 2 and phone["wide"] <= 375, phone
    desk = r["check1280"]
    assert desk["wide"] <= 1280, desk
    for w in ("375", "1280"):
        assert r["home" + w]["pill"] is True and r["home" + w]["wide"] <= int(w) and r["home" + w]["film"], r["home" + w]
