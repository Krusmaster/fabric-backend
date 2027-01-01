-- Synthetic, written for tests/test_ossmig2_*.py: a semantic view of the invented shop, in the SQL form.
CREATE OR REPLACE SEMANTIC VIEW demo.sales.shop
  TABLES (
    customers AS demo.sales.customers PRIMARY KEY (customer_id)
      WITH SYNONYMS ('buyers', 'accounts') COMMENT = 'People and companies that buy, one row each',
    orders AS demo.sales.orders PRIMARY KEY (order_id) COMMENT = 'One row per order',
    lines AS demo.sales.order_lines UNIQUE (order_id, line_no),
    products AS demo.sales.products PRIMARY KEY (product_id)
  )
  RELATIONSHIPS (
    orders_to_customers AS orders (customer_id) REFERENCES customers,
    lines_to_orders AS lines (order_id) REFERENCES orders (order_id),
    lines_to_products AS lines (product_id) REFERENCES products (product_id)
  )
  FACTS (
    PRIVATE orders.net AS amount * 0.8 COMMENT = 'Without VAT',
    lines.units AS quantity
  )
  DIMENSIONS (
    customers.country AS customers.country WITH SYNONYMS = ('land', 'market') COMMENT = 'Two-letter country code',
    orders.day AS order_date COMMENT = 'The day the order was placed',
    orders.paid AS is_paid
  )
  METRICS (
    orders.revenue AS SUM(orders.amount) WITH SYNONYMS ('sales', 'turnover') COMMENT = 'What customers were billed; it''s with VAT',
    orders.net_revenue AS SUM(orders.net) COMMENT = 'Billed without VAT',
    PRIVATE orders.order_count AS COUNT(order_id),
    orders.average_order AS orders.revenue / orders.order_count COMMENT = 'Revenue per order',
    orders.paid_share AS COUNT_IF(orders.paid) / NULLIF(COUNT(*), 0),
    orders.revenue_se AS SUM(CASE WHEN customers.country = 'SE' THEN orders.amount END),
    orders.revenue_since AS SUM(orders.amount) FILTER (WHERE orders.day >= '2026-01-03'),
    lines.units_sold AS SUM(lines.units),
    lines.units_by_sku AS COUNT_IF(products.sku = 'A-1'),
    orders.last_balance NON ADDITIVE BY (orders.day DESC NULLS LAST) AS SUM(orders.amount),
    orders.running AS SUM(orders.revenue) OVER (ORDER BY orders.day),
    orders.rounded AS ROUND(SUM(orders.amount), 0),
    units_per_order AS lines.units_sold / orders.order_count WITH SYNONYMS ('basket size')
  )
  COMMENT = 'The invented shop'
  AI_SQL_GENERATION 'Answer in whole crowns.'
  COPY GRANTS;
