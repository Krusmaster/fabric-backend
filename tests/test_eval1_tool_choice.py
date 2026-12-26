"""Round EVAL1 (26 December 2026): which tool a question leads to, scored offline (tools/eval_tool_choice.py).

tests/data/tool_choice_eval.json holds 40 questions (20 English, 20 Swedish) on the synthetic shop sample, each with the
tool an agent should call first, sometimes acceptable alternatives, and a reason. The scorer ranks every registered tool
by Okapi BM25 over its name and description (no network, no AI model). The floors below are what the descriptions
reached on 26 December 2026; a description edit that loses a question's words fails here, one that wins them lets the
floor be raised. A floor is not met by adding keywords to a description: see docs/DISCOVERY-SETTINGS.md, section 7.
The scores say nothing about how a real model chooses; the manual mode of the script is for that.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("krusgraph_eval_tool_choice", ROOT / "tools" / "eval_tool_choice.py")
ev = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ev
_spec.loader.exec_module(ev)

QS = ev.questions()
TOOLS = ev.registry()
NAMES = {t["name"] for t in TOOLS}
RESULT = ev.evaluate(QS, TOOLS)

# 26 December 2026, counted over 40 questions: top-3 29 (72.5 %), top-1 25 (62.5 %); English 18 of 20 in the top 3,
# Swedish 11 of 20 (the descriptions are English only).
FLOOR = {"all": {"top1": 25, "top3": 29}, "en": {"top3": 18}, "sv": {"top3": 11}}


def _hits(lang: str, k: int) -> int:
    return sum(r["best"] <= k for r in RESULT["rows"] if lang == "all" or r["lang"] == lang)


def test_the_set_has_40_questions_half_swedish_half_english():
    assert len(QS) == 40 and len({q["id"] for q in QS}) == 40
    assert sum(q["lang"] == "en" for q in QS) == sum(q["lang"] == "sv" for q in QS) == 20
    for q in QS:
        assert set(q) <= {"id", "lang", "question", "expected", "acceptable", "reason"}, q["id"]
        assert q["id"].startswith(q["lang"] + "-") and q["question"].strip() and q["reason"].strip(), q["id"]
        assert q["expected"] not in q.get("acceptable", []), q["id"]


def test_every_expected_and_acceptable_tool_exists_in_the_registry():
    """A renamed or removed tool breaks here, by name, instead of silently lowering the score."""
    missing = sorted({(q["id"], n) for q in QS for n in [q["expected"], *q.get("acceptable", [])] if n not in NAMES})
    assert not missing, f"not registered: {missing}"


def test_the_set_covers_the_guided_path_the_drafts_the_readers_and_the_creating_tools():
    expected = {q["expected"] for q in QS}
    for name in ("start", "plan_backend", "validate_plan", "join_path", "sample_rows", "describe_backend",
                 "query_graphql", "verify_build", "lineage", "semantic_model_draft", "ontology_draft",
                 "silver_notebook_draft", "gold_views_draft", "drift_monitor_draft", "data_dictionary",
                 "create_backend", "create_semantic_model", "create_report", "create_ontology", "create_views",
                 "create_data_agent", "create_pipeline"):
        assert name in expected, name
    assert any("sample" in q["question"].lower() or "exempeldata" in q["question"] for q in QS if q["expected"] == "start")


def test_the_ranking_is_deterministic():
    assert ev.evaluate(QS, TOOLS) == RESULT


def test_bm25_ranks_a_document_with_the_rare_word_first():
    bm = ev.BM25({"a": "orders and lines", "b": "orders and customers", "c": "orders and lineage"})
    assert [n for n, _ in bm.rank("lineage of orders")][0] == "c"
    assert bm.score("nothing shared", "a") == 0.0


def test_top3_and_top1_stay_at_or_above_the_floor():
    got = {lang: {k: _hits(lang, int(k[-1])) for k in floors} for lang, floors in FLOOR.items()}
    misses = [(r["id"], r["expected"], r["rank"]) for r in RESULT["rows"] if r["best"] > 3]
    for lang, floors in FLOOR.items():
        for k, floor in floors.items():
            assert got[lang][k] >= floor, f"{lang} {k}: {got[lang][k]} < {floor}; misses {misses}"
