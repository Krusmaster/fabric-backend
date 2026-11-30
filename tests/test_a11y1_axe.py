"""A11Y1 (30 November 2026, backlog X-12): axe-core on every site page and the Model editor's pages, with every change.

The browser tests run in CI's `test` job (the job with Playwright's Chromium). axe-core is the pinned devDependency in
tests/fixtures/a11y1_axe (package.json and package-lock.json, installed with `npm ci` when missing, never loaded from a
CDN), injected into each page from disk. Its rules tagged wcag2a, wcag2aa, wcag21a and wcag21aa run at 375 and 1280 px,
in the light and the dark colour scheme:

- every page of the sitemap (discovery.sitemap_paths(): the public pages and the docs' sub-pages) and the check page
  with the sample example drawn (tests/a11y1_site_axe.js, against a local server);
- the editor's rendered pages kept as fixtures, tests/fixtures/n198/ (the Data product page's states) and
  tests/fixtures/n225/ (Review, Choose what to build, Data product, catalog, Copilot), written by the workload's vitest;
- the live editor in the W13 end-to-end harness (tests/a11y1_editor_axe.js) when workload/Workload/node_modules is
  installed: not in CI's `test` job, which does not install the workload's packages (see docs/ACCESSIBILITY.md).

Any violation fails, whatever its impact. The exclusions are narrow, named in the scripts and in docs/ACCESSIBILITY.md.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from fabric_backend.discovery import sitemap_paths

ROOT = Path(__file__).resolve().parents[1]
AXE_DIR = ROOT / "tests" / "fixtures" / "a11y1_axe"
AXE_JS = AXE_DIR / "node_modules" / "axe-core" / "axe.min.js"
AXE_VERSION = "4.14.0"
WORKLOAD = ROOT / "workload" / "Workload"
CHROMIUM = os.environ.get("PLAYWRIGHT_CHROMIUM") or ""
ON_CI = os.environ.get("CI") == "true"
# states a path alone cannot show: /check with the sample drawn (the map, the evidence), with and without the guide
EXTRA_STATES = ["/check?example=sample", "/check?example=sample&guide=1"]
FIXTURES = sorted((ROOT / "tests" / "fixtures" / d / f) for d in ("n198", "n225")
                  for f in os.listdir(ROOT / "tests" / "fixtures" / d) if f.endswith(".html"))
TRUST = (ROOT / "fabric_backend" / "page_templates" / "TRUST.md").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "ACCESSIBILITY.md").read_text(encoding="utf-8")


def _need(why: str):
    """In CI a missing browser or axe-core fails the test; elsewhere it is skipped."""
    if ON_CI:
        pytest.fail(why)
    pytest.skip(why)


def _playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], cwd=ROOT,
                                                         capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def axe() -> Path:
    if not _playwright():
        _need("node + playwright not available")
    if not AXE_JS.is_file():
        npm = shutil.which("npm")
        if not npm:
            _need("npm is needed to install the pinned axe-core")
        r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=AXE_DIR, capture_output=True,
                           text=True, timeout=300)
        if r.returncode != 0 or not AXE_JS.is_file():
            _need(f"npm ci in {AXE_DIR} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return AXE_JS


def _run(script: str, *args: str, timeout: int) -> dict:
    out = subprocess.run(["node", str(ROOT / "tests" / script), *args] + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT,
                         capture_output=True, text=True, timeout=timeout)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def _summary(violations: list[dict], where: str) -> list[str]:
    seen = []
    for v in violations:
        line = f"{v['rule']} ({v['impact']}) on {v[where]} at {v['width']} px {v['theme']}: {v['target']} {v['html'][:100]}"
        if line not in seen:
            seen.append(line)
    return seen[:25]


# ------------------------------------------------------------------ the pinned axe-core, from disk ---------------------

def test_axe_core_is_a_pinned_devdependency_with_a_lock():
    pkg = json.loads((AXE_DIR / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((AXE_DIR / "package-lock.json").read_text(encoding="utf-8"))
    assert pkg["devDependencies"] == {"axe-core": AXE_VERSION}                     # exact, no range
    entry = lock["packages"]["node_modules/axe-core"]
    assert entry["version"] == AXE_VERSION and entry["integrity"].startswith("sha512-")
    assert entry["resolved"] == f"https://registry.npmjs.org/axe-core/-/axe-core-{AXE_VERSION}.tgz"
    for script in ("a11y1_site_axe.js", "a11y1_editor_axe.js"):
        text = (ROOT / "tests" / script).read_text(encoding="utf-8")
        assert "readFileSync(axePath" in text and not re.search(r"https?://[^'\"]*(axe|cdn)", text), script
        for tag in ("'wcag2a'", "'wcag2aa'", "'wcag21a'", "'wcag21aa'"):
            assert tag in text, (script, tag)
    assert f"axe-core {AXE_VERSION}" in DOC


# ------------------------------------------------------------------ every site page ------------------------------------

def test_every_site_page_has_no_axe_violation_at_two_widths_light_and_dark(axe):
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only"}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    pages = sitemap_paths() + EXTRA_STATES
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        report = _run("a11y1_site_axe.js", base, json.dumps(pages), str(axe), timeout=1500)
    finally:
        proc.terminate(); proc.wait(timeout=10)
    assert report["axe"] == AXE_VERSION
    assert report["errors"] == [], report["errors"][:10]
    assert report["pages"] == len(pages) >= 80 and report["runs"] == 4 * len(pages)
    assert report["excluded"] == []
    assert report["violations"] == [], _summary(report["violations"], "page")


# ------------------------------------------------------------------ the editor's pages, kept as fixtures ---------------

def test_the_editor_fixture_pages_have_no_axe_violation(axe):
    assert len(FIXTURES) >= 16
    report = _run("a11y1_site_axe.js", "http://127.0.0.1:9", json.dumps([p.as_uri() for p in FIXTURES]), str(axe), timeout=900)
    assert report["errors"] == [], report["errors"][:10]
    assert report["runs"] == 4 * len(FIXTURES)
    assert report["violations"] == [], _summary(report["violations"], "page")


# ------------------------------------------------------------------ the live editor (W13 harness) ----------------------

def test_the_live_editor_has_no_axe_violation_but_the_known_ones(axe, tmp_path):
    if not (WORKLOAD / "node_modules" / "esbuild").is_dir():
        pytest.skip("workload/Workload/node_modules is not installed (npm ci there); CI's test job does not install it")
    report = _run("a11y1_editor_axe.js", str(tmp_path), sys.executable, str(axe), timeout=1500)
    assert report["axe"] == AXE_VERSION
    assert report["errors"] == [], report["errors"]
    assert set(report["states"]) >= {"empty state", "source picked", "review and check", "choose what to build", "dry run",
                                      "result and next steps", "data product page", "no access (Fabric answers 403)"}
    assert report["runs"] >= 29
    assert report["violations"] == [], _summary(report["violations"], "state")
    # the known findings are left to their owner and named in the findings doc; nothing else hides behind them
    assert {k["owner"] for k in report["known"]} == {"U1"} and "U1" in DOC
    # U1: Choose what to build is the dry run's Change drawer, so the dry run's data flow boxes are on that page too; and
    # after Create of the suggested set (which builds the gold views) the result's data flow has the same boxes
    assert all(v["rule"] == "label-content-name-mismatch" and v["state"] in ("dry run", "choose what to build", "result and next steps")
               for v in report["known_found"])


# ------------------------------------------------------------------ what /trust and the findings say ------------------

def test_trust_has_an_accessibility_row_with_what_was_checked_and_no_claim():
    std = TRUST[TRUST.index("## Standards"): TRUST.index("## Search engines and AI crawlers")]
    row = next(r for r in std.splitlines() if r.startswith("| Accessibility"))
    assert row.count(" | ") == 3                                          # has, does not have, next
    for words in (f"axe-core {AXE_VERSION}", "every page of this site", "375 and 1280", "light and dark",
                  "screen reader", "Fabric", "(/accessibility)", "docs/ACCESSIBILITY.md"):
        assert words in row, words
    assert "No statement that the site or the editor meets WCAG" in row                # said as a gap, never as a claim
    assert not re.search(r"\b(compliant|compliance|conformant|conformance|conforms|certified|approved)\b", row, re.I), row


def test_the_findings_doc_says_what_was_checked_and_what_was_not():
    for words in ("What was checked", "What was not checked", "Fixed in A11Y1", "Left open", "screen reader",
                  "Fabric's own themes", "U1", "[data-tabster-dummy]", "label-content-name-mismatch", "color-contrast"):
        assert words in DOC, words
    assert not re.search(r"\b(WCAG compliant|conformant|compliance with)\b", DOC, re.I)
