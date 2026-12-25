"""2026-11-29, round CN1: the step-by-step connect guide on /start ({{START_GUIDE}} in page_templates/start.html).

A client picker (Claude, Cursor, VS Code; the hash remembers the choice: /start#cursor), then for each client numbered
steps with one action each: a short sentence, the exact thing to click or paste (with a copy button), a screenshot with
the target ringed in coral where there is a real one, and a line "You should see: ...". Then "Check it works", "For your
IT admin" (admin consent in plain words, the permissions from access.py, the consent link and an e-mail to copy) and "If
something goes wrong" (the first-time errors of the docs, each as what you see and what to do).

The Claude screenshots are the founder's own (26 November 2026), cropped tight with the target ringed and the workspace
names blurred; Cursor and VS Code have no screenshots, only the exact JSON and menu names the docs give. The short film
"Add Krusgraph to Claude" sits at the top of the Claude tab: preload="none", a poster, English captions offered but not on
by default (they are burned in), no autoplay. Every address comes from pages._vars(), so it is the one the docs give.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass

from .errors import WORKSPACE_TYPE_PATH

IMG_DIR = "/static/start/"


@dataclass(frozen=True)
class Shot:
    file: str           # under static/start/
    alt: str
    width: int
    height: int


# The founder's Claude flow, as made by the CN1 crop script (sizes are the files' own; tests/test_cn1_start_guide.py reads them)
SHOTS = {
    "plus": Shot("connect-plus-menu.webp", "Claude's message box with the + menu open; Plugins is ringed in coral.", 740, 350),
    "add": Shot("connect-plugins-add.webp", "The top of Claude's Plugins page; the Add button is ringed in coral.", 367, 124),
    "dialog": Shot("connect-dialog.webp", "Claude's Add custom connector dialog with the name Krusgraph and the "
                   "Krusgraph address filled in; the address field is ringed in coral.", 588, 459),
    "allow": Shot("connect-allow.webp", "Krusgraph's page “Allow Claude to use Krusgraph as you?”; the button "
                  "Allow and sign in with Microsoft is ringed in coral.", 900, 778),
    "microsoft": Shot("connect-sign-in.webp", "Microsoft's permissions page for Krusgraph, here in Swedish, as an "
                      "administrator sees it; the Accept button is ringed in coral.", 440, 890),
    "type": Shot("connect-start-typed.webp", "Claude's message box with “Start Krusgraph” typed in; the box is ringed in "
                 "coral.", 742, 168),
    "card": Shot("connect-start-card.webp", "Krusgraph's start card in Claude, “Step 1 of 5: Your data”, asking which "
                 "workspace to start in; the workspace buttons (names blurred) are ringed in coral.", 840, 575),
}

# The short film, the MF2 pattern (pages.why_film_html)
FILM_MP4 = "/static/media/krusgraph-connect-short.mp4"
FILM_POSTER = "/static/media/krusgraph-connect-short-poster.webp"
FILM_VTT = "/static/media/krusgraph-connect-short.en.vtt"
FILM_LABEL = "Add Krusgraph to Claude: a short film, AI-generated voice and music"
FILM_NOTE = "Made with AI."

CLIENTS = (("claude", "Claude"), ("cursor", "Cursor"), ("vscode", "VS Code"))

# One source for the path in Claude's menus: the docs' Connect section and the home page say the same words
CLAUDE_PATH = "+ → Plugins → Add → Add custom connector"

# What Claude's start question is, word for word, and the sample variant
START_PHRASE = "Start Krusgraph"
SAMPLE_PHRASE = "start Krusgraph with the sample"

EMAIL_SUBJECT = "Approval request: {p} for Microsoft Fabric (admin consent)"


def _e(x: str) -> str:
    return html.escape(x, quote=True)


# pages._vars() reads the environment and the tool status each time (about 0.1 s); one render of the guide reads it once
_CACHE: dict = {}


def _cached(key: str, make):
    if key not in _CACHE:
        _CACHE[key] = make()
    return _CACHE[key]


def _v() -> dict[str, str]:
    from . import pages
    return _cached("vars", pages._vars)


def _reg() -> bool:
    from . import pages
    return _cached("reg", pages._registration_on)


def _consent() -> str:
    from . import pages
    return _cached("consent", pages.consent_link)


def _links() -> dict[str, str]:
    from . import pages
    return _cached("links", pages.connect_links)


def _docs_link(key: str) -> str:
    """CG2: the client's step-by-step page under /docs/connect (connect_guide.docs_link, from the docs' own page list);
    "" while client registration is off, when the docs serve no such page."""
    from . import connect_guide
    return connect_guide.docs_link(key, _cached("tool_pages", connect_guide.tool_pages))


def _img(key: str) -> str:
    s = SHOTS[key]
    return (f'<figure class="cg-shot"><img src="{IMG_DIR}{s.file}" alt="{_e(s.alt)}" width="{s.width}" height="{s.height}" '
            f'loading="lazy" decoding="async"></figure>')


def _copy(text: str, label: str = "Copy") -> str:
    return f'<button type="button" class="btn ghost small" data-copy-text="{_e(text)}">{_e(label)}</button>'


def _code(text: str, label: str, cid: str = "") -> str:
    """A code block with a copy button that holds exactly the same text."""
    idattr = f' id="{cid}"' if cid else ""
    return (f'<div class="cg-code"><pre><code{idattr}>{_e(text)}</code></pre>'
            f'{_copy(text, label)}</div>')


def _step(n: int, title: str, body: str, see: str, shot: str = "", sid: str = "", level: int = 4) -> str:
    """`level` is the step heading's: 4 under /start's h3 panels, 3 under /mcp/connect's h2 panels (A11Y2)."""
    idattr = f' id="{sid}"' if sid else ""
    pic = _img(shot) if shot else ""
    return (f'<li class="cg-step{" cg-step-pic" if shot else ""}"{idattr}><div class="cg-step-text">'
            f'<span class="step-n coral" aria-hidden="true">{n}</span><div class="cg-step-body">'
            f'<h{level} class="cg-step-h"><span class="visually-hidden">Step {n}: </span>{title}</h{level}>{body}'
            f'<p class="cg-see"><strong>You should see:</strong> {see}</p></div></div>{pic}</li>')


def film_html() -> str:
    from . import pages
    if not pages._static_file(FILM_MP4):
        return ""
    poster = f' poster="{FILM_POSTER}"' if pages._static_file(FILM_POSTER) else ""
    track = (f'\n      <track kind="captions" srclang="en" label="English" src="{FILM_VTT}">'
             if pages._static_file(FILM_VTT) else "")
    return ('<figure class="so-film cg-film" id="add-to-claude-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080"{poster}\n'
            f'      aria-label="{FILM_LABEL}">\n'
            f'      <source src="{FILM_MP4}" type="video/mp4">{track}\n'
            f'      <p>Your browser cannot play this film. <a href="{FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{FILM_NOTE}</figcaption>\n'
            '</figure>')


# ------------------------------------------------------------------ the three clients --------------------------------

def _check_step(n: int, where: str, with_shots: bool) -> str:
    body = (f'<p>{where}, type <strong>{START_PHRASE}</strong> and send it.</p>'
            f'<div class="cg-code cg-code-inline">{_copy(START_PHRASE, "Copy “" + START_PHRASE + "”")}</div>'
            f'<p class="muted">You need a Fabric workspace your account can open, with a source in it ({_e(_v()["SOURCES_STATUS"])}), '
            'on a Fabric capacity; a trial capacity works. Viewer is enough to read and plan; creating needs Contributor. '
            f'No Fabric data yet? Type <em>{SAMPLE_PHRASE}</em>: the same path on a synthetic shop, or try the '
            '<a href="/check?example=sample&amp;guide=1">guided demo</a>, which needs no account.</p>')
    p = _e(_v()["PRODUCT"])
    see = (f"{p}’s start card, <em>Step 1 of 5: Your data</em>, asking which workspace to start in, with your "
           "workspaces as buttons. Every step up to the dry run only reads; nothing is created until you say yes to the names.")
    out = _step(n, "Check it works", body, see, "type" if with_shots else "")
    if with_shots:                                   # the answer to expect: the start card, under the typed question
        out = out.replace(_img("type"), f'<div class="cg-shots">{_img("type")}{_img("card")}</div>')
    return out


def claude_panel(markdown: bool = False) -> str:
    v, reg = _v(), _reg()
    p, url = _e(v["PRODUCT"]), v["CLAUDE_URL"]
    pics = not markdown
    steps = [
        _step(1, "Open Plugins",
              '<p>In Claude (claude.ai or the desktop app), click <strong>+</strong> under the message box and choose '
              '<strong>Plugins</strong>.</p>',
              "the Plugins page, with an <strong>Add</strong> button at the top right.", "plus" if pics else ""),
        _step(2, "Add a custom connector",
              '<p>Click <strong>Add</strong>, then <strong>Add custom connector</strong>.</p>',
              "the dialog <em>Add custom connector</em>, with a name field and a URL field.", "add" if pics else ""),
        _step(3, "Name it and paste the address",
              f'<p>Type <strong>{p}</strong> as the name, paste this address as the URL, and click <strong>Continue</strong>.</p>'
              f'<div class="copy-row"><pre><code id="mcp-url">{_e(url)}</code></pre>'
              f'<button type="button" class="btn ghost small" data-copy="#mcp-url">Copy URL</button></div>'
              + (f'<p class="muted">No client ID or secret is needed: if the dialog shows <strong>Register automatically</strong>, '
                 f'keep it selected. <span>{_e(v["CLAUDE_WHY"])}</span></p>' if reg else ""),
              (f"a {p} page in your browser: <em>Allow Claude to use {p} as you?</em>" if reg
               else "Microsoft’s sign-in page in your browser."), "dialog" if pics else ""),
    ]
    n = 4
    if reg:
        steps.append(_step(n, "Allow Claude",
                           f'<p>Click <strong>Allow and sign in with Microsoft</strong>. The page names the client (Claude, '
                           f'from claude.ai) and what it gets: a {p} sign-in that uses your own Fabric permissions.</p>',
                           "Microsoft’s sign-in page.", "allow" if pics else ""))
        n += 1
    steps.append(_step(n, "Sign in with Microsoft",
                       '<p>Sign in with your <strong>Microsoft work account</strong>, the one you use for Fabric. If Microsoft '
                       'lists the permissions, read them and click <strong>Accept</strong>.</p>'
                       + ('<p class="muted">The picture shows the list in Swedish, as an administrator sees it: Microsoft uses '
                          'your browser’s language. ' if pics else '<p class="muted">') +
                       'Once your administrator has approved '
                       f'{p} for the organisation, you may only be asked to pick your account. If Microsoft says you need an '
                       'administrator’s approval, send the <a href="#it-admin">box for your IT admin</a> below.</p>',
                       f"Claude again, with {p} in your connectors.", "microsoft" if pics else ""))
    n += 1
    steps.append(_check_step(n, "In a new chat in Claude", pics))
    film = "" if markdown else film_html()
    return (f'<div class="cg-panel" role="tabpanel" id="claude" aria-labelledby="tab-claude" data-client="claude">'
            f'<span class="cg-alias" id="step-3"></span>'
            f'<h3 class="cg-panel-h">Add {p} to Claude</h3>{film}{_directory(v)}'
            f'<ol class="cg-steps">{"".join(steps)}</ol>'
            f'{{{{TRY_IN_CLAUDE}}}}</div>')


def _directory(v: dict[str, str]) -> str:
    """DIRLINK1: the first, easiest way in Claude, from Krusgraph's listing in Claude's connector directory (a community
    connector); empty where pages._vars() has no listing (any host but the hosted krusgraph.com)."""
    if not v.get("CLAUDE_DIRECTORY"):
        return ""
    p = _e(v["PRODUCT"])
    return (f'<div class="cg-note cg-directory" id="claude-directory"><h4 class="cg-step-h">The easiest way: Claude’s connector directory</h4>'
            f'<p>{p} is listed in Claude’s connector directory as a community connector. Open '
            f'<a href="{_e(v["CLAUDE_DIRECTORY"])}" rel="noopener">{p}’s listing in Claude’s connector directory</a>, choose '
            f'<strong>Connect</strong> and sign in with your <strong>Microsoft work account</strong>. The listing’s server '
            f'address is <code>{_e(v["CLAUDE_DIRECTORY_SERVER"])}</code>. Your organisation’s Entra admin consent is still '
            f'needed once: if Microsoft says you need an administrator’s approval, send the '
            f'<a href="#it-admin">box for your IT admin</a> below.</p>'
            f'<p class="muted">Or add {p} as a custom connector, step by step:</p></div>')


def _no_registration(name: str) -> str:
    v = _v()
    return (f'<p class="cg-note">{_e(name)} signs in through a local redirect that is not registered on the Entra app yet, so it '
            f'can’t sign in to {_e(v["DOMAIN"])} today. Other MCP clients should work when you host {_e(v["PRODUCT"])} '
            f'yourself (not tested yet). Claude works today: choose the Claude tab.</p>')


def cursor_panel() -> str:
    from . import pages
    v, reg = _v(), _reg()
    p, connect = _e(v["PRODUCT"]), v["CONNECT_URL"]
    head = '<div class="cg-panel" role="tabpanel" id="cursor" aria-labelledby="tab-cursor" data-client="cursor"><h3 class="cg-panel-h">Add {p} to Cursor</h3>'.replace("{p}", p)
    if not reg:
        return head + _no_registration("Cursor") + "</div>"
    cfg = json.dumps({"mcpServers": {v["PRODUCT_LOWER"]: {"url": connect}}}, indent=2)
    one_click = ""
    from .tool_status import clients_working
    if "Cursor" in clients_working(reg):
        one_click = (f'<p class="muted">Or in one click: <a class="btn secondary small" href="{_e(_links()["cursor"])}">'
                     'Add to Cursor</a> opens Cursor’s install dialog; then go on with step 3.</p>')
    steps = [
        _step(1, "Open Cursor’s MCP file",
              '<p>Open <code>~/.cursor/mcp.json</code> in Cursor (create the file if it does not exist).</p>' + one_click,
              "the file open in the editor, empty or with the servers you already have."),
        _step(2, f"Add {p}",
              f'<p>Paste this, or add the <code>{_e(v["PRODUCT_LOWER"])}</code> entry to the <code>mcpServers</code> you already have, '
              'and save.</p>' + _code(cfg, "Copy the JSON"),
              f"{p} in Cursor’s MCP settings."),
        _step(3, "Sign in",
              f'<p>Sign in from Cursor’s MCP settings. Your browser opens {p}’s approval page: click <strong>Allow and sign in '
              'with Microsoft</strong>, then sign in with your <strong>Microsoft work account</strong>.</p>'
              '<p class="muted">If the sign-in stops on the redirect address, the fix is in the docs: '
              '<a href="/docs/get-started/other-mcp-clients">Other MCP clients</a>.</p>',
              f"{p}’s tools listed in Cursor’s MCP settings."),
        _check_step(4, "In Cursor’s agent chat", False),
    ]
    return head + _docs_link("cursor") + f'<ol class="cg-steps">{"".join(steps)}</ol></div>'


def vscode_panel() -> str:
    from . import pages
    v, reg = _v(), _reg()
    p, connect = _e(v["PRODUCT"]), v["CONNECT_URL"]
    head = ('<div class="cg-panel" role="tabpanel" id="vscode" aria-labelledby="tab-vscode" data-client="vscode">'
            f'<h3 class="cg-panel-h">Add {p} to VS Code</h3>')
    if not reg:
        return head + _no_registration("VS Code") + "</div>"
    cfg = json.dumps({"servers": {v["PRODUCT_LOWER"]: {"type": "http", "url": connect}}}, indent=2)
    one_click = ""
    from .tool_status import clients_working
    if "VS Code" in clients_working(reg):
        links = _links()
        one_click = (f'<p class="muted">Or in one click: <a class="btn secondary small" href="{_e(links["vscode"])}">Add to VS Code</a> '
                     f'(<a href="{_e(links["vscode_insiders"])}">Insiders</a>) opens VS Code, which asks before it adds the server; '
                     'then go on with step 3.</p>')
    steps = [
        _step(1, "Open the MCP configuration",
              '<p>In VS Code, open the Command Palette and run <strong>MCP: Open User Configuration</strong> (or open '
              '<code>.vscode/mcp.json</code> in your project).</p>' + one_click,
              "an <code>mcp.json</code> file open in the editor."),
        _step(2, f"Add {p}",
              f'<p>Paste this, or add the <code>{_e(v["PRODUCT_LOWER"])}</code> entry to the <code>servers</code> you already have, '
              'and save.</p>' + _code(cfg, "Copy the JSON"),
              f"<code>{_e(v['PRODUCT_LOWER'])}</code> under <code>servers</code>."),
        _step(3, "Start it and sign in",
              f'<p>Run <strong>MCP: List Servers</strong>, choose <code>{_e(v["PRODUCT_LOWER"])}</code>, then <strong>Start</strong>. '
              f'Your browser opens {p}’s approval page: click <strong>Allow and sign in with Microsoft</strong>, then sign in '
              'with your <strong>Microsoft work account</strong>.</p>'
              '<p class="muted">The answer goes to a program on your computer, so the approval page comes back at each new sign-in.</p>',
              f"{p} running in the list of MCP servers."),
        _check_step(4, "In Copilot Chat, in agent mode", False),
    ]
    return head + _docs_link("vscode") + f'<ol class="cg-steps">{"".join(steps)}</ol></div>'


# ------------------------------------------------------------------ for your IT admin --------------------------------

def scopes_listed() -> list[tuple[str, str]]:
    """(permission, resource) for every permission the hosted app is granted, from access.py; the opt-in one when on."""
    from . import access
    out = [(g.scope, g.resource) for g in access.table_grants()]
    out += [(o.scope, o.resource) for o in access.OPT_IN if access.opt_in_on(o)]
    return out


def it_email() -> tuple[str, str]:
    """The e-mail a person copies to their IT department: subject and body, placeholders in brackets, no names."""
    from . import pages
    v = _v()
    p = v["PRODUCT"]
    scopes = ", ".join(s for s, _ in scopes_listed())
    site = pages.site_url()
    body = (f"Hi [IT admin's name],\n\n"
            f"Could you approve {p} for our Microsoft Entra tenant? I want to connect it to [your AI client] so I "
            f"can map and check how the tables in our Microsoft Fabric lakehouse connect.\n\n"
            f"Admin consent link (sign in with an administrator account): {_consent()}\n\n"
            f"What it asks for: delegated permissions only ({scopes}), plus offline_access to stay signed in. Every call "
            f"runs as the signed-in person, with that person's own Fabric permissions. The app has no application "
            f"permissions, and its MCP tools never delete an item. The approval can be revoked at any time under Enterprise "
            f"applications in Entra.\n\n"
            f"Each permission and why, what is stored, and how to revoke it: {site}/it\n"
            f"Security and data: {site}/trust\n\n"
            f"Thank you,\n[your name]")
    return EMAIL_SUBJECT.format(p=p), body


def _admin_steps_line() -> str:
    """EN3: where every administrator's steps are (Entra, Fabric, capacity and workspace), while the page exists (it is
    served with the Marketplace routes)."""
    from . import pages
    from .admin_steps import TRIAL_PATH
    if not pages._marketplace_on():
        return ""
    return (f'<p>Every administrator\'s steps, by role (Entra, Fabric, capacity and workspace), with each setting\'s '
            f'name and where to click: <a href="{TRIAL_PATH}">Administrator steps</a>.</p>')


def it_box() -> str:
    from . import pages
    v = _v()
    p, dom = _e(v["PRODUCT"]), _e(v["DOMAIN"])
    perms = "".join(f"<li><code>{_e(s)}</code> <span class=\"muted\">({_e(r)})</span></li>" for s, r in scopes_listed())
    return f"""<details class="cg-it" id="it-admin">
  <summary><span class="cg-it-h">For your IT admin</span> <span class="muted">admin consent and the permissions in detail</span></summary>
  <span class="cg-alias" id="step-1"></span>
  <div class="cg-it-body">
    <h3>What admin consent is</h3>
    <p>Microsoft Entra lets an administrator approve an app once for the whole organisation: admin consent. Until then, a
    person who signs in to {p} may see Microsoft’s message that an administrator’s approval is needed. Approving
    lets {p} act <em>as each signed-in person</em>, with that person’s own Fabric permissions: it reaches nothing they cannot
    already reach. The app has no application permissions, so no access of its own.</p>
    <h3>The permissions {p} requests</h3>
    <p>Delegated permissions only, read from the code:</p>
    <ul class="cg-perms">{perms}</ul>
    <p class="muted tiny">Also asked for at sign-in: <code>offline_access</code>, so a sign-in can be renewed without a new
    login. What each permission is for: <a href="#access">the table below</a> and <a href="/it#permissions">the
    page for your IT department</a>.</p>
    <p>{p} creates or updates an item only on a call the person confirms after a dry run (<code>dry_run=false</code>), and only
    the item named in that call. The MCP tools never delete an item. How data and access are handled: <a href="/trust">Security and data</a>.</p>
    <p><a class="btn secondary" href="{_e(_consent())}">Grant admin consent in Entra</a></p>
    <p class="muted tiny">The link opens Microsoft’s own consent page for the {p} app; there is no sign-in on this site.
    Microsoft then returns to <a href="/consent/done">{dom}/consent/done</a>, which says whether the consent was
    granted and, if not, what to do next. The admin can revoke it at any time under Enterprise applications in Entra.
    <a href="/it">A page to send to your IT department</a>.</p>
    {_admin_steps_line()}
    <p>An e-mail to send to IT, ready to copy: <a href="#it-email">step 2 at the top of this page</a>.</p>
  </div>
</details>"""


# ------------------------------------------------------------------ ONB1: three steps for an organisation ----------

ORG_TITLE = "Three steps for your organisation"
SAMPLE_CHECK = "/check?example=sample&guide=1"


def org_steps_html(markdown: bool = False) -> str:
    """ONB1 (18 December 2026): /start's first section, {{ORG_STEPS}} in page_templates/start.html. One organisation's
    way in, in order: (1) the IT admin approves the app once (the admin consent link from pages.consent_link(), the
    permissions from access.py through scopes_listed(), /it); (2) an e-mail to that admin, to copy (the site sends
    nothing); (3) sign in and run the first check, or the synthetic sample without Fabric data. The client steps
    stay in the guide below (#guide)."""
    _CACHE.clear()
    try:
        return _org_steps_html(markdown)
    finally:
        _CACHE.clear()


def _org_step(n: int, sid: str, title: str, body: str) -> str:
    return (f'<li class="onb-step" id="{sid}" aria-labelledby="{sid}-h"><span class="step-n coral" aria-hidden="true">{n}</span>'
            f'<div class="onb-step-body"><h3 class="onb-step-h" id="{sid}-h"><span class="visually-hidden">Step {n}: </span>{title}</h3>'
            f'{body}</div></li>')


def _org_steps_html(markdown: bool) -> str:
    v = _v()
    p = _e(v["PRODUCT"])
    consent = _consent()
    perms = "".join(f'<li><code>{_e(s)}</code> <span class="muted">({_e(r)})</span></li>' for s, r in scopes_listed())
    subject, body = it_email()
    one = _org_step(1, "approve", f"Your IT admin approves {p} once",
        f'<p>A Microsoft Entra administrator of your organisation gives admin consent for the {p} app, once for everyone. '
        f'After that, each person signs in with their own work account and {p} acts with that person’s own Fabric '
        'permissions.</p>'
        f'<p><a class="btn primary" id="consent-link" href="{_e(consent)}">Open the admin consent page</a></p>'
        f'<p class="muted tiny">The link, to send or paste:</p>{_code(consent, "Copy the link", "consent-url")}'
        '<p>Delegated permissions it requests, read from the code:</p>'
        f'<ul class="cg-perms onb-perms">{perms}<li><code>offline_access</code> <span class="muted">(sign-in kept, '
        'renewed without a new login)</span></li></ul>'
        '<p class="muted">No application permissions. What each permission is for, what is kept and how to revoke the '
        'approval: <a href="/it">the page for your IT department</a> (<a href="/it#permissions">permissions</a>, '
        '<a href="/it#stored">what is stored</a>). More on admin consent: <a href="#it-admin">For your IT admin</a> below.</p>')
    two = _org_step(2, "it-email", "Send your IT admin this e-mail",
        '<p>Paste it into your own e-mail and fill in the parts in brackets. This site never sends e-mail: you send it '
        'yourself, and copying sends nothing.</p>'
        f'<p class="cg-mail-label"><strong>Subject</strong></p>{_code(subject, "Copy the subject", "it-mail-subject")}'
        f'<p class="cg-mail-label"><strong>Message</strong></p>{_code(body, "Copy the message", "it-mail-body")}')
    three = _org_step(3, "first-check", "Sign in and run the first check",
        f'<p>Once the approval is done, add {p} to your AI client with <a href="#guide">the steps below</a>, sign in with your <strong>Microsoft work account</strong>, and type '
        f'<strong>{START_PHRASE}</strong>. {p} leads you to a workspace, a source and a plan, then '
        '<code>validate_plan</code> counts the plan’s keys and links against your rows. Nothing is created until you say '
        'yes to the names.</p>'
        f'<div class="cg-code cg-code-inline">{_copy(START_PHRASE, "Copy “" + START_PHRASE + "”")}</div>'
        '<p><strong>No Fabric data yet?</strong> Type <em>' + SAMPLE_PHRASE + '</em> in your client for the same path on a '
        f'synthetic shop, or open <a href="{_e(SAMPLE_CHECK)}">the guided demo on sample data</a> in your browser, with no '
        'account and no sign-in.</p>')
    return (f'<section class="wrap onb" id="organisation" aria-labelledby="onb-h">\n'
            f'<h2 id="onb-h">{ORG_TITLE}</h2>\n'
            f'<p class="muted">The first person in an organisation usually needs these three. After step 1, everyone else '
            f'only needs step 3.</p>\n'
            f'<ol class="onb-steps">{one}{two}{three}</ol>\n</section>')


# ------------------------------------------------------------------ if something goes wrong -------------------------

def troubles() -> list[tuple[str, str, str]]:
    """(kind, what you see, what to do): the first-time errors of the docs, in the words of /docs' table (DOCS.md)."""
    v = _v()
    p, dom = v["PRODUCT"], v["DOMAIN"]
    return [
        ("consent", "Microsoft says an administrator’s approval is needed (AADSTS65001), or the tool answers <code>consent</code>.",
         'Send your IT admin the <a href="#it-email">e-mail in step 2</a> above, with the consent link. After they click <strong>Accept</strong>, '
         "disconnect and reconnect the connector."),
        ("sign_in", "The sign-in loops, or the tool answers <code>sign_in</code> (expired, revoked or never completed).",
         f"In Claude: <strong>Customize → Connectors → Yours → Reconnect</strong> on {p}, and finish the Microsoft sign-in with "
         "your work account. If it loops, your organisation requires multi-factor authentication for new apps: complete it when asked."),
        ("no_access", "Your workspace is not in the list, or the tool answers <code>no_access</code> (HTTP 403).",
         "Check that you signed in with your work account, then ask the workspace owner for a role on the workspace. "
         "<strong>Viewer</strong> is enough to read and plan; <strong>Contributor</strong> is needed to create."),
        ("capacity", "The tool answers <code>capacity</code>: the workspace has no active Fabric capacity.",
         f"In Fabric, open <strong>{WORKSPACE_TYPE_PATH}</strong> and assign the workspace to an active capacity, or "
         "have the capacity's administrator resume the paused one (Azure portal → Microsoft Fabric → the capacity → "
         "Resume). A trial capacity is enough."),
        ("network", "The browser says the approval or sign-in page “uses an unsupported protocol”.",
         f"A web filter on the company network stops it. Sign in from another network, or ask IT to allow {_e(dom)}."),
    ]


def trouble_html() -> str:
    items = "".join(f'<li class="cg-trouble" data-kind="{k}"><p><strong>What you see:</strong> {see}</p>'
                    f'<p><strong>What to do:</strong> {do}</p></li>' for k, see, do in troubles())
    return (f'<section class="cg-troubles" id="if-something-goes-wrong" aria-labelledby="cg-trouble-h">'
            f'<h2 id="cg-trouble-h" class="h3">If something goes wrong</h2><ul class="cg-trouble-list">{items}</ul>'
            '<p class="muted tiny">Every error the tools answer with, and what to do: <a href="/docs/get-started/first-time-errors">'
            'First-time errors</a> in the docs.</p></section>')


# ------------------------------------------------------------------ the whole guide ----------------------------------

def guide_html(markdown: bool = False) -> str:
    """The guide: the picker, one panel per client, then the IT box and the troubleshooting list."""
    _CACHE.clear()
    try:
        return _guide_html(markdown)
    finally:
        _CACHE.clear()


def _guide_html(markdown: bool) -> str:
    tabs = "".join(f'<a class="cg-tab" role="tab" id="tab-{c}" href="#{c}" aria-controls="{c}" data-client="{c}" '
                   f'aria-selected="{"true" if c == "claude" else "false"}"{"" if c == "claude" else " tabindex=\"-1\""}>{name}</a>'
                   for c, name in CLIENTS)
    picker = (f'<div class="cg-picker" role="tablist" aria-label="Your AI client">{tabs}</div>' if not markdown else "")
    return (f'<section class="wrap cg" id="guide" data-guide aria-labelledby="guide-h">\n'
            f'<span class="cg-alias" id="step-2"></span><h2 id="guide-h">Step by step</h2>\n'
            f'<p class="cg-pick-h"><strong>Choose your AI client:</strong></p>\n{picker}\n'
            f'{claude_panel(markdown)}\n{cursor_panel()}\n{vscode_panel()}\n'
            f'{it_box()}\n{trouble_html()}\n</section>')
