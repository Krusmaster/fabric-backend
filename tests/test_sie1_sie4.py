"""2026-12-27, round SIE1: SIE type 4 files as a source behind KRUSGRAPH_SIE4.

Synthetic files only: invented names (Alpha AB, Beta AB) and invented organisation numbers starting with 0 with a
correct Luhn check digit. The fixtures are written in codepage 437, the character set SIE 4B 5.8 asks for."""
from __future__ import annotations

import json
import random
import sys
import types
from decimal import Decimal

import pytest

from fabric_backend import ingest_plan as ip, notebook, privacy, sap_pack, sie4, sie_parse as sp
from fabric_backend.schema import Schema

SWITCH = sie4.SWITCH


@pytest.fixture
def switch_on(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")
    yield
    monkeypatch.delenv(SWITCH, raising=False)


@pytest.fixture
def switch_off(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)


def _luhn(v: str) -> bool:
    """Luhn over the digits, for the fixtures only (the product's check is round IDCHK1's)."""
    total = 0
    for i, ch in enumerate(reversed([c for c in v if c.isdigit()])):
        d = int(ch)
        total += (d * 2 - 9 if d >= 5 else d * 2) if i % 2 else d
    return total % 10 == 0


def _sie(*lines: str, crlf: bool = False) -> bytes:
    return (("\r\n" if crlf else "\n").join(lines) + "\n").encode("cp437")


HEAD = ("#FLAGGA 0", "#FORMAT PC8", "#SIETYP 4", '#FNAMN "Gamma AB"', "#ORGNR 012000-0021",
        "#RAR 0 20260101 20261231")


# ------------------------------------------------------------------ fields: quoting and braces ---------------------
def test_fields_are_split_on_spaces_and_tabs_and_quoted_fields_keep_their_spaces():
    assert sp.tokens('#KONTO 1930\t"Kassa och bank"') == ["#KONTO", "1930", "Kassa och bank"]
    assert sp.tokens("#KONTO   1930    Kassa") == ["#KONTO", "1930", "Kassa"]


def test_a_backslash_quote_is_a_quotation_mark_and_any_other_backslash_is_kept():
    assert sp.tokens(r'#KONTO 1915 "Kassa \"special\""') == ["#KONTO", "1915", 'Kassa "special"']
    assert sp.tokens(r'#FNR "C:\SIE\Bolag"') == ["#FNR", r"C:\SIE\Bolag"]
    assert sp.tokens('#VER "" "" 20260101 ""') == ["#VER", "", "", "20260101", ""]


def test_object_lists_in_braces_with_or_without_spaces():
    assert sp.tokens('#TRANS 7010 {"1" "456" "7" "47"} 13200.00') == ["#TRANS", "7010", ["1", "456", "7", "47"], "13200.00"]
    assert sp.tokens("#TRANS 1910 {} -1000.00") == ["#TRANS", "1910", [], "-1000.00"]
    assert sp.tokens("#TRANS 1910 { } -1000.00") == ["#TRANS", "1910", [], "-1000.00"]
    assert sp.tokens('#PSALDO 0 200801 4010 {20 "01"} 49655.00')[4] == ["20", "01"]
    assert sp.tokens('#OBJEKT 1 "a {b}"') == ["#OBJEKT", "1", "a {b}"]        # braces inside quotes are text


@pytest.mark.parametrize("line", ['#KONTO 1930 "open', "#TRANS 1 {1 {2}} 3", "#TRANS 1 } 3", '#TRANS 1 {1 "2" 3'])
def test_a_line_that_does_not_pair_its_quotes_or_braces_is_refused(line):
    with pytest.raises(sp._Bad):
        sp.tokens(line)


# ------------------------------------------------------------------ characters and lines --------------------------
def test_the_file_is_decoded_as_codepage_437():
    data = _sie(*HEAD, '#KONTO 3010 "Försäljning åäö ÅÄÖ"')
    assert "ö".encode("cp437") == b"\x94"
    r = sp.parse(data, "g.se")
    assert r["tables"]["SIE_ACCOUNT"][0]["NAME"] == "Försäljning åäö ÅÄÖ"
    assert r["notes"] == [] and r["problems"] == [] and r["unknown"] == []


def test_a_file_saved_as_utf8_is_read_as_codepage_437_and_the_parse_says_so():
    data = ("\n".join(HEAD) + '\n#KONTO 3010 "Försäljning"\n').encode("utf-8")
    r = sp.parse(data, "u.se")
    assert r["tables"]["SIE_ACCOUNT"][0]["NAME"] != "Försäljning"
    assert any("UTF-8" in n["what"] for n in r["notes"])
    r = sp.parse(b"\xef\xbb\xbf" + _sie(*HEAD), "bom.se")
    assert r["tables"]["SIE_COMPANY"][0]["FLAG"] == "0" and any("byte order mark" in n["what"] for n in r["notes"])


def test_crlf_and_empty_lines_are_read_like_lf():
    lf = sp.parse(_sie(*HEAD, "", "#KONTO 1930 Kassa"), "a.se")["tables"]
    crlf = sp.parse(_sie(*HEAD, "", "#KONTO 1930 Kassa", crlf=True), "a.se")["tables"]
    assert lf == crlf


def test_format_other_than_pc8_is_a_problem_with_its_line():
    r = sp.parse(_sie("#FLAGGA 0", "#FORMAT UTF8", "#ORGNR 012000-0021"), "f.se")
    assert r["problems"][0]["line"] == 2 and "PC8" in r["problems"][0]["what"]


# ------------------------------------------------------------------ records into tables ---------------------------
def test_company_year_account_dimension_object_and_balances():
    r = sp.parse(_sie(*HEAD, "#FTYP AB", "#VALUTA NOK", "#RAR -1 20250101 20251231", '#KONTO 1930 "Bank"',
                      "#KTYP 1930 T", "#ENHET 1930 st", "#SRU 1930 7281", "#SRU 1930 7282", '#DIM 20 "Avdelning"',
                      '#UNDERDIM 21 "Underavdelning" 20', '#OBJEKT 21 "0101" "Små barn"', "#IB 0 1930 100.50 3",
                      "#UB 0 1930 -2.5", "#RES -1 3010 -1000", "#PSALDO 0 202601 1930 {} 10.00",
                      '#OIB 0 1930 {21 "0101"} 1.00', '#OUB 0 1930 {21 "0101"} 2.00',
                      '#PSALDO 0 202602 1930 {21 "0101"} 1.00'), "g.se")
    t = r["tables"]
    assert t["SIE_COMPANY"][0] | {} == t["SIE_COMPANY"][0]
    co = t["SIE_COMPANY"][0]
    assert (co["COMPANY_ID"], co["NAME"], co["CURRENCY"], co["CURRENCY_STATED"], co["COMPANY_TYPE"]) == (
        "012000-0021", "Gamma AB", "NOK", True, "AB")
    assert [(y["YEAR_NO"], y["START_DATE"]) for y in t["SIE_YEAR"]] == [(0, "2026-01-01"), (-1, "2025-01-01")]
    assert t["SIE_ACCOUNT"] == [{"COMPANY_ID": "012000-0021", "ACCOUNT_NO": "1930", "NAME": "Bank", "ACCOUNT_TYPE": "T",
                                 "UNIT": "st"}]
    assert [s["SRU_CODE"] for s in t["SIE_ACCOUNT_SRU"]] == ["7281", "7282"]
    assert [(d["DIM_NO"], d["PARENT_DIM_NO"], d["DECLARED"]) for d in t["SIE_DIMENSION"]] == [(20, None, True), (21, 20, True)]
    assert [(b["KIND"], b["YEAR_NO"], b["AMOUNT"], b["QUANTITY"], b["CURRENCY"]) for b in t["SIE_BALANCE"]] == [
        ("IB", 0, Decimal("100.50"), Decimal("3"), "NOK"), ("UB", 0, Decimal("-2.5"), None, "NOK"),
        ("RES", -1, Decimal("-1000"), None, "NOK")]
    assert [(p["PERIOD"], p["AMOUNT"]) for p in t["SIE_PERIOD_BALANCE"]] == [("202601", Decimal("10.00"))]
    assert [(o["KIND"], o["PERIOD"], o["DIM_NO"], o["OBJECT_NO"]) for o in t["SIE_OBJECT_BALANCE"]] == [
        ("OIB", "", 21, "0101"), ("OUB", "", 21, "0101"), ("PSALDO", "202602", 21, "0101")]
    assert r["problems"] == [] and r["unknown"] == []


def test_a_reserved_dimension_used_without_a_declaration_is_added_and_an_unreserved_one_is_noted():
    r = sp.parse(_sie(*HEAD, '#OBJEKT 6 "P1" "Projekt"', '#OBJEKT 33 "X" "Okänd"'), "g.se")
    assert [(d["DIM_NO"], d["NAME"], d["DECLARED"]) for d in r["tables"]["SIE_DIMENSION"]] == [(6, "Project", False)]
    assert any("dimension 33" in n["what"] for n in r["notes"])


def test_vouchers_rows_objects_and_the_year_a_voucher_falls_in():
    r = sp.parse(_sie(*HEAD, "#RAR -1 20250101 20251231", "#KONTO 1910 Kassa", "#KONTO 7010 Lön",
                      '#VER A 567 20261216 "Lön" 20261217 SIGN1', "{",
                      '#TRANS 7010 {"1" "456" "7" "47"} 13200.00 "" "" 2 X', "#TRANS 1910 {} -13200.00 20261215 Ut", "}",
                      '#VER A 12 20250105 "Förra året"', "{", "#TRANS 1910 {} 1.00", "#TRANS 7010 {} -1.00", "}",
                      '#VER B 1 20240101 "Utanför"', "{", "#TRANS 1910 {} 0", "}"), "g.se")
    t = r["tables"]
    v = {(x["SERIES"], x["VOUCHER_NO"]): x for x in t["SIE_VOUCHER"]}
    assert (v["A", "567"]["YEAR_NO"], v["A", "567"]["REG_DATE"], v["A", "567"]["SIGN"], v["A", "567"]["ROWS"]) == (
        0, "2026-12-17", "SIGN1", 2)
    assert v["A", "12"]["YEAR_NO"] == -1 and v["B", "1"]["YEAR_NO"] is None
    assert any("in no #RAR year" in n["what"] for n in r["notes"])
    rows = [x for x in t["SIE_TRANSACTION"] if x["VOUCHER_NO"] == "567"]
    assert [(x["ROW_NO"], x["TRANS_DATE"], x["DATE_STATED"], x["QUANTITY"], x["SIGN"]) for x in rows] == [
        (1, "2026-12-16", False, Decimal("2"), "X"), (2, "2026-12-15", True, None, None)]
    assert [(o["ROW_NO"], o["DIM_NO"], o["OBJECT_NO"], o["YEAR_NO"]) for o in t["SIE_TRANSACTION_OBJECT"]] == [
        (1, 1, "456", 0), (1, 7, "47", 0)]
    assert r["problems"] == [] and r["unknown"] == []


def test_rtrans_counts_once_and_btrans_not_at_all():
    r = sp.parse(_sie(*HEAD, '#VER "" "" 20260101 "Porto"', "{", "#TRANS 1910 {} -1000.00", "#TRANS 2640 {} 200.00",
                      "#BTRANS 6110 {} 800.00", "#RTRANS 6250 {} 800.00", "#TRANS 6250 {} 800.00", "}"), "g.se")
    rows = r["tables"]["SIE_TRANSACTION"]
    assert [(x["KIND"], x["COUNTS"]) for x in rows] == [("TRANS", True), ("TRANS", True), ("BTRANS", False),
                                                        ("RTRANS", True), ("TRANS", False)]
    assert sp.checks(r["tables"])["vouchers"]["unbalanced"] == []


def test_an_rtrans_without_its_copy_is_a_problem_and_still_counts():
    r = sp.parse(_sie(*HEAD, '#VER A 1 20260101 ""', "{", "#RTRANS 6250 {} 800.00", "#TRANS 6250 {} 700.00", "}"), "g.se")
    assert [x["COUNTS"] for x in r["tables"]["SIE_TRANSACTION"]] == [True, True]
    assert r["problems"][0]["record"] == "#RTRANS" and r["problems"][0]["line"] == 9


# ------------------------------------------------------------------ unknown and malformed records -----------------
def test_unknown_records_are_listed_with_their_line_and_skipped():
    r = sp.parse(_sie(*HEAD, '#NYTT 1 "ny post"', '#VER A 1 20260101 ""', "{", "#TRANS 1910 {} 1.00",
                      "#OKAND 2", "#TRANS 1911 {} -1.00", "}", "#konto 1930 x"), "g.se")
    assert [(u["line"], u["label"], u["inside_voucher"]) for u in r["unknown"]] == [
        (7, "#NYTT", False), (11, "#OKAND", True), (14, "#konto", False)]
    assert len(r["tables"]["SIE_TRANSACTION"]) == 2 and r["tables"]["SIE_ACCOUNT"] == []


@pytest.mark.parametrize("line, why", [
    ("#KONTO 19A0 Kassa", "not numeric"),
    ("#IB 0 1930 1,50", "not an amount"),
    ("#IB 0 1930 +1.50", "not an amount"),
    ("#IB 0 1930 1.505", "not an amount"),
    ("#RAR 1 20261301 20261231", "not a date in the calendar"),
    ("#KTYP 1930 T", "no #KONTO before it"),
    ("#PSALDO 0 2026 1930 {} 1.00", "not YYYYMM"),
    ('#OIB 0 1930 {1 "a" 2 "b"} 1.00', "more than one object"),
    ("#OIB 0 1930 {1} 1.00", "pairs"),
    ("#TRANS 1930 {} 1.00", "outside a voucher"),
    ("KONTO 1930 Kassa", "not a record"),
    ("{", "does not follow a #VER"),
])
def test_a_record_that_does_not_follow_the_format_is_a_problem_with_its_line(line, why):
    r = sp.parse(_sie(*HEAD, line), "g.se")
    assert len(r["problems"]) == 1 and r["problems"][0]["line"] == 7 and why in r["problems"][0]["what"]


def test_an_unclosed_voucher_and_a_ver_without_braces_are_kept_and_said():
    r = sp.parse(_sie(*HEAD, '#VER A 1 20260101 ""', "#KONTO 1930 Kassa", '#VER A 2 20260101 ""', "{",
                      "#TRANS 1930 {} 1.00"), "g.se")
    assert [v["VOUCHER_NO"] for v in r["tables"]["SIE_VOUCHER"]] == ["1", "2"]
    whats = [p["what"] for p in r["problems"]]
    assert any("no { line" in w for w in whats) and any("ends inside a voucher" in w for w in whats)
    assert r["tables"]["SIE_ACCOUNT"][0]["ACCOUNT_NO"] == "1930"


def test_the_parser_never_crashes_on_noise():
    rnd = random.Random(20261227)
    pieces = ["#VER", "#TRANS", "{", "}", '"', "\\", "#KONTO", "1930", "-1.00", "\t", " ", "#RAR", "0", "20260101",
              "#OBJEKT", "#KSUMMA", "\x00", "\x94", "#PSALDO", "{1", '"x"}']
    for _ in range(300):
        lines = [" ".join(rnd.choice(pieces) for _ in range(rnd.randint(0, 7))) for _ in range(rnd.randint(0, 25))]
        data = "\n".join(lines).encode("cp437", "replace") + bytes(rnd.randrange(256) for _ in range(rnd.randint(0, 9)))
        r = sp.parse(data, "noise.se")
        assert set(r["tables"]) == set(sp.TABLES)
        sp.checks(r["tables"])


def test_a_file_larger_than_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(sp, "MAX_BYTES", 10)
    with pytest.raises(sp.Refused):
        sp.parse(_sie(*HEAD), "big.se")
    assert sie4.read({"big.se": _sie(*HEAD)})["refused"][0]["file"] == "big.se"


# ------------------------------------------------------------------ the control total (#KSUMMA) -------------------
def test_a_control_total_without_its_closing_ksumma_is_truncated():
    r = sp.parse(_sie("#FLAGGA 0", "#KSUMMA", "#KONTO 1930 Kassa"), "k.se")
    assert r["checksum"]["result"] == "truncated"


def test_the_control_total_is_computed_over_labels_and_fields_without_spaces_quotes_or_braces():
    import zlib
    body = ["#KONTO 1915 \"Kassa \\\"special\\\"\"", '#VER A 1 20260101 ""', "{", '#TRANS 1915 {1 "2"} 1.00', "}"]
    expected = zlib.crc32('#KONTO1915Kassa "special"#VERA120260101#TRANS1915121.00'.encode("cp437"))
    r = sp.parse(_sie("#FLAGGA 0", "#KSUMMA", *body, f"#KSUMMA {expected}"), "k.se")
    assert r["checksum"]["result"] == "agrees"
    r = sp.parse(_sie("#FLAGGA 0", "#KSUMMA", *body, f"#KSUMMA {expected + 1}"), "k.se")
    assert r["checksum"]["result"] == "differs"


# ------------------------------------------------------------------ the demo and its traps ------------------------
def test_the_demo_organisation_numbers_are_invented_with_a_correct_check_digit():
    for n in (sie4.ALPHA_ORGNR, sie4.BETA_ORGNR):
        assert n.startswith("0") and sp._ORGNR_FORM.fullmatch(n) and _luhn(n)


@pytest.fixture(scope="module")
def demo():
    return sie4.demo()


def _rule(d, rule):
    return next(f for f in d["findings"] if f["rule"] == rule)


def test_demo_reads_both_companies(demo):
    assert [c["NAME"] for c in demo["tables"]["SIE_COMPANY"]] == ["Alpha AB", "Beta AB"]
    assert demo["counts"]["SIE_VOUCHER"] == 7 and demo["counts"]["SIE_TRANSACTION"] == 19
    assert [f["rule"] for f in demo["findings"]] == ["L1", "L2", "L3", "L4"]
    assert set(demo["planted"]) == {"L1", "L2", "L3", "L4"}


def test_trap_an_unbalanced_voucher(demo):
    f = _rule(demo, "L1")
    assert (f["rows"], f["of"]) == (1, 7)
    assert f["where"] == [{"company": sie4.ALPHA_ORGNR, "year_no": 0, "series": "A", "voucher_no": "3", "sum": "50.00"}]


def test_trap_a_closing_balance_that_does_not_match(demo):
    f = _rule(demo, "L2")
    assert (f["rows"], f["of"]) == (1, 10)
    assert f["where"] == [{"company": sie4.BETA_ORGNR, "year_no": 0, "account": "1930", "kind": "balance sheet",
                           "opening": "50000.00", "transactions": "1000.00", "closing": "51100.00",
                           "difference": "-100.00"}]
    assert demo["checks"]["balances"]["agree"] == 9


def test_trap_one_account_number_two_names(demo):
    f = _rule(demo, "L3")
    assert f["where"] == [{"account": "1930", "names": {sie4.ALPHA_ORGNR: "Företagskonto", sie4.BETA_ORGNR: "Bankkonto"}}]
    assert demo["checks"]["account_names"]["accounts_in_more_than_one_company"] == 3


def test_trap_an_unknown_record_type(demo):
    f = _rule(demo, "L4")
    assert [(w["file"], w["line"], w["label"], w["kind"]) for w in f["where"]] == [
        ("alpha_2026.se", 36, "#XKONTO", "unknown record type")]


def test_the_demo_reads_the_quoting_rtrans_and_reserved_dimension(demo):
    t = demo["tables"]
    assert t["SIE_OBJECT"][0]["NAME"] == 'Säljkontor "Syd"'
    assert [(d["DIM_NO"], d["DECLARED"]) for d in t["SIE_DIMENSION"]] == [(1, True), (6, False)]
    b2 = [(r["KIND"], r["COUNTS"]) for r in t["SIE_TRANSACTION"] if (r["SERIES"], r["VOUCHER_NO"]) == ("B", "2")]
    assert b2 == [("TRANS", True), ("TRANS", True), ("BTRANS", False), ("RTRANS", True), ("TRANS", False),
                  ("RTRANS", True), ("TRANS", False)]
    assert demo["files"][0]["not_read"] == {"#ADRESS": 1}


def test_two_files_of_one_company_are_merged_and_said():
    a = _sie(*HEAD, "#KONTO 1930 Kassa")
    b = _sie(*HEAD[:-1], "#RAR 0 20270101 20271231", "#KONTO 1930 Kassa")
    r = sie4.read({"a.se": a, "b.se": b})
    assert len(r["tables"]["SIE_COMPANY"]) == 1
    assert r["merged"][0]["year_numbers_that_differ"] == [0]
    f = {x["rule"]: x for x in sie4.findings(r)}["L6"]
    assert f["repeated"]["SIE_YEAR"] == [[["012000-0021", 0], 2]] and f["repeated"]["SIE_ACCOUNT"]


def test_no_orgnr_and_a_badly_formed_one_are_l5():
    r = sie4.read({"x.se": _sie("#FLAGGA 0", '#FNAMN "X AB"'), "y.se": _sie("#FLAGGA 0", "#ORGNR 0120000021")})
    f = {x["rule"]: x for x in sie4.findings(r)}["L5"]
    assert [w["check"] for w in f["where"] if w["company"] == "FILE:x.se"] == ["no #ORGNR"]
    assert [w["form"] for w in f["where"] if w["company"] == "0120000021"] == [False]


# ------------------------------------------------------------------ the IDCHK1 seam --------------------------------
def test_the_orgnr_check_is_idchk1s():
    from fabric_backend import id_checks
    assert sie4.orgnr_check(sie4.ALPHA_ORGNR) == "passed" == sie4.orgnr_check(sie4.BETA_ORGNR)
    assert id_checks.se_orgnr_valid(sie4.ALPHA_ORGNR) and not id_checks.se_orgnr_valid("012000-0006")
    assert sie4.orgnr_check("012000-0006") == "failed" and sie4.orgnr_check(None) == "not_checked"
    r = sie4.read({"z.se": _sie("#FLAGGA 0", "#ORGNR 012000-0006")})
    assert {x["rule"]: x for x in sie4.findings(r)}["L5"]["where"][0]["check"] == "failed"
    assert "L5" not in {x["rule"] for x in sie4.demo()["findings"]}


# ------------------------------------------------------------------ pack, card, ingest plan, notebook --------------
def _flat_schema() -> Schema:
    rows = [("silver", t.lower(), c, "nvarchar", i) for t, cs in sp.TABLES.items() for i, c in enumerate(cs, 1)]
    return Schema.from_information_schema(rows, schema="silver")


def test_the_pack_follows_the_pack_schema_and_has_no_problems(switch_on):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8"))
    path = sie4.DATA / "packs" / sie4.PACK / "sie4.json"
    assert list(jsonschema.Draft7Validator(schema).iter_errors(json.loads(path.read_text(encoding="utf-8")))) == []
    pack = sap_pack.load(sie4.PACK)
    assert sap_pack.problems(pack) == []
    assert {n: t["key"] for n, t in pack["tables"].items()} == sp.KEYS
    for n, t in pack["tables"].items():
        assert set(t["key"]) <= set(sp.TABLES[n])


def test_the_pack_keys_are_the_ones_asked_for(switch_on):
    k = sap_pack.load(sie4.PACK)["tables"]
    assert k["SIE_COMPANY"]["key"] == ["COMPANY_ID"]
    assert k["SIE_YEAR"]["key"] == ["COMPANY_ID", "YEAR_NO"]
    assert k["SIE_VOUCHER"]["key"] == ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO"]
    assert k["SIE_TRANSACTION"]["key"] == ["COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "ROW_NO"]
    assert k["SIE_ACCOUNT"]["key"] == ["COMPANY_ID", "ACCOUNT_NO"]
    assert k["SIE_OBJECT"]["key"] == ["COMPANY_ID", "DIM_NO", "OBJECT_NO"]


def test_the_pack_matches_the_tables_and_privacy_reads_its_personal_columns(switch_on):
    m = sap_pack.match_any(_flat_schema())
    assert m is not None and m.pack == sie4.PACK and len(m.tables) == len(sp.TABLES)
    got = privacy.personal_columns(_flat_schema())
    assert got[("sie_company", "ORGNR")]["rule"] == "P4" and got[("sie_object", "NAME")]["rule"] == "P1"


def test_the_card_is_sound_and_the_ingest_plan_reads_it(switch_on):
    assert ip.problems() == []
    assert "sie4" in ip.cards()
    plan = ip.build("the general ledger per account from our SIE files")
    s = {x["id"]: x for x in plan["systems"]}["sie4"]
    assert s["route"]["route"] == "file_export" and s["route"]["rule"] == "I8"
    assert s["card"] == "sie_data/cards/sie4.json" and len(s["objects"]) == len(sp.TABLES)
    nb = s["notebook_draft"]
    assert nb["creates"] == [] and nb["runs"] is False and nb["writes"] == [f"silver.{t.lower()}" for t in sp.TABLES]
    assert len(json.dumps(plan, indent=2)) < 60000
    both = ip.build("revenue per customer from Fortnox and SIE")
    assert "SIE type 4 file (Swedish accounting export)" in both["cross_system"]["without_a_customer_master"]


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def option(self, *a):
        return self

    def format(self, *a):
        return self

    def load(self, *a):
        return self

    def where(self, condition):
        """binaryFile's length column, as the notebook filters it: "length > n" or "length <= n"."""
        _, op, n = condition.split()
        return _Rows([r for r in self.rows if (len(r["content"]) > int(n)) == (op == ">")])

    def select(self, *a):
        return self

    def collect(self):
        return self.rows


class _Writer:
    def __init__(self, spark, rows):
        self.spark, self.rows = spark, rows

    def mode(self, *a):
        return self

    def format(self, *a):
        return self

    def saveAsTable(self, name):
        self.spark.saved[name] = self.rows


class _Frame:
    def __init__(self, spark, rows):
        self.write = _Writer(spark, rows)


class _Spark:
    def __init__(self, files):
        self.read = _Rows([{"path": f"abfss://x/Files/sie/{n}", "content": bytearray(b)} for n, b in files.items()])
        self.saved, self.sql_run = {}, []

    def sql(self, q):
        self.sql_run.append(q)

    def createDataFrame(self, rows, schema):
        return _Frame(self, rows)


def _fake_pyspark(monkeypatch):
    """pyspark.sql.types as plain stand-ins, so the notebook's code cells run here without Spark."""
    t = types.ModuleType("pyspark.sql.types")
    for name in ("IntegerType", "DecimalType", "BooleanType", "StringType", "StructType"):
        setattr(t, name, lambda *a, _n=name: (_n, a))
    t.StructField = lambda *a: ("StructField", a)
    sql = types.ModuleType("pyspark.sql")
    sql.types = t
    root = types.ModuleType("pyspark")
    root.sql = sql
    for name, mod in (("pyspark", root), ("pyspark.sql", sql), ("pyspark.sql.types", t)):
        monkeypatch.setitem(sys.modules, name, mod)


def test_the_notebook_draft_carries_the_tested_parser_and_runs_on_the_demo(capsys, monkeypatch):
    _fake_pyspark(monkeypatch)
    d = sie4.notebook_draft()
    cells = notebook.parse(d["source"])
    assert [k for k, _ in cells] == ["markdown", "parameters", "code", "code"]
    assert cells[2][1] == (sie4.DATA.parent / "sie_parse.py").read_text(encoding="utf-8").strip("\n")
    spark = _Spark(sie4.demo_files())
    g = {"spark": spark, "__name__": "nb"}
    for _, text in cells[1:]:
        exec(compile(text, "<cell>", "exec"), g)
    assert sorted(spark.saved) == sorted(d["writes"])
    assert len(spark.saved["silver.sie_transaction"]) == 19
    out = capsys.readouterr().out
    assert "line 36: unknown record #XKONTO, skipped" in out
    assert "vouchers: 7 checked, 6 balance to zero" in out and "accounts: 10 checked, 9 where" in out


def test_the_notebook_cells_compile_without_pyspark():
    for kind, text in notebook.parse(sie4.notebook_draft()["source"])[1:]:
        compile(text, "<cell>", "exec")


# ------------------------------------------------------------------ the switch off --------------------------------
def test_with_the_switch_off_nothing_is_added(switch_off):
    assert sie4.cards() == {} and sie4.packs() == {}
    assert "sie4" not in ip.cards()
    assert sie4.PACK not in sap_pack.available()
    assert sap_pack.match_any(_flat_schema()) is None
    plan = ip.build("the general ledger per account from our SIE files")
    assert "sie4" not in json.dumps(plan) and "notebook_draft" not in json.dumps(plan)
    assert ("sie_company", "ORGNR") not in privacy.personal_columns(_flat_schema())


def test_the_switch_reads_only_true_words():
    assert sie4.on({SWITCH: "1"}) and sie4.on({SWITCH: "yes"}) and not sie4.on({SWITCH: "0"}) and not sie4.on({})
