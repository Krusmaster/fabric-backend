"""2026-12-27, round XL4: rule C1, code lists (docs/SMOOTH/COMBINE-SOURCES.md section 2, docs/XSYS1-DESIGN.md 3.5).

Behind the operator switch KRUSGRAPH_CODE_LISTS (off by default; off, no answer changes and no query runs).

Currency, country, unit and date mean the same in every system, apart from spelling. C1 binds a column to a shared
conformed dimension (`dim_currency`, `dim_country`, `dim_unit`, `dim_date`) only when **every** filled value of the
column is in the public list, counted on the rows. A value outside the list is a finding with its row count; it is
never mapped, guessed or forced in. No AI, no fuzzy matching, no network at run time: the lists are small static files
in `fabric_backend/code_lists/`, each with its source, commit and the date it was read.

**Which columns** (by name and type only):

- currency: `amounts.is_currency_column` (WAERS, WAERK, RWCUR, currency, CurrencyIsoCode, valuta), against ISO 4217;
- country: a text column named LAND1, country, land, country_code, CountryIsoCode, against ISO 3166-1, alpha-2 or
  alpha-3, whichever holds more of the rows (a column that mixes the two has the other form as findings);
- unit: `amounts.is_unit_column` (MEINS, VRKME, uom, unit), against UN/ECE Recommendation 20 (common codes; SAP's
  internal units such as ST or KG are not Rec 20 codes and are reported as findings, never translated);
- date: a column typed date, datetime or timestamp (the database already holds calendar dates: one query reads the
  filled rows and the first and last date), or a text or integer column named as a date (a last word date or datum, an
  SAP field such as ERDAT or FKDAT, an M3 field such as OAORDT) whose values must be calendar dates written YYYYMMDD
  or YYYY-MM-DD. `00000000`, `0` and other non-dates are findings.

**The counts.** One read-only statement per code column: its values with their row counts (`GROUP BY`), at most
MAX_DISTINCT + 1 values, so a column with more distinct values is "not counted" with that reason; one per table for
its typed date columns. At most `max_items` statements. Values are compared after trimming and in upper case; the rows
whose stored spelling differs from the list's only by spaces or case are counted as `normalised_rows`, so whoever
builds the dimension knows to trim and upper-case.

**A column binds** (verdict `bound`) when it has filled rows and none outside the list. A column with filled rows
outside the list is a `finding`; with no filled rows, `no_values` (nothing to bind). `dimensions` names, per
dimension, the columns bound to it across the plan's schemas: those columns share one dimension.

**Currencies are not added up.** `currencies(result)` gives, per currency column, how many ISO 4217 currencies C1
counted and whether any value was outside the list. level_measures.respect_units reads it (validation["code_lists"]):
a measure over an amount in that currency keeps its plain sum only when C1 counted exactly one currency and nothing
outside ISO 4217; otherwise no plain sum is written (the refusal: the measure has a value only per currency, blank
where the rows mix currencies). `gold_warnings(spec, plan)` says, for the gold views (which hold no measures), which
column a sum over a view's amount must be split by.
"""
from __future__ import annotations

import datetime as _dt
import functools
import os
import re
from pathlib import Path

from . import amounts as _amounts
from .dialects import Dialect, of as dialect_of

SWITCH = "KRUSGRAPH_CODE_LISTS"
RULE = "C1"
MAX_DISTINCT = 2000            # a code column with more distinct values is no code list; dates: MAX_DATES
MAX_DATES = 20000
MAX_ITEMS = 20                 # statements per call
MAX_SHOWN = 20                 # values outside the list shown per column (all are counted)
_DIR = Path(__file__).with_name("code_lists")

LISTS = {
    "currency": {"dimension": "dim_currency", "list": "ISO 4217", "file": "iso4217.txt"},
    "country": {"dimension": "dim_country", "list": "ISO 3166-1", "file": "iso3166.txt"},
    "unit": {"dimension": "dim_unit", "list": "UN/ECE Recommendation 20", "file": "unece_rec20.txt"},
    "date": {"dimension": "dim_date", "list": "calendar date", "file": None},
}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def _read(name: str) -> tuple[dict, list[str]]:
    """The header (`# key: value` lines, continuation lines joined) and the code lines of one list file."""
    head: dict[str, str] = {}
    rows: list[str] = []
    key = None
    for line in (_DIR / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            m = re.match(r"#\s*([a-z]+):\s*(.*)$", line)
            if m:
                key = m.group(1)
                head[key] = m.group(2).strip()
            elif key and line[1:].strip():
                head[key] += " " + line[1:].strip()
        elif line.strip():
            rows.append(line.rstrip("\n"))
    return head, rows


@functools.lru_cache(maxsize=None)
def codes(kind: str) -> dict[str, frozenset[str]]:
    """{form: codes}: currency {"ISO 4217"}, country {"alpha-2", "alpha-3"}, unit {"Rec 20"}."""
    _, rows = _read(LISTS[kind]["file"])
    if kind == "country":
        pairs = [r.split("\t") for r in rows]
        return {"alpha-2": frozenset(a for a, _ in pairs), "alpha-3": frozenset(b for _, b in pairs)}
    return {LISTS[kind]["list"]: frozenset(rows)}


@functools.lru_cache(maxsize=None)
def sources() -> dict[str, dict]:
    """Per list: its file, source, the date it was read and its reuse note, as the file's header says."""
    out = {}
    for kind, spec in LISTS.items():
        if spec["file"]:
            head, rows = _read(spec["file"])
            out[kind] = {"list": spec["list"], "file": f"fabric_backend/code_lists/{spec['file']}", "codes": len(rows),
                         "source": head.get("source", ""), "read": head.get("read", ""), "reuse": head.get("reuse", "")}
    return out


# ---------------------------------------------------------------------------------------------------- the columns ----
_COUNTRY_SAP = {"land1", "lland", "country"}
_COUNTRY_WORDS = {"country", "land", "landkod", "countrycode", "countryiso"}
_DATE_TYPES = ("date", "datetime", "datetime2", "smalldatetime", "timestamp", "timestamp_ntz", "datetimeoffset")
_SAP_DATE = re.compile(r"^[A-Z0-9]{2,3}DAT$")          # ERDAT, AEDAT, FKDAT, BUDAT, AUDAT
_M3_DATE = re.compile(r"^[A-Z]{2}[A-Z0-9]{2}DT$")       # OAORDT, OBDWDT


def _base(sql_type: str) -> str:
    return (sql_type or "unknown").lower().split("(")[0].strip()


def is_country_column(column: str, sql_type: str = "nvarchar") -> bool:
    """LAND1, country, land, country_code, CountryIsoCode (never country_name or a number)."""
    if not _amounts._label(sql_type):
        return False
    words = _amounts._words(column)
    if not words:
        return False
    if column.lower() in _COUNTRY_SAP:
        return True
    return words[-1] in _COUNTRY_WORDS or (words[-1] in ("code", "iso", "isocode", "alpha2", "alpha3")
                                           and any(w in ("country", "land") for w in words))


def date_form(column: str, sql_type: str = "nvarchar") -> str | None:
    """"typed" for a date or timestamp column; "written" for a text or integer column named as a date; else None."""
    base = _base(sql_type)
    if base in _DATE_TYPES:
        return "typed"
    if not (_amounts._label(sql_type) or base in ("int", "bigint", "integer", "decimal", "numeric", "number")):
        return None
    words = _amounts._words(column)
    if words and words[-1] in ("date", "datum") or _SAP_DATE.match(column) or _M3_DATE.match(column):
        return "written"
    return None


def kind_of(column: str, sql_type: str) -> str | None:
    if _amounts.is_currency_column(column, sql_type):
        return "currency"
    if _amounts.is_unit_column(column, sql_type):
        return "unit"
    if is_country_column(column, sql_type):
        return "country"
    if date_form(column, sql_type):
        return "date"
    return None


def columns(plan) -> list[dict]:
    """The candidate columns of the plan, in plan order: {table, column, kind, form}."""
    from .dataverse_meta import SYSTEM_COLUMNS
    from .prefixed_names import plain                              # LEFT1: VBRK~WAERK in VBRK is a currency column
    system = {c.lower() for c in SYSTEM_COLUMNS}
    out = []
    for t in plan.schema:
        for c in t.columns:
            if c.name.lower() in system:
                continue
            name = plain(t.name, c.name)
            k = kind_of(name, c.data_type)
            if k:
                out.append({"table": t.name, "column": c.name, "kind": k,
                            "form": date_form(name, c.data_type) if k == "date" else "code"})
    return out


# ----------------------------------------------------------------------------------------------------- the counts ----
def values_sql(schema: str, table: str, column: str, n: int, dialect: Dialect) -> str:
    """One read-only statement: the filled values of one column with their row counts, at most n values."""
    q = dialect.quote(column)
    return dialect.select(f"{q} AS v, {dialect.count}(*) AS n",
                          f" FROM {dialect.table(schema, table)} WHERE {q} IS NOT NULL GROUP BY {q}", n=n)


def dates_sql(schema: str, table: str, cols: list[str], dialect: Dialect) -> str:
    """One read-only statement for the typed date columns of one table: filled rows, first and last date."""
    q, count = dialect.quote, dialect.count
    parts = []
    for i, c in enumerate(cols):
        parts += [f"{count}({q(c)}) AS f{i}", f"MIN({q(c)}) AS a{i}", f"MAX({q(c)}) AS b{i}"]
    return "SELECT " + ", ".join(parts) + f" FROM {dialect.table(schema, table)}"


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _is_date(text: str) -> bool:
    s = text.strip()
    m = re.fullmatch(r"(\d{4})-?(\d{2})-?(\d{2})", s)
    if not m or ("-" in s and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s)):
        return False
    try:
        _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return True
    except ValueError:
        return False


def _text(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


def judge(kind: str, rows: list[dict]) -> dict:
    """The verdict for one code or written-date column from its (value, rows) pairs. Pure: the tests call it directly."""
    pairs = [(_text(r.get("v")), _int(r.get("n"))) for r in rows if r.get("v") is not None]
    filled = sum(n for _, n in pairs)
    out = {"filled_rows": filled, "distinct": len(pairs)}
    if kind == "date":
        good = {v for v, _ in pairs if _is_date(v)}
        form, normalised = "YYYYMMDD or YYYY-MM-DD", 0
    else:
        forms = codes(kind)
        hits = {f: sum(n for v, n in pairs if v.strip().upper() in s) for f, s in forms.items()}
        form = max(hits, key=lambda f: (hits[f], f == next(iter(forms))))
        good = {v for v, _ in pairs if v.strip().upper() in forms[form]}
        normalised = sum(n for v, n in pairs if v in good and v != v.strip().upper())
    outside = sorted(((v, n) for v, n in pairs if v not in good), key=lambda x: (-x[1], x[0]))
    out.update({"form": form, "in_list_rows": filled - sum(n for _, n in outside),
                "in_list_distinct": len(good), "outside_rows": sum(n for _, n in outside),
                "outside_distinct": len(outside),
                "outside": [{"value": v if v.strip() else "(blank)", "rows": n} for v, n in outside[:MAX_SHOWN]]})
    if normalised:
        out["normalised_rows"] = normalised
    if kind == "date" and good:
        digits = sorted(v.strip().replace("-", "") for v in good)
        out["first"], out["last"] = digits[0], digits[-1]
    out["verdict"] = "no_values" if not filled else ("bound" if not outside else "finding")
    return out


def count(plan, execute, max_items: int = MAX_ITEMS) -> dict:
    """C1 over the plan's candidate columns, with read-only statements on `execute`. {} when the plan has none."""
    from . import switches
    cand = columns(plan)
    if not cand:
        return {}
    dialect = dialect_of(execute)
    schema = plan.schema.schema or "dbo"
    hide = switches.no_row_values()
    results: list[dict] = []
    asked = 0
    typed: dict[str, list[dict]] = {}
    for c in cand:
        if c["form"] == "typed":
            typed.setdefault(c["table"], []).append(c)
            continue
        entry = {"table": c["table"], "column": c["column"], "kind": c["kind"], "list": LISTS[c["kind"]]["list"],
                 "dimension": LISTS[c["kind"]]["dimension"]}
        if asked >= max_items:
            results.append({**entry, "verdict": "not_counted", "why": f"max_items ({max_items} statements) was used up"})
            continue
        asked += 1
        cap = MAX_DATES if c["kind"] == "date" else MAX_DISTINCT
        try:
            rows = execute(values_sql(schema, c["table"], c["column"], cap + 1, dialect))
        except Exception as e:                                       # noqa: BLE001 - one column, the rest go on
            results.append({**entry, "verdict": "not_counted", "why": f"the query failed: {str(e)[:160]}"})
            continue
        if len(rows) > cap:
            results.append({**entry, "verdict": "not_counted", "why": f"more than {cap} distinct values: not a code list"})
            continue
        results.append({**entry, **judge(c["kind"], rows)})
    for table, cols in typed.items():
        entries = [{"table": table, "column": c["column"], "kind": "date", "list": LISTS["date"]["list"],
                    "dimension": "dim_date", "form": "typed"} for c in cols]
        if asked >= max_items:
            results += [{**e, "verdict": "not_counted", "why": f"max_items ({max_items} statements) was used up"} for e in entries]
            continue
        asked += 1
        try:
            row = execute(dates_sql(schema, table, [c["column"] for c in cols], dialect))[0]
        except Exception as e:                                       # noqa: BLE001
            results += [{**e, "verdict": "not_counted", "why": f"the query failed: {str(e)[:160]}"} for e in entries]
            continue
        for i, e in enumerate(entries):
            filled = _int(row.get(f"f{i}"))
            e.update({"filled_rows": filled, "outside_rows": 0, "outside": [],
                      "verdict": "bound" if filled else "no_values"})
            if filled:
                e["first"], e["last"] = str(row.get(f"a{i}"))[:10], str(row.get(f"b{i}"))[:10]
            results.append(e)
    order = {(c["table"], c["column"]): i for i, c in enumerate(cand)}
    results.sort(key=lambda r: order[(r["table"], r["column"])])
    if hide:
        for r in results:
            r["outside"] = [{"value": "(value removed)", "rows": o["rows"]} for o in r.get("outside", [])]
            for k in ("first", "last"):
                r.pop(k, None)
    return summarise(results, schema)


def summarise(results: list[dict], schema: str = "") -> dict:
    from . import multi_schema
    dims: dict[str, dict] = {}
    for r in results:
        if r["verdict"] == "bound":
            d = dims.setdefault(r["dimension"], {"list": r["list"], "columns": []})
            d["columns"].append(f"{r['table']}.{r['column']}")
    findings = [{"table": r["table"], "column": r["column"], "kind": r["kind"], "list": r["list"],
                 "outside_rows": r["outside_rows"], "outside_distinct": r.get("outside_distinct", 0),
                 "of_rows": r["filled_rows"], "outside": r["outside"],
                 "said": f"{r['table']}.{r['column']}: {r['outside_rows']} of {r['filled_rows']} filled rows hold a value that is "
                         f"not in {r['list']}; not bound to {r['dimension']}, nothing mapped"}
                for r in results if r["verdict"] == "finding"]
    bound = sum(1 for r in results if r["verdict"] == "bound")
    parts = multi_schema.parts(schema) if "+" in (schema or "") else []
    summary = (f"C1: {bound} of {len(results)} code-list and date columns bound to a shared dimension (every filled value in the "
               f"public list), {len(findings)} with values outside the list (findings, not bound)"
               + ("; " + str(sum(1 for r in results if r['verdict'] == 'not_counted')) + " not counted"
                  if any(r["verdict"] == "not_counted" for r in results) else ""))
    out = {"rule": RULE, "summary": summary, "columns": results, "dimensions": dims, "findings": findings,
           "lists": {k: {x: v[x] for x in ("list", "file", "read")} for k, v in sources().items()}}
    if parts:
        out["across_schemas"] = {d: sorted({c.split(".", 1)[0] for c in v["columns"]}) for d, v in dims.items()}
    return out


# ------------------------------------------------------------------------------------------------ the currencies ----
def currencies(result: dict | None) -> dict[str, dict]:
    """{"table.column": {"currencies": n in ISO 4217, "outside_rows": n, "verdict": ...}} for the counted currency columns."""
    out = {}
    for r in (result or {}).get("columns", []):
        if r.get("kind") == "currency" and r.get("verdict") in ("bound", "finding", "no_values"):
            out[f"{r['table']}.{r['column']}"] = {"currencies": r.get("in_list_distinct", 0), "outside_rows": r.get("outside_rows", 0),
                                                  "verdict": r["verdict"]}
    return out


def gold_warnings(spec: dict, plan) -> list[dict]:
    """For each gold view: the amounts it carries and the currency column a sum over the view must be split by (names
    only; a gold view holds no measure, so nothing is refused there, it is said)."""
    from .prefixed_names import plain
    from .semantic_model import summarize_by
    refs = {(r.source, c.lower()) for r in plan.relationships for c in r.source_cols}
    out = []
    for v in spec.get("views", []):
        cols = v.get("columns", [])
        present = {(c["table"], c["column"]) for c in cols}
        for c in cols:
            t, name = c["table"], c["column"]
            col = next((x for x in plan.schema[t].columns if x.name == name), None)
            key = plan.keys.get(t, ([], ""))[0]
            field = plain(t, name)
            words = _amounts._words(field)
            if col is None or summarize_by(field, col.data_type, (t, name.lower()) in refs or name in key) != "sum" \
                    or _amounts.is_unit_price(field, col.data_type) or _amounts.is_quantity_like(field, col.data_type) \
                    or (words and words[-1] in ("rate", "ratio", "percent", "percentage", "pct", "procent")):
                continue
            lab = _amounts.label_columns(plan, t, name, "currency")
            if lab["where"] == "none":
                continue
            inside = [f"{a}.{b}" for a, b in lab["columns"] if (a, b) in present]
            missing = [f"{a}.{b}" for a, b in lab["columns"] if (a, b) not in present]
            out.append({"view": v["name"], "table": t, "column": name, "split_by": inside,
                        "said": (f"{t}.{name} is in the currency of {', '.join(inside)}: a sum over {v['name']} adds currencies "
                                 f"unless it is grouped by that column" if inside else
                                 f"{t}.{name} is in the currency of " + (", ".join(missing) or "a column that is not here")
                                 + f", which {v['name']} does not carry: do not sum it over this view")})
    return out
