"""MLC through the workload API (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): Check counts the links between the
four systems of tests/fixtures/multi_system.py on the one connection, the review file keeps them as `matches`, Decide
accepts only what holds, and the build's dry run has a shared Customer only after Accept.

Nothing is written: the fixture fails any POST, PATCH, PUT or DELETE.
"""
from __future__ import annotations

import json

import pytest
from fixtures import multi_system as F
from test_workload_api import api, keys  # noqa: F401  (fixtures)

from fabric_backend import cross_match as X
from fabric_backend import workload_api as W

BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
M2 = "match:d365.account.accountnumber>m3.OCUSMA.CUNO"
NAME = "match:d365.account.name~sfdc.Account.Name"
FINDING = "match:d365.account.new_vatnumber>m3.OCUSMA.VRNO"


@pytest.fixture(autouse=True)
def _nothing_written(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    yield
    assert F.WRITES == []


def _checked(monkeypatch, max_items: int = 200) -> tuple[dict, object]:
    ws = F.install(monkeypatch)
    rv = W.run_review(W.review_request(BASE))
    assert "matches" not in rv["review"]                     # the review alone counts nothing
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": max_items}))
    return c, ws


def test_check_counts_the_matches_on_the_one_connection_counts_only(monkeypatch):
    c, ws = _checked(monkeypatch)
    m = c["matches"]
    assert m["summary"]["systems"] == 4 and m["summary"]["line"] == ("4 systems with customers. 4 links to accept, "
                                                                     "9 findings, 9 for review.")
    assert m["wording"] == X.WORDING
    assert sorted(m["accept"]) == sorted([M2, "match:sfdc.Account.M3_Customer_No__c>m3.OCUSMA.CUNO",
                                          "match:sfdc.Account.AccountNumber>ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER",
                                          "match:sfdc.Account.VAT_Number__c>ebs.HZ_PARTIES.TAX_REFERENCE"])
    check = ws.connections[-1]                               # the Check's one connection: the rows and the matches
    assert sum("SELECT (SELECT" in q for q in check.queries) == m["summary"]["counted"] + 3   # three dropped one way
    assert all(it["review"] == "proposed" and it["type"] == "match" for it in m["items"])
    assert c["review"]["matches"] == m["items"] and "shared" not in c["review"]
    text = json.dumps(m)
    for value in ("0000100100", "SE556000000001", "alphatools.example", "Alpha Tools"):   # no row value in the answer
        assert value not in text


def test_the_match_queries_count_towards_max_items(monkeypatch):
    c, _ = _checked(monkeypatch, max_items=1)
    assert c["matches"]["summary"]["counted"] == 0
    assert all(it["offer"] == "not_counted" for it in c["matches"]["items"])


def test_decide_accepts_only_what_holds_and_the_shared_customer_follows(monkeypatch):
    c, _ = _checked(monkeypatch)
    for bad in (NAME, FINDING):
        with pytest.raises(W.BadRequest, match="cannot be accepted"):
            W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": bad, "review": "accepted"}]}))
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"],
                                        "decisions": [{"item": M2, "review": "accepted", "reason": "same customer number"},
                                                      {"item": FINDING, "review": "rejected", "reason": "keep apart"}]}))
    r = rv["review"]
    got = {m["id"]: m["review"] for m in r["matches"]}
    assert got[M2] == "accepted" and got[FINDING] == "rejected"
    assert r["shared"]["systems"] == ["d365", "m3"] and r["shared"]["links"] == [M2]
    # the next Check keeps the decision while the rows still hold it
    again = W.run_check(W.check_request({**BASE, "review": r, "max_items": 200}))
    assert {m["id"]: m["review"] for m in again["review"]["matches"]}[M2] == "accepted"
    assert again["matches"]["shared"]["links"] == [M2]


def test_a_tap_before_any_check_is_refused(monkeypatch):
    F.install(monkeypatch)
    rv = W.run_review(W.review_request(BASE))
    with pytest.raises(W.BadRequest, match="Check against the rows first"):
        W.run_review(W.review_request({**BASE, "previous": rv["review"], "decisions": [{"item": M2, "review": "accepted"}]}))


def test_the_dry_run_has_a_shared_customer_only_after_accept(monkeypatch):
    c, _ = _checked(monkeypatch)
    outs = [{"kind": "gold_views", "name": "mlc_gold"}]
    before = W.run_build_many(W.build_request({**BASE, "review": c["review"], "outputs": outs, "dry_run": True}))
    assert before["shared_customer"]["shared"] is None
    assert before["shared_customer"]["line"] == "Each system is built apart: no link between them is accepted (4 can be accepted in Decide)."
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": M2, "review": "accepted"}]}))
    after = W.run_build_many(W.build_request({**BASE, "review": rv["review"], "outputs": outs, "dry_run": True}))
    sc = after["shared_customer"]
    assert sc["shared"]["systems"] == ["d365", "m3"]
    assert sc["builds"] == ["gold.xref_customer", "gold.dim_customer", "gold.fact_d365_salesorder", "gold.fact_d365_salesorderdetail",
                            "gold.fact_m3_oohead", "gold.fact_m3_ooline"]               # MLC2: the order lines too
    assert "'sfdc'" not in sc["gold_sql"]["xref_customer"] and "'ebs'" not in sc["gold_sql"]["xref_customer"]
    assert "source_system" in sc["gold_sql"]["dim_customer"] and sc["ontology"]["binding"] == "gold.dim_customer"
    assert sc["create"].startswith("Create builds the shared customer") and sc["builds_shared"] is True   # MLC2
    assert sc["survivorship"]["rule"] == "first system in schema order"


def test_one_schema_has_no_matches(monkeypatch):
    F.install(monkeypatch)
    rv = W.run_review(W.review_request({**BASE, "schema": "m3"}))
    c = W.run_check(W.check_request({**BASE, "schema": "m3", "review": rv["review"], "max_items": 200}))
    assert "matches" not in c and "matches" not in c["review"]


# ------------------------------------------------------------------------------------------------ the demo notebook

def test_load_the_multi_system_demo_is_a_dry_run_first_then_one_notebook_never_run(api):
    import base64

    import golden_support as gs
    from test_workload_api import SRC, _post, _writes, tok
    client, fake, _, priv = api
    body = {**SRC, "source": gs.LH}
    fake.calls.clear()
    dry = _post(client, "/multi-demo", body, tok(priv)).json()
    assert dry["would"] == "create" and dry["runs"] is False and dry["confirm"].startswith("msysdemo-")
    assert dry["schemas"] == ["d365", "sfdc", "m3", "ebs"] and "does not run it" in dry["words"]
    assert "independent" in dry["trademarks"]
    assert _writes(fake) == [] and not fake.created
    no = _post(client, "/multi-demo", {**body, "dry_run": False, "confirm": "msysdemo-0"}, tok(priv)).json()
    assert no["kind"] == "not_allowed" and not fake.created
    out = _post(client, "/multi-demo", {**body, "dry_run": False, "confirm": dry["confirm"]}, tok(priv)).json()
    assert out["would"] == "created" and out["created"]["output"] == "multi_system_demo"
    assert [c["route"] for c in fake.created] == ["notebooks"]
    src = base64.b64decode(fake.created[0]["body"]["definition"]["parts"][0]["payload"]).decode()
    assert "DRY_RUN = True" in src and "REFUSED" in src and "_truth_not_written" in src
    assert "nothing was run" in out["note"].lower()
