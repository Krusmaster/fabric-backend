"""MEET1 (29 December 2026): two tables that only meet in a shared parent (query_meet.py, through validate_plan's
`query` and Agent Guard).

The example: customers 1:n contact_info and customers 1:n invoices. Every number is run in SQLite here, so a warning
is held against what the query really answers. The names and rows are invented; nothing is read from Fabric."""
import sqlite3

import pytest

from fabric_backend import answers, care_fix, data_agent, model_compare, paths, query_check, semantic_model
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table

ROWS = """
CREATE TABLE customers(customer_id INTEGER, name TEXT);
CREATE TABLE contact_info(contact_id INTEGER, customer_id INTEGER, channel TEXT);
CREATE TABLE invoices(invoice_id INTEGER, customer_id INTEGER, amount INTEGER);
INSERT INTO customers VALUES (1, 'Alpha AB'), (2, 'Beta AB');
INSERT INTO contact_info VALUES (1, 1, 'email'), (2, 1, 'phone'), (3, 2, 'email');
INSERT INTO invoices VALUES (1, 1, 100), (2, 1, 50), (3, 2, 70);
"""


@pytest.fixture(scope="module")
def db():
    c = sqlite3.connect(":memory:")
    c.executescript(ROWS)
    return c


@pytest.fixture(scope="module")
def crm():
    i, s = "int", "varchar"
    return plan(Schema({t.name: t for t in (
        Table("customers", [Column("customer_id", i), Column("name", s)]),
        Table("contact_info", [Column("contact_id", i), Column("customer_id", i), Column("channel", s)]),
        Table("invoices", [Column("invoice_id", i), Column("customer_id", i), Column("amount", i)]))}, "dbo"))


THROUGH = """SELECT SUM(i.amount) FROM customers c
JOIN contact_info ci ON ci.customer_id = c.customer_id
JOIN invoices i ON i.customer_id = c.customer_id"""


FROM3 = """FROM customers c JOIN contact_info ci ON ci.customer_id = c.customer_id
JOIN invoices i ON i.customer_id = c.customer_id"""


def one(db, sql):
    return db.execute(sql).fetchone()[0]


def warned(crm, sql, counts=None):
    out = query_check.check(crm, sql, counts)
    assert out["status"] == "read", out
    return [w for w in out["fan_out"] if w.get("kind") == "meet_in_parent"], out


# ------------------------------------------------------------------ the fault ----------------------------------------

def test_the_total_that_comes_out_370_instead_of_220_is_a_warning(db, crm):
    assert one(db, "SELECT SUM(amount) FROM invoices") == 220
    assert one(db, THROUGH) == 370
    assert dict(db.execute(f"SELECT c.name, SUM(i.amount) {FROM3} GROUP BY c.name")) == {"Alpha AB": 300, "Beta AB": 70}
    [w], out = warned(crm, THROUGH)
    assert w["aggregate"] == "SUM(i.amount)" and w["children"] == ["invoices", "contact_info"]
    assert w["parent"] == "customers" and w["shared_key"] == "customers.customer_id"
    assert w["repeated"] == "invoices" and w["repeated_per"] == "contact_info"
    assert [r["relationship"] for r in w["relationships"]] == ["contact_info.customer_id → customers.customer_id"]
    assert "SUM reads each invoices row once per contact_info row of the same customers row" in w["warning"]
    assert "Aggregate invoices per customers.customer_id" in w["do_instead"] and "EXISTS" in w["do_instead"]
    assert "0 warning(s) of a header amount" in out["summary"]
    assert "1 warning(s) of rows repeated by two tables that only meet in a third" in out["summary"]


def test_the_words_are_join_paths_own(crm):
    [w], _ = warned(crm, THROUGH)
    assert w["why"] == paths.join_path(crm, "invoices", "contact_info")["paths"][0]["fan_out"]


def test_joined_directly_on_the_parents_key_without_the_parent(db, crm):
    sql = "SELECT SUM(i.amount) FROM contact_info ci JOIN invoices i ON i.customer_id = ci.customer_id"
    assert one(db, sql) == 370
    [w], _ = warned(crm, sql)
    assert w["parent"] == "customers" and "not in this FROM" in w["parent_not_in_query"]
    assert len(w["relationships"]) == 2


@pytest.mark.parametrize("aggregate,wrong,right,says", [
    ("AVG(i.amount)", 74, "SELECT AVG(amount) FROM invoices", "AVG weights each invoices row"),
    ("COUNT(i.invoice_id)", 5, "SELECT COUNT(*) FROM invoices", "a count of invoices comes out too large"),
    ("COUNT(ci.contact_id)", 5, "SELECT COUNT(*) FROM contact_info", "a count of contact_info comes out too large"),
    ("COUNT(*)", 5, "SELECT COUNT(*) FROM invoices", "counts every pair"),
    ("COUNT(1)", 5, "SELECT COUNT(*) FROM invoices", "counts every pair"),
    ("SUM(CASE WHEN i.amount > 60 THEN 1 ELSE 0 END)", 3, "SELECT COUNT(*) FROM invoices WHERE amount > 60", "too large"),
])
def test_every_additive_aggregate(db, crm, aggregate, wrong, right, says):
    sql = f"SELECT {aggregate} {FROM3}"
    assert one(db, sql) == wrong != one(db, right)
    [w], _ = warned(crm, sql)
    assert says in w["warning"]


@pytest.mark.parametrize("sql", [
    f"WITH x AS (SELECT i.amount, c.name {FROM3}) SELECT SUM(x.amount) FROM x",
    f"WITH x AS (SELECT i.amount * 1 AS a, c.name {FROM3}), y AS (SELECT * FROM x) SELECT SUM(y.a) FROM y",
    """SELECT SUM(x.amount) FROM (SELECT i.amount, i.customer_id FROM invoices i
       JOIN customers c ON c.customer_id = i.customer_id) x JOIN contact_info ci ON ci.customer_id = x.customer_id""",
    """WITH i AS (SELECT customer_id, SUM(amount) AS a FROM invoices GROUP BY customer_id)
       SELECT SUM(i.a) FROM i JOIN contact_info ci ON ci.customer_id = i.customer_id""",
])
def test_through_a_cte_or_a_derived_table(db, crm, sql):
    assert one(db, sql) == 370
    assert len(warned(crm, sql)[0]) == 1


def test_the_same_table_twice(db, crm):
    sql = "SELECT SUM(a.amount) FROM invoices a JOIN invoices b ON b.customer_id = a.customer_id"
    assert one(db, sql) == 370
    assert warned(crm, sql)[0][0]["children"] == ["invoices (a)", "invoices (b)"]


def test_a_rollup_still_repeats_in_its_total(crm):
    assert warned(crm, f"SELECT i.invoice_id, COUNT(*) {FROM3} GROUP BY ROLLUP(i.invoice_id)")[0]


# ------------------------------------------------------------------ no false alarms ----------------------------------

CLEAN = {
    "each child aggregated in a CTE": """WITH i AS (SELECT customer_id, SUM(amount) AS a FROM invoices GROUP BY customer_id),
        n AS (SELECT customer_id, COUNT(*) AS n FROM contact_info GROUP BY customer_id)
        SELECT SUM(i.a) FROM customers c LEFT JOIN i ON i.customer_id = c.customer_id LEFT JOIN n ON n.customer_id = c.customer_id""",
    "the other child aggregated in a subquery": """SELECT SUM(i.amount) FROM invoices i
        JOIN (SELECT customer_id, COUNT(*) AS n FROM contact_info GROUP BY customer_id) n ON n.customer_id = i.customer_id""",
    "the other child as distinct parents": """SELECT SUM(i.amount) FROM invoices i
        JOIN (SELECT DISTINCT customer_id FROM contact_info) d ON d.customer_id = i.customer_id""",
    "a join on a unique key": "SELECT SUM(i.amount) FROM invoices i JOIN customers c ON c.customer_id = i.customer_id",
    "EXISTS": """SELECT SUM(i.amount) FROM invoices i
        WHERE EXISTS (SELECT 1 FROM contact_info ci WHERE ci.customer_id = i.customer_id)""",
    "IN": "SELECT SUM(i.amount) FROM invoices i WHERE i.customer_id IN (SELECT customer_id FROM contact_info)",
    "a DISTINCT that keeps each invoice once": f"""SELECT SUM(x.amount) FROM (SELECT DISTINCT i.invoice_id, i.amount {FROM3}) x""",
}


@pytest.mark.parametrize("name", CLEAN)
def test_the_right_total_is_neither_a_warning_nor_left_open(db, crm, name):
    assert one(db, CLEAN[name]) == 220
    w, out = warned(crm, CLEAN[name])
    assert w == [] and "not_judged" not in out


@pytest.mark.parametrize("aggregate,value", [("COUNT(DISTINCT i.invoice_id)", 3), ("MIN(i.amount)", 50), ("MAX(i.amount)", 100)])
def test_aggregates_a_repeated_row_does_not_change(db, crm, aggregate, value):
    assert one(db, f"SELECT {aggregate} {FROM3}") == value
    w, out = warned(crm, f"SELECT {aggregate} {FROM3}")
    assert w == [] and "not_judged" not in out


def test_one_group_per_row_of_the_other_child(db, crm):
    sql = "SELECT i.invoice_id, COUNT(*) FROM invoices i JOIN contact_info ci ON ci.customer_id = i.customer_id GROUP BY i.invoice_id"
    assert dict(db.execute(sql)) == {1: 2, 2: 2, 3: 1}                 # contacts per invoice: right as it stands
    assert warned(crm, sql)[0] == []


def _plan(**tables):
    return plan(Schema({n: Table(n, [Column(c, t) for c, t in cols.items()]) for n, cols in tables.items()}, "dbo"))


def test_a_parent_with_at_most_one_row_in_the_other_child():
    """customer_details has the customer's own key as its key: one row per customer, by the plan."""
    p = _plan(customers={"customer_id": "int", "name": "varchar"}, invoices={"invoice_id": "int", "customer_id": "int", "amount": "int"},
              customer_details={"customer_id": "int", "vat_number": "varchar"})
    if "customer_details" not in p.keys:
        p.keys["customer_details"] = (["customer_id"], "K1")
    out = query_check.check(p, """SELECT SUM(i.amount) FROM customers c JOIN invoices i ON i.customer_id = c.customer_id
        JOIN customer_details d ON d.customer_id = c.customer_id""")
    assert out["fan_out"] == [] and "not_judged" not in out


def test_the_counts_of_the_call_can_say_that_no_parent_has_two(crm):
    counts = {"amount_levels": {"findings": [{"header": "customers", "line": "contact_info", "rows_per_header": {"max_lines": 1}}]}}
    w, out = warned(crm, THROUGH, counts)
    assert w == [] and "nothing is repeated in today's rows" in out["not_judged"][0]["reason"]
    counts["amount_levels"]["findings"][0]["rows_per_header"]["max_lines"] = 2
    assert len(warned(crm, THROUGH, counts)[0]) == 1


def test_quantity_times_price_is_the_lines_amount():
    p = _plan(products={"product_id": "int", "list_price": "decimal"}, orders={"order_id": "int", "order_date": "date"},
              order_items={"order_id": "int", "line_no": "int", "product_id": "int", "quantity": "int"})
    out = query_check.check(p, """SELECT SUM(oi.quantity * p.list_price) FROM order_items oi
        JOIN products p ON p.product_id = oi.product_id JOIN orders o ON o.order_id = oi.order_id""")
    assert out["fan_out"] == [] and "not_judged" not in out


# ------------------------------------------------------------------ not judged, and said -----------------------------

@pytest.mark.parametrize("sql,why", [
    (THROUGH + " WHERE ci.channel = 'email'", "ci.channel = ? may leave one row of contact_info"),
    (THROUGH.replace("SUM(i.amount)", "ci.channel, SUM(i.amount)") + " GROUP BY ci.channel", "GROUP BY ci.channel may leave one row"),
    (THROUGH + " WHERE ci.contact_id IS NULL", "IS NULL may leave one row"),
    (THROUGH.replace("SUM(i.amount)", "SUM(DISTINCT i.amount)"), "DISTINCT counts equal values once"),
    (THROUGH.replace("SUM(i.amount)", "SUM(i.amount) / COUNT(DISTINCT ci.contact_id)"), "divided by a count"),
    (THROUGH.replace("SUM(i.amount)", "SUM(i.amount) OVER (PARTITION BY c.name)"), "a window (OVER)"),
    (THROUGH.replace("SUM(i.amount)", "SUM(i.amount * ci.contact_id)"), "combines columns of tables that repeat each other"),
    ("""SELECT SUM(i.amount) FROM invoices i JOIN (SELECT ci.*, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY contact_id) AS rn
        FROM contact_info ci) f ON f.customer_id = i.customer_id AND f.rn = 1""", "not judged"),
    ("SELECT SUM(i.amount) FROM invoices i JOIN contact_info ci ON ci.contact_id = i.amount", "which may repeat invoices rows"),
])
def test_what_the_text_and_the_plan_cannot_settle_is_said(crm, sql, why):
    w, out = warned(crm, sql)
    assert w == [] and any(why in u["reason"] and "not judged" in u["reason"] for u in out["not_judged"]), out.get("not_judged")


# ------------------------------------------------------------------ Agent Guard and the drafts -----------------------

def test_agent_guard_drops_an_example_with_the_fault(crm):
    spec = {"fewshots": [{"question": "total per customer with contacts", "query": THROUGH},
                         {"question": "total", "query": "SELECT SUM(amount) FROM dbo.invoices"}], "templates": []}
    report = data_agent.guard(spec, crm)
    assert [x["question"] for x in spec["fewshots"]] == ["total"]
    assert "meet only in customers" in report["dropped"][0]["why"]


def test_answer_query_draft_never_drafts_the_shape_itself(db, crm):
    """contact_info has no key in this plan, so it cannot be counted once per row with DISTINCT: before MEET1 the draft
    joined invoices to it and counted the pairs (COUNT_BIG(*)): 5, where there are 3 contacts."""
    assert "contact_info" not in crm.keys
    out = answers.draft(crm, "how many contact_info per customers with invoices", ["contact_info", "customers", "invoices"])
    assert query_check.meeting(crm, out["tsql"]) == {"repeats": [], "maybe": []}
    assert "EXISTS" in out["tsql"] and "\nJOIN [dbo].[invoices]" not in out["tsql"]
    sql = out["tsql"].replace("COUNT_BIG", "COUNT").replace("[dbo].", "")
    assert sum(r[-1] for r in db.execute(sql)) == 3


def test_a_draft_that_cannot_avoid_it_gives_no_query_and_says_why(crm):
    out = answers.draft(crm, "how many contact_info per amount", ["contact_info", "invoices"])
    if out["tsql"] is not None:
        assert query_check.meeting(crm, out["tsql"]) == {"repeats": [], "maybe": []}
    else:
        assert "no key in the plan" in out["not_understood"][0]


def test_the_semantic_model_draft_relates_each_child_to_the_parent_one_way(crm):
    files = semantic_model.draft(crm, {"workspace_id": "w", "item_id": "i", "item_name": "s", "item_kind": "Lakehouse", "schema": "dbo"}, "m")
    text = str(files)
    assert "bothDirections" not in text


# ------------------------------------------------------------------ B: the shared dimension --------------------------

def _model(*rels):
    cols = {"customers": ["customer_id", "name"], "contact_info": ["contact_id", "customer_id", "channel"],
            "invoices": ["invoice_id", "customer_id", "amount"]}
    parts = {f"definition/tables/{t}.tmdl": f"table {t}\n\n" + "".join(f"\tcolumn {c}\n\t\tdataType: string\n\t\tsourceColumn: {c}\n\n" for c in cs)
             for t, cs in cols.items()}
    parts["definition/relationships.tmdl"] = "\n".join(rels)
    return parts


def _relationship(name, frm, *props):
    return f"relationship {name}\n" + "".join(f"\t{x}\n" for x in props) + f"\tfromColumn: {frm}.customer_id\n\ttoColumn: customers.customer_id\n"


BOTH = "crossFilteringBehavior: bothDirections"


def test_a_both_ways_relationship_names_the_shared_dimension_and_what_a_user_sees(crm):
    out = model_compare.compare(crm, model_compare.from_tmdl(_model(_relationship("a", "invoices", BOTH), _relationship("b", "contact_info"))))
    [d] = out["direction_differences"]
    assert d["shared_dimension"]["dimension"] == "customers" and d["shared_dimension"]["tables"] == ["invoices", "contact_info"]
    assert "a filter on invoices also cuts contact_info" in d["why"]
    assert "cycle" not in d["why"]                                      # analyze_schema answers "no cycles" here


def test_nothing_is_said_to_be_shared_when_nothing_else_is_related(crm):
    for other in ([], [_relationship("b", "contact_info", "isActive: false")]):
        out = model_compare.compare(crm, model_compare.from_tmdl(_model(_relationship("a", "invoices", BOTH), *other)))
        assert "shared_dimension" not in out["direction_differences"][0]


def test_the_cycle_is_named_where_there_is_one():
    p = _plan(customers={"customer_id": "int", "name": "varchar"}, orders={"order_id": "int", "customer_id": "int"},
              invoices={"invoice_id": "int", "customer_id": "int", "order_id": "int", "amount": "int"})
    cols = {t.name: t.column_names for t in p.schema}
    parts = {f"definition/tables/{t}.tmdl": f"table {t}\n\n" + "".join(f"\tcolumn {c}\n\t\tdataType: string\n\t\tsourceColumn: {c}\n\n" for c in cs)
             for t, cs in cols.items()}
    parts["definition/relationships.tmdl"] = _relationship("a", "invoices", BOTH)
    [d] = model_compare.compare(p, model_compare.from_tmdl(parts))["direction_differences"]
    assert "analyze_schema lists the cycle these tables are on" in d["why"]


def test_the_fix_for_a_model_says_what_else_the_filter_reached():
    text = _relationship("a", "invoices", BOTH) + "\n" + _relationship("b", "contact_info")
    after, changed = care_fix.model_changes(text, [{"from": "invoices", "to": "customers"}], {})
    assert "oneDirection" in after
    assert "reached customers and, through it, contact_info, which also points at customers; one way from customers to invoices" in changed[0]["why"]
    _, alone = care_fix.model_changes(_relationship("a", "invoices", BOTH), [{"from": "invoices", "to": "customers"}], {})
    assert "reached customers and back; one way" in alone[0]["why"]
