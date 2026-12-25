"""Round FLAKE1: review_plan's answer when the minute turns between two calls.

Seen in CI on 24 December 2026: test_n137's test_structured_content_with_the_flag_and_the_text_unchanged calls
review_plan(validate=True) twice (the module's function, then the same tool through the MCP client) and compares the two
JSON answers whole. review_plan stamps every check with the UTC minute it ran, so when the first call ran at 23:15 and
the second at 23:16 the answers differed in each of the 13 `checked_at` values and in the report's time column, and in
nothing else. The time is part of the answer and stays; the test's fixture now holds the clock still
(`review.now_minute`). Checked here with a clock that moves one minute at every reading: the n137 comparison holds, one
answer carries one minute, and two answers made a minute apart differ in the time only.
"""
from __future__ import annotations

import datetime as _dt
import json
import re

import pytest

from fabric_backend import review, server

import test_n137_card_reads_result as n137
from test_golden import SRC, fabric  # noqa: F401
from test_n137_card_reads_result import live_shop  # noqa: F401

MINUTE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\dZ")
START = _dt.datetime(2026, 12, 24, 23, 15, 59, tzinfo=_dt.timezone.utc)   # one second before the minute turns


@pytest.fixture
def turning_clock(monkeypatch):
    """A wall clock that is one minute later at every reading, wherever review_plan reads it."""
    real = _dt.datetime

    class Turning(real):
        readings = 0

        @classmethod
        def now(cls, tz=None):
            cls.readings += 1
            return (START + _dt.timedelta(minutes=cls.readings - 1)).astimezone(tz)
    monkeypatch.setattr(_dt, "datetime", Turning)
    monkeypatch.setattr(review, "datetime", Turning, raising=False)
    return Turning


def test_the_n137_comparison_holds_when_the_minute_turns_between_the_calls(turning_clock, live_shop):  # noqa: F811
    n137.test_structured_content_with_the_flag_and_the_text_unchanged(live_shop)
    stamps = set(MINUTE.findall(server.review_plan(**SRC, validate=True)))
    assert stamps == {n137.LIVE_AT}                                   # the live run's one moment, in the file and the report


def test_one_answer_carries_one_minute_and_two_answers_differ_in_the_time_only(fabric, turning_clock):  # noqa: F811
    assert review.now_minute() == "2026-12-24T23:15Z"                 # UTC, to the minute, as the file always had it
    first, second = (server.review_plan(**SRC, validate=True) for _ in range(2))
    for text, at in ((first, "2026-12-24T23:16Z"), (second, "2026-12-24T23:17Z")):
        items = json.loads(text)["review"]["items"]
        assert len(items) == 13 and {it["check"]["checked_at"] for it in items} == {at}   # one reading for the answer
        assert set(MINUTE.findall(text)) == {at}
    assert first != second and MINUTE.sub("<minute>", first) == MINUTE.sub("<minute>", second)
