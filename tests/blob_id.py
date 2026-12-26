"""Round SKIP1 (26 December 2026): compare a file with what a commit held, without that commit.

A test that reads an old commit with `git show` only runs where the clone holds the commit. CI's checkout is shallow
(one commit), sparse and partial, so such a test was skipped there, or ran only because git fetched the commit from
the remote in the middle of the test. Git names a file's content by a blob id; a test records the id the old commit
gave the file (`git rev-parse <commit>:<path>` prints it) and compares it with the id of the bytes it has. That needs
no history and no network.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path


def blob_id(data: bytes) -> str:
    """The id git gives this content as a blob (SHA-1 of "blob <length>", a NUL byte and the bytes). Line ends are
    read as LF first, as git stores a text file, so a checkout that writes CRLF gives the same id."""
    data = data.replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def blob_id_in_history(root: Path, commit: str, path: str) -> str | None:
    """The blob id `commit` gives `path`, read from this clone's own objects; None where git, the clone or the commit
    is missing. Never fetches: a shallow clone answers None without asking git for the commit, and a lazy fetch is
    turned off for the one call."""
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}

    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=30, env=env)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    if git("rev-parse", "--is-shallow-repository") != "false":
        return None
    return git("rev-parse", "--verify", "--quiet", f"{commit}:{path}")
