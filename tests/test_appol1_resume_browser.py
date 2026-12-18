"""Round APPOL1: /app after a reload. Before APPOL1 a reload started from nothing: the workspace, source and schema had to
be found again. Now the session remembers the place it last checked (guided_app.LAST, in memory with the session, never
in the browser) and the page's first step offers "Continue with demo › demo_lh › dbo" first, which checks that place
again. Start over, and a new sign-in, offer nothing to continue.

In Chromium: tests/appol1_resume_browser.js with tests/test_ap1_browser.py's hosted app and the synthetic SAP demo.
Without a browser: tests/test_appol1_resume.py."""
from __future__ import annotations

import json
import subprocess

from test_ap1_browser import TESTS, served  # noqa: F401  (AP1's hosted app on localhost)

PLACE = "demo › demo_lh › dbo"


def test_a_reload_offers_to_continue_with_the_place_last_checked(served):  # noqa: F811
    r = subprocess.run(["node", str(TESTS / "appol1_resume_browser.js"), served["origin"]],
                       capture_output=True, text=True, timeout=300, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    assert out["errors"] == []
    assert not any(x.startswith("Continue with") for x in out["firstButtons"])
    assert out["afterReload"][0] == "Continue with " + PLACE and out["primary"] is True
    assert "Continue with " + PLACE in out["resumed"] and "17 tables, 24 links" in out["resumed"]
    assert not any(x.startswith("Continue with") for x in out["afterStartOver"])
    assert not any(x.startswith("Continue with") for x in out["otherSession"])
