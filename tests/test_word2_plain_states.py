"""Round WORD2: the read-back's states in plain words, behind the operator setting KRUSGRAPH_PLAIN_STATES.

Off (KRUSGRAPH_PLAIN_STATES=0; the default until round APPDL1, 28 December 2026): verify_build's summary, lines and card are byte for byte as before the round
(tests/fixtures/word2_verify_off.json was recorded from the code before the change, commit 41d93602, with the fixture
below). On (the default): the shown text says "matches the dry run" and "agrees with the rows"; `state`, `counts.verified` and every
other field are as with the setting off. No golden file changes: the studio state's golden holds with the setting off,
and with it on the state differs from that golden in the one line verify_build says and in the state's id (a hash
of the content).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import cross_links, guided_build, mcp_apps, mcp_apps_build, mcp_apps_review, mcp_apps_start, mcp_apps_words
from fabric_backend import plain_states, sap_pack, server, switches
from fabric_backend import verify_build as vb

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
OFF = json.loads((TESTS / "fixtures" / "word2_verify_off.json").read_text(encoding="utf-8"))
SWITCH = "KRUSGRAPH_PLAIN_STATES"
BARRED = re.compile(r"\b(verified|validated|proven|certified|official|seamless)\b", re.I)

SWAPPED = {"differences": [
    {"what": "relationship", "said": "Relationship orders.customer_id -> customers.customer_id is active in the dry run and inactive in Fabric."}],
    "checked": {"tables": 5, "relationships": 4}}
FIGS = [{"kpi": "Revenue", "measure": "Revenue", "state": "verified", "source_rows": 1250, "said": "Revenue = 1250: the model and the source rows agree."},
        {"kpi": "Orders", "measure": "Orders", "state": "verified", "source_rows": 40, "said": "Orders = 40: the model and the source rows agree."},
        {"kpi": "Margin", "measure": "Margin", "state": "not checked", "said": "Margin: the DAX query could not be run."}]
TARGET = {"oneLake": {"workspaceId": "w", "itemId": "i", "path": "Tables/gold"}}


def _lines() -> list[dict]:
    return [vb.line("semantic_model", "shop_model", {"differences": [], "checked": {"tables": 5, "relationships": 4}}, figs=[dict(f) for f in FIGS]),
            vb.line("ontology", "shop_ontology", {"differences": [], "checked": {"entity_types": 5}}),
            vb.shortcut_line({"name": "shop_gold", "path": "Tables", "target": TARGET}, {"name": "shop_gold", "path": "Tables", "target": TARGET}),
            vb.line("api", "shop_api", SWAPPED),
            vb.line("report", "shop_report", not_checked="not read in time")]


def _shown() -> dict:
    """What a person reads of one verify_build answer, and the counts beside it."""
    out = vb.result(_lines(), None)
    card = mcp_apps_words.card("verify_build", out)
    return {"summary": out["summary"], "result_lines": out["result_lines"], "counts": out["counts"], "head": card["verify"]["head"],
            "rows": [r["line"] for r in card["verify"]["items"]], "result": card["result"], "clines": card.get("lines")}


def _all_ok() -> dict:
    return vb.result([vb.line("semantic_model", "shop_model", {"differences": [], "checked": {"tables": 5}}),
                      vb.line("ontology", "shop_ontology", {"differences": [], "checked": {"entity_types": 5}})], None)


@pytest.fixture
def plain(monkeypatch):
    monkeypatch.delenv(SWITCH)                  # the default is on


@pytest.fixture(autouse=True)
def _off_unless_asked(monkeypatch):
    monkeypatch.setenv(SWITCH, "0")


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


# ------------------------------------------------------------------ 1. off: as before, byte for byte ------------------

def test_the_setting_is_on_by_default_and_read_at_every_call(monkeypatch):
    assert switches.PLAIN_STATES == SWITCH and not switches.plain_states() and not plain_states.on()
    assert vb.word("verified") == "verified" and vb.word("verified", "figure", 3) == "verified"
    for value, want in (("1", True), ("true", True), ("on", True), ("", True), ("plain", True), ("0", False), (" OFF ", False), ("false", False), ("no", False)):
        monkeypatch.setenv(SWITCH, value)
        assert plain_states.on() is want
    monkeypatch.delenv(SWITCH)
    assert switches.plain_states() and plain_states.on() and vb.word("verified") == "matches the dry run"     # not set
    assert plain_states.on({SWITCH: "yes"}) and plain_states.on({}) and not plain_states.on({SWITCH: "0"})
    assert switches.mode({SWITCH: "1"}) == "default"                  # /healthz's mode names the two listing settings only


def test_off_the_answer_and_the_card_are_as_before_the_round():
    assert _shown() == OFF
    assert json.dumps(_shown(), indent=1, ensure_ascii=False) + "\n" == (TESTS / "fixtures" / "word2_verify_off.json").read_text(encoding="utf-8")


def test_off_every_other_sentence_is_as_before():
    assert mcp_apps_words.VERIFY_HEAD["verified"] == "All verified" and plain_states.head(mcp_apps_words.VERIFY_HEAD) is mcp_apps_words.VERIFY_HEAD
    assert mcp_apps_words.card("verify_build", _all_ok())["verify"]["head"] == "All verified"
    assert server._verify_checks(_all_ok())["words"] == {"passed": "verified", "failed": "differs", "not_checked": "not checked"}
    assert server._card_lines("verify_build", {}, _all_ok())[0] == "checked shop_model (semantic model): verified"
    assert plain_states.text("a", "b") == "a" and plain_states.proposal("verified") == "verified"
    assert plain_states.row("Matches the plan") == "Matches the plan"
    for m in (mcp_apps, mcp_apps_build, mcp_apps_review, mcp_apps_start):
        html = m.card_html()
        assert html.count('"verified": "Verified"') == 2 and plain_states.card(html) is html


def test_off_the_studio_state_golden_holds():
    import test_vl4a_studio_state_v2 as vl
    base = vl._base(vl.seed.schema("shop"), vl.demo._demo_db(), vl.SHOP)
    vl._golden("shop", vl._v2(base, app_cards=vl.CARDS, built=vl.BUILT, verify=vl._verify()))


# ------------------------------------------------------------------ 2. on: the shown words, and nothing a program reads

def test_on_the_shown_text_says_what_was_compared_and_the_fields_stay(plain):
    on = _shown()
    assert on["summary"] == ("5 items: 2 match the dry run, 1 differs, 2 not checked. "
                             "Figures: 2 agree with the rows, 0 differ, 1 not checked.")
    assert on["result_lines"][1] == "shop_ontology (ontology): matches the dry run. Definition as the dry run (5 entity types compared)."
    assert on["result_lines"][2].startswith("shop_gold (schema shortcut): matches the dry run. Present, pointing at ")
    assert "Figures: 2 agree with the rows, 1 not checked (from the rows: " in on["result_lines"][0]
    assert on["rows"].count("Matches the dry run") == 2 and "Matches the plan" not in on["rows"]
    assert on["counts"] == OFF["counts"] == {"verified": 2, "differs": 1, "not_checked": 2, "items": 5}
    assert not [s for s in _strings({k: v for k, v in on.items() if k != "counts"}) if "verified" in s.lower()]
    # the lines that say differs or not checked are the same lines as with the setting off
    assert [a for a, b in zip(on["result_lines"], OFF["result_lines"]) if a == b] == [OFF["result_lines"][3], OFF["result_lines"][4]]


def test_on_states_and_keys_are_those_of_the_setting_off(monkeypatch):
    off = vb.result(_lines(), None)
    monkeypatch.setenv(SWITCH, "1")
    on = vb.result(_lines(), None)
    assert [ln["state"] for ln in on["lines"]] == [ln["state"] for ln in off["lines"]] == ["not checked", "verified", "verified", "differs", "not checked"]
    assert [f["state"] for f in on["lines"][0]["figures"]] == ["verified", "verified", "not checked"]
    assert on["counts"] == off["counts"] and set(on) == set(off)
    changed = {k for k in on if on[k] != off[k]}
    assert changed == {"summary", "lines", "result_lines"}
    for a, b in zip(on["lines"], off["lines"]):
        assert {k for k in a if a[k] != b[k]} <= {"said"} and set(a) == set(b)
    v_on, v_off = (mcp_apps_words.verify_view(x["lines"], []) for x in (on, off))
    assert v_on["state"] == v_off["state"] and v_on["counts"] == v_off["counts"]
    assert [r["state"] for r in v_on["items"]] == [r["state"] for r in v_off["items"]]


def test_on_one_item_and_one_figure_are_said_in_the_singular(plain):
    fig = [{"kpi": "Revenue", "measure": "Revenue", "state": "verified", "source_rows": 5, "said": "Revenue = 5: the model and the source rows agree."}]
    out = vb.result([vb.line("semantic_model", "shop_model", {"differences": [], "checked": {"tables": 5}}, figs=fig)], None)
    assert out["summary"] == "1 item: 1 matches the dry run, 0 differ, 0 not checked. Figures: 1 agrees with the rows, 0 differ, 0 not checked."
    assert "Figures: 1 agrees with the rows (from the rows: Revenue = 5)." in out["result_lines"][0]
    assert vb.word("verified") == "matches the dry run" and vb.word("verified", "item", 0) == "match the dry run"
    assert vb.word("differs") == "differs" and vb.word("not checked", "figure", 2) == "not checked"


def test_on_an_item_built_by_an_earlier_version_keeps_its_words(plain):
    old = {"differences": [{"what": "code", "said": "A code line differs.", "earlier_version": True, "version_only": True}], "checked": {"cells": 3}}
    out = vb.result([vb.line("notebook", "shop_silver", old), vb.line("ontology", "shop_ontology", {"differences": [], "checked": {"entity_types": 5}})], None)
    assert out["summary"] == "2 items: 1 matches the dry run, 0 differ, 1 built by an earlier version, 0 not checked."
    assert out["result_lines"][0].startswith("shop_silver (notebook): differs, only because an earlier version of Krusgraph built it")


def test_on_the_card_head_labels_and_check_words(plain):
    card = mcp_apps_words.card("verify_build", _all_ok())
    assert card["verify"]["state"] == "verified" and card["verify"]["head"] == "All match the dry run"
    assert [r["line"] for r in card["verify"]["items"]] == ["Matches the dry run", "Matches the dry run"]
    assert mcp_apps_words.VERIFY_HEAD["verified"] == "All verified"                  # the table itself is not rewritten
    checks = server._verify_checks(_all_ok())
    assert checks["words"] == {"passed": "match", "failed": "differs", "not_checked": "not checked"}
    assert {r["state"] for r in checks["rows"]} == {"passed"} and checks["counts"]["passed"] == 2
    assert server._card_lines("verify_build", {}, _all_ok())[0] == "checked shop_model (semantic model): matches the dry run"
    for m in (mcp_apps, mcp_apps_build, mcp_apps_review, mcp_apps_start):
        html = m.card_html()
        assert html.count('"verified": "Matches"') == 2 and '"Verified"' not in html
        assert 'data-state="verified"' in html                                       # the style rules read the state, as before


def test_on_the_card_differs_only_in_its_two_labels(monkeypatch):
    off = mcp_apps.card_html()
    monkeypatch.setenv(SWITCH, "1")
    assert mcp_apps.card_html() == off.replace('"verified": "Verified"', '"verified": "Matches"')


def test_on_the_three_other_sentences(plain):
    assert plain_states.text("the numbers are verified after a run that succeeded", plain_states.NUMBERS_AFTER_RUN) == "the numbers are counted again after a run that succeeded"
    assert plain_states.text("X3 verified on the rows", plain_states.X3) == "X3 counted on the rows"
    assert cross_links.RULE_NAMES[cross_links.X3] == "verified"                      # the rule's name is a field value: it stays
    report = {"where": "a test system", "when": "2026-12-25", "summary": "", "note": "n", "relationships": [
        {"proposal": "verified", "module": "SD", "source": "VBAP", "source_cols": ["VBELN"], "target": "VBAK", "kind": "key",
         "evidence": {"rows_with_value": 9, "orphans": 0, "several": 0}, "why": "held for all 9 rows with a value"}]}
    md = sap_pack.verification_markdown(report)
    assert "| held on the rows | VBAP.VBELN → VBAK | key | 9 | 0 | 0 |" in md and report["relationships"][0]["proposal"] == "verified"


def test_off_the_sap_pack_table_is_as_before():
    report = {"where": "a test system", "when": "2026-12-25", "summary": "", "note": "n", "relationships": [
        {"proposal": "verified", "module": "SD", "source": "VBAP", "source_cols": ["VBELN"], "target": "VBAK", "kind": "key",
         "evidence": {"rows_with_value": 9, "orphans": 0, "several": 0}, "why": "held for all 9 rows with a value"}]}
    assert "| verified | VBAP.VBELN → VBAK | key | 9 | 0 | 0 |" in sap_pack.verification_markdown(report)


def test_on_the_studio_state_differs_from_its_golden_in_the_one_line_verify_build_says(monkeypatch):
    import test_vl4a_studio_state_v2 as vl
    base = vl._base(vl.seed.schema("shop"), vl.demo._demo_db(), vl.SHOP)
    golden = (vl.GOLDEN / "vl4a_studio_state_shop.json").read_text(encoding="utf-8")
    monkeypatch.setenv(SWITCH, "1")
    ln = vb.line("semantic_model", "shop_model", {"differences": [], "checked": {}})
    assert ln["said"] == "shop_model (semantic model): matches the dry run. " and ln["state"] == "verified"
    verify = vl._verify()
    verify["lines"][0]["said"] = ln["said"].strip()
    text = vl.ss.dumps(vl._v2(base, app_cards=vl.CARDS, built=vl.BUILT, verify=verify))
    old, new = '"said": "shop_model (semantic model): verified."', '"said": "shop_model (semantic model): matches the dry run."'
    ident = re.compile(r'"state-[0-9a-f]{16}"')                    # the state's id is a hash of its content, so it follows the line
    assert golden.count(old) == 1 and len(ident.findall(golden)) == 1 and ident.findall(text) != ident.findall(golden)
    assert ident.sub('"state-x"', text) == ident.sub('"state-x"', golden.replace(old, new))
    assert '"status": "verified"' in text and '"verified": 1' in text and '"state": "verified"' in text


# ------------------------------------------------------------------ 3. the guided build's tiles -----------------------

@pytest.mark.parametrize("n_ok", [1, 2])
def test_the_tiles_sentence_is_cut_in_either_wording(monkeypatch, n_ok):
    lines = [vb.line("semantic_model", f"m{i}", {"differences": [], "checked": {"tables": 5}}, figs=[dict(FIGS[0])] if i == 0 else None) for i in range(n_ok)]
    lines.append(vb.line("report", "shop_report", not_checked="not read in time"))
    off = vb.result(lines, None)
    monkeypatch.setenv(SWITCH, "1")
    on = vb.result(lines, None)
    assert on["counts"] == off["counts"] and on["summary"] != off["summary"]
    tiles = lambda x: tuple(x["counts"][k] for k in ("items", "verified", "differs", "not_checked"))     # noqa: E731
    assert tiles(on) == tiles(off)
    for x, figures in ((off, "Figures: 1 verified, 0 differ, 0 not checked."), (on, "Figures: 1 agrees with the rows, 0 differ, 0 not checked.")):
        m = guided_build.TILES_SENTENCE.match(x["summary"])
        assert m and tuple(int(g) for g in m.groups()) == tiles(x)
        assert guided_build.summary_not_on_tiles(x["summary"], x["counts"]) == figures


@pytest.mark.parametrize("summary,counts,want", [
    ("6 items: 4 match the dry run, 1 differs, 1 not checked. Figures: 0 agree with the rows, 0 differ, 4 not checked.",
     {"items": 6, "verified": 4, "differs": 1, "not_checked": 1}, "Figures: 0 agree with the rows, 0 differ, 4 not checked."),
    ("1 item: 1 matches the dry run, 0 differ, 0 not checked.", {"items": 1, "verified": 1, "differs": 0, "not_checked": 0}, ""),
    ("1 item: 1 verified, 0 differ, 0 not checked.", {"items": 1, "verified": 1, "differs": 0, "not_checked": 0}, ""),
    # a count the tiles do not show stays, and so does a sentence that does not say the tiles' counts
    ("3 items: 1 matches the dry run, 0 differ, 2 built by an earlier version, 0 not checked.", {"items": 3, "verified": 1, "differs": 2, "not_checked": 0},
     "3 items: 1 matches the dry run, 0 differ, 2 built by an earlier version, 0 not checked."),
    ("6 items: 4 match the dry run, 1 differs, 1 not checked.", {"items": 6, "verified": 5, "differs": 0, "not_checked": 1},
     "6 items: 4 match the dry run, 1 differs, 1 not checked."),
])
def test_the_summary_leaves_out_only_what_the_tiles_say_in_the_plain_wording(summary, counts, want):
    assert guided_build.summary_not_on_tiles(summary, counts) == want


# ------------------------------------------------------------------ 4. the words and the docs -------------------------

def test_none_of_the_barred_words_is_in_the_new_sentences():
    new = [*plain_states.ITEM, *plain_states.FIGURE, plain_states.CHECKS_WORD, plain_states.HEAD, plain_states.LABEL, plain_states.ROW,
           plain_states.ROW_DIFFERS, plain_states.NUMBERS_AFTER_RUN, plain_states.X3, plain_states.HELD]
    assert not [s for s in new if BARRED.search(s)]


def test_the_setting_and_the_two_names_are_documented():
    ops = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    assert "`KRUSGRAPH_PLAIN_STATES=0`" in ops and "| `KRUSGRAPH_PLAIN_STATES` | `1` |" in ops and "byte for byte" in ops and "`state` is still `verified`" in ops
    docs = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for text in (docs, readme):
        flat = " ".join(text.split())
        assert "`validate_plan` counts: whether each key is unique and filled" in flat and "It does not say that the data is right." in flat
        assert ("The state `verified` means no difference was found in what it read; it does not say that the data or the plan is right.") in flat
    assert "`KRUSGRAPH_PLAIN_STATES=0`" in docs and "`KRUSGRAPH_PLAIN_STATES=1`" not in docs
    assert "KRUSGRAPH_PLAIN_STATES" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    for page in sorted((ROOT / "fabric_backend" / "page_templates").glob("sources*.html")):
        assert "What is verified, and what is not" not in page.read_text(encoding="utf-8")
