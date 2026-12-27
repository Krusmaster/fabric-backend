"""Round DBSTART1 (27 December 2026): "My data is not in Fabric yet" on /app (fabric_backend/guided_outside.py,
static/outside/), behind KRUSGRAPH_OUTSIDE_FABRIC, off by default. Synthetic data and invented names only.

- Off: the /app page is byte for byte the page without the round; the route and the files are the site's 404.
- On: one stylesheet, one empty place, one script; the route sits behind /app's locks and its own rate limit.
- The plan, the report and the comparison are made in the request and nothing of the file is logged or kept.
- Names from the file are answered as JSON text, and the script sets text only.
- With KRUSGRAPH_DB_EXPORT or KRUSGRAPH_MIGRATION_TOOLS off the page is told so and no plan is made."""
from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import dbstart1_support as d  # noqa: E402
from fabric_backend import guided_app, guided_outside as G, outside_fabric as O, pages, server  # noqa: E402
from test_aud1_audit import ROOT, banned_in  # noqa: E402

STATIC = pages.STATIC_DIR / G.STATIC_SUB
H = {"Origin": s.ORIGIN, "Content-Type": "application/json"}
URL = guided_app.OUTSIDE


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _client(monkeypatch, keys, *on):
    for k in d.SWITCHES:
        monkeypatch.delenv(k, raising=False)
    for k in on:
        monkeypatch.setenv(k, "1")
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    return c


@pytest.fixture
def app(monkeypatch, keys):
    return _client(monkeypatch, keys, *d.SWITCHES)


def _post(c, **body):
    return c.post(URL, content=json.dumps(body), headers=H)


def test_off_the_page_the_route_and_the_files_are_as_without_the_round(monkeypatch, keys):
    others = [k for k in d.SWITCHES if k != O.ENV]
    c = _client(monkeypatch, keys, *others)
    off = c.get(guided_app.PATH)
    monkeypatch.setattr(G, "page_parts", lambda: None)
    without = _client(monkeypatch, keys, *others).get(guided_app.PATH)
    assert off.content == without.content
    assert off.headers["content-security-policy"] == without.headers["content-security-policy"]
    assert "outside" not in off.text.lower()
    r, other = _post(c, action="step", step="outside"), c.post(guided_app.PATH + "/api/no-such", content="{}", headers=H)
    assert r.status_code == other.status_code == 404 and r.text == other.text
    for name in ("outside.js", "outside.css"):
        assert (STATIC / name).is_file()
        r, other = c.get(f"/static/{G.STATIC_SUB}/{name}"), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text


def test_on_the_page_gains_one_stylesheet_one_place_one_script(monkeypatch, keys):
    off = _client(monkeypatch, keys).get(guided_app.PATH).text
    c = _client(monkeypatch, keys, O.ENV)
    on, parts = c.get(guided_app.PATH).text, G.page_parts()
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert c.get(f"/static/outside/outside.js?v={G.outside_version()}").status_code == c.get("/static/outside/outside.css").status_code == 200


def test_the_files_are_package_data_and_the_script_sets_text_only():
    assert '"static/outside/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    js = (STATIC / "outside.js").read_text(encoding="utf-8")
    for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "eval(", "document.write", "localStorage", "sessionStorage", "indexedDB"):
        assert bad not in js.replace("never in the browser's storage", ""), bad
    strings = " ".join(re.findall(r"'([^'\\]*(?:\\.[^'\\]*)*)'", js))
    assert banned_in(strings) == []


def test_the_route_takes_the_locks_of_app(app):
    body = json.dumps({"action": "step", "step": "outside"})
    assert app.post(URL, content=body, headers={**H, "Origin": "https://evil.example"}).status_code == 403
    assert app.post(URL, content=body, headers={"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert app.post(URL, content=body, headers={**H, "Content-Type": "text/plain"}).status_code == 403
    anon = TestClient(app.app, base_url=s.ORIGIN, follow_redirects=False)
    assert anon.post(URL, content=body, headers=H).status_code == 401
    r = app.post(URL, content=body, headers=H)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    assert len(r.json()["choices"]) == 9


@pytest.mark.parametrize("bad", [[], {}, {"action": "nope"}, {"action": "step"}, {"action": "step", "step": "check"},
                                 {"action": "step", "step": 7}, {"action": "step", "step": "outside", "export": "x"},
                                 {"action": "plan", "system": ["postgres"], "export": "{}"}, {"action": "go", "workspace": "w"},
                                 {"action": "plan", "system": "postgres" * 90, "export": "{}"}])
def test_a_request_that_is_not_readable_is_refused(app, bad):
    r = app.post(URL, content=json.dumps(bad), headers=H)
    assert r.status_code == 400 and r.json()["kind"] == "bad_request"


def test_the_rate_limit_answers_in_words(app, monkeypatch):
    monkeypatch.setattr(G, "RATE", "2/minute")
    got = [_post(app, action="step", step="outside").status_code for _ in range(3)]
    assert got == [200, 200, 429]


@pytest.mark.parametrize("missing", ["KRUSGRAPH_DB_EXPORT", "KRUSGRAPH_MIGRATION_TOOLS"])
def test_with_a_dependency_off_the_page_offers_the_ways_that_work(monkeypatch, keys, missing):
    c = _client(monkeypatch, keys, *[k for k in d.SWITCHES if k != missing])
    v = _post(c, action="step", step="outside:postgres").json()
    assert v["export_here"] is False and [x["step"].split(":")[2] for x in v["choices"]] == ["local", "land"]
    r = _post(c, action="plan", system="postgres", export=d.POSTGRES)
    assert r.status_code == 400 and r.json()["kind"] == "unsupported"


def test_the_postgresql_plan_with_and_without_the_count(app):
    p = _post(app, action="plan", system="postgres", export=d.POSTGRES).json()["plan"]
    assert p["counts"]["tables"] == 10 and p["result"] == "none" and p["state"]["not_counted"] == p["counts"]["keys"] + p["counts"]["links"]
    assert p["count_script"]["sql"].count("krusgraph-count-1|") >= 1 and p["count_script"]["file"] in p["count_note"]["text"]
    q = _post(app, action="plan", system="postgres", export=d.POSTGRES, counts=d.COUNTS).json()["plan"]
    assert (q["state"]["holds"], q["state"]["broken"], q["state"]["not_counted"]) == (11, 4, 3) and len(q["broken"]) == 4


def test_the_sql_server_file_asks_which_schema_first(app):
    v = _post(app, action="plan", system="sqlserver", export=d.SQLSERVER).json()
    assert [x["name"] for x in v["choose_schema"]] == ["Försäljning", "dbo", "hr", "sales"]
    p = _post(app, action="plan", system="sqlserver", export=d.SQLSERVER, schema="sales").json()["plan"]
    assert p["schema"] == "sales" and p["counts"]["tables"] == 13 and p["counts"]["views"] == 2


def test_the_report_is_two_files(app):
    files = _post(app, action="report", system="postgres", export=d.POSTGRES, counts=d.COUNTS).json()["files"]
    assert [f["name"].rsplit(".", 1)[1] for f in files] == ["md", "json"]
    assert "order_lines" in files[0]["text"] and json.loads(files[1]["text"])


@pytest.mark.parametrize("export", ["", "not json", "{}", '{"format": "krusgraph-db-export"}', "[" * 5000])
def test_a_file_that_is_not_the_export_is_explained(app, export):
    v = _post(app, action="plan", system="postgres", export=export).json()
    assert v["error"] and v["kind"] and "Traceback" not in json.dumps(v)


def test_a_file_as_large_as_the_page_allows_reaches_the_reader(app):
    from fabric_backend.migration_tools import MAX_EXPORT_BYTES
    doc = json.loads(d.POSTGRES)
    doc["note"] = ""
    doc["note"] = '"\\' * ((MAX_EXPORT_BYTES - len(json.dumps(doc, ensure_ascii=False).encode()) - 10) // 4)     # escaped twice on its way
    text = json.dumps(doc, ensure_ascii=False)
    assert 0.98 * MAX_EXPORT_BYTES < len(text.encode()) <= MAX_EXPORT_BYTES
    r = _post(app, action="plan", system="postgres", export=text)
    assert r.status_code == 200, r.text[:300]
    r = _post(app, action="plan", system="postgres", export=text + " " * MAX_EXPORT_BYTES)
    assert r.status_code == 413 or r.json()["error"]


def test_nothing_of_the_file_is_logged_or_kept(app, capsys):
    before = {k: len(v) for k, v in vars(guided_app).items() if isinstance(v, dict)}
    text = d.POSTGRES.replace("suppliers", "zebra_ledger").replace("supplier_code", "zebra_code")
    v = _post(app, action="plan", system="postgres", export=text).json()
    assert "zebra_ledger" in json.dumps(v)
    out = capsys.readouterr()
    assert "outside_plan" in out.out + out.err and "zebra" not in out.out + out.err
    assert {k: len(v) for k, v in vars(guided_app).items() if isinstance(v, dict)} == before


def test_names_that_are_markup_are_answered_as_text(app):
    r = _post(app, action="plan", system="postgres", export=d.with_markup())
    assert r.headers["content-type"].startswith("application/json")
    p = r.json()["plan"]
    assert p["schema"] == d.MARKUP and any(t["name"].lower() == d.MARKUP.lower() for t in p["tables"])


def test_after_landing_the_tables_are_counted_next_to_the_plan(app, monkeypatch):
    asked = []
    monkeypatch.setattr(server, "_connected", lambda *a, **k: asked.append(a[:3]) or d.landed())
    where = {"workspace": "demo", "source": "demo_lh", "fabric_schema": "dbo"}
    c = _post(app, action="compare", system="postgres", export=d.POSTGRES, counts=d.COUNTS, **where).json()["compare"]
    assert asked == [("demo", "demo_lh", "dbo")]
    assert c["tables"]["planned"] == 10 and c["tables"]["landed"] == 7 and sorted(x.lower() for x in c["tables"]["missing"]) == d.NOT_LANDED
    by = {x["name"]: x for x in c["items"]}
    link = by["orders (customer_id) → customers"]
    assert link["state"] == "broken" and "7" in link["says"] and link["before"].startswith("7 rows without a match")
    assert by["customers (customer_id)"]["state"] == "holds"
    assert c["state"]["holds"] + c["state"]["broken"] + c["state"]["not_counted"] == len(c["items"])
    r = _post(app, action="compare", system="postgres", export=d.POSTGRES).json()
    assert "choose where the tables landed" in r["error"]


def test_going_on_keeps_the_place_so_the_chat_offers_it(app, monkeypatch):
    s.data(monkeypatch)
    assert _post(app, action="go", workspace="demo", source="demo_lh", fabric_schema="dbo").json() == {"go": "/app"}
    v = s.step(app, {}).json()
    assert "demo › demo_lh › dbo" in json.dumps(v, ensure_ascii=False)
