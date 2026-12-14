"""The regression corpus with published scores (round F2, SCOPE-REVIEW section 6, mechanism 5).

Every corpus of tests/f2_corpus.py is planned three ways (names; names and R5, as main did before round F2; with the
row profile) and scored against its ground truth. The scores, the plan with the profile and what the rows say about
that plan are asserted exactly against tests/corpus/<name>.json, and SCORES here pins the numbers a second time, typed
by hand, so a regenerated expected file cannot move a score unnoticed.

A number here is never changed to make a test pass. A rule change that moves one is a decision: say it in the commit,
regenerate with `python tests/f2_corpus.py --write-expected` and `--write-docs`, and read the diff of every file.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import f2_corpus as corpus

ROOT = Path(__file__).resolve().parent.parent

# (keys right, wrong, missed, extra; links found, wrong) of (true keys, true links), per corpus:
# names only | names and R5, main at 8066dd0 | with the row profile of round F2
SCORES = {
    "adventureworks": {"true": (71, 90), "names": (47, 4, 20, 0, 62, 17), "before": (47, 4, 20, 0, 62, 17), "after": (62, 6, 3, 0, 87, 6)},
    "shop":           {"true": (6, 7),   "names": (6, 0, 0, 0, 6, 0),     "before": (6, 0, 0, 0, 7, 0),     "after": (6, 0, 0, 0, 7, 0)},
    "sap_sd":         {"true": (12, 18), "names": (10, 0, 2, 0, 17, 2),   "before": (10, 0, 2, 0, 17, 2),   "after": (12, 0, 0, 0, 17, 2)},
    "sap_mm":         {"true": (8, 7),   "names": (7, 0, 1, 0, 7, 1),     "before": (7, 0, 1, 0, 7, 1),     "after": (8, 0, 0, 0, 7, 1)},
    "sap_renamed":    {"true": (12, 18), "names": (0, 0, 12, 0, 0, 0),    "before": (0, 0, 12, 0, 0, 0),    "after": (11, 0, 1, 0, 13, 2)},
    "nordic_erp":     {"true": (8, 9),   "names": (0, 0, 8, 0, 0, 0),     "before": (0, 0, 8, 0, 0, 0),     "after": (8, 0, 0, 0, 5, 0)},
    # PK2: the dynamics365 pack reads the Business Central names (it was (3, 4, 3, 0, 0, 0) by names and (8, 2, 0, 0, 10, 1)
    # after, before the pack); the two links it leaves are Sales/Purchase Line No. -> Item, which the pack applies only
    # filtered on Type, a column this corpus lacks
    "bc_like":        {"true": (10, 12), "names": (10, 0, 0, 0, 10, 0),   "before": (10, 0, 0, 0, 10, 0),   "after": (10, 0, 0, 0, 10, 0)},
    "dynamics365":    {"true": (33, 57), "names": (33, 0, 0, 0, 57, 0),   "before": (33, 0, 0, 0, 57, 0),   "after": (33, 0, 0, 0, 57, 0)},
    # PK1: rows written from the salesforce pack, so the pack's own links are the truth; 2 of 53 links hold with orphans
    # (the archived price book), as planted
    "salesforce":     {"true": (21, 53), "names": (21, 0, 0, 0, 53, 0),   "before": (21, 0, 0, 0, 53, 0),   "after": (21, 0, 0, 0, 53, 0)},
}


@pytest.fixture(scope="module")
def results():
    return {n: corpus.run(n) for n in corpus.ORDER}


def _six(s: dict) -> tuple:
    return (s["keys_right"], s["keys_wrong"], s["keys_missed"], s["keys_extra"], s["links_found"], s["links_wrong"])


def test_adventureworks_names_only_is_the_inference_benchmark():
    """The same 47 of 71 keys and 62 of 90 links as tests/test_inference_quality.py, which this corpus does not replace."""
    import test_inference_quality as q
    e = q.EXPECTED["adventureworks"]
    assert (e["key_hits"], e["key_wrong"], e["key_missed"], 0, e["rel_hits"], e["rel_wrong"]) == SCORES["adventureworks"]["names"]


def test_the_published_page_is_what_the_corpus_writes():
    exp = {n: corpus.expected(n) for n in corpus.ORDER}
    assert (ROOT / "docs" / "SCORES.md").read_text(encoding="utf-8") == corpus.scores_md(exp)
    assert json.loads((ROOT / "docs" / "scores.json").read_text(encoding="utf-8")) == corpus.scores_json(exp)


def test_the_published_page_carries_the_pinned_numbers_and_says_what_the_rows_are():
    md = (ROOT / "docs" / "SCORES.md").read_text(encoding="utf-8")
    js = json.loads((ROOT / "docs" / "scores.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in js["corpora"]] == list(corpus.ORDER)
    for c in js["corpora"]:
        for way in ("names", "before", "after"):
            assert _six(c[way]) == SCORES[c["name"]][way]
    assert "| AdventureWorks (OLTP) (`adventureworks`) | 71 | 71 | 47 / 4 / 20 / 0 | 47 / 4 / 20 / 0 | 62 / 6 / 3 / 0 |" in md
    assert "| AdventureWorks (OLTP) (`adventureworks`) | 90 | 62 / 17 | 62 / 17 | 87 / 6 |" in md
    assert "The rows are synthetic in every corpus" in md and "not a measurement on the sample's own rows" in md
    assert "sap_cds" in js["not_present"] and "`sap_cds`" in md
    low = md.lower()
    for word in ("certified", "fastest", "faster", "best-in-class", "world-class", "seamless", "blazing"):
        assert word not in low, word


def test_the_rows_are_the_same_on_every_run():
    a, b = corpus.adventureworks(), corpus.adventureworks()
    assert a[1] == b[1] and sum(len(r) for r in a[1].values()) == 14890
    assert corpus.nordic_erp()[1] == corpus.nordic_erp()[1] and corpus.bc_like()[1] == corpus.bc_like()[1]
