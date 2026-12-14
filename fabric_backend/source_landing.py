"""The landing drafts: how the customer lands a source plan's objects, as a checklist and a table list (round IN5).

Written 13 December 2026 by round IN5, on the source plan of IN2 (`source_plan.build`) and its fulfilment (IN3).
Experimental. Two adapters, each a draft a person reads, changes and runs in their own tools with their own sign-in:

    datasphere(sp) -> adapter 1: an SAP Datasphere checklist and the documented command-line commands for a replication
                      flow from the SAP system to ADLS Gen2 (the container Fabric's SAP mirroring reads), with the
                      objects, the load type per object, the target settings and placeholders such as <space>
    table_list(sp) -> adapter 2: a table list for any extraction tool: object, columns, keyColumns (the open mirroring
                      landing zone's `_metadata.json`), delta columns, personal-data columns marked
    drafts(sp, only=None) -> both, plus what is the same for both; `only` keeps the objects with those statuses
                      (NOT_LANDED: only what has not landed, or landed without columns a requirement or an
                      SAP rule reads)

A pure function of the source plan: no AI, no clock, nothing read from rows, nothing connects anywhere. The same plan
gives the same drafts, byte for byte. Krusgraph never logs into SAP, SAP Datasphere, the storage account or any
extraction tool, runs no flow and never sees a credential: a draft has no field for a secret, only a placeholder for
where the customer's own connection is named.

What is documented and what is not (SAP's public help pages for the SAP Datasphere command line interface and for
replication flows, and Microsoft Learn's pages on mirrored databases from SAP and on the open mirroring landing zone,
as read for the design of this round):

- documented: `datasphere objects replication-flows create --space --technical-name --file-path [--no-deploy]` (save
  without deploying; saving validates the definition), `read` (writes an existing flow's definition to a file),
  `datasphere tasks replication-flows run` and `status`; an ADLS Gen2 target supports the load types initial only,
  initial and delta, and delta only; Parquet is the default file type; an object without a primary key can be loaded
  initially only; Fabric's SAP mirroring reads the container with delta grouping "None", file type Parquet and load
  type initial and delta or initial only;
- not documented: the JSON schema of a replication flow definition (the page says to learn it by reading an existing
  flow), a flag named dry run, and how a schedule is created from the command line. This module therefore writes no
  definition file and no schedule command; it says so in `not_documented`. A definition file can be written once a
  real one, read out of a tenant, has been seen.

Not built here: the ADLS Gen2 shortcut and the Mirrored SAP item in Fabric (a later round), and a definition file.
Tested on synthetic data (examples/sap_demo36, and the table list against the open mirroring landing zone files of
`sap_landing`, round TB2), not run on an SAP system, SAP Datasphere or an extraction tool.
"""
from __future__ import annotations

VERSION = "IN5-1 (13 December 2026)"
TABLE_LIST_FORMAT = "krusgraph.table_list/1"
STATE = "draft, not run"
RUNS_IT = ("The customer runs every step with their own sign-in. Krusgraph does not log into SAP, SAP Datasphere, the "
           "storage account or any extraction tool, runs nothing here and never sees a credential.")
NOT_LANDED = ("missing", "partial")
LOAD_LABEL = {"initial_and_delta": "Initial and Delta", "initial": "Initial Only"}
PLACEHOLDERS = {
    "<space>": "your SAP Datasphere space",
    "<source_connection>": "the space's connection to the SAP system (created by you; its credentials stay in SAP Datasphere)",
    "<adls_gen2_connection>": "the space's connection to the ADLS Gen2 storage account (created by you; its credentials "
                              "stay in SAP Datasphere)",
    "<container>/<folder>": "the container and a folder of its own for this data product, so nothing else lands with it",
    "<flow_technical_name>": "the technical name you give the replication flow",
    "<existing_flow>": "a replication flow that already exists in the space, read out as a template",
    "<definition_file>": "the flow definition you write from that template (JSON)",
}
NOT_DOCUMENTED = [
    {"what": "the replication flow definition file",
     "says": "SAP publishes no schema for it; its help page says to learn the syntax by reading out an existing flow. "
             "No definition file is written here: write it from your own template (step 4), with the objects and "
             "settings below."},
    {"what": "a dry run",
     "says": "No flag named dry run is documented. --no-deploy saves the flow without deploying it, and saving "
             "validates the definition; that is the nearest documented step."},
    {"what": "creating a schedule from the command line",
     "says": "The pages show run and status, and consent for scheduled tasks, not how a schedule is created. Set the "
             "schedule in SAP Datasphere's own interface if you want one."},
    {"what": "OneLake as the direct target",
     "says": "SAP's pages say different things about it. This draft uses ADLS Gen2, the target Fabric's SAP mirroring "
             "documents."},
]
TERMS = ("Check that the route your tool uses to read from SAP is allowed under SAP's terms of use for your licence "
         "before you use it.")
NAMES = ("Keep the SAP table and column names as they are (VBRK, NETWR): Krusgraph reads a table by its SAP name, "
         "with or without a prefix (sap_vbrk, P01_VBRK), and a column by its field name (TABLE~FIELD is read as FIELD).")


def _applies(sp: dict) -> str | None:
    """Why no landing draft is written, or None."""
    if (sp.get("source_system") or {}).get("kind") != "sap":
        return ("The landing drafts are for SAP source plans: this plan's objects are tables that have landed already "
                "(or no source system was recognised).")
    if not sp.get("objects"):
        return "The source plan lists no object, so there is nothing to land."
    return None


def _kept(sp: dict, only) -> tuple[list[dict], list[str]]:
    objs = sp.get("objects") or []
    if not only:
        return list(objs), []
    keep = [o for o in objs if o.get("status") in only            # a landed table without a rule's columns: again
            or ("partial" in only and o.get("missing_rule_columns"))]
    return keep, [o["id"] for o in objs if o not in keep]


def _rule_cols(o: dict) -> list[str]:
    out: list[str] = []
    for cols in (o.get("rule_columns") or {}).values():
        out += [c for c in cols if c not in out]
    return out


def _needed(o: dict) -> list[str]:
    """Key, the columns the requirements read, the columns the SR rules read, the change-date columns; in that order."""
    out: list[str] = []
    for c in list(o.get("key") or []) + list(o.get("columns") or []) + _rule_cols(o) + list(o.get("delta_columns") or []):
        if c not in out:
            out.append(c)
    return out


def _why(o: dict) -> str:
    parts = []
    if o.get("needed_by"):
        parts.append("needed by " + ", ".join(o["needed_by"]))
    if o.get("for"):
        parts.append("read by the SAP rule(s) " + ", ".join(o["for"]))
    return "; ".join(parts)


def _status(o: dict) -> dict:
    out = {"status": o.get("status")}
    if o.get("found_as"):
        out["found_as"] = o["found_as"]
    if o.get("missing_columns"):
        out["missing_columns"] = list(o["missing_columns"])
    if o.get("missing_rule_columns"):
        out["missing_rule_columns"] = {r: list(c) for r, c in o["missing_rule_columns"].items()}
    return out


def _flow_object(o: dict) -> dict:
    key = list(o.get("key") or [])
    load = o.get("load") or "initial"
    x = {"object": o["id"], "role": o["role"], "optional": bool(o.get("optional")), "why": _why(o),
         "source_object": {"table": o["id"], "cds_views": [v["view"] for v in (o.get("forms") or {}).get("cds") or []]},
         "load_type": LOAD_LABEL.get(load, load), "key": key, "columns_needed": _needed(o),
         "personal_columns": {p["column"]: p["rule"] for p in o.get("personal") or []}, **_status(o)}
    if not key:
        x["key_note"] = (o.get("key_note") or "no key proposed") + ": without a primary key the object can be loaded "\
            "initially only, and a person names the key before anything is counted on it"
    elif o.get("key_note"):
        x["key_note"] = o["key_note"]
    if o.get("filter"):
        x["filter"] = o["filter"]
    return x


def datasphere(sp: dict, only=None) -> dict:
    """Adapter 1: the SAP Datasphere checklist and command list for the plan's objects. No flow definition file."""
    why = _applies(sp)
    base = {"adapter": "datasphere_replication_flow", "version": VERSION, "state": STATE, "runs_it": RUNS_IT}
    if why:
        return {**base, "applies": False, "why": why}
    objs, left_out = _kept(sp, only)
    out = {**base, "applies": True,
           "objects": [_flow_object(o) for o in objs],
           "target": {"type": "ADLS Gen2 (hierarchical namespace on)", "connection": "<adls_gen2_connection>",
                      "path": "<container>/<folder>", "file_type": "Parquet", "delta_grouping": "None",
                      "load_types": "Initial and Delta, or Initial Only (not Delta Only)",
                      "why": "the settings Fabric's SAP mirroring reads; one folder per data product, because the "
                             "mirror takes everything under the shortcut's path"},
           "checklist": _checklist(sp),
           "commands": _commands(),
           "not_documented": NOT_DOCUMENTED,
           "placeholders": PLACEHOLDERS,
           "files_written_by_the_flow": ("Per SAP's page each file carries __operation_type, __sequence_number and "
                                         "__timestamp, and a _SUCCESS file is written when the initial load is done. "
                                         "Krusgraph counts the mirrored tables, never the change files under the "
                                         "shortcut.")}
    if left_out:
        out["left_out"] = {"objects": left_out, "why": "already landed with every column the plan lists"}
    return out


def _checklist(sp: dict) -> list[dict]:
    qs = [q["question"] for q in sp.get("questions") or [] if q.get("requirement") is None]
    steps = [
        ("Decide", "Answer the source plan's open questions first (" + " ".join(qs) + ") and decide which optional "
                   "objects (role rules) to keep. Each optional object only feeds the SAP rule it names."),
        ("Space and connections", "In SAP Datasphere, a space with a connection to the SAP system (<source_connection>) "
                                  "and one to the ADLS Gen2 storage account (<adls_gen2_connection>), both created by you. "
                                  "Krusgraph never writes or reads a connection file: it holds credentials."),
        ("Licence and permission", "SAP's page says a target outside SAP needs Premium Outbound Integration assigned "
                                   "in the tenant by your administrator. Krusgraph gives no licence advice."),
        ("Template", "Read out an existing replication flow as a template (command 3) and write <definition_file> "
                     "from it with the objects, load types and target settings of this draft."),
        ("Source objects", "Tables or CDS views, as you decided. SAP's page: CDS views need the extraction and change "
                           "data capture annotations for delta; tables come through SLT; an object without a primary "
                           "key loads initially only."),
        ("Target settings", "Parquet, delta grouping None, load type Initial and Delta or Initial Only, under "
                            "<container>/<folder>."),
        ("Save without deploying", "Command 4 with --no-deploy; saving validates the definition. Read the validation "
                                   "messages, then deploy in SAP Datasphere."),
        ("Run and watch", "Commands 5 and 6. Per object, the initial load is done when its _SUCCESS file is there."),
        ("Fabric", "A shortcut to the ADLS Gen2 container in a lakehouse, then a Mirrored SAP item on it (Microsoft "
                   "Learn: mirrored databases from SAP). Then run requirements_draft with source_plan=true on the "
                   "mirrored source: it says per object whether it has landed and per requirement whether it is ready."),
    ]
    return [{"step": i, "what": w, "do": d} for i, (w, d) in enumerate(steps, 1)]


def _commands() -> list[dict]:
    cmds = [
        ("npm install -g @sap/datasphere-cli", "installs SAP's command line interface"),
        ("datasphere login", "your own OAuth client and sign-in; Krusgraph never sees it"),
        ("datasphere objects replication-flows read --space <space> --technical-name <existing_flow> "
         "--output <existing_flow>.json", "the template: an existing flow's definition, written to a file"),
        ("datasphere objects replication-flows create --space <space> --technical-name <flow_technical_name> "
         "--file-path <definition_file> --no-deploy", "saves and validates the flow without deploying it"),
        ("datasphere tasks replication-flows run --space <space> --technical-name <flow_technical_name>",
         "starts the flow (after you deployed it)"),
        ("datasphere tasks replication-flows status --space <space> --technical-name <flow_technical_name>",
         "the flow's status; --object <object> for one object"),
    ]
    return [{"n": i, "command": c, "does": d} for i, (c, d) in enumerate(cmds, 1)]


def _table(o: dict) -> dict:
    key = list(o.get("key") or [])
    x = {"object": o["id"], "role": o["role"], "optional": bool(o.get("optional")), "why": _why(o),
         "columns": _needed(o), "delta_columns": list(o.get("delta_columns") or []),
         "rule_columns": _rule_cols(o), "personal_columns": {p["column"]: p["rule"] for p in o.get("personal") or []},
         "load": o.get("load") or "initial", **_status(o)}
    if key:
        x["keyColumns"] = key
        if o.get("key_note"):
            x["key_note"] = o["key_note"]
    else:
        x["full_load_only"] = ((o.get("key_note") or "no key proposed") + ": without keyColumns an open mirroring "
                               "table cannot apply updates or deletes, so load it in full, or name the key yourself")
    if o.get("filter"):
        x["filter"] = o["filter"]
    return x


def table_list(sp: dict, only=None) -> dict:
    """Adapter 2: the tool-neutral table list, with each table's open mirroring `_metadata.json`."""
    why = _applies(sp)
    base = {"adapter": "table_list", "format": TABLE_LIST_FORMAT, "version": VERSION, "state": STATE,
            "runs_it": RUNS_IT}
    if why:
        return {**base, "applies": False, "why": why}
    objs, left_out = _kept(sp, only)
    out = {**base, "applies": True, "tables": [_table(o) for o in objs], "names": NAMES, "terms": TERMS,
           "translate": ("You, or your tool's vendor, translate this list into the tool's own configuration. No tool "
                         "is named and nothing is assumed about any tool's format."),
           "targets": ("Either an ADLS Gen2 container in the form Fabric's SAP mirroring reads (then the Fabric steps "
                       "of the SAP Datasphere draft apply from the shortcut on; whether anything other than an SAP "
                       "Datasphere flow writes that form is not documented), or an open mirrored database's landing "
                       "zone: one folder per table with a _metadata.json holding keyColumns, which cannot be changed "
                       "once set."),
           "columns_note": ("columns: the key, the columns the requirements read, rule_columns (an SAP rule reads "
                            "them) and the delta_columns (change dates). keyColumns is what the table's _metadata.json "
                            "holds in an open mirroring landing zone. personal_columns are personal data (column: "
                            "rule): none is needed, leave them out unless a person decides otherwise.")}
    if left_out:
        out["left_out"] = {"objects": left_out, "why": "already landed with every column the plan lists"}
    return out


def drafts(sp: dict, only=None) -> dict:
    """Both adapters for a source plan. `only`: keep the objects with these statuses (None: every object)."""
    why = _applies(sp)
    out = {"version": VERSION, "state": STATE, "runs_it": RUNS_IT}
    if why:
        return {**out, "applies": False, "why": why}
    objs, _ = _kept(sp, only)
    out.update({"applies": True,
                "summary": (f"{len(objs)} object(s) to land of {len(sp.get('objects') or [])} in the source plan "
                            f"({sum(1 for o in objs if o.get('optional'))} optional, for SAP rules)"),
                "datasphere_replication_flow": datasphere(sp, only),
                "table_list": table_list(sp, only),
                "order": ("Adapter 1 (the SAP Datasphere flow into ADLS Gen2) is the documented way into Fabric's SAP "
                          "mirroring; adapter 2 is the same objects for any extraction tool. Either way a person picks "
                          "one and runs it; Fabric's SAP mirroring, or an open mirrored database, follows.")})
    return out


SHORT_WHY = ("The full drafts did not fit in one answer next to the requirements. requirements_draft with "
             "source_plan=true and no workspace or source gives them for every object of the list (no source is read); "
             "in the library, fabric_backend.source_landing.drafts(source_plan, only=NOT_LANDED).")


def short(d: dict) -> dict:
    """The drafts cut to what fits next to a long answer: the objects to land and where the full drafts are."""
    if not d.get("applies"):
        return d
    tl = d["table_list"]
    return {"version": d["version"], "state": d["state"], "applies": True, "summary": d["summary"],
            "objects": [t["object"] for t in tl["tables"]], "runs_it": d["runs_it"], "omitted": SHORT_WHY}
