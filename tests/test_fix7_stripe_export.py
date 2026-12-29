"""Round FIX7 (29 December 2026): the Stripe pack over the names Stripe's own data export has. The rows are card3_demos' invented
ones; the documented names were read in docs.stripe.com/data/query-transactions on 29 December 2026."""
from decimal import Decimal as D

import pytest

from fabric_backend import card3_demos as demo, evidence, multi_system_demo, sap_pack, semantic_model as sm, source_cards3 as S
from fabric_backend.infer import plan as infer_plan
from tests.test_sys5_totals import INFO, Dax, _of, _short

DOCUMENTED = {"charges": {"customer": "customer_id"}, "refunds": {"charge": "charge_id", "balance_transaction": "balance_transaction_id"},
              "balance_transactions": {"source": "source_id"}}
REFERENCES = ("customer", "payment_intent", "balance_transaction", "charge", "invoice", "source", "latest_charge")


def _export(every: bool = True) -> dict:
    """The demo's rows with the export's names: the documented ones only, or every reference with _id (what the pages do not list)."""
    out = {}
    for name, (cols, kinds, rows) in demo.stripe().items():
        to = {r: f"{r}_id" for r in REFERENCES} if every else DOCUMENTED.get(name, {})
        out[{"payouts": "transfers"}.get(name, name)] = ([to.get(c, {"arrival_date": "date"}.get(c, c)) for c in cols], kinds, rows)
    cols, kinds, rows = out["balance_transactions"]
    at = cols.index("type")
    out["balance_transactions"] = ([*cols, "automatic_transfer_id"], [*kinds, "string"], [(*r, None if r[at] == "payout" else "po_0001") for r in rows])
    return out


def _plan(tables: dict):
    s, execute = multi_system_demo.sqlite(data={"stripe": tables})
    p = infer_plan(s)
    return p, evidence.validate(p, execute, 200)


def _links(p) -> set:
    return {(r.source, *r.source_cols, r.target) for r in p.relationships}


@pytest.fixture
def switch(monkeypatch):
    monkeypatch.delenv(S.FLAG, raising=False)
    return lambda: monkeypatch.setenv(S.FLAG, "1")


@pytest.mark.parametrize("every", [False, True], ids=["documented names", "every reference with _id"])
def test_no_link_is_lost_with_the_switch_on_and_every_one_holds(switch, every):
    off, _ = _plan(_export(every))
    switch()
    on, v = _plan(_export(every))
    assert _links(off) <= _links(on) and not any(r["orphans"] for r in v["relationships"])
    assert all(k["verdict"].startswith("unique in all") for k in v["keys"]) and on.pack["tables"]["transfers"] == "TRANSFERS"
    assert {("charges", "customer_id", "customers"), ("refunds", "charge_id", "charges"), ("refunds", "balance_transaction_id", "balance_transactions"),
            ("balance_transactions", "automatic_transfer_id", "transfers")} <= {(r.source, *r.source_cols, r.target) for r in on.relationships if r.rule == sap_pack.RULE}
    assert "PAYOUTS" not in on.pack["missing_tables"] and len(_links(on)) == (14 if every else 11)


def test_a_table_the_pack_does_not_have_is_linked_as_without_it(switch):
    more = {**_export(), "disputes": (["id", "charge_id"], ["string", "string"], [("dp_1", "ch_0002"), ("dp_2", "ch_0003")]),
            "prices": (["id", "product_id"], ["string", "string"], [("price_1", "prod_1")]), "products": (["id", "name"], ["string", "string"], [("prod_1", "Chair")])}
    off = _links(_plan(more)[0])
    switch()
    assert {("disputes", "charge_id", "charges"), ("prices", "product_id", "products")} <= off <= _links(_plan(more)[0])


def test_the_apis_names_give_what_they_gave(switch):
    switch()
    p, v = _plan(demo.stripe())
    assert len(p.relationships) == 11 and {r.rule for r in p.relationships} == {sap_pack.RULE} and not any(r["orphans"] for r in v["relationships"])
    assert p.pack["not_applied"] == [] and "TRANSFERS" not in p.pack["missing_tables"] and p.pack["variant_hint"] == ""


def test_transfers_beside_payouts_is_another_table(switch):
    """The API's own `transfers` are to connected accounts, and Stripe's database sync has both tables."""
    switch()
    p, _ = _plan({**demo.stripe(), "transfers": (["id", "amount", "currency", "destination"], ["string", "integer", "string", "string"], [("tr_1", 100, "sek", "acct_1")])})
    assert p.pack["tables"]["payouts"] == "PAYOUTS" and "transfers" not in p.pack["tables"]


def test_the_apis_name_is_read_where_both_are_there(switch):
    switch()
    t = demo.stripe()
    cols, kinds, rows = t["charges"]
    t["charges"] = (["customer_id", *cols], ["string", *kinds], [("other", *r) for r in rows])
    assert ("charges", "customer", "customers") in _links(_plan(t)[0])


@pytest.mark.parametrize("every", [False, True], ids=["documented names", "every reference with _id"])
def test_the_sums_are_the_answer_keys_on_the_exports_names(switch, every):
    switch()
    tables = _export(every)
    p, v = _plan(tables)
    measures = sm.draft(p, INFO, validation=v)["summary"]["measures"]
    dax = Dax({t: [dict(zip(cols, r)) for r in rows] for t, (cols, _, rows) in tables.items()},
              [(_short(r.source), r.source_cols, _short(r.target), r.target_cols) for r in p.relationships])
    asked = 0
    for s, table, column, where, want in demo.ANSWER:
        if s == "stripe":
            table = {"payouts": "transfers"}.get(table, table)
            assert dax.value(_of(measures, table, column)["expression"], table, where) == want, (table, column)
            asked += 1
    assert asked == 9
    payout = _of(measures, "transfers", "amount")
    assert dax.value(payout["expression"], "transfers", {"currency": "sek"}) == D("96308") and "connected accounts" in payout["why"]


def test_what_a_pack_file_may_say(switch):
    switch()
    p = sap_pack.load("stripe")
    assert p["name_rules"] is True and sap_pack.problems(p) == []
    p["tables"]["CHARGES"]["column_aliases"]["NO_SUCH"] = ["X"]
    p["tables"]["TRANSFERS"]["not_beside"] = "NOWHERE"
    assert len(sap_pack.problems(p)) == 2
