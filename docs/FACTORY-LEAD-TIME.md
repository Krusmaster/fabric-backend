# What drives our lead time? A factory, three systems

A worked example for a production manager. The factory is invented, and so is every row: the example is there so you
can follow each step and check each number. The rows come from `fabric_backend/factory_demo.py`, and the numbers on this
page from `fabric_backend/factory_example.py`, which runs Krusgraph on them.

The time link on this page is behind the operator switch `KRUSGRAPH_TIME_LINKS`, which is off by default. Everything up
to "The link no key can make" is what Krusgraph does without it.

## The question

You run a factory with six work centres: saw, press, weld, paint, assembly and test. Orders take longer than they
should. In the corridor the answer is always the same: *it is the paint shop, paint takes for ever.*

You ask your assistant, which has Krusgraph added as a tool: **what drives our lead time?**

## Three systems that do not know each other

![Three systems and how they meet](img/factory-three-systems.svg)

| System | What it knows | In the example |
| --- | --- | --- |
| Sensors on the machines | vibration, temperature and whether the machine runs, every 15 minutes | 32,112 readings in eight weeks |
| The ERP | customers, orders, and manufacturing orders with one operation per work centre | 598 manufacturing orders, 3,244 operations |
| The CRM | accounts, and the cases customers open | 45 accounts, 70 cases |

The order tables have Infor M3's names (`OCUSMA`, `OOHEAD`, `OOLINE`), and the CRM tables have Salesforce's (`Account`,
`Case`). The manufacturing tables and the sensor tables have plain names made up for this page (`mo_head`,
`mo_operation`, `sensor_reading`): compare them with your own. Krusgraph is independent and not affiliated with Infor,
Salesforce or Microsoft.

**The readings must be in a table.** Krusgraph reads tables in a lakehouse, a warehouse, a SQL database or a mirrored
database. It does not read a stream or an eventhouse. Microsoft documents two ways for readings to reach a table:

- An eventstream with a lakehouse as its destination writes the events to a Delta table
  ([Add a lakehouse destination to an eventstream](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/event-streams/add-destination-lakehouse),
  read 1 January 2027). Learn notes that the table's columns are set by the first record.
- An eventhouse with OneLake availability turned on keeps a copy of a KQL table in Delta format, which a lakehouse
  reaches through a shortcut
  ([Turn on OneLake availability for an eventhouse](https://learn.microsoft.com/en-us/fabric/real-time-intelligence/event-house-onelake-availability),
  read 1 January 2027).

## What Krusgraph finds by itself

You name the lakehouse and the three schemas. Krusgraph proposes the keys and the links, and counts each one on the rows.

- **Every table gets a key**, 11 of 11, and each is unique in the rows.
- **Nine links inside the systems**, and all nine hold: reading to machine, case to account, order to customer, order
  line to order and to item, manufacturing order to order and to item, operation to manufacturing order and to work
  centre.
- **The customer across ERP and CRM.** The accounts carry the ERP's customer number in a field of their own. 39 of 39
  accounts with a number find their customer, so Krusgraph offers the link for you to accept. It also shows what is
  left over: one customer with orders has no account.
- **One suggestion to say no to.** The line number of an order happens to be a number that also exists among the reading
  ids. Krusgraph lists it as a candidate with three distinct values behind it, which is not evidence. You leave it.

What it does not find: anything between the sensors and the ERP. No column of a reading holds the key of an operation.

## The link no key can make

A reading belongs to an operation because it was taken **on that machine, while that operation ran**. With the switch
on, Krusgraph looks for that shape: one table with a time and a machine, another with a start, a finish and a machine.
It finds the pair, counts it, and asks two things only you know.

**1. Is it the same machine?** The ERP writes `WC02`. The sensors write `wc-02`. Written as they are, 0 of 6 machines
are the same. With case, spaces, dashes and underscores set aside, 6 of 6 are. Krusgraph shows both counts and asks.

**2. How far apart are the clocks?** The readings' column says UTC in its name; the ERP's columns say nothing. Krusgraph
asks for the number of minutes and takes your answer: 60 here, since the factory's clock is an hour ahead of UTC in
these weeks. The counts cannot settle it, because an hour later there are just as many readings. What the readings say
can: with no shift, 15 % of the readings inside an operation say the machine was idle or stopped; with 60 minutes,
almost none do.

One fixed shift is used for all rows. A period that crosses a change between summer and winter time needs one run for
each side of it.

## Why the readings are counted before they are joined

An operation at the press lasts about two hours, so it meets about eight readings. Join the two tables as they are, and
each operation is there once per reading:

| | Rows | Work hours, summed |
| --- | --- | --- |
| The operations | 3,244 | 5,584.8 |
| Operations joined to readings as they are | 22,313 | 64,815.3 |

The second sum is more than eleven times too large, and nothing in the result says so. The view Krusgraph drafts does
it in the other order: **first** the readings are brought down to one row per operation (how many, the average and the
highest vibration and temperature), **then** that one row is joined to the operation. The view has 3,244 rows, and its
work hours are 5,584.8. The 32 operations without a reading (a sensor was silent for a day and a half) keep their row,
with empty reading columns.

The same view gives each operation two more columns: **work**, from its start to its finish, and **waiting**, from the
latest finish among the earlier operations of the same manufacturing order to its own start. An operation that starts
before an earlier one has finished waits 0, and the answer says how many such operations there are (none in this
sample). If the operations table already has a column with one of the view's names, the view's own column gets `_2`.
Two confirmed links for the same operations table give two views, each with the readings' table in its name.

`create_views` shows the view as a dry run first. It is written only when you call it again with `dry_run=false`, and
only in the views' own schema.

## The answer

![Lead time split into work and waiting](img/factory-lead-time.svg)

**A third of the lead time is waiting.** A manufacturing order takes 13.8 hours from release to finish, on average:
9.3 hours of work and 4.4 hours of waiting.

**One work centre stands out.** The press has 8 % of the operations and 80 % of the waiting between operations.
Orders that pass the press take 19.4 hours; the others take 9.6 hours.

**The paint shop is not it.** Paint does have the longest work per operation, 3.99 hours, which is why it gets the
blame. But an operation waits 0.19 hours in front of it. The numbers do not support the corridor's answer.

**Five customers hold most of the waiting.** They buy mostly pressed items, and together they hold 81 % of the waiting
hours. One of the five is the customer without an account in the CRM, so a list made in the CRM alone would miss it.
The CRM agrees from its side: 22 of the 25 "Where is my order?" cases come from the other four.

**Something to look at before a stop.** In the 24 hours before the press stopped, its vibration while running averaged
4.94 mm/s; at other times 2.19. Its temperature was the same in both.

## What this shows, and what it does not

These numbers show what goes together. They do not show why. Waiting piles up in front of the press, and the press
stopped five times: that fits, and it is still not a cause until somebody has looked. Five stops are also few.

Krusgraph lists three things a person can decide, each with what to check first:

| You could | Check first |
| --- | --- |
| Look after the press before its next stop | Ask the people at the press what happened at each stop. A rise in vibration before a stop is a sign to look at, not a cause. |
| Move or re-plan operations that need not pass the press | Ask planning which operations can run elsewhere, and what that does to the other queues. |
| Tell the five customers whose orders wait the most | Compare with the delivery dates promised to them: an order can wait and still be on time. The customer without an account is not reached through the CRM. |

## Want to look deeper?

With the time link confirmed, `analysis_plan` also says which deeper analyses these rows support, by fixed rules over
counts. They are suggestions: Krusgraph drafts no notebook for these four, and runs none.

| Analysis | Do the rows support it? | Why |
| --- | --- | --- |
| What goes together with long lead time | Yes | 598 orders with a start and a finish; it starts at 200. Descriptive: shares and averages, no model. |
| An early sign before a stop | Partly | 13 stops, at most 5 on one machine; a model starts at 20 on one machine. What the rows support is a comparison a person reads. |
| A forecast of the load per machine | No | 7.3 weeks of operations; a forecast starts at 30 weeks. |
| Customers grouped by delay | Yes | 40 customers with orders (it starts at 30) and 598 orders. |

The thresholds are those of Krusgraph's analysis notebooks, described in [ADVANCED-ANALYTICS.md](ADVANCED-ANALYTICS.md).

## The steps, as tool calls

1. `plan_backend` and `validate_plan` on the three schemas: the keys and links, counted.
2. `suggest_relationships`: with the switch on, the answer has a `time_links` part with the counts, the two questions
   and the entry that says yes.
3. `create_views` with that entry in `confirmed`, `shift_minutes` filled in: the dry run shows the view. Once more with
   `dry_run=false` writes it.
4. `analysis_plan` with the same entry: waiting and work per work centre and per customer, the three options, and the
   four deeper analyses.

The entry:

```json
{"time": {"event": "iot.sensor_reading", "at": "reading_time_utc",
          "interval": "m3.mo_operation", "from": "started_at", "to": "finished_at",
          "on": ["machine_id", "work_centre"], "shift_minutes": 60}}
```

## What it does not do

- **It does not know a column's time zone.** It asks, and uses the one shift you give.
- **It does not read whole-number dates as times.** An ERP that stores 20261102 and 1430 in two number columns needs a
  timestamp column first.
- **It does not read a stream.** The readings are in a table.
- **It does not handle readings every second for a year in one view.** The view counts readings per operation each
  time it is read; bring long histories down to minutes first.
- **It does not say why.** See above.

## Try it

```
python -m fabric_backend.factory_demo --ipynb factory_demo.ipynb
```

Import the notebook in Fabric. As it is, it only counts; with `DRY_RUN = False` it writes the three schemas `iot`, `m3`
and `sfdc` to the attached lakehouse.

Infor M3 and Salesforce are trademarks of their owners. Krusgraph is independent and not affiliated with Infor,
Salesforce or Microsoft.
