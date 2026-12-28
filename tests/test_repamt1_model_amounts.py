"""REPAMT1: the model's amount measures at their root: a line's currency on a header whose key has another name, and what the
bank file and SIE 4 packs know about their own tables. Names only; no DAX is run and no Fabric endpoint is called."""
import pytest

from fabric_backend import amounts, infer, semantic_model
from fabric_backend.schema import Column, Schema, Table
from fixtures import one_company as O

INFO = dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schemas_enabled=True)


def _schema(**tables):
    s = Schema(schema="x")
    for t, cols in tables.items():
        s.tables[t] = Table(t, [Column(c, ty) for c, ty in cols], schema="x")
    return s


def _draft(s, ex=None, schema="x"):
    d = semantic_model.draft(infer.plan(s, execute=ex) if ex else infer.plan(s), {**INFO, "schema": schema}, "m")
    from fabric_backend import model_compare
    m = model_compare.from_tmdl(d["parts"])
    return {f"{t}[{n}]": x["expression"] for t, tt in m["tables"].items() for n, x in tt["measures"].items()}


def test_a_key_column_with_underscores_is_read_back_from_the_combined_key():
    have = {"document_type", "document_no", "line_no", "document"}
    assert amounts._spelled("document_type_document_no".split("_"), have) == ["document_type", "document_no"]
    assert amounts._spelled("document_type_line".split("_"), have) == []


def test_only_a_line_number_may_be_left_of_the_lines_key():
    """A product in the line's key is no document header: its currency is not the line's."""
    from types import SimpleNamespace as NS
    s = _schema(order_product=[("order_id", "int"), ("item", "int"), ("amount", "decimal")], product=[("no", "int"), ("currency", "nvarchar")],
                order_line=[("doc", "int"), ("line_no", "int"), ("amount", "decimal")], order_head=[("no", "int"), ("currency", "nvarchar")])
    rel = lambda a, x, b, y: NS(source=a, source_cols=[x], target=b, target_cols=[y])
    p = NS(schema=s, keys={"order_product": (["order_id", "item"], ""), "product": (["no"], ""), "order_line": (["doc", "line_no"], ""), "order_head": (["no"], "")},
           relationships=[rel("order_product", "item", "product", "no"), rel("order_line", "doc", "order_head", "no")])
    assert amounts.document_headers(p, "order_product") == [] and amounts.document_headers(p, "order_line") == ["order_head"]


@pytest.fixture()
def on(monkeypatch):
    for name in O.SWITCHES:
        monkeypatch.setenv(name, "1")
    return monkeypatch


def test_the_bank_sums_need_one_kind_of_file_and_the_unsigned_one_direction(on):
    s, ex = O.sqlite(("bank",))
    m = _draft(s, ex, "bank")
    kind, way = "HASONEVALUE('BANK_STATEMENT'[MESSAGE_TYPE])", "HASONEVALUE('BANK_ENTRY'[CDT_DBT_IND])"
    assert kind in m["BANK_ENTRY[Total SIGNED_AMOUNT]"] and way not in m["BANK_ENTRY[Total SIGNED_AMOUNT]"]
    assert kind in m["BANK_ENTRY[Total AMOUNT]"] and way in m["BANK_ENTRY[Total AMOUNT]"]
    assert m["BANK_ENTRY[Total AMOUNT]"].count("IF(") == 1


def test_the_sie_sums_count_the_files_counting_rows_and_no_line_number(on):
    s, ex = O.sqlite(("sie",))
    m = _draft(s, ex, "sie")
    assert not [k for k in m if any(w in k for w in ("LINE", "ROWS", "ROW_NO"))]
    assert "* IF('SIE_TRANSACTION'[COUNTS] = " in m["SIE_TRANSACTION[Total AMOUNT (SIE_TRANSACTION)]"]
    assert "HASONEVALUE('SIE_BALANCE'[KIND]) && HASONEVALUE('SIE_BALANCE'[YEAR_NO])" in m["SIE_BALANCE[Total AMOUNT]"]
    on.setattr("fabric_backend.sie4.on", lambda *a: False)
    from fabric_backend import level_measures
    given = [{"table": "SIE_BALANCE", "column": "LINE", "name": "x", "expression": "SUM('SIE_BALANCE'[LINE])", "why": ""}]
    assert level_measures.pack_rules([], given) == given                # without the switch: as it is


def test_a_boolean_counts_column_is_compared_with_true(on):
    from fabric_backend import level_measures
    t = Table("SIE_TRANSACTION", [Column("COUNTS", "bit"), Column("AMOUNT", "decimal(18,2)")], schema="x")
    (m,) = level_measures.pack_rules([t], [{"table": t.name, "column": "AMOUNT", "name": "x", "expression": "SUM('SIE_TRANSACTION'[AMOUNT])", "why": ""}])
    assert m["expression"] == "SUMX('SIE_TRANSACTION', 'SIE_TRANSACTION'[AMOUNT] * IF('SIE_TRANSACTION'[COUNTS] = TRUE(), 1, 0))"
