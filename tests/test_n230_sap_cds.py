"""n230: released SAP CDS views in the SAP pack (packs/sap/cds_*.json) and the sample shaped like them
(fabric_backend/sap_cds_demo.py, seed(spark, schema="sap_cds")). Synthetic rows, written from the pack: a run on them
shows that the engine reads CDS-shaped tables, never that the pack is right about SAP."""
import json
import re
from pathlib import Path

import pytest

from fabric_backend import evidence, sap_cds_demo as d, sap_pack, seed
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

ROOT = Path(__file__).resolve().parents[1]
MODULES = sorted((sap_pack.PACKS / "sap").glob("cds_*.json"))
STYLES = ("view", "plain", "lower", "snake", "upper")


def _views():
    return {n: t for n, t in sap_pack.load()["tables"].items() if t.get("source_name")}


# ------------------------------------------------------------------ the pack modules --------------------------------


# ------------------------------------------------------------------ matching -------------------------------------------


# ------------------------------------------------------------------ the sample -----------------------------------------


class _Spark:
    def __init__(self, schemas=("dbo",)):
        self.sql_calls, self.saved, self.schemas = [], [], schemas

    def sql(self, q):
        self.sql_calls.append(q)
        rows = [(s,) for s in self.schemas] if q == "SHOW SCHEMAS" else []
        return type("R", (), {"collect": lambda self_: rows})()

    def createDataFrame(self, data, ddl):
        spark = self

        class W:
            def mode(self, *_):
                return self

            def option(self, *_):
                return self

            def saveAsTable(self, name):
                spark.saved.append((name, len(data), ddl))
        return type("DF", (), {"write": W()})()


def test_seed_writes_the_sample_to_its_schema_and_nothing_else():
    spark = _Spark()
    counts = seed.seed(spark, schema="sap_cds")
    assert "CREATE SCHEMA IF NOT EXISTS sap_cds" in spark.sql_calls
    assert [n for n, _rows, _ddl in spark.saved] == [f"sap_cds.{t}" for t in d.tables()] and len(counts) == 14
    assert counts["I_SalesDocument"] == 2 and counts["I_SalesDocumentItem"] == 5 and counts["I_JournalEntryItem"] == 6
    ddl = dict((n, x) for n, _rows, x in spark.saved)["sap_cds.I_SalesDocument"]
    assert "TotalNetAmount DECIMAL(15,2)" in ddl and "SalesDocument STRING" in ddl
    bare = _Spark(schemas=())                                               # a lakehouse without schemas: the default schema
    seed.seed(bare, schema="sap_cds")
    assert bare.saved[0][0] == "I_CompanyCode" and not [q for q in bare.sql_calls if q.startswith("CREATE SCHEMA")]


# ------------------------------------------------------------------ the docs and the wording -------------------------


def test_nothing_says_certified_or_compatible_about_sap():
    """No text of the pack, the sample, the docs of this round or the site's templates claims an SAP certification or
    compatibility. docs/MIGRATION-DESIGN.md and two tests quote the words to forbid them; they are not read here."""
    words = re.compile(r"sap[\s\-]*(certified|certification|compatible)|certified (by|for) sap|compatible with sap|sap[\s\-]*partner", re.I)
    paths = list((ROOT / "fabric_backend/packs").rglob("*.*")) + list((ROOT / "fabric_backend/page_templates").rglob("*.*"))
    paths += [ROOT / "fabric_backend" / n for n in ("sap_cds_demo.py", "sap_pack.py", "sap_demo.py", "sap_sample.py", "seed.py", "pack_manifest.py")]
    paths += [ROOT / "docs" / n for n in ("SAP-CDS.md", "SAP.md", "PACKS.md", "SAMPLE-SAP.md", "SAP-MIRRORING.md", "LIVE-TEST-SAP.md")]
    paths += [ROOT / "README.md", ROOT / "CHANGELOG.md"]
    hits = []
    for path in paths:
        if path.is_file() and path.suffix in (".json", ".yaml", ".md", ".py", ".html", ".txt"):
            hits += [f"{path.relative_to(ROOT)}: {m.group(0)}" for m in words.finditer(path.read_text(encoding="utf-8", errors="ignore"))]
    assert hits == []
