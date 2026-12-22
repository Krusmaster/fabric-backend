"""Round CI1 (22 December 2026): the CI test job in four shards (tools/ci_shard.py, .github/workflows/ci.yml)."""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("ci_shard", ROOT / "tools" / "ci_shard.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

CI = ROOT / ".github" / "workflows" / "ci.yml"


@pytest.fixture(scope="module")
def files():
    return S.test_files()


@pytest.fixture(scope="module")
def durations():
    return S.load_durations()


def test_the_file_list_is_every_test_file_and_includes_this_one(files):
    assert "tests/test_ci1_shards.py" in files and "tests/conftest.py" not in files
    assert files == sorted(files) and len(files) == len(set(files)) > 100
    assert not any("__pycache__" in f or "/fixtures/" in f for f in files)
    on_disk = {p.relative_to(ROOT).as_posix() for p in (ROOT / "tests").rglob("test_*.py") if "__pycache__" not in p.parts}
    assert on_disk <= set(files)


@pytest.mark.parametrize("shards", [1, 2, 3, 4, 7])
def test_every_file_is_in_exactly_one_shard(files, durations, shards):
    split = S.assign(files, durations, shards)
    assert len(split) == shards
    flat = [f for part in split for f in part]
    assert sorted(flat) == files and len(flat) == len(set(flat))
    assert S.problems(split, set(files)) == []


def test_the_split_is_stable(files, durations):
    first = S.assign(files, durations, 4)
    assert S.assign(list(reversed(files)), dict(reversed(list(durations.items()))), 4) == first
    assert S.assign(files + files[:5], durations, 4) == first


def test_the_shards_are_balanced_by_the_durations(files, durations):
    split = S.assign(files, durations, 4)
    load = S.loads(split, durations)
    biggest_file = max(S.weights(files, durations).values())
    # greedy longest-first: no shard is more than one file's time above the lightest
    assert max(load) - min(load) <= biggest_file
    assert all(part for part in split)


def test_a_new_file_counts_as_the_median_and_lands_in_one_shard(files, durations):
    new = "tests/test_zz_new_round.py"
    split = S.assign(files + [new], durations, 4)
    assert sum(new in part for part in split) == 1
    w = S.weights(files + [new], durations)
    known = sorted(durations[f] for f in files if f in durations)
    assert w[new] == pytest.approx(S.statistics.median(known))


def test_a_stale_name_in_the_durations_is_ignored(files, durations):
    stale = dict(durations, **{"tests/test_removed_long_ago.py": 9999.0})
    split = S.assign(files, stale, 4)
    assert "tests/test_removed_long_ago.py" not in [f for part in split for f in part]
    assert split == S.assign(files, durations, 4)


def test_problems_names_a_missing_or_doubled_file():
    split = [["tests/test_a.py"], ["tests/test_a.py", "tests/test_b.py"]]
    found = S.problems(split, {"tests/test_a.py", "tests/test_b.py", "tests/test_c.py"})
    assert "tests/test_a.py is in shard 1 and shard 2" in found
    assert "tests/test_c.py has collected tests but is in no shard" in found


def test_the_durations_file_names_test_files_with_seconds(files, durations):
    raw = json.loads(S.DURATIONS.read_text(encoding="utf-8"))
    assert raw and all(isinstance(v, (int, float)) and v >= 0 for v in raw.values())
    assert len(set(durations) & set(files)) > 0.8 * len(files)


def test_junit_durations_add_up_per_file(tmp_path):
    xml = tmp_path / "junit.xml"
    xml.write_text(
        '<testsuites><testsuite name="pytest">'
        '<testcase classname="tests.test_a" name="t1" time="1.5"/>'
        '<testcase classname="tests.test_a" name="t2" time="2.25"/>'
        '<testcase classname="tests.test_b.TestThing" name="t3" time="4"/>'
        '<testcase classname="tests.test_gone" name="t4" time="9"/>'
        '</testsuite></testsuites>', encoding="utf-8")
    out = S.junit_durations([xml], ["tests/test_a.py", "tests/test_b.py"])
    assert out == {"tests/test_a.py": 3.8, "tests/test_b.py": 4.0}


def test_files_command_prints_one_shard(capsys, files, durations):
    assert S.main(["files", "--shard", "3", "--of", "4"]) == 0
    assert capsys.readouterr().out.split() == S.assign(files, durations, 4)[2]
    with pytest.raises(SystemExit):
        S.main(["files", "--shard", "5", "--of", "4"])


def test_ci_runs_four_shards_with_the_old_options_and_a_gate_named_test():
    ci = yaml.safe_load(CI.read_text(encoding="utf-8"))
    jobs = ci["jobs"]
    shard = jobs["test-shard"]
    assert shard["strategy"]["matrix"]["shard"] == [1, 2, 3, 4] and shard["strategy"]["fail-fast"] is False
    runs = "\n".join(s.get("run", "") for s in shard["steps"])
    assert "pytest -q -n auto --dist loadscope --durations=30" in runs
    assert "tools/ci_shard.py files --shard ${{ matrix.shard }} --of 4" in runs
    assert 'test -s "$RUNNER_TEMP/shard.txt"' in runs   # an empty list never runs pytest on everything or nothing
    pytest_line = next(line for line in runs.splitlines() if line.strip().startswith("pytest "))
    assert "--deselect" not in pytest_line and " -k " not in pytest_line and "--ignore" not in pytest_line
    assert " -m " not in pytest_line and "--lf" not in pytest_line
    assert shard["env"]["PLAYWRIGHT_VERSION"]
    # every shard installs the pinned axe-core before pytest: no shard depends on test_a11y1_axe.py having run first
    names = [s.get("run", "") for s in shard["steps"]]
    axe = next(s for s in shard["steps"] if s.get("working-directory") == "tests/fixtures/a11y1_axe")
    assert axe["run"] == "npm ci --ignore-scripts --no-audit --no-fund"
    assert shard["steps"].index(axe) < next(i for i, r in enumerate(names) if r.lstrip().startswith("python tools/ci_shard.py files")
                                            or "pytest -q" in r)
    cover = jobs["test-shards-cover"]
    assert "python tools/ci_shard.py check --of 4" in [s.get("run") for s in cover["steps"]]
    gate = jobs["test"]
    assert "name" not in gate   # the check keeps the name "test"
    assert gate["if"] == "always()" and gate["needs"] == ["test-shard", "test-shards-cover"]
    run = gate["steps"][0]["run"]
    env = gate["steps"][0]["env"]
    assert env == {"SHARDS": "${{ needs.test-shard.result }}", "COVER": "${{ needs.test-shards-cover.result }}"}
    assert 'test "$SHARDS" = success && test "$COVER" = success' in run
    for other in ("notebooks", "notices", "workload"):
        assert other in jobs
