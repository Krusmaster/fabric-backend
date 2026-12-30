"""Round COLLIN1 (29 December 2026): /trace, where every column in SQL files and notebooks is traced back to its source,
behind KRUSGRAPH_COLUMN_LINEAGE (column_trace/, static/trace/, docs/COLUMN-TRACE.md).

tests/fixtures/collin1/cases.py holds mappings worked out by hand. The engine runs as in the page: the served wheel and
archive in a Python of their own (collin1_engine_child.py), so an sqlglot installed for something else is never used.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest
from npm_fixture import axe_core
from starlette.testclient import TestClient

import collin1_sqlite
from fabric_backend import browser_check, check_postgres, pages, server
from fabric_backend.column_trace import page as P
from fixtures.collin1.cases import CASES, GIT, ipynb
from live_server import live_server

TESTS = Path(__file__).parent
ROOT = TESTS.parent
STATIC = pages.STATIC_DIR / P.SUB
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SHOTS = os.environ.get("COLLIN1_SHOTS", "")
FILES = ("worker.js", "trace.js", "trace.css", P.WHEEL)


@pytest.fixture(scope="module")
def ask(tmp_path_factory):
    archive = tmp_path_factory.mktemp("collin1") / "engine.zip"
    archive.write_bytes(P.engine_zip())

    def run(*asks, timeout=240):
        r = subprocess.run([sys.executable, "-I", str(TESTS / "collin1_engine_child.py"), str(STATIC / P.WHEEL), str(archive)],
                           input=json.dumps(asks), capture_output=True, text=True, timeout=timeout)
        assert r.returncode == 0, r.stderr[-3000:]
        return json.loads(r.stdout)
    return run


def sql(text, **more):
    return {"files": [{"name": "a.sql", "text": text}], **more}


def mapping(a):
    """{object.column: (kinds of the steps into it, where it ends)}, as cases.py writes it."""
    out = {}
    for o in a["objects"]:
        for c in o["columns"]:
            ends = {f"{r['source']}.{r['source_column']}" for r in c["rows"] if r["origin"]} | ({"?"} if any(r["open"] for r in c["rows"]) else set())
            out[f"{o['name']}.{c['name']}"] = (sorted({r["kind"] for r in c["rows"] if r["level"] == 1}), sorted(ends) or ["-"])
    return out


# ------------------------------------------------------------------ worked out by hand --------------------------------

@pytest.fixture(scope="module")
def worked(ask):
    return ask(*({"files": [{"name": k, "text": v} for k, v in files.items()], **options} for _n, files, options, _w, _nr in CASES))


@pytest.mark.parametrize("i", range(len(CASES)), ids=[re.sub(r"[^\w]+", "-", c[0])[:60] for c in CASES])
def test_the_mapping_is_the_one_worked_out_by_hand(worked, i):
    _name, _files, _options, want, not_read = CASES[i]
    a = worked[i]
    assert a["ok"] and a["faults"] == []
    got = mapping(a)
    for column, line in want.items():
        kinds, _, ends = line.partition(" < ")
        spaced = "Order" in ends or "Raw" in ends                      # one name with a space in it
        assert got.get(column) == (sorted(re.findall(r"not certain|\w+", kinds)), sorted([ends] if spaced else ends.split())), column
    said = [json.dumps(p, ensure_ascii=False).lower() for p in a["not_read"]]
    if not_read is None:
        assert said == []
    for words in not_read or []:
        assert any(words.lower() in p for p in said), (words, said)


def test_a_changed_source_changes_no_column_that_does_not_list_it(ask):
    """Run in SQLite: for each output column that changes with a source column, the mapping names that source."""
    runs = [(seed, got) for seed in range(1000, 1300) if (got := collin1_sqlite.one(seed))]
    known = "\n".join(f"{t}: {', '.join(c)}" for t, c in collin1_sqlite.TABLES.items())
    answers = ask(*(sql(script, dialect="tsql", columns=known if seed % 2 else "") for seed, (script, _c) in runs))
    columns = certain = moved = 0
    for (seed, (_script, changed)), a in zip(runs, answers):
        mine = {f"{o['name']}.{c['name']}": c for o in a["objects"] for c in o["columns"]}
        for name, by in changed.items():
            assert name in mine or "*" in "".join(mine), (seed, name)
            if name not in mine:                                       # an unread star: listed, not guessed
                continue
            columns += 1
            if mine[name]["certain"]:
                certain += 1
                moved += len(by)
                assert by <= set(mine[name]["origins"]), (seed, name, by - set(mine[name]["origins"]))
            else:
                assert seed % 2 == 0, (seed, name)                     # with the columns given, all of it is settled
    assert columns > 900 and certain > 800 and moved > 1000, (columns, certain, moved)


def test_the_parsers_own_lineage_is_not_used_and_why(ask):
    q = "SELECT o.id, v.price FROM dbo.orders AS o CROSS APPLY (SELECT p.price, p.item FROM dbo.prices AS p WHERE p.item = o.item) AS v"
    theirs, ours = ask({"lineage": "price", "sql": q, "dialect": "tsql"}, sql("CREATE VIEW dbo.v AS " + q))
    assert mapping(ours)["dbo.v.price"] == (["copied"], ["dbo.prices.price"])
    assert theirs != ["dbo.prices.price"]                                # when this fails, the parser has changed: read it again
    package = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "fabric_backend" / "column_trace").glob("*.py"))
    assert not re.search(r"^\s*(from|import) .*lineage", package, re.M)


def test_the_docs_example_and_its_pyspark_by_hand_have_the_same_sources(ask):
    md = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    part = md[md.index("### Trace a column back to its source"):md.index("### Check the model before you ask Copilot")]
    code = {k: re.search(rf"```{k}\n(.*?)```", part, re.S).group(1) for k in ("sql", "python")}
    bare = lambda t: re.sub(r"\s+", " ", re.sub(r"--[^\n]*|\bGO\b", "", t)).strip()      # noqa: E731
    assert bare("".join(f["text"] for f in P.EXAMPLE)) == bare(code["sql"])               # one example, on the page and in the docs
    page, by_hand = ask({"files": P.EXAMPLE}, {"files": [{"name": "rebuild.py", "text": code["python"]}]})
    a, b = mapping(page), mapping(by_hand)
    assert page["not_read"] == by_hand["not_read"] == [] and page["questions"] == by_hand["questions"] == []
    for c in ("customer", "order_year", "net_sales"):
        assert a[f"report.top_customers.{c}"][1] == b[f"report.top_customers.{c}"][1], c
    assert a["report.top_customers.net_sales"][1] == [f"bronze.sales_lines.{c}" for c in ("Discount", "Qty", "UnitPrice")]
    rows = {c["name"]: [(r["level"], r["source"], r["source_column"], r["kind"], r["code"]) for r in c["rows"]]
            for o in page["objects"] if o["name"] == "report.top_customers" for c in o["columns"]}
    for level, table, column, kind, text in rows["order_year"] + rows["net_sales"]:
        assert any(kind in line and f"`{text}`" in line and column in line and (table in line) for line in part.splitlines() if line.startswith("|")), text
    assert [(c["type"], c["text"]) for c in page["conditions"]][0] == ("WHERE", "l.IsDeleted = 0")


# ------------------------------------------------------------------ what is never shown -------------------------------

SECRETS = ["Server=tcp:db.example;User ID=u;Password=hunter2secret;", "DefaultEndpointsProtocol=https;AccountName=a;AccountKey=" + "hunter2secret" * 6 + "==",
           "Bearer eyJhbGciOiJIUzI1NiJ9.eyJodW50ZXIyc2VjcmV0IjoxfQ.hunter2secrethunter2secret", "-----BEGIN PRIVATE KEY-----\nhunter2secret\n-----END PRIVATE KEY-----"]


@pytest.mark.parametrize("secret", SECRETS, ids=["connection-string", "storage-key", "token", "private-key"])
def test_a_file_with_a_secret_is_refused_whole_and_the_value_is_not_repeated(ask, secret):
    files = [{"name": "p.sql", "text": f"CREATE VIEW dbo.p AS SELECT s.a FROM dbo.s AS s;\nGO\nSELECT '{secret}' AS x INTO dbo.q FROM dbo.s;"},
             {"name": "n.ipynb", "text": ipynb(f"c = '''{secret}'''\nspark.table('a.b').write.saveAsTable('c.d')")},
             {"name": "ok.sql", "text": "CREATE VIEW dbo.ok AS SELECT s.a FROM dbo.s AS s;"}]
    a, = ask({"files": files, "take": True})
    assert [o["name"] for o in a["objects"]] == ["dbo.ok"] and sum(bool(f.get("refused")) for f in a["files"]) == 2
    book = zipfile.ZipFile(io.BytesIO(base64.b64decode(a.pop("xlsx"))))
    assert "hunter2" not in json.dumps(a) and not any(b"hunter2" in book.read(n) for n in book.namelist())


def test_a_column_called_password_is_only_a_name(ask):
    a, = ask(sql("CREATE VIEW dbo.v AS SELECT u.password_hash, u.api_key AS k FROM dbo.users AS u;"))
    assert mapping(a)["dbo.v.k"] == (["renamed"], ["dbo.users.api_key"]) and a["not_read"] == []


def test_values_that_can_be_about_a_person_are_hidden_and_all_of_them_on_request(ask):
    text = ("CREATE VIEW dbo.v AS SELECT CASE WHEN s.m = 'anna@example.com' THEN 'A17' WHEN s.p = '19850101-1234' THEN 'B' ELSE s.c END AS x, "
            "s.n * 1.25 AS y FROM dbo.s AS s WHERE s.phone = '+46 70 123 45 67';")
    plain, hidden = ask({**sql(text), "take": True}, {**sql(text, hide=True), "take": True})
    for a, gone, kept in ((plain, ("anna@", "19850101", "123 45 67"), ("A17", "1.25")), (hidden, ("anna@", "19850101", "123 45 67", "A17", "1.25"), ("s.c",))):
        book = zipfile.ZipFile(io.BytesIO(base64.b64decode(a.pop("xlsx"))))
        for shown in (json.dumps(a), "".join(book.read(n).decode() for n in book.namelist())):
            assert not [w for w in gone if w in shown] and all(w in shown for w in kept) and "(hidden)" in shown


# ------------------------------------------------------------------ the file ------------------------------------------

MAIN, REL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}", "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def sheets_of(raw):
    """[(sheet name, [[(value, quoted), ...] per row])], read as a spreadsheet does: workbook.xml, its relationships, the
    sheets and styles.xml. With the standard library, so it runs wherever the tests do. An empty cell is (None, False)."""
    book = zipfile.ZipFile(io.BytesIO(raw))
    part = lambda name: ElementTree.fromstring(book.read(name))                         # noqa: E731
    assert "xl/sharedStrings.xml" not in book.namelist()               # every text stands in its own cell
    quoted = [x.get("quotePrefix") == "1" for x in part("xl/styles.xml").find(f"{MAIN}cellXfs")]
    targets = {r.get("Id"): "xl/" + r.get("Target") for r in part("xl/_rels/workbook.xml.rels")}
    out = []
    for sheet in part("xl/workbook.xml").find(f"{MAIN}sheets"):
        rows = []
        for i, row in enumerate(part(targets[sheet.get(f"{REL}id")]).find(f"{MAIN}sheetData"), 1):
            assert row.get("r") == str(i)
            cells = []
            for c in row:
                letters, number = re.fullmatch(r"([A-Z]+)([0-9]+)", c.get("r")).groups()
                at = 0
                for x in letters:
                    at = at * 26 + ord(x) - 64
                assert number == str(i) and at > len(cells) and c.find(f"{MAIN}f") is None
                cells += [(None, False)] * (at - 1 - len(cells))
                assert c.get("t") in ("inlineStr", None)
                value = "".join(t.text or "" for t in c.iter(f"{MAIN}t")) if c.get("t") else int(c.find(f"{MAIN}v").text)
                cells.append((value, quoted[int(c.get("s"))]))
            rows.append(cells)
        width = len(rows[0])
        out.append((sheet.get("name"), [r + [(None, False)] * (width - len(r)) for r in rows]))
    return out


def test_the_excel_file_opens_as_text_and_holds_no_formula(ask):
    a, = ask({**sql("CREATE VIEW dbo.[=cmd|x] AS SELECT s.[=1+1] AS [@SUM(1)], s.b AS [-2], s.å AS [+3], '<b>&\x07' AS t FROM dbo.s AS s WHERE s.b > 0;"), "take": True})
    raw = base64.b64decode(a["xlsx"])
    book = zipfile.ZipFile(io.BytesIO(raw))
    assert book.testzip() is None
    for name in book.namelist():
        ElementTree.fromstring(book.read(name))                        # every part is well-formed
        assert b"<f>" not in book.read(name) and b"<f " not in book.read(name)
    sheets = sheets_of(raw)
    assert [n for n, _rows in sheets] == ["Mapping", "First sources", "Objects in order", "Joins and filters", "Not read"]
    cells = [c for _n, rows in sheets for row in rows for c in row]
    risky = [(v, quoted) for v, quoted in cells if isinstance(v, str) and v[:1] in ("=", "+", "-", "@")]
    assert {"=1+1", "@SUM(1)", "-2", "+3"} <= {v for v, _q in risky}
    assert all(quoted for _v, quoted in risky)
    assert any("å" in str(v) for v, _q in cells)


def test_no_step_is_missing_in_the_file_or_in_the_text(ask):
    a, = ask({"files": P.EXAMPLE, "take": True})
    (_m, rows), (_f, first) = sheets_of(base64.b64decode(a["xlsx"]))[:2]
    way = {(r[0][0], r[2][0]): tuple(v for v, _q in r[3:]) for r in first}     # not only the last step: that one is a copy
    assert way[("report.top_customers", "order_year")] == ("bronze.sales_headers.OrderDate", "cast, calculated, copied", "yes")
    steps = sum(len(c["rows"]) for o in a["objects"] for c in o["columns"])
    assert len(rows) == steps + 1 and all(any(v for v, _q in r) for r in rows)
    assert a["text"].count(" <- ") == steps


# ------------------------------------------------------------------ hostile and broken ---------------------------------

def test_hostile_input_gets_an_answer_and_the_rest_is_still_read(ask):
    good = "\nGO\nCREATE VIEW dbo.ok AS SELECT z.a FROM dbo.z AS z;"
    odd = {"brackets": "SELECT " + "(" * 5000 + "1" + ")" * 5000 + " AS x INTO dbo.b FROM dbo.c;" + good,
           "a sum of 5,000 columns": "SELECT " + "+".join(f"c.x{i}" for i in range(5000)) + " AS x INTO dbo.b FROM dbo.c AS c;" + good,
           "names": "CREATE VIEW [<script>alert(1)</script>] AS SELECT s.[<b>] FROM dbo.s AS s;" + good}
    for name, a in zip(odd, ask(*map(sql, odd.values()))):
        assert a["ok"] and a["faults"] == [] and mapping(a)["dbo.ok.a"] == (["copied"], ["dbo.z.a"]), name
    broken = {"cut.ipynb": '{"cells":[{', "list.ipynb": "[1,2]", "odd.ipynb": '{"cells":[1,{"cell_type":"code","source":5}]}', "deep.ipynb": "[" * 100000,
              "nul.sql": "\x00\x01 SELECT \x00;"}
    a, = ask({"files": [*({"name": k, "text": v} for k, v in broken.items()), {"name": "a.sql", "text": good}]})
    assert "dbo.ok.a" in mapping(a) and {"cut.ipynb", "list.ipynb", "deep.ipynb", "nul.sql"} <= {p["file"] for p in a["not_read"]}


def test_too_deep_too_large_and_empty_are_said_plainly(ask):
    stars = "\nGO\n".join(f"CREATE VIEW dbo.v{i + 1} AS SELECT * FROM dbo.v{i};" for i in range(700)) + "\nGO\nCREATE VIEW dbo.z AS SELECT q FROM dbo.v700;"
    grows = "\nGO\n".join(f"CREATE VIEW dbo.v{i + 1} AS SELECT a.x+b.x+a.y AS x, a.x+a.y*b.y AS y FROM dbo.v{i} a JOIN dbo.v{i} b ON 1=1;" for i in range(60))
    deep, big, empty, large = ask(sql(stars), sql(grows), sql("-- nothing"), sql("x" * 4_000_001))
    assert not deep["ok"] and "too many levels" in deep["says"]
    assert big["ok"] and sum(len(c["rows"]) for o in big["objects"] for c in o["columns"]) <= 41_000
    assert not empty["ok"] or empty["objects"] == []
    assert not large["ok"] or large["objects"] == []


def test_code_is_read_and_never_run(ask, tmp_path):
    mark = tmp_path / "ran"
    a, = ask({"files": [{"name": "n.ipynb", "text": ipynb(f"open({str(mark)!r}, 'w').write('x')\nimport os; os.system('touch {mark}')\nspark.table('a.b').select('c').write.saveAsTable('d.e')")}]})
    assert mapping(a)["d.e.c"] == (["copied"], ["a.b.c"]) and not mark.exists()


# ------------------------------------------------------------------ the switch -----------------------------------------

@pytest.fixture
def client():
    with TestClient(server.build_app(), base_url="https://testserver") as c:
        yield c


def test_off_there_is_no_page_and_check_is_as_without_the_round(monkeypatch, client):
    worker = (pages.STATIC_DIR / "check-worker.js").read_bytes()
    for value in (None, "", "0", "no", "off", "false"):
        monkeypatch.delenv(P.ENV, raising=False) if value is None else monkeypatch.setenv(P.ENV, value)
        off = pages.render("/check")
        assert "/trace" not in off and client.get("/check/worker.js").content == worker
        assert not re.search(r"<loc>https?://[^/<]+/trace<", client.get("/sitemap.xml").text)
        missing = client.get("/no-such-page")
        for path in ("/trace", "/trace/worker.js", "/trace/engine.zip", *(f"/static/trace/{f}" for f in FILES)):
            r = client.get(path)
            assert r.status_code == 404 and "Trace a column back" not in r.text, path
        assert client.get("/trace").headers["content-type"] == missing.headers["content-type"]
    with monkeypatch.context() as m:
        m.setattr(P, "link", lambda body: body)
        assert pages.render("/check") == off
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]                 # the new files are not in it
    names = zipfile.ZipFile(io.BytesIO(browser_check.engine_zip())).namelist()
    assert names and not [n for n in names if "column_trace" in n]     # and /check does not load them
    assert '"static/trace/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_the_server_never_imports_the_parser():
    code = ("import sys; from fabric_backend import server, pages; from fabric_backend.column_trace import page; server.build_app(); page.page_html(); "
            "page.engine_zip(); print('sqlglot' in sys.modules)")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=120, env=os.environ | {P.ENV: "1"})
    assert r.returncode == 0 and r.stdout.split()[-1] == "False", r.stderr[-2000:]
    assert "sqlglot" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").split("[project.optional-dependencies]")[0]


def test_on_the_page_answers_and_check_gains_one_line(monkeypatch, client):
    monkeypatch.delenv(P.ENV, raising=False)
    off = pages.render("/check")
    monkeypatch.setenv(P.ENV, "1")
    on = pages.render("/check")
    line = re.search(r'\n    <p class="trace-link">.*?</p>', on).group(0)
    assert on.replace(line, "") == off and 'href="/trace"' in line
    monkeypatch.setenv(check_postgres.ENV, "1")                        # beside the other panel both are there
    both = pages.render("/check")
    assert line in both and 'id="postgres"' in both
    r = client.get("/trace")
    assert r.status_code == 200 and "<h1>Trace a column back to its source</h1>" in r.text
    csp = r.headers["content-security-policy"]
    assert "connect-src 'none'" in csp and "form-action 'none'" in csp and "default-src 'self'" in csp
    w = client.get("/trace/worker.js").headers["content-security-policy"]
    assert re.search(r"connect-src (.*?);", w).group(1).split() == [f"testserver{p}" for p in ("/static/pyodide/", f"/static/trace/{P.WHEEL}", "/trace/engine.zip")]
    assert "default-src 'none'" in w
    names = zipfile.ZipFile(io.BytesIO(client.get("/trace/engine.zip").content)).namelist()
    assert sorted(names) == sorted(f"column_trace/{m}.py" for m in ("__init__", "answer", "engine", "frames", "read", "xlsx"))
    assert P.DOCS in r.text and "Trace a column back to its source" in client.get(P.DOCS).text
    assert '<a href="/trace">' in client.get(P.DOCS).text
    monkeypatch.delenv(P.ENV)
    assert '<a href="/trace">' not in client.get(P.DOCS).text


@pytest.mark.parametrize("host", ["evil.example; script-src *", "a b", "x'y", ""])
def test_a_strange_host_opens_nothing(host):
    assert "connect-src 'none'" in P.policy(host, "", True)


def test_the_wheel_is_the_one_the_notices_name():
    digest = hashlib.sha256((STATIC / P.WHEEL).read_bytes()).hexdigest()
    assert digest in (STATIC / "README.txt").read_text(encoding="utf-8")
    assert P.WHEEL in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert P.WHEEL in (STATIC / "worker.js").read_text(encoding="utf-8")
    z = zipfile.ZipFile(STATIC / P.WHEEL)
    assert "MIT License" in z.read("sqlglot-30.41.0.dist-info/licenses/LICENSE").decode()
    assert not [n for n in z.namelist() if n.endswith((".so", ".pyd"))]


def test_the_page_says_what_the_code_does():
    html = P.page_html().decode()
    js = "\n".join(x for f in ("trace.js", "worker.js") for x in (STATIC / f).read_text(encoding="utf-8").splitlines() if not x.lstrip().startswith("//"))
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function", "XMLHttpRequest", "sendBeacon", "WebSocket", "new Image",
                "localStorage", "sessionStorage", "document.cookie", "indexedDB", "http://", "https://"):
        assert bad not in js, bad
    assert "fetch(" not in (STATIC / "trace.js").read_text(encoding="utf-8")
    body = html[html.index('id="tr"'):html.index('id="tr-example-files"')]
    assert "sends nothing back" in body and "<form" not in body
    assert body.count('autocomplete="off"') == body.count("<textarea") + body.count('type="search"')
    assert f"{400} files and {4} million characters" in body
    for w in ("integrated with", "works with", "partner", "proven", "seamless", "one-click", "not tried", "official", "verified"):
        assert w not in body.lower() and w not in js.lower(), w


def test_the_style_uses_the_sites_tokens():
    css = (STATIC / "trace.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?![^{]*\{)|rgba?\(|hsla?\(", css)
    site = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    assert all(f"--{u}:" in site for u in re.findall(r"var\(--([a-z0-9-]+)", css) if u != "l")


# ------------------------------------------------------------------ in Chromium ----------------------------------------

@pytest.fixture(scope="module")
def site():
    ready = bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                                                          capture_output=True, cwd=ROOT, timeout=60).returncode == 0
    if not ready:
        if os.environ.get("CI"):
            pytest.fail("COLLIN1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if axe_core(AXE_JS.parents[2]):
        if os.environ.get("CI"):
            pytest.fail("COLLIN1: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    with live_server({"COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1", P.ENV: "1"}) as base:
        yield base


@pytest.fixture(scope="module")
def opened(tmp_path_factory):
    """The files the browser opens: Fabric's format, an .ipynb with a saved result, a broken one, a password, odd names."""
    d = tmp_path_factory.mktemp("collin1_files")
    (d / "notebook-content.py").write_text(GIT, encoding="utf-8")
    nb = json.loads(ipynb("from pyspark.sql import functions as F\no = spark.table('silver.orders')",
                          "o.groupBy('customer_id').agg(F.sum('net').alias('net')).write.saveAsTable('gold.customers')"))
    nb["cells"][0]["outputs"] = [{"output_type": "stream", "name": "stdout", "text": ["a saved result\n"]}]
    (d / "customers.ipynb").write_text(json.dumps(nb), encoding="utf-8")
    (d / "broken.ipynb").write_text('{"cells": [{"cell_type": "code", "source": ["df = spark', encoding="utf-8")
    (d / "password.sql").write_text("CREATE VIEW dbo.p AS SELECT s.a FROM dbo.s AS s;\nGO\nSELECT 'Server=tcp:db;User=u;Password=hunter2;' AS c INTO dbo.q;\n", encoding="utf-8")
    (d / "names.sql").write_text("CREATE VIEW dbo.[<img src=x onerror=alert(1)>] AS\nSELECT s.[=1+1] AS [<script>alert(1)</script>], s.b AS [@SUM(A1)] FROM dbo.s AS s;\n", encoding="utf-8")
    (d / "picture.png").write_bytes(b"\x89PNG")
    return d


RUNS = [(1280, 900, "light"), (1280, 900, "dark"), (390, 844, "light"), (390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[2]}" for r in RUNS])
def run(request, site, opened):
    w, h, scheme = request.param
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else "")
    r = subprocess.run(["node", str(TESTS / "collin1_trace_browser.js"), site, str(w), str(h), scheme, str(AXE_JS), str(opened), SHOTS],
                       capture_output=True, text=True, timeout=600, cwd=ROOT, env=os.environ | {"PLAYWRIGHT_CHROMIUM": exe})
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_browser_the_example_by_keyboard_is_the_engines_answer(run, ask):
    a, = ask({"files": P.EXAMPLE, "take": True})
    assert run["link"] == "Trace a column back to its source" and "Open a file or paste" in run["empty"]
    assert run["says"] == a["says"] and run["focus"] == "tr-out-h" and len(run["objects"]) == 4
    assert run["picked"] == "net_sales_per_order" and run["found"] == 1
    c = next(c for o in a["objects"] if o["name"] == "report.top_customers" for c in o["columns"] if c["name"] == "net_sales_per_order")
    assert all(o in run["way"] for o in c["origins"]) and "Level 3" in run["way"] and "2_gold.sql, line 15" in run["way"]
    assert run["copied"] is None or run["copied"].replace("\r", "").strip() == a["text"].strip()
    assert run["download"] == "column-mapping.xlsx" and run["cleared"]
    mine, theirs = (zipfile.ZipFile(io.BytesIO(base64.b64decode(x))) for x in (a["xlsx"], run["xlsx"]))
    assert {n: mine.read(n) for n in mine.namelist()} == {n: theirs.read(n) for n in theirs.namelist()}


def test_browser_opened_files_and_what_is_not_read(run):
    assert run["listed"] == ["broken.ipynb", "customers.ipynb", "names.sql", "notebook-content.py", "password.sql"]
    assert "1 file passed over" in run["passed"] and "looks like a password" in run["files_says"]
    assert "broken.ipynb" in run["not_read"] and "password.sql, line 3" in run["not_read"] and run["html"] is False
    assert run["markup"] == {"shown": True, "tags": 0}
    assert "orders and dbo.orders" in run["ask"] and run["asked"]["left"] == ""
    assert "anna@" not in run["hidden"]["way"] and "A17" in run["hidden"]["way"] and "A17" not in run["hide"]
    assert "60 brackets" in run["deep"]["not"] and "1 traced" in run["deep"]["says"]
    assert "too many levels" in run["levels"]["err"] and run["stopped"] == "Stopped." and "1 traced" in run["again"]


def test_browser_axe_width_and_only_the_pages_own_files_are_fetched(run):
    assert run["violations"] == [] and run["errors"] == []
    assert all(o["px"] <= 0 for o in run["overflow"]), run["overflow"]
    after = run["requests"][run["before"]:]
    own = r"GET (/static/pyodide/[\w.-]+|/static/trace/[\w.-]+|/trace/worker\.js|/trace/engine\.zip)(\?v=[0-9a-f]{10})? "
    assert after and all(re.fullmatch(own, q) or q.startswith("GET blob:") for q in after), after
    assert run["stored"] == "{}0"
