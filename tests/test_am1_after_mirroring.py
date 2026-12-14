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


def test_a_mirror_without_a_known_system_says_so_and_plans_as_before(make):
    client_, _fake, priv, _log = make(n201.mill_endpoint)
    a = _post(client_, "/review", {**n201.MILL_SRC, "decisions": []}, priv).json()
    assert a["landing"]["words"] == "These are in a mirrored database; the table names do not say which system they came from."
    assert "pack" not in a["landing"] and "sap" not in a
