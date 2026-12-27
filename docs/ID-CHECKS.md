# Check digits for identifiers (rounds IDCHK1 and IDCHK2, 27 December 2026)

Behind the operator switch `KRUSGRAPH_ID_CHECKS` (off by default; with it off every answer is byte for byte as
before). Code: `fabric_backend/id_checks.py` (pure functions, no I/O), used by `fabric_backend/cross_match.py`
under rule M1. Tests: `tests/test_idchk1_id_checks.py` and `tests/test_idchk2_isin_bic_giro.py`. Not yet tried live.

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
- **IDCHK2: a supplier's bankgiro or plusgiro number is an identifier** (column names `BANKGIRO`, `BG`, `BGNR`,
  `PLUSGIRO`, `PG`, `PGNR`, `POSTGIRO`, ...; a two-letter name only as the whole name), for suppliers only, with the
  concept masters (`KRUSGRAPH_CONCEPT_MASTERS`) on. Like an IBAN it is a payment account, so its candidate ("same
  bankgiro number", "same plusgiro number") is for review only and Accept is refused. Its check digit is checked
  first: a value that fails is a finding and never pairs. A customer's column of that name is not read.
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

### Added in IDCHK2

The pages of bankgirot.se, iso.org, swift.com, wikipedia.org, docs.infor.com and sources.debian.org were refused by this
session's network on 27 December 2026 (the host did not resolve). Each method was therefore read in search snippets
(grade O, second hand) and in public code fetched from the package registries (PyPI, npm), and is tested on the public
example numbers below.

| Identifier | Shape | Method | Source (grade, read) | Examples in the tests | Used |
|---|---|---|---|---|---|
| ISIN (ISO 6166) | 12 characters: two letters (an ISO 3166 country, or AN, CS, EU, QS, QT, XA, XB, XC, XD, XF, XS), nine letters and digits, a check digit | each letter as two digits (A = 10 to Z = 35), then Luhn over the digits | Wikipedia, "International Securities Identification Number", in a search snippet (the worked example for US0378331005); python-stdnum 2.2, `isin.py`, read from PyPI (O, 27 Dec 2026) | US0378331005, GB00BYXJL758; US0378331003 wrong | `isin_valid` only: no instrument or security master exists, so no M1 candidate |
| BIC (ISO 9362) | 8 or 11 characters: four letters, a country (ISO 3166 alpha-2, and XK), two letters or digits, three letters or digits or none | **no check digit**: a format check only; 8 characters are the primary office, `bic_normal` adds `XXX` | ISO 9362:1994 abstract, SWIFT's BIC policy and the Wikipedia article "ISO 9362", in search snippets; python-stdnum 2.2, `bic.py` (its country list), read from PyPI (O, 27 Dec 2026) | AGRIFRPP882, ABNA BE 2A, DEUTDEFF; AGRIFRPP8, AGRIF2PP wrong | `bic_valid` and `bic_normal` only: a BIC names the bank, not the company, so "same BIC" would pair every customer of one bank |
| Swedish bankgiro number | 7 or 8 digits, a dash and spaces allowed | mod 10 (Luhn): from the right, weights 1, 2, 1, 2, ...; two-digit products as the sum of their digits; the sum a multiple of 10 | Bankgirot, "10-modul" and "Bankernas kontonummeruppbyggnad", in search snippets (both worked examples; O, 27 Dec 2026) | Bankgirot's 991-2346 and 5555-5551 | M1 identifier for suppliers, for review only |
| Swedish plusgiro number | 2 to 8 digits, a dash and spaces allowed | mod 10 (Luhn), as above | The npm package se-check-plusgiro 1.0.0 (its code and tests, read from npm; it follows the banktools-se gem) and the banktools-se documentation in a search snippet (O, 27 Dec 2026). No source from the plusgiro's operator was found: the method is the public libraries' | 5402-9681, 28 65 43-4, 410 54 68-5, 90 20 03-3, 4-2; 410 54 68-6 wrong | M1 identifier for suppliers, for review only |

The country list for a BIC and an ISIN is python-stdnum's (ISO 3166-1 alpha-2 and XK for a BIC; the ISIN prefixes as
that package lists them); ISO's own list was not reachable. Sources differ on the name of a BIC's characters 7 and 8
("location code" in the older texts, "business party suffix" in SWIFT's policy); the positions are the same.

**For a bank-file round** (BgMax, camt): `se_bankgiro_valid`, `se_plusgiro_valid`, `iban_valid`, `bic_valid` and
`bic_normal` can be called on a value on their own; they read no switch.

**Fortnox (the seam for FNX2)**: the supplier names `BG` and `PG` are in `id_checks.SUPPLIER_IDENTIFIERS`. When a
source card or round FNX2 gives a Fortnox supplier object with a key of its own, its BG and PG columns are read as
bankgiro and plusgiro numbers with no change here. That those are Fortnox's field names comes from round SYS4's
notes, not from Fortnox's own documentation in this round.

ISO 13616 and ISO 17442 are ISO documents; the methods here are written from the public descriptions, not from the
standards' text.

## What is not checked

- An organisation number of another shape (8 digits, letters) is compared as before, unchecked. The country is read
  from the shape: 10 digits are taken as Swedish and 9 as Norwegian. A Belgian enterprise number (10 digits) or a
  French SIREN (9 digits) in the same column would be checked by the wrong rule and shown as a finding.
- A VAT id with another country's prefix is compared as before. No VAT id is looked up anywhere.
- A bankgiro or plusgiro number says nothing of who holds it: the same number on two suppliers can be a factoring
  company's. Neither is looked up at Bankgirot.
- A BIC that is well formed may still not be issued: no BIC directory is read.
- A 12-digit Swedish number with the prefix 19 or 20 (a sole trader's personal identity number) is not checked.

## The demo

`multi_system_demo.tables(schemas=IDS, ids=True)` gives two customer masters, `sap.KNA1` and `bc.CUSTOMER`, with
computed numbers (the shape and check digit of real ones). The trap: two SAP customers and two other Business Central
customers were entered with placeholder numbers from one series, 556000-0002 and 556000-0003, whose check digits are
wrong. Without the check they pair and lift the share to 100 %, so Accept is offered and would join four different
companies. With the check they never pair, four values are findings, and the share falls to 88 %: a finding, not a
link. The four-schema demo's own VAT ids have the shape of real ones but not their check digits, so with the switch on
most of its Swedish and Norwegian VAT ids are findings.
