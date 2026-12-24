"""DPO1 (23 December 2026): About this data product: the owner, a purpose, the stated refresh and a contact, with a small
contract of the keys (rule and last check), the date of the count and the tables and columns. Into publish_catalog's
ODCS contract and a handover file when set; into the data agent's instructions only with KRUSGRAPH_DPO1. With no field
set, every answer and file is byte for byte as before. Synthetic shop schema only, no network."""
import json
from pathlib import Path

import pytest

import golden_support as gs
from fabric_backend import catalog_publish as cp, domains, evidence, product_about as PA, seed, workload_api as W
from fabric_backend.infer import plan

DAY = "2026-11-17"
ABOUT = {"purpose": "Customers and their orders, for the finance team's monthly review.", "refresh": "daily",
         "contact": "data@alpha.example", "owner": "Alpha Owner"}


def _validation(p):
    db = gs.shop_database()

    def execute(sql):
        cur = db.execute(gs._sqlite(sql))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    return evidence.validate(p, execute)


@pytest.fixture(scope="module")
def shop():
    p = plan(seed.schema("shop"))
    return p, _validation(p)


def _items():
    return [{"id": "lh", "displayName": "demo_lh", "type": "Lakehouse", "description": "", "tags": []},
            {"id": "nb", "displayName": "silver_shop", "type": "Notebook", "description": "", "tags": []}]


def _prepare(shop, **kw):
    p, v = shop
    return cp.prepare(p, "shop", "ws-1", _items(), source="demo_lh", validation=v, checked_on=DAY, created_ids={"nb"}, **kw)


def _dump(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


# ------------------------------------------------------------------ clean ---------------------------------------------

def test_clean_keeps_text_within_limits_and_is_none_without_a_typed_field():
    assert PA.clean(None) is None
    assert PA.clean({}) is None
    assert PA.clean({"purpose": "  ", "refresh": "", "contact": None}) is None
    assert PA.clean({"owner": "Alpha Owner"}) is None              # the owner alone is the Owner section's, not an About
    assert PA.clean({"purpose": " Two\n lines ", "owner": "A"}) == {"purpose": "Two lines", "owner": "A"}
    with pytest.raises(PA.AboutError):
        PA.clean({"purpose": "x" * 301})
    with pytest.raises(PA.AboutError):
        PA.clean({"contact": 3})
    with pytest.raises(PA.AboutError):
        PA.clean("about")


def test_switch_is_off_by_default():
    assert PA.on({}) is False
    assert PA.on({"KRUSGRAPH_DPO1": "1"}) is True
    assert PA.on({"KRUSGRAPH_DPO1": "no"}) is False


# ------------------------------------------------------------------ golden: empty changes nothing ---------------------

def test_catalog_answer_is_byte_for_byte_the_same_without_an_about(shop):
    before = _dump(_prepare(shop))
    assert _dump(_prepare(shop, about=None)) == before
    assert _dump(_prepare(shop, about=PA.clean({"owner": "x", "purpose": ""}))) == before


def test_odcs_contract_is_byte_for_byte_the_same_without_an_about(shop):
    p, v = shop
    d = domains.data_products(p)
    for x in d["domains"]:
        before = domains.contract(p, x, d["interfaces"], "shop", "demo_lh", v)
        assert domains.contract(p, x, d["interfaces"], "shop", "demo_lh", v, about=None) == before
        assert domains.contract(p, x, d["interfaces"], "shop", "demo_lh", v, about={}) == before


def _catalog_body(**extra):
    return {"workspace": "ws", "source": "demo_lh", "schema": "shop", "review": {"format": "krusgraph-review"},
            "outputs": {"created": []}, **extra}


def test_catalog_request_carries_no_about_key_when_nothing_is_typed():
    before = W.catalog_request(_catalog_body())
    assert "about" not in before
    assert W.catalog_request(_catalog_body(about=None)) == before
    assert W.catalog_request(_catalog_body(about={"purpose": "", "contact": " "})) == before
    got = W.catalog_request(_catalog_body(about={"refresh": "hourly"}))
    assert got["about"] == {"refresh": "hourly"}
    with pytest.raises(W.BadRequest):
        W.catalog_request(_catalog_body(about={"purpose": ["x"]}))


def test_status_offers_the_section_only_with_the_switch():
    src = Path(W.__file__).read_text("utf-8")
    assert '**({"about": True} if PA.on() else {})' in src


# ------------------------------------------------------------------ set: the contract and the handover ---------------

def test_with_an_about_each_contract_carries_purpose_team_support_and_refresh(shop):
    yaml = pytest.importorskip("yaml")
    a = _prepare(shop, about=PA.clean(ABOUT))
    for c in a["products"]:
        assert c["about"]["owner"] == "Alpha Owner"
        doc = yaml.safe_load(c["contract"]["yaml"])
        assert doc["description"]["purpose"] == ABOUT["purpose"]
        assert doc["description"]["usage"].startswith("Krusgraph proposed: Proposed data product")
        assert doc["team"] == {"name": f"{doc['name']} owner", "members": [{"username": "Alpha Owner", "role": "owner"}]}
        assert doc["support"] == [{"channel": "Questions about the data", "description": "data@alpha.example",
                                   "url": "mailto:data@alpha.example", "tool": "email"}]
        assert doc["slaProperties"][0]["property"] == "frequency" and doc["slaProperties"][0]["unit"] == "d"
        assert "# slaProperties:" not in c["contract"]["yaml"]      # the commented freshness block gives way to the stated one
        assert "Alpha Owner" not in c["description"]               # W3: never an owner in a description written to Fabric
    assert [w for w in a["writes"]] == [w for w in _prepare(shop)["writes"]]   # nothing more is written to Fabric
    assert a["confirm"] == _prepare(shop)["confirm"]


def test_the_contract_with_an_about_is_valid_odcs(shop):
    yaml = pytest.importorskip("yaml")
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((Path(__file__).parent / "fixtures" / "odcs" / "odcs-json-schema-v3.1.0-20251208.json").read_text("utf-8"))
    p, v = shop
    d = domains.data_products(p)
    for about in (PA.clean(ABOUT), PA.clean({"refresh": "after month end", "contact": "#finance-data"})):
        for x in d["domains"]:
            doc = yaml.safe_load(domains.contract(p, x, d["interfaces"], "shop", "demo_lh", v, about=about))
            doc["apiVersion"] = "v3.1.0"                           # the vendored schema's version; the shape is what is checked
            errors = list(jsonschema.Draft201909Validator(schema).iter_errors(doc))
            assert not errors, [e.message for e in errors[:3]]


def test_handover_file_holds_the_about_lines_and_each_products_contract(shop):
    a = _prepare(shop, about=PA.clean(ABOUT))
    md = a["handover"]["files"]["handover/data-product.md"]
    assert md.startswith("# About this data product\n")
    assert "- Owner: Alpha Owner" in md and "- Refreshed: daily, as the owner states" in md
    assert "Keys, last counted 17 Nov 2026:" in md
    assert "| shop.customers | customer_id |" in md
    assert "Tables and columns it exposes:" in md
    assert "handover/data-product.md" not in _prepare(shop)["handover"]["files"]
    chat = cp.for_chat(a)
    assert "handover/data-product.md" in chat["handover"]["files"]


def test_contract_says_not_counted_without_a_check(shop):
    p, _v = shop
    k = PA.contract(p, ["customers"], "shop", None, None)
    assert k["checked_on"] is None
    assert all(x["check"] == "not counted" for x in k["keys"])
    assert k["tables"][0]["table"] == "shop.customers" and k["tables"][0]["columns"]


# ------------------------------------------------------------------ the data agent: only with the switch -------------

def test_agent_spec_is_the_same_object_without_an_about():
    spec = {"instructions": "Plan.", "layers": [{"layer": "source", "instructions": "Plan."}]}
    assert PA.with_agent(spec) is spec


def test_agent_spec_gets_the_section_when_the_call_carries_one():
    spec = {"instructions": "Plan.", "layers": [{"layer": "source", "instructions": "Plan."}, "odd"]}
    token = PA.AGENT_ABOUT.set(PA.clean(ABOUT))
    try:
        got = PA.with_agent(spec)
    finally:
        PA.AGENT_ABOUT.reset(token)
    assert got["instructions"].startswith("Plan.\n\n## About this data product\n- Purpose: \"Customers")   # SEC4b: quoted
    assert got["layers"][0]["instructions"] == got["instructions"]
    assert got["layers"][1] == "odd"
    assert spec["instructions"] == "Plan."                            # the draft itself is not changed


def test_workload_sets_the_agent_about_only_with_the_switch():
    src = Path(W.__file__).read_text("utf-8")
    assert 'PA.AGENT_ABOUT.set(req.get("about") if PA.on() else None)' in src


def build_body(**product):
    return {"workspace": "ws", "source": "demo_lh", "schema": "shop", "review": {"format": "krusgraph-review"},
            "outputs": [{"kind": "data_agent", "name": "shop_agent"}], "product": {"name": "Shop sales", **product}}


def test_build_request_reads_product_about_and_adds_nothing_without_it():
    before = W.build_request(build_body())
    assert "about" not in before
    assert W.build_request(build_body(about={"purpose": ""})) == before
    assert W.build_request(build_body(about={"contact": "data@alpha.example"}))["about"] == {"contact": "data@alpha.example"}
    assert "about" not in W.build_request(build_body(about={"contact": "x"}))["product"]   # the product answer stays name and owner
