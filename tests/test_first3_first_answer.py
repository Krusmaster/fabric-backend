"""FIRST3 (27 December 2026): from the first page to a first answer on your own tables, for a person who has only names,
only exports, or is waiting for an admin's approval. All data here is invented; nothing calls Fabric."""
import json
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import browser_check, server
from fabric_backend.browser_check import analyze
from fabric_backend.platforms.local import is_columns_list, parse_columns
from fabric_backend.registration_flow import admin_consent_html

ORDERS = [("orders", "order_id"), ("orders", "customer_id"), ("customers", "customer_id"), ("customers", "name")]
LINK = {("orders", "customer_id", "customers")}


def _names(found):
    return [(t, c) for t, c, _ in found]


def _links(r):
    return {(x["source"], x["source_cols"][0], x["target"]) for x in r["relationships"]}


@pytest.fixture(scope="module")
def client():
    with TestClient(server.build_app(), follow_redirects=False) as c:
        yield c


DDL = """/* script */
CREATE TABLE [dbo].[orders](
  [order_id] [int] IDENTITY(1,1) NOT NULL, -- the key, a number
  [customer_id] [int] NULL,
  CONSTRAINT [PK_orders] PRIMARY KEY CLUSTERED ([order_id] ASC)
) ON [PRIMARY]
GO
create table if not exists dbo.customers (customer_id bigint primary key, name varchar(20) default ('a,b'))
"""


@pytest.mark.parametrize("text", [
    "\n".join(f"dbo.{t}.{c}" for t, c in ORDERS),
    "\n".join(f"shop.dbo.{t}.{c} int" for t, c in ORDERS),
    "\n".join(f"[dbo].[{t}].[{c}]" for t, c in ORDERS),
    "\n".join(f'"{t}"."{c}"' for t, c in ORDERS),
    "\n".join(f"`dbo`.`{t}`.`{c}`," for t, c in ORDERS),
    DDL,
    "TABLE_NAME\tCOLUMN_NAME\tDATA_TYPE\tTABLE_SCHEMA\n" + "\n".join(f"{t}\t{c}\tint\tdbo" for t, c in ORDERS),
    "\n".join(f"{t}\t{c}\tint\tdbo" for t, c in ORDERS),                   # the page's query, copied without its headers
])
def test_the_names_a_fabric_user_has_give_the_same_two_tables_and_their_link(text):
    assert _names(parse_columns(text)) == ORDERS
    assert _links(analyze("columns", text=text)) == LINK


def test_types_come_with_a_create_table_script_and_constraints_do_not_become_columns():
    assert [y for _, _, y in parse_columns(DDL)] == ["int", "int", "bigint", "varchar"]
    text = "CREATE TABLE t ([a, b] decimal(10, 2), total AS (x * 2), INDEX ix (total), FOREIGN KEY (total) REFERENCES u (id))"
    assert parse_columns(text) == [("t", "a, b", "decimal"), ("t", "total", "")]


def test_a_table_name_in_two_schemas_stays_two_tables():
    assert {t for t, _, _ in parse_columns("sales.orders.id\ndbo.orders.id\ndbo.items.id")} == {"sales_orders", "dbo_orders", "items"}
    text = "TABLE_SCHEMA,TABLE_NAME,COLUMN_NAME\nsales,orders,id\ndbo,orders,id"
    assert {t for t, _, _ in parse_columns(text)} == {"sales_orders", "dbo_orders"}


def test_table_dot_column_lists_read_as_before():
    assert parse_columns("orders.id int\norders.ship.to") == [("orders", "id", "int"), ("orders", "ship.to", "")]
    assert parse_columns("Customer.No.\nCustomer.Name") == [("Customer", "No.", ""), ("Customer", "Name", "")]


@pytest.mark.parametrize("name,data", [
    ("columns.csv", ("TABLE_SCHEMA,TABLE_NAME,COLUMN_NAME\n" + "\n".join(f"dbo,{t},{c}" for t, c in ORDERS)).encode()),
    ("tables.sql", DDL.encode()),
    ("tables.sql", DDL.encode("utf-16")),
])
def test_one_dropped_file_that_lists_columns_is_read_as_the_list(name, data):
    r = analyze("files", files=[(name, data)])
    assert _links(r) == LINK
    assert any("read as a list of columns" in n for n in r["source"]["notes"])


def test_a_table_of_data_is_never_taken_for_a_columns_list():
    assert not is_columns_list("table;column;value\n1;2;3") and not is_columns_list("order_id,customer_id\n1,2")
    assert [t["name"] for t in analyze("files", files=[("orders.csv", b"order_id,table\n1,4\n2,5\n")])["tables"]] == ["orders"]


@pytest.mark.parametrize("kind,files,text,says", [
    ("files", [("orders.parquet", b"PAR1")], "", ("orders.parquet", "CSV")),
    ("files", [("report.pbix", b"PK")], "", ("report.pbix", "CSV")),
    ("files", [("notes.txt", b"hello there")], "", ("notes.txt", "list of columns")),
    ("files", [("q.sql", b"select 1")], "", ("q.sql", "CREATE TABLE")),
    ("files", [("broken.xlsx", b"not a workbook")], "", ("broken.xlsx", "save it again")),
    ("files", [("empty.csv", b"")], "", ("empty.csv", "header row")),
    ("files", [], "", ("no file was chosen",)),
    ("columns", None, "order_id\ncustomer_id", ("each column needs its table", "table.column")),
])
def test_a_failed_read_says_what_to_do_in_plain_words(kind, files, text, says):
    r = analyze(kind, files=files, text=text)
    out = json.dumps(r, ensure_ascii=False)
    assert r["failed"] is True and not r["tables"]
    for s in says:
        assert s in out
    assert not re.search(r"\w+(Error|Exception|ZipFile)\b|/tmp|check-\w{6,}|ODBC", out)


def test_a_read_that_worked_is_not_marked_failed():
    assert "failed" not in analyze("sample")


def test_the_page_says_done_and_counts_a_check_only_when_something_was_read(client):
    js = client.get("/static/check.js").text
    assert 'if (!r.result.failed) ping("done"' in js and 'if (r.result.failed) say("Could not read ' in js
    assert "r.coverage.text) : null)" not in js                 # replaceChildren(null) writes the word "null"


def test_check_shows_a_fabric_user_the_query_and_its_answer_reads(client):
    page = client.get("/check").text
    sql = re.search(r'<code id="check-fabric-sql">(.*?)</code>', page, re.S).group(1)
    assert "INFORMATION_SCHEMA.COLUMNS" in sql and "learn.microsoft.com" in page
    columns = re.search(r"SELECT (.*)", sql).group(1).split(", ")
    assert columns[:3] == ["TABLE_NAME", "COLUMN_NAME", "DATA_TYPE"]      # so a paste without headers reads too
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE)\b", sql)


def test_waiting_for_an_approval_is_not_a_dead_end(client):
    body = admin_consent_html("Krusgraph", "AADSTS65001", "sign in again here.", "")
    assert "While you wait" in body and 'href="/check"' in body
    for path in ("/ways", "/choose", "/support", "/getting-started"):
        main = re.search(r"<main.*?</main>", client.get(path).text, re.S).group(0)
        assert 'href="/check"' in main, path


def test_no_file_is_left_behind(monkeypatch, tmp_path):
    monkeypatch.setattr(browser_check.tempfile, "tempdir", str(tmp_path))
    for f in (("x.xlsx", b"no"), ("orders.csv", b"a,b\n1,2"), ("t.sql", DDL.encode())):
        analyze("files", files=[f])
    assert not list(tmp_path.iterdir())
