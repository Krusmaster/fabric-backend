"""Join trees over three or more tables against a hand-written answer key (round GRAPH2a).

No model, no network, no Fabric. The same offline harness as measure.py: the hosted join_path tool
(fabric_backend/server.py) with tables=[...] and KRUSGRAPH_JOIN_TREE=1, over the synthetic rows of the shop, the mill
and the SAP sample in an in-memory SQLite database. Each answer's tree (its links, each from the many side to the one
side, with the column pairs), its grain and its fan_out tables are compared with questions_trees.json, written by hand
before this script was run. Also: on synth(300), exact against approximate for 3 to 8 random tables (seeded), each
with its cost and the time it took on this machine.

    python examples/graph_map_measure/trees.py            # writes results_trees.json
    python examples/graph_map_measure/trees.py --print    # prints, writes nothing (--no-synth: the questions only)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ["KRUSGRAPH_JOIN_TREE"] = "1"                              # before server.py is imported: the tool takes tables
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))

import measure  # noqa: E402
from fabric_backend import join_tree, server  # noqa: E402
from fabric_backend.infer import plan  # noqa: E402

SYNTH_SEED, SYNTH_SIZES, SYNTH_RUNS = 7, (3, 4, 5, 6, 7, 8), 3


def _link(st: dict) -> tuple:
    """A step as (many, one, frozenset of (many column, one column)), whichever way it was walked."""
    pairs = [tuple(x.strip() for x in o.split(" = ", 1)) for o in st["on"]]
    if st["direction"] == "many-to-one":
        return st["from"].lower(), st["to"].lower(), frozenset((a.lower(), b.lower()) for a, b in pairs)
    return st["to"].lower(), st["from"].lower(), frozenset((b.lower(), a.lower()) for a, b in pairs)


def _key(q: dict) -> set:
    return {(x["many"].lower(), x["one"].lower(), frozenset((a.lower(), b.lower()) for a, b in x["on"])) for x in q["tree"]}


def ask(q: dict) -> dict:
    s, execute, close = measure.load(q["schema"])
    try:
        with measure.offline(s, execute):
            t = q["tables"]
            text = server.join_path(measure.WORKSPACE, measure.SOURCE, t[0], t[1], schema=s.schema, role=q.get("role"),
                                    tables=t[2:])
    finally:
        close()
    out = json.loads(text)
    got = {_link(st) for st in out.get("edges", [])}
    grain = (out.get("grain") or {}).get("table")
    fan = sorted(f["at"] for f in out.get("fan_out", []))
    return {"id": q["id"], "schema": q["schema"], "tables": q["tables"], "role": q.get("role"),
            "algorithm": out.get("tree", {}).get("algorithm"), "cost": out.get("tree", {}).get("cost"),
            "links": len(got), "reads": out.get("reads", ""), "grain": grain, "fan_out": fan,
            "ties": len(out.get("ties", {}).get("others", [])), "choose": bool(out.get("choose")), "chars": len(text),
            "match": {"tree": got == _key(q), "grain": grain == q["grain"], "fan_out": fan == sorted(q["fan_out"])}}


def synth_runs() -> list[dict]:
    p = plan(measure.synth(300))
    names = sorted(t.name for t in p.schema)
    rnd = random.Random(SYNTH_SEED)
    out = []
    for k in SYNTH_SIZES:
        for _ in range(SYNTH_RUNS):
            tables = rnd.sample(names, k)
            row = {"k": k, "tables": tables}
            for m in ("exact", "approximate"):
                t0 = time.perf_counter()
                a = join_tree.tree(p, tables, method=m)
                row[m] = {"cost": a["tree"]["cost"], "links": a["tree"]["links"], "seconds": round(time.perf_counter() - t0, 3)}
            row["ratio"] = round(row["approximate"]["cost"] / row["exact"]["cost"], 4)
            out.append(row)
    return out


def run(synth: bool = True) -> dict:
    qdoc = json.loads((HERE / "questions_trees.json").read_text(encoding="utf-8"))
    rows = [ask(q) for q in qdoc["questions"]]
    n = len(rows)
    out = {"round": "GRAPH2a", "model": None, "questions": n,
           "matches": {k: sum(r["match"][k] for r in rows) for k in ("tree", "grain", "fan_out")},
           "misses": [r["id"] for r in rows if not all(r["match"].values())],
           "per_question": rows}
    if not synth:
        return out
    synth = synth_runs()
    return {**out, "synth300": {"seed": SYNTH_SEED, "runs": synth,
                                "approximate_dearer": sum(1 for r in synth if r["ratio"] > 1), "of": len(synth),
                                "worst_ratio": max(r["ratio"] for r in synth),
                                "slowest_exact_seconds": max(r["exact"]["seconds"] for r in synth)}}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--print", action="store_true", help="print the result; write nothing")
    ap.add_argument("--no-synth", action="store_true", help="the questions only, without the synth(300) runs (with --print)")
    args = ap.parse_args(argv)
    result = run(synth=not (args.no_synth and args.print))
    text = json.dumps(result, indent=1) + "\n"
    if args.print:
        print(text)
        return
    (HERE / "results_trees.json").write_text(text, encoding="utf-8")
    m, n, s = result["matches"], result["questions"], result["synth300"]
    print(f"{n} tree questions: tree {m['tree']}/{n}, grain {m['grain']}/{n}, fan_out {m['fan_out']}/{n}; misses "
          f"{result['misses']}; synth300: approximate dearer in {s['approximate_dearer']} of {s['of']} runs, worst ratio "
          f"{s['worst_ratio']}, slowest exact {s['slowest_exact_seconds']} s")


if __name__ == "__main__":
    main()
