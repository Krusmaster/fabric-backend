"""Round DBPATH1 (27 December 2026): source cards for PostgreSQL, Oracle, MySQL and IBM Db2, behind KRUSGRAPH_DB_EXPORT
(off by default: every card list, plan and answer stays as before, byte for byte).

The cards lie in fabric_backend/sources/databases/ and follow the SQL Server card: no fixed object list, the route by
rules I4 (mirroring) and I5 (Copy job), what must be in place first and who does it, the limits, and the questions to ask.
Their facts are from Microsoft Learn, read on 27 December 2026; what no page said is marked `unverified`. With the
switch on, ingest_plan.cards() reads them with the others, and `has` takes two more words (WORDS).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).with_name("sources") / "databases"
WORDS = {"postgres_azure": "PostgreSQL runs on Azure Database for PostgreSQL flexible server (not the Burstable tier)",
         "oracle_log_mining": "the Oracle administrator allows ARCHIVELOG mode and supplemental logging"}


def on(environ=None) -> bool:
    from .migrate.dbexport import on as _on
    return _on(environ)


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    out = {}
    for p in sorted(DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        data.pop("switch", None)                       # said in the file for its reader; on() is what decides
        out[data["card"]] = {**data, "card_path": f"sources/databases/{p.name}"}
    return out


def cards(environ=None) -> dict[str, dict]:
    """{card id: card} of sources/databases/ with the switch on (a copy); {} with it off."""
    return json.loads(json.dumps(_load())) if on(environ) else {}


def words(base: dict[str, str], environ=None) -> dict[str, str]:
    """ingest_plan.HAS, with WORDS when the switch is on."""
    return {**base, **WORDS} if on(environ) else base
