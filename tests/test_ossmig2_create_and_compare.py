"""OSSMIG2 (1 January 2027): a semantic layer's metrics as measures of a model (create_semantic_model's `metrics`), and the
comparison of each measure with its source (migration_compare's `by` and `reconcile`), on the invented shop of
ossmig1_shop.py. Fabric is mocked; no DAX engine is used and nothing reaches Snowflake, Databricks, dbt or Fabric."""
from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
from pathlib import Path

import pytest
from ossmig1_shop import PLATFORM, export, fabric, landed
from test_creating_tools import Resp, shop  # noqa: F401  (the mocked hosted source)

from fabric_backend import migration_tools as mt, server
from fabric_backend.migrate import metrics, plan_migration, reconcile, semantic, semantic_ddl
from fabric_backend.migrate import metric_sql as ms

FIX = Path(__file__).resolve().parent / "fixtures" / "ossmig2"
DDL, YAML, MV = "shop.semantic_view.sql", "shop.semantic_view.yaml", "shop.metric_view.yaml"
SOURCE = {DDL: "snowflake", YAML: "snowflake", MV: "databricks"}


@pytest.fixture(autouse=True)
def switch_on(monkeypatch):
    monkeypatch.setenv(semantic.ENV, "1")
    monkeypatch.setenv(metrics.ENV, "1")


def _text(name):
    return (FIX / name).read_text(encoding="utf-8")


def _rows(source):
    con, execute = fabric(source)
    con.create_collation("Latin1_General_100_BIN2_UTF8", lambda a, b: (a > b) - (a < b))
    return con, execute


def _layer(name, text=None, *, source=None, change=(), **kw):
    """semantic_layer of migration_compare's report, with the file's text and changes made to the landed rows first."""
    source = source or SOURCE[name]
    con, execute = _rows(source)
    for q in change:
        con.execute(q)
    try:
        return plan_migration({**export(source), name: text or _text(name)}, source, PLATFORM[source][0], fabric_schema=landed(source),
                              fabric_execute=execute, fabric_dialect="sqlite", **kw)["report"]["semantic_layer"]
    finally:
        con.close()


def _dax(m):
    return {x["metric"]: x["dax"] for x in m["measures"]}


def _why(m):
    return {x["metric"]: x["why"] for x in m["metrics_not_in_it"]}


# ------------------------------------------------------------------ reading the files ------------------------------

def test_the_sql_form_and_the_yaml_form_of_a_semantic_view_give_the_same_model():
    a, b = _layer(DDL)["model"], _layer(YAML)["model"]
    assert _dax(a) == _dax(b) and _why(a) == _why(b)
    strip = lambda parts, n: {k: v.replace(n, "FILE") for k, v in parts.items() if k.startswith("definition/tables/")}   # noqa: E731
    assert strip(a["parts"], DDL) == strip(b["parts"], YAML)


def test_what_a_semantic_view_says_reaches_the_model_files():
    m = _layer(DDL)["model"]
    orders, customers = m["parts"]["definition/tables/ORDERS.tmdl"], m["parts"]["definition/tables/CUSTOMERS.tmdl"]
    assert "/// One row per order.\ntable ORDERS" in orders and "\t/// The day the order was placed.\n\tcolumn ORDER_DATE" in orders
    assert "/// What customers were billed; it's with VAT. Also called: sales, turnover. Metric revenue from" in orders
    assert "/// Two-letter country code. Also called: land, market.\n\tcolumn COUNTRY" in customers
    assert "/// People and companies that buy, one row each. Also called: buyers, accounts.\ntable CUSTOMERS" in customers


def test_ratios_filters_and_products_are_written_and_the_rest_has_a_reason():
    m = _layer(DDL)["model"]
    dax, why = _dax(m), _why(m)
    assert dax["revenue"] == "SUM('ORDERS'[AMOUNT])"
    assert dax["units_per_order"] == "DIVIDE(SUM('ORDER_LINES'[QUANTITY]), COUNT('ORDERS'[ORDER_ID]))"
    assert dax["revenue_since"] == "CALCULATE(SUM('ORDERS'[AMOUNT]), KEEPFILTERS('ORDERS'[ORDER_DATE] >= DATE(2026, 1, 3)))"
    assert set(why) == {"order_count", "last_balance", "running", "rounded", "units_by_sku"}
    assert "lines_to_products" in why["units_by_sku"] and "does not hold" in why["units_by_sku"]      # the reason names the link
    assert "orders.day" in why["last_balance"] and "private" in why["order_count"]


def test_a_metric_view_s_filter_names_formats_and_windows():
    m = _layer(MV)["model"]
    by = {x["metric"]: x for x in m["measures"]}
    assert by["revenue"]["name"] == "Total revenue" and by["revenue"]["format"] == r"#,0.00 \S\E\K"
    assert all("'orders'[amount] > 50" in x["dax"] for x in by.values())                                # the view's row filter in each
    assert by["paid_share"]["format"] == "#,0.#%" and by["orders_placed"]["format"] == "0" and by["swedish_share"]["format"] == "#,0.00"
    assert "short form (compact)" in by["swedish_share"]["note"]
    why = _why(m)
    assert "window" in why["revenue_7_days"] and "revenue_7_days" in why["rolling_share"]
    assert "source->customers" in why["customers_seen"]                                                # repeated rows: the link by name


@pytest.mark.parametrize("fmt,kind,want", [
    ({"type": "number", "decimal_places": {"type": "exact", "places": 3}}, "real", ("#,0.000", None)),
    ({"type": "number", "decimal_places": {"type": "max", "places": 2}, "hide_group_separator": True}, "real", ("0.##", None)),
    ({"type": "number", "decimal_places": {"type": "exact", "places": 0}}, "real", ("#,0", None)),
    ({"type": "currency", "currency_code": "sek"}, "fixed", (r"#,0.00 \S\E\K", None)),
    ({"type": "percentage"}, "real", ("#,0.00%", None)),
    ({"type": "byte"}, "int", ("#,0", "its format byte has no place in a model's format")),
    ({"type": "currency", "currency_code": '"] x'}, "fixed", ("#,0.00", "its currency code is not three letters")),
    (None, "count", ("#,0", None)), (None, "date", ("yyyy-mm-dd", None)),
])
def test_formats(fmt, kind, want):
    assert metrics.format_of(fmt, kind) == want


@pytest.mark.parametrize("text,says", [
    ("CREATE SEMANTIC VIEW v TABLES (a AS b", "expected"),
    ("CREATE SEMANTIC VIEW v TABLES (a AS b) METRICS (a.m AS SUM(a.x)) WHATEVER (", ""),
    ("CREATE SEMANTIC VIEW v", ""),
])
def test_a_broken_semantic_view_is_refused_with_words(text, says):
    with pytest.raises(semantic_ddl.DdlError) as e:
        semantic_ddl.read(text)
    assert says in str(e.value) and len(str(e.value)) > 10


@pytest.mark.parametrize("sql", ["SUM(", "SUM(a))", "1 +", "a b", "SUM(a) OVER (", "'x", "(" * 60 + "1" + ")" * 60, "x" * 5000, "SUM(a); DROP TABLE t", ""])
def test_sql_that_is_not_one_metric_is_held_back(sql):
    with pytest.raises(ms.Held):
        ms.parse(sql)


def _view(*metrics_):
    return ("name: v\ntables:\n  - name: orders\n    base_table: {database: d, schema: sales, table: orders}\n    primary_key: {columns: [order_id]}\n"
            "    metrics:\n" + "".join(f"      - {{name: m{i}, expr: {json.dumps(x)}}}\n" for i, x in enumerate(metrics_)))


def test_personal_columns_and_unknown_names_are_not_used():
    text = _view("SUM(nothing)", "COUNT(DISTINCT customers.email)", "SUM(amount) / 0")
    m = _layer(YAML, text)["model"]
    assert not _dax(m) and len(_why(m)) == 3


# ------------------------------------------------------------------ what the rows have to say ----------------------

def test_two_spellings_of_one_text_hold_the_metric_back():
    text = _text(YAML).replace("SUM(CASE WHEN customers.country = 'SE' THEN orders.amount END)", "COUNT(DISTINCT customers.country)")
    fine = _layer(YAML, text)["model"]
    held = _layer(YAML, text, change=["UPDATE SALES.CUSTOMERS SET COUNTRY='se' WHERE CUSTOMER_ID=3"])["model"]
    if "revenue_se" in _dax(fine):
        assert "upper and lower case" in _why(held)["revenue_se"]
    else:                                                          # a count across the link is held back before it is counted
        assert "orders_to_customers" in _why(fine)["revenue_se"]
    own = "name: v\ntables:\n  - name: c\n    base_table: {database: d, schema: sales, table: customers}\n    metrics:\n      - {name: countries, expr: COUNT(DISTINCT country)}\n"
    assert "countries" in _dax(_layer(YAML, own)["model"])
    for row in ("se", "SE "):
        m = _layer(YAML, own, change=[f"UPDATE SALES.CUSTOMERS SET COUNTRY='{row}' WHERE CUSTOMER_ID=3"])["model"]
        assert "countries" not in _dax(m) and "CUSTOMERS.COUNTRY" in _why(m)["countries"]


def test_more_than_four_decimals_hold_the_metric_back():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("SALES", "ORDERS", "AMOUNT", "decimal(18,6)", 1)], schema="SALES")
    con, execute = _rows("snowflake")
    rd = semantic.read_all([{"name": "v.yaml", "text": "name: v\ntables:\n  - name: orders\n    base_table: {database: d, schema: sales, table: orders}\n"
                                                      "    metrics:\n      - {name: total, expr: SUM(amount)}\n"}])
    ds = [{"file": "v.yaml", "dataset": "orders", "table": "ORDERS"}]
    good, bad = metrics.translate(rd, {"links": []}, ds, s)
    ok, says = metrics.counted(metrics.named(good, bad, s), bad, execute, "SALES", "sqlite")
    assert len(ok) == 1 and "four decimals" in says[0]
    con.execute("UPDATE SALES.ORDERS SET AMOUNT=1.123456 WHERE ORDER_ID=10")
    assert metrics.counted(ok, bad, execute, "SALES", "sqlite")[0] == [] and "more than four decimals" in bad[-1]["why"]
    assert metrics.counted(ok, bad, None, "SALES")[0] == [] and "has to be counted first" in bad[-1]["why"]
    con.close()


# ------------------------------------------------------------------ the comparison ----------------------------------

def _csv(rows):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["metric", "value"])
    w.writerows(rows.items())
    return out.getvalue()


def test_source_landed_and_model_numbers_are_compared_in_total_and_per_group():
    r = _layer(DDL, by="CUSTOMERS.COUNTRY")["reconcile"]
    assert r["by"] == "CUSTOMERS.COUNTRY" and set(r["counts"]) == {"waiting for the source's numbers"}
    assert "EVALUATE" in r["dax"] and "SUMMARIZECOLUMNS('CUSTOMERS'[COUNTRY]" in r["dax"] and "measure|revenue" in r["source_sql"]
    key = lambda p, x: "|".join([p, x["measure"], *([x["group"]] if "group" in x else [])])   # noqa: E731
    same = {key(p, x): x["landed"] for x in r["rows"] for p in ("measure", "model")}
    assert set(_layer(DDL, by="CUSTOMERS.COUNTRY", before=same)["reconcile"]["counts"]) == {"equal"}
    off = {**same, "measure|revenue": "181", "model|average_order|SE": "59"}
    off.pop("measure|revenue_since|NO")
    bad = {(x["measure"], x.get("group")): x for x in _layer(DDL, by="CUSTOMERS.COUNTRY", before=off)["reconcile"]["rows"] if x["verdict"] == "different"}
    assert set(bad) == {("revenue", None), ("average_order", "SE"), ("revenue_since", "NO")}
    assert bad[("revenue", None)]["source_against_landed"] == "differs by -1" and bad[("revenue", None)]["model_against_landed"] == "equal"
    assert bad[("revenue_since", "NO")]["source_against_landed"] == "one side is empty"


def test_the_source_query_runs_and_gives_what_the_landed_query_gives():
    """The query for the source, run on the same rows with the source's spelling (SQLite reads Snowflake's quoting); a whole number divided by a whole number keeps its decimals in Snowflake."""
    r = _layer(DDL, by="CUSTOMERS.COUNTRY")["reconcile"]
    con, _ = _rows("snowflake")
    got = dict(con.execute(r["source_sql"].replace("AS DECIMAL(38, 10)", "AS REAL").replace(" / NULLIF(", " * 1.0 / NULLIF(")).fetchall())
    con.close()
    out = _layer(DDL, by="CUSTOMERS.COUNTRY", before=got)["reconcile"]
    assert set(out["counts"]) == {"equal"}


@pytest.mark.parametrize("kind,a,b,want", [
    ("int", "5", "5.0", "equal"), ("int", "5", "6", "differs by 1"), ("fixed", "0.1", "0.1001", "differs by 0.0001"), ("count", None, "0", "equal"),
    ("int", None, "0", "one side is empty"), ("int", None, "", "equal"), ("real", "0.33333", "0.3333333", "equal"), ("real", "1.0", "1.001", "differs by 0.001"),
    ("real", "0.00001", "0.00002", "too small to tell"), ("real", "1e12", "1000000000100", "equal"), ("real", "x", "1", "not a number"),
    ("date", "2026-01-02 00:00:00", "2026-01-02", "equal"), ("date", "2026-01-02", "2026-01-03", "different")])
def test_the_tolerance_rule(kind, a, b, want):
    assert reconcile._same(kind, a, b) == want


@pytest.mark.parametrize("by,says", [("CUSTOMERS.EMAIL", "personal data"), ("CUSTOMERS.NOPE", "not table.column"), ("nonsense", "not table.column"), ("ORDERS.AMOUNT", "choose a column")])
def test_a_column_that_may_not_be_split_by_is_refused(by, says):
    with pytest.raises(ValueError, match=says):
        _layer(DDL, by=by)


def test_the_no_row_values_mode_refuses_by(monkeypatch):
    from fabric_backend import switches
    assert mt.check_by(" a.b ") == "a.b" and mt.check_by("") is None
    monkeypatch.setenv(switches.NO_ROW_VALUES, "1")
    with pytest.raises(ValueError, match="values of the column"):
        mt.check_by("a.b")
    monkeypatch.delenv(metrics.ENV)
    assert mt.check_by("a.b") is None                                # off: ignored, as an unknown argument


def test_the_answer_says_when_it_holds_the_values_of_a_column():
    con, execute = _rows("snowflake")
    e = {**export("snowflake"), DDL: _text(DDL)}
    real = metrics.count_sql
    try:
        plain = mt.compare_answer(e, "snowflake", {"rows|orders": "3"}, landed("snowflake"), execute, "SALES", "full")
        split = mt.compare_answer(e, "snowflake", {"rows|orders": "3"}, landed("snowflake"), execute, "SALES", "full", by="CUSTOMERS.COUNTRY")
    finally:
        con.close()
    assert real is metrics.count_sql and "no row value" in plain["values"]
    assert "CUSTOMERS.COUNTRY" in split["values"] and "no row value" not in split["values"]


# ------------------------------------------------------------------ create_semantic_model --------------------------

class Hosted:
    """The mocked workspace: what was sent, and the model it already has (its TMDL parts)."""
    def __init__(self, monkeypatch, source):
        self.sent, self.live = [], None
        con, execute = _rows(source)
        self.con = con
        monkeypatch.setattr(server, "_execute_factory", lambda item, tok: execute)
        monkeypatch.setattr(server.Schema, "from_sql", classmethod(lambda cls, ex, schema="dbo", with_keys=True: landed(source)))
        monkeypatch.setattr(server.requests, "get", lambda url, **k: Resp(200, {"value": [{"id": "sm-1", "displayName": "shop_model", "type": "SemanticModel"}]
                                                                               if self.live else []}))
        monkeypatch.setattr(server.requests, "post", self.post)

    def post(self, url, **k):
        if "getDefinition" in url:
            b64 = lambda t: base64.b64encode(t.encode()).decode()   # noqa: E731
            return Resp(200, {"definition": {"format": "TMDL", "parts": [{"path": p, "payload": b64(t), "payloadType": "InlineBase64"} for p, t in self.live.items()]}})
        self.sent.append((url, k.get("json")))
        return Resp(201, {"id": "sm-1"})


@pytest.fixture
def hosted(shop, monkeypatch):  # noqa: F811
    made = []

    def make(source="snowflake"):
        made.append(Hosted(monkeypatch, source))
        return made[-1]
    yield make
    for h in made:
        h.con.close()


def _create(source="snowflake", **kw):
    return json.loads(server.create_semantic_model("ws", "shop_lh", name="shop_model", schema=PLATFORM[source][0], **kw))


def test_the_dry_run_lists_each_measure_and_apart_from_them_what_is_not_carried_over(hosted):
    h = hosted()
    out = _create(metrics={DDL: _text(DDL)})
    assert "error" not in out, out
    m = out["metrics"]
    assert out["dry_run"] is True and h.sent == [] and m["says"].startswith("8 of 13 metrics become measures; 5 are not carried over")
    one = next(x for x in m["measures"] if x["metric"] == "average_order")
    assert one["source_text"] == "orders.revenue / orders.order_count" and one["table"] == "ORDERS" and one["dax"].startswith("VAR") and one["format"]
    assert one["description"].startswith("Revenue per order. Metric average_order from")
    assert {x["metric"] for x in m["not_carried_over"]} == {"order_count", "last_balance", "running", "rounded", "units_by_sku"}
    assert {(x["relationship"], x["status"]) for x in m["links"]} == {("orders_to_customers", "holds"), ("lines_to_orders", "holds"), ("lines_to_products", "orphans")}
    names = {x["name"] for x in out["summary"]["measures"]}
    assert {"revenue", "average_order"} <= names and "Total AMOUNT" not in names                  # the suggestion with the same DAX gave way
    assert "average_order = VAR" in out["parts"]["definition/tables/ORDERS.tmdl"]
    assert _create(metrics={DDL: _text(DDL)}) == out                                               # the same answer twice


def test_a_suggested_measure_with_the_same_dax_gives_way(hosted):
    hosted()
    plain = _create()
    out = _create(metrics={DDL: _text(DDL)})
    twin = [x for x in plain["summary"]["measures"] if x["expression"] == "SUM('ORDERS'[AMOUNT])"]
    left = out["metrics"].get("suggested_left_out", [])
    assert {x["name"] for x in twin} <= {x["name"] for x in left}
    assert sum(x["expression"] == "SUM('ORDERS'[AMOUNT])" for x in out["summary"]["measures"]) == 1
    assert "metrics" not in plain


def test_it_is_created_with_dry_run_false_only_and_with_the_same_parts(hosted):
    h = hosted()
    dry = _create(metrics={DDL: _text(DDL)})
    out = _create(metrics={DDL: _text(DDL)}, dry_run=False)
    assert out["result"]["status"] == "Succeeded" and len(h.sent) == 1
    sent = {p["path"]: base64.b64decode(p["payload"]).decode() for p in h.sent[0][1]["definition"]["parts"]}
    for k, v in dry["parts"].items():
        assert k not in sent or sent[k] == v


def test_a_measure_of_the_same_name_is_never_replaced_in_silence(hosted):
    h = hosted()
    dry = _create(metrics={DDL: _text(DDL)})
    h.live = {k: v.replace("measure revenue = SUM('ORDERS'[AMOUNT])", "measure revenue = SUM('ORDERS'[AMOUNT]) * 2") for k, v in dry["parts"].items()}
    out = _create(metrics={DDL: _text(DDL)})
    clash = out["metrics"]["same_name"]["measures"]
    assert [(x["measure"], x["in_the_model_now"], x["decided"]) for x in clash] == [("revenue", "SUM('ORDERS'[AMOUNT]) * 2", None)]
    stop = _create(metrics={DDL: _text(DDL)}, dry_run=False)
    assert stop["kind"] == "already_exists" and "revenue" in stop["error"] and h.sent == []
    skipped = _create(metrics={DDL: _text(DDL), "skip": ["Revenue"]})
    assert "same_name" not in skipped["metrics"] and "revenue" in {x["metric"] for x in skipped["metrics"]["not_carried_over"]}
    done = _create(metrics={DDL: _text(DDL), "replace": ["Revenue"]}, dry_run=False)
    assert done["result"]["status"] == "Succeeded" and len(h.sent) == 1 and "updateDefinition" in h.sent[0][0]


def test_a_model_that_cannot_be_read_stops_the_update(hosted, monkeypatch):
    h = hosted()
    h.live = {"x": "y"}
    monkeypatch.setattr(server.requests, "post", lambda url, **k: h.sent.append(url) if "getDefinition" not in url else Resp(403, {"errorCode": "InsufficientScopes"}))
    out = _create(metrics={DDL: _text(DDL)}, dry_run=False)
    assert out["kind"] == "already_exists" and "could not be read" in out["error"] and h.sent == []


def test_databricks_and_chosen_tables(hosted):
    hosted("databricks")
    out = _create("databricks", metrics={MV: _text(MV)}, tables=["orders"])
    why = {x["metric"]: x["why"] for x in out["metrics"]["not_carried_over"]}
    assert "customers is not one of the tables this model is made of" in why["swedish_share"]
    assert {x["name"] for x in out["metrics"]["measures"]} == {"Total revenue", "orders_placed", "Average order", "paid_share"}
    assert "Total amount" in {x["name"] for x in out["summary"]["measures"]}                       # a suggestion with other DAX stays beside them


@pytest.mark.parametrize("given,says", [
    ({"a.txt": "hello"}, "is not a semantic file"), ({"replace": ["x"]}, "no semantic file"), ({DDL: "CREATE SEMANTIC VIEW x TABLES ("}, "metrics:"),
    (["a"], "give {file name: text}"), ({"v.yaml": "a: 1", "skip": "x"}, "list of measure names"), ({"v.yaml": "- just\n- a list"}, "metrics:")])
def test_a_wrong_argument_is_refused_before_fabric_is_asked(hosted, monkeypatch, given, says):
    hosted()
    monkeypatch.setattr(server, "_connected", lambda *a, **k: pytest.fail("asked"))
    out = _create(metrics=given)
    assert out["kind"] == "bad_input" and says in out["error"]


def test_hostile_texts_stay_inside_their_line(hosted):
    """A description or a name from a file cannot open a new object in the model's files."""
    hosted()
    text = _view("SUM(amount)").replace("name: m0, expr", 'name: "m0", description: "x\\n\\tmeasure evil = 1\\u2028table t", expr')
    out = _create(metrics={"v.yaml": text})
    lines = out["parts"]["definition/tables/ORDERS.tmdl"].splitlines()
    assert not any(x.strip().startswith(("measure evil", "table t")) for x in lines) and any("measure evil = 1" in x and "///" in x for x in lines)


# ------------------------------------------------------------------ the switch --------------------------------------

def _props(tool):
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    return set((getattr(tools[tool], "inputSchema", None) or getattr(tools[tool], "input_schema", None))["properties"])


def test_off_the_arguments_are_not_listed_and_ignored(hosted, monkeypatch):
    assert "metrics" in _props("create_semantic_model")
    compare = type("T", (), {"name": "migration_compare", "inputSchema": {"properties": {"by": {}, "before": {}}},
                             "model_copy": lambda self, update=None, **k: type("T", (), {"name": self.name, **(update or {})})()})()
    assert metrics.listing([compare]) == [compare] and metrics.PARAMS["migration_compare"] == ("by",)
    monkeypatch.delenv(metrics.ENV)
    assert "metrics" not in _props("create_semantic_model")
    h = hosted()
    assert _create(metrics={DDL: _text(DDL)}) == _create() and h.sent == []


def test_it_needs_the_older_switch_too(monkeypatch):
    assert metrics.on({semantic.ENV: "1", metrics.ENV: "1"}) and not metrics.on({metrics.ENV: "1"}) and not metrics.on({semantic.ENV: "1"})


def test_off_a_semantic_view_in_sql_is_not_read_and_nothing_new_is_in_the_answer(monkeypatch):
    monkeypatch.delenv(metrics.ENV)
    files = {"v.sql": _text(DDL)}
    assert semantic.split(files)[1] == []
    layer = _layer(YAML)
    assert "reconcile" not in layer and "descriptions" not in layer["model"] and "average_order" not in _dax(layer["model"])


# ------------------------------------------------------------------ the size of an answer ---------------------------

def test_a_long_comparison_leaves_out_equal_rows_first_and_never_half_a_query():
    r = {"counts": {"equal": 2, "different": 1}, "rows": [{"verdict": "different"}, {"verdict": "equal"}, {"verdict": "equal"}], "source_sql": "S" * 500, "dax": "D" * 300}
    size = lambda n: lambda x: len(json.dumps(x)) < n   # noqa: E731
    assert reconcile.fit(r, size(5000)) is r
    a = reconcile.fit(r, size(len(json.dumps(r))))
    assert a["rows"] == [{"verdict": "different"}] and a["equal_not_listed"] == 2 and a["source_sql"] == r["source_sql"]
    b = reconcile.fit(r, size(700))
    assert b["source_sql"] is None and b["dax"] == r["dax"] and "left out whole" in b["too_long"]


def test_a_long_dry_run_counts_what_it_does_not_list(hosted):
    hosted()
    many = _view(*[f"SUM(amount) / NULLIF(COUNT(order_id), {i})" for i in range(1, 400)])
    text = server.create_semantic_model("ws", "shop_lh", name="shop_model", schema="SALES", metrics={"v.yaml": many})
    m = json.loads(text)["metrics"]
    assert len(m["measures"]) + m["measures_not_listed"] + len(m.get("not_carried_over", [])) + m.get("not_carried_over_not_listed", 0) == 399
