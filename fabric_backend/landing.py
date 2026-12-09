"""After-landing detection (round AM1, backlog I-41): what put a schema's tables into Fabric, read from metadata alone.

Krusgraph runs after the tool that landed the tables (Fabric mirroring, an SAP Datasphere replication flow, a prepared
content package, a Business Central export, Link to Microsoft Fabric for Dataverse). This module reads the item type and
the table and column names, nothing else: no rows, no vendor page, no call. It names the shape in plain words ("these
look like mirrored SAP tables without MANDT"), says which knowledge pack and which metadata file (CSN, Dataverse
`$metadata`, open mirroring's `_metadata.json`) fit it, and reports a shape it cannot tell apart as ambiguous.

It is a hint that is shown, not applied: the plan is the same with or without it, and the pack the engine reads is the
one `sap_pack.match_any` picks. Where the hint and the engine's pack differ, both are said. One case is applied (round
DV1): Dataverse tables landed by Link to Microsoft Fabric whose names are ordinary words (account, contact). There the
engine itself reads the landing (sap_pack.landing_evidence, rule "Link to Fabric landing": IsDelete and SinkCreatedOn or
SinkModifiedOn on the tables) and lights the dynamics365 pack, and this answer says `applied: True` with NOTE_APPLIED.
Every other landing stays a hint (`applied` False).

The signals, each from a page or a file this repository already cites:

- mirrored database: the source item's type is MirroredDatabase (Fabric's item type; docs/SAP-MIRRORING.md). How a
  mirror lays out its Tables folder per schema is not documented and stays **Unverified** (backlog I-25): nothing here
  depends on it;
- open mirroring: a `__rowMarker__` column (the open mirroring landing zone format; schema.TECH_COLS);
- SAP: two or more tables the SAP pack recognises (sap_pack.match); with or without the client column MANDT (RCLNT,
  CLIENT), read per table from the pack's key. CDS views carry no client by design (docs/SAP-CDS.md), so they never make
  a schema "without MANDT";
- SAP Datasphere replication flow: the three change columns it appends to a cloud storage target, `__operation_type`,
  `__sequence_number`, `__timestamp` (csn.CDC_COLUMNS; docs/SAP-CDS.md). Whether a mirrored table keeps them is not
  stated by Microsoft, so a mirror without them may still have come through Datasphere: said, not assumed;
- a content package's tables: tables under business names (no SAP table name) whose columns are SAP field names the
  pack documents as keys (VBELN, KUNNR, MATNR). With a modelling word in the names (dim, fact, gold) it reads as a
  prepared content package; without one it could as well be renamed SAP extracts, and is reported as ambiguous. What a
  particular vendor's content package creates is not documented here and is **Unverified**;
- Business Central: tables of the dynamics365 pack's business_central module; bc2adls when the names carry `-<id>`
  (SalesHeader-36) or the `$Company` column (packs/dynamics365, source bc2adls), the per-company SQL tables when the name
  holds `$`; in a mirrored database, Business Central's Fabric mirroring (preview), whose table naming Learn does not
  give (**Unverified**);
- Dataverse: tables of the dataverse module; Link to Microsoft Fabric when its system columns are there (`IsDelete`,
  `SinkCreatedOn`, `SinkModifiedOn`, `versionnumber`; dataverse_meta.SYSTEM_COLUMNS), the Web API when lookups read
  `_<name>_value`.

    detect(schema, item_type=None, pack=None, csn=None) -> {"words", "shapes", "pack", "metadata", "ambiguous",
                                                            "applied", "note", "unverified"} or None
"""
from __future__ import annotations

import re

from . import sap_pack
from .csn import CDC_COLUMNS
from .dataverse_meta import SYSTEM_COLUMNS as DATAVERSE_SYSTEM

ROW_MARKER = "__rowMarker__"
LAYER_WORDS = ("dim", "fact", "gold", "mart", "d", "f")
NOTE = ("A hint from the item type and the table and column names only; it was shown, not applied: the plan's keys and "
        "links are the same without it. Check against the rows decides.")
NOTE_APPLIED = ("Applied for the Dataverse tables only (rule Link to Fabric landing): the columns Link to Microsoft Fabric "
                "adds let the plan read the dynamics365 pack although the table names are ordinary words. Everything else "
                "here is a hint from the names, shown, not applied. Check against the rows decides.")
TABLES_LAYOUT = ("How a mirrored database lays out its Tables folder per schema is not documented by Microsoft and has "
                 "not been read on a real mirror (Unverified).")
_GENERIC_KEYS = {"MANDT", "RCLNT", "CLIENT", "PARTNER", "PARTNER1", "PARTNER2", "NATION", "DATE_FROM", "DATE_TO",
                 "PARTNER_GUID", "SPRAS"}
_BC_ID = re.compile(r"-\d+$")


def _sap_fields() -> set[str]:
    """SAP field names the pack documents as key columns of its classic tables (VBELN, KUNNR, MATNR, ...), normalised."""
    pack = sap_pack.load("sap")
    return {sap_pack._norm(c) for n, t in pack["tables"].items() if n.isupper() and not n.startswith("I_")
            for c in t["key"] if re.fullmatch(r"[A-Z0-9_]+", c) and c not in _GENERIC_KEYS}


def _words(name: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower()) if w]


def _client_split(m) -> tuple[list[str], list[str]]:
    """(tables with their client column, tables whose pack key has one and the table lacks it)."""
    pack = sap_pack.load(m.pack)
    clients = {sap_pack._norm(c) for c in sap_pack.CLIENT_COLUMNS}
    with_, without = [], []
    for table, pt in m.tables.items():
        if not any(sap_pack._norm(c) in clients for c in pack["tables"][pt]["key"]):
            continue                                    # a CDS view or a table without a client in its key
        (without if table in m.client_dropped else with_).append(table)
    return sorted(with_), sorted(without)


def _columns(schema) -> dict[str, set[str]]:
    """Every column, the change columns a landing adds included (Table.column_names leaves those out)."""
    return {t.name: {sap_pack._norm(c.name) for c in t.columns} for t in schema}


def _with(cols: dict[str, set[str]], names) -> list[str]:
    want = {sap_pack._norm(c) for c in names}
    return sorted(t for t, have in cols.items() if want & have)


def _sap(schema, cols, mirrored: bool) -> tuple[dict | None, list[dict]]:
    m = sap_pack.match(schema, "sap")
    ambiguous = []
    if m is None:
        return None, ambiguous
    with_, without = _client_split(m)
    cdc = [t for t in _with(cols, CDC_COLUMNS) if t in m.tables]
    client = "with" if with_ and not without else "without" if without and not with_ else "mixed" if with_ else "none"
    words = "SAP tables"
    if client == "with":
        words += " with MANDT (the SAP client)"
    elif client == "without":
        words += " without MANDT"
    elif client == "none":
        words = "SAP CDS views (no client column, as a CDS view has none)"
    if client == "mixed":
        ambiguous.append({"shape": "sap", "tables": with_ + without,
                          "why": f"{', '.join(with_)} carry the SAP client column (MANDT) and {', '.join(without)} do not: two "
                                 "extractions, or one that dropped the client for some tables. Not guessed; the keys "
                                 "follow each table as it is."})
    shape = {"shape": "sap", "words": words, "tables": sorted(m.tables), "client": client,
             "evidence": [f"{len(m.tables)} tables the SAP pack knows by name ({', '.join(sorted(set(m.tables.values()))[:6])}"
                          f"{', ...' if len(set(m.tables.values())) > 6 else ''})"]
             + ([f"without their client column: {', '.join(without)}"] if without else [])}
    if m.ambiguous:
        ambiguous += [{"shape": "sap", "tables": a["tables"], "why": a["why"]} for a in m.ambiguous]
    if cdc:
        shape["datasphere"] = cdc
    return shape, ambiguous


def _content(schema, cols, sap_shape) -> tuple[dict | None, list[dict]]:
    if sap_shape is not None:
        return None, []
    fields = _sap_fields()
    hits = {t: sorted(c for c in t_cols if c in fields) for t, t_cols in cols.items()}
    hits = {t: f for t, f in hits.items() if len(f) >= 1 and sap_pack.pack_table(t) is None}
    if len(hits) < 2 or sum(len(f) >= 2 for f in hits.values()) < 1:
        return None, []
    layered = sorted(t for t in hits if set(_words(t)) & set(LAYER_WORDS))
    spelled = {t.name: sap_pack._cols(t) for t in schema}
    evidence = [f"{t}: SAP fields {', '.join(spelled[t][f] for f in fs[:4])}" for t, fs in sorted(hits.items())][:6]
    shape = {"shape": "content_package", "tables": sorted(hits), "evidence": evidence}
    if len(layered) >= 2:
        shape["words"] = "tables a prepared content package made from SAP data (business names over SAP field names)"
        shape["evidence"].append(f"modelling words in the names: {', '.join(layered)}")
        return shape, []
    shape["words"] = "SAP data under business names (a content package's tables, or renamed SAP extracts)"
    return shape, [{"shape": "content_package", "tables": sorted(hits),
                    "why": "The names are not SAP's and carry no modelling word (dim, fact): a content package's tables "
                           "and SAP extracts renamed by hand look the same from the names. Not guessed."}]


def _dynamics(schema, cols, mirrored: bool) -> list[dict]:
    m = sap_pack.match(schema, "dynamics365")
    if m is None:
        return []
    pack = sap_pack.load("dynamics365")
    by_module: dict[str, list[str]] = {}
    for t, pt in m.tables.items():
        by_module.setdefault(pack["tables"][pt].get("module", ""), []).append(t)
    out = []
    bc = sorted(by_module.get("business_central", []))
    if len(bc) >= 2:
        how, ev = "", [f"{len(bc)} tables the dynamics365 pack knows as Business Central tables"]
        if any(_BC_ID.search(t) for t in bc) or _with({t: cols[t] for t in bc}, ["$Company"]):
            how = " exported with bc2adls"
            ev.append("names with the table or field number (SalesHeader-36, No-3) and the $Company column")
        elif any("$" in t for t in bc):
            how = " copied from the per-company SQL tables (<company>$<table>$<app id>)"
            ev.append("company and app id in the table names")
        elif mirrored:
            how = " mirrored by Business Central's Fabric mirroring (how it names tables is not documented: Unverified)"
        out.append({"shape": "business_central", "words": "Business Central tables" + how, "tables": bc, "evidence": ev})
    dv = sorted(by_module.get("dataverse", []))
    if len(dv) >= 2:
        sub = {t: cols[t] for t in dv}
        system = _with(sub, DATAVERSE_SYSTEM[1:])
        lookups = [t for t in dv if any(re.fullmatch(r"_.+_value", c) for c in next(x for x in schema if x.name == t).column_names)]
        how, ev = "", [f"{len(dv)} tables the dynamics365 pack knows as Dataverse tables"]
        if len(system) * 2 >= len(dv):
            how = " landed by Link to Microsoft Fabric"
            ev.append("its system columns IsDelete, SinkCreatedOn, versionnumber")
        elif lookups:
            how = " read through the Dataverse Web API (lookups as _<name>_value)"
            ev.append("lookup columns _<name>_value")
        out.append({"shape": "dataverse", "words": "Dataverse tables" + how, "tables": dv, "evidence": ev})
    return out


def _metadata(shape: dict, csn: dict | None, mirrored: bool) -> dict | None:
    """Which metadata file fits the shape: CSN for SAP, Dataverse $metadata, open mirroring's _metadata.json."""
    s = shape["shape"]
    if s in ("sap", "content_package"):
        if csn:
            return {"kind": "CSN", "state": "in use", "words": "A CSN file was read; its keys and links come first in the plan."}
        where = ("choose the CSN file in the Krusgraph item (a mirrored database has no Files area of its own)" if mirrored
                 else "put it in the lakehouse's Files/krusgraph/csn/, or choose it in the Krusgraph item")
        why = ("SAP Datasphere can export the replicated objects' definitions as a CSN file" if shape.get("datasphere")
               else "a CSN file from SAP Datasphere, SAP Business Data Cloud or a CAP project describes SAP's keys and links")
        return {"kind": "CSN", "state": "optional", "words": f"Optional: {why}; {where}. Without it the SAP pack's keys are used."}
    if s == "dataverse":
        return {"kind": "Dataverse $metadata", "state": "optional",
                "words": "Optional: the environment's $metadata document declares the keys and lookups (dataverse_meta)."}
    return None


def _pick(shapes: list[dict], pack: dict | None) -> dict | None:
    systems = {"sap": "sap", "content_package": "sap", "business_central": "dynamics365", "dataverse": "dynamics365"}
    want = sorted({systems[s["shape"]] for s in shapes if s["shape"] in systems})
    used = (pack or {}).get("pack")
    if not want and not used:
        return None
    out = {"suggested": want[0] if len(want) == 1 else None, "engine": used}
    lit = (pack or {}).get("lit_by")
    if len(want) == 1 and used == want[0] and lit:
        out["words"] = (f"The {used} pack fits these tables, and the plan reads it by Link to Fabric landing evidence "
                        f"(system columns on {len(lit['tables'])} of {lit['of']} tables), not by their names.")
        out["applied"] = True
    elif len(want) == 1 and used == want[0]:
        out["words"] = f"The {used} pack fits these tables, and it is the one the plan reads."
    elif len(want) == 1 and used is None:
        why = ("it knows fewer than two of them by name (their key columns are the pack's: a suggestion only)" if want[0] == "sap"
               else "their names are ordinary words other systems use too, so the names alone do not make them its tables")
        out["words"] = (f"The {want[0]} pack fits these tables, but the plan does not read it: {why}. Confirm the keys in the "
                        "review if they are right.")
    elif len(want) == 1:
        out["words"] = f"The names suggest the {want[0]} pack, but the plan reads the {used} pack (it recognises more tables)."
    elif want:
        out["words"] = f"Tables of {' and '.join(want)} are in one schema; the plan reads the {used} pack. Plan each by its own schema."
    else:
        out["words"] = f"The plan reads the {used} pack."
    return out


def _sentence(parts: list[str], mirrored: bool, datasphere: bool, open_mirror: bool) -> str:
    if not parts:
        return ("These are in a mirrored database; the table names do not say which system they came from." if mirrored
                else "")
    lead = ("mirrored " if mirrored else "")
    first = parts[0]
    if lead and first.startswith(("SAP ", "Business ", "Dataverse ")):
        first = lead + first
    elif lead:
        first = "in a mirrored database, " + first
    text = "These look like " + first + (" and " + " and ".join(parts[1:]) if parts[1:] else "")
    if datasphere:
        text += ", replicated by an SAP Datasphere replication flow (its change columns are there)"
    elif mirrored and parts and parts[0].startswith("SAP"):
        text += "; mirroring through SAP Datasphere or another tool cannot be told from the names"
    if open_mirror:
        text += "; the __rowMarker__ column is open mirroring's"
    return text + "."


def detect(schema, item_type: str | None = None, pack: dict | None = None, csn: dict | None = None) -> dict | None:
    """The landing shape of a schema, or None when there is nothing to say (an ordinary lakehouse schema). `pack` is the
    plan's pack summary (plan.pack), `csn` the plan's CSN digest when a CSN file was read."""
    cols = _columns(schema)
    mirrored = item_type == "MirroredDatabase"
    open_mirror = _with(cols, [ROW_MARKER])
    sap_shape, ambiguous = _sap(schema, cols, mirrored)
    content, amb2 = _content(schema, cols, sap_shape)
    shapes = [s for s in (sap_shape, content) if s] + _dynamics(schema, cols, mirrored)
    ambiguous += amb2
    systems = {"sap" if s["shape"] in ("sap", "content_package") else "dynamics365" for s in shapes}
    if len(systems) > 1:
        ambiguous.append({"shape": "system", "tables": sorted({t for s in shapes for t in s["tables"]}),
                          "why": "Tables of SAP and of Dynamics 365 are in one schema; one plan reads one pack. Not guessed."})
    cdc_all = _with(cols, CDC_COLUMNS)
    datasphere = bool(sap_shape and sap_shape.get("datasphere")) or bool(content and set(cdc_all) & set(content["tables"]))
    if not shapes and not mirrored and not open_mirror and not cdc_all:
        return None
    if mirrored:
        shapes.insert(0, {"shape": "mirrored_database", "words": "a mirrored database", "tables": sorted(cols),
                          "evidence": ["the source item's type is MirroredDatabase"]})
    if open_mirror:
        shapes.append({"shape": "open_mirroring", "words": "open mirroring's change column", "tables": open_mirror,
                       "evidence": ["the __rowMarker__ column of open mirroring's landing zone format"]})
    if cdc_all:
        shapes.append({"shape": "datasphere_replication", "words": "an SAP Datasphere replication flow's change columns",
                       "tables": cdc_all, "evidence": ["the columns " + ", ".join(CDC_COLUMNS)]})
    parts = [s["words"] for s in shapes if s["shape"] not in ("mirrored_database", "open_mirroring", "datasphere_replication")]
    out = {"words": _sentence(parts, mirrored, datasphere, bool(open_mirror)), "shapes": shapes,
           "ambiguous": ambiguous, "applied": False, "note": NOTE}
    if ambiguous:
        out["words"] += " Ambiguous: " + " ".join(a["why"] for a in ambiguous)
    picked = _pick(shapes, pack)
    if picked:
        out["pack"] = picked
    if picked and picked.get("applied"):                     # DV1: the engine read the landing; only the Dataverse shape
        out["applied"], out["note"] = True, NOTE_APPLIED
        for s in shapes:
            if s["shape"] == "dataverse":
                s["applied"] = True
                s["evidence"].append((pack or {})["lit_by"]["words"])
    meta = [m for s in shapes for m in [_metadata(s, csn, mirrored)] if m]
    if open_mirror:
        meta.append({"kind": "_metadata.json keyColumns", "state": "optional",
                     "words": "Open mirroring's _metadata.json declares each table's key columns (sap_mirror reads them)."})
    if meta:
        out["metadata"] = meta[0] if len(meta) == 1 else meta
    unverified = [TABLES_LAYOUT] if mirrored else []
    unverified += [w for s in shapes for w in (["What a particular content package creates is not documented here."]
                                                if s["shape"] == "content_package" else [])]
    if unverified:
        out["unverified"] = unverified
    return out


def for_plan(p, item_type: str | None = None) -> dict | None:
    """detect() on a plan, for the answers it is shown in (plan_backend, the Krusgraph item's review). Never breaks the
    answer: a failure here leaves the hint out."""
    try:
        return detect(p.schema, item_type, getattr(p, "pack", None), getattr(p, "csn", None))
    except Exception:  # noqa: BLE001 - a hint, never a reason for the plan to fail
        return None
