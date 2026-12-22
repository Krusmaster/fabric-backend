"""CI1 shards (22 December 2026): the CI test job split into parallel shards by test file.

Every test file under tests/ (pytest's own patterns, test_*.py and *_test.py) is given to exactly one shard. The
files are spread by their measured time (tools/ci_shard_durations.json, seconds per file from a CI run): the longest
first, each to the shard with the least time so far, ties to the lower shard number, names in sorted order. The rule
depends on nothing but the file list and the durations file, so every shard of a run computes the same split. A file
the durations file does not name (a new test) counts as the median of the files it does name. A name in the file that
no longer exists is ignored.

    python tools/ci_shard.py files --shard 2 --of 4      the test files of shard 2 of 4, one per line
    python tools/ci_shard.py show --of 4                 each shard's file count and estimated seconds
    python tools/ci_shard.py check --of 4                exit 1 unless every file pytest collects is in exactly one shard
    python tools/ci_shard.py durations JUNIT.xml ...     seconds per test file from pytest's --junitxml reports (JSON)
    python tools/ci_shard.py durations JUNIT.xml ... --write   the same, written to tools/ci_shard_durations.json

Refreshing the durations: each shard's log in CI prints its own durations (the step "Durations of this shard"); join
the four JSON objects into tools/ci_shard_durations.json, or run `durations --write` over the four junit files of the
artifact. The split only balances the shards; a stale file never drops or repeats a test.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
DURATIONS = ROOT / "tools" / "ci_shard_durations.json"
SHARDS = 4


def test_files(root: Path = ROOT) -> list[str]:
    """Every test file pytest finds under tests/ by its default patterns, as sorted paths relative to the repo root."""
    tests = root / "tests"
    found = {p for pattern in ("test_*.py", "*_test.py") for p in tests.rglob(pattern)
             if "__pycache__" not in p.parts and p.is_file()}
    return sorted(p.relative_to(root).as_posix() for p in found)


def load_durations(path: Path = DURATIONS) -> dict[str, float]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): float(v) for k, v in data.items() if not str(k).startswith("_")}


def weights(files: list[str], durations: dict[str, float]) -> dict[str, float]:
    known = [durations[f] for f in files if f in durations]
    default = statistics.median(known) if known else 1.0
    return {f: durations.get(f, default) for f in files}


def assign(files: list[str], durations: dict[str, float], shards: int = SHARDS) -> list[list[str]]:
    """The files of each shard (index 0 is shard 1), every file in exactly one, each list sorted."""
    if shards < 1:
        raise ValueError("at least one shard")
    w = weights(sorted(set(files)), durations)
    load = [0.0] * shards
    out: list[list[str]] = [[] for _ in range(shards)]
    for f in sorted(w, key=lambda f: (-w[f], f)):
        i = min(range(shards), key=lambda i: (load[i], i))
        out[i].append(f)
        load[i] += w[f]
    return [sorted(s) for s in out]


def loads(split: list[list[str]], durations: dict[str, float]) -> list[float]:
    w = weights([f for s in split for f in s], durations)
    return [sum(w[f] for f in s) for s in split]


def collected_files(root: Path = ROOT) -> set[str]:
    """The files of every test pytest collects in a plain run of the suite (pytest --collect-only -q)."""
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                       cwd=root, capture_output=True, text=True)
    if r.returncode not in (0, 5):   # 5: nothing collected
        sys.stdout.write(r.stdout[-4000:])
        sys.stderr.write(r.stderr[-4000:])
        raise SystemExit(f"pytest --collect-only failed with exit code {r.returncode}")
    return {line.split("::", 1)[0] for line in r.stdout.splitlines() if "::" in line}


def problems(split: list[list[str]], collected: set[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for i, s in enumerate(split, 1):
        for f in s:
            if f in seen:
                out.append(f"{f} is in shard {seen[f]} and shard {i}")
            seen.setdefault(f, i)
    for f in sorted(collected - set(seen)):
        out.append(f"{f} has collected tests but is in no shard")
    return out


def junit_durations(paths: list[Path], files: list[str]) -> dict[str, float]:
    """Seconds per test file from pytest junit reports: each testcase's time (setup, call and teardown) added to the
    file its classname names (tests.test_x or tests.test_x.TestClass for tests/test_x.py)."""
    modules = {f[:-3].replace("/", "."): f for f in files}
    out: dict[str, float] = {}
    for p in paths:
        for case in ET.parse(p).getroot().iter("testcase"):
            cls = case.get("classname", "")
            parts = cls.split(".")
            f = next((modules[".".join(parts[:n])] for n in range(len(parts), 0, -1) if ".".join(parts[:n]) in modules),
                     None)
            if f is None:
                continue
            out[f] = out.get(f, 0.0) + float(case.get("time") or 0)
    return {f: round(out[f], 1) for f in sorted(out)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("files")
    f.add_argument("--shard", type=int, required=True)
    f.add_argument("--of", type=int, default=SHARDS)
    s = sub.add_parser("show")
    s.add_argument("--of", type=int, default=SHARDS)
    c = sub.add_parser("check")
    c.add_argument("--of", type=int, default=SHARDS)
    d = sub.add_parser("durations")
    d.add_argument("junit", nargs="+", type=Path)
    d.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)

    files, durations = test_files(), load_durations()
    if a.cmd == "files":
        if not 1 <= a.shard <= a.of:
            ap.error(f"--shard must be between 1 and {a.of}")
        print("\n".join(assign(files, durations, a.of)[a.shard - 1]))
        return 0
    if a.cmd == "show":
        split = assign(files, durations, a.of)
        for i, (part, sec) in enumerate(zip(split, loads(split, durations)), 1):
            print(f"shard {i}/{a.of}: {len(part)} files, about {sec:.0f} s")
        return 0
    if a.cmd == "check":
        split = assign(files, durations, a.of)
        collected = collected_files()
        found = problems(split, collected)
        empty = sorted({f for part in split for f in part} - collected)
        print(f"{len(files)} test files in {a.of} shards; pytest collects tests from {len(collected)} of them")
        if empty:
            print(f"{len(empty)} file(s) with no collected test (given to a shard all the same): {', '.join(empty)}")
        for p in found:
            print(f"CI1: {p}")
        return 1 if found else 0
    if a.cmd == "durations":
        out = junit_durations(a.junit, files)
        if a.write:
            DURATIONS.write_text(json.dumps(out, indent=0, sort_keys=True) + "\n", encoding="utf-8")
            print(f"wrote {len(out)} files to {DURATIONS.relative_to(ROOT)}")
        else:
            print(json.dumps(out, sort_keys=True))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
