"""ARCH1 (2) (21 December 2026): the docs diagram "What the app reads and builds", with Microsoft's Fabric item icons.

One figure on one docs page (/docs/hosting-and-permissions/architecture): the sources in the reader's Fabric workspace,
Krusgraph in the middle, and the items the guided app builds. It is HTML and CSS in the site's tokens (site.css,
".fa-"), so it follows the light and the dark theme and reads at 390 px and at 1280 px.

The icons are Microsoft's, from the npm package `@fabric-msft/svg-icons` at the exact version in
static/fabric-icons/manifest.json, copied byte for byte and shown as <img>, scaled evenly, each beside the name of
the Fabric item it stands for. They are not under this repository's MIT licence; Microsoft's terms (Microsoft Learn,
"Microsoft Fabric product, experience, and item icons") permit them "in architectural diagrams, training materials, or
documentation", so this figure is for the docs page only: not the front page, not a film, not a post. No Microsoft icon
stands for Krusgraph, which is drawn with its own mark (static/favicon.svg). The package has no item icon for the API
for GraphQL, so that item is named in words only.

Every label is read where the code keeps it: the sources and how far each is tested from tool_status.SOURCES, the
several-lakehouses path from shortcut_plan.py and guided_lakehouses.py (schema shortcuts into one product lakehouse,
only between lakehouses with schemas), and the built items from guided_build.OUTPUTS and OUTPUTS_STUDIO (the second
only while the app's experimental view is switched on). A kind this module does not know raises, so a new output
cannot be left out of the picture without a test failing.
"""
from __future__ import annotations

import html
import json
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "static" / "fabric-icons"
SERVED = "/static/fabric-icons"
MARK = "/static/favicon.svg"                      # Krusgraph's own mark, the one the site's tab shows
PAGE = "/docs/hosting-and-permissions/architecture"
TERMS = "https://learn.microsoft.com/en-us/fabric/fundamentals/icons"
CREDIT = "Fabric item icons © Microsoft, used unchanged under Microsoft's terms for architecture diagrams and documentation"
NOT_MIT = "They are not under this repository's MIT licence."
INDEPENDENT = "Krusgraph is independent and not a Microsoft product, and Microsoft does not endorse it."

# A source's Fabric item type name (tool_status.SOURCES) -> its icon file.
SOURCE_ICON = {"Lakehouse": "lakehouse_48_item.svg", "Warehouse": "data_warehouse_48_item.svg",
               "SQL database": "sql_database_48_item.svg"}
# An output of the app's build (guided_build.OUTPUTS, OUTPUTS_STUDIO) -> (the Fabric item's name, its icon file or None,
# what it is for). The pipeline's Create also makes its check notebook (pipeline.py: three notebooks, then the pipeline).
KIND = {
    "silver_notebook": ("Notebook", "notebook_48_item.svg", "silver: one row per key"),
    "gold_views": ("Notebook", "notebook_48_item.svg", "gold views"),
    "pipeline": ("Pipeline", "pipeline_48_item.svg", "runs silver, gold, then the check"),
    "semantic_model": ("Semantic model", "semantic_model_48_item.svg", "for Power BI"),
    "report": ("Report", "report_48_item.svg", "on the semantic model"),
    "data_agent": ("Data agent", "data_agent_48_item.svg", "answers questions"),
    "graphql": ("API for GraphQL", None, "for a website or an app"),
    "ontology": ("Ontology", "ontology_48_item.svg", "entities and their links"),
}
CHECK = ("Notebook", "notebook_48_item.svg", "the check, made with the pipeline")
EXPERIMENTAL = "experimental in the app"
TAG = "experimental"                            # the short word on the item; the words under the figure say the rest
STEPS = ("Reads with your own Microsoft sign-in", "Finds keys and links by fixed rules, no AI model",
         "Counts them on your rows", "Gives you the decisions that are unclear", "Shows a dry run of every item",
         "Creates only after you confirm the names")
USES = ("A website or an app reads through the API for GraphQL", "People ask the data agent in their own words",
        "Power BI reports read the semantic model",
        "Microsoft Foundry, through its Fabric IQ tool (preview): steps you take yourself, not yet tested by Krusgraph")


@lru_cache(maxsize=1)
def manifest() -> dict:
    return json.loads((DIR / "manifest.json").read_text(encoding="utf-8"))


def _label(file: str) -> str:
    return manifest()["files"][file]["label"]


def sources() -> list[tuple[str, str, str]]:
    """(the item's name, its icon file, how far it is tested), in tool_status's order."""
    from . import tool_status as ts
    out = []
    for name, tested in ts.SOURCES:
        if name not in SOURCE_ICON:
            raise ValueError(f"fabric_diagram.py has no icon for the source {name!r}")
        out.append((name, SOURCE_ICON[name], ts.source_word(tested)))
    return out


def several() -> dict:
    """The several-lakehouses path, in shortcut_plan's and guided_lakehouses' own terms."""
    from . import guided_lakehouses as gl
    from . import shortcut_plan as sp
    doc = " ".join((sp.__doc__ or "").split())
    for needed in ("schema shortcuts", "Only a schema-enabled source lakehouse is offered", "nothing is deleted"):
        if needed not in doc:
            raise ValueError("shortcut_plan.py no longer says what the docs diagram says: " + needed)
    if "Nothing is copied" not in gl.WORDS["lakehouses_line"]:
        raise ValueError("guided_lakehouses.py no longer says nothing is copied; the docs diagram does")
    return {"min": gl.MIN_LAKEHOUSES, "max": sp.MAX_SHORTCUTS}


def built() -> list[tuple[str, str | None, str, bool]]:
    """(the item's name, its icon file or None, what it is for, experimental in the app), in the build's own order."""
    from . import guided_build as gb
    out = []
    for kinds, experimental in ((gb.OUTPUTS, False), (gb.OUTPUTS_STUDIO, True)):
        for kind, _short in kinds:
            if kind not in KIND:
                raise ValueError(f"fabric_diagram.py does not know the app's output {kind!r}")
            out.append((*KIND[kind], experimental))
            if kind == "pipeline":
                out.append((*CHECK, False))
    return out


def icons_used() -> list[str]:
    files = [f for _n, f, _w in sources()] + [f for _n, f, _r, _x in built() if f]
    return sorted(set(files))


def _count(n: int) -> str:
    return {2: "two", 3: "three"}.get(n, str(n))


def _low(name: str) -> str:
    return name if name in ("SQL database", "API for GraphQL") else name.lower()


def _item(name: str, file: str | None, role: str, tag: str = "") -> str:
    E = html.escape
    if file is not None and _label(file) != name:
        raise ValueError(f"{file} is Microsoft's icon for {_label(file)!r}, not for {name!r}")
    img = (f'<img class="fa-ic" src="{SERVED}/{file}" width="48" height="48" alt="" loading="lazy" decoding="async">'
           if file else '<span class="fa-ic fa-noic" aria-hidden="true"></span>')
    more = f'<span class="fa-tag">{E(tag)}</span>' if tag else ""
    return (f'<li class="fa-item">{img}<span class="fa-txt"><span class="fa-name">{E(name)}</span>'
            f'<span class="fa-role">{E(role)}</span>{more}</span></li>')


def figure(inner: str) -> str:
    E = html.escape
    s = several()
    one = "".join(_item(n, f, w) for n, f, w in sources())
    lake = SOURCE_ICON["Lakehouse"]
    many = (_item("Lakehouse", lake, "a source, with schemas") * s["min"]
            + _item("Lakehouse", lake, "the product lakehouse: one schema shortcut per source schema"))
    made = "".join(_item(n, f, r, TAG if x else "") for n, f, r, x in built())
    steps = "".join(f"<li>{E(t)}</li>" for t in STEPS)
    uses = "".join(f"<li>{E(t)}</li>" for t in USES)
    return (
        '<figure class="fa-fig" id="fabric-diagram" aria-labelledby="fabric-diagram-cap">\n<div class="fa-flow">\n'
        '<div class="fa-lane fa-src"><p class="fa-h">Your Fabric workspace: the sources</p>\n'
        f'<p class="fa-sub">One source</p>\n<ul class="fa-items">{one}</ul>\n'
        f'<p class="fa-sub">Or several lakehouses, through schema shortcuts. Nothing is copied.</p>\n<ul class="fa-items">{many}</ul></div>\n'
        '<p class="fa-go"><span>read only, as you</span></p>\n'
        f'<div class="fa-lane fa-kg"><p class="fa-h"><img class="fa-mark" src="{MARK}" width="44" height="44" alt=""> '
        f'<span>Krusgraph</span> <span class="fa-role">{E(_role())}</span></p>\n'
        f'<ol class="fa-steps">{steps}</ol></div>\n'
        '<p class="fa-go"><span>created through Fabric\'s REST APIs, after your yes</span></p>\n'
        '<div class="fa-lane fa-built"><p class="fa-h">Built in your Fabric workspace</p>\n'
        f'<ul class="fa-items">{made}</ul></div>\n'
        '<p class="fa-go"><span>then you use it</span></p>\n'
        f'<div class="fa-lane fa-use"><p class="fa-h">Ways to use it</p>\n<ul class="fa-uses">{uses}</ul></div>\n'
        '</div>\n'
        '<figcaption id="fabric-diagram-cap" class="muted tiny">What the app reads and what it builds, each Fabric item '
        f'with its name. {E(CREDIT)} (<a href="{TERMS}">Microsoft Learn</a>). {E(NOT_MIT)} {E(INDEPENDENT)}</figcaption>\n'
        '</figure>' + inner)


def _role() -> str:
    """APP2: the label next to Krusgraph follows APMKT1's switch (ways_in.app_open), as /ways does."""
    from . import ways_in
    return "the app, open to everyone who signs in" if ways_in.app_open() else "the app, in a closed test"


def _app_words() -> str:
    from . import ways_in
    return ways_in.app_line()


def words_md() -> str:
    """The same picture as a numbered list: the text under the figure, and all the .md twin of the page keeps."""
    s = several()
    src = [f"a {_low(n)} ({w})" for n, _f, w in sources()]
    src = ", ".join(src[:-1]) + " or " + src[-1]
    solid = [(n, r) for n, _f, r, x in built() if not x]
    extra = [n for n, _f, _r, x in built() if x]
    made = ", ".join(f"a {_low(n)} ({r})" for n, r in solid[:-1]) + f" and a {_low(solid[-1][0])} ({solid[-1][1]})"
    lines = [
        "**The same in words**", "",
        f"1. **Your Fabric workspace: the sources.** The app reads one source: {src}. With {_count(s['min'])} or more lakehouses "
        "that have schemas, it makes one schema shortcut per source schema in one product lakehouse, after a dry run and "
        f"your confirm, at most {s['max']} in that lakehouse. Nothing is copied.",
        "2. **Krusgraph.** It " + "; ".join(t[0].lower() + t[1:] for t in STEPS) + ". "
        "While it reads, nothing is changed.",
        f"3. **Built in your Fabric workspace.** After your yes, through Fabric's REST APIs: {made}. "
        "The check notebook writes one row per check to a health table in the lakehouse: names, statuses and counts, never a "
        f"row value. The {' and the '.join(_low(n) for n in extra)} are {EXPERIMENTAL} and off by default. Each one is an "
        "ordinary Fabric item, and nothing is ever deleted.",
        "4. **Ways to use it.** " + ". ".join(USES) + ".",
        "", f"{_app_words()} The item icons in the picture are Microsoft's and are not under this "
        f"repository's MIT licence; [Microsoft's terms]({TERMS}) allow them in architecture diagrams and documentation.",
    ]
    return "\n".join(lines)
