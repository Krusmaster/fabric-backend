"""2026-12-22, round SCAN2: keys and links a team's own repository declares (fabric_backend/repo_hints.py, docs/REPO-HINTS.md).

- the round trip: what dbt_schema(project=true) writes (dbt.project) reads back to the plan's single-column keys and
  links, and the restricted YAML reader gives what pyyaml gives on every generated YAML file;
- a synthetic repo over the shop with five planted faults (shop_faults.py), with one link the names do not find and
  two declarations the rows contradict: "repo declaration" in the plan with file and line, then "code says" next to
  "data says" with the counts from validate_plan;
- the files that are never opened are refused by name, and never parsed;
- the order of the rules: a declared key (K0), the caller's keys and confirmed links and a CSN file rank above the repo;
  the repo ranks above the SAP pack and the name rules;
- a plan without hints is the plan it was before; the switch off leaves the listings as they were.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

from fabric_backend import dbt, evidence, repo_hints as rh, seed, shop_faults
from fabric_backend.infer import PlanInputError, plan
from fabric_backend.schema import Schema, Table

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"


def make(sch, k, c, **kw):
    return plan(sch, k, c, **kw)


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v


# ------------------------------------------------------------------ (a) the round trip ------------------------------

def test_the_restricted_reader_reads_every_generated_yaml_file_as_pyyaml_does():
    n = 0
    for g in sorted(GOLDEN.glob("dbt_project_*.json")):
        for path, text in json.loads(g.read_text(encoding="utf-8")).items():
            if path.endswith((".yml", ".yaml")):
                assert _plain(rh.load_yaml(text)) == yaml.safe_load(text), (g.name, path)
                n += 1
    assert n >= 10


def test_the_reader_follows_the_usual_dbt_shapes_and_refuses_the_rest():
    text = ("version: 2\nmodels:\n- name: a\n  description: >\n    long text\n    here: yes\n  columns:\n    - name: \"x y\"\n"
            "      tests: [unique, not_null]\n    - name: z\n      data_tests:\n        - accepted_values:\n"
            "            values: ['a',\n                     'b', \"c\"]\n        - relationships: {to: \"ref('b')\", field: id}\n"
            "  meta: {owner: 'me', n: 3, f: 1.5, t: true, nn: null}\nsources:\n  - name: s # comment\n    tables:\n"
            "    - name: t\n      description: a plain text\n        that goes on\n")
    want = yaml.safe_load(text)
    want["models"][0]["description"] = ""                         # a block text is skipped, never read
    assert _plain(rh.load_yaml(text)) == want
    for bad, why in (("a: &x 1\nb: *x\n", "anchors"), ("a: 1\n---\nb: 2\n", "several documents"),
                     ("a: !!python/object:os.system x\n", "tags"), ("a:\n\t- x\n", "tab")):
        with pytest.raises(rh.YamlRefused) as e:
            rh.load_yaml(bad)
        assert why in e.value.why


def _shop_project():
    s = seed.schema("shop")
    p = plan(s)
    return s, p, dbt.project(p, "shop", "shop", "shop_lh")["files"]


def test_dbt_schema_project_output_reads_back_to_the_plans_keys_and_links():
    s, p, files = _shop_project()
    reading = rh.read(files)
    assert reading.kinds.get("dbt") and reading.kinds.get("dbt_project")
    assert reading.projects[0]["name"] == "krusgraph_shop"
    res = rh.resolve(s, rh.hints(reading))
    assert not res["unmatched"]
    keys = {(k["table"], tuple(k["columns"])) for k in res["keys"]}
    assert keys == {(t, tuple(c)) for t, (c, _r) in p.keys.items() if len(c) == 1}
    links = {(x["source"], tuple(x["source_cols"]), x["target"], tuple(x["target_cols"])) for x in res["links"]}
    assert links == {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols)) for r in p.relationships if len(r.source_cols) == 1}
    # the staging model stg_shop__customers is matched by its name without kind words
    on = {k["declared_on"] for k in res["keys"]}
    assert "model stg_shop__customers" in on
    # and the plan made with them is the same plan, every key and link now with the repo's rule, file and line
    p2 = rh.plan_with(s, rh.hints(reading), make)
    assert {t: [c.lower() for c in k] for t, (k, _r) in p2.keys.items()} == {t: [c.lower() for c in k] for t, (k, _r) in p.keys.items()}
    assert {r.key for r in p2.relationships} == {r.key for r in p.relationships}
    assert all(p2.keys[t][1] == rh.RULE for t, (c, _r) in p.keys.items() if len(c) == 1)
    r = next(x for x in p2.relationships if x.source == "orders" and x.target == "customers")
    assert r.rule == rh.RULE and "models/sources/shop.yml:" in r.note
    assert "repo declaration" in p2.summary()


def test_a_plan_without_hints_is_the_plan_it_was():
    s = seed.schema("shop")
    before = plan(s)
    for h in (None, {}):
        after = rh.plan_with(s, h, make)
        assert after.keys == before.keys and [vars(r) for r in after.relationships] == [vars(r) for r in before.relationships]
        assert after.summary() == before.summary() and not hasattr(after, "repo_hints")


# ------------------------------------------------------------------ (b) the planted disagreement ---------------------

REPO = {
    "dbt_project.yml": "name: shop_faults\nversion: '1.0'\nconfig-version: 2\nrequire-dbt-version: [\">=1.10.0\", \"<2.0.0\"]\n",
    "models/sources/shop.yml": (
        "version: 2\n"
        "sources:\n"
        "  - name: shop\n"
        "    schema: shop_faults\n"
        "    tables:\n"
        "      - name: customers\n"
        "        columns:\n"
        "          - name: customer_id\n"
        "            data_tests:\n"
        "              - unique\n"                                  # line 10: F1 says otherwise
        "              - not_null\n"
        "      - name: orders\n"
        "        columns:\n"
        "          - name: ship_to_id\n"
        "            data_tests:\n"
        "              - relationships:\n"                          # line 16: a link the names do not find
        "                  arguments:\n"
        "                    to: source('shop', 'addresses')\n"
        "                    field: address_id\n"
        "          - name: order_amount\n"
        "            data_tests:\n"
        "              - accepted_values:\n"
        "                  arguments:\n"
        "                    values: [1, 2, 3]\n"
        "                  config:\n"
        "                    where: \"currency = 'SEK'\"\n"
        "      - name: addresses\n"
        "        identifier: addresses\n"
        "        columns:\n"
        "          - name: address_id\n"
        "            data_tests: [unique, not_null]\n"),
    "models/staging/_stg_models.yml": (
        "version: 2\n"
        "models:\n"
        "  - name: stg_shop__newsletter_signups\n"
        "    columns:\n"
        "      - name: customer_id\n"
        "        tests:\n"
        "          - relationships:\n"                              # line 7: F4 says otherwise
        "              to: ref('stg_shop__customers')\n"
        "              field: customer_id\n"
        "      - name: signup_id\n"
        "        tests:\n"
        "          - unique:\n"
        "              config:\n"
        "                where: \"signed_up_on > '2026-01-01'\"\n"
        "          - not_null\n"
        "          - relationships:\n"
        "              to: \"{{ var('signup_target') }}\"\n"
        "              field: id\n"
        "  - name: stg_shop__customers\n"
        "    columns:\n"
        "      - name: customer_id\n"
        "        tests: [unique, not_null, dbt_expectations.expect_column_to_exist]\n"
        "exposures:\n"
        "  - name: weekly_newsletter\n"
        "    type: dashboard\n"
        "    depends_on: [ref('stg_shop__newsletter_signups')]\n"
        "semantic_models:\n"
        "  - name: orders\n"),
    "Shop.SemanticModel/definition/tables/order_items.tmdl": (
        "table 'Order Items'\n"
        "\tcolumn order_id\n\t\tdataType: int64\n\t\tsourceColumn: order_id\n"
        "\tcolumn product\n\t\tdataType: int64\n\t\tsourceColumn: product_id\n"
        "\tpartition order_items = entity\n\t\tmode: directLake\n\t\tsource\n\t\t\tentityName: order_items\n"),
    "Shop.SemanticModel/definition/tables/products.tmdl": (
        "table products\n"
        "\tcolumn product_id\n\t\tdataType: int64\n\t\tisKey\n\t\tsourceColumn: product_id\n"
        "\tpartition products = entity\n\t\tmode: directLake\n\t\tsource\n\t\t\tentityName: products\n"),
    "Shop.SemanticModel/definition/relationships.tmdl": (
        "relationship 0b6c1f2e-0000-4000-8000-000000000001\n"
        "\tfromColumn: 'Order Items'.product\n"
        "\ttoColumn: products.product_id\n"),
    "profiles.yml": "shop_faults:\n  outputs:\n    dev:\n      password: not-a-real-one\n",
    ".env": "TOKEN=not-a-real-one\n",
    "seeds/customers.csv": "customer_id,name\n1,Alpha AB\n",
    "target/manifest.json": "{}",
    "models/staging/stg_shop__orders.sql": "select * from {{ source('shop', 'orders') }}",
}


def _faults():
    s = shop_faults.schema()
    data = shop_faults.tables()
    execute, close = shop_faults._sqlite(data, shop_faults.SCHEMA)
    return s, execute, close


def test_the_planted_disagreement_is_shown_code_says_next_to_data_says():
    s, execute, close = _faults()
    try:
        reading = rh.read(REPO)
        h = rh.hints(reading)
        p = rh.plan_with(s, h, make)
        full = evidence.validate(p, execute, max_items=200)
    finally:
        close()
    # the link no name rule finds is in the plan, with the repo's rule, file and line
    ship = next(r for r in p.relationships if r.source == "orders" and r.source_cols == ["ship_to_id"])
    assert ship.target == "addresses" and ship.rule == rh.RULE and "models/sources/shop.yml:16" in ship.note
    assert not any(r.source == "orders" and r.source_cols == ["ship_to_id"] for r in plan(s).relationships)
    assert p.keys["customers"] == (["customer_id"], rh.RULE)
    tmdl = next(r for r in p.relationships if r.source == "order_items" and r.source_cols == ["product_id"])
    assert tmdl.rule == rh.RULE and "TMDL relationship Shop.SemanticModel/definition/relationships.tmdl:1" in tmdl.note
    assert p.keys["products"][1] == rh.RULE
    out = rh.compare(p, full)
    assert out["counts"]["did_not_hold"] == 2 and out["counts"]["held"] >= 3
    diff = {d["item"]: d for d in out["differences"]}
    key = diff["key:customers"]
    assert key["status"] == "did not hold" and key["counts"] == {"rows": 11, "distinct": 10, "nulls": 0}
    assert key["declared_in"][0] == {"kind": "dbt test unique", "file": "models/sources/shop.yml", "line": 10}
    assert "unique and never empty" in key["code_says"] and "not unique" in key["data_says"]
    link = diff["link:newsletter_signups.customer_id -> customers"]
    assert link["counts"] == {"rows_with_value": 8, "orphans": 8}
    assert link["declared_on"] == "model stg_shop__newsletter_signups -> model stg_shop__customers"
    assert link["counted_on"] == "shop_faults.newsletter_signups -> shop_faults.customers"
    assert any("declared on model stg_shop__newsletter_signups" in w and "counted on shop_faults.newsletter_signups" in w
               for w in link["why_they_can_differ"])
    assert rh.NULL_NOTE in link["why_they_can_differ"]
    held = {e["item"] for e in out["items"] if e["status"] == "held"}
    assert "link:orders.ship_to_id -> addresses" in held
    # no score anywhere: only held, did not hold, not counted
    assert "score" not in json.dumps(out) and "confidence" not in json.dumps(out)


def test_what_is_not_read_is_listed_with_file_and_line_and_never_guessed():
    reading = rh.read(REPO)
    nr = {(x["file"], x["line"]): x for x in reading.not_read}
    assert nr[("models/staging/_stg_models.yml", 16)]["why"].startswith("not exactly ref(")
    assert ("models/staging/_stg_models.yml", 27) in nr                          # semantic_models: not read in this round
    assert any("dbt_expectations" in x["what"] for x in reading.not_read)
    left = {x["line"]: x["why"] for x in rh.declarations(reading)["left_out"]}
    assert "conditional" in left[12]                                              # unique with where: never a plain key
    assert "signup_id" not in json.dumps(rh.hints(reading)["keys"])
    av = rh.declarations(reading)["accepted_values"]
    assert av == [{"declared_on": "source shop.orders", "column": "order_amount", "values": 3,
                   "file": "models/sources/shop.yml", "line": 22, "counted": False}]
    assert reading.exposures[0]["depends_on"] == ["model stg_shop__newsletter_signups"]
    assert reading.projects[0]["require_dbt_version"] == [">=1.10.0", "<2.0.0"]


def test_names_that_match_no_table_are_reported():
    s = shop_faults.schema()
    h = {"format": rh.FORMAT, "keys": [{"relation": {"kind": "model", "name": "dim_vendor"}, "columns": ["vendor_id"],
                                        "declared": [{"kind": "dbt test unique", "file": "m.yml", "line": 3}]},
                                       {"relation": {"kind": "model", "name": "stg_customers"}, "columns": ["cust_no"],
                                        "declared": [{"kind": "dbt test unique", "file": "m.yml", "line": 9}]}],
         "links": []}
    res = rh.resolve(s, rh.parse_hints(h))
    assert [u["line"] for u in res["unmatched"]] == [3, 9]
    assert "no table of schema shop_faults answers to model dim_vendor" in res["unmatched"][0]["why"]
    assert "customers has no column cust_no" in res["unmatched"][1]["why"]


# ------------------------------------------------------------------ (c) the files never opened --------------------

@pytest.mark.parametrize("path", ["profiles.yml", "profiles.example.yml", "config/profiles.yaml", ".env", ".env.local",
                                  "seeds/customers.csv", "seeds/schema.yml", "target/manifest.json", "target/run/x.yml",
                                  "logs/dbt.log", ".git/config", "dbt_packages/dbt_utils/schema.yml", "keys/service.pem",
                                  "../outside/schema.yml"])
def test_the_files_never_opened_are_refused_by_name(path):
    assert rh.refused(path)


def test_refused_files_are_never_parsed(monkeypatch):
    seen = []
    real = rh.load_yaml
    monkeypatch.setattr(rh, "load_yaml", lambda text: seen.append(text) or real(text))
    files = {"profiles.yml": "a: 1\n", "seeds/x.yml": "b: 2\n", "target/x.yml": "c: 3\n", ".git/x.yml": "d: 4\n",
             "models/m.yml": "version: 2\n"}
    reading = rh.read(files)
    assert seen == ["version: 2\n"]
    assert {r["file"] for r in reading.refused} == {"profiles.yml", "seeds/x.yml", "target/x.yml", ".git/x.yml"}
    out = rh.analyze(reading)
    assert "a: 1" not in json.dumps(out) and "not-a-real-one" not in json.dumps(rh.analyze(rh.read(REPO)))


def test_a_local_folder_is_walked_without_opening_the_refused_files(tmp_path):
    for path, text in REPO.items():
        f = tmp_path / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    (tmp_path / "models" / "huge.yml").write_text("a: " + "x" * (rh.MAX_FILE_BYTES + 10), encoding="utf-8")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    opened = []
    import builtins
    real_open = builtins.open

    def spy(file, *a, **k):
        opened.append(str(file))
        return real_open(file, *a, **k)
    builtins.open = spy
    try:
        reading = rh.read_dir(str(tmp_path))
    finally:
        builtins.open = real_open
    names = {Path(x).relative_to(tmp_path).as_posix() for x in opened}
    assert names == {"dbt_project.yml", "models/sources/shop.yml", "models/staging/_stg_models.yml",
                     "Shop.SemanticModel/definition/tables/order_items.tmdl", "Shop.SemanticModel/definition/tables/products.tmdl",
                     "Shop.SemanticModel/definition/relationships.tmdl"}
    refused = {r["file"] for r in reading.refused}
    assert {"profiles.yml", ".env", "seeds/", "target/"} <= refused
    assert any(x["file"] == "models/huge.yml" for x in reading.skipped)
    assert rh.hints(reading)["links"] == rh.hints(rh.read(REPO))["links"]


def test_bad_hints_are_refused_with_why():
    for bad in ("{", {"keys": []}, {"format": rh.FORMAT, "keys": [{"relation": {"kind": "x"}, "columns": ["a"]}]},
                {"format": rh.FORMAT, "keys": [], "links": [{"source": {"kind": "model", "name": "a"}, "source_cols": [],
                                                             "target": {"kind": "model", "name": "b"}, "target_cols": ["id"]}]}):
        with pytest.raises(PlanInputError):
            rh.parse_hints(bad)


# ------------------------------------------------------------------ the order of the rules --------------------------

def _hint(table, cols, links=()):
    return {"format": rh.FORMAT,
            "keys": [{"relation": {"kind": "model", "name": table}, "columns": cols,
                      "declared": [{"kind": "dbt test unique", "file": "m.yml", "line": 1}]}] if table else [],
            "links": [{"source": {"kind": "model", "name": a}, "source_cols": [b], "target": {"kind": "model", "name": c},
                       "target_cols": [d], "declared": [{"kind": "dbt test relationships", "file": "m.yml", "line": 2}]}
                      for a, b, c, d in links]}


def test_the_caller_and_a_declared_key_rank_above_the_repo_and_the_repo_above_the_name_rules():
    s = seed.schema("shop")
    h = _hint("customers", ["name"], [("orders", "ship_to_id", "addresses", "address_id"),
                                      ("orders", "customer_id", "customers", "customer_id")])
    p = rh.plan_with(s, h, make)                                     # the repo's key replaces K2's
    assert p.keys["customers"] == (["name"], rh.RULE) and p.repo_hints["keys"][0]["replaces"] == "K2 customer_id"
    na = {(x["kind"], x.get("source", x.get("table"))): x["why"] for x in p.repo_hints["not_applied"]}
    assert "not customers's whole key" in na[("link", "orders")]     # customer_id no longer customers' key
    p = rh.plan_with(s, h, make, keys={"customers": ["customer_id"]})          # the caller's key wins
    assert p.keys["customers"] == (["customer_id"], "K1")
    assert any("K1" in x["why"] for x in p.repo_hints["not_applied"])
    conf = [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]
    p = rh.plan_with(s, _hint(None, [], [("orders", "ship_to_id", "addresses", "address_id")]), make, confirmed=conf)
    assert next(r for r in p.relationships if r.source_cols == ["ship_to_id"]).rule == "confirmed"
    assert p.repo_hints["agrees"] and "says the same" in p.repo_hints["agrees"][0]["why"]
    k0 = Schema(schema="shop")                                       # a key the database declares (K0) wins
    for t in seed.schema("shop"):
        k0.tables[t.name] = Table(t.name, list(t.columns), keys=(["name"] if t.name == "customers" else []), schema="shop")
    p = rh.plan_with(k0, _hint("customers", ["customer_id"]), make)
    assert p.keys["customers"] == (["name"], "K0") and "K0" in p.repo_hints["not_applied"][0]["why"]


def test_a_csn_file_ranks_above_the_repo_and_the_repo_above_the_sap_pack():
    from fabric_backend import csn, sap_sample
    s = sap_sample.schema(next(iter(sap_sample.SCHEMAS)))
    base = plan(s)
    pack_keyed = [t for t, (_c, r) in base.keys.items() if r == "SAP pack"]
    assert pack_keyed
    t = pack_keyed[0]
    other = next(c.name for c in s[t].columns if c.name not in base.keys[t][0])
    p = rh.plan_with(s, _hint(t, [other]), make)
    assert p.keys[t] == ([other], rh.RULE)                           # above the pack
    model = csn.read_named([("x.csn", {"definitions": {t: {"kind": "entity", "elements": {
        c: ({"type": "cds.String", "key": True} if c in base.keys[t][0] else {"type": "cds.String"}) for c in s[t].column_names}}}})])

    def with_csn(sch, k, c, **kw):
        return csn.plan(sch, model, keys=k, confirmed=c, **kw)[0]
    p = rh.plan_with(s, _hint(t, [other]), with_csn)
    assert p.keys[t][1] == csn.RULE                                  # below the CSN
    assert any("CSN metadata" in x["why"] for x in p.repo_hints["not_applied"])


def test_two_declared_keys_for_one_table_are_left_to_a_person():
    s = seed.schema("shop")
    h = _hint("customers", ["name"])
    h["keys"].append({"relation": {"kind": "model", "name": "dim_customer"}, "columns": ["country"],
                      "declared": [{"kind": "dbt test unique", "file": "n.yml", "line": 4}]})
    p = rh.plan_with(s, h, make)
    assert p.keys["customers"][1] == "K2"
    assert sum("which is the key is for a person" in x["why"] for x in p.repo_hints["not_applied"]) == 2


# ------------------------------------------------------------------ the tools ----------------------------------------

def test_switch_off_the_listings_are_the_golden_files(monkeypatch):
    """The same comparison as tests/test_golden.py, with KRUSGRAPH_REPO_HINTS explicitly off."""
    import inspect
    from fabric_backend import mcp_server, server
    monkeypatch.delenv(rh.ENV, raising=False)
    monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", "1")
    hosted = json.loads((GOLDEN / "hosted_listing.json").read_text(encoding="utf-8"))
    listed = {t.name: json.loads(t.model_dump_json(exclude_none=True)) for t in asyncio.run(server.mcp.list_tools())}
    assert "analyze_repo" not in listed and set(listed) == {e["name"] for e in hosted["tools"]}
    for entry in hosted["tools"]:
        got = listed[entry["name"]]
        got["description"] = inspect.cleandoc(got.get("description") or "")
        assert got == entry, entry["name"]
    local = json.loads((GOLDEN / "local_listing.json").read_text(encoding="utf-8"))
    now = {t.name: json.loads(t.model_dump_json(exclude_none=True)) for t in asyncio.run(mcp_server.mcp.list_tools())}
    for name, entry in local.items():
        got = now[name]
        got["description"] = inspect.cleandoc(got.get("description") or "")
        assert got == entry, name
    assert "analyze_repo" not in now


def test_switch_on_the_parameter_is_listed(monkeypatch):
    from fabric_backend import server
    monkeypatch.setenv(rh.ENV, "1")
    monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", "1")
    listed = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    for tool in ("plan_backend", "validate_plan"):
        assert "repo_hints" in listed[tool].input_schema["properties"]


def test_the_tool_name_passes_the_docs_lint_verbs():
    sys.path.insert(0, str(ROOT / "tools"))
    import docs_lint
    assert docs_lint._tool_like("analyze_repo")


@pytest.fixture
def hosted_faults(monkeypatch):
    from fabric_backend import server
    opened = []

    def connected(workspace, source, schema, ctx, **kw):
        s, execute, close = _faults()
        opened.append(close)
        return s, execute

    def plan_read(workspace, source, schema, keys, confirmed, ctx, **kw):
        s, execute, close = _faults()
        try:
            return server._hosted_plan(s, keys, confirmed, execute), {"type": "Lakehouse", "id": "lh"}, {}
        finally:
            close()
    monkeypatch.setattr(server, "_connected", connected)
    monkeypatch.setattr(server, "_plan_read", plan_read)
    yield server
    for c in opened:
        c()


def test_hosted_analyze_repo_plan_backend_and_validate_plan(hosted_faults, monkeypatch):
    server = hosted_faults
    monkeypatch.setenv(rh.ENV, "1")
    out = json.loads(server.analyze_repo(files=REPO, workspace="ws", source="lh", schema="shop_faults"))
    assert out["matched"]["schema"] == "shop_faults" and out["hints"]["format"] == rh.FORMAT
    assert {r["file"] for r in out["refused"]} == {"profiles.yml", ".env", "seeds/customers.csv", "target/manifest.json"}
    text = json.dumps(out)
    assert "not-a-real-one" not in text and "Alpha AB" not in text and "SEK" not in text
    hints = out["hints"]
    plain = json.loads(server.plan_backend("ws", "lh", schema="shop_faults", detail="full"))
    planned = json.loads(server.plan_backend("ws", "lh", schema="shop_faults", detail="full", repo_hints=hints))
    assert "repo" not in plain and planned["repo"]["rule"] == rh.RULE
    assert any(k["table"] == "customers" and k["declared_in"][0]["line"] == 10 for k in planned["repo"]["keys"])
    checked = json.loads(server.validate_plan("ws", "lh", schema="shop_faults", repo_hints=hints))
    assert checked["repo"]["counts"]["did_not_hold"] == 2
    monkeypatch.delenv(rh.ENV)                                       # off: the parameter is ignored, the answer as before
    assert json.loads(server.plan_backend("ws", "lh", schema="shop_faults", detail="full", repo_hints=hints)) == plain


def test_hosted_analyze_repo_needs_files(hosted_faults):
    out = json.loads(hosted_faults.analyze_repo())
    assert out["kind"] == "bad_input"


@pytest.fixture
def local(monkeypatch):
    import golden_support as gs
    import requests
    fake = gs.FakeFabric()
    for verb in ("get", "post", "patch"):
        monkeypatch.setattr(requests, verb, getattr(fake, verb))
    monkeypatch.setitem(sys.modules, "pyodbc", gs.fake_pyodbc())
    monkeypatch.setenv("FABRIC_ODBC", f"Driver={{ODBC Driver 18 for SQL Server}};Server={gs.SQL_HOST};Database=demo_lh;Authentication=ActiveDirectoryInteractive")
    for var in ("FABRIC_SOURCE_KIND", "FABRIC_SCHEMAS_ENABLED", "KRUSGRAPH_CSN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("KRUSGRAPH_DECISIONS", "off")
    return fake


def test_local_analyze_repo_with_repo_path_and_the_plan(local, monkeypatch, tmp_path):
    from fabric_backend import mcp_server
    _s, _p, files = _shop_project()
    for path, text in files.items():
        f = tmp_path / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    (tmp_path / "profiles.yml").write_text("x: 1\n", encoding="utf-8")
    monkeypatch.setenv(rh.ENV, "1")
    out = json.loads(mcp_server.analyze_repo(repo_path=str(tmp_path), schema="shop"))
    assert not out["unmatched"] and any(r["file"] == "profiles.yml" for r in out["refused"])
    before = json.loads(mcp_server.plan_backend(schema="shop", detail="full"))
    after = json.loads(mcp_server.plan_backend(schema="shop", detail="full", repo_hints=out["hints"]))
    assert "repo" not in before and after["repo"]["keys"] and after["repo"]["links"]
    checked = json.loads(mcp_server.validate_plan(schema="shop", repo_hints=out["hints"]))
    assert checked["repo"]["counts"]["declarations"] == len(after["repo"]["keys"]) + len(after["repo"]["links"])
    bad = json.loads(mcp_server.analyze_repo(files={"a.yml": "x"}, repo_path=str(tmp_path)))
    assert bad["kind"] == "bad_input"
