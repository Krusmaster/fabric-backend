"""The source plan: which source objects a list of requirements needs, and which of them have landed (round IN2).

Written 13 December 2026 by round IN2. A business intent ("KPI for order to cash") is written as requirements, one per
line, as for requirements_draft. The source plan says, for that list, which SAP objects are needed, each with its key,
the columns the rules read, its change-date (delta) columns, its personal-data columns, a proposed load type, and the
requirement or SAP business rule (SR2 to SR4) that needs it; and, when a source is given, whether each object has
landed (`landed`), has landed without some of the columns (`partial`), or has not landed (`missing`).

    build(text, schema=None, plan=None) -> the source plan (a dict; json.dumps(..., sort_keys=True) is the file)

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

Not built here (said in the plan's `not_built`): the drafts that land the objects (a replication flow, a table list for
an extraction tool) and reading the SAP mirror's metadata. Tested on synthetic data (examples/sap_demo36 and the
synthetic shop), not run on an SAP system.
"""
from __future__ import annotations

VERSION = "IN2-1 (13 December 2026)"
NEVER = ("Krusgraph does not connect to SAP, runs no flow and keeps no secret: the source plan is a list to read and "
         "decide on. Nothing here is loaded, created or sent.")
NOT_BUILT = ["the landing drafts: a flow or table list that lands these objects (a later round)",
             "reading the SAP mirror's metadata as declared keys (a later round)"]
APPROVAL = ("A person decides: the variant (SAP ECC or SAP S/4HANA), tables or CDS views, which objects to drop, the "
            "load type, and every key. The plan is a proposal.")
NOT_MAPPED = "CDS view: not mapped"
CDS_NOTE = ("A view under forms.cds is one the SAP pack says reads this table (corresponds_to; released for SAP S/4HANA). "
            "Its columns have other names and are not mapped here; whether it can be extracted with delta at your "
            "company is not checked. \"" + NOT_MAPPED + "\" means the pack names no view for the table: none is guessed.")
LOAD_NOTE = ("Proposed from the SAP pack's change-date columns: initial and delta where the pack names them, initial "
             "only where it does not. A person decides.")


def _rules():
    """The SR2 to SR4 rules a source plan can add objects for: (id, what, {table: columns}, the business tables that
    must be in the plan for the rule to apply). Columns from each module's own field list, so a renamed field moves
    here too."""
    from . import ddic, sap_flow, sap_terms
    vbfa = sap_flow.NEEDED["VBFA"]
    return (
        ("SR2 D1", "a table's key fields from the Data Dictionary", {"DD03L": ddic.REQUIRED["DD03L"]}, ()),
        ("SR2 D2", "foreign keys from the Data Dictionary",
         {"DD03L": ddic.REQUIRED["DD03L"], "DD08L": ddic.FIELDS["DD08L"], "DD05S": ddic.FIELDS["DD05S"]}, ()),
        ("SR2 D3", "the declared cardinality next to the counted one", {"DD08L": ddic.FIELDS["DD08L"]}, ()),
        ("SR3 F1", "order items with a delivery, and F5 to F8 on them", {"VBFA": vbfa}, ("VBAP",)),
        ("SR3 F2", "delivery items with an invoice, and F4", {"VBFA": vbfa}, ("LIPS",)),
        ("SR3 F3", "invoices with an accounting document",
         {"VBRK": ("MANDT", "VBELN", "BUKRS", "BELNR", "GJAHR"), "BKPF": ("MANDT", "BUKRS", "BELNR", "GJAHR")}, ("VBRK",)),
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

