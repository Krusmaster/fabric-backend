"""FX2: start a local server for a browser test, on a port this server really holds.

The browser tests' fixtures took a free port (bind to port 0, read it, close the socket), started
`python -m fabric_backend.server` on it and waited until /healthz answered. Under pytest-xdist another worker can take
the same port between the close and the server's own bind. The late server then fails to bind and exits (uvicorn: exit
code 3), but only after its imports and its application startup, and in the meantime /healthz on that port is answered
by the *other* worker's server, so the test ran against a server with other settings that stops when the other
worker's module ends. Here a server counts as started only when its own log says that uvicorn is running on the port,
and a server that lost the port is started again on another one.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
START_TIMEOUT = 90          # seconds: the imports and the application startup, with four workers on four CPUs
ATTEMPTS = 5


def _free_port() -> int:
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    return port


def start_server(env: dict, log: Path | None = None) -> tuple[subprocess.Popen, str]:
    """Start the server with `env` and return (process, base URL) once this process serves the port. The caller stops
    it (proc.terminate(); proc.wait()). The server's output goes to `log` (a temporary file when not given)."""
    if log is None:
        log = Path(tempfile.mkstemp(prefix="krusgraph-server-", suffix=".log")[1])
    for _ in range(ATTEMPTS):
        port = _free_port()
        with open(log, "w") as out:
            proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)],
                                    env=env, cwd=ROOT, stdout=out, stderr=out)
        running = f"Uvicorn running on http://127.0.0.1:{port} "
        end = time.monotonic() + START_TIMEOUT
        while time.monotonic() < end and proc.poll() is None and running not in log.read_text(errors="replace"):
            time.sleep(0.1)
        if proc.poll() is None and running in log.read_text(errors="replace"):
            base = f"http://127.0.0.1:{port}"
            urllib.request.urlopen(base + "/healthz", timeout=10).read()
            return proc, base
        if proc.poll() is None:                                         # neither running nor gone: give up
            proc.terminate(); proc.wait(timeout=10)
            break
        if "address already in use" not in log.read_text(errors="replace"):
            break                                                       # it failed for another reason: say which
    pytest.fail("server did not start:\n" + log.read_text(errors="replace")[-3000:])
