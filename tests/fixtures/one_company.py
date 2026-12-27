"""E2E1 (27 December 2026): one invented company, Alpha AB, in seven sources that agree, with planted errors and the
known answer. Reusable: `data()` gives the tables, `truth()` what is right, `sqlite()` the pair the engine reads,
`install(monkeypatch)` the server tools over it. docs/EXAMPLE-ONE-COMPANY.md walks through it.

SYNTHETIC. Every company, number, account and amount is made up. Organisation numbers are the invented series 9999xx-xxxx
(Swedish) and 991xxxxxx (Norwegian) with a computed check digit, LEIs begin with E2E1, GTINs with 20 (a GS1 prefix for
numbers used inside a company), IBANs use the bank code 999. None was looked up in any register.

The story. Alpha AB sells workshop goods. Orders, items, purchasing and the general ledger are in Business Central
(`bc`); customer and supplier invoices and their payments are in Fortnox (`fortnox`); the sales team works in
Salesforce (`crm`). The bank sends files (`bank`: one BgMax, one camt.054, one camt.053), suppliers send Peppol e-invoices
(`peppol`), the auditor gets a SIE 4 file (`sie`), and extracts of two registers were downloaded (`ref`: GLEIF, Brønnøysund).

ERRORS is the list of what was planted, written before any tool was run. The bank, Peppol and SIE rows are not typed in:
`files()` writes real files and Krusgraph's own parsers read them.
"""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from fabric_backend import bank_files, concept_masters, id_checks, multi_system_demo, peppol, sie4

from .multi_system import once            # noqa: E402,F401  (a CTE computed once: the statements the tests run)

D = Decimal
CENT = D("0.01")
SCHEMAS = ("bc", "fortnox", "crm", "bank", "peppol", "sie", "ref")
SCHEMA = "+".join(SCHEMAS)
SWITCHES = ("KRUSGRAPH_INGEST_PLAN", "KRUSGRAPH_CARD_MASTERS", "KRUSGRAPH_CONCEPT_MASTERS", "KRUSGRAPH_FORTNOX_PAYMENTS",
            "KRUSGRAPH_BANK_FILES", "KRUSGRAPH_PAYMENT_REFS", "KRUSGRAPH_PEPPOL", "KRUSGRAPH_SIE4", "KRUSGRAPH_ID_CHECKS",
            "KRUSGRAPH_REGISTERS")

# ------------------------------------------------------------------------------------------------ the known answer
ERRORS = {
    "changed_bankgiro": "supplier S3 changed its bankgiro: Business Central has the new number, Fortnox still the old one",
    "wrong_invoice": "the payment of invoice 1007 (its OCR and amount in the bank file) is booked on invoice 1008 in Fortnox",
    "duplicate_customer": "customer C3 has two customer cards in Fortnox, 3 and 11, with one organisation number",
    "orphan_order_line": "one order line in Business Central points at order 101099, which does not exist",
    "sie_one_voucher": "the SIE file lacks one voucher the ledger in Business Central has: A29, a bank fee of 450.00",
    "credit_notes": "credit note 1014 (customer C2, part of invoice 1002) and CN-7001 (supplier S1, part of PS-7001)",
    "bankrupt_customer": "customer C10 is marked bankrupt in the Norwegian register's extract",
}

# (name in Business Central, name in Fortnox, name in Salesforce, country); None: not in that system
CUSTOMERS = (
    ("Bravo Bygg AB", "Bravo Bygg", "Bravo Bygg AB", "SE"),
    ("Charlie Foods AB", "CHARLIE FOODS AB", "Charlie Foods", "SE"),
    ("Delta Marin AB", "Delta Marin AB", "Delta Marin AB", "SE"),
    ("Echo Verkstad AB", "Echo Verkstad Aktiebolag", "Echo Verkstad AB", "SE"),
    ("Foxtrot Handel AB", "Foxtrot Handel AB (publ)", "Foxtrot Handel", "SE"),
    ("Golf Papper AB", "Golf Papper AB", "Golf Papper AB", "SE"),
    ("Hotel Textil AB", "Hotel Textil AB", "Hotell Textil AB", "SE"),
    ("India Glas AB", "India-Glas AB", None, "SE"),
    ("Juliett Metall AS", "Juliett Metall AS", "Juliett Metall", "NO"),
    ("Kilo Fisk AS", "Kilo Fisk AS", "Kilo Fisk AS", "NO"),
    ("Lima Maschinen GmbH", None, "Lima Maschinen", "DE"),
    ("Mike Möbler AB", None, "Mike Möbler AB", "SE"),
)
PROSPECTS = ("November Data AB", "Oscar Kök AB")
DUPLICATE = 2                                              # index in CUSTOMERS of the customer with two Fortnox cards
SUPPLIERS = (("Papa Stål AB", "Papa Stål"), ("Quebec Emballage AB", "Quebec Emballage AB"), ("Romeo Kemi AB", "Romeo Kemi AB"),
             ("Sierra Logistik AB", "SIERRA LOGISTIK AB"), ("Tango El AB", "Tango El AB"))
CHANGED = 2                                                # index in SUPPLIERS of the supplier with a new bankgiro
ITEMS = (("Bolt box", 100), ("Nut box", 80), ("Work gloves", 45), ("Drill bit set", 320), ("Safety helmet", 260),
         ("Tool bag", 540))


def orgnr(n: int, country: str = "SE") -> str | None:
    if country == "SE":
        body = f"9999{n:02d}{(n * 53) % 1000:03d}"
        return body + str(id_checks.luhn_check_digit(body))
    if country == "NO":
        k = next(k for k in range(100) if id_checks.no_orgnr_check_digit(f"991{n:03d}{k:02d}") is not None)
        return f"991{n:03d}{k:02d}" + str(id_checks.no_orgnr_check_digit(f"991{n:03d}{k:02d}"))
    return None


def vat(n: int, country: str) -> str:
    o = orgnr(n, country)
    return f"SE{o}01" if country == "SE" else f"NO{o}MVA" if country == "NO" else f"DE99900{n:04d}"


def lei(tag: str) -> str:
    body = ("E2E1ZZ" + tag + "0" * 12)[:18]
    return body + f"{98 - id_checks.mod97(body + '00'):02d}"


def giro(n: int) -> str:
    body = f"999{n:04d}"
    return f"{body[:4]}-{body[4:]}{id_checks.luhn_check_digit(body)}"


def ocr(number: str) -> str:
    return f"{number}{id_checks.luhn_check_digit(number)}"


def gtin(i: int) -> str:
    body = f"2000000{i + 1:05d}"
    return body + str(concept_masters.gtin_check_digit(body))


ALPHA = orgnr(90)
ALPHA_GIRO = giro(900)
IBAN = "SE9399900000000000000001"
C_NO = [str(10001 + i) for i in range(len(CUSTOMERS))]                       # Business Central's customer numbers
V_NO = [str(20001 + i) for i in range(len(SUPPLIERS))]
I_NO = [f"A-{100 + i}" for i in range(len(ITEMS))]
F_NO = {i: str(i + 1) for i in range(10)}                                     # Fortnox's own customer numbers, 1 to 10
F_DUPLICATE = "11"
S_NO = [str(501 + i) for i in range(len(SUPPLIERS))]
ACCOUNT = [f"001E2E00000{i:02d}AAA" for i in range(len(CUSTOMERS) + len(PROSPECTS))]


# ------------------------------------------------------------------------------------------------ the documents
def _orders() -> list[dict]:
    """Fourteen orders: one per customer, a second for C1 and C6. Order k is 101001 + k; its lines (item, qty)."""
    who = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 5, 10, 11]
    out = []
    for k, c in enumerate(who):
        lines = [((k + j) % len(ITEMS), 2 + (k * 3 + j) % 7) for j in range(1 + k % 3)]
        net = sum(D(ITEMS[i][1]) * q for i, q in lines)
        out.append({"no": str(101001 + k), "customer": c, "lines": lines, "net": net, "date": f"2027-01-{4 + k:02d}"})
    return out


ORDERS = _orders()
INVOICED = 12                                             # the first twelve orders are invoiced: 1001 to 1012, then 1013


def _gross(net: Decimal) -> Decimal:
    return (net * D("1.25")).quantize(CENT)


def _invoices() -> list[dict]:
    out = []
    for k, o in enumerate(ORDERS[:INVOICED]):
        n = str(1001 + k)
        out.append({"no": n, "card": F_NO[o["customer"]], "customer": o["customer"], "net": o["net"], "total": _gross(o["net"]), "order": o["no"],
                    "ocr": ocr(n), "credits": None, "date": f"2027-01-{8 + k:02d}"})
    # C3 also bought over the counter, on the second (duplicate) card; then the credit note of part of 1002
    out.append({"no": "1013", "card": F_DUPLICATE, "customer": DUPLICATE, "net": D(360), "total": _gross(D(360)), "order": None,
                "ocr": ocr("1013"), "credits": None, "date": "2027-01-20"})
    out.append({"no": "1014", "card": F_NO[1], "customer": 1, "net": D(-160), "total": _gross(D(-160)), "order": None, "ocr": None,
                "credits": "1002", "date": "2027-01-21"})
    return out


# What Fortnox's CreditInvoiceReference holds was not read on Fortnox's page; nothing in Krusgraph uses it here.
INVOICES = _invoices()
TOTAL = {i["no"]: i["total"] for i in INVOICES}
CREDITED = -TOTAL["1014"]
# (invoice the bank names, amount, file, invoice it is booked on in Fortnox)
PAID = ([(n, TOTAL[n] - (CREDITED if n == "1002" else 0), "bgmax", n) for n in ("1001", "1002", "1003", "1004", "1005")]
        + [(n, TOTAL[n], "camt.054", "1008" if n == "1007" else n) for n in ("1006", "1007", "1009", "1010")]
        + [("1011", TOTAL["1011"], "camt.053", "1011")])
UNPAID = ("1008", "1012", "1013")

# supplier, the supplier's number, item, quantity, unit price, day
PURCHASES = ((0, "PS-7001", 0, 40, 50, 5), (1, "QE-8104", 2, 60, 20, 6), (2, "RK-315", 1, 30, 40, 7),
             (3, "SL-9920", 3, 10, 150, 8), (0, "PS-7002", 4, 12, 120, 12))
PURCHASE_CREDIT = (0, "CN-7001", 0, 4, 50, 15, "PS-7001")
S_UNPAID = ("PS-7002",)


def purchases() -> list[dict]:
    out = [{"supplier": s, "no": n, "item": i, "qty": q, "net": D(q * p), "total": _gross(D(q * p)), "date": f"2027-01-{d:02d}",
            "ocr": ocr(f"7{k + 1:03d}00"), "credits": None} for k, (s, n, i, q, p, d) in enumerate(PURCHASES)]
    s, n, i, q, p, d, of = PURCHASE_CREDIT
    return out + [{"supplier": s, "no": n, "item": i, "qty": q, "net": -D(q * p), "total": -_gross(D(q * p)), "date": f"2027-01-{d:02d}",
                   "ocr": None, "credits": of}]


def s_paid() -> list[dict]:
    """What left the account: each paid supplier invoice, PS-7001 less its credit note."""
    ps = purchases()
    less = {p["credits"]: p["total"] for p in ps if p["credits"]}
    return [{**p, "paid": p["total"] + less.get(p["no"], 0)} for p in ps if not p["credits"] and p["no"] not in S_UNPAID]


# ------------------------------------------------------------------------------------------------ the ledger
ACCOUNTS = {"1510": "Kundfordringar", "1930": "Företagskonto", "2440": "Leverantörsskulder", "2611": "Utgående moms",
            "2641": "Ingående moms", "3001": "Försäljning", "4010": "Inköp", "6570": "Bankkostnader", "2081": "Aktiekapital"}
MISSING_VOUCHER = ("A29", "2027-01-31", "Bankavgift", (("6570", D("450.00")), ("1930", D("-450.00"))))
OPENING = {"1930": D("50000.00"), "2081": D("-50000.00")}


def vouchers() -> list[tuple]:
    """(document number, date, text, rows) of the general ledger, the last one missing in the SIE file."""
    out = []

    def add(day, text, *rows):
        out.append((f"A{len(out) + 1}", day, text, tuple(rows)))
    for i in INVOICES:
        add(i["date"], f"Faktura {i['no']}", ("1510", i["total"]), ("3001", -i["net"]), ("2611", i["net"] - i["total"]))
    for n, amount, _, _ in PAID:
        add("2027-01-25", f"Inbetalning {n}", ("1930", amount), ("1510", -amount))
    # purchases and their payments in one voucher each, so the ledger stays small: 4 paid, 1 unpaid with its credit note
    for p in s_paid():
        net, total = p["net"], p["total"]
        add(p["date"], f"Leverantör {p['no']}", ("4010", net), ("2641", total - net), ("1930", -p["paid"]), ("2440", p["paid"] - total))
    assert len(out) == 28
    return out + [MISSING_VOUCHER]


# ------------------------------------------------------------------------------------------------ the files
def _camt(kind: str, body: str) -> bytes:
    root, group, ns, tag = (("BkToCstmrStmt", "Stmt", "camt.053.001.08", "ALPHA-STMT-1") if kind == "camt.053" else
                            ("BkToCstmrDbtCdtNtfctn", "Ntfctn", "camt.054.001.04", "ALPHA-NTF-1"))
    return (f'<?xml version="1.0" encoding="UTF-8"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:{ns}"><{root}>'
            f"<GrpHdr><MsgId>{tag}</MsgId><CreDtTm>2027-02-01T06:00:00</CreDtTm></GrpHdr><{group}><Id>{tag}</Id>"
            f"<CreDtTm>2027-02-01T06:00:00</CreDtTm><Acct><Id><IBAN>{IBAN}</IBAN></Id></Acct>{body}</{group}></{root}></Document>").encode()


def _entry(kind, amount, ind, svc, day, reference=None, party="", info="", details=True) -> str:
    who = "Dbtr" if ind == "CRDT" else "Cdtr"
    name = f"<{who}><Pty><Nm>{party}</Nm></Pty></{who}>" if kind == "camt.053" else f"<{who}><Nm>{party}</Nm></{who}>"
    strd = f"<Strd><CdtrRefInf><Ref>{reference}</Ref></CdtrRefInf></Strd>" if reference else ""
    dtl = (f"<NtryDtls><TxDtls><Refs><EndToEndId>NOTPROVIDED</EndToEndId></Refs><RltdPties>{name}</RltdPties><RmtInf>{strd}</RmtInf>"
           "</TxDtls></NtryDtls>") if details else ""
    return (f'<Ntry><Amt Ccy="SEK">{amount}</Amt><CdtDbtInd>{ind}</CdtDbtInd><BookgDt><Dt>{day}</Dt></BookgDt>'
            f"<AcctSvcrRef>{svc}</AcctSvcrRef>{dtl}<AddtlNtryInf>{info}</AddtlNtryInf></Ntry>")


def files() -> dict[str, dict[str, bytes]]:
    """{"bank": {name: bytes}, "peppol": {...}, "sie": {...}}: what the systems would send."""
    who = {i["no"]: CUSTOMERS[i["customer"]][0] for i in INVOICES}
    bg = [p for p in PAID if p[2] == "bgmax"]
    deposit = sum(p[1] for p in bg)
    line = bank_files._bg
    digits = ALPHA_GIRO.replace("-", "")
    bgmax = [line((1, "01"), (3, "BGMAX"), (23, "01"), (25, "20270118061500000000"), (45, "T")),
             line((1, "05"), (3, digits.rjust(10, "0")), (23, "SEK"))]
    for k, (n, amount, _, _) in enumerate(bg, 1):
        bgmax += [line((1, "20"), (3, "0000000000"), (13, ocr(n).ljust(25)), (38, str(int(amount * 100)).rjust(18, "0")), (56, "2"),
                       (57, "1"), (58, f"{k:012d}"), (70, "0")), line((1, "26"), (3, who[n]))]
    bgmax += [line((1, "15"), (3, "99900000000000001".rjust(35, "0")), (38, "20270118"), (46, "00001"),
                   (51, str(int(deposit * 100)).rjust(18, "0")), (69, "SEK"), (72, f"{len(bg):08d}"), (80, "K")),
              line((1, "70"), (3, f"{len(bg):08d}"), (11, "00000000"), (19, "00000000"), (27, "00000001"))]
    notified = [p for p in PAID if p[2] == "camt.054"]

    def got(kind, k, p):
        return _entry(kind, p[1], "CRDT", f"SVC-{200 + k}", "2027-01-22", ocr(p[0]), who[p[0]], "Insättning")
    camt054 = "".join(got("camt.054", k, p) for k, p in enumerate(notified))
    camt053 = [_entry("camt.053", deposit, "CRDT", "SVC-100", "2027-01-18", info=f"Bankgiro {ALPHA_GIRO}, 5 betalningar", details=False)]
    camt053 += [got("camt.053", k, p) for k, p in enumerate(notified)]        # the statement repeats the notifications
    camt053 += [_entry("camt.053", p[1], "CRDT", "SVC-300", "2027-01-26", ocr(p[0]), who[p[0]], "Insättning") for p in PAID if p[2] == "camt.053"]
    camt053 += [_entry("camt.053", p["paid"], "DBIT", f"SVC-{400 + k}", "2027-01-28", p["ocr"], SUPPLIERS[p["supplier"]][0], "Betalning")
                for k, p in enumerate(s_paid())]
    camt053 += [_entry("camt.053", "450.00", "DBIT", "SVC-500", "2027-01-31", info="Bankavgift", details=False)]
    return {"bank": {"alpha_bgmax.txt": ("\n".join(bgmax) + "\n").encode("latin-1"), "alpha_camt053.xml": _camt("camt.053", "".join(camt053)),
                     "alpha_camt054.xml": _camt("camt.054", camt054)},
            "peppol": {f"{p['no']}.xml": _peppol(p) for p in purchases()}, "sie": {"alpha_2027.se": _sie()}}


def _peppol(p: dict) -> bytes:
    s = p["supplier"]
    kind = "credit_note" if p["credits"] else "invoice"
    o, net, i = orgnr(50 + s), abs(p["net"]), p["item"]
    xml = peppol._document(kind, p["no"], ("0007", o, SUPPLIERS[s][0], f"SE{o}01"), ("0007", ALPHA, "Alpha AB", f"SE{ALPHA}01"),
                           [peppol._line(kind, "1", str(p["qty"]), f"{net}.00", ITEMS[i][0], f"X{s}{i}", gtin(i))], f"{net}.00",
                           preceding=p["credits"], issue=p["date"])
    return xml.replace(peppol.OCR.encode(), (p["ocr"] or "").encode())


def _sie() -> bytes:
    vs = vouchers()[:-1]
    end = dict(OPENING)
    for _, _, _, rows in vs:
        for a, v in rows:
            end[a] = end.get(a, D(0)) + v
    lines = ["#FLAGGA 0", "#FORMAT PC8", "#SIETYP 4", '#PROGRAM "Synthetic" 1', "#GEN 20270201", '#FNAMN "Alpha AB"',
             f"#ORGNR {ALPHA[:6]}-{ALPHA[6:]}", "#RAR 0 20270101 20271231", "#VALUTA SEK"]
    lines += [f'#KONTO {a} "{n}"' for a, n in sorted(ACCOUNTS.items())]
    lines += [f"#IB 0 {a} {v}" for a, v in sorted(OPENING.items())]
    lines += [f"#{'UB' if a < '3' else 'RES'} 0 {a} {v.quantize(CENT)}" for a, v in sorted(end.items())]
    for doc, day, text, rows in vs:
        lines += [f'#VER A {doc[1:]} {day.replace("-", "")} "{text}"', "{"] + [f"#TRANS {a} {{}} {v.quantize(CENT)}" for a, v in rows] + ["}"]
    return ("\r\n".join(lines) + "\r\n").encode("cp437")


# ------------------------------------------------------------------------------------------------ the tables
S, N, M = "string", "bigint", "decimal(18,2)"


def _spelled(o: str, k: int) -> str:
    return o if len(o) != 10 else [o, f"{o[:6]}-{o[6:]}", f"16{o}"][k % 3]


@lru_cache(maxsize=1)
def _data() -> dict:
    cust, fcust, acc = [], [], []
    for i, (bc, fx, sf, land) in enumerate(CUSTOMERS):
        o, web = orgnr(i + 1, land), "".join(ch for ch in bc.lower().split(" ")[0]) + ".example"
        cust.append((C_NO[i], bc, o and _spelled(o, i), vat(i + 1, land), land, f"info@{web}", lei(f"C{i:02d}") if i in (0, 1, 10) else None))
        if fx:
            fcust.append((F_NO[i], fx, o[:6] + "-" + o[6:] if land == "SE" else o, vat(i + 1, land), f"faktura@{web}"))
        if sf:
            acc.append((ACCOUNT[i], sf, C_NO[i] if i != 6 else None, f"https://www.{web}/", land, lei(f"C{i:02d}") if i in (0, 1, 10) else None))
    o = orgnr(DUPLICATE + 1)
    fcust.append((F_DUPLICATE, "Delta Marin AB, butik", o, None, "butik@delta.example"))
    acc += [(ACCOUNT[len(CUSTOMERS) + k], n, None, f"https://{n.split(' ')[0].lower()}.example", "SE", None) for k, n in enumerate(PROSPECTS)]
    head = [(1, o["no"], C_NO[o["customer"]], o["date"], "") for o in ORDERS]
    line = [(1, o["no"], (j + 1) * 10000, 2, I_NO[i], q, D(ITEMS[i][1]), D(ITEMS[i][1]) * q) for o in ORDERS for j, (i, q) in enumerate(o["lines"])]
    line.append((1, "101099", 10000, 2, I_NO[1], 3, D(80), D(240)))                      # the orphaned order line
    won = ORDERS[:12]
    opp = [(f"006E2E00000{k:02d}AAA", ACCOUNT[o["customer"]] if CUSTOMERS[o["customer"]][2] else ACCOUNT[0], f"Order {k + 1}", "Closed Won", o["date"],
            o["net"], o["no"]) for k, o in enumerate(won) if CUSTOMERS[o["customer"]][2]]
    opp += [(f"006E2E00001{k:02d}AAA", ACCOUNT[a], f"Offer {k + 1}", "Prospecting", "2027-03-31", D(5000 + 1000 * k), None) for k, a in enumerate((12, 13, 1))]
    inv = [(i["no"], i["card"], i["date"], i["ocr"], i["net"], i["total"] - i["net"], i["total"], "SEK", "true" if i["credits"] else "false",
            i["credits"], i["order"]) for i in INVOICES]
    pay = [(str(k), int(booked), amount, "2027-01-25", int(i_card(booked))) for k, (_, amount, _, booked) in enumerate(PAID, 1)]
    ps = purchases()
    sinv = [(str(k), S_NO[p["supplier"]], p["no"], p["ocr"], p["total"], "SEK", "true" if p["credits"] else "false", p["date"]) for k, p in enumerate(ps, 1)]
    given = {p["no"]: k for k, p in enumerate(ps, 1)}
    spay = [(str(k), given[p["no"]], p["paid"], "2027-01-28") for k, p in enumerate(s_paid(), 1)]
    gl, e = [], 0
    for doc, day, text, rows in vouchers():
        for a, v in rows:
            e += 1
            gl.append((e, a, day, doc, text, v))
    out = {
        "bc": {
            "CUSTOMER": (["NO", "NAME", "REGISTRATION_NUMBER", "VAT_REGISTRATION_NO", "COUNTRY_REGION_CODE", "E_MAIL", "LEI"], [S] * 7, cust),
            "VENDOR": (["NO", "NAME", "REGISTRATION_NUMBER", "VAT_REGISTRATION_NO", "BANKGIRO"], [S] * 5,
                       [(V_NO[i], n, _spelled(orgnr(50 + i), i), f"SE{orgnr(50 + i)}01", giro(i + 1 + (100 if i == CHANGED else 0))) for i, (n, _) in enumerate(SUPPLIERS)]),
            "ITEM": (["NO", "DESCRIPTION", "GTIN", "UNIT_PRICE"], [S, S, S, M], [(I_NO[i], n, gtin(i), D(p)) for i, (n, p) in enumerate(ITEMS)]),
            "SALES_HEADER": (["DOCUMENT_TYPE", "NO", "SELL_TO_CUSTOMER_NO", "ORDER_DATE", "CURRENCY_CODE"], [N, S, S, S, S], head),
            "SALES_LINE": (["DOCUMENT_TYPE", "DOCUMENT_NO", "LINE_NO", "TYPE", "NO", "QUANTITY", "UNIT_PRICE", "AMOUNT"], [N, S, N, N, S, N, M, M], line),
            "G_L_ACCOUNT": (["NO", "NAME"], [S, S], sorted(ACCOUNTS.items())),
            "G_L_ENTRY": (["ENTRY_NO", "G_L_ACCOUNT_NO", "POSTING_DATE", "DOCUMENT_NO", "DESCRIPTION", "AMOUNT"], [N, S, S, S, S, M], gl)},
        "fortnox": {
            "customers": (["CustomerNumber", "Name", "OrganisationNumber", "VATNumber", "Email"], [S] * 5, fcust),
            "articles": (["ArticleNumber", "Description", "EAN"], [S] * 3, [(I_NO[i], ITEMS[i][0], gtin(i)) for i in range(5)]),
            "invoices": (["DocumentNumber", "CustomerNumber", "InvoiceDate", "OCR", "Net", "TotalVAT", "Total", "Currency", "Credit",
                          "CreditInvoiceReference", "ExternalInvoiceReference1"], [S, S, S, S, M, M, M, S, S, S, S], inv),
            "invoicepayments": (["Number", "InvoiceNumber", "Amount", "PaymentDate", "InvoiceCustomerNumber"], [S, N, M, S, N], pay),
            "suppliers": (["SupplierNumber", "Name", "OrganisationNumber", "BG"], [S] * 4,
                          [(S_NO[i], n, orgnr(50 + i)[:6] + "-" + orgnr(50 + i)[6:], giro(i + 1)) for i, (_, n) in enumerate(SUPPLIERS)]),
            "supplierinvoices": (["GivenNumber", "SupplierNumber", "InvoiceNumber", "OCR", "Total", "Currency", "Credit", "InvoiceDate"], [S, S, S, S, M, S, S, S], sinv),
            "supplierinvoicepayments": (["Number", "InvoiceNumber", "Amount", "PaymentDate"], [S, N, M, S], spay)},
        "crm": {
            "Account": (["Id", "Name", "AccountNumber", "Website", "BillingCountry", "LEI__c"], [S] * 6, acc),
            "Opportunity": (["Id", "AccountId", "Name", "StageName", "CloseDate", "Amount", "BC_Order_No__c"], [S, S, S, S, S, M, S], opp)},
    }
    raw = files()
    bank, pep, sie = bank_files.flatten(raw["bank"]), peppol.flatten(raw["peppol"]), sie4.read(raw["sie"])
    assert not bank["refused"] and not pep["refused"] and not sie["refused"]
    from fabric_backend import bank_parse, sie_parse
    out["bank"] = _rows(bank["tables"], bank_parse)
    out["peppol"] = _rows(pep["tables"], peppol.peppol_parse)
    out["sie"] = {t: v for t, v in _rows(sie["tables"], sie_parse).items() if v[2]}
    out["ref"] = _registers()
    return out


def i_card(number: str) -> str:
    return next(i["card"] for i in INVOICES if i["no"] == number)


def _rows(tables: dict, parser) -> dict:
    kind = lambda c: N if c in parser.INTEGER_COLUMNS else M if c in parser.DECIMAL_COLUMNS else S
    return {t: (list(cols), [kind(c) for c in cols], [tuple(r[c] for c in cols) for r in tables[t]]) for t, cols in parser.TABLES.items()}


def _registers() -> dict:
    l1 = [(lei(f"C{i:02d}"), CUSTOMERS[i][0].upper(), CUSTOMERS[i][3], "ACTIVE", "LAPSED" if i == 10 else "ISSUED") for i in (0, 1, 10)]
    l1.append((lei("PARENT"), "BRAVO CHARLIE HOLDING AB", "SE", "ACTIVE", "ISSUED"))
    rr = [(lei(f"C{i:02d}"), "LEI", lei("PARENT"), "LEI", t, "ACTIVE", "PUBLISHED") for i in (0, 1)
          for t in ("IS_DIRECTLY_CONSOLIDATED_BY", "IS_ULTIMATELY_CONSOLIDATED_BY")]
    en = [(orgnr(i + 1, "NO"), CUSTOMERS[i][0].upper(), "AS", "true" if i == 9 else "false", "false", "false") for i in (8, 9)]
    return {"GLEIF_LEI": (["LEI", "Entity.LegalName", "Entity.LegalAddress.Country", "Entity.EntityStatus", "Registration.RegistrationStatus"], [S] * 5, l1),
            "GLEIF_RR": (["Relationship.StartNode.NodeID", "Relationship.StartNode.NodeIDType", "Relationship.EndNode.NodeID",
                          "Relationship.EndNode.NodeIDType", "Relationship.RelationshipType", "Relationship.RelationshipStatus",
                          "Registration.RegistrationStatus"], [S] * 7, rr),
            "BRREG_ENHETER": (["organisasjonsnummer", "navn", "organisasjonsform.kode", "konkurs", "underAvvikling",
                               "underTvangsavviklingEllerTvangsopplosning"], [S] * 6, en)}


def data(schemas=SCHEMAS) -> dict:
    """{schema: {table: (columns, types, rows)}}, the form multi_system_demo.sqlite reads."""
    return {s: _data()[s] for s in schemas}


def sqlite(schemas=SCHEMAS):
    s, execute = multi_system_demo.sqlite(data=data(schemas))

    def run(sql: str):
        return execute(once(sql))
    run.__dict__.update(execute.__dict__)
    return s, run


def install(monkeypatch, schemas=SCHEMAS):
    """The server tools and the workload's API over the company, as one lakehouse, with SWITCHES on. Any write fails."""
    from fixtures import multi_system
    for name in SWITCHES:
        monkeypatch.setenv(name, "1")
    return multi_system.install(monkeypatch, data=data(schemas))


def records(schema: str, table: str) -> list[dict]:
    cols, _, rows = _data()[schema][table]
    return [dict(zip(cols, r)) for r in rows]


# ------------------------------------------------------------------------------------------------ the truth
def entities(concept: str = "customer") -> dict[tuple[str, str], str]:
    """{(schema, key): entity} of every master row: which rows are one real customer, supplier or product."""
    out = {}
    if concept == "customer":
        out |= {("bc", C_NO[i]): f"C{i + 1}" for i in range(len(CUSTOMERS))}
        out |= {("fortnox", F_NO[i]): f"C{i + 1}" for i in F_NO} | {("fortnox", F_DUPLICATE): f"C{DUPLICATE + 1}"}
        out |= {("crm", ACCOUNT[i]): f"C{i + 1}" for i, c in enumerate(CUSTOMERS) if c[2]}
        out |= {("crm", ACCOUNT[len(CUSTOMERS) + k]): f"P{k + 1}" for k in range(len(PROSPECTS))}
    elif concept == "supplier":
        out |= {("bc", V_NO[i]): f"S{i + 1}" for i in range(len(SUPPLIERS))} | {("fortnox", S_NO[i]): f"S{i + 1}" for i in range(len(SUPPLIERS))}
        out |= {("peppol", f"0007|{orgnr(50 + s)}"): f"S{s + 1}" for s in {p[0] for p in PURCHASES}}
    else:
        out |= {("bc", n): f"I{i + 1}" for i, n in enumerate(I_NO)} | {("fortnox", n): f"I{i + 1}" for i, n in enumerate(I_NO[:5])}
        out |= {("peppol", f"0007|{orgnr(50 + p[0])}|X{p[0]}{p[2]}"): f"I{p[2] + 1}" for p in PURCHASES}
    return out


def pairs(concept: str = "customer") -> set[frozenset]:
    """The true pairs: two master rows of two systems that are one real thing."""
    e = list(entities(concept).items())
    return {frozenset((a, b)) for i, (a, x) in enumerate(e) for b, y in e[i + 1:] if x == y and a[0] != b[0]}


def truth() -> dict:
    """The numbers a report must show."""
    gl = {}
    for _, _, _, rows in vouchers():
        for a, v in rows:
            gl[a] = gl.get(a, D(0)) + v
    per = {}
    for i in INVOICES:
        per[f"C{i['customer'] + 1}"] = per.get(f"C{i['customer'] + 1}", D(0)) + i["net"]
    return {"invoiced_net": sum(i["net"] for i in INVOICES), "invoiced_net_per_customer": per, "order_net": sum(o["net"] for o in ORDERS),
            "ledger": gl, "sie_missing": {"6570": D("450.00"), "1930": D("-450.00")}, "received": sum(p[1] for p in PAID),
            "paid_out": sum(p["paid"] for p in s_paid()), "customers": len(CUSTOMERS), "unpaid": set(UNPAID),
            "won": sum(o["net"] for o in ORDERS[:12] if CUSTOMERS[o["customer"]][2])}


def score(found: set, right: set) -> dict:
    """Precision and recall as counts, so a small number is seen as one."""
    hit = len(found & right)
    return {"found": len(found), "right": hit, "false": len(found - right), "missed": len(right - found), "of": len(right)}


def joined_pairs(crosswalk) -> set[frozenset]:
    """The pairs a built xref table joins: rows (key, source_system, source_key) of two systems with one key."""
    groups: dict = {}
    for k, system, key in crosswalk:
        groups.setdefault(k, []).append((system, key))
    return {frozenset((a, b)) for g in groups.values() for i, a in enumerate(g) for b in g[i + 1:] if a[0] != b[0]}
