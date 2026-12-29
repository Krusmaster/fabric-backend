"""Round SUPA1 (29 December 2026): /check for a Supabase project or any PostgreSQL database, behind
KRUSGRAPH_CHECK_POSTGRES (check_postgres.py, static/postgres/, docs/CHECK-POSTGRES.md).

tests/fixtures/supa1/shop.sql is an invented shop with a broken reference, a composite key, mixed-case names, quotes in
names, a self reference, a partitioned table and a foreign key into another schema; export.json and counts.txt are what
the two queries returned on it (PostgreSQL 16.16, a throwaway local server). Where a PostgreSQL server is installed the
last tests start one of their own and run both queries and the proposed SQL on it again; elsewhere they are skipped.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from npm_fixture import axe_core
from starlette.testclient import TestClient

from fabric_backend import check_postgres as C, pages, server
from live_server import live_server

TESTS = Path(__file__).parent
ROOT = TESTS.parent
FIX = TESTS / "fixtures" / "supa1"
EXPORT = (FIX / "export.json").read_text(encoding="utf-8")
COUNTS = (FIX / "counts.txt").read_text(encoding="utf-8")
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SHOTS = os.environ.get("SUPA1_SHOTS", "")


def ask(step, text=EXPORT, **more):
    return C.answer({"step": step, "text": text, **more})


def everything():
    return [c["id"] for c in ask("map")["count"]]


# ------------------------------------------------------------------ the switch -----------------------------------------

@pytest.fixture
def client():
    with TestClient(server.build_app(), base_url="https://testserver") as c:
        yield c


def test_off_the_page_the_worker_and_the_files_are_as_without_the_round(monkeypatch, client):
    worker = (pages.STATIC_DIR / "check-worker.js").read_bytes()
    for value in (None, "", "0", "no", "off", "false"):
        monkeypatch.delenv(C.ENV, raising=False) if value is None else monkeypatch.setenv(C.ENV, value)
        off = pages.render("/check")
        assert "Supabase" not in off and "/static/postgres/" not in off and 'id="postgres"' not in off
        assert client.get("/check/worker.js").content == worker
        for name in ("postgres.js", "postgres.css"):
            assert client.get(f"/static/postgres/{name}").status_code == 404
    with monkeypatch.context() as m:
        m.setattr(C, "apply", lambda body, head: (body, head))
        assert pages.render("/check") == off
    import hashlib
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]                # the new files are not in it
    assert '"static/postgres/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_on_check_gains_the_panel_its_two_files_and_the_workers_branch(monkeypatch, client):
    monkeypatch.delenv(C.ENV, raising=False)
    off, off_worker = pages.render("/check"), client.get("/check/worker.js").text
    csp, worker_csp = (client.get(p).headers["content-security-policy"] for p in ("/check", "/check/worker.js"))
    monkeypatch.setenv(C.ENV, "1")
    on, v = pages.render("/check"), C.version()
    back = on.replace(f'<link rel="stylesheet" href="/static/postgres/postgres.css?v={v}">', "") \
             .replace(f'<script src="/static/postgres/postgres.js?v={v}" defer></script>\n', "").replace(f"?pg={v}&amp;", "?")
    a = back.index('    <details class="pg" id="postgres">')
    b = back.index('    <div class="check-box" id="check-drop"')
    assert back[:a] + back[b:] == off
    assert on.index("postgres.js?v=") < on.index('src="/static/check.js')
    r, w = client.get("/check"), client.get("/check/worker.js")
    assert r.headers["content-security-policy"] == csp and "connect-src 'none'" in csp
    assert w.headers["content-security-policy"] == worker_csp
    assert w.text.replace(C.WORKER_JS, "") == off_worker and w.text.count('kind === "postgres"') == 1
    for name, kind in (("postgres.js", "javascript"), ("postgres.css", "css")):
        assert kind in client.get(f"/static/postgres/{name}").headers["content-type"]


def test_the_page_says_what_the_code_does(client):
    html = C.panel_html()
    js = (pages.STATIC_DIR / "postgres" / "postgres.js").read_text(encoding="utf-8")
    code = "\n".join(line for line in js.splitlines() if not line.lstrip().startswith("//"))
    assert "is not sent to" in html and "it is not saved" in html and "never asks for a password, a key or a connection string" in html
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function", "fetch(", "XMLHttpRequest", "sendBeacon",
                "WebSocket", "localStorage", "sessionStorage", "document.cookie", "indexedDB", "http://", "https://"):
        assert bad not in code, bad
    assert re.findall(r"new Image\(\)\.src = ([^;]+);", code) == ['"/check/event?e=done&k=real" + (++state.maps === 1 ? "&n=1" : "")']
    assert "<form" not in html and 'type="password"' not in html
    assert html.count('autocomplete="off"') == html.count("<textarea") == 2
    assert "not affiliated with Supabase, Lovable or the PostgreSQL project" in html
    for w in ("integrated with", "works with", "partner", "proven", "seamless", "one-click", "not tried", "official", "verified"):
        assert w not in (html + js).lower(), w
    assert C.DOCS.split("#")[1] in client.get("/docs/systems/postgresql").text


def test_the_style_uses_the_sites_tokens():
    css = (pages.STATIC_DIR / "postgres" / "postgres.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css)
    site = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    assert all(f"--{u}:" in site for u in re.findall(r"var\(--([a-z0-9-]+)", css))


# ------------------------------------------------------------------ the first query ------------------------------------

def _statements(sql: str) -> list[str]:
    bare = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*", "", sql)
    return [s for s in bare.split(";") if s.strip()]


def test_the_first_query_is_dbexports_as_one_select_for_one_schema():
    from fabric_backend.migrate import dbexport
    sql = C.export_sql()
    assert len(_statements(sql)) == 1 and sql.count("CAST('public' AS text) AS only_schema") == 1
    body = sql.split("\n", 2)[2].replace("CAST('public' AS text)", "CAST(NULL AS text)")
    assert body in dbexport.POSTGRES_SQL
    assert "BEGIN" not in sql and "COMMIT" not in sql
    assert "CAST('o''hara' AS text)" in C.export_sql("o'hara")


# ------------------------------------------------------------------ what is pasted -------------------------------------

def _csv(column, cell):
    f = io.StringIO()
    csv.writer(f, quoting=csv.QUOTE_ALL).writerows([[column], [cell]])
    return f.getvalue()


def _markdown(column, cell):
    return f"| {column} |\n| --- |\n| " + cell.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>") + " |"


ONE_LINE = json.dumps(json.loads(EXPORT))


@pytest.mark.parametrize("text", [
    EXPORT, "\ufeff" + ONE_LINE + "\n", json.dumps([{"krusgraph_export": json.loads(EXPORT)}], indent=2),
    json.dumps([{"krusgraph_export": EXPORT}]), json.dumps({"krusgraph_export": json.loads(EXPORT)}),
    _csv("krusgraph_export", EXPORT), "krusgraph_export\n" + _csv("x", ONE_LINE).split("\n", 1)[1], _markdown("krusgraph_export", ONE_LINE)],
    ids=["cell", "bom", "json", "json-text", "json-one", "csv", "csv-bare-header", "markdown"])
def test_every_way_an_editor_copies_the_first_result(text):
    assert ask("map", text) == ask("map")


@pytest.mark.parametrize("text", [
    COUNTS, json.dumps([{"krusgraph_count": COUNTS}], indent=2), _csv("krusgraph_count", COUNTS), _markdown("krusgraph_count", COUNTS.strip()),
    "krusgraph_count\n" + COUNTS], ids=["cell", "json", "csv", "markdown", "header"])
def test_every_way_an_editor_copies_the_counts(text):
    assert ask("result", counts=text) == ask("result", counts=COUNTS) and ask("result", counts=text)["ok"]


@pytest.mark.parametrize("text", [
    "postgresql://postgres:hunter2@db.example.supabase.co:5432/postgres", "postgres://u:p@h/db", "host=db.example user=postgres password=hunter2",
    "sb_secret_abcdEFGH1234", "sb_publishable_abcdEFGH1234", "sbp_0123456789abcdef0123456789abcdef",
    "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiYW5vbiJ9.c2lnbmF0dXJl", "-----BEGIN PRIVATE KEY-----\nabc",
    ONE_LINE[:-1] + ', "note": "postgresql://postgres:hunter2@h/db"}'])
def test_a_password_a_key_or_a_connection_string_is_refused_and_never_repeated(text):
    for r in (ask("map", text), ask("result", counts=text), ask("count", text, chosen=["t1"])):
        assert r["ok"] is False and r["kind"] == "secret" and "never needs a password" in r["says"]
        assert "hunter2" not in json.dumps(r) and "abcd" not in json.dumps(r)


def test_a_column_named_password_is_a_name_and_not_a_secret():
    assert '"password"' in EXPORT and ask("map")["ok"]                 # profiles.password in the shop


@pytest.mark.parametrize("text,words", [
    ("", "Nothing is pasted"), (None, "Nothing is pasted"), ("   \n", "Nothing is pasted"), ('{"a": 1}', "not the result of the query in step 1"), ("[]", "not the result"),
    ("[" * 100_000, "not the result"), ("orders.id", "not the result"), ("| krusgraph_export |", "not the result"), ("krusgraph_export", "not the result"),
    (ONE_LINE[:3000], "cut or changed"), (COUNTS, "Paste it in step 3"), ("x" * (2 * 1024 * 1024 + 1), "over 2 MB"),
    (json.dumps({**json.loads(EXPORT), "tables": []}), "found no table"), (json.dumps({**json.loads(EXPORT), "engine": "sqlserver"}), "another kind of database"),
    (json.dumps({**json.loads(EXPORT), "columns": 7}), "could not be read"), (json.dumps({**json.loads(EXPORT), "tables": [1, None]}), "could not be read")])
def test_wrong_input_gets_a_plain_answer(text, words):
    r = ask("map", text)
    assert r["ok"] is False and words in r["says"], r


def test_counts_that_are_wrong_cut_or_from_another_export():
    assert "result of the first query" in ask("result", counts=EXPORT)["says"]
    assert "not the result of the query in step 3" in ask("result", counts="7")["says"]
    assert "cut before its end" in ask("result", counts=COUNTS.rsplit("\n", 2)[0])["says"]
    doc = json.loads(EXPORT)
    doc["columns"] = [c for c in doc["columns"] if c["column_name"] != "qty"]
    assert "another export" in ask("result", json.dumps(doc), counts=COUNTS)["says"]
    assert C.answer({"step": "drop"})["ok"] is False and C.answer(None)["ok"] is False
    assert "Tick at least one" in ask("count", chosen=[])["says"] and "Tick at least one" in ask("count", chosen=["l5", "'; DROP"])["says"]


# ------------------------------------------------------------------ the map --------------------------------------------

def test_the_map_has_each_key_and_link_with_its_rule_and_the_declared_ones_marked():
    r = ask("map")
    links = {(x["source"], *x["source_cols"]): x for x in r["links"]}
    assert links["orders", "customer_id"]["rule"] == "R1" and not links["orders", "customer_id"]["declared"]
    assert links["categories", "parent_id"] | {"id": 0} == {"id": 0, "source": "categories", "source_cols": ["parent_id"], "target": "categories",
                                                             "target_cols": ["id"], "rule": "declared", "says": "in your database already",
                                                             "declared": True, "state": "enforced"}
    assert links["shipments", "order_id", "line_no"]["state"] == "NOT VALID"
    keys = {t["name"]: (t["key"], t["key_rule"]) for t in r["tables"]}
    assert keys["order_items"] == (["order_id", "line_no"], "declared") and keys["customers"] == (["id"], "K2") and keys["Invoice"] == (["Id"], "K2")
    assert not {"events_2025", "events_2026", "open_orders"} & set(keys)
    assert r["says"].startswith("12 tables in schema public, 12 with a key. 13 links between them: 3 declared in your database, 10 found by a rule.")


def test_a_link_to_auth_users_is_shown_as_outside_and_not_as_an_error():
    r = ask("map")
    assert [(o["source"], o["target"]) for o in r["outside"]] == [("profiles", "auth.users")]
    assert "The key is in place" in r["outside"][0]["says"] and not any("auth" in x for x in r["left_out"])


def test_only_what_the_database_does_not_enforce_is_ticked_and_a_large_table_is_not():
    count = {c["id"]: c for c in ask("map")["count"]}
    by = {c["what"]: c for c in count.values()}
    assert by["orders(customer_id) -> customers"]["ticked"] and by["shipments(order_id, line_no) -> order_items"]["ticked"]
    assert not by["orders(id)"]["ticked"] and by["orders(id)"]["enforced"]
    assert "does not compare them" in by["labels(product_id) -> products"]["why_not"] and not by["labels(product_id) -> products"]["ticked"]
    doc = json.loads(EXPORT)
    next(t for t in doc["tables"] if t["table_name"] == "orders")["row_count"] = 5_000_000
    big = {c["what"]: c for c in ask("map", json.dumps(doc))["count"]}["orders(customer_id) -> customers"]
    assert big["large"] and not big["ticked"]


def test_many_tables_draw_the_most_linked_ones_and_list_all():
    doc = json.loads(EXPORT)
    for i in range(60):
        doc["tables"].append({"table_schema": "public", "table_name": f"t{i}", "table_type": "BASE TABLE", "row_count": 1, "has_children": False, "is_child": False})
        doc["columns"].append({**doc["columns"][0], "table_name": f"t{i}", "column_name": "note", "ordinal_position": 1})
    r = ask("map", json.dumps(doc))
    assert len(r["tables"]) == 72 and len(r["drawn"]) == C.MAP_TABLES and "orders" in r["drawn"]


def test_one_query_counts_at_most_a_hundred_and_results_can_stand_under_each_other():
    doc = json.loads(EXPORT)
    for i in range(130):
        doc["tables"].append({"table_schema": "public", "table_name": f"thing{i}s", "table_type": "BASE TABLE", "row_count": 1, "has_children": False, "is_child": False})
        doc["columns"].append({**doc["columns"][0], "table_name": f"thing{i}s", "column_name": "id", "ordinal_position": 1})
    text = json.dumps(doc)
    count = ask("map", text)["count"]
    assert sum(c["ticked"] for c in count) == C.MAX_PARTS
    assert "at most 100" in ask("count", text, chosen=[c["id"] for c in count])["says"]
    head, *lines = COUNTS.strip().splitlines()[:-1]
    cells = ["\n".join([head, *half, "krusgraph-hidden-1|"]) for half in (lines[:9], lines[9:])]
    for copied in (str, lambda x: json.dumps([{"krusgraph_count": x}], indent=2), lambda x: _csv("krusgraph_count", x), lambda x: _markdown("krusgraph_count", x)):
        assert ask("result", counts="\n".join(map(copied, cells)))["items"] == ask("result", counts=COUNTS)["items"]


# ------------------------------------------------------------------ the counts and the SQL ------------------------------

WRITES = re.compile(r"\b(insert|update|delete|drop|truncate|create|grant|merge|copy|call|do)\b", re.I)


def test_the_counting_query_is_one_select_that_writes_nothing():
    q = ask("count", chosen=everything())
    assert len(_statements(q["sql"])) == 1 and not WRITES.search(_statements(q["sql"])[0])
    assert q["parts"] == len([c for c in ask("map")["count"] if not c["why_not"]])
    one = ask("count", chosen=["l8"])["sql"]
    assert '"customer_id"' in one and '"Invoice"' not in one


def test_what_holds_what_is_broken_and_in_which_words():
    r = ask("result", counts=COUNTS)
    says = {i["what"]: (i["status"], i["says"]) for i in r["items"]}
    assert says["orders(customer_id) -> customers"] == ("broken", "7 of 500 rows in orders point at a row in customers that is not there")
    assert says["Invoice(Id)"] == ("broken", "3 rows repeat a key another row already has and 2 rows have an empty key, of 200 rows in Invoice")
    assert says["customers(id)"][0] == "holds" and says["carts(customer_id) -> customers"][0] == "not_counted"
    assert r["counts"]["broken"] == 2


def test_only_missing_and_held_keys_are_proposed_and_the_broken_get_a_query():
    r = ask("result", counts=COUNTS)
    add, validate = r["add"], r["validate"]
    assert 'ALTER TABLE "public"."customers"\n  ADD CONSTRAINT "customers_pkey" PRIMARY KEY ("id");' in add
    assert add.index("PRIMARY KEY") < add.index("FOREIGN KEY")
    assert '"Invoice_OrderId_fkey" FOREIGN KEY ("OrderId")\n  REFERENCES "public"."orders" ("id") NOT VALID;' in add
    assert '"Payment\'s ""log""_order""id_fkey" FOREIGN KEY ("order""id")' in add
    assert 'ADD CONSTRAINT "orders_customer_id_fkey"' not in add and '"Invoice_pkey"' not in add and "categories_parent" not in add
    events = add[add.index('"events_customer_id_fkey"'):].split(";")[0]
    assert "NOT VALID" not in events and '"events_customer_id_fkey"' not in validate              # partitioned, version 16
    assert 'VALIDATE CONSTRAINT "shipments_line_fk";' in validate                                 # there already, NOT VALID
    assert any(x.startswith("events(id)") for x in r["not_proposed"])
    assert not WRITES.search(" ".join(_statements(add + validate)))
    assert {x["what"] for x in r["look"]} == {"orders(customer_id) -> customers", "Invoice(Id)"}
    for x in r["look"]:
        assert len(_statements(x["sql"])) == 1 and not WRITES.search(_statements(x["sql"])[0]) and "LIMIT 100;" in x["sql"]
    doc = json.loads(EXPORT)
    doc["server_version"] = "180001"
    newer = ask("result", json.dumps(doc), counts=COUNTS)
    assert newer["ok"] and '"events_customer_id_fkey"' in newer["validate"]                       # version 18 takes NOT VALID there


def test_a_part_that_row_level_security_hides_is_not_counted_and_not_proposed():
    r = ask("result", counts=COUNTS.replace("krusgraph-hidden-1|", "krusgraph-hidden-1|l4,l8"))
    by = {i["id"]: i for i in r["items"]}
    assert by["l8"]["status"] == by["l4"]["status"] == "not_counted" and "row-level security" in by["l8"]["says"]
    assert "Invoice_OrderId_fkey" not in r["add"] and "orders(customer_id) -> customers" not in {x["what"] for x in r["look"]}


def test_a_name_with_a_line_break_cannot_leave_its_comment():
    evil = "x\n; DROP TABLE orders; --"
    text = json.dumps(json.loads(EXPORT)).replace('"customers"', json.dumps(evil))
    q = ask("count", text, chosen=everything())
    assert q["ok"] and len(_statements(q["sql"])) == 1
    tag = re.search(r"krusgraph-count-2\|([0-9a-f-]+)\|", q["sql"]).group(1)
    r = ask("result", text, counts=re.sub(r"(krusgraph-count-2\|)[0-9a-f-]+", r"\g<1>" + tag, COUNTS))
    assert r["ok"], r
    for sql in (r["add"], r["validate"], *(x["sql"] for x in r["look"])):
        assert not WRITES.search(" ".join(_statements(sql)))


def test_a_long_constraint_name_is_cut_on_a_character_and_stays_unique():
    used: set[str] = set()
    names = [C._fit("å" * 40 + "_fkey", used) for _ in range(3)] + [C._fit("å" * 41 + "_fkey", used)]
    assert len(set(names)) == 4 and all(len(n.encode("utf-8")) <= 63 for n in names)
    assert C._fit("a_fkey", {"a_fkey"}) == "a_fkey_2"


# ------------------------------------------------------------------ on a PostgreSQL server of the test's own ------------

def _bin() -> Path | None:
    found = sorted(Path("/usr/lib/postgresql").glob("*/bin/initdb"), key=lambda p: int(p.parts[-3])) if Path("/usr/lib/postgresql").exists() else []
    return found[-1].parent if found else (Path(shutil.which("initdb")).parent if shutil.which("initdb") else None)


@pytest.fixture(scope="module")
def psql():
    b = _bin()
    if b is None:
        pytest.skip("no PostgreSQL server is installed here")
    as_user = {}
    if os.geteuid() == 0:                                               # the server refuses to run as root
        import pwd
        try:
            p = pwd.getpwnam("postgres")
        except KeyError:
            pytest.skip("PostgreSQL does not run as root, and there is no postgres user")
        as_user = {"user": p.pw_uid, "group": p.pw_gid}
    d = tempfile.mkdtemp(prefix="supa1-", dir="/tmp")
    if as_user:
        os.chown(d, as_user["user"], as_user["group"])
    go = lambda *a: subprocess.run([str(x) for x in a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, cwd="/", **as_user)
    try:
        go(b / "initdb", "-D", f"{d}/data", "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-sync")
        go(b / "pg_ctl", "-D", f"{d}/data", "-o", f"-c listen_addresses='' -c unix_socket_directories={d}", "-l", f"{d}/log", "-w", "start")
        try:
            def run(sql: str) -> str:
                r = subprocess.run([str(b / "psql"), "-h", d, "-U", "postgres", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1"],
                                   input=sql, capture_output=True, text=True, timeout=120)
                assert r.returncode == 0, r.stderr
                return r.stdout
            run((FIX / "shop.sql").read_text(encoding="utf-8"))
            yield run
        finally:
            go(b / "pg_ctl", "-D", f"{d}/data", "-m", "immediate", "-w", "stop")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_both_queries_and_the_proposed_sql_run_on_postgresql(psql):
    export = psql(C.export_sql())
    got, kept = json.loads(export), json.loads(EXPORT)
    assert {k: v for k, v in got.items() if k in ("tables", "columns", "constraints")} | {"tables": 0} == \
           {k: v for k, v in kept.items() if k in ("tables", "columns", "constraints")} | {"tables": 0}
    assert "secret-row-value" not in export
    m = ask("map", export)
    counts = psql(ask("count", export, chosen=[c["id"] for c in m["count"]])["sql"])
    r = ask("result", export, counts=counts)
    assert [i["says"] for i in r["items"]] == [i["says"] for i in ask("result", counts=COUNTS)["items"]]
    before = psql("SELECT count(*), sum(id) FROM orders")
    looked = {x["what"]: psql(x["sql"]).strip().splitlines() for x in r["look"]}
    assert len(looked["orders(customer_id) -> customers"]) == 7 and looked["Invoice(Id)"] == ["1|4", "|2"]
    psql(r["add"])
    psql(r["validate"])
    assert psql("SELECT count(*), sum(id) FROM orders") == before
    assert psql("SELECT count(*) FROM pg_constraint WHERE NOT convalidated").strip() == "0"
    again = ask("map", psql(C.export_sql()))
    assert {c["what"] for c in again["count"] if not c["enforced"]} == \
           {"events(id)", "Invoice(Id)", "orders(customer_id) -> customers", "carts(customer_id) -> customers", "labels(product_id) -> products"}


# ------------------------------------------------------------------ in Chromium ----------------------------------------

@pytest.fixture(scope="module")
def site():
    ready = shutil.which("node") and subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                                                    capture_output=True, cwd=ROOT, timeout=60).returncode == 0
    for missing, what in ((not ready, "Chromium did not start"), (axe_core(AXE_JS.parents[2]), "the pinned axe-core is not installed")):
        if missing:
            if os.environ.get("CI"):
                pytest.fail(f"SUPA1: {what}")
            pytest.skip(what)
    with live_server({"COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1", C.ENV: "1"}) as base:
        yield base


RUNS = [(1280, 900, "light"), (1280, 900, "dark"), (390, 844, "light"), (390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[2]}" for r in RUNS])
def run(request, site):
    w, h, scheme = request.param
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else "")
    r = subprocess.run(["node", str(TESTS / "supa1_postgres_browser.js"), site, str(w), str(h), scheme, str(AXE_JS), str(FIX), SHOTS],
                       capture_output=True, text=True, timeout=600, cwd=ROOT, env=os.environ | {"PLAYWRIGHT_CHROMIUM": exe})
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_browser_the_whole_path_by_keyboard(run):
    assert run["closed"] and run["sql1"] == C.export_sql() and (run["copied"] or run["sql1"].strip()).replace("\r", "") == run["sql1"].strip()
    m = ask("map")
    assert run["said"] == m["says"] and "auth.users.id" in run["found"] and "outside the schema" in run["found"] and run["map"] >= 12
    assert run["ticked"] and set(run["ticked"]) == {c["id"] for c in m["count"] if c["ticked"]}
    assert run["sql2"] == ask("count", chosen=run["ticked"])["sql"]
    assert run["focus"] == "pg-result-h" and "7 of 500 rows in orders point at a row in customers that is not there" in run["result"]
    r = ask("result", counts=COUNTS)
    assert r["add"] in run["result"] and r["validate"] in run["result"] and all(x["sql"] in run["result"] for x in r["look"])
    assert run["sample"]                                                 # the page's own check runs on the same worker


def test_browser_wrong_input_is_refused_in_the_page(run):
    assert "connection string" in run["secret"]["says"] and run["secret"]["left"] == "" and run["secret"]["focus"] == "pg-paste1"
    assert "hunter2" not in run["secret"]["says"]
    assert "not the result" in run["wrong"]["says"] and run["wrong"]["left"] and "Nothing is pasted" in run["empty"]["says"]
    assert "over 2 MB" in run["big"] and "first query" in run["swapped"]["says"]
    assert run["hostile"] == {"shown": True, "tags": 0}


def test_browser_axe_width_and_no_request_with_what_was_pasted(run):
    assert run["violations"] == [] and run["errors"] == []
    assert all(o["px"] <= 0 for o in run["overflow"]), run["overflow"]
    assert run["requests"] and all(re.fullmatch(r"GET /check/event\?e=done&k=(real|sample)(&n=1)? ", q) for q in run["requests"]), run["requests"]
    assert not any(w in run["stored"] for w in ("orders", "krusgraph-count", "krusgraph-db-export"))
