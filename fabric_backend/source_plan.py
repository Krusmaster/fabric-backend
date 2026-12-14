"""The source plan: which source objects a list of requirements needs, and which of them have landed (round IN2).

Written 13 December 2026 by round IN2. A business intent ("KPI for order to cash") is written as requirements, one per
line, as for requirements_draft. The source plan says, for that list, which SAP objects are needed, each with its key,
the columns the rules read, its change-date (delta) columns, its personal-data columns, a proposed load type, and the
requirement or SAP business rule (SR2 to SR4) that needs it; and, when a source is given, whether each object has
landed (`landed`), has landed without some of the columns (`partial`), or has not landed (`missing`).

    build(text, schema=None, plan=None) -> the source plan (a dict; json.dumps(..., sort_keys=True) is the file)
    fulfil(sp, schema, plan, validation, execute=None)
                                        -> the same plan with `fulfilment` filled in (round IN3): per object landed
                                           (with its rows), partial (the columns missing) or missing, its key and links
                                           as validate_plan counted them, and per requirement and per SR rule whether
                                           it can be answered now (ready, blocked, not_counted, question) and which gap
                                           blocks it

A pure function, no AI and no language model: requirements_draft.needs (its fixed word lists, DATASETS and FIELDS),
the SAP pack's tables (key, delta, personal, variants, relationships, and the CDS views it says read a table:
corresponds_to) and the field lists of the SR2 to SR4 modules (ddic.FIELDS, sap_flow.NEEDED, sap_terms.FIELDS) decide.
The same list, the same pack and the same landed tables give the same plan, byte for byte. Nothing is read from the
rows here; nothing connects to SAP, Datasphere or Fabric. A schema, when given, is read for its table and column names.

Three rules for the plan (design IN1, section 2): an object that no requirement and no rule needs is not in it; a
personal-data column is listed, never proposed as needed (a customer is its number); and the source system's variant
(SAP ECC or SAP S/4HANA) is not guessed but asked.

What is honest about the gaps the design named:
- a CDS view is named only where the SAP pack says the view reads the table (`corresponds_to`, round n230); every
  other table says "CDS view: not mapped". No view name is written from memory, and no view column is mapped to a
  table column here;
- what a measure needs is read without a plan by requirements_draft.needs; a requirement its rules cannot read gets
  its question and no objects.

On a schema no SAP rule reads (no SAP table has landed), the general rules of requirements_draft (RQ2) say which of the
plan's own tables each requirement uses: those are the objects, all landed by definition, and what a requirement lacks
is listed under `gaps` with the reason, never as an invented object.

The fulfilment check (round IN3, 13 December 2026) reads only counts: validate_plan's keys (rows, distinct, NULLs)
and links (orphans) on the plan, and one COUNT per landed table validate_plan counted no key for (the dictionary and
customizing tables; at most MAX_COUNTS). A requirement is ready when every object it needs has landed with the columns
its rule reads, has rows, and its key is unique and never empty; rows that point at nothing are a warning, as in
requirements_draft's traps. An SR rule is ready when its tables and columns have landed. Landed tables the plan does
not list are named (`landed_not_in_plan`), so nothing arrives unasked.

Not built here (said in the plan's `not_built`): reading the SAP mirror's metadata, and a replication flow definition
file. The drafts that land the objects (a checklist with commands, a table list for an extraction tool) are in
source_landing.py (round IN5). Tested on synthetic data (examples/sap_demo36 and the
synthetic shop), not run on an SAP system.
"""
from __future__ import annotations

VERSION = "IN2-1 (13 December 2026)"
NEVER = ("Krusgraph does not connect to SAP, runs no flow and keeps no secret: the source plan is a list to read and "
         "decide on. Nothing here is loaded, created or sent.")
NOT_BUILT = ["a replication flow definition file: SAP publishes no schema for it, so the landing drafts (round IN5, "
             "source_landing.py) give a checklist, the documented commands and a table list instead",
             "reading the SAP mirror's metadata as declared keys (a later round)"]
APPROVAL = ("A person decides: the variant (SAP ECC or SAP S/4HANA), tables or CDS views, which objects to drop, the "
            "load type, and every key. The plan is a proposal.")
NOT_MAPPED = "CDS view: not mapped"
CDS_NOTE = ("A view under forms.cds is one the SAP pack says reads this table (corresponds_to; released for SAP S/4HANA). "
            "Its columns have other names and are not mapped here; whether it can be extracted with delta at your "
            "company is not checked. \"" + NOT_MAPPED + "\" means the pack names no view for the table: none is guessed.")
LOAD_NOTE = ("Proposed from the SAP pack's change-date columns: initial and delta where the pack names them, initial "
             "only where it does not. A person decides.")


def _rules_sr3(vbfa):
    return (
        ("SR3 F1", "order items with a delivery, and F5 to F8 on them", {"VBFA": vbfa}, ("VBAP",)),
        ("SR3 F2", "delivery items with an invoice, and F4", {"VBFA": vbfa}, ("LIPS",)),
        ("SR3 F3", "invoices with an accounting document",
         {"VBRK": ("MANDT", "VBELN", "BUKRS", "BELNR", "GJAHR"), "BKPF": ("MANDT", "BUKRS", "BELNR", "GJAHR")}, ("VBRK",)),
    )


def _rules():
    """The SR2 to SR4 rules a source plan can add objects for: (id, what, {table: columns}, the business tables that
    must be in the plan for the rule to apply). Columns from each module's own field list, so a renamed field moves
    here too."""
    from . import ddic, private_ext as plugins, sap_flow, sap_terms
    vbfa = sap_flow.NEEDED["VBFA"]
    if not plugins.sap_installed():      # SAPX1: SR2 and SR4 are the SAP pack's (private_ext.py); SR3, the process flow, stays
        return _rules_sr3(vbfa)
    return (
        ("SR2 D1", "a table's key fields from the Data Dictionary", {"DD03L": ddic.REQUIRED["DD03L"]}, ()),
        ("SR2 D2", "foreign keys from the Data Dictionary",
         {"DD03L": ddic.REQUIRED["DD03L"], "DD08L": ddic.FIELDS["DD08L"], "DD05S": ddic.FIELDS["DD05S"]}, ()),
        ("SR2 D3", "the declared cardinality next to the counted one", {"DD08L": ddic.FIELDS["DD08L"]}, ()),
        *_rules_sr3(vbfa),
        ("SR4 D4", "a field's business name from its data element text",
         {"DD03L": sap_terms.FIELDS["DD03L"], "DD04T": sap_terms.FIELDS["DD04T"]}, ()),
        ("SR4 D5", "a field holds only its domain's fixed values",
         {"DD03L": sap_terms.FIELDS["DD03L"], "DD07T": sap_terms.FIELDS["DD07T"]}, ()),
        ("SR4 C1", "the order type and its text", {"VBAK": ("AUART",), "TVAK": sap_terms.FIELDS["TVAK"],
                                                   "TVAKT": sap_terms.FIELDS["TVAKT"]}, ("VBAK",)),
        ("SR4 C2", "the item category and its text", {"VBAP": ("PSTYV",), "TVAP": sap_terms.FIELDS["TVAP"],
                                                      "TVAPT": sap_terms.FIELDS["TVAPT"]}, ("VBAP",)),
        ("SR4 C3", "an item category that is not billing relevant gets no invoice",
         {"VBAP": ("PSTYV",), "TVAP": sap_terms.FIELDS["TVAP"], "VBFA": vbfa}, ("VBAP",)),
        ("SR4 C4", "an invoice's company code against its sales organisation's",
         {"VBRK": ("BUKRS", "VKORG"), "TVKO": sap_terms.FIELDS["TVKO"]}, ("VBRK",)),
    )


RULE_SOURCES = {"SR2": "SR2 (ddic.py)", "SR3": "SR3 (sap_flow.py)", "SR4": "SR4 (sap_terms.py)"}


def rules() -> dict[str, dict]:
    """{rule id: {what, tables: {table: [columns]}, applies_if: [tables]}} (IN3 reads it to say what a gap blocks)."""
    return {r: {"what": w, "tables": {t: list(c) for t, c in tables.items()}, "applies_if": list(a)}
            for r, w, tables, a in _rules()}


def _intent(text) -> str | None:
    """The list's heading, when it has one: a line starting with '#' or ending with ':' before the first requirement."""
    if isinstance(text, (list, tuple)):
        return None
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") or line.endswith(":"):
            return line.strip("#").strip().rstrip(":").strip() or None
        return None
    return None


def _landed(schema) -> dict[str, str]:
    """{object id: the schema's table} for every table whose name the SAP pack, or a rule's own list, reads as an SAP
    object (`VBAK`, `sap_vbak`, `P01_VBAK`, `sap_dd03l`). The first table wins; the rest are in `also`."""
    from . import sap_pack
    out: dict[str, str] = {}
    if schema is None:
        return out
    for t in schema:
        n = sap_pack.pack_table(t.name) or sap_pack.table_name(t.name)
        out.setdefault(n, t.name)
    return out


def _columns(schema, table: str) -> dict[str, str]:
    from . import sap_pack
    return {sap_pack.column_key(c): c for c in schema[table].column_names}


def _pack_entry(name: str) -> dict:
    from . import sap_pack
    return sap_pack.load("sap")["tables"].get(name) or {}


def _views(name: str) -> list[dict]:
    """The CDS views the SAP pack says read this table (corresponds_to), by the pack's own names; never another."""
    from . import sap_pack
    out = []
    for n, t in sap_pack.load("sap")["tables"].items():
        if (t.get("corresponds_to") or {}).get("table") == name:
            out.append({"view": t.get("source_name") or n, "variants": t.get("variants") or [],
                        "note": t["corresponds_to"].get("note", "")})
    return sorted(out, key=lambda v: v["view"])


def _object(name: str, role: str) -> dict:
    pt = _pack_entry(name)
    views = _views(name)
    o = {"id": name, "forms": {"table": name, "cds": views}, "role": role, "needed_by": [], "for": [],
         "key": list(pt.get("key") or []), "columns": [], "rule_columns": {},
         "delta_columns": list(pt.get("delta") or []),
         "personal": [{"column": p["column"], "rule": p["rule"]} for p in pt.get("personal") or []],
         "load": "initial_and_delta" if pt.get("delta") else "initial",
         "source": f"SAP pack, {pt['module']}" if pt else None}
    if not views:
        o["cds_note"] = NOT_MAPPED
    if pt.get("variants"):
        o["variants"] = list(pt["variants"])
    if pt.get("key_note"):
        o["key_note"] = pt["key_note"]
    if not pt:
        o["key_note"] = "not in the SAP pack: no key is proposed"
    if pt.get("en"):
        o["what"] = pt["en"]
    return o


def _add(cols: list[str], more) -> None:
    cols += [c for c in more if c and c not in cols]


def _status(o: dict, schema, landed: dict[str, str]) -> None:
    """landed, partial (with the columns that are not there) or missing, by the names alone."""
    found = landed.get(o["id"])
    o["found_as"] = found
    o["missing_columns"] = []
    if schema is None or not found:
        o["status"] = "missing"
        return
    from . import privacy, sap_pack
    have = _columns(schema, found)
    o["missing_columns"] = [c for c in o["key"] + o["columns"] if sap_pack.column_key(c) not in have]
    missing_rule = {r: [c for c in cols if sap_pack.column_key(c) not in have] for r, cols in o["rule_columns"].items()}
    missing_rule = {r: c for r, c in missing_rule.items() if c}
    if missing_rule:
        o["missing_rule_columns"] = missing_rule
    o["status"] = "partial" if o["missing_columns"] else "landed"
    listed = {sap_pack.column_key(p["column"]) for p in o["personal"]}
    for (t, c), f in sorted(privacy.personal_columns(schema, [found]).items()):
        if sap_pack.column_key(c) not in listed:
            o["personal"].append({"column": c, "rule": f["rule"]})
            listed.add(sap_pack.column_key(c))


def _links(objects: dict[str, dict]) -> list[dict]:
    """The SAP pack's relationships between two objects of the plan, in the pack's order."""
    from . import sap_pack
    out, seen = [], set()
    for r in sap_pack.load("sap")["relationships"]:
        if r["source"] not in objects or r["target"] not in objects:
            continue
        where = "; ".join(f"{w['column']} in {', '.join(w['in'])}" for w in r.get("where") or [] if "in" in w)
        k = (r["source"], tuple(r["source_cols"]), r["target"], where)
        if k in seen:
            continue
        seen.add(k)
        x = {"from": r["source"], "on": list(r["source_cols"]), "to": r["target"], "to_columns": list(r["target_cols"]),
             "rule": sap_pack.RULE}
        if where:
            x["filter"] = where
        if r.get("variants"):
            x["variants"] = list(r["variants"])
        out.append(x)
    return out


def _counts(objects: list[dict]) -> dict:
    return {"required": sum(1 for o in objects if o["role"] == "required"),
            "rules": sum(1 for o in objects if o["role"] == "rules"),
            **{s: sum(1 for o in objects if o["status"] == s) for s in ("landed", "partial", "missing")}}


def _sap(reqs: list[dict], schema) -> dict:
    from . import requirements_draft as rq
    objects: dict[str, dict] = {}
    requirements, questions = [], []
    for r in reqs:
        n = rq.needs(r["text"])
        entry = {"id": r["id"], "text": r["text"], "understood": n["understood"], "measure": n["measure"],
                 "rule": n["rule"], "needs": list(n["tables"])}
        if n.get("question"):
            entry["question"] = n["question"]
            questions.append({"requirement": r["id"], "question": n["question"]})
        if n.get("notes"):
            entry["notes"] = n["notes"]
        requirements.append(entry)
        for table, cols in n["tables"].items():
            o = objects.setdefault(table, _object(table, "required"))
            o["needed_by"].append(r["id"])
            _add(o["columns"], [c for c in cols if c not in o["key"]])
    if objects:                                                     # the SR rules, for the business objects in the plan
        business = set(objects)
        for rule, _, tables, applies_if in _rules():
            if not set(applies_if) <= business:
                continue
            for table, cols in tables.items():
                if table in business:
                    o = objects[table]
                    extra = [c for c in cols if c not in o["key"] and c not in o["columns"]]
                    if extra:
                        o["rule_columns"][rule] = extra
                else:
                    o = objects.setdefault(table, _object(table, "rules"))
                    _add(o["columns"], [c for c in cols if c not in o["key"]])
                    o.setdefault("source", None)
                    if o["source"] is None:
                        o["source"] = RULE_SOURCES[rule.split()[0]]
                o["for"].append(rule)
    landed = _landed(schema)
    out = list(objects.values())
    for o in out:
        if o["role"] == "rules":
            o["filter"] = ("only the rows of this plan's tables, active version (AS4LOCAL = 'A')"
                           if o["id"].startswith("DD") else "none proposed: the rule reads the whole table")
            o["optional"] = True
        _status(o, schema, landed)
        if not o["rule_columns"]:
            del o["rule_columns"]
    q = [{"requirement": None, "question": "Is the source SAP S/4HANA or SAP ECC? The plan does not guess it."}]
    if any(o["forms"]["cds"] for o in out):
        q.append({"requirement": None, "question": "Tables or CDS views? Both forms are listed where the SAP pack names "
                                                   "a view; nothing is proposed until you say."})
    return {"source_system": {"kind": "sap", "variant": "unknown", "said_by": None}, "requirements": requirements,
            "objects": out, "links_expected": _links(objects), "questions": q + questions,
            "notes": [CDS_NOTE, LOAD_NOTE,
                      "Personal-data columns are listed so a landing can leave them out; none is needed by a rule here.",
                      "Objects with role \"rules\" are optional: without them the SR rules that read them say so, and "
                      "everything else works on the SAP pack."]}


def _general(reqs_text, plan) -> dict:
    """A schema no SAP rule reads: the plan's own tables each requirement uses (requirements_draft's general rules)."""
    from . import privacy
    from . import requirements_draft as rq
    answer = rq.draft(plan, reqs_text)
    objects: dict[str, dict] = {}
    requirements, questions, gaps = [], [], []
    personal = privacy.personal_columns(plan.schema)
    for x in answer["requirements"]:
        tables = [t for t in x.get("tables") or [] if t] if x["state"] in ("answerable", "trap") else []
        entry = {"id": x["id"], "text": x["text"], "understood": x.get("understood"), "rule": x.get("rule"),
                 "state": x["state"], "needs": tables}
        requirements.append(entry)
        if x["state"] == "unclear":
            questions.append({"requirement": x["id"], "question": x["question"]})
        for m in x.get("missing") or []:
            gaps.append({"needed_by": x["id"], "what": m["field"], "why": m.get("what") or m.get("why")})
        cols: dict[str, list[str]] = {}
        for c in x.get("columns") or []:
            ref = c.split(" (")[0]
            if "." in ref:
                t, col = ref.split(".", 1)
                cols.setdefault(t, []).append(col)
        for t in tables:
            o = objects.get(t)
            if o is None:
                key = list((plan.keys.get(t) or ([], ""))[0])
                o = objects[t] = {"id": t, "forms": {"table": t}, "role": "required", "needed_by": [], "for": [],
                                  "key": key, "columns": [], "delta_columns": [], "load": None,
                                  "personal": [{"column": c, "rule": f["rule"]}
                                               for (tt, c), f in sorted(personal.items()) if tt == t],
                                  "source": "requirements_draft's general rules (RQ2), the plan's own table",
                                  "status": "landed", "found_as": t, "missing_columns": []}
            o["needed_by"].append(x["id"])
            _add(o["columns"], [c for c in cols.get(t, []) if c not in o["key"]])
    out = list(objects.values())
    return {"source_system": {"kind": "not_sap", "variant": None, "said_by": None}, "requirements": requirements,
            "objects": out, "links_expected": [{"from": r.source, "on": list(r.source_cols), "to": r.target,
                                                "to_columns": list(r.target_cols), "rule": r.rule}
                                               for r in plan.relationships if r.source in objects and r.target in objects],
            "questions": questions, "gaps": gaps,
            "notes": ["No SAP table has landed in this schema, so the objects are the plan's own tables the general "
                      "rules (RQ2) read for each requirement; they have landed by definition. What a requirement "
                      "lacks is under gaps, named as the rules name it; no table name is invented.",
                      "No pack declares change-date columns for these tables: no load type is proposed."]}


def build(text, schema=None, plan=None) -> dict:
    """The source plan for a requirements list (text, one per line, as requirements_draft takes it). `schema` (the
    landed tables, including dictionary tables that are not in the plan) and `plan` are optional: without them every
    object is `missing` and nothing was looked up. Deterministic: no clock, no randomness, ordered by the list."""
    from . import requirements_draft as rq
    from . import sap_pack
    reqs = rq.parse(text)
    schema = schema if schema is not None else (plan.schema if plan is not None else None)
    base = {"source_plan_version": VERSION, "intent": _intent(text),
            "where": "names of the landed tables (no row read)" if schema is not None else "no source was read",
            "fulfilment": {"checked": False}, "not_built": NOT_BUILT, "approval": APPROVAL, "never": NEVER}
    if not reqs:
        return {**base, "requirements": [], "objects": [], "links_expected": [], "counts": _counts([]),
                "questions": [{"requirement": None, "question": "Paste the requirements as a list, one per line."}],
                "source_system": {"kind": "unknown", "variant": None, "said_by": None}}
    sap = (schema is None and plan is None) or any(sap_pack.pack_table(t.name) for t in schema)
    if sap:
        body = _sap(reqs, schema)
        if schema is None and not body["objects"]:
            body["source_system"]["kind"] = "unknown"
    elif plan is not None:
        body = _general(text, plan)
    else:
        body = {"source_system": {"kind": "not_sap", "variant": None, "said_by": None}, "requirements": [],
                "objects": [], "links_expected": [],
                "questions": [{"requirement": None, "question": "No SAP table has landed: the general rules read table "
                                                                "names from a plan. Give the source as well."}]}
    return {**base, **body, "counts": _counts(body["objects"])}


def dumps(source_plan: dict) -> str:
    """The file: sorted keys, two spaces, a final newline. The same plan gives the same bytes."""
    import json
    return json.dumps(source_plan, indent=2, sort_keys=True, ensure_ascii=False) + "\n"



# ------------------------------------------------------------------ IN3: the fulfilment check -----------------------------
# The source plan against what plan_backend and validate_plan see: per object landed (with its rows), partial (with the
# columns that are missing) or missing, and the key and links counted on the rows; per requirement and per SR rule
# whether it can be answered now, and which gap blocks it. Counts only: no row value is read or returned.

FULFIL_VERSION = "IN3-1 (13 December 2026)"
MAX_COUNTS = 20                       # row counts run here for landed objects validate_plan counted no key for
STATES = ("ready", "blocked", "not_counted", "question")


def _count_rows(execute, schema_name: str, table: str):
    from .evidence import qi
    ref = f"{qi(schema_name)}.{qi(table)}" if schema_name else qi(table)
    try:
        rows = list(execute(f"SELECT COUNT_BIG(*) AS n FROM {ref}"))
    except Exception:                                                    # noqa: BLE001 - said as not counted
        return None
    return int(next(iter(rows[0].values()))) if rows else None


def _key_check(k: dict | None) -> dict:
    if k is None or k.get("rows") is None:
        return {"state": "not_counted"}
    rows, nulls, distinct = int(k.get("rows") or 0), int(k.get("nulls") or 0), int(k.get("distinct") or 0)
    out = {"columns": list(k.get("columns") or []), "rows": rows, "nulls": nulls, "distinct": distinct}
    if nulls:
        return {**out, "state": "nulls", "verdict": k.get("verdict")}
    if rows and distinct < rows:
        return {**out, "state": "not_unique", "duplicates": rows - distinct, "verdict": k.get("verdict")}
    return {**out, "state": "unique"}


def _link_check(link: dict, found: dict[str, str], counted: dict) -> dict:
    src, tgt = found.get(link["from"]), found.get(link["to"])
    out = {"from": link["from"], "to": link["to"], "on": link["on"]}
    if link.get("filter"):
        out["filter"] = link["filter"]
    if not src or not tgt:
        return {**out, "state": "not_landed"}
    v = counted.get((src.lower(), tuple(c.upper() for c in link["on"]), tgt.lower()))
    if v is None or v.get("orphans") is None:
        return {**out, "state": "not_counted"}
    n = int(v.get("orphans") or 0)
    return {**out, "state": "orphans" if n else "holds", "orphans": n, "rows_with_value": v.get("rows_with_value")}


def fulfil(sp: dict, schema, plan, validation: dict | None, execute=None) -> dict:
    """The source plan with `fulfilment` filled in (a new dict; `sp` is not changed). `validation` is validate_plan's
    answer on `plan` (None: nothing was counted, and every requirement is not_counted); `execute` counts the rows of
    landed objects that validate_plan counted no key for (dictionary and customizing tables), at most MAX_COUNTS."""
    import copy
    from . import requirements_draft as rq
    from . import sap_pack
    out = copy.deepcopy(sp)
    objects = out.get("objects") or []
    keys = {k["table"].lower(): k for k in (validation or {}).get("keys") or []}
    counted = {(r["source"].lower(), tuple(c.upper() for c in r["columns"]), r["target"].lower()): r
               for r in (validation or {}).get("relationships") or []}
    found = {o["id"]: o["found_as"] for o in objects if o.get("found_as")}
    schema_name = getattr(getattr(plan, "schema", None), "schema", "") or getattr(schema, "schema", "") or ""
    budget = [MAX_COUNTS]
    per: dict[str, dict] = {}
    for o in objects:
        f = {"id": o["id"], "status": o["status"], "found_as": o.get("found_as"), "problems": []}
        if o["status"] == "missing":
            f["problems"].append({"problem": "missing", "says": "has not landed"})
            per[o["id"]] = f
            continue
        if o.get("found_as") and sap_pack.table_name(o["found_as"]) != o["id"]:
            f["name"] = f"found as {o['found_as']}"
        if o["missing_columns"]:
            f["problems"].append({"problem": "missing_columns", "columns": list(o["missing_columns"]),
                                  "says": "landed without " + ", ".join(o["missing_columns"])})
        k = keys.get(o["found_as"].lower())
        f["key"] = _key_check(k) if o.get("key") else {"state": "no_key", "says": o.get("key_note", "no key proposed")}
        rows = f["key"].get("rows")
        if rows is None and execute is not None and validation is not None and budget[0] > 0:
            budget[0] -= 1
            rows = _count_rows(execute, schema_name, o["found_as"])
        f["rows"] = rows
        if rows == 0:
            f["problems"].append({"problem": "empty", "says": "landed with 0 rows"})
        if f["key"]["state"] == "not_unique":
            f["problems"].append({"problem": "key_not_unique", "says": f"{f['key']['duplicates']} row(s) repeat the key "
                                                                       f"{', '.join(f['key']['columns'])}"})
        elif f["key"]["state"] == "nulls":
            f["problems"].append({"problem": "key_nulls", "says": f"{f['key']['nulls']} row(s) have no value in the key"})
        per[o["id"]] = f
    links = [_link_check(lk, found, counted) for lk in out.get("links_expected") or []]
    for lk in links:
        if lk["state"] == "orphans":
            lk["says"] = f"{lk['orphans']} row(s) of {lk['from']} point at no {lk['to']} row ({', '.join(lk['on'])})"
    blocking = ("missing", "empty", "key_not_unique", "key_nulls")
    by_id = {o["id"]: o for o in objects}

    def gaps(table: str, columns=None) -> list[str]:
        f = per.get(table)
        if f is None:
            return [f"{table} is not in the source plan"]
        said = [f"{table} {p['says']}" for p in f["problems"] if p["problem"] in blocking]
        o = by_id[table]
        lacking = list(o.get("missing_columns") or [])
        for cols in (o.get("missing_rule_columns") or {}).values():
            lacking += [c for c in cols if c not in lacking]
        lacking = [c for c in lacking if columns is None or c in columns]
        if lacking and f["status"] != "missing":
            said.append(f"{table} landed without {', '.join(lacking)}")
        return said

    def counted_ok(table: str) -> bool:
        f = per.get(table) or {}
        return (f.get("key") or {}).get("state") in ("unique", "no_key") and f.get("rows") is not None

    reqs = []
    for r in out.get("requirements") or []:
        need = rq.needs(r["text"])["tables"] if out["source_system"]["kind"] == "sap" else {t: None for t in r["needs"]}
        blocked = [g for t, cols in need.items() for g in gaps(t, cols)]
        if r.get("question") or r.get("state") == "unclear":
            state = "question"
        elif out["source_system"]["kind"] != "sap" and r.get("state") == "missing":
            state, blocked = "blocked", blocked + [g["what"] for g in out.get("gaps") or [] if g["needed_by"] == r["id"]]
        elif blocked:
            state = "blocked"
        elif not need:
            state = "question"
        elif validation is None or not all(counted_ok(t) for t in need):
            state = "not_counted"
        else:
            state = "ready"
        x = {"id": r["id"], "state": state, "needs": list(need)}
        if blocked:
            x["blocked_by"] = blocked
        warn = [lk["says"] for lk in links if lk.get("says") and lk["from"] in need and lk["to"] in need]
        if warn:
            x["warnings"] = warn
        reqs.append(x)
    rule_list = []
    used = []
    for o in objects:
        used += [r for r in o.get("for") or [] if r not in used]
    from_rules = rules()
    for rule in sorted(used, key=lambda r: list(from_rules).index(r) if r in from_rules else 99):
        spec = from_rules.get(rule) or {"tables": {}}
        blocked = [g for t, cols in spec["tables"].items() for g in gaps(t, cols)]
        rule_list.append({"rule": rule, "what": spec.get("what"), "state": "blocked" if blocked else "ready",
                          **({"blocked_by": blocked} if blocked else {})})
    landed_ids = set(found)
    extra = []
    if schema is not None and out["source_system"]["kind"] == "sap":
        for t in schema:
            n = sap_pack.pack_table(t.name) or sap_pack.table_name(t.name)
            if n not in {o["id"] for o in objects} and t.name not in found.values():
                extra.append(t.name)
    counts = {s: sum(1 for x in reqs if x["state"] == s) for s in STATES}
    rule_counts = {s: sum(1 for x in rule_list if x["state"] == s) for s in ("ready", "blocked")}
    summary = (f"{counts['ready']} of {len(reqs)} requirement(s) ready on the landed rows, {counts['blocked']} blocked, "
               f"{counts['not_counted']} not counted, {counts['question']} with a question; "
               f"{rule_counts['ready']} of {len(rule_list)} SAP rule(s) have what they read")
    out["fulfilment"] = {
        "checked": validation is not None, "rule_version": FULFIL_VERSION, "summary": summary,
        "objects": [per[o["id"]] for o in objects], "links": links, "requirements": reqs, "rules": rule_list,
        "counts": {"requirements": counts, "rules": rule_counts, "objects_landed": len(landed_ids)},
        "landed_not_in_plan": sorted(extra),
        "note": ("Counted on the rows by validate_plan (keys and links) and, for a landed table it counted no key for, "
                 "one COUNT per table; never a row value. A requirement is ready when every object it needs has "
                 "landed with the columns it reads, is not empty and its key is unique; rows that point at nothing "
                 "are a warning, as in requirements_draft. Tables that landed but are not in the plan are listed, so "
                 "nothing arrives unasked (a landing that takes a whole folder brings them).")}
    return out
