"""VF1 (29 November 2026): three fixes from the founder's live run of verify_build over a whole product (the hosted
service, the demo workspace, the synthetic shop schema): 8 items, 3 verified, 4 differ, 1 not checked in 47.4 s.

1. The card said "Krusgraph for this item alone reads it": mcp_apps_words.plain swapped a tool name with no plain words
   of its own for the bare word "Krusgraph", which breaks a sentence about the tool. Now such sentences are rewritten
   whole, and every tool has its own words.
2. Two notebooks "differed" only because an earlier version of Krusgraph built them. Their state stays "differs" (the
   code in Fabric is not the dry run's), but the item is marked earlier_version, the summary counts them apart and the
   card draws them neutral with "Built by an earlier version — update in place", the differences still under Show
   details. Only when every differing line is one a version change writes; a real difference stays a difference.
3. The pipeline's check notebook was "not checked (time)". The reads were one after the other, and the pipeline's
   definition and its check notebook were read three times. Now the definitions are read side by side, each once per
   call, and the report (its figures are SQL and DAX against the rows) is compared last. The budget is unchanged.

Synthetic data only: the shop of fabric_backend/seed.py through test_n229_verify_build's fake Fabric.
"""
from __future__ import annotations

import re
import time

import pytest

from fabric_backend import budget, mcp_apps_verify, mcp_apps_words as words, server, verify_build as vb
from test_ap3b_notebook_format import as_fabric_gives_it, dry_runs
from test_n229_verify_build import ALL, fabric, line, rows, verify  # noqa: F401  (the fake Fabric of the shop)


# ------------------------------------------------------------------ 1. the card's words ------------------------------

TIME_SAID = ("pipeline_shop_check (notebook): not checked. Definition not checked: not checked (time): the call's time "
             "budget ran out before it was read; verify_build for this item alone reads it.")


def test_the_live_runs_sentence_reads_as_a_sentence():
    assert words.plain("the call's time budget ran out before it was read; verify_build for this item alone reads it") == \
        "the call's time budget ran out before it was read. Check this item on its own to read it"
    got = words._not_checked_words({"said": TIME_SAID})
    assert got == "Not checked: the call's time budget ran out before it was read. Check this item on its own to read it"
    assert "Krusgraph for" not in got and "not checked (time)" not in got


def test_the_verify_card_row_of_an_item_not_read_in_time():
    ln = vb.line("notebook", "pipeline_shop_check", not_checked=budget.NOT_CHECKED
                 + ": the call's time budget ran out before it was read; verify_build for this item alone reads it")
    row = words.verify_view([ln], [])["items"][0]
    assert row["line"] == "Not checked: the call's time budget ran out before it was read. Check this item on its own to read it"


def test_every_tool_has_its_own_plain_words():
    assert [t for t in words.TOOLS_NAMED if t not in words._TOOL_WORDS] == []
    for t in words.TOOLS_NAMED:                        # no tool name left, and never the bare word in its place
        out = words.plain(f"{t} for this table answers it")
        assert not words.TOOL_NAME.search(out) and not out.startswith("Krusgraph for"), (t, out)


def test_other_sentences_the_swap_broke():
    keys = ("key validation unknown: the notebook in Fabric enforces keys the plan only guessed, and no Krusgraph item "
            "recorded the key checks Create used (x); run verify_build from the Krusgraph item that built it, or give "
            "the keys (keys=)")
    out = words.plain(keys)
    assert out.endswith("check it again from the Krusgraph item that built it, or give the keys")
    assert "run Krusgraph" not in out and "keys=" not in out
    assert words.plain("describe_backend lists the types") == "The API's description lists the types"
    assert words.plain("the API has no type for x; describe_backend lists what it exposes") == \
        "the API has no type for x; the API's description lists what it exposes"
    assert words.plain("counts from validate_plan; nothing sent") == "counts from the check against the rows; nothing sent"
    assert words.plain("products.list_price is not summed over order_items") == "products.list_price is not summed over order_items"


# ------------------------------------------------------------------ 2. built by an earlier version -------------------

def _earlier(text: str, edit: str | None = None) -> str:
    """The notebook an earlier Krusgraph wrote (no RUN_ID and alert parameters, an older description, another plan id),
    as Fabric gives it back; `edit` adds a change a person made."""
    old = "\n".join(ln for ln in text.splitlines()
                    if not ln.startswith(("RUN_ID =", "ALERT_KEY_VAULT =", "ALERT_SECRET_NAME =", "ALERT_ON =")))
    old = old.replace("Generated by Krusgraph from the plan:", "Generated by Krusgraph:")
    old = re.sub(r'"plan_id": "plan-[0-9a-f]+"', '"plan_id": "plan-000000000000"', old)
    old = old.replace("# Written into every gold view as", "# Written into each gold view as")   # a comment an earlier version wrote
    if edit:
        old = old.replace('TABLE_FORMAT = "delta"', edit, 1)
    return as_fabric_gives_it(old)


def test_a_version_only_notebook_is_marked_and_still_differs():
    text = dry_runs()["silver_shop"]
    ln = vb.line("notebook", "silver_shop", vb.compare_notebook(text, _earlier(text)))
    assert ln["state"] == "differs" and ln["earlier_version"] is True
    assert ln["said"].startswith("silver_shop (notebook): differs, only because an earlier version of Krusgraph built it; "
                                 "Update the build in place mends it. Definition: 1 difference(s) from the dry run")
    assert ln["differences"][0]["version_only"] is True


def test_a_real_difference_beside_the_version_is_a_real_difference():
    text = dry_runs()["silver_shop"]
    ln = vb.line("notebook", "silver_shop", vb.compare_notebook(text, _earlier(text, 'TABLE_FORMAT = "parquet"')))
    d = ln["differences"][0]
    assert d["earlier_version"] is True and d["version_only"] is False       # an earlier version wrote it, and more changed
    assert "Some of those lines are not ones a version change writes." in d["said"]
    assert ln["state"] == "differs" and "earlier_version" not in ln
    assert not vb.only_earlier_version(ln)
    assert words.verify_view([ln], [])["items"][0]["line"] != words.EARLIER_LINE


def test_a_figure_or_a_state_finding_beside_the_version_is_not_hidden():
    text = dry_runs()["silver_shop"]
    cmp = vb.compare_notebook(text, _earlier(text))
    ln = vb.line("pipeline", "p", cmp, state_check=vb.pipeline_state([]))     # never run: a finding of its own
    assert ln["state"] == "differs" and "earlier_version" not in ln


def _live_like():
    """The live run's shape: 3 verified, 2 real differences (a model never refreshed, a pipeline never run), 2 notebooks
    built by an earlier version, 1 not read in time."""
    nb = dry_runs()
    ok = lambda kind, name: vb.line(kind, name, {"differences": [], "checked": {"x": 1}})
    return [ok("report", "shop_overview"), ok("ontology", "shop_ontology_2"), ok("api", "shop_api_2"),
            vb.line("semantic_model", "shop_model_film", {"differences": [], "checked": {"tables": 8}}, state_check=vb.model_state([])),
            vb.line("pipeline", "shop_pipeline", {"differences": [], "checked": {"steps": 3}}, state_check=vb.pipeline_state([])),
            vb.line("notebook", "silver_shop", vb.compare_notebook(nb["silver_shop"], _earlier(nb["silver_shop"]))),
            vb.line("notebook", "gold_shop", vb.compare_notebook(nb["gold_shop"], _earlier(nb["gold_shop"]))),
            vb.line("notebook", "shop_pipeline_check", not_checked=budget.NOT_CHECKED + ": the call's time budget ran out "
                    "before it was read; verify_build for this item alone reads it")]


def test_the_summary_counts_the_earlier_version_apart():
    out = vb.result(_live_like())
    assert all(x["earlier_version"] for x in out["lines"] if x["item"] in ("silver_shop", "gold_shop")), \
        [x["said"][:200] for x in out["lines"]]
    assert out["summary"] == "8 items: 3 match the dry run, 2 differ, 2 built by an earlier version, 1 not checked."
    assert out["counts"] == {"verified": 3, "differs": 4, "not_checked": 1, "earlier_version": 2, "items": 8}
    assert out["label"].startswith("A check by rules, not a review by AI")


def test_the_card_draws_them_neutral_with_their_own_line_and_keeps_the_details():
    ans = vb.result(_live_like())
    card = words.card("verify_build", ans)
    v = card["verify"]
    assert v["head"] == "Some differ" and v["counts"]["earlier_version"] == 2 and "earlier_only" not in v
    rows_ = {r["name"]: r for r in v["items"]}
    for n in ("silver_shop", "gold_shop"):
        r = rows_[n]
        assert (r["state"], r["line"], r.get("earlier")) == ("differs", "Built by an earlier version — update in place", True)
        assert r["rest"] and "earlier version" in r["rest"][0]                  # the differences, under Show details
        assert r["numbers"]
    order = [r["name"] for r in v["items"]]
    assert order.index("shop_model_film") < order.index("shop_pipeline_check") < order.index("silver_shop") < order.index("shop_overview")
    assert card["result"] == "8 items: 3 match the dry run, 2 differ, 2 built by an earlier version, 1 not checked."
    assert not any(words.TOOL_NAME.search(x) for x in card["lines"] + [card["result"]])


def test_only_earlier_versions_left_say_so_in_the_head():
    nb = dry_runs()
    ln = [vb.line("notebook", "silver_shop", vb.compare_notebook(nb["silver_shop"], _earlier(nb["silver_shop"]))),
          vb.line("api", "shop_api_2", {"differences": [], "checked": {"types": 7}})]
    v = words.card("verify_build", vb.result(ln))["verify"]
    assert (v["state"], v["head"], v.get("earlier_only")) == ("differs", "Built by an earlier version", True)


def test_the_picture_draws_the_earlier_row_neutral():
    js, css = mcp_apps_verify.JS, mcp_apps_verify.CSS
    assert 'e: "Built by an earlier version"' in js and 'x.earlier === true ? "e" : s' in js
    assert ".vf-r[data-e] { border-left-color: var(--kg-line) }" in css   # not the mustard of "differs"
    assert 's === "differs" && (arr(x.edges).length || arr(x.rest).length' in js   # Show details stays


def test_the_whole_product_through_the_tool(fabric):
    fabric.notebooks["silver_shop"] = _earlier(fabric.notebooks["silver_shop"])
    out = verify()
    ln = line(out, "silver_shop")
    assert ln["state"] == "differs" and ln["earlier_version"] is True
    assert "1 built by an earlier version" in out["summary"] and out["counts"]["earlier_version"] == 1


# ------------------------------------------------------------------ 3. the time budget -------------------------------

DELAY = 0.4


def _slow(fabric, monkeypatch):
    """Every Fabric read takes DELAY seconds, and is counted."""
    asked = []

    def slow(name, f):
        def g(*a, **k):
            asked.append(name)
            time.sleep(DELAY)
            return f(*a, **k)
        return g
    for n in ("_item_definition_parts", "_graphql_definition", "_job_instances", "_powerbi_refreshes", "_workspace_items", "source_for"):
        monkeypatch.setattr(server, n, slow(n, getattr(server, n)))
    return asked


def test_each_definition_is_read_once_per_call(fabric, monkeypatch):
    asked = _slow(fabric, monkeypatch)
    out = verify()
    assert out["counts"]["items"] == 8 and out["counts"]["not_checked"] == 0
    assert asked.count("_workspace_items") == 1                         # three times before VF1
    assert asked.count("_item_definition_parts") == 7                    # model, report, ontology, pipeline, 3 notebooks: once each
    assert len(asked) <= 14                                              # 22 before VF1


def test_the_reads_go_side_by_side_and_the_lines_keep_their_order(fabric, monkeypatch):
    _slow(fabric, monkeypatch)
    t = time.monotonic()
    out = verify()
    used = time.monotonic() - t
    assert used < 14 * DELAY * 0.75, used                                # one after the other: 22 reads, 8.8 s here
    assert [x["item"] for x in out["lines"]] == ["shop_model", "shop_model_report", "shop_ontology", "shop_api", "pipeline_shop",
                                                 "silver_shop", "gold_shop", "pipeline_shop_check"]


def test_the_check_notebook_is_read_within_a_budget_the_old_order_ran_out_of(fabric, monkeypatch):
    """22 reads one after the other took about 22 x DELAY; side by side they fit a budget of half that."""
    _slow(fabric, monkeypatch)
    with budget.call(seconds=22 * DELAY / 2):
        out = verify()
    assert line(out, "pipeline_shop_check")["state"] != "not checked", line(out, "pipeline_shop_check")["said"]
    assert out["counts"]["not_checked"] == 0
    assert budget.CALL_SECONDS == 45.0                                   # the budget itself is unchanged


def test_a_read_that_failed_is_said_on_its_own_line(fabric, monkeypatch):
    parts = server._item_definition_parts

    def refuse(ws, route, item_id, headers, fmt=None):
        if route == "ontologies":
            raise RuntimeError("getDefinition answered Failed")
        return parts(ws, route, item_id, headers, fmt)
    monkeypatch.setattr(server, "_item_definition_parts", refuse)
    out = verify()
    assert line(out, "shop_ontology")["state"] == "not checked" and "getDefinition answered Failed" in line(out, "shop_ontology")["said"]
    assert line(out, "shop_api")["state"] == "verified"


def test_reads_outside_verify_build_are_not_kept():
    calls = []
    assert server._read_once(("x",), lambda: calls.append(1) or 1) == 1
    assert server._read_once(("x",), lambda: calls.append(1) or 1) == 1
    assert calls == [1, 1]


@pytest.mark.parametrize("kind", ["semantic_model", "report", "ontology", "api", "pipeline", "app"])
def test_the_read_order_names_every_kind(kind):
    assert kind in server.VERIFY_READ_ORDER and server.VERIFY_READ_ORDER[-1] == "report"


# ------------------------------------------------------------------ the picture in Chromium ----------------------------

from test_sc2_verify_card import _browse, _result, needs_browser  # noqa: E402
from fabric_backend import mcp_apps_build  # noqa: E402


@needs_browser
@pytest.mark.parametrize("width", [375, 1280])
def test_the_card_draws_the_earlier_version_rows_neutral_in_chromium(tmp_path, width):
    ans = vb.result(_live_like())
    ans["kg_card"] = words.card("verify_build", ans)
    out = _browse(tmp_path, mcp_apps_build.card_html(), {"result": _result(ans), "width": width, "scheme": "light"})
    v = out["vf"]
    assert v["pill"] == "Some differ" and v["fits"]
    assert ["silver_shop", "differs"] in v["rows"] and ["gold_shop", "differs"] in v["rows"]
    assert v["labels"].count("Built by an earlier version") == 2               # the neutral icon, with its words
    assert out["text"].count("Built by an earlier version — update in place") == 2
    assert "Check this item on its own to read it" in out["text"] and "Krusgraph for" not in out["text"]
    assert len(v["summaries"]) == 4                                            # Show details stays on the earlier rows
