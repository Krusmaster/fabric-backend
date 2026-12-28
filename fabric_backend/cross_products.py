"""XDP1 (27 December 2026; docs/XSYS1-DESIGN.md row XL7, docs/DATA-PRODUCTS-ACROSS-SYSTEMS.md): two data products
across systems made from the machinery that is already there, behind the operator switch KRUSGRAPH_CROSS_PRODUCTS
(off by default: off, every plan, demo, golden file and answer is byte for byte as before).

The shared customer (MLC/MLC2, cross_match.py) gives one `customer_key` across systems from the links a person
accepted. The document links (DL1/DL2, document_links.py) give a bridge per accepted link between two systems'
documents. This module adds nothing to either: it reads what they build.

**1. More facts under customer_key.** With the switch on, cross_match's masters (card_masters.masters) carry these
documents as `facts` too, so an accepted customer link re-keys them to `customer_key` in gold, as the orders are
(`gold.fact_<schema>_<table>`, the same SQL and the same checks). The tables and columns are the packs' and the demo's:

| System | Table | Concept | Points at the customer by | Where the names are |
|---|---|---|---|---|
| Dynamics 365 (Dataverse) | `incident` | case | `customerid` | packs/dynamics365/dataverse.json (INCIDENT) |
| Dynamics 365 (Dataverse) | `invoice` | invoice | `customerid` | packs/dynamics365/dataverse.json (INVOICE) |
| Salesforce | `Order` | order | `AccountId` | packs/salesforce/salesforce.json (ORDER) |
| Salesforce | `Case` | case | `AccountId` | packs/salesforce/salesforce.json (CASE) |
| SAP | `VBRK` | invoice | `MANDT` + `KUNAG` | packs/sap/order_to_cash.json (VBRK -> KNA1, sold-to) |
| Business Central | `SALES_INVOICE_HEADER` | invoice | `SELL_TO_CUSTOMER_NO` | card_masters.py (Learn, table 112) |

Dataverse's `customerid` can hold an account or a contact (the pack's condition): a case or invoice of a contact finds
no account and keeps an empty customer_key. Infor M3 and Oracle E-Business Suite have no invoice table in a pack or in
the demo, so none is added for them.

**2. The gold, one table per product** (built by the gold notebook after the shared customer and the bridges, from the
re-keyed tables only; source tables are only read):

- `gold.customer_360` (Kund 360): one row per customer_key, system, table and currency, with `documents`,
  `open_documents` (only where the table has a status column whose values were read: Dataverse `statecode`) and
  `amount` (the table's own amount, or the sum of its lines' amounts). Cancelled rows are left out where the status
  says so.
- `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced` (Quote to cash): one row per won opportunity, order and
  invoice, each with customer_key, `period` (year and month, YYYYMM, from the table's date column), the document's key
  as the bridges write it (`document_key`), its currency and amount, and on q2c_ordered and q2c_invoiced the accepted
  bridge that reaches the document (`row_link`) and how many documents of the other side it pairs with. Separate
  facts over two shared dimensions: dim_customer and `gold.q2c_period`.

**3. What must not be added.** No measure adds across systems: a CRM order and the ERP order made from it are one sale
held twice, and the systems' currencies differ. Every measure is per system and table. An amount whose table has a
currency column keeps its plain sum only when rule C1 (code_lists.py, KRUSGRAPH_CODE_LISTS) counted exactly one
currency in the list for that column; otherwise it has a value only where the rows in the filter share one currency
(HASONEVALUE), as level_measures does.

**4. Row link or same customer and period.** A row link is an accepted document link: its bridge says "this document
became that document", and the dry run gives the counts the person accepted at Check. Without an accepted bridge
between two stages, the funnel compares them by customer and period only, and the text says that this is not evidence
that one became the other. No link is said that was not counted.

Names, SQL and counts the person accepted only; no row value in any answer. Unit-tested on the extended synthetic demo
(multi_system_demo.tables(products=True)); not run in Fabric.
"""
from __future__ import annotations

import os

from .dialects import DATABRICKS, Dialect

SWITCH = "KRUSGRAPH_CROSS_PRODUCTS"
_ON = {"1", "true", "yes", "on"}
PRODUCT_360 = "Customer 360"
PRODUCT_Q2C = "Quote to cash"
C360 = "customer_360"
STAGES = (("won", "q2c_won"), ("ordered", "q2c_ordered"), ("invoiced", "q2c_invoiced"))
PERIOD = "q2c_period"
TABLES = (C360, *(t for _, t in STAGES), PERIOD)

# The documents added as facts, by the master's system (cross_match.MASTERS "system"). Read only with the switch on.
EXTRA_FACTS = {
    "Dynamics 365 (Dataverse)": (("incident", ("customerid",)), ("invoice", ("customerid",))),
    "Salesforce": (("Order", ("AccountId",)), ("Case", ("AccountId",))),
    "SAP": (("VBRK", ("MANDT", "KUNAG")),),
    "Business Central": (("SALES_INVOICE_HEADER", ("SELL_TO_CUSTOMER_NO",)),),
}

LEARN_DV = ("Microsoft Learn, Dataverse table reference (dynamics365/developer/reference/entities/{t}), ms.date "
            "2026-09-18, read 27 December 2026")
# What each fact means for the two products, by (system, table in lower case). `amount`: the table's own amount column;
# `line_amount`: an expression over its lines' columns; `open` / `cancelled` / `won`: (column, values) read where named;
# `date`: the columns tried in order for the period. A column the rows do not have is left out and said.
FACTS = {
    ("Dynamics 365 (Dataverse)", "salesorder"): {
        "concept": "order", "amount": "totalamount", "currency": "transactioncurrencyid", "date": ("createdon", "datefulfilled"),
        "open": ("statecode", (0, 1)), "cancelled": ("statecode", (2,)),
        "where": LEARN_DV.format(t="salesorder") + ": statecode 0 Active, 1 Submitted, 2 Canceled, 3 Fulfilled, 4 Invoiced"},
    ("Dynamics 365 (Dataverse)", "invoice"): {
        "concept": "invoice", "amount": "totalamount", "currency": "transactioncurrencyid", "date": ("createdon",),
        "cancelled": ("statecode", (3,)),
        "where": LEARN_DV.format(t="invoice") + ": statecode 0 Active, 1 Closed (deprecated), 2 Paid, 3 Canceled"},
    ("Dynamics 365 (Dataverse)", "incident"): {
        "concept": "case", "date": ("createdon",), "open": ("statecode", (0,)),
        "where": LEARN_DV.format(t="incident") + ": statecode 0 Active, 1 Resolved, 2 Cancelled"},
    ("Salesforce", "opportunity"): {
        "concept": "opportunity", "amount": "Amount", "currency": "CurrencyIsoCode", "date": ("CloseDate",),
        "won": [("IsWon", (True,)), ("StageName", ("Closed Won",))],
        "where": ("the Salesforce pack (STAGE_NAME, IS_CLOSED and IS_WON say where the deal stands); IsWon is read when "
                  "the rows have it, else the stage named Closed Won, the name the demo uses (an org names its own stages)")},
    ("Salesforce", "order"): {
        "concept": "order", "amount": "TotalAmount", "currency": "CurrencyIsoCode", "date": ("EffectiveDate",),
        "where": "the Salesforce pack (ORDER: STATUS is Draft or Activated; TOTAL_AMOUNT the net total of its products)"},
    ("Salesforce", "case"): {
        "concept": "case", "date": ("CreatedDate",),
        "where": "the Salesforce pack (CASE); its status values were not read, so open cases are not counted for Salesforce"},
    ("Infor M3", "oohead"): {
        "concept": "order", "line_amount": "LNAM", "date": ("ORDT",),
        "where": "the demo's M3 names (docs/MULTI-SYSTEM-DEMO.md; not checked against Infor's documentation)"},
    ("Oracle E-Business Suite", "oe_order_headers_all"): {
        "concept": "order", "line_amount": "ORDERED_QUANTITY * UNIT_SELLING_PRICE", "date": ("ORDERED_DATE",),
        "where": "the demo's E-Business Suite names (docs/MULTI-SYSTEM-DEMO.md)"},
    ("SAP", "vbak"): {
        "concept": "order", "amount": "NETWR", "currency": "WAERK", "date": ("AUDAT", "ERDAT"),
        "where": "the SAP pack (VBAK: orders, quotations, contracts and returns share the table; AUART is not read, so all are counted)"},
    ("SAP", "vbrk"): {
        "concept": "invoice", "amount": "NETWR", "currency": "WAERK", "date": ("FKDAT", "ERDAT"),
        "where": "the SAP pack (VBRK: cancellations and credit memos are billing documents too; FKART is not read)"},
    ("Business Central", "sales_header"): {
        "concept": "order", "date": (),
        "where": "the Business Central pack (every kind of open sales document, told apart by DOCUMENT_TYPE; amounts are FlowFields, not exported)"},
    ("Business Central", "sales_invoice_header"): {
        "concept": "invoice", "date": (),
        "where": "the Business Central pack (amounts are FlowFields over the lines, not exported)"},
}
CONCEPT_WORDS = {"order": "orders", "invoice": "invoices", "case": "cases", "opportunity": "opportunities"}
STAGE_OF = {"won": "opportunity", "ordered": "order", "invoiced": "invoice"}
NOT_ADDED = ("No measure adds across systems: a CRM order and the ERP order made from it are one sale held twice, and "
             "the systems' currencies differ. Each measure is one system's table; compare them side by side.")
SAME_PERIOD = ("same customer and period: the two stages are compared by customer_key and month only, which is not "
               "evidence that one became the other")


def on(environ=None) -> bool:
    """KRUSGRAPH_CROSS_PRODUCTS: the two data products across systems. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def extend_masters(masters: tuple, environ=None) -> tuple:
    """cross_match's masters with this module's facts added (EXTRA_FACTS); as they are with the switch off."""
    if not on(environ):
        return masters
    from .service_desks import extra_facts               # SVC1: Zendesk tickets, only with KRUSGRAPH_SERVICE_DESKS too
    extra = {**EXTRA_FACTS, **extra_facts(environ)}
    return tuple({**m, "facts": tuple(m["facts"]) + extra[m["system"]]} if m["system"] in extra else m
                 for m in masters)


def meaning(system: str, table: str) -> dict:
    """FACTS for a fact table (dotted or bare name); concept order and nothing else for a table it does not name."""
    from .service_desks import meaning as service        # SVC1: Zendesk tickets (no Zendesk side without its switch)
    if (system, table.split(".", 1)[-1].lower()) == ("Fortnox", "invoices"):   # E2E1: a fact only with Fortnox payments on
        from .fortnox_payments import INVOICES
        return INVOICES
    return (FACTS.get((system, table.split(".", 1)[-1].lower())) or service(system, table)
            or {"concept": "order", "date": (), "where": ""})


def concept(fact: dict, system: str = "") -> str:
    """The concept of a re-keyed table (cross_match.facts_of's entry): order unless FACTS says otherwise. With the
    switch off no other table is a fact, so every header is an order, exactly as before."""
    return meaning(system, fact["table"])["concept"]


# ------------------------------------------------------------------------------------------------ the spec
def _col(cols: dict[str, str], name: str | None) -> str | None:
    return cols.get(name.lower()) if name else None


def _lit(text) -> str:
    return DATABRICKS.literal(text)


def _keytext(alias: str, cols: list[str], d: Dialect) -> str:
    from . import document_links as _DL
    return _DL._keytext(alias, [d.quote(c) for c in cols], d)


def _doc_key(schema: str, table: str, s) -> list[str] | None:
    """The document key the bridges write for this table (document_links.documents), or None."""
    from . import document_links as _DL
    for doc in _DL.documents(s).get(schema, []):
        if doc["table"].lower() == table.lower():
            return list(doc["key"])
    return None


def _in(expr: str, values: tuple) -> str:
    def v(x):
        return "TRUE" if x is True else "FALSE" if x is False else str(x) if isinstance(x, int) else _lit(x)
    return f"{expr} IN ({', '.join(v(x) for x in values)})"


def sources(sc: dict, s) -> list[dict]:
    """Per re-keyed header table of the shared customer (cross_match.build_spec's facts): its system, concept and the
    columns the products read, each found in the rows' columns or None ("not present"), in the facts' order."""
    from . import cross_match as _X
    sd = _X.sides(s)
    out = []
    facts = sc.get("facts") or {}
    for name, f in facts.items():
        if f["kind"] != "header":
            continue
        side = sd.get(f["schema"])
        if side is None or f["table"] not in s.tables:
            continue
        system = side["system"]
        m = meaning(system, f["table"])
        cols = {c.name.lower(): c.name for c in s[f["table"]].columns}
        line = None
        if m.get("line_amount"):
            ln = next(((n, x) for n, x in facts.items() if x["kind"] == "line" and x.get("header_fact") == name), None)
            if ln:
                lcols = {c.name.lower(): c.name for c in s[ln[1]["table"]].columns}
                parts = [p.strip() for p in m["line_amount"].split("*")]
                if all(p.lower() in lcols for p in parts):
                    line = {"fact": ln[0], "table": ln[1]["table"], "cols": list(ln[1]["cols"]),
                            "header_cols": list(ln[1]["header_cols"]), "expr": [lcols[p.lower()] for p in parts]}
        won = None
        for c, vals in m.get("won") or []:
            if _col(cols, c):
                won = (_col(cols, c), vals)
                break
        out.append({
            "fact": name, "schema": f["schema"], "table": f["table"], "system": system, "system_name": side["system_name"],
            "concept": m["concept"], "where": m["where"],
            "amount": _col(cols, m.get("amount")), "line": line, "currency": _col(cols, m.get("currency")),
            "open": (_col(cols, m["open"][0]), m["open"][1]) if m.get("open") and _col(cols, m["open"][0]) else None,
            "open_named": bool(m.get("open")),
            "cancelled": (_col(cols, m["cancelled"][0]), m["cancelled"][1]) if m.get("cancelled") and _col(cols, m["cancelled"][0]) else None,
            "won": won, "won_named": bool(m.get("won")),
            "date": next((_col(cols, c) for c in m.get("date", ()) if _col(cols, c)), None),
            "doc_key": _doc_key(f["schema"], f["table"], s)})
        ns = ((side.get("live") or {}).get(f["table"]) or {}).get("signed") or []
        signed = {c[: -len("_signed")]: c for c, _ in ns}
        if out[-1]["amount"] in signed:                          # DRAFTSUM1: SAP's credit postings as minus
            out[-1]["amount"] = signed[out[-1]["amount"]]
            out[-1]["where"] += "; the amount has credit postings as minus (VBTYP)"
    return out


def _amount_from(x: dict) -> str | None:
    if x["amount"]:
        return f"{x['table']}.{x['amount']}"
    if x["line"]:
        return f"{x['line']['table']}." + " * ".join(x["line"]["expr"])
    return None


def _from(x: dict, gold: str, d: Dialect) -> tuple[str, str]:
    """(FROM ... joins, the amount expression) of one fact: its own amount, or its lines' summed per header."""
    q = d.quote
    g = f"{q(gold)}.{q(x['fact'])} AS f"
    if x["amount"]:
        return g, f"f.{q(x['amount'])}"
    if x["line"]:
        ln = x["line"]
        keys = ", ".join(f"l.{q(c)} AS {q(f'k{i}')}" for i, c in enumerate(ln["cols"]))
        grp = ", ".join(f"l.{q(c)}" for c in ln["cols"])
        expr = " * ".join(f"l.{q(c)}" for c in ln["expr"])
        on = " AND ".join(f"a.{q(f'k{i}')} = f.{q(h)}" for i, h in enumerate(ln["header_cols"]))
        return (f"{g} LEFT JOIN (SELECT {keys}, SUM({expr}) AS amount FROM {q(gold)}.{q(ln['fact'])} AS l "
                f"GROUP BY {grp}) AS a ON {on}"), "a.amount"
    return g, "NULL"


def _where(x: dict, d: Dialect, extra: str = "") -> str:
    q = d.quote
    w = ["f.customer_key IS NOT NULL"]
    if x["cancelled"]:
        w.append(f"NOT ({_in('f.' + q(x['cancelled'][0]), x['cancelled'][1])})")
    if extra:
        w.append(extra)
    return " AND ".join(w)


# Typed NULLs, so a column that is empty in every branch of a UNION ALL still has a type Spark can sum or compare
NULL_TEXT, NULL_INT, NULL_AMOUNT = "CAST(NULL AS STRING)", "CAST(NULL AS BIGINT)", "CAST(NULL AS DECIMAL(38, 2))"


def _period(x: dict, d: Dialect) -> str:
    """YYYYMM from the date column, whether it is a date, a timestamp, YYYY-MM-DD or YYYYMMDD text; NULL without one."""
    if not x["date"]:
        return NULL_TEXT
    return f"substr(replace(CAST(f.{d.quote(x['date'])} AS STRING), '-', ''), 1, 6)"


def _currency(x: dict, d: Dialect) -> str:
    return f"CAST(f.{d.quote(x['currency'])} AS STRING)" if x["currency"] else NULL_TEXT


def c360_sql(src: list[dict], gold: str = "gold", d: Dialect = DATABRICKS) -> str | None:
    """gold.customer_360: one row per customer_key, system, table and currency of the orders, invoices and cases."""
    q = d.quote
    parts = []
    for x in src:
        if x["concept"] not in ("order", "invoice", "case"):
            continue
        frm, amount = _from(x, gold, d)
        open_ = (f"CASE WHEN {_in('f.' + q(x['open'][0]), x['open'][1])} THEN 1 ELSE 0 END" if x["open"] else NULL_INT)
        parts.append(f"SELECT f.customer_key, {_lit(x['schema'])} AS source_system, {_lit(x['table'])} AS source_table, "
                     f"{_lit(x['concept'])} AS concept, {_currency(x, d)} AS currency, {open_} AS open_, "
                     f"{amount if x['amount'] or x['line'] else NULL_AMOUNT} AS amount_, "
                     f"{_lit(_amount_from(x) or '')} AS amount_from FROM {frm} WHERE {_where(x, d)}")
    if not parts:
        return None
    n = d.count
    return (f"CREATE OR REPLACE TABLE {q(gold)}.{q(C360)} AS\n"
            f"SELECT customer_key, source_system, source_table, concept, currency, {n}(*) AS documents, "
            f"SUM(open_) AS open_documents, SUM(amount_) AS amount, amount_from\n"
            f"FROM (\n" + "\nUNION ALL\n".join(parts) + "\n) AS x\n"
            f"GROUP BY customer_key, source_system, source_table, concept, currency, amount_from")


def _row_links(dl: dict | None, gold: str, d: Dialect) -> dict[str, str]:
    """{dotted table: SELECT k, row_link, pairs} over the accepted bridges that reach the table (either side), one row
    per document key, so a document in several pairs is still one row."""
    q = d.quote
    n = d.count
    sides: dict[str, list[str]] = {}
    for name, link in zip((dl or {}).get("tables", []), (dl or {}).get("accepted", [])):
        for side in ("from", "to"):
            sides.setdefault(link[side]["table"], []).append(
                f"SELECT {side}_key AS k, {_lit(name)} AS via FROM {q(gold)}.{q(name)}")
    return {t: (f"SELECT k, MIN(via) AS row_link, {n}(*) AS pairs FROM (" + " UNION ALL ".join(v) + ") AS u GROUP BY k")
            for t, v in sides.items()}


def stage_sql(stage: str, src: list[dict], dl: dict | None, gold: str = "gold", d: Dialect = DATABRICKS) -> str | None:
    """gold.q2c_<stage>: one row per won opportunity, order or invoice, re-keyed, with its period, document key,
    currency and amount, and (ordered, invoiced) the accepted bridge that reaches it."""
    q = d.quote
    table = dict(STAGES)[stage]
    links = _row_links(dl, gold, d) if stage != "won" else {}
    parts = []
    for x in src:
        if x["concept"] != STAGE_OF[stage]:
            continue
        if stage == "won" and not x["won"]:
            continue
        frm, amount = _from(x, gold, d)
        key = _keytext("f", x["doc_key"], d) if x["doc_key"] else NULL_TEXT
        extra = _in("f." + q(x["won"][0]), x["won"][1]) if stage == "won" else ""
        cols = ""
        if stage != "won":
            if x["doc_key"] and x["table"] in links:
                frm += f" LEFT JOIN ({links[x['table']]}) AS r ON r.k = {key}"
                cols = ", r.row_link, r.pairs"
            else:
                cols = f", {NULL_TEXT} AS row_link, {NULL_INT} AS pairs"
        parts.append(f"SELECT f.customer_key, {_period(x, d)} AS period, {_lit(x['schema'])} AS source_system, "
                     f"{_lit(x['table'])} AS source_table, {key} AS document_key, {_currency(x, d)} AS currency, "
                     f"{amount if x['amount'] or x['line'] else NULL_AMOUNT} AS amount{cols} FROM {frm} WHERE {_where(x, d, extra)}")
    if not parts:
        return None
    return f"CREATE OR REPLACE TABLE {q(gold)}.{q(table)} AS\n" + "\nUNION ALL\n".join(parts)


def period_sql(stages: list[str], gold: str = "gold", d: Dialect = DATABRICKS) -> str:
    q = d.quote
    u = " UNION ".join(f"SELECT period FROM {q(gold)}.{q(dict(STAGES)[s])} WHERE period IS NOT NULL" for s in stages)
    return f"CREATE OR REPLACE TABLE {q(gold)}.{q(PERIOD)} AS\nSELECT DISTINCT period FROM ({u}) AS p"


def checks(src: list[dict], built: list[str], gold: str = "gold", d: Dialect = DATABRICKS) -> list[list[str]]:
    """[label, SQL counting what breaks it], run by the gold notebook after the build (above 0 fails the run): no
    product table holds more documents of a table than its re-keyed table has, and a period is one row."""
    q = d.quote
    n = d.count
    g = lambda t: f"{q(gold)}.{q(t)}"
    out = []
    if C360 in built:
        for x in src:
            if x["concept"] in ("order", "invoice", "case"):
                out.append([f"customer_360 counts more {x['table']} rows than {x['fact']} has",
                            f"SELECT CASE WHEN (SELECT COALESCE(SUM(documents), 0) FROM {g(C360)} WHERE source_table = "
                            f"{_lit(x['table'])}) > (SELECT {n}(*) FROM {g(x['fact'])}) THEN 1 ELSE 0 END AS broken"])
    for stage, table in STAGES:
        if table not in built:
            continue
        for x in src:
            if x["concept"] == STAGE_OF[stage] and (stage != "won" or x["won"]):
                out.append([f"{table} has more {x['table']} rows than {x['fact']}",
                            f"SELECT CASE WHEN (SELECT {n}(*) FROM {g(table)} WHERE source_table = {_lit(x['table'])}) > "
                            f"(SELECT {n}(*) FROM {g(x['fact'])}) THEN 1 ELSE 0 END AS broken"])
    if PERIOD in built:
        out.append(["a period is more than one row of q2c_period",
                    f"SELECT {n}(*) - {n}(DISTINCT period) AS broken FROM {g(PERIOD)}"])
    return out


def build_spec(sc: dict | None, dl: dict | None, s, gold: str = "gold") -> dict | None:
    """What the gold notebook builds for the two products, as data: the statements (after the shared customer and the
    bridges), the checks, the tables per product, the measures' inputs and the words of the dry run. None without a
    shared customer (no accepted customer link: nothing is built) or without a fact the products read."""
    if not sc:
        return None
    src = sources(sc, s)
    st = []
    c = c360_sql(src, gold)
    if c:
        st.append([C360, c])
    stages = []
    for stage, table in STAGES:
        sql = stage_sql(stage, src, dl, gold)
        if sql:
            st.append([table, sql])
            stages.append(stage)
    if stages:
        st.append([PERIOD, period_sql(stages, gold)])
    if not st:
        return None
    built = [n for n, _ in st]
    return {"statements": st, "checks": checks(src, built, gold), "gold_schema": gold, "tables": built,
            "sources": src, "stages": stages, "systems": list(sc.get("systems", [])), "names": dict(sc.get("names") or {}),
            "bridges": [{"table": name, "id": link.get("id"), "from": dict(link["from"]), "to": dict(link["to"])}
                        for name, link in zip((dl or {}).get("tables", []), (dl or {}).get("accepted", []))],
            "products": {PRODUCT_360: [t for t in built if t == C360],
                         PRODUCT_Q2C: [t for t in built if t != C360]}}


# ------------------------------------------------------------------------------------------------ the words
def _pl(word: str, n: int) -> str:
    return word if n == 1 else CONCEPT_WORDS.get(word, word + "s")


def _who(x: dict) -> str:
    return f"{x['system_name']} {x['table'].split('.', 1)[-1]}"


def _and(words: list[str]) -> str:
    words = [w for w in words if w]
    return "" if not words else words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def not_added(spec: dict) -> list[str]:
    """The measures that must not be added across systems, by concept, naming each system's table."""
    out = []
    for concept_, what in (("order", "sales and open orders"), ("invoice", "invoiced"), ("case", "cases and open cases"),
                           ("opportunity", "won")):
        tabs = [_who(x) for x in spec["sources"] if x["concept"] == concept_ and (concept_ != "opportunity" or x["won"])]
        if len(tabs) > 1:
            out.append(f"{what.capitalize()}: {_and(tabs)} are separate measures, never one total")
        elif tabs:
            out.append(f"{what.capitalize()}: {tabs[0]} only")
    return out


def _link_said(b: dict, counts: dict | None) -> str:
    fs, ts = b["from"], b["to"]
    k = counts or {}
    n = k.get("rows_single")
    of = k.get("source_filled")
    counted = (f"; at Check {n} of {of} filled {fs['table']} rows found exactly one {ts['table']}" if n is not None and of is not None
               else "; counted at Check")
    a = f"{fs.get('system_name') or fs['schema']} {fs.get('concept', 'document')}"
    z = f"{ts.get('system_name') or ts['schema']} {ts.get('concept', 'document')}"
    return (f"Row link (this {a} became this {z}): gold.{b['table']}, "
            f"{fs['table']} -> {ts['table']}, accepted in Decide{counted}.")


def said(spec: dict, link_counts: dict[str, dict] | None = None) -> dict:
    """The dry run's words for the two products: what each table holds, what is not added, and per pair of funnel
    stages either the accepted bridge (row link, with the counts the person accepted) or "same customer and period"."""
    g = spec["gold_schema"]
    src = spec["sources"]
    by = lambda c: [x for x in src if x["concept"] == c]
    lines_360 = []
    if C360 in spec["tables"]:
        lines_360.append(f"{g}.customer_360: one row per customer, system, table and currency; documents, open documents "
                         "where the table has a status column that was read, and amount.")
        for c, word in (("order", "Sales and open orders"), ("invoice", "Invoiced"), ("case", "Cases and open cases")):
            xs = by(c)
            if not xs:
                lines_360.append(f"{word}: not present (no {c} table re-keyed to the shared customer).")
                continue
            bits = []
            for x in xs:
                a = _amount_from(x)
                o = (f"open where {x['open'][0]} is {', '.join(str(v) for v in x['open'][1])}" if x["open"]
                     else "open not counted" + (" (its status column is not in the rows)" if x["open_named"] else ""))
                bits.append(f"{_who(x)} ({'amount ' + a if a and c != 'case' else 'no amount' if c != 'case' else 'count'}"
                            + (f"; {o}" if c != "invoice" else "") + ")")
            lines_360.append(f"{word}: " + "; ".join(bits) + ".")
    lines_q2c = []
    if spec["stages"]:
        for stage, table in STAGES:
            xs = [x for x in by(STAGE_OF[stage]) if stage != "won" or x["won"]]
            if stage in spec["stages"]:
                lines_q2c.append(f"{g}.{table}: " + "; ".join(
                    _who(x) + (f" where {x['won'][0]} is {x['won'][1][0]}" if stage == "won" else "")
                    + (f", period from {x['date']}" if x["date"] else ", no date column (no period)") for x in xs) + ".")
            else:
                lines_q2c.append(f"{stage.capitalize()}: not present.")
        lines_q2c.append(f"Shared dimensions: {g}.dim_customer and {g}.q2c_period (year and month).")
    in_funnel = {x["table"]: s for s, _ in STAGES for x in by(STAGE_OF[s])}
    links, linked_pairs = [], set()
    for b in spec["bridges"]:
        a, z = in_funnel.get(b["from"]["table"]), in_funnel.get(b["to"]["table"])
        if not a and not z:
            continue
        links.append(_link_said(b, (link_counts or {}).get(b["table"])))
        if a and z:
            linked_pairs.add((a, z))
    pairs = [("won", "ordered"), ("ordered", "invoiced")]
    same = [f"{a} -> {z}" for a, z in pairs if a in spec["stages"] and z in spec["stages"]
            and (a, z) not in linked_pairs]
    if not links:
        links.append("No row link: no accepted document link reaches a stage of the funnel.")
    return {"customer_360": lines_360, "quote_to_cash": lines_q2c, "row_links": links,
            "same_customer_and_period": ([f"{p}: {SAME_PERIOD}." for p in same]),
            "not_added": not_added(spec), "rule": NOT_ADDED,
            "line": (f"Data products across systems: {PRODUCT_360} ({', '.join(spec['products'][PRODUCT_360]) or 'nothing'}) and "
                     f"{PRODUCT_Q2C} ({', '.join(spec['products'][PRODUCT_Q2C]) or 'nothing'}) in {g}, from the re-keyed "
                     "tables only. " + NOT_ADDED)}


def dry_run(matches: list[dict] | None, links: list[dict] | None, s, gold: str = "gold") -> dict | None:
    """The build's word on the two products, from the review's accepted links only. None with the switch off; nothing
    built without an accepted customer link."""
    if not on():
        return None
    from . import cross_match as _X, document_links as _DL
    acc = _X.accepted(matches or [])
    if not acc:
        return {"built": [], "line": ("Data products across systems: nothing is built, because no customer link is accepted. "
                                      "Each system stays apart.")}
    sc = _X.build_spec(acc, s, gold)
    dacc = _DL.accepted(links or [])
    dl = _DL.build_spec(dacc, gold) if dacc else None
    spec = build_spec(sc, dl, s, gold)
    if not spec:
        return {"built": [], "line": "Data products across systems: no order, invoice or case table is re-keyed, so nothing is built."}
    counts = {}
    if dl:
        for name, m in zip(dl["tables"], dacc):
            counts[name] = m.get("counts") or {}
    out = said(spec, counts)
    return {"built": list(spec["tables"]), "builds": [f"{gold}.{t}" for t in spec["tables"]],
            "gold_sql": dict(spec["statements"]), "checks": [c[0] for c in spec["checks"]], **out}


# ------------------------------------------------------------------------------------------------ the model on gold
def _dax_t(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _c1_one(c1: dict | None, x: dict) -> bool | None:
    """True when rule C1 counted exactly one currency in the list for the table's currency column; False when it counted
    another number or values outside the list; None when C1 did not count it."""
    if not c1 or not x["currency"]:
        return None
    from .multi_schema import flat
    got = c1.get(f"{flat(x['table'])}.{x['currency']}") or c1.get(f"{x['table']}.{x['currency']}")
    if got is None:
        return None
    return got["currencies"] == 1 and not got["outside_rows"]


def _sum(table: str, column: str, filt: str, x: dict, c1: dict | None) -> tuple[str, str]:
    base = f"CALCULATE(SUM({_dax_t(table)}[{column}]), {filt})"
    if not x["currency"]:
        return base, "no currency column in the rows, so the amount is summed as it is"
    one = _c1_one(c1, x)
    if one:
        return base, f"rule C1 counted one currency in {x['table']}.{x['currency']}, so the sum stays within one currency"
    why = ("rule C1 counted more than one currency, or a value outside ISO 4217" if one is False
           else "the currency was not counted by rule C1")
    return (f"IF(HASONEVALUE({_dax_t(table)}[currency]), {base})",
            f"{why} in {x['table']}.{x['currency']}: currencies are not added up, so the measure has a value only where "
            "the rows in the filter share one currency (HASONEVALUE); put the currency on the visual")


def measures(spec: dict, c1: dict | None = None) -> list[dict]:
    """The measures of the two products: one per system's table and quantity, never one across systems. Counts are
    COUNTROWS or SUM(documents); amounts follow rule C1 (`c1`: code_lists.currencies of the validation, only with
    KRUSGRAPH_CODE_LISTS)."""
    from .semantic_model import DECIMAL, WHOLE
    out = []
    for x in spec["sources"]:
        who = _who(x)
        f = f"{_dax_t(C360)}[source_table] = \"{x['table']}\""
        if C360 in spec["tables"] and x["concept"] in ("order", "invoice", "case"):
            word = {"order": "Orders", "invoice": "Invoices", "case": "Cases"}[x["concept"]]
            out.append({"table": C360, "name": f"{word} ({who})", "format": WHOLE,
                        "expression": f"CALCULATE(SUM({_dax_t(C360)}[documents]), {f})",
                        "why": f"the {_pl(x['concept'], 2)} of {who} per customer; {x['where']}"})
            if x["open"]:
                out.append({"table": C360, "name": f"Open {word.lower()} ({who})", "format": WHOLE,
                            "expression": f"CALCULATE(SUM({_dax_t(C360)}[open_documents]), {f})",
                            "why": f"{x['open'][0]} in {', '.join(str(v) for v in x['open'][1])}; {x['where']}"})
            if x["concept"] != "case" and (x["amount"] or x["line"]):
                expr, why = _sum(C360, "amount", f, x, c1)
                out.append({"table": C360, "name": f"{'Sales' if x['concept'] == 'order' else 'Invoiced'} ({who})", "format": DECIMAL,
                            "expression": expr, "why": f"{_amount_from(x)}; {why}"})
    for stage, table in STAGES:
        if table not in spec["tables"]:
            continue
        for x in spec["sources"]:
            if x["concept"] != STAGE_OF[stage] or (stage == "won" and not x["won"]):
                continue
            who = _who(x)
            f = f"{_dax_t(table)}[source_table] = \"{x['table']}\""
            out.append({"table": table, "name": f"{stage.capitalize()} count ({who})", "format": WHOLE,
                        "expression": f"CALCULATE(COUNTROWS({_dax_t(table)}), {f})",
                        "why": f"one row per {x['concept']} of {who}; a funnel stage, its own fact"})
            if x["amount"] or x["line"]:
                expr, why = _sum(table, "amount", f, x, c1)
                out.append({"table": table, "name": f"{stage.capitalize()} amount ({who})", "format": DECIMAL,
                            "expression": expr, "why": f"{_amount_from(x)}; {why}"})
            if stage != "won" and any(x["table"] in (b["from"]["table"], b["to"]["table"]) for b in spec["bridges"]):
                out.append({"table": table, "name": f"{stage.capitalize()} with a row link ({who})", "format": WHOLE,
                            "expression": f"CALCULATE(COUNTROWS({_dax_t(table)}), {f}, NOT ISBLANK({_dax_t(table)}[row_link]))",
                            "why": "the documents an accepted document link's bridge reaches (a row link, counted in the rows "
                                   "by the gold notebook); the others are compared by customer and period only"})
    return out


COLUMNS = {
    C360: [("customer_key", "bigint"), ("source_system", "nvarchar"), ("source_table", "nvarchar"), ("concept", "nvarchar"),
           ("currency", "nvarchar"), ("documents", "bigint"), ("open_documents", "bigint"), ("amount", "decimal"),
           ("amount_from", "nvarchar")],
    PERIOD: [("period", "nvarchar")],
}
STAGE_COLUMNS = [("customer_key", "bigint"), ("period", "nvarchar"), ("source_system", "nvarchar"),
                 ("source_table", "nvarchar"), ("document_key", "nvarchar"), ("currency", "nvarchar"), ("amount", "decimal")]


def columns(table: str) -> list[tuple[str, str]]:
    if table in COLUMNS:
        return COLUMNS[table]
    return STAGE_COLUMNS + ([] if table == "q2c_won" else [("row_link", "nvarchar"), ("pairs", "bigint")])


def model_tables(spec: dict | None, tables: dict, kinds: dict, keys: dict, rels: list, gschema: str,
                 c1: dict | None = None) -> dict | None:
    """The two products in the model on gold (semantic_model.gold_model): customer_360 and the three stage facts
    related to dim_customer on customer_key, the stage facts to q2c_period on period; q2c_period a dimension. Every
    column summarizeBy none: only the measures here sum, each per system. The relationships are returned, not added to
    `rels`: several facts on two shared dimensions are no ambiguity under Power BI's filter rule (graphs.FilterPaths),
    which the model applies to them, where the undirected forest of the other relationships would cut one. None without
    a spec or without dim_customer in the model."""
    if not spec or "dim_customer" not in tables:
        return None
    from .infer import Relationship
    from .schema import Column, Table
    names = []
    for t in spec["tables"]:
        if t in tables:
            continue
        tables[t] = Table(t, [Column(c, ty) for c, ty in columns(t)], schema=gschema)
        kinds[t] = "dimension" if t == PERIOD else "fact"
        if t == PERIOD:
            keys[t] = (["period"], "XDP1")
        names.append(t)
    own = []                    # written by semantic_model._product_relationships under Power BI's filter rule, not the forest
    for t in names:
        if kinds[t] != "fact":
            continue
        own.append(Relationship(t, ["customer_key"], "dim_customer", ["customer_key"], "XDP1",
                                note="the shared customer key, from the links the person accepted"))
        if t != C360 and PERIOD in names:
            own.append(Relationship(t, ["period"], PERIOD, ["period"], "XDP1", note="year and month of the document"))
    product_of = {t: (PRODUCT_360 if t == C360 else PRODUCT_Q2C) for t in names}
    return {"tables": names, "product_of": product_of, "measures": measures(spec, c1), "relationships": own,
            "products": [{"name": p, "tables": [t for t in names if product_of[t] == p]} for p in (PRODUCT_360, PRODUCT_Q2C)
                         if any(product_of[t] == p for t in names)],
            "said": (f"{PRODUCT_360} and {PRODUCT_Q2C} across systems: {', '.join(names)}, each fact related to dim_customer "
                     "(the stage facts also to q2c_period); every measure is one system's table. " + NOT_ADDED)}


# ------------------------------------------------------------------------------------------------ the data agent
def agent_text(spec: dict | None, link_counts: dict[str, dict] | None = None) -> str:
    """The data agent's instructions for the two products: the tables, the measures that must not be added across
    systems, and what is a row link and what is the same customer and period. '' without a spec."""
    if not spec:
        return ""
    w = said(spec, link_counts)
    g = spec["gold_schema"]
    lines = ["## Data products across systems",
             f"Customer 360 is {g}.customer_360 (one row per customer_key, source_system, source_table and currency). "
             f"Quote to cash is {', '.join(f'{g}.{t}' for _, t in STAGES if t in spec['tables'])}, each its own fact, "
             f"joined to {g}.dim_customer on customer_key and to {g}.q2c_period on period.",
             "### Never add across systems",
             NOT_ADDED + " Never SUM amount or documents over two source_system values in one number; group by "
             "source_system and source_table, and by currency when you sum an amount.",
             *[f"- {x}." for x in w["not_added"]],
             "### Row link or same customer and period",
             "Say \"this opportunity became this order\" (a row link) only for a document whose row_link column is filled: "
             "an accepted document link's bridge reaches it. Otherwise say only \"same customer and period\", never that one "
             "document became another.",
             *[f"- {x}" for x in w["row_links"]],
             *[f"- {x}" for x in w["same_customer_and_period"]]]
    return "\n".join(lines)
