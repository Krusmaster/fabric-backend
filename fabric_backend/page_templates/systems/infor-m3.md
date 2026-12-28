---
name: Infor M3
kind: erp
repo: INFOR-M3.md
options: No connector (L); the database underneath through SQL Server mirroring, ODBC or Db2; open mirroring
keys: `OCUSMA`: `CONO` + `CUNO`
across: Shared customer; Customer 360 and Quote to cash (orders); products and suppliers
switch: –
route: The database underneath, or open mirroring
lands: a mirrored database, or tables in a lakehouse
---
Infor M3 names its tables with six letters and its columns with four, and starts every key with the company, `CONO`. The
columns repeat from table to table, which is good news: give {{PRODUCT}} the keys, and the links follow.

#### The way into Fabric

- **No connector and no mirroring source** is named for Infor or M3 in [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **The database underneath**, for an M3 on premises: mirroring or a Copy job when it is SQL Server, the Db2 connector when it
  is Db2, or [ODBC](https://learn.microsoft.com/en-us/fabric/data-factory/connector-odbc-overview). Ask which one yours has; see
  [SQL Server](/docs/systems/sql-server) and [IBM Db2](/docs/systems/db2).
- **Open mirroring**: a tool or your own program writes change files into [a landing
  zone](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-landing-zone-format).
- **Infor's own data lake** was not read about, so nothing is said about it here.

#### Keys to expect

- Customer `OCUSMA`: `CONO` + `CUNO`. Supplier `CIDMAS`: `CONO` + `SUNO`. Item `MITMAS`: `CONO` + `ITNO`.
- Order `OOHEAD`: `CONO` + `ORNO`. Its lines, `OOLINE`: `CONO` + `ORNO` + `PONR`, and a suffix when lines are split.
- An extract can keep each table's two-letter prefix, so the same column is `OKCUNO` in `OCUSMA` and `OACUNO` in `OOHEAD`.

#### What {{PRODUCT}} knows

- **Masters**: `OCUSMA` (customers), `MITMAS` (items) and `CIDMAS` (suppliers) are read in the match across systems, and
  `OOHEAD` with `OOLINE` as orders. No switch is needed for the customers.
- **No pack and no source card.** A pack is designed, not built. In a plan the general rules run, and you give the keys.
- [The Infor M3 source page](/sources/m3) shows the match and the proposed pack.

#### Traps

- **A key without `CONO` mixes companies.** Customer `C0001` can exist in company 100 and in company 200.
- **The order header has no amount to rely on.** The customer's order value is summed from the lines.
- **Prefixed columns hide the links.** `OKCUNO` and `OACUNO` are the same field, and no rule on names sees it. Strip the prefix
  when you load, or give the links yourself.
- **Dates are whole numbers**, such as 20260105, and 0 means no date. Turn them into dates before a semantic model uses them.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) once the plan is checked.

With other systems, once a person has accepted the customer links:

- **One customer**: `OCUSMA`, with its orders.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: the orders, with the amount summed from the lines.
- **Products and suppliers**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `MITMAS` and `CIDMAS`.

#### A first step

Two companies, 100 and 200, with the same customer and order numbers. Save the three files:

```csv data/OCUSMA.csv
CONO,CUNO,CUNM
100,C0001,Alpha AB
100,C0002,Bravo AB
200,C0001,Charlie AS
```

```csv data/OOHEAD.csv
CONO,ORNO,CUNO,ORDT
100,5001,C0001,20260105
100,5002,C0001,20260107
100,5003,C0002,20260109
200,5001,C0001,20260111
```

```csv data/OOLINE.csv
CONO,ORNO,PONR,ITNO,LNAM
100,5001,1,A10,250
100,5001,2,A20,100
100,5002,1,A10,500
100,5003,1,A20,100
200,5001,1,A10,750
```

[Install the command](/local) and ask what the names alone give:

```bash
krusgraph relationships --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
3 tables, 0 with keys, 0 relationships
next: krusgraph plan with the same source checks these against the rows
```

Four-letter names say too little for a rule. Give `plan_backend` the three keys:

```json plan_backend
{"keys": {"OCUSMA": ["CONO", "CUNO"], "OOHEAD": ["CONO", "ORNO"], "OOLINE": ["CONO", "ORNO", "PONR"]}}
```

```text
3 tables, 3 with keys, 2 relationships
  key OCUSMA(CONO, CUNO)  [K1]
  key OOHEAD(CONO, ORNO)  [K1]
  key OOLINE(CONO, ORNO, PONR)  [K1]
  OOHEAD.CONO+CUNO -> OCUSMA.CONO+CUNO  [R3]
  OOLINE.CONO+ORNO -> OOHEAD.CONO+ORNO  [R3]
```

Both links came from the keys, company included.

#### Not read, not tried

- Most table and column names come from general knowledge of M3 and are marked unverified. Compare them with yours.
- Which databases M3 runs on, its API and its data lake were not read.
- Not yet tried live.

#### Sources

- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), [ODBC](https://learn.microsoft.com/en-us/fabric/data-factory/connector-odbc-overview) and [the landing zone
  format](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-landing-zone-format), read 21 December 2026.
- In the repository: [the design of an M3 pack](https://github.com/Krusmaster/fabric-backend/blob/main/docs/M3-PACK-DESIGN.md), with a source or "unverified" on each name.
- {{PRODUCT}} is independent and not affiliated with Infor.
