"""SRC1 (20 November 2026): the public pages /sources, /sources/salesforce and /sources/dynamics365. SYS1 (21 December
2026): /sources/sap and /sources/m3, a nav of all system pages on each, and an "Across systems" section per system.

Which raw tables Krusgraph knows for SAP, Salesforce and Dynamics 365 (Dataverse and Business Central), how they reach
Fabric, and which data products the engine proposes from them. Nothing here is a hand-typed list of tables:

- the tables, their level, plain-word title and key, the applied relationships and the traps are read from each pack's
  manifest (fabric_backend/packs/<pack>/manifest.yaml, regenerated from the module files by pack_manifest);
- the data products are what the engine computes on each pack's synthetic demo, now: domains.draft on sap_demo's
  full set (sap_demo.tables(full=True): the 17 order-to-cash tables and 28 of procure to pay, finance and pricing; SAPD1),
  salesforce_demo.report() and dynamics_demo.products(). tests/test_src1_sources_page.py compares them with the outputs
  the other tests pin (tests/golden/pk2_dynamics_products.json, the generated section of docs/SALESFORCE.md and
  tests/test_domains.py for SAP);
- the routes into Fabric are hand-kept (they are not in the manifests), each naming the manifest sources it rests on,
  with the status the docs give it (docs/SAP.md, docs/SAP-CDS.md, docs/SALESFORCE.md, docs/DYNAMICS365.md). The test
  checks that every source it names exists and was opened.

Hand-written here, and checked by the tests to match the engine: the question each proposed data product answers.

SYS1. /sources/sap takes the SAP section that /sources carried (#sap), in the same generated style as the other two; /sap
stays the keys-and-film page it links to (n242 holds its film). /sources/m3 is a page for a system with no pack: what
exists is read from the code (cross_match.MASTERS, multi_system_demo, infer.plan on its M3 schema); what the design
(docs/M3-PACK-DESIGN.md, round XSYS1) proposes is hand-kept in M3_PROPOSED, labelled proposed, and checked by
tests/test_sys1_system_pages.py. "Across systems" is generated from cross_match (masters, rules M0-M2 and the counts on
the synthetic four-system demo), data_products/mapping.yaml with combine.CONCEPTS (gold.xref_customer, xref_product)
and cross_links' constants (X2-X4). SITE2: the document links D0 and D1 (rounds DL1 and DL2) are read from
document_links (its document headers, D1 fields, bar and model note) and its counts on the same demo, labelled built on
synthetic data only.

SYSMAT1 (21 December 2026): each system page opens with "What is built and what is missing" (status_rows): the pack and
its counts from the manifest and module files, sap_pack.match on the pack's demo, the document links from document_links
and its counts on the multi-system demo, the bridge side in the model, the demo's schemas, and that nothing was checked
against a customer system. tests/test_sysmat1_system_status.py recomputes every cell; /sources links to each table.
"""
from __future__ import annotations

import html
from functools import lru_cache
from pathlib import Path

from . import pack_manifest

PACKS = Path(__file__).resolve().parent / "packs"

# The sentences the page must carry (the founder, 20 November 2026). tests/test_src1_sources_page.py looks for each.
HONESTY = (
    "The packs are built from public documentation.",
    "The data products shown are what the engine proposes on synthetic demo data.",
    "Nothing has been verified against a customer's SAP, Salesforce, Dynamics 365 or Infor M3 system yet.",
)
# SYS1: the pages name Infor M3 (the nav, the M3 page) and Oracle E-Business Suite (a customer master in cross_match)
INDEPENDENT = ("Krusgraph is independent and is not affiliated with SAP, Salesforce, Microsoft, Infor or Oracle; the product "
               "names are used only as names.")
M3_HONESTY = (
    "There is no Infor M3 pack yet: this page is a design (docs/M3-PACK-DESIGN.md) beside what the code already has.",
    "The M3 tables marked proposed are from general knowledge and were not checked against Infor's documentation or an M3 system.",
)

LEVELS = {"header": "document header", "item": "document line", "schedule_line": "schedule line", "master": "master data",
          "organization": "organisation", "partner": "partner roles", "status": "status", "text": "text",
          "document_flow": "document flow"}

# key, display name, the pack, the page with the details, the demo module and the mascot's role (Onto says the numbers)
SOURCES = (
    {"key": "sap", "name": "SAP", "pack": "sap", "page": "/sources/sap", "keys_page": "/sap", "demo": "sap_demo",
     "demo_kwargs": {"full": True}},
    {"key": "salesforce", "name": "Salesforce", "pack": "salesforce", "page": "/sources/salesforce", "demo": "salesforce_demo"},
    {"key": "dynamics365", "name": "Dynamics 365", "pack": "dynamics365", "page": "/sources/dynamics365", "demo": "dynamics_demo"},
)

# How the data reaches Fabric. Status words: "read" (the page was opened and says this), "unverified" (no page read
# says it), "not read by the pack". `sources` are manifest source ids; the test checks each exists and was opened.
ROUTES = {
    "sap": [
        {"route": "Fabric mirroring of SAP, through an SAP Datasphere replication flow",
         "lands": "A mirrored database, merged from the files the replication flow writes; sources S/4HANA, ECC, BW/4HANA, BW.",
         "status": "read", "note": "Microsoft's pages name no tables: how tables and columns are named in OneLake is unverified.",
         "sources": ["ms_fabric_mirroring_sap", "cds_ms_mirroring_sap"]},
        {"route": "Copy job in Fabric Data Factory, reading what a Datasphere replication flow landed",
         "lands": "Tables in a lakehouse, with inserts, updates and deletions.",
         "status": "read", "note": "The same naming question as mirroring: unverified.", "sources": ["cds_ms_mirroring_sap"]},
        {"route": "SAP Table and SAP HANA connectors in Data Factory",
         "lands": "Tables with the technical names and the client column.",
         "status": "read", "note": "The connector overview lists no SAP CDC connector for Fabric.", "sources": ["ms_fabric_connectors"]},
        {"route": "Released CDS views of S/4HANA, through a replication flow",
         "lands": "Tables named after the views, columns after the view's fields, no client column.",
         "status": "unverified", "note": "Which views a flow can read was read in SAP Datasphere's documentation; the landed names were not seen.",
         "sources": ["sap_datasphere_replication"]},
    ],
    "salesforce": [
        {"route": "Copy job with the Salesforce objects connector",
         "lands": "One table per object (Account, OpportunityLineItem), the field API names as columns.",
         "status": "read", "note": "That the tables are named after the objects is our reading of two pages together: unverified until seen in a workspace.",
         "sources": ["ms_sf_objects_connector", "ms_copy_job_create", "ms_sf_copy_activity"]},
        {"route": "Dataflow Gen2 with the Salesforce Objects connector",
         "lands": "A table per query, named after the query.",
         "status": "unverified", "note": "The query names and the relationship columns Power Query adds were not seen.",
         "sources": ["ms_pq_salesforce_objects", "ms_dataflow_destinations"]},
        {"route": "Database mirroring",
         "lands": "Not available: the mirroring overview lists no Salesforce source.",
         "status": "read", "note": "", "sources": ["ms_mirroring_overview"]},
        {"route": "Open mirroring tools from other vendors",
         "lands": "What each tool writes into an open mirrored database.",
         "status": "unverified", "note": "Their table and column naming is theirs.", "sources": ["ms_open_mirroring_partners"]},
    ],
    "dynamics365": [
        {"route": "Dataverse: Link to Microsoft Fabric",
         "lands": "Tables by logical name (salesorderdetail) in a lakehouse, with system columns such as IsDelete and SinkModifiedOn.",
         "status": "read", "note": "That every lookup column keeps its logical name in the lakehouse: unverified.",
         "sources": ["fabric_link", "fabric_link_platform", "synapse_link_columns"]},
        {"route": "Business Central: Fabric mirroring (preview)",
         "lands": "An open mirrored database.",
         "status": "not read by the pack", "note": "Table and column naming and the company column are not documented on the pages read.",
         "sources": ["bc_fabric_mirroring"]},
        {"route": "Business Central: bc2adls export (archived, unsupported)",
         "lands": "Tables named <Table>-<id> (SalesHeader-36), columns <Field>-<id>, a $Company column.",
         "status": "read", "note": "Read in its source code.", "sources": ["bc2adls"]},
        {"route": "Business Central: a copy of the SQL database (on premises)",
         "lands": "One table per company: <company>$<table>$<app id>.",
         "status": "read", "note": "", "sources": ["bc_sql_names"]},
    ],
}

# The question each proposed data product answers, keyed by the name the engine gives it. The test fails when the engine
# proposes a product without a question here, or a question names a product the engine no longer proposes.
QUESTIONS = {
    "sap": {
        "procure-to-pay": "What did we request, order, receive and get invoiced, per supplier and material?",
        "order-to-cash": "What did we sell, deliver and invoice, per customer and per month?",
        "finance": "What was posted to which account, cost center and profit center, per company code and ledger?",
        "customer master": "Who is the customer, where are they, and whom do we talk to there?",
        "pricing": "Which prices and conditions made up a document's value, and which price record was used?",
    },
    "salesforce": {
        "marketing": "Which campaigns bring leads, and which leads become customers?",
        "sales": "What is in the pipeline, what was won, and what was ordered or put under contract?",
        "sales and product catalog": "Which products, at which price, are on our opportunities, quotes and orders?",
        "activities and customers": "What happens around each customer: contacts, assets, cases and activities?",
    },
    "dynamics365": {
        "lead_to_cash": "From lead to invoice: what was quoted, ordered and invoiced, per account?",
        "order_to_cash": "What did we sell and invoice in Business Central, and what is still open per customer?",
        "customer_360": "What do we know about one account: contacts, activities, opportunities, orders, invoices and cases?",
        "service_cases": "How many cases per account and product, and who handles them?",
    },
}

CROSS_NOT_BUILT = ("Not built: one plan across several lakehouses, warehouses or databases (a design note only), and any pack "
                   "that links SAP, Salesforce and Dynamics 365 records to each other, such as the same customer in SAP and in Salesforce.")
CROSS_SHORTCUTS = ("Several sources in one lakehouse work today: OneLake shortcuts are listed by its SQL "
                   "analytics endpoint like its own tables, so they are planned, checked and joined as one source.")


@lru_cache(maxsize=None)
def manifest(pack: str) -> dict:
    # SRC3: read without PyYAML, which the server image does not install (it is in the test extra only)
    return pack_manifest.load(pack)


def _entities(pack: str) -> dict[str, dict]:
    return {e["name"]: e for e in manifest(pack)["entities"]}


def _source_ids(pack: str) -> dict[str, dict]:
    return {s["id"]: s for s in manifest(pack)["sources"]}


@lru_cache(maxsize=None)
def _api_names() -> dict[str, str]:
    """Salesforce objects by their API name (Account, OpportunityLineItem), as the demo lands them."""
    from . import salesforce_demo, sap_pack
    return {sap_pack.pack_table(n, "salesforce"): n for n in salesforce_demo.tables()}


def display_name(pack: str, name: str) -> str:
    """How a pack table is shown: SAP by its table name, Salesforce by its API name, Dataverse by its logical name,
    Business Central by its plain name and number ("Sales Header (36)")."""
    e = _entities(pack)[name]
    if pack == "salesforce":
        return _api_names().get(name, name)
    if pack == "dynamics365":
        return e["title"].split(":")[0] if e["module"] == "business_central" else name.lower()
    return name


def module_name(mid: str) -> str:
    """accounting_document -> accounting document; cds_order_to_cash -> CDS views, order to cash."""
    words = mid.replace("_", " ")
    return "CDS views, " + words[4:] if mid.startswith("cds_") else words


def _table(e: dict) -> dict:
    return {"name": e["name"], "level": LEVELS.get(e.get("level", ""), e.get("level", "")), "title": e.get("title", ""),
            "key": list(e.get("key", [])), "variants": list(e.get("variants", []))}


def modules(pack: str) -> list[dict]:
    """Per module of a pack: its title, tables (level, plain-word title, key), the applied relationships between two
    different tables and the traps by title. All read from the manifest."""
    m = manifest(pack)
    out = []
    for mod in m["modules"]:
        mid = mod["module"]
        tables = [_table(e) for e in m["entities"] if e.get("module") == mid]
        seen, rels = set(), []
        for r in m["candidate_relationships"]:
            if r.get("module") != mid or not r.get("applied"):
                continue
            a, b = r["from"].split(".")[0], r["to"].split(".")[0]
            if a == b or (a, b) in seen:
                continue
            seen.add((a, b))
            rels.append({"from": a, "to": b, "role": (r.get("role") or "").replace("_", " ")})
        traps = [{"title": t["title"]} for t in m["traps"] if t.get("module") == mid]
        out.append({"module": mid, "title": mod["title"], "tables": tables, "relationships": rels, "traps": traps})
    return out


def sources_read(pack: str) -> tuple[int, int]:
    """(opened, not opened) among the public sources the pack cites."""
    v = [bool(s.get("verified")) for s in manifest(pack)["sources"]]
    return sum(v), len(v) - sum(v)


# ---------------------------------------------------------------- the data products, from the engine

@lru_cache(maxsize=None)
def products(key: str) -> tuple[dict, ...]:
    """The data products the engine proposes on the source's synthetic demo, computed now. Each: name (the engine's),
    title, tables (pack table names, in the demo's order), question."""
    from . import sap_pack
    q = QUESTIONS[key]
    if key == "sap":
        from . import domains, evidence, sap_demo
        from .infer import plan
        schema, execute = sap_demo.sqlite(full=True)
        p = plan(schema)
        d = domains.draft(p, "sap", "sap demo", validation=evidence.validate(p, execute, max_items=200))
        found = [(x["name"], x["name"], sorted(x["tables"])) for x in d["domains"]]
    elif key == "salesforce":
        from . import salesforce_demo
        found = [(x["name"], x["name"], x["tables"]) for x in salesforce_demo.report()["domains"]]
    else:
        from . import dynamics_demo
        got = dynamics_demo.products()
        found = [(pid, got[pid]["title"], dynamics_demo.PRODUCTS[pid]["tables"]) for pid in got]
    pack = next(s["pack"] for s in SOURCES if s["key"] == key)
    return tuple({"name": name, "title": title, "tables": [sap_pack.pack_table(t, pack) or t for t in tables],
                  "question": q.get(name, "")} for name, title, tables in found)


@lru_cache(maxsize=None)
def demo_tables(key: str) -> int:
    from importlib import import_module
    s = next(s for s in SOURCES if s["key"] == key)
    return len(import_module(f"fabric_backend.{s['demo']}").tables(**s.get("demo_kwargs", {})))


def summary() -> list[dict]:
    """One row per source for the overview: the numbers Onto says and the table source -> raw tables -> data products."""
    out = []
    for s in SOURCES:
        m = manifest(s["pack"])
        opened, not_opened = sources_read(s["pack"])
        out.append({**s, "tables": len(m["entities"]), "modules": len(m["modules"]),
                    "relationships": sum(1 for r in m["candidate_relationships"] if r.get("applied")),
                    "traps": len(m["traps"]), "demo_tables": demo_tables(s["key"]), "products": list(products(s["key"])),
                    "sources_opened": opened, "sources_not_opened": not_opened, "review_status": m.get("review_status", ""),
                    "version": m.get("version", "")})
    return out


def cross_source() -> dict:
    """What exists across sources today: the younium_salesforce pack's one link between the systems (from its manifest)."""
    m = manifest("younium_salesforce")
    link = next(r for r in m["candidate_relationships"] if r.get("applied") and r["from"].endswith("EXTERNAL_CRM_ID"))
    younium = [s for s in m["sources"] if s["id"].startswith("younium")]
    return {"from": link["from"], "to": link["to"], "younium_sources": len(younium),
            "younium_opened": sum(1 for s in younium if s.get("verified")),
            "trap": next(t["title"] for t in m["traps"] if t["name"] == "salesforce_id_length")}


# ---------------------------------------------------------------- HTML

e = html.escape


def _code(pack: str, name: str) -> str:
    """A table on the page: the name shown, and the manifest's name in data-pack-table (the test reads it)."""
    title = _entities(pack)[name].get("title", "")
    return f'<code data-pack="{e(pack)}" data-pack-table="{e(name)}" title="{e(title)}">{e(display_name(pack, name))}</code>'


def _wrap(head: tuple[str, ...], rows: list[list[str]], label: str, avoid: bool = True) -> str:
    """A table that stacks into labelled blocks on a phone (each cell carries its column's name in data-label). SRC2:
    data-kgc-avoid makes the "Try a demo" button step aside while it would cover the table (site.js); a table inside a
    module's <details> leaves that to the <details>, since Chrome reports boxes for the content of a closed one."""
    body = "".join("<tr>" + "".join((f'<th scope="row" data-label="{e(head[i])}">{c}</th>' if i == 0 else
                                     f'<td data-label="{e(head[i])}">{c}</td>') for i, c in enumerate(r)) + "</tr>" for r in rows)
    return (f'<div class="table-wrap src-stack"{" data-kgc-avoid" if avoid else ""} role="region" aria-label="{e(label)}"><table><thead><tr>'
            + "".join(f'<th scope="col">{h}</th>' for h in head) + f"</tr></thead><tbody>{body}</tbody></table></div>")


def products_html(key: str) -> str:
    pack = next(s["pack"] for s in SOURCES if s["key"] == key)
    rows = [[e(p["title"]), " ".join(_code(pack, t) for t in p["tables"]), e(p["question"])] for p in products(key)]
    return _wrap(("Data product", "Tables it uses", "The question it answers"), rows, "Data products the engine proposes")


def routes_html(key: str) -> str:
    pack = next(s["pack"] for s in SOURCES if s["key"] == key)
    src = _source_ids(pack)
    word = {"read": "Read in the documentation", "unverified": "Unverified", "not read by the pack": "Not read by the pack yet"}
    rows = []
    for r in ROUTES[key]:
        cited = [i for i in r["sources"] if src[i].get("url")]
        links = ", ".join(f'<a href="{e(src[i]["url"])}" target="_blank" rel="noopener" title="{e(src[i]["title"])}">'
                          f'{e(src[i].get("publisher", "source"))}{" " + str(n) if len(cited) > 1 else ""}</a>' for n, i in enumerate(cited, 1))
        rows.append([e(r["route"]), e(r["lands"]), f'<span class="pill src-{r["status"].split()[0]}">{word[r["status"]]}</span> {e(r["note"])}', links])
    return _wrap(("Route", "What lands in Fabric", "Status", "Source"), rows, "How the data reaches Fabric")


def tables_html(key: str) -> str:
    pack = next(s["pack"] for s in SOURCES if s["key"] == key)
    out = []
    for i, mod in enumerate(modules(pack)):
        rows = [[_code(pack, t["name"]), e(t["title"]), e(t["level"]), ", ".join(f"<code>{e(k)}</code>" for k in t["key"])]
                for t in mod["tables"]]
        rels = "".join(f'<li>{_code(pack, r["from"])} → {_code(pack, r["to"])}{" (" + e(r["role"]) + ")" if r["role"] else ""}</li>'
                       for r in mod["relationships"])
        traps = "".join(f'<li>{e(t["title"])}</li>' for t in mod["traps"])
        out.append(
            f'<details class="src-mod" data-kgc-avoid{" open" if i == 0 else ""}><summary><span class="src-mod-t">{e(mod["title"])}</span> '
            f'<span class="pill">{len(mod["tables"])} tables</span></summary>'
            + _wrap(("Table", "In plain words", "Level", "Key"), rows, "Tables of " + mod["module"], avoid=False)
            + (f'<h3>Main links ({len(mod["relationships"])} applied)</h3><ul class="src-rels">{rels}</ul>' if rels else "")
            + (f'<h3>Traps</h3><ul class="src-traps">{traps}</ul>' if traps else "")
            + "</details>")
    return "".join(out)


def honesty_html(key: str | None = None, lead: bool = True) -> str:
    """HC2: lead=False leaves out the three HONESTY sentences where the same page already opens with them (/sources)."""
    items = list(HONESTY) if lead else []
    for s in summary():
        if key and s["key"] != key:
            continue
        items.append(f'{s["name"]}: {s["sources_opened"]} of {s["sources_opened"] + s["sources_not_opened"]} public sources the pack cites '
                     f'were opened when it was written. {VERIFIED[s["key"]]}')
    items.append(INDEPENDENT)
    return '<ul class="src-honest">' + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"


# What each source's docs say is verified (docs/SAP.md "Sources, and what is verified", docs/SALESFORCE.md "Verified,
# and what is not", docs/DYNAMICS365.md "Sources, and what is verified").
VERIFIED = {
    "sap": ("The SAP Help pages were not opened (outside the session's network) and are to be re-checked; verified against "
            "data: nothing yet. Tried on synthetic SAP-shaped tables only, never on an SAP system."),
    "salesforce": ("Salesforce's Object Reference and Field Reference were read for all 21 objects on 17 November 2026; one "
                   "Help article on queues could not be read. No org was read: that the pack is right about a real org is not verified."),
    "dynamics365": ("The Microsoft Learn pages were opened on 17 November 2026, Business Central keys in Microsoft's source code; "
                    "nothing has been checked against a real environment's or company's rows."),
}


def overview_html() -> tuple[str, str]:
    rows = []
    cards = ""
    for s in summary():
        pack = s["pack"]
        say = (f'The {s["name"]} pack knows {s["tables"]} tables in {s["modules"]} '
               f'{"module" if s["modules"] == 1 else "modules"}; on the {s["demo_tables"]}-table demo the engine proposes '
               f'{len(s["products"])} data products.')
        cards += (f'<li class="card src-card" id="card-{s["key"]}" data-kgc-avoid><div class="src-say"><span class="src-fig" aria-hidden="true">'
                  f'<span data-mascot="onto" data-pose="point" data-label=""></span></span>'
                  f'<p><span class="visually-hidden">Onto says: </span>{e(say)}</p></div>'
                  f'<h3>{e(s["name"])}</h3><p class="muted">{e(manifest(pack)["title"])}</p>'
                  f'<p class="src-go"><a class="btn secondary small" href="{e(s["page"])}">{e(s["name"])} tables and products</a></p></li>')
        mods = "; ".join(e(module_name(m["module"])) + f' ({len(m["tables"])})' for m in modules(pack))
        # HC2: the overview names each product and its question; the tables it uses are in the source's own
        # product table (/sources/sap, /sources/salesforce, /sources/dynamics365), one link away
        prods = "".join(f'<li><strong>{e(p["title"])}</strong>: <span class="muted">{e(p["question"])}</span></li>'
                        for p in s["products"])
        rows.append([f'<a href="{e(s["page"])}">{e(s["name"])}</a>',
                     f'<strong>{s["tables"]} tables</strong>, {s["relationships"]} applied links, {s["traps"]} traps. {mods}.',
                     f'<ul class="src-prods">{prods}</ul>'])
    return ('<ul class="src-cards">' + cards + "</ul>",
            _wrap(("Source", "Raw tables in the pack", "Data products the engine proposes on the demo"), rows,
                  "Source, raw tables and data products"))


def cross_html() -> str:
    c = cross_source()
    a, b = c["from"].split("."), c["to"].split(".")
    return ("<ul class=\"src-cross\">"
            f"<li><strong>Younium beside Salesforce.</strong> The <code>younium_salesforce</code> pack links a Younium account's "
            f"<code>{e(a[1])}</code> to the Salesforce <code>{e(b[0].title())}.{e(b[1].title())}</code>, and warns: {e(c['trap'])}. "
            f"{c['younium_opened']} of its {c['younium_sources']} Younium sources could be opened: the Younium side is unverified.</li>"
            f"<li>{e(CROSS_SHORTCUTS)}</li><li>{e(CROSS_NOT_BUILT)}</li></ul>")


# ---------------------------------------------------------------- SYS1: every system page, and what links them

GITHUB = "https://github.com/Krusmaster/fabric-backend"
M3_DESIGN = "docs/M3-PACK-DESIGN.md"
XSYS1_DESIGN = "docs/XSYS1-DESIGN.md"

# The system pages, in the nav's order. `basis` is what the page rests on; only the M3 page rests on a design.
SYSTEMS = (
    {"key": "sap", "name": "SAP", "page": "/sources/sap", "basis": "pack"},
    {"key": "salesforce", "name": "Salesforce", "page": "/sources/salesforce", "basis": "pack"},
    {"key": "dynamics365", "name": "Dynamics 365", "page": "/sources/dynamics365", "basis": "pack"},
    {"key": "m3", "name": "Infor M3", "page": "/sources/m3", "basis": "design, no pack"},
)

# Which cross_match.MASTERS systems each page covers. tests/test_sys1_system_pages.py checks every name is a MASTERS
# system and that every MASTERS system except Oracle E-Business Suite (no page) is on one page.
MASTER_SYSTEMS = {"sap": ("SAP",), "salesforce": ("Salesforce",),
                  "dynamics365": ("Dynamics 365 (Dataverse)", "Business Central"), "m3": ("Infor M3",)}

# docs/M3-PACK-DESIGN.md (round XSYS1): what an M3 pack would declare. Hand-kept, always shown as proposed; the test
# checks every name against the design file where it is in the checkout, and that none is shown as a pack table.
M3_PROPOSED = {
    "areas": (
        ("Organisation and master data", ("CMNDIV", "CFACIL", "MITWHL", "OCUSMA", "CIDMAS", "MITMAS", "MITFAC", "MITBAL",
                                          "MITPOP", "CSYTAB")),
        ("Order to cash", ("OOHEAD", "OOLINE", "ODHEAD", "ODLINE", "OSBSTD", "FSLEDG")),
        ("Procure to pay", ("MPHEAD", "MPLINE", "MPLIND", "FPLEDG")),
        ("Inventory", ("MITBAL", "MITTRA")),
        ("Finance", ("FGLEDG", "FCHACC")),
    ),
    "points": (
        "Every key would start with the company CONO, as SAP's start with the client MANDT; finance tables add the division DIVI.",
        "M3 columns carry a two-letter table prefix in the database (OKCUNO in OCUSMA, OACUNO in OOHEAD), which a landing "
        "may keep or drop. A pack would need one new field, column_prefix, to read both forms.",
        "Dates are eight-digit numbers, and an empty date is 0.",
        "Microsoft Learn lists no connector named for Infor or M3 (the Data Factory connector overview, read 21 December "
        "2026). The general routes are SQL Server mirroring or the ODBC and Db2 connectors for a database on premises, and "
        "files, shortcuts or open mirroring for a cloud landing. Which one an installation uses is unknown.",
    ),
    "products": ("order to cash", "delivery precision", "margin (on OSBSTD)", "procure to pay", "inventory", "record to report"),
}


def masters(key: str) -> list[dict]:
    from . import cross_match
    return [m for m in cross_match.MASTERS if m["system"] in MASTER_SYSTEMS[key]]


@lru_cache(maxsize=None)
def demo_counts() -> dict:
    """cross_match on the synthetic four-system demo (multi_system_demo): the candidates M0-M6 with their counts."""
    from . import cross_match, multi_system_demo
    s, execute = multi_system_demo.sqlite()
    return cross_match.count(s, execute)


def demo_systems() -> list[str]:
    return [v["system_name"] for v in demo_counts()["sides"].values()]


def _col(side: dict) -> str:
    return f'{side["table"].split(".", 1)[-1]}.{side["column"]}'


def demo_links(key: str) -> dict:
    """The key-class candidates (M0, M1, M2) on the demo that touch this page's systems, each with the engine's own
    sentence (cross_match.line), and how many name or domain candidates (M5, M6) went to review."""
    from . import cross_match
    mine = set(MASTER_SYSTEMS[key])
    hits = [c for c in demo_counts()["candidates"] if mine & {c["from"]["system"], c["to"]["system"]}]
    keyed = [{"rule": c["rule"], "rule_name": cross_match.RULE_NAMES[c["rule"]], "from": _col(c["from"]), "to": _col(c["to"]),
              "from_system": cross_match.system_name(c["from"]), "to_system": cross_match.system_name(c["to"]),
              "line": cross_match.line(c), "offer": (c.get("counts") or {}).get("offer", "not counted")}
             for c in hits if c["class"] == "key"]
    return {"key": keyed, "review": sum(1 for c in hits if c["class"] == "review")}


# The pack master tables that combine matches into gold.xref_<concept> (DP1's mapping, role master, a product in
# combine.CONCEPTS). Kept here because the server image has no PyYAML to read data_products/mapping.yaml (SRC3);
# tests/test_sys1_system_pages.py derives the same lists from the mapping and fails when they differ.
XREF_MASTERS = {
    "sap": {"customer": ["BUT000", "I_CUSTOMER", "KNA1"], "product": ["I_PRODUCT", "MARA"]},
    "salesforce": {"customer": ["ACCOUNT"], "product": ["PRODUCT2"]},
    "dynamics365": {"customer": ["ACCOUNT", "CUSTOMER"], "product": ["ITEM", "PRODUCT"]},
}


def xref(key: str) -> dict[str, list[str]]:
    """{concept: [pack tables]} taking part in gold.xref_<concept>; empty for a system with no pack."""
    return XREF_MASTERS.get(key, {})


@lru_cache(maxsize=None)
def m3_general_rules() -> dict:
    """What the general rules (infer.plan, no pack) find on the demo's M3 schema alone: keys, links, keyless tables."""
    from . import multi_system_demo as msd
    from .infer import plan
    from .schema import Schema
    ts = msd.tables()["m3"]
    info = [("m3", n, c, msd._kind(k), i) for n, (cols, kinds, _rows) in ts.items() for i, (c, k) in enumerate(zip(cols, kinds), 1)]
    p = plan(Schema.from_information_schema(info, schema="m3"))
    return {"tables": len(ts), "keys": len(p.keys), "relationships": len(p.relationships), "keyless": list(p.keyless)}


@lru_cache(maxsize=None)
def m3_row_rules() -> dict:
    """CK1: what the general rules find on the demo's M3 tables with the rows counted (infer.plan with the row profile on,
    as plan_backend and Check plan): the keys K6 gives, the links R6 applies and the ones it only proposes. Planned on
    the four-schema demo, as Check sees it; R6 never links across two schemas, so the M3 part is M3's own."""
    from . import multi_system_demo as msd
    from .infer import plan
    schema, execute = msd.sqlite()
    p = plan(schema, execute=execute, profile=True)
    m3 = lambda t: t.startswith("m3.")
    keys = {t.split(".", 1)[1]: (list(cols), rule) for t, (cols, rule) in p.keys.items() if m3(t)}
    rels = [(r.source.split(".", 1)[1], list(r.source_cols), r.target.split(".", 1)[1], r.rule) for r in p.relationships
            if m3(r.source) and m3(r.target)]
    proposed = [(x["source"].split(".", 1)[1], list(x["source_cols"]), x["target"].split(".", 1)[1], x["rule"], x.get("reason", ""))
                for x in p.proposed if m3(x.get("source", "")) and m3(x.get("target", ""))]
    return {"tables": len(msd.tables()["m3"]), "keys": keys, "relationships": rels, "proposed": proposed,
            "keyless": [t.split(".", 1)[1] for t in p.keyless if m3(t)]}


# The document links D0 and D1 (document_links, rounds DL1 and DL2), shown from the code: the document headers, the D1
# fields, the bar and the engine's counts on the synthetic demo. Which document_links.DOCUMENTS systems each page covers:
DOC_SYSTEMS = {"sap": ("sap",), "salesforce": ("salesforce",), "dynamics365": ("dataverse",), "m3": ("m3",)}
# The D1 fields document_links says are from general knowledge, not checked against a live system (its REFERENCE_FIELDS
# comment; tests/test_sys1_system_pages.py reads that comment and fails when it no longer says so).
UNVERIFIED_FIELDS = ("OOHEAD.CUOR", "VBAK.BSTNK")
DOC_HONESTY = ("Built, and counted only on the made-up rows of the synthetic demo: no document link has been checked "
               "against a customer's system.")
# Hand-kept, checked by tests/test_sys1_system_pages.py against the model the build drafts on the demo (DL2's not_related).
M3_MODEL_NOTE = ("The M3 side of a bridge relates in the model only when the rows give the M3 order header its key: with "
                 "the row profile on, as Check plans, K6 keys OOHEAD by CONO + ORNO and R6 links OOLINE to it, so OOHEAD "
                 "is a gold view of the model and the bridge relates to its combined key column as well as to the "
                 "Salesforce order. Planned from the names alone, with no M3 pack, OOHEAD has no key, and the model "
                 "relates the bridge to the Salesforce order only and says so. The bridge itself is built in gold and can be joined in SQL.")


def model_sentence() -> str:
    """document_links.MODEL_NOTE without its round tag: what the model on gold does with a bridge."""
    from . import document_links as L
    note = L.MODEL_NOTE.split(": ", 1)[1]
    return note[0].upper() + note[1:]


def doc_headers(key: str) -> list[dict]:
    from . import document_links as L
    return [d for d in L.DOCUMENTS if d["system"] in DOC_SYSTEMS[key]]


def _targets(to: tuple) -> list[dict]:
    from . import document_links as L
    kind, concepts = to
    return [d for d in L.DOCUMENTS if (d["kind"] == kind if kind in ("crm", "erp") else d["system"] == kind)
            and d["concept"] in concepts]


def reference_fields(key: str) -> list[dict]:
    """document_links.REFERENCE_FIELDS (rule D1) that start in this page's system or point at its documents: {field,
    targets, unverified}."""
    from . import document_links as L
    mine = set(DOC_SYSTEMS[key])
    out = []
    for r in L.REFERENCE_FIELDS:
        ts = _targets(r["to"])
        if r["system"] in mine or any(t["system"] in mine for t in ts):
            field = f'{r["table"]}.{r["column"]}'
            out.append({"system": next(d["name"] for d in L.DOCUMENTS if d["system"] == r["system"]), "field": field,
                        "targets": [f'{t["table"]}.{t["number"]}' for t in ts if r["system"] in mine or t["system"] in mine],
                        "unverified": field in UNVERIFIED_FIELDS})
    return out


@lru_cache(maxsize=None)
def demo_document_links() -> dict:
    """document_links.count on the synthetic four-system demo (multi_system_demo): the D0 and D1 candidates, counted."""
    from . import document_links as L, multi_system_demo
    s, execute = multi_system_demo.sqlite()
    return L.count(s, execute)


def doc_demo(key: str) -> list[dict]:
    """The demo's counted D0 and D1 candidates that touch this page's system: rule, from, to, the engine's line, offer
    and the bridge an Accept would build."""
    from . import document_links as L
    mine = set(DOC_SYSTEMS[key])
    out = []
    for c in demo_document_links()["candidates"]:
        if not mine & {c["from"]["system"], c["to"]["system"]}:
            continue
        cd = L.card(c)
        out.append({"id": c["id"], "rule": c["rule"], "rule_name": c["rule_name"], "line": cd["line"], "offer": cd["offer"],
                    "bridge": cd.get("bridge", "")})
    return out


def documents_html(key: str) -> str:
    """The document links part of "Across systems", from document_links and its counts on the demo."""
    from . import document_links as L
    pct = round(100 * L.HOLDS)
    heads = doc_headers(key)
    if heads:
        lead = ("Document headers read here: " + ", ".join(
            f'<code>{e(d["table"])}</code> (number <code>{e(d["number"])}</code>'
            + (f', within <code>{e(d["company"])}</code>' if d.get("company") else "") + ")" for d in heads) + ".")
    else:
        lead = "No document header of this system is read."
    if key == "dynamics365":
        lead += " Business Central has no document header in the code."
    refs = reference_fields(key)
    d1 = ("; ".join(f'{e(r["system"])} <code>{e(r["field"])}</code> → ' + ", ".join(f"<code>{e(t)}</code>" for t in r["targets"])
                    + (" (the field name is from general knowledge, unverified)" if r["unverified"] else "") for r in refs)
          if refs else "no standard field of this system is read by D1")
    rules = (f'<ul class="src-cross"><li><strong>D0 {e(L.RULE_NAMES["D0"])}</strong>: a column of a document header whose '
             f"name names another system and a document word, such as <code>M3_Order_No__c</code> on a Salesforce "
             f"opportunity, compared with that system's document number ({e(L.NORMS['S1'])}); with the word id, a CRM "
             f"document's key ({e(L.NORMS['ID'])}).</li>"
             f'<li><strong>D1 {e(L.RULE_NAMES["D1"])}</strong>: a standard field made for the other party\'s number '
             f"({e(L.NORMS['S1'])}): {d1}.</li></ul>")
    bar = (f"<p>Accept is offered only when at least {pct} % of the distinct values and {pct} % of the filled rows find "
           f"exactly one document, the target number is unique within its company, and the column holds {L.MIN_DISTINCT} "
           "or more distinct values. A value that finds two documents is ambiguous and never linked. Nothing is accepted "
           "by a rule: a person accepts a link in the Krusgraph item's Decide step, and Create then builds it as a bridge "
           "table in gold (<code>gold.link_*</code>), one row per pair of documents, keys and names only, no amount. "
           f"{e(model_sentence())}</p>")
    demo = doc_demo(key)
    if demo:
        items = "".join(f'<li><strong>{e(x["rule"])} {e(x["rule_name"])}</strong>: {e(x["line"])}'
                        + (f' Accept would build <code>gold.{e(x["bridge"])}</code>.' if x["bridge"] else "") + "</li>"
                        for x in demo)
        offered = sum(1 for x in demo if x["offer"] == "accept")
        shown = (f'<h4>On the synthetic demo</h4><ul class="src-cross">{items}</ul>'
                 f'<p class="muted">Counted now by the engine on made-up rows: {offered} of the {len(demo)} '
                 f'{"candidate" if len(demo) == 1 else "candidates"} here {"is" if offered == 1 else "are"} offered for Accept; '
                 "the others are findings with their counts, never links.</p>")
    else:
        names = sorted({c[s]["system_name"] for c in demo_document_links()["candidates"] for s in ("from", "to")})
        shown = (f'<p class="muted">{e(" and ".join(MASTER_SYSTEMS[key]))} {"has" if len(MASTER_SYSTEMS[key]) == 1 else "have"} '
                 f'no document link in the synthetic demo (its document links are between {e(", ".join(names))}).</p>')
    m3 = f'<p><strong>{e(M3_MODEL_NOTE)}</strong></p>' if key == "m3" else ""
    return (f'<div class="src-built-box"><h3>Document links <span class="pill">Built, on synthetic data</span></h3>'
            f"<p>{e(L.WORDING)}</p><p>{lead}</p>{rules}{bar}{shown}{m3}"
            f'<p class="muted">{e(DOC_HONESTY)}</p></div>')


def nav_html(current: str | None = None) -> str:
    """The per-system nav: every system page, what it rests on, and the SAP keys page."""
    items = []
    for s in SYSTEMS:
        cur = ' aria-current="page"' if s["key"] == current else ""
        items.append(f'<li id="nav-{e(s["key"])}"><a href="{e(s["page"])}"{cur}>{e(s["name"])}</a> '
                     f'<span class="pill{" src-design" if s["basis"] != "pack" else ""}">{e(s["basis"])}</span></li>')
    items.append('<li><a href="/sap">SAP keys and order-to-cash links</a></li>')
    allcur = ' aria-current="page"' if current is None else ""
    return (f'<nav class="src-nav" aria-label="Source system pages"><a href="/sources"{allcur}>All sources</a>'
            f'<ul>{"".join(items)}</ul></nav>')


def _rule_x() -> str:
    from . import cross_links as xl
    return (f"Ordinary foreign keys between two schemas of one plan (cross_links): X2 proposes a column named after a table "
            f"of another schema, or named exactly as its key; X4 tries weaker name shapes and needs {xl.MIN_DISTINCT_WEAK} or "
            f"more distinct values; X3 counts each on the rows. Accept is offered only when {round(xl.HOLDS * 100)} % of the "
            f"distinct values and of the filled rows find a unique target key.")


def across_html(key: str) -> str:
    """The "Across systems" section of a system page, from the code: the customer masters and the rules M0-M2, the
    counts on the four-system demo, the shared gold tables, X2-X4, and the document links D0 and D1 (document_links)."""
    from . import cross_match
    pack = next((s["pack"] for s in SOURCES if s["key"] == key), None)
    parts = []
    rows = [[f'<code>{e(m["table"])}</code>', e(m["name"]), ", ".join(f"<code>{e(c)}</code>" for c in m["key"]),
             ", ".join(f'{e(o["name"])} <code>{e(o["table"])}</code>' for o in cross_match.MASTERS if o is not m)]
            for m in masters(key)]
    parts.append("<h3>The same customer in another system</h3>"
                 f"<p>Rules M0 ({e(cross_match.RULE_NAMES['M0'])}), M1 ({e(cross_match.RULE_NAMES['M1'])}) and M2 "
                 f"({e(cross_match.RULE_NAMES['M2'])}) propose that a customer row here is a customer row in another "
                 f"system, by a stored customer number, a registered identifier such as a VAT id, or a key-shaped column. Each is counted on "
                 f"the rows, and Accept is offered only when {round(cross_match.HOLDS * 100)} % of the filled values find "
                 f"the other side. Names and web domains (M5, M6) only go to a person for review. Nothing is joined until "
                 f"a person accepts.</p>"
                 + _wrap(("Customer master", "System", "Key", "Matched against"), rows, "Customer masters matched across systems"))

    d = demo_links(key)
    if d["key"]:
        items = "".join(f'<li><strong>{e(x["rule"])} {e(x["rule_name"])}</strong>: {e(x["from_system"])} '
                        f'<code>{e(x["from"])}</code> → {e(x["to_system"])} <code>{e(x["to"])}</code>. {e(x["line"])}</li>'
                        for x in d["key"])
        parts.append(f'<h4>On the synthetic {len(demo_systems())}-system demo ({e(", ".join(demo_systems()))})</h4>'
                     f'<ul class="src-cross">{items}</ul>'
                     f'<p class="muted">Counted now by the engine on made-up rows. {d["review"]} name or domain '
                     f'{"candidate goes" if d["review"] == 1 else "candidates go"} to review, never joined by a rule.</p>')
    else:
        parts.append(f'<p class="muted">{e(" and ".join(MASTER_SYSTEMS[key]))} {"is" if len(MASTER_SYSTEMS[key]) == 1 else "are"} '
                     f'not in the synthetic {len(demo_systems())}-system demo ({e(", ".join(demo_systems()))}).</p>')

    x = xref(key)
    if x:
        gold = "".join(f'<li><code>gold.xref_{e(c)}</code>: {" ".join(_code(pack, t) for t in ts)}</li>' for c, ts in x.items() if ts)
        parts.append("<h3>Shared gold tables</h3><p>Once a match is accepted, the pipeline builds one crosswalk per concept "
                     "with a shared key for rows accepted as the same, and the shared dimension over it. The master tables "
                     "of this pack that can take part, one per schema:</p>" f'<ul class="src-cross">{gold}</ul>')
    else:
        parts.append("<h3>Shared gold tables</h3><p>With no pack, only the customer master above takes part: an accepted "
                     "M0 to M2 link builds <code>gold.xref_customer</code> and <code>gold.dim_customer</code>. There is no "
                     "product match for this system: the item master is not in the code.</p>")

    extra = ""
    if key == "sap":
        extra = (" X2 also reads the SAP pack's own key links when SAP's modules landed in two schemas, such as "
                 + _code("sap", "VBAP") + " → " + _code("sap", "MARA") + " on <code>MATNR</code>.")
    elif pack:
        extra = " X4 never links two tables a pack describes: the pack has said what links them."
    parts.append(f"<h3>Foreign keys across schemas</h3><p>{e(_rule_x())}{extra}</p>")

    parts.append(documents_html(key))
    return "".join(parts)


def m3_exists_html() -> str:
    """/sources/m3: what the code has for M3, read from it."""
    from . import cross_match, multi_system_demo as msd
    m = masters("m3")[0]
    facts = ", ".join(f'<code>{e(t)}</code> on {", ".join(f"<code>{e(c)}</code>" for c in cols)}' for t, cols in m["facts"])
    lines = ", ".join(f'<code>{e(t)}</code> → <code>{e(h)}</code>' for t, _c, h, _hc in m["lines"])
    ts = msd.tables()["m3"]
    ident = {c: cross_match.identifier_of(c) for cols, _k, _r in ts.values() for c in cols if cross_match.identifier_of(c)}
    rows = [[f"<code>{e(n)}</code>", ", ".join(f"<code>{e(c)}</code>" for c in cols), str(len(r))] for n, (cols, _k, r) in ts.items()]
    g = m3_general_rules()
    return (f'<ul class="src-cross"><li><strong>A customer master</strong> in <code>cross_match.MASTERS</code>: '
            f'<code>{e(m["table"])}</code>, key {" + ".join(f"<code>{e(c)}</code>" for c in m["key"])}, customer number '
            f'<code>{e(m["number"])}</code>, name <code>{e(m["name_column"])}</code>; order headers {facts}; order lines {lines}. '
            + (f'Read as an official identifier by M1: {", ".join(f"<code>{e(c)}</code> ({e(v)})" for c, v in ident.items())}. ' if ident else "")
            + "</li>"
            f'<li><strong>{len(ts)} synthetic tables</strong> in <code>multi_system_demo.py</code>, schema <code>m3</code>, '
            f'columns written without the table prefix, every row made up.</li>'
            f'<li><strong>What the general rules find</strong> on those {g["tables"]} tables alone, without a pack: '
            f'{g["keys"]} keys and {g["relationships"]} relationships; {len(g["keyless"])} of {g["tables"]} tables are keyless. '
            f'The names say nothing the name rules can read, which is what a pack is for.</li>'
            + m3_rows_li() + '</ul>'
            + _wrap(("Synthetic table", "Columns", "Rows"), rows, "The synthetic M3 tables"))


def m3_rows_li() -> str:
    """CK1: the same tables with the rows counted (K6, R6), each a candidate for a person to accept in Check."""
    g = m3_row_rules()
    keys = ", ".join(f'<code>{e(t)}</code> {" + ".join(f"<code>{e(c)}</code>" for c in cols)} ({e(rule)})'
                     for t, (cols, rule) in g["keys"].items())
    link = lambda s, cols, t, rule: (f'<code>{e(s)}</code> {" + ".join(f"<code>{e(c)}</code>" for c in cols)} → '
                                     f'<code>{e(t)}</code> ({e(rule)})')
    rels = ", ".join(link(*r) for r in g["relationships"]) or "none"
    prop = "; ".join(link(*x[:4]) + f": {e(x[4])}" for x in g["proposed"])
    return (f'<li><strong>With the rows counted</strong> (the row profile, which plan_backend and Check switch on by default): '
            f'{len(g["keys"])} of {g["tables"]} tables get a key from the rows, each counted unique and never NULL: {keys}. '
            f'A company column (<code>CONO</code>) that leads a table and repeats is part of the key, as SAP\'s client '
            f'column is. Links applied: {rels}.'
            + (f" Not applied, for review: {prop}." if prop else "")
            + " Each is a candidate a person accepts or rejects in Check; nothing is joined before that, and a pack would "
              "declare these keys instead of counting them.</li>")


def m3_proposed_html() -> str:
    areas = "".join(f'<li><strong>{e(a)}</strong>: {" ".join(f"<code>{e(t)}</code>" for t in ts)}</li>' for a, ts in M3_PROPOSED["areas"])
    points = "".join(f"<li>{e(p)}</li>" for p in M3_PROPOSED["points"])
    prods = ", ".join(e(p) for p in M3_PROPOSED["products"])
    return ('<div class="src-proposed-box"><p><span class="pill src-proposed">Proposed, not built</span> From '
            f'<a href="{GITHUB}/blob/main/{M3_DESIGN}" target="_blank" rel="noopener">the M3 pack design</a>. '
            "Every table and column name here is from general knowledge, unverified.</p>"
            f'<h3>Tables a pack would declare</h3><ul class="src-cross">{areas}</ul>'
            f'<h3>What is special about M3</h3><ul class="src-cross">{points}</ul>'
            f"<h3>Data products it would make possible</h3><p>{prods}.</p></div>")


def m3_honesty_html() -> str:
    items = list(M3_HONESTY) + [HONESTY[2], INDEPENDENT]
    return '<ul class="src-honest">' + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"


# ---------------------------------------------------------------- SYSMAT1: what is built and what is missing, per system

# The publishers shown by name in the "rests on" row; any other publisher a pack cites is counted as "other" (the page
# names no person). tests/test_sysmat1_system_status.py checks every publisher the packs cite is here or counted so.
PUBLISHERS = ("SAP", "Salesforce", "Microsoft", "Microsoft Learn", "Microsoft (GitHub)")
# The words of the state column, in the order a reader meets them. Each row's word follows from the code (status_rows).
STATES = {"built": "Built", "missing": "Missing", "open": "Named as open", "relates": "Relates", "not_yet": "Not yet",
          "no_bridge": "No bridge", "synthetic": "Synthetic", "not_in_demo": "Not in it", "none": "None"}


def pack_of(key: str) -> str | None:
    return next((s["pack"] for s in SOURCES if s["key"] == key), None)


@lru_cache(maxsize=None)
def pack_facts(pack: str) -> dict:
    """What a pack's manifest and module files say about it: version, review status, counts, the sources it rests on by
    publisher, the links it lists but does not apply, the sentences of its modules' status notes that say what is not
    described, and how many of its links carry a run on real rows (sap_pack.write_verified's `verified` list)."""
    import json
    from . import sap_pack
    m = manifest(pack)
    rels = m["candidate_relationships"]
    by = {}
    for s in m["sources"]:
        name = s.get("publisher") if s.get("publisher") in PUBLISHERS else "other"
        by[name] = by.get(name, 0) + 1
    notes = []
    for mod in m["modules"]:
        note = json.loads(sap_pack.module_path(mod["file"]).read_text(encoding="utf-8")).get("status_note", "")
        notes += [x.strip().rstrip(".") + "." for x in note.split(". ") if " not described" in x]
    loaded = sap_pack.load(pack)["relationships"]
    return {"pack": pack, "version": m.get("version", ""), "review_status": m.get("review_status", ""),
            "reviewed_by": m.get("reviewed_by", ""), "tables": len(m["entities"]), "modules": len(m["modules"]),
            "keys": sum(1 for x in m["entities"] if x.get("key")), "listed": len(rels),
            "applied": sum(1 for r in rels if r.get("applied")), "traps": len(m["traps"]),
            "sources": len(m["sources"]), "opened": sum(1 for s in m["sources"] if s.get("verified")),
            "publishers": sorted(by.items(), key=lambda kv: (kv[0] == "other", -kv[1], kv[0])),
            "not_described": notes, "checked_on_rows": sum(1 for r in loaded if r.get("verified")),
            "pack_links": len(loaded)}


@lru_cache(maxsize=None)
def demo_match(key: str) -> dict:
    """sap_pack.match of the pack on its own synthetic demo: the tables it recognises, their keys and the links applied."""
    from importlib import import_module
    from . import sap_pack
    s = next(s for s in SOURCES if s["key"] == key)
    schema, _execute = import_module(f"fabric_backend.{s['demo']}").sqlite(**s.get("demo_kwargs", {}))
    m = sap_pack.match(schema, s["pack"])
    return {"demo_tables": demo_tables(key), "tables": len(m.tables), "keys": len(m.keys), "links": len(m.relationships)}


def doc_offered(key: str) -> list[dict]:
    """The demo's document links offered for Accept that touch this page's system: the bridge an Accept would build,
    this system's document, the other side's system and document."""
    from . import document_links as L
    mine = set(DOC_SYSTEMS[key])
    out = []
    for c in demo_document_links()["candidates"]:
        cd = L.card(c)
        if cd["offer"] != "accept":
            continue
        for here, there in (("from", "to"), ("to", "from")):
            if c[here]["system"] in mine:
                out.append({"bridge": cd["bridge"], "system": c[here]["system_name"], "table": c[here]["table"].split(".", 1)[-1],
                            "other": c[there]["system_name"], "other_table": c[there]["table"].split(".", 1)[-1],
                            "key": list(c[here]["key"])})
    return out


def multi_demo_side(key: str) -> dict | None:
    """This page's system in the synthetic multi-system demo (cross_match's side: schema, system name), or None."""
    return next((v for v in demo_counts()["sides"].values() if v["system"] in MASTER_SYSTEMS[key]), None)


def multi_demo_synthetic() -> bool:
    from . import multi_system_demo
    return "SYNTHETIC DEMO DATA" in (multi_system_demo.__doc__ or "")


def _n(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def status_rows(key: str) -> list[dict]:
    """The rows of "What is built and what is missing" for one system: {part, state, detail (HTML)}. Every number and
    name comes from the code now; tests/test_sysmat1_system_status.py recomputes each cell."""
    pack = pack_of(key)
    rows = []
    if pack:
        f = pack_facts(pack)
        rev = f["review_status"] + ("" if f["reviewed_by"] else ", not reviewed yet")
        rows.append({"part": "Knowledge pack", "state": "built",
                     "detail": f'<code>{e(pack)}</code> {e(f["version"])}, review status {e(rev)}: {f["tables"]} tables in '
                               f'{_n(f["modules"], "module")}, {f["traps"]} traps.'})
        rows.append({"part": "Keys and links in the pack", "state": "built",
                     "detail": f'{f["keys"]} table keys; {f["listed"]} links listed, {f["applied"]} of them applied.'})
        pubs = ", ".join(f"{e(p)} {n}" for p, n in f["publishers"])
        rows.append({"part": "What the pack rests on", "state": "built",
                     "detail": f'{f["sources"]} public sources ({pubs}); {f["opened"]} were opened when it was written.'})
        d = demo_match(key)
        rows.append({"part": "Recognised on the synthetic demo", "state": "built",
                     "detail": f'On the {d["demo_tables"]}-table demo of this pack: {d["tables"]} tables recognised, '
                               f'{d["keys"]} keys, {d["links"]} links applied.'})
        gaps = [f'{f["listed"] - f["applied"]} links listed but not applied, each with its condition',
                f'{f["sources"] - f["opened"]} of the {f["sources"]} sources not opened']
        rows.append({"part": "What the pack names as open", "state": "open",
                     "detail": e("; ".join(gaps) + ".") + "".join(f" {e(x)}" for x in f["not_described"])})
    else:
        g, r = m3_general_rules(), m3_row_rules()
        rows.append({"part": "Knowledge pack", "state": "missing",
                     "detail": f'No pack in the code; the page rests on a design (<code>{e(M3_DESIGN)}</code>).'})
        rows.append({"part": "Keys and links in the pack", "state": "missing", "detail": "None declared."})
        rows.append({"part": "What the pack rests on", "state": "missing",
                     "detail": "No pack. The design's table names are from general knowledge, unverified."})
        rows.append({"part": "Recognised on the synthetic demo", "state": "missing",
                     "detail": f'On the {g["tables"]} M3 tables of the multi-system demo the general rules find from the names alone '
                               f'{g["keys"]} keys and {g["relationships"]} links; {len(g["keyless"])} of {g["tables"]} tables are keyless. '
                               f'With the rows counted (K6, R6): {_n(len(r["keys"]), "key")} and {_n(len(r["relationships"]), "link")}'
                               + (f', {len(r["proposed"])} more proposed' if r["proposed"] else "")
                               + ", candidates a person accepts in Check, not a pack."})
        rows.append({"part": "What the pack names as open", "state": "missing",
                     "detail": "Everything a pack declares: tables, keys, links and traps."})

    heads = doc_headers(key)
    refs = reference_fields(key)
    here = [r for r in refs if r["system"] == next(d["name"] for d in heads)]
    into = [r for r in refs if r not in here]
    def fld(r: dict, system: bool) -> str:
        return ((e(r["system"]) + " " if system else "") + f'<code>{e(r["field"])}</code>'
                + (" (from general knowledge, unverified)" if r["unverified"] else ""))
    demo = doc_demo(key)
    offered = sum(1 for x in demo if x["offer"] == "accept")
    rows.append({"part": "Document links (D0, D1)", "state": "built",
                 "detail": ("Header " if len(heads) == 1 else "Headers ") + ", ".join(f'<code>{e(d["table"])}</code>' for d in heads) + ". D1 fields: "
                           + ("; ".join(x for x in (
                               ("from here " + ", ".join(fld(r, False) for r in here)) if here else "",
                               ("pointing here " + ", ".join(fld(r, True) for r in into)) if into else "") if x) or "none")
                           + f". On the multi-system demo: {_n(len(demo), 'candidate')}, {offered or 'none'} offered for Accept."})

    off = doc_offered(key)
    if not off:
        rows.append({"part": "Bridge in the semantic model", "state": "no_bridge",
                     "detail": "No document link of this system is offered for Accept on the demo, so no bridge is drafted."})
    elif pack:
        rows.append({"part": "Bridge in the semantic model", "state": "relates",
                     "detail": "; ".join(f'<code>gold.{e(x["bridge"])}</code> relates to the {e(x["system"])} <code>{e(x["table"])}</code> view'
                                         for x in off) + "."})
    elif key == "m3" and all(m3_row_rules()["keys"].get(x["table"], ([], ""))[0] == x["key"] for x in off):
        # CK1: no pack, but the rows give the document its key (K6), so the model on gold relates the bridge to it
        keyed = m3_row_rules()["keys"]
        rows.append({"part": "Bridge in the semantic model", "state": "relates",
                     "detail": "; ".join(f'<code>gold.{e(x["bridge"])}</code> relates to the {e(x["system"])} <code>{e(x["table"])}</code> view, '
                                         f'keyed from the rows ({e(keyed[x["table"]][1])}: {" + ".join(f"<code>{e(c)}</code>" for c in x["key"])}), '
                                         f'not by a pack, and to the {e(x["other"])} <code>{e(x["other_table"])}</code> view'
                                         for x in off) + "."})
    else:
        rows.append({"part": "Bridge in the semantic model", "state": "not_yet",
                     "detail": "; ".join(f'The {e(x["system"])} side of <code>gold.{e(x["bridge"])}</code> does not relate yet: with no '
                                         f'{e(x["system"])} pack, <code>{e(x["table"])}</code> is not a view of the model; the bridge relates to the '
                                         f'{e(x["other"])} <code>{e(x["other_table"])}</code> only' for x in off) + "."})

    side = multi_demo_side(key)
    if side and multi_demo_synthetic():
        rows.append({"part": "Multi-system demo", "state": "synthetic",
                     "detail": f'In it as schema <code>{e(side["schema"])}</code>: made-up rows only.'})
    else:
        rows.append({"part": "Multi-system demo", "state": "not_in_demo",
                     "detail": f'Not in the {len(demo_systems())}-system demo ({e(", ".join(demo_systems()))}).'})

    if pack:
        f = pack_facts(pack)
        detail = (f'None. {f["checked_on_rows"]} of the {f["pack_links"]} pack links carry a run on a real system\'s rows; '
                  "the demos' rows are synthetic.")
    else:
        detail = "None. There is no pack to check, and the M3 tables in the code are synthetic."
    rows.append({"part": "Checked against a customer system", "state": "none", "detail": detail})
    return rows


def status_html(key: str) -> str:
    rows = [[e(r["part"]), f'<span class="pill src-st-{e(r["state"])}">{e(STATES[r["state"]])}</span>', r["detail"]]
            for r in status_rows(key)]
    return _wrap(("Part", "State", "What the code shows"), rows, "Table: what is built and what is missing")


def status_links_html() -> str:
    """/sources: one line linking to each system's table."""
    return ('<p id="src-status-links">What is built and what is missing, per system, read from the code: '
            + ", ".join(f'<a href="{e(s["page"])}#src-status-h">{e(s["name"])}</a>' for s in SYSTEMS) + ".</p>")


STYLE = """<style>
.src-cards{list-style:none;padding:0;margin:18px 0 0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px}
@media (max-width:860px){.src-cards{grid-template-columns:minmax(0,1fr)}}
.src-card{display:flex;flex-direction:column;gap:6px;padding:22px}
.src-card h3{margin:6px 0 0}
.src-card .muted{margin:0;font-size:15px}
.src-go{margin:auto 0 0;padding-top:10px}
.src-say{display:grid;grid-template-columns:64px minmax(0,1fr);gap:12px;align-items:center}
.src-say p{margin:0;background:var(--card-2);border:1px solid var(--line);border-radius:14px;padding:10px 12px;font-weight:600;font-size:15px}
.src-fig .mascot{width:64px;height:64px}
html[data-mascots="off"] .src-say{grid-template-columns:minmax(0,1fr)}
html[data-mascots="off"] .src-fig{display:none}
.src-prods,.src-rels,.src-traps,.src-cross,.src-honest{margin:0;padding-left:18px}
.src-prods li{margin:0 0 8px}
.src-tables code,.src-prods code,.src-rels code{display:inline-block;margin:0 2px 2px 0;overflow-wrap:anywhere}
.src-mod{border:1px solid var(--line);border-radius:var(--radius-s);background:var(--card);padding:10px 14px;margin:0 0 10px}
.src-mod summary{font-weight:700;min-height:44px;display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.src-mod-t{flex:1 1 220px;min-width:0}
.src-mod h3{margin:14px 0 6px;font-size:1em;line-height:inherit}
.src-honest-box{border-left:4px solid var(--sage, var(--line))}
.src-honest-box p{margin:0}
.src-ctas{display:flex;flex-wrap:wrap;gap:12px}
.pill.src-read{color:var(--ink)}
.src-stack table{width:100%}
.src-stack tbody th{min-width:5em}
.src-nav{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;margin:14px 0 0}
.src-nav ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:8px 16px}
.src-nav a[aria-current="page"]{font-weight:700;text-decoration:none}
.src-proposed-box{border:1px dashed var(--line);border-radius:var(--radius-s);padding:4px 14px 10px;margin:14px 0 0}
.src-built-box{border:1px solid var(--line);border-radius:var(--radius-s);padding:4px 14px 10px;margin:14px 0 0}
.src-cross li{margin:0 0 8px}
.pill.src-st-missing,.pill.src-st-not_yet,.pill.src-st-none,.pill.src-st-no_bridge,.pill.src-st-not_in_demo{border-style:dashed}
.pill[class*="src-st-"]{white-space:nowrap}
.src-rels{display:flex;flex-wrap:wrap;gap:4px 14px;list-style:none;padding-left:0}
.src-stack td{overflow-wrap:break-word}
@media (max-width:640px){
.src-stack{overflow:visible;border:0;background:none}
.src-stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.src-stack table,.src-stack tbody,.src-stack tr,.src-stack th,.src-stack td{display:block;width:auto;min-width:0}
.src-stack tr{border:1px solid var(--line);border-radius:var(--radius-s);background:var(--card);margin:0 0 10px;padding:6px 0}
.src-stack tbody th,.src-stack td{border:0;padding:4px 12px;white-space:normal;text-align:left}
.src-stack td::before{content:attr(data-label);display:block;font-size:12px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
}
</style>"""


def page_vars(path: str) -> dict[str, str]:
    cards, table = overview_html()
    current = next((x["key"] for x in SYSTEMS if x["page"] == path), None)
    out = {"SRC_NAV": nav_html(current), "SRC_M3_EXISTS": m3_exists_html(), "SRC_M3_PROPOSED": m3_proposed_html(),
           "SRC_M3_HONEST": m3_honesty_html(), "SRC_M3_ACROSS": across_html("m3"), "SRC_CARDS": cards, "SRC_TABLE": table, "SRC_CROSS": cross_html(), "SRC_HONEST": honesty_html(lead=False), "SRC_STYLE": STYLE,
           "SRC_HONEST_TOP": " ".join(e(x) for x in HONESTY), "SRC_M3_HONEST_TOP": " ".join(e(x) for x in M3_HONESTY)}
    for s in SOURCES:
        k = s["key"].upper()
        out[f"SRC_{k}_TABLES"] = tables_html(s["key"])
        out[f"SRC_{k}_ROUTES"] = routes_html(s["key"])
        out[f"SRC_{k}_PRODUCTS"] = products_html(s["key"])
        out[f"SRC_{k}_HONEST"] = honesty_html(s["key"])
        out[f"SRC_{k}_ACROSS"] = across_html(s["key"])
        out[f"SRC_{k}_COUNT"] = str(len(manifest(s["pack"])["entities"]))
        out[f"SRC_{k}_DEMO"] = str(demo_tables(s["key"]))
    for s in SYSTEMS:
        out[f"SRC_{s['key'].upper()}_STATUS"] = status_html(s["key"])
    out["SRC_STATUS_LINKS"] = status_links_html()
    return out
