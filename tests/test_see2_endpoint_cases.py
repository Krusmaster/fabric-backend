"""Round SEE2 (22 December 2026): four more known reasons a table is missing from a SQL analytics endpoint
(fabric_backend/endpoint_cases.py), behind KRUSGRAPH_SEE2. Off, every answer is byte for byte as TBL1 left it.

Fabric's REST API, OneLake and the SQL connection are replaced by test doubles with the answer shapes Learn documents
(Tables - List Tables, Refresh Sql Endpoint Metadata, sys.sp_help_change_feed); synthetic shop tables only; no network.
"""
import json

import pytest

from fabric_backend import endpoint_cases as see2, guided_app, server, table_gap
from test_creating_tools import Resp, WS, shop  # noqa: F401
from test_tbl1_table_gap import LH, SHOP, FakeFabric, FakeLake, _done, _t, fabric  # noqa: F401

NEVER = ("seamless", "one-click", "verified", "proven", "integrated with", "works with", "the only", "official")


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(see2.ENV, "1")


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(see2.ENV, raising=False)


def _ext(name, where="Files"):
    return {"type": "External", "name": name, "format": "Delta",
            "location": f"abfss://ws@onelake.dfs.fabric.microsoft.com/lh-1/{where}/{name}"}


def _causes(gap):
    return {c["cause"]: c["names"] for c in gap["causes"]}


# ------------------------------------------------------------------ the switch -------------------------------------------

def test_the_switch_is_off_by_default(off):
    assert see2.on() is False and see2.on({see2.ENV: "1"}) is True and see2.on({see2.ENV: "0"}) is False


def test_off_the_lakehouse_answer_is_byte_for_byte_as_before(monkeypatch):
    tables = [_t("orders"), _t("late_a"), _ext("by_path")]
    monkeypatch.delenv(see2.ENV, raising=False)
    before = json.dumps(table_gap.compare(LH, ["orders"], FakeFabric(tables), {}, WS))
    monkeypatch.setenv(see2.ENV, "0")
    assert json.dumps(table_gap.compare(LH, ["orders"], FakeFabric(tables), {}, WS)) == before
    assert "written_by_path" not in before and '"missing": ["late_a", "by_path"]' in before


def test_off_the_tools_answer_as_before(fabric, monkeypatch):
    fabric.tables = [_t(n) for n in SHOP] + [_ext("by_path")]
    monkeypatch.delenv(see2.ENV, raising=False)
    a = server.list_tables("Sales", "shop_lh", schema="shop")
    fabric.refresh = Resp(503, {"errorCode": "ServiceUnavailable"})
    b = server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True)
    monkeypatch.setenv(see2.ENV, "")
    fabric.refresh = None
    assert server.list_tables("Sales", "shop_lh", schema="shop") == a
    fabric.refresh = Resp(503, {"errorCode": "ServiceUnavailable"})
    fabric.calls.clear()
    assert server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True) == b
    assert len(fabric.posts) == 1                                             # off: no second try


# ------------------------------------------------------------------ 1. written by path -----------------------------------

def test_a_table_written_by_path_is_named_and_not_sent_to_sync(on):
    fab = FakeFabric([_t("orders"), _t("late_a"), _ext("by_path"), _ext("elsewhere", where="Files/raw")])
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS)
    assert _causes(gap) == {"not_synced": ["late_a"], "written_by_path": ["by_path", "elsewhere"]}
    assert gap["missing"] == ["late_a"] and gap["written_by_path"] == ["by_path", "elsewhere"]
    assert gap["words"][0].startswith("1 table in the lakehouse is not yet visible through its SQL analytics endpoint: late_a.")
    # the sentence a beginner reads
    assert gap["words"][1] == ("2 tables in the lakehouse are stored outside its Tables/ folder: by_path, elsewhere. The "
                               "lakehouse lists them because they were written by path (an external table), but the SQL "
                               "analytics endpoint only shows Delta tables under Tables/, so a sync does not change it. "
                               "Add a shortcut under Tables/ to them, or write them again as a table (saveAsTable), then "
                               "read again.")
    assert see2.LAKEHOUSE_DOC in gap["sources"] and fab.posts == []


def test_a_location_outside_tables_counts_even_when_fabric_says_managed(on):
    odd = {"type": "Managed", "name": "odd", "format": "Delta", "location": "abfss://ws@onelake.dfs.fabric.microsoft.com/lh-1/Files/odd"}
    gap = table_gap.compare(LH, [], FakeFabric([odd]), {}, WS)
    assert _causes(gap) == {"written_by_path": ["odd"]} and "missing" not in gap and gap["state"] == "gap"
    assert gap["words"][0].startswith("1 table in the lakehouse is stored outside its Tables/ folder: odd.")


def test_a_shortcut_listed_as_external_keeps_its_own_cause(on):
    fab = FakeFabric([_t("orders"), {**_ext("ext_ok"), "location": "abfss://x@onelake.dfs.fabric.microsoft.com/other/Tables/ext_ok"}])
    fab.shortcuts = [{"path": "Tables", "name": "ext_ok", "target": {"type": "OneLake"}}]
    gap = table_gap.compare(LH, ["orders"], fab, {}, WS)
    assert "written_by_path" not in _causes(gap) and _causes(gap)["not_synced"] == ["ext_ok"]


def test_written_by_path_reads_only_type_and_location():
    assert see2.written_by_path({"type": "External"}) is True
    assert see2.written_by_path({"type": "Managed", "location": ".../lh.Lakehouse/Tables/a"}) is False   # by name: fine
    assert see2.written_by_path({"type": "Managed"}) is False                                           # no location: no guess


# ------------------------------------------------------------------ 2. a OneLake security role ---------------------------

def test_the_role_line_comes_only_after_a_sync_with_a_table_still_missing(fabric, on):
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop"))
    assert "role_check" not in _causes(out["table_gap"])                       # no sync asked: sync first
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True))
    role = [c for c in out["table_gap"]["causes"] if c["cause"] == "role_check"]
    assert role and "Manage OneLake security" in role[0]["check"] and "OneLake.Read.All" in role[0]["not_read"]
    assert see2.ROLE_LINE in out["table_gap"]["words"] and see2.ROLE_DOC in out["table_gap"]["sources"]
    assert [u for m, u in fabric.calls if "dataAccessRoles" in u] == []        # the roles are never read


def test_the_role_line_is_not_said_for_a_table_written_by_path_only(on):
    gap = table_gap.compare(LH, [], FakeFabric([_ext("by_path")]), {}, WS)
    assert see2.extend(gap, None, True)["causes"][-1]["cause"] == "written_by_path"


# ------------------------------------------------------------------ 3. SQL database mirroring ----------------------------

def _feed(*rows, total=10):
    return {"state": "read", "total": total,
            "rows": [{"schema": s, "table": t, "state": st} for s, t, st in rows]}


def test_a_sql_database_table_beyond_the_limit_is_named():
    gap = see2.sqldb_gap(_feed(("dbo", "orders", 4), total=1004), "dbo", ["orders", "new_a", "new_b"])
    assert gap["state"] == "gap" and gap["causes"][0]["names"] == ["new_a", "new_b"] and gap["causes"][0]["reason"] == "limit"
    assert gap["words"][0] == ("2 tables in this SQL database are not mirrored to OneLake, so its SQL analytics endpoint "
                               "cannot show them, although replication can still say Running: new_a, new_b. The database "
                               "has 1,004 tables and Fabric mirrors at most 1,000 per database; tables created beyond that "
                               "are skipped. Drop or move tables you do not need, then check Replication > Monitor replication.")


def test_a_sql_database_table_mirroring_does_not_copy_is_named():
    gap = see2.sqldb_gap(_feed(("dbo", "orders", 4)), "dbo", ["orders", "vectors"])
    assert gap["causes"][0]["reason"] == "not_supported" and "Not supported" in gap["words"][0]
    assert gap["words"][0].startswith("1 table in this SQL database is not mirrored to OneLake")


def test_a_table_not_active_in_the_change_feed_is_named():
    gap = see2.sqldb_gap(_feed(("dbo", "orders", 4), ("dbo", "items", 7)), "dbo", ["orders", "items"])
    assert gap["causes"] == [{"cause": "sqldb_not_mirrored", "words": see2.CAUSES["sqldb_not_mirrored"], "names": ["items"],
                              "reason": "not_active"}]
    assert "items 7 (reseeding)" in gap["words"][0]


def test_all_active_is_quiet_unless_asked_and_not_read_says_the_click_path():
    assert see2.sqldb_gap(_feed(("dbo", "orders", 4)), "dbo", ["orders"]) is None
    assert see2.sqldb_gap(_feed(("dbo", "orders", 4)), "dbo", ["orders"], asked=True)["state"] == "no_gap"
    refused = {"state": "not_read", "why": "permission denied"}
    assert see2.sqldb_gap(refused, "dbo", ["orders"]) is None
    words = see2.sqldb_gap(refused, "dbo", ["orders"], asked=True)["words"][0]
    assert "Replication > Monitor replication" in words and "db_owner" in words
    assert see2.sqldb_gap(None, "dbo", ["orders"], asked=True) is None         # no read happened: nothing said


def test_read_feed_keeps_fabric_mirroring_rows_and_never_raises():
    rows = [{"schema_name": "dbo", "table_name": "orders", "state": 4, "destination_type": 2},
            {"schema_name": "dbo", "table_name": "synapse", "state": 4, "destination_type": 0}]
    sent = []

    def execute(sql):
        sent.append(sql)
        return rows if "sp_help_change_feed" in sql else [{"n": 12}]
    feed = see2.read_feed(execute)
    assert feed == {"state": "read", "rows": [{"schema": "dbo", "table": "orders", "state": 4}], "total": 12}
    assert sent == [see2.FEED_SQL, see2.COUNT_SQL]

    def refused(sql):
        raise RuntimeError("[42000] The EXECUTE permission was denied (229)")
    assert see2.read_feed(refused) == {"state": "not_read", "why": "permission denied"}


def test_the_sql_database_case_reaches_list_tables_and_start_the_same(fabric, on, monkeypatch):
    db = {"type": "SQLDatabase", "id": "db-1", "displayName": "shop_db", "schemas_enabled": True, "sql_host": "x", "sql_db": "shop_db"}
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, h: dict(db))
    monkeypatch.setattr(see2, "read_feed", lambda execute: _feed(*[("shop", n, 4) for n in SHOP[:-1]]))
    out = json.loads(server.list_tables("Sales", "shop_db", schema="shop"))
    assert out["table_gap"]["causes"][0]["names"] == ["audit_log"]
    monkeypatch.setattr(server, "_start_review", lambda *a, **k: (server._SEEN_TABLES.set(list(SHOP)),
                                                                server._SEE2_FEED.set(_feed(*[("shop", n, 4) for n in SHOP[:-1]])),
                                                                None)[2])
    st = json.loads(server.start("Sales", "shop_db", "shop", step="check"))
    assert st["table_gap"]["words"] == out["table_gap"]["words"]               # /app and the MCP tools: one answer
    assert guided_app.view(st)["table_gap"]["words"] == out["table_gap"]["words"]


# ------------------------------------------------------------------ 4. the sync, once more -----------------------------

class Seq(FakeFabric):
    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)

    def post(self, url, headers=None, json=None, timeout=None, **_):
        self.calls.append(("post", url))
        a = self.answers.pop(0)
        return a if a is not None else Resp(202, None, {"x-ms-operation-id": "op-1"})


def _sync(fab, slept):
    return see2.sync(lambda: table_gap.sync(fab, {}, WS, LH, None, wait=_done), sleep=slept.append)


def test_a_temporary_failure_is_tried_once_more_after_a_short_pause():
    slept, fab = [], Seq([Resp(503, {"errorCode": "ServiceUnavailable", "isRetriable": True}), None])
    out = _sync(fab, slept)
    assert out["state"] == "synced" and out["tries"] == 2 and slept == [see2.RETRY_PAUSE] and len(fab.posts) == 2
    assert out["words"].startswith("The first try failed for a temporary reason (HTTP 503); the second try, after a short "
                                   "pause, went through.")


def test_two_failures_give_one_clear_message():
    slept, fab = [], Seq([Resp(429, {"errorCode": "TooManyRequests"}), Resp(500, {"errorCode": "InternalError"})])
    out = _sync(fab, slept)
    assert out["state"] == "failed" and out["tries"] == 2 and len(fab.posts) == 2 and slept == [see2.RETRY_PAUSE]
    assert out["error"] == ("Fabric's sync of the SQL analytics endpoint failed twice in a row (HTTP 429, then HTTP 500); "
                            "Krusgraph tried again once after a short pause. Nothing in your data changed. Wait a few "
                            "minutes and choose Sync SQL endpoint again, or open the SQL analytics endpoint in Fabric and "
                            "choose Refresh.")


@pytest.mark.parametrize("code,body", [(403, {"errorCode": "InsufficientScopes"}), (403, {"errorCode": "InsufficientPrivileges"}),
                                       (409, {"errorCode": "LockConflict"})])
def test_a_refusal_is_never_tried_again(code, body):
    slept, fab = [], Seq([Resp(code, body)])
    out = _sync(fab, slept)
    assert out["state"] == "failed" and "tries" not in out and slept == [] and len(fab.posts) == 1


def test_the_retry_reaches_the_tools_with_the_switch_on(fabric, on, monkeypatch):
    monkeypatch.setattr(see2, "_sleep", lambda s: None)
    answers = [Resp(502, {"errorCode": "BadGateway"}), None]
    real = fabric.post
    monkeypatch.setattr("requests.post", lambda url, **k: answers.pop(0) or real(url, **k) if answers else real(url, **k))
    out = json.loads(server.list_tables("Sales", "shop_lh", schema="shop", sync_sql_endpoint=True))
    assert out["sql_endpoint_sync"]["state"] == "synced" and out["sql_endpoint_sync"]["tries"] == 2


def test_tbl1s_sync_itself_has_no_retry():
    fab = Seq([Resp(503, {"errorCode": "ServiceUnavailable"})])
    assert table_gap.sync(fab, {}, WS, LH)["kind"] == "fabric_refused" and len(fab.posts) == 1


# ------------------------------------------------------------------ texts ---------------------------------------------

def test_no_banned_words_and_every_case_cites_learn():
    import inspect
    text = inspect.getsource(see2).lower()
    for w in NEVER:
        assert w not in text, w
    for d in (see2.LAKEHOUSE_DOC, see2.ROLE_DOC, see2.ROLES_API_DOC, see2.SQLDB_LIMITS_DOC, see2.SQLDB_TROUBLESHOOT_DOC,
              see2.CHANGE_FEED_DOC, see2.TROUBLESHOOT_LH_DOC):
        assert d["url"].startswith("https://learn.microsoft.com/")
    assert "disagree" in text
