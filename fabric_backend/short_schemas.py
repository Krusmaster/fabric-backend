"""SWALL3 (28 December 2026): tools/list without the argument titles that only repeat the argument's name, behind the
operator switch KRUSGRAPH_SHORT_SCHEMAS (off by default: every listing is as before).

The input schemas are generated from the tools' signatures, and the generator gives every argument a `title` made from its
name ("Show Personal Data" for `show_personal_data`), and the schema itself one made from the tool's name
("sample_rowsArguments"). With every tool listed that is about 8 percent of the listing's text.

Is it safe to leave out?
- MCP specification, revision 2025-11-25: `inputSchema` is a JSON Schema whose `properties` are open objects; it asks for
  no title in them. A tool's own display name is `title` and `annotations.title`, which stay.
- JSON Schema validation, 2020-12, section 9.1: `title` can be used "to decorate a user interface"; it validates nothing.
- The MCP Python SDK's main branch leaves these titles out itself: "They only repeat the property key; titles set
  explicitly with Field(title=...) are kept" (UntitledJsonSchema). The rule here is the same.
- A client that draws a form from the schema may show the argument's name in place of the title. No client's form was tried.

What is taken out, and nothing else: in an input schema, the `title` of a property when it is the one made from the
property's name, and the schema's own `title` when it is the one made from the tool's name. A title that says something else, a property that is itself named title, the tool's title and
annotations, the descriptions, types, defaults and the output schema stay. The registered tool is never changed.
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_SHORT_SCHEMAS"
_ON = {"1", "true", "yes", "on"}


def on(environ=None) -> bool:
    """Read at every listing."""
    return (os.environ if environ is None else environ).get(FLAG, "").strip().lower() in _ON


def generated(name: str) -> str:
    """The title the schema generator makes from an argument's name."""
    return name.replace("_", " ").title()


def without_titles(schema):
    """A copy of a JSON Schema without the property titles that repeat the property's name."""
    if isinstance(schema, list):
        return [without_titles(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for key, value in schema.items():
        if key == "properties" and isinstance(value, dict):
            out[key] = {name: _property(name, p) for name, p in value.items()}
        elif key in ("default", "const", "enum", "examples"):          # values, not schemas
            out[key] = value
        else:
            out[key] = without_titles(value)
    return out


def _property(name: str, schema):
    p = without_titles(schema)
    if isinstance(p, dict) and p.get("title") == generated(name):
        del p["title"]
    return p


def listing(tools: list, environ=None) -> list:
    """tools/list under the switch: the same list when it is off."""
    if not on(environ):
        return tools
    return [t.model_copy(update={"input_schema": _input(t.name, t.input_schema)}) for t in tools]


def _input(tool: str, schema: dict) -> dict:
    out = without_titles(schema)
    if out.get("title") == f"{tool}Arguments":
        del out["title"]
    return out
