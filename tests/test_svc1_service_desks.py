"""2026-12-27, round SVC1: Zendesk and ServiceNow as sources (fabric_backend/service_desks.py), behind
KRUSGRAPH_SERVICE_DESKS, off by default.

The gate: ServiceNow's table fields could not be read from a public page, so ServiceNow has a source card only. Zendesk
has a card, a pack, a customer master whose organizations.external_id is rule M0 (declared), and, with
KRUSGRAPH_CROSS_PRODUCTS (XDP1) on too, tickets as case facts under customer_key in Customer 360. Tested on the demo's
`zendesk` schema (multi_system_demo.tables(schemas=SERVICE): made-up companies, `.example` domains). The known answer:
10 of 20 organizations carry M3's customer number in external_id, all 10 are found in M3 (offered for Accept), 3 of 10
in Dynamics 365, Salesforce and E-Business Suite each (findings); organization 95, Kilo Tools AB, has the name of a
different company (Kilo Tools Oy, an M3 customer) and is never joined to it; 3 of 63 tickets have no organization and
are under no customer, so Customer 360 counts 60.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import card_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import cross_products as P
from fabric_backend import infer
from fabric_backend import ingest_plan as I
from fabric_backend import multi_system_demo as demo
from fabric_backend import privacy, sap_pack
from fabric_backend import service_desks as SD
from fabric_backend.schema import Column, Schema, Table

M0_M3 = "match:zendesk.organizations.external_id>m3.OCUSMA.CUNO"
TRAP_NAME, TRAP_OTHER = "Kilo Tools AB", "KILO TOOLS OY"


def _lite(sql: str) -> str:                  # as tests/test_xdp1_cross_products.py runs the gold in SQLite
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    sql = sql.replace("DECIMAL(38, 2)", "REAL")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _counted():
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.SERVICE))
    r = X.count(s, ex)
    return s, ex, X.merge([X.card(c) for c in r["candidates"]], None)


def _built(skip: tuple[str, ...] = ()):
    """The demo with the zendesk schema in SQLite: every offered customer link accepted (but `skip`), the shared
    customer and, with XDP1's switch on, Customer 360 built."""
    s, ex, items = _counted()
    want = [m["id"] for m in items if m["offer"] == "accept" and m["id"] not in skip]
    matches = X.decide(items, [{"item": i, "review": "accepted"} for i in want])
    sc = X.build_spec(X.accepted(matches), s)
    spec = P.build_spec(sc, None, s) if P.on() else None
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for _, sql in sc["statements"] + (spec or {}).get("statements", []):
        con.execute(_lite(sql))
    return s, con, items, sc, spec


@pytest.fixture()
def off(monkeypatch):
    monkeypatch.delenv(SD.SWITCH, raising=False)


@pytest.fixture()
def on(monkeypatch):
    monkeypatch.setenv(SD.SWITCH, "1")


@pytest.fixture()
def both(monkeypatch):
    monkeypatch.setenv(SD.SWITCH, "1")
    monkeypatch.setenv(P.SWITCH, "1")


# ------------------------------------------------------------------------------------------------ off: as before
def test_off_nothing_is_added(off, monkeypatch):
    assert SD.on() is False and SD.cards() == {} and SD.packs() == {}
    assert "zendesk" not in I.cards() and "servicenow" not in I.cards()
    assert "zendesk" not in sap_pack.available()
    assert CM.masters() is X.MASTERS
    monkeypatch.setenv(P.SWITCH, "1")                                    # XDP1 on alone: its masters, no Zendesk
    assert all(m["system"] != SD.SYSTEM for m in CM.masters())
    monkeypatch.setenv(CM.FLAG, "1")
    assert all(m["system"] != SD.SYSTEM for m in CM.masters())
    assert demo.tables() == demo.tables(schemas=demo.SCHEMAS)
    s, _ = demo.sqlite(data=demo.tables(schemas=demo.SERVICE))
    assert "zendesk" not in X.sides(s)                                   # the tables are there, Zendesk is not read
    assert not any("zendesk" in c["id"] for c in X.candidates(s))


def test_off_a_zendesk_schema_is_no_pack(off):
    s, _ = demo.sqlite(data=demo.tables(schemas=("zendesk",)))
    assert sap_pack.match_any(s) is None
    p = infer.plan(s)
    assert p.pack is None


# ------------------------------------------------------------------------------------------------ the cards
def test_the_cards_are_sound_and_servicenow_is_a_card_only(on):
    cs = I.cards()
    assert {"zendesk", "servicenow"} <= set(cs) and I.problems() == []
    zd, sn = cs["zendesk"], cs["servicenow"]
    assert [r["rule"] for r in zd["routes"]] == ["I6"] and [r["rule"] for r in sn["routes"]] == ["I5"]
    for c in (zd, sn):
        for f in c["facts"].values():
            assert f["read"] != "learn" or f["url"].startswith("https://learn.microsoft.com/")
    assert "(Beta)" in zd["facts"]["zd_dataflow"]["says"] and "General availability" in zd["facts"]["zd_dataflow"]["says"]
    assert sn["fields_read"] is False and sn["facts"]["sn_not_read"]["unverified"] is True
    assert "match" not in sn and sn["pack"] is None                      # the gate: no master, no pack
    assert all(f["unverified"] for k, f in zd["facts"].items() if k != "zd_dataflow")
    assert all(m["system"] != "ServiceNow" for m in CM.masters())


def test_the_ingest_plan_names_both_routes_and_m0(on):
    p = I.build("cases per customer", systems=["zendesk", "servicenow", "business_central"])
    by = {s["id"]: s for s in p["systems"]}
    assert by["zendesk"]["route"]["route"] == "dataflow" and by["servicenow"]["route"]["route"] == "copy_job"
    assert by["zendesk"]["card"] == "sources/service/zendesk.json"
    assert "actual value" in json.dumps(by["servicenow"]["route"]["first"])
    cs = p["cross_system"]
    assert cs["without_a_customer_master"] == ["ServiceNow"]
    assert [x["rule"] for x in cs["candidates"] if x["from"].startswith("Zendesk")] == ["M0", "M5"]
    assert all("Zendesk: organizations.id" not in x["to"] for x in cs["candidates"])   # the row id is no number


# ------------------------------------------------------------------------------------------------ the pack
def test_the_pack_is_valid_and_lit_by_the_schema_name(on):
    jsonschema = pytest.importorskip("jsonschema")
    pack = json.loads((SD.PACKS / "zendesk" / "zendesk.json").read_text(encoding="utf-8"))
    jsonschema.validate(pack, json.loads((sap_pack.PACKS / "pack.schema.json").read_text(encoding="utf-8")))
    assert "zendesk" in sap_pack.available()
    s, _ = demo.sqlite(data=demo.tables(schemas=demo.SERVICE))
    p = infer.plan(s)
    assert p.pack["by_schema"]["zendesk"] == "zendesk"
    rels = {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols)) for r in p.relationships if r.source.startswith("zendesk.")}
    assert rels == {("zendesk.tickets", ("organization_id",), "zendesk.organizations", ("id",)),
                    ("zendesk.tickets", ("requester_id",), "zendesk.users", ("id",)),
                    ("zendesk.users", ("organization_id",), "zendesk.organizations", ("id",))}
    assert {t: k[0] for t, k in p.keys.items() if t.startswith("zendesk.")} == {
        "zendesk.organizations": ["id"], "zendesk.users": ["id"], "zendesk.tickets": ["id"]}
    one, _ = demo.sqlite(data=demo.tables(schemas=("zendesk",)))
    assert sap_pack.match_any(one).lit_by["rule"] == SD.SCHEMA_RULE


def test_ordinary_names_elsewhere_are_not_zendesk(on):
    t = lambda n, cols: Table(n, [Column(c, "bigint") for c in cols])
    s = Schema(schema="crm", tables={"tickets": t("tickets", ["id", "organization_id", "requester_id"]),
                                     "organizations": t("organizations", ["id", "name"]),
                                     "users": t("users", ["id", "organization_id"])})
    assert sap_pack.match_any(s) is None


# ------------------------------------------------------------------------------------------------ M0 via external_id
def test_m0_external_id_finds_the_erp_customer(on):
    _, _, items = _counted()
    z = {m["id"]: m for m in items if m["id"].startswith("match:zendesk.organizations.external_id>")}
    assert set(z) == {M0_M3, "match:zendesk.organizations.external_id>d365.account.accountnumber",
                      "match:zendesk.organizations.external_id>sfdc.Account.AccountNumber",
                      "match:zendesk.organizations.external_id>ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER"}
    k = z[M0_M3]["counts"]
    assert z[M0_M3]["rule"] == "M0" and z[M0_M3]["offer"] == "accept"
    assert (k["a_rows"], k["a_filled"], k["a_found"], k["one_to_one"], k["joined"]) == (20, 10, 10, 10, 10)
    for i, m in z.items():
        if i != M0_M3:
            assert m["offer"] == "finding" and (m["counts"]["a_filled"], m["counts"]["a_found"]) == (10, 3)


def test_the_name_trap_is_not_accepted(on):
    _, con, items, _, _ = _built()
    m5 = [m for m in items if m["rule"] == "M5" and "zendesk" in m["id"]]
    assert len(m5) == 4 and all(m["offer"] == "review" for m in m5)
    key = lambda system, name: con.execute("SELECT customer_key FROM gold.xref_customer WHERE source_system = ? AND "
                                           "customer_name = ?", (system, name)).fetchall()
    trap, other = key("zendesk", TRAP_NAME), key("m3", TRAP_OTHER)
    assert len(trap) == 1 and len(other) == 1 and trap != other         # same name, two customers
    assert key("zendesk", "Quebec Freight AB") == key("m3", "QUEBEC FREIGHT AB")   # external_id joined these


# ------------------------------------------------------------------------------------------------ Customer 360
def test_tickets_are_case_facts_in_customer_360(both):
    s, con, _, sc, spec = _built()
    assert sc["facts"]["fact_zendesk_tickets"]["table"] == "zendesk.tickets"
    assert con.execute("SELECT COUNT(*) FROM gold.fact_zendesk_tickets").fetchone()[0] == 63       # never repeated
    rows = con.execute("SELECT concept, SUM(documents), SUM(open_documents) FROM gold.customer_360 "
                       "WHERE source_table = 'zendesk.tickets' GROUP BY concept").fetchall()
    assert rows == [("case", 60, None)]                                  # open: status values not read
    x = next(x for x in spec["sources"] if x["table"] == "zendesk.tickets")
    assert x["concept"] == "case" and x["open"] is None and x["date"] == "created_at"
    said = " ".join(P.said(spec)["customer_360"])
    assert "Zendesk tickets (count; open not counted)" in said
    names = [m["name"] for m in P.measures(spec)]
    assert "Cases (Zendesk tickets)" in names and not any(n.startswith("Open cases (Zendesk") for n in names)
    for _, check in spec["checks"]:
        assert con.execute(_lite(check)).fetchone()[0] == 0


def test_a_ticket_without_an_organization_is_under_no_customer(both):
    _, con, _, _, _ = _built()
    assert con.execute("SELECT COUNT(*) FROM [zendesk].[tickets] WHERE organization_id IS NULL").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM gold.fact_zendesk_tickets WHERE customer_key IS NULL").fetchone()[0] == 3
    got = con.execute("SELECT SUM(documents) FROM gold.customer_360 WHERE source_table = 'zendesk.tickets'").fetchone()[0]
    assert got == 63 - 3


def test_no_accepted_zendesk_link_no_zendesk_facts(both):
    _, _, _, sc, spec = _built(skip=(M0_M3,))
    assert "fact_zendesk_tickets" not in sc["facts"]
    assert all(x["system"] != SD.SYSTEM for x in spec["sources"])


def test_without_xdp1_tickets_are_no_facts(on, monkeypatch):
    monkeypatch.delenv(P.SWITCH, raising=False)
    _, _, _, sc, spec = _built()
    assert spec is None and "fact_zendesk_tickets" not in sc["facts"]


# ------------------------------------------------------------------------------------------------ masking
def test_requester_names_and_emails_are_masked(both):
    s, _ = demo.sqlite(data=demo.tables(schemas=demo.SERVICE))
    f = privacy.personal_columns(s, ["zendesk.users", "zendesk.tickets", "zendesk.organizations"])
    assert {k: v["rule"] for k, v in f.items()} == {("zendesk.users", "name"): "P1", ("zendesk.users", "email"): "P2"}
    rows = [{"id": 420001, "name": "Requester 0001", "email": "requester0001@quebecfreight.example", "organization_id": 361000}]
    masked, cols = privacy.mask_rows("zendesk.users", rows, f)
    assert cols == ["name", "email"] and masked[0]["name"] == privacy.MASK and masked[0]["email"] == privacy.MASK
    assert masked[0]["organization_id"] == 361000
    pack = sap_pack.load("zendesk")
    assert pack["tables"]["USERS"]["personal"] == [{"column": "NAME", "rule": "P1"}, {"column": "EMAIL", "rule": "P2"}]
    _, _, _, sc, spec = _built()
    gold = " ".join(sql for _, sql in sc["statements"] + spec["statements"])
    assert "zendesk.users" not in gold and "requester" not in gold.lower()
