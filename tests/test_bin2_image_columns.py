"""BIN2 (KRUSGRAPH_BIN2=1, off by default): a picture in a binary column becomes a text column `<column>_image` holding a
data URI in the gold notebook, and the semantic model takes it as a string column with dataCategory ImageUrl, while the
binary column stays out (BIN1). With the switch off every answer is as before. Nothing calls Fabric. The Spark SQL runs
for real in tests/test_spark_notebooks.py (CI's notebooks jobs)."""
from __future__ import annotations

import base64
import copy
import json

import pytest

from fabric_backend import demo, gold, image_columns as ic, semantic_model as sm
from fabric_backend.schema import Column


@pytest.fixture
def switch_on(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_BIN2", "1")


@pytest.fixture
def switch_off(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_BIN2", raising=False)


def _photo_plan():
    s = copy.deepcopy(demo.schema("shop"))
    s["products"].columns.append(Column("photo", "varbinary(max)"))
    return demo.plan(s, keys=demo.DEMO_KEYS)


def _gold(p):
    return gold.spec(p, demo.FLOW_INFO, "silver", "gold", dimensions=True)


def _model(p, g):
    return sm.draft_on_gold(p, demo.FLOW_INFO, g, "shop_model", validation=demo.demo_validation())


# ------------------------------------------------------------------ the rule, in Python ----------------------------

@pytest.mark.parametrize("head,fmt", [(b"\xff\xd8\xff\xe0", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF87a", "gif"),
                                      (b"GIF89a", "gif"), (b"BM6\x00", "bmp")])
def test_each_picture_format_is_read_from_the_first_bytes(head, fmt):
    value = head + b"rest of the picture"
    assert ic.image_format(value) == fmt
    uri = ic.data_uri(value)
    assert uri == f"data:image/{fmt};base64," + base64.b64encode(value).decode()
    assert base64.b64decode(uri.split(",", 1)[1]) == value and "\n" not in uri


@pytest.mark.parametrize("value", [None, b"", b"\xff\xd8", b"%PDF-1.7", b"RIFF\x00\x00\x00\x00WAVEfmt ", b"PK\x03\x04", b"<svg"])
def test_anything_else_is_empty_not_an_error(value):
    assert ic.image_format(value) is None and ic.data_uri(value) is None


def test_the_length_limit_is_exact():
    assert ic.LIMIT == 32000
    for size in (1, 2, 3, 4, 1000, 23983):
        value = b"\xff\xd8\xff" + b"x" * (size - 3) if size >= 3 else b"\xff\xd8\xff"[:size]
        if ic.image_format(value):
            assert ic.uri_length(len(value), "jpeg") == len(f"data:image/jpeg;base64,{base64.b64encode(value).decode()}")
    fits = b"\xff\xd8\xff" + b"x" * (23982 - 3)             # 23,982 bytes: 23 + 31,976 = 31,999 characters
    assert len(ic.data_uri(fits)) <= ic.LIMIT
    big = b"\xff\xd8\xff" + b"x" * 24000
    assert ic.data_uri(big) is None and ic.data_uri(big, limit=10 ** 6).startswith("data:image/jpeg;base64,")
    edge = b"\x89PNG" + b"x" * (23985 - 4)                    # 22 + 4 * 7,995 = 32,002: one over
    assert ic.uri_length(len(edge), "png") > ic.LIMIT and ic.data_uri(edge) is None


def test_the_spark_expression_uses_no_udf_and_one_line_base64():
    sql = ic.spark_sql("f.`photo`")
    for part in ("HEX(SUBSTRING(f.`photo`, 1, 3)) = 'FFD8FF'", "'89504E47'", "'47494638'", "'424D'",
                 "OCTET_LENGTH(f.`photo`)", "<= 32000",
                 "TRANSLATE(BASE64(f.`photo`), CONCAT(CHAR(13), CHAR(10)), '')", "CONCAT('data:image/'"):
        assert part in sql, part
    assert "\\" not in sql and "\n" not in sql
    assert "57454250" not in sql and "webp" not in sql          # BIN2b: WEBP is not read


def test_the_switch():
    assert not ic.on({}) and not ic.on({"KRUSGRAPH_BIN2": "0"}) and not ic.on({"KRUSGRAPH_BIN2": ""})
    assert all(ic.on({"KRUSGRAPH_BIN2": v}) for v in ("1", "true", "YES", "on"))


# ------------------------------------------------------------------ switch off: as before -------------------------

def test_off_the_gold_notebook_and_model_are_as_before(switch_off):
    p = _photo_plan()
    g = _gold(p)
    assert "image_columns" not in g and not any(v.get("images") for v in gold.all_views(g))
    text = gold.notebook_source(g)
    assert "_image" not in text and "BASE64" not in text
    d = _model(p, g)
    assert "image_columns" not in d["summary"] and "ImageUrl" not in "\n".join(d["parts"].values())


# ------------------------------------------------------------------ switch on ------------------------------------

def test_on_the_gold_views_get_an_image_column_per_binary_column(switch_on):
    g = _gold(_photo_plan())
    got = {(c["table"], c["column"], c["image"]) for c in g["image_columns"]["columns"]}
    assert got == {("gold.order_items", "products_photo", "products_photo_image"), ("gold.products", "photo", "photo_image")}
    sql = {st["name"]: st["sql"] for st in gold.statements(g)}
    assert ic.spark_sql("d2.`photo`") + " AS `products_photo_image`" in sql["gold.order_items"]
    assert ic.spark_sql("f.`photo`") + " AS `photo_image`" in sql["gold.products"]
    assert "-- products_photo_image: the picture in products.photo as a data URI" in sql["gold.order_items"]
    nb = gold.notebook_source(g)
    assert g["image_columns"]["said"] in nb and "photo_image" in nb
    said = g["image_columns"]["said"]
    assert ("Values that are not JPEG, PNG, GIF or BMP pictures, or longer than 32,000 characters as a data URI, are "
            "left empty; larger pictures are left out") in said
    assert "possible later step" in said and "T-SQL views" in g["image_columns"]["not_built"]


def test_on_without_a_binary_column_nothing_changes(switch_on, monkeypatch):
    p = demo.plan(demo.schema("shop"), keys=demo.DEMO_KEYS)
    on = _gold(p)
    monkeypatch.delenv("KRUSGRAPH_BIN2")
    assert on == _gold(p) and gold.notebook_source(on) == gold.notebook_source(_gold(p))


def test_on_the_model_shows_the_pictures_and_leaves_the_bytes_out(switch_on):
    p = _photo_plan()
    d = _model(p, _gold(p))
    items, products = d["parts"]["definition/tables/order_items.tmdl"], d["parts"]["definition/tables/products.tmdl"]
    for text, col in ((items, "products_photo_image"), (products, "photo_image")):
        block = text[text.index(f"\tcolumn {col}\n"):]
        block = block[:block.index("\n\n")]
        assert "\t\tdataType: string\n\t\tdataCategory: ImageUrl" in block and f"sourceColumn: {col}" in block
    tmdl = "\n".join(v for k, v in d["parts"].items() if k != "README.generated.md")
    assert "column photo\n" not in tmdl and "column products_photo\n" not in tmdl and "dataType: binary" not in tmdl
    s = d["summary"]
    assert {(c["table"], c["column"]) for c in s["binary_columns_left_out"]["columns"]} == {("order_items", "products_photo"), ("products", "photo")}
    assert s["image_columns"]["columns"] == [{"table": "order_items", "column": "products_photo_image", "from": "products_photo"},
                                             {"table": "products", "column": "photo_image", "from": "photo"}]
    assert s["image_columns"]["data_category"] == "ImageUrl" and s["image_columns"]["limit"] == 32000
    assert s["image_columns"]["said"] in d["parts"]["README.generated.md"]
    json.dumps(s)


def test_on_a_source_table_with_its_own_image_column(switch_on):
    """A lakehouse table that already has `<binary>_image` next to the binary column: the model marks it as an image."""
    from fabric_backend.infer import plan
    from fabric_backend.schema import Schema
    rows = [("dbo", "item", "item_id", "int", 1), ("dbo", "item", "photo", "varbinary(max)", 2), ("dbo", "item", "photo_image", "varchar", 3),
            ("dbo", "item", "note_image", "varchar", 4)]
    d = sm.draft(plan(Schema.from_information_schema(rows), {"item": ["item_id"]}), {"item_name": "lh", "item_kind": "Lakehouse", "schema": "dbo"}, "m")
    t = d["parts"]["definition/tables/item.tmdl"]
    assert t.count("dataCategory: ImageUrl") == 1 and "column photo_image\n\t\tdataType: string\n\t\tdataCategory: ImageUrl" in t
    assert "column photo\n" not in t


def test_a_name_that_is_taken_gets_no_image_column(switch_on):
    s = copy.deepcopy(demo.schema("shop"))
    s["products"].columns += [Column("photo", "varbinary(max)"), Column("photo_image", "varchar(100)")]
    g = _gold(demo.plan(s, keys=demo.DEMO_KEYS))
    clash = g["image_columns"]["clashes"]
    assert {(c["view"], c["image"]) for c in clash} == {("gold.products", "photo_image"), ("gold.order_items", "products_photo_image")}
    assert clash[0]["why"].endswith("so no image column is added for " + clash[0]["column"])
    assert g["image_columns"]["columns"] == [] and not any(v.get("images") for v in gold.all_views(g))


def test_the_dry_run_answer_says_it(switch_on, monkeypatch):
    from fabric_backend import server
    p = _photo_plan()
    g = _gold(p)
    out = server._gold_answer(p, {"item_name": "shop_lh"}, g, "gold_shop")
    assert out["image_columns"]["said"] == g["image_columns"]["said"]
    monkeypatch.delenv("KRUSGRAPH_BIN2")
    g2 = _gold(p)
    assert "image_columns" not in server._gold_answer(p, {"item_name": "shop_lh"}, g2, "gold_shop")


def test_a_webp_picture_is_not_an_image_value():
    """Learn's Image URL page does not list WEBP: until a live test shows a report draws one, it stays empty."""
    webp = b"RIFF\x10\x00\x00\x00WEBPVP8L" + b"rest of the picture"
    assert ic.image_format(webp) is None and ic.data_uri(webp) is None and "WEBP" not in ic.FORMATS
