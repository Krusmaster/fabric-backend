"""The SAP process flow, counted across the layers: rules F1 to F8 (2026-12-11, round SR3).

Step 2 of "SAP business rules: where they live and what Krusgraph checks" (/docs/concepts/sap-business-rules). Input is
what has landed: VBAP, LIKP/LIPS, VBRK/VBRP, the document flow VBFA, and for the last step BKPF. Nothing new is
declared: the SAP pack's filtered VBFA links (their document category lists) are the basis. Read-only SQL over the same
connection as every other check, with the signed-in user's own permissions; nothing connects to an SAP system.

VBFA is many to many: an order item can have several deliveries and a delivery can serve several orders. So every step
counts whether a next document EXISTS (one row per item, a DISTINCT on the flow's side first); no amount is summed
through the flow. The quantities of F5 are the flow's own (VBFA.RFMNG), summed per order item, never joined to an amount.

The rules:

  F1  order items with at least one delivery item: VBFA rows whose preceding document is a sales document and whose
      subsequent one is a delivery, per order item (client, document, item).
  F2  delivery items with at least one invoice item: the same, delivery to invoice.
  F3  invoices with an accounting document: the SAP pack's link VBRK -> BKPF (client, company code, document number,
      fiscal year). Without BKPF: "not counted, the table has not landed", no error.
  F4  the document flow and the reference fields say the same: pairs in VBFA against LIPS.VGBEL/VGPOS (order item to
      delivery item) and VBRP.VGBEL/VGPOS (delivery item to invoice item), the pairs only in one of them. VBRP.AUBEL and
      AUPOS are not compared: their names were not found on SAP's help pages as fields of VBRP (only on the same page).
  F5  delivered quantity against ordered: the flow's quantity summed per order item against VBAP.KWMENG, only where the
      delivery items' unit (LIPS.VRKME) is the order item's (VBAP.VRKME); other rows are not counted and the answer says so.
  F6  rows that have stopped: the rows of F1 to F3 without a next document, by age band from their creation date. The
      bands are for reading, not a definition of late: what counts as late is the customer's to say.
  F7  document categories that are not recognised: values of VBTYP_N/VBTYP_V in no list of the pack, listed with their
      count, not interpreted.
  F8  credits and cancellations are counted on their own and kept out of F1 to F3.

The document categories (CATEGORIES): the pack's lists (as documented for SAP ECC; that SAP S/4HANA uses the same values
is not verified there). The billing values M (invoice), N (invoice cancelled), O (credit memo), P (debit memo), S
(credit memo cancelled) and U (pro forma invoice) were found on a page of SAP's help for SAP S/4HANA billing documents,
and H (returns), K (credit memo request) and T (returns delivery) on SAP's BI content pages, 11 December 2026. Credits and
cancellations are H, K, T, N, O and S; the pro forma U is not counted as an invoice. A person confirms the reading: which
categories are a delivery and an invoice at their company (`categories` overrides each list).

Field names: the ones read were found on SAP's help pages, except those in STANDARD_DICTIONARY_NAMES, which match SAP's
standard data dictionary (SAP ECC and SAP S/4HANA) and are not checked in a system (sap_names.py holds the levels;
marked here and on the docs page). VBRK.BELNR and VBRK.GJAHR are the accounting document (FI) number and fiscal year the
invoice posted to; the billing document itself is VBRK.VBELN everywhere here. NOT_CHECKED is empty.

Tested on the synthetic SAP demo's business-rules extension (sap_demo36.rules_tables), not run on an SAP system.

    applies(plan)                  -> whether VBAP and VBFA are in the plan
    check(plan, rows, ...)         -> the staircase and F4 to F8, counted, in validate_plan's form
    view(plan, table_ref, quote)   -> the gold view: one row per order item with the flow's flags
    measures(table)                -> the model's measures on that view (DAX)
    open_items_sql(...)            -> the query of requirements_draft's open order items and delivered, not invoiced
"""
from __future__ import annotations

from datetime import date

from . import sap_names as _names
from .dialects import of as dialect_of

RULE = "SAP flow"
RULE_VERSION = "SR3-1 (11 December 2026)"
VIEW = "sap_order_item_flow"
CREDIT = ("H", "K", "T", "N", "O", "S")
PRO_FORMA = ("U",)
STANDARD_DICTIONARY_NAMES = ("VBAP.KWMENG", "VBRK.BELNR", "VBRK.GJAHR")      # sap_names.STANDARD_DICTIONARY
NOT_CHECKED: tuple[str, ...] = ()                                            # sap_names.NOT_CHECKED: none today
BANDS = ((30, "0 to 30 days"), (90, "31 to 90 days"), (365, "91 to 365 days"), (None, "over 365 days"))
NEEDED = {"VBAP": ("MANDT", "VBELN", "POSNR"), "VBFA": ("MANDT", "VBELV", "POSNV", "VBELN", "POSNN", "VBTYP_N", "VBTYP_V")}
STATUS = ("counted on the rows; VBFA is many to many, so each step counts whether a next document exists, never a sum "
          "through the flow. Document categories as the SAP pack documents them for SAP ECC; a person confirms which are "
          "a delivery and an invoice at their company")


def _pack_lists() -> dict[str, tuple[str, ...]]:
    from . import sap_pack
    roles = {r.get("role"): r for r in sap_pack.load("sap")["relationships"] if r["source"] == "VBFA" and r.get("role")}

    def values(role):                     # SAPX1: () without the SAP pack (private_ext.py): nothing is counted then
        return tuple(roles[role]["where"][0]["in"]) if role in roles else ()
    return {"sales": values("preceding_order_item"), "delivery": values("subsequent_delivery_item"),
            "billing": values("subsequent_billing_item")}


def categories(override: dict | None = None) -> dict[str, tuple[str, ...]]:
    """The lists the rules use: order (preceding sales documents), delivery, invoice, credit (credits and cancellations),
    pro_forma, and known (every value of the pack's lists). `override` replaces a list, as a person confirmed it."""
    p = _pack_lists()
    out = {"order": p["sales"], "delivery": tuple(v for v in p["delivery"] if v not in CREDIT),
           "invoice": tuple(v for v in p["billing"] if v not in CREDIT + PRO_FORMA), "credit": CREDIT,
           "pro_forma": PRO_FORMA, "known": tuple(sorted(set(p["sales"]) | set(p["delivery"]) | set(p["billing"])))}
    for k, v in (override or {}).items():
        if k in out and k != "known" and isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v):
            out[k] = tuple(v)
    return out


# --------------------------------------------------------------------------------------------------------------------
# the tables of the plan

class _T:
    """The plan's SAP tables by pack name, with each column's spelling in the schema."""

    def __init__(self, plan):
        from .sap_pack import _cols, pack_table
        self.name, self.cols = {}, {}
        for t in plan.schema:
            p = pack_table(t.name)
            if p in ("VBAK", "VBAP", "LIKP", "LIPS", "VBRK", "VBRP", "VBFA", "BKPF") and p not in self.name:
                self.name[p] = t.name
                self.cols[p] = _cols(t)

    def has(self, table: str, *columns: str) -> bool:
        from .sap_pack import _norm
        return table in self.name and all(_norm(c) in self.cols[table] for c in columns)

    def c(self, table: str, column: str) -> str:
        from .sap_pack import _norm
        return self.cols[table][_norm(column)]

    def missing(self, table: str, *columns: str) -> list[str]:
        from .sap_pack import _norm
        if table not in self.name:
            return [table]
        return [f"{table}.{c}" for c in columns if _norm(c) not in self.cols[table]]


def applies(plan) -> bool:
    t = _T(plan)
    return t.has("VBAP", *NEEDED["VBAP"]) and t.has("VBFA", *NEEDED["VBFA"])


def _in(values) -> str:
    return "(" + ", ".join("'" + v.replace("'", "''") + "'" for v in values) + ")"


def _value(expr: str) -> str:
    """A reference with a value: SAP writes 'none' as a blank."""
    return f"{expr} IS NOT NULL AND COALESCE(LTRIM(RTRIM({expr})), '') <> ''"


class _Sql:
    """The subqueries the rules, the gold view and the requirements share, over `ref(pack table)` and `q`."""

    def __init__(self, t: _T, ref, q, cats: dict):
        self.t, self.ref, self.q, self.k = t, ref, q, cats

    def f(self, alias: str, col: str) -> str:
        return f"{alias}.{self.q(self.t.c('VBFA', col))}"

    def col(self, table: str, alias: str, col: str) -> str:
        return f"{alias}.{self.q(self.t.c(table, col))}"

    def step(self, prev: str, nxt: str, alias: str = "a") -> str:
        return (f"{self.f(alias, 'VBTYP_V')} IN {_in(self.k[prev])} AND {self.f(alias, 'VBTYP_N')} IN {_in(self.k[nxt])}")

    def pairs(self, prev: str, nxt: str) -> str:
        """(m, o, p, d, n): distinct (client, preceding document, item, subsequent document, item) of one step."""
        a = "a"
        return (f"SELECT DISTINCT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p, "
                f"{self.f(a, 'VBELN')} AS d, {self.f(a, 'POSNN')} AS n FROM {self.ref('VBFA')} AS a WHERE {self.step(prev, nxt)}")

    def items_with(self, prev: str, nxt: str) -> str:
        """(m, o, p, k): the distinct preceding items of one step, k = 1."""
        a = "a"
        return (f"SELECT DISTINCT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p, 1 AS k "
                f"FROM {self.ref('VBFA')} AS a WHERE {self.step(prev, nxt)}")

    def order_invoices(self) -> str:
        """(m, o, p, d, n): an order item and an invoice item of it, straight or through a delivery item."""
        a, b = "a", "b"
        through = (f"SELECT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p, {self.f(b, 'VBELN')} AS d, "
                   f"{self.f(b, 'POSNN')} AS n FROM {self.ref('VBFA')} AS a JOIN {self.ref('VBFA')} AS b ON {self.f(b, 'MANDT')} = {self.f(a, 'MANDT')} "
                   f"AND {self.f(b, 'VBELV')} = {self.f(a, 'VBELN')} AND {self.f(b, 'POSNV')} = {self.f(a, 'POSNN')} "
                   f"WHERE {self.step('order', 'delivery', a)} AND {self.step('delivery', 'invoice', b)}")
        straight = (f"SELECT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p, {self.f(a, 'VBELN')} AS d, "
                    f"{self.f(a, 'POSNN')} AS n FROM {self.ref('VBFA')} AS a WHERE {self.step('order', 'invoice', a)}")
        return f"{straight} UNION {through}"

    def credited(self) -> str:
        """(m, o, p, k): order items with a credit or cancellation after them or after one of their invoices."""
        a, c = "a", "c"
        straight = (f"SELECT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p "
                    f"FROM {self.ref('VBFA')} AS a WHERE {self.f(a, 'VBTYP_V')} IN {_in(self.k['order'])} "
                    f"AND {self.f(a, 'VBTYP_N')} IN {_in(self.k['credit'])}")
        after = (f"SELECT x.m AS m, x.o AS o, x.p AS p FROM ({self.order_invoices()}) AS x JOIN {self.ref('VBFA')} AS c "
                 f"ON {self.f(c, 'MANDT')} = x.m AND {self.f(c, 'VBELV')} = x.d AND {self.f(c, 'POSNV')} = x.n "
                 f"AND {self.f(c, 'VBTYP_N')} IN {_in(self.k['credit'])}")
        return f"SELECT DISTINCT u.m AS m, u.o AS o, u.p AS p, 1 AS k FROM ({straight} UNION {after}) AS u"

    def posted(self) -> str | None:
        """(m, o, p, k): order items with an invoice posted to accounting (the pack's VBRK -> BKPF), or None."""
        t = self.t
        if not (t.has("VBRK", "MANDT", "VBELN", "BUKRS", "BELNR", "GJAHR") and t.has("BKPF", "MANDT", "BUKRS", "BELNR", "GJAHR")):
            return None
        on = " AND ".join(f"{self.col('BKPF', 'b', c)} = {self.col('VBRK', 'k', c)}" for c in ("MANDT", "BUKRS", "BELNR", "GJAHR"))
        return (f"SELECT DISTINCT x.m AS m, x.o AS o, x.p AS p, 1 AS k FROM ({self.order_invoices()}) AS x "
                f"JOIN {self.ref('VBRK')} AS k ON {self.col('VBRK', 'k', 'MANDT')} = x.m AND {self.col('VBRK', 'k', 'VBELN')} = x.d "
                f"JOIN {self.ref('BKPF')} AS b ON {on}")

    def delivered(self) -> str | None:
        """(m, o, p, q, u1, u2): the flow's delivered quantity per order item and its delivery items' units, or None."""
        t = self.t
        if not (t.has("VBFA", "RFMNG") and t.has("LIPS", "MANDT", "VBELN", "POSNR", "VRKME")):
            return None
        a, l_ = "a", "l"
        unit = self.col("LIPS", l_, "VRKME")
        return (f"SELECT {self.f(a, 'MANDT')} AS m, {self.f(a, 'VBELV')} AS o, {self.f(a, 'POSNV')} AS p, SUM({self.f(a, 'RFMNG')}) AS q, "
                f"MIN({unit}) AS u1, MAX({unit}) AS u2 FROM {self.ref('VBFA')} AS a LEFT JOIN {self.ref('LIPS')} AS l "
                f"ON {self.col('LIPS', l_, 'MANDT')} = {self.f(a, 'MANDT')} AND {self.col('LIPS', l_, 'VBELN')} = {self.f(a, 'VBELN')} "
                f"AND {self.col('LIPS', l_, 'POSNR')} = {self.f(a, 'POSNN')} WHERE {self.step('order', 'delivery')} "
                f"GROUP BY {self.f(a, 'MANDT')}, {self.f(a, 'VBELV')}, {self.f(a, 'POSNV')}")

    def on_item(self, alias: str, sub: str) -> str:
        return (f"{sub}.m = {self.col('VBAP', alias, 'MANDT')} AND {sub}.o = {self.col('VBAP', alias, 'VBELN')} "
                f"AND {sub}.p = {self.col('VBAP', alias, 'POSNR')}")


# --------------------------------------------------------------------------------------------------------------------
# the check

def _one(rows, sql: str) -> dict:
    got = list(rows(sql))
    return {str(k).lower(): v for k, v in dict(got[0]).items()} if got else {}


def _all(rows, sql: str) -> list[dict]:
    return [{str(k).lower(): v for k, v in dict(r).items()} for r in rows(sql)]


def _n(v) -> int:
    return int(v or 0)


def _ymd(v) -> date | None:
    s = str(v or "").replace("-", "").strip()[:8]
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def _bands(dated: list[tuple[date | None, int]], as_of: date | None) -> dict:
    known = [d for d, _ in dated if d]
    ref = as_of or (max(known) if known else None)
    out = {label: 0 for _, label in BANDS}
    no_date = 0
    for d, n in dated:
        if d is None or ref is None:
            no_date += n
            continue
        days = (ref - d).days
        label = next(lab for lim, lab in BANDS if lim is None or days <= lim)
        out[label] += n
    return {"as_of": ref.isoformat() if ref else None,
            "as_of_is": "the date given" if as_of else "the latest creation date in these rows, not today",
            "bands": out, **({"without_a_date": no_date} if no_date else {})}


def _step(rows, s: _Sql, table: str, alias: str, keys: list[str], sub: str, sub_cols: list[str], date_col: str | None,
          rule: str, what: str, as_of: date | None, date_from: tuple[str, str, list[tuple[str, str]]] | None = None) -> dict:
    """One step of the staircase: the rows of `table`, how many have a next document by `sub` (k = 1), per client."""
    q = s.q
    on = " AND ".join(f"x.{c} = {s.col(table, alias, k)}" for c, k in zip(sub_cols, keys))
    client = s.col(table, alias, "MANDT")
    sql = (f"SELECT {client} AS client, COUNT(*) AS n, SUM(CASE WHEN x.k IS NULL THEN 0 ELSE 1 END) AS with_next "
           f"FROM {s.ref(table)} AS {alias} LEFT JOIN ({sub}) AS x ON {on} GROUP BY {client}")
    got = _all(rows, sql)
    per = {str(r["client"]): {"rows": _n(r["n"]), "with_next": _n(r["with_next"]), "without": _n(r["n"]) - _n(r["with_next"])}
           for r in got}
    total = {k: sum(v[k] for v in per.values()) for k in ("rows", "with_next", "without")}
    out = {"rule": rule, "step": what, **total, "per_client": per, "sql": sql}
    if date_col or date_from:
        if date_from:                                          # the creation date is on the header (LIKP for LIPS)
            head, col, link = date_from
            hj = " AND ".join(f"h.{q(s.t.c(head, b))} = {s.col(table, alias, a)}" for a, b in link)
            dexpr, join = f"h.{q(s.t.c(head, col))}", f" JOIN {s.ref(head)} AS h ON {hj}"
        else:
            dexpr, join = s.col(table, alias, date_col), ""
        dsql = (f"SELECT {dexpr} AS d, COUNT(*) AS n FROM {s.ref(table)} AS {alias}{join} LEFT JOIN ({sub}) AS x ON {on} "
                f"WHERE x.k IS NULL GROUP BY {dexpr}")
        out["stopped"] = {"rule": "F6", **_bands([(_ymd(r["d"]), _n(r["n"])) for r in _all(rows, dsql)], as_of), "sql": dsql}
    return out


def check(plan, rows, as_of: str | None = None, categories_: dict | None = None, schema_name: str | None = None) -> dict:
    """F1 to F8 on the rows through `rows(sql)`. Each part is counted, or says why it was not ("not counted: ..."). A
    query that fails is reported, not raised."""
    t = _T(plan)
    cats = categories(categories_)
    report = {"rule": RULE, "version": RULE_VERSION, "status": STATUS, "categories": {k: list(v) for k, v in cats.items()},
              "name_levels": _names.report(STANDARD_DICTIONARY_NAMES, NOT_CHECKED), "staircase": [], "not_counted": []}
    from . import private_ext
    if not private_ext.sap_installed():          # SAPX1: the tables are read by the SAP pack's names
        report["not_counted"].append({"rule": "F1-F8", "why": "not counted: " + private_ext.NOT_INSTALLED})
        return report
    miss = t.missing("VBAP", *NEEDED["VBAP"]) + t.missing("VBFA", *NEEDED["VBFA"])
    if miss:
        report["not_counted"].append({"rule": "F1-F8", "why": "not counted: " + ", ".join(miss) + " has not landed"})
        return report
    d = dialect_of(rows)
    sch = schema_name or plan.schema.schema
    s = _Sql(t, lambda p: d.table(sch, t.name[p]), d.quote, cats)
    ref_date = _ymd(as_of) if as_of else None

    def safe(rule, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            report["not_counted"].append({"rule": rule, "why": f"the count failed ({type(e).__name__}: {str(e)[:160]})"})
            return None
    st = report["staircase"]
    vb_date = "ERDAT" if t.has("VBAP", "ERDAT") else None
    f1 = safe("F1", lambda: _step(rows, s, "VBAP", "i", ["MANDT", "VBELN", "POSNR"], s.items_with("order", "delivery"),
                                  ["m", "o", "p"], vb_date, "F1", "order items with at least one delivery item", ref_date))
    if f1:
        st.append(f1)
    if t.has("LIPS", "MANDT", "VBELN", "POSNR"):
        dfrom = ("LIKP", "ERDAT", [("MANDT", "MANDT"), ("VBELN", "VBELN")]) if t.has("LIKP", "MANDT", "VBELN", "ERDAT") else None
        f2 = safe("F2", lambda: _step(rows, s, "LIPS", "l", ["MANDT", "VBELN", "POSNR"], s.items_with("delivery", "invoice"),
                                      ["m", "o", "p"], None, "F2", "delivery items with at least one invoice item", ref_date,
                                      date_from=dfrom))
        if f2:
            st.append(f2)
    else:
        report["not_counted"].append({"rule": "F2", "why": "not counted: LIPS has not landed"})
    f3_need = t.missing("VBRK", "MANDT", "VBELN", "BUKRS", "BELNR", "GJAHR") + t.missing("BKPF", "MANDT", "BUKRS", "BELNR", "GJAHR")
    if f3_need:
        report["not_counted"].append({"rule": "F3", "why": "not counted, the table has not landed: " + ", ".join(f3_need)})
    else:
        on = " AND ".join(f"{s.col('BKPF', 'b', c)} = {s.col('VBRK', 'k', c)}" for c in ("MANDT", "BUKRS", "BELNR", "GJAHR"))
        posted = (f"SELECT DISTINCT {s.col('VBRK', 'k', 'MANDT')} AS m, {s.col('VBRK', 'k', 'VBELN')} AS o, 1 AS k "
                  f"FROM {s.ref('VBRK')} AS k JOIN {s.ref('BKPF')} AS b ON {on}")
        # F8: a billing document that is a credit or a cancellation (the subsequent document of such a VBFA row) is not
        # an invoice here; it is counted under credits
        credit_docs = (f"SELECT DISTINCT {s.f('c', 'MANDT')} AS m, {s.f('c', 'VBELN')} AS o FROM {s.ref('VBFA')} AS c "
                       f"WHERE {s.f('c', 'VBTYP_N')} IN {_in(cats['credit'])}")
        client = s.col("VBRK", "v", "MANDT")
        sql = (f"SELECT {client} AS client, COUNT(*) AS n, SUM(CASE WHEN x.k IS NULL THEN 0 ELSE 1 END) AS with_next "
               f"FROM {s.ref('VBRK')} AS v LEFT JOIN ({posted}) AS x ON x.m = {client} AND x.o = {s.col('VBRK', 'v', 'VBELN')} "
               f"LEFT JOIN ({credit_docs}) AS cr ON cr.m = {client} AND cr.o = {s.col('VBRK', 'v', 'VBELN')} "
               f"WHERE cr.o IS NULL GROUP BY {client}")

        def f3():
            per = {str(r["client"]): {"rows": _n(r["n"]), "with_next": _n(r["with_next"]), "without": _n(r["n"]) - _n(r["with_next"])}
                   for r in _all(rows, sql)}
            out = {"rule": "F3", "step": "invoices with an accounting document (VBRK -> BKPF)",
                   **{k: sum(v[k] for v in per.values()) for k in ("rows", "with_next", "without")}, "per_client": per, "sql": sql}
            if t.has("VBRK", "FKDAT"):
                dsql = (f"SELECT {s.col('VBRK', 'v', 'FKDAT')} AS d, COUNT(*) AS n FROM {s.ref('VBRK')} AS v LEFT JOIN ({posted}) AS x "
                        f"ON x.m = {client} AND x.o = {s.col('VBRK', 'v', 'VBELN')} LEFT JOIN ({credit_docs}) AS cr "
                        f"ON cr.m = {client} AND cr.o = {s.col('VBRK', 'v', 'VBELN')} WHERE x.k IS NULL AND cr.o IS NULL "
                        f"GROUP BY {s.col('VBRK', 'v', 'FKDAT')}")
                out["stopped"] = {"rule": "F6", **_bands([(_ymd(r["d"]), _n(r["n"])) for r in _all(rows, dsql)], ref_date), "sql": dsql}
            return out
        got = safe("F3", f3)
        if got:
            st.append(got)
    report["agreement"] = safe("F4", lambda: _f4(rows, s, t))
    report["quantities"] = safe("F5", lambda: _f5(rows, s, t))
    report["unknown_categories"] = safe("F7", lambda: _f7(rows, s, cats))
    report["credits"] = safe("F8", lambda: _f8(rows, s, cats))
    report["summary"] = _summary(report)
    return report


def _f4(rows, s: _Sql, t: _T) -> dict:
    out = {"rule": "F4", "compared": [], "not_compared": []}
    for table, prev, nxt, what in (("LIPS", "order", "delivery", "order item -> delivery item (LIPS.VGBEL/VGPOS)"),
                                   ("VBRP", "delivery", "invoice", "delivery item -> invoice item (VBRP.VGBEL/VGPOS)")):
        need = t.missing(table, "MANDT", "VBELN", "POSNR", "VGBEL", "VGPOS")
        if need:
            out["not_compared"].append({"pair": what, "why": "not counted: " + ", ".join(need) + " has not landed"})
            continue
        r = "r"
        match = (f"{s.col(table, r, 'MANDT')} = p.m AND {s.col(table, r, 'VBELN')} = p.d AND {s.col(table, r, 'POSNR')} = p.n "
                 f"AND {s.col(table, r, 'VGBEL')} = p.o AND {s.col(table, r, 'VGPOS')} = p.p")
        only_flow = (f"SELECT COUNT(*) AS n FROM ({s.pairs(prev, nxt)}) AS p LEFT JOIN {s.ref(table)} AS r ON {match} "
                     f"WHERE {s.col(table, r, 'VBELN')} IS NULL")
        only_refs = (f"SELECT COUNT(*) AS n FROM {s.ref(table)} AS r LEFT JOIN ({s.pairs(prev, nxt)}) AS p ON {match} "
                     f"WHERE {_value(s.col(table, r, 'VGBEL'))} AND p.d IS NULL")
        if table == "VBRP":                                   # a credit or cancellation item is no delivery-related invoice item
            only_refs += (f" AND NOT EXISTS (SELECT 1 FROM {s.ref('VBFA')} AS c WHERE {s.f('c', 'MANDT')} = {s.col(table, r, 'MANDT')} "
                          f"AND {s.f('c', 'VBELN')} = {s.col(table, r, 'VBELN')} AND {s.f('c', 'VBTYP_N')} IN {_in(s.k['credit'])})")
        a, b = _n(_one(rows, only_flow).get("n")), _n(_one(rows, only_refs).get("n"))
        out["compared"].append({"pair": what, "only_in_flow": a, "only_in_reference_fields": b, "agree": a == 0 and b == 0,
                                "said": f"{a} pair(s) only in the document flow, {b} pair(s) only in the reference fields",
                                "sql": [only_flow, only_refs]})
    out["note"] = ("Two records of the same link counted against each other. VBRP.AUBEL/AUPOS are not compared: their names "
                   "were not found as fields of VBRP on SAP's help pages.")
    return out


def _f5(rows, s: _Sql, t: _T) -> dict:
    dq = s.delivered()
    need = t.missing("VBAP", "KWMENG", "VRKME") + t.missing("VBFA", "RFMNG") + t.missing("LIPS", "VRKME")
    if dq is None or need:
        return {"rule": "F5", "not_counted": "not counted: " + ", ".join(need or ["LIPS"]) + " has not landed"}
    i = "i"
    qty, unit = s.col("VBAP", i, "KWMENG"), s.col("VBAP", i, "VRKME")
    same = f"x.u1 = x.u2 AND x.u1 = {unit}"
    sql = (f"SELECT COUNT(*) AS delivered_items, "
           f"SUM(CASE WHEN {same} AND x.q < {qty} THEN 1 ELSE 0 END) AS partly, "
           f"SUM(CASE WHEN {same} AND x.q = {qty} THEN 1 ELSE 0 END) AS fully, "
           f"SUM(CASE WHEN {same} AND x.q > {qty} THEN 1 ELSE 0 END) AS over, "
           f"SUM(CASE WHEN {same} THEN 0 ELSE 1 END) AS unit_differs "
           f"FROM {s.ref('VBAP')} AS i JOIN ({dq}) AS x ON {s.on_item(i, 'x')}")
    got = _one(rows, sql)
    out = {"rule": "F5", "delivered_items": _n(got.get("delivered_items")), "partly": _n(got.get("partly")),
           "fully": _n(got.get("fully")), "over": _n(got.get("over")), "not_counted_unit_differs": _n(got.get("unit_differs")),
           "said": "the flow's quantity (VBFA.RFMNG) summed per order item against the ordered quantity (VBAP.KWMENG), "
                   "only where every delivery item's unit (LIPS.VRKME) is the order item's (VBAP.VRKME); items with another "
                   "unit are not counted", "sql": sql}
    return out


def _f7(rows, s: _Sql, cats: dict) -> dict:
    known = _in(cats["known"])
    out = {"rule": "F7", "values": []}
    for col in ("VBTYP_N", "VBTYP_V"):
        sql = (f"SELECT {s.f('a', col)} AS v, COUNT(*) AS n FROM {s.ref('VBFA')} AS a "
               f"WHERE {s.f('a', col)} IS NOT NULL AND {s.f('a', col)} NOT IN {known} GROUP BY {s.f('a', col)}")
        for r in _all(rows, sql):
            out["values"].append({"column": col, "value": r["v"], "rows": _n(r["n"])})
    out["said"] = (f"{len(out['values'])} value(s) of VBTYP_N/VBTYP_V in no list of the SAP pack; listed, not interpreted"
                   if out["values"] else "every document category is in a list of the SAP pack")
    return out


def _f8(rows, s: _Sql, cats: dict) -> dict:
    sql = (f"SELECT {s.f('a', 'VBTYP_N')} AS v, COUNT(*) AS n FROM {s.ref('VBFA')} AS a "
           f"WHERE {s.f('a', 'VBTYP_N')} IN {_in(cats['credit'])} GROUP BY {s.f('a', 'VBTYP_N')}")
    got = {str(r["v"]): _n(r["n"]) for r in _all(rows, sql)}
    return {"rule": "F8", "flow_rows_by_category": got, "rows": sum(got.values()),
            "said": "credits and cancellations (" + ", ".join(cats["credit"]) + ") counted on their own, outside F1 to F3",
            "sql": sql}


def _summary(r: dict) -> list[str]:
    out = []
    for x in r["staircase"]:
        out.append(f"{x['rule']}: {x['with_next']} of {x['rows']} {x['step'].split(' with')[0]} have a next document, "
                   f"{x['without']} have none")
    ag = r.get("agreement") or {}
    for c in ag.get("compared", []):
        out.append(f"F4: {c['pair']}: {c['said']}")
    qn = r.get("quantities") or {}
    if "partly" in qn:
        out.append(f"F5: {qn['partly']} order item(s) partly delivered, {qn['fully']} fully, {qn['over']} over; "
                   f"{qn['not_counted_unit_differs']} not counted (another unit)")
    for v in (r.get("unknown_categories") or {}).get("values", []):
        out.append(f"F7: {v['column']} = {v['value']!r} in {v['rows']} row(s), in no list of the SAP pack")
    cr = r.get("credits") or {}
    if cr.get("rows"):
        out.append(f"F8: {cr['rows']} credit or cancellation row(s) in the flow, counted on their own")
    out += [f"{n['rule']}: {n['why']}" for n in r["not_counted"]]
    return out


def digest(report: dict | None) -> dict | None:
    """The report without its SQL, for an answer that must stay small."""
    if not report:
        return None

    def strip(x):
        if isinstance(x, dict):
            return {k: strip(v) for k, v in x.items() if k != "sql"}
        if isinstance(x, list):
            return [strip(v) for v in x]
        return x
    return strip(report)


# --------------------------------------------------------------------------------------------------------------------
# the gold view, the measures and the requirements' queries

def view(plan, ref, quote, cats: dict | None = None) -> dict | None:
    """The gold view: one row per order item (VBAP) with the flow's flags. `ref(table name in the plan)` is how the SQL
    names a table (the silver table in gold.spec), `quote` an identifier. None when the flow does not apply. Each flag
    is 1 or 0; is_posted is left out when VBRK's accounting document or BKPF has not landed, the quantities when
    RFMNG or the units have not."""
    if not applies(plan):
        return None
    t = _T(plan)
    s = _Sql(t, lambda p: ref(t.name[p]), quote, categories(cats))
    i = "i"
    cols = [(s.col("VBAP", i, c), c) for c in ("MANDT", "VBELN", "POSNR", "MATNR", "ERDAT", "KWMENG", "VRKME") if t.has("VBAP", c)]
    joins, flags = [], []
    if t.has("VBAK", "MANDT", "VBELN", "KUNNR"):
        cols.insert(3, (s.col("VBAK", "h", "KUNNR"), "KUNNR"))
        joins.append(f"LEFT JOIN {s.ref('VBAK')} AS h ON {s.col('VBAK', 'h', 'MANDT')} = {s.col('VBAP', i, 'MANDT')} "
                     f"AND {s.col('VBAK', 'h', 'VBELN')} = {s.col('VBAP', i, 'VBELN')}")
    subs = [("dl", s.items_with("order", "delivery"), "has_delivery", "F1: at least one delivery item (VBFA)"),
            ("iv", "SELECT DISTINCT x.m AS m, x.o AS o, x.p AS p, 1 AS k FROM (" + s.order_invoices() + ") AS x", "has_invoice",
             "F2: at least one invoice, straight from the order item or through a delivery item (VBFA)")]
    posted = s.posted()
    if posted:
        subs.append(("ps", posted, "is_posted", "F3: an invoice of it posted to accounting (VBRK -> BKPF)"))
    subs.append(("cr", s.credited(), "has_credit", "F8: a credit or cancellation after it or after one of its invoices"))
    for alias, sub, name, why in subs:
        joins.append(f"LEFT JOIN ({sub}) AS {alias} ON {s.on_item(i, alias)}")
        flags.append((f"CASE WHEN {alias}.k IS NULL THEN 0 ELSE 1 END", name, why))
    dq = s.delivered()
    if dq and t.has("VBAP", "KWMENG", "VRKME"):
        joins.append(f"LEFT JOIN ({dq}) AS dq ON {s.on_item(i, 'dq')}")
        same = f"dq.u1 = dq.u2 AND dq.u1 = {s.col('VBAP', i, 'VRKME')}"
        flags.append((f"CASE WHEN {same} THEN dq.q ELSE NULL END", "delivered_quantity",
                      "F5: the flow's quantity (VBFA.RFMNG) when the delivery items' unit is the order item's; empty otherwise"))
        flags.append((f"CASE WHEN dq.q IS NULL OR ({same}) THEN 0 ELSE 1 END", "unit_differs",
                      "F5: 1 when a delivery item has another unit, so the quantity is not compared"))
    select = ",\n    ".join([f"{e} AS {quote(a)}" for e, a in cols] + [f"{e} AS {quote(n)}" for e, n, _ in flags])
    sql = f"SELECT\n    {select}\nFROM {s.ref('VBAP')} AS i\n    " + "\n    ".join(joins)
    types = {"has_delivery": "int", "has_invoice": "int", "is_posted": "int", "has_credit": "int", "unit_differs": "int",
             "delivered_quantity": "decimal(15,3)"}
    from .sap_pack import _norm
    col_types = {}
    for tb in plan.schema:
        if tb.name == t.name["VBAP"] or tb.name == t.name.get("VBAK"):
            for c in tb.columns:
                col_types.setdefault(_norm(c.name), c.data_type)
    columns = [{"name": a, "type": col_types.get(_norm(a), "string")} for _, a in cols] + \
              [{"name": n, "type": types[n], "why": w} for _, n, w in flags]
    return {"name": VIEW, "rule": RULE, "tables": sorted({t.name[p] for p in ("VBAP", "VBFA", "VBAK", "LIPS", "VBRK", "BKPF") if p in t.name}),
            "why": ("one row per order item (VBAP) with the flow's flags, counted from the document flow VBFA: whether a next "
                    "document exists, never a sum through the flow (it is many to many). Document categories as the SAP pack "
                    "documents them for SAP ECC; a person confirms which are a delivery and an invoice"),
            "select": sql, "columns": columns, "flags": [{"column": n, "why": w} for _, n, w in flags]}


def measures(table: str, flags: list[str]) -> list[dict]:
    """DAX measures on the gold view (semantic_model.draft's measure form). Each says it is a suggestion and what it
    counts; a count of order items, never a sum of an amount."""
    from .semantic_model import _dax_column, _dax_table
    tq = _dax_table(table)

    def c(name):
        return f"{tq}[{_dax_column(name)}]"
    out = [("Order items", f"COUNTROWS({tq})", "every order item (VBAP row) in the view")]
    if "has_delivery" in flags:
        out.append(("Order items delivered", f"CALCULATE(COUNTROWS({tq}), {c('has_delivery')} = 1)",
                    "order items with at least one delivery item in the document flow (rule F1)"))
        out.append(("Open order items", f"CALCULATE(COUNTROWS({tq}), {c('has_delivery')} = 0)",
                    "order items with no delivery item in the document flow (rules F1 and F6); what counts as late is yours to set"))
    if {"has_delivery", "has_invoice"} <= set(flags):
        out.append(("Delivered, not invoiced", f"CALCULATE(COUNTROWS({tq}), {c('has_delivery')} = 1, {c('has_invoice')} = 0)",
                    "order items with a delivery and no invoice in the document flow (rules F1 and F2)"))
    if {"has_invoice", "is_posted"} <= set(flags):
        out.append(("Invoiced, not posted", f"CALCULATE(COUNTROWS({tq}), {c('has_invoice')} = 1, {c('is_posted')} = 0)",
                    "order items with an invoice and no accounting document for it (rule F3)"))
    if "has_credit" in flags:
        out.append(("Order items with a credit", f"CALCULATE(COUNTROWS({tq}), {c('has_credit')} = 1)",
                    "order items with a credit or cancellation after them (rule F8)"))
    return [{"table": table, "column": None, "name": n, "expression": e, "format": "#,0",
             "why": f"{w}; rule {RULE} ({RULE_VERSION}), counted from VBFA as whether a next document exists, never a sum "
                    "through the flow"} for n, e, w in out]


def open_items_sql(plan, schema_name: str, which: str, by_customer: bool = False, period: str | None = None) -> str | None:
    """requirements_draft's query on the source tables (T-SQL, as every query it drafts): which = 'open' (order items
    with no delivery item in the flow) or 'not_invoiced' (order items with a delivery and no invoice), counted per
    client, and per customer (VBAK.KUNNR) and `period` (an expression over i.ERDAT, the order item's creation date)."""
    if not applies(plan):
        return None
    from .dialects import TSQL
    t = _T(plan)
    s = _Sql(t, lambda p: TSQL.table(schema_name, t.name[p]) if schema_name else TSQL.quote(t.name[p]), TSQL.quote, categories())
    i = "i"
    joins = [f"LEFT JOIN ({s.items_with('order', 'delivery')}) AS dl ON {s.on_item(i, 'dl')}"]
    where = ["dl.k IS NULL"]
    if which == "not_invoiced":
        joins.append(f"LEFT JOIN (SELECT DISTINCT x.m AS m, x.o AS o, x.p AS p, 1 AS k FROM ({s.order_invoices()}) AS x) AS iv "
                     f"ON {s.on_item(i, 'iv')}")
        where = ["dl.k IS NOT NULL", "iv.k IS NULL"]
    sel, grp = [f"{s.col('VBAP', i, 'MANDT')} AS client"], [s.col("VBAP", i, "MANDT")]
    if by_customer and t.has("VBAK", "MANDT", "VBELN", "KUNNR"):
        joins.insert(0, f"LEFT JOIN {s.ref('VBAK')} AS h ON {s.col('VBAK', 'h', 'MANDT')} = {s.col('VBAP', i, 'MANDT')} "
                        f"AND {s.col('VBAK', 'h', 'VBELN')} = {s.col('VBAP', i, 'VBELN')}")
        sel.append(f"{s.col('VBAK', 'h', 'KUNNR')} AS customer")
        grp.append(s.col("VBAK", "h", "KUNNR"))
    if period:
        sel.append(f"{period} AS period")
        grp.append(period)
    return (f"SELECT {', '.join(sel)}, COUNT(*) AS order_items\nFROM {s.ref('VBAP')} AS i\n" + "\n".join(joins)
            + f"\nWHERE {' AND '.join(where)}\nGROUP BY {', '.join(grp)}")
