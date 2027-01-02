# SAP inventory, warehouse (EWM) and production

The SAP pack knows sales, purchasing, finance, pricing and the business partner ([SAP.md](SAP.md)). Three more modules
cover what happens to the goods: stock and goods movements, the warehouse in SAP Extended Warehouse Management (EWM), and
production orders. The order master, the operations and plant maintenance are
[further down](#deeper-production-and-maintenance). They are behind the operator switch `KRUSGRAPH_SAP_MODULES`, which is off by default. With it off,
nothing on this page applies and every answer is as before.

This page is written for a person who knows the warehouse or the books, not the tables. Each part says what the tables
are, which keys to expect, what makes a total wrong, and which questions the tables can answer.

Krusgraph reads tables that are already in Microsoft Fabric. A pack is not a connector: it brings no data out of SAP.
Krusgraph is independent and not affiliated with SAP.

The same switch turns on seven more modules, which have a page of their own: the classic warehouse (SAP ERP Warehouse
Management, the older relative of EWM), shipments and handling units, quality and batches, cost postings and credit,
projects, purchase requisitions and foreign trade data
([SAP-MODULES-MORE.md](SAP-MODULES-MORE.md)).

- [Inventory: stock and goods movements](#inventory-stock-and-goods-movements)
- [Warehouse: SAP EWM](#warehouse-sap-ewm)
- [Production orders](#production-orders)
- [Turning it on, and the samples](#turning-it-on-and-the-samples)
- [Deeper production, and maintenance](#deeper-production-and-maintenance)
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

## Deeper production, and maintenance

Round SAPPLANT1 (2 January 2027) adds the order master and the operations to the production module, and a module for
plant maintenance. Both are behind the same switch, `KRUSGRAPH_SAP_MODULES`, and nothing here has been run against an
SAP system. A table is in the pack only when a page of SAP Help Portal that was opened names what identifies its rows.
For most of these tables the page names the identifying field and reads the table by it without using the word key; the
last column says which, and `validate_plan` counts every key in your rows.

### Production: the order hub, operations and the work centre

| Table | A row is | Key in the pack | What the page read says |
| --- | --- | --- | --- |
| `AUFK` | An order of any kind | `MANDT`, `AUFNR` | identified by `AUFNR`, joined from `AFKO` on it; not called a key |
| `AFVC` | An operation of an order | `MANDT`, `AUFPL`, `APLZL` | named as the fields that identify an operation |
| `AFVV` | The same operation: quantities, dates, work | `MANDT`, `AUFPL`, `APLZL` | read by these fields; not called a key |
| `CRHD` | A work centre | `MANDT`, `OBJTY`, `OBJID` | read by these fields, not called a key; `ARBPL` with `WERKS` is called its semantic key |

`AUFK` is one table for every kind of order. The order category `AUTYP` says which: 01 internal order, 04 CO production
order, 05 product cost collector, 06 QM order, 10 PP production order, 20 network, 30 maintenance order, 40 process
order. `AFKO`, `AFVC`, `AFVV` and `AFRU` hold rows of several of these kinds.

Links the module adds, each with its page in `production.json`:

- `AFKO` (MANDT, AUFNR) to `AUFK` (MANDT, AUFNR), one-to-one.
- `AFVV` (MANDT, AUFPL, APLZL) to `AFVC` (MANDT, AUFPL, APLZL), one-to-one.
- `AFRU` (MANDT, AUFPL, APLZL) to `AFVC` (MANDT, AUFPL, APLZL), many-to-one. A confirmation entered for the whole order names no operation.
- `AFVC` (MANDT, ARBID) to `CRHD` (MANDT, OBJID), many-to-one, where `CRHD.OBJTY` is `A`. The work centre with object type A (CRHD.OBJTY). An operation without a work centre leaves ARBID at zero.
- `AFVC` (MANDT, WERKS) to `T001W` (MANDT, WERKS), many-to-one. The plant the operation is carried out in.
- `AUFK` (MANDT, WERKS) to `T001W` (MANDT, WERKS), many-to-one. An order without a plant (an internal order, for one) leaves WERKS blank.
- `AUFK` (MANDT, KDAUF) to `VBAK` (MANDT, VBELN), many-to-one. Only orders made for a sales order; the others leave KDAUF blank.
- `AUFK` (MANDT, KDAUF, KDPOS) to `VBAP` (MANDT, VBELN, POSNR), many-to-one. Only orders made for a sales order item; the others leave KDAUF and KDPOS blank.

From an order to its operations there is no key link in the pack: `AFKO.AUFPL` is the number the operations carry
(`AFVC.AUFPL`), but it is not the key of either table. Join on it yourself, as SAP's example programs do; `join_path`
does not propose it.

#### The traps

- **AUFK is every kind of order.** AUFK holds internal orders, production and process orders, networks, maintenance and quality orders in one table, and AFKO, AFVC, AFVV and AFRU hold the rows of several of these kinds too. The order category AUFK.AUTYP tells them apart: 10 is a production order, 40 a process order, 30 a maintenance order, 20 a network, 01 an internal order. A count of orders, operations or hours without that filter mixes the factory with maintenance and cost collection.
- **An operation already holds its confirmed total.** AFVV carries what has been confirmed for an operation so far (yield LMNGA, scrap XMNGA, rework RMNGA); AFRU carries each confirmation. Partial confirmations and the final one add up to that total, so the two are the same quantity seen twice: use one of them. A progress confirmation is different again: it states the total produced so far, not the quantity since the last confirmation, so adding progress confirmations counts the early pieces several times.
- **Yield, scrap and rework are three quantities.** A confirmation splits what was made into yield, scrap and rework. The operation quantity (AFVV.MGVRG) less the yield is not what is left to make: scrap has used up material and time and will not be delivered. Planned scrap (AFVV.ASVRG, AFKO.GASMG) is part of the plan, so an order can be on plan and still deliver less than its operation quantity.
- **The operation's unit is not always the order's.** AFVV's quantities are in the operation's unit (MEINH), the order item's in its own (AFPO.MEINS). An operation that works in sheets for an order counted in pieces cannot be compared with the order quantity, or added to another operation's, without the conversion.
- **Late against which date.** An order has basic dates (AFKO.GSTRP, GLTRP), scheduled dates (GSTRS, GLTRS) and actual dates (GSTRI, GETRI); an operation has its latest scheduled finish (AFVV.SSEDD) and its actual finish (IEDD). An order can be late against the basic finish and on time against the scheduled one. An operation that is not finished has no actual finish: it is late when its scheduled finish has passed, and a comparison of two dates leaves it out.
- **Confirmed is not received.** AFPO.WEMNG is what has been received into stock for the order item, AFVV.LMNGA what the last operation confirmed as yield. They differ while pieces wait for the goods receipt, and one can be corrected without the other. Say which one 'made' means.

#### Questions these tables answer

- *Which orders are late, and at which operation*: `AUFK` with `AUTYP` 10 or 40, `AFKO` for the dates, `AFPO` for what
  is still to receive, and the operations of `AFVV` without an actual finish whose scheduled finish has passed.
- *Planned against confirmed quantity and time*: `AFVV` per operation (`MGVRG` against `LMNGA`, `XMNGA`, `RMNGA`;
  planned work `ARBEI` against confirmed work `ISMNW`, in the unit `ARBEH`).
- *Which customer order waits*: `AUFK.KDAUF` and `KDPOS` to the sales order item, and on to the customer.

#### Not in the pack, and why

No page that was opened states the key of the bill of material's header and items (`STKO`, `STPO`, `STAS`), of the
routing (`PLKO`, `PLPO`, `PLAS`, `MAPL`) or of the planned order (`PLAF`). The pages read show SAP's example programs
reading them by several columns, and one page calls `PLNKN` the third key field of `PLPO`, which is not the whole key.
They are left out and read by the general rules, as any unknown table is.
The order's own copy of its routing is in the pack: the operations in `AFVC` and `AFVV`.

### Maintenance: notifications, orders, equipment and places

| Table | A row is | Key in the pack | What the page read says |
| --- | --- | --- | --- |
| `QMEL` | A notification of any kind | `MANDT`, `QMNUM` | called the key |
| `QMIH` | The notification's maintenance data: the breakdown | `MANDT`, `QMNUM` | `QMNUM` named as its notification number; not called a key |
| `AFIH` | A maintenance order | `MANDT`, `AUFNR` | `AUFNR` named as its order number; not called a key |
| `EQUI` | A piece of equipment | `MANDT`, `EQUNR` | `EQUNR` named as its equipment number; not called a key |
| `EQUZ` | A period of a piece of equipment: where it was | `MANDT`, `EQUNR`, `DATBI`, `EQLFN` | read in this order by SAP's own extractor; not called a key |
| `ILOA` | A location and account assignment | `MANDT`, `ILOAN` | joined from `EQUZ` on `ILOAN`; not called a key |
| `IFLOT` | A functional location | `MANDT`, `TPLNR` | `TPLNR` named as its functional location; not called a key |

Links the module adds, each with its page in `maintenance.json`:

- `QMIH` (MANDT, QMNUM) to `QMEL` (MANDT, QMNUM), one-to-one.
- `QMIH` (MANDT, EQUNR) to `EQUI` (MANDT, EQUNR), many-to-one. A notification for a functional location alone, and a quality notification, leave EQUNR blank.
- `AFIH` (MANDT, AUFNR) to `AUFK` (MANDT, AUFNR), one-to-one.
- `AFIH` (MANDT, EQUNR) to `EQUI` (MANDT, EQUNR), many-to-one. An order for a functional location alone leaves EQUNR blank.
- `EQUZ` (MANDT, EQUNR) to `EQUI` (MANDT, EQUNR), many-to-one.
- `EQUZ` (MANDT, ILOAN) to `ILOA` (MANDT, ILOAN), many-to-one.
- `ILOA` (MANDT, TPLNR) to `IFLOT` (MANDT, TPLNR), many-to-one. Equipment that is not installed at a functional location leaves TPLNR blank.

`QMEL` is shared with quality and service notifications; the notification type `QMART` tells them apart, by the
customer's own list of types. A module about quality notifications refers to the same `QMEL`.

#### The traps

- **QMEL is every kind of notification.** Maintenance, quality and service notifications are rows of the same tables (QMEL, with items, causes, tasks and activities beside it). The notification type QMART says which, and the types are the customer's own list. A count of notifications, or of breakdowns, without that filter mixes a stopped machine with a customer complaint.
- **A breakdown that has not ended has no end.** Usually only the start of the malfunction and the breakdown indicator are entered when the notification is created; the end and the downtime come later. Until then the end date is empty and the duration is zero or empty: a sum of durations counts the machine that is still standing as no downtime at all, and an average over the rows is too low.
- **Not every notification is a breakdown.** QMIH.MSAUS is the breakdown indicator, set by the person who enters the notification. A notification can have a malfunction start and end without it (the machine ran on), and a real stop can lack it because nobody ticked the box. 'Which machine stops most' by the indicator and by the dates are two different lists: say which one it is.
- **The downtime has a unit of its own.** The system works out the downtime in hours from start and end, but another unit can be entered and then holds for that notification. The duration column is a number beside a unit column: a sum over notifications in hours and in minutes or days is not a number of hours. Convert by the unit, or work the duration out from the start and end yourself.
- **Start and end are a date and a time in two columns.** The start of a malfunction is a date (AUSVN) and a time (AUZTV), the end likewise (AUSBS, AUZTB). A difference of the dates alone gives zero for a stop within one day and a whole day for a stop across midnight. Put date and time together before subtracting.
- **A piece of equipment is in several places over time.** Equipment can be installed at different functional locations in the course of its life, with periods when it is not installed at all. EQUZ has one row per such period (DATAB to DATBI) and leads to the location of that period. Joining equipment to its location without a date gives one row per period: every stop and every cost of that machine is then counted once per place it has ever been.
- **A maintenance order is an order among the others.** A maintenance order has its row in AFIH and also in AUFK and AFKO, its operations in AFVC and AFVV beside production orders. Order category 30 (AUFK.AUTYP) keeps the maintenance orders. Hours summed over the operations without that filter are the factory's and the maintenance crew's together.

#### Questions these tables answer

- *Which machine stops most, and for how long*: `QMIH` per `EQUNR`, after choosing between the breakdown indicator
  and the dates, with the duration worked out from start and end, or converted by its unit.
- *Where was the machine then*: `EQUZ` for the period the date falls in, `ILOA` and `IFLOT` for the place.
- *Which maintenance orders were there for it*: `AFIH` per `EQUNR`, with the order's dates in `AFKO`.

#### Not in the pack, and why

- **From a notification to its order.** The released view of maintenance notifications lists an order number, but no
  page opened names the table column, so the pack has no link between `QMEL` or `QMIH` and `AFIH`.
- **From a notification or an order to its place.** Both have location data in `ILOA`; no page opened names the column
  that leads there. The place is reached through the equipment and the date instead.
- **From a machine to the production orders it held up.** A notification names a piece of equipment; an operation
  names a work centre. No key joins them. A released view of a technical object's location data lists the object ID of
  a PP work centre, so a system can carry that assignment, but no page opened names the table column, and whether it is
  filled is the customer's own practice. See the next part.
- **The same stop reported twice.** No page read says how SAP treats it. RC21 is this project's own count.

### From a stopped machine to the orders that waited: through a machine and a time

Where no key leads from the stop to the order, the link is the machine and the time: the stop began while the
operation was running on that machine. That is the shape `KRUSGRAPH_TIME_LINKS` already handles (rule T1,
[FACTORY-LEAD-TIME.md](FACTORY-LEAD-TIME.md)): an event table with one time and a machine, an interval table with a
start, an end and a machine. SAP keeps a date and a time in two columns, which the rule does not read, so the tables are
prepared first: one timestamp per pair, and the plant's own name of the machine on both sides. In the `maintenance`
sample these are `stop_events` and `operation_times`. That equipment 10000001 and work centre `PRESS-01` are the same
machine is the plant's own list there, not a key of SAP's.

On the sample the rule proposes `stop_events.stopped_at` inside `operation_times.started_at` to `finished_at`, on
`machine`. The counts come before anything is linked: 7 stops and 7 operations; the machine is written the same on
0 of 3 machines and is the same on 3 of 3 once both are trimmed, upper case and without spaces and dashes (`Press 01`,
`PRESS-01`); 5 operations had a stop begin while they ran, in 6 pairs, because one operation has 2 stops: the
one reported twice. 1 stop fell in no operation. A person is then asked two things: whether it is the same machine, and how many
minutes apart the two clocks are. Nothing is linked without that answer.

| Order | Operation | Machine | Stops that began during it | Customer |
| --- | --- | --- | --- | --- |
| 1000001 | 0010 | `SAW-01` | 1 | Alpha AB |
| 1000001 | 0020 | `PRESS-01` | 2 (one stop, reported twice) | Alpha AB |
| 1000002 | 0020 | `PRESS-01` | 1 | Bravo AB |
| 1000002 | 0030 | `PRESS-01` | 1 | Bravo AB |
| 1000003 | 0010 | `PRESS-01` | 1 | none: made for stock |

The link says which orders were on the machine when it stopped, and through `AUFK.KDAUF` which customers they were
for. It does not say the stop made them late: that is for a person to judge, with the operation's own dates.

### The row checks and the two samples

With `KRUSGRAPH_ROW_CHECKS=1` as well, `validate_plan` counts these. Each is a count, never a value, one statement per
table (`fabric_backend/sap_plant.py`).

| Rule | Table | What is counted |
| --- | --- | --- |
| RC13 | `AUFK` | Orders that are neither production nor process orders (`AUTYP` other than 10 and 40) |
| RC14 | `AFRU` | Confirmations that were cancelled, and the rows that cancel them (`STOKZ`, `STZHL`) |
| RC15 | `AFVV` | Operations with confirmed scrap (`XMNGA`) |
| RC16 | `AFVV` | The number of different units the operations' quantities are in (`MEINH`), when more than one |
| RC17 | `AFVV` | Operations without an actual finish (`IEDD`): a comparison of two dates leaves them out |
| RC18 | `QMIH` | Breakdowns without an end (`MSAUS` set, `AUSBS` empty) |
| RC19 | `QMIH` | Notifications with a malfunction start but no breakdown indicator |
| RC20 | `QMIH` | The number of different units the breakdown durations are in, when more than one |
| RC21 | `QMIH` | Stops on more than one notification (same equipment, start date and time): a candidate to look at |
| RC22 | `EQUZ` | Pieces of equipment with more than one time segment: a join without a date repeats them |

No rule joins two tables, so confirmations added to the operation's own total have no rule: that one is a trap and a
number of the sample.

```bash
python -m fabric_backend.sap_plant_demo maintenance
```

Every row is invented; none comes from an SAP system. The day the numbers are asked on is fixed at 2026-12-18.

| Sample | Tables | What is planted | What the check finds |
| --- | --- | --- | --- |
| `production_orders` | 12 | A maintenance and an internal order in `AUFK`; a late order for a customer; a final confirmation cancelled and entered again with scrap; three units; an open maintenance operation | 12 of 12 keys unique in this SAP sample. 14 of 14 links hold. RC13: 2 of 6 orders are of another kind. RC14: 2 of 11 confirmations. RC15: 1 operation with scrap. RC16: 3 units. RC17: 3 of 8 operations without an actual finish |
| `maintenance` | 15 | A breakdown without an end; a stop reported twice; a duration in minutes; a stop across midnight; a stop without the indicator; a robot that moved; a quality notification | 13 of 13 keys unique in this SAP sample (`stop_events`, `operation_times` are prepared tables without a key of their own). 13 of 13 links hold. RC13: 2 of 5 orders are maintenance orders. RC18: 1. RC19: 1. RC20: 2 units. RC21: 1 of 6 stops. RC22: 1 of 3 pieces of equipment |

What the numbers say on `production_orders`:

- **Orders.** 6 rows in `AUFK`, 4 of them production or process orders. 1 is late against its basic finish with nothing
  received, and it is for a customer: order 1000001, sales order 501, Alpha AB, standing at operation 0030. 1 more
  finished after its scheduled finish; nobody waits for it.
- **Late operations.** 2 without the order category, 1 with it: the other is the maintenance order's.
- **One operation, counted three ways.** Operation 0020 planned 100. `AFVV` says 98 yield and 2 scrap. `AFRU` has
  5 rows for it: 138 summed plainly, 98 without the cancelled row and the row that cancels it. Added
  to the operation's own total, 196.
- **Hours.** Order 1000001 planned 7 hours and has 5.5 confirmed. Over all confirmations 18.5 hours; 16.5 without
  cancelled work; 13.5 once the maintenance order is taken out too.

What the numbers say on `maintenance`:

- **Notifications.** 8 in `QMEL`, 7 of them of the maintenance type.
- **Which machine stops most.** By the breakdown indicator: press 5, robot 1. By the dates: press 5, robot 1,
  saw 1.
- **For how long, the press.** The duration column summed: 99, which is hours and minutes added together. Converted
  by the unit: 10.5 hours. From start and end: 10.5 hours for the stops that have ended; by the dates alone
  24. Each stop once: 7.5 hours. With the stop that has not ended, measured to 18 December 08:00: 31.5 hours.
- **The robot that moved.** Joined to its time segments without a date its one stop is 2 rows; on the date it is 1,
  at `PL1-PAINT-B`.

### Sources of this part

Each was read on 1 or 2 January 2027; the module files hold what each page says. The six pages of the first
production tables are listed under Sources below.

**Production, added**

- [SAP S/4HANA 2025 FPS02, Orders and Networks (the order categories)](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8fbeed5f2046489696a50ac7fd76f9c6/bfc34b6f7cd844c68cdac53080fd4bb4.html)
- [supply chain integration add-on for SAP Integrated Business Planning, Maintenance, Repair and Operations-Relevant Key Figure Data Extractors (source table and field of each value)](https://help.sap.com/docs/SAP_S_4HANA_SUPPLYCHAIN_INTEGRATION_ADDON_FOR_SAP_INTEGRATED_BUSINESS_PLANNING/ce74cb613bb44bc1925126c84b191ad9/3f2ab4f50dd140ac81d1d3ed30b9795d.html)
- [Support Content, Plant Maintenance Update Network Program (an example program that reads the order tables)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523764.html)
- [Support Content, Process Orders Variance Report (an example program)](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523733.html)
- [SAP S/4HANA 2025 FPS02, CDS view I_ManufacturingOrderOperation, and SAP ERP 6.0, base table of DataSource 0NETWORK_JV_ATTR](https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/ee6ff9b281d8448f96b4fe6c89f2bdc8/afa5a1dc1d81424784b89e079cec0b48.html)
- [Production Controlling Cockpit 2025.1, key figure formulas (Quantity, Scrap, Schedule deviation, Lead time, Execution time)](https://help.sap.com/docs/SCMCSMLM/30a17d2e0ca94c9dbf22cff7767c78ae/10d43c9079f01014becffb4ca746ffe7.html)
- [BI Content 7.57, DataSource 0NETWORK_ATTR (table of origin per field)](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/f3c28853630b3d58e10000000a174cb4.html)
- [SAP S/4HANA Cloud Public Edition, Standard Value Help for Work Center by Semantic Key](https://help.sap.com/docs/SAP_S4HANA_CLOUD/c0c54048d35849128be8e872df5bea6d/472633aaf0e0452db48dd0e35475a086.html)
- [SAP ERP 6.0, Example: Canceling Confirmations, and Progress Confirmation](https://help.sap.com/docs/SAP_ERP/bfece09273bd474d82fdd97bae070c25/3d04b753128eb44ce10000000a174cb4.html)
- [SAP HANA Live for SAP Business Suite, Network Activity Confirmation (the view's filter on AFRU)](https://help.sap.com/docs/SAP_HANA_LIVE/e31f67ce301b459b81a0c92d3b51d65b/4010cc5158108873e10000000a44538d.html)
- [Support Content, Production order: status DLV and indicator Delivery completed](https://help.sap.com/docs/SUPPORT_CONTENT/prodord/3138697826.html)
- [Support Content, a list of plant maintenance and order tables with their descriptions](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523711.html)

**Maintenance**

- [SAP ERP 6.0, Define Batch-Related Object Types and Parameters (table and key fields per object)](https://help.sap.com/docs/SAP_ERP/3db8848948314edeabbea684714e1055/bbfeb753128eb44ce10000000a174cb4.html)
- [BI Content 7.57, DataSource Maintenance Notifications (2LIS_17_I0NOTIF), table of origin per field](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/3b469426ef434c0d99301a4c3d42245d.html)
- [BI Content 7.57, DataSource Actual Downtime for Network Objects (0PP_PN_3), table of origin per field](https://help.sap.com/docs/BI_CONTENT_757/c57a0eb22370449090815d4484235b08/3d2212cfe115446a95c95c67d4cf3c32.html)
- [SAP ERP 6.0, Entering Breakdown Data and Duration](https://help.sap.com/docs/SAP_ERP/ad9172eb200e421bb346420d437c6739/df84c1536ca9b54ce10000000a174cb4.html)
- [SAP ERP 6.0, archiving of maintenance notifications (PM_QMEL) and of quality notifications (QM_QMEL): the tables of each](https://help.sap.com/docs/SAP_ERP/6b3a5121e7254d7684a1ddbe2e96bf0e/60adb6531de6b64ce10000000a174cb4.html)
- [BI Content 7.57, DataSource Planned Costs Maintenance from Orders and Notifications (0PM_PRM_PLCS_2), table of origin per field](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/fb8f36c26e5f456b95f7aea840e62df3.html)
- [Support Content, 2LIS_17_I3xx (plant maintenance): the source tables of the order DataSources](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361383037.html)
- [BI Content 7.57, DataSource Equipment Number - Linear Asset Attribute Data (0EQUIPMENT_ATTR_EAML), table of origin per field](https://help.sap.com/docs/BI_CONTENT_757/9c73d7ba21854ef6be678402913647c3/1d02b0ec0a124bc9bb585c69c7d8ad16.html)
- [Support Content, Object Link search in EasyDMS (object, table and field)](https://help.sap.com/docs/SUPPORT_CONTENT/sapdms/3363506544.html)
- [BI Content 7.57, State of Repair History of Equipment (time-dependent data from EQUZ), and SAP ERP 6.0, Equipment at Functional Locations](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/6c822037077344639e735085ec016b64.html)
- [Support Content, DataSource 0PM_DSMNTL (how the extractor reads where equipment was installed)](https://help.sap.com/docs/SUPPORT_CONTENT/bwdabc/3361385709.html)
- [BI Content 7.57, DataSource Functional Locations (0DF_IS_DFS_56), table of origin per field](https://help.sap.com/docs/BI_CONTENT_757/f31040d0f1c14fd8ac4752828c3bc668/10e9ff9614584db4b01dd9181373e6ba.html)
- [Support Content, a list of plant maintenance and order tables with their descriptions](https://help.sap.com/docs/SUPPORT_CONTENT/abap/3353523711.html)

The catalogue entries of released views on SAP Business Accelerator Hub (api.sap.com) were read on 2 January 2027 for
their field lists. They list no keys and no table columns, so nothing in the pack rests on them alone.

## Sources

Every table, key and link in the first three modules names the public page of SAP Help Portal it comes from, each read on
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
