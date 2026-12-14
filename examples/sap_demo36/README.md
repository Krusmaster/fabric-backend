# sap_demo36: a small CSV sample of the 36-month synthetic SAP demo

Synthetic, SAP-shaped, not SAP data: every name, address and e-mail address is made up (example.com). These files are
the rows of the first four customers (their master data, orders, deliveries, invoices, document flow and partners) of
`fabric_backend/sap_demo36.py` with seed 36, plus T001 and TVKO; `tests/test_ap2_sap_demo36.py` checks that they are
what the generator writes. The full data (about 130 000 rows in 17 tables) is never committed: the generator makes it
in a second, and the Fabric notebook writes it into a schema of its own (`docs/ANALYSIS-PLAN.md`, section 6).

    python -m fabric_backend.sap_demo36 --sample examples/sap_demo36     # write these files again
    python -m fabric_backend.sap_demo36 --ipynb sap_demo36.ipynb         # the notebook to import in Fabric

`rules/` holds the business-rules extension (round SR2, `sap_demo36.rules_tables`): synthetic rows of the Data
Dictionary tables `DD02L`, `DD03L`, `DD08L` and `DD05S` for the demo's tables, and a customer table `ZORDER_EXT` that
the SAP pack does not know. The extension also adds a second client (`200`) and gaps planted on purpose (a field the
dictionary names that has not landed, an include row, an inactive version, check tables that have not landed, a
customer with no order); `sap_demo36.rules_planted()` gives the counts the check should find. Since round SR3 it also
adds the process flow's rows: `VBFA` rows from delivery to invoice, the accounting document on `VBRK` (`BELNR`,
`GJAHR`) and `BKPF`, and planted flow gaps (`sap_demo36.FLOW_PLANTED`; `flow_planted()` gives the counts). Since round
SR4 it adds the texts and customizing tables `DD04T`, `DD07T`, `TVAK`, `TVAKT`, `TVAP` and `TVAPT` (texts in this
file's own words, English and German), order types and item categories on the rows, and planted gaps
(`sap_demo36.TERMS_PLANTED`; `terms_planted()` gives the counts). Only the dictionary, text and customizing rows and the
Z table are in this folder. `tests/test_sr2_ddic.py`
checks that these files are what the generator writes. The notebook above does not write the extension.

    python -m fabric_backend.sap_demo36 --rules-sample examples/sap_demo36/rules     # write these files again
