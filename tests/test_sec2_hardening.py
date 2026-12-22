"""Round SEC2 (22 December 2026): hardening found in a review of the recent changes. Invented names and values only.

1. propose.error_text (MS1): a value that holds a quote mark of its own, or runs past the first line, is not kept; an
   address, a name@host and what follows an equals sign are not kept.
2. document_links.bridge_select and cross_match.gold_sql: a schema, table or column name goes into a string literal
   through Dialect.literal, so a name with a quote mark cannot end the literal.
3. /app: the rate limits are per person, not per sign-in, and one person holds at most PERSON_SESSIONS sessions.
"""
from __future__ import annotations

import re
import sqlite3
import time

import pytest

from fabric_backend import propose
from fabric_backend.schema import Column, Schema, Table


def _schema() -> Schema:
    return Schema({"customers": Table("customers", [Column("KUNNR", "varchar"), Column("NAME1", "varchar")]),
                   "orders": Table("orders", [Column("VBELN", "varchar"), Column("KUNNR", "varchar")])}, "sap")


# ------------------------------------------------------------------ 1. the profile's error text ---------------------

@pytest.mark.parametrize("message, gone", [
    ("Conversion failed when converting the nvarchar value 'O'Malley' to data type int.", "Malley"),
    ("Conversion failed when converting the nvarchar value 'it's Alpha Seven' to data type int.", "Alpha"),
    ("Conversion failed when converting the nvarchar value '12 Example Street\nSampletown' to data type int.", "Example"),
    ('invalid input syntax for type integer: "Alpha "K" Seven"', "K"),
    ("near N'hidden text' in 'customers'", "hidden"),
    ("value 'KUNNR' hidden' x", "hidden"),
])
def test_a_value_with_a_quote_mark_of_its_own_is_not_kept(message, gone):
    text = propose.error_text(RuntimeError(message), _schema())
    assert gone not in text and "…" in text, text


@pytest.mark.parametrize("message, gone", [
    ("Login failed for user alex@example.com on the endpoint", "alex"),
    ("401 Client Error: Unauthorized for url: https://host.example.com/v1/ws?sig=abc123&key=k9", "abc123"),
    ("401 Client Error: Unauthorized for url: https://host.example.com/v1/ws?sig=abc123&key=k9", "k9"),
    ('Cannot open database "prod_db" requested by the login. password=Example2026!', "Example2026"),
    ("connection string: Server=tcp:srv01,1433;Uid = svc_reader;", "svc_reader"),
])
def test_an_address_a_mailbox_and_an_assigned_value_are_not_kept(message, gone):
    assert gone not in propose.error_text(RuntimeError(message), _schema())


def test_the_plans_own_names_and_plain_words_stay():
    s = _schema()
    assert propose.error_text(RuntimeError("Invalid column name 'KUNNR' in 'sap.customers'."), s) == \
        "Invalid column name 'KUNNR' in 'sap.customers'."
    assert propose.error_text(RuntimeError("Table doesn't exist: 'customers'"), s) == "Table doesn't exist: 'customers'"
    assert propose.error_text(sqlite3.OperationalError("no such table: sap.sap.customers"), s) == "no such table: sap.sap.customers"
    assert propose.error_text(RuntimeError("Conversion failed when converting the varchar value 'Alpha 7' to data type int."), s) == \
        "Conversion failed when converting the varchar value '…' to data type int."
    assert propose.error_text(RuntimeError("Incorrect syntax near 'x'. It's the column's type"), s) == \
        "Incorrect syntax near '…'. It's the column's type"


# ------------------------------------------------------------------ 2. names as string literals ---------------------

def _lite(sql: str) -> str:
    """The gold notebook's Spark SQL on SQLite, as tests/test_dl1_document_links.py runs it."""
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _accepted_link():
    from fabric_backend import document_links as L, multi_system_demo as demo
    s, ex = demo.sqlite()
    r = L.count(s, ex)
    items = L.merge([L.card(c) for c in r["candidates"]], None)
    one = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
    return ex, L.accepted(L.decide(items, [{"item": one, "review": "accepted", "reason": "the integration writes it"}]))[0]


def test_a_quote_mark_in_a_links_text_stays_inside_the_bridges_literal():
    """A link's rule, schema, table and column travel with the review file; each is text in the bridge, never SQL."""
    from fabric_backend import document_links as L
    ex, link = _accepted_link()
    odd = {**link, "rule": "D1' AS link_rule, 'planted' AS matched_on --"}
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute(_lite(L.bridge_sql(odd, name="link_odd")))
    rules, matched = zip(*con.execute("SELECT DISTINCT link_rule, matched_on FROM gold.link_odd").fetchall())
    assert set(matched) == {"sfdc.Order.OrderReferenceNumber = m3.OOHEAD.ORNO"}          # the bridge's own, not the planted one
    assert set(rules) == {"D1’ AS link_rule, ’planted’ AS matched_on --"}               # the text, as text
    for side, field in (("from", "schema"), ("from", "table"), ("to", "schema"), ("to", "table"), ("from", "column"), ("to", "column")):
        sql = L.bridge_select({**link, side: {**link[side], field: link[side][field] + "' zzmark\\"}})
        outside = re.sub(r"'[^']*'", "", re.sub(r"`(?:[^`]|``)*`", "", sql))        # without identifiers and literals
        assert "zzmark" not in outside, (side, field)


def test_an_ordinary_bridge_is_written_as_before():
    from fabric_backend import document_links as L
    _, link = _accepted_link()
    sql = L.bridge_select(link)
    assert "'sfdc' AS from_system, 'sfdc.Order' AS from_table" in sql and "'D1' AS link_rule" in sql
    assert "'sfdc.Order.OrderReferenceNumber = m3.OOHEAD.ORNO' AS matched_on" in sql


def test_the_shared_customers_system_names_are_literals_too():
    from fabric_backend import cross_match as X
    assert X._node("sap", "k") == "CONCAT('sap:', k)"                       # as before
    assert X._node("o'x\\", "k") == "CONCAT('o’x:', k)"
    assert X._lit("a' OR '1'='1") == "'a’ OR ’1’=’1'"


def test_the_combined_customers_names_are_literals_too():
    from fabric_backend import combine as C, infer
    s = Schema({"sap.KNA1": Table("sap.KNA1", [Column("MANDT", "varchar"), Column("KUNNR", "varchar"), Column("NAME1", "varchar")]),
                "crm.Account": Table("crm.Account", [Column("Id", "varchar"), Column("ERP_No", "varchar")])}, "sap+crm")
    plan = infer.plan(s)
    c = {"rule": "M0", "from": {"schema": "crm", "table": "crm.Account", "column": "ERP_No", "key": ["Id"], "name": None},
         "to": {"schema": "sap", "table": "sap.KNA1", "column": "KUNNR", "key": ["MANDT", "KUNNR"], "name": "NAME1"}}
    plain = C.gold_sql(c, plan, [])["xref_customer"]
    assert "THEN 'sap' END AS only_in" in plain and "'crm' AS only_in" in plain and "THEN 'M0' END AS match_rule" in plain
    assert "THEN 'crm.Account.ERP_No = sap.KNA1.KUNNR' END AS matched_on" in plain          # as before
    for apart in (False, True):
        for side in ("from", "to"):
            odd = {**c, "rule": "M0' zzmark\\", side: {**c[side], "schema": c[side]["schema"] + "' zzmark\\"}}
            for sql in C.gold_sql(odd, plan, [], apart=apart).values():
                outside = re.sub(r"'[^']*'", "", re.sub(r"`(?:[^`]|``)*`", "", sql))
                assert "zzmark" not in outside, (apart, side)


# ------------------------------------------------------------------ 3. /app: limits and sessions per person ---------

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as A  # noqa: E402
from fabric_backend import guided_app  # noqa: E402


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _browser(app):
    return TestClient(app, base_url=A.ORIGIN, follow_redirects=False)


def _session(c, fake, token: str, code: str) -> str:
    """One sign-in in a browser of its own: the session cookie it was given (the jar is emptied for the next one)."""
    assert A.sign_in(c, fake, token, code).status_code == 302
    sid = c.cookies.get(guided_app.SESSION_COOKIE)
    c.cookies.clear()
    return sid


def _as(c, sid: str):
    c.cookies.clear()
    c.cookies.set(guided_app.SESSION_COOKIE, sid)
    return c


def _later(keys, seconds: int, **over) -> str:
    return A.tok(keys[0], exp=int(time.time()) + seconds, **over)


def test_a_second_sign_in_of_the_same_person_shares_the_first_ones_rate_limit(monkeypatch, keys):
    from fabric_backend.limits import Limiter, parse
    made = []
    real = guided_app.App.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        self.run = lambda tokens, args: {"stage": "workspace", "actions": []}
        self.step_limit = Limiter(parse("3/minute"), [])
        made.append(self)
    monkeypatch.setattr(guided_app.App, "__init__", init)
    app, _, fake = A.entra_app(monkeypatch, keys)
    with _browser(app) as c:
        one, two = _session(c, fake, _later(keys, 3000), "c1"), _session(c, fake, _later(keys, 2900), "c2")
        other = _session(c, fake, _later(keys, 3000, oid="person-2"), "c3")
        assert [A.step(_as(c, one), {}).status_code for _ in range(2)] == [200, 200]
        assert [A.step(_as(c, two), {}).status_code for _ in range(2)] == [200, 429]   # the same person: one bucket of 3
        assert A.step(_as(c, one), {}).status_code == 429
        assert A.step(_as(c, other), {}).status_code == 200                           # another person: their own bucket
    assert made


def test_one_person_holds_a_few_sessions_and_never_pushes_another_person_out(monkeypatch, keys):
    app, _, fake = A.entra_app(monkeypatch, keys)
    with _browser(app) as c:
        victim = _session(c, fake, _later(keys, 3000, oid="person-2"), "v")
        sids = [_session(c, fake, _later(keys, 2000 + i), f"c{i}") for i in range(guided_app.PERSON_SESSIONS + 3)]
        mine = [v for v, _ in guided_app.SESSIONS._d.values() if v["oid"] == "person-1"]
        assert len(mine) == guided_app.PERSON_SESSIONS                             # the oldest ended, the newest kept
        assert guided_app.SESSIONS.get(guided_app._digest(sids[0])) is None
        assert guided_app.SESSIONS.get(guided_app._digest(sids[-1])) is not None
        assert _as(c, sids[0]).get(guided_app.PATH).status_code == 302             # ended: sent to sign in again
        assert _as(c, victim).get(guided_app.PATH).status_code == 200              # the other person is still signed in


def test_one_person_keeps_the_sessions_that_last_longest():
    guided_app.SESSIONS.clear()
    try:
        for i in range(4):
            guided_app.SESSIONS.put(f"k{i}", {"who": "w"}, time.time() + 100 + i)
        guided_app.SESSIONS.put("x", {"who": "someone-else"}, time.time() + 1)
        assert guided_app.one_person("w", keep=2) == 2 and guided_app.one_person("", keep=0) == 0
        assert sorted(guided_app.SESSIONS._d) == ["k2", "k3", "x"]
    finally:
        guided_app.SESSIONS.clear()


def test_app_runs_its_blocking_work_on_threads_of_its_own(monkeypatch, keys):
    """A slow step holds one of /app's own threads, never one of the pool the MCP tools and the webhooks share."""
    import anyio
    seen = []
    real = anyio.to_thread.run_sync

    async def run_sync(fn, *args, limiter=None, **kw):
        seen.append(limiter)
        return await real(fn, *args, limiter=limiter, **kw)
    monkeypatch.setattr(anyio.to_thread, "run_sync", run_sync)
    app, _, fake = A.entra_app(monkeypatch, keys)
    with _browser(app) as c:
        sid = _session(c, fake, _later(keys, 3000), "c1")
        seen.clear()
        assert A.step(_as(c, sid), {"step": "no-such-step"}).status_code == 400
    mine = [x for x in seen if isinstance(x, anyio.CapacityLimiter) and x.total_tokens == guided_app.APP_THREADS]
    assert mine and all(x is mine[0] for x in mine)


# ------------------------------------------------------------------ 4. a failed count's reason ----------------------

class _Driver(Exception):
    pass


LEAKY = ("42000", "[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Conversion failed when converting the "
                  "nvarchar value 'Alpha Seven AB' to data type int on srv01.example.net. (245) (SQLExecDirectW)")


def test_a_document_link_that_could_not_be_counted_keeps_no_value_of_the_drivers():
    from fabric_backend import document_links as L, multi_system_demo as demo
    s, _ = demo.sqlite()

    def broken(sql):
        raise _Driver(*LEAKY)
    got = L.count(s, broken)
    reasons = {c["not_counted"] for c in got["candidates"]}
    assert reasons == {"Conversion failed when converting the nvarchar value '…' to data type int on …."}
    text = "\n".join(L.review_section([L.card(c) for c in got["candidates"]]))
    assert "Alpha" not in text and "example.net" not in text and "ODBC" not in text
    assert "Alpha" not in L.readback([{"id": "x", "from": {"concept": "order", "schema": "a", "table": "a.t"},
                                       "to": {"concept": "order", "schema": "b", "table": "b.t"}}], broken)["why"]


def test_the_other_matchers_keep_no_value_either():
    from fabric_backend import cross_match as X, multi_system_demo as demo
    s, _ = demo.sqlite()

    def broken(sql):
        raise _Driver(*LEAKY)
    got = X.count(s, broken)
    assert got["candidates"] and all("Alpha" not in c["not_counted"] and "srv01" not in c["not_counted"] for c in got["candidates"])
