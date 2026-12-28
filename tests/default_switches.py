"""SWALL2: tests about what Krusgraph does with every operator switch off, listed in tests/default_switches.json.

The whole suite can be run with switches on (docs/SWITCHES.md, "Running the tests with switches on"). A test that checks
the default itself (the tools the default listing holds, a golden answer, "off, the page is as before") then has to say
so. tests/default_switches.json lists those tests by what they take for granted, with the switches that change it; the
marker @pytest.mark.default_switches says the same beside a test. Many switches are read once, when fabric_backend.server
is imported, so a fixture that clears the environment is too late for them.

- With no switch on (CI, and a plain local run) nothing changes: the test runs where it is, as before.
- With a switch on, the listed tests of a file run in one child pytest process whose environment has none of the
  switches, and each test's own reports are given here. Nothing is skipped: a test that fails there fails here, and one
  that the child did not run (its parameters exist only with a switch on) is a failure that says so.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MARK = "default_switches"
OUT = "SWALL2_REPORTS"                     # in a child: the file its reports are written to
# tests/conftest.py sets KRUSGRAPH_ADVANCED_TOOLS for every test itself, so it does not count as a switch turned on here
NOT_COUNTED = {"KRUSGRAPH_ADVANCED_TOOLS"}
_TRUE = {"1", "true", "yes", "on"}


def names() -> tuple[str, ...]:
    """Every switch docs/OPERATIONS.md gives the default `0`."""
    text = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    return tuple(re.findall(r"^\| `(KRUSGRAPH_[A-Z0-9_]+)` \| `0` \|", text, re.M))


def turned_on(environ=None) -> list[str]:
    environ = os.environ if environ is None else environ
    return [n for n in names() if n not in NOT_COUNTED and environ.get(n, "").strip().lower() in _TRUE]


def groups() -> list[dict]:
    """tests/default_switches.json: {about, switches, tests}, one group per thing the tests take for granted."""
    return json.loads((ROOT / "tests" / "default_switches.json").read_text(encoding="utf-8"))["groups"]


def listed() -> dict[str, tuple[str, ...]]:
    """{"test_file.py::test_name": the switches it is about}; a test can be in several groups."""
    out: dict[str, tuple[str, ...]] = {}
    for g in groups():
        for t in g["tests"]:
            out[t] = tuple(dict.fromkeys((*out.get(t, ()), *g["switches"])))
    return out


START = dict(os.environ)                   # as the run was started, before any test changes the environment
ON = turned_on(START)
_FILES: dict[str, dict[str, list]] = {}    # a test file -> {test id: its reports from the child}


def _report(config, data: dict):
    """The child's report as it was. SWALL3: a skip's (file, line, reason) is a tuple; as the list JSON makes of it, it
    stopped pytest's own summary (-rs, -ra)."""
    rep = config.hook.pytest_report_from_serializable(config=config, data=data)
    if isinstance(rep.longrepr, list):
        rep.longrepr = tuple(rep.longrepr)
    return rep


def _child(path: str, config) -> dict[str, list]:
    env = {k: v for k, v in START.items() if k not in set(names()) and not k.startswith("PYTEST_")}
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "reports.jsonl"
        env[OUT] = str(out)
        run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist", "-m", MARK, path],
                             env=env, cwd=ROOT, capture_output=True, text=True)
        got: dict[str, list] = {}
        for line in out.read_text(encoding="utf-8").splitlines() if out.exists() else []:
            data = json.loads(line)
            rep = _report(config, data)
            got.setdefault(rep.nodeid, []).append(rep)
    got[""] = [f"exit code {run.returncode}\n{run.stdout[-3000:]}\n{run.stderr[-1000:]}"]
    return got


class Reports:
    """The hooks; registered by tests/conftest.py."""

    def pytest_itemcollected(self, item):
        """Marks a listed test; this hook sees one item at a time and cannot take any away."""
        if ON or os.environ.get(OUT):                                    # a plain run: nothing to mark
            names_ = self.about.get(item.nodeid.split("[")[0].removeprefix("tests/"))
            if names_ is not None:
                item.add_marker(getattr(pytest.mark, MARK)(*names_))

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_protocol(self, item, nextitem):
        if not ON or item.get_closest_marker(MARK) is None:
            return None
        path = item.nodeid.split("::")[0]
        if path not in _FILES:
            _FILES[path] = _child(path, item.config)
        reports = _FILES[path].get(item.nodeid)
        if reports is None:
            why = (f"the child run with every switch off has no {item.nodeid}; with {', '.join(ON)} on it exists here.\n"
                   f"{_FILES[path][''][0]}")
            reports = [pytest.TestReport(item.nodeid, item.location, {}, "failed", why, "call")]
        item.ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
        for rep in reports:
            item.ihook.pytest_runtest_logreport(report=rep)
        item.ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
        item.session._setupstate.teardown_exact(nextitem)                # what the test before left up for this module
        return True

    @pytest.hookimpl
    def pytest_runtest_logreport(self, report):
        if os.environ.get(OUT):
            data = self.config.hook.pytest_report_to_serializable(config=self.config, report=report)
            with open(os.environ[OUT], "a", encoding="utf-8") as f:
                f.write(json.dumps(data, default=str) + "\n")

    def __init__(self, config):
        self.config, self.about = config, listed()
