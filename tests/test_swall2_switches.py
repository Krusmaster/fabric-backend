"""2026-12-27, round SWALL2: defects that came to light when the whole suite ran with every operator switch on, and a
quick run of the switches an operator is likely to turn on first (tests/swall2_first_switches.py). No network, no Fabric."""
from __future__ import annotations

import ast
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
                 "KRUSGRAPH_SIE4", "KRUSGRAPH_SOURCE_CARDS3")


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


@pytest.mark.parametrize("systems", [["bgmax"], ["bank_iso20022"], ["bank_iso20022", "bgmax"], ["peppol_bis3"]])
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
    if systems == ["peppol_bis3"]:                                       # it fits, so it is whole
        assert "source" in got[0]["notebook_draft"]
    assert packs_together.fit(json.loads(answer), 200_000) == json.loads(answer)     # with room, nothing is left out


# ------------------------------------------------------------------ packs behind switches ----------------------------
def test_the_skills_reference_files_are_the_same_with_the_pack_switches_on(monkeypatch):
    for name in (*PACK_SWITCHES, "KRUSGRAPH_SAP_LINKS"):
        monkeypatch.delenv(name, raising=False)
    off = [skill_reference.files(), skill_reference.cross_part(), skill_reference.packs_part()]
    for name in PACK_SWITCHES:
        monkeypatch.setenv(name, "1")
    assert len(packs_together.gated_packs()) == len(PACK_SWITCHES) + 3                 # SYS5: one of them gives four packs
    monkeypatch.setenv("KRUSGRAPH_SAP_LINKS", "1")                             # adds MARD and five links to the pack plans read
    assert "MARD" in sap_pack.load("sap")["tables"] and "MARD" not in sap_pack.shipped("sap")["tables"]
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


def test_a_report_from_the_child_is_the_one_the_test_gave(request):
    """SWALL3: a skip's (file, line, reason) comes back as a tuple; as JSON's list it stopped pytest's own summary (-rs)."""
    hook, why = request.config.hook, ("tests/test_x.py", 3, "Skipped: its reason")
    was = pytest.TestReport("tests/test_x.py::test_y", ("tests/test_x.py", 2, "test_y"), {}, "skipped", why, "call")
    data = json.loads(json.dumps(hook.pytest_report_to_serializable(config=request.config, report=was)))
    assert default_switches._report(request.config, data).longrepr == why


def test_every_listed_test_exists_and_every_switch_is_known():
    """A renamed test would leave the list without a word; its switches are those docs/OPERATIONS.md has."""
    known, functions = set(default_switches.names()), {}
    for group in default_switches.groups():
        assert group["about"].endswith(".") and group["switches"] and set(group["switches"]) <= known, group["about"]
        assert group["tests"] == sorted(set(group["tests"])), group["about"]
        for test in group["tests"]:
            file, name = test.split("::")
            if file not in functions:
                tree = ast.parse((ROOT / "tests" / file).read_text(encoding="utf-8"))
                functions[file] = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
            assert name in functions[file], test


SOME = ["test_igf1_ignite.py", "test_perm1_permissions.py", "test_seam1_private_modules.py"]


def _collected(on: tuple[str, ...], *more: str) -> list[str]:
    run = _child([f"tests/{f}" for f in SOME] + ["--collect-only", *more], on)
    assert run.returncode == 0, run.stdout[-2000:]
    return [ln for ln in run.stdout.splitlines() if "::" in ln]


def test_the_list_takes_no_test_away():
    """The same tests are collected with and without the plugin, with no switch on and with one."""
    without = _collected((), "-p", "no:krusgraph-default-switches")
    assert len(without) > 30 and _collected(()) == without
    on = _collected(("KRUSGRAPH_IGNITE",), "-p", "no:krusgraph-default-switches")
    assert on and _collected(("KRUSGRAPH_IGNITE",)) == on


def test_with_a_switch_on_every_listed_test_still_gives_a_result(tmp_path):
    listed = {t for t in default_switches.listed() if t.split("::")[0] in SOME}
    every = {i.split("/")[-1] for i in _collected(("KRUSGRAPH_IGNITE",))}
    assert len({t.split("::")[0] for t in listed}) >= 3
    run = _child([f"tests/{f}" for f in SOME] + ["-rA"], ("KRUSGRAPH_IGNITE",))
    said = {ln.split(" ", 1)[1].split(" - ")[0].split("/")[-1] for ln in run.stdout.splitlines() if ln.startswith(("PASSED ", "FAILED ", "ERROR "))}
    assert every == said, (every ^ said, run.stdout[-1500:])
    assert run.returncode == 0 and "skipped" not in run.stdout.splitlines()[-1], run.stdout[-3000:]


# ------------------------------------------------------------------ a table with an ordinary name --------------------
def test_a_table_named_organizations_is_zendesks_only_with_its_own_column(monkeypatch):
    """`organizations` with an id and a name can be any system's; Zendesk's has external_id, which rule M0 reads."""
    from fabric_backend import cross_match
    for name in ("KRUSGRAPH_SERVICE_DESKS", "KRUSGRAPH_CARD_MASTERS", "KRUSGRAPH_SOURCE_CARDS2"):
        monkeypatch.setenv(name, "1")
    s = _schema("x+y", ("x.", {"organizations": ["id", "name"]}), ("y.", {"organizations": ["id", "name", "external_id"]}))
    sides = cross_match.sides(s)
    assert "x" not in sides and sides["y"]["system"] == "Zendesk"
