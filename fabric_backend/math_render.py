"""MATH1 (24 December 2026): typeset formulas on the docs pages, rendered ahead of time so the site sends no script.

The docs' Markdown writes formulas as on GitHub: `$...$` inline and a `$$` line, the formula, and a `$$` line for a
display. On the site each formula is replaced by the HTML and MathML that KaTeX gives for it, read from a cache file
next to the page (page_templates/<PAGE>.math.json). The cache is written by `tools/render_math.py` with KaTeX in Node,
once per change of the text, and committed; the server never runs Node or a script in the browser. The page links the
vendored stylesheet (static/katex/katex.min.css, its fonts in static/katex/fonts/, MIT, THIRD_PARTY_NOTICES.md) and
static/katex/math.css (the display blocks: centred, scrolled sideways inside the block on a narrow screen).

A formula that is not in the cache is shown as its TeX source in <code> (tests/test_math1_docs.py fails on that), so
a stale cache never breaks a page. Text without a `$` is rendered byte for byte as before.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache

# A `$` that opens inline math: not after a backslash, a `$` or a word character, followed by a non-space; it closes at
# the next `$` that follows a non-space and is not followed by a word character or a digit (GitHub's rule, so "5 $ and
# 6 $" stays text). Backticked code is matched first and left alone.
INLINE = re.compile(r"(`[^`]+`)|(?<![\\$\w])\$(?=[^\s$])((?:[^$\\\n]|\\.)+?)(?<=[^\s\\])\$(?![\w$])")
DISPLAY = "$$"
STYLESHEETS = ("/static/katex/katex.min.css", "/static/katex/math.css")


def key(tex: str, display: bool) -> str:
    return ("D:" if display else "I:") + tex.strip()


def formulas(md: str) -> list[tuple[bool, str]]:
    """Every formula of a Markdown text as (display, tex), in order: what the cache must hold. Code blocks are skipped."""
    out: list[tuple[bool, str]] = []
    lines = md.splitlines()
    i, fence = 0, False
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            fence = not fence
            i += 1
            continue
        if not fence and ln.strip() == DISPLAY:
            body = []
            i += 1
            while i < len(lines) and lines[i].strip() != DISPLAY:
                body.append(lines[i])
                i += 1
            out.append((True, "\n".join(body).strip()))
            i += 1
            continue
        if not fence:
            out += [(False, m.group(2)) for m in INLINE.finditer(ln) if m.group(2) is not None]
        i += 1
    return out


@lru_cache(maxsize=8)
def cache(name: str) -> dict[str, str]:
    from .pages import _read
    try:
        return json.loads(_read(name))
    except (FileNotFoundError, OSError, ValueError):
        return {}


def typeset(tex: str, display: bool, name: str = "ALGORITHMS.math.json") -> str:
    """The typeset HTML of one formula, or its source in <code class="math-raw"> when the cache does not have it."""
    got = cache(name).get(key(tex, display))
    if got is None:
        return f'<code class="math-raw">{html.escape(tex.strip())}</code>'
    return got


def display_block(tex: str) -> str:
    """A display formula: a block that centres it and scrolls sideways inside itself when the screen is narrow."""
    return f'<div class="math-display" tabindex="0">{typeset(tex, True)}</div>'


def protect_inline(s: str) -> tuple[str, list[str]]:
    """Inline formulas of one line replaced by placeholders (\\x00M<i>\\x00) before the Markdown inline rules run, so
    `*` and `_` inside a formula are not read as emphasis; restore() puts the typeset HTML in their place."""
    if "$" not in s:
        return s, []
    found: list[str] = []

    def sub(m: re.Match) -> str:
        if m.group(1) is not None:
            return m.group(1)
        found.append(typeset(m.group(2), False))
        return f"\x00M{len(found) - 1}\x00"
    return INLINE.sub(sub, s), found


def restore(s: str, found: list[str]) -> str:
    for i, h in enumerate(found):
        s = s.replace(f"\x00M{i}\x00", h)
    return s
