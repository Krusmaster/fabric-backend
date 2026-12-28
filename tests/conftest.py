"""Shared test setup: no test reaches Fabric by accident, and no test reaches the network at all (NET1)."""
import http.client
import ipaddress
import os
import socket
import threading
import traceback
from pathlib import Path

import pytest

import default_switches                    # SWALL2: read before anything below changes the environment

# SM4: modules that read the listing when they are imported see every tool (see _every_tool_listed below)
os.environ["KRUSGRAPH_ADVANCED_TOOLS"] = "1"

# NET1: no test reaches the network. Combined runs in a sandbox had requests to api.fabric.microsoft.com refused by its
# proxy (reads a test's doubles did not cover), and Chromium in the browser tests asked for android.clients.google.com
# and www.youtube-nocookie.com. In the test process every socket to a host other than this machine is refused here
# and fails the test that opened it (_no_network below), unless the test is marked @pytest.mark.network (none is).
# Node and Chromium are other processes, which this cannot see: every node process the tests start loads
# tests/no_network_preload.js, which gives each Chromium Playwright launches no way to resolve a host but localhost.
_PRELOAD = Path(__file__).with_name("no_network_preload.js")
os.environ["NODE_OPTIONS"] = " ".join(x for x in (os.environ.get("NODE_OPTIONS", ""), f'--require "{_PRELOAD}"') if x)

# Addresses reserved for documentation (RFC 3849, RFC 5737) are never routed; a test may use one as an address that does
# not answer (tests/test_client_registration.py tries 2001:db8::1 first, then 127.0.0.1).
_DOCUMENTATION = [ipaddress.ip_network(n) for n in ("2001:db8::/32", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
_NET = {"allowed": False, "attempts": []}
_NET_LOCK = threading.Lock()


def _this_machine(host) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    host = str(host).strip("[]").split("%")[0]
    if host.lower() in ("", "localhost", "localhost.localdomain") or host.lower().endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_loopback or ip.is_unspecified or any(ip in n for n in _DOCUMENTATION)


def _refuse(host, port, how, error=OSError):
    """Remember the attempt for the test's report, then refuse it the way a closed network would."""
    if _NET["allowed"]:
        return
    frames = traceback.extract_stack()[:-2]
    ours = [f for f in frames if f"{os.sep}fabric_backend{os.sep}" in f.filename or f"{os.sep}tests{os.sep}" in f.filename]
    where = "".join(traceback.format_list(ours[-8:] or frames[-8:]))
    with _NET_LOCK:
        _NET["attempts"].append(f"{how} {host}:{port}\n{where}")
    raise error(f"NET1: tests do not reach the network ({how} {host}:{port}); fake this call in the test, "
                "see tests/conftest.py (_no_network)")


_socket_connect, _socket_connect_ex, _getaddrinfo = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
_set_tunnel = http.client.HTTPConnection.set_tunnel


def _guarded_connect(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and not _this_machine(address[0]):
        _refuse(address[0], address[1], "connect to")
    return _socket_connect(self, address)


def _guarded_connect_ex(self, address):
    if self.family in (socket.AF_INET, socket.AF_INET6) and not _this_machine(address[0]):
        _refuse(address[0], address[1], "connect to")
    return _socket_connect_ex(self, address)


def _guarded_getaddrinfo(host, port, *args, **kwargs):
    if not _this_machine(host) and host != socket.gethostname():
        _refuse(host, port, "name lookup of", lambda m: socket.gaierror(socket.EAI_NONAME, m))
    return _getaddrinfo(host, port, *args, **kwargs)


def _guarded_set_tunnel(self, host, port=None, *args, **kwargs):
    """Behind an HTTPS proxy on this machine the socket goes to the proxy; the host asked for is the tunnel's."""
    if not _this_machine(host):
        _refuse(host, port, "proxy tunnel to")
    return _set_tunnel(self, host, port, *args, **kwargs)


socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = _guarded_connect, _guarded_connect_ex, _guarded_getaddrinfo
http.client.HTTPConnection.set_tunnel = _guarded_set_tunnel


def pytest_configure(config):
    config.addinivalue_line("markers", "network: the test may reach hosts other than this machine (NET1; no test needs it)")
    config.addinivalue_line("markers", "default_switches(*names): the test is about Krusgraph with the operator switches off "
                                       "(the ones named, or all); with a switch on it runs in a child process without them "
                                       "(tests/default_switches.py)")
    config.pluginmanager.register(default_switches.Reports(config), "krusgraph-default-switches")


@pytest.fixture(autouse=True)
def _no_network(request):
    """NET1: a test that tried to reach another host fails, with the host and where the attempt was made, also when the
    code under test caught the refusal and answered anyway (most reads say "could not be read" and go on)."""
    with _NET_LOCK:
        _NET["attempts"].clear()
    _NET["allowed"] = request.node.get_closest_marker("network") is not None
    yield
    _NET["allowed"] = False
    with _NET_LOCK:
        attempts, _NET["attempts"] = list(_NET["attempts"]), []
    if attempts:
        pytest.fail(f"NET1: this test tried to reach the network {len(attempts)} time(s); fake the call (or mark the test "
                    f"@pytest.mark.network and say why). First attempt: {attempts[0]}", pytrace=False)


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
def _no_table_gap(monkeypatch):
    """TBL1: a lakehouse's read compares its tables with Fabric's own list (List Tables) and OneLake's Tables/ folder.
    Tests that do not fake that comparison get none (nothing said), so they never call Fabric; tests of it
    (tests/test_tbl1_table_gap.py) put the real one back with their own doubles."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_table_gap_of", lambda *a, **k: None)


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


# TESTSPEED1: many tests read every docs page (about 120 requests) to look for one sentence, each with the same settings.
# OnceClient answers a GET it has answered before, for the same address, the same arguments and the same environment
# variables (those the app was built with and those of the request), with the answer it got then. It is only for tests
# that change nothing but environment variables before they read: a test that swaps a function or a module's value
# (monkeypatch.setattr) keeps the plain client, and so does a test of anything a request changes. The answers are read,
# never changed.
_ONCE: dict[tuple, object] = {}
_ONCE_MOST = 6000                       # answers kept in one test process; past it the store starts again


def _settings() -> tuple:
    """Every environment variable as it is now, but pytest's own note of which test is running."""
    return tuple(sorted((k, v) for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"))


class OnceClient:
    """A test client whose GETs are made once per address, arguments and settings (see above); make it right after the
    app is built, with the settings the app was built with still in place. Everything else goes to the client itself."""

    def __init__(self, client):
        self.client, self._built = client, _settings()

    def get(self, path, **kw):
        key = (self._built, _settings(), path, repr(sorted(kw.items())))
        if key not in _ONCE:
            if len(_ONCE) >= _ONCE_MOST:
                _ONCE.clear()
            _ONCE[key] = self.client.get(path, **kw)
        return _ONCE[key]

    def __getattr__(self, name):
        return getattr(self.client, name)


@pytest.fixture(autouse=True)
def _no_onelake(monkeypatch):
    """CSN2: the hosted plan looks for CSN files in the lakehouse's Files (csn_onelake.py). No test reaches OneLake:
    the one network call answers 404 (no such folder), so the plan is made as before; tests of the reader fake it."""
    from fabric_backend import csn_onelake

    class _Missing:
        status_code = 404

    monkeypatch.setattr(csn_onelake, "_http_get", lambda url, **kw: _Missing())


@pytest.fixture(autouse=True, scope="module")
def _no_registration_kept():
    """SWALL3: registration.py remembers that an app was built without the settings client registration needs. With
    KRUSGRAPH_CLIENT_REGISTRATION on for the whole run, the next file's pages then read as with registration off."""
    import sys
    reg = sys.modules.get("fabric_backend.registration")
    if reg is not None:
        reg.set_installed(None)
    yield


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


class FabricNotReached(ConnectionError):
    """NET1: what a read the test does not fake answers: Fabric could not be reached."""


def _fabric_not_reached(*args, **kwargs):
    raise FabricNotReached("NET1: tests do not reach Fabric")


@pytest.fixture
def no_live_model(monkeypatch):
    """NET1: create_semantic_model reads the model of the same name in the workspace (_live_model, SD1). Tests whose
    doubles were written before that read sent it to api.fabric.microsoft.com, where it failed (401 with the test's
    token, or refused by a proxy) and the model counted as "the items could not be listed". Here it fails the same way,
    without the network."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_live_model", lambda workspace_id, name, headers: {
        "item": None, "parts": None, "listed": False, "error": FabricNotReached("NET1: tests do not reach Fabric")})


@pytest.fixture
def no_workspace_items(monkeypatch):
    """NET1: the semantic model's layers (_layers: is there a pipeline of this source?) and lineage read every item in
    the workspace (_workspace_items). For tests that do not fake that list, the read fails as it did when it went to
    Fabric, so the default schemas are used and that is said."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_workspace_items", _fabric_not_reached)


@pytest.fixture
def no_item_list(monkeypatch):
    """NET1: after a Create that succeeded, the answer's next steps list what the workspace already has (_list_items,
    n229). For tests that do not fake that list, it cannot be read, as when it went to Fabric: the item just created is
    the one counted as built."""
    from fabric_backend import server
    monkeypatch.setattr(server, "_list_items", _fabric_not_reached)


@pytest.fixture
def no_tenant_settings(monkeypatch):
    """NET1: rayfin_connector first reads the tenant setting "Enable Fabric App Items (preview)" (rayfin_app.preflight,
    an admin-only read). For tests that do not fake it, the setting is not known, as when that read failed in Fabric."""
    from fabric_backend import rayfin_app
    monkeypatch.setattr(rayfin_app, "preflight", lambda headers, scopes: {
        "status": "unknown", "setting": rayfin_app.SETTING_TITLE, "reason": "FabricNotReached"})
