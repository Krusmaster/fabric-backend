# gapminder: the loading cell for the aid and child mortality tutorial

Draft, not yet run in Fabric. The tutorial is [docs/TUTORIAL-AID-AND-CHILD-MORTALITY.md](../../docs/TUTORIAL-AID-AND-CHILD-MORTALITY.md).

`load_gapminder.py` is one notebook cell. Paste it into a Fabric notebook attached to a lakehouse and run it. It reads ten
CSV files of Gapminder Systema Globalis from GitHub at a fixed commit and writes them as Delta tables with short names:

| Table | File at the commit | Rows |
| --- | --- | ---: |
| `country` | `ddf--entities--geo--country.csv` | 273 |
| `world_4region` | `ddf--entities--geo--world_4region.csv` | 4 |
| `world_6region` | `ddf--entities--geo--world_6region.csv` | 6 |
| `income_groups` | `ddf--entities--geo--income_groups.csv` | 4 |
| `un_sdg_region` | `ddf--entities--geo--un_sdg_region.csv` | 8 |
| `un_sdg_ldc` | `ddf--entities--geo--un_sdg_ldc.csv` | 2 |
| `aid_per_person` | `countries-etc-datapoints/ddf--datapoints--aid_received_per_person_current_us--by--geo--time.csv` | 8 907 |
| `aid_total` | `countries-etc-datapoints/ddf--datapoints--aid_received_total_us_inflation_adjusted--by--geo--time.csv` | 8 907 |
| `u5mr` | `countries-etc-datapoints/ddf--datapoints--under_five_mortality_from_cme_per_1000_born--by--geo--time.csv` | 12 967 |
| `population` | `countries-etc-datapoints/ddf--datapoints--total_population_with_projections--by--geo--time.csv` | 22 064 |

53 142 rows in all. The cell prints the count per table and says when one differs from the table above. The row counts
were read from the files at the commit; the cell itself has not been run in Fabric yet.

What the cell changes in the data: the table names; `--` in a column name becomes `_` (`is--country` is `is_country`);
an empty value is written as NULL; a column whose values are all whole numbers is `bigint`, all numbers `double`, else
`string`. The value columns keep Gapminder's names (`under_five_mortality_from_cme_per_1000_born` and so on).

No data is stored in this repository. The cell needs outbound access from the notebook to raw.githubusercontent.com.

## Attribution

Data: Gapminder Systema Globalis, version 2.3.2,
[github.com/open-numbers/ddf--gapminder--systema_globalis](https://github.com/open-numbers/ddf--gapminder--systema_globalis),
commit `ee190605fdec9d1c35c38e18e869a400a5818fe6`. Licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Free data from Gapminder.org. Sources of the indicators, as
Gapminder's concepts table gives them: aid received per person and aid received in total from World Development
Indicators, World Bank; under-five mortality from the UN Inter-agency Group for Child Mortality Estimation (UN IGME,
childmortality.org); total population from Gapminder. Gapminder and the World Bank have not reviewed this example.
