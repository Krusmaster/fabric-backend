> 2026-12-27, round XL4 (docs/XSYS1-DESIGN.md 3.5, docs/SMOOTH/COMBINE-SOURCES.md section 2).

# Rule C1: code lists

Currency, country, unit of measure and calendar date mean the same in every system, apart from spelling. Rule C1
binds such a column to a shared conformed dimension (`dim_currency`, `dim_country`, `dim_unit`, `dim_date`) only when
every filled value of the column is in a public list, counted on the rows. A value outside the list is a finding with
its row count. It is never mapped, guessed or forced in. The rule was called "M3 conformed dimension" in
[SMOOTH/COMBINE-SOURCES.md](SMOOTH/COMBINE-SOURCES.md); it is C1 now, so it does not read as the ERP's name.

C1 is behind the operator switch **`KRUSGRAPH_CODE_LISTS`**, off by default. Off, no statement runs and no answer
changes. On, `validate_plan` (and every draft that counts with `validate=true`) adds `code_lists` when the plan has such
columns. A plan without them gets the same answer as before.

The code is in `fabric_backend/code_lists.py`. The tests are in `tests/test_xl4_code_lists.py`.

## The lists

Small static files in `fabric_backend/code_lists/`. Each starts with its source, the commit it was taken from, the date
it was read and what is known about reuse. Only the codes are kept, no names. Nothing is fetched at run time.

| File | List | Codes | Source |
| --- | --- | --- | --- |
| `iso4217.txt` | ISO 4217 alphabetic codes in current use | 178 | `datasets/currency-codes` on GitHub at a fixed commit, which republishes SIX Group's ISO 4217 list one |
| `iso3166.txt` | ISO 3166-1 alpha-2 and alpha-3 | 249 | `datasets/country-codes` on GitHub at a fixed commit; every pair also checked against Unicode CLDR 49.0.0 |
| `unece_rec20.txt` | UN/ECE Recommendation 20 common codes, revision 17, without the deleted and deprecated ones | 1 756 | `datasets/unece-units-of-measure` on GitHub at a fixed commit |

Dates need no list: a calendar date is checked by the calendar.

## Which columns

By name and type only:

- **currency**: the currency columns of [CURRENCY-AND-UNITS.md](CURRENCY-AND-UNITS.md) (`WAERS`, `WAERK`, `RWCUR`,
  `currency`, `CurrencyIsoCode`, `valuta`), against ISO 4217;
- **country**: a text column named `LAND1`, `country`, `land`, `country_code` or `CountryIsoCode`, against ISO 3166-1.
  It is read as alpha-2 or alpha-3, whichever holds more of the rows. A column that mixes the two has the other form as
  findings;
- **unit**: the unit columns of CURRENCY-AND-UNITS.md (`MEINS`, `VRKME`, `uom`, `unit`), against Rec 20. SAP's internal
  units such as `ST` are not Rec 20 codes. They are findings and are not translated: the translation is the system's
  own table (SAP's T006), not a guess;
- **date**: a column typed date, datetime or timestamp (one statement per table reads the filled rows and the first and
  last date), or a text or integer column named as a date (`order_date`, SAP's `ERDAT`, an M3 field such as `OAORDT`),
  whose values must be calendar dates written `YYYYMMDD` or `YYYY-MM-DD`. `00000000` and `0` are findings.

## The counts

One read-only statement per code column: its filled values with their row counts (`GROUP BY`), at most 2 000 values
(20 000 for a written date). A column with more is "not counted" and says why. At most 20 statements per call.
Values are compared trimmed and in upper case. Rows whose stored spelling differs only by spaces or case are counted as
`normalised_rows`, so whoever builds the dimension knows to trim and upper-case.

| Verdict | When |
| --- | --- |
| `bound` | filled rows, none outside the list: the column is named under `dimensions` with the others bound to the same dimension, across the plan's schemas |
| `finding` | some filled rows hold a value outside the list: the values (at most 20 shown) and their row counts; not bound |
| `no_values` | no filled row: nothing to bind |
| `not_counted` | the statement failed, the column has too many distinct values, or `max_items` was used up |

With `KRUSGRAPH_NO_ROW_VALUES=1` the values outside the list are replaced by "(value removed)" and only their row
counts stay.

## Amounts in two or more currencies

Choice: **refused**, not only warned about. A warning can be missed in a report; a total that is not there cannot be
misread.

- **Semantic model.** The rules of CURRENCY-AND-UNITS.md stay. With C1's counts, a measure over an amount keeps its
  plain `SUM` only when C1 counted exactly one ISO 4217 currency and no value outside the list in every currency column
  of the measure. Otherwise no plain sum is written: the measure has a value only where the rows in the filter share
  one currency (`IF(HASONEVALUE(...), ...)`) and is blank where they do not. That is the currency split. An amount whose
  currency column is not in the model is still left out. The measure's description says what C1 counted.
- **Gold views.** A gold view holds no measure, so nothing is added there and nothing can be refused. With the switch
  on, `gold_views_draft` and `create_gold_views` add `currency_split`: per view, each amount and the currency column a
  sum over the view must be grouped by, or that the view does not carry that column. The SQL and the notebook are
  unchanged.

The draft never converts currencies. Conversion needs a rate and a date a person chooses.

## Not done

- The gold does not build `dim_currency`, `dim_country`, `dim_unit` or `dim_date` yet, and the semantic model does not
  relate the bound columns to them. C1 says which columns would share each dimension.
- The ontology and the data agent do not read C1.
- Not yet tried live: no count has run on a Fabric SQL endpoint.
