"""HARDEN1: names with control characters are refused, in one place.

A table or column name may hold spaces, quotes, brackets, slashes and any letter; every writer quotes those for its own
format. A name with a line ending or another control character is different: TMDL, Turtle, YAML, Markdown, Mermaid and
a comment line in SQL or Python are read line by line, and most of them have no way to write such a character inside a
name. So a name like that is not used:

- where names enter (`leave_out`, called by every reader that makes a Schema): the column, or the table, is left out of
  the schema and the rest is planned and built as usual. A declared key or foreign key that uses a column left out goes
  with it, never shortened to the columns that remain. What was left out is on `Schema.left_out`,
  in the plan's summary, and in the answer of every tool call that read it (`names_left_out`,
  errors.safe);
- where a definition is written from a plan made by hand (`check`): the same names are refused with PlanInputError,
  which says which table it is.

Control characters are Unicode's Cc (line feed, carriage return, tab, U+0085 and the rest) and the two separators
U+2028 and U+2029, which end a line too.
"""
from __future__ import annotations

import contextvars
import json
import re

_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_CONTROLS = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
WHY = "the name holds a line break or another control character"
FIX = "Rename it in the source, or read it through a view that gives it another name."
FIRST = 20                         # names listed in an answer; the count is always there
SHOWN = 80                         # characters of a name shown


def refused(name) -> bool:
    """Whether a name holds a line ending or another control character."""
    return bool(_CONTROL.search(str(name)))


def one_line(text) -> str:
    """Free text (a description, a note) as one line: each run of control characters as one space. Text without one is
    returned as it is."""
    s = str(text)
    return _CONTROLS.sub(" ", s) if _CONTROL.search(s) else s


def shown(name) -> str:
    """A name as an answer can show it: on one line, the control characters as escapes, cut when long."""
    from .codegen import one_line as escaped
    s = str(name)
    return escaped(s if len(s) <= SHOWN else s[:SHOWN] + "…")


def usable(name: str) -> str:
    """The name itself, for a writer that puts it in a definition; PlanInputError when it is refused."""
    if refused(name):
        from .infer import PlanInputError
        raise PlanInputError(f"{shown(name)}: {WHY}. Give it another name.")
    return name


# ------------------------------------------------------------------ where names enter -----------------------------

def leave_out(schema):
    """The schema without the tables and columns whose names are refused; what went is on schema.left_out and noted for
    the call's answer. The schema is changed in place and returned; one without such names is not touched."""
    gone: list[dict] = []
    for key, t in list(schema.tables.items()):
        if refused(t.name):
            del schema.tables[key]
            gone.append({"table": shown(t.name), "why": WHY})
            continue
        bad = {c.name for c in t.columns if refused(c.name)}
        if bad:
            t.columns = [c for c in t.columns if c.name not in bad]
            t.tags = {c: v for c, v in t.tags.items() if c not in bad}
            gone += [{"table": t.name, "column": shown(c), "why": WHY} for c in sorted(bad)]
            if bad & set(t.keys):
                t.keys = []
                gone.append({"table": t.name, "declared_key": True, "why": "a column of it was left out"})
            if not t.columns:
                del schema.tables[key]
                gone.append({"table": t.name, "why": "no column of it is left"})
        for c in t.columns:                                     # a nested type spells its fields' names
            c.data_type = one_line(c.data_type)
    if not gone:
        return schema
    left = {x["table"] for x in gone if set(x) == {"table", "why"}}
    for t in schema:
        keep = []
        for cols, target, tcols in t.foreign_keys:
            if target in left or any(map(refused, (target, *cols, *tcols))):
                gone.append({"table": t.name, "declared_foreign_key": shown(target), "why": "a name of it was left out"})
            else:
                keep.append((cols, target, tcols))
        t.foreign_keys = keep
    schema.left_out = [*(schema.left_out or []), *gone]
    note(gone)
    return schema


def summary_line(gone: list[dict]) -> str:
    """"2 columns and 1 table left out: ...", for the plan's summary and the answer's note."""
    tables = [x["table"] for x in gone if set(x) == {"table", "why"}]
    cols = [f"{x['table']}.{x['column']}" for x in gone if x.get("column")]
    parts = [f"{len(v)} {w if len(v) == 1 else w + 's'}" for v, w in ((tables, "table"), (cols, "column")) if v]
    names = tables + cols
    return (f"{' and '.join(parts)} left out, not planned and not built: {WHY} ({', '.join(names[:3])}"
            + (f" and {len(names) - 3} more" if len(names) > 3 else "") + f"). {FIX}")


# ------------------------------------------------------------------ the call's answer -----------------------------

_NOTED: contextvars.ContextVar[list | None] = contextvars.ContextVar("krusgraph_names_left_out", default=None)


def begin():
    return _NOTED.set([])


def end(token) -> None:
    _NOTED.reset(token)


def note(gone: list[dict] | None) -> None:
    """What a read left out, for the answer of the call it was made in; each once."""
    slot = _NOTED.get()
    if slot is not None:
        slot += [x for x in gone or [] if x not in slot]


def noted() -> dict | None:
    """The answer's `names_left_out`; None when the call left nothing out."""
    gone = _NOTED.get()
    if not gone:
        return None
    return {"note": summary_line(gone), "count": len(gone), "names": gone[:FIRST]}


def with_left_out(text):
    """The tool's JSON answer with `names_left_out` when a read of the call left a name out; any other answer unchanged."""
    if not _NOTED.get() or not isinstance(text, str) or not text.lstrip().startswith("{"):
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict) or "names_left_out" in data:
        return text
    return json.dumps({"names_left_out": noted(), **data}, indent=2, default=str)


# ------------------------------------------------------------------ where definitions are written -----------------

def check(plan_or_schema) -> None:
    """Refuse a plan or a schema made by hand that names a table or column with a control character (PlanInputError)."""
    from .infer import PlanInputError
    schema = getattr(plan_or_schema, "schema", plan_or_schema)
    schema = schema if hasattr(schema, "tables") else plan_or_schema
    usable(schema.schema)
    for t in schema:
        if refused(t.name):
            raise PlanInputError(f"table {shown(t.name)}: {WHY}. {FIX}")
        for c in t.columns:
            if refused(c.name):
                raise PlanInputError(f"table {t.name}: column {shown(c.name)}: {WHY}. {FIX}")
