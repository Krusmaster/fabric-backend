"""Round SEC4b (24 December 2026): two operator switches for hardening that can change an answer, off by default.

- KRUSGRAPH_READ_NO_SYNC=1: the read-only address (/mcp/read) also takes out the parameters that ask for a sync of the
  SQL analytics endpoint (sync_sql_endpoint, and its alias refresh_metadata): they are left out of the listed input
  schemas, and a call that sends one runs as if it had not (read_address.py). Off, /mcp/read lists and runs them as
  before. /mcp is not affected either way.
- KRUSGRAPH_NAME_CHECK=1: create_data_agent's answer (the dry run and the Create) lists the table and column names
  that read like text rather than like names (`names_to_check`, below), so that a person sees them before the
  agent's instructions carry them. Nothing is refused or renamed. Off, the answer is byte for byte as before.
"""
from __future__ import annotations

import os

READ_NO_SYNC = "KRUSGRAPH_READ_NO_SYNC"
NAME_CHECK = "KRUSGRAPH_NAME_CHECK"
_ON = {"1", "true", "yes", "on"}

# The parameters of the served tools that ask Fabric to sync the SQL analytics endpoint's metadata (TBL1, PERM1).
SYNC_PARAMS = ("sync_sql_endpoint", "refresh_metadata")

# A name reads like text when it holds a line break or another control character, is longer than this, or has more
# words than WORDS_MAX (words split on spaces only: snake_case and CamelCase names are one word).
NAME_MAX = 64
WORDS_MAX = 3


def _on(name: str, environ=None) -> bool:
    return (os.environ if environ is None else environ).get(name, "").strip().lower() in _ON


def read_no_sync(environ=None) -> bool:
    return _on(READ_NO_SYNC, environ)


def name_check(environ=None) -> bool:
    return _on(NAME_CHECK, environ)


def why_text(name) -> str | None:
    """Why a table or column name reads like text, or None when it reads like a name."""
    if not isinstance(name, str):
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return "has a line break or a control character"
    if len(name) > NAME_MAX:
        return f"is longer than {NAME_MAX} characters"
    if len(name.split()) > WORDS_MAX:
        return f"has more than {WORDS_MAX} words"
    return None


def names_to_check(plan) -> list[dict]:
    """[{table, column?, why}] for the plan's table and column names that read like text, in the plan's order."""
    out = []
    for t in plan.schema:
        why = why_text(t.name)
        if why:
            out.append({"table": t.name, "why": why})
        for c in t.column_names:
            why = why_text(c)
            if why:
                out.append({"table": t.name, "column": c, "why": why})
    return out


def agent_answer(plan, environ=None) -> dict:
    """What create_data_agent's answer gets: {} with the switch off or when every name reads like a name."""
    if not name_check(environ):
        return {}
    found = names_to_check(plan)
    if not found:
        return {}
    return {"names_to_check": {
        "names": found,
        "said": (f"{len(found)} name(s) in the source read like text rather than like table or column names. The agent's "
                 "instructions and examples carry the names as they are; look at them before you create the agent, "
                 "and rename them in the source if they are not what you expect.")}}
