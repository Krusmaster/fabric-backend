"""SE1 (29 November 2026): the sitemap's lastmod per page, from git.

Each public page's date is the committer date of the last commit that changed its source: the page's template in
fabric_backend/page_templates/, or, for a docs page, its own section of DOCS.md (`git log -L` over the section's
lines); a system's page under /docs/systems has a file of its own. The result is fabric_backend/sitemap_dates.json, which discovery.sitemap_xml() reads; a page the file does not
name gets discovery.lastmod().

    python tools/sitemap_dates.py            write the file (the deploy workflow runs this before the image is built)
    python tools/sitemap_dates.py --check    exit 1 when a public page has no source this tool can date

It needs the full history: in a shallow clone every file looks changed by the oldest commit there, so the tool refuses
and leaves the file as it is. The dates are those of the source, not of shared code (pages.py, the stylesheet), which
changes every page's look but not its content.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "fabric_backend" / "page_templates"
DOCS = TEMPLATES / "DOCS.md"
OUT = ROOT / "fabric_backend" / "sitemap_dates.json"
SPECIAL = {"/": ["home.html"], "/security": ["SECURITY-POLICY.md"], "/partners/workspace": ["workspace.html"],
           "/local": ["LOCAL.md", "demo_local.html"]}


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout.strip()


def page_sources(path: str) -> list[Path]:
    """The template files a non-docs page renders from (empty when none is found)."""
    if path in SPECIAL:
        names = SPECIAL[path]
    elif path == "/blog":
        names = [f"blog/{p.name}" for p in (TEMPLATES / "blog").glob("*.md")]       # BLOG1: the posts' folder
    elif path.startswith("/blog/"):
        names = [f"blog/{path[len('/blog/'):]}.md"]
    else:
        stem = path.strip("/")
        names = [f"{stem.replace('/', '_').replace('-', '_')}.html", f"{stem.replace('/', '_')}.html",
                 f"{stem.replace('/', '-').upper()}.md"]
    return [TEMPLATES / n for n in dict.fromkeys(names) if (TEMPLATES / n).is_file()]


def _heading_text(line: str, product: str) -> str:
    return re.sub(r"\s+", " ", line.lstrip("#").replace("{{PRODUCT}}", product)).strip()


def docs_ranges(pages: list[dict], product: str) -> dict[str, tuple[int, int]]:
    """Each docs page's lines in DOCS.md (1-based, inclusive): its heading to the line before the next heading."""
    lines = DOCS.read_text(encoding="utf-8").splitlines()
    heads = [(i + 1, len(m.group(1)), _heading_text(l, product))
             for i, l in enumerate(lines) if (m := re.match(r"^(#{1,3}) ", l))]
    out: dict[str, tuple[int, int]] = {}
    for page in pages:
        if page["depth"] == 0:                                                   # the overview: up to the first "##"
            first = next((n for n, lvl, _ in heads if lvl == 2), len(lines) + 1)
            out[page["path"]] = (1, first - 1)
            continue
        level = page["depth"] + 1
        title = _heading_text(page["md"].splitlines()[0], product)
        found = [k for k, (n, lvl, text) in enumerate(heads) if lvl == level and text == title]
        if found:
            k = found[0]
            end = heads[k + 1][0] - 1 if k + 1 < len(heads) else len(lines)
            out[page["path"]] = (heads[k][0], end)
    return out


def system_sources() -> dict[str, Path]:
    """SYSPAGE1: /docs/systems/<slug> -> its own file, page_templates/systems/<slug>.md (not in DOCS.md)."""
    from fabric_backend import system_pages
    return {s["path"]: system_pages.DIR / f"{s['slug']}.md" for s in system_pages.systems()}


def dates(product: str = "Krusgraph") -> tuple[dict[str, str], list[str]]:
    os.environ.setdefault("PRODUCT_NAME", product)
    sys.path.insert(0, str(ROOT))
    from fabric_backend import discovery
    from fabric_backend.pages import docs_pages
    docs = docs_pages()
    ranges = docs_ranges(docs, os.environ["PRODUCT_NAME"])
    rel = lambda p: str(p.relative_to(ROOT))
    from fabric_backend import system_pages
    out, undated = {}, []
    systems = system_sources()
    for path in discovery.sitemap_paths():
        if path in systems:                                                       # a file of its own, not DOCS.md
            out[path] = _git("log", "-1", "--format=%cs", "--", rel(systems[path]))
        elif path == system_pages.BASE and path in ranges:                      # its tables come from every system's file
            out[path] = _git("log", "-1", "--format=%cs", "--", rel(system_pages.DIR), rel(DOCS))
        elif path in ranges:
            a, b = ranges[path]
            log = _git("log", "-1", "--format=%cs", f"-L{a},{b}:{rel(DOCS)}")
            out[path] = log.splitlines()[0] if log else ""
        elif path.startswith("/docs"):
            out[path] = _git("log", "-1", "--format=%cs", "--", rel(DOCS))      # a page whose heading was not found
        else:
            src = page_sources(path)
            out[path] = _git("log", "-1", "--format=%cs", "--", *map(rel, src)) if src else ""
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", out[path]):
            undated.append(path)
            out.pop(path)
    return out, undated


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="only report pages without a datable source")
    args = ap.parse_args(argv)
    if _git("rev-parse", "--is-shallow-repository") == "true":
        print("sitemap_dates: shallow clone, the dates would be wrong; file left as it is", file=sys.stderr)
        return 0 if not args.check else 1
    found, undated = dates()
    for path in undated:
        print(f"sitemap_dates: no datable source for {path}", file=sys.stderr)
    if args.check:
        return 1 if undated else 0
    OUT.write_text(json.dumps({"by": "tools/sitemap_dates.py", "pages": found}, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"sitemap_dates: {len(found)} pages dated, newest {max(found.values())}, {len(undated)} without a source")
    return 0


if __name__ == "__main__":
    sys.exit(main())
