"""HEAD2 (25 December 2026): the level of a film's heading on a docs page follows where the film sits.

A film block (`pages.docs_film_html`, `guide_film_html`, `mig_film_html`) is written once and placed by a
`<!-- figure:... -->` line anywhere in a page's text: under the page's `h1`, or inside one of its sections. Written
as a fixed `h3`, it skipped a level wherever it stood directly under the `h1` (axe-core's `heading-order`). Here the
level is read from the last heading of the page's own text before the film: one below it, and never deeper than the
`h3` the film was drawn as. Films in a row are siblings, so one film's heading does not move the next one's level.
The look does not follow the element: `site.css` styles these headings by class.
"""
from __future__ import annotations

import re

FILM_HEADING_CLASSES = ("dw-film-h", "dv-film-h", "mig-film-h")
DEEPEST = 3
_HEADING = re.compile(r"<h([1-6])\b([^>]*)>(.*?)</h\1>", re.S)
_FILM = re.compile(r'\sclass="(?:%s)"' % "|".join(FILM_HEADING_CLASSES))


def film_heading_levels(body: str) -> str:
    """`body` with each film heading at the level its place gives it: `h2` under the `h1`, `h3` inside a section."""
    above = 1                                   # the last heading of the page's own text; a page starts under its h1

    def level(m: re.Match) -> str:
        nonlocal above
        if not _FILM.match(m.group(2)):
            above = int(m.group(1))
            return m.group(0)
        n = min(above + 1, DEEPEST)
        return f"<h{n}{m.group(2)}>{m.group(3)}</h{n}>"

    return _HEADING.sub(level, body)
