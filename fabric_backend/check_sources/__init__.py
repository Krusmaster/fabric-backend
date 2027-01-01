"""/check's "Where is your data?": keys and links in Snowflake, Databricks, MySQL or MariaDB, seen and counted without a
connection (round CHKSRC1, each behind a switch of its own).

The person runs one query in their own tool, pastes the result, sees the map, runs a second query that only counts, and
pastes that: the same path as for PostgreSQL (check_postgres.py, SUPA1). The server's part is static text: the page with
the queries, the script and the worker's file. What is pasted is read by the same Python in the visitor's browser.

    common.py                                what a pasted result, the map and the words have in common, PostgreSQL's too
    flow.py                                  the steps for the three databases here
    snowflake.py, databricks.py, mysql.py    one each: the catalog query, quoting, types, which keys hold, the SQL to add one
    page.py                                  the chooser and the panel

    KRUSGRAPH_CHECK_SNOWFLAKE, KRUSGRAPH_CHECK_DATABRICKS, KRUSGRAPH_CHECK_MYSQL      1, true, yes or on; off otherwise

All three off: the page, the worker and the files under /static are as they were. docs/CHECK-SOURCES.md has the sources
and what was run.
"""
from __future__ import annotations

from . import common

ENV = {"snowflake": "KRUSGRAPH_CHECK_SNOWFLAKE", "databricks": "KRUSGRAPH_CHECK_DATABRICKS", "mysql": "KRUSGRAPH_CHECK_MYSQL"}
LABELS = {"snowflake": "Snowflake", "databricks": "Databricks", "mysql": "MySQL or MariaDB"}


def on() -> tuple[str, ...]:
    """The databases whose switch is on, in the order the page lists them; read on every request."""
    return tuple(k for k, env in ENV.items() if common.flag(env))


def page_vars() -> dict[str, str]:
    """{{#IF CHECK_MYSQL}} and the like on the system pages: their text about the panel is there while it is."""
    return {"CHECK_" + k.upper(): "1" if common.flag(env) else "" for k, env in ENV.items()}


def databases() -> dict:
    """{id: Database} of the three, in the order the page lists them."""
    from . import databricks, mysql, snowflake
    return {d.id: d for d in (snowflake.Snowflake(), databricks.Databricks(), mysql.MySQL())}


def answer(ask: dict) -> dict:
    """One step of the panel: {database, step: map | count | result, text, chosen, counts}. {ok: False, kind, says} when
    what was pasted cannot be used; never raises for it."""
    from . import flow
    db = databases().get(str((ask or {}).get("database")))
    if db is None:
        return {"ok": False, "kind": "wrong", "says": "Choose where your data is first."}
    return common.guarded({
        "map": lambda a: flow.map_step(db, a.get("text"), LABELS),
        "count": lambda a: flow.count_step(db, a.get("text"), a.get("chosen"), LABELS),
        "result": lambda a: flow.result_step(db, a.get("text"), a.get("counts"), a.get("chosen"), LABELS)}, ask)
