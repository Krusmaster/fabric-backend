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

def test_one_folder_per_table_with_metadata_first_and_twenty_digit_files():
    files = sap_landing.landing_files()
    paths = [p for p, _ in files]
    assert len(paths) == 17 * 2 + len(sap_landing.CHANGES)
    for name in sap_demo.tables():
        mine = [p for p in paths if p.split("/")[0] == name]
        assert mine[0] == f"{name}/_metadata.json" and mine[1] == f"{name}/00000000000000000001.csv"
        assert all(re.fullmatch(r"\d{20}\.csv", p.split("/")[1]) for p in mine[1:])
    assert [p for p in paths if p.endswith("00000000000000000002.csv")] == ["KNA1/00000000000000000002.csv", "VBAK/00000000000000000002.csv"]


def test_key_columns_are_the_sap_pack_keys_with_the_client():
    meta = {p.split("/")[0]: json.loads(d) for p, d in sap_landing.landing_files() if p.endswith("_metadata.json")}
    pack = sap_pack.load("sap")["tables"]
    for name, m in meta.items():
        assert m["keyColumns"] == pack[name]["key"]
    assert meta["VBAK"]["keyColumns"] == ["MANDT", "VBELN"] and meta["ADRC"]["keyColumns"][0] == "CLIENT"


def test_csv_metadata_carries_what_learn_asks_of_delimited_text():
    meta = json.loads(dict(sap_landing.landing_files())["VBAK/_metadata.json"])
    props = meta["FileFormatTypeProperties"]
    assert meta["FileExtension"] == "csv" and props["FirstRowAsHeader"] is True and props["NullValue"] == sap_landing.NULL
    types = {c["Name"]: c["DataType"] for c in meta["SchemaDefinition"]["Columns"]}
    assert types["VBELN"] == "String" and types["NETWR"] == "Double" and types["__rowMarker__"] == "Int32"
    plain = json.loads(dict(sap_landing.landing_files())["MARA/_metadata.json"])
    assert "__rowMarker__" not in {c["Name"] for c in plain["SchemaDefinition"]["Columns"]}      # no change file, no marker


def test_initial_files_hold_every_row_without_a_row_marker_and_keep_blank_sap_fields():
    files = dict(sap_landing.landing_files())
    for name, (cols, _, rows) in sap_demo.tables().items():
        got = _csv_rows(files[f"{name}/00000000000000000001.csv"])
        assert got[0] == cols and len(got) - 1 == len(rows) and "__rowMarker__" not in got[0]
    adrc = files["ADRC/00000000000000000001.csv"].decode()
    assert '"0000000101","00010101","",' in adrc                      # NATION blank: an empty string, not NULL
    assert '600.00' in files["VBAK/00000000000000000001.csv"].decode()


def test_change_files_insert_update_upsert_delete_with_the_marker_last():
    files = dict(sap_landing.landing_files())
    for name in sap_landing.CHANGES:
        got = _csv_rows(files[f"{name}/00000000000000000002.csv"])
        assert got[0][-1] == "__rowMarker__"
        markers = [int(r[-1]) for r in got[1:]]
        assert markers == [m for m, _ in sap_landing.CHANGES[name]]
        keys = sap_landing.key_columns(name)
        for r in got[1:]:
            if int(r[-1]) == sap_landing.DELETE:
                assert all(v == sap_landing.NULL for c, v in zip(got[0], r[:-1]) if c not in keys)   # the key only
            else:
                assert sap_landing.NULL not in r                                                   # full rows
    used = {m for rows in sap_landing.CHANGES.values() for m, _ in rows}
    assert used == {sap_landing.INSERT, sap_landing.UPDATE, sap_landing.DELETE, sap_landing.UPSERT}


def test_no_changes_writes_initial_files_only():
    paths = [p for p, _ in sap_landing.landing_files(changes=False)]
    assert len(paths) == 34 and not any(p.endswith("00000000000000000002.csv") for p in paths)
    assert "__rowMarker__" not in dict(sap_landing.landing_files(changes=False))["KNA1/_metadata.json"].decode()


def test_prefix_and_schema_folder():
    paths = [p for p, _ in sap_landing.landing_files(prefix="sap_", schema_folder="sap")]
    assert "sap.schema/sap_vbak/_metadata.json" in paths
    with pytest.raises(ValueError):
        sap_landing.landing_files(schema_folder="../x")
    with pytest.raises(ValueError):
        sap_landing.landing_files(fmt="json")


def test_the_end_state_after_the_changes_keeps_part_0s_findings(monkeypatch):
    """Applied as Learn's __rowMarker__ table says, the change files leave the same rows and keys, two values changed;
    the checks of docs/LIVE-TEST-SAP.md part 0 find the same as on the lakehouse demo."""
    final = sap_landing.final_tables()
    before = sap_demo.tables()
    diffs = set()
    for name, (cols, _, rows) in final.items():
        assert len(rows) == len(before[name][2]), name
        old = {tuple(r[cols.index(k)] for k in sap_landing.key_columns(name)): r for r in before[name][2]}
        for r in rows:
            o = old[tuple(r[cols.index(k)] for k in sap_landing.key_columns(name))]
            diffs |= {(name, r[cols.index(sap_landing.key_columns(name)[1])], c) for c, a, b in zip(cols, o, r) if a != b}
    assert diffs == set(sap_landing.CHANGED)
    monkeypatch.setattr(sap_demo, "tables", lambda full=False: final)
    schema, execute = sap_demo.sqlite(prefix="")
    p = plan(schema)
    v = evidence.validate(p, execute, max_items=200)
    assert len(p.pack["tables"]) == 17 and all(k["verdict"].startswith("unique") for k in v["keys"])
    rel = {(r["source"].split(".")[-1].upper(), r["target"].split(".")[-1].upper()): r for r in v["relationships"]}
    assert rel[("VBAP", "VBAK")]["orphans"] == 1 and rel[("KNA1", "ADRC")]["orphans"] == 0


def test_parquet_files_carry_types_and_the_marker_last():
    pq = pytest.importorskip("pyarrow.parquet")
    files = dict(sap_landing.landing_files(fmt="parquet"))
    assert "SchemaDefinition" not in json.loads(files["VBAK/_metadata.json"])
    t = pq.read_table(io.BytesIO(files["VBAK/00000000000000000001.parquet"]))
    assert str(t.schema.field("NETWR").type) == "decimal128(15, 2)" and t.num_rows == 3 and "__rowMarker__" not in t.column_names
    c = pq.read_table(io.BytesIO(files["VBAK/00000000000000000002.parquet"]))
    assert c.column_names[-1] == "__rowMarker__" and c.column("__rowMarker__").to_pylist() == [4, 0, 2]


def test_write_refuses_a_folder_that_holds_the_files(tmp_path):
    written = sap_landing.write(tmp_path / "lz")
    assert (tmp_path / "lz" / "VBAK" / "_metadata.json") in written
    with pytest.raises(FileExistsError):
        sap_landing.write(tmp_path / "lz")


# ---------------------------------------------------------------- TABLE~FIELD: written on request, matched by the pack since TB3

def test_tilde_names_are_written_and_keyed_that_way():
    files = dict(sap_landing.landing_files(tilde=True))
    assert json.loads(files["VBAK/_metadata.json"])["keyColumns"] == ["VBAK~MANDT", "VBAK~VBELN"]
    assert _csv_rows(files["VBAK/00000000000000000001.csv"])[0][:2] == ["VBAK~MANDT", "VBAK~VBELN"]
    change = _csv_rows(files["KNA1/00000000000000000002.csv"])
    assert change[0][-1] == "__rowMarker__" and change[1][1] == "0000000011"


def _schema(tilde: bool) -> Schema:
    info = []
    for name, (cols, _, _) in sap_demo.tables().items():
        info += [("dbo", name, sap_landing.column_name(name, c, tilde), "nvarchar", i) for i, c in enumerate(cols, 1)]
    return Schema.from_information_schema(info, schema="dbo")


def test_the_sap_pack_matches_table_tilde_field_names():
    """TB2 left this a known limitation; since round TB3 the table's own TABLE~FIELD is read as FIELD
    (tests/test_tb3_tilde_names.py has the rest)."""
    assert sap_pack.match(_schema(False)) is not None and len(sap_pack.match(_schema(False)).tables) == 17
    assert len(sap_pack.match(_schema(True)).tables) == 17
    p = plan(_schema(True))
    assert p.pack and p.summary().splitlines()[0] == plan(_schema(False)).summary().splitlines()[0]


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


def test_without_upload_nothing_is_sent():
    def never(*a):
        raise AssertionError("sent in a dry run")
    r = sap_landing.upload(sap_landing.landing_files(), LZ, send=never, token_provider=never)
    assert r["dry_run"] and r["sent"] == 0 and len(r["calls"]) == 36 * 3
    assert {c.split()[0] for c in r["calls"]} == {"PUT", "PATCH"}


def test_upload_creates_without_overwriting_and_never_deletes():
    files = sap_landing.landing_files()
    calls = []

    def send(method, url, headers, body):
        calls.append((method, url, dict(headers), body))
        return 201 if method == "PUT" else 202 if "append" in url else 200
    r = sap_landing.upload(files, LZ, upload=True, token_provider=lambda: "tok-secret", send=send)
    assert r["sent"] == len(calls) == 36 * 3 and not r.get("stopped_at")
    assert {m for m, *_ in calls} == {"PUT", "PATCH"}
    assert all(h.get("If-None-Match") == "*" for m, u, h, _ in calls if m == "PUT")
    appended = {u.split("/Files/LandingZone/")[1].split("?")[0]: b for m, u, h, b in calls if "action=append" in u}
    assert appended == {p: d for p, d in files}
    first = [u.split("/Files/LandingZone/")[1].split("?")[0] for m, u, *_ in calls if m == "PUT"][:3]
    assert first == ["T001/_metadata.json", "T001/00000000000000000001.csv", "TVKO/_metadata.json"]
    assert "tok-secret" not in json.dumps(r)


def test_upload_stops_at_a_file_that_is_already_there():
    sent = []

    def send(method, url, headers, body):
        sent.append(method)
        return 409 if method == "PUT" and "VBAK" in url else 201 if method == "PUT" else 200
    r = sap_landing.upload(sap_landing.landing_files(), LZ, upload=True, token_provider=lambda: "t", send=send)
    assert r["stopped_at"].startswith("PUT ") and "VBAK/_metadata.json" in r["stopped_at"]
    assert r["why"] == "already there, not overwritten" and "DELETE" not in sent


# ---------------------------------------------------------------- the CLI

def test_cli_mirror_writes_and_sends_nothing_without_upload(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sap_landing, "_urllib_send", lambda *a: pytest.fail("sent without --upload"))
    monkeypatch.setattr(sap_landing, "token_from_az", lambda: pytest.fail("token asked without --upload"))
    assert cli.main(["sap-demo", "mirror", "--out", str(tmp_path / "lz")]) == 0
    assert (tmp_path / "lz" / "VBAK" / "00000000000000000002.csv").exists()
    assert cli.main(["sap-demo", "mirror", "--out", str(tmp_path / "lz2"), "--landing-zone", LZ]) == 0
    assert not (tmp_path / "lz2").exists()                                              # sending writes no local folder
    out = capsys.readouterr().out
    assert "would send PUT" in out and "--upload" in out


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
