"""n202: the SAP-shaped samples 'sap_sd' and 'sap_mm' (fabric_backend/sap_sample.py): synthetic, SAP-shaped, not SAP data.

tests/fixtures/sap_sample/planted.json is the source of truth: what the generator plants and what the engine found on
it (keys, links with their rules, the Z-table results, the doubled total, the late goods receipts). When the engine's
answer on the samples changes, a test here says what changed, and docs/SAMPLE-SAP.md and the Q&A answer must follow."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from fabric_backend import browser_check as bc, evidence, sap_pack, sap_sample as s, seed, sql_sums
from fabric_backend.infer import plan

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests/fixtures/sap_sample/planted.json").read_text(encoding="utf-8"))
DOC = (ROOT / "docs/SAMPLE-SAP.md").read_text(encoding="utf-8")


def _links(p):
    return [[x.source, list(x.source_cols), x.target, list(x.target_cols), x.rule] for x in p.relationships]


@pytest.fixture(scope="module", params=s.SAMPLES)
def sample(request):
    src = s.source(request.param)
    yield request.param, src
    src.close()


@pytest.fixture(scope="module")
def facts():
    return {name: s.facts(name) for name in s.SAMPLES}


# ------------------------------------------------------------------ the rows ----------------------------------------

def test_the_same_seed_gives_the_same_rows_and_another_seed_other_rows():
    for name in s.SAMPLES:
        a, b = s.rows(name), s.rows(name)
        assert a == b and list(a) == list(s.SCHEMAS[name])
        other = s.rows(name, 8)
        assert other != a and other["MARA"] == a["MARA"] and other["T001"] == a["T001"]    # master data fixed; movements vary
    with pytest.raises(ValueError):
        s.rows("sap_fi")


def test_a_few_hundred_rows_per_table_and_two_years_of_dates():
    counts = {name: {t: len(v) for t, v in s.rows(name).items()} for name in s.SAMPLES}
    assert counts == {
        "sap_sd": {"T001": 2, "KNA1": 120, "MARA": 150, "MAKT": 300, "VBAK": 300, "VBAP": 844, "LIKP": 292, "LIPS": 823,
                   "VBRK": 292, "VBRP": 823, "ZSD_ORDER_EXT": 301, "ZSD_KAM_ASSIGN": 80},
        "sap_mm": {"T001": 2, "LFA1": 40, "MARA": 150, "MAKT": 300, "EKKO": 260, "EKPO": 643, "EKBE": 600, "ZMM_PO_CONF": 642}}
    for name in s.SAMPLES:
        doc_dates = []
        for table, rows in s.rows(name).items():
            cols = s._cols(name, table)
            assert all(len(r) == len(cols) for r in rows), table
            if table in ("VBAK", "LIKP", "VBRK", "EKKO", "EKBE"):
                doc_dates += [v for r in rows for v in r if isinstance(v, dt.date)]
        assert min(doc_dates) >= s.START and max(doc_dates) <= s.END and (max(doc_dates) - min(doc_dates)).days >= 700, name


def test_marked_synthetic_with_invented_names_and_no_sap_branding():
    assert s.LABEL == "synthetic, SAP-shaped, not SAP data"
    for name in s.SAMPLES:
        src = s.source(name)
        try:
            assert s.LABEL in src.label and s.LABEL in src.notes[0]
        finally:
            src.close()
    sd, mm = s.rows("sap_sd"), s.rows("sap_mm")
    assert all(re.fullmatch(r"Example Customer \d{4}", r[2]) for r in sd["KNA1"])
    assert all(re.fullmatch(r"Example Supplier \d{4}", r[2]) for r in mm["LFA1"])
    text = (ROOT / "fabric_backend/sap_sample.py").read_text(encoding="utf-8") + DOC
    assert "not SAP data" in DOC and "synthetic" in DOC.lower()
    for word in (r"SAP[- ]certified", r"SAP[- ]compatible", r"\bpartner(ship)? (of|with) SAP\b", r"SAP partner", r"logo"):
        assert not re.search(word, text, re.I), word


# ------------------------------------------------------------------ what is planted ---------------------------------

def test_the_rows_hold_exactly_the_planted_problems():
    sd, mm = s.rows("sap_sd"), s.rows("sap_mm")
    orders = {r[1] for r in sd["VBAK"]}
    assert sorted({r[1] for r in sd["VBAP"] if r[1] not in orders}) == FIX["sap_sd"]["planted"]["orphan_items"]["missing_orders"]
    assert [r[1] for r in sd["ZSD_ORDER_EXT"] if r[1] not in orders] == [FIX["sap_sd"]["planted"]["z_orphan"]["missing_order"]]
    pos = {r[1] for r in mm["EKKO"]}
    assert [r[1] for r in mm["EKPO"] if r[1] not in pos] == FIX["sap_mm"]["planted"]["orphan_items"]["missing_orders"]
    items = {}
    for r in sd["VBAP"]:
        items[r[1]] = round(items.get(r[1], 0) + r[6], 2)
    assert all(abs(h[5] - items[h[1]]) < 0.01 for h in sd["VBAK"])      # the header holds the sum of its items
    assert all(r[0] == s.CLIENT for name in s.SAMPLES for t, rows in s.rows(name).items() if t != "ZSD_KAM_ASSIGN" for r in rows)
    kunnr = {r[1] for r in sd["KNA1"]}
    assert {r[0] for r in sd["ZSD_KAM_ASSIGN"]} <= kunnr                  # the custom-named column holds KNA1 customer numbers


def test_the_late_goods_receipts_are_every_eleventh(facts):
    mm = s.rows("sap_mm")
    conf = {(r[1], r[2]): r[3] for r in mm["ZMM_PO_CONF"]}
    late = [b for b in mm["EKBE"] if b[11] > conf[(b[1], b[2])]]
    assert len(late) == len(mm["EKBE"]) // s.LATE_EVERY and all(b[4] == "1" for b in mm["EKBE"])
    assert facts["sap_mm"]["late"] == FIX["sap_mm"]["engine"]["late"] == {"received_items": len(mm["EKBE"]), "late_items": len(late),
                                                                         "on_time_percent": round(100 * (len(mm["EKBE"]) - len(late)) / len(mm["EKBE"]), 1)}


# ------------------------------------------------------------------ plan, validate, amount_levels -------------------


def test_header_to_item_and_document_flow_links_come_from_the_pack():
    links = {(a, tuple(b), c, tuple(d)): r for a, b, c, d, r in FIX["sap_sd"]["engine"]["links"] + FIX["sap_mm"]["engine"]["links"]}
    for item, header, cols in (("VBAP", "VBAK", ("MANDT", "VBELN")), ("LIPS", "LIKP", ("MANDT", "VBELN")),
                               ("VBRP", "VBRK", ("MANDT", "VBELN")), ("EKPO", "EKKO", ("MANDT", "EBELN"))):
        assert links[(item, cols, header, cols)] == "SAP pack", item
    assert links[("LIPS", ("MANDT", "VGBEL", "VGPOS"), "VBAP", ("MANDT", "VBELN", "POSNR"))] == "SAP pack"     # delivery item -> order item
    assert links[("VBRP", ("MANDT", "AUBEL", "AUPOS"), "VBAP", ("MANDT", "VBELN", "POSNR"))] == "SAP pack"     # billing item -> order item
    assert links[("VBRP", ("MANDT", "VGBEL", "VGPOS"), "LIPS", ("MANDT", "VBELN", "POSNR"))] == "SAP pack"     # billing item -> delivery item
    assert links[("EKBE", ("MANDT", "EBELN", "EBELP"), "EKPO", ("MANDT", "EBELN", "EBELP"))] == "SAP pack"     # history -> order item


# ------------------------------------------------------------------ the seed ----------------------------------------

class _Spark:
    def __init__(self, schemas=("dbo",)):
        self.sql_run, self.saved, self.schemas = [], {}, schemas

    def sql(self, text):
        self.sql_run.append(text)
        rows = [(x,) for x in self.schemas]

        class Result:
            def collect(self):
                return rows
        return Result()

    def createDataFrame(self, data, ddl):
        spark = self

        class Writer:
            def mode(self, _m):
                return self

            def option(self, *_a):
                return self

            def saveAsTable(self, name):
                spark.saved[name] = (ddl, data)

        class Frame:
            write = Writer()
        return Frame()


def test_the_seed_writes_the_sap_samples_only_when_asked():
    from decimal import Decimal
    spark = _Spark()
    seed.seed(spark)
    assert not any(k.startswith("sap_") for k in spark.saved)
    spark = _Spark()
    counts = seed.seed(spark, sap=True)
    assert {k for k in spark.saved if k.startswith("sap_")} == {f"{n}.{t}" for n in s.SAMPLES for t in s.SCHEMAS[n]}
    assert "CREATE SCHEMA IF NOT EXISTS sap_sd" in spark.sql_run and "CREATE SCHEMA IF NOT EXISTS sap_mm" in spark.sql_run
    assert counts["sap_sd.VBAK"] == 300 and counts["sap_mm.EKKO"] == 260
    ddl, data = spark.saved["sap_sd.VBAK"]
    assert "NETWR DECIMAL(15,2)" in ddl and isinstance(data[0][5], Decimal)
    spark = _Spark(schemas=("default",))                  # without lakehouse schemas: not written
    seed.seed(spark, sap=True)
    assert not any(k.startswith("sap_") for k in spark.saved)


# ------------------------------------------------------------------ the docs ----------------------------------------


def _fmt(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ")


def _qa(text: str) -> str:
    m = re.search(r"Does Krusgraph work on customised SAP tables \(Z tables\)\?(.*?)(?=\n#|\n\*\*[A-Z]|\Z)", text, re.S)
    assert m, "the Z-table question is missing"
    return m.group(1)
