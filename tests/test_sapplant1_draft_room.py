"""SAPPLANT1, part 1: room in the sap_pack_draft answer. Each source is listed once and named by id; what does not fit is
named under left_out; a link is shortened to one line before anything is cut, never dropped. The limit does not move."""
import json

import pytest

from fabric_backend import sap_demo, sap_draft_fit, sap_modules, sap_pack
from fabric_backend.infer import plan

LIMIT = 60_000                                    # server.MAX_RESULT_CHARS; test_the_limit_is_the_servers pins it


def answer(full: bool):
    schema, _ = sap_demo.sqlite(full=full)
    body = sap_pack.draft(plan(schema))
    return body, json.loads(sap_draft_fit.fit(body, LIMIT))


def links(out: dict) -> set[str]:
    """Every link of an answer as source, columns and target, from the long and the short form."""
    long = {f"{r['source']} ({', '.join(r['source_cols'])}) -> {r['target']} ({', '.join(r['target_cols'])})" for r in out["relationships"]}
    return long | {line.split("), ")[0] + ")" for line in out.get("relationships_short", [])}


def test_the_limit_is_the_servers():
    from fabric_backend import server
    assert server.MAX_RESULT_CHARS == LIMIT


def test_the_seventeen_table_answer_has_room_and_is_whole(monkeypatch):
    monkeypatch.delenv(sap_modules.FLAG, raising=False)
    body, out = answer(False)
    assert len(body["tables"]) == 17 and len(body["relationships"]) == 34
    assert len(json.dumps(body, indent=2)) < 52_500          # it was 58,427 of 60,000 with the sources repeated
    assert out == body and "left_out" not in out and "truncated" not in out
    assert all("text" in t for t in out["traps"])


def test_each_source_is_listed_once_and_every_id_resolves(monkeypatch):
    monkeypatch.delenv(sap_modules.FLAG, raising=False)
    body, _ = answer(False)
    named = [i for row in body["tables"] + body["relationships"] + body["not_applied"] for i in row["sources"]]
    assert len(named) > 3 * len(set(named))                   # the repetition that used to be spelled out each time
    assert set(named) == set(body["sources"])
    known = sap_pack.load("sap")["sources"]
    for i, s in body["sources"].items():
        assert s == {"title": known[i]["title"], "url": known[i]["url"], "fetched": known[i]["fetched"]}
        assert s["url"].startswith("https://")
    assert all(row["sources"] for row in body["tables"] + body["relationships"])


@pytest.mark.parametrize("switch", ["", "1"])
@pytest.mark.parametrize("full", [False, True])
def test_no_link_and_no_table_is_lost(monkeypatch, switch, full):
    monkeypatch.setenv(sap_modules.FLAG, switch) if switch else monkeypatch.delenv(sap_modules.FLAG, raising=False)
    body, out = answer(full)
    text = json.dumps(out, indent=2)
    assert len(text) <= LIMIT and "truncated" not in out
    assert links(out) == links(body) and len(links(body)) == len(body["relationships"])
    assert len(out["relationships"]) + len(out.get("relationships_short", [])) == len(body["relationships"])
    assert len(out["tables"]) + len(out.get("tables_short", [])) == len(body["tables"])
    assert [t["title"] for t in out["traps"]] == [t["title"] for t in body["traps"]]       # a trap keeps its title
    assert out["sources"] == body["sources"]
    if len(json.dumps(body, indent=2)) > LIMIT:
        assert out["left_out"] and out["left_out"][-1] == sap_draft_fit.HOW
        assert list(out).index("left_out") < list(out).index("relationships")                # read before the long lists
    else:
        assert out == body


def test_the_full_sample_says_what_it_left_out(monkeypatch):
    monkeypatch.delenv(sap_modules.FLAG, raising=False)
    body, out = answer(True)
    assert len(body["relationships"]) == 88 and len(json.dumps(body, indent=2)) > LIMIT
    said = " | ".join(out["left_out"])
    assert "the text of all 45 traps" in said and "none is dropped" in said
    short = out["relationships_short"]
    assert f"the long form of {len(short)} of 88 link(s)" in said
    assert all(" -> " in line and "in plan: " in line and "sources: " in line for line in short)


def test_the_order_of_what_is_given_up():
    body = {"tables": [{"table": "a", "pack_table": "A", "key": ["K"], "module": "m1", "note": "n" * 300, "sources": ["s"]}],
            "relationships": [{"source": "a", "source_cols": ["X"], "target": "a", "target_cols": ["K"], "cardinality": "many-to-one",
                               "condition": "c" * 400, "in_plan": "SAP pack", "sources": ["s"]}] * 3,
            "traps": [{"title": "here", "module": "m1", "text": "t" * 300}, {"title": "elsewhere", "module": "m2", "text": "t" * 300}]}
    whole = len(json.dumps(body, indent=2))
    seen = [(len(json.dumps(b, indent=2)), left) for b, left in sap_draft_fit.steps(body)]
    assert [left[-1].split(" (")[0].split(";")[0] for _, left in seen] == [
        "the text of 1 trap(s) about modules this schema has no table of", "the text of all 2 traps", "the note on 1 table(s)",
        "the long form of 1 of 3 link(s)", "the long form of 2 of 3 link(s)", "the long form of 3 of 3 link(s)",
        "the long form of all 1 table(s)"]
    sizes = [n for n, _ in seen]
    assert sizes == sorted(sizes, reverse=True) and sizes[0] < whole
    first = json.loads(sap_draft_fit.fit(body, whole - 10))
    assert [("text" in t) for t in first["traps"]] == [True, False] and len(first["relationships"]) == 3
    tiny = json.loads(sap_draft_fit.fit(body, 700))                       # nothing fits: the general cut names itself
    assert "truncated" in tiny


def test_an_answer_without_sap_tables_is_untouched(monkeypatch):
    monkeypatch.delenv(sap_modules.FLAG, raising=False)
    from fabric_backend.schema import Column, Schema, Table
    body = sap_pack.draft(plan(Schema({"orders": Table("orders", [Column("id", "int")])}, "dbo")))
    assert "sources" not in body and json.loads(sap_draft_fit.fit(body, LIMIT)) == body
