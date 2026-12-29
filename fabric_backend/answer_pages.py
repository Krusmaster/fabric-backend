"""AI1 (28 November 2026): the docs' "Answers" part, for people and for the AI assistants that answer them. (Not answers.py,
which is answer_query_draft.)

Two things live here, both rendered into page_templates/DOCS.md and so into /docs.md, the per-page Markdown twins and
/llms-full.txt like every other docs page:

- FACTS: "Krusgraph in brief" (/docs/facts), short facts an assistant can quote, each with the page it comes from. The
  status facts are generated from tool_status (what was created live, what is experimental, which sources and clients
  were tested) and the rule ranges from infer.RULES, so they move when the record moves and are never written by hand.
- the JSON-LD of the Answers pages: FAQPage (the question is the page's heading, the answer its "Short answer"
  paragraph, both visible on the page) and TechArticle. tests/test_ai1_ai_readable.py checks that they parse and say
  what the page says.
"""
from __future__ import annotations

import json
import re

GROUP = "Answers"
FACTS_PATH = "/docs/facts"
SHORT = "**Short answer:**"
REGISTRY_NAME = "com.krusgraph/krusgraph"          # published 26 October 2026 (docs/PUBLISHING.md)

# what each creating tool builds, in the words of the docs ("One plan, five Fabric pieces"); every creating tool in
# tool_status needs a line here (tests/test_ai1_ai_readable.py)
ITEMS = {
    "create_backend": "an API for GraphQL",
    "create_semantic_model": "a Power BI semantic model",
    "create_report": "a Power BI report",
    "create_ontology": "a Fabric IQ ontology",
    "create_silver_notebook": "a silver notebook",
    "create_gold_views": "gold views",
    "create_pipeline": "a pipeline",
    "create_drift_monitor": "a drift monitor",
    "create_views": "T-SQL views",
    "create_data_agent": "a Fabric data agent",
    "publish_catalog": "OneLake catalog entries",
}


def _listed(xs) -> str:
    xs = list(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else "".join(xs)


def rule_ranges() -> tuple[str, str]:
    """("K0–K6", "R0–R6") from the engine's own rule list."""
    from .infer import RULES
    ks = sorted(int(c[1:]) for c in RULES if re.fullmatch(r"K\d+", c))
    rs = sorted(int(c[1:]) for c in RULES if re.fullmatch(r"R\d+", c))
    return f"K{ks[0]}–K{ks[-1]}", f"R{rs[0]}–R{rs[-1]}"


def built_live() -> tuple[list[str], list[str], list[str]]:
    """(created live, updated in place live only, not created live yet) as item names, from tool_status.short().

    DOCSFIX1: a creating tool that has a status only with its operator switch (tool_status.SWITCHED: apply_change with
    KRUSGRAPH_CHANGES=1) is left out. It builds no item of its own (apply_change updates in place what the tools in
    ITEMS built), and its entry under "Tools an operator switch registers" says it has not been tried live; so the
    facts read the same with the switch on or off, and /docs no longer fails with a KeyError when it is on."""
    from . import tool_status as ts
    created, updated, not_yet = [], [], []
    for tool, s in ts.STATUS.items():
        if s.kind != ts.CREATES or tool in ts.SWITCHED:
            continue
        word = ts.short(tool)
        (created if word.startswith("created live") else updated if "update in place" in word else not_yet).append(ITEMS[tool])
    return created, updated, not_yet


def status_counts() -> tuple[int, int, int]:
    """(hosted tools, marked experimental, drafts that create nothing), with the plain words the tool table uses."""
    from . import tool_status as ts
    plain = [ts.plain(t) for t in ts.STATUS]
    return len(plain), plain.count("experimental"), plain.count("draft")


def facts(v: dict, origin: str, registration_on: bool) -> list[tuple[str, str]]:
    """(fact, source address) in reading order. v is pages._vars()."""
    from . import tool_status as ts
    p = v["PRODUCT"]
    k, r = rule_ranges()
    created, updated, not_yet = built_live()
    total, experimental, drafts = status_counts()
    plural = lambda n: (n[0].lower() + n[1:] if not n[:3].isupper() else n) + "s"      # Lakehouse → lakehouses, SQL database → SQL databases
    sources = [plural(n) for n, _ in ts.SOURCES]
    tested_src = [s for s, (_n, ok) in zip(sources, ts.SOURCES) if ok]
    other_src = [s for s, (_n, ok) in zip(sources, ts.SOURCES) if not ok]
    by_path: dict[tuple[bool, str], list[str]] = {}
    for c in ts.CLIENTS:                                     # the MCP clients, by status and the address they use
        if c.path and (registration_on or c.path == "/mcp") and c.name not in by_path.setdefault((c.status == "Tested end to end", c.path), []):
            by_path[(c.status == "Tested end to end", c.path)].append(c.name)
    said = lambda ok: "; ".join(f"{_listed(names)} at {path}" for (t, path), names in by_path.items() if t == ok and names)
    clients = f"MCP clients tested end to end with the hosted service: {said(True)}"
    clients += f"; experimental: {said(False)}." if said(False) else "."
    if registration_on:
        connect = (f"In Claude, add a custom connector with the address `{v['CLAUDE_URL']}` and sign in with a Microsoft work "
                   f"account; an Entra admin of the organisation grants consent once. VS Code, Cursor and other MCP clients "
                   f"that register themselves use the same address, `{v['CONNECT_URL']}`.")
    else:
        connect = (f"In Claude, add a custom connector with the address `{v['CLAUDE_URL']}` and sign in with a Microsoft work "
                   f"account; an Entra admin of the organisation grants consent once.")
    out = [
        (f"{p} is a remote MCP server for Microsoft Fabric. An AI assistant such as Claude calls its tools to read the "
         f"tables in a lakehouse, warehouse, SQL database or mirrored database, work out how they relate, check that "
         f"against the rows and build Fabric items from the result.", "/docs/concepts/the-short-version"),
        (f"It reads table and column names, declared keys and, when you run a check or ask for sample rows, the rows "
         f"themselves. The checks answer with counts. Sample rows and query results pass through the server and are "
         f"not kept after the request; the guided path keeps its decisions, with table and column names, for four hours.", "/docs/hosting-and-permissions/what-it-accesses"),
        (f"Keys are inferred by the rules {k} and relationships by the rules {r}; every key and relationship names the "
         f"rule that produced it. Declared keys win, and a column that could point at two tables is reported, never "
         f"guessed.", "/docs/concepts/how-relationships-are-inferred"),
        (f"The check counts duplicate and NULL keys, references with no matching row, and header amounts that a join to "
         f"their line rows would repeat (the total that doubles).", "/docs/explore-and-check/review-check-then-create"),
        (f"From one checked plan it builds {_listed(ITEMS.values())} in Fabric.",
         "/docs/build-from-a-plan/one-plan-five-fabric-pieces"),
        (f"Nothing is built without a dry run and the user's yes: every creating tool first answers with a dry run of "
         f"what it would create, changes Fabric only when called again with `dry_run=false`, and none deletes an item.",
         "/docs/explore-and-check/review-check-then-create"),
        (f"Created live against a Fabric workspace with synthetic data: {_listed(created)}."
         + (f" Updated in place live: {_listed(updated)}." if updated else "")
         + (f" Not created live yet, so experimental: {_listed(not_yet)}." if not_yet else ""),
         "/docs/reference/test-status"),
        (f"Of the {total} hosted tools, {experimental} are marked experimental and {drafts} are drafts that create "
         f"nothing; each tool's status is in the tool table. Sources: {_listed(tested_src)} tested end to end, "
         f"{_listed(other_src)} experimental.", "/docs/reference/test-status"),
        (connect + f" Every call runs with that user's own Fabric permissions.", "/docs/get-started/connect"),
        (clients, "/docs/reference/overview-tools-functions-and-clients"),
        (f"It is listed in the MCP Registry as `{REGISTRY_NAME}`.",          # the project's listing, as llms.txt says
         "https://registry.modelcontextprotocol.io/v0.1/servers?search=" + REGISTRY_NAME.replace("/", "%2F")),
        (f"{p} is made by Kruse Consulting AB in Uppsala, Sweden, and is open source under the MIT licence.",
         "https://github.com/Krusmaster/fabric-backend"),
        (f"{p} is independent and not affiliated with Microsoft. Microsoft Fabric and Fabric IQ are trademarks of "
         f"Microsoft Corporation.", "/docs/reference/with-microsoft-s-fabric-mcp-servers"),
    ]
    return out


def facts_md(v: dict, origin: str, registration_on: bool) -> str:
    """The facts as a numbered Markdown list, each ending with a link to its source."""
    lines = []
    for i, (text, src) in enumerate(facts(v, origin, registration_on), 1):
        label = "source" if src.startswith("http") else "source: " + src
        lines.append(f"{i}. {text} ([{label}]({src}))")
    return "\n".join(lines)


# ------------------------------------------------------------------ JSON-LD ---------------------------------------------

def _plain(md: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", md)
    return re.sub(r"\s+", " ", s.replace("**", "").replace("`", "")).strip()


def short_answer(md: str) -> str:
    """The text of the page's "Short answer" paragraph, as plain text."""
    paras = re.split(r"\n\s*\n", md)
    para = next((x for x in paras if x.strip().startswith(SHORT)), "")
    return _plain(para.strip()[len(SHORT):])


DESCRIPTION_MAX = 160          # SEO1: what a search result shows (page_meta.LIMIT); it was 220, the old fallback length


def description(md: str) -> str:
    """DISC: the meta description of a question page, from its "Short answer" (the generic docs description said
    nothing about the question). The whole short answer when it fits, else cut by page_meta.fit. "" when the page has
    no short answer."""
    text = short_answer(md)
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    from . import page_meta                                               # SEO1: one rule for every docs page's description
    return page_meta.fit(text, DESCRIPTION_MAX)


def json_ld(page: dict, origin: str, product: str) -> str:
    """The structured data for one page of the Answers part ("" for any other docs page)."""
    if page.get("group") != GROUP or page.get("depth") != 2:
        return ""
    url = origin + page["path"]
    org = {"@type": "Organization", "name": "Kruse Consulting AB", "url": origin + "/"}
    article = {"@context": "https://schema.org", "@type": "TechArticle", "headline": page["title"], "url": url,
               "mainEntityOfPage": url, "inLanguage": "en", "author": org, "publisher": org,
               "isPartOf": {"@type": "WebSite", "name": product, "url": origin + "/"},
               "about": {"@type": "SoftwareApplication", "name": product, "url": origin + "/"}}
    data = [article]
    answer = short_answer(page["md"])
    if answer:
        data.append({"@context": "https://schema.org", "@type": "FAQPage", "url": url,
                     "mainEntity": [{"@type": "Question", "name": page["title"],
                                     "acceptedAnswer": {"@type": "Answer", "text": answer}}]})
    safe = lambda d: json.dumps(d, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return "".join('<script type="application/ld+json">' + safe(d) + "</script>" for d in data)
