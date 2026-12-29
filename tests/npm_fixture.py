"""The pinned npm packages of a test fixture, installed by one process at a time.

Several test files use the same fixture folder, and pytest-xdist can run them in different workers. `npm ci` deletes
node_modules, then unpacks it, and a package's own package.json can be there before another package it needs. So the check and the
install are made under a file lock, and an install counts as finished only when a marker, written after `npm ci`
succeeded, holds the hash of the package-lock.json that was installed. The marker is inside node_modules, so whatever
deletes the packages deletes it too."""
from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

try:
    import fcntl
except ImportError:             # Windows: no lock; CI and its parallel workers run on Linux
    fcntl = None

MARKER = ".installed-from-lock"


def _hash(folder: Path) -> str:
    return hashlib.sha256((folder / "package-lock.json").read_bytes()).hexdigest()


@contextlib.contextmanager
def _locked(folder: Path):
    """One process at a time per folder. The lock file is in the temp directory, never in node_modules, and is left there:
    deleting it would let two processes lock two different files. The system releases the lock if a process dies."""
    name = hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:16]
    with open(Path(tempfile.gettempdir()) / f"krusgraph-npm-{name}.lock", "a", encoding="utf-8") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _npm_finished(folder: Path) -> bool:
    """True when npm's own node_modules/.package-lock.json lists what the lock file does. npm writes it last."""
    try:
        got = json.loads((folder / "node_modules" / ".package-lock.json").read_text(encoding="utf-8"))["packages"]
    except (OSError, ValueError, KeyError):
        return False
    want = json.loads((folder / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    return got == {k: v for k, v in want.items() if k}


def npm_ci(folder: Path, ready: Callable[[], bool], timeout: int, adopt: bool = False) -> subprocess.CompletedProcess | None:
    """None when the packages of `folder` are installed, and otherwise the `npm ci` that failed (return code 127: no npm).
    `ready` is the caller's own check of the result. A folder without the marker is installed again; with `adopt`, not when
    npm itself finished there (CI's own `npm ci` step before pytest), since other tests may be reading it."""
    marker = folder / "node_modules" / MARKER
    with _locked(folder):
        if marker.is_file() and marker.read_text(encoding="utf-8") == _hash(folder) and ready():
            return None
        if not (adopt and _npm_finished(folder) and ready()):
            npm = shutil.which("npm")
            if not npm:
                return subprocess.CompletedProcess(["npm", "ci"], 127, "", "npm is not installed")
            r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=folder, capture_output=True,
                               text=True, timeout=timeout)
            if r.returncode != 0 or not ready():
                return r
        marker.write_text(_hash(folder), encoding="utf-8")
        return None


def axe_core(folder: Path) -> subprocess.CompletedProcess | None:
    """npm_ci for tests/fixtures/a11y1_axe, whose one file is node_modules/axe-core/axe.min.js."""
    return npm_ci(folder, (folder / "node_modules" / "axe-core" / "axe.min.js").is_file, timeout=300, adopt=True)
