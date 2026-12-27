"""The SAP Data Dictionary as declared candidates: rules D1, D2, D3, D6 and D7 (2026-12-11, round SR2).

Layer 1 of "SAP business rules: where they live and what Krusgraph checks" (/docs/concepts/sap-business-rules), the
same idea as the CSN reader (csn.py) and the Dataverse `$metadata` reader (dataverse_meta.py): what the customer's own
system declares comes before the SAP pack and the name rules, marked as declared, and validate_plan counts it against
the rows like any other key and link. The difference is where the declaration comes from: not a file, but the
dictionary tables themselves when the customer has mirrored them into Fabric next to the business tables (`DD03L`,
`dd03l`, `sap_dd03l`). They are read through the same SQL connection as every other table, with the signed-in user's
own permissions, read-only; nothing connects to an SAP system.

What is read (only rows of the tables that have landed in the schema, only the active version, AS4LOCAL = 'A'):

- DD03L, the fields of each table: the key fields in their order (D1). Include rows (a field name that starts with a
  dot) are not fields and are skipped. Required: without DD03L nothing here applies and the plan is the one without it.
- DD08L with DD05S, the foreign keys: a field, its check table, and the field pairs (D2), with the declared
  cardinality (D3). Optional: without them no links are read, and the answer says so.
- DD02L, the tables the dictionary describes (active rows only). Optional.

The rules:

  D1  a table's key is the fields the dictionary marks as key fields, in the dictionary's order. A key field that has
      not landed leaves the key out (said, not guessed); a missing client column leaves the client out, with a note.
  D2  a field with a check table points at that table, on the field pairs the dictionary declares. A pair against a
      constant or another table, a check table that has not landed (D6), or pairs that are not the check table's whole
      key are listed and not applied. A blank value is no reference, as SAP writes "none" as a blank.
  D3  the declared cardinality is compared with the counted one: how many rows of the table point at each check table
      row (the most, and how many check table rows have none). The count decides; the declaration is shown next to it.
  D6  a check table the dictionary names that has not landed is a gap: listed with the number of links and of rows with
      a value in the field, for requirements_draft's "missing data".
  D7  the dictionary is compared with the SAP pack: keys and links the same in both, only in the dictionary, only in the
      pack, or different. Where they differ the dictionary's goes into the plan and both are shown.

How it reaches the plan (`plan`): the dictionary's keys and links go in as the caller's keys and confirmed links do,
then carry the rule RULE and the provenance PROVENANCE. Where the dictionary and the pack say the same, the pack's
entry stays as it was (rule "SAP pack", with its public source) and the report says both declare it. Keys and links
the caller gives still win. The dictionary tables themselves are not part of the plan: they describe the other tables
and nothing is built on them. A schema without DD03L gets exactly the plan it got before (infer.plan does not call
this module then).

Field names. The names read are in FIELDS. Those not found on SAP's public help pages on 11 December 2026 are in
STANDARD_DICTIONARY_NAMES: they match SAP's standard data dictionary (SAP ECC and SAP S/4HANA), confirmed from the
standard dictionary on 13 December 2026 and not checked in a system (sap_names.py holds the levels). NOT_CHECKED, the
names not checked against SAP documentation, is empty. The levels are on the docs page too. A name that does not match
the landed columns is reported as a column not found, and the rule that needs it reads nothing.

Tested on the synthetic SAP demo's business-rules extension (sap_demo36.rules_tables), not run on an SAP system or on
dictionary tables mirrored from one. Krusgraph is independent and not affiliated with SAP.

    present(schema)                          -> whether DD03L has landed in the schema
    plan(schema, rows, keys, confirmed, ...) -> (plan, report): infer.plan with the dictionary's keys and links first
    digest(plan)                             -> the report for a tool's answer (sap_pack_draft), bounded
"""
from __future__ import annotations

from . import sap_names as _names
from .dialects import of as dialect_of

RULE = "SAP DDIC"
PROVENANCE = "declared by the SAP Data Dictionary, not counted"
STATUS = ("declared by the SAP Data Dictionary, not verified against the rows: validate_plan counts the keys and links; "
          "the cardinality (D3) and the gaps (D6) are counted here")
ACTIVE = "A"                                   # AS4LOCAL of the active version
CLIENT_COLUMNS = ("MANDT", "RCLNT", "CLIENT")
NAME_RULES = ("R1", "R2", "R3", "R4")           # links by name alone, which add nothing between two dictionary tables
MAX_COUNTS = 20                                 # D3 and D6: at most this many counting queries in one plan

# The dictionary tables and the fields read from each (D-rules of round SR2).
FIELDS = {
    "DD02L": ("TABNAME", "AS4LOCAL"),
    "DD03L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "POSITION", "KEYFLAG"),
    "DD08L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "CHECKTABLE", "CARDLEFT", "CARD"),
    "DD05S": ("TABNAME", "FIELDNAME", "AS4LOCAL", "PRIMPOS", "FORTABLE", "FORKEY", "CHECKTABLE", "CHECKFIELD"),
}
REQUIRED = {"DD03L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "POSITION", "KEYFLAG")}
# The one place: field names read here that were not found on SAP's public help pages (help.sap.com) on 11 December
# 2026 and that match SAP's standard data dictionary (ECC and S/4HANA), not checked in a system (sap_names.py).
STANDARD_DICTIONARY_NAMES = {
    "DD03L": ("KEYFLAG",),
    "DD08L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "CHECKTABLE", "CARDLEFT", "CARD"),
    "DD05S": ("CHECKTABLE", "CHECKFIELD"),
}
NOT_CHECKED: dict[str, tuple[str, ...]] = {}      # names not checked against SAP documentation: none today
CARDINALITY = {                                 # the right side of [n,m]: rows of the table per check table row
    "1": "exactly one", "C": "at most one", "N": "at least one", "CN": "any number",
}


def _flat(names: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    return tuple(f"{t}.{f}" for t, fs in names.items() for f in fs)


def _name(name: str) -> str:
    from .sap_pack import table_name
    return table_name(name)


def dictionary_tables(schema) -> dict[str, str]:
    """{DD02L | DD03L | DD08L | DD05S: the schema's table}, for the dictionary tables that have landed."""
    out: dict[str, str] = {}
    for t in schema:
        n = _name(t.name)
        if n in FIELDS and n not in out:
            out[n] = t.name
    return out


def present(schema) -> bool:
    """Whether the dictionary's field table DD03L has landed: then plan() reads the dictionary."""
    return "DD03L" in dictionary_tables(schema)


TEXT_TABLES = ("DD04T", "DD07T", "DD07L")       # SR4: read by sap_terms.py; like the tables above, not business tables


def _business(schema, dd: dict[str, str]):
    from .schema import Schema
    drop = set(dd.values()) | {t.name for t in schema if _name(t.name) in TEXT_TABLES}
    return Schema(tables={n: t for n, t in schema.tables.items() if n not in drop}, schema=schema.schema, asked=schema.asked,
                  left_out=schema.left_out)


def _s(v) -> str:
    return "" if v is None else str(v).strip()


# --------------------------------------------------------------------------------------------------------------------
# reading


def _read(schema, dd: dict[str, str], name: str, rows, landed: set[str], report: dict) -> list[dict] | None:
    """The active rows of one dictionary table for the landed tables, as {FIELD: value}; None when it cannot be read
    (not landed, a column missing, or the query failed), with why in report["not_read"]."""
    if name not in dd:
        report["not_read"].append({"table": name, "why": f"{name} has not landed in the schema"})
        return None
    t = schema[dd[name]]
    cols = {c.upper(): c for c in t.column_names}
    missing = [f for f in FIELDS[name] if f not in cols]
    if missing:
        report["not_read"].append({"table": dd[name], "why": f"{dd[name]} lacks the column(s) {', '.join(missing)}"
                                   + _names.missing_note([f"{name}.{f}" for f in missing], _flat(STANDARD_DICTIONARY_NAMES),
                                                         _flat(NOT_CHECKED), "ddic")})
        return None
    d = dialect_of(rows)
    q = d.quote
    names = ", ".join("'" + x.replace("'", "''") + "'" for x in sorted(landed)) or "''"
    sql = (f"SELECT {', '.join(q(cols[f]) + ' AS ' + q(f) for f in FIELDS[name])} FROM {d.table(schema.schema, dd[name])} "
           f"WHERE UPPER({q(cols['TABNAME'])}) IN ({names})")
    try:
        got = [dict(r) for r in rows(sql)]
    except Exception as e:  # noqa: BLE001 - one dictionary table that cannot be read is said, not raised
        report["not_read"].append({"table": dd[name], "why": f"the query failed ({type(e).__name__})"})
        return None
    out, inactive = [], 0
    for r in got:
        r = {k.upper(): _s(v) for k, v in r.items()}
        if r.get("AS4LOCAL", "").upper() != ACTIVE:
            inactive += 1
            continue
        r["TABNAME"] = r["TABNAME"].upper()
        out.append(r)
    if inactive:
        report["ignored"].append({"table": dd[name], "rows": inactive, "why": "not the active version (AS4LOCAL is not 'A')"})
    report["read"][name] = len(out)
    return out


def _columns(table) -> dict[str, str]:
    from .sap_pack import _cols
    return _cols(table)


def _col(columns: dict[str, str], field: str) -> str | None:
    from .sap_pack import _norm
    return columns.get(_norm(field))


# --------------------------------------------------------------------------------------------------------------------
# candidates


def candidates(schema, rows) -> dict:
    """What the dictionary declares for the landed tables, in the shape the other declared readers give: keys (D1),
    links (D2) with their declared cardinality, what was not applied and why, the gaps (D6), the columns the dictionary
    and the landing disagree on, and what could not be read. Nothing is counted here and nothing is fed to the plan."""
    dd = dictionary_tables(schema)
    biz = _business(schema, dd)
    report: dict = {"rule": RULE, "provenance": PROVENANCE, "status": STATUS, "dictionary_tables": dict(sorted(dd.items())),
                    "read": {}, "not_read": [], "ignored": [], "keys": {}, "key_fields": {}, "key_not_applied": [],
                    "client_dropped": [], "links": [], "not_applied": [], "missing_check_tables": [],
                    "not_in_dictionary": [], "not_landed": [], "ambiguous": [], "described": [], "not_by_name": [],
                    "name_levels": _names.report(_flat(STANDARD_DICTIONARY_NAMES), _flat(NOT_CHECKED))}
    landed: dict[str, str] = {}
    for t in biz:
        n = _name(t.name)
        if n in landed:
            report["ambiguous"].append({"sap_name": n, "tables": sorted([landed[n], t.name]),
                                        "why": "two tables answer to one SAP name; neither is read from the dictionary"})
            continue
        landed[n] = t.name
    for a in report["ambiguous"]:
        landed.pop(a["sap_name"], None)
    dd03 = _read(schema, dd, "DD03L", rows, set(landed), report)
    if dd03 is None:
        return {**report, "schema": biz}
    if "DD02L" in dd:
        dd02 = _read(schema, dd, "DD02L", rows, set(landed), report)
        if dd02 is not None:
            report["described"] = sorted({landed[r["TABNAME"]] for r in dd02 if r["TABNAME"] in landed})
    fields: dict[str, list[dict]] = {}
    includes = 0
    for r in dd03:
        if r["FIELDNAME"].startswith("."):
            includes += 1
            continue
        fields.setdefault(r["TABNAME"], []).append(r)
    if includes:
        report["ignored"].append({"table": dd["DD03L"], "rows": includes, "why": "include or append rows (a field name that "
                                  "starts with a dot): not fields"})

    def position(r):
        try:
            return int(r["POSITION"])
        except ValueError:
            return 10 ** 6

    keys: dict[str, list[str]] = {}
    for n, rs in sorted(fields.items()):
        table = landed[n]
        cols = _columns(biz[table])
        rs = sorted(rs, key=position)
        key = [r["FIELDNAME"] for r in rs if r["KEYFLAG"].upper() == "X"]
        known = set()
        for r in rs:
            c = _col(cols, r["FIELDNAME"])
            if c is None:
                report["not_landed"].append({"table": table, "field": r["FIELDNAME"],
                                             "why": "the dictionary describes it; it is not a column of the landed table"})
            else:
                known.add(c)
        extra = [c for c in biz[table].column_names if c not in known]
        if extra:
            report["not_in_dictionary"].append({"table": table, "columns": extra,
                                                "why": "landed, but the dictionary does not describe them"})
        if not key:
            report["key_not_applied"].append({"table": table, "why": "the dictionary marks no key field"})
            continue
        mapped, missing = [], []
        for f in key:
            c = _col(cols, f)
            (mapped.append(c) if c else missing.append(f))
        if missing and all(f.upper() in CLIENT_COLUMNS for f in missing) and mapped:
            report["client_dropped"].append({"table": table, "field": missing[0],
                                             "why": "the dictionary's key starts with the client, which has not landed; the "
                                                    "key is read without it, so two clients' rows would collide"})
        elif missing:
            report["key_not_applied"].append({"table": table, "key": key,
                                              "why": f"key field(s) {', '.join(missing)} have not landed; the key is not guessed"})
            continue
        keys[table] = mapped
        report["key_fields"][table] = key
    report["keys"] = keys
    _links(schema, dd, biz, landed, keys, rows, report)
    return {**report, "schema": biz}


def _links(schema, dd, biz, landed: dict[str, str], keys: dict[str, list[str]], rows, report: dict) -> None:
    """D2 and D6 from DD08L and DD05S."""
    from .sap_pack import match as pack_match
    dd08 = _read(schema, dd, "DD08L", rows, set(landed), report) if "DD08L" in dd else None
    if dd08 is None:
        if "DD08L" not in dd:
            report["not_read"].append({"table": "DD08L", "why": "DD08L has not landed: no declared links are read (D2, D3, D6)"})
        return
    dd05 = _read(schema, dd, "DD05S", rows, set(landed), report) if "DD05S" in dd else None
    if dd05 is None:
        if "DD05S" not in dd:
            report["not_read"].append({"table": "DD05S", "why": "DD05S has not landed: the field pairs of the declared links are "
                                                                "unknown, so no link is applied (D2, D3)"})
    pairs: dict[tuple[str, str], list[dict]] = {}
    for r in dd05 or []:
        pairs.setdefault((r["TABNAME"], r["FIELDNAME"].upper()), []).append(r)
    m = pack_match(biz, "sap")
    pack_keys = dict(m.keys) if m else {}
    for r in dd08:
        src, field, chk = landed[r["TABNAME"]], r["FIELDNAME"], r["CHECKTABLE"].upper()
        where = f"{r['TABNAME']}.{field} -> {chk}"
        declared = {"table": r["TABNAME"], "field": field, "check_table": chk, "cardinality": f"{r['CARDLEFT']}:{r['CARD']}"}
        if not chk:
            report["not_applied"].append({"link": where, "why": "no check table"})
            continue
        if chk not in landed:
            report["missing_check_tables"].append({**declared, "source": src, "why": f"{chk} has not landed in the schema"})
            continue
        target = landed[chk]
        if dd05 is None:
            continue
        ps = sorted(pairs.get((r["TABNAME"], field.upper()), []), key=lambda x: x["PRIMPOS"])
        if not ps:
            report["not_applied"].append({"link": where, "why": "DD05S has no field pairs for it"})
            continue
        other = [p for p in ps if p["FORTABLE"].upper() != r["TABNAME"] or p["CHECKTABLE"].upper() != chk]
        if other:
            report["not_applied"].append({"link": where, "why": "a field pair against a constant or another table "
                                          f"({', '.join(p['FORTABLE'] + '.' + p['FORKEY'] for p in other)}): not read as a join"})
            continue
        scols, tcols = _columns(biz[src]), _columns(biz[target])
        sc = [_col(scols, p["FORKEY"]) for p in ps]
        tc = [_col(tcols, p["CHECKFIELD"]) for p in ps]
        if None in sc or None in tc:
            gone = [p["FORKEY"] for p, c in zip(ps, sc) if c is None] + [p["CHECKFIELD"] for p, c in zip(ps, tc) if c is None]
            report["not_applied"].append({"link": where, "why": f"field(s) {', '.join(gone)} have not landed"})
            continue
        tkey = keys.get(target) or pack_keys.get(target)
        if not tkey:
            report["not_applied"].append({"link": where, "why": f"{target} has no key from the dictionary or the SAP pack"})
            continue
        if sorted(c.lower() for c in tc) != sorted(c.lower() for c in tkey):
            report["not_applied"].append({"link": where, "target_key": tkey, "check_fields": [p["CHECKFIELD"] for p in ps],
                                          "why": f"the field pairs are not the whole key of {target}: listed, not applied"})
            continue
        order = {c.lower(): i for i, c in enumerate(tkey)}
        both = sorted(zip(sc, tc), key=lambda x: order[x[1].lower()])
        report["links"].append({"source": src, "source_cols": [a for a, _ in both], "target": target,
                                "target_cols": [b for _, b in both], "rule": RULE, "provenance": PROVENANCE,
                                "declared": declared, "card": r["CARD"].upper(), "card_left": r["CARDLEFT"].upper()})


# --------------------------------------------------------------------------------------------------------------------
# D7: the dictionary against the SAP pack


def compare(report: dict, m) -> dict:
    """D7: keys and links the same in the dictionary and the SAP pack, only in one of them, or different."""
    pk = dict(m.keys) if m else {}
    dk = report["keys"]
    same_k = sorted(t for t in dk if t in pk and [c.lower() for c in dk[t]] == [c.lower() for c in pk[t]])
    diff_k = [{"table": t, "dictionary": dk[t], "pack": pk[t]} for t in sorted(dk) if t in pk and t not in same_k]
    only_d = sorted(t for t in dk if t not in pk)
    only_p = sorted(t for t in pk if t not in dk and t in {x for x in report.get("described", [])} | set(dk))

    def lk(r):
        return (r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"])
    plinks = {lk(r): r for r in (m.relationships if m else [])}
    dlinks = {lk(r): r for r in report["links"]}
    tables = set(dk) | set(report.get("described", []))
    return {
        "keys": {"same": same_k, "different": diff_k, "dictionary_only": only_d, "pack_only": only_p},
        "links": {"same": [_fmt(dlinks[k]) for k in sorted(dlinks) if k in plinks],
                  "dictionary_only": [_fmt(dlinks[k]) for k in sorted(dlinks) if k not in plinks],
                  "pack_only": [_fmt(plinks[k]) for k in sorted(plinks) if k not in dlinks and (k[0] in tables or k[2] in tables)]},
        "note": "the customer's own dictionary goes before the pack where they differ; both are shown",
    }


def _fmt(r: dict) -> str:
    return f"{r['source']}.{'+'.join(r['source_cols'])} -> {r['target']}"


# --------------------------------------------------------------------------------------------------------------------
# D3 and D6: counted in the rows


def _value_sql(alias: str, cols: list[str], q) -> list[str]:
    out = [f"{alias}.{q(c)} IS NOT NULL" for c in cols]
    out += [f"COALESCE(LTRIM(RTRIM({alias}.{q(c)})), '') <> ''" for c in cols if c.upper() not in CLIENT_COLUMNS]
    return out


def count(schema_name: str, report: dict, rows, budget: list[int]) -> None:
    """D3 for each declared link (the most rows pointing at one check table row, the check table rows with none) and
    D6 for each check table that has not landed (the rows with a value in the field). At most MAX_COUNTS queries."""
    d = dialect_of(rows)
    q = d.quote
    for r in report["links"]:
        if budget[0] <= 0:
            r["cardinality"] = {"declared": f"{r['card_left']}:{r['card']}", "counted": None, "why": "not counted (query limit)"}
            continue
        budget[0] -= 1
        on = " AND ".join(f"c.{q(f'k{i}')} = t.{q(tc)}" for i, tc in enumerate(r["target_cols"]))
        inner = (f"SELECT {', '.join(q(sc) + ' AS ' + q(f'k{i}') for i, sc in enumerate(r['source_cols']))}, {d.count}(*) AS n "
                 f"FROM {d.table(schema_name, r['source'])} AS s WHERE {' AND '.join(_value_sql('s', r['source_cols'], q))} "
                 f"GROUP BY {', '.join('s.' + q(sc) for sc in r['source_cols'])}")
        sql = (f"SELECT {d.count}(*) AS targets, MAX(c.n) AS most, SUM(CASE WHEN c.n IS NULL THEN 1 ELSE 0 END) AS without "
               f"FROM {d.table(schema_name, r['target'])} AS t LEFT JOIN ({inner}) AS c ON {on}")
        try:
            got = dict(list(rows(sql))[0])
        except Exception as e:  # noqa: BLE001
            r["cardinality"] = {"declared": f"{r['card_left']}:{r['card']}", "counted": None, "why": f"the count failed ({type(e).__name__})"}
            continue
        got = {k.lower(): v for k, v in got.items()}
        most, without, targets = int(got.get("most") or 0), int(got.get("without") or 0), int(got.get("targets") or 0)
        r["cardinality"] = {"declared": f"{r['card_left']}:{r['card']}", **_card_verdict(r["card"], most, without, targets)}
    for g in report["missing_check_tables"]:
        if budget[0] <= 0:
            g["rows_with_value"] = None
            continue
        budget[0] -= 1
        col = None
        from .sap_pack import _cols, _norm
        try:
            col = _cols(report["schema"][g["source"]]).get(_norm(g["field"]))
        except KeyError:
            col = None
        if col is None:
            g["rows_with_value"] = None
            g["why"] += f"; {g['field']} has not landed either"
            continue
        sql = (f"SELECT {d.count}(*) AS n FROM {d.table(schema_name, g['source'])} AS s "
               f"WHERE {' AND '.join(_value_sql('s', [col], q))}")
        try:
            g["rows_with_value"] = int(dict(list(rows(sql))[0]).get("n") or 0)
        except Exception:  # noqa: BLE001
            g["rows_with_value"] = None


def _card_verdict(card: str, most: int, without: int, targets: int) -> dict:
    """The declared right side of [n,m] against the count: m = 1, C, N or CN rows per check table row."""
    counted = {"check_table_rows": targets, "most_per_check_row": most, "check_rows_without": without}
    meaning = CARDINALITY.get(card)
    if meaning is None:
        return {"counted": counted, "verdict": f"declared {card or 'nothing'}: not a cardinality this reads; the count is shown"}
    holds = {"1": most <= 1 and without == 0, "C": most <= 1, "N": without == 0, "CN": True}[card]
    said = (f"declared {meaning} per {('check table row')}; counted at most {most}, and {without} of {targets} check table "
            "row(s) with none")
    return {"counted": counted, "holds": holds, "verdict": ("holds: " if holds else "differs: ") + said}


# --------------------------------------------------------------------------------------------------------------------
# plan


def plan(schema, rows, keys=None, confirmed=None, **kwargs):
    """infer.plan with what the dictionary declares: (plan, report). The dictionary tables leave the plan; the business
    tables get the dictionary's keys and links first, where the SAP pack does not already say the same, then the pack and
    the name rules as before. Keys and confirmed links the caller gives win. plan.ddic is the report, with D3 and D6
    counted over `rows` and D7 against the pack."""
    from .infer import plan as _plan
    from .sap_pack import match as pack_match
    report = candidates(schema, rows)
    biz = report.pop("schema")
    m = pack_match(biz, "sap")
    pk = dict(m.keys) if m else {}
    given = {str(k).lower() for k in (keys or {})}
    mine = {t: cols for t, cols in report["keys"].items()
            if t.lower() not in given and [c.lower() for c in pk.get(t, [])] != [c.lower() for c in cols]}
    final_key = {**pk, **report["keys"], **{t: list(c) for t, c in (keys or {}).items()}}

    def lk(r):
        return (r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"])
    pack_links = {lk(r) for r in (m.relationships if m else [])}
    feed, dropped = [], []
    for r in report["links"]:
        tk = final_key.get(r["target"])
        if tk is None or sorted(c.lower() for c in tk) != sorted(c.lower() for c in r["target_cols"]):
            dropped.append({"link": _fmt(r), "why": f"{r['target']}'s key is not the dictionary's here (a key given by the caller wins)"})
            continue
        if lk(r) not in pack_links:
            feed.append(r)
    p = _plan(biz, keys={**mine, **(keys or {})},
              confirmed=[{"source": r["source"], "source_cols": r["source_cols"], "target": r["target"], "target_cols": r["target_cols"]}
                         for r in feed] + list(confirmed or []), declared=False, **kwargs)
    described = set(report["keys"])                # like the pack: names add no link between two tables the dictionary keys
    by_name = [r for r in p.relationships if r.rule in NAME_RULES and r.source in described and r.target in described]
    if by_name:
        p.relationships = [r for r in p.relationships if r not in by_name]
        report["not_by_name"] = [{"link": f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}", "rule": r.rule,
                                  "why": "both tables are described by the dictionary, which declares no such foreign key; a "
                                         "link by name alone is left out (give it as confirmed to keep it)"} for r in by_name]
    for t, cols in mine.items():
        if t in p.keys and p.keys[t][1] == "K1" and [c.lower() for c in p.keys[t][0]] == [c.lower() for c in cols]:
            p.keys[t] = (p.keys[t][0], RULE)
    ours = {lk(r): r for r in report["links"]}
    fed = {lk(r) for r in feed}
    for rel in list(p.relationships) + list(p.extended):
        r = ours.get(rel.key)
        if r is None:
            continue
        said = f"{r['declared']['table']}.{r['declared']['field']} -> {r['declared']['check_table']}, cardinality {r['declared']['cardinality']}"
        if rel.key in fed and rel.rule == "confirmed":
            rel.rule = RULE
            rel.note = f"{PROVENANCE}: {said}"
        elif rel.rule != RULE:
            rel.note = (rel.note + "; " if rel.note else "") + f"also declared by the SAP Data Dictionary ({said})"
    budget = [MAX_COUNTS]
    report["schema"] = biz
    count(biz.schema, report, rows, budget)
    report.pop("schema")
    report["compared_with_pack"] = compare(report, m)
    report["not_applied"] += dropped
    report["applied"] = {"keys": sorted(t for t, (cols, rule) in p.keys.items() if rule == RULE),
                         "links": [_fmt(r) for r in feed if any(x.key == lk(r) and x.rule == RULE for x in p.relationships)]}
    p.ddic = report
    return p, report


def digest(p, limit: int = 40) -> dict | None:
    """For a tool's answer: what the dictionary declared, what went into the plan, the counts (D3, D6), the comparison
    with the pack (D7), and what could not be read. None when the plan did not read a dictionary."""
    d = getattr(p, "ddic", None)
    if not d:
        return None
    out = {"rule": RULE, "provenance": PROVENANCE, "status": d["status"], "dictionary_tables": d["dictionary_tables"],
           "keys": [{"table": t, "columns": c, "fields": d["key_fields"].get(t, c),
                     "in_plan": "yes, rule SAP DDIC" if t in d["applied"]["keys"] else "the same as the SAP pack's"
                     if t in d["compared_with_pack"]["keys"]["same"] else "no (a key given by the caller wins)"}
                    for t, c in list(d["keys"].items())[:limit]],
           "links": [{"source": r["source"], "source_cols": r["source_cols"], "target": r["target"], "target_cols": r["target_cols"],
                      "declared": r["declared"], **({"cardinality": r["cardinality"]} if "cardinality" in r else {})}
                     for r in d["links"][:limit]],
           "missing_check_tables": d["missing_check_tables"][:limit],
           "not_applied": d["not_applied"][:limit], "key_not_applied": d["key_not_applied"][:limit],
           "client_dropped": d["client_dropped"], "not_in_dictionary": d["not_in_dictionary"][:limit],
           "not_landed": d["not_landed"][:limit], "not_by_name": d.get("not_by_name", [])[:limit],
           "compared_with_pack": d["compared_with_pack"],
           "not_read": d["not_read"], "ignored": d["ignored"], "name_levels": d["name_levels"]}
    if len(d["keys"]) > limit or len(d["links"]) > limit:
        out["cut"] = f"the first {limit} keys and links are shown; plan.ddic holds all"
    return out
