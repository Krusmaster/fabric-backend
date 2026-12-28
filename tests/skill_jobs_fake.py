"""SKILLS1: the hosted server's tools over the synthetic demos, offline, for the tests of the job skills in
plugin/krusgraph. It is change_demo.offline (an in-memory Fabric, the rows in SQLite) with another demo's tables behind
it: "shop" (seed.py), "sap" (sap_demo.py) or "multi" (multi_system_demo.py, four systems in one lakehouse). A changed
shop can be passed as `schema`, for "what changed since last time"."""
from __future__ import annotations

import contextlib
import json

from fabric_backend import change_demo, demo, multi_schema, multi_system_demo, sap_demo, seed, server

SCHEMAS = {"shop": "shop", "sap": "sap", "multi": "d365+sfdc+m3+ebs"}
WHERE = {k: {"workspace": "demo", "source": "lh", "schema": v} for k, v in SCHEMAS.items()}


@contextlib.contextmanager
def fabric(kind: str, schema=None, execute=None, read_schema=None):
    """The tools read the demo `kind`; yields the FakeFabric, whose .writes() must stay empty for a skill's read path.
    Replace a seam through the arguments, never with pytest's monkeypatch inside the block: that is undone after the block
    has put the server back, and would leave the demo's schema in the server for every later test."""
    if kind == "shop":
        s, ex = seed.schema("shop"), demo._demo_db()
    else:
        s, ex = {"sap": sap_demo, "multi": multi_system_demo}[kind].sqlite()
    s, ex = schema or s, execute or ex
    with change_demo.offline("shop_lfd") as fake:
        route = fake._route

        def with_apis(method, url, body=None):                  # the demo has no GraphQL route: no API exists yet
            if method == "GET" and url.split("?")[0].endswith("/graphqlApis"):
                fake.calls.append((method, "/graphqlApis"))
                return change_demo._Response(200, {"value": []})
            if method == "GET" and "/lakehouses/" in url:       # create_backend's dry run reads the lakehouse's endpoint
                fake.calls.append((method, "/lakehouses"))
                return change_demo._Response(200, {"id": url.rsplit("/", 1)[1], "displayName": "lh", "properties": {
                    "sqlEndpointProperties": {"id": "endpoint-1", "provisioningStatus": "Success"}}})
            return route(method, url, body)

        fake._route = with_apis
        patches = [(server, "_execute_factory", lambda item, token: ex), (server, "R5_MAX_QUERIES", 20),
                   (server._fabric.PLATFORM, "read_schema", read_schema or (lambda e, name: s))]
        if kind == "multi":
            patches.append((multi_schema, "read", lambda reader, e, name: s))
        saved = [(o, n, getattr(o, n)) for o, n, _ in patches]
        try:
            for o, n, v in patches:
                setattr(o, n, v)
            yield fake
        finally:
            for o, n, v in reversed(saved):
                setattr(o, n, v)


def call(tool: str, **arguments) -> dict:
    return json.loads(getattr(server, tool)(**arguments))
