"""Shared test setup: no test reaches Fabric by accident."""
import ipaddress
import os
import socket
import threading
import traceback

import pytest

# SM4: modules that read the listing when they are imported see every tool (see _every_tool_listed below)
os.environ["KRUSGRAPH_ADVANCED_TOOLS"] = "1"


# ------------------------------------------------------------------ no network ---------------------------------------
# NET1: no test opens a socket to anything but this machine. A name other than localhost is not looked up and an address
# other than loopback is not connected to: the call raises OSError at once (as an unreachable host would), and the test
# that made it fails at teardown with the stack of the call, also when the code caught the error and went on (a read
# that "could not be read" passes as a note). Set once at import, so a module-scoped fixture (a browser walk's server)
# is covered too. A proxy variable would send every request to the proxy on 127.0.0.1, where the target cannot be seen,
# so they are removed: a client then connects to the host itself, which is refused here. Documentation addresses
# (RFC 3849, RFC 5737), which are never routed, are refused the same way without failing the test: a test of the
# fallback to the next address connects to one on purpose (test_client_registration).
for _k in [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy", "all_proxy", "ws_proxy", "wss_proxy")]:
    del os.environ[_k]

_DOCUMENTATION_NETS = tuple(ipaddress.ip_network(n) for n in ("2001:db8::/32", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"))
_LOCAL_NAMES = ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback")
_net_calls: list[str] = []
_real_getaddrinfo = socket.getaddrinfo
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


class NetworkBlocked(OSError):
    """A test tried to reach a host other than this machine (tests/conftest.py, NET1)."""


def _address(host) -> "ipaddress.IPv4Address | ipaddress.IPv6Address | None":
    try:
        return ipaddress.ip_address(str(host).split("%", 1)[0])
    except ValueError:
        return None


def _refuse(what: str, host, record: bool = True):
    if record:
        _net_calls.append(f"{what} {host!r} (thread {threading.current_thread().name})\n" + "".join(traceback.format_stack(limit=25)[:-2]))
    raise NetworkBlocked(f"tests reach no network: {what} {host!r} was refused (tests/conftest.py, NET1)")


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host is not None:
        name = host.decode() if isinstance(host, bytes) else str(host)
        ip = _address(name)
        if ip is None and name.lower().rstrip(".") not in _LOCAL_NAMES and not name.lower().rstrip(".").endswith(".localhost"):
            _refuse("looking up", name)
    return _real_getaddrinfo(host, *args, **kwargs)


def _check_address(address) -> None:
    if not isinstance(address, tuple) or not address:           # AF_UNIX paths and the like stay on this machine
        return
    ip = _address(address[0])
    if ip is None:                                              # a name: connect() looks it up through getaddrinfo
        _guarded_getaddrinfo(address[0], None)
        return
    if ip.is_loopback or ip.is_unspecified:
        return
    if any(ip.version == n.version and ip in n for n in _DOCUMENTATION_NETS):
        _refuse("connecting to", address[0], record=False)
    _refuse("connecting to", address[0])


def _guarded_connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _check_address(address)
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        _check_address(address)
    return _real_connect_ex(self, address)


socket.getaddrinfo = _guarded_getaddrinfo
socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex


@pytest.fixture(autouse=True)
def _no_network():
    """NET1: the test fails when it, a thread or a module-scoped fixture since the last test tried to reach the network."""
    _net_calls.clear()
    yield
    calls, _net_calls[:] = list(_net_calls), []
    assert not calls, "a test reached for the network (tests/conftest.py, NET1); fake the call:\n\n" + "\n".join(calls)


def pytest_configure(config):
    config.addinivalue_line("markers", "fabric_unreachable(*readers): the named Fabric readers fail as an unreachable "
                                       "Fabric would (tests/conftest.py, NET1)")


def _unreachable(*args, **kwargs):
    import requests
    raise requests.ConnectionError("Fabric is not reached in tests (tests/conftest.py, NET1)")


# NET1: readers that a tool calls in passing (what exists already, what to do next, a workspace's hint) and that some
# tests did not fake: each such read reached Fabric, failed (a proxy refusal in a sandbox, a 401 in CI) and was taken as
# "could not be read". A test marked fabric_unreachable("find_item_by_name", ...) gets that failure at once, without a
# socket, so its answer is the one it had. Not a default for every test: many tests fake these reads further down
# (requests.get, deploy.send) and need the real reader.
def _server_reader(attr):
    def unreachable(mp):
        from fabric_backend import server
        mp.setattr(server, attr, _unreachable)
    return unreachable


def _rayfin_preflight(mp):
    """rayfin_app.preflight reads the tenant setting with deploy.send: only that read fails."""
    import importlib
    from fabric_backend import rayfin_app
    deploy = importlib.import_module("fabric_backend.deploy")     # the module: the package also exports a function deploy
    real = rayfin_app.preflight

    def preflight(headers, scopes):
        with pytest.MonkeyPatch.context() as inner:
            inner.setattr(deploy, "send", _unreachable)
            return real(headers, scopes)
    mp.setattr(rayfin_app, "preflight", preflight)


_UNREACHABLE = {
    "find_item_by_name": _server_reader("find_item_by_name"),   # _live_model (create_semantic_model), query_graphql
    "workspace_items": _server_reader("_workspace_items"),      # _layers' pipeline lookup, lineage, _which_one
    "list_items": _server_reader("_list_items"),                # _next_after: what is built after a Create
    "workspace_hint": _server_reader("_workspace_hint"),        # the workspace step's hints
    "rayfin_preflight": _rayfin_preflight,                      # rayfin_connector's first check
}


@pytest.fixture(autouse=True)
def _fabric_unreachable(request, monkeypatch):
    marker = request.node.get_closest_marker("fabric_unreachable")
    if marker:
        for name in marker.args:
            _UNREACHABLE[name](monkeypatch)


LATE_THREAD_SECONDS = 60


@pytest.fixture(autouse=True)
def _no_thread_outlives_its_test(monkeypatch):
    """LFD9b: a read the server leaves to finish on its own (a caretaker report's section past the budget, AP3b; a
    workspace hint past HINT_BUDGET) goes on in its thread after the call answered. In a test run that thread called
    server._workspace_items about 4 s after its test, inside the next test on the same xdist worker, which had patched it
    (test_w4_tenant_followups: a foreign workspace in `seen`). Each test ends only when such threads have finished,
    still with its own test doubles (monkeypatch is undone after this fixture)."""
    yield
    from fabric_backend import guided_care, server
    import threading
    import time
    end = time.monotonic() + LATE_THREAD_SECONDS
    late = [t for t in threading.enumerate()
            if t is not threading.current_thread() and t.name.startswith((guided_care.CARE_THREADS, server.HINT_THREADS))]
    for t in late:
        t.join(max(0.0, end - time.monotonic()))
    still = [t.name for t in late if t.is_alive()]
    assert not still, f"threads still running {LATE_THREAD_SECONDS} s after the test: {still}"


@pytest.fixture(autouse=True)
def _no_existing_api_lookup(monkeypatch):
    """create_backend looks for an existing API of the same name before it writes. Tests that do not mock that
    lookup get "no such API", so they never call Fabric; tests of the guard mock it themselves."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_existing_api", lambda workspace, name, headers: None)


@pytest.fixture(autouse=True)
def _no_missing_reads(monkeypatch):
    """AUTO2: the start path's "What is missing?" reads the workspace list and the chosen source. Tests that do not fake
    those reads get "not read" (each row not verified), so they never call Fabric; tests of the block fake it themselves."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_missing_reads", lambda workspace, source, ctx: (None, None))


@pytest.fixture(autouse=True)
def _no_create_remembered():
    """n227: the hosted server remembers a create whose outcome it does not know and does not send the same definition
    again (server._RECENT). Tests share one process, so each starts and ends with nothing remembered."""
    from fabric_backend import server
    server._RECENT.clear()
    yield
    server._RECENT.clear()


def docs_all(client) -> str:
    """n86a: /docs is split into sub-pages; the whole docs text is all of them together."""
    from fabric_backend.pages import docs_pages
    return "".join(client.get(x["path"]).text for x in docs_pages())


@pytest.fixture(autouse=True)
def _no_onelake(monkeypatch):
    """CSN2: the hosted plan looks for CSN files in the lakehouse's Files (csn_onelake.py). No test reaches OneLake:
    the one network call answers 404 (no such folder), so the plan is made as before; tests of the reader fake it."""
    from fabric_backend import csn_onelake

    class _Missing:
        status_code = 404

    monkeypatch.setattr(csn_onelake, "_http_get", lambda url, **kw: _Missing())


@pytest.fixture(autouse=True)
def _no_flow_kept():
    """WB15: the guided path's shared state (flow_state.py) lives in memory; each test starts and ends with none."""
    from fabric_backend import flow_state
    flow_state.clear()
    yield
    flow_state.clear()


@pytest.fixture(autouse=True)
def _every_tool_listed(request, monkeypatch):
    """SM4: by default tools/list holds 16 tools (fabric_backend/tool_listing.py). The older tests judge every tool as
    a client lists it, so they run with KRUSGRAPH_ADVANCED_TOOLS=1; tests/test_sm4_* and the click-through of the
    guided path (tests/test_wb15_click_through.py) run with the default listing."""
    name = request.node.module.__name__.rsplit(".", 1)[-1] if request.node.module else ""
    if name.startswith("test_sm4_") or name == "test_wb15_click_through":
        monkeypatch.delenv("KRUSGRAPH_ADVANCED_TOOLS", raising=False)
    else:
        monkeypatch.setenv("KRUSGRAPH_ADVANCED_TOOLS", "1")


class _OneLakeMissing:
    status_code = 404
    content = b""

    def json(self):
        return {}


def _onelake_missing(method, url, headers=None, data=None, timeout=None):
    return _OneLakeMissing()


@pytest.fixture(autouse=True, scope="session")
def _no_lifecycle_onelake_anywhere():
    """LC2: the Lifecycle record (lifecycle.py) is read from and written to the lakehouse's Files through OneLake. No test
    reaches OneLake, also not a browser walk run by a module-scoped fixture before any test's own fixtures: the one
    network call answers 404 (no folder yet, nothing can be written), so the record is kept for the session, as when
    the permission is missing; tests of the record put an in-memory OneLake in its place."""
    from fabric_backend import lifecycle
    mp = pytest.MonkeyPatch()
    mp.setattr(lifecycle, "_send", _onelake_missing)
    yield
    mp.undo()


@pytest.fixture(autouse=True)
def _no_lifecycle_onelake(monkeypatch):
    """Each test starts and ends with no session record and with OneLake answering 404 (see above)."""
    from fabric_backend import lifecycle
    monkeypatch.setattr(lifecycle, "_send", _onelake_missing)
    lifecycle.clear()
    yield
    lifecycle.clear()
