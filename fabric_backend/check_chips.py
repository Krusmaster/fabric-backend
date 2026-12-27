"""CHK1 (15 December 2026, experimental): next-step chips and a sign-in path in /check's guided demo
(/check?example=sample&guide=1), behind KRUSGRAPH_CHECK_CHIPS. Off by default.

With the switch off nothing of this round reaches a visitor: /check is byte for byte as before, its files under
/static/chips/ are the site's 404, and pages.asset_version does not change (it hashes the top-level static files only;
the chips' files have their own ?v=, as the studio view's do, guided_studio.studio_version).

With the switch on, /check gains three things, and only these:

- the stylesheet /static/chips/chips.css in the head;
- a hidden card, "Try this on your own tables", after the preview section, whose one button is a link to /app (the
  signed-in guided chat, which exists already and has its own sign-in; nothing here signs anyone in);
- the script /static/chips/chips.js after check.js.

chips.js adds two to four chips to Onto's guided steps, under its Back and Next buttons, and shows the card once the
guided demo has drawn the Power BI model draft (the dry run of /check: what would be built, made in the browser). A chip
says its own words as the visitor's message, and Onto's answer is copied from what the page already shows from the
engine's result: the keys and their rules, the relationship marked on the map, the suggestion's counts, Ask Onto's
answer about the doubled total, the model draft's description. The script holds no count and no word about a key or a
link of its own; a chip whose answer is not on the page is not shown. It makes no request: /check's policy
(connect-src 'none') is unchanged, and the script is a file from this site, not an inline one.
"""
from __future__ import annotations

import hashlib
import os

ENV = "KRUSGRAPH_CHECK_CHIPS"
ON = ("1", "true", "yes", "on")
STATIC_SUB = "chips"                    # fabric_backend/static/chips/: pages.asset_version hashes the top-level files only

CARD_TITLE = "Try this on your own tables"
CARD_LINE = ("Sign in with your Microsoft work account to read your own Fabric workspace. "
             "Nothing is built until you confirm.")
CARD_BUTTON = "Sign in with Microsoft"
CARD_HREF = "/app"                      # the signed-in guided chat (guided_app.py); its own Entra sign-in

# where the parts go in check.html's rendered body: the card before the "Next" card, the script after check.js
CARD_BEFORE = '\n<section class="wrap demo-next"'
SCRIPT_AFTER = '<script type="module" src="/static/check.js'

_V: str | None = None


def on() -> bool:
    """KRUSGRAPH_CHECK_CHIPS, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def chips_version() -> str:
    """Short hash of the chips' own files, for their ?v= (the site's asset_version is not touched by them)."""
    global _V
    if _V is None:
        from .pages import STATIC_DIR
        h = hashlib.sha256()
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def card_html() -> str:
    return (f'<section class="wrap check-own" id="check-own" aria-labelledby="check-own-h" hidden>\n'
            f'  <div class="card soft check-own-card">\n'
            f'    <div><h3 class="h3" id="check-own-h" tabindex="-1">{CARD_TITLE}</h3>\n'
            f'    <p class="muted" id="check-own-line">{CARD_LINE}</p></div>\n'
            f'    <a class="btn primary" id="check-own-go" href="{CARD_HREF}">{CARD_BUTTON}</a>\n'
            f'  </div>\n'
            f'</section>')


def page_parts() -> dict | None:
    """What /check gains while the switch is on; None while it is off, so the page is byte for byte as before. None also
    while /app is closed (KRUSGRAPH_APP_OPEN=off; SWALL2): the card's one button would lead most people to a 404."""
    from .guided_app import open_to_all
    if not (on() and open_to_all()):
        return None
    v = chips_version()
    return {"head": f'<link rel="stylesheet" href="/static/{STATIC_SUB}/chips.css?v={v}">',
            "card": card_html(),
            "script": f'<script src="/static/{STATIC_SUB}/chips.js?v={v}" defer></script>'}


def apply(body: str, head: str) -> tuple[str, str]:
    """/check's rendered body and head with the parts in place, or both unchanged while the switch is off."""
    parts = page_parts()
    if parts is None or CARD_BEFORE not in body or SCRIPT_AFTER not in body:
        return body, head
    body = body.replace(CARD_BEFORE, "\n" + parts["card"] + CARD_BEFORE, 1)
    at = body.index(SCRIPT_AFTER)
    end = body.index("</script>", at) + len("</script>")
    body = body[:end] + "\n" + parts["script"] + body[end:]
    return body, (head + "\n" if head else "") + parts["head"]
