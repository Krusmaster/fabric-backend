"""E2E2 (27 December 2026): a second invented company, Zulu Pumpen GmbH, through the same path as Alpha AB (E2E1), scored
against the known answer that was committed before any tool read it (tests/fixtures/second_company.py). Offline: SQLite
holds the rows and runs the drafted SQL; nothing is called in Fabric. docs/EXAMPLE-SECOND-COMPANY.md quotes these numbers.

The second half holds one test per defect the path showed, on other names than Zulu's."""
import json
import sqlite3
from decimal import Decimal

import pytest

from fabric_backend import (amounts, answers, concept_masters as CM, cross_match as X, gold, infer, link_check, migrate, own_masters,
                            privacy, row_checks, semantic_model)
from fabric_backend.dialects import DATABRICKS, TSQL
from fabric_backend.schema import Schema
from fixtures import multi_system as MS, one_company as O, second_company as Z
from test_mlc2_shared_customer import _lite

D = Decimal
NEW = ("KRUSGRAPH_LINK_CHECK", "KRUSGRAPH_OWN_MASTERS", "KRUSGRAPH_ROW_CHECKS")


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in Z.SWITCHES + NEW:
        monkeypatch.setenv(name, "1")


def _off(monkeypatch, *names):
    for name in names or NEW:
        monkeypatch.delenv(name)


def _plan(schemas):
    """The plan every tool of the server builds on, with its limits on counting statements."""
    from fabric_backend import server
    s, ex = Z.sqlite(schemas)
    return server._hosted_plan(s, None, None, ex)


def _named(rels, schema):
    """The plan's links as the fixture writes them."""
    full = lambda t: t if "." in t else f"{schema}.{t}"
    return {f"{full(r.source)}.{'+'.join(sorted(c for c in r.source_cols if c != 'MANDT'))} > {full(r.target)}" for r in rels
            if full(r.source).startswith(schema + ".")}


def _shape(got):
    return got["found"], got["right"], got["false"], got["missed"]


# ------------------------------------------------------------------------------------------------ the path
# (found, right, false, missed): links between keys, and links that hold for some rows only (a type column or a list name)
LINKS = {"sap": ((58, 58, 0, 3), (1, 1, 0, 0)), "crm": ((7, 7, 0, 0), (8, 8, 0, 0)), "portal": ((13, 13, 0, 0), (0, 0, 0, 1))}


def test_the_links_of_the_three_systems_read_as_one_plan():
    p = _plan(Z.SCHEMAS)
    assert len(p.schema) == 47 and not p.keyless and not p.ambiguous
    for sc, (plain, filtered) in LINKS.items():
        assert _shape(Z.score(_named(p.relationships, sc), Z.links(sc))) == plain, sc
        assert _shape(Z.score(_named(p.extended, sc), Z.links(sc, True))) == filtered, sc
    missed = Z.links("sap") - _named(p.relationships, "sap")
    assert missed == {"sap.LFB1.AKONT+BUKRS > sap.SKB1", "sap.VBAP.WERKS > sap.T001W", "sap.LIPS.WERKS > sap.T001W"}


def test_every_key_but_the_stock_tables_is_right():
    p = _plan(Z.SCHEMAS)
    wrong = {f"{sc}.{t}": p.keys[f"{sc}.{t}"][0] for sc in Z.SCHEMAS for t, k in Z.KEYS[sc].items()
             if sorted(p.keys[f"{sc}.{t}"][0]) != sorted(k)}
    assert wrong == {"sap.MARD": ["MANDT", "MATNR", "WERKS"]}               # unique in these rows; LGORT belongs to it


def test_the_wrong_link_by_name_is_a_proposal_with_its_count(monkeypatch):
    p = _plan(("portal",))
    entry = next(x for x in p.proposed if x["source"] == "Employees")
    assert entry["target"] == "Categories" and "none of the 3 value(s)" in entry["reason"]
    assert "2 link(s) by name not applied: the rows say no" in p.summary()
    _off(monkeypatch)
    assert _shape(Z.score(_named(_plan(("portal",)).relationships, "portal"), Z.links("portal"))) == (10, 9, 1, 4)


def test_the_exported_database_is_planned_from_its_file(tmp_path):
    f = tmp_path / "portal.json"
    f.write_text(Z.export_text(), encoding="utf-8")
    r = migrate.plan_migration(str(f), "sqlserver")
    p = r["plan"]
    keyed = {t for t, k in Z.KEYS["portal"].items() if sorted(p.keys.get(t, ([], ""))[0]) == sorted(k)}
    assert set(Z.KEYS["portal"]) - keyed == {"CustomerHistory", "Codes"}      # no key declared, and an export has no rows to count
    assert _shape(Z.score(_named(p.relationships, "portal"), Z.links("portal"))) == (14, 12, 2, 1)
    assert _named(p.relationships, "portal") - Z.links("portal") == {"portal.CustomerHistory.CustomerSK > portal.Kunden", Z.WRONG_BY_NAME}


# concept: (pairs joined, right, false, missed) with the three switches on, and off
PAIRS = {"customer": ((21, 21, 0, 7), (9, 9, 0, 19)), "product": ((14, 14, 0, 2), (5, 5, 0, 11))}


def _accepted():
    s, ex = Z.sqlite()
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    counted = {"customer": X.count(s, ex), **CM.count(s, ex)}
    for c, r in counted.items():
        items = X.merge([X.card(k) for k in r["candidates"]], None)
        acc = X.accepted(X.decide(items, [{"item": m["id"], "review": "accepted"} for m in items if m["offer"] == "accept"]), c)
        for sql in X.gold_sql(acc, s).values():
            con.execute(MS.once(_lite(sql)))
    return con, counted


def _pairs(con, concept):
    rows = con.execute(f"SELECT {X._names(concept)[3]}, source_system, source_key FROM gold.{X._names(concept)[1]}").fetchall()
    by = {}
    for k, system, key in rows:
        by.setdefault(k, set()).add((system, tuple(key.split("|"))))
    return {frozenset((a, b)) for v in by.values() for a in v for b in v if a < b}


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_accepted_matches_are_scored_against_the_known_pairs(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    con, _ = _accepted()
    for concept, want in PAIRS.items():
        assert _shape(Z.score(_pairs(con, concept), Z.pairs(concept))) == want[state == "off"], concept


def test_the_portals_orders_carry_the_shared_customer():
    con, _ = _accepted()
    rows = con.execute("SELECT f.Waehrung, SUM(f.Betrag) FROM gold.fact_portal_bestellungen f JOIN gold.dim_customer d "
                       "ON d.customer_key = f.customer_key WHERE f.IstGeloescht = 0 GROUP BY f.Waehrung").fetchall()
    assert {c: D(str(v)) for c, v in rows} == Z.truth()["portal_ordered"]


def _gold(schema):
    p = _plan((schema,))
    spec = gold.spec(p, dict(workspace_id="w", item_id="l", item_name="zulu_lh", item_kind="Lakehouse", schema=schema, schemas_enabled=True))
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    for t, (cols, _, rows) in Z.data((schema,))[schema].items():
        con.execute(f"CREATE TABLE silver.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO silver.[{t}] VALUES ({', '.join('?' * len(cols))})",
                        [tuple(float(v) if isinstance(v, D) else v for v in r) for r in rows])
    con.row_factory = sqlite3.Row
    run = lambda sql: [dict(r) for r in con.execute(sql)]
    return {v["fact"]: gold.run_select(v, spec, run) for v in spec["views"]}


def _sums(rows, by, value):
    out = {}
    for r in rows:
        k = tuple(r[c] for c in by) if len(by) > 1 else r[by[0]]
        out[k] = out.get(k, D(0)) + D(str(r[value]))
    return out


def test_the_gold_views_keep_the_known_totals_of_sap():
    rows, t = _gold("sap"), Z.truth()
    assert _sums(rows["VBAP"], ("TVKO_BUKRS", "WAERK"), "NETWR") == t["ordered"]
    assert _sums(rows["EKPO"], ("EKKO_BUKRS", "EKKO_WAERS"), "NETWR") == t["purchased"]
    assert _sums(rows["MARD"], ("WERKS",), "LABST") == t["stock"]
    signed = [{**r, "NETWR": -r["NETWR"] if r["VBTYP"] == "O" else r["NETWR"]} for r in rows["VBRK"]]     # a credit memo is stored without a sign
    got = _sums(signed, ("BUKRS", "WAERK"), "NETWR")
    assert t["invoiced"][("1000", "EUR")] - got.pop(("1000", "EUR")) == D(1800)     # planted: the billing document that was not posted is dropped
    assert got == {k: v for k, v in t["invoiced"].items() if k != ("1000", "EUR")}


def test_the_gold_views_of_the_portal_are_empty_with_the_wrong_link_and_whole_without(monkeypatch):
    rows = _gold("portal")
    assert {t: len(r) for t, r in rows.items()} == {"BestellPositionen": 15, "Bestellungen": 10, "CustomerHistory": 16, "Employees": 4}
    live = [r for r in rows["Bestellungen"] if not r["IstGeloescht"]]
    assert _sums(live, ("Waehrung",), "Betrag") == Z.truth()["portal_ordered"]
    _off(monkeypatch)
    assert {t: len(r) for t, r in _gold("portal").items() if t != "CustomerHistory"} == {"BestellPositionen": 0, "Bestellungen": 0, "Employees": 0}


def test_the_won_opportunities_add_up_without_the_deleted_one():
    won = [r for r in _gold("crm")["opportunity"] if r["statecode"] == 1]
    t = Z.truth()["won"]
    assert _sums([r for r in won if not r["IsDelete"]], ("transactioncurrency_isocurrencycode",), "actualvalue") == t
    assert _sums(won, ("transactioncurrency_isocurrencycode",), "actualvalue")["EUR"] == t["EUR"] + 9999


# the sums of the known answer that the report draft draws: (table, column), and what splits its table
DRAWN = {"sap": {("VBAK", "NETWR"), ("VBRK", "NETWR"), ("EKPO", "NETWR")}, "crm": {("opportunity", "actualvalue")},
         "portal": {("Bestellungen", "Betrag")}}


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_report_draft_draws_the_known_sums(monkeypatch, state):
    from fabric_backend import model_compare, report
    if state == "on":
        monkeypatch.setenv("KRUSGRAPH_REPORT_AMOUNTS", "1")
    for sc, want in DRAWN.items():
        d = semantic_model.draft(_plan((sc,)), dict(workspace_id="w", item_id="l", item_name="zulu_lh", item_kind="Lakehouse", schema=sc,
                                                    schemas_enabled=True), "m")
        page = report.definition_parts(model_compare.from_tmdl(d["parts"]), "00000000-0000-0000-0000-0000000000aa", model_name="m",
                                       created="27 December 2026")
        cards = [v["fields"][0] for v in page["visuals"] if v["type"] == "card"]
        assert {(t, c) for t, c in want if any(x.startswith(f"{t}[Total {c}") for x in cards)} == (want if state == "on" else set()), sc
        fields = [f for v in page["visuals"] for f in v.get("fields") or []]
        assert not any("priceperunit" in f or "PEINH" in f for f in fields)
        if state == "on" and sc != "sap":                    # the deleted rows are a column of the table, not hidden in a total
            assert ("Bestellungen[IstGeloescht]" if sc == "portal" else "opportunity[IsDelete]") in fields


def test_the_personal_columns_against_the_known_list():
    got = {}
    for sc in Z.SCHEMAS:
        s, _ = Z.sqlite((sc,))
        found = {f"{x['table']}.{x['column']}" for x in privacy.findings(privacy.personal_columns(s))}
        got[sc] = Z.score(found, Z.PERSONAL[sc], Z.PERSONAL_EITHER.get(sc, set()))
    assert [g["false"] for g in got.values()] == [0, 0, 0] and got["crm"]["missed"] == 0
    assert got["sap"]["missed"] <= 4 and got["portal"]["missed"] <= 1            # user names in SAP, and Ansprechpartner


def test_the_ten_planted_errors_are_found_and_nothing_else(monkeypatch):
    """The list in ERRORS against what validate_plan answers over the three systems in one call."""
    from fabric_backend import server as S
    Z.install(monkeypatch)
    out = json.loads(S.validate_plan(MS.WORKSPACE, MS.LAKEHOUSE, Z.SCHEMA, max_items=200))
    matches = [m["line"] + " " + " ".join(m.get("warnings", [])) for m in out["same_across_systems"]["matches"]]
    checks = {(f["rule"], f["table"]): f["found"] for f in out["row_checks"]["findings"]}
    found = set()
    if any("more than one sap.KNA1 row: never joined" in m and "official identifier" in m for m in matches):
        found.add("duplicate_customer")
    if any("6 of 7 portal products found in SAP" in m for m in matches):
        found.add("unknown_material")
    broken = {(r["source"], r["target"]) for r in out["attention"]["relationships"] if r.get("orphans")}
    assert len(out["attention"]["relationships"]) == 8 and ("portal.Employees", "portal.Categories") not in broken
    if ("sap.VBAK", "sap.TVKO") in broken:
        found.add("test_client_row")
    if ("sap.VBRK", "sap.BKPF") in broken:
        found.add("billing_not_posted")
    if ("portal.BestellPositionen", "portal.Bestellungen") in broken:
        found.add("orphan_order_line")
    if checks.get(("RC1", "crm.opportunity")) == 1:
        found.add("deleted_won_opportunity")
    if checks.get(("RC2", "portal.CustomerHistory")) == 1:
        found.add("two_current_rows")
    for name, check in {"wrong_currency": ("RC3", "sap.VBRK"), "duplicate_supplier_invoice": ("RC4", "sap.RBKP"),
                        "unbalanced_document": ("RC5", "sap.BSEG")}.items():       # GOLDSUM1
        if checks.get(check) == 1:
            found.add(name)
    assert set(Z.ERRORS) == found
    # the two other marks are true too: a customer and an order that the portal itself deleted
    assert set(checks) == {("RC1", "crm.opportunity"), ("RC2", "portal.CustomerHistory"), ("RC1", "portal.Kunden"), ("RC1", "portal.Bestellungen"),
                           ("RC3", "sap.VBRK"), ("RC4", "sap.RBKP"), ("RC5", "sap.BSEG")}


def test_the_first_companys_links_are_the_same_with_the_new_switches_on(monkeypatch):
    for name in O.SWITCHES:
        monkeypatch.setenv(name, "1")

    def links():
        s, ex = O.sqlite()
        return {r.key for r in infer.plan(s, execute=ex, profile=True).relationships}
    on = links()
    _off(monkeypatch)
    assert on == links() and len(on) == 28


# ------------------------------------------------------------------------------------------------ one test per defect
def _db(tables: dict, schema: str = "app"):
    """(Schema, execute) over {table: ({column: type}, rows)} in SQLite; the statements are kept on execute.seen."""
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
    info = []
    for t, (cols, rows) in tables.items():
        con.execute(f"CREATE TABLE [{schema}].[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO [{schema}].[{t}] VALUES ({', '.join('?' * len(cols))})", rows)
        info += [(schema, t, c, k, i) for i, (c, k) in enumerate(cols.items(), 1)]
    from fabric_backend.dialects import sqlite_sql

    def execute(sql):
        execute.seen.append(sql)
        return [dict(r) for r in con.execute(sqlite_sql(sql))]
    execute.seen = []
    return Schema.from_information_schema(info, schema=schema), execute


def _links(p):
    return {f"{r.source}.{'+'.join(r.source_cols)} > {r.target}" for r in p.relationships}


def _versions(number):
    return {"Policies": ({"PolicyNo": number, "Name": "nvarchar"}, [(900 + i if number == "int" else f"P{i}", f"n{i}") for i in range(1, 6)]),
            "PolicyVersions": ({"PolicyKey": "int", "Terms": "nvarchar", "PolicyNo": number},
                               [(i, "x", 901 + i % 5 if number == "int" else f"P{1 + i % 5}") for i in range(1, 9)])}


@pytest.mark.parametrize("number", ("nvarchar", "int"))
def test_a_key_the_rows_gave_is_no_reference(monkeypatch, number):
    """Default behaviour, no switch. PolicyKey is the version table's own row number (K6), and was read as `the policy's key` (R1)."""
    _off(monkeypatch)
    s, ex = _db(_versions(number))
    p = infer.plan(s, execute=ex, profile=True)
    assert p.keys["PolicyVersions"] == (["PolicyKey"], "K6") and _links(p) == {"PolicyVersions.PolicyNo > Policies"}
    assert [x["source_cols"] for x in p.proposed if x.get("kind") == "not in the rows"] == [["PolicyKey"]]
    assert "PolicyVersions.PolicyKey > Policies" in _links(infer.plan(s))           # by names alone nothing says it is the key


def test_a_table_that_extends_another_keeps_its_link(monkeypatch):
    _off(monkeypatch)
    s, ex = _db({"Vendors": ({"VendorNo": "int", "Name": "nvarchar"}, [(i, f"n{i}") for i in range(1, 6)]),
                 "BankDetails": ({"VendorNo": "int", "Iban": "nvarchar"}, [(i, "x") for i in range(1, 4)])})
    p = infer.plan(s, execute=ex, profile=True)
    assert p.keys["BankDetails"] == (["VendorNo"], "K6") and "BankDetails.VendorNo > Vendors" in _links(p)


STAFF = {
    "Staff": ({"StaffId": "int", "ManagerId": "int", "GradeId": "int"}, [(1, None, 40), (2, 1, 50), (3, 1, 40), (4, 2, 60)]),
    "Grades": ({"GradeId": "int", "Label": "nvarchar"}, [(1, "a"), (2, "b"), (3, "c")]),
    "Regions": ({"RegionId": "int", "ParentRegionId": "int", "Label": "nvarchar"}, [(1, None, "a"), (2, 1, "b"), (3, 1, "c"), (4, 2, "d")]),
    "Shipments": ({"ShipmentId": "int", "RegionId": "int", "LoadDayKey": "int", "UnloadDayKey": "int"},
                  [(i, 1 + i % 4, 20270100 + i, 20270101 + i) for i in range(1, 9)]),
    "Periods": ({"DayKey": "int", "Label": "nvarchar"}, [(20270100 + i, "d") for i in range(1, 12)]),
}


def test_a_link_by_name_with_none_of_its_values_found_is_a_proposal(monkeypatch):
    s, ex = _db(STAFF)
    p = infer.plan(s, execute=ex, profile=True)
    assert "Staff.GradeId > Grades" not in _links(p)
    e = next(x for x in p.proposed if x["source_cols"] == ["GradeId"])
    assert e["confirmed"] == {"source": "Staff", "source_cols": ["GradeId"], "target": "Grades", "target_cols": ["GradeId"]}
    assert "Staff.GradeId > Grades" in _links(infer.plan(s, confirmed=[e["confirmed"]], execute=ex, profile=True))
    _off(monkeypatch)
    assert "Staff.GradeId > Grades" in _links(infer.plan(s, execute=ex, profile=True))


@pytest.mark.parametrize("grades", ([], [(40, "a")]), ids=("an empty target", "one value found"))
def test_an_empty_target_or_one_value_found_leaves_the_link(grades):
    s, ex = _db({**STAFF, "Grades": (STAFF["Grades"][0], grades)})
    assert "Staff.GradeId > Grades" in _links(infer.plan(s, execute=ex, profile=True))


def test_the_links_are_counted_when_the_profile_has_used_its_statements(monkeypatch):
    """Over several schemas the keys take every statement of the profile; the wrong link was then in every draft again."""
    s, ex = _db(STAFF)
    p = infer.plan(s, execute=ex, profile=True, profile_queries=3)
    assert "Staff.GradeId > Grades" not in _links(p) and "links_not_counted" not in p.profile
    monkeypatch.setattr(link_check, "LINK_STATEMENTS", 0)
    p = infer.plan(s, execute=ex, profile=True, profile_queries=3)
    assert "Staff.GradeId > Grades" in _links(p) and p.profile["links_not_counted"] > 0


def test_a_role_before_the_keys_name_and_a_row_of_the_same_table(monkeypatch):
    s, ex = _db(STAFF)
    by_name = {"Regions.ParentRegionId > Regions", "Staff.ManagerId > Staff"}
    dates = {"Shipments.LoadDayKey > Periods", "Shipments.UnloadDayKey > Periods"}
    assert by_name <= _links(infer.plan(s)) and not dates & _links(infer.plan(s))    # Periods has no key by name
    p = infer.plan(s, execute=ex, profile=True)
    assert by_name | dates <= _links(p)
    assert next(r.note for r in p.relationships if r.source_cols == ["LoadDayKey"]).endswith("8 of 8 value(s) are there")
    _off(monkeypatch)
    assert not (by_name | dates) & _links(infer.plan(s, execute=ex, profile=True))


def test_a_role_link_needs_the_same_kind_of_type_and_one_target():
    s = Schema.from_information_schema([("a", "Regions", "RegionId", "int", 1), ("a", "Regions", "ParentRegionId", "nvarchar", 2),
                                        ("a", "Machines", "MachineId", "int", 1), ("a", "Machines", "ManagerId", "int", 2)], schema="a")
    assert _links(infer.plan(s)) == set()                             # text against a number; a machine has no manager in Machines


def _two(own: dict):
    data = {"sap": Z.data(("sap",))["sap"], "shop": own}
    from fabric_backend import multi_system_demo
    return multi_system_demo.sqlite(data=data)


def _customers(n=11):
    return (["ClientId", "CustomerName", "Momsregnr", "SapKund"], ["bigint", "string", "string", "bigint"],
            [(i, f"c{i}", Z.vat(i, "DE"), 10000 + i) for i in range(1, n)])


def test_the_customer_table_of_an_unknown_database_takes_part(monkeypatch):
    s, ex = _two({"dim_customer": (["CustomerId", *_customers()[0][1:]], *_customers()[1:]),
                  "Deals": (["DealId", "CustomerId", "Total"], ["bigint", "bigint", "decimal(15,2)"], [(1, 1, D(5)), (2, 1, D(7))])})
    side = X.sides(s)["shop"]
    assert (side["table"], side["key"], side["name"][1]) == ("shop.dim_customer", ["CustomerId"], "CustomerName")
    assert [f["table"] for f in side["facts"]] == ["shop.Deals"]
    got = {c["id"]: c["rule"] for c in X.candidates(s)}
    assert got["match:shop.dim_customer.SapKund>sap.KNA1.KUNNR"] == "M0"
    assert "M1" in got.values() and "shop customers found in SAP" in X.line(X.count(s, ex)["candidates"][0])
    _off(monkeypatch, "KRUSGRAPH_OWN_MASTERS")
    assert set(X.sides(s)) == {"sap"} and X.candidates(s) == []


def test_two_customer_tables_or_a_history_give_no_master():
    a = (["CustomerId", *_customers()[0][1:]], *_customers()[1:])
    s, _ = _two({"Customers": a, "Kunden": a})
    assert "shop" not in X.sides(s)
    s, _ = _two({"Customers": (["CustomerId", "Name", "ValidFrom"], ["bigint", "string", "string"], [(1, "a", "x")])})
    assert "shop" not in X.sides(s)
    assert own_masters.names_the_record({"sap", "kreditor"}, "supplier") and not own_masters.names_the_record({"sap", "ort"}, "supplier")


def test_the_row_checks_count_marks_and_two_current_rows(monkeypatch):
    tables = {"Persons": ({"PersonId": "int", "Name": "nvarchar"}, [(i, "x") for i in range(1, 5)]),
              "PersonHistory": ({"RowNo": "int", "PersonId": "int", "Valid_From": "date", "is_current": "bit"},
                                [(1, 1, "2026-01-01", 1), (2, 1, "2027-01-01", 1), (3, 2, "2026-01-01", 0), (4, 2, "2027-01-01", 1)]),
              "Claims": ({"ClaimId": "int", "PersonId": "int", "Amount": "decimal(9,2)", "is_deleted": "nvarchar"},
                         [(1, 1, 5, "true"), (2, 2, 6, "false"), (3, 2, 7, None)])}
    s, ex = _db(tables)
    p = infer.plan(s, execute=ex, profile=True)
    r = row_checks.check(p, ex)
    assert [(f["rule"], f["table"], f["found"]) for f in r["findings"]] == [("RC2", "PersonHistory", 1), ("RC1", "Claims", 1)]
    assert "a sum of Amount" in r["findings"][1]["what"] and r["clean"] == 0
    assert row_checks.check(p, ex, {"Persons"}) is None
    assert "AS STRING" in row_checks.deleted_sql("a", "b", "c", DATABRICKS) and "NVARCHAR" in row_checks.deleted_sql("a", "b", "c", TSQL)

    def fails(sql):
        raise RuntimeError("no")
    assert len(row_checks.check(p, fails)["not_counted"]) == 2
    _off(monkeypatch)
    assert row_checks.check(p, ex) is None


def _columns(table, cols):
    return Schema.from_information_schema([("a", table, c, k, i) for i, (c, k) in enumerate(cols.items(), 1)], schema="a")


def test_a_question_that_writes_the_column_as_two_words_sums_that_column(monkeypatch):
    s = _columns("deals", {"dealid": "int", "region": "nvarchar", "plannedcost": "decimal(9,2)", "finalcost": "decimal(9,2)", "currency": "nvarchar"})
    p = infer.plan(s)
    a = answers.draft(p, "total final cost per region", ["deals"])
    assert "SUM(t0.[finalcost])" in a["tsql"] and "plannedcost" not in a["tsql"]
    assert any("may add several currencies" in x and "deals.currency" in x for x in a["assumptions"])
    assert not any("currencies" in x for x in answers.draft(p, "total final cost per currency", ["deals"])["assumptions"])
    _off(monkeypatch)
    assert not any("currencies" in x for x in answers.draft(p, "total final cost per region", ["deals"])["assumptions"])


def test_a_value_is_the_amount_and_not_the_unit_price_beside_it():
    s = _columns("sales", {"salesid": "int", "region": "nvarchar", "unit_price": "decimal(9,2)", "line_amount": "decimal(9,2)"})
    assert "SUM(t0.[line_amount])" in answers.draft(infer.plan(s), "total value per region", ["sales"])["tsql"]


def test_a_flag_a_version_and_a_code_are_no_sums():
    no = ("IsDelete", "is_open", "HasStock", "versionnumber", "statecode", "ordernumber")
    assert [c for c in no if semantic_model.summarize_by(c, "bigint", False) != "none"] == []
    yes = ("IstMenge", "issued", "hashrate", "amount", "PAID", "quantity")
    assert [c for c in yes if semantic_model.summarize_by(c, "decimal(9,2)", False) != "sum"] == []


def test_german_amounts_prices_and_currencies_are_read():
    assert amounts.looks_like_amount("Gesamtbetrag") and amounts.looks_like_amount("Umsatz") and amounts.is_unit_price("Stueckpreis")
    assert amounts.is_currency_column("Waehrung") and amounts.is_currency_column("Belegwährung") is False
    assert not amounts.is_unit_price("Gesamtbetrag")


def test_a_price_per_unit_is_no_amount_whichever_word_comes_last():
    assert all(amounts.is_unit_price(c) for c in ("price_per_piece", "PricePerHour", "PEINH", "unit_price"))
    assert not any(amounts.is_unit_price(c) for c in ("total_price", "extendedamount", "person_count"))


def test_the_switches_are_off_by_default(monkeypatch):
    _off(monkeypatch)
    assert not (link_check.on() or own_masters.on() or row_checks.on())


def test_the_fixture_says_it_is_synthetic():
    assert "invented" in Z.__doc__ and len(Z.ERRORS) == 10
    assert {k: Z.truth()[k] for k in Z.TOTALS} == Z.TOTALS
