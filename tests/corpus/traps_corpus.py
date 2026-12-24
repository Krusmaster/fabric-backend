"""2026-12-24, round CORP1: a synthetic corpus of ten tables with seven planted traps, for tests/f2_corpus.py.

Every name and value is invented (Customer 1, Warehouse 3); nothing here is a customer's data, and nothing is read from
the network. The rows come from tests/f2_corpus.Rng, so they are the same on every Python version. The truth is what
the generator was written to hold, trap by trap:

  T1   composite key: order_lines is keyed by (order_id, line_no), shipment_lines by (shipment_id, order_id, line_no),
       and shipment_lines points at order_lines with both columns
  T2   role-playing dimension: shipments.origin_warehouse_id and shipments.dest_warehouse_id both point at warehouses
  T3   orphans: 18 of 600 order_lines rows (3.0 %) hold a product number that is not in products
  T4   GUID key: customers is keyed by customer_guid (uniqueidentifier) and orders.customer_guid points at it;
       customers.customer_no is unique too, but it is not the key
  T5a  misleading name, false: returns.order_id holds the return portal's own numbers (900001 and up); no row matches
  T5b  misleading name, true: invoices.ref_no holds orders.order_id; the name says nothing, every row matches
  T6   coincidence: orders.status_id holds 1 to 4 and there is no status table; every value happens to be a
       warehouses.warehouse_id and a categories.category_id

`implied` is a link that holds in the rows but is not the generator's intent (the intent is the composite link of T1):
it is counted neither found nor wrong. `false_friends` are links a planner must not make.
"""
from __future__ import annotations

TRAPS = {
    "T1": "order_lines is keyed by order_id + line_no and shipment_lines by shipment_id + order_id + line_no, which points "
          "at order_lines with two columns (composite key)",
    "T2": "shipments.origin_warehouse_id and shipments.dest_warehouse_id both point at warehouses (two roles)",
    "T3": "18 of 600 order_lines rows (3.0%) hold a product number that is not in products (orphans)",
    "T4": "customers is keyed by customer_guid (uniqueidentifier) and orders.customer_guid points at it; customers.customer_no "
          "is unique too but is not the key (GUID key)",
    "T5a": "returns.order_id holds the return portal's own numbers, not orders.order_id: no row matches (misleading name)",
    "T5b": "invoices.ref_no holds orders.order_id and every row matches, though the name says nothing (silent name)",
    "T6": "orders.status_id holds 1 to 4 with no status table; the values happen to be warehouse and category ids (coincidence)",
}


def traps(rng_class, seed: int = 2026):
    """(tables, rows, truth) of the trap corpus; rng_class is tests/f2_corpus.Rng."""
    rnd = rng_class(seed)
    guid = lambda: "".join("0123456789abcdef"[rnd.below(16)] for _ in range(32))
    fmt = lambda h: f"{h[:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:]}"
    day = lambda: f"2026-{1 + rnd.below(11):02d}-{1 + rnd.below(28):02d}"
    tables = {
        "customers": [("customer_guid", "uniqueidentifier"), ("customer_no", "nvarchar"), ("name", "nvarchar"), ("country", "nvarchar")],
        "categories": [("category_id", "int"), ("category_name", "nvarchar")],
        "products": [("product_id", "int"), ("product_name", "nvarchar"), ("category_id", "int"), ("list_price", "decimal")],
        "warehouses": [("warehouse_id", "int"), ("warehouse_name", "nvarchar"), ("city", "nvarchar")],
        "orders": [("order_id", "int"), ("customer_guid", "uniqueidentifier"), ("order_date", "date"), ("status_id", "int"), ("total", "decimal")],
        "order_lines": [("order_id", "int"), ("line_no", "int"), ("product_id", "int"), ("qty", "int"), ("unit_price", "decimal")],
        "shipments": [("shipment_id", "int"), ("origin_warehouse_id", "int"), ("dest_warehouse_id", "int"), ("shipped_on", "date")],
        "shipment_lines": [("shipment_id", "int"), ("order_id", "int"), ("line_no", "int"), ("qty_shipped", "int")],
        "returns": [("return_id", "int"), ("order_id", "int"), ("reason", "nvarchar"), ("returned_on", "date")],
        "invoices": [("invoice_id", "int"), ("ref_no", "int"), ("amount", "decimal"), ("invoice_date", "date")],
    }
    customers = [(fmt(guid()), f"K{10000 + 7 * i}", f"Customer {i + 1}", rnd.pick(["SE", "NO", "DK", "FI", "DE"])) for i in range(120)]
    categories = [(i, f"Category {i}") for i in range(1, 9)]
    products = [(2000 + i, f"Product {i + 1}", 1 + rnd.below(8), round(5 + rnd.below(90000) / 100, 2)) for i in range(80)]
    warehouses = [(i, f"Warehouse {i}", f"City {i}") for i in range(1, 7)]
    orders = [(50001 + i, rnd.pick(customers)[0], day(), 1 + rnd.below(4)) for i in range(300)]
    lines = []
    for o in orders:                                                         # two lines per order: 600 rows
        for line in (1, 2):
            p = rnd.pick(products)
            lines.append((o[0], line, p[0], 1 + rnd.below(9), p[3]))
    for n, i in enumerate(range(5, 600, 33)[:18]):                               # T3: 18 of 600 rows, six product numbers that do not exist
        o, line, _p, q, price = lines[i]
        lines[i] = (o, line, 9900 + n % 6, q, price)
    totals: dict[int, float] = {}
    for o, _l, _p, q, price in lines:
        totals[o] = round(totals.get(o, 0.0) + q * price, 2)
    orders = [(o, c, d, s, totals[o]) for o, c, d, s in orders]
    shipments = []
    for i in range(150):
        a = 1 + rnd.below(6)
        shipments.append((7001 + i, a, rnd.pick([w for w in range(1, 7) if w != a]), day()))
    shipment_lines = []                                                      # both lines of 200 orders, in a shipment each
    for o in orders[:200]:
        s = rnd.pick(shipments)[0]
        shipment_lines += [(s, o[0], 1, 1), (s, o[0], 2, 1)]
    shipment_lines.sort()
    returns = [(1 + i, 900001 + 3 * i, rnd.pick(["damaged", "wrong item", "changed mind"]), day()) for i in range(60)]   # T5a
    invoices = [(30001 + i, o[0], o[4], day()) for i, o in enumerate(orders[::3] + orders[1::3])]                      # T5b: 200 rows
    rows = {"customers": customers, "categories": categories, "products": products, "warehouses": warehouses, "orders": orders,
            "order_lines": lines, "shipments": shipments, "shipment_lines": shipment_lines, "returns": returns, "invoices": invoices}
    truth = {
        "keys": {"customers": ["customer_guid"], "categories": ["category_id"], "products": ["product_id"], "warehouses": ["warehouse_id"],
                 "orders": ["order_id"], "order_lines": ["order_id", "line_no"], "shipments": ["shipment_id"],
                 "shipment_lines": ["shipment_id", "order_id", "line_no"], "returns": ["return_id"], "invoices": ["invoice_id"]},
        "links": [["products", ["category_id"], "categories"], ["orders", ["customer_guid"], "customers"],
                  ["order_lines", ["order_id"], "orders"], ["order_lines", ["product_id"], "products"],
                  ["shipments", ["origin_warehouse_id"], "warehouses"], ["shipments", ["dest_warehouse_id"], "warehouses"],
                  ["shipment_lines", ["shipment_id"], "shipments"], ["shipment_lines", ["order_id", "line_no"], "order_lines"],
                  ["invoices", ["ref_no"], "orders"]],
        "implied": [["shipment_lines", ["order_id"], "orders"]],
        "false_friends": [["returns", ["order_id"], "orders"], ["orders", ["status_id"], "warehouses"], ["orders", ["status_id"], "categories"]],
        "planted": TRAPS,
    }
    return tables, rows, truth
