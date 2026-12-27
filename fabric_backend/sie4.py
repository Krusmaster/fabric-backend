"""2026-12-27, round SIE1: SIE type 4 files as a source (docs/SIE4.md).

Behind the operator switch KRUSGRAPH_SIE4 (off by default). Off, nothing here is read: no source card, no pack, and
every answer is the same as without this module.

On, the switch adds:
- the source card `sie4` (sie_data/cards/sie4.json), read by ingest_plan with the route file to OneLake (I8): the
  accounting program exports the file, a person puts it in a lakehouse's Files;
- the pack `sie4` (sie_data/packs/sie4) over the tables sie_parse.py writes, read by sap_pack like any pack: keys,
  relationships, amounts and the personal columns;
- notebook_draft(): a PySpark notebook draft that reads the files into the tables in the customer's Fabric. It is a
  draft: nothing is created and nothing runs here.

    read(files)          -> the tables of {file name: bytes}, with what was not recognised, refused or noted
    findings(read)       -> what the rows show, by rules L1-L6 (counts, not claims)
    notebook_draft(...)  -> the notebook source (Fabric's notebook-content.py form)
    demo()               -> two synthetic companies with planted traps, read and checked

The organisation number's check digit is round IDCHK1's: orgnr_check() calls fabric_backend.id_checks.se_orgnr_valid.
No check digit is computed here.

The organisation number from #ORGNR is not offered to cross_match as a customer master: #ORGNR names the company
that keeps the books, not one of its customers (docs/SIE4.md, "Next steps").
"""
from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path

from . import sie_parse

SWITCH = "KRUSGRAPH_SIE4"
VERSION = sie_parse.VERSION
DATA = Path(__file__).with_name("sie_data")
PACK = "sie4"

RULES = {
    "L1": "a voucher whose counting rows do not sum to zero",
    "L2": "an account whose opening balance plus transactions is not its closing balance (or result) for the year",
    "L3": "one account number named differently in two companies",
    "L4": "a record type the parser does not know, or a record that does not follow the format",
    "L5": "an organisation number that is missing, not in the form NNNNNN-NNNN, or whose check digit fails",
    "L6": "a key that repeats, or two files of one company",
    "L7": "an account whose sum in the SIE file is not its sum in the ledger the file came from (sie_ledger.py)",
}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def cards() -> dict[str, dict]:
    """{card id: card} of the SIE card; empty when the switch is off."""
    if not on():
        return {}
    out = {}
    for p in sorted((DATA / "cards").glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        out[c["card"]] = c
    return out


def packs() -> dict[str, Path]:
    """{pack name: directory} of the SIE pack; empty when the switch is off."""
    return {PACK: DATA / "packs" / PACK} if on() else {}


# ------------------------------------------------------------------ the organisation number -------------------------
def orgnr_check(orgnr: str | None) -> str:
    """"passed", "failed" or "not_checked" (no number): round IDCHK1's check of a Swedish organisation number
    (id_checks.se_orgnr_valid: ten digits, Luhn). This module computes no check digit of its own."""
    from . import id_checks
    if not orgnr:
        return "not_checked"
    return "passed" if id_checks.se_orgnr_valid(orgnr) else "failed"


# ------------------------------------------------------------------ reading -----------------------------------------
def read(files: dict[str, bytes]) -> dict:
    """The tables of the files (in name order), what was refused, not recognised or noted, per file."""
    results, refused, files_out = [], [], []
    for name in sorted(files):
        try:
            r = sie_parse.parse(files[name], name)
        except sie_parse.Refused as e:
            refused.append({"file": name, "why": str(e)})
            continue
        results.append(r)
        files_out.append({"file": name, "company": r["tables"]["SIE_COMPANY"][0]["COMPANY_ID"],
                          "records": r["records"], "unknown": r["unknown"], "problems": r["problems"],
                          "notes": r["notes"], "not_read": r["not_read"], "checksum": r["checksum"]})
    m = sie_parse.merge(results)
    return {"sie_parse_version": VERSION, "files": files_out, "refused": refused, "merged": m["merged"],
            "tables": m["tables"]}


def findings(r: dict) -> list[dict]:
    """What the files and rows show, by fixed rules (each a count with where it is; nothing is changed):
    L1 unbalanced vouchers, L2 balances that do not reconcile (opening + transactions = closing, per company, year with
    vouchers and account; the ledger is checked against itself, never against another system's line), L3 one account
    number named differently in two companies, L4 unknown or malformed records with their line, L5 the organisation
    number, L6 repeated keys and two files of one company."""
    t = r["tables"]
    c = sie_parse.checks(t)
    out: list[dict] = []
    if c["vouchers"]["unbalanced"]:
        out.append({"rule": "L1", "what": RULES["L1"], "rows": len(c["vouchers"]["unbalanced"]),
                    "of": c["vouchers"]["checked"], "where": c["vouchers"]["unbalanced"],
                    "then": "4B: a voucher is to balance. The voucher is kept as the file has it; a sum over its rows "
                            "is not a ledger total until the file is exported again."})
    if c["balances"]["differ"]:
        out.append({"rule": "L2", "what": RULES["L2"], "rows": len(c["balances"]["differ"]),
                    "of": c["balances"]["checked"], "where": c["balances"]["differ"],
                    "then": "The file's closing balance is not what its own opening balance and vouchers add up to. "
                            "Both are kept; ask for a new export before a report uses either."})
    if c["account_names"]["named_differently"]:
        out.append({"rule": "L3", "what": RULES["L3"], "rows": len(c["account_names"]["named_differently"]),
                    "where": c["account_names"]["named_differently"],
                    "then": "An account is the company's own: the key is the company and the account number, and no "
                            "link is made between two companies' accounts. A group chart needs the customer's own "
                            "mapping."})
    bad = [{"file": f["file"], **u, "kind": "unknown record type"} for f in r["files"] for u in f["unknown"]]
    bad += [{"file": f["file"], **p, "kind": "does not follow the format"} for f in r["files"] for p in f["problems"]]
    if bad:
        out.append({"rule": "L4", "what": RULES["L4"], "rows": len(bad), "where": bad,
                    "then": "Each line is skipped and listed with its number; the rest of the file is read."})
    orgnr = []
    for co in t["SIE_COMPANY"]:
        if not co["ORGNR"]:
            orgnr.append({"company": co["COMPANY_ID"], "file": co["FILE_NAME"], "check": "no #ORGNR"})
            continue
        form = sie_parse._ORGNR_FORM.fullmatch(co["ORGNR"]) is not None
        chk = orgnr_check(co["ORGNR"])
        if not form or chk == "failed":
            orgnr.append({"company": co["COMPANY_ID"], "file": co["FILE_NAME"], "form": form, "check": chk})
    if orgnr:
        out.append({"rule": "L5", "what": RULES["L5"], "rows": len(orgnr), "where": orgnr,
                    "then": "A company without a sound organisation number is kept, and never matched by it."})
    if c["keys"]["repeated"] or r["merged"]:
        out.append({"rule": "L6", "what": RULES["L6"], "repeated": c["keys"]["repeated"], "merged": r["merged"],
                    "then": "A repeated key is counted, not removed. Load one file per company and financial year."})
    return out


def _plain(v):
    return str(v) if isinstance(v, Decimal) else v


# ------------------------------------------------------------------ the notebook draft ------------------------------
def notebook_draft(files_folder: str = "Files/sie", target_schema: str = "silver") -> dict:
    """A PySpark notebook (Fabric's notebook-content.py) that reads the SIE files in `files_folder` of the default
    lakehouse into the tables in `target_schema`, and prints the checks as counts. A draft: nothing is created and
    nothing runs here."""
    from . import notebook as _nb
    parser = Path(__file__).with_name("sie_parse.py").read_text(encoding="utf-8")
    params = f"files_folder = {files_folder!r}\ntarget_schema = {target_schema!r}"
    run = '''from pyspark.sql import types as T

# Relative to the default lakehouse; binaryFile gives each file's bytes, decoded by the parser as codepage 437.
listed = spark.read.format("binaryFile").option("recursiveFileLookup", "true").load(files_folder)
results, refused = [], []
for row in listed.where(f"length > {MAX_BYTES}").select("path").collect():      # before a file's bytes are collected
    refused.append((row["path"].rsplit("/", 1)[-1], f"the file is larger than {MAX_BYTES} bytes"))
found = listed.where(f"length <= {MAX_BYTES}").select("path", "content").collect()
for row in sorted(found, key=lambda r: r["path"]):
    name = row["path"].rsplit("/", 1)[-1]
    try:
        results.append(parse(bytes(row["content"]), name))
    except Refused as e:
        refused.append((name, str(e)))
merged = merge(results)
tables = merged["tables"]

def spark_type(col):
    if col in INTEGER_COLUMNS:
        return T.IntegerType()
    if col in DECIMAL_COLUMNS:
        return T.DecimalType(38, 6)
    if col in BOOLEAN_COLUMNS:
        return T.BooleanType()
    if col in DATE_COLUMNS:
        return T.StringType()      # ISO dates (YYYY-MM-DD); cast with to_date where a date type is wanted
    return T.StringType()

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {target_schema}")
for table, cols in TABLES.items():
    schema = T.StructType([T.StructField(c, spark_type(c), True) for c in cols])
    rows = [tuple(r.get(c) for c in cols) for r in tables[table]]
    spark.createDataFrame(rows, schema).write.mode("overwrite").format("delta").saveAsTable(f"{target_schema}.{table.lower()}")

for r in results:
    for u in r["unknown"]:
        print(f"{r['file']} line {u['line']}: unknown record {u['label']}, skipped")
    for p in r["problems"]:
        print(f"{r['file']} line {p['line']}: {p['what']}, skipped")
    for n in r["notes"]:
        print(f"{r['file']} line {n['line']}: {n['what']}")
for name, why in refused:
    print(f"refused {name}: {why}")
c = checks(tables)
print(f"files read: {len(results)}, refused: {len(refused)}, two files of one company: {len(merged['merged'])}")
print(f"vouchers: {c['vouchers']['checked']} checked, {c['vouchers']['balanced']} balance to zero")
print(f"accounts: {c['balances']['checked']} checked, {c['balances']['agree']} where opening + transactions = closing")
print(f"account numbers named differently in two companies: {len(c['account_names']['named_differently'])}")
print(f"tables with a repeated key: {sorted(c['keys']['repeated'])}")
'''
    md = ("SIE type 4 files to tables (draft by Krusgraph, round SIE1). Reads the SIE files in the default lakehouse's "
          "Files and writes twelve Delta tables. Not run by Krusgraph: read it, change it, run it. It overwrites the "
          "tables in target_schema on every run. The files are decoded as codepage 437 (PC8), as SIE 4B asks. A "
          "record the parser does not know, or one that does not follow the format, is skipped and printed with its "
          "line number. The checks at the end are counts, not a reconciliation against any other system. For a sole "
          "trader (#FTYP E) the organisation number is the owner's personal identity number; object names under "
          "dimension 7 (employee), the TEXT columns and the SIGN columns can name people: restrict who reads them.")
    cells = [("markdown", md), ("parameters", params), ("code", parser), ("code", run)]
    source = _nb.fabric_source(cells, _nb.notebook_metadata())
    return {"kind": "draft", "creates": [], "runs": False, "files_folder": files_folder, "target_schema": target_schema,
            "writes": [f"{target_schema}.{t.lower()}" for t in sie_parse.TABLES], "source": source,
            "note": "A draft for the customer's own Fabric. Krusgraph creates no notebook and runs nothing here."}


def notebook_summary(files_folder: str = "Files/sie", target_schema: str = "silver") -> dict:
    """What the ingest plan says of the notebook draft: what it reads and writes, and the source's digest. The source
    itself (notebook_draft) is too long for the plan's answer and no tool hands it over in this version."""
    import hashlib
    d = notebook_draft(files_folder, target_schema)
    return {"kind": "draft", "creates": [], "runs": False, "files_folder": files_folder, "target_schema": target_schema,
            "writes": d["writes"], "source_sha256": hashlib.sha256(d["source"].encode("utf-8")).hexdigest(),
            "source_lines": d["source"].count("\n"),
            "note": ("A PySpark notebook draft that reads the SIE files into the tables above and prints the checks as "
                     "counts. Its source is sie4.notebook_draft() in the Krusgraph package; no tool hands it over in "
                     "this version. Krusgraph creates no notebook and runs nothing.")}


# ------------------------------------------------------------------ the demo ----------------------------------------
# Two synthetic companies: invented names (Alpha AB, Beta AB) and invented organisation numbers that start with 0 and
# end with a correct Luhn check digit (012000-0005, 012000-0013). No real company, account or person.
ALPHA_ORGNR = "012000-0005"
BETA_ORGNR = "012000-0013"


def _alpha() -> bytes:
    lines = [
        "#FLAGGA 0", "#FORMAT PC8", "#SIETYP 4", '#PROGRAM "Krusgraph demo" 1', "#GEN 20270115",
        '#FNAMN "Alpha AB"', f"#ORGNR {ALPHA_ORGNR}", "#FTYP AB",
        '#ADRESS "Kontakt" "Box 1" "100 00 Exempelstad" "000-000 00"',
        "#RAR 0 20260101 20261231", "#RAR -1 20250101 20251231", "#KPTYP EUBAS97", "#VALUTA SEK",
        '#KONTO 1510 "Kundfordringar"', '#KONTO 1930 "Företagskonto"', "#KTYP 1930 T", "#SRU 1930 7281",
        '#KONTO 2440 "Leverantörsskulder"', '#KONTO 3010 "Försäljning"', '#KONTO 5010 "Lokalhyra"',
        "#KONTO 6250 Porto",
        '#DIM 1 "Kostnadsställe"', '#OBJEKT 1 "10" "Säljkontor \\"Syd\\""', '#OBJEKT 6 "P1" "Projekt ett"',
        "#IB 0 1510 2000.00", "#IB 0 1930 10000.00",
        "#UB 0 1510 3000.00", "#UB 0 1930 14380.00", "#UB 0 2440 -3000.00",
        "#RES 0 3010 -5450.00", "#RES 0 5010 3000.00", "#RES 0 6250 120.00",
        "#PSALDO 0 202601 3010 {} -5000.00", '#PSALDO 0 202601 3010 {1 "10"} -5000.00',
        '#OUB 0 1510 {1 "10"} 1000.00',
        '#XKONTO 9999 "a record type SIE 4B does not name"',
        '#VER A 1 20260110 "Försäljning januari"', "{",
        "#TRANS 1510 {} 5000.00", '#TRANS 3010 {1 "10"} -5000.00 20260110 "Faktura 1"', "}",
        '#VER A 2 20260120 "Inbetalning"', "{", "#TRANS 1930 {} 4000.00", "#TRANS 1510 {} -4000.00", "}",
        '#VER B 1 20260131 "Hyra januari"', "{", '#TRANS 5010 {1 "10" 6 "P1"} 3000.00', "#TRANS 2440 {} -3000.00", "}",
        '#VER B 2 20260215 "Porto, rättad"', "{",
        "#TRANS 6250 {} 100.00", "#TRANS 1930 {} -100.00",
        "#BTRANS 6250 {} 20.00", "#RTRANS 6250 {} 20.00", "#TRANS 6250 {} 20.00",
        "#RTRANS 1930 {} -20.00", "#TRANS 1930 {} -20.00", "}",
        '#VER A 3 20260301 "Kontantförsäljning"', "{", "#TRANS 1930 {} 500.00", "#TRANS 3010 {} -450.00", "}",
    ]
    return ("\r\n".join(lines) + "\r\n").encode(sie_parse.ENCODING)


def _beta() -> bytes:
    lines = [
        "#FLAGGA 0", "#FORMAT PC8", "#SIETYP 4", '#FNAMN "Beta AB"', f"#ORGNR {BETA_ORGNR}",
        "#RAR 0 20260101 20261231",
        '#KONTO 1930 "Bankkonto"', '#KONTO 2081 "Aktiekapital"', '#KONTO 3010 "Försäljning"', "#KONTO 6250 Porto",
        "#IB 0 1930 50000.00", "#IB 0 2081 -50000.00",
        "#UB 0 1930 51100.00", "#UB 0 2081 -50000.00",
        "#RES 0 3010 -2000.00", "#RES 0 6250 1000.00",
        '#VER A 1 20260105 "Porto"', "{", "#TRANS 6250 {} 1000.00", "#TRANS 1930 {} -1000.00", "}",
        '#VER A 2 20260110 "Kontantförsäljning"', "{", "#TRANS 1930 {} 2000.00", "#TRANS 3010 {} -2000.00", "}",
    ]
    return ("\n".join(lines) + "\n").encode(sie_parse.ENCODING)


def demo_files() -> dict[str, bytes]:
    return {"alpha_2026.se": _alpha(), "beta_2026.se": _beta()}


TRAPS = {
    "L1": "an unbalanced voucher: Alpha AB A 3 (500.00 against -450.00)",
    "L2": "a closing balance that does not match: Beta AB 1930 opens at 50000.00, moves +1000.00, and closes at "
          "51100.00 in the file",
    "L3": "one account number, two names: 1930 is Företagskonto in Alpha AB and Bankkonto in Beta AB",
    "L4": "an unknown record type: #XKONTO in Alpha AB's file",
}


def demo() -> dict:
    """The two synthetic files read, the traps they plant and what the rules find."""
    r = read(demo_files())
    found = findings(r)
    c = sie_parse.checks(r["tables"])
    counts = {t: len(rows) for t, rows in r["tables"].items()}
    plain = json.loads(json.dumps({"findings": found, "checks": c, "tables": r["tables"], "files": r["files"]},
                                  default=_plain))
    return {"sie_parse_version": VERSION, "kind": "demo", "synthetic": True, "files": plain["files"],
            "refused": r["refused"], "counts": counts, "planted": TRAPS, "findings": plain["findings"],
            "checks": plain["checks"], "tables": plain["tables"],
            "not_built": "The organisation number is not used to match another system's customers (docs/SIE4.md, "
                         "Next steps)."}
