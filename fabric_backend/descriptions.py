"""Round DESC1: table and column descriptions for a lakehouse, as a Fabric notebook draft the user reads and runs.

`data_dictionary` writes, by fixed rules, what the plan knows about each table and column: its key and the rule that
found it, what a column refers to, the role and subject area of a table, what a landed SAP text table or a declared rules
file says about a column, and which columns look like personal data by name. Nothing put that text on the tables, so the
lakehouse's table view, the OneLake catalog and a data agent did not see it. `data_dictionary(comments=true)` returns
this module's notebook instead of the Markdown: one Spark SQL statement per table and per column that has something to
say, each with the rules behind its text.

What the notebook does, and what it never does:

- It reads each table's current comments first (DESCRIBE TABLE EXTENDED: metadata, no rows) and skips every table or
  column that already has a comment. It never overwrites one, so running it twice changes nothing the second time.
- It changes nothing while WRITE is False (the default): it lists what it would set and what it skips. With WRITE = True
  it runs `ALTER TABLE … SET TBLPROPERTIES ('comment' = …)` for a table and `ALTER TABLE … ALTER COLUMN … COMMENT …` for a
  column, as the person who runs it, with that person's permissions.
- Every text is one line of at most MAX_CHARS (1 024) characters: Krusgraph's own cap, the length the round's scope set
  for a description; a longer text is cut and ends with "…".
- Names are quoted with backticks (a backtick doubled); texts are Spark SQL string literals (backslash and quote escaped).
- No row value is read or written. A column that looks like personal data by name (privacy.py, rules P1-P6) gets only
  its neutral description: its key and reference, and which rule flagged it; a declared text is left out for it.
- Krusgraph does not run the notebook, create it in Fabric or write to Fabric; no new permission is asked for.

Writing the same texts through OneLake's table metadata API (preview) is a later decision of the founder (docs/DESCRIPTIONS.md,
"Round 2"); nothing here calls it.
"""
from __future__ import annotations

from . import multi_schema as _ms
from . import notebook as _nb
from . import privacy as _privacy
from . import sap_terms as _sap_terms
from .infer import Plan

MAX_CHARS = 1_024
ELLIPSIS = "…"
SOURCE_NOTE = "Written by Krusgraph from the table and column names; each part names the rule behind it."


def clean(text: str, limit: int = MAX_CHARS) -> str:
    """One line (newlines, tabs and runs of spaces become one space), at most `limit` characters."""
    one = " ".join(str(text or "").split())
    return one if len(one) <= limit else one[: limit - len(ELLIPSIS)].rstrip() + ELLIPSIS


def _table_text(plan: Plan, t, a: dict) -> tuple[str, list[str]]:
    L = plan.label
    key, rule = plan.keys.get(t.name, ([], "K3"))
    rules = [L(rule)]
    parts = [f"Key: {'+'.join(key)} (rule {L(rule)})." if key else "No key found (rule K3): not to be used as a dimension."]
    role = a["roles"].get(t.name, {}).get("role")
    if role:
        parts.append(f"Role: {role} (graph analysis).")
    area = next((g["name"] for g in a["areas"] if t.name in g["tables"]), None)
    if area:
        parts.append(f"Subject area: {area}.")
    out = sorted({r.target for r in plan.relationships if r.source == t.name})
    into = sorted({r.source for r in plan.relationships if r.target == t.name})
    if out:
        parts.append(f"Refers to: {', '.join(out)}.")
    if into:
        parts.append(f"Referred to by: {', '.join(into)}.")
    rules += [L(r.rule) for r in plan.relationships if t.name in (r.source, r.target)]
    parts.append(SOURCE_NOTE)
    return " ".join(parts), list(dict.fromkeys(rules))


def _column_text(plan: Plan, t, c: str, personal: dict | None) -> tuple[str, list[str]]:
    L = plan.label
    key, rule = plan.keys.get(t.name, ([], "K3"))
    parts, rules = [], []
    if c in key:
        parts.append(f"Key of {t.name} (rule {L(rule)})." if len(key) == 1 else
                     f"Part of the key {'+'.join(key)} of {t.name} (rule {L(rule)}).")
        rules.append(L(rule))
    for r in plan.relationships:
        if r.source == t.name and c in r.source_cols:
            parts.append(f"Refers to {r.target}.{'+'.join(r.target_cols)} (rule {L(r.rule)}).")
            rules.append(L(r.rule))
    if personal:
        parts.append(f"Looks like personal data by name: {personal['what']} (rule {personal['rule']}).")
        rules.append(personal["rule"])
    else:
        said = _sap_terms.describe(plan, t.name, c)                     # SR4/SR5: only what a landed table or a rules file declares
        if said:
            parts.append(said.rstrip(".") + ".")
            rules.append("declared")
    return " ".join(parts), list(dict.fromkeys(rules))


def texts(plan: Plan, tables: set[str] | None = None) -> list[dict]:
    """One entry per table and per column with something to say, in the plan's order: {table, column (None for the
    table), text, rules, personal}. Deterministic for the same plan."""
    from . import graphs
    a = graphs.analyze(plan)
    flagged = _privacy.personal_columns(plan.schema)
    out = []
    for t in plan.schema:
        if tables is not None and t.name not in tables:
            continue
        text, rules = _table_text(plan, t, a)
        out.append({"table": t.name, "column": None, "text": clean(text), "rules": rules, "personal": None})
        for c in t.column_names:
            f = flagged.get((t.name, c))
            text, rules = _column_text(plan, t, c, f)
            if text:
                out.append({"table": t.name, "column": c, "text": clean(text), "rules": rules,
                            "personal": f["rule"] if f else None})
    return out


def declared(plan: Plan, personal_data: dict | None = None) -> list[str]:
    """Column descriptions a landed SAP text table or a declared rules file gives, one line each, for a data agent's
    data source instructions; columns flagged as personal data are left out. Empty for most plans."""
    personal_data = personal_data or {}
    lines = []
    for t in plan.schema:
        for c in t.column_names:
            if (t.name, c) in personal_data:
                continue
            said = _sap_terms.describe(plan, t.name, c)
            if said:
                lines.append(f"- {t.name}.{c}: {clean(said, 300)}")
    return lines


_HELPERS = '''MAX_CHARS = 1024


def q(*parts):
    """A Spark SQL name with every part in backticks (a backtick doubled)."""
    return ".".join("`" + str(p).replace("`", "``") + "`" for p in parts if p)


def lit(text):
    """A Spark SQL string literal: one line, backslash and single quote escaped."""
    one = " ".join(str(text).split())[:MAX_CHARS]
    return "'" + one.replace("\\\\", "\\\\\\\\").replace("'", "\\\\'") + "'"


def read_comments(name):
    """(table comment, {column in lower case: comment}) from DESCRIBE TABLE EXTENDED: metadata only, no rows."""
    table, cols, detail = "", {}, False
    for r in spark.sql(f"DESCRIBE TABLE EXTENDED {name}").collect():
        n = (r[0] or "").strip()
        if n.startswith("#"):
            detail = detail or n.lower().startswith("# detailed table information")
            continue
        if not n:
            continue
        if detail:
            if n.lower() == "comment":
                table = (r[1] or "").strip()
        else:
            cols.setdefault(n.lower(), (r[2] or "").strip())
    return table, cols


def statement(name, column, text):
    if column is None:
        return f"ALTER TABLE {name} SET TBLPROPERTIES ('comment' = {lit(text)})"
    return f"ALTER TABLE {name} ALTER COLUMN {q(column)} COMMENT {lit(text)}"


counts = {"set": 0, "would set": 0, "kept (already has a comment)": 0, "not found": 0}
seen = {}
for schema, table, column, text, rules in DESCRIPTIONS:
    name = q(schema if USE_SCHEMA else None, table)
    if name not in seen:
        try:
            seen[name] = read_comments(name)
        except Exception as e:                       # the table is not there (or not readable): nothing is changed
            seen[name] = None
            print(f"not found: {name} ({type(e).__name__})")
    now = seen[name]
    what = name + ("" if column is None else "." + q(column))
    if now is None or (column is not None and column.lower() not in now[1]):
        counts["not found"] += 1
        continue
    current = now[0] if column is None else now[1][column.lower()]
    if current:                                      # never overwrite: an existing comment stays as it is
        counts["kept (already has a comment)"] += 1
        print(f"kept: {what} already has a comment")
        continue
    sql = statement(name, column, text)
    if WRITE:
        spark.sql(sql)
        counts["set"] += 1
    else:
        counts["would set"] += 1
        print(f"would set: {sql}  -- rules {rules}")
print(counts)
'''


def notebook(plan: Plan, source: str, schema: str, tables: set[str] | None = None, max_chars: int = 50_000) -> dict:
    """The notebook draft (Fabric's notebook-content.py text), its entries, and the tables left out to stay under
    `max_chars` (pass `tables` to draft those next)."""
    entries = texts(plan, tables)
    order = list(dict.fromkeys(e["table"] for e in entries))

    def build(keep: list[str]) -> str:
        rows = []
        for e in entries:
            if e["table"] not in keep:
                continue
            s, t = _ms.split(schema, e["table"])
            rows.append(f"    ({s!r}, {t!r}, {e['column']!r}, {e['text']!r}, {', '.join(e['rules'])!r}),")
        cells = [
            ("markdown", f"# Table and column descriptions: {source} / {schema}\n\n"
                         "Drafted by Krusgraph (data_dictionary with comments=true) from the plan's keys, relationships and rules. "
                         "Read it, then run it.\n\n"
                         "- With WRITE = False (the default) it changes nothing: it lists what it would set and what it keeps.\n"
                         "- It reads each table's comments first and never overwrites one: a table or column that already has a "
                         "comment is kept as it is.\n"
                         f"- Each text is one line of at most {MAX_CHARS} characters and names the rule behind it.\n"
                         "- It reads metadata only (DESCRIBE TABLE EXTENDED), never rows. Columns that look like personal data "
                         "by name get only their neutral description.\n"
                         "- USE_SCHEMA = False for a lakehouse without schemas."),
            ("parameters", "WRITE = False\nUSE_SCHEMA = True"),
            ("code", "# (schema, table, column or None for the table, text, rules)\nDESCRIPTIONS = [\n" + "\n".join(rows) + "\n]"),
            ("code", _HELPERS),
        ]
        return _nb.fabric_source(cells, _nb.notebook_metadata())

    keep = list(order)
    text = build(keep)
    while len(text) > max_chars and len(keep) > 1:
        keep.pop()
        text = build(keep)
    left_out = [t for t in order if t not in keep]
    shown = [e for e in entries if e["table"] in keep]
    return {"notebook": text, "descriptions": shown, "left_out_tables": left_out,
            "counts": {"tables": sum(1 for e in shown if e["column"] is None),
                       "columns": sum(1 for e in shown if e["column"] is not None),
                       "personal_data_columns": sum(1 for e in shown if e["personal"]),
                       "cut_to_max_chars": sum(1 for e in shown if e["text"].endswith(ELLIPSIS))}}
