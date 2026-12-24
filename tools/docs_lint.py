"""DOCS4 (4 December 2026): a lint for the public docs, so a wrong name, a dead link or a banned word is caught in CI
instead of by a reader.

    python3 tools/docs_lint.py            # every check; exit 1 on a finding, each as file:line: [check] message
    python3 tools/docs_lint.py --list     # the checks and the allowlist with each entry's reason
    python3 tools/docs_lint.py --strict   # also fail on an allowlist entry that matches nothing

What it reads: fabric_backend/page_templates/* (DOCS.md, the other Markdown pages and the HTML pages; the public site)
and docs/*.md (public in the repository). The checks:

- links: every internal link and #anchor on the site resolves (the site rendered with Starlette's TestClient, every page
  in the sitemap and every page they link to; a fragment must be an id on the page it lands on), every relative link and
  #anchor in docs/*.md points at a file and a heading that exist, and every krusgraph.com link in docs/*.md answers on
  the site as rendered today. DOCS3: a link into this repository (github.com/Krusmaster/fabric-backend/blob/main/...,
  or {{GITHUB}}/blob/main/... in a template or in fabric_backend/*.py) names a file that exists, and its #anchor is a
  heading of that Markdown file.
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
- banned: none of the words ROUND-RULES bans in public text is in the prose of a site page (link targets, inline code and
  HTML attributes are not prose).
- alt: every <img> on a rendered site page has an alt attribute.

- rules: a rule range ("K0–K5, R0–R4") is the name rules or every rule of infer.RULES, never a mix of the two.
- stale: no rendered site page repeats a statement in RETIRED (true once, known false now, with the date and source).

A finding that is not a clear fix today goes in ALLOW below with the reason. An ALLOW entry that matches nothing is
printed as "unused" (and fails with --strict): another docs change may have fixed the line, so it is a prompt to remove
the entry, not a reason for main to go red when two docs changes merge in either order. Runs in about 15 s.
"""
from __future__ import annotations

import ast
import html as _html
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TEMPLATES = ROOT / "fabric_backend" / "page_templates"
DOCS = ROOT / "docs"
SITE_HOSTS = ("krusgraph.com", "www.krusgraph.com")
SELF = {"docs_lint.py", "test_docs4_docs_lint.py"}          # this lint and its test name what the docs must not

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

    # --- tools: names that are not this server's tools, on purpose ------------------------------------------------
    ("tools", "fabric_backend/page_templates/DOCS.md", r"^\| `create_drift_monitor` \|.*`plan_id`",
     "An argument of create_drift_monitor in the tool table's Arguments column (DOCS3), not a tool name."),
    ("tools", "docs/LANDSCAPE.md", r".",
     "The competitor landscape quotes other products' tool names (validate_sql, list_metrics, create_entity, ...)."),

    # --- env: variables named on purpose that the code does not read ---------------------------------------------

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
    ("status", "docs/SNOWFLAKE.md", r".",
     "The table's Status is the tool's status on Snowflake (the local server, PLAT1), not the hosted tool_status."),
]

# The words ROUND-RULES bans in public text ("Truthfulness"). "saves" is a saving claim; the verb "save" (a button,
# "save it as a PDF") is not on the list.
BANNED = [r"nothing leaves Fabric", r"never reads rows", r"hallucinat\w*", r"\bsafer\b", r"\bpartners?\b", r"\bcertified\b",
          r"\bendorsed\b", r"generally available", r"\bproven\b", r"integrated with", r"together with", r"\bmakers?\b",
          r"\bfaster\b", r"\bsaves\b", r"\bsavings?\b", r"\bcosts?\b",
          r"(?:€|\$|£)\s?\d", r"\b\d[\d  ,.]*\s?(?:€|EUR|USD|SEK|kr\b|kronor)"]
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
    for p in site_files() + doc_files():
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
    for p in site_files() + doc_files():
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
    for p in site_files() + doc_files():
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
    for p in site_files() + doc_files():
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
    for p in site_files() + doc_files():
        for i, ln in enumerate(lines(p), 1):
            said = {m.replace("-", "–") for m in re.findall(r"\b[KR]0[–-][KR]\d\b", ln)}
            if said and not (said <= names or said <= every):
                out.append(Finding("rules", rel(p), i, f"rule range {', '.join(sorted(said))} is neither the name rules "
                                   f"({', '.join(sorted(names))}) nor every rule ({', '.join(sorted(every))}) of infer.RULES", ln))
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


def check_banned() -> list[Finding]:
    out = []
    for p in site_files():
        for i, ln in enumerate(lines(p), 1):
            prose = _prose(ln, p.suffix == ".html")
            for b in BANNED:
                for m in re.finditer(b, prose, flags=re.I):
                    out.append(Finding("banned", rel(p), i, f"banned in public text: '{m.group(0)}'", ln))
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


def check_doc_links(client) -> list[Finding]:
    out = []
    cache: dict[str, int] = {}
    for p in doc_files():
        fence = False
        for i, ln in enumerate(lines(p), 1):
            if ln.startswith("```"):
                fence = not fence
            if fence:
                continue
            for m in re.finditer(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", re.sub(r"`[^`]*`", "", ln)):
                target = m.group(1)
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


def fetch(client, path: str) -> tuple[int, str, str]:
    """(status after redirects, final path, body) for a site path."""
    if path not in _PAGE_CACHE:
        r = client.get(path, follow_redirects=True)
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
    start = ["/", "/docs.md", "/llms.txt"] + [x["path"] for x in pages.docs_pages()]
    sm = client.get("/sitemap.xml").text
    start += [re.sub(r"^https?://[^/]+", "", u) or "/" for u in re.findall(r"<loc>([^<]+)</loc>", sm)]
    todo, seen = list(dict.fromkeys(start)), set()
    links: dict[str, set[str]] = {}                              # href -> pages it is on
    retired: dict[tuple[str, str], set[str]] = {}
    leftovers: dict[str, set[str]] = {}
    no_alt: dict[str, set[str]] = {}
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
        for m in re.finditer(r"<img\b[^>]*>", body):
            if not re.search(r"\balt=", m.group(0)):
                no_alt.setdefault(m.group(0)[:120], set()).add(page)
        is_html = "<html" in body[:500].lower() or "<!doctype" in body[:200].lower()
        for m in re.finditer(r'\b(?:href|src)="([^"]+)"' if is_html else r"\]\((/[^)\s]*)\)", body):
            href = _html.unescape(m.group(1))
            if href.startswith("#"):
                href = final + href
            elif href.startswith(tuple(f"https://{h}/" for h in SITE_HOSTS)):
                href = "/" + href.split("/", 3)[3]
            if not href.startswith("/") or href.startswith("//"):
                continue
            if href.startswith(("/mcp", "/oauth", "/.well-known/oauth", "/consent", "/check/event", "/admin", "/metrics")):
                continue
            # /app (APMKT1) needs the app's Entra sign-in, which the lint's server has not: it answers the site's 404 here
            if re.match(r"/app(?:[/?#]|$)", href):
                continue
            links.setdefault(href, set()).add(page)
            target = href.split("#")[0].split("?")[0]
            if target not in seen and not re.search(r"\.(png|jpe?g|webp|svg|mp4|webm|vtt|zip|js|css|json|ico|woff2?|pdf|xml|txt)$", target) \
                    and (target.startswith("/docs") or target.count("/") <= 3):
                todo.append(target)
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
    for tag, on in sorted(no_alt.items()):
        out.append(Finding("alt", f"<site {sorted(on)[0]}>", 0, f"<img> without alt: {tag}", tag))
    return out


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


def site_client():
    os.environ.setdefault("KRUSGRAPH_ADVANCED_TOOLS", "1")
    from starlette.testclient import TestClient
    from fabric_backend import server                       # imported before the site's settings, as the tests do
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    os.environ["PRODUCT_NAME"] = "Krusgraph"
    os.environ["MCP_PUBLIC_URL"] = "https://krusgraph.com/mcp"
    return TestClient(server.build_app())


def run(site: bool = True) -> tuple[list[Finding], list[tuple[str, str, str, str]]]:
    """All findings not covered by ALLOW, and the ALLOW entries that matched nothing."""
    code = code_text()
    registry = tool_registry()
    findings = (check_tools(registry, identifiers(code)) + check_kinds(error_kinds()) + check_env(code)
                + check_status(registry) + check_banned() + check_template_variables() + check_rule_ranges()
                + check_repo_links())
    if site:
        saved = dict(os.environ)          # the site's settings must not leak into the caller (CI runs this in pytest)
        # CL1: nor the quieter log levels. Left at WARNING, the "krusgraph" logger dropped every later INFO line in the
        # same process, so a test that reads its log with caplog (test_n204's activation path) found it empty when this
        # ran first on its xdist worker.
        levels = {name: logging.getLogger(name).level for name in QUIET_LOGGERS}
        try:
            with site_client() as client:
                findings += check_site(client) + check_doc_links(client)
        finally:
            os.environ.clear()
            os.environ.update(saved)
            for name, level in levels.items():
                logging.getLogger(name).setLevel(level)
    else:
        findings += check_doc_links(None)
    used = [False] * len(ALLOW)
    left = []
    for f in findings:
        hit = False
        for n, (check, file, rx, _why) in enumerate(ALLOW):
            if f.check == check and f.file == file and (re.search(rx, f.text) or re.search(rx, f.message)):
                used[n] = hit = True
        if not hit:
            left.append(f)
    return left, [a for a, u in zip(ALLOW, used) if not u]


def main(argv: list[str]) -> int:
    if "--list" in argv:
        for check, file, rx, why in ALLOW:
            print(f"[{check}] {file} /{rx}/: {why}")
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
