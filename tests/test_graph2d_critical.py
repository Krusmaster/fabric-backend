"""GRAPH2d: bearing tables (articulation points), bearing links (bridges), blocks and the fact x dimension matrix,
behind KRUSGRAPH_CRITICAL_TABLES. Textbook graphs with known answers, parallel edges, self-loops, disconnected graphs,
the shop sample (the numbers in docs/ALGORITHMS.md), a synthetic 300-table plan under a time bound, and the switch off."""
import json
import random
import time

import pytest

from fabric_backend import critical, mcp_server, seed, server
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table

SHIP_TO = [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}]


def cut(nodes, links):
    t = critical.tarjan(sorted(nodes), links)
    return sorted(t["pieces"]), sorted(tuple(sorted(links[i])) for i in t["bridges"]), t


def brute(nodes, links):
    """Articulation points and bridges by definition: remove and count connected components."""
    def parts(vs, es):
        seen, n = set(), 0
        adj = {v: [] for v in vs}
        for u, v in es:
            if u in adj and v in adj:
                adj[u].append(v)
                adj[v].append(u)
        for v in vs:
            if v in seen:
                continue
            n += 1
            stack = [v]
            seen.add(v)
            while stack:
                x = stack.pop()
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
        return n
    base = parts(nodes, links)
    aps = sorted(v for v in nodes if parts([x for x in nodes if x != v], links) > base - (0 if any(v in e for e in links if e[0] != e[1]) else 1))
    brs = sorted(tuple(sorted(links[i])) for i in range(len(links))
                 if parts(nodes, links[:i] + links[i + 1:]) > base)
    return aps, brs


# ------------------------------------------------------------------ textbook graphs --------------

def test_path_graph_every_inner_vertex_and_every_edge():
    aps, brs, _ = cut("abcd", [("a", "b"), ("b", "c"), ("c", "d")])
    assert aps == ["b", "c"] and brs == [("a", "b"), ("b", "c"), ("c", "d")]


def test_cycle_has_none():
    aps, brs, t = cut("abcde", [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e"), ("e", "a")])
    assert aps == [] and brs == [] and len(t["blocks"]) == 1


def test_two_triangles_joined_by_a_bridge():
    # the classic picture: triangles abc and def, the edge c-d between them
    links = [("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("d", "e"), ("e", "f"), ("f", "d")]
    aps, brs, t = cut("abcdef", links)
    assert aps == ["c", "d"] and brs == [("c", "d")] and len(t["blocks"]) == 3


def test_bowtie_one_cut_vertex_no_bridge():
    links = [("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("d", "e"), ("e", "c")]
    aps, brs, t = cut("abcde", links)
    assert aps == ["c"] and brs == [] and len(t["blocks"]) == 2


def test_star_centre_is_the_only_cut_vertex():
    aps, brs, _ = cut("hxyz", [("h", "x"), ("h", "y"), ("h", "z")])
    assert aps == ["h"] and len(brs) == 3


def test_parallel_edge_is_never_a_bridge():
    aps, brs, t = cut("abc", [("a", "b"), ("a", "b"), ("b", "c")])
    assert brs == [("b", "c")] and aps == ["b"]
    assert sorted(len(b) for b in t["blocks"]) == [1, 2]       # the parallel pair is one block with two edges


def test_self_loop_is_never_a_bridge_and_changes_nothing():
    aps, brs, t = cut("ab", [("a", "a"), ("a", "b")])
    assert aps == [] and brs == [("a", "b")] and t["self_loops"] == [0]


def test_disconnected_graph_and_isolated_vertex():
    aps, brs, t = cut("abcdxyz", [("a", "b"), ("b", "c"), ("x", "y"), ("y", "z"), ("z", "x")])
    assert aps == ["b"] and brs == [("a", "b"), ("b", "c")]
    assert t["component_size"] == {"a": 3, "d": 1, "x": 3}


def test_random_graphs_agree_with_the_definition():
    rnd = random.Random(7)
    for _ in range(200):
        n = rnd.randint(1, 9)
        nodes = [chr(97 + i) for i in range(n)]
        links = [(rnd.choice(nodes), rnd.choice(nodes)) for _ in range(rnd.randint(0, 12))]
        aps, brs, _ = cut(nodes, links)
        want_aps, want_brs = brute(nodes, links)
        assert aps == want_aps and brs == want_brs, (nodes, links)


# ------------------------------------------------------------------ the shop sample --------------

def test_shop_numbers_in_the_docs():
    a = critical.analyze(plan(seed.schema("shop")))
    assert a["summary"].startswith("4 bearing table(s), 6 bearing link(s), 0 block(s) with a cycle, 1 connected part(s)")
    assert [(x["table"], x["cut_off"]) for x in a["bearing_tables"]] == [("orders", 3), ("customers", 2), ("order_items", 2), ("products", 1)]
    orders = a["bearing_tables"][0]
    assert [p["tables"] for p in orders["pieces"]] == [3, 3]
    assert orders["pieces"][0]["first"] == ["addresses", "audit_log", "customers"]
    assert [(x["link"], x["cut_off"]) for x in a["bearing_links"]][:3] == [
        ("order_items.order_id -> orders", 3), ("orders.customer_id -> customers", 3), ("order_items.product_id -> products", 2)]
    m = a["fact_dimension"]
    assert m["facts"] == ["audit_log", "order_items", "orders"] and m["dimensions"] == ["addresses", "categories", "customers", "products"]
    assert len(m["cells"]) == 5 and m["more_than_one_path"] == [] and m["reached_by_no_fact"] == ["addresses"]
    cell = next(c for c in m["cells"] if (c["fact"], c["dimension"]) == ("order_items", "customers"))
    assert cell["path"] == ["order_items.order_id -> orders", "orders.customer_id -> customers"] and cell["paths"] == 1


def test_shop_with_ship_to_closes_a_cycle_and_two_paths():
    a = critical.analyze(plan(seed.schema("shop"), confirmed=SHIP_TO))
    assert [(x["table"], x["cut_off"]) for x in a["bearing_tables"]] == [("orders", 3), ("order_items", 2), ("customers", 1), ("products", 1)]
    assert len(a["bearing_links"]) == 4 and "orders.customer_id -> customers" not in {x["link"] for x in a["bearing_links"]}
    assert a["blocks_with_cycles"] == [{"tables": ["addresses", "customers", "orders"], "relationships": 3}]
    multi = {(c["fact"], c["dimension"]): c["paths"] for c in a["fact_dimension"]["more_than_one_path"]}
    assert multi == {("order_items", "customers"): 2, ("orders", "customers"): 2}


def test_role_playing_dimension_by_two_columns():
    s = Schema(schema="dbo")
    s.tables["dates"] = Table("dates", [Column("date_id", "int"), Column("day", "date")], schema="dbo")
    s.tables["sales"] = Table("sales", [Column("sale_id", "int"), Column("order_date_id", "int"), Column("ship_date_id", "int"),
                                        Column("amount", "decimal"), Column("qty", "int")], schema="dbo")
    p = plan(s, confirmed=[{"source": "sales", "source_cols": ["order_date_id"], "target": "dates", "target_cols": ["date_id"]},
                           {"source": "sales", "source_cols": ["ship_date_id"], "target": "dates", "target_cols": ["date_id"]}])
    roles = {"sales": {"role": "fact"}, "dates": {"role": "dimension"}}
    a = critical.analyze(p, roles)
    assert a["bearing_links"] == [] and a["bearing_tables"] == []          # two parallel links: neither is bearing
    assert a["fact_dimension"]["more_than_one_path"][0]["paths"] == 2


def test_self_reference_in_a_plan():
    s = Schema(schema="dbo")
    s.tables["employees"] = Table("employees", [Column("employee_id", "int"), Column("manager_id", "int"), Column("dept_id", "int")], schema="dbo")
    s.tables["depts"] = Table("depts", [Column("dept_id", "int"), Column("name", "varchar")], schema="dbo")
    p = plan(s, confirmed=[{"source": "employees", "source_cols": ["manager_id"], "target": "employees", "target_cols": ["employee_id"]},
                           {"source": "employees", "source_cols": ["dept_id"], "target": "depts", "target_cols": ["dept_id"]}])
    b = critical.bearing(p)
    assert b["self_references"] == ["employees.manager_id -> employees"]
    assert [x["link"] for x in b["links"]] == ["employees.dept_id -> depts"] and b["tables"] == []


def test_table_impact_for_lineage():
    p = plan(seed.schema("shop"))
    hit = critical.table_impact(p, "Orders")
    assert hit["bearing"] and [x["tables"] for x in hit["pieces"]] == [3, 3] and len(hit["bearing_links"]) == 2
    leaf = critical.table_impact(p, "categories")
    assert not leaf["bearing"] and len(leaf["bearing_links"]) == 1 and leaf["bearing_links"][0]["cut_off"] == 1


# ------------------------------------------------------------------ size and order ---------------

def synth(n: int, seed_value: int = 3) -> Schema:
    rnd = random.Random(seed_value)
    s = Schema(schema="dbo")
    names = [f"t{i:03d}" for i in range(n)]
    for i, name in enumerate(names):
        cols = [Column(f"{name}_id", "int")]
        for j in rnd.sample(range(n), k=min(n, rnd.randint(0, 3))):
            if j != i:
                cols.append(Column(f"{names[j]}_id", "int"))
        cols.append(Column("amount", "decimal"))
        s.tables[name] = Table(name, cols, schema="dbo")
    return s


def test_300_tables_in_bounded_time_and_deterministic():
    p = plan(synth(320))
    assert len(p.relationships) > 300
    t0 = time.perf_counter()
    a = critical.analyze(p)
    took = time.perf_counter() - t0
    assert took < 10, took
    assert json.dumps(a) == json.dumps(critical.analyze(p))


def test_a_long_chain_needs_no_recursion():
    n = 5000
    nodes = [f"n{i:05d}" for i in range(n)]
    t = critical.tarjan(nodes, [(nodes[i], nodes[i + 1]) for i in range(n - 1)])
    assert len(t["bridges"]) == n - 1 and len(t["pieces"]) == n - 2


# ------------------------------------------------------------------ the tools and the switch ----

@pytest.fixture
def remote(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: workspace)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": src})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema_name="dbo", with_keys=True, **k: seed.schema("shop")))
    monkeypatch.setattr(server, "_lineage_edges", lambda *a, **k: ([], []))


def test_switch_off_is_byte_for_byte_unchanged(remote, monkeypatch):
    monkeypatch.delenv(critical.SWITCH, raising=False)
    before = {d: server.analyze_schema("ws", "shop_lh", schema="shop", detail=d) for d in ("full", "summary")}
    lin = server.lineage("ws", "shop_lh", schema="shop", table="orders")
    assert all('"critical"' not in v for v in before.values()) and "schema_graph" not in lin
    monkeypatch.setenv(critical.SWITCH, "0")
    assert server.analyze_schema("ws", "shop_lh", schema="shop", detail="full") == before["full"]
    assert server.lineage("ws", "shop_lh", schema="shop", table="orders") == lin


def test_switch_on_hosted_tools(remote, monkeypatch):
    monkeypatch.setenv(critical.SWITCH, "1")
    full = json.loads(server.analyze_schema("ws", "shop_lh", schema="shop", detail="full"))
    assert full["critical"]["bearing_tables"][0]["table"] == "orders"
    short = json.loads(server.analyze_schema("ws", "shop_lh", schema="shop", detail="summary"))
    assert short["critical"]["fact_dimension"]["cells"] == 5 and "listed" in short["critical"]
    narrow = json.loads(server.analyze_schema("ws", "shop_lh", schema="shop", tables=["categories"]))
    assert [x["link"] for x in narrow["critical"]["bearing_links"]] == ["products.category_id -> categories"]
    lin = json.loads(server.lineage("ws", "shop_lh", schema="shop", table="orders"))
    assert lin["impact"]["schema_graph"]["bearing"] is True
    whole = json.loads(server.lineage("ws", "shop_lh", schema="shop"))
    assert whole["critical"]["bearing_tables"][0]["cut_off"] == 3


def test_switch_on_stdio(monkeypatch):
    monkeypatch.setattr(mcp_server, "_plan", lambda schema, keys=None, confirmed=None: plan(seed.schema("shop")))
    monkeypatch.delenv(critical.SWITCH, raising=False)
    off = mcp_server.analyze_schema("shop")
    assert '"critical"' not in off
    monkeypatch.setenv(critical.SWITCH, "true")
    on = json.loads(mcp_server.analyze_schema("shop"))
    assert on["critical"]["summary"].startswith("4 bearing table(s)")


def _shop_dfs(confirmed=None):
    from fabric_backend import graphs
    p = plan(seed.schema("shop"), confirmed=confirmed)
    es = graphs.edges(p)
    return critical.tarjan(sorted(t.name for t in p.schema), [(e["source"], e["target"]) for e in es])


def test_shop_low_link_trace_in_the_docs():
    t = _shop_dfs()
    assert t["order"] == ["addresses", "customers", "audit_log", "orders", "order_items", "products", "categories"]
    assert t["low"] == t["disc"]                                       # a tree: no back edge, low(v) = d(v)
    assert t["size"] == {"addresses": 7, "customers": 6, "audit_log": 1, "orders": 4, "order_items": 3, "products": 2, "categories": 1}
    s = _shop_dfs(SHIP_TO)
    assert s["order"] == t["order"]
    assert {v: s["low"][v] for v in ("addresses", "customers", "audit_log", "orders", "order_items")} == {
        "addresses": 0, "customers": 0, "audit_log": 2, "orders": 0, "order_items": 4}
