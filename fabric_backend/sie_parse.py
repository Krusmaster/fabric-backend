"""2026-12-27, round SIE1: SIE type 4 files read into tables (docs/SIE4.md). Standard library only.

This file is the parser itself and a code cell of sie4.notebook_draft(): the notebook carries this text as it is, so the
code a customer runs in their own Fabric is the code the tests run. It imports nothing from Krusgraph.

    parse(data, file_name)   -> {"tables", "unknown", "problems", "notes", "not_read", "records", "checksum"}
    merge(results)           -> the tables of several files, one company row per COMPANY_ID, with what the merge found
    checks(tables)           -> counts: vouchers that balance, accounts whose opening balance plus transactions is the
                                closing balance, keys that repeat, account numbers named differently in two companies
    tokens(line)             -> the fields of one line: strings, and a list for an object list in braces

The format is read in SIE file format version 4B (SIE-gruppen, 30 September 2008, English edition); docs/SIE4.md names
each record with its section. Version 4C (2025-08-06) was not read.

- Characters (4B 5.8, #FORMAT): the file is IBM PC 8-bit extended ASCII, codepage 437, and is decoded as that. A file
  whose bytes also read as UTF-8 is still decoded as codepage 437 and the parse says so in `notes`.
- Lines (5.5, 5.6): a record ends at a line feed; a carriage return before it is allowed; empty lines are skipped.
- Fields (5.7): separated by one or more spaces or tabs; a field in quotation marks may hold spaces; a quotation mark
  inside a field is written with a backslash before it. A backslash before anything else is an ordinary character.
- Braces (5.4, 8.21): sub-entries of a #VER stand between a `{` and a `}` each on a line of its own; an object list
  `{dimension object ...}` is a field in braces on the record's own line.
- Amounts (5.9): a point before at most two decimals, a minus sign before, no plus sign. Dates (5.10): YYYYMMDD.
- Unknown labels (7.1): a reader is to let them be. Here every record whose label the parser does not know is listed in
  `unknown` with its line number and skipped; a known record whose fields do not follow the format is listed in
  `problems` with its line number and skipped. Nothing is guessed and the parse never stops on a bad line.
- Fields after the last one a record defines (7.3) are allowed and left alone.

The tables (keys in brackets; sie_data/packs/sie4 gives the pack):
    SIE_COMPANY            [COMPANY_ID]                                         #FNAMN, #ORGNR and the file's identity
    SIE_YEAR               [COMPANY_ID, YEAR_NO]                                #RAR
    SIE_ACCOUNT            [COMPANY_ID, ACCOUNT_NO]                             #KONTO, #KTYP, #ENHET
    SIE_ACCOUNT_SRU        [COMPANY_ID, ACCOUNT_NO, SRU_CODE]                   #SRU
    SIE_DIMENSION          [COMPANY_ID, DIM_NO]                                 #DIM, #UNDERDIM, reserved numbers used
    SIE_OBJECT             [COMPANY_ID, DIM_NO, OBJECT_NO]                      #OBJEKT
    SIE_BALANCE            [COMPANY_ID, KIND, YEAR_NO, ACCOUNT_NO]              #IB, #UB, #RES
    SIE_PERIOD_BALANCE     [COMPANY_ID, YEAR_NO, PERIOD, ACCOUNT_NO]            #PSALDO for the account as a whole
    SIE_OBJECT_BALANCE     [COMPANY_ID, KIND, YEAR_NO, PERIOD, ACCOUNT_NO, DIM_NO, OBJECT_NO]  #OIB, #OUB, #PSALDO
    SIE_VOUCHER            [COMPANY_ID, YEAR_NO, SERIES, VOUCHER_NO]            #VER
    SIE_TRANSACTION        [COMPANY_ID, YEAR_NO, SERIES, VOUCHER_NO, ROW_NO]    #TRANS, #RTRANS, #BTRANS
    SIE_TRANSACTION_OBJECT [COMPANY_ID, YEAR_NO, SERIES, VOUCHER_NO, ROW_NO, DIM_NO]  a transaction's object list

COMPANY_ID is the organisation number as #ORGNR writes it, with `/` and the acquisition number when #ORGNR has one
(4B: it tells apart companies of one person with one number). A file without #ORGNR is keyed `FILE:<file name>` and
the parse says so. YEAR_NO is #RAR's year number (0 the current year, -1 the one before), relative to the file. A
voucher's YEAR_NO is the #RAR year whose dates hold the voucher date; when none does, it is None and the parse says so.
"""
from __future__ import annotations

import datetime as _dt
import re
import zlib
from decimal import Decimal

VERSION = "SIE1-1 (27 December 2026)"
MAX_BYTES = 200_000_000
MAX_LINES = 5_000_000
MAX_LISTED = 10_000              # unknown records, lines off the format and notes listed per file; the rest are counted
MAX_YEARS = 100                  # #RAR lines in one file
ENCODING = "cp437"

TABLES = {
    "SIE_COMPANY": ["COMPANY_ID", "ORGNR", "ORGNR_ACQ_NO", "ORGNR_ACT_NO", "NAME", "COMPANY_TYPE", "FNR", "SNI_CODE",
                    "CURRENCY", "CURRENCY_STATED", "CHART_TYPE", "SIE_TYPE", "FORMAT", "PROGRAM", "PROGRAM_VERSION",
                    "GENERATED_ON", "FLAG", "FILE_NAME"],
    "SIE_YEAR": ["COMPANY_ID", "YEAR_NO", "START_DATE", "END_DATE"],
    "SIE_ACCOUNT": ["COMPANY_ID", "ACCOUNT_NO", "NAME", "ACCOUNT_TYPE", "UNIT"],
    "SIE_ACCOUNT_SRU": ["COMPANY_ID", "ACCOUNT_NO", "SRU_CODE"],
    "SIE_DIMENSION": ["COMPANY_ID", "DIM_NO", "NAME", "PARENT_DIM_NO", "DECLARED"],
    "SIE_OBJECT": ["COMPANY_ID", "DIM_NO", "OBJECT_NO", "NAME"],
    "SIE_BALANCE": ["COMPANY_ID", "KIND", "YEAR_NO", "ACCOUNT_NO", "AMOUNT", "QUANTITY", "CURRENCY", "LINE"],
    "SIE_PERIOD_BALANCE": ["COMPANY_ID", "YEAR_NO", "PERIOD", "ACCOUNT_NO", "AMOUNT", "QUANTITY", "CURRENCY", "LINE"],
    "SIE_OBJECT_BALANCE": ["COMPANY_ID", "KIND", "YEAR_NO", "PERIOD", "ACCOUNT_NO", "DIM_NO", "OBJECT_NO", "AMOUNT",
                           "QUANTITY", "CURRENCY", "LINE"],
    "SIE_VOUCHER": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "VOUCHER_DATE", "TEXT", "REG_DATE", "SIGN", "ROWS",
                    "LINE"],
    "SIE_TRANSACTION": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "ROW_NO", "KIND", "COUNTS", "ACCOUNT_NO",
                        "AMOUNT", "CURRENCY", "TRANS_DATE", "DATE_STATED", "TEXT", "QUANTITY", "SIGN", "LINE"],
    "SIE_TRANSACTION_OBJECT": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "ROW_NO", "DIM_NO", "OBJECT_NO"],
}
KEYS = {
    "SIE_COMPANY": ["COMPANY_ID"],
    "SIE_YEAR": ["COMPANY_ID", "YEAR_NO"],
    "SIE_ACCOUNT": ["COMPANY_ID", "ACCOUNT_NO"],
    "SIE_ACCOUNT_SRU": ["COMPANY_ID", "ACCOUNT_NO", "SRU_CODE"],
    "SIE_DIMENSION": ["COMPANY_ID", "DIM_NO"],
    "SIE_OBJECT": ["COMPANY_ID", "DIM_NO", "OBJECT_NO"],
    "SIE_BALANCE": ["COMPANY_ID", "KIND", "YEAR_NO", "ACCOUNT_NO"],
    "SIE_PERIOD_BALANCE": ["COMPANY_ID", "YEAR_NO", "PERIOD", "ACCOUNT_NO"],
    "SIE_OBJECT_BALANCE": ["COMPANY_ID", "KIND", "YEAR_NO", "PERIOD", "ACCOUNT_NO", "DIM_NO", "OBJECT_NO"],
    "SIE_VOUCHER": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO"],
    "SIE_TRANSACTION": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "ROW_NO"],
    "SIE_TRANSACTION_OBJECT": ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "ROW_NO", "DIM_NO"],
}
INTEGER_COLUMNS = frozenset({"YEAR_NO", "DIM_NO", "PARENT_DIM_NO", "ROW_NO", "ROWS", "LINE", "SIE_TYPE"})
DECIMAL_COLUMNS = frozenset({"AMOUNT", "QUANTITY"})
BOOLEAN_COLUMNS = frozenset({"COUNTS", "DATE_STATED", "DECLARED", "CURRENCY_STATED"})
DATE_COLUMNS = frozenset({"START_DATE", "END_DATE", "VOUCHER_DATE", "REG_DATE", "TRANS_DATE", "GENERATED_ON"})

# 4B 8.17: the reserved dimension numbers. A file need not declare them (8.4); the names are 4B's.
RESERVED_DIMENSIONS = {1: "Cost centre / result unit", 2: "Cost bearer", 6: "Project", 7: "Employee", 8: "Customer",
                       9: "Supplier", 10: "Invoice"}
RESERVED_PARENT = {2: 1}                      # 4B 8.17: dimension 2 is a sub-dimension of 1
ACCOUNT_TYPES = {"T": "asset", "S": "debt", "K": "cost", "I": "income"}          # 4B #KTYP
TRANSACTION_LABELS = ("#TRANS", "#RTRANS", "#BTRANS")
# Records 4B defines that this version recognises but does not put in a table; each is counted in `not_read`.
NOT_READ = {"#ADRESS": "contact and address (a contact person's name is personal data)", "#PROSA": "free comment",
            "#TAXAR": "taxation year of the SRU codes", "#OMFATTN": "the date the period balances run to",
            "#PBUDGET": "period budget (not a balance)"}
KNOWN = frozenset({"#FLAGGA", "#FORMAT", "#SIETYP", "#PROGRAM", "#GEN", "#FTYP", "#FNR", "#ORGNR", "#BKOD", "#FNAMN",
                   "#RAR", "#KPTYP", "#VALUTA", "#KONTO", "#KTYP", "#ENHET", "#SRU", "#DIM", "#UNDERDIM", "#OBJEKT",
                   "#IB", "#UB", "#RES", "#OIB", "#OUB", "#PSALDO", "#VER", "#KSUMMA", *TRANSACTION_LABELS, *NOT_READ})

# ASCII digits, and as many as the columns hold: DECIMAL(38, 6) for an amount or a quantity, a 32-bit integer for a number.
_AMOUNT = re.compile(r"-?[0-9]{1,30}(\.[0-9]{1,2})?")
_QUANTITY = re.compile(r"-?[0-9]{1,30}(\.[0-9]{1,30})?")
_INT = re.compile(r"-?[0-9]{1,9}")
_DIGITS = re.compile(r"[0-9]+")
_ORGNR_FORM = re.compile(r"[0-9]{6}-[0-9]{4}")
_UTF8_BOM = b"\xef\xbb\xbf"


class Refused(ValueError):
    """The whole file cannot be read (too large, or empty)."""


class _Bad(ValueError):
    """One line does not follow the format; the parse lists it and goes on."""


class _Listed(list):
    """A list that keeps the first MAX_LISTED entries and counts the rest; all() ends with one entry that says how many."""

    def __init__(self, more):
        super().__init__()
        self._more, self._left = more, 0

    def append(self, entry) -> None:
        if len(self) < MAX_LISTED:
            super().append(entry)
        else:
            self._left += 1

    def all(self) -> list:
        return list(self) + ([self._more(self._left)] if self._left else [])


# ------------------------------------------------------------------ fields ------------------------------------------
def tokens(line: str) -> list:
    """The fields of a line (4B 5.7): strings, with an object list in braces as a list of strings. Raises _Bad on a
    quotation mark that is not closed or on braces that do not pair."""
    out: list = []
    group: list | None = None
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c in " \t":
            i += 1
            continue
        if c == "{":
            if group is not None:
                raise _Bad("a brace inside an object list")
            group = []
            i += 1
            continue
        if c == "}":
            if group is None:
                raise _Bad("a closing brace with no opening brace")
            out.append(group)
            group = None
            i += 1
            continue
        buf = []
        if c == '"':
            i += 1
            closed = False
            while i < n:
                ch = line[i]
                if ch == "\\" and i + 1 < n and line[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                if ch == '"':
                    closed = True
                    i += 1
                    break
                buf.append(ch)
                i += 1
            if not closed:
                raise _Bad("a quotation mark that is not closed")
        else:
            while i < n and line[i] not in ' \t{}"':
                if line[i] == "\\" and i + 1 < n and line[i + 1] == '"':
                    buf.append('"')
                    i += 2
                    continue
                buf.append(line[i])
                i += 1
        (out if group is None else group).append("".join(buf))
    if group is not None:
        raise _Bad("an object list whose closing brace is missing")
    return out


def _flat(toks: list) -> list[str]:
    out = []
    for t in toks:
        out += t if isinstance(t, list) else [t]
    return out


def _text(toks: list, i: int) -> str | None:
    if i >= len(toks):
        return None
    t = toks[i]
    if isinstance(t, list):
        raise _Bad(f"field {i} is an object list where text belongs")
    return t


def _q(v: str) -> str:
    """A value of the file as a message quotes it: its first 40 characters."""
    return repr(v) if len(v) <= 40 else repr(v[:40]) + "..."


def _need(toks: list, i: int, what: str) -> str:
    t = _text(toks, i)
    if t is None or t == "":
        raise _Bad(f"{what} is missing")
    return t


def _int(v: str, what: str) -> int:
    if not _INT.fullmatch(v):
        raise _Bad(f"{what} {_q(v)} is not a whole number of at most nine digits")
    return int(v)


def _amount(v: str, what: str = "the amount") -> Decimal:
    if not _AMOUNT.fullmatch(v):
        raise _Bad(f"{what} {_q(v)} is not an amount as 4B 5.9 writes one (a point, at most two decimals, no plus sign, at most 30 "
                   "digits before the point)")
    return Decimal(v)


def _quantity(toks: list, i: int) -> Decimal | None:
    v = _text(toks, i)
    if v is None or v == "":
        return None
    if not _QUANTITY.fullmatch(v):
        raise _Bad(f"the quantity {_q(v)} is not a number")
    return Decimal(v)


def _date(v: str | None, what: str, optional: bool = False) -> str | None:
    if v is None or v == "":
        if optional:
            return None
        raise _Bad(f"{what} is missing")
    if not (len(v) == 8 and v.isascii() and v.isdigit()):
        raise _Bad(f"{what} {_q(v)} is not a date YYYYMMDD")
    try:
        return _dt.date(int(v[:4]), int(v[4:6]), int(v[6:])).isoformat()
    except ValueError:
        raise _Bad(f"{what} {_q(v)} is not a date in the calendar") from None


def _account(v: str) -> str:
    if not _DIGITS.fullmatch(v):
        raise _Bad(f"the account number {_q(v)} is not numeric (4B #KONTO)")
    return v


def _objects(t, what: str) -> list[tuple[int, str]]:
    if not isinstance(t, list):
        raise _Bad(f"{what} is not an object list in braces")
    if len(t) % 2:
        raise _Bad(f"{what} does not hold pairs of a dimension number and an object number")
    pairs = [(_int(t[k], "the dimension number"), t[k + 1]) for k in range(0, len(t), 2)]
    if len({d for d, _ in pairs}) != len(pairs):
        raise _Bad(f"{what} names one dimension twice")
    return pairs


# ------------------------------------------------------------------ one file ----------------------------------------
def _decode(data: bytes, notes: list) -> str:
    if data.startswith(_UTF8_BOM):
        notes.append({"line": 1, "what": "the file starts with a UTF-8 byte order mark: 4B asks for codepage 437; the "
                                          "mark is skipped and the rest is read as codepage 437"})
        data = data[len(_UTF8_BOM):]
    if any(b >= 0x80 for b in data):
        try:
            data.decode("utf-8")
            notes.append({"line": None, "what": "the bytes also read as UTF-8, so the file may not be codepage 437 "
                                                "as 4B 5.8 asks; it is read as codepage 437 (look at the names with "
                                                "letters like å, ä, ö)"})
        except UnicodeDecodeError:
            pass
    return data.decode(ENCODING)


def parse(data: bytes, file_name: str = "") -> dict:
    """The tables of one SIE file, what was not recognised and what did not follow the format (each with its line)."""
    if len(data) > MAX_BYTES:
        raise Refused(f"the file is larger than {MAX_BYTES} bytes")
    if data.count(b"\n") > MAX_LINES:
        raise Refused(f"the file has more than {MAX_LINES} lines")
    notes: list[dict] = _Listed(lambda n: {"line": None, "what": f"{n} more notes, counted and not listed"})
    text = _decode(data, notes)
    t = {name: [] for name in TABLES}
    company: dict = {c: None for c in TABLES["SIE_COMPANY"]}
    company.update({"FILE_NAME": file_name, "CURRENCY": "SEK", "CURRENCY_STATED": False})
    unknown: list[dict] = _Listed(lambda n: {"line": None, "label": "(more)", "inside_voucher": False,
                                             "text": f"{n} more unknown records, counted and not listed"})
    problems: list[dict] = _Listed(lambda n: {"line": None, "record": None, "text": "",
                                              "what": f"{n} more lines that do not follow the format, counted and not listed"})
    not_read: dict[str, int] = {}
    records: dict[str, int] = {}
    accounts: dict[str, dict] = {}
    dims: dict[int, dict] = {}
    used_dims: dict[int, int] = {}           # dimension number -> first line that used it
    ksum = {"started": False, "ended": False, "file_value": None, "crc": 0}
    voucher: dict | None = None              # the #VER being read
    state = "out"                            # out | wait_open (a #VER, its { not yet seen) | in (between { and })
    first = True

    def bad(lineno, label, why, raw):
        problems.append({"line": lineno, "record": label, "what": why, "text": raw[:200]})

    def close_voucher():
        nonlocal voucher
        if voucher is not None:
            v, rows = voucher["row"], voucher["rows"]
            v["ROWS"] = len(rows)
            if not rows:
                notes.append({"line": v["LINE"], "what": "a voucher with no transaction rows"})
            _pair_rtrans(rows, problems)
            t["SIE_VOUCHER"].append(v)
            t["SIE_TRANSACTION"] += rows
            t["SIE_TRANSACTION_OBJECT"] += voucher["objects"]
        voucher = None

    lines = text.split("\n")
    for lineno, raw in enumerate(lines, 1):
        line = raw[:-1] if raw.endswith("\r") else raw
        s = line.strip(" \t")
        if not s:
            continue
        if any((ord(ch) < 32 and ch != "\t") or ord(ch) == 127 for ch in line):
            notes.append({"line": lineno, "what": "a control character in the line (4B 5.7 allows none)"})
        if s == "{":
            if state == "wait_open":
                state = "in"
            else:
                bad(lineno, None, "a { on its own line that does not follow a #VER", line)
            continue
        if s == "}":
            if state == "in":
                close_voucher()
                state = "out"
            else:
                bad(lineno, None, "a } on its own line with no voucher open", line)
            continue
        try:
            toks = tokens(s)
        except _Bad as e:
            bad(lineno, s.split()[0][:80] if s.split() else None, str(e), line)
            if state == "wait_open":
                close_voucher()
                state = "out"
            continue
        label = toks[0] if toks and isinstance(toks[0], str) else ""
        if not label.startswith("#"):
            bad(lineno, None, "not a record: a record starts with a label such as #KONTO (4B 5.3)", line)
            continue
        if state == "wait_open":
            bad(lineno, "#VER", "the #VER before this line has no { line after it (4B 5.4); it is kept with no rows",
                lines[voucher["row"]["LINE"] - 1] if voucher else line)
            close_voucher()
            state = "out"
        if ksum["started"] and not ksum["ended"] and label != "#KSUMMA":
            ksum["crc"] = zlib.crc32("".join(_flat(toks)).encode(ENCODING, "replace"), ksum["crc"])
        counted = label if label in KNOWN or label in records or len(records) < MAX_LISTED else "(other)"
        records[counted] = records.get(counted, 0) + 1
        if label not in KNOWN:
            unknown.append({"line": lineno, "label": label[:80], "text": line[:200],
                            "inside_voucher": state == "in"})
            continue
        if first and label != "#FLAGGA":
            notes.append({"line": lineno, "what": "the first record is not #FLAGGA (4B #FLAGGA: the first item in "
                                                  "each file)"})
        first = False
        try:
            if state == "in":
                if label not in TRANSACTION_LABELS:
                    raise _Bad(f"{label} inside a voucher: only #TRANS, #RTRANS and #BTRANS belong there")
                _transaction(label, toks, lineno, voucher, used_dims)
                continue
            if label in TRANSACTION_LABELS:
                raise _Bad(f"{label} outside a voucher: it occurs only as a #VER sub-entry")
            if label in NOT_READ:
                not_read[label] = not_read.get(label, 0) + 1
            elif label == "#VER":
                voucher = _voucher(toks, lineno)
                state = "wait_open"
            elif label == "#KSUMMA":
                if len(toks) == 1 and not ksum["started"]:
                    ksum["started"] = True
                elif ksum["started"] and not ksum["ended"]:
                    ksum["ended"] = True
                    ksum["file_value"] = _need(toks, 1, "the control total")
                else:
                    raise _Bad("a #KSUMMA out of place")
            else:
                _head(label, toks, lineno, company, t, accounts, dims, used_dims)
        except _Bad as e:
            bad(lineno, label, str(e), line)
    if state == "wait_open":
        close_voucher()
        bad(len(lines), "#VER", "the file ends after a #VER with no { line", "")
    elif state == "in":
        problems.append({"line": len(lines), "record": "#VER", "what": "the file ends inside a voucher: its } is "
                                                                        "missing; the voucher is kept as read", "text": ""})
        close_voucher()

    t["SIE_ACCOUNT"] = list(accounts.values())
    for d, first_line in sorted(used_dims.items()):
        if d in dims:
            continue
        if d in RESERVED_DIMENSIONS:
            dims[d] = {"COMPANY_ID": None, "DIM_NO": d, "NAME": RESERVED_DIMENSIONS[d],
                       "PARENT_DIM_NO": RESERVED_PARENT.get(d), "DECLARED": False}
        else:
            notes.append({"line": first_line, "what": f"dimension {d} is used but not declared, and is not one of "
                                                      "the reserved numbers (4B 8.4, 8.17)"})
    t["SIE_DIMENSION"] = [dims[d] for d in sorted(dims)]

    # the company key and the years
    if company["ORGNR"]:
        company["COMPANY_ID"] = company["ORGNR"] + (f"/{company['ORGNR_ACQ_NO']}" if company["ORGNR_ACQ_NO"] else "")
        if not _ORGNR_FORM.fullmatch(company["ORGNR"]):
            notes.append({"line": None, "what": f"#ORGNR is not six digits, a hyphen and four "
                                                "digits (4B #ORGNR: a hyphen after the sixth digit)"})
    else:
        company["COMPANY_ID"] = f"FILE:{file_name}"
        notes.append({"line": None, "what": "no #ORGNR: the company is keyed by its file name and cannot be matched "
                                            "to another system by organisation number"})
    years = sorted(((y["YEAR_NO"], y["START_DATE"], y["END_DATE"]) for y in t["SIE_YEAR"]), key=lambda y: -y[0])
    for name, rows in t.items():
        if name == "SIE_COMPANY":
            continue
        for r in rows:
            r["COMPANY_ID"] = company["COMPANY_ID"]
            if "CURRENCY" in TABLES[name]:
                r["CURRENCY"] = company["CURRENCY"]
    for v in t["SIE_VOUCHER"]:
        v["YEAR_NO"] = _year_of(v["VOUCHER_DATE"], years)
        if v["YEAR_NO"] is None:
            notes.append({"line": v["LINE"], "what": f"the voucher date {v['VOUCHER_DATE']} is in no #RAR year: the "
                                                     "voucher's YEAR_NO is empty"})
    vy = {v["LINE"]: v["YEAR_NO"] for v in t["SIE_VOUCHER"]}
    for name in ("SIE_TRANSACTION", "SIE_TRANSACTION_OBJECT"):
        for r in t[name]:
            r["YEAR_NO"] = vy.get(r.pop("_VER_LINE"))
    t["SIE_COMPANY"] = [company]

    checksum = None
    if ksum["started"]:
        if not ksum["ended"]:
            checksum = {"result": "truncated", "what": "the file opens a control total (#KSUMMA) and has no closing "
                                                        "#KSUMMA: 4B 10.6 says the file is defective (truncated)"}
        else:
            computed = ksum["crc"] & 0xFFFFFFFF
            checksum = {"result": "agrees" if str(computed) == ksum["file_value"] else "differs",
                        "computed": str(computed), "file": ksum["file_value"],
                        "what": "CRC-32 over labels and fields as 4B 10.14 reads; not tried on a file with a known "
                                "control total"}
    return {"file": file_name, "sie_parse_version": VERSION, "tables": t, "unknown": unknown.all(), "problems": problems.all(),
            "notes": notes.all(), "not_read": dict(sorted(not_read.items())), "records": dict(sorted(records.items())),
            "checksum": checksum}


def _year_of(day: str | None, years: list) -> int | None:
    """The year whose dates hold `day`; `years` with the highest year number first."""
    for no, start, end in years:
        if day and start and end and start <= day <= end:
            return no
    return None


def _head(label, toks, lineno, company, t, accounts, dims, used_dims) -> None:
    """The records outside a voucher (identification, chart of accounts, balances)."""
    if label == "#FLAGGA":
        v = _need(toks, 1, "the flag")
        if v not in ("0", "1"):
            raise _Bad(f"the flag {_q(v)} is neither 0 nor 1")
        company["FLAG"] = v
    elif label == "#FORMAT":
        company["FORMAT"] = _need(toks, 1, "the character set")
        if company["FORMAT"] != "PC8":
            raise _Bad(f"#FORMAT {_q(company['FORMAT'])}: 4B permits only PC8 (codepage 437); the file is read as "
                       "codepage 437")
    elif label == "#SIETYP":
        company["SIE_TYPE"] = _int(_need(toks, 1, "the file type"), "the file type")
    elif label == "#PROGRAM":
        company["PROGRAM"] = _need(toks, 1, "the program name")
        company["PROGRAM_VERSION"] = _text(toks, 2)
    elif label == "#GEN":
        company["GENERATED_ON"] = _date(_text(toks, 1), "the date #GEN")
    elif label == "#FTYP":
        company["COMPANY_TYPE"] = _need(toks, 1, "the company type")
    elif label == "#FNR":
        company["FNR"] = _need(toks, 1, "the company id")
    elif label == "#ORGNR":
        company["ORGNR"] = _need(toks, 1, "the organisation number")
        company["ORGNR_ACQ_NO"] = _text(toks, 2) or None
        company["ORGNR_ACT_NO"] = _text(toks, 3) or None
    elif label == "#BKOD":
        company["SNI_CODE"] = _need(toks, 1, "the SNI code")
    elif label == "#FNAMN":
        company["NAME"] = _need(toks, 1, "the company name")
    elif label == "#KPTYP":
        company["CHART_TYPE"] = _need(toks, 1, "the chart of accounts type")
    elif label == "#VALUTA":
        company["CURRENCY"] = _need(toks, 1, "the currency code")
        company["CURRENCY_STATED"] = True
    elif label == "#RAR":
        if len(t["SIE_YEAR"]) >= MAX_YEARS:
            raise _Bad(f"more than {MAX_YEARS} #RAR lines in one file")
        no = _int(_need(toks, 1, "the year number"), "the year number")
        start, end = _date(_text(toks, 2), "the start date"), _date(_text(toks, 3), "the end date")
        if end < start:
            raise _Bad("the financial year ends before it starts")
        t["SIE_YEAR"].append({"COMPANY_ID": None, "YEAR_NO": no, "START_DATE": start, "END_DATE": end})
    elif label == "#KONTO":
        acc = _account(_need(toks, 1, "the account number"))
        name = _text(toks, 2)
        if acc in accounts:
            raise _Bad(f"account {acc} is declared twice")
        accounts[acc] = {"COMPANY_ID": None, "ACCOUNT_NO": acc, "NAME": name, "ACCOUNT_TYPE": None, "UNIT": None}
    elif label in ("#KTYP", "#ENHET"):
        acc = _account(_need(toks, 1, "the account number"))
        if acc not in accounts:
            raise _Bad(f"{label} for account {acc}, which no #KONTO before it declares")
        v = _need(toks, 2, "the account type" if label == "#KTYP" else "the unit")
        if label == "#KTYP" and v not in ACCOUNT_TYPES:
            raise _Bad(f"the account type {_q(v)} is not T, S, K or I")
        accounts[acc]["ACCOUNT_TYPE" if label == "#KTYP" else "UNIT"] = v
    elif label == "#SRU":
        acc = _account(_need(toks, 1, "the account number"))
        t["SIE_ACCOUNT_SRU"].append({"COMPANY_ID": None, "ACCOUNT_NO": acc, "SRU_CODE": _need(toks, 2, "the SRU code")})
    elif label in ("#DIM", "#UNDERDIM"):
        d = _int(_need(toks, 1, "the dimension number"), "the dimension number")
        parent = None
        if label == "#UNDERDIM":
            parent = _int(_need(toks, 3, "the superior dimension"), "the superior dimension")
        if d in dims:
            raise _Bad(f"dimension {d} is declared twice")
        dims[d] = {"COMPANY_ID": None, "DIM_NO": d, "NAME": _text(toks, 2), "PARENT_DIM_NO": parent, "DECLARED": True}
        if parent is not None:
            used_dims.setdefault(parent, lineno)
    elif label == "#OBJEKT":
        d = _int(_need(toks, 1, "the dimension number"), "the dimension number")
        obj = _need(toks, 2, "the object number")
        used_dims.setdefault(d, lineno)
        t["SIE_OBJECT"].append({"COMPANY_ID": None, "DIM_NO": d, "OBJECT_NO": obj, "NAME": _text(toks, 3)})
    elif label in ("#IB", "#UB", "#RES"):
        no = _int(_need(toks, 1, "the year number"), "the year number")
        acc = _account(_need(toks, 2, "the account number"))
        t["SIE_BALANCE"].append({"COMPANY_ID": None, "KIND": label[1:], "YEAR_NO": no, "ACCOUNT_NO": acc,
                                 "AMOUNT": _amount(_need(toks, 3, "the balance")), "QUANTITY": _quantity(toks, 4),
                                 "CURRENCY": None, "LINE": lineno})
    elif label in ("#OIB", "#OUB", "#PSALDO"):
        no = _int(_need(toks, 1, "the year number"), "the year number")
        k = 2
        period = ""
        if label == "#PSALDO":
            period = _need(toks, 2, "the period")
            if not (len(period) == 6 and period.isascii() and period.isdigit() and 1 <= int(period[4:]) <= 12):
                raise _Bad(f"the period {_q(period)} is not YYYYMM")
            k = 3
        acc = _account(_need(toks, k, "the account number"))
        if k + 1 >= len(toks):
            raise _Bad("the object list is missing")
        pairs = _objects(toks[k + 1], "the object specification")
        if len(pairs) > 1:
            raise _Bad("a balance names more than one object (4B: {dimension no object no})")
        amount = _amount(_need(toks, k + 2, "the balance"))
        qty = _quantity(toks, k + 3)
        if label == "#PSALDO" and not pairs:
            t["SIE_PERIOD_BALANCE"].append({"COMPANY_ID": None, "YEAR_NO": no, "PERIOD": period, "ACCOUNT_NO": acc,
                                            "AMOUNT": amount, "QUANTITY": qty, "CURRENCY": None, "LINE": lineno})
            return
        if not pairs:
            raise _Bad(f"{label} without an object: use #IB or #UB for the account as a whole")
        (d, obj), = pairs
        used_dims.setdefault(d, lineno)
        t["SIE_OBJECT_BALANCE"].append({"COMPANY_ID": None, "KIND": label[1:], "YEAR_NO": no, "PERIOD": period,
                                        "ACCOUNT_NO": acc, "DIM_NO": d, "OBJECT_NO": obj, "AMOUNT": amount,
                                        "QUANTITY": qty, "CURRENCY": None, "LINE": lineno})


def _voucher(toks, lineno) -> dict:
    series = _text(toks, 1)
    number = _text(toks, 2)
    if series is None or number is None:
        raise _Bad("the series or the voucher number is missing (either may be empty, \"\", in an import file)")
    row = {"COMPANY_ID": None, "YEAR_NO": None, "SERIES": series, "VOUCHER_NO": number,
           "VOUCHER_DATE": _date(_text(toks, 3), "the voucher date"), "TEXT": _text(toks, 4),
           "REG_DATE": _date(_text(toks, 5), "the registration date", optional=True), "SIGN": _text(toks, 6) or None,
           "ROWS": 0, "LINE": lineno}
    return {"row": row, "rows": [], "objects": []}


def _transaction(label, toks, lineno, voucher, used_dims) -> None:
    v = voucher["row"]
    acc = _account(_need(toks, 1, "the account number"))
    if len(toks) < 3:
        raise _Bad("the object list is missing (write {} for none)")
    pairs = _objects(toks[2], "the object list")
    amount = _amount(_need(toks, 3, "the amount"))
    day = _date(_text(toks, 4), "the transaction date", optional=True)
    row_no = len(voucher["rows"]) + 1
    voucher["rows"].append({
        "COMPANY_ID": None, "YEAR_NO": None, "SERIES": v["SERIES"], "VOUCHER_NO": v["VOUCHER_NO"], "ROW_NO": row_no,
        "KIND": label[1:], "COUNTS": label != "#BTRANS", "ACCOUNT_NO": acc, "AMOUNT": amount, "CURRENCY": None,
        "TRANS_DATE": day or v["VOUCHER_DATE"], "DATE_STATED": day is not None, "TEXT": _text(toks, 5) or None,
        "QUANTITY": _quantity(toks, 6), "SIGN": _text(toks, 7) or None, "LINE": lineno, "_VER_LINE": v["LINE"],
        "_OBJECTS": pairs})
    for d, obj in pairs:
        used_dims.setdefault(d, lineno)
        voucher["objects"].append({"COMPANY_ID": None, "YEAR_NO": None, "SERIES": v["SERIES"],
                                   "VOUCHER_NO": v["VOUCHER_NO"], "ROW_NO": row_no, "DIM_NO": d, "OBJECT_NO": obj,
                                   "_VER_LINE": v["LINE"]})


def _pair_rtrans(rows: list[dict], problems: list) -> None:
    """4B #RTRANS: a supplementary row is followed at once by an identical #TRANS, kept for older readers. The pair
    counts once: the #RTRANS counts and its copy does not (COUNTS false). An #RTRANS without its copy still counts and
    is listed in problems; a #BTRANS (a removed row) never counts."""
    same = ("ACCOUNT_NO", "AMOUNT", "TRANS_DATE", "TEXT", "QUANTITY", "_OBJECTS")
    for i, r in enumerate(rows):
        if r["KIND"] != "RTRANS":
            continue
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is not None and nxt["KIND"] == "TRANS" and all(nxt[k] == r[k] for k in same):
            nxt["COUNTS"] = False
        else:
            problems.append({"line": r["LINE"], "record": "#RTRANS", "what": "an #RTRANS that is not followed by an "
                             "identical #TRANS (4B #RTRANS 4); it counts, and no row is taken as its copy",
                             "text": ""})
    for r in rows:
        r.pop("_OBJECTS", None)


# ------------------------------------------------------------------ several files -----------------------------------
def merge(results: list[dict]) -> dict:
    """The tables of several parsed files. One company row per COMPANY_ID: a second file of the same company adds its
    rows, and `merged` says so, with the year numbers that mean different dates in the two files."""
    out = {name: [] for name in TABLES}
    merged: list[dict] = []
    seen: dict[str, dict] = {}
    for r in results:
        t = r["tables"]
        c = t["SIE_COMPANY"][0]
        cid = c["COMPANY_ID"]
        if cid in seen:
            prev = seen[cid]
            before = {(y["YEAR_NO"], y["START_DATE"]) for y in out["SIE_YEAR"] if y["COMPANY_ID"] == cid}
            now = {(y["YEAR_NO"], y["START_DATE"]) for y in t["SIE_YEAR"]}
            clash = sorted({n for n, s in now for m, p in before if n == m and s != p})
            merged.append({"company": cid, "files": [prev["FILE_NAME"], c["FILE_NAME"]],
                           "year_numbers_that_differ": clash,
                           "what": "two files of one company: their rows are put together; a year number that means "
                                   "different dates in the two files gives keys that repeat (load one file per "
                                   "company and year, or key the years by START_DATE)"})
            rest = {k: v for k, v in t.items() if k != "SIE_COMPANY"}
        else:
            seen[cid] = c
            rest = t
        for name, rows in rest.items():
            out[name] += rows
    return {"tables": out, "merged": merged}


# ------------------------------------------------------------------ checks (counts) ---------------------------------
def _balance_sheet(acc: str, kinds: set, ktype: str | None) -> bool | None:
    """Whether an account is a balance sheet account: by its balances (#IB/#UB vs #RES), else #KTYP, else the BAS
    first digit (1-2 balance sheet, 3-8 profit and loss; 4B #KTYP: the BAS standard when no type is given)."""
    if kinds & {"IB", "UB"}:
        return True
    if "RES" in kinds:
        return False
    if ktype:
        return ktype in ("T", "S")
    if acc[:1] in ("1", "2"):
        return True
    if acc[:1] in ("3", "4", "5", "6", "7", "8"):
        return False
    return None


def checks(tables: dict) -> dict:
    """Counts, not claims:
    vouchers   - the counting rows of each voucher sum to zero (4B #TRANS 4);
    balances   - per company, year with vouchers and account: #IB + the counting transactions = #UB for a balance
                 sheet account, and the transactions = #RES for a profit and loss account; a balance the file leaves
                 out is zero (4B 5.17);
    keys       - rows whose key repeats in a table;
    account_names - one account number with different names in two companies (an account is a company's own: the
                 key is the company and the number, and accounts are never linked across companies)."""
    tx = [r for r in tables.get("SIE_TRANSACTION", []) if r["COUNTS"]]
    sums: dict[tuple, Decimal] = {}
    for r in tx:
        k = (r["COMPANY_ID"], r["YEAR_NO"], r["SERIES"], r["VOUCHER_NO"])
        sums[k] = sums.get(k, Decimal(0)) + r["AMOUNT"]
    vouchers = [(v["COMPANY_ID"], v["YEAR_NO"], v["SERIES"], v["VOUCHER_NO"]) for v in tables.get("SIE_VOUCHER", [])]
    unbalanced = [{"company": k[0], "year_no": k[1], "series": k[2], "voucher_no": k[3], "sum": str(sums.get(k, 0))}
                  for k in vouchers if sums.get(k, Decimal(0)) != 0]

    move: dict[tuple, Decimal] = {}
    for r in tx:
        if r["YEAR_NO"] is not None:
            k = (r["COMPANY_ID"], r["YEAR_NO"], r["ACCOUNT_NO"])
            move[k] = move.get(k, Decimal(0)) + r["AMOUNT"]
    bal: dict[tuple, dict] = {}
    for b in tables.get("SIE_BALANCE", []):
        bal.setdefault((b["COMPANY_ID"], b["YEAR_NO"], b["ACCOUNT_NO"]), {})[b["KIND"]] = b["AMOUNT"]
    kinds_of: dict[tuple, set] = {}
    for (c, _, a), v in bal.items():
        kinds_of.setdefault((c, a), set()).update(v)
    ktype = {(a["COMPANY_ID"], a["ACCOUNT_NO"]): a["ACCOUNT_TYPE"] for a in tables.get("SIE_ACCOUNT", [])}
    years_with = {(r["COMPANY_ID"], r["YEAR_NO"]) for r in tables.get("SIE_VOUCHER", []) if r["YEAR_NO"] is not None}
    accounts_of: dict[tuple, set] = {}
    for cc, yy, a in [*move, *bal]:
        accounts_of.setdefault((cc, yy), set()).add(a)
    checked, agree, differ, unclassified = 0, 0, [], []
    for c, y in sorted(years_with, key=lambda x: (str(x[0]), x[1])):
        for a in sorted(accounts_of.get((c, y), ())):
            b = bal.get((c, y, a), {})
            m = move.get((c, y, a), Decimal(0))
            sheet = _balance_sheet(a, kinds_of.get((c, a), set()), ktype.get((c, a)))
            if sheet is None:
                unclassified.append({"company": c, "year_no": y, "account": a})
                continue
            checked += 1
            if sheet:
                opening, closing = b.get("IB", Decimal(0)), b.get("UB", Decimal(0))
                ok = opening + m == closing
                row = {"company": c, "year_no": y, "account": a, "kind": "balance sheet", "opening": str(opening),
                       "transactions": str(m), "closing": str(closing), "difference": str(opening + m - closing)}
            else:
                closing = b.get("RES", Decimal(0))
                ok = m == closing
                row = {"company": c, "year_no": y, "account": a, "kind": "profit and loss", "transactions": str(m),
                       "result": str(closing), "difference": str(m - closing)}
            if ok:
                agree += 1
            else:
                differ.append(row)

    repeated = {}
    for name, key in KEYS.items():
        seen: dict[tuple, int] = {}
        for r in tables.get(name, []):
            k = tuple(r.get(c) for c in key)
            seen[k] = seen.get(k, 0) + 1
        dup = sorted(([list(k), n] for k, n in seen.items() if n > 1), key=lambda x: str(x[0]))
        if dup:
            repeated[name] = dup

    names: dict[str, dict] = {}
    for a in tables.get("SIE_ACCOUNT", []):
        names.setdefault(a["ACCOUNT_NO"], {})[a["COMPANY_ID"]] = a["NAME"]
    renamed = [{"account": acc, "names": dict(sorted(by.items()))} for acc, by in sorted(names.items())
               if len(by) > 1 and len(set(by.values())) > 1]
    return {"vouchers": {"checked": len(vouchers), "balanced": len(vouchers) - len(unbalanced), "unbalanced": unbalanced},
            "balances": {"checked": checked, "agree": agree, "differ": differ, "not_classified": unclassified,
                         "years_checked": [[c, y] for c, y in sorted(years_with, key=lambda x: (str(x[0]), x[1]))]},
            "keys": {"repeated": repeated},
            "account_names": {"accounts_in_more_than_one_company": sum(1 for by in names.values() if len(by) > 1),
                              "named_differently": renamed}}
