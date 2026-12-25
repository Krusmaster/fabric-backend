"""Round REG1 (24 December 2026): the address the MCP Server Card at /mcp/server-card lists.

server.json, the entry for the MCP Registry (registry.modelcontextprotocol.io), has named
https://krusgraph.com/mcp/connect since round SE1
(29 November 2026): the address where MCP clients other than Claude register themselves and sign in
(registration.py). The server card has kept listing /mcp, so a client that reads the card is sent to an address where
it cannot register. With the operator switch KRUSGRAPH_CARD_CONNECT_URL=1, and only while client registration is in
effect (/mcp/connect exists then), the card lists /mcp/connect, the same address as server.json.

Off by default; off, the card is byte for byte as before. /mcp keeps working for the Claude connectors that use it;
/mcp/read (round MCPRO1) is meant for agents a customer builds and is not listed in the card or in server.json.
"""
from __future__ import annotations

import os

SWITCH = "KRUSGRAPH_CARD_CONNECT_URL"
_ON = {"1", "true", "yes", "on"}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


def card_url(v: dict, environ=None) -> str:
    """The remote URL for the server card, from the page variables of pages._vars()."""
    if on(environ) and v.get("CLIENT_REGISTRATION"):
        return v["CONNECT_URL"]
    return v["MCP_URL"]
