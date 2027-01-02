"""The public site — served by the MCP server itself, so one domain is enough.

    /                  start page           /check              the engine in the browser; ?example=sample&guide=1 is the guided demo
    /demo, /explore    redirects to /check (n55)
    /start             get started          /support            support
    /partners          partners             /partners/workspace illustrative partner workspace
    /docs              setup and usage      /privacy            privacy policy
    /lovable           using the created API with Lovable's Fabric connector
    /local             the local server over ODBC, and exactly what leaves the machine
    /use-cases         industries, typical tables and what the engine finds in them (use_cases.py)
    /mascots           mascot review page (noindex, unlinked)
    /consent/done      where Microsoft sends the admin after the consent link on /start (noindex; consent_done_html)
    /choose            which Krusgraph to use when: the four ways, the diagram, the comparison (offering.py, n177)
    /docs.md, /privacy.md, /start.md, /lovable.md, /local.md, /use-cases.md, /choose.md   the same content as Markdown (for /llms.txt and agents)
    /workload/attestation(.md)   the vendor attestation of the Fabric workload Krusgraph.Modeler (n195; unlinked, noindex while a draft)
    /static/...        css, js, fonts, icons (self-hosted; no external resources at runtime)
    /demo/plan.json    the real `plan()` on the synthetic shop schema

Filled from environment: PRODUCT_NAME, CONTACT_EMAIL, COMPANY_ORGNR (optional — the org. nr line is shown only when
set), MCP_PUBLIC_URL, ENTRA_CLIENT_ID, PARTNER_SIGNIN (set to 1 to show the not-yet-wired
"Continue with Microsoft" button on /partners).
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path

GITHUB = "https://github.com/Krusmaster/fabric-backend"
HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"

STATIC_TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
                ".png": "image/png", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8", ".json": "application/json",
                ".ico": "image/x-icon", ".mjs": "text/javascript; charset=utf-8", ".wasm": "application/wasm",
                ".zip": "application/zip", ".whl": "application/zip",
                ".mp4": "video/mp4", ".webp": "image/webp", ".vtt": "text/vtt; charset=utf-8"}   # n157: the overview film

PAGES = {
    # path: (template, title, description, nav key)
    "/": ("home.html", "{{PRODUCT}} | Understand your Microsoft Fabric tables",
          "Explore keys and relationships in Microsoft Fabric, check them against your data, and review the plan in Claude before building on it.", "product"),
    "/check": ("check.html", "Check your files in the browser — {{PRODUCT}}",
               "Drop CSV or Excel exports, or paste a list of columns: see how the tables connect and what is wrong, with the rule behind each item. The files are read in your browser and never uploaded.", "check"),
    "/start": ("start.html", "Connect {{PRODUCT}} — the set-up guide",
               "What you need, admin approval in Microsoft Entra, and how to add {{PRODUCT}} as a custom connector in Claude.", "start"),
    "/support": ("support.html", "Get help with {{PRODUCT}}",
                 "How to get help with {{PRODUCT}}: email with the error, kind and hint from the tool's answer, report a bug or a plan that came out wrong on GitHub Issues, and the most common first errors.", "support"),
    "/partners": ("partners.html", "Try a pilot — {{PRODUCT}}",
                  "Bring one number your team cannot agree on: a first assessment says what it would take, a {{PRODUCT}} pilot explains the number with the counts behind it and leaves a reviewed model. Kruse Consulting AB; not affiliated with Microsoft.", "partners"),
    "/partners/workspace": ("workspace.html", "A sample pilot — {{PRODUCT}}",
                            "A sample {{PRODUCT}} pilot on a synthetic shop schema: Connect, Explore, Review, Build. No customer workspace is connected.", "partners"),
    "/pilot/fabric": ("pilot_fabric.html", "Krusgraph in Microsoft Fabric — {{PRODUCT}}",
                      "Krusgraph for Fabric is in public preview. What an organisation's administrator does to use the Krusgraph item in Microsoft Fabric: send the tenant id, turn on the tenant setting for workloads not validated by Microsoft, grant admin consent, allow two addresses, then New item.", "partners"),
    "/choose": ("choose.html", "Which Krusgraph should I use? — {{PRODUCT}}",
                "Krusgraph for Fabric, Krusgraph for Claude, Krusgraph for Lovable or Krusgraph Open Source: who each is for, what it needs, where your data passes, its status and what it lacks today.", "product"),
    # WAYS1: the three ways in a subscription is about (ways_in.py)
    "/ways": ("ways.html", "Three ways in, the same rules — {{PRODUCT}}",
              "{{PRODUCT}} in Microsoft Fabric, in Claude and other MCP clients, or as a guided chat in the browser: who each suits, what each needs, and the same plan, counted check, decisions and dry run in all three.", "product"),
    "/sap": ("sap.html", "SAP tables: keys and order-to-cash links — {{PRODUCT}}",
             "Keys with MANDT and the order-to-cash links for VBAK, VBAP and their neighbours, each citing a public SAP page, from {{PRODUCT}}'s SAP pack.", "product"),
    # SRC1: the source systems the packs describe, their raw tables and the data products the engine proposes (sources_page.py)
    "/sources": ("sources.html", "SAP, Salesforce and Dynamics 365 tables — {{PRODUCT}}",
                 "Which raw tables {{PRODUCT}} knows for SAP, Salesforce and Dynamics 365, how they land in Fabric, and the data products the engine proposes on synthetic demo data. Built from public documentation; you check the plan against your own rows.", "usecases"),
    "/sources/salesforce": ("sources_salesforce.html", "Salesforce tables and data products — {{PRODUCT}}",
                            "The Salesforce standard objects {{PRODUCT}} knows, how a Copy job lands them in Fabric, and the data products the engine proposes on a synthetic demo.", "usecases"),
    "/sources/dynamics365": ("sources_dynamics365.html", "Dynamics 365 tables and data products — {{PRODUCT}}",
                             "The Dataverse and Business Central tables {{PRODUCT}} knows, how they land in Fabric, and the data products the engine proposes on a synthetic demo.", "usecases"),
    # SYS1: one page per source system; SAP moved here from /sources#sap, Infor M3 is a design with no pack
    "/sources/sap": ("sources_sap.html", "SAP tables and data products — {{PRODUCT}}",
                     "The SAP ERP and S/4HANA tables {{PRODUCT}} knows, how they land in Fabric, the data products the engine proposes on a synthetic demo, and how SAP customers connect to other systems.", "usecases"),
    "/sources/m3": ("sources_m3.html", "Infor M3: a design, no pack yet — {{PRODUCT}}",
                    "{{PRODUCT}} has no Infor M3 pack: the M3 customer master and synthetic tables the code has, how M3 customers connect to other systems, and what the M3 pack design proposes, marked as proposed.", "usecases"),
    "/use-cases": ("use_cases.html", "Use cases — {{PRODUCT}}",
                   "Start from an undocumented lakehouse, a join to check or an app to build. Three synthetic examples drawn as maps show what {{PRODUCT}} proposes and what still needs your judgement.", "usecases"),
    "/use-cases/build": ("use_cases_build.html", "What you can build from a plan — {{PRODUCT}}",
                         "What each {{PRODUCT}} tool returns for the synthetic shop plan: the API, views, ontology, semantic model and data agent, with each tool's test status.", "usecases"),
    # BL2: what Krusgraph reads and the tenant settings each output needs (tenant_settings.py)
    "/getting-started": ("getting-started.html", "Getting started: permissions and tenant settings — {{PRODUCT}}",
                         "Steps for a first pilot, in order, for the admin and the data lead; what {{PRODUCT}} reads and with which permission, the Microsoft Fabric tenant settings each output needs, the limits, and how to start with 20 tables.", "docs"),
    "/it": ("it.html", "For your IT department — {{PRODUCT}}",
            "For a BI lead to forward to IT: the delegated permissions the {{PRODUCT}} Entra app asks for and why, what is stored where and for how long, how to revoke access, and who stands behind it.", ""),
    "/pricing": ("pricing.html", "Pricing — {{PRODUCT}}",
                 "The check, reading and dry runs are free; Team and Business plans add creating in Fabric, each with a one-month free trial and a one-year term (paid monthly) or a one-month term. Prices and plans are shown in Microsoft Marketplace. What is stored and how to buy.", "pricing"),
    "/terms": ("terms.html", "Terms — {{PRODUCT}}",
               "Terms for {{PRODUCT}}: a preview service, code under the MIT licence, nothing created in Fabric unless you ask for it (a dry run first for every creating tool) and only with your own permissions.", ""),
    # G1: what the site stores in your browser, and the accessibility statement (legal.py)
    "/cookies": ("cookies.html", "Cookies and storage — {{PRODUCT}}",
                 "Every cookie and browser storage key {{PRODUCT}}'s site and service can set, why and for how long. No analytics, no tracking, nothing from other websites until you press play on the demo film, so no consent banner.", ""),
    "/accessibility": ("accessibility.html", "Accessibility — {{PRODUCT}}",
                       "How accessible {{PRODUCT}}'s website is against WCAG 2.2 AA, how it was checked, the known gaps and how to report a problem.", ""),
    # BL30: the regression corpus's scores, read from docs/scores.json at request time (scores_html)
    "/scores": ("scores.html", "Scores on the regression corpus — {{PRODUCT}}",
                "Keys and links found, missed and wrong on synthetic and public schemas whose true keys and links are known, read from docs/scores.json, with the commit of the numbers.", ""),
    # LANG1: the first pages in another language than English (German, Swiss Standard German, Danish, Swedish): a short page each
    # with the voiced "fika" film; in the sitemap, not in the menu (LANG_PAGES below)
    "/de": ("de.html", "{{PRODUCT}} auf Deutsch: ein Power-BI-Bericht aus Ihren Fabric-Tabellen",
            "Sie fragen nach einem Power-BI-Bericht über Ihre Tabellen in Microsoft Fabric. {{PRODUCT}} zeigt zuerst einen Probelauf, Sie prüfen die Namen und sagen Ja. Mit Film.", ""),
    "/ch": ("ch.html", "{{PRODUCT}} für die Schweiz: ein Power-BI-Bericht aus Ihren Fabric-Tabellen",
            "Sie fragen nach einem Power-BI-Bericht über Ihre Tabellen in Microsoft Fabric. {{PRODUCT}} zeigt zuerst einen Probelauf, Sie prüfen die Namen und sagen Ja. Mit Film.", ""),
    "/dk": ("dk.html", "{{PRODUCT}} på dansk: en Power BI-rapport ud fra dine Fabric-tabeller",
            "Du beder om en Power BI-rapport over dine tabeller i Microsoft Fabric. {{PRODUCT}} viser først en prøvekørsel, du tjekker navnene og siger ja. Med film.", ""),
    "/sv": ("sv.html", "{{PRODUCT}} på svenska: en Power BI-rapport av dina Fabric-tabeller",
            "Du ber om en Power BI-rapport över dina tabeller i Microsoft Fabric. {{PRODUCT}} visar först en provkörning, du kollar namnen och säger ja. Med film.", ""),
    "/mascots": ("mascots.html", "Mascot review — {{PRODUCT}}",
                 "Review page for the three mascots: every pose and demo state.", ""),
}


# n53: who stands behind the product, in the maintainer's words (29 October 2026), and what is true of it and checkable.
# Only these phrasings: tests/test_site.py keeps "partner", "certified", "endorsed" and "offices" off the site otherwise.
BEHIND = ("Member of the Microsoft AI Cloud Partner Program", "Based in Uppsala, Sweden, and Bern, Switzerland")
# n58: the date on /terms, changed by hand with the text
TERMS_UPDATED = "7 December 2026"
BUILT = ("Built for Microsoft Fabric", "Sign in with Microsoft Entra ID", "Hosted in Azure, Sweden Central")


def mcp_base(url: str, suffix: str = "/mcp") -> str:
    """BF1: the address before the MCP endpoint: MCP_PUBLIC_URL without its trailing path segment(s) `suffix` (by default
    "/mcp"), so https://krusgraph.com/mcp gives https://krusgraph.com and https://example.com/tools/mcp/ gives
    https://example.com/tools. Parsed with urllib, never cut at the first "/mcp" in the string: a host such as
    mcp.example.com starts with those letters too. Query and fragment are dropped."""
    from urllib.parse import urlsplit, urlunsplit
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/")
    if path.endswith(suffix):                        # suffix starts with "/", so only a whole segment matches
        path = path[: len(path) - len(suffix)]
    return urlunsplit((parts.scheme, parts.netloc, path.rstrip("/"), "", ""))


def marketplace_url() -> str:
    """Where the site links to buy: KRUSGRAPH_MARKETPLACE_OFFER_URL when it is a plain https URL, else the listing
    (offering.MARKETPLACE_LISTING_URL). The site shows no prices; Microsoft Marketplace does."""
    from .offering import MARKETPLACE_LISTING_URL
    url = os.environ.get("KRUSGRAPH_MARKETPLACE_OFFER_URL", "").strip()
    return url if re.fullmatch(r"https://[^\s\"'<>]+", url) else MARKETPLACE_LISTING_URL


def _marketplace_on() -> bool:
    from .marketplace import enabled
    return enabled()


def _check_sources_vars() -> dict[str, str]:
    from .check_sources import page_vars
    return page_vars()


def _vars() -> dict[str, str]:
    from urllib.parse import quote
    from . import tool_status as ts
    url = os.environ.get("MCP_PUBLIC_URL", "https://example.com/mcp")
    domain = url.split("/")[2]
    product = os.environ.get("PRODUCT_NAME", "fabric-backend")
    orgnr = os.environ.get("COMPANY_ORGNR", "").strip()
    return {
        "PRODUCT": product, "PRODUCT_LOWER": product.lower(), "PRODUCT_URL": quote(product),
        "DOMAIN": domain,
        "CONTACT": os.environ.get("CONTACT_EMAIL", "contact@" + domain),
        "ORGNR_SUFFIX": (", org. nr " + orgnr) if orgnr else "",
        "ORGNR_PAREN": (" (org. nr " + orgnr + ")") if orgnr else "",
        "ORGNR_DOT": (" · Org. no. " + orgnr) if orgnr else "",
        "MCP_URL": url,
        "BEHIND": " · ".join(BEHIND), "BUILT": " · ".join(BUILT),
        "CLIENT_ID": os.environ.get("ENTRA_CLIENT_ID", "<client id>"),
        "GITHUB": GITHUB,
        "TERMS_UPDATED": TERMS_UPDATED,
        # PT1: the Marketplace offer's page for /pricing, from the same setting as the upgrade link
        # (KRUSGRAPH_MARKETPLACE_OFFER_URL, docs/MARKETPLACE-GO-LIVE.md B2); unset, the listing (offering.py)
        "MARKETPLACE_OFFER_URL": marketplace_url(),
        # OT1: /welcome, the getting-started list for a work account without a purchase, exists with the Marketplace routes
        "WELCOME_LIST": "1" if _marketplace_on() else "",
        **_check_sources_vars(),                                          # CHKSRC1: the system pages' text on /check's panels
        **_legal().company_vars(),                                        # G1: company details, placeholders where unset
        "LABEL_CHECK": CHECK_LABEL, "LABEL_CONNECT": CONNECT_LABEL,          # n149: the two ways in, one label each
        # n75: how much the hosted tools count, read from server.py (R5's sample and query budget, validate_plan's default)
        **_counting_limits(),
        "ASSET_V": asset_version(),
        "PARTNER_SIGNIN": "1" if os.environ.get("PARTNER_SIGNIN", "").strip() in {"1", "true", "yes"} else "",
        # the privacy page states what this deployment keeps: console logs in Log Analytics or nowhere, org hashes or none
        "LOGS_KEPT_DAYS": _days(os.environ.get("KRUSGRAPH_LOG_RETENTION_DAYS", "")),
        "LOGS_NOT_KEPT": "" if _days(os.environ.get("KRUSGRAPH_LOG_RETENTION_DAYS", "")) else "1",
        "USAGE_ORG": "1" if os.environ.get("KRUSGRAPH_USAGE_SALT", "").strip() else "",
        # RT1: the privacy page says whether the four activity days per organisation are recorded (activity.py)
        "ACTIVITY_DATES": "1" if _activity_on() else "", "NO_ACTIVITY_DATES": "" if _activity_on() else "1",
        # ORGLOG1: whether a row per organisation is kept (org_log.py), for /privacy, /it, /trust and the docs
        "ORG_LOG": "1" if _org_log_on() else "", "NO_ORG_LOG": "" if _org_log_on() else "1",
        # RENEW1: whether Microsoft Marketplace is asked if each subscription renews (renewal_watch.py), for /privacy
        "RENEWAL_WATCH": "1" if _renewal_watch_on() else "", "NO_RENEWAL_WATCH": "" if _renewal_watch_on() else "1",
        "RATE_LIMITS": "" if os.environ.get("KRUSGRAPH_RATE_LIMITS", "1").strip().lower() in {"0", "off", "false", "no"} else "1",
        # client registration for MCP clients other than Claude (registration.py) keeps a few sign-in records; the page says which
        "CLIENT_REGISTRATION": "1" if _registration_on() else "", "NO_CLIENT_REGISTRATION": "" if _registration_on() else "1",
        # SWEEP1: how the expired sign-in records are swept, for the pages that say it: only when a new record is written,
        # or also on a timer (KRUSGRAPH_TOKEN_SWEEP_TIMER, token_sweep.py). SWEEP_ON_* (privacy) are both empty without client registration; SWEEP_WHEN is /trust's half sentence.
        "SWEEP_WHEN": (f"which runs on a timer, every {_sweep_minutes()} minutes, and when a new sign-in record is written"
                       if _sweep_timer_on() else "which starts when a new sign-in record is written and not on a timer"),
        "SWEEP_ON_PUT": "1" if _registration_on() and not _sweep_timer_on() else "",
        "SWEEP_ON_TIMER": "1" if _registration_on() and _sweep_timer_on() else "",
        "SWEEP_MINUTES": _sweep_minutes(),
        # the MCP clients the site names as working with the hosted service, and the address for those that register
        "MCP_CLIENTS": _clients_sentence(), "CONNECT_URL": mcp_base(url) + "/mcp/connect", "CONNECT_TESTED": _connect_tested(),
        "CONNECT_URL_OAUTH": mcp_base(url) + "/oauth",
        "READ_URL": mcp_base(url) + "/mcp/read",                          # MCPRO1: the read-only address (read_address.py)
        # n169: the address Claude's connector dialog takes. Live on 8 November 2026: Claude's new custom-connector dialog
        # registers itself as an OAuth client, which /mcp does not offer ("Automatic client registration isn't supported"),
        # so with client registration on Claude uses /mcp/connect with "Register automatically"; /mcp keeps working for
        # connectors added before.
        "CLAUDE_URL": (mcp_base(url) + "/mcp/connect") if _registration_on() else url,
        "CLAUDE_WHY": CLAUDE_WHY if _registration_on() else "",
        # DIRLINK1: the listing in Claude's connector directory, on the hosted krusgraph.com only (empty elsewhere)
        "CLAUDE_DIRECTORY": CLAUDE_DIRECTORY_URL if _directory_on(url) else "", "CLAUDE_DIRECTORY_SERVER": CLAUDE_DIRECTORY_SERVER,
        "CLAUDE_PATH": CLAUDE_PATH,                                       # CN1: the menu path in Claude, one source (start_guide.py)
        # n146: one instruction for Claude Code on every page that gives one (llms.txt, and {{CLAUDE_CODE_CONNECT}} for /docs)
        "CLAUDE_CODE_CONNECT": _claude_code_connect(product.lower(), url, domain),
        # n73: Lovable's two rows in tool_status.CLIENTS (as an MCP client, and reading the API), for /lovable
        "LOVABLE_MCP_STATUS": _client_status("Lovable", "via MCP"), "LOVABLE_API_STATUS": _client_status("Lovable", "via the GraphQL API"),
        # n68: where Microsoft sends the admin after the consent on /start (CONSENT_PATH); the encoded form goes in the link
        "CONSENT_URL": "https://" + domain + CONSENT_PATH, "CONSENT_URL_ENC": quote("https://" + domain + CONSENT_PATH, safe=""),
        "REGISTRATION_WHERE": ("the server's memory (lost when it restarts)"
                               if os.environ.get("KRUSGRAPH_REGISTRATION_STORE", "").strip().lower() == "memory"
                               else "an Azure Table Storage table of ours in the service's Azure region"),
        # the test status, from tool_status: the live run's date and what it covered, and each tool's status in a sentence
        "LIVE_RUN_DATE": ts.LIVE_RUN_DATE, "LIVE_RUN_SUMMARY": ts.LIVE_RUN_SUMMARY, "CREATE_API_STATUS": ts.create_api_status(), "CREATE_API_WORD": ts.create_api_word(),
        "CREATE_API_PLAIN": ts.create_api_plain(),           # n234: the visitor pages' few plain words
        "EXPERIMENTAL_BUILDS": ts.experimental_builds(),
        # n234: a visitor page says at most a plain qualifier per tool (tool_status.plain); the record stays in docs/
        **{f"STATUS_{name.upper()}": ts.plain(name) for name in ts.STATUS},
        **{f"SHORT_{name.upper()}": ts.plain(name) for name in ts.STATUS},
        # the sources with their status, as the hub and the docs' "Why" section give it (tool_status.SOURCES)
        # DOCS2: the tools the hosted server's tools/list holds by default (tool_listing.DEFAULT, SM4), for the tool table
        "DEFAULT_TOOL_COUNT": str(len(_default_tools())), "DEFAULT_TOOLS": ", ".join(f"`{n}`" for n in _default_tools()),
        # MR1: match_records' availability follows its switch (record_match.on, KRUSGRAPH_MATCH_RECORDS), so /docs never
        # says "not switched on" while it is on, nor the reverse
        **_match_records_vars(),
        **_trace_vars(),
        "APP_LINE": _app_line(), "APP_FILM_LINE": _app_film_line(),        # APP2: the app's availability (ways_in)
        "SOURCES_STATUS": _listed([f"a {n[0].lower() + n[1:] if n != 'SQL database' else n}" + ("" if t else " (experimental)")
                                    for n, t in ts.SOURCES]).replace(" and a ", " or a "),
    }


def _app_line() -> str:
    from . import ways_in
    return ways_in.app_line()


def _app_film_line() -> str:
    from . import ways_in
    return ways_in.film_line()


def _match_records_vars() -> dict[str, str]:
    from .record_match import on
    from .migration_tools import on as migration_on
    from .repo_hints import on as repo_on
    from .tool_listing import changes_on
    from . import ingest_plan, sweep_apply, sweep_readers                     # SWALL3: their rows in the tool table
    # DOCSGAP1: a tool whose status exists only with its switch (tool_status: LFD5, GR1, SCAN2) is named in the docs'
    # entry for switch-registered tools only while that switch is on
    return _switch_tools({"MATCH_RECORDS_ON": on(), "CHANGES_ON": changes_on(), "REPO_HINTS_ON": repo_on(),
                          "MIGRATION_TOOLS_ON": migration_on(), "INGEST_PLAN_ON": ingest_plan.on(), "SWEEP_ON": sweep_readers.on(),
                          "SWEEP_APPLY_ON": sweep_apply.on()})


def _switch_tools(tools: dict[str, bool]) -> dict[str, str]:
    return {name: "1" if is_on else "" for name, is_on in {**tools, "MATCH_RECORDS_OFF": not tools["MATCH_RECORDS_ON"],
                                                           "NO_SWITCH_TOOLS": not any(tools.values())}.items()}


def _trace_vars() -> dict[str, str]:                                          # COLLIN1: the docs link /trace while it answers
    from .column_trace.page import on
    return {"COLUMN_TRACE_ON": "1" if on() else ""}


def _registered_vars() -> dict[str, str]:
    """SWALL3: the same variables from what this server registered. A tool's switch is read when the server is imported, and
    some are also read on each request (/app's Clean up view reads KRUSGRAPH_SWEEP): the docs' tool table and its entries
    describe the tools that have a status here, whatever the environment says later."""
    from .tool_status import STATUS
    return _switch_tools({var: tool in STATUS for var, tool in (
        ("MATCH_RECORDS_ON", "match_records"), ("CHANGES_ON", "propose_change"), ("REPO_HINTS_ON", "analyze_repo"),
        ("MIGRATION_TOOLS_ON", "migration_plan"), ("INGEST_PLAN_ON", "ingest_plan_draft"), ("SWEEP_ON", "cost_sweep"),
        ("SWEEP_APPLY_ON", "sweep_apply"))})


def _default_tools() -> tuple[str, ...]:
    """DOCS2: the default tools/list of the hosted server (SM4); the others answer when called by name."""
    from .tool_listing import default_names
    return default_names()


# n169: one line on why Claude uses /mcp/connect (shown wherever the Claude address is given, registration on only)
CLAUDE_WHY = ("Why /mcp/connect: Claude’s connector dialog now registers itself as a client, and /mcp/connect is the address "
              "that accepts that; connectors added earlier with /mcp keep working.")
# DIRLINK1 (15 December 2026): Krusgraph's listing in Claude's connector directory, a community connector, and the
# server address the listing gives. Shown only where the public MCP address is that address (the hosted krusgraph.com),
# so a self-hosted copy never sends its users to someone else's listing (as discovery.glama_json).
CLAUDE_DIRECTORY_URL = "https://claude.ai/directory/connectors/krusgraph"
CLAUDE_DIRECTORY_SERVER = "https://krusgraph.com/mcp"


def _directory_on(url: str | None = None) -> bool:
    url = os.environ.get("MCP_PUBLIC_URL", "") if url is None else url
    return url.strip().rstrip("/") == CLAUDE_DIRECTORY_SERVER


from .start_guide import CLAUDE_PATH  # noqa: E402  (CN1: the menu path in Claude; /start, the docs, the home page, llms.txt)
from . import math_render  # noqa: E402  (MATH1: typeset formulas on the docs pages)
CLAUDE_STEP = "keep “Register automatically” selected (no client ID or secret), add it, then sign in with Microsoft now"


def _claude_code_connect(low: str, url: str, domain: str) -> str:
    """How Claude Code connects to this server, from tool_status.CLIENTS and whether client registration is on."""
    from .tool_status import CLIENTS
    c = next(c for c in CLIENTS if c.name == "Claude Code")
    if _registration_on():
        connect = mcp_base(url) + "/mcp/connect"
        return (f"`claude mcp add --transport http {low} {connect}`: Claude Code registers itself at /mcp/connect and signs in "
                f"with Microsoft. {c.status}.")
    return (f"`claude mcp add --transport http {low} {url}` takes the URL, but Claude Code's local sign-in redirect is not "
            f"registered on the Entra app, and client registration is off on this server, so it cannot sign in "
            f"to {domain} today.")


def _counting_limits() -> dict[str, str]:
    """plan_backend's R5 reads the first R5_SAMPLE distinct values of a candidate column with at most R5_MAX_QUERIES
    counting queries; validate_plan checks up to max_items keys and relationships (its default). From server.py, so the
    docs cannot drift from the code: the loaded module when the server runs, else its source (importing server.py
    needs the Entra settings, and the pages also render on the local demo and in tests without them)."""
    import ast
    import inspect
    import sys
    server = sys.modules.get("fabric_backend.server")
    if server is not None:
        return {"R5_SAMPLE": str(server.R5_SAMPLE), "R5_MAX_QUERIES": str(server.R5_MAX_QUERIES),
                "VALIDATE_MAX_ITEMS": str(inspect.signature(server.validate_plan).parameters["max_items"].default)}
    tree = ast.parse((HERE / "server.py").read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple):      # R5_SAMPLE, R5_MAX_QUERIES = 200, 20
            for name, value in zip(node.targets[0].elts, node.value.elts):
                if name.id in ("R5_SAMPLE", "R5_MAX_QUERIES"):
                    out[name.id] = str(ast.literal_eval(value))
        if isinstance(node, ast.FunctionDef) and node.name == "validate_plan":
            args = node.args
            defaults = dict(zip([a.arg for a in args.args][len(args.args) - len(args.defaults):], args.defaults))
            out["VALIDATE_MAX_ITEMS"] = str(ast.literal_eval(defaults["max_items"]))
    assert set(out) == {"R5_SAMPLE", "R5_MAX_QUERIES", "VALIDATE_MAX_ITEMS"}, out
    return out


def _client_status(name: str, where: str) -> str:
    """One client row of tool_status.CLIENTS on a visitor page (n234): "experimental" when its row says so, else nothing;
    the dates and notes behind it stay in tool_status and docs/."""
    from .tool_status import CLIENTS
    c = next(c for c in CLIENTS if c.name == name and c.where.startswith(where))
    return "experimental" if c.status == "Experimental" else ""


def _activity_on() -> bool:
    from .activity import enabled
    return enabled()


def _org_log_on() -> bool:
    from .org_log import enabled
    return enabled()


def _renewal_watch_on() -> bool:
    from .renewal_watch import enabled
    return enabled()


def _registration_on() -> bool:
    from .registration import effective
    return effective()                                  # review L17: not the flag alone; a layer that refused is off


def _sweep_timer_on() -> bool:
    from .token_sweep import enabled
    return enabled()


def _sweep_minutes() -> str:
    """SWEEP1: the timer's cadence as the pages give it, from token_sweep's constants: "10 to 12"."""
    from .token_sweep import EVERY, JITTER
    return f"{EVERY // 60} to {(EVERY + JITTER) // 60}"


def _listed(names: list[str]) -> str:
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def _clients_sentence() -> str:
    """"Claude", or "Claude, VS Code and Cursor" once client registration is on (n82; "(and, Experimental, ...)" for a
    client whose row is Experimental)
    (tool_status.clients_working); a client not tested end to end is never named as plainly as Claude (n30)."""
    from .tool_status import CLIENTS, clients_working
    status = {c.name: c.status for c in CLIENTS}
    names = clients_working(_registration_on())
    tested = [c for c in names if status[c] == "Tested end to end"]
    other = [c for c in names if c not in tested]
    return _listed(tested) + (f" (and, Experimental, {_listed(other)})" if other else "")


def _connect_tested() -> str:
    """n234: which clients at /mcp/connect are experimental, in plain words (no dates, no test record)."""
    from .tool_status import CLIENTS
    other = [c.name for c in CLIENTS if c.path == "/mcp/connect" and c.status != "Tested end to end"]
    return f"{_listed(other)} {'is' if len(other) == 1 else 'are'} experimental" if other else ""


# n68: one click per client. The deep links follow the clients' documented install links: VS Code's
# `vscode:mcp/install?<url-encoded JSON {name,type,url}>` (and `vscode-insiders:` for Insiders), Cursor's
# `cursor://anysphere.cursor-deeplink/mcp/install?name=<name>&config=<base64 JSON {url}>`; Claude and Lovable take the
# address pasted in their own settings. Formats as written in the VS Code docs (Copilot: MCP servers, "URL handler") and
# the Cursor docs (MCP: install links); they could not be re-read from this build (the docs hosts are not reachable from
# it), so a check against those pages is part of the first live try. The clients that register themselves are offered
# only when client registration is on (/mcp/connect exists then) and, for VS Code and Cursor, once tool_status records
# them as signed in there (the hub's rule); Claude always.
def connect_links() -> dict[str, str]:
    import base64
    import json
    from urllib.parse import quote
    v = _vars()
    install = lambda scheme: scheme + ":mcp/install?" + quote(json.dumps({"name": v["PRODUCT"], "type": "http", "url": v["CONNECT_URL"]}, separators=(",", ":")), safe="")
    return {"vscode": install("vscode"), "vscode_insiders": install("vscode-insiders"),
            "cursor": "cursor://anysphere.cursor-deeplink/mcp/install?name=" + quote(v["PRODUCT"], safe="") + "&config="
                      + base64.b64encode(json.dumps({"url": v["CONNECT_URL"]}, separators=(",", ":")).encode()).decode(),
            "claude": "https://claude.ai/customize/connectors"}


# n80: the first question the Connect menu offers to copy: read-only, and it needs no workspace name (list_workspaces
# takes no arguments, and the server's instructions start there); the tools it leads to are FIRST_QUESTION_TOOLS, all of
# them reading (tests/test_site.py checks both against server.py and tool_status).
FIRST_QUESTION = ("List my Fabric workspaces, then map how the tables in the lakehouse I choose connect, and check the "
                  "links against the rows.")
FIRST_QUESTION_TOOLS = ("list_workspaces", "list_sources", "plan_backend", "validate_plan")


def consent_link(client_id: str | None = None) -> str:
    """The admin consent link of /start's step 1, with /consent/done as where Microsoft brings the admin back.
    APCONS1: `client_id` names the app registration when the caller holds it (/app's EntraConfig), else ENTRA_CLIENT_ID."""
    from urllib.parse import quote
    v = _vars()
    cid = v["CLIENT_ID"] if client_id is None else quote(client_id, safe="")
    from .self_host import authority_tenant                # SELFHOST1: organizations, or the one tenant
    return (f"https://login.microsoftonline.com/{authority_tenant()}/adminconsent?client_id=" + cid
            + "&redirect_uri=" + v["CONSENT_URL_ENC"])


def admin_note(client_id: str | None = None) -> str:
    """n80: the note a person copies to their admin (the Connect menu, and the page after a sign-in that stopped for want
    of admin consent, MCP and, since APCONS1, /app): the consent link, what is approved, and /it. Copying sends nothing."""
    from . import approval                              # CONSENT1: the same words as the tools' answers and /start's e-mail
    return approval.note(consent_link(client_id), f"{site_url()}/it", name=_vars()["PRODUCT"])


# n170: "Try in Claude" on /start and the home page. The first question, word for word as the founder asked for it.
TRY_QUESTION = FIRST_QUESTION                    # the same question the connect chooser copies
CLAUDE_NEW = "https://claude.ai/new"
# Claude Desktop opens claude://claude.ai/new?q=... with q in the prompt field, for the person to read before sending.
# Source: Anthropic's support article "Open Claude Desktop with a link"
# (https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link, dated 30 June 2026, read on
# 8 November 2026): "New chat ... q: Text to prefill in the prompt field"; "All parameter values must be URL-encoded".
# No Anthropic page documents a prefilled prompt for https://claude.ai/new in a browser, so the web button copies the
# question and opens a new chat, and says so.
CLAUDE_DESKTOP_NEW = "claude://claude.ai/new?q="


def try_in_claude_html(connect_href: str, short: bool = False) -> str:
    """The Try in Claude button: copies TRY_QUESTION (site.js, [data-try-claude]) and opens claude.ai/new in a new tab
    (a plain link, so it opens without JavaScript too); next to it the Claude Desktop link that fills the question in,
    and "connect Krusgraph first" pointing at step 3 of /start. n206: short=True (the home page) keeps the two buttons;
    HOME2: without a line under them, only the empty status line site.js writes "Copied ..." into; /start keeps the long note."""
    from urllib.parse import quote
    e = lambda x: html.escape(x, quote=True)
    p = e(_vars()["PRODUCT"])
    head = (f'<div class="try-claude"><p class="ctas try-claude-row">'
            f'<a class="btn primary" href="{CLAUDE_NEW}" target="_blank" rel="noopener" data-try-claude data-question="{e(TRY_QUESTION)}">Try in Claude</a>'
            f'<a class="btn ghost small" href="{e(CLAUDE_DESKTOP_NEW + quote(TRY_QUESTION, safe=""))}" data-desktop-link>Open in Claude Desktop</a></p>')
    if short:
        return head + '<p class="muted tiny try-claude-note" role="status" aria-live="polite"></p></div>'
    return (head +
            f'<p class="muted tiny try-claude-note" role="status" aria-live="polite">Connect {p} first (<a href="{e(connect_href)}">the steps above</a>). '
            f'The button copies the first question, <q>{e(TRY_QUESTION)}</q>, and opens a new chat on claude.ai: paste it there. '
            f'claude.ai has no documented way to fill in a chat from a link; Claude Desktop does, and its link fills the question in for you to send.</p></div>')


def connect_menu_html(where: str) -> str:
    """The Connect button and its chooser: `where` is "start" (n149: step 3 of /start, "Choose your client"; the home
    page's hero has a plain link to /start instead) or "pop" (the panel opens over the page; n91: the hub's
    inline chooser is gone, the hub's node links to /start instead). A <details>, so it works without JavaScript; the copy buttons
    need it (site.js). n80, the founder's brief of 2 November 2026: Claude first and open (its connectors page, the address
    to copy, a first question to copy), Lovable under it, the other clients folded at the bottom (VS Code, then Cursor),
    and the admin line last, with a note to copy for the admin. No address is printed: each copy button holds the one
    its client needs."""
    v = _vars()
    e = lambda x: html.escape(x, quote=True)
    p, links = e(v["PRODUCT"]), connect_links()
    mcp, connect = e(v["CLAUDE_URL"]), e(v["CONNECT_URL"])           # n169: Claude's address is /mcp/connect with registration on
    from .tool_status import CLIENTS, clients_working
    reg = _registration_on()
    working = clients_working(reg)                 # VS Code and Cursor only once the hosted service has signed them in, as in the hub
    # n82: "Experimental: " only before a client whose MCP row in tool_status.CLIENTS says so (the founder's decision of
    # 2 November 2026: VS Code, Cursor and Lovable are Tested end to end)
    word = {c.name: c.status for c in CLIENTS if c.path}
    exp = lambda c: "" if word.get(c) == "Tested end to end" else "Experimental: "
    cap = lambda c, text: exp(c) + (text if exp(c) else text[0].upper() + text[1:])
    items = [f'<div class="connect-item connect-claude"><strong>Claude</strong>'
             f'<span class="connect-row"><a class="btn primary connect-main" href="{e(links["claude"])}" rel="noopener">Open Claude’s connectors</a>'
             f'<button type="button" class="btn secondary small" data-copy-text="{mcp}">Copy URL</button></span>'
             + ('<span class="muted tiny">Add → Add custom connector, paste the URL, keep “Register automatically” and sign in with Microsoft.</span>' if reg else
                f'<span class="muted tiny">Add → Add custom connector, paste the URL and sign in with Microsoft.</span>') +
             f'<span class="connect-row"><button type="button" class="btn ghost small" data-copy-text="{e(FIRST_QUESTION)}">Copy a first question</button></span>'
             f'<span class="muted tiny">Paste it in a new chat; it only reads.</span></div>']
    if reg:
        items.append(f'<div class="connect-item"><strong>Lovable</strong><span class="connect-row"><button type="button" class="btn secondary small" data-copy-text="{connect}">Copy URL</button></span>'
                     f'<span class="muted tiny">{cap("Lovable", "paste it under Connectors → Custom MCP, then Add &amp; authorize and sign in with Microsoft.")}</span></div>')
    other = []
    if "VS Code" in working:
        other.append(f'<div class="connect-item"><strong>VS Code</strong><span class="connect-row"><a class="btn primary small" href="{e(links["vscode"])}">Add to VS Code</a><a class="connect-alt" href="{e(links["vscode_insiders"])}">Insiders</a></span>'
                     f'<span class="muted tiny">{cap("VS Code", "opens VS Code, which asks before it adds the server; then you sign in with Microsoft.")}</span></div>')
    if "Cursor" in working:
        other.append(f'<div class="connect-item"><strong>Cursor</strong><span class="connect-row"><a class="btn primary small" href="{e(links["cursor"])}">Add to Cursor</a></span>'
                     f'<span class="muted tiny">{cap("Cursor", "opens Cursor’s install dialog; then you sign in with Microsoft.")}</span></div>')
    if other:
        items.append(f'<details class="connect-other"><summary>Other clients<span class="connect-caret" aria-hidden="true"></span></summary>{"".join(other)}</details>')
    guide = "" if where == "start" else '<span>Step by step: <a href="/start">the set-up guide</a>.</span>'
    label = "Choose your client" if where == "start" else "Connect"
    return (f'<details class="connect connect-{where}" data-connect id="connect">\n'
            f'<summary class="btn secondary">{label}<span class="connect-caret" aria-hidden="true"></span></summary>\n'
            f'<div class="connect-panel" role="group" aria-label="Add {p} to your client">\n<p class="connect-h">Add {p} to</p>\n{"".join(items)}\n'
            f'<p class="tiny connect-foot">Your admin approves {p} once; every call runs with your own Fabric permissions.'
            f'<span class="connect-row"><button type="button" class="btn ghost small connect-admin" data-copy-text="{e(admin_note())}">Copy a note to your admin</button>'
            f'{guide}</span></p>\n'
            f'</div>\n</details>')


HUB_LINK = "Connect {p} to Claude: the guide"     # n91: the name of the hub's node, a link to /start


def hub_status_note(clients: list[str]) -> str:
    """n95: the one line under the hub that keeps the statuses the hub no longer marks, all from tool_status: which
    sources are tested end to end and which are experimental, any client named there that is not tested end to end, and
    that some items need a permission the hosted service does not ask for today (tool_status.OPERATOR)."""
    from . import tool_status as ts
    tested = [n for n, t in ts.SOURCES if t]
    other = [n for n, t in ts.SOURCES if not t]
    parts = []
    if tested:
        parts.append(f"{_listed(tested)} {'is' if len(tested) == 1 else 'are'} tested end to end")
    if other:
        parts.append(f"{_listed(other)} {'is' if len(other) == 1 else 'are'} experimental")
    named = list(clients) + ["Lovable"]
    shown = {c.name: c.status for c in ts.CLIENTS if c.path}                 # an MCP client, at its address
    shown.update({c.name: c.status for c in ts.CLIENTS if not c.path})      # Lovable's row: the app builder over the API
    untested = [c for c in named if shown.get(c) and shown[c] != "Tested end to end"]
    if untested:
        parts.append(f"{_listed(untested)} {'is' if len(untested) == 1 else 'are'} experimental as {'a client' if len(untested) == 1 else 'clients'}")
    out = "; ".join(parts)
    out = out[:1].upper() + out[1:] + "." if out else ""
    if any(ts.STATUS[tool].available == ts.OPERATOR for _, tool in ts.BUILDS):
        out += " Some items need a permission the hosted service does not ask for today."
    return out.strip()


def hub_html() -> str:
    """The start page's hub under the hero (the founder's brief of 27 October 2026): your data in Fabric and what {{PRODUCT}}
    builds there on the left, {{PRODUCT}} in the middle, where you build on the right, joined by lines as in the graph.
    n95: the cards carry names only, no status tags; the statuses are said once, in a muted line under the hub built from
    tool_status (hub_status_note), with a link to /docs#test-status; an MCP client is named only once it has signed
    in to the hosted service (Cursor and VS Code through client registration). Text names only, no third-party logos;
    the visual is hidden from screen readers, which get the same as one paragraph. n68: the middle node is the logo (the
    mark and the wordmark; the mark alone under 720 px) in the same faint coral frame. n91 (the founder's decision of 2 November
    2026): no Connect chooser in the "Your data in Fabric" card (the hero's stays); the node in the middle is a link to
    /start, the set-up guide, and the one part of the visual screen readers and the keyboard get, named for where it leads."""
    from . import tool_status as ts
    v = _vars()
    p, low = html.escape(v["PRODUCT"]), html.escape(v["PRODUCT_LOWER"])
    clients = ts.clients_working(_registration_on())

    sources = "".join(f"<li><b>{n}</b></li>" for n, _ in ts.SOURCES)
    builds = "".join(f"<li><b>{n}</b></li>" for n, _ in ts.BUILDS)
    where = "".join(f'<li><b>{html.escape(c)}</b><span class="hub-via">via MCP</span></li>' for c in clients)
    where += '<li><b>Lovable</b><span class="hub-via">via the GraphQL API</span></li>'
    note = hub_status_note(clients)
    said = (f"Your data in Fabric: " + _listed([n for n, _ in ts.SOURCES]) + ". " + note + " "
            f"In the middle, {p}: one plan, with the rule behind every relationship. "
            f"What {p} builds in Fabric from that plan: " + _listed([n for n, _ in ts.BUILDS]) + ". "
            f"Where you build: {_listed(clients)} {'connects' if len(clients) == 1 else 'connect'} to {p} through MCP, and "
            f"Lovable uses the GraphQL API {p} makes in Fabric rather than {p} itself.")
    makers = ["Microsoft", "Anthropic"] + (["Anysphere"] if "Cursor" in clients else []) + ["Lovable"]
    return f"""<section class="wrap connects" aria-label="What {p} connects">
  <p class="visually-hidden">{said}</p>
  <div class="hub">
    <div class="hub-group hub-src c-coral"><p class="hub-h" aria-hidden="true">Your data in Fabric</p><ul aria-hidden="true">{sources}</ul></div>
    <span class="hub-link hub-link-src" aria-hidden="true"></span>
    <div class="hub-group hub-build c-sage" aria-hidden="true"><p class="hub-h">What {p} builds in Fabric</p><ul>{builds}</ul></div>
    <span class="hub-link hub-link-build" aria-hidden="true"></span>
    <div class="hub-mid"><span class="hub-node"><a class="c-hub c-hub-logo hub-go" href="/start" aria-label="{HUB_LINK.format(p=p)}">{_LOGO}<span class="c-hub-word" aria-hidden="true">{low}</span></a><i class="hub-end" aria-hidden="true"></i></span><span class="hub-sub" aria-hidden="true">one plan, the rule behind every relationship</span></div>
    <div class="hub-group hub-where c-mustard" aria-hidden="true"><p class="hub-h">Where you build</p><ul>{where}</ul></div>
  </div>

  <p class="muted tiny connects-status"><span aria-hidden="true">{html.escape(note)}</span> <a href="/docs#test-status">Status per tool</a></p>
  <p class="muted tiny connects-note">Independent product, not made by {_listed(makers).replace(" and ", " or ")}.</p>
</section>"""


def _legal():
    from . import legal
    return legal


def _days(value: str) -> str:
    value = value.strip()
    return value if value.isdigit() and int(value) > 0 else ""


def _fill(text: str, escape: bool = True) -> str:
    """{{VAR}} → value. HTML-escaped by default (templates); the Markdown pages escape during rendering instead."""
    v = _vars()
    return re.sub(r"\{\{(\w+)\}\}", lambda m: (html.escape(v[m.group(1)], quote=True) if escape else v[m.group(1)]) if m.group(1) in v else m.group(0), text)


def _conditional(text: str, v: dict[str, str]) -> str:
    """{{#IF NAME}}…{{/IF}} blocks: kept when the variable is non-empty, removed otherwise."""
    return re.sub(r"\{\{#IF (\w+)\}\}(.*?)\{\{/IF\}\}", lambda m: m.group(2) if v.get(m.group(1)) else "", text, flags=re.S)


# ------------------------------------------------------------------ markdown (docs, privacy) --------------------

def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", s).lower()).strip("-")


_FIGURE = re.compile(r"^<!-- figure:([a-z0-9-]+) -->$")


DEMO_APP_URL = "https://demo.krusgraph.com"   # n147: the live Shop Desk example opens in a new tab
NEW_TAB = ' target="_blank" rel="noopener"'


# n157: the overview film. One element, used on the home page (after the hero) and at the top of /docs; the files are
# the compressed web version in static/media (the masters stay out of the repository). Nothing loads before play.
FILM_MP4 = "/static/media/krusgraph-overview-web.mp4"
FILM_MP4_4X5 = "/static/media/krusgraph-overview-web-4x5.mp4"   # n161: phones get the 4:5 version (same narration, same captions)
FILM_PHONE = "(max-width: 640px)"                                 # the same breakpoint as site.css's rule for the frame
FILM_POSTER = "/static/media/krusgraph-overview-poster.webp"
FILM_VTT = "/static/media/krusgraph-overview.en.vtt"
# n160: no visible note under the heading; the film's end card carries the disclosure, and the video says it to
# assistive technology through its aria-label.
FILM_LABEL = "Krusgraph overview film, synthetic demo data, AI-generated voice"


# YT1: the demo film on YouTube, on the home page in the replay's former place (the replay moved to "What you can ask").
# The id is this one constant; anything that is not an 11-character YouTube id (the placeholder "PENDING_ID") renders
# nothing, so a page without a film ships rather than a broken one. The page carries a local poster and a link to
# youtube.com; only a click makes site.js insert the youtube-nocookie.com player (the home page's frame-src allows
# that host and nothing else, server.py).
DEMO_YOUTUBE_ID = "er9fKRlidHA"
DEMO_FILM_TITLE = "From raw data to checked relationships and the items you choose"   # HERO1: no time claim
DEMO_FILM_LENGTH = "8:14"
DEMO_FILM_POSTER = "/static/media/krusgraph-demo-film-poster.webp"
DEMO_FILM_NOTE = "Opens YouTube (youtube-nocookie.com). Synthetic data, AI voice."
_YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def demo_film_html(video_id: str | None = None) -> str:
    """YT1: the click-to-load facade for the YouTube demo film. Without JavaScript it is a plain link to the film on
    youtube.com; with it, a click puts the youtube-nocookie.com player in its place (site.js). Empty while the id is a
    placeholder."""
    vid = DEMO_YOUTUBE_ID if video_id is None else video_id
    if not _YOUTUBE_ID.fullmatch(vid):
        return ""
    title = html.escape(DEMO_FILM_TITLE)
    return (f'    <figure class="demo-yt" id="demo-film" data-yt-id="{vid}" data-yt-title="{title}">\n'
            f'      <a class="demo-yt-facade" href="https://www.youtube.com/watch?v={vid}" rel="noopener">\n'
            f'        <img src="{DEMO_FILM_POSTER}" width="1280" height="630" alt="" loading="lazy" decoding="async">\n'
            f'        <span class="demo-yt-bar"><span class="demo-yt-play" aria-hidden="true"></span>'
            f'<span class="visually-hidden">Play the film on YouTube: </span>'
            f'<span class="demo-yt-title"><span class="demo-yt-name">{title}</span> <span class="demo-yt-len">{DEMO_FILM_LENGTH}</span></span></span>\n'
            f'      </a>\n'
            f'      <figcaption class="muted tiny">{html.escape(DEMO_FILM_NOTE)}</figcaption>\n'
            f'    </figure>')


def replay_html() -> str:
    """YT1: the replay of Krusgraph's answers (n47, n154, n165), moved unchanged from the home page's hero to the docs
    page "What you can ask"; site.js's .session wiring (Pause, the two links) works on any page."""
    return _fill(_read("session_replay.html")).rstrip("\n")


def film_html(heading: bool = True, hero: bool = False) -> str:
    """The overview film: a native <video> with controls, preload="none", a poster and an English captions track.
    n196: hero=True is the home page's film, directly under the headline and the buttons: muted, looping, playsinline,
    preload="metadata", and a visible Pause/Play button. site.js starts it unless the visitor prefers reduced motion,
    when the poster stays and nothing plays until asked; the page has no autoplay attribute for that reason."""
    attrs = ('controls muted loop playsinline preload="metadata" data-film-hero' if hero else 'controls preload="none" playsinline')
    toggle = ('\n    <button type="button" class="film-toggle" aria-controls="film-video" hidden>'
              '<span class="film-toggle-icon" aria-hidden="true"></span><span class="film-toggle-text">Play the film</span></button>'
              if hero else "")
    vid = ' id="film-video"' if hero else ""
    video = (f'<figure class="film-frame">\n'
             f'    <video{vid} {attrs} width="1920" height="1080" poster="{FILM_POSTER}" aria-label="{FILM_LABEL}"'
             f' data-film-wide="{FILM_MP4}" data-film-tall="{FILM_MP4_4X5}">\n'
             f'      <source media="{FILM_PHONE}" src="{FILM_MP4_4X5}" type="video/mp4">\n'
             f'      <source src="{FILM_MP4}" type="video/mp4">\n'
             f'      <track kind="captions" srclang="en" label="English" src="{FILM_VTT}" default>\n'
             f'      <p>Your browser cannot play this film. <a href="{FILM_MP4}">Download it as MP4</a>.</p>\n'
             f'    </video>{toggle}\n  </figure>')
    if hero:
        return f'    <div class="film film-hero" id="film">\n  {video}\n    </div>'
    if heading:
        return (f'<section class="wrap film" id="film" aria-labelledby="film-h">\n  <h2 id="film-h">See how it works</h2>\n'
                f'  {video}\n</section>')
    return f'<div class="film film-docs" id="film">\n  {video}\n</div>'


# LANG1: the pages in German (/de), Swiss Standard German (/ch, no sharp s), Danish (/dk) and Swedish (/sv). Each has the voiced 9:16
# "fika" film of its language (static/media/krusgraph-fika-<key>.mp4, a poster and captions in the page's language, the
# spoken sentences of the film's script). The menu, the footer and the pages they link to stay English and are marked
# lang="en"; <html lang> is the page's own, and the pages and the English home page name each other as hreflang
# alternates. Path: (BCP 47 language, media key, captions file's language, captions label, skip link, the <video>'s
# name, the fallback sentence and its link).
LANG_PAGES = {
    "/de": ("de", "de", "de", "Deutsch", "Zum Inhalt springen",
            "Kaffeepause: ein Film mit einem erfundenen Beispiel und synthetischen Daten, Stimme KI-generiert",
            "Ihr Browser kann diesen Film nicht abspielen.", "Als MP4 herunterladen"),
    "/ch": ("de-CH", "ch", "de", "Deutsch", "Zum Inhalt springen",
            "Kafipause: ein Film mit einem erfundenen Beispiel und synthetischen Daten, Stimme KI-generiert",
            "Ihr Browser kann diesen Film nicht abspielen.", "Als MP4 herunterladen"),
    "/dk": ("da", "dk", "da", "Dansk", "Spring til indhold",
            "Kaffepause: en film med et opdigtet eksempel og syntetiske data, AI-genereret stemme",
            "Din browser kan ikke afspille filmen.", "Hent den som MP4"),
    "/sv": ("sv", "sv", "sv", "Svenska", "Hoppa till innehållet",
            "Fika: en film med ett påhittat exempel och syntetiska data, rösten är AI-genererad",
            "Din webbläsare kan inte spela upp filmen.", "Ladda ner den som MP4"),
}
# the small Dannebrog of the Danish film (its script, "The flag": #C8102E with a white cross, 8.5 x 7), drawn, no file
DANNEBROG_SVG = ('<svg class="lang-flag" width="26" height="21" viewBox="0 0 8.5 7" role="img" aria-label="Dannebrog">'
                 '<rect width="8.5" height="7" fill="#C8102E"/><rect x="3" width="1" height="7" fill="#fff"/>'
                 '<rect y="3" width="8.5" height="1" fill="#fff"/></svg>')
# the Swiss flag for /ch, as small as the Dannebrog: a red square with the white cross in the federal proportions (the
# cross 20/32 of the side, each arm one sixth longer than it is wide), drawn, no file
SWISS_FLAG_SVG = ('<svg class="lang-flag" width="21" height="21" viewBox="0 0 32 32" role="img" aria-label="Schweizer Flagge">'
                  '<rect width="32" height="32" fill="#DA291C"/><rect x="13" y="6" width="6" height="20" fill="#fff"/>'
                  '<rect x="6" y="13" width="20" height="6" fill="#fff"/></svg>')
LANG_FLAGS = {"/dk": DANNEBROG_SVG, "/ch": SWISS_FLAG_SVG}
LANG_STYLE = """<style>
.lang-hero{padding-bottom:8px}
.lang-flag{vertical-align:-3px;margin-right:8px;border-radius:2px}
.lang-film{padding-top:0;padding-bottom:8px;text-align:center}
.lang-film-frame{margin:0 auto;max-width:360px;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);overflow:hidden}
.lang-film-frame video{display:block;width:100%;height:auto;aspect-ratio:9/16;background:var(--card-2)}
.lang-film-frame video:fullscreen{aspect-ratio:auto;object-fit:contain;background:#000}
.lang-film-note{max-width:560px;margin:10px auto 0}
.lang-text{max-width:720px}
.lang-steps{max-width:720px;padding-left:1.3em}
.lang-steps li{margin:0 0 10px}
.lang-cta{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0 8px}
.lang-vis{padding-top:8px;padding-bottom:8px}
.lang-vis-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;align-items:start;margin-top:12px}
.lang-vis-item{max-width:360px;width:100%;margin:0 auto;min-width:0}
.lang-vis-item h3{margin:14px 0 6px;font-size:1.05rem}
.lang-vis-item p{margin:0 0 6px}
.lang-vis-pill{display:inline-block;margin:12px 0 0;padding:2px 10px;border:1px dashed var(--line);border-radius:999px;font-size:.85rem}
.lang-vis-note{max-width:720px;margin:16px auto 0;text-align:center}
@media (max-width:820px){.lang-vis-grid{grid-template-columns:minmax(0,1fr)}}
</style>"""


def lang_film_video(path: str) -> str:
    """The film of a language page: native controls, playsinline, no autoplay, nothing loads before play, a poster, and
    captions in the page's language on by default (what is said, for a viewer with the sound off)."""
    lang, key, vtt, label, _skip, name, cannot, download = LANG_PAGES[path]
    mp4 = f"/static/media/krusgraph-fika-{key}.mp4"
    return (f'<video controls playsinline preload="none" width="1080" height="1920" poster="/static/media/krusgraph-fika-{key}-poster.webp"\n'
            f'      aria-label="{html.escape(name, quote=True)}">\n'
            f'      <source src="{mp4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="{lang}" label="{label}" src="/static/media/krusgraph-fika-{key}.{vtt}.vtt" default>\n'
            f'      <p>{cannot} <a href="{mp4}">{download}</a>.</p>\n'
            f'    </video>')


# LANG2: the three voiced VIS1 films (social/films/2026-12-05-vis1-*, round VIS1) on /de, /ch and /dk (and /sv), after the fika
# film: vision (from the question to the receipt), why (where reports go wrong) and open (not tied to one platform, a
# direction: planned, not built). Copies in static/media/krusgraph-vis1-<film>-<key>.mp4 (re-encoded with the index at
# the front), a poster from the film's cover and the film's own captions. VIS2-SV: the Swedish versions
# (social/films/2026-12-05-vis1-*-sv) on /sv in the same way.
# Film: the <video>'s name per page language. The headings and sentences are in the templates, from each film's manus.md.
LANG_VIS_FILMS = ("vision", "why", "open")
LANG_VIS_NAMES = {
    "de": {"vision": "Vision: vom Bericht zum Beleg", "why": "Warum: wo Berichte falsch werden",
           "open": "Offen: nicht an eine Plattform gebunden, geplant, noch nicht gebaut"},
    "ch": {"vision": "Vision: vom Bericht zur Quittung", "why": "Warum: wo Berichte falsch werden",
           "open": "Offen: nicht an eine Plattform gebunden, geplant, noch nicht gebaut"},
    "dk": {"vision": "Vision: fra rapport til kvittering", "why": "Hvorfor: hvor rapporter går galt",
           "open": "Åben: ikke bundet til én platform, planlagt, ikke bygget endnu"},
    "sv": {"vision": "Vision: från rapport till kvitto", "why": "Varför: där rapporter blir fel",
           "open": "Öppen: inte bunden till en plattform, planerad, inte byggd än"},
}
LANG_VIS_SUFFIX = {"de": ", ein Film mit einem erfundenen Beispiel und synthetischen Daten, Stimme KI-generiert",
                   "ch": ", ein Film mit einem erfundenen Beispiel und synthetischen Daten, Stimme KI-generiert",
                   "dk": ", en film med et opdigtet eksempel og syntetiske data, AI-genereret stemme",
                   "sv": ", en film med ett påhittat exempel och syntetiska data, rösten är AI-genererad"}


def lang_vis_video(path: str, film: str) -> str:
    """A VIS1 film on a language page: the same element as the fika film (controls, playsinline, preload="none", a
    poster, captions in the page's language on by default, no autoplay)."""
    lang, key, vtt, label, _skip, _name, cannot, download = LANG_PAGES[path]
    base = f"/static/media/krusgraph-vis1-{film}-{key}"
    name = LANG_VIS_NAMES[key][film] + LANG_VIS_SUFFIX[key]
    return (f'<video controls playsinline preload="none" width="1080" height="1920" poster="{base}-poster.webp"\n'
            f'      aria-label="{html.escape(name, quote=True)}">\n'
            f'      <source src="{base}.mp4" type="video/mp4">\n'
            f'      <track kind="captions" srclang="{lang}" label="{label}" src="{base}.{vtt}.vtt" default>\n'
            f'      <p>{cannot} <a href="{base}.mp4">{download}</a>.</p>\n'
            f'    </video>')


def lang_vars(path: str) -> dict[str, str]:
    lv = {"LANG_STYLE": LANG_STYLE, "LANG_FLAG": LANG_FLAGS.get(path, ""),
          "LANG_FILM": f'<figure class="lang-film-frame">\n    {lang_film_video(path)}\n  </figure>'}
    if LANG_PAGES[path][1] in LANG_VIS_NAMES:
        for name, film in (("LANG_VIS_VISION", "vision"), ("LANG_VIS_WHY", "why"), ("LANG_VIS_OPEN", "open")):
            lv[name] = f'<figure class="lang-film-frame">\n      {lang_vis_video(path, film)}\n    </figure>'
    return lv


def hreflang_links() -> str:
    """<link rel="alternate" hreflang> for the English home page and the language pages, the same set on each."""
    origin = site_url()
    alts = [("en", "/")] + [(v[0], p) for p, v in LANG_PAGES.items()] + [("x-default", "/")]
    return "\n".join(f'<link rel="alternate" hreflang="{code}" href="{html.escape(origin + p, quote=True)}">' for code, p in alts)


# W7: the approved SAP film of /sap (n242: page_templates/sap.html, the files static/media/krusgraph-sap-to-report*),
# also on the docs' "SAP on Fabric" page, where the founder looked for it (24 November 2026). The <video> is the same
# element as on /sap (tests/test_w7_docs_sap_film.py compares the two); sap.html keeps its own copy because n242 holds it.
SAP_FILM_MP4 = "/static/media/krusgraph-sap-to-report.mp4"
SAP_FILM_POSTER = "/static/media/krusgraph-sap-to-report-poster.webp"
SAP_FILM_VTT = "/static/media/krusgraph-sap-to-report.en.vtt"
SAP_FILM_LABEL = "The SAP joining problem: a film on a synthetic, SAP-shaped example, AI-generated voice"


def sap_film_video() -> str:
    """The SAP film's <video>: native controls, playsinline, nothing loads before play, a poster, English captions on."""
    return (f'<video controls playsinline preload="none" width="1920" height="1080" poster="{SAP_FILM_POSTER}"\n'
            f'      aria-label="{SAP_FILM_LABEL}">\n'
            f'      <source src="{SAP_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{SAP_FILM_VTT}" default>\n'
            f'      <p>Your browser cannot play this film. <a href="{SAP_FILM_MP4}">Download it as MP4</a>.</p>\n'
            f'    </video>')


def sap_film_docs_html() -> str:
    """The SAP film on the docs' "SAP on Fabric" page, with the disclosure of /sap and a link to /sap."""
    product = html.escape(_vars()["PRODUCT"])
    return ('<div class="sap-film-docs" id="sap-film">\n'
            f'  <figure class="sap-film-frame">\n    {sap_film_video()}\n  </figure>\n'
            '  <p class="muted tiny sap-film-note">The SAP joining problem: from SAP tables to a report, shown on our '
            f'SAP-shaped example, not data from an SAP system. Voice: AI-generated. {product} is independent and is not '
            'affiliated with SAP or Microsoft. The keys and links behind it are on <a href="/sap">the SAP page</a>.</p>\n'
            '</div>')


# ON3: the approved film on one shared Fabric IQ ontology over SAP and Dynamics 365 (synthetic example, AI voice and
# music), at the top of the docs page "Shared ontology" (DOCS.md, "Build from a plan"). The 16:9 web file, a poster and
# English captions as WebVTT; metadata only before play. The note under it is a figcaption, so the page's description
# stays its first paragraph. The film carries its captions in the picture (burned in), so the WebVTT track is offered in
# the player's captions menu and to assistive technology but is not on by default: on by default, Chromium drew the same
# line twice, over the film's own (checked at 1280 and 390 px, 26 November 2026). Adding `default` turns it on.
SHARED_FILM_MP4 = "/static/media/krusgraph-shared-ontology.mp4"
SHARED_FILM_POSTER = "/static/media/krusgraph-shared-ontology-poster.webp"
SHARED_FILM_VTT = "/static/media/krusgraph-shared-ontology.en.vtt"
SHARED_FILM_LABEL = "One shared Fabric IQ ontology over SAP and Dynamics 365: a film on a synthetic example, AI-generated voice and music"
SHARED_FILM_NOTE = "Synthetic example. Voice and music are AI-generated."


def shared_film_html() -> str:
    """The shared-ontology film: native controls, preload="metadata", playsinline, the poster, the English captions track."""
    return ('<figure class="so-film" id="shared-ontology-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="metadata" playsinline width="1920" height="1080" poster="{SHARED_FILM_POSTER}"\n'
            f'      aria-label="{SHARED_FILM_LABEL}">\n'
            f'      <source src="{SHARED_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{SHARED_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{SHARED_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{SHARED_FILM_NOTE}</figcaption>\n'
            '</figure>')


# DOC-BPS3 (the founder, 3 December 2026): film A, "Business Process Solutions explained", under the offer on the docs
# page "Business Process Solutions and Krusgraph". Drawn screens from Microsoft Learn,
# each tagged as an illustration; Lucy's voice, AI-generated. The ON3 pattern with preload="none" (MF2): only the poster
# loads before play. The captions are burned in, so the WebVTT track is offered but not on by default.
BPS_FILM_MP4 = "/static/media/krusgraph-business-process-solutions-explained.mp4"
BPS_FILM_POSTER = "/static/media/krusgraph-business-process-solutions-explained-poster.webp"
BPS_FILM_VTT = "/static/media/krusgraph-business-process-solutions-explained.en.vtt"
BPS_FILM_LABEL = "Business Process Solutions explained: a film from Microsoft Learn with drawn screens, AI-generated voice"
BPS_FILM_NOTE = ("Described from Microsoft Learn. The screens are drawn illustrations, not screenshots. Made with AI. "
                 "Krusgraph is independent and not affiliated with Microsoft.")


def bps_film_html() -> str:
    """Film A on the Business Process Solutions page: native controls, preload="none", playsinline, poster, captions."""
    return ('<figure class="so-film" id="bps-explained-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080" poster="{BPS_FILM_POSTER}"\n'
            f'      aria-label="{BPS_FILM_LABEL}">\n'
            f'      <source src="{BPS_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{BPS_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{BPS_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{BPS_FILM_NOTE}</figcaption>\n'
            '</figure>')


# DOC-MK2 (the founder, 3 December 2026): the film "Measure Killer and Krusgraph" on its docs page, under the
# opening. The pattern of film A: preload="none", only the poster loads before play; captions offered, not on by default.
MK_FILM_MP4 = "/static/media/krusgraph-measure-killer.mp4"
MK_FILM_POSTER = "/static/media/krusgraph-measure-killer-poster.webp"
MK_FILM_VTT = "/static/media/krusgraph-measure-killer.en.vtt"
MK_FILM_LABEL = "Measure Killer and Krusgraph: a film with drawn screens, AI-generated voice"
MK_FILM_NOTE = ("The screens are drawn illustrations, not screenshots. Made with AI. Synthetic data. Krusgraph is "
                "independent and not affiliated with Brunner BI or Microsoft.")


def mk_film_html() -> str:
    """The Measure Killer film: native controls, preload="none", playsinline, poster, captions."""
    return ('<figure class="so-film" id="mk-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080" poster="{MK_FILM_POSTER}"\n'
            f'      aria-label="{MK_FILM_LABEL}">\n'
            f'      <source src="{MK_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{MK_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{MK_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{MK_FILM_NOTE}</figcaption>\n'
            '</figure>')


MON_FILM_MP4 = "/static/media/krusgraph-monitor-erp.mp4"
MON_FILM_POSTER = "/static/media/krusgraph-monitor-erp-poster.webp"
MON_FILM_VTT = "/static/media/krusgraph-monitor-erp.en.vtt"
MON_FILM_LABEL = "Monitor ERP and Krusgraph: a film with drawn screens, AI-generated voice"
MON_FILM_NOTE = ("The screens are drawn illustrations, not screenshots. Made with AI. No data from Monitor ERP or from any "
                 "customer is shown. Krusgraph is independent and not affiliated with Monitor ERP System AB or Microsoft.")


def mon_film_html() -> str:
    """DOC-MON2: the Monitor ERP film: native controls, preload="none", playsinline, poster, captions."""
    return ('<figure class="so-film" id="mon-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080" poster="{MON_FILM_POSTER}"\n'
            f'      aria-label="{MON_FILM_LABEL}">\n'
            f'      <source src="{MON_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{MON_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{MON_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{MON_FILM_NOTE}</figcaption>\n'
            '</figure>')


# MIGDOCS1 (17 December 2026): the two films on the docs page "Krusgraph for migration". Drawn slides and a voice, no
# captions burned into the picture, so the English track is on by default (unlike DW1's films). Native controls,
# preload="none", playsinline, a poster, a download fallback and, under each player, the transcript read from the track.
MIG_FILM_NOTE = "Made with AI: drawn slides and an AI-generated voice.{} Krusgraph is independent and not affiliated with Microsoft."
MIG_FILMS = (
    {"slug": "explained", "seconds": 90, "title": "Krusgraph, explained simply",
     "line": "What Krusgraph does with the tables in Fabric, without technical words.", "made_up": False},
    {"slug": "erp-project", "seconds": 107, "title": "How an ERP project can use Krusgraph",
     "line": "Checking that migrated ERP data connects, re-running the checks after each load, and a data agent testers can ask.",
     "made_up": True},
)
for _f in MIG_FILMS:
    _f.update(mp4=f'/static/media/krusgraph-migration-{_f["slug"]}.mp4',
              poster=f'/static/media/krusgraph-migration-{_f["slug"]}-poster.webp',
              vtt=f'/static/media/krusgraph-migration-{_f["slug"]}.en.vtt',
              aria=f'{_f["title"]}: a film with drawn slides, AI-generated voice',
              note=MIG_FILM_NOTE.format(" The figures in the film are made up." if _f["made_up"] else ""))
MIG_FILM = {f["slug"]: f for f in MIG_FILMS}


def mig_film_html(slug: str) -> str:
    """MIGDOCS1: one film on "Krusgraph for migration": its title and line, the player, the note, the length with the
    captions file and the MP4, and the transcript (open, so it reads as the film's text)."""
    f = MIG_FILM[slug]
    esc = lambda s: html.escape(s, quote=False)
    return (f'<div class="mig-film" id="film-migration-{slug}">\n'
            f'  <h3 class="mig-film-h">{esc(f["title"])}</h3>\n'
            f'  <p class="mig-film-line">{esc(f["line"])}</p>\n'
            '  <figure class="so-film mig-film-fig">\n'
            '    <div class="so-film-frame">\n'
            f'      <video controls preload="none" playsinline width="1920" height="1080" poster="{f["poster"]}"\n'
            f'        aria-label="{html.escape(f["aria"])}">\n'
            f'        <source src="{f["mp4"]}" type="video/mp4">\n'
            f'        <track kind="captions" srclang="en" label="English" src="{f["vtt"]}" default>\n'
            f'        <p>Your browser cannot play this film. <a href="{f["mp4"]}">Download it as MP4</a>.</p>\n'
            '      </video>\n    </div>\n'
            f'    <figcaption class="muted tiny so-film-note">{esc(f["note"])}</figcaption>\n'
            '  </figure>\n'
            f'  <p class="mig-film-meta muted tiny">{f["seconds"]} seconds. <a href="{f["vtt"]}">Captions (WebVTT)</a> · '
            f'<a href="{f["mp4"]}">MP4</a></p>\n'
            f'  <details class="mig-film-tr" open><summary>Transcript: {esc(f["title"])}</summary>'
            f'<p>{esc(film_transcript(f["vtt"]))}</p></details>\n'
            '</div>')


def bps_offer_html(rendered: str) -> str:
    """DOC-BPS5 (the founder, 3 December 2026): the offer to organisations that already use Business Process Solutions
    stands in its own box at the top of the page, so it does not get lost in the text. The first paragraph becomes the
    label, the second the headline and the mail link a button; the rest is kept as written."""
    paras = re.findall(r"<p>(.*?)</p>", rendered, re.S)
    label, head, rest = paras[0], paras[1], paras[2:]
    rest = [re.sub(r'^<a href="(mailto:[^"]+)">', r'<a class="bps-offer-cta" href="\1">', p, count=1) for p in rest]
    return ('<aside class="bps-offer" id="bps-offer" aria-labelledby="bps-offer-head">'
            f'<p class="bps-offer-label">{label}</p>'
            f'<p class="bps-offer-head" id="bps-offer-head">{head}</p>'
            + "".join(f"<p>{p}</p>" for p in rest) + "</aside>")

# MF1: "Why Krusgraph" (/docs/why), the founder's manifesto. Its film is made separately (MF2 added it); without the
# web file in static/media the place at the top renders nothing. Then it is the ON3 pattern: native controls,
# playsinline, a poster, English captions (offered, not on by default, when the film has them burned in) and the note
# under it, but preload="none": with "metadata" Chromium fetched about 10 s of the film and the page took about 5 s to
# reach network idle (MF2, measured); now only the poster loads until play.
WHY_FILM_MP4 = "/static/media/krusgraph-why.mp4"
WHY_FILM_POSTER = "/static/media/krusgraph-why-poster.webp"
WHY_FILM_VTT = "/static/media/krusgraph-why.en.vtt"
WHY_FILM_LABEL = "Why Krusgraph: a short film, AI-generated voice and music"
WHY_FILM_NOTE = "Made with AI. Synthetic data."      # MF2: the voice (Lucy) and the music are AI-generated


def _static_file(url: str) -> bool:
    return (HERE / url.removeprefix("/")).is_file()


def why_film_html() -> str:
    """The manifesto film, or "" while static/media has no krusgraph-why.mp4."""
    if not _static_file(WHY_FILM_MP4):
        return ""
    poster = f' poster="{WHY_FILM_POSTER}"' if _static_file(WHY_FILM_POSTER) else ""
    track = (f'\n      <track kind="captions" srclang="en" label="English" src="{WHY_FILM_VTT}">'
             if _static_file(WHY_FILM_VTT) else "")
    return ('<figure class="so-film mf-film" id="why-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080"{poster}\n'
            f'      aria-label="{WHY_FILM_LABEL}">\n'
            f'      <source src="{WHY_FILM_MP4}" type="video/mp4">{track}\n'
            f'      <p>Your browser cannot play this film. <a href="{WHY_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{WHY_FILM_NOTE}</figcaption>\n'
            '</figure>')


# GR2: the golden record vision film (one customer in a CRM, an ERP and master data; 16:9, 45 s, synthetic example, AI
# voice and music) at the top of the docs page "Match records across systems", in the pattern of ON3 and MF2: native
# controls, playsinline, no autoplay, preload="none" (only the poster loads before play, as MF2 measured), a poster, the
# English captions track offered but not on by default (the captions are burned in; on by default Chromium drew each
# line twice) and a figcaption note. The one-line intro has a class, so the page's description stays its first paragraph.
GOLDEN_FILM_MP4 = "/static/media/krusgraph-golden-record.mp4"
GOLDEN_FILM_POSTER = "/static/media/krusgraph-golden-record-poster.webp"
GOLDEN_FILM_VTT = "/static/media/krusgraph-golden-record.en.vtt"
GOLDEN_FILM_LABEL = "A golden record you can prove: a vision film on a synthetic example, AI-generated voice and music"
GOLDEN_FILM_INTRO = "Where this is heading: a golden record you can prove."
GOLDEN_FILM_NOTE = "A vision of where Krusgraph is going. Made with AI. Synthetic data."


def golden_film_html() -> str:
    """The golden record vision film, with its one-line intro above it."""
    return (f'<p class="gr-film-intro">{GOLDEN_FILM_INTRO}</p>\n'
            '<figure class="so-film gr-film" id="golden-record-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080" poster="{GOLDEN_FILM_POSTER}"\n'
            f'      aria-label="{GOLDEN_FILM_LABEL}">\n'
            f'      <source src="{GOLDEN_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{GOLDEN_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{GOLDEN_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{GOLDEN_FILM_NOTE}</figcaption>\n'
            '</figure>')


# VS1: the four vision films on the docs page "Vision" (/docs/why/vision), in order, each 16:9 and about 45 s with AI voice
# and music and the captions burned in. Each player follows GR2's pattern: native controls, playsinline, no autoplay,
# preload="none" (four players on one page, so only the four posters load before a play), a poster, the English track
# offered but not on by default, a download fallback and the note as a figcaption. Film 2 is the golden record film,
# the same files as on "Match records across systems" (GOLDEN_FILM_*), not a copy. One column at every width: the docs
# column is about 700 px wide, and in a 2x2 grid each player would be about 340 px, too small for the burned-in captions.
VISION_FILMS_INTRO = "Where Krusgraph is going, and why, in four short films; the plan in words follows them."
VISION_FILMS_TITLE = "The vision in four films"
VISION_FILMS_NOTE = GOLDEN_FILM_NOTE                   # "A vision of where Krusgraph is going. Made with AI. Synthetic data."
_VM = "/static/media/krusgraph-vision-"
VISION_FILMS = (
    {"id": "vision-film-business", "title": "1. Data is a business question",
     "line": "A trustworthy answer should not take a team of specialists: you ask, it counts, you decide.",
     "mp4": _VM + "business.mp4", "poster": _VM + "business-poster.webp", "vtt": _VM + "business.en.vtt",
     "label": "Data is a business question, not a technical one: a vision film on a synthetic example, AI-generated voice and music"},
    {"id": "vision-film-golden-record", "title": "2. A golden record you can prove",
     "line": "One customer in a CRM, an ERP and master data, matched on a key and counted, not guessed.",
     "mp4": GOLDEN_FILM_MP4, "poster": GOLDEN_FILM_POSTER, "vtt": GOLDEN_FILM_VTT, "label": GOLDEN_FILM_LABEL},
    {"id": "vision-film-less-waste", "title": "3. Build only what the question needs",          # HERO1: was a possible savings reading
     "line": "Start from what is true in the data and the question asked, and build only what that needs.",
     "mp4": _VM + "less-waste.mp4", "poster": _VM + "less-waste-poster.webp", "vtt": _VM + "less-waste.en.vtt",
     "label": "Build only what the question needs: a vision film on a synthetic example, AI-generated voice and music"},
    {"id": "vision-film-purpose", "title": "4. Why we do this",
     "line": "Tools that show their work, evidence instead of guesses, and data architecture that lasts.",
     "mp4": _VM + "purpose.mp4", "poster": _VM + "purpose-poster.webp", "vtt": _VM + "purpose.en.vtt",
     "label": "Why we do this: a vision film on a synthetic example, AI-generated voice and music"},
)


def _vision_film_html(f: dict) -> str:
    return (f'<div class="vs-film" id="{f["id"]}">\n'
            f'  <h3 class="vs-film-h">{f["title"]}</h3>\n'
            f'  <p class="vs-film-line">{f["line"]}</p>\n'
            '  <figure class="so-film vs-film-fig">\n'
            '    <div class="so-film-frame">\n'
            f'      <video controls preload="none" playsinline width="1920" height="1080" poster="{f["poster"]}"\n'
            f'        aria-label="{f["label"]}">\n'
            f'        <source src="{f["mp4"]}" type="video/mp4">\n'
            f'        <track kind="captions" srclang="en" label="English" src="{f["vtt"]}">\n'
            f'        <p>Your browser cannot play this film. <a href="{f["mp4"]}">Download it as MP4</a>.</p>\n'
            '      </video>\n    </div>\n'
            f'    <figcaption class="muted tiny so-film-note">{VISION_FILMS_NOTE}</figcaption>\n'
            '  </figure>\n'
            '</div>')


def vision_films_html() -> str:
    """VS1: the one-line intro and the section "The vision in four films", at the top of the docs page "Vision"."""
    return (f'<p class="vs-films-intro">{VISION_FILMS_INTRO}</p>\n'
            '<section class="vs-films" aria-labelledby="the-vision-in-four-films">\n'
            f'<h2 id="the-vision-in-four-films">{VISION_FILMS_TITLE}</h2>\n'
            + "\n".join(_vision_film_html(f) for f in VISION_FILMS)
            + '\n</section>')


# DW1: the 17 docs explainer films, one or more per docs page, each 16:9 and 40 to 49 s with AI voice and music and the
# captions burned in. Each player follows GR2's and VS1's pattern: native controls, playsinline, no autoplay,
# preload="none" (only the poster loads before a play), a poster, the English track offered but not on by default, a
# download fallback, an aria-label naming the AI voice and music and the note "Made with AI. Synthetic data." as a
# figcaption. The page's first film sits at the top under one short line with a class (so the page's description stays its
# first paragraph); a second or third film on a page has its own heading (no id, so "On this page" is unchanged) and sits
# where the page's text reaches its subject. "page" is the page with PRODUCT_NAME=Krusgraph. The figure in DOCS.md is
# `<!-- figure:docs-film-<slug> -->`; its Markdown (a link to the MP4 and the note) is what the page's .md twin keeps.
DOCS_FILM_NOTE = "Made with AI. Synthetic data."
_DW = "/static/media/krusgraph-docs-"
DOCS_FILMS = (
    {"slug": "the-short-version", "page": "/docs/concepts/the-short-version", "seconds": 43, "heading": "",
     "line": "In 43 seconds: from your tables to a checked plan, a dry run, your yes and what was built.",
     "label": "The short version"},
    {"slug": "how-relationships-are-inferred", "page": "/docs/concepts/how-relationships-are-inferred", "seconds": 44,
     "heading": "", "line": "In 44 seconds: how a named rule links two tables, and what is never guessed.",
     "label": "How relationships are inferred"},
    {"slug": "review-check-then-create", "page": "/docs/explore-and-check/review-check-then-create", "seconds": 43,
     "heading": "", "line": "In 43 seconds: read the plan, count it against the rows, then create after a dry run.",
     "label": "Review, check, then create"},
    {"slug": "verify-what-was-built", "page": "/docs/explore-and-check/review-check-then-create", "seconds": 47,
     "heading": "After the build: verify",
     "line": "In 47 seconds: verify_build reads each item back and compares it with the dry run, by rules, not by AI.",
     "label": "After the build: verify what was built"},
    {"slug": "keep-your-review", "page": "/docs/explore-and-check/keep-your-review", "seconds": 48, "heading": "",
     "line": "In 48 seconds: one file with the plan, your decisions and the checks, for your own repository.",
     "label": "Keep your review"},
    {"slug": "why-is-my-power-bi-total-doubled", "page": "/docs/answers/why-is-my-power-bi-total-doubled",
     "seconds": 42, "heading": "", "line": "In 42 seconds: three invoices, their lines, and the total that doubles.",
     "label": "Why is my Power BI total doubled?"},
    {"slug": "krusgraph-for-fabric", "page": "/docs/krusgraph-for-fabric", "seconds": 43, "heading": "",
     "line": "In 43 seconds: the same engine as an item in Fabric, the Krusgraph item.",
     "label": "Krusgraph for Fabric"},
    {"slug": "data-products", "page": "/docs/concepts/data-products", "seconds": 42, "heading": "",
     "line": "In 42 seconds: what a data product is, and the domains and contracts drafted from your plan.",
     "label": "Data products"},
    {"slug": "graph-theory", "page": "/docs/concepts/how-krusgraph-uses-graph-theory", "seconds": 40, "heading": "",
     "line": "In 40 seconds: tables as nodes, relationships as edges, and what the graph tells you.",
     "label": "How Krusgraph uses graph theory"},
    {"slug": "graph-algorithms", "page": "/docs/concepts/how-krusgraph-uses-graph-theory", "seconds": 49,
     "heading": "Under the hood: the algorithms",
     "line": "In 49 seconds: shortest and safest join paths, roles by degree, and one active path per pair.",
     "label": "Under the hood: the graph algorithms"},
    {"slug": "ontologies", "page": "/docs/concepts/ontologies", "seconds": 41, "heading": "",
     "line": "In 41 seconds: business names for your tables, and a Fabric IQ ontology from the same checked plan.",
     "label": "Ontologies"},
    {"slug": "create-in-fabric", "page": "/docs/build-from-a-plan/one-plan-five-fabric-pieces", "seconds": 42,
     "heading": "", "line": "In 42 seconds: five Fabric pieces from one plan, each after a dry run and your yes.",
     "label": "One plan, five Fabric pieces"},
    {"slug": "data-agent", "page": "/docs/build-from-a-plan/one-plan-five-fabric-pieces", "seconds": 48,
     "heading": "The data agent",
     "line": "In 48 seconds: a Fabric data agent with the checked plan as its instructions.",
     "label": "The data agent"},
    {"slug": "lineage-and-drift", "page": "/docs/build-from-a-plan/one-plan-five-fabric-pieces", "seconds": 46,
     "heading": "Before a change: lineage and drift",
     "line": "In 46 seconds: what builds on a table, and the nightly drift monitor.",
     "label": "Before a change: lineage and drift"},
    {"slug": "app-on-onelake", "page": "/docs/build-from-a-plan/use-with-lovable", "seconds": 41, "heading": "",
     "line": "In 41 seconds: a Lovable app on your Fabric tables, through an API for GraphQL.",
     "label": "Use with Lovable"},
    {"slug": "security", "page": "/docs/hosting-and-permissions/what-it-accesses", "seconds": 41, "heading": "",
     "line": "In 41 seconds: your own sign-in, counts instead of values, and no table contents stored.",
     "label": "What it accesses"},
    {"slug": "what-is-mcp", "page": "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric", "seconds": 42,
     "heading": "", "line": "In 42 seconds: what MCP is, and what an MCP server for Fabric does.",
     "label": "What is an MCP server for Microsoft Fabric?"},
    # PB1: three newer films, each a page's second film
    {"slug": "from-business-to-builder", "page": "/docs/concepts/the-short-version", "seconds": 54,
     "heading": "From business to builder",
     "line": "In 54 seconds: keys, joins and doubled totals, for someone who knows the business but not SQL.",
     "label": "From business to builder"},
    {"slug": "apis-through-mcp", "page": "/docs/build-from-a-plan/use-with-lovable", "seconds": 55,
     "heading": "The API from any MCP client",
     "line": "In 55 seconds: create_backend, describe_backend and query_graphql from an MCP client, on OneLake.",
     "label": "The API for GraphQL from any MCP client"},
    {"slug": "under-the-hood", "page": "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric", "seconds": 55,
     "heading": "Under the hood: a call from Claude",
     "line": "In 55 seconds: how Claude signs you in, calls a tool and reads the answer, step by step.",
     "label": "Under the hood: a call from Claude"},
    # GQ1: why the plan is a graph and why the API is GraphQL, the graph theory page's third film
    {"slug": "why-a-graph", "page": "/docs/concepts/how-krusgraph-uses-graph-theory", "seconds": 55,
     "heading": "Why a graph, and why GraphQL",
     "line": "In 55 seconds: REST call after call, one nested GraphQL query, and the relationships the API needs.",
     "label": "Why a graph, and why GraphQL"},
)
for _f in DOCS_FILMS:
    _f.update(mp4=f'{_DW}{_f["slug"]}.mp4', poster=f'{_DW}{_f["slug"]}-poster.webp', vtt=f'{_DW}{_f["slug"]}.en.vtt',
              aria=f'{_f["label"]}: an explainer film on a synthetic example, AI-generated voice and music')
DOCS_FILM = {f["slug"]: f for f in DOCS_FILMS}


def docs_film_html(slug: str) -> str:
    """DW1: one docs explainer film, with its short line (and, for a page's second or third film, its heading) above it."""
    f = DOCS_FILM[slug]
    head = f'  <h3 class="dw-film-h">{html.escape(f["heading"])}</h3>\n' if f["heading"] else ""
    return (f'<div class="dw-film" id="film-{slug}">\n' + head +
            f'  <p class="dw-film-line">{html.escape(f["line"], quote=False)}</p>\n'
            '  <figure class="so-film dw-film-fig">\n'
            '    <div class="so-film-frame">\n'
            f'      <video controls preload="none" playsinline width="1920" height="1080" poster="{f["poster"]}"\n'
            f'        aria-label="{html.escape(f["aria"])}">\n'
            f'        <source src="{f["mp4"]}" type="video/mp4">\n'
            f'        <track kind="captions" srclang="en" label="English" src="{f["vtt"]}">\n'
            f'        <p>Your browser cannot play this film. <a href="{f["mp4"]}">Download it as MP4</a>.</p>\n'
            '      </video>\n    </div>\n'
            f'    <figcaption class="muted tiny so-film-note">{DOCS_FILM_NOTE}</figcaption>\n'
            '  </figure>\n'
            '</div>')


def docs_film_figures() -> dict:
    """The figure `docs-film-<slug>` of each docs film, for docs_page_html."""
    return {f"docs-film-{s}": (lambda _rendered, s=s: docs_film_html(s)) for s in DOCS_FILM}


# DV1 (2 December 2026, the founder: "videos that suit the website go into the docs, with a documentation page"): the six
# tutorials on Krusgraph in Claude and the first two films on Krusgraph for Fabric, served from static/media like the
# docs films (no third-party embed: the pages' CSP is default-src 'self' and the privacy page says they load nothing from
# elsewhere). Each player follows DW1's pattern under its own class (dv-film), so DW1's count of docs films stays its own:
# native controls, playsinline, no autoplay, preload="none" (only the poster loads before a play), a poster, the English
# WebVTT track offered but not on by default (the captions are burned in), a download fallback and the note as a
# figcaption. All of them are on the docs page "Videos" with a transcript read from the track; some also on the docs
# page of their subject ("page"). The files carry no third party's name (tests/test_n183_site.py). The Fabric films are
# the WT5 renders that say and show "Krusgraph"; films 3 to 6 wait for the workload's registration (decision WT1-3).
TUTORIAL_NOTE = ("Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or "
                 "Anthropic.")
WORKLOAD_NOTE = ("Krusgraph for Fabric is in public preview. Made with AI. Synthetic data. Krusgraph is independent and "
                 "not affiliated with Microsoft.")
_GF = "/static/media/krusgraph-"
GUIDE_FILMS = (
    {"slug": "tutorial-keys-and-joins", "kind": "claude", "seconds": 43, "page": "/docs/get-started/connect",
     "title": "See how your lakehouse tables connect",
     "line": "Connect Krusgraph in Claude, start it, pick a lakehouse, and see each link with its rule, counted on the rows."},
    {"slug": "tutorial-doubled-totals", "kind": "claude", "seconds": 43,
     "page": "/docs/answers/why-is-my-power-bi-total-doubled", "title": "Catch a doubled Power BI total",
     "line": "Start Krusgraph in Claude and let the check show where a join would repeat an amount, before a report does."},
    {"slug": "tutorial-model-and-report", "kind": "claude", "seconds": 43, "page": "",
     "title": "A semantic model and a Power BI report",
     "line": "From a checked plan to a semantic model and a report in one conversation: a dry run first, then your yes."},
    {"slug": "tutorial-graphql-api", "kind": "claude", "seconds": 41, "page": "",
     "title": "An API for GraphQL on your lakehouse",
     "line": "Ask for the API, read the dry run, and say yes: the API for GraphQL is created in Fabric."},
    {"slug": "tutorial-ontology", "kind": "claude", "seconds": 42, "page": "",
     "title": "A Fabric IQ ontology from your lakehouse",
     "line": "Ask for the ontology, read the dry run, and say yes; your admin turns on ontology items first."},
    {"slug": "tutorial-data-agent", "kind": "claude", "seconds": 40, "page": "",
     "title": "A Fabric data agent that knows your tables",
     "line": "A data agent with your checked plan as its instructions, created in Fabric after the dry run and your yes."},
    {"slug": "workload-keys-and-links", "kind": "fabric", "seconds": 43,
     "page": "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does", "title": "Find the keys and links in Fabric",
     "line": "In your workspace, add Krusgraph, choose a lakehouse, and let the check count every key and link. It only reads."},
    {"slug": "workload-decide", "kind": "fabric", "seconds": 43,
     "page": "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does", "title": "You decide, then the dry run",
     "line": "Accept or reject each key and link with its rule and its count; the dry run shows what would be built, and nothing is created yet."},
)
for _f in GUIDE_FILMS:
    _f.update(mp4=f'{_GF}{_f["slug"]}.mp4', poster=f'{_GF}{_f["slug"]}-poster.webp', vtt=f'{_GF}{_f["slug"]}.en.vtt',
              note=TUTORIAL_NOTE if _f["kind"] == "claude" else WORKLOAD_NOTE,
              aria=(f'{_f["title"]}: a ' + ("tutorial on Krusgraph in Claude" if _f["kind"] == "claude" else
                                            "film on Krusgraph for Fabric") + ", synthetic data, AI-generated voice and music"))
GUIDE_FILM = {f["slug"]: f for f in GUIDE_FILMS}
VIDEOS_PAGE = "/docs/get-started/videos"


def vtt_text(url: str) -> list[str]:
    """The spoken lines of a WebVTT track in static/media, one per cue, without the timings."""
    raw = (HERE / url.removeprefix("/")).read_text(encoding="utf-8")
    cues = [b for b in raw.replace("\r", "").split("\n\n")[1:] if "-->" in b]
    return [" ".join(x.strip() for x in b.split("\n") if x.strip() and "-->" not in x) for b in cues]


def film_transcript(url: str) -> str:
    """The track's lines as running text: a cue that ends without a stop gets one (the captions leave it out)."""
    return " ".join(x if x[-1] in ".?!,:;" else x + "." for x in vtt_text(url))


def guide_film_html(slug: str, transcript: bool = False) -> str:
    """DV1: one tutorial or Krusgraph for Fabric film: its title (an h3 here, no id; heading_order sets the level on the
    page) and line, the player and the note; on the Videos page also its length, the captions file and the transcript
    in a closed <details>."""
    f = GUIDE_FILM[slug]
    esc = lambda s: html.escape(s, quote=False)
    more = ""
    if transcript:
        words = film_transcript(f["vtt"])
        more = (f'  <p class="dv-film-meta muted tiny">{f["seconds"]} seconds. <a href="{f["vtt"]}">Captions (WebVTT)</a> · '
                f'<a href="{f["mp4"]}">MP4</a></p>\n'
                f'  <details class="dv-film-tr"><summary>Transcript: {esc(f["title"])}</summary><p>{esc(words)}</p></details>\n')
    return (f'<div class="dv-film" id="film-{slug}">\n'
            f'  <h3 class="dv-film-h">{esc(f["title"])}</h3>\n'
            f'  <p class="dv-film-line">{esc(f["line"])}</p>\n'
            '  <figure class="so-film dv-film-fig">\n'
            '    <div class="so-film-frame">\n'
            f'      <video controls preload="none" playsinline width="1920" height="1080" poster="{f["poster"]}"\n'
            f'        aria-label="{html.escape(f["aria"])}">\n'
            f'        <source src="{f["mp4"]}" type="video/mp4">\n'
            f'        <track kind="captions" srclang="en" label="English" src="{f["vtt"]}">\n'
            f'        <p>Your browser cannot play this film. <a href="{f["mp4"]}">Download it as MP4</a>.</p>\n'
            '      </video>\n    </div>\n'
            f'    <figcaption class="muted tiny so-film-note">{esc(f["note"])}</figcaption>\n'
            '  </figure>\n' + more +
            '</div>')


def guide_film_figures() -> dict:
    """The figures `guide-film-<slug>` (on a subject's page) and `videos-<slug>` (on the Videos page, with the transcript)."""
    figs = {f"guide-film-{s}": (lambda _rendered, s=s: guide_film_html(s)) for s in GUIDE_FILM}
    figs.update({f"videos-{s}": (lambda _rendered, s=s: guide_film_html(s, transcript=True)) for s in GUIDE_FILM})
    return figs


# APFILM1 (20 December 2026): the film on the Krusgraph app, on the home page directly under the flow diagram
# (HOME_OFFERING) and first on the docs page "Videos". One 16:9 file, a poster from the title card and English captions.
# The DV1 pattern: native controls, playsinline, preload="none" (only the poster loads before play), the track offered
# but not on by default because the captions are burned in. "Fabric 2.0" is Krusgraph's own name for the idea, said so
# next to the film. APP2: under the film, the app's availability from ways_in.app_line_html (one switch, APMKT1's):
# off, the closed test and no /app link; on, open to everyone who signs in, creating with a subscription or trial, and /app linked.
APP_FILM_MP4 = "/static/media/krusgraph-app-film-en.mp4"
APP_FILM_VERTICAL = "/static/media/krusgraph-app-film-en-vertical.mp4"   # 9:16, not embedded: for posts that link the site's copy
APP_FILM_POSTER = "/static/media/krusgraph-app-film-en-poster.webp"
APP_FILM_VTT = "/static/media/krusgraph-app-film-en.vtt"
APP_FILM_SECONDS = 52
APP_FILM_TITLE = "The Krusgraph app"
APP_FILM_LINE = ("Choose one or several lakehouses and schemas, see how the tables connect, decide what is unclear, and create the "
                 "items you want: an API for a website, a data agent that answers questions, or tables another system reads. "
                 "The app builds notebooks, views, a pipeline, a semantic model, a report, a data agent, an API for GraphQL "
                 "and an ontology in your Fabric.")
APP_FILM_LABEL = "The Krusgraph app: a film on the sample shop in the app, AI-generated voice and music"
APP_FILM_NOTE = ("Fabric 2.0 is our name for intent-driven data engineering: you say what you want, and the app takes "
                 "you there one step at a time. Voice and music are made with AI. Krusgraph is "
                 "independent and not a Microsoft product.")


def app_film_html(home: bool = False) -> str:
    """APFILM1: the app film. home=True is the home page's section under the flow diagram (a heading, the line, the
    player, the note and the app's availability); otherwise the Videos page's block with its length, captions and transcript."""
    esc = lambda s: html.escape(s, quote=False)
    from . import ways_in
    fig = ('<figure class="so-film app-film-fig">\n'
           '    <div class="so-film-frame">\n'
           f'      <video controls preload="none" playsinline width="1920" height="1080" poster="{APP_FILM_POSTER}"\n'
           f'        aria-label="{html.escape(APP_FILM_LABEL)}">\n'
           f'        <source src="{APP_FILM_MP4}" type="video/mp4">\n'
           f'        <track kind="captions" srclang="en" label="English" src="{APP_FILM_VTT}">\n'
           f'        <p>Your browser cannot play this film. <a href="{APP_FILM_MP4}">Download it as MP4</a>.</p>\n'
           '      </video>\n    </div>\n'
           f'    <figcaption class="muted tiny so-film-note">{esc(APP_FILM_NOTE)}</figcaption>\n'
           '  </figure>')
    test = f'<p class="muted tiny app-film-test">{ways_in.app_line_html(film=True)}</p>'      # APP2: follows the switch
    if home:
        return (f'<section class="wrap app-film" id="app-film" aria-labelledby="app-film-h" style="padding-top:0">\n'
                f'  <h2 id="app-film-h">{esc(APP_FILM_TITLE)}</h2>\n'
                f'  <p class="intro">{esc(APP_FILM_LINE)}</p>\n'
                f'  {fig}\n  {test}\n</section>')
    words = film_transcript(APP_FILM_VTT)
    return (f'<div class="dv-film app-film-docs" id="app-film">\n'
            f'  <p class="dv-film-line">{esc(APP_FILM_LINE)}</p>\n'
            f'  {fig}\n'
            f'  <p class="dv-film-meta muted tiny">{APP_FILM_SECONDS} seconds. <a href="{APP_FILM_VTT}">Captions (WebVTT)</a> · '
            f'<a href="{APP_FILM_MP4}">MP4</a></p>\n'
            f'  <details class="dv-film-tr"><summary>Transcript: {esc(APP_FILM_TITLE)}</summary><p>{esc(words)}</p></details>\n'
            f'  {test}\n'
            '</div>')


def _paras(rendered: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"<p>(.*?)</p>", rendered, re.S)]


def why_hero_html(rendered: str) -> str:
    """DS1: the belief line, large. It stays a plain <p> (site.css sizes it), so it is the page's description."""
    return f'<section class="mf-sec mf-hero">\n{rendered.strip()}\n</section>'


def why_problem_html(rendered: str) -> str:
    """DS1: the problem, then its last line set as the turn."""
    ps = _paras(rendered)
    body = "".join(f"<p>{x}</p>\n" for x in ps[:-1]) + f'<p class="mf-turn">{ps[-1]}</p>'
    return f'<section class="mf-sec mf-problem">\n{body}\n</section>'


def why_commitments_html(rendered: str) -> str:
    """DS1: the five commitments as numbered cards: the number, the line in bold, its one sentence."""
    items = re.findall(r"<li><strong>(.*?)</strong>\s*(.*?)</li>", rendered, re.S)
    cards = "".join(f'<li class="mf-card"><span class="mf-num" aria-hidden="true">{n}</span>'
                    f'<p class="mf-card-h"><strong>{h}</strong></p><p>{t.strip()}</p></li>\n'
                    for n, (h, t) in enumerate(items, 1))
    return f'<section class="mf-sec mf-do">\n<ol class="mf-cards">\n{cards}</ol>\n</section>'


def why_beliefs_html(rendered: str) -> str:
    """DS1: the two "We believe ..." sentences as a quiet pair."""
    return ('<section class="mf-sec mf-quotes">\n' + "".join(f'<p class="mf-quote">{x}</p>\n' for x in _paras(rendered))
            + "</section>")


def _value_pair(head: str) -> tuple[str, str]:
    """"Counting over assuming." → ("Counting", "over assuming."); a line without "over" is one whole line: (line, "")."""
    if " over " in head:
        left, right = head.split(" over ", 1)
        return left, "over " + right
    return head, ""


def why_engineering_html(rendered: str) -> str:
    """DS1: what we believe about data engineering: its heading, the line and the paragraph, then the seven values as a
    two-sided list (what we value in ink, what it comes before muted) with each one's sentence under it."""
    ps = _paras(rendered)
    head = re.sub(r"</?strong>", "", ps[0])
    items = re.findall(r"<li><strong>(.*?)</strong>\s*(.*?)</li>", rendered, re.S)
    def row(l: str, r: str, t: str) -> str:
        pair = (f'<p class="mf-pair"><strong class="mf-left">{l}</strong> <span class="mf-right">{r}</span></p>' if r else
                f'<p class="mf-pair mf-whole"><strong class="mf-left">{l}</strong></p>')    # "People decide, tools prepare."
        return f'<li>{pair}<p class="mf-because">{t.strip()}</p></li>\n'
    rows = "".join(row(*_value_pair(h), t) for h, t in items)
    return (f'<section class="mf-sec mf-eng">\n<h2 class="mf-h">{head}</h2>\n<p class="mf-lead">{ps[1]}</p>\n'
            f"<p>{ps[2]}</p>\n" f'<ul class="mf-values">\n{rows}</ul>\n<p class="mf-coda">{ps[3]}</p>\n</section>')


def why_close_html(rendered: str) -> str:
    """DS1: the close: the line large, the Fabric line, then the sign-off and one small mark."""
    ps = _paras(rendered)
    return (f'<section class="mf-sec mf-close">\n<p class="mf-close-big">{ps[0]}</p>\n<p class="mf-close-sub">{ps[1]}</p>\n'
            f'<p class="mf-sign">{ps[2]}</p>\n<div class="mf-mark">{_LOGO}</div>\n</section>')


SIGNATURE_SVG = "/static/signature-gustav.svg"


def why_signature_html(rendered: str) -> str:
    """DS1: the founder's name as a signature (an inline SVG of paths in currentColor, its accessible name the name as
    written in DOCS.md), and the caption under it."""
    ps = _paras(rendered)
    svg = (HERE / SIGNATURE_SVG.removeprefix("/")).read_text(encoding="utf-8").strip()
    if f'aria-label="{ps[0]}"' not in svg:
        raise ValueError("the signature's name and DOCS.md differ")
    return f'<div class="mf-sig">\n{svg}\n<p class="mf-sig-cap">{ps[1]}</p>\n</div>'


def why_figures() -> dict:
    """The manifesto's sections on /docs/why, each a figure of DOCS.md, so the words stay in one place, as written."""
    return {"why-hero": why_hero_html, "why-problem": why_problem_html, "why-commitments": why_commitments_html,
            "why-beliefs": why_beliefs_html, "why-engineering": why_engineering_html, "why-close": why_close_html, "why-signature": why_signature_html,
            "why-see": why_see_html}


def why_see_html(rendered: str) -> str:
    """The "See it" row: three links, no buttons."""
    return f'<nav class="mf-see" aria-label="See it"><p class="mf-see-h">See it</p>\n{rendered}\n</nav>'


def shared_gold_figure_html() -> str:
    """ON3: the shared gold as a small HTML figure (real text, the site's colour tokens, so it reads in both themes and
    stacks at 390 px): the two sources, the gold the pipeline's one notebook builds, and the ontology bound to it. The
    names and counts are those of the synthetic pair (tests/fixtures/sap_dynamics.py, tests/test_on2_shared_gold.py)."""
    def box(cls: str, head: str, items: list[str], foot: str = "") -> str:
        lis = "".join(f"<li>{x}</li>" for x in items)
        tail = f'<p class="so-foot">{foot}</p>' if foot else ""
        return f'<div class="so-box {cls}"><p class="so-h">{head}</p><ul>{lis}</ul>{tail}</div>'
    sap = box("so-sap", "SAP <span>schema <code>sap</code></span>",
              ["<code>KNA1</code> customers", "<code>MARA</code> materials", "<code>VBAK</code>, <code>VBRK</code>, <code>LIKP</code>"])
    d365 = box("so-d365", "Dynamics 365 <span>schema <code>d365</code></span>",
               ["<code>account</code>", "<code>product</code>", "<code>opportunity</code>, <code>salesorder</code>, <code>invoice</code>, <code>incident</code>"])
    gold = box("so-gold", "<code>gold</code> <span>Delta tables, one notebook</span>",
               ["<code>xref_customer</code> → <code>dim_customer</code> (9 rows)",
                "<code>xref_product</code> → <code>dim_product</code> (5 rows)",
                "<code>fact_sap_sales_order</code>, <code>fact_sap_invoice</code>, <code>fact_sap_delivery</code>, "
                "<code>fact_d365_opportunity</code>, re-keyed to <code>customer_key</code>"],
               "Last cell: counts the matches again and fails the run if a source row has two keys, an ambiguous row was "
               "merged or a key is two rows of its dimension.")
    ont = box("so-ont", "Ontology <span>9 entity types, 7 relationship types</span>",
              ["Shared: <strong>Customer</strong> on <code>gold.dim_customer</code>, <strong>Product</strong> on <code>gold.dim_product</code>",
               "One source each, in gold: SapOrder, SapInvoice, SapDelivery, D365Opportunity",
               "One source each, on their own tables: D365Order, D365Invoice, D365Case"])
    return ('<figure class="so-fig" id="shared-gold-figure">\n'
            f'  <div class="so-srcs">{sap}{d365}</div>\n'
            '  <p class="so-step" aria-hidden="true"><span>accepted matches</span></p>\n'
            f'  {gold}\n'
            '  <p class="so-step" aria-hidden="true"><span>after the pipeline has run</span></p>\n'
            f'  {ont}\n'
            '  <figcaption class="muted tiny">The shared gold and the ontology on the synthetic SAP and Dynamics 365 pair. '
            'Source tables are only read.</figcaption>\n'
            '</figure>')


def _md_to_html(md: str, figures: dict | None = None) -> str:
    """Just enough Markdown for these pages: headings (with ids), paragraphs, bold/italic, code, links, lists, pipe tables.
    n86b: the Markdown between `<!-- figure:NAME -->` and `<!-- /figure -->` is rendered as usual and handed to
    figures[NAME], which returns the HTML for that place (the Concepts pages' HTML and SVG); without it, as usual."""
    def inline(s: str) -> str:
        s, maths = math_render.protect_inline(s)                         # MATH1: $...$ typeset, untouched by the rules below
        s = html.escape(s, quote=False)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
        s = re.sub(r"\[([^\]]+)\]\(((?:https?://|/|mailto:|#)[^)]+)\)", lambda m: f'<a href="{m.group(2).replace(chr(34), "&quot;")}"{NEW_TAB if m.group(2).startswith(DEMO_APP_URL) else ""}>{m.group(1)}</a>', s)
        # DOCS4: a bare address becomes a link, without a closing ; : ! ?; QA2: not inside a code span (a curl example)
        s = "".join(part if part.startswith("<code>") else
                    re.sub(r"(?<![\"'>])(https://[^\s<]+[^\s<.,;:!?)])", r'<a href="\1">\1</a>', part)
                    for part in re.split(r"(<code>.*?</code>)", s))
        return math_render.restore(s, maths) if maths else s

    out, para, i = [], [], 0
    lines = md.splitlines()

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            flush(); i += 1; continue
        f = _FIGURE.match(ln.strip())
        if f or ln.strip() == "<!-- /figure -->":
            flush(); i += 1
            if not f:
                continue
            inner = []
            while i < len(lines) and lines[i].strip() != "<!-- /figure -->":
                inner.append(lines[i]); i += 1
            i += 1
            rendered = _md_to_html("\n".join(inner))
            out.append(figures[f.group(1)](rendered) if figures and f.group(1) in figures else rendered); continue
        m = re.match(r"^(#{1,5}) (.*)", ln)                               # DOCV2: #### for a part of a docs page; SUPA1: ##### inside one
        if m:
            flush(); n = len(m.group(1)); text = inline(m.group(2))
            out.append(f"<h{n} id=\"{_slug(m.group(2))}\">{text}</h{n}>" if n > 1 else f"<h1>{text}</h1>"); i += 1; continue
        if ln.startswith("|"):
            flush(); rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"^\|[\s\-|:]+\|$", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            t = "<div class=\"table-wrap\" tabindex=\"0\"><table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>"
            t += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:]) + "</tbody></table></div>"
            out.append(t); continue
        if re.match(r"^(\d+\.|-) ", ln):
            flush(); tag = "ol" if ln[0].isdigit() else "ul"; items = []
            while i < len(lines) and re.match(r"^(\d+\.|-) ", lines[i]):
                items.append(re.sub(r"^(\d+\.|-) ", "", lines[i])); i += 1
                while i < len(lines) and lines[i].startswith("  ") and lines[i].strip():   # continuation line
                    items[-1] += " " + lines[i].strip(); i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>"); continue
        if ln.startswith(">"):                                             # n196: a quiet blockquote, paragraphs split by ">"
            flush(); paras, cur = [], []
            while i < len(lines) and lines[i].startswith(">"):
                t = lines[i][1:].strip(); i += 1
                if t:
                    cur.append(t)
                elif cur:
                    paras.append(" ".join(cur)); cur = []
            if cur:
                paras.append(" ".join(cur))
            out.append("<blockquote>" + "".join(f'<p class="quote-by">{inline(x)}</p>' if x.startswith("— ") else f"<p>{inline(x)}</p>"
                                                for x in paras) + "</blockquote>"); continue
        if ln.strip() == math_render.DISPLAY:                                # MATH1: a display formula, $$ ... $$
            flush(); i += 1; tex = []
            while i < len(lines) and lines[i].strip() != math_render.DISPLAY:
                tex.append(lines[i]); i += 1
            i += 1
            out.append(math_render.display_block("\n".join(tex))); continue
        if ln.startswith("```"):
            flush(); i += 1; code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i]); i += 1
            i += 1
            # G1: tabindex so a code block that scrolls sideways can be scrolled from the keyboard (WCAG 2.1.1)
            out.append('<pre tabindex="0"><code>' + html.escape("\n".join(code)) + "</code></pre>"); continue
        para.append(ln.strip()); i += 1
    flush()
    return "\n".join(out)


# ------------------------------------------------------------------ files -----------------------------------------

def _read(name: str) -> str:
    p = HERE / "page_templates" / name
    if p.exists():
        return p.read_text(encoding="utf-8")
    return resources.files("fabric_backend").joinpath("page_templates", name).read_text(encoding="utf-8")


def static_file(path: str) -> Path | None:
    """Resolve a /static/<path> request to a file inside the package's static dir, or None."""
    if not path or len(path) > 200 or path.startswith("/") or path.endswith("/") or ".." in path.split("/"):
        return None
    if path.split("/")[0] == "chips":                      # CHK1: /check's chips, only while KRUSGRAPH_CHECK_CHIPS is on
        from .check_chips import on as chips_on
        if not chips_on():
            return None
    if path.split("/")[0] == "postgres":                   # SUPA1: /check's PostgreSQL panel, only while KRUSGRAPH_CHECK_POSTGRES is on
        from .check_postgres import on as postgres_on
        if not postgres_on():
            return None
    if path.split("/")[0] == "sources":                    # CHKSRC1: /check's chooser, only while one of its switches is on
        from .check_sources import on as sources_on
        if not sources_on():
            return None
    if path.split("/")[0] == "trace":                      # COLLIN1: the page /trace's files, only while KRUSGRAPH_COLUMN_LINEAGE is on
        from .column_trace.page import on as trace_on
        if not trace_on():
            return None
    if path.split("/")[0] == "cleanup":                    # SWV1: the Clean up view's files, only while KRUSGRAPH_SWEEP is on
        from .guided_cleanup import on as cleanup_on
        if not cleanup_on():
            return None
    if path.split("/")[0] == "handoff":                    # APLLM2: the card's files, only while KRUSGRAPH_APP_HANDOFF is on
        from .guided_handoff import on as handoff_on
        if not handoff_on():
            return None
    if path.split("/")[0] == "drafts":                     # APPDL1: the card's files, only while KRUSGRAPH_APP_DOWNLOADS is on
        from .guided_drafts import on as drafts_on
        if not drafts_on():
            return None
    if path.split("/")[0] == "ossie":                      # OSSIE2: the card's files, only while KRUSGRAPH_APP_OSSIE is on
        from .guided_ossie import on as ossie_on
        if not ossie_on():
            return None
    if path.split("/")[0] == "clean":                      # CLEAN1: the calm page's files, only while KRUSGRAPH_APP_CLEAN is on
        from .guided_clean import on as clean_on
        if not clean_on():
            return None
    if path.split("/")[0] == "buildall":                   # BLD1: the build screen's files, only while KRUSGRAPH_BUILD_ALL is on
        from .build_all import on as build_all_on
        if not build_all_on():
            return None
    if path.split("/")[0] == "studio":                     # VL4c: the studio view's files, only while its switch is on
        from .guided_studio import on as studio_on
        from .guided_agent import on as agent_on         # VL6: the agent pane's files (and the tokens) while its switch is on
        if not studio_on() and not (agent_on() and path in ("studio/agent.js", "studio/agent.css", "studio/studio.css")):
            return None
    if path.split("/")[0] == "audit":                      # AUD1: the data audit's files, only while KRUSGRAPH_AUDIT is on
        from .guided_audit import on as audit_on
        if not audit_on():
            return None
    if path.split("/")[0] == "outside":                    # DBSTART1: that path's files, only while KRUSGRAPH_OUTSIDE_FABRIC is on
        from .outside_fabric import on as outside_on
        if not outside_on():
            return None
    try:
        p = (STATIC_DIR / path).resolve()
        p.relative_to(STATIC_DIR.resolve())
        return p if p.is_file() and p.suffix in STATIC_TYPES else None
    except (ValueError, OSError):              # outside the static dir, a null byte, an over-long name
        return None


_ASSET_V: str | None = None


def asset_version() -> str:
    """Short hash of the css/js so cached assets roll over with each release."""
    global _ASSET_V
    if _ASSET_V is None:
        h = hashlib.sha256()
        for p in sorted(STATIC_DIR.glob("*.css")) + sorted(STATIC_DIR.glob("*.js")):
            h.update(p.name.encode() + p.read_bytes())
        _ASSET_V = h.hexdigest()[:10]
    return _ASSET_V


# ------------------------------------------------------------------ shell -----------------------------------------

_LOGO = """<svg class="logo-mark" viewBox="0 0 40 40" aria-hidden="true" focusable="false">
<path d="M20 9 L9 29 M20 9 L31 29 M9 29 H31" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" opacity=".55"/>
<circle cx="20" cy="9" r="5.2" fill="#F2735C"/><circle cx="9" cy="29" r="5.2" fill="#9DB8A0"/><circle cx="31" cy="29" r="5.2" fill="#A99AD8"/></svg>"""

_GITHUB_ICON = """<svg viewBox="0 0 16 16" width="20" height="20" aria-hidden="true" focusable="false"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></svg>"""


# Krusgraph's own pages on Instagram, TikTok and LinkedIn, shown as small monochrome icons in the footer.
INSTAGRAM = "https://www.instagram.com/krusgraph.mcp/"
TIKTOK = "https://www.tiktok.com/@krusgraph"
LINKEDIN = "https://www.linkedin.com/company/145413401/"
_INSTAGRAM_ICON = """<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><rect x="2.5" y="2.5" width="19" height="19" rx="5.5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4.3" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.4" cy="6.6" r="1.3" fill="currentColor"/></svg>"""
_LINKEDIN_ICON = """<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><path fill="currentColor" d="M20.45 20.45h-3.56v-5.57c0-1.33-.02-3.04-1.85-3.04-1.85 0-2.14 1.45-2.14 2.94v5.67H9.35V9h3.41v1.56h.05c.48-.9 1.64-1.85 3.37-1.85 3.6 0 4.27 2.37 4.27 5.46v6.28zM5.34 7.43a2.06 2.06 0 1 1 0-4.13 2.06 2.06 0 0 1 0 4.13zM7.12 20.45H3.56V9h3.56v11.45zM22.22 0H1.77C.79 0 0 .77 0 1.73v20.54C0 23.23.79 24 1.77 24h20.45c.98 0 1.78-.77 1.78-1.73V1.73C24 .77 23.2 0 22.22 0z"/></svg>"""
_TIKTOK_ICON = """<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><path fill="currentColor" d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"/></svg>"""


def site_url() -> str:
    """The public origin, e.g. https://krusgraph.com, taken from MCP_PUBLIC_URL."""
    return "https://" + _vars()["DOMAIN"]


# n55: the theme choice from the header button, restored before the stylesheet loads so a page never flashes in the
# other theme. The only inline script on the site; the CSP allows exactly this text by its hash (server.py).
THEME_JS = ('(function(){var d=document.documentElement,t;try{t=localStorage.getItem("theme")}catch(e){}'
            'if(t==="light"||t==="dark"){d.dataset.theme=t;'
            'document.querySelectorAll("meta[name=theme-color]").forEach(function(m){m.content=t==="dark"?"#1F1B19":"#FBF8F5"})}})();')
THEME_HASH = "'sha256-" + __import__("base64").b64encode(hashlib.sha256(THEME_JS.encode()).digest()).decode() + "'"
_THEME_BUTTON = ('<button type="button" class="theme-toggle" data-theme-toggle aria-pressed="false" aria-label="Dark theme">'
                 '<svg class="t-moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" fill="currentColor"/></svg>'
                 '<svg class="t-sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5" fill="currentColor"/>'
                 '<path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>'
                 '</button>')


MARKDOWN_TWINS = ("/docs", "/start", "/privacy", "/trust", "/security", "/lovable", "/local", "/use-cases", "/choose", "/workload/attestation")       # pages that are also served as <path>.md


# n55: one demo, on /check. The old addresses answer with a redirect so docs, the sitemap's old entries and shared
# links still land: /demo on the guided demo, /explore on the map of the same example.
# W6: /connect is the short address to say aloud; it lands on step 3 of /start, "Add the connector in Claude", with the
# connector address and its Copy button (site.js shows the step from #step-3). Not /mcp/connect, the MCP endpoint itself.
REDIRECTS = {"/demo": "/check?example=sample&guide=1", "/explore": "/check?example=sample#check-map", "/connect": "/start#step-3"}

MASCOT_PAGES_BY_SCRIPT = ()                 # pages whose mascots site.js draws without a placeholder in the HTML (none since n55)


def has_mascots(body: str, page: str) -> bool:
    return "data-mascot=" in body or page in MASCOT_PAGES_BY_SCRIPT


def _tips_json() -> str:
    """n86b: the two sentences the question mark next to "ontology" and "data products" opens (concepts.TIPS), read by
    site.js and never run as a script."""
    from . import concepts
    return ('\n<script type="application/json" id="kg-tips">'
            + json.dumps(concepts.tips(_vars()["PRODUCT"]), ensure_ascii=False).replace("<", "\\u003c") + "</script>")


def _shell(title: str, description: str, body: str, page: str, nav: str, noindex: bool = False, head: str = "",
           path: str = "", chat: bool = False, og_type: str = "website", og_image: tuple[str, str] | None = None) -> str:
    v = _vars()
    # LANG1: a language page says its own language; the English menu and footer around it are marked as English
    lang, skip = (LANG_PAGES[path][0], LANG_PAGES[path][4]) if path in LANG_PAGES else ("en", "Skip to content")
    en = "" if lang == "en" else ' lang="en"'
    # A11Y1: the brand link's name holds the words it shows, wordmark then tagline, with a space between them (not drawn
    # in the flex column), so axe-core reads them as words (WCAG 2.5.3, label in name; tests/test_a11y1_axe.py)
    links = [("product", "/", "Product"), ("check", "/check", CHECK_LABEL), ("usecases", "/use-cases", "Use cases"), ("docs", "/docs", "Docs"), ("blog", "/blog", "Blog"), ("support", "/support", "Get help"), ("partners", "/partners", "Try a pilot"), ("pricing", "/pricing", "Pricing")]
    nav_html = "".join(f'<a href="{href}"{" aria-current=page" if key == nav else ""}>{label}</a>' for key, href, label in links)
    robots = '<meta name="robots" content="noindex,nofollow">' if noindex else ""
    t, d = _fill(title), _fill(description)                       # _fill escapes
    canonical = html.escape(site_url() + (path or "/"), quote=True)
    # BLOG1: a blog post with a raster image of its own shares that image (og_image = (absolute url, alt text))
    og_alt = html.escape(og_image[1] if og_image else f"{v['PRODUCT']}: For Microsoft Fabric.", quote=True)
    og_size = "" if og_image else '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
    og_image = html.escape(og_image[0] if og_image else f"https://{v['DOMAIN']}/static/og.png", quote=True)
    md_alternate = (f'<link rel="alternate" type="text/markdown" href="{path}.md" title="Markdown version">'
                    if path in MARKDOWN_TWINS else "")                       # agents and crawlers get the text form in one hop
    # the mascot toggle only on a page that has mascots: a placeholder in the HTML, or the ones /demo's graph draws (n36:
    # the toggle said "Mascots: on" on pages with none, such as /docs); n93: the chat's button shows Onto, so every page
    # with it has the toggle too
    # n241: the button, then the footer's cookie pill under it, then the note (the founder's order)
    mascots = has_mascots(body, page) or chat
    toggle = ('<button type="button" class="btn ghost small" data-mascot-toggle aria-pressed="true">Mascots: on</button>'
              if mascots else "")
    toggle_note = ('<span class="muted tiny" id="mascot-toggle-note">Your choice applies across the site and is saved in this browser.</span>'
                   if mascots else "")
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
{robots}
{"" if noindex else f'<link rel="canonical" href="{canonical}">'}
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{html.escape(v['PRODUCT'])}">
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:image" content="{og_image}">
{og_size}
<meta property="og:image:alt" content="{og_alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}">
<meta name="twitter:image" content="{og_image}">
<meta name="twitter:image:alt" content="{og_alt}">
<link rel="alternate" type="text/plain" href="/llms.txt" title="llms.txt">
{md_alternate}
{"" if noindex else '<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">'}
<meta name="theme-color" content="#FBF8F5" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#1F1B19" media="(prefers-color-scheme: dark)">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/static/favicon.png" type="image/png" sizes="64x64">
<link rel="icon" href="/static/icon-512.png" type="image/png" sizes="512x512">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preload" href="/static/fonts/fredoka-var.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/static/fonts/nunito-var.woff2" as="font" type="font/woff2" crossorigin>
<script>{THEME_JS}</script>
<link rel="stylesheet" href="/static/site.css?v={v['ASSET_V']}">
{head}
</head>
<body class="page-{page}">
<a class="skip" href="#main">{skip}</a>
<div class="deco deco-dots deco-tl" aria-hidden="true"></div>
<div class="deco deco-arc deco-br" aria-hidden="true"></div>
<header class="site-header">
  <div class="wrap header-row"{en}>
    <a class="brand" href="/" aria-label="{html.escape(v['PRODUCT'])}, for Microsoft Fabric, home">
      {_LOGO}
      <span class="brand-text"><span class="wordmark">{html.escape(v['PRODUCT_LOWER'])}</span> <span class="tagline">For Microsoft Fabric.</span></span>
    </a>
    <nav id="site-nav" class="site-nav" aria-label="Main">
      {nav_html}
      <a class="icon-link" href="{GITHUB}" aria-label="Source on GitHub" rel="noopener">{_GITHUB_ICON}</a>
    </nav>
    <div class="header-tools">{_THEME_BUTTON}<button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav" aria-label="Menu"><span></span><span></span><span></span></button></div>
  </div>
</header>
<main id="main" tabindex="-1">
{body}
</main>
<footer class="site-footer">
  <div class="wrap footer-grid"{en}>
    <div>
      <div class="brand small">{_LOGO}<span class="wordmark">{html.escape(v['PRODUCT_LOWER'])}</span></div>
      <p class="footer-social"><a href="{INSTAGRAM}" rel="noopener" aria-label="Krusgraph on Instagram">{_INSTAGRAM_ICON}<span>Instagram</span></a><a href="{TIKTOK}" rel="noopener" aria-label="Krusgraph on TikTok">{_TIKTOK_ICON}<span>TikTok</span></a><a href="{LINKEDIN}" rel="noopener" aria-label="Krusgraph on LinkedIn">{_LINKEDIN_ICON}<span>LinkedIn</span></a></p>
      <p class="muted">{html.escape(v['PRODUCT'])} by Kruse Consulting AB · Open source under the MIT licence.</p>
      <p class="muted tiny footer-company">{html.escape(v['COMPANY_LINE'])} · <a href="mailto:{html.escape(v['CONTACT'])}">{html.escape(v['CONTACT'])}</a></p>
      <p class="muted tiny footer-facts">{html.escape(v['BEHIND'])}.<br>{html.escape(v['BUILT'])}. <a href="/it">For your IT department</a>.</p>
      <p class="muted tiny footer-status">{html.escape(v['PRODUCT'])} is a preview service. <a href="/docs#tool-reference">The tools</a> · <a href="/privacy">How data and access are handled</a> · <a href="/trust">Security and data</a>.</p>
      <p class="muted tiny">Microsoft Fabric and Fabric IQ are trademarks of Microsoft Corporation. {html.escape(v['PRODUCT'])} is an independent product, not made by Microsoft.</p>
    </div>
    <nav class="footer-links" aria-label="Footer">
      <a href="/check?example=sample&amp;guide=1">Try the guided demo</a><a href="/check">{CHECK_LABEL}</a><a href="/use-cases">Use cases</a><a href="/ways">Three ways in</a><a href="/start">{CONNECT_LABEL}</a><a href="/docs">Docs</a><a href="/blog">Blog</a><a href="/lovable">Use with Lovable</a><a href="/privacy">Privacy</a><a href="/cookies">Cookies</a><a href="/trust">Security and data</a><a href="/support">Get help</a><a href="/partners">Try a pilot</a><a href="/pricing">Pricing</a><a href="/terms">Terms</a><a href="/accessibility">Accessibility</a>
      <a href="{GITHUB}" rel="noopener">GitHub</a><a href="mailto:{html.escape(v['CONTACT'])}">{html.escape(v['CONTACT'])}</a>
    </nav>
    <div class="footer-controls">
      {toggle}
      {_legal().cookie_panel_html()}
      {toggle_note}
    </div>
  </div>
</footer>{chr(10) + chat_launch_html() if chat else ""}{_tips_json() if chat or page == "check" else ""}
<script src="/static/mascots.js?v={v['ASSET_V']}" defer></script>
<script src="/static/site.js?v={v['ASSET_V']}" defer></script>
</body>
</html>"""


BUILD_DOCS = {"join_path": "How {{PRODUCT}} uses graph theory", "semantic_model_draft": "One plan, five Fabric pieces",
              "rayfin_connector": "Tools", "app_starter": "Use with Lovable"}


def build_doc_anchor(tool: str) -> str:
    return "/docs#" + _slug(_fill(BUILD_DOCS[tool], escape=False))


def _bar_chart(chart: dict) -> str:
    """Horizontal bars as inline SVG, scaled to the largest value; the numbers are the query's."""
    e = html.escape
    bars = chart["bars"]
    top = max((b["value"] or 0) for b in bars) or 1
    row, label_w, width = 30, 110, 360
    h = row * len(bars) + 8
    out = []
    for i, b in enumerate(bars):
        y, w = 4 + i * row, max(2, round((width - label_w - 60) * (b["value"] or 0) / top))
        out.append(f'<text x="{label_w - 8}" y="{y + 17}" text-anchor="end" class="bar-label">{e(str(b["label"]))}</text>'
                   f'<rect x="{label_w}" y="{y + 4}" width="{w}" height="18" rx="3" class="bar"/>'
                   f'<text x="{label_w + w + 6}" y="{y + 17}" class="bar-value">{b["value"]:g}</text>')
    return (f'<svg class="bar-chart" viewBox="0 0 {width} {h}" role="img" aria-label="{e(chart["question"])}: '
            + e("; ".join(f'{b["label"]} {b["value"]:g}' for b in bars)) + f'">{"".join(out)}</svg>')


def _card(tool: str, title: str, body: str) -> str:
    """n234: the card's line says a plain qualifier at most (tool_status.plain) and links the docs; no tool name, no
    test record."""
    from .tool_status import plain
    e = html.escape
    word = plain(tool)
    status = f'<span class="build-status">{e(word[:1].upper() + word[1:])}</span> · ' if word else ""
    return (f'<article class="build-card" data-tool="{e(tool)}"><header><h3>{e(title)}</h3>'
            f'<p class="build-meta">{status}<a href="{build_doc_anchor(tool)}">docs</a></p></header>{body}</article>')


# The path from tables to Fabric items, as the hosted tools walk it (the server's instructions): each step with the tools
# that do it and what you do yourself. Counted, not typed: the calls come from these tuples and tool_status.BUILDS.
def build_path() -> list[dict]:
    from .tool_status import BUILDS
    creating = tuple(t for _, t in BUILDS)
    return [
        {"title": "Connect", "tools": ("list_workspaces", "list_sources"),
         "you": "You sign in with Microsoft and pick a workspace and a lakehouse."},
        {"title": "The plan is drawn up", "tools": ("plan_backend",),
         "you": "You read the keys and relationships; nothing is created."},
        {"title": "The plan is checked against the data", "tools": ("validate_plan",),
         "you": "You approve the plan, or correct a key first."},
        {"title": "The parts are created", "tools": creating,
         "you": "You ask for each part. Each shows what it would create first, and creates when you say so."},
    ]


def build_path_html() -> str:
    """The row of steps above the cards, with the counts from the path and the demo plan (n224: no minutes; the 20-minute
    demo's budget is a script, not a measured time)."""
    from .demo import demo_plan
    e = html.escape
    path = build_path()
    before = sum(len(s["tools"]) for s in path[:-1])
    parts = len(path[-1]["tools"])
    d = demo_plan()
    keyed = sum(1 for t in d["tables"] if t["key"])
    items = "".join(
        f'<li><span class="path-n" aria-hidden="true">{i}</span><h3>{e(s["title"])}</h3>'
        f'<p class="path-tools">{", ".join(f"<code>{e(t)}</code>" for t in s["tools"])}</p><p>{e(s["you"])}</p></li>'
        for i, s in enumerate(path, 1))
    return (f'<ol class="path-steps" aria-label="From tables to Fabric items in {len(path)} steps">{items}</ol>'
            f'<p class="path-facts">{len(path)} steps. {before} tool calls take you from your tables to a checked plan; '
            f'then one call per part, {parts} parts in all. On the shop schema the plan has {len(d["tables"])} tables, '
            f'{keyed} with keys and {len(d["relationships"])} relationships, without anyone writing code or configuration.</p>'
            f'<p class="path-facts">Each part after the checked plan is one call when you ask for it. The '
            f'<a href="/local#the-20-minute-demo">20-minute demo</a> walks the same steps on the seven-table sample and ends '
            f'with the plan checked against the rows and the exports in your hands; it is a script, not a measured time on your '
            f'schema.</p>')


def build_html() -> str:
    """The four cards "What you can build automatically from a plan" on /use-cases, from demo.build_cards()."""
    from .demo import build_cards
    e = html.escape
    c = build_cards()
    cards = []
    ch = c["chart"]
    if ch:
        steps = "; ".join(f'{s["from"]} → {s["to"]} on {", ".join(s["on"])} ({s["rule"]}, {s["direction"]})' for s in ch["steps"])
        cards.append(_card("join_path", "A chart along the safest join path",
                           f'<figure class="build-chart">{_bar_chart(ch)}<figcaption>{e(ch["question"])}</figcaption></figure>'
                           f'<p class="muted tiny">Path: {e(steps)}; {e(ch["why"])}. Measure <code>{e(ch["expression"])}</code> from '
                           f'<code>semantic_model_draft</code>, summed over the synthetic seed rows.</p>'
                           f'<details class="tech"><summary>SQL</summary><pre class="build-pre">{e(ch["sql"])}</pre></details>'))
    m = c["model"]
    rels = "".join(f'<li><code>{e(r["from"])}</code> → <code>{e(r["to"])}</code>: many-to-one, {e(r["filter"])}'
                   + ("" if r["active"] else " (inactive)") + "</li>" for r in m["relationships"])
    meas = "".join(f'<li><code>{e(x["table"])}</code> · {e(x["name"])}: <code>{e(x["expression"])}</code></li>' for x in m["measures"])
    ad = m["amount_demo"]
    amounts = (f'<p><strong>Header-level amounts:</strong> {e(m["amount_check"])}'
               + (f' ({e(", ".join(f"{x['table']}.{x['column']}" for x in m["header_amounts"]))})' if m["header_amounts"] else "")
               + f'. {e(m["amount_rule"])} In the synthetic example <code>{e(ad["line"])}</code> → <code>{e(ad["header"])}</code>, '
               f'<code>SUM({e(ad["header"])}.{e(ad["column"])})</code> over the joined lines gives {ad["before"]:g}; summed on '
               f'<code>{e(ad["header"])}</code> it gives {ad["after"]:g}, and the lines add up to {ad["lines_total"]:g}.</p>')
    cards.append(_card("semantic_model_draft", "A Power BI semantic model draft",
                       f'<h4>Relationships</h4><ul class="build-list">{rels}</ul><h4>Suggested measures</h4><ul class="build-list">{meas}</ul>{amounts}'
                       f'<p class="muted tiny">{len(m["files"])} TMDL files; keyless: {e(", ".join(m["keyless"]) or "none")}.</p>'))
    r = c["rayfin"]
    ents = "".join(f'<li><code>{e(x["class"])}</code> ← <code>{e(x["table"])}</code>'
                   + (f', key <code>{e(", ".join(x["key"]))}</code>' if x["key"] else ", no key")
                   + ("; " + ", ".join(f'@{e(l["kind"])} <code>{e(l["to"])}</code>' for l in x["links"]) if x["links"] else "") + "</li>"
                   for x in r["entities"])
    cards.append(_card("rayfin_connector", "Rayfin connector entities",
                       f'<ul class="build-list">{ents}</ul><p class="muted tiny">{len(r["files"])} files, including <code>schema.ts</code>.</p>'))
    a = c["app"]
    cards.append(_card("app_starter", "An app starter prompt and a GraphQL query",
                       f'<h4>{e(a["query"]["title"])}</h4><pre class="build-pre">{e(a["query"]["query"])}</pre>'
                       f'<details class="tech"><summary>The prompt</summary><pre class="build-pre">{e(a["prompt"])}</pre></details>'
                       f'<p class="muted tiny">One of {a["queries"]} queries <code>app_starter</code> writes. The endpoint has placeholders: the demo has no workspace.</p>'))
    return "".join(cards)


def partners_vars() -> dict[str, str]:
    """n75: the illustrative delivery on /partners repeats the synthetic order of the demo (seed.AMOUNT_DEMO), read from
    the engine's own run of it: the order's amount, what a join over its lines counts it as, and how many lines it has."""
    from .amounts import demo
    from .demo_app import _amount
    d = demo()
    return {"DEMO_ORDER_AMOUNT": _amount(d["after"]), "DEMO_ORDER_DOUBLED": _amount(d["before"]),
            "DEMO_ORDER_LINES": str(d["finding"]["rows_per_header"]["max_lines"])}


# n92: the chat demo (on every ordinary page since n93). The three results it can show, with the tool that drafts them
# and the tool that creates them in Fabric; what the chat says about creating comes from tool_status, not from the chat's
# own text.
CHAT_RESULTS = (("model", "semantic_model_draft", "create_semantic_model"), ("ontology", "ontology_draft", "create_ontology"),
                ("domains", "domain_draft", ""),
                # n224: the data flow (bronze -> silver -> gold -> the model), moved here from the home page's replay card;
                # its status is the gold views' (the step's last stage, drafted by gold_views_draft)
                ("flow", "gold_views_draft", "create_gold_views"),
                # n161: the two runnable steps after them. Fixes: validate_plan proposes them, create_silver_notebook
                # applies the accepted ones; dbt: dbt_schema writes the project's files and nothing creates or runs it.
                ("fixes", "validate_plan", "create_silver_notebook"), ("dbt", "dbt_schema", ""))
# n177: the option each step's drafting tool runs with in the demo (demo.py: fixes=true, project=true)
CHAT_OPTIONS = {"fixes": "fixes=true", "dbt": "project=true"}
# n161: the results whose end text also says how far the drafting tool has been tried (data-draft-status-*)
CHAT_DRAFT_STATUS = ("fixes",)
# n93: the pages that never get the chat's button: /demo (a redirect to /check). n154: the button is on every other page,
# the home page and /check included (the founder's decision of 8 November 2026, undoing n149's PILL_OFF). /check's policy says
# connect-src 'none', so the page carries the demo plan inline (chat_plan_html) and the chat fetches nothing there.
CHAT_OFF = ("/demo",)

# n149: the blog article on the total that doubles, linked from the start page's before and after and /check's example
BLOG_TOTALS = "/blog/fabric-totals-double-after-join"

# n149: the two ways in, with the same labels wherever they are offered (the hero, the middle of the start page, after a
# /check result, /pricing, the navigation and the footer): the primary to /check, the secondary to /start.
CHECK_LABEL = "Check my tables"
CONNECT_LABEL = "Connect to my Fabric"


def chat_status(tool: str, option: str = "") -> str:
    """A tool's status as the chat says it (n93): a short plain sentence without the tool's name, built from tool_status
    and saying no more than it: whether it created its item in a live Fabric workspace (build_word), whether that item
    was reviewed there (REVIEWED), how a tool that has not run live is tested, and whether creating needs a permission the
    hosted app does not ask for today (available == OPERATOR)."""
    from . import tool_status as ts
    s = ts.STATUS[tool]
    # n177: a step that uses an option (fixes=true, project=true) says how far that was tried, not how far the tool was
    # without it (the founder, 9 November 2026: the chat's words must match docs/LIVE-TEST.md)
    if option and (tool, option) not in ts.LIVE_OPTIONS:
        label, without = ts.OPTION_WORDS[(tool, option)]
        if not s.live:
            return f"{label}: tested with unit tests."
        return (f"{label}: tested with unit tests; {without} ran against a live Fabric workspace"
                + (" as a draft." if s.kind == ts.DRAFT else "."))
    if s.kind == ts.CREATES:
        made = ts.build_word(tool)
        if made == "creates":
            out = "Created in a live Fabric workspace" + (" and reviewed there." if tool in ts.REVIEWED else ".")
        elif made == "updates":
            out = "Updated in place in a live Fabric workspace; creating a new one is experimental."
        else:
            out = "Creating it is experimental."
    elif s.live:
        out = "Run against a live Fabric workspace" + (" as a draft." if s.kind == ts.DRAFT else ".")
    else:
        out = "Tested with unit tests." if s.tested.startswith("unit tests") else "Experimental."
    if s.available == ts.OPERATOR:
        out += " Creating it needs a permission the hosted service does not ask for today."
    return out


def chat_does(create):
    """n94: data-does-* for a result. "creates" only when the creating tool creates live (build_word) and the hosted
    service asks for its permission (available is not OPERATOR); "drafts-gated" when such a tool exists but its
    permission is not asked for today; "drafts" when nothing creates it (data products)."""
    from . import tool_status as ts
    if not create:
        return "drafts"
    if ts.build_word(create) == "creates" and ts.STATUS[create].available != ts.OPERATOR:
        return "creates"
    return "drafts-gated"


def chat_launch_html() -> str:
    """The chat demo's button (n92, the founder's decision of 4 November 2026; on every ordinary page since n93). Hidden
    without JavaScript; site.js shows it, and the first click (or a chat to restore, n93) loads chat-demo.css and
    chat-demo.js, which fetch /demo/plan.json and nothing else. Each result's status sentence and whether the agent
    creates it in Fabric (tool_status.build_word) ride along as data attributes."""
    from . import tool_status as ts
    v = _vars()
    e = lambda x: html.escape(x, quote=True)
    attrs = [f'data-product="{e(v["PRODUCT"])}"', f'data-css="/static/chat-demo.css?v={v["ASSET_V"]}"',
             f'data-js="/static/chat-demo.js?v={v["ASSET_V"]}"', 'data-fallback="/check?example=sample"',
             f'data-label-check="{e(CHECK_LABEL)}"', f'data-label-connect="{e(CONNECT_LABEL)}"']   # n158: the chat's two exits
    for key, draft, create in CHAT_RESULTS:
        tool = create or draft
        attrs += [f'data-status-{key}="{e(chat_status(tool, CHAT_OPTIONS.get(key, "") if not create else ""))}"',
                  f'data-does-{key}="{chat_does(create)}"']
        if key in CHAT_DRAFT_STATUS:
            attrs.append(f'data-draft-status-{key}="{e(chat_status(draft, CHAT_OPTIONS.get(key, "")))}"')
    return (f'<button class="kgc-launch" id="kgcLaunch" type="button" aria-expanded="false" hidden '
            f'{" ".join(attrs)}><span class="kgc-fig" aria-hidden="true"></span>Try a demo</button>')


_CHAT_BUTTON = re.compile(r'\n?<button class="kgc-launch" id="kgcLaunch"[^>]*>.*?</button>', re.S)


def strip_chat(page: str) -> str:
    """The page without the chat's button: for a page whose content security policy says connect-src 'none', where the
    chat could not fetch its plan (server.py), unless the page carries the plan itself (chat_plan_html)."""
    return page if 'id="kgcPlan"' in page else _CHAT_BUTTON.sub("", page)


def chat_plan_html() -> str:
    """n154: the demo plan as an inert JSON block, for /check, whose policy lets the page fetch nothing (connect-src
    'none'); chat-demo.js reads it instead of GET /demo/plan.json. The same data as /demo/plan.json, with "<" escaped so
    the block cannot end early (and "{{", n162)."""
    from .demo import demo_plan_json
    # n162: "{{" only occurs inside strings (the dbt excerpt's Jinja), escaped so the page has no template marker left
    return ('<script type="application/json" id="kgcPlan">'
            + demo_plan_json().replace("<", "\\u003c").replace("{{", "\\u007b\\u007b") + "</script>")


# HC1: the home page's line over the diagram (decision MP-1, 10 December 2026). Six: silver and gold notebooks, a
# pipeline, a semantic model, a report and an ontology, each created live (README.md); two experimental: a data agent
# and a new API for GraphQL. The diagram under it keeps every item's own label.
HOME_DIAGRAM_INTRO = "One plan. Six kinds of Fabric items built from it, and two more as experimental."


def _home_vars() -> dict[str, str]:
    """The start page's server-rendered parts: the film, the before/after example and the four-products diagram."""
    # n196: the before/after chip, "Which Krusgraph should I use?" and "What Krusgraph reads" left the home page
    # n206: the hub ("Your data in Fabric / What Krusgraph builds / Where you build") left the home page: it said what the
    # four-products diagram (HOME_OFFERING) says. hub_html stays for anyone who needs it.
    return {"HOME_FILM": film_html(hero=True),                                    # n157; n196: under the headline
            "HOME_DEMO_FILM": demo_film_html(),                                   # YT1: the YouTube film, click to load
            "HOME_OFFERING": _offering().diagram_html(intro=HOME_DIAGRAM_INTRO, who=False),                         # n177
            "HOME_APP_FILM": app_film_html(home=True),                          # APFILM1: the app film, under the diagram
            "HOME_WHY": _why().home_html()}                                      # W8: the eight points, one line each


def _why():
    from . import why
    return why


def _offering():
    from . import offering
    return offering

PYODIDE_DIR = STATIC_DIR / "pyodide"
CHECK_DOWNLOAD = ("pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json",
                  "sqlite3-1.0.0-cp312-cp312-pyodide_2024_0_wasm32.whl")      # what /check's worker loads, besides the engine


def check_download_bytes() -> int:
    """What the first visit to /check downloads, uncompressed: Pyodide's files, the engine zip and the page's two scripts."""
    from .browser_check import engine_zip
    return (sum((PYODIDE_DIR / n).stat().st_size for n in CHECK_DOWNLOAD) + len(engine_zip())
            + sum((STATIC_DIR / n).stat().st_size for n in ("check.js", "check-worker.js")))


# n224 (S1 section 3.2): the seconds measured on a local server (n38) are no longer on /check; they held for seven synthetic
# tables on one machine, not for a visitor's files.


def check_vars() -> dict[str, str]:
    from .browser_check import engine_zip
    v = hashlib.sha256(engine_zip()).hexdigest()[:10]
    # n49: the start page may fetch these ahead of a visit to /check, at exactly the URLs the worker asks for, so the
    # browser's cache answers the worker (site.js, checkPrefetch)
    urls = [f"/static/pyodide/{n}" for n in CHECK_DOWNLOAD] + [f"/check/engine.zip?v={v}"]
    return {"CHECK_MB": str(round(check_download_bytes() / 1e6)), "CHECK_ENGINE_V": v, "CHECK_PREFETCH": " ".join(urls)}


SAP_CORE = ("VBAK", "VBAP")


def _sap_condition(text: str) -> str:
    """TEXT1: a pack condition as the page says it: what a reader checks in their own system. The pack keeps its own note."""
    return text.replace("; that S/4HANA uses the same values is not verified", "; on S/4HANA, check the values in your own system")


def sap_vars() -> dict[str, str]:
    """n188: /sap, the home page's former SAP point on its own page: the keys and the links of VBAK, VBAP and their
    neighbours, read from the SAP pack (fabric_backend/packs/sap), each with its numbered public source."""
    from . import sap_pack
    from . import tool_status as ts
    pack = sap_pack.load("sap")
    e = html.escape
    rels = [r for r in pack["relationships"] if r["source"] in SAP_CORE or r["target"] in SAP_CORE]
    names = list(SAP_CORE) + sorted({t for r in rels for t in (r["source"], r["target"])} - set(SAP_CORE))
    used: list[str] = []
    def refs(ids: list[str]) -> str:
        for i in ids:
            if i not in used:
                used.append(i)
        return " ".join(f'<a href="#sap-src-{e(i)}">[{used.index(i) + 1}]</a>' for i in ids)
    cols = lambda xs: ", ".join(f"<code>{e(c)}</code>" for c in xs)
    keys = "".join(f'<tr><th scope="row"><code>{e(n)}</code></th><td>{e(pack["tables"][n]["en"])}</td><td>{cols(pack["tables"][n]["key"])}</td>'
                   f'<td>{refs(pack["tables"][n]["sources"])}</td></tr>' for n in names if n in pack["tables"])
    links = "".join(
        f'<tr><td><code>{e(r["source"])}</code> ({cols(r["source_cols"])}) → <code>{e(r["target"])}</code> ({cols(r["target_cols"])})</td>'
        f'<td>{e(r["cardinality"])}{" (" + e(r["role"].replace("_", " ")) + ")" if r.get("role") else ""}</td>'
        f'<td>{"Listed, not applied" if r.get("apply") is False else "Applied"}{": " + e(_sap_condition(r["condition"])) if r.get("condition") else ""}</td>'
        f'<td>{refs(r["sources"])}</td></tr>' for r in rels)
    def src(i: str) -> str:
        x = pack["sources"][i]
        read = re.search(r"\bRead (\d{1,2} [A-Z][a-z]+ \d{4})\b", x.get("note", ""))      # SAPCHK1: pages read after the pack was written
        seen = ((f"Read {read.group(1)}." if read else "Read when the pack was written.") if x.get("fetched")
                else "Cited from public knowledge of the documentation.")
        return (f'<li id="sap-src-{e(i)}"><a href="{e(x["url"])}"{NEW_TAB}>{e(x["title"])}</a> ({e(x.get("publisher", ""))}). '
                f'<span class="muted tiny">{e(seen)}</span></li>')
    table = lambda head, body, label: (f'<div class="table-wrap" tabindex="0" role="region" aria-label="{label}"><table><thead><tr>'
                                       + "".join(f'<th scope="col">{h}</th>' for h in head) + f"</tr></thead><tbody>{body}</tbody></table></div>")
    docs = docs_anchors().get("sap-on-fabric", "/docs")
    return {
        "SAP_STATUS": e("A draft, tried on a synthetic SAP schema."),   # n234
        "SAP_KEYS": table(("Table", "What it holds", "Key", "Source"), keys, "Keys of the SAP tables"),
        "SAP_LINKS": table(("Link", "Cardinality", "Applied or listed", "Source"), links, "Links of VBAK and VBAP"),
        "SAP_SOURCES": '<ol class="sap-sources">' + "".join(src(i) for i in used) + "</ol>",
        "SAP_MORE": (f'In the docs: <a href="{docs}#sap-on-fabric">SAP on Fabric</a>. The pack has {len(pack["tables"])} tables and '
                     f'{len(pack["relationships"])} relationships.'),
    }


# BCDR2 (4 December 2026): a service notice the maintainer sets during an incident or planned work, shown on the home
# page and /support. One environment variable on the container app, plain text, escaped, at most NOTICE_MAX characters;
# unset or empty shows nothing. Changing it starts a new revision, so it takes effect within a minute or two
# (docs/BCDR-REHEARSAL.md, part D). It is not a status page: with the whole service down nobody sees it.
NOTICE_ENV = "KRUSGRAPH_SERVICE_NOTICE"
NOTICE_MAX = 400
NOTICE_PAGES = ("/", "/support")


def service_notice() -> str:
    text = " ".join((os.environ.get(NOTICE_ENV) or "").split())
    return text[:NOTICE_MAX - 1].rstrip() + "…" if len(text) > NOTICE_MAX else text


def service_notice_html() -> str:
    text = service_notice()
    if not text:
        return ""
    return ('<section class="wrap service-notice" style="padding-top:16px;padding-bottom:0">'
            '<div class="card soft" role="status" style="padding:14px 18px;border-left:4px solid var(--mustard)">'
            f'<strong>Service notice:</strong> {html.escape(text)} '
            '<a href="/support">Get help</a></div></section>\n')


def render(path: str) -> str:
    template, title, description, nav = PAGES[path]
    v = _vars()
    body = _read(template)
    if "{{HOME_" in body:
        hv = _home_vars()
        body = re.sub(r"\{\{(HOME_\w+)\}\}", lambda m: hv.get(m.group(1), ""), body)
    if "{{DEMO_" in body:                                                  # the build cards on /use-cases/build (n55; their own page since n59)
        dv = {"DEMO_BUILD": build_html(), "DEMO_PATH": build_path_html()} if "{{DEMO_BUILD" in body or "{{DEMO_PATH" in body else {}
        if "{{DEMO_ORDER_" in body:                                        # n75: the synthetic order on /partners
            dv.update(partners_vars())
        body = re.sub(r"\{\{(DEMO_\w+)\}\}", lambda m: dv.get(m.group(1), ""), body)
    if "{{CHOOSE_" in body:                                               # n177: the four ways (offering.py)
        ov = _offering().choose_vars()
        body = re.sub(r"\{\{(CHOOSE_\w+)\}\}", lambda m: ov[m.group(1)], body)
    if "{{WAYS_" in body:                                                 # WAYS1: /ways and its entries (ways_in.py)
        from . import ways_in
        wv = {**ways_in.page_vars(), "WAYS_ENTRY_HOME": ways_in.entry_html("home"), "WAYS_ENTRY_PRICING": ways_in.entry_html("pricing")}
        body = re.sub(r"\{\{(WAYS_\w+)\}\}", lambda m: wv[m.group(1)], body)
    if "{{SAP_" in body:                                                  # n188: /sap, from the SAP pack itself
        sv = sap_vars()
        body = re.sub(r"\{\{(SAP_\w+)\}\}", lambda m: sv[m.group(1)], body)
    if "{{LANG_" in body:                                                 # LANG1: /de, /ch, /dk, /sv (the film, the flag)
        lv = lang_vars(path)
        body = re.sub(r"\{\{(LANG_\w+)\}\}", lambda m: lv[m.group(1)], body)
    if "{{SRC_" in body:                                                  # SRC1: /sources, from the packs and the engine
        from .sources_page import page_vars as src_vars
        srv = src_vars(path)
        body = re.sub(r"\{\{(SRC_\w+)\}\}", lambda m: srv[m.group(1)], body)
    if "{{START_GUIDE}}" in body:                                         # CN1: the step-by-step connect guide (start_guide.py)
        from .start_guide import guide_html
        body = body.replace("{{START_GUIDE}}", guide_html())
    if "{{ORG_STEPS}}" in body:                                           # ONB1: three steps for an organisation (start_guide.py)
        from .start_guide import org_steps_html
        body = body.replace("{{ORG_STEPS}}", org_steps_html())
    if "{{START_CONNECT}}" in body:                                       # n149: the client chooser, on /start (it was the home page's)
        body = body.replace("{{START_CONNECT}}", connect_menu_html("start"))
    if "{{TRY_IN_CLAUDE}}" in body:                                       # n170: one click from the site into Claude
        body = body.replace("{{TRY_IN_CLAUDE}}", try_in_claude_html("#step-3" if path == "/start" else "/start#step-3", short=path == "/"))
    if "{{CHECK_" in body:
        cv = check_vars()
        body = re.sub(r"\{\{(CHECK_\w+)\}\}", lambda m: cv.get(m.group(1), ""), body)
    if "{{LEGAL_" in body:                                                # G1: /cookies and /accessibility (legal.py)
        lv = _legal().page_vars()
        body = re.sub(r"\{\{(LEGAL_\w+)\}\}", lambda m: lv[m.group(1)], body)
    if "{{GS_BODY}}" in body:                                              # BL2: /getting-started (tenant_settings.py)
        from .tenant_settings import page_html as gs_html
        body = body.replace("{{GS_BODY}}", gs_html())
    if "{{SCORES_BODY}}" in body:                                          # BL30: /scores, from docs/scores.json
        body = body.replace("{{SCORES_BODY}}", scores_html())
    if "{{UC_" in body:
        from .use_cases import page_vars
        uv = page_vars()
        body = re.sub(r"\{\{(UC_\w+)\}\}", lambda m: uv.get(m.group(1), ""), body)
    if "{{ACCESS_STEPS}}" in body:                                       # TENANT1: /pilot/fabric, only with the table on
        from .tenant_access import pilot_html
        body = body.replace("{{ACCESS_STEPS}}", pilot_html())
    body = _fill(_conditional(_access(body), v))
    if path in NOTICE_PAGES:                                               # BCDR2: the maintainer's service notice, if set
        body = service_notice_html() + body
    from . import signup                                                   # SU1: the trial signup form, only with the switch on
    body = signup.inject_page(path, body)
    if path == "/check":                                                   # n154: the chat's plan, inline (chat_plan_html)
        body += "\n" + chat_plan_html()
    head = json_ld() if path == "/" else ""
    if path == "/check":                                                   # CHK1: the chips and the card, only with their switch on
        from .check_chips import apply as chips_apply
        body, head = chips_apply(body, head)
        from .check_postgres import apply as postgres_apply                # SUPA1: Supabase or PostgreSQL, only with its switch on
        body, head = postgres_apply(body, head)
        from .check_sources.page import apply as sources_apply             # CHKSRC1: where is your data, only with a switch of its own on
        body, head = sources_apply(body, head)
        from .column_trace.page import link as trace_link                  # COLLIN1: a link to /trace, only with its switch on
        body = trace_link(body)
    if path == "/":                                                        # SE1: Bing Webmaster Tools' site verification
        from .discovery import BING_SITE_AUTH
        head = f'<meta name="msvalidate.01" content="{html.escape(BING_SITE_AUTH, quote=True)}" />\n' + head
    if path == "/" or path in LANG_PAGES:                                  # LANG1: the language pages and the home page
        head = hreflang_links() + ("\n" + head if head else "")
    out = _shell(title, description, body, page=template.split(".")[0], nav=nav, noindex=(path == "/mascots"), head=head, path=path,
                 chat=path not in CHAT_OFF)
    return out


# BL30 (21 November 2026, backlog C-09): /scores shows docs/scores.json as it is, read when the page is opened, with
# the misses and wrong answers next to the hits and no word beyond the numbers. tests/f2_corpus.py writes the file and
# tests/test_f2_corpus.py keeps it equal to what the engine does; this page never rewrites it.
SCORES_JSON = HERE.parent / "docs" / "scores.json"
SCORES_HISTORY = GITHUB + "/commits/main/docs/scores.json"


def scores_data() -> dict | None:
    """docs/scores.json, or None when this build does not carry it (the image holds the package only)."""
    try:
        return json.loads(SCORES_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def scores_commit() -> tuple[str, str] | None:
    """(short commit, date) of the last commit that changed docs/scores.json, from git when this is a full clone;
    None in a shallow clone (its one commit would look like the change) or without git."""
    import subprocess
    root = str(SCORES_JSON.parent.parent)
    try:
        shallow = subprocess.run(["git", "-C", root, "rev-parse", "--is-shallow-repository"], capture_output=True, text=True, timeout=5)
        if shallow.returncode != 0 or shallow.stdout.strip() != "false":
            return None
        out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%h %cs", "--", "docs/scores.json"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    parts = out.stdout.split()
    return (parts[0], parts[1]) if out.returncode == 0 and len(parts) == 2 else None


def scores_rows(data: dict) -> list[dict]:
    """One row per corpus: the "after" numbers (the engine on main), with the links missed counted as true minus found."""
    rows = []
    for c in data.get("corpora", []):
        a = c["after"]
        rows.append(dict(name=c["name"], title=c["title"], source=c.get("source", ""), row_count=c.get("row_count", 0),
                         tables=a["tables"], keys_true=a["keys_true"], keys_right=a["keys_right"], keys_wrong=a["keys_wrong"],
                         keys_missed=a["keys_missed"], keys_extra=a["keys_extra"], links_true=a["links_true"],
                         links_found=a["links_found"], links_missed=a["links_true"] - a["links_found"], links_wrong=a["links_wrong"]))
    return rows


def scores_html() -> str:
    e = html.escape
    data = scores_data()
    history = f'<a href="{e(SCORES_HISTORY, quote=True)}" rel="noopener">the file\'s history on GitHub</a>'
    rows = scores_rows(data) if data else []
    if not rows:
        # TXT1: the hosted image carries the package only (.dockerignore), so docs/scores.json is not there and the page
        # showed no number; it says so in plain words and links the numbers in the repository
        return (f'<p class="note">There are no scores on this site yet: this server was installed without the file the '
                f'numbers are read from, <code>docs/scores.json</code>. The numbers are in '
                f'<a href="{e(GITHUB, quote=True)}/blob/main/docs/scores.json" rel="noopener">the repository</a>, and '
                f'every change to them in {history}.</p>')
    when = scores_commit()
    as_of = (f"These numbers were last changed in commit <code>{e(when[0])}</code> on {e(when[1])}; every change is in {history}."
             if when else f"The commit and date of every change to these numbers are in {history}.")
    th = lambda cells: "".join(f'<th scope="col">{c}</th>' for c in cells)
    keys = "".join(f'<tr><th scope="row">{e(r["title"])} <code>{e(r["name"])}</code></th><td>{r["tables"]}</td>'
                   f'<td>{r["keys_true"]}</td><td>{r["keys_right"]}</td><td>{r["keys_wrong"]}</td><td>{r["keys_missed"]}</td>'
                   f'<td>{r["keys_extra"]}</td></tr>' for r in rows)
    links = "".join(f'<tr><th scope="row">{e(r["title"])} <code>{e(r["name"])}</code></th><td>{r["links_true"]}</td>'
                    f'<td>{r["links_found"]}</td><td>{r["links_missed"]}</td><td>{r["links_wrong"]}</td></tr>' for r in rows)
    sources = "".join(f'<li><strong>{e(r["title"])}</strong> (<code>{e(r["name"])}</code>): {e(r["source"])}. '
                      f'{r["row_count"]} rows in {r["tables"]} tables.</li>' for r in rows)
    columns = data.get("columns", {})
    read = (f'The numbers below are read from <a href="{e(GITHUB, quote=True)}/blob/main/docs/scores.json" rel="noopener">'
            '<code>docs/scores.json</code></a> when this page is opened; the tests fail when the engine gives other '
            'numbers. Misses and wrong answers are listed with the hits.')
    return f"""<p>{read}</p>
  <p>{as_of}</p>
  <p>The corpora are synthetic rows or public schemas, never a customer's data. They run in SQLite. How
  the corpus is built and how to run it again: <a href="{e(GITHUB, quote=True)}/blob/main/docs/SCORES.md" rel="noopener"><code>docs/SCORES.md</code></a>.</p>
  <p>The tables show the engine as it plans on main ({e(columns.get("after", "with the row profile"))}). How a key or a
  link is scored: {e(data.get("how_scored", ""))}.</p>
  <h2 id="keys">Keys</h2>
  <div class="table-wrap" tabindex="0" role="region" aria-label="Keys per corpus"><table class="scores-keys">
    <thead><tr>{th(["Corpus", "Tables", "True keys", "Right", "Wrong", "Missed", "Extra"])}</tr></thead>
    <tbody>{keys}</tbody>
  </table></div>
  <h2 id="links">Links</h2>
  <div class="table-wrap" tabindex="0" role="region" aria-label="Links per corpus"><table class="scores-links">
    <thead><tr>{th(["Corpus", "True links", "Found", "Missed", "Wrong"])}</tr></thead>
    <tbody>{links}</tbody>
  </table></div>
  <p>Missed links are the true links minus the ones found. The names-only and earlier numbers for each corpus are in
  <code>docs/scores.json</code> and <code>docs/SCORES.md</code>.</p>
  <h2 id="corpora">The corpora</h2>
  <ul>{sources}</ul>"""


PRIVACY_DESC = "How {{PRODUCT}} handles your Microsoft sign-in, access tokens, metadata, sample rows, query results, usage records and technical logs."
DOCS_DESC = "Connect {{PRODUCT}} to Claude, explore and check a plan against your data, keep the review, build from it, and see the status of each tool."   # SEO1: within 160 characters
LOVABLE_DESC = "Plan and create a GraphQL API in Microsoft Fabric from Lovable's chat with {{PRODUCT}} as a custom MCP connector, finish the three portal steps, then connect Lovable's Microsoft Fabric connector to it: the path that ran on 30 October 2026."


def privacy_md() -> str:
    md = _conditional(_access(_read("PRIVACY.md"), markdown=True), _vars())
    return _fill(re.sub(r"^\*Template\..*?\*\n", "", md, flags=re.S | re.M), escape=False)   # drop the template note


def _tool_statuses(md: str) -> str:
    """The Status and What it changes cells of the tool table, and the live-run list, from tool_status."""
    from . import tool_status as ts
    seen = set()

    def row(m: re.Match) -> str:
        name = m.group(1)
        seen.add(name)
        return f"| `{name}` | {ts.plain(name) or '—'} | {ts.STATUS[name].changes} | "     # n234: no test record
    md = re.sub(r"^\| `(\w+)` \| \{\{status\}\} \| \{\{changes\}\} \| ", row, md, flags=re.M)
    if seen != set(ts.STATUS):                                                # every tool once, no tool without a status
        raise ValueError(f"tool table and tool_status differ: {sorted(seen ^ set(ts.STATUS))}")
    return (md.replace("{{LIVE_RUN_BUILD}}", ts.LIVE_RUN_BUILD).replace("{{LIVE_RUN_LIST}}", ts.live_run_list())
              .replace("{{NOT_RUN_LIST}}", ts.not_run_list()).replace("{{FIRST_RUN_DATE}}", ts.FIRST_RUN_DATE)
              .replace("{{FIRST_RUN_STEPS}}", str(ts.FIRST_RUN_STEPS)).replace("{{OVERVIEW_TABLE}}", ts.overview_md(_registration_on())))


ALGORITHMS_START = "<!-- site:start -->"


def algorithms_md() -> str:
    """MATH1: the mathematics page's text from page_templates/ALGORITHMS.md (one source, which GitHub renders with its
    formulas too): what follows the site marker, with each "## " section as a "#### " part of the docs page."""
    text = _read("ALGORITHMS.md").split(ALGORITHMS_START, 1)[1].strip("\n")
    return re.sub(r"^## ", "#### ", text, flags=re.M)


def docs_md() -> str:
    from . import concepts, system_pages
    md = _read("DOCS.md").replace("{{SYSTEMS_TABLE}}", system_pages.table_md())     # SYSPAGE1: a file per system, first so its
    md = md.replace("{{SYSTEM_PAGES}}", system_pages.pages_md())                    # text is filled in like the rest
    md = md.replace("{{WHICH_KRUSGRAPH}}", _offering().decide_md())   # n188: first on the docs start page
    from . import claims                                                     # n194: What you can build (n190's grid)
    md = md.replace("{{CLAIMS_INTRO}}", claims.INTRO).replace("{{CLAIMS_TABLE}}", claims.markdown())
    from . import why                                                        # W8: /docs/why-krusgraph, one source with the home page
    md = md.replace("{{WHY_POINTS}}", why.markdown())
    md = md.replace("{{ALGORITHMS}}", algorithms_md())                       # MATH1: the formulas under each algorithm
    from . import answer_pages                                               # AI1: "Krusgraph in brief", from tool_status
    if "{{FACTS}}" in md:
        md = md.replace("{{FACTS}}", answer_pages.facts_md(_vars(), site_url(), _registration_on()))
    md = _conditional(_access(md, markdown=True).replace("{{RULES_TABLE}}", _rules_table()).replace("{{GLOSSARY_RULES}}", _glossary_rules()), {**_vars(), **_registered_vars()})
    md = _fill(concepts.fill(_tool_statuses(md)), escape=False)            # n86b: the Concepts pages' examples and statuses
    from . import topic_drafts                                               # TOPICS1: the shop's drafts, made by the generator
    if "{{TOPIC_EXAMPLE}}" in md:
        md = md.replace("{{TOPIC_EXAMPLE}}", topic_drafts.example_md()).replace("{{TOPIC_INSTRUCTIONS}}", topic_drafts.instructions_md())
    md = md.replace("{{SAP_PACK_TABLE}}", sap_pack_table_md())                # SAPDOC1: the pack's tables, keys and links
    return md.replace("{{TOOL_EXAMPLES}}", tool_examples_md())               # EXAMPLES1: last, so nothing rewrites an answer


SAP_PACK_TABLE_MARK = "<!-- generated by tools/sap_pack_table.py"


def sap_pack_table_md() -> str:
    """SAPDOC1: every table of the SAP pack with its key and every link, as tools/sap_pack_table.py wrote them to
    page_templates/SAP_PACK_TABLE.md (checked in; tests/test_sapdoc1_pack_table.py makes the text again and compares).
    The file's first line says it is generated and is left out of the page."""
    text = _read("SAP_PACK_TABLE.md")
    if not text.startswith(SAP_PACK_TABLE_MARK):
        raise ValueError("SAP_PACK_TABLE.md is not the file tools/sap_pack_table.py writes")
    return text.split("\n", 1)[1].strip("\n")


TOOL_EXAMPLES_MARK = "<!-- generated by tools/tool_examples.py"


def tool_examples_md() -> str:
    """EXAMPLES1: the example call and the cut answer per tool, as tools/tool_examples.py wrote them to
    page_templates/TOOL_EXAMPLES.md (checked in; tests/test_examples1_tool_examples.py makes them again and compares).
    The file's first line says it is generated and is left out of the page."""
    text = _read("TOOL_EXAMPLES.md")
    if not text.startswith(TOOL_EXAMPLES_MARK):
        raise ValueError("TOOL_EXAMPLES.md is not the file tools/tool_examples.py writes")
    return text.split("\n", 1)[1].strip("\n")


def lovable_md() -> str:
    return _fill(_conditional(_read("LOVABLE.md"), _vars()), escape=False)      # n73: step 1 depends on client registration


LOCAL_DESC = "Run {{PRODUCT}} on your own machine against SQL Server or a Fabric SQL endpoint over ODBC: the same rules, no account with us, and exactly what leaves the machine."


def local_md() -> str:
    return _fill(_read("LOCAL.md"), escape=False)


def local_html() -> str:
    body = f'<article class="wrap prose docs">{_md_to_html(local_md())}</article>'
    return _shell("Run {{PRODUCT}} locally", LOCAL_DESC, body, page="local", nav="docs", path="/local", chat=True)


def use_cases_md() -> str:
    from .use_cases import markdown
    v = _vars()
    return markdown(v["PRODUCT"], site_url(), v["CONTACT"])


# n68: the admin consent link on /start names this page as its redirect_uri, so Microsoft brings the admin back here
# instead of to the OAuth callback (which answered "This sign-in cannot continue"). The page reads Microsoft's own
# query string: admin_consent=True&tenant=<id> on success, error=<code>&error_description=<text> otherwise. Nothing is
# stored; the values are shown escaped and cut short. The address must be registered as a Web redirect URI on the
# Entra app before it works (otherwise Entra answers AADSTS50011 and never reaches it).
CONSENT_PATH = "/consent/done"
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def consent_done_html(params, guide: bool | str = False, marked: bool = True) -> str:
    """The page after Microsoft's admin consent: granted, refused (with the code and the next step), or opened directly.
    OB1: `guide` when the consent came from the Marketplace getting-started guide and its step 1 is now marked done.
    OT1: `guide` may be the list's own address instead (/welcome for an organisation without a purchase).
    CF1: granted only with admin_consent=True and no error (Microsoft's error answer carries admin_consent=True too);
    a refusal names the code and offers to try again. From the guide, `marked` False says step 1 could not be marked,
    and the next step is the AI assistant, with Microsoft Fabric after it in one plain line."""
    v = _vars()
    e = html.escape
    p = e(v["PRODUCT"])
    get = lambda k: str(params.get(k, "") or "")
    code = re.sub(r"[^A-Za-z0-9_.-]", "", get("error"))[:60]
    desc = " ".join(get("error_description").split())[:400]
    granted = get("admin_consent").strip().lower() == "true" and not (get("error").strip() or desc)
    tenant = get("tenant").strip()
    tenant_line = f'<p class="muted tiny">Tenant: <code>{e(tenant)}</code>.</p>' if _GUID.match(tenant) else ""
    to = guide if isinstance(guide, str) and guide in ("/marketplace/welcome", "/welcome") else "/marketplace/welcome"
    if granted and guide:
        # CF1, the founder's decision of 9 December 2026: while Krusgraph for Fabric is published per tenant on request,
        # the assistant is the way in after the consent; Fabric is the next step, said plainly, with the admin tutorial
        from .marketplace import FABRIC_ADMIN_TUTORIAL, _ways
        from .start_guide import SAMPLE_PHRASE, START_PHRASE
        title, kicker, h1 = "Admin consent granted — {{PRODUCT}}", "Admin consent", "Admin consent granted for your organisation."
        back = (f'<p id="guide-back"><strong>Step 1 of your getting-started list is marked done.</strong> '
                f'<a href="{to}">Back to the list</a>.</p>' if marked else
                f'<p id="guide-back">Step 1 could not be marked just now: mark it on <a href="{to}#step-1">your '
                f'getting-started list</a> (<strong>Already approved? Mark this step done</strong>).</p>')
        w = _ways()
        where = ("in Claude or GitHub Copilot in VS Code" if w["registration"] else f"in Claude ({CLAUDE_PATH})")
        start = e(START_PHRASE)
        body = f"""<p class="lede">Nothing more to do here: your colleagues can now sign in to {p}.</p>
{back}
<h2 class="h3" id="next">Next step: connect your AI assistant, then check your own tables</h2>
<p>Add <code>{e(w["address"])}</code> {where} and sign in with your Microsoft work account. Then type
<code>{start}</code>: it leads you through the workspace, the source, the map of keys and links, and the check against
your rows. Or try it on the sample data first: type <code>{e(SAMPLE_PHRASE)}</code>.</p>
<div class="ctas"><a class="btn primary" href="{w["assistant"]}">Connect your AI assistant</a><button type="button" class="btn secondary" data-copy-text="{start}">Copy the words</button></div>
<p id="fabric-next"><strong>Then, in Microsoft Fabric:</strong> {p} for Fabric is in public preview and is published to an
organisation's tenant on request; once it is published to yours, choose <strong>+ New item</strong>, then
<strong>{p}</strong>. <a href="{FABRIC_ADMIN_TUTORIAL}">For administrators: turn on {p} for your organisation</a>.</p>
<p class="muted">Each person signs in with their own account, and every call runs with that person’s own Fabric permissions; {p} reaches nothing they cannot already reach. The permissions and how to revoke them (Enterprise applications in Entra) are on <a href="/it">the page for your IT department</a>.</p>
{tenant_line}"""
        pose = "celebrate"
    elif granted:
        title, kicker, h1 = "Admin consent granted — {{PRODUCT}}", "Admin consent", f"Admin consent granted for your organisation."
        q = e(FIRST_QUESTION)
        claude_add = (f"<p>Add {p} to Claude: <strong>{CLAUDE_PATH}</strong>, paste "
                      f"<code>{e(v['CLAUDE_URL'])}</code>, {CLAUDE_STEP}. {e(CLAUDE_WHY)} Then paste this question in a new chat; it only reads:</p>"
                      if _registration_on() else
                      f"<p>Add {p} to Claude (step 3 of the set-up guide) and sign in with your Microsoft work account. Then paste this question in a new chat; it only reads:</p>")
        body = f"""<p class="lede">Nothing more to do: your colleagues can now connect.</p>
<h2 class="h3" id="next">Next step: connect, then ask a first question</h2>
{claude_add}
<blockquote class="consent-question"><p>{q}</p></blockquote>
<div class="ctas"><a class="btn primary" href="/start#step-3">{CONNECT_LABEL}</a><button type="button" class="btn secondary" data-copy-text="{q}">Copy the question</button></div>
<p class="muted">Each person signs in with their own account, and every call runs with that person’s own Fabric permissions; {p} reaches nothing they cannot already reach. No AI client? <a href="/ways">Three ways in</a> has the others, one of them in the browser. The steps are on <a href="/start#step-3">the set-up page</a>; the permissions and how to revoke them (Enterprise applications in Entra) are on <a href="/it">the page for your IT department</a>.</p>
{tenant_line}"""
        pose = "celebrate"
    elif code or desc or get("admin_consent"):
        title, kicker, h1 = "Admin consent not granted — {{PRODUCT}}", "Admin consent", "Admin consent was not granted."
        why = {"access_denied": "The person who opened the link declined, or is not an administrator who may consent to applications for the organisation.",
               "invalid_client": f"Microsoft Entra did not recognise the {p} app in this tenant.",
               "invalid_request": "Microsoft Entra could not use the request as sent.",
               "consent_required": "Microsoft Entra did not record the consent; nothing was approved.",
               "interaction_required": "Microsoft Entra needs the administrator to sign in again, or with another account."}.get(code, "")
        from .marketplace import CONSENT_ROLES as roles
        # CF1: try again where the link came from: the getting-started list's step 1, else /start's consent link
        retry = (f'<a class="btn primary" href="{to}#step-1">Try again from your list</a>' if guide else
                 f'<a class="btn primary" href="{e(consent_link())}">Try again</a>')
        body = (f'<p class="lede">Microsoft Entra answered <code>{e(code) or "an error"}</code>.</p>'
                + (f"<p>{e(desc)}</p>" if desc else "") + (f"<p>{why}</p>" if why else "") + f"""
<p>Nothing was approved, so {p} is not yet listed under Enterprise applications in your tenant.</p>
<h2 class="h3">Next step</h2>
<ol>
<li>An administrator of your Microsoft Entra tenant ({roles}) opens the consent link again and signs in with the administrator account: <strong>Try again</strong> below.</li>
<li>Not an administrator? Send <a href="/it">the page for your IT department</a> to one: it lists each permission {p} asks for and why, what is stored, and how to revoke the approval.</li>
<li>If it fails again, <a href="/support">get help</a> with the code above; nothing about this attempt is kept on our side.</li>
</ol>
{tenant_line}
<div class="ctas">{retry}<a class="btn secondary" href="/it">For your IT department</a><a class="btn ghost" href="/start#step-1">The set-up guide</a></div>""")
        pose = "aside"
    else:
        title, kicker, h1 = "Admin consent — {{PRODUCT}}", "Admin consent", "Nothing to show yet."
        body = f"""<p class="lede">This is where Microsoft Entra sends an administrator after the admin consent for {p}. Opened directly, there is nothing to report.</p>
<p>The consent link, what it approves and the rest of the set-up are on <a href="/start#step-1">the set-up page</a>.</p>
<div class="ctas"><a class="btn primary" href="/start">{CONNECT_LABEL}</a><a class="btn ghost" href="/it">For your IT department</a></div>"""
        pose = "look"
    section = f"""<section class="wrap hero"><div class="hero-grid"><div>
<span class="kicker">{kicker}</span><h1>{h1}</h1>
{body}
</div><div class="hero-figure" aria-hidden="true"><span data-mascot="onto" data-pose="{pose}" data-label=""></span></div></div></section>"""
    return _shell(title, "What happened after the admin consent for {{PRODUCT}} in Microsoft Entra, and the next step.", section,
                  page="consent", nav="", noindex=True, chat=True)


def not_found_html(path: str) -> str:
    body = f"""<section class="wrap hero"><div class="hero-grid"><div>
<span class="kicker">404</span><h1>Nothing connects here.</h1>
<p class="lede">There is no page at <code>{html.escape(path[:120])}</code>.</p>
<div class="ctas"><a class="btn primary" href="/">Start page</a><a class="btn secondary" href="/check?example=sample#check-map">See the example’s map</a><a class="btn ghost" href="/docs">Docs</a></div>
</div><div class="hero-figure" aria-hidden="true"><span data-mascot="onto" data-pose="aside" data-label=""></span></div></div></section>"""
    return _shell("Page not found — {{PRODUCT}}", "There is no page at this address.", body, page="notfound", nav="", noindex=True, chat=True)


def privacy_html() -> str:
    body = f'<article class="wrap prose">{_md_to_html(privacy_md())}</article>'
    return _shell("Privacy policy — {{PRODUCT}}", PRIVACY_DESC, body, page="privacy", nav="", path="/privacy", chat=True)


# n205: /trust, the security and data page for a buyer's security, privacy and procurement team, written from
# docs/TRUST-PACK.md (n199) for the public: what passes through, what is stored, region, sub-processors, delegated
# permissions, how to revoke, the status table and the questionnaire answers. Linked from the footer ("Security and
# data"), /pricing and /choose; /trust.md is its Markdown twin. tests/test_n205_trust.py keeps claim words off it.
TRUST_DESC = ("What passes through {{PRODUCT}} and what is stored (no table contents), where it runs, sub-processors, "
              "delegated permissions, how to revoke access, what is and is not in place, and answers to a security questionnaire.")


def trust_md() -> str:
    return _fill(_conditional(_read("TRUST.md"), _vars()), escape=False)


def trust_html() -> str:
    body = f'<article class="wrap prose">{_md_to_html(trust_md())}</article>'
    return _shell("Security and data — {{PRODUCT}}", TRUST_DESC, body, page="trust", nav="", path="/trust", chat=True)


# n211: /security, the vulnerability disclosure policy that /.well-known/security.txt names as its Policy (RFC 9116);
# /security.md is its Markdown twin. Same address as discovery.SECURITY_CONTACT (tests/test_n211_security_pack.py).
SECURITY_POLICY_DESC = ("How to report a security problem in {{PRODUCT}}: the address, what is in scope, the testing rules "
                        "and what to expect from a one-person maintainer.")


def security_policy_md() -> str:
    return _fill(_read("SECURITY-POLICY.md"), escape=False)


def security_policy_html() -> str:
    body = f'<article class="wrap prose">{_md_to_html(security_policy_md())}</article>'
    return _shell("Vulnerability disclosure policy — {{PRODUCT}}", SECURITY_POLICY_DESC, body, page="security", nav="",
                  path="/security", chat=True)


# n195: the vendor attestation of the Fabric workload Krusgraph.Modeler, Section III of Microsoft's template
# (learn.microsoft.com/fabric/extensibility-toolkit/publishing-vendor-attestation-template), which Microsoft asks to be
# hosted on the publisher's site; Product.json's productDetail.supportLink.certification.url points here in the
# Krusgraph.Modeler package (workload/scripts/build_package.py). Not linked from the home page or the navigation, and
# out of the sitemap. While the paragraph that starts with DRAFT_MARKER is in the text the page is noindex; the founder
# removes it when the document is final (docs/WORKLOAD-PUBLISH.md).
ATTESTATION_PATH = "/workload/attestation"
ATTESTATION_DRAFT_MARKER = "**Draft.**"


def attestation_md() -> str:
    return _read("WORKLOAD-ATTESTATION.md")


def attestation_is_draft() -> bool:
    return ATTESTATION_DRAFT_MARKER in attestation_md()


def attestation_html() -> str:
    draft = attestation_is_draft()
    body = f'<article class="wrap prose">{_md_to_html(attestation_md())}</article>'
    return _shell("Vendor attestation: Krusgraph.Modeler — {{PRODUCT}}",
                  ("Draft. " if draft else "") + "Kruse Consulting AB's vendor attestation for the Microsoft Fabric workload "
                  "Krusgraph.Modeler: data handling, permissions, hosting, support, and what is not done yet.",
                  body, page="attestation", nav="", noindex=draft, path=ATTESTATION_PATH)


def _rules_table() -> str:
    """The K/R rules as a Markdown table, straight from infer.RULES so the docs never drift from the engine."""
    from .infer import RULES
    rows = ["| Rule | Applies to | Means |", "| --- | --- | --- |"]
    for code, text in RULES.items():
        if code == "confirmed":
            continue
        rows.append(f"| {code} | {'keys' if code.startswith('K') else 'relationships'} | {text.replace('|', '/')} |")
    return "\n".join(rows)


def _glossary_rules() -> str:
    """GLOSS1: the glossary's rule table, one line per rule from infer.RULES (fabric_backend/glossary.py)."""
    from . import glossary
    return glossary.rules_table()


def _with_toc(rendered: str) -> str:
    """A small 'on this page' list built from the h2 ids, each with its h3 sections under it, placed after the first
    paragraph."""
    heads = re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', rendered)
    if sum(1 for n, _i, _t in heads if n == "2") < 3:
        return rendered
    groups: list[tuple[str, str, list[str]]] = []
    for n, i, t in heads:
        link = f'<a href="#{i}">{re.sub(r"<[^>]+>", "", t)}</a>'
        if n == "2" or not groups:
            groups.append((i, link, []))
        else:
            groups[-1][2].append(f"<li>{link}</li>")
    toc = ('<nav class="toc" aria-label="On this page"><ul>'
           + "".join(f'<li>{link}' + (f'<ul>{"".join(sub)}</ul>' if sub else "") + "</li>" for _i, link, sub in groups)
           + "</ul></nav>")
    return rendered.replace("</p>", "</p>" + toc, 1)


# n86a: /docs in sub-pages with a menu. DOCS.md stays the only source: the pages are cut out of docs_md() when they are
# rendered, so every line of it is on exactly one page and /docs.md is the same text as before. The intro and "Why" are
# /docs itself (the overview); each other "##" section is a group page (its heading and the lines before its first "###")
# and each "###" a page under it. The menu labels of the groups are below; the rest of the menu is the headings.
# SYSDOC1: "Systems", one table of the source systems Krusgraph has a pack, card, master or format for, at /docs/systems
DOCS_GROUPS = ["Overview", "Why", "Get started", "Connect an AI tool", "Tutorials", "How it works", "Check", "Build", "Choose what to build", "Systems", "Krusgraph for Fabric",
               "Hosting and permissions", "Tool reference", "Support", "Troubleshooting", "Answers"]
# MF1: "Why Krusgraph", the founder's short manifesto, is the first part after the overview, at /docs/why. A group without
# an entry here is at /docs/<slug of its label>. DS1: the six menu groups (Why, Get started, How it works, Check, Build, Run
# and reference) keep the addresses their pages had, so links already sent keep working (/docs/build-from-a-plan/...).
DOCS_PATHS = {"Why": "/docs/why", "Connect an AI tool": "/docs/connect", "How it works": "/docs/concepts", "Check": "/docs/explore-and-check",
              "Build": "/docs/build-from-a-plan", "Tool reference": "/docs/reference",
              "Choose what to build": "/docs/items"}      # ITEMS1: one page per item Krusgraph builds or drafts
# DS1: a page with an address of its own instead of <group>/<slug> (W8's eight points keep /docs/why-krusgraph)
DOCS_PAGE_PATHS = {"why-choose-krusgraph": "/docs/why-krusgraph",
                   "krusgraph-in-brief": "/docs/facts",            # AI1: the facts page (answer_pages.py) has a short address
                   # IR1: the item is called "Krusgraph" now; its page keeps the address it had as "Krusgraph Model"
                   # (the workload package's Product.json links to it)
                   "what-the-krusgraph-item-does": "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does",
                   # TT1: the tutorials have short addresses that stay when a title is reworded (the Workload Hub's
                   # Get started card can point at /docs/tutorials)
                   "for-administrators-turn-on-krusgraph-for-your-organisation": "/docs/tutorials/turn-on-krusgraph",
                   "your-first-krusgraph-item-from-a-lakehouse-to-a-checked-map": "/docs/tutorials/first-item",
                   "dry-run-then-create-a-semantic-model-and-a-report": "/docs/tutorials/dry-run-then-create",
                   # ANALYS1: short addresses that stay when a title is reworded
                   "forecast-the-coming-weeks": "/docs/tutorials/forecast-the-coming-weeks",
                   "group-your-customers": "/docs/tutorials/group-your-customers",
                   # DSO1: a short address that stays when the title is reworded
                   "who-pays-late-and-who-do-we-call-first": "/docs/tutorials/who-pays-late",
                   # VALUE2: short addresses that stay when a title is reworded
                   "do-our-suppliers-deliver-when-they-say": "/docs/tutorials/do-suppliers-deliver-on-time",
                   "what-lies-still-in-the-warehouse": "/docs/tutorials/what-lies-still",
                   "did-we-pay-an-invoice-twice": "/docs/tutorials/invoice-paid-twice",
                   # SR1: a short address that stays when the title is reworded
                   "sap-business-rules-where-they-live-and-what-krusgraph-checks": "/docs/concepts/sap-business-rules",
                   # SAPMIG1: a short address that stays when the title is reworded
                   "from-sap-ecc-to-sap-s-4hana-what-happens-to-your-reports": "/docs/concepts/sap-ecc-to-s4hana",
                   # MATH1: a short address that stays when the title is reworded
                   "the-mathematics-behind-the-rules-and-checks": "/docs/concepts/mathematics",
                   # CASE1: a short address that stays when the title is reworded
                   "a-worked-example-from-seven-tables-to-a-checked-plan": "/docs/concepts/worked-example",
                   # CASE2: the SAP counterpart, a short address that stays when the title is reworded
                   "a-worked-example-on-sap-tables-from-seventeen-tables-to-a-checked-plan": "/docs/concepts/sap-worked-example",
                   # WHATSNEW1: the weekly log beside the monthly "What's new", a short address; each week is a #### on it
                   "what-s-new-week-by-week": "/docs/whats-new",
                   # DOCS3: three question pages, short addresses that stay when a title is reworded
                   "when-does-a-many-to-many-relationship-need-a-bridge-table": "/docs/answers/bridge-table-many-to-many",
                   "why-does-a-merge-give-duplicate-rows": "/docs/answers/merge-gives-duplicates",
                   "why-is-the-total-not-the-sum-of-the-rows": "/docs/answers/total-is-not-the-sum-of-the-rows",
                   # MEET1: found on the error's own words; a short address that stays when the title is reworded
                   "what-does-can-t-determine-relationships-between-the-fields-mean": "/docs/answers/cant-determine-relationships",
                   # MIRRORDOC1: a short address that stays when the title is reworded
                   "tables-mirrored-from-snowflake-or-azure-databricks": "/docs/concepts/mirrored-snowflake-databricks",
                   # NBDOC1: a short address that stays when the title is reworded
                   "use-krusgraph-in-your-own-notebook": "/docs/get-started/your-own-notebook",
                   # SKILLS1: the plugin's jobs for report builders, a short address
                   "work-with-krusgraph-in-claude": "/docs/get-started/work-in-claude",
                   # FAQ2: the questions asked before a first try, a short address
                   "frequently-asked-questions": "/docs/faq",
                   # AGT1: one page per AI tool under /docs/connect, short addresses that stay when a title is reworded
                   **{"connect-krusgraph-to-" + slug: "/docs/connect/" + short for slug, short in (
                       ("chatgpt-and-codex", "chatgpt"), ("cursor", "cursor"), ("github-copilot", "github-copilot"),
                       ("grok", "grok"), ("le-chat", "le-chat"), ("qwen-code", "qwen-code"), ("lovable", "lovable"))}}
# DS1: a menu group made of several "##" sections; the others are one section each, under their own label
DOCS_PARTS = {"Run and reference": ["Krusgraph for Fabric", "Hosting and permissions", "Tool reference", "Support", "Troubleshooting"]}
# n188: "Which Krusgraph should I use?" opens the docs menu; DS1: as the first entry of "Get started"
DOCS_FIRST = ("/choose", "Which Krusgraph should I use?")
DOCS_GROUP_LINKS = {"Get started": [DOCS_FIRST, ("/ways", "Three ways in, one subscription")]}   # WAYS1
# DS1: old /docs#anchors whose heading was renamed or became a part of another page (the rest follow the headings)
DOCS_ANCHOR_ALIASES = {"concepts": "/docs/concepts", "explore-and-check": "/docs/explore-and-check",
                       "build-from-a-plan": "/docs/build-from-a-plan", "where-krusgraph-is-heading": "/docs/why/vision",
                       "how-it-works": "/docs/concepts/the-short-version",   # the page "How it works" is "The short version"
                       "what-the-krusgraph-model-item-does": "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does"}   # IR1
# DS1: a group page that lists no "Pages in this part" under its text (the menu has them)
DOCS_NO_CHILD_LIST = {"/docs/why", "/docs/systems"}                          # SYSPAGE1: the tables on it link every page


def docs_redirects() -> dict[str, str]:
    """DS1: docs addresses that moved, old → new (answered with 301). Every address the docs had before DS1 still answers."""
    product = _slug(_vars()["PRODUCT"])
    return {"/docs/concepts/how-it-works": "/docs/concepts/the-short-version",
            "/docs/concepts/vision": "/docs/why/vision",
            "/docs/concepts/where-krusgraph-is-heading": "/docs/why/vision#where-krusgraph-is-heading",
            "/docs/explore-and-check/how-relationships-are-inferred": "/docs/concepts/how-relationships-are-inferred",
            f"/docs/explore-and-check/how-{product}-uses-graph-theory": f"/docs/concepts/how-{product}-uses-graph-theory",
            "/docs/explore-and-check/sources": "/docs/concepts/sources",
            "/docs/explore-and-check/sap-on-fabric": "/docs/concepts/sap-on-fabric",
            "/docs/krusgraph-for-fabric/troubleshooting": "/docs/troubleshooting",
            "/docs/hosting-and-permissions/support": "/docs/support",
            "/docs/hosting-and-permissions/architecture": "/docs/concepts/architecture"}           # ARCHUP1: moved up
DOCS_MORE = [("/getting-started", "Getting started for a pilot"), ("/start", "The set-up guide"), ("/it", "For your IT department"), ("/lovable", "Use with Lovable")]


def _md_plain(s: str) -> str:
    return re.sub(r"[`*]", "", s).strip()


@lru_cache(maxsize=1024)
def _heading_ids(md: str) -> tuple[str, ...]:
    """The ids of the h2 and h3 headings of one docs page, in order. TESTSPEED1: docs_pages() is called for every docs
    request (twice for a page) and rendered each of its pages to HTML only to read these ids, which made up most of a
    request. An id is _slug() of the heading's own line, so it depends on the page's Markdown alone; the answer is kept
    per text (about 120 pages for each set of settings) and docs_pages() returns the same lists as before."""
    return tuple(re.findall(r'<h[23] id="([^"]+)">', _md_to_html(md)))


def docs_pages() -> list[dict]:
    """The docs as pages in reading order: path, title, group, group path, depth (0 overview, 1 group, 2 page), md."""
    from . import system_pages
    md = docs_md()
    own = {system_pages.GROUP: {_slug(name): path for name, path in system_pages.paths().items()}}   # SYSPAGE1
    chunks: list[list[str]] = [[]]
    kinds: list[str] = ["intro"]
    fence = False
    for ln in md.splitlines(keepends=True):
        if ln.startswith("```"):
            fence = not fence
        if not fence and (ln.startswith("## ") or ln.startswith("### ")):
            chunks.append([]); kinds.append(ln[:3].strip())
        chunks[-1].append(ln)
    pages: list[dict] = []
    gi, why = 0, False
    for kind, lines in zip(kinds, chunks):
        text = "".join(lines)
        head = _md_plain(lines[0].lstrip("#")) if lines else ""
        if kind == "intro":
            pages.append(dict(path="/docs", title=DOCS_GROUPS[0], group=DOCS_GROUPS[0], gpath="/docs", depth=0, md=text)); gi = 1
        elif kind == "##" and len(pages) == 1 and not why:
            pages[0]["md"] += text; why = True                      # "Why ..." belongs to the overview
        elif kind == "##":
            label = DOCS_GROUPS[gi]; gi += 1
            gpath = DOCS_PATHS.get(label, "/docs/" + _slug(label))
            pages.append(dict(path=gpath, title=head, group=label, gpath=gpath, depth=1, md=text))
        else:
            parent = next(x for x in reversed(pages) if x["depth"] <= 1)
            if parent["depth"] == 0:
                raise ValueError("a ### before the first group in DOCS.md")
            slug = _slug(lines[0][4:])
            pages.append(dict(path=own.get(parent["group"], DOCS_PAGE_PATHS).get(slug, parent["gpath"] + "/" + slug), title=head, group=parent["group"],
                              gpath=parent["gpath"], depth=2, md=text))
    if gi != len(DOCS_GROUPS):
        raise ValueError(f"DOCS.md has {gi} groups, the menu {len(DOCS_GROUPS)}")
    paths = [x["path"] for x in pages]
    if len(paths) != len(set(paths)):
        raise ValueError("two docs pages with the same address")
    for x in pages:
        x["ids"] = list(_heading_ids(x["md"]))
    return pages


def connect_tool_pages() -> list[tuple[str, str]]:
    """CG2: the per-tool pages under /docs/connect as (path, title), in the docs' order, read from docs_pages() so the
    connect guide (connect_guide.py) and /start link exactly the pages the docs serve. Empty while client registration
    is off: DOCS.md shows only the group's overview then."""
    return [(x["path"], x["title"]) for x in docs_pages()
            if x["group"] == "Connect an AI tool" and x["depth"] == 2 and x["path"].startswith(DOCS_PATHS["Connect an AI tool"] + "/")]


def docs_anchors(pages: list[dict] | None = None) -> dict[str, str]:
    """Old /docs#anchor → the page that has that heading now (built from the headings, never by hand). MF1: an id the
    overview itself has stays there (/docs#why-krusgraph is the overview's own "Why", not the page /docs/why)."""
    pages = pages or docs_pages()
    own = set(pages[0]["ids"])
    where = {i: x["path"] for x in pages if x["depth"] for i in x["ids"] if i not in own}
    paths = {x["path"] for x in pages}
    where.update({i: to for i, to in DOCS_ANCHOR_ALIASES.items() if to in paths and i not in own})   # an alias is chosen by hand
    return where


def _system_items(kids: list[dict], current: str) -> str:
    """SYSPAGE1: the pages under "Systems", by kind of system: each kind is a <details>, open when the page shown is
    in it, so 40 systems take a line per kind."""
    from . import system_pages
    kind = system_pages.menu()
    cur = lambda path: ' aria-current="page"' if path == current else ""
    out = []
    for label in dict.fromkeys(kind[y["path"]][0] for y in kids):
        mine = [y for y in kids if kind[y["path"]][0] == label]
        items = "".join(f'<li><a href="{y["path"]}"{cur(y["path"])}>{html.escape(kind[y["path"]][1])}</a></li>' for y in mine)
        opened = " open" if any(y["path"] == current for y in mine) else ""
        out.append(f'<li><details class="docs-kind"{opened}><summary>{html.escape(label)} <span class="docs-kind-n">'
                   f'{len(mine)}</span></summary><ul>{items}</ul></details></li>')
    return "".join(out)


def _docs_tree(pages: list[dict], current: str) -> str:
    from . import system_pages
    cur = lambda path: ' aria-current="page"' if path == current else ""
    part_of = {g: part for part, gs in DOCS_PARTS.items() for g in gs}
    out: list[str] = []
    open_part = None
    for x in pages:
        if x["depth"] <= 1:
            kids = [y for y in pages if y["depth"] == 2 and y["gpath"] == x["path"]]
            links = "".join(f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in DOCS_GROUP_LINKS.get(x["group"], []))
            sub = links + (_system_items(kids, current) if x["group"] == system_pages.GROUP else "".join(
                f'<li><a href="{y["path"]}"{cur(y["path"])}>{html.escape(y["title"])}</a></li>' for y in kids))
            part = part_of.get(x["group"])
            if part != open_part:
                if open_part:
                    out.append("</ul></li>")
                if part:
                    out.append(f'<li class="docs-part"><span class="docs-part-h">{html.escape(part)}</span><ul>')
                open_part = part
            out.append(f'<li><a class="docs-group" href="{x["path"]}"{cur(x["path"])}>{html.escape(x["group"])}</a>'
                       + (f"<ul>{sub}</ul>" if sub else "") + "</li>")
    if open_part:
        out.append("</ul></li>")
    more = "".join(f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in DOCS_MORE)
    return f'<ul class="docs-tree">{"".join(out)}</ul><ul class="docs-tree docs-more">{more}</ul>'


# DOC-CJ (3 December 2026): the sketch of the route on "Copilot Studio, Joule and Krusgraph" (SAP and Joule, Joule
# and Microsoft 365 Copilot, A2A, a Copilot Studio agent, the Krusgraph MCP server, Fabric; each hop with its status). Two
# checked-in SVGs served from /static, landscape and, on a narrow screen, portrait (no product logo in them, and no
# product name in the file name: tests/test_n183_site.py); the same content in words is the
# Markdown between the figure markers, which the page's .md twin keeps.
CJ_SKETCH = "cj-route.svg"
CJ_SKETCH_PORTRAIT = "cj-route-portrait.svg"
CJ_SKETCH_ALT = ("The route: SAP Joule and Microsoft 365 Copilot talk to each other (available, "
                 "Microsoft Learn); agents built in Copilot Studio are not routed through that integration; Joule and "
                 "Copilot Studio agents over A2A are being tested with selected customers; a Copilot "
                 "Studio agent connects to the Krusgraph MCP server, the bridge (supported by Copilot Studio), "
                 "which works in Microsoft Fabric with the user's own permissions. What Joule reads "
                 "in SAP is SAP's description.")


def _cj_figure(fid: str, label: str, src: str, size: tuple, portrait: str, psize: tuple, alt: str, inner: str,
               caption: str = "") -> str:
    cap = f'<p class="muted" style="margin:0 0 6px">{html.escape(caption)}</p>\n' if caption else ""
    return (f'<figure class="hs-figure" id="{fid}">\n<div class="hs-scroll" tabindex="0" role="group" '
            f'aria-label="{html.escape(label, quote=True)}">\n<picture><source media="(max-width: 640px)" '
            f'srcset="/static/{portrait}" width="{psize[0]}" height="{psize[1]}"><img src="/static/{src}" width="{size[0]}" '
            f'height="{size[1]}" alt="{html.escape(alt, quote=True)}" loading="lazy" decoding="async" '
            f'style="display:block;width:100%;height:auto"></picture></div>\n<figcaption class="hs-cap">{cap}<details>'
            f'<summary>The sketch in words</summary>\n{inner}\n</details></figcaption>\n</figure>')


def cj_architecture_html(inner: str) -> str:
    return _cj_figure("cj-architecture", "The route, as a sketch", CJ_SKETCH, (1600, 960), CJ_SKETCH_PORTRAIT, (900, 1500),
                      CJ_SKETCH_ALT, inner)


# DOC-CJ, the second sketch (3 December 2026): one request, end to end, at the level the facts support. Drawn by
# scratchpad make_request.py in cj-route.svg's look; the six steps in words are the Markdown between the markers.
CJ_REQUEST = "cj-request.svg"
CJ_REQUEST_PORTRAIT = "cj-request-portrait.svg"
CJ_REQUEST_CAPTION = ("One request, end to end: who signs in where, what Krusgraph does in Fabric, and what each "
                      "step rests on.")
CJ_REQUEST_ALT = ("One request, end to end. 1: the user asks in SAP Joule or Microsoft 365 Copilot. 2: the request reaches "
                  "an agent built in Copilot Studio; the gap on this route. 3: the agent calls the Krusgraph MCP "
                  "server over Streamable transport, with OAuth 2.0 and the user's own sign-in; supported by Copilot "
                  "Studio. 4: Krusgraph reads the tables in Microsoft Fabric with that "
                  "user's own permissions: plan, check against the rows, dry run. 5: only after the user says yes, it "
                  "creates the items approved; nothing is deleted. 6: the answer goes back the same way.")


def cj_request_html(inner: str) -> str:
    return _cj_figure("cj-request", "One request, end to end, as a sketch", CJ_REQUEST, (1600, 1080), CJ_REQUEST_PORTRAIT,
                      (620, 1418), CJ_REQUEST_ALT, inner, CJ_REQUEST_CAPTION)


# DOC-CJ, the third sketch (3 December 2026): who signs in and what each layer controls, every line sourced (Learn, the
# trust pack, these docs). Drawn by scratchpad make_security.py in cj-route.svg's look.
CJ_LAYERS = "cj-layers.svg"
CJ_LAYERS_PORTRAIT = "cj-layers-portrait.svg"
CJ_LAYERS_CAPTION = "Who signs in, and what each layer controls. The table under the sketch gives the source of each line."
CJ_LAYERS_ALT = ("Who signs in, and what each layer controls, in nine layers: your Microsoft Entra sign-in (your Entra "
                 "admin); Copilot Studio's MCP connection, OAuth 2.0 so each user signs in (the agent's author); Power "
                 "Platform data policies (your Power Platform admin); Krusgraph acts as the user with delegated "
                 "permissions only (Krusgraph's code); Fabric workspace roles and item permissions (the workspace "
                 "owner); consent for creating (your Entra admin); dry run, then the user's yes, and the MCP tools never "
                 "delete (the user); columns that look like personal data masked in sample rows (Krusgraph's rules); "
                 "what the Krusgraph server keeps: Azure Sweden Central, tokens, no table contents (the Krusgraph operator).")


def cj_layers_html(inner: str) -> str:
    return _cj_figure("cj-layers", "Who signs in, and what each layer controls, as a sketch", CJ_LAYERS, (1600, 1018),
                      CJ_LAYERS_PORTRAIT, (620, 1888), CJ_LAYERS_ALT, inner, CJ_LAYERS_CAPTION)


# DOC-CJ (the founder, 3 December 2026): the film "Copilot Studio, Joule and Krusgraph" under the page's opening, made
# by round JC2/JC3 and approved by the founder. The BPS film pattern: preload="none", poster, captions offered. The file
# names carry no product name (tests/test_n183_site.py).
CJ_FILM_MP4 = "/static/media/krusgraph-cj-route.mp4"
CJ_FILM_POSTER = "/static/media/krusgraph-cj-route-poster.webp"
CJ_FILM_VTT = "/static/media/krusgraph-cj-route.en.vtt"
CJ_FILM_LABEL = "Copilot Studio, Joule and Krusgraph: a film with drawn screens, AI-generated voice"
CJ_FILM_NOTE = ("The screens are drawn illustrations, not screenshots. Made with AI. Synthetic data. Krusgraph is "
                "independent and not affiliated with Microsoft or SAP.")


def cj_film_html() -> str:
    """The film on "Copilot Studio, Joule and Krusgraph": native controls, preload="none", playsinline, poster, captions."""
    return ('<figure class="so-film" id="cj-film">\n'
            '  <div class="so-film-frame">\n'
            f'    <video controls preload="none" playsinline width="1920" height="1080" poster="{CJ_FILM_POSTER}"\n'
            f'      aria-label="{CJ_FILM_LABEL}">\n'
            f'      <source src="{CJ_FILM_MP4}" type="video/mp4">\n'
            f'      <track kind="captions" srclang="en" label="English" src="{CJ_FILM_VTT}">\n'
            f'      <p>Your browser cannot play this film. <a href="{CJ_FILM_MP4}">Download it as MP4</a>.</p>\n'
            '    </video>\n  </div>\n'
            f'  <figcaption class="muted tiny so-film-note">{CJ_FILM_NOTE}</figcaption>\n'
            '</figure>')


# DOC-BPS6 (the founder, 3 December 2026): how Business Process Solutions and Krusgraph fit, left to right, on "Business
# Process Solutions and Krusgraph" under "How they could fit together". Microsoft's part only as Learn states it, the
# status in cj-request.svg's line styles. Drawn by scratchpad make_bps_flow.py; the names carry no product name (n183).
BPS_FLOW = "bps-flow.svg"
BPS_FLOW_PORTRAIT = "bps-flow-portrait.svg"
BPS_FLOW_CAPTION = ("From SAP to what Krusgraph builds: Microsoft's part as Microsoft Learn describes it, and Krusgraph's "
                    "part.")
BPS_FLOW_ALT = ("From SAP to what Krusgraph builds, left to right. 1: SAP systems, the source. 2: Business Process "
                "Solutions in Fabric, Microsoft's, as Microsoft Learn describes it: extraction and transformation into "
                "bronze, silver and gold layers in OneLake; data models, and for its standard areas semantic models and "
                "Power BI reports. 3: the tables it lands in Fabric. 4: Krusgraph reads those tables with the user's own "
                "permissions, proposes keys and links by rule, counts them on the rows, shows a dry run and creates only "
                "after a yes; the SAP pack is tested on synthetic "
                "SAP-shaped data. 5: what Krusgraph builds, for what you add beyond the standard areas. For its standard "
                "areas, start with what it ships.")


def bps_flow_html(inner: str) -> str:
    return _cj_figure("bps-flow", "From SAP to what Krusgraph builds, as a sketch", BPS_FLOW, (1600, 954),
                      BPS_FLOW_PORTRAIT, (620, 1832), BPS_FLOW_ALT, inner, BPS_FLOW_CAPTION)


# DOC-MON (the founder, 3 December 2026): the docs page "Monitor ERP and Krusgraph", a left-to-right flow from Monitor ERP
# through a route into the customer's Fabric to the items Krusgraph builds, each step's state as docs/NORDIC-PACK.md and
# docs/CONNECT-DESIGN.md give it. Drawn by scratchpad make_erp_flow.py in bps-flow.svg's look; no product name in the
# file names (tests/test_n183_site.py).
ERP_FLOW = "erp-flow.svg"
ERP_FLOW_PORTRAIT = "erp-flow-portrait.svg"
ERP_FLOW_CAPTION = ("From Monitor ERP to Fabric items: which route into Fabric is designed and which is built, and what "
                    "Krusgraph does on the landed tables.")
ERP_FLOW_ALT = ("From Monitor ERP to Fabric items, left to right. 1: Monitor ERP, the source, by Monitor ERP System AB. 2: a "
                "route into your Fabric with Fabric's own tools: the API through a notebook, designed, not built; the "
                "database through a Copy job and a gateway, designed, not built; or file exports loaded by a notebook, "
                "built. 3: the landed tables, in a lakehouse in your tenant, on your capacity. 4: "
                "Krusgraph maps the tables, proposes keys and links by rule, counts them on your rows, shows a dry run "
                "and creates only after your yes; there is no Monitor pack. "
                "5: the Fabric items you approve.")


def erp_flow_html(inner: str) -> str:
    return _cj_figure("erp-flow", "From Monitor ERP to Fabric items, as a sketch", ERP_FLOW, (1600, 1008),
                      ERP_FLOW_PORTRAIT, (620, 1901), ERP_FLOW_ALT, inner, ERP_FLOW_CAPTION)


# DOC-MK3 (the founder, 3 December 2026): "Before the model and after it" on "Measure Killer and Krusgraph", the gap
# Krusgraph fills and what the two tools give together, every statement from that page's text. Drawn by scratchpad
# make_mk_flow.py in erp-flow.svg's look; no product name in the file names (tests/test_n183_site.py).
MK_FLOW = "build-audit-flow.svg"
MK_FLOW_PORTRAIT = "build-audit-flow-portrait.svg"
MK_FLOW_CAPTION = ("Before the model and after it: the gap Krusgraph fills, what Measure Killer adds, and what the two "
                   "give together.")
MK_FLOW_ALT = ("Before the model and after it, left to right. 1: your Fabric tables, the source. 2: Krusgraph, before the "
               "model: it proposes keys and links by rule, counts them on your rows, flags totals that would count twice "
               "and shows a dry run. 3: the semantic model and a first Power BI report, built after your yes; created live "
               "in Fabric on synthetic data. 4: your reports grow. 5: Measure Killer by Brunner BI, after the model: it "
               "marks which measures and columns are used. The gap Krusgraph "
               "fills is the step from tables to a model. Together: a model that starts from checked keys and links and "
               "stays lean as reports grow. The two tools do not exchange anything today.")


def mk_flow_html(inner: str) -> str:
    return _cj_figure("build-audit-flow", "Before the model and after it, as a sketch", MK_FLOW, (1600, 1170),
                      MK_FLOW_PORTRAIT, (620, 2112), MK_FLOW_ALT, inner, MK_FLOW_CAPTION)


# DOC-UC (the founder, 4 December 2026): the docs page "Business value", laid out as Microsoft's Architecture Center
# lays out a reference architecture. Two sketches drawn by scratchpad make_value_flow.py and make_flora.py in
# erp-flow.svg's look; each item's status from tool_status.py on 4 December 2026; no product name in the file names.
VALUE_FLOW = "value-flow.svg"
VALUE_FLOW_PORTRAIT = "value-flow-portrait.svg"
VALUE_FLOW_CAPTION = ("From a business question to a number you can defend: the gap Krusgraph fills, and whose part each "
                      "step is.")
VALUE_FLOW_ALT = ("From a business question to a number you can defend, left to right. 1: your tables, landed in Fabric. "
                  "2: Krusgraph's checked plan, keys and links counted on your rows and accepted by a person. 3: one "
                  "model of the business from that plan: a semantic model and an ontology, created live on synthetic "
                  "data, and a data agent, experimental. 4: where people ask: Power BI, Microsoft 365 Copilot, Copilot "
                  "Studio agents and Joule through them. 5: the question from the CFO, CIO "
                  "or CEO. Krusgraph does not decide what a KPI means.")
FABRIC_ITEMS = "fabric-items.svg"
FABRIC_ITEMS_PORTRAIT = "fabric-items-portrait.svg"
FABRIC_ITEMS_CAPTION = ("What Krusgraph builds in Fabric from one plan, each item's status, and the three gaps it fills.")
FABRIC_ITEMS_ALT = ("What Krusgraph builds in Fabric, and the gaps it fills. 1: the tables land through tools that are "
                    "not Krusgraph. 2: Krusgraph's one checked plan. 3: from the plan, clean data, meaning and use: "
                    "silver notebook, gold views, pipeline, drift monitor, semantic model, ontology, Power BI report and "
                    "API for GraphQL created live on synthetic data; T-SQL views, catalog entries and the data agent "
                    "experimental; the App a preview in Krusgraph for Fabric only. 4: where it is used. Gaps: A, how the "
                    "tables relate, checked on the rows; B, one plan for every item; C, a record of every decision.")


NEEDS = "needs-hourglass.svg"
NEEDS_PORTRAIT = "needs-hourglass-portrait.svg"
NEEDS_CAPTION = ("Start from what the business needs: many needs on top, a thin layer of Krusgraph and OneLake, many "
                 "systems below, each need with its status.")
NEEDS_ALT = ("Start from what the business needs, as an hourglass: ten business needs on top, each with its status; in the "
             "middle a thin data layer, Krusgraph working directly on OneLake: it reads your tables where they are and writes back what you approve; below, the source systems, landed with "
             "Fabric's own tools. The needs and their statuses are listed in words under the sketch.")


def needs_html(inner: str) -> str:
    return _cj_figure("needs-hourglass", "Start from what the business needs, as a sketch", NEEDS, (1600, 960),
                      NEEDS_PORTRAIT, (620, 1803), NEEDS_ALT, inner, NEEDS_CAPTION)


BUSINESS_FLOW = "business-flow.svg"
BUSINESS_FLOW_PORTRAIT = "business-flow-portrait.svg"
BUSINESS_FLOW_CAPTION = ("The business flow: need, requirement, check, decision, build, answers and watch, in three lanes: "
                         "the business, Krusgraph on OneLake and Microsoft Fabric.")
BUSINESS_FLOW_ALT = ("From a business need to an answer you can defend, as a swimlane: the business asks and decides, Krusgraph "
                     "checks the data on OneLake, Microsoft Fabric holds what is built. The seven steps are listed in words "
                     "under the sketch.")


def business_flow_html(inner: str) -> str:
    return _cj_figure("business-flow", "The business flow, as a sketch", BUSINESS_FLOW, (1600, 1409),
                      BUSINESS_FLOW_PORTRAIT, (620, 1994), BUSINESS_FLOW_ALT, inner, BUSINESS_FLOW_CAPTION)


ASSISTANT_FLOW = "assistant-business-flow.svg"
ASSISTANT_FLOW_PORTRAIT = "assistant-business-flow-portrait.svg"
ASSISTANT_FLOW_CAPTION = ("Two routes from one question: live questions go to SAP through Joule; analysis runs on SAP data in "
                          "OneLake, checked by Krusgraph. A planned piece: Joule names the process and the schemas.")
ASSISTANT_FLOW_ALT = ("Two routes from one question, asked in Microsoft 365 Copilot, Teams or SAP Joule. Route one, live in SAP: "
                      "a Joule agent, A2A or SAP's MCP gateway, the live SAP system; SAP's and Microsoft's route. Route two, "
                      "analysis in OneLake: a data agent or Power BI, a semantic model and ontology, Krusgraph's checked plan, "
                      "SAP data in OneLake. A dashed planned arrow from SAP to OneLake. The routes are listed in words under the sketch.")


def assistant_flow_html(inner: str) -> str:
    return _cj_figure("assistant-business-flow", "Two routes from one question, as a sketch", ASSISTANT_FLOW,
                      (1600, 998), ASSISTANT_FLOW_PORTRAIT, (620, 2219), ASSISTANT_FLOW_ALT, inner, ASSISTANT_FLOW_CAPTION)


BPS_BIZ = "bps-business-flow.svg"
BPS_BIZ_PORTRAIT = "bps-business-flow-portrait.svg"
BPS_BIZ_CAPTION = ("The business flow with Business Process Solutions: standard SAP content first, then what is outside it, "
                   "checked by Krusgraph before anything is built next to it.")
BPS_BIZ_ALT = ("Standard SAP content, and everything around it, as a swimlane with four lanes: the business, Business Process "
               "Solutions, Krusgraph on OneLake and Microsoft Fabric. The seven steps are listed in words under the sketch.")
MK_BIZ = "mk-business-flow.svg"
MK_BIZ_PORTRAIT = "mk-business-flow-portrait.svg"
MK_BIZ_CAPTION = ("The business flow with Measure Killer: Krusgraph before the model, Measure Killer after it, and the "
                  "record of each decision kept for later.")
MK_BIZ_ALT = ("A model that adds up, and stays lean, as a swimlane with four lanes: the business, Krusgraph on OneLake, "
              "Microsoft Fabric and Measure Killer. The seven steps are listed in words under the sketch.")


def bps_biz_html(inner: str) -> str:
    return _cj_figure("bps-business-flow", "The business flow with Business Process Solutions, as a sketch", BPS_BIZ,
                      (1600, 1566), BPS_BIZ_PORTRAIT, (620, 1938), BPS_BIZ_ALT, inner, BPS_BIZ_CAPTION)


def mk_biz_html(inner: str) -> str:
    return _cj_figure("mk-business-flow", "The business flow with Measure Killer, as a sketch", MK_BIZ,
                      (1600, 1706), MK_BIZ_PORTRAIT, (620, 1999), MK_BIZ_ALT, inner, MK_BIZ_CAPTION)



# DOC-BF (the founder, 4 December 2026): the docs page "Business first", three swimlane sketches made with the same engine
# as the business flow: above and under the Fabric hood, who owns what, and a decision traced down to the rows.
BF_HOOD, BF_HOOD_PORTRAIT = "business-first-hood.svg", "business-first-hood-portrait.svg"
BF_OWNERS, BF_OWNERS_PORTRAIT = "business-first-owners.svg", "business-first-owners-portrait.svg"
BF_TRACE, BF_TRACE_PORTRAIT = "business-first-trace.svg", "business-first-trace-portrait.svg"


def bf_hood_html(inner: str) -> str:
    return _cj_figure("business-first-hood", "Above and under the Fabric hood, as a sketch", BF_HOOD, (1600, 1284),
                      BF_HOOD_PORTRAIT, (620, 1962),
                      "Above the hood, the business asks, says yes and decides; under the Fabric hood, Krusgraph finds the "
                      "tables, links and counts them and names the traps; Microsoft Fabric holds what is built. The seven "
                      "steps are listed in words under the sketch.", inner,
                      "Above the hood: the business need. Under it: the Fabric work, done by rules and shown as counts.")


def bf_owners_html(inner: str) -> str:
    return _cj_figure("business-first-owners", "Who owns what, as a sketch", BF_OWNERS, (1600, 1652),
                      BF_OWNERS_PORTRAIT, (620, 1980),
                      "Who owns what, as a swimlane with four lanes: the business owner, the platform owner, Krusgraph and "
                      "Microsoft Fabric. The seven steps are listed in words under the sketch.", inner,
                      "The platform owner sets things up once; the business owner owns the meaning and the decisions, and "
                      "looks after the data; Krusgraph does the mechanics.")


def bf_trace_html(inner: str) -> str:
    return _cj_figure("business-first-trace", "A decision you can trace, as a sketch", BF_TRACE, (1600, 1281),
                      BF_TRACE_PORTRAIT, (620, 1942),
                      "A decision traced from the board table down to the rows: the decision, the number, the meaning, the "
                      "model, the links with their rules and counts, the yes, and the rows. The seven steps are listed in "
                      "words under the sketch.", inner,
                      "A validated decision is one you can follow back: each step keeps what the one before it stands on.")


# DOC-BF, at the founder's request: the same three stories as calm infographics for readers who are not technical, with
# our own line icons and no Microsoft icon. Added next to the detailed sketches, not instead of them.
def _bf_simple(fid: str, label: str, size: tuple, psize: tuple, alt: str, caption: str):
    def fig(inner: str) -> str:
        return _cj_figure(fid, label, f"{fid}.svg", size, f"{fid}-portrait.svg", psize, alt, inner, caption)
    return fig


bf_simple_hood_html = _bf_simple(
    "business-first-simple-hood", "You ask, say yes and decide, as a sketch", (1600, 814), (620, 1263),
    "What you do: ask, say yes, decide. Done for you under the Fabric hood: before your yes, find the tables, check every "
    "link and catch the traps; after your yes, build and check. The steps are listed in words under the sketch.",
    "You ask, say yes and decide. The rest is done for you, by fixed rules and shown as counts.")
bf_simple_owners_html = _bf_simple(
    "business-first-simple-owners", "Who does what, as a sketch", (1600, 706), (620, 1396),
    "Three columns: you, the business owner; your IT, once; Krusgraph. The lists are in words under the sketch.",
    "Set up once. Then you ask, decide and look after it. The work in between is done for you.")
bf_simple_trace_html = _bf_simple(
    "business-first-simple-trace", "Every number can be followed back, as a sketch", (1600, 575), (620, 1302),
    "Seven steps from the decision to your data: the decision, the number, the meaning, the model, the checked links, "
    "the yes and your data. The steps are listed in words under the sketch.",
    "Start at any decision and you reach the rows it stands on.")


# DOC-BF (the founder: "a mascot, if there is room on the page"): the three helpers at the top of "Business first", drawn
# by mascots.js from data-mascot placeholders, each with the one line that says what it does. Their roles are KINDS's.
BF_HELPERS = (("onto", "point", "Onto", "finds and maps the tables."),
              ("thinker", "think", "Thinker", "counts every key and link on your rows."),
              ("builder", "working", "Builder", "builds, always after your yes."))


def bf_helpers_html(inner: str) -> str:
    items = "".join(f'<li><span data-mascot="{k}" data-pose="{pose}" data-label=""></span><span><strong>{name}</strong> '
                    f'{html.escape(text)}</span></li>' for k, pose, name, text in BF_HELPERS)
    return (f'<figure class="bf-helpers" id="business-first-helpers" aria-label="The three helpers">\n<ul>{items}</ul>\n'
            f'<figcaption class="muted">The work under the hood is theirs. The question, the yes and the decision are yours.'
            f'</figcaption>\n</figure>')

def value_flow_html(inner: str) -> str:
    return _cj_figure("value-flow", "From a business question to a number you can defend, as a sketch", VALUE_FLOW,
                      (1600, 1200), VALUE_FLOW_PORTRAIT, (620, 2173), VALUE_FLOW_ALT, inner, VALUE_FLOW_CAPTION)


def fabric_items_html(inner: str) -> str:
    return _cj_figure("fabric-items", "What Krusgraph builds in Fabric, as a sketch", FABRIC_ITEMS, (1600, 855),
                      FABRIC_ITEMS_PORTRAIT, (620, 2026), FABRIC_ITEMS_ALT, inner, FABRIC_ITEMS_CAPTION)


# DOC-ID (the founder, 4 December 2026): the docs page "Intent-driven design", from a KPI request to what the end
# user needs, each step's state from docs/REQUIREMENTS-TO-FABRIC.md and docs/CONNECT-DESIGN.md. Drawn by scratchpad
# make_intent_flow.py in value-flow.svg's look.
INTENT_FLOW = "intent-flow.svg"
INTENT_FLOW_PORTRAIT = "intent-flow-portrait.svg"
INTENT_FLOW_CAPTION = ("Intent-driven design: from a KPI request in plain words to what the end user needs, each step's "
                       "state, and what is not built.")
INTENT_FLOW_ALT = ("Intent-driven design, left to right. 1: a KPI request in plain words. 2: Krusgraph matches it to data "
                   "by rules: answerable, with a trap, missing data or unclear; built for SAP order-to-cash and tested on "
                   "synthetic data. 3: what is missing is brought in with Fabric's own tools; naming it is built, setting "
                   "up the route is designed, not built. 4: plan, check and build after your yes, the data agent's "
                   "example queries tagged with the request id; created live on synthetic data, the data agent experimental. 5: the answer in "
                   "Microsoft 365 Copilot.")


def intent_flow_html(inner: str) -> str:
    return _cj_figure("intent-flow", "Intent-driven design, as a sketch", INTENT_FLOW, (1600, 1230),
                      INTENT_FLOW_PORTRAIT, (620, 2267), INTENT_FLOW_ALT, inner, INTENT_FLOW_CAPTION)


# SITEIMG1 (24 December 2026): five docs sketches drawn as SVG, each with a portrait version for a narrow screen: the
# worked example's tables and links, its two steps and a person's part, its doubled total, what MCP is, and how the
# hosted service runs. The alt text and the size are read from the file (its aria-label and viewBox), so the page and
# the picture cannot say different things; tests/test_siteimg1_figures.py recomputes every number in the worked
# example's three from fabric_backend/seed.py. No statement about tokens is drawn in the architecture sketch.
SITEIMG1 = {"worked-example-tables": ("The shop sample's tables, keys and relationships, as a sketch",
                                      "The seven tables, each key with the id of its rule, and an arrow from each "
                                      "referring column to the key it points at."),
            "worked-example-names-then-rows": ("Names first, then rows, as a sketch",
                                               "The plan is proposed from the names, each key and link is counted against "
                                               "the rows, and a person decides what the counts cannot."),
            "worked-example-doubled-total": ("The total that would double, as a sketch",
                                             "The same column summed at two levels, the two bars drawn to scale."),
            "mcp-call": ("What MCP is, as a sketch",
                         "An AI client calls named tools on a server; each call runs with your own sign-in. "
                         "The Fabric item icons are Microsoft's, shown unchanged beside each item's name."),
            "hosted-architecture": ("How Krusgraph runs, as a sketch",
                                    "Where you ask, what is hosted where, who signs in, and what a tool call leaves behind. "
                                    "The Fabric item icons are Microsoft's, shown unchanged beside each item's name.")}
_SITEIMG1_READ: dict[str, tuple] = {}


def _siteimg1_file(name: str) -> tuple:
    """(alt, (width, height)) of a SITEIMG1 sketch, from the checked-in file's own aria-label and viewBox."""
    if name not in _SITEIMG1_READ:
        head = (STATIC_DIR / name).read_text(encoding="utf-8").split(">", 1)[0]
        w, h = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', head).groups()
        _SITEIMG1_READ[name] = (html.unescape(re.search(r'aria-label="([^"]*)"', head).group(1)), (round(float(w)), round(float(h))))
    return _SITEIMG1_READ[name]


def siteimg1_figures() -> dict:
    def one(fid: str):
        label, caption = SITEIMG1[fid]
        alt, size = _siteimg1_file(f"{fid}.svg")
        _alt, psize = _siteimg1_file(f"{fid}-portrait.svg")
        return lambda inner: _cj_figure(fid, label, f"{fid}.svg", size, f"{fid}-portrait.svg", psize, alt, inner, caption)
    return {fid: one(fid) for fid in SITEIMG1}


def docs_page_html(path: str) -> str:
    pages = docs_pages()
    idx = next(i for i, x in enumerate(pages) if x["path"] == path)
    pg = pages[idx]
    where = docs_anchors(pages)
    from . import concepts
    figs = concepts.figures()
    figs["mon-film"] = lambda _rendered: mon_film_html()                     # DOC-MON2: the Monitor ERP film
    figs["mk-film"] = lambda _rendered: mk_film_html()                       # DOC-MK2: the Measure Killer film
    figs.update({f"migration-film-{s}": (lambda _rendered, s=s: mig_film_html(s)) for s in MIG_FILM})   # MIGDOCS1
    figs["bps-offer"] = lambda rendered: bps_offer_html(rendered)           # DOC-BPS5: the BPS offer in its own box
    figs["overview-film"] = lambda _rendered: film_html(heading=False)        # n157: the overview film at the top of /docs
    figs["sap-film"] = lambda _rendered: sap_film_docs_html()                # W7: the SAP film of /sap on "SAP on Fabric"
    figs["bps-explained-film"] = lambda _rendered: bps_film_html()            # DOC-BPS3: film A on the BPS page
    figs["bps-flow"] = bps_flow_html                                         # DOC-BPS6: BPS and Krusgraph, left to right
    figs["build-audit-flow"] = mk_flow_html                                  # DOC-MK3: before the model and after it
    figs["bps-business-flow"] = bps_biz_html                                 # DOC-BIZ2: the business flow with BPS
    figs["mk-business-flow"] = mk_biz_html                                   # DOC-BIZ2: the business flow with Measure Killer
    figs["business-first-helpers"] = bf_helpers_html                         # DOC-BF: the three mascots at the top
    figs["business-first-simple-hood"] = bf_simple_hood_html                 # DOC-BF: the same, for readers who are not technical
    figs["business-first-simple-owners"] = bf_simple_owners_html
    figs["business-first-simple-trace"] = bf_simple_trace_html
    figs["business-first-hood"] = bf_hood_html                               # DOC-BF: above and under the Fabric hood
    figs["business-first-owners"] = bf_owners_html                           # DOC-BF: who owns what
    figs["business-first-trace"] = bf_trace_html                             # DOC-BF: a decision traced to the rows
    figs["business-flow"] = business_flow_html                               # DOC-BIZ: need to answer, in swimlanes
    figs["needs-hourglass"] = needs_html                                     # DOC-NEEDS: the needs, a thin layer, the systems
    figs["value-flow"] = value_flow_html                                     # DOC-UC: business value
    figs["fabric-items"] = fabric_items_html                                 # DOC-UC: what Krusgraph builds
    figs["intent-flow"] = intent_flow_html                                   # DOC-ID: intent-driven design
    figs["erp-flow"] = erp_flow_html                                         # DOC-MON: Monitor ERP to Fabric items
    figs["shared-ontology-film"] = lambda _rendered: shared_film_html()      # ON3: the film on "Shared ontology"
    figs["shared-gold"] = lambda _rendered: shared_gold_figure_html()        # ON3: the shared gold, as a figure
    figs["why-film"] = lambda _rendered: why_film_html()                      # MF1: nothing until the film exists
    figs["golden-record-film"] = lambda _rendered: golden_film_html()         # GR2: on "Match records across systems"
    figs["vision-films"] = lambda _rendered: vision_films_html()              # VS1: the four vision films on "Vision"
    figs.update(docs_film_figures())                                         # DW1: the 17 docs explainer films
    figs.update(guide_film_figures())                                        # DV1: the tutorials and the Fabric films
    figs["videos-app-film"] = lambda _rendered: app_film_html()              # APFILM1: the app film, first on "Videos"
    figs.update(why_figures())                                               # MF1, DS1: the manifesto's sections
    from . import claims
    figs["what-you-can-build"] = lambda _rendered: claims.section_html()     # n194: n190's grid, moved from the home page
    from . import offering
    figs.update(offering.figures())                                          # n177: the workload's permissions and screenshots
    from . import heading_sketch
    figs.update(heading_sketch.figures())                                    # DOCV1/DOCV2: the sketches on "Where Krusgraph is heading"
    from . import tree_figure
    figs.update(tree_figure.figures())                                       # SR1: "Krusgraph as a tree"
    from . import meet_figure
    figs.update(meet_figure.figures())                                       # MEET1: two tables that only meet in a third
    figs["assistant-business-flow"] = assistant_flow_html                    # DOC-CJBIZ: the business flow through an assistant
    figs["cj-architecture"] = cj_architecture_html                           # DOC-CJ: the route, as a sketch
    figs.update(siteimg1_figures())                                          # SITEIMG1: the worked example, MCP, how it runs
    figs["cj-request"] = cj_request_html                                     # DOC-CJ: one request, end to end
    figs["cj-layers"] = cj_layers_html                                       # DOC-CJ: who signs in, each layer
    figs["cj-film"] = lambda _rendered: cj_film_html()                       # DOC-CJ: the film under the opening
    from . import system_pages
    figs["system-flow"] = system_pages.flow_html                             # SYSPAGE1: from the system to the Fabric items
    figs["replay"] = lambda _rendered: replay_html()                         # YT1: the home page's former replay
    body = _md_to_html(pg["md"], figs)
    # links between the parts of the old page go to the page that has the heading now
    body = re.sub(r'href="#([^"]+)"', lambda m: f'href="{where[m.group(1)]}#{m.group(1)}"' if where.get(m.group(1), path) != path
                  else m.group(0), body)
    if pg["depth"]:                                                         # the page's own heading is its h1
        body = re.sub(r'^<h([23]) id="([^"]+)">(.*?)</h\1>', r'<h1 id="\2">\3</h1>', body, count=1)
    if pg["depth"] == 2 or path == system_pages.BASE:                      # DOCV2: a #### under that h1 is its h2
        body = re.sub(r"<(/?)h4\b", r"<\1h2", body)
        body = re.sub(r"<(/?)h5\b", r"<\1h3", body)
    if path == system_pages.BASE:
        body = system_pages.table_html(body)                                # SYSPAGE1: the tables' own column widths
    from . import heading_order
    body = heading_order.film_heading_levels(body)                          # HEAD2: a film under the h1 has an h2, not an h3
    body = _tool_logo(path, body)                                           # AGT1: a tool's logo beside its page's heading
    own = [(i, t) for _n, i, t in re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body)]
    otp = ("" if not own else '<aside class="docs-otp"><nav aria-label="On this page"><p class="docs-otp-h">On this page</p><ul>'
           + "".join(f'<li><a href="#{i}">{re.sub(r"<[^>]+>", "", t)}</a></li>' for i, t in own) + "</ul></nav></aside>")
    from . import signup                                                   # SU1: the trial signup form, only with the switch on
    body = signup.inject_docs(path, body)                                   # after "On this page" is read, so it is not listed
    tree = _docs_tree(pages, path)
    crumbs = ['<li><a href="/docs">Docs</a></li>']
    if pg["depth"] == 2:
        crumbs.append(f'<li><a href="{pg["gpath"]}">{html.escape(pg["group"])}</a></li>')
    if pg["depth"]:
        crumbs.append(f'<li aria-current="page">{html.escape(pg["title"])}</li>')
    kids = ""
    if pg["depth"] == 0:
        kids = f'<nav class="docs-children" aria-label="All docs pages">{tree}</nav>'
    elif pg["depth"] == 1 and path not in DOCS_NO_CHILD_LIST:
        items = [(h, t) for h, t in DOCS_GROUP_LINKS.get(pg["group"], [])] + [
            (y["path"], y["title"]) for y in pages if y["depth"] == 2 and y["gpath"] == path]
        kids = ("" if not items else '<nav class="docs-children" aria-label="Pages in this part"><ul>' + "".join(
            f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in items) + "</ul></nav>")
    pager = []
    if idx > 0:
        pager.append(f'<a class="docs-prev" href="{pages[idx-1]["path"]}" rel="prev"><span class="muted tiny">Previous</span> {html.escape(pages[idx-1]["title"])}</a>')
    if idx + 1 < len(pages):
        pager.append(f'<a class="docs-next" href="{pages[idx+1]["path"]}" rel="next"><span class="muted tiny">Next</span> {html.escape(pages[idx+1]["title"])}</a>')
    anchors = ""
    if pg["depth"] == 0:                                                    # read by /static/docs.js, never run as script
        data = json.dumps(where).replace("<", "\\u003c")
        anchors = f'<script type="application/json" id="docs-anchors">{data}</script>'
    main = f"""<div class="wrap docs-layout">
<details class="docs-menu-m"><summary>Docs menu</summary><nav aria-label="Docs">{tree}</nav></details>
<nav class="docs-menu" aria-label="Docs">{tree}</nav>
<article class="prose docs">
<nav class="crumbs" aria-label="Breadcrumb"><ol>{"".join(crumbs)}</ol></nav>
{body}
{kids}
<nav class="docs-pager" aria-label="Previous and next">{"".join(pager)}</nav>
</article>
{otp}
</div>{anchors}"""
    title = "{{PRODUCT}} — docs" if not pg["depth"] else f'{pg["title"]} — {{{{PRODUCT}}}} docs'
    first = re.search(r"<p>(.*?)</p>", re.sub(r"<video\b.*?</video>", "", body, flags=re.S), flags=re.S)   # W7: not a film's fallback
    from . import answer_pages, page_meta
    # SEO1: the page's own first paragraph, cut at a sentence to fit a search result; before, a paragraph over 220
    # characters gave the generic description, the same line on 63 pages (page_meta has the rules)
    desc = DOCS_DESC if not (pg["depth"] and first) else page_meta.docs_description(
        pg["title"], html.unescape(re.sub(r"<[^>]+>", "", first.group(1))), DOCS_DESC,
        shared=page_meta.opening(pg["md"]) in page_meta.shared_openings(pages))
    if pg["group"] == answer_pages.GROUP and pg["depth"] == 2 and answer_pages.description(pg["md"]):
        desc = answer_pages.description(pg["md"])                          # DISC: the question page's short answer
    head = f'<script src="/static/docs.js?v={_vars()["ASSET_V"]}" defer></script>' if pg["depth"] == 0 else ""
    if pg["depth"]:                                                         # AI1: every docs page has its Markdown twin
        head += f'<link rel="alternate" type="text/markdown" href="{path}.md" title="Markdown version">'
    head += answer_pages.json_ld(pg, site_url(), _vars()["PRODUCT"])             # AI1: FAQPage and TechArticle on the Answers pages
    if 'class="math-display"' in body or 'class="katex"' in body:           # MATH1: the typeset formulas' styles, on their page only
        head += "".join(f'<link rel="stylesheet" href="{css}?v={_vars()["ASSET_V"]}">' for css in math_render.STYLESHEETS)
    # SEC: _shell's _fill escapes only {{VAR}} values; the page title and the description taken from the page's own text
    # are escaped here, so a quote in a first paragraph cannot end the content="…" attribute (tests/test_meta_escape.py)
    title = title if not pg["depth"] else f'{html.escape(pg["title"], quote=True)} — {{{{PRODUCT}}}} docs'
    return _shell(title, html.escape(desc, quote=True), main, page="docs", nav="docs", path=path, chat=True, head=head)


# AGT1 (21 December 2026, the founder's decision of that day): the tool's logo, small and nominative, beside the heading of its
# page under /docs/connect and nowhere else (not in the menu, the header or a hero, never with Krusgraph's mark). The files
# are Simple Icons 16.41.0 as published (static/tool-logos/LOGOS.md); a tool without one there has its name in text only.
TOOL_LOGOS = {"/docs/connect/cursor": ("cursor.svg", "Cursor"), "/docs/connect/github-copilot": ("githubcopilot.svg", "GitHub Copilot"),
              "/docs/connect/le-chat": ("mistralai.svg", "Mistral"), "/docs/connect/qwen-code": ("qwen.svg", "Qwen")}


def _tool_logo(path: str, body: str) -> str:
    if path not in TOOL_LOGOS:
        return body
    file, name = TOOL_LOGOS[path]
    img = (f'<img class="tool-logo" src="/static/tool-logos/{file}" alt="{html.escape(name, quote=True)} logo" width="32" '
           f'height="32" style="vertical-align:-4px;margin-right:12px;padding:5px;background:#fff;border-radius:8px">')
    return re.sub(r"(<h1 id=\"[^\"]+\">)", lambda m: m.group(1) + img, body, count=1)


def docs_page_md(path: str) -> str | None:
    """AI1: one docs page as Markdown (its <path>.md twin), cut from docs_md() like the HTML page: its own heading as the
    title, the figure markers left out, and where it is on the site. None when there is no such page."""
    pg = next((x for x in docs_pages() if x["path"] == path), None)
    if pg is None:
        return None
    md = re.sub(r"^<!--.*?-->[ \t]*\n?", "", pg["md"], flags=re.M)
    if pg["depth"]:
        md = re.sub(r"^#{2,3} ", "# ", md, count=1)
    return md.strip() + f"\n\nSource: {site_url()}{path} (part of the {_vars()['PRODUCT']} docs; all of them in one file: {site_url()}/llms-full.txt)\n"


def docs_html() -> str:
    return docs_page_html("/docs")


def lovable_html() -> str:
    html = _md_to_html(lovable_md()).replace(f'<a href="{DEMO_APP_URL}"{NEW_TAB}>See the live example →', f'<a class="btn primary" href="{DEMO_APP_URL}"{NEW_TAB}>See the live example →')
    body = f'<article class="wrap prose docs">{html}</article>'
    return _shell("Build a Lovable app on your Fabric tables — {{PRODUCT}}", LOVABLE_DESC, body, page="lovable", nav="docs", path="/lovable", chat=True)


# ------------------------------------------------------------------ n145: the blog -----------------------------------
# BLOG1: each post is a Markdown file in page_templates/blog/<slug>.md that starts with front matter between two "---"
# lines (title, date, description, image, image_alt, tags; one "key: value" per line, tags separated by commas). The
# body after it is served unchanged at <path>.md and rendered the way the docs are. A post is listed, routed, put in the
# sitemap, llms.txt and the feed by being in the folder; nothing names it twice. Its title, meta description, Open
# Graph and Twitter tags and JSON-LD (BlogPosting, plus FAQPage when the body has a "## FAQ") come from the file.
# Images are our own files under /static/blog/ (or another /static/ file of the site): the page policy is unchanged.

BLOG_AUTHOR = "Krusgraph"            # the founder's choice (22 Dec 2026): no person's name on the posts
BLOG_PUBLISHER = "Kruse Consulting AB"
BLOG_DIR = HERE / "page_templates" / "blog"
BLOG_DESC = "Articles on keys, grain and relationships between Microsoft Fabric tables."
BLOG_OWN_HOSTS = ("krusgraph.com",)
BLOG_FEED = "/blog/feed.xml"
BLOG_FIELDS = ("title", "date", "description", "image", "image_alt", "tags")
BLOG_REQUIRED = ("title", "date", "description")
_BLOG_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_BLOG_IMAGE = re.compile(r"^!\[([^\]]+)\]\((/static/[A-Za-z0-9/_.-]+\.(?:webp|png|svg))\)$")


def _blog_files() -> dict[str, str]:
    """slug -> the file's text, from the package folder (or the installed package's resources)."""
    if BLOG_DIR.is_dir():
        return {p.stem: p.read_text(encoding="utf-8") for p in sorted(BLOG_DIR.glob("*.md"))}
    folder = resources.files("fabric_backend").joinpath("page_templates", "blog")
    return {p.name[:-3]: p.read_text(encoding="utf-8") for p in folder.iterdir() if p.name.endswith(".md")}


def blog_split(text: str) -> tuple[dict, str]:
    """(front matter, body). The front matter is the lines between a first line "---" and the next "---"; the body is
    everything after that second line, byte for byte."""
    if not text.startswith("---\n"):
        raise ValueError("a blog post starts with front matter between two '---' lines")
    end = text.index("\n---\n", 3)
    meta: dict = {}
    for ln in text[4:end].splitlines():
        if not ln.strip():
            continue
        key, sep, value = ln.partition(":")
        key, value = key.strip(), value.strip()
        if not sep or key not in BLOG_FIELDS:
            raise ValueError(f"unknown front matter line: {ln!r}")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":     # a quoted value (a title with a colon)
            value = value[1:-1]
        meta[key] = value
    meta["tags"] = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    return meta, text[end + 5:]


def _blog_meta(slug: str, text: str) -> dict:
    meta, _ = blog_split(text)
    missing = [k for k in BLOG_REQUIRED if not meta.get(k)]
    if missing or not _BLOG_SLUG.fullmatch(slug) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta["date"]):
        raise ValueError(f"blog post {slug}: missing {missing} or a bad slug or date")
    if bool(meta.get("image")) != bool(meta.get("image_alt")):
        raise ValueError(f"blog post {slug}: an image needs its image_alt, and image_alt its image")
    return dict(meta, slug=slug, image=meta.get("image", ""), image_alt=meta.get("image_alt", ""))


def _load_blog_posts() -> list[dict]:
    """Every post, newest first (then by slug)."""
    posts = [_blog_meta(slug, text) for slug, text in _blog_files().items()]
    return sorted(posts, key=lambda x: (x["date"], x["slug"]), reverse=True)


BLOG_POSTS = _load_blog_posts()


def _long_date(iso: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')[m - 1]} {y}"


def _md_inline_plain(s: str) -> str:
    """Markdown inline text as plain text: links become their text, code and emphasis marks go."""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return re.sub(r"\s+", " ", s.replace("**", "").replace("`", "")).strip()


def blog_md(slug: str) -> str:
    """The post's body as written, without the front matter (what <path>.md serves and llms-full.txt holds)."""
    return blog_split(_blog_files()[slug])[1]


def blog_post(slug: str) -> dict:
    meta = next(x for x in BLOG_POSTS if x["slug"] == slug)
    md = blog_md(slug)
    faq, q, fence, in_faq = [], None, False, False
    for ln in md.splitlines():
        if ln.startswith("```"):
            fence = not fence
        if fence:
            continue
        if ln.startswith("## "):
            in_faq = ln.strip() == "## FAQ"; q = None; continue
        if in_faq and ln.startswith("### "):
            q = {"q": _md_inline_plain(ln[4:]), "a": []}; faq.append(q); continue
        if q is not None and ln.strip():
            q["a"].append(ln.strip())
    faq = [{"q": x["q"], "a": _md_inline_plain(" ".join(x["a"]))} for x in faq]
    return dict(meta, path="/blog/" + slug, md=md, faq=faq, author=BLOG_AUTHOR, publisher=BLOG_PUBLISHER,
                date_text=_long_date(meta["date"]))


def _blog_image_url(src: str) -> str:
    return site_url() + src


def _og_image(post: dict) -> tuple[str, str] | None:
    """A raster header image is the post's Open Graph image; an SVG one is not (social sites do not show SVG)."""
    if post["image"] and post["image"].endswith((".webp", ".png")):
        return _blog_image_url(post["image"]), post["image_alt"]
    return None


def blog_json_ld(post: dict) -> str:
    url = site_url() + post["path"]
    art = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": post["title"],
           "description": post["description"], "datePublished": post["date"], "dateModified": post["date"],
           "inLanguage": "en", "url": url, "mainEntityOfPage": url,
           "author": {"@type": "Organization", "name": post["author"], "url": site_url() + "/"},
           "publisher": {"@type": "Organization", "name": post["publisher"], "url": site_url() + "/"}}
    if post["tags"]:
        art["keywords"] = ", ".join(post["tags"])
    if post["image"]:
        art["image"] = _blog_image_url(post["image"])
    data = [art]
    if post["faq"]:
        data.append({"@context": "https://schema.org", "@type": "FAQPage", "url": url,
                     "mainEntity": [{"@type": "Question", "name": x["q"], "acceptedAnswer": {"@type": "Answer", "text": x["a"]}}
                                    for x in post["faq"]]})
    safe = lambda d: json.dumps(d, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return "".join('<script type="application/ld+json">' + safe(d) + "</script>" for d in data)


def _offsite_noopener(body: str) -> str:
    """Links to other sites get rel="noopener", as the header's and footer's GitHub links do."""
    from urllib.parse import urlsplit
    own = set(BLOG_OWN_HOSTS) | {_vars()["DOMAIN"].lower()}

    def fix(m):
        host = (urlsplit(html.unescape(m.group(1))).hostname or "").lower()
        return m.group(0) if host in own else f'<a href="{m.group(1)}" rel="noopener">'
    return re.sub(r'<a href="(https?://[^"]+)">', fix, body)


def _byline(post: dict) -> str:
    return f'<p class="blog-meta muted"><time datetime="{post["date"]}">{post["date_text"]}</time></p>'


def _blog_img(src: str, alt: str, eager: bool = False) -> str:
    size = _image_size(src)
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    lazy = "" if eager else ' loading="lazy"'
    return f'<img src="{html.escape(src)}" alt="{html.escape(alt)}"{dims}{lazy} decoding="async">'


def _image_size(src: str) -> tuple[int, int] | None:
    """The pixel size of a /static/ image, read from the file's header (WebP VP8/VP8L/VP8X, PNG, an SVG's viewBox)."""
    p = static_file(src[len("/static/"):]) if src.startswith("/static/") else None
    if p is None:
        return None
    b = p.read_bytes()[:4096]
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        kind = b[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
        if kind == b"VP8 ":
            return int.from_bytes(b[26:28], "little") & 0x3FFF, int.from_bytes(b[28:30], "little") & 0x3FFF
        if kind == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
    m = re.search(rb'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', b)
    return (round(float(m.group(1))), round(float(m.group(2)))) if m else None


def _blog_body_html(md: str) -> str:
    """The body rendered as the docs are; a line that is only ![alt](/static/...) becomes a figure with that alt text."""
    figures, lines = {}, []
    for ln in md.splitlines():
        m = _BLOG_IMAGE.match(ln.strip())
        if m:
            name = f"blog-image-{len(figures) + 1}"
            figures[name] = (lambda src, alt: lambda _r: f'<figure class="blog-figure">{_blog_img(src, alt)}</figure>')(m.group(2), m.group(1))
            lines += [f"<!-- figure:{name} -->", "<!-- /figure -->"]
        else:
            lines.append(ln)
    return _md_to_html("\n".join(lines), figures)


def blog_post_html(slug: str) -> str:
    post = blog_post(slug)
    body = _offsite_noopener(_blog_body_html(post["md"]))
    hero = (f'\n<figure class="blog-figure blog-hero">{_blog_img(post["image"], post["image_alt"], eager=True)}</figure>'
            if post["image"] else "")
    tags = ("".join(f'<li>{html.escape(t)}</li>' for t in post["tags"]))
    tags = f'\n<ul class="blog-tags" aria-label="Tags">{tags}</ul>' if tags else ""
    body = re.sub(r"^(<h1>.*?</h1>)", lambda m: m.group(1) + "\n" + _byline(post) + hero, body, count=1)
    main = f"""<article class="wrap prose docs blog">
<nav class="crumbs" aria-label="Breadcrumb"><ol><li><a href="/blog">Blog</a></li><li aria-current="page">{html.escape(post["title"])}</li></ol></nav>
{body}{tags}
<p class="blog-foot muted tiny"><a href="/blog">All articles</a> · <a href="{post["path"]}.md">This article as Markdown</a> · <a href="{BLOG_FEED}">Feed</a></p>
</article>"""
    md_link = f'<link rel="alternate" type="text/markdown" href="{post["path"]}.md" title="Markdown version">'
    tags_meta = "".join(f'<meta property="article:tag" content="{html.escape(t, quote=True)}">' for t in post["tags"])
    head = (md_link + _feed_link() + f'<meta property="article:published_time" content="{post["date"]}">' + tags_meta
            + blog_json_ld(post))
    return _shell(post["title"] + " — {{PRODUCT}} blog", post["description"], main, page="blog", nav="blog",
                  path=post["path"], head=head, og_type="article", chat=True, og_image=_og_image(post))


def _feed_link() -> str:
    return f'<link rel="alternate" type="application/atom+xml" href="{BLOG_FEED}" title="{html.escape(_vars()['PRODUCT'])} blog">'


def blog_index_html() -> str:
    items = []
    for meta in BLOG_POSTS:                                   # newest first
        post = blog_post(meta["slug"])
        thumb = f'<div class="blog-thumb">{_blog_img(post["image"], "")}</div>' if post["image"] else ""   # decorative
        items.append(f'<li class="blog-item{" has-thumb" if thumb else ""}">{thumb}<div><h2><a href="{post["path"]}">{html.escape(post["title"])}</a></h2>'
                     f'{_byline(post)}<p>{html.escape(post["description"])}</p></div></li>')
    main = f"""<article class="wrap prose docs blog">
<h1>Blog</h1>
<p class="lead">{html.escape(BLOG_DESC)}</p>
<ul class="blog-list">{"".join(items)}</ul>
<p class="blog-foot muted tiny"><a href="{BLOG_FEED}">Subscribe to the feed (Atom)</a></p>
</article>"""
    return _shell("Blog — {{PRODUCT}}", BLOG_DESC, main, page="blog", nav="blog", path="/blog", chat=True, head=_feed_link())


def blog_feed_xml() -> str:
    """An Atom feed of every post, newest first: title, address, date, summary and tags (RFC 4287)."""
    from xml.sax.saxutils import escape
    origin, product = site_url(), _vars()["PRODUCT"]
    updated = (BLOG_POSTS[0]["date"] if BLOG_POSTS else "2026-11-07") + "T00:00:00Z"
    entries = []
    for meta in BLOG_POSTS:
        post = blog_post(meta["slug"])
        url = origin + post["path"]
        cats = "".join(f'<category term="{escape(t, {chr(34): "&quot;"})}"/>' for t in post["tags"])
        entries.append(f"""  <entry>
    <title>{escape(post["title"])}</title>
    <link rel="alternate" type="text/html" href="{escape(url)}"/>
    <id>{escape(url)}</id>
    <published>{post["date"]}T00:00:00Z</published>
    <updated>{post["date"]}T00:00:00Z</updated>
    <author><name>{escape(post["author"])}</name></author>
    <summary>{escape(post["description"])}</summary>
    {cats}
  </entry>
""")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{escape(product)} blog</title>
  <subtitle>{escape(BLOG_DESC)}</subtitle>
  <link rel="self" type="application/atom+xml" href="{escape(origin + BLOG_FEED)}"/>
  <link rel="alternate" type="text/html" href="{escape(origin)}/blog"/>
  <id>{escape(origin)}/blog</id>
  <updated>{updated}</updated>
{"".join(entries)}</feed>
"""


def start_md() -> str:
    """The get-started page as Markdown, converted from the same template the HTML page uses."""
    v = _vars()
    from .start_guide import guide_html, org_steps_html
    body = (_read("start.html").replace("{{START_CONNECT}}", "")        # n149: the chooser's buttons need the page; the steps say the same
            .replace("{{ORG_STEPS}}", org_steps_html(markdown=True))      # ONB1: three steps for an organisation
            .replace("{{START_GUIDE}}", guide_html(markdown=True))        # CN1: the guide's steps, without the pictures and the film
            .replace("{{CHOOSE_SHORT_START}}", _offering().short_html("start"))   # n177
            .replace("{{TRY_IN_CLAUDE}}", f"<p>Try it in Claude: open <a href=\"{CLAUDE_NEW}\">a new chat</a> and ask: <em>“{TRY_QUESTION}”</em></p>"))
    return _html_to_md(_fill(_conditional(_access(body), v)), "https://" + v["DOMAIN"])


def access_vars(markdown: bool = False) -> dict[str, str]:
    """n146: the permissions, the tokens kept per client, the two data flows and the planning and checking sentences,
    from fabric_backend/access.py and server.py's limits: the same text on /start, /it, /privacy and llms.txt."""
    from . import access
    v = _vars()
    reg, where = _registration_on(), v["REGISTRATION_WHERE"]
    lim = {k: int(v[k]) for k in ("R5_SAMPLE", "R5_MAX_QUERIES", "VALIDATE_MAX_ITEMS")}
    if markdown:
        return {"ACCESS_SCOPES": access.table_md(), "ACCESS_TOKENS": access.tokens_md(reg, where),
                "ACCESS_FLOWS": access.flows_md(v["PRODUCT"], v["DOMAIN"]),
                "ACCESS_PLANNING": access.planning_sentence(**lim), "ACCESS_CHECKS": access.checks_sentence(**lim),
                # CONSENT1: the note for the administrator as a quote, one paragraph per line (docs, First-time errors)
                "ACCESS_ADMIN_NOTE": "\n>\n".join("> " + x for x in admin_note().splitlines() if x)}
    return {"ACCESS_SCOPES": access.table_html(), "ACCESS_TOKENS": access.tokens_html(reg, where),
            "ACCESS_FLOWS": access.flows_html(v["PRODUCT"], v["DOMAIN"]),
            "ACCESS_PLANNING": access.inline_html(access.planning_sentence(**lim)),
            "ACCESS_CHECKS": access.inline_html(access.checks_sentence(**lim))}


def _access(body: str, markdown: bool = False) -> str:
    """{{ACCESS_...}} → the generated tables and sentences (HTML, or Markdown for the Markdown pages)."""
    if "{{ACCESS_" not in body:
        return body
    av = access_vars(markdown)
    return re.sub(r"\{\{(ACCESS_\w+)\}\}", lambda m: av[m.group(1)], body)


def _html_to_md(src: str, origin: str) -> str:
    """Just enough HTML → Markdown for the site's own templates (headings, paragraphs, lists, links, code, tables)."""
    s = re.sub(r"<(svg|script|style|button)\b.*?</\1>", "", src, flags=re.S)
    s = re.sub(r'<span[^>]*data-mascot[^>]*></span>', "", s)
    s = re.sub(r'<span class="kicker">.*?</span>', "", s)
    s = re.sub(r"<summary>(.*?)</summary>", r"\n\n## \1\n\n", s, flags=re.S)
    s = re.sub(r"<pre[^>]*><code[^>]*>(.*?)</code></pre>", lambda m: "\n\n```\n" + m.group(1).strip() + "\n```\n\n", s, flags=re.S)
    s = re.sub(r"<h1[^>]*>(.*?)</h1>", r"\n\n# \1\n\n", s, flags=re.S)
    s = re.sub(r"<h2[^>]*>(.*?)</h2>", r"\n\n## \1\n\n", s, flags=re.S)
    s = re.sub(r"<h3[^>]*>(.*?)</h3>", r"\n\n### \1\n\n", s, flags=re.S)
    s = re.sub(r"<h4[^>]*>(.*?)</h4>", r"\n\n#### \1\n\n", s, flags=re.S)          # CN1: the guide's steps
    s = re.sub(r"<tr>(.*?)</tr>", lambda m: "| " + " | ".join(c.strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", m.group(1), flags=re.S)) + " |\n", s, flags=re.S)
    s = re.sub(r"(<thead>\s*)(\|.*?\|)\n", lambda m: m.group(2) + "\n" + "|" + " --- |" * m.group(2).count(" | ") + " --- |\n", s, flags=re.S)
    s = re.sub(r'<a href="(/[^"]*)"', lambda m: f'<a href="{origin}{m.group(1)}"', s)
    s = re.sub(r'<a href="([^"]+)"[^>]*>(.*?)</a>', r"[\2](\1)", s, flags=re.S)
    s = re.sub(r"</?(strong|b)>", "**", s)
    s = re.sub(r"</?em>", "*", s)
    s = re.sub(r"</?code>", "`", s)
    s = re.sub(r'<span class="step-n[^"]*"[^>]*>\d+</span>', "", s)
    s = re.sub(r"<li>", "\n- ", s)
    s = re.sub(r"<p[^>]*>", "\n\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n[ \t]+", "\n", s)
    s = re.sub(r"^-\s*$", "", s, flags=re.M)                                  # list items that only held a heading
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"\|\n\n(?=\|)", "|\n", s)                                        # table rows stay together
    return s.strip() + "\n"


JSON_LD_DESC = ("Suggests keys and relationships between Microsoft Fabric tables, explains each one with the rule behind it and "
                "checks them against the data, from Claude.")


def json_ld() -> str:
    """Structured data for the home page: the application and the company. Facts only; no ratings or numbers."""
    import json
    v = _vars()
    origin = site_url()
    data = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": v["PRODUCT"],
         "applicationCategory": "DeveloperApplication", "operatingSystem": "Web", "url": origin + "/",
         "description": _fill(JSON_LD_DESC, escape=False), "license": "https://opensource.org/licenses/MIT",
         "applicationSubCategory": "MCP server for Microsoft Fabric",                # AI1: what an assistant should call it
         "softwareHelp": {"@type": "CreativeWork", "url": origin + "/docs"}, "codeRepository": GITHUB,
         "sameAs": [GITHUB], "publisher": {"@type": "Organization", "name": "Kruse Consulting AB", "url": origin + "/"}},
        {"@context": "https://schema.org", "@type": "Organization", "name": "Kruse Consulting AB", "url": origin + "/",
         "email": v["CONTACT"], "sameAs": [GITHUB, LINKEDIN]},
        {"@context": "https://schema.org", "@type": "WebSite", "name": v["PRODUCT"], "url": origin + "/",
         "publisher": {"@type": "Organization", "name": "Kruse Consulting AB"}, "inLanguage": "en"},
    ]
    safe = lambda d: json.dumps(d, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")   # inert inside <script>
    return "".join('<script type="application/ld+json">' + safe(d) + "</script>" for d in data)

