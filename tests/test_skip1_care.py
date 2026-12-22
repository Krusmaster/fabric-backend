"""Round SKIP1: a data product built in this /app session after "Skip for now" is verified against what its Create built
(guided_build.built_on): the silver notebook and the pipeline's check notebook read as the dry run. The doubles are AP3's
(tests/ap3_support.py on AP1's and AP2's)."""
from __future__ import annotations

import pytest

pytest.importorskip("jwt")

from test_ap3_care import BUILD, CH, ITEM, app, build, keys, report_of, section, wait  # noqa: E402,F401
import ap1_support as s  # noqa: E402


@pytest.mark.parametrize("review", ["skipped", "accepted"])
def test_the_product_built_after_a_skip_verifies_its_notebooks(app, review):
    c, *_ = app
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": review}})
    v = build(c, {"action": "dry_run", **CH, "target": BUILD}).json()
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        assert wait(c, build, op["operation_id"])["status"] == "done"
    ver = section(report_of(c), "verify")
    assert not [x for x in ver["lines"] if x.startswith(("demo_lh_silver", "demo_lh_pipeline_check"))], ver["lines"]
    assert ver["facts"]["verified"] == 4 and ver["facts"]["differs"] == 1      # the pipeline that never ran, as before
