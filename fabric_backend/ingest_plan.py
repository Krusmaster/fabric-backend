"""The ingest plan: from a need and the systems a customer names, which objects to land, by which route, and who does
what first (round SRC2, 22 December 2026; docs/INGEST-PLAN.md).

    build(need, systems=None, has=None, landed=None) -> the plan (a dict); dumps(plan) is its file

A pure function with no AI and no language model: fixed word lists read the need (requirements_draft.understand, plus
the few words below), one source card per system (fabric_backend/sources/<card>.json) says which objects the system has,
which routes into Fabric it has and what each one needs first, and the route rules I1-I8 (sources/_routes.json) choose
one route per system, first rule that fits wins. The same input gives the same plan, byte for byte: no clock, no
randomness, nothing read from Fabric, from the rows or from any system's API.

What it reuses:
- the keys, change columns and personal-data columns of the packs (SAP, Salesforce, Dynamics 365's Dataverse and
  Business Central modules) for every object a card names by its pack table, and source_plan.build for the SAP
  order-to-cash objects;
- source_landing's table list (keyColumns as the open mirroring landing zone's _metadata.json holds them);
- cross_match's rules M0-M6 for the same customer across the systems, on the names the cards give (nothing counted:
  after landing, plan_backend over the schemas names the candidates and validate_plan counts them);
- docs/CONNECT-DESIGN.md's rule that Krusgraph never creates a connection, so never sees a credential.

What it never does: create a connection, a shortcut, a mirrored database, a Copy job, a dataflow or a notebook; ask for
a scope; take a password, token or secret. The dry run lists nothing to create. A fact a card holds from a search
engine's summary of a vendor's page, or from general knowledge, is marked `unverified` with its address where one is
known, and the plan repeats it under `unverified`.

The route rules do not guess. What the plan cannot know (SAP Datasphere or not, Business Central online or on premises,
where a SQL Server runs) it asks, and it chooses as if the answer were the cautious one until the customer says (`has`).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

VERSION = "SRC2-1 (22 December 2026)"
CARDS = Path(__file__).with_name("sources")
RULE_ORDER = ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8")
ROUTES = ("none", "shortcut", "vendor_link", "mirroring", "copy_job", "dataflow", "notebook_draft", "file_export")
MAX_NEED_CHARS = 2000
MAX_SYSTEMS = 6

# What a customer can say about their systems, so the rules need not guess. "<card>:<word>" says it of one system.
HAS = {
    "sap_datasphere": "SAP Datasphere with Premium Outbound Integration",
    "no_sap_datasphere": "no SAP Datasphere",
    "bc_online": "Business Central online",
    "bc_on_premises": "Business Central on premises",
    "sql_on_premises": "SQL Server on premises or in a virtual machine",
    "sql_azure": "Azure SQL",
    "files_in_sharepoint": "the files lie in SharePoint or OneDrive",
    "files_local": "the files are on a computer",
    "delta_in_storage": "the data already lies as Delta or Parquet in ADLS Gen2, S3, Google Cloud Storage or another workspace",
    "data_movement_tool": "a data-movement tool the customer already has",
}

NEVER = ("Krusgraph creates nothing here and never takes a password, token or secret: every credential below is "
         "created by the customer and kept in the customer's own Fabric connection or Azure Key Vault.")
APPROVAL = ("A person decides: the systems, the objects to land, the route, and every key. The plan is a proposal; "
            "the facts marked unverified are to be read on the vendor's page before anything is built on them.")

# The roles an object can cover, and the words of a need that ask for them (requirements_draft reads the measures).
ROLES = ("customer", "product", "opportunity", "opportunity_line", "order", "order_line", "delivery", "invoice",
         "invoice_line", "receivable", "ledger")
MEASURE_ROLES = {
    "revenue": ("invoice", "invoice_line"), "order_value": ("order", "order_line"), "order_count": ("order",),
    "quantity": ("order", "order_line"), "open_items": ("receivable",), "late_delivery": ("order", "order_line", "delivery"),
    "not_invoiced": ("order_line", "delivery", "invoice"), "open_order_items": ("order", "order_line", "delivery"),
    "margin": ("invoice_line", "product"),
}
PHRASES = {          # words requirements_draft has no measure for; each adds roles (matched as whole words)
    "order to cash": (("order to cash", "order-to-cash", "o2c", "order till cash", "order-till-cash"),
                      ("customer", "order", "order_line", "delivery", "invoice", "invoice_line", "receivable")),
    "ledger": (("finance", "general ledger", "ledger", "accounting", "bookkeeping", "vouchers", "voucher", "ekonomi",
                "bokföring", "huvudbok", "verifikationer", "redovisning"), ("ledger",)),
    "pipeline": (("pipeline", "deal", "deals", "opportunity", "opportunities", "won", "affär", "affärer"),
                 ("opportunity", "opportunity_line")),
    "invoice": (("invoice", "invoices", "faktura", "fakturor"), ("invoice", "invoice_line")),
}
SALES_ROLES = ("invoice", "invoice_line", "opportunity", "opportunity_line")
SALES_TRAP = ("\"Sales\" means two things: invoiced amounts in an ERP and won deals or opportunities in a CRM. The plan "
              "lands both and builds them as two measures; it never sums them.")
# requirements_draft's SAP lines for the roles source_plan lands from the SAP pack (its rules RQ-M1 to RQ-X1)
SAP_LINES = (("invoice", "Revenue"), ("order", "Order value"), ("delivery", "Late deliveries"),
             ("receivable", "Unpaid invoices"))
SAP_COVERED = ("invoice", "invoice_line", "order", "order_line", "delivery", "receivable")


# ------------------------------------------------------------------ the cards ------------------------------------
@lru_cache(maxsize=2)
def _all(bank: bool = False) -> tuple[dict, dict]:
    cards = {}
    for p in sorted(CARDS.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if p.stem != "_routes":
            cards[data["card"]] = data
    if bank:                                   # BANK1: the bank cards, with KRUSGRAPH_BANK_FILES only
        from . import bank_files
        cards = dict(sorted({**cards, **bank_files.cards()}.items()))
    return cards, json.loads((CARDS / "_routes.json").read_text(encoding="utf-8"))


def _bank() -> bool:
    from . import bank_files
    return bank_files.on()


def _has() -> dict[str, str]:
    """HAS, and the words of the database cards with KRUSGRAPH_DB_EXPORT on (DBPATH1)."""
    from .source_databases import words
    return words(HAS)


def cards() -> dict[str, dict]:
    """{card id: card}, sorted by id. A copy, so a caller cannot change the cache. SVC1: with KRUSGRAPH_SERVICE_DESKS
    on, the service-desk cards (sources/service/) as well; with it off exactly the cards in sources/. BANK1: with
    KRUSGRAPH_BANK_FILES on, the bank cards (bank_data/cards/) too. SIE1: with KRUSGRAPH_SIE4 on, the sie4 card.
    PEPPOL1: with KRUSGRAPH_PEPPOL on, the Peppol card (sources/peppol/) too. SYSDOC1: a card that names a `switch` is
    left out unless the operator turned that switch on (card_switches.py). REG1: with KRUSGRAPH_REGISTERS on, the
    three register cards (sources/registers/*.json; route I8, the customer loads the file). FNX2: with
    KRUSGRAPH_FORTNOX_PAYMENTS on, the Fortnox card with its suppliers and payments (fortnox_payments.py). CARD2: with
    KRUSGRAPH_SOURCE_CARDS2 on, the cards in sources/cards2/ (source_cards2.py). DBPATH1: with KRUSGRAPH_DB_EXPORT on, the
    database cards in sources/databases/ (source_databases.py)."""
    from . import peppol, reference, service_desks, sie4, source_cards2, source_cards3, source_databases
    from .card_switches import readable
    from .fortnox_payments import extend
    extra = {**service_desks.cards(), **sie4.cards(), **peppol.cards(),
             **(reference.cards() if reference.on() else {}),   # PEPPOL1, REG1: only with their switches
             **source_cards2.cards(),                         # CARD2: only with its switch
             **source_cards3.cards(),                         # SYS5: only with its switch
             **source_databases.cards()}                      # DBPATH1: only with KRUSGRAPH_DB_EXPORT
    base = _all(_bank())[0]
    every = base if not extra else dict(sorted({**base, **extra}.items()))
    return extend(json.loads(json.dumps({k: v for k, v in every.items() if readable(v)})))


def routes() -> dict:
    return json.loads(json.dumps(_all(_bank())[1]))


def problems() -> list[str]:
    """What is wrong with the cards: unknown routes, rules or roles, a fact that is missing or marked read without
    being `unverified` where it has to be, an object with no key or pack table. Empty when the cards are sound."""
    out = []
    rt = routes()
    rules = {r["rule"]: r for r in rt["rules"]}
    from .fortnox_payments import roles as _more_roles
    known_roles = ROLES + _more_roles()        # FNX2: `supplier`, only with KRUSGRAPH_FORTNOX_PAYMENTS on
    for cid, c in cards().items():
        facts = c.get("facts") or {}
        for fid, f in {**facts, **{f"_routes.{k}": v for k, v in rt["facts"].items()}}.items():
            if f.get("read") not in ("learn", "repo", "search_summary", "general", "code", "document", "spec", "source_file") + _extra_reads(c):   # BANK1: code read at a commit; SIE1: a published spec read in a copy; PEPPOL1 spec; REG1: source_file
                out.append(f"{cid}: fact {fid} has no read")
            if f.get("read") in ("search_summary", "general", "third_party_file") and f.get("unverified") is not True:
                out.append(f"{cid}: fact {fid} is read {f['read']} and must be unverified")
            if f.get("read") == "learn" and "learn.microsoft.com" not in str(f.get("url") or ""):
                out.append(f"{cid}: fact {fid} is read on Learn and has no Learn link")
        refs = [o.get("fact") for o in c.get("objects") or [] if not o.get("pack_table")]
        for part in ("routes", "credentials", "limits", "traps", "links"):
            refs += [x.get("fact") for x in c.get(part) or []]
            for x in c.get(part) or []:
                refs += [y.get("fact") for y in x.get("first") or []]
        if c.get("match"):
            refs += [m.get("fact") for m in (c["match"], *c.get("match_also", []))]
        for r in refs:
            if r not in facts:
                out.append(f"{cid}: fact {r!r} is named but not in the card")
        for r in c.get("routes") or []:
            if r["route"] not in ROUTES or r["rule"] not in rules:
                out.append(f"{cid}: route {r['route']} {r['rule']} unknown")
            elif rules[r["rule"]]["route"] != r["route"] and not (r["rule"] == "I3" or r["route"] == "mirroring"):
                out.append(f"{cid}: route {r['route']} under rule {r['rule']}")
            for w in (r.get("requires_said") or []) + (r.get("requires_any") or []) + (r.get("requires_not") or []):
                if w not in _has():
                    out.append(f"{cid}: {w} is not a word of HAS")
        for o in c.get("objects") or []:
            if any(x not in known_roles for x in o.get("covers") or []):
                out.append(f"{cid}: object {o['id']} covers an unknown role")
            if not o.get("pack_table") and not o.get("key") and not o.get("no_key") and not o.get("personal_object"):
                out.append(f"{cid}: object {o['id']} has no key")
            if o.get("pack_table"):
                from . import sap_pack
                if o["pack_table"] not in sap_pack.load(c["pack"])["tables"]:
                    out.append(f"{cid}: {o['pack_table']} is not in the {c['pack']} pack")
    return out


def _extra_reads(c: dict) -> tuple[str, ...]:
    """CARD2: a card of sources/cards2/ may also be read in the vendor's own file or a third party's copy of it."""
    from .source_cards2 import READS
    return READS if str(c.get("card_path") or "").startswith(("sources/cards2/", "sources/cards3/")) else ()


# ------------------------------------------------------------------ reading the need ------------------------------
def _span(text: str, phrase: str) -> int:
    m = re.search(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", text)
    return m.start() if m else -1


def detect(text: str) -> list[str]:
    """The cards the need names, in the order the need names them (an alias as a whole word, longest first)."""
    t = (text or "").lower()
    found: dict[str, int] = {}
    taken: list[tuple[int, int]] = []
    pairs = sorted(((a, cid) for cid, c in cards().items() for a in c["aliases"]), key=lambda x: (-len(x[0]), x[0]))
    for alias, cid in pairs:
        for m in re.finditer(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", t):
            if any(a <= m.start() < b or a < m.end() <= b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            found[cid] = min(found.get(cid, m.start()), m.start())
    return sorted(found, key=lambda c: (found[c], c))


def _without_aliases(text: str) -> str:
    """The need with the systems' names blanked, so "Salesforce" is not read as "sales"."""
    t = (text or "").lower()
    for a in sorted({a for c in cards().values() for a in c["aliases"]}, key=len, reverse=True):
        t = re.sub(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", " ", t)
    return t


def read_need(text: str, systems: int = 1) -> dict:
    """{said, measures, dims, grain, roles, phrases, traps, questions}: what the words of the need ask for."""
    from . import requirements_draft as rq
    rest = _without_aliases(text)
    u = rq.understand(rest)
    roles: set[str] = set()
    phrases = [k for k, (words, _) in PHRASES.items() if any(_span(rest, w) >= 0 for w in words)]
    for k in phrases:
        roles |= set(PHRASES[k][1])
    for m in u["measures"]:
        roles |= set(MEASURE_ROLES.get(m, ()))
    traps, questions = [], []
    if u["sales_word"] and not u["measures"]:
        roles |= set(SALES_ROLES)
        traps.append(SALES_TRAP)
    if "customer" in u["dims"] or (systems > 1 and roles):
        roles.add("customer")
    if "material" in u["dims"]:
        roles.add("product")
    if not roles:
        questions.append("Which number should the data answer (revenue, order value, unpaid invoices, deals, the "
                         "ledger), and per what? Nothing is proposed until the need names one.")
    return {"measures": list(u["measures"]), "dims": list(u["dims"]), "grain": u["grain"], "phrases": phrases,
            "roles": [r for r in ROLES if r in roles], "traps": traps, "questions": questions}


# ------------------------------------------------------------------ objects per system ----------------------------
def _pack(c: dict):
    from . import sap_pack
    return sap_pack.load(c["pack"]) if c.get("pack") else None


def _from_pack(o: dict, pack: dict) -> dict:
    pt = pack["tables"][o["pack_table"]]
    return {"object": o["id"], "what": pt.get("en") or o.get("what") or "", "key": list(pt.get("key") or []),
            "key_from": pack.get("rule") or "pack", "pack_table": o["pack_table"], "covers": list(o.get("covers") or []),
            "change_columns": list(pt.get("delta") or []),
            "personal_columns": [p["column"] for p in pt.get("personal") or []], "unverified": False,
            **({"variant": o["variant"]} if o.get("variant") else {})}


def _from_card(o: dict, c: dict) -> dict:
    f = (c.get("facts") or {}).get(o.get("fact")) or {}
    return {"object": o["id"], "what": o.get("what") or "", "key": list(o.get("key") or []),
            "key_from": "source card" + (" (unverified)" if f.get("unverified") else ""),
            "covers": list(o.get("covers") or []), "change_columns": list(o.get("change_columns") or []),
            "personal_columns": list(o.get("personal_columns") or []), "unverified": bool(f.get("unverified")),
            "fact": o.get("fact"), **({"no_key": o["no_key"]} if o.get("no_key") else {})}


def _sap_lines(roles: list[str], need: dict) -> list[str]:
    per = (" per customer" if "customer" in roles else "") + (f" per {need['grain']}" if need.get("grain") else "")
    return [f"{label}{per}" for role, label in SAP_LINES if role in roles]


def _sap_objects(roles: list[str], need: dict) -> tuple[list[dict], list[dict], list[str]]:
    """source_plan.build on the SAP lines the roles ask for: its required objects, its links and its questions."""
    from . import source_plan
    lines = _sap_lines(roles, need)
    if not lines:
        return [], [], []
    sp = source_plan.build("\n".join(lines))
    objs = []
    for o in sp["objects"]:
        if o["role"] != "required":
            continue
        objs.append({"object": o["id"], "what": o.get("what") or "", "key": list(o["key"]),
                     "key_from": "SAP pack (source_plan)", "pack_table": o["id"], "covers": [],
                     "change_columns": list(o.get("delta_columns") or []),
                     "personal_columns": [p["column"] for p in o.get("personal") or []], "unverified": False,
                     "needed_by": [lines[int(r[1:]) - 1] if r[1:].isdigit() and int(r[1:]) <= len(lines) else r
                                   for r in o.get("needed_by") or []], "columns": list(o.get("columns") or [])})
    links = [{"from": x["from"], "on": x["on"], "to": x["to"], "to_columns": x["to_columns"], "rule": x["rule"]}
             for x in sp.get("links_expected") or []]
    questions = [q["question"] for q in sp.get("questions") or [] if q.get("requirement") is None]
    return objs, links, questions


def _pack_links(pack: dict, chosen: dict[str, str]) -> list[dict]:
    """The pack's relationships between two chosen objects (pack table -> object id), in the pack's order."""
    out, seen = [], set()
    for r in pack.get("relationships") or []:
        if r["source"] in chosen and r["target"] in chosen and r["source"] != r["target"] and r.get("apply", True):
            k = (r["source"], tuple(r["source_cols"]), r["target"])
            if k not in seen:
                seen.add(k)
                out.append({"from": chosen[r["source"]], "on": list(r["source_cols"]), "to": chosen[r["target"]],
                            "to_columns": list(r["target_cols"]), "rule": pack.get("rule") or "pack"})
    return out


def objects(c: dict, roles: list[str], need: dict) -> dict:
    """{objects, left_out, links, questions} of one system for the roles the need asks for."""
    pack = _pack(c)
    out, left, questions = [], [], []
    links: list[dict] = []
    rest = list(roles)
    if c.get("objects_from") == "source_plan":
        objs, links, questions = _sap_objects(roles, need)
        out += objs
        if objs:
            rest = [r for r in roles if r not in SAP_COVERED]
    have = {o["object"] for o in out}
    for o in c.get("objects") or []:
        if o.get("personal_object"):
            left.append({"object": o["id"], "why": "personal data: the need does not read it, so it is not landed"})
            continue
        if o["id"] in have or not set(o.get("covers") or []) & set(rest):
            continue
        out.append(_from_pack(o, pack) if o.get("pack_table") else _from_card(o, c))
        have.add(o["id"])
    if pack is not None:
        chosen = {o["pack_table"]: o["object"] for o in out if o.get("pack_table")}
        links += [x for x in _pack_links(pack, chosen) if x not in links]
    links = [x for x in links if x["from"] in have and x["to"] in have]
    links += [{**x, "rule": "source card" + (" (unverified)" if (c.get("facts") or {}).get(x.get("fact"), {}).get("unverified") else "")}
              for x in c.get("links") or [] if x["from"] in have and x["to"] in have]
    return {"objects": out, "left_out": left, "links": links, "questions": questions}


# ------------------------------------------------------------------ the route -------------------------------------
def _said(has: list[str], cid: str) -> set[str]:
    out = set()
    for h in has or []:
        h = str(h).strip().lower()
        if ":" in h:
            who, word = h.split(":", 1)
            if who == cid:
                out.add(word)
        else:
            out.add(h)
    return out


def _fits(r: dict, said: set[str]) -> str | None:
    """None when the route fits what the customer said; else what it needs said."""
    need = [w for w in r.get("requires_said") or [] if w not in said]
    if need:
        return "needs you to say: " + ", ".join(_has()[w] for w in need)
    if r.get("requires_any") and not set(r["requires_any"]) & said:
        return "needs you to say one of: " + "; ".join(_has()[w] for w in r["requires_any"])
    hit = [w for w in r.get("requires_not") or [] if w in said]
    if hit:
        return "does not fit: " + ", ".join(_has()[w] for w in hit)
    return None


def route(c: dict, said: set[str], landed: bool) -> dict:
    """The route of one system by the rules I1-I8 (the first that fits wins), with the alternatives and why not."""
    rt = routes()
    rules = {r["rule"]: r for r in rt["rules"]}
    cands = list(c.get("routes") or [])
    if not any(r["rule"] == "I2" for r in cands):
        cands.append({"route": "shortcut", "rule": "I2", "status": "listed", "requires_any": ["delta_in_storage"],
                      "what": "A shortcut to where the data already lies as Delta or Parquet", "fact": "shortcut"})
    if not any(r["rule"] == "I8" for r in cands):
        cands.append({"route": "file_export", "rule": "I8", "status": "listed",
                      "what": "A file export for a first try, uploaded or put in a lakehouse's Files", "fact": "file_export"})
    cands.sort(key=lambda r: RULE_ORDER.index(r["rule"]))
    if landed:
        chosen, why_not = {"route": "none", "rule": "I1", "status": "listed", "what": "Already in the workspace",
                           "fact": "workspace"}, {}
    else:
        why_not = {id(r): _fits(r, said) for r in cands}
        chosen = next(r for r in cands if why_not[id(r)] is None)
    g = rt["routes"][chosen["route"]]
    first = [{"what": x["what"], "who": x.get("who") or "", "fact": x.get("fact")} for x in chosen.get("first") or []]
    first += [{"what": x["what"], "who": "", "fact": x.get("fact")} for x in g.get("first") or []
              if chosen["route"] != "shortcut" or chosen.get("first") is None]
    out = {"rule": chosen["rule"], "route": chosen["route"], "label": g["label"], "what": chosen["what"],
           "status": chosen.get("status") or "listed",
           "why": f"{chosen['rule']}: {rules[chosen['rule']]['when']}", "first": first,
           "who_does_what": list(g.get("who") or []),
           "cost_notes": list(g.get("cost_notes") or []) + list(chosen.get("cost_notes") or []) + list(c.get("cost_notes") or []),
           "fact": chosen.get("fact")}
    if g.get("options"):
        opts = list(g["options"])
        if "data_movement_tool" in said:
            opts = [opts[1], opts[0]] + opts[2:]
        out["options"] = opts
    alts = []
    for r in cands:
        if r is chosen or landed and r["rule"] == "I8":
            continue
        reason = why_not.get(id(r)) if not landed else "the objects are already in the workspace (I1)"
        if reason is None:
            reason = f"a rule before it fits ({chosen['rule']})" if RULE_ORDER.index(r["rule"]) > RULE_ORDER.index(chosen["rule"]) else "fits"
        alts.append({"rule": r["rule"], "route": r["route"], "what": r["what"], "status": r.get("status") or "listed",
                     "why_not": reason})
    out["alternatives"] = alts
    return out


# ------------------------------------------------------------------ the systems together ---------------------------
def _side(cid: str, c: dict) -> dict | None:
    """A cross_match side from the card: its customer master's table and columns, by the names the card gives."""
    from . import combine, cross_match
    m = c.get("match")
    if c.get("match_master"):
        mm = next(x for x in cross_match.MASTERS if x["system"] == c["match_master"])
        m = {"table": mm["table"], "key": list(mm["key"]), "number": mm["number"],
             "name_column": None if "." in mm["name_column"] else mm["name_column"],
             "identifier_columns": list(c.get("match_columns") or []), "domain_columns": list(mm["domain"])}
    if not m:
        return None
    cols = []
    for x in [*m["key"], m["number"], m.get("name_column"), *m.get("identifier_columns", []), *m.get("domain_columns", []),
              *m.get("declared_columns", [])]:
        if x and x not in cols:
            cols.append(x)
    t = m["table"]
    words = sorted({w for a in c["aliases"] for w in combine._words(a) if len(w) >= 2} | {cid.split("_")[0]})
    return {"schema": cid, "system": c["system"], "system_name": c["system"], "table": t, "lines": [],
            "key": list(m["key"]), "number": m["number"], "name": ("t", m["name_column"], t) if m.get("name_column") else None,
            "parent": None, "domain": [("t", d, t) for d in m.get("domain_columns", [])],
            "identifiers": [("t", x, t, k) for x in m.get("identifier_columns", []) if (k := cross_match.identifier_of(x))],
            "facts": [], "words": words, "columns": cols, "types": {x: "nvarchar" for x in cols},
            **({"declared": list(m["declared_columns"])} if m.get("declared_columns") else {})}   # SVC1: Zendesk external_id


def shorten(plan: dict, limit: int) -> dict:
    """E2E1: a plan too long for one answer without its longest drafts, so every system, route and object stays: first
    the payment view's SQL, then the notebook drafts. Each draft taken out says so in its place. Before this the answer was
    cut to its first list item, which for a bank file, an e-invoice and an accounting file together left one system."""
    import json
    size = lambda p: len(json.dumps(p, indent=2, ensure_ascii=False))
    why = "Left out of this answer, which would be too long with it. "
    out = {**plan, "systems": [dict(s) for s in plan.get("systems", [])]}
    view = (out.get("payment_references") or {}).get("gold_view_draft")
    if view and size(out) > limit:
        out["payment_references"] = {**out["payment_references"], "gold_view_draft": {
            **{k: v for k, v in view.items() if k not in ("sql", "maybe_read_twice")}, "sql": why + "docs/PAYMENT-REFERENCES.md says how to write it."}}
    if size(out) > limit:
        for s in out["systems"]:
            if s.get("notebook_draft"):
                s["notebook_draft"] = why + f"Ask for {s['system']} alone to get it."
    if size(out) > limit:                                              # what is not read at the source stays under `unverified`
        for s in out["systems"]:
            s["facts"] = why + f"Ask for {s['system']} alone to get the {len(s['facts'])} facts with their pages."
    return out


def cross_system(ids: list[str], cs: dict[str, dict]) -> dict | None:
    """The same customer in the systems: cross_match's candidates (M0, M1, M2, M5, M6) on the cards' column names."""
    from . import cross_match, plan_matches
    sides = {cid: s for cid in ids if (s := _side(cid, cs[cid])) is not None}
    if len(ids) < 2:
        return None
    out = {"rules": "cross_match M0-M6, on the column names the source cards give; nothing is counted before landing",
           "after_landing": (plan_matches.AFTER_LANDING[plan_matches.on()] + " A key candidate (M0-M2) is offered "
                             "for a person to accept only when its values are found; M5 and M6 always go to a person."),
           "without_a_customer_master": [cs[c]["system"] for c in ids if c not in sides], "candidates": [],
           "questions": []}
    if len(sides) >= 2:
        for x in cross_match.candidates(None, sides):
            t = x["to"]["schema"]
            if x["class"] == "key" and (cs[t].get("match") or {}).get("number_is_row_id") \
                    and x["to"]["column"] == sides[t]["number"]:
                continue                       # a system's own row id is no customer number another system holds
            out["candidates"].append({"rule": x["rule"], "rule_name": x["rule_name"], "class": x["class"],
                                      "from": f"{x['from']['system']}: {x['from']['table']}.{x['from']['column']}",
                                      "to": f"{x['to']['system']}: {x['to']['table']}.{x['to']['column']}",
                                      "why": x["why"], "compared_after": cross_match.NORM_WORDS[x["norm"]]})
    if not any(x["class"] == "key" for x in out["candidates"]):
        out["questions"].append("No key candidate by name: which field holds the same customer number or organisation "
                                "number in both systems? Name and web site candidates need a person's review.")
    for cid in ids:
        out["questions"] += [q["ask"] for q in cs[cid].get("questions") or [] if q.get("when_matching")]
    return out


# ------------------------------------------------------------------ the plan --------------------------------------
def _facts(c: dict, refs: set) -> dict:
    rt = routes()["facts"]
    out = {}
    for r in sorted(x for x in refs if x):
        f = (c.get("facts") or {}).get(r) or rt.get(r)
        if f:
            out[r] = {k: f[k] for k in ("says", "url", "read", "unverified") if k in f}
    return out


def _table_list(objs: list[dict]) -> dict:
    from . import source_landing
    rows = []
    for o in objs:
        so = {"id": o["object"], "role": "required", "key": o["key"], "columns": list(o.get("columns") or []),
              "delta_columns": o["change_columns"], "personal": [{"column": p, "rule": "named in the pack or card"}
                                                                for p in o["personal_columns"]],
              "load": "initial_and_delta" if o["change_columns"] else "initial", "status": "missing",
              "needed_by": list(o.get("needed_by") or o["covers"]),
              **({"key_note": "unverified: read the key on the vendor's page first"} if o.get("unverified") else {}),
              **({"key_note": o["no_key"]} if o.get("no_key") else {})}
        rows.append(source_landing._table(so))
    return {"format": source_landing.TABLE_LIST_FORMAT, "state": source_landing.STATE, "tables": rows,
            "note": ("keyColumns is what the table's _metadata.json holds in an open mirroring landing zone; a tool or "
                     "notebook takes the same list. Personal-data columns are listed so they can be left out.")}


def _questions(c: dict, said: set[str], roles: list[str]) -> list[str]:
    out = []
    for q in c.get("questions") or []:
        if q.get("when_matching"):
            continue
        if q.get("always") or (q.get("unless") and not set(q["unless"]) & said) or q.get("when_role") in roles:
            out.append(q["ask"])
    return out


def _system(cid: str, c: dict, need: dict, said: set[str], landed: bool) -> dict:
    got = objects(c, need["roles"], need)
    r = route(c, said, landed)
    refs = {r.get("fact")} | {x.get("fact") for x in r["first"]}
    refs |= {o.get("fact") for o in got["objects"]}
    for part in ("credentials", "limits", "traps"):
        refs |= {x.get("fact") for x in c.get(part) or []}
    facts = _facts(c, refs)
    folder = {"service_desks": "service/", "peppol": "peppol/"}.get(c.get("masters_from"), "")   # SVC1, PEPPOL1
    s = {"card": c.get("card_path") or f"sources/{folder}{cid}.json", "id": cid, "system": c["system"], "category": c["category"],
         "pack": c.get("pack"), "objects": got["objects"], "left_out": got["left_out"], "links": got["links"],
         "route": r,
         "credentials": [{**{k: x[k] for k in ("what", "who", "where")}, "to_krusgraph": "never",
                          "unverified": bool(facts.get(x.get("fact"), {}).get("unverified"))}
                         for x in (c.get("credentials") or []) if r["route"] != "none"],
         "limits": [{"what": x["what"], "unverified": bool(facts.get(x.get("fact"), {}).get("unverified"))}
                    for x in c.get("limits") or []],
         "traps": [{"what": x["what"], "unverified": bool(facts.get(x.get("fact"), {}).get("unverified"))}
                   for x in c.get("traps") or []],
         "questions": got["questions"] + _questions(c, said, need["roles"]), "facts": facts}
    if c.get("generic"):
        s["objects_note"] = ("This card has no fixed object list: name the tables or files the need reads. After "
                             "landing, plan_backend infers their keys and links from the names (K0-K5, R0-R4).")
    elif not got["objects"] and need["roles"]:
        s["objects_note"] = "No object of this system covers what the need asks for; it can be left out of the plan."
    if got["objects"] and r["route"] != "none":
        s["table_list"] = _table_list(got["objects"])
    if c.get("pack") == "bank_files":          # BANK1: the files are flattened by a notebook draft in the customer's Fabric
        from . import bank_files
        s["notebook_draft"] = bank_files.notebook_draft()
    if c.get("masters_from") == "peppol":       # PEPPOL1: the files are flattened by a notebook draft in the customer's Fabric
        from . import peppol
        s["notebook_draft"] = peppol.notebook_draft()
    if c.get("pack") == "sie4":                # SIE1: the files are read into tables by a notebook draft in the customer's Fabric
        from . import sie4
        s["card"] = "sie_data/cards/sie4.json"
        s["notebook_draft"] = sie4.notebook_summary()
    return s


def build(need, systems=None, has=None, landed=None) -> dict:
    """The ingest plan for a need (one sentence or a list) and the systems it names (or `systems`, card ids or names).
    `has`: words of HAS the customer said ("sap_datasphere", or "<card>:<word>" for one system). `landed`: systems
    already in the workspace (rule I1). Deterministic: the same input, the same plan."""
    text = str(need or "")[:MAX_NEED_CHARS]
    every = cards()
    ids: list[str] = []
    unknown: list[str] = []
    for s in systems or []:
        hit = (str(s).strip().lower() if str(s).strip().lower() in every else None) or next(iter(detect(str(s))), None)
        if hit and hit not in ids:
            ids.append(hit)
        elif not hit:
            unknown.append(str(s))
    if not systems:
        ids = detect(text)
    over = ids[MAX_SYSTEMS:]                                           # E2E1: said, never cut in silence
    ids = ids[:MAX_SYSTEMS]
    landed_ids = set()
    for s in landed or []:
        hit = str(s).strip().lower() if str(s).strip().lower() in every else next(iter(detect(str(s))), None)
        if hit:
            landed_ids.add(hit)
    n = read_need(text, len(ids))
    out = {"ingest_plan_version": VERSION, "kind": "draft", "need": {"text": text, **n},
           "said": sorted({h for h in (str(x).strip().lower() for x in has or []) if h.split(":")[-1] in _has()}),
           "systems": [], "cross_system": None, "never": NEVER, "approval": APPROVAL}
    questions = list(n["questions"])
    if unknown:
        questions.append("No source card for: " + ", ".join(unknown) + ". Cards exist for: "
                         + ", ".join(every[c]["system"] for c in sorted(every)) + ".")
    if not ids:
        questions.append("Which systems hold the data? Name them (for example SAP, Salesforce, HubSpot, Fortnox, "
                         "Business Central, Dataverse, Finance and Supply Chain, SQL Server or files).")
    if over:
        out["systems_left_out"] = [every[c]["system"] for c in over]
        questions.append(f"A plan covers {MAX_SYSTEMS} systems. Left out: {', '.join(out['systems_left_out'])}. Ask for them in a "
                         "second plan, and name one system from this plan in it to see the same customer across both.")
    for cid in ids:
        out["systems"].append(_system(cid, every[cid], n, _said(has, cid), cid in landed_ids))
    out["cross_system"] = cross_system(ids, every)
    out["questions"] = questions
    out["unverified"] = sorted({f"{s['system']}: {f['says']}" for s in out["systems"] for f in s["facts"].values()
                                if f.get("unverified")})
    schemas = [s["id"] for s in out["systems"] if s["objects"] or s.get("objects_note", "").startswith("This card")]
    after = []
    if schemas:
        after.append("plan_backend on the landed tables, one schema per system (" + ", ".join(schemas) + ")"
                     + (", read together as one plan" if len(schemas) > 1 else ""))
        after.append("validate_plan: each key and link counted on the rows")
        if len(schemas) > 1:
            after.append("the customer candidates above, counted on the rows before a person accepts one")
    out["dry_run"] = {"would_create": [], "said": ("Krusgraph would create nothing: this is a draft. No connection, "
                                                   "shortcut, mirrored database, Copy job, dataflow or notebook is "
                                                   "created, and no new permission is asked for."),
                      "after_landing": after}
    from . import payment_refs                 # PAYREF1: payments to invoices, only with KRUSGRAPH_PAYMENT_REFS and a bank card
    return payment_refs.extend_plan(out)


def dumps(plan: dict) -> str:
    """The file: sorted keys, two spaces, a final newline. The same plan gives the same bytes."""
    return json.dumps(plan, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ------------------------------------------------------------------ the tool (KRUSGRAPH_INGEST_PLAN) --------------
FLAG = "KRUSGRAPH_INGEST_PLAN"          # the tool is registered only when the operator sets it (off by default)
_ON = {"1", "true", "yes", "on"}


def on(environ=None) -> bool:
    """KRUSGRAPH_INGEST_PLAN: register ingest_plan_draft. Read at import."""
    import os
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON
