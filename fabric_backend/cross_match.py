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

**The shared entity** ("Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite") exists only
once the person has accepted a link; its gold (`gold_sql`) is built from the accepted links only: `gold.xref_customer`
(one row per source row of each system taking part, its `source_system`, and the conformed `customer_key`: rows joined
by accepted links, transitively, share one key), `gold.dim_customer` (one row per conformed customer, with
`source_system`, the system its name comes from by the first system in schema order, and one row count per system),
and each system's order headers and lines re-keyed to `customer_key` (a header through its customer, a line through
its header, each through one row per key, so no order row is repeated). No row value in any answer: the SQL is for the
notebook, the answers carry counts.

**MLC2: Create builds it.** `build_spec` is what the gold notebook builds (gold.shared_cells) with the checks that fail
its run; `conformed_tables` what the model on gold and the ontology read; `readback` what verify_build compares with
the dry run on the built tables.
"""
from __future__ import annotations

from . import id_checks as _id_checks
from . import own_masters as _own_masters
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
              "DOMAIN": "lower case, the domain of an e-mail address or web site (no http://, https://, www. or path)",
              "GTIN": ("trimmed, spaces and dashes removed, padded with zeros to 14 digits; a value that is not 8, 12, 13 "
                       "or 14 digits or fails the GS1 check digit never matches")}
NORM_WORDS.update(_id_checks.WORDS)  # IDCHK1: ORGNR, VAT, LEI, IBAN, GLN; IDCHK2: BANKGIRO, PLUSGIRO (switch on only)
LEGAL_FORMS = ("ab", "publ", "ltd", "limited", "plc", "oy", "oyj", "as", "asa", "aps", "gmbh", "ag", "inc", "llc", "bv",
               "nv", "sa", "sarl", "srl", "spa", "co", "corp")
WORDING = ("If a link is in the rows, by a shared key or identifier, the check finds it and counts it; weaker matches "
           "go to you for review.")

# The customer masters by system: table, key, customer number, name column, web/e-mail columns, a parent read through a
# link, the order headers that point at the master and the order lines that point at a header (both re-keyed in the
# gold). `name` is the system's name as the editor and the answers say it ("Customer across Dynamics 365 and Infor M3");
# a schema with no recognised master is said by its own name. Names case-insensitive; a table is taken only when its key
# and number columns are all there (Dataverse `account` and Salesforce `Account` differ by them).
MASTERS = (
    {"system": "Dynamics 365 (Dataverse)", "name": "Dynamics 365", "words": ("d365", "dynamics", "dataverse"), "table": "account",
     "key": ("accountid",), "number": "accountnumber", "name_column": "name", "domain": ("websiteurl", "emailaddress1"),
     "facts": (("salesorder", ("customerid",)),),
     "lines": (("salesorderdetail", ("salesorderid",), "salesorder", ("salesorderid",)),)},
    {"system": "Salesforce", "name": "Salesforce", "words": ("sfdc", "salesforce"), "table": "Account", "key": ("Id",),
     "number": "AccountNumber", "name_column": "Name", "domain": ("Website",), "facts": (("Opportunity", ("AccountId",)),),
     "lines": (("OpportunityLineItem", ("OpportunityId",), "Opportunity", ("Id",)),)},
    {"system": "Infor M3", "name": "Infor M3", "words": ("m3",), "table": "OCUSMA", "key": ("CONO", "CUNO"), "number": "CUNO",
     "name_column": "CUNM", "domain": (), "facts": (("OOHEAD", ("CONO", "CUNO")),),
     "lines": (("OOLINE", ("CONO", "ORNO"), "OOHEAD", ("CONO", "ORNO")),)},
    {"system": "Oracle E-Business Suite", "name": "Oracle E-Business Suite", "words": ("ebs", "oracle"),
     "table": "HZ_CUST_ACCOUNTS", "key": ("CUST_ACCOUNT_ID",), "number": "ACCOUNT_NUMBER", "name_column": "HZ_PARTIES.PARTY_NAME",
     "parent": {"table": "HZ_PARTIES", "on": (("PARTY_ID", "PARTY_ID"),)}, "domain": ("HZ_PARTIES.URL",),
     "facts": (("OE_ORDER_HEADERS_ALL", ("SOLD_TO_ORG_ID",)),),
     "lines": (("OE_ORDER_LINES_ALL", ("HEADER_ID",), "OE_ORDER_HEADERS_ALL", ("HEADER_ID",)),)},
    {"system": "SAP", "name": "SAP", "words": ("sap",), "table": "KNA1", "key": ("MANDT", "KUNNR"), "number": "KUNNR",
     "name_column": "NAME1", "domain": (), "facts": (("VBAK", ("MANDT", "KUNNR")),),
     "lines": (("VBAP", ("MANDT", "VBELN"), "VBAK", ("MANDT", "VBELN")),)},
    {"system": "Business Central", "name": "Business Central", "words": ("bc", "businesscentral"), "table": "Customer",
     "key": ("No",), "number": "No", "name_column": "Name", "domain": ("E_Mail", "Home_Page"), "facts": (), "lines": ()},
)

IDENTIFIERS = {                     # combine.IDENTIFIERS plus the systems' own names for the VAT id (joined words)
    "vat id": ("vat", "vatid", "vatno", "vatnumber", "stceg", "ustid", "vatregistrationnumber", "taxid", "vrno",
               "taxreference"),
    "organisation number": ("orgnr", "orgno", "orgnumber", "organisationnumber", "organizationnumber", "regno",
                            "registrationnumber", "companynumber", "corporateid"),
    "DUNS number": ("duns", "dunsno", "dunsnumber"),
    "GLN": ("gln", "globallocationnumber"),
}


def identifiers() -> dict[str, tuple[str, ...]]:
    """IDENTIFIERS; IDCHK1: with KRUSGRAPH_ID_CHECKS on, LEI and IBAN too (id_checks.EXTRA_IDENTIFIERS); CARD2: with
    KRUSGRAPH_SOURCE_CARDS2 on, Spiris's and Visma.net's names too (source_cards2.EXTRA_IDENTIFIERS); E2E1: with
    KRUSGRAPH_CARD_MASTERS on, Business Central's own VAT column (card_masters.identifiers)."""
    from . import card_masters, id_checks, source_cards2, source_cards3
    return _own_masters.identifiers(card_masters.identifiers(source_cards3.identifiers(source_cards2.identifiers(
        {**IDENTIFIERS, **id_checks.EXTRA_IDENTIFIERS} if id_checks.on() else IDENTIFIERS))))   # E2E2: the VAT id's German and Swedish names


def identifier_of(column: str) -> str | None:
    """M1: which official identifier a column is named as (`new_vatnumber`, `VAT_Number__c`, `VRNO`), or None."""
    j = _joined(column)
    for kind, names in identifiers().items():
        if j in names or any(j.endswith(n) and len(n) >= 4 for n in names):
            return kind
    return None


# ------------------------------------------------------------------------------------------------ the sides
def _schema_of(key: str) -> str:
    return key.split(".", 1)[0] if "." in key else ""


def _cols(t) -> dict[str, str]:
    from .prefixed_names import plain                              # LEFT1: KNA1~KUNNR in KNA1 is KUNNR
    return {plain(t.name, c.name).lower(): c.name for c in t.columns}


def _with_own(s: Schema, part: str, tables: dict, concept: str, ms):
    """The named systems' masters, and only when none of them is reached (sides stops at the first): E2E2, the schema's own
    master with KRUSGRAPH_OWN_MASTERS on."""
    yield from ms
    yield from _own_masters.master(s, part, tables, concept)


def sides(s: Schema, concept: str = "customer") -> dict[str, dict]:
    """{schema: side} for each schema of a combined plan with a customer master (MASTERS), in the plan's order. XL1:
    `concept` "product" or "supplier" reads that concept's masters instead (concept_masters.py, only with
    KRUSGRAPH_CONCEPT_MASTERS on; with it off they are none), by the same steps."""
    by_schema: dict[str, dict[str, object]] = {}
    for t in s:
        part = _schema_of(t.name)
        if part:
            by_schema.setdefault(part, {})[t.name.split(".", 1)[1].lower()] = t
    from .card_masters import masters
    if concept == "customer":
        ms, ident = masters(), identifier_of     # MASTERS; with KRUSGRAPH_CARD_MASTERS also the source cards' (XSRC1)
    else:
        from . import concept_masters as _cm
        ms, ident = _cm.masters(concept), _cm.identifier_for(concept)
    out: dict[str, dict] = {}
    for part, tables in by_schema.items():
        for m in _with_own(s, part, tables, concept, ms):
            t = tables.get(m["table"].lower())
            if t is None:
                continue
            cols = _cols(t)
            if not all(k.lower() in cols for k in (*m["key"], m["number"], *m.get("require", ()))):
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
            idents = [("t", c.name, t.name, k) for c in t.columns if (k := ident(c.name))]
            idents += [("t", cols[c.lower()], t.name, "GTIN") for c in m.get("gtin", ()) if c.lower() in cols]    # SYS5: a card's gtin_columns
            if parent:
                idents += [("u", c, parent["table"], k) for c in parent["columns"] if (k := ident(c))]
            facts = []
            for ft, fc in m.get("facts", ()):
                f = tables.get(ft.lower())
                if f is not None and all(x.lower() in _cols(f) for x in fc):
                    facts.append({"table": f.name, "cols": [_cols(f)[x.lower()] for x in fc]})
            lines = []
            for lt, lc, ht, hc in m.get("lines", ()):
                lf, hf = tables.get(lt.lower()), tables.get(ht.lower())
                if (lf is not None and hf is not None and any(f["table"] == hf.name for f in facts)
                        and all(x.lower() in _cols(lf) for x in lc) and all(x.lower() in _cols(hf) for x in hc)):
                    lines.append({"table": lf.name, "cols": [_cols(lf)[x.lower()] for x in lc], "header": hf.name,
                                  "header_cols": [_cols(hf)[x.lower()] for x in hc]})
            out[part] = {"schema": part, "system": m["system"], "system_name": m["name"], "table": t.name, "lines": lines,
                         "key": [cols[k.lower()] for k in m["key"]], "number": cols[m["number"].lower()],
                         "name": ref(m["name_column"]) if m["name_column"] else None, "parent": parent,
                         "domain": [r for d in m["domain"] if (r := ref(d))], "identifiers": idents, "facts": facts,
                         "words": sorted({w for w in (_words(part) + list(m["words"])) if len(w) >= 2}),
                         "columns": [c.name for c in t.columns], "types": {c.name: c.data_type for c in t.columns},
                         **({"number_is_row_id": True} if m.get("number_is_row_id") else {}),
                         **({"declared": [cols[c.lower()] for c in m["declared"] if c.lower() in cols]}
                            if m.get("declared") else {}),      # SVC1: a key the customer fills in (Zendesk external_id)
                         **({"concept": concept} if concept != "customer" else {})}
            from . import draft_totals as _draft                        # DRAFTSUM1: the rows that count, with KRUSGRAPH_TRUE_TOTALS
            if _draft.on() and (live := _draft.side_tables(s, out[part])):
                out[part]["live"] = live
            if concept != "customer" and not m["name_column"]:      # E2E1: compared by no name, but the shared row needs one to read
                said = next((cols[n] for n in ("name", "description") if n in cols), None)
                if said:
                    out[part]["label"] = ("t", said, t.name)
            break
    from .multi_schema import parts
    rank = {x.lower(): i for i, x in enumerate(parts(s.schema))}
    return dict(sorted(out.items(), key=lambda kv: (rank.get(kv[0].lower(), len(rank)), list(out).index(kv[0]))))


# ------------------------------------------------------------------------------------------------ the candidates
def _ref(side: dict, alias: str, col: str, table: str) -> dict:
    return {"schema": side["schema"], "system": side["system"], "system_name": side["system_name"], "master": side["table"],
            "table": table, "alias": alias, "column": col}


def _norm_of(rule: str, identifier) -> str:
    """The normalisation of a candidate: its rule's; XL1: a GTIN's with its check digit; IDCHK1: with
    KRUSGRAPH_ID_CHECKS on, an organisation number's, VAT id's, LEI's, IBAN's or GLN's with theirs."""
    if identifier == "GTIN":
        return "GTIN"
    if rule == "M1" and identifier:
        from . import id_checks
        if id_checks.on() and identifier in id_checks.KIND_NORM:
            return id_checks.KIND_NORM[identifier]
    return NORMS[rule]


def _cand(rule: str, a: dict, ra: tuple, b: dict, rb: tuple, why: str, **extra) -> dict:
    review = rule not in KEY_RULES or extra.get("identifier") in _review_kinds()    # IDCHK1: an IBAN is for review
    sep = "~" if review else ">"
    fa, fb = _ref(a, *ra), _ref(b, *rb)
    return {"id": f"{PREFIX}{fa['table']}.{fa['column']}{sep}{fb['table']}.{fb['column']}", "rule": rule,
            "rule_name": _payment(extra.get("identifier"), 0) or RULE_NAMES[rule],   # IDCHK1 IBAN, IDCHK2 giro
            "class": "review" if review else "key",
            "norm": _norm_of(rule, extra.get("identifier")),
            "why": why, "from": fa, "to": fb, **({"concept": a["concept"]} if a.get("concept") else {}), **extra}


def _payment(identifier, i: int) -> str | None:
    """IDCHK1/IDCHK2: a payment account's words (id_checks.PAYMENT: rule name, why, how, evidence), or None."""
    return _id_checks.PAYMENT[identifier][i] if identifier in _id_checks.PAYMENT else None


def _review_kinds() -> tuple[str, ...]:
    from . import id_checks
    return id_checks.REVIEW_KINDS if id_checks.on() else ()


def checked() -> tuple[str, ...]:
    """The norms that mark a value whose check digit fails with '#' (XL1: GTIN; IDCHK1: the id_checks norms)."""
    from . import id_checks
    return ("GTIN",) + id_checks.NORMS


def _every_kind() -> bool:
    from . import id_checks
    return id_checks.on()


def _text_type(t: str) -> bool:
    return any(k in str(t).lower() for k in ("char", "string", "text"))


def candidates(s: Schema, side_map: dict[str, dict] | None = None, concept: str = "customer") -> list[dict]:
    """Every candidate between the schemas' customer masters, by M0, M1, M2, M5 and M6 (names only; nothing counted),
    in rule order. Each names its rule, the column on each side and why. XL1: `concept` as in sides."""
    sd = side_map if side_map is not None else sides(s, concept)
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
            for c in pa.get("declared") or ():          # SVC1: declared for another system's record -> M0 against each
                own.add(c.lower())
                out.append(_cand("M0", pa, ("t", c, pa["table"]), pb, ("t", pb["number"], pb["table"]),
                                 f"{c} is the key {pa['system']} keeps for the same record in another system; compared "
                                 f"with {pb['system']}'s {noun(pb)} number", declared=True))
            bw = set(pb["words"])
            for c in pa["columns"]:
                if c.lower() in own or _system_column(c):
                    continue
                w = _rule_words(c, every_word)
                nb = _joined(pb["number"])
                contains = len(nb) >= 4 and nb in _joined(c) and _joined(c) != nb
                if (w & bw and (w & ID_WORDS or _own_masters.names_the_record(w, concept))) or contains:
                    out.append(_cand("M0", pa, ("t", c, pa["table"]), pb, ("t", pb["number"], pb["table"]),
                                     f"{c} names {pb['system']} and an identifier"))
                elif w & ID_WORDS and not w & CODE_WORDS and not (w & (every_word - bw)) and (
                        _text_type(pa["types"].get(c)) or _text_type(pb["types"].get(pb["number"]))
                        or pa["types"].get(c) == pb["types"].get(pb["number"])):
                    out.append(_cand("M2", pa, ("t", c, pa["table"]), pb, ("t", pb["number"], pb["table"]),
                                     f"{c} is key-shaped; compared with {pb['system']}'s {noun(pb)} number"))
            if i < j:
                every = _every_kind()                   # IDCHK1: with the switch on, one M1 candidate per identifier
                kinds: set = set()
                for al, c, tbl, kind in pa["identifiers"]:
                    other = next(((bl, x, tb) for bl, x, tb, k in pb["identifiers"] if k == kind), None)
                    if other and kind not in kinds:
                        why = _payment(kind, 1) or f"both are a {kind}"
                        out.append(_cand("M1", pa, (al, c, tbl), pb, other, why, identifier=kind))
                        kinds.add(kind)
                        if not every:
                            break
                if pa["name"] and pb["name"]:
                    out.append(_cand("M5", pa, pa["name"], pb, pb["name"], f"both are the {noun(pa)}'s name"))
                if pa["domain"] and pb["domain"]:
                    out.append(_cand("M6", pa, pa["domain"][0], pb, pb["domain"][0], "both are a web site or e-mail address"))
    seen, uniq = set(), []
    for x in sorted(out, key=lambda x: (ORDER.index(x["rule"]), names.index(x["from"]["schema"]), names.index(x["to"]["schema"]), x["id"])):
        if x["class"] == "key" and sd[x["to"]["schema"]].get("number_is_row_id") \
                and x["to"]["column"] == sd[x["to"]["schema"]]["number"]:
            continue                        # XSRC1: a system's own row id (HubSpot) is no number another system holds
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
    if norm == "GTIN":                      # XL1: a GTIN with its GS1 check digit (concept_masters.py)
        from .concept_masters import gtin_steps
        return gtin_steps(d)
    from . import id_checks
    if norm in id_checks.NORMS:             # IDCHK1: check digits (id_checks.py), only with KRUSGRAPH_ID_CHECKS on
        return id_checks.steps(norm, d)
    raise ValueError(norm)


def _at(side: dict, table: str, d: Dialect) -> str:
    """DRAFTSUM1: a system's table in a FROM, or its rows that count (not marked deleted, say) where the switch names some."""
    return ((side.get("live") or {}).get(table) or {}).get(d.name) or d.table("+", table)


def side_sql(side: dict, ref: dict, norm: str, d: Dialect = TSQL) -> str:
    """SELECT k0.., v FROM the master (and its parent), v the column normalised; one subquery layer per step."""
    q = d.quote
    keys = ", ".join(f"t.{q(k)} AS k{i}" for i, k in enumerate(side["key"]))
    frm = f"{_at(side, side['table'], d)} AS t"
    if side.get("parent") and ref["alias"] == "u":
        p = side["parent"]
        frm += f" LEFT JOIN {_at(side, p['table'], d)} AS u ON " + " AND ".join(f"u.{q(b)} = t.{q(a)}" for a, b in p["on"])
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
            f"FROM a{tag} JOIN b{tag} ON a{tag}.v = b{tag}.v WHERE a{tag}.v IS NOT NULL AND a{tag}.v <> ''"
            + (f" AND SUBSTRING(a{tag}.v, 1, 1) <> '#'" if c["norm"] in checked() else "") + ")")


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
            f"(SELECT {n}(*) FROM (SELECT DISTINCT {kb} FROM p WHERE nb > 1) AS x) AS b_multi"
            + (f", (SELECT {n}(*) FROM a WHERE SUBSTRING(v, 1, 1) = '#') AS a_bad, "
               f"(SELECT {n}(*) FROM b WHERE SUBSTRING(v, 1, 1) = '#') AS b_bad" if c["norm"] in checked() else ""))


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
    word = noun(c)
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
                        f"{c['from']['table']} row: on Accept they become one {word}")
        else:
            warn.append(f"{k['b_multi']} {c['to']['table']} {_pl('row', k['b_multi'])} {_v('shares', k['b_multi'])} an identifier with more "
                        f"than one {c['from']['table']} row: never joined")
    from .id_checks import WHAT
    for side, ref in (("a_bad", c["from"]), ("b_bad", c["to"])):        # XL1: a GTIN whose check digit is wrong
        if k.get(side):                                                 # IDCHK1: or another identifier's
            warn.append(f"{k[side]} {ref['table']} {_pl('value', k[side])} {_v('fails', k[side])} {WHAT[c['norm']]}: "
                        "a finding, never a match")
    return {**k, "share_ab": round(share_ab, 4), "share_ba": round(share_ba, 4), "share": round(share, 4),
            "joined": joined if offer == "accept" else 0, "would_join": joined, "only_a": k["a_rows"] - k["a_found"],
            "only_b": k["b_rows"] - k["b_found"], "offer": offer, "warnings": warn}


FIELDS = ("a_rows", "a_filled", "b_rows", "b_filled", "a_found", "b_found", "pairs", "one_to_one", "many_to_one",
          "one_to_many", "many_to_many", "a_multi", "b_multi")


def count(s: Schema, execute, d: Dialect = TSQL, limit: int = MAX_COUNTED, concept: str = "customer") -> dict:
    """{sides, candidates (each with counts and its offer, or not_counted with the reason), queries}. Never raises: a
    statement that fails leaves its candidate not counted, said. XL1: `concept` as in sides."""
    sd = sides(s, concept)
    from .peppol import own_company
    sd, left_out = own_company(s, sd, execute, d)        # E2E1: Peppol's own side of the invoices, only with KRUSGRAPH_PEPPOL
    cands = candidates(s, sd, concept)
    out, queries = [], 0
    for i, c in enumerate(cands):
        if i >= limit:
            out.append({**c, "not_counted": f"more than {limit} candidates: not counted in this check"})
            continue
        try:
            row = next(iter(execute(count_sql(c, sd, d))))
            queries += 1
        except Exception as e:
            out.append({**c, "not_counted": _why(e, s)})
            continue
        k = {f: _int(row.get(f)) for f in FIELDS + (("a_bad", "b_bad") if c["norm"] in checked() else ())}
        out.append({**c, "counts": judge(c, k)})
    out = _one_way(out)
    res = {"sides": {k: _public_side(v) for k, v in sd.items()}, "candidates": out, "queries": queries,
           "wording": WORDING, **({"concept": concept} if concept != "customer" else {}),
           **({"left_out": left_out} if left_out else {})}
    from . import reference as _ref
    return _ref.attach(res, s, execute, d) if _ref.on() else res     # REG1: a register as a reference (evidence only)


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
    return {k: v[k] for k in ("schema", "system", "system_name", "table", "key", "number", "parent", "facts", "lines")}


# ------------------------------------------------------------------------------------------------ the words
def _pl(noun: str, n: int) -> str:
    return noun if n == 1 else noun + "s"


def _v(verb: str, n: int) -> str:
    """'finds'/'find', 'is'/'are', 'shares'/'share' by n."""
    if n == 1:
        return verb
    return "are" if verb == "is" else verb[:-1]


def noun(r: dict | None, plural: bool = False) -> str:
    """XL1: what a side, a candidate or a result is about: 'customer' (always, unless it names another concept)."""
    w = str((r or {}).get("concept") or "customer")
    return w + "s" if plural else w


def _sys(r: dict) -> str:
    return r["schema"]


def system_name(r: dict) -> str:
    """MLC2: the system's name for a side or a ref ("Dynamics 365"), from the master it was recognised by
    (MASTERS); a ref written before MLC2 has only `system` ("Dynamics 365 (Dataverse)"), said without the bracket; a
    schema with no recognised master is said by its own name."""
    if r.get("system_name"):
        return str(r["system_name"])
    sysname = str(r.get("system") or "")
    if sysname and sysname != r.get("schema"):
        return sysname.split(" (", 1)[0]
    return str(r.get("schema") or "")


def names_of(matches: list[dict]) -> dict[str, str]:
    """{schema: system name} of every schema the matches name, in their order."""
    out: dict[str, str] = {}
    for m in matches or []:
        for r in (m.get("from") or {}, m.get("to") or {}):
            if r.get("schema") and r["schema"] not in out:
                out[r["schema"]] = system_name(r)
    return out


def and_list(words: list[str]) -> str:
    """'A', 'A and B', 'A, B and C'."""
    words = [w for w in words if w]
    return words[0] if len(words) == 1 else (", ".join(words[:-1]) + " and " + words[-1]) if words else ""


def line(c: dict) -> str:
    """The card's line, at most 25 words and at outcome level (no column name; the columns are in `evidence`):
    '34 of 35 Dynamics 365 customers found in Infor M3 (97 %). Accept is offered.'"""
    k = c["counts"]
    fr, to = c["from"], c["to"]
    pct = round(100 * k["share"])
    head = (f"{k['a_found']} of {k['a_filled']} {system_name(fr)} {noun(c, True)} found in {system_name(to)}"
            if c["rule"] in ("M0", "M2") or k["share_ab"] >= k["share_ba"] else       # E2E1: the side the share is of
            f"{k['b_found']} of {k['b_filled']} {system_name(to)} {noun(c, True)} found in {system_name(fr)}")
    tail = {"accept": "Accept is offered.", "finding": "A finding, not a link.", "review": "For your review."}[k["offer"]]
    how = ("by GTIN" if c.get("identifier") == "GTIN" else _payment(c.get("identifier"), 2)
           or OUTCOME[c["rule"]].replace("customer", noun(c)))   # XL1, IDCHK1, IDCHK2
    return f"{head} ({pct} %), {how}. {tail}"


OUTCOME = {"M0": "by a stored customer number", "M1": "by an official identifier", "M2": "by customer number",
           "M5": "by name", "M6": "by web domain"}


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
    out += (c.get("reference") or {}).get("lines", [])                 # REG1: what a loaded register says (evidence only)
    if k["offer"] == "accept":
        out.append(f"Accept joins {k['joined']} {_pl('pair', k['joined'])}; nothing is joined until you accept.")
    elif k["offer"] == "finding":
        out.append("Not offered: fewer than 95 % of the filled values are found. Shown so you can see it; never a link.")
    elif _payment(c.get("identifier"), 3):                               # IDCHK1 (K5), IDCHK2: a payment account
        out.append(_payment(c.get("identifier"), 3))
    else:
        out.append("Names and domains are not identifiers: two companies can share them. Look at them; they are never "
                   "joined by a rule.")
    return out


def card(c: dict) -> dict:
    """What the editor shows of one candidate (counts only, never a row value; REPAMT1: except `row_keys`, the lines that
    name by key the rows a register marks, which merge leaves out of the review file)."""
    rows = (c.get("reference") or {}).get("row_lines")
    base = {"id": c["id"], "rule": c["rule"], "rule_name": c["rule_name"], "class": c["class"], "norm": c["norm"],
            "from": dict(c["from"]), "to": dict(c["to"]), "why": c["why"],
            **({"identifier": c["identifier"]} if c.get("identifier") else {}),
            **({"concept": c["concept"]} if c.get("concept") else {})}
    if c.get("not_counted"):
        return {**base, "offer": "not_counted", "not_counted": c["not_counted"], "line": f"{c['rule']}: not counted."}
    return {**base, "offer": c["counts"]["offer"], "counts": {k: v for k, v in c["counts"].items() if k != "warnings"},
            "warnings": c["counts"]["warnings"], "line": line(c), "evidence": evidence(c), **({"row_keys": rows} if rows else {})}


def summary(result: dict) -> dict:
    """Per rule and offer, how many candidates; the Check's one line."""
    cs = [c for c in result["candidates"] if c.get("counts")]
    offers = {o: sum(1 for c in cs if c["counts"]["offer"] == o) for o in ("accept", "finding", "review")}
    systems = len(result["sides"])
    return {"systems": systems, "counted": len(cs), "not_counted": len(result["candidates"]) - len(cs), **offers,
            "line": (f"{systems} systems with {noun(result, True)}. {offers['accept']} {_pl('link', offers['accept'])} to accept, "
                     f"{offers['finding']} {_pl('finding', offers['finding'])}, {offers['review']} for review."
                     + "".join(" " + x for x in result.get("left_out") or []))}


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
        item = {"type": "match", **{k: v for k, v in c.items() if k != "row_keys"}, "review": "proposed", "reason": ""}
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


def accepted(matches: list[dict], concept: str = "customer") -> list[dict]:
    """The accepted matches of one concept (XL1: a match without `concept` is a customer match, as every match was)."""
    return [m for m in matches or [] if m.get("review") == "accepted" and m.get("offer") == "accept"
            and str(m.get("concept") or "customer") == concept]


def _of(acc: list[dict]) -> str:
    """XL1: the concept of accepted matches (one concept per call; 'customer' for a match without one)."""
    return str((acc[0] if acc else {}).get("concept") or "customer")


def _names(concept: str) -> tuple[str, str, str, str, str]:
    """XL1: (entity, crosswalk, dimension, key, name column) of a concept: Customer, xref_customer, dim_customer,
    customer_key, customer_name for the customer, as MLC2 named them."""
    return concept.capitalize(), f"xref_{concept}", f"dim_{concept}", f"{concept}_key", f"{concept}_name"


def shared_entity(matches: list[dict], order: list[str] | None = None, concept: str = "customer") -> dict | None:
    """The shared Customer, only once a link is accepted: which systems it spans (joined through accepted links). MLC2:
    `order` (the plan's schemas) puts the systems in the schema order, the order survivorship follows. XL1: `concept`
    gives the shared Product or Supplier the same way, from that concept's accepted matches only."""
    acc = accepted(matches, concept)
    if not acc:
        return None
    systems: list[str] = []
    for m in acc:
        for s in (m["from"]["schema"], m["to"]["schema"]):
            if s not in systems:
                systems.append(s)
    if order:
        rank = {x.lower(): i for i, x in enumerate(order)}
        seen = list(systems)
        systems.sort(key=lambda x: (rank.get(x.lower(), len(rank)), seen.index(x)))
    names = names_of(acc)
    ent, xref, dim, _k, _n = _names(concept)
    return {"entity": ent, "systems": systems, "names": {x: names.get(x, x) for x in systems},
            "links": [m["id"] for m in acc],
            "line": f"{ent} across {and_list([names.get(x, x) for x in systems])}: {len(acc)} accepted {_pl('link', len(acc))}.",
            "dimension": f"gold.{dim}", "crosswalk": f"gold.{xref}"}


# ------------------------------------------------------------------------------------------------ the conformed gold
def _keytext(alias: str, cols: list[str], d: Dialect) -> str:
    parts = [_text(f"{alias}.{d.quote(c)}" if alias else d.quote(c), d) for c in cols]
    return parts[0] if len(parts) == 1 else "CONCAT(" + ", '|', ".join(parts) + ")"


def _node(schema: str, keyexpr: str) -> str:
    return f"CONCAT({_lit(str(schema) + ':')}, {keyexpr})"


def _why(e: BaseException, s: Schema | None = None) -> str:
    """SEC2: a failed statement's error in propose.error_text's few words (no value, host name or token of the driver's)."""
    from .propose import error_text
    return error_text(e, s)


def _lit(text) -> str:
    """SEC2: a schema or table name as a string literal (Dialect.literal: a quote mark in the name never ends it)."""
    return DATABRICKS.literal(text)


def gold_sql(acc: list[dict], s: Schema, gold: str = "gold", d: Dialect = DATABRICKS,
             iterations: int = ITERATIONS, combined: dict | None = None) -> dict[str, str]:
    """{table: Spark SQL} of the conformed customer from the accepted links only: xref_customer, dim_customer and each
    system's order headers re-keyed (fact_<schema>_<table>). Raises ValueError with nothing accepted. M3KEY1:
    `combined` (gold_keys.carried) adds to each re-keyed table the combined key columns silver writes for its source
    table; None or {}: exactly as before."""
    from . import gold_keys as _gk
    if not acc:
        raise ValueError("no accepted link: nothing is combined")
    concept = _of(acc)
    _e, xr, dm, ck, cn = _names(concept)
    sd = sides(s, concept)
    order = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    q = d.quote
    g = lambda n: f"{q(gold)}.{q(n)}"
    nodes = []
    for x in order:
        side = sd[x]
        frm = f"{_at(side, side['table'], d)} AS t"
        nm = side["name"] or side.get("label")
        if side.get("parent") and nm and nm[0] == "u":
            p = side["parent"]
            frm += f" LEFT JOIN {_at(side, p['table'], d)} AS u ON " + " AND ".join(f"u.{q(b)} = t.{q(a)}" for a, b in p["on"])
        name = f"{nm[0]}.{q(nm[1])}" if nm else "NULL"
        nodes.append(f"SELECT {_node(x, _keytext('t', side['key'], d))} AS id, {_lit(x)} AS source_system, "
                     f"{_lit(side['table'])} AS source_table, {_keytext('t', side['key'], d)} AS source_key, "
                     f"{_text(name, d)} AS {cn} FROM {frm}")
    edges, ctes = [], []
    for i, m in enumerate(acc):
        a, b = sd[m["from"]["schema"]], sd[m["to"]["schema"]]
        ka = _keytext("", _key_cols("a", len(a["key"])), d)
        kb = _keytext("", _key_cols("b", len(b["key"])), d)
        ctes.append(_ctes(m, sd, d, tag=f"_{i}"))
        edges.append(f"SELECT {_node(a['schema'], ka)} AS x, {_node(b['schema'], kb)} AS y FROM p_{i} WHERE {joins(m)}")
    # FLAKE1: each step reads the step before exactly once. Engines that inline CTEs (Spark's InlineCTE for every
    # deterministic CTE, SQL Server always, SQLite unless materialized) copy a CTE body once per reference, so a step
    # that read l{i} twice made the plan 2^iterations copies deep. `s` is e plus a self-loop on every node, so
    # "keep my own label or take a neighbour's" is one join; the labels are the same as before.
    lab = ["s AS (SELECT x, y FROM e UNION SELECT id AS x, id AS y FROM n UNION SELECT x, x AS y FROM e)",
           "l0 AS (SELECT id, id AS lbl FROM n)"]
    for i in range(iterations + 1):
        lab.append(f"l{i + 1} AS (SELECT s.x AS id, MIN(m.lbl) AS lbl FROM s JOIN l{i} AS m ON m.id = s.y "
                   f"GROUP BY s.x)")
    k = iterations
    xref = (f"CREATE OR REPLACE TABLE {g(xr)} AS\n"
            f"WITH n AS ({' UNION ALL '.join(nodes)}),\n" + ",\n".join(ctes) + ",\n"
            f"e0 AS ({' UNION ALL '.join(edges)}),\n"
            f"e AS (SELECT x, y FROM e0 UNION SELECT y AS x, x AS y FROM e0),\n" + ",\n".join(lab) + "\n"
            f"SELECT DENSE_RANK() OVER (ORDER BY l.lbl) AS {ck}, n.source_system, n.source_table, n.source_key, "
            f"n.{cn}, CASE WHEN ex.x IS NULL THEN FALSE ELSE TRUE END AS linked, "
            f"CASE WHEN l.lbl = l2.lbl THEN TRUE ELSE FALSE END AS settled\n"
            f"FROM n JOIN l{k} AS l ON l.id = n.id JOIN l{k + 1} AS l2 ON l2.id = n.id "
            f"LEFT JOIN (SELECT DISTINCT x FROM e) AS ex ON ex.x = n.id")
    pick = " ".join(f"WHEN MAX(CASE WHEN source_system = {_lit(x)} THEN 1 ELSE 0 END) = 1 THEN {_lit(x)}" for x in order)
    name = " ".join(f"WHEN MAX(CASE WHEN source_system = {_lit(x)} THEN 1 ELSE 0 END) = 1 THEN "
                    f"MIN(CASE WHEN source_system = {_lit(x)} THEN {cn} END)" for x in order)
    per = ", ".join(f"SUM(CASE WHEN source_system = {_lit(x)} THEN 1 ELSE 0 END) AS {q(x + '_rows')}" for x in order)
    dim = (f"CREATE OR REPLACE TABLE {g(dm)} AS\n"
           f"SELECT {ck}, CASE {pick} END AS source_system, CASE {name} END AS {cn}, "
           f"{d.count}(DISTINCT source_system) AS systems, {per}\n"
           f"FROM {g(xr)} GROUP BY {ck}")
    out = {xr: xref, dm: dim}
    for name, f in facts_of(acc, s, sd).items():
        if f["kind"] == "header":
            fk = _keytext("f", f["cols"], d)
            one = (f"SELECT source_key, CASE WHEN {d.count}(DISTINCT customer_key) = 1 THEN MIN(customer_key) END AS customer_key "
                   f"FROM {g('xref_customer')} WHERE source_system = {_lit(f['schema'])} GROUP BY source_key")
            out[name] = (f"CREATE OR REPLACE TABLE {g(name)} AS\n"
                         f"SELECT x.customer_key, f.*{_gk.select(_gk.of(combined, f['table']), 'f', q)} "
                         f"FROM {_at(sd[f['schema']], f['table'], d)} AS f\n"
                         f"LEFT JOIN ({one}) AS x ON x.source_key = {fk}")
        else:
            hk = ", ".join(q(c) for c in f["header_cols"])
            one = (f"SELECT {hk}, CASE WHEN {d.count}(DISTINCT customer_key) = 1 THEN MIN(customer_key) END AS customer_key "
                   f"FROM {g(f['header_fact'])} GROUP BY {hk}")
            on = " AND ".join(f"h.{q(b)} = l.{q(a)}" for a, b in zip(f["cols"], f["header_cols"]))
            out[name] = (f"CREATE OR REPLACE TABLE {g(name)} AS\n"
                         f"SELECT h.customer_key, l.*{_gk.select(_gk.of(combined, f['table']), 'l', q)} "
                         f"FROM {_at(sd[f['schema']], f['table'], d)} AS l\n"
                         f"LEFT JOIN ({one}) AS h ON {on}")
    return out


def facts_of(acc: list[dict], s: Schema, sd: dict[str, dict] | None = None) -> dict[str, dict]:
    """MLC2: {gold table: what it re-keys} for the systems the accepted links join, in the schema order: each order
    header (`fact_<schema>_<header>`, kind header: its customer columns point at the master) and each order line
    (`fact_<schema>_<line>`, kind line: its columns point at a header, and it takes that header's customer_key)."""
    sd = sd if sd is not None else sides(s, _of(acc))
    joined = {x for m in acc for x in (m["from"]["schema"], m["to"]["schema"])}
    out: dict[str, dict] = {}
    for x, side in sd.items():
        if x not in joined:
            continue
        heads = {}
        for f in side["facts"]:
            name = f"fact_{x}_{f['table'].split('.', 1)[1].lower()}"
            heads[f["table"]] = name
            out[name] = {"kind": "header", "schema": x, "table": f["table"], "cols": list(f["cols"])}
            for ln in side.get("lines") or []:
                if ln["header"] == f["table"]:
                    out[f"fact_{x}_{ln['table'].split('.', 1)[1].lower()}"] = {
                        "kind": "line", "schema": x, "table": ln["table"], "cols": list(ln["cols"]), "header": ln["header"],
                        "header_cols": list(ln["header_cols"]), "header_fact": name}
    return out


SURVIVORSHIP = "first system in schema order"


def survivorship(acc: list[dict], s: Schema) -> dict:
    """MLC2: the rule that picks the shared customer's name and source_system, named, with the order it follows."""
    sd = sides(s, _of(acc))
    order = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    names = [sd[x]["system_name"] for x in order]
    return {"rule": SURVIVORSHIP, "order": order,
            "line": (f"Survivorship: {SURVIVORSHIP}. The name and source_system come from the first of "
                     f"{and_list(names)} that has a row for the {_of(acc)}.")}


def never_joined(acc: list[dict]) -> list[str]:
    """MLC2: per accepted link, the rows that match several rows and so are never joined, from the counts the person
    accepted ('1 Dynamics 365 customer matches more than one Infor M3 customer: never joined.')."""
    out = []
    for m in acc:
        k = m.get("counts") or {}
        a, b = system_name(m["from"]), system_name(m["to"])
        w = noun(m)
        if k.get("a_multi"):
            out.append(f"{k['a_multi']} {a} {_pl(w, k['a_multi'])} {'matches' if k['a_multi'] == 1 else 'match'} more than one "
                       f"{b} {w}: never joined.")
        if m.get("rule") == "M1" and k.get("b_multi"):
            out.append(f"{k['b_multi']} {b} {_pl(w, k['b_multi'])} {'matches' if k['b_multi'] == 1 else 'match'} more than one "
                       f"{a} {w}: never joined.")
    return out


def left_out(acc: list[dict], s: Schema, sd: dict[str, dict]) -> list[str]:
    """DRAFTSUM1: what the shared customer's tables do not hold, in words; [] with KRUSGRAPH_TRUE_TOTALS off."""
    joined = {x for m in acc for x in (m["from"]["schema"], m["to"]["schema"])}
    live = [sd[x]["live"] for x in sd if x in joined and sd[x].get("live")]
    out = [line for v in live for t in v.values() for line in t["said"]]
    return out + (["An order of a customer that is left out is kept, without a customer_key, so the total does not shrink."] if out else [])


def checks(acc: list[dict], s: Schema, gold: str = "gold", d: Dialect = DATABRICKS) -> list[list[str]]:
    """MLC2: [label, SQL that counts what breaks it] for the shared customer, run by the gold notebook after the build
    (any count above 0 fails the run) and by verify_build on what was built: no source row with two keys, no key that is
    two rows of the dimension, the keys settled, and no re-keyed order table with more rows than its source."""
    q = d.quote
    g = lambda n: f"{q(gold)}.{q(n)}"
    n = d.count
    c = _of(acc)
    _e, xr, dm, ck, _n = _names(c)
    out = [[f"a source {c} has more than one {ck}",
            f"SELECT {n}(*) AS broken FROM (SELECT source_system, source_key FROM {g(xr)} "
            f"GROUP BY source_system, source_key HAVING {n}(DISTINCT {ck}) > 1) AS z"],
           [f"a {ck} is more than one row of {dm}",
            f"SELECT {n}(*) - {n}(DISTINCT {ck}) AS broken FROM {g(dm)}"],
           [f"a {ck} did not settle", f"SELECT {n}(*) AS broken FROM {g(xr)} WHERE "
                                             + ("NOT settled" if d.name == "databricks" else "settled = 0")]]
    sd = sides(s, c)
    for name, f in facts_of(acc, s, sd).items():
        out.append([f"{name} has another number of rows than {f['table']}",
                    f"SELECT ABS((SELECT {n}(*) FROM {g(name)}) - (SELECT {n}(*) FROM {_at(sd[f['schema']], f['table'], d)}{' AS live' if f['table'] in (sd[f['schema']].get('live') or {}) else ''})) AS broken"])
    return out


def build_spec(acc: list[dict], s: Schema, gold: str = "gold", combined: dict | None = None) -> dict:
    """MLC2: what the gold notebook builds for the shared customer, as data: the statements in order (xref, dimension,
    each order header, then its lines), the checks that fail the run, and the source tables whose model and ontology
    tables the conformed ones replace (flat names, `d365_salesorder`). M3KEY1: `combined` (gold_keys.carried) puts the
    silver step's combined key columns into the re-keyed order tables, and the spec names those under "combined" (only
    when an order table has one); None: exactly as before."""
    from . import gold_keys as _gk
    from .multi_schema import flat
    sql = gold_sql(acc, s, gold, combined=combined)
    f = facts_of(acc, s)
    keyed = {flat(v["table"]): _gk.of(combined, v["table"]) for v in f.values() if _gk.of(combined, v["table"])}
    concept = _of(acc)
    sd = sides(s, concept)
    masters = [sd[x]["table"] for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    dm = _names(concept)[2]
    se = shared_entity(acc, list(sd), concept) or {}
    return {"statements": [[k, v] for k, v in sql.items()], "checks": checks(acc, s, gold), "gold_schema": gold,
            "tables": list(sql), "facts": {k: {kk: vv for kk, vv in v.items()} for k, v in f.items()},
            "replaces": {**{flat(v["table"]): k for k, v in f.items()}, **{flat(t): dm for t in masters}},
            "links": [m["id"] for m in acc], "systems": se.get("systems", []),
            "names": se.get("names", {}), "survivorship": survivorship(acc, s),
            "never_joined": never_joined(acc), **({"combined": keyed} if keyed else {}),
            **({"true_totals": x} if (x := left_out(acc, s, sd)) else {}),
            **({"concept": concept} if concept != "customer" else {})}


DIM_COLUMNS = (("customer_key", "bigint"), ("source_system", "nvarchar"), ("customer_name", "nvarchar"), ("systems", "bigint"))


def conformed_tables(acc: list[dict], s: Schema, combined: dict | None = None) -> dict[str, tuple[list[tuple[str, str]], list[str]]]:
    """MLC2: {gold table: ([(column, type)], key)} of the conformed tables a model or an ontology reads: dim_customer
    (key customer_key; one row count per system) and each re-keyed order table (customer_key, then its source columns).
    M3KEY1: with `combined` (build_spec's "combined"), then the combined key columns gold_sql adds to it (text)."""
    from . import gold_keys as _gk
    concept = _of(acc)
    _e, _x, dm, ck, cn = _names(concept)
    sd = sides(s, concept)
    order = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    cols = DIM_COLUMNS if concept == "customer" else ((ck, "bigint"), ("source_system", "nvarchar"), (cn, "nvarchar"),
                                                       ("systems", "bigint"))
    out = {dm: ([*cols, *((f"{x}_rows", "bigint") for x in order)], [ck])}
    for name, f in facts_of(acc, s, sd).items():
        t = s[f["table"]]
        out[name] = ([("customer_key", "bigint"), *((c.name, c.data_type) for c in t.columns if c.name.lower() != "customer_key"),
                      *_gk.typed(_gk.of(combined, f["table"])),
                      *((sd[f["schema"]].get("live") or {}).get(f["table"]) or {}).get("signed", [])], [])
    return out


def model_tables(acc: list[dict], s: Schema, gold: str = "gold") -> dict:
    """The model over the conformed gold, as names: dim_customer (key customer_key, with source_system) and each
    re-keyed order table (headers and lines) related to it only, never to another order table."""
    facts = [n for n in facts_of(acc, s)]
    _e, _x, dm, ck, cn = _names(_of(acc))
    return {"dimension": {"table": f"{gold}.{dm}", "key": ck,
                          "columns": [ck, "source_system", cn, "systems"]},
            "facts": [{"table": f"{gold}.{n}", "relationship": f"{n}.{ck} -> {dm}.{ck}"}
                      for n in facts],
            "fact_to_fact": []}


def ontology_entity(acc: list[dict], s: Schema, gold: str = "gold") -> dict:
    """The shared entity type for the ontology: Customer bound to gold.dim_customer, keyed on customer_key, with the
    systems and the accepted links it rests on, and each order table bound to its re-keyed gold table."""
    concept = _of(acc)
    se = shared_entity(acc, list(sides(s, concept)), concept) or {}
    ent, _x, dm, ck, cn = _names(concept)
    return {"name": ent, "binding": f"{gold}.{dm}", "key": ck,
            "properties": [ck, "source_system", cn, "systems"],
            "sources": se.get("systems", []), "names": se.get("names", {}), "links": se.get("links", []),
            "orders": [f"{gold}.{n}" for n, f in facts_of(acc, s).items() if f["kind"] == "header" and _is_order(f, s)]}


def _is_order(f: dict, s: Schema) -> bool:
    """XDP1: an order header, as MLC2 counts them (Salesforce's Opportunity included); with KRUSGRAPH_CROSS_PRODUCTS a
    re-keyed header can also be a case or an invoice. Without it every header is an order, as before."""
    from .cross_products import concept, on
    if not on():
        return True
    side = sides(s).get(f["schema"]) or {}
    return concept(f, side.get("system", "")) not in ("case", "invoice")


def dry_run(matches: list[dict], s: Schema, gold: str = "gold", combined: dict | None = None,
            concept: str = "customer") -> dict:
    """What the build's dry run says about the shared customer: nothing without an accepted link; with one, the gold it
    would build (names and SQL), the model's tables and the ontology's entity type, all from the accepted links only,
    the survivorship rule by name and the rows that match several rows and so are never joined. XL1: `concept` gives
    the shared product or supplier from that concept's matches only."""
    acc = accepted(matches, concept)
    if not acc:
        found = sum(1 for m in matches or [] if m.get("offer") == "accept" and str(m.get("concept") or "customer") == concept)
        return {"shared": None, "line": ("Each system is built apart: no link between them is accepted"
                                         + (f" ({found} can be accepted in Decide)." if found else "."))}
    se = shared_entity(acc, list(sides(s, concept)), concept)
    sql = gold_sql(acc, s, gold, combined=combined)                     # M3KEY1: as build_spec, with the same columns
    facts = facts_of(acc, s)
    heads = sum(1 for f in facts.values() if f["kind"] == "header" and _is_order(f, s))
    lines = sum(1 for f in facts.values() if f["kind"] == "line")
    other = len(facts) - heads - lines                                  # XDP1: cases and invoices, only with its switch
    names = [se["names"].get(x, x) for x in se["systems"]]
    return {"shared": se, "builds": [f"{gold}.{n}" for n in sql], "gold_sql": sql,
            "model": model_tables(acc, s, gold), "ontology": ontology_entity(acc, s, gold),
            "survivorship": survivorship(acc, s), "never_joined": never_joined(acc),
            **({"true_totals": x} if (x := left_out(acc, s, sides(s, concept))) else {}), "checks": [c[0] for c in checks(acc, s, gold)],
            "line": (f"1 shared Customer across {and_list(names)}, {len(acc)} accepted {_pl('link', len(acc))}; "
                     f"{heads} order {_pl('table', heads)} and {lines} line {_pl('table', lines)}"
                     + (f", and {other} case or invoice {_pl('table', other)}," if other else "") + " re-keyed to it."
                     if concept == "customer" else
                     f"1 shared {se['entity']} across {and_list(names)}, {len(acc)} accepted {_pl('link', len(acc))}; "
                     f"gold.xref_{concept} and gold.dim_{concept}, no fact re-keyed.")}


# ------------------------------------------------------------------------------------------------ MLC2: read back
def dotted(s: Schema) -> Schema:
    """A creating tool's plan names a combined plan's tables flat (`d365_account`, multi_schema.flatten); the matches
    name them `d365.account`. The same tables keyed as the matches name them; a dotted schema is returned as it is."""
    from .multi_schema import is_multi, unflat
    from .schema import Table
    if not is_multi(s.schema) or all("." in t.name for t in s):
        return s
    out = Schema(schema=s.schema)
    for t in s:
        part, name = unflat(s.schema, t.name)
        key = f"{part}.{name}" if part != s.schema else t.name
        out.tables[key] = Table(key, list(t.columns), list(t.keys), [], schema=t.schema)
    return out


def readback(acc: list[dict], s: Schema, execute, gold: str = "gold", d: Dialect = TSQL) -> dict:
    """MLC2, for verify_build: the built shared customer read back on the SQL endpoint (counts only, never a row value)
    and compared with the dry run: every table the dry run builds is there, each master's rows are in the crosswalk
    once, and every check of the notebook counts 0. {state: verified | differs | not_checked, differences, counts}."""
    concept = _of(acc)
    xr = _names(concept)[1]
    sd = sides(s, concept)
    q = d.quote
    g = lambda n: f"{q(gold)}.{q(n)}"
    diffs, counts = [], {}
    try:
        for name in gold_sql(acc, s, gold):
            row = next(iter(execute(f"SELECT {d.count}(*) AS n FROM {g(name)}")), {})
            counts[name] = int(row.get("n") or 0)
    except Exception as e:                                              # noqa: BLE001 - said, nothing else compared
        return {"state": "not_checked", "differences": [], "counts": counts,
                "why": f"the shared {concept}'s gold tables could not be read ({_why(e)}); run the pipeline once"}
    order = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    for x in order:
        want = int(next(iter(execute(f"SELECT {d.count}(*) AS n FROM {_at(sd[x], sd[x]['table'], d)}{' AS live' if sd[x]['table'] in (sd[x].get('live') or {}) else ''}")), {}).get("n") or 0)
        got = int(next(iter(execute(f"SELECT {d.count}(*) AS n FROM {g(xr)} WHERE source_system = {_lit(x)}")), {}).get("n") or 0)
        counts[f"{xr}.{x}"] = got
        if got != want:
            diffs.append(f"{xr} has {got} {sd[x]['system_name']} rows; {sd[x]['table']} has {want}")
    for label, sql in checks(acc, s, gold, d):
        n = int(next(iter(execute(sql)), {}).get("broken") or 0)
        if n:
            diffs.append(f"{label} ({n})")
    return {"state": "differs" if diffs else "verified", "differences": diffs, "counts": counts}
