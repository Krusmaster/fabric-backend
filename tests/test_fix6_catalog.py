"""FIX6 (29 December 2026): the catalog of data products is read the same way with and without PyYAML, and a catalog
that cannot be read is said in the answer.

The server image installs no PyYAML (tests/test_src3_no_yaml.py), and data_product_catalog imported it. Every answer
that rests on the catalog then left its part out without a word, and the match of two systems' customers failed."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import (combine, data_product_catalog as dpc, multi_system_demo as msd, product_suggestions as PS,
                            requirements_draft as rd, seed, server, start_flow)
from fabric_backend.infer import plan

ROOT = Path(__file__).resolve().parent.parent
READS = r"""
import json, sys
if sys.argv[1] == "blocked":
    sys.modules["yaml"] = None                         # `import yaml` raises ImportError, as in the server image
sys.path.insert(0, "tests")
from fixtures import second_company
from fabric_backend import browser_check, combine, demo, requirements_draft as rd, seed, server, start_flow
from fabric_backend.infer import plan
s, ex = second_company.sqlite()
two, shop = server._hosted_plan(s, None, None, ex), plan(seed.schema("shop"), keys=demo.DEMO_KEYS)
sap = plan(browser_check._source("sap", None, "")[0].schema)
print(json.dumps({
    "sample": start_flow.sample_products(),
    "shop": server._data_products(shop), "sap": server._data_products(sap), "two": server._data_products(two),
    "requirements": rd.draft(shop, "unpaid invoices per customer"),
    "matches": {c: combine.count(two, ex, concept=c)["party"] for c in combine.CONCEPTS}}, sort_keys=True, default=str))
"""


def _reads(how: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k != PS.SWITCH}
    run = subprocess.run([sys.executable, "-c", READS, how], cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.splitlines()[-1])


def test_the_answers_are_the_same_without_pyyaml():
    blocked = _reads("blocked")
    assert blocked == _reads("installed")
    assert blocked["sample"]["line"].startswith("Data products: ") and blocked["shop"]["tables"] and blocked["sap"]["tables"]
    assert blocked["requirements"]["requirements"][0]["catalog"]["product"] == "open_item"
    assert len(blocked["matches"]["customer"]) >= 2 and blocked["two"]["tables"]


def test_no_module_of_the_server_falls_back_in_silence_without_pyyaml():
    """The one `import yaml` left raises with what to install (ossie.py, a file a person gives)."""
    found = {str(f.relative_to(ROOT)) for f in (ROOT / "fabric_backend").rglob("*.py")
             if re.search(r"^\s*(?:import|from) yaml\b", f.read_text(encoding="utf-8"), re.M)}
    assert found == {"fabric_backend/ossie.py"}
    assert 'raise ValueError("reading YAML needs PyYAML' in (ROOT / "fabric_backend" / "ossie.py").read_text(encoding="utf-8")


@pytest.fixture(params=["missing", "layout", "empty"])
def broken(request, monkeypatch, tmp_path):
    """The catalog's file away, in another layout, or without its products."""
    f = tmp_path / "catalog.yaml"
    if request.param != "missing":
        f.write_text({"layout": "products: |\n  text\n", "empty": "version: 0.1.0\n"}[request.param], encoding="utf-8")
    monkeypatch.setattr(dpc, "CATALOG", f)
    monkeypatch.setattr(start_flow, "_SAMPLE", {})
    for cached in (combine._dp_products, combine._dp_mapping, PS._base, PS._files):
        cached.cache_clear()
    yield {"missing": "catalog.yaml is missing", "layout": "catalog.yaml is not in the layout this server reads",
           "empty": "catalog.yaml has no products"}[request.param]
    for cached in (combine._dp_products, combine._dp_mapping, PS._base, PS._files):
        cached.cache_clear()


@pytest.mark.parametrize("setting", ["", "1"])
def test_a_catalog_that_cannot_be_read_is_said(broken, setting, monkeypatch, tmp_path):
    monkeypatch.setenv(PS.SWITCH, setting)
    p = plan(seed.schema("shop"))
    said = server._data_products(p)
    assert broken in said["line"] and said["catalog"]["state"] == "not_read" and str(tmp_path) not in json.dumps(said)
    body: dict = {}
    server._with_products(body, server._products_short(said))
    assert body["data_products"] == said                                    # plan_backend's short answer keeps it whole
    found: dict = {}
    assert start_flow.products_line(start_flow.sample_products(), found) == [said["line"]] and "products" not in start_flow._SAMPLE
    a = rd.draft(p, "unpaid invoices per customer")
    assert broken in a["catalog_not_read"] and broken in rd.card(a)["lines"][0]


def test_a_mapping_that_cannot_be_read_is_said_by_the_match_of_two_systems(monkeypatch, tmp_path):
    monkeypatch.setattr(dpc, "MAPPING", tmp_path / "mapping.yaml")
    combine._dp_mapping.cache_clear()
    s, ex = msd.sqlite()
    with pytest.raises(dpc.CatalogUnreadable, match="mapping.yaml is missing"):
        combine.count(plan(s), ex, "sqlite")
    combine._dp_mapping.cache_clear()


def test_the_prescan_card_says_it_did_not_compare(broken):
    from fabric_backend import prescan
    card = prescan._cards(plan(seed.schema("shop")), {"id": "1", "name": "shop", "type": "Lakehouse"}, "shop")[0]
    assert any(broken in r for r in card["reasons"]) and "no catalog product" not in card["reasons"]
