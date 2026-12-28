"""GOLDSUM1 (28 December 2026): totals from the gold views and the semantic model draft that are right, or that say why
they may not be, behind the operator switch KRUSGRAPH_TRUE_TOTALS (off by default: every answer stays as before).

| What was wrong | With the switch on |
|---|---|
| A gold view left out a row whose reference finds nothing, and nothing in the view said so | The row is kept, and `missing_links` in the view names each link that found nothing. A line whose document is missing (an order line with no order) is still left out, and the answer has the SQL that counts it |
| A row the source marks as deleted (`IsDelete`, `IstGeloescht`) was in every total | It is left out of the fact views, and so are the lines of a deleted document; the model's measures give it weight 0 |
| SAP stores a credit memo in VBRK without a sign | `<amount>_signed` beside each amount of VBRK and VBRP in gold, and the same sign in the model's measures. DRAFTSUM1: also VBAK and VBAP, where a credit memo request (K) and a return (H) count as minus |
| A currency in a table of its own (Dynamics 365's transactioncurrency) was not read | The measure has a value only for one currency, as with a currency column on the row |

**SAP's sign**, by VBRK.VBTYP (the document category). SAP's own extractor text says that the categories K, H, T, O, N
and 6 "generate credit postings" and that all others generate debit postings (Sales Overview, SAP NetWeaver 7.4 BI
Content), so O (credit memo), N (invoice cancelled) and 6 (intercompany credit memo) count as minus. A cancelled invoice
stays in as plus and its cancellation (N) as minus, which is zero together: that is how SAP cancels ("a cancellation
document is created", Canceling Billing Documents), so VBRK.FKSTO is not read. S (credit memo cancelled) is plus. A pro
forma invoice (U) is not posted and an invoice list (3, 4) repeats invoices that are already there: both count as 0.
Sources: help.sap.com, read 28 December 2026 (SOURCES).

**A SAP client without a company code.** With links kept, an order of another client (a test client that came along in
the extract) would come into the totals. Every company code of a client is a row in T001, so a row whose client has no
row in T001 is left out, and the answer says so.

DRAFTSUM1 (28 December 2026) uses these rules in the other drafts too: draft_totals.py.

Everything here is by name, from the plan. No row is read and no query is run.
"""
from __future__ import annotations

import os
import re

from .row_checks import DELETED, SET, deleted_column

FLAG = "KRUSGRAPH_TRUE_TOTALS"
_ON = {"1", "true", "yes", "on"}
MISSING = "missing_links"
SIGNED = "_signed"
CREDIT, NOT_SUMMED = ("N", "O", "6"), ("U", "3", "4")         # VBTYP: minus; and no part of a billed total
SIGN = "VBTYP"
SOURCES = (
    "https://help.sap.com/doc/saphelp_nw74/7.4.16/en-US/92/f31051b51bfc50e10000000a441470/content.htm",      # credit postings
    "https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/b42d51be63554011aca7f786ea482ad2.html",   # the codes
    "https://help.sap.com/erp_hcm_ias2_2015_02/helpdata/en/55/42e153a217424de10000000a174cb4/content.htm",   # cancelling
)
_BILLING = ("VBRK", "VBRP")
_SALES = ("VBAK", "VBAP")                                      # DRAFTSUM1: the same sentence of SAP's, for sales documents
CREDIT_REQUEST = ("K", "H")                                   # VBTYP in VBAK: credit memo request and returns
_BILLING_CDS = ("I_BILLING_DOCUMENT", "I_BILLING_DOCUMENT_ITEM", "I_SALES_DOCUMENT", "I_SALES_DOCUMENT_ITEM")
_ISO = ("isocurrencycode", "currencycode", "currencyisocode", "isocode", "waers", "iso", "code", "currency", "waehrung", "valuta")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def _joined(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def _col(t, name: str) -> str | None:
    """The table's column of that SAP name; SWALL3: also written TABLE~FIELD (VBRK~VBTYP, prefixed_names)."""
    from .prefixed_names import plain
    return next((c.name for c in t.columns if plain(t.name, c.name).lower() == name.lower()), None) if t is not None else None


def _field(column: str) -> str:
    """NETWR of VBRP~NETWR, for a name the view writes (no `~` in it, prefixed_names); any other name as it is."""
    return column.rpartition("~")[2]


def _type(plan, table: str, column: str) -> str:
    """bool | number | text | unknown: how a value of the column is compared."""
    from .semantic_model import data_type
    raw = next((c.data_type for c in plan.schema[table].columns if c.name == column), "unknown") or "unknown"
    return "unknown" if raw.lower() == "unknown" else {"boolean": "bool", "int64": "number", "decimal": "number", "double": "number"}.get(data_type(raw), "text")


# ------------------------------------------------------------------------------------------------ what the plan says
def _tilde_headers(plan, table: str, found: list[str]) -> list[str]:
    """SWALL3: document_headers matches a key by the columns' names, and VBEP~VBELN is not VBAP~VBELN; the same rule by field,
    for a table with such columns. `found` as it is for any other."""
    key = lambda t: {_field(c).lower() for c in plan.keys.get(t, ([], ""))[0]}
    if not any("~" in c for c in plan.keys.get(table, ([], ""))[0]):
        return list(found)
    return list(dict.fromkeys(r.target for r in plan.relationships if r.source == table and r.target != table and (
        r.target in found or (key(r.target) and key(r.target) < key(table) and {_field(c).lower() for c in r.source_cols} == key(r.target)))))


def documents(plan, table: str) -> list[str]:
    """The tables whose row a row of `table` is a part of: the document headers by key (amounts.document_headers), and a
    many-to-one parent the table is named after when the line has a key of its own (opportunityproduct -> opportunity,
    SalesOrderDetail -> SalesOrder)."""
    from .amounts import document_headers
    out = _tilde_headers(plan, table, document_headers(plan, table))
    child = _joined(table.split(".")[-1])
    for r in plan.relationships:
        p = _joined(r.target.split(".")[-1])
        stems = {p, p[:-1]} if p.endswith("s") else {p}
        if r.source == table and r.target not in out + [table] and r.target in plan.keys and len(p) > 3 \
                and any(child.startswith(s) and child != s and child[len(s):] not in ("s", "es") for s in stems):
            out.append(r.target)
    return out


def marks(plan, table: str) -> list[tuple[str, str]]:
    """[(table, column)] of the deletion marks that take a row of `table` out of a total: its own, then its document's."""
    return [(t, c) for t in [table, *documents(plan, table)] if t in plan.schema and (c := deleted_column(plan.schema[t]))]


def billing(plan) -> dict[str, str]:
    """{table: VBRK | VBRP} of the plan's SAP billing tables; {} when the SAP pack did not recognise them."""
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    return {t: p for t, p in known.items() if p in _BILLING and t in plan.schema}


def signable(plan) -> dict[str, str]:
    """billing(), and SAP's sales documents (DRAFTSUM1): {table: VBRK | VBRP | VBAK | VBAP}."""
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    return {**billing(plan), **{t: p for t, p in known.items() if p in _SALES and t in plan.schema}}


def codes(plan, table: str) -> tuple[tuple, tuple]:
    """The categories that count as minus and as nothing in a table: a billing document's, or a sales document's."""
    return (CREDIT_REQUEST, ()) if signable(plan).get(table) in _SALES else (CREDIT, NOT_SUMMED)


def sign_of(plan, table: str) -> tuple[str, str] | None:
    """(table, column) of the document category that signs a billing or sales table's amounts: its own, or its header's."""
    kinds = signable(plan)
    if table not in kinds:
        return None
    head = "VBAK" if kinds[table] in _SALES else "VBRK"
    for t in [table] if kinds[table] == head else [table, *[h for h in documents(plan, table) if kinds.get(h) == head]]:
        c = _col(plan.schema[t], SIGN)
        if c:
            return t, c
    return None


def signed_amounts(plan, table: str) -> list[str]:
    """The amount columns of a billing or sales table: what the SAP pack names, and what reads as an amount."""
    from .amounts import is_unit_price, looks_like_amount
    from .report_amounts import _SAP_AMOUNTS
    if table not in signable(plan):
        return []
    named = {a["column"].lower() for a in (plan.pack or {}).get("amounts") or [] if a.get("table") == table}
    return [c.name for c in plan.schema[table].columns if not is_unit_price(_field(c.name), c.data_type)
            and (c.name.lower() in named or _field(c.name).lower() in _SAP_AMOUNTS or looks_like_amount(_field(c.name), c.data_type))]


def client(plan, table: str) -> dict | None:
    """The client column of a SAP table and of T001, when the plan holds both: {column, organisation, organisation_column}."""
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    if table not in known:
        return None
    for t, p in known.items():
        if p == "T001" and t in plan.schema and t.rpartition(".")[0] == table.rpartition(".")[0]:
            mine, theirs = _col(plan.schema[table], "MANDT") or _col(plan.schema[table], "RCLNT"), _col(plan.schema[t], "MANDT")
            return {"column": mine, "organisation": t, "organisation_column": theirs} if mine and theirs else None
    return None


# ------------------------------------------------------------------------------------------------ a currency table
def _currency_table(plan, table: str) -> str | None:
    """The column with the currency's code of a currency table (transactioncurrency.isocurrencycode); None for any other."""
    from .amounts import _CURRENCY_WORDS
    name = _joined(table.split(".")[-1])
    if not any(name.endswith(w) or name.endswith(w + "s") for w in (*(_joined(x) for x in _CURRENCY_WORDS if len(x) > 4), "currencie", "waehrungen")):
        return None
    cols = {_joined(c.name): c.name for c in plan.schema[table].columns if _type(plan, table, c.name) in ("text", "unknown")}
    return next((cols[n] for n in _ISO if n in cols), None)


def currency_lookup(plan, table: str) -> dict | None:
    """The reference that says a row's currency when the code is in a table of its own: {reference: (table, column), code:
    (currency table, column), via}. Looked for on the table, then on its document. None when there is none."""
    for t in [table, *documents(plan, table)]:
        for r in plan.relationships:
            if r.source == t and r.target != t and r.target in plan.schema and (code := _currency_table(plan, r.target)):
                key = {c.lower() for c in plan.keys.get(r.target, ([], ""))[0]}
                own = [a for a, b in zip(r.source_cols, r.target_cols) if _field(a).upper() not in ("MANDT", "RCLNT") and b.lower() in key]
                if len(own) == 1:
                    return {"reference": (t, own[0]), "code": (r.target, code)}
    return None


_HEADER = {"VBRP": "VBRK", "VBAP": "VBAK", "EKPO": "EKKO", "RSEG": "RBKP", "BSEG": "BKPF"}      # a gold line view carries VBRK_WAERK


def carried_currency(column: str) -> bool:
    """EKKO_WAERS, VBRK_WAERK: a document header's SAP currency in the gold view of its lines."""
    from .amounts import _CURRENCY_SAP
    head, _, tail = column.rpartition("_")
    return tail.lower() in _CURRENCY_SAP and head.upper().split("_")[-1] in _HEADER.values()


def near_currency(plan, table: str, column: str, pair: str | None = None) -> dict | None:
    """amounts.label_columns' answer for an amount with no currency column in its table or document header: the header's
    currency a gold view carries, a currency table, or the currency column of the document the line is named after.
    `pair`: the one SAP currency column an amount goes with (DMBTR in HWAER). None when none is there."""
    from .amounts import _labels, is_currency_column
    if table not in plan.schema or not _is_amount(plan, table, column):
        return None
    head = _HEADER.get(((getattr(plan, "pack", None) or {}).get("tables") or {}).get(table, ""))
    cols = [c.name for c in plan.schema[table].columns if head and carried_currency(c.name) and c.name.upper().rpartition("_")[0].endswith(head)
            and (pair is None or c.name.lower().endswith("_" + pair))]
    if cols and (pair or len(cols) == 1 or (cols := [c for c in cols if not c.lower().endswith("_hwaer")])):
        return {"columns": [(table, c) for c in cols], "where": "own", "why": f"{table}.{column} is in the currency of " + " and ".join(f"{table}.{c}" for c in cols)}
    if pair:
        return None
    got = currency_lookup(plan, table)
    if got:
        (t, c), (ct, cc) = got["reference"], got["code"]
        return {"columns": [(t, c)], "where": "lookup", "code": (ct, cc),
                "why": f"{table}.{column} is in the currency {t}.{c} points at, whose code is {ct}.{cc}"}
    for t in documents(plan, table):
        cols = _labels(plan, t, is_currency_column)
        if cols:
            return {"columns": [(t, c) for c in cols], "where": "header",
                    "why": f"{table}.{column} is in the currency of " + " and ".join(f"{t}.{c}" for c in cols)}
    return None


# ------------------------------------------------------------------------------------------------ the gold views
def _set_sql(x: str, kind: str) -> str:
    """A predicate Spark, Databricks and SQLite read: the mark is set."""
    if kind in ("bool", "number"):
        return f"CAST({x} AS INT) = 1"
    text = x if kind == "text" else f"CAST({x} AS STRING)"
    return f"UPPER(TRIM({text})) IN ({', '.join(repr(v) for v in SET)})"


def filter_sql(fl: dict, quote) -> str | None:
    """The predicate of a filter this module added; None for a join's own rule (gold.filter_sql writes that)."""
    if fl.get("kind") == "not_deleted":
        x = f"{fl['ref'][0][0]}.{quote(fl['ref'][0][1])}"
        return f"({x} IS NULL) OR NOT ({_set_sql(x, fl['type'])})"
    if fl.get("kind") == "client":
        o = fl["organisation"]
        return f"{fl['ref'][0][0]}.{quote(fl['ref'][0][1])} IN (SELECT {quote(o['column'])} FROM {{SILVER}}{quote(o['table'])})"
    return None


def placed(sql: str, at: str) -> str:
    """The predicate with the silver tables' place in it (a client filter reads T001)."""
    return sql.replace("{SILVER}", at + "." if at else "")


def sign_sql(x: str, minus=CREDIT, zero=NOT_SUMMED) -> str:
    q = lambda vs: ", ".join(repr(v) for v in vs)
    return f"CASE WHEN {x} IN ({q(minus)}) THEN -1" + (f" WHEN {x} IN ({q(zero)}) THEN 0" if zero else "") + " ELSE 1 END"


def computed_sql(view: dict, quote) -> list[tuple[str, str]]:
    """[(expression, name)] of the columns this module adds to a view's SELECT."""
    from .gold import filter_sql as rule
    out = []
    for s in view.get("signed") or []:
        out.append((f"{s['alias']}.{quote(s['column'])} * {sign_sql(s['sign'][0] + '.' + quote(s['sign'][1]), *s.get('codes', ()))}", s["as"]))
    if view.get("kept_links"):
        parts = [f"CASE WHEN {rule(k, quote)} THEN '' ELSE '{k['said'].replace(chr(39), chr(39) * 2)}; ' END" for k in view["kept_links"]]
        out.append(("NULLIF(" + " || ".join(parts) + ", '')", view["missing_links"]))
    return out


def _free(name: str, taken: set[str]) -> str:
    name = _field(name)
    n, i = name, 2
    while n.lower() in taken:
        n, i = f"{name}_{i}", i + 1
    taken.add(n.lower())
    return n


def apply_to_gold(s: dict, plan) -> dict:
    """The gold spec with the switch on, in place: per fact view the links that no longer leave a row out (`kept_links`),
    the filters for deleted rows and other clients, the signed amounts, and `true_totals` with what a person needs to know."""
    from .gold import _constraint_name
    views, notes = [], []
    for v in s["views"]:
        fact, docs = v["fact"], documents(plan, v["fact"])
        alias = {fact: "f", **{j["to"]: j["alias"] for j in reversed(v["joins"]) if not j.get("change")}}
        taken = {c["as"].lower() for c in v["columns"]} | {i["as"].lower() for i in v.get("images") or []}
        base = v["name"].split(".", 1)[1]
        joined = {j["alias"]: j for j in v["joins"]}
        stay, kept = [], []
        for f in v["filters"]:
            j = joined.get(f["found"][0][0]) if f.get("found") else None
            if j is None or (j["from"] == fact and j["to"] in docs):
                stay.append(f)
                continue
            names = f"{j['from']}.{'+'.join(j['source_cols'])} not in {j['to']}"
            kept.append({**f, "said": names, "why": re.sub(r"\); a row whose reference finds no .*$", "", f["why"])
                         + f"); a row whose reference finds no {j['to']} is kept, and {MISSING} says so"})
        gone = []
        for t, c in marks(plan, fact):
            if t in alias:
                gone.append({"name": _constraint_name(base, *([] if t == fact else [t]), _field(c), "not", "set"), "kind": "not_deleted",
                             "ref": [[alias[t], c]], "found": [], "type": _type(plan, t, c),
                             "why": f"{t}.{c} marks a row the source has deleted"
                                    + (f"; the {fact} rows of a deleted {t} go with it" if t != fact else "") + "; it is in no total"})
        cl = client(plan, fact)
        if cl:
            gone.append({"name": _constraint_name(base, _field(cl["column"]), "in", cl["organisation"]), "kind": "client", "ref": [["f", cl["column"]]], "found": [],
                         "organisation": {"table": cl["organisation"], "column": cl["organisation_column"]},
                         "why": f"a SAP client with no company code in {cl['organisation']} is not in this extract's organisation (a test client, "
                                "say); its rows are left out"})
        for f in gone:
            f["check"] = filter_sql(f, lambda n: "`" + n.replace("`", "``") + "`").replace("{SILVER}", "")
        v["filters"] = stay + gone
        sign = sign_of(plan, fact)
        if sign and sign[0] in alias:
            v["signed"] = [{"alias": "f", "column": c, "sign": [alias[sign[0]], sign[1]], "from": f"{fact}.{c}", "as": _free(f"{c}{SIGNED}", taken),
                            **({"codes": [list(x) for x in codes(plan, fact)]} if signable(plan)[fact] in _SALES else {})}
                           for c in signed_amounts(plan, fact) if any(x["table"] == fact and x["column"] == c for x in v["columns"])]
        if kept:
            v["kept_links"], v["missing_links"] = kept, _free(MISSING, taken)
        entry = {"view": v["name"], "kept_links": [k["said"].replace(" not in ", " -> ") for k in kept],
                 "left_out": [f["why"] for f in v["filters"]], **({"signed": [x["as"] for x in v["signed"]]} if v.get("signed") else {})}
        entry.update(count_sql(v, s, plan))
        views.append(entry)
        amounts = [c["column"] for c in v["columns"] if c["table"] == fact and _is_amount(plan, fact, c["column"])]
        notes += [f"{v['name']}: {x}" for x in no_sign(plan, fact)]
        if amounts and not _has_currency(plan, v):
            notes.append(f"{v['name']}: no currency was found for {', '.join(amounts[:3])}; a sum adds the amounts as stored")
    notes += cds_notes(plan)
    s["true_totals"] = {"views": views, **({"notes": notes} if notes else {}), "said": said(views),
                        **({"sign_source": list(SOURCES)} if any(v.get("signed") for v in s["views"]) else {})}
    return s


def said(views: list[dict]) -> str:
    kept = any(v["kept_links"] for v in views)
    return ((f"A row whose reference finds nothing is kept, and the column {MISSING} names the link; filter it on NULL to see only complete rows. "
             if kept else "")
            + "Left out: a line whose document is missing, a row the source marks as deleted, and a SAP client with no company code. "
              "`counts` has the SQL that counts the rows and amounts of both; nothing was counted here."
            + (f" An amount of a SAP document has a column ending in {SIGNED}: credit memos and cancellations minus, pro forma and invoice lists 0. "
               "Sum that one." if any(v.get("signed") for v in views) else ""))


def no_sign(plan, table: str) -> list[str]:
    """What a table's category column cannot tell: it is not there, or (a sales document) it says more than the sign."""
    kind = signable(plan).get(table)
    if kind is None:
        return []
    if not sign_of(plan, table):
        what = "a credit memo request or a return cannot be told from an order" if kind in _SALES else "a credit memo cannot be told from an invoice"
        return [f"{table} has no {SIGN} here, so {what} and its amount is added"]
    return ([f"{table} also holds inquiries, quotations and contracts; they are counted, so filter {SIGN} for orders alone"] if kind in _SALES else [])


def sign_notes(plan, tables) -> list[str]:
    return [x for t in tables if t in plan.schema for x in no_sign(plan, t)] + [x for x in cds_notes(plan) if x.split(":")[0] in tables]


def cds_notes(plan) -> list[str]:
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    return [f"{t}: a credit memo's sign in this CDS view is not documented where this was written, so its amounts are added as stored"
            for t, p in known.items() if p in _BILLING_CDS and t in plan.schema]


def _is_amount(plan, table: str, column: str) -> bool:
    from .amounts import is_unit_price, looks_like_amount
    from .report_amounts import _SAP_AMOUNTS
    t = next((c.data_type for c in plan.schema[table].columns if c.name == column), "unknown")
    column = _field(column)                                    # LEFT1: VBRK~MWSBK is MWSBK
    return not is_unit_price(column, t) and (column.lower() in _SAP_AMOUNTS or looks_like_amount(column, t))


def _has_currency(plan, v: dict) -> bool:
    from .amounts import label_columns
    a = next(c["column"] for c in v["columns"] if c["table"] == v["fact"] and _is_amount(plan, v["fact"], c["column"]))
    return label_columns(plan, v["fact"], a, "currency")["where"] != "none"


def _currency_as(plan, v: dict, column: str) -> str | None:
    from .amounts import label_columns
    got = label_columns(plan, v["fact"], column, "currency")
    want = [got["code"]] if got.get("code") else got["columns"][:1]
    return next((c["as"] for t, x in want for c in v["columns"] if (c["table"], c["column"]) == (t, x)), None)


def count_sql(v: dict, s: dict, plan) -> dict:
    """{counts: {kept, left_out}}: the statements that count the rows and the first amount a missing link stands beside in
    the view, and the ones each filter leaves out of it. Text for a person to run; nothing runs here."""
    from .gold import q
    at = f"{q(s['silver_lakehouse'])}.{q(s['silver_schema'])}" if s.get("silver_lakehouse") else q(s["silver_schema"])
    fact, out = v["fact"], {}
    a = next((c for c in v["columns"] if c["table"] == fact and _is_amount(plan, fact, c["column"])), None)
    if v.get("kept_links"):
        cur = _currency_as(plan, v, a["column"]) if a else None
        by = [v["missing_links"]] + ([cur] if cur else [])
        gold, name = v["name"].split(".", 1)
        out["kept"] = (f"SELECT {', '.join(q(b) for b in by)}, COUNT(*) AS n" + (f", SUM({q(a['as'])}) AS amount" if a else "")
                       + f" FROM {q(gold)}.{q(name)} WHERE {q(v['missing_links'])} IS NOT NULL GROUP BY {', '.join(q(b) for b in by)}")
    if v["filters"]:
        from .gold import filter_sql as rule
        used = {a_ for f in v["filters"] for a_, _c in [*f["ref"], *f["found"]]}      # a document is joined straight from the fact
        joins = "".join(f" LEFT JOIN {at}.{q(j['to'])} AS {j['alias']} ON "
                        + " AND ".join(f"{j['from_alias']}.{q(x)} = {j['alias']}.{q(y)}" for x, y in zip(j["source_cols"], j["target_cols"]))
                        for j in v["joins"] if j["alias"] in used)
        whens = " ".join(f"WHEN NOT ({placed(rule(f, q), at)}) THEN '{f['name']}'" for f in v["filters"])
        out["left_out"] = ("SELECT why, COUNT(*) AS n" + (", SUM(amount) AS amount" if a else "") + f" FROM (SELECT CASE {whens} END AS why"
                           + (f", f.{q(a['column'])} AS amount" if a else "") + f" FROM {at}.{q(fact)} AS f{joins}) AS x WHERE why IS NOT NULL GROUP BY why")
    return {"counts": out} if out else {}


INTRO_OLD = "a row whose reference finds nothing is left out, a NULL reference is kept; the pipeline's check compares the rows before and after."
INTRO_NEW = ("a line whose document is missing, a row the source marks as deleted and a SAP client with no company code are left out; any other "
             f"row whose reference finds nothing is kept, and its `{MISSING}` names the link. The pipeline's check compares the rows before and after.")


# ------------------------------------------------------------------------------------------------ silver and the check
NOTE_REFERENCE = '''

def note_reference(df, columns, parent_df, parent_columns, table, rule, reason, blank=(), initial=()):
    """Rows whose reference finds no row in the parent stay as they are, so no amount goes missing; a copy goes to the
    quarantine table with the reason, and the gold view names the link (GOLDSUM1)."""
    parent_keys = parent_df.select(*[col(c).alias(f"_krusgraph_p{{i}}") for i, c in enumerate(parent_columns)]).distinct()
    on = None
    for i, c in enumerate(columns):
        match = col(c) == F.col(f"_krusgraph_p{{i}}")
        on = match if on is None else (on & match)
    orphans = df.filter(has_reference(columns, blank, initial)).join(parent_keys, on, "left_anti")
    to_quarantine(orphans, table, rule, f"{{reason}}; kept in silver as it is")
    return df
'''


def keeps(plan, r) -> bool:
    """Silver keeps the row of this link when its parent is missing: with the switch on, and unless the parent is the
    row's own document."""
    return on() and r.target not in documents(plan, r.source)


def live_where(plan, table: str) -> str | None:
    """The rows of a silver fact table the gold view keeps, as a WHERE for the check notebook's count before the join (alias
    s; {SILVER} is the silver schema); None when nothing is left out."""
    q = lambda n: "`" + n.replace("`", "``") + "`"
    out = []
    for t, c in marks(plan, table):
        if t == table:
            x = "s." + q(c)
            out.append(f"({x} IS NULL OR NOT ({_set_sql(x, _type(plan, t, c))}))")
        else:
            r = next(r for r in plan.relationships if r.source == table and r.target == t)
            on_ = " AND ".join(f"h.{q(b)} = s.{q(a)}" for a, b in zip(r.source_cols, r.target_cols))
            out.append(f"NOT EXISTS (SELECT 1 FROM {{SILVER}}{q(t)} AS h WHERE {on_} AND {_set_sql('h.' + q(c), _type(plan, t, c))})")
    cl = client(plan, table)
    if cl:
        out.append(f"s.{q(cl['column'])} IN (SELECT {q(cl['organisation_column'])} FROM {{SILVER}}{q(cl['organisation'])})")
    return " AND ".join(out) or None


CHECK_EDITS = (                                               # CHECK_CODE with the kept links and the rows left out on purpose
    ('            "holds": o == 0, "verdict": verdict}', '            "holds": o == 0, "kept": bool(rel.get("kept")), "verdict": verdict}'),
    ('def _sums(execute, schema, table, columns):', 'def _sums(execute, schema, table, columns, where=None):'),
    ('FROM {_tbl(schema, table)}")\n\n\ndef check_view', 'FROM {_tbl(schema, table)} AS s"\n                         '
     '+ (" WHERE " + where.replace("{SILVER}", _tbl(schema, "x")[:-3]) if where else ""))\n\n\ndef check_view'),
    ('[s["column"] for s in view["sums"]])\n    after', '[s["column"] for s in view["sums"]], view.get("live"))\n    after'),
    ('for r in rels if not r["holds"]]\n    joins', 'for r in rels if not r["holds"] and not r["kept"]]\n    joins'),
)
HEALTH_EDIT = ('"pass" if res["holds"] else "fail", res["orphans"]', '"pass" if res["holds"] else ("warn" if res.get("kept") else "fail"), res["orphans"]')


def edited(code: str, edits) -> str:
    for a, b in edits:
        if code.count(a) != 1:
            raise RuntimeError(f"gold_totals: the check code no longer has {a[:60]!r} once")
        code = code.replace(a, b)
    return code


# ------------------------------------------------------------------------------------------------ the model's measures
def _dax_set(ref: str, kind: str) -> str:
    if kind == "bool":
        return f"{ref} = TRUE()"
    if kind == "number":
        return f"{ref} = 1"
    return f"UPPER(TRIM({ref})) IN {{{', '.join(chr(34) + v + chr(34) for v in SET)}}}"


def _reach(table: str, t: str, c: str, active) -> str | None:
    """The column as a measure on `table` reads it: its own, or RELATED over an active relationship; None without one."""
    from .level_measures import _dax_col
    if t == table:
        return _dax_col(t, c)
    return f"RELATED({_dax_col(t, c)})" if any(r.source == table and r.target == t for r in active) else None


def _carried_sign(plan, table: str) -> tuple[str, str] | None:
    """On gold: VBRP's view carries its header's category as VBRK_VBTYP."""
    got = sign_of(plan, table)
    if got or table not in signable(plan):
        return got
    c = next((c.name for c in plan.schema[table].columns if c.name.upper().endswith((("VBAK_" if signable(plan)[table] in _SALES else "VBRK_") + SIGN))), None)
    return (table, c) if c else None


def measures(plan, ms: list[dict], active, kinds: dict | None = None) -> tuple[list[dict], dict]:
    """(measures, summary): each suggested sum and row count with a deleted row at weight 0 and SAP's sign on a billing amount.
    `kinds` (a model on gold): a fact view has no deleted rows, so only its sign is added."""
    from .level_measures import _dax_col, _dax_table
    if not on():
        return ms, {}
    out, done, notes = [], {"without_deleted": [], "signed": []}, []
    amounts = {t: {c.lower() for c in signed_amounts(plan, t)} for t in signable(plan)}
    for m in ms:
        t, c = m["table"], m.get("column")
        if t not in plan.schema:
            out.append(m)
            continue
        if c and any(_joined(c).endswith(x) for x in DELETED) and "SUM(" in m["expression"]:
            continue                                               # the sum of a deletion mark is no measure
        weights, gone, why = [], [], []
        if not (kinds and kinds.get(t) == "fact"):
            for mt, mc in marks(plan, t):
                ref = _reach(t, mt, mc, active)
                if ref is None:
                    notes.append(f"{t}[{m['name']}]: counts the rows of a deleted {mt} ({mt}.{mc}), which has no active relationship to {t}")
                    continue
                gone.append(f"NOT({_dax_set(ref, _type(plan, mt, mc))})")
                weights.append(f"IF({_dax_set(ref, _type(plan, mt, mc))}, 0, 1)")
                why.append(f"a row with {mt}.{mc} set is deleted in the source and left out")
        deleted = bool(weights)
        sign = _carried_sign(plan, t) if c and c.lower() in amounts.get(t, ()) else None
        if sign:
            ref, (minus, zero) = _reach(t, *sign, active), codes(plan, t)
            if ref:
                weights.append(f"SWITCH({ref}, " + ", ".join([f'"{v}", -1' for v in minus] + [f'"{v}", 0' for v in zero]) + ", 1)")
                why.append(f"SAP stores a credit memo without a sign, so {sign[0]}.{sign[1]} gives it one: {', '.join(minus)} minus"
                           + (f", {', '.join(zero)} (pro forma, invoice lists) 0" if zero else ""))
            else:
                notes.append(f"{t}[{m['name']}]: adds credit memos, because {sign[0]}.{sign[1]} has no active relationship to {t}")
        elif c and c.lower() in amounts.get(t, ()):
            notes.append(f"{t}[{m['name']}]: adds credit memos, because no {SIGN} column is there to tell them")
        if not weights:
            out.append(m)
            continue
        w, e, dt = " * ".join(weights), m["expression"], _dax_table(t)
        plain, product, rows = f"SUM({_dax_col(t, c)})" if c else None, f"SUMX({dt}, ", f"COUNTROWS({dt})"
        if plain and plain in e:
            new = e.replace(plain, f"SUMX({dt}, {_dax_col(t, c)} * {w})")
        elif e == rows and deleted:
            new = f"COUNTROWS(FILTER({dt}, {' && '.join(gone)}))"
        elif product in e and "RELATED(" in e:
            at = e.index(product)
            end = _closing(e, at + len("SUMX"))
            new = f"{e[:end]} * {w}{e[end:]}"
        else:
            notes.append(f"{t}[{m['name']}]: written as before; it may count " + (" and ".join((["deleted rows"] if deleted else []) + (["credit memos"] if sign else []))))
            out.append(m)
            continue
        out.append({**m, "expression": new, "why": f"{m['why']}; " + "; ".join(why)})
        for k, hit in (("without_deleted", deleted), ("signed", bool(sign))):
            if hit:
                done[k].append(f"{t}[{m['name']}]")
    return out, {**{k: v for k, v in done.items() if v}, "notes": notes + cds_notes(plan)}


def _closing(e: str, start: int) -> int:
    """The index of the parenthesis that closes the one at `start`, outside quotes."""
    depth, quote = 0, None
    for i in range(start, len(e)):
        ch = e[i]
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("unbalanced expression")


def summary(plan, ms: list[dict], got: dict, on_gold: bool) -> dict:
    """The model draft's `true_totals`."""
    from .amounts import label_columns
    from .level_measures import _not_additive
    bare = sorted({f"{m['table']}.{m['column']}" for m in ms if m.get("column") and m["table"] in plan.schema and _is_amount(plan, m["table"], m["column"])
                   and not _not_additive(m["column"], "decimal") and label_columns(plan, m["table"], m["column"], "currency")["where"] == "none"})
    notes = list(dict.fromkeys(got.get("notes") or []))
    if bare:
        notes.append(f"No currency was found for {', '.join(bare)}: the sum adds the amounts as stored")
    if on_gold:
        notes.append("The gold fact views leave deleted rows out; run the gold notebook again before this model reads them")
    clients = [t for t in plan.schema.tables if not on_gold and client(plan, t) and any(m["table"] == t for m in ms)]
    if clients:
        notes.append("If the extract holds more than one SAP client, filter MANDT: a measure adds every client in it")
    return {**{k: v for k, v in got.items() if k != "notes"}, **({"notes": notes} if notes else {})}


def readme(s: dict) -> list[str]:
    out = ["## Totals", ""]
    if s.get("without_deleted"):
        out.append(f"- Rows the source marks as deleted are left out of {', '.join(f'`{x}`' for x in s['without_deleted'])}.")
    if s.get("signed"):
        out.append(f"- Credit memos and cancellations are subtracted in {', '.join(f'`{x}`' for x in s['signed'])} (by {SIGN}; {SOURCES[0]}).")
    return out + [f"- {n}." for n in s.get("notes") or []] + [""]


def shown_currency(model: dict, table: str, column: str) -> tuple[str, str, str] | None:
    """The report's split for a measure guarded by a reference to a currency table: the table's code column. `model` is
    model_compare's reading; None when the column is no such reference, or its relationship is not active."""
    from .schema import Column, Schema, Table
    for r in model.get("relationships", []):
        if (r["from_table"], r["from_column"]) == (table, column) and r.get("active", True) and r["to_table"] in model["tables"]:
            t = r["to_table"]
            s = Schema({t: Table(t, [Column(c, x.get("data_type") or "string") for c, x in model["tables"][t]["columns"].items()], schema="")}, schema="")
            code = _currency_table(type("P", (), {"schema": s})(), t)
            if code:
                return t, code, "currency"
    return None


# ------------------------------------------------------------------------------------------------ a drafted query
def assumptions(plan, root: str, measure, aggregate: str | None, live: dict | None = None) -> list[str]:
    """What a drafted total does with deleted rows, other SAP clients and credit memos. LEFT1: `live` is {table:
    draft_totals.source_sql's answer} of the tables the query filters: the lines then say what is left out; without it
    the query is not changed and they say what is still in. [] with the switch off."""
    if not on() or not aggregate or root not in plan.schema:
        return []
    t = measure[0] if measure else root
    if live is not None:
        out = [f"left out of the total: {r['why']}" for x in live.values() if x for r in x["rules"]]
        if measure and measure[1].lower() in {c.lower() for c in signed_amounts(plan, t)}:
            s, (minus, zero) = sign_of(plan, t), codes(plan, t)
            if s and aggregate == "sum":
                out.append(f"SAP stores a credit posting without a sign, so {t}.{measure[1]} counts as minus where {s[0]}.{s[1]} is {', '.join(minus)}"
                           + (f", and as nothing where it is {', '.join(zero)} (pro forma, invoice lists)" if zero else ""))
            elif s:
                out.append(f"{t}.{measure[1]} is averaged as stored: SAP writes a credit posting ({s[0]}.{s[1]} {', '.join(minus)}) without a sign")
            else:
                out.append(f"{t}.{measure[1]} has no sign: credit memos and cancellations are added")
            out += no_sign(plan, t) if s else []
        return list(dict.fromkeys(out))
    out = [f"rows marked deleted ({a}.{b}) are included; leave them out in the WHERE" for a, b in marks(plan, t if t in plan.schema else root)]
    if (cl := client(plan, t)):
        out.append(f"the rows of every SAP client in {t} are included; keep those whose {cl['column']} is in {cl['organisation']}.{cl['organisation_column']}")
    if measure and measure[1].lower() in {c.lower() for c in signed_amounts(plan, t)} and aggregate == "sum":
        s, (minus, zero) = sign_of(plan, t), codes(plan, t)
        out.append(f"{t}.{measure[1]} has no sign: credit memos and cancellations are added"
                   + (f"; subtract the rows where {s[0]}.{s[1]} is {', '.join(minus)}" + (f", and leave out {', '.join(zero)}" if zero else "") if s else ""))
    return out
