"""SYSPAGE1 (28 December 2026): one page per source system under /docs/systems, from one file per system.

The source is fabric_backend/page_templates/systems/<slug>.md: front matter (FIELDS) and the page's parts (PARTS, as
"#### " headings). Being in the folder is what puts a system in the table at /docs/systems, the docs menu, the sitemap,
llms.txt and llms-full.txt: pages.docs_md() puts table_md() and pages_md() in DOCS.md's two placeholders, and docs_pages()
cuts them like every other docs page. The pages in the repository (docs/systems/*.md) and the table in docs/SYSTEMS.md
are written from the same files by tools/system_pages.py, and tests/test_syspage1_system_pages.py compares them, so
there is one text to keep. How to add a system: docs/SYSTEMS.md, "Add a system".
"""
from __future__ import annotations

import re
from functools import lru_cache
from importlib import resources
from pathlib import Path

DIR = Path(__file__).resolve().parent / "page_templates" / "systems"
GROUP = "Systems"
BASE = "/docs/systems"
# the kinds, in the order the menu and the overview show them: (id in the front matter, heading)
KINDS = (("erp", "Business systems"), ("crm", "CRM"), ("service", "Service desks"), ("shop", "Webshops"),
         ("payment", "Payments"), ("database", "Databases"), ("file", "Files and formats"), ("register", "Open registers"),
         ("platform", "Data platforms"))
# name: the page's title. menu: its short name in the menu (default: name). repo: the file under docs/systems. The table:
# options, keys, across (data products with other systems), switch. The flow sketch: route and lands.
FIELDS = ("name", "menu", "kind", "repo", "options", "keys", "across", "switch", "route", "lands")
OPTIONAL = ("menu", "lands")
PARTS = ("The way into Fabric", "Keys to expect", "What {{PRODUCT}} knows", "Traps", "Data products", "A first step",
         "Not read, not tried", "Sources")
FLOW_PART = "From the system to Fabric items"
TABLE_HEAD = "| System | Way into Fabric | Keys | With other systems | Switch |\n|---|---|---|---|---|"
NOT_AFFILIATED = "{{PRODUCT}} is independent and not affiliated with"
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _files() -> dict[str, str]:
    """slug -> the file's text, from the package folder (or the installed package's resources)."""
    if DIR.is_dir():
        return {p.stem: p.read_text(encoding="utf-8") for p in sorted(DIR.glob("*.md"))}
    folder = resources.files("fabric_backend").joinpath("page_templates", "systems")
    return {p.name[:-3]: p.read_text(encoding="utf-8") for p in folder.iterdir() if p.name.endswith(".md")}


def parse(slug: str, text: str) -> dict:
    """One system from its file. ValueError says what is missing, so a half-written page never reaches the site."""
    if not _SLUG.fullmatch(slug):
        raise ValueError(f"systems/{slug}.md: the file name is the address: small letters, digits and hyphens")
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        raise ValueError(f"systems/{slug}.md starts with front matter between two '---' lines")
    end = text.index("\n---\n", 3)
    s: dict = {"slug": slug, "path": f"{BASE}/{slug}"}
    for ln in text[4:end].splitlines():
        key, sep, value = ln.partition(":")
        if not sep or key.strip() not in FIELDS:
            raise ValueError(f"systems/{slug}.md: {ln!r} is not one of {', '.join(FIELDS)}")
        s[key.strip()] = value.strip()
    missing = [f for f in FIELDS if f not in OPTIONAL and not s.get(f)]
    if missing:
        raise ValueError(f"systems/{slug}.md has no {', '.join(missing)}")
    if s["kind"] not in dict(KINDS):
        raise ValueError(f"systems/{slug}.md: kind {s['kind']!r} is not one of {', '.join(k for k, _ in KINDS)}")
    s.setdefault("menu", s["name"])
    s.setdefault("lands", "tables in a lakehouse or a mirrored database")
    s["body"] = text[end + 5:].strip("\n")
    heads = tuple(re.findall(r"^#### (.+)$", s["body"], flags=re.M))
    if heads != PARTS:
        raise ValueError(f"systems/{slug}.md: the parts are {heads}, not {PARTS}")
    s["intro"] = s["body"].split("\n#### ", 1)[0].strip()
    return s


@lru_cache(maxsize=1)
def systems() -> tuple[dict, ...]:
    """Every system, by kind (KINDS) and then by name."""
    order = [k for k, _ in KINDS]
    return tuple(sorted((parse(slug, text) for slug, text in _files().items()),
                        key=lambda s: (order.index(s["kind"]), s["menu"].lower())))


def by_kind() -> list[tuple[str, list[dict]]]:
    """(heading, its systems) for the kinds that have a page."""
    return [(label, found) for kind, label in KINDS if (found := [s for s in systems() if s["kind"] == kind])]


def flow_steps(s: dict) -> list[tuple[str, str]]:
    """The flow from the system to the Fabric items, as (step, what it is): the sketch on the site and in the repository."""
    return [(s["name"], "the system stays as it is; {{PRODUCT}} never connects to it"),
            (s["route"], "set up by you, with Fabric's own tools or a tool you have"),
            ("OneLake", s["lands"]),
            ("{{PRODUCT}}", "proposes keys and links by its rules, counts them on your rows, and asks where the rows cannot say"),
            ("Fabric items", "API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks and data agent, "
                             "each a dry run first")]


def flow_md(s: dict) -> str:
    return ("<!-- figure:system-flow -->\n"
            + "\n".join(f"{i}. **{a}**: {b}" for i, (a, b) in enumerate(flow_steps(s), 1)) + "\n<!-- /figure -->")


def flow_html(rendered: str) -> str:
    """The numbered list drawn as boxes with arrows between them (site.css, .sys-flow). It stays a list, so a screen reader
    reads the steps in order; the arrows are CSS and say nothing the order does not."""
    return f'<figure class="sys-flow">\n{rendered}\n</figure>'


def named_files(body: str) -> str:
    """Each example file's name on a line above it: a rendered code block does not show the name after ```csv."""
    return re.sub(r"^(```csv (data/\S+))$", r"`\2`:\n\n\1", body, flags=re.M)


def table_html(body: str) -> str:
    """The overview's tables with their class (site.css, .sys-table), and a place to break after each _ of a switch's name."""
    body = body.replace('<div class="table-wrap"', '<div class="table-wrap sys-table"')
    return re.sub(r"<td>.*?</td>", lambda m: re.sub(r"KRUSGRAPH_[A-Z0-9_]+", lambda n: n.group(0).replace("_", "_<wbr>"),
                                                    m.group(0)), body, flags=re.S)


def page_md(s: dict) -> str:
    """The page as a "### " page of DOCS.md: the title, the opening, the flow, then the parts of the file."""
    rest = named_files(s["body"][len(s["intro"]):].strip("\n"))
    return f"### {s['name']}\n\n{s['intro']}\n\n#### {FLOW_PART}\n\n{flow_md(s)}\n\n{rest}\n"


def pages_md() -> str:
    return "\n".join(page_md(s) for s in systems())


def row(s: dict, href: str) -> str:
    return f"| [{s['name']}]({href}) | {s['options']} | {s['keys']} | {s['across']} | {s['switch']} |"


def table_md(level: str = "####", href=lambda s: s["path"]) -> str:
    """One table per kind under its heading: the overview at /docs/systems and, with other links, docs/SYSTEMS.md."""
    return "\n\n".join(f"{level} {label}\n\n{TABLE_HEAD}\n" + "\n".join(row(s, href(s)) for s in found)
                       for label, found in by_kind())


def paths() -> dict[str, str]:
    """The page's title -> its address, which is the file's name and stays when the title is reworded."""
    return {s["name"]: s["path"] for s in systems()}


def menu() -> dict[str, tuple[str, str]]:
    """address -> (kind's heading, name in the menu)."""
    return {s["path"]: (label, s["menu"]) for label, found in by_kind() for s in found}
