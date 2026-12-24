"""PERF1 (23 December 2026): count what the workload editor's requests send, and how long they would wait, on the
synthetic shop doubles of tests/golden_support.py, with invented latencies. Nothing here calls Fabric.

    python3 tools/perf1_harness.py                  # the editor's order: schemas, review, check, dry run, Create steps
    KRUSGRAPH_PERF1=1 python3 tools/perf1_harness.py
    python3 tools/perf1_harness.py --scale 0.1      # sleep a tenth of each latency (the numbers are scaled back)
    python3 tools/perf1_harness.py --detail         # each REST path and each SQL statement kind, with counts
    python3 tools/perf1_harness.py --dump out.json  # the answers, to compare two runs (the switch on and off)

Each request prints its HTTP status, the wall time (scaled back), the sum of the latencies it waited for one after the
other ("serial"), and the counts: rest (Fabric REST calls), connect (SQL logins), query (SQL statements), obo (token
exchanges, cached per sign-in as entra.OnBehalfOf does). The latencies are invented (LATENCY below): they say where a
request waits and how often, not how long a request takes in Fabric.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

LATENCY = {"rest": 0.2, "connect": 1.0, "query": 0.3, "obo": 0.3}   # seconds, invented
OUTPUTS = [{"kind": "graphql", "name": "perf_api"}, {"kind": "semantic_model", "name": "perf_model"},
           {"kind": "report", "name": "perf_report"}, {"kind": "ontology", "name": "perf_onto"},
           {"kind": "silver_notebook", "name": "perf_silver"}, {"kind": "gold_views", "name": "perf_gold"},
           {"kind": "pipeline", "name": "perf_pipeline"}, {"kind": "data_agent", "name": "perf_agent"}]


class Meter:
    def __init__(self, scale: float):
        self.scale, self.lock = scale, threading.Lock()
        self.counts: collections.Counter = collections.Counter()
        self.what: collections.Counter = collections.Counter()

    def hit(self, kind: str, what: str | None = None) -> None:
        with self.lock:
            self.counts[kind] += 1
            if what:
                self.what[f"{kind:7s} {what}"] += 1
        time.sleep(LATENCY[kind] * self.scale)

    def reset(self) -> None:
        self.counts.clear()
        self.what.clear()


def client(meter: Meter):
    import requests
    import golden_support as gs
    import test_workload_api as T
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from fabric_backend import server, workload_api
    from fabric_backend.entra import Validator
    for k, v in T.WL_ENV.items():
        os.environ.setdefault(k, v)
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    fake = gs.FakeFabric()
    for verb in ("get", "post", "patch"):
        def call(url, *a, _f=getattr(fake, verb), _v=verb.upper(), **k):
            u = urlsplit(url)
            meter.hit("rest", f"{_v} {'' if u.netloc.startswith('api.fabric') else u.netloc.split('.')[0] + ':'}{u.path}")
            return _f(url, *a, **k)
        setattr(requests, verb, call)
    odbc = gs.fake_pyodbc()
    connect = odbc.connect

    def metered_connect(dsn, **k):
        meter.hit("connect")
        conn = connect(dsn, **k)
        cursor = conn.cursor

        def metered_cursor():
            cur = cursor()
            execute = cur.execute

            def metered_execute(sql):
                meter.hit("query", "INFORMATION_SCHEMA" if "INFORMATION_SCHEMA" in sql else "count")
                return execute(sql)
            cur.execute = metered_execute
            return cur
        conn.cursor = metered_cursor
        return conn
    odbc.connect = metered_connect
    sys.modules["pyodbc"] = odbc
    server.limiter = None

    class OBO:                                   # cached per sign-in and scope, as entra.OnBehalfOf is
        def __init__(self):
            self.cache: dict = {}

        def token(self, user_token, tenant, scope):
            if (user_token, scope) not in self.cache:
                meter.hit("obo", scope.split("/")[2] if scope.count("/") >= 2 else scope)
                self.cache[(user_token, scope)] = f"obo:{scope}"
            return self.cache[(user_token, scope)]
    app = Starlette(routes=workload_api.routes(T.WL, Validator(T.WL, T.FakeJWKS(priv.public_key())), OBO()))
    return TestClient(app), T.tok(priv), T.SRC, T.FABRIC_ORIGIN, workload_api.PREFIX


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--dump")
    args = ap.parse_args(argv)
    meter = Meter(args.scale)
    http, token, src, origin, prefix = client(meter)
    answers: dict = {}
    print(f"KRUSGRAPH_PERF1={os.environ.get('KRUSGRAPH_PERF1', '') or 'off'}; latencies (invented): " +
          ", ".join(f"{k} {v:g} s" for k, v in LATENCY.items()))

    def run(label: str, path: str, body: dict) -> dict:
        meter.reset()
        t = time.monotonic()
        r = http.post(prefix + path, json=body, headers={"Authorization": f"Bearer {token}", "Origin": origin})
        wall = (time.monotonic() - t) / args.scale
        serial = sum(LATENCY[k] * n for k, n in meter.counts.items())
        counts = " ".join(f"{k}={meter.counts.get(k, 0)}" for k in ("rest", "connect", "query", "obo"))
        print(f"{label:30s} {r.status_code}  wall {wall:5.1f} s  serial {serial:5.1f} s  {counts}")
        if args.detail:
            for what, n in sorted(meter.what.items()):
                print(f"{'':32s}{n:3d}  {what}")
        answers[label] = r.json()
        return answers[label]
    run("schemas", "/schemas", {k: src[k] for k in ("workspace", "source", "source_name")})
    review = run("review", "/review", src)["review"]
    checked = run("check", "/check", {**src, "review": review}).get("review") or review
    run(f"dry run ({len(OUTPUTS)} outputs)", "/build", {**src, "outputs": OUTPUTS, "review": checked})
    for o in OUTPUTS[:4]:
        run(f"Create step {o['kind']}", "/build", {**src, "outputs": OUTPUTS, "review": checked, "dry_run": False, "only": [o["kind"]]})
    if args.dump:
        Path(args.dump).write_text(json.dumps(answers, indent=1, sort_keys=True, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    import logging
    logging.disable(logging.WARNING)
    raise SystemExit(main())
