"""2026-12-27, round SWALL2: defects that came to light when the whole suite ran with every operator switch on, and a
quick run of the switches an operator is likely to turn on first (tests/swall2_first_switches.py). No network, no Fabric."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import default_switches
from fabric_backend import directory, fortnox_payments, infer, packs_together, sap_pack, server, skill_reference
from test_swall1_all_switches import NEED, SAP, _links, _pack_tables, _schema

ROOT = Path(__file__).resolve().parents[1]
# The first switches: the map in /app beside the chat, and how a tool call fails, reports and is confirmed; the cards too.
FIRST = ("KRUSGRAPH_STUDIO_VIEW", "KRUSGRAPH_STUDIO_SPLIT", "KRUSGRAPH_TOOL_IS_ERROR", "KRUSGRAPH_PROGRESS",
         "KRUSGRAPH_CONFIRM_WRITES", "KRUSGRAPH_MCP_APPS")
PACK_SWITCHES = ("KRUSGRAPH_BANK_FILES", "KRUSGRAPH_FORTNOX_PAYMENTS", "KRUSGRAPH_PEPPOL", "KRUSGRAPH_SERVICE_DESKS",
                 "KRUSGRAPH_SIE4")


def _child(files: list[str], on: tuple[str, ...]) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KRUSGRAPH_", "PYTEST_", default_switches.OUT))}
    env.update(dict.fromkeys(on, "1"))
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", *files], env=env,
                          cwd=ROOT, capture_output=True, text=True)


# ------------------------------------------------------------------ the first switches together ----------------------
def test_the_switches_an_operator_turns_on_first_work_together():
    assert set(FIRST) <= set(default_switches.names())
    run = _child(["tests/swall2_first_switches.py"], FIRST)
    assert run.returncode == 0, run.stdout[-4000:] + run.stderr[-1000:]
    assert "5 passed" in run.stdout and "skipped" not in run.stdout


# ------------------------------------------------------------------ an answer that is too long -----------------------
LONG = {"summary": "s", "files": {"a.py": "x = 1\n" * 9_000}}


def test_a_shortened_answer_names_an_argument_the_tool_has():
    text = json.dumps(LONG)
    with_tables = directory.bounded(text, "plan_backend", ("workspace", "tables"))
    assert with_tables == directory.bounded(text) and "fewer `tables`" in with_tables
    none = directory.bounded(text, "propose_change", ("workspace", "change"))
    assert "`tables`" not in none and none.count("annot return it whole") == 2 and len(none) <= directory.ANSWER_MAX
    systems = directory.bounded(text, "ingest_plan_draft", ("need", "systems"))
    assert "`tables`" not in systems and systems.count("fewer `systems`") == 2


def test_every_argument_a_shortened_answer_names_exists():
    for name, tool in server.mcp._tool_manager._tools.items():
        params = tuple(tool.parameters.get("properties", {}))
        named = directory._narrowing(name, params)
        assert named is None or named in params, name
        assert set(params) <= set(directory.takes(tool.fn)), name
    for name, param in directory.NARROWS.items():
        assert param in directory.takes(getattr(server, name))


@pytest.mark.parametrize("systems", [["sie4"], ["bgmax"], ["bank_iso20022"], ["bank_iso20022", "bgmax"], ["peppol_bis3"]])
def test_a_drafted_notebook_is_never_cut_in_the_middle(monkeypatch, systems):
    """It is whole, each cell of it a program, or it is named by its digest; as the client receives the answer."""
    for name in PACK_SWITCHES:
        monkeypatch.setenv(name, "1")
    answer = server.ingest_plan_draft(NEED, systems=systems)
    out = directory.bounded(answer, "ingest_plan_draft", directory.takes(server.ingest_plan_draft))
    assert len(out) <= directory.ANSWER_MAX and "shortened by Krusgraph" not in out and "folded" not in json.loads(out)
    got, sent = (json.loads(x)["systems"] for x in (out, answer))
    assert [s["id"] for s in got] == systems
    for one, before in zip(got, sent):
        draft = one["notebook_draft"]
        if "source" in draft:
            assert draft["source"] == before["notebook_draft"]["source"]
            for n, cell in enumerate(re.split(r"^# (?:PARAMETERS )?CELL \*+$", draft["source"], flags=re.M)):
                compile(cell, f"cell {n}", "exec")
        else:
            assert len(draft.get("source_sha256", "")) == 64 or draft["same_as"] in systems
    assert systems != ["sie4"] or "source" in got[0]["notebook_draft"]          # it fits, so it is not left out


# ------------------------------------------------------------------ packs behind switches ----------------------------
def test_the_skills_reference_files_are_the_same_with_the_pack_switches_on(monkeypatch):
    for name in PACK_SWITCHES:
        monkeypatch.delenv(name, raising=False)
    off = [skill_reference.files(), skill_reference.cross_part(), skill_reference.packs_part()]
    for name in PACK_SWITCHES:
        monkeypatch.setenv(name, "1")
    assert len(packs_together.gated_packs()) == len(PACK_SWITCHES)
    assert [skill_reference.files(), skill_reference.cross_part(), skill_reference.packs_part()] == off
    assert skill_reference.main([]) == 0


def test_the_fortnox_pack_takes_nothing_from_the_sap_tables_beside_it(monkeypatch):
    for name in PACK_SWITCHES:
        monkeypatch.delenv(name, raising=False)
    alone = infer.plan(_schema("silver", ("", SAP)))
    monkeypatch.setenv("KRUSGRAPH_FORTNOX_PAYMENTS", "1")
    assert packs_together.gated_packs() == [fortnox_payments.CARD] and fortnox_payments.CARD in sap_pack.available()
    own = _pack_tables(fortnox_payments.CARD)
    p, q = infer.plan(_schema("silver", ("", SAP), ("", own))), infer.plan(_schema("silver", ("", own)))
    assert {t: p.keys[t] for t in alone.keys} == alone.keys and _links(alone) <= _links(p)
    assert {t: p.keys[t] for t in q.keys} == q.keys and _links(q) <= _links(p)
    assert p.pack["pack"] == "sap" and set(p.pack["also"]) == {fortnox_payments.CARD}


# ------------------------------------------------------------------ the marker default_switches ----------------------
MARKED = '''
import os
import pytest
SEEN = os.environ.get("KRUSGRAPH_SIE4")

@pytest.mark.default_switches("KRUSGRAPH_SIE4")
def test_marked_sees_the_default():
    assert SEEN is None

@pytest.mark.default_switches("KRUSGRAPH_SIE4")
def test_marked_that_fails_still_fails():
    assert SEEN == "never"

def test_unmarked_sees_the_switch():
    assert SEEN == "1"
'''


def test_a_test_about_the_default_runs_without_the_switches_and_can_still_fail():
    path = ROOT / "tests" / f"test_zz_swall2_marker_{os.getpid()}.py"
    path.write_text(MARKED, encoding="utf-8")
    try:
        on, off = _child([str(path)], ("KRUSGRAPH_SIE4",)), _child([str(path)], ())
    finally:
        path.unlink()
    assert "1 failed, 2 passed" in on.stdout and "test_marked_that_fails_still_fails" in on.stdout, on.stdout[-3000:]
    assert "2 failed, 1 passed" in off.stdout and "test_unmarked_sees_the_switch" in off.stdout, off.stdout[-3000:]


# ------------------------------------------------------------------ a table with an ordinary name --------------------
def test_a_table_named_organizations_is_zendesks_only_with_its_own_column(monkeypatch):
    """`organizations` with an id and a name can be any system's; Zendesk's has external_id, which rule M0 reads."""
    from fabric_backend import cross_match
    for name in ("KRUSGRAPH_SERVICE_DESKS", "KRUSGRAPH_CARD_MASTERS", "KRUSGRAPH_SOURCE_CARDS2"):
        monkeypatch.setenv(name, "1")
    s = _schema("x+y", ("x.", {"organizations": ["id", "name"]}), ("y.", {"organizations": ["id", "name", "external_id"]}))
    sides = cross_match.sides(s)
    assert "x" not in sides and sides["y"]["system"] == "Zendesk"
