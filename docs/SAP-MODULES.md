# SAP inventory, warehouse (EWM) and production

The SAP pack knows sales, purchasing, finance, pricing and the business partner ([SAP.md](SAP.md)). Three more modules
cover what happens to the goods: stock and goods movements, the warehouse in SAP Extended Warehouse Management (EWM), and
production orders. They are behind the operator switch `KRUSGRAPH_SAP_MODULES`, which is off by default. With it off,
nothing on this page applies and every answer is as before.

This page is written for a person who knows the warehouse or the books, not the tables. Each part says what the tables
are, which keys to expect, what makes a total wrong, and which questions the tables can answer.

Krusgraph reads tables that are already in Microsoft Fabric. A pack is not a connector: it brings no data out of SAP.
Krusgraph is independent and not affiliated with SAP.

The same switch turns on four more modules, which have a page of their own: the classic warehouse (SAP ERP Warehouse
Management, the older relative of EWM), shipments and handling units, quality and batches, cost postings and credit
([SAP-MODULES-MORE.md](SAP-MODULES-MORE.md)).

- [Inventory: stock and goods movements](#inventory-stock-and-goods-movements)
- [Warehouse: SAP EWM](#warehouse-sap-ewm)
- [Production orders](#production-orders)
- [Turning it on, and the samples](#turning-it-on-and-the-samples)
- [Sources](#sources)

## Inventory: stock and goods movements

Every time goods come in, go out or move, SAP writes a **material document**. The stock you have is what all the
documents add up to. There are two kinds of table here, and they must not be mixed up: a table of *movements* (what
happened, which can be added over time) and a table of *levels* (how much there is now, which cannot).

```mermaid
flowchart LR
  E["Goods come in, go out or move"] --> D["Material document<br/>SAP ERP: MKPF and MSEG<br/>SAP S/4HANA: MATDOC"]
  D --> S["Stock level<br/>MARD per storage location<br/>MARC per plant"]
  M["Material MARA<br/>units MARM, value MBEW"] --- D
```

| Table | What it is | Key |
| --- | --- | --- |
| `MKPF` | A material document's header: its number, year and posting date (SAP ERP) | `MANDT`, `MBLNR`, `MJAHR` |
| `MSEG` | The document's lines, one per goods movement (SAP ERP) | `MANDT`, `MBLNR`, `MJAHR`, `ZEILE` |
| `MATDOC` | Header and lines in one table (SAP S/4HANA) | `MANDT`, `KEY1` to `KEY6` |
| `MARC` | A material in a plant | `MANDT`, `MATNR`, `WERKS` |
| `MARD` | A material in a storage location, with its stock | `MANDT`, `MATNR`, `WERKS`, `LGORT` |
| `MBEW` | A material's valuation | `MANDT`, `MATNR`, `BWKEY`, `BWTAR` |
| `MARM` | The units a material is handled in | `MANDT`, `MATNR`, `MEINH` |

A line belongs to its header by document number and year. From a line the pack links the material (`MARA`), the material
in its plant (`MARC`) and storage location (`MARD`), the plant (`T001W`), and, where the line carries them, the purchase
order item (`EKPO`), the delivery item (`LIPS`), the supplier (`LFA1`) and the customer (`KNA1`).

**SAP ERP and SAP S/4HANA differ here.** In SAP ERP a document is a row of `MKPF` and one or more rows of `MSEG`. In
SAP S/4HANA both are in `MATDOC`, where `MBLNR`, `MJAHR` and `ZEILE` are ordinary columns and the posting date `BUDAT` is
on every row. `MARC` and `MARD` still exist in SAP S/4HANA, but there they hold master data, and the stock SAP shows is
calculated from the documents at the moment the table is read in SAP. A copy of the table taken from the database may
therefore hold no stock.

### What makes a total wrong

- **A quantity has no sign.** `MENGE` is always positive. `SHKZG` says the direction: `S` adds to stock, `H` takes from
  it. A plain sum adds the issues to the receipts. In the sample below, material 1 moved 270 pieces by a plain sum; with
  the sign the answer is 90, which is the stock. `MATDOC` also has the quantity with its sign in a column of its own.
- **A reversal is one more line.** A movement posted by mistake is not deleted. Its reversal is a new line with a reversal
  movement type (102 reverses 101, 202 reverses 201). A count of lines counts both.
- **Stock is a level.** `MARD.LABST` is what is there now. Added over dates, or over a join that repeats the row, it
  means nothing: joined to its movement lines, the 50 pieces in one storage location of the sample become 290.
- **Two quantities, two units.** `MENGE` is in the material's base unit (`MEINS`). `ERFMG` is in the unit the movement
  was entered in (`ERFME`), which can be a box. A sum of `ERFMG` adds boxes to pieces.
- **`MATDOC` holds more than document lines.** `RECORD_TYPE` is `MDOC` for a line. Other values stand for migrated,
  archived or aged quantities. A count of rows is not a count of goods movements.
- **The date is on the header.** In SAP ERP the posting date is in `MKPF`. A line whose header did not come along has no
  date, and a count per week loses it.

With `KRUSGRAPH_ROW_CHECKS` on as well, `validate_plan` counts four of these in your rows (RC7 to RC10 in
[the table below](#turning-it-on-and-the-samples)).

### Questions these tables answer

- *Goods movements per week, per plant or per movement type*: count lines of `MSEG` by the header's `BUDAT` (or rows of
  `MATDOC` with `RECORD_TYPE = MDOC`), and say whether reversals count.
- *How much came in and went out of a material*: sum `MENGE` with the sign from `SHKZG`, in the base unit.
- *Stock per storage location now*: read `MARD`, one row per material and location. Do not add it over time.
- *Does the stock agree with the movements?* The signed sum of the lines should equal the level. Where it does not, lines
  are missing from the extract or the two were taken at different moments.

## Warehouse: SAP EWM

EWM runs the inside of a warehouse: which bin the goods are in, who moves what, and in which order. Its tables live in
SAP namespaces, so their names carry slashes: `/SCWM/ORDIM_C`. The work is described by four things.

- A **warehouse request** is the warehouse's copy of a delivery: what must be picked and shipped, or received and put away.
- A **warehouse task** is one move of goods from one bin to another.
- A **warehouse order** groups warehouse tasks into one package of work.
- A **storage bin** is a place in the warehouse.

```mermaid
flowchart LR
  L["Delivery in the ERP system<br/>LIKP"] --> R["Warehouse request<br/>/SCDL/DB_PROCH_O and its items<br/>own number DOCNO"]
  R --> O["Open warehouse tasks<br/>/SCWM/ORDIM_O"]
  O --> C["Confirmed warehouse tasks<br/>/SCWM/ORDIM_C"]
  W["Warehouse order<br/>/SCWM/WHO"] --- C
  B["Storage bins<br/>/SCWM/LAGP"] --- C
```

| Table | What it is | Key |
| --- | --- | --- |
| `/SCWM/ORDIM_O` | Warehouse tasks that are still open | `MANDT`, `LGNUM`, `TANUM`, `TAPOS` |
| `/SCWM/ORDIM_C` | Warehouse tasks that are confirmed (done) | `MANDT`, `LGNUM`, `TANUM`, `TAPOS` |
| `/SCWM/WHO` | Warehouse orders | `MANDT`, `LGNUM`, `WHO` |
| `/SCWM/LAGP` | Storage bins, with storage type, section and bin type | `MANDT`, `LGNUM`, `LGPLA` |
| `/SCDL/DB_PROCH_O`, `/SCDL/DB_PROCI_O` | Outbound delivery order (the warehouse request for goods going out): header and items | `MANDT`, `DOCID` and `MANDT`, `DOCID`, `ITEMID` |
| `/SCDL/DB_PROCH_I`, `/SCDL/DB_PROCI_I` | Inbound delivery: header and items | the same |
| `/SCDL/DB_DLVH_O`, `/SCDL/DB_DLVI_O` | Outbound delivery (the final delivery): header and items | the same |

`LGNUM` is the warehouse number, and it is in every key: task numbers start again in each warehouse. A confirmed task
links to its warehouse order (`WHO`), to its source bin (`VLPLA`) and its destination bin (`NLPLA`), and to the product
(`MATNR`). An item of a warehouse request links to its header by `DOCID`.

### Names with a slash

A lakehouse table cannot keep a slash in its name, so the tool that lands the data writes something else. Krusgraph
compares letters and digits only, so all of these are the same table to it:

| As landed | Read as |
| --- | --- |
| `/SCWM/ORDIM_C` | `/SCWM/ORDIM_C` |
| `SCWM_ORDIM_C`, `_SCWM_ORDIM_C`, `scwm__ordim_c` | `/SCWM/ORDIM_C` |
| `bronze.sap_scwm_ordim_c`, `P01_SCWM_ORDIM_C`, `scwm_ordim_c_800` | `/SCWM/ORDIM_C` |
| `ORDIM_C` (the namespace is gone) | not matched by name |

A table that lost its namespace is still read, by Krusgraph's general rules, as any table without a pack is.

### From the warehouse back to the delivery

A warehouse request has **two identities**. `DOCID` is a GUID, the technical key that joins a header to its items.
`DOCNO` is the number a person sees, and it comes from the warehouse's own number range. Neither is the delivery number
of the ERP system (`LIKP.VBELN`). EWM keeps that number as a *reference document* of the request (`REFDOCNO` in
`/SCDL/DB_REFDOC`, with the reference category for ERP).

So the way back to the delivery is: warehouse request, then its reference document, then the ERP delivery. The pack
does not make this link for you, and it does not link a task to its request. Joining `DOCNO` straight to the ERP delivery
number finds nothing, or the wrong delivery where the two number ranges overlap. If you need the hop, land
`/SCDL/DB_REFDOC`, and let `validate_plan` count the link you propose before you build on it.

The same holds for **stock and handling units**. `/SCWM/QUAN` describes each piece of stock but holds no quantity; the
quantity is in `/LIME/NQUAN`, found by two GUIDs (`GUID_STOCK`, `GUID_PARENT`), and `/SCWM/HUHDR` says whether the stock is
in a handling unit or directly in a bin. `/SCWM/AQUA` holds the available stock.
The pack sets no key for these tables. Krusgraph reads them by its general rules and counts what it proposes.

### What makes a total wrong

- **Open and confirmed tasks are two tables.** All tasks are `/SCWM/ORDIM_O` and `/SCWM/ORDIM_C` together. Open tasks are
  never a filter on the confirmed table.
- **The times are UTC.** `CREATED_AT`, `STARTED_AT` and `CONFIRMED_AT` are stored in UTC, and SAP's screens show them
  in the user's time zone. Picks per hour of day read straight from the column are shifted by the warehouse's distance
  from UTC, and a night shift falls on the wrong day. In the sample, four picks fall on 14 December by UTC and three
  by the warehouse's clock.
- **Goods issue is a task too.** The tasks for goods receipt, goods issue and posting changes are rows of the
  confirmed table, beside the picks. In the sample the moved quantity of material 1 is 156 pieces over all confirmed
  tasks and 84 over the picks; the difference is the goods issue of the same pieces.
- **Two quantities, two units.** `NISTM` is what was moved, in the base unit (`MEINS`). `NISTA` is the same in the
  alternative unit (`ALTME`), which can be a box or a pallet. A sum of `NISTA` adds boxes to pieces.
- **Asked for, moved, and the difference.** `VSOLM` is what the task asked for, `NISTM` what was moved and `DMENG` the
  difference. A short pick shows only when the right one is summed.
- **A GUID must look the same on both sides.** One tool writes 32 characters in upper case, another adds hyphens or
  lower case. Then an item does not find its header, though both are there.
- **Stock is a level.** As in inventory: what is in a bin now is never added over dates.

With `KRUSGRAPH_ROW_CHECKS` on as well, `validate_plan` counts the unit and the difference traps in your rows (RC11, RC12).

### Questions these tables answer

- *Open warehouse tasks now, per warehouse order or per bin*: rows of `/SCWM/ORDIM_O`.
- *Picking per hour of day, per queue or per storage type*: confirmed tasks that belong to a warehouse order,
  by `CONFIRMED_AT` moved to the warehouse's time zone.
- *How long a warehouse order took*: `CONFIRMED_AT` minus `STARTED_AT` in `/SCWM/WHO`.
- *Short picks*: confirmed tasks where `NISTM` is less than `VSOLM`.
- *Moves out of or into a bin, a storage type or an aisle*: confirmed tasks joined to `/SCWM/LAGP` by source or
  destination bin.
- *Stock per bin*: this needs the stock tables (`/SCWM/AQUA`, or `/SCWM/QUAN` with `/LIME/NQUAN`), whose keys Krusgraph
  proposes from your rows. Check the proposal in `validate_plan` first.

## Production orders

A production order says: make this much of this material in this plant. It has components to take from stock, and
workers confirm the work they have done.

```mermaid
flowchart LR
  B["Bill of material<br/>MAST links a material to it"] --> O["Production order<br/>AFKO, items AFPO"]
  O --> R["Components to withdraw<br/>RESB"]
  O --> C["Confirmations of work<br/>AFRU"]
  R --> G["Goods movements<br/>MSEG or MATDOC"]
```

| Table | What it is | Key |
| --- | --- | --- |
| `AFKO` | A production order's header | `MANDT`, `AUFNR` |
| `AFPO` | The order's items: the material it makes | `MANDT`, `AUFNR`, `POSNR` |
| `RESB` | Reservations: the components an order needs | `MANDT`, `RSNUM`, `RSPOS`, `RSART` |
| `AFRU` | Confirmations of work | `MANDT`, `RUECK`, `RMZHL` |
| `MAST` | Which bill of material a material has in a plant | `MANDT`, `MATNR`, `WERKS`, `STLAN`, `STLNR`, `STLAL` |

Items, components and confirmations link to the order by `AUFNR`; items, components and the bill of material link to the
material. This module is smaller than the other two. The bill of material's own header and items (`STKO`, `STPO`) and
the order's operations are not in the pack; Krusgraph reads them by its general rules.

### What makes a total wrong

- **A cancelled confirmation is still a row.** `AFRU` keeps every confirmation under its number with a growing counter
  (`RMZHL`). Cancelling one adds a row. In the sample one confirmation number has three rows: a confirmation, a second
  one, and the cancellation of the second.
- **Needed and withdrawn are two quantities.** `RESB.BDMNG` is what the order needs of a component, `ENMNG` what has been
  taken from stock so far. What was consumed is in the material documents.
- **The tables are shared.** `AFRU` also holds confirmations of maintenance orders and networks, and `RESB` holds
  reservations that belong to no production order. A count of rows is not a count of production work.
- **A bill of material is per base quantity, and there can be several.** A component quantity (`STPO.MENGE`) is for the
  header's base quantity (`STKO.BMENG`), not for one piece. A material can have alternative bills (`STLAL`) and bills
  for different uses (`STLAN`): a join from the material repeats it once per bill.

### Questions these tables answer

- *Confirmed hours per order, per work centre or per week*: `AFRU`, with cancelled confirmations taken out.
- *Components still to withdraw*: `RESB` rows of an order where `ENMNG` is less than `BDMNG`.
- *What a production order consumed*: goods movements with the order's number (`MSEG.AUFNR`), with the sign.
- *Which materials have more than one bill of material*: `MAST`.

## Turning it on, and the samples

The operator sets `KRUSGRAPH_SAP_MODULES=1` ([OPERATIONS.md](OPERATIONS.md)). It is off by default. On, `plan_backend`
reads the tables above with the rule `SAP pack`, and `sap_pack_draft` shows which of them it recognises. It adds no tool. A product already
built from a plan made with the switch off shows drift when the plan changes.

With `KRUSGRAPH_ROW_CHECKS=1` as well, `validate_plan` counts these in the rows. Each is a count, never a value, and
nothing is changed for you.

| Rule | Table | What is counted |
| --- | --- | --- |
| RC7 | `MSEG`, `MATDOC` | Lines that take from stock (`SHKZG` = `H`): a plain sum of `MENGE` adds them to the receipts |
| RC8 | `MSEG`, `MATDOC` | Lines entered in another unit than the base unit: a sum of `ERFMG` adds different units |
| RC9 | `MATDOC` | Rows that are not document lines (`RECORD_TYPE` other than `MDOC`) |
| RC10 | `MATDOC` | Lines marked as cancelled: the line and its reversal are both rows |
| RC11 | `/SCWM/ORDIM_C` | Tasks whose alternative unit is not the base unit: a sum of `NISTA` adds different units |
| RC12 | `/SCWM/ORDIM_C` | Tasks that moved another quantity than was asked for |

Four small samples show the traps. Every row is invented; none comes from an SAP system.

```bash
KRUSGRAPH_SAP_MODULES=1 python -m fabric_backend.sap_modules_demo warehouse_ewm
```

| Sample | Tables | What is planted | What the check finds |
| --- | --- | --- | --- |
| `inventory` | 7 (SAP ERP shape) | Receipts, issues, a mistake and its reversal, a transfer, a line in boxes, a line without its header | 7 of 7 keys unique in this SAP sample. 8 of 9 links hold: 1 line has no header. RC7: 4 of 9 lines take from stock. RC8: 1 line in another unit. Material 1: 270 by a plain sum, 90 with the sign, 90 in stock |
| `inventory_s4` | 6 (SAP S/4HANA shape) | The same in `MATDOC`, and one row that is no document line | 6 of 6 keys unique in this SAP sample. 8 of 8 links hold. RC9: 1 of 10 rows is not a document line. RC10: 1 of 9 lines is cancelled |
| `warehouse_ewm` | 6 | 5 confirmed and 2 open tasks, a goods issue task, a pick in boxes, a short pick, a pick after midnight, a bin that is not there, a GUID in another form | 6 of 6 keys unique in this SAP sample. 2 of 4 links hold: 1 task names a missing bin, 1 item does not find its header. RC11: 1 task. RC12: 1 task |
| `production` | 7 | A cancelled confirmation, a confirmation of another kind of order, a reservation without an order, two alternative bills | 7 of 7 keys unique in this SAP sample. 6 of 7 links hold: 1 confirmation has no production order |

The samples are written from the pack, so a run on them shows what the checks say on tables of this shape. Whether the
pack fits your system is what `validate_plan` counts on your own rows.

## Sources

Every table, key and link in the three modules names the public page of SAP Help Portal it comes from, each read on
1 January 2027, in the module files under `fabric_backend/sap_module_data/`. The pack holds names of tables and columns
and our own words, never SAP's text.

**Inventory**

- [Support Content, Stock Tables and Stock Types](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167795.html)
- [Support Content, New Simplified Data Model (NSDM) for Inventory Management Tables](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167285.html)
- [Support Content, Material Master Data Structures](https://help.sap.com/docs/SUPPORT_CONTENT/ldm/3363506132.html)
- [BI Content, DataSource 2LIS_03_BF (Material Movements from Inventory Management)](https://help.sap.com/docs/BI_CONTENT_757/45e4eda3753c458ead20c81f77c55921/e4497053bbe77c1ee10000000a174cb4.html)
- [Support Content, Reversal movement (how the BW extraction reads T156-XSTBW and MSEG-SHKZG)](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3774960149.html)
- [SAP Responsible Design and Production, Material Documents (each field in MATDOC and in SAP ECC)](https://help.sap.com/docs/SAP_RESPONSIBLE_DESIGN_AND_PRODUCTION/01d581e7150c42f59b5234a76f5e8d2d/bb05121f825b4bc8a385c75a57fbb917.html)
- [SAP Intelligent RPA Integration with SAP S/4HANA, Supported Movement Types](https://help.sap.com/docs/IRPA_S4HANA/8ccf76df940e49ce9b02ade5c7a8fd34/a99a1bcb969f4939957469ea7d251e78.html)
- [SAP S/4HANA and SAP ERP, Archiving Material Documents (MM-IM), archiving object MM_MATBEL](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/af9ef57f504840d2b81be8667206d485/75bcb6531de6b64ce10000000a174cb4.html)

**Warehouse (EWM)**

- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, DataSource 0WM_WT_WO (Warehouse Tasks)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4fa06705fc52617be10000000a42189c.html)
- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, DataSource 0WM_WO (Warehouse Orders)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4fa066b2fc52617be10000000a42189c.html)
- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, DataSource 0WM_BIN (Storage Bins)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4fa063fdfc52617be10000000a42189c.html)
- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, DataSources 0WM_DLVI (Delivery Items) and 0WM_DLVI_OUT (Outbound Delivery Items)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/4fa062e2fc52617be10000000a42189c.html)
- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, Document Numbers for Warehouse Requests](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/1dbfaf5ae78b466cbb9708a9f1eb7dc4.html)
- [SAP S/4HANA 2025 FPS02, Warehouse Order and Task API, Retrieve Warehouse Orders and Warehouse Tasks](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5aadd5aa0ed541e49b1e006d7e17919b/5683fb4b34fa415b9c9a3401d1de3fab.html)
- [SAP S/4HANA 2025 FPS02, Warehouse Storage Bin API, Retrieve Warehouse Storage Bin](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/5aadd5aa0ed541e49b1e006d7e17919b/5786ed0ab7794615a4faa703d7602755.html)
- [Support Content, Extended Warehouse Management, Time zones](https://help.sap.com/docs/SUPPORT_CONTENT/sewm/5169622425.html)
- [Support Content, Extended Warehouse Management, Stock check](https://help.sap.com/docs/SUPPORT_CONTENT/sewm/4248188925.html)
- [Support Content, Extended Warehouse Management, EWM-QM related tables](https://help.sap.com/docs/SUPPORT_CONTENT/sewm/4287242844.html)
- [SAP HANA Live, Extended Warehouse Management, virtual data models Task Execution Performance and Wave Pick Item](https://help.sap.com/docs/SAP_HANA_LIVE/01e28517d54a47efa2a15c93ab1eaa4a/6b871255825feb14e10000000a4450e5.html)

**Production**

- [SAP ERP 6.0, GPD Archiving ADK-Independent Deletion Phase (which table and fields identify each object)](https://help.sap.com/docs/SAP_ERP/cfff13ea14f3430488af41bbc02dbb69/d3f4c353b677b44ce10000000a174cb4.html)
- [SAP ERP 6.0, Production Orders in the Document Relationship Browser (PP-SFC), and Define Batch-Related Object Types and Parameters](https://help.sap.com/docs/SAP_ERP/250f73843ea3416684389f4de2525704/2078bb53707db44ce10000000a174cb4.html)
- [SAP ERP 6.0, Production Order Confirmations in the Document Relationship Browser (PP-SFC), and Support Content, Cancellation of a confirmation](https://help.sap.com/docs/SAP_ERP/250f73843ea3416684389f4de2525704/2978bb53707db44ce10000000a174cb4.html)
- [SAP ERP 6.0, Project System export structures AFRUR (confirmations) and RESBR (components)](https://help.sap.com/docs/SAP_ERP/466c183205dd4c4ea1d595f66a84d274/2e75bb53707db44ce10000000a174cb4.html)
- [SAP S/4HANA 2025 FPS02, Example Implementation: Composition Data from BOM (which table and field each value is read from)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8308e6d301d54584a33cd04a9861bc52/cef6f2d7731f4e458661f2e643120a20.html)
- [SAP Signavio Process Intelligence, Source Tables for Performance Indicator Data in On-Premise Source Systems](https://help.sap.com/docs/SIGNAVIO_PROCESS_INTELLIGENCE/20482d9f448549c88257562ba2112bc8/b6550298e4564c3eaade7a3080700b70.html)
