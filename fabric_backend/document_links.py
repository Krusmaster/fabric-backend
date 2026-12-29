"""DL1 (docs/XSYS1-DESIGN.md section 3.4, rules D0 and D1): links between the documents of two systems, such as a won
Salesforce opportunity or order and the Infor M3 or SAP order it became, found by name, counted on the rows, and built
only after a person accepts them, as a bridge table in gold. Designed for a plan over several schemas of one item
(`sfdc+m3`), tested on synthetic rows (multi_system_demo.py and tests/test_dl1_document_links.py).

cross_match.py links the customer masters of several systems (M0 to M2) and cross_links.py the ordinary foreign keys
that cross two schemas (X2 to X4). Neither links one document to another: an opportunity and an ERP order are related
only if an integration or a person wrote one system's number into the other. This module proposes those columns, counts
them, and leaves the decision to the person.

**Which tables.** The document headers of each schema, recognised by table and key column names (DOCUMENTS): Salesforce
`Opportunity`, `Order`, `Quote`; Dataverse `opportunity`, `salesorder`, `quote`, `invoice`; Infor M3 `OOHEAD`; SAP `VBAK`
and `VBRK`; Oracle E-Business Suite `OE_ORDER_HEADERS_ALL`. Each has a key, the number another system would write (its
document number, or the key itself for an opportunity, which has no number) and, for an ERP, its company or client
column. A schema with no document header takes no part.

**Per company (round XL2).** A candidate whose target has a company or client column (M3 `CONO`, SAP `MANDT`, an
E-Business Suite `ORG_ID`) is counted per company as well, in one more statement (company_sql): per company, its
numbers, the source values and rows that find a document there and how many of those find exactly one document in all.
A company with MIN_DISTINCT or more values found there and a share below HOLDS takes Accept away even when the total
holds (COMPANY_RULE, confirmed by the owner in chat, 21 December 2026); a company with fewer values is listed
and does not decide. A company is named by its rank ("CONO company 2"), never by its code.

**The rules** (no AI, no fuzzy matching; a fixed normalisation, then equality):

| Rule | Candidate | Compared after |
|---|---|---|
| D0 declared | a column of a document header whose name names another system and a document word (`M3_Order_No__c` on `Opportunity` -> M3 `OOHEAD.ORNO`; `SAP_Order__c` -> SAP `VBAK.VBELN`); with the word `id`, a CRM target's key (`SF_Opportunity_Id` -> `Opportunity.Id`) | S1 (trimmed, upper case, leading zeros removed); an id: trimmed only |
| D1 reference field | a standard field made for the other party's number (REFERENCE_FIELDS): Salesforce `Order.OrderReferenceNumber` and `Order.PoNumber` -> each ERP order header's number; M3 `OOHEAD.CUOR` and SAP `VBAK.BSTNK` -> Salesforce `Order.OrderNumber` and `Quote.QuoteNumber` | S1 |

D2 (two documents of one shared customer) is not a row link and is not built here: cross_match.py's shared customer
answers "won, ordered and invoiced per customer and period" over shared dimensions, never "this opportunity became this
order".

**The counts.** One statement per candidate on the one connection, counts only: the source rows, those with a value,
the distinct values, how many values and rows find exactly one target document, how many find more than one (ambiguous),
the target rows, its numbers per company and the numbers held by more than one row within one company, and how the
pairs pair (one-to-one, many-to-one, one-to-many, many-to-many). At most MAX_COUNTED statements per Check.

**What is offered** (HOLDS, MIN_DISTINCT; the bar of the design, confirmed by the owner in chat, 21 December 2026): Accept is offered
only when at least 95 % of the distinct values and 95 % of the filled rows find exactly one target document, the target
number is unique within its company, and the column holds at least 10 distinct values (two systems' order numbers
overlap by chance far more easily than VAT ids do). A value that finds two or more target documents (the same number
in two companies) is ambiguous: counted, said on the card, never linked, and it does not count towards the bar. One
column that holds against two target tables is offered for neither. Below the bar a candidate is a finding with its
counts. Nothing is accepted by a rule.

**What Accept builds.** Never a relationship of the plan and never a join between two facts: the accepted link becomes
a bridge table `gold.link_<a>_<b>` (`gold.link_opportunity_order`; with the schemas in the name when two links would
share one, `link_sfdc_order_m3_order`) with one row per pair of documents, the key columns of each side (`from_<col>`,
`to_<col>`), each side's key as one text (`from_key`, `to_key`), the systems, the tables, the rule and the column
names. No amount, quantity or other measure column is in it, and a source document is in it at most once (a row that
finds more than one target is left out), so summing a source document's amount per target document never repeats a
row. The target's amount summed per source document would repeat a target that several sources point at: measures stay
on their own fact, and the bridge is not added to the semantic model in this round (`model_note`). The gold notebook
builds the bridge after the views and fails its run when a check counts anything (`checks`).
"""
from __future__ import annotations

from .combine import _words
from .dialects import DATABRICKS, TSQL, Dialect
from .schema import Schema

PREFIX = "dlink:"
# The bar of docs/XSYS1-DESIGN.md section 3.4, confirmed by the owner in chat, 21 December 2026 (question 4 of that document):
# change it here only, every word and test reads these names.
HOLDS = 0.95                       # share of the distinct values and of the filled rows that find exactly one document
MIN_DISTINCT = 10                  # distinct values a column must hold before a link is offered
MAX_COUNTED = 20                   # statements per Check; the rest are named "not counted"
D0, D1 = "D0", "D1"
RULES = (D0, D1)
RULE_NAMES = {D0: "declared", D1: "reference field"}
KINDS = ("crm", "erp", "payment")      # what a document header's system is; a reference field names one of these, or a system
NORMS = {"S1": "trimmed, upper case, leading zeros removed", "ID": "trimmed, compared as it is"}
WORDING = ("A link between two systems' documents is found by a column that holds the other system's number, counted on "
           "the rows; you decide. A link that holds for 95 % or more, with 10 or more values and a unique number, can be "
           "accepted and is built as a bridge table; no amount is summed across it.")

# The document headers by system. `number` is what another system writes (an opportunity has no number: its key);
# `company` the column a number is unique within (M3's company, SAP's client, an E-Business Suite operating unit).
# `rows` (column, value): the rows that are documents, where the table holds other rows too (Adyen's events).
# Names case-insensitive; a table is taken only when its key and number columns are all there.
DOCUMENTS = (
    {"system": "salesforce", "name": "Salesforce", "words": ("sfdc", "salesforce", "sf"), "kind": "crm",
     "table": "Opportunity", "key": ("Id",), "number": "Id", "concept": "opportunity"},
    {"system": "salesforce", "name": "Salesforce", "words": ("sfdc", "salesforce", "sf"), "kind": "crm",
     "table": "Order", "key": ("Id",), "number": "OrderNumber", "concept": "order"},
    {"system": "salesforce", "name": "Salesforce", "words": ("sfdc", "salesforce", "sf"), "kind": "crm",
     "table": "Quote", "key": ("Id",), "number": "QuoteNumber", "concept": "quote"},
    {"system": "dataverse", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse", "crm"), "kind": "crm",
     "table": "opportunity", "key": ("opportunityid",), "number": "opportunityid", "concept": "opportunity"},
    {"system": "dataverse", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse", "crm"), "kind": "crm",
     "table": "salesorder", "key": ("salesorderid",), "number": "ordernumber", "concept": "order"},
    {"system": "dataverse", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse", "crm"), "kind": "crm",
     "table": "quote", "key": ("quoteid",), "number": "quotenumber", "concept": "quote"},
    {"system": "dataverse", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse", "crm"), "kind": "crm",
     "table": "invoice", "key": ("invoiceid",), "number": "invoicenumber", "concept": "invoice"},
    {"system": "m3", "name": "Infor M3", "words": ("m3",), "kind": "erp",
     "table": "OOHEAD", "key": ("CONO", "ORNO"), "number": "ORNO", "company": "CONO", "concept": "order"},
    {"system": "sap", "name": "SAP", "words": ("sap",), "kind": "erp",
     "table": "VBAK", "key": ("MANDT", "VBELN"), "number": "VBELN", "company": "MANDT", "concept": "order"},
    {"system": "sap", "name": "SAP", "words": ("sap",), "kind": "erp",
     "table": "VBRK", "key": ("MANDT", "VBELN"), "number": "VBELN", "company": "MANDT", "concept": "invoice"},
    {"system": "ebs", "name": "Oracle E-Business Suite", "words": ("ebs", "oracle"), "kind": "erp",
     "table": "OE_ORDER_HEADERS_ALL", "key": ("HEADER_ID",), "number": "ORDER_NUMBER", "company": "ORG_ID",
     "concept": "order"},
)

# D1: the standard fields made for the other party's number, and what they are compared with: (kind of system,
# concepts). The Salesforce fields are in the PK1 reference; the M3 and SAP fields are from general knowledge, not
# checked against a live system (docs/XSYS1-DESIGN.md section 3.4). No E-Business Suite field is named by the design.
# Dataverse (round XL2, read 21 December 2026 on Microsoft Learn, ms.date 2026-09-18 on each page):
#   https://learn.microsoft.com/en-us/dynamics365/developer/reference/entities/salesorder
#   https://learn.microsoft.com/en-us/dynamics365/developer/reference/entities/quote
#   https://learn.microsoft.com/en-us/dynamics365/developer/reference/entities/invoice
#   https://learn.microsoft.com/en-us/dynamics365/developer/reference/entities/opportunity
# None of the four tables has a standard column for another party's number (no purchase order or external reference
# column is listed). ordernumber, quotenumber and invoicenumber are Dataverse's own numbers ("for customer reference",
# not modifiable): the `number` of DOCUMENTS above, what another system would write, never a D1 source.
# lastbackofficesubmit (salesorder, invoice) is the date the document was last sent to an accounting or ERP system: a
# date, not a number. So no Dataverse field is read here; a customer's own column (`new_erpordernumber`) is D0's.
REFERENCE_FIELDS = (
    {"system": "salesforce", "table": "Order", "column": "OrderReferenceNumber", "to": ("erp", ("order",))},
    {"system": "salesforce", "table": "Order", "column": "PoNumber", "to": ("erp", ("order",))},
    {"system": "m3", "table": "OOHEAD", "column": "CUOR", "to": ("salesforce", ("order", "quote"))},
    {"system": "sap", "table": "VBAK", "column": "BSTNK", "to": ("salesforce", ("order", "quote"))},
)

# D0: the words in a column name that say which document it holds.
DOC_WORDS = {"order": "order", "orders": "order", "salesorder": "order", "so": "order",
             "quote": "quote", "quotation": "quote",
             "invoice": "invoice", "billing": "invoice",
             "opportunity": "opportunity", "opp": "opportunity", "oppty": "opportunity", "deal": "opportunity"}


# ------------------------------------------------------------------------------------------------ the documents
def _part(name: str) -> str:
    return name.split(".", 1)[0] if "." in name else ""


def _cols(t) -> dict[str, str]:
    from .prefixed_names import plain                              # LEFT1: KNA1~KUNNR in KNA1 is KUNNR
    return {plain(t.name, c.name).lower(): c.name for c in t.columns}


def documents(s: Schema) -> dict[str, list[dict]]:
    """{schema: [document header]} for each schema of a combined plan, in the plan's order. A document carries its
    table, key, number, company column, concept and the system it belongs to."""
    from .multi_schema import parts
    by_schema: dict[str, dict[str, object]] = {}
    for t in s:
        part = _part(t.name)
        if part:
            by_schema.setdefault(part, {})[t.name.split(".", 1)[1].lower()] = t
    from .card_masters import documents as _documents
    out: dict[str, list[dict]] = {}
    for part, tables in by_schema.items():
        found = []
        for d in _documents():              # DOCUMENTS; with KRUSGRAPH_CARD_MASTERS also Business Central's (XSRC1)
            t = tables.get(d["table"].lower())
            if t is None:
                continue
            cols = _cols(t)
            need = (*d["key"], d["number"], *d.get("require", ()), *((d["company"],) if d.get("company") else ()))
            if not all(c.lower() in cols for c in need):
                continue
            found.append({"schema": part, "system": d["system"], "system_name": d["name"], "kind": d["kind"],
                          "words": sorted({w for w in (_words(part) + list(d["words"])) if len(w) >= 2}),
                          "table": t.name, "key": [cols[k.lower()] for k in d["key"]], "number": cols[d["number"].lower()],
                          "company": cols[d["company"].lower()] if d.get("company") else None, "concept": d["concept"],
                          "columns": [c.name for c in t.columns],
                          **({"rows": [cols[d["rows"][0].lower()], d["rows"][1]]} if d.get("rows") else {})})
        if found:
            out[part] = found
    rank = {x.lower(): i for i, x in enumerate(parts(s.schema))}
    return dict(sorted(out.items(), key=lambda kv: (rank.get(kv[0].lower(), len(rank)), list(out).index(kv[0]))))


def _end(doc: dict, column: str) -> dict:
    return {"schema": doc["schema"], "system": doc["system"], "system_name": doc["system_name"], "table": doc["table"],
            "concept": doc["concept"], "key": list(doc["key"]), "company": doc["company"], "column": column,
            **({"rows": list(doc["rows"])} if doc.get("rows") else {})}


def link_id(source: str, col: str, target: str, tcol: str) -> str:
    return f"{PREFIX}{source}.{col}>{target}.{tcol}"


def _cand(rule: str, a: dict, col: str, b: dict, tcol: str, norm: str, why: str) -> dict:
    return {"id": link_id(a["table"], col, b["table"], tcol), "type": "document_link", "rule": rule,
            "rule_name": RULE_NAMES[rule], "norm": norm, "norm_words": NORMS[norm], "why": why,
            "from": _end(a, col), "to": _end(b, tcol)}


def _reference(doc: dict, column: str) -> dict | None:
    from .source_cards3 import reference_fields          # SYS5: a payment provider's id and the merchant's reference, switch on
    for r in reference_fields(REFERENCE_FIELDS):
        if r["system"] == doc["system"] and r["table"].lower() == doc["table"].split(".", 1)[1].lower() \
                and r["column"].lower() == column.lower():
            return r
    return None


def candidates(s: Schema, docs: dict[str, list[dict]] | None = None) -> list[dict]:
    """Every D0 and D1 candidate between the document headers of two schemas (names only; nothing counted), D0 first.
    A plan over one schema, or with document headers in fewer than two schemas, has none."""
    from .multi_schema import is_multi
    if not is_multi(s.schema):
        return []
    dm = docs if docs is not None else documents(s)
    if len(dm) < 2:
        return []
    out: list[dict] = []
    for a_schema, a_docs in dm.items():
        for a in a_docs:
            own = {c.lower() for c in a["key"]} | {a["number"].lower()} | ({a["company"].lower()} if a["company"] else set())
            for col in a["columns"]:
                if col.lower() in own:
                    continue
                ref = _reference(a, col)
                for b_schema, b_docs in dm.items():
                    if b_schema == a_schema:
                        continue
                    for b in b_docs:
                        if b["system"] == a["system"]:
                            continue
                        if ref is not None:
                            kind, concepts = ref["to"]
                            if (kind in KINDS and b["kind"] != kind) or (kind not in KINDS and b["system"] != kind) \
                                    or b["concept"] not in concepts:
                                continue
                            out.append(_cand(D1, a, col, b, b["number"], ref.get("norm", "S1"),
                                             f"{col} is {a['system_name']}'s field for the other party's number; compared with "
                                             f"{b['system_name']}'s {b['concept']} number"))
                            continue
                        words = set(_words(col))
                        if not words & set(b["words"]):
                            continue
                        concepts = {DOC_WORDS[w] for w in words if w in DOC_WORDS}
                        if b["concept"] not in concepts:
                            continue
                        by_id = "id" in words and b["kind"] == "crm" and len(b["key"]) == 1
                        tcol = b["key"][0] if by_id else b["number"]
                        norm = "ID" if (by_id or tcol in b["key"] and b["kind"] == "crm") else "S1"
                        out.append(_cand(D0, a, col, b, tcol, norm,
                                         f"{col} names {b['system_name']} and a {b['concept']}; compared with "
                                         f"{b['table']}.{tcol}"))
    names = list(dm)
    seen, uniq = set(), []
    for c in sorted(out, key=lambda c: (RULES.index(c["rule"]), names.index(c["from"]["schema"]),
                                        names.index(c["to"]["schema"]), c["id"])):
        if c["id"] not in seen:
            seen.add(c["id"])
            uniq.append(c)
    return uniq


# ------------------------------------------------------------------------------------------------ counting
def _text(expr: str, d: Dialect) -> str:
    return f"CAST({expr} AS STRING)" if d.name == "databricks" else f"CAST({expr} AS NVARCHAR(4000))"


def _norm(norm: str, d: Dialect):
    from .propose import normal_forms
    if norm == "S1":
        return lambda x: normal_forms(x, d)["zeros_stripped"]
    return lambda x: f"LTRIM(RTRIM({_text(x, d)}))"


def _side(end: dict, column: str, prefix: str, d: Dialect, company: bool = False) -> str:
    """SELECT <prefix>0.., [co,] v FROM the table, v the column normalised (one subquery layer)."""
    q = d.quote
    keys = ", ".join(f"t.{q(k)} AS {prefix}{i}" for i, k in enumerate(end["key"]))
    co = (f", {_text('t.' + q(end['company']), d)} AS co" if end.get("company") else ", '' AS co") if company else ""
    only = f" WHERE t.{q(end['rows'][0])} = {d.literal(end['rows'][1])}" if end.get("rows") else ""     # PAYDOC1: the rows that are documents
    inner = f"SELECT {keys}{co}, t.{q(column)} AS v FROM {d.table('+', end['table'])} AS t{only}"
    ks = ", ".join(f"x.{prefix}{i}" for i in range(len(end["key"])))
    return f"SELECT {ks}{', x.co' if company else ''}, {_norm(end['norm'], d)('x.v')} AS v FROM ({inner}) AS x"


def _ctes(c: dict, d: Dialect, tag: str = "") -> str:
    """The CTEs of a candidate: a and b the two sides normalised, f and g their filled rows, n each target value's
    number of documents, p the pairs with how many each document is in."""
    n = d.count
    fa, fb = {**c["from"], "norm": c["norm"]}, {**c["to"], "norm": c["norm"]}
    ka = [f"a{i}" for i in range(len(fa["key"]))]
    kb = [f"b{i}" for i in range(len(fb["key"]))]
    filled = "v IS NOT NULL AND v <> ''"
    return (f"a{tag} AS ({_side(fa, fa['column'], 'a', d)}),\n"
            f"b{tag} AS ({_side(fb, fb['column'], 'b', d, company=True)}),\n"
            f"f{tag} AS (SELECT * FROM a{tag} WHERE {filled}),\n"
            f"g{tag} AS (SELECT * FROM b{tag} WHERE {filled}),\n"
            f"n{tag} AS (SELECT v, {n}(*) AS n FROM g{tag} GROUP BY v),\n"
            f"p{tag} AS (SELECT {', '.join(f'f{tag}.{k}' for k in ka)}, {', '.join(f'g{tag}.{k}' for k in kb)}, "
            f"{n}(*) OVER (PARTITION BY {', '.join(f'f{tag}.{k}' for k in ka)}) AS na, "
            f"{n}(*) OVER (PARTITION BY {', '.join(f'g{tag}.{k}' for k in kb)}) AS nb "
            f"FROM f{tag} JOIN g{tag} ON f{tag}.v = g{tag}.v)")


FIELDS = ("source_rows", "source_filled", "source_values", "values_found", "values_single", "rows_found", "rows_single",
          "target_rows", "target_numbers", "target_duplicated", "one_to_one", "many_to_one", "one_to_many", "many_to_many")


def count_sql(c: dict, d: Dialect = TSQL) -> str:
    """The one statement that counts a candidate (counts only, never a value)."""
    n = d.count
    return ("WITH " + _ctes(c, d) + "\nSELECT\n"
            f"(SELECT {n}(*) FROM a) AS source_rows,\n"
            f"(SELECT {n}(*) FROM f) AS source_filled,\n"
            f"(SELECT {n}(*) FROM (SELECT DISTINCT v FROM f) AS x) AS source_values,\n"
            f"(SELECT {n}(*) FROM (SELECT DISTINCT f.v FROM f JOIN n ON n.v = f.v) AS x) AS values_found,\n"
            f"(SELECT {n}(*) FROM (SELECT DISTINCT f.v FROM f JOIN n ON n.v = f.v WHERE n.n = 1) AS x) AS values_single,\n"
            f"(SELECT {n}(*) FROM f JOIN n ON n.v = f.v) AS rows_found,\n"
            f"(SELECT {n}(*) FROM f JOIN n ON n.v = f.v WHERE n.n = 1) AS rows_single,\n"
            f"(SELECT {n}(*) FROM b) AS target_rows,\n"
            f"(SELECT {n}(*) FROM (SELECT DISTINCT co, v FROM g) AS x) AS target_numbers,\n"
            f"(SELECT {n}(*) FROM (SELECT co, v FROM g GROUP BY co, v HAVING {n}(*) > 1) AS x) AS target_duplicated,\n"
            f"(SELECT {n}(*) FROM p WHERE na = 1 AND nb = 1) AS one_to_one,\n"
            f"(SELECT {n}(*) FROM p WHERE na = 1 AND nb > 1) AS many_to_one,\n"
            f"(SELECT {n}(*) FROM p WHERE na > 1 AND nb = 1) AS one_to_many,\n"
            f"(SELECT {n}(*) FROM p WHERE na > 1 AND nb > 1) AS many_to_many")


COMPANY_FIELDS = ("target_numbers", "target_duplicated", "values_found", "values_single", "rows_found", "rows_single")


def company_sql(c: dict, d: Dialect = TSQL) -> str:
    """XL2: the one statement that counts a candidate per company of its target (M3 CONO, SAP MANDT, an E-Business
    Suite ORG_ID), one row per company: its numbers and those on more than one row, the source values and rows that
    find a document there, and how many of them find exactly one document in all. The company column is read to group
    and to order the companies; it never leaves this module (company_lines labels them by rank)."""
    n = d.count
    kf = ", ".join(f"f.a{i}" for i in range(len(c["from"]["key"])))
    co = "COALESCE(g.co, '')"
    one = "SUM(CASE WHEN n = 1 THEN 1 ELSE 0 END)"
    return ("WITH " + _ctes(c, d) + ",\n"
            f"t AS (SELECT co, {n}(*) AS target_numbers, SUM(CASE WHEN k > 1 THEN 1 ELSE 0 END) AS target_duplicated "
            f"FROM (SELECT COALESCE(co, '') AS co, v, {n}(*) AS k FROM g GROUP BY COALESCE(co, ''), v) AS x GROUP BY co),\n"
            f"fv AS (SELECT DISTINCT {co} AS co, f.v, n.n FROM f JOIN g ON g.v = f.v JOIN n ON n.v = f.v),\n"
            f"vv AS (SELECT co, {n}(*) AS values_found, {one} AS values_single FROM fv GROUP BY co),\n"
            f"fr AS (SELECT DISTINCT {co} AS co, {kf}, n.n FROM f JOIN g ON g.v = f.v JOIN n ON n.v = f.v),\n"
            f"rr AS (SELECT co, {n}(*) AS rows_found, {one} AS rows_single FROM fr GROUP BY co)\n"
            "SELECT t.co AS co, t.target_numbers AS target_numbers, t.target_duplicated AS target_duplicated, "
            "COALESCE(vv.values_found, 0) AS values_found, COALESCE(vv.values_single, 0) AS values_single, "
            "COALESCE(rr.rows_found, 0) AS rows_found, COALESCE(rr.rows_single, 0) AS rows_single\n"
            "FROM t LEFT JOIN vv ON vv.co = t.co LEFT JOIN rr ON rr.co = t.co")


def pairs_sql(c: dict, d: Dialect = TSQL, linked_only: bool = True) -> str:
    """The pairs a candidate finds (both sides' key columns, na, nb). Never in an answer: the bridge reads it, and the
    tests compare it with what was planted. `linked_only`: the pairs the bridge keeps (a source document that finds
    exactly one target document)."""
    return "WITH " + _ctes(c, d) + "\nSELECT * FROM p" + (" WHERE na = 1" if linked_only else "")


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _pl(noun: str, n: int) -> str:
    if n == 1:
        return noun
    return noun[:-1] + "ies" if noun.endswith("y") else noun + "s"


def judge(k: dict) -> dict:
    """The counts read: the shares, the offer (accept | finding), why not, and the warnings (ambiguous values)."""
    share_v = k["values_single"] / k["source_values"] if k["source_values"] else 0.0
    share_r = k["rows_single"] / k["source_filled"] if k["source_filled"] else 0.0
    why_not = []
    if not k["source_values"]:
        why_not.append("the column holds no value")
    elif k["source_values"] < MIN_DISTINCT:
        why_not.append(f"the column holds {k['source_values']} distinct {_pl('value', k['source_values'])}: too few to show "
                       f"a link ({MIN_DISTINCT} needed)")
    if k["source_values"] and share_v < HOLDS:
        why_not.append(f"{round(100 * share_v)} % of the distinct values find exactly one document ({round(100 * HOLDS)} % needed)")
    if k["source_filled"] and share_r < HOLDS and share_v >= HOLDS:
        why_not.append(f"{round(100 * share_r)} % of the rows find exactly one document ({round(100 * HOLDS)} % needed)")
    if k["target_duplicated"]:
        why_not.append(f"{k['target_duplicated']} target {_pl('number', k['target_duplicated'])} "
                       f"{'is' if k['target_duplicated'] == 1 else 'are'} on more than one row within one company")
    linked = k["one_to_one"] + k["many_to_one"]
    if k["source_values"] and not linked and not why_not:
        why_not.append("no pair would be linked")
    warn = []
    amb_v, amb_r = k["values_found"] - k["values_single"], k["rows_found"] - k["rows_single"]
    if amb_v:
        warn.append(f"{amb_v} {_pl('value', amb_v)} ({amb_r} {_pl('row', amb_r)}) {'finds' if amb_v == 1 else 'find'} more than "
                    "one document: ambiguous, never linked")
    if k["many_to_one"]:
        warn.append(f"{k['many_to_one']} source {_pl('row', k['many_to_one'])} share a target document with another: "
                    "the bridge keeps each source document once; the target's amount is never summed per source")
    offer = "finding" if why_not else "accept"
    return {**k, "share_values": round(share_v, 4), "share_rows": round(share_r, 4), "share": round(min(share_v, share_r), 4),
            "ambiguous_values": amb_v, "ambiguous_rows": amb_r, "not_found_values": k["source_values"] - k["values_found"],
            "not_found_rows": k["source_filled"] - k["rows_found"], "empty_rows": k["source_rows"] - k["source_filled"],
            "linked": linked if offer == "accept" else 0, "would_link": linked, "unique": not k["target_duplicated"],
            "offer": offer, "why_not": why_not, "warnings": warn}


# XL2: the bar per company. A value counts for a company when it finds a document there; it holds there when it finds
# exactly one document in all (not also one in another company, not one on two rows). A company is judged only with
# MIN_DISTINCT or more such values; below that it is listed and does not decide. COMPANY_RULE was confirmed by the owner
# in chat, 21 December 2026 (docs/XSYS1-DESIGN.md section 3.4): Accept needs the total to hold AND no company
# with MIN_DISTINCT or more values below HOLDS.
COMPANY_RULE = "total_and_each"
COMPANY_RULE_WORDS = (f"the total must hold, and no company with {MIN_DISTINCT} or more values may be below "
                      f"{round(100 * HOLDS)} %")
MAX_COMPANIES = 20                 # company lines shown per candidate; the rest are summed in one line, still judged


def companies(rows: list[dict], column: str) -> dict:
    """The per-company counts read (rows from company_sql): each company labelled by rank (most values first), never by
    its code; its shares; whether it is judged (MIN_DISTINCT or more values) and holds. Counts only."""
    got = [{f: _int(r.get(f)) for f in COMPANY_FIELDS} | {"_co": str(r.get("co") or "")} for r in rows]
    got.sort(key=lambda x: (-x["values_found"], -x["target_numbers"], x["_co"]))
    out = []
    for i, x in enumerate(got, 1):
        sv = x["values_single"] / x["values_found"] if x["values_found"] else 0.0
        sr = x["rows_single"] / x["rows_found"] if x["rows_found"] else 0.0
        judged = x["values_found"] >= MIN_DISTINCT
        holds = (min(sv, sr) >= HOLDS and not x["target_duplicated"]) if judged else None
        e = {k: v for k, v in x.items() if k != "_co"}
        out.append({"company": f"{column} company {i}", **e, "share_values": round(sv, 4), "share_rows": round(sr, 4),
                    "share": round(min(sv, sr), 4), "judged": judged, "holds": holds})
    below = [x["company"] for x in out if x["holds"] is False]
    return {"column": column, "rule": COMPANY_RULE, "rule_words": COMPANY_RULE_WORDS, "count": len(out),
            "judged": sum(1 for x in out if x["judged"]), "below": below, "companies": out}


def company_line(x: dict) -> str:
    """One company's line: counts and shares only."""
    head = (f"{x['company']}: {x['values_single']} of {x['values_found']} {_pl('value', x['values_found'])} found there find "
            f"exactly one document ({round(100 * x['share_values'])} %), {x['rows_single']} of {x['rows_found']} "
            f"{_pl('row', x['rows_found'])} ({round(100 * x['share_rows'])} %); {x['target_numbers']} "
            f"{_pl('number', x['target_numbers'])}" + (f", {x['target_duplicated']} on more than one row" if x["target_duplicated"] else ""))
    if not x["judged"]:
        return head + f"; too few values to judge alone ({MIN_DISTINCT} needed)."
    return head + ("; holds." if x["holds"] else f"; below the bar ({round(100 * HOLDS)} % needed).")


def company_lines(per: dict | None) -> list[str]:
    """The company lines of a card, at most MAX_COMPANIES, the rest in one summed line."""
    if not per:
        return []
    if per.get("not_counted"):
        return [f"Per {per['column']}: not counted ({per['not_counted']})."]
    cs = per["companies"]
    out = [company_line(x) for x in cs[:MAX_COMPANIES]]
    rest = cs[MAX_COMPANIES:]
    if rest:
        out.append(f"{len(rest)} more {_pl('company', len(rest))}: {sum(x['values_found'] for x in rest)} values found there, "
                   f"{sum(1 for x in rest if x['holds'] is False)} below the bar.")
    return out


def apply_companies(k: dict, per: dict) -> dict:
    """The total's judgement with the per-company bar (COMPANY_RULE): a company judged and below the bar takes Accept
    away, said, even when the total holds; counts that could not be read take it away too (nothing is offered on
    counts not seen)."""
    k = {**k, "companies": per}
    if per.get("not_counted"):
        why = f"the counts per {per['column']} could not be read"
    elif per["below"]:
        n = len(per["below"])
        why = (f"{n} {_pl('company', n)} of {per['column']} with {MIN_DISTINCT} or more values {'is' if n == 1 else 'are'} "
               f"below {round(100 * HOLDS)} % ({', '.join(per['below'])})" + (" although the total holds" if k["offer"] == "accept" else ""))
    else:
        return k
    return {**k, "offer": "finding", "linked": 0, "why_not": list(k["why_not"]) + [why]}


def _rivals(out: list[dict]) -> list[dict]:
    """One column that holds against two or more target tables is offered for none: two documents answer."""
    by: dict[tuple, list[dict]] = {}
    for c in out:
        if (c.get("counts") or {}).get("offer") == "accept":
            by.setdefault((c["from"]["table"], c["from"]["column"].lower()), []).append(c)
    for group in by.values():
        if len(group) < 2:
            continue
        names = [g["to"]["table"] for g in group]
        for g in group:
            g["counts"] = {**g["counts"], "offer": "finding", "linked": 0,
                           "why_not": g["counts"]["why_not"] + [f"it holds against {len(names)} tables ({', '.join(names)}): "
                                                                "two documents answer, so none is offered"]}
    return out


def _why(e: BaseException, s: Schema | None = None) -> str:
    """SEC2: a failed statement's error for a card, an answer or the review file: propose.error_text's few words (the
    plan's own names stay; a value, a host name, an address or a long token from the driver's message does not)."""
    from .propose import error_text
    return error_text(e, s)


def count(s: Schema, execute, d: Dialect = TSQL, limit: int = MAX_COUNTED) -> dict:
    """{documents, candidates (each with counts and its offer, or not_counted with the reason), queries}. At most
    `limit` statements. Never raises: a statement that fails leaves its candidate not counted, said."""
    dm = documents(s)
    out, queries = [], 0
    for i, c in enumerate(candidates(s, dm)):
        if i >= limit:
            out.append({**c, "not_counted": f"more than {limit} document-link candidates: not counted in this check"})
            continue
        try:
            row = next(iter(execute(count_sql(c, d))))
            queries += 1
        except Exception as e:                                           # noqa: BLE001 - said on the card
            out.append({**c, "not_counted": _why(e, s)})
            continue
        k = judge({f: _int(row.get(f)) for f in FIELDS})
        if c["to"].get("company") and k["values_found"]:                 # XL2: the counts per company of the target
            try:
                per = companies(list(execute(company_sql(c, d))), c["to"]["company"])
                queries += 1
            except Exception as e:                                       # noqa: BLE001 - said; Accept is not offered
                per = {"column": c["to"]["company"], "rule": COMPANY_RULE, "not_counted": _why(e, s)}
            k = apply_companies(k, per)
        out.append({**c, "counts": k})
    return {"documents": {k: [x["table"] for x in v] for k, v in dm.items()}, "candidates": _rivals(out),
            "queries": queries, "wording": WORDING}


# ------------------------------------------------------------------------------------------------ the words
def line(c: dict) -> str:
    """The card's line: '15 of 15 distinct sfdc.Order.OrderReferenceNumber values find one m3.OOHEAD (100 %). Accept is
    offered.'"""
    if c.get("not_counted"):
        return f"{c['from']['table']}.{c['from']['column']} -> {c['to']['table']}: not counted."
    k = c["counts"]
    tail = "Accept is offered." if k["offer"] == "accept" else "A finding, not a link."
    return (f"{k['values_single']} of {k['source_values']} distinct {c['from']['table']}.{c['from']['column']} values find one "
            f"{c['to']['table']} ({round(100 * k['share_values'])} %). {tail}")


def evidence(c: dict) -> list[str]:
    fr, to = c["from"], c["to"]
    out = [f"{c['rule']} ({c['rule_name']}): {c['why']}. {fr['table']}.{fr['column']} = {to['table']}.{to['column']}, "
           f"compared after: {c['norm_words']}."]
    out += [f"Of {e['table']}, only the rows with {e['rows'][0]} {e['rows'][1]} are read." for e in (fr, to) if e.get("rows")]
    if c.get("not_counted"):
        return out + [f"Not counted: {c['not_counted']}."]
    k = c["counts"]
    out += [f"{fr['table']}: {k['source_rows']} rows, {k['source_filled']} with a value ({k['empty_rows']} empty), "
            f"{k['source_values']} distinct; {k['values_single']} of the values ({round(100 * k['share_values'])} %) and "
            f"{k['rows_single']} of the rows ({round(100 * k['share_rows'])} %) find exactly one document.",
            f"{to['table']}: {k['target_rows']} rows, {k['target_numbers']} numbers"
            + (f" per {to['company']}" if to.get("company") else "") + ", "
            + ("each on one row." if k["unique"] else f"{k['target_duplicated']} on more than one row.")]
    out += [w[0].upper() + w[1:] + "." for w in k["warnings"]]
    out += company_lines(k.get("companies"))
    if k["offer"] == "accept":
        out.append(f"Accept builds the bridge {bridge_name(c)} (one row per pair, no amount); nothing is built until you accept.")
    else:
        out.append("Not offered: " + "; ".join(k["why_not"]) + ". Shown so you can see it; never a link.")
    return out


def card(c: dict) -> dict:
    """What the editor shows of one candidate (counts only, never a row value)."""
    base = {"id": c["id"], "type": "document_link", "rule": c["rule"], "rule_name": c["rule_name"], "norm": c["norm"],
            "norm_words": c["norm_words"], "from": dict(c["from"]), "to": dict(c["to"]), "why": c["why"]}
    if c.get("not_counted"):
        return {**base, "offer": "not_counted", "not_counted": c["not_counted"], "line": line(c), "evidence": evidence(c)}
    k = c["counts"]
    return {**base, "offer": k["offer"], "counts": {x: v for x, v in k.items() if x not in ("why_not", "warnings", "companies")},
            "warnings": list(k["why_not"]) + list(k["warnings"]), "line": line(c), "evidence": evidence(c),
            **({"companies": _company_view(k["companies"])} if k.get("companies") else {}),
            **({"bridge": bridge_name(c)} if k["offer"] == "accept" else {})}


def _company_view(per: dict) -> dict:
    """XL2: the card's per-company part (the review file and Check keep it): the rule, the lines, and the counts of each
    company shown, labelled by rank. Counts only, never a company code or a row value."""
    if per.get("not_counted"):
        return {"column": per["column"], "rule": per["rule"], "not_counted": per["not_counted"], "lines": company_lines(per)}
    return {"column": per["column"], "rule": per["rule"], "rule_words": per["rule_words"], "count": per["count"],
            "judged": per["judged"], "below": list(per["below"]), "lines": company_lines(per),
            "companies": [dict(x) for x in per["companies"][:MAX_COMPANIES]]}


def summary(result: dict) -> dict:
    cs = [c for c in result["candidates"] if c.get("counts")]
    acc = sum(1 for c in cs if c["counts"]["offer"] == "accept")
    fin = len(cs) - acc
    nc = len(result["candidates"]) - len(cs)
    return {"candidates": len(result["candidates"]), "counted": len(cs), "accept": acc, "finding": fin, "not_counted": nc,
            "queries": result.get("queries", 0),
            "line": (f"Between documents: {acc} {_pl('link', acc)} to accept, {fin} {_pl('finding', fin)}"
                     + (f", {nc} not counted" if nc else "") + ".")}


# ------------------------------------------------------------------------------------------------ decisions
REVIEW_STATES = ("proposed", "accepted", "rejected")


class DocumentLinkDecisionError(ValueError):
    """An Accept the counts do not allow, or a decision on a document link that is not in the review."""


def merge(fresh: list[dict], previous: list[dict] | None) -> list[dict]:
    """The review file's document links: each counted card with the person's earlier decision carried; an accepted link
    whose offer is no longer 'accept' goes back to proposed, said."""
    old = {m["id"]: m for m in previous or [] if isinstance(m, dict) and m.get("id")}
    out = []
    for c in fresh:
        item = {**c, "type": "document_link", "review": "proposed", "reason": ""}
        was = old.get(c["id"])
        if was and was.get("review") in ("accepted", "rejected"):
            if was["review"] == "accepted" and c.get("offer") != "accept":
                item["reason"] = "Was accepted; the rows no longer hold it, so the bridge is not built."
            else:
                item["review"], item["reason"] = was["review"], was.get("reason", "")
        out.append(item)
    return out


def decide(links: list[dict], decisions: list[dict]) -> list[dict]:
    """The person's taps on document links. Accept is refused for a link whose offer is not 'accept': the API enforces
    it, not only the editor."""
    by = {m["id"]: dict(m) for m in links}
    for dc in decisions:
        mid, review = dc.get("item"), dc.get("review", "accepted")
        if mid not in by:
            raise DocumentLinkDecisionError(f"{mid} is not a document link of this review; run Check again")
        if review not in REVIEW_STATES:
            raise DocumentLinkDecisionError(f"decision for {mid}: review must be one of {', '.join(REVIEW_STATES)}")
        if review == "accepted" and by[mid].get("offer") != "accept":
            raise DocumentLinkDecisionError(
                f"{mid} cannot be accepted: it does not hold ({round(100 * HOLDS)} % of its values find exactly one "
                f"document, {MIN_DISTINCT} or more values, a unique number), or it was not counted. Leave it out, or fix "
                "the data and check again.")
        by[mid]["review"], by[mid]["reason"] = review, str(dc.get("reason", ""))[:500]
    return [by[m["id"]] for m in links]


def accepted(links: list[dict] | None) -> list[dict]:
    return [m for m in links or [] if isinstance(m, dict) and m.get("review") == "accepted" and m.get("offer") == "accept"
            and m.get("rule") in RULES]


# ------------------------------------------------------------------------------------------------ the bridge
def _base(c: dict) -> str:
    a, b = c["from"]["concept"], c["to"]["concept"]
    return f"link_{a}_{b}" if a != b else ""


def _qualified(c: dict) -> str:
    return f"link_{c['from']['schema']}_{c['from']['concept']}_{c['to']['schema']}_{c['to']['concept']}".lower()


def bridge_name(c: dict, others: list[dict] | None = None) -> str:
    """`link_opportunity_order`; with the schemas when the two concepts are the same (`link_sfdc_order_m3_order`) or
    another link in `others` would share the name."""
    base = _base(c)
    if not base or any(o["id"] != c["id"] and _base(o) == base for o in others or []):
        return _qualified(c)
    return base


def bridge_names(acc: list[dict]) -> dict[str, str]:
    """{link id: bridge table name} for the accepted links, each name once."""
    return {m["id"]: bridge_name(m, acc) for m in acc}


def _keytext(alias: str, cols: list[str], d: Dialect) -> str:
    """A document's key as one text column. DL2: a composite key (M3's CONO + ORNO) is its parts as text joined by
    U+001F, in combined_keys' form (Spark's concat, NULL when a part is NULL), so the bridge's from_key or to_key holds
    the same value as the combined key column the silver step writes (CONO_ORNO_key) and the model can relate on it."""
    parts = [_text(f"{alias}.{c}", d) for c in cols]
    if len(parts) == 1:
        return parts[0]
    sep = "char(31)" if d.name == "databricks" else "CHAR(31)"
    return ("concat(" if d.name == "databricks" else "CONCAT(") + f", {sep}, ".join(parts) + ")"


def bridge_columns(c: dict) -> list[str]:
    """The bridge's columns: keys and names only, never an amount."""
    return (["from_system", "from_table"] + [f"from_{k}" for k in c["from"]["key"]] + ["from_key", "to_system", "to_table"]
            + [f"to_{k}" for k in c["to"]["key"]] + ["to_key", "link_rule", "matched_on"])


def bridge_select(c: dict, d: Dialect = DATABRICKS) -> str:
    """The SELECT of one accepted link's bridge: one row per pair whose source document finds exactly one target
    document (a value that finds more is left out), the key columns and the names, no measure."""
    q = d.quote
    ka = [f"a{i}" for i in range(len(c["from"]["key"]))]
    kb = [f"b{i}" for i in range(len(c["to"]["key"]))]
    lit = d.literal                     # SEC2: a name is text here, so a quote mark or a backslash in it never ends the literal
    sel = ([f"{lit(c['from']['schema'])} AS from_system", f"{lit(c['from']['table'])} AS from_table"]
           + [f"p.{x} AS {q('from_' + k)}" for x, k in zip(ka, c["from"]["key"])]
           + [f"{_keytext('p', ka, d)} AS from_key", f"{lit(c['to']['schema'])} AS to_system", f"{lit(c['to']['table'])} AS to_table"]
           + [f"p.{x} AS {q('to_' + k)}" for x, k in zip(kb, c["to"]["key"])]
           + [f"{_keytext('p', kb, d)} AS to_key", f"{lit(c['rule'])} AS link_rule",
              lit(f"{c['from']['table']}.{c['from']['column']} = {c['to']['table']}.{c['to']['column']}") + " AS matched_on"])
    return f"WITH {_ctes(c, d)}\nSELECT DISTINCT {', '.join(sel)}\nFROM p WHERE p.na = 1"


def bridge_sql(c: dict, gold: str = "gold", d: Dialect = DATABRICKS, name: str | None = None) -> str:
    """The Spark SQL that builds one accepted link's bridge in gold (bridge_select)."""
    q = d.quote
    return f"CREATE OR REPLACE TABLE {q(gold)}.{q(name or bridge_name(c))} AS\n" + bridge_select(c, d)


def checks(acc: list[dict], gold: str = "gold", d: Dialect = DATABRICKS) -> list[list[str]]:
    """[label, SQL that counts what breaks it] per bridge, run by the gold notebook after the build (a count above 0
    fails the run): a source document in the bridge more than once (an amount summed per target would double), and a
    bridge with more rows than its source table."""
    q = d.quote
    n = d.count
    out = []
    for m in acc:
        name = bridge_names(acc)[m["id"]]
        g = f"{q(gold)}.{q(name)}"
        out.append([f"{name}: a {m['from']['table']} row is in the bridge more than once",
                    f"SELECT {n}(*) AS broken FROM (SELECT from_key FROM {g} GROUP BY from_key HAVING {n}(*) > 1) AS z"])
        out.append([f"{name} has more rows than {m['from']['table']}",
                    f"SELECT CASE WHEN (SELECT {n}(*) FROM {g}) > (SELECT {n}(*) FROM {d.table('+', m['from']['table'])}) "
                    f"THEN 1 ELSE 0 END AS broken"])
    return out


def readback(acc: list[dict], execute, gold: str = "gold", d: Dialect = TSQL) -> dict:
    """DL2, for verify_build: the built bridges read back on the SQL endpoint (counts only, never a row value) and
    compared with the dry run: every bridge the dry run builds is there, and each check of the gold notebook (a source
    document twice, more rows than the source) counts 0. {state: verified | differs | not_checked, differences, counts}."""
    q = d.quote
    names = bridge_names(acc)
    diffs, counts = [], {}
    try:
        for m in acc:
            name = names[m["id"]]
            row = next(iter(execute(f"SELECT {d.count}(*) AS n FROM {q(gold)}.{q(name)}")), {})
            counts[name] = int(row.get("n") or 0)
    except Exception as e:                                              # noqa: BLE001 - said, nothing else compared
        return {"state": "not_checked", "differences": [], "counts": counts,
                "why": f"the bridge tables could not be read ({_why(e)}); run the pipeline once"}
    for label, sql in checks(acc, gold, d):
        n = int(next(iter(execute(sql)), {}).get("broken") or 0)
        if n:
            diffs.append(f"{label} ({n})")
    return {"state": "differs" if diffs else "verified", "differences": diffs, "counts": counts}


MODEL_NOTE = ("DL2: the model on the gold views reads each bridge as a table with no measure, related many to one to each "
              "document view it links, filtering one way only, from the document into the bridge. No relationship joins "
              "two documents and no amount is in the bridge, so a total is summed once, on its own fact. The model on the "
              "source tables leaves the bridge out (it is in gold). Join through the bridge in SQL when you need the chain "
              "per deal.")


def model_note(acc: list[dict]) -> dict:
    """What the model on gold does with the bridges (DL2, semantic_model._bridge_tables): each bridge a table with no
    measure, related to its two documents with a filter one way only, never one document to the other, so no
    relationship joins two facts and no measure crosses a link (the guard against a doubled total, as in
    COMBINE-SOURCES.md section 4)."""
    return {"bridges": [bridge_names(acc)[m["id"]] for m in acc], "in_model": "on_gold", "fact_to_fact": [], "measures": [],
            "cross_filter": "oneDirection", "line": MODEL_NOTE}


def model_relations(spec: dict, acc: list[dict] | None = None) -> list[dict]:
    """DL2: for each bridge of build_spec's answer, the two sides it relates to: {"bridge", "side" ("from"/"to"),
    "table" (the document, dotted), "key" (its columns), "single" (the bridge column for a one-column key),
    "combined" (the bridge column holding the whole key, from_key or to_key)}."""
    out = []
    for name, link in zip(spec["tables"], spec.get("accepted") or acc or []):
        for side in ("from", "to"):
            key = list(link[side]["key"])
            out.append({"bridge": name, "side": side, "table": link[side]["table"], "key": key,
                        "single": f"{side}_{key[0]}" if len(key) == 1 else None, "combined": f"{side}_key"})
    return out


def build_spec(acc: list[dict], gold: str = "gold") -> dict:
    """What the gold notebook builds for the accepted document links, as data: the statements, the checks and the model
    note. Raises ValueError with nothing accepted."""
    if not acc:
        raise ValueError("no accepted document link: no bridge is built")
    names = bridge_names(acc)
    return {"statements": [[names[m["id"]], bridge_sql(m, gold, name=names[m["id"]])] for m in acc],
            "checks": checks(acc, gold), "gold_schema": gold, "tables": [names[m["id"]] for m in acc],
            "columns": {names[m["id"]]: bridge_columns(m) for m in acc}, "links": [m["id"] for m in acc],
            "accepted": [{"id": m["id"], "from": dict(m["from"]), "to": dict(m["to"])} for m in acc],
            "model": model_note(acc)}


def dry_run(links: list[dict] | None, gold: str = "gold") -> dict | None:
    """The build's word on the document links: None without any; nothing built without an accepted one; with one, the
    bridges it would build (names and SQL), the checks and the model note, from the accepted links only."""
    if not links:
        return None
    acc = accepted(links)
    if not acc:
        found = sum(1 for m in links if m.get("offer") == "accept")
        return {"built": [], "line": ("No document link is accepted: no bridge is built"
                                      + (f" ({found} can be accepted in Decide)." if found else "."))}
    spec = build_spec(acc, gold)
    return {"built": [m["id"] for m in acc], "builds": [f"{gold}.{t}" for t in spec["tables"]],
            "gold_sql": dict(spec["statements"]), "columns": spec["columns"], "checks": [c[0] for c in spec["checks"]],
            "model": spec["model"],
            "line": (f"{len(acc)} accepted document {_pl('link', len(acc))} built as {len(acc)} bridge "
                     f"{_pl('table', len(acc))} in {gold} ({', '.join(spec['tables'])}): one row per pair, no amount; "
                     "measures stay on their own fact.")}


# ------------------------------------------------------------------------------------------------ the MCP answer
# Where a person accepts a document link: only in the Krusgraph item's Decide step (the owner's decision); validate_plan's
# answer and /app's Check say it in these words.
WHERE = ("Nothing is linked by a rule, and a document link is never a relationship of the plan. Accept one that holds in "
         "the Krusgraph item's Decide step; Create then builds its bridge table in gold.")


def answer(result: dict | list, counted: bool) -> dict:
    """The MCP tools' `document_links`: plan_backend lists the D0 and D1 candidates (names only), validate_plan the
    counted ones. Counts only, never a value. A document link is never a relationship of the plan."""
    cands = result["candidates"] if isinstance(result, dict) else result
    items = []
    for c in cands:
        e = {"id": c["id"], "rule": c["rule"], "from": f"{c['from']['table']}.{c['from']['column']}",
             "to": f"{c['to']['table']}.{c['to']['column']}", "why": c["why"]}
        if counted:
            cd = card(c)
            e.update({"offer": cd["offer"], "line": cd["line"], "evidence": cd["evidence"]})
            if cd.get("companies"):                                          # XL2: the lines per company, counts only
                e["companies"] = {"column": cd["companies"]["column"], "below": cd["companies"].get("below", []),
                                  "lines": cd["companies"]["lines"]}
            if cd.get("bridge"):
                e["bridge"] = cd["bridge"]
        items.append(e)
    out = {"rule": f"D0 declared, D1 reference field (docs/XSYS1-DESIGN.md 3.4); offered at {round(100 * HOLDS)} % and "
                   f"{MIN_DISTINCT} or more values", "wording": WORDING, "candidates": items}
    if counted:
        out["summary"] = summary(result if isinstance(result, dict) else {"candidates": cands})
        out["hint"] = WHERE
    else:
        out["hint"] = ("Names only. validate_plan on the same schemas counts each candidate on the rows and says which hold; "
                       "nothing is linked until a person accepts it.")
    return out


# ------------------------------------------------------------------------------------------------ /app's Check (APDL1)
OFFER_WORDS = {"accept": "Accept is offered", "finding": "A finding, not a link", "not_counted": "Not counted"}
APP_NOTE = "Shown read-only here: this chat accepts no document link."   # APDL1: the cautious default, for the owner


def _doc_side(s: dict, column: bool) -> str:
    name = f"{s['system_name']} " if s.get("system_name") else ""
    return f"{name}{s['table']}" + (f".{s['column']}" if column else "")


def check_view(items: list[dict] | None, gold: str = "gold") -> dict | None:
    """APDL1: what /app's Check shows of the review file's document links (cards, as `merge` keeps them), read-only:
    the summary line, the engine's wording and WHERE, and per link its rule, the two documents, the engine's line,
    whether Accept is offered (the bridge it builds, or why not: the engine's own sentence), the lines per company and
    the other evidence. Every sentence is the engine's (line, evidence, company_lines, WORDING, WHERE), as the item's
    Decide step shows them (workload documentLinkWords.ts); nothing is decided here. None without any link."""
    got = [m for m in items or [] if isinstance(m, dict) and m.get("type") == "document_link" and m.get("id")]
    if not got:
        return None
    n = {o: sum(1 for m in got if m.get("offer") == o) for o in OFFER_WORDS}
    acc, fin, nc = n["accept"], n["finding"], n["not_counted"]
    out = []
    for m in sorted(got, key=lambda m: list(OFFER_WORDS).index(m.get("offer")) if m.get("offer") in OFFER_WORDS else 3):
        ev = [str(e) for e in m.get("evidence") or []]
        said = next((e for e in ev if e.startswith("Accept builds the bridge")), None) \
            or next((e for e in ev if e.startswith("Not offered:")), None) or next((e for e in ev if e.startswith("Not counted:")), None)
        per = m.get("companies") if isinstance(m.get("companies"), dict) else None
        lines = [str(x) for x in (per or {}).get("lines") or []]
        below = [str(x) for x in (per or {}).get("below") or []]
        shown = {said, *lines}
        offer = m.get("offer") if m.get("offer") in OFFER_WORDS else "not_counted"
        v = {"id": str(m["id"]), "rule": str(m.get("rule") or ""), "rule_name": str(m.get("rule_name") or ""),
             "documents": f"{_doc_side(m['from'], True)} \u2192 {_doc_side(m['to'], False)}", "offer": offer,
             "offer_words": OFFER_WORDS[offer], "line": str(m.get("line") or ""),
             "counts": [e for e in ev if e not in shown]}
        if offer == "accept" and m.get("bridge"):
            v["bridge"] = f"{gold}.{m['bridge']}"
        if said:
            v["said"] = said
        if per and lines:
            v["companies"] = {"column": str(per.get("column") or ""), "rule_words": str(per.get("rule_words") or ""),
                              "lines": [{"text": x, "below": any(x.startswith(f"{b}:") for b in below)} for x in lines]}
        out.append(v)
    return {"line": (f"Between documents: {acc} {_pl('link', acc)} to accept, {fin} {_pl('finding', fin)}"
                     + (f", {nc} not counted" if nc else "") + "."),
            "wording": WORDING, "where": WHERE, "note": APP_NOTE, "accept": acc, "items": out}


# ------------------------------------------------------------------------------------------------ the dry run and the review file (APDL2)
STATE_WORDS = {"proposed": "proposed", "accepted": "accepted in Decide", "rejected": "left out in Decide"}


def _items(items: list[dict] | None) -> list[dict]:
    return [m for m in items or [] if isinstance(m, dict) and m.get("id") and m.get("rule") in RULES]


def _rules_said(got: list[dict]) -> str:
    return ", ".join(f"{n} {r} {RULE_NAMES[r]}" for r in RULES for n in [sum(1 for m in got if m["rule"] == r)] if n)


def state_of(m: dict) -> str:
    """A link's state in the review file: accepted only when the person accepted it in the Krusgraph item's Decide step
    and its counts still offer Accept (accepted()); otherwise proposed, or left out."""
    if m.get("review") == "accepted":
        return "accepted" if m.get("offer") == "accept" else "proposed"
    return "rejected" if m.get("review") == "rejected" else "proposed"


def dry_run_view(items: list[dict] | None, gold: str = "gold") -> dict | None:
    """APDL2: the dry run's one line on the document links the plan holds (the review file's cards, as `merge` keeps
    them, or plan_backend's names-only candidates): which links, and, for each accepted in the Krusgraph item's Decide
    step, the bridge table the build would add in gold; with none accepted, that each is shown and can be accepted in
    Decide in the Krusgraph item. Read-only: nothing here accepts a link (APP_NOTE). None without any link."""
    got = _items(items)
    if not got:
        return None
    acc = accepted(got)
    names = bridge_names(acc)
    builds = [f"{gold}.{names[m['id']]}" for m in acc]
    head = f"Document links in this plan: {len(got)} ({_rules_said(got)})"
    rest = len(got) - len(acc)
    counted = [m for m in got if m.get("offer") in OFFER_WORDS]
    offered = sum(1 for m in got if m.get("offer") == "accept" and state_of(m) != "accepted")
    if acc:
        text = (f"{head}. {len(acc)} accepted in the Krusgraph item's Decide step: the build would add the bridge "
                f"{_pl('table', len(acc))} {', '.join(builds)} (one row per pair, no amount).")
    else:
        text = f"{head}. None is accepted in the Krusgraph item's Decide step, so the build adds no bridge."
    if rest:
        who = ("Each link is" if not acc else f"The other {rest} {'is' if rest == 1 else 'are'}")
        text += (f" {who} shown, and a link that holds in the rows can be accepted in Decide in the Krusgraph item"
                 + ((f" ({offered} {'does' if offered == 1 else 'do'} now)." if offered else " (none does now).") if counted
                    else " (Check counts each first)."))
    text += " " + APP_NOTE
    return {"line": text, "accepted": len(acc), "builds": builds,
            "links": [{"id": str(m["id"]), "rule": m["rule"],
                       "documents": f"{_doc_side(m['from'], True)} \u2192 {_doc_side(m['to'], False)}",
                       "state": STATE_WORDS[state_of(m)],
                       **({"bridge": f"{gold}.{names[m['id']]}"} if m["id"] in names else {})} for m in got]}


def _total_holds(k: dict) -> bool:
    """The total's own bar (judge), apart from the companies: enough values, the shares, a unique number, a pair."""
    return (k.get("source_values", 0) >= MIN_DISTINCT and k.get("share", 0) >= HOLDS and bool(k.get("unique"))
            and k.get("would_link", 0) > 0)


def company_verdict(m: dict) -> str:
    """COMPANY_RULE's verdict on one counted card: met, or not met with the reason, by rank label only."""
    per = m.get("companies") if isinstance(m.get("companies"), dict) else None
    k = m.get("counts") or {}
    if not per:
        co = (m.get("to") or {}).get("company")
        if co:
            return f"{COMPANY_RULE}: not counted per {co}, no value finds a document there; the total decides"
        return f"{COMPANY_RULE}: no company column on the target, the total alone decides"
    if per.get("not_counted"):
        return f"{COMPANY_RULE}: not met, the counts per {per['column']} could not be read"
    below = list(per.get("below") or [])
    total = _total_holds(k)
    if not total:
        return f"{COMPANY_RULE}: not met, the total does not hold" + (f" and {', '.join(below)} {'is' if len(below) == 1 else 'are'} below the bar" if below else "")
    if below:
        return (f"{COMPANY_RULE}: not met, {', '.join(below)} {'is' if len(below) == 1 else 'are'} below "
                f"{round(100 * HOLDS)} % although the total holds")
    return f"{COMPANY_RULE}: met, the total holds and no company with {MIN_DISTINCT} or more values is below {round(100 * HOLDS)} %"


def review_section(items: list[dict] | None) -> list[str]:
    """APDL2: the review file's Markdown section "Document links": per link its rule (D0/D1), the two documents, the
    counts (the total, and per company by rank label, never by code), COMPANY_RULE's verdict and its state (proposed,
    accepted in Decide). Counts only, never a row value. Empty without any link."""
    got = _items(items)
    if not got:
        return []
    acc = sum(1 for m in got if state_of(m) == "accepted")
    out = ["## Document links", "",
           f"{len(got)} {_pl('link', len(got))} between two systems' documents ({_rules_said(got)}); {acc} accepted in the "
           "Krusgraph item's Decide step. " + WHERE, ""]
    for m in got:
        out.append(f"### {m['rule']} ({RULE_NAMES[m['rule']]}): {_doc_side(m['from'], True)} \u2192 {_doc_side(m['to'], False)}")
        out.append("")
        out.append(f"- State: {STATE_WORDS[state_of(m)]}" + (f" ({m['reason']})" if m.get("reason") else "") + ".")
        k = m.get("counts")
        if m.get("offer") == "not_counted" or not k:
            out.append("- Counts: not counted" + (f" ({m['not_counted']})" if m.get("not_counted") else "") + ".")
        else:
            out.append(f"- Total: {k['values_single']} of {k['source_values']} distinct {_pl('value', k['source_values'])} "
                       f"({round(100 * k['share_values'])} %) and {k['rows_single']} of {k['source_filled']} filled "
                       f"{_pl('row', k['source_filled'])} ({round(100 * k['share_rows'])} %) find exactly one document.")
            per = m.get("companies") if isinstance(m.get("companies"), dict) else None
            for x in (per or {}).get("lines") or []:
                out.append(f"- {x}")
            out.append(f"- Rule per company: {company_verdict(m)}.")
            out.append("- Offer: " + OFFER_WORDS.get(str(m.get("offer")), "Not counted")
                       + (f"; the bridge would be gold.{m['bridge']}" if m.get("offer") == "accept" and m.get("bridge") else "") + ".")
        out.append("")
    return out
