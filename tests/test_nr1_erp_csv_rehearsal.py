"""NR1 (30 November 2026): the rehearsal of a one-day pilot with an ERP customer on CSV exports, offline.

The route of the day: the exports go to Files/connect/<table>/, the load notebook (fabric_backend/connect_files.py)
loads them into bronze.<table>, then plan_backend, validate_plan, the semantic model and report dry runs. Here:

- the fixture files and the committed notebook are what tests/erp_csv_rehearsal.py writes, and the notebook generated
  from the files reads them with the right delimiter, decimal comma and types (leading zeros kept as text);
- the hosted server's own tools run on the rows the notebook loads (tests/test_b3_connect_files_spark.py checks on a
  local Spark that bronze holds exactly erp_csv_rehearsal.rows()), with only the outer seams replaced as in
  tests/wb15_fake.py: Fabric's REST readers, the SQL endpoint (SQLite with those rows in a schema `bronze`) and the
  tokens. Nothing reaches Fabric; a POST, PATCH, PUT or DELETE fails the test.

Not covered offline: list_sources (Fabric's item list), the creating calls and verify_build (they read the built items
back), and anything about Fabric's own Spark runtime, Delta tables or the SQL endpoint's sync. docs/PILOT-REHEARSAL.md
is the live run."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
import requests

import erp_csv_rehearsal as r
from fabric_backend import connect_files as cf
from fabric_backend import model_compare, report, server
from fabric_backend.platforms import local
from fabric_backend.schema import Schema

LAKEHOUSE = {"id": "aaaaaaaa-0000-0000-0000-00000000e001", "displayName": "rehearsal_lh", "type": "Lakehouse",
             "schemas_enabled": True}
MODEL_ID = "bbbbbbbb-0000-0000-0000-00000000e002"
SQL_TYPES = {"bigint": "BIGINT", "string": "TEXT", "double": "REAL", "date": "DATE"}


def test_the_committed_files_and_notebook_are_what_the_generator_writes():
    for name, data in r.files().items():
        assert (r.CONNECT / name).read_bytes() == data, name
    assert sorted(p.relative_to(r.CONNECT).as_posix() for p in r.CONNECT.rglob("*") if p.is_file()) == sorted(r.files())
    assert r.NOTEBOOK.read_text(encoding="utf-8") == r.notebook_text()


def test_the_exports_are_shaped_as_planned_with_the_traps_in_them():
    raw = r.files()
    assert raw["artiklar/artiklar.csv"].startswith(b"\xef\xbb\xbf")                          # UTF-8 with a byte order mark
    with pytest.raises(UnicodeDecodeError):
        raw["kunder/kunder.csv"].decode("utf-8")                                             # windows-1252: å is one byte
    assert "Ågrens".encode("cp1252") in raw["kunder/kunder.csv"]
    head = raw["orderhuvud/orderhuvud.csv"].decode("utf-8").splitlines()
    assert head[0] == "ordernr;kundnr;orderdatum;leveransdatum;saljare;valuta;ordervarde"
    assert head[1].split(";")[2] == "2026-09-09" and " " in head[1].split(";")[6] and "," in head[1].split(";")[6]
    rows = r.rows()
    assert [k[0] for k in rows["kunder"]].count(r.DUPLICATE_CUSTOMER) == 2
    assert r.ORPHAN_ORDER in {x[0] for x in rows["orderrader"]} - {h[0] for h in rows["orderhuvud"]}
    assert set(r.TWIN_ARTICLES) <= {a[0] for a in rows["artiklar"]}
    for h in rows["orderhuvud"]:                                                             # the header total is its rows' sum
        assert h[6] == sum(x[5] for x in rows["orderrader"] if x[0] == h[0])
    assert 200 <= sum(len(v) for v in rows.values()) <= 1000


def test_the_notebook_generated_from_the_files_reads_them_with_the_right_settings():
    schema, settings, notes = cf.schema_from_files(r.CONNECT)
    assert settings == {"delimiter": ";", "encoding": "auto", "decimal_comma": True, "date_format": ""}
    assert {t.name: [(c.name, c.data_type) for c in t.columns] for t in schema} == r.COLUMNS
    assert notes == ["encodings differ between files (artiklar/artiklar.csv: UTF-8, kunder/kunder.csv: windows-1252, "
                     "orderhuvud/orderhuvud.csv: UTF-8, orderrader/orderrader.csv: UTF-8); ENCODING \"auto\" reads each file as it is"]
    cells = [(c["cell_type"], "".join(c["source"])) for c in json.loads(r.NOTEBOOK.read_text(encoding="utf-8"))["cells"]]
    params = cells[1][1]
    for line in ('DELIMITER = ";"', 'ENCODING = "auto"', "DECIMAL_COMMA = True", 'DATE_FORMAT = ""', 'BRONZE_SCHEMA = \'bronze\''):
        assert line in params, line
    assert "('artikelnr', 'string')" in cells[2][1]                                         # 000120 stays 000120
    assert [c for k, c in cells[3:-1]] == [f"load({t!r})" for t in sorted(r.COLUMNS)]


def test_the_command_writes_the_notebook_and_says_what_it_read(tmp_path, capsys):
    out = tmp_path / "load.ipynb"
    assert cf.main([str(r.CONNECT), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == r.notebook_text()
    printed = capsys.readouterr().out
    assert "5 table(s), delimiter ';', decimal comma True" in printed and "artikelnr string" in printed
    py = tmp_path / "load.py"
    assert cf.main([str(r.CONNECT), "--out", str(py), "--no-schemas"]) == 0
    assert py.read_text(encoding="utf-8").startswith("# Fabric notebook source") and "SCHEMAS_ENABLED = False" in py.read_text()


def test_wrong_csv_settings_are_refused_before_a_notebook_is_written():
    schema = cf.schema_from_files(r.CONNECT)[0]
    with pytest.raises(ValueError, match="one character"):
        cf.spec(schema, csv={"delimiter": ";;"})
    with pytest.raises(ValueError, match="encoding is one of"):
        cf.spec(schema, csv={"encoding": "utf-7"})
    with pytest.raises(ValueError, match="csv takes"):
        cf.spec(schema, csv={"quote": "'"})


# ---- the tool sequence on the loaded rows ------------------------------------------------------------------------------

class _Response:
    ok, headers, status_code = True, {}, 200

    def __init__(self, body=None):
        self._body = body if body is not None else {"value": []}
        self.text = json.dumps(self._body)
        self.content = self.text.encode()

    def json(self):
        return self._body

    def raise_for_status(self):
        return None


def _bronze():
    """(Schema, execute) over erp_csv_rehearsal.rows() in SQLite, typed as the notebook loads them."""
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS bronze")
    info = []
    for t, cols in r.COLUMNS.items():
        con.execute(f"CREATE TABLE bronze.[{t}] (" + ", ".join(f"[{c}] {SQL_TYPES[k]}" for c, k in cols) + ")")
        con.executemany(f"INSERT INTO bronze.[{t}] VALUES ({','.join('?' * len(cols))})",
                        [tuple(float(v) if isinstance(v, Decimal) else v.isoformat() if hasattr(v, "isoformat") else v
                               for v in row) for row in r.rows()[t]])
        info += [("bronze", t, c, k, i) for i, (c, k) in enumerate(cols, 1)]
    return Schema.from_information_schema(info, schema="bronze"), local._sqlite_execute(con)


@pytest.fixture
def fabric(monkeypatch):
    db = ThreadPoolExecutor(max_workers=1)                  # SQLite answers only in the thread that opened it
    schema, raw = db.submit(_bronze).result()
    parts = {}

    def execute(sql, *a, **k):
        return db.submit(raw, sql, *a, **k).result()

    def get(url, *a, **k):
        u = str(url)
        if u.rstrip("/").endswith(f"/lakehouses/{LAKEHOUSE['id']}"):
            return _Response({**LAKEHOUSE, "properties": {"defaultSchema": "dbo", "sqlEndpointProperties": {
                "id": "ep-1", "connectionString": "rehearsal.datawarehouse.fabric.microsoft.com", "provisioningStatus": "Success"}}})
        if u.endswith("/items") or "/items?" in u or u.endswith("/semanticModels") or u.endswith("/reports"):
            return _Response({"value": [{"id": MODEL_ID, "displayName": "erp_model", "type": "SemanticModel"}] if parts else []})
        return _Response()

    def no_write(*a, **k):
        raise AssertionError(f"NR1: a write was attempted: {a[:1]}")
    monkeypatch.setattr(requests, "get", get)
    for verb in ("post", "patch", "put", "delete"):
        monkeypatch.setattr(requests, verb, no_write)
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "limiter", None)
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "w-rehearsal")
    monkeypatch.setattr(server, "_resolve_source", lambda workspace, source, headers: dict(LAKEHOUSE))
    monkeypatch.setattr(server, "_execute_factory", lambda item, token: execute)
    monkeypatch.setattr(server, "_item_names", lambda workspace, ctx: [])
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: [{"schema": "bronze", "tables": len(schema)}])
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", lambda ex, name: schema)
    monkeypatch.setattr(server, "_item_definition_parts", lambda workspace, route, item_id, headers, fmt=None: parts)
    return parts


def call(tool, **kw):
    return json.loads(getattr(server, tool)(workspace="rehearsal", **kw))


def test_the_tool_sequence_finds_the_keys_and_links_and_reports_every_trap_with_counts(fabric):
    # plan_backend: every key and link of the exports, from the Swedish names
    p = call("plan_backend", source="rehearsal_lh", schema="bronze")
    assert {t: (k["columns"], k["rule"]) for t, k in p["keys"].items()} == {
        "kunder": (["kundnr"], "K2"), "artiklar": (["artikelnr"], "K2"), "orderhuvud": (["ordernr"], "K2"),
        "leveranser": (["leveransnr"], "K2"), "orderrader": (["ordernr", "radnr"], "K5")}
    assert sorted((x["source"], tuple(x["source_cols"]), x["target"], x["rule"]) for x in p["relationships"]) == [
        ("leveranser", ("ordernr",), "orderhuvud", "R2"), ("orderhuvud", ("kundnr",), "kunder", "R2"),
        ("orderrader", ("artikelnr",), "artiklar", "R2"), ("orderrader", ("ordernr",), "orderhuvud", "R2")]
    assert not p["ambiguous"] and p["keys"]["kunder"]["evidence"] == "counted, not unique"

    # validate_plan: the duplicate customer, the orphan order row and the header total, each with its count
    v = call("validate_plan", source="rehearsal_lh", schema="bronze", detail="full")
    assert v["summary"] == "Keys: 4 of 5 hold, 1 fails. Links: 2 of 4 hold, 2 fail."
    by_key = {k["table"]: k for k in v["keys"]}
    assert by_key["kunder"]["verdict"] == "not unique: 1 duplicate rows (40 distinct values in 41 rows)"     # duplicate_key
    assert by_key["artiklar"]["verdict"] == "unique in all 60 rows"                         # leading_zeros: 004711 and 4711 as text
    assert by_key["orderrader"]["verdict"] == "unique in all 319 rows"
    by_link = {(x["source"], x["target"]): x for x in v["relationships"]}
    orphan = by_link[("orderrader", "orderhuvud")]                                          # orphan_row
    assert (orphan["rows_with_value"], orphan["orphans"], orphan["verdict"]) == (319, 1, "1 of 319 rows (0.3%) point at nothing")
    assert orphan["recount"] == ("318 of 319 rows with a value match as written; trimming spaces, folding case and stripping "
                                 "leading zeros match no more")
    assert by_link[("orderhuvud", "kunder")]["verdict"] == ("holds for all 120 rows with a value; but the target key of kunder "
                                                           "is not unique, so a row can match more than one")
    assert by_link[("orderrader", "artiklar")]["orphans"] == 0
    doubled = {(f["header"], f["line"]): f for f in v["amount_levels"]["findings"]}         # header_total
    f = doubled[("orderhuvud", "orderrader")]
    assert f["amount_columns"] == ["ordervarde"]
    assert {k: f["rows_per_header"][k] for k in ("headers", "max_lines", "orphan_lines")} == {"headers": 120, "max_lines": 4,
                                                                                            "orphan_lines": 1}
    assert doubled[("orderhuvud", "leveranser")]["rows_per_header"]["max_lines"] == 1      # one delivery per order: nothing doubles yet

    # create_semantic_model, dry run: five tables, four active relationships, the header total summed once per order
    m = call("create_semantic_model", source="rehearsal_lh", schema="bronze", name="erp_model")
    assert m["dry_run"] is True
    s = m["summary"]
    assert (s["tables"], s["relationships_active"], s["relationships_not_expressible"], s["composite_keys"]) == (5, 4, 0, ["orderrader"])
    assert s["roles"] == {"kunder": "dimension", "artiklar": "dimension", "orderhuvud": "fact", "orderrader": "fact", "leveranser": "fact"}
    total = next(x for x in s["measures"] if x["name"] == "Total ordervarde")
    assert total["table"] == "orderhuvud" and "SUM('orderhuvud'[ordervarde])" in total["expression"]
    assert "summarizeBy: none" in total["why"]
    tmdl = m["parts"]["definition/tables/orderhuvud.tmdl"]
    column = tmdl[tmdl.index("column ordervarde"):]
    assert "summarizeBy: none" in column[:column.index("\n\n") if "\n\n" in column else len(column)]


def test_the_report_dry_run_on_the_drafted_model_never_sums_the_header_total_over_order_rows(fabric):
    m = call("create_semantic_model", source="rehearsal_lh", schema="bronze", name="erp_model")
    fabric.update(m["parts"])                               # the model as Fabric would hand it back after the create
    rp = call("create_report", model="erp_model", name="erp_report")
    assert rp["dry_run"] is True and rp["report"]["pages"] == 1 and rp["rest"]["method"] == "POST"
    fields = [x for v in rp["report"]["visuals"] for x in v["fields"]]
    assert fields and all("[" in x for x in fields)
    assert "orderhuvud[ordervarde]" not in fields           # the header total never as a column summed over rows
    # NR1 finding, kept visible: the default page shows counts and units (Total antal), not an amount; the amount
    # measures exist in the model (Total belopp, Total ordervarde) and are put on a card by hand on the day
    assert "orderrader[Total antal]" in fields and not [x for x in fields if "belopp" in x or "ordervarde" in x]


def test_k2_leaves_the_header_number_of_a_line_table_to_k5_from_names_alone():
    from fabric_backend.infer import plan
    schema = cf.schema_from_files(r.CONNECT)[0]
    p = plan(schema)
    assert p.keys["orderrader"] == (["ordernr", "radnr"], "K5") and p.keys["orderhuvud"] == (["ordernr"], "K2")
    assert ("orderrader", ["ordernr"], "orderhuvud") in [(x.source, x.source_cols, x.target) for x in p.relationships]
    # without a line number the old reading stays: ordernr is the key of a table whose name starts with order
    s = Schema.from_information_schema([("bronze", "orderrader", "ordernr", "bigint", 1), ("bronze", "orderrader", "artikelnr", "nvarchar", 2),
                                        ("bronze", "orderhuvud", "ordernr", "bigint", 1)], schema="bronze")
    assert plan(s).keys["orderrader"] == (["ordernr"], "K2")
