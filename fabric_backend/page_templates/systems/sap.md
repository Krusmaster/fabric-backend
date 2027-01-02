---
name: SAP S/4HANA or SAP ECC
menu: SAP
kind: erp
repo: SAP.md
options: Mirroring through SAP Datasphere (I4); Copy job with SAP Table or SAP HANA (I5); Dataflow Gen2 (SAP HANA, SAP BW)
keys: `KNA1`: `MANDT` + `KUNNR`; `VBAK`: `MANDT` + `VBELN`; the pack has the rest
across: Shared customer; Customer 360 and Quote to cash; products and suppliers
switch: –
route: Mirroring through SAP Datasphere, or a Copy job
lands: a mirrored database, or tables in a lakehouse
---
SAP's tables have German abbreviations for names and a client number first in every key, so a tool that reads names alone
finds little in them. {{PRODUCT}} has a pack for them: it knows `VBAK` as the order header, what `VBAP` hangs on, and which
sums go wrong when the two are joined.

#### The way into Fabric

- **Mirroring through SAP Datasphere** (rule I4) covers S/4HANA, ECC and BW. It needs SAP Datasphere with Premium Outbound
  Integration, so ask for that first: [Learn, mirroring for SAP](https://learn.microsoft.com/en-us/fabric/mirroring/sap).
- **Copy job or pipeline** (I5) reads through the SAP Table connector (application or message server), SAP HANA or SAP BW
  Open Hub: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). This is what the card proposes until you say you have Datasphere.
- **Dataflow Gen2** has connectors for SAP HANA and for SAP BW's application and message servers: [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **A gateway.** An SAP system on premises is reached through [an on-premises data gateway](https://learn.microsoft.com/en-us/fabric/data-factory/data-source-management).
- **Your licence.** Which of these ways SAP's terms allow for your licence is for you and SAP to settle, and so are the
  authorisations an extract user needs.

The films, the routes and what to ask for are on [SAP on Fabric](/docs/concepts/sap-on-fabric).

#### Keys to expect

- Customer `KNA1`: `MANDT` + `KUNNR`. Material `MARA`: `MANDT` + `MATNR`. Supplier `LFA1`: `MANDT` + `LIFNR`.
- Order `VBAK`: `MANDT` + `VBELN`, and its items `VBAP`: `MANDT` + `VBELN` + `POSNR`.
- Accounting document `BKPF`: `MANDT` + `BUKRS` + `BELNR` + `GJAHR`. The number starts again each year in each company code,
  so all four columns are needed.
- The client column has other names in some tables: `CLIENT` in the address and business master tables (`ADRC`, `BUT000`), and
  `RCLNT` in `ACDOCA`.
- With the modules for stock, warehouse and production on (see below): a goods movement `MSEG`: `MANDT` + `MBLNR` + `MJAHR` +
  `ZEILE`, where the document number starts again each year; stock per storage location `MARD`: `MANDT` + `MATNR` + `WERKS` +
  `LGORT`; a warehouse task in SAP EWM `/SCWM/ORDIM_C`: `MANDT` + `LGNUM` + `TANUM` + `TAPOS`; a production order `AFKO`:
  `MANDT` + `AUFNR`.

#### What {{PRODUCT}} knows

The SAP pack holds the keys and links for order to cash, procure to pay, finance, pricing, addresses and the business
master, plus SAP's released CDS views (`I_SalesDocument` and its relatives) and CSN files. It needs no switch. Every table, key
and link is listed on [SAP on Fabric](/docs/concepts/sap-on-fabric), and [the SAP source page](/sources/sap) shows what it
reads from each. For rules that live in SAP's configuration and not in its tables, see
[SAP business rules](/docs/concepts/sap-business-rules).

Three more modules cover what happens to the goods: stock and goods movements (`MKPF` and `MSEG`, or `MATDOC` in
SAP S/4HANA), the warehouse in SAP Extended Warehouse Management (tables such as `/SCWM/ORDIM_C`, also when they were landed
as `SCWM_ORDIM_C`), and production orders (`AFKO`, `RESB`, `AFRU`). They are behind the operator switch
`KRUSGRAPH_SAP_MODULES`, which is off by default. What the tables are, their keys, their traps and the questions they answer
are on [inventory, warehouse and production](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MODULES.md).

The same switch adds the order master and plant maintenance. `AUFK` is one table for production, maintenance, internal
and network orders, and the order category says which; the operations are in `AFVC` and `AFVV`, the work centre in
`CRHD`. Maintenance notifications with a breakdown's start and end are in `QMEL` and `QMIH`, maintenance orders in
`AFIH`, equipment in `EQUI` and the places it has been in `EQUZ`. These carry questions such as which orders are late
and at which operation, and which machine stops most and for how long. No key leads from a stopped machine to the
production orders on it; that link goes through the machine and the time, and a person confirms it first
([production and maintenance](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MODULES.md#deeper-production-and-maintenance)).

The same switch adds four more areas. The **classic warehouse** of SAP ERP (Warehouse Management, the older relative of
EWM): transfer orders and the stock in each bin. **Shipments and handling units**: which deliveries went on which trip,
and what was packed on which pallet. **Quality and batches**: inspection lots and the batch master, so a blocked batch
can be followed to the customers who received it. **Internal postings and credit**: the controlling lines
of SAP ERP, and the credit limit and exposure of SAP Credit Management. Each table, key and link names
the public SAP page it was read from, and `validate_plan` counts them in your own rows
([classic warehouse, shipments, quality and credit](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MODULES-MORE.md)).

Three more areas come with it. **Projects**: the project and its work breakdown structure, with the orders and networks
below it, to ask which project has passed its planned finish and what has been booked on it. **Purchase requisitions**:
what has been asked for and is not yet ordered, counted as a quantity and without the items that were deleted or given
up. **Foreign trade data** of SAP ERP: which shipments abroad lack a commodity code or a statistical value. Time sheets
and the people who work on a project are not read
([projects, purchase requisitions and foreign trade](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MODULES-MORE.md#projects)).

Employee data, exchange rates and budgets are not in the pack.

#### Traps

- **The header total repeats on the items.** `VBAK.NETWR` is the whole order and `VBAP.NETWR` one item. Join them and sum the
  header, and each order counts once per item.
- **A join without the client mixes clients.** One database can hold several, so `VBELN` alone can pair one client's order
  with another's item. The pack keeps `MANDT` in every join.
- **Leading zeros.** `VBELN` is stored as `0000012345`. A system that keeps 12345 as a whole number finds nothing until one
  side is padded or stripped.
- **"The customer" is a choice.** `VBAK.KUNNR` is the sold-to party. The ship-to party and the payer are rows of `VBPA`, so
  revenue per customer depends on which one you mean.
- **Currency differs by document.** `NETWR` is in `WAERK`. A sum over documents in two currencies is not a number.
- **A goods movement has no sign.** `MSEG.MENGE` is always positive, and `SHKZG` says whether the line adds to stock (`S`) or
  takes from it (`H`). A plain sum adds the issues to the receipts, and a reversal is one more line, not a deleted one.
- **Stock is a level.** `MARD.LABST` is what is there now. Movements can be added over time; a level cannot.
- **Warehouse times are UTC.** The time stamps of an EWM warehouse task are stored in UTC, so picks per hour of day are
  shifted until they are moved to the warehouse's time zone. Open and confirmed tasks are two tables.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. What SAP's tables carry: orders, deliveries,
invoices, open items, the general ledger, purchase orders and supplier invoices.

With other systems, once a person has accepted the customer links:

- **One customer.** `KNA1` is matched with the customers of your other systems, and the SAP orders (`VBAK`) follow it.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: billing documents (`VBRK`) are the invoiced side.
- **Products and suppliers**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `MARA` and `LFA1`.

#### A first step

The package has a small SAP-shaped sample with errors planted in it. [Install the command](/local) and run:

```bash
krusgraph plan --sample sap --human
```

It counts every key and link and shows which do not hold:

```text
…
NEEDS A LOOK: 17 of 17 keys unique, 32 of 34 relationships hold without orphans
…
  key sap_vbak(MANDT, VBELN): unique in all 3 rows
  key sap_vbap(MANDT, VBELN, POSNR): unique in all 6 rows
…
  sap_vbap.MANDT+VBELN -> sap_vbak: 1 of 6 rows (16.7%) point at nothing
…
```

One order item has no order. That is the kind of row a join drops without a word. The same sample is worked through table by
table in [the worked example on SAP tables](/docs/concepts/sap-worked-example).

#### Sources

- Microsoft Learn: [mirroring for SAP](https://learn.microsoft.com/en-us/fabric/mirroring/sap) and [data source management](https://learn.microsoft.com/en-us/fabric/data-factory/data-source-management), read
  22 December 2026; [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- The pack cites a public page per table and link: [the SAP pack](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP.md), [CDS views](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-CDS.md),
  [CSN](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-CSN.md), [mirroring](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MIRRORING.md),
  [inventory, warehouse and production](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SAP-MODULES.md).
- {{PRODUCT}} is independent and not affiliated with SAP.
