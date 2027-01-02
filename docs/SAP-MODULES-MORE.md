# SAP classic warehouse, shipments, quality and batches, cost postings and credit

The SAP pack knows sales, purchasing, finance, pricing and the business partner ([SAP.md](SAP.md)), and three modules
for inventory, the warehouse in SAP EWM and production ([SAP-MODULES.md](SAP-MODULES.md)). This page describes seven more
modules: the four of its title, and projects, purchase requisitions and foreign trade data. They are behind the same
operator switch, `KRUSGRAPH_SAP_MODULES`, which is off by default. With it off, nothing on this page applies and every
answer is as before.

This page is written for a person who knows the warehouse, the quality work, the books, the projects or purchasing, not
the tables. Each part says what the tables are, which keys to expect, what makes a total wrong, and which questions the
tables can answer.

Krusgraph reads tables that are already in Microsoft Fabric. A pack is not a connector: it brings no data out of SAP.
Krusgraph is independent and not affiliated with SAP.

- [Classic warehouse: SAP ERP Warehouse Management](#classic-warehouse-sap-erp-warehouse-management)
- [Shipments and handling units](#shipments-and-handling-units)
- [Quality and batches](#quality-and-batches)
- [Cost postings and credit](#cost-postings-and-credit)
- [Projects](#projects)
- [Purchase requisitions](#purchase-requisitions)
- [Foreign trade data](#foreign-trade-data)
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

An inspection lot links to its material and its batch. It also names what it was made for, and each of these is a link
that is blank when it does not apply: the order (`AUFNR`), the purchase order item (`EBELN`, `EBELP`), the goods
receipt (`MBLNR`, `MJAHR`) and the delivery (`LS_VBELN`). A quality notification (`QMEL`, a table of the plant
maintenance module in [SAP-MODULES.md](SAP-MODULES.md)) names the customer (`KUNUM`), the supplier (`LIFNUM`), the sales
order, the delivery, the purchase order item and the material in the same way: that is how a complaint finds the customer
who waits for an answer. Goods movement lines, handling unit items, transfer order items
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

## Projects

A **project** in the SAP Project System has a **project definition** and, below it, a tree of **WBS elements** (work
breakdown structure elements): the parts of the project that are planned, booked on and billed. The work itself is
scheduled in **networks**. A network is an order, in the same table as production and maintenance orders, and its
activities are the operations of that order. A manager asks two things: which project is late, and what has been booked
on it.

```mermaid
flowchart LR
  W["WBS element<br/>PRPS"] --> P["Project definition<br/>PROJ"]
  O["Orders and networks<br/>AUFK"] --> W
  W --> C["Company code<br/>T001"]
  W --> K["Controlling area<br/>TKA01"]
  L["Cost lines<br/>COEP"] -. "object number" .-> W
  L -. "object number" .-> O
```

| Table | What it is | Key |
| --- | --- | --- |
| `PROJ` | Project definitions | `MANDT`, `PSPNR` |
| `PRPS` | WBS elements | `MANDT`, `PSPNR` |

A WBS element links to its project (`PSPHI`), its company code, its controlling area and its plant. An order or a
network links to its WBS element (`AUFK.PSPEL`), and the link is blank for the orders that belong to no project. The
dotted lines of the figure are not links of the pack: a cost line finds its WBS element or its order by the object
number (`OBJNR`), a column that names every kind of object. The columns that name the responsible person and the
applicant of a project are treated as personal data and masked. Time sheets and the people who work on a project are
not read by this module.

### Which project is late, and what has been booked on it

The sample has 4 projects and 7 WBS elements, and today is 15 January 2027.

1. **Late needs two things.** 2 projects have a planned finish (`PROJ.PLSEZ`) before today.
   One of them has an actual finish on every activity, so 1 is late. 1 project
   has no planned finish and is in neither group.
2. **Booked is on the WBS elements and on their orders.** The cost lines on the WBS elements of project P-100 sum to
   1500. Its network carries 700 more under its own object
   number: 2200 is booked on the project.
3. **Keep the version.** With the line of the plan version added, the WBS elements alone show
   6500.

### What makes a total wrong

- **Two numbers each.** The links use the internal numbers (`PSPNR`); people use `PSPID` and `POSID`. A join of the
  visible project number to the internal one finds 0 of the sample's
  7 WBS elements.
- **The cost line table is not a project table.** The sample's 8 lines sum to 12550, and
  2 of them are on a cost center and belong to no project.
- **A network is an order.** Of the 5 orders in the sample, 4 are networks and
  4 name a WBS element. The order type tells them apart (RC13).
- **Not every WBS element takes postings.** RC34 counts the elements that are not account assignment elements, and RC33
  the statistical ones, whose values are booked on another object as well.
- **Plan and budget are elsewhere.** Plan values are in `RPSCO`, one column per period, and the budget is in two tables
  (`BPJA` per year, `BPGE` overall) that a project can fill both of. Neither is in the pack, so a comparison with plan
  or budget is yours to build, by the object number.
- **Late against which date?** The planned dates of the whole project are on `PROJ`. The scheduled dates of each WBS
  element are in `PRTE`, which is not in the pack. RC35 counts the projects without a planned finish.

### Questions these tables answer

- Which projects have passed their planned finish and still have activities without an actual finish?
- What is booked on a project, on its WBS elements and on the orders and networks below them?
- Which orders belong to which project, and which orders name a WBS element that is not there?

## Purchase requisitions

A **purchase requisition** is a request to buy: a person or the requirements planning run asks purchasing for a
quantity of a material by a date. Purchasing turns it into one or more purchase orders. The manager's question is what
has been asked for and is not yet ordered.

```mermaid
flowchart LR
  R["Requisition item<br/>EBAN"] -- "the order it names" --> I["Purchase order item<br/>EKPO"]
  I -- "the requisition it was made from" --> R
  R --> W["Plant<br/>T001W"]
  I --> H["Purchase order<br/>EKKO"]
```

| Table | What it is | Key |
| --- | --- | --- |
| `EBAN` | Purchase requisition items | `MANDT`, `BANFN`, `BNFPO` |

The pack's purchasing tables ([SAP.md](SAP.md)) already hold `EBAN` and the link from a purchase order item to the
requisition item it was made from (`EKPO.BANFN`, `EKPO.BNFPO`). This module adds the link the other way, from a
requisition item to the one purchase order item it names (`EBELN`, `EBELP`), what makes a total wrong, and three row
checks. Both links are blank where there is none.

### What is asked for and not yet ordered

The sample has 8 requisition items.

1. **The plain difference is too high.** 400 pieces are asked for and 150 are ordered:
   250 by subtraction.
2. **Take away what nobody waits for.** 40 pieces are on a deleted item. 40
   are the rest of an item that was closed with less ordered than asked for: given up, not delivered.
   170 pieces are waiting, on 3 items.
3. **Do not filter on the status.** The items that no purchase order was made from are 2, with
   140 pieces: the item that is ordered in part is missing. 1 of
   them has a request for quotation, which is not an order.

### What makes a total wrong

- **Open is a quantity, not a status.** What is missing is `MENGE` less `BSMNG`. RC38 counts the items ordered in part.
- **Deleted and closed items are still rows.** RC36 counts the deleted ones and RC37 the ones closed with less ordered
  than asked for.
- **One column for the purchase order, several purchase orders.** One item of the sample was ordered with
  2 purchase orders, 10 pieces in all. The order the
  requisition row names holds 4 of them. Sum from `BSMNG`, or from the purchase
  order items by their link to the requisition.
- **The status shows the latest follow-on document.** It can be a request for quotation, a contract or a scheduling
  agreement, and it can go back to not processed.
- **Planning makes and changes requisitions.** Until an item is fixed, the next planning run may change or replace it.
  Two lists taken a week apart are compared by item number, not by their counts.
- **Requisitions are one kind of demand.** Planned orders and planned independent requirements are in tables that are
  not in the pack. An answer from requisitions is what has been asked of purchasing, not all that is planned.

### Questions these tables answer

- How much is asked for and not yet ordered, by plant and by material?
- Which requisition items were closed with less ordered than asked for?
- Which purchase order items were made from which requisition, and which were made without one?

## Foreign trade data

When goods cross a border, SAP ERP keeps **foreign trade data** beside the delivery, the billing document and the
purchase order: a header with the customs offices and the mode of transport, and one item per document item with the
**commodity code**, the country of origin and the statistical value. The manager's question is which shipments lack a
code, before the declaration is due. These two tables are described by SAP's pages for SAP ERP.

```mermaid
flowchart LR
  I["Foreign trade item<br/>EIPO"] --> H["Foreign trade header<br/>EIKP"]
  D["Delivery<br/>LIKP"] --> H
  B["Billing document<br/>VBRK"] --> H
  M["Material in a plant<br/>MARC"] -. "commodity code is copied" .-> I
```

| Table | What it is | Key |
| --- | --- | --- |
| `EIKP` | Foreign trade data, header | `MANDT`, `EXNUM` |
| `EIPO` | Foreign trade data, item | `MANDT`, `EXNUM`, `EXPOS` |

A delivery and a billing document each point to a header with the column `EXNUM`, blank where the document has no
foreign trade data. The dotted line is not a link: the code on a document is a copy of the material master's, taken
when the document is made.

### Which shipments lack a commodity code

The sample has 5 deliveries, 4 of them to a customer abroad, and
3 with foreign trade data that are there.

1. **Count on the documents.** 1 delivery has an item without a commodity code (RC39).
2. **Then look at the master.** 1 material has no code in its plant (`MARC.STAWN`): the
   next shipment of it will lack one too.
3. **A zero value is not free goods.** 1 item has no statistical value (RC41). A delivery
   gets its value when it is invoiced.

### What makes a total wrong

- **One shipment, two sets of data.** Whether a delivery and its invoice share their foreign trade data depends on a
  setting. In the sample 1 invoice has its own: the statistical values of all items
  sum to 3700, where the deliveries carry 2500 and the invoices are
  for 2500. `AHBAS` on the header says which kind of document a row was made for.
- **The value is in the home currency.** `GRWRT` is in the currency named on the header, not in the document currency.
- **Complete is a flag set by a check.** RC40 counts the headers that did not pass: 1 of
  5 in the sample. Which fields the check asks for is your own setting.
- **The item number belongs to one document.** An item's number is the delivery's item number or the invoice's, by the
  document the data were made for.
- **Customs data can live elsewhere.** SAP Global Trade Services keeps customs documents in tables of its own, and
  SAP S/4HANA assigns commodity codes to products for a period of time. Where the two tables here are empty, look there
  before reading it as nothing shipped abroad.

### Questions these tables answer

- Which deliveries abroad have an item without a commodity code, and which materials cause it?
- Which foreign trade headers are not complete?
- What is the statistical value shipped, by country of origin, counted once per shipment?

## Turning it on, and the samples

The operator sets `KRUSGRAPH_SAP_MODULES=1` ([OPERATIONS.md](OPERATIONS.md)). It is off by default, and it turns on
these seven modules together with the others. On, `plan_backend` reads the tables above with the rule `SAP pack`.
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
| RC33 | `PRPS` | WBS elements that are statistical (`XSTAT`) |
| RC34 | `PRPS` | WBS elements that are not account assignment elements (`BELKZ` is empty): nothing is booked on them |
| RC35 | `PROJ` | Projects without a planned finish (`PLSEZ`) |
| RC36 | `EBAN` | Requisition items that are deleted (`LOEKZ`) and still rows |
| RC37 | `EBAN` | Items that are closed (`EBAKZ`) with less ordered than asked for |
| RC38 | `EBAN` | Items ordered in part and neither deleted nor closed: a filter on the status does not find them |
| RC39 | `EIPO` | Foreign trade items without a commodity code (`STAWN`) |
| RC40 | `EIKP` | Foreign trade headers that are not complete (`AUSOK` is empty) |
| RC41 | `EIPO` | Items without a statistical value (`GRWRT` is zero) |

Seven small samples show the traps. Every row is invented; none comes from an SAP system, and none names a person.

```bash
KRUSGRAPH_SAP_MODULES=1 python -m fabric_backend.sap_modules_more_demo quality_batch
KRUSGRAPH_SAP_MODULES=1 python -m fabric_backend.sap_modules_more2_demo planning
```

| Sample | Tables | What is planted | What the check finds |
| --- | --- | --- | --- |
| `warehouse_wm` | 8 (classic warehouse and EWM together) | An item in boxes, a short move, an item that has moved nothing, an item without its header, quants in inspection and blocked, the same stock in `MARD`, and a second warehouse in EWM | 8 of 8 keys unique in this SAP sample. 6 of 7 links hold: 1 item has no header. RC23: 1 item. RC24: 2 items. RC25: 2 quants. The source holds both kinds of warehouse |
| `transport` | 8 | A delivery on two shipments, a shipment item without its header, a box on a pallet, a packed item without its delivery item, weights in two units | 8 of 8 keys unique in this SAP sample. 6 of 8 links hold: 1 shipment item has no header, 1 packed item has no delivery item. RC26: 1 delivery. RC27: 1 item |
| `quality_batch` | 7 | A batch number used by two materials, a reversed delivery, a valuation type in the batch column, a lot without a decision, a lot of an unknown batch | 6 of 6 keys unique in this SAP sample. 10 of 12 links hold: 1 lot names a batch that is not there, and 1 row of the stock table does too (the valuation type). RC28: 1 batch number. RC7: 4 lines take from stock |
| `finance_two` | 6 | An allocation, a plan version, a line in another currency, a line without its header, a partner with two segments, a blocked account over its limit, an account of no business partner | 6 of 6 keys unique in this SAP sample. 3 of 5 links hold: 1 cost line has no header, 1 credit account has no business partner. RC29: 1 line. RC30: 1 line. RC31: 1 partner. RC32: 1 account |
| `projects` | 11 | A late project and one that is finished, a project without a planned finish, a network with its own postings, a plan version, lines of a cost center, a statistical element, an order of a WBS element that is not there | 11 of 11 keys unique in this SAP sample. 12 of 13 links hold: 1 order names a WBS element that is not there. RC13: 4 orders are not production orders. RC17: 2 operations have no actual finish. RC33: 1 element. RC34: 2 elements. RC35: 1 project |
| `planning` | 6 | An item ordered in part, a deleted item, an item closed short, a request for quotation, an item ordered with two purchase orders, an order item that is not there, a requisition that is not there | 6 of 6 keys unique in this SAP sample. 6 of 8 links hold: 1 requisition names a purchase order item that is not there, 1 purchase order item names a requisition that is not there. RC36: 1 item. RC37: 1 item. RC38: 1 item |
| `foreign_trade` | 10 | An item without a commodity code, a material without one, a delivery that is not invoiced, an invoice with its own foreign trade data, a header that is not complete, a delivery whose foreign trade data are not there | 10 of 10 keys unique in this SAP sample. 7 of 8 links hold: 1 delivery names foreign trade data that are not there. RC39: 1 item. RC40: 1 header. RC41: 1 item |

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
| Projects | The hierarchy of WBS elements (`PRHI`), their scheduled dates (`PRTE`), milestones (`MLST`), plan values (`RPSCO`), the budget (`BPGE`, `BPJA`) |
| Purchase requisitions and planning | Account assignment of a requisition (`EBKN`), planned orders (`PLAF`), planned independent requirements (`PBIM`, `PBED`), the MRP lists (`MDKP`, `MDTB`) |
| Foreign trade | Incomplete entries (`EIUV`), the customs documents of SAP Global Trade Services (`/SAPSLL/CUHD`, `/SAPSLL/CUIT`) |
| Service and returns | Contract data (`VEDA`), notification items (`QMFE`), Advanced Returns Management (`MSR_D_HEAD`) |

Service and returns have no module of their own, because no page states the key of a table that the pack lacks. What
the pack holds already carries part of the answer: a sales document says by its category (`VBAK.VBTYP`) whether it is a
return, a credit memo request or a service order, a billing document says whether it is a credit memo, and a quality
notification names its customer and its required end, with the links described under
[Quality and batches](#quality-and-batches). SAP's pages for these are listed under [Sources](#sources).

Seven keys are in the pack although SAP's page lists the fields without calling them the key: `VTTK`, `VEPO`, `COBK`,
`UKMBP_CMS_SGM`, `UKM_TOTALS`, `PROJ` and `PRPS`. The link from a shipment item to its delivery is named from an interface page, and
the columns of `QALS` beside the lot number from SAP's extract. Each note in the module files says so, and
`validate_plan` counts all of them in your rows.

## Sources

Every table, key and link in the seven modules names the public page of SAP Help Portal it comes from, each read on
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
- [Support Content, QALS table](https://help.sap.com/docs/SUPPORT_CONTENT/sewm/4539663230.html)
- [SAP Quality Issue Resolution, Data Transferred from Quality Notifications](https://help.sap.com/docs/SAP_QIR_OD/9d78a549f0274224b103909c5b38bb24/19561ce94ba14e9983e5d0eea0540467.html)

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

**Projects**

- [Support Content, Project System Tables](https://help.sap.com/docs/SUPPORT_CONTENT/prosys/3363506363.html)
- [SAP S/4HANA 2025, DataSource for Project Definition (/CPD/PFP_DS_PROJ)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/d6c1ceb7e0074cd1a8f28dad8a1a649c/a0252fcc24db4a4681d7ab3fa1eeb979.html)
- [SAP S/4HANA 2025, DataSource for WBS Elements (/CPD/PFP_DS_WBS)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/d6c1ceb7e0074cd1a8f28dad8a1a649c/8133c1e25dba4b72b4748ed2e3e3381c.html)
- [SAP BW Content 7.57, DataSource Work Breakdown Structure Element (0WBS_ELEMT_ATTR)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/32c38853630b3d58e10000000a174cb4.html)
- [SAP BW Content 7.57, DataSource Project Definition (0PROJECT_ATTR)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/ffc28853630b3d58e10000000a174cb4.html)
- [SAP BW Content 7.57, DataSource Network number (0NETWORK_ATTR)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/f3c28853630b3d58e10000000a174cb4.html)
- [Support Content, ABAP, Tree ALV (an example program)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523829.html)
- [SAP S/4HANA, supply chain integration add-on for SAP Integrated Business Planning, Maintenance, Repair and Operations-Relevant Key Figure Data Extractors](https://help.sap.com/docs/SAP_S_4HANA_SUPPLYCHAIN_INTEGRATION_ADDON_FOR_SAP_INTEGRATED_BUSINESS_PLANNING/ce74cb613bb44bc1925126c84b191ad9/3f2ab4f50dd140ac81d1d3ed30b9795d.html)
- [Support Content, Planned Cost and Budget - RPSCO Table Details](https://help.sap.com/docs/SUPPORT_CONTENT/prosys/3363505994.html)
- [SAP ERP 6.0, Table COEP](https://help.sap.com/docs/SAP_ERP/0c14fb2ee0f445d292f81a2a77e91bf4/0705d65223141842e10000000a44176d.html)
- [SAP S/4HANA 2025, DataSource for WBS Elements with Dates (/CPD/PFP_DS_WBS_DATE)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/d6c1ceb7e0074cd1a8f28dad8a1a649c/9a0d47fa18dc465e8c6b61dfce570f0d.html)
- [SAP ERP 6.0, Archiving Operative Project Structures (PS-ST-OPR)](https://help.sap.com/docs/SAP_ERP/c6ef916aeac74db0a6bec2142bc00248/87d0b6531de6b64ce10000000a174cb4.html)

**Purchase requisitions**

- [SAP BW Content 7.57, DataSource Purchase Requisition/Planned Records (0DF_IS_DFS_32)](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/a39857a130f74936ae53aed874867dc3.html)
- [Support Content, Important indicators in PR (EBAN) table](https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167298.html)
- [Support Content, Why the material description is presented on the Purchase Requisition's language](https://help.sap.com/docs/SUPPORT_CONTENT/erpscm/3362167777.html)
- [SAP S/4HANA 2025, Information Retrieval for Purchase Requisitions Using MM_EBAN](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/af9ef57f504840d2b81be8667206d485/0463b60fdba2475f805e655a02efca10.html)
- [Support Content, How to analyze Price is not transferred from Purchase requisition to Purchase Order](https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362168386.html)
- [Support Content, Prerequisites for archiving of purchase requisitions](https://help.sap.com/docs/SUPPORT_CONTENT/spmm/3362167756.html)
- [Cross-Plant Planning, Selection of Requirement Coverage Elements](https://help.sap.com/docs/SCMCSCPP/b654ceec39734aca96c6d395cdc7c69f/f39d21900a69431c9a71f12ea897ccc4.html)
- [Support Content, Frequently used database tables and customizing in MRP](https://help.sap.com/docs/SUPPORT_CONTENT/mrp/3138698280.html)
- [Support Content, Tables and programs of planned independent requirements](https://help.sap.com/docs/SUPPORT_CONTENT/erpman/3138697931.html)

**Foreign trade data**

- [Support Content, How to analyse foreign trade data determination in a delivery or billing document](https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915386.html)
- [Support Content, Determination of EIKP and EIPO data](https://help.sap.com/docs/SUPPORT_CONTENT/sd/3362915523.html)
- [SAP S/4HANA 2025, Reclassify Products - Commodity Codes](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/dfb1ceeb602c4a1dbde1171e3493209e/f62fa0573256b576e10000000a4450e5.html)
- [SAP S/4HANA 2025, Intrastat Processing](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/f89cf0387e8a460c8a37990b268da59f/01cdc353b677b44ce10000000a174cb4.html)
- [SAP BW Content 7.57, DataSource Customs Documents (SAP Global Trade Services)](https://help.sap.com/docs/BI_CONTENT_757/7921b85193b54d8a84571b54bcb0dbc8/4f9f313761554218a04e82cf69a44913.html)

**Service and returns** (no module; the pages that say what the pack's tables already tell)

- [SAP S/4HANA, Data Volume in AVL (the sales document categories)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/26c2d5e366bc44c1a98f2a9212a0c49d/b4775d2546c543ec843ab77a34aae63a.html)
- [Support Content, OLI9BW (setup table filling; the billing document categories)](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361382333.html)
- [Support Content, BW-BCT-CS (Customer Service; its source tables)](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361383026.html)
- [SAP ERP 6.0, Archiving in Advanced Returns Management with MSR_TRC](https://help.sap.com/docs/SAP_ERP/78e0627c34ef43879d72718e21ea517b/34b67f5796623925e10000000a4450e5.html)
