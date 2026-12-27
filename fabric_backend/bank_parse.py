"""2026-12-27, round BANK1: bank files flattened into six tables (docs/BANK-FILES.md). Standard library only.

This file is the parser itself and the code cell of bank_files.notebook_draft(): the notebook carries this text as it
is, so the code a customer runs in their own Fabric is the code the tests run. The one thing it takes from Krusgraph
is the Luhn check of id_checks.py (round IDCHK1); the notebook carries that function's source in the cell before.

    parse(data, file_name)            -> {"format", "version", "tables": {table: [rows]}, "ignored": [...]}
    parse_xml(data, file_name)        -> camt.053, camt.054 or pain.001 (refused: a DOCTYPE or an ENTITY declaration)
    parse_bgmax(text, file_name)      -> BgMax, 80-character records; record types it does not read are ignored
    ocr_mod10(reference)              -> True/False: the mod 10 check digit (Luhn) of an all-digit reference, by
                                         id_checks.luhn_valid (round IDCHK1; the notebook draft carries its source)

The tables (keys in brackets, see bank_data/packs/bank_files):
    BANK_ACCOUNT       [ACCOUNT_ID]                                 the account the file is about
    BANK_STATEMENT     [STATEMENT_ID]                               a camt Stmt/Ntfctn, a pain.001 message, a BgMax deposit
    BANK_ENTRY         [STATEMENT_ID, ENTRY_NO]                     a camt Ntry, a pain.001 CdtTrfTxInf, a BgMax 20/21 record
    BANK_TRANSACTION   [STATEMENT_ID, ENTRY_NO, TX_NO]              a camt TxDtls; one per entry for pain.001 and BgMax
    BANK_REFERENCE     [STATEMENT_ID, ENTRY_NO, TX_NO, REF_NO]      a structured creditor reference (OCR, KID, RF), a BgMax reference
    BANK_COUNTERPARTY  [STATEMENT_ID, ENTRY_NO, TX_NO, ROLE]        the debtor or creditor of a transaction

Only the paths a source names are read (docs/BANK-FILES.md lists each with its source and read date); anything else in
a file is left alone. Nothing is guessed: an element that is not there is None.

XML is parsed with the standard library's ElementTree after a check that refuses a document type declaration or an
entity declaration anywhere in the file (no DTD, no external or internal entities: nothing an XML bomb or an external
entity needs). No network is opened.
"""
from __future__ import annotations

import re
from decimal import Decimal
from xml.etree import ElementTree as ET

VERSION = "BANK1-1 (27 December 2026)"
MAX_BYTES = 50_000_000
MAX_LINES = 2_000_000                               # BgMax records in one file
PLACEHOLDERS = frozenset({"NOTPROVIDED"})          # an EndToEndId of this value names no payment (docs/BANK-FILES.md)

TABLES = {
    "BANK_ACCOUNT": ["ACCOUNT_ID", "IBAN", "OTHER_ID", "BANKGIRO", "CURRENCY", "SOURCE_FORMAT"],
    "BANK_STATEMENT": ["STATEMENT_ID", "MESSAGE_TYPE", "MESSAGE_VERSION", "MESSAGE_ID", "ACCOUNT_ID", "CREATED_AT",
                       "FILE_NAME"],
    "BANK_ENTRY": ["STATEMENT_ID", "ENTRY_NO", "ACCOUNT_ID", "ACCT_SVCR_REF", "BOOKING_DATE", "VALUE_DATE",
                   "REQUESTED_DATE", "AMOUNT", "CURRENCY", "CDT_DBT_IND", "SIGNED_AMOUNT", "RECORD_TYPE",
                   "ADDITIONAL_INFO"],
    "BANK_TRANSACTION": ["STATEMENT_ID", "ENTRY_NO", "TX_NO", "END_TO_END_ID", "END_TO_END_ID_PLACEHOLDER", "INSTR_ID",
                         "TX_ACCT_SVCR_REF", "UETR", "PAYMENT_INFO_ID", "AMOUNT", "CURRENCY", "REMITTANCE_TEXT"],
    "BANK_REFERENCE": ["STATEMENT_ID", "ENTRY_NO", "TX_NO", "REF_NO", "REFERENCE", "REFERENCE_KIND", "SOURCE_PATH",
                       "BGMAX_REFERENCE_CODE", "CHECK_RULE", "CHECK_RESULT"],
    "BANK_COUNTERPARTY": ["STATEMENT_ID", "ENTRY_NO", "TX_NO", "ROLE", "NAME", "IBAN", "OTHER_ID", "BANKGIRO",
                          "ORG_NUMBER"],
}
INTEGER_COLUMNS = frozenset({"ENTRY_NO", "TX_NO", "REF_NO"})
DECIMAL_COLUMNS = frozenset({"AMOUNT", "SIGNED_AMOUNT"})

# The message each root element is, by the name the sources give it (docs/BANK-FILES.md section 2).
_ROOTS = {"BkToCstmrStmt": ("camt.053", "Stmt"), "BkToCstmrDbtCdtNtfctn": ("camt.054", "Ntfctn"),
          "CstmrCdtTrfInitn": ("pain.001", None)}
_NS = re.compile(r"urn:iso:std:iso:20022:tech:xsd:(camt\.05[34]|pain\.001)\.(\d{3}\.\d{2,3})$")
_REFUSE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_REFUSE_TEXT = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_BOMS = ((b"\x00\x00\xfe\xff", "utf-32-be"), (b"\xff\xfe\x00\x00", "utf-32-le"), (b"\xfe\xff", "utf-16-be"),
         (b"\xff\xfe", "utf-16-le"))
_NO_BOM = ((b"\x00\x00\x00<", "utf-32-be"), (b"<\x00\x00\x00", "utf-32-le"), (b"\x00<\x00?", "utf-16-be"),
           (b"<\x00?\x00", "utf-16-le"))

# A decimal as the XML schemas write one: an optional sign, ASCII digits and one point. No exponent, no NaN or Infinity,
# no digit grouping, and at most 30 digits on each side (the columns are DECIMAL(38)). Anything else is no amount.
_NUMBER = re.compile(r"[+-]?(?:[0-9]{1,30}(?:\.[0-9]{0,30})?|\.[0-9]{1,30})")

try:                                    # the check digit is round IDCHK1's (fabric_backend/id_checks.py)
    from fabric_backend.id_checks import luhn_valid as _luhn
except ImportError:                     # in the notebook draft the cell before this one carries id_checks.luhn_valid
    _luhn = globals()["luhn_valid"]


class Refused(ValueError):
    """A file the parser will not read, and why (a DOCTYPE, an ENTITY, an unknown message, too large)."""


def empty() -> dict[str, list[dict]]:
    return {t: [] for t in TABLES}


def _row(table: str, **values) -> dict:
    return {c: values.get(c) for c in TABLES[table]}


def _amount(text: str | None) -> Decimal | None:
    if text is None or not text.strip():
        return None
    return Decimal(text.strip()) if _NUMBER.fullmatch(text.strip()) else None


def ocr_mod10(reference: str | None) -> bool:
    """The mod 10 check (Luhn) of an all-digit reference, by id_checks.luhn_valid (round IDCHK1). False for an empty,
    one-digit or non-digit reference."""
    s = (reference or "").strip()
    return len(s) >= 2 and s.isascii() and s.isdigit() and bool(_luhn(s))


def reference_kind(reference: str) -> tuple[str, str, str]:
    """(kind, check rule, check result) of a structured reference, by its form alone. RF references (ISO 11649, mod 97)
    are not checked here; all-digit references get the mod 10 check (OCR; a Norwegian KID can also carry mod 11, which
    is not checked: a KID that fails mod 10 says so)."""
    r = reference.strip().replace(" ", "")
    if re.fullmatch(r"RF[0-9]{2}[0-9A-Za-z]{1,21}", r):
        return "RF", "ISO 11649 mod 97", "not_checked"
    if r.isascii() and r.isdigit() and len(r) >= 2:
        return "OCR/KID", "mod 10", "passed" if ocr_mod10(r) else "failed"
    return "other", "none", "not_checked"


# ------------------------------------------------------------------ XML --------------------------------------------
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _kids(el, name: str) -> list:
    return [c for c in list(el) if _local(c.tag) == name] if el is not None else []


def _kid(el, name: str):
    k = _kids(el, name)
    return k[0] if k else None


def _at(el, path: str):
    """The first element at a slash path of local names (namespaces ignored)."""
    for part in path.split("/"):
        el = _kid(el, part)
        if el is None:
            return None
    return el


def _text(el, path: str) -> str | None:
    e = _at(el, path)
    if e is None or e.text is None:
        return None
    t = e.text.strip()
    return t or None


def _attr(el, path: str, attr: str) -> str | None:
    e = _at(el, path)
    return None if e is None else (e.get(attr) or None)


def _decoded(data: bytes) -> str:
    """The file as text, to look for a DOCTYPE or ENTITY: UTF-32 or UTF-16 by its byte order mark or by how its first
    character `<` is laid out, else UTF-8 (errors replaced; ElementTree reads the declared encoding itself)."""
    for marks in (_BOMS, _NO_BOM):
        for mark, enc in marks:
            if data.startswith(mark):
                return data.decode(enc, errors="replace")
    return data.decode("utf-8", errors="replace")


def safe_root(data: bytes):
    """The root element of an XML file, refusing a file over MAX_BYTES and a DOCTYPE or ENTITY declaration. The file is
    decoded as UTF-8, UTF-16 or UTF-32 before it is searched for the declarations."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    if len(data) > MAX_BYTES:
        raise Refused(f"the file is larger than {MAX_BYTES} bytes")
    if _REFUSE.search(data) or _REFUSE_TEXT.search(_decoded(data)):
        raise Refused("the file declares a DOCTYPE or an ENTITY; bank files need neither, so it is not read")
    parser = ET.XMLParser()
    try:
        parser.feed(data)
        return parser.close()
    except ET.ParseError as e:
        raise Refused(f"the file is not well-formed XML: {e}") from None
    except (ValueError, LookupError) as e:                    # an encoding the XML reader does not have
        raise Refused(f"the file's declared encoding cannot be read: {e}") from None


def message(root) -> tuple[str, str | None, object]:
    """(message type, version or None, the message element under Document)."""
    if _local(root.tag) != "Document":
        raise Refused("the root element is not Document")
    body = next((c for c in list(root) if _local(c.tag) in _ROOTS), None)
    if body is None:
        found = ", ".join(sorted({_local(c.tag)[:40] for c in list(root)})[:5]) or "missing"
        raise Refused(f"not camt.053, camt.054 or pain.001: the element under Document is {found}")
    kind = _ROOTS[_local(body.tag)][0]
    ns = root.tag[1:].split("}", 1)[0] if root.tag.startswith("{") else ""
    m = _NS.match(ns)
    version = m.group(2) if m and m.group(1) == kind else None
    return kind, version, body


def _account(acct) -> tuple[str | None, str | None]:
    return _text(acct, "Id/IBAN"), _text(acct, "Id/Othr/Id")


def _party_name(parties, role: str) -> str | None:
    # camt.053.001.08 wraps the party in Pty (RltdPties/Dbtr/Pty/Nm); camt.054.001.04 does not (RltdPties/Dbtr/Nm)
    return _text(parties, f"{role}/Pty/Nm") or _text(parties, f"{role}/Nm")


def _counterparties(out, sid, eno, tno, parties):
    for role, tag in (("debtor", "Dbtr"), ("creditor", "Cdtr")):
        name = _party_name(parties, tag)
        iban, other = _account(_kid(parties, tag + "Acct"))
        if name or iban or other:
            out["BANK_COUNTERPARTY"].append(_row("BANK_COUNTERPARTY", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=tno, ROLE=role,
                                                 NAME=name, IBAN=iban, OTHER_ID=other))


def _references(out, sid, eno, tno, rmt):
    n = 0
    for strd in _kids(rmt, "Strd"):
        for path, kind_path in (("CdtrRefInf/Ref", "RmtInf/Strd/CdtrRefInf/Ref"), ("RfrdDocInf/Nb", "RmtInf/Strd/RfrdDocInf/Nb")):
            ref = _text(strd, path)
            if not ref:
                continue
            n += 1
            if path.startswith("CdtrRefInf"):
                kind, rule, result = reference_kind(ref)
            else:
                kind, rule, result = "document_number", "none", "not_checked"
            out["BANK_REFERENCE"].append(_row("BANK_REFERENCE", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=tno, REF_NO=n,
                                              REFERENCE=ref, REFERENCE_KIND=kind, SOURCE_PATH=kind_path,
                                              CHECK_RULE=rule, CHECK_RESULT=result))


def _end_to_end(value: str | None) -> tuple[str | None, str | None]:
    if value is not None and value.strip().upper() in PLACEHOLDERS:
        return None, value.strip()
    return value, None


def _camt(body, kind, version, file_name) -> dict:
    out = empty()
    group = _ROOTS[_local(body.tag)][1]
    msg_id = _text(body, "GrpHdr/MsgId")
    accounts: set[str] = set()
    for si, st in enumerate(_kids(body, group), 1):
        iban, other = _account(_kid(st, "Acct"))
        account_id = iban or other
        bal_ccy = _attr(st, "Bal/Amt", "Ccy")
        sid = f"{kind}:{_text(st, 'Id') or f'{file_name}#{si}'}"
        if account_id and account_id not in accounts:
            accounts.add(account_id)
            out["BANK_ACCOUNT"].append(_row("BANK_ACCOUNT", ACCOUNT_ID=account_id, IBAN=iban, OTHER_ID=other,
                                            CURRENCY=bal_ccy, SOURCE_FORMAT=kind))
        out["BANK_STATEMENT"].append(_row("BANK_STATEMENT", STATEMENT_ID=sid, MESSAGE_TYPE=kind, MESSAGE_VERSION=version,
                                          MESSAGE_ID=msg_id, ACCOUNT_ID=account_id,
                                          CREATED_AT=_text(st, "CreDtTm"), FILE_NAME=file_name))
        for eno, ntry in enumerate(_kids(st, "Ntry"), 1):
            amount = _amount(_text(ntry, "Amt"))
            ind = _text(ntry, "CdtDbtInd")
            signed = None if amount is None or ind not in ("CRDT", "DBIT") else (-amount if ind == "DBIT" else amount)
            out["BANK_ENTRY"].append(_row(
                "BANK_ENTRY", STATEMENT_ID=sid, ENTRY_NO=eno, ACCOUNT_ID=account_id,
                ACCT_SVCR_REF=_text(ntry, "AcctSvcrRef"),
                BOOKING_DATE=_text(ntry, "BookgDt/Dt") or _text(ntry, "BookgDt/DtTm"),
                VALUE_DATE=_text(ntry, "ValDt/Dt") or _text(ntry, "ValDt/DtTm"),
                AMOUNT=amount, CURRENCY=_attr(ntry, "Amt", "Ccy"), CDT_DBT_IND=ind, SIGNED_AMOUNT=signed,
                ADDITIONAL_INFO=_text(ntry, "AddtlNtryInf")))
            txs = [tx for d in _kids(ntry, "NtryDtls") for tx in _kids(d, "TxDtls")]
            for tno, tx in enumerate(txs, 1):
                e2e, placeholder = _end_to_end(_text(tx, "Refs/EndToEndId"))
                out["BANK_TRANSACTION"].append(_row(
                    "BANK_TRANSACTION", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=tno, END_TO_END_ID=e2e,
                    END_TO_END_ID_PLACEHOLDER=placeholder, INSTR_ID=_text(tx, "Refs/InstrId"),
                    TX_ACCT_SVCR_REF=_text(tx, "Refs/AcctSvcrRef"), UETR=_text(tx, "Refs/UETR"),
                    REMITTANCE_TEXT=_text(tx, "RmtInf/Ustrd")))
                _counterparties(out, sid, eno, tno, _kid(tx, "RltdPties"))
                _references(out, sid, eno, tno, _kid(tx, "RmtInf"))
    return out


def _pain001(body, version, file_name) -> dict:
    out = empty()
    msg_id = _text(body, "GrpHdr/MsgId")
    sid = f"pain.001:{msg_id or file_name}"
    eno = 0
    accounts: dict[str, None] = {}               # in the order the file names them
    for pmt in _kids(body, "PmtInf"):
        iban, other = _account(_kid(pmt, "DbtrAcct"))
        account_id = iban or other
        if account_id and account_id not in accounts:
            accounts[account_id] = None
            out["BANK_ACCOUNT"].append(_row("BANK_ACCOUNT", ACCOUNT_ID=account_id, IBAN=iban, OTHER_ID=other,
                                            SOURCE_FORMAT="pain.001"))
        # pain.001.001.09 writes ReqdExctnDt/Dt; pain.001.001.03 the date in ReqdExctnDt itself
        requested = _text(pmt, "ReqdExctnDt/Dt") or _text(pmt, "ReqdExctnDt")
        pmt_id = _text(pmt, "PmtInfId")
        for tx in _kids(pmt, "CdtTrfTxInf"):
            eno += 1
            amount = _amount(_text(tx, "Amt/InstdAmt"))
            ccy = _attr(tx, "Amt/InstdAmt", "Ccy")
            out["BANK_ENTRY"].append(_row("BANK_ENTRY", STATEMENT_ID=sid, ENTRY_NO=eno, ACCOUNT_ID=account_id,
                                          REQUESTED_DATE=requested, AMOUNT=amount, CURRENCY=ccy))
            e2e, placeholder = _end_to_end(_text(tx, "PmtId/EndToEndId"))
            out["BANK_TRANSACTION"].append(_row(
                "BANK_TRANSACTION", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1, END_TO_END_ID=e2e,
                END_TO_END_ID_PLACEHOLDER=placeholder, INSTR_ID=_text(tx, "PmtId/InstrId"),
                PAYMENT_INFO_ID=pmt_id, AMOUNT=amount, CURRENCY=ccy,
                REMITTANCE_TEXT=_text(tx, "RmtInf/Ustrd")))
            name = _text(tx, "Cdtr/Nm")
            c_iban, c_other = _account(_kid(tx, "CdtrAcct"))
            if name or c_iban or c_other:
                out["BANK_COUNTERPARTY"].append(_row("BANK_COUNTERPARTY", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1,
                                                     ROLE="creditor", NAME=name, IBAN=c_iban, OTHER_ID=c_other))
            _references(out, sid, eno, 1, _kid(tx, "RmtInf"))
    out["BANK_STATEMENT"].append(_row("BANK_STATEMENT", STATEMENT_ID=sid, MESSAGE_TYPE="pain.001", MESSAGE_VERSION=version,
                                      MESSAGE_ID=msg_id, ACCOUNT_ID=next(iter(accounts)) if len(accounts) == 1 else None,
                                      CREATED_AT=_text(body, "GrpHdr/CreDtTm"), FILE_NAME=file_name))
    return out


def parse_xml(data: bytes, file_name: str = "") -> dict:
    root = safe_root(data)
    kind, version, body = message(root)
    tables = _pain001(body, version, file_name) if kind == "pain.001" else _camt(body, kind, version, file_name)
    return {"format": kind, "version": version, "file": file_name, "tables": tables, "ignored": []}


# ------------------------------------------------------------------ BgMax ------------------------------------------
# Positions are 1-based and inclusive, as the record layouts give them (docs/BANK-FILES.md section 3).
def _f(line: str, a: int, b: int) -> str:
    return line[a - 1:b]


def _digits(s: str) -> str | None:
    s = s.strip().lstrip("0")
    return s or None


def _ore(s: str) -> Decimal | None:
    s = s.strip()
    return (Decimal(int(s)) / 100) if s.isascii() and s.isdigit() else None


def _date8(s: str) -> str | None:
    s = s.strip()
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isascii() and s.isdigit() else None


def parse_bgmax(text: str, file_name: str = "") -> dict:
    """BgMax records (types 01, 05, 20, 21, 22, 23, 25, 26, 29, 15, 70). Every other record type is ignored and listed
    in `ignored` with its line number; so are 27 and 28 (the payer's address: not read, so not landed). A record ends at
    CR LF, LF or CR and at nothing else: any other character in a free text stays in the text."""
    if text.count("\n") + text.count("\r") > 2 * MAX_LINES:
        raise Refused(f"the file has more than {MAX_LINES} records")
    out = empty()
    accounts: set[str] = set()
    ignored: list[dict] = []
    head = {"version": None, "timestamp": None}
    deposit: dict | None = None
    last: dict | None = None

    def close(d, serial, line15):
        bg = d["bankgiro"]
        sid = f"bgmax:{head['timestamp'] or file_name}:{bg or ''}:{serial or ''}"
        account_id = f"BG{bg}" if bg else None
        if account_id and account_id not in accounts:
            accounts.add(account_id)
            out["BANK_ACCOUNT"].append(_row("BANK_ACCOUNT", ACCOUNT_ID=account_id, BANKGIRO=bg,
                                            OTHER_ID=_digits(_f(line15, 3, 37)) if line15 else None,
                                            CURRENCY=d["currency"], SOURCE_FORMAT="bgmax"))
        out["BANK_STATEMENT"].append(_row("BANK_STATEMENT", STATEMENT_ID=sid, MESSAGE_TYPE="bgmax",
                                          MESSAGE_VERSION=head["version"], MESSAGE_ID=serial, ACCOUNT_ID=account_id,
                                          CREATED_AT=head["timestamp"], FILE_NAME=file_name))
        day = _date8(_f(line15, 38, 45)) if line15 else None
        for eno, p in enumerate(d["payments"], 1):
            sign = -1 if p["type"] == "21" else 1
            out["BANK_ENTRY"].append(_row("BANK_ENTRY", STATEMENT_ID=sid, ENTRY_NO=eno, ACCOUNT_ID=account_id,
                                          ACCT_SVCR_REF=p["serial"], BOOKING_DATE=day, AMOUNT=p["amount"],
                                          CURRENCY=d["currency"],
                                          SIGNED_AMOUNT=None if p["amount"] is None else sign * p["amount"],
                                          RECORD_TYPE=p["type"], ADDITIONAL_INFO="\n".join(p["info"]) or None))
            out["BANK_TRANSACTION"].append(_row("BANK_TRANSACTION", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1,
                                                AMOUNT=p["amount"], CURRENCY=d["currency"]))
            for rno, (ref, code) in enumerate(p["refs"], 1):
                kind, rule, result = reference_kind(ref)
                out["BANK_REFERENCE"].append(_row("BANK_REFERENCE", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1, REF_NO=rno,
                                                  REFERENCE=ref, REFERENCE_KIND=kind, SOURCE_PATH=f"BgMax {p['ref_types'][rno - 1]} 13-37",
                                                  BGMAX_REFERENCE_CODE=code, CHECK_RULE=rule, CHECK_RESULT=result))
            if p["sender_bg"] or p["name"] or p["org"]:
                out["BANK_COUNTERPARTY"].append(_row("BANK_COUNTERPARTY", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1,
                                                     ROLE="debtor", NAME=p["name"], BANKGIRO=p["sender_bg"],
                                                     ORG_NUMBER=p["org"]))

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    if len(lines) > MAX_LINES:
        raise Refused(f"the file has more than {MAX_LINES} records")
    if not lines or not lines[0].startswith("01"):
        raise Refused("not a BgMax file: the first record is not type 01")
    for no, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n").ljust(80)
        tk = line[:2]
        if tk == "01":
            if _f(line, 3, 22).strip() != "BGMAX":
                raise Refused("not a BgMax file: the layout name in positions 3-22 is not BGMAX")
            head = {"version": _f(line, 23, 24).strip() or None, "timestamp": _f(line, 25, 44).strip() or None}
        elif tk == "05":
            deposit = {"bankgiro": _digits(_f(line, 3, 12)), "currency": _f(line, 23, 25).strip() or None, "payments": []}
            last = None
        elif tk in ("20", "21") and deposit is not None:
            ref = _f(line, 13, 37).strip()
            code = _f(line, 56, 56).strip() or None
            last = {"type": tk, "sender_bg": _digits(_f(line, 3, 12)), "amount": _ore(_f(line, 38, 55)),
                    "serial": _f(line, 58, 69).strip() or None, "refs": [(ref, code)] if ref else [],
                    "ref_types": [tk] if ref else [], "info": [], "name": None, "org": None}
            deposit["payments"].append(last)
        elif tk in ("22", "23") and last is not None:
            ref = _f(line, 13, 37).strip()
            if ref:
                last["refs"].append((ref, _f(line, 56, 56).strip() or None))
                last["ref_types"].append(tk)
        elif tk == "25" and last is not None:
            t = _f(line, 3, 52).strip()
            if t:
                last["info"].append(t)
        elif tk == "26" and last is not None:
            last["name"] = " ".join(x for x in (_f(line, 3, 37).strip(), _f(line, 38, 72).strip()) if x) or None
        elif tk == "29" and last is not None:
            last["org"] = _digits(_f(line, 3, 14))
        elif tk == "15" and deposit is not None:
            close(deposit, _f(line, 46, 50).strip() or None, line)
            deposit, last = None, None
        elif tk == "70":
            pass
        else:
            ignored.append({"line": no, "record_type": tk})
    if deposit is not None:                       # a deposit without its 15 record: kept, with no date or serial
        close(deposit, None, None)
    return {"format": "bgmax", "version": head["version"], "file": file_name, "tables": out, "ignored": ignored}


def parse(data, file_name: str = "") -> dict:
    """A bank file by its first bytes: BgMax (record 01 with BGMAX) or XML (camt.053, camt.054, pain.001).
    BgMax is read as ISO 8859-1 unless it decodes as UTF-8."""
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    if len(raw) > MAX_BYTES:
        raise Refused(f"the file is larger than {MAX_BYTES} bytes")
    head = raw.removeprefix(b"\xef\xbb\xbf")[:22]
    if head.startswith(b"01") and b"BGMAX" in head:
        raw = raw.removeprefix(b"\xef\xbb\xbf")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        return parse_bgmax(text, file_name)
    return parse_xml(raw, file_name)


def merge(results: list[dict]) -> dict[str, list[dict]]:
    """The tables of several parsed files together; an account read from two files is kept once."""
    out = empty()
    have: set[str] = set()
    for r in results:
        for t, rows in r["tables"].items():
            if t == "BANK_ACCOUNT":
                new = [a for a in rows if a["ACCOUNT_ID"] not in have]
                out[t] += new
                have.update(a["ACCOUNT_ID"] for a in new)
            else:
                out[t] += rows
    return out
