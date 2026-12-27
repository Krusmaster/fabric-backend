# Check digits for identifiers (round IDCHK1, 27 December 2026)

Behind the operator switch `KRUSGRAPH_ID_CHECKS` (off by default; with it off every answer is byte for byte as
before). Code: `fabric_backend/id_checks.py` (pure functions, no I/O), used by `fabric_backend/cross_match.py`
under rule M1. Tests: `tests/test_idchk1_id_checks.py`. Not yet tried live.

## What changes with the switch on

- **Rule M1 checks the check digit** of a Swedish or Norwegian organisation number, a Swedish or Norwegian VAT id, an
  LEI, an IBAN and a GLN before it compares. A value whose check fails never pairs. It is counted per side as a
  finding ("2 bc.CUSTOMER values fail the organisation number's check digit: a finding, never a match"), and it still
  counts as a filled value, so it lowers the share that decides whether Accept is offered (the same choice as for the
  GTIN in round XL1).
- **LEI and IBAN are identifiers** (column names `LEI`, `LEI_CODE`, `IBAN`, `Vendor_IBAN`, ...), for customers and
  suppliers.
- **An IBAN is never a key on its own.** Its candidate is "same bank account", for review only: a payment service or a
  factoring company can hold one account for many companies. Accept is refused for it, as for a name or a web domain.
- **One M1 candidate per identifier** that both masters have (with the switch off, only the first is counted).
- A check digit that holds says the number is well formed. It does not say that the number exists or belongs to the
  company: only a register can say that.

## The checks and where each was read

All sources were read on 27 December 2026. The standard bodies' own pages (gs1.org, gleif.org, swift.com,
brreg.no, skatteverket.se, iso.org) were refused by this session's network, so each method was read in search
snippets (grade O, second hand) and is also tested on public example numbers from the same sources.

| Identifier | Shape | Method | Source (grade, read) | Examples in the tests |
|---|---|---|---|---|
| Swedish organisation number | 10 digits; a hyphen, spaces, an `SE` prefix and the century prefix `16` allowed | Luhn (mod 10) | Search snippets of Skatteverket's description (SKV 709) and of public guides: the tenth digit is a Luhn check digit (O, 27 Dec 2026) | Skatteverket 202100-5448, Bolagsverket 202100-5489; computed ones |
| Norwegian organisation number | 9 digits, spaces allowed | mod 11, weights 3, 2, 7, 6, 5, 4, 3, 2; a check digit of 10 is never issued | Brønnøysundregistrene, "About the organisation number" (brreg.no, in a search snippet: "9 digits whereof the last digit is a check digit based on a special weighted code, modulus 11"; O, 27 Dec 2026) | Brønnøysundregistrene 974 760 673; the worked example 123456785 |
| Swedish VAT id | `SE` + organisation number + `01` | the organisation number's Luhn check | Search snippets of public guides (O, 27 Dec 2026) | SE202100544801 |
| Norwegian VAT id | `NO` + organisation number, `MVA` after it or not | the organisation number's mod 11 check | Search snippets of public guides (O, 27 Dec 2026) | NO974760673MVA |
| LEI | 20 letters and digits, the last two digits | ISO 7064 MOD 97-10: letters as 10 (A) to 35 (Z), the number mod 97 is 1 | ISO 17442 sample pages and GLEIF descriptions in search snippets (O, 27 Dec 2026) | GLEIF's own LEI 506700GE1G29325QX363; 5493000IBP32UQZ0KL24 |
| IBAN | country letters, two digits, letters and digits to the country's length (15 to 34 for a country not in the list) | the first four characters moved to the end, letters as 10 to 35, mod 97 is 1 (ISO 13616) | Wikipedia, "International Bank Account Number", in search snippets (O, 27 Dec 2026); lengths: SWIFT's IBAN Registry release 101 as the python-stdnum package lists it (`iban.dat`, O, 27 Dec 2026) | the registry's example IBANs for SE, DE, GB, NO, FI and DK |
| GLN | 13 digits | the GS1 check digit, the same as for a GTIN-13 (round XL1's `gtin_steps`) | Wikipedia, "Global Location Number" and "Check digit", in search snippets (O, 27 Dec 2026) | 6291041500213 |

ISO 13616 and ISO 17442 are ISO documents; the methods here are written from the public descriptions, not from the
standards' text.

## What is not checked

- An organisation number of another shape (8 digits, letters) is compared as before, unchecked. The country is read
  from the shape: 10 digits are taken as Swedish and 9 as Norwegian. A Belgian enterprise number (10 digits) or a
  French SIREN (9 digits) in the same column would be checked by the wrong rule and shown as a finding.
- A VAT id with another country's prefix is compared as before. No VAT id is looked up anywhere.
- A 12-digit Swedish number with the prefix 19 or 20 (a sole trader's personal identity number) is not checked.

## The demo

`multi_system_demo.tables(schemas=IDS, ids=True)` gives two customer masters, `sap.KNA1` and `bc.CUSTOMER`, with
computed numbers (the shape and check digit of real ones). The trap: two SAP customers and two other Business Central
customers were entered with placeholder numbers from one series, 556000-0002 and 556000-0003, whose check digits are
wrong. Without the check they pair and lift the share to 100 %, so Accept is offered and would join four different
companies. With the check they never pair, four values are findings, and the share falls to 88 %: a finding, not a
link. The four-schema demo's own VAT ids have the shape of real ones but not their check digits, so with the switch on
most of its Swedish and Norwegian VAT ids are findings.
