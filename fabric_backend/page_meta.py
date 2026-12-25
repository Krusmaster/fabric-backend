"""SEO1 (25 December 2026): the meta description of a docs page, by rule.

Before SEO1 a docs page whose first paragraph was longer than 220 characters fell back to one generic description, so
63 of the 114 docs pages shared the same line in a search result, and two more shared an opening paragraph. A search
engine shows about 160 characters of a description and may ignore one that many pages share. The rules here:

- the description is the page's own first paragraph, as before, when it fits in LIMIT characters;
- a longer one is cut at the end of a sentence; when that would leave under SHORT characters it is cut at a word, with "…";
- a paragraph that opens more than one page is led by the page's title, so the line says which page it is;
- a page with no paragraph keeps the generic description.

Nothing here reads a request or a setting: the same page gives the same description every time.
"""
from __future__ import annotations

import re

LIMIT = 160          # about what a search result shows of a description
SHORT = 70           # a cut that leaves less than this says too little: the words up to the limit are kept instead


def fit(text: str, limit: int = LIMIT) -> str:
    """The text when it fits; else its whole sentences up to the limit, when they come to at least SHORT characters;
    else its words up to the limit and "…"."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(sentence) + 1 > limit:
            break
        out = (out + " " + sentence).strip()
    if len(out) >= SHORT:
        return out
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:([") + "…"


def opening(md: str) -> str:
    """The first block of a docs page's Markdown that is prose: not a heading, a comment marker, a table, a list or an
    image. "" when the page has none."""
    for block in re.split(r"\n\s*\n", md):
        block = block.strip()
        if block and not block.startswith(("#", "<", "|", "- ", "* ", "![", "```", "1. ")):
            return " ".join(block.split())
    return ""


def shared_openings(pages: list[dict]) -> set[str]:
    """The openings that more than one docs page starts with (pages: docs_pages(), each with its "md")."""
    seen: dict[str, int] = {}
    for page in pages:
        first = opening(page.get("md") or "")
        if first:
            seen[first] = seen.get(first, 0) + 1
    return {first for first, n in seen.items() if n > 1}


def docs_description(title: str, paragraph: str, fallback: str, shared: bool = False, limit: int = LIMIT) -> str:
    """The description of one docs page: title (its heading), paragraph (the text of its first paragraph, no markup),
    fallback (the generic description), shared (another page opens with the same paragraph)."""
    text = " ".join((paragraph or "").split())
    if not text:
        return fallback
    if shared:
        end = title.rstrip()[-1:]
        text = title.rstrip() + (" " if end in ".?!" else ". ") + text
    return fit(text, limit)


# SEO1: public pages in the sitemap that /llms.txt did not link. Each line is the page's own title and description
# (pages.PAGES), so nothing is said here that the page's head does not say. The disclosure policy has a Markdown twin
# and was already in /llms-full.txt.
LLMS_PAGES = ("/getting-started", "/sap", "/sources", "/sources/sap", "/sources/salesforce", "/sources/dynamics365", "/sources/m3",
              "/use-cases/build", "/scores", "/support")


def llms_lines(origin: str) -> str:
    """The lines of /llms.txt for LLMS_PAGES and the vulnerability disclosure policy, one per page, each ending in a newline."""
    from . import pages
    out = []
    for path in LLMS_PAGES:
        _template, title, description, _nav = pages.PAGES[path]
        title = pages._fill(title, escape=False).split(" — ")[0]
        out.append(f"- [{title}]({origin}{path}): {pages._fill(description, escape=False)}\n")
    out.append(f"- [Vulnerability disclosure policy]({origin}/security.md): {pages._fill(pages.SECURITY_POLICY_DESC, escape=False)}\n")
    return "".join(out)
