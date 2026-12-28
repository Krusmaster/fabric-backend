"""E2E2 (27 December 2026): a second invented company, Zulu Pumpen GmbH, with the known answer written before any tool of
Krusgraph read it (the commit that adds this file comes first). It differs from the first one (one_company.py) on
purpose, so the score measures the rules and not the example. docs/EXAMPLE-SECOND-COMPANY.md walks through it.

SYNTHETIC. Every company, person, number and amount is made up. VAT numbers are DE999000nnn and SE9999..., the EANs begin
with 20 (a GS1 prefix for numbers used inside a company). None was looked up in a register.

The story. Zulu Pumpen makes pumps. Two legal units share one SAP client: company code 1000 (Germany, EUR, sales
organisations 1000 and 1100) and 2000 (Sweden, SEK, sales organisation 2000); some customers are invoiced in USD. Sales,
purchasing, stock and finance are in SAP (`sap`), the sales team works in Dynamics 365 Sales, landed from Dataverse
(`crm`), and dealers order in Zulu's own order portal, a SQL Server database that is not in Fabric. `export()` is the
file its administrator would send (docs/DB-EXPORT.md); `portal` is the same database after it has landed, where a
lakehouse no longer declares any key.

What this company has and the first one lacks: composite keys with a client column (MANDT) and one row set of a second
client; document numbers that repeat between the company codes; numbers with leading zeros in SAP and without them
elsewhere, once as a whole number; two company codes, three currencies; lookups that point at one of two tables
(parentcustomerid, customerid, ownerid) and tables that point at themselves; German and English names side by side;
rows deleted softly (IsDelete, IstGeloescht); a customer history with validity dates; a junction table; code lists, one
of them holding several lists; an order date and a delivery date against one calendar; and Employees.CategoryId, a pay
category whose name says it is a product category.
"""
from __future__ import annotations

import json
from decimal import Decimal
from functools import lru_cache

from fabric_backend import id_checks
from fabric_backend.concept_masters import gtin_check_digit

D = Decimal
SCHEMAS = ("sap", "crm", "portal")
SCHEMA = "+".join(SCHEMAS)
SWITCHES = ("KRUSGRAPH_INGEST_PLAN", "KRUSGRAPH_CARD_MASTERS", "KRUSGRAPH_CONCEPT_MASTERS", "KRUSGRAPH_ID_CHECKS",
            "KRUSGRAPH_PLAN_MATCHES", "KRUSGRAPH_DB_EXPORT")
CLIENT, TEST = "100", "200"

# ================================================================================================= the known answer
ERRORS = {
    "test_client_row": "customer 10001 and one order of the test client 200 are in the extract, with numbers client 100 uses too",
    "duplicate_customer": "customer C3 has two SAP records, 10003 and 10020, with one VAT number",
    "orphan_order_line": "one line in the order portal belongs to order 5099, which does not exist",
    "unknown_material": "the portal's article A-4721 names SAP material 4799, which does not exist (4721 is meant)",
    "deleted_won_opportunity": "a won opportunity of 9,999 EUR is deleted in Dynamics 365 and still a row in the lake",
    "two_current_rows": "the portal's history has two current rows for customer 00004",
    "billing_not_posted": "billing document 90000012 names an accounting document that is not in the ledger",
    "wrong_currency": "billing document 90000006 is in USD, and its accounting document says EUR with the same amount",
    "duplicate_supplier_invoice": "supplier invoice LX-77 is posted twice, on documents 5105000003 and 5105000006",
    "unbalanced_document": "the accounting document of supplier invoice 5105000004 lacks its tax line and does not balance",
}

# every table's key, as a person who knows the three systems would write it
KEYS = {
    "sap": {
        "T001": ["MANDT", "BUKRS"], "T001W": ["MANDT", "WERKS"], "TVKO": ["MANDT", "VKORG"], "TVTW": ["MANDT", "VTWEG"],
        "TSPA": ["MANDT", "SPART"], "KNA1": ["MANDT", "KUNNR"], "KNB1": ["MANDT", "KUNNR", "BUKRS"],
        "KNVV": ["MANDT", "KUNNR", "VKORG", "VTWEG", "SPART"], "KNVK": ["MANDT", "PARNR"], "MARA": ["MANDT", "MATNR"],
        "MAKT": ["MANDT", "MATNR", "SPRAS"], "MARD": ["MANDT", "MATNR", "WERKS", "LGORT"], "LFA1": ["MANDT", "LIFNR"],
        "LFB1": ["MANDT", "LIFNR", "BUKRS"], "EKKO": ["MANDT", "EBELN"], "EKPO": ["MANDT", "EBELN", "EBELP"],
        "EKBE": ["MANDT", "EBELN", "EBELP", "ZEKKN", "VGABE", "GJAHR", "BELNR", "BUZEI"], "RBKP": ["MANDT", "BELNR", "GJAHR"],
        "RSEG": ["MANDT", "BELNR", "GJAHR", "BUZEI"], "VBAK": ["MANDT", "VBELN"], "VBAP": ["MANDT", "VBELN", "POSNR"],
        "LIKP": ["MANDT", "VBELN"], "LIPS": ["MANDT", "VBELN", "POSNR"], "VBRK": ["MANDT", "VBELN"],
        "VBRP": ["MANDT", "VBELN", "POSNR"], "BKPF": ["MANDT", "BUKRS", "BELNR", "GJAHR"],
        "BSEG": ["MANDT", "BUKRS", "BELNR", "GJAHR", "BUZEI"], "SKB1": ["MANDT", "BUKRS", "SAKNR"]},
    "crm": {t: [t + "id"] for t in ("account", "contact", "opportunity", "opportunityproduct", "product", "systemuser", "team",
                                    "transactioncurrency")},
    "portal": {
        "Kunden": ["KundenNr"], "CustomerHistory": ["CustomerSK"], "Artikel": ["ArtikelNr"], "Categories": ["CategoryId"],
        "ArtikelCategories": ["ArtikelNr", "CategoryId"], "Bestellungen": ["BestellNr"],
        "BestellPositionen": ["BestellNr", "PosNr"], "OrderStatus": ["StatusCode"], "Codes": ["ListName", "Code"],
        "Employees": ["EmployeeId"], "Kalender": ["DatumKey"]},
}

# "TABLE.COL+COL > TABLE": every link inside a system. SAP's are written without MANDT, which is in each of them
_LINKS = {
    "sap": """TVKO.BUKRS > T001; KNB1.KUNNR > KNA1; KNB1.BUKRS > T001; KNB1.BUKRS+AKONT > SKB1; KNVV.KUNNR > KNA1; KNVV.VKORG > TVKO;
        KNVV.VTWEG > TVTW; KNVV.SPART > TSPA; KNVK.KUNNR > KNA1; MAKT.MATNR > MARA; MARD.MATNR > MARA; MARD.WERKS > T001W; LFB1.LIFNR > LFA1;
        LFB1.BUKRS > T001; LFB1.BUKRS+AKONT > SKB1; EKKO.LIFNR > LFA1; EKKO.BUKRS > T001; EKKO.LIFNR+BUKRS > LFB1; EKPO.EBELN > EKKO;
        EKPO.MATNR > MARA; EKPO.WERKS > T001W; EKBE.EBELN+EBELP > EKPO; RBKP.LIFNR > LFA1; RBKP.BUKRS > T001; RBKP.LIFNR+BUKRS > LFB1;
        RSEG.BELNR+GJAHR > RBKP; RSEG.EBELN+EBELP > EKPO; RSEG.MATNR > MARA; VBAK.KUNNR > KNA1; VBAK.VKORG > TVKO; VBAK.VTWEG > TVTW;
        VBAK.SPART > TSPA; VBAK.KUNNR+VKORG+VTWEG+SPART > KNVV; VBAP.VBELN > VBAK; VBAP.MATNR > MARA; VBAP.WERKS > T001W; LIKP.KUNNR > KNA1;
        LIKP.KUNAG > KNA1; LIKP.VKORG > TVKO; LIPS.VBELN > LIKP; LIPS.MATNR > MARA; LIPS.WERKS > T001W; LIPS.VGBEL+VGPOS > VBAP;
        VBRK.BUKRS > T001; VBRK.VKORG > TVKO; VBRK.KUNAG > KNA1; VBRK.KUNRG > KNA1; VBRK.KUNRG+BUKRS > KNB1; VBRK.BUKRS+BELNR+GJAHR > BKPF;
        VBRP.VBELN > VBRK; VBRP.MATNR > MARA; VBRP.AUBEL+AUPOS > VBAP; VBRP.VGBEL+VGPOS > LIPS; BKPF.BUKRS > T001;
        BSEG.BUKRS+BELNR+GJAHR > BKPF; BSEG.BUKRS+HKONT > SKB1; BSEG.KUNNR > KNA1; BSEG.LIFNR > LFA1; BSEG.KUNNR+BUKRS > KNB1;
        BSEG.LIFNR+BUKRS > LFB1; SKB1.BUKRS > T001""",
    "crm": """account.parentaccountid > account; account.primarycontactid > contact; opportunity.parentaccountid > account;
        opportunity.transactioncurrencyid > transactioncurrency; opportunityproduct.opportunityid > opportunity;
        opportunityproduct.productid > product; systemuser.parentsystemuserid > systemuser""",
    "portal": """CustomerHistory.KundenNr > Kunden; Artikel.VorgaengerNr > Artikel; Categories.ParentCategoryId > Categories;
        ArtikelCategories.ArtikelNr > Artikel; ArtikelCategories.CategoryId > Categories; Bestellungen.KundenNr > Kunden;
        Bestellungen.EmployeeId > Employees; Bestellungen.StatusCode > OrderStatus; Bestellungen.BestellDatumKey > Kalender;
        Bestellungen.LieferDatumKey > Kalender; BestellPositionen.BestellNr > Bestellungen; BestellPositionen.ArtikelNr > Artikel;
        Employees.ManagerId > Employees""",
}
# links that hold only for some rows: which table the lookup means, or which list the code is in
_FILTERED = {
    "sap": "EKBE.BELNR+GJAHR > RBKP",
    "crm": """account.ownerid > systemuser; account.ownerid > team; contact.parentcustomerid > account; contact.parentcustomerid > contact;
        opportunity.customerid > account; opportunity.customerid > contact; opportunity.ownerid > systemuser; opportunity.ownerid > team""",
    "portal": "CustomerHistory.Kundengruppe > Codes",
}
WRONG_BY_NAME = "portal.Employees.CategoryId > portal.Categories"


def _parse(text: str, schema: str) -> set[str]:
    out = set()
    for part in text.replace("\n", " ").split(";"):
        a, b = (x.strip() for x in part.split(">"))
        t, cols = a.split(".")
        out.add(f"{schema}.{t}.{'+'.join(sorted(cols.split('+')))} > {schema}.{b}")
    return out


def links(schema: str, filtered: bool = False) -> set[str]:
    """The links of one system as "sap.VBAP.VBELN > sap.VBAK", columns sorted, SAP's client left out."""
    return _parse((_FILTERED if filtered else _LINKS)[schema], schema)


# columns that hold a named person's data. Company names, addresses and switchboard numbers are not counted either way
PERSONAL = {
    "sap": {"KNVK.NAMEV", "KNVK.NAME1", "KNVK.TELF1", "KNA1.ERNAM", "VBAK.ERNAM", "EKKO.ERNAM", "BKPF.USNAM"},
    "crm": {"contact.fullname", "contact.firstname", "contact.lastname", "contact.emailaddress1", "contact.telephone1",
            "contact.birthdate", "systemuser.fullname", "systemuser.internalemailaddress"},
    "portal": {"Kunden.Ansprechpartner", "Kunden.EMail", "Kunden.Telefon", "Employees.FullName", "Employees.Email"},
}
PERSONAL_EITHER = {
    "sap": {"KNA1.NAME1", "KNA1.STRAS", "KNA1.PSTLZ", "KNA1.ORT01", "KNA1.STCEG", "KNA1.TELF1", "LFA1.NAME1", "LFA1.ORT01", "LFA1.STCEG",
            "T001.ORT01"},
    "crm": {"account.name", "account.telephone1", "account.zp_vatid"},
    "portal": {"Kunden.Firma", "Kunden.Strasse", "Kunden.PLZ", "Kunden.Ort", "Kunden.UStIdNr"},
}

# ================================================================================================= the master data
# name in SAP, in Dynamics 365, in the portal (None: not there), country, company codes, currency
CUSTOMERS = (
    ("Ankerwurz GmbH", "Ankerwurz", "Ankerwurz GmbH", "DE", ("1000",), "EUR"),
    ("Birkensee AG", "Birkensee AG", "Birkensee AG", "DE", ("1000",), "EUR"),
    ("Distelhof GmbH", "Distelhof GmbH", "Distelhof GmbH", "DE", ("1000",), "EUR"),
    ("Eichtal GmbH & Co. KG", "Eichtal", "Eichtal GmbH & Co KG", "DE", ("1000",), "EUR"),
    ("Farnau GmbH", None, "Farnau GmbH", "DE", ("1000",), "EUR"),
    ("Granbyport Inc", "Granbyport Inc.", None, "US", ("1000",), "USD"),
    ("Hagtornby AB", "Hagtornby AB", "Hagtornby AB", "SE", ("2000",), "SEK"),
    ("Idegransvik AB", "Idegransvik", None, "SE", ("2000",), "SEK"),
    ("Järneksund AB", "Järneksund AB", "Jarneksund AB", "SE", ("1000", "2000"), "SEK"),
    ("Kastanjelid AB", None, "Kastanjelid AB", "SE", ("2000",), "SEK"),
    ("Lupinental GmbH", "Lupinental GmbH", None, "DE", ("1000",), "EUR"),
    ("Moosgrund GmbH", "Moosgrundt", "Moosgrund GmbH", "DE", ("1000",), "EUR"),
)
DUPLICATE = 2                                              # C3 has a second SAP record
KUNNR = [f"{10001 + i:010d}" for i in range(12)]
KUNNR_SECOND = "0000010020"
SUPPLIERS = (("Lorchguss GmbH", "DE", ("1000",), "EUR"), ("Nordvinge AB", "SE", ("2000",), "SEK"), ("Kaltbrunn AG", "DE", ("1000",), "EUR"),
             ("Pinevale Corp", "US", ("1000",), "USD"))
LIFNR = [f"{70001 + i:010d}" for i in range(4)]
# material number, German text, English text, EUR price, in Dynamics, in the portal
MATERIALS = (("4711", "Kreiselpumpe", "Centrifugal pump", 1200, True, True), ("4712", "Tauchpumpe", "Submersible pump", 1800, True, True),
             ("4713", "Motor", "Motor", 640, True, True), ("4720", "Dichtung", "Seal", 35, True, True), ("4721", "Flachdichtung", "Gasket", 12, False, True),
             ("4730", "Ventil", "Valve", 210, False, True), ("4731", "Rohr", "Pipe", 48, False, True), ("ZP-900", "Steuerung", "Control unit", 900, True, False))
FACTOR = {"EUR": 1, "SEK": 11, "USD": D("1.10")}           # a price list per currency, not a daily rate
RATE = {"EUR": D(1), "SEK": D(1), "USD": D("0.90")}         # document currency to the company code's own
COMPANY = {"1000": ("Zulu Pumpen GmbH", "EUR", "DE"), "2000": ("Zulu Pumpar AB", "SEK", "SE")}
ORG = {"1000": "1000", "1100": "1000", "2000": "2000"}      # sales organisation -> company code
PLANT = {"1000": "1010", "2000": "2010"}


def matnr(n: str) -> str:
    return n.zfill(18) if n.isdigit() else n


def ean(i: int) -> str:
    body = f"2077000{i + 1:05d}"
    return body + str(gtin_check_digit(body))


def vat(i: int, land: str, base: int = 0) -> str | None:
    if land == "SE":
        body = f"9999{base + i:02d}{(i * 71 + base) % 1000:03d}"
        return f"SE{body}{id_checks.luhn_check_digit(body)}01"
    return f"DE999000{base + i:03d}" if land == "DE" else None


def guid(kind: int, n: int) -> str:
    return f"{kind:02x}e2e200-0000-4000-8000-{n:012d}"


# order k: customer, sales organisation, currency, lines (material, quantity), ordered in the portal
ORDERS = (
    (0, "1000", "EUR", ((0, 2), (3, 10)), True), (1, "1000", "EUR", ((1, 1),), True), (2, "1000", "EUR", ((2, 3), (4, 20)), True),
    (3, "1100", "EUR", ((0, 1), (5, 4), (6, 6)), True), (4, "1100", "EUR", ((1, 2),), True), (5, "1100", "USD", ((0, 5), (7, 1)), False),
    (6, "2000", "SEK", ((2, 2),), True), (7, "2000", "SEK", ((0, 1), (4, 50)), False), (8, "2000", "SEK", ((1, 1), (3, 12)), True),
    (8, "1000", "EUR", ((5, 10),), False), (9, "2000", "SEK", ((6, 30),), True), (10, "1000", "EUR", ((7, 2),), False),
    (11, "1000", "EUR", ((0, 1),), True), (0, "1000", "EUR", ((4, 100), (3, 5)), False))
BILLED = 12                                                # the first twelve orders are delivered and billed
CREDIT = (1, 500)                                          # a credit memo of 500 EUR to C2, positive in VBRK as SAP writes it
# supplier, company code, currency, lines (material, quantity, price)
PURCHASES = ((0, "1000", "EUR", ((2, 40, 300), (3, 200, 14))), (1, "2000", "SEK", ((6, 100, 220),)), (2, "1000", "EUR", ((4, 500, 5),)),
             (3, "1000", "USD", ((7, 10, 450),)), (0, "1000", "EUR", ((5, 60, 95),)))
INVOICED_PO = (0, 1, 2, 3)                                 # the fifth is ordered, not yet delivered or invoiced
STOCK = {(0, "1010"): 14, (1, "1010"): 6, (2, "1010"): 52, (3, "1010"): 310, (4, "1010"): 780, (5, "1010"): 25, (7, "1010"): 12,
         (0, "2010"): 5, (2, "2010"): 9, (6, "2010"): 140}


def price(m: int, cur: str) -> Decimal:
    return (D(MATERIALS[m][3]) * FACTOR[cur]).quantize(D("0.01"))


def net(k: int) -> Decimal:
    _, _, cur, lines, _ = ORDERS[k]
    return sum(price(m, cur) * q for m, q in lines)


def _tax(amount, land) -> Decimal:
    return (amount * {"DE": D("0.19"), "SE": D("0.25")}.get(land, D(0))).quantize(D("0.01"))


# ================================================================================================= the tables
S, N, M, DATE, BIT = "string", "bigint", "decimal(18,2)", "date", "bit"
SYS = ["Id", "IsDelete", "SinkCreatedOn", "SinkModifiedOn", "versionnumber"]


def _t(spec: str, rows: list) -> tuple:
    """"MANDT KUNNR NETWR:M" -> (columns, kinds, rows)."""
    cols, kinds = [], []
    for w in spec.split():
        c, _, k = w.partition(":")
        cols.append(c)
        kinds.append({"": S, "N": N, "M": M, "D": DATE, "B": BIT}[k])
    assert all(len(r) == len(cols) for r in rows), spec
    return cols, kinds, [tuple(r) for r in rows]


def _sap() -> dict:
    c = CLIENT
    kna1, knb1, knvv, knvk = [], [], [], []
    for i, (name, _, _, land, bukrs, cur) in enumerate(CUSTOMERS):
        kna1.append((c, KUNNR[i], name, f"Werkstr. {i + 1}", f"{99000 + i}", "Musterort", land, vat(i + 1, land) or "", f"+00 000 {i + 1:04d}", "", "MMUSTER"))
        knb1 += [(c, KUNNR[i], b, "0000140000", "Z030") for b in bukrs]
        knvv += [(c, KUNNR[i], o, "10", "00", cur) for o, b in ORG.items() if b in bukrs]
    kna1 += [(c, KUNNR_SECOND, "Distelhof GmbH Werk 2", "Werkstr. 90", "99090", "Musterort", "DE", vat(DUPLICATE + 1, "DE"), "", "", "TBEISPIEL"),
             (TEST, KUNNR[0], "Testkunde bitte nicht nutzen", "", "", "", "DE", "", "", "", "TESTUSER")]
    knb1.append((c, KUNNR_SECOND, "1000", "0000140000", "Z030"))
    knvv.append((c, KUNNR_SECOND, "1000", "10", "00", "EUR"))
    knvk += [(c, f"{k + 1:010d}", KUNNR[k], f"Vorname{k + 1}", f"Nachname{k + 1}", f"+00 000 9{k + 1:03d}") for k in range(5)]
    vbak, vbap, likp, lips, vbrk, vbrp, bkpf, bseg = [], [], [], [], [], [], [], []
    seq = {"1000": 0, "2000": 0}

    def post(bukrs, blart, day, cur, ref, rows, name="FIBATCH") -> str:
        """One accounting document: rows of (account, S or H, amount in document currency, customer, supplier). Numbers start
        again in each company code, as SAP's do."""
        seq[bukrs] += 1
        belnr = f"{(1800000000 if blart == 'RV' else 5100000000) + seq[bukrs]:010d}"
        own = COMPANY[bukrs][1]
        bkpf.append((c, bukrs, belnr, "2027", blart, day, day, cur, own, ref, name))
        rate = RATE[ref_cur(cur)] if own == "EUR" else D(1)
        for n, (acc, sh, amount, ku, li) in enumerate(rows, 1):
            bseg.append((c, bukrs, belnr, "2027", f"{n:03d}", "D" if ku else "K" if li else "S", sh, (amount * rate).quantize(D("0.01")), amount, acc, ku, li))
        return belnr
    ref_cur = lambda cur: cur
    for k, (cust, org, cur, lines, portal) in enumerate(ORDERS):
        vbeln, bukrs, day = f"{80000001 + k:010d}", ORG[org], f"202701{4 + k:02d}"
        plant, land = PLANT[bukrs], CUSTOMERS[cust][3]
        vbak.append((c, vbeln, day, f"202702{1 + k:02d}", "TA", org, "10", "00", KUNNR[cust], cur, net(k), str(5001 + k) if portal else f"PO-{k + 1}", "VERKAUF1"))
        for j, (m, q) in enumerate(lines, 1):
            vbap.append((c, vbeln, f"{j * 10:06d}", matnr(MATERIALS[m][0]), plant, D(q), "ST", price(m, cur), price(m, cur) * q, cur))
        if k >= BILLED:
            continue
        dlv, bil = f"{85000001 + k:010d}", f"{90000001 + k:010d}"
        likp.append((c, dlv, KUNNR[cust], KUNNR[cust], org, f"202702{1 + k:02d}"))
        amount, tax = net(k), _tax(net(k), "DE" if bukrs == "1000" and land == "DE" else "SE" if bukrs == "2000" else "")
        for j, (m, q) in enumerate(lines, 1):
            lips.append((c, dlv, f"{j * 10:06d}", matnr(MATERIALS[m][0]), plant, D(q), vbeln, f"{j * 10:06d}"))
            vbrp.append((c, bil, f"{j * 10:06d}", matnr(MATERIALS[m][0]), D(q), price(m, cur) * q, vbeln, f"{j * 10:06d}", dlv, f"{j * 10:06d}"))
        if k == 11:                                            # planted: billing_not_posted
            belnr = "1800000099"
        else:
            rows = [("0000140000", "S", amount + tax, KUNNR[cust], ""), ("0000800000", "H", amount, "", "")]
            belnr = post(bukrs, "RV", f"202702{2 + k:02d}", "EUR" if k == 5 else cur, bil,    # planted: wrong_currency (k == 5)
                         rows + ([("0000175000", "H", tax, "", "")] if tax else []))
            if k == 5:                                         # the amounts were taken over as if they were euros
                for x in range(len(bseg) - len(rows), len(bseg)):
                    bseg[x] = bseg[x][:7] + (bseg[x][8],) + bseg[x][8:]
        vbrk.append((c, bil, "F2", "M", f"202702{2 + k:02d}", bukrs, org, KUNNR[cust], KUNNR[cust], cur, amount, tax, belnr, "2027"))
    cust, amount = CREDIT[0], D(CREDIT[1])
    tax = _tax(amount, "DE")
    belnr = post("1000", "RV", "20270220", "EUR", "0090000013", [("0000140000", "H", amount + tax, KUNNR[cust], ""), ("0000800000", "S", amount, "", ""),
                                                             ("0000175000", "S", tax, "", "")])
    vbrk.append((c, "0090000013", "G2", "O", "20270220", "1000", "1000", KUNNR[cust], KUNNR[cust], "EUR", amount, tax, belnr, "2027"))
    vbrp.append((c, "0090000013", "000010", matnr("4712"), D(0), amount, "0080000002", "000010", "", ""))
    # planted: the test client's order, with a number client 100 uses too
    vbak.append((TEST, "0080000001", "20270101", "20270101", "TA", "1000", "10", "00", KUNNR[0], "EUR", D(77777), "TEST", "TESTUSER"))
    vbap.append((TEST, "0080000001", "000010", matnr("4711"), "1010", D(1), "ST", D(77777), D(77777), "EUR"))
    lfa1 = [(c, LIFNR[i], n, "Musterstadt", land, vat(i + 1, land, 50) or "", "") for i, (n, land, _, _) in enumerate(SUPPLIERS)]
    lfb1 = [(c, LIFNR[i], b, "0000160000") for i, s in enumerate(SUPPLIERS) for b in s[2]]
    ekko, ekpo, ekbe, rbkp, rseg = [], [], [], [], []

    def invoice(no, sup, bukrs, cur, xblnr, day, items, balanced=True):
        land = SUPPLIERS[sup][1]
        amount = sum(q * p for _, _, q, p in items)
        tax = _tax(amount, land)
        rbkp.append((c, no, "2027", bukrs, LIFNR[sup], xblnr, cur, amount + tax, day, day))
        for n, (po, item, q, p) in enumerate(items, 1):
            rseg.append((c, no, "2027", f"{n:06d}", po[0], item, matnr(MATERIALS[po[1]][0]), q * p, q, "S"))
            ekbe.append((c, po[0], item, "00", "2", "2027", no, f"{n:04d}", q, q * p, cur, day))
        rows = [("0000160000", "H", amount + tax, "", LIFNR[sup]), ("0000191100", "S", amount, "", "")]
        post(bukrs, "RE", day, cur, xblnr, rows + ([("0000154000", "S", tax, "", "")] if tax and balanced else []), "MMBATCH")
    for k, (sup, bukrs, cur, lines) in enumerate(PURCHASES):
        po = f"{4500000001 + k}"
        ekko.append((c, po, bukrs, "F", LIFNR[sup], cur, f"202701{5 + k:02d}", "EINKAUF1"))
        items = []
        for j, (m, q, p) in enumerate(lines, 1):
            item = f"{j * 10:05d}"
            ekpo.append((c, po, item, matnr(MATERIALS[m][0]), PLANT[bukrs], D(q), "ST", D(p), D(1), D(q * p), ""))
            items.append(((po, m), item, D(q), D(p)))
            if k in INVOICED_PO:
                ekbe.append((c, po, item, "00", "1", "2027", f"{5000000001 + k}", f"{j:04d}", D(q), D(q * p), cur, f"202701{15 + k:02d}"))
        if k in INVOICED_PO:
            no = {0: 5105000001, 1: 5105000002, 2: 5105000003, 3: 5105000005}[k]
            invoice(str(no), sup, bukrs, cur, {0: "LG-1001", 1: "NV-2002", 2: "LX-77", 3: "PV-9"}[k], f"202701{20 + k:02d}", items)
    # planted: duplicate_supplier_invoice (the same reference again) and unbalanced_document (a small freight invoice)
    first = [(("4500000003", 4), "00010", D(500), D(5))]
    invoice("5105000006", 2, "1000", "EUR", "LX-77", "20270130", first)
    invoice("5105000004", 0, "1000", "EUR", "LG-1004", "20270127", [(("4500000001", 2), "00010", D(1), D(300))], balanced=False)
    accounts = ("0000140000", "0000800000", "0000175000", "0000160000", "0000191100", "0000154000")
    return {
        "T001": _t("MANDT BUKRS BUTXT ORT01 LAND1 WAERS KTOPL", [(c, b, n, "Musterort", land, w, "INT") for b, (n, w, land) in COMPANY.items()]),
        "T001W": _t("MANDT WERKS NAME1 LAND1", [(c, "1010", "Werk Musterort", "DE"), (c, "2010", "Fabrik Exempelby", "SE")]),
        "TVKO": _t("MANDT VKORG BUKRS WAERS", [(c, o, b, COMPANY[b][1]) for o, b in ORG.items()]),
        "TVTW": _t("MANDT VTWEG", [(c, "10"), (c, "20")]), "TSPA": _t("MANDT SPART", [(c, "00"), (c, "01")]),
        "KNA1": _t("MANDT KUNNR NAME1 STRAS PSTLZ ORT01 LAND1 STCEG TELF1 LOEVM ERNAM", kna1), "KNB1": _t("MANDT KUNNR BUKRS AKONT ZTERM", knb1),
        "KNVV": _t("MANDT KUNNR VKORG VTWEG SPART WAERS", knvv), "KNVK": _t("MANDT PARNR KUNNR NAMEV NAME1 TELF1", knvk),
        "MARA": _t("MANDT MATNR MTART MATKL MEINS EAN11 LVORM", [(c, matnr(m[0]), "FERT", "PUMP" if i < 3 else "TEIL", "ST", ean(i) if i in (0, 1, 2, 3, 5) else "", "")
                                                          for i, m in enumerate(MATERIALS)]),
        "MAKT": _t("MANDT MATNR SPRAS MAKTX", [(c, matnr(m[0]), sp, m[1 + j]) for m in MATERIALS for j, sp in enumerate("DE")]),
        "MARD": _t("MANDT MATNR WERKS LGORT LABST:M", [(c, matnr(MATERIALS[m][0]), w, "0001", D(q)) for (m, w), q in STOCK.items()]),
        "LFA1": _t("MANDT LIFNR NAME1 ORT01 LAND1 STCEG LOEVM", lfa1), "LFB1": _t("MANDT LIFNR BUKRS AKONT", lfb1),
        "EKKO": _t("MANDT EBELN BUKRS BSTYP LIFNR WAERS BEDAT ERNAM", ekko),
        "EKPO": _t("MANDT EBELN EBELP MATNR WERKS MENGE:M MEINS NETPR:M PEINH:M NETWR:M LOEKZ", ekpo),
        "EKBE": _t("MANDT EBELN EBELP ZEKKN VGABE GJAHR BELNR BUZEI MENGE:M WRBTR:M WAERS BUDAT", ekbe),
        "RBKP": _t("MANDT BELNR GJAHR BUKRS LIFNR XBLNR WAERS RMWWR:M BLDAT BUDAT", rbkp),
        "RSEG": _t("MANDT BELNR GJAHR BUZEI EBELN EBELP MATNR WRBTR:M MENGE:M SHKZG", rseg),
        "VBAK": _t("MANDT VBELN AUDAT VDATU AUART VKORG VTWEG SPART KUNNR WAERK NETWR:M BSTNK ERNAM", vbak),
        "VBAP": _t("MANDT VBELN POSNR MATNR WERKS KWMENG:M VRKME NETPR:M NETWR:M WAERK", vbap),
        "LIKP": _t("MANDT VBELN KUNNR KUNAG VKORG WADAT_IST", likp), "LIPS": _t("MANDT VBELN POSNR MATNR WERKS LFIMG:M VGBEL VGPOS", lips),
        "VBRK": _t("MANDT VBELN FKART VBTYP FKDAT BUKRS VKORG KUNAG KUNRG WAERK NETWR:M MWSBK:M BELNR GJAHR", vbrk),
        "VBRP": _t("MANDT VBELN POSNR MATNR FKIMG:M NETWR:M AUBEL AUPOS VGBEL VGPOS", vbrp),
        "BKPF": _t("MANDT BUKRS BELNR GJAHR BLART BLDAT BUDAT WAERS HWAER XBLNR USNAM", bkpf),
        "BSEG": _t("MANDT BUKRS BELNR GJAHR BUZEI KOART SHKZG DMBTR:M WRBTR:M HKONT KUNNR LIFNR", bseg),
        "SKB1": _t("MANDT BUKRS SAKNR", [(c, b, a) for b in COMPANY for a in accounts]),
    }


ACC, CON, OPP, OPL, PRO, USR, TEA, CUR = 0xA1, 0xC2, 0x0B, 0x0C, 0xE1, 0x5E, 0x7E, 0xCC
PARENT, PROSPECT = 13, 14                                  # accounts that are no SAP customer
# account n (customer index + 1): how its number is written in Dynamics 365; None: not filled in
ACCOUNT_NUMBER = {1: "10001", 2: "10002", 3: "10003", 4: "0000010004", 6: "10006", 7: "0000010007", 8: None, 9: "10009", 11: None, 12: None}
# opportunity n: customer (kind, number), account, currency, estimated, actual (won), deleted, lines (product, quantity)
OPPORTUNITIES = (
    (("account", 1), 1, "EUR", 2750, 2750, 0, ((0, 2), (3, 10))), (("account", 2), 2, "EUR", 1900, 1800, 0, ((1, 1),)),
    (("account", 3), 3, "EUR", 2100, 1920, 0, ((2, 3),)), (("contact", 4), 4, "EUR", 2400, 2400, 0, ((0, 2),)),
    (("account", 6), 6, "USD", 7590, 7590, 0, ((0, 5), (7, 1))), (("account", 7), 7, "SEK", 14080, 14080, 0, ((2, 2),)),
    (("account", 9), 9, "SEK", 20000, None, 0, ((1, 1),)), (("contact", 6), 9, "SEK", 5000, None, 0, ()),
    (("account", PROSPECT), PROSPECT, "EUR", 12000, None, 0, ((1, 5),)), (("account", 11), 11, "EUR", 1800, 1800, 0, ((7, 2),)),
    (("account", 1), 1, "EUR", 9999, 9999, 1, ()),          # planted: deleted_won_opportunity
)


def _crm() -> dict:
    def dv(kind, table, spec, rows):
        cols, kinds, body = _t(spec, [r[0] for r in rows])
        full = [(r[0], *r, 1 if gone else 0, "2027-03-01T06:00:00Z", "2027-03-01T06:00:00Z", 1000 + k) for k, (r, gone) in
                enumerate(((b, rows[i][1]) for i, b in enumerate(body)), 1)]
        return ["Id"] + cols + SYS[1:], [S] + kinds + [N, S, S, N], full
    live = lambda rows: [(r, 0) for r in rows]
    accounts = []
    for n, num in ACCOUNT_NUMBER.items():
        name, land = CUSTOMERS[n - 1][1], CUSTOMERS[n - 1][3]
        v = vat(n, land)
        accounts.append((guid(ACC, n), name, num, v and f"{v[:2]} {v[2:5]} {v[5:]}" if n in (1, 3, 7, 8, 11) else None,
                         guid(ACC, PARENT) if n in (1, 2) else None, guid(CON, n) if n in (1, 2, 3) else None, "+00 000 5" + f"{n:03d}",
                         f"https://{name.split(' ')[0].lower().replace('ä', 'ae')}.example",
                         guid(TEA, 1) if n == 7 else guid(USR, 2 + n % 2), "team" if n == 7 else "systemuser"))
    accounts += [(guid(ACC, PARENT), "Baumkreis Holding", None, None, None, None, None, None, guid(USR, 2), "systemuser"),
                 (guid(ACC, PROSPECT), "Nesselgrund GmbH", None, None, None, None, None, None, guid(USR, 3), "systemuser")]
    people = [(1, "account", 1), (2, "account", 2), (3, "account", 3), (4, "account", 4), (5, "account", 7), (6, "contact", 5)]
    contacts = [(guid(CON, n), f"Kontakt{n} Person{n}", f"Kontakt{n}", f"Person{n}", f"person{n}@kunde{n}.example", f"+00 000 7{n:03d}", f"1980-01-{n:02d}",
                 guid(ACC if k == "account" else CON, ref), k) for n, k, ref in people]
    cur_id = {"EUR": 1, "SEK": 2, "USD": 3}
    opps, lines = [], []
    for n, ((kind, ref), acc, cur, est, act, gone, items) in enumerate(OPPORTUNITIES, 1):
        opps.append(((guid(OPP, n), f"Projekt {n}", guid(ACC if kind == "account" else CON, ref), kind, guid(ACC, acc), guid(CUR, cur_id[cur]), D(est),
                      None if act is None else D(act), f"2027-02-{n:02d}", f"2027-01-{10 + n:02d}" if act is not None else None,
                      1 if act is not None else 0, guid(USR, 2 + n % 2), "systemuser"), gone))
        for m, q in items:
            lines.append((guid(OPL, len(lines) + 1), guid(OPP, n), guid(PRO, m + 1), D(q), price(m, cur), price(m, cur) * q))
    return {
        "account": dv(ACC, "account", "accountid name accountnumber zp_vatid parentaccountid primarycontactid telephone1 websiteurl ownerid owneridtype",
                      live(accounts)),
        "contact": dv(CON, "contact", "contactid fullname firstname lastname emailaddress1 telephone1 birthdate parentcustomerid parentcustomeridtype",
                      live(contacts)),
        "opportunity": dv(OPP, "opportunity", "opportunityid name customerid customeridtype parentaccountid transactioncurrencyid estimatedvalue:M "
                          "actualvalue:M estimatedclosedate actualclosedate statecode:N ownerid owneridtype", opps),
        "opportunityproduct": dv(OPL, "opportunityproduct", "opportunityproductid opportunityid productid quantity:M priceperunit:M extendedamount:M",
                                 live(lines)),
        "product": dv(PRO, "product", "productid name productnumber", live([(guid(PRO, i + 1), m[2], m[0]) for i, m in enumerate(MATERIALS) if m[4]])),
        "systemuser": dv(USR, "systemuser", "systemuserid fullname internalemailaddress parentsystemuserid",
                         live([(guid(USR, n), f"Verkauf {n}", f"verkauf{n}@zulu.example", None if n == 1 else guid(USR, 1)) for n in (1, 2, 3)])),
        "team": dv(TEA, "team", "teamid name", live([(guid(TEA, 1), "Team Nord")])),
        "transactioncurrency": dv(CUR, "transactioncurrency", "transactioncurrencyid isocurrencycode currencyname exchangerate:M",
                                  live([(guid(CUR, i), c, n, r) for i, (c, n, r) in enumerate((("EUR", "Euro", D(1)), ("SEK", "Schwedische Krone", D("11.00")),
                                                                                             ("USD", "US-Dollar", D("1.10"))), 1)])),
    }


KUNDEN = [i for i, c in enumerate(CUSTOMERS) if c[2]]      # the customers that order in the portal
P_NO = {i: f"{k + 1:05d}" for k, i in enumerate(KUNDEN)}   # the portal's own customer numbers: 00001 to 00009
P_OTHER = "10002"                                          # a dealer SAP does not know; the number is also SAP's C2
P_ORDERS = [k for k, o in enumerate(ORDERS) if o[4]]
P_DELETED = 5080                                           # a portal order that was withdrawn before it reached SAP
SAP_IN_PORTAL = {"4721": "4799"}                           # planted: unknown_material
EMPLOYEES = ((1, "Erika Beispiel", None, 30), (2, "Max Beispiel", 1, 10), (3, "Uwe Muster", 1, 20), (4, "Ina Muster", 2, 10))


def _portal() -> dict:
    kunden, history = [], []
    for i in KUNDEN:
        land = CUSTOMERS[i][3]
        kunden.append((P_NO[i], CUSTOMERS[i][2], f"Ansprech {i + 1}", f"einkauf.person{i + 1}@kunde{i + 1}.example", f"+00 000 8{i + 1:03d}", f"Werkstr. {i + 1}",
                       f"{99000 + i}", "Musterort", land, vat(i + 1, land), None if i == 4 else 10001 + i, 1 if i == 9 else 0, f"2027-01-0{1 + i % 9}"))
        history.append([P_NO[i], "B", "2025-01-01", "2026-06-30" if i % 2 == 0 else "9999-12-31", 0 if i % 2 == 0 else 1])
        if i % 2 == 0 or i == 3:                               # i == 3, planted: two_current_rows (the old row was never closed)
            history.append([P_NO[i], "A", "2026-07-01", "9999-12-31", 1])
    kunden.append((P_OTHER, "Quellmoor GmbH", "Ansprech 99", "einkauf@quellmoor.example", "+00 000 8099", "Werkstr. 99", "99099", "Musterort", "DE",
                   "DE999000099", None, 0, "2027-01-05"))
    history.append([P_OTHER, "C", "2026-09-01", "9999-12-31", 1])
    parts = [i for i, m in enumerate(MATERIALS) if m[5]]
    artikel = [(f"A-{MATERIALS[i][0]}", MATERIALS[i][1], SAP_IN_PORTAL.get(MATERIALS[i][0], MATERIALS[i][0]), ean(i) if i in (0, 1, 2, 3, 5) else None,
                price(i, "EUR"), "A-4711" if i == 1 else "A-4720" if i == 4 else None) for i in parts]
    day = lambda k, plus: int(f"2027{1 if plus == 0 else 2:02d}{(4 + k) if plus == 0 else (1 + k):02d}")
    orders, lines = [], []
    for k in P_ORDERS:
        cust, _, cur, items, _ = ORDERS[k]
        orders.append((5001 + k, P_NO[cust], 2 + k % 3, "GEL" if k < BILLED else "OFF", day(k, 0), day(k, 1), cur, net(k), 80000001 + k, 0))
        lines += [(5001 + k, j * 10, f"A-{MATERIALS[m][0]}", D(q), price(m, cur), price(m, cur) * q) for j, (m, q) in enumerate(items, 1)]
    orders.append((P_DELETED, P_NO[0], 2, "STO", 20270120, 20270210, "EUR", D(3600), None, 1))
    lines += [(P_DELETED, 10, "A-4711", D(3), D(1200), D(3600)), (5099, 10, "A-4730", D(1), D(210), D(210))]      # planted: orphan_order_line
    dates = sorted({f"2027-{m:02d}-{d:02d}" for m in (1, 2) for d in range(1, 29)})
    return {
        "Kunden": _t("KundenNr Firma Ansprechpartner EMail Telefon Strasse PLZ Ort Land UStIdNr SapDebitor:N IstGeloescht:B GeaendertAm:D", kunden),
        "CustomerHistory": _t("CustomerSK:N KundenNr Kundengruppe ValidFrom:D ValidTo:D IsCurrent:B", [(k, *h) for k, h in enumerate(history, 1)]),
        "Artikel": _t("ArtikelNr Bezeichnung SapMaterial EAN Listenpreis:M VorgaengerNr", artikel),
        "Categories": _t("CategoryId:N Name ParentCategoryId:N", [(1, "Pumpen", None), (2, "Industriepumpen", 1), (3, "Antriebe", None), (4, "Dichtungen", 6),
                                                                 (5, "Armaturen", 6), (6, "Ersatzteile", None)]),
        "ArtikelCategories": _t("ArtikelNr CategoryId:N", [("A-4711", 1), ("A-4711", 2), ("A-4712", 1), ("A-4713", 3), ("A-4720", 4), ("A-4720", 6), ("A-4721", 4),
                                                            ("A-4730", 5), ("A-4731", 5), ("A-4731", 6)]),
        "Bestellungen": _t("BestellNr:N KundenNr EmployeeId:N StatusCode BestellDatumKey:N LieferDatumKey:N Waehrung Betrag:M SapAuftrag:N IstGeloescht:B", orders),
        "BestellPositionen": _t("BestellNr:N PosNr:N ArtikelNr Menge:M Einzelpreis:M Betrag:M", lines),
        "OrderStatus": _t("StatusCode Bezeichnung", [("OFF", "offen"), ("GEL", "geliefert"), ("STO", "storniert")]),
        "Codes": _t("ListName Code Text", [("KGRP", "A", "Grosshandel"), ("KGRP", "B", "Fachhandel"), ("KGRP", "C", "Neukunde"), ("LAND", "DE", "Deutschland"),
                                           ("LAND", "SE", "Schweden"), ("ZAHL", "A", "Vorkasse"), ("ZAHL", "B", "Rechnung")]),
        "Employees": _t("EmployeeId:N FullName Email ManagerId:N CategoryId:N", [(n, name, f"{name.split(' ')[0].lower()}@zulu.example", boss, pay)
                                                                                   for n, name, boss, pay in EMPLOYEES]),
        "Kalender": _t("DatumKey:N Datum:D Jahr:N Monat:N", [(int(x.replace("-", "")), x, 2027, int(x[5:7])) for x in dates]),
    }


@lru_cache(maxsize=1)
def _data() -> dict:
    return {"sap": _sap(), "crm": _crm(), "portal": _portal()}


def data(schemas=SCHEMAS) -> dict:
    """{schema: {table: (columns, kinds, rows)}}."""
    return {s: _data()[s] for s in schemas}


def records(schema: str, table: str) -> list[dict]:
    cols, _, rows = _data()[schema][table]
    return [dict(zip(cols, r)) for r in rows]


# ================================================================================================= the portal's export
_SQL_TYPE = {S: ("nvarchar", 100, 0, 0), N: ("int", 4, 10, 0), M: ("decimal", 9, 18, 2), DATE: ("date", 3, 10, 0), BIT: ("bit", 1, 1, 0)}
# what the database declares: (table, column, table it refers to, trusted). The rest of the links are only in the code
DECLARED = (("BestellPositionen", "BestellNr", "Bestellungen", False), ("BestellPositionen", "ArtikelNr", "Artikel", True),
            ("Bestellungen", "KundenNr", "Kunden", True), ("Bestellungen", "BestellDatumKey", "Kalender", True),
            ("ArtikelCategories", "ArtikelNr", "Artikel", True), ("ArtikelCategories", "CategoryId", "Categories", True))
UNDECLARED_KEYS = ("CustomerHistory", "Codes")             # two tables without a declared primary key


def export() -> dict:
    """What docs/DB-EXPORT.md's SQL Server script prints for the portal: names, types and estimated rows, no row value."""
    tables, columns, cons = [], [], []
    base = {"ref_schema": None, "ref_table": None, "ref_column": None, "is_enabled": True, "is_validated": None, "has_filter": False}
    for t, (cols, kinds, rows) in sorted(_data()["portal"].items()):
        tables.append({"table_schema": "dbo", "table_name": t, "table_type": "BASE TABLE", "row_count": len(rows), "temporal_type": "NON_TEMPORAL_TABLE",
                       "is_memory_optimized": False, "is_external": False, "has_clustered_columnstore": False})
        key = KEYS["portal"][t]
        for i, (c, k) in enumerate(zip(cols, kinds), 1):
            ty, length, precision, scale = _SQL_TYPE[k]
            columns.append({"table_schema": "dbo", "table_name": t, "column_name": c, "ordinal_position": i, "data_type": ty, "max_length": length,
                            "precision": precision, "scale": scale, "is_nullable": c not in key, "is_computed": False, "is_user_defined": False})
        if t not in UNDECLARED_KEYS:
            cons += [{"table_schema": "dbo", "table_name": t, "constraint_name": f"PK_{t}", "constraint_type": "PRIMARY KEY", "column_name": c,
                      "ordinal_position": i, **base} for i, c in enumerate(key, 1)]
        cons += [{"table_schema": "dbo", "table_name": t, "constraint_name": f"FK_{t}_{c}", "constraint_type": "FOREIGN KEY", "column_name": c,
                  "ordinal_position": 1, **base, "ref_schema": "dbo", "ref_table": b, "ref_column": KEYS["portal"][b][0], "is_validated": trusted}
                 for a, c, b, trusted in DECLARED if a == t]
    return {"format": "krusgraph-db-export", "version": 1, "engine": "sqlserver", "database": "zulu_portal", "server_version": "16", "server_edition": 2,
            "sees_all_metadata": 1, "tables": tables, "columns": columns, "constraints": cons}


def export_text() -> str:
    return json.dumps(export(), ensure_ascii=False)


# ================================================================================================= what is the same thing
def entities(concept: str = "customer") -> dict[tuple[str, tuple], str]:
    """{(schema, key): entity} of every master row. The test client's customer is a thing of its own."""
    out: dict = {}
    if concept == "customer":
        out = {("sap", (CLIENT, KUNNR[i])): f"C{i + 1}" for i in range(12)}
        out |= {("sap", (CLIENT, KUNNR_SECOND)): f"C{DUPLICATE + 1}", ("sap", (TEST, KUNNR[0])): "TEST"}
        out |= {("crm", (guid(ACC, n),)): f"C{n}" for n in ACCOUNT_NUMBER} | {("crm", (guid(ACC, PARENT),)): "P1", ("crm", (guid(ACC, PROSPECT),)): "P2"}
        out |= {("portal", (P_NO[i],)): f"C{i + 1}" for i in KUNDEN} | {("portal", (P_OTHER,)): "P3"}
    elif concept == "product":
        out = {("sap", (CLIENT, matnr(m[0]))): m[0] for m in MATERIALS} | {("crm", (guid(PRO, i + 1),)): m[0] for i, m in enumerate(MATERIALS) if m[4]}
        out |= {("portal", (f"A-{m[0]}",)): m[0] for m in MATERIALS if m[5]}
    elif concept == "order":
        out = {("sap", (CLIENT, f"{80000001 + k:010d}")): f"O{k}" for k in range(len(ORDERS))} | {("sap", (TEST, "0080000001")): "TEST"}
        out |= {("portal", (str(5001 + k),)): f"O{k}" for k in P_ORDERS} | {("portal", (str(P_DELETED),)): "D"}
    return out


def pairs(concept: str = "customer", between: tuple[str, str] | None = None) -> set[frozenset]:
    """The true pairs: two rows of two systems that are one real thing; `between` keeps one pair of systems."""
    e = list(entities(concept).items())
    return {frozenset((a, b)) for i, (a, x) in enumerate(e) for b, y in e[i + 1:] if x == y and a[0] != b[0]
            and (between is None or {a[0], b[0]} == set(between))}


# ================================================================================================= the totals
def truth() -> dict:
    """The numbers a report must show, worked out from the documents above and not from the tables."""
    add = lambda d, k, v: d.__setitem__(k, d.get(k, D(0)) + v)
    ordered, billed, portal, won, bought, supplier, stock = {}, {}, {}, {}, {}, {}, {}
    for k, (_, org, cur, _, in_portal) in enumerate(ORDERS):
        add(ordered, (ORG[org], cur), net(k))
        if k < BILLED:
            add(billed, (ORG[org], cur), net(k))
        if in_portal:
            add(portal, cur, net(k))
    add(billed, ("1000", "EUR"), -D(CREDIT[1]))
    for _, _, cur, _, act, gone, _ in OPPORTUNITIES:
        if act is not None and not gone:
            add(won, cur, D(act))
    for k, (_, b, cur, lines) in enumerate(PURCHASES):
        amount = D(sum(q * p for _, q, p in lines))
        add(bought, (b, cur), amount)
        if k in INVOICED_PO:
            add(supplier, (b, cur), amount)
    add(supplier, ("1000", "EUR"), D(300))                  # LG-1004; the second LX-77 is not a purchase
    for (_, w), q in STOCK.items():
        add(stock, w, D(q))
    return {"ordered": ordered, "invoiced": billed, "portal_ordered": portal, "won": won, "purchased": bought, "supplier_invoiced_net": supplier,
            "stock": stock, "customers": 12, "current_history_rows": len(KUNDEN) + 1}


# the same numbers typed in by hand, so that a mistake above is seen (tests compare the two)
TOTALS = {
    "ordered": {("1000", "EUR"): D("19113.00"), ("1000", "USD"): D("7590.00"), ("2000", "SEK"): D("74140.00")},
    "invoiced": {("1000", "EUR"): D("16038.00"), ("1000", "USD"): D("7590.00"), ("2000", "SEK"): D("74140.00")},
    "portal_ordered": {"EUR": D("13838.00"), "SEK": D("54340.00")},
    "won": {"EUR": D("10670.00"), "USD": D("7590.00"), "SEK": D("14080.00")},
    "purchased": {("1000", "EUR"): D("23000.00"), ("1000", "USD"): D("4500.00"), ("2000", "SEK"): D("22000.00")},
    "supplier_invoiced_net": {("1000", "EUR"): D("17600.00"), ("1000", "USD"): D("4500.00"), ("2000", "SEK"): D("22000.00")},
    "stock": {"1010": D(1199), "2010": D(154)},
}


# ================================================================================================= the engine's pair
def sqlite(schemas=SCHEMAS):
    """(Schema, execute) over the tables, as multi_system_demo.sqlite gives them; numbers and text keep their type."""
    from fabric_backend import multi_system_demo
    from .multi_system import once
    s, execute = multi_system_demo.sqlite(data=data(schemas))

    def run(sql: str):
        return execute(once(sql))
    run.__dict__.update(execute.__dict__)
    return s, run


def install(monkeypatch, schemas=SCHEMAS):
    """The server tools over the company as one lakehouse, with SWITCHES on. Any write fails the test."""
    from fixtures import multi_system
    for name in SWITCHES:
        monkeypatch.setenv(name, "1")
    return multi_system.install(monkeypatch, data=data(schemas))


def score(found: set, right: set, either: set = frozenset()) -> dict:
    """Precision and recall as counts. What is in `either` is counted neither way."""
    found, right = set(found) - set(either), set(right) - set(either)
    hit = len(found & right)
    return {"found": len(found), "right": hit, "false": len(found - right), "missed": len(right - found), "of": len(right)}
