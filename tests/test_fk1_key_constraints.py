"""Round FK1: keys for the data agent as a T-SQL draft (fabric_backend/key_constraints.py, create_data_agent's answer
with validate=true, behind KRUSGRAPH_FK1). Only what the counts support is drafted; the rest is left out with the
reason; names are deterministic and within 128 characters; identifiers are quoted; re-running is guarded; nothing runs."""
import copy
import json
import re

import golden_support as gs
from fabric_backend import evidence, key_constraints as kc, seed, server
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table
from test_creating_tools import holds, shop  # noqa: F401 - the fixture is used by name

AT = "2026-12-24T10:00:00Z"


def shop_rows():
    db = gs.shop_database()

    def execute(sql):
        cur = db.execute(gs._sqlite(sql))
        return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
    return execute


def shop_counted():
    p = plan(seed.schema("shop"))
    return p, evidence.validate(p, shop_rows(), max_items=200)


def test_the_shop_plan_with_counts_gives_primary_keys_before_foreign_keys():
    p, v = shop_counted()
    d = kc.draft(p, v, "Warehouse", AT)
    kinds = [s["kind"] for s in d["statements"]]
    assert kinds == sorted(kinds, key=lambda k: k != "primary_key")          # every primary key first
    assert kinds.count("primary_key") == len(p.keys) and kinds.count("foreign_key") == len(p.relationships)
    assert d["left_out"] == [] and d["counted_at"] == AT
    oi = next(s for s in d["statements"] if s["kind"] == "primary_key" and s["table"] == "order_items")
    assert oi["columns"] == ["order_id", "line_no"] and oi["counts"] == {"rows": 134, "nulls": 0, "distinct": 134}
    assert oi["sql"].startswith("-- K5 order_items(order_id, line_no): unique in all 134 rows (134 rows, 0 NULLs, 134 distinct, counted " + AT + ")\n")
    assert ("EXEC(N'ALTER TABLE [shop].[order_items] ADD CONSTRAINT [" + oi["name"] + "] PRIMARY KEY NONCLUSTERED ([order_id], [line_no]) NOT ENFORCED');") in oi["sql"]
    fk = next(s for s in d["statements"] if s["kind"] == "foreign_key" and s["table"] == "order_items" and s["references"]["table"] == "products")
    assert "-- R1 order_items(product_id) -> products(product_id): holds for all 134 rows with a value (134 rows with a value, 0 orphans" in fk["sql"]
    assert "FOREIGN KEY ([product_id]) REFERENCES [shop].[products] ([product_id]) NOT ENFORCED" in fk["sql"]
    for s in d["statements"]:                                                # each one guarded against a second run
        view = "sys.key_constraints" if s["kind"] == "primary_key" else "sys.foreign_keys"
        assert s["sql"].split("\n")[1].startswith(f"IF NOT EXISTS (SELECT 1 FROM {view} WHERE name = N'{s['name']}' AND parent_object_id = OBJECT_ID(N'")
        assert "NOT ENFORCED" in s["sql"] and ("NONCLUSTERED" in s["sql"]) == (s["kind"] == "primary_key")
    assert d["script"].count("IF NOT EXISTS (SELECT") == len(d["statements"])
    assert "Krusgraph runs none of these statements" in d["runs"]
    assert not re.search(r"\b(DROP|INSERT|UPDATE|DELETE|CREATE)\b", d["script"])


def test_failing_counts_are_left_out_with_the_reason():
    p, v = shop_counted()
    v = copy.deepcopy(v)
    keys = {k["table"]: k for k in v["keys"]}
    keys["products"].update(distinct=7, verdict="not unique: 1 duplicate rows (7 distinct values in 8 rows)")
    keys["addresses"].update(nulls=2, verdict="not a key: 2 of 17 rows have a NULL in it")
    v["keys"].remove(keys["categories"])                                   # not counted
    rels = {(r["source"], r["target"]): r for r in v["relationships"]}
    rels[("orders", "customers")].update(orphans=3, verdict="3 of 60 rows (5.0%) point at nothing", recount_match=60)
    rels[("audit_log", "customers")].update(rows_with_value=0, verdict="no rows with a value: nothing to check")
    d = kc.draft(p, v, "Warehouse", AT)
    why = {x["id"]: x["reason"] for x in d["left_out"]}
    assert "not unique" in why["key:products"] and "NULL" in why["key:addresses"] and "not counted" in why["key:categories"]
    assert "3 of 60 rows point at nothing" in why["rel:orders.customer_id>customers"]
    assert "a foreign key does not do" in why["rel:orders.customer_id>customers"]
    assert "no rows with a value" in why["rel:audit_log.customer_id>customers"]
    assert "the key of products is not in the draft" in why["rel:order_items.product_id>products"]   # its target key failed
    assert "the key of categories is not in the draft" in why["rel:products.category_id>categories"]
    drafted = {(s["kind"], s["table"], (s.get("references") or {}).get("table")) for s in d["statements"]}
    assert drafted == {("primary_key", "customers", None), ("primary_key", "orders", None), ("primary_key", "order_items", None),
                       ("foreign_key", "addresses", "customers"), ("foreign_key", "order_items", "orders")}
    assert d["summary"] == "3 primary keys and 2 foreign keys drafted; 7 left out"


def test_a_link_to_a_target_that_is_not_unique_is_left_out():
    p, v = shop_counted()
    v = copy.deepcopy(v)
    r = next(x for x in v["relationships"] if x["source"] == "addresses")
    r["verdict"] += "; but the target key of customers is not unique, so a row can match more than one"
    d = kc.draft(p, v, "Warehouse", AT)
    assert "not unique" in {x["id"]: x["reason"] for x in d["left_out"]}["rel:addresses.customer_id>customers"]


def test_without_counts_nothing_is_drafted():
    p = plan(seed.schema("shop"))
    d = kc.draft(p, None, "Warehouse")
    assert d["statements"] == [] and d["script"] == "" and "validate=true" in d["note"]


def odd_plan():
    s = Schema(schema="sales ]x'")
    s.tables["Order]s"] = Table("Order]s", [Column("Order]s ID", "int"), Column("note", "varchar")], schema=s.schema)
    s.tables["it'em"] = Table("it'em", [Column("it'em_id", "int"), Column("Order]s ID", "int")], schema=s.schema)
    keys = {"Order]s": ["Order]s ID"], "it'em": ["it'em_id"]}
    confirmed = [{"source": "it'em", "source_cols": ["Order]s ID"], "target": "Order]s", "target_cols": ["Order]s ID"]}]
    return plan(s, keys=keys, confirmed=confirmed)


def odd_counts(p):
    return {"keys": [{"table": t, "columns": c, "rule": r, "rows": 5, "nulls": 0, "distinct": 5, "verdict": "unique in all 5 rows"}
                     for t, (c, r) in p.keys.items()],
            "relationships": [{"source": r.source, "columns": r.source_cols, "target": r.target, "target_columns": r.target_cols,
                               "rule": r.rule, "rows_with_value": 5, "orphans": 0, "verdict": "holds for all 5 rows with a value"}
                              for r in p.relationships]}


def test_odd_names_are_quoted_as_identifiers_and_as_literals():
    p = odd_plan()
    d = kc.draft(p, odd_counts(p), "Warehouse", AT)
    assert d["left_out"] == [] and len(d["statements"]) == 3
    fk = next(s for s in d["statements"] if s["kind"] == "foreign_key")
    # the bracket doubled in the identifier, then every single quote doubled once in the N'...' literal for EXEC
    assert "OBJECT_ID(N'[sales ]]x''].[it''em]')" in fk["sql"]
    assert ("EXEC(N'ALTER TABLE [sales ]]x''].[it''em] ADD CONSTRAINT [" + fk["name"] + "] FOREIGN KEY ([Order]]s ID]) "
            "REFERENCES [sales ]]x''].[Order]]s] ([Order]]s ID]) NOT ENFORCED');") in fk["sql"]
    for s in d["statements"]:
        assert re.fullmatch(r"(PK|FK)_[A-Za-z0-9_]+_[0-9a-f]{8}", s["name"])
        assert len(s["sql"].split("\n")) == 3                              # the comment cannot run into the statement


def test_names_are_deterministic_short_and_distinct():
    p, v = shop_counted()
    a = [s["name"] for s in kc.draft(p, v, "Warehouse", AT)["statements"]]
    b = [s["name"] for s in kc.draft(*shop_counted(), "Warehouse", "2027-01-01T00:00:00Z")["statements"]]
    assert a == b and len(set(a)) == len(a)
    long = kc.constraint_name("FK", "t" * 200, "c" * 200, "u" * 200)
    assert len(long) <= 128 and long == kc.constraint_name("FK", "t" * 200, "c" * 200, "u" * 200)
    assert kc.constraint_name("FK", "a_b", "c") != kc.constraint_name("FK", "a", "b_c")   # same readable part, other hash
    assert kc.constraint_name("PK", "orders") == "PK_orders_01d5cfa8"


def test_lakehouse_endpoint_and_warehouse_carry_what_learn_says():
    p, v = shop_counted()
    wh = kc.draft(p, v, "Warehouse", AT)
    lh = kc.draft(p, v, "Lakehouse", AT)
    assert wh["statements"] == lh["statements"]                           # the same SQL; the words differ
    assert "Git integration" in wh["note"] and "disagrees" not in wh["note"]
    assert "Learn disagrees on the SQL analytics endpoint" in lh["note"] and "no further schema changes" in lh["note"]
    assert kc.draft(p, v, "MirroredDatabase", AT)["note"] == lh["note"]
    sd = kc.draft(p, v, "SQLDatabase", AT)
    assert sd["statements"] == [] and "SQL database" in sd["note"]
    assert all(u.startswith("https://learn.microsoft.com/") for u in wh["sources"])


def test_switch_off_leaves_create_data_agent_unchanged(shop, monkeypatch):
    monkeypatch.setattr(server._evidence, "validate", lambda p, execute, max_items=60: holds(p))
    monkeypatch.delenv(kc.SWITCH, raising=False)
    off = server.create_data_agent(*shop, name="shop_agent", schema="shop", validate=True)
    assert "keys_for_agent" not in json.loads(off)
    monkeypatch.setenv(kc.SWITCH, "0")
    assert server.create_data_agent(*shop, name="shop_agent", schema="shop", validate=True) == off


def test_switch_on_shows_the_draft_in_the_dry_run_and_runs_nothing(shop, monkeypatch):
    p, v = shop_counted()
    monkeypatch.setattr(server._evidence, "validate", lambda p, execute, max_items=60: v)
    monkeypatch.setattr(kc, "now", lambda: AT)
    ran = []
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: ran.append(sql) or []))
    monkeypatch.setenv(kc.SWITCH, "1")
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop", validate=True))
    keys = out["keys_for_agent"]
    assert keys["counted_at"] == AT and len(keys["statements"]) == len(p.keys) + len(p.relationships)
    assert "Learn disagrees" in keys["note"]                                # the fixture's source is a lakehouse
    assert not any("ALTER TABLE" in s for s in ran)                         # nothing was sent to the endpoint
    out = json.loads(server.create_data_agent(*shop, name="shop_agent", schema="shop"))
    assert out["keys_for_agent"]["statements"] == [] and "validate=true" in out["keys_for_agent"]["note"]
