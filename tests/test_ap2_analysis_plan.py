"""AP2 (18 Nov 2026): analysis_plan's rules on the synthetic SAP samples, with goldens and edge cases.

The rules are deterministic (no AI): the same plan and counts give the same answer, byte for byte. The worked example of
the design (AP1) is the repository's 24-month sample sap_sd; the small SAP demo (a few days of October 2026) must say
forecasting is missing; the 36-month generated demo (sap_demo36) must make A7, A8 and A3 ready, each with its reason.
Regenerate the goldens deliberately with KRUSGRAPH_UPDATE_GOLDEN=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fabric_backend import analysis_notebook, analysis_plan, notebook, sap_demo, sap_demo36, sap_sample
from fabric_backend.infer import PlanInputError, plan

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="lh-1", item_name="demo_lh", schema="sap",
            schemas_enabled=True)


def _golden(name: str, value) -> None:
    path = GOLDEN / f"ap2_{name}.json"
    text = json.dumps(value, indent=1, sort_keys=True, default=str) + "\n"
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"no golden file {path.name}: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8"), f"{path.name} changed; regenerate deliberately if that is right"


def _run(src, **kw):
    s, execute = src
    return analysis_plan.recommend(plan(s), execute, **kw)


def _by(out):
    return {e["analysis"]: e for e in out["recommendations"]}


@pytest.fixture(scope="module")
def demo36():
    return _run(sap_demo36.sqlite())


def test_the_catalogue_has_ten_analyses_each_with_a_rule_and_a_notebook_phase():
    cat = analysis_plan.catalogue()
    ids = [a["id"] for a in cat["analyses"]]
    assert ids == [f"A{i}" for i in range(1, 11)]
    assert {a["notebook"] for a in cat["analyses"] if a["id"] in ("A7", "A8", "A3")} == {"P1"}
    assert all(a["rule"].startswith("R") and 1 <= a["value"] <= 5 for a in cat["analyses"])
    with pytest.raises(PlanInputError, match="only 'o2c'"):
        analysis_plan.catalogue("p2p")


def test_the_answer_is_deterministic(demo36):
    again = _run(sap_demo36.sqlite())
    assert json.dumps(again, sort_keys=True, default=str) == json.dumps(demo36, sort_keys=True, default=str)


def test_personal_data_columns_are_never_read():
    s, execute = sap_demo36.sqlite()
    seen = []

    def spy(sql):
        seen.append(sql)
        return execute(sql)
    out = analysis_plan.recommend(plan(s), spy)
    text = " ".join(seen) + json.dumps(out)
    for col in ("NAME1", "STRAS", "PSTLZ", "ORT01", "TELF1", "SMTP_ADDR", "NAMEV"):
        assert f"[{col}]" not in text and f".{col}" not in text, col
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in seen)  # read-only
    assert len(seen) <= 20


# ------------------------------------------------------------------ the notebooks -----------------------------------
