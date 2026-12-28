<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/oracle-ebs.md: edit that file -->
# Oracle E-Business Suite

In Oracle E-Business Suite the customer is two rows: the party, which is the company, and the account, which is what you sell
to. One party can have several accounts. Whether a report counts parties or accounts changes the answer to "how many
customers do we have?".

**Kind:** Business systems. **Keys:** `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID`; the number people know is `ACCOUNT_NUMBER`. **Switch:** –.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/oracle-ebs](https://krusgraph.com/docs/systems/oracle-ebs).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Oracle E-Business Suite"] --> P["Mirroring for Oracle, or a Copy job"]
  P --> L["OneLake: a mirrored database, or tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Mirroring for Oracle** reads the suite's database through a gateway, with LogMiner: [the mirroring
  overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview). The conditions (ARCHIVELOG mode, supplemental logging, column types, names under 30
  characters) are on [the Oracle Database page](ORACLE.md).
- **Copy job or pipeline**, and **Dataflow Gen2**, have the Oracle database connector: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **Ask first.** What Oracle and your support agreement allow on the suite's own database was not read here.

## Keys to expect

- Party `HZ_PARTIES`: `PARTY_ID`. Account `HZ_CUST_ACCOUNTS`: `CUST_ACCOUNT_ID`, with `PARTY_ID` as the way to the name.
- Order `OE_ORDER_HEADERS_ALL`: `HEADER_ID`. The customer is `SOLD_TO_ORG_ID`, which holds a `CUST_ACCOUNT_ID` despite its name.
- Order line `OE_ORDER_LINES_ALL`: `LINE_ID`, with `HEADER_ID`.
- `_ALL` in a name means every operating unit's rows are in the table; `ORG_ID` says which.

## What Krusgraph knows

`HZ_CUST_ACCOUNTS`, with the name from `HZ_PARTIES`, is a customer master in the match across systems, and the orders follow it.
It needs no switch. There is no pack and no source card, so in a plan the general rules run and you give the rest.

## Traps

- **Parties are not accounts.** Joining orders to parties through the account is right; counting accounts as customers counts a
  company once per account.
- **`SOLD_TO_ORG_ID` is not an organisation.** No rule on names finds that link, and a guess at `ORG_ID` would be wrong.
- **The order header has no amount.** It is quantity times unit price, summed over the lines.
- **Several operating units in one table.** A total over `_ALL` tables without `ORG_ID` is the total of all of them.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) once the plan is checked.

With other systems, once a person has accepted the customer links:

- **One customer**: the account, matched on `ACCOUNT_NUMBER`, with its orders.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: the orders, with the amount summed from the lines.

## A first step

Bravo Ltd is one party with two accounts. Save the four files:

`data/HZ_PARTIES.csv`:

```csv data/HZ_PARTIES.csv
PARTY_ID,PARTY_NAME
501,Alpha AB
502,Bravo Ltd
```

`data/HZ_CUST_ACCOUNTS.csv`:

```csv data/HZ_CUST_ACCOUNTS.csv
CUST_ACCOUNT_ID,PARTY_ID,ACCOUNT_NUMBER
8001,501,1001
8002,502,1002
8003,502,1003
```

`data/OE_ORDER_HEADERS_ALL.csv`:

```csv data/OE_ORDER_HEADERS_ALL.csv
HEADER_ID,ORDER_NUMBER,SOLD_TO_ORG_ID,ORG_ID
61,1,8001,204
62,2,8002,204
63,1,8003,205
```

`data/OE_ORDER_LINES_ALL.csv`:

```csv data/OE_ORDER_LINES_ALL.csv
LINE_ID,HEADER_ID,ORDERED_QUANTITY,UNIT_SELLING_PRICE
1,61,2,125
2,61,1,100
3,62,5,100
4,63,1,750
```

[Install the command](https://krusgraph.com/local) and ask what the names alone give:

```bash
krusgraph relationships --folder data --human
```

```text
source: 4 table(s) from data (schema data, 4 tables)
4 tables, 1 with keys, 1 relationships
  key HZ_PARTIES(PARTY_ID)  [K2]
  HZ_CUST_ACCOUNTS.PARTY_ID -> HZ_PARTIES.PARTY_ID  [R2]
next: krusgraph plan with the same source checks these against the rows
```

The party is found and the rest is not. Give `plan_backend` the three keys and the link no name reveals:

```json plan_backend
{"keys": {"HZ_CUST_ACCOUNTS": ["CUST_ACCOUNT_ID"], "OE_ORDER_HEADERS_ALL": ["HEADER_ID"], "OE_ORDER_LINES_ALL": ["LINE_ID"]},
 "confirmed": [{"source": "OE_ORDER_HEADERS_ALL", "source_cols": ["SOLD_TO_ORG_ID"],
                "target": "HZ_CUST_ACCOUNTS", "target_cols": ["CUST_ACCOUNT_ID"]}]}
```

```text
4 tables, 4 with keys, 3 relationships
  key HZ_CUST_ACCOUNTS(CUST_ACCOUNT_ID)  [K1]
  key HZ_PARTIES(PARTY_ID)  [K2]
  key OE_ORDER_HEADERS_ALL(HEADER_ID)  [K1]
  key OE_ORDER_LINES_ALL(LINE_ID)  [K1]
  OE_ORDER_HEADERS_ALL.SOLD_TO_ORG_ID -> HZ_CUST_ACCOUNTS.CUST_ACCOUNT_ID  [confirmed]
  HZ_CUST_ACCOUNTS.PARTY_ID -> HZ_PARTIES.PARTY_ID  [R2]
  OE_ORDER_LINES_ALL.HEADER_ID -> OE_ORDER_HEADERS_ALL.HEADER_ID  [R2]
```

From line to order to account to party: the whole way to the company's name.

## Not read, not tried

- The table and column names were seen in search results of Oracle's documentation, not on an opened page, and are marked
  unverified.
- What Oracle allows on the suite's database, and whether every column type you need is mirrored, was not read.
- Not yet tried live.

## Sources

- Microsoft Learn: [the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview) and [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- In the repository: [the demo of several systems](../MULTI-SYSTEM-DEMO.md), with an E-Business Suite side.
- Krusgraph is independent and not affiliated with Oracle.
