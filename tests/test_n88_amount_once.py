"""n88, point 2: amount_levels said "comes out about 1 times too large" where every header has one line (sap_vbap against
sap_lips and sap_vbrp in the live test of 2 November 2026). Then nothing is repeated today: the explanation says so and
that the relationship allows it, and keeps the counts. Checked on the synthetic SAP demo in SQLite."""
from fabric_backend import amounts, evidence, sap_demo
from fabric_backend.infer import plan


def test_the_explanation_with_counts_of_one():
    f = {"line": "l", "header": "h", "amount_columns": ["amt"], "line_columns": ["id"], "header_columns": ["id"], "rule": "R1"}
    text = amounts._explain(f, {"headers": 4, "avg_lines": 1.0, "min_lines": 1, "max_lines": 1})
    assert "no row is repeated today" in text and "4 referenced header value(s)" in text and "1 times" not in text
