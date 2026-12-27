-- Round DBPATH1 (27 December 2026): the synthetic database the counting script was run on, PostgreSQL 16.16. Every name
-- and value is invented (Alpha AB). Not run by the tests: count16.json is what the export script printed for it and
-- counts16.txt what the counting script printed. To record them again, on a throwaway server, after this file:
--   psql -X -q -A -t -v ON_ERROR_STOP=1 -U counter -d alpha_ab -f krusgraph-export-postgres.sql -o count16.json
--   fabric-backend migrate count16.json --source postgres --schema shop --count-sql out        (KRUSGRAPH_DB_EXPORT=1)
--   psql -X -q -A -t -U counter -d alpha_ab -f out/krusgraph-count-postgres.sql -o counts16.txt
-- Planted, and what the count must say:
--   orders.customer_id      NOT VALID, 7 orphans of 500 rows with a value (20 more have none)
--   order_lines             a declared two-column key and an enforced link: both hold, 1 500 rows
--   shipments               NOT VALID on two columns: 3 orphans of 190; 10 rows miss one of the two values and are not counted
--   payments                no declared key; payment_id has 5 repeated rows and 2 without a value, of 300
--   suppliers               UNIQUE that allows NULL, used as the key: 4 of 40 without a value
--   employees.manager_id    a link to itself, enforced: 59 of 60 rows have a value, all find a row
--   "Kund's Rader"          a quote, a space and an umlaut in the names; its key and link hold
--   notes                   row-level security: the role may not see every row, so its part must fail instead of counting too little
--   secrets                 no SELECT for the role: no line
CREATE ROLE counter LOGIN;
CREATE DATABASE alpha_ab ENCODING 'UTF8' TEMPLATE template0;
\c alpha_ab
CREATE SCHEMA shop;
SET search_path = shop;
CREATE DOMAIN amount_sek AS numeric(18,2);
CREATE TABLE customers (customer_id bigint PRIMARY KEY, name text NOT NULL, country char(2));
CREATE TABLE orders (order_id bigint PRIMARY KEY, customer_id bigint, ordered_on date);
CREATE TABLE order_lines (order_id bigint NOT NULL REFERENCES orders, line_no int NOT NULL, amount amount_sek, tags text[], PRIMARY KEY (order_id, line_no));
CREATE TABLE shipments (shipment_id int PRIMARY KEY, order_id bigint, line_no int);
CREATE TABLE payments (payment_id int, order_id bigint REFERENCES orders, amount amount_sek);
CREATE TABLE suppliers (supplier_code varchar(20) UNIQUE, name text);
CREATE TABLE employees (employee_id int PRIMARY KEY, manager_id int REFERENCES employees);
CREATE TABLE "Kund's Rader" ("Rad Id" int PRIMARY KEY, "Kund Nr" bigint REFERENCES customers, "Größe" numeric(5,1));
CREATE TABLE notes (note_id int PRIMARY KEY, customer_id bigint REFERENCES customers, txt text);
CREATE TABLE secrets (secret_id int PRIMARY KEY, txt text);
INSERT INTO customers SELECT i, 'Customer ' || i, 'SE' FROM generate_series(1, 100) i;
INSERT INTO orders SELECT i, CASE WHEN i <= 20 THEN NULL WHEN i <= 27 THEN 9000 + i ELSE 1 + i % 100 END, DATE '2026-01-01' + i % 300 FROM generate_series(1, 520) i;
INSERT INTO order_lines SELECT i, l, 100 * l, ARRAY['a'] FROM generate_series(1, 500) i, generate_series(1, 3) l;
INSERT INTO shipments SELECT i, CASE WHEN i <= 5 THEN NULL ELSE i END, CASE WHEN i BETWEEN 6 AND 10 THEN NULL WHEN i BETWEEN 11 AND 13 THEN 9 ELSE 1 + i % 3 END FROM generate_series(1, 200) i;
INSERT INTO payments SELECT CASE WHEN i <= 2 THEN NULL WHEN i <= 7 THEN 100 ELSE i END, i, 10 FROM generate_series(1, 300) i;
INSERT INTO suppliers SELECT CASE WHEN i <= 4 THEN NULL ELSE 'S-' || i END, 'Supplier ' || i FROM generate_series(1, 40) i;
INSERT INTO employees SELECT i, CASE WHEN i > 1 THEN i / 2 END FROM generate_series(1, 60) i;
INSERT INTO "Kund's Rader" SELECT i, 1 + i % 100, 1.5 FROM generate_series(1, 80) i;
INSERT INTO notes SELECT i, 1 + i % 100, 'note' FROM generate_series(1, 30) i;
INSERT INTO secrets SELECT i, 'x' FROM generate_series(1, 5) i;
ALTER TABLE orders ADD CONSTRAINT orders_customer_fk FOREIGN KEY (customer_id) REFERENCES customers NOT VALID;
ALTER TABLE shipments ADD CONSTRAINT shipments_line_fk FOREIGN KEY (order_id, line_no) REFERENCES order_lines (order_id, line_no) NOT VALID;
ALTER TABLE notes ENABLE ROW LEVEL SECURITY;
CREATE POLICY few ON notes FOR SELECT USING (note_id <= 10);
ANALYZE;
GRANT USAGE ON SCHEMA shop TO counter;
GRANT SELECT ON ALL TABLES IN SCHEMA shop TO counter;
REVOKE SELECT ON secrets FROM counter;
