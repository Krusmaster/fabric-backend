"""PRESCAN1 (round 1): the names pass over the Krusgraph item's own workspace, and the suggested data products it gives.

2026-12-23, round PRESCAN1. Behind the operator switch KRUSGRAPH_PRESCAN=1, off by default. Off, nothing here is
reached: no route is added (workload_routes answers []), /access answers as before (access_flags answers {}), and the
editor shows what it showed before.

What the names pass reads, as the signed-in user (the same delegated tokens as /review; nothing new is asked for):

- one REST listing of the items in the item's own workspace (deploy.list_items), kept to the source item types;
- per source, at most MAX_SOURCES in one pass, in name order: the source by its id (server._resolve_source), its schemas
  with their table counts (workload_api.SCHEMATA_SQL, one query), and per schema with tables the two metadata queries of
  schema.Schema.from_sql (INFORMATION_SCHEMA.COLUMNS and the declared keys), at most MAX_TABLES tables in one pass.

No row is read or counted: the plan is infer.plan(schema) without a connection, so only the rules that read names run
(K0-K5, R0-R4 and the knowledge packs); R5 and every check against the rows need a person's Check, as before. The
suggestions are workload_api.suggest_products (domains.data_products) on that plan, with the catalog's product names from
data_product_match.suggest, ranked by RANK_RULE. No score is shown.

What it gives back is scan.json, which the editor keeps as a part of the Krusgraph item's definition (in the customer's
workspace, next to outputs.json): source and table names, key columns with their rule ids, link rule ids, table and
schema fingerprints (review.table_fingerprints, review.schema_fingerprint) and the time each source was read. Never a
row value. Krusgraph keeps nothing of it on its own side; the answer is made in this call and returned.

A source the person cannot list is never shown: every answer, also one that only shows a saved scan.json (read=false),
lists the workspace first and keeps only the sources the person's own listing has. Listing is not reading: scan.json is
part of the item, so anyone who can open the item can read what it holds, as with review.json and outputs.json. A saved
entry that does not have scan.json's shape is left out (SEC4b), so one edited entry cannot stop the answer. A saved entry whose source answers
another schema fingerprint when read again is replaced, and says what changed (drift.snapshot_diff).
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

SWITCH = "KRUSGRAPH_PRESCAN"
_ON = {"1", "true", "yes", "on"}

MAX_SOURCES = 10            # sources read in one pass; "Read more" sends resume_from for the next ones
MAX_TABLES = 300            # tables read in one pass, over all its sources
VERSION = 1
KIND = "krusgraph-scan"

READING_LINE = "Reading the names of the tables in this workspace…"
NOTHING_COUNTED = "Names only: no row was read or counted. Check against the rows when you plan one."
RANK_RULE = ("Ordered by fixed rules, no score: first what the rows hold (not counted yet in a names pass), then how well "
             "the tables fit a catalog product, then whether a table has an amount or a quantity to sum, then fewer open "
             "items, then more linked tables, then the name.")
EVIDENCE_WORDS = {0: "counted, holds", 1: "partly counted", 2: "by name only, not counted"}
FIT_WORDS = {0: "every role of a catalog product is here", 1: "some roles of a catalog product are here",
             2: "no catalog product"}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


def access_flags(environ=None) -> dict:
    """What /access adds for the editor: {} while the switch is off (the answer is then as before)."""
    return {"prescan": {"max_sources": MAX_SOURCES, "max_tables": MAX_TABLES}} if on(environ) else {}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ------------------------------------------------------------------ the request --------------------------------------

def scan_request(body) -> dict:
    """{workspace, item_id?, read?, resume_from?, previous?}: workspace is the Krusgraph item's own workspace id; read
    false only shows the saved scan.json again for the sources this person can list; previous is the saved scan.json."""
    from .workload_api import BadRequest, _text
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    out = {"workspace": _text(body, "workspace"), "source_name": "", "read": body.get("read", True) is not False}
    if isinstance(body.get("item_id"), str) and body["item_id"].strip():
        out["item_id"] = _text(body, "item_id", None, 64)
    r = body.get("resume_from", 0)
    if not isinstance(r, int) or isinstance(r, bool) or r < 0 or r > 10_000:
        raise BadRequest("'resume_from' is the number of sources already read (a whole number, 0 or more)")
    out["resume_from"] = r
    prev = body.get("previous")
    if prev is not None and not (isinstance(prev, dict) and prev.get("kind") == KIND and isinstance(prev.get("sources"), list)):
        raise BadRequest("'previous' must be the saved scan.json object or null")
    out["previous"] = prev
    return out


# ------------------------------------------------------------------ reading names ------------------------------------

def _listed(workspace: str, headers: dict) -> list[dict]:
    """The sources of the workspace this person's own listing has, in name order (then id): {id, name, type}."""
    from .deploy import SOURCE_ITEM_TYPES, list_items
    out = [{"id": str(it["id"]), "name": str(it.get("displayName") or ""), "type": str(it.get("type") or "")}
           for it in list_items(workspace, headers) if it.get("type") in SOURCE_ITEM_TYPES and it.get("id")]
    return sorted(out, key=lambda x: (x["name"].lower(), x["id"]))


def _schemas(execute) -> list[dict]:
    from . import server as S
    from .workload_api import SCHEMATA_SQL, system_schema, krusgraph_schema
    try:
        rows = list(execute(SCHEMATA_SQL))
    except Exception:  # noqa: BLE001 — an endpoint without SCHEMATA: the schemas that hold tables
        rows = list(execute(S.SCHEMAS_SQL))
    out = []
    for r in rows:
        r = {str(k).upper(): v for k, v in (r.items() if hasattr(r, "items") else zip(("TABLE_SCHEMA", "TABLE_COUNT"), r))}
        name = str(r.get("TABLE_SCHEMA") or "")
        if name and not system_schema(name) and krusgraph_schema(name) != "written":   # never Krusgraph's own output
            out.append({"schema": name, "tables": int(r.get("TABLE_COUNT") or 0)})
    return sorted(out, key=lambda x: x["schema"].lower())


def names_plan(schema):
    """The plan by names alone: no connection, so R5 and every count are left out (infer.plan's own contract)."""
    from .infer import plan
    return plan(schema)


def _rank_facts(p, product: dict, catalog_fit: int) -> dict:
    from . import amounts
    inside = set(product["tables"])
    summable = any(amounts.looks_like_amount(c.name, c.data_type) or amounts.is_quantity(c.name, c.data_type)
                   for t in product["tables"] if t in p.schema for c in p.schema[t].columns)
    doubled = [h for h in amounts.header_amounts(p) if h["header"] in inside and h["line"] in inside]
    ambiguous = [a for a in p.ambiguous if (a.get("table") or a.get("source")) in inside]
    keyless = [t for t in product["tables"] if not p.keys.get(t, ([], ""))[0]]
    return {"evidence": 2, "catalog_fit": catalog_fit, "summable": summable,
            "open": len(doubled) + len(ambiguous) + len(keyless), "doubled": doubled, "ambiguous": ambiguous,
            "keyless": keyless}


def _catalog_fit(match: dict, tables: list[str]) -> tuple[int, str | None]:
    """0: every required role of one catalog product is among these tables; 1: some; 2: none (data_product_match)."""
    from . import data_product_match as DPM
    mine = [x for x in match.get("tables", []) if x["table"] in set(tables) and x.get("confidence") in ("high", "medium")]
    if not mine:
        return 2, None
    prods = DPM._catalog()
    best = None
    for pid in sorted({x["product"] for x in mine}):
        roles = {x["role"] for x in mine if x["product"] == pid}
        req = (prods.get(pid) or {}).get("roles", {}).get("required", [])
        fit = 0 if req and all(r in roles for r in req) else 1
        cand = (fit, -len(roles), pid)
        best = cand if best is None or cand < best else best
    title = (prods.get(best[2]) or {}).get("title", best[2])
    return best[0], title


def rank_key(card: dict) -> tuple:
    """RANK_RULE as a tuple: smaller sorts first; ties go to the name, then the source, then the id."""
    r = card["rank"]
    return (r["evidence"], r["catalog_fit"], 0 if r["summable"] else 1, r["open"], -len(card["tables"]),
            card["name"].lower(), card["source_name"].lower(), card["schema"].lower(), card["id"])


def _cards(p, source: dict, schema: str) -> list[dict]:
    from . import data_product_catalog as DPC, data_product_match as DPM
    from .workload_api import suggest_products
    got = suggest_products(p)
    unread = None                                      # FIX6: a catalog that cannot be read is said on the card
    try:
        match = DPM.suggest(p)
    except DPC.CatalogUnreadable as e:
        match, unread = {"tables": []}, f"not compared with the catalog: {e.file} {e.why}"
    except Exception:  # noqa: BLE001 — the catalog's names are extra; the grouping stands without them
        match = {"tables": []}
    label = getattr(p, "label", None) or (lambda r: r)
    out = []
    for prod in got["products"]:
        fit, title = _catalog_fit(match, prod["tables"])
        facts = _rank_facts(p, prod, fit)
        inside = set(prod["tables"])
        keys = [{"table": t, "columns": list(p.keys[t][0]), "rule": p.keys[t][1], "rule_words": label(p.keys[t][1])}
                for t in prod["tables"] if p.keys.get(t, ([], ""))[0]]
        links = [{"source": r.source, "columns": list(r.source_cols), "target": r.target, "rule": r.rule}
                 for r in p.relationships if r.source in inside and r.target in inside and r.source != r.target]
        open_items = ([f"{h['header']}: {', '.join(h['amount_columns'])} would repeat on every row of {h['line']} in a join "
                       "(doubled total)" for h in facts["doubled"]]
                      + [f"{t}: no key found by the name rules" for t in facts["keyless"]]
                      + [f"{a.get('table') or a.get('source')}.{a.get('column', '')}: more than one table it may point at"
                         for a in facts["ambiguous"]])
        reasons = [EVIDENCE_WORDS[facts["evidence"]],
                   unread or FIT_WORDS[fit] + (f" ({title})" if title else ""),
                   "has an amount or a quantity to sum" if facts["summable"] else "no amount or quantity column by name",
                   f"{len(open_items)} open item(s)", f"{len(prod['tables'])} linked table(s)"]
        out.append({"id": prod["id"], "name": prod["name"], "source": source["id"], "source_name": source["name"],
                    "source_type": source["type"], "schema": schema, "tables": list(prod["tables"]), "keys": keys,
                    "links": links, "open_items": open_items, "catalog": title, "reasons": reasons,
                    "rank": {k: facts[k] for k in ("evidence", "catalog_fit", "summable", "open")}})
    return out


def _schema_entry(s, p) -> dict:
    from .drift import plan_snapshot
    from .review import schema_fingerprint, table_fingerprints
    snap = plan_snapshot(p)
    prints = table_fingerprints(snap)
    return {"schema": s.schema, "fingerprint": schema_fingerprint(snap), "snapshot_tables": snap["tables"],
            "tables": [{"name": t, "fingerprint": prints[t], "columns": len(v["columns"]),
                        **({"key": v["key"], "key_rule": v["key_rule"]} if v["key"] else {})}
                       for t, v in snap["tables"].items()],
            "links": [{"source": r["source"], "columns": r["columns"], "target": r["target"], "rule": r["rule"]}
                      for r in snap["relationships"]]}


def read_source(source: dict, workspace: str, headers: dict, allowance: int, connect=None) -> tuple[dict, int]:
    """(entry, tables read) for one source: its schemas, the names plan of each and the suggestions. `allowance` is
    the tables left in this pass: a schema that does not fit is listed as not read, never cut in half."""
    from . import server as S, budget
    from .schema import Schema
    entry = {"id": source["id"], "name": source["name"], "type": source["type"], "read_at": _now(), "state": "read",
             "schemas": [], "not_read": []}
    if connect is None:
        item = S._resolve_source(workspace, source["id"], headers)
        execute = S._execute_factory(item, S.auth.sql(None))
    else:
        execute = connect(source)
    used = 0
    try:
        for sch in _schemas(execute):
            if sch["tables"] <= 0:
                continue
            if used + sch["tables"] > allowance:
                entry["not_read"].append({"schema": sch["schema"], "tables": sch["tables"],
                                          "why": f"more tables than this pass reads ({MAX_TABLES} in all)"})
                continue
            budget.check("names pass")
            s = Schema.from_sql(execute, sch["schema"])
            if not len(s):
                continue
            used += len(s)
            p = names_plan(s)
            e = _schema_entry(s, p)
            e["suggestions"] = _cards(p, source, s.schema)
            entry["schemas"].append(e)
    finally:
        getattr(execute, "close", lambda: None)()
    if not entry["not_read"]:
        entry.pop("not_read")
    return entry, used


# ------------------------------------------------------------------ the pass -----------------------------------------

def _public(entry: dict) -> dict:
    """An entry as scan.json keeps it: the snapshot used for the comparison stays out (it is in `tables` already)."""
    return {**entry, "schemas": [{k: v for k, v in s.items() if k != "snapshot_tables"} for s in entry.get("schemas", [])]}


def _snap_of(s: dict) -> dict:
    """A saved schema entry as a drift snapshot (tables, keys and links), for snapshot_diff; columns are not kept, so
    a column change is seen through the table's fingerprint."""
    return {"tables": {t["name"]: {"columns": {"#fingerprint": t.get("fingerprint", "")}, "key": t.get("key", []),
                                   "key_rule": t.get("key_rule", "K3")} for t in s.get("tables", [])},
            "relationships": [{**r, "target_columns": []} for r in s.get("links", [])]}


def changed(old: dict | None, new: dict) -> dict | None:
    """What changed for one source since the saved entry, per schema whose fingerprint differs; None when nothing did."""
    from .drift import snapshot_diff
    if not old:
        return None
    before = {s["schema"].lower(): s for s in old.get("schemas", [])}
    out = []
    for s in new.get("schemas", []):
        b = before.get(s["schema"].lower())
        if b is None or b.get("fingerprint") == s.get("fingerprint"):
            continue
        d = snapshot_diff(_snap_of(b), _snap_of(s))
        changed_tables = sorted(t["name"] for t in s.get("tables", []) for o in b.get("tables", [])
                                if t["name"].lower() == o["name"].lower() and t.get("fingerprint") != o.get("fingerprint"))
        out.append({"schema": s["schema"], "was": b.get("fingerprint"), "now": s.get("fingerprint"),
                    "tables_added": d["tables_added"], "tables_removed": d["tables_removed"], "tables_changed": changed_tables})
    gone = sorted(set(before) - {s["schema"].lower() for s in new.get("schemas", [])})
    if gone:
        out.append({"schemas_removed": [before[g]["schema"] for g in gone]})
    return {"since": old.get("read_at"), "schemas": out} if out else None


def stale(entry: dict, fingerprint: str, schema: str) -> bool:
    """True when a saved entry rests on another schema fingerprint than the one read now (decision 8)."""
    for s in entry.get("schemas", []):
        if s["schema"].lower() == schema.lower():
            return s.get("fingerprint") != fingerprint
    return True


def _is_text(v) -> bool:
    return isinstance(v, str)


def _is_count(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _card_ok(c) -> bool:
    r = c.get("rank") if isinstance(c, dict) else None
    return (isinstance(r, dict) and all(_is_count(r.get(k)) for k in ("evidence", "catalog_fit", "open"))
            and isinstance(r.get("summable"), bool) and isinstance(c.get("tables"), list)
            and all(_is_text(c.get(k)) for k in ("name", "source_name", "schema", "id")))


def well_formed(entry) -> bool:
    """SEC4b: a saved scan.json entry with the shape this module writes (what run_scan, changed and ranked read)."""
    if not isinstance(entry, dict) or not _is_text(entry.get("id")) or not isinstance(entry.get("schemas", []), list):
        return False
    for s in entry.get("schemas", []):
        if not isinstance(s, dict) or not _is_text(s.get("schema")):
            return False
        tables, cards = s.get("tables", []), s.get("suggestions", [])
        if not isinstance(tables, list) or not all(isinstance(t, dict) and _is_text(t.get("name")) for t in tables):
            return False
        if not isinstance(cards, list) or not all(_card_ok(c) for c in cards):
            return False
    return True


def ranked(sources: list[dict]) -> list[dict]:
    return sorted((c for e in sources for s in e.get("schemas", []) for c in s.get("suggestions", [])), key=rank_key)


def run_scan(req: dict, clock=time.monotonic, connect=None, listed=None) -> dict:
    """The names pass (read true) or the saved scan.json shown again (read false); both for the sources this person's
    own listing of the workspace has, only."""
    from . import server as S, budget
    from .workload_api import log
    started = clock()
    headers = S._headers(None)
    workspace = S._workspace_id(req["workspace"], headers)
    visible = listed if listed is not None else _listed(workspace, headers)
    ids = {x["id"].lower(): x for x in visible}
    prev = req.get("previous") or {}
    entries = prev.get("sources", []) if isinstance(prev, dict) and isinstance(prev.get("sources", []), list) else []
    saved = {e["id"].lower(): e for e in entries if well_formed(e)}      # SEC4b: a malformed entry is left out
    hidden = sum(1 for k in saved if k not in ids)                 # decision 7: never shown to someone who cannot list it
    kept = {k: {**e, "state": "saved"} for k, e in saved.items() if k in ids}
    start = req.get("resume_from", 0) if req.get("read") else len(visible)
    window = visible[start:start + MAX_SOURCES] if req.get("read") else []
    tables, read, stopped = 0, [], None
    with budget.call():
        for i, src in enumerate(window):
            if budget.expired():
                stopped = start + i
                break
            if tables >= MAX_TABLES:
                stopped = start + i
                break
            try:
                entry, used = read_source(src, workspace, headers, MAX_TABLES - tables, connect=connect)
            except Exception as exc:  # noqa: BLE001 — one source that cannot be read never stops the others
                from .errors import explain
                why = explain(exc, "names pass")
                entry, used = {"id": src["id"], "name": src["name"], "type": src["type"], "read_at": _now(),
                               "state": "not_read", "why": why.get("error", type(exc).__name__),
                               "kind": why.get("kind", "unexpected"), "schemas": []}, 0
            if used == 0 and entry.get("not_read") and tables > 0:   # did not fit after others: the next pass reads it
                stopped = start + i
                break
            was = saved.get(src["id"].lower())
            diff = changed(was, entry) if entry["state"] == "read" else None
            if diff:
                entry["changed"] = diff
            tables += used
            read.append(src["id"].lower())
            kept[src["id"].lower()] = _public(entry)
    if stopped is None and req.get("read") and start + len(window) < len(visible):
        stopped = start + len(window)
    order = [x["id"].lower() for x in visible]
    sources = [kept[k] for k in order if k in kept]
    scan = {"version": VERSION, "kind": KIND, "workspace": workspace, "read_at": _now() if read else prev.get("read_at"),
            "limits": {"sources": MAX_SOURCES, "tables": MAX_TABLES}, "sources": sources,
            "suggestions": ranked(sources), "rank_rule": RANK_RULE,
            "next": {"resume_from": stopped, "left": len(visible) - stopped} if stopped is not None else None}
    log("prescan_pass", read=len(read), tables=tables, shown=len(sources), hidden=hidden, more=stopped is not None,
        seconds=round(clock() - started, 1))
    return {"scan": scan, "hidden": hidden, "read": len(read), "tables": tables,
            "sources_listed": len(visible), "note": NOTHING_COUNTED + " Nothing was created or changed in Fabric."}


def workload_routes(endpoint_of) -> list:
    """POST /workload/v1/scan, only while KRUSGRAPH_PRESCAN is on when the server starts."""
    if not on():
        return []
    from starlette.routing import Route
    from .workload_api import PREFIX
    return [Route(f"{PREFIX}/scan", endpoint_of(scan_request, run_scan, "scan"), methods=["POST", "OPTIONS"])]
