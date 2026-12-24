"""SR1 (11 December 2026): the docs page "Krusgraph as a tree" (DOCS.md, How it works), the founder's picture.

Roots are the sources, the trunk is the checked plan, branches and leaves are what is built and used, and the sunlight
is what the business asks for. One inline SVG in the site's colour tokens (site.css, `.kt-*`), so light and dark mode
follow; drawn twice, three pills a row for a wide page and two a row for a phone (`cx-wide` / `cx-narrow`, as the
Concepts figures do), so nothing scrolls sideways and the text stays readable. The words of the picture are the list
inside the figure markers in DOCS.md: they are shown under the drawing and are what the page's Markdown twin keeps.

The drawing claims nothing the list does not say. Each label names a kind of source or a kind of item; how far each
has been tested is on the pages the list links to, not in the picture.
"""
from __future__ import annotations

from html import escape as E

# (name, the line under it). Kept short: a pill is 180 px wide on a phone.
SUN = ("Requirements", "what the business asks for")
LEAVES = (("Reports", "on a semantic model"),
          ("Questions and answers", "data agent, Copilot, MCP"),
          ("APIs", "GraphQL, for apps"),
          ("Ontology", "Fabric IQ"),
          ("Notebooks", "features for ML"))
TRUNK = ("The checked plan", "keys, links, your decisions", "counted against your rows")
ROOTS = (("Lakehouse", ""), ("Warehouse", ""), ("SQL database", ""),
         ("Mirrored database", "SAP tables among them"), ("Dataverse tables", "landed in Fabric"),
         ("Files", "once loaded as tables"))
ALT = ("Krusgraph drawn as a tree. Sunlight at the top: the requirements, what the business asks for. Leaves: reports on "
       "a semantic model; questions and answers through a data agent, Copilot or MCP; APIs for GraphQL; an ontology; "
       "notebooks with features for machine learning. Trunk: the checked plan of keys, links and your decisions, counted "
       "against your rows. Roots: lakehouse, warehouse, SQL database, mirrored database with SAP tables among them, "
       "Dataverse tables landed in Fabric, and files once loaded as tables. The list under the drawing says the same.")
CAPTION = ("Roots, trunk, leaves and sunlight. The drawing names kinds of sources and items; the pages linked in the list "
           "say how far each has been tested.")


def _rows(n: int, per: int) -> list[int]:
    """How many pills in each row: full rows first, the rest centred in the last."""
    return [per] * (n // per) + ([n % per] if n % per else [])


def _pills(items, per: int, width: int, pw: int, ph: int, gap: int, top: int, cls: str, fs: tuple[float, float]):
    """The pills of one band, row by row and centred: [(cx, y, svg)], and the band's bottom."""
    out, i, y = [], 0, top
    for count in _rows(len(items), per):
        x = (width - (count * pw + (count - 1) * gap)) / 2
        for _ in range(count):
            name, sub = items[i]; i += 1
            ny = y + (ph / 2 - 3 if sub else ph / 2 + fs[0] * 0.35)
            text = f'<text x="{x + pw / 2:.0f}" y="{ny:.0f}" class="kt-n" font-size="{fs[0]}">{E(name)}</text>'
            if sub:
                text += f'<text x="{x + pw / 2:.0f}" y="{ny + fs[1] + 4:.0f}" class="kt-s" font-size="{fs[1]}">{E(sub)}</text>'
            out.append((x + pw / 2, y, f'<g class="{cls}"><rect x="{x:.0f}" y="{y:.0f}" width="{pw}" height="{ph}" rx="{ph // 2}"/>{text}</g>'))
            x += pw + gap
        y += ph + gap
    return out, y - gap


def svg(narrow: bool = False) -> str:
    """The tree as one SVG; `narrow` is the phone's drawing, two pills a row."""
    width, per, pw, ph, gap = (380, 2, 180, 46, 12) if narrow else (760, 3, 224, 50, 18)
    fs = (13, 11.5) if narrow else (15, 12.5)
    cx = width / 2
    # the sunlight, top left, its words beside it
    sun_r, sun_x, sun_y = (20, 34, 34) if narrow else (26, 56, 44)
    parts = [f'<g class="kt-sun"><circle cx="{sun_x}" cy="{sun_y}" r="{sun_r}"/>'
             f'<text x="{sun_x + sun_r + 12}" y="{sun_y - 2}" class="kt-n kt-left" font-size="{fs[0]}">{E(SUN[0])}</text>'
             f'<text x="{sun_x + sun_r + 12}" y="{sun_y + fs[1] + 3:.0f}" class="kt-s kt-left" font-size="{fs[1]}">{E(SUN[1])}</text></g>']
    leaf_top = sun_y + sun_r + (26 if narrow else 30)
    leaves, leaf_bottom = _pills(LEAVES, per, width, pw, ph, gap, leaf_top, "kt-leaf", fs)
    for n in range(3):                                   # three rays from the sun toward the crown
        x0, y0 = sun_x - 8 + n * 18, sun_y + sun_r + 6 - n * 3          # short, parallel, down toward the leaves
        parts.append(f'<path class="kt-ray" d="M{x0} {y0} l{leaf_top - y0 - 5} {leaf_top - y0 - 5}"/>')
    tw, th = (220, 84) if narrow else (300, 92)
    trunk_top = leaf_bottom + (56 if narrow else 64)
    trunk_bottom = trunk_top + th
    root_top = trunk_bottom + (60 if narrow else 68)
    roots, root_bottom = _pills(ROOTS, per, width, pw, ph, gap, root_top, "kt-root", fs)
    for x, y, _ in leaves:                                # branches: from the trunk's top up to each leaf
        parts.append(f'<path class="kt-branch" d="M{cx:.0f} {trunk_top} C{cx:.0f} {trunk_top - 34} {x:.0f} {leaf_bottom + 34} {x:.0f} {y + ph}"/>')
    for x, y, _ in roots:                                 # roots: from the trunk's foot down to each source
        parts.append(f'<path class="kt-rootline" d="M{cx:.0f} {trunk_bottom} C{cx:.0f} {trunk_bottom + 36} {x:.0f} {root_top - 36} {x:.0f} {y}"/>')
    ground = trunk_bottom + (22 if narrow else 24)
    parts.append(f'<path class="kt-ground" d="M10 {ground} H{width - 10}"/>')
    parts += [p for _, _, p in leaves] + [p for _, _, p in roots]
    ty = trunk_top + th / 2 - fs[1] - 2
    parts.append(f'<g class="kt-trunk"><rect x="{cx - tw / 2:.0f}" y="{trunk_top}" width="{tw}" height="{th}" rx="14"/>'
                 f'<text x="{cx:.0f}" y="{ty:.0f}" class="kt-n" font-size="{fs[0] + 1}">{E(TRUNK[0])}</text>'
                 f'<text x="{cx:.0f}" y="{ty + fs[1] + 8:.0f}" class="kt-s" font-size="{fs[1]}">{E(TRUNK[1])}</text>'
                 f'<text x="{cx:.0f}" y="{ty + 2 * fs[1] + 13:.0f}" class="kt-s" font-size="{fs[1]}">{E(TRUNK[2])}</text></g>')
    height = root_bottom + 14
    return (f'<svg class="cx-svg kt-svg" viewBox="0 0 {width} {height:.0f}" width="{width}" role="img" aria-label="{E(ALT)}">'
            + "".join(parts) + "</svg>")


def figure_html(inner: str) -> str:
    """The figure on the docs page: the drawing (wide and narrow), its caption, and the list of DOCS.md under it."""
    return ('<figure class="cx-fig kt-fig" id="krusgraph-tree"><div class="cx-frame">'
            f'<div class="cx-wide">{svg()}</div><div class="cx-narrow">{svg(narrow=True)}</div></div>'
            f'<figcaption class="muted tiny">{E(CAPTION)}</figcaption></figure>\n{inner}')


def figures() -> dict:
    return {"krusgraph-tree": figure_html}
