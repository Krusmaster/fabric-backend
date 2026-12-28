"""CLEAN1 (28 December 2026, experimental): the calm /app page, behind KRUSGRAPH_APP_CLEAN. Off by default.

The founder, testing /app: take the site's menu away while a person works in the app, and let the chat run the whole
way up and down. With the switch on, the signed-in /app page (only that page) changes its frame, not what it does:

- a slim bar in place of the site's header and the chat's own head: the logo (to the start page), the two state pills,
  the sentence that nothing is written to Fabric until the person confirms, Help, the theme button and an account menu
  (who is signed in, Sign out, the few site links still worth having, the legal links, and the footer's small print);
- no footer and, from the point where the window is tall enough, no page scroll: the chat fills the window from the bar
  to the bottom, with the next choices right under the latest answer and one box at the bottom to type a choice in;
- beside it the map: the drawing first and large, the seven stages as one slim row that opens on a click, and a button
  that hides the map (kept for the browser's session).

How: guided_app.page_html builds the page as before, and `apply` moves its parts: the same ids, the same scripts and
the same words, so app.js, app_say.js, agent.js and studio.js run unchanged in it. static/clean/clean.css lays it out and
static/clean/clean.js adds the few things a stylesheet cannot do. It reads nothing, keeps nothing on the server and
sends no request. Off, the page is byte for byte as before and the two files are the site's 404. The audit
(KRUSGRAPH_AUDIT), the Clean up view (KRUSGRAPH_SWEEP) and "My data is not in Fabric yet" (KRUSGRAPH_OUTSIDE_FABRIC)
put parts of their own above or below the chat: with one of them on the page scrolls as a page (`fits`).
"""
from __future__ import annotations

import hashlib
import html
import os
import re

ENV = "KRUSGRAPH_APP_CLEAN"
ON = ("1", "true", "yes", "on")
STATIC_SUB = "clean"                    # fabric_backend/static/clean/: pages.asset_version hashes the top-level files only
NEW_TAB = ' target="_blank" rel="noopener"'
NEW_TAB_WORDS = '<span class="visually-hidden"> (opens in a new tab)</span>'
SAY = "Or type a choice"

_HEADER = re.compile(r'<header class="site-header">.*?</header>', re.S)
_FOOTER = re.compile(r'<footer class="site-footer">.*?</footer>', re.S)
_HEAD = re.compile(r'    <div class="app-head">.*?</form>\n    </div>\n', re.S)
_PILLS = re.compile(r'<div class="app-phase-row">.*?</span></span></div>', re.S)
_TALK = re.compile(r'(    <ol class="app-log".*?</ol>\n    <div class="app-input"[^>]*></div>\n)', re.S)
_SMALL = re.compile(r'<p class="muted(?: tiny[^"]*)?">.*?</p>', re.S)


def on() -> bool:
    """KRUSGRAPH_APP_CLEAN, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def fits() -> bool:
    """Whether the chat and the map are all there is, so that they can fill the window."""
    from .guided_audit import on as audit_on
    from .guided_cleanup import on as cleanup_on
    from .outside_fabric import on as outside_on
    return not (audit_on() or cleanup_on() or outside_on())


def version() -> str:
    from .pages import STATIC_DIR
    h = hashlib.sha256()
    for name in ("clean.css", "clean.js"):
        h.update((STATIC_DIR / STATIC_SUB / name).read_bytes())
    return h.hexdigest()[:10]


def initials(name: str) -> str:
    """At most two letters for the account button; a figure is drawn when the name has none."""
    words = [w for w in re.split(r"[\s,]+", name) if w and w[0].isalpha()]
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper() if words else ""


def _link(href: str, text: str) -> str:
    return f'<li><a href="{href}"{NEW_TAB}>{text}{NEW_TAB_WORDS}</a></li>'


def bar_html(name: str, pills: str, small: str) -> str:
    """The bar. The links open in a new tab, so the conversation stays where it is."""
    from . import legal
    from .guided_app import HEADER, LOGOUT
    from .pages import _LOGO, _THEME_BUTTON, _fill, _vars, CONNECT_LABEL
    who = html.escape(name[:80])
    face = html.escape(initials(name)) or ('<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="8.5" r="3.8" '
                                           'fill="currentColor"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0z" fill="currentColor"/></svg>')
    letters = html.escape(initials(name))        # what is seen stands in the name too, for a person who speaks it
    label = (letters + ", account and links" if letters else "Account and links") + (": " + who if who else "")
    v = _vars()
    return f"""<header class="clean-bar">
  <a class="clean-logo" href="/" aria-label="{html.escape(v['PRODUCT_LOWER'])}, the start page">{_LOGO}<span class="wordmark">{html.escape(v['PRODUCT_LOWER'])}</span></a>
  {pills}
  <p class="clean-note">{HEADER}</p>
  <div class="clean-tools">
    <a class="clean-help" href="/docs"{NEW_TAB}>Help{NEW_TAB_WORDS}</a>
    {_THEME_BUTTON}
    <details class="clean-menu" id="clean-menu"><summary aria-label="{label}"><span class="clean-face" aria-hidden="true">{face}</span></summary>
      <div class="clean-panel">
        <p class="clean-who"><span class="muted tiny">Signed in{' as' if who else ''}</span>{f'<strong>{who}</strong>' if who else ''}</p>
        <form method="post" action="{LOGOUT}"><button type="submit" class="btn ghost small">Sign out</button></form>
        <nav aria-label="Links"><ul>
          {_link('/docs', 'Help: the docs').replace('<li>', '<li class="clean-help-too">', 1)}{_link('/support', 'Get help')}{_link('/start', _fill(CONNECT_LABEL))}{_link('/pricing', 'Pricing')}
        </ul></nav>
        <nav aria-label="Legal"><ul class="clean-legal">
          {_link('/privacy', 'Privacy')}{_link('/cookies', 'Cookies')}{_link('/trust', 'Security and data')}{_link('/terms', 'Terms')}{_link('/accessibility', 'Accessibility')}
        </ul></nav>
        <div class="clean-set"><button type="button" class="btn ghost small" data-mascot-toggle aria-pressed="true">Mascots: on</button>
          {legal.cookie_panel_html()}</div>
        <details class="clean-small"><summary>About {html.escape(v['PRODUCT'])}</summary>{small}</details>
      </div>
    </details>
  </div>
</header>"""


def apply(page: str, name: str = "") -> str:
    """The /app page in the calm frame; the page itself while the switch is off, or if a part to move is not there."""
    if not on():
        return page
    header, footer, head, pills, talk = (r.search(page) for r in (_HEADER, _FOOTER, _HEAD, _PILLS, _TALK))
    if not (header and footer and head and pills and talk):
        return page
    title = re.search(r'<h1 id="app-h">(.*?)</h1>', head.group(0)).group(1)
    small = "".join(_SMALL.findall(footer.group(0).split('<nav class="footer-links"')[0]))
    v = version()
    page = page.replace(footer.group(0) + "\n", "", 1).replace(header.group(0), bar_html(name, pills.group(0), small), 1)
    page = page.replace(head.group(0), f'    <div class="app-head clean-head"><h1 id="app-h" class="visually-hidden">{title}</h1></div>\n', 1)
    page = page.replace(talk.group(1), '    <div class="clean-talk" id="clean-talk">\n' + talk.group(1) + "    </div>\n", 1)
    page = page.replace('<form class="app-say" id="app-say" hidden>', '<form class="app-say" id="app-say" data-composer="1" hidden>', 1)
    page = page.replace('<input id="app-say-t" type="text"', f'<input id="app-say-t" type="text" placeholder="{SAY}"', 1)
    page = page.replace('<body class="page-app">', f'<body class="page-app clean{" clean-fit" if fits() else ""}">', 1)
    page = page.replace("\n</head>", f'\n<link rel="stylesheet" href="/static/{STATIC_SUB}/clean.css?v={v}">\n</head>', 1)
    return page.replace("\n</body>", f'\n<script src="/static/{STATIC_SUB}/clean.js?v={v}" defer></script>\n</body>', 1)
