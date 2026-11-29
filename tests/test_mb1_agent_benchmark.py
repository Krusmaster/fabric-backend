"""Round MB1: the agent benchmark harness in examples/agent_benchmark/ works offline and is fair by construction.

No network: the model client is a scripted replay; the Anthropic SDK is never imported.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "agent_benchmark"


def _load():
    spec = importlib.util.spec_from_file_location("mb1_agent_benchmark", HERE / "agent_benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod                                  # dataclasses look the module up while it loads
    spec.loader.exec_module(mod)
    return mod


ab = _load()
DOC = ab.load_questions()
QS = DOC["questions"]
TOL = DOC["tolerance"]


@pytest.fixture(scope="module")
def con():
    c = ab.build_db()
    yield c
    c.close()


@pytest.fixture(scope="module")
def ctx(con):
    return ab.contexts(con)


def _cells(gold):
    if isinstance(gold, list):
        for row in gold:
            yield from row
    else:
        yield gold


# ---------------------------------------------------------------- the questions and their gold answers -------------------

def test_every_gold_answer_is_what_its_gold_sql_returns_on_the_seed(con):
    for q in QS:
        assert ab.gold_answer(con, q) == q["gold"], q["id"]
        assert ab.score(q["gold"], q, TOL), q["id"]


def test_every_trap_query_runs_and_gives_a_wrong_answer(con):
    traps = [q for q in QS if "trap_sql" in q]
    assert len(traps) >= 10
    for q in traps:
        got = ab.gold_answer(con, {**q, "gold_sql": q["trap_sql"]})
        assert got == q["trap_answer"], q["id"]
        assert not ab.score(got, q, TOL), q["id"]            # the naive join really changes the answer


def test_the_question_set_has_the_kinds_the_design_asks_for():
    assert 20 <= len(QS) <= 40
    assert len({q["id"] for q in QS}) == len(QS)
    count = {}
    for q in QS:
        for k in q["kinds"]:
            count[k] = count.get(k, 0) + 1
        assert q["answer_type"] in ("number", "text", "rows") and q["answer_format"]
    assert count["fan_out"] >= 5 and count["doubled_total"] >= 4      # a naive join doubles a total
    assert count["multi_hop"] >= 8                                     # two or three hops
    assert count["ambiguous_column"] >= 6                              # name, id, ship_to_id
    hops3 = [q for q in QS if q["gold_sql"].count("JOIN") >= 3]
    assert len(hops3) >= 3


# ---------------------------------------------------------------- the contexts --------------------------------------------

_NUM = re.compile(r"(?<![\w.\-])\d+(?:\.\d+)?(?![\w\-]|\.\d)")


@pytest.mark.parametrize("arm", ["A", "B", "C"])
def test_no_context_carries_a_gold_answer_or_gold_sql(ctx, arm):
    text = ctx[arm]
    numbers = {float(x) for x in _NUM.findall(text)}
    for q in QS:
        assert q["gold_sql"] not in text and q.get("trap_sql", "@@") not in text
        for c in _cells(q["gold"]):
            if isinstance(c, str):
                flags = 0 if len(c) <= 3 else re.I                # country codes: SE, NO, DE are not the words se, no, de
                assert not re.search(r"(?<!\w)" + re.escape(c) + r"(?!\w)", text, flags), (arm, q["id"], c)
            elif abs(float(c)) > 1:                               # 0 and 1 are in any text ("0 orphans", "1 row")
                assert float(c) not in numbers, (arm, q["id"], c)
    assert not re.search(r"\b\d+ rows\b|\b\d+ of \d+\b", text)              # no row counts at all


def test_the_arms_nest_and_are_deterministic(con, ctx):
    assert ctx["B"].startswith(ctx["A"]) and ctx["C"].startswith(ctx["B"])
    assert ab.contexts(con) == ctx
    assert len(ctx["A"]) < len(ctx["B"]) < len(ctx["C"])


def test_arm_a_is_only_the_schema(ctx):
    a = ctx["A"]
    assert "shop.orders(order_id INT, customer_id INT, order_date DATE, ship_to_id INT)" in a
    assert "amount_demo.orders(order_id INT, order_date DATE, order_amount DOUBLE)" in a
    for word in ("Krusgraph", "rule", "R1", "R5", "ship_to_id = ", "repeated", "list_price *"):
        assert word not in a


def test_arm_b_carries_the_checked_plan(ctx):
    b = ctx["B"][len(ctx["A"]):]
    assert "shop.orders.ship_to_id = shop.addresses.address_id" in b and "rule R5" in b
    assert "shop.order_items: one row per order_id + line_no (key, rule K5" in b
    assert "shop.audit_log: no key" in b
    assert "amount_demo.orders.order_amount is at the level of orders" in b
    assert "shop.products.list_price is at the level of products" in b
    assert "SUM(shop.order_items.quantity * shop.products.list_price)" in b
    assert "`name` is a column of shop.customers, shop.categories, shop.products" in b
    assert "shop.categories to shop.addresses:" in b              # a join path of four hops


def test_arm_c_adds_the_semantic_model_draft(ctx):
    c = ctx["C"][len(ctx["B"]):]
    assert "relationships.tmdl" in c and "isActive: false" in c and "measure 'Order amount'" in c
    assert "lineageTag" not in c


# ---------------------------------------------------------------- the scorer ----------------------------------------------

def _q(answer_type, gold, ordered=False):
    return {"answer_type": answer_type, "gold": gold, "ordered": ordered}


def test_numbers_match_within_the_tolerance_and_not_beyond():
    q = _q("number", 15892.5)
    assert ab.score(15892.5, q, TOL) and ab.score(15892.50001, q, TOL) and ab.score("15,892.50", q, TOL)
    assert ab.score(15893.9, q, TOL)                               # 1.4 off is within rel 1e-4 of 15 892.5
    assert not ab.score(15895.5, q, TOL) and not ab.score(26264.8, q, TOL) and not ab.score(True, q, TOL)
    small = _q("number", 2.233333)
    assert ab.score(2.23, small, TOL) and ab.score(2.2333, small, TOL) and not ab.score(2.25, small, TOL)
    assert ab.score([[854.945]], _q("number", 854.945), TOL)       # one cell given as a table
    assert not ab.score("about 855", _q("number", 854.945), TOL)


def test_text_and_rows():
    assert ab.score("elbe sport ", _q("text", "Elbe Sport"), TOL) and not ab.score("Elbe", _q("text", "Elbe Sport"), TOL)
    rows = [["Bikes", 46887.0], ["Tea", 866.7], ["Accessories", 3543.0]]
    q = _q("rows", rows)
    assert ab.score([["tea", 866.70], ["Accessories", "3543"], ["Bikes", 46887]], q, TOL)
    assert not ab.score([["Bikes", 46887.0], ["Tea", 866.7]], q, TOL)
    assert not ab.score([["Bikes", 46887.0], ["Tea", 866.7], ["Tea", 866.7]], q, TOL)
    one = _q("rows", [[1000.0, 2]], ordered=True)
    assert ab.score([1000, 2], one, TOL) and ab.score([[1000, 2]], one, TOL) and not ab.score([[2, 1000]], one, TOL)
    assert not ab.score([[2000, 2]], one, TOL)


def test_the_answer_line_is_parsed_from_the_end():
    assert ab.parse_answer("I think 3.\nANSWER: 4") == (True, 4)
    assert ab.parse_answer("ANSWER: 1\nchecked again\nANSWER: [[\"Tea\", 2]]") == (True, [["Tea", 2]])
    assert ab.parse_answer("ANSWER: ```json\n\"Bikes\"\n```") == (True, "Bikes")
    assert ab.parse_answer("The answer is 4.") == (False, None)
    assert ab.parse_answer("ANSWER: four") == (False, None)


# ---------------------------------------------------------------- the loop and the run ------------------------------------

def test_the_database_is_read_only_and_errors_reach_the_agent(con):
    assert "error" in ab.run_sql(con, "DELETE FROM shop.orders")
    assert "error" in ab.run_sql(con, "SELECT nope FROM shop.orders")
    res = ab.run_sql(con, "SELECT * FROM shop.order_items")
    assert res["truncated"] and len(res["rows"]) == ab.MAX_ROWS


def test_a_scripted_agent_is_scored_and_counted(con):
    q = next(x for x in QS if x["id"] == "q10")
    script = {"q10": [{"sql": "SELECT city FROM shop.adresses"}, {"sql": q["trap_sql"]},
                      {"answer": "ANSWER: " + json.dumps(q["trap_answer"])}]}
    rec = ab.run_question(ab.ReplayClient(script), ab.system_prompt("ctx"), q, con)
    assert rec["tool_calls"] == 2 and rec["sql_errors"] == 1 and rec["turns"] == 3 and rec["error"] is None
    assert rec["input_tokens"] > 0 and rec["output_tokens"] > 0 and rec["stop_reason"] == "end_turn"
    ok, val = ab.parse_answer(rec["answer_text"])
    assert ok and not ab.score(val, q, TOL)                         # the doubled answer is scored wrong


def test_an_agent_that_never_answers_stops_at_the_turn_limit(con):
    q = QS[0]
    rec = ab.run_question(ab.ReplayClient({q["id"]: [{"sql": "SELECT 1"}] * 20}), "s", q, con, max_turns=3)
    assert rec["turns"] == 3 and rec["error"] == "no answer within 3 turns" and rec["answer_text"] == ""


def test_a_full_replay_run_offline(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    res = ab.run(["replay-gold"], ["A", "B", "C"], 2, only=["q01", "q09", "q16"])
    assert len(res["records"]) == 2 * 3 * 3 and all(r["correct"] for r in res["records"])
    s = res["summary"]["replay-gold"]
    assert s["A"]["accuracy"] == 1.0 and s["A"]["accuracy_sd"] == 0.0 and s["A"]["accuracy_per_repeat"] == [1.0, 1.0]
    assert s["A"]["mean_input_tokens"] < s["B"]["mean_input_tokens"] < s["C"]["mean_input_tokens"]
    assert [r["id"] for r in res["records"][:3]] == ["q01", "q09", "q16"] and res["records"][3]["arm"] == "B"
    md = ab.markdown(res)
    assert "| replay-gold | B (schema + Krusgraph's checked plan) | 1.00 ± 0.00 |" in md
    assert "anthropic" not in sys.modules


def test_a_real_model_needs_the_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        ab.make_client("claude-opus-5-5", QS, "medium")
    assert "anthropic" not in sys.modules


def test_the_cli_estimates_and_replays(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ab.main(["--estimate"]) == 0
    est = json.loads(capsys.readouterr().out)
    assert set(est["cost"]) == set(ab.DEFAULT_MODELS) and est["questions"] == len(QS)
    for m in est["cost"].values():
        assert 0 < m["usd_with_cache"] <= m["usd_without_cache"]
    assert ab.main(["--model", "replay-gold", "--repeats", "1", "--questions", "q06,q17", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert res["config"]["questions"] == ["q06", "q17"] and (tmp_path / "report.md").read_text().startswith("# MB1")
