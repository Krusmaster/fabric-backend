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
NORMS = {"S1": "trimmed, upper case, leading zeros removed", "ID": "trimmed, compared as it is"}
WORDING = ("A link between two systems' documents is found by a column that holds the other system's number, counted on "
           "the rows; you decide. A link that holds for 95 % or more, with 10 or more values and a unique number, can be "
           "accepted and is built as a bridge table; no amount is summed across it.")

# The document headers by system. `number` is what another system writes (an opportunity has no number: its key);
# `company` the column a number is unique within (M3's company, SAP's client, an E-Business Suite operating unit).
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
# checked against a live system (docs/XSYS1-DESIGN.md section 3.4). No Dataverse or E-Business Suite field is named by
# the design, so none is read here.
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
    return {c.name.lower(): c.name for c in t.columns}


def documents(s: Schema) -> dict[str, list[dict]]:
    """{schema: [document header]} for each schema of a combined plan, in the plan's order. A document carries its
    table, key, number, company column, concept and the system it belongs to."""
    from .multi_schema import parts
    by_schema: dict[str, dict[str, object]] = {}
    for t in s:
        part = _part(t.name)
        if part:
            by_schema.setdefault(part, {})[t.name.split(".", 1)[1].lower()] = t
    out: dict[str, list[dict]] = {}
    for part, tables in by_schema.items():
        found = []
        for d in DOCUMENTS:
            t = tables.get(d["table"].lower())
            if t is None:
                continue
            cols = _cols(t)
            need = (*d["key"], d["number"], *((d["company"],) if d.get("company") else ()))
            if not all(c.lower() in cols for c in need):
                continue
            found.append({"schema": part, "system": d["system"], "system_name": d["name"], "kind": d["kind"],
                          "words": sorted({w for w in (_words(part) + list(d["words"])) if len(w) >= 2}),
                          "table": t.name, "key": [cols[k.lower()] for k in d["key"]], "number": cols[d["number"].lower()],
                          "company": cols[d["company"].lower()] if d.get("company") else None, "concept": d["concept"],
                          "columns": [c.name for c in t.columns]})
        if found:
            out[part] = found
    rank = {x.lower(): i for i, x in enumerate(parts(s.schema))}
    return dict(sorted(out.items(), key=lambda kv: (rank.get(kv[0].lower(), len(rank)), list(out).index(kv[0]))))


def _end(doc: dict, column: str) -> dict:
    return {"schema": doc["schema"], "system": doc["system"], "system_name": doc["system_name"], "table": doc["table"],
            "concept": doc["concept"], "key": list(doc["key"]), "company": doc["company"], "column": column}


def link_id(source: str, col: str, target: str, tcol: str) -> str:
    return f"{PREFIX}{source}.{col}>{target}.{tcol}"


def _cand(rule: str, a: dict, col: str, b: dict, tcol: str, norm: str, why: str) -> dict:
    return {"id": link_id(a["table"], col, b["table"], tcol), "type": "document_link", "rule": rule,
            "rule_name": RULE_NAMES[rule], "norm": norm, "norm_words": NORMS[norm], "why": why,
            "from": _end(a, col), "to": _end(b, tcol)}


def _reference(doc: dict, column: str) -> dict | None:
    for r in REFERENCE_FIELDS:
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
                            if (kind in ("crm", "erp") and b["kind"] != kind) or (kind not in ("crm", "erp") and b["system"] != kind) \
                                    or b["concept"] not in concepts:
                                continue
                            out.append(_cand(D1, a, col, b, b["number"], "S1",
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
    inner = f"SELECT {keys}{co}, t.{q(column)} AS v FROM {d.table('+', end['table'])} AS t"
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
    return noun if n == 1 else noun + "s"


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
            out.append({**c, "not_counted": (str(e) or type(e).__name__).splitlines()[0][:160]})
            continue
        out.append({**c, "counts": judge({f: _int(row.get(f)) for f in FIELDS})})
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
    return {**base, "offer": k["offer"], "counts": {x: v for x, v in k.items() if x not in ("why_not", "warnings")},
            "warnings": list(k["why_not"]) + list(k["warnings"]), "line": line(c), "evidence": evidence(c),
            **({"bridge": bridge_name(c)} if k["offer"] == "accept" else {})}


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
    sel = ([f"'{c['from']['schema']}' AS from_system", f"'{c['from']['table']}' AS from_table"]
           + [f"p.{x} AS {q('from_' + k)}" for x, k in zip(ka, c["from"]["key"])]
           + [f"{_keytext('p', ka, d)} AS from_key", f"'{c['to']['schema']}' AS to_system", f"'{c['to']['table']}' AS to_table"]
           + [f"p.{x} AS {q('to_' + k)}" for x, k in zip(kb, c["to"]["key"])]
           + [f"{_keytext('p', kb, d)} AS to_key", f"'{c['rule']}' AS link_rule",
              f"'{c['from']['table']}.{c['from']['column']} = {c['to']['table']}.{c['to']['column']}' AS matched_on"])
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
                "why": f"the bridge tables could not be read ({(str(e) or type(e).__name__).splitlines()[0][:160]}); run the pipeline once"}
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
            if cd.get("bridge"):
                e["bridge"] = cd["bridge"]
        items.append(e)
    out = {"rule": f"D0 declared, D1 reference field (docs/XSYS1-DESIGN.md 3.4); offered at {round(100 * HOLDS)} % and "
                   f"{MIN_DISTINCT} or more values", "wording": WORDING, "candidates": items}
    if counted:
        out["summary"] = summary(result if isinstance(result, dict) else {"candidates": cands})
        out["hint"] = ("Nothing is linked by a rule, and a document link is never a relationship of the plan. Accept one "
                       "that holds in the Krusgraph item's Decide step; Create then builds its bridge table in gold.")
    else:
        out["hint"] = ("Names only. validate_plan on the same schemas counts each candidate on the rows and says which hold; "
                       "nothing is linked until a person accepts it.")
    return out
