"""MEET1 (29 December 2026): the docs page found on the error text "Can't determine relationships between the fields".

What must hold: the page renders at its short address under Answers and is linked from its neighbours; every SQL block
on it runs in SQLite on the rows the page shows and returns the numbers the text states; the figure draws those rows and
those two sums to scale; what the page says Krusgraph does is what the code does; every statement about Power BI links
to learn.microsoft.com with the date it was read. No network and no Fabric."""
from __future__ import annotations

import html
import re
import sqlite3

import pytest
from starlette.testclient import TestClient

from fabric_backend import browser_check, meet_figure, pages, paths, query_check, semantic_model, server
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table
from test_docs3_forum_pages import BANNED

PATH = "/docs/answers/cant-determine-relationships"
TITLE = 'What does "Can\'t determine relationships between the fields" mean?'
INFO = {"workspace_id": "w", "item_id": "i", "item_name": "demo_lh", "item_kind": "Lakehouse", "schema": "dbo", "sql_endpoint": "x.datawarehouse.fabric.microsoft.com",
        "sql_db": "demo_lh", "schemas_enabled": True}


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


@pytest.fixture(scope="module")
def page(client):
    return next(x for x in pages.docs_pages() if x["path"] == PATH)


@pytest.fixture(scope="module")
def sql(page):
    return re.findall(r"```sql\n(.*?)```", page["md"], re.S)


@pytest.fixture(scope="module")
def crm():
    i, s = "int", "varchar"
    return plan(Schema({"customers": Table("customers", [Column("customer_id", i), Column("name", s)]),
                        "contact_info": Table("contact_info", [Column("contact_id", i), Column("customer_id", i), Column("channel", s)]),
                        "invoices": Table("invoices", [Column("invoice_id", i), Column("customer_id", i), Column("amount", i)])}, "dbo"))


def _norm(s: str) -> str:
    return " ".join(s.split())


def test_the_page_stands_under_answers_and_is_found_on_the_error_s_words(client, page):
    assert page["title"] == TITLE and page["group"] == "Answers" and page["depth"] == 2
    r = client.get(PATH)
    assert r.status_code == 200 and "{{" not in r.text and "&lt;!--" not in r.text
    assert "Can't determine relationships between the fields" in html.unescape(re.search(r"<title>(.*?)</title>", r.text, re.S).group(1))
    assert page["md"].count("**Short answer:**") == 1 and "**With Krusgraph:**" in page["md"] and "What it does not do:" in page["md"]
    assert f'href="{PATH}"' in client.get("/docs").text and f'href="{PATH}"' in client.get("/docs/answers").text
    assert f"<loc>https://krusgraph.test{PATH}</loc>" in client.get("/sitemap.xml").text
    for src in ("/docs/answers/total-is-not-the-sum-of-the-rows", "/docs/explore-and-check/check-sql-from-an-agent"):
        assert f'href="{PATH}"' in client.get(src).text, src
    for link in re.findall(r"\]\((/[^)#\s]*)", page["md"]):
        assert client.get(link).status_code == 200, link
    assert "/docs/answers/" + pages._slug(TITLE) not in {x["path"] for x in pages.docs_pages()}      # one address


def test_every_sql_block_gives_the_numbers_of_the_text(page, sql):
    con = sqlite3.connect(":memory:")
    con.executescript("CREATE TABLE customers(customer_id, name); CREATE TABLE contact_info(contact_id, customer_id, channel);"
                      "CREATE TABLE invoices(invoice_id, customer_id, amount);")
    con.executemany("INSERT INTO customers VALUES (?,?)", meet_figure.CUSTOMERS)
    con.executemany("INSERT INTO contact_info VALUES (?,?,?)", meet_figure.CONTACTS)
    con.executemany("INSERT INTO invoices VALUES (?,?,?)", meet_figure.INVOICES)
    assert [con.execute(q).fetchall() for q in sql] == [
        [(220,)], [(370,)], [("email", 220), ("phone", 150)], [("Alpha AB", 2, 150), ("Beta AB", 1, 70)]]
    text = _norm(page["md"])
    for said in ("220 on the row email and 150 on the row phone", "The rows add up to 370 and the total is 220",
                 "Alpha AB has 2 contacts and 150, Beta AB has 1 contact and 70, and the total is 3 and 220",
                 "The join has 5 pairs of rows"):
        assert said in text, said
    names = dict(meet_figure.CUSTOMERS)                          # the table on the page is the same rows
    for (k, c, ch), (i, c2, a) in zip(meet_figure.CONTACTS, meet_figure.INVOICES):
        assert f"| {k}, {ch} | {names[c]} | | {i}, amount {a} | {names[c2]} |" in page["md"]


def test_the_figure_draws_the_rows_and_the_two_sums_to_scale(client):
    assert (meet_figure.ONCE, meet_figure.JOINED, meet_figure.PAIRS) == (220, 370, 5)
    page_html = client.get(PATH).text
    for narrow in (False, True):
        svg = meet_figure.svg(narrow)
        assert svg in page_html and "#" not in svg.replace("&#", "")          # colours from site.css only, so dark mode follows
        bars = [float(w) for w in re.findall(r'<rect x="2" y="\d+" width="([\d.]+)" height="28"', svg)]
        assert len(bars) == 2 and abs(bars[0] / bars[1] - 220 / 370) < 0.002
        assert svg.count('class="mp-l mp-l1"') == 4 and svg.count('class="mp-l mp-l2"') == 2
        assert min(map(float, re.findall(r'font-size="([\d.]+)"', svg))) >= 13
    css = client.get("/static/site.css").text
    for cls in set(re.findall(r"\b(mp-[a-z]+\d?)\b", meet_figure.svg())):
        assert f".{cls}" in css, cls


def test_what_the_page_says_krusgraph_does_is_what_the_code_does(page, sql, crm):
    text = _norm(page["md"])
    assert paths.join_path(crm, "contact_info", "invoices")["paths"][0]["fan_out"] in text
    kinds = []
    for q in sql:
        out = query_check.check(crm, q)
        assert out["status"] == "read"
        kinds.append([w["kind"] for w in out["fan_out"]])
    assert kinds == [[], ["meet_in_parent"], [], []]
    w = query_check.check(crm, sql[1])["fan_out"][0]
    assert w["shared_key"] == "customers.customer_id" and "EXISTS" in w["do_instead"]
    by_channel = query_check.check(crm, "SELECT k.channel, SUM(i.amount) FROM contact_info k JOIN customers c ON c.customer_id = k.customer_id "
                                        "JOIN invoices i ON i.customer_id = c.customer_id GROUP BY k.channel")
    assert by_channel["fan_out"] == [] and "k.channel" in by_channel["not_judged"][0]["reason"]
    files = semantic_model.draft(crm, INFO, "crm")["parts"]
    rels = next(v for k, v in files.items() if k.endswith("relationships.tmdl"))
    assert rels.count("\nrelationship ") + rels.startswith("relationship ") == 2 and "customers.customer_id" in rels
    assert "bothDirections" not in rels and "toCardinality: many" not in rels


def test_the_browser_check_shows_the_keys_and_links_and_takes_no_query():
    def csv(head, rows):
        return "\n".join([head, *(",".join(map(str, r)) for r in rows)]).encode()
    out = browser_check.analyze("files", [("customers.csv", csv("customer_id,name", meet_figure.CUSTOMERS)),
                                          ("contact_info.csv", csv("contact_id,customer_id,channel", meet_figure.CONTACTS)),
                                          ("invoices.csv", csv("invoice_id,customer_id,amount", meet_figure.INVOICES))])
    assert {(r["source"], r["target"]) for r in out["relationships"]} == {("contact_info", "customers"), ("invoices", "customers")}
    assert "query_check" not in out and "meet_in_parent" not in str(out)


def test_power_bi_statements_are_sourced_and_the_round_s_words_are_absent(page):
    md = page["md"]
    links = re.findall(r"https://learn\.microsoft\.com/[^)\s]+", md)
    assert {x.split("/")[-1] for x in links} == {"desktop-create-and-manage-relationships", "relationships-many-to-many",
                                                 "relationships-troubleshoot", "relationships-bidirectional-filtering",
                                                 "crossfilter-function-dax"}
    assert md.count("read 29 December 2026") >= 4 and "Our conclusion for the example" in md and "written by us" in md
    text = re.sub(r"https?://\S+", " ", md)
    for bad in BANNED + [r"\bnot (?:yet )?(?:tried|tested|run)\b", r"\bunverified\b"]:
        assert not re.search(bad, text, re.I), bad
