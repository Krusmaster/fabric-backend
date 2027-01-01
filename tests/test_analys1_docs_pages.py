"""ANALYS1 (1 January 2027): the docs pages "Forecast the coming weeks" and "Group your customers".

The pages' numbers are one run of the notebooks' own code on the synthetic SAP demo, kept in analysis_examples_data.py
(the server has neither pandas nor scikit-learn). Here: the pages are where the menu says, every mark is filled, each
number on a page is the kept run's, the four figures are drawn from it in the site's colours without purple, and the
words keep to what the code does. tests/test_aa1_advanced_stages.py runs the code again where the packages are installed
and compares it with the kept data.
"""
from __future__ import annotations

import re

from fabric_backend import advanced_stages as A, analysis_examples as X, pages

FORECAST, GROUPS = "/docs/tutorials/forecast-the-coming-weeks", "/docs/tutorials/group-your-customers"


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_the_two_pages_are_in_the_tutorials_with_short_addresses():
    by_path = {p["path"]: p for p in pages.docs_pages()}
    assert by_path[FORECAST]["title"] == "Forecast the coming weeks" and by_path[GROUPS]["title"] == "Group your customers"
    paths = [p["path"] for p in pages.docs_pages()]
    assert paths.index("/docs/tutorials/dry-run-then-create") < paths.index(FORECAST) < paths.index(GROUPS)
    index = pages.docs_page_html("/docs/tutorials")
    assert FORECAST in index and GROUPS in index


def test_every_mark_is_filled_and_each_has_a_value():
    md = pages.docs_md()
    assert "CONCEPT_ANALYS_" not in md
    words = X._words()
    assert all(isinstance(v, str) and v.strip() for v in words.values()), [k for k, v in words.items() if not str(v).strip()]
    template = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    used = set(re.findall(r"\{\{(CONCEPT_ANALYS_\w+)\}\}", template))
    assert used == set(words), (used ^ set(words))


def test_the_forecast_page_says_the_runs_numbers():
    f = X.data()["forecast"]
    page = _text(pages.docs_page_html(FORECAST))
    assert f"off by {X._r1(f['mae_baseline'])} orders a week" in page and f"off by {X._r1(f['mae_model'])} orders a week" in page
    assert f"`mae_regression_vs_baseline`: {f['ratio']:.2f}" in pages.docs_page_md(FORECAST)
    assert f["ratio"] < 1 < f["short"]["ratio"]                       # the page shows one case where the model wins and one where it loses
    assert f"With so little history the model lost" in page
    for h in f["held_out"]:                                            # the eight held-out weeks, as a table
        assert f"| {h['actual']} | {h['baseline']} | {h['model']:.1f} |" in pages.docs_page_md(FORECAST)
    assert len(f["held_out"]) == len(f["next"]) == A.HORIZON
    # the join that repeats the orders: the same code, the two totals and the sentence the notebook stops with
    d = f["doubled"]
    assert f"forecasts {X._n(d['next_total'])} orders for the next {A.HORIZON} weeks instead of {X._n(f['next_total'])}" in page.replace("  ", " ")
    assert d["next_total"] > 2 * f["next_total"] and d["stop"] in _text(pages.docs_page_html(FORECAST)).replace("&#x27;", "'")
    assert d["ratio"] < 1                                              # and the comparison with last year does not catch it
    for line in f["left_out"]:
        assert line in page


def test_the_groups_page_says_the_runs_numbers():
    g = X.data()["groups"]
    md = pages.docs_page_md(GROUPS)
    assert sum(x["customers"] for x in g["groups"]) == g["customers"] == len(g["points"])
    for x in g["groups"]:
        assert f"| {x['name']} | {x['customers']} | {x['recency_days']} |" in md
    assert f"**{g['doubled']['moved']} of the {g['customers']} customers" in md
    assert g["doubled"]["moved"] == sum(p[3] != p[4] for p in g["points"]) > 0
    assert f"gives {g['k']} groups" in md and str(g["k"]) in g["silhouettes"]
    best = max(g["silhouettes"].values())                              # the rule the page states picks the k the page shows
    assert g["k"] == min(int(k) for k, s in g["silhouettes"].items() if s >= best - A.K_TIE)


def test_the_figures_are_drawn_from_the_run_in_the_sites_colours_without_purple():
    f, g = X.data()["forecast"], X.data()["groups"]
    page = pages.docs_page_html(FORECAST)
    assert page.count('class="cx-svg af-svg"') == 2 and 'id="forecast-backtest"' in page and 'id="forecast-doubled-join"' in page
    assert f">{X._n(f['next_total'])}<" in page and f">{X._n(f['doubled']['next_total'])}<" in page
    page = pages.docs_page_html(GROUPS)
    assert page.count('class="cx-svg af-svg"') == 4
    wide = X._scatter_svg(False, False)
    assert wide.count("<circle") == g["customers"] + len(g["groups"])                      # one point per customer, and the legend's
    moved = X._scatter_svg(False, True)
    assert moved.count('class="af-p af-moved"') == g["doubled"]["moved"] + 1
    for svg in (X._forecast_svg(False), X._forecast_svg(True), X._forecast_doubled(False), wide, moved):
        assert 'role="img"' in svg and "aria-label=" in svg and "lav" not in svg and not re.search(r"#[0-9A-Fa-f]{6}", svg)
    css = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    rules = [line for line in css.splitlines() if line.startswith(".af-")]
    assert len(rules) >= 10 and not any("lav" in r or "thinker" in r for r in rules)


def test_the_words_keep_to_what_the_code_does():
    for path in (FORECAST, GROUPS):
        text = pages.docs_page_md(path).lower()
        for word in ("accurate", "accuracy", "proven", "guarantee", "certified", "seamless", "faster", "validated", " verified"):
            assert word not in text, (path, word)
        assert "not affiliated with sap" in text and "read 1 january 2027" in text
        assert "not tried" not in text and "untested" not in text and "not yet tried" not in text
    assert A.TOO_FEW.format(n=60, min=A.MIN_ORDERS) in pages.docs_page_md(FORECAST)
