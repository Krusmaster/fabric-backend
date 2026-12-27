"""REG1 (27 December 2026): open registers as a reference side for cross_match, behind the operator switch
KRUSGRAPH_REGISTERS (off by default: every answer stays as before). docs/REGISTERS.md lists the sources, licences and
the dates they were read.

**What a register is here.** A file the customer downloads from the register and loads into their own lakehouse
(route I8): GLEIF's Golden Copy of LEI records (Level 1) and of relationship records (Level 2), and the Brønnøysund
Register Centre's file of entities in Enhetsregisteret (Norwegian organisation numbers). Krusgraph never calls a
register, never downloads a file and distributes nothing: it reads the table the customer loaded, as it reads any
other table, and only counts. The register's three source cards (sources/registers/*.json) are read by ingest_plan only
with the switch on.

**Which tables.** A register table is recognised by its columns only, wherever it lies in the plan (names compared
without case and without dots, underscores or spaces, so `Entity.LegalName`, `Entity_LegalName` and `entitylegalname`
are one name). It is never a customer master, so cross_match makes no side and no candidate of it.

**What it adds (reference).** On an M1 candidate that cross_match has already named and counted, on an LEI (with
KRUSGRAPH_ID_CHECKS on: LEI is an identifier only then) or an organisation number, one counting statement per side looks
the values up in the register, after IDCHK1's checks (id_checks.steps): a value whose check digit fails is not looked up;
a value in the register is confirmed with its status; a value the register does not have, and an LEI whose registration
is RETIRED, ANNULLED or DUPLICATE, is a finding. For the Brønnøysund file only values with the Norwegian shape (9 digits)
are looked up: a Swedish number is outside that register, not missing from it. The reference never changes a
candidate's counts, offer or pairs, never adds a candidate, and never links two systems: two customers that the register
places in one group stay two customers.

**The group tree (Level 2).** For every customer (or supplier) master with an LEI column, the direct and the ultimate
parent the register holds (IS_DIRECTLY_CONSOLIDATED_BY, IS_ULTIMATELY_CONSOLIDATED_BY; relationship ACTIVE, both nodes
LEIs, the record not RETIRED, ANNULLED or DUPLICATE), as a gold draft (`group_tree_sql`) and as counts: rows with an LEI,
rows with a direct and with an ultimate parent, ultimate parents shared by two or more different LEIs, and those shared
across two systems. Only what the register says: no ownership share, no parent the register does not hold.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

FLAG = "KRUSGRAPH_REGISTERS"
_ON = {"1", "true", "yes", "on"}
CARDS = Path(__file__).with_name("sources") / "registers"

# The registers by their columns (joined names: lower case, letters and digits only). `need` must all be there; `may`
# is read when it is. GLEIF: the Golden Copy CSV header rows of 27 December 2026 (docs/REGISTERS.md). Brønnøysund: the
# field names of Enhetsregisteret's OpenAPI description (brreg/openAPI on GitHub, read 27 December 2026).
REGISTERS = {
    "gleif_lei": {"name": "GLEIF LEI records (Level 1)", "kind": "LEI", "norm": "LEI", "card": "gleif_lei",
                  "need": {"id": "lei", "name": "entitylegalname", "country": "entitylegaladdresscountry",
                           "entity_status": "entityentitystatus", "status": "registrationregistrationstatus"},
                  "may": {}},
    "gleif_rr": {"name": "GLEIF relationship records (Level 2)", "kind": "LEI parent", "norm": None, "card": "gleif_rr",
                 "need": {"start": "relationshipstartnodenodeid", "start_type": "relationshipstartnodenodeidtype",
                          "end": "relationshipendnodenodeid", "end_type": "relationshipendnodenodeidtype",
                          "type": "relationshiprelationshiptype", "rel_status": "relationshiprelationshipstatus",
                          "status": "registrationregistrationstatus"},
                 "may": {}},
    "brreg": {"name": "Enhetsregisteret (Brønnøysund Register Centre)", "kind": "organisation number", "norm": "ORGNR",
              "card": "brreg",
              "need": {"id": "organisasjonsnummer", "name": "navn", "bankrupt": "konkurs", "winding_up": "underavvikling"},
              "may": {"forced": "undertvangsavviklingellertvangsopplosning", "form": "organisasjonsformkode"}},
}
BY_KIND = {"LEI": "gleif_lei", "organisation number": "brreg"}
DEAD = ("RETIRED", "ANNULLED", "DUPLICATE")          # an LEI registration that no longer identifies an entity: a finding
PARENT_TYPES = {"direct": "IS_DIRECTLY_CONSOLIDATED_BY", "ultimate": "IS_ULTIMATELY_CONSOLIDATED_BY"}
NLOD = ("Contains data under the Norwegian licence for Open Government data (NLOD) distributed by "
        "Brønnøysundregistrene.")
SOURCE = {"gleif_lei": "Source: the GLEIF Golden Copy you loaded (CC0).",
          "gleif_rr": "Source: the GLEIF Golden Copy you loaded (CC0).",
          "brreg": NLOD}
NEVER = ("A register is a reference: it says whether a number exists and with which status. It adds evidence to a "
         "candidate and never links two systems on its own.")


def on(environ=None) -> bool:
    """KRUSGRAPH_REGISTERS: read the registers the customer loaded as a reference side of cross_match. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


# ------------------------------------------------------------------------------------------------ the cards
@lru_cache(maxsize=1)
def _cards() -> str:
    out = {}
    for p in sorted(CARDS.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["card"]] = data
    return json.dumps(out)


def cards() -> dict[str, dict]:
    """{card id: card} of the three register cards, in ingest_plan's card form (a copy)."""
    return json.loads(_cards())


# ------------------------------------------------------------------------------------------------ the tables
def _j(name: str) -> str:
    from .combine import _joined
    return _joined(name)


def find(s) -> dict[str, dict]:
    """{register id: {register, name, table, cols: {role: column}}} for each register table in the plan (the first by
    table name when there are several)."""
    out: dict[str, dict] = {}
    for t in sorted(s, key=lambda t: t.name.lower()):
        cols = {_j(c.name): c.name for c in t.columns}
        for rid, r in REGISTERS.items():
            if rid in out or not all(j in cols for j in r["need"].values()):
                continue
            got = {role: cols[j] for role, j in r["need"].items()}
            got.update({role: cols[j] for role, j in r["may"].items() if j in cols})
            out[rid] = {"register": rid, "name": r["name"], "table": t.name, "cols": got}
            break
    return out


def lei_column(side: dict) -> str | None:
    """The LEI column of a master (by IDCHK1's names for an LEI, whatever KRUSGRAPH_ID_CHECKS says), or None."""
    from .id_checks import EXTRA_IDENTIFIERS
    names = EXTRA_IDENTIFIERS["LEI"]
    for c in side["columns"]:
        j = _j(c)
        if j in names or any(j.endswith(n) and len(n) >= 4 for n in names):
            return c
    return None


# ------------------------------------------------------------------------------------------------ the SQL
def _text(x: str, d) -> str:
    from .cross_match import _text as t
    return t(x, d)


def _layers(base: str, keep: list[str], norm: str, d) -> str:
    """base (SELECT ... AS v plus the `keep` columns), with the norm's steps applied to v one layer each."""
    from .cross_match import steps
    sql, ks = base, ", ".join(f"x.{k}" for k in keep)
    for f in steps(norm, d):
        sql = f"SELECT {ks}, {f('x.v')} AS v FROM ({sql}) AS x"
    return sql


def _truthy(col: str, d) -> str:
    return f"LOWER(LTRIM(RTRIM({_text(f't.{d.quote(col)}', d)}))) IN ('true', '1')"


def register_sql(reg: dict, d) -> str:
    """SELECT s (the status), e (the entity status), v (the number in the candidate's normal form) FROM the register."""
    q, c = d.quote, reg["cols"]
    if reg["register"] == "gleif_lei":
        s, e = f"UPPER({_text('t.' + q(c['status']), d)})", f"UPPER({_text('t.' + q(c['entity_status']), d)})"
    else:
        parts = [("bankrupt", "BANKRUPT"), ("forced", "FORCED_DISSOLUTION"), ("winding_up", "WINDING_UP")]
        s = ("CASE " + " ".join(f"WHEN {_truthy(c[k], d)} THEN '{w}'" for k, w in parts if k in c)
             + " ELSE 'REGISTERED' END")
        e = f"{_text('t.' + q(c['form']), d)}" if "form" in c else _text("NULL", d)
    base = f"SELECT {s} AS s, {e} AS e, t.{q(c['id'])} AS v FROM {d.table('+', reg['table'])} AS t"
    return _layers(base, ["s", "e"], REGISTERS[reg["register"]]["norm"], d)


def _outside(reg: dict, x: str, d) -> str:
    """A value the register cannot hold: for Enhetsregisteret, one that is not 9 digits (a Swedish number)."""
    if reg["register"] != "brreg":
        return "1 = 0"
    from .id_checks import DIGITS, _all, _ends
    return f"NOT ({_all(x, 1, 9, DIGITS, d)} AND {_ends(x, 9)})"


def lookup_sql(side: dict, ref: dict, reg: dict, d) -> str:
    """One statement: the side's values grouped by what the register says (kind: bad | outside | missing | found, with
    the register's status and entity status). Counts only."""
    from .cross_match import side_sql
    n = d.count
    norm = REGISTERS[reg["register"]]["norm"]
    return (f"WITH a AS ({side_sql(side, ref, norm, d)}),\n"
            f"r AS (SELECT y.v, MIN(y.s) AS s, MIN(y.e) AS e FROM ({register_sql(reg, d)}) AS y "
            f"WHERE y.v IS NOT NULL AND y.v <> '' AND SUBSTRING(y.v, 1, 1) <> '#' GROUP BY y.v)\n"
            f"SELECT z.kind, z.s, z.e, {n}(*) AS n FROM (SELECT CASE WHEN SUBSTRING(a.v, 1, 1) = '#' THEN 'bad' "
            f"WHEN {_outside(reg, 'a.v', d)} THEN 'outside' WHEN r.v IS NULL THEN 'missing' ELSE 'found' END AS kind, "
            f"r.s AS s, r.e AS e FROM a LEFT JOIN r ON a.v = r.v WHERE a.v IS NOT NULL AND a.v <> '') AS z "
            f"GROUP BY z.kind, z.s, z.e")


# REPAMT1: which rows a finding is about. A count alone ("1 BANKRUPT") left the reader to look the row up.
NAMED = ("BANKRUPT", "FORCED_DISSOLUTION", "WINDING_UP", *DEAD)     # the statuses whose rows are named, and "missing"
MAX_NAMED = 5                                                      # rows named per status; the rest is counted


def named_rows_sql(side: dict, ref: dict, reg: dict, d) -> str:
    """One statement: for each status in NAMED, and for a number that is not in the register (MISSING), the first MAX_NAMED
    rows of the side by their own key (k0.., in key order), with v, the number looked up, only to be compared (_row_key)."""
    from .cross_match import side_sql
    norm = REGISTERS[reg["register"]]["norm"]
    ks = [f"k{i}" for i in range(len(side["key"]))]
    names = ", ".join(f"'{x}'" for x in ("MISSING", *NAMED))
    group = ", ".join(f"b.{k}" for k in ks)               # one row per key as it is: the grouping has v worked out once
    return (f"WITH a AS (SELECT {group}, MIN(b.v) AS v FROM ({side_sql(side, ref, norm, d)}) AS b GROUP BY {group}),\n"
            f"r AS (SELECT y.v, MIN(y.s) AS s FROM ({register_sql(reg, d)}) AS y "
            f"WHERE y.v IS NOT NULL AND y.v <> '' AND SUBSTRING(y.v, 1, 1) <> '#' GROUP BY y.v),\n"
            f"z AS (SELECT CASE WHEN SUBSTRING(a.v, 1, 1) = '#' THEN 'BAD' WHEN {_outside(reg, 'a.v', d)} THEN 'OUTSIDE' "
            f"WHEN r.v IS NULL THEN 'MISSING' ELSE r.s END AS s, {', '.join(f'a.{k}' for k in ks)}, a.v "
            f"FROM a LEFT JOIN r ON a.v = r.v WHERE a.v IS NOT NULL AND a.v <> ''),\n"
            f"w AS (SELECT z.*, ROW_NUMBER() OVER (PARTITION BY z.s ORDER BY {', '.join(f'z.{k}' for k in ks)}) AS rn "
            f"FROM z WHERE z.s IN ({names}))\n"
            f"SELECT w.s, {', '.join(f'w.{k}' for k in ks)}, w.v FROM w WHERE w.rn <= {MAX_NAMED} ORDER BY w.s, w.rn")


def _person_number(text: str) -> bool:
    """A value with the shape of a Nordic personal number (a birth date and three to five more digits): a sole trader's
    organisation number is the person's own in Sweden, and some systems use it as the customer number."""
    t = "".join(ch for ch in str(text) if ch.isdigit())
    if "".join(ch for ch in str(text) if ch.isalpha()) or len(t) not in (10, 11, 12):
        return False
    day = lambda x: 1 <= int(x) <= 31 or 41 <= int(x) <= 91         # +40 and +60: synthetic and coordination numbers
    month = lambda x: 1 <= int(x) <= 12
    ymd = t[-10:]
    return (len(t) != 11 and month(ymd[2:4]) and day(ymd[4:6])) or (len(t) != 12 and day(t[:2]) and month(t[2:4]))


def _row_key(side: dict, row: dict, personal: set[str]) -> str:
    """'NO 10010': the row's own key, never the number that was looked up. A key part is *** when its column is personal
    data by name (privacy.py) or an official identifier, or when its value is the number itself or has a personal
    number's shape."""
    from .cross_match import identifier_of
    from .privacy import MASK
    plain = lambda x: "".join(ch for ch in str(x).upper() if ch.isalnum())
    out = []
    for i, k in enumerate(side["key"]):
        v = row.get(f"k{i}")
        hide = (k.lower() in personal or identifier_of(k) or (v is not None and (plain(v) == plain(row.get("v")) or _person_number(v))))
        out.append(f"{k} {'NULL' if v is None else MASK if hide else str(v).strip()}")
    return ", ".join(out)


def _named(side: dict, k: dict, rows, personal: set[str]) -> tuple[dict, list[str]]:
    """({status: [row key]}, the lines that name them)."""
    from .cross_match import _pl
    rows, found = list(rows), {}
    for r in rows:
        found.setdefault(str(r.get("s")), []).append(_row_key(side, r, personal))
    lines = []
    for s in (*NAMED, "MISSING"):
        if not found.get(s):
            continue
        total = k["missing"] if s == "MISSING" else k["status"].get(s, 0)
        what = "not in the register file" if s == "MISSING" else s
        more = f" and {total - len(found[s])} more" if total > len(found[s]) else ""
        lines.append(f"{what[0].upper() + what[1:]}, {total} {side['table']} {_pl('row', total)} by key: {'; '.join(found[s])}{more}.")
    if any("***" in x for xs in found.values() for x in xs):
        lines.append("*** is a key that can be personal data (a sole trader's number, for example): look the row up in "
                     "the source system.")
    return found, lines


def _tally(rows) -> dict:
    k = {"with_value": 0, "bad": 0, "outside": 0, "missing": 0, "found": 0, "dead": 0, "status": {}, "entity_status": {}}
    for r in rows:
        kind, n = str(r.get("kind")), int(r.get("n") or 0)
        k["with_value"] += n
        k[kind] = k.get(kind, 0) + n
        if kind == "found":
            st, es = str(r.get("s") or "NULL"), r.get("e")
            k["status"][st] = k["status"].get(st, 0) + n
            if es:
                k["entity_status"][str(es)] = k["entity_status"].get(str(es), 0) + n
            if st in DEAD:
                k["dead"] += n
    k["status"] = dict(sorted(k["status"].items()))
    k["entity_status"] = dict(sorted(k["entity_status"].items()))
    return k


def _side_line(table: str, reg: dict, k: dict) -> tuple[str, list[str]]:
    from .cross_match import _pl, _v
    looked = k["with_value"] - k["bad"] - k["outside"]
    status = ", ".join(f"{n} {s}" for s, n in k["status"].items())
    head = (f"{reg['name']}, {reg['table']}: {k['found']} of {looked} {table} {_pl('value', looked)} looked up "
            f"{_v('is', k['found'])} in the register" + (f" ({status})" if status else "") + ".")
    findings = []
    if k["missing"]:
        findings.append(f"{k['missing']} {table} {_pl('value', k['missing'])} {_v('is', k['missing'])} not in the "
                        "register file you loaded: a finding.")
    for s in DEAD:
        if k["status"].get(s):
            findings.append(f"{k['status'][s]} {table} {_pl('value', k['status'][s])} {_v('is', k['status'][s])} {s} in "
                            "the register: a finding.")
    extra = []
    if k["bad"]:
        extra.append(f"{k['bad']} {_v('fails', k['bad'])} the check digit and {_v('is', k['bad'])} not looked up")
    if k["outside"]:
        extra.append(f"{k['outside']} {_v('is', k['outside'])} not a Norwegian number and outside this register")
    if extra:
        head = head[:-1] + "; " + "; ".join(extra) + "."
    return head, findings


def _refs(c: dict) -> list[tuple[str, dict]]:
    return [("from", c["from"]), ("to", c["to"])]


def attach(res: dict, s, execute, d) -> dict:
    """cross_match.count's result with the reference added: on each counted M1 candidate on an LEI or an organisation
    number whose register is in the plan, `reference` (counts per side, findings, lines); and `reference` on the result
    (the registers found and the group tree). Never raises: a statement that fails is said, and nothing else changes."""
    from .cross_match import _why, sides
    from .privacy import personal_columns
    regs = find(s)
    if not regs:
        return res
    sd = sides(s, res.get("concept") or "customer")
    queries, out = 0, []
    for c in res["candidates"]:
        rid = BY_KIND.get(c.get("identifier") or "") if c.get("rule") == "M1" and c.get("counts") else None
        reg = regs.get(rid) if rid else None
        if reg is None:
            out.append(c)
            continue
        ref = {"register": rid, "name": reg["name"], "table": reg["table"], "sides": {}, "findings": [], "lines": []}
        for part, r in _refs(c):
            try:
                rows = list(execute(lookup_sql(sd[r["schema"]], r, reg, d)))
                queries += 1
            except Exception as e:
                ref["lines"].append(f"{reg['name']}: not counted for {r['table']} ({_why(e, s)}).")
                continue
            k = _tally(rows)
            ref["sides"][part] = k
            head, findings = _side_line(r["table"], reg, k)
            ref["lines"].append(head)
            ref["findings"] += findings
            if k["missing"] or any(k["status"].get(x) for x in NAMED):            # REPAMT1: which rows
                try:
                    side = sd[r["schema"]]
                    got = list(execute(named_rows_sql(side, r, reg, d)))
                    queries += 1
                    mine = {c.lower() for (t, c) in personal_columns(s, [side["table"]])}
                    named, words = _named(side, k, got, mine)
                    ref.setdefault("rows", {})[part] = named
                    ref.setdefault("row_lines", []).extend(words)      # never in the review file (cross_match.merge)
                except Exception as e:                                           # the counts stand without the names
                    ref["lines"].append(f"{reg['name']}: the rows of {r['table']} are not named ({_why(e, s)}).")
        ref["lines"] += ref["findings"] + [NEVER, SOURCE[rid]]
        out.append({**c, "reference": ref})
    top = {"registers": [{k: v for k, v in r.items() if k != "cols"} for r in regs.values()], "wording": NEVER}
    if "gleif_rr" in regs:
        top["group_tree"] = group_tree(s, execute, d, res.get("concept") or "customer", regs, sd)
        queries += top["group_tree"].pop("_queries", 0)
    return {**res, "candidates": out, "queries": res["queries"] + queries, "reference": top}


# ------------------------------------------------------------------------------------------------ the group tree
def _clean(x: str, d) -> str:
    return f"UPPER(REPLACE(LTRIM(RTRIM({_text(x, d)})), ' ', ''))"


def group_tree_select(s, d, concept: str = "customer", regs: dict | None = None, sd: dict | None = None) -> str | None:
    """WITH ... SELECT one row per master row with a well-formed LEI: source_system, source_table, source_key, lei,
    legal_name, lei_status, direct_parent_lei, direct_parent_name, ultimate_parent_lei, ultimate_parent_name, and how
    many such relationships the register holds for it (more than one is shown, never chosen). None without a
    relationship file or without a master with an LEI column."""
    from .cross_match import _keytext, _lit, side_sql, sides
    regs = regs if regs is not None else find(s)
    sd = sd if sd is not None else sides(s, concept)
    if "gleif_rr" not in regs:
        return None
    q = d.quote
    parts = []
    for x, side in sd.items():
        col = lei_column(side)
        if col is None:
            continue
        ref = {"alias": "t", "column": col, "table": side["table"]}
        keys = _keytext("y", [f"k{i}" for i in range(len(side["key"]))], d)
        parts.append(f"SELECT {_lit(x)} AS source_system, {_lit(side['table'])} AS source_table, {keys} AS source_key, "
                     f"y.v AS lei FROM ({side_sql(side, ref, 'LEI', d)}) AS y")
    if not parts:
        return None
    rr = regs["gleif_rr"]
    c = rr["cols"]
    t = d.table("+", rr["table"])
    up = lambda col: f"UPPER(LTRIM(RTRIM({_text('t.' + q(c[col]), d)})))"
    types = ", ".join(f"'{v}'" for v in PARENT_TYPES.values())
    dead = ", ".join(f"'{v}'" for v in DEAD)
    ctes = [f"c AS ({' UNION ALL '.join(parts)})",
            f"rr0 AS (SELECT {_clean('t.' + q(c['start']), d)} AS child, {_clean('t.' + q(c['end']), d)} AS parent, "
            f"{up('type')} AS kind FROM {t} AS t WHERE {up('rel_status')} = 'ACTIVE' AND {up('start_type')} = 'LEI' "
            f"AND {up('end_type')} = 'LEI' AND {up('type')} IN ({types}) AND {up('status')} NOT IN ({dead}))",
            f"rr AS (SELECT child, kind, MIN(parent) AS parent, {d.count}(*) AS n FROM rr0 GROUP BY child, kind)"]
    l1 = regs.get("gleif_lei")
    if l1:
        lc = l1["cols"]
        ctes.append(f"l AS (SELECT {_clean('t.' + q(lc['id']), d)} AS lei, MIN({_text('t.' + q(lc['name']), d)}) AS name, "
                    f"MIN(UPPER({_text('t.' + q(lc['status']), d)})) AS status FROM {d.table('+', l1['table'])} AS t "
                    f"GROUP BY {_clean('t.' + q(lc['id']), d)})")
    name = (lambda a: f"{a}.name") if l1 else (lambda a: _text("NULL", d))
    status = "l.status" if l1 else _text("NULL", d)
    joins = (" LEFT JOIN l ON l.lei = c.lei" if l1 else "")
    joins += f" LEFT JOIN rr AS dp ON dp.child = c.lei AND dp.kind = '{PARENT_TYPES['direct']}'"
    joins += " LEFT JOIN l AS ld ON ld.lei = dp.parent" if l1 else ""
    joins += f" LEFT JOIN rr AS up ON up.child = c.lei AND up.kind = '{PARENT_TYPES['ultimate']}'"
    joins += " LEFT JOIN l AS lu ON lu.lei = up.parent" if l1 else ""
    sel = (f"SELECT c.source_system, c.source_table, c.source_key, c.lei, {name('l')} AS legal_name, {status} AS lei_status, "
           f"dp.parent AS direct_parent_lei, {name('ld')} AS direct_parent_name, COALESCE(dp.n, 0) AS direct_parents, "
           f"up.parent AS ultimate_parent_lei, {name('lu')} AS ultimate_parent_name, COALESCE(up.n, 0) AS ultimate_parents "
           f"FROM c{joins} WHERE c.lei IS NOT NULL AND c.lei <> '' AND SUBSTRING(c.lei, 1, 1) <> '#'")
    return "WITH " + ",\n".join(ctes) + "\n" + sel


def group_tree_sql(s, gold: str = "gold", d=None, concept: str = "customer") -> dict[str, str]:
    """{table: Spark SQL}: the gold draft `<gold>.group_tree_<concept>` (one row per master row with an LEI, its direct
    and ultimate parent as the register holds them). {} without a relationship file or an LEI column."""
    from .dialects import DATABRICKS
    d = d or DATABRICKS
    sel = group_tree_select(s, d, concept)
    if sel is None:
        return {}
    name = f"group_tree_{concept}"
    return {name: f"CREATE OR REPLACE TABLE {d.quote(gold)}.{d.quote(name)} AS\n{sel}"}


def group_tree(s, execute, d, concept: str = "customer", regs: dict | None = None, sd: dict | None = None) -> dict:
    """The group tree counted: {rows_with_lei, in_register, with_direct_parent, with_ultimate_parent, shared_groups,
    customers_in_shared_groups, groups_across_systems, more_than_one, lines} (counts only, never an LEI or a name)."""
    from .cross_match import _pl, _v, _why
    sel = group_tree_select(s, d, concept, regs, sd)
    if sel is None:
        return {"lines": ["Group tree: no customer master with an LEI column, so no tree."], "_queries": 0}
    n = d.count
    shared = ("SELECT ultimate_parent_lei FROM g WHERE ultimate_parent_lei IS NOT NULL "
              f"GROUP BY ultimate_parent_lei HAVING {n}(DISTINCT lei) > 1")
    sql = (sel.replace("\nSELECT c.source_system", ",\ng AS (SELECT c.source_system", 1) + ")\n"
           f"SELECT (SELECT {n}(*) FROM g) AS rows_with_lei, "
           f"(SELECT {n}(*) FROM g WHERE lei_status IS NOT NULL) AS in_register, "
           f"(SELECT {n}(*) FROM g WHERE direct_parent_lei IS NOT NULL) AS with_direct_parent, "
           f"(SELECT {n}(*) FROM g WHERE ultimate_parent_lei IS NOT NULL) AS with_ultimate_parent, "
           f"(SELECT {n}(*) FROM ({shared}) AS x) AS shared_groups, "
           f"(SELECT {n}(DISTINCT lei) FROM g WHERE ultimate_parent_lei IN ({shared})) AS customers_in_shared_groups, "
           f"(SELECT {n}(*) FROM (SELECT ultimate_parent_lei FROM g WHERE ultimate_parent_lei IN ({shared}) "
           f"GROUP BY ultimate_parent_lei HAVING {n}(DISTINCT source_system) > 1) AS x) AS groups_across_systems, "
           f"(SELECT {n}(*) FROM g WHERE direct_parents > 1 OR ultimate_parents > 1) AS more_than_one")
    try:
        row = next(iter(execute(sql)))
    except Exception as e:
        return {"lines": [f"Group tree: not counted ({_why(e, s)})."], "_queries": 0}
    k = {f: int(row.get(f) or 0) for f in ("rows_with_lei", "in_register", "with_direct_parent", "with_ultimate_parent",
                                           "shared_groups", "customers_in_shared_groups", "groups_across_systems",
                                           "more_than_one")}
    word = {"customer": "customer", "supplier": "supplier"}.get(concept, concept)
    lines = [f"Group tree ({REGISTERS['gleif_rr']['name']}): {k['rows_with_lei']} {word} {_pl('row', k['rows_with_lei'])} "
             f"with a well-formed LEI; {k['with_direct_parent']} with a direct parent and {k['with_ultimate_parent']} "
             f"with an ultimate parent in the register."]
    if k["shared_groups"]:
        lines.append(f"{k['shared_groups']} ultimate {_pl('parent', k['shared_groups'])} {_v('is', k['shared_groups'])} "
                     f"shared by {k['customers_in_shared_groups']} different {word}s"
                     + (f"; {k['groups_across_systems']} across two or more systems" if k["groups_across_systems"] else "")
                     + f". They stay {word}s of their own: the tree links no {word} to another.")
    if k["more_than_one"]:
        lines.append(f"{k['more_than_one']} {_pl('row', k['more_than_one'])} {_v('has', k['more_than_one'])} more than "
                     "one active parent of one kind in the register: the first is shown and the number is counted.")
    lines.append("Only the relationships the register holds (active, both sides an LEI, not retired or annulled): no "
                 "ownership share and no parent the register does not hold.")
    lines.append(SOURCE["gleif_rr"])
    return {**k, "lines": lines, "_queries": 1}


# ------------------------------------------------------------------------------------------------ the demo
# A synthetic register file and two customer masters (sap.KNA1, bc.CUSTOMER). Every LEI begins with REG1, every
# organisation number is computed with its check digit and begins with 10 (Swedish) or 1 (Norwegian), every name is
# invented: none belongs to an entity we know of. The known answer is in tests/test_reg1_registers.py.
DEMO = ("sap", "bc", "ref")


def _mod97(text: str) -> int:
    from .id_checks import mod97
    return mod97(text)


def demo_lei(tag: str) -> str:
    """A fictitious LEI: REG1ZZ, 12 letters and digits from the tag, and the ISO 17442 check digits."""
    body = ("REG1ZZ" + "".join(ch for ch in tag.upper() if ch.isalnum()) + "0" * 12)[:18]
    return body + f"{98 - _mod97(body + '00'):02d}"


def demo_no(e: int) -> str:
    """A fictitious Norwegian organisation number (9 digits, mod 11)."""
    from .id_checks import no_orgnr_check_digit
    n = 0
    while no_orgnr_check_digit(f"1{e:03d}{n:04d}") is None:
        n += 1
    body = f"1{e:03d}{n:04d}"
    return body + str(no_orgnr_check_digit(body))


def demo_se(e: int) -> str:
    """A fictitious Swedish organisation number (10 digits, Luhn)."""
    from .id_checks import luhn_check_digit
    body = f"1000{e:02d}000"
    return body + str(luhn_check_digit(body))


# (entity, name, country, in SAP, in BC, LEI registration status or None (no LEI) or "absent" (well formed, not in the
#  file), Brønnøysund status or None (not in the file))
DEMO_CUSTOMERS = (
    (0, "Alpha Trading AB", "SE", True, True, "ISSUED", None),
    (1, "Bravo Systems AS", "NO", True, True, "LAPSED", "REGISTERED"),
    (2, "Charlie Trading AB", "SE", True, False, "ISSUED", None),
    (3, "Delta Systems AB", "SE", True, True, "absent", None),
    (4, "Echo Trading AS", "NO", True, True, None, "BANKRUPT"),
    (5, "Foxtrot Systems AS", "NO", True, True, None, None),
    (6, "Golf Trading GmbH", "DE", True, True, "ANNULLED", None),
    (7, "Hotel Systems AB", "SE", True, True, None, None),
)
DEMO_PARENTS = {"P": ("Papa Holding AB", "SE"), "U": ("Uniform Holding Ltd", "GB"), "X": ("Xray Group AS", "NO")}


def demo_tables() -> dict:
    """{schema: {table: (columns, types, rows)}} for multi_system_demo.sqlite: the two masters and the three register
    tables under `ref` with the registers' own column names."""
    lei = lambda e: demo_lei(f"C{e:02d}") if isinstance(e, int) else demo_lei(f"P{e}")
    org = lambda e, c: demo_se(e) if c == "SE" else demo_no(e) if c == "NO" else None
    kna1, cust, l1, en = [], [], [], []
    for i, (e, name, c, sap, bc, st, br) in enumerate(DEMO_CUSTOMERS):
        v = lei(e) if st else None
        o = org(e, c)
        if sap:
            kna1.append(("100", f"{30000 + e:010d}", name, c, o, v))
        if bc:
            spelled = None if v is None else (v.lower() if i % 2 else v[:4] + " " + v[4:])
            oo = None if o is None else (o[:3] + " " + o[3:6] + " " + o[6:] if c == "NO" else o[:6] + "-" + o[6:])
            cust.append((f"K{2000 + e}", name, oo, spelled))
        if st and st != "absent":
            l1.append((v, name.upper(), c, "ACTIVE", st))
        if br:
            en.append((o, name.upper(), "AS", "true" if br == "BANKRUPT" else "false", "false", "false"))
    for p, (name, c) in DEMO_PARENTS.items():
        l1.append((lei(p), name.upper(), c, "ACTIVE", "ISSUED"))
    rr = [  # child, parent, type, relationship status, record status
        (lei(0), lei("P"), "IS_DIRECTLY_CONSOLIDATED_BY", "ACTIVE", "PUBLISHED"),
        (lei(0), lei("U"), "IS_ULTIMATELY_CONSOLIDATED_BY", "ACTIVE", "PUBLISHED"),
        (lei("P"), lei("U"), "IS_DIRECTLY_CONSOLIDATED_BY", "ACTIVE", "PUBLISHED"),
        (lei(2), lei("U"), "IS_DIRECTLY_CONSOLIDATED_BY", "ACTIVE", "PUBLISHED"),
        (lei(2), lei("U"), "IS_ULTIMATELY_CONSOLIDATED_BY", "ACTIVE", "PUBLISHED"),
        (lei(1), lei("X"), "IS_ULTIMATELY_CONSOLIDATED_BY", "INACTIVE", "PUBLISHED"),   # ended: not in the tree
        (lei(6), lei("X"), "IS_ULTIMATELY_CONSOLIDATED_BY", "ACTIVE", "RETIRED"),       # retired record: not counted
    ]
    rr_rows = [(a, "LEI", b, "LEI", t, s, r) for a, b, t, s, r in rr]
    return {
        "sap": {"KNA1": (["MANDT", "KUNNR", "NAME1", "LAND1", "ORGNR", "LEI"], ["string"] * 6, kna1)},
        "bc": {"CUSTOMER": (["NO", "NAME", "REGISTRATION_NUMBER", "LEI"], ["string"] * 4, cust)},
        "ref": {
            "GLEIF_LEI": (["LEI", "Entity.LegalName", "Entity.LegalAddress.Country", "Entity.EntityStatus",
                           "Registration.RegistrationStatus"], ["string"] * 5, l1),
            "GLEIF_RR": (["Relationship.StartNode.NodeID", "Relationship.StartNode.NodeIDType",
                          "Relationship.EndNode.NodeID", "Relationship.EndNode.NodeIDType",
                          "Relationship.RelationshipType", "Relationship.RelationshipStatus",
                          "Registration.RegistrationStatus"], ["string"] * 7, rr_rows),
            "BRREG_ENHETER": (["organisasjonsnummer", "navn", "organisasjonsform.kode", "konkurs", "underAvvikling",
                               "underTvangsavviklingEllerTvangsopplosning"], ["string"] * 6, en),
        },
    }
