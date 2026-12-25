"""Discovery documents for search engines and agents. All public, all derived from the same settings as the site.

    /robots.txt                     crawl rules + sitemap (search engines and AI crawlers allowed, private paths out)
    /<IndexNow key>.txt             the IndexNow key (SE1), public by design
    /llms-full.txt                  every Markdown page in one file
    /sitemap.xml                    the public pages (not /mascots)
    /llms.txt                       llmstxt.org summary with links to the Markdown versions of the pages
    /mcp/server-card                MCP Server Card (SEP-2127), application/mcp-server-card+json
    /.well-known/ai-catalog.json    AI Catalog pointing at the Server Card, application/ai-catalog+json

The Server Card describes identity and transport only; tools are listed at runtime by the protocol itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from .pages import BLOG_POSTS as _BLOG_POSTS, CLAUDE_PATH, GITHUB, _vars, site_url

HERE = Path(__file__).resolve().parent
SERVER_CARD_SCHEMA = "https://static.modelcontextprotocol.io/schemas/v1/server-card.schema.json"
SERVER_CARD_TYPE = "application/mcp-server-card+json"
AI_CATALOG_TYPE = "application/ai-catalog+json"
DESCRIPTION = "See how your tables connect: the rule behind every proposed link, and the counts from the check."   # ≤ 100 characters
# n39: the promise, the same on the home page, /docs, llms.txt and the README (tests/test_site.py keeps them in step)
USP = "See how your tables connect: the rule behind every proposed link, and the row counts once you run the check."   # n224: S1 section 4 #1 (a name rule is a reason, not proof)
# n188: three points (the founder, 9 November 2026); the SAP point has its own page, /sap, one line below them
USP_POINTS = (
    "Checked against your rows: every link shows its basis and the checks you run show their counts.",
    "Errors before anyone sees them: the total that doubles, keys that are not unique, references with no matching row.",
    "One checked plan, every starting point: in Fabric, from the plan you reviewed, Krusgraph creates silver and gold notebooks, a pipeline, a semantic model, a report and an ontology (each created live on synthetic data); creating a data agent or a new item for an API for GraphQL is experimental (an existing API was updated in place live), and an App (preview) is built by Krusgraph for Fabric only; the silver and gold tables fill when the pipeline runs. On /check, in your browser, the same plan gives drafts.",
)
USP_SAP = ("SAP tables: keys with MANDT and the order-to-cash links, each citing a public SAP page", "/sap")

# The public pages, in sitemap order. /mascots is a review page and stays out (noindex, disallowed).
PUBLIC_PAGES = ["/", "/check", "/start", "/getting-started", "/choose", "/ways", "/sap", "/sources", "/sources/salesforce", "/sources/dynamics365", "/sources/sap", "/sources/m3", "/docs", "/lovable", "/local", "/use-cases", "/use-cases/build", "/scores", "/privacy", "/trust", "/security", "/it", "/support", "/partners", "/partners/workspace", "/pricing", "/terms", "/cookies", "/accessibility", "/blog"]
PUBLIC_PAGES += ["/blog/" + x["slug"] for x in _BLOG_POSTS]                             # n145: the blog and its posts
PUBLIC_PAGES += ["/de", "/ch", "/dk", "/sv"]                                             # LANG1: German, Swiss, Danish and Swedish pages


def package_version() -> str:
    """The package's own version (fabric_backend.__version__, kept equal to pyproject.toml by the tests)."""
    from . import __version__
    return __version__


def server_name() -> str:
    """Reverse-DNS name, e.g. com.krusgraph/krusgraph — the same name server.json uses for the MCP Registry."""
    v = _vars()
    return ".".join(reversed(v["DOMAIN"].split("."))) + "/" + re.sub(r"[^a-z0-9._-]", "-", v["PRODUCT_LOWER"])


def protocol_versions() -> list[str]:
    """The MCP protocol versions the installed SDK accepts on the streamable-HTTP endpoint."""
    try:
        from mcp_types.version import HANDSHAKE_PROTOCOL_VERSIONS, MODERN_PROTOCOL_VERSIONS
        return sorted(set(HANDSHAKE_PROTOCOL_VERSIONS) | set(MODERN_PROTOCOL_VERSIONS))
    except Exception:
        try:
            from mcp.types import LATEST_PROTOCOL_VERSION
            return [LATEST_PROTOCOL_VERSION]
        except Exception:
            return []


def server_card() -> dict:
    v = _vars()
    from .card_remote import card_url                   # REG1: /mcp/connect with KRUSGRAPH_CARD_CONNECT_URL=1
    remote = {"type": "streamable-http", "url": card_url(v)}
    pv = protocol_versions()
    if pv:
        remote["supportedProtocolVersions"] = pv
    return {
        "$schema": SERVER_CARD_SCHEMA,
        "name": server_name(),
        "version": package_version(),
        "title": v["PRODUCT"],
        "description": DESCRIPTION,
        "websiteUrl": site_url() + "/",
        "repository": {"url": GITHUB, "source": "github"},
        "icons": [{"src": site_url() + "/static/favicon.png", "mimeType": "image/png", "sizes": ["64x64"]},
                  {"src": site_url() + "/static/favicon.svg", "mimeType": "image/svg+xml", "sizes": ["any"]},
                  {"src": site_url() + "/static/icon-512.png", "mimeType": "image/png", "sizes": ["512x512"]}],
        "remotes": [remote],
    }


def ai_catalog() -> dict:
    v = _vars()
    product = re.sub(r"[^a-z0-9._-]", "-", v["PRODUCT_LOWER"])
    return {"specVersion": "1.0", "entries": [{
        "identifier": f"urn:air:{v['DOMAIN']}:mcp:{product}",
        "type": SERVER_CARD_TYPE,
        "url": v["MCP_URL"].rstrip("/") + "/server-card",
    }]}


def etag(body: bytes) -> str:
    return '"' + hashlib.sha256(body).hexdigest()[:16] + '"'


def lastmod() -> str:
    """The fallback date for a page that sitemap_dates.json does not date (SITE_LASTMOD overrides it)."""
    return os.environ.get("SITE_LASTMOD", "2026-10-25")


# SE1: each page's lastmod is the date of the last commit that changed its source (its template, or its section of
# DOCS.md), written by tools/sitemap_dates.py into sitemap_dates.json. The deploy workflow runs the tool on the full
# history before the image is built, so the dates are those of the deployed commit; the committed file is the fallback
# for a deploy by hand. A page the file does not name gets lastmod() above; a blog post keeps its own date (n145).
SITEMAP_DATES = HERE / "sitemap_dates.json"


def page_dates() -> dict[str, str]:
    try:
        data = json.loads(SITEMAP_DATES.read_text(encoding="utf-8"))
        return {k: v for k, v in data.get("pages", {}).items() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v))}
    except (OSError, ValueError, AttributeError):
        return {}


def sitemap_paths() -> list[str]:
    """Every public page in sitemap order: PUBLIC_PAGES, then the docs' sub-pages."""
    from .pages import docs_pages
    return PUBLIC_PAGES + [x["path"] for x in docs_pages()[1:]]                          # n86a: the docs' sub-pages


def sitemap_xml() -> str:
    origin, d = site_url(), lastmod()
    dated = {"/blog/" + x["slug"]: x["date"] for x in _BLOG_POSTS}                      # n145: a post's date is its lastmod,
    dated["/blog"] = max(dated.values())                                                # the newest post's is the blog's
    git = page_dates()
    urls = "".join(f"  <url><loc>{origin}{p}</loc><lastmod>{dated.get(p) or git.get(p) or d}</lastmod></url>\n"
                   for p in sitemap_paths())
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


# SE1: IndexNow (indexnow.org; Bing, Yandex, Seznam, Naver and others share submissions). The key is public by design:
# the site serves it at /<key>.txt so a search engine can check that a submission comes from the site's owner.
# tools/indexnow.py submits the sitemap's new and changed URLs after a deploy (.github/workflows/deploy.yml).
INDEXNOW_KEY = "97893d19abee8602adda322a9d8f2a0d"


def indexnow_key_path() -> str:
    return f"/{INDEXNOW_KEY}.txt"


# SE1: Bing Webmaster Tools' site verification for krusgraph.com (the founder's token; public by design, Bing reads it
# from the page source). One constant: the home page's <meta name="msvalidate.01"> and /BingSiteAuth.xml both use it.
BING_SITE_AUTH = "E1F8DB3A6F04B2C4D33FAD95645B6E15"
BING_SITE_AUTH_PATH = "/BingSiteAuth.xml"


def bing_site_auth_xml() -> str:
    return f'<?xml version="1.0"?>\n<users>\n\t<user>{BING_SITE_AUTH}</user>\n</users>'


# The founder's decision of 29 November 2026 (round SE1), replacing n212's of 11 November: every crawler may read the
# site, AI training crawlers and tokens included; only private paths are kept out, for everyone. The named crawlers get
# the same rules as * in one group, so the policy is explicit. robots.txt is a request, not a block. Only user-agent
# tokens from each vendor's own public documentation are named; docs/SITE.md, "robots.txt and AI crawlers", has the
# table with each source and how it was read.
#   Google     developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers: Googlebot (Search);
#              Google-Extended is a control token for Gemini training and grounding, no effect on Search
#   Microsoft  bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0: Bingbot (Bing obeys only the most
#              specific group, so a named group repeats the private paths)
#   OpenAI     developers.openai.com/api/docs/bots: OAI-SearchBot (ChatGPT search), ChatGPT-User (a person's request),
#              GPTBot (training)
#   Anthropic  support.claude.com/en/articles/8896518: Claude-SearchBot (search), Claude-User (a person's question),
#              ClaudeBot (training)
#   Perplexity docs.perplexity.ai/docs/resources/perplexity-crawlers: PerplexityBot (search), Perplexity-User (a
#              person's question)
#   Apple      support.apple.com/en-us/119829: Applebot (Spotlight, Siri, Safari); Applebot-Extended controls training
#   DuckDuckGo duckduckgo.com/duckduckbot: DuckDuckBot
#   Common Crawl  commoncrawl.org/ccbot: CCBot; Meta  developers.facebook.com/docs/sharing/webmasters/web-crawlers:
#              Meta-ExternalAgent
SEARCH_CRAWLERS = ("Googlebot", "Bingbot", "Applebot", "DuckDuckBot")
AI_ANSWER_FETCHERS = ("OAI-SearchBot", "ChatGPT-User", "Claude-SearchBot", "Claude-User", "PerplexityBot", "Perplexity-User")
AI_TRAINING_CRAWLERS = ("GPTBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot", "Meta-ExternalAgent")   # let in (SE1)
NAMED_CRAWLERS = SEARCH_CRAWLERS + AI_ANSWER_FETCHERS + AI_TRAINING_CRAWLERS
AI_CRAWLERS = AI_ANSWER_FETCHERS + AI_TRAINING_CRAWLERS

# Private paths, kept out for every crawler: the mascot review page, the example pages, the MCP endpoints (/mcp and
# /mcp/connect; the server card stays readable), the sign-in server of client registration (/oauth/), the consent
# landing, the Marketplace landing and webhooks, the workload's API, the admin pages, the metrics endpoint and /check's
# event beacon. /app (the guided chat, guided_app.py) is deliberately not named: it answers 404 unless switched on for a
# tenant, says noindex, and AP1 keeps its address out of robots.txt, the sitemap and llms.txt.
PRIVATE_PATHS = ("/mascots", "/example/", "/mcp", "/oauth/", "/consent/", "/marketplace/", "/workload/v1/", "/admin/",
                 "/metrics", "/check/event")
ALLOWED_UNDER_PRIVATE = ("/mcp/server-card",)


def robots_txt() -> str:
    """One rule set for everyone (`*`) and the same rule set said explicitly for the named search engines and AI
    crawlers (one group, several User-agent lines, RFC 9309 section 2.2.1), AI training crawlers included (SE1).
    Allow lines for the server card come first, so first-match parsers agree with longest-match ones."""
    keep_out = "".join(f"Allow: {p}\n" for p in ALLOWED_UNDER_PRIVATE) + "".join(f"Disallow: {p}\n" for p in PRIVATE_PATHS)
    o = site_url()
    rules = ("# Every crawler may read this site, AI crawlers included; only private paths are kept out.\n"
             "# This is a request, not a technical block.\n\n"
             "User-agent: *\n" + keep_out)
    rules += "\n# Search engines and AI crawlers, named by their vendors: the same rules as *\n"
    rules += "".join(f"User-agent: {bot}\n" for bot in NAMED_CRAWLERS) + keep_out + "Allow: /\n"
    return rules + (f"\n# For AI assistants: a summary with links to the Markdown pages ({o}/llms.txt)\n"
                    f"# and all of them in one file ({o}/llms-full.txt)\n"
                    f"Sitemap: {o}/sitemap.xml\n")


# n59: /.well-known/security.txt (RFC 9116). Expires is a fixed date, renewed by hand before it passes;
# tests/test_site_extras.py fails once it is less than 30 days away, as the reminder. n211: Policy is the site's own
# disclosure policy page, /security (page_templates/SECURITY-POLICY.md), no longer the file on GitHub.
SECURITY_CONTACT = "mailto:hello@krusgraph.com"           # G1, 15 Nov 2026: the company address, as on the rest of the site
SECURITY_EXPIRES = "2027-10-30T00:00:00Z"
SECURITY_POLICY_PATH = "/security"


def security_txt() -> str:
    return (f"Contact: {SECURITY_CONTACT}\nExpires: {SECURITY_EXPIRES}\nPreferred-Languages: en, sv\n"
            f"Policy: {site_url()}{SECURITY_POLICY_PATH}\nCanonical: {site_url()}/.well-known/security.txt\n")


def llms_full_txt(parts: list[tuple[str, str]]) -> str:
    """One document with every Markdown page, for agents that want the whole thing in one fetch."""
    o = site_url()
    out = [f"# {_vars()['PRODUCT']}: full documentation\n\nSame content as the pages linked from {o}/llms.txt, in one file.\n"]
    for path, md in parts:
        out.append(f"\n\n---\n\n<!-- {o}{path} -->\n\n{md.strip()}\n")
    return "".join(out)


# review L16 / TXT1: the words llms.txt uses for the records a /mcp/connect sign-in leaves (only with client
# registration on); tests/test_n158_review_fixes.py reads this constant, so the sentence has one source
CONNECT_RECORDS = "leaves encrypted sign-in records, Microsoft's refresh token among them"


def llms_txt() -> str:
    from . import access, tool_status as ts
    from . import switches, ways_in
    from .pages import access_vars
    v, o, acc = _vars(), site_url(), access_vars(markdown=True)
    p = v["PRODUCT"]
    if v["CLIENT_REGISTRATION"]:              # client registration on: VS Code, Cursor and others sign in at /mcp/connect
        clients_said = (f"Claude connectors added earlier work at that address; new ones, and MCP clients that register "
                        f"themselves, sign in at {v['CONNECT_URL']} ({v['CONNECT_TESTED'][0].lower() + v['CONNECT_TESTED'][1:]}).")
        connect_lines = (
            f"- Claude Code: {v['CLAUDE_CODE_CONNECT']}\n"
            f"- VS Code, Cursor and other MCP clients that register themselves: streamable HTTP at `{v['CONNECT_URL']}`, OAuth discovery at "
            f"{o}/.well-known/oauth-protected-resource/mcp/connect: client ID metadata documents or dynamic registration, {p}'s own "
            f"approval page per client, then Microsoft sign-in. {v['CONNECT_TESTED']}. Set-up per client: {o}/docs.md#other-mcp-clients")
    else:
        clients_said = (f"The hosted service supports Claude, the client it has been tested with. Other MCP clients should work when "
                        f"you host {p} yourself (not tested yet).")
        connect_lines = (
            f"- Claude Code: {v['CLAUDE_CODE_CONNECT']}\n"
            f"- Other MCP clients: streamable HTTP at `{v['MCP_URL']}`, OAuth discovery at {o}/.well-known/oauth-protected-resource. Only "
            f"Claude's sign-in redirect is registered on the hosted app, so Cursor and other local clients cannot sign in to it today. Other "
            f"MCP clients should work when you host {p} yourself (not tested yet).")
    connect_lines += (f"\n- Agents you build yourself (meant for Azure AI Foundry and Copilot Studio; untested): the read-only address "
                      f"`{v['READ_URL']}`, the same Microsoft sign-in as `{v['MCP_URL']}`, with only the tools that read and draft: "
                      f"nothing there creates anything in Fabric, sample_rows and query_graphql are left out, and a create asked "
                      f"for by name answers kind not_available_here. Details: {o}/docs.md#read-only-address-for-agents-you-build-yourself")
    claude_reg = " → keep “Register automatically” (no client ID or secret)" if v["CLIENT_REGISTRATION"] else ""
    usp = "\n".join("- " + x for x in USP_POINTS) + f"\n\n{USP_SAP[0]}: {o}{USP_SAP[1]}"
    from .pages import blog_post as _bp
    blog_line = "; ".join(f"[{q['title']}]({o}{q['path']}.md) ({q['date_text']})" for q in (_bp(x["slug"]) for x in _BLOG_POSTS))
    from .pages import docs_pages as _dp                       # n86a: the same docs as HTML pages, one per heading
    from .answer_pages import GROUP as _answers
    brief = next((x for x in _dp() if x["group"] == _answers and x["depth"] == 2), None)    # AI1: the facts page first
    brief_line = (f"- [{brief['title']}]({o}{brief['path']}.md): short facts with their sources: what it is, what it reads and "
                  f"builds, the rules, the dry run, what was tested live, how to connect, who makes it\n") if brief else ""
    docs_pages = "\n".join(f"  - [{x['group'] + ': ' if x['depth'] == 2 else ''}{x['title']}]({o}{x['path']})" for x in _dp())
    # review L16: the records of /mcp/connect sign-ins exist only where client registration is on (TXT1: Claude's
    # connector dialog signs in there too, so the sentence no longer says "other MCP clients" only)
    from . import registration as reg
    others_kept = (f"; a client that signs in at {v['CONNECT_URL']} (Claude's connector dialog and other MCP clients) also "
                   f"{CONNECT_RECORDS}, used for at most {reg.FAMILY_TTL // 86400} days from the first sign-in and deleted by a "
                   "sweep after that, as the privacy policy describes" if v["CLIENT_REGISTRATION"] else "")
    from . import page_meta
    more_pages = page_meta.llms_lines(o)                                  # SEO1: sitemap pages llms.txt did not link
    return f"""# {p}

> {USP} {p} turns the tables in a Microsoft Fabric lakehouse, warehouse or SQL database into an explainable graph and an API for GraphQL item. It is a remote MCP server at {v['MCP_URL']}: you add it to Claude as a custom connector and sign in with a Microsoft Entra work account, and every call runs with that account's own Fabric permissions. {clients_said}

{usp}

It reads table and column names, infers keys and relationships from names (declared keys and foreign keys win), and shows the rule behind each one (K0–K5 for keys, R0–R4 for relationships; R5, K6 and R6 also count the rows). Ambiguous columns are reported, never guessed. {acc['ACCESS_PLANNING']} {acc['ACCESS_CHECKS']} Sources: lakehouses (tested end to end), and, experimental until a live run, warehouses, Fabric SQL databases, Snowflake database items, mirrored databases (Snowflake, Azure SQL, Cosmos DB, SAP), mirrored Azure Databricks catalogs and mirrored catalogs; Snowflake and Databricks schemas can also be planned where they are with the open-source library, CLI or local stdio server. Fifty tools: `start`, `list_workspaces`, `list_sources`, `list_tables`, `plan_backend` (nothing is deployed; also suggests composite keys), `sample_rows` (a few rows of one table), `validate_plan` (checks keys for uniqueness and NULLs and relationships for orphans against the rows: counts up to 60 keys and links per call (200 at most), over whole tables, keys first, and lists what it did not count; returns counts), `create_backend` (creates or updates one API for GraphQL item; never deletes; a dry run by default, and it does not run `validate_plan`), `describe_backend` (types, fields and relationships of an existing API, read from its definition), `query_graphql` (read-only; mutations are refused), `rayfin_connector`, `ontology_draft` (the plan as a Fabric IQ ontology (preview) draft; nothing deployed); from the same plan without creating anything: `semantic_model_draft` (Power BI model in TMDL, Direct Lake), `semantic_view_draft` (the plan as Fabric semantic view YAML for a lakehouse, preview; nothing written), `join_path` (how two tables connect, with T-SQL), `data_dictionary` (hand-over Markdown), `dbt_schema` (dbt sources with tests), `plan_drift` (plan against an existing API), `analyze_schema` (table roles, central tables, subject areas, cycles) and `suggest_relationships` (missing links checked against the data); creating with a dry run first, all from the same plan: `create_semantic_model`, `create_ontology` (a Fabric IQ ontology item), `create_views` (wide T-SQL views in a schema of their own) and `create_data_agent`; `app_starter` and `app_readiness` for an app on a created API; `lineage` for which APIs, semantic models, views and data agents build on a source's tables; from understanding to building: `silver_notebook_draft` and `create_silver_notebook` (a PySpark notebook that writes de-duplicated silver tables with every reference checked and a quarantine table, never over the source), `drift_monitor_draft` and `create_drift_monitor` (a nightly notebook and pipeline that compare the plan with the last one and message a webhook), and `answer_query_draft` (a question in Swedish or English as T-SQL over the safest join path, or as GraphQL for an existing API; `query_graphql` with `question` runs it); after a Create, `verify_build` (by rules, not by AI: each built item read back and compared with its dry run, a report's cards counted again from the rows with SQL, doubled totals, and what was never refreshed or run; read-only); further down the lakehouse, `gold_views_draft` and `create_gold_views` (materialized lake views over the silver tables with the plan's keys and relationships as data quality rules) and `create_pipeline` (a pipeline that runs the silver notebook, the gold views and a check in that order and stops on a failed check; it is neither run nor scheduled); `compare_semantic_model` (an existing Power BI semantic model checked against the plan); `directlake_move_draft` (what blocks moving an Import model to Direct Lake, table by table, with the Microsoft Learn rule; read-only); `export_item_definitions` (what the creating tools would create, as files in Fabric's Git format for your own repository); `create_report` (a Power BI report bound to an existing semantic model, its page drawn from the model's own measures: cards, a column chart by month, a bar chart, a table; `empty_page=true` for a blank page); `domain_draft` (domains proposed from the plan, with an ODCS contract per domain); `review_plan` (the plan with your decisions and its checks as a file for your own repository; passed back later, it applies the decisions again and marks checks on changed tables stale); and `publish_catalog` (each proven data product's OneLake catalog entry: description, owner, tags, glossary terms, the row-check evidence and quality rules, with the diff of what it would write as you and handover files for what needs a Fabric admin, a Purview steward or a reviewer; a dry run by default, never endorses). For a move from Qlik to Power BI, three drafts by fixed rules, with no AI model and no connection to Qlik: `qlik_plan` (a Qlik load script read as tables, keys and associations, with each synthetic key and circular reference, as a plan and a proposed star schema), `qlik_measures_draft` (Qlik expressions as DAX where a rule carries them over; the rest is listed with the reason) and `qlik_reconcile_draft` (T-SQL that compares KPI values exported from the Qlik app with the migrated tables); unit-tested on synthetic and public load scripts, not on a customer's Qlik installation (Qlik is a trademark of QlikTech International AB; Krusgraph is not affiliated with it). For SAP order-to-cash data, `analysis_plan` says which of ten analyses (forecasting, RFM segmentation, ABC/XYZ and seven more) the data supports, by deterministic rules over the plan and counts of the rows, each with its reason and what is missing, and `analysis_notebook_draft` writes the notebook for forecasting, RFM or ABC/XYZ wired to the tables, to run on Fabric Data Science (nothing is created or run). `requirements_draft` takes a pasted list of business requirements (for example one Copilot summarised in a Copilot Workspace; nothing is read from the Workspace) and says for each, by fixed word lists and the SAP pack's names, whether the checked data answers it now, answers it with a trap, lacks a table or field (named), or needs a question answered, with a T-SQL query per answerable one whose id travels to `create_data_agent`'s example queries. For SAP tables (VBAK, VBAP, LIKP, VBRK… with or without a prefix), keys with MANDT and the order-to-cash relationships come from the SAP pack, each citing a public SAP page (rule "SAP pack"; not verified against an SAP system), and `sap_pack_draft` shows what the pack recognises and what is missing, with exports for Data API builder, dbt and extraction tools. Columns that look like personal data by name are masked in sample rows and left out of drafted queries unless asked for. It is meant to sit beside Microsoft's own Fabric MCP servers, which manage workspaces and items and query models; it is not affiliated with Microsoft. Test status: on {ts.LIVE_RUN_DATE}, {len(ts.LIVE_RUN)} tools were run from Claude against a Fabric workspace with synthetic data, read-only, as drafts or as dry runs, and one creating call that updated an existing API in place: {ts.live_run_list()}; the rest ({ts.not_run_list()}) did not run that day. {ts.later_sentence()} Each tool's status word, last operation tried live, result, date and what is still open are in the docs' tool table. {access.sentence()} Two steps stay manual in the Fabric portal because Fabric has no API for them yet: turning on introspection on the GraphQL item, and granting permissions on it to other apps or service principals. Metadata, the sample rows and query results you ask for pass through the server and are not kept after the request; access tokens and the tokens exchanged for Fabric and SQL are held in memory only{others_kept}; each tool call leaves an anonymous usage record, and the privacy policy describes the technical logs. {switches.SENTENCE} Published in the official MCP Registry as com.krusgraph/krusgraph (https://registry.modelcontextprotocol.io/v0.1/servers?search=com.krusgraph%2Fkrusgraph; verified 26 October 2026). Open source under the MIT licence, made by Kruse Consulting AB.

## Docs

{brief_line}- [Docs]({o}/docs.md): connecting, what it reads and passes through, reviewing and checking a plan, the concepts (how it works, ontologies, data products, how they connect, where it runs, and where it is going), the fifty tools with what each changes and its test status, {p} beside Microsoft's Fabric MCP servers, how relationships are inferred, Fabric IQ ontology drafts, sources, cold start, the two manual steps
{docs_pages}
- [Which Krusgraph should I use?]({o}/choose.md): the four ways (in Claude, in other AI agents over MCP, run it yourself, the Krusgraph item in Microsoft Fabric, which uses no AI model): who each is for, what it needs, where data passes, its status and what it lacks today
- [Three ways in]({o}/ways): the Krusgraph item in Microsoft Fabric, the hosted MCP server in Claude and other MCP clients that register, and the Krusgraph app, a guided chat in the browser ({ways_in.app_short()}): who each suits, what each needs, and the same plan, counted check, decisions, dry run and create only after a confirm in all three
- [Get started]({o}/start.md): admin consent, choosing a workspace, adding the connector in Claude
- [Use with Lovable]({o}/lovable.md): plan and create the API for GraphQL item from Lovable's chat with {p} as a custom MCP connector, finish the three portal steps, then connect Lovable's Fabric connector to it
- [Run it locally]({o}/local.md): the same engine on your own machine over ODBC (SQL Server with Windows sign-in, or a Fabric SQL endpoint), and exactly what leaves the machine
- [Use cases]({o}/use-cases.md): three tasks to start from (an undocumented lakehouse, a join to check, an app to build), then nine illustrative schemas from different industries (retail, manufacturing, SaaS, professional services, AML, financial crime prevention, pharmaceutical research, environment and sustainability, property): typical tables, the keys and links found in them with their rules, what you build
- [For your IT department]({o}/it): the Entra app's delegated permissions in plain words, what is stored, where and for how long, that /check runs in the browser, how to revoke access, the MIT source, and who stands behind it
{more_pages}- [Pricing]({o}/pricing): Check (free, in the browser, no account); reading, checks, drafts and dry runs free in {p} in Claude (MCP) and in Microsoft Fabric; the code open source (MIT); the Team and Business plans add creating items and are bought through Microsoft Marketplace, each with a one-month free trial; the one-year term, paid monthly, is the usual choice (a 12-month commitment after the first 72 hours) and the one-month term the flexible one. Prices and plans are shown in Microsoft Marketplace. A pilot with named deliveries is on request and invoiced; where your data goes on {o}/it#data-goes
- [Terms]({o}/terms): the draft terms of the preview
- [Blog]({o}/blog): articles: {blog_line}
- [Privacy policy]({o}/privacy.md): sign-in, metadata, sample rows and query results, access tokens, usage records and technical logs
- [Security and data]({o}/trust.md): what passes through and what is stored (no table contents), region, sub-processors, delegated permissions, how to revoke access, what is and is not in place (no certification held), and answers to a security questionnaire

## Connect

- Claude (web, desktop, mobile): {CLAUDE_PATH} → URL `{v['CLAUDE_URL']}`{claude_reg} → sign in with a Microsoft work account. An Entra admin of the organisation grants consent once: {o}/docs.md#connect{(" " + v["CLAUDE_WHY"]) if v["CLAUDE_WHY"] else ""}
{connect_lines}
- First message after connecting: "start Krusgraph", which calls `start` (a guided path, one step at a time; it reads nothing itself, and nothing is created before a dry run and a second confirmation of the names). First calls: `list_workspaces`, then `list_sources` with the workspace name, `plan_backend` (nothing is deployed), `validate_plan` to check the plan against the rows (a step to ask for; `create_backend` does not run it), `create_backend`, then `describe_backend` before `query_graphql`.

## Demo

- [Guided demo]({o}/check?example=sample&guide=1): the example "A total that doubles" run by the engine in the browser, with Onto leading four steps: how the tables connect, the total that doubles, a suggestion to decide on (`orders.ship_to_id`) and on to Power BI or an app; nothing is changed in Fabric
- [Check your files]({o}/check): drop CSV or Excel exports, or paste a list of columns, and see the map of the tables (keys and relationships with their rules) and what is wrong or unclear; the same engine runs in the browser (Pyodide), and the files are read there and never uploaded; the page sends only two anonymous events (the engine has loaded, a check is done), with no file contents, file names or table names
- [Demo plan]({o}/demo/plan.json): the real planning engine's output on a synthetic shop schema (JSON, with a Mermaid ER diagram)
- [Demo validation]({o}/demo/validation.json): what validate_plan answers for that plan, computed on the synthetic rows

## Optional

- [Full documentation in one file]({o}/llms-full.txt): every page above and the blog's articles, concatenated; each docs page is also at its address + `.md`
- [MCP Server Card]({v['MCP_URL'].rstrip('/')}/server-card): name, version and transport for MCP clients
- [Source code]({GITHUB}): the engine, the inference rules and the server
"""


# Glama (glama.ai/mcp/connectors/com.krusgraph/krusgraph) lists the server and asks its owner to confirm the listing with
# this file at the domain. The claim is the maintainer's and is made to be public; it is served only when the public host
# (MCP_PUBLIC_URL) is krusgraph.com, so a self-hosted copy never claims the listing of someone else's domain.
GLAMA_HOST = "krusgraph.com"
GLAMA_CLAIM = {"$schema": "https://glama.ai/mcp/schemas/connector.json", "claim": "glama_claim_nlxchmx_fb4bANK8J8zGgfTdUrOH6Wq1"}


def glama_json() -> bytes | None:
    """The body of /.well-known/glama.json, or None (a 404) when the public host is not GLAMA_HOST or MCP_PUBLIC_URL is unset."""
    from urllib.parse import urlsplit
    host = (urlsplit(os.environ.get("MCP_PUBLIC_URL", "").strip()).hostname or "").lower()
    return json.dumps(GLAMA_CLAIM).encode("utf-8") if host == GLAMA_HOST else None


def card_json(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
