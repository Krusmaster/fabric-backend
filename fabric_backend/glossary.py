"""The glossary's rule table (round GLOSS1, 25 December 2026): each K and R rule of the engine with one line of meaning.

The line is taken from infer.RULES by two fixed steps, never written by hand, so the glossary cannot say something the
engine does not: the examples in parentheses are left out, and a text that is still longer than LIMIT characters is cut
at its first semicolon. `{{GLOSSARY_RULES}}` in page_templates/DOCS.md is replaced by `rules_table()`
(pages.docs_md). Reads nothing but infer.RULES.
"""
from __future__ import annotations

import re

LIMIT = 200
FULL_PAGE = "/docs/concepts/how-relationships-are-inferred"      # the page with every rule's whole text
FULL_TITLE = "How relationships are inferred"
_PARENS = re.compile(r"\s*\([^()]*\)")
_CODE = re.compile(r"[KR]\d+")


def one_line(text: str) -> str:
    """The rule's text without its parentheses, cut at the first semicolon when it is still long."""
    out = _PARENS.sub("", text)
    if len(out) > LIMIT:
        out = out.split(";", 1)[0]
    return out.strip()


def rules() -> list[tuple[str, str, str]]:
    """(code, "keys" or "links", one line) for every K and R rule of infer.RULES, keys first, in number order."""
    from .infer import RULES
    codes = sorted((c for c in RULES if _CODE.fullmatch(c)), key=lambda c: (c[0], int(c[1:])))
    return [(c, "keys" if c[0] == "K" else "links", one_line(RULES[c])) for c in codes]


def rules_table() -> str:
    rows = ["| Rule | For | What it means, in the engine's words | Says more |", "| --- | --- | --- | --- |"]
    for code, kind, line in rules():
        rows.append(f"| **{code}** | {kind} | {line.replace('|', '/')} | [{FULL_TITLE}]({FULL_PAGE}) |")
    return "\n".join(rows)
