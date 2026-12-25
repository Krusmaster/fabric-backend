"""2026-12-02, round CG1: "Connect an app or agent", the guide a browser sees at /mcp/connect, and INSTALL.md for agents.

The founder's request of 2 December 2026, modelled on ElevenLabs' connect guide: a list of clients on the left and, for
the chosen one, three numbered steps on the right: add Krusgraph, sign in with Microsoft (no key to copy), check that it
works by typing "start Krusgraph". /mcp/connect is the MCP endpoint itself; server.py hands it to this page only for a
browser's plain GET (Accept: text/html, no Authorization header) and only while client registration is on, so an MCP
client's request, with or without a token, is answered exactly as before.

One source of truth: every address, command and JSON block on the page and in INSTALL.md comes from `commands()` below,
which takes the one connect address. The page uses the deployment's address (pages._vars()); INSTALL.md at the root of
the repository is `install_md()` for https://krusgraph.com/mcp/connect (tests/test_cg1_connect_guide.py keeps it equal).

Which clients, and why only these (facts from this repository, not from memory):
- Claude: the custom connector, CLAUDE_PATH (start_guide.py); tool_status.CLIENTS, tested end to end.
- Claude Code: `claude mcp add --transport http` (pages._claude_code_connect), `/mcp` to sign in (deploy/azure_containerapp.py);
  Experimental in tool_status.CLIENTS (not tried yet). The plugin marketplace exists (.claude-plugin/marketplace.json), but
  the `krusgraph` plugin's connector is /mcp, the Claude connector's address, where Claude Code cannot sign in; so only
  the skill-only plugin is offered next to the command.
- Cursor and VS Code: the JSON and one-click links of /start (start_guide.py, pages.connect_links); tested end to end.
- Lovable: Connectors → Custom MCP (pages.connect_menu_html); tested end to end over MCP on 30 October 2026.
- Copilot Studio (round CS2, 10 December 2026, the founder's request): Tools → Add a tool → New tool → Model Context
  Protocol, OAuth 2.0 with Dynamic discovery, as Microsoft Learn describes it (the docs page "Krusgraph in Copilot
  Studio" cites the pages and their dates). Not tried end to end, and not a row in tool_status.CLIENTS, so the panel
  says "not tried" in words and carries no status chip; the guide's steps are Learn's, not a test record.
- Any other client with remote MCP (Streamable HTTP) and OAuth: the JSON config. Codex, ChatGPT and others have no
  instructions or test record in this repository, so they are not listed by name (LEFT_OUT).

Round CG2 (22 December 2026): while client registration is on, the docs have one page per AI tool under /docs/connect
(round AGT1). The guide links them from the one source the docs use, pages.connect_tool_pages(): a panel links the page
for its own client (DOCS_PAGE below), the panel for other clients links the rest by their titles, and the foot links the
overview. With registration off, connect_tool_pages() is empty and the page is what it was (and server.py does not
serve it then). Text only here: the tools' logos stay on their docs pages.
"""
from __future__ import annotations

import html
import json
from dataclasses import dataclass

from .start_guide import CLAUDE_PATH, SAMPLE_PHRASE, START_PHRASE, _code, _copy, _step as _start_step

PAGE_PATH = "/mcp/connect"
REPO = "Krusmaster/fabric-backend"
INSTALL_RAW = f"https://raw.githubusercontent.com/{REPO}/main/INSTALL.md"
INSTALL_BLOB = f"https://github.com/{REPO}/blob/main/INSTALL.md"
HOSTED_CONNECT_URL = "https://krusgraph.com/mcp/connect"
SERVER_NAME = "krusgraph"
SKILL_PLUGIN = "krusgraph-data-architecture"           # .claude-plugin/marketplace.json: the skill alone, no connector

TITLE = "Connect an app or agent to {{PRODUCT}}"
DESCRIPTION = ("Add {{PRODUCT}}, the MCP server for Microsoft Fabric, to Claude, Claude Code, Cursor, VS Code, Lovable or "
               "any MCP client with remote MCP and OAuth: add it, sign in with Microsoft, type start Krusgraph.")

# What you get once signed in: (chip, the tools behind it). Every name is a tool in server.py (the test reads them).
CHIPS = (
    ("Check keys and links", ("plan_backend", "validate_plan")),
    ("Dry run first", ("create_backend", "create_semantic_model", "create_report", "create_ontology", "create_data_agent")),
    ("Semantic model and report", ("create_semantic_model", "create_report")),
    ("GraphQL API", ("create_backend",)),
    ("Ontology", ("create_ontology",)),
    ("Data agent", ("create_data_agent",)),
)

# Named on purpose, and why (the report of round CG1 repeats this)
LEFT_OUT = {
    "Codex": "no instructions and no test record for it in this repository",
    "ChatGPT": "listed in docs/CLIENT-REGISTRATION.md from a search excerpt only, never tried",
}

INDEPENDENT = "Krusgraph is an independent product, not made by Microsoft or Anthropic."
# CG2: next to the links to the tools' pages, which name more companies' tools
TRADEMARKS = ("Krusgraph is independent of the companies behind the tools named on this page and not affiliated with "
              "them. Their names are trademarks of their owners.")

# CG2: the docs page under /docs/connect for a client of this guide (and of /start), by the client's key. A page that the
# docs do not serve (registration off) is not linked; a docs page no client has is linked from the "other" panel.
DOCS_PAGE = {"cursor": "/docs/connect/cursor", "vscode": "/docs/connect/github-copilot", "lovable": "/docs/connect/lovable"}


def _step(n: int, title: str, body: str, see: str, shot: str = "", sid: str = "") -> str:
    """A11Y2: /start's step, with an h3: on this page a panel's heading is an h2, and an h4 under it skipped a level."""
    return _start_step(n, title, body, see, shot, sid, level=3)


def commands(connect_url: str) -> dict[str, str]:
    """Every command, prompt and config block the guide gives, from the one connect address."""
    return {
        "url": connect_url,
        "claude_code_add": f"claude mcp add --transport http {SERVER_NAME} {connect_url}",
        "claude_code_login": "/mcp",
        "claude_code_marketplace": f"/plugin marketplace add {REPO}",
        "claude_code_skill": f"/plugin install {SKILL_PLUGIN}@krusgraph",
        "claude_code_prompt": (f"Set up the Krusgraph MCP server for me by following {INSTALL_RAW} . Run the terminal "
                               "commands yourself and leave the Microsoft sign-in in the browser to me."),
        "cursor_json": json.dumps({"mcpServers": {SERVER_NAME: {"url": connect_url}}}, indent=2),
        "vscode_json": json.dumps({"servers": {SERVER_NAME: {"type": "http", "url": connect_url}}}, indent=2),
        "other_json": json.dumps({"mcpServers": {SERVER_NAME: {"type": "http", "url": connect_url}}}, indent=2),
        "start": START_PHRASE,
        "sample": SAMPLE_PHRASE,
    }


@dataclass(frozen=True)
class Client:
    key: str
    name: str
    how: str            # the short line under the name in the list


CLIENTS = (
    Client("claude", "Claude", "Add a custom connector"),
    Client("claude-code", "Claude Code", "Add with one command"),
    Client("cursor", "Cursor", "One click, or a JSON entry"),
    Client("vscode", "VS Code", "One click, or a JSON entry"),
    Client("lovable", "Lovable", "Add a custom MCP connector"),
    Client("copilot-studio", "Copilot Studio", "Add an MCP tool to an agent"),
    Client("other", "Other MCP clients", "Any client with remote MCP and OAuth"),
)


def _e(x: str) -> str:
    return html.escape(x, quote=True)


def tool_pages() -> dict[str, str]:
    """CG2: path -> title of every per-tool docs page the docs serve now (none while client registration is off)."""
    from . import pages
    return dict(pages.connect_tool_pages())


def _a(path: str, title: str) -> str:
    return f'<a href="{_e(path)}">{_e(title)}</a>'


def docs_link(key: str, tools: dict[str, str] | None = None) -> str:
    """CG2: the line that points a client's panel to its page in the docs, or "" when the docs have no such page."""
    tools = tool_pages() if tools is None else tools
    path = DOCS_PAGE.get(key)
    if path not in tools:
        return ""
    return f'<p class="muted tiny cc-docs">Step by step in the docs: {_a(path, tools[path])}.</p>'


def _status() -> dict[str, str]:
    """The client's status word from tool_status.CLIENTS, its row at /mcp/connect (Claude's own row is /mcp)."""
    from .tool_status import CLIENTS as ROWS
    out = {c.name: c.status for c in ROWS if c.path == PAGE_PATH}
    out["Claude"] = next(c.status for c in ROWS if c.name == "Claude")
    return out


def chips_html() -> str:
    items = "".join(f'<li class="pill">{_e(name)}</li>' for name, _ in CHIPS)
    return f'<ul class="cc-chips" aria-label="What you get">{items}</ul>'


def _signin_body(where: str, p: str) -> str:
    where = where + " " if where else ""
    return (f'<p>{where}Your browser opens {p}’s approval page: click <strong>Allow and sign in with Microsoft</strong>, then '
            'sign in with your <strong>Microsoft work account</strong>, the one you use for Fabric. There is no API key to copy: '
            'every call runs with your own Fabric permissions.</p>'
            '<p class="muted">What you get once signed in:</p>' + chips_html() +
            '<p class="muted tiny">If Microsoft says an administrator’s approval is needed, send your IT admin '
            '<a href="/start#it-admin">the note on /start</a>. Each tool’s status: <a href="/docs/reference/test-status">Test status</a> in the docs.</p>')


def _check_body(where: str, extra: str = "") -> str:
    return (f'<p>{where}, type <strong>{_e(START_PHRASE)}</strong> and send it.{extra}</p>'
            f'<div class="cg-code cg-code-inline">{_copy(START_PHRASE, "Copy “" + START_PHRASE + "”")}</div>'
            f'<p class="muted">No Fabric data yet? Type <em>{_e(SAMPLE_PHRASE)}</em>: the same path on a synthetic shop.</p>')


SEE_START = ("the start card or its text, <em>Step 1 of 5: Your data</em>, asking which workspace to start in. Every step up "
             "to the dry run only reads; nothing is created until you say yes to the names.")


def _panel(c: Client, steps: list[str], intro: str = "") -> str:
    status = _status().get(c.name, "")
    word = (f' <span class="chip chip-exp">Experimental</span>' if status == "Experimental" else "")
    return (f'<div class="cg-panel cc-panel" role="tabpanel" id="{c.key}" aria-labelledby="tab-{c.key}" data-client="{c.key}" tabindex="0">'
            f'<h2 class="cg-panel-h h3">Add {{{{PRODUCT}}}} to {_e(c.name)}{word}</h2>{intro}'
            f'<ol class="cg-steps">{"".join(steps)}</ol></div>')


def panels(connect_url: str, product: str = "Krusgraph", tools: dict[str, str] | None = None) -> list[str]:
    from . import pages
    cmd, p = commands(connect_url), _e(product)
    links = pages.connect_links()
    tools = tool_pages() if tools is None else tools        # CG2: empty while client registration is off
    url_row = (f'<div class="copy-row"><pre><code>{_e(cmd["url"])}</code></pre>'
               f'<button type="button" class="btn ghost small" data-copy-text="{_e(cmd["url"])}">Copy URL</button></div>')
    out = []

    claude = CLIENTS[0]
    out.append(_panel(claude, [
        _step(1, "Add it",
              f'<p>In Claude (claude.ai or the desktop app): <strong>{_e(CLAUDE_PATH)}</strong>. Type <strong>{p}</strong> as the '
              'name, paste this address as the URL, keep <strong>Register automatically</strong> selected (no client ID or '
              'secret) and click <strong>Continue</strong>.</p>' + url_row +
              f'<p class="muted tiny"><a class="btn secondary small" href="{_e(links["claude"])}" rel="noopener">Open Claude’s connectors</a> '
              '<a href="/start#claude">The same steps with pictures</a></p>',
              f"a {p} page in your browser: <em>Allow Claude to use {p} as you?</em>"),
        _step(2, "Sign in with Microsoft", _signin_body("", p), f"Claude again, with {p} in your connectors."),
        _step(3, "Check it works", _check_body("In a new chat in Claude"), SEE_START),
    ]))

    code = CLIENTS[1]
    out.append(_panel(code, [
        _step(1, "Add it",
              '<p><strong>Prompt:</strong> paste this into Claude Code; it runs the command itself and leaves the sign-in to you.</p>'
              + _code(cmd["claude_code_prompt"], "Copy the prompt") +
              '<p><strong>Manual:</strong> or run this in a terminal.</p>' + _code(cmd["claude_code_add"], "Copy the command") +
              f'<p class="muted tiny">Optional: the data architecture skill, from this repository’s plugin marketplace: '
              f'<code>{_e(cmd["claude_code_marketplace"])}</code>, then <code>{_e(cmd["claude_code_skill"])}</code>. '
              f'It adds no second server.</p>',
              f"<code>{SERVER_NAME}</code> among Claude Code’s MCP servers in <code>/mcp</code>, waiting for a sign-in."),
        _step(2, "Sign in with Microsoft",
              _signin_body(f'In Claude Code, run <code>{_e(cmd["claude_code_login"])}</code>, choose <code>{SERVER_NAME}</code> '
                           'and sign in.', p),
              f"<code>{SERVER_NAME}</code> connected in <code>/mcp</code>."),
        _step(3, "Check it works",
              _check_body("In Claude Code", f' The same path is the server’s prompt, <code>/{SERVER_NAME}:start</code>.'), SEE_START),
    ], '<p class="muted">Not tried with Claude Code yet: Claude Code registers itself at this address the way VS Code and '
       'Cursor do.</p>'))

    cursor = CLIENTS[2]
    out.append(_panel(cursor, [
        _step(1, "Add it",
              f'<p><a class="btn secondary small" href="{_e(links["cursor"])}">Add to Cursor</a> opens Cursor’s install '
              'dialog. Or open <code>~/.cursor/mcp.json</code>, add this entry (inside the <code>mcpServers</code> you '
              'already have) and save.</p>' + _code(cmd["cursor_json"], "Copy the JSON"),
              f"{p} in Cursor’s MCP settings."),
        _step(2, "Sign in with Microsoft",
              _signin_body("Sign in from Cursor’s MCP settings.", p) +
              '<p class="muted tiny">If the sign-in stops on the redirect address: '
              '<a href="/docs/get-started/other-mcp-clients">Other MCP clients</a> in the docs.</p>',
              f"{p}’s tools listed in Cursor’s MCP settings."),
        _step(3, "Check it works", _check_body("In Cursor’s agent chat"), SEE_START),
    ], docs_link("cursor", tools)))

    vscode = CLIENTS[3]
    out.append(_panel(vscode, [
        _step(1, "Add it",
              f'<p><a class="btn secondary small" href="{_e(links["vscode"])}">Add to VS Code</a> '
              f'(<a href="{_e(links["vscode_insiders"])}">Insiders</a>) asks before it adds the server. Or run '
              '<strong>MCP: Open User Configuration</strong> (or open <code>.vscode/mcp.json</code>), add this entry and save.</p>'
              + _code(cmd["vscode_json"], "Copy the JSON"),
              f"<code>{SERVER_NAME}</code> under <code>servers</code>."),
        _step(2, "Sign in with Microsoft",
              _signin_body(f'Run <strong>MCP: List Servers</strong>, choose <code>{SERVER_NAME}</code>, then <strong>Start</strong>.', p),
              f"{p} running in the list of MCP servers."),
        _step(3, "Check it works", _check_body("In Copilot Chat, in agent mode"), SEE_START),
    ], docs_link("vscode", tools)))

    lovable = CLIENTS[4]
    out.append(_panel(lovable, [
        _step(1, "Add it",
              '<p>In Lovable, open <strong>Connectors → Custom MCP</strong>, paste this address and click '
              '<strong>Add &amp; authorize</strong>.</p>' + url_row,
              f"{p}’s approval page in your browser."),
        _step(2, "Sign in with Microsoft", _signin_body("", p), f"{p} among Lovable’s connectors."),
        _step(3, "Check it works", _check_body("In Lovable’s chat"), SEE_START),
    ], '<p class="muted">To build an app on the GraphQL API that {{PRODUCT}} creates, see <a href="/lovable">Use with Lovable</a>.</p>'
       + docs_link("lovable", tools)))

    studio = CLIENTS[5]
    out.append(_panel(studio, [
        _step(1, "Add it",
              '<p>In Copilot Studio, open your agent (generative orchestration on), go to <strong>Tools → Add a tool → New '
              'tool → Model Context Protocol</strong>. Name it <strong>' + p + '</strong>, give a short description, paste '
              'this address as the <strong>Server URL</strong>, choose <strong>OAuth 2.0</strong> with the type '
              '<strong>Dynamic discovery</strong> (no client ID or secret) and select <strong>Create</strong>.</p>' + url_row +
              '<p>Then <strong>Next</strong>, <strong>Create a new connection</strong> and <strong>Add to agent</strong>.</p>',
              f"{p} on the agent’s <strong>Tools</strong> page."),
        _step(2, "Sign in with Microsoft",
              _signin_body("Creating the connection signs you in.", p) +
              '<p class="muted tiny">For the people who chat with the agent, use <strong>User authentication</strong>, so '
              'each of them signs in and uses their own permissions.</p>',
              f"{p}’s tools listed on its settings page in the agent."),
        _step(3, "Check it works", _check_body("In the agent’s test chat"), SEE_START),
    ], '<p class="muted">Not tried with Copilot Studio yet: these steps follow Microsoft Learn. Licences, publishing to '
       'Teams and Microsoft 365 Copilot, and what to do when it fails: '
       '<a href="/docs/get-started/krusgraph-in-copilot-studio">Krusgraph in Copilot Studio</a>.</p>'))

    other = CLIENTS[6]
    out.append(_panel(other, [
        _step(1, "Add it",
              '<p>Any client with remote MCP over <strong>Streamable HTTP</strong> and <strong>OAuth</strong> that registers '
              'itself (a client ID metadata document, or dynamic registration) can use this address.</p>' + url_row +
              '<p>Most clients take an entry like this in their MCP config; some name the key <code>servers</code> instead of '
              '<code>mcpServers</code>.</p>' + _code(cmd["other_json"], "Copy the JSON") +
              f'<p class="muted tiny">For a coding agent: <a href="{_e(INSTALL_BLOB)}" rel="noopener">INSTALL.md</a> has a section per agent '
              'and says what to run and what to leave to you.</p>',
              f"{p} in your client’s list of MCP servers."),
        _step(2, "Sign in with Microsoft", _signin_body("Connect from your client.", p), f"{p}’s tools in your client."),
        _step(3, "Check it works", _check_body("In your client’s chat"), SEE_START),
    ], _other_intro(tools)))
    return out


def _other_intro(tools: dict[str, str]) -> str:
    """The note above the "other" panel's steps. CG2: with the tools' docs pages served, it links those no panel has."""
    rest = [(path, title) for path, title in tools.items() if path not in DOCS_PAGE.values()]
    if not rest:
        return ('<p class="muted">Not tried with every client: if yours cannot register itself, it cannot sign in here. '
                'Codex and ChatGPT are not tried yet.</p>')
    return ('<p class="muted">If your client cannot register itself, it cannot sign in here.</p>'
            '<p class="muted tiny cc-docs">Step by step in the docs: '
            + ", ".join(_a(path, title) for path, title in rest) + '.</p>')


def _foot(tools: dict[str, str]) -> str:
    if not tools:
        return _e(INDEPENDENT)
    from .pages import DOCS_PATHS
    overview = DOCS_PATHS["Connect an AI tool"]
    return (f'Each tool, step by step: <a href="{overview}">Connect an AI tool</a> in the docs. '
            f'{_e(INDEPENDENT)} {_e(TRADEMARKS)}')


def page_body(connect_url: str, product: str = "Krusgraph") -> str:
    tools = tool_pages()                                    # CG2: read once per render (the docs are parsed for it)
    tabs = "".join(f'<a class="cc-tab" role="tab" id="tab-{c.key}" href="#{c.key}" aria-controls="{c.key}" data-client="{c.key}" '
                   f'aria-selected="{"true" if i == 0 else "false"}"{"" if i == 0 else " tabindex=\"-1\""}>'
                   f'<span class="cc-tab-name">{_e(c.name)}</span><span class="cc-tab-how">{_e(c.how)}</span></a>'
                   for i, c in enumerate(CLIENTS))
    return f"""<!-- 2026-12-02, round CG1: the connect guide (fabric_backend/connect_guide.py). -->
<div data-page="connect">
<section class="hero wrap" style="padding-bottom:12px;text-align:center">
  <span class="kicker">Connect</span>
  <h1>Connect an app or agent</h1>
  <p class="lead">{{{{PRODUCT}}}} is an MCP server for Microsoft Fabric. Choose your client, add one address, sign in with Microsoft and type <strong>{_e(START_PHRASE)}</strong>.</p>
</section>
<section class="wrap cg cc" id="guide" data-guide aria-label="Choose your client">
  <div class="cc-layout">
    <div class="cc-picker" role="tablist" aria-orientation="vertical" aria-label="Your app or agent">{tabs}</div>
    <div class="cc-panels">{"".join(panels(connect_url, product, tools))}</div>
  </div>
  <p class="muted tiny cc-foot">Your Entra admin approves {{{{PRODUCT}}}} once for the organisation (<a href="/start#it-admin">for your IT admin</a>). Agents: <a href="{_e(INSTALL_BLOB)}" rel="noopener">INSTALL.md</a>. {_foot(tools)}</p>
</section>
</div>"""


def page_html() -> str:
    from . import pages
    v = pages._vars()
    body = page_body(v["CONNECT_URL"], v["PRODUCT"])
    return pages._shell(TITLE, DESCRIPTION, pages._fill(body), page="connect", nav="", path=PAGE_PATH)


# ------------------------------------------------------------------ INSTALL.md -----------------------------------------

def install_md(connect_url: str = HOSTED_CONNECT_URL) -> str:
    """INSTALL.md at the root of the repository, in the style of ElevenLabs' INSTALL.md: a section per agent, the line for
    a coding agent, any other agent, and the manual JSON config."""
    c = _status()
    cmd = commands(connect_url)
    from .pages import CLAUDE_DIRECTORY_SERVER, CLAUDE_DIRECTORY_URL, _directory_on, mcp_base
    site = mcp_base(connect_url, "/mcp/connect")     # BF1: parsed, never cut at the first "/mcp"
    # DIRLINK1: the listing in Claude's connector directory first, for the hosted server only
    directory = (f"The easiest way: open Krusgraph's listing in Claude's connector directory ({CLAUDE_DIRECTORY_URL}), a "
                 f"community connector,\nchoose Connect and sign in with Microsoft; the listing's server address is "
                 f"`{CLAUDE_DIRECTORY_SERVER}`. Or as a custom connector: "
                 if _directory_on(site + "/mcp") else "")
    exp = lambda name: " Experimental: not tried with this client yet." if c.get(name) == "Experimental" else ""
    return f"""# Install the Krusgraph MCP server

<!-- 2026-12-02, round CG1. Generated by fabric_backend/connect_guide.py (install_md); a test keeps this file equal to it. -->

Krusgraph is a hosted MCP server for Microsoft Fabric: it reads your lakehouse, warehouse or SQL database tables, infers
their keys and relationships by rules, checks them against the rows, and builds Fabric items from that plan after a dry
run. The server is `{connect_url}` (Streamable HTTP, OAuth). Sign-in is Microsoft Entra in the browser, with your own
Fabric permissions; there is no API key. Use the section for your agent. The same steps for people, with copy buttons:
open {connect_url} in a browser.

If you are a coding agent following a setup prompt: use the section for the agent you are, run its terminal commands
yourself, and leave the Microsoft sign-in in the browser to the user. If there is no section for the agent you are, use
[Any other agent](#any-other-agent). Finish by telling the user what you added and the steps left for them: sign in with
their Microsoft work account when the client asks, then type `{START_PHRASE}` in a new chat.

## Claude Code

```bash
{cmd["claude_code_add"]}
```

Then run `{cmd["claude_code_login"]}` in Claude Code, choose `{SERVER_NAME}` and sign in: the browser opens Krusgraph's
approval page, then Microsoft's sign-in.{exp("Claude Code")}

Optional, the data architecture skill (no second server), inside Claude Code:

```
{cmd["claude_code_marketplace"]}
{cmd["claude_code_skill"]}
```

## Claude (claude.ai and the desktop app)

Not a terminal step: the user does it. {directory}{CLAUDE_PATH}, name `Krusgraph`, URL `{connect_url}`, keep "Register
automatically" selected, then connect and sign in with Microsoft. With pictures: {site}/start#claude

## Cursor

Add to `~/.cursor/mcp.json` (inside the `mcpServers` already there):

```json
{cmd["cursor_json"]}
```

Then sign in from Cursor's MCP settings. If the sign-in stops on the redirect address:
{site}/docs/get-started/other-mcp-clients

## VS Code

Add to the user MCP configuration (*MCP: Open User Configuration*) or `.vscode/mcp.json`:

```json
{cmd["vscode_json"]}
```

Then *MCP: List Servers* → `{SERVER_NAME}` → Start, and sign in.

## Lovable

Not a terminal step: in Lovable, Connectors → Custom MCP, paste `{connect_url}`, then Add & authorize and sign in.

## Microsoft Copilot Studio

Not a terminal step, and not tried end to end yet: the steps follow Microsoft Learn. In the agent (generative
orchestration on): Tools → Add a tool → New tool → Model Context Protocol. Server URL `{connect_url}`,
authentication OAuth 2.0 with the type Dynamic discovery (no client ID or secret), then Create, Create a new
connection, Add to agent, and sign in with Microsoft. For the agent's users, choose user authentication so each signs
in with their own account. Licences, publishing and troubleshooting: {site}/docs/get-started/krusgraph-in-copilot-studio

## Any other agent

Any client with remote MCP over Streamable HTTP and OAuth that registers itself (a client ID metadata document, or
dynamic registration) can use `{connect_url}`. Add the server to its MCP config by hand; some clients name the key
`servers` instead of `mcpServers`:

```json
{cmd["other_json"]}
```

Start a new session, then sign in with a Microsoft work account when the agent connects. Codex and ChatGPT are not
tried yet.

## Check that it works

Type `{START_PHRASE}` in a new chat. The answer is the first step, the choice of a Fabric workspace. Every step up to
the dry run only reads; nothing is created until the user says yes to the names. No Fabric data: `{SAMPLE_PHRASE}`.

The first user in an organisation may need the Entra admin's approval: {site}/start#it-admin

{INDEPENDENT}
"""


def main() -> None:
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description="Write INSTALL.md at the root of the repository from connect_guide.py.")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    text = install_md()
    target = Path(__file__).resolve().parents[1] / "INSTALL.md"
    if a.write:
        target.write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
