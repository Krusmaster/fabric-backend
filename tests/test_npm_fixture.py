"""tests/npm_fixture.py: two test processes that need the same pinned npm packages get a finished install, and one install.

npm is a small script here: it writes each package.json first and the binary later, as an unpacking `npm ci` does. No
network, no real package."""
import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
from npm_fixture import MARKER, npm_ci

TESTS = Path(__file__).resolve().parent

NPM = '''#!{python}
import json, os, pathlib, shutil, time
here = pathlib.Path.cwd()
with open(here / "runs.txt", "a") as f:
    f.write("ci\\n")
nm = here / "node_modules"
shutil.rmtree(nm, ignore_errors=True)
(nm / "tool").mkdir(parents=True)
(nm / "tool" / "package.json").write_text(json.dumps({{"version": "1.0.0"}}))
if (here / "broken").exists():
    raise SystemExit(1)
if (here / "wait").exists():                       # until the second process is at the fixture, then a second more
    end = time.time() + 60
    while not (here / "second").exists() and time.time() < end:
        time.sleep(0.02)
    time.sleep(1)
(nm / "tool-linux").mkdir()
(nm / "tool-linux" / "binary").write_text("x")
packages = json.loads((here / "package-lock.json").read_text())["packages"]
(nm / ".package-lock.json").write_text(json.dumps({{"packages": {{k: v for k, v in packages.items() if k}}}}))
'''

# a worker of pytest-xdist: the fixture of tests/test_rayfin_app.py on the folder, then what the build needs
WORKER = '''
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import test_rayfin_app as t
t.CHECK = pathlib.Path(sys.argv[2])
fixture = getattr(t.node_modules, "__wrapped__", None) or t.node_modules._get_wrapped_function()
if sys.argv[3] == "second":
    (t.CHECK / "second").touch()
print((fixture() / "tool-linux" / "binary").is_file())
'''


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A fixture folder with a lock file, and a PATH whose npm is the script above."""
    bins, at = tmp_path / "bin", tmp_path / "check"
    bins.mkdir()
    at.mkdir()
    for name, text in (("npm", NPM.format(python=sys.executable)), ("node", "#!/bin/sh\n")):
        (bins / name).write_text(text, encoding="utf-8")
        (bins / name).chmod((bins / name).stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bins}{os.pathsep}{os.environ['PATH']}")
    (at / "package.json").write_text(json.dumps({"devDependencies": {"tool": "1.0.0"}}), encoding="utf-8")
    (at / "package-lock.json").write_text(json.dumps({"packages": {"": {}, "node_modules/tool": {"version": "1.0.0"}}}), encoding="utf-8")
    return at


def _runs(at: Path) -> int:
    return len((at / "runs.txt").read_text().split()) if (at / "runs.txt").exists() else 0


def test_a_second_process_waits_for_the_first_ones_install(folder):
    (folder / "wait").touch()

    def worker(which: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-c", WORKER, str(TESTS), str(folder), which], cwd=TESTS.parent, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "PYTHONPATH": str(TESTS.parent)})
    first = worker("first")
    end = time.time() + 60
    while not (folder / "node_modules" / "tool" / "package.json").exists() and time.time() < end and first.poll() is None:
        time.sleep(0.02)
    second = worker("second")                       # it finds every package.json, and no binary yet
    said = [p.communicate(timeout=120) for p in (first, second)]
    assert [out.strip() for out, _ in said] == ["True", "True"], said
    assert _runs(folder) == 1


def test_an_install_counts_only_with_the_marker_of_this_lock_file(folder):
    def ready() -> bool:
        return (folder / "node_modules" / "tool" / "package.json").is_file()
    (folder / "node_modules" / "tool").mkdir(parents=True)
    (folder / "node_modules" / "tool" / "package.json").write_text("{}")
    assert npm_ci(folder, ready, 60) is None and _runs(folder) == 1                      # half a folder: installed again
    assert npm_ci(folder, ready, 60) is None and _runs(folder) == 1                      # finished: left alone
    lock = json.loads((folder / "package-lock.json").read_text())
    (folder / "package-lock.json").write_text(json.dumps({**lock, "lockfileVersion": 3}))
    assert npm_ci(folder, ready, 60) is None and _runs(folder) == 2                      # another lock file
    (folder / "node_modules" / MARKER).unlink()
    (folder / "broken").touch()
    failed = npm_ci(folder, ready, 60)
    assert failed.returncode == 1 and not (folder / "node_modules" / MARKER).exists()    # a failed install leaves no marker
    (folder / "broken").unlink()
    assert npm_ci(folder, lambda: False, 60).returncode == 0 and not (folder / "node_modules" / MARKER).exists()
    assert npm_ci(folder, ready, 60) is None and (folder / "node_modules" / MARKER).exists()


def test_adopt_takes_what_npm_finished_and_nothing_else(folder):
    def ready() -> bool:
        return (folder / "node_modules" / "tool" / "package.json").is_file()
    subprocess.run(["npm", "ci"], cwd=folder, check=True)                                # CI's own step, before pytest
    assert npm_ci(folder, ready, 60, adopt=True) is None and _runs(folder) == 1
    for name in (MARKER, ".package-lock.json"):
        (folder / "node_modules" / name).unlink()
    assert npm_ci(folder, ready, 60, adopt=True) is None and _runs(folder) == 2          # npm did not finish there


def test_without_npm_the_answer_says_so(folder, monkeypatch):
    monkeypatch.setenv("PATH", str(folder))
    r = npm_ci(folder, lambda: True, 60)
    assert r.returncode == 127 and "npm" in r.stderr and not (folder / "node_modules").exists()
