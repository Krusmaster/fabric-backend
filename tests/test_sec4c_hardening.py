"""Round SEC4c (24 December 2026): four operator switches in fabric_backend/hardening_c.py, all off by default.
KRUSGRAPH_PAGE_HOST (a paged Fabric list follows its next page only on the same host), KRUSGRAPH_ALERT_GUARD (the drift
monitor's e-mail body as text; recipients outside the organisation said in the dry run and refused at Create),
KRUSGRAPH_BIN2_OWN (Image URL only on the gold spec's own image columns) and KRUSGRAPH_CREATE_FRESH (a Create reads the
plan's counts afresh under PERF1). Off, each answer is as before. Nothing calls Fabric: every response is invented."""
from __future__ import annotations

import json

import pytest

from fabric_backend import hardening_c as hc, monitor, perf1
from fabric_backend.platforms import fabric as platform_fabric

from test_alert1_email_alert import ADDRESS, signed_in  # noqa: F401 - the fixture
from test_bin2_image_columns import _gold, _model, _photo_plan
from test_drift_monitor import Resp, lakehouse, requests, server  # noqa: F401 - the fixture and the mocks

SWITCHES = (hc.PAGE_HOST, hc.ALERT_GUARD, hc.ALERT_DOMAINS, hc.BIN2_OWN, hc.CREATE_FRESH)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for name in SWITCHES:
        monkeypatch.delenv(name, raising=False)


def test_every_switch_is_off_by_default():
    assert not hc.page_host({}) and not hc.alert_guard({}) and not hc.bin2_own({}) and not hc.create_fresh({})
    for name, fn in ((hc.PAGE_HOST, hc.page_host), (hc.ALERT_GUARD, hc.alert_guard), (hc.BIN2_OWN, hc.bin2_own),
                     (hc.CREATE_FRESH, hc.create_fresh)):
        assert fn({name: "1"}) and fn({name: "on"}) and not fn({name: "0"})


# ------------------------------------------------------------------ KRUSGRAPH_PAGE_HOST -------------------------------

FABRIC = "https://api.fabric.microsoft.com"


@pytest.mark.parametrize("nxt,ok", [(FABRIC + "/v1/workspaces?continuationToken=t", True), ("/v1/workspaces?c=2", True),
                                    ("https://other.example/v1/workspaces", False), ("http://api.fabric.microsoft.com/v1/x", False),
                                    ("https://api.fabric.microsoft.com.other.example/v1", False),
                                    ("https://api.fabric.microsoft.com:8443/v1", False), ("v1/relative", False),
                                    ("//other.example/v1", False)])
def test_same_host(nxt, ok):
    assert hc.same_host(nxt, FABRIC + "/v1/workspaces") is ok


def test_off_every_next_page_is_followed_as_before():
    body = {"continuationUri": "https://other.example/next"}
    assert hc.next_page(body, FABRIC + "/v1/workspaces") == "https://other.example/next"
    assert hc.next_page({}, FABRIC) is None and hc.next_page({"continuationUri": None}, FABRIC) is None


def test_on_a_next_page_on_another_host_ends_the_list(monkeypatch, caplog):
    monkeypatch.setenv(hc.PAGE_HOST, "1")
    assert hc.next_page({"continuationUri": FABRIC + "/v1/workspaces?c=2"}, FABRIC + "/v1/workspaces") == FABRIC + "/v1/workspaces?c=2"
    with caplog.at_level("WARNING"):
        assert hc.next_page({"continuationUri": "https://other.example/next?token=x"}, FABRIC + "/v1/workspaces") is None
    assert "other.example" not in caplog.text and "another host" in caplog.text


def _workspaces(monkeypatch, second: str):
    asked = []
    pages = {FABRIC + "/v1/workspaces": {"value": [{"id": "w1", "displayName": "A"}], "continuationUri": second},
             second: {"value": [{"id": "w2", "displayName": "B"}]}}

    def get(url, headers=None, timeout=None):
        asked.append((url, headers))
        return Resp(200, pages[url])
    monkeypatch.setattr(requests, "get", get)                         # platforms/fabric.py imports requests in the call
    return [w["id"] for w in platform_fabric.workspaces({"Authorization": "Bearer t"})], asked


def test_a_listing_sends_the_token_only_to_the_first_pages_host(monkeypatch):
    ids, asked = _workspaces(monkeypatch, "https://other.example/page2")
    assert ids == ["w1", "w2"] and len(asked) == 2                     # off: as before
    monkeypatch.setenv(hc.PAGE_HOST, "1")
    ids, asked = _workspaces(monkeypatch, "https://other.example/page2")
    assert ids == ["w1"] and [u for u, _ in asked] == [FABRIC + "/v1/workspaces"]
    ids, asked = _workspaces(monkeypatch, FABRIC + "/v1/workspaces?continuationToken=t")
    assert ids == ["w1", "w2"] and len(asked) == 2                     # on: the same host is followed


def test_no_paged_list_reads_continuation_uri_by_itself():
    """Every loop that follows a next page goes through hardening_c.next_page."""
    import pathlib
    import re
    root = pathlib.Path(hc.__file__).parent
    follows = re.compile(r"=\s*[^=\n]*\b(?:body|data)\.get\(\"continuationUri\"\)")
    found = [str(p.relative_to(root)) for p in root.rglob("*.py") if p.name != "hardening_c.py" and follows.search(p.read_text())]
    assert found == []


# ------------------------------------------------------------------ KRUSGRAPH_ALERT_GUARD -----------------------------

SRC = {"workspace_id": "w", "item_id": "i", "item_name": "lh", "schema": "dbo", "schemas_enabled": True,
       "source_id": "s", "source_type": "Lakehouse"}


def _keep_cell() -> str:
    return monitor.notebook_cells(SRC)[-1][1]


def test_off_the_notebook_is_as_before(monkeypatch):
    before = monitor.notebook_cells(SRC)
    monkeypatch.setenv(hc.ALERT_GUARD, "0")
    assert monitor.notebook_cells(SRC) == before and "html.escape" not in _keep_cell()


def test_on_the_notebook_escapes_the_body_and_keeps_the_subject(monkeypatch):
    off = _keep_cell()
    monkeypatch.setenv(hc.ALERT_GUARD, "1")
    on = _keep_cell()
    assert on != off and "import html\n" in on and "html.escape(line)" in on and "'title': title" in on
    assert on.replace("import html\n", "").replace("html.escape(line)", "line") == off
    # the cell's body line, run: markup in a name reaches the mail as text
    import html
    lines = ['table <a href="https://x.example">orders</a> is new', "column a&b changed"]
    expr = hc.body_expression().split(": ", 1)[1]
    assert eval(expr, {"html": html, "lines": lines}) == (                # noqa: S307 - the notebook's own expression
        '- table &lt;a href=&quot;https://x.example&quot;&gt;orders&lt;/a&gt; is new\n- column a&amp;b changed')


def test_outside_the_organisation():
    env = {hc.ALERT_GUARD: "1"}
    assert hc.outside("a@alpha.example;b@beta.example", ADDRESS, env) == (["b@beta.example"], True)
    assert hc.outside("b@beta.example", ADDRESS, {**env, hc.ALERT_DOMAINS: " Beta.example ,@gamma.example"}) == ([], True)
    assert hc.outside("b@beta.example", "", env) == ([], False)
    assert hc.alert_block("b@beta.example", "signed_in", ADDRESS, env) == {}
    assert hc.alert_block("b@beta.example", "given", ADDRESS, {}) == {}                    # switch off
    assert hc.alert_block("b@beta.example", "given", "", env)["organisation"].startswith("not compared")
    assert hc.refusal("b@beta.example", "given", "", env) is None
    assert hc.refusal("b@beta.example", "given", ADDRESS, env)["kind"] == "outside_organisation"
    assert hc.refusal("team@alpha.example", "given", ADDRESS, env) is None


def test_off_the_dry_run_and_the_create_are_as_before(lakehouse, signed_in, monkeypatch):
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="b@beta.example"))
    assert out["alert"]["to"] == "b@beta.example" and "outside_organisation" not in out["alert"]


def test_on_the_dry_run_says_it_and_the_create_refuses(lakehouse, signed_in, monkeypatch):
    monkeypatch.setenv(hc.ALERT_GUARD, "1")
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("nothing is sent"))
    draft = json.loads(server.drift_monitor_draft("Sales", "shop_lh", schema="shop", alert_email="team@alpha.example;b@beta.example"))
    assert draft["alert"]["outside_organisation"] == ["b@beta.example"] and "outside" in draft["alert"]["said"]
    dry = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="b@beta.example"))
    assert dry["dry_run"] is True and dry["alert"]["outside_organisation"] == ["b@beta.example"]
    refused = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="b@beta.example",
                                                     dry_run=False))
    assert refused["kind"] == "outside_organisation" and refused["outside_organisation"] == ["b@beta.example"]
    own = json.loads(server.drift_monitor_draft("Sales", "shop_lh", schema="shop", alert_email="team@alpha.example"))
    assert "outside_organisation" not in own["alert"] and "organisation" not in own["alert"]
    mine = json.loads(server.drift_monitor_draft("Sales", "shop_lh", schema="shop"))          # to the sign-in: nothing added
    assert mine["alert"]["to"] == ADDRESS and "outside_organisation" not in mine["alert"]


# ------------------------------------------------------------------ KRUSGRAPH_BIN2_OWN --------------------------------

def _item_model():
    from fabric_backend import semantic_model as sm
    from fabric_backend.infer import plan
    from fabric_backend.schema import Schema
    rows = [("dbo", "item", "item_id", "int", 1), ("dbo", "item", "photo", "varbinary(max)", 2),
            ("dbo", "item", "photo_image", "varchar", 3)]
    return sm.draft(plan(Schema.from_information_schema(rows), {"item": ["item_id"]}),
                    {"item_name": "lh", "item_kind": "Lakehouse", "schema": "dbo"}, "m")


def test_bin2_own_off_a_source_image_column_is_marked_as_before(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_BIN2", "1")
    d = _item_model()
    assert d["parts"]["definition/tables/item.tmdl"].count("dataCategory: ImageUrl") == 1
    assert "image_columns_not_marked" not in d["summary"]


def test_bin2_own_on_a_source_image_column_is_not_marked(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_BIN2", "1")
    monkeypatch.setenv(hc.BIN2_OWN, "1")
    d = _item_model()
    assert "dataCategory: ImageUrl" not in d["parts"]["definition/tables/item.tmdl"]
    assert d["summary"]["image_columns_not_marked"] == [{"table": "item", "column": "photo_image",
                                                         "why": "not a column the gold notebook added"}]
    assert "image_columns" not in d["summary"]


def test_bin2_own_on_the_gold_spec_s_own_columns_stay_marked(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_BIN2", "1")
    p = _photo_plan()
    before = _model(p, _gold(p))
    monkeypatch.setenv(hc.BIN2_OWN, "1")
    after = _model(p, _gold(p))
    assert after == before and after["summary"]["image_columns"]["columns"]


def test_own_images_keeps_only_the_spec_s_pairs():
    found = {"products": {"photo_image": "photo"}, "orders": {"logo_image": "logo"}}
    keep, left = hc.own_images(found, {"images": {"products": {"photo_image": "photo"}}})
    assert keep == {"products": {"photo_image": "photo"}} and left == [{"table": "orders", "column": "logo_image",
                                                                       "why": "not a column the gold notebook added"}]
    assert hc.own_images(found, None)[0] == {}


# ------------------------------------------------------------------ KRUSGRAPH_CREATE_FRESH ----------------------------

def _opener(ran):
    def opener():
        def run(sql):
            ran.append(sql)
            return [{"n": len(ran)}]
        run.statement = lambda sql: ran.append(sql)
        run.close = lambda: None
        return run
    return opener


def _review_then(monkeypatch, dry: bool) -> list:
    monkeypatch.setenv(perf1.SWITCH, "1")
    perf1.pool_clear()
    ran = []
    item = {"sql_host": "h", "sql_db": "d"}
    with perf1.request_scope("review"):
        perf1.connection(item, "t", _opener(ran))("SELECT COUNT_BIG(*) AS n")
    with perf1.request_scope("build", {"dry_run": dry}):
        perf1.connection(item, "t", _opener(ran))("SELECT COUNT_BIG(*) AS n")
    perf1.pool_clear()
    return ran


def test_create_fresh_off_a_create_reuses_the_review_s_counts(monkeypatch):
    assert len(_review_then(monkeypatch, dry=False)) == 1


def test_create_fresh_on_a_create_reads_again_and_a_dry_run_reuses(monkeypatch):
    monkeypatch.setenv(hc.CREATE_FRESH, "1")
    assert len(_review_then(monkeypatch, dry=False)) == 2
    assert len(_review_then(monkeypatch, dry=True)) == 1


def test_create_fresh_without_perf1_changes_nothing(monkeypatch):
    monkeypatch.setenv(hc.CREATE_FRESH, "1")
    monkeypatch.delenv(perf1.SWITCH, raising=False)
    with perf1.request_scope("build", {"dry_run": False}) as state:
        assert state is None
    with perf1.request_scope("build", {"dry_run": True}) as state:
        assert state is not None and state["memo"] is None
