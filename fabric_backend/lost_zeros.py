"""Round COPREAD1, 1 January 2027: rule Z1, the trace of lost leading zeros (docs/LOST-ZEROS.md).

Behind the operator switch KRUSGRAPH_LOST_ZEROS (off by default; off, no answer changes and no query runs).

An import that reads 001245 as a number writes 1245, and the key no longer meets the same key in another table. It is
common with files. Fabric's file transformation of Excel does it by design: "Schema inference is always enabled for
Excel files. Identifiers with leading zeros ... are converted to integers, which removes the leading zeros" (LEARN).
Z1 looks for the trace in any source:

- one side of a link keeps its zeros: a text column where nearly every value of digits has one and the same width, and
  some of them start with a zero (widths_sql);
- the other side is a whole-number column, or a text column with shorter values of digits;
- rows that find no match as text do find one when the short side is padded to that width (count_sql).

propose.recount, which validate_plan always runs on a link with orphans, strips zeros on both sides. Z1 adds the width,
the distinct values, the matches to expect by chance, which side lost its zeros and an expression to review. It also
looks at a link between a number and a text that has no orphans: SQL Server turns the text into a number when it compares
the two (PRECEDENCE), so the check counts no orphans, while a Direct Lake model needs the same type on both sides
(DIRECT_LAKE).

**How it counts.** Both sides are cast to text and trimmed first, so a stray space is never called a lost zero. Only
values of digits, shorter than the width, are padded: letters, a minus sign and a value of zeros only are left alone. Rows
and distinct values are both counted. At most three statements per link and direction, MAX_LINKS links a call.

**By chance.** Two number series that have nothing to do with each other can meet when padded. `by_chance` is how many
distinct matches to expect if the numbers were spread evenly: short values in the range where matches were found, times
the share of that range's numbers that the other side uses. A key numbered 1, 2, 3 ... uses them all, so every number
matches and the count proves nothing: the state is then `may_be_chance`, whatever the share.

Counts and names only, never a value. Nothing is changed: the expression is text for a person to review.
"""
from __future__ import annotations

import os
import re

from . import budget as _budget
from .dialects import Dialect, TSQL, of as dialect_of

SWITCH = "KRUSGRAPH_LOST_ZEROS"
RULE = "Z1"
MAX_LINKS = 20                 # links looked at per call
SAME_WIDTH = 0.95              # this share of the distinct values of digits has the one width
MAX_WIDTH = 40
MIN_DISTINCT = 5               # fewer distinct matches than this say too little
SHARE = 0.5                    # of the rows without a match, for "likely"
CHANCE_SHARE = 0.5             # expected by chance, as a share of the distinct matches: from here on, no conclusion

LEARN = {"title": "Shortcut transformations (file), Excel limitations (preview)", "read": "1 January 2027",
         "url": "https://learn.microsoft.com/en-us/fabric/onelake/shortcuts/transformations#excel-limitations"}
PRECEDENCE = {"title": "Data type precedence (Transact-SQL)", "read": "1 January 2027",
              "url": "https://learn.microsoft.com/en-us/sql/t-sql/data-types/data-type-precedence-transact-sql"}
DIRECT_LAKE = {"title": "Direct Lake overview, considerations and limitations", "read": "1 January 2027",
               "url": "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview"}

LIKELY, PART, CHANCE, FEW = "likely", "part_of_the_orphans", "may_be_chance", "too_few_to_say"
STATE_WORDS = {
    LIKELY: "This looks like leading zeros lost on the way in.",
    PART: "Some of the rows look like leading zeros lost on the way in; the others miss their match for another reason.",
    CHANCE: ("The count cannot tell: about as many would match by chance, because the other side uses most of the numbers in "
             "that range. Ask someone who knows the numbers if the two columns mean the same thing."),
    FEW: f"Fewer than {MIN_DISTINCT} different values match, which is too few to say anything.",
}
EXCEL_COLUMNS = ("__filepath__", "__sheetname__")     # LEARN: the two columns the Excel transformation adds
EXCEL_TRAPS = (
    "Leading zeros are removed from identifiers: 001245 becomes 1245.",
    "A formula gives the value the workbook was last saved with, so it can be old or empty.",
    "Reading starts in cell A1, so a title above the table, or a sum below it, becomes rows.",
    "A workbook with more than 25 sheets is skipped, and so is one with a sensitivity label.",
)

_WHOLE = {"bigint", "smallint", "tinyint", "integer", "int", "long", "short", "byte"}
_TEXT = {"nvarchar", "varchar", "nchar", "char", "string", "sysname", "text", "ntext"}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def _kind(data_type: str) -> str:
    base = str(data_type or "").lower().split("(")[0].strip()
    return "whole" if base in _WHOLE else "text" if base in _TEXT else ""


def _column_kind(plan, table: str, column: str) -> str:
    return next((_kind(c.data_type) for c in plan.schema[table].columns if c.name.lower() == column.lower()), "")


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# ------------------------------------------------------------------------------------------------- the statements ----
def _trimmed(expr: str, d: Dialect) -> str:
    return f"LTRIM(RTRIM(CAST({expr} AS {'STRING' if d.name == 'databricks' else 'NVARCHAR(4000)'})))"


def _digits(expr: str, d: Dialect) -> str:
    """The value is digits only. The ten digits are written out: a range such as 0-9 follows the collation's order."""
    if d.name == "databricks":
        return f"{expr} RLIKE '^[0-9]+$'"
    return f"({expr} <> '' AND PATINDEX('%[^0123456789]%', {expr}) = 0)"


def pad(expr: str, width: int, d: Dialect = TSQL) -> str:
    """`expr`, a trimmed text, with leading zeros up to `width` when it is digits and shorter; else as it is
    (zeros only is no number and stays)."""
    zeros = "0" * int(width)
    return (f"CASE WHEN {_digits(expr, d)} AND LEN({expr}) < {int(width)} AND REPLACE({expr}, '0', '') <> '' "
            f"THEN SUBSTRING(CONCAT('{zeros}', {expr}), LEN({expr}) + 1, {int(width)}) ELSE {expr} END")


def expression(column: str, width: int, d: Dialect = TSQL, whole: bool = False) -> str:
    """The expression to review: the one the count used, on the column itself. For a whole-number column a shorter one that
    gives the same text (tests/test_copread1_lost_zeros.py compares them)."""
    col = d.quote(column)
    if not whole:
        return pad(_trimmed(col, d), width, d)
    upto = f"BETWEEN 1 AND {'9' * (int(width) - 1)}" if 1 < width <= 19 else "> 0"
    text = "STRING" if d.name == "databricks" else "VARCHAR(40)"
    return f"CASE WHEN {col} {upto} THEN RIGHT(CONCAT('{'0' * int(width)}', {col}), {int(width)}) ELSE CAST({col} AS {text}) END"


def widths_sql(schema: str, table: str, column: str, d: Dialect = TSQL) -> str:
    """The distinct values of digits per width, and how many of them start with a zero. Zeros only is no number."""
    col = d.quote(column)
    return (f"SELECT LEN(d.v) AS width, {d.count}(*) AS n, SUM(CASE WHEN SUBSTRING(d.v, 1, 1) = '0' THEN 1 ELSE 0 END) AS zeros "
            f"FROM (SELECT DISTINCT {_trimmed(col, d)} AS v FROM {d.table(schema, table)} WHERE {col} IS NOT NULL) AS d "
            f"WHERE {_digits('d.v', d)} AND REPLACE(d.v, '0', '') <> '' GROUP BY LEN(d.v)")


def _side(schema: str, table: str, cols: list[str], widths: dict[int, int], d: Dialect) -> str:
    """The rows of one side with a value in every key column, as trimmed text k0, k1, ..."""
    forms = [_trimmed(d.quote(c), d) for c in cols]
    has = " AND ".join([f"{d.quote(c)} IS NOT NULL" for c in cols] + [f"{f} <> ''" for f in forms]
                       + [f"REPLACE({forms[i]}, '0', '') <> ''" for i in widths])
    return f"SELECT {', '.join(f'{f} AS k{i}' for i, f in enumerate(forms))} FROM {d.table(schema, table)} WHERE {has}"


def count_sql(schema: str, source: str, source_cols: list[str], target: str, target_cols: list[str], widths: dict[int, int],
              lost: str, main: int = 0, d: Dialect = TSQL, ends: bool = True) -> str:
    """One statement: rows and distinct values with a value, without a match as text, and of those the ones that match once
    the columns in `widths` ({position: width}) are padded on the `lost` side ("source" or "target"). `ends` adds the
    first and the last matched number of column `main`, for range_sql; the statement shown in the answer has counts only."""
    n = range(len(source_cols))
    ks = ", ".join(f"r.k{i}" for i in n)

    def padded(alias: str, side: str) -> list[str]:
        return [pad(f"{alias}.k{i}", widths[i], d) if i in widths and lost == side else f"{alias}.k{i}" for i in n]
    src, tgt = _side(schema, source, source_cols, widths, d), _side(schema, target, target_cols, widths, d)
    z = ", ".join(f"{e} AS p{i}" for i, e in enumerate(padded("r", "target")))
    own = padded("x", "source")
    miss, hit = "w.k0 IS NULL", "w.k0 IS NULL AND z.p0 IS NOT NULL"
    shown = own[main] if lost == "source" else f"x.k{main}"
    seen = f"{hit} AND {_digits(f'x.k{main}', d)}"                     # the numbers only, for the range by_chance looks at
    return (f"SELECT SUM(x.n) AS with_value, {d.count}(*) AS distinct_values, SUM(CASE WHEN {miss} THEN x.n ELSE 0 END) AS orphans, "
            f"SUM(CASE WHEN {miss} THEN 1 ELSE 0 END) AS orphan_values, SUM(CASE WHEN {hit} THEN x.n ELSE 0 END) AS matched, "
            f"SUM(CASE WHEN {hit} THEN 1 ELSE 0 END) AS matched_values"
            + (f", MIN(CASE WHEN {seen} THEN {shown} END) AS lo, MAX(CASE WHEN {seen} THEN {shown} END) AS hi" if ends else "") +
            f" FROM (SELECT {ks}, {d.count}(*) AS n FROM ({src}) AS r GROUP BY {ks}) AS x "
            f"LEFT JOIN (SELECT DISTINCT {ks} FROM ({tgt}) AS r) AS w ON {' AND '.join(f'x.k{i} = w.k{i}' for i in n)} "
            f"LEFT JOIN (SELECT DISTINCT {z} FROM ({tgt}) AS r) AS z ON {' AND '.join(f'{e} = z.p{i}' for i, e in enumerate(own))}")


def range_sql(schema: str, kept: tuple[str, str], short: tuple[str, str], width: int, lo: str, hi: str, d: Dialect = TSQL) -> str:
    """How many distinct values each side has between the first and the last match, and the short side's distinct values
    before and after padding. `lo` and `hi` are digits (checked by the caller); this statement is never shown."""
    def values(side: tuple[str, str]) -> str:
        col = d.quote(side[1])
        return f"SELECT DISTINCT {_trimmed(col, d)} AS v FROM {d.table(schema, side[0])} WHERE {col} IS NOT NULL"
    p = pad("s.v", width, d)
    return (f"SELECT (SELECT {d.count}(*) FROM ({values(kept)}) AS k WHERE {_digits('k.v', d)} AND LEN(k.v) = {int(width)} "
            f"AND k.v BETWEEN '{lo}' AND '{hi}') AS kept_values, "
            f"SUM(CASE WHEN {_digits('s.v', d)} AND LEN(s.v) < {int(width)} AND {p} BETWEEN '{lo}' AND '{hi}' THEN 1 ELSE 0 END) AS short_values, "
            f"{d.count}(*) AS before_padding, {d.count}(DISTINCT {p}) AS after_padding FROM ({values(short)}) AS s")


# ------------------------------------------------------------------------------------------------------- the rule ----
def one_width(rows: list[dict]) -> tuple[int | None, str]:
    """(the width a column keeps its zeros at, "") or (None, why not), from widths_sql's rows."""
    got = [(_int(r.get("width")), _int(r.get("n")), _int(r.get("zeros"))) for r in rows]
    total = sum(n for _w, n, _z in got)
    if not total or not sum(z for _w, _n, z in got):
        return None, "no value starts with a zero"
    width, n, zeros = max(got, key=lambda g: (g[1], g[0]))
    if n < SAME_WIDTH * total:
        return None, f"the values that are digits have {len(got)} different lengths, so there is no one width to pad to"
    if not zeros:
        return None, "the values of the usual length do not start with a zero"
    if width > MAX_WIDTH:
        return None, f"the values are longer than {MAX_WIDTH} characters"
    return width, ""


def _shorter(rows: list[dict], width: int) -> bool:
    return any(_int(r.get("width")) < width and _int(r.get("n")) for r in rows)


def judge(orphans: int, matched: int, matched_values: int, by_chance: float | None) -> str:
    if matched_values < MIN_DISTINCT:
        return FEW
    if by_chance is None or by_chance >= CHANCE_SHARE * matched_values:
        return CHANCE
    return LIKELY if matched >= SHARE * orphans else PART


class _Look:
    """One call's look at the links: it runs the statements, counts them and remembers each column's widths."""

    def __init__(self, plan, execute):
        self.plan, self.execute, self.d = plan, execute, dialect_of(execute)
        self.schema, self.statements, self.seen = plan.schema.schema, 0, {}

    def run(self, sql: str) -> list[dict]:
        self.statements += 1
        return list(self.execute(sql))

    def widths(self, table: str, column: str) -> list[dict]:
        if (table, column) not in self.seen:
            self.seen[(table, column)] = self.run(widths_sql(self.schema, table, column, self.d))
        return self.seen[(table, column)]

    def kind(self, table: str, column: str) -> str:
        return _column_kind(self.plan, table, column)

    def direction(self, link: dict, lost: str) -> tuple[dict[int, int], list[str]]:
        """({position: width}, why not) for the key columns that `lost` may have lost zeros in."""
        kept = "target" if lost == "source" else "source"
        out, why = {}, []
        for i, (k, s) in enumerate(zip(link[kept + "_cols"], link[lost + "_cols"])):
            if self.kind(link[kept], k) != "text" or not self.kind(link[lost], s):
                continue
            width, reason = one_width(self.widths(link[kept], k))
            if width is None:
                if "different lengths" in reason:
                    why.append(f"{link[kept]}.{k}: {reason}")
            elif self.kind(link[lost], s) == "whole" or _shorter(self.widths(link[lost], s), width):
                out[i] = width
        return out, why

    def count(self, link: dict, lost: str, widths: dict[int, int]) -> dict | None:
        kept = "target" if lost == "source" else "source"
        main = max(widths, key=lambda i: (widths[i], i))
        args = (self.schema, link["source"], link["source_cols"], link["target"], link["target_cols"], widths, lost, main, self.d)
        row = (self.run(count_sql(*args)) or [{}])[0]
        got = {k: _int(row.get(k)) for k in ("with_value", "distinct_values", "orphans", "orphan_values", "matched", "matched_values")}
        if not got["matched"]:
            return None
        chance = before = after = None
        lo, hi = str(row.get("lo") or ""), str(row.get("hi") or "")
        if re.fullmatch(r"[0-9]+", lo) and re.fullmatch(r"[0-9]+", hi) and int(hi) >= int(lo):
            r = (self.run(range_sql(self.schema, (link[kept], link[kept + "_cols"][main]), (link[lost], link[lost + "_cols"][main]),
                                    widths[main], lo, hi, self.d)) or [{}])[0]
            span = int(hi) - int(lo) + 1
            chance = min(_int(r.get("short_values")) * _int(r.get("kept_values")) / span, float(got["matched_values"]))
            before, after = _int(r.get("before_padding")), _int(r.get("after_padding"))
        return {**got, "lost": lost, "widths": widths, "main": main, "by_chance": chance, "sql": count_sql(*args, ends=False),
                "collapse": (before - after) if lost == "target" and before is not None and len(widths) == 1
                and len(link["target_cols"]) == 1 else 0}


def links(plan, counted: dict[int, dict] | None = None, scope=None) -> list[dict]:
    """The links to look at: the plan's relationships, and the ones proposed because they hold only after a conversion.
    Two text columns only when the check counted orphans; a number against a text always."""
    out, seen = [], set()
    found = [(i, r.source, list(r.source_cols), r.target, list(r.target_cols), False) for i, r in enumerate(plan.relationships)]
    found += [(None, x["source"], list(x["source_cols"]), x["target"], list(x["target_cols"]), True)
              for x in getattr(plan, "proposed", None) or [] if x.get("kind") == "conversion" and x.get("source_cols") and x.get("target_cols")]
    for i, s, sc, t, tc, proposed in found:
        key = (s, tuple(sc), t, tuple(tc))
        if key in seen or len(sc) != len(tc) or (scope is not None and s not in scope and t not in scope):
            continue
        kinds = [(_column_kind(plan, s, a), _column_kind(plan, t, b)) for a, b in zip(sc, tc)]
        mixed = any({a, b} == {"whole", "text"} for a, b in kinds)
        orphans = _int(((counted or {}).get(i) or {}).get("orphans"))
        if mixed or (("text", "text") in kinds and (proposed or orphans)):
            seen.add(key)
            out.append({"source": s, "source_cols": sc, "target": t, "target_cols": tc, "proposed": proposed, "mixed": mixed,
                        "check_orphans": None if i is None or i not in (counted or {}) else orphans})
    return out


def from_excel(plan, table: str) -> bool:
    return set(EXCEL_COLUMNS) <= {c.name.lower() for c in plan.schema[table].columns}


def _names(table: str, cols: list[str]) -> str:
    return ", ".join(f"{table}.{c}" for c in cols)


def _values(n: int) -> str:
    return f"{n} different value{'' if n == 1 else 's'}"


def finding(plan, link: dict, got: dict, d: Dialect = TSQL) -> dict:
    lost, kept = got["lost"], "target" if got["lost"] == "source" else "source"
    short, full = link[lost], link[kept]
    at = sorted(got["widths"])
    short_cols, full_cols = [link[lost + "_cols"][i] for i in at], [link[kept + "_cols"][i] for i in at]
    width = " and ".join(str(got["widths"][i]) for i in at)
    state = judge(got["orphans"], got["matched"], got["matched_values"], got["by_chance"])
    said = (f"{got['matched']} of {got['orphans']} orphans match when padded to {width} characters: rows of {link['source']} whose "
            f"{' + '.join(link['source_cols'])} is not in {link['target']} as written ({got['matched_values']} of {_values(got['orphan_values'])}).")
    if got["by_chance"] is not None:
        few = "fewer than 1" if got["by_chance"] < 1 else f"about {round(got['by_chance'])}"
        said += f" By chance, {few} of the {got['matched_values']} would match."
    said += " " + (STATE_WORDS[state] if got["by_chance"] is not None or state == FEW else
                   "How many would match by chance could not be counted, so the count alone says too little.")
    out = {"link": f"{_names(link['source'], link['source_cols'])} -> {_names(link['target'], link['target_cols'])}", "state": state, "said": said,
           "zeros_kept_in": _names(full, full_cols), "zeros_missing_in": _names(short, short_cols),
           "width": {c: got["widths"][i] for c, i in zip(short_cols, at)},
           "counts": {k: got[k] for k in ("with_value", "distinct_values", "orphans", "orphan_values", "matched", "matched_values")}
           | {"share_of_orphans": round(got["matched"] / got["orphans"], 4),
              "by_chance": None if got["by_chance"] is None else round(got["by_chance"], 1)}}
    if link["mixed"] and link["check_orphans"] == 0:
        out["why_the_check_says_it_holds"] = (
            "The check found no orphans because one column is a number and the other a text: the database turns the text into a "
            "number when it compares them, so the zeros do not count. A Direct Lake model needs the same type on both sides.")
        out["sources"] = [PRECEDENCE, DIRECT_LAKE]
    if state in (LIKELY, PART):
        excel = from_excel(plan, short)
        do = [(f"Fix it where {short} is loaded. It comes from Fabric's transformation of Excel files, which always guesses the types and "
               "turns such a number into a whole number. Microsoft's page names no setting for it, and does not say that formatting the "
               "cells as text helps. Load the workbook with a tool where you choose the column's type, and choose text."
               if excel else
               f"Fix it where {short} is loaded: find the step that made {' and '.join(short_cols)} a number, and read it as text there."),
              ("If the file itself holds the number without its zeros, no import can bring them back. Ask whoever exports it, or use the "
               "expression below in the layer after."),
              "Count again after the change, before anything is built on the link."]
        out["do"] = do
        out["to_review"] = {"for": f"{'T-SQL' if d.name == 'tsql' else 'SQL'}, a text with its zeros back. Krusgraph has not changed anything.",
                            "expressions": [f"{expression(c, got['widths'][i], d, _column_kind(plan, short, c) == 'whole')} AS {d.quote(c)}"
                                            for c, i in zip(short_cols, at)]}
        if excel:
            out.setdefault("sources", []).append(LEARN)
        if got["collapse"]:
            out["to_review"]["warning"] = (f"{got['collapse']} value(s) of {short}.{short_cols[0]} become the same as another one when padded, so the "
                                           "key would repeat. Look at those rows first.")
    out["sql"] = got["sql"]
    return out


def before_a_fix(found: dict, source: str, columns: str) -> str:
    """What to read before the orphans of a link are put in quarantine (fix_plan.propose): they may only lack their zeros."""
    want = _names(source, [c.strip() for c in re.split(r"[+,]", columns)]).lower()
    for f in found.get("findings") or []:
        if f["state"] in (LIKELY, PART) and f["link"].split(" -> ")[0].lower() == want:
            return f["said"] + " Put the zeros back first: this fix would move rows that do have a match."
    return ""


_ORDER = {LIKELY: 0, PART: 1, CHANCE: 2, FEW: 3}


def count(plan, execute, counted: dict[int, dict] | None = None, scope=None) -> dict:
    """Z1 over the links of a plan: {rule, summary, findings, looked_at, statements, changes, ...}, or {} when there is no
    link to look at and no table from an Excel file. `counted`: {position in plan.relationships: the check's entry}."""
    look = _Look(plan, execute)
    todo = links(plan, counted, scope)
    findings, not_said, looked = [], [], 0
    for link in todo[:MAX_LINKS]:
        name = f"{_names(link['source'], link['source_cols'])} -> {_names(link['target'], link['target_cols'])}"
        if _budget.expired():
            not_said.append({"link": name, "why": _budget.NOT_CHECKED})
            continue
        try:
            best, reasons = None, []
            for lost in ("source", "target"):
                widths, why = look.direction(link, lost)
                reasons += why
                got = look.count(link, lost, widths) if widths else None
                if got and (best is None or got["matched"] > best["matched"]):
                    best = got
        except Exception as e:                                       # noqa: BLE001 - the class only: a message can quote a value
            if isinstance(e, _budget.TimeUp) or _budget.expired():
                not_said.append({"link": name, "why": _budget.NOT_CHECKED})
            else:
                not_said.append({"link": name, "why": f"not counted: the query could not run ({type(e).__name__})"})
            continue
        looked += 1
        if best:
            findings.append(finding(plan, link, best, look.d))
        elif reasons:
            not_said.append({"link": name, "why": "; ".join(dict.fromkeys(reasons))})
    excel = [t.name for t in plan.schema if (scope is None or t.name in scope) and from_excel(plan, t.name)]
    if not todo and not excel:
        return {}
    findings.sort(key=lambda f: (_ORDER[f["state"]], -f["counts"]["matched"]))
    clear = sum(1 for f in findings if f["state"] in (LIKELY, PART))
    out = {"rule": RULE, "summary": (f"Links looked at: {looked}. With the trace of lost leading zeros: {clear}."
                                     if looked else "No link was looked at for lost leading zeros."),
           "findings": findings, "looked_at": looked, "statements": look.statements,
           "changes": "nothing: counts only, and the expression is for you to review"}
    if not_said:
        out["not_said"] = not_said
    if len(todo) > MAX_LINKS:
        out["not_looked_at"] = len(todo) - MAX_LINKS
    if excel:
        out["from_excel_files"] = {"tables": excel, "how_known": f"they have the columns {' and '.join(EXCEL_COLUMNS)}, which Fabric's Excel "
                                   "transformation adds", "know_this": list(EXCEL_TRAPS), "source": LEARN}
    return out
