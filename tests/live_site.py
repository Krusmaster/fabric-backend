"""n244: a local server for one browser test, safe next to other xdist workers.

Each browser test module used to start `python -m fabric_backend.server` on a port it had asked the system for and
released again, then wait until /healthz answered. Under `pytest -n 4` another worker can be given the same port in
between: this server then fails to bind and exits (its output went to /dev/null), while /healthz answers from the other
worker's server, so the test ran against a server that could stop under it. Here the server gets a token of its own
(KRUSGRAPH_BUILD, which /healthz echoes and nothing else reads); the test starts only when its own server answers with
it, and a server that exited fails the test at once with its output.
"""
from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE_ENV = {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
            "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def serve(extra_env: dict | None = None, attempts: int = 3, wait_s: float = 30.0):
    """Start the server and yield its base URL once it answers /healthz with its own token."""
    problems = []
    for _ in range(attempts):
        token = f"test-{uuid.uuid4().hex}"
        port = _free_port()
        env = os.environ | SITE_ENV | (extra_env or {}) | {"KRUSGRAPH_BUILD": token}
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)],
                                    env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            base = f"http://127.0.0.1:{port}"
            try:
                end = time.monotonic() + wait_s
                ours = False
                while proc.poll() is None and time.monotonic() < end:
                    try:
                        with urllib.request.urlopen(base + "/healthz", timeout=1) as r:
                            ours = json.load(r).get("build") == token
                    except Exception:
                        pass
                    if ours:
                        break
                    time.sleep(0.1)
                if ours:
                    yield base
                    return
                log.seek(0)
                problems.append(f"port {port}: " + ("exited" if proc.poll() is not None else "no answer from this server")
                                + ": " + log.read().decode(errors="replace")[-1500:])
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
    raise RuntimeError("the test server did not start:\n" + "\n".join(problems))
