"""OS1 (1 December 2026): the plan as Apache Ossie YAML and back (fabric_backend/ossie.py).

The format is Apache Ossie's core specification at github.com/apache/ossie commit 7504e18 (version 0.3.0.dev0, a draft);
its JSON schema is kept unmodified in tests/fixtures/ossie/ossie-schema.json (Apache License 2.0, the licence and
NOTICE beside it). On the synthetic shop, the SAP-shaped samples (sap_demo, sap_sd) and the Nordic ERP CSV rehearsal
fixture (tests/erp_csv_rehearsal.py):

- every export validates against that schema, names only declared fields in keys and relationships, and writes the
  composite keys and links a Fabric semantic view cannot hold;
- plan -> Ossie -> plan gives the same keys and relationships, without counts and with them (a key the rows refute is
  listed, not written, and so is every link onto it);
- an Ossie document from another tool becomes declared candidates with the rule "Ossie YAML" that validate_plan counts
  against the rows; a declared link the rows contradict shows its orphans; what is not understood is listed;
- Fabric's own flavour (semantic_view_draft) reads back as candidates too, its keys from the `to` sides;
- the Fabric draft is written by the same writer (its golden file is unchanged: tests/test_bl64_semantic_view.py).

SQLite only, synthetic rows only; nothing talks to Fabric, Azure, GitHub or any service.
"""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
import yaml

import erp_csv_rehearsal as erp
from fabric_backend import connect_files, evidence, ossie, sap_demo, sap_sample, semantic_view
from fabric_backend.infer import plan as infer_plan
from fabric_backend.platforms import local
from test_bl19_receipt_notebook import _execute, _sap_db, _shop_db

FIXTURES = Path(__file__).parent / "fixtures" / "ossie"
SCHEMA = json.loads((FIXTURES / "ossie-schema.json").read_text(encoding="utf-8"))
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)
SAMPLES = ("shop", "sap_demo", "sap_sd", "erp")


def _erp():
    from test_nr1_erp_csv_rehearsal import _bronze
    schema, execute = _bronze()
    return schema, execute


def _source(name: str):
    """(schema, execute) on the synthetic rows."""
    if name == "shop":
        return local.sample_source().schema, _execute(_shop_db())
    if name == "sap_demo":
        return sap_demo.sqlite()[0], _execute(_sap_db())
    if name == "erp":
        return _erp()
    src = sap_sample.source("sap_sd")
    return src.schema, src.execute


@pytest.fixture(scope="module")
def sources():
    return {n: _source(n) for n in SAMPLES}


def _doc(out: dict) -> tuple[str, dict]:
    text = next(iter(out["parts"].values()))
    return text, yaml.safe_load(text)


def _keys(p) -> dict:
    return {t: [c.lower() for c in cols] for t, (cols, _r) in p.keys.items()}


def _links(rels) -> set:
    out = set()
    for r in rels:
        if isinstance(r, dict):
            out.add((r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"], tuple(c.lower() for c in r["target_cols"])))
        else:
            out.add((r.source, tuple(c.lower() for c in r.source_cols), r.target, tuple(c.lower() for c in r.target_cols)))
    return out


# --------------------------------------------------------------------------------------------------------------------
# export


@pytest.mark.parametrize("name", SAMPLES)
def test_the_export_validates_against_the_ossie_schema_and_names_only_declared_fields(sources, name):
    schema, _ = sources[name]
    p = infer_plan(schema)
    text, doc = _doc(ossie.export(p, name=f"{name}_model", show_personal_data=True))
    assert not list(VALIDATOR.iter_errors(doc)), [e.message for e in VALIDATOR.iter_errors(doc)][:3]
    assert doc["version"] == ossie.VERSION == SCHEMA["properties"]["version"]["const"]
    fields = {d["name"]: {f["name"].lower() for f in d["fields"]} for d in doc["datasets"]}
    for d in doc["datasets"]:
        assert set(c.lower() for c in d.get("primary_key", [])) <= fields[d["name"]]
    for r in doc.get("relationships", []):
        assert set(c.lower() for c in r["from_columns"]) <= fields[r["from"]]
        assert set(c.lower() for c in r["to_columns"]) <= fields[r["to"]]
        assert len(r["from_columns"]) == len(r["to_columns"])
        ext = r["nonportable_extensions"][0]
        assert ext["vendor_name"] == "KRUSGRAPH" and ext["data"]["rule"] and ext["data"]["state"] == "not_counted"
    names = [r["name"].lower() for r in doc.get("relationships", [])]
    assert len(names) == len(set(names))
    assert "certified" not in text.lower() and "compliant" not in text.lower()


def test_sap_s_composite_keys_and_links_are_written_where_a_semantic_view_lists_them(sources):
    schema, _ = sources["sap_sd"]
    p = infer_plan(schema)
    out = ossie.export(p, name="sap_sd")
    _, doc = _doc(out)
    ds = {d["name"]: d for d in doc["datasets"]}
    assert ds["VBAK"]["primary_key"] == ["MANDT", "VBELN"]
    rel = [r for r in doc["relationships"] if r["from"] == "VBAP" and r["to"] == "VBAK"]
    assert rel and rel[0]["from_columns"] == ["MANDT", "VBELN"] and rel[0]["to_columns"] == ["MANDT", "VBELN"]
    view = semantic_view.draft(p, {"item_name": "lh", "item_kind": "Lakehouse"}, "v")
    assert view["summary"]["relationships"] == 0 and view["summary"]["needs_key_column"] == out["summary"]["composite_relationships"]


def test_personal_data_columns_are_not_fields_unless_asked_and_their_links_are_listed(sources):
    schema, _ = sources["shop"]
    p = infer_plan(schema)
    hidden, shown = ossie.export(p, name="m"), ossie.export(p, name="m", show_personal_data=True)
    for out in (hidden, shown):
        assert not list(VALIDATOR.iter_errors(_doc(out)[1]))
    cols = {(c["table"], c["column"]) for c in hidden["personal_data"]["columns"]}
    assert cols
    fields = {(d["name"], f["name"]) for d in _doc(hidden)[1]["datasets"] for f in d["fields"]}
    assert not cols & fields
    assert cols <= {(d["name"], f["name"]) for d in _doc(shown)[1]["datasets"] for f in d["fields"]}


def test_the_row_count_metrics_are_dataset_scoped_count_star_with_dax_kept_as_a_non_portable_dialect(sources):
    schema, _ = sources["shop"]
    _, doc = _doc(ossie.export(infer_plan(schema), name="m"))
    metrics = [(d["name"], m) for d in doc["datasets"] for m in d.get("metrics", [])]
    assert metrics and not doc.get("metrics")
    for ds, m in metrics:
        assert m["expression"]["sql"] == "COUNT(*)" and m["datatype"] == "Integer"
        assert m["expression"]["nonportable_dialects"] == [{"dialect": "DAX", "expression": f"COUNTROWS('{ds}')"}]


def test_column_names_that_are_not_plain_identifiers_are_quoted_and_types_map_only_where_plain():
    assert ossie.sql_identifier("kundnr") == "kundnr"
    assert ossie.sql_identifier("order") == '"order"' and ossie.sql_identifier("/BIC/ZX") == '"/BIC/ZX"'
    assert ossie.sql_identifier('a"b') == '"a""b"'
    assert ossie.datatype("bigint") == "Integer" and ossie.datatype("decimal(10,2)") == "Decimal"
    assert ossie.datatype("timestamp") is None and ossie.datatype("geography") is None


# --------------------------------------------------------------------------------------------------------------------
# round trip


@pytest.mark.parametrize("name", SAMPLES)
def test_plan_to_ossie_to_plan_gives_the_same_keys_and_relationships(sources, name):
    schema, _ = sources[name]
    p = infer_plan(schema)
    _, doc = _doc(ossie.export(p, name="m", show_personal_data=True))
    report = ossie.candidates(schema, ossie.read(doc))
    assert _keys(p) == {t: [c.lower() for c in cols] for t, cols in report["keys"].items()}
    assert _links(p.relationships) == _links(report["links"])
    assert not report["unknown"] and not report["not_applied"] and not report["unmatched"] and not report["ambiguous"]
    p2, _ = ossie.plan(schema, ossie.read(doc))
    assert _keys(p2) == _keys(p) and _links(p2.relationships) == _links(p.relationships)
    assert {r for _c, r in p2.keys.values()} == {ossie.RULE} and {r.rule for r in p2.relationships} == {ossie.RULE}
    assert all(r.note.startswith(ossie.PROVENANCE) for r in p2.relationships)


@pytest.mark.parametrize("name", SAMPLES)
def test_the_round_trip_with_counts_keeps_what_the_rows_support_and_lists_the_rest(sources, name):
    schema, execute = sources[name]
    p = infer_plan(schema)
    v = evidence.validate(p, execute, 500)
    out = ossie.export(p, v, name="m", show_personal_data=True)
    _, doc = _doc(out)
    assert not list(VALIDATOR.iter_errors(doc))
    refuted = {x["key"].split(".")[0] for x in out["not_exported"] if "key" in x}
    report = ossie.candidates(schema, ossie.read(doc))
    assert {t: c for t, c in _keys(p).items() if t not in refuted} == {t: [c.lower() for c in cols] for t, cols in report["keys"].items()}
    onto_refuted = {k for k in _links(p.relationships) if k[2] in refuted}
    assert _links(p.relationships) - onto_refuted == _links(report["links"])
    assert len(out["not_unique"]) == len(onto_refuted)
    counted = [r for r in doc.get("relationships", []) if r["nonportable_extensions"][0]["data"]["state"] != "not_counted"]
    assert counted and all(isinstance(r["nonportable_extensions"][0]["data"]["rows_with_value"], int) for r in counted)
    if name == "erp":                                          # the planted duplicate customer: kunder's key is refuted
        assert "kunder" in refuted and any(x["relationship"].startswith("orderhuvud.kundnr") for x in out["not_unique"])


# --------------------------------------------------------------------------------------------------------------------
# import from another tool


THIRD_PARTY = """
version: 0.3.0.dev0
name: shop_from_another_tool
datasets:
  - name: Orders
    source: warehouse.shop.orders
    primary_key: [order_id]
    fields:
      - name: order_id
        expression: {sql: order_id}
      - name: buyer
        expression: {sql: customer_id}
      - name: month
        expression: {sql: "DATE_TRUNC('month', order_date)"}
      - name: ship_to
        expression: {sql: ship_to_id}
    metrics:
      - name: order_count
        expression: {sql: COUNT(order_id)}
  - name: customers
    source: warehouse.shop.customers
    primary_key: [customer_id]
    unique_keys: [[customer_id]]
    fields:
      - name: customer_id
        expression: {sql: customer_id}
    ai_context: {synonyms: [clients]}
  - name: products
    source: warehouse.shop.products
    primary_key: [product_id]
    fields:
      - name: product_id
        expression: {sql: product_id}
      - name: category_id
        expression: {sql: category_id}
  - name: order_lines
    source: warehouse.shop.order_items
    fields:
      - name: product_id
        expression: {sql: product_id}
  - name: warehouses
    source: warehouse.shop.warehouses
relationships:
  - name: orders_to_customers
    from: Orders
    to: customers
    from_columns: [buyer]
    to_columns: [customer_id]
  - name: customers_have_orders
    from: customers
    to: Orders
    from_columns: [customer_id]
    to_columns: [buyer]
    cardinality: OneToMany
  - name: products_to_lines
    from: products
    to: order_lines
    from_columns: [product_id]
    to_columns: [product_id]
  - name: by_month
    from: Orders
    to: customers
    from_columns: [month]
    to_columns: [customer_id]
  - name: wrong_link
    from: Orders
    to: customers
    from_columns: [ship_to]
    to_columns: [customer_id]
    grain: daily
nonportable_extensions:
  - vendor_name: OTHER_TOOL
    data: {anything: 1}
"""


def test_a_document_from_another_tool_becomes_declared_candidates_and_the_rest_is_listed(sources):
    schema, _ = sources["shop"]
    report = ossie.candidates(schema, ossie.read(THIRD_PARTY))
    assert report["matched"]["Orders"] == {"table": "orders", "by": "source"}
    assert report["matched"]["order_lines"]["table"] == "order_items"
    assert any(u["dataset"] == "warehouses" for u in report["unmatched"])
    assert report["keys"]["orders"] == ["order_id"] and report["keys"]["customers"] == ["customer_id"]
    links = _links(report["links"])
    assert ("orders", ("customer_id",), "customers", ("customer_id",)) in links            # through the field buyer
    assert ("orders", ("ship_to_id",), "customers", ("customer_id",)) in links             # declared, wrong: counted below
    assert len([x for x in report["links"] if x["source"] == "orders" and x["source_cols"] == ["customer_id"]]) == 2   # OneToMany, from the many side
    why = {x.get("relationship") or x.get("field"): x["why"] for x in report["not_applied"]}
    assert "computed field" in why["Orders.month"] and "not a field" in why["by_month"]
    assert "declared key" in why["products_to_lines"]
    assert {"where": "relationship wrong_link", "key": "grain"} == {k: v for k, v in report["unknown"][0].items() if k != "why"}
    rna = report["read_not_applied"]
    assert rna["metrics"] == ["dataset Orders"] and rna["ai_context"] == ["dataset customers"]
    assert rna["unique_keys"] == ["dataset customers: customer_id"] and rna["nonportable_extensions"] == ["model (OTHER_TOOL)"]


def test_validate_plan_counts_the_declared_links_and_a_wrong_one_shows_its_orphans(sources):
    schema, execute = sources["shop"]
    p, report = ossie.plan(schema, THIRD_PARTY)
    ours = [r for r in p.relationships if r.rule == ossie.RULE]
    assert _links(ours) == _links(report["links"])
    v = evidence.validate(p, execute, 500)
    by = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r for r in v["relationships"] if not r.get("kind")}
    good, wrong = by[("orders", ("customer_id",), "customers")], by[("orders", ("ship_to_id",), "customers")]
    assert good["orphans"] == 0 and good["verdict"].startswith("holds")
    assert wrong["orphans"] > 0 and not wrong["verdict"].startswith("holds")
    assert wrong["rule"] == ossie.RULE


def test_old_shapes_are_read_with_a_note_and_several_wrapped_models_are_refused(sources):
    schema, _ = sources["shop"]
    wrapped = {"version": "0.1.1", "semantic_model": [{"name": "m", "datasets": [
        {"name": "customers", "source": "shop.customers", "primary_key": ["customer_id"],
         "fields": [{"name": "customer_id", "expression": {"dialects": [{"dialect": "ANSI_SQL", "expression": "customer_id"}]}}],
         "custom_extensions": [{"vendor_name": "X", "data": "{}"}]}]}]}
    rr = ossie.read(wrapped)
    assert any("unwrapped" in n for n in rr["notes"])
    report = ossie.candidates(schema, rr)
    assert report["keys"] == {"customers": ["customer_id"]} and not report["unknown"]
    assert {o["key"] for o in report["old_names"]} == {"dialects", "custom_extensions"}
    with pytest.raises(ValueError, match="one document per model"):
        ossie.read({"version": "0.1.1", "semantic_model": [{"name": "a", "datasets": []}, {"name": "b", "datasets": []}]})
    with pytest.raises(ValueError, match="URL"):
        ossie.read("https://example.com/model.yaml")


@pytest.mark.parametrize("name", ("shop", "sap_demo", "erp"))
def test_fabric_s_flavour_reads_back_with_its_keys_from_the_to_sides(sources, name):
    schema, execute = sources[name]
    p = infer_plan(schema)
    v = evidence.validate(p, execute, 500)
    view = semantic_view.draft(p, {"item_name": "lh", "item_kind": "Lakehouse"}, "v", validation=v, show_personal_data=True)
    rr = ossie.read(next(iter(view["parts"].values())))
    assert any("0.2.0.dev0" in n for n in rr["notes"])
    report = ossie.candidates(schema, rr)
    written = {(x["from"], x["from_column"].lower(), x["to"], x["to_column"].lower()) for x in view["summary"]["relationships_list"]}
    assert {(a, c[0], b, d[0]) for a, c, b, d in _links(report["links"])} == written
    assert set(report["fields_read_as"].values()) == {"columns"} and not report["unknown"]
    for t, cols in report["keys"].items():
        assert report["key_from"][t].startswith("the to side of")


def test_the_command_line_exports_and_imports(tmp_path, capsys):
    out = tmp_path / "shop.ossie.yaml"
    assert ossie.main(["export", "--sample", "shop", "--name", "shop", "--out", str(out)]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["written_to_file"] == str(out) and said["written"] is False
    assert not list(VALIDATOR.iter_errors(yaml.safe_load(out.read_text(encoding="utf-8"))))
    assert ossie.main(["import", "--sample", "shop", str(out)]) == 0
    back = json.loads(capsys.readouterr().out)
    assert {r["rule"] for r in back["relationships"]} == {ossie.RULE} and "validate_plan" in back["next"]


def test_nothing_is_sent(monkeypatch, sources):
    import requests

    def no(*a, **k):
        raise AssertionError("no HTTP call")
    monkeypatch.setattr(requests.Session, "request", no)
    schema, _ = sources["sap_sd"]
    p = infer_plan(schema)
    _, doc = _doc(ossie.export(p, name="m"))
    ossie.plan(schema, ossie.read(doc))


def test_the_erp_fixture_schema_from_files_round_trips_too():
    schema = connect_files.schema_from_files(erp.CONNECT)[0]
    p = infer_plan(schema)
    _, doc = _doc(ossie.export(p, name="erp", show_personal_data=True))
    report = ossie.candidates(schema, ossie.read(doc))
    assert _links(report["links"]) == _links(p.relationships) and ("orderrader", ("ordernr",), "orderhuvud", ("ordernr",)) in _links(report["links"])


def test_joins_ossie_cannot_hold_are_listed_and_a_join_onto_a_unique_set_is_written_with_its_unique_key(sources):
    schema, _ = sources["sap_demo"]
    p = infer_plan(schema)
    out = ossie.export(p, name="m")
    special = [r for r in p.extended if r.kind == "valid_on" or r.where]
    assert special and len([x for x in out["not_exported"] if "relationship" in x]) == len(special)
    from fabric_backend.infer import ExtendedRelationship
    shop = infer_plan(sources["shop"][0])
    shop.extended = [ExtendedRelationship("order_items", ["product_id"], "products", ["name"], "SAP pack", kind="unique")]
    _, doc = _doc(ossie.export(shop, name="m", show_personal_data=True))
    assert not list(VALIDATOR.iter_errors(doc))
    products = next(d for d in doc["datasets"] if d["name"] == "products")
    assert products["unique_keys"] == [["name"]] and products["primary_key"] == ["product_id"]
    rel = next(r for r in doc["relationships"] if r["to_columns"] == ["name"])
    assert rel["nonportable_extensions"][0]["data"]["joins_on"].startswith("a unique column set")
    report = ossie.candidates(sources["shop"][0], ossie.read(doc))
    assert any(x.get("relationship") == rel["name"] and "declared key" in x["why"] for x in report["not_applied"])


# ------------------------------------------------------------------ DOCTRUE1: --schema-file, as docs/OSSIE.md shows it --

@pytest.mark.parametrize("text", [
    "table_schema,table_name,column_name,data_type,ordinal_position\nsales,customers,customer_id,int,1\n"
    "sales,orders,order_id,int,1\nsales,orders,customer_id,int,2\n",
    "TABLE_SCHEMA,TABLE_NAME,COLUMN_NAME,DATA_TYPE,ORDINAL_POSITION\nsales,customers,customer_id,int,1\n"
    "sales,orders,order_id,int,1\nsales,orders,customer_id,int,2\n",
    "schema,table,column,type\nsales,customers,customer_id,int\nsales,orders,order_id,int\nsales,orders,customer_id,int\n"])
def test_the_schema_file_reads_an_information_schema_export_and_the_short_form(tmp_path, capsys, text):
    f = tmp_path / "columns.csv"
    f.write_text(text, encoding="utf-8")
    ossie.main(["export", "--schema-file", str(f)])
    out = capsys.readouterr().out
    assert "source: sales.orders" in out and "customer_id (rule K2)" in out


@pytest.mark.parametrize("text,words", [("a,b\n1,2\n", "needs the columns table and column"),
                                        ("schema,table,column\ncrm,a,id\nerp,b,id\n", "crm, erp")])
def test_a_schema_file_that_cannot_be_read_says_what_to_give(tmp_path, text, words):
    f = tmp_path / "columns.csv"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match=words):
        ossie.main(["export", "--schema-file", str(f)])
