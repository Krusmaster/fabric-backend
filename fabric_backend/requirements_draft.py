"""Business requirements, as a pasted list, matched to checked SAP tables, joins and measures by rules (round RQ1).

Written 19 November 2026 by round RQ1. The flow it serves (docs/REQUIREMENTS-TO-FABRIC.md): the business collects
requirements in a Copilot Workspace, Copilot summarises them as a list, someone pastes that list here, and Krusgraph
says for each line what the checked data can answer. Nothing is read from the Workspace: Microsoft Learn documents no
API for a Workspace's content (read 19 November 2026), so the list is pasted text.

    parse(text)                                   -> [{id, text}]  (R1, R2 ... in the order given)
    draft(plan, text, validation=None, schema="") -> {"rule_version", "requirements": [{id, text, state, ...}],
                                                      "counts", "feeds", "questions", "never"}

No AI and no language model: fixed word lists (SYNONYMS, in English and Swedish), the SAP pack's table names
(sap_pack.pack_table) and the plan's columns decide, so the same list and the same plan give the same answer, byte for
byte. A requirement gets one of four states:

- "answerable": every table, column and join it needs is in the plan, and the joins were counted and held
  (validate_plan's evidence: orphans 0), or no join is needed;
- "trap": answerable, but only by following a rule the answer states: a header amount that repeats on every line
  (VBAK.NETWR over VBAP rows), a join with rows that point at nothing, quantities in several units;
- "missing": a table or field it needs is not in the plan; the answer names it (LIKP.WADAT_IST, BSID ...);
- "unclear": the words do not decide (no measure, "sales" as invoiced or as ordered, "best" without a measure); the
  answer asks one question.

What it reads: the plan (names, keys, relationships) and, when given, validate_plan's counts. What it writes: nothing.
The T-SQL in the answer names columns only; no row value is read here or returned (the leak test is in
tests/test_rq1_requirements_draft.py). Personal-data columns (privacy rules) are never used: a customer is its number.

General rules (round RQ2, 11 December 2026): on a plan with no SAP order-to-cash table, a requirement is read by
fixed rules that work on any validated plan. The tables are the ones its words name (the plan's own table and column
names, through the inference's synonyms) and, for a value, the catalog data product its measure needs
(data_product_match); answer_query_draft (answers.tsql) writes the T-SQL over the safest join path; a period (per day,
month or year) groups by the date column the rules find. Rules RQ-G1 (a count), RQ-G2 (a sum or a value), RQ-G3 (an
average). Words neither set of rules reads are never dropped silently: a fixed list (UNREAD: a budget, an earlier
period, why, a forecast, a change, a share, a comparison, a date filter) and, on the general rules, every word that no
rule, table or column reads, each named on a line "not read: ...", and the requirement is then unclear, without a query.

What the answer feeds (`feeds`), each item with its requirement ids: the tables for gold_views_draft and
semantic_model_draft (their `tables=`), one example query per answerable requirement for create_data_agent (its
`requirements=` adds them to the agent's example queries, each query starting with "-- R1: ..."), and the measures a
semantic model would need, as a list to review (semantic_model_draft does not take them as input yet).
"""
from __future__ import annotations

import re

from .evidence import qi
from .infer import Plan

RULE_VERSION = "RQ1-1 (19 November 2026)"
STATES = ("answerable", "trap", "missing", "unclear")
MAX_REQUIREMENTS = 20
MAX_LINE_CHARS = 240
MAX_INPUT_CHARS = 8000
APPROVAL = ("A person approves: read each requirement's state and evidence, answer the questions, then run the next "
            "steps as dry runs. Nothing here writes to Fabric.")

# ------------------------------------------------------------------ the word lists (English and Swedish) ---------------
# Each entry is a regular-expression fragment matched at a word start in the lower-cased requirement. Order matters:
# the first measure that matches is the requirement's measure; open items and late deliveries come before revenue,
# because "unpaid invoices" names an invoice and "late deliveries per customer" is not revenue.
SYNONYMS: dict[str, tuple[str, ...]] = {
    # measures. SR3: the two flow measures come first, so "not invoiced" is not revenue and "open order items" not unpaid
    "not_invoiced": ("delivered but not invoiced", "delivered not invoiced", "delivered, not invoiced", "not invoiced",
                     "not yet invoiced", "not billed", "not yet billed", "unbilled", "uninvoiced",
                     "levererat men inte fakturerat", "levererat men ej fakturerat", "inte fakturerat", "ej fakturerat",
                     "ofakturerad"),
    "open_order_items": ("open order item", "open order line", "open orders", "order backlog", "not delivered",
                         "not yet delivered", "undelivered", "öppna orderrader", "öppna order", "ej levererad",
                         "inte levererad", "olevererad"),
    "open_items": ("unpaid", "not paid", "open invoice", "open item", "outstanding", "overdue", "receivable", "dso",
                   "days sales outstanding", "obetal", "förfall", "kundfordring", "utestående", "öppna fakturor",
                   "öppna poster", "ej betal"),
    "late_delivery": ("late deliver", "late shipment", "delayed", "delivered late", "on time", "on-time", "otif",
                      "delivery performance", "försen", "sena leveranser", "sen leverans", "leveransprecision",
                      "levererats för sent", "för sent"),
    "margin": ("margin", "profit", "contribution", "cost of", "costs", "marginal", "täckningsbidrag", "kostnad", "vinst"),
    "order_count": ("number of orders", "order count", "how many orders", "count of orders", "antal order",
                    "antalet order", "orderantal"),
    "order_value": ("order value", "order intake", "orders received", "booked", "bookings", "ordervärde",
                    "orderingång", "orderstock", "beställt värde"),
    "revenue": ("revenue", "turnover", "invoiced", "billed", "billing", "net sales", "intäkt", "omsättning",
                "fakturer", "nettoomsättning"),
    "quantity": ("quantity", "quantities", "volume", "units sold", "pieces", "kvantitet", "volym", "styck", "antal sålda"),
    "sales_word": ("sales", "sold", "försäljning", "sålt", "sålda"),
    "vague": ("best", "top", "worst", "performance", "kpi", "insight", "how are we doing", "overview", "bäst", "topp",
              "sämst", "översikt", "hur går det"),
    # dimensions
    "customer": ("customer", "client", "account", "sold-to", "sold to", "kund", "beställare"),
    "payer": ("payer", "betalare", "bill-to", "bill to", "fakturamottagare"),
    "ship_to": ("ship-to", "ship to", "varumottagare", "leveransadress"),
    "material": ("material", "product", "article", "sku", "artikel", "produkt", "vara", "varor"),
    "country": ("country", "countries", "land", "länder", "region", "market", "marknad"),
    "sales_org": ("sales org", "sales organisation", "sales organization", "säljorganisation", "vkorg"),
    "month": ("month", "monthly", "månad", "per månad", "månatlig"),
    "quarter": ("quarter", "kvartal"),
    "year": ("year", "yearly", "annual", "per år", "årlig", "årsvis"),
    "week": ("week", "weekly", "vecka", "veckovis"),
    "day": ("daily", "per day", "dag", "dagligen", "per dag"),
}
MEASURES = ("not_invoiced", "open_order_items", "open_items", "late_delivery", "margin", "order_count", "order_value", "revenue", "quantity")
GRAINS = ("day", "week", "month", "quarter", "year")

# RQ2: what neither the SAP rules nor the general rules read. Each group: the phrases (matched at word starts, in this
# order, so "vs budget" is a budget and not a comparison, and "last year" is an earlier period and not a grain), what
# it is, and why no query takes it. A requirement with one of them is unclear: the query would answer another question.
UNREAD: tuple[tuple[tuple[str, ...], str], ...] = (
    (("vs budget", "versus budget", "against budget", "compared to budget", "budget", "budgets", "mot budget",
      "budgeten"), "no rule reads a budget: the query would show the actual figure alone"),
    (("target", "targets", "goal", "goals", "mål", "målet", "målen"), "no rule reads a target or a goal"),
    (("last year", "previous year", "prior year", "year over year", "year-over-year", "yoy", "same period",
      "last month", "previous month", "last quarter", "förra året", "föregående år", "i fjol", "fjolåret",
      "förra månaden", "föregående månad"),
     "a comparison with an earlier period is not drafted: per month or per year gives each period"),
    (("why", "reason", "reasons", "cause", "causes", "varför", "orsak", "orsaker", "orsaken"),
     "a query gives numbers, not causes"),
    (("forecast", "forecasts", "predict", "prediction", "predicted", "projection", "projected", "next month",
      "next year", "next quarter", "prognos", "prognosen", "förutsäg", "nästa månad", "nästa år"),
     "these rules draft no forecast"),
    (("trend", "trends", "growth", "increase", "decrease", "change", "changes", "tillväxt", "ökning", "minskning",
      "förändring", "utveckling"), "a change between periods is not computed: per month or per year gives each period"),
    (("share", "percentage", "percent", "%", "ratio", "proportion", "andel", "andelen", "procent"),
     "a share, percentage or ratio is not computed"),
    (("vs", "versus", "compared", "compare", "comparison", "jämfört", "jämför", "jämförelse"),
     "a comparison is not drafted"),
    (("ytd", "year to date", "year-to-date", "mtd", "month to date", "this year", "this month", "today", "yesterday",
      "hittills i år", "i år", "idag", "i dag", "igår"), "no date filter is applied"),
)

# A small glossary of the SAP fields the rules use (the SAP pack names the tables; this names the fields).
FIELDS = {
    ("VBRK", "NETWR"): "net value of the billing document (header)", ("VBRP", "NETWR"): "net value of the billing item",
    ("VBRK", "FKDAT"): "billing date", ("VBRK", "KUNAG"): "sold-to party", ("VBRK", "KUNRG"): "payer",
    ("VBRK", "WAERK"): "document currency", ("VBRP", "MATNR"): "material", ("VBRP", "FKIMG"): "billed quantity",
    ("VBAK", "NETWR"): "net value of the sales order (header)", ("VBAP", "NETWR"): "net value of the order item",
    ("VBAK", "ERDAT"): "order creation date", ("VBAK", "KUNNR"): "sold-to party", ("VBAK", "WAERK"): "document currency",
    ("VBAK", "VBELN"): "sales document number", ("VBAP", "MATNR"): "material", ("VBAP", "KWMENG"): "order quantity",
    ("VBAP", "VRKME"): "sales unit", ("VBAK", "VKORG"): "sales organisation", ("VBRK", "VKORG"): "sales organisation",
    ("KNA1", "LAND1"): "customer's country", ("VBEP", "EDATU"): "requested delivery date of the schedule line",
    ("LIKP", "WADAT_IST"): "actual goods issue date", ("LIKP", "LFDAT"): "planned delivery date",
    ("LIKP", "ERDAT"): "date the delivery was created (not when it left)", ("VBAP", "WAVWR"): "cost of the item",
    ("BSID", "ZFBDT"): "baseline date for payment of an open customer item", ("BSAD", "AUGDT"): "clearing date",
}


def _norm_words(text: str) -> str:
    return " " + re.sub(r"[^0-9a-zåäöéü\-]+", " ", str(text).lower()).strip() + " "


def _has(text: str, key: str) -> bool:
    return any(re.search(r"(?<![0-9a-zåäöéü])" + re.escape(w), text) for w in SYNONYMS[key])


def unread(text: str) -> tuple[str, list[str]]:
    """(the text without the UNREAD phrases, one line "not read: ..." per phrase found), by the fixed list alone."""
    t = " " + re.sub(r"[^0-9a-zåäöéü\-%]+", " ", str(text).lower().replace("%", " % ")).strip() + " "   # "%" a word
    lines = []
    for phrases, why in UNREAD:
        for w in sorted(phrases, key=len, reverse=True):            # "mot budget" before "budget"
            pat = r"(?<![0-9a-zåäöéü\-])" + re.escape(w) + r"(?![0-9a-zåäöéü])"
            if re.search(pat, t):
                lines.append(f"not read: {w} ({why})")
                t = re.sub(pat, " ", t)
    return re.sub(r"\s+", " ", t).strip(), lines


# ------------------------------------------------------------------ the input ----------------------------------------

_BULLET = re.compile(r"^\s*(?:[-*•–·>]+|\d{1,3}[.)]|[a-zA-Z][.)]|\[[ xX]\])\s*")
_OWN_ID = re.compile(r"^\s*(?:R|K|REQ|KRAV)[- ]?(\d{1,3})\s*[:.)-]\s*", re.IGNORECASE)


def parse(text) -> list[dict]:
    """[{id, text}] from pasted text (one requirement per line; bullets, numbers and checkboxes are dropped; headings,
    blank lines and lines ending in ':' are skipped) or a list of strings. Ids are R1, R2 ... in the order given; an
    own id like "R7:" or "Krav 7:" is kept as the text's start but the id stays the position, so it is stable."""
    if isinstance(text, (list, tuple)):
        lines = [str(x) for x in text if x is not None]
    else:
        lines = str(text or "")[:MAX_INPUT_CHARS].splitlines()
    out = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.endswith(":") or set(line) <= set("-=*_ "):
            continue
        while _BULLET.match(line) and _BULLET.sub("", line, count=1) != line:     # "- [x] 2. ..." as well
            line = _BULLET.sub("", line, count=1)
        line = line.strip().strip("*_").strip()
        line = _OWN_ID.sub("", line).strip()
        if len(line) < 3:
            continue
        out.append(line[:MAX_LINE_CHARS])
        if len(out) >= MAX_REQUIREMENTS:
            break
    return [{"id": f"R{i}", "text": t} for i, t in enumerate(out, 1)]


def understand(text: str) -> dict:
    """{measure, measures, dims, grain, role, vague}: what the words say, by SYNONYMS alone."""
    t = _norm_words(text)
    measures = [m for m in MEASURES if _has(t, m)]
    if "revenue" in measures and "open_items" in measures:            # "unpaid invoices": the invoice is the open item
        measures.remove("revenue")
    for flow in ("not_invoiced", "open_order_items"):                  # SR3: "not invoiced" names an invoice, not revenue
        if flow in measures:
            measures = [m for m in measures if m not in ("revenue", "open_items", "order_count", "order_value")]
            if flow == "not_invoiced" and "open_order_items" in measures:
                measures.remove("open_order_items")                    # "delivered but not invoiced" is one measure
            break
    if "revenue" in measures and "late_delivery" in measures:
        measures.remove("revenue")
    if "order_value" in measures and "order_count" in measures:
        measures.remove("order_value")
    dims = [d for d in ("customer", "material", "country", "sales_org") if _has(t, d)]
    role = "payer" if _has(t, "payer") else "ship_to" if _has(t, "ship_to") else "sold_to"
    if role != "sold_to" and "customer" not in dims:
        dims.insert(0, "customer")
    grain = next((g for g in GRAINS if _has(t, g)), None)
    return {"measure": measures[0] if measures else None, "measures": measures, "dims": dims, "grain": grain,
            "role": role, "sales_word": _has(t, "sales_word"), "vague": _has(t, "vague")}


# ------------------------------------------------------------------ the plan -----------------------------------------

class _Plan:
    """The plan's SAP tables by pack name, its columns and the counted evidence, for the rules below."""

    def __init__(self, plan: Plan, validation: dict | None):
        from . import privacy, sap_pack
        self.plan = plan
        self.by_pack: dict[str, str] = {}
        for t in plan.schema:
            found = sap_pack.pack_table(t.name)
            if found and found not in self.by_pack:
                self.by_pack[found] = t.name
        from .prefixed_names import plain                          # LEFT1: VBAK~KUNNR in VBAK is KUNNR
        self.cols = {t.name: {plain(t.name, c).upper(): c for c in t.column_names} for t in plan.schema}
        self.personal = {(t.lower(), c.lower()) for t, c in privacy.personal_columns(plan.schema)}
        self.validation = validation
        self.links = {}
        for r in (validation or {}).get("relationships") or []:
            self.links[(r["source"].lower(), tuple(c.upper() for c in r["columns"]), r["target"].lower())] = r
        self.keys = {k["table"].lower(): k for k in (validation or {}).get("keys") or []}
        self.levels = {(f["header"].lower(), f["line"].lower()): f
                       for f in ((validation or {}).get("amount_levels") or {}).get("findings") or []}

    def table(self, pack: str) -> str | None:
        return self.by_pack.get(pack)

    def col(self, pack: str, column: str) -> str | None:
        t = self.table(pack)
        if not t:
            return None
        c = self.cols[t].get(column.upper())
        if c and (t.lower(), c.lower()) in self.personal:
            return None
        return c

    def relationship(self, src_pack: str, tgt_pack: str, first: str | None = None):
        from .prefixed_names import plain
        s, t = self.table(src_pack), self.table(tgt_pack)
        if not s or not t:
            return None
        found = [r for r in self.plan.relationships if r.source == s and r.target == t]
        if first:
            found = [r for r in found if any(plain(s, c).upper() == first.upper() for c in r.source_cols)] or found
        return found[0] if found else None

    def link_evidence(self, r) -> dict:
        """{state: checked | failed | not_checked, rows, orphans, verdict} for one relationship: counts only."""
        v = self.links.get((r.source.lower(), tuple(c.upper() for c in r.source_cols), r.target.lower()))
        on = " AND ".join(f"{r.source}.{a} = {r.target}.{b}" for a, b in zip(r.source_cols, r.target_cols))
        base = {"join": f"{r.source} → {r.target}", "on": on, "rule": r.rule}
        if self.validation is None:
            return {**base, "state": "not_checked", "verdict": "not counted: validate=false"}
        if v is None or v.get("orphans") is None:
            return {**base, "state": "not_checked", "verdict": (v or {}).get("verdict") or "not counted in this call"}
        n = int(v.get("orphans") or 0)
        return {**base, "state": "failed" if n else "checked", "rows": v.get("rows_with_value"), "orphans": n,
                "verdict": v.get("verdict")}

    def key_evidence(self, table: str) -> dict:
        k = self.keys.get(table.lower())
        cols = list((self.plan.keys.get(table) or ([], ""))[0])
        if self.validation is None or k is None:
            return {"table": table, "key": cols, "state": "not_checked"}
        ok = int(k.get("nulls") or 0) == 0 and k.get("distinct") == k.get("rows")
        return {"table": table, "key": cols, "state": "checked" if ok else "failed", "verdict": k.get("verdict")}


# ------------------------------------------------------------------ the rules ----------------------------------------
# One dataset per measure: the SAP header and item tables, the amount, the date and the customer's field per role.
DATASETS = {
    "revenue": {"header": "VBRK", "item": "VBRP", "amount": "NETWR", "currency": "WAERK", "date": "FKDAT",
                "customer": {"sold_to": "KUNAG", "payer": "KUNRG"}, "what": "invoiced net value (billing documents)",
                "rule": "RQ-M1"},
    "order_value": {"header": "VBAK", "item": "VBAP", "amount": "NETWR", "currency": "WAERK", "date": "ERDAT",
                    "customer": {"sold_to": "KUNNR"}, "what": "net value of the sales orders", "rule": "RQ-M2"},
    "order_count": {"header": "VBAK", "item": "VBAP", "count": "VBELN", "date": "ERDAT",
                    "customer": {"sold_to": "KUNNR"}, "what": "number of sales orders", "rule": "RQ-M3"},
    "quantity": {"header": "VBAK", "item": "VBAP", "quantity": "KWMENG", "unit": "VRKME", "date": "ERDAT",
                 "customer": {"sold_to": "KUNNR"}, "what": "ordered quantity (sales order items)", "rule": "RQ-M4"},
}
GRAIN_SQL = {"month": 6, "year": 4, "day": 8}


def _period(expr: str, grain: str | None) -> str | None:
    """The period of a date, a datetime or SAP's 'YYYYMMDD' text as text: the same in T-SQL, Spark SQL and SQLite."""
    n = GRAIN_SQL.get(grain or "")
    if n:
        return f"SUBSTRING(REPLACE(CAST({expr} AS VARCHAR(30)), '-', ''), 1, {n})"
    return None


def _missing(what: str, pack: str, column: str | None = None, alt: str = "") -> dict:
    from . import sap_pack
    en = (sap_pack.load("sap")["tables"].get(pack) or {}).get("en", "")
    field = f"{pack}.{column}" if column else pack
    meaning = FIELDS.get((pack, column or ""), en)
    return {"field": field, "what": meaning or what, "why": what, **({"or": alt} if alt else {})}


def _question(req: dict, u: dict, ask: str, rule: str) -> dict:
    return {**req, "state": "unclear", "question": ask, "understood": _said(u), "rule": rule}


def _said(u: dict) -> str:
    parts = [u["measure"] or "no measure"]
    if u["dims"]:
        parts.append("by " + ", ".join(u["dims"]))
    if u["grain"]:
        parts.append("per " + u["grain"])
    return " ".join(parts)


def _unread_question(req: dict, u: dict, lines: list[str], rule: str) -> dict:
    """RQ2: a line with words the rules do not read is unclear: it gets no query, and each such word is named."""
    words = "; ".join(x[len("not read: "):].split(" (")[0] for x in lines)
    rest = (f"Without it the line reads as {_said(u)}: write it so and paste the list again"
            if u["measure"] or u["dims"] or u["grain"] else
            "Write what can be counted or summed (a count, a total or an average, per something the data has) as a line "
            "of its own")
    return {**req, "state": "unclear", "understood": _said(u), "rule": rule, "not_read": lines,
            "question": f"These rules do not read: {words}. {rest}, and do the rest by hand."}


def _one(req: dict, P: _Plan, schema: str) -> dict:
    rest, lines = unread(req["text"])
    if lines:
        return _unread_question(req, understand(rest), lines, "RQ-U8")
    u = understand(req["text"])
    m = u["measure"]
    if len(u["measures"]) > 1:
        return _question(req, u, f"This line asks for {' and '.join(u['measures'])}. Which one first? Write one measure "
                                 "per line and paste the list again.", "RQ-U1")
    if m is None and u["sales_word"]:
        return _question(req, u, "Sales as invoiced revenue (billing documents, VBRK) or as order value (sales orders, "
                                 "VBAK)? Write 'revenue' or 'order value' and paste the list again.", "RQ-U2")
    if m is None and u["vague"]:
        return _question(req, u, "Best or top by which measure: revenue, order value, number of orders or quantity? "
                                 "And over which period?", "RQ-U3")
    if m is None:
        return _question(req, u, "Which number should this show (revenue, order value, number of orders, quantity, "
                                 "late deliveries or unpaid invoices), and per what?", "RQ-U4")
    if m in ("open_order_items", "not_invoiced"):
        return _flow_items(req, u, P, schema, m)
    if m == "open_items":
        return _open_items(req, u, P)
    if m == "late_delivery":
        return _late(req, u, P, schema)
    if m == "margin":
        return {**req, "state": "missing", "understood": _said(u), "rule": "RQ-X3",
                "missing": [_missing("a margin needs a cost per item", "VBAP", "WAVWR",
                                     "the pricing conditions (PRCD_ELEMENTS or KONV) with their cost condition")],
                "say": "A margin needs the cost of what was sold; the SAP demo has net values only."}
    return _amounts(req, u, P, schema, m)


FLOW_RULES = {"open_order_items": ("RQ-M6", "open", "order items with no delivery item in the document flow (VBFA)"),
              "not_invoiced": ("RQ-M7", "not_invoiced", "order items with a delivery and no invoice in the document flow (VBFA)")}


def _flow_items(req: dict, u: dict, P: _Plan, schema: str, m: str) -> dict:
    """SR3: open order items (RQ-M6) and delivered, not invoiced (RQ-M7), counted through the document flow as
    sap_flow reads it: whether a next document exists, never a sum through VBFA."""
    from . import sap_flow
    rule, which, what = FLOW_RULES[m]
    need = [_missing("the order items", "VBAP")] if not P.table("VBAP") else []
    if not P.table("VBFA"):
        need.append(_missing("the document flow says which order items have a delivery and an invoice", "VBFA"))
    if need or not sap_flow.applies(P.plan):
        return {**req, "state": "missing", "understood": _said(u), "rule": rule,
                "missing": need or [_missing("the document flow's columns", "VBFA")]}
    if u["dims"] and set(u["dims"]) - {"customer"}:
        return _question(req, u, f"This rule counts {what} per customer and per day, month or year. Which of those do "
                                 "you mean?", "RQ-U7")
    period = _period(f"i.{qi(P.col('VBAP', 'ERDAT'))}", u["grain"]) if u["grain"] in GRAIN_SQL and P.col("VBAP", "ERDAT") else None
    sql = sap_flow.open_items_sql(P.plan, schema, which, "customer" in u["dims"], period)
    cats = sap_flow.categories()
    notes = [f"Counted per order item (VBAP) through VBFA, which is many to many: whether a next document exists, never a "
             f"sum through the flow. Document categories as the SAP pack documents them for SAP ECC (delivery "
             f"{', '.join(cats['delivery'])}; invoice {', '.join(cats['invoice'])}): confirm they are yours.",
             "What counts as late or overdue is not set here: validate_plan's sap_flow shows these rows by age."]
    if u["grain"] and not period:
        notes.append(f"Per {u['grain']} is not drafted here: day, month or year of the order item's creation date (VBAP.ERDAT).")
    return {**req, "state": "answerable", "understood": _said(u), "rule": rule, "measure": what,
            "key": P.key_evidence(P.table("VBAP")), "checked": False, "notes": notes,
            "columns": ["VBFA.VBTYP_V, VBTYP_N (document categories)", "VBAP.MANDT, VBELN, POSNR (the order item)"],
            "tables": sorted(P.table(x) for x in ("VBAP", "VBFA", "VBAK") if P.table(x)), "query": f"-- {req['id']}: "
            f"{req['text']}\n-- {what}; rule {rule} ({sap_flow.RULE_VERSION})\n{sql}"}


def _open_items(req: dict, u: dict, P: _Plan) -> dict:
    has = [t for t in ("BSID", "BSAD", "BSEG", "ACDOCA") if P.table(t)]
    if not has:
        return {**req, "state": "missing", "understood": _said(u), "rule": "RQ-X1",
                "missing": [_missing("open customer items say which invoices are unpaid", "BSID",
                                     alt="BSAD (cleared items) with BSEG.AUGDT, or ACDOCA with its clearing date; in "
                                         "S/4HANA the open items are in ACDOCA")],
                "say": "Billing documents say what was invoiced, not what was paid: the payments are in accounting."}
    return {**req, "state": "unclear", "understood": _said(u), "rule": "RQ-X1b", "tables": has,
            "question": "Unpaid on which date: today, or at the end of each month? And overdue from the baseline date "
                        "(ZFBDT) plus the payment terms, or from the invoice date?"}


def _late(req: dict, u: dict, P: _Plan, schema: str) -> dict:
    need = []
    if not P.table("LIKP"):
        need.append(_missing("deliveries", "LIKP"))
    if not P.table("VBEP"):
        need.append(_missing("the requested date is on the schedule line", "VBEP"))
    elif not P.col("VBEP", "EDATU"):
        need.append(_missing("the requested date", "VBEP", "EDATU"))
    if P.table("LIKP") and not P.col("LIKP", "WADAT_IST"):
        need.append(_missing("when the goods actually left; LIKP.ERDAT is when the delivery was created", "LIKP",
                             "WADAT_IST", "LIKP.LFDAT (planned delivery date) says when it was due, not when it left"))
    if need:
        return {**req, "state": "missing", "understood": _said(u), "rule": "RQ-X2", "missing": need,
                "say": "A late delivery compares the date the customer asked for with the date the goods left."}
    joins = [P.relationship("LIPS", "LIKP", "VBELN"), P.relationship("LIPS", "VBAP", "VGBEL"), P.relationship("VBEP", "VBAP")]
    if not all(joins):
        return {**req, "state": "missing", "understood": _said(u), "rule": "RQ-X2",
                "missing": [_missing("the delivery items' link to the order items", "LIPS", "VGBEL")]}
    ev = [P.link_evidence(r) for r in joins]
    lk, li, ep = (lambda c: P.col("LIKP", c)), (lambda c: P.col("LIPS", c)), (lambda c: P.col("VBEP", c))
    shipped, requested = f"REPLACE(CAST(d.{qi(lk('WADAT_IST'))} AS VARCHAR(30)), '-', '')", "REPLACE(CAST(e.requested AS VARCHAR(30)), '-', '')"
    select, group = [f"d.{qi(lk('MANDT'))} AS client"], [f"d.{qi(lk('MANDT'))}"]
    if "customer" in u["dims"] and lk("KUNAG"):
        select.append(f"d.{qi(lk('KUNAG'))} AS customer")
        group.append(f"d.{qi(lk('KUNAG'))}")
    if u["grain"] in GRAIN_SQL:
        per = _period(f"d.{qi(lk('WADAT_IST'))}", u["grain"])
        select.append(f"{per} AS {u['grain']}")
        group.append(per)
    r_li, r_ep = joins[1], joins[2]
    on_d = " AND ".join(f"l.{qi(x)} = d.{qi(y)}" for x, y in zip(joins[0].source_cols, joins[0].target_cols))
    on_e = " AND ".join(f"l.{qi(x)} = e.{qi(y)}" for x, y in zip(r_li.source_cols, r_li.target_cols))
    ecols = ", ".join(qi(c) for c in r_ep.source_cols)
    sql = (f"-- {req['id']}: {req['text']}\n-- delivery items that left after the first requested date; rules RQ-M5 "
           f"({RULE_VERSION}); no row value here\n"
           f"SELECT {', '.join(select)}, COUNT(*) AS late_items, COUNT(DISTINCT d.{qi(lk('VBELN'))}) AS deliveries_with_late_items\n"
           f"FROM {_t(schema, P.table('LIPS'))} AS l\nJOIN {_t(schema, P.table('LIKP'))} AS d ON {on_d}\n"
           f"JOIN (SELECT {ecols}, MIN({qi(ep('EDATU'))}) AS requested FROM {_t(schema, P.table('VBEP'))} GROUP BY {ecols}) AS e ON {on_e}\n"
           f"WHERE {shipped} > {requested}\nGROUP BY {', '.join(group)}")
    traps = ["An order item can have several schedule lines (VBEP): the query compares with the first requested date "
             "(MIN(EDATU)) per item, so no line is counted twice."]
    failed = [e for e in ev if e["state"] == "failed"]
    traps_shown = [f"{e['orphans']} row(s) of {e['join']} point at nothing: the join leaves them out." for e in failed]
    return {**req, "state": "trap" if failed else "answerable", "understood": _said(u), "rule": "RQ-M5",
            "measure": "late delivery items", "joins": ev, "traps": traps_shown, "notes": traps,
            "key": P.key_evidence(P.table("LIPS")), "checked": all(e["state"] != "not_checked" for e in ev),
            "columns": ["LIKP.WADAT_IST (actual goods issue date)", "VBEP.EDATU (requested delivery date)"],
            "tables": sorted(P.table(t) for t in ("LIKP", "LIPS", "VBAP", "VBEP")), "query": sql}


def _amounts(req: dict, u: dict, P: _Plan, schema: str, m: str) -> dict:
    ds = DATASETS[m]
    h, i = P.table(ds["header"]), P.table(ds["item"])
    line_level = "material" in u["dims"] or m == "quantity"
    need = []
    if not h:
        need.append(_missing(ds["what"], ds["header"]))
    if line_level and not i:
        need.append(_missing("per material needs the items", ds["item"]))
    if need:
        return {**req, "state": "missing", "understood": _said(u), "rule": ds["rule"], "missing": need}
    if u["role"] == "ship_to":
        return _question(req, u, "The ship-to party is on the delivery (LIKP.KUNNR) and in the partner rows (VBPA, "
                                 "PARVW WE), not on this document's header. Use the sold-to party instead, or the "
                                 "deliveries?", "RQ-U5")
    cust_col = ds["customer"].get(u["role"])
    if "customer" in u["dims"] and not cust_col:
        return _question(req, u, f"The {u['role'].replace('_', '-')} of a sales order is a partner row (VBPA, PARVW "
                                 "RG), not a header field. Use the sold-to party (VBAK.KUNNR) instead?", "RQ-U6")
    out = {**req, "understood": _said(u), "rule": ds["rule"], "measure": ds["what"]}
    a, b = "h", "i"
    fact, fact_pack = (i, ds["item"]) if line_level else (h, ds["header"])
    alias = b if line_level else a
    select, group, cols_used, missing, traps, joins = [], [], [], [], [], []
    hc = lambda c: P.col(ds["header"], c)                          # noqa: E731
    ic = lambda c: P.col(ds["item"], c)                            # noqa: E731
    from . import draft_totals as _draft                         # LEFT1: KRUSGRAPH_TRUE_TOTALS, the rows and the sign of the other drafts
    counts = _draft.source_sql(P.plan, fact, lambda t: _t(schema, t), qi, tsql=True)
    client = hc("MANDT")
    if client:
        select.append(f"{a}.{qi(client)} AS client")
        group.append(f"{a}.{qi(client)}")
    if "customer" in u["dims"]:
        c = hc(cust_col)
        if not c:
            missing.append(_missing("the customer", ds["header"], cust_col))
        else:
            select.append(f"{a}.{qi(c)} AS customer")
            group.append(f"{a}.{qi(c)}")
            cols_used.append(f"{ds['header']}.{cust_col} ({FIELDS.get((ds['header'], cust_col), 'customer')})")
            if u["role"] == "sold_to" and m == "revenue" and hc("KUNRG"):
                traps.append("Customer here is the sold-to party (VBRK.KUNAG); the payer (VBRK.KUNRG) can be another "
                             "customer. Write 'payer' in the requirement to use the payer.")
    if "country" in u["dims"]:
        r = P.relationship(ds["header"], "KNA1", cust_col or "KUNNR")
        land = P.col("KNA1", "LAND1")
        if not r or not land:
            missing.append(_missing("the customer's country", "KNA1", "LAND1"))
        else:
            joins.append(P.link_evidence(r))
            select.append(f"k.{qi(land)} AS country")
            group.append(f"k.{qi(land)}")
            cols_used.append("KNA1.LAND1 (customer's country)")
    if "sales_org" in u["dims"]:
        c = hc("VKORG")
        if not c:
            missing.append(_missing("the sales organisation", ds["header"], "VKORG"))
        else:
            select.append(f"{a}.{qi(c)} AS sales_org")
            group.append(f"{a}.{qi(c)}")
    if "material" in u["dims"]:
        c = ic("MATNR")
        if not c:
            missing.append(_missing("the material", ds["item"], "MATNR"))
        else:
            select.append(f"{b}.{qi(c)} AS material")
            group.append(f"{b}.{qi(c)}")
            cols_used.append(f"{ds['item']}.MATNR (material)")
    if u["grain"]:
        d = hc(ds["date"])
        per = _period(f"{a}.{qi(d)}", u["grain"]) if d else None
        if not d:
            missing.append(_missing("the date", ds["header"], ds["date"]))
        elif per is None:
            return _question(req, u, f"Per {u['grain']}: Krusgraph's rules group by day, month or year. Which one?",
                             "RQ-U7")
        else:
            select.append(f"{per} AS {u['grain']}")
            group.append(per)
            cols_used.append(f"{ds['header']}.{ds['date']} ({FIELDS.get((ds['header'], ds['date']), 'date')})")
    if m in ("revenue", "order_value"):
        amt = (ic if line_level else hc)(ds["amount"])
        cur = hc(ds["currency"])
        if not amt:
            missing.append(_missing(ds["what"], fact_pack, ds["amount"]))
        else:
            signed = (counts or {}).get("signed", {}).get(amt)
            select.insert(0, f"SUM({alias}.{qi(_draft.signed_as(amt, amt, signed) if signed else amt)}) AS net_value")
            cols_used.insert(0, f"{fact_pack}.{ds['amount']} ({FIELDS.get((fact_pack, ds['amount']), 'amount')})")
            if cur:
                select.append(f"{a}.{qi(cur)} AS currency")
                group.append(f"{a}.{qi(cur)}")
        if line_level:
            lv = P.levels.get((h.lower(), i.lower()))
            how = ""
            if lv and lv.get("rows_per_header"):
                rp = lv["rows_per_header"]
                how = (f" In the data, {ds['item']} has {rp.get('avg_lines')} rows per {ds['header']} row on average "
                       f"and up to {rp.get('max_lines')}.")
            traps.insert(0, f"{ds['header']}.{ds['amount']} is the whole document's value and repeats on every "
                            f"{ds['item']} row: summing it per material counts each document once per line. Sum "
                            f"{ds['item']}.{ds['amount']} instead (done in the query below).{how}")
    elif m == "order_count":
        c = hc(ds["count"])
        select.insert(0, f"COUNT(DISTINCT {a}.{qi(c)}) AS orders")
        cols_used.insert(0, f"{ds['header']}.VBELN (sales document number)")
    elif m == "quantity":
        q, unit = ic(ds["quantity"]), ic(ds["unit"])
        if not q:
            missing.append(_missing("the quantity", ds["item"], ds["quantity"]))
        else:
            select.insert(0, f"SUM({b}.{qi(q)}) AS quantity")
            cols_used.insert(0, f"{ds['item']}.{ds['quantity']} (order quantity)")
            if unit:
                select.append(f"{b}.{qi(unit)} AS unit")
                group.append(f"{b}.{qi(unit)}")
                traps.append("Quantities are in different units (VRKME): the query sums per unit; never add pieces "
                             "and kilograms.")
    if missing:
        return {**out, "state": "missing", "missing": missing}
    frm = f"FROM {'(' + counts['sql'] + ')' if counts else _t(schema, fact)} AS {alias}"
    if line_level:
        r = P.relationship(ds["item"], ds["header"], "VBELN")
        if not r:
            return {**out, "state": "missing", "missing": [_missing("the items' link to their header", ds["item"])]}
        e = P.link_evidence(r)
        joins.insert(0, e)
        on = " AND ".join(f"{b}.{qi(x)} = {a}.{qi(y)}" for x, y in zip(r.source_cols, r.target_cols))
        frm += f"\nJOIN {_t(schema, h)} AS {a} ON {on}"
        if e["state"] == "failed":
            traps.append(f"{e['orphans']} {ds['item']} row(s) point at no {ds['header']} row ({e['verdict']}): the "
                         "join leaves them out. In silver they go to quarantine with the reason; decide in the "
                         "review whether that is right.")
    if any(x.startswith("k.") for x in group):
        r = P.relationship(ds["header"], "KNA1", cust_col or "KUNNR")
        on = " AND ".join(f"{a}.{qi(x)} = k.{qi(y)}" for x, y in zip(r.source_cols, r.target_cols))
        frm += f"\n{'LEFT ' if _draft.on() else ''}JOIN {_t(schema, P.table('KNA1'))} AS k ON {on}"
        if joins and joins[-1]["state"] == "failed":
            traps.append(f"{joins[-1]['orphans']} {ds['header']} row(s) name a customer that is not in KNA1: "
                         + ("they are kept, with no country." if _draft.on() else "the join leaves them out."))
    sql = (f"-- {req['id']}: {req['text']}\n-- {ds['what']}; rules {ds['rule']} ({RULE_VERSION}); no row value here\n"
           f"SELECT {', '.join(select)}\n{frm}\nGROUP BY {', '.join(group)}")
    out["key"] = P.key_evidence(fact)
    out["joins"] = joins
    out["columns"] = cols_used
    out["traps"] = traps if any("repeats" in t or "point at no" in t or "units" in t or "name a customer" in t
                                for t in traps) else []
    out["notes"] = [t for t in traps if t not in out["traps"]]
    out["notes"] += _total_notes(P.plan, fact, ds, m, counts)
    out["state"] = "trap" if out["traps"] else "answerable"
    out["tables"] = sorted({fact, h} | ({P.table("KNA1")} if "country" in u["dims"] else set()))
    out["query"] = sql
    unchecked = [j for j in joins if j["state"] == "not_checked"] + ([out["key"]] if out["key"]["state"] == "not_checked" else [])
    if unchecked:
        out["checked"] = False
        out["notes"].append("Not counted yet: validate_plan (or this tool with validate=true) counts it against the rows.")
    else:
        out["checked"] = True
    return out


def _total_notes(plan, fact: str, ds: dict, m: str, counts: dict | None) -> list[str]:
    """DRAFTSUM1: what this total leaves out or still counts, in answer_query_draft's words; [] with KRUSGRAPH_TRUE_TOTALS off."""
    from . import gold_totals
    from .prefixed_names import plain
    if not gold_totals.on():
        return []
    amt = next((c for c in plan.schema[fact].column_names if plain(fact, c).upper() == ds["amount"].upper()), None) if m in ("revenue", "order_value") else None
    out = gold_totals.assumptions(plan, fact, (fact, amt) if amt else None, "sum", {fact: counts}) + gold_totals.sign_notes(plan, [fact])
    return [x[0].upper() + x[1:] + "." for x in dict.fromkeys(out)]


def _t(schema: str, table: str) -> str:
    return f"{qi(schema)}.{qi(table)}" if schema else qi(table)


# ------------------------------------------------------------------ the general rules (RQ2) -----------------------------
# On a plan with no SAP order-to-cash table. answer_query_draft (answers.tsql) writes the query; these rules choose the
# tables, the period and the date, and name every word nobody reads.
GENERAL_RULE_VERSION = "RQ2-2 (29 December 2026)"
GENERAL_RULES = {"count": ("RQ-G1", "number of"), "sum": ("RQ-G2", "sum of"), "avg": ("RQ-G3", "average of")}
# Words that carry no meaning of their own in a requirement (English and Swedish): read, never named as unread.
STOP = frozenset("""a an the of for in on at and or by per each every with to from our my we us i you all show list
see view give get want need needs would like should could can be is are was were do does have has me it its that this
these those as so then also please report dashboard overview what which how many much who where when
en ett den det de av för på i och eller med till från vår våra vårt vi oss alla visa lista se ge få vill behöver
skulle kan ska är var har som så också hur många mycket vem vad vilka vilken vilket där när rapport""".split())
# The measures the general rules cannot write: their own rule exists for SAP order to cash only (RQ-X0).
SAP_ONLY = {"open_items": "unpaid or overdue items need a clearing date and payment terms",
            "late_delivery": "a late delivery compares the requested date with the date the goods left",
            "margin": "a margin needs the cost of what was sold",
            "open_order_items": "open order items are read from the SAP document flow (VBFA)",
            "not_invoiced": "delivered, not invoiced is read from the SAP document flow (VBFA)"}


def _marker_patterns() -> list[re.Pattern]:
    from . import answers
    words = set()
    for group in (answers.COUNT, answers.SUM, answers.AVG, answers.VALUE, answers.MOST, answers.LATEST, answers.GROUP):
        for phrase in group:
            words |= set(phrase.split())
    for g in GRAINS:
        for phrase in SYNONYMS[g]:
            words |= set(phrase.split())
    return [re.compile(w) for w in sorted(words)]


def _dates(plan: Plan, table: str) -> list[str]:
    from . import answers
    return [c for c in plan.schema[table].column_names if answers._type(plan.schema[table], c) in answers.DATES]


def _read_words(plan: Plan, text: str) -> tuple[list[str], list[tuple[str, str]], list[str]]:
    """(the tables the words name, the columns they name, the words nothing reads) by the plan's names and the
    inference's synonyms (answers' own lookups), the query markers, the grain words and STOP."""
    from . import answers
    everything = [t.name for t in plan.schema]
    ws = answers._words(text)
    markers = _marker_patterns()
    tables: list[str] = []
    columns: list[tuple[str, str]] = []
    left: list[str] = []
    i = 0
    while i < len(ws):
        w, nxt = ws[i], (ws[i + 1] if i + 1 < len(ws) else None)
        if nxt:
            two_t = answers._table_for(w + "_" + nxt, everything) or (
                answers._phrase_table([w, nxt], everything) if nxt in answers.LINE_WORDS else None)
            two_c = None if two_t else answers._column_for(w + "_" + nxt, plan, everything)
            if two_t or two_c:
                tables.append(two_t or two_c[0])
                if two_c:
                    columns.append(two_c)
                i += 2
                continue
        t = answers._table_for(w, everything)
        c = None if t else answers._column_for(w, plan, everything)
        if t or c:
            tables.append(t or c[0])
            if c:
                columns.append(c)
        elif w not in STOP and not w.isdigit() and not any(m.fullmatch(w) for m in markers):
            left.append(w)
        elif w.isdigit():
            left.append(w)                                   # a number: answers names it unless it is a top N
        i += 1
    return list(dict.fromkeys(tables)), columns, left


def _general_said(a: dict, grain: str | None) -> str:
    u = a["understood"]
    what = {"count": f"number of {a['root']}", "sum": "sum", "avg": "average"}.get(u.get("aggregate"), "rows")
    vc = a.get("value_column") or {}
    if u.get("aggregate") in ("sum", "avg") and vc.get("found") is False:
        what += " of " + vc["offered"]
    elif u.get("aggregate") in ("sum", "avg") and a.get("measure"):
        what += " of " + ".".join(a["measure"])
    by = u.get("group_table") or ".".join(u.get("group_column") or []) or ""
    return what + (f" by {by}" if by else "") + (f" per {grain}" if grain else "")


def _with_period(sql: str, alias: str | None, once: bool, column: str, grain: str) -> str | None:
    """answers' T-SQL with a period column added in front and grouped and ordered by it; None where the query sums
    once per row in a sub-select (the date would have to enter it) or the date's table is not in the query."""
    if once or alias is None:
        return None
    per = _period(f"{alias}.{qi(column)}", grain)
    lines = sql.split("\n")
    lines[0] = re.sub(r"^SELECT (TOP \(\d+\) )?", lambda m: f"SELECT {m.group(1) or ''}{per} AS {qi(grain)}, ", lines[0])
    if any(x.startswith("GROUP BY ") for x in lines):
        lines = [f"GROUP BY {per}, " + x[len("GROUP BY "):] if x.startswith("GROUP BY ") else x for x in lines]
    else:
        at = next((k for k, x in enumerate(lines) if x.startswith("ORDER BY ")), len(lines))
        lines.insert(at, f"GROUP BY {per}")
    if any(x.startswith("ORDER BY ") for x in lines):
        lines = [f"ORDER BY {per}, " + x[len("ORDER BY "):] if x.startswith("ORDER BY ") else x for x in lines]
    else:
        lines.append(f"ORDER BY {per}")
    return "\n".join(lines)


def _general(req: dict, plan: Plan, P: _Plan, schema: str, products: dict | None) -> dict:
    """One requirement on a plan no SAP rule reads: the general rules RQ-G1 to RQ-G3, or the reason there is no query."""
    from . import answers
    from . import data_product_match as dpm
    from .infer import PlanInputError
    rest, lines = unread(req["text"])
    u = understand(rest)
    amount = None                                             # FIX6: "quantity per product" is a sum, never a count of rows
    if u["measure"] not in SAP_ONLY:
        from . import quantity_reading
        amount = quantity_reading.read(plan, rest, u["grain"])
        if amount and amount.get("text"):
            rest = amount["text"]
    tables, columns, left = _read_words(plan, rest)
    if amount and amount.get("column"):                       # its table first: the column is read there
        tables = [amount["column"][0]] + [t for t in tables if t != amount["column"][0]]
    if u["measure"] in SAP_ONLY:                              # DP2: the catalog product it needs, and the SAP-only rule
        x = {**req, "state": "missing", "understood": _said(u), "rule": "RQ-X0",
             "not_read": lines + [f"not read: {u['measure'].replace('_', ' ')} ({SAP_ONLY[u['measure']]}; that rule "
                                  "is written for SAP order to cash only)"],
             "missing": [{"field": "SAP order-to-cash tables (VBRK, VBAK, LIKP ...)",
                          "what": "this measure's rule knows the SAP pack's order to cash only",
                          "why": "no table of this schema is one the SAP pack recognises"}]}
        return _with_catalog(x, u, products)
    catalog = None
    pid = dpm.requirement_product(u)
    if products and pid in products:
        pr = products[pid]
        catalog = {"product": pid, "title": pr["title"], "state": pr["state"], "tables": pr["tables"]}
        if pr["state"] == "present" and u["measure"] in ("revenue", "order_value", "quantity") and tables:
            for role in ("header", "line"):                   # a value can be on the lines: the product's tables join in
                tables += [t for t in pr["tables"].get(role) or [] if t not in tables]
    base = {**req, "not_read": lines + [f"not read: {w} (no rule, table or column of this plan reads it)" for w in left],
            **({"catalog": catalog} if catalog else {})}
    if amount and amount.get("question") and not base["not_read"] and len(u["measures"]) < 2:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G2", "question": amount["question"]}
    if catalog and catalog["state"] != "present" and (u["measure"] in ("revenue", "order_value") or not tables):
        # revenue is invoiced and order value is ordered (as on SAP): without that product no other amount stands in
        roles = products[pid].get("missing_roles") or []
        return {**base, "state": "missing", "understood": _said(u), "rule": "RQ-G0",
                "missing": [{"field": f"{catalog['title']} (catalog data product {pid})" + (
                                 f": the {', '.join(roles)} table" if roles else ""),
                             "what": f"no table of this schema reads as {catalog['title'].lower()} by the catalog's "
                                     "rules (names, keys, links and counts)" if catalog["state"] == "missing" else
                                     f"{catalog['title'].lower()} is found only in part",
                             "why": "the requirement's measure needs it"}]}
    if not tables:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G0",
                "question": "No table or column of this plan is named by the words. Name the table to count or the "
                            "column to sum (for example: number of <table> per <table>)."}
    if base["not_read"]:
        return {**_unread_question(req, u, base["not_read"], "RQ-G4"), **base}
    if "quantity" in u["measures"][1:] or (amount and len(u["measures"]) > 1):   # "revenue and quantity": neither is dropped
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G4",
                "question": f"This line asks for {' and '.join(x.replace('_', ' ') for x in u['measures'])}. Write one "
                            "measure per line and paste the list again."}
    grain = u["grain"]
    if grain and grain not in GRAIN_SQL:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G5",
                "question": f"Per {grain}: these rules group by day, month or year. Which one?"}
    question = rest
    for t, c in columns:                                      # "list price" is the column list_price for answers too
        if "_" in c:
            question = re.sub(r"(?<![0-9a-zåäöéü])" + r"[ _\-]?".join(re.escape(x) for x in c.lower().split("_"))
                              + r"(?![0-9a-zåäöéü])", c, question, flags=re.IGNORECASE)
    date = None
    if grain:
        for g in GRAINS:                                      # the period is read here, not by answer_query_draft
            for w in sorted(SYNONYMS[g], key=len, reverse=True):
                question = re.sub(r"(?<![0-9a-zåäöéü])" + re.escape(w) + r"[a-zåäö]*", " ", question)
        named = [c for c in columns if c[1] in _dates(plan, c[0])]
        if named:
            date = named[0]
        else:
            near = [t for t in tables if _dates(plan, t)]
            if not near:                                      # one many-to-one step out: a line's date is on its header
                near = [r.target for t in tables for r in plan.relationships if r.source == t and _dates(plan, r.target)]
            if not near:
                return {**base, "state": "missing", "understood": _said(u), "rule": "RQ-G5",
                        "missing": [{"field": "a date column", "what": f"per {grain} needs a date",
                                     "why": f"none of {', '.join(tables)} has one, nor a table they point to"}]}
            cands = _dates(plan, near[0])
            if len(cands) > 1:
                return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G5",
                        "question": f"Per {grain} of which date: {', '.join(near[0] + '.' + c for c in cands)}? Name "
                                    "the column in the line."}
            date = (near[0], cands[0])
        if date[0] not in tables:
            tables.append(date[0])
        if not (answers._has(" " + question.lower() + " ", answers.COUNT + answers.SUM + answers.AVG)
                or (answers._has(" " + question.lower() + " ", answers.VALUE)
                    and any(answers._has(" " + question.lower() + " ", (m,)) for m in answers.GROUP))):
            question = ("total " if answers._has(" " + question.lower() + " ", answers.VALUE) else "number of ") + question
    try:
        a = answers.tsql(plan, question, tables, measure=amount["column"] if amount else None)
    except PlanInputError as e:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G4",
                "question": f"answer_query_draft wrote no query: {e}"}
    if a["sql"] is None or a["not_understood"]:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G4",
                "not_read": base["not_read"] + [f"not read: {x}" for x in a["not_understood"]],
                "question": "answer_query_draft did not read all of it: " + "; ".join(a["not_understood"])}
    agg = a["understood"].get("aggregate")
    if amount and (agg not in ("sum", "avg") or tuple(a.get("measure") or ()) != amount["column"]):
        t, c = amount["column"]                               # never another column, or a count, than the one the rules chose
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G2",
                "question": f"The quantity read is {t}.{c}, and the query would show another number. Write it as: total "
                            f"{t} {c} per <table or column>."}
    if agg not in GENERAL_RULES:
        return {**base, "state": "unclear", "understood": _said(u), "rule": "RQ-G4",
                "question": "Which number should this show: a count (number of ...), a sum (total ...) or an average, "
                            "and per what?"}
    sql = a["sql"]
    assumptions = list(a["assumptions"])
    if grain:
        sql = _with_period(sql, a["_alias"].get(date[0]), a["_once_per_row"], date[1], grain)
        if sql is None:
            return {**base, "state": "unclear", "understood": _general_said(a, grain), "rule": "RQ-G5",
                    "question": f"Per {grain} and summed once per {a['measure'][0] if a.get('measure') else 'row'}: "
                                f"name the date column (per {date[0]} {date[1]}) and run answer_query_draft, or write "
                                "the line without the period."}
        assumptions = [x for x in assumptions if not x.startswith("no grouping read")]
        assumptions.append(f"per {grain}: {date[0]}.{date[1]}, the first date column the rules found")
    rule, word = GENERAL_RULES[agg]
    said = _general_said(a, grain)
    ev = [P.link_evidence(st["rel"]) for st in a["_steps"]]
    failed = [e for e in ev if e["state"] == "failed"]
    keeps = [a["_kept"] and i in a["_kept"] for i, e in enumerate(ev) if e["state"] == "failed"]       # LEFT1: a LEFT JOIN keeps them
    traps = [f"{e['orphans']} row(s) of {e['join']} point at nothing: " + ("they are kept, grouped under NULL." if k else "the join leaves them out.")
             for e, k in zip(failed, keeps)]
    vc = a.get("value_column") or {}
    if vc.get("found") is False:
        traps.append(vc["said"])
        assumptions = [x for x in assumptions if x != vc["said"]]
    if a["_once_per_row"]:
        traps += [x for x in assumptions if "different levels" in x]
        assumptions = [x for x in assumptions if "different levels" not in x]
    key = P.key_evidence(a["root"])
    checked = all(e["state"] != "not_checked" for e in ev) and key["state"] != "not_checked"
    notes = assumptions + ([] if checked else
                           ["Not counted yet: validate_plan (or this tool with validate=true) counts it against the rows."])
    query = (f"-- {req['id']}: {req['text']}\n-- {said}; rules {rule} ({GENERAL_RULE_VERSION}), the join path by "
             f"answer_query_draft; no row value here\n{sql}")
    cols = [".".join(a["measure"])] if a.get("measure") else []
    return {**base, "state": "trap" if traps else "answerable", "understood": said, "rule": rule,
            "measure": said, "joins": ev, "traps": traps, "notes": notes, "key": key, "checked": checked,
            "columns": cols + ([f"{date[0]}.{date[1]} (per {grain})"] if grain else []),
            "tables": sorted(set(a["tables"]) | ({date[0]} if date else set())), "query": query}


# ------------------------------------------------------------------ the answer ---------------------------------------

def draft(plan: Plan, text, validation: dict | None = None, schema: str = "") -> dict:
    """The answer for a pasted list: each requirement's state with its evidence, the questions, and what it feeds."""
    reqs = parse(text)
    P = _Plan(plan, validation)
    schema = schema or getattr(plan.schema, "schema", "") or ""
    sap = bool(P.by_pack)
    if not reqs:
        return {"rule_version": RULE_VERSION, "requirements": [], "counts": {s: 0 for s in STATES},
                "ask": "Paste the requirements as a list, one per line (for example from a Copilot Workspace summary)."}
    out = []
    products, unread_catalog = _catalog_products(plan, validation) if not sap else (None, None)
    for r in reqs:
        out.append(_one(r, P, schema) if sap else _general(r, plan, P, schema, products))
    counts = {s: sum(1 for x in out if x["state"] == s) for s in STATES}
    ok = [x for x in out if x["state"] in ("answerable", "trap") and x.get("query")]
    tables = sorted({t for x in ok for t in x.get("tables") or [] if t})
    feeds = {
        "gold_views_draft": {"tables": tables, "requirements": [x["id"] for x in ok]},
        "semantic_model_draft": {"tables": tables, "measures": [
            {"requirement": x["id"], "measure": x.get("measure") or x["understood"],
             "rule": "sum the item amount" if any("repeats" in t for t in x.get("traps") or []) else "sum once per document"}
            for x in ok if x.get("measure")]},
        "create_data_agent": {"example_queries": [{"requirement": x["id"], "question": x["text"], "query": x["query"]}
                                                  for x in ok]},
    }
    questions = [{"requirement": x["id"], "question": x["question"]} for x in out if x["state"] == "unclear"]
    checked = validation is not None
    if not sap:
        return {"rule_version": RULE_VERSION, "general_rule_version": GENERAL_RULE_VERSION, "checked": checked,
                "requirements": out, "counts": counts, "questions": questions, "feeds": feeds, "approval": APPROVAL,
                **({"catalog_not_read": unread_catalog} if unread_catalog else {}),
                "never": "No row value is read or returned: the evidence is counts from validate_plan; the queries name "
                         "columns only. No AI: fixed word lists, the plan's names and answer_query_draft's rules decide."}
    return {"rule_version": RULE_VERSION, "checked": checked, "requirements": out, "counts": counts,
            "questions": questions, "feeds": feeds, "approval": APPROVAL,
            "never": "No row value is read or returned: the evidence is counts from validate_plan; the queries name "
                     "columns only. No AI: fixed word lists and the SAP pack's names decide."}


def _catalog_products(plan: Plan, validation: dict | None) -> tuple[dict | None, str | None]:
    """DP2: the catalog data products of a schema no pack knows (data_product_match), for RQ-X0, or None if it
    fails; and, FIX6, why the catalog could not be read, for the answer to say."""
    from . import data_product_catalog as dpc, data_product_match as dpm
    try:
        return dpm.suggest(plan, validation)["products"], None
    except dpc.CatalogUnreadable as e:
        return None, f"{e} No requirement was compared with its data products."
    except Exception:                                                    # noqa: BLE001 - RQ-X0 stands without it
        return None, None


def _with_catalog(x: dict, u: dict, products: dict | None) -> dict:
    """DP2: an RQ-X0 requirement says which catalog data product it needs and whether the schema has it: a missing
    product (or a missing role of it) comes first in `missing`; a present one is named with its tables, and the
    requirement stays missing because its measure (unpaid items, late deliveries, a margin) has a rule for SAP order to
    cash only (RQ2)."""
    from . import data_product_match as dpm
    pid = dpm.requirement_product(u)
    if not products or not pid or pid not in products:
        return x
    p = products[pid]
    x["catalog"] = {"product": pid, "title": p["title"], "state": p["state"], "tables": p["tables"],
                    **({"missing_roles": p["missing_roles"]} if p.get("missing_roles") else {})}
    if p["state"] == "missing":
        x["missing"].insert(0, {"field": f"{p['title']} (catalog data product {pid})",
                                "what": f"no table of this schema reads as {p['title'].lower()} by the catalog's rules "
                                        "(names, keys, links and counts)",
                                "why": "the requirement's measure needs it"})
    elif p["state"] == "partial":
        x["missing"].insert(0, {"field": f"{p['title']}: the {', '.join(p['missing_roles'])} table",
                                "what": f"{p['title'].lower()} is found only in part: "
                                        + ", ".join(f"{r} {', '.join(t)}" for r, t in p["tables"].items()),
                                "why": "the requirement's measure needs the whole product"})
    else:
        x["catalog"]["note"] = (f"The schema has {p['title'].lower()} (" + ", ".join(
            f"{r} {', '.join(t)}" for r, t in p["tables"].items()) + "); the rule for this measure is written for "
            "SAP order to cash only, so the requirement waits for it.")
    return x


def example_queries(answer: dict) -> list[dict]:
    """create_data_agent's extra example queries from a draft: {question, query}, the query starting with its id."""
    return [{"question": x["question"], "query": x["query"]}
            for x in (answer.get("feeds") or {}).get("create_data_agent", {}).get("example_queries") or []]


def card(answer: dict) -> dict:
    """The card's words (mcp_apps_words.card reads a tool's own kg_card): one result line, up to five lines, the
    requirements behind Show as notes. Plain words, the counts and the ids only."""
    c = answer.get("counts") or {}
    reqs = answer.get("requirements") or []
    if not reqs:
        return {"title": "Requirements", "result": answer.get("ask") or "No requirement was found in the text."}
    n = len(reqs)
    parts = [f"{c.get('answerable', 0)} answerable now", f"{c.get('trap', 0)} with a trap",
             f"{c.get('missing', 0)} missing data", f"{c.get('unclear', 0)} unclear"]
    result = f"{n} {'requirement' if n == 1 else 'requirements'}: " + ", ".join(parts) + "."
    label = {"answerable": "Answerable now", "trap": "Answerable, with a trap", "missing": "Missing data",
             "unclear": "Unclear"}
    lines = [answer["catalog_not_read"]] if answer.get("catalog_not_read") else []
    for x in reqs[:5]:
        why = ""
        if x["state"] == "missing":
            why = "needs " + ", ".join(m["field"] for m in x.get("missing") or [])
        elif x["state"] == "unclear":
            why = x.get("question", "")
        elif x["state"] == "trap":
            why = (x.get("traps") or [""])[0].split(": ")[0]
        else:
            why = "key and joins counted" if x.get("checked") else "not counted yet"
        lines.append(f"{x['id']} {label[x['state']]}: {x['text']}" + (f". {why}" if why else ""))
    notes = [{"line": f"{x['id']}: {x['text']}",
              "items": ([f"State: {label[x['state']]}"] + [f"Column: {k}" for k in x.get("columns") or []]
                        + [f"Join {j['join']}: {j['state'].replace('_', ' ')}" for j in x.get("joins") or []]
                        + [f"Trap: {t}" for t in x.get("traps") or []]
                        + [f"Missing: {m['field']} ({m['what']})" for m in x.get("missing") or []]
                        + [n[0].upper() + n[1:] for n in x.get("not_read") or []]
                        + ([f"Question: {x['question']}"] if x.get("question") else []))}
             for x in reqs]
    return {"title": "Requirements", "result": result, "lines": lines, "notes": notes}


# ------------------------------------------------------------------ the next steps (the card's buttons) ----------------

def next_steps(call: dict, answer: dict) -> list[dict]:
    """At most four steps, the first primary, each naming the requirement ids it serves. Drafts and dry runs only: a
    card's buttons run the read and draft tools (gold_views_draft, semantic_model_draft); the data agent's dry run is a
    sentence for the chat, which Claude runs as a dry run. On the sample the one step is to run it on your own data."""
    from .next_rules import _as_sentence, _step
    from .start_flow import build_names
    if not isinstance(answer, dict) or answer.get("error") or not answer.get("requirements"):
        return []
    call = {k: v for k, v in (call or {}).items() if k != "ctx"}
    ok = [x["id"] for x in answer["requirements"] if x["state"] in ("answerable", "trap") and x.get("query")]
    asks = answer.get("questions") or []
    ids = ", ".join(ok)
    if call.get("sample") or not call.get("workspace") or not call.get("source"):
        return [{"label": "Run it on my lakehouse", "primary": True,
                 "why": "The same list against your own SAP tables: names and counts only, nothing is created.",
                 "say": "The same requirements list on my lakehouse (requirements_draft with my workspace and source).",
                 "ask": "Match the same requirements list on my lakehouse."}]
    base = {k: call[k] for k in ("workspace", "source", "schema") if call.get(k)}
    tables = (answer.get("feeds") or {}).get("gold_views_draft", {}).get("tables") or []
    out = []
    if answer.get("checked") is False:
        out.append(_step("Check against the rows", "validate_plan", base,
                         "Counts each key and link the requirements use first: nothing is built on a guess."))
    if ok:
        out.append(_step(f"Draft the gold views for {ids}", "gold_views_draft", {**base, "tables": tables},
                         f"A draft over the tables {ids} use: SQL to read, nothing is created."))
        out.append(_step(f"Draft the semantic model for {ids}", "semantic_model_draft", {**base, "tables": tables},
                         "A draft in TMDL over the same tables: nothing is created."))
        name = build_names(base.get("source"), base.get("schema"))["create_data_agent"]
        agent = _step(f"Data agent with {ids} as examples (dry run)", "create_data_agent",
                      {**base, "name": name, "requirements": "\n".join(x["text"] for x in answer["requirements"]),
                       "validate": True, "dry_run": True},
                      "A dry run: each answerable requirement becomes an example query that starts with its id.")
        out.append(_as_sentence(agent))
    if asks:
        q = asks[0]
        out.append({"label": f"Answer the question for {q['requirement']}", "why": q["question"],
                    "say": f"For {q['requirement']}: {q['question']}", "ask": f"For {q['requirement']}: {q['question']}"})
    out = out[:4]
    if out:
        out[0] = {**out[0], "primary": True}
    return out


# ------------------------------------------------------------------ IN2: what a requirement needs, without a plan --------

def needs(text: str) -> dict:
    """What one requirement needs from the SAP order-to-cash tables, read on its words alone (round IN2): the same
    rules as `draft` (SYNONYMS, DATASETS, FIELDS, FLOW_RULES), without a plan, so it answers before anything has
    landed. {understood, measure, rule, tables: {pack table: [columns]}, links: [(from, to)], question?, notes?}.
    The columns are the ones the rule's query reads (keys first); a personal-data column is never needed: a customer
    is its number. A requirement the rules cannot read gets its question and no tables, as `draft` answers it."""
    from . import sap_flow
    rest, lines = unread(text)
    if lines:
        q = _unread_question({}, understand(rest), lines, "RQ-U8")
        return {"understood": q["understood"], "measure": None, "rule": "RQ-U8", "tables": {}, "links": [],
                "question": q["question"]}
    u = understand(text)
    m = u["measure"]
    base = {"understood": _said(u), "measure": m}

    def ask(question: str, rule: str) -> dict:
        return {**base, "rule": rule, "tables": {}, "links": [], "question": question}

    if len(u["measures"]) > 1:
        return ask(f"This line asks for {' and '.join(u['measures'])}. Which one first? Write one measure per line.",
                   "RQ-U1")
    if m is None and u["sales_word"]:
        return ask("Sales as invoiced revenue (billing documents, VBRK) or as order value (sales orders, VBAK)?", "RQ-U2")
    if m is None and u["vague"]:
        return ask("Best or top by which measure: revenue, order value, number of orders or quantity? And over which "
                   "period?", "RQ-U3")
    if m is None:
        return ask("Which number should this show (revenue, order value, number of orders, quantity, late deliveries "
                   "or unpaid invoices), and per what?", "RQ-U4")
    tables: dict[str, list[str]] = {}

    def need(table: str, *cols: str) -> None:
        have = tables.setdefault(table, [])
        have += [c for c in cols if c and c not in have]

    item = ("MANDT", "VBELN", "POSNR")
    if m in FLOW_RULES:
        rule = FLOW_RULES[m][0]
        if u["dims"] and set(u["dims"]) - {"customer"}:
            return ask(f"This rule counts {FLOW_RULES[m][2]} per customer and per day, month or year. Which of those "
                       "do you mean?", "RQ-U7")
        need("VBAP", *item, "ERDAT" if u["grain"] in GRAIN_SQL else "")
        need("VBFA", *sap_flow.NEEDED["VBFA"])
        links = [("VBFA", "VBAP")]
        if "customer" in u["dims"]:
            need("VBAK", "MANDT", "VBELN", "KUNNR")
            links.append(("VBAP", "VBAK"))
        return {**base, "rule": rule, "tables": tables, "links": links}
    if m == "open_items":
        need("BSID", "ZFBDT")
        return {**base, "rule": "RQ-X1", "tables": tables, "links": [],
                "notes": ["Or BSAD (cleared items) with BSEG.AUGDT, or ACDOCA with its clearing date; in S/4HANA the "
                          "open items are in ACDOCA."],
                "question": "Unpaid on which date: today, or at the end of each month? And overdue from the baseline "
                            "date (ZFBDT) plus the payment terms, or from the invoice date?"}
    if m == "late_delivery":
        need("LIKP", "MANDT", "VBELN", "WADAT_IST", "KUNAG" if "customer" in u["dims"] else "")
        need("LIPS", *item, "VGBEL", "VGPOS")
        need("VBEP", *item, "ETENR", "EDATU")
        need("VBAP", *item)
        return {**base, "rule": "RQ-M5", "tables": tables, "links": [("LIPS", "LIKP"), ("LIPS", "VBAP"), ("VBEP", "VBAP")],
                "notes": ["LIKP.ERDAT is when the delivery was created, not when it left: the rule needs WADAT_IST."]}
    if m == "margin":
        need("VBAP", *item, "WAVWR")
        return {**base, "rule": "RQ-X3", "tables": tables, "links": [],
                "notes": ["Or the pricing conditions (PRCD_ELEMENTS or KONV) with their cost condition."]}
    ds = DATASETS[m]
    if u["role"] == "ship_to":
        return ask("The ship-to party is on the delivery (LIKP.KUNNR) and in the partner rows (VBPA, PARVW WE), not on "
                   "this document's header. Use the sold-to party instead, or the deliveries?", "RQ-U5")
    cust = ds["customer"].get(u["role"])
    if "customer" in u["dims"] and not cust:
        return ask(f"The {u['role'].replace('_', '-')} of a sales order is a partner row (VBPA, PARVW RG), not a header "
                   "field. Use the sold-to party (VBAK.KUNNR) instead?", "RQ-U6")
    if u["grain"] and u["grain"] not in GRAIN_SQL:
        return ask(f"Per {u['grain']}: Krusgraph's rules group by day, month or year. Which one?", "RQ-U7")
    line_level = "material" in u["dims"] or m == "quantity"
    h, i = ds["header"], ds["item"]
    need(h, "MANDT", "VBELN")
    links = []
    if m in ("revenue", "order_value"):
        need(h, ds["currency"])
        if not line_level:
            need(h, ds["amount"])
    if "customer" in u["dims"]:
        need(h, cust)
    if "sales_org" in u["dims"]:
        need(h, "VKORG")
    if u["grain"]:
        need(h, ds["date"])
    if "country" in u["dims"]:
        need(h, cust or "KUNNR")
        need("KNA1", "MANDT", "KUNNR", "LAND1")
        links.append((h, "KNA1"))
    if line_level:
        need(i, *item, "MATNR" if "material" in u["dims"] else "")
        if m in ("revenue", "order_value"):
            need(i, ds["amount"])
        if m == "quantity":
            need(i, ds["quantity"], ds["unit"])
        links.insert(0, (i, h))
    return {**base, "rule": ds["rule"], "tables": tables, "links": links}
