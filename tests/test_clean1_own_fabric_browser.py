"""Round CLEAN1 (28 December 2026): the calm /app page on a person's own Fabric, which the sample shop cannot show: a
capacity that is paused in the middle, Create with its confirmation, the read-back, and a map with many tables and long
names. AP2's hosted app (tests/test_ap2_browser.py: the synthetic SAP demo and an in-memory Fabric), nothing live.
The walk is mode "own" of tests/clean1_app_shell_browser.js; it has a file of its own because the two hosted apps patch
the same places. Screenshots: set CLEAN1_SHOTS to a folder to keep them."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("jwt")
from test_ap2_browser import served as ap2_served  # noqa: E402,F401  (AP2's hosted app on localhost)
from test_clean1_app_shell import STUDIO, _node, _plan, _plans  # noqa: E402
import test_vl4c_studio_view as vl4c  # noqa: E402
from fabric_backend import guided_clean  # noqa: E402


@pytest.fixture(scope="module")
def own(ap2_served):  # noqa: F811
    if not vl4c.AXE_JS.is_file():
        pytest.skip("the pinned axe-core is not installed (tests/test_clean1_app_shell.py installs it and fails in CI without it)")
    mp = pytest.MonkeyPatch()
    for name in (*STUDIO, guided_clean.ENV):
        mp.setenv(name, "1")
    yield ap2_served
    mp.undo()


def _many() -> dict:
    long = [("sales_order_item_with_delivery_dates_and_prices", "sales_order_header_from_the_new_system"),
            ("sales_order_header_from_the_new_system", "customer_master_all_company_codes"),
            ("sales_order_item_with_delivery_dates_and_prices", "customer_master_all_company_codes")]
    return {"24 tables": _plans()["seeded, 24 tables"], "long names": _plan(long),
            "40 tables": _plan([(f"t{i}", f"t{i + 1}") for i in range(39)])}


@pytest.mark.parametrize("w,h,scheme", [(1440, 900, "light"), (390, 844, "dark")])
def test_the_calm_page_on_a_persons_own_fabric(own, w, h, scheme):
    own["fresh"]()
    got = _node(own["origin"], w, h, scheme, "own", json.dumps(_many()))
    st = got["stops"]
    assert got["errors"] == []
    for name, m in st.items():
        assert m["page"]["x"] <= 0 and m["page"]["y"] <= 0 and m["wide"] == [], (name, m["wide"])
        assert len(m["scrollers"]["chat"]) <= 1 and len(m["scrollers"]["map"]) <= 1, (name, m["scrollers"])
        if m["chat"]:
            assert m["talk"]["height"] >= 0.75 * m["chat"]["height"] and m["inputs"] == 1, name
    for name in ("check", "paused", "decided", "dryrun", "built"):
        assert st[name]["chips"] and all(c["visible"] for c in st[name]["chips"]), (name, st[name]["chips"])
    paused = st["paused"]
    assert "The capacity is paused." in paused["end"]["text"] and "Resume the capacity in Fabric" in paused["end"]["text"]
    assert paused["end"]["whole"] and paused["chips"][0]["text"] == "Try again" and "Stopped" in paused["end"]["phase"]
    d = got["dialog"]
    assert d["inner"] and d["left"] >= 0 and d["right"] <= w and d["top"] >= 0 and d["bottom"] <= h and all(d["buttons"])
    assert "Yes, create them" in d["text"]
    for name in ("paused", "dialog", "built", "many"):
        assert got["axe_" + name] == [], (name, got["axe_" + name])
    assert got["graph"]["tables"] > 3 and got["graph"]["bad"] == [] and got["graph"]["clash"] == []
    many = got["many"]
    assert many["24 tables"]["tables"] == 24 and many["24 tables"]["bad"] == [] and many["24 tables"]["clash"] == []
    assert many["long names"]["tables"] == 3 and many["long names"]["over"] == 0
    assert many["40 tables"]["tables"] == 0 and "Too many tables to draw here" in many["40 tables"]["said"]
