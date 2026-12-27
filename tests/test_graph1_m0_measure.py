"""Round GRAPH1-M0: the map-first measurement harness in examples/graph_map_measure/ runs offline on the shop sample, its
answer keys name real tables and columns, and the committed results for the shop are what the harness gives today."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from fabric_backend import mill, sap_demo, seed

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "graph_map_measure"


@pytest.fixture(scope="module")
def harness():
    spec = importlib.util.spec_from_file_location("graph1_m0_measure", HERE / "measure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _columns() -> dict[str, dict[str, set[str]]]:
    from test_compact_outputs import synth
    out = {"shop": {t: {c.split()[0] for c in ddl.split(", ")} for t, ddl in seed.SCHEMAS.items()},
           "mill": {t: {c.split()[0] for c in ddl.split(", ")} for t, ddl in mill.SCHEMAS.items()},
           "sap": {sap_demo.PREFIX + name.lower(): set(cols) for name, (cols, _, _) in sap_demo.tables().items()},
           "synth300": {t.name: {c.name for c in t.columns} for t in synth(300)}}
    return out


def test_the_harness_uses_the_same_synthetic_300_tables_as_the_compact_tests(harness):
    from test_compact_outputs import synth
    mine, theirs = harness.synth(300), synth(300)
    assert [(t.name, [(c.name, c.data_type) for c in t.columns]) for t in mine] == \
           [(t.name, [(c.name, c.data_type) for c in t.columns]) for t in theirs]


def test_every_answer_key_names_tables_and_columns_of_its_schema(harness):
    cols = _columns()
    for name in harness.SCHEMAS:
        doc = json.loads((HERE / f"questions_{name}.json").read_text(encoding="utf-8"))
        assert 10 <= len(doc["questions"]) <= 20, name
        assert len({q["id"] for q in doc["questions"]}) == len(doc["questions"])
        for q in doc["questions"]:
            hops = q["path"]
            assert hops[0]["from"] == q["start"] and hops[-1]["to"] == q["end"], q["id"]
            assert all(a["to"] == b["from"] for a, b in zip(hops, hops[1:])), q["id"]
            for h in hops:
                for a, b in h["on"]:
                    assert a in cols[name][h["from"]] and b in cols[name][h["to"]], (q["id"], h)


def test_the_shop_runs_offline_and_matches_the_committed_results(harness):
    got = harness.measure("shop")
    assert got["tables"] == 7 and got["questions"] == 12
    assert got["join_path_vs_answer_key"]["first_path"] == 12              # every shop key is join_path's first path
    rows = got["per_question"]
    for arm in ("direct_path", "map"):                                     # a session only ever reads more
        seq = [r["cumulative"][arm]["chars"] for r in rows]
        assert seq == sorted(seq)
    assert rows[-1]["cumulative"]["direct_path"] == got["one_time"]["direct_all"]   # all seven tables are on some path
    committed = next(s for s in json.loads((HERE / "results.json").read_text(encoding="utf-8"))["schemas"] if s["schema"] == "shop")
    assert got == committed, "re-run `python examples/graph_map_measure/measure.py` and commit results.json and results.csv"


def test_the_harness_opens_no_connection(harness, monkeypatch):
    """DOCTRUE1: the README and the module say "no network". List Tables was asked over REST until this test."""
    import socket
    asked = []

    def refuse(self, address):
        asked.append(address)
        raise OSError("no network in this test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: asked.append(host) or [])
    harness.measure("shop")
    assert asked == []
