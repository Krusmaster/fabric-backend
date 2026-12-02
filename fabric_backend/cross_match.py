"""MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC; backlog B-30): the same customer across several systems, found
by rules and counted on the rows, for a plan over several schemas of one lakehouse (`d365+sfdc+m3+ebs`).

combine.py (SM7, ON1, ON2) matches the party tables of two sources that a knowledge pack knows. This module does the
same for any number of schemas, with the customer masters of systems that have no pack yet (Infor M3, Oracle
E-Business Suite), and keeps every count the person needs to decide: overlap in both directions, rows found on one side
only, and how the rows pair (one-to-one, many-to-one, one-to-many, many-to-many). No AI and no fuzzy matching: every
candidate names its rule, every rule is a fixed normalisation followed by equality, and nothing is joined until the
person accepts it.

**Which tables.** One customer master per schema, recognised by its table and key column names (MASTERS, from each
system's public documentation; docs/MULTI-SYSTEM-DEMO.md lists where each was checked): Dataverse `account`,
Salesforce `Account`, Infor M3 `OCUSMA`, Oracle E-Business Suite `HZ_CUST_ACCOUNTS` (with its party, `HZ_PARTIES`, read
through `PARTY_ID` for the party's name, tax reference and web site), SAP `KNA1`, Business Central `Customer`. A schema
without one takes no part.

**The rules** (COMBINE-SOURCES.md section 2; the X-rules of MULTI-SOURCE.md applied to the rows: a name or identifier
candidate that only counts once its values are found on the other side):

| Rule | Class | Candidate | Compared after |
|---|---|---|---|
| M0 declared | key | a column of one master that names another system and an identifier word (`M3_Customer_No__c`), or holds the other master's number column name in a longer name (`SAP_KUNNR`) -> the other's customer number | S1: trimmed, upper case, leading zeros removed |
| M1 same identifier | key | a column on each side named as the same official identifier: VAT id (`new_vatnumber`, `VAT_Number__c`, `VRNO`, `TAX_REFERENCE`), organisation number, DUNS, GLN | ID: trimmed, upper case, spaces, dashes, dots and slashes removed, a leading two-letter country prefix removed |
| M2 key-shaped | key | a column of one master whose name has an identifier word (`accountnumber`, `AccountNumber`) -> the other's customer number | S1 |
| M5 same name | review | the masters' name columns | NAME: lower case, punctuation removed, the legal form (AB, Ltd, Limited, Oy, AS, GmbH, ...) removed, spaces removed |
| M6 same domain | review | the masters' web site or e-mail columns | DOMAIN: lower case, the part after `@`, `http://`, `https://` and `www.` removed, the path cut |

**The counts.** One statement per candidate on the one connection (every schema is in it), counts only: the rows on
each side, how many hold a value, how many find the other side (each direction: the overlap), the pairs found and how
they pair. At most MAX_COUNTED candidates are counted per call (the rest are named "not counted").

**What is offered.** A key-class candidate is offered for Accept only when its overlap holds: at least HOLDS (95 %) of
the filled values are found (M0 and M2: the referencing side's; M1, which is symmetric: either side's) and at least one
pair would join. Below that it is a finding, shown with its counts, never a link. M5 and M6 are never offered for
Accept: they go to the person for review, with their counts.

**What Accept joins.** M0 and M2: every row that finds exactly one row on the other side (one-to-one, and many-to-one:
two CRM accounts that carry one ERP customer's number become that one customer). M1: one-to-one pairs only, since a
VAT id can be shared by two legal units. A row that finds more than one row on the other side is never joined (a
many-to-many or one-to-many warning, counted).

**The shared entity** ("Customer across d365, sfdc, m3, ebs") exists only once the person has accepted a link; its
gold (`gold_sql`) is built from the accepted links only: `gold.xref_customer` (one row per source row of each system
taking part, its `source_system`, and the conformed `customer_key`: rows joined by accepted links, transitively, share
one key), `gold.dim_customer` (one row per conformed customer, with `source_system`, the system its name comes from,
and one row count per system), and each system's order headers re-keyed to `customer_key`. No row value in any answer:
the SQL is for the notebook, the answers carry counts.
"""
from __future__ import annotations

from .combine import CODE_WORDS, ID_WORDS, _joined, _rule_words, _system_column, _words
from .dialects import DATABRICKS, TSQL, Dialect
from .schema import Schema

PREFIX = "match:"
HOLDS = 0.95
MAX_COUNTED = 30
ITERATIONS = 8                      # label propagation steps in the gold; the notebook checks one more changes nothing
KEY_RULES, REVIEW_RULES = ("M0", "M1", "M2"), ("M5", "M6")
ORDER = ("M0", "M1", "M2", "M5", "M6")
RULE_NAMES = {"M0": "declared", "M1": "same identifier", "M2": "key-shaped", "M5": "same name", "M6": "same domain"}
NORMS = {"M0": "S1", "M2": "S1", "M1": "ID", "M5": "NAME", "M6": "DOMAIN"}
NORM_WORDS = {"S1": "trimmed, upper case, leading zeros removed",
              "ID": "trimmed, upper case, spaces, dashes, dots and slashes removed, a two-letter country prefix removed",
              "NAME": "lower case, punctuation and the legal form (AB, Ltd, Limited, Oy, AS, GmbH, ...) removed",
              "DOMAIN": "lower case, the domain of an e-mail address or web site (no http://, https://, www. or path)"}
LEGAL_FORMS = ("ab", "publ", "ltd", "limited", "plc", "oy", "oyj", "as", "asa", "aps", "gmbh", "ag", "inc", "llc", "bv",
               "nv", "sa", "sarl", "srl", "spa", "co", "corp")
WORDING = ("If a link is in the rows, by a shared key or identifier, the check finds it and counts it; weaker matches "
           "go to you for review.")

# The customer masters by system: table, key, customer number, name, web/e-mail columns, a parent read through a link,
# and the order headers that point at the master (re-keyed in the gold). Names case-insensitive; a table is taken only
# when its key and number columns are all there (Dataverse `account` and Salesforce `Account` differ by them).
MASTERS = (
    {"system": "Dynamics 365 (Dataverse)", "words": ("d365", "dynamics", "dataverse"), "table": "account",
     "key": ("accountid",), "number": "accountnumber", "name": "name", "domain": ("websiteurl", "emailaddress1"),
     "facts": (("salesorder", ("customerid",)),)},
    {"system": "Salesforce", "words": ("sfdc", "salesforce"), "table": "Account", "key": ("Id",), "number": "AccountNumber",
     "name": "Name", "domain": ("Website",), "facts": (("Opportunity", ("AccountId",)),)},
    {"system": "Infor M3", "words": ("m3",), "table": "OCUSMA", "key": ("CONO", "CUNO"), "number": "CUNO", "name": "CUNM",
     "domain": (), "facts": (("OOHEAD", ("CONO", "CUNO")),)},
    {"system": "Oracle E-Business Suite", "words": ("ebs", "oracle"), "table": "HZ_CUST_ACCOUNTS",
     "key": ("CUST_ACCOUNT_ID",), "number": "ACCOUNT_NUMBER", "name": "HZ_PARTIES.PARTY_NAME",
     "parent": {"table": "HZ_PARTIES", "on": (("PARTY_ID", "PARTY_ID"),)}, "domain": ("HZ_PARTIES.URL",),
     "facts": (("OE_ORDER_HEADERS_ALL", ("SOLD_TO_ORG_ID",)),)},
    {"system": "SAP", "words": ("sap",), "table": "KNA1", "key": ("MANDT", "KUNNR"), "number": "KUNNR", "name": "NAME1",
     "domain": (), "facts": (("VBAK", ("MANDT", "KUNNR")),)},
    {"system": "Business Central", "words": ("bc", "businesscentral"), "table": "Customer", "key": ("No",), "number": "No",
     "name": "Name", "domain": ("E_Mail", "Home_Page"), "facts": ()},
)
IDENTIFIERS = {                     # combine.IDENTIFIERS plus the systems' own names for the VAT id (joined words)
    "vat id": ("vat", "vatid", "vatno", "vatnumber", "stceg", "ustid", "vatregistrationnumber", "taxid", "vrno",
               "taxreference"),
    "organisation number": ("orgnr", "orgno", "orgnumber", "organisationnumber", "organizationnumber", "regno",
                            "registrationnumber", "companynumber", "corporateid"),
    "DUNS number": ("duns", "dunsno", "dunsnumber"),
    "GLN": ("gln", "globallocationnumber"),
}


def identifier_of(column: str) -> str | None:
    """M1: which official identifier a column is named as (`new_vatnumber`, `VAT_Number__c`, `VRNO`), or None."""
    j = _joined(column)
    for kind, names in IDENTIFIERS.items():
        if j in names or any(j.endswith(n) and len(n) >= 4 for n in names):
            return kind
    return None


# ------------------------------------------------------------------------------------------------ the sides
def _schema_of(key: str) -> str:
    return key.split(".", 1)[0] if "." in key else ""


def _cols(t) -> dict[str, str]:
    return {c.name.lower(): c.name for c in t.columns}


def sides(s: Schema) -> dict[str, dict]:
    """{schema: side} for each schema of a combined plan with a customer master (MASTERS), in the plan's order."""
    by_schema: dict[str, dict[str, object]] = {}
    for t in s:
        part = _schema_of(t.name)
        if part:
            by_schema.setdefault(part, {})[t.name.split(".", 1)[1].lower()] = t
    out: dict[str, dict] = {}
    for part, tables in by_schema.items():
        for m in MASTERS:
            t = tables.get(m["table"].lower())
            if t is None:
                continue
            cols = _cols(t)
            if not all(k.lower() in cols for k in (*m["key"], m["number"])):
                continue
            parent = None
            if m.get("parent"):
                pt = tables.get(m["parent"]["table"].lower())
                if pt is not None and all(a.lower() in cols and b.lower() in _cols(pt) for a, b in m["parent"]["on"]):
                    parent = {"table": pt.name, "on": [(cols[a.lower()], _cols(pt)[b.lower()]) for a, b in m["parent"]["on"]],
                              "columns": [c.name for c in pt.columns]}

            def ref(name: str, parent=parent, cols=cols, t=t):
                if "." in name:
                    if parent is None:
                        return None
                    c = {x.lower(): x for x in parent["columns"]}.get(name.split(".", 1)[1].lower())
                    return ("u", c, parent["table"]) if c else None
                c = cols.get(name.lower())
                return ("t", c, t.name) if c else None
            idents = [("t", c.name, t.name, k) for c in t.columns if (k := identifier_of(c.name))]
            if parent:
                idents += [("u", c, parent["table"], k) for c in parent["columns"] if (k := identifier_of(c))]
            facts = []
            for ft, fc in m["facts"]:
                f = tables.get(ft.lower())
                if f is not None and all(x.lower() in _cols(f) for x in fc):
                    facts.append({"table": f.name, "cols": [_cols(f)[x.lower()] for x in fc]})
            out[part] = {"schema": part, "system": m["system"], "table": t.name, "key": [cols[k.lower()] for k in m["key"]],
                         "number": cols[m["number"].lower()], "name": ref(m["name"]), "parent": parent,
                         "domain": [r for d in m["domain"] if (r := ref(d))], "identifiers": idents, "facts": facts,
                         "words": sorted({w for w in (_words(part) + list(m["words"])) if len(w) >= 2}),
                         "columns": [c.name for c in t.columns], "types": {c.name: c.data_type for c in t.columns}}
            break
    from .multi_schema import parts
    rank = {x.lower(): i for i, x in enumerate(parts(s.schema))}
    return dict(sorted(out.items(), key=lambda kv: (rank.get(kv[0].lower(), len(rank)), list(out).index(kv[0]))))


# ------------------------------------------------------------------------------------------------ the candidates
def _ref(side: dict, alias: str, col: str, table: str) -> dict:
    return {"schema": side["schema"], "system": side["system"], "master": side["table"], "table": table, "alias": alias,
            "column": col}


def _cand(rule: str, a: dict, ra: tuple, b: dict, rb: tuple, why: str, **extra) -> dict:
    sep = ">" if rule in KEY_RULES else "~"
    fa, fb = _ref(a, *ra), _ref(b, *rb)
    return {"id": f"{PREFIX}{fa['table']}.{fa['column']}{sep}{fb['table']}.{fb['column']}", "rule": rule,
            "rule_name": RULE_NAMES[rule], "class": "key" if rule in KEY_RULES else "review", "norm": NORMS[rule],
            "why": why, "from": fa, "to": fb, **extra}


def _text_type(t: str) -> bool:
    return any(k in str(t).lower() for k in ("char", "string", "text"))


def candidates(s: Schema, side_map: dict[str, dict] | None = None) -> list[dict]:
    """Every candidate between the schemas' customer masters, by M0, M1, M2, M5 and M6 (names only; nothing counted),
    in rule order. Each names its rule, the column on each side and why."""
    sd = side_map if side_map is not None else sides(s)
    names = list(sd)
    out: list[dict] = []
    every_word = {w for v in sd.values() for w in v["words"]}
    for i, a in enumerate(names):
        for j, b in enumerate(names):
            if a == b:
                continue
            pa, pb = sd[a], sd[b]
            own = {c.lower() for c in pa["key"]} | {x.lower() for x, _ in (pa["parent"] or {}).get("on", [])}
            own |= {c.lower() for al, c, *_ in pa["identifiers"] if al == "t"}
            bw = set(pb["words"])
            for c in pa["columns"]:
                if c.lower() in own or _system_column(c):
                    continue
                w = _rule_words(c, every_word)
                nb = _joined(pb["number"])
                contains = len(nb) >= 4 and nb in _joined(c) and _joined(c) != nb
                if (w & bw and w & ID_WORDS) or contains:
                    out.append(_cand("M0", pa, ("t", c, pa["table"]), pb, ("t", pb["number"], pb["table"]),
                                     f"{c} names {pb['system']} and an identifier"))
                elif w & ID_WORDS and not w & CODE_WORDS and not (w & (every_word - bw)) and (
                        _text_type(pa["types"].get(c)) or _text_type(pb["types"].get(pb["number"]))
                        or pa["types"].get(c) == pb["types"].get(pb["number"])):
                    out.append(_cand("M2", pa, ("t", c, pa["table"]), pb, ("t", pb["number"], pb["table"]),
                                     f"{c} is key-shaped; compared with {pb['system']}'s customer number"))
            if i < j:
                for al, c, tbl, kind in pa["identifiers"]:
                    other = next(((bl, x, tb) for bl, x, tb, k in pb["identifiers"] if k == kind), None)
                    if other:
                        out.append(_cand("M1", pa, (al, c, tbl), pb, other, f"both are a {kind}", identifier=kind))
                        break
                if pa["name"] and pb["name"]:
                    out.append(_cand("M5", pa, pa["name"], pb, pb["name"], "both are the customer's name"))
                if pa["domain"] and pb["domain"]:
                    out.append(_cand("M6", pa, pa["domain"][0], pb, pb["domain"][0], "both are a web site or e-mail address"))
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: (ORDER.index(x["rule"]), names.index(x["from"]["schema"]), names.index(x["to"]["schema"]), x["id"])):
        if x["id"] not in seen:
            seen.add(x["id"])
            uniq.append(x)
    return uniq


# ------------------------------------------------------------------------------------------------ the normalisations
def _text(expr: str, d: Dialect) -> str:
    return f"CAST({expr} AS STRING)" if d.name == "databricks" else f"CAST({expr} AS NVARCHAR(4000))"


def _pos(needle: str, expr: str, d: Dialect) -> str:
    return f"INSTR({expr}, '{needle}')" if d.name == "databricks" else f"CHARINDEX('{needle}', {expr})"


def steps(norm: str, d: Dialect = TSQL) -> list:
    """The normalisation as steps, each a function of the value's expression; every step is one subquery layer."""
    from .combine import normal
    from .propose import normal_forms
    if norm == "S1":
        return [lambda x: normal_forms(x, d)["zeros_stripped"]]
    if norm == "ID":
        return [lambda x: normal(x, "M1", d)]
    low = lambda x: f"LOWER(LTRIM(RTRIM({_text(x, d)})))"
    if norm == "NAME":
        def punct(x):
            for ch in (".", ",", "&", "(", ")", "''"):
                x = f"REPLACE({x}, '{ch}', ' ')"
            return f"CONCAT(' ', REPLACE(REPLACE({x}, '-', ' '), '/', ' '), ' ')"

        def forms(x):
            for f in LEGAL_FORMS:
                x = f"REPLACE({x}, ' {f} ', ' ')"
            return f"REPLACE({x}, ' ', '')"
        return [low, punct, forms]
    if norm == "DOMAIN":
        at = lambda x: f"CASE WHEN {_pos('@', x, d)} > 0 THEN SUBSTRING({x}, {_pos('@', x, d)} + 1, 4000) ELSE {x} END"
        scheme = lambda x: f"REPLACE(REPLACE({x}, 'https://', ''), 'http://', '')"
        www = lambda x: f"CASE WHEN SUBSTRING({x}, 1, 4) = 'www.' THEN SUBSTRING({x}, 5, 4000) ELSE {x} END"
        path = lambda x: f"CASE WHEN {_pos('/', x, d)} > 0 THEN SUBSTRING({x}, 1, {_pos('/', x, d)} - 1) ELSE {x} END"
        return [low, at, scheme, www, path]
    raise ValueError(norm)


def side_sql(side: dict, ref: dict, norm: str, d: Dialect = TSQL) -> str:
    """SELECT k0.., v FROM the master (and its parent), v the column normalised; one subquery layer per step."""
    q = d.quote
    keys = ", ".join(f"t.{q(k)} AS k{i}" for i, k in enumerate(side["key"]))
    frm = f"{d.table('+', side['table'])} AS t"
    if side.get("parent") and ref["alias"] == "u":
        p = side["parent"]
        frm += f" LEFT JOIN {d.table('+', p['table'])} AS u ON " + " AND ".join(f"u.{q(b)} = t.{q(a)}" for a, b in p["on"])
    sql = f"SELECT {keys}, {ref['alias']}.{q(ref['column'])} AS v FROM {frm}"
    ks = ", ".join(f"x.k{i}" for i in range(len(side["key"])))
    for n, f in enumerate(steps(norm, d)):
        sql = f"SELECT {ks}, {f('x.v')} AS v FROM ({sql}) AS x"
    return sql


def _key_cols(prefix: str, n: int) -> list[str]:
    return [f"{prefix}{i}" for i in range(n)]


def _ctes(c: dict, sd: dict[str, dict], d: Dialect, tag: str = "") -> str:
    """The three CTEs of a candidate (a, b: the sides normalised; p: the pairs with how many each row is in), named with
    `tag` so several candidates fit in one WITH."""
    a, b = sd[c["from"]["schema"]], sd[c["to"]["schema"]]
    ka, kb = _key_cols("a", len(a["key"])), _key_cols("b", len(b["key"]))
    n = d.count
    sel = ", ".join([f"a{tag}.k{i} AS {x}" for i, x in enumerate(ka)] + [f"b{tag}.k{i} AS {x}" for i, x in enumerate(kb)])
    return (f"a{tag} AS ({side_sql(a, c['from'], c['norm'], d)}),\n"
            f"b{tag} AS ({side_sql(b, c['to'], c['norm'], d)}),\n"
            f"p{tag} AS (SELECT {sel}, {n}(*) OVER (PARTITION BY {', '.join(f'a{tag}.k{i}' for i in range(len(ka)))}) AS na, "
            f"{n}(*) OVER (PARTITION BY {', '.join(f'b{tag}.k{i}' for i in range(len(kb)))}) AS nb "
            f"FROM a{tag} JOIN b{tag} ON a{tag}.v = b{tag}.v WHERE a{tag}.v IS NOT NULL AND a{tag}.v <> '')")


def _with(c: dict, sd: dict[str, dict], d: Dialect) -> str:
    return "WITH " + _ctes(c, sd, d) + "\n"


def count_sql(c: dict, sd: dict[str, dict], d: Dialect = TSQL) -> str:
    """The one statement that counts a candidate: rows, filled, found and the pairing, on each side."""
    a, b = sd[c["from"]["schema"]], sd[c["to"]["schema"]]
    ka, kb = ", ".join(_key_cols("a", len(a["key"]))), ", ".join(_key_cols("b", len(b["key"])))
    n = d.count
    filled = "v IS NOT NULL AND v <> ''"
    return (_with(c, sd, d) +
            f"SELECT (SELECT {n}(*) FROM a) AS a_rows, (SELECT {n}(*) FROM a WHERE {filled}) AS a_filled, "
            f"(SELECT {n}(*) FROM b) AS b_rows, (SELECT {n}(*) FROM b WHERE {filled}) AS b_filled, "
            f"(SELECT {n}(*) FROM (SELECT DISTINCT {ka} FROM p) AS x) AS a_found, "
            f"(SELECT {n}(*) FROM (SELECT DISTINCT {kb} FROM p) AS x) AS b_found, "
            f"(SELECT {n}(*) FROM p) AS pairs, "
            f"(SELECT {n}(*) FROM p WHERE na = 1 AND nb = 1) AS one_to_one, "
            f"(SELECT {n}(*) FROM p WHERE na = 1 AND nb > 1) AS many_to_one, "
            f"(SELECT {n}(*) FROM p WHERE na > 1 AND nb = 1) AS one_to_many, "
            f"(SELECT {n}(*) FROM p WHERE na > 1 AND nb > 1) AS many_to_many, "
            f"(SELECT {n}(*) FROM (SELECT DISTINCT {ka} FROM p WHERE na > 1) AS x) AS a_multi, "
            f"(SELECT {n}(*) FROM (SELECT DISTINCT {kb} FROM p WHERE nb > 1) AS x) AS b_multi")


def joins(c: dict) -> str:
    """The SQL condition on p (the pairs) for what Accept joins: M0/M2 a row that finds exactly one row; M1 one-to-one."""
    return "na = 1" if c["rule"] in ("M0", "M2") else "na = 1 AND nb = 1"


def pairs_sql(c: dict, sd: dict[str, dict], d: Dialect = TSQL, joined_only: bool = False) -> str:
    """The pairs a candidate finds (both sides' key columns, na, nb). Never in an answer: the gold reads it, and the
    tests compare it with the ground truth."""
    return _with(c, sd, d) + "SELECT * FROM p" + (f" WHERE {joins(c)}" if joined_only else "")


# ------------------------------------------------------------------------------------------------ counting
def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def judge(c: dict, k: dict) -> dict:
    """The counts read: overlap each way, what Accept would join, the offer (accept | finding | review) and warnings."""
    share_ab = k["a_found"] / k["a_filled"] if k["a_filled"] else 0.0
    share_ba = k["b_found"] / k["b_filled"] if k["b_filled"] else 0.0
    joined = k["one_to_one"] + (k["many_to_one"] if c["rule"] in ("M0", "M2") else 0)
    share = share_ab if c["rule"] in ("M0", "M2") else max(share_ab, share_ba)
    if c["class"] == "review":
        offer = "review"
    elif k["a_found"] and share >= HOLDS and joined:
        offer = "accept"
    else:
        offer = "finding"
    warn = []
    if k["many_to_many"]:
        warn.append(f"{k['many_to_many']} {_pl('pair', k['many_to_many'])} {_v('is', k['many_to_many'])} many-to-many: never joined")
    if k["a_multi"]:
        warn.append(f"{k['a_multi']} {c['from']['table']} {_pl('row', k['a_multi'])} {_v('finds', k['a_multi'])} more than one "
                    f"{c['to']['table']} row: never joined")
    if k["many_to_one"]:
        if c["rule"] in ("M0", "M2"):
            warn.append(f"{k['b_multi']} {c['to']['table']} {_pl('row', k['b_multi'])} {_v('is', k['b_multi'])} carried by more than one "
                        f"{c['from']['table']} row: on Accept they become one customer")
        else:
            warn.append(f"{k['b_multi']} {c['to']['table']} {_pl('row', k['b_multi'])} {_v('shares', k['b_multi'])} an identifier with more "
                        f"than one {c['from']['table']} row: never joined")
    return {**k, "share_ab": round(share_ab, 4), "share_ba": round(share_ba, 4), "share": round(share, 4),
            "joined": joined if offer == "accept" else 0, "would_join": joined, "only_a": k["a_rows"] - k["a_found"],
            "only_b": k["b_rows"] - k["b_found"], "offer": offer, "warnings": warn}


FIELDS = ("a_rows", "a_filled", "b_rows", "b_filled", "a_found", "b_found", "pairs", "one_to_one", "many_to_one",
          "one_to_many", "many_to_many", "a_multi", "b_multi")


def count(s: Schema, execute, d: Dialect = TSQL, limit: int = MAX_COUNTED) -> dict:
    """{sides, candidates (each with counts and its offer, or not_counted with the reason), queries}. Never raises: a
    statement that fails leaves its candidate not counted, said."""
    sd = sides(s)
    cands = candidates(s, sd)
    out, queries = [], 0
    for i, c in enumerate(cands):
        if i >= limit:
            out.append({**c, "not_counted": f"more than {limit} candidates: not counted in this check"})
            continue
        try:
            row = next(iter(execute(count_sql(c, sd, d))))
            queries += 1
        except Exception as e:
            out.append({**c, "not_counted": (str(e) or type(e).__name__).splitlines()[0][:160]})
            continue
        k = {f: _int(row.get(f)) for f in FIELDS}
        out.append({**c, "counts": judge(c, k)})
    out = _one_way(out)
    return {"sides": {k: _public_side(v) for k, v in sd.items()}, "candidates": out, "queries": queries,
            "wording": WORDING}


def _one_way(out: list[dict]) -> list[dict]:
    """Two M0/M2 candidates over the same two columns, one each way (`sfdc.AccountNumber` -> `ebs.ACCOUNT_NUMBER` and
    back): the one whose referencing values are found more is kept; the other is dropped, never offered twice."""
    def cols(c):
        return frozenset({(c["from"]["table"], c["from"]["column"]), (c["to"]["table"], c["to"]["column"])})
    best: dict = {}
    for c in out:
        if c["rule"] in ("M0", "M2") and c.get("counts"):
            k = cols(c)
            if k not in best or c["counts"]["share"] > best[k]["counts"]["share"]:
                best[k] = c
    return [c for c in out if not (c["rule"] in ("M0", "M2") and c.get("counts")) or best[cols(c)] is c]


def _public_side(v: dict) -> dict:
    return {k: v[k] for k in ("schema", "system", "table", "key", "number", "parent", "facts")}


# ------------------------------------------------------------------------------------------------ the words
def _pl(noun: str, n: int) -> str:
    return noun if n == 1 else noun + "s"


def _v(verb: str, n: int) -> str:
    """'finds'/'find', 'is'/'are', 'shares'/'share' by n."""
    if n == 1:
        return verb
    return "are" if verb == "is" else verb[:-1]


def _sys(r: dict) -> str:
    return r["schema"]


def line(c: dict) -> str:
    """The card's line, at most 25 words: '41 sfdc accounts, 33 ebs. 25 of 26 filled match on AccountNumber (96 %). 0
    pairs many-to-many.'"""
    k = c["counts"]
    fr, to = c["from"], c["to"]
    pct = round(100 * k["share"])
    head = (f"{k['a_found']} of {k['a_filled']} {_sys(fr)} values found in {_sys(to)} on {fr['column']}"
            if c["rule"] != "M1" or k["share_ab"] >= k["share_ba"] else
            f"{k['b_found']} of {k['b_filled']} {_sys(to)} values found in {_sys(fr)} on {to['column']}")
    tail = {"accept": "Accept is offered.", "finding": "Below 95 %: a finding, not a link.",
            "review": "For your review; never joined by itself."}[k["offer"]]
    return f"{c['rule']} {c['rule_name']}: {head} ({pct} %). {tail}"


def evidence(c: dict) -> list[str]:
    """The counted evidence under a card: what was compared and how, both directions, and the warnings."""
    k = c["counts"]
    fr, to = c["from"], c["to"]
    out = [f"{c['rule']} ({c['rule_name']}): {c['why']}. {fr['table']}.{fr['column']} = {to['table']}.{to['column']}, "
           f"compared {NORM_WORDS[c['norm']]}.",
           f"{fr['table']}: {k['a_rows']} rows, {k['a_filled']} with a value, {k['a_found']} found "
           f"({round(100 * k['share_ab'])} %); {k['only_a']} only in {_sys(fr)}.",
           f"{to['table']}: {k['b_rows']} rows, {k['b_filled']} with a value, {k['b_found']} found "
           f"({round(100 * k['share_ba'])} %); {k['only_b']} only in {_sys(to)}.",
           f"{k['pairs']} {_pl('pair', k['pairs'])}: {k['one_to_one']} one-to-one, {k['many_to_one']} many-to-one, "
           f"{k['one_to_many']} one-to-many, {k['many_to_many']} many-to-many."]
    out += k["warnings"]
    if k["offer"] == "accept":
        out.append(f"Accept joins {k['joined']} {_pl('pair', k['joined'])}; nothing is joined until you accept.")
    elif k["offer"] == "finding":
        out.append("Not offered: fewer than 95 % of the filled values are found. Shown so you can see it; never a link.")
    else:
        out.append("Names and domains are not identifiers: two companies can share them. Look at them; they are never "
                   "joined by a rule.")
    return out


def card(c: dict) -> dict:
    """What the editor shows of one candidate (counts only, never a row value)."""
    base = {"id": c["id"], "rule": c["rule"], "rule_name": c["rule_name"], "class": c["class"], "norm": c["norm"],
            "from": dict(c["from"]), "to": dict(c["to"]), "why": c["why"],
            **({"identifier": c["identifier"]} if c.get("identifier") else {})}
    if c.get("not_counted"):
        return {**base, "offer": "not_counted", "not_counted": c["not_counted"], "line": f"{c['rule']}: not counted."}
    return {**base, "offer": c["counts"]["offer"], "counts": {k: v for k, v in c["counts"].items() if k != "warnings"},
            "warnings": c["counts"]["warnings"], "line": line(c), "evidence": evidence(c)}


def summary(result: dict) -> dict:
    """Per rule and offer, how many candidates; the Check's one line."""
    cs = [c for c in result["candidates"] if c.get("counts")]
    offers = {o: sum(1 for c in cs if c["counts"]["offer"] == o) for o in ("accept", "finding", "review")}
    systems = len(result["sides"])
    return {"systems": systems, "counted": len(cs), "not_counted": len(result["candidates"]) - len(cs), **offers,
            "line": (f"{systems} systems with customers. {offers['accept']} {_pl('link', offers['accept'])} to accept, "
                     f"{offers['finding']} {_pl('finding', offers['finding'])}, {offers['review']} for review.")}


# ------------------------------------------------------------------------------------------------ decisions
REVIEW_STATES = ("proposed", "accepted", "rejected")


class MatchDecisionError(ValueError):
    """An Accept that the counts do not allow, or a decision on a match that is not in the review."""


def merge(fresh: list[dict], previous: list[dict] | None) -> list[dict]:
    """The match items of the review file: each counted card, with the person's earlier decision carried when the same
    candidate still has the same offer; an accepted match whose offer is no longer 'accept' goes back to proposed, said."""
    old = {m["id"]: m for m in previous or [] if isinstance(m, dict) and m.get("id")}
    out = []
    for c in fresh:
        item = {"type": "match", **c, "review": "proposed", "reason": ""}
        was = old.get(c["id"])
        if was and was.get("review") in ("accepted", "rejected"):
            if was["review"] == "accepted" and c.get("offer") != "accept":
                item["reason"] = "Was accepted; the rows no longer hold it (below 95 % or not counted), so it is not used."
            else:
                item["review"], item["reason"] = was["review"], was.get("reason", "")
        out.append(item)
    return out


def decide(matches: list[dict], decisions: list[dict]) -> list[dict]:
    """The person's taps on match items. Accept is refused for a match whose offer is not 'accept' (a finding, a review
    item, not counted): the API enforces it, not only the editor."""
    by = {m["id"]: dict(m) for m in matches}
    for dc in decisions:
        mid, review = dc.get("item"), dc.get("review", "accepted")
        if mid not in by:
            raise MatchDecisionError(f"{mid} is not a match of this review; run Check again")
        if review not in REVIEW_STATES:
            raise MatchDecisionError(f"decision for {mid}: review must be one of {', '.join(REVIEW_STATES)}")
        if review == "accepted" and by[mid].get("offer") != "accept":
            raise MatchDecisionError(f"{mid} cannot be accepted: {'it is for review only' if by[mid].get('offer') == 'review' else 'fewer than 95 % of its values are found'}. "
                                     "Keep them apart, or fix the data and check again.")
        by[mid]["review"], by[mid]["reason"] = review, str(dc.get("reason", ""))[:500]
    return [by[m["id"]] for m in matches]


def accepted(matches: list[dict]) -> list[dict]:
    return [m for m in matches or [] if m.get("review") == "accepted" and m.get("offer") == "accept"]


def shared_entity(matches: list[dict]) -> dict | None:
    """The shared Customer, only once a link is accepted: which systems it spans (joined through accepted links)."""
    acc = accepted(matches)
    if not acc:
        return None
    systems: list[str] = []
    for m in acc:
        for s in (m["from"]["schema"], m["to"]["schema"]):
            if s not in systems:
                systems.append(s)
    return {"entity": "Customer", "systems": systems, "links": [m["id"] for m in acc],
            "line": f"Customer across {', '.join(systems)}: {len(acc)} accepted {_pl('link', len(acc))}.",
            "dimension": "gold.dim_customer", "crosswalk": "gold.xref_customer"}


# ------------------------------------------------------------------------------------------------ the conformed gold
def _keytext(alias: str, cols: list[str], d: Dialect) -> str:
    parts = [_text(f"{alias}.{d.quote(c)}" if alias else d.quote(c), d) for c in cols]
    return parts[0] if len(parts) == 1 else "CONCAT(" + ", '|', ".join(parts) + ")"


def _node(schema: str, keyexpr: str) -> str:
    return f"CONCAT('{schema}:', {keyexpr})"


def gold_sql(acc: list[dict], s: Schema, gold: str = "gold", d: Dialect = DATABRICKS,
             iterations: int = ITERATIONS) -> dict[str, str]:
    """{table: Spark SQL} of the conformed customer from the accepted links only: xref_customer, dim_customer and each
    system's order headers re-keyed (fact_<schema>_<table>). Raises ValueError with nothing accepted."""
    if not acc:
        raise ValueError("no accepted link: nothing is combined")
    sd = sides(s)
    order = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    q = d.quote
    g = lambda n: f"{q(gold)}.{q(n)}"
    nodes = []
    for x in order:
        side = sd[x]
        frm = f"{d.table('+', side['table'])} AS t"
        nm = side["name"]
        if side.get("parent") and nm and nm[0] == "u":
            p = side["parent"]
            frm += f" LEFT JOIN {d.table('+', p['table'])} AS u ON " + " AND ".join(f"u.{q(b)} = t.{q(a)}" for a, b in p["on"])
        name = f"{nm[0]}.{q(nm[1])}" if nm else "NULL"
        nodes.append(f"SELECT {_node(x, _keytext('t', side['key'], d))} AS id, '{x}' AS source_system, "
                     f"'{side['table']}' AS source_table, {_keytext('t', side['key'], d)} AS source_key, "
                     f"{_text(name, d)} AS customer_name FROM {frm}")
    edges, ctes = [], []
    for i, m in enumerate(acc):
        a, b = sd[m["from"]["schema"]], sd[m["to"]["schema"]]
        ka = _keytext("", _key_cols("a", len(a["key"])), d)
        kb = _keytext("", _key_cols("b", len(b["key"])), d)
        ctes.append(_ctes(m, sd, d, tag=f"_{i}"))
        edges.append(f"SELECT {_node(a['schema'], ka)} AS x, {_node(b['schema'], kb)} AS y FROM p_{i} WHERE {joins(m)}")
    lab = ["l0 AS (SELECT id, id AS lbl FROM n)"]
    for i in range(iterations + 1):
        lab.append(f"l{i + 1} AS (SELECT id, MIN(lbl) AS lbl FROM (SELECT id, lbl FROM l{i} UNION ALL "
                   f"SELECT e.x AS id, m.lbl FROM e JOIN l{i} AS m ON m.id = e.y) AS z GROUP BY id)")
    k = iterations
    xref = (f"CREATE OR REPLACE TABLE {g('xref_customer')} AS\n"
            f"WITH n AS ({' UNION ALL '.join(nodes)}),\n" + ",\n".join(ctes) + ",\n"
            f"e0 AS ({' UNION ALL '.join(edges)}),\n"
            f"e AS (SELECT x, y FROM e0 UNION SELECT y AS x, x AS y FROM e0),\n" + ",\n".join(lab) + "\n"
            f"SELECT DENSE_RANK() OVER (ORDER BY l.lbl) AS customer_key, n.source_system, n.source_table, n.source_key, "
            f"n.customer_name, CASE WHEN ex.x IS NULL THEN FALSE ELSE TRUE END AS linked, "
            f"CASE WHEN l.lbl = l2.lbl THEN TRUE ELSE FALSE END AS settled\n"
            f"FROM n JOIN l{k} AS l ON l.id = n.id JOIN l{k + 1} AS l2 ON l2.id = n.id "
            f"LEFT JOIN (SELECT DISTINCT x FROM e) AS ex ON ex.x = n.id")
    pick = " ".join(f"WHEN MAX(CASE WHEN source_system = '{x}' THEN 1 ELSE 0 END) = 1 THEN '{x}'" for x in order)
    name = " ".join(f"WHEN MAX(CASE WHEN source_system = '{x}' THEN 1 ELSE 0 END) = 1 THEN "
                    f"MIN(CASE WHEN source_system = '{x}' THEN customer_name END)" for x in order)
    per = ", ".join(f"SUM(CASE WHEN source_system = '{x}' THEN 1 ELSE 0 END) AS {q(x + '_rows')}" for x in order)
    dim = (f"CREATE OR REPLACE TABLE {g('dim_customer')} AS\n"
           f"SELECT customer_key, CASE {pick} END AS source_system, CASE {name} END AS customer_name, "
           f"{d.count}(DISTINCT source_system) AS systems, {per}\n"
           f"FROM {g('xref_customer')} GROUP BY customer_key")
    out = {"xref_customer": xref, "dim_customer": dim}
    for x in order:
        side = sd[x]
        for f in side["facts"]:
            fname = f"fact_{x}_{f['table'].split('.', 1)[1].lower()}"
            fk = _keytext("f", f["cols"], d)
            out[fname] = (f"CREATE OR REPLACE TABLE {g(fname)} AS\n"
                          f"SELECT x.customer_key, f.* FROM {d.table('+', f['table'])} AS f\n"
                          f"LEFT JOIN {g('xref_customer')} AS x ON x.source_system = '{x}' AND x.source_key = {fk}")
    return out


def model_tables(acc: list[dict], s: Schema, gold: str = "gold") -> dict:
    """The model over the conformed gold, as names: dim_customer (key customer_key, with source_system) and each
    re-keyed fact related to it only, never to another fact."""
    sql = gold_sql(acc, s, gold)
    facts = [n for n in sql if n.startswith("fact_")]
    return {"dimension": {"table": f"{gold}.dim_customer", "key": "customer_key",
                          "columns": ["customer_key", "source_system", "customer_name", "systems"]},
            "facts": [{"table": f"{gold}.{n}", "relationship": f"{n}.customer_key -> dim_customer.customer_key"}
                      for n in facts],
            "fact_to_fact": []}


def ontology_entity(acc: list[dict], s: Schema, gold: str = "gold") -> dict:
    """The shared entity type for the ontology: Customer bound to gold.dim_customer, keyed on customer_key, with the
    systems and the accepted links it rests on."""
    se = shared_entity(acc) or {}
    return {"name": "Customer", "binding": f"{gold}.dim_customer", "key": "customer_key",
            "properties": ["customer_key", "source_system", "customer_name", "systems"],
            "sources": se.get("systems", []), "links": se.get("links", [])}


def dry_run(matches: list[dict], s: Schema, gold: str = "gold") -> dict:
    """What the build's dry run says about the shared customer: nothing without an accepted link; with one, the gold it
    would build (names and SQL), the model's tables and the ontology's entity type, all from the accepted links only."""
    acc = accepted(matches)
    if not acc:
        found = sum(1 for m in matches or [] if m.get("offer") == "accept")
        return {"shared": None, "line": ("Each system is built apart: no link between them is accepted"
                                         + (f" ({found} can be accepted in Decide)." if found else "."))}
    se = shared_entity(acc)
    sql = gold_sql(acc, s, gold)
    facts = [n for n in sql if n.startswith("fact_")]
    return {"shared": se, "builds": [f"{gold}.{n}" for n in sql], "gold_sql": sql,
            "model": model_tables(acc, s, gold), "ontology": ontology_entity(acc, s, gold),
            "line": (f"1 shared Customer from {len(se['systems'])} systems ({', '.join(se['systems'])}), "
                     f"{len(acc)} accepted {_pl('link', len(acc))}; {len(facts)} order {_pl('table', len(facts))} "
                     "re-keyed to it, not joined to each other.")}

