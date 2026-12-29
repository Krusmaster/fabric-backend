"""OSSIE2 (29 December 2026): which DAX aggregation a column's type allows.

A SQL aggregation and a DAX aggregation with the same name do not take the same columns. Microsoft's reference says:
- COUNT: "TRUE/FALSE values are not supported"; for such a column "use the COUNTA function"
  (https://learn.microsoft.com/en-us/dax/count-function-dax). COUNTA counts the values that are not blank and supports
  the Boolean type (https://learn.microsoft.com/en-us/dax/counta-function-dax).
- MIN and MAX: "TRUE/FALSE values are not supported" (https://learn.microsoft.com/en-us/dax/min-function-dax,
  https://learn.microsoft.com/en-us/dax/max-function-dax). MINA and MAXA read TRUE/FALSE and answer with a number, so
  they are no equivalent and nothing is written in their place.
- SUM and AVERAGE take numbers (https://learn.microsoft.com/en-us/dax/sum-function-dax,
  https://learn.microsoft.com/en-us/dax/average-function-dax).

The type is the column's SQL type as the schema has it. A column whose type is not known is counted with COUNTA, which
fits every type, and nothing else is held against it. declared_rules.py (a KPI from a rules file) and ossie_check.py (a
metric from an Ossie document) ask here before they write or accept DAX."""
from __future__ import annotations

SQL_TO_DAX = {"SUM": "SUM", "AVG": "AVERAGE", "MIN": "MIN", "MAX": "MAX", "COUNT": "COUNT"}
_NUMBERS = ("int64", "double", "decimal")
_WORDS = {"boolean": "TRUE/FALSE", "dateTime": "a date or time", "string": "text", "binary": "binary"}


def kind(sql_type: str | None) -> str | None:
    """The tabular type (semantic_model.data_type), or None when the schema does not say."""
    from .semantic_model import data_type
    base = (sql_type or "").lower().split("(")[0].strip()
    return None if base in ("", "unknown") else data_type(base)


def problem(function: str, sql_type: str | None) -> str | None:
    """Why this DAX function does not take a column of this type; None when it does, or when the type is not known."""
    k, fn = kind(sql_type), function.upper()
    if k is None:
        return None
    if fn in ("SUM", "AVERAGE") and k not in _NUMBERS:
        return f"the column is {_WORDS.get(k, k)} ({sql_type}) and DAX {fn} needs a number"
    if fn in ("MIN", "MAX", "COUNT") and k in ("boolean", "binary"):
        return f"the column is {_WORDS[k]} ({sql_type}), which DAX {fn} does not support"
    return None


def function_for(sql_function: str, distinct: bool, sql_type: str | None) -> tuple[str | None, str | None]:
    """(the DAX function for a SQL aggregation of one column, None), or (None, why DAX has no equivalent). COUNT skips
    NULL in SQL and COUNTA skips blanks in DAX, for every type; COUNT(DISTINCT) skips NULL as DISTINCTCOUNTNOBLANK does."""
    fn = sql_function.upper()
    if distinct:
        return ("DISTINCTCOUNTNOBLANK", None) if fn == "COUNT" else (None, f"{fn}(DISTINCT ...) has no single DAX aggregation")
    dax = SQL_TO_DAX[fn]
    if fn == "COUNT" and (kind(sql_type) is None or problem(dax, sql_type)):
        return "COUNTA", None
    why = problem(dax, sql_type)
    return (None, why) if why else (dax, None)
