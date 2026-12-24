"""FX1: the home page goes quiet on a slow line (the flaky networkidle timeouts in CI).

Browser tests open the home page with goto("/", waitUntil="networkidle"); on GitHub's runners they sometimes timed out
after 30 s (tests/browser_check.js on PR #221, tests/n224_chat_flow_browser.js on PR #224). The cause: the film under
the headline plays on its own and downloads itself (2.3 MB), and site.js fetched /check's engine ahead (14 MB) after
six still seconds counted from the load event. Whenever the film took longer than that, the two downloads overlapped
and the page was never quiet for 500 ms within 30 s. Reproduced with Chromium's network throttling: at 3.5 Mbit/s the
page was quiet after 7.6 s, at 3 Mbit/s after 29.95 s, at 2.5 and 2 Mbit/s never. Now the still is counted from when
no film is fetching any more, so the engine never shares the line with the film the visitor is watching.
"""
import json
import os
import subprocess

import pytest

from tests.test_browser import CHROMIUM, ROOT, _playwright_available, site  # noqa: F401  (the fixture)

SITE_JS = (ROOT / "fabric_backend" / "static" / "site.js").read_text(encoding="utf-8")


def test_the_fetch_ahead_waits_for_the_film_and_respects_reduced_data():
    part = SITE_JS.split("n49: /check's engine, fetched ahead", 1)[1].split("mascot review page", 1)[0]
    assert "networkState === 2" in part and "filmsLoading()" in part          # NETWORK_LOADING: the film is still coming in
    assert "prefers-reduced-data: reduce" in part and "requestIdleCallback" in part
    assert "webdriver" not in part                                             # the same behaviour for tests and visitors


@pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")
def test_on_a_slow_line_the_home_page_goes_quiet_before_the_engine_is_fetched(site):  # noqa: F811
    r = subprocess.run(["node", str(ROOT / "tests" / "fx1_home_idle_browser.js"), site] + ([CHROMIUM] if CHROMIUM else []),
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0 and "Executable doesn't exist" in r.stderr and not os.environ.get("CI"):
        pytest.skip("Chromium is not available here")
    assert r.returncode == 0, r.stderr[-2000:]
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert not out["errors"], out["errors"]
    assert out["idle"] is not None, out                                        # networkidle within 30 s at 2 Mbit/s
    assert out["film_done"] is not None and out["film_done"] <= out["idle"], out
    # nothing of the engine before the film was in and the page was quiet
    assert all(t > out["idle"] for t in out["engine_started"]), out
    if out["connection"] and out["connection"]["type"] == "4g" and not out["connection"]["save"]:
        assert out["engine_started"], out                                      # and still fetched ahead afterwards
