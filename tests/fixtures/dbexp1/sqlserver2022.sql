-- Round DBRUN2 (27 December 2026): the synthetic schema the SQL Server export script was run against, SQL Server 2022
-- (16.0.4335.5, Developer Edition on Linux, container image). Every name is invented (Alpha AB). Not run by the tests:
-- sqlserver2022.json and sqlserver2022cs.json are what the script printed. Throwaway server only.
--   sqlcmd -S <server> -E -b -i sqlserver2022.sql
SET NOCOUNT ON;
CREATE DATABASE alpha_erp;
GO
ALTER DATABASE alpha_erp ADD FILEGROUP mem CONTAINS MEMORY_OPTIMIZED_DATA;
ALTER DATABASE alpha_erp ADD FILE (NAME = 'mem', FILENAME = '/var/opt/mssql/data/alpha_mem') TO FILEGROUP mem;
GO
USE alpha_erp;
GO
SET ANSI_NULLS, QUOTED_IDENTIFIER, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL ON; SET NUMERIC_ROUNDABORT OFF;
GO
CREATE SCHEMA sales;
GO
CREATE SCHEMA hr;
GO
CREATE SCHEMA [Försäljning];
GO
CREATE TYPE sales.CountryCode FROM char(2) NOT NULL;
CREATE TYPE sales.OrgNo FROM nvarchar(20) NULL;
CREATE SEQUENCE sales.OrderSeq START WITH 1;
GO
CREATE TABLE sales.Customers (CustomerId int IDENTITY CONSTRAINT PK_Customers PRIMARY KEY, Name nvarchar(100) NOT NULL, Country sales.CountryCode,
  OrgNo sales.OrgNo CONSTRAINT UQ_Customers_OrgNo UNIQUE, ValidFrom datetime2(3) GENERATED ALWAYS AS ROW START NOT NULL,
  ValidTo datetime2(3) GENERATED ALWAYS AS ROW END NOT NULL, PERIOD FOR SYSTEM_TIME (ValidFrom, ValidTo))
  WITH (SYSTEM_VERSIONING = ON (HISTORY_TABLE = sales.CustomersHistory));
CREATE TABLE sales.Products (ProductId int NOT NULL CONSTRAINT PK_Products PRIMARY KEY NONCLUSTERED, ProductCode varchar(20) NOT NULL, Ean varchar(13) NULL,
  Price money NULL, Weight float NULL, Active bit NOT NULL DEFAULT 1, Spec xml NULL, Place geography NULL, Node hierarchyid NULL, Anything sql_variant NULL, Rv rowversion);
CREATE UNIQUE INDEX UX_Products_Code ON sales.Products (ProductCode) INCLUDE (Price);
CREATE UNIQUE INDEX UX_Products_Ean ON sales.Products (Ean) WHERE Ean IS NOT NULL;
CREATE TABLE sales.Warehouses (WarehouseId int NOT NULL CONSTRAINT PK_Warehouses PRIMARY KEY, SiteCode varchar(10) NOT NULL CONSTRAINT UQ_Warehouses_Site UNIQUE, Name nvarchar(50));
CREATE TABLE sales.Orders (OrderId int NOT NULL CONSTRAINT PK_Orders PRIMARY KEY, CustomerId int NOT NULL CONSTRAINT FK_Orders_Customers REFERENCES sales.Customers,
  ShipSite varchar(10) NULL CONSTRAINT FK_Orders_Site REFERENCES sales.Warehouses (SiteCode), OrderedAt datetime2(7) NOT NULL, PromisedAt datetimeoffset(7) NULL,
  CutOff time(7) NULL, Notes nvarchar(max) NULL);
CREATE TABLE sales.OrderLines (OrderId int NOT NULL, [LineNo] int NOT NULL, ProductId int NOT NULL, Qty decimal(12,3) NOT NULL, UnitPrice decimal(18,2) NOT NULL,
  Amount AS (Qty * UnitPrice) PERSISTED, AmountText AS (CONVERT(varchar(40), Qty * UnitPrice)), CONSTRAINT PK_OrderLines PRIMARY KEY (OrderId, [LineNo]));
CREATE TABLE sales.Shipments (ShipmentId int NOT NULL CONSTRAINT PK_Shipments PRIMARY KEY, [LineNo] int NOT NULL, OrderId int NOT NULL,
  CONSTRAINT FK_Shipments_Lines FOREIGN KEY (OrderId, [LineNo]) REFERENCES sales.OrderLines (OrderId, [LineNo]));
CREATE TABLE sales.Payments (PaymentId int NULL, OrderId int NULL, Amount decimal(18,2) NULL, PaidAt smalldatetime NULL);          -- a heap, no key
CREATE TABLE sales.PaymentsArchive (PaymentId int NOT NULL, Amount decimal(18,2), INDEX CCI CLUSTERED COLUMNSTORE);
CREATE TABLE sales.Stock (StockId int NOT NULL CONSTRAINT PK_Stock PRIMARY KEY, WarehouseId int NOT NULL, Qty int NOT NULL, INDEX NCCI NONCLUSTERED COLUMNSTORE (WarehouseId, Qty));
CREATE TABLE sales.Sessions (SessionId int NOT NULL CONSTRAINT PK_Sessions PRIMARY KEY NONCLUSTERED HASH WITH (BUCKET_COUNT = 1024), Data nvarchar(200))
  WITH (MEMORY_OPTIMIZED = ON, DURABILITY = SCHEMA_AND_DATA);
CREATE TABLE sales.EmptyTable (EmptyId int NOT NULL CONSTRAINT PK_EmptyTable PRIMARY KEY, Txt text NULL);
GO
CREATE PARTITION FUNCTION pfDay (date) AS RANGE RIGHT FOR VALUES ('2026-01-01');
CREATE PARTITION SCHEME psDay AS PARTITION pfDay ALL TO ([PRIMARY]);
GO
CREATE TABLE sales.Events (EventId int NOT NULL, Day date NOT NULL, CustomerId int NULL, CONSTRAINT PK_Events PRIMARY KEY (EventId, Day)) ON psDay (Day);
CREATE TABLE hr.Employees (EmpId int NOT NULL PRIMARY KEY, ManagerId int NULL REFERENCES hr.Employees, SiteCode varchar(10) NULL REFERENCES sales.Warehouses (SiteCode));
CREATE TABLE [Försäljning].[Order Rader] ([Rad]]Id] int NOT NULL CONSTRAINT [PK rader] PRIMARY KEY, [Artikel "Nr"] nvarchar(30), [Größe] decimal(5,1), [日付] date);
CREATE TABLE [Försäljning].Kopplade (Id int NOT NULL PRIMARY KEY, Rad int NULL REFERENCES [Försäljning].[Order Rader]);
CREATE TABLE dbo.Settings (SettingId int NOT NULL PRIMARY KEY, Value nvarchar(50));
CREATE SYNONYM sales.OldOrders FOR sales.Orders;
GO
CREATE VIEW sales.vOpenOrders AS SELECT o.OrderId, c.Name FROM sales.Orders o JOIN sales.Customers c ON c.CustomerId = o.CustomerId;
GO
CREATE VIEW sales.vProductSales WITH SCHEMABINDING AS SELECT ProductId, SUM(ISNULL(Qty, 0)) AS Qty, COUNT_BIG(*) AS N FROM sales.OrderLines GROUP BY ProductId;
GO
CREATE UNIQUE CLUSTERED INDEX UX_vProductSales ON sales.vProductSales (ProductId);
GO
INSERT sales.Customers (Name, Country, OrgNo) SELECT CONCAT('Alpha AB ', value), 'SE', CONCAT('SE', value) FROM GENERATE_SERIES(1, 100);
UPDATE sales.Customers SET Name = Name + N' å' WHERE CustomerId <= 10;
INSERT sales.Products (ProductId, ProductCode, Ean, Price, Weight) SELECT value, CONCAT('P', value), IIF(value % 2 = 0, CONCAT('E', value), NULL), value * 1.5, 0.5 FROM GENERATE_SERIES(1, 50);
INSERT sales.Warehouses SELECT value, CONCAT('W', value), 'Site' FROM GENERATE_SERIES(1, 3);
INSERT sales.Orders SELECT value, 1 + value % 100, 'W1', '2026-01-01', NULL, NULL, NULL FROM GENERATE_SERIES(1, 1000);
INSERT sales.OrderLines (OrderId, [LineNo], ProductId, Qty, UnitPrice) SELECT o.value, l.value, 1 + (o.value + l.value) % 50, 2, 10 FROM GENERATE_SERIES(1, 1000) o CROSS JOIN GENERATE_SERIES(1, 2) l;
INSERT sales.Shipments SELECT value, 1, value FROM GENERATE_SERIES(1, 200);
INSERT sales.Payments SELECT value, value, 20, '2026-01-02' FROM GENERATE_SERIES(1, 300);
INSERT sales.Payments VALUES (999, 555555, 1, NULL);
INSERT sales.PaymentsArchive SELECT value, 1 FROM GENERATE_SERIES(1, 60);
INSERT sales.Stock SELECT value, 1 + value % 3, 5 FROM GENERATE_SERIES(1, 30);
INSERT sales.Sessions SELECT value, 'x' FROM GENERATE_SERIES(1, 40);
INSERT sales.Events SELECT value, IIF(value <= 400, '2025-06-01', '2026-06-01'), 1 FROM GENERATE_SERIES(1, 1000);
GO
-- the states of a foreign key: added over an orphan (not trusted), disabled, enabled again without and with a check
ALTER TABLE sales.Payments WITH NOCHECK ADD CONSTRAINT FK_Payments_Orders FOREIGN KEY (OrderId) REFERENCES sales.Orders;
ALTER TABLE sales.OrderLines ADD CONSTRAINT FK_Lines_Orders FOREIGN KEY (OrderId) REFERENCES sales.Orders, CONSTRAINT FK_Lines_Products FOREIGN KEY (ProductId) REFERENCES sales.Products;
ALTER TABLE sales.OrderLines NOCHECK CONSTRAINT FK_Lines_Products;
ALTER TABLE sales.Stock ADD CONSTRAINT FK_Stock_Warehouses FOREIGN KEY (WarehouseId) REFERENCES sales.Warehouses;
ALTER TABLE sales.Stock NOCHECK CONSTRAINT FK_Stock_Warehouses;
ALTER TABLE sales.Stock CHECK CONSTRAINT FK_Stock_Warehouses;                                        -- enabled, still not trusted
ALTER TABLE sales.Events ADD CONSTRAINT FK_Events_Customers FOREIGN KEY (CustomerId) REFERENCES sales.Customers;
ALTER TABLE sales.Events NOCHECK CONSTRAINT FK_Events_Customers;
ALTER TABLE sales.Events WITH CHECK CHECK CONSTRAINT FK_Events_Customers;                            -- checked again: trusted
CREATE UNIQUE INDEX UX_Stock_Off ON sales.Stock (StockId, WarehouseId);
ALTER INDEX UX_Stock_Off ON sales.Stock DISABLE;
GO
CREATE USER catalog_only WITHOUT LOGIN;
CREATE USER two_tables WITHOUT LOGIN;   GRANT SELECT ON sales.Orders TO two_tables; GRANT SELECT ON sales.Payments TO two_tables;
CREATE USER one_column WITHOUT LOGIN;   GRANT SELECT ON sales.Orders (OrderId) TO one_column;
CREATE USER see_all WITHOUT LOGIN;      GRANT VIEW DEFINITION TO see_all;
GO
CREATE DATABASE alpha_cs COLLATE Latin1_General_100_CS_AS;
GO
USE alpha_cs;
GO
CREATE SCHEMA sales;
GO
CREATE SCHEMA Sales;
GO
CREATE TABLE sales.orders (order_id int NOT NULL PRIMARY KEY, note nvarchar(20));
CREATE TABLE sales.Orders (OrderNo int NOT NULL PRIMARY KEY, Total decimal(9,2), total int);
CREATE TABLE sales.lines (line_id int NOT NULL PRIMARY KEY, order_id int REFERENCES sales.orders, OrderNo int REFERENCES sales.Orders);
CREATE TABLE Sales.orders (id int NOT NULL PRIMARY KEY);
GO
