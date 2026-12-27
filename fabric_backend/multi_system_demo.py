"""MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC; backlog B-30): a synthetic company with four systems, so the
cross-source match rules (cross_match.py) have links to find, and traps to avoid, with a known answer.

SYNTHETIC DEMO DATA. Every company, person, number and address is made up: companies are named "Alpha Tools AB",
"Bravo Freight Ltd" and so on (the NATO spelling words and a trade), web sites and e-mail addresses are under the
reserved `.example` top-level domain (RFC 2606), VAT and organisation numbers only have the shape of real ones. No row
comes from a real system. Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are
trademarks of their owners; Krusgraph is independent and has no partnership with any of them.

One lakehouse, four schemas, one per system, each with that system's own table and column names (docs/MULTI-SYSTEM-
DEMO.md says where each name was checked, and which could not be):

| Schema | System | Tables |
|---|---|---|
| d365 | Dynamics 365 Sales (Dataverse, as Link to Fabric lands it) | account, contact, salesorder, salesorderdetail |
| sfdc | Salesforce (objects by API name, as a Copy job lands them) | Account, Contact, Opportunity, OpportunityLineItem |
| m3 | Infor M3 (fields without the two-letter table prefix) | OCUSMA, OOHEAD, OOLINE |
| ebs | Oracle E-Business Suite (TCA and Order Management) | HZ_PARTIES, HZ_CUST_ACCOUNTS, OE_ORDER_HEADERS_ALL, OE_ORDER_LINES_ALL |

The story: a Nordic sales team works in Dynamics 365 and books orders in M3; a UK and German team works in Salesforce
and books in E-Business Suite; a few Nordic key accounts are kept in Salesforce too. The same customer is in several
systems, and what ties the rows together is what a real company has:

- `d365.account.accountnumber` holds the M3 customer number (CUNO), typed the way people type it: with or without the
  leading zeros, with a stray space; two accounts point at one M3 customer (one-to-many); one points at a number M3 does
  not have (an orphan reference); some are empty.
- `sfdc.Account.AccountNumber` holds the E-Business Suite account number (ACCOUNT_NUMBER), with spaces in some rows; one
  is mistyped; two are empty.
- `sfdc.Account.M3_Customer_No__c` (a custom field) holds the M3 customer number of the Nordic key accounts.
- VAT ids: `d365.account.new_vatnumber` and `sfdc.Account.VAT_Number__c` (custom fields), `m3.OCUSMA.VRNO` and
  `ebs.HZ_PARTIES.TAX_REFERENCE`, in different formats (spaces, dashes, lower case); one Dynamics account holds the
  organisation number instead of the VAT id (no rule makes those equal); two M3 customers share one group VAT id.
- Some customers share only a name (after case and the legal form: AB, Ltd, Limited) or a web site's domain.
- Traps: the E-Business Suite and M3 number series overlap, so a few numbers are equal by coincidence; "Kilo Foods AB"
  (Sweden) and "Kilo Foods Ltd" (UK) are two different companies; prospects and orphans are only in one system; one
  E-Business Suite party has two customer accounts; M3 company 200 has customers no other system knows.

The ground truth (which rows are the same real company, and by what) is NOT in these tables: it is
tests/fixtures/multi_system.py, built from `world()` below, which the notebook never writes.

Deterministic: GENERATOR is plain Python on `random.Random(seed)` using only `random()`; the same text is the code cell
of the Fabric notebook, so what the tests count is what the notebook writes.

    tables(seed=30)         -> {schema: {table: (columns, types, rows)}}
    world(seed=30)          -> {schema: {table: [entity number or None per row]}} (the truth's source; never written)
    sqlite(seed=30)         -> (Schema, execute): the four schemas ATTACHed on one SQLite connection, tables keyed
                               schema.table, as multi_schema.read gives them on the SQL endpoint (one schema alone:
                               keyed by the table's own name, as a one-schema read gives it; round DEMO2)
    notebook_cells(...)     -> the Fabric notebook: DRY_RUN = True by default; writes only the four schemas
    notebook_source(...)    -> notebook-content.py (fabricGitSource);   notebook_ipynb(...) -> .ipynb

    python -m fabric_backend.multi_system_demo --ipynb multi_system_demo.ipynb
"""
from __future__ import annotations

import json
from pathlib import Path

from . import notebook as _nb

SEED = 30
SCHEMAS = ("d365", "sfdc", "m3", "ebs")
SCHEMA = "+".join(SCHEMAS)
REFUSED_SCHEMAS = ("dbo", "silver", "gold", "krusgraph", "krusgraph_analysis")
OWNER_MARK = "krusgraph.demo"
OWNER = "multi_system_demo"
TRADEMARKS = ("Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of "
              "their owners; Krusgraph is independent and has no partnership with any of them.")

GENERATOR = r'''
import random
from decimal import Decimal

D, B = "decimal(15,2)", "bigint"
NATO = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliett", "Kilo", "Lima",
        "Mike", "November", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango"]
TRADE = ["Tools", "Freight", "Bygg", "Foods"]
EXTRA = {80: "Uniform Labs", 81: "Victor Labs", 82: "Whiskey Labs", 83: "Kilo Foods", 84: "Xray Marine",
         85: "Yankee Marine", 86: "Zulu Marine", 87: "Uniform Marine"}
SUFFIX = {"SE": "AB", "FI": "Oy", "NO": "AS", "GB": "Ltd", "DE": "GmbH"}
LONG = {"Ltd": "Limited"}

# who is where (entity numbers): the company's real customers, and which system knows each
M3_100 = list(range(0, 44)) + [83]                 # M3 company 100: the Nordic customers
M3_200 = [84, 85, 86, 87]                          # M3 company 200: customers no other system knows
D365 = list(range(0, 36)) + [41, 83] + [44, 45, 46, 47]      # 44-47: prospects, only in Dynamics 365
D365_TWICE = [2, 5]                                # a second account for the same customer (a region office)
EBS = list(range(48, 80))                          # the UK and German customers
EBS_TWO_ACCOUNTS = [50]                            # one party, two customer accounts
SFDC = list(range(48, 76)) + list(range(0, 10)) + [80, 81, 82]   # 0-9: Nordic key accounts; 80-82: prospects


def country(e):
    if e < 48:
        return ["SE", "FI", "NO"][e % 3]
    if e < 80:
        return ["GB", "DE"][e % 2]
    return {83: "SE", 84: "SE", 85: "SE", 86: "SE", 87: "SE"}.get(e, "GB")


def base(e):
    return EXTRA.get(e) or f"{NATO[e % 20]} {TRADE[e // 20]}"


def legal(e, long=False):
    s = SUFFIX[country(e)]
    return f"{base(e)} {LONG.get(s, s) if long else s}"


def slug(e):
    return base(e).lower().replace(" ", "") + ("-se" if e == 83 else "")


def orgnr(e):
    return f"556{e:03d}{(e * 37) % 10000:04d}"


def vat(e):
    if e == 41:
        return vat(40)                             # a group VAT id: M3's customers 40 and 41 share it
    c = country(e)
    return {"SE": f"SE{orgnr(e)}01", "FI": f"FI{20000000 + e * 101:08d}", "NO": f"NO{900000000 + e * 7:09d}MVA",
            "GB": f"GB{100000000 + e * 13:09d}", "DE": f"DE{200000000 + e * 17:09d}"}[c]


def cuno(e):
    return f"{(200000 if e in M3_200 else 100100) + e:010d}"


def ebs_number(e, second=False):
    return str(100172 if second else 100140 + (e - 48))     # overlaps M3's series by design: coincidences, not links


def generate(seed=30):
    """{schema: {table: (columns, types, rows)}} and, apart, {schema: {table: [entity per row]}}."""
    rng = random.Random(seed)
    r = rng.random

    def pick(n):
        return min(int(r() * n), n - 1)

    def guid():
        h = "".join("0123456789abcdef"[pick(16)] for _ in range(32))
        return f"{h[:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:]}"

    def sfid(prefix):
        chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        return prefix + "5g0000" + "".join(chars[pick(62)] for _ in range(9))

    def money(lo, hi):
        return Decimal(int((lo + r() * (hi - lo)) * 100)) / 100

    def day(y=2026):
        m = 1 + pick(10)
        return f"{y}-{m:02d}-{1 + pick(28):02d}"

    t, w = {}, {}

    def put(schema, name, cols, kinds, rows, ents):
        t.setdefault(schema, {})[name] = (cols, kinds, rows)
        w.setdefault(schema, {})[name] = ents

    # ---------------------------------------------------------------- Infor M3 (company 100 and 200)
    cust, ents = [], []
    for e in M3_100 + M3_200:
        cust.append(("200" if e in M3_200 else "100", cuno(e), legal(e).upper(), vat(e), country(e)))
        ents.append(e)
    put("m3", "OCUSMA", ["CONO", "CUNO", "CUNM", "VRNO", "CSCD"], ["string"] * 5, cust, ents)
    head, lines, he, le, n = [], [], [], [], 0
    for cono, cu, *_ in cust + [("100", f"{100198:010d}", "", "", "")]:    # the last: an order whose customer is gone
        for _ in range(pick(4) + (1 if cu.endswith("198") else 0)):
            n += 1
            orno = f"{1000000 + n:07d}"
            head.append((cono, orno, cu, day().replace("-", "")))
            e = None if cu.endswith("198") else ents[[c[1] for c in cust].index(cu)]
            he.append(e)
            for p in range(1, 2 + pick(3)):
                qty = Decimal(1 + pick(20))
                price = money(10, 500)
                lines.append((cono, orno, str(p * 10), f"ITEM{1 + pick(60):04d}", qty, price, qty * price))
                le.append(e)
    put("m3", "OOHEAD", ["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, head, he)
    m3_head, m3_he, m3_lines = list(head), list(he), list(lines)      # DL1: the documents Salesforce refers to, below
    put("m3", "OOLINE", ["CONO", "ORNO", "PONR", "ITNO", "ORQT", "SAPR", "LNAM"], ["string"] * 4 + [D, D, D], lines, le)

    # ---------------------------------------------------------------- Oracle E-Business Suite
    parties, pe, accts, ae = [], [], [], []
    tax_style = lambda e, v: [v, " ".join(v[i:i + 3] for i in range(0, len(v), 3)), v.lower()][e % 3]
    for e in EBS:
        pid = 5000 + e
        parties.append((pid, legal(e, long=True), tax_style(e, vat(e)), country(e),
                        None if e % 3 == 0 else f"www.{slug(e)}.example"))
        pe.append(e)
        accts.append((7000 + e, pid, ebs_number(e), legal(e, long=True), "A"))
        ae.append(e)
        if e in EBS_TWO_ACCOUNTS:
            accts.append((7100 + e, pid, ebs_number(e, second=True), legal(e, long=True) + " (Service)", "A"))
            ae.append(e)
    put("ebs", "HZ_PARTIES", ["PARTY_ID", "PARTY_NAME", "TAX_REFERENCE", "COUNTRY", "URL"], [B] + ["string"] * 4,
        parties, pe)
    put("ebs", "HZ_CUST_ACCOUNTS", ["CUST_ACCOUNT_ID", "PARTY_ID", "ACCOUNT_NUMBER", "ACCOUNT_NAME", "STATUS"],
        [B, B] + ["string"] * 3, accts, ae)
    head, lines, he, le, n = [], [], [], [], 0
    for (acc, _, _, _, _), e in zip(accts, ae):
        for _ in range(pick(4)):
            n += 1
            hid = 300000 + n
            head.append((hid, 60000 + n, acc, day(), 204))
            he.append(e)
            for p in range(1, 2 + pick(3)):
                qty = Decimal(1 + pick(20))
                lines.append((900000 + len(lines), hid, p, 2000 + pick(60), qty, money(10, 500), 204))
                le.append(e)
    put("ebs", "OE_ORDER_HEADERS_ALL", ["HEADER_ID", "ORDER_NUMBER", "SOLD_TO_ORG_ID", "ORDERED_DATE", "ORG_ID"],
        [B, B, B, "string", B], head, he)
    put("ebs", "OE_ORDER_LINES_ALL", ["LINE_ID", "HEADER_ID", "LINE_NUMBER", "INVENTORY_ITEM_ID", "ORDERED_QUANTITY",
                                      "UNIT_SELLING_PRICE", "ORG_ID"], [B, B, B, B, D, D, B], lines, le)

    # ---------------------------------------------------------------- Dynamics 365 (Dataverse)
    def accountnumber(e):
        if e == 30:
            return "100199"                        # points at an M3 customer that does not exist
        if 31 <= e <= 35 or e >= 44 and e != 83:
            return None                            # not filled in, and the prospects
        c = cuno(e)
        return [c, c.lstrip("0"), c + " ", " " + c.lstrip("0")][e % 4]

    def d365_vat(e):
        if e == 12:
            return f"{orgnr(e)[:6]}-{orgnr(e)[6:]}"   # the organisation number, not the VAT id
        if e == 41:
            return vat(e)                          # the group VAT id
        if e % 3 or e > 35:
            return None
        v = vat(e)
        return [v, v.lower()[:2] + " " + v[2:-2].lower() + " " + v[-2:].lower(), v[:2] + "-" + v[2:-2] + "-" + v[-2:]][(e // 3) % 3]

    acc, ae = [], []
    for i, e in enumerate(D365 + D365_TWICE):
        twice = i >= len(D365)
        name = legal(e) + (" (Region North)" if twice else "")
        acc.append((guid(), name, accountnumber(e), None if twice else d365_vat(e),
                    f"https://www.{slug(e)}.example/" if e % 2 == 0 else None, country(e)))
        ae.append(e)
    put("d365", "account", ["accountid", "name", "accountnumber", "new_vatnumber", "websiteurl", "address1_country"],
        ["string"] * 6, acc, ae)
    con, ce = [], []
    for (aid, *_), e in zip(acc, ae):
        k = len(con) + 1
        con.append((guid(), aid, "account", "Demo", f"Contact {k:04d}", f"contact{k:04d}@{slug(e)}.example"))
        ce.append(e)
    put("d365", "contact", ["contactid", "parentcustomerid", "parentcustomeridtype", "firstname", "lastname",
                            "emailaddress1"], ["string"] * 6, con, ce)
    so, sod, se_, sde = [], [], [], []
    for (aid, *_), e in zip(acc, ae):
        for _ in range(pick(3)):
            sid = guid()
            items = [(Decimal(1 + pick(10)), money(10, 500)) for _ in range(1 + pick(3))]
            total = sum(q * p for q, p in items)
            so.append((sid, f"ORD-{len(so) + 1:05d}-D", f"Order {len(so) + 1}", aid, "account", total, day()))
            se_.append(e)
            for q, p in items:
                sod.append((guid(), sid, guid(), q, p, q * p))
                sde.append(e)
    put("d365", "salesorder", ["salesorderid", "ordernumber", "name", "customerid", "customeridtype", "totalamount",
                               "datefulfilled"], ["string"] * 5 + [D, "string"], so, se_)
    put("d365", "salesorderdetail", ["salesorderdetailid", "salesorderid", "productid", "quantity", "priceperunit",
                                     "extendedamount"], ["string"] * 3 + [D, D, D], sod, sde)

    # ---------------------------------------------------------------- Salesforce
    def acc_number(e):
        if e == 71:
            return "100999"                        # mistyped
        if e in (72, 73) or e < 48 or e >= 80:
            return None
        v = ebs_number(e)
        return [v, f" {v} ", v][e % 3]

    def sf_vat(e):
        if e < 48 or e >= 80 or e % 2:
            return None
        v = vat(e)
        return v if e % 4 == 0 else v[:2] + " " + v[2:]

    def m3_no(e):
        if e > 7:
            return None
        c = cuno(e)
        return [c.lstrip("0"), c, " " + c][e % 3]

    sacc, sae = [], []
    for e in SFDC:
        name = base(e) if e < 10 else legal(e)     # the key accounts without their legal form
        site = [f"{slug(e)}.example", f"http://{slug(e)}.example", None][e % 3]
        sacc.append((sfid("001"), name, acc_number(e), sf_vat(e), m3_no(e), site, country(e)))
        sae.append(e)
    put("sfdc", "Account", ["Id", "Name", "AccountNumber", "VAT_Number__c", "M3_Customer_No__c", "Website",
                            "BillingCountry"], ["string"] * 7, sacc, sae)
    scon, sce = [], []
    for (aid, *_), e in zip(sacc, sae):
        k = len(scon) + 1
        scon.append((sfid("003"), aid, "Demo", f"Person {k:04d}", f"person{k:04d}@{slug(e)}.example"))
        sce.append(e)
    put("sfdc", "Contact", ["Id", "AccountId", "FirstName", "LastName", "Email"], ["string"] * 5, scon, sce)
    opp, oli, oe, le = [], [], [], []
    stages = ["Prospecting", "Proposal/Price Quote", "Closed Won", "Closed Lost"]
    for (aid, *_), e in zip(sacc + [(sfid("001"),)], sae + [None]):     # the last: an opportunity whose account is gone
        for _ in range(pick(3) + (1 if e is None else 0)):
            oid = sfid("006")
            items = [(Decimal(1 + pick(10)), money(10, 500)) for _ in range(1 + pick(3))]
            opp.append((oid, aid, f"Deal {len(opp) + 1}", stages[pick(4)], day(), sum(q * p for q, p in items)))
            oe.append(e)
            for q, p in items:
                oli.append((sfid("00k"), oid, sfid("01t"), q, p, q * p))
                le.append(e)

    # ---------------------------------------------------------------- DL1: document links (no random draw below)
    # The Nordic key accounts (0-9) order through Salesforce: an integration created each of their M3 orders from a
    # Salesforce Order and wrote the M3 order number back to Order.OrderReferenceNumber (rule D1), typed with a stray
    # space or a leading zero in some rows; three draft orders are not in M3 yet (empty reference). M3 keeps the
    # Salesforce order number in OOHEAD.CUOR for those orders, and the customer's own purchase order number for the
    # rest (D1 the other way: a finding). Order.PoNumber holds the customer's purchase order number, never an ERP
    # number (D1: a finding). The won opportunities carry M3_Order_No__c (rule D0): five values, too few to offer.
    aid_of = {e: a[0] for a, e in zip(sacc, sae)}
    orders, ore, cuor = [], [], {}
    total = {}
    for ln in m3_lines:
        total[(ln[0], ln[1])] = total.get((ln[0], ln[1]), 0) + ln[6]
    won = {}
    for k, ((oid, aid, name, stage, close, amt), e) in enumerate(zip(opp, oe)):
        if e is not None and e < 10 and stage == "Closed Won":
            won.setdefault(e, []).append(k)
    m3_no = [None] * len(opp)
    opp_of = {}
    for (cono, orno, cu, ordt), e in zip(m3_head, m3_he):
        if e is None or e not in aid_of or cono != "100":
            continue
        n = len(orders) + 1
        number = f"{100 + n:08d}"
        ks = won.get(e) or []
        opp_id = None
        if ks:
            k = ks.pop(0)
            m3_no[k] = orno
            opp_id = opp[k][0]
        ref = [orno, f" {orno}", f"0{orno}"][n % 3]
        orders.append((f"8015g0000{n:09d}", aid_of[e], opp_id, number, ref, f"PO-{e:02d}{n:03d}" if n % 2 == 0 else None,
                       "Activated", f"{ordt[:4]}-{ordt[4:6]}-{ordt[6:]}", total.get((cono, orno), Decimal(0))))
        ore.append(e)
        cuor[(cono, orno)] = number
    for e in (0, 3, 6):                            # drafts: not in M3 yet, no reference
        n = len(orders) + 1
        orders.append((f"8015g0000{n:09d}", aid_of[e], None, f"{100 + n:08d}", None, None, "Draft", "2026-11-02",
                       Decimal("150.00") * e + Decimal("90.00")))
        ore.append(e)
    opp = [o + (m3_no[k],) for k, o in enumerate(opp)]
    put("sfdc", "Opportunity", ["Id", "AccountId", "Name", "StageName", "CloseDate", "Amount", "M3_Order_No__c"],
        ["string"] * 5 + [D, "string"], opp, oe)
    put("sfdc", "OpportunityLineItem", ["Id", "OpportunityId", "Product2Id", "Quantity", "UnitPrice", "TotalPrice"],
        ["string"] * 3 + [D, D, D], oli, le)
    put("sfdc", "Order", ["Id", "AccountId", "OpportunityId", "OrderNumber", "OrderReferenceNumber", "PoNumber", "Status",
                          "EffectiveDate", "TotalAmount"], ["string"] * 8 + [D], orders, ore)
    m3_head = [h + (cuor.get((h[0], h[1])) or (f"PO{(i * 7919) % 100000:05d}" if i % 2 else None),)
               for i, h in enumerate(m3_head)]
    put("m3", "OOHEAD", ["CONO", "ORNO", "CUNO", "ORDT", "CUOR"], ["string"] * 5, m3_head, m3_he)
    return t, w
'''.strip("\n") + "\n"

# XSRC1 (27 December 2026): a fifth schema, `fortnox`, asked for by name (FIVE); the four schemas above are unchanged,
# row for row, and so is their notebook. A Swedish subsidiary keeps its books in Fortnox. Its `customers` table has only
# the columns the Fortnox source card names (fabric_backend/sources/fortnox.json: CustomerNumber, Name,
# OrganisationNumber, VATNumber, Email; the card marks the field names as not read again on Fortnox's page). It holds
# the Swedish customers of M3 company 100, one of M3 company 200's and two customers no other system knows, and:
# - the VAT id in three spellings (as it is, lower case, with spaces): M1 against M3's VRNO finds every one;
# - customer 9 twice (a second customer card with the same organisation number and VAT id): one-to-many, never joined;
# - its own customer numbers, a series that starts at 100100 like M3 company 100's but runs in its own order: Dynamics
#   365's account numbers (M3's numbers) find some of them by coincidence, and none of those is the same company;
# - Kilo Foods AB, whose name equals E-Business Suite's Kilo Foods Ltd after the legal form: M5, review only.
# No random draw: the rows are a function of the entity numbers, so the four schemas' draws are untouched.
FORTNOX_GENERATOR = r'''
FORTNOX = [e for e in M3_100 if country(e) == "SE"] + [84, 90, 91]   # 90, 91: only in Fortnox
FORTNOX_TWICE = [9]                                # a second customer card for the same company
FORTNOX_NAMES = {90: "Quebec Labs", 91: "Romeo Labs"}


def generate_fortnox(seed=30):
    """{"fortnox": {table: (columns, types, rows)}} and, apart, {"fortnox": {table: [entity per row]}}."""
    cust, ents = [], []
    rows = FORTNOX + FORTNOX_TWICE
    for i, e in enumerate(rows):
        number = str(100100 + len(rows) - 1 - i)       # the subsidiary's own series, in its own order
        if e in FORTNOX_NAMES:
            name, org, v, mail = FORTNOX_NAMES[e] + " AB", f"559{e:03d}-{(e * 41) % 10000:04d}", None, None
        else:
            name, org, v = legal(e), orgnr(e)[:6] + "-" + orgnr(e)[6:], vat(e)
            v = [v, v.lower(), v[:2] + " " + v[2:-2] + " " + v[-2:]][i % 3]
            mail = None if i % 4 == 3 else f"ekonomi@{slug(e)}.example"
        cust.append((number, name, org, v, mail))
        ents.append(e)
    t = {"customers": (["CustomerNumber", "Name", "OrganisationNumber", "VATNumber", "Email"], ["string"] * 5, cust)}
    return {"fortnox": t}, {"fortnox": {"customers": ents}}
'''.strip("\n") + "\n"
FIVE = SCHEMAS + ("fortnox",)

# XL1 (27 December 2026): suppliers and products, asked for by name (SUPPLY); the four schemas above are unchanged, row
# for row, and so is their notebook. The group buys in M3 and has acquired a German company that runs SAP and a Swedish
# one that runs Business Central. Three supplier masters and two product masters, with the knowledge packs' table and
# key names (concept_masters.py lists them): `m3.CIDMAS` (CONO, SUNO, SUNM, VRNO, CSCD: docs/M3-PACK-DESIGN.md, general
# knowledge, unverified), `sap.LFA1` (MANDT, LIFNR, NAME1 from the SAP pack; STCEG and LAND1, the VAT id and country,
# from cross_match's word list and general knowledge, unverified), `bc.VENDOR` (NO, NAME from the Dynamics 365 pack;
# VAT_REGISTRATION_NO and OUR_ACCOUNT_NO, Business Central's "VAT Registration No." and "Our Account No.", general
# knowledge, unverified), `sap.MARA` (MANDT, MATNR from the pack; EAN11, the GTIN) and `bc.ITEM` (NO from the pack;
# DESCRIPTION and GTIN, general knowledge, unverified). The known answer and the planted traps:
# - suppliers by VAT id (M1): every SAP and every Business Central supplier with a VAT id is an M3 supplier; the ids are
#   written in three spellings (as they are, lower case, with spaces); one SAP supplier has none;
# - duplicates: M3 has supplier 3 twice (a second supplier number with the same VAT id, for another payment address)
#   and SAP has material 12 twice (one GTIN on two material numbers): one-to-many, never joined, a warning;
# - the same number series: Business Central's OUR_ACCOUNT_NO (the customer number the group has at each vendor) is
#   key-shaped and its numbers start at 500100 like M3's supplier numbers, so M2 finds a few by coincidence; none of
#   those is the same company, and the share stays far below 95 %: a finding, never offered;
# - a look-alike: Lima Steel AB in M3 and Lima Steel GmbH in SAP are two companies with the same name after the legal
#   form (M5, review only);
# - products by GTIN (M1): SAP's EAN11 and Business Central's GTIN, as GTIN-13, GTIN-14 (a leading zero), GTIN-12
#   (UPC, which SAP holds as 13 digits) and with dashes; one Business Central item has a typo that breaks its GS1 check
#   digit (counted as a finding, never a match) and one has a GTIN-8 that only Business Central knows.
# No random draw: the rows are a function of the entity numbers, so the four schemas' draws are untouched.
SUPPLY_GENERATOR = r'''
SUPPLIER_NAMES = ["Alpha Steel", "Bravo Packaging", "Charlie Chemicals", "Delta Logistics", "Echo Electronics",
                  "Foxtrot Plastics", "Golf Paper", "Hotel Textiles", "India Glass", "Juliett Metals", "Kilo Pumps",
                  "Lima Steel", "Mike Bearings", "November Cables", "Oscar Valves", "Papa Fasteners", "Quebec Motors",
                  "Romeo Tools", "Sierra Coatings", "Tango Filters"]
SUP_COUNTRY = ["SE", "DE", "FI", "SE", "DE"]
M3_SUPPLIERS = list(range(0, 20))                  # the group's suppliers, M3 company 100
M3_SUPPLIER_TWICE = [3]                            # a second supplier number for the same company
SAP_SUPPLIERS = list(range(0, 20)) + [40, 41]      # 40: no VAT id; 41: Lima Steel GmbH, not the M3 Lima Steel AB
BC_SUPPLIERS = [0, 1, 2, 4, 6, 7, 9, 10]
SAP_PRODUCTS = list(range(0, 40))
SAP_PRODUCT_TWICE = [12]                           # one GTIN on two material numbers
BC_PRODUCTS = list(range(0, 40)) + [50]            # 50: a GTIN-8 only Business Central knows
BC_BAD_GTIN = [8]                                  # a typo: the GS1 check digit no longer holds


def sup_country(e):
    return "DE" if e == 41 else SUP_COUNTRY[e % 5]


def sup_name(e):
    base = SUPPLIER_NAMES[11] if e == 41 else SUPPLIER_NAMES[e % 20] if e < 20 else f"Zulu Supply {e}"
    return base + {"SE": " AB", "DE": " GmbH", "FI": " Oy"}[sup_country(e)]


def sup_vat(e):
    c = sup_country(e)
    return {"SE": f"SE556{700 + e:03d}{(e * 53) % 10000:04d}01", "DE": f"DE3{e * 7919 % 100000000:08d}",
            "FI": f"FI3{e * 4241 % 10000000:07d}"}[c]


def spelled(v, i):
    return [v, v.lower(), v[:2] + " " + v[2:-2] + " " + v[-2:]][i % 3]


def check_digit(body):
    return str((10 - sum(int(ch) * (3 if i % 2 == 0 else 1) for i, ch in enumerate(reversed(body))) % 10) % 10)


def gtin(e):
    """The product's GTIN as GS1 issues it: GTIN-12 (UPC) for every fifth, GTIN-8 for 50, GTIN-13 otherwise."""
    if e == 50:
        body = f"9{e:06d}"
    elif e % 5 == 4:
        body = f"0{36000 + e:05d}{e * 37 % 100000:05d}"
    else:
        body = f"73{1000 + e:04d}{e * 173 % 1000000:06d}"
    return body + check_digit(body)


def generate_supply(seed=30):
    """{"m3": {"CIDMAS": ...}, "sap": {...}, "bc": {...}} and, apart, the real supplier or product of each row."""
    cid, ce = [], []
    for i, e in enumerate(M3_SUPPLIERS + M3_SUPPLIER_TWICE):
        cid.append(("100", f"{500100 + e + (20 if i >= len(M3_SUPPLIERS) else 0)}", sup_name(e).upper(), sup_vat(e),
                    sup_country(e)))
        ce.append(f"S{e}")
    lfa1, le = [], []
    for i, e in enumerate(SAP_SUPPLIERS):
        lfa1.append(("100", f"{70000 + e * 3:010d}", sup_name(e), None if e == 40 else spelled(sup_vat(e), i),
                     sup_country(e)))
        le.append(f"S{e}")
    vend, ve = [], []
    for i, e in enumerate(BC_SUPPLIERS):
        vend.append((f"V{1000 + e}", sup_name(e), spelled(sup_vat(e), i + 1), str(500100 + (e * 7 + 3) % 40)))
        ve.append(f"S{e}")
    mara, me = [], []
    for i, e in enumerate(SAP_PRODUCTS + SAP_PRODUCT_TWICE):
        g = gtin(e)
        mara.append(("100", f"{(400000 + e + (100 if i >= len(SAP_PRODUCTS) else 0)):018d}", g if len(g) != 12 else "0" + g))
        me.append(f"P{e}")
    item, ie = [], []
    for i, e in enumerate(BC_PRODUCTS):
        g = gtin(e)
        if e in BC_BAD_GTIN:
            g = g[:-1] + str((int(g[-1]) + 1) % 10)
        elif e % 7 == 1 and e < 40:
            g = "0" + g                                  # written as a GTIN-14
        elif e % 7 == 2 and e < 40:
            g = g[:2] + "-" + g[2:7] + "-" + g[7:]       # with dashes
        item.append((f"1{e:04d}", f"Item {e}", g))
        ie.append(f"P{e}")
    t = {"m3": {"CIDMAS": (["CONO", "SUNO", "SUNM", "VRNO", "CSCD"], ["string"] * 5, cid)},
         "sap": {"LFA1": (["MANDT", "LIFNR", "NAME1", "STCEG", "LAND1"], ["string"] * 5, lfa1),
                 "MARA": (["MANDT", "MATNR", "EAN11"], ["string"] * 3, mara)},
         "bc": {"VENDOR": (["NO", "NAME", "VAT_REGISTRATION_NO", "OUR_ACCOUNT_NO"], ["string"] * 4, vend),
                "ITEM": (["NO", "DESCRIPTION", "GTIN"], ["string"] * 3, item)}}
    w = {"m3": {"CIDMAS": ce}, "sap": {"LFA1": le, "MARA": me}, "bc": {"VENDOR": ve, "ITEM": ie}}
    return t, w
'''.strip("\n") + "\n"
SUPPLY = SCHEMAS + ("sap", "bc")

# XDP1 (27 December 2026): the extended demo for the two data products across systems (cross_products.py, behind
# KRUSGRAPH_CROSS_PRODUCTS), asked for by name (`products=True`). Three tables are added and no other row changes: the
# four schemas' tables, the fortnox schema and both notebooks stay as they were. The names are the packs' (Dataverse
# INCIDENT and INVOICE, Salesforce CASE: fabric_backend/packs/), written as the schema writes its other tables, and
# the status values are Learn's (Dataverse entity reference, ms.date 2026-09-18, read 27 December 2026: incident
# statecode 0 Active, 1 Resolved, 2 Cancelled; invoice statecode 0 Active, 1 Closed (deprecated), 2 Paid,
# 3 Canceled). No random draw: the rows are a function of the rows above, so every other table is untouched.
# - d365.incident: 0 to 3 cases per account (by the account's row number), statecode cycling Active, Resolved,
#   Cancelled; two cases point at a contact (customeridtype contact), which no customer key reaches.
# - d365.invoice: one invoice for two orders in three (none for the third), for the order's customer and amount, half
#   the amount for every fifth; every seventh is Canceled, every fourth of the rest Paid.
# - sfdc.Case: 0 to 2 cases per account; no status column, so open cases are not counted for Salesforce.
PRODUCTS_GENERATOR = r'''
def _id(prefix, n):
    return f"{prefix}{n:08x}-0000-4000-a000-{(n * 7919) % 16 ** 12:012x}"


def generate_products(t):
    """{schema: {table: (columns, types, rows)}} to add to the four schemas' tables `t` (generate's first answer)."""
    acc = t["d365"]["account"][2]
    con = t["d365"]["contact"][2]
    inc = []
    for i, a in enumerate(acc):
        for k in range(i % 4):
            n = len(inc) + 1
            inc.append((_id("1c", n), f"CAS-{n:05d}-D", f"Case {n}", a[0], "account", (i + k) % 3,
                        f"2026-{1 + (i + k) % 10:02d}-{1 + (i * 3 + k) % 28:02d}"))
    for c in con[:2]:                                  # a case whose customer is a contact: no customer key reaches it
        n = len(inc) + 1
        inc.append((_id("1c", n), f"CAS-{n:05d}-D", f"Case {n}", c[0], "contact", 0, "2026-06-15"))
    inv = []
    for k, o in enumerate(t["d365"]["salesorder"][2]):
        if k % 3 == 2:
            continue
        n = len(inv) + 1
        state = 3 if n % 7 == 0 else 2 if n % 4 == 0 else 0
        amount = o[5] / 2 if n % 5 == 0 else o[5]
        inv.append((_id("1e", n), f"INV-{n:05d}-D", f"Invoice {n}", o[3], o[4], o[0], amount, state, o[6]))
    cases = []
    for i, a in enumerate(t["sfdc"]["Account"][2]):
        for k in range(i % 3):
            n = len(cases) + 1
            cases.append((f"5005g0000{n:09d}", f"{n:08d}", a[0], f"Question {n}", f"2026-{1 + (i + k) % 10:02d}-{1 + (i + 2 * k) % 28:02d}"))
    return {"d365": {
        "incident": (["incidentid", "ticketnumber", "title", "customerid", "customeridtype", "statecode", "createdon"],
                     ["string"] * 5 + ["bigint", "string"], inc),
        "invoice": (["invoiceid", "invoicenumber", "name", "customerid", "customeridtype", "salesorderid", "totalamount",
                     "statecode", "createdon"], ["string"] * 6 + ["decimal(15,2)", "bigint", "string"], inv)},
        "sfdc": {"Case": (["Id", "CaseNumber", "AccountId", "Subject", "CreatedDate"], ["string"] * 5, cases)}}
'''.strip("\n") + "\n"

# SVC1 (27 December 2026): a `zendesk` schema, asked for by name (SERVICE), read only with KRUSGRAPH_SERVICE_DESKS on
# (service_desks.py); the four schemas above are unchanged, row for row, and so is their notebook. The group's support
# desk runs Zendesk. Its three tables have the Zendesk pack's names (gated_packs/zendesk: organizations, users, tickets;
# the field names are read only from search summaries of Zendesk's API reference, unverified). The known answer and the
# planted traps:
# - external_id, the customer's own key: filled in for half the organizations (10 of 20), with M3's customer number in
#   three spellings (as it is, without leading zeros, with a leading space). All ten are M3 customers, so M0 against
#   M3's CUNO finds every one (offered for Accept). Seven of them are not in Dynamics 365 and three share a number with
#   E-Business Suite's and Salesforce's own series by coincidence, so M0 against those finds 3 of 10 each: findings;
# - the same name for different organizations: organization 95 is Kilo Tools AB, a Swedish company that is not Kilo
#   Tools Oy (entity 10, an M3 and Dynamics 365 customer); after the legal form the names are equal (M5, review only,
#   never offered), and no external_id says they are one;
# - tickets without an organization: two users have none, and their three tickets reach no customer.
# No random draw: the rows are a function of the entity numbers, so the four schemas' draws are untouched.
ZENDESK_GENERATOR = r'''
ZD_FILLED = [36, 37, 38, 39, 40, 42, 43, 0, 3, 6]  # external_id filled in: M3's customer number
ZD_EMPTY = [9, 12, 15, 18, 21, 24, 92, 93, 94, 95]  # external_id empty
ZD_NAMES = {92: "Papa Support AB", 93: "Quebec Support AB", 94: "Romeo Support AB", 95: "Kilo Tools AB"}
ZD_NO_ORG_USERS = 2


def zd_org_id(k):
    return 361000 + k


def generate_zendesk(seed=30):
    """{"zendesk": {table: (columns, types, rows)}} and, apart, {"zendesk": {table: [entity per row]}}."""
    orgs, oe, users, ue, tickets, te = [], [], [], [], [], []
    for k, e in enumerate(ZD_FILLED + ZD_EMPTY):
        if e in ZD_FILLED:
            c = cuno(e)
            ext = [c, c.lstrip("0"), " " + c.lstrip("0")][k % 3]
        else:
            ext = None
        orgs.append((zd_org_id(k), ZD_NAMES.get(e) or legal(e), ext, f"2026-0{1 + k % 9}-1{k % 10}"))
        oe.append(e)
        for j in range(1 + k % 2):
            n = len(users) + 1
            users.append((420000 + n, f"Requester {n:04d}", f"requester{n:04d}@{slug(e) if e not in ZD_NAMES else 'zd' + str(e)}.example",
                          zd_org_id(k), "end-user"))
            ue.append(e)
    for i in range(ZD_NO_ORG_USERS):
        n = len(users) + 1
        users.append((420000 + n, f"Requester {n:04d}", f"requester{n:04d}@mail.example", None, "end-user"))
        ue.append(None)
    status = ["new", "open", "pending", "hold", "solved", "closed"]
    for u, e in zip(users, ue):
        count = 2 if u[3] is None and u[0] % 2 else 1 if u[3] is None else 1 + u[0] % 3
        for j in range(count):
            n = len(tickets) + 1
            tickets.append((700000 + n, f"Question {n}", status[n % 6], u[0], u[3],
                            f"2026-{1 + n % 10:02d}-{1 + (n * 3) % 28:02d}"))
            te.append(e)
    B = "bigint"
    t = {"organizations": (["id", "name", "external_id", "updated_at"], [B, "string", "string", "string"], orgs),
         "users": (["id", "name", "email", "organization_id", "role"], [B, "string", "string", B, "string"], users),
         "tickets": (["id", "subject", "status", "requester_id", "organization_id", "created_at"],
                     [B, "string", "string", B, B, "string"], tickets)}
    return {"zendesk": t}, {"zendesk": {"organizations": oe, "users": ue, "tickets": te}}
'''.strip("\n") + "\n"
SERVICE = SCHEMAS + ("zendesk",)
# IDCHK1 (27 December 2026): check digits under M1 (id_checks.py, behind KRUSGRAPH_ID_CHECKS), asked for by name
# (`tables(schemas=IDS, ids=True)`); no other table, schema or notebook changes, and the notebook does not write these
# rows. The German SAP company and the Swedish Business Central company of the supply demo sell to the same customers.
# Two customer masters: `sap.KNA1` (MANDT, KUNNR, NAME1 from the SAP pack; LAND1 and STCEG, country and VAT id, general
# knowledge, unverified; ORGNR, LEI, GLN and IBAN invented for the demo: SAP keeps them elsewhere) and `bc.CUSTOMER`
# (NO, NAME from the Dynamics 365 pack; REGISTRATION_NUMBER, VAT_REGISTRATION_NUMBER and GLN, Business Central's
# "Registration Number", "VAT Registration No." and "GLN", general knowledge, unverified; LEI and IBAN invented for the
# demo). Every number is computed: it has the shape and the check digit of a real one and belongs to no company we
# know of. The known answer and the planted traps:
# - organisation numbers, Swedish (Luhn) and Norwegian (mod 11), written with a hyphen, with spaces, with the century
#   prefix 16 and with an SE prefix; the German customers have none;
# - the trap: two SAP customers and two other Business Central customers were entered with placeholder numbers from one
#   series, 556000-0002 and 556000-0003, whose check digits are wrong. Without the check they pair, four rows of
#   four different companies, and lift the share to 100 %, so Accept is offered and would join them; with the check
#   they never pair, are counted as findings, and the share falls below 95 %;
# - VAT ids, SE + organisation number + 01 and NO + organisation number + MVA, in three spellings: every one holds;
# - LEI for every fourth customer, in upper and lower case, with spaces;
# - GLN for every fifth; one Business Central GLN has a typo that breaks its GS1 check digit;
# - IBAN for every customer, in the printed groups of four or not; Business Central customer 11 pays from customer
#   10's account (a factoring company's), and one IBAN has a typo: "same bank account" is for review only.
IDS_GENERATOR = r"""
IDS_SAP = list(range(0, 24)) + [30, 31]            # 30, 31: placeholder organisation numbers
IDS_BC = list(range(0, 20)) + [32, 33]             # 32, 33: the same placeholders, other companies
IDS_PLACEHOLDER = {30: "5560000002", 31: "5560000003", 32: "5560000002", 33: "5560000003"}
IDS_BAD_GLN = [10]                                 # a typo in Business Central's GLN
IDS_BAD_IBAN = [3]                                 # a typo in Business Central's IBAN
IDS_SHARED_IBAN = {11: 10}                         # Business Central customer 11 pays from customer 10's account
ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def ids_country(e):
    return "DE" if e >= 30 and e not in IDS_PLACEHOLDER else ["SE", "NO", "DE"][e % 3] if e < 30 else "SE"


def ids_name(e):
    return f"{NATO[e % 20]} {['Trading', 'Systems'][e // 20 % 2]}" + {"SE": " AB", "NO": " AS", "DE": " GmbH"}[ids_country(e)]


def luhn_digit(body):
    for d in range(10):
        total = 0
        for i, ch in enumerate(reversed(body + str(d))):
            k = int(ch) * (2 if i % 2 else 1)
            total += k - 9 if k > 9 else k
        if total % 10 == 0:
            return str(d)


def mod11_digit(body):
    r = (11 - sum(int(ch) * w for ch, w in zip(body, (3, 2, 7, 6, 5, 4, 3, 2))) % 11) % 11
    return None if r == 10 else str(r)


def mod97(text):
    r = 0
    for ch in text:
        k = ALNUM.index(ch)
        r = (r * (10 if k < 10 else 100) + k) % 97
    return r


def ids_orgnr(e):
    if e in IDS_PLACEHOLDER:
        return IDS_PLACEHOLDER[e]
    c = ids_country(e)
    if c == "SE":
        body = f"559{900 + e:03d}{e * 7 % 1000:03d}"
        return body + luhn_digit(body)
    if c == "NO":
        n = 0
        while mod11_digit(f"9{e:03d}{(e * 31 + n) % 10000:04d}") is None:
            n += 1
        body = f"9{e:03d}{(e * 31 + n) % 10000:04d}"
        return body + mod11_digit(body)
    return None


def ids_vat(e):
    c, o = ids_country(e), ids_orgnr(e)
    if e in IDS_PLACEHOLDER:
        return None
    return {"SE": f"SE{o}01", "NO": f"NO{o}MVA", "DE": f"DE{300000000 + e * 23:09d}"}[c]


def ids_lei(e):
    if e % 4 or e >= 30:
        return None
    body = f"5299009Z{e:04d}IDCHK1"
    return body + f"{98 - mod97(body + '00'):02d}"


def ids_gln(e):
    if e % 5 or e >= 30:
        return None
    body = f"735999{e:06d}"
    return body + str((10 - sum(int(ch) * (3 if i % 2 == 0 else 1) for i, ch in enumerate(reversed(body))) % 10) % 10)


def ids_iban(e):
    c = ids_country(e)
    bban = {"SE": f"500{e:017d}", "NO": f"8601{e:07d}", "DE": f"37040044{e:010d}"}[c]
    check = 98 - mod97(bban + c + "00")
    return f"{c}{check:02d}{bban}"


def grouped(v):
    return " ".join(v[i:i + 4] for i in range(0, len(v), 4))


def generate_ids(seed=30):
    # {"sap": {"KNA1": ...}, "bc": {"CUSTOMER": ...}} and, apart, the real customer of each row
    kna1, ke = [], []
    for i, e in enumerate(IDS_SAP):
        o = ids_orgnr(e)
        org = None if o is None else [o, o[:6] + "-" + o[6:], "16" + o][i % 3] if ids_country(e) == "SE" else o
        lei, iban = ids_lei(e), ids_iban(e)
        kna1.append(("100", f"{20000 + e:010d}", ids_name(e), ids_country(e), org, ids_vat(e), lei, ids_gln(e),
                     iban if i % 2 else grouped(iban)))
        ke.append(f"C{e}")
    cust, ce = [], []
    for i, e in enumerate(IDS_BC):
        o, v = ids_orgnr(e), ids_vat(e)
        if o is not None and e not in IDS_PLACEHOLDER:
            o = [o[:6] + "-" + o[6:], "SE" + o, o[:3] + " " + o[3:6] + " " + o[6:]][i % 3] if ids_country(e) == "SE" \
                else [o, o[:3] + " " + o[3:6] + " " + o[6:]][i % 2]
        if v is not None:
            v = [v, v.lower(), v[:2] + " " + v[2:]][(i + 1) % 3]
        lei = ids_lei(e)
        lei = lei.lower() if lei and i % 8 == 4 else lei[:4] + " " + lei[4:] if lei else None
        gln = ids_gln(e)
        if gln and e in IDS_BAD_GLN:
            gln = gln[:-1] + str((int(gln[-1]) + 1) % 10)
        iban = ids_iban(IDS_SHARED_IBAN.get(e, e))
        if e in IDS_BAD_IBAN:
            iban = iban[:-1] + str((int(iban[-1]) + 1) % 10)
        cust.append((f"K{1000 + e}", ids_name(e), o, v, lei, gln, grouped(iban) if i % 3 == 0 else iban.lower() if i % 3 == 1 else iban))
        ce.append(f"C{e}")
    t = {"sap": {"KNA1": (["MANDT", "KUNNR", "NAME1", "LAND1", "ORGNR", "STCEG", "LEI", "GLN", "IBAN"], ["string"] * 9, kna1)},
         "bc": {"CUSTOMER": (["NO", "NAME", "REGISTRATION_NUMBER", "VAT_REGISTRATION_NUMBER", "LEI", "GLN", "IBAN"],
                             ["string"] * 7, cust)}}
    w = {"sap": {"KNA1": ke}, "bc": {"CUSTOMER": ce}}
    return t, w
""".strip("\n") + "\n"
IDS = ("sap", "bc")
FORTNOX_PAYMENTS = ("fortnox", "fortnox2")      # FNX2: asked for with payments=True (fortnox_payments.demo)

_NS: dict = {}
exec(compile(GENERATOR, "<multi_system_demo generator>", "exec"), _NS)
exec(compile(FORTNOX_GENERATOR, "<multi_system_demo fortnox generator>", "exec"), _NS)
exec(compile(SUPPLY_GENERATOR, "<multi_system_demo supply generator>", "exec"), _NS)
exec(compile(PRODUCTS_GENERATOR, "<multi_system_demo products generator>", "exec"), _NS)
exec(compile(ZENDESK_GENERATOR, "<multi_system_demo zendesk generator>", "exec"), _NS)
exec(compile(IDS_GENERATOR, "<multi_system_demo ids generator>", "exec"), _NS)


def _generate(seed: int, schemas, products: bool = False, ids: bool = False) -> tuple[dict, dict]:
    if ids:                                            # IDCHK1: the two customer masters with identifiers, alone
        t, w = _NS["generate_ids"](seed)
        return {k: t[k] for k in schemas}, {k: w[k] for k in schemas}
    t, w = _NS["generate"](seed)
    if "fortnox" in schemas:
        ft, fw = _NS["generate_fortnox"](seed)
        t, w = {**t, **ft}, {**w, **fw}
    if "sap" in schemas or "bc" in schemas:           # XL1: the suppliers and products, and M3's CIDMAS with them
        st, sw = _NS["generate_supply"](seed)
        t = {**t, "m3": {**t["m3"], **st["m3"]}, "sap": st["sap"], "bc": st["bc"]}
        w = {**w, "m3": {**w["m3"], **sw["m3"]}, "sap": sw["sap"], "bc": sw["bc"]}
    if "zendesk" in schemas:                           # SVC1: the zendesk schema, nothing else changes
        zt, zw = _NS["generate_zendesk"](seed)
        t, w = {**t, **zt}, {**w, **zw}
    if products:                                       # XDP1: three tables added, nothing else changes
        t = {k: dict(v) for k, v in t.items()}
        for schema, ts in _NS["generate_products"](t).items():
            t[schema].update(ts)
    return t, w


def tables(seed: int = SEED, schemas=SCHEMAS, products: bool = False, ids: bool = False,
           payments: bool = False) -> dict[str, dict[str, tuple[list[str], list[str], list[tuple]]]]:
    """{schema: {table: (columns, types, rows)}}: decimals as Decimal, dates as text, ids as int where bigint.
    `schemas=FIVE` adds the fifth schema, fortnox (XSRC1); `schemas=SUPPLY` the schemas sap and bc and M3's CIDMAS
    (XL1); `products=True` the extended demo's cases and invoices (XDP1: d365.incident, d365.invoice, sfdc.Case);
    `schemas=SERVICE` the zendesk schema (SVC1: organizations, users, tickets); `schemas=IDS, ids=True` only the two
    customer masters with identifiers and check digits (IDCHK1: sap.KNA1, bc.CUSTOMER); `schemas=FORTNOX_PAYMENTS,
    payments=True` the fortnox schema with its suppliers, invoices and payments and a second Fortnox company, fortnox2
    (FNX2, fortnox_payments.demo)."""
    t = _generate(seed, tuple(x for x in schemas if x != "fortnox2") if payments else schemas, products, ids)[0]
    if payments:
        from .fortnox_payments import demo
        extra = demo(t["fortnox"]["customers"][2])[0]
        t = {**t, "fortnox": {**t["fortnox"], **extra["fortnox"]}, "fortnox2": extra["fortnox2"]}
    return {k: t[k] for k in schemas}


def world(seed: int = SEED, schemas=SCHEMAS, ids: bool = False) -> dict[str, dict[str, list]]:
    """{schema: {table: [the real-world customer (an entity number) of each row, or None]}}: the ground truth's source,
    row for row with tables(). Never written by the notebook."""
    w = _generate(seed, schemas, ids=ids)[1]
    return {k: w[k] for k in schemas}


def counts(seed: int = SEED, schemas=SCHEMAS, products: bool = False) -> dict[str, int]:
    """{"schema.table": rows}."""
    return {f"{s}.{n}": len(v[2]) for s, ts in tables(seed, schemas, products).items() for n, v in ts.items()}


def _kind(k: str) -> str:
    return {"string": "nvarchar", "bigint": "bigint", "date": "date", "bit": "bit"}.get(k, "decimal")


def sqlite(seed: int = SEED, data: dict | None = None):
    """(Schema, execute): the four schemas ATTACHed on one in-memory SQLite connection, so `[m3].[OCUSMA]` is a two-part
    name as on the SQL analytics endpoint; the Schema is what multi_schema.read gives for the same schemas: two or more
    are combined (tables keyed `schema.table`, the Schema named `d365+sfdc+m3+ebs`), one is read as one schema (tables
    keyed by their own name, the Schema named after it). T-SQL's PATINDEX ('%[^0]%' only) and CHARINDEX are added, so
    the engine's T-SQL runs as written.

    DEMO2: with one schema (`data={"m3": ...}`) this used to combine it alone: the Schema was named `m3` and its tables
    `m3.OCUSMA`, a pair Dialect.table quotes as `[m3].[m3.OCUSMA]`, so every counting statement failed with `no such
    table` and nothing was counted. Two guards keep that from coming back unseen: every table of the Schema is read once
    through the same quoting before the pair is returned (a name that does not resolve raises DemoTableMissing), and a
    statement that names a table the demo does not have raises DemoTableMissing, and is listed on `execute.missing`,
    instead of passing for an empty answer (the engine still answers such an item "not counted")."""
    import sqlite3

    from .dialects import sqlite_sql
    from .multi_schema import combine
    from .schema import Schema
    con = sqlite3.connect(":memory:")
    con.create_function("PATINDEX", 2, _patindex, deterministic=True)
    con.create_function("CHARINDEX", 2, _charindex, deterministic=True)
    schemas = []
    for schema, ts in (data if data is not None else tables(seed)).items():
        con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
        info = []
        for name, (cols, kinds, rows) in ts.items():
            con.execute(f"CREATE TABLE [{schema}].[{name}] ({', '.join(f'[{c}]' for c in cols)})")
            con.executemany(f"INSERT INTO [{schema}].[{name}] VALUES ({','.join('?' * len(cols))})",
                            [tuple(float(v) if k.startswith("decimal") and v is not None else v for v, k in zip(r, kinds))
                             for r in rows])
            info += [(schema, name, c, _kind(k), i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]
        schemas.append(Schema.from_information_schema(info, schema=schema))
    missing: list[str] = []

    def execute(sql: str):
        try:
            cur = con.execute(sqlite_sql(sql))
        except sqlite3.OperationalError as e:
            if "no such table" not in str(e):
                raise
            missing.append(str(e).split("no such table:", 1)[1].strip())
            raise DemoTableMissing(f"the demo has no table {missing[-1]} ({e})") from e
        names = [d[0] for d in cur.description or []]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.connection = con
    execute.missing = missing
    out = combine(schemas) if len(schemas) > 1 else schemas[0] if schemas else Schema(schema="")
    _resolves(out, execute)
    return out, execute


class DemoTableMissing(LookupError):
    """DEMO2: a statement over the demo named a table it does not have (the one-schema helper once named them
    `[m3].[m3.OCUSMA]`). Raised by the demo's execute; never an empty answer."""


def _resolves(s, execute) -> None:
    """Every table of the Schema, quoted as the engine quotes it (Dialect.table), is a table of the connection: read once
    with no rows. A name that does not resolve raises DemoTableMissing before any plan is made over it."""
    from .dialects import TSQL
    for t in s:
        execute(TSQL.select("1", f" FROM {TSQL.table(s.schema, t.name)} WHERE 1 = 0"))
    execute.missing.clear()


def _patindex(pattern, text):
    """T-SQL's PATINDEX for the one pattern the engine sends, '%[^0]%': the first character that is not a zero."""
    if pattern != "%[^0]%":
        raise ValueError(f"PATINDEX: only '%[^0]%' is simulated, not {pattern!r}")
    if text is None:
        return None
    return next((i for i, ch in enumerate(str(text), 1) if ch != "0"), 0)


def _charindex(needle, text):
    """T-SQL's CHARINDEX(needle, text): 1-based, 0 when absent."""
    if needle is None or text is None:
        return None
    return str(text).find(str(needle)) + 1


# ------------------------------------------------------------------ the Fabric notebook --------------------------------

def notebook_cells(seed: int = SEED, schemas=SCHEMAS, products: bool = False) -> list[tuple[str, str]]:
    """A markdown cell, the parameters (DRY_RUN = True: generate and count, write nothing), the generator (GENERATOR
    verbatim) and the write cell. It writes only the four schemas, refuses dbo and the silver and gold schemas, and
    replaces a table only when this notebook wrote it (table property krusgraph.demo). `schemas=FIVE` (XSRC1) adds
    FORTNOX_GENERATOR and writes the fortnox schema too; the four-schema notebook is unchanged. `products=True` (XDP1)
    adds PRODUCTS_GENERATOR and writes its three tables too; without it the notebook is unchanged."""
    if products:
        return _products(notebook_cells(seed, schemas))
    if tuple(schemas) == FIVE:
        return _five(notebook_cells(seed))
    if tuple(schemas) == SUPPLY:
        return _supply(notebook_cells(seed))
    intro = ("# Krusgraph synthetic multi-system demo (four systems, one lakehouse)\n\n"
             "Synthetic, not data from any system: every company, person, number and address is made up (web sites and "
             "e-mail addresses under `.example`). Generated by `fabric_backend/multi_system_demo.py` (round MLC). Four "
             "schemas, one per system, with each system's own table and column names: `d365` (Dynamics 365 Sales, "
             "Dataverse), `sfdc` (Salesforce), `m3` (Infor M3) and `ebs` (Oracle E-Business Suite). The same customers "
             "appear in several systems, tied by the customer numbers and VAT ids a real company keeps, with planted "
             "difficulties (formats, look-alike names, orphans, one customer with two accounts).\n\n"
             "Then pick this lakehouse and the schemas d365, sfdc, m3 and ebs in your Krusgraph item: Check counts the "
             "links between the systems on the rows, and asks you before any of them is used.\n\n"
             "**DRY_RUN = True** (the default) generates the rows and prints the counts; nothing is written. Set "
             "DRY_RUN = False to write Delta tables in the four schemas only. dbo and the silver and gold schemas are "
             "refused, and a table this notebook did not write is never replaced.\n\n" + TRADEMARKS)
    params = (f"DRY_RUN = True                 # True: generate and count only; False: write the tables\n"
              f"SCHEMAS = {_py(list(SCHEMAS))}   # one schema per system; never dbo, silver or gold\n"
              f"SEED = {int(seed)}                     # the same seed gives the same rows")
    write = f'''# Write the tables (only when DRY_RUN is False), each as a Delta table in its system's schema.
from pyspark.sql.types import DecimalType, LongType, StringType, StructField, StructType

REFUSED = {_py(list(REFUSED_SCHEMAS))}
OWNER = "{OWNER}"
data, _truth_not_written = generate(SEED)
bad = [s for s in data if s.lower() in REFUSED or s not in SCHEMAS]
if bad:
    raise ValueError(f"schemas {{bad}} are refused. Nothing was written.")
for schema, ts in data.items():
    for name, (cols, kinds, rows) in ts.items():
        print(f"{{schema}}.{{name:22}} {{len(rows):6}} rows")
TABLE_FORMAT = globals().get("TABLE_FORMAT", "delta")


def q(*parts):
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


def ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("{OWNER_MARK}") == OWNER


def spark_type(k):
    return DecimalType(15, 2) if k.startswith("decimal") else LongType() if k == "bigint" else StringType()


if DRY_RUN:
    print("DRY_RUN = True: nothing was written. Set DRY_RUN = False to write the tables in", ", ".join(data))
else:
    targets = {{(s, n): q(s, n) for s, ts in data.items() for n in ts}}
    foreign = [t for t in targets.values() if not ours_or_absent(t)]
    if foreign:
        raise ValueError("these tables exist and were not written by this notebook: " + ", ".join(foreign) + ". Nothing was written.")
    for schema, ts in data.items():
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(schema)}}")
        for name, (cols, kinds, rows) in ts.items():
            st = StructType([StructField(c, spark_type(k), True) for c, k in zip(cols, kinds)])
            df = spark.createDataFrame(rows, st)
            df.write.mode("overwrite").format(TABLE_FORMAT).option("overwriteSchema", "true").saveAsTable(targets[(schema, name)])
            spark.sql(f"ALTER TABLE {{targets[(schema, name)]}} SET TBLPROPERTIES ('{OWNER_MARK}' = '{{OWNER}}')")
            print(targets[(schema, name)], spark.read.table(targets[(schema, name)]).count(), "rows written")'''
    return [("markdown", intro), ("parameters", params),
            ("code", "# The generator (fabric_backend/multi_system_demo.py, GENERATOR).\n" + GENERATOR), ("code", write)]


def _py(v) -> str:
    return json.dumps(v)


def _five(cells: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """XSRC1: the four-schema notebook with the fifth schema, fortnox: its words, its schema in SCHEMAS, its generator
    after GENERATOR and its rows added to what the write cell writes."""
    (_, intro), (_, params), (_, gen), (_, write) = cells
    intro = intro.replace("(four systems, one lakehouse)", "(five systems, one lakehouse)").replace(
        "Four schemas, one per system", "Five schemas, one per system").replace(
        "`m3` (Infor M3) and `ebs` (Oracle E-Business Suite).", "`m3` (Infor M3), `ebs` (Oracle E-Business Suite) and "
        "`fortnox` (Fortnox; only the columns the Fortnox source card names).").replace(
        "the schemas d365, sfdc, m3 and ebs", "the schemas d365, sfdc, m3, ebs and fortnox").replace(
        "in the four schemas only", "in the five schemas only").replace(
        "Infor M3 and Oracle E-Business Suite are trademarks", "Infor M3, Oracle E-Business Suite and Fortnox are trademarks")
    params = params.replace(_py(list(SCHEMAS)) + " ", _py(list(FIVE)))
    gen = gen + FORTNOX_GENERATOR
    write = write.replace("data, _truth_not_written = generate(SEED)\n",
                          "data, _truth_not_written = generate(SEED)\ndata.update(generate_fortnox(SEED)[0])\n")
    return [("markdown", intro), ("parameters", params), ("code", gen), ("code", write)]


def _supply(cells: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """XL1: the four-schema notebook with the suppliers and products: the schemas sap and bc, M3's CIDMAS, their words,
    SUPPLY_GENERATOR after GENERATOR and its rows merged into what the write cell writes."""
    (_, intro), (_, params), (_, gen), (_, write) = cells
    intro = intro.replace("(four systems, one lakehouse)", "(six systems, one lakehouse)").replace(
        "Four schemas, one per system", "Six schemas, one per system").replace(
        "`m3` (Infor M3) and `ebs` (Oracle E-Business Suite).", "`m3` (Infor M3, with its suppliers), `ebs` (Oracle "
        "E-Business Suite), `sap` (SAP suppliers and materials) and `bc` (Business Central vendors and items).").replace(
        "the schemas d365, sfdc, m3 and ebs", "the schemas d365, sfdc, m3, ebs, sap and bc").replace(
        "in the four schemas only", "in the six schemas only").replace(
        "Infor M3 and Oracle E-Business Suite are trademarks", "Infor M3, Oracle E-Business Suite, SAP and Business Central are trademarks")
    params = params.replace(_py(list(SCHEMAS)) + " ", _py(list(SUPPLY)))
    gen = gen + SUPPLY_GENERATOR
    write = write.replace("data, _truth_not_written = generate(SEED)\n",
                          "data, _truth_not_written = generate(SEED)\n"
                          "_supply = generate_supply(SEED)[0]\n"
                          "data = {**data, \"m3\": {**data[\"m3\"], **_supply[\"m3\"]}, \"sap\": _supply[\"sap\"], \"bc\": _supply[\"bc\"]}\n")
    return [("markdown", intro), ("parameters", params), ("code", gen), ("code", write)]


def _products(cells: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """XDP1: the notebook with the extended demo's cases and invoices: its words, PRODUCTS_GENERATOR after the
    generators and its three tables added to what the write cell writes."""
    (_, intro), (_, params), (_, gen), (_, write) = cells
    intro = intro.replace("\n\n**DRY_RUN = True**", "\n\nExtended for the data products across systems (round XDP1): "
                          "`d365.incident` and `d365.invoice` (Dataverse cases and invoices) and `sfdc.Case` (Salesforce "
                          "cases), made from the rows above; no other row changes.\n\n**DRY_RUN = True**", 1)
    gen = gen + PRODUCTS_GENERATOR
    write = write.replace("data, _truth_not_written = generate(SEED)\n",
                          "data, _truth_not_written = generate(SEED)\n"
                          "for _s, _ts in generate_products(data).items():\n    data[_s].update(_ts)\n", 1)
    return [("markdown", intro), ("parameters", params), ("code", gen), ("code", write)]


def notebook_source(seed: int = SEED, workspace_id: str = "", lakehouse_id: str = "", lakehouse_name: str = "",
                    schemas=SCHEMAS, products: bool = False) -> str:
    """notebook-content.py (fabricGitSource); with a lakehouse id, attached to it as the default lakehouse."""
    return _nb.fabric_source(notebook_cells(seed, schemas, products),
                             _nb.notebook_metadata(workspace_id, lakehouse_id, lakehouse_name))


def notebook_ipynb(seed: int = SEED, schemas=SCHEMAS, products: bool = False) -> dict:
    from .sap_demo36 import ipynb
    return ipynb(notebook_cells(seed, schemas, products))


def main(argv: list[str] | None = None) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m fabric_backend.multi_system_demo", description=__doc__.splitlines()[0])
    ap.add_argument("--ipynb", help="write the Fabric notebook as .ipynb (Import notebook in Fabric)")
    ap.add_argument("--source", help="write the notebook as notebook-content.py (fabricGitSource)")
    a = ap.parse_args(argv)
    if a.ipynb:
        Path(a.ipynb).write_text(json.dumps(notebook_ipynb(), indent=1) + "\n", encoding="utf-8")
    if a.source:
        Path(a.source).write_text(notebook_source(), encoding="utf-8")
    if not (a.ipynb or a.source):
        for k, n in counts().items():
            print(f"{k:28} {n:6}")


if __name__ == "__main__":
    main()
