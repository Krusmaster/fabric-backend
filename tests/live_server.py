"""FLAKE1: the site served on 127.0.0.1 for a browser test, started and stopped so that tests running side by side
(pytest -n auto) cannot trip over each other.

The browser tests used to pick a port by binding port 0, closing the socket and starting the server on that number,
then poll /healthz 60 or 80 times and stop the server with terminate() and wait(timeout=10). Under parallel load that
fails three ways:
  - the port is free only until the socket is closed: another worker can take it in between, and then either our
    server cannot bind (and the poll times out) or /healthz answers from someone else's server;
  - a fixed number of polls is a fixed time: a worker that imports the server slowly under load "did not start";
  - a server that does not stop within ten seconds raised TimeoutExpired in the finally block and left the process.

Here the test binds the listening socket itself and hands it to the server process (the socket stays ours from bind
to the end, so no other process can take the port); readiness is a condition (/healthz answers, or the process has
exited, which fails at once with its output) with a generous deadline; and the stop is terminate, wait, then kill.

The child runs the same app as `python -m fabric_backend.server --host 127.0.0.1` (server.build_app("127.0.0.1")
under uvicorn with the same proxy settings); only the listening socket comes from the parent.

FLAKE2: every browser test that started `python -m fabric_backend.server` on a bound-and-closed port uses live_server
now. `site=False` leaves out SITE_ENV (a test that sets only its own variables); `access_log` keeps uvicorn's access
lines, in that file (a test that counts the requests the server saw). ThreadServer is the same for a test that serves
an app object in its own process (monkeypatched doubles, an in-memory Fabric): the socket is bound before the server
starts and handed to it, the start is waited for (or fails with why), and the stop is waited for.
"""
from __future__ import annotations

import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SITE_ENV = {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
            "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only"}

_CHILD = """
import socket, sys
import uvicorn
from fabric_backend import server
sock = socket.socket(fileno=int(sys.argv[1]))
access = sys.argv[2] == "1"
config = uvicorn.Config(server.build_app("127.0.0.1"), proxy_headers=True, forwarded_allow_ips="*", access_log=access,
                        log_level="info" if access else "warning", timeout_graceful_shutdown=5)
uvicorn.Server(config).run(sockets=[sock])
"""


def _tail(path: str, n: int = 3000) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[-n:]
    except OSError:
        return ""


@contextlib.contextmanager
def live_server(env: dict | None = None, start_within: float = 180.0, site: bool = True, access_log: str | os.PathLike | None = None):
    """Yield the base URL of the site served on a port this test holds; stop the server afterwards, always. `env` is added
    to SITE_ENV (to nothing but os.environ with site=False); with `access_log` the server's output, its access lines
    included, goes to that file and the file is kept."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    sock.set_inheritable(True)
    port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    if access_log is None:
        fd, log = tempfile.mkstemp(prefix="live-server-", suffix=".log")
    else:
        log = os.fspath(access_log)
        fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    proc = None
    try:
        with os.fdopen(fd, "wb") as out:
            proc = subprocess.Popen([sys.executable, "-c", _CHILD, str(sock.fileno()), "1" if access_log is not None else "0"],
                                    env=os.environ | (SITE_ENV if site else {}) | (env or {}),
                                    cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, pass_fds=(sock.fileno(),))
        # the child has its own copy of the socket now; the kernel keeps queuing connections on it meanwhile, so the
        # first /healthz simply waits for the server to accept
        deadline = time.monotonic() + start_within
        while True:
            if proc.poll() is not None:
                raise RuntimeError(f"the server exited with {proc.returncode} before it answered:\n{_tail(log)}")
            try:
                with urllib.request.urlopen(base + "/healthz", timeout=5) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError(f"the server did not answer /healthz within {start_within:.0f} s:\n{_tail(log)}")
            time.sleep(0.2)
        yield base
    finally:
        sock.close()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=15)
        if access_log is None:
            with contextlib.suppress(OSError):
                os.unlink(log)


class ThreadServer:
    """Serve an ASGI app object of this process in a thread, on a socket bound here and handed to uvicorn, so the port is
    this test's from bind to stop. `start()` returns the port once uvicorn says it has started, and fails at once with
    uvicorn's own error if it stopped before that; `stop()` asks it to stop and waits for the thread. Also a context
    manager (`with ThreadServer(app) as port:`). Keyword arguments go to uvicorn.Config (host and port are this class's)."""

    def __init__(self, app, start_within: float = 60.0, **config) -> None:
        import uvicorn
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(128)
        self.port = self.sock.getsockname()[1]
        self.start_within = start_within
        self.server = uvicorn.Server(uvicorn.Config(app, **({"log_level": "warning", "timeout_graceful_shutdown": 5} | config)))
        self.failed: list[BaseException] = []
        self.thread = threading.Thread(target=self._serve, name=f"thread-server-{self.port}", daemon=True)

    def _serve(self) -> None:
        try:
            self.server.run(sockets=[self.sock])
        except BaseException as e:            # uvicorn ends a failed start with SystemExit: keep it to say why
            self.failed.append(e)

    def start(self) -> int:
        self.thread.start()
        deadline = time.monotonic() + self.start_within
        while not self.server.started:
            if self.failed or not self.thread.is_alive():
                self.stop()
                why = repr(self.failed[0]) if self.failed else "no error"
                raise RuntimeError(f"the server on port {self.port} stopped before it started: {why}")
            if time.monotonic() > deadline:
                self.stop()
                raise RuntimeError(f"the server on port {self.port} did not start within {self.start_within:.0f} s")
            time.sleep(0.05)
        return self.port

    def stop(self) -> None:
        self.server.should_exit = True
        if self.thread.is_alive():
            self.thread.join(timeout=30)
        self.sock.close()

    def __enter__(self) -> int:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
