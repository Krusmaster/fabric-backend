"""REPAMT1 (27 December 2026): the amounts on the report draft, behind KRUSGRAPH_REPORT_AMOUNTS (off by default: every
report is as before, byte for byte).

report.py draws counts and units; an amount only ever reached its table, and only next to a count or a quantity. So a model
of bank files or Salesforce, which has amounts and nothing else, gave an empty page. This module adds a page "Amounts" (the
only page when there is nothing for the first one), drawn on the model's own measures:

- **Grain.** A measure is drawn from the table its amount is on. A header's amount is summed on the header table; its copy
  "by <lines>" (TREATAS) and an amount with the same name on the lines are left out, each with the reason.
- **Currency.** A measure the model guards (`IF(HASONEVALUE(currency), ...)`) is split by that currency, in the table and
  with a slicer, and is blank over several. An amount with no currency column is drawn, and the page says so.
- **Sign.** Credits follow the model's measure (a SIGN column). A debit or credit indicator splits the table and there is no
  total card, unless a signed column of the same table is there: then that one is drawn.
- **What a total covers.** A type, kind, stage or status column (of the table or its document header) splits the table, and
  the page says that a card covers every one. A ledger sums to zero over its accounts, so it has no card. A balance is not
  added up.
- **Which amount.** Several amounts on one table (Net, TotalVAT, Total) are shown side by side, named by column. Which one is
  "the" amount is not said.

A dimension is shown by its name, or by its own key; never by an organisation number, a VAT number, a check result or
personal data (privacy.py). Names and expressions only: no row is read here."""
from __future__ import annotations

import os
import re

SWITCH = "KRUSGRAPH_REPORT_AMOUNTS"
_ON = {"1", "true", "yes", "on"}
PAGE = "Amounts"
MAX_CARDS, MAX_TABLES, MAX_VALUES, MAX_SPLITS, MAX_SLICERS = 4, 3, 5, 3, 3

_REF = r"('(?:[^']|'')+')\[((?:[^\]]|\]\])+)\]"
_GUARD = re.compile(rf"^IF\((HASONEVALUE\({_REF}\)(?: && HASONEVALUE\({_REF}\))*), (.*)\)$", re.S)
_ONE = re.compile(rf"HASONEVALUE\({_REF}\)")
_SUM = re.compile(rf"^SUM\({_REF}\)$")
_SIGNED = re.compile(rf"^SUMX\(('(?:[^']|'')+'), {_REF} \* (?:{_REF}|IF\({_REF} = (?:\"[^\"]*\"|TRUE\(\)), -?\d+, -?\d+\))\)$")
_PRODUCT = re.compile(rf"^SUMX\(('(?:[^']|'')+'), {_REF} \* RELATED\({_REF}\)\)$")
_ONCE = re.compile(rf"^SUMX\(VALUES\({_REF}\), CALCULATE\(MAX\({_REF}\)\)\)$")

# GOLDSUM1 (gold_totals.measures): a deleted row at weight 0, SAP's sign by document category
_AT = rf"(?:{_REF}|RELATED\({_REF}\))"
_GONE = rf"IF\((?:{_AT} = (?:TRUE\(\)|1)|UPPER\(TRIM\({_AT}\)\) IN \{{[^}}]*\}}), 0, 1\)"
_BY_CODE = rf"SWITCH\({_AT}(?:, \"[^\"]*\", -?\d+)+, 1\)"
_WEIGHTED = re.compile(rf"^SUMX\(('(?:[^']|'')+'), {_REF}(?P<price> \* RELATED\({_REF}\))?(?P<w>(?: \* (?:{_GONE}|{_BY_CODE}))+)\)$")
_GONE_REF = re.compile(rf"IF\((?:UPPER\(TRIM\()?(?:RELATED\()?{_REF}")

_SAP_AMOUNTS = {"netwr", "mwsbk", "mwsbp", "wrbtr", "dmbtr", "hsl", "ksl", "osl", "tsl", "wsl", "wavwr", "kzwi1", "brtwr", "rmwwr"}
_TYPE_WORDS = {"type", "kind", "stage", "status", "typ", "art", "statustext", "stagename"}
_SAP_TYPES = {"auart", "fkart", "vbtyp", "bsart", "bstyp", "bewtp", "vgabe", "blart", "koart", "rldnr"}
_NO_TOTAL = {"bewtp", "vgabe"}                       # goods receipts and invoices of one order: two sides of one amount
_FLAGS = {"cancelled", "canceled", "voided", "reversed", "storno", "makulerad", "annulerad", "deleted"}
_SIGNS = {"shkzg", "drcrk", "cdtdbtind", "debitcredit", "debetkredit", "creditdebit"}
_TAX = {"vat", "tax", "moms", "mwsbk", "mwsbp", "gst"}
_ACCOUNTS = {"hkont", "racct", "saknr"}
_LABELS = ("name", "title", "label", "description", "category", "namn", "maktx", "name1", "txt50", "txt20", "benamning")
_NEVER = ("check", "vat", "tax", "scheme", "currency", "waers", "code", "iban", "giro", "email", "mail", "url", "website", "gtin", "ean", "lei")


def on(environ=None) -> bool:
    """KRUSGRAPH_REPORT_AMOUNTS: the report draft has a page with the amounts. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def _t(quoted: str) -> str:
    return quoted[1:-1].replace("''", "'")


def _c(name: str) -> str:
    return name.replace("]]", "]")


def _joined(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def _words(name: str) -> list[str]:
    from .amounts import _words as w
    return w(name)


def parse(expression: str) -> dict | None:
    """What a measure adds up: {form: sum | signed | product | once, table, column, guards: [(table, column)]}; None for any
    other expression (a count, TREATAS, a measure someone wrote)."""
    e, guards = (expression or "").strip(), []
    g = _GUARD.match(e)
    if g:
        guards, e = [(_t(a), _c(b)) for a, b in _ONE.findall(g.group(1))], g.groups()[-1].strip()
    if m := _SUM.match(e):
        return {"form": "sum", "table": _t(m.group(1)), "column": _c(m.group(2)), "guards": guards}
    from . import gold_totals
    if gold_totals.on() and (m := _WEIGHTED.match(e)):
        return {"form": "product" if m.group("price") else "signed" if "SWITCH(" in m.group("w") else "sum", "table": _t(m.group(2)), "column": _c(m.group(3)),
                "guards": guards, "leaves_out": [(_t(a), _c(b)) for a, b in _GONE_REF.findall(m.group("w"))]}
    if m := _SIGNED.match(e):
        return {"form": "signed", "table": _t(m.group(2)), "column": _c(m.group(3)), "guards": guards}
    if m := _PRODUCT.match(e):
        return {"form": "product", "table": _t(m.group(2)), "column": _c(m.group(3)), "guards": guards}
    if m := _ONCE.match(e):
        return {"form": "once", "table": _t(m.group(3)), "column": _c(m.group(4)), "guards": guards}
    return None


def _is_amount(column: str, data_type: str) -> bool:
    from . import amounts as A, level_measures as L
    if data_type not in ("decimal", "double", "int64") or A.is_quantity_like(column, "decimal") or A.is_hours(column, "decimal") \
            or L._not_additive(column, "decimal") or A.is_unit_price(column, "decimal"):
        return False
    return A.looks_like_amount(column, "decimal") or column.lower() in _SAP_AMOUNTS


def _cols(model: dict, table: str) -> dict:
    return model["tables"].get(table, {}).get("columns", {})


def _ups(model: dict, table: str) -> list[dict]:
    from .report import _up
    return _up(model).get(table, [])


def _is_account_table(model: dict, table: str) -> bool:
    words = {w for x in _words(table) for w in x.split("_")}
    return bool(words & {"account", "accounts", "konto", "konton", "kontoplan", "ska1", "skat"}) and not words & {"bank", "customer", "crm"} \
        and bool(words - {"account", "accounts"})


def _ledger_column(model: dict, table: str) -> str | None:
    """The account a ledger's row is on: its own column, or the link to a chart of accounts."""
    cols = {_joined(c): c for c in _cols(model, table)}
    for j in ("glaccountno", "accountno", "kontonr", "kontonummer", *_ACCOUNTS):
        if j in cols and not any("bank" in w for w in _words(table)):
            return cols[j]
    return next((r["from_column"] for r in _ups(model, table) if _is_account_table(model, r["to_table"])), None)


def _is_balance(table: str, column: str) -> bool:
    words = [w for w in _words(table)] + [w for w in _words(column)]
    return any(w in ("balance", "balances", "saldo", "saldon") for w in words)


def _personal(model: dict) -> set[tuple[str, str]]:
    """The model's personal data columns: by name, and the ones a pack names (SIE's COMPANY_ID and TEXT, the bank files' free
    texts), read from the model's tables as validate_plan reads the source's."""
    from .privacy import personal_columns
    from .schema import Column, Schema, Table
    s = Schema(schema="")
    for t, x in model["tables"].items():
        s.tables[t] = Table(t, [Column(c, y.get("data_type") or "string") for c, y in x["columns"].items()], schema="")
    return set(personal_columns(s))


def _split_columns(model: dict, table: str, spec_guards: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """[(table, column, why)] that keep an amount's rows apart: currency and guard | flag | type | sign."""
    from . import amounts as A
    from .row_checks import DELETED                              # E2E2: one list of the names of a deletion mark (IsDelete, IstGeloescht)
    private = _personal(model)
    out = [(t, c, "currency" if A.is_currency_column(c) else "guard") for t, c in spec_guards]
    from . import gold_totals                                    # GOLDSUM1: a guard on the reference to a currency table shows its code
    if gold_totals.on():
        out = [(t, c, "currency") if k == "guard" and gold_totals.carried_currency(c) else gold_totals.shown_currency(model, t, c) or (t, c, k) if k == "guard" else (t, c, k) for t, c, k in out]
    have = {(t, c) for t, c, _ in out}
    headers = [r["to_table"] for r in _ups(model, table)
               if set(_words(r["to_table"])) & {"header", "document", "order", "orders", "invoice", "invoices", "statement", "voucher"}
               or r["to_table"].lower().split("_")[-1] in ("vbak", "vbrk", "ekko", "bkpf", "likp")]
    for t in dict.fromkeys([table, *headers]):
        for c, col in _cols(model, t).items():
            j, w = _joined(c), _words(c)
            if (t, c) in have or (t, c) in private or not w:
                continue
            kind = ("flag" if set(w) & _FLAGS or j in DELETED else
                    "sign" if j in _SIGNS else
                    "type" if (w[-1] in _TYPE_WORDS or j in _SAP_TYPES or j == "stagename" or w[-2:] == ["stage", "name"])
                    and col.get("data_type") in ("string", "boolean", "int64") else None)
            if kind and any(c.lower() == b.lower() and k == kind for _a, b, k in out):
                continue                                             # the header's DOCUMENT_TYPE is the line's
            if kind and not any(x in j for x in ("companytype", "accounttype", "formattype", "recordtype")):
                out.append((t, c, kind))
                have.add((t, c))
    return out


def _dim_label(model: dict, table: str) -> tuple[str, bool] | None:
    """(column, is_a_name): what a dimension is shown by: a name, else its own key (a customer number). Never a public
    identifier, a check, a code of another kind or personal data; None when nothing is left."""
    from .cross_match import identifier_of
    cols, private = _cols(model, table), _personal(model)
    fine = [c for c, x in cols.items() if x.get("data_type") == "string" and (table, c) not in private
            and not identifier_of(c) and not any(n in _joined(c) for n in _NEVER)]
    for want in _LABELS:
        hit = next((c for c in fine if _joined(c) == want), None)
        if hit:
            return hit, True
    named = [c for c in fine if _words(c) and _words(c)[-1] in ("name", "description", "title", "namn")]
    if named:
        return named[0], True
    keys = [c for c, x in cols.items() if x.get("is_key")] or [r["to_column"] for r in model["relationships"] if r.get("to_table") == table]
    for k in dict.fromkeys(keys):
        if k.lower().endswith("_key"):                               # a combined key: its last part that is a column here
            parts = [c for c in cols if k.lower()[:-4].endswith("_" + c.lower())]
            k = max(parts, key=len) if parts else None
        if k and k.lower().endswith("id"):                           # a system's own id: its number says more, when it has one
            k = next((c for c in fine if _joined(c) in ("number", "no", "nr") or _joined(c).endswith("number")), k)
        if k and k in cols and (table, k) not in private and not identifier_of(k) and not any(n in _joined(k) for n in ("orgn", "vat", "iban", "giro", "scheme", "endpoint")):
            return k, False
    return None


def candidates(model: dict) -> tuple[dict[str, list[dict]], list[dict]]:
    """({table: [amount]}, left_out): the model's amount measures by table, in the model's order, and the ones that are not
    drawn with the reason."""
    out: dict[str, list[dict]] = {}
    left: list[dict] = []
    pointed, above = set(), {}                                       # an inactive relationship tells the level just as well
    for r in model.get("relationships", []):
        pointed.add(r["to_table"])
        above.setdefault(r["from_table"], []).append(r["to_table"])
    specs = [(t, n, parse(x.get("expression") or "")) for t, tt in model["tables"].items() for n, x in tt["measures"].items()]
    once = {(s["table"], s["column"]) for _t0, _n, s in specs if s and s["form"] == "once"}
    amount_of = {(s["table"], s["column"].lower()) for _t0, _n, s in specs if s and _is_amount(s["column"], _cols(model, s["table"]).get(s["column"], {}).get("data_type", ""))}
    for t, n, s in specs:
        if s is None:
            if "TREATAS(" in (model["tables"][t]["measures"][n].get("expression") or ""):
                left.append({"measure": f"{t}[{n}]", "why": "the same amount for a filter on the lines; the page draws it from the header table"})
            continue
        col = _cols(model, s["table"]).get(s["column"], {})
        m = {"table": t, "measure": n, "kind": "amount", "expression": model["tables"][t]["measures"][n].get("expression"), **{"spec": s}}
        if s["form"] == "product":
            m["words"] = n
        elif not _is_amount(s["column"], col.get("data_type", "")):
            continue
        else:
            m["words"] = s["column"]
        if _is_balance(s["table"], s["column"]):
            left.append({"measure": f"{t}[{n}]", "why": f"{s['table']}.{s['column']} is a balance: balances of several dates or kinds are not added up"})
            continue
        if s["form"] == "sum" and (s["table"], s["column"]) in once:
            continue
        if s["form"] == "sum" and (col.get("summarize_by") or "").lower() == "none" and s["table"] not in pointed:
            left.append({"measure": f"{t}[{n}]", "why": f"the model does not sum {s['table']}.{s['column']} (summarizeBy: none) and no table points at {s['table']}: "
                                                        "it can be another table's amount, repeated"})
            continue
        same = [x for x in dict.fromkeys(above.get(s["table"], [])) if x != s["table"] and (x, s["column"].lower()) in amount_of]
        if same:
            left.append({"measure": f"{t}[{n}]", "why": f"{s['table']} points at {' and '.join(same)}, which {'has' if len(same) == 1 else 'have'} {s['column']} too: "
                                                        "on these rows it can be the same amount again, so it is drawn from there"})
            continue
        out.setdefault(s["table"], []).append(m)
    for t, ms in out.items():                                        # a signed column of the same table wins over the unsigned
        signed = {_joined(m["spec"]["column"])[6:] for m in ms if _joined(m["spec"]["column"]).startswith("signed")}
        gone = [m for m in ms if _joined(m["spec"]["column"]) in signed]
        for m in gone:
            left.append({"measure": f"{t}[{m['measure']}]", "why": f"{t}.{m['spec']['column']} has no sign; the signed column of the same table is drawn"})
        out[t] = [m for m in ms if m not in gone]
    return {t: ms for t, ms in out.items() if ms}, left


def plan(model: dict) -> dict:
    """What the page draws, per table: {table: {measures, splits, dims, ledger, total (a card is right), date}}, best first;
    with `left_out` and `notes`."""
    from .report import _date_table, _is_log, _reach
    found, left = candidates(model)
    date, notes, facts = _date_table(model), [], {}
    for t, ms in found.items():
        splits: list[tuple[str, str, str]] = []
        for m in ms:
            splits += [x for x in _split_columns(model, t, m["spec"]["guards"]) if x[:2] not in {y[:2] for y in splits}]
        gone = {x for m in ms for x in m["spec"].get("leaves_out", [])}          # GOLDSUM1: not in the sum, so no split by it
        splits = [x for x in splits if x[:2] not in gone]
        signed = any(m["spec"]["form"] == "signed" or _joined(m["spec"]["column"]).startswith("signed") for m in ms)
        if signed:
            splits = [x for x in splits if x[2] != "sign"]
        ledger = _ledger_column(model, t)
        reach = _reach(model, t)
        dims = []
        for d, far in reach.items():
            if d in found or (date and d == date[0]) or any(x[0] == d for x in splits):
                continue
            lab = _dim_label(model, d)
            if lab:
                inbound = sum(1 for r in model["relationships"] if r.get("active", True) and r.get("to_table") == d)
                dims.append((not lab[1], far, -inbound, d, lab[0]))
        dims = [(d, lab) for *_x, d, lab in sorted(dims)]
        apart = [x for x in splits if x[2] in ("guard", "sign") or _joined(x[1]) in _NO_TOTAL]
        facts[t] = {"table": t, "measures": ms, "splits": splits, "dims": dims, "ledger": ledger, "total": not ledger and not apart,
                    "date": bool(date and date[0] in reach), "apart": apart}
    in_ = lambda t: sum(1 for o in found if o != t and t in _reach(model, o))
    order = sorted(facts, key=lambda t: (_is_log(t), not facts[t]["total"], -in_(t), not facts[t]["dims"], not facts[t]["date"], list(found).index(t)))
    return {"facts": [facts[t] for t in order], "left_out": left, "notes": notes, "date": date}


def _plain(model: dict, t: str) -> str:
    from .report import plain_table
    return plain_table(model, t)


def _by(model: dict, t: str) -> str:
    from .report import _dim_title
    return _dim_title(model, t, True).lower()


def title_of(model: dict, m: dict) -> str:
    """"Invoices, Net": the table in plain words and the amount's own column; a measure of quantity x price by its name."""
    return m["words"] if m["spec"]["form"] == "product" else f"{_plain(model, m['table'])}, {m['words']}"


def _slicer_title(table: str, column: str) -> str:
    """"Invoices, Currency", the table's name cut when both do not fit the slicer."""
    from .report import CHAR_EM, PAD_PX, SLICER_TITLE_PT, SLICER_W, px
    room = int((SLICER_W - 2 * PAD_PX) / (px(SLICER_TITLE_PT) * CHAR_EM) - 0.01)
    text = f"{table}, {column}"
    left = room - len(column) - 3
    return text if len(text) <= room else f"{table[:left]}…, {column}" if left >= 4 else column[:room]


def _is_tax(m: dict) -> bool:
    w = _words(m["words"])
    j = _joined(m["words"])
    return not any(x in j for x in ("exclusive", "inclusive", "excl", "incl")) and (bool(set(w) & _TAX) or any(j.endswith(x) or j.startswith(x) for x in ("vat", "moms", "taxamount")))


def page(model: dict) -> dict:
    """{visuals, left_out, notes}: the visuals of the page "Amounts" as report.py's plain dicts; no visuals when the model
    has no amount that can be drawn."""
    p = plan(model)
    facts, notes, out = p["facts"], [], []
    if not facts:
        return {"visuals": [], "left_out": p["left_out"], "notes": []}
    field = lambda m: f"{m['table']}[{m['measure']}]"
    totals = [f for f in facts if f["total"]]
    queues = [[m for m in f["measures"] if not _is_tax(m)] or f["measures"] for f in totals]
    cards: list[dict] = []
    while any(queues) and len(cards) < MAX_CARDS:                    # one per table, then the next amount of each
        for q in queues:
            if q and len(cards) < MAX_CARDS:
                cards.append(q.pop(0))
    order = {f["table"]: i for i, f in enumerate(totals)}
    from .report import CARD_TITLE_PT, GAP, MARGIN, PAD_PX, PAGE_W, text_px
    wide = (PAGE_W - 2 * MARGIN - GAP * (len(cards) - 1)) / max(len(cards), 1) - 2 * PAD_PX
    for m in sorted(cards, key=lambda m: order[m["table"]]):
        title = title_of(model, m)                                   # too long for its card: the column (the caption names the measure)
        out.append({"type": "card", "title": title if text_px(title, CARD_TITLE_PT) <= wide else m["words"], "measure": m, "fields": [field(m)]})
    first = lambda f: next((m for m in f["measures"] if not _is_tax(m)), f["measures"][0])
    dated = next((f for f in totals if f["date"]), None)
    if dated:
        m, d = first(dated), p["date"]
        out.append({"type": "clusteredColumnChart", "title": f"{title_of(model, m)}, by month", "measure": m, "category": d, "sort": "category",
                    "labels": True, "fields": [f"{d[0]}[{d[1]}]", field(m)]})
    elif totals:
        notes.append("No amount by month: " + ("no amount's table has an active relationship to the date table." if p["date"] else
                                               "the model has no date table. A date stored as text gives none."))
    barred = next((f for f in totals if f["dims"]), None)
    if barred:
        m, (d, lab) = first(barred), barred["dims"][0]
        out.append({"type": "clusteredBarChart", "title": f"{title_of(model, m)}, by {_by(model, d)}", "measure": m, "category": (d, lab),
                    "sort": "measure", "labels": True, "fields": [f"{d}[{lab}]", field(m)]})
    for f in facts[:MAX_TABLES]:
        cats = [(t, c) for t, c, _k in sorted(f["splits"], key=lambda x: ("guard", "sign", "currency", "flag", "type").index(x[2]))][:MAX_SPLITS]
        if f["ledger"]:
            up = next((r["to_table"] for r in _ups(model, f["table"]) if r["from_column"] == f["ledger"] or _is_account_table(model, r["to_table"])), None)
            # the names of a chart of accounts: "account" makes privacy.py read them as people's
            name = next((c for c in _cols(model, up) if _joined(c) in _LABELS), None) if up and _is_account_table(model, up) else None
            cats = [(f["table"], f["ledger"])] + ([(up, name)] if name else []) + [x for x in cats if x[1] != f["ledger"]][:1]
        elif not cats:
            drawn = [v["category"] for v in out if v["type"] == "clusteredBarChart" and v["measure"] in f["measures"]]
            cats = [next((x for x in f["dims"] if x not in drawn), f["dims"][0])] if f["dims"] else []
        ms = f["measures"][:MAX_VALUES]
        if not cats:
            continue
        what = ", ".join(m["words"] for m in ms) if len(ms) <= 3 else f"{len(ms)} amounts"
        out.append({"type": "tableEx", "title": f"{_plain(model, f['table'])}: {what}", "measure": ms[0], "measures": ms, "categories": cats,
                    "category": cats[0], "fields": [f"{t}[{c}]" for t, c in cats] + [field(m) for m in ms]})
        if len(f["measures"]) > MAX_VALUES:
            notes.append(f"{f['table']}: {len(f['measures']) - MAX_VALUES} more amounts are in the model and not on the page.")
    slicers = []
    for f in facts:                                                  # the currencies first, then what else a sum needs one of
        slicers += [x for x in f["splits"] if x[2] in ("currency", "guard") and x not in slicers]
    for t, c, k in sorted(slicers, key=lambda x: x[2] != "currency")[:MAX_SLICERS]:
        out.append({"type": "slicer", "title": c if len(slicers) == 1 else _slicer_title(_plain(model, t), c), "category": (t, c), "fields": [f"{t}[{c}]"]})
    shown = facts[:MAX_TABLES]
    several = sorted({f"{t}.{c}" for f in facts for t, c, k in f["splits"] if k == "currency"})
    if several:
        header = any(k == "currency" and t != f["table"] for f in facts for t, _c0, k in f["splits"])
        notes.append(f"One currency at a time: an amount is blank where the rows are in several ({', '.join(several)})"
                     + (", or where a line's header is missing and its currency is not known." if header else "."))
    bare = [f["table"] for f in facts if not any(k == "currency" for *_x, k in f["splits"])]
    if bare:
        notes.append(f"No currency column was found for {', '.join(bare)}: the amounts are added as stored.")
    for f in facts:
        kinds = [f"{t}.{c}" for t, c, k in f["splits"] if k in ("type", "flag")]
        if f["total"] and kinds:
            notes.append(f"{_plain(model, f['table'])}: the total covers every {' and '.join(kinds)}.")
        if f["ledger"]:
            notes.append(f"{_plain(model, f['table'])}: a ledger sums to zero, so it is shown per account with no total card.")
        elif f["apart"]:
            notes.append(f"{_plain(model, f['table'])}: no total card, because rows with different {' and '.join(t + '.' + c for t, c, _k in f['apart'])} are not added.")
        if len([m for m in f["measures"] if not _is_tax(m)]) > 1:
            notes.append(f"{_plain(model, f['table'])}: {', '.join(m['words'] for m in f['measures'])} are different amounts of the same rows; which one a report should use is yours to say.")
    if len(facts) > len(shown):
        notes.append(f"Amounts of {', '.join(f['table'] for f in facts[MAX_TABLES:])} have no table on this page.")
    return {"visuals": out, "left_out": p["left_out"], "notes": notes}


# ------------------------------------------------------------------------------------------------ the page's parts
NOTE_H = 64


def positions(vs: list[dict]) -> list[dict]:
    """The page's grid: title and slicers, cards, charts side by side, tables side by side, the footnote."""
    from .report import CARD_H, GAP, MARGIN, PAGE_H, PAGE_W, SLICER_W, TITLE_H
    groups = {"head": [v for v in vs if v["type"] in ("title", "slicer")], "cards": [v for v in vs if v["type"] == "card"],
              "charts": [v for v in vs if v["type"] in ("clusteredColumnChart", "clusteredBarChart")],
              "tables": [v for v in vs if v["type"] == "tableEx"], "foot": [v for v in vs if v["type"] == "footnote"]}
    rows = [g for g in groups if groups[g]]
    fixed = {"head": TITLE_H, "cards": CARD_H, "foot": NOTE_H}
    flex = [g for g in rows if g not in fixed]
    free = PAGE_H - 2 * MARGIN - GAP * (len(rows) - 1) - sum(fixed.get(g, 0) for g in rows)
    at, y = {}, float(MARGIN)
    inner = PAGE_W - 2 * MARGIN
    for g in rows:
        h = fixed.get(g) or free / len(flex)
        items = groups[g]
        if g == "head":
            n = len(items) - 1
            for i, v in enumerate(x for x in items if x["type"] == "slicer"):
                at[id(v)] = (PAGE_W - MARGIN - (n - i) * SLICER_W - (n - i - 1) * GAP, y, SLICER_W, h)
            at[id(items[0])] = (MARGIN, y, inner - n * (SLICER_W + GAP), h)
        else:
            w = (inner - GAP * (len(items) - 1)) / len(items)
            for i, v in enumerate(items):
                at[id(v)] = (MARGIN + i * (w + GAP), y, w, h)
        y += h + GAP
    return [{**{k: round(x, 2) for k, x in zip(("x", "y", "width", "height"), at[id(v)])}, "z": 1000 * n, "tabOrder": 1000 * n}
            for n, v in enumerate(vs, 1)]


def table_json(v: dict, name: str, pos: dict) -> dict:
    """The table with its split columns and every amount of the rows side by side (report._visual_json draws one of each)."""
    from .report import SCHEMA, TABLE_PAD_PX, _field, _lit, _projection
    cats = [_projection("Column", t, c) for t, c in v["categories"]]
    values = [_projection("Measure", m["table"], m["measure"]) for m in v["measures"]]
    width = _lit(round((pos["width"] - 40) / (len(cats) + len(values)), 2))
    first = v["measures"][0]
    return {"$schema": SCHEMA["visual"], "name": name, "position": pos, "visual": {
        "visualType": "tableEx",
        "query": {"queryState": {"Values": {"projections": cats + values}},
                  "sortDefinition": {"sort": [{"field": _field("Measure", first["table"], first["measure"]), "direction": "Descending"}]}},
        "objects": {"columnWidth": [{"properties": {"value": width}, "selector": {"metadata": x["queryRef"]}} for x in cats + values],
                    "total": [{"properties": {"totals": _lit(True)}}]},
        "visualContainerObjects": {"title": [{"properties": {"show": _lit(True), "text": _lit(v["title"])}}],
                                   "padding": [{"properties": {"top": _lit(float(TABLE_PAD_PX // 2)), "bottom": _lit(float(TABLE_PAD_PX)),
                                                               "left": _lit(5.0), "right": _lit(5.0)}}]},
        "drillFilterOtherVisuals": True}}


def add_page(drawn: dict, model: dict, model_id: str, label: str, created: str) -> dict:
    """report.definition_parts' answer with the page "Amounts" added; it is the only page when the first has no visual. Without
    an amount to draw the pages stay as they are, and `amounts` says so."""
    import json
    from . import report as R
    got = page(model)
    if not got["visuals"]:
        return {**drawn, "amounts": {"drawn": 0, "left_out": got["left_out"], "notes": ["The model has no amount measure that can be drawn."]}}
    name = R._name(model_id, "page", PAGE)
    slicers = sum(1 for v in got["visuals"] if v["type"] == "slicer")
    room = (R.PAGE_W - 2 * R.MARGIN - slicers * (R.SLICER_W + R.GAP) - 2 * R.PAD_PX) / (R.px(18) * R.CHAR_EM)
    title = f"{PAGE} · {label}"
    title = title if len(title) <= room else title[:max(int(room) - 1, len(PAGE))] + "…"
    foot = " ".join([f"{created}. Created by Krusgraph from the checked plan.", *got["notes"]])
    foot = foot if len(foot) <= 480 else foot[:foot.rindex(". ", 0, 430) + 1] + " More in the answer that created this report."
    vs = [{"type": "title", "title": title, "text": title, "fields": ["title"]}, *got["visuals"],
          {"type": "footnote", "title": "Footnote", "text": foot, "fields": ["footnote"]}]
    parts, listed = dict(drawn["parts"]), []
    base = f"definition/pages/{name}"
    parts[f"{base}/page.json"] = json.dumps({"$schema": R.SCHEMA["page"], "name": name, "displayName": PAGE, "displayOption": "FitToPage",
                                             "height": R.PAGE_H, "width": R.PAGE_W}, indent=2)
    pages = json.loads(parts["definition/pages/pages.json"])
    if drawn["visuals"]:
        pages["pageOrder"].append(name)
    else:                                                            # nothing on the first page: this one is the report
        parts = {k: v for k, v in parts.items() if not k.startswith(f"definition/pages/{pages['pageOrder'][0]}/")}
        pages |= {"pageOrder": [name], "activePageName": name}
    parts["definition/pages/pages.json"] = json.dumps(pages, indent=2)
    for v, pos in zip(vs, positions(vs)):
        vn = R._name(model_id, name, v["type"], *v["fields"])
        body = table_json(v, vn, pos) if v["type"] == "tableEx" else R._visual_json(v, vn, pos, model)
        parts[f"{base}/visuals/{vn}/visual.json"] = json.dumps(body, indent=2)
        listed.append({"type": v["type"] if v["type"] not in ("title", "footnote") else "textbox", "title": v.get("text") or v["title"],
                       "fields": v["fields"] if v["type"] not in ("title", "footnote") else [], "name": vn, "page": PAGE,
                       "position": {k: pos[k] for k in ("x", "y", "width", "height")},
                       **({"format": R._format_of(model, v["measure"])} if "measure" in v else {})})
    return {**drawn, "parts": parts, "visuals": drawn["visuals"] + listed, "pages": len(pages["pageOrder"]),
            "amounts": {"drawn": len(got["visuals"]), "left_out": got["left_out"], "notes": got["notes"]}}
