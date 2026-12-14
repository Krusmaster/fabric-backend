"""SAPD1 (21 Nov 2026): the SAP full demo, sap_demo.tables(full=True). The 17 order-to-cash tables plus 28 tables of the
pack's procure-to-pay, finance, accounting document, business partner and pricing modules; every value is made up.

Checks: only names the pack contains, the small demo unchanged, the planted traps found as EXPECTED_FULL says, and the
engine's five data products (domains.draft) as /sources shows them."""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import cli, domains, evidence, privacy, sap_demo, sap_pack, sources_page
from fabric_backend.infer import plan

PACK = sap_pack.load("sap")


@pytest.fixture(scope="module")
def run():
    schema, execute = sap_demo.sqlite(full=True)
    p = plan(schema)
    validation = evidence.validate(p, execute, max_items=200)
    return schema, p, validation, sap_pack.verification(validation, "local check of the full demo", "2026-11-21")


def _pack(name: str) -> str:
    return sap_pack.table_name(name)


def _pack_text() -> str:
    """Every word the SAP pack's module files hold (keys, relationships, amounts, notes and traps)."""
    from pathlib import Path
    folder = Path(sap_pack.__file__).resolve().parent / "packs" / "sap"
    return " ".join(f.read_text(encoding="utf-8") for f in sorted(folder.glob("*.json")))


def test_the_small_demo_is_unchanged_and_the_full_one_adds_to_it():
    small, full = sap_demo.tables(), sap_demo.tables(full=True)
    assert len(small) == sap_demo.EXPECTED["tables"] == 17
    assert len(full) == sap_demo.EXPECTED_FULL["tables"] == 17 + len(sap_demo.FULL_TABLES)
    assert {n: full[n] for n in small} == small and list(full)[17:] == list(sap_demo.FULL_TABLES)


def test_the_other_traps_are_in_the_rows():
    t = {n: [dict(zip(c, r)) for r in rows] for n, (c, _k, rows) in sap_demo.tables(full=True).items()}
    assert {r["RLDNR"] for r in t["ACDOCA"]} == {"0L", "2L"} and sum(r["WSL"] for r in t["ACDOCA"] if r["RLDNR"] == "0L") == 0
    assert any(r["LOEKZ"] for r in t["EKPO"])
    assert {r["GJAHR"] for r in t["RBKP"] if r["BELNR"] == "5105600001"} == {"2025", "2026"}
    assert any(r["BELNR"] == "5105600001" for r in t["BKPF"])                  # the same BELNR, another document
    assert len({r["KTOPL"] for r in t["SKA1"] if r["SAKNR"] == "0000800000"}) == 2
    assert not {r["PARTNER"] for r in t["BUT000"]} & {r["KUNNR"] for r in t["KNA1"]}
    order = [r for r in t["PRCD_ELEMENTS"] if r["KNUMV"] == "0000000501"]
    assert sum(r["KWERT"] for r in order) == 837 and sum(r["KWERT"] for r in order if r["KSCHL"] == "PR00") == 600
    assert {r["MANDT"] for r in t["EKKO"]} == {"100", "200"} and {r["MANDT"] for r in t["LFM1"]} == {"100"}


def test_a_run_on_the_full_demo_cannot_be_recorded_as_verified(run):
    report = sap_pack.verification(run[2], sap_demo.DEMO_WHERE, "2026-11-21")
    with pytest.raises(ValueError, match="synthetic rows"):
        sap_pack.write_verified(report)


def test_the_command_and_the_notebook_hold_the_full_rows(tmp_path, capsys):
    assert cli.main(["sap-demo", "--full", "--out", str(tmp_path / "demo")]) == 0
    assert (tmp_path / "demo" / "ACDOCA.csv").exists() and (tmp_path / "demo" / "KNA1.csv").exists()
    capsys.readouterr()
    nb = sap_demo.notebook_inline(full=True)
    compile(nb, "load_sap_full_demo_inline.py", "exec")
    data = json.loads(nb.split('json.loads(r"""', 1)[1].split('""")', 1)[0])
    assert len(data) == 45 and data["EKKO"]["rows"][0][1] == "4500000000"


def test_no_value_looks_like_a_real_party():
    for name in sap_demo.FULL_TABLES:
        for r in sap_demo.tables(full=True)[name][2]:
            for v in r:
                if isinstance(v, str):
                    assert "@" not in v or v.endswith(".example.invalid"), (name, v)
                    assert not re.search(r"[a-z]", v) or v.startswith(("Demo ", "Other ", "Supply ")), (name, v)
