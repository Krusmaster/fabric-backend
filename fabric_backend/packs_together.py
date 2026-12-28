"""SWALL1 (27 December 2026): the switched-on parts read together, so one switch takes nothing away from another part.

Each knowledge pack behind its own switch (service_desks, bank_files, sie4, peppol) was made and tested alone, and
sap_pack.match_any names ONE pack per schema: the one that recognises most tables. With SAP's tables and the twelve SIE
tables in one schema the SIE pack won, and SAP's keys, links and column notes were no longer read. Here a schema's packs
are read side by side:

- matches(schema): the pack match_any finds among the packs without a switch, and each switched-on pack that recognises
  tables of its own and shares no table with one already taken (more tables first, as match_any ranks them);
- merged(parts): one plan.pack, with the pack without a switch as `pack` and `tables`, as it reads with every switch
  off, and the others under `also`;
- every(pack): the packs of a plan.pack one by one, for the readers that load a pack by name.

With none of these switches on, gated_packs() is empty and infer._pack, multi_schema.packs and privacy take exactly the
path they took before.

fit(plan, limit): the ingest plan's long drafts. Both bank cards name the same notebook: its source is written once.
When the answer is still over the limit, first the drafted match view of KRUSGRAPH_PAYMENT_REFS (about 150 000 characters
in each dialect) and then each notebook's source is replaced by its digest, so that the plan's systems are not cut to
make room for a draft's text.
"""
from __future__ import annotations

import hashlib
import json


def gated_packs() -> list[str]:
    """The packs that are read only because their switch is on, in alphabetical order; empty with the switches off.
    SWALL2: every pack that is neither in packs/ nor from a private package, not a list kept here. The Fortnox pack
    (KRUSGRAPH_FORTNOX_PAYMENTS), added later, was missing from that list and took SAP's keys and links away."""
    from . import private_ext, sap_pack
    own = {p.name for p in sap_pack.PACKS.iterdir() if p.is_dir()}
    return [p for p in sap_pack.available() if p not in own | set(private_ext.plugin_packs())]


def ungated_packs() -> list[str]:
    from . import sap_pack
    gated = set(gated_packs())
    return [p for p in sap_pack.available() if p not in gated]


def gated_matches(schema) -> list:
    """Each switched-on pack's own match over the schema, by match_any's conditions; [] with the switches off."""
    from . import sap_pack
    return [m for p in gated_packs() if (m := sap_pack.match_any(schema, names=[p])) is not None]


def matches(first, gated: list) -> list:
    """The matches read side by side. `first` is the match of the packs without a switch (or None). Most tables first (a
    tie goes to `first`, then by name); one that shares a table with a match already taken is left out, so a table has
    one pack."""
    out, taken = [], set()
    for m in sorted([m for m in (first, *gated) if m is not None],
                    key=lambda m: (-len(m.tables), m is not first, m.pack)):
        if not taken & set(m.tables):
            out.append(m)
            taken |= set(m.tables)
    return sorted(out, key=lambda m: m is not first)       # stable: `first` leads, the others keep their order


def merged(parts: list[tuple]) -> tuple:
    """infer._pack's four parts for several packs in one schema; the first part leads and stays plan.pack."""
    if len(parts) == 1:
        return parts[0]
    top, keys, rels, tables = dict(parts[0][0]), dict(parts[0][1]), list(parts[0][2]), set(parts[0][3])
    top["amounts"], top["not_applied"] = list(top["amounts"]), list(top["not_applied"])
    top["also"] = {}
    for summary, k, r, t in parts[1:]:
        top["also"][summary["pack"]] = {x: summary[x] for x in ("tables", "status", "missing_tables", "missing_columns",
                                                               "sources", "traps", "lit_by") if summary.get(x)}
        top["amounts"] += summary["amounts"]
        top["not_applied"] += summary["not_applied"]
        keys.update(k)
        rels += r
        tables |= t
    return top, keys, rels, tables


def order(found: list[tuple]) -> list[tuple]:
    """multi_schema.packs' parts (schema, summary, ...): most tables first; a switched-on pack never leads over a pack
    without a switch. With the switches off the order is by the number of tables alone, as before."""
    gated = set(gated_packs())
    return sorted(found, key=lambda x: (x[1]["pack"] in gated, -len(x[4])))


def join(top: dict, rest: list[dict]) -> dict:
    """A combined plan's pack: what the switched-on packs of the other schemas add to the leading one (`also`, amounts and
    links not applied). Unchanged when no other schema has one."""
    gated = set(gated_packs())
    also = {k: dict(v) for k, v in (top.get("also") or {}).items()}
    for sm in rest:
        if sm["pack"] in gated:
            top["amounts"] = list(top["amounts"]) + list(sm["amounts"])
            top["not_applied"] = list(top["not_applied"]) + list(sm["not_applied"])
        for name, x in (sm.get("also") or {}).items():
            if name in also:
                also[name] = {**also[name], "tables": {**also[name]["tables"], **x["tables"]}}
            else:
                also[name] = dict(x)
    if also:
        top["also"] = also
    return top


def every(pack: dict | None) -> list[tuple[str, dict]]:
    """[(pack name, {table: pack table})] of a plan.pack: the leading pack, then those under `also`."""
    if not pack or not pack.get("pack"):
        return []
    return [(pack["pack"], pack.get("tables") or {})] + [(n, x["tables"]) for n, x in (pack.get("also") or {}).items()]


def part_of(pack: dict | None, table: str) -> dict | None:
    """plan.pack as one table reads it: the pack under `also` that recognises the table, else plan.pack itself."""
    for name, x in ((pack or {}).get("also") or {}).items():
        if table in x["tables"]:
            return {**pack, "pack": name, "tables": x["tables"]}
    return pack


# ------------------------------------------------------------------ the ingest plan's long drafts ------------------
LONG_SQL = 1_500              # a drafted statement longer than this is replaced; a short one stays


def _size(plan: dict) -> int:
    return len(json.dumps(plan, indent=2, ensure_ascii=False))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fit(plan: dict, limit: int, size=_size) -> dict:
    """The plan with its long drafts fitted: untouched while it fits `limit`, or when it carries none. `size` measures it as
    it will be written."""
    drafts = [(s["id"], s["notebook_draft"]) for s in plan["systems"] if (s.get("notebook_draft") or {}).get("source")]
    view = (plan.get("payment_references") or {}).get("gold_view_draft") or {}
    if not (drafts or view.get("sql")) or size(plan) <= limit:
        return plan
    first: dict[str, str] = {}
    for sid, d in drafts:                          # both bank cards name one notebook: its source once
        if d["source"] in first:
            d["same_as"] = first[d.pop("source")]
        else:
            first[d["source"]] = sid
    if size(plan) <= limit:
        return plan
    pairs = (view.get("maybe_read_twice") or {}).get("sql")        # DRAFTSUM1: the listing SELECT goes first; the view matters more
    if pairs and not all(isinstance(x, dict) for x in pairs.values()):      # SWALL3: the tool and then the hosted limit both fit it
        view["maybe_read_twice"]["sql"] = {name: {"characters": len(x), "sha256": _digest(x)} for name, x in pairs.items()}
        view["maybe_read_twice"]["sql_note"] = "Left out so that the plan's systems fit in one answer. It is payment_refs.maybe_sql() in the Krusgraph package."
    if size(plan) <= limit:
        return plan
    sql = view.get("sql")
    if sql:
        view["sql"] = {name: [x if len(x) <= LONG_SQL else {"view": v, "characters": len(x), "sha256": _digest(x)}
                              for v, x in zip(view["views"], statements)] for name, statements in sql.items()}
        view["sql_note"] = ("A long statement is left out so that the plan's systems fit in one answer. It is "
                            "payment_refs.gold_view_draft() in the Krusgraph package.")
    if size(plan) <= limit:
        return plan
    for _, d in drafts:
        if "source" in d:
            src = d.pop("source")
            d["source_sha256"] = _digest(src)
            d["source_lines"] = src.count("\n")
            d["source_note"] = ("Left out so that the plan's systems fit in one answer. It is notebook_draft() of the "
                                "system's module in the Krusgraph package.")
    for name, statements in (sql or {}).items():       # REPAMT1: with the notebooks left out, each statement that fits
        for i, x in enumerate(statements):
            short, view["sql"][name][i] = view["sql"][name][i], x
            if size(plan) > limit:
                view["sql"][name][i] = short
    if sql and view["sql"] == sql:
        del view["sql_note"]
    return plan
