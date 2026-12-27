# SAP S/4HANA or SAP ECC

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** ERP. **Keys:** `KNA1`: `MANDT` + `KUNNR`; the pack's keys. **Switch:** –.

**In depth:** [SAP pack](../SAP.md), [SAP CSN](../SAP-CSN.md), [SAP CDS views](../SAP-CDS.md), [SAP mirroring](../SAP-MIRRORING.md).

## What Krusgraph knows

The SAP pack (keys with `MANDT`, the order-to-cash, procure-to-pay and finance links, variants and traps), the released CDS views and SAP CSN; `KNA1` is a customer master in the match.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring through SAP Datasphere (I4) | S/4HANA, ECC and BW through SAP Datasphere with Premium Outbound Integration | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sap) | L | 22 Dec 2026 (round SRC2, in the source card) |
| Copy job or pipeline (I5) | SAP Table (application or message server) and SAP HANA as sources; SAP BW Open Hub | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Dataflow Gen2 | SAP HANA, SAP BW Application and Message Server | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Gateway | a source on premises is reached through an on-premises data gateway | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/data-source-management) | L | 22 Dec 2026 (round SRC2, in the source card) |
| Third party | extraction tools from other vendors; which routes a licence allows is decided by SAP's terms | – | – | not read |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)): orders (`VBAK`) under the customer
- **Customer 360 and Quote to cash** (`gold.customer_360`, `gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`), behind `KRUSGRAPH_CROSS_PRODUCTS`, over the shared customer ([DATA-PRODUCTS-ACROSS-SYSTEMS.md](../DATA-PRODUCTS-ACROSS-SYSTEMS.md)): billing documents (`VBRK`)
- **Products and suppliers across systems**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `MARA` (products), `LFA1` (suppliers)

## Flow sketch

```mermaid
flowchart LR
  S["SAP S/4HANA or SAP ECC"] --> P["Mirroring via Datasphere, or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
