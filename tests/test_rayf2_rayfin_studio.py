"""Round RAYF2 (22 December 2026): the data product's pages in the App (Rayfin, preview) package
(fabric_backend/rayfin_studio.py, docs/RAYFIN-APP.md section 10).

With KRUSGRAPH_RAYFIN_STUDIO_PAGES=1 the package adds read-only pages that show the data product as the Krusgraph item
saw it (sources, relationship map, checks, decisions, built items, lineage), from a snapshot of the studio state
version 2 bundled with the app. Off (the default) the package is as before. Synthetic data only: the shop and the mill
workshop. Nothing here runs against Fabric or `rayfin up`.
"""
from __future__ import annotations

import base64
import io
import json
import re
import zipfile

import pytest

pytest.importorskip("jwt")

from fabric_backend import demo, evidence, mill, rayfin_app, rayfin_studio as rs, review, seed  # noqa: E402
from fabric_backend.infer import plan  # noqa: E402
from test_rayfin_app import _project, _tsc, node_modules  # noqa: E402,F401  (the pinned packages, installed when missing)
from test_workload_api import keys, tok  # noqa: E402,F401
from test_workload_create import make  # noqa: E402,F401  (the workload API against a workspace double)

AT = "2026-12-22T10:00Z"
SHOP = {"platform": "lakehouse", "source": "demo_lh", "schema": "shop"}
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
BUILT = [{"id": "11111111-1111-1111-1111-111111111111", "name": "shop_model", "type": "SemanticModel",
          "output": "semantic_model", "workspace": "22222222-2222-2222-2222-222222222222"},
         {"id": "33333333-3333-3333-3333-333333333333", "name": "shop_report", "type": "Report", "output": "report"}]
STUDIO_FILES = {rs.SNAPSHOT_JSON, rs.SNAPSHOT_TS, rs.STUDIO_TSX, rs.STUDIO_CSS,
                *(f"src/pages/{c}.tsx" for _i, _t, c, _s, _w in rs.PAGES)}


def _base(schema, execute, source, decisions=None):
    p = plan(schema)
    v = evidence.validate(p, execute, max_items=200)
    return p, v, review.build(p, plan(schema), source, checks=v, checked_at="2026-12-13T09:00Z", decisions=decisions)


@pytest.fixture(scope="module")
def shop():
    return _base(seed.schema("shop"), demo._demo_db(), SHOP)


@pytest.fixture(scope="module")
def mill_base():
    src = mill.source()
    return _base(src.schema, src.execute, {"platform": "lakehouse", "source": "mill_lh", "schema": "mill"},
                 [{"item": "rel:sales_orders.bill_to_customer_id>customers", "review": "accepted", "reason": "bill-to is a customer"}])


def _snap(base, **kw):
    p, v, rv = base
    return rs.snapshot(p, rv, taken_at=AT, validation=v, product=kw.pop("product", "shop"), **kw)


def _pkg(base, snap=None):
    p = base[0]
    chosen = rayfin_app.resolve(rayfin_app.options(p), None)
    return rayfin_app.package(p, chosen, title="Shop sales", studio=snap)


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


# ------------------------------------------------------------------ the switch -------------------------------------

def test_off_by_default_and_the_package_is_as_before(shop, monkeypatch):
    monkeypatch.delenv(rs.SWITCH, raising=False)
    assert not rs.on() and rs.on({rs.SWITCH: "1"}) and not rs.on({rs.SWITCH: "0"})
    before = _pkg(shop)
    assert not STUDIO_FILES & set(before["files"])
    app = before["files"]["src/App.tsx"]
    assert "kg-studio" not in app and "group:" not in app and "<Nav pages={PAGES}" in app
    assert rayfin_app.app_tsx(before["pages"], before["connector"]) == app            # the default: the bytes of before
    md = rayfin_app.readme("shop_app", before["pages"], rayfin_app.api_summary(shop[0], "shop", "SqlAnalyticsEndpoint"), [], "why")
    assert "Data product" not in md and rs.SNAPSHOT_JSON not in md


# ------------------------------------------------------------------ the snapshot -----------------------------------

def test_the_snapshot_is_a_closed_set_of_fields(shop):
    s = _snap(shop, created=BUILT)
    assert set(s) == {"format", "version", "read_only", "taken_at", "taken_words", "state_id", "plan_id", "product", "stages",
                      "tables", "links", "checks", "decisions", "built", "read_back", "lineage"}
    assert s["format"] == "krusgraph-app-studio" and s["version"] == 1 and s["read_only"] is True
    assert s["taken_words"] == "22 December 2026, 10:00 UTC" and s["checks"]["checked_at"] == "13 December 2026, 09:00 UTC"
    assert [t["name"] for t in s["tables"]] == sorted(seed.schema("shop").tables, key=str.lower)
    assert {tuple(t) for t in s["tables"]} == {("name", "role", "columns", "key", "personal")}
    assert all(set(l) == {"id", "label", "from", "to", "columns", "target_columns", "rule", "rule_words", "certainty", "review",
                          "check", "tone", "counted", "waits"} for l in s["links"])
    assert [st["id"] for st in s["stages"]] == ["source", "plan", "decisions", "built", "read_back", "lineage"]
    assert s["built"] == [{"name": "shop_model", "type": "SemanticModel", "kind": "semantic_model"},
                          {"name": "shop_report", "type": "Report", "kind": "report"}]
    assert next(st for st in s["stages"] if st["id"] == "built")["line"] == "2 items built"
    link = next(l for l in s["links"] if l["id"] == "rel:order_items.order_id>orders")
    assert (link["check"], link["tone"], link["rule"], link["label"]) == ("Holds", "ok", "R1", "order_items.order_id → orders")
    assert link["counted"] == "134 rows with a value, 0 point at nothing"
    assert s["checks"]["keys"] == "Keys 6 of 6 hold." and s["checks"]["open"] == []
    assert s["decisions"]["questions"][0]["about"] == "Key of audit_log"
    assert {t["name"]: t["personal"] for t in s["tables"]}["addresses"] == [{"column": "city", "rule": "P5"}]


def test_the_snapshot_says_what_fails_and_what_waits(mill_base):
    s = _snap(mill_base, product="mill")
    bad = {x["id"]: x for x in s["checks"]["open"]}
    assert bad["key:stg_supplier_prices"]["state"] == "Fails" and bad["key:stg_supplier_prices"]["tone"] == "bad"
    assert "duplicate" in bad["key:stg_supplier_prices"]["reason"]
    waits = {d["id"]: d for d in s["decisions"]["open"]}
    d = waits["rel:sales_order_lines.item_id>items"]
    assert d["label"] == "sales_order_lines.item_id → items" and "point at nothing" in " ".join(d["evidence"])
    assert s["decisions"]["made"] == [{"id": "rel:sales_orders.bill_to_customer_id>customers",
                                       "label": "sales_orders.bill_to_customer_id → customers", "review": "Accepted",
                                       "reason": "bill-to is a customer"}]
    assert any(l["waits"] for l in s["links"])
    plan_stage = next(st for st in s["stages"] if st["id"] == "plan")
    assert "fails" in plan_stage["line"] and plan_stage["next"] == "Count again"


def test_no_row_value_no_guid_no_url(shop):
    p, v, rv = shop
    planted = json.loads(json.dumps(rv))
    planted["open_questions"] = [{"about": "key:audit_log", "question": "See https://example.invalid/x?ctid=" + "4" * 8 +
                                  "-4444-4444-4444-" + "4" * 12 + " for audit_log."}]
    s = rs.snapshot(p, planted, taken_at=AT, validation=v, created=BUILT, product="shop")
    text = rs.dumps(s)
    assert not GUID.search(text) and "://" not in text and "example.invalid" not in text
    assert "(link left out)" in s["decisions"]["questions"][0]["question"]
    personal = {(t["name"], x["column"]) for t in s["tables"] for x in t["personal"]}
    for t, rws in seed.rows().items():                            # no value of a column that looks like personal data
        cols = [c.split()[0] for c in seed.SCHEMAS[t].split(", ")]
        for r in rws:
            for c, val in zip(cols, r):
                if (t, c) in personal and isinstance(val, str) and len(val) > 3:
                    assert val not in text, (t, c)
    assert personal                                               # the shop has such columns: the test means something
    for word in _strings(s):
        assert not re.search(r"\b(secret|password|token)\s*[:=]", word, re.I)


def test_the_same_inputs_give_the_same_bytes_and_the_json_is_the_ts(shop):
    a, b = _snap(shop, created=BUILT), _snap(shop, created=BUILT)
    assert rs.dumps(a) == rs.dumps(b)
    files = rs.files(a)
    ts = files[rs.SNAPSHOT_TS]
    literal = ts.split("export const SNAPSHOT: StudioSnapshot = ", 1)[1].rstrip().rstrip(";")
    assert json.loads(literal) == json.loads(files[rs.SNAPSHOT_JSON]) == a


# ------------------------------------------------------------------ the files and the pages --------------------------

def test_the_package_has_the_studio_pages_after_the_data_pages(shop):
    pkg = _pkg(shop, _snap(shop, created=BUILT))
    f = pkg["files"]
    assert STUDIO_FILES <= set(f)
    groups = [p["group"] for p in pkg["pages"]]
    assert groups == sorted(groups, key=lambda g: g != rs.DATA_GROUP) and groups[-1] == rs.STUDIO_GROUP
    assert [p["title"] for p in pkg["pages"] if p["group"] == rs.STUDIO_GROUP] == [
        "Sources", "Relationship map", "Checks", "Decisions", "Built items", "Lineage"]
    app = f["src/App.tsx"]
    assert "<StudioNav pages={PAGES}" in app and "<Nav " not in app and "import './krusgraph-studio.css';" in app
    assert app.count('group: "Data product"') == 6 and 'group: "Data"' in app
    assert re.findall(r"render: \(\) => <(Studio\w+) />", app) == [c for _i, _t, c, _s, _w in rs.PAGES]
    assert '<div className="kg-shell">' in app


def test_the_studio_pages_never_write_and_make_no_request(shop):
    f = rs.files(_snap(shop, created=BUILT))
    for path, text in f.items():
        if not path.endswith((".ts", ".tsx", ".css")):
            continue
        assert not re.search(r"\.(create|update|delete)\(|'(create|update|delete)'|mutation", text, re.I), path
        assert not re.search(r"\bfetch\(|XMLHttpRequest|WebSocket|https?://|@import|getConnectorsClient|connectors\.", text), path
        assert "dangerouslySetInnerHTML" not in text and "localStorage" not in text and "<a " not in text, path
        assert not GUID.search(text), path
        imports = set(re.findall(r"from '([^']*)'", text))
        assert imports <= {"react", "../components/kg-ui", "../components/kg-studio", "../lib/studio-snapshot"}, (path, imports)
    for _i, title, comp, stage, _w in rs.PAGES:
        page = f[f"src/pages/{comp}.tsx"]
        assert "<SnapshotNote />" in page and f'<StageLine stage="{stage}" />' in page and f'title="{title}"' in page
        assert "onClick" not in page and "<button" not in page and "<form" not in page   # nothing to press on a page
    ui = f[rs.STUDIO_TSX]
    assert "Next step, in the Krusgraph item: " in ui and "taken {SNAPSHOT.taken_words}" in ui
    assert "min-height: 44px" in f[rs.STUDIO_CSS] and "@media (max-width: 720px)" in f[rs.STUDIO_CSS]


def test_the_readme_says_snapshot_protected_and_where_writes_are(shop):
    s = _snap(shop, created=BUILT)
    md = rs.readme_section(s)
    for part in ("22 December 2026, 10:00 UTC", s["state_id"], "assetAccess: protected", "never write",
                 "Check, Decide and Create are done in the Krusgraph item", "no URL, no item, workspace or tenant id"):
        assert part in md, part


# ------------------------------------------------------------------ through the workload API ------------------------

def test_the_dry_run_carries_the_studio_pages_only_with_the_switch(make, monkeypatch):  # noqa: F811
    from test_n181_rayfin_app import Apps, _app
    from test_workload_create import _review
    client, fake, priv = make(Apps())
    rv = _review(client, priv)
    monkeypatch.delenv(rs.SWITCH, raising=False)
    off = _app(client, priv, rv)["answer"]
    assert "studio" not in off and rs.SNAPSHOT_JSON not in off["files"]
    monkeypatch.setenv(rs.SWITCH, "1")
    built = [{"type": "SemanticModel", "id": "11111111-1111-1111-1111-111111111111", "name": "shop_model",
              "output": "semantic_model", "workspace": "22222222-2222-2222-2222-222222222222"}]
    a = _app(client, priv, rv, created=built)["answer"]
    assert a["studio"]["switch"] == rs.SWITCH and a["studio"]["pages"][0] == "Sources"
    assert a["studio"]["writes"].startswith("none") and a["published"] is False
    assert STUDIO_FILES <= set(a["files"])
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(a["package"]["zip_base64"])))
    snap = json.loads(z.read(rs.SNAPSHOT_JSON))
    assert snap["built"] == [{"name": "shop_model", "type": "SemanticModel", "kind": "semantic_model"}]
    assert not GUID.search(z.read(rs.SNAPSHOT_JSON).decode()) and not GUID.search(z.read(rs.SNAPSHOT_TS).decode())
    assert "## The data product's pages (snapshot)" in z.read("KRUSGRAPH-APP.md").decode()
    assert [p["title"] for p in a["pages"]][-6:] == [t for _i, t, _c, _s, _w in rs.PAGES]
    assert not [c for c in fake.calls if c[0] in ("POST", "PATCH") and not c[1].endswith("/getDefinition")]   # a dry run


# ------------------------------------------------------------------ type check -------------------------------------

@pytest.mark.parametrize("case", ["shop_built", "mill_open"])
def test_the_package_with_the_studio_pages_type_checks(case, shop, mill_base, node_modules, tmp_path):  # noqa: F811
    base, snap = (shop, _snap(shop, created=BUILT)) if case == "shop_built" else (mill_base, _snap(mill_base, product="mill"))
    files = _pkg(base, snap)["files"]
    root = _project(tmp_path / case, node_modules, files)
    for config in ("rayfin/tsconfig.json", "tsconfig.json"):
        r = _tsc(root, config)
        assert r.returncode == 0, r.stdout + r.stderr


def test_the_type_check_fails_on_a_snapshot_of_the_wrong_shape(shop, node_modules, tmp_path):  # noqa: F811
    snap = _snap(shop)
    snap["tables"][0]["key"] = {"columns": "not a list"}
    files = _pkg(shop, snap)["files"]
    root = _project(tmp_path / "wrong", node_modules, files)
    r = _tsc(root, "tsconfig.json")
    assert r.returncode != 0 and "studio-snapshot.ts" in r.stdout



# ------------------------------------------------------------------ rendered: every studio page, axe, 375 px ---------

@pytest.fixture(scope="module")
def rendered(shop, node_modules, tmp_path_factory):  # noqa: F811
    """The package with the studio pages built with Vite against the fake connector and checked in Chromium
    (tests/fixtures/rayfin_check/render/studio.mjs). Screenshots go to RAYFIN_APP_SHOTS, never into the repository."""
    import os
    import subprocess
    from pathlib import Path
    from test_n189_rayfin_design import RENDER, _fake_rows, _playwright
    if not _playwright():
        pytest.skip("node + playwright not available")
    p, v, rv = shop
    shop_rows = plan(seed.schema("shop"), keys=demo.DEMO_KEYS, execute=demo._demo_db())
    snap = rs.snapshot(p, rv, taken_at=AT, validation=v, created=BUILT, product="Shop sales")
    files = rayfin_app.package(shop_rows, rayfin_app.resolve(rayfin_app.options(shop_rows), None), title="Shop sales",
                               studio=snap)["files"]
    root = _project(tmp_path_factory.mktemp("render-studio") / "app", node_modules, files)
    (root / "kg-render").mkdir()
    (root / "kg-render" / "fake-data.json").write_text(json.dumps(_fake_rows()), encoding="utf-8")
    shots = Path(os.environ.get("RAYFIN_APP_SHOTS") or tmp_path_factory.mktemp("shots"))
    cmd = ["node", str(RENDER / "studio.mjs"), str(root), str(shots)]
    if os.environ.get("PLAYWRIGHT_CHROMIUM"):
        cmd.append(os.environ["PLAYWRIGHT_CHROMIUM"])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_rendered_studio_pages_pass_axe_fit_375_px_and_never_write(rendered):
    titles = [t for _i, t, _c, _s, _w in rs.PAGES]
    assert rendered["checks"]["groups"] == [{"title": "Data", "pages": ["Overview", "products", "orders", "order_items"]},
                                            {"title": "Data product", "pages": titles}]
    slugs = [re.sub(r"[^a-z]+", "-", t.lower()) for t in titles]
    assert set(rendered["axe"]) == {f"{s}-{z}-{t}" for s in slugs for z in ("desktop", "phone") for t in ("light", "dark")}
    assert {k: v for k, v in rendered["axe"].items() if v} == {}
    assert all(v <= 0 for v in rendered["overflow"].values()), rendered["overflow"]
    assert rendered["errors"] == [] and rendered["external"] == [] and rendered["mutations"] == []
    c = rendered["checks"]
    assert c["first_tab"] == "Skip to the content" and c["after_enter"] == "Relationship map"
    assert min(c["target_heights"]) >= 44
    for title in titles:
        pg = c["pages"][title]
        assert pg["heading"] == title and pg["buttons"] == 0                 # nothing on a page to press
        assert "taken 22 December 2026, 10:00 UTC" in pg["snapshot"]
    assert "Next step, in the Krusgraph item: Decide 1." in c["pages"]["Decisions"]["stage"]
    assert "order_items.order_id → orders" not in c["pages"]["Relationship map"]["text"]   # the map says it per table
    assert "order_id → orders.order_id" in c["pages"]["Relationship map"]["text"]
    assert "shop_model" in c["pages"]["Built items"]["text"] and "shop_report" in c["pages"]["Lineage"]["text"]
    assert "city (P5)" in c["pages"]["Sources"]["text"]
