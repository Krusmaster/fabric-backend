"""Round EVALMERGE1 (26 December 2026): one scorer, tools/eval_tool_choice.py, reads both tool-choice sets.

- "eval1": tests/data/tool_choice_eval.json (round EVAL1, 40 questions, 20 English and 20 Swedish).
- "agt2": tests/data/tool_selection_eval.jsonl (round AGT2, 57 prompts, 39 English and 18 Swedish). The file keeps its
  place and format: tests/test_agt2_machine_discovery.py reads it for its own term check, which stays as it is.
The ranking is Okapi BM25 over each registered tool's name and description (no network, no AI model). The floors below
are what the descriptions reached on 26 December 2026, per set, per language and combined. A description edit that
loses a question's words fails here; one that wins them lets a floor be raised. A floor is not met by adding keywords
to a description: see docs/DISCOVERY-SETTINGS.md, section 7. The scores say nothing about how a real model chooses.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("krusgraph_eval_tool_choice_merge", ROOT / "tools" / "eval_tool_choice.py")
ev = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ev
_spec.loader.exec_module(ev)

TOOLS = ev.registry()
NAMES = {t["name"] for t in TOOLS}
QS, DROPPED = ev.all_questions()
RESULT = ev.evaluate_all(TOOLS)

# 26 December 2026, hits counted with an accepted tool among the first k of all registered tools.
#   eval1    (40): top-1 25, top-3 29; English (20) 17 and 18; Swedish (20) 8 and 11
#   agt2     (57): top-1 28, top-3 41; English (39) 25 and 33; Swedish (18) 3 and 8
#   combined (97): top-1 53, top-3 70; English (59) 42 and 51; Swedish (38) 11 and 19
FLOOR = {
    "eval1": {"all": (25, 29), "en": (17, 18), "sv": (8, 11)},
    "agt2": {"all": (28, 41), "en": (25, 33), "sv": (3, 8)},
    "combined": {"all": (53, 70), "en": (42, 51), "sv": (11, 19)},
}
SIZE = {"eval1": {"all": 40, "en": 20, "sv": 20}, "agt2": {"all": 57, "en": 39, "sv": 18},
        "combined": {"all": 97, "en": 59, "sv": 38}}


def _rows(name: str, lang: str) -> list[dict]:
    return [r for r in RESULT["rows"] if (name == "combined" or r["set"] == name) and (lang == "all" or r["lang"] == lang)]


def test_both_sets_are_read_in_full_with_no_exact_duplicates():
    assert DROPPED == RESULT["duplicates_dropped"] == 0
    assert len(QS) == len(RESULT["rows"]) == 97
    assert {q["set"] for q in QS} == {"eval1", "agt2"}
    assert len({(q["set"], q["id"]) for q in QS}) == len(QS)
    assert len({q["id"] for q in QS}) == len(QS)                              # the two sets' ids do not collide
    for name, by_lang in SIZE.items():
        for lang, n in by_lang.items():
            assert len(_rows(name, lang)) == RESULT["sets"][name][lang]["n"] == n, (name, lang)


def test_the_agt2_file_is_mapped_field_by_field():
    raw = ev.agt2_questions()
    assert len(raw) == 57
    for q in raw:
        assert set(q) == {"id", "lang", "question", "expected", "register", "listing"}, q["id"]
        assert q["lang"] in {"en", "sv"} and q["question"].strip(), q["id"]


def test_an_exact_duplicate_is_counted_once():
    qs = [{"id": "x", "lang": "en", "question": "Q", "expected": "start"}]
    orig = ev.questions, ev.agt2_questions
    try:
        ev.questions = lambda: qs
        ev.agt2_questions = lambda: [*qs, {"id": "y", "lang": "en", "question": "Q", "expected": "lineage"}]
        got, dropped = ev.all_questions()
    finally:
        ev.questions, ev.agt2_questions = orig
    assert dropped == 1 and [q["id"] for q in got] == ["x", "y"]   # the same words with another tool is not a duplicate


def test_every_expected_and_acceptable_tool_in_both_sets_exists_in_the_registry():
    missing = sorted({(q["set"], q["id"], n) for q in QS for n in [q["expected"], *q.get("acceptable", [])]
                      if n not in NAMES})
    assert not missing, f"not registered: {missing}"


def test_the_combined_ranking_is_deterministic_and_matches_each_set_alone():
    assert ev.evaluate_all(TOOLS) == RESULT
    alone = ev.evaluate(ev.questions(), TOOLS)
    assert RESULT["sets"]["eval1"] == alone["totals"]


def test_top1_and_top3_stay_at_or_above_the_floor_per_set_and_combined():
    misses = [(r["set"], r["id"], r["expected"], r["best"]) for r in RESULT["rows"] if r["best"] > 3]
    for name, by_lang in FLOOR.items():
        for lang, (top1, top3) in by_lang.items():
            rs = _rows(name, lang)
            got1, got3 = sum(r["best"] <= 1 for r in rs), sum(r["best"] <= 3 for r in rs)
            assert got1 >= top1, f"{name} {lang} top-1: {got1} < {top1}; misses {misses}"
            assert got3 >= top3, f"{name} {lang} top-3: {got3} < {top3}; misses {misses}"


def test_the_cli_prints_each_set_and_the_combined_totals(capsys):
    assert ev.main([]) == 0
    out = capsys.readouterr().out
    for line in ("eval1    all  n=40", "agt2     all  n=57", "combined all  n=97", "combined sv   n=38",
                 "exact duplicates dropped: 0"):
        assert line in out, line
    assert ev.main(["--set", "agt2"]) == 0
    out = capsys.readouterr().out
    assert "agt2     all  n=57" in out and "eval1 " not in out and "combined" not in out
