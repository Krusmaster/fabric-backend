"""LEFT1: on the calm /app page (KRUSGRAPH_APP_CLEAN) with the audit, the Clean up view or "My data is not in Fabric yet"
on too, the page scrolls instead of the chat, and the download card (KRUSGRAPH_APP_DOWNLOADS) pushed the next choices below
the window. Chromium at 1366 x 768 and 390 x 844; synthetic SAP demo, in-memory Fabric (tests/test_appdl1_app_downloads.py)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from fabric_backend import flow_state, guided_audit, guided_build, guided_clean, outside_fabric
from test_appdl1_app_downloads import served  # noqa: F401 - the hosted app on localhost with the card on

TESTS = Path(__file__).resolve().parent
BESIDE = {"alone": None, "audit": guided_audit.ENV, "sweep": "KRUSGRAPH_SWEEP", "outside": outside_fabric.ENV}
SHOTS = os.environ.get("LEFT1_SHOTS", "")


def _walk(served, monkeypatch, beside, size, mode):  # noqa: F811
    monkeypatch.setenv(guided_clean.ENV, "1")
    if BESIDE[beside]:
        monkeypatch.setenv(BESIDE[beside], "1")
    assert guided_clean.fits() is (beside == "alone")
    flow_state.clear()
    guided_build.BUILDS.clear()
    shot = [str(Path(SHOTS) / f"left1-{beside}-{size[0]}.png")] if SHOTS else []
    r = subprocess.run(["node", str(TESTS / "left1_next_choice_browser.js"), served, *map(str, size), mode, *shot], capture_output=True, text=True, timeout=400)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    assert "fatal" not in out, out["fatal"]
    assert out["errors"] == []
    return out


@pytest.mark.parametrize("size", ((1366, 768), (390, 844)), ids=("1366x768", "390x844"))
@pytest.mark.parametrize("beside", BESIDE)
def test_the_next_choice_is_in_view_under_the_download_card(served, monkeypatch, beside, size):  # noqa: F811
    out = _walk(served, monkeypatch, beside, size, "stay")
    for at in ("next", "tabbed"):
        n = out[at]
        assert 0 <= n["top"] and n["bottom"] <= n["window"] and n["uncovered"], (at, n)
    assert out["next"]["pageScrolls"] is (beside != "alone")
    assert out["order"] == {"after": True, "positive": 0, "next": True} and out["tab"]          # the card, then the choices, for Tab and a screen reader
    assert "drafts" not in out["next"]["focus"]                                                # the card takes no focus


@pytest.mark.parametrize("beside", ("alone", "audit"))
def test_a_person_who_has_scrolled_up_stays_there(served, monkeypatch, beside):  # noqa: F811
    out = _walk(served, monkeypatch, beside, (1366, 768), "up")
    assert out["early"] == 0 and out["up"] == [0, 0]


@pytest.mark.parametrize("size", ((1366, 768), (390, 844)), ids=("1366x768", "390x844"))
@pytest.mark.parametrize("beside", ("audit", "sweep", "outside"))
def test_a_page_that_stands_still_between_two_frames_is_not_taken_for_one_that_has_arrived(served, monkeypatch, beside, size):  # noqa: F811
    """LEFT1b: the card was put in while the page still glided to the choices, and the glide ended where they had been."""
    n = _walk(served, monkeypatch, beside, size, "busy")["next"]
    assert 0 <= n["top"] and n["bottom"] <= n["window"] and n["uncovered"], n
    assert abs(n["under"]) <= 2, n                                  # their end at the window's end: the glide's last step did not carry the page past them


@pytest.mark.parametrize("beside", ("alone", "audit"))
def test_a_person_who_turns_the_wheel_while_the_page_glides_is_left_there(served, monkeypatch, beside):  # noqa: F811
    out = _walk(served, monkeypatch, beside, (1366, 768), "wheel")
    assert out["before"][2] and out["after"] == out["before"], out             # the choices were out of view, and stay so
