"""COLLIN1: the trace as the page's worker runs it: the served wheel and the served archive, and nothing else of ours.
Usage: python -I collin1_engine_child.py <wheel> <engine.zip> < asks.json > answers.json. An ask with "take" gives the file too;
one with "lineage" gives what the parser's own lineage function says about a column."""
import json
import sys

sys.path[:0] = sys.argv[1:3]
import sqlglot                                                # noqa: E402
from column_trace.answer import answer, take                  # noqa: E402

assert sqlglot.__file__.startswith(sys.argv[1]) and sqlglot.__version__ == "30.41.0"
out = []
for ask in json.load(sys.stdin):
    if "lineage" in ask:
        from sqlglot.lineage import lineage
        top = lineage(ask["lineage"], ask["sql"], {}, dialect=ask["dialect"])
        out.append(sorted({n.source.sql("tsql").split(" AS ")[0] + "." + n.name.split(".")[-1].strip('"[]') for n in top.walk() if not n.downstream}))
        continue
    want = ask.pop("take", False)
    a = answer(ask)
    if want:
        a["xlsx"] = take()
    out.append(a)
json.dump(out, sys.stdout)
