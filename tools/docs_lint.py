"""DOCS4 (4 December 2026): a lint for the public docs, so a wrong name, a dead link or a banned word is caught in CI
instead of by a reader.

    python3 tools/docs_lint.py            # every check; exit 1 on a finding, each as file:line: [check] message
    python3 tools/docs_lint.py --list     # the checks and the allowlist with each entry's reason
    python3 tools/docs_lint.py --strict   # also fail on an allowlist entry that matches nothing

What it reads: fabric_backend/page_templates/* (DOCS.md, the other Markdown pages and the HTML pages; the public site)
and docs/*.md (public in the repository). DOCTRUE1 (27 December 2026): tools, kinds, status, env, rules, install and links
also read README, INSTALL, AGENTS, the folders under docs/, the examples, the plugin and the skills. The checks:

- links: every internal link and #anchor on the site resolves (the site rendered with Starlette's TestClient, every page
  in the sitemap and every page they link to; a fragment must be an id on the page it lands on), every relative link and
  #anchor in docs/*.md points at a file and a heading that exist, and every krusgraph.com link in docs/*.md answers on
  the site as rendered today. DOCS3: a link into this repository (github.com/Krusmaster/fabric-backend/blob/main/...,
  or {{GITHUB}}/blob/main/... in a template or in fabric_backend/*.py) names a file that exists, and its #anchor is a
  heading of that Markdown file. LINKCHK1: on a rendered page also srcset, poster, single-quoted attributes, relative
  addresses (resolved against the page) and url(...) in an inline style, and the url(...) fonts and images of every
  stylesheet a page loads; in docs/ also the Markdown in its folders, reference definitions ("[name]: target") and
  raw HTML (<a href>, <img src>).
- tools: a name in backticks that looks like a tool (a verb such as create_, list_, validate_ first, or _draft last) is
  a tool of the server (server.py, mcp_server.py, tool_status.STATUS). In docs/*.md a name that is some other identifier
  of the code (a Python function, say) passes; on the site it must be a tool.
- kinds: an error kind named as `kind: x`, kind `x`, or in a row of a table whose first column is `kind`, exists in the
  code (errors.HINTS or a "kind" value in fabric_backend/ or workload/).
- variables: no {{VARIABLE}} is left on a rendered page, and every {{NAME}} a template uses is defined (pages._vars() or a
  replacement in fabric_backend/*.py).
- status: a status word next to a tool (`tool` (experimental), `tool` is planned, or a table's Status column) is one of
  the words tool_status gives that tool.
- env: every KRUSGRAPH_* variable the docs name is read somewhere in the code, the tests or the deployment files.
- banned: none of the words ROUND-RULES bans in public text is in the prose of a site page (link targets, code (inline,
  a fenced block, <code>, <pre>) and HTML attributes are not prose). LINT2: read twice, in the templates (file and line)
  and on every rendered page, so a sentence that Python writes (fabric_backend/*.py) is read as well; a rendered hit
  that the template check already has is reported once, by the template check. BANNED1: also in the captions of the
  site's films (.vtt) and the words drawn in its diagrams (.svg) under fabric_backend/static, and on a rendered page in
  what sits outside <main>'s prose but a reader or a search result still shows (the title, the description and social
  meta tags, the JSON-LD's names and descriptions, alt, title and aria-label, the footer), and in /mcp/server-card.
- alt: every <img> on a rendered site page has an alt attribute.

- install: a `pip install` line of this package names the repository, with its extras before the address (DOCTRUE1).
- rules: a rule range ("K0–K5, R0–R4") is the name rules or every rule of infer.RULES, never a mix of the two.
- plain: no rendered site page says that something is not tried, run, read or verified, nor the opposite as a claim
  (tools/plain_words.py, with the functional uses that stay).
- stale: no rendered site page repeats a statement in RETIRED (true once, known false now, with the date and source).

A finding that is not a clear fix today goes in ALLOW below with the reason. An ALLOW entry that matches nothing is
printed as "unused" (and fails with --strict): another docs change may have fixed the line, so it is a prompt to remove
the entry, not a reason for main to go red when two docs changes merge in either order.

LINT2 (25 December 2026): the site is rendered twice, with client registration off and on (production runs with it on,
and some docs pages exist only then), each in its own process, side by side, so the two take the time of one.
"""
from __future__ import annotations

import ast
import html as _html
import json
import logging
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plain_words  # noqa: E402  (tools/plain_words.py)
TEMPLATES = ROOT / "fabric_backend" / "page_templates"
DOCS = ROOT / "docs"
SITE_HOSTS = ("krusgraph.com", "www.krusgraph.com")
PRODUCT = "Krusgraph"                                       # the name the lint's site is rendered with
# this lint and its tests name what the docs must not
SELF = {"docs_lint.py", "test_docs4_docs_lint.py", "test_lint2_docs_lint.py"}

# ------------------------------------------------------------------ allowlist ---------------------------------------
# (check, file relative to the repository, a regex the finding's message or line must match, the reason). Every entry
# must match at least one finding, or the lint fails with "unused allowlist entry".
ALLOW: list[tuple[str, str, str, str]] = [
    # --- banned words: uses that are not the claim the rule bans -------------------------------------------------
    ("banned", "fabric_backend/page_templates/DOCS.md", r"not affiliated with, endorsed by",
     "The independence disclaimer denies an endorsement; the rule bans claiming one."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"cost = 1/certainty",
     "A graph term: the edge weight in Dijkstra's algorithm, not a cost claim."),
    ("banned", "fabric_backend/page_templates/ALGORITHMS.md", r"\bcost\b",
     "MATH1: a graph term, the cost of an edge, c(e) = 1/w(e) in Dijkstra's algorithm (graphs.py's field \"cost\"); no price or saving claim."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"cost running away",
     "Names a signal the monitor watches, not a saving claim. Audit DOCS4-14 suggests 'capacity use running away'."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"proven (grain|keys)|are proven",
     "'proven' here means counted against the rows; reword to 'checked' needs the founder's eye on DOCS.md. Audit DOCS4-08."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"Partner API key|partner API key",
     "Quotes Monitor ERP's own name for its API key, not a partnership claim."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"^partner, and Krusgraph takes over",
     "A Monitor ERP partner does the export; a third party's partner, not Krusgraph's. Audit DOCS4-14."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"claims? (a speed, a saving|no saving)|^saving and no speed",
     "A denial: the page says it claims no saving, as ROUND-RULES asks."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"watching freshness, usage and cost",
     "'The direction' (planned) names what a later monitor would watch; no cost claim. Audit DOCS4-14."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"the business partner `BUT000`",
     "SAP's own name for the business-partner table BUT000."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"Together with Krusgraph Connect below",
     "Plain English for 'along with'; it names no other party."),
    ("banned", "fabric_backend/page_templates/blog/sap-sales-tables-in-fabric.md", r"both together with MANDT",
     "Plain English: two key columns together with MANDT; no party named."),
    ("banned", "fabric_backend/page_templates/support.html", r"together with the tool",
     "Plain English for 'along with'; no party named."),
    ("banned", "fabric_backend/page_templates/cookies.html", r"load them faster next time",
     "Describes the browser cache, not a speed claim about Krusgraph."),
    ("banned", "fabric_backend/page_templates/it.html", r"Microsoft AI Cloud Partner Program",
     "The programme's proper name in the company facts. The founder to confirm the membership is current (audit DOCS4-10)."),
    ("banned", "fabric_backend/page_templates/partners.html", r"Sign-in for partners is not wired yet",
     "Shown only with PARTNER_SIGNIN=1, an operator flag that is off in production. Audit DOCS4-14."),
    ("banned", "fabric_backend/page_templates/partners.html", r"not a partner programme",
     "A denial of a partner programme; the rule bans claiming one."),
    ("banned", "fabric_backend/page_templates/WORKLOAD-ATTESTATION.md", r"integrated with the market place",
     "Quotes Microsoft's attestation checklist line verbatim; not Krusgraph's claim."),

    # --- LINT2 (25 December 2026): the words QA3 read by hand and this list had not. Three kinds: a denial, another
    # party's word, and plain English that claims nothing; then the true hits that wait for a decision, each with who
    # decides. A banned-word entry excuses the word only where its regex matches around that word.
    # a denial: the page says that something is NOT verified or validated
    ("banned", "fabric_backend/page_templates/DOCS.md", r"\bnot (?:yet |been )?verified\b",
     "A denial: the page says what has not been verified (by us, or against data)."),
    ("banned", "fabric_backend/page_templates/demo_local.html", r"never a verified fact", "A denial: a suggestion is a question, never a verified fact."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"not (?:been )?validated by",
     "Fabric's own name for its tenant setting (workloads not validated by Microsoft), and the statement that Microsoft "
     "has not validated the workload."),
    ("banned", "fabric_backend/page_templates/pilot_fabric.html", r"not (?:been )?validated by Microsoft",
     "Fabric's own name for its tenant setting, and the statement that Microsoft has not validated the workload."),
    # a state name of a tool, or another party's word or status
    ("banned", "fabric_backend/page_templates/DOCS.md", r"verified, differs, or not checked|never \"verified\" for what it could not read",
     "verify_build's three state names and its rule for the first; WORD1 and WORD2 (KRUSGRAPH_PLAIN_STATES) decide the name."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"Microsoft's status: (?:the data agent is )?GA|Copilot Chat as GA|\| (?:The data agent: )?GA \|",
     "Microsoft's own release status of a Microsoft feature, as Learn states it; no status of Krusgraph."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"generally available in Fabric since",
     "Fabric's release status of materialized lake views, no status of Krusgraph; QA3 did not re-read it on Learn (its list, 9)."),
    ("banned", "fabric_backend/page_templates/TRUST.md", r"Verified publisher Kruse Consulting AB",
     "Microsoft Entra's name for the status (publisher verification); the row says what it does and does not confirm."),
    ("banned", "fabric_backend/page_templates/it.html", r"Verified publisher: Kruse Consulting AB",
     "Microsoft Entra's name for the status (publisher verification) in the company facts."),
    ("banned", "fabric_backend/page_templates/TRUST.md", r"Tokens are validated per tenant",
     "A step of the sign-in: a token's signature and tenant are checked; no claim that Krusgraph is validated."),
    ("banned", "fabric_backend/page_templates/WORKLOAD-ATTESTATION.md", r"The service works with limitations|English is the only supported language",
     "Two lines of Microsoft's attestation checklist, quoted verbatim; not Krusgraph's claim."),
    # plain English, no claim
    ("banned", "fabric_backend/page_templates/DOCS.md", r"than the only one that exists|the default and the only mode",
     "Says there is one schema spelling, and one mode; no comparison with another product."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"same official identifier", "A VAT or organisation number: an identifier an authority issued."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"how my team works with data engineering|anyone who works with data",
     "A user's quote: 'works with' as in 'does this work', no claim that two products fit."),
    ("banned", "fabric_backend/page_templates/LOCAL.md", r"is the only tool that writes", "Counts the local server's writing tools: one; no comparison with another product."),
    ("banned", "fabric_backend/page_templates/blog/fabric-totals-double-after-join.md", r"The only visible clue", "Plain English: one clue in a query result; no claim about Krusgraph."),
    ("banned", "fabric_backend/page_templates/cookies.html", r"The only cookies are on the sign-in pages", "Says where the site sets cookies; no comparison with another product."),
    # true hits, not reworded in LINT2 (it changes no page text): who decides
    ("banned", "fabric_backend/page_templates/DOCS.md", r"we can now build in an afternoon",
     "A time claim inside a user's quote on /docs/get-started; the founder decides whether the quote stays (QA3's list, 2)."),
    ("banned", "fabric_backend/page_templates/DOCS.md", r"A validated decision is one you can follow back",
     "A banned word used as a term, defined on /docs/why/business-first as traceable; the founder decides (QA3's list, 4)."),
    ("banned", "fabric_backend/page_templates/blog/synthetic-shop-sample-walkthrough.md", r"The quickest way to see what",
     "A speed word about the reader's route to the sample, not about the product; the founder decides the reword (found by LINT2)."),
    ("banned", "fabric_backend/page_templates/terms.html", r"used only to say what \{\{PRODUCT\}\} works with",
     "'works with' on a legal page, which a round may not change; the founder decides (found by LINT2, next to WORDS1's pages)."),

    # --- BANNED1 (26 December 2026): the words the list gained, and the captions and diagrams it now reads ---------
    ("banned", "fabric_backend/page_templates/DOCS.md", r"never sets an endorsement|endorsement: never set by",
     "Fabric's own name for item endorsement (Promoted, Certified), in a denial: publish_catalog never sets one."),
    ("banned", "fabric_backend/page_templates/DOCS.md",
     r"filter on endorsement|Endorsement has three badges|\[Endorsement\]\(https://learn\.microsoft\.com/",
     "MESH1: Fabric's own name for the badges people set on their items, described from Microsoft Learn; no claim about Krusgraph."),
    ("banned", "fabric_backend/page_templates/TRUST.md", r"claims a certification, an audit or a partnership",
     "A denial: the page claims no partnership with Microsoft or anyone else."),
    # a denial, in a diagram or a caption
    ("banned", "fabric_backend/static/media/krusgraph-cj-route.en.vtt", r"\bnot (?:yet |been )?verified\b",
     "A denial: the film says what is not verified, and its captions follow the voice."),
    ("banned", "fabric_backend/static/media/krusgraph-measure-killer.en.vtt", r"with the maker of Measure Killer",
     "A denial of affiliation that names the other product's maker; no claim about Krusgraph."),
    # another party's word
    ("banned", "fabric_backend/static/media/krusgraph-business-process-solutions-explained.en.vtt", r"open mirroring, where a partner",
     "Microsoft's open mirroring partners (Learn's own word for the third-party tools); no partnership of Krusgraph."),
    *[("banned", f"fabric_backend/static/{f}", r"\bcost (?:center|running away)\b",
       "SAP's cost center, or the signal the monitor watches (the same use as DOCS.md's 'cost running away'); no cost claim.")
      for f in ("media/krusgraph-business-process-solutions-explained.en.vtt", "heading-sketch-loop.svg",
                "heading-sketch-loop-portrait.svg")],
    # verify_build's state name "verified": a separate decision for the founder (WORD1, WORD2), not this round
    *[("banned", f"fabric_backend/static/media/{f}", r"created live and verified|^verified, differs,|Never verified for",
       "verify_build's state name 'verified' (and its rule for it) as the film says it; WORD1 and WORD2 decide the name.")
      for f in ("krusgraph-docs-apis-through-mcp.en.vtt", "krusgraph-docs-why-a-graph.en.vtt",
                "krusgraph-docs-verify-what-was-built.en.vtt")],
    # true hits in a film's narration or a diagram, not changed here: the caption must say what the voice says, and the
    # diagram what DOCS.md says, so the founder decides the film or the term
    ("banned", "fabric_backend/static/media/krusgraph-cj-route.en.vtt", r"Joule works with",
     "SAP's claim about Joule, said in the film's narration and denied in the next caption; re-cutting the film is the "
     "founder's decision (found by BANNED1)."),
    ("banned", "fabric_backend/static/media/krusgraph-vision-less-waste.en.vtt", r"Every one of them costs capacity",
     "The vision film's narration on the cost of unused items; the founder decides the film (found by BANNED1)."),
    ("banned", "fabric_backend/static/media/krusgraph-vision-purpose.en.vtt", r"not hallucinations",
     "The vision film's narration; the founder decides the film (found by BANNED1)."),
    *[("banned", f"fabric_backend/static/{f}", r"A validated decision is one you can trace",
       "The same term as DOCS.md's /docs/why/business-first, drawn in its diagram; the founder decides (QA3's list, 4).")
      for f in ("business-first-simple-trace.svg", "business-first-simple-trace-portrait.svg")],

    # --- tools: names that are not this server's tools, on purpose ------------------------------------------------
    ("tools", "fabric_backend/page_templates/DOCS.md", r"^\| `create_drift_monitor` \|.*`plan_id`",
     "An argument of create_drift_monitor in the tool table's Arguments column (DOCS3), not a tool name."),
    ("tools", "docs/LANDSCAPE.md", r".",
     "The competitor landscape quotes other products' tool names (validate_sql, list_metrics, create_entity, ...)."),

    ("tools", "examples/graph_map_measure/README.md", r"`plan_summary_parts_chars`",
     "Two keys of the measurement's results.json, which the line names; not tools."),
    ("kinds", "examples/agent_benchmark/README.md", r"`(?:multi_hop|ambiguous_column|amount_definition|single_table|keyless_table)`",
     "The benchmark's own kinds of question; not error kinds."),

    ("tools", "docs/LIFECYCLE-DESIGN.md", r"`propose_update`",
     "A design for a future agent tool (planned, no date); the shipped tool is propose_change."),
    ("tools", "docs/DATA-ARCHITECTURE-SKILL.md", r"`skill_draft`", "A planned version-2 file name; the line says it is not built."),

    # --- kinds: a kind a design proposes -----------------------------------------------------------------------------
    ("kinds", "docs/DOMAINS-DESIGN.md", r"`kind: needs_approval`",
     "A design: the answer an approval step would give (not built); the line contrasts it with today's behaviour."),

    # --- env: variables named on purpose that the code does not read ---------------------------------------------
    ("env", "docs/CLIENT-REGISTRATION.md", r"KRUSGRAPH_DCR", "History: the line says the setting was removed."),
    ("env", "docs/REVIEW-2026-12-04.md", r"KRUSGRAPH_DEMO_CAPACITY_TENANT",
     "Review finding S2 proposes it as a fix (not built, the maintainer's decision); the line says 'a new setting'."),
    ("env", "docs/SCOPE-REVIEW.md", r"KRUSGRAPH_TOOLS",
     "A dated review's proposal ('would go'); it shipped as KRUSGRAPH_ADVANCED_TOOLS (SM4)."),

    # --- rules: DOCS3 (22 December 2026) replaced every "K0–K5, R0–R5" with the name rules (K0–K5, R0–R4) where the text
    # speaks of names, or with every rule (K0–K6, R0–R6) where it speaks of the rule a plan carries. Audit DOCS4-03 closed.

    # --- this round's audit quotes the errors it reports --------------------------------------------------------------
    *[(c, "docs/DOCS-AUDIT-2026-12-04.md", r".", "The DOCS4 audit quotes the wrong names, ranges and links it reports.")
      for c in ("tools", "env", "rules", "links")],

    # --- status: a Status column that is not the hosted tool's status ----------------------------------------------
    ("status", "docs/DATABRICKS.md", r".",
     "The table's Status is the tool's status on Databricks (the local server), not the hosted tool_status."),
    ("tools", "fabric_backend/page_templates/TOOL_EXAMPLES.md", r"^Also in the answer: ",
     "EXAMPLES1: the keys of a tool's answer as the tool returned them (tools/tool_examples.py), `join_counts` among them; not tool names."),
    ("banned", "fabric_backend/page_templates/SAP_PACK_TABLE.md", r"\b[Pp]artners?\b",
     "SAPDOC1: SAP's business partner and partner functions (BUT000, VBPA), as the SAP pack's files name its tables and links "
     "(tools/sap_pack_table.py); no partnership of Krusgraph."),
    ("banned", "fabric_backend/page_templates/SAP_PACK_TABLE.md", r"\b[Cc]ost (?:and profit )?centers?\b",
     "SAPDOC1: SAP's cost center (CSKS), a table of the SAP pack's finance part; no cost claim."),
    ("status", "docs/SNOWFLAKE.md", r".",
     "The table's Status is the tool's status on Snowflake (the local server, PLAT1), not the hosted tool_status."),
]

# LINT2: the banned words that only a rendered page has, in text that Python writes (fabric_backend/*.py) or fills in.
# (a regex over the page's path, a regex over the page's prose, the reason). A banned word inside a match of the second,
# on a page the first matches, is not reported. An entry that excuses nothing in either mode is printed as "unused".
RENDERED_ALLOW: list[tuple[str, str, str]] = [
    # --- a denial ------------------------------------------------------------------------------------------------------
    # --- another party's word, or a word of the data --------------------------------------------------------------------
    (r"^/(?:sources|sap)\b", r"\bpartners?\b",
     "A partner in the data: SAP's business partner and partner functions (BUT000, VBPA) and the 'partner roles' level of "
     "a Salesforce or Dynamics 365 table; no partnership of Krusgraph."),
    (r"^/docs(?:\.md|/concepts/sap-ecc-to-s4hana(?:\.md)?)$", r"\bbusiness partners?\b",
     "SAPMIG1: SAP's business partner, the record that stands for a customer or a supplier in SAP S/4HANA, as SAP's "
     "Simplification List names it; no partnership of Krusgraph."),
    (r"^/sources\b", r"\bcost (?:and profit )?centers?\b", "SAP's cost center (CSKS), a table of the finance pack; no cost claim."),
    (r"^/docs(?:\.md|/concepts/mathematics(?:\.md)?)$", r"\bcost\b",
     "MATH1: a graph term, the cost of an edge, c(e) = 1/w(e) (the same use as ALGORITHMS.md's entry above); no price or saving claim."),
    (r"^/(?:choose|ways)\b", r"workloads not validated by Microsoft", "Fabric's own name for its tenant setting."),
    (r"^/(?:it|privacy)(?:\.md)?$", r"not kept: validated and exchanged",
     "What happens to a token: its signature is checked and it is dropped; no claim that Krusgraph is validated."),
    # --- plain English, no claim ----------------------------------------------------------------------------------------
    (r"^/sources\b", r"\ban official identifier\b", "A VAT or organisation number: an identifier an authority issued (rule M1)."),
    (r"^/choose(?:\.md)?$", r"your Azure costs are yours",
     "Says who pays for the reader's own Azure resources when they host the code; no saving claim and no amount."),
    # --- BANNED1: the attributes and the head that the rendered check now reads ------------------------------------------
    (r"^/sources/dynamics365$", r"CURRENTCOMPANY\$[^|]*",
     "A Dynamics 365 Business Central table name (CURRENTCOMPANY$Cash Flow Forecast Entry$...) in a title attribute; no price."),
    (r"^/(?:llms\.txt|docs\.md|docs/reference/tools(?:\.md)?)$", r"never endorses|deletes or endorses",
     "A denial: publish_catalog never endorses an item (Fabric's item endorsement); tool_status.py and discovery.py write it."),
    # --- true hits in text that Python writes, not reworded in LINT2: who decides -----------------------------------------
    (r"^/docs/krusgraph-for-fabric/next-steps-with-other-workloads", r"fits what was proven",
     "'proven' as counted against the rows, in the page's lead (offering.py); with DOCS.md's four, the founder decides (DOCS4-08)."),
    (r"^/llms\.txt$", r"each proven data product",
     "'proven' as counted against the rows, in publish_catalog's line of /llms.txt; the founder decides, with DOCS4-08."),
    (r"^/llms\.txt$", r"; verified \d+ \w+ 20\d\d\)",
     "The date the registry listing was last read, written as 'verified'; the founder decides the reword (found by LINT2)."),
    (r"^/start(?:\.md)?$", r"Or in one click:",
     "The install links of Cursor and VS Code on /start: a literal click, and a banned word; the founder decides (found by LINT2)."),
]

# The words ROUND-RULES bans in public text ("Truthfulness"). "saves" is a saving claim; the verb "save" (a button,
# "save it as a PDF") is not on the list.
BANNED = [r"nothing leaves Fabric", r"never reads rows", r"hallucinat\w*", r"\bsafer\b", r"\bpartners?\b", r"\bcertified\b",
          r"\bendorsed\b", r"generally available", r"\bproven\b", r"integrated with", r"together with", r"\bmakers?\b",
          r"\bfaster\b", r"\bsaves\b", r"\bsavings?\b", r"\bcosts?\b",
          r"(?:€|\$|£)\s?\d", r"\b\d[\d  ,.]*\s?(?:€|EUR|USD|SEK|kr\b|kronor)",
          # LINT2 (25 December 2026): the rest of the round rules' list, as QA3 read it by hand. Time, speed and saving
          # claims are whole phrases: a bare "time", "minutes" or "seconds" is a unit far more often than a claim
          # ("retry_after in seconds"), so those need the words that make them one ("in a few seconds").
          r"\bfastest\b", r"\bquick(?:er|est)\b", r"\b(?:in|within) (?:just |only |a few |mere |under \w+ )?minutes\b",
          r"\b(?:in|within) (?:just|only|a few|mere) (?:seconds|hours|days)\b", r"\bin no time\b",
          r"\bsav(?:e|ed|ing) (?:you |us |them |your team |a lot of |much |more )?time\b", r"\btime[- ]savers?\b",
          r"\ban afternoon\b", r"\bworks with\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless(?:ly)?\b",
          r"\bone[- ]click\b", r"\bself-learning\b", r"\bstores nothing\b", r"\bverified\b", r"\bofficial(?:ly)?\b",
          # "GA" in capitals is the status word; in lower case it is no word of the site. The rule bans it for Krusgraph:
          # another party's status of its own feature is an ALLOW entry that says whose.
          r"\b(?-i:GA)\b",
          # BANNED1 (26 December 2026): the forms of the words above that slipped past them ("partnership", "endorsement",
          # "integrates with"), and the time and speed claims in hours, days or weeks. A bare "hours" is a unit (a refund
          # within the first 72 hours, the hours a use case bills), so only the phrases that make it a claim are here.
          r"\bpartnerships?\b", r"\bendorse(?:s|ments?)\b", r"\bintegrates with\b", r"\bspeeds? up\b",
          r"\b(?:in|within) hours\b", r"\bhours of (?:manual |tedious )?work\b",
          r"\b(?:hours|minutes),? not (?:days|weeks|months)\b", r"\bfrom (?:days|weeks|months) to (?:hours|minutes)\b",
          r"\bsav(?:e|ed|ing) (?:you |your team |the team |us |them )?(?:hours|days|weeks)\b"]
_BANNED_ANY = re.compile("|".join(f"(?:{b})" for b in BANNED), re.I)
_BANNED_PHRASES = [b for b in BANNED if " " in b]              # the ones a line break can split
# A bare "safer": the rule bans it without a comparison; the regex above flags every use, an ALLOW entry can keep one.

# Statements that were true once and are known to be false now: (phrase, since when and the source). Checked on every
# rendered site page, so text from Python (offering.py, tenant_settings.py) is covered as well as the templates.
RETIRED = [
    (r"until (?:Microsoft registers (?:the|its) name|the name (?:Krusgraph\.Modeler )?is registered)"
     r"|before the name is registered|after registration,? (?:we publish|because)",
     "the name Krusgraph.Modeler was registered on 3 December 2026 (docs/WORKLOAD-PUBLISH.md, docs/MODELER-GO-LIVE.md)"),
]

TOOL_VERBS = ("create", "list", "validate", "describe", "query", "suggest", "analyze", "compare", "export", "verify",
              "publish", "propose", "apply", "record", "review", "plan", "sample", "start", "match", "sweep", "join",
              "lineage")
STATUS_WORDS = r"(experimental|draft only|draft|tested end to end|tried live|planned|created live|available when enabled by the operator)"


@dataclass
class Finding:
    check: str
    file: str
    line: int
    message: str
    text: str = ""

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: [{self.check}] {self.message}"


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def site_files() -> list[Path]:
    return sorted([p for p in TEMPLATES.iterdir() if p.suffix in {".md", ".html"}]
                  + list((TEMPLATES / "blog").glob("*.md")))                    # BLOG1: the blog's posts


def doc_files() -> list[Path]:
    return sorted(DOCS.glob("*.md"))


def doc_link_files() -> list[Path]:
    """LINKCHK1: the files whose links are checked, docs/*.md and the Markdown in docs/'s folders (docs/design/...,
    docs/spikes/...). DOCTRUE1: and README, INSTALL, AGENTS, the examples, the plugin and the skills."""
    return doc_files() + front_files()


def front_files() -> list[Path]:
    """DOCTRUE1: the Markdown a reader meets outside docs/*.md and the site: README, INSTALL, AGENTS, the folders under
    docs/, the examples, the plugin, the skills and the workload's README."""
    named = [ROOT / n for n in ("README.md", "INSTALL.md", "AGENTS.md", "workload/README.md")]
    globbed = [p for pattern in ("examples/**/*.md", "plugin/**/*.md", "fabric_backend/skills/**/*.md")
               for p in ROOT.glob(pattern) if "node_modules" not in p.parts]
    return sorted({p for p in named if p.is_file()} | set(globbed) | {p for p in DOCS.rglob("*.md") if p.parent != DOCS})


def text_files() -> list[Path]:
    """Every file the checks of names read: the site's templates, docs/*.md and front_files()."""
    return site_files() + doc_files() + front_files()


def lines(p: Path) -> list[str]:
    return p.read_text(encoding="utf-8").splitlines()


def code_text() -> str:
    """Everything the code, the tests and the deployment read, for 'does the code know this name' checks."""
    parts = []
    for base in ("fabric_backend", "tools", "tests", "deploy", "workload", ".github", "contrib", "plugin"):
        d = ROOT / base
        if not d.exists():
            continue
        for p in d.rglob("*"):
            if "node_modules" in p.parts or "__pycache__" in p.parts or not p.is_file() or p.name in SELF:
                continue
            if p.suffix in {".py", ".ts", ".tsx", ".js", ".mjs", ".bicep", ".sh", ".yml", ".yaml", ".json", ".ps1", ".toml"}:
                parts.append(p.read_text(encoding="utf-8", errors="replace"))
    for f in ("Dockerfile", "pyproject.toml"):
        if (ROOT / f).exists():
            parts.append((ROOT / f).read_text(encoding="utf-8"))
    return "\n".join(parts)


# ------------------------------------------------------------------ registry ----------------------------------------

def tool_registry() -> set[str]:
    """Every MCP tool: functions registered with mcp.tool or mcp_server._tool, the conditional `x = mcp.tool(...)(x)`,
    and tool_status.STATUS."""
    names: set[str] = set()
    for f in ("fabric_backend/server.py", "fabric_backend/mcp_server.py"):
        tree = ast.parse((ROOT / f).read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if any(ast.unparse(d).startswith(("mcp.tool", "_tool(")) for d in n.decorator_list):
                    names.add(n.name)
            elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) \
                    and ast.unparse(n.value.func).startswith("mcp.tool(") and isinstance(n.targets[0], ast.Name):
                names.add(n.targets[0].id)
    from fabric_backend import tool_status
    return names | set(tool_status.STATUS)


def error_kinds() -> set[str]:
    """The kinds the code knows: errors.HINTS, and every lower-case string literal in fabric_backend/ and the workload's
    source (a kind is a dict key, a comparison or a "kind" value; any of them counts as existing in code)."""
    from fabric_backend import errors
    found = set(errors.HINTS)
    for base, pats in (("fabric_backend", ("*.py",)), ("workload", ("*.ts", "*.tsx", "*.js"))):
        for pat in pats:
            for f in (ROOT / base).rglob(pat):
                if "node_modules" in f.parts:
                    continue
                found |= set(re.findall(r"""["']([a-z][a-z0-9_]*)["']""", f.read_text(encoding="utf-8", errors="replace")))
    return found


def identifiers(code: str) -> set[str]:
    return set(re.findall(r"\b[a-z_][a-z0-9_]*\b", code))


# ------------------------------------------------------------------ checks: source files ---------------------------

def _tool_like(name: str) -> bool:
    return name.split("_")[0] in TOOL_VERBS or name.endswith("_draft")


def check_tools(registry: set[str], idents: set[str]) -> list[Finding]:
    out = []
    for p in text_files():
        site = p.parent == TEMPLATES
        for i, ln in enumerate(lines(p), 1):
            for m in re.finditer(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)(?:\([^`]*\))?`", ln):
                name = m.group(1)
                if name in registry or not _tool_like(name):
                    continue
                if not site and name in idents:
                    continue                    # docs/*.md name functions and columns of the code too
                out.append(Finding("tools", rel(p), i, f"`{name}` is not a tool of the server"
                                   + ("" if site else " and not a name in the code"), ln))
    return out


def check_kinds(kinds: set[str]) -> list[Finding]:
    out = []
    for p in text_files():
        in_kind_table = False
        for i, ln in enumerate(lines(p), 1):
            named = re.findall(r"`kind:\s*([a-z_]+)`|\bkind\s+`([a-z_]+)`|`kind`\s*`([a-z_]+)`", ln)
            names = [a or b or c for a, b, c in named]
            if ln.startswith("|"):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if cells and cells[0] in {"`kind`", "kind", "Kind"}:
                    in_kind_table = True
                elif in_kind_table and not re.match(r"^[\s\-:|]+$", ln):
                    names += re.findall(r"^`([a-z_]+)`$", cells[0]) or re.findall(r"`([a-z_]+)`", cells[0]) if cells else []
            else:
                in_kind_table = False
            for k in names:
                if k not in kinds:
                    out.append(Finding("kinds", rel(p), i, f"error kind `{k}` is not in the code", ln))
    return out


def check_env(code: str) -> list[Finding]:
    known = set(re.findall(r"KRUSGRAPH_[A-Z0-9_]*[A-Z0-9]", code)) | set(re.findall(r"KRUSGRAPH_[A-Z0-9_]+_", code))
    out = []
    for p in text_files():
        for i, ln in enumerate(lines(p), 1):
            for m in re.finditer(r"KRUSGRAPH_[A-Z0-9_]+(\*)?", ln):
                v = m.group(0).rstrip("*")
                prefix = bool(m.group(1)) or v.endswith("_")
                ok = any(k.startswith(v) for k in known) if prefix else v in known
                if not ok:
                    out.append(Finding("env", rel(p), i, f"{v}{'*' if prefix else ''} is not read anywhere in the code", ln))
    return out


def check_status(registry: set[str]) -> list[Finding]:
    from fabric_backend import tool_status as ts

    def accepted(t: str) -> set[str]:
        if t not in ts.STATUS:
            return set()
        forms = {ts.word(t), ts.short(t), ts.plain(t), ts.label(t)}
        return {f.lower() for f in forms if f}

    def ok(t: str, word: str) -> bool:
        w = word.lower().strip()
        return any(f == w or f.startswith(w) for f in accepted(t))

    out = []
    for p in text_files():
        status_col = None
        for i, ln in enumerate(lines(p), 1):
            pairs = re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`,? (?:\(|is |stays |remains )" + STATUS_WORDS + r"\b", ln, flags=re.I)
            if ln.startswith("|"):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if "Status" in cells and cells[0] in {"Tool", "Tools"}:
                    status_col = cells.index("Status")
                elif status_col is not None and not re.match(r"^[\s\-:|]+$", ln) and len(cells) > status_col:
                    tools = re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", cells[0])
                    cell = cells[status_col]
                    if cell and "{{" not in cell and re.match(STATUS_WORDS, cell, flags=re.I):
                        pairs += [(t, cell) for t in tools]
            else:
                status_col = None
            for t, w in pairs:
                if t in ts.STATUS and not ok(t, w):
                    out.append(Finding("status", rel(p), i, f"`{t}` is called '{w}', tool_status says '{ts.word(t)}' "
                                       f"(on a visitor page: '{ts.plain(t) or 'no qualifier'}')", ln))
    return out


def rule_ranges() -> tuple[set[str], set[str]]:
    """The two honest ranges of the engine's rules (infer.RULES): the name rules only (the rules that need no rows, as
    /check and the local demo run them) and every rule. Each as {"K0–Kn", "R0–Rm"}."""
    from fabric_backend.infer import RULES

    def top(codes, letter):
        return max(int(c[1:]) for c in codes if c.startswith(letter) and c[1:].isdigit())
    names = [c for c, t in RULES.items() if not re.search(r"(?:in|against) the rows", t)]
    every = list(RULES)
    return ({f"K0–K{top(names, 'K')}", f"R0–R{top(names, 'R')}"}, {f"K0–K{top(every, 'K')}", f"R0–R{top(every, 'R')}"})


def check_rule_ranges() -> list[Finding]:
    """A rule range named in public text ("K0–K5, R0–R4") is one of the two honest pairs, never a mix of them."""
    names, every = rule_ranges()
    out = []
    for p in text_files():
        for i, ln in enumerate(lines(p), 1):
            said = {m.replace("-", "–") for m in re.findall(r"\b[KR]0[–-][KR]\d\b", ln)}
            if said and not (said <= names or said <= every):
                out.append(Finding("rules", rel(p), i, f"rule range {', '.join(sorted(said))} is neither the name rules "
                                   f"({', '.join(sorted(names))}) nor every rule ({', '.join(sorted(every))}) of infer.RULES", ln))
    return out


_REPO = r"git\+https://github\.com/Krusmaster/fabric-backend"
# (what the line asks pip for, why it fails). The package is not on PyPI (docs/PUBLISHING.md).
NOT_INSTALLABLE = [
    (re.compile(r"pip install (?:-U |--upgrade |--quiet )?[\"']?fabric-backend(?:\[[a-z0-9,\-]+\])?[\"']?(?=$|[\s`),.;&])(?!\s*@)"),
     "the package is not on PyPI: name the repository, \"fabric-backend[extra] @ git+https://github.com/Krusmaster/fabric-backend\""),
    (re.compile(_REPO + r"(?:\.git)?(?:@[\w.\-]+)?\["),
     "pip reads no [extra] after a git address: write \"fabric-backend[extra] @ git+https://github.com/Krusmaster/fabric-backend\""),
]


def check_install() -> list[Finding]:
    """DOCTRUE1: an install line of this package is one pip can follow, in the docs and in the code's own hints."""
    out = []
    for p in text_files() + sorted((ROOT / "fabric_backend").rglob("*.py")):
        for i, ln in enumerate(lines(p), 1):
            for rx, why in NOT_INSTALLABLE:
                if rx.search(ln):
                    out.append(Finding("install", rel(p), i, why, ln))
    return out


def _prose(ln: str, html_file: bool) -> str:
    s = re.sub(r"`[^`]*`", " ", ln)                              # inline code: names, not prose
    if not html_file and "$" in s:                               # MATH1: an inline formula ($13 = 8 + 2 + 1 + 2$), not a price;
        from fabric_backend.math_render import INLINE            # GitHub's rule, so "5 $ and 6 $" stays prose
        s = INLINE.sub(lambda m: m.group(0) if m.group(1) else " ", s)
    s = re.sub(r"\]\([^)]*\)", "]", s)                           # Markdown link targets
    if html_file:
        s = re.sub(r"<[^>]*>", " ", s)                           # tags and their attributes
    return s


_CODE_BLOCK = re.compile(r"<!--.*?-->|<(script|style|pre|code)\b[^>]*>.*?</\1\s*>", re.S | re.I)


def _blank(m: re.Match) -> str:
    return " " + "\n" * m.group(0).count("\n")                  # the text goes, the line numbers stay


def prose_lines(p: Path) -> list[str]:
    """LINT2: the prose of a template, line by line (the same line numbers as the file). Code is not prose: a fenced
    block and inline code in Markdown, and <code>, <pre>, <script>, <style> and a comment in either, over any number
    of lines."""
    html_file = p.suffix == ".html"
    ls = lines(p)
    if not html_file:
        fence = ""
        for i, ln in enumerate(ls):
            m = re.match(r"\s*(```+|~~~+)", ln)
            if fence:
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not ln.strip().strip("`~"):
                    fence = ""
                ls[i] = ""
            elif m:
                fence = m.group(1)
                ls[i] = ""
            else:
                ls[i] = re.sub(r"`[^`]*`", " ", ln)              # before the block rule: `<pre>` in backticks opens nothing
    text = _CODE_BLOCK.sub(_blank, "\n".join(ls))
    if html_file:
        text = re.sub(r"<[^>]*>", _blank, text)                  # a tag and its attributes, also over two lines
    out = [_prose(ln, html_file) for ln in text.split("\n")]
    return out + [""] * (len(ls) - len(out))


def media_files() -> list[Path]:
    """BANNED1: the public text the site serves outside the templates: the captions of its films (.vtt) and the words
    drawn in its diagrams (.svg), under fabric_backend/static."""
    static = ROOT / "fabric_backend" / "static"
    return sorted(p for p in static.rglob("*") if p.suffix in {".vtt", ".svg"} and "fonts" not in p.parts
                  and "katex" not in p.parts) if static.exists() else []


_CUE = re.compile(r"^(?:WEBVTT\b.*|NOTE\b.*|STYLE|REGION|\d+|[\d:.]+ --> [\d:.]+.*)$")


def media_prose_lines(p: Path) -> list[str]:
    """The words a reader reads in a caption file (not its cue numbers, timings or notes) or a diagram (the text of
    <text>, <tspan>, <title> and <desc>), line by line (the file's line numbers)."""
    out = []
    for ln in lines(p):
        if p.suffix == ".vtt":
            out.append("" if _CUE.match(ln.strip()) else _html.unescape(re.sub(r"<[^>]+>", " ", ln)))
        else:
            out.append(_html.unescape(" ".join(re.findall(r"<(?:text|tspan|title|desc)\b[^>]*>([^<]*)", ln))))
    return out


def check_banned() -> list[Finding]:
    out = []
    for p in site_files() + media_files():
        raw, prose = lines(p), (media_prose_lines(p) if p.suffix in {".vtt", ".svg"} else prose_lines(p))
        for i, text in enumerate(prose, 1):
            for b in BANNED:
                for m in re.finditer(b, text, flags=re.I):
                    out.append(Finding("banned", rel(p), i, f"banned in public text: '{m.group(0)}'", raw[i - 1]))
            if i < len(prose) and prose[i].strip():              # LINT2: a phrase the line break splits ("works\nwith")
                head = text.rstrip()
                two = head + " " + prose[i].lstrip()
                for b in _BANNED_PHRASES:
                    for m in re.finditer(b, two, flags=re.I):
                        if m.start() < len(head) < m.end():
                            out.append(Finding("banned", rel(p), i, f"banned in public text: '{m.group(0)}'",
                                               raw[i - 1].rstrip() + " " + raw[i].lstrip()))
    return out


# ------------------------------------------------------------------ banned words on the rendered pages (LINT2) -------

def _norm(s: str) -> str:
    """Text as its words only, so a rendered sentence and its template line compare equal whatever the markup."""
    return re.sub(r"[^a-z0-9]+", " ", _html.unescape(s).lower()).strip()


def rendered_prose(body: str, is_html: bool) -> str:
    """What a reader reads on a rendered page, as one line: for HTML, <main> (the whole page when it has none) without
    code, scripts, styles and the menus; for a text page (/llms.txt, /docs.md), the text without its code."""
    if not is_html:
        s = re.sub(r"^\s*(```|~~~).*?^\s*\1[`~]*\s*$", " ", body, flags=re.S | re.M)
        s = re.sub(r"\]\([^)\s]*\)", "]", re.sub(r"`[^`\n]*`", " ", s))
        return re.sub(r"\s+", " ", s)
    m = re.search(r"<main\b.*?</main>", body, flags=re.S | re.I)
    s = re.sub(r"<!--.*?-->|<(script|style|pre|code|nav|template)\b[^>]*>.*?</\1\s*>", " ", m.group(0) if m else body,
               flags=re.S | re.I)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s)))


_META_TEXT = re.compile(r'<meta\b[^>]*\b(?:name|property)="(?:description|og:title|og:description|twitter:title|'
                        r'twitter:description)"[^>]*>', re.I)
_LD_KEYS = {"name", "headline", "alternativeHeadline", "description", "abstract", "text", "about", "disambiguatingDescription"}


def _ld_strings(node, key: str = "") -> list[str]:
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in _ld_strings(v, k)]
    if isinstance(node, list):
        return [s for v in node for s in _ld_strings(v, key)]
    return [node] if isinstance(node, str) and key in _LD_KEYS else []


def rendered_extra(body: str, is_html: bool) -> str:
    """BANNED1: what a page says outside <main>'s prose that a reader or a search result still shows: the title, the
    description and social-card meta tags, the JSON-LD's names and descriptions, the alt, title and aria-label of an
    element, and the footer. Each piece is its own sentence (joined by ' | ')."""
    if not is_html:
        return ""
    parts = re.findall(r"<title\b[^>]*>(.*?)</title>", body, flags=re.S | re.I)
    for m in _META_TEXT.finditer(body):
        c = re.search(r'\bcontent="([^"]*)"', m.group(0))
        parts += [c.group(1)] if c else []
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', body, flags=re.S | re.I):
        try:
            parts += _ld_strings(json.loads(m.group(1)))
        except ValueError:
            pass
    text = re.sub(r"<head\b.*?</head>|<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1\s*>", " ", body, flags=re.S | re.I)
    parts += re.findall(r'\b(?:alt|title|aria-label)="([^"]*)"', text)
    for m in re.finditer(r"<footer\b.*?</footer>", text, flags=re.S | re.I):
        parts.append(re.sub(r"<[^>]+>", " ", m.group(0)))
    parts = [re.sub(r"\s+", " ", _html.unescape(x)).strip() for x in parts]
    return " | ".join(x for x in parts if x)


def json_prose(data) -> str:
    """BANNED1: the sentences of a JSON answer the site serves (/mcp/server-card): every string with a space in it."""
    if isinstance(data, dict):
        return " | ".join(x for v in data.values() if (x := json_prose(v)))
    if isinstance(data, list):
        return " | ".join(x for v in data if (x := json_prose(v)))
    return re.sub(r"\s+", " ", data).strip() if isinstance(data, str) and " " in data.strip() else ""


JSON_PAGES = ("/mcp/server-card",)


Claim = tuple[str, str, int]                 # the banned word, the words around it, where the word starts in them


def rendered_claims(prose: str) -> list[tuple[Claim, tuple[int, int]]]:
    """Every banned word in a page's prose, with the words around it, and its place in the prose."""
    out = []
    for m in _BANNED_ANY.finditer(prose):
        lo = max(0, m.start() - 70)
        raw = prose[lo:m.end() + 70]
        around = raw.strip()
        out.append(((m.group(0), around, m.start() - lo - (len(raw) - len(raw.lstrip()))), m.span()))
    return out


def _snippets(claim: Claim, loose: bool = False) -> list[str]:
    """The word with less and less of its surroundings, as whole words only, then the clause it stands in: the longest
    that a source holds places it. loose: also the word with a word or two on each side, to find a line, not to excuse."""
    word, around, at = claim
    end = at + len(word)
    out = []
    for n in (45, 22, 10) if loose else (45, 22):
        left, right = around[max(0, at - n):at], around[end:end + n]
        if at > n:
            left = left.partition(" ")[2]                        # the cut may be inside a word: drop that word
        if end + n < len(around):
            right = right.rpartition(" ")[0]
        out.append(_norm(left + word + right))
    left, right = re.split(r"[.!?:;|] ", around[:at])[-1], re.split(r"[.!?:;|](?: |$)", around[end:])[0]
    if len(left) + len(right) >= 20:
        out.insert(2, _norm(left + word + right))                # the clause
    for side in (word + around[end:end + 45].rpartition(" ")[0], around[max(0, at - 45):at].partition(" ")[2] + word):
        if len(side) - len(word) >= 30:                          # a heading or a filled-in name on one side only
            out.insert(2, _norm(side))
    return [x for x in dict.fromkeys(out) if x and (len(x.split()) >= 4 or not loose)]


class _Words:
    """A source file as its words only, with the line of every word, to find where a rendered sentence was written."""

    def __init__(self, p: Path, ls: list[str]):
        self.file, self.starts = rel(p), []
        parts, at = [], 1
        for i, ln in enumerate(ls, 1):
            n = _norm(ln)
            if n:
                self.starts.append((at, i))
                parts.append(n)
                at += len(n) + 1
        self.text = " " + " ".join(parts) + " "

    def line(self, snippet: str) -> int:
        at = self.text.find(" " + snippet + " ")
        if at < 0:
            return 0
        line = 0
        for start, i in self.starts:
            if start > at + 1:
                break
            line = i
        return line


def _template_words() -> list[_Words]:
    """The templates' prose as words, with the product's name where the page has it."""
    return [_Words(p, [ln.replace("{{PRODUCT}}", PRODUCT) for ln in prose_lines(p)]) for p in site_files()]


_TEMPLATE_WORDS: list[_Words] = []
_IN_TEMPLATE: dict[Claim, bool] = {}


def in_a_template(claim: Claim) -> bool:
    """True when the prose of a template holds the claim's sentence: check_banned read it there and reports it with
    the file and line, so the rendered page need not report it again."""
    if claim not in _IN_TEMPLATE:
        if not _TEMPLATE_WORDS:
            _TEMPLATE_WORDS.extend(_template_words())
        _IN_TEMPLATE[claim] = any(t.line(x) for x in _snippets(claim) for t in _TEMPLATE_WORDS)
    return _IN_TEMPLATE[claim]


def page_claims(page: str, prose: str) -> list[Claim]:
    """The banned words in a rendered page's prose that are left to report: not in a sentence a template holds, and
    not inside a match of a RENDERED_ALLOW entry for this page (which is then marked as used)."""
    found = [(c, span) for c, span in rendered_claims(prose) if not in_a_template(c)]
    allowed = [(m.span(), n) for n, (where, rx, _why) in enumerate(RENDERED_ALLOW) if found and re.search(where, page)
               for m in re.finditer(rx, prose, flags=re.I)]
    out = []
    for claim, (lo, hi) in found:
        by = [n for (a, b), n in allowed if a < hi and lo < b]
        RENDERED_USED.update(by)
        if not by:
            out.append(claim)
    return out


def locate_claims(claims: dict[Claim, set[str]]) -> list[Finding]:
    """A finding for every banned word that only a rendered page has (Python wrote the sentence, or filled it in). The
    file and line are where fabric_backend/*.py or a template holds the words, when one does; else the page."""
    code: list[_Words] = []
    out = []
    for claim, on in sorted(claims.items()):
        if not code:
            code = [_Words(p, lines(p)) for p in sorted((ROOT / "fabric_backend").glob("*.py"))]
            code += _TEMPLATE_WORDS or _template_words()
        f, ln = "", 0
        for x in _snippets(claim, loose=True):
            f, ln = next(((t.file, t.line(x)) for t in code if t.line(x)), ("", 0))
            if f:
                break
        where = sorted(on)
        out.append(Finding("banned", f or f"<site {where[0]}>", ln, f"banned in public text: '{claim[0]}' (as rendered on "
                           f"{', '.join(where[:3])}: \"{claim[1]}\")", claim[1]))
    return out


def _gh_slug(text: str) -> str:
    t = re.sub(r"<[^>]+>", "", text).strip().lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.replace(" ", "-")


def md_anchors(p: Path) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    fence = False
    for ln in lines(p):
        if ln.startswith("```"):
            fence = not fence
        if fence:
            continue
        m = re.match(r"^#{1,6}\s+(.*?)\s*#*$", ln)
        if m:
            s = _gh_slug(m.group(1))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
    out |= set(re.findall(r'<a (?:name|id)="([^"]+)"', p.read_text(encoding="utf-8")))
    return out


# LINKCHK1: besides [text](target) and ![alt](target), a Markdown file links with a reference definition
# ("[name]: target") and with raw HTML (<a href>, <img src>, <source src>, <video poster>).
_MD_LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
                      r"|^ {0,3}\[[^\]]+\]:\s*<?([^\s>]+)>?"
                      r"|<(?:a|img|source|video|audio|link)\b[^>]*?\s(?:href|src|poster)=\"([^\"]+)\"")


def check_doc_links(client) -> list[Finding]:
    out = []
    cache: dict[str, int] = {}
    for p in doc_link_files():
        fence = False
        for i, ln in enumerate(lines(p), 1):
            if ln.startswith("```"):
                fence = not fence
            if fence:
                continue
            for m in _MD_LINK.finditer(re.sub(r"`[^`]*`", "", ln)):
                target = _html.unescape(next(g for g in m.groups() if g))
                if target.startswith(("mailto:", "tel:")):
                    continue
                if target.startswith(("http://", "https://")):
                    host = target.split("/")[2]
                    if host in SITE_HOSTS and client is not None:
                        path = "/" + target.split("/", 3)[3] if target.count("/") >= 3 else "/"
                        msg = site_link_problem(client, path, cache)
                        if msg:
                            out.append(Finding("links", rel(p), i, f"{target}: {msg}", ln))
                    gh = re.match(r"https://github\.com/Krusmaster/fabric-backend/(?:blob|tree)/main/([^#?]+)", target)
                    if gh and not (ROOT / gh.group(1)).exists():
                        out.append(Finding("links", rel(p), i, f"{target}: no file {gh.group(1)} in the repository", ln))
                    continue
                path, _, frag = target.partition("#")
                if path.startswith("/") and not (ROOT / path.lstrip("/")).exists():
                    if client is not None:              # a site address written as a path (docs/GETTING-STARTED.md)
                        msg = site_link_problem(client, target)
                        if msg:
                            out.append(Finding("links", rel(p), i, f"{target} (a site address): {msg}", ln))
                    continue
                dest = ((ROOT / path.lstrip("/")) if path.startswith("/") else (p.parent / path)).resolve() if path else p
                if path and not dest.exists():
                    out.append(Finding("links", rel(p), i, f"{target}: no such file", ln))
                    continue
                if frag and dest.suffix == ".md" and dest.is_file() and frag.lower() not in md_anchors(dest):
                    out.append(Finding("links", rel(p), i, f"{target}: no heading #{frag} in {dest.name}", ln))
    return out


_REPO_LINK = re.compile(r"(?:https://github\.com/Krusmaster/fabric-backend|\{\{GITHUB\}\})/(?:blob|tree)/main/"
                        r"([A-Za-z0-9_./-]+?)(?:#([A-Za-z0-9_-]+))?(?=[)\s\"'`>\]|<]|$)")


def check_repo_links() -> list[Finding]:
    """DOCS3: every link into this repository's main branch, from a site page, a docs/*.md file or the code that writes
    a page, names a file or folder that exists, and a #fragment on a Markdown file is one of its headings."""
    out = []
    srcs = site_files() + doc_files() + sorted((ROOT / "fabric_backend").glob("*.py"))
    for p in srcs:
        for i, ln in enumerate(lines(p), 1):
            for m in _REPO_LINK.finditer(ln):
                path, frag = m.group(1).rstrip("."), m.group(2)
                dest = ROOT / path
                if not dest.exists():
                    out.append(Finding("links", rel(p), i, f"{m.group(0)}: no file {path} in the repository", ln))
                elif frag and dest.suffix == ".md" and dest.is_file() and frag.lower() not in md_anchors(dest):
                    out.append(Finding("links", rel(p), i, f"{m.group(0)}: no heading #{frag} in {dest.name}", ln))
    return out


# ------------------------------------------------------------------ checks: the rendered site ----------------------

_PAGE_CACHE: dict[str, tuple[int, str, str]] = {}
REGISTRATION = "KRUSGRAPH_CLIENT_REGISTRATION"
SWITCHED = "switches"             # LINKCHK2: client registration on and every switch that adds a block to a public page
MODES = ("", "1", SWITCHED)       # LINT2: client registration off and on; production runs with it on
# LINKCHK2: the third mode turns on, besides client registration, the operator switches that add links or files to the
# public pages, so the links in those blocks are read as the others are: Microsoft Marketplace (/welcome on /start,
# the /marketplace and /welcome pages), match_records (its docs section and tool row), /check's chips (their CSS and
# script), a service notice (on / and /support), the partners' sign-in note, and the switches that only change words
# (activity dates, the row per organisation, log retention, the usage hash, the token sweep's timer), so those pages are
# read for banned words too. With an Entra sign-in, as in production, so /app may be linked and the sign-in pages redirect to Microsoft.
# Invented ids and test values only; nothing reaches Microsoft or Fabric.
SWITCHES = {
    "MCP_PUBLIC_URL": "https://krusgraph.com/mcp", "ENTRA_CLIENT_ID": "cid-123", "ENTRA_CLIENT_SECRET": "lint-only-secret",
    "CONTACT_EMAIL": "hello@krusgraph.test",
    "KRUSGRAPH_REGISTRATION_KEY": "a2tra2tra2tra2tra2tra2tra2tra2tra2tra2tra2s=",     # base64 of 32 times "k", as the tests
    "KRUSGRAPH_REGISTRATION_STORE": "memory",
    "KRUSGRAPH_MARKETPLACE": "1", "KRUSGRAPH_MARKETPLACE_STORE": "memory",
    "KRUSGRAPH_MARKETPLACE_TENANT_ID": "00000000-0000-4000-8000-000000000001",
    "KRUSGRAPH_MARKETPLACE_CLIENT_ID": "00000000-0000-4000-8000-000000000002",
    "KRUSGRAPH_MARKETPLACE_CLIENT_SECRET": "lint-only-secret",
    "KRUSGRAPH_MATCH_RECORDS": "1", "KRUSGRAPH_CHECK_CHIPS": "1", "KRUSGRAPH_CHECK_POSTGRES": "1", "KRUSGRAPH_CHECK_SNOWFLAKE": "1", "KRUSGRAPH_CHECK_DATABRICKS": "1", "KRUSGRAPH_CHECK_MYSQL": "1", "KRUSGRAPH_COLUMN_LINEAGE": "1", "PARTNER_SIGNIN": "1",
    "KRUSGRAPH_CHANGES": "1", "KRUSGRAPH_REPO_HINTS": "1",        # DOCSFIX1: their tools' rows in the tool table link
    "KRUSGRAPH_MIGRATION_TOOLS": "1",                                # MIGHOST1: the same, for migration_plan and migration_compare
    "KRUSGRAPH_INGEST_PLAN": "1", "KRUSGRAPH_SWEEP": "1", "KRUSGRAPH_SWEEP_APPLY": "1",     # SWALL3: the same, for their three tools
    "KRUSGRAPH_SERVICE_NOTICE": "Planned work on the service tonight.",
    "KRUSGRAPH_ACTIVITY_DATES": "1", "KRUSGRAPH_ORG_LOG": "1",
    "KRUSGRAPH_LOG_RETENTION_DAYS": "30", "KRUSGRAPH_USAGE_SALT": "lint-only-salt",
    "KRUSGRAPH_TOKEN_SWEEP_TIMER": "1",
}
SIGN_IN_HOSTS = ("login.microsoftonline.com",)    # LINKCHK2: a link that redirects here is a sign-in; it is not followed
CRAWLED: dict[str, list[str]] = {}          # per mode, the pages the last run read
_MODE = [""]                                # the mode site_findings renders now
RENDERED_USED: set[int] = set()             # the RENDERED_ALLOW entries (by place in the list) the last run needed


def fetch(client, path: str) -> tuple[int, str, str]:
    """(status after redirects, final path, body) for a site path."""
    if path not in _PAGE_CACHE:
        r = client.get(path, follow_redirects=False)
        for _hop in range(10):              # LINKCHK2: redirects followed here, so a sign-in redirect stops at Microsoft
            if not (300 <= r.status_code < 400 and "location" in r.headers):     # any client with a status and headers
                break
            from urllib.parse import urlsplit
            loc = urlsplit(r.headers["location"])
            if loc.hostname in SIGN_IN_HOSTS:
                _PAGE_CACHE[path] = (200, f"https://{loc.hostname}{loc.path}", "")     # the link works; the page is theirs
                return _PAGE_CACHE[path]
            r = client.get(r.headers["location"], follow_redirects=False)
        ctype = r.headers.get("content-type", "")
        _PAGE_CACHE[path] = (r.status_code, r.url.path, r.text if "html" in ctype or "text" in ctype else "")
    return _PAGE_CACHE[path]


def _has_id(body: str, frag: str) -> bool:
    return f'id="{frag}"' in body or f"id='{frag}'" in body or f'name="{frag}"' in body


def site_link_problem(client, href: str, cache: dict | None = None) -> str:
    """'' when the path answers 200 (after redirects) and the fragment is an id there. /docs#x, an address from before
    the docs were split (n86a), counts only when /docs's own anchor map sends x to a page that has the id x."""
    path, _, frag = href.partition("#")
    path = path.split("?")[0] or "/"
    status, final, body = fetch(client, path)
    if status != 200:
        return f"answers HTTP {status}"
    if frag and not _has_id(body, frag):
        if final == "/docs":
            m = re.search(r'<script type="application/json" id="docs-anchors">(.*?)</script>', body, flags=re.S)
            import json
            to = json.loads(m.group(1)).get(frag) if m else None
            if to and fetch(client, to)[0] == 200 and _has_id(fetch(client, to)[2], frag):
                return ""
            return f"no id #{frag} on /docs and no page for it in /docs's anchor map"
        return f"no id #{frag} on {final}"
    return ""


_ATTR_REF = re.compile(r"""\s(href|src|poster|srcset)=(?:"([^"]*)"|'([^']*)')""")
_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)'"\s]+))\s*\)""")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _resolve(ref: str, base: str) -> str:
    """A reference as the site path a browser would ask for: an address on krusgraph.com as its path, a relative one
    against the page (or stylesheet) it is on, a bare #anchor on that page. '' for an outside or a non-HTTP one."""
    from urllib.parse import urljoin
    ref = _html.unescape(ref.strip())
    if not ref or ref.startswith("//") or ref.startswith("{{"):
        return ""
    if ref.startswith("#"):
        return base.split("#")[0] + ref
    if ref.startswith(tuple(f"https://{h}/" for h in SITE_HOSTS)):
        return "/" + ref.split("/", 3)[3]
    if _SCHEME.match(ref):
        return ""
    return ref if ref.startswith("/") else urljoin(base, ref)


def page_refs(body: str, final: str, is_html: bool) -> list[str]:
    """LINKCHK1: every internal reference on a rendered page, as site paths. On an HTML page: href, src, poster and
    each candidate of srcset, in double or single quotes, relative ones resolved against the page, and url(...) in an
    inline style; inside <script> only the double-quoted href and src (as before, so a script's own strings stay
    out). On a Markdown or text page: [text](/path)."""
    if not is_html:
        return [_resolve(m.group(1), final) for m in re.finditer(r"\]\((/[^)\s]*)\)", body)]
    out = [m.group(1) for m in re.finditer(r'\b(?:href|src)="([^"]+)"', body)]
    markup = re.sub(r"<script\b[^>]*>.*?</script>", "", body, flags=re.S | re.I)
    for m in _ATTR_REF.finditer(markup):
        attr, val = m.group(1), m.group(2) if m.group(2) is not None else m.group(3)
        if attr == "srcset":
            out += [part.split()[0] for part in val.split(",") if part.strip()]
        elif m.group(3) is not None or attr == "poster":          # the double-quoted href and src are read above
            out.append(val)
    for m in _CSS_URL.finditer(markup):
        out.append(next(g for g in m.groups() if g is not None))
    return [r for r in (_resolve(x, final) for x in out) if r]


def css_refs(client, sheet: str) -> list[str]:
    """LINKCHK1: the url(...) references of one of the site's stylesheets (fonts, images), resolved against it."""
    status, final, body = fetch(client, sheet)
    if status != 200:
        return []
    return [r for r in (_resolve(next(g for g in m.groups() if g is not None), final) for m in _CSS_URL.finditer(body))
            if r and not r.startswith("data:")]


def _locate(needle: str, files: list[Path]) -> tuple[str, int]:
    """The first file and line that holds the text; a phrase wrapped over two lines is found at its first line."""
    for p in files:
        ls = lines(p)
        for i, ln in enumerate(ls, 1):
            if needle in ln:
                return rel(p), i
        low = needle.lower()
        for i, ln in enumerate(ls, 1):
            two = re.sub(r"\s+", " ", (ln + " " + (ls[i] if i < len(ls) else "")).lower())
            if low in two and low not in re.sub(r"\s+", " ", (ls[i] if i < len(ls) else "").lower()):
                return rel(p), i
    return "", 0


def check_site(client) -> list[Finding]:
    """Crawl the rendered site from the sitemap and every docs page: links, ids, leftover {{VARIABLES}}, alt text."""
    from fabric_backend import pages
    switched = _MODE[0] == SWITCHED
    docs = switched_docs_pages() if switched else [x["path"] for x in pages.docs_pages()]
    start = ["/", "/docs.md", "/llms.txt"] + docs + (list(SWITCH_PAGES) if switched else [])
    sm = client.get("/sitemap.xml").text
    start += [u for u in (re.sub(r"^https?://[^/]+", "", u) or "/" for u in re.findall(r"<loc>([^<]+)</loc>", sm))
              if not (switched and u.startswith("/docs/"))]
    todo, seen = list(dict.fromkeys(start)), set()
    links: dict[str, set[str]] = {}                              # href -> pages it is on
    retired: dict[tuple[str, str], set[str]] = {}
    leftovers: dict[str, set[str]] = {}
    disclaimers: dict[str, set[str]] = {}
    no_alt: dict[str, set[str]] = {}
    claims: dict[Claim, set[str]] = {}
    sheets: set[str] = set()
    while todo:
        page = todo.pop(0)
        if page in seen:
            continue
        seen.add(page)
        status, final, body = fetch(client, page)
        if status != 200 or not body:
            continue
        text_body = re.sub(r"<script\b.*?</script>|<pre\b.*?</pre>|<code\b.*?</code>", "", body, flags=re.S)
        for m in re.finditer(r"\{\{[#/]?[A-Za-z_][A-Za-z0-9_ ]*\}\}", text_body):
            leftovers.setdefault(m.group(0), set()).add(page)
        plain = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", text_body)))
        for rx, why in RETIRED:
            for m in re.finditer(rx, plain, flags=re.I):
                retired.setdefault((m.group(0), why), set()).add(page)
        if not plain_words.exempt_page(page):                    # TEXT1: "not tried yet" and its opposite
            attrs = " | ".join(re.findall(r'\b(?:alt|title|aria-label|content)="([^"]*)"', body)) if "<html" in body[:500].lower() else ""
            source = re.sub(r"```.*?```|`[^`\n]*`", " ` ", plain_words.exempt_parts(page, body), flags=re.S) if not attrs else plain
            for said in plain_words.hits(source + " | " + _html.unescape(attrs)):
                disclaimers.setdefault(said, set()).add(page)
        for m in re.finditer(r"<img\b[^>]*>", body):
            if not re.search(r"\balt=", m.group(0)):
                no_alt.setdefault(m.group(0)[:120], set()).add(page)
        is_html = "<html" in body[:500].lower() or "<!doctype" in body[:200].lower()
        if is_html or final.endswith((".md", ".txt")):               # LINT2: the banned words, as the reader gets the page
            prose = rendered_prose(body, is_html)
            extra = rendered_extra(body, is_html)                       # BANNED1: head, JSON-LD, attributes, footer
            for claim in page_claims(page, prose + (" | " + extra if extra else "")):
                claims.setdefault(claim, set()).add(page)
        refs = page_refs(body, final, is_html)
        for sheet in [r.split("?")[0] for r in refs if r.split("?")[0].endswith(".css")]:
            if sheet not in sheets:                              # LINKCHK1: the fonts and images a stylesheet loads
                sheets.add(sheet)
                for ref in css_refs(client, sheet):
                    links.setdefault(ref, set()).add(sheet)
        for href in refs:
            if href.startswith(("/mcp", "/oauth", "/.well-known/oauth", "/consent", "/check/event", "/admin", "/metrics")):
                continue
            # /app (APMKT1) needs the app's Entra sign-in, which the lint's server has not: it answers the site's 404 here
            if re.match(r"/app(?:[/?#]|$)", href):
                continue
            links.setdefault(href, set()).add(page)
            target = href.split("#")[0].split("?")[0]
            if target not in seen and not re.search(r"\.(png|jpe?g|webp|svg|mp4|webm|vtt|zip|js|css|json|ico|woff2?|pdf|xml|txt)$", target) \
                    and (target.startswith("/docs") or target.count("/") <= 3) \
                    and not (switched and target.startswith("/docs/") and target not in docs):
                todo.append(target)
    for page in JSON_PAGES:                                       # BANNED1: the JSON the site serves to clients
        r = client.get(page)
        _PAGE_CACHE[page] = (r.status_code, page, "")                # so CRAWLED lists it
        if r.status_code == 200:
            seen.add(page)
            for claim in page_claims(page, json_prose(r.json())):
                claims.setdefault(claim, set()).add(page)
    out = []
    srcs = site_files() + sorted((ROOT / "fabric_backend").glob("*.py"))
    for href, on in sorted(links.items()):
        msg = site_link_problem(client, href)
        if not msg:
            continue
        frag = href.partition("#")[2]
        f, ln = _locate(f"]({href})", srcs)
        if not f:
            f, ln = _locate(f'"{href}"', srcs)
        if not f and frag:
            f, ln = _locate(f"(#{frag})", srcs)
        where = sorted(on)[:3]
        out.append(Finding("links", f or f"<site {where[0]}>", ln, f"{href}: {msg} (linked from {', '.join(where)})", href))
    for tok, on in sorted(leftovers.items()):
        f, ln = _locate(tok, site_files())
        out.append(Finding("variables", f or f"<site {sorted(on)[0]}>", ln, f"{tok} is not filled on {', '.join(sorted(on)[:3])}", tok))
    for (said, why), on in sorted(retired.items()):
        f, ln = _locate(said, srcs)
        out.append(Finding("stale", f or f"<site {sorted(on)[0]}>", ln, f"'{said}' is no longer true: {why} "
                           f"(on {', '.join(sorted(on)[:3])})", said))
    for said, on in sorted(disclaimers.items()):
        out.append(Finding("plain", f"<site {sorted(on)[0]}>", 0, f"says what is not tried, or the opposite (on "
                           f"{', '.join(sorted(on)[:3])}): {said}", said))
    for tag, on in sorted(no_alt.items()):
        out.append(Finding("alt", f"<site {sorted(on)[0]}>", 0, f"<img> without alt: {tag}", tag))
    out += locate_claims(claims)
    CRAWLED[_MODE[0]] = sorted(p for p in seen if _PAGE_CACHE.get(p, (0,))[0] == 200)
    return out


# LINKCHK2: pages that exist only with a switch on and that no page links in every state (the Marketplace landing page)
IMPORT_SWITCHES = ("KRUSGRAPH_MATCH_RECORDS", "KRUSGRAPH_CHANGES", "KRUSGRAPH_REPO_HINTS",     # DOCSFIX1: + the last two
                   "KRUSGRAPH_MIGRATION_TOOLS",                                                # MIGHOST1
                   "KRUSGRAPH_INGEST_PLAN", "KRUSGRAPH_SWEEP", "KRUSGRAPH_SWEEP_APPLY")        # SWALL3
IMPORT_SWITCH_TOOLS = ("match_records", "propose_change", "apply_change", "analyze_repo", "migration_plan", "migration_compare",
                       "ingest_plan_draft", "cost_sweep", "sweep_apply")
SWITCH_PAGES = ("/marketplace/landing", "/marketplace/welcome", "/welcome", "/welcome/admin-steps")


def switched_docs_pages() -> list[str]:
    """LINKCHK2: the docs pages the switches change: those whose Markdown differs from the same page with only client
    registration on. The others are read in that mode already, so the third mode reads the site's other pages, these
    docs pages and the links on them, and stays short."""
    from fabric_backend import pages
    now = {x["path"]: x["md"] for x in pages.docs_pages()}
    saved = dict(os.environ)
    try:
        for k in SWITCHES:
            if k not in ("MCP_PUBLIC_URL", "ENTRA_CLIENT_ID", "CONTACT_EMAIL") + IMPORT_SWITCHES:   # mode "1" sets these
                os.environ.pop(k, None)
        before = {x["path"]: x["md"] for x in pages.docs_pages()}
    finally:
        os.environ.clear()
        os.environ.update(saved)
    # a tool switch is read when the server is imported (its row in the tool table must match the registry), so it
    # stays on above, and the pages that name the tool are read as changed
    named = re.compile("|".join(r"\b%s\b" % t for t in IMPORT_SWITCH_TOOLS))
    return [p for p, md in now.items() if before.get(p) != md or named.search(md)]


def check_template_variables() -> list[Finding]:
    """Every {{NAME}} and {{#IF NAME}} in a template is one pages._vars() defines or code replaces by name."""
    from fabric_backend import pages
    defined = set(pages._vars())
    py = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "fabric_backend").rglob("*.py"))
    dynamic = tuple(set(re.findall(r'f"([A-Z]+_)\{', py)) | set(re.findall(r"f'([A-Z]+_)\{", py)))
    out = []
    for p in site_files():
        for i, ln in enumerate(lines(p), 1):
            for m in re.finditer(r"\{\{(?:#IF )?([A-Za-z_][A-Za-z0-9_]*)\}\}", ln):
                name = m.group(1)
                if name in defined or (dynamic and name.startswith(dynamic)):
                    continue
                if re.search(r"""["'{]""" + re.escape(name) + r"""["'}]""", py):
                    continue
                out.append(Finding("variables", rel(p), i, f"{{{{{name}}}}} is not defined in pages._vars() or the code", ln))
    return out


# ------------------------------------------------------------------ run -------------------------------------------

QUIET_LOGGERS = ("httpx", "fabric_backend", "krusgraph", "mcp", "")


def site_client(registration: str = ""):
    os.environ.setdefault("KRUSGRAPH_ADVANCED_TOOLS", "1")
    if registration == SWITCHED:                            # LINKCHK2: before the import, which reads the sign-in and
        os.environ.update(SWITCHES)                         # match_records' switch; in a process of its own (run())
        registration = "1"
    from starlette.testclient import TestClient
    from fabric_backend import server                       # imported before the site's settings, as the tests do
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    os.environ["PRODUCT_NAME"] = PRODUCT
    os.environ["MCP_PUBLIC_URL"] = "https://krusgraph.com/mcp"
    os.environ[REGISTRATION] = registration
    if registration:                                        # what registration needs to be in effect (as tests/test_qa3_docs_links.py)
        os.environ.setdefault("ENTRA_CLIENT_ID", "cid-123")
        os.environ.setdefault("CONTACT_EMAIL", "hello@krusgraph.test")
    return TestClient(server.build_app())


def site_findings(registration: str = "") -> list[Finding]:
    """The checks that need the rendered site, in this process, with client registration off ("") or on ("1")."""
    saved = dict(os.environ)          # the site's settings must not leak into the caller (CI runs this in pytest)
    # CL1: nor the quieter log levels. Left at WARNING, the "krusgraph" logger dropped every later INFO line in the
    # same process, so a test that reads its log with caplog (test_n204's activation path) found it empty when this
    # ran first on its xdist worker.
    levels = {name: logging.getLogger(name).level for name in QUIET_LOGGERS}
    _PAGE_CACHE.clear()
    _MODE[0] = registration
    try:
        with site_client(registration) as client:
            return check_site(client) + check_doc_links(client)
    finally:
        os.environ.clear()
        os.environ.update(saved)
        for name, level in levels.items():
            logging.getLogger(name).setLevel(level)


_MARK = "DOCS_LINT_SITE "
MODE_NAMES = {"": "with client registration off", "1": "with client registration on",
              SWITCHED: "with client registration and the site's other switches on"}


def _start_site(registration: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), f"--site-mode={registration}"], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


def _read_site(registration: str, proc: subprocess.Popen) -> list[Finding]:
    out, err = proc.communicate()
    line = next((x for x in reversed(out.splitlines()) if x.startswith(_MARK)), "")
    if proc.returncode != 0 or not line:
        raise RuntimeError(f"docs_lint: the site {MODE_NAMES.get(registration, registration)} did not "
                           f"render (exit {proc.returncode}):\n{err[-3000:]}")
    got = json.loads(line[len(_MARK):])
    CRAWLED[registration] = got["pages"]
    RENDERED_USED.update(got["allowed"])
    return [Finding(**f) for f in got["findings"]]


def _allows(rx: str, f: Finding) -> bool:
    """An ALLOW entry's regex matches the finding's line or message. LINT2: for a banned word, it must match around
    that word, so an entry for one word on a line does not excuse another word on the same line."""
    if f.check != "banned":
        return bool(re.search(rx, f.text) or re.search(rx, f.message))
    word = f.message.split("'")[1].lower() if "'" in f.message else ""
    return any(word in m.group(0).lower() for m in re.finditer(rx, f.text))


def apply_allow(findings: list[Finding]) -> tuple[list[Finding], list[tuple[str, str, str, str]]]:
    """The findings that no ALLOW entry covers (one that several modes of the site have, once), and the entries that
    covered nothing."""
    seen, once = set(), []
    for f in findings:
        key = (f.check, f.file, f.line, f.text, f.message.split(" (")[0])     # the pages it is on differ by mode
        if key not in seen:
            seen.add(key)
            once.append(f)
    used = [False] * len(ALLOW)
    left = []
    for f in once:
        hit = False
        for n, (check, file, rx, _why) in enumerate(ALLOW):
            if f.check == check and f.file == file and _allows(rx, f):
                used[n] = hit = True
        if not hit:
            left.append(f)
    return left, [a for a, u in zip(ALLOW, used) if not u]


def run(site: bool = True, modes: tuple[str, ...] = MODES) -> tuple[list[Finding], list[tuple[str, str, str, str]]]:
    """All findings not covered by ALLOW, and the ALLOW entries that matched nothing. LINT2: the site is rendered once
    per mode, each in its own process next to the file checks here, and a finding several modes have is reported once."""
    CRAWLED.clear()
    RENDERED_USED.clear()
    procs = [(m, _start_site(m)) for m in modes] if site else []
    try:
        code = code_text()
        registry = tool_registry()
        findings = (check_tools(registry, identifiers(code)) + check_kinds(error_kinds()) + check_env(code)
                    + check_status(registry) + check_banned() + check_template_variables() + check_rule_ranges() + check_install()
                    + check_repo_links())
        if site:
            for m, proc in procs:
                findings += _read_site(m, proc)
        else:
            findings += check_doc_links(None)
    finally:
        for _m, proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
    left, unused = apply_allow(findings)
    if site and set(modes) == set(MODES):                    # one mode alone cannot say that an entry is not needed
        unused += [("banned", f"<rendered {where}>", rx, why) for n, (where, rx, why) in enumerate(RENDERED_ALLOW)
                   if n not in RENDERED_USED]
    return left, unused


def main(argv: list[str]) -> int:
    if "--list" in argv:
        for check, file, rx, why in ALLOW:
            print(f"[{check}] {file} /{rx}/: {why}")
        for where, rx, why in RENDERED_ALLOW:
            print(f"[banned] rendered pages /{where}/ /{rx}/: {why}")
        return 0
    mode = next((a.split("=", 1)[1] for a in argv if a.startswith("--site-mode=")), None)
    if mode is not None:              # one mode's site checks, for run(): the findings as one line of JSON
        found = site_findings(mode)
        print(_MARK + json.dumps({"findings": [asdict(f) for f in found], "pages": CRAWLED.get(mode, []),
                                  "allowed": sorted(RENDERED_USED)}))
        return 0
    findings, unused = run(site="--no-site" not in argv)
    for f in findings:
        print(f)
    for check, file, rx, _why in unused:
        print(f"tools/docs_lint.py: [allowlist] unused entry ({check}, {file}, /{rx}/): remove it")
    print(f"docs_lint: {len(findings)} finding(s), {len(unused)} unused allowlist entr{'y' if len(unused) == 1 else 'ies'}")
    return 1 if findings or (unused and "--strict" in argv) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
