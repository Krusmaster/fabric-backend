"""The synthetic SAP demo (fabric_backend/sap_demo.py): its rows give exactly the findings EXPECTED names, in SQLite,
and its files load the same rows in Fabric. Every value is made up; nothing comes from an SAP system."""
from __future__ import annotations

import csv
import json

import pytest

from fabric_backend import amounts, cli, evidence, privacy, sap_demo, sap_pack
from fabric_backend.infer import plan


@pytest.fixture(scope="module")
def run():
    schema, execute = sap_demo.sqlite()
    p = plan(schema)
    validation = evidence.validate(p, execute, max_items=200)
    return schema, p, validation, sap_pack.verification(validation, "local check of the demo", "2026-10-28")


def _pack(name: str) -> str:
    return sap_pack.table_name(name)


def test_a_run_on_the_demo_cannot_be_recorded_as_verified(run):
    report = sap_pack.verification(run[2], sap_demo.DEMO_WHERE, "2026-10-28")
    with pytest.raises(ValueError, match="synthetic rows"):
        sap_pack.write_verified(report)


def test_the_files_hold_the_same_rows(tmp_path):
    written = sap_demo.write_csv(tmp_path)
    assert (tmp_path / "load_sap_demo.py") in written
    types = json.loads((tmp_path / "_types.json").read_text(encoding="utf-8"))
    assert types["VBAK"]["NETWR"] == "decimal(15,2)" and types["VBAK"]["VBELN"] == "string"
    with (tmp_path / "VBAK.csv").open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0][:2] == ["MANDT", "VBELN"] and rows[1][1] == "0000000001"         # leading zeros kept as text
    nb = (tmp_path / "load_sap_demo.py").read_text(encoding="utf-8")
    assert 'saveAsTable("sap_" + name.lower())' in nb and "inferSchema\", False" in nb
    compile(nb, "load_sap_demo.py", "exec")


def test_no_value_looks_like_a_real_party():
    for name, (cols, _, rows) in sap_demo.tables().items():
        for r in rows:
            for v in r:
                if isinstance(v, str) and "@" in v:
                    assert v.endswith(".example.invalid"), (name, v)


def test_the_command_writes_the_folder(tmp_path, capsys):
    assert cli.main(["sap-demo", "--out", str(tmp_path / "demo")]) == 0
    assert (tmp_path / "demo" / "KNA1.csv").exists() and "Files/sap_demo" in capsys.readouterr().out


def test_the_one_cell_notebook_holds_the_same_rows_and_is_committed():
    from pathlib import Path
    nb = sap_demo.notebook_inline()
    compile(nb, "load_sap_demo_inline.py", "exec")
    data = json.loads(nb.split('json.loads(r"""', 1)[1].split('""")', 1)[0])
    assert {n: [tuple(r) for r in t["rows"]] for n, t in data.items()} == {n: [tuple(r) for r in rows] for n, (_, _, rows) in sap_demo.tables().items()}
    committed = Path(__file__).resolve().parent.parent / "examples" / "sap_demo" / "load_sap_demo_inline.py"
    assert committed.read_text(encoding="utf-8") == nb, "regenerate: fabric-backend sap-demo --notebook examples/sap_demo/load_sap_demo_inline.py"
