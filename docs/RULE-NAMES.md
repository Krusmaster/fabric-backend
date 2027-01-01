# Rule names: what K2, M1 or P4 means, and where it is defined

Round DOCTRUE1, 27 December 2026. For anyone who meets a short code such as `K5`, `X3` or `D0` in an answer, a card or a
page and wants to know which rule it is. Each row names one family of rules, what it is about, and the page and the
code that define it.

A code on its own is not unique across Krusgraph: `N1` is one thing in a record match and another in a change to a data
product. The family is given by where you met it. The last section lists the codes that are used twice.

## In a plan

| Codes | About | Read more | In the code |
| --- | --- | --- | --- |
| K0–K6 | How a table got its key. K6 counts the rows; the others read names and declared keys | [INFERENCE.md](INFERENCE.md) | `infer.RULES` |
| R0–R6 | How a link between two tables was found. R5 and R6 count the rows | [INFERENCE.md](INFERENCE.md) | `infer.RULES` |
| X2, X3, X4 | A link between two schemas of one item: proposed by name (X2), accepted after counting (X3), accepted by a weaker name after counting (X4) | [MULTI-SOURCE.md](MULTI-SOURCE.md) | `cross_links.py` |
| `SAP pack` and the other packs | A key or link a knowledge pack knows, with its source | [PACKS.md](PACKS.md) | `sap_pack.py` |
| `confirmed`, `decided` | A link a person gave, or a decision a team recorded | [DECISION-RULES.md](DECISION-RULES.md) | `decisions.py` |

X0 and X1 are designed and not built ([MULTI-SOURCE.md](MULTI-SOURCE.md)). M4 (the same column name and nothing counted) is
named in [COMBINE-SOURCES.md](SMOOTH/COMBINE-SOURCES.md) only to say that it is never used for a match.

## Across systems

| Codes | About | Read more | In the code |
| --- | --- | --- | --- |
| M0, M1, M2 | One customer, product or supplier in two systems, matched on a key | [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md) | `cross_match.py` |
| M5, M6 | The same by name or web domain: for a person to review, never joined by a rule | [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md) | `cross_match.py` |
| D0, D1 | One document that became another in the next system | [MULTI-SOURCE.md](MULTI-SOURCE.md) | `document_links.py` |
| D3, D4 | A payment to an invoice: by its reference, or by the invoice number in free text (review only) | [PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md) | `payment_refs.py` |
| PR1–PR9 | What is wrong with a payment, a reference or an invoice; PR8 lists the credit notes, PR9 a payment that may be in two files | [PAYMENT-REFERENCES.md](PAYMENT-REFERENCES.md) | `payment_refs.py` |
| C1 | A column bound to a shared code list (currency, country, unit, date) | [CODE-LISTS.md](CODE-LISTS.md) | `code_lists.py` |
| Z1 | Leading zeros lost on one side of a link, counted by padding | [LOST-ZEROS.md](LOST-ZEROS.md) | `lost_zeros.py` |
| S1, `ID`, `NAME`, `DOMAIN` | How a value is cleaned before the comparison | [XSYS1-DESIGN.md](XSYS1-DESIGN.md) | `cross_match.py` |

## In the data and the files

| Codes | About | Read more | In the code |
| --- | --- | --- | --- |
| P1–P6 | A column that looks like personal data by its name, and which kind | [the README](../README.md), "Personal data" | `privacy.py` |
| P7 | A bank account number, with the bank file pack only | [BANK-FILES.md](BANK-FILES.md) | `bank_files.py` |
| L1–L7 | A finding in a SIE type 4 file; L7 compares it with the ledger it came from | [SIE4.md](SIE4.md) | `sie4.py`, `sie_ledger.py` |
| EI1–EI6 | A finding in a Peppol invoice | [PEPPOL.md](PEPPOL.md) | `peppol.py` |
| N1–N4 | How `match_records` cleans a value | [LIVE-TEST-MATCH-RECORDS.md](LIVE-TEST-MATCH-RECORDS.md) | `record_match.py` |

## In a tool of its own

| Codes | About | Read more | In the code |
| --- | --- | --- | --- |
| I1–I8 | Which way into Fabric an ingest plan proposes | [INGEST-PLAN.md](INGEST-PLAN.md) | `ingest_plan.py` |
| `SR2`–`SR4` with D, F and C numbers | A rule that reads SAP's own dictionary, document flow or texts | [REQUIREMENTS-TO-FABRIC.md](REQUIREMENTS-TO-FABRIC.md) | `ddic.py`, `sap_flow.py`, `sap_terms.py` |
| `RQ-…` | Why a requirement is answerable, unclear or missing | [REQUIREMENTS-TO-FABRIC.md](REQUIREMENTS-TO-FABRIC.md) | `requirements_draft.py` |
| A1–A10 | An analysis the data may support | [ANALYSIS-PLAN.md](ANALYSIS-PLAN.md) | `analysis_plan.py` |
| N1–N3 | Why a name in a change is refused | [CHANGES.md](CHANGES.md) | `changes.py` |
| R1–R7 | A finding of `cost_sweep` | [COST-SWEEP.md](COST-SWEEP.md) | `sweep_readers.py` |
| S1–S4, B1, G1 | A role dimension in the row-level security draft | [SECURITY-ROLES.md](SECURITY-ROLES.md) | `security_roles.py` |

## Codes that are used twice

| Code | One meaning | The other |
| --- | --- | --- |
| R1–R6 | links in a plan | findings of `cost_sweep`; [ANALYSIS-PLAN.md](ANALYSIS-PLAN.md) also numbers its own rules R3 to R8 |
| C1 | code lists | a finding of `cost_sweep`; a planted fault in the bank file demo ([BANK-FILES.md](BANK-FILES.md)) |
| N1–N3 | cleaning a value in `match_records` | refusing a name in a change |
| S1 | trimmed, upper case and leading zeros removed | the SAP company code as a role dimension |
| B1 | the Business Central company as a role dimension | a planted fault in the bank file demo ([BANK-FILES.md](BANK-FILES.md)) |
| D1, D4 | documents and payments across systems | the parts of `SR2` and `SR4` |
| F1–F5 | the parts of `SR3` | planted faults in the shop sample ([PLANTED-FAULTS.md](PLANTED-FAULTS.md)) |

Design notes and test plans also number their own rows (`P1`, `M2`, `L3`): those are places in a list, not rules.
