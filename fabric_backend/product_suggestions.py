"""DPROD1 (28 December 2026): a suggestion per data product that says what can be built, what is missing and what to do
next, behind the operator switch KRUSGRAPH_PRODUCT_SUGGESTIONS (off by default: every answer stays as before).

data_product_match.py says which catalog product a table belongs to. With the switch on, the same answer also carries
`suggestions`: per product one of three states, by fixed rules and never by an AI model or a made-up score.

- "can be built now": every table role the product needs is there, no count speaks against it, the columns it is of
  little use without were found, and at least one of its questions can be asked. When the key and the link from line to
  header were not counted, the suggestion says so and its next step is validate_plan, not a build.
- "can be built with a gap": some of its tables are there, and each gap is named: the table or column that is missing,
  the key that is not unique, the lines without a header (with the counts).
- "not from these tables": the products of the same processes that no table here holds.

The order in the list: products that can be built before those with a gap; then all counted, partly counted, not counted;
then fewer gaps; then more questions answered; then the title. A person has to appoint each product's owner: that is said, never
filled in.

What else the switch adds:

- the packs behind a switch of their own (SIE, bank files, Peppol, Zendesk, Fortnox) and tables a source card names are
  mapped to the catalog (data_products/mapping_more.yaml, with two more products in catalog_more.yaml);
- names that mislead are read again (correct()): a customer account is not a ledger account, a payment on an invoice is
  not an invoice line, a work order is not a sales order, and a copy or a log of a table is not the product;
- products of two sources together (together()), shown only when the link between them was counted on the rows, exists in
  the plan, or can be counted by validate_plan, each with the way it would count money twice;
- the contract of a suggested product, from domains.contract (domain_draft's answer);
- the two added files are read as the catalog is (data_product_catalog.read, without PyYAML).

It reads the counts validate_plan already made and runs at most data_product_match.MAX_QUERIES statements more, each a
count. No row value is read, and nothing is written."""
from __future__ import annotations

import dataclasses
import functools
import os
import re

SWITCH = "KRUSGRAPH_PRODUCT_SUGGESTIONS"
_ON = {"1", "true", "yes", "on"}
VERSION = "DPROD1-1 (28 December 2026)"
BUILD, GAP, NONE = "can be built now", "can be built with a gap", "not from these tables"
MAX_SHOWN = 12              # suggestions written out in an answer; the rest by title
MAX_SHORT = 8               # one-line suggestions in plan_backend's summary
OWNER = "Nobody yet. A person has to appoint the owner; Krusgraph does not propose one."
ORDER = ("Order: products that can be built before those with a gap; then counted before not counted; then fewer gaps; "
         "then more questions answered; then by title. No score. `next` takes the same workspace, source and schema.")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ the files ----------------------------------------

@functools.lru_cache(maxsize=None)
def _files() -> tuple[dict, dict]:
    from . import data_product_catalog as dpc
    return dpc.read(dpc.HERE / "catalog_more.yaml", "products"), dpc.read(dpc.HERE / "mapping_more.yaml", "sources", "packs")


@functools.lru_cache(maxsize=None)
def _base() -> tuple[dict, dict]:
    from . import data_product_catalog as dpc
    return dpc.load_catalog(), dpc.load_mapping()


def products() -> dict[str, dict]:
    """{id: product}: the catalog, then the products added here."""
    return {p["id"]: p for p in _base()[0]["products"] + _files()[0]["products"]}


def mapping() -> dict:
    """mapping.yaml and mapping_more.yaml as one mapping, in mapping.yaml's format."""
    a, b = _base()[1], _files()[1]
    return {"version": b["version"], **{k: {**a[k], **b[k]} for k in ("sources", "not_in_pack", "packs")}}


def pack_gaps(packs: list[str] | None = None) -> list[str]:
    """Every table of every pack read here (switched on or not asked for) that is neither mapped to a product nor listed as no data product. A
    new pack shows up here until it has rows in mapping.yaml or mapping_more.yaml; a test keeps the list empty."""
    from . import data_product_catalog as dpc, pack_manifest
    m, out = mapping(), []
    for pack in packs if packs is not None else pack_manifest.available():
        if pack not in m["packs"]:
            out.append(f"{pack}: no table is mapped")
            continue
        placed = set(dpc.tables(pack, m)) | set(dpc.not_products(pack, m))
        out += [f"{pack}.{e['name']}: neither mapped nor listed" for e in pack_manifest.load(pack)["entities"]
                if e["name"] not in placed]
    return out


# ------------------------------------------------------------------ which table is what ------------------------------

def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _bare(table: str) -> str:
    return str(table).rsplit(".", 1)[-1]


def _schema_of(table: str) -> str:
    return str(table).split(".", 1)[0] if "." in str(table) else ""


def _spelled(t, cols: list[str]) -> list[str] | None:
    """`cols` as the table spells them (letters and digits compared, without case), or None when one is not there."""
    have = {_norm(c): c for c in t.column_names}
    return [have[_norm(c)] for c in cols] if all(_norm(c) in have for c in cols) else None


def entries(plan) -> dict[str, list[dict]]:
    """{table: [mapping entries]}: the tables every recognised pack holds (also a pack read beside another one), then the
    tables known by name and columns. `_said` is the evidence in words, `_key` a known table's key in its own spelling."""
    from . import data_product_catalog as dpc, packs_together
    m, out = mapping(), {}
    pk = plan.pack or {}
    by_schema = pk.get("by_schema") or {}
    for i, (name, tables) in enumerate(packs_together.every(pk)):
        for t, n in tables.items():
            pack = by_schema.get(_schema_of(t), name) if i == 0 and by_schema and "." in str(t) else name
            if pack not in m["packs"]:
                continue
            for e in dpc.tables(pack, m).get(n, []):
                out.setdefault(t, []).append({**e, "_said": f"the {pack} pack recognises it as {n}; the mapping puts that in "
                                                            f"{e['product']} ({e['role']}), confidence {e['confidence']}"})
            if n in dpc.not_products(pack, m):
                out.setdefault(t, [])                            # a table the pack knows is never read by its name again
    known = {}
    for k in _files()[1]["known_tables"]:
        known.setdefault(_norm(k["table"]), []).append(k)
    for t in plan.schema:
        if t.name in out:
            continue
        for k in known.get(_norm(_bare(t.name)), []):
            key = _spelled(t, k["key"])
            if _spelled(t, k["columns"]) and key:
                out[t.name] = [{"product": k["product"], "role": k["role"], "confidence": k["confidence"], "note": k.get("note"),
                                "_key": key, "_said": f"the name {k['table']} with the column(s) {', '.join(k['columns'])}: "
                                                      f"{k['system']}'s table, as this build knows it"}]
                break
    return out


_COPY = {"archive", "archived", "backup", "bak", "bkp", "old", "tmp", "temp", "test", "copy", "kopia", "log", "logs", "audit",
         "error", "errors", "staging", "queue", "sicherung", "protokoll", "logg"}
_NOT_SALES = {"work", "production", "manufacturing", "workshop", "maintenance", "fertigung", "fertigungs", "produktions",
              "produktion", "tillverknings", "tillverkning", "arbets", "arbeits", "sort", "display"}
_CRM = {"website", "websiteurl", "industry", "billingcountry", "billingcity", "ownerid", "accountmanager", "segment"}
_BANK = {"bank", "bankgiro", "plusgiro", "iban"}


def correct(plan, cands: dict[str, dict]) -> dict[str, str]:
    """Reads names that mislead again, in place, and returns {table: why} for the ones taken out. `cands` is
    data_product_match._candidates()'s answer."""
    from . import data_product_match as dpm
    out = {}
    for name in sorted(cands):
        c, t = cands[name], plan.schema[name]
        ws, cs = dpm.words(_bare(name)), [x for x in c["concepts"]]
        have, cols = set(cs), {_norm(x) for x in t.column_names}
        copied = next((w for w in ws if w in _COPY), None)
        if copied:
            out[name] = f"the word {copied} in its name says a copy, a log or a test, not the product's own table"
        elif c["product"] == "sales_order" and (w := next((w for w in ws if w in _NOT_SALES), None)):
            out[name] = f"the word {w} before order says another kind of order than a sales order"
        elif c["product"] == "chart_of_accounts" and "gl" not in have and "account" in have:
            if have & {"customer"} or cols & _CRM:
                c["product"] = "customer" if "customer" in have else "crm_account"
            elif "supplier" in have:
                c["product"] = "supplier"
            elif set(ws) & _BANK or cols & {"iban", "bankgiro", "plusgiro", "bic", "swift"}:
                c["product"], c["role"] = "bank_transaction", "master"
            if c["product"] in ("customer", "supplier"):
                nums = dpm._number_columns(t)
                c["own_key"] = next((nums[x][0] for x in ("account", c["product"]) if x in nums), c["own_key"])
        elif "payment" in have and c["product"] in ("invoice", "supplier_invoice", "sales_order", "purchase_order") \
                and [x for x in cs if x not in ("line", "header", "number")][-1:] == ["payment"]:
            c["product"] = "payment"
            c["own_key"] = next(iter(dpm._number_columns(t).get("payment", [])), None)
    for name in out:
        del cands[name]
    return out


# ------------------------------------------------------------------ counting -----------------------------------------

def _use_validation(rows, validation: dict | None) -> None:
    """validate_plan's counted links, by the names its answer has (columns, target_columns), so none is counted again."""
    for r in (validation or {}).get("relationships") or []:
        cols, tcols = r.get("columns"), r.get("target_columns")
        if cols and tcols:
            rows.rels[(r.get("source"), tuple(c.lower() for c in cols), r.get("target"), tuple(c.lower() for c in tcols))] = r


def _n(n) -> str:
    return f"{int(n):,}".replace(",", " ") if n is not None else "?"


def _rows_word(n) -> str:
    return f"{_n(n)} {'row' if n == 1 else 'rows'}"


def _key_words(table: str, key: list[str], k: dict | None, ok: bool | None) -> tuple[str, str]:
    """(held | failed | empty | not_counted, the sentence) for one key."""
    what = f"{table}: the key {' + '.join(key)}"
    if k and k.get("rows") == 0:
        return "empty", f"{table} has no rows"
    if ok is None:
        return "not_counted", what
    if ok:
        return "held", f"{what} is unique in {_rows_word(k['rows'])}"
    nulls = k.get("nulls") or 0
    return "failed", (f"{what} is not unique: {_rows_word((k.get('rows') or 0) - nulls)} with a key, {_n(k.get('distinct'))} different"
                      + (f", and {_rows_word(nulls)} without one" if nulls else ""))


def _link_words(src: str, cols: list[str], dst: str, r: dict | None, ok: bool | None) -> tuple[str, str]:
    what = f"{src}.{' + '.join(cols)} to {dst}"
    if r and r.get("rows_with_value") == 0:
        return "empty", f"{what}: no row has a value"
    if ok is None:
        return "not_counted", what
    if ok:
        return "held", f"{what}: each of {_rows_word(r['rows_with_value'])} finds its row"
    return "failed", f"{what}: {_n(r['orphans'])} of {_rows_word(r['rows_with_value'])} find no row in {dst}"


# ------------------------------------------------------------------ the columns --------------------------------------

_DATE_NAME = re.compile(r"(_at|_on|_dt|[a-z](At|On|Dt))$")


def _columns(plan, tables: list[str], kind: str) -> list[str]:
    """Columns of a kind in these tables, as Table.Column: by the word lists, the type (dates) and the packs' amounts."""
    from . import data_product_match as dpm
    out = []
    pack_amounts = {(a["table"], a["column"].lower()) for a in (plan.pack or {}).get("amounts") or []}
    for n in tables:
        for c in plan.schema[n].columns:
            kinds = dpm._column_kinds(c.name)
            typ = str(c.data_type).lower()
            if kind == "date":
                hit = typ.startswith(("date", "timestamp")) or "date" in kinds or bool(_DATE_NAME.search(c.name))
            elif typ.startswith(("date", "timestamp", "bit", "bool", "uniqueidentifier")) or kinds[-1:] == ["number"]:
                hit = False
            elif kind == "amount":
                hit = "amount" in kinds or (n, c.name.lower()) in pack_amounts
            else:
                hit = kind in kinds
            if hit:
                out.append(f"{_bare(n)}.{c.name}")
    if kind == "amount" and not out and _columns(plan, tables, "quantity"):
        out = _columns(plan, tables, "price")                      # a quantity and a unit price give the amount
    return out


_KIND_WORDS = {"amount": "an amount", "date": "a date", "quantity": "a quantity"}


def _short(prods: dict, pid: str) -> str:
    title = prods[pid]["title"]
    return "CRM account" if pid == "crm_account" else title.split(" (")[0]


def _low(title: str) -> str:
    return " ".join(w if w.isupper() else w.lower() for w in title.split())


def _join(xs: list[str], last: str = "and") -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {last} " + xs[-1]


# ------------------------------------------------------------------ one product --------------------------------------

@dataclasses.dataclass(frozen=True)
class Link:
    source: str
    source_cols: tuple
    target: str
    target_cols: tuple
    in_plan: bool = True


_MASTERS = ("customer", "supplier", "product", "crm_account")
_ANY_KEY = {"id", "no", "nr", "number", "key", "code", "recid", "sysid", "hsobjectid", "name", "rowid", "rownumber", "oid",
            "pk", "guid", "uuid", "uid", "recordid", "entryid", "objectid"}
_TENANT = {"mandt", "client", "rclnt", "company", "companyid", "cono", "dataareaid", "tenantid"}      # not a key's own part


def _telling(key: list[str]) -> bool:
    """A key whose columns say whose they are (KUNNR, CustomerNumber), so the same names elsewhere mean the same thing."""
    own = [re.sub(r"\d+$", "", _norm(c)) for c in key if _norm(c) not in _TENANT]
    return bool(own) and not set(own) & _ANY_KEY


def links(plan, good: dict[str, list[dict]], rows, keys: dict[str, list[str]]) -> tuple[list[Link], dict]:
    """The plan's links, then links the plan does not hold: a table to a document's header or a master by that
    table's whole key under the same column names, and the ones cross_match.MASTERS names for known systems. One of the
    latter is kept while most of its rows meet (the ones that do not are said), and is always shown as one for a person to
    confirm. The second answer: {(table, table): why} for the ones that mostly fail."""
    from . import cross_match
    out = [Link(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols)) for r in plan.relationships]
    have = {(x.source, x.target) for x in out}
    role = {(x["table"], pid): x["role"] for pid, xs in good.items() for x in xs}
    placed = sorted({t for t, _ in role})
    by_name = {(_schema_of(t.name), _norm(_bare(t.name))): t.name for t in plan.schema}
    maybe, tried = [], {}
    for m in cross_match.MASTERS:
        trips = [(t, cols, m["table"], m["key"][-len(cols):] if len(cols) == 1 else m["key"]) for t, cols in m["facts"]] \
            + [(t, cols, h, hc) for t, cols, h, hc in m["lines"]]
        for part in {k for k, _ in by_name}:
            for src, cols, dst, dcols in trips:
                a, b = by_name.get((part, _norm(src))), by_name.get((part, _norm(dst)))
                if a in placed and b in placed:
                    maybe.append((a, _spelled(plan.schema[a], list(cols)), b, _spelled(plan.schema[b], list(dcols))))
    for (t, pid), what in sorted(role.items()):
        key = keys.get(t) or []
        if not _telling(key):
            continue
        if what != "header" and not (what == "master" and pid in _MASTERS):
            continue
        near = sorted(placed, key=lambda o: (o, pid) not in role)                # its own lines first
        maybe += [(o, _spelled(plan.schema[o], key), t, list(key)) for o in near if o != t and _schema_of(o) == _schema_of(t)]
    for a, cols, b, dcols in maybe:
        if not cols or not dcols or a == b or (a, b) in have:
            continue
        if (b, a) in have and not any(role.get((b, q)) == "header" and role.get((a, q)) == "line" for q in good):
            continue                                                 # a plan can point a header at its lines: read the right way too
        got = rows.link(a, cols, b, dcols)
        if got and got.get("rows_with_value") is not None and 2 * got["orphans"] >= got["rows_with_value"]:      # or no value at all
            if got["orphans"] < got["rows_with_value"]:                              # some rows meet: worth a sentence
                tried.setdefault((a, b), _link_words(a, cols, b, got, False)[1])
            continue
        have.add((a, b))
        if got:
            rows.rels[(a, tuple(c.lower() for c in cols), b, tuple(c.lower() for c in dcols))] = got
        out.append(Link(a, tuple(cols), b, tuple(dcols), False))
    return out, tried


def _count(rows, x: Link, new: bool = True) -> tuple[str, str]:
    """(how, sentence) of a link's count; `new`: a statement may run for it."""
    from . import data_product_match as dpm
    key = (x.source, tuple(c.lower() for c in x.source_cols), x.target, tuple(c.lower() for c in x.target_cols))
    got = rows.link(x.source, list(x.source_cols), x.target, list(x.target_cols)) if new or key in rows.rels else None
    return _link_words(x.source, list(x.source_cols), x.target, got, dpm._link_ok(got))


def _around(tables: list[str], of: dict[str, set[str]], rows, known: list[Link]) -> dict[str, list[dict]]:
    """{other product: [links]} between this product's tables and another product's, either way."""
    out: dict[str, list[dict]] = {}
    mine = set(tables)
    for x in known:
        if (x.source in mine) == (x.target in mine):
            continue
        other = x.target if x.source in mine else x.source
        got = rows.rels.get((x.source, tuple(c.lower() for c in x.source_cols), x.target, tuple(c.lower() for c in x.target_cols))) or {}
        for pid in of.get(other, ()):
            out.setdefault(pid, []).append({"table": other, "out": x.source in mine, "words": _count(rows, x, new=False),
                                            "holds": 2 * (got.get("orphans") or 0) <= (got.get("rows_with_value") or 0)})
    return out


def _one(pid: str, plan, mine: list[dict], prods: dict, rows, of: dict, domains: dict[str, dict], keys: dict,
         known: list[Link], tried: dict, priced: dict[str, str]) -> dict:
    from . import data_product_match as dpm
    p, extra = prods[pid], _files()[0]
    part = _schema_of(mine[0]["table"])
    req, title = p["roles"]["required"], _short(prods, pid) + (f" ({part})" if part else "")
    roles: dict[str, list[str]] = {}
    for x in mine:
        roles.setdefault(x["role"], []).append(x["table"])
    tables = sorted({x["table"] for x in mine})
    main = sorted({t for r in req for t in roles.get(r, [])}) or tables
    from_names = all(x["source"] == "names" for x in mine if x["table"] in main)
    gaps, counted, uncounted, ask, tied = [], [], [], [], []

    for r in req:
        if r not in roles:
            what = {"line": "no table with its lines", "header": "no table with one row per document",
                    "snapshot": "no table with the balances", "master": "no table with its own rows"}[r]
            gaps.append({"kind": "table", "role": r, "what": f"{what} was found"})
    for t in dict.fromkeys(main + sorted(roles.get("line", []))):
        key = keys.get(t) or []
        if not key:
            gaps.append({"kind": "key", "table": t, "what": f"{t}: no key was found, so one row cannot be told from another"})
            continue
        k = rows.key(t, key)
        how, said = _key_words(t, key, k, dpm._key_ok(k))
        {"held": counted, "not_counted": uncounted}.get(how, []).append(said)
        if how in ("failed", "empty"):
            gaps.append({"kind": how, "table": t, "what": said})
    headers = roles.get("header", [])
    if headers:
        for t in roles.get("line", []):
            if t in headers:
                continue
            link = next((x for x in known if x.source == t and x.target in headers), None)
            if link is None:
                if any(_schema_of(h) == _schema_of(t) for h in headers):
                    gaps.append({"kind": "link", "table": t, "what": f"no column that ties {t} to {_join(headers, 'or')} was found"})
                continue
            tied.append(t)
            how, said = _count(rows, link)
            {"held": counted, "not_counted": uncounted}.get(how, []).append(said)
            if how in ("failed", "empty"):
                gaps.append({"kind": how, "table": t, "what": said})
    present = {}
    for kind in extra["must_have"].get(pid, []):
        present[kind] = _columns(plan, tables, kind) or ([priced[t] for t in tables if t in priced] if kind == "amount" else [])
        if not present[kind]:
            if from_names:
                gaps.append({"kind": "field", "what": f"no column that reads as {_KIND_WORDS[kind]} was found in {_join(main)}"})
            else:
                ask.append(f"which column is {_KIND_WORDS[kind]}: its name does not say")

    near = _around(tables, of, rows, known)
    if "crm_account" in near and "customer" not in near:
        near["customer"] = near["crm_account"]                     # a CRM's own companies are its customers
    where = {}                                                             # {product: the schemas that hold it}
    for t, v in of.items():
        for q in v | ({"customer"} if "crm_account" in v else set()):
            where.setdefault(q, set()).add(_schema_of(t))
    answers, after, not_yet = [], [], []
    for q, needs in zip(p["questions"], extra["question_needs"][pid]):
        lacks, asks, note = [], [], []
        for need in needs:
            word, _, rest = need.partition(" ")
            if word == "ask":
                asks.append(rest)
            elif word == "product":
                if any(x["holds"] for x in near.get(rest, [])):
                    continue
                if rest in near:                                           # most of its rows find nothing: no link to build on
                    lacks.append(f"a link to the {_low(_short(prods, rest))} table that holds ({near[rest][0]['words'][1]})")
                    continue
                own = [c for t in tables for c in dpm._number_columns(plan.schema[t]).get(rest, [])]
                if rest in ("customer", "supplier", "product") and own:
                    note.append(f"by {own[0]} only, no {_low(_short(prods, rest))} table is linked")
                elif part not in where.get(rest, {part}):
                    lacks.append(f"a match to the {_low(_short(prods, rest))} table of {_join(sorted(where[rest]), 'or')}")
                elif rest in where:
                    alike = {rest} | ({"crm_account"} if rest == "customer" else set())
                    why = next((w for (a, b), w in sorted(tried.items()) if a in tables and of.get(b, set()) & alike), None)
                    lacks.append(f"a link to the {_low(_short(prods, rest))} table" + (f" that holds ({why})" if why else ""))
                else:
                    lacks.append(f"a table of {_low(_short(prods, rest))}")
            elif word == "beside":
                if part not in where.get(rest, ()):
                    lacks.append(f"a table of {_low(_short(prods, rest))}")
            elif word in _KIND_WORDS:
                if not present.setdefault(word, _columns(plan, tables, word)):
                    (lacks if from_names else asks).append(_KIND_WORDS[word] + " column" if from_names else
                                                           f"which column is {_KIND_WORDS[word]}")
            elif word not in roles:
                lacks.append({"line": "a table with the lines", "header": "a table with one row per document",
                              "bridge": "a table that links them", "extension": "a table with the rows per company"}
                             .get(word, f"a {word} table"))
        if lacks:
            not_yet.append({"question": q, "missing": _join(lacks)})
        elif asks:
            after.append({"question": q, "first": _join(asks)})
        else:
            answers.append(q + (f" ({'; '.join(note)})" if note else ""))
    if p["kind"] in ("transaction", "plan") and not answers and not after and not gaps:
        gaps.append({"kind": "question", "what": f"none of its questions can be answered without {not_yet[0]['missing']}"})

    traps = [t["text"] for t in p["traps"]]
    others = sorted({_schema_of(t) for t, v in of.items() if pid in v and _schema_of(t) != part})
    if others:
        traps.insert(0, f"{_join(others)} {'holds' if len(others) == 1 else 'hold'} {_low(_short(prods, pid))} too: the same one can be in both, "
                        "and they are not matched here.")
    several = [t for t in roles.get(req[0], [])] if p["kind"] in ("master", "reference") else []
    if len(set(several)) > 1 and pid != "organisation":
        traps.insert(0, f"{_join(sorted(set(several)))} each hold rows of their own: the same {_low(title)} can be in more than one, "
                        "and they are not matched here.")
    notes = list(dict.fromkeys(x["note"] for x in mine if x.get("note") and x["table"] in main))
    state = GAP if gaps else BUILD
    seen = counted or any(g["kind"] in ("failed", "empty") for g in gaps)            # a count that failed was counted too
    how = "counted" if seen and not uncounted else "partly counted" if seen else "not counted"
    watch = [x["words"][1] for xs in near.values() for x in xs if x["out"] and x["words"][0] == "failed"]
    area = [domains[t] for t in main if t in domains]
    confirm = [{"source": x.source, "source_cols": list(x.source_cols), "target": x.target,
                "target_cols": list(x.target_cols)} for x in known if not x.in_plan and x.source in tables]
    other_keys = {t: keys[t] for t in dict.fromkeys(main + roles.get("line", [])) if keys.get(t)
                  and [c.lower() for c in keys[t]] != [c.lower() for c in dpm._plan_key(plan, t)]}
    unseen = [f"{t}: the key {' + '.join(k)}" + (f"; the plan has {' + '.join(dpm._plan_key(plan, t))}" if dpm._plan_key(plan, t) else
                                               "; the plan has none") for t, k in sorted(other_keys.items())]
    unseen += [f"{x.source}.{' + '.join(x.source_cols)} to {x.target}" for x in known if not x.in_plan and x.source in tables]
    notes += [f"The amount is worked out as {priced[t]}, the price as it stands today." for t in tables if t in priced
              and present.get("amount") == [priced[t]]]
    with_dims = sorted(set(tables) | {x["table"] for q in p["dimensions"] + ["crm_account"] for x in near.get(q, []) if x["out"]
                                      and prods[q]["kind"] in ("master", "reference")})
    s = {"product": pid, "title": p["title"], **({"source": part} if part else {}), "state": state, "checked": how,
         "tables": {r: sorted(set(v)) for r, v in sorted(roles.items())}, "gaps": [g["what"] for g in gaps],
         "answers": answers, "answers_after_a_decision": after, "not_yet": not_yet,
         "counted": counted, "not_counted": uncounted, "watch": list(dict.fromkeys(watch)),
         "one_row": p["grain"], "key": {t: keys[t] for t in main if keys.get(t)},
         "measures": [f"{m['name']}, per {m['level']}" + (f" ({m['note']})" if m.get("note") else "") for m in p["measures"]],
         "traps": traps, "notes": notes, "to_settle": ask, "to_confirm": unseen,
         "domain": (f"{area[0]['name']} (proposed: {area[0]['name_reason']})" if area else
                    "None proposed: its tables are linked to too few others."),
         "owner": OWNER, "next": _next(how, gaps, tables, with_dims, plan, title, confirm, other_keys)}
    s["says"] = _says(s, gaps, title, main, tied)
    s["_plan"] = (other_keys, [dataclasses.asdict(x) for x in known if not x.in_plan and x.source in tables])
    s["_rank"] = (state != BUILD, {"counted": 0, "partly counted": 1}.get(how, 2), len(gaps), -len(answers), p["title"], part)
    return s


def _next(how: str, gaps: list[dict], tables: list[str], with_dims: list[str], plan, title: str, confirm: list[dict],
          other_keys: dict[str, list[str]]) -> dict:
    """The one call to make next. A build tool only when the counts were made and nothing speaks against the product."""
    kinds = {g["kind"] for g in gaps}
    given = {**({"keys": other_keys} if other_keys else {}), **({"confirmed": confirm} if confirm else {})}
    if kinds & {"failed"}:
        return {"tool": "validate_plan", "arguments": {"tables": tables, "fixes": True, **given},
                "why": "It lists a fix for each count that failed; nothing is applied."}
    if kinds & {"key", "link", "empty", "field", "question"} or (kinds and gaps[0].get("role") != "line"):
        return {"tool": "plan_backend", "arguments": {}, "why": f"Again, once this gap is closed: {gaps[0]['what']}."}
    if how != "counted":
        return {"tool": "validate_plan", "arguments": {"tables": tables, **given}, "why": "Count its keys and links before building it."}
    if given:
        return {"tool": "plan_backend", "arguments": given,
                "why": "The plan does not hold these " + _join([w for w, x in (("keys", other_keys), ("links", confirm)) if x])
                       + ". A person confirms them; the drafts take the same argument" + ("s." if len(given) > 1 else ".")}
    flat = [_flat(plan, t) for t in with_dims]
    if len(with_dims) > 1 and not kinds:
        return {"tool": "semantic_model_draft", "arguments": {"tables": flat},
                "why": f"A draft of {_low(title)} with the tables it joins; nothing is created. domain_draft has its data contract."}
    return {"tool": "gold_views_draft", "arguments": {"tables": flat},
            "why": "A draft view" + (" on the document totals only" if kinds else "")
                   + "; nothing is created. domain_draft has its data contract."}


def _says(s: dict, gaps: list[dict], title: str, main: list[str], tied: list[str]) -> str:
    names = _join(main) if len(main) <= 4 else _join(main[:3] + [f"{len(main) - 3} more"])
    if gaps:
        return f"{title}: {GAP}, from {names}. Gap: {'; '.join(g['what'] for g in gaps[:3])}."
    if s["checked"] == "counted":
        return (f"{title}: {BUILD}, from {names}. Counted: every key is unique"
                + (f", and every row of {_join(tied)} finds its header" if tied else "") + "."
                + (f" Not in the plan yet, for a person to confirm: {len(s['to_confirm'])} of its keys and links." if s["to_confirm"] else ""))
    return f"{title}: can be built from {names} once {'the rest of ' if s['counted'] else ''}its keys and links are counted (validate_plan)."


# ------------------------------------------------------------------ two sources together -----------------------------

_REFERENCES = ("ocr", "ocrnumber", "ocrreference", "paymentid", "paymentreference", "paymentref")
TRAP_PARTS = ("One invoice can be paid in parts and one payment can settle several invoices: joined row by row, the invoice's "
              "total is repeated once per payment. Add the payments per invoice first, then compare.")
TRAP_FAN = ("A customer has many {a} and many cases: joined through the customer, each amount is repeated once per case. Count the "
            "cases per customer and add the {a} per customer first, then join the two results.")


def together(plan, good: dict[str, list[dict]], rows, known: list[Link], execute) -> dict:
    """Products that need two sources: {"suggestions": [...], "none": [...]}. One is suggested when the plan has the
    link and no count speaks against it, when the rows were counted and some meet, or (without rows) when the columns to
    count are there; `none` says which were counted and why they are not suggested."""
    out, none = [], []

    def of(pid, role="header"):
        return sorted({x["table"] for x in good.get(pid, []) if x["role"] == role})

    def add(title, answers, tables, link, trap, nxt):
        out.append({"title": title, "answers": answers, "tables": tables, "link": link, "trap": trap, "owner": OWNER, "next": nxt})
    count_it = {"tool": "validate_plan", "arguments": {}, "why": "It counts how many rows meet; nothing is linked."}

    # what is still open: invoices less the payments booked on them, when no table of open items is there
    if not good.get("open_item"):
        for r in known:
            if r.source in of("payment") + of("payment", "bridge") and r.target in of("invoice") and r.source != r.target:
                how, said = _count(rows, r)
                if how in ("failed", "empty"):
                    none.append(f"Open receivables from invoices and payments: {said}.")
                    continue
                key = _spelled(plan.schema[r.target], list(r.target_cols))
                once = rows.key(r.target, key) if key else None
                if once and once.get("rows") and once["rows"] - (once.get("nulls") or 0) > (once.get("distinct") or 0):
                    none.append(f"Open receivables from invoices and payments: {_key_words(r.target, key, once, False)[1]}, so a payment "
                                "would be drawn from more than one invoice.")
                    continue
                add("Open receivables, worked out from the invoices and their payments",
                    ["Which invoices are not fully paid, and how much is left?"], [r.target, r.source],
                    said + ("" if how == "held" else " (not counted yet)"), TRAP_PARTS,
                    count_it if how != "held" else {"tool": "gold_views_draft", "arguments": {"tables": [_flat(plan, t) for t in (r.target, r.source)]},
                                                    "why": "A draft view per table; the subtraction is yours to write."})
    # invoices with the bank's payments, by the payment reference
    for b in [t for t in of("payment", "bridge") if _spelled(plan.schema[t], ["REFERENCE"])]:
        for i in sorted(set(of("invoice")) | set(of("supplier_invoice"))):
            col = next((c for c in plan.schema[i].column_names if _norm(c) in _REFERENCES), None)
            if col is None:
                continue
            ref = _spelled(plan.schema[b], ["REFERENCE"])
            got = rows.link(b, ref, i, [col])
            what = f"{b}.{ref[0]} against {i}.{col}"
            title = f"Invoices with the bank's payments ({_bare(b)} and {i})"
            if got and got.get("orphans") is not None:
                met = got["rows_with_value"] - got["orphans"]
                if not met:
                    none.append(f"{title}: none of {_n(got['rows_with_value'])} bank references equals an invoice's.")
                    continue
                said = (f"{what}: {_n(met)} of {_n(got['rows_with_value'])} bank references equal an invoice's payment reference. "
                        "Equal text only; the check digit is not tried here")
            else:
                said = f"{what}: can be counted, not counted yet"
            add(title, ["Which invoices has the bank received money for, and which not?", "Which bank payments match no invoice?"],
                [i, b], said, TRAP_PARTS,
                count_it if "not counted" in said else
                {"switch": "KRUSGRAPH_PAYMENT_REFS", "why": "The operator's switch for the match of payments to invoices, with check "
                                                            "digits, part payments and doubts listed for a person."})
    # orders or invoices with support cases, through the customer
    for x in _through_customer(plan, good, of, rows, execute, none, known):
        add(*x, count_it if "not counted" in x[3] else
            {"tool": "gold_views_draft", "arguments": {"tables": [_flat(plan, t) for t in x[2]]},
             "why": "A draft view per table; count and add per customer before you join them. A match between two systems is "
                    "accepted by a person first, in the Krusgraph item's Decide step."})
    return {"suggestions": out, "none": none}


def _flat(plan, table: str) -> str:
    from . import multi_schema
    return multi_schema.flat(table) if multi_schema.is_multi(plan.schema.schema) else table


def _through_customer(plan, good, of, rows, execute, none, known):
    from . import multi_schema
    masters = {x["table"] for pid in ("customer", "crm_account") for x in good.get(pid, []) if x["role"] == "master"}

    def master_of(t):
        return next((r for r in known if r.source == t and r.target in masters), None)
    cases = [(t, r) for t in of("case") if (r := master_of(t))]
    sales = [(t, r, w) for pid, w in (("sales_order", "orders"), ("invoice", "invoices")) for t in of(pid) if (r := master_of(t))]
    seen, matches = set(), None
    for c, rc in cases:
        for s, rs, word in sales:
            pair = (_schema_of(c), _schema_of(s), word)
            if pair in seen:
                continue
            title = f"{word.capitalize()} with support cases per customer"
            questions = ["Do customers with many support cases buy less?" if word == "orders" else
                         "Which customers with open cases also have unpaid or large invoices?"]
            tables = list(dict.fromkeys([s, c, rs.target, rc.target]))
            if rc.target == rs.target:
                seen.add(pair)
                said, bad = [], False
                for r in (rs, rc):
                    how, text = _count(rows, r)
                    bad = bad or how in ("failed", "empty")
                    said.append(text + (" (not counted yet)" if how == "not_counted" else ""))
                if bad:
                    none.append(f"{title}: {'; '.join(said)}.")
                else:
                    yield title, questions, tables, "; ".join(said), TRAP_FAN.format(a=word)
            elif multi_schema.is_multi(plan.schema.schema) and _schema_of(c) != _schema_of(s):
                matches = _customer_matches(plan, execute) if matches is None else matches
                hits = [m for m in matches if {m["from"]["schema"], m["to"]["schema"]} == {_schema_of(c), _schema_of(s)}]
                if not hits:
                    continue
                seen.add(pair)
                best = sorted(hits, key=lambda m: ({"accept": 0, "finding": 1, "review": 2}.get((m.get("counts") or {}).get("offer"), 3)))[0]
                from . import cross_match
                if best.get("counts"):
                    said = cross_match.line(best).rstrip(".")
                    if best["counts"]["offer"] != "accept":
                        none.append(f"{title} ({_schema_of(s)} and {_schema_of(c)}): {said}")
                        continue
                else:
                    said = (f"the customers of {best['from']['schema']} and {best['to']['schema']}, {cross_match.OUTCOME[best['rule']]}: "
                            "can be counted, not counted yet")
                said += "".join(f"; {text}" for how, text in (_count(rows, r, new=False) for r in (rs, rc)) if how == "failed")
                yield f"{title} ({_schema_of(s)} and {_schema_of(c)})", questions, tables, said, TRAP_FAN.format(a=word)


def _customer_matches(plan, execute) -> list[dict]:
    from . import cross_match
    s = cross_match.dotted(plan.schema)
    if execute is None:
        return cross_match.candidates(s)
    from .dialects import of
    return cross_match.count(s, execute, of(execute))["candidates"]


# ------------------------------------------------------------------ the answer ---------------------------------------

def build(plan, validation: dict | None, execute, tables: list[dict], rows, left_out: dict[str, str]) -> dict:
    """The `suggestions` of data_product_match.suggest(): `tables` are its rows, with `use` (the key and what its count
    said) that it adds while the switch is on."""
    from . import data_product_match as dpm, domains as _domains
    prods = products()
    _use_validation(rows, validation)
    good: dict[str, list[dict]] = {}
    keys: dict[str, list[str]] = {}
    hints = []
    for x in tables:
        use = x.get("use") or {}
        if x["confidence"] in ("high", "medium") or use.get("failed"):      # a count against it is a gap, not silence
            good.setdefault(x["product"], []).append({**x, "note": use.get("note")})
            keys.setdefault(x["table"], use.get("key") or [])
        else:
            hints.append({"table": x["table"], "product": x["product"], "why": "only its name points there"})
    of: dict[str, set[str]] = {}
    for pid, xs in good.items():
        for x in xs:
            of.setdefault(x["table"], set()).add(pid)
    where = {t: d for d in _domains.propose_plan(plan, validation)["domains"] for t in d["tables"]} if good else {}
    for pid, xs in good.items():                                            # the statements go to the keys first
        for x in xs:
            if x["role"] in prods[pid]["roles"]["required"] and keys.get(x["table"]):
                rows.key(x["table"], keys[x["table"]])
    known, tried = links(plan, good, rows, keys)
    from . import amounts
    priced = {m["table"]: f"{_bare(m['table'])}.{m['column']} × {_bare(m['dimension'])}.{m['price']}"
              for m in amounts.order_amount_measures(plan)["measures"]}
    parted: dict[tuple, list[dict]] = {}                                # over several schemas, each source has its own product
    for pid, xs in good.items():
        for x in xs:
            parted.setdefault((pid, _schema_of(x["table"])), []).append(x)
    found = [_one(pid, plan, xs, prods, rows, of, where, keys, known, tried, priced) for (pid, _), xs in parted.items()
             if prods[pid]["roles"]["required"]]
    found.sort(key=lambda s: s.pop("_rank"))
    here = {s["product"] for s in found}
    chains = [c for _, _, c in dpm.PROCESSES if len(here & set(c)) * 2 >= len(c)]
    absent = [{"product": pid, "title": prods[pid]["title"], "needs": "a table with " + _join(
        [{"line": "its lines", "header": "one row per document", "master": "its own rows", "snapshot": "its balances"}[r]
         for r in prods[pid]["roles"]["required"]])}
        for pid in prods if pid not in here and any(pid in c for c in chains)]
    pairs = together(plan, good, rows, known, execute)
    n_build = sum(s["state"] == BUILD for s in found)
    counted = [s for s in found if s["state"] == BUILD and s["checked"] == "counted"]
    if not found:
        line = "Suggested data products: none. No table reads as a data product by its pack, name, key and links."
    else:
        line = (f"Suggested data products: {n_build} can be built" + (f" ({len(counted)} with keys and links counted)" if n_build else "")
                + f", {len(found) - n_build} with a named gap"
                + (f", {len(pairs['suggestions'])} that combine{'s' if len(pairs['suggestions']) == 1 else ''} two of them"
                   if pairs["suggestions"] else "") + "."
                + (f" First: {found[0]['says'].split(':')[0]}." if n_build else ""))
    return {"version": VERSION, "line": line, "products": found, "together": pairs["suggestions"], "counted_not_suggested": pairs["none"],
            "not_from_these_tables": absent, "only_a_name": hints,
            "left_out": [{"table": t, "why": w} for t, w in sorted(left_out.items())], "order": ORDER}


_BRIEF = ("product", "source", "title", "state", "says", "tables", "gaps", "answers", "answers_after_a_decision", "not_yet", "counted",
          "not_counted", "watch", "one_row", "key", "measures", "traps", "notes", "to_settle", "to_confirm", "domain", "owner", "next")


def brief(s: dict) -> dict:
    """For a tool's answer: at most MAX_SHOWN products written out, empty parts left out."""
    shown = [{k: p[k] for k in _BRIEF if p.get(k)} for p in s["products"][:MAX_SHOWN]]
    more = s["products"][MAX_SHOWN:]
    return {"line": s["line"], "products": shown,
            **({"more_products": [p["says"].split(", from ")[0] for p in more]} if more else {}),
            **{k: s[k] for k in ("together", "counted_not_suggested", "not_from_these_tables", "only_a_name", "left_out") if s[k]},
            "order": s["order"]}


def lines(s: dict | None, limit: int = MAX_SHORT) -> list[str]:
    """The suggestions as sentences: the line, each product, each pair. For the start card and plan_backend's summary."""
    if not isinstance(s, dict) or not s.get("line"):
        return []
    said = [p["says"] for p in s.get("products") or []]
    out = [s["line"], *said[:limit]]
    rest = len(said) - limit + len(s.get("more_products") or []) if len(said) > limit else len(s.get("more_products") or [])
    if rest > 0:
        out.append(f"{rest} more not shown.")
    return out + [f"{x['title']}: {x['link']}." for x in (s.get("together") or [])[:3]]


# ------------------------------------------------------------------ the contract -------------------------------------

def systems_markdown() -> str:
    """docs/DATA-PRODUCT-CATALOG.md's table: per product, the systems whose tables hold every part it needs, and those with
    only some of them (with the part that is missing). From the two mapping files alone; the test checks the docs' copy."""
    from . import data_product_catalog as dpc
    base, more, prods = _base()[1], _files()[1], products()
    has: dict[str, dict[str, set[str]]] = {}
    names: list[str] = []
    for m in (base, more):
        for sid, src in m["sources"].items():
            title, modules, ents = src["title"], set(src["modules"]), dpc._entities(src["pack"])
            names.append(title)
            for t, xs in dpc.tables(src["pack"], m).items():
                if ents[t]["module"] in modules:
                    for x in xs:
                        has.setdefault(x["product"], {}).setdefault(title, set()).add(x["role"])
    for x in more["known_tables"]:
        same = {"Fortnox": "Fortnox", "Dynamics 365 (Dataverse)": "Dynamics 365 Sales and Customer Service (Dataverse)"}
        title = same.get(x["system"], x["system"])
        if title not in names:
            names.append(title)
        has.setdefault(x["product"], {}).setdefault(title, set()).add(x["role"])
    out = ["| Product | Systems with every table it needs | Systems with some of them |", "| --- | --- | --- |"]
    for pid, p in prods.items():
        need = p["roles"]["required"]
        if not need:
            continue
        full, some = [], []
        for title in names:
            roles = has.get(pid, {}).get(title)
            if roles:
                gone = [r for r in need if r not in roles]
                (some if gone else full).append(title + (f" (no {_join(gone)})" if gone else ""))
        out.append(f"| {p['title']} | {', '.join(full) or '–'} | {', '.join(some) or '–'} |")
    return "\n".join(out)


def _with_suggested(plan, keys: dict[str, list[str]], more: list[Link]):
    """The plan as a suggestion reads it: its keys for these tables, and its links in place of the plan's between the same two."""
    from .infer import Relationship
    pairs = {frozenset((x.source, x.target)) for x in more}
    rels = [r for r in plan.relationships if frozenset((r.source, r.target)) not in pairs]
    rels += [Relationship(x.source, list(x.source_cols), x.target, list(x.target_cols), "suggested, not confirmed") for x in more]
    return dataclasses.replace(plan, keys={**plan.keys, **{t: (k, "suggested, not confirmed") for t, k in keys.items()}}, relationships=rels)


def contracts(plan, schema: str, source: str, validation: dict | None, answer: dict, domains: list[dict] | None = None) -> dict[str, str]:
    """One ODCS draft per suggested product that can be built, by domains.contract: the product's tables with keys,
    links and counts, what one row is, the traps, and an owner nobody has been appointed as. FIX6: `domains`, the ones of
    the answer the contracts stand in (a person's own cut), else the proposed ones."""
    from . import domains as _domains
    where: dict[str, dict] = {}
    for d in _domains.propose_plan(plan, validation)["domains"] if domains is None else domains:
        for t in d["tables"]:
            where.setdefault(t, d)
    out = {}
    for s in answer["products"]:
        if s["state"] != BUILD:
            continue
        tables = sorted({t for ts in s["tables"].values() for t in ts})
        d = next((where[t] for t in tables if t in where), None)
        title = s["says"].split(":")[0]
        extra = [{"property": "grain", "value": s["one_row"]},
                 {"property": "owner", "value": "not appointed", "description": OWNER},
                 *({"property": f"to_confirm.{i}", "value": t} for i, t in enumerate(s["to_confirm"], 1)),
                 *({"property": f"trap.{i}", "value": t} for i, t in enumerate(s["traps"], 1))]
        pseudo = {"name": title, "slug": "-".join(x for x in (s.get("source", "").lower(), s["product"].replace("_", "-")) if x), "tables": tables,
                  "name_reason": f"suggested from {_join(tables)}", "reasons": {t: f"a table of {_low(title)}" for t in tables}}
        read = _with_suggested(plan, s["_plan"][0], [Link(**x) for x in s["_plan"][1]])
        out[".".join(x for x in (s.get("source"), s["product"]) if x)] = _domains.contract(
            read, pseudo, [], schema, source, validation, extra, of_domain=d["name"] if d else "none proposed")
    return out


def draft_part(plan, schema: str, source: str, validation: dict | None, size: int, limit: int,
               domains: list[dict] | None = None) -> dict:
    """What domain_draft adds: the suggestions, and each product's contract while the answer has room."""
    import json
    from . import data_product_match as dpm
    full = dpm.suggest(plan, validation)["suggestions"]
    out: dict = {"product_suggestions": {"line": full["line"], "products": [p["says"] for p in full["products"]]}}
    size += len(json.dumps(out, indent=2))
    kept, left = {}, []
    for pid, text in contracts(plan, schema, source, validation, full, domains).items():
        n = len(json.dumps(text)) + 60
        if size + n < limit:
            kept[pid] = text
            size += n
        else:
            left.append(pid)
    if kept:
        out["product_contracts"] = kept
    if left:
        out["product_contracts_left_out"] = {"products": left, "why": "the answer has no room for them"}
    return out
