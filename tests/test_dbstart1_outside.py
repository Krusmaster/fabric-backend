"""Round DBSTART1 (27 December 2026): "My data is not in Fabric yet" in the start tool (fabric_backend/outside_fabric.py),
behind KRUSGRAPH_OUTSIDE_FABRIC, off by default. Synthetic data and invented names only; no network, no Fabric.

- Off: the start tool's answers and the tools listing have the same sha256 as without the round, and "outside" is a step
  like any other unknown one.
- On: no new tool; the listing stays under its ceiling with only this switch on, and the added words are counted.
- Every step holds one question or one instruction, its choices and a Coach block; each choice ends in an answer.
- With KRUSGRAPH_DB_EXPORT or KRUSGRAPH_MIGRATION_TOOLS off no choice leads to a step that needs them.
- Oracle, MySQL and Db2 have one way today and the answer says so; what landing needs is the source card's own words.
- The note for the database administrator holds what it must, and the script's hash is the script's.
- The commands for the person's own computer are commands the CLI takes.
- After landing the usual path goes on, and Check offers the comparison with the earlier plan where the server can make it."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from dbstart1_support import SWITCHES
from fabric_backend import coach, outside_fabric as O, server, start_flow as sf
from fabric_backend.migrate import dbcount, dbexport

ROOT = Path(__file__).resolve().parents[1]
CAP = 86_250


@pytest.fixture(autouse=True)
def _off(monkeypatch):
    for k in SWITCHES:
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def on(monkeypatch):
    for k, v in SWITCHES.items():
        monkeypatch.setenv(k, v)


def _start(**kw) -> dict:
    return json.loads(server.start(**kw))


def _calls(a: dict) -> list[dict]:
    """Every start call an answer offers: its actions and the next step."""
    return [x["arguments"] for x in a["actions"] + [a.get("after") or {}] if x.get("tool") == sf.TOOL and "arguments" in x]


def _walk() -> dict[str, dict]:
    """Every answer of the path that can be reached from its first question by its own choices."""
    seen, todo = {}, [{"step": O.STEP}]
    while todo:
        args = todo.pop()
        if args["step"] in seen or not O.is_step(args["step"]):
            continue
        a = seen[args["step"]] = _start(**args)
        todo += _calls(a)
    return seen


# ------------------------------------------------------------------ off ---------------------------------------------

_SHA = r"""
import asyncio, hashlib, json, sys
from fabric_backend import server, start_flow as sf
if sys.argv[1:] == ["without"]:                    # the round taken out: the module says off, whatever the environment
    from fabric_backend import outside_fabric
    outside_fabric.on = lambda environ=None: False
def sha(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
answers = {}
C = {"workspace": "ws", "source": "lh", "schema": "shop"}
for name, kw in {"empty": {}, "workspace": {"workspace": "ws"}, "source": {"workspace": "ws", "source": "lh"}, "data": C,
                 "check": {**C, "step": "check"}, "decide": {**C, "step": "decide"}, "dry_run": {**C, "step": "dry_run"},
                 "carried": {**C, "step": "check", "plan": {"outside": "postgres"}}, "sample": {"sample": True},
                 "outside": {"step": "outside"}, "outside chosen": {**C, "step": "outside:postgres:land"}}.items():
    a = json.loads(server.start(**kw)); a.pop("seq", None)
    answers[name] = sha(a)
every = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in asyncio.run(server.mcp.list_tools())]
ro = [t for t in every if (t.get("annotations") or {}).get("readOnlyHint")]
print(json.dumps({"answers": answers, "listing": sha({"tools": every, "instructions": server.mcp.instructions}),
                  "size": len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False)),
                  "names": sorted(t["name"] for t in every)}))
"""


def _run(*args, **switches) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env.update({"PYTHONPATH": str(ROOT), "KRUSGRAPH_ADVANCED_TOOLS": "1", **switches})
    r = subprocess.run([sys.executable, "-c", _SHA, *args], env=env, cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_off_every_start_answer_and_the_listing_have_the_same_sha256_as_without_the_round():
    off, without = _run(), _run("without")
    assert off == without
    other = {k: v for k, v in SWITCHES.items() if k != O.ENV}
    assert _run(**other)["answers"] == off["answers"]           # the other two switches alone change no start answer


def test_on_there_is_no_new_tool_and_the_listing_stays_under_its_ceiling():
    off, on_ = _run(), _run(**{O.ENV: "1"})
    assert on_["names"] == off["names"]
    assert on_["size"] - off["size"] == len(json.dumps(O.PARAM)) - 2
    assert on_["size"] <= CAP, on_["size"]
    print(f"\nDBSTART1 listing: off {off['size']}, with {O.ENV} {on_['size']}")


def test_off_outside_is_an_unknown_step_and_no_answer_names_the_path():
    for kw in ({}, {"workspace": "ws"}, {"step": "outside"}):
        a = _start(**kw)
        assert (a.pop("unknown_step", None) is not None) == ("step" in kw)
        a.pop("say")                                       # says back the step that was asked for
        assert O.LABEL not in json.dumps(a) and "outside" not in json.dumps(a)


# ------------------------------------------------------------------ on: the way in ----------------------------------

@pytest.mark.parametrize("kw", [{}, {"workspace": "ws"}, {"workspace": "ws", "source": "lh"},
                                {"workspace": "ws", "source": "lh", "schema": "shop"}])
def test_step_one_offers_the_path_at_every_stage(on, kw):
    a = _start(**kw)
    hit = [x for x in a["actions"] if x["label"] == O.LABEL]
    assert len(hit) == 1 and hit[0]["arguments"]["step"] == "outside"
    rest = [x for x in a["actions"] if x["label"] != O.LABEL]
    assert rest and coach.coach("start", kw, a)["primary"]["label"] != O.LABEL     # the usual way stays the first one


def test_the_sample_and_the_later_steps_do_not_offer_it(on):
    for kw in ({"sample": True}, {"workspace": "ws", "source": "lh", "schema": "shop", "step": "decide"}):
        assert O.LABEL not in json.dumps(_start(**kw))


def test_the_first_question_is_which_database(on):
    a = _start(step="outside")
    assert a["say"] == "Where is your data today?"
    labels = [x["label"] for x in a["actions"] if x["kind"] == "choose"]
    assert labels == ["SQL Server", "PostgreSQL", "Oracle", "MySQL", "Db2", "Another database", "Files", "Databricks", "Snowflake"]


@pytest.mark.parametrize("said,system", [("mssql", "sqlserver"), ("Azure SQL", "sqlserver"), ("PostgreSQL", "postgres"),
                                         ("IBM Db2", "db2"), ("csv", "files"), ("MariaDB", "mysql")])
def test_a_name_people_use_finds_its_system(said, system):
    assert O.parse(f"outside:{said}") == (system, None)


def test_a_system_nobody_knows_asks_again(on):
    assert _start(step="outside:<b>nosuch</b>")["stage"] == "outside"
    assert "nosuch" not in json.dumps(_start(step="outside:<b>nosuch</b>"))


# ------------------------------------------------------------------ on: every step ----------------------------------

def test_every_reachable_step_has_one_step_its_choices_and_a_coach_block(on):
    seen = _walk()
    assert {f"outside:{s}:{p}" for s in O.ENGINES for p in ("export", "plan", "count", "local", "land")} <= set(seen)
    for step, a in seen.items():
        assert not a.get("error"), step
        assert a["step"]["n"] == 1 and a["step"]["of"] == 5 and a["say"] and a["lines"] and a["honest"], step
        assert len(a["lines"]) <= 4 and len(a["say"]) < 200, step
        assert _calls(a), step
        c = coach.coach("start", {"step": step}, a)
        assert c["text"].startswith("Coach (step 1 of 5: Your data)") and c["primary"]["label"], step
        for args in _calls(a):
            assert set(args) <= {"workspace", "source", "schema", "step", "plan"}, step
        assert len(json.dumps(a)) < 20_000, step


@pytest.mark.parametrize("missing", ["KRUSGRAPH_DB_EXPORT", "KRUSGRAPH_MIGRATION_TOOLS"])
def test_with_a_dependency_off_no_choice_leads_to_a_step_that_needs_it(on, monkeypatch, missing):
    monkeypatch.delenv(missing)
    seen = _walk()
    assert not any(s.endswith((":export", ":plan", ":count", ":compare")) for s in seen)
    text = json.dumps({k: v for k, v in seen.items() if k.split(":")[1:2] not in (["databricks"], ["snowflake"])})
    assert "migration_plan" not in text and "migration_compare" not in text
    for s in O.ENGINES:
        a = seen[f"outside:{s}"]
        assert "switched off on this server" in a["lines"][0]
        assert [x["label"] for x in a["actions"] if x["kind"] == "choose"] == ["Do it on my own computer", "Land the tables in Fabric first"]
        for part in ("export", "plan", "count", "compare"):                       # asked for by name: the ways that work
            assert _start(step=f"outside:{s}:{part}")["stage"] == "outside_ways"


def test_the_platforms_name_the_tool_only_where_it_is(on, monkeypatch):
    for s in ("databricks", "snowflake"):
        assert "migration_plan" in _start(step=f"outside:{s}")["then"]
        monkeypatch.delenv("KRUSGRAPH_MIGRATION_TOOLS")
        a = _start(step=f"outside:{s}")
        assert "migration_plan" not in json.dumps(a) and "switched off on this server" in json.dumps(a)
        assert f"--source {s}" in a["commands"][0]["text"]
        monkeypatch.setenv("KRUSGRAPH_MIGRATION_TOOLS", "1")


def test_the_export_is_the_suggested_way_for_the_two_databases_with_a_script(on):
    for s in O.ENGINES:
        ways = [x for x in _start(step=f"outside:{s}")["actions"] if x["kind"] == "choose"]
        assert [w["arguments"]["step"].split(":")[2] for w in ways] == ["export", "local", "land"] and ways[0]["selected"] is True


@pytest.mark.parametrize("system", ["oracle", "mysql", "db2"])
def test_the_other_databases_have_one_way_and_the_answer_says_so(on, system):
    a = _start(step=f"outside:{system}")
    assert "there is one way today" in a["say"] and "no export script" in a["lines"][0]
    assert [x["arguments"]["step"] for x in a["actions"] if x["kind"] == "choose"] == [f"outside:{system}:land"]
    for part in ("export", "plan", "count", "local", "compare"):
        assert _start(step=f"outside:{system}:{part}")["stage"] == "outside_ways"


@pytest.mark.parametrize("system", ["sqlserver", "postgres", "oracle", "mysql", "db2"])
def test_landing_is_the_source_cards_own_words_with_microsofts_pages(on, system):
    card = json.loads((ROOT / "fabric_backend" / "sources" / f"{O.SYSTEMS[system][2]}.json").read_text(encoding="utf-8"))
    x = _start(step=f"outside:{system}:land")["landing"]
    assert [r["key"] for r in x["routes"]] == [r["route"] for r in card["routes"]]
    for got, want in zip(x["routes"], card["routes"]):
        assert got["what"] == want["what"] and got["page"].startswith("https://learn.microsoft.com/")
        assert [n["what"].lower() for n in got["needs"]] == [n["what"].lower() for n in want.get("first") or []]
    assert [q for q in x["ask"]] == [q["ask"] for q in card["questions"]]


# ------------------------------------------------------------------ the texts to send -------------------------------

@pytest.mark.parametrize("system", O.ENGINES)
def test_the_note_says_what_a_database_administrator_needs_and_the_hash_is_the_scripts(on, system):
    a = _start(step=f"outside:{system}:export")
    note, script = a["note"]["text"], a["script"]
    assert script["sql"] == dbexport.script(system) and script["file"] == dbexport.FILE_NAMES[system]
    assert script["sha256"] == hashlib.sha256(script["sql"].encode()).hexdigest() and script["sha256"] in note
    assert script["run"] in note and script["run"] in script["sql"]                  # the script's own header says the same
    for words in ("reads no row of any table", "writes nothing", "connects to nothing", "Right it needs", "What comes out",
                  "krusgraph-export.json", *dbexport.READS[system]):
        assert words in note, words


def test_the_count_note_says_that_it_reads_the_tables(on):
    for s in O.ENGINES:
        a = _start(step=f"outside:{s}:count")
        note = a["note"]["text"]
        assert "READS THE TABLES" in note and "optional" in note and dbcount.RUN[s] in note and "SELECT on the tables" in note
        assert ("VIEW DEFINITION" in note) == (s == "sqlserver") and "whole and unchanged" in note
        assert "--count-sql" in a["then"]
        assert "script" not in a                                     # made from the export by migration_plan, not here


def test_the_commands_are_ones_the_cli_takes(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")} | {"PYTHONPATH": str(ROOT), dbexport.ENV: "1"}
    from dbstart1_support import COUNTS, POSTGRES
    (tmp_path / O.EXPORT_FILE).write_text(POSTGRES, encoding="utf-8")
    (tmp_path / O.COUNT_FILE).write_text(COUNTS, encoding="utf-8")
    x = O.local("postgres")
    lines = [ln for c in (x["commands"][1], x["count_commands"]) for ln in c["text"].splitlines() if ln.startswith("fabric-backend")]
    assert len(lines) == 3
    for ln in lines:
        r = subprocess.run([sys.executable, "-m", "fabric_backend.cli", *shlex.split(ln)[1:]], env=env, cwd=tmp_path, capture_output=True,
                           text=True, timeout=120)
        assert r.returncode == 0, (ln, r.stderr[-800:])
    assert (tmp_path / "plan.json").is_file() and list((tmp_path / "count").glob("*.sql"))


def test_the_wording_rules(on):
    from test_aud1_audit import banned_in
    texts = json.dumps([{k: v for k, v in a.items() if k not in ("script", "landing", "honest", "path", "step")} for a in _walk().values()],
                       ensure_ascii=False)
    assert banned_in(texts) == []
    assert not re.search(r"[€$]\s?\d|\bSEK\b", texts)


# ------------------------------------------------------------------ after landing -----------------------------------

def test_after_landing_the_usual_path_goes_on_with_the_system_kept(on):
    a = _start(step="outside:postgres:land")
    assert a["after"]["arguments"] == {"step": "workspace", "plan": {"outside": "postgres"}}
    a = _start(workspace="ws", source="lh", schema="shop", plan={"outside": "postgres"})
    assert a["after"]["arguments"]["plan"]["outside"] == "postgres" and a["after"]["arguments"]["step"] == "check"
    a = _start(**a["after"]["arguments"])
    hit = [x for x in a["actions"] if x["label"].startswith("Compare with my plan")]
    assert len(hit) == 1 and hit[0]["arguments"]["step"] == "outside:postgres:compare"
    b = _start(**hit[0]["arguments"])
    assert b["call"]["tool"] == "migration_compare" and b["call"]["arguments"]["workspace"] == "ws"
    assert b["after"]["arguments"]["step"] == "check" and "Equal numbers do not mean" in b["lines"][2]


def test_a_system_the_server_cannot_compare_is_not_carried(on, monkeypatch):
    assert "plan" not in _start(step="outside:oracle:land")["after"]["arguments"]
    monkeypatch.delenv("KRUSGRAPH_DB_EXPORT")
    a = _start(workspace="ws", source="lh", schema="shop", step="check", plan={"outside": "postgres"})
    assert "Compare with my plan" not in json.dumps(a) and "outside" not in json.dumps(a["after"])
    for junk in ("<b>x</b>", 7, ["postgres"], None):
        assert "outside" not in json.dumps(_start(workspace="ws", source="lh", schema="shop", step="check", plan={"outside": junk}))
