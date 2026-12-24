"""NET1 (21 December 2026): no test reaches the network. The guard in tests/conftest.py refuses a socket to another
host and fails the test that opened it; tests/no_network_preload.js gives every Chromium a Playwright script launches
no way to resolve a host but localhost. These tests check both without sending a packet anywhere."""
import os
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import pytest
import requests

import conftest

ROOT = Path(__file__).resolve().parents[1]


def _forget_attempts():
    with conftest._NET_LOCK:
        n = len(conftest._NET["attempts"])
        conftest._NET["attempts"].clear()
    return n


def test_a_socket_to_another_host_is_refused_before_it_is_opened_and_remembered():
    with pytest.raises(OSError, match="NET1: tests do not reach the network"):
        socket.create_connection(("8.8.8.8", 53), timeout=1)
    with pytest.raises(socket.gaierror):
        socket.getaddrinfo("api.fabric.microsoft.com", 443)
    with pytest.raises(requests.exceptions.ConnectionError):       # as Fabric's REST calls fail: no answer at all
        requests.get("https://api.fabric.microsoft.com/v1/workspaces", timeout=1)
    assert _forget_attempts() >= 3                                 # else _no_network would fail this test


def test_this_machine_and_documentation_addresses_are_not_the_network():
    for host in ("127.0.0.1", "::1", "localhost", "0.0.0.0", "::ffff:127.0.0.1", "2001:db8::1", "192.0.2.7", "app.localhost"):
        assert conftest._this_machine(host), host
    for host in ("api.fabric.microsoft.com", "8.8.8.8", "10.9.9.9", "2606:4700::1111", "www.youtube-nocookie.com"):
        assert not conftest._this_machine(host), host


def test_a_local_server_still_answers():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    threading.Thread(target=lambda: server.accept()[0].sendall(b"ok"), daemon=True).start()
    with socket.create_connection(server.getsockname(), timeout=5) as c:
        assert c.recv(2) == b"ok"
    server.close()


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_every_chromium_a_playwright_script_launches_gets_the_offline_switches():
    assert "no_network_preload.js" in os.environ["NODE_OPTIONS"]
    probe = ("let pw; try { pw = require('playwright'); } catch (e) { console.log('no playwright'); process.exit(0); }"
             "console.log(pw.chromium.__krusgraphOffline === true ? 'offline' : 'online');"
             "console.log(JSON.stringify(require(process.argv[1]).SWITCHES));")
    out = subprocess.run(["node", "-e", probe, str(ROOT / "tests" / "no_network_preload.js")], cwd=ROOT,
                         capture_output=True, text=True, timeout=60)
    if out.stdout.startswith("no playwright"):
        pytest.skip("Playwright is not installed")
    lines = out.stdout.split("\n")
    assert lines[0] == "offline", out.stdout + out.stderr
    assert "--no-proxy-server" in lines[1] and "MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1" in lines[1]
