# SAP classic warehouse, shipments, quality and batches, cost postings and credit

The SAP pack knows sales, purchasing, finance, pricing and the business partner ([SAP.md](SAP.md)), and three modules
for inventory, the warehouse in SAP EWM and production ([SAP-MODULES.md](SAP-MODULES.md)). This page describes four more
modules. They are behind the same operator switch, `KRUSGRAPH_SAP_MODULES`, which is off by default. With it off, nothing
on this page applies and every answer is as before.

This page is written for a person who knows the warehouse, the quality work or the books, not the tables. Each part says
what the tables are, which keys to expect, what makes a total wrong, and which questions the tables can answer.

Krusgraph reads tables that are already in Microsoft Fabric. A pack is not a connector: it brings no data out of SAP.
Krusgraph is independent and not affiliated with SAP.

- [Classic warehouse: SAP ERP Warehouse Management](#classic-warehouse-sap-erp-warehouse-management)
- [Shipments and handling units](#shipments-and-handling-units)
- [Quality and batches](#quality-and-batches)
- [Cost postings and credit](#cost-postings-and-credit)
- [Turning it on, and the samples](#turning-it-on-and-the-samples)
- [What is left out](#what-is-left-out)
- [Sources](#sources)

## Classic warehouse: SAP ERP Warehouse Management

Before EWM, SAP ERP had a warehouse of its own, Warehouse Management, and many systems still run it. It answers the same
questions as EWM with other tables and other words.

- A **transfer order** tells the warehouse to move goods. Its items are the moves: one material from one bin to another.
- A **quant** is the stock of one material in one storage bin, with the same plant, batch and stock category.

```mermaid
flowchart LR
  D["Delivery<br/>LIKP"] --- I
  H["Transfer order<br/>LTAK"] --> I["Transfer order items<br/>LTAP<br/>one move each"]
  I --> Q["Quants: stock per bin<br/>LQUA"]
  Q --- S["Stock per storage location<br/>MARD (Inventory Management)"]
```

| Table | What it is | Key |
| --- | --- | --- |
| `LTAK` | Transfer orders | `MANDT`, `LGNUM`, `TANUM` |
| `LTAP` | Transfer order items: the moves | `MANDT`, `LGNUM`, `TANUM`, `TAPOS` |
| `LQUA` | Quants: what is in each bin now | `MANDT`, `LGNUM`, `LQNUM` |

`LGNUM` is the warehouse number, and it is in every key: numbers start again in each warehouse. An item links to its
transfer order, to the material, the plant and, when it was moved for a delivery, the delivery. A quant links to the
material, the plant and the stock of its storage location in Inventory Management.

### Which warehouse does the source use: this one or EWM?

Look at the table names. `LTAK`, `LTAP` and `LQUA` mean the classic warehouse. `/SCWM/ORDIM_C` and `/SCWM/ORDIM_O`
(often landed as `SCWM_ORDIM_C`) mean EWM. A source can hold both: warehouses that have not moved to EWM yet, and the
history from before a move. `fabric_backend.sap_modules_more.warehouse(names)` answers classic, ewm, both or none from
the names alone, and the sample run shows it.

| | Classic warehouse | EWM |
| --- | --- | --- |
| A move | Transfer order item (`LTAP`) | Warehouse task |
| Done or not | One table. An item stays one row whether it has moved or not | Two tables: open tasks in `/SCWM/ORDIM_O`, confirmed tasks in `/SCWM/ORDIM_C` |
| Stock in a bin | Quant (`LQUA`) | EWM's own stock tables, which are not in the pack |
| Header | Transfer order (`LTAK`) | Warehouse order (`/SCWM/WHO`) groups tasks |

So a total over a source with both cannot add rows of the two main tables. In the sample, `LTAP` has 6 rows and
`SCWM_ORDIM_C` has 3: 9 together. But there are 10 moves in all (one EWM task is still open and sits in the other
table), and 8 that have moved something (one transfer order item has moved nothing yet and is a row all the same).

### What makes a total wrong

- **Asked for and moved are different sums.** An item carries what was asked for at the source (`VSOLM`), what was asked
  for at the destination (`NSOLM`) and what arrived (`NISTA`). In the sample, material 1 was asked for 256 pieces and
  228 were moved: one item moved 36 of 40 and one has moved nothing.
- **Two units on each item.** `VSOLM` and `NSOLM` are in the base unit (`MEINS`). `VSOLA`, `NSOLA` and `NISTA` are in the
  alternative unit (`ALTME`), which can be a box. A plain sum of `NISTA` for material 1 gives 118, because one item
  was moved as 10 boxes of 12 pieces.
- **A quant is a level.** `LQUA` says what is in the bins now. It is never added over dates, and a count of quants is not
  a count of materials: the sample has 5 quants of 2 materials.
- **Not every quant can be picked.** `BESTQ` marks stock in quality inspection (`Q`), blocked stock (`S`) and returns
  (`R`). Of material 1, 180 pieces are in the bins and 150 are free to pick.
- **The same stock is in Inventory Management.** The quants of a storage location and its row in `MARD` are the same
  goods seen twice. Added together, material 1 becomes 360.
- **The goods receipt date of a quant moves.** It is set again each time stock is added to the quant, so it gives the
  age of the latest addition.
- **Two movement types.** `BWLVS` on the transfer order is the movement type of the warehouse, not the movement type of
  the material document.

### Questions these tables answer

- How many moves did the warehouse make last week, and how many are still open? Count items, and say whether items that
  have moved nothing are in the number.
- How much can we pick of a material right now? Sum the quants without a stock category, and do not add `MARD`.
- How often do we move another quantity than was asked for? RC24 counts the items, so you can look at them.

## Shipments and handling units

A **shipment** is one trip: a truck or a container with the deliveries it carries. A **handling unit** is a pallet, a
box or a container together with what is packed in it. Both sit between the delivery, which the pack already knows, and
the customer.

```mermaid
flowchart LR
  S["Shipment<br/>VTTK"] --> P["Shipment items<br/>VTTP<br/>one delivery each"]
  P --> L["Delivery<br/>LIKP"]
  L --> LI["Delivery items<br/>LIPS"]
  HU["Handling unit<br/>VEKP"] --> HI["Handling unit items<br/>VEPO<br/>what is packed"]
  HI --> LI
```

| Table | What it is | Key |
| --- | --- | --- |
| `VTTK` | Shipments | `MANDT`, `TKNUM` |
| `VTTP` | Shipment items: the deliveries on a shipment | `MANDT`, `TKNUM`, `TPNUM` |
| `VEKP` | Handling units, with weight and volume | `MANDT`, `VENUM` |
| `VEPO` | Handling unit items: the material packed, or another handling unit | `MANDT`, `VENUM`, `VEPOS` |

A shipment item links to its shipment and to the delivery. A handling unit item links to its handling unit, to the
delivery item it was packed for, and to the material.

### What makes a total wrong

- **A delivery can be on several shipment items.** The sample has 3 deliveries and 4 shipment items, because one
  delivery is on two shipments. A sum of delivery weights over shipment items counts that delivery twice. SAP's own
  reporting content warns of the same thing for shipment stages.
- **Handling units sit inside handling units.** A box on a pallet is an item of the pallet. Of 5 handling unit items
  in the sample, 4 name a material; the other one is a handling unit.
- **Packed is not delivered.** Delivery item 80000001/10 is for 100 pieces and 84 are packed. The packed
  quantity is part of the delivery, not a replacement for it.
- **Weights have a unit, and there are three of them.** `BRGEW` is the total weight, `NTGEW` the loading weight and
  `TARAG` the weight of the packaging, in the unit `GEWEI`. The 3 handling units of the sample use 2 units: the plain sum
  of `BRGEW`, 300.5, is no weight at all. Whether the weight of a pallet includes the boxes on it is not on the page
  read: check one pallet by hand before you add weights over nested handling units.
- **SAP Transportation Management is elsewhere.** `VTTK` and `VTTP` are the shipments of SAP ERP and of the same function
  in SAP S/4HANA. SAP Transportation Management keeps freight orders in tables whose names begin with `/SCMTMS/`.
  They are not in the pack.

### Questions these tables answer

- How many shipments left last week, and how many deliveries were on them? Count shipments in `VTTK` and distinct
  deliveries, not shipment items.
- Which deliveries are not fully packed? Compare the packed quantity per delivery item with the delivery quantity.
- What did a shipment weigh? Only after the units are made the same and nested handling units are settled.

## Quality and batches

An **inspection lot** is a quantity of a material that quality must look at before it is used or sold. The **usage
decision** closes the lot: accepted or rejected. A **batch** is one production run or one supplier lot of a material,
with its own expiry date. When a batch turns out to be bad, two questions come at once: which batches are blocked, and
which customers got them.

```mermaid
flowchart LR
  Q["Inspection lot<br/>QALS"] --> B["Batch<br/>MCHA<br/>material + plant + batch number"]
  M["Goods movement lines<br/>MSEG"] --> B
  HI["Handling unit items<br/>VEPO"] --> B
  T["Transfer order items and quants<br/>LTAP, LQUA"] --> B
  B --> MA["Material<br/>MARA"]
```

| Table | What it is | Key |
| --- | --- | --- |
| `QALS` | Inspection lots | `MANDT`, `PRUEFLOS` |
| `MCHA` | Batches of a material in a plant | `MANDT`, `MATNR`, `WERKS`, `CHARG` |

An inspection lot links to its material and its batch. Goods movement lines, handling unit items, transfer order items
and quants link to the batch by material, plant and batch number: that is the trail from a batch to where it went.

### Which batches are blocked, and which customers got them

The sample shows the three steps, and how each can go wrong.

1. **Find the batch.** Blocked stock per batch is in the stock table `MCHB` (column `CSPEM`). In the sample 1 batch has
   blocked stock: batch B001 of material 1.
2. **Follow it with the material, not the number alone.** Batch number B001 also exists for material 2. By the number
   alone, 3 customers appear on the recall list. With material and plant, 2.
3. **Take away what came back.** One customer's delivery was reversed, and a reversal is a line of its own. With the
   debit and credit indicator (`SHKZG`) used as a sign, 1 customer still has the batch.

### What makes a total wrong

- **A batch number is not a batch.** The key is material, plant and batch number. RC28 counts the batch numbers that
  more than one material or plant uses.
- **The batch column can hold a valuation type.** `MCHB` has rows for materials that are not managed in batches but are
  valuated separately. The sample's stock table has 4 rows and the batch master 3 batches.
- **Blocked has two meanings.** A batch can be restricted as a whole, which is a status on the batch. A quantity can
  stand in blocked stock or in quality inspection, which is a column of the stock tables. A recall asks about the first
  and a stock report about the second.
- **A lot without a usage decision is still open.** SAP's extract for usage decisions holds only the decided lots. The
  sample has 4 lots, 3 of them decided.
- **Results repeat the lot.** Operations, characteristics, samples and single values are tables of their own with many
  rows per lot. A join from the lot to its results repeats the lot's quantity.
- **Serial numbers reach the delivery late.** They are written to the delivery only after the goods issue is posted.

### Questions these tables answer

- Which batches are blocked or in inspection, and how much of each?
- Which customers received a given batch, and do they still have it?
- How many lots were rejected last month, by supplier? Count decided lots and say so.

## Cost postings and credit

Two things finance asks for that the pack's ledger tables do not give directly.

**Cost postings.** In SAP ERP, every cost that lands on a cost center, an internal order or a production order is a line
in the cost accounting document. In SAP S/4HANA the actual postings are in `ACDOCA`, which the pack already has, and the
older table holds only some kinds of rows.

**Credit.** SAP Credit Management gives a business partner a credit limit in each credit segment and keeps the
exposure: what the partner owes or has on order.

```mermaid
flowchart LR
  H["Cost document<br/>COBK"] --> L["Cost lines<br/>COEP<br/>the object is inside OBJNR"]
  L --> K["Controlling area<br/>TKA01"]
  A["Credit account<br/>UKMBP_CMS_SGM<br/>partner + segment"] --> BP["Business partner<br/>BUT000"]
  E["Exposure<br/>UKM_TOTALS<br/>one row per liability category"] --> A
```

| Table | What it is | Key |
| --- | --- | --- |
| `COBK` | Cost accounting documents | `MANDT`, `KOKRS`, `BELNR` |
| `COEP` | Cost lines | `MANDT`, `KOKRS`, `BELNR`, `BUZEI` |
| `UKMBP_CMS_SGM` | Credit accounts: the limit of a business partner in a credit segment | `CLIENT`, `PARTNER`, `CREDIT_SGMNT` |
| `UKM_TOTALS` | Exposure of a credit account, per liability category | `CLIENT`, `PARTNER`, `CREDIT_SGMNT`, `COMM_TYP` |

The client column of the two credit tables is `CLIENT`, not `MANDT`.

### What makes a total wrong

- **In SAP S/4HANA the actual costs are in `ACDOCA`.** `COEP` still exists there with statistical postings and target
  data. Ask which release the rows come from before you add anything.
- **An allocation is two lines.** The sender gets a credit and the receiver a debit. In the sample the cost of the
  actual version is 1700; with the sign dropped it is 2300, because a 300 allocation is counted on both sides. Cost
  center 4711 alone carries 700. RC29 counts the credit lines. The sample writes a credit with a minus; look at the
  sign in your own rows before you add.
- **Plan and actual are in the same table.** All 6 lines of the sample sum to 2600, but one of them is a plan version.
- **Three amounts on each line.** `WKGBTR` is in the currency of the controlling area, `WOGBTR` in the currency of the
  object and `WTGBTR` in the currency of the transaction. A plain sum of `WTGBTR` gives 6700 in the sample, because
  one line was posted in another currency.
- **The cost center or order is inside the object number.** `OBJNR` holds the kind of object and its key together.
  The link from a cost line to the cost center or the order is not in the pack.
- **A credit limit is per partner and segment.** Partner P1 has two credit accounts in the sample: a sum of limits per
  partner gives 15000. RC31 counts such partners.
- **Exposure is several rows.** The account of P1 in segment 0000 has a limit of 10000 and an exposure of 9500,
  so 500 is left. Joined to its three exposure rows, the limit becomes 30000. Sum the exposure first, then compare.
- **The limit is on the business partner, not the customer number.** The pack's link from customer to business partner
  is the way from a sales order to the limit.

### Questions these tables answer

- What did a cost center or an order cost last month, and how much of it was allocated from elsewhere?
- Which customers are over their credit limit, or blocked? In the sample 1 account is over its limit.
- How much credit is left per partner and segment?

## Turning it on, and the samples

The operator sets `KRUSGRAPH_SAP_MODULES=1` ([OPERATIONS.md](OPERATIONS.md)). It is off by default, and it turns on
these four modules together with the first three. On, `plan_backend` reads the tables above with the rule `SAP pack`.
It adds no tool. A product already built from a plan made with the switch off shows drift when the plan changes.

With `KRUSGRAPH_ROW_CHECKS=1` as well, `validate_plan` counts these in the rows. Each is a count, never a value, and
nothing is changed for you.

| Rule | Table | What is counted |
| --- | --- | --- |
| RC23 | `LTAP` | Items whose alternative unit is not the base unit: a sum of `NISTA`, `VSOLA` or `NSOLA` adds different units |
| RC24 | `LTAP` | Items with another quantity in `NISTA` than in `NSOLA`: not moved yet, or moved another quantity than was asked for |
| RC25 | `LQUA` | Quants with a stock category (`BESTQ`): not free to pick |
| RC26 | `VTTP` | Deliveries that are on more than one shipment item |
| RC27 | `VEPO` | Items that are another handling unit, not a material |
| RC28 | `MCHA` | Batch numbers used by more than one material or plant |
| RC29 | `COEP` | Lines that are credits (`BEKNZ` is `H`, `A` or `L`) |
| RC30 | `COEP` | Lines whose object currency is not the transaction currency |
| RC31 | `UKMBP_CMS_SGM` | Business partners with a credit account in more than one credit segment |
| RC32 | `UKMBP_CMS_SGM` | Credit accounts that are blocked |

Four small samples show the traps. Every row is invented; none comes from an SAP system.

```bash
KRUSGRAPH_SAP_MODULES=1 python -m fabric_backend.sap_modules_more_demo quality_batch
```

| Sample | Tables | What is planted | What the check finds |
| --- | --- | --- | --- |
| `warehouse_wm` | 8 (classic warehouse and EWM together) | An item in boxes, a short move, an item that has moved nothing, an item without its header, quants in inspection and blocked, the same stock in `MARD`, and a second warehouse in EWM | 8 of 8 keys unique in this SAP sample. 6 of 7 links hold: 1 item has no header. RC23: 1 item. RC24: 2 items. RC25: 2 quants. The source holds both kinds of warehouse |
| `transport` | 8 | A delivery on two shipments, a shipment item without its header, a box on a pallet, a packed item without its delivery item, weights in two units | 8 of 8 keys unique in this SAP sample. 6 of 8 links hold: 1 shipment item has no header, 1 packed item has no delivery item. RC26: 1 delivery. RC27: 1 item |
| `quality_batch` | 7 | A batch number used by two materials, a reversed delivery, a valuation type in the batch column, a lot without a decision, a lot of an unknown batch | 6 of 6 keys unique in this SAP sample. 9 of 11 links hold: 1 lot names a batch that is not there, and 1 row of the stock table does too (the valuation type). RC28: 1 batch number. RC7: 4 lines take from stock |
| `finance_two` | 6 | An allocation, a plan version, a line in another currency, a line without its header, a partner with two segments, a blocked account over its limit, an account of no business partner | 6 of 6 keys unique in this SAP sample. 3 of 5 links hold: 1 cost line has no header, 1 credit account has no business partner. RC29: 1 line. RC30: 1 line. RC31: 1 partner. RC32: 1 account |

The samples are written from the pack, so a run on them shows what the checks say on tables of this shape. Whether the
pack fits your system is what `validate_plan` counts on your own rows.

## What is left out

A table goes into the pack only when a public SAP page that was read states its key. These are named by SAP's pages
without a key, so they are not in the pack and the general rules read them like any unknown table.

| Area | Tables left out |
| --- | --- |
| Classic warehouse | Storage bins (`LAGP`), transfer requirements (`LTBK`, `LTBP`), posting change notices, inventory records |
| Shipments | Shipment stages (`VTTS`, `VTSP`), every table of SAP Transportation Management (`/SCMTMS/`) |
| Quality and batches | Usage decisions and results (`QAVE`, `QAMV`, `QAMR`, `QASR`, `QASE`), batches at material level (`MCH1`), stock per batch (`MCHB`), the batch where-used records (`CHVW`), serial numbers (`SER01`, `OBJK`) |
| Finance | Cost totals (`COSP`, `COSS`), fixed assets (`ANLA`, `ANLB`, `ANLC`, `ANEK`, `ANEP`, `ANEA`) |

Five keys are in the pack although SAP's page lists the fields without calling them the key: `VTTK`, `VEPO`, `COBK`,
`UKMBP_CMS_SGM` and `UKM_TOTALS`. The link from a shipment item to its delivery is named from an interface page, and
the columns of `QALS` beside the lot number from SAP's extract. Each note in the module files says so, and
`validate_plan` counts all of them in your rows.

## Sources

Every table, key and link in the four modules names the public page of SAP Help Portal it comes from, each read on
1 or 2 January 2027, in the module files under `fabric_backend/sap_module_data/more/`. The pack holds names of tables and
columns and our own words, never SAP's text.

**Cost postings and credit**

- [SAP ERP 6.0, BW DataSource Cost Centers: Actual Costs (line items)](https://help.sap.com/docs/SAP_ERP/29e1b7170a344430b27643ca050d4247/b2a4e5c536054c0bb7df9f6c22667694.html)
- [SAP ERP 6.0, BW DataSource Orders: Actual Costs, Line Items](https://help.sap.com/docs/SAP_ERP/29e1b7170a344430b27643ca050d4247/e84140a0299541f488b8998c4c1f1177.html)
- [SAP ERP 6.0, Table COEP (data archiving in Controlling)](https://help.sap.com/docs/SAP_ERP/0c14fb2ee0f445d292f81a2a77e91bf4/0705d65223141842e10000000a44176d.html)
- [SAP BW Content 7.57, Maintenance Orders: Actual Costs (fields and their origin)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/efbffe19adc041d18db0448983a5fba4.html)
- [SAP Commercial Project Management, DataSource for Project Cost Status (fields from COVP)](https://help.sap.com/docs/SAP_COMMERCIAL_PROJECT_MANAGEMENT/0ff4c5b7f2ac487a908279902ba5d61c/45aa0e576dc55632e10000000a441470.html)
- [SAP ERP 6.0, Debit/Credit Indicator (BELKZ and BEKNZ)](https://help.sap.com/docs/SAP_ERP/b42281c1645049a4b07c0ab25ec8b899/170dd553088f4308e10000000a174cb4.html)
- [SAP S/4HANA, Universal Journal (questions and answers)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/651d8af3ea974ad1a4d74449122c620e/8b8e5695c4dc4749a706f9fa2f6bda92.html)
- [SAP ERP 6.0, BW DataSource for SAP Credit Management (0FSCM_CM_10)](https://help.sap.com/docs/SAP_ERP/3eb91abaa20c4dc696ab706d9d50cb74/87bb8cc9f0274ca0899a8255cd301d89.html)
- [SAP ERP 6.0, BW DataSource Liability Data (SAP Credit Management)](https://help.sap.com/docs/SAP_ERP/3eb91abaa20c4dc696ab706d9d50cb74/882d8a535af43d58e10000000a174cb4.html)
- [Support Content, tables of Asset Accounting](https://help.sap.com/docs/SUPPORT_CONTENT/fiaccounting/3361880915.html)

**Quality and batches**

- [SAP ERP 6.0, Batch Management, Define Batch-Related Object Types and Parameters](https://help.sap.com/docs/SAP_ERP/3db8848948314edeabbea684714e1055/bbfeb753128eb44ce10000000a174cb4.html)
- [SAP BW Content 7.57, DataSource Usage Decision (2LIS_05_QVUDN)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/3dcd8853630b3d58e10000000a174cb4.html)
- [SAP ERP 6.0, Archiving Quality Management data (QM_CONTROL)](https://help.sap.com/docs/SAP_ERP/4d194322d4ea4b2da9c3962e4ab805b4/430ab753128eb44ce10000000a174cb4.html)
- [Support Content, stock tables in Inventory Management](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167795.html)
- [Support Content, Batch versus Valuation Type](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168389.html)
- [SAP ERP 6.0, Batch Status Management](https://help.sap.com/docs/SAP_ERP/96bf9ad642cf4b26a29595e3d573fb8c/d964bd534f22b44ce10000000a174cb4.html)
- [SAP ERP 6.0, Archiving batch where-used records](https://help.sap.com/docs/SAP_ERP/248c3cdd7e6548999a7f5b95118f4522/8428bf53d25ab64ce10000000a174cb4.html)
- [SAP Responsible Design and Production, data mapping of material documents](https://help.sap.com/docs/SAP_RESPONSIBLE_DESIGN_AND_PRODUCTION/01d581e7150c42f59b5234a76f5e8d2d/bb05121f825b4bc8a385c75a57fbb917.html)
- [Support Content, serial numbers in deliveries](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167960.html)
- [SAP BW Content 7.57, DataSource Handling Unit Item Data (0DF_IS_DFS_66)](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/1e33909988d4431dad27c6be63b96d33.html)
- [Support Content, ABAP, Materials Handling Program (an example program)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353524189.html)

**Shipments and handling units**

- [SAP ERP 6.0, Shipment Document in the Document Relationship Browser (LE-TRA)](https://help.sap.com/docs/SAP_ERP/250f73843ea3416684389f4de2525704/3578bb53707db44ce10000000a174cb4.html)
- [Support Content, Packing in Logistics Execution](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168021.html)
- [SAP ERP 6.0, E2TPSHI Delivery in Shipment (a segment of the shipment interface)](https://help.sap.com/docs/SAP_ERP/8a10bc7f4f3c4d64a22c819907ca1e57/8193c95360267214e10000000a174cb4.html)
- [SAP BW Content 7.57, InfoCube 0LES_C13 (delivery items per shipment stage)](https://help.sap.com/docs/BI_CONTENT_757/45e4eda3753c458ead20c81f77c55921/d06b7053bbe77c1ee10000000a174cb4.html)
- [SAP BW Content 7.57, DataSource Handling Unit Item Data (0DF_IS_DFS_66)](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/1e33909988d4431dad27c6be63b96d33.html)
- [SAP BW Content 7.57, DataSource Handling Unit Header Data](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/11e19d36cbbd409faaf852d93ba895ab.html)
- [SAP Transportation Resource Planning, Table Replication](https://help.sap.com/docs/SAP_TRANSPORTATION_RESOURCE_PLANNING/38b8eafc22cf44cfbe2e5eed5631b1b2/6d87d986866f47e889fed744dc8c03cc.html)
- [SAP ERP 6.0, Archiving Handling Units (LE_HU)](https://help.sap.com/docs/SAP_ERP/248c3cdd7e6548999a7f5b95118f4522/d14bbd53d34ab64ce10000000a174cb4.html)

**Classic warehouse**

- [SAP ERP 6.0, Batch Management, Define Batch-Related Object Types and Parameters](https://help.sap.com/docs/SAP_ERP/3db8848948314edeabbea684714e1055/bbfeb753128eb44ce10000000a174cb4.html)
- [SAP Profitability and Performance Management, Process Mining for Warehouse Management, LTAK - WM Transfer Order Header](https://help.sap.com/docs/SAP_PROFITABILITY_PERFORMANCE_MANAGEMENT/7fa13890d47b4c69bbb62175e84e4aa8/9ee57f131d4d40b796d0bdba5ece6ee3.html)
- [SAP Profitability and Performance Management, Process Mining for Warehouse Management, LTAP - WM Transfer Order Items](https://help.sap.com/docs/SAP_PROFITABILITY_PERFORMANCE_MANAGEMENT/7fa13890d47b4c69bbb62175e84e4aa8/b8b99e266bb04e7e8b8f97199340f411.html)
- [Support Content, ABAP, Goods Movement Program (an example program)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523769.html)
- [Support Content, ABAP, Materials Handling Program (an example program)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353524189.html)
- [SAP ERP 6.0, Transfer Orders in the Document Relationship Browser (LE-WM)](https://help.sap.com/docs/SAP_ERP/250f73843ea3416684389f4de2525704/3b78bb53707db44ce10000000a174cb4.html)
- [SAP ERP 6.0, Warehouse Management, Quant and Stock Management in WM](https://help.sap.com/docs/SAP_ERP/34fc810a607e4ae5a287b6e233b8566f/fd8abd534f22b44ce10000000a174cb4.html)
- [Support Content, Replenishment in WM](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168700.html)
- [Support Content, Putaway and Removal Strategies in WM](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362168076.html)
- [SAP ERP 6.0, Archiving Objects (LE-WM)](https://help.sap.com/docs/SAP_ERP/c6ef916aeac74db0a6bec2142bc00248/1488b6531de6b64ce10000000a174cb4.html)
- [SAP S/4HANA 2025 FPS02, Extended Warehouse Management, Migration from LE-WM](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/9832125c23154a179bfa1784cdc9577a/119b17a9fc66417486b07d70cd468c3b.html)
