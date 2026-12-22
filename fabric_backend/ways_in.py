"""Round WAYS1 (21 December 2026): /ways, "Three ways in. The same rules."

One page for a buyer: the three ways in that a subscription through Microsoft Marketplace is about, who each suits,
what each needs and what it does, with a link to the page that already teaches it.

  1. Krusgraph for Fabric          the Krusgraph item in Microsoft Fabric   /docs/tutorials/first-item
  2. Krusgraph for Claude          the hosted MCP server, in MCP clients    /start
  3. The Krusgraph app             the guided chat in the browser (/app)    the app film on the docs' Videos page

Nothing here is a new fact. Who and what each needs for the first two is offering.WAYS (the source of /choose); the
five steps are the ones the docs give ("Two ways in, one plan", the tutorials); the trial sentence is /pricing's own
(TRIAL, kept equal by a test); the independence line is the app film's (pages.APP_FILM_NOTE). No prices: the site has
none (PT1), and Microsoft Marketplace shows them.

The app's availability follows one switch, round APMKT1's: KRUSGRAPH_APP_OPEN, read through guided_app.open_to_all
(since APOPEN1, 22 December 2026, unset or on means open; without guided_app.open_to_all /app has no such switch and
the page says it is closed). Off (the operator closed it again): /app is open only to organisations on
KRUSGRAPH_APP_TENANTS, the site says "closed test: ask to try it", and this page links no /app. On (the default), the
founder's decisions of 21 and 22 December 2026: the app is for everyone who can sign in with a work account, and reading is free there (the plan, the check, the decisions, the dry run, drafts): it finds
the relationships in your data and creates nothing. Creating the Fabric items needs a subscription or a trial.

Round APP2 (22 December 2026): every other public place that speaks of the app follows the same switch through
app_line and app_line_html: the app film on the home page and on the docs' Videos page, /choose and /choose.md, the
docs' "Two ways in, one plan", the docs diagram "What the app reads and builds" and llms.txt. With it on, /app is
linked from this page, /choose and the app film only; never from the main navigation or the footer.

`/choose` stays the comparison of the four products (Lovable and Open Source with them); this page links to it.
"""
from __future__ import annotations

import html
import os

PATH = "/ways"
TITLE = "Three ways in. The same rules."
LINK = "Three ways in"                              # the words of every link to the page
# Round APMKT1's switch (guided_app.OPEN_ENV): /app beyond the allow-list, on by default since APOPEN1

FABRIC_TUTORIAL = "/docs/tutorials/first-item"
FABRIC_ADMIN = "/docs/tutorials/turn-on-krusgraph"
MCP_GUIDE = "/start"
MCP_DOCS = "/docs/get-started/connect"
APP_FILM = "/docs/get-started/videos#app-film"

# /pricing's own sentences (pricing.html, "The free trial"); tests/test_ways1_ways_in.py keeps them equal
TRIAL = ("Every plan starts with a one-month free trial in Microsoft Marketplace. During the trial the plan works in "
         "full and nothing is billed.")
FREE = ("Reading, checks, drafts and dry runs are free without a plan; a plan adds creating items in Microsoft Fabric. "
        "Prices and plans are shown in Microsoft Marketplace.")
ONE_ON = ("One subscription through Microsoft Marketplace covers creating in all three ways in, for your organisation. "
          "Finding the relationships in your data is free in the Krusgraph app, for everyone who can sign in.")
ONE_OFF = ("One subscription through Microsoft Marketplace covers Krusgraph for Fabric and the MCP server, for your "
           "organisation. The Krusgraph app is in a closed test and is opened per organisation on request.")
APP_ON = ("Find the relationships in your data for free in the app; create the Fabric items with a subscription or a "
          "trial.")
APP_OFF = "In a closed test: opened per organisation on request."
# APP2 (22 December 2026): the words every other public place says about the app, so the site follows one switch.
# On: OPEN_LINE and APP_ON, and those places that link the app (this page, /choose and the app film) link /app.
# Off: CLOSED_LINE (the app film keeps its own "closed test: ask to try it" with the mail link), and nothing links /app.
OPEN_LINE = "The Krusgraph app is open to everyone who signs in with a Microsoft work account."
CLOSED_LINE = "The Krusgraph app is in a closed test: it is opened per organisation on request."
OPEN_LINK = "Open the Krusgraph app"
# The app film (APFILM1) was made during the closed test, and its last lines say so in the voice, the burned-in captions
# and the transcript; with the switch on, the line under the film says that before what holds now.
FILM_THEN = "The film's last lines are from the closed test."
SHORT_ON = ("open to everyone who signs in with a Microsoft work account: finding the relationships is free, creating "
            "the Fabric items needs a subscription or a trial")
SHORT_OFF = "in a closed test, opened per organisation on request"

# the app film's independence line (pages.APP_FILM_NOTE ends with it; a test keeps it so)
INDEPENDENT = "Krusgraph is independent and not a Microsoft product."

# The same in all three (DOCS.md, "Two ways in, one plan": what the checks do, who decides)
SAME = (
    ("The plan", "Krusgraph reads your tables and proposes keys and links by fixed rules. Each one names the rule that "
                 "found it; a column that could mean two things is reported, not guessed."),
    ("The counted check", "Each key and each link is counted on your rows: empty values, duplicates, references with no "
                          "matching row, and totals that would double in a join."),
    ("Your decisions", "What the counts leave open is yours to accept or reject, with the rule and the count next to it."),
    ("The dry run", "Before anything is created you see what would be built, item by item, by name."),
    ("Create, only after you confirm", "Nothing is created until you have said yes to those names. Nothing is deleted."),
)
CONTINUE = ("Start in one, continue in another. The same tables give the same plan in all three, and what any of them "
            "built is an ordinary Fabric item in your own workspace.")


def app_open() -> bool:
    """APMKT1's switch, read on every request: guided_app.open_to_all (KRUSGRAPH_APP_OPEN unset or on), so this page
    and /app cannot disagree. Before APMKT1 is merged /app has no switch and is closed, and so is this answer."""
    from . import guided_app
    theirs = getattr(guided_app, "open_to_all", None)
    return bool(theirs()) if theirs is not None else False


def app_linked() -> bool:
    """APP2: /app may be linked: the switch is on and this server signs people in to /app (guided_app.served), so no
    page links the site's 404."""
    from . import guided_app
    return app_open() and guided_app.served()


def app_line() -> str:
    """APP2: the app's availability in one plain sentence or two, for pages that do not link /app (the docs, llms.txt)."""
    return f"{OPEN_LINE} {APP_ON}" if app_open() else CLOSED_LINE


def film_line() -> str:
    """APP2: the line under the app film in the docs' Markdown (no link: /docs.md links no /app)."""
    return f"{FILM_THEN} {app_line()}" if app_open() else "The Krusgraph app is in a closed test: ask to try it."


def app_short() -> str:
    """APP2: the same in a clause, for a line that names the app (llms.txt, the docs diagram's label)."""
    return SHORT_ON if app_open() else SHORT_OFF


def app_line_html(film: bool = False) -> str:
    """APP2: the same as HTML for the places that may link /app (this page's entries, /choose, the app film). On: the
    sentences and a link to /app. Off: no link to /app; the app film keeps APFILM1's mail link to ask for the test."""
    from .guided_app import PATH as APP
    if app_open():
        then = f"{FILM_THEN} " if film else ""
        link = f' <a href="{APP}">{_t(OPEN_LINK)}</a>.' if app_linked() else ""
        return f'{_t(then + app_line())}{link}'
    if film:
        from .pages import _vars
        contact = _e(_vars()["CONTACT"])
        return f'The Krusgraph app is in a closed test: <a href="mailto:{contact}?subject=The%20Krusgraph%20app">ask to try it</a>.'
    return _e(CLOSED_LINE)


def _e(s: str) -> str:
    return html.escape(s, quote=True)


def _t(s: str) -> str:
    return html.escape(s, quote=False)


def ways() -> list[dict]:
    """The three ways, in the order a buyer meets them. The first two take who and needs from offering.WAYS."""
    from . import offering as o
    from .guided_app import PATH as APP
    fabric, claude = o.way("fabric"), o.way("claude")
    on = app_open()
    app_needs = ["A browser and a Microsoft work account",
                 "To read your own tables: access to a Fabric workspace on a capacity (the sample shop in the app reads "
                 "no Fabric)",
                 "Your Entra admin's consent for Krusgraph's Entra app, once (the same consent as for the MCP server)",
                 "To create the Fabric items: a subscription or a trial through Microsoft Marketplace, for your organisation" if on else
                 "Your organisation opened for the app: it is in a closed test, opened per organisation on request"]
    return [
        {"key": "fabric", "colour": "sage", "name": fabric["name"], "what": "The Krusgraph item in Microsoft Fabric",
         "who": "Data engineers, analytics engineers and Power BI developers who work in Microsoft Fabric and do not "
                "want an AI chat.",
         "needs": list(o.val(fabric, "needs")),
         "does": "Five steps in Fabric's own editor: Your data, Check, Decide, Dry run and Create. It uses no AI model.",
         "status": o.PREVIEW,
         "links": [(FABRIC_TUTORIAL, "Tutorial: your first Krusgraph item"),
                   (FABRIC_ADMIN, "For administrators: turn on Krusgraph")]},
        {"key": "mcp", "colour": "lav", "name": claude["name"], "what": o.val(claude, "short"),
         "who": o.val(claude, "who"),
         "needs": list(o.val(claude, "needs")),
         "does": "You ask in your own words, and the assistant calls Krusgraph's tools: reading, the plan, the counted "
                 "check, drafts, dry runs and, after your yes, creating. The AI model writes the conversation; the "
                 "keys, the links and the counts come from the rules.",
         "status": o.val(claude, "status"),
         "links": [(MCP_GUIDE, "The set-up guide"), (MCP_DOCS, "Connect, in the docs")]},
        {"key": "app", "colour": "coral", "name": "The Krusgraph app", "what": "The guided chat in your browser",
         "who": "Analysts and business users who have a browser and a work account, and want to be led one step at a "
                "time with buttons.",
         "needs": app_needs,
         "does": "The same path as a chat with buttons: your workspace, source and schema, the check, Decide and the dry "
                 "run. It finds the relationships in your data and creates nothing on its own: Create comes after a "
                 "confirm that lists each item by name. No AI model writes its answers.",
         "status": APP_ON if on else APP_OFF,
         "links": ([(APP, OPEN_LINK)] if app_linked() else []) + [(APP_FILM, "Film: the Krusgraph app")]},
    ]


def cards_html() -> str:
    from .pages import _vars
    contact = _e(_vars()["CONTACT"])
    out = []
    for w in ways():
        needs = "".join(f"<li>{_e(n)}</li>" for n in w["needs"])
        links = "".join(f'<a class="btn {"primary" if i == 0 else "ghost"} small" href="{_e(h)}">{_e(t)}</a>'
                        for i, (h, t) in enumerate(w["links"]))
        ask = ""
        if w["key"] == "app" and not app_open():          # the site's own words for the closed test (APFILM1)
            ask = (f'<a class="btn ghost small" href="mailto:{contact}?subject=The%20Krusgraph%20app">Ask to try it</a>')
        out.append(
            f'<section class="card soft way-card way-{w["key"]}" id="{w["key"]}" aria-labelledby="way-{w["key"]}-h" '
            f'style="border-top:4px solid var(--{w["colour"]})">\n'
            f'  <p class="eyebrow">{_e(w["what"])}</p>\n'
            f'  <h2 class="h3" id="way-{w["key"]}-h">{_e(w["name"])}</h2>\n'
            f'  <h3 class="way-label">Who it suits</h3>\n  <p>{_e(w["who"])}</p>\n'
            f'  <h3 class="way-label">What you need</h3>\n  <ul class="muted plain-list">{needs}</ul>\n'
            f'  <h3 class="way-label">What it does</h3>\n  <p>{_e(w["does"])}</p>\n'
            f'  <p class="muted tiny way-status">{_e(w["status"])}</p>\n'
            f'  <p class="ctas">{links}{ask}</p>\n</section>')
    return '<div class="grid-3 ways-cards">\n' + "\n".join(out) + "\n</div>"


def same_html() -> str:
    items = "".join(f"<li><strong>{_e(t)}.</strong> {_e(d)}</li>" for t, d in SAME)
    return f'<ol class="ways-same">{items}</ol>\n<p class="muted">{_e(CONTINUE)}</p>'


def one_line() -> str:
    return ONE_ON if app_open() else ONE_OFF


def page_vars() -> dict[str, str]:
    return {"WAYS_CARDS": cards_html(), "WAYS_SAME": same_html(), "WAYS_ONE": _e(one_line()), "WAYS_TRIAL": _e(TRIAL),
            "WAYS_FREE": _e(FREE), "WAYS_INDEPENDENT": _e(INDEPENDENT)}


def entry_html(where: str) -> str:
    """The short entry on the home page and on /pricing: one sentence and the link. No prices. /pricing says "in
    Microsoft Fabric", never "the Krusgraph item" or the Fabric word for it (tests/test_n177_offering.py), so the entry does too."""
    line = (f'{_e(one_line())} <a href="{PATH}">{_e(LINK)}</a>: Krusgraph in Microsoft Fabric, the MCP server '
            f'in your AI assistant and the Krusgraph app in the browser.')
    if where == "home":
        return (f'<section class="wrap ways-entry" id="ways-in" aria-labelledby="ways-in-h" style="padding-top:0">\n'
                f'  <div class="card soft"><h2 id="ways-in-h" class="h3">{_e(TITLE)}</h2>\n'
                f'  <p class="muted" style="margin-bottom:0">{line}</p></div>\n</section>')
    return f'<p class="pricing-ways" id="ways-in">{line}</p>'
