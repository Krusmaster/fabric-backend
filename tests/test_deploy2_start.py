"""2026-12-24, round DEPLOY2: the server starts with the switches production runs with.

Since MCPRO1 (#528) every automatic deploy failed: the new revision never answered /healthz. build_app() raised
TypeError at start when KRUSGRAPH_MCP_APPS=1, because read_address.make passed the low-level server's advertised
{identifier: settings} map as MCPServer(extensions=...), which takes Extension objects. The suite runs with the switch
off, so nothing caught it. The switch is read once, at import, so these start a fresh interpreter. Dummy values only;
nothing here calls Entra or Fabric."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

ROOT = Path(__file__).resolve().parents[1]

# The switches the deploy log prints for production (auth entra, mcp_apps, workload, marketplace sign-in), dummy values
PRODUCTION = {
    "MCP_PUBLIC_URL": "https://example.invalid/mcp", "ENTRA_CLIENT_ID": "11111111-1111-1111-1111-111111111111",
    "ENTRA_CLIENT_SECRET": "dummy", "ENTRA_REQUIRED": "true", "PRODUCT_NAME": "Krusgraph",
    "CONTACT_EMAIL": "hello@example.invalid", "KRUSGRAPH_BUILD": "src-test", "KRUSGRAPH_MCP_APPS": "1",
    "KRUSGRAPH_ACCESS_LOG": "0", "KRUSGRAPH_LOG_RETENTION_DAYS": "30",
    "KRUSGRAPH_WORKLOAD_CLIENT_ID": "22222222-2222-2222-2222-222222222222", "KRUSGRAPH_WORKLOAD_CLIENT_SECRET": "dummy",
    "KRUSGRAPH_WORKLOAD_APP_ID_URI": "https://example.invalid/workload/workload/Org.Krusgraph",
    "KRUSGRAPH_WORKLOAD_HOST": "workload.example.invalid",
}

SCRIPT = r"""
import json
from starlette.testclient import TestClient
from fabric_backend import read_address, server
out = {}
with TestClient(server.build_app()) as c:                      # build_app() is what main() hands to uvicorn
    out["healthz"] = c.get("/healthz").json()
    out["read_401"] = c.post(read_address.PATH, json={}).status_code
out["/mcp"] = dict(server.mcp._lowlevel_server.extensions)
out["/mcp/read"] = dict(read_address.make(server.mcp)._lowlevel_server.extensions)
print("RESULT " + json.dumps(out))
"""


def _start(extra: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("KRUSGRAPH_", "ENTRA_", "MCP_PUBLIC"))}
    env.update(extra)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    p = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-4000:]
    line = next(ln for ln in p.stdout.splitlines() if ln.startswith("RESULT "))
    return json.loads(line[7:])


def test_starts_with_production_switches():
    out = _start(PRODUCTION)
    assert out["healthz"]["ok"] is True and out["healthz"]["auth"] == "entra" and out["healthz"]["build"] == "src-test"
    assert out["read_401"] == 401                                     # /mcp/read is behind the sign-in of /mcp
    # /mcp/read advertises the same extensions as /mcp (the MCP Apps card), as MCPRO1 meant
    assert "io.modelcontextprotocol/ui" in out["/mcp"]
    assert out["/mcp/read"] == out["/mcp"]


def test_starts_with_mcp_apps_off():
    out = _start({k: v for k, v in PRODUCTION.items() if k != "KRUSGRAPH_MCP_APPS"})
    assert out["healthz"]["ok"] is True
    assert out["/mcp"] == {} and out["/mcp/read"] == {}
