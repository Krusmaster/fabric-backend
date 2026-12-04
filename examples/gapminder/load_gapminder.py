# Aid and child mortality tutorial (docs/TUTORIAL-AID-AND-CHILD-MORTALITY.md): load ten Gapminder tables into a lakehouse.
#
# Data: Gapminder Systema Globalis, version 2.3.2, https://github.com/open-numbers/ddf--gapminder--systema_globalis,
# commit ee190605fdec9d1c35c38e18e869a400a5818fe6. Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
# Free data from Gapminder.org. Indicators: aid received per person and aid received in total from World Development
# Indicators, World Bank (CC BY 4.0); under-five mortality from the UN Inter-agency Group for Child Mortality Estimation
# (UN IGME, childmortality.org); total population from Gapminder (gapm.io/dpop). Changes: the tables get short names,
# "--" in a column name becomes "_" (is--country is is_country), and an empty value is written as NULL. Gapminder and
# the World Bank have not reviewed this tutorial or this notebook.
#
# Paste this whole cell into a notebook attached to the lakehouse (gapminder_demo) and run it. It reads the ten CSV files
# from GitHub at the fixed commit above, so the rows are the same on every run, and writes them as Delta tables in the
# lakehouse's default schema, replacing tables of the same names. No data is stored in the Krusgraph repository.
import csv
import io
import re
import urllib.request

from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType

COMMIT = "ee190605fdec9d1c35c38e18e869a400a5818fe6"
BASE = f"https://raw.githubusercontent.com/open-numbers/ddf--gapminder--systema_globalis/{COMMIT}/"
POINTS = "countries-etc-datapoints/ddf--datapoints--{}--by--geo--time.csv"
TABLES = {                                    # short table name -> file at the commit
    "country": "ddf--entities--geo--country.csv",
    "world_4region": "ddf--entities--geo--world_4region.csv",
    "world_6region": "ddf--entities--geo--world_6region.csv",
    "income_groups": "ddf--entities--geo--income_groups.csv",
    "un_sdg_region": "ddf--entities--geo--un_sdg_region.csv",
    "un_sdg_ldc": "ddf--entities--geo--un_sdg_ldc.csv",
    "aid_per_person": POINTS.format("aid_received_per_person_current_us"),
    "aid_total": POINTS.format("aid_received_total_us_inflation_adjusted"),
    "u5mr": POINTS.format("under_five_mortality_from_cme_per_1000_born"),
    "population": POINTS.format("total_population_with_projections"),
}
EXPECTED = {"country": 273, "world_4region": 4, "world_6region": 6, "income_groups": 4, "un_sdg_region": 8,
            "un_sdg_ldc": 2, "aid_per_person": 8907, "aid_total": 8907, "u5mr": 12967, "population": 22064}
INTEGER = re.compile(r"-?\d+")
NUMBER = re.compile(r"-?\d+(\.\d+)?([eE]-?\d+)?")


def column_type(values):
    """bigint when every non-empty value is a whole number, double when every one is a number, else string."""
    filled = [v for v in values if v != ""]
    if filled and all(INTEGER.fullmatch(v) for v in filled):
        return LongType()
    if filled and all(NUMBER.fullmatch(v) for v in filled):
        return DoubleType()
    return StringType()


def convert(value, kind):
    if value == "":
        return None
    if isinstance(kind, LongType):
        return int(value)
    if isinstance(kind, DoubleType):
        return float(value)
    return value


total = 0
for name, path in TABLES.items():
    with urllib.request.urlopen(BASE + path, timeout=120) as response:
        rows = list(csv.reader(io.StringIO(response.read().decode("utf-8"))))
    header = [h.replace("--", "_") for h in rows[0]]
    body = rows[1:]
    types = [column_type([r[i] for r in body]) for i in range(len(header))]
    schema = StructType([StructField(h, t, True) for h, t in zip(header, types)])
    data = [tuple(convert(v, t) for v, t in zip(r, types)) for r in body]
    df = spark.createDataFrame(data, schema)
    df.write.mode("overwrite").format("delta").option("overwriteSchema", "true").saveAsTable(name)
    n = spark.table(name).count()
    total += n
    print(f"{name:16} {n:6} rows{'' if n == EXPECTED[name] else '  (the tutorial expects ' + str(EXPECTED[name]) + ')'}")
print(f"{'total':16} {total:6} rows (the tutorial expects 53142)")
