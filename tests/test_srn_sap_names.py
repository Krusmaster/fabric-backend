"""Round SRN: the SAP field names at their level (fabric_backend/sap_names.py), DD07L as the domain's value list (D5),
and the invoice to accounting document link, on the synthetic demo's business-rules extension.

The names that were "not checked against SAP documentation" now match SAP's standard data dictionary and are not checked
in a system; none is left at the lowest level. DD07L, when it has landed, is the list of a domain's fixed values and
DD07T only gives the texts. VBRK reaches BKPF on MANDT, BUKRS, BELNR and GJAHR, and the invoice is VBRK.VBELN."""
from __future__ import annotations

import pytest

from fabric_backend import ddic, sap_demo36, sap_flow, sap_names, sap_review, sap_terms
from fabric_backend.infer import plan

STD = sap_names.STANDARD_DICTIONARY


def _dd07l(values):
    return (["DOMNAME", "DOMVALUE_L"], ["string", "string"], [(sap_demo36.TERMS_DOMAIN, v) for v in values])


def _d5(t):
    s, ex = sap_demo36.rules_sqlite(data=t)
    return plan(s, declared=ex).sap_terms


# ------------------------------------------------------------------------------------------------ the name levels ---

def test_the_names_once_not_checked_are_at_the_standard_dictionary_level():
    assert STD == "matches SAP's standard data dictionary; not checked in a system"
    assert not ddic.NOT_CHECKED and not sap_terms.NOT_CHECKED and not sap_flow.NOT_CHECKED
    assert ddic.STANDARD_DICTIONARY_NAMES == {"DD03L": ("KEYFLAG",),
                                              "DD08L": ("TABNAME", "FIELDNAME", "AS4LOCAL", "CHECKTABLE", "CARDLEFT", "CARD"),
                                              "DD05S": ("CHECKTABLE", "CHECKFIELD")}
    assert set(sap_terms.STANDARD_DICTIONARY_NAMES) == {"DD03L.ROLLNAME", "DD04T.ROLLNAME", "DD07L.DOMNAME", "DD07L.DOMVALUE_L",
                                                        "TVAKT.SPRAS", "TVAPT.SPRAS", "TVAP.PSTYV", "TVKO.VKORG", "VBRK.VKORG"}
    assert sap_flow.STANDARD_DICTIONARY_NAMES == ("VBAP.KWMENG", "VBRK.BELNR", "VBRK.GJAHR")
    assert sap_names.level("VBRK.BELNR", sap_flow.STANDARD_DICTIONARY_NAMES) == STD
    assert sap_names.level("VBFA.VBELV", sap_flow.STANDARD_DICTIONARY_NAMES) == sap_names.HELP_PAGES
    assert sap_names.level("X.Y", (), ("X.Y",)) == sap_names.NOT_CHECKED


def test_the_reports_and_the_docs_page_carry_the_levels():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, declared=ex)
    assert p.ddic["name_levels"] == {STD: sorted(ddic._flat(ddic.STANDARD_DICTIONARY_NAMES)), sap_names.NOT_CHECKED: []}
    assert p.sap_terms["name_levels"][STD] == sorted(sap_terms.STANDARD_DICTIONARY_NAMES)
    assert sap_flow.check(p, ex)["name_levels"][STD] == ["VBAP.KWMENG", "VBRK.BELNR", "VBRK.GJAHR"]
    from fabric_backend import pages
    body = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    sec = body[body.index("### SAP business rules: where they live"):body.index("### Business Process Solutions and Krusgraph")]
    sec = " ".join(sec.split())
    assert "Not checked against SAP documentation" not in sec and "DD07L` is not read" not in sec
    assert sec.count("**Matches SAP's standard data dictionary; not checked in a system**") == 3
    for name in ("`DD03L.KEYFLAG`", "`CARDLEFT`", "`DD05S.CHECKTABLE`", "`VBAP.KWMENG`", "`VBRK.BELNR`", "`DD07L.DOMNAME`",
                 "`TVAP.PSTYV`", "`TVKO.VKORG`", "`DD04T.ROLLNAME`"):
        assert name in sec, name


def test_a_missing_column_at_the_standard_dictionary_level_says_so():
    t = sap_demo36.rules_tables()
    cols, kinds, rows = t["TVAKT"]
    t["TVAKT"] = (cols[:1] + cols[2:], kinds[:1] + kinds[2:], [x[:1] + x[2:] for x in rows])    # no SPRAS
    why = {x["rule"]: x["why"] for x in _d5(t)["not_counted"]}
    assert "lacks the column(s) SPRAS" in why["C1"] and STD in why["C1"] and "sap_terms.STANDARD_DICTIONARY_NAMES" in why["C1"]
    t = sap_demo36.rules_tables()
    cols, kinds, rows = t["DD08L"]
    i = cols.index("CARD")
    t["DD08L"] = (cols[:i] + cols[i + 1:], kinds[:i] + kinds[i + 1:], [x[:i] + x[i + 1:] for x in rows])
    s, ex = sap_demo36.rules_sqlite(data=t)
    [nr] = [x for x in plan(s, declared=ex).ddic["not_read"] if "DD08L" in x["table"].upper()]
    assert "CARD" in nr["why"] and STD in nr["why"]


# ----------------------------------------------------------------------------------------------------- D5 with DD07L ---

def test_without_dd07l_d5_is_what_it_was():
    r = _d5(sap_demo36.rules_tables())
    assert {d["values_from"] for d in r["domains"]} == {"DD07T"} and "DD07L" not in r["read"]
    vbfa = next(d for d in r["domains"] if d["column"] == "VBTYP_N")
    assert [x["value"] for x in vbfa["outside"]] == [sap_demo36.FLOW_UNKNOWN_CATEGORY]


def test_dd07l_is_the_value_list_and_dd07t_gives_the_texts():
    t = sap_demo36.rules_tables()
    t["DD07L"] = _dd07l([*sap_demo36.TERMS_DOMAIN_VALUES, sap_demo36.FLOW_UNKNOWN_CATEGORY])   # Y declared, without a text
    r = _d5(t)
    assert r["read"]["DD07L"] == len(sap_demo36.TERMS_DOMAIN_VALUES) + 1
    assert all(d["values_from"] == "DD07L" and not d["outside"] for d in r["domains"]) and r["domains"]
    codes = {c["code"]: c["shown"] for c in r["domains"][0]["codes"]}
    assert codes[sap_demo36.FLOW_UNKNOWN_CATEGORY] == sap_demo36.FLOW_UNKNOWN_CATEGORY           # shown as its value
    assert codes["M"] == sap_demo36.TERMS_DOMAIN_VALUES["M"]
    assert any("(DD07L, declared)" in c["description"] for c in r["contract"] if c["id"].startswith("d5-"))
    # a value DD07T has but DD07L does not is not declared: J rows fall outside
    t["DD07L"] = _dd07l([v for v in sap_demo36.TERMS_DOMAIN_VALUES if v != "J"])
    r = _d5(t)
    vbfa = next(d for d in r["domains"] if d["column"] == "VBTYP_N")
    assert "J" in {x["value"] for x in vbfa["outside"]}
    s, ex = sap_demo36.rules_sqlite(data=t)
    p = plan(s, declared=ex)
    d5 = [f for f in sap_review.findings(p) if f["rule"] == "D5"]
    assert d5 and all(f["source"] == "SAP Data Dictionary (DD07L), counted" for f in d5)


def test_dd07l_alone_counts_d5_with_every_value_shown_as_itself():
    t = sap_demo36.rules_tables()
    t.pop("DD07T")
    t["DD07L"] = _dd07l(sap_demo36.TERMS_DOMAIN_VALUES)
    r = _d5(t)
    assert r["domains"] and all(d["values_from"] == "DD07L" for d in r["domains"])
    assert all(c["shown"] == c["code"] for d in r["domains"] for c in d["codes"])
    assert not any(x["rule"] == "D5" for x in r["not_counted"])


def test_a_dd07l_without_its_fields_falls_back_to_dd07t_and_says_why():
    t = sap_demo36.rules_tables()
    t["DD07L"] = (["DOMNAME", "VALPOS_X"], ["string", "string"], [(sap_demo36.TERMS_DOMAIN, "0001")])
    r = _d5(t)
    assert {d["values_from"] for d in r["domains"]} == {"DD07T"}
    [why] = [x["why"] for x in r["not_counted"] if x["rule"] == "D5"]
    assert "DD07L not read" in why and "DOMVALUE_L" in why and STD in why


def test_no_value_list_at_all_says_not_counted():
    t = sap_demo36.rules_tables()
    t.pop("DD07T")
    why = {x["rule"]: x["why"] for x in _d5(t)["not_counted"]}
    assert "DD07L has not landed" in why["D5"] and "DD07T has not landed" in why["D5"]


def test_dd07l_with_dd03l_alone_is_enough_to_read_the_terms():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("sap", "dd03l", "TABNAME", "nvarchar", 1), ("sap", "dd07l", "DOMNAME", "nvarchar", 1)],
                                       schema="sap")
    assert sap_terms.present(s)


# --------------------------------------------------------------------- VBRK -> BKPF, and the invoice is VBRK.VBELN ---

@pytest.fixture(scope="module")
def flow():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s)
    return p, ex, sap_flow.check(p, ex)


def test_the_accounting_link_is_client_company_code_number_and_year(flow):
    p, ex, r = flow
    f3 = next(x for x in r["staircase"] if x["rule"] == "F3")
    for c in ("MANDT", "BUKRS", "BELNR", "GJAHR"):
        assert f"b.[{c}] = k.[{c}]" in f3["sql"] or f'b."{c}" = k."{c}"' in f3["sql"], c
    # the invoice is counted and matched by VBELN, never by BELNR
    assert "x.o = " in f3["sql"] and "'VBELN'" not in f3["sql"]
    assert f3["sql"].count("VBELN") >= 3 and "x.o = v.[BELNR]" not in f3["sql"]
    import json
    from fabric_backend import pages
    pack = json.loads((pages.HERE / "packs" / "sap" / "accounting_document.json").read_text(encoding="utf-8"))
    [link] = [x for x in pack["relationships"] if x["source"] == "VBRK" and x["target"] == "BKPF"]
    assert link["source_cols"] == link["target_cols"] == ["MANDT", "BUKRS", "BELNR", "GJAHR"]
    view = sap_flow.view(p, lambda t: f"[sap].[{t}]", lambda c: f"[{c}]")["select"]
    for c in ("MANDT", "BUKRS", "BELNR", "GJAHR"):
        assert f"b.[{c}] = k.[{c}]" in view, c
    assert "k.[VBELN] = x.d" in view


def test_a_bkpf_row_in_another_year_or_with_the_invoice_number_does_not_post_it(flow):
    _, _, r = flow
    before = next(x for x in r["staircase"] if x["rule"] == "F3")
    t = sap_demo36.rules_tables()
    kc, krow = t["VBRK"][0], list(t["VBRK"][2])
    bel, gj = kc.index("BELNR"), kc.index("GJAHR")
    i = next(i for i, x in enumerate(krow) if x[bel] and x[0] == "100")
    krow[i] = krow[i][:gj] + (str(int(krow[i][gj]) + 1),) + krow[i][gj + 1:]      # posted in a year BKPF does not have
    t["VBRK"] = (kc, t["VBRK"][1], krow)
    # an accounting document whose number is the not posted invoice's billing document number (VBELN): no match
    unposted = next(x for x in krow if not x[bel] and x[1] != sap_demo36.FLOW_CREDIT)
    bc, brow = t["BKPF"][0], list(t["BKPF"][2])
    brow.append((unposted[0], unposted[kc.index("BUKRS")], unposted[1], unposted[kc.index("FKDAT")][:4], "VBRK", unposted[1]))
    t["BKPF"] = (bc, t["BKPF"][1], brow)
    s, ex = sap_demo36.rules_sqlite(data=t)
    after = next(x for x in sap_flow.check(plan(s), ex)["staircase"] if x["rule"] == "F3")
    assert after["rows"] == before["rows"] and after["without"] == before["without"] + 1
