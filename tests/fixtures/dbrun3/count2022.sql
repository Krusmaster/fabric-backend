-- Round DBRUN3 (27 December 2026): the synthetic databases the counting script was run on, SQL Server 2022 (16.0.4335.5,
-- Developer Edition on Linux, container image). Every name and value is invented (Alpha AB). Not run by the tests. The files
-- next to it are what the export script printed (count2022.json, count2022cs.json, count2022big.json) and what the counting script printed:
--   counts2022.txt         a login with SELECT on the tables and VIEW DEFINITION on the database, as the docs ask for
--   counts2022select.txt   the same login with SELECT only
--   counts2022changed.txt  after the export: a column added, one renamed, one of another type, a table dropped, a column denied
--   counts2022cs.txt       the second database, with a case-sensitive collation
--   counts2022erp.txt      ../dbexp1/sqlserver2022.sql, schema sales
--   counts2022big.txt      five generated tables, 16.2 million rows; stopped by -t 1 where it says Timeout expired
-- Throwaway server only; the login counter must exist: sqlcmd -S <server> -E -b -I -f 65001 -i count2022.sql
-- Planted, and what the count must say:
--   orders.customer_id       WITH NOCHECK, 7 orphans of 500 rows with a value (20 more have none)
--   order_lines              a two-column key and a trusted link: both hold, 1 500 rows
--   shipments                WITH NOCHECK on two columns: 3 orphans of 190; 10 rows miss one of the two values
--   payments                 no declared key: payment_id has 5 repeated rows and 2 without a value, of 300
--   suppliers                UNIQUE that allows NULL: SQL Server lets one row without a value in, 1 of 40
--   articles                 A1, a1 and 'A1  ' are one value to SQL Server, '' and '  ' too (3 repeated), É4 and E4 are two; 1 NULL
--   prices                   finds its article whatever the case and the trailing spaces; X9 and ' A1' (a leading space) do not: 2 of 9
--   offices                  a trusted text link whose values differ in case and trailing spaces: holds
--   invoices -> currencies   two collations: SQL Server refuses to compare them (error 468)
--   contacts                 masked columns: the count is of the real values, 3 repeated and 1 NULL of 50
--   notes                    row-level security shows the login 10 of 30 rows, without an error: its key and link must not be counted
--   secrets                  SELECT denied: error 229
--   returns                  empty
--   case-sensitive database  A1 and a1 are two articles; the price of b2 finds none, 'B2 ' does: 1 of 4
CREATE DATABASE alpha_ab COLLATE SQL_Latin1_General_CP1_CI_AS;
GO
CREATE DATABASE alpha_abcs COLLATE Latin1_General_100_CS_AS;
GO
USE alpha_ab;
GO
CREATE SCHEMA shop;
GO
CREATE TABLE shop.customers (customer_id bigint NOT NULL PRIMARY KEY, name nvarchar(100) NOT NULL, country char(2));
CREATE TABLE shop.orders (order_id bigint NOT NULL PRIMARY KEY, customer_id bigint NULL, ordered_on date);
CREATE TABLE shop.order_lines (order_id bigint NOT NULL REFERENCES shop.orders, line_no int NOT NULL, amount decimal(18,2), PRIMARY KEY (order_id, line_no));
CREATE TABLE shop.shipments (shipment_id int NOT NULL PRIMARY KEY, order_id bigint NULL, line_no int NULL);
CREATE TABLE shop.payments (payment_id int NULL, order_id bigint NULL REFERENCES shop.orders, amount decimal(18,2));
CREATE TABLE shop.suppliers (supplier_code varchar(20) NULL CONSTRAINT UQ_suppliers UNIQUE, name nvarchar(100));
CREATE TABLE shop.employees (employee_id int NOT NULL PRIMARY KEY, manager_id int NULL REFERENCES shop.employees);
CREATE TABLE shop.[Kund's [x]] Rader] ([Rad Id] int NOT NULL PRIMARY KEY, [Kund Nr] bigint NULL REFERENCES shop.customers, [Größe] decimal(5,1));
CREATE TABLE shop.articles (article_code nvarchar(20) NULL, name nvarchar(50));
CREATE TABLE shop.prices (price_id int NOT NULL PRIMARY KEY, article_code nvarchar(20) NULL);
CREATE TABLE shop.regions (region_code varchar(10) NOT NULL PRIMARY KEY, name nvarchar(50));
CREATE TABLE shop.offices (office_id int NOT NULL PRIMARY KEY, region_code varchar(10) NULL REFERENCES shop.regions);
CREATE TABLE shop.currencies (currency_code varchar(10) COLLATE Latin1_General_100_BIN2 NOT NULL PRIMARY KEY, name nvarchar(50));
CREATE TABLE shop.invoices (invoice_id int NOT NULL PRIMARY KEY, currency_code varchar(10) COLLATE SQL_Latin1_General_CP1_CI_AS NULL);
CREATE TABLE shop.contacts (contact_no int MASKED WITH (FUNCTION = 'default()') NULL, email nvarchar(100) MASKED WITH (FUNCTION = 'email()') NULL);
CREATE TABLE shop.calls (call_id int NOT NULL PRIMARY KEY, contact_no int NULL);
CREATE TABLE shop.returns (return_id int NOT NULL PRIMARY KEY, reason nvarchar(20));
CREATE TABLE shop.notes (note_id int NOT NULL PRIMARY KEY, customer_id bigint REFERENCES shop.customers, txt nvarchar(100));
CREATE TABLE shop.secrets (secret_id int NOT NULL PRIMARY KEY, txt nvarchar(100));
GO
INSERT shop.customers SELECT value, CONCAT('Customer ', value), 'SE' FROM GENERATE_SERIES(1, 100);
INSERT shop.orders SELECT value, CASE WHEN value <= 20 THEN NULL WHEN value <= 27 THEN 9000 + value ELSE 1 + value % 100 END, DATEADD(day, value % 300, '2026-01-01') FROM GENERATE_SERIES(1, 520);
INSERT shop.order_lines SELECT i.value, l.value, 100 * l.value FROM GENERATE_SERIES(1, 500) i CROSS JOIN GENERATE_SERIES(1, 3) l;
INSERT shop.shipments SELECT value, IIF(value <= 5, NULL, value), CASE WHEN value BETWEEN 6 AND 10 THEN NULL WHEN value BETWEEN 11 AND 13 THEN 9 ELSE 1 + value % 3 END FROM GENERATE_SERIES(1, 200);
INSERT shop.payments SELECT CASE WHEN value <= 2 THEN NULL WHEN value <= 7 THEN 100 ELSE value END, value, 10 FROM GENERATE_SERIES(1, 300);
INSERT shop.suppliers SELECT IIF(value = 1, NULL, CONCAT('S-', value)), CONCAT('Supplier ', value) FROM GENERATE_SERIES(1, 40);
INSERT shop.employees SELECT value, IIF(value > 1, value / 2, NULL) FROM GENERATE_SERIES(1, 60);
INSERT shop.[Kund's [x]] Rader] SELECT value, 1 + value % 100, 1.5 FROM GENERATE_SERIES(1, 80);
INSERT shop.articles VALUES (N'A1', N'1'), (N'a1', N'case'), (N'A1  ', N'trailing spaces'), (N'B2', N'2'), (N'C3', N'3'), (N'É4', N'4'), (N'E4', N'accent'), (N'', N'empty'), (N'  ', N'spaces'), (NULL, N'none');
INSERT shop.prices VALUES (1, N'a1'), (2, N'A1 '), (3, N'b2'), (4, N'C3'), (5, N'c3   '), (6, N'e4'), (7, N' '), (8, N'X9'), (9, N' A1'), (10, NULL);
INSERT shop.regions VALUES ('NORTH', N'n'), ('South', N's'), ('EAST ', N'e');
INSERT shop.offices VALUES (1, 'north'), (2, 'NORTH  '), (3, 'SOUTH'), (4, 'East'), (5, NULL);
INSERT shop.currencies VALUES ('SEK', N's'), ('sek', N's2'), ('EUR', N'e');
INSERT shop.invoices VALUES (1, 'SEK'), (2, 'EUR'), (3, 'eur');
INSERT shop.contacts SELECT CASE WHEN value = 1 THEN NULL WHEN value <= 4 THEN 50 ELSE value END, CONCAT('c', value, '@example.com') FROM GENERATE_SERIES(1, 50);
INSERT shop.calls SELECT value, IIF(value <= 2, 777, 10 + value % 20) FROM GENERATE_SERIES(1, 30);
INSERT shop.notes SELECT value, 1 + value % 100, 'note' FROM GENERATE_SERIES(1, 30);
INSERT shop.secrets SELECT value, 'x' FROM GENERATE_SERIES(1, 5);
GO
ALTER TABLE shop.orders WITH NOCHECK ADD CONSTRAINT FK_orders_customers FOREIGN KEY (customer_id) REFERENCES shop.customers;
ALTER TABLE shop.shipments WITH NOCHECK ADD CONSTRAINT FK_shipments_lines FOREIGN KEY (order_id, line_no) REFERENCES shop.order_lines (order_id, line_no);
GO
CREATE FUNCTION shop.few (@id int) RETURNS TABLE WITH SCHEMABINDING AS RETURN SELECT 1 AS ok WHERE @id <= 10;
GO
CREATE SECURITY POLICY shop.few_notes ADD FILTER PREDICATE shop.few(note_id) ON shop.notes WITH (STATE = ON);
GO
CREATE USER counter FOR LOGIN counter;
GRANT SELECT ON SCHEMA::shop TO counter; GRANT VIEW DEFINITION TO counter;
DENY SELECT ON shop.secrets TO counter;
GO
USE alpha_abcs;
GO
CREATE SCHEMA shop;
GO
CREATE TABLE shop.articles (article_code nvarchar(20) NOT NULL PRIMARY KEY, name nvarchar(50));
CREATE TABLE shop.prices (price_id int NOT NULL PRIMARY KEY, article_code nvarchar(20) NULL);
CREATE TABLE shop.orders (order_id int NOT NULL PRIMARY KEY, note nvarchar(20));
CREATE TABLE shop.Orders (OrderNo int NOT NULL PRIMARY KEY, Total decimal(9,2), total int);
CREATE TABLE shop.lines (line_id int NOT NULL PRIMARY KEY, order_id int REFERENCES shop.orders);
INSERT shop.articles VALUES (N'A1', N'1'), (N'a1', N'case'), (N'B2', N'2');
INSERT shop.prices VALUES (1, N'A1'), (2, N'a1'), (3, N'B2 '), (4, N'b2'), (5, NULL);
INSERT shop.orders SELECT value, N'n' FROM GENERATE_SERIES(1, 10);
INSERT shop.Orders SELECT value, 1, 1 FROM GENERATE_SERIES(1, 3);
INSERT shop.lines SELECT value, 1 + value % 10 FROM GENERATE_SERIES(1, 25);
GO
ALTER TABLE shop.prices WITH NOCHECK ADD CONSTRAINT FK_prices_articles FOREIGN KEY (article_code) REFERENCES shop.articles;
GO
CREATE USER counter FOR LOGIN counter;
GRANT SELECT ON SCHEMA::shop TO counter; GRANT VIEW DEFINITION TO counter;
GO
