# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""Export: Apache Ossie -> Fabric semantic view."""

import copy

import pytest

from conftest import FIXTURES, assert_publishable, fixture_body
from ossie_fabric_semantic_view import ConversionError, dump_yaml, load_yaml, ossie_to_fabric

ORDERS = FIXTURES / "orders"


def orders_model():
    return load_yaml(fixture_body(ORDERS / "orders.ossie.yaml"))


def test_the_orders_fixture_is_a_valid_ossie_document(ossie_validator):
    assert [e.message for e in ossie_validator.iter_errors(orders_model())] == []


def test_orders_exports_to_the_expected_view():
    result = ossie_to_fabric(orders_model())
    assert dump_yaml(result.document) == fixture_body(ORDERS / "orders.semantic_view.yaml")
    expected = load_yaml(fixture_body(ORDERS / "orders.issues.yaml"))
    assert [{"code": i.code, "where": i.where} for i in result.issues] == expected


def test_the_export_holds_only_what_fabric_publishes():
    assert_publishable(ossie_to_fabric(orders_model()).document)


def test_one_to_many_is_written_from_the_many_side():
    view = ossie_to_fabric(orders_model()).document
    rel = next(r for r in view["relationships"] if r["name"] == "customers_to_orders")
    assert (rel["from"], rel["to"]) == ("orders", "customers")


def test_sql_aggregations_translate_to_dax_and_dax_entries_are_kept():
    metrics = {m["name"]: m["expression"]["dialects"][0]["expression"] for m in ossie_to_fabric(orders_model()).document["metrics"]}
    assert metrics["revenue"] == "SUM('order_lines'[amount])"
    assert metrics["line_count"] == "COUNTROWS('order_lines')"
    assert metrics["average_quantity"] == "AVERAGE('order_lines'[quantity])"
    assert metrics["distinct_buyers"] == "DISTINCTCOUNTNOBLANK('orders'[customer_id])"
    assert metrics["revenue_share"] == "DIVIDE([revenue], CALCULATE([revenue], ALL('order_lines')))"


def test_dax_expressions_are_double_quoted_in_the_file():
    text = dump_yaml(ossie_to_fabric(orders_model()).document)
    assert "expression: \"SUM('order_lines'[amount])\"" in text


def test_relationships_name_columns_not_fields():
    model = orders_model()
    orders = next(d for d in model["datasets"] if d["name"] == "orders")
    orders["fields"][0] = {"name": "id", "expression": {"sql": '"Order ID"'}}
    orders["primary_key"] = ["id"]
    model["relationships"][0]["to_columns"] = ["id"]
    rel = ossie_to_fabric(model).document["relationships"][0]
    assert rel["to_columns"] == ["Order ID"]


def test_a_to_side_that_is_not_a_declared_key_is_written_and_reported():
    model = orders_model()
    products = next(d for d in model["datasets"] if d["name"] == "products")
    del products["primary_key"]
    result = ossie_to_fabric(model)
    assert any(r["name"] == "lines_to_products" for r in result.document["relationships"])
    assert ("to_side_not_unique", "relationship 'lines_to_products'") in [(i.code, i.where) for i in result.issues]


def test_one_to_one_is_reported():
    model = orders_model()
    model["relationships"][0]["cardinality"] = "OneToOne"
    assert "one_to_one" in ossie_to_fabric(model).codes


def test_the_input_is_not_changed():
    model = orders_model()
    before = copy.deepcopy(model)
    ossie_to_fabric(model)
    assert model == before


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(version="0.2.0.dev0"), "expected Ossie version"),
        (lambda d: d.update(datasets=[]), "no datasets"),
        (lambda d: d.update(semantic_model=[]), "semantic_model"),
        (lambda d: d.update(datasets=[{"name": "q", "source": "SELECT 1"}]), "no dataset of the model"),
    ],
)
def test_documents_that_cannot_be_exported_are_refused(change, message):
    model = orders_model()
    change(model)
    with pytest.raises(ConversionError, match=message):
        ossie_to_fabric(model)
