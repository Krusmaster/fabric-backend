"""Round SELFHOST5 (27 December 2026): in single-tenant and self-hosted mode the server does not start without the whole
Entra sign-in, and names what is missing (fabric_backend/self_host.py). No network; every value is invented.

The start tests run a fresh Python process, because the server reads its sign-in when the module loads.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import self_host

ROOT = Path(__file__).resolve().parents[1]
TENANT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
SIGN_IN = {"MCP_PUBLIC_URL": "https://mcp.example.com/mcp", "ENTRA_CLIENT_ID": "11111111-2222-3333-4444-555555555555",
           "ENTRA_CLIENT_SECRET": "entra-value-zq1"}
VAULT = {"ENTRA_CLIENT_SECRET_KEYVAULT_URI": "https://alpha-vault-zq2.vault.azure.net/secrets/entra"}
PRINCIPAL = {"FABRIC_TENANT_ID": "tenant-value-zq3", "FABRIC_CLIENT_ID": "client-value-zq4", "FABRIC_CLIENT_SECRET": "secret-value-zq5"}
SELF_HOSTED = {"KRUSGRAPH_SELF_HOSTED": "1"}
SINGLE = {"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": TENANT}
MODES = [SELF_HOSTED, SINGLE, {**SELF_HOSTED, **SINGLE}]
SECRET_NAME = "ENTRA_CLIENT_SECRET (or ENTRA_CLIENT_SECRET_KEYVAULT_URI)"
SHOWN = {"MCP_PUBLIC_URL": "MCP_PUBLIC_URL", "ENTRA_CLIENT_ID": "ENTRA_CLIENT_ID", "ENTRA_CLIENT_SECRET": SECRET_NAME}
VALUES = [*SIGN_IN.values(), *VAULT.values(), *PRINCIPAL.values()]

BUILD = """
from fabric_backend import server
server.build_app()
print("STARTED", "entra" if server.auth.entra else "bearer-or-service-principal")
"""
# --stdio through main(), with the transport replaced; then the token a tool call without a bearer would use
STDIO = """
import sys
from fabric_backend import server
server.mcp.run = lambda transport: print("RUN", transport)
sys.argv = ["fabric-backend-server", "--stdio"]
server.main()
server.auth._client_credentials = lambda scope: "principal"
print("TOKEN", server.auth.fabric(None))
"""


def start(env: dict, code: str = BUILD):
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("KRUSGRAPH_", "ENTRA_", "FABRIC_", "MCP_", "AZURE_"))}
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**clean, "PYTHONPATH": str(ROOT), **env},
                          capture_output=True, text=True, timeout=120)


def refused(env: dict) -> str:
    """The check's error, after asserting that it stops and that neither it nor the log line carries a value."""
    out = io.StringIO()
    with pytest.raises(ValueError, match="self-hosting configuration") as e:
        self_host.check(env, out)
    assert json.loads(out.getvalue())["ok"] is False
    for value in VALUES:
        assert value not in str(e.value) and value not in out.getvalue()
    return str(e.value)


def named(message: str) -> list[str]:
    return message.split("missing or empty: ")[1].split("; ")[0].split(", ")


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("blank", [None, "", "  ", "\t\n"])
@pytest.mark.parametrize("name", list(SIGN_IN))
def test_each_missing_setting_alone_is_named(mode, blank, name):
    env = {**mode, **SIGN_IN, **PRINCIPAL}
    del env[name]
    if blank is not None:
        env[name] = blank
    assert named(refused(env)) == [SHOWN[name]]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("name", list(SIGN_IN))
def test_one_setting_alone_names_the_other_two(mode, name):
    assert named(refused({**mode, name: SIGN_IN[name]})) == [SHOWN[n] for n in SIGN_IN if n != name]


@pytest.mark.parametrize("mode", MODES)
def test_none_of_them_names_all_and_a_service_principal_does_not_help(mode):
    assert named(refused({**mode, **PRINCIPAL})) == list(SHOWN.values())
    assert named(refused({**mode, "ENTRA_CLIENT_SECRET_KEYVAULT_URI": " "})) == list(SHOWN.values())


def test_the_message_names_the_modes_that_are_on():
    assert "KRUSGRAPH_SELF_HOSTED=1 needs Entra" in refused(SELF_HOSTED)
    assert "KRUSGRAPH_TENANT_MODE=single needs Entra" in refused(SINGLE)
    assert "KRUSGRAPH_TENANT_MODE=single with KRUSGRAPH_SELF_HOSTED=1 needs Entra" in refused({**SELF_HOSTED, **SINGLE})


@pytest.mark.parametrize("mode", MODES)
def test_the_whole_sign_in_passes_with_a_secret_or_key_vault(mode):
    vault = {k: v for k, v in SIGN_IN.items() if k != "ENTRA_CLIENT_SECRET"} | VAULT
    for sign_in in (SIGN_IN, vault, {**SIGN_IN, **PRINCIPAL}):
        assert self_host.check({**mode, **sign_in}, io.StringIO())["ok"] is True


@pytest.mark.parametrize("env", [{}, PRINCIPAL, SIGN_IN, {"KRUSGRAPH_SELF_HOSTED": "0"}, {"KRUSGRAPH_SELF_HOSTED": ""},
                                 {"KRUSGRAPH_TENANT_MODE": "multi", **PRINCIPAL}])
def test_modes_off_nothing_is_required(env):
    assert self_host.missing_sign_in(env) == [] and self_host.problems(env) == []


def test_reading_the_sign_in_is_unchanged_with_the_modes_off(monkeypatch):
    for name in (*SELF_HOSTED, *SINGLE):
        monkeypatch.delenv(name, raising=False)
    answer, error = object(), ValueError("its own words")
    assert self_host.read_sign_in(lambda: answer) is answer

    def fail():
        raise error
    with pytest.raises(ValueError) as e:
        self_host.read_sign_in(fail)
    assert e.value is error


def test_another_error_in_a_complete_sign_in_keeps_its_own_words():
    r = start({**SELF_HOSTED, **SIGN_IN, "MCP_PUBLIC_URL": "http://mcp.example.com/mcp"})
    assert r.returncode != 0 and "MCP_PUBLIC_URL must be an HTTPS URL" in r.stderr


# ------------------------------------------------------------------ the real start ------------------------------------

@pytest.mark.parametrize("env,names", [
    ({**SELF_HOSTED, **PRINCIPAL}, list(SHOWN.values())),                                          # build_app's check
    ({**SINGLE, **PRINCIPAL, "ENTRA_CLIENT_ID": SIGN_IN["ENTRA_CLIENT_ID"]}, ["MCP_PUBLIC_URL", SECRET_NAME]),  # at load
    ({**SELF_HOSTED, **PRINCIPAL, **SIGN_IN, "ENTRA_CLIENT_SECRET": " "}, [SECRET_NAME]),
])
def test_the_server_process_does_not_start(env, names):
    r = start(env)
    assert r.returncode != 0 and "STARTED" not in r.stdout
    last = r.stderr.strip().splitlines()[-1]
    assert last.startswith("ValueError: self-hosting configuration: ") and named(last) == names
    for value in VALUES:
        assert value not in r.stdout + r.stderr


@pytest.mark.parametrize("env,auth", [
    ({**SELF_HOSTED, **SINGLE, **SIGN_IN}, "entra"),
    (PRINCIPAL, "bearer-or-service-principal"),                                   # the README's docker run, CI, development
    ({**SIGN_IN, "ENTRA_REQUIRED": "true"}, "entra"),                              # what the deploy script sets
])
def test_the_server_process_starts(env, auth):
    r = start(env)
    assert r.returncode == 0, r.stderr[-800:]
    assert f"STARTED {auth}" in r.stdout
    assert ('"event":"modes"' in r.stdout) == ("KRUSGRAPH_SELF_HOSTED" in env)     # modes off: no new line in the log


def test_partial_sign_in_with_the_modes_off_keeps_todays_error():
    r = start({"ENTRA_CLIENT_ID": SIGN_IN["ENTRA_CLIENT_ID"]})
    assert r.stderr.strip().splitlines()[-1] == ("ValueError: Entra sign-in requires MCP_PUBLIC_URL, ENTRA_CLIENT_ID and "
                                                 "ENTRA_CLIENT_SECRET (or ENTRA_CLIENT_SECRET_KEYVAULT_URI)")


@pytest.mark.parametrize("mode", [{}, SELF_HOSTED])
def test_local_stdio_still_uses_the_service_principal(mode):
    r = start({**mode, **PRINCIPAL}, STDIO)
    assert r.returncode == 0, r.stderr[-800:]
    assert "RUN stdio" in r.stdout and "TOKEN principal" in r.stdout and '"event":"modes"' not in r.stdout
