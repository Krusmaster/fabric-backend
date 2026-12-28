"""2026-12-27, round BANK1: bank files as a source (docs/BANK-FILES.md).

Behind the operator switch KRUSGRAPH_BANK_FILES (off by default). Off, nothing here is read: no source card, no pack,
no privacy rule, and every answer is the same as without this module.

On, the switch adds:
- two source cards (bank_data/cards): `bank_iso20022` (camt.053, camt.054, pain.001) and `bgmax`, read by ingest_plan
  with the routes file to OneLake (I2 shortcut, I8 upload) and, for XML, Dataflow Gen2 (I6);
- the pack `bank_files` (bank_data/packs/bank_files) over the six flattened tables, read by sap_pack like any pack: keys,
  relationships, amounts and the personal columns (the counterparty's NAME under P1, its IBAN and other account id
  under P7, a bank account number, its ORG_NUMBER under P4, and the free texts under P1);
- notebook_draft(): a PySpark notebook draft that flattens the files into the six tables in the customer's Fabric. It
  is a draft: nothing is created and nothing runs here.

    flatten(files)                       -> the six tables of {file name: bytes}, with what was refused or ignored
    findings(tables)                     -> the traps the rows show (B1-B4, and C1 for currencies)
    masked(tables, show_personal_data)   -> the tables with the columns in PERSONAL masked
    queries(show_personal_data)          -> drafted SQL over the tables; personal columns only with show_personal_data
    notebook_draft(...)                  -> the notebook source (Fabric's notebook-content.py form)
    demo()                               -> synthetic files with planted traps, flattened and checked

Check digits are round IDCHK1's (fabric_backend.id_checks): iban_check() is id_checks.iban_valid, and the OCR mod 10
check of bank_parse is id_checks.luhn_valid. The notebook draft runs in the customer's Fabric without Krusgraph, so it
carries luhn_valid's source (inspect.getsource) in a cell of its own; no check digit is written twice. The link from a payment to an invoice (OCR or EndToEndId against the invoice) is round
PAYREF1's and is not built here.
"""
from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

from . import bank_parse

SWITCH = "KRUSGRAPH_BANK_FILES"
VERSION = bank_parse.VERSION
DATA = Path(__file__).with_name("bank_data")
PACK = "bank_files"
PERSONAL_RULES = {"P7": "a bank account number"}
PERSONAL = {"BANK_ENTRY": {"ADDITIONAL_INFO": "P1"}, "BANK_TRANSACTION": {"REMITTANCE_TEXT": "P1"},
            "BANK_COUNTERPARTY": {"NAME": "P1", "IBAN": "P7", "OTHER_ID": "P7", "ORG_NUMBER": "P4"}}
MASK = "***"
PARAMETER = "show_personal_data"


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def cards() -> dict[str, dict]:
    """{card id: card} of the bank cards; empty when the switch is off."""
    if not on():
        return {}
    out = {}
    for p in sorted((DATA / "cards").glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        out[c["card"]] = c
    return out


def packs() -> dict[str, Path]:
    """{pack name: directory} of the bank pack; empty when the switch is off."""
    return {PACK: DATA / "packs" / PACK} if on() else {}


def rule_text(rule: str) -> str | None:
    """What a personal-data rule this module adds means (P7), or None."""
    return PERSONAL_RULES.get(rule)


# ------------------------------------------------------------------ check digits ------------------------------------
def iban_check(iban: str | None) -> str:
    """"passed", "failed" or "not_checked" (no IBAN): id_checks.iban_valid, round IDCHK1's IBAN check."""
    if not iban:
        return "not_checked"
    from . import id_checks
    return "passed" if id_checks.iban_valid(iban) else "failed"


# ------------------------------------------------------------------ flatten -----------------------------------------
def flatten(files: dict[str, bytes]) -> dict:
    """The six tables of the files (by name, in name order), what was refused and the BgMax records ignored."""
    results, refused, ignored, formats = [], [], [], []
    for name in sorted(files):
        try:
            r = bank_parse.parse(files[name], name)
        except bank_parse.Refused as e:
            refused.append({"file": name, "why": str(e)})
            continue
        results.append(r)
        formats.append({"file": name, "format": r["format"], "version": r["version"]})
        ignored += [{"file": name, **x} for x in r["ignored"]]
    return {"bank_files_version": VERSION, "files": formats, "refused": refused, "ignored": ignored,
            "tables": bank_parse.merge(results)}


# ------------------------------------------------------------------ findings ----------------------------------------
def _currencies() -> frozenset[str]:
    from . import code_lists
    return next(iter(code_lists.codes("currency").values()))


def findings(tables: dict[str, list[dict]]) -> list[dict]:
    """What the rows show that a link or a sum must not ignore, by fixed rules:
    B1 EndToEndId NOTPROVIDED (no reference given; never compared),
    B2 a structured reference whose check digit fails (kept; never used to find an invoice),
    B3 one checked reference on more than one incoming entry of one message type (partial payments, or the same
       payment twice),
    B4 one EndToEndId on more than one entry of an account and message type (not a key; a pain.001 order and the
       statement entry it became share theirs on purpose: that pair is round PAYREF1's),
    C1 more than one currency on one account, or a currency outside ISO 4217 (sum per currency only)."""
    out: list[dict] = []
    tx = tables.get("BANK_TRANSACTION", [])
    entries = {(e["STATEMENT_ID"], e["ENTRY_NO"]): e for e in tables.get("BANK_ENTRY", [])}
    ph = [t for t in tx if t.get("END_TO_END_ID_PLACEHOLDER")]
    if ph:
        out.append({"rule": "B1", "what": "EndToEndId NOTPROVIDED", "rows": len(ph),
                    "where": [f"{t['STATEMENT_ID']} entry {t['ENTRY_NO']}" for t in ph],
                    "then": "No reference was given. The value is moved to END_TO_END_ID_PLACEHOLDER and never compared, "
                            "so the payments are not read as one."})
    refs = tables.get("BANK_REFERENCE", [])
    bad = [r for r in refs if r.get("CHECK_RESULT") == "failed"]
    if bad:
        out.append({"rule": "B2", "what": "a reference whose check digit fails", "rows": len(bad),
                    "where": [f"{r['STATEMENT_ID']} entry {r['ENTRY_NO']}: {r['REFERENCE']} ({r['CHECK_RULE']})" for r in bad],
                    "then": "Kept as it is and marked failed: it is never used to find an invoice. A KID can carry a "
                            "mod 11 check digit, which is not checked here."})
    kind = {s["STATEMENT_ID"]: s["MESSAGE_TYPE"] for s in tables.get("BANK_STATEMENT", [])}
    by_ref: dict[tuple, set] = {}
    for r in refs:                       # incoming references, within one message type (camt.054 and camt.053 can
        k = kind.get(r["STATEMENT_ID"])  # report the same payment); pain.001 orders are outgoing
        if r.get("CHECK_RESULT") == "passed" and k != "pain.001":
            by_ref.setdefault((k, r["REFERENCE"]), set()).add((r["STATEMENT_ID"], r["ENTRY_NO"]))
    for (_, ref), where in sorted(by_ref.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        if len(where) > 1:
            amounts = [entries[w]["AMOUNT"] for w in sorted(where) if w in entries]
            out.append({"rule": "B3", "what": "one reference on more than one entry", "reference": ref, "rows": len(where),
                        "where": [f"{s} entry {n}" for s, n in sorted(where)],
                        "amounts": [str(a) for a in amounts],
                        "then": "Partial payments of one invoice, or the same payment twice: the bank files cannot tell. "
                                "Round PAYREF1 compares the sum with the invoice; nothing is summed or settled here."})
    by_e2e: dict[tuple, set] = {}
    for t in tx:
        if t.get("END_TO_END_ID"):
            e = entries.get((t["STATEMENT_ID"], t["ENTRY_NO"])) or {}
            k = (kind.get(t["STATEMENT_ID"]), e.get("ACCOUNT_ID"), t["END_TO_END_ID"])
            by_e2e.setdefault(k, set()).add((t["STATEMENT_ID"], t["ENTRY_NO"]))
    for (_, acct, e2e), where in sorted(by_e2e.items(), key=lambda x: tuple(str(v) for v in x[0])):
        if len(where) > 1:
            out.append({"rule": "B4", "what": "one EndToEndId on more than one entry", "end_to_end_id": e2e,
                        "account": acct, "rows": len(where), "where": [f"{s} entry {n}" for s, n in sorted(where)],
                        "then": "EndToEndId is the payer's reference, not a key: the entries stay apart (the key is the "
                                "entry's place in its statement)."})
    known = _currencies()
    per_acct: dict[str, set] = {}
    for e in entries.values():
        if e.get("CURRENCY"):
            per_acct.setdefault(e.get("ACCOUNT_ID") or "", set()).add(e["CURRENCY"])
    for acct, ccys in sorted(per_acct.items()):
        outside = sorted(c for c in ccys if c not in known)
        if len(ccys) > 1 or outside:
            out.append({"rule": "C1", "what": "more than one currency on one account" if len(ccys) > 1 else "a currency outside ISO 4217",
                        "account": acct, "currencies": sorted(ccys), "outside_iso_4217": outside,
                        "then": "No plain sum over the account: sum AMOUNT per CURRENCY (code_lists' rule C1)."})
    return out


# ------------------------------------------------------------------ personal data -----------------------------------
def masked(tables: dict[str, list[dict]], show_personal_data: bool = False) -> tuple[dict, list[dict]]:
    """The tables with the personal columns masked (NULL stays NULL), and which columns were masked or shown."""
    out = {}
    said = []
    for t, rows in tables.items():
        cols = PERSONAL.get(t, {})
        if not cols:
            out[t] = rows
            continue
        out[t] = rows if show_personal_data else [
            {k: (MASK if k in cols and v is not None else v) for k, v in r.items()} for r in rows]
        said += [{"table": t, "column": c, "rule": rule, "shown": bool(show_personal_data)} for c, rule in cols.items()]
    return out, said


def queries(show_personal_data: bool = False, schema: str = "silver") -> list[dict]:
    """Drafted SQL over the flattened tables (T-SQL for the lakehouse's SQL analytics endpoint). The counterparty's
    NAME, IBAN, OTHER_ID and ORG_NUMBER are left out unless show_personal_data=true."""
    cp = ["c.ROLE", "c.BANKGIRO"] + (["c.ORG_NUMBER", "c.NAME", "c.IBAN", "c.OTHER_ID"] if show_personal_data else [])
    # DRAFTSUM1: per kind of file too; a camt.054 notification or a BgMax deposit is often on the camt.053 statement as well
    q1 = (f"SELECT e.ACCOUNT_ID, e.CURRENCY, s.MESSAGE_TYPE, SUM(e.SIGNED_AMOUNT) AS NET_AMOUNT, COUNT(*) AS ENTRIES\n"
          f"FROM {schema}.bank_entry AS e\nJOIN {schema}.bank_statement AS s ON s.STATEMENT_ID = e.STATEMENT_ID\n"
          f"GROUP BY e.ACCOUNT_ID, e.CURRENCY, s.MESSAGE_TYPE;")
    q2 = (f"SELECT e.STATEMENT_ID, e.ENTRY_NO, e.BOOKING_DATE, e.AMOUNT, e.CURRENCY, e.CDT_DBT_IND,\n"
          f"       r.REFERENCE, r.REFERENCE_KIND, r.CHECK_RESULT, {', '.join(cp)}\n"
          f"FROM {schema}.bank_entry AS e\n"
          f"JOIN {schema}.bank_transaction AS t ON t.STATEMENT_ID = e.STATEMENT_ID AND t.ENTRY_NO = e.ENTRY_NO\n"
          f"LEFT JOIN {schema}.bank_reference AS r ON r.STATEMENT_ID = t.STATEMENT_ID AND r.ENTRY_NO = t.ENTRY_NO AND r.TX_NO = t.TX_NO\n"
          f"LEFT JOIN {schema}.bank_counterparty AS c ON c.STATEMENT_ID = t.STATEMENT_ID AND c.ENTRY_NO = t.ENTRY_NO AND c.TX_NO = t.TX_NO;")
    note = ("NAME, IBAN, OTHER_ID and ORG_NUMBER are shown (show_personal_data=true): handle the answer as personal data."
            if show_personal_data else
            "The counterparty's NAME, IBAN, OTHER_ID and ORG_NUMBER are left out (personal data when a person pays: P1, P7, P4); "
            "ask again with show_personal_data=true to draft them in.")
    return [{"what": "net amount per account, currency and kind of file (never over currencies, and never over kinds of file: one booking can be in two)", "sql": q1},
            {"what": "entries with their references and counterparty, one row per transaction detail and reference "
                     "(do not sum AMOUNT over this query: an entry repeats per detail)", "sql": q2, "note": note}]


# ------------------------------------------------------------------ the notebook draft ------------------------------
def _decimal_text(v):
    return str(v) if isinstance(v, Decimal) else v


def notebook_draft(files_folder: str = "Files/bank", target_schema: str = "silver") -> dict:
    """A PySpark notebook (Fabric's notebook-content.py) that flattens the bank files in `files_folder` of the default
    lakehouse into the six tables in `target_schema`. A draft: nothing is created and nothing runs here."""
    from . import notebook as _nb
    parser = (Path(__file__).with_name("bank_parse.py")).read_text(encoding="utf-8")
    params = f'files_folder = {files_folder!r}\ntarget_schema = {target_schema!r}'
    run = '''import os
from decimal import Decimal
from pyspark.sql import types as T

root = os.path.join("/lakehouse/default", files_folder)
files = {}
for dirpath, _, names in os.walk(root):
    for n in sorted(names):
        files[os.path.relpath(os.path.join(dirpath, n), root)] = os.path.join(dirpath, n)

results, refused, ignored = [], [], []
for name in sorted(files):
    if os.path.getsize(files[name]) > MAX_BYTES:      # before the file is read into memory
        refused.append((name, f"the file is larger than {MAX_BYTES} bytes"))
        continue
    try:
        with open(files[name], "rb") as fh:
            r = parse(fh.read(), name)
    except Refused as e:
        refused.append((name, str(e)))
        continue
    results.append(r)
    ignored += [(name, x["line"], x["record_type"]) for x in r["ignored"]]
tables = merge(results)

def spark_type(col):
    if col in INTEGER_COLUMNS:
        return T.IntegerType()
    if col in DECIMAL_COLUMNS:
        return T.DecimalType(38, 5)
    return T.StringType()

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {target_schema}")
for table, cols in TABLES.items():
    schema = T.StructType([T.StructField(c, spark_type(c), True) for c in cols])
    rows = [tuple(r[c] for c in cols) for r in tables[table]]
    df = spark.createDataFrame(rows, schema)
    df.write.mode("overwrite").format("delta").saveAsTable(f"{target_schema}.{table.lower()}")

print(f"files read: {len(results)}, refused: {len(refused)}, records ignored: {len(ignored)}")
for name, why in refused:
    print(f"refused {name}: {why}")
'''
    md = ("Bank files to tables (draft by Krusgraph, round BANK1). Reads camt.053, camt.054, pain.001 and BgMax files in "
          "the default lakehouse's Files and writes six Delta tables. Not run by Krusgraph: read it, change it, run it. "
          "It overwrites the six tables in target_schema on every run. XML with a DOCTYPE or ENTITY declaration is "
          "refused. BgMax record types the parser does not read are ignored and counted. The counterparty's NAME, "
          "IBAN and ORG_NUMBER are personal data when a person pays, and the free texts can name one: restrict who "
          "reads bank_counterparty, bank_transaction and bank_entry.")
    from . import id_checks
    import inspect
    luhn = f"DIGITS = {id_checks.DIGITS!r}\n\n\n" + inspect.getsource(id_checks.luhn_valid)
    cells = [("markdown", md), ("parameters", params), ("code", luhn), ("code", parser), ("code", run)]
    source = _nb.fabric_source(cells, _nb.notebook_metadata())
    return {"kind": "draft", "creates": [], "runs": False, "files_folder": files_folder, "target_schema": target_schema,
            "writes": [f"{target_schema}.{t.lower()}" for t in bank_parse.TABLES], "source": source,
            "note": "A draft for the customer's own Fabric. Krusgraph creates no notebook and runs nothing here."}


# ------------------------------------------------------------------ the demo ----------------------------------------
# Synthetic files: invented names (Alpha AB, Beta Bygg AB, Gamma Konsult AB) and computed fictitious IBANs with a valid
# check digit (bank code 999). No real account, company or person.
OWN_IBAN = "SE9399900000000000000001"
PAYER_IBAN = "SE6699900000000000000002"
PERSON_IBAN = "SE3999900000000000000003"
SUPPLIER_IBAN = "SE1299900000000000000004"
OCR_OK = ("10002343", "10002350", "10002368", "10002384")
OCR_BAD = "10002344"                   # 10002343 with its last digit changed: the mod 10 check fails


def _camt053() -> bytes:
    def ntry(ref, amt, ccy, ind, e2e, name, iban, ocr, svc):
        strd = f"<Strd><CdtrRefInf><Ref>{ocr}</Ref></CdtrRefInf></Strd>" if ocr else ""
        return (f"<Ntry><Amt Ccy=\"{ccy}\">{amt}</Amt><CdtDbtInd>{ind}</CdtDbtInd><BookgDt><Dt>2026-12-21</Dt></BookgDt>"
                f"<ValDt><Dt>2026-12-21</Dt></ValDt><AcctSvcrRef>{svc}</AcctSvcrRef><NtryDtls><TxDtls>"
                f"<Refs><EndToEndId>{e2e}</EndToEndId></Refs>"
                f"<RltdPties><Dbtr><Pty><Nm>{name}</Nm></Pty></Dbtr><DbtrAcct><Id><IBAN>{iban}</IBAN></Id></DbtrAcct></RltdPties>"
                f"<RmtInf>{strd}</RmtInf></TxDtls></NtryDtls><AddtlNtryInf>{ref}</AddtlNtryInf></Ntry>")
    entries = "".join([
        ntry("payment", "1000.00", "SEK", "CRDT", "NOTPROVIDED", "Beta Bygg AB", PAYER_IBAN, OCR_OK[0], "SVC-0001"),
        ntry("wrong OCR", "250.00", "SEK", "CRDT", "E2E-BETA-7", "Beta Bygg AB", PAYER_IBAN, OCR_BAD, "SVC-0002"),
        ntry("first half", "500.00", "SEK", "CRDT", "E2E-PRIV-1", "Private Payer", PERSON_IBAN, OCR_OK[1], "SVC-0003"),
        ntry("second half", "500.00", "SEK", "CRDT", "E2E-PRIV-1", "Private Payer", PERSON_IBAN, OCR_OK[1], "SVC-0004"),
        ntry("in euro", "80.00", "EUR", "CRDT", "E2E-GAMMA-3", "Gamma Konsult AB", PAYER_IBAN, OCR_OK[2], "SVC-0005"),
        ntry("supplier paid", "300.00", "SEK", "DBIT", "E2E-ALPHA-PAY-1", "Alpha AB", OWN_IBAN, "", "SVC-0006"),
    ])
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:camt.053.001.08\"><BkToCstmrStmt>"
            "<GrpHdr><MsgId>DEMO-STMT-1</MsgId><CreDtTm>2026-12-22T06:00:00</CreDtTm></GrpHdr>"
            f"<Stmt><Id>DEMO-STMT-1</Id><CreDtTm>2026-12-22T06:00:00</CreDtTm><Acct><Id><IBAN>{OWN_IBAN}</IBAN></Id></Acct>"
            "<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy=\"SEK\">10000.00</Amt><CdtDbtInd>CRDT</CdtDbtInd></Bal>"
            f"{entries}</Stmt></BkToCstmrStmt></Document>").encode("utf-8")


def _camt054() -> bytes:
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:camt.054.001.04\"><BkToCstmrDbtCdtNtfctn>"
            "<GrpHdr><MsgId>DEMO-NTF-1</MsgId></GrpHdr>"
            f"<Ntfctn><Id>DEMO-NTF-1</Id><CreDtTm>2026-12-22T07:00:00</CreDtTm><Acct><Id><IBAN>{OWN_IBAN}</IBAN></Id></Acct>"
            "<Ntry><Amt Ccy=\"SEK\">120.00</Amt><CdtDbtInd>CRDT</CdtDbtInd><BookgDt><Dt>2026-12-22</Dt></BookgDt>"
            "<AcctSvcrRef>SVC-0101</AcctSvcrRef><NtryDtls><TxDtls><Refs><EndToEndId>E2E-BETA-9</EndToEndId></Refs>"
            f"<RltdPties><Dbtr><Nm>Beta Bygg AB</Nm></Dbtr><DbtrAcct><Id><IBAN>{PAYER_IBAN}</IBAN></Id></DbtrAcct></RltdPties>"
            "<RmtInf><Strd><CdtrRefInf><Ref>RF18539007547034</Ref></CdtrRefInf></Strd></RmtInf>"
            "</TxDtls></NtryDtls></Ntry></Ntfctn></BkToCstmrDbtCdtNtfctn></Document>").encode("utf-8")


def _pain001() -> bytes:
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
            "<Document xmlns=\"urn:iso:std:iso:20022:tech:xsd:pain.001.001.09\"><CstmrCdtTrfInitn>"
            "<GrpHdr><MsgId>DEMO-PAY-1</MsgId><CreDtTm>2026-12-20T09:00:00</CreDtTm><NbOfTxs>1</NbOfTxs></GrpHdr>"
            "<PmtInf><PmtInfId>DEMO-PMT-1</PmtInfId><ReqdExctnDt><Dt>2026-12-21</Dt></ReqdExctnDt>"
            f"<Dbtr><Nm>Alpha AB</Nm></Dbtr><DbtrAcct><Id><IBAN>{OWN_IBAN}</IBAN></Id></DbtrAcct>"
            "<CdtTrfTxInf><PmtId><InstrId>DEMO-INSTR-1</InstrId><EndToEndId>E2E-ALPHA-PAY-1</EndToEndId></PmtId>"
            "<Amt><InstdAmt Ccy=\"SEK\">300.00</InstdAmt></Amt><Cdtr><Nm>Delta Leverans AB</Nm></Cdtr>"
            f"<CdtrAcct><Id><IBAN>{SUPPLIER_IBAN}</IBAN></Id></CdtrAcct>"
            "<RmtInf><Strd><CdtrRefInf><Ref>4455663</Ref></CdtrRefInf></Strd></RmtInf></CdtTrfTxInf>"
            "</PmtInf></CstmrCdtTrfInitn></Document>").encode("utf-8")


def _bg(*fields: tuple[int, str]) -> str:
    line = [" "] * 80
    for pos, text in fields:
        for i, ch in enumerate(text):
            line[pos - 1 + i] = ch
    return "".join(line)


def _bgmax() -> bytes:
    lines = [
        _bg((1, "01"), (3, "BGMAX"), (23, "01"), (25, "20261222061500000000"), (45, "T")),
        _bg((1, "05"), (3, "0099999991"), (23, "SEK")),
        _bg((1, "20"), (3, "0099999992"), (13, OCR_OK[3].ljust(25)), (38, "000000000000040000"), (56, "2"), (57, "1"), (58, "000000000101"), (70, "0")),
        _bg((1, "26"), (3, "Gamma Konsult AB")),
        _bg((1, "29"), (3, "009999999999")),
        _bg((1, "20"), (3, "0000000000"), (13, "10002369".ljust(25)), (38, "000000000000015000"), (56, "4"), (57, "1"), (58, "000000000102"), (70, "0")),
        _bg((1, "26"), (3, "Private Payer")),
        _bg((1, "99"), (3, "a record type the parser does not read")),
        _bg((1, "15"), (3, "99900000000000001".rjust(35, "0")), (38, "20261222"), (46, "00001"), (51, "000000000000055000"), (69, "SEK"), (72, "00000002"), (80, "K")),
        _bg((1, "70"), (3, "00000002"), (11, "00000000"), (19, "00000000"), (27, "00000001")),
    ]
    return ("\n".join(lines) + "\n").encode("latin-1")


def demo_files() -> dict[str, bytes]:
    return {"demo_camt053.xml": _camt053(), "demo_camt054.xml": _camt054(), "demo_pain001.xml": _pain001(),
            "demo_bgmax.txt": _bgmax()}


TRAPS = {
    "B1": "EndToEndId NOTPROVIDED on the first camt.053 entry",
    "B2": "a wrong OCR: 10002344 (camt.053 entry 2) and 10002369 (BgMax payment 2) fail the mod 10 check",
    "B3": "a partial payment: OCR 10002350 paid twice, 500.00 + 500.00 (camt.053 entries 3 and 4)",
    "B4": "two entries with the same EndToEndId E2E-PRIV-1 (camt.053 entries 3 and 4)",
    "C1": "mixed currency: an 80.00 EUR entry on the SEK account (camt.053 entry 5)",
}


def demo(show_personal_data: bool = False) -> dict:
    """The synthetic files flattened, the traps they plant and what the rules find, with personal data masked."""
    flat = flatten(demo_files())
    found = findings(flat["tables"])
    tables, said = masked(flat["tables"], show_personal_data)
    counts = {t: len(r) for t, r in flat["tables"].items()}
    return {"bank_files_version": VERSION, "kind": "demo", "synthetic": True, "files": flat["files"],
            "refused": flat["refused"], "ignored": flat["ignored"], "counts": counts, "planted": TRAPS,
            "findings": json.loads(json.dumps(found, default=_decimal_text)),
            "personal_data": said,
            "tables": json.loads(json.dumps(tables, default=_decimal_text)),
            "not_built": "The link to invoices (an OCR or RF reference to the invoice, EndToEndId from pain.001 to the "
                         "statement) is round PAYREF1's."}
