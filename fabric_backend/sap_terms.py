"""SAP business words and customizing: rules D4, D5 and C1 to C6 (2026-12-11, round SR4).

Layers 1 and 2 of "SAP business rules: where they live and what Krusgraph checks" (/docs/concepts/sap-business-rules).
Round SR2 read the Data Dictionary's keys and links (ddic.py); this module reads its texts and a few customizing tables
when the customer has mirrored them into Fabric next to the business tables, through the same read-only SQL connection.
Nothing connects to an SAP system, and nothing here is guessed: a text is shown only when it stands in a landed text
table, a code without a text is shown as its code, and every number is counted on the rows.

What is read (each optional; what is missing is said, and the rule that needs it reads nothing):

- DD03L, the fields of the landed tables with their data element (ROLLNAME) and domain (DOMNAME), active rows only.
- DD04T, the data element texts (DDTEXT) per language (DDLANGUAGE).
- DD07L, the fixed values of a domain (DOMNAME, DOMVALUE_L), and DD07T, their texts per language. When DD07L has
  landed its values are the declared ones and DD07T only gives them a text (a value without a text is shown as its
  value); without DD07L the declared values are those DD07T gives a text in any language, as before. Only single values
  are read: an interval (DD07L's upper value) is not read, so a domain declared with intervals is not counted.
- TVAK and TVAKT, the order types and their texts; TVAP and TVAPT, the item categories, their billing relevance
  (FKREL) and texts; TVKO, the sales organizations' company codes.

The rules:

  D4  a field's business name is its data element's text in the chosen language. Not counted as true; what is counted
      is the coverage: how many landed fields have a text in each language. The text becomes the column's description
      in the semantic model draft, the ontology draft and data_dictionary, marked as declared.
  D5  a field whose domain has fixed values should hold only those values: the values outside them are counted, with
      their rows. A blank is no value and is counted apart.
  C1  the order type (VBAK.AUART) gets its text from TVAKT: orders whose type TVAK lacks are counted, and a type
      without a text in the language is shown as its code.
  C2  the same for the item category (VBAP.PSTYV) against TVAP and TVAPT.
  C3  a setting becomes a rule counted against the process flow (sap_flow.py). One rule in this round, C3-1: an item
      category that is not billing relevant (TVAP.FKREL blank) gets no invoice. Counted: the items that follow it and
      the items that do not.
  C4  the organization holds together: an invoice's company code (VBRK.BUKRS) against its sales organization's
      (TVKO.BUKRS), over the SAP pack's link VBRK -> TVKO.
  C5  a code in customizing that no row uses: information, not a fault (an extract can be a sample).
  C6  a code in the customer's own namespace (starting with Z or Y) is marked "customer's own"; no text is guessed.

Field names. FIELDS lists what is read. STANDARD_DICTIONARY_NAMES lists the names not found on SAP's public help pages
(help.sap.com) on 11 December 2026 that match SAP's standard data dictionary (SAP ECC and SAP S/4HANA), confirmed from
the standard dictionary on 13 December 2026 and not checked in a system (sap_names.py holds the levels). NOT_CHECKED,
the names not checked against SAP documentation, is empty. Both are marked on the docs page too.

Tested on the synthetic SAP demo's business-rules extension (sap_demo36.rules_tables), not run on an SAP system.
Krusgraph is independent and not affiliated with SAP.

    present(schema)                         -> whether a table read here has landed
    check(plan, schema, rows, language)     -> the report (plan.sap_terms)
    description(report, table, column)      -> the column's declared description, or None
    digest(report)                          -> the report without SQL, for a tool's answer
"""
from __future__ import annotations

from . import sap_names as _names
from .dialects import DATABRICKS, of as dialect_of

RULE = "SAP terms"
RULE_VERSION = "SR4-1 (11 December 2026)"
PROVENANCE = "declared by SAP's text and customizing tables, not counted"
STATUS = ("texts and code lists are declared and shown as declared; what is counted is the coverage, the codes and values "
          "outside what is declared, and the rules C3 and C4 on the rows")
LANGUAGE = "E"
ACTIVE = "A"
MAX_COUNTS = 20                       # D5: at most this many fields counted in one plan
EXAMPLES = 5
FIELDS = {
    "DD03L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "ROLLNAME", "DOMNAME"),
    "DD04T": ("ROLLNAME", "DDLANGUAGE", "DDTEXT"),
    "DD07T": ("DOMNAME", "DDLANGUAGE", "DOMVALUE_L", "DDTEXT"),
    "DD07L": ("DOMNAME", "DOMVALUE_L"),
    "TVAK": ("MANDT", "AUART"),
    "TVAKT": ("MANDT", "SPRAS", "AUART", "BEZEI"),
    "TVAP": ("MANDT", "PSTYV", "FKREL"),
    "TVAPT": ("MANDT", "SPRAS", "PSTYV", "VTEXT"),
    "TVKO": ("MANDT", "VKORG", "BUKRS"),
}
# The one place: names read here that were not found on SAP's public help pages on 11 December 2026 (ROLLNAME only
# beside another table; SPRAS, TVAP's own PSTYV and VKORG not as these tables' fields; DD07L's fields) and that match
# SAP's standard data dictionary, not checked in a system (sap_names.STANDARD_DICTIONARY).
STANDARD_DICTIONARY_NAMES = ("DD03L.ROLLNAME", "DD04T.ROLLNAME", "DD07L.DOMNAME", "DD07L.DOMVALUE_L", "TVAKT.SPRAS",
                             "TVAPT.SPRAS", "TVAP.PSTYV", "TVKO.VKORG", "VBRK.VKORG")
NOT_CHECKED: tuple[str, ...] = ()                     # sap_names.NOT_CHECKED: none today
CODES = {
    "order_type": {"rule": "C1", "table": "VBAK", "column": "AUART", "customizing": "TVAK", "texts": "TVAKT", "text": "BEZEI"},
    "item_category": {"rule": "C2", "table": "VBAP", "column": "PSTYV", "customizing": "TVAP", "texts": "TVAPT", "text": "VTEXT"},
}
C3_RULES = {"C3-1": "an item category that is not billing relevant (TVAP.FKREL blank) gets no invoice"}
CUSTOMER_NAMESPACE = ("Z", "Y")


def _name(name: str) -> str:
    from .sap_pack import table_name
    return table_name(name)


def _cols(table) -> dict[str, str]:
    from .sap_pack import _cols as c
    return c(table)


def _col(table, field: str) -> str | None:
    from .sap_pack import _norm
    return _cols(table).get(_norm(field))


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def tables(schema) -> dict[str, str]:
    """{pack name: the schema's table} for every table of the schema, first spelling wins."""
    out: dict[str, str] = {}
    for t in schema:
        out.setdefault(_name(t.name), t.name)
    return out


def present(schema) -> bool:
    """Whether a text or customizing table read here has landed (DD04T, DD07T or DD07L with DD03L, TVAK or TVAP)."""
    have = set(tables(schema))
    return bool({"TVAK", "TVAP"} & have) or ("DD03L" in have and bool({"DD04T", "DD07T", "DD07L"} & have))


def _lit(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def _blank(expr: str) -> str:
    return f"COALESCE(LTRIM(RTRIM({expr})), '') = ''"


class _R:
    """Reading the landed tables: their columns as the schema spells them, through one dialect."""

    def __init__(self, schema, rows, report):
        self.schema, self.rows, self.report = schema, rows, report
        self.t = tables(schema)
        self.d = dialect_of(rows)

    def has(self, name: str, *fields: str) -> bool:
        return name in self.t and all(_col(self.schema[self.t[name]], f) for f in fields)

    def missing(self, name: str, *fields: str) -> str:
        if name not in self.t:
            return f"{name} has not landed"
        gone = [f for f in fields if not _col(self.schema[self.t[name]], f)]
        return (f"{self.t[name]} lacks the column(s) {', '.join(gone)}"
                + _names.missing_note([f"{name}.{f}" for f in gone], STANDARD_DICTIONARY_NAMES, NOT_CHECKED, "sap_terms"))

    def c(self, name: str, field: str, d=None) -> str:
        return (d or self.d).quote(_col(self.schema[self.t[name]], field))

    def ref(self, name: str, d=None) -> str:
        return (d or self.d).table(self.schema.schema, self.t[name])

    def select(self, name: str, fields, where: str = "") -> list[dict]:
        q = self.d.quote
        sql = (f"SELECT {', '.join(self.c(name, f) + ' AS ' + q(f) for f in fields)} FROM {self.ref(name)}"
               + (f" WHERE {where}" if where else ""))
        return [{k.upper(): _s(v) for k, v in dict(r).items()} for r in self.rows(sql)]

    def all(self, sql: str) -> list[dict]:
        return [{k.lower(): v for k, v in dict(r).items()} for r in self.rows(sql)]


def _n(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------------------------------------------------
# the check

def check(plan, schema, rows, language: str = LANGUAGE) -> dict:
    """D4, D5 and C1 to C6 over `rows(sql)`; the plan's business tables are what the texts describe. Each part is
    counted or says why not; a query that fails is reported, not raised."""
    report = {"rule": RULE, "version": RULE_VERSION, "provenance": PROVENANCE, "status": STATUS, "language": language,
              "name_levels": _names.report(STANDARD_DICTIONARY_NAMES, NOT_CHECKED), "texts": {}, "coverage": None,
              "domains": [], "codes": {},
              "rules": [], "organization": None, "contract": [], "not_counted": [], "read": {}}
    r = _R(schema, rows, report)
    biz = {_name(t.name).upper(): t for t in plan.schema}

    def safe(rule, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - one part that cannot be read is said, not raised
            from .propose import error_text            # SEC3: the driver's message without values, hosts or logins
            report["not_counted"].append({"rule": rule, "why": f"the count failed ({type(e).__name__}: "
                                                                f"{error_text(e, schema)})"})
            return None
    fields = safe("D4/D5", lambda: _fields(r, biz)) if r.has("DD03L", *FIELDS["DD03L"]) else None
    if fields is None and not any(x["rule"] == "D4/D5" for x in report["not_counted"]):
        report["not_counted"].append({"rule": "D4/D5", "why": "not counted: " + r.missing("DD03L", *FIELDS["DD03L"])})
    if fields is not None:
        if r.has("DD04T", *FIELDS["DD04T"]):
            safe("D4", lambda: _d4(r, biz, fields, language, report))
        else:
            report["not_counted"].append({"rule": "D4", "why": "not counted: " + r.missing("DD04T", *FIELDS["DD04T"])})
        if r.has("DD07L", *FIELDS["DD07L"]) or r.has("DD07T", *FIELDS["DD07T"]):
            safe("D5", lambda: _d5(r, biz, fields, language, report))
        else:
            report["not_counted"].append({"rule": "D5", "why": "not counted: " + r.missing("DD07L", *FIELDS["DD07L"])
                                          + "; " + r.missing("DD07T", *FIELDS["DD07T"])})
    for kind, spec in CODES.items():
        safe(spec["rule"], lambda kind=kind, spec=spec: _codes(r, kind, spec, language, report))
    safe("C3", lambda: _c3(r, plan, report))
    safe("C4", lambda: _c4(r, report))
    report["summary"] = _summary(report)
    return report


def _fields(r: _R, biz: dict) -> list[dict]:
    """The active DD03L rows of the landed business tables whose field has landed: table, column, element, domain."""
    names = ", ".join(_lit(n) for n in sorted(biz)) or "''"
    got = r.select("DD03L", FIELDS["DD03L"], f"UPPER({r.c('DD03L', 'TABNAME')}) IN ({names})")
    out = []
    for x in got:
        if x["AS4LOCAL"].upper() != ACTIVE or x["FIELDNAME"].startswith("."):
            continue
        t = biz.get(x["TABNAME"].upper())
        col = _col(t, x["FIELDNAME"]) if t is not None else None
        if col:
            out.append({"table": t.name, "column": col, "element": x["ROLLNAME"], "domain": x["DOMNAME"]})
    r.report["read"]["DD03L"] = len(out)
    return out


def _d4(r: _R, biz, fields: list[dict], language: str, report: dict) -> None:
    els = sorted({f["element"] for f in fields if f["element"]})
    texts: dict[str, dict[str, str]] = {}
    for i in range(0, len(els), 400):
        chunk = ", ".join(_lit(e) for e in els[i:i + 400])
        for x in r.select("DD04T", FIELDS["DD04T"], f"{r.c('DD04T', 'ROLLNAME')} IN ({chunk})"):
            if x["DDTEXT"]:
                texts.setdefault(x["DDLANGUAGE"].upper(), {})[x["ROLLNAME"]] = x["DDTEXT"]
    report["read"]["DD04T"] = sum(len(v) for v in texts.values())
    mine = texts.get(language.upper(), {})
    for f in fields:
        if f["element"] in mine:
            report["texts"].setdefault(f["table"], {})[f["column"]] = {"text": mine[f["element"]], "element": f["element"],
                                                                      "source": "DD04T"}
    every = set().union(*[set(v) for v in texts.values()]) if texts else set()
    report["coverage"] = {
        "rule": "D4", "fields": len(fields), "language": language,
        "with_text": {lang: sum(1 for f in fields if f["element"] in v) for lang, v in sorted(texts.items())},
        "missing_in": {lang: sorted(every - set(v))[:EXAMPLES * 4] for lang, v in sorted(texts.items()) if every - set(v)},
    }


def _d5(r: _R, biz, fields: list[dict], language: str, report: dict) -> None:
    doms = sorted({f["domain"] for f in fields if f["domain"]})
    if not doms:
        report["not_counted"].append({"rule": "D5", "why": "no landed field names a domain in DD03L"})
        return
    inlist = ", ".join(_lit(x) for x in doms)
    texts: dict[str, dict[str, str]] = {}                    # DD07T: domain -> value -> text in the language ("" if none)
    if r.has("DD07T", *FIELDS["DD07T"]):
        got = r.select("DD07T", FIELDS["DD07T"], f"{r.c('DD07T', 'DOMNAME')} IN ({inlist})")
        for x in got:
            v = texts.setdefault(x["DOMNAME"], {})
            if x["DDLANGUAGE"].upper() == language.upper():
                v[x["DOMVALUE_L"]] = x["DDTEXT"]
            else:
                v.setdefault(x["DOMVALUE_L"], "")
        report["read"]["DD07T"] = len(got)
    if r.has("DD07L", *FIELDS["DD07L"]):                     # the value list itself; DD07T only gives the texts
        source = "DD07L"
        values: dict[str, dict[str, str]] = {}
        got = r.select("DD07L", FIELDS["DD07L"], f"{r.c('DD07L', 'DOMNAME')} IN ({inlist})")
        for x in got:
            if x["DOMVALUE_L"]:
                values.setdefault(x["DOMNAME"], {})[x["DOMVALUE_L"]] = texts.get(x["DOMNAME"], {}).get(x["DOMVALUE_L"], "")
        report["read"]["DD07L"] = len(got)
    else:
        source = "DD07T"
        values = texts
        if "DD07L" in r.t:
            report["not_counted"].append({"rule": "D5", "why": "DD07L not read: " + r.missing("DD07L", *FIELDS["DD07L"])
                                          + "; the declared values are those DD07T gives a text"})
    todo = [f for f in fields if f["domain"] in values]
    if len(todo) > MAX_COUNTS:
        report["not_counted"].append({"rule": "D5", "why": f"{len(todo) - MAX_COUNTS} field(s) with fixed values left "
                                      f"uncounted: at most {MAX_COUNTS} in one plan"})
    for f in todo[:MAX_COUNTS]:
        t = biz[_name(f["table"]).upper()]
        ref, col = r.d.table(r.schema.schema, t.name), r.d.quote(f["column"])
        counted = r.all(f"SELECT {col} AS v, COUNT(*) AS n FROM {ref} GROUP BY {col}")
        declared = values[f["domain"]]
        outside = sorted(({"value": _s(x["v"]), "rows": _n(x["n"])} for x in counted
                          if _s(x["v"]) and _s(x["v"]) not in declared), key=lambda x: (-x["rows"], x["value"]))
        blank = sum(_n(x["n"]) for x in counted if not _s(x["v"]))
        entry = {"rule": "D5", "table": f["table"], "column": f["column"], "domain": f["domain"], "values_from": source,
                 "declared": len(declared), "codes": [{"code": k, "shown": v or k} for k, v in sorted(declared.items())],
                 "outside": outside[:EXAMPLES * 4], "outside_rows": sum(x["rows"] for x in outside), "blank_rows": blank}
        report["domains"].append(entry)
        inlist = ", ".join(_lit(k) for k in sorted(declared))
        D = DATABRICKS
        report["contract"].append({
            "table": f["table"], "id": f"d5-{f['table']}-{f['column']}", "dimension": "validity",
            "name": f"{f['table']}.{f['column']} holds only its domain's fixed values",
            "description": (f"Rows of {f['table']} whose {f['column']} is not blank and not among the fixed values of the "
                            f"domain {f['domain']} ({source}, declared). Rule D5."),
            "counted": entry["outside_rows"],
            "sql": (f"SELECT COUNT(*) AS n FROM {D.table(r.schema.schema, t.name)} WHERE {D.quote(f['column'])} IS NOT NULL "
                    f"AND TRIM({D.quote(f['column'])}) <> '' AND {D.quote(f['column'])} NOT IN ({inlist})")})


def _codes(r: _R, kind: str, spec: dict, language: str, report: dict) -> None:
    tab, col, cust, texts, text = spec["table"], spec["column"], spec["customizing"], spec["texts"], spec["text"]
    if not r.has(cust, "MANDT", col):
        report["not_counted"].append({"rule": spec["rule"], "why": "not counted: " + r.missing(cust, "MANDT", col)})
        return
    if not r.has(tab, "MANDT", col):
        report["not_counted"].append({"rule": spec["rule"], "why": "not counted: " + r.missing(tab, "MANDT", col)})
        return
    known = {(x["MANDT"], x[col]) for x in r.select(cust, ("MANDT", col))}
    said: dict[tuple[str, str], str] = {}
    if r.has(texts, "MANDT", "SPRAS", col, text):
        for x in r.select(texts, ("MANDT", "SPRAS", col, text), f"{r.c(texts, 'SPRAS')} = {_lit(language)}"):
            if x[text]:
                said[(x["MANDT"], x[col])] = x[text]
    else:
        report["not_counted"].append({"rule": spec["rule"], "why": "texts not read: " + r.missing(texts, "MANDT", "SPRAS", col, text)
                                      + "; every code is shown as its code"})
    m, c = r.c(tab, "MANDT"), r.c(tab, col)
    used = {(_s(x["m"]), _s(x["v"])): _n(x["n"]) for x in r.all(f"SELECT {m} AS m, {c} AS v, COUNT(*) AS n FROM {r.ref(tab)} GROUP BY {m}, {c}")}
    per: dict[str, dict] = {}
    for (client, code) in sorted(set(used) | known):
        if not code:
            continue
        e = per.setdefault(client, {"codes": [], "not_in_customizing": [], "without_text": [], "unused": [], "customer_own": []})
        row = {"code": code, "text": said.get((client, code)), "shown": said.get((client, code)) or code,
               "rows": used.get((client, code), 0), "in_customizing": (client, code) in known,
               "customer_own": code[:1] in CUSTOMER_NAMESPACE}
        e["codes"].append(row)
        if not row["in_customizing"]:
            e["not_in_customizing"].append({"code": code, "rows": row["rows"]})
        elif row["text"] is None:
            e["without_text"].append(code)
        if row["in_customizing"] and row["rows"] == 0:
            e["unused"].append(code)                                               # C5
        if row["customer_own"] and row["in_customizing"]:
            e["customer_own"].append(code)                                         # C6
    report["codes"][kind] = {"rule": spec["rule"], "table": r.t[tab], "column": _col(r.schema[r.t[tab]], col),
                             "customizing": r.t[cust], "texts": r.t.get(texts), "language": language, "clients": per,
                             "blank_rows": sum(n for (cl, v), n in used.items() if not v)}
    D = DATABRICKS
    bad = sum(x["rows"] for e in per.values() for x in e["not_in_customizing"])
    on = " AND ".join(f"k.{r.c(cust, f, D)} = v.{r.c(tab, f, D)}" for f in ("MANDT", col))
    report["contract"].append({
        "table": r.t[tab], "id": f"{spec['rule'].lower()}-{r.t[tab]}-{col}", "dimension": "consistency",
        "name": f"every {r.t[tab]}.{col} is a code in {r.t[cust]}",
        "description": f"Rows of {r.t[tab]} whose {col} is not blank and not in {r.t[cust]} (customizing). Rule {spec['rule']}.",
        "counted": bad,
        "sql": (f"SELECT COUNT(*) AS n FROM {r.ref(tab, D)} AS v LEFT JOIN {r.ref(cust, D)} AS k ON {on} "
                f"WHERE k.{r.c(cust, 'MANDT', D)} IS NULL AND TRIM(v.{r.c(tab, col, D)}) <> ''")})


def _c3(r: _R, plan, report: dict) -> None:
    from . import sap_flow
    if not r.has("TVAP", "MANDT", "PSTYV", "FKREL") or not r.has("VBAP", "MANDT", "VBELN", "POSNR", "PSTYV"):
        why = r.missing("TVAP", "MANDT", "PSTYV", "FKREL") if not r.has("TVAP", "MANDT", "PSTYV", "FKREL") else r.missing("VBAP", "PSTYV")
        report["not_counted"].append({"rule": "C3-1", "why": "not counted: " + why})
        return
    if not sap_flow.applies(plan):
        report["not_counted"].append({"rule": "C3-1", "why": "not counted: the process flow (VBFA) has not landed"})
        return

    def sql(d, what: str) -> str:
        ft = sap_flow._T(plan)
        s = sap_flow._Sql(ft, lambda p: d.table(r.schema.schema, ft.name[p]), d.quote, sap_flow.categories())
        i = "i"
        on = " AND ".join(f"c.{r.c('TVAP', f, d)} = {s.col('VBAP', i, f)}" for f in ("MANDT", "PSTYV"))
        base = (f"FROM {r.ref('VBAP', d)} AS i JOIN {r.ref('TVAP', d)} AS c ON {on} "
                f"LEFT JOIN (SELECT DISTINCT u.m AS m, u.o AS o, u.p AS p, 1 AS k FROM ({s.order_invoices()}) AS u) AS x "
                f"ON {s.on_item(i, 'x')} WHERE {_blank('c.' + r.c('TVAP', 'FKREL', d))}")
        if what == "counts":
            return (f"SELECT COUNT(*) AS n, SUM(CASE WHEN x.k IS NULL THEN 1 ELSE 0 END) AS follow, "
                    f"SUM(CASE WHEN x.k IS NULL THEN 0 ELSE 1 END) AS breaks {base}")
        if what == "examples":
            return f"SELECT {s.col('VBAP', i, 'MANDT')} AS m, {s.col('VBAP', i, 'VBELN')} AS o, {s.col('VBAP', i, 'POSNR')} AS p {base} AND x.k IS NOT NULL"
        return f"SELECT COUNT(*) AS n {base} AND x.k IS NOT NULL"
    got = r.all(sql(r.d, "counts"))[0]
    cats = sorted({x["PSTYV"] for x in r.select("TVAP", ("MANDT", "PSTYV", "FKREL")) if not x["FKREL"]})
    ex = sorted((_s(x["m"]), _s(x["o"]), _s(x["p"])) for x in r.all(sql(r.d, "examples")))[:EXAMPLES]
    entry = {"id": "C3-1", "rule": C3_RULES["C3-1"], "item_categories": cats, "items": _n(got.get("n")),
             "follow": _n(got.get("follow")), "do_not_follow": _n(got.get("breaks")),
             "examples": [{"client": m, "order": o, "item": p} for m, o, p in ex],
             "said": (f"The rule is followed by {_n(got.get('follow'))} order item(s); {_n(got.get('breaks'))} do not follow it "
                      "(they have an invoice in the flow)")}
    report["rules"].append(entry)
    report["contract"].append({
        "table": r.t["VBAP"], "id": "c3-1", "dimension": "consistency", "name": f"C3-1: {C3_RULES['C3-1']}",
        "description": ("Order items whose item category is not billing relevant in TVAP (FKREL blank, declared) and that "
                        "have an invoice in the process flow (VBFA). Rule C3-1."),
        "counted": entry["do_not_follow"], "sql": sql(DATABRICKS, "contract")})


def _c4(r: _R, report: dict) -> None:
    need = {"VBRK": ("MANDT", "VBELN", "VKORG", "BUKRS"), "TVKO": ("MANDT", "VKORG", "BUKRS")}
    for t, f in need.items():
        if not r.has(t, *f):
            report["not_counted"].append({"rule": "C4", "why": "not counted: " + r.missing(t, *f)})
            return

    def sql(d, what: str) -> str:
        on = " AND ".join(f"o.{r.c('TVKO', f, d)} = k.{r.c('VBRK', f, d)}" for f in ("MANDT", "VKORG"))
        differ = f"o.{r.c('TVKO', 'BUKRS', d)} <> k.{r.c('VBRK', 'BUKRS', d)}"
        base = f"FROM {r.ref('VBRK', d)} AS k LEFT JOIN {r.ref('TVKO', d)} AS o ON {on}"
        if what == "counts":
            return (f"SELECT COUNT(*) AS n, SUM(CASE WHEN o.{r.c('TVKO', 'MANDT', d)} IS NULL THEN 1 ELSE 0 END) AS no_org, "
                    f"SUM(CASE WHEN {differ} THEN 1 ELSE 0 END) AS differ {base}")
        if what == "examples":
            return f"SELECT k.{r.c('VBRK', 'MANDT', d)} AS m, k.{r.c('VBRK', 'VBELN', d)} AS v {base} WHERE {differ}"
        return f"SELECT COUNT(*) AS n {base} WHERE {differ}"
    got = r.all(sql(r.d, "counts"))[0]
    ex = sorted((_s(x["m"]), _s(x["v"])) for x in r.all(sql(r.d, "examples")))[:EXAMPLES]
    report["organization"] = {"rule": "C4", "invoices": _n(got.get("n")), "differ": _n(got.get("differ")),
                              "without_sales_organization": _n(got.get("no_org")),
                              "examples": [{"client": m, "invoice": v} for m, v in ex]}
    report["contract"].append({
        "table": r.t["VBRK"], "id": "c4", "dimension": "consistency",
        "name": f"{r.t['VBRK']}.BUKRS is its sales organization's company code",
        "description": "Invoices whose company code differs from the one TVKO gives their sales organization. Rule C4.",
        "counted": report["organization"]["differ"], "sql": sql(DATABRICKS, "contract")})


def _summary(r: dict) -> list[str]:
    out = []
    cv = r.get("coverage")
    if cv:
        langs = ", ".join(f"{n} in {lang}" for lang, n in cv["with_text"].items())
        out.append(f"D4: of {cv['fields']} landed field(s) described in DD03L, {langs} have a data element text (DD04T)"
                   + "".join(f"; without a text in {lang}: {', '.join(v)}" for lang, v in cv["missing_in"].items()))
    for d in r["domains"]:
        if d["outside"]:
            vals = ", ".join(f"{x['value']!r} ({x['rows']} row(s))" for x in d["outside"])
            out.append(f"D5: {d['table']}.{d['column']} holds value(s) outside its domain {d['domain']}: {vals}")
    if r["domains"] and not any(d["outside"] for d in r["domains"]):
        out.append(f"D5: {len(r['domains'])} field(s) with fixed values counted; every value is declared")
    for kind, c in r["codes"].items():
        for client, e in sorted(c["clients"].items()):
            parts = []
            if e["not_in_customizing"]:
                parts.append("not in " + c["customizing"] + ": " + ", ".join(f"{x['code']} ({x['rows']} row(s))" for x in e["not_in_customizing"]))
            if e["without_text"]:
                parts.append(f"without a text in {c['language']} (shown as the code): " + ", ".join(e["without_text"]))
            if e["unused"]:
                parts.append("in customizing, used by no row (C5): " + ", ".join(e["unused"]))
            if e["customer_own"]:
                parts.append("customer's own (C6): " + ", ".join(e["customer_own"]))
            out.append(f"{c['rule']} ({kind.replace('_', ' ')}, {c['table']}.{c['column']}, client {client}): "
                       + ("; ".join(parts) if parts else "every code is in customizing and has a text"))
    for x in r["rules"]:
        out.append(f"{x['id']}: {x['said']}")
    o = r.get("organization")
    if o:
        out.append(f"C4: {o['differ']} of {o['invoices']} invoice(s) carry another company code than their sales "
                   f"organization's (TVKO); {o['without_sales_organization']} have no sales organization in TVKO")
    out += [f"{n['rule']}: {n['why']}" for n in r["not_counted"]]
    return out


# --------------------------------------------------------------------------------------------------------------------
# what the drafts read

def text(report: dict | None, table: str, column: str) -> str | None:
    """The column's data element text in the report's language, only when it stands in a landed DD04T."""
    if not report:
        return None
    x = (report.get("texts") or {}).get(table, {}).get(column)
    return x["text"] if x else None


def code_list(report: dict | None, table: str, column: str) -> list[dict] | None:
    """[{code, shown}] for a coded column: an order type, an item category (C1, C2; the first client's list) or a field
    with fixed values (D5). `shown` is the text when a landed text table has one, else the code itself."""
    if not report:
        return None
    for c in (report.get("codes") or {}).values():
        if c["table"] == table and c["column"] == column and c["clients"]:
            first = c["clients"][sorted(c["clients"])[0]]
            return [{"code": x["code"], "shown": x["shown"]} for x in first["codes"] if x["in_customizing"]]
    for d in report.get("domains") or []:
        if d["table"] == table and d["column"] == column:
            return list(d["codes"])
    return None


def description(report: dict | None, table: str, column: str, limit: int = 12) -> str | None:
    """The column's description from what is declared, marked as such, or None: the text (D4) and the codes (C1, C2,
    D5), a code without a text shown as the code. Nothing is written that is not in a landed table."""
    t, codes = text(report, table, column), code_list(report, table, column)
    if not t and not codes:
        return None
    parts = []
    if t:
        parts.append(f"{t} (SAP data element text, DD04T; declared, not counted)")
    if codes:
        shown = "; ".join(x["code"] if x["shown"] == x["code"] else f"{x['code']} {x['shown']}" for x in codes[:limit])
        more = f"; and {len(codes) - limit} more" if len(codes) > limit else ""
        parts.append(f"Codes (declared): {shown}{more}")
    return ". ".join(parts)


def describe(plan, table: str, column: str) -> str | None:
    """The column's declared description for a draft: SAP's own tables (above), then a term from a declared rules file
    (round SR5, declared_rules.py), each marked with where it is declared. None when neither declares one."""
    from . import declared_rules
    said = description(getattr(plan, "sap_terms", None), table, column)
    term = declared_rules.text(getattr(plan, "declared_rules", None), table, column)
    if term:
        said = (said + ". " if said else "") + f"{term} ({declared_rules.PROVENANCE})"
    return said


def alt_label(plan, table: str, column: str) -> str | None:
    """A synonym for the ontology: the SAP data element text, else a declared rules file's term."""
    from . import declared_rules
    return text(getattr(plan, "sap_terms", None), table, column) or declared_rules.text(getattr(plan, "declared_rules", None), table, column)


def contract_rules(report: dict | None) -> list[dict]:
    return list((report or {}).get("contract") or [])


def digest(report: dict | None) -> dict | None:
    """The report without its SQL and its per-column texts, for an answer that must stay small."""
    if not report:
        return None
    out = {k: v for k, v in report.items() if k not in ("contract", "texts")}
    out["texts"] = sum(len(v) for v in (report.get("texts") or {}).values())
    out["contract_rules"] = [{k: v for k, v in x.items() if k != "sql"} for x in report.get("contract") or []]
    return out
