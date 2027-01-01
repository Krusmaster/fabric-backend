"""Round CHKSRC1 (1 January 2027): /check for data in Snowflake, Databricks, MySQL or MariaDB, each behind a switch of its
own (fabric_backend/check_sources/, static/sources/, docs/CHECK-SOURCES.md).

tests/fixtures/chksrc1/<engine>/ is what tools/check_sources_live.py --record wrote for one invented shop with planted
faults: MySQL 8.0 and MariaDB 10.11 servers of its own, Apache Spark in place of Databricks, DuckDB in place of Snowflake.
Nothing here needs any of them, and a change to the SQL fails until it is run again.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from npm_fixture import axe_core
from starlette.testclient import TestClient

from fabric_backend import check_postgres, check_sources as C, pages, server
from fabric_backend.check_sources import flow, page
from live_server import live_server

TESTS = Path(__file__).parent
ROOT = TESTS.parent
FIX = TESTS / "fixtures" / "chksrc1"
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SHOTS = os.environ.get("CHKSRC1_SHOTS", "")
ENGINES = {"mysql": "mysql", "mariadb": "mysql", "databricks": "databricks", "snowflake": "snowflake"}     # recording -> database
DBS = tuple(C.ENV)


def read(engine: str, name: str) -> str:
    return (FIX / engine / name).read_text(encoding="utf-8")


EXPORT = {e: read(e, "export.json") for e in ENGINES}
COUNTS = {e: read(e, "counts.txt") for e in ENGINES}
RUN = {e: json.loads(read(e, "run.json")) for e in ENGINES}


def ask(engine: str, step: str, text: str | None = None, **more) -> dict:
    return C.answer({"database": ENGINES[engine], "step": step, "text": EXPORT[engine] if text is None else text, **more})


def everything(engine: str, text: str | None = None) -> list[str]:
    return [c["id"] for c in ask(engine, "map", text)["count"]]


def result(engine: str, text: str | None = None, counts: str | None = None, **more) -> dict:
    return ask(engine, "result", text, counts=COUNTS[engine] if counts is None else counts, **more)


def by_name(engine: str, **more) -> dict[str, dict]:
    return {i["what"].lower(): i for i in result(engine, **more)["items"]}


TYPE = {"mysql": ("bigint", "varchar"), "databricks": ("bigint", "string"), "snowflake": ("NUMBER", "TEXT")}


def made(db: str, tables: dict, keys=(), links=(), rows=10, flags: dict | None = None, kind=None, at=("8.0.1", None, "shop"), types: dict | None = None) -> str:
    """An export as the query writes it. tables: {name: [columns]}; keys: (table, name, type, [columns]); links: (table,
    name, [columns], schema, target, [columns])."""
    kind = kind or {"mysql": "BASE TABLE", "databricks": "MANAGED", "snowflake": "BASE TABLE"}[db]
    flag = {"mysql": "InnoDB", "databricks": "managed", "snowflake": ""}[db]
    body = {"at": list(at), "n": [], "tables": [[t, kind, rows, (flags or {}).get(t, flag)] for t in tables],
            "columns": [[t, i, c, (types or {}).get((t, c), TYPE[db][0]), "YES", None] for t, cs in tables.items() for i, c in enumerate(cs, 1)],
            "keys": [[t, n, k, i, c, ""] for t, n, k, cs in keys for i, c in enumerate(cs, 1)],
            "links": [[t, n, i, c, s, to, tc] for t, n, cs, s, to, tcs in links for i, (c, tc) in enumerate(zip(cs, tcs), 1)]}
    body["n"] = [len(body[k]) for k in flow.ROWS]
    return json.dumps({"format": flow.FORMAT, "version": 1, "engine": db, "export": body, "end": 1}, ensure_ascii=False)


def many(db: str, n: int = 200) -> str:
    """n tables that all point at the one before them, and a table whose name is markup."""
    tables = {f"thing{i}": ["id", f"thing{i - 1}_id"] for i in range(1, n + 1)}
    return made(db, {"<img src=x onerror=alert(1)>": ["id", "thing1_id"], **tables}, rows=5)


# ------------------------------------------------------------------ the switches ---------------------------------------

@pytest.fixture
def client():
    with TestClient(server.build_app(), base_url="https://testserver") as c:
        yield c


@pytest.fixture(autouse=True)
def all_off(monkeypatch):
    for env in (*C.ENV.values(), check_postgres.ENV):
        monkeypatch.delenv(env, raising=False)


PLACES = ("/check", "/docs/systems/mysql", "/docs/systems/snowflake-databricks")


def test_off_every_page_the_worker_and_the_files_are_as_without_the_round(monkeypatch, client):
    worker = (pages.STATIC_DIR / "check-worker.js").read_bytes()
    first = {p: client.get(p).text for p in PLACES}
    for value in ("", "0", "no", "off", "false"):
        for env in C.ENV.values():
            monkeypatch.setenv(env, value)
        assert {p: client.get(p).text for p in PLACES} == first
        assert client.get("/check/worker.js").content == worker
        for name in ("sources.js", "sources.css"):
            assert client.get(f"/static/sources/{name}").status_code == 404
    assert "Where is your data?" not in first["/check"] and "sources" not in re.sub(r"/blog/\S+", "", first["/check"]).split('id="check-drop"')[0][-400:]
    assert not any("CHECK_" in t or "{{" in t for t in first.values())
    with monkeypatch.context() as m:
        m.setattr(page, "apply", lambda body, head: (body, head))
        assert client.get("/check").text == first["/check"]
    for name in ("mysql", "snowflake-databricks"):                       # the page is its file without the blocks
        src = (ROOT / "fabric_backend" / "page_templates" / "systems" / f"{name}.md").read_text(encoding="utf-8")
        gone = re.sub(r"\{\{#IF CHECK_\w+\}\}.*?\{\{/IF\}\}", "", src, flags=re.S)
        assert "without Fabric" in src and "without Fabric" not in gone and "without-fabric" not in first[f"/docs/systems/{name}"]
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]                # the new files are not in it
    assert '"static/sources/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


@pytest.mark.parametrize("keys", [("snowflake",), ("databricks",), ("mysql",), DBS])
@pytest.mark.parametrize("postgres", [False, True])
def test_each_switch_adds_its_own_choice_and_nothing_else(monkeypatch, client, keys, postgres):
    if postgres:
        monkeypatch.setenv(check_postgres.ENV, "1")
    off, off_worker, csp = client.get("/check").text, client.get("/check/worker.js").text, client.get("/check").headers["content-security-policy"]
    for k in keys:
        monkeypatch.setenv(C.ENV[k], "1")
    assert C.on() == keys
    on, v = client.get("/check"), page.version()
    back = on.text.replace(f'<link rel="stylesheet" href="/static/sources/sources.css?v={v}">', "") \
                  .replace(f'<script src="/static/sources/sources.js?v={v}" defer></script>\n', "").replace(f"?cs={v}&amp;", "?")
    a = back.index('    <div class="src" id="sources">')
    b = back.index('    <details class="pg" id="postgres">' if postgres else '    <div class="check-box" id="check-drop"')
    assert (back[:a] + back[b:]).split() == off.replace('"></head>', '">\n</head>').split()      # the head's last line stands alone when it is there
    html = back[a:b]
    assert re.findall(r'name="src-where" value="(\w+)"', html) == ["files", *keys] + (["postgres"] if postgres else [])
    assert html.count("Where is your data?") == 1
    for k in DBS:
        assert (f'id="src-sql-{k}"' in html) == (k in keys) and (f"not affiliated with {page.GUIDE[k]['not']}." in html) == (k in keys)
    w = client.get("/check/worker.js").text
    assert w.replace(page.WORKER_JS, "") == off_worker and w.count('kind === "sources"') == 1
    assert on.headers["content-security-policy"] == csp and "connect-src 'none'" in csp
    for name, kind in (("sources.js", "javascript"), ("sources.css", "css")):
        assert kind in client.get(f"/static/sources/{name}").headers["content-type"]
    for k in keys:                                                       # the link under the panel leads to words that are there
        where, anchor = page.GUIDE[k]["docs"].split("#")
        assert f'id="{anchor}"' in client.get(where).text


def test_postgresqls_own_panel_answers_and_bytes_are_as_before_the_common_part_was_taken_out():
    fix = TESTS / "fixtures" / "supa1"
    e, c = ((fix / n).read_text(encoding="utf-8") for n in ("export.json", "counts.txt"))
    a = lambda **k: check_postgres.answer({"text": e, **k})
    ids = [x["id"] for x in a(step="map")["count"]]
    said = [a(step="map"), a(step="count", chosen=ids), a(step="result", counts=c), check_postgres.panel_html(), check_postgres.WORKER_JS, check_postgres.version()]
    # the hash was taken with the file as it was on main before this round
    assert hashlib.sha256(json.dumps(said, default=str, ensure_ascii=False).encode()).hexdigest() == "069d1b34642e767e3176689e60c955a42d207ea3c8c97312161c87c974aafdf1"


def test_the_page_says_what_the_code_does(client):
    html = page.panel_html(DBS, True)
    js = (pages.STATIC_DIR / "sources" / "sources.js").read_text(encoding="utf-8")
    code = "\n".join(line for line in js.splitlines() if not line.lstrip().startswith("//"))
    assert "is not sent to" in html and "it is not saved" in html and "never asks for a password, a key or a connection string" in html
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function", "fetch(", "XMLHttpRequest", "sendBeacon",
                "WebSocket", "localStorage", "sessionStorage", "document.cookie", "indexedDB", "http://", "https://"):
        assert bad not in code, bad
    assert re.findall(r"new Image\(\)\.src = ([^;]+);", code) == ['"/check/event?e=done&k=real" + (++state.maps === 1 ? "&n=1" : "")']
    assert "<form" not in html and 'type="password"' not in html and html.count('autocomplete="off"') == html.count("<textarea") == 2
    assert html.count("It reads the chosen tables from end to end") == 3 and html.count("It reads no row and changes nothing") == 3
    assert "hive_metastore" in html and "MyISAM" in html
    docs = "".join((ROOT / "fabric_backend" / "page_templates" / "systems" / f"{n}.md").read_text(encoding="utf-8") for n in ("mysql", "snowflake-databricks"))
    shown = "".join(re.findall(r"\{\{#IF CHECK_\w+\}\}(.*?)\{\{/IF\}\}", docs, re.S))
    for w in ("integrated with", "works with", "partner", "proven", "seamless", "one-click", "not tried", "not run", "official", "verified", "faster", "certified", "credits", "price"):
        assert w not in (html + js + shown).lower(), w


def test_the_style_uses_the_sites_tokens_and_no_lilac():
    css = (pages.STATIC_DIR / "sources" / "sources.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css) and "--lav" not in css
    site = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    assert all(f"--{u}:" in site for u in re.findall(r"var\(--([a-z0-9-]+)", css))


# ------------------------------------------------------------------ the SQL that ran ------------------------------------

def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("engine", ENGINES)
def test_the_sql_written_today_is_the_sql_that_ran(engine):
    run, db = RUN[engine], C.databases()[ENGINES[engine]]
    again = "run python tools/check_sources_live.py " + engine + " --record"
    assert sha(db.export_sql()) == run["first_query"], again
    assert [sha(q["sql"]) for q in ask(engine, "count", chosen=everything(engine))["queries"]] == run["counting_query"], again
    r = result(engine)
    assert [sha(x["text"]) for x in r["sql"]] == run["proposed"], again
    assert {x["what"]: sha(x["sql"]) for x in r["look"]} == {k: v["sql"] for k, v in run["broken_rows"].items()}, again


@pytest.mark.parametrize("engine", ENGINES)
def test_the_queries_read_and_count_and_write_nothing(engine):
    writes = re.compile(r"\b(insert|update|delete|drop|truncate|create|grant|merge|copy|call|alter|set|use|lock)\b", re.I)
    first = C.databases()[ENGINES[engine]].export_sql()
    sql = [q["sql"] for q in ask(engine, "count", chosen=everything(engine))["queries"]]
    for text in [first, *sql, *(x["sql"] for x in result(engine)["look"])]:
        code = re.sub(r"'[^']*'|`(?:[^`]|``)*`|\"(?:[^\"]|\"\")*\"", "x", re.sub(r"^\s*--.*$", "", text, flags=re.M))
        assert not writes.search(code), writes.search(code)
        assert code.count(";") == 1 and code.rstrip().endswith(";")      # one statement, so one result to copy
    for text in sql:                                                     # nothing leaves the counting query but COUNT and SUM
        assert set(re.findall(r"AS m\d", text)) and text.count("AS krusgraph_count") == 1
        assert re.findall(r"CAST\(([^ )]+)|TO_VARCHAR\(([^ )]+)", text) and all(re.fullmatch(r"c\.m\d", a or b) for a, b in re.findall(r"CAST\(([^ )]+)|TO_VARCHAR\(([^ )]+)", text))


# what the shop's planted faults are, once for all four
FAULTS = {
    "invoice(id)": ("broken", {"rows": 200, "nulls": 2, "distinct": 195}),
    "orders(customer_id) -> customers": ("broken", {"rows": 500, "empty": 0, "partly": 0, "orphans": 7, "many": 0}),
    "order_items(order_id) -> orders": ("broken", {"rows": 1002, "empty": 0, "partly": 0, "orphans": 2, "many": 0}),
    "invoiceline(invoiceid) -> invoice": ("broken", {"rows": 100, "empty": 0, "partly": 0, "orphans": 0, "many": 2}),
    "shipments(order_id, line_no) -> order_items": ("holds", {"rows": 60, "empty": 3, "partly": 2, "orphans": 0, "many": 0}),
    "categories(parent_id) -> categories": ("holds", {"rows": 12, "empty": 2, "partly": 0, "orphans": 0, "many": 0}),
    "customers(id)": ("holds", {"rows": 100, "nulls": 0, "distinct": 100}),
    "order_items(order_id, line_no)": ("holds", {"rows": 1002, "nulls": 0, "distinct": 1002}),
    "group(order_id) -> orders": ("holds", {"rows": 10, "empty": 0, "partly": 0, "orphans": 0, "many": 0}),
    "labels(product_id) -> products": ("not_counted", None),
}


@pytest.mark.parametrize("engine", ENGINES)
def test_the_same_shop_gives_the_same_answer_in_every_database(engine):
    got = by_name(engine)
    assert {k: (got[k]["status"], got[k]["counted"]) for k in FAULTS} == FAULTS
    plain = lambda e: {k.replace("payment's `log\" åäö", "payment_log"): v["counted"] for k, v in by_name(e).items()
                       if v["table"].lower() not in ("visits", "old_notes", "codes", "carts")}
    assert plain(engine) == plain("mysql")
    assert sorted(RUN[engine]["broken_rows"]) and [r.split("\t") for r in RUN[engine]["broken_rows"][next(k for k in RUN[engine]["broken_rows"] if k.lower().startswith("orders("))]["rows"]] \
        == [[str(i), str(9000 + i)] for i in range(1, 8)]


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
def test_on_the_server_no_row_changed_and_the_added_keys_are_there_after(engine):
    run, r = RUN[engine], result(engine)
    assert run["orders_before"] == run["orders_after"] and (engine == "mariadb") == ("MariaDB" in run["version"])
    after = ask(engine, "map", read(engine, "after.json"))
    added = len(re.findall(r"^ALTER TABLE", r["sql"][1]["text"], re.M))
    assert added and sum(x["declared"] for x in after["links"]) == added + sum(x["declared"] for x in ask(engine, "map")["links"])
    assert all(t["key_rule"] == "declared" for t in after["tables"] if t["name"] != "Invoice")
    assert ask(engine, "map")["label"] == {"mysql": "MySQL", "mariadb": "MariaDB"}[engine]


def test_five_minutes_is_asked_of_mysql_only_where_it_is_understood():
    assert "MAX_EXECUTION_TIME(300000)" in ask("mysql", "count", chosen=["l1"])["queries"][0]["sql"]
    assert "MAX_EXECUTION_TIME" not in ask("mariadb", "count", chosen=["l1"])["queries"][0]["sql"]


# ------------------------------------------------------------------ what a tool puts around the cell --------------------

def _csv(cell: str, head: str, sep: str = ",") -> str:
    f = io.StringIO()
    csv.writer(f, delimiter=sep, quoting=csv.QUOTE_ALL).writerows([[head], [cell]])
    return f.getvalue()


FORMS = {
    "the cell": lambda c, h: c,
    "a header and the cell": lambda c, h: f"{h}\n{c}\n",
    "JSON rows": lambda c, h: json.dumps([{h: c}], ensure_ascii=False, indent=1),
    "JSON rows, in capitals": lambda c, h: json.dumps([{h.upper(): c}]),
    "CSV": lambda c, h: _csv(c, h),
    "CSV with a mark": lambda c, h: "\ufeff" + _csv(c, h),
    "TSV": lambda c, h: _csv(c, h, "\t"),
    "Markdown": lambda c, h: f"| {h} |\n| --- |\n| {c} |\n",
    "a cell between quotes": lambda c, h: "'" + c.replace("\\", "\\\\").replace("'", "\\'") + "'",
    "phpMyAdmin's JSON export": lambda c, h: json.dumps([{"type": "header"}, {"type": "database", "name": "shop"}, {"type": "table", "name": "x", "data": [{h: c}]}]),
    "mysql --batch": lambda c, h: f"{h}\n" + c.replace("\\", "\\\\"),
    "the mysql client": lambda c, h: f"+{'-' * 20}+\n| {h} |\n+{'-' * 20}+\n| {c} |\n+{'-' * 20}+\n1 row in set (0.01 sec)\n",
    "the mysql client, \\G": lambda c, h: f"*************************** 1. row ***************************\n{h}: {c}\n1 row in set (0.01 sec)\n",
    "text around it": lambda c, h: f"Done.\n\n{c}\n\nRows: 1",
}


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("engine", ENGINES)
def test_every_way_a_tool_copies_the_two_results(engine, form):
    cell = json.dumps(json.loads(EXPORT[engine]), ensure_ascii=False)     # one line, as the query writes it
    assert ask(engine, "map", FORMS[form](cell, "krusgraph_export")) == ask(engine, "map")
    counts = " ".join(COUNTS[engine].split())
    assert result(engine, counts=FORMS[form](counts, "krusgraph_count")) == result(engine)


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
@pytest.mark.parametrize("name", ["paste_table.txt", "paste_vertical.txt", "paste_batch.txt"])
def test_what_the_mysql_client_itself_printed(engine, name):
    assert ask(engine, "map", read(engine, name)) == ask(engine, "map")


# ------------------------------------------------------------------ cut, wrong and hostile ------------------------------

@pytest.mark.parametrize("engine", ENGINES)
def test_a_cut_result_is_seen_wherever_it_is_cut(engine):
    cell = json.dumps(json.loads(EXPORT[engine]), ensure_ascii=False)
    for at in (60, 120, len(cell) // 3, len(cell) // 2, len(cell) - 40, len(cell) - 9, len(cell) - 1):
        r = ask(engine, "map", cell[:at])
        assert not r["ok"] and ("cut" in r["says"] or "not whole" in r["says"]), (at, r["says"])
    doc = json.loads(cell)                                               # a list that lost a row, as with a limit
    for k in flow.ROWS:
        less = json.loads(cell)
        less["export"][k].pop()
        r = ask(engine, "map", json.dumps(less))
        assert not r["ok"] and "not whole" in r["says"]
    counts = " ".join(COUNTS[engine].split())
    for at in range(30, len(counts) - 1, 97):
        assert not result(engine, counts=counts[:at], chosen=everything(engine))["ok"], at
    assert doc["end"] == 1


@pytest.mark.parametrize("text", ["mysql://shop:hunter2@db.example.com/shop", "mariadb+pymysql://a:hunter2@x/y", "jdbc:databricks://adb.example.net:443;PWD=hunter2",
                                  "snowflake://u:hunter2@acc/db", "Server=x;Password=hunter2;", "token dapi" + "0123456789abcdef" * 2,
                                  "-----BEGIN PRIVATE KEY-----\nhunter2"])
@pytest.mark.parametrize("db", DBS)
def test_a_password_a_token_or_a_connection_string_is_refused_and_never_repeated(db, text):
    for a in (ask(db, "map", text), result(db, counts=text)):
        assert not a["ok"] and a["kind"] == "secret" and "hunter2" not in a["says"] and "0123456789" not in a["says"]


@pytest.mark.parametrize("db,text,words", [
    ("mysql", " ", "Nothing is pasted"), ("mysql", '{"a": 1}', "not the result"), ("mysql", "ERROR 1046 (3D000): No database selected", "No database was chosen"),
    ("mysql", "ERROR 1305 (42000): FUNCTION shop.JSON_ARRAYAGG does not exist", "MySQL 5.7.22 or MariaDB 10.5"),
    ("mysql", "ERROR 3024 (HY000): Query execution was interrupted, maximum statement execution time exceeded", "after five minutes"),
    ("mysql", "ERROR 1142 (42000): SELECT command denied to user", "may not read"),
    ("snowflake", "000606 (57P03): No active warehouse selected in the current session.", "No warehouse"),
    ("snowflake", "SQL compilation error: Object 'X' does not exist or not authorized.", "did not find the tables"),
    ("databricks", "[SCHEMA_NOT_FOUND] The schema `hive_metastore`.`information_schema` cannot be found.", "hive_metastore has none"),
    ("databricks", "[TABLE_OR_VIEW_NOT_FOUND] The table or view `information_schema`.`tables` cannot be found.", "Unity Catalog"),
    ("databricks", "something: error", "error message from your tool"),
    ("snowflake", EXPORT["mysql"], "result of the MySQL or MariaDB query"), ("mysql", EXPORT["databricks"], "result of the Databricks query"),
    ("mysql", COUNTS["mysql"], "counting query"), ("mysql", '{"format": "krusgraph-db-export"}', "another query"),
])
def test_a_wrong_paste_gets_a_plain_answer(db, text, words):
    r = ask(db, "map", text)
    assert not r["ok"] and words in r["says"] and "Traceback" not in r["says"]


def test_no_database_or_schema_chosen_and_nothing_found_are_said():
    none = json.loads(made("mysql", {}))
    none["export"]["at"][2] = None
    assert "No schema was chosen" in ask("mysql", "map", json.dumps(none))["says"] and "USE" in ask("mysql", "map", json.dumps(none))["says"]
    for db in DBS:
        assert "found no table" in ask(db, "map", made(db, {}))["says"]
    assert C.answer({"database": "oracle", "step": "map"})["ok"] is False and C.answer(None)["ok"] is False


def test_json_that_is_not_as_the_query_writes_it_never_raises():
    good = json.loads(EXPORT["mysql"])
    def with_(path, value):
        doc = json.loads(json.dumps(good))
        at = doc
        for p in path[:-1]:
            at = at[p]
        at[path[-1]] = value
        return json.dumps(doc)
    for path, value in ((("version",), 2), (("export",), []), (("export", "n"), None), (("export", "n"), ["x"] * 4), (("export", "tables"), {}), (("export", "tables", 0), ["a"]),
                        (("export", "tables", 0, 0), {"a": 1}), (("export", "tables", 0, 2), "many"), (("export", "columns", 0, 1), "first"), (("export", "at"), "shop"),
                        (("export", "columns", 0, 3), None), (("export", "keys", 0, 0), "nowhere"), (("more",), 1)):
        r = ask("mysql", "map", with_(path, value))
        assert isinstance(r["ok"], bool) and (r["ok"] or r["says"])
    for text in ("[" * 5000, '{"format":"krusgraph-check-export"' * 50, "\x00", "{}", "[]", '"x"', "1"):
        assert not ask("mysql", "map", text)["ok"]
    assert "over 2 MB" in ask("mysql", "map", "x" * (3 * 1024 * 1024))["says"]


@pytest.mark.parametrize("engine", ENGINES)
def test_counts_that_are_wrong_or_from_another_export(engine):
    counts = COUNTS[engine]
    says = lambda c, **k: result(engine, counts=c, **k)["says"]
    tag = counts.split("|")[1]
    assert "another export" in says(counts.replace(tag, "00000000-000000000000"))
    assert "two runs" in says(counts + "\n" + counts.replace("orphans=7", "orphans=8"))
    assert result(engine, counts=counts + "\n" + counts) == result(engine)
    assert "as the query writes" in says(counts.replace("|t2|", "|l9|", 1)) or "numbers the query writes" in says(counts.replace("|t2|", "|l9|", 1))
    assert "first query" in says(EXPORT[engine]) and "not the result" in says("hello")
    gone = "\n".join(line for line in counts.splitlines() if "|l2|" not in line)
    assert "is missing" in says(gone, chosen=everything(engine)) and result(engine, counts=gone)["ok"]


ODD = ["o'brien", 'say "hi"', "back`tick", "semi;colon -- x", "slash\\n", "select", "Order Å Ä Ö", "日本", "a b  c", "*/ x /*", "$$", "%s", "<b>bold</b>", "{{x}}", "a$(b)"]


@pytest.mark.parametrize("db", DBS)
def test_odd_names_are_quoted_in_sql_and_harmless_in_comments(db):
    tables = {n: ["id", f"{ODD[i - 1]} id"] for i, n in enumerate(ODD)}
    text = made(db, tables, keys=[(n, f"pk {n}", "PRIMARY KEY", ["id"]) for n in ODD], links=[(n, f"fk {n}", [f"{ODD[i - 1]} id"], "shop", ODD[i - 1], ["id"]) for i, n in enumerate(ODD)])
    m = ask(db, "map", text)
    assert m["ok"] and {t["name"] for t in m["tables"]} == set(ODD) and len(m["links"]) == len(ODD)
    sql = ask(db, "count", text, chosen=everything(db, text))["queries"][0]["sql"]
    q = C.databases()[db].quote
    left = {c["table"] for c in m["count"] if c["why_not"]}
    assert all(q(n) in sql for n in ODD if n not in left) and left <= ({"{{x}}", "o'brien"} if db == "databricks" else set()) | ({"<b>bold</b>"} if db == "databricks" else set()) | left & {"a$(b)"}
    assert ("{{" in sql) == (db != "databricks")                          # Databricks' editor reads {{ }} as a parameter
    for line in sql.splitlines():
        if line.lstrip().startswith("--"):
            assert not re.search(r"[;'\"`\\*$]", line), line               # some clients look for these in comments too
    body = re.sub(r"^\s*--.*$", "", sql, flags=re.M)
    mark = '"' if db == "snowflake" else "`"
    assert body.count(mark) % 2 == 0


@pytest.mark.parametrize("db", DBS)
def test_a_name_with_a_line_break_or_one_that_differs_by_case_only_is_left_out_with_the_reason(db):
    bad = "x\n; DROP TABLE y; --"
    text = made(db, {bad: ["id"], "orders": ["id", "x_id"], "Orders": ["id"]}, links=[("orders", "f", ["x_id"], "shop", bad, ["id"])])
    m = ask(db, "map", text)
    assert any("line break" in x for x in m["left_out"]) and any("by case only" in x for x in m["left_out"])
    assert "DROP" not in ask(db, "count", text, chosen=everything(db, text))["queries"][0]["sql"]
    text = made(db, {"orders": ["id", "x\n; DROP TABLE y; --_id"], "a": ["id"]}, keys=[("orders", "u", "UNIQUE", ["x\n; DROP TABLE y; --_id"])])
    assert any("line break" in (c["why_not"] or "") for c in ask(db, "map", text)["count"])


@pytest.mark.parametrize("db", DBS)
def test_two_hundred_tables_are_listed_and_counted_in_parts_that_say_which_is_missing(db):
    text = many(db)
    m = ask(db, "map", text)
    assert len(m["tables"]) == 201 and len(m["drawn"]) == 24 and sum(c["ticked"] for c in m["count"]) == flow.MAX_TICKED
    assert all(c["kind"] == "link" for c in m["count"] if c["ticked"])    # the links first: their counts say the most
    ids = everything(db, text)
    q = ask(db, "count", text, chosen=ids)
    assert len(q["queries"]) == -(-len(ids) // flow.MAX_PARTS) and [x["n"] for x in q["queries"]] == list(range(1, len(q["queries"]) + 1))
    assert all(f"query {x['n']} of {x['of']}" in x["sql"] for x in q["queries"])
    tag = re.search(r"\|([0-9a-f]{8}-[0-9a-f]{12})\|", q["queries"][0]["sql"]).group(1)
    def answer(x):
        parts = re.findall(r"^  -- ([tkl]\d+), (key|link)", x["sql"], re.M)
        return " ".join([f"{flow.MARK}|{tag}|q{x['n']}of{x['of']}|end=1"] + [
            f"{flow.MARK}|{tag}|{p}|" + ("rows=5|nulls=0|distinct=5|" if k == "key" else "rows=5|empty=0|partly=0|orphans=0|many=0|") + "end=1" for p, k in parts])
    whole = result(db, text, "\n".join(answer(x) for x in q["queries"]), chosen=ids)
    assert whole["ok"] and whole["missing"] is None and whole["counts"]["holds"] == len(ids)
    some = result(db, text, answer(q["queries"][1]), chosen=ids)
    assert some["ok"] and some["missing"].startswith("The result of query 1 and 3") and some["counts"]["holds"] == flow.MAX_PARTS


# ------------------------------------------------------------------ what each database does with keys -------------------

def one(db: str, text: str, numbers: dict[str, str]) -> dict:
    """The result of `numbers` ({part: metrics}) for the export `text`."""
    sql = ask(db, "count", text, chosen=list(numbers))["queries"][0]["sql"]
    tag = re.search(r"\|([0-9a-f]{8}-[0-9a-f]{12})\|", sql).group(1)
    return result(db, text, " ".join([f"{flow.MARK}|{tag}|q1of1|end=1"] + [f"{flow.MARK}|{tag}|{p}|{v}|end=1" for p, v in numbers.items()]), chosen=list(numbers))


def test_a_declared_key_is_taken_for_granted_only_where_it_is_enforced():
    tables = {"customers": ["id"], "orders": ["id", "customer_id"]}
    keys = [("customers", "pk", "PRIMARY KEY", ["id"])]
    links = [("orders", "fk", ["customer_id"], "shop", "customers", ["id"])]
    enforced = lambda db, **k: {c["what"]: c["enforced"] for c in ask(db, "map", made(db, tables, keys, links, **k))["count"]}
    link = "orders(customer_id) -> customers"
    assert enforced("mysql") == {"customers(id)": True, "orders(id)": False, link: False}     # old rows are not looked at
    assert enforced("databricks") == enforced("snowflake") == {"customers(id)": False, "orders(id)": False, link: False}
    hybrid = enforced("snowflake", flags={"customers": "hybrid", "orders": "hybrid"})
    assert hybrid == {"customers(id)": True, "orders(id)": False, link: True}


def test_a_link_to_another_schema_or_catalog_is_shown_as_outside():
    for db, where in (("mysql", "crm"), ("databricks", "main.crm"), ("snowflake", "CRM.PUBLIC")):
        m = ask(db, "map", made(db, {"orders": ["id", "customer_id"]}, links=[("orders", "fk", ["customer_id"], where, "customers", ["id"])]))
        assert [o["target"] for o in m["outside"]] == [where + ".customers"] and not m["links"] and "1 more link points outside" in m["says"]


def test_types_and_collations_that_do_not_compare_are_named_and_not_counted():
    tables = {"customers": ["id"], "orders": ["id", "customer_id"]}
    why = lambda db, mine, theirs: next(c["why_not"] for c in ask(db, "map", made(db, tables, types={("orders", "customer_id"): mine, ("customers", "id"): theirs}))["count"] if c["kind"] == "link")
    for db in DBS:
        number, text = TYPE[db]
        assert why(db, number, number) is None and "turn one into the other" in why(db, text, number)
    assert why("mysql", "int", "bigint unsigned") is None and "not compared as a key" in why("mysql", "json", "json")
    assert "not compared as a key" in why("snowflake", "VARIANT", "NUMBER") and "not compared as a key" in why("databricks", "struct<a:int>", "bigint")
    assert why("databricks", "string", "varchar(10)") is None and "collation" in why("databricks", "string collate UTF8_LCASE", "string")
    doc = json.loads(made("mysql", tables, types={("orders", "customer_id"): "varchar", ("customers", "id"): "varchar"}))
    for c, name in zip(doc["export"]["columns"], ("utf8mb4_bin", "utf8mb4_bin", "utf8mb4_0900_ai_ci")):
        c[5] = name
    link = next(c for c in ask("mysql", "map", json.dumps(doc))["count"] if c["kind"] == "link")
    assert "utf8mb4_0900_ai_ci" in link["why_not"] and "utf8mb4_bin" in link["why_not"]


def test_mysql_a_link_is_proposed_only_where_a_foreign_key_can_be():
    tables, held = {"customers": ["id"], "orders": ["id", "customer_id"]}, {"t1": "rows=5|nulls=0|distinct=5", "t2": "rows=5|nulls=0|distinct=5", "l1": "rows=5|empty=0|partly=0|orphans=0|many=0"}
    ok = one("mysql", made("mysql", tables), held)
    assert ["ADD PRIMARY KEY", "FOREIGN KEY"] == [w for s, w in zip(ok["sql"], ("ADD PRIMARY KEY", "FOREIGN KEY")) if w in s["text"]] and not ok["not_proposed"]
    for more, words in (({"flags": {"orders": "MyISAM"}}, "only InnoDB"), ({"flags": {"customers": "InnoDB,partitioned"}}, "partitioned"),
                        ({"types": {("orders", "customer_id"): "int"}}, "same type"), ({"types": {("orders", "customer_id"): "bigint unsigned"}}, "same type")):
        r = one("mysql", made("mysql", tables, **more), held)
        assert len(r["sql"]) == 1 and words in " ".join(r["not_proposed"]), more
    # a unique index on an expression or on the start of a column
    doc = json.loads(made("mysql", tables, keys=[("customers", "on_part", "UNIQUE", ["id"]), ("orders", "odd", "UNIQUE", ["id"])]))
    doc["export"]["keys"][0][5], doc["export"]["keys"][1][4] = "prefix", None
    m = ask("mysql", "map", json.dumps(doc))
    assert any("built on an expression" in x for x in m["left_out"])
    assert ask("mysql", "map", made("mysql", {"a": ["id"]}, kind="SEQUENCE"))["tables"] == []
    assert "another system" in ask("mysql", "map", made("mysql", {"a": ["id"]}, flags={"a": "FEDERATED"}))["count"][0]["why_not"]


def test_a_unique_key_may_be_empty_and_a_primary_key_may_not():
    text = made("databricks", {"customers": ["id", "email"]}, keys=[("customers", "u", "UNIQUE", ["email"])])
    m = {c["what"]: c["id"] for c in ask("databricks", "map", text)["count"]}
    r = one("databricks", text, {m["customers(email)"]: "rows=5|nulls=2|distinct=3"})
    assert next(i for i in r["items"] if i["what"] == "customers(email)")["status"] == "holds" and "which a unique key allows" in json.dumps(r)
    r = one("databricks", text, {m["customers(email)"]: "rows=5|nulls=2|distinct=2"})
    assert r["counts"]["broken"] == 1 and "1 row repeats a key another row already has" in r["items"][0]["says"]


def test_snowflake_rows_that_the_role_does_not_see_and_a_key_with_rely():
    doc = json.loads(made("snowflake", {"CUSTOMERS": ["ID"]}, keys=[("CUSTOMERS", "PK", "PRIMARY KEY", ["ID"])], rows=10, at=("9", "SHOP", "PUBLIC")))
    doc["export"]["keys"][0][5] = "rely"
    text = json.dumps(doc)
    r = one("snowflake", text, {"t1": "rows=7|nulls=0|distinct=7"})
    assert r["counts"]["holds"] == 0 and "saw 7 of the 10 rows" in r["findings"][0] and not r["sql"] and "not every row of CUSTOMERS was seen" in r["items"][0]["says"]
    r = one("snowflake", text, {"t1": "rows=10|nulls=0|distinct=9"})
    assert "RELY" in r["findings"][0] and "NORELY" in r["findings"][0] and "Snowflake does not enforce it" in r["items"][0]["says"]
    assert one("snowflake", text, {"t1": "rows=12|nulls=0|distinct=12"})["findings"] == []
    sizes = {f"T{i}": ["ID"] for i in range(2000)}
    full = made("snowflake", sizes, keys=[(f"T{i % 2000}", f"U{i}", "UNIQUE", ["ID"]) for i in range(10_000)])
    assert "10000 rows of keys" in ask("snowflake", "map", full)["says"] if len(full) < flow.common.limit() else True
    for flag, words in (("hybrid", "hybrid"), ("dynamic", "dynamic"), ("iceberg", "Iceberg")):
        r = one("snowflake", made("snowflake", {"A": ["ID"]}, flags={"A": flag}), {"t1": "rows=10|nulls=0|distinct=10"})
        assert not r["sql"] and words in r["not_proposed"][0]


def test_databricks_not_null_comes_before_the_key_and_kinds_that_take_no_alter_are_named():
    held = {"t1": "rows=5|nulls=0|distinct=5"}
    sql = one("databricks", made("databricks", {"a": ["id"]}, at=("x", "main", "shop")), held)["sql"][0]["text"]
    assert sql.index("ALTER TABLE `main`.`shop`.`a` ALTER COLUMN `id` SET NOT NULL;") < sql.index("ADD CONSTRAINT `a_pk` PRIMARY KEY (`id`)")
    for kind in ("STREAMING_TABLE", "MANAGED_SHALLOW_CLONE"):
        r = one("databricks", made("databricks", {"a": ["id"]}, kind=kind), held)
        assert not r["sql"] and kind.lower().replace("_", " ") in r["not_proposed"][0]
    assert ask("databricks", "map", made("databricks", {"a": ["id"]}, kind="MATERIALIZED_VIEW"))["views"] == 1
    assert "another system" in ask("databricks", "map", made("databricks", {"a": ["id"]}, kind="FOREIGN"))["count"][0]["why_not"]
    assert "row filter" in by_name("databricks")["carts(id)"]["says"]
    assert "secret_plans" not in EXPORT["databricks"] and "SECRET_PLANS" not in EXPORT["snowflake"]     # the other schema's table is not in the result


def test_a_composite_link_is_proposed_in_the_order_of_the_key_and_a_name_is_taken_once():
    text = made("mysql", {"lines": ["a", "b"], "parcels": ["id", "b", "a"]}, keys=[("lines", "PRIMARY", "PRIMARY KEY", ["b", "a"]), ("parcels", "parcels_a_b_fk", "UNIQUE", ["id"])])
    r = flow.Read(C.databases()["mysql"], text)
    from fabric_backend.migrate.dbcount import Part
    r.parts = [Part("l1", "link", "parcels", ["a", "b"], None, "R3", None, "lines", ["a", "b"])]
    sql = flow._review(r, {"l1": "holds"}, {"l1": {"rows": 1, "empty": 0, "partly": 0, "orphans": 0, "many": 0}})["sql"][0]["text"]
    assert "FOREIGN KEY (`b`, `a`)" in sql and "(`b`, `a`);" in sql and "`parcels_a_b_fk_2`" in sql


def test_no_proposed_statement_takes_away_or_changes_a_row():
    for e in ENGINES:
        r = result(e)
        text = "\n".join(x["text"] for x in r["sql"])
        code = [s for s in re.sub(r"^--.*$", "", text, flags=re.M).split(";") if s.strip()]
        assert code and all(re.match(r"\s*ALTER TABLE \S", s) and re.search(r"ADD PRIMARY KEY|ADD CONSTRAINT|ALTER COLUMN .* SET NOT NULL", s) for s in code)
        assert not re.search(r"\b(drop|delete|update|insert|truncate|rely|ignore|cascade)\b", " ".join(code), re.I)
        broken = {i["what"] for i in r["items"] if i["status"] == "broken"}
        assert not any(f"-- {flow._c(b)}:" in text for b in broken) and broken >= {x["what"] for x in r["look"]} and all("LIMIT 100;" in x["sql"] for x in r["look"])


def test_the_live_tool_reads_the_same_shop_and_connects_to_nothing_else():
    src = (ROOT / "tools" / "check_sources_live.py").read_text(encoding="utf-8")
    assert "--skip-networking" in src and "http" not in src.replace("https://", "http").split('"""')[2] and "password" not in src.lower()
    sys.path.insert(0, str(ROOT))
    from tools import check_sources_live as L
    sql = C.databases()["snowflake"].export_sql().split("->> SELECT '", 1)[1]
    for a, b, times in L.SNOWFLAKE_AS_DUCKDB:
        assert sql.count(a) == times
        sql = sql.replace(a, b)
    assert sha(EXPORT["mysql"]) and set(L.SHOP) - {L.ODD} <= {t["name"] for t in ask("mysql", "map")["tables"]}


# ------------------------------------------------------------------ in a browser ----------------------------------------

def _browser_ready() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                                                         capture_output=True, cwd=ROOT, timeout=60).returncode == 0


@pytest.fixture(scope="module")
def site():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("CHKSRC1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if axe_core(AXE_JS.parents[2]):
        if os.environ.get("CI"):
            pytest.fail("CHKSRC1: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    with live_server({"COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1", check_postgres.ENV: "1", **dict.fromkeys(C.ENV.values(), "1")}) as base:
        yield base


RUNS = [(1280, 900, "light", "snowflake"), (1280, 900, "dark", "databricks"), (390, 844, "light", "mysql"), (390, 844, "dark", "snowflake")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[3]}-{r[0]}-{r[2]}" for r in RUNS])
def run(request, site, tmp_path_factory):
    w, h, scheme, db = request.param
    d = tmp_path_factory.mktemp("chksrc1")
    for name, text in (("export.json", EXPORT[db]), ("counts.txt", COUNTS[db]), ("many.json", many(db))):
        (d / name).write_text(text, encoding="utf-8")
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else "")
    r = subprocess.run(["node", str(TESTS / "chksrc1_sources_browser.js"), site, str(w), str(h), scheme, str(AXE_JS), db, str(d), SHOTS],
                       capture_output=True, text=True, timeout=600, cwd=ROOT, env=os.environ | {"PLAYWRIGHT_CHROMIUM": exe})
    assert r.returncode == 0, r.stderr[-3000:]
    return db, json.loads(r.stdout)


def test_browser_the_chooser_shows_one_thing_at_a_time(run):
    db, out = run
    files = {"panel": False, "files": True, "postgres": False, "queries": []}
    assert {**out["start"], "queries": []} == files
    assert [(s["panel"], s["files"], s["postgres"]) for s in out["walk"]] == [(True, False, False)] * 3 + [(False, False, True)]
    assert [s["queries"] for s in out["walk"][:3]] == [[k] for k in DBS]
    assert out["linked"] == {"panel": True, "files": False, "postgres": False, "queries": [db]}
    assert out["cleared"] == {"paste": "", "map": True, "result": True} and out["sample"] and "not the result" in out["postgres"]


def test_browser_the_whole_path_by_keyboard(run):
    db, out = run
    assert out["sql1"] == C.databases()[db].export_sql() and (out["copied"] or out["sql1"].strip()).replace("\r", "").strip() == out["sql1"].strip()
    m = ask(db, "map")
    assert out["said"] == m["says"] and out["map"] >= 12 and set(out["ticked"]) == {c["id"] for c in m["count"] if c["ticked"]}
    ids = [c["id"] for c in m["count"] if not c["why_not"]]
    assert out["sql2"] == ask(db, "count", chosen=ids)["queries"][0]["sql"]
    r = result(db)
    assert out["focus"] == "src-result-h" and "7 of 500 rows in orders point at a row in customers that is not there" in out["result"].lower()
    assert all(x["text"] in out["result"] for x in r["sql"]) and all(x["sql"] in out["result"] for x in r["look"])


def test_browser_wrong_hostile_and_large_input(run):
    db, out = run
    assert "connection string" in out["secret"]["says"] and out["secret"]["left"] == "" and out["secret"]["focus"] == "src-paste1" and "hunter2" not in out["secret"]["says"]
    assert "cut" in out["cut"]["says"] and out["cut"]["left"] and "first query" in out["swapped"]["says"]
    assert out["hostile"] == {"shown": True, "tags": 0} and "The map draws the 24 tables" in out["manySaid"] and out["manyTicked"] == flow.MAX_TICKED
    assert len(out["manyQueries"]) > 5 and all(f"query {i} of {len(out['manyQueries'])}" in q for i, q in enumerate(out["manyQueries"], 1))


def test_browser_axe_width_and_no_request_with_what_was_pasted(run):
    _, out = run
    assert out["violations"] == [] and out["errors"] == []
    assert all(o["px"] <= 0 for o in out["overflow"]), out["overflow"]
    assert out["requests"] and all(re.fullmatch(r"GET /check/event\?e=done&k=(real|sample)(&n=1)? ", q) for q in out["requests"]), out["requests"]
    assert not any(w in out["stored"].lower() for w in ("orders", "krusgraph-check"))
