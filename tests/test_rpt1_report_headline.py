"""Round RPT1 (15 December 2026): the "Since last time" report's headline follows its sections. A live run showed
"all is well. Nothing needs you." above a verify_build section marked "Worth a look" (an API for GraphQL recorded at
Create no longer in the workspace's item list, so "not checked"), with no pipeline and no health row ("Nothing yet").
The headline counted only "Needs a look" sections. Now it counts "Worth a look" too; "Nothing yet" and "Not read" are
not findings and leave it as it was. Fakes only (AP3's doubles); no Fabric, invented names.
"""
from __future__ import annotations

import pytest

pytest.importorskip("jwt")

from test_ap3_care import app, built_here, keys, report_of  # noqa: E402,F401
from fabric_backend import guided_care  # noqa: E402


def sec(key: str, state: str) -> dict:
    return guided_care._section(key, state, [f"{key} read"])


def stub(monkeypatch, states: dict) -> None:
    """Each of the four parts answers with the given state and no signals, so nothing is proposed."""
    def part(key):
        return lambda p: (sec(key, states[key]), {})
    monkeypatch.setattr(guided_care, "SECTIONS", tuple((k, part(k)) for k, _ in guided_care.SECTIONS))


LIVE = {"pipeline": "none", "health": "none", "verify": "warn", "drift": "ok"}


def test_a_section_worth_a_look_is_counted_in_the_headline(app, monkeypatch):
    c, _, _ = app
    built_here(c)
    stub(monkeypatch, LIVE)
    r = report_of(c)
    assert r["actions"] == []
    assert [x["state"] for x in r["sections"]] == ["none", "none", "warn", "ok"]
    assert r["say"].endswith(": 1 of 4 parts is worth a look.") and "all is well" not in r["say"]


def test_all_fine_still_says_all_is_well(app, monkeypatch):
    c, _, _ = app
    built_here(c)
    stub(monkeypatch, {k: "ok" for k in LIVE})
    assert report_of(c)["say"].endswith(": all is well. Nothing needs you.")


def test_nothing_yet_alone_is_not_a_finding(app, monkeypatch):
    c, _, _ = app
    built_here(c)
    stub(monkeypatch, {"pipeline": "none", "health": "none", "verify": "ok", "drift": "ok"})
    assert report_of(c)["say"].endswith(": all is well. Nothing needs you.")


@pytest.mark.parametrize("states, actions, said", [
    (["ok", "ok", "ok", "ok"], [], "all is well. Nothing needs you."),
    (["none", "none", "none", "none"], [], "all is well. Nothing needs you."),
    (["none", "none", "warn", "ok"], [], "1 of 4 parts is worth a look."),
    (["warn", "ok", "warn", "ok"], [], "2 of 4 parts are worth a look."),
    (["bad", "ok", "ok", "ok"], [], "1 of 4 parts needs a look."),
    (["bad", "bad", "ok", "ok"], [], "2 of 4 parts need a look."),
    (["bad", "warn", "ok", "ok"], [], "1 of 4 parts needs a look, 1 more is worth a look."),
    (["bad", "warn", "warn", "none"], [], "1 of 4 parts needs a look, 2 more are worth a look."),
    (["ok", "ok", "ok", "ok"], [{"act": "refresh_model"}], "a few things to look at."),
])
def test_the_headline_is_the_sections_states(states, actions, said):
    sections = [sec(k, s) for (k, _), s in zip(guided_care.SECTIONS, states)]
    assert guided_care.headline(sections, actions) == said
