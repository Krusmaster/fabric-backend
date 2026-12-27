"""2026-12-27, round TESTGAP2: the branches of fabric_backend/privacy.py that no test reached.

Test only; no production code changes. The schemas are built in memory with invented table and column names (and the
SAP pack's own table names); no value is read, nothing calls Fabric or a catalog. The cases are the rules that decide
what sample_rows masks: catalog tags (Unity Catalog column tags), the knowledge pack's personal columns with a table
filter and TABLE~FIELD names, the masking itself and the words of the notice.
"""
from __future__ import annotations

import pytest

from fabric_backend import privacy
from fabric_backend.schema import Column, Schema, Table


def table(name, cols, **kw):
    return Table(name, [Column(c) for c in cols], **kw)


def schema(*tables):
    return Schema({t.name: t for t in tables})


# ------------------------------------------------------------------ classify: names -----------------------------------

@pytest.mark.parametrize("col", ["", "___", "__1"])
def test_a_column_name_without_words_is_not_flagged(col):
    assert privacy.classify("orders", col) is None


@pytest.mark.parametrize("tbl, col, rule", [
    ("orders", "ssn_number", "P4"),            # a qualifier is stripped before the rule
    ("orders", "national_id", "P4"),           # the national rule runs before `_id` means a reference
    ("orders", "Tel_Nr", "P3"),
    ("orders", "email2", "P2"),
    ("orders", "e_mail_2", "P2"),
    ("customers", "name_1", "P1"),
    ("dim_customer", "CustomerName", "P1"),
    ("kunder", "kundnamn", "P1"),              # one word ending in -namn, the table's own word in front
    ("orders", "contactname", "P1"),           # one word naming a person by name, in any table
    ("addresses", "city", "P5"),               # a city only in a table of addresses ...
    ("kunder", "ort", "P5"),                   # ... or of people
    ("orders", "addr1", "P5"),
])
def test_names_that_are_flagged(tbl, col, rule):
    assert privacy.classify(tbl, col)["rule"] == rule


@pytest.mark.parametrize("tbl, col", [
    ("orders", "ssn_id"), ("orders", "email_id"), ("orders", "address_id"), ("orders", "birth_date_id"),
    ("products", "name"), ("products", "productname"), ("orders", "city"), ("orders", "ort"), ("orders", "name2"),
    ("orders", "x2"), ("orders", "123"),
])
def test_names_that_are_not_flagged(tbl, col):
    assert privacy.classify(tbl, col) is None


def test_holds_addresses_and_people_read_the_table_words():
    assert privacy.holds_addresses("ShippingAddress") and privacy.holds_addresses("dim_location")
    assert not privacy.holds_addresses("orders")
    assert privacy.holds_people("people") and not privacy.holds_people("products")


# ------------------------------------------------------------------ classify_tags --------------------------------------

@pytest.mark.parametrize("tags", [None, {}, {"owner": "team-a"}, {"ip": ""},
                                  {"data_classification": "confidential"}, {"class": "true"}])
def test_tags_that_name_no_personal_data(tags):
    assert privacy.classify_tags(tags) is None


@pytest.mark.parametrize("tags, rule", [
    ({"class.email_address": ""}, "P2"),               # the prefix is stripped from the tag's name
    ({"pii": "phone"}, "P3"),                          # the kind in the tag's value
    ({"personal_data": "birth_date"}, "P6"),
    ({"pii": "ssn"}, "P4"),
    ({"class.name": ""}, "P1"),
    ({"class.person_name": ""}, "P1"),
    ({"class.location": ""}, "P5"),
    ({"pii": "postal_address"}, "P5"),
])
def test_a_tag_that_names_a_kind_flags_it_under_that_rule(tags, rule):
    got = privacy.classify_tags(tags)
    assert got["rule"] == rule and got["what"] == privacy.RULES[rule]
    assert got["tag"] in got["why"]


@pytest.mark.parametrize("tags, label", [
    ({"pii": "true"}, "pii=true"), ({"PII": None}, "PII"), ({"gdpr": "yes"}, "gdpr=yes"),
    ({"personal_data": ""}, "personal_data"), ({"PersonalData": ""}, "PersonalData"),
    ({"personuppgift": ""}, "personuppgift"), ({"pii": "ip_address"}, "pii=ip_address"),
])
def test_a_tag_that_only_says_personal_data_flags_it_as_tag(tags, label):
    assert privacy.classify_tags(tags) == {"rule": "tag", "what": "personal data, by a catalog tag",
                                           "why": f"the catalog tags the column {label!r}", "tag": label}


def test_a_tag_that_names_a_kind_wins_over_an_earlier_generic_tag():
    got = privacy.classify_tags({"a_pii": "", "pii": "", "z_tag": "mobile_phone"})
    assert got["rule"] == "P3" and got["tag"] == "z_tag=mobile_phone"


def test_the_first_generic_tag_in_name_order_is_the_one_named():
    assert privacy.classify_tags({"pii": "", "gdpr": ""})["tag"] == "gdpr"


@pytest.mark.xfail(strict=True, reason="TESTGAP2 finding: classify_tags strips a prefix such as `class` or "
                   "`classification` before it compares a tag with the kinds P1-P6, but not before the generic "
                   "personal-data words, so a catalog tag `classification: pii` or `class.pii` flags nothing and "
                   "sample_rows shows that column unmasked")
@pytest.mark.parametrize("tags", [{"classification": "pii"}, {"class.pii": ""}])
def test_a_generic_personal_data_tag_under_a_classification_prefix_is_flagged(tags):
    assert privacy.classify_tags(tags) is not None


# ------------------------------------------------------------------ personal_columns -----------------------------------

def test_personal_columns_reads_tags_when_the_name_says_nothing_and_the_name_rule_wins():
    t = table("orders", ["order_id", "contact", "email", "note"],
              tags={"CONTACT": {"pii": "email"}, "email": {"pii": "phone"}, "note": {"owner": "team-a"}})
    got = privacy.personal_columns(schema(t))
    assert got[("orders", "contact")]["rule"] == "P2" and "catalog" in got[("orders", "contact")]["why"]
    assert got[("orders", "email")]["rule"] == "P2" and "column name" in got[("orders", "email")]["why"]
    assert ("orders", "note") not in got and ("orders", "order_id") not in got


def test_personal_columns_keeps_to_the_named_tables_whatever_their_case():
    s = schema(table("customers", ["customer_id", "email"]), table("staff", ["phone"]))
    assert set(privacy.personal_columns(s, tables=["CUSTOMERS"])) == {("customers", "email")}


def _sap():
    return schema(table("KNA1", ["KNA1~MANDT", "KNA1~KUNNR", "KNA1~TELF1", "NAME1", "ort01", "LAND1"]),
                  table("VBAK", ["MANDT", "VBELN", "KUNNR", "ERNAM"]))


def test_the_sap_pack_names_personal_columns_by_field_and_by_table_tilde_field():
    got = privacy.personal_columns(_sap())
    assert {k: f["rule"] for k, f in got.items()} == {("KNA1", "NAME1"): "P1", ("KNA1", "ort01"): "P5",
                                                     ("KNA1", "KNA1~TELF1"): "P3"}
    assert got[("KNA1", "KNA1~TELF1")]["why"] == "the sap pack names KNA1.TELF1 a telephone number"


def test_the_pack_keeps_to_the_named_tables():
    assert privacy.personal_columns(_sap(), tables=["vbak"]) == {}
    assert set(privacy.personal_columns(_sap(), tables=["kna1"])) == {("KNA1", "NAME1"), ("KNA1", "ort01"),
                                                                      ("KNA1", "KNA1~TELF1")}


def test_a_name_rule_wins_over_the_pack():
    s = _sap()
    s.tables["KNA1"].columns.append(Column("telephone"))
    s.tables["KNA1"].tags = {"name1": {"pii": "ssn"}}           # a name rule does not flag NAME1, the tag does, first
    got = privacy.personal_columns(s)
    assert got[("KNA1", "telephone")]["why"].startswith("the column name")
    assert got[("KNA1", "NAME1")]["rule"] == "P4" and "catalog" in got[("KNA1", "NAME1")]["why"]


def test_a_schema_no_pack_recognises_has_no_pack_columns():
    assert privacy._pack_columns(schema(table("orders", ["order_id"])), None) == {}


# ------------------------------------------------------------------ masking and the words ------------------------------

def test_mask_rows_masks_only_the_flagged_columns_of_that_table_and_keeps_null():
    flagged = {("Customers", "Email"): {"rule": "P2"}, ("orders", "phone"): {"rule": "P3"}}
    rows = [{"EMAIL": "a@example.invalid", "phone": "1", "id": 1}, {"EMAIL": None, "phone": "2", "id": 2}]
    got, masked = privacy.mask_rows("customers", rows, flagged)
    assert got == [{"EMAIL": privacy.MASK, "phone": "1", "id": 1}, {"EMAIL": None, "phone": "2", "id": 2}]
    assert masked == ["EMAIL"]
    assert rows[0]["EMAIL"] == "a@example.invalid"                # the caller's rows are not changed
    assert privacy.mask_rows("customers", [], flagged) == ([], [])


def test_findings_are_sorted_and_flat():
    flagged = {("b", "x"): {"rule": "P2"}, ("a", "y"): {"rule": "P3"}}
    assert privacy.findings(flagged) == [{"table": "a", "column": "y", "rule": "P3"},
                                         {"table": "b", "column": "x", "rule": "P2"}]


def test_the_notice_says_masked_or_shown_and_how_to_ask():
    here = [{"table": "t", "column": "email", "rule": "P2"}, {"table": "t", "column": "phone", "rule": "P3"}]
    assert privacy.notice([], shown=False) == "" and privacy.notice([], shown=True) == ""
    masked = privacy.notice(here, shown=False)
    assert masked.startswith("Masked") and "t.email (P2), t.phone (P3)" in masked and "show_personal_data=true" in masked
    shown = privacy.notice(here, shown=True)
    assert shown.startswith("show_personal_data=true") and "Handle the answer as personal data." in shown


@pytest.mark.parametrize("item", [None, {}, {"sensitivityLabel": None}, {"sensitivityLabel": {}},
                                  {"sensitivityLabel": "a-label"}, {"sensitivityLabel": {"id": ""}}])
def test_no_label_without_an_id(item):
    assert privacy.label_of(item) is None


@pytest.mark.parametrize("key", ["sensitivityLabel", "sensitivity_label"])
def test_the_label_id_is_returned_with_where_it_came_from(key):
    got = privacy.label_of({key: {"id": "00000000-0000-4000-8000-0000000000aa"}})
    assert got["id"] == "00000000-0000-4000-8000-0000000000aa" and "Items API" in got["source"]
