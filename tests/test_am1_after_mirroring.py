"""Round AM1 (backlog U-26), 30 November 2026: the "after mirroring" path of the Model item, on the SAP-shaped fixture as a
mirrored database.

The editor's path (workload/.../afterMirroring.ts) is: choose the mirrored database, read what landed the tables
(answer.landing), the pack by its key columns, a CSN file optional, then Check, Dry run and Create. This drives the same
calls the editor makes (/review, /check, /build) against n201's fake mirrored database (Get Mirrored Database as Learn's
REST page shows it, a read-only SQL analytics endpoint on SQLite), twice: the SAP-shaped tables with MANDT, and the same
tables without it. No Fabric, no Azure: the fakes answer. Not run against a real mirror (backlog I-25).
"""
import pytest

pytest.importorskip("jwt")

import golden_support as gs  # noqa: E402
import test_n201_mirrored as n201  # noqa: E402
from test_n201_mirrored import FLOW, SAP_SRC, _notebook_of, _post, _writes, make  # noqa: E402,F401
from test_workload_api import keys  # noqa: E402,F401


def without_mandt():
    tables = {}
    for name, (cols, rows) in n201.sap_tables().items():
        keep = [i for i, c in enumerate(cols) if c not in ("MANDT", "CLIENT", "RCLNT")]   # the client, as ADRC names it too
        tables[name] = ([cols[i] for i in keep], ["nvarchar"] * len(keep), [tuple(r[i] for i in keep) for r in rows])
    return n201.endpoint(tables)


@pytest.mark.parametrize("sql, client", [(n201.sap_endpoint, "with MANDT"), (without_mandt, "without MANDT")])
def test_the_after_mirroring_path_on_the_sap_shaped_mirror(make, sql, client):
    client_, fake, priv, log = make(sql)
    # 1. the mirrored database is chosen; the review names what landed the tables, the pack is chosen by its key columns
    a = _post(client_, "/review", {**SAP_SRC, "decisions": []}, priv)
    assert a.status_code == 200, a.text
    a = a.json()
    landing = a["landing"]
    assert landing["words"].startswith(f"These look like mirrored SAP tables {client}"), landing["words"]
    assert landing["applied"] is False and not landing["ambiguous"]
    assert landing["pack"] == {"suggested": "sap", "engine": "sap",
                               "words": "The sap pack fits these tables, and it is the one the plan reads."}
    assert landing["metadata"]["kind"] == "CSN" and landing["metadata"]["state"] == "optional"     # 2. CSN optional
    assert any("Unverified" in u for u in landing["unverified"])                                    # the Tables layout (I-25)
    items = {it["id"]: it for it in a["review"]["items"]}
    vbap = items["key:VBAP"]
    assert vbap["rule"] == "SAP pack" and vbap["columns"][-2:] == ["VBELN", "POSNR"]
    assert ("MANDT" in vbap["columns"]) is (client == "with MANDT")
    assert a["sap"]["client_dropped"] is (client == "without MANDT")
    # 3. check: every key and link counted on the mirrored rows, read-only
    c = _post(client_, "/check", {**SAP_SRC, "review": a["review"]}, priv)
    assert c.status_code == 200, c.text
    assert c.json()["landing"]["words"] == landing["words"]
    # 4. dry run: names the target lakehouse (the default), writes nothing
    d = _post(client_, "/build", {**SAP_SRC, "review": a["review"], "outputs": FLOW}, priv).json()
    assert d["target"]["lakehouse"] == "demo_lh" and d["target"]["how"] == "default"
    assert all(not o.get("refusal") and not o["answer"].get("error") for o in d["outputs"]), d["outputs"]
    assert not _writes(fake)
    # 5. create: the silver notebook on the target lakehouse, reading the mirror where it is; the mirror is only read
    made = _post(client_, "/build", {**SAP_SRC, "review": a["review"], "outputs": FLOW[:1], "dry_run": False}, priv).json()
    assert not made["refused"], made
    assert [x["route"] for x in fake.created] == ["notebooks"]
    assert f'"default_lakehouse": "{gs.LH}"' in _notebook_of(fake)
    import re
    assert not any(re.match(r"\s*(CREATE|ALTER|DROP|INSERT|UPDATE|DELETE)", q, re.I) for q in log.log)


def test_a_mirror_without_a_known_system_says_so_and_plans_as_before(make):
    client_, _fake, priv, _log = make(n201.mill_endpoint)
    a = _post(client_, "/review", {**n201.MILL_SRC, "decisions": []}, priv).json()
    assert a["landing"]["words"] == "These are in a mirrored database; the table names do not say which system they came from."
    assert "pack" not in a["landing"] and "sap" not in a
