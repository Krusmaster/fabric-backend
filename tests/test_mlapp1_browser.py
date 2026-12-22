"""Round MLAPP1: several lakehouses and several schemas in /app, clicked through in Chromium at 390 px and 1280 px
(tests/mlapp1_app_browser.js). The invented tenant of tests/ap2b_support.py (build_ws with build_lh and out_lh); the
lakehouse reads, the shortcuts' dry run and Create are doubles here (shortcut_plan.plan on invented dicts), and Create
adds the product lakehouse krusgraph_product with its two shortcut schemas, so the schema step after it is the one a
person sees. Checked: the words of both tick-box steps, the dry run's names, product, permission and buttons, the confirm
dialog, the request "build_lh_dbo+out_lh_dbo" for one plan, the sample shop's same choice on invented names, no axe-core
violation (when axe is installed), nothing sideways and 44 px tick rows."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")
import ap1_support as s
import ap2b_support as b
from cryptography.hazmat.primitives.asymmetric import rsa

from fabric_backend import guided_app
from fabric_backend import guided_lakehouses as L
from fabric_backend import shortcut_plan as SP
from fabric_backend import workload_api as W

TESTS = Path(__file__).parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
GRANTED = {SP.SCOPE, "Item.ReadWrite.All"}


def _browser_ready() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       capture_output=True, cwd=TESTS.parent, timeout=60)
    return r.returncode == 0


def _fakes(mp, made: list) -> None:
    """The lakehouse reads, the dry run and Create, on b.SCHEMAS; Create adds krusgraph_product to build_ws."""
    def read_lakehouse(ref, headers, names, schemas=True):
        return {"workspace_id": "w-build", "item_id": "id-" + ref["source"], "name": ref["source"], "type": "Lakehouse",
                "schemas_enabled": True, "schemas": [{"schema": n, "tables": t} for n, t in b.SCHEMAS.get(("build_ws", ref["source"]), [])
                                                     if not W.system_schema(n)]}

    def plan(req):
        sources = [{**read_lakehouse(x, {}, {}), "workspace_name": "build_ws", "chosen": x["schemas"]} for x in req["sources"]]
        return SP.plan(sources, None, req.get("item_name"), set(GRANTED))

    def create(req, before_write=None):                 # SEC3: the real one takes /app's billing gate
        dry = plan(req)
        if req.get("confirm") != dry["confirm"]:
            return {"error": "confirm", "kind": "not_allowed", "dry": dry}
        if before_write is not None:
            before_write()
        names = [e["name"] for e in dry["shortcuts"] if e["state"] == "create"]
        made.append(names)
        mp.setitem(b.SOURCES, "build_ws", ["build_lh", "out_lh", "krusgraph_product"])
        mp.setitem(b.SCHEMAS, ("build_ws", "krusgraph_product"), [(n, 17) for n in names])
        out = {"product": {"name": "krusgraph_product", "made": True, "workspace_id": "w-build", "item_id": "id-p"},
               "created": [{"name": n} for n in names], "deletes": 0, "plan": {"possible": True, "schema": "+".join(names), "tables": 34}}
        out["lines"] = W.shortcut_lines(out)
        return out
    mp.setattr(W, "_read_lakehouse", read_lakehouse)
    mp.setattr(W, "run_shortcuts_plan", plan)
    mp.setattr(W, "run_shortcuts_create", create)


@pytest.fixture(scope="module")
def served():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("MLAPP1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    import uvicorn
    mp = pytest.MonkeyPatch()
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, _auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    b.install(mp)
    made: list = []
    _fakes(mp, made)
    token = s.tok(priv)

    def redeem(url, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, url, data)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: redeem(None, data))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    try:
        yield {"origin": f"http://localhost:{port}", "made": made, "mp": mp}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()


RUNS = [(390, 844, "dark"), (1280, 900, "light")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[2]}" for r in RUNS])
def run(request, served):
    w, h, scheme = request.param
    served["mp"].setitem(b.SOURCES, "build_ws", ["build_lh", "out_lh"])      # each run starts before any Create
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    shots = os.environ.get("MLAPP1_SHOTS", "")
    prefix = str(Path(shots) / f"MLAPP1-{w}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "mlapp1_app_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=300, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_the_source_step_ticks_two_or_more_lakehouses(run):
    assert run["errors"] == []
    assert run["sourceLegend"] == L.WORDS["lakehouses_legend"] and run["sourceLine"] == L.WORDS["lakehouses_line"]
    assert run["sourceTicks"] == ["build_lh lakehouse", "out_lh lakehouse"]
    assert run["sourceGoBefore"] == ["Tick two or more lakehouses", True]
    assert run["sourceGoOne"] == ["Tick two or more lakehouses", True]
    assert run["sourceGoTwo"] == ["Dry run the shortcuts for 2 lakehouses", False]


def test_the_dry_run_says_which_shortcuts_where_and_the_permission(run):
    text = run["dryText"]
    assert "Dry run of the schema shortcuts into krusgraph_product. Nothing is created yet." in text
    assert "krusgraph_product is a new lakehouse with schemas, made on Create." in text
    assert L.WORDS["needs"] in text and L.WORDS["links"] in text and "Consent needed" not in text
    assert [x.replace("\n", " ") for x in run["dryShortcuts"]] == ["build_lh_dbo → build_lh / dbo (17 tables) New",
                                                                  "out_lh_dbo → out_lh / dbo (17 tables) New"]
    assert run["dryButtons"][0] == "Create these 2 shortcuts…" and "Back to the sources" in run["dryButtons"]
    # every schema of the two lakehouses can be ticked; a layer-named one only when it is a lakehouse's only source
    assert run["pickTicks"] == ["build_lh / dbo 17 tables [x]", "build_lh / gold 7 tables", "build_lh / silver 17 tables",
                                "out_lh / dbo 17 tables [x]"]


def test_create_asks_first_then_goes_on_to_the_products_schemas(run, served):
    assert "Create 2 schema shortcuts in krusgraph_product?" in run["dialog"]
    assert "First the lakehouse krusgraph_product, with schemas." in run["dialog"] and "deleted" in run["dialog"]
    assert ["build_lh_dbo", "out_lh_dbo"] in served["made"]
    assert "Made 2 schema shortcuts in krusgraph_product: build_lh_dbo, out_lh_dbo." in run["madeText"]
    assert "Next: tick the schemas of krusgraph_product to read as one plan." in run["madeText"]
    sent = [x for x in run["sent"] if x.get("action") == "shortcuts_create"]
    assert len(sent) == 1 and sent[0]["confirm"].startswith("sc-") and sent[0]["lakehouses"] == ["build_lh", "out_lh"]


def test_the_schema_step_ticks_two_to_four_and_reads_one_plan(run):
    assert run["schemaLegend"] == L.WORDS["schemas_legend"] and run["schemaLine"] == L.WORDS["schemas_line"]
    assert run["schemaTicks"] == ["build_lh_dbo 17 tables", "out_lh_dbo 17 tables"]
    assert "build_lh_dbo+out_lh_dbo 34 tables, one plan over 2 schemas" in run["schemaChips"]
    assert run["schemaGo"] == ["Check one plan over 2 schemas", False]
    checks = [x for x in run["sent"] if x.get("step") == "check" and not x.get("sample")]
    assert checks[-1] == {"workspace": "build_ws", "source": "krusgraph_product", "schema": "build_lh_dbo+out_lh_dbo", "step": "check"}


def test_the_sample_shows_the_same_choice_on_invented_names(run):
    assert run["sampleMode"] == "sample" and L.WORDS["sample"] in run["sampleSay"]
    assert run["sampleTicks"] == ["shop_orders_lh lakehouse", "shop_crm_lh lakehouse", "shop_files_lh lakehouse, no schemas"]
    assert "shop_files_lh: " + SP.LINES["source_flat"] in run["sampleDry"]
    assert "into shop_product_lh" in run["sampleDry"]
    assert not any(x.startswith("Create") for x in run["sampleButtons"])
    assert run["sampleSchemaTicks"] == ["shop_orders_lh_sales 9 tables", "shop_orders_lh_stock 4 tables", "shop_crm_lh_crm 6 tables"]
    assert run["sampleSchemaGo"] == "Check one plan over 2 schemas"


def test_it_fits_and_passes_axe(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0 and run["tickMin"] >= 44
