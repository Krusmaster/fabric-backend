"""IDCHK1 (27 December 2026): check digits for the official identifiers cross_match compares under M1, behind the
operator switch KRUSGRAPH_ID_CHECKS (off by default: every answer stays as before).

This module is pure: no I/O, no network, no import of the engine at module level. Its Python functions can be used
on their own (a bank-file round can call `iban_valid` or `luhn_valid` on a value); `steps(norm, d)` gives the same
checks as SQL steps for cross_match, in SQL that T-SQL, Spark SQL and the tests' SQLite all run (no length function,
no pattern class, no CAST of a character to a number: each character's value is its position in a fixed alphabet).
`normal(norm, value)` is what those steps compute, in Python; the tests hold the two equal.

**What is checked** (docs/ID-CHECKS.md lists the public source of each method and the date it was read):

| Identifier | Norm | Shape | Check |
|---|---|---|---|
| Swedish organisation number | ORGNR | 10 digits, or 12 digits starting with the century prefix 16 (dropped) | Luhn (mod 10): from the left, weights 2, 1, 2, 1, ...; the digits of each product added; the sum a multiple of 10 |
| Norwegian organisation number | ORGNR | 9 digits | mod 11: weights 3, 2, 7, 6, 5, 4, 3, 2 on the first eight; the check digit makes the sum with it a multiple of 11 (a remainder that asks for 10 is never issued) |
| Swedish VAT id | VAT | `SE` + the organisation number + `01` | the organisation number's Luhn check |
| Norwegian VAT id | VAT | `NO` + the organisation number, `MVA` after it or not | the organisation number's mod 11 check |
| LEI | LEI | 20 characters, letters and digits, the last two digits | ISO 7064 MOD 97-10: letters as 10 (A) to 35 (Z); the whole number mod 97 is 1 |
| IBAN | IBAN | two letters (the country), two digits, then letters and digits; the country's length from the IBAN registry, 15 to 34 for a country not in the list | the first four characters moved to the end, letters as 10 to 35; mod 97 is 1 |
| GLN | GLN | 13 digits (cross_match's GTIN steps, which also take 8, 12 and 14 digits padded to 14) | the GS1 check digit (concept_masters.gtin_steps) |
| Bankgiro number (IDCHK2) | BANKGIRO | 7 or 8 digits | Luhn (mod 10) over the whole number, the check digit last |
| Plusgiro number (IDCHK2) | PLUSGIRO | 2 to 8 digits | Luhn (mod 10) over the whole number, the check digit last |

IDCHK2 (27 December 2026) adds, as functions only (no M1 candidate): `isin_valid` (ISO 6166: two letters from ISO 3166 or
an ISIN special code, nine letters and digits, a check digit; letters as 10 to 35, then Luhn over the digits) and
`bic_valid` / `bic_normal` (ISO 9362: four letters, a country from ISO 3166 or XK, two letters or digits, three more
or none; a BIC has no check digit, so this is a format check). A bankgiro or plusgiro number is an M1 identifier for
suppliers only, and like an IBAN it is for review only (a payment account, never a key on its own).

An organisation number of another shape (another country's, or a value with letters) and a VAT id with another
country's prefix are compared as before (cross_match's ID steps), unchecked: which country's rule applies is not known.
A value whose check fails is kept with '#' in front: it never pairs, it is counted per side as a finding, and it still
counts as filled (the denominator of the share), as XL1 does for a GTIN.

A check digit that holds says only that the number is well formed, not that it exists or belongs to the company: only
a register can say that.
"""
from __future__ import annotations

import os

FLAG = "KRUSGRAPH_ID_CHECKS"
_ON = {"1", "true", "yes", "on"}

NORMS = ("ORGNR", "VAT", "LEI", "IBAN", "GLN", "BANKGIRO", "PLUSGIRO")
KIND_NORM = {"organisation number": "ORGNR", "vat id": "VAT", "LEI": "LEI", "IBAN": "IBAN", "GLN": "GLN",
             "bankgiro number": "BANKGIRO", "plusgiro number": "PLUSGIRO"}
# Added to cross_match's identifier names with the switch on (joined words, as cross_match.identifier_of reads them).
EXTRA_IDENTIFIERS = {
    "LEI": ("lei", "leicode", "leinumber", "leiid", "legalentityidentifier"),
    "IBAN": ("iban", "ibannumber", "ibancode", "internationalbankaccountnumber"),
}
# IDCHK2: a supplier's Swedish payment accounts (Fortnox's supplier fields BG and PG, when a card or FNX2 names them;
# a two-letter name is matched only whole). Read for suppliers only (concept_masters.identifier_for), with the switch on.
SUPPLIER_IDENTIFIERS = {
    "bankgiro number": ("bankgiro", "bankgironumber", "bankgirono", "bankgironr", "bgnr", "bgno", "bgnumber", "bg"),
    "plusgiro number": ("plusgiro", "plusgironumber", "plusgirono", "plusgironr", "postgiro", "pgnr", "pgno",
                        "pgnumber", "pg"),
}
REVIEW_KINDS = ("IBAN", "bankgiro number", "plusgiro number")   # K5: a payment account is never a key on its own
# The review card's words for a payment account: rule name, why, how (the line) and the evidence's last sentence.
PAYMENT = {
    "IBAN": ("same bank account", "both are an IBAN: the same bank account", "by the same bank account (IBAN)",
             "A bank account is not a company: a payment service or a factoring company can hold one account for "
             "many. The same bank account is for your review; it is never a key on its own and never joined."),
    "bankgiro number": ("same bankgiro number", "both are a bankgiro number: the same payment account",
                        "by the same bankgiro number",
                        "A bankgiro number is a payment account, not a company: a payment service or a factoring "
                        "company can hold one for many. It is for your review; it is never a key on its own and never "
                        "joined."),
    "plusgiro number": ("same plusgiro number", "both are a plusgiro number: the same payment account",
                        "by the same plusgiro number",
                        "A plusgiro number is a payment account, not a company: a payment service or a factoring "
                        "company can hold one for many. It is for your review; it is never a key on its own and never "
                        "joined."),
}
WHAT = {"ORGNR": "the organisation number's check digit", "VAT": "the VAT id's check digit",
        "LEI": "the LEI check digits (ISO 17442)", "IBAN": "the IBAN check digits (ISO 13616)",
        "GLN": "the GS1 check digit", "GTIN": "the GS1 check digit",
        "BANKGIRO": "the bankgiro number's check digit (mod 10)", "PLUSGIRO": "the plusgiro number's check digit (mod 10)"}
WORDS = {
    "ORGNR": ("trimmed, upper case, spaces, dashes, dots and slashes removed, a two-letter country prefix and a century "
              "prefix 16 removed; 10 digits must pass the Swedish check digit (Luhn) and 9 digits the Norwegian one "
              "(mod 11), or the value never matches; other shapes are compared unchecked"),
    "VAT": ("trimmed, upper case, spaces, dashes, dots and slashes removed, the country prefix removed; an SE id must be "
            "a valid Swedish organisation number and 01, an NO id a valid Norwegian one (MVA after it or not), or the "
            "value never matches; other countries' ids are compared unchecked"),
    "LEI": ("trimmed, upper case, spaces and dashes removed; a value that is not 20 letters and digits or fails the "
            "ISO 17442 check digits (mod 97) never matches"),
    "IBAN": ("trimmed, upper case, spaces and dashes removed; a value that does not have its country's length or fails "
             "the ISO 13616 check digits (mod 97) never matches"),
    "GLN": ("trimmed, spaces and dashes removed, padded with zeros to 14 digits; a value that fails the GS1 check digit "
            "never matches"),
    "BANKGIRO": ("trimmed, spaces, dashes, dots and slashes removed; a value that is not 7 or 8 digits or fails the "
                 "mod 10 check digit never matches"),
    "PLUSGIRO": ("trimmed, spaces, dashes, dots and slashes removed; a value that is not 2 to 8 digits or fails the "
                 "mod 10 check digit never matches"),
}

# The IBAN length per country: the SWIFT IBAN Registry, release 101, as the python-stdnum package lists it (iban.dat,
# "generated from iban-registry-v101.txt"); see docs/ID-CHECKS.md. Facts only: two letters and a length.
IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BI": 27, "BR": 29,
    "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
    "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
    "HN": 28, "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
    "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22, "MK": 19,
    "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23, "PK": 24, "PL": 28, "PS": 29,
    "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24, "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24,
    "SM": 27, "SO": 23, "ST": 25, "SV": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
    "YE": 30,
}
IBAN_MIN, IBAN_MAX = 15, 34

# IDCHK2: the ISO 3166-1 alpha-2 codes and XK (Kosovo), as the python-stdnum package (2.2, bic.py) lists the countries
# a BIC may carry; see docs/ID-CHECKS.md. Facts only: two letters each.
COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD
CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF
GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN
KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA
NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI
SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI
VN VU WF WS XK YE YT ZA ZM ZW
""".split())
# The prefixes an ISIN may carry besides a country (python-stdnum 2.2, isin.py): the withdrawn AN and CS, EU, the
# internal QS and QT, the substitute agencies' XA to XD, XF, and XS for international securities.
ISIN_PREFIXES = COUNTRIES | {"AN", "CS", "EU", "QS", "QT", "XA", "XB", "XC", "XD", "XF", "XS"}
BANKGIRO_LENGTHS, PLUSGIRO_LENGTHS = (7, 8), tuple(range(2, 9))

DIGITS = "0123456789"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
ALNUM = DIGITS + LETTERS          # a character's position here, less one, is its ISO 7064 value (A = 10, Z = 35)
LUHN2 = "0516273849"              # the position of d here, less one, is the Luhn value of 2 x d (2d, less 9 from 10)
NO_WEIGHTS = (3, 2, 7, 6, 5, 4, 3, 2)


def on(environ=None) -> bool:
    """KRUSGRAPH_ID_CHECKS: check digits for organisation numbers, VAT ids, LEI, IBAN and GLN under M1. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


# ------------------------------------------------------------------------------------------------ the checks
def clean(value) -> str:
    """Upper case; spaces, dashes, dots and slashes removed (cross_match's ID steps before the prefix)."""
    v = str(value).strip(" ").upper()
    for ch in (" ", "-", ".", "/"):
        v = v.replace(ch, "")
    return v


def _digits(v: str, n: int) -> bool:
    return len(v) == n and all(ch in DIGITS for ch in v)


def luhn_valid(digits) -> bool:
    """Luhn (mod 10) over a string of digits: from the right, every second digit doubled (the digits of the product
    added); the sum a multiple of 10."""
    v = str(digits or "")
    if not v or not all(ch in DIGITS for ch in v):
        return False
    total = 0
    for i, ch in enumerate(reversed(v)):
        d = int(ch)
        total += (d * 2 - 9 if d >= 5 else d * 2) if i % 2 else d
    return total % 10 == 0


def luhn_check_digit(body) -> int:
    """The digit that makes `body` + digit pass Luhn."""
    return next(d for d in range(10) if luhn_valid(f"{body}{d}"))


def se_orgnr(value) -> str | None:
    """A Swedish organisation number's 10 digits (hyphen, spaces, an SE prefix and the century prefix 16 allowed), or None
    for another shape."""
    if value is None:
        return None
    v = clean(value)
    if v[:2] == "SE":
        v = v[2:]
    if _digits(v, 12) and v[:2] == "16":
        v = v[2:]
    return v if _digits(v, 10) else None


def se_orgnr_valid(value) -> bool:
    v = se_orgnr(value)
    return v is not None and luhn_valid(v)


def no_orgnr_check_digit(body) -> int | None:
    """The Norwegian mod 11 check digit of eight digits (weights 3, 2, 7, 6, 5, 4, 3, 2), or None when it would be 10
    (such a number is never issued)."""
    r = (11 - sum(int(ch) * w for ch, w in zip(str(body), NO_WEIGHTS)) % 11) % 11
    return None if r == 10 else r


def no_orgnr_valid(value) -> bool:
    """A Norwegian organisation number: 9 digits (spaces allowed; an NO prefix and MVA after it allowed) whose ninth is
    the mod 11 check digit of the first eight."""
    if value is None:
        return False
    v = clean(value)
    if v[:2] == "NO":
        v = v[2:]
    v = v.removesuffix("MVA")
    return _digits(v, 9) and no_orgnr_check_digit(v[:8]) == int(v[8])


def se_vat_valid(value) -> bool:
    """A Swedish VAT id: SE, a valid organisation number, 01."""
    v = clean(value) if value is not None else ""
    return v[:2] == "SE" and _digits(v[2:], 12) and v[-2:] == "01" and luhn_valid(v[2:12])


def no_vat_valid(value) -> bool:
    """A Norwegian VAT id: NO, a valid organisation number, MVA after it or not."""
    v = clean(value) if value is not None else ""
    return v[:2] == "NO" and no_orgnr_valid(v)


def mod97(text: str) -> int:
    """ISO 7064 MOD 97-10 remainder of a string of digits and letters (letters as 10 to 35)."""
    r = 0
    for ch in text:
        k = ALNUM.index(ch)
        r = (r * (10 if k < 10 else 100) + k) % 97
    return r


def lei_valid(value) -> bool:
    """An LEI: 20 letters and digits, the last two digits, and mod 97 of the whole is 1."""
    if value is None:
        return False
    v = clean(value)
    return len(v) == 20 and all(ch in ALNUM for ch in v) and all(ch in DIGITS for ch in v[18:]) and mod97(v) == 1


def iban_valid(value) -> bool:
    """An IBAN: country letters, two digits, letters and digits to the country's length (15 to 34 for a country not in
    IBAN_LENGTHS); the first four moved to the end, mod 97 is 1. Spaces (the printed groups of four) are allowed."""
    if value is None:
        return False
    v = clean(value)
    if not (len(v) >= 4 and all(ch in LETTERS for ch in v[:2]) and all(ch in DIGITS for ch in v[2:4])
            and all(ch in ALNUM for ch in v)):
        return False
    n = IBAN_LENGTHS.get(v[:2])
    if (len(v) != n) if n else not (IBAN_MIN <= len(v) <= IBAN_MAX):
        return False
    return mod97(v[4:] + v[:4]) == 1


def gln_valid(value) -> bool:
    """A GLN: 13 digits (spaces and dashes allowed) whose last is the GS1 check digit."""
    from .concept_masters import gtin_check_digit
    v = str(value or "").strip().replace(" ", "").replace("-", "")
    return _digits(v, 13) and gtin_check_digit(v[:-1]) == int(v[-1])


def isin_valid(value) -> bool:
    """An ISIN (ISO 6166): 12 characters, two letters (a country or an ISIN prefix), nine letters and digits, a check
    digit; each letter as two digits (A = 10 to Z = 35), then Luhn over the digits. Spaces and dashes allowed."""
    if value is None:
        return False
    v = clean(value)
    if not (len(v) == 12 and v[:2] in ISIN_PREFIXES and all(ch in ALNUM for ch in v) and v[11] in DIGITS):
        return False
    return luhn_valid("".join(str(ALNUM.index(ch)) for ch in v))


def bic_valid(value) -> bool:
    """A BIC (ISO 9362): four letters, a country (ISO 3166 or XK), two letters or digits, then three letters or digits
    or none. A BIC has no check digit: this is a format check only; it says nothing of whether the code is issued."""
    return bic_normal(value) is not None


def bic_normal(value) -> str | None:
    """A BIC as 11 characters (the primary office's branch XXX added to 8), or None when it is not well formed."""
    if value is None:
        return None
    v = clean(value)
    if len(v) not in (8, 11) or not all(ch in LETTERS for ch in v[:6]) or v[4:6] not in COUNTRIES \
            or not all(ch in ALNUM for ch in v[6:]):
        return None
    return v if len(v) == 11 else v + "XXX"


def se_bankgiro_valid(value) -> bool:
    """A Swedish bankgiro number: 7 or 8 digits (a dash and spaces allowed), the last a Luhn (mod 10) check digit."""
    v = clean(value) if value is not None else ""
    return len(v) in BANKGIRO_LENGTHS and luhn_valid(v)


def se_plusgiro_valid(value) -> bool:
    """A Swedish plusgiro number: 2 to 8 digits (a dash and spaces allowed), the last a Luhn (mod 10) check digit."""
    v = clean(value) if value is not None else ""
    return len(v) in PLUSGIRO_LENGTHS and luhn_valid(v)


def supplier_identifiers(environ=None) -> dict[str, tuple[str, ...]]:
    """IDCHK2: the identifier names read for suppliers only (bankgiro, plusgiro); none with the switch off."""
    return SUPPLIER_IDENTIFIERS if on(environ) else {}


# ------------------------------------------------------------------------------------------------ the value as compared
def _id(value) -> str:
    """cross_match's ID steps in Python: clean, then a leading two-letter prefix removed."""
    v = clean(value)
    letter = lambda ch: ch.upper() != ch.lower()
    return v[2:] if len(v) >= 2 and letter(v[0]) and letter(v[1]) else v


def normal(norm: str, value):
    """The value as `steps(norm)` computes it: None and '' as they are; a valid value as compared; '#' in front of a
    value whose check fails."""
    if value is None:
        return None
    if norm == "GLN":
        from .concept_masters import gtin_normal
        return gtin_normal(value)
    if norm == "ORGNR":
        v = _id(value)
        if _digits(v, 12) and v[:2] == "16":
            v = v[2:]
        if _digits(v, 10):
            return v if luhn_valid(v) else "#" + v
        if _digits(v, 9):
            return v if no_orgnr_check_digit(v[:8]) == int(v[8]) else "#" + v
        return v
    v = clean(value)
    if v == "":
        return v
    if norm == "VAT":
        rest = v[2:]
        if v[:2] == "SE":
            return rest if se_vat_valid(v) else "#" + rest
        if v[:2] == "NO":
            return rest if no_vat_valid(v) else "#" + rest
        return _id(value)
    if norm == "LEI":
        return v if lei_valid(v) else "#" + v
    if norm == "IBAN":
        return v if iban_valid(v) else "#" + v
    if norm == "BANKGIRO":
        return v if se_bankgiro_valid(v) else "#" + v
    if norm == "PLUSGIRO":
        return v if se_plusgiro_valid(v) else "#" + v
    raise ValueError(norm)


# ------------------------------------------------------------------------------------------------ the SQL steps
def _text(x, d):
    return f"CAST({x} AS STRING)" if d.name == "databricks" else f"CAST({x} AS NVARCHAR(4000))"


def _at(ch: str, alphabet: str, d) -> str:
    """The 1-based position of the character `ch` (an expression) in a literal alphabet; 0 when it is not there."""
    return f"INSTR('{alphabet}', {ch})" if d.name == "databricks" else f"CHARINDEX({ch}, '{alphabet}')"


def _c(x: str, i) -> str:
    return f"SUBSTRING({x}, {i}, 1)"


def _ends(x: str, n) -> str:
    """The value has exactly n characters (no length function: SUBSTRING past the end is '')."""
    return f"{_c(x, n)} <> '' AND {_c(x, f'{n} + 1' if not isinstance(n, int) else n + 1)} = ''"


def _all(x: str, start: int, stop: int, alphabet: str, d) -> str:
    """Every character from start to stop (inclusive) is in the alphabet (and so there)."""
    return "(" + " + ".join(f"CASE WHEN {_at(_c(x, i), alphabet, d)} = 0 THEN 1 ELSE 0 END"
                            for i in range(start, stop + 1)) + ") = 0"


def _val(x: str, i: int, d) -> str:
    return f"({_at(_c(x, i), DIGITS, d)} - 1)"


def _luhn_ok(x: str, d) -> str:
    """Luhn over the 10 digits of x (positions 1 to 10; 1, 3, 5, 7 and 9 doubled)."""
    terms = [f"({_at(_c(x, i), LUHN2 if i % 2 else DIGITS, d)} - 1)" for i in range(1, 11)]
    return f"({' + '.join(terms)}) % 10 = 0"


def _mod11_ok(x: str, d) -> str:
    """The Norwegian mod 11 over the 9 digits of x: weights 3, 2, 7, 6, 5, 4, 3, 2 and 1 for the check digit."""
    terms = [f"{w} * {_val(x, i, d)}" for i, w in enumerate(NO_WEIGHTS + (1,), 1)]
    return f"({' + '.join(terms)}) % 11 = 0"


def _luhn_right(x: str, lengths, d) -> str:
    """x is all digits, one of `lengths` long, and passes Luhn: x right-aligned in 8 places with leading zeros (zeros
    do not change a Luhn sum), then positions 1, 3, 5 and 7 doubled."""
    w = max(lengths)
    pad = "CASE " + " ".join(f"WHEN {_ends(x, n)} THEN CONCAT('{'0' * (w - n)}', {x})" if n < w else
                             f"WHEN {_ends(x, n)} THEN {x}" for n in lengths) + " ELSE '' END"
    p = f"({pad})"
    terms = [f"({_at(_c(p, i), LUHN2 if (w - i) % 2 else DIGITS, d)} - 1)" for i in range(1, w + 1)]
    return f"{_c(p, 1)} <> '' AND {_all(p, 1, w, DIGITS, d)} AND ({' + '.join(terms)}) % 10 = 0"


def _mod97(x: str, positions, d) -> str:
    """ISO 7064 MOD 97-10 over the characters of x at `positions`, in that order; a position past the end adds nothing."""
    r = "0"
    for i in positions:
        c, k = _c(x, i), _at(_c(x, i), ALNUM, d)
        r = (f"(({r}) * CASE WHEN {c} = '' THEN 1 WHEN {k} <= 10 THEN 10 ELSE 100 END "
             f"+ CASE WHEN {c} = '' THEN 0 ELSE {k} - 1 END) % 97")
    return r


def _mark(x: str, ok: str, value: str | None = None) -> str:
    v = value or x
    return f"CASE WHEN {ok} THEN {v} ELSE CONCAT('#', {v}) END"


def steps(norm: str, d) -> list:
    """The check as cross_match steps (each a function of the value's expression, one subquery layer each)."""
    if norm == "GLN":
        from .concept_masters import gtin_steps
        return gtin_steps(d)

    def clean_sql(x):
        y = f"UPPER(LTRIM(RTRIM({_text(x, d)})))"
        for ch in (" ", "-", ".", "/"):
            y = f"REPLACE({y}, '{ch}', '')"
        return y

    def empty(x):
        return f"{x} IS NULL OR {x} = ''"

    digits = lambda x, n: f"{_all(x, 1, n, DIGITS, d)} AND {_ends(x, n)}"
    if norm == "ORGNR":
        from .combine import normal as id_normal

        def century(x):
            return f"CASE WHEN {digits(x, 12)} AND SUBSTRING({x}, 1, 2) = '16' THEN SUBSTRING({x}, 3, 10) ELSE {x} END"

        def check(x):
            return (f"CASE WHEN {empty(x)} THEN {x} "
                    f"WHEN {digits(x, 10)} THEN {_mark(x, _luhn_ok(x, d))} "
                    f"WHEN {digits(x, 9)} THEN {_mark(x, _mod11_ok(x, d))} ELSE {x} END")
        return [lambda x: id_normal(x, "M1", d), century, check]
    if norm == "VAT":
        def check(x):
            r = f"SUBSTRING({x}, 3, 4000)"
            se = f"{digits(r, 12)} AND SUBSTRING({r}, 11, 2) = '01' AND {_luhn_ok(r, d)}"
            no = (f"{_all(r, 1, 9, DIGITS, d)} AND ({_ends(r, 9)} OR SUBSTRING({r}, 10, 4000) = 'MVA') "
                  f"AND {_mod11_ok(r, d)}")
            letter = lambda i: f"UPPER(SUBSTRING({x}, {i}, 1)) <> LOWER(SUBSTRING({x}, {i}, 1))"
            return (f"CASE WHEN {empty(x)} THEN {x} "
                    f"WHEN SUBSTRING({x}, 1, 2) = 'SE' THEN {_mark(x, se, r)} "
                    f"WHEN SUBSTRING({x}, 1, 2) = 'NO' THEN {_mark(x, no, r)} "
                    f"WHEN {letter(1)} AND {letter(2)} THEN {r} ELSE {x} END")
        return [clean_sql, check]
    if norm == "LEI":
        def check(x):
            ok = (f"{_ends(x, 20)} AND {_all(x, 1, 20, ALNUM, d)} AND {_all(x, 19, 20, DIGITS, d)} "
                  f"AND {_mod97(x, range(1, 21), d)} = 1")
            return f"CASE WHEN {empty(x)} THEN {x} ELSE {_mark(x, ok)} END"
        return [clean_sql, check]
    if norm == "IBAN":
        def check(x):
            n = f"CASE SUBSTRING({x}, 1, 2) " + " ".join(
                f"WHEN '{k}' THEN {v}" for k, v in IBAN_LENGTHS.items()) + " ELSE 0 END"
            length = (f"(({n}) = 0 AND {_c(x, IBAN_MIN)} <> '' OR ({n}) > 0 AND SUBSTRING({x}, {n}, 1) <> '' "
                      f"AND SUBSTRING({x}, ({n}) + 1, 1) = '')")
            alnum = ("(" + " + ".join(f"CASE WHEN {_c(x, i)} <> '' AND {_at(_c(x, i), ALNUM, d)} = 0 THEN 1 ELSE 0 END"
                                      for i in range(1, IBAN_MAX + 1)) + ") = 0")
            ok = (f"{_all(x, 1, 2, LETTERS, d)} AND {_all(x, 3, 4, DIGITS, d)} AND {_c(x, IBAN_MAX + 1)} = '' "
                  f"AND {alnum} AND {length} "
                  f"AND {_mod97(x, list(range(5, IBAN_MAX + 1)) + [1, 2, 3, 4], d)} = 1")
            return f"CASE WHEN {empty(x)} THEN {x} ELSE {_mark(x, ok)} END"
        return [clean_sql, check]
    if norm in ("BANKGIRO", "PLUSGIRO"):
        lengths = BANKGIRO_LENGTHS if norm == "BANKGIRO" else PLUSGIRO_LENGTHS

        def check(x):
            return f"CASE WHEN {empty(x)} THEN {x} ELSE {_mark(x, _luhn_right(x, lengths, d))} END"
        return [clean_sql, check]
    raise ValueError(norm)
