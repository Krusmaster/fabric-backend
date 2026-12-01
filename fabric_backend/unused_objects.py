"""Unused measures and columns, read from a list, left out of the next build only when the person says yes (round MK2,
backlog I-47; docs/MODEL-HYGIENE.md).

A tool that analyses Power BI models and reports (Measure Killer is one) can say which measures and columns of an
existing model nothing uses. Krusgraph does not read report usage itself. It reads such a list, and on the next build of
the semantic model, the T-SQL views and the gold views it proposes to leave those objects out. The dry runs of
create_semantic_model, create_gold_views and create_views list them under "Left out (proposed)", each with the file it
came from and why. Nothing is left out until the person confirms it in `confirmed` (below). A key, or a column a link of
the plan joins on, is never left out: it is refused, with the reason.

Where the list is read. Like a CSN file (csn_onelake.py, round CSN2/I-39): from the lakehouse's own Files, by default
under `Files/krusgraph/unused/`, read-only, as the signed-in user, in the call only; nothing is kept or logged but
counts. No tool parameter was added for it (the tool listing stays as it is). KRUSGRAPH_LAKEHOUSE_UNUSED=0 turns the
read off.

The input format (adapter "generic"). A .csv (comma, semicolon or tab, a header row) or a .json file (a list of
objects, or {"objects": [...]}), one row per object:

  table              the table the object belongs to, as the plan names it (required)
  column_or_measure  the column's or the measure's name (required)
  kind               "column" or "measure" (required)
  source_tool        what produced the row, free text such as "Measure Killer" or "by hand" (optional)
  reason             why it is unused, free text (optional; shown as given, at most 300 characters)

Measure Killer's own export. Its real format is not known to this project yet: the maker has been asked. Its adapter
below is a placeholder that recognises nothing, and no column name of that tool is assumed. Until it is filled in, put
the export's rows into the generic format above (source_tool "Measure Killer"). Not tested with the real tool.

Confirming. The dry run's `left_out_proposed.confirm` gives the exact entry to add to `confirmed` (the same argument
that confirms relationships): {"leave_out": "all"} or {"leave_out": ["orders.note", "orders[Total amount]"]}. A column's
id is table.column, a measure's table[measure]. Only objects that are in the list can be left out this way.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import os
from dataclasses import dataclass, field, replace

from . import csn_onelake as _lake

DEFAULT_DIR = "Files/krusgraph/unused"
SWITCH = "KRUSGRAPH_LAKEHOUSE_UNUSED"                    # "0" turns the read off
HEADING = "Left out (proposed)"
PROPOSED, LEFT_OUT, REFUSED = "proposed_exclusion", "left_out", "refused"
KINDS = ("column", "measure")
MODEL = "model"                                          # SW3: a whole semantic model named as unused (cost_sweep, rule R2)
EXTENSIONS = (".csv", ".json")
MAX_FILES = 10
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
TEXT_LIMIT = 300
LEAVE_OUT = "leave_out"                                  # the key of a `confirmed` entry that confirms leaving out
NEEDED = "needed for a link"


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "1").strip().lower() not in ("0", "false", "no", "off")


@dataclass
class Entry:
    table: str
    name: str
    kind: str
    source_tool: str = ""
    reason: str = ""
    file: str = ""
    row: int = 0

    @property
    def id(self) -> str:
        return f"{self.table}[{self.name}]" if self.kind == "measure" else f"{self.table}.{self.name}"

    def source(self) -> dict:
        out = {"file": self.file, "row": self.row}
        if self.source_tool:
            out["source_tool"] = self.source_tool
        return out


# ------------------------------------------------------------------ adapters ------------------------------------------

def _text(v) -> str:
    return " ".join(str(v if v is not None else "").split())[:TEXT_LIMIT]


class Generic:
    """The tool-neutral list: table, column_or_measure, kind, source_tool, reason (module docstring)."""
    name = "generic"
    pending = False
    REQUIRED = ("table", "column_or_measure", "kind")
    OPTIONAL = ("source_tool", "reason")

    def recognises(self, header) -> bool:
        return set(self.REQUIRED) <= {_norm(h) for h in header}

    def rows(self, file: str, records: list[dict]) -> tuple[list[Entry], list[dict]]:
        entries, skipped = [], []
        for i, r in enumerate(records, start=1):
            r = {_norm(k): v for k, v in (r or {}).items()} if isinstance(r, dict) else {}
            table, name, kind = _text(r.get("table")), _text(r.get("column_or_measure")), _text(r.get("kind")).lower()
            if kind == MODEL and table:                  # SW3: table holds the model's name; column_or_measure stays empty
                entries.append(Entry(table, name, kind, _text(r.get("source_tool")), _text(r.get("reason")), file, i))
            elif not table or not name:
                skipped.append({"file": file, "row": i, "why": "table and column_or_measure are required"})
            elif kind not in KINDS:
                skipped.append({"file": file, "row": i, "why": f"kind is {kind or 'empty'}; it is column, measure or model"})
            else:
                entries.append(Entry(table, name, kind, _text(r.get("source_tool")), _text(r.get("reason")), file, i))
        return entries, skipped


class MeasureKiller:
    """PLACEHOLDER. Measure Killer's export format is not known to this project yet: the maker has been asked (round MK2).
    No column name of that tool is assumed here. Fill in `recognises` and `rows` from the documented format, add a
    test with a synthetic file in that format, and change docs/MODEL-HYGIENE.md's "Measure Killer's export" section.
    Until then this adapter recognises nothing, and a file that names it is skipped with PENDING."""
    name = "measure_killer"
    pending = True
    PENDING = ("an adapter for Measure Killer's own export is not written yet: its format is pending. Put its rows in the "
               "generic format (table, column_or_measure, kind, source_tool, reason) instead")

    def recognises(self, header) -> bool:            # format pending: never guesses
        return False

    def rows(self, file: str, records: list[dict]) -> tuple[list[Entry], list[dict]]:
        raise NotImplementedError(self.PENDING)


ADAPTERS = {"generic": Generic(), "measure_killer": MeasureKiller()}


def _norm(h) -> str:
    return str(h or "").strip().lower().replace(" ", "_").replace("-", "_")


def parse(file: str, raw: bytes) -> tuple[list[Entry], list[dict], str | None]:
    """(entries, rows skipped, why the whole file was not used or None). Never raises for what a file holds."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], [], "not UTF-8 text"
    adapter_name = ""
    if file.lower().endswith(".json"):
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return [], [], "not JSON"
        if isinstance(obj, dict):
            adapter_name = _norm(obj.get("adapter") or "")
            records = obj.get("objects")
        else:
            records = obj
        if not isinstance(records, list):
            return [], [], 'not a list of objects, nor {"objects": [...]}'
        header = set().union(*[set(r) for r in records if isinstance(r, dict)]) if records else set()
    else:
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        header = reader.fieldnames or []
        records = list(reader)
    if adapter_name and adapter_name not in ADAPTERS:
        return [], [], f"adapter {adapter_name!r} is not known; known: {', '.join(ADAPTERS)}"
    adapter = ADAPTERS.get(adapter_name) or next((a for a in ADAPTERS.values() if a.recognises(header)), None)
    if adapter is None:
        return [], [], ("not the generic unused-objects format (columns table, column_or_measure, kind, source_tool, "
                        "reason); a Measure Killer export is not read yet: its format is pending")
    if adapter.pending:
        return [], [], adapter.PENDING
    if len(records) > MAX_ROWS:
        return [], [], f"more than {MAX_ROWS} rows; not used"
    entries, skipped = adapter.rows(file, records)
    return entries, skipped, None


# ------------------------------------------------------------------ reading the lakehouse's Files ---------------------

@dataclass
class Found:
    path: str = DEFAULT_DIR
    entries: list = field(default_factory=list)
    used: list = field(default_factory=list)            # [{file, rows}]
    skipped: list = field(default_factory=list)         # [{file, why}] or [{file, row, why}]
    not_read: dict | None = None

    def report(self) -> dict:
        out = {"looked_in": self.path, "files": self.used}
        if self.skipped:
            out["skipped"] = self.skipped
        if self.not_read:
            out["not_read"] = self.not_read
        return out


def find(lake: _lake.OneLake, path: str = DEFAULT_DIR) -> Found:
    """The lists in `path` (a folder under Files, not recursively). A folder that is not there says nothing (an empty
    Found); a refusal is kept in not_read. Never raises for what OneLake answers."""
    found = Found(path)
    try:
        names = sorted(lake.list(path), key=lambda x: x["name"].lower())
    except _lake.NotRead as e:
        if e.kind != "missing":
            found.not_read = {"kind": e.kind, "why": e.why}
        return found
    files = []
    for x in names:
        if x["is_dir"]:
            continue
        if not x["name"].lower().endswith(EXTENSIONS):
            found.skipped.append({"file": x["name"], "why": "not a .csv or .json file; not opened"})
        elif x["size"] > MAX_FILE_BYTES:
            found.skipped.append({"file": x["name"], "why": f"larger than {MAX_FILE_BYTES // (1024 * 1024)} MB; not opened"})
        else:
            files.append(x)
    for x in files[MAX_FILES:]:
        found.skipped.append({"file": x["name"], "why": f"more than {MAX_FILES} files in the folder; not opened"})
    for x in files[:MAX_FILES]:
        try:
            raw = lake.read(x["name"], MAX_FILE_BYTES)
        except _lake.NotRead as e:
            found.skipped.append({"file": x["name"], "why": e.why})
            continue
        entries, rows_skipped, why = parse(x["name"], raw)
        if why:
            found.skipped.append({"file": x["name"], "why": why})
            continue
        found.entries += entries
        found.skipped += rows_skipped
        found.used.append({"file": x["name"], "rows": len(entries)})
    return found


# ------------------------------------------------------------------ the confirmation in `confirmed` --------------------

def split_confirmed(confirmed):
    """(the relationship entries, what to leave out): the entries {"leave_out": ...} are taken out of `confirmed`, so
    every other reader of it sees relationships only. What to leave out is None (nothing said), "all", or a set of ids
    in lower case."""
    if not confirmed or not isinstance(confirmed, list):
        return confirmed, None
    rels, leave = [], None
    for c in confirmed:
        if isinstance(c, dict) and LEAVE_OUT in c and not c.get("source"):
            v = c[LEAVE_OUT]
            if isinstance(v, str) and v.strip().lower() == "all" or v is True:
                leave = "all"
            elif leave != "all":
                ids = [v] if isinstance(v, str) else list(v or [])
                leave = (leave or set()) | {str(x).strip().lower() for x in ids if str(x).strip()}
        else:
            rels.append(c)
    return (rels or None) if rels != confirmed else confirmed, leave


# ------------------------------------------------------------------ the plan ------------------------------------------

def _link_columns(plan) -> dict[tuple[str, str], str]:
    """(table, column) in lower case -> why it cannot be left out: a key, or a column a link joins on."""
    out: dict[tuple[str, str], str] = {}
    for t, (cols, rule) in (plan.keys or {}).items():
        for c in cols:
            out.setdefault((t.lower(), c.lower()), f"{c} is the key of {t} ({rule}): {NEEDED}")
    for r in list(plan.relationships or []) + list(getattr(plan, "extended", None) or []):
        what = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} ({r.rule})"
        for c in r.source_cols:
            out.setdefault((r.source.lower(), c.lower()), f"{r.source}.{c} is used by the link {what}: {NEEDED}")
        for c in r.target_cols:
            out.setdefault((r.target.lower(), c.lower()), f"{r.target}.{c} is used by the link {what}: {NEEDED}")
        for c in (getattr(r, "valid_on", None) or {}).values():
            if isinstance(c, str) and c != "today":
                for side in (r.source, r.target):
                    out.setdefault((side.lower(), c.lower()), f"{side}.{c} is used by the link {what}: {NEEDED}")
    return out


def apply(plan, found: Found | None, leave):
    """The plan with `plan.unused` (what the list proposes, what is refused and why, what was left out) and, for what
    the person confirmed, a copy of the plan without those columns and with `left_out_measures` for the semantic model.
    The plan itself is returned unchanged when there is no list and nothing was confirmed."""
    if found is not None and any(e.kind == MODEL for e in found.entries):     # SW3: model rows are cost_sweep's, not a plan's
        found = replace(found, entries=[e for e in found.entries if e.kind != MODEL])
    if (found is None or not (found.entries or found.skipped or found.not_read)) and not leave:
        return plan
    found = found or Found()
    tables = {t.name.lower(): t for t in plan.schema}
    needed = _link_columns(plan)
    proposed, refused, not_found, seen = [], [], [], set()
    for e in found.entries:
        t = tables.get(e.table.lower())
        if e.kind == "column":
            if t is None:
                not_found.append({"id": e.id, **e.source(), "why": f"table {e.table} is not in the plan"})
                continue
            if not t.has(e.name):
                not_found.append({"id": e.id, **e.source(), "why": f"column {e.name} is not in {t.name}"})
                continue
            e = replace(e, table=t.name, name=t.col(e.name))
            why = needed.get((t.name.lower(), e.name.lower()))
            if why:
                refused.append({"id": e.id, "kind": e.kind, "status": REFUSED, **e.source(), "why": why})
                continue
        elif t is not None:
            e = replace(e, table=t.name)
        if e.id.lower() in seen:
            continue
        seen.add(e.id.lower())
        proposed.append(e)
    chosen = {e.id.lower() for e in proposed} if leave == "all" else {e.id.lower() for e in proposed} & (leave or set())
    items = [{"id": e.id, "kind": e.kind, "table": e.table, e.kind: e.name, "status": LEFT_OUT if e.id.lower() in chosen else PROPOSED,
              **e.source(), "why": e.reason or "named as unused in the list"} for e in proposed]
    out = {"heading": HEADING, **found.report(), "items": items}
    if refused:
        out["refused"] = refused
    if not_found:
        out["not_found"] = not_found
    if isinstance(leave, set) and (unknown := sorted(leave - {e.id.lower() for e in proposed})):
        out["not_in_list"] = {"ids": unknown, "why": "only objects in the list, and not refused, can be left out this way"}
    waiting = [x["id"] for x in items if x["status"] == PROPOSED]
    if waiting:
        out["confirm"] = {"said": "Nothing is left out yet. To leave these out of this build, call again with this entry added to "
                                  "confirmed (all of them, or the ids you choose).",
                          "confirmed": [{LEAVE_OUT: "all"}], "or": [{LEAVE_OUT: waiting}]}
    gone_cols = {(e.table, e.name) for e in proposed if e.kind == "column" and e.id.lower() in chosen}
    gone_measures = {(e.table.lower(), e.name.lower()) for e in proposed if e.kind == "measure" and e.id.lower() in chosen}
    out["said"] = (f"{len(items)} object(s) in the list proposed for leaving out, {len(chosen)} confirmed and left out"
                   + (f"; {len(refused)} refused ({NEEDED})" if refused else "") + "."
                   + (" A measure is left out of the semantic model only; the views have no measures." if any(e.kind == "measure" for e in proposed) else ""))
    q = copy.copy(plan)
    if gone_cols:
        q.schema = replace(plan.schema, tables={n: (replace(t, columns=[c for c in t.columns if (t.name, c.name) not in gone_cols])
                                                    if any(tt == t.name for tt, _ in gone_cols) else t)
                                                for n, t in plan.schema.tables.items()})
    q.unused = out
    q.left_out_measures = gone_measures
    return q


def answer(plan) -> dict | None:
    """What a dry run shows under "Left out (proposed)"; None when the plan read no list."""
    return getattr(plan, "unused", None)


def drop_measures(measures: list[dict], gone: set, on_gold: bool = False) -> tuple[list[dict], list[dict]]:
    """(the measures kept, those left out). A measure is left out when the list names its table and name; on the model
    over the gold views, whose tables are views, by name alone."""
    if not gone:
        return measures, []
    names = {n for _, n in gone}
    keep, out = [], []
    for m in measures:
        hit = (str(m.get("table", "")).lower(), str(m.get("name", "")).lower()) in gone or (on_gold and str(m.get("name", "")).lower() in names)
        (out if hit else keep).append(m)
    return keep, [{"table": m["table"], "measure": m["name"]} for m in out]
