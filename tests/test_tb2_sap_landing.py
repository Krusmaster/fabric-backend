"""Round TB2: the synthetic SAP demo as an open mirroring landing zone and as Iceberg tables (fabric_backend/sap_landing.py,
fabric_backend/sap_iceberg.py). Local files, a fake HTTP sender and a fake catalog only; nothing here reaches Fabric."""
from __future__ import annotations

import csv
import io
import json
import re

import pytest

from fabric_backend import cli, evidence, sap_demo, sap_iceberg, sap_landing, sap_pack
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

LZ = ("https://onelake.dfs.fabric.microsoft.com/11111111-1111-1111-1111-111111111111/"
      "22222222-2222-2222-2222-222222222222/Files/LandingZone")
WS, ITEM = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"


def _csv_rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8"), newline="")))


# ---------------------------------------------------------------- the landing zone's files


def test_parquet_files_carry_types_and_the_marker_last():
    pq = pytest.importorskip("pyarrow.parquet")
    files = dict(sap_landing.landing_files(fmt="parquet"))
    assert "SchemaDefinition" not in json.loads(files["VBAK/_metadata.json"])
    t = pq.read_table(io.BytesIO(files["VBAK/00000000000000000001.parquet"]))
    assert str(t.schema.field("NETWR").type) == "decimal128(15, 2)" and t.num_rows == 3 and "__rowMarker__" not in t.column_names
    c = pq.read_table(io.BytesIO(files["VBAK/00000000000000000002.parquet"]))
    assert c.column_names[-1] == "__rowMarker__" and c.column("__rowMarker__").to_pylist() == [4, 0, 2]


# ---------------------------------------------------------------- TABLE~FIELD: written on request, matched by the pack since TB3


def _schema(tilde: bool) -> Schema:
    info = []
    for name, (cols, _, _) in sap_demo.tables().items():
        info += [("dbo", name, sap_landing.column_name(name, c, tilde), "nvarchar", i) for i, c in enumerate(cols, 1)]
    return Schema.from_information_schema(info, schema="dbo")


# ---------------------------------------------------------------- upload: a dry run unless asked, never delete or overwrite

@pytest.mark.parametrize("bad", [
    "http://onelake.dfs.fabric.microsoft.com/ws/db/Files/LandingZone",
    "https://example.com/ws/db/Files/LandingZone",
    "https://onelake.dfs.fabric.microsoft.com/ws/db/Tables",
    "https://onelake.dfs.fabric.microsoft.com/ws/db/Files/LandingZone/VBAK",
    "https://onelake.dfs.fabric.microsoft.com.evil.example/ws/db/Files/LandingZone",
    "",
])
def test_only_a_landing_zone_url_is_accepted(bad):
    with pytest.raises(ValueError):
        sap_landing.check_landing_zone(bad)


def test_regional_onelake_host_and_trailing_slash_are_accepted():
    assert sap_landing.check_landing_zone(LZ + "/") == LZ
    assert sap_landing.check_landing_zone(LZ.replace("onelake.dfs", "westeurope-onelake.dfs")).startswith("https://westeurope-onelake")


# ---------------------------------------------------------------- the CLI


def test_cli_refuses_mixed_or_incomplete_flags(tmp_path, capsys):
    assert cli.main(["sap-demo", "mirror", "--out", str(tmp_path / "a"), "--upload"]) == 2
    assert cli.main(["sap-demo", "mirror", "--out", str(tmp_path / "b"), "--landing-zone", "https://example.com/x"]) == 2
    assert not (tmp_path / "b").exists()                                                # refused before writing
    assert cli.main(["sap-demo", "--out", str(tmp_path / "c"), "--upload"]) == 2
    assert cli.main(["sap-demo", "iceberg", "--workspace-id", WS]) == 2
    assert cli.main(["sap-demo", "iceberg", "--workspace-id", WS, "--lakehouse-id", ITEM, "--upload"]) == 2


def test_cli_lakehouse_demo_keeps_its_prefix(tmp_path):
    assert cli.main(["sap-demo", "--out", str(tmp_path / "d")]) == 0
    assert '"sap_" + name.lower()' in (tmp_path / "d" / "load_sap_demo.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- Iceberg

def test_iceberg_specs_and_catalog_config_follow_learns_sample():
    specs = {s["name"]: s for s in sap_iceberg.table_specs()}
    assert len(specs) == 17
    vbak = specs["VBAK"]
    assert vbak["namespace"] == "dbo" and [f["id"] for f in vbak["fields"]] == list(range(1, 12))
    types = {f["name"]: f["type"] for f in vbak["fields"]}
    assert types["VBELN"] == "string" and types["NETWR"] == "decimal(15,2)" and not any(f["required"] for f in vbak["fields"])
    assert {f["name"] for f in sap_iceberg.table_specs(tilde=True)[5]["fields"]} >= {"VBAK~VBELN"}
    assert sap_iceberg.table_specs(prefix="sap_")[0]["name"] == "sap_t001"
    cfg = sap_iceberg.catalog_config(WS, ITEM, "tok")
    assert cfg == {"uri": "https://onelake.table.fabric.microsoft.com/iceberg", "warehouse": f"{WS}/{ITEM}",
                   "header.X-Iceberg-Access-Delegation": "vended-credentials", "token": "tok"}
    with pytest.raises(ValueError):
        sap_iceberg.catalog_config("my workspace", ITEM)
    with pytest.raises(ValueError):
        sap_iceberg.table_specs(namespace="dbo;drop")


def test_iceberg_dry_run_holds_no_token_and_creates_nothing():
    r = sap_iceberg.plan(WS, ITEM)
    assert r["dry_run"] and "token" not in r["catalog"] and len(r["tables"]) == 17
    assert r["tables"][5] == {"identifier": "dbo.VBAK", "columns": 11, "rows": 3}
    assert "preview" in r["status"]


class _FakeTable:
    def __init__(self, log, ident):
        self.log, self.ident = log, ident

    def append(self, data):
        self.log.append(("append", self.ident, data.rows))


class _FakeCatalog:
    def __init__(self, existing=()):
        self.log, self.existing = [], set(existing)

    def table_exists(self, ident):
        return ident in self.existing

    def create_table(self, identifier, schema):
        self.log.append(("create", identifier, schema))

    def load_table(self, ident):
        return _FakeTable(self.log, ident)

    def drop_table(self, *a):
        raise AssertionError("never drops a table")

    def purge_table(self, *a):
        raise AssertionError("never purges a table")


class _Data:
    def __init__(self, spec):
        self.schema, self.rows = [(f["name"], f["type"]) for f in spec["fields"]], len(spec["rows"])


def _fake_arrow(spec):
    return _Data(spec)


def test_iceberg_run_creates_and_appends_and_skips_existing_tables():
    cat = _FakeCatalog(existing={("dbo", "KNA1")})
    r = sap_iceberg.run(WS, ITEM, catalog=cat, arrow=_fake_arrow, prepare_io=lambda c, t, i: t)
    assert r["skipped_existing"] == ["dbo.KNA1"] and len(r["created"]) == 16
    kinds = [x[0] for x in cat.log]
    assert kinds == ["create", "append"] * 16
    assert ("append", ("dbo", "VBAK"), 3) in cat.log


def test_iceberg_write_without_pyiceberg_says_how_to_install(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_pyiceberg(name, *a, **k):
        if name.startswith("pyiceberg"):
            raise ImportError(name)
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_pyiceberg)
    with pytest.raises(RuntimeError, match="pyiceberg"):
        sap_iceberg.run(WS, ITEM, token_provider=lambda: "t")
