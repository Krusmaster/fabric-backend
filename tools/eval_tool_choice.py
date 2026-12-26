"""Round EVAL1 (26 December 2026): which tool a question leads to, measured on tests/data/tool_choice_eval.json.

    python tools/eval_tool_choice.py                 # offline: BM25 rank of every question, the misses, the totals
    python tools/eval_tool_choice.py --json          # the same as JSON
    python tools/eval_tool_choice.py --model MODEL   # manual only: ask a real model (needs `anthropic` and a key)

Offline mode is deterministic: no network, no AI model. Each tool is one document, its name (underscores as spaces)
and its description, read from the server's own registry with all tools listed (KRUSGRAPH_ADVANCED_TOOLS=1); each
question is a query, and the tools are ranked by Okapi BM25. A question is a hit at k when its expected tool, or one of
its acceptable alternatives, is among the first k. tests/test_eval1_tool_choice.py holds the floors.

What the numbers say: whether a question shares rare words with the right description, which is a rough stand-in for
how a lexical tool search sees the listing. They say nothing about how a real model picks a tool; a model reads the
whole listing and understands Swedish, synonyms and context that BM25 does not.

--model sends each question once, with the tool listing (name, description, input schema), to the Anthropic Messages
API and records the first tool the model calls. It costs money, needs a key (`ant auth login`, or ANTHROPIC_API_KEY)
and network, and is never run in CI or by the tests. Krusgraph's tools are not called: only the model's choice is read.
"""
from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EVAL = ROOT / "tests" / "data" / "tool_choice_eval.json"
K1, B = 1.2, 0.75                     # the usual Okapi BM25 constants, not tuned on this set
_WORD = re.compile(r"[a-z0-9åäöéü]+")


def questions(path: Path = EVAL) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["questions"]


def registry() -> list[dict]:
    """Every registered tool as {name, description, input_schema}, as tools/list gives it with all tools listed."""
    from fabric_backend import server
    before = os.environ.get("KRUSGRAPH_ADVANCED_TOOLS")
    os.environ["KRUSGRAPH_ADVANCED_TOOLS"] = "1"
    try:
        tools = asyncio.run(server.mcp.list_tools())
    finally:
        if before is None:
            os.environ.pop("KRUSGRAPH_ADVANCED_TOOLS", None)
        else:
            os.environ["KRUSGRAPH_ADVANCED_TOOLS"] = before
    return [{"name": t.name, "description": inspect.cleandoc(t.description or ""), "input_schema": t.input_schema}
            for t in sorted(tools, key=lambda t: t.name)]


def tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("_", " "))


class BM25:
    """Okapi BM25 over a fixed set of documents, idf = ln(1 + (N - n + 0.5) / (n + 0.5)), so it is never negative."""

    def __init__(self, docs: dict[str, str]):
        self.tf = {name: Counter(tokens(text)) for name, text in docs.items()}
        self.len = {name: sum(c.values()) for name, c in self.tf.items()}
        self.avg = sum(self.len.values()) / len(self.len)
        df = Counter(w for c in self.tf.values() for w in c)
        self.idf = {w: math.log(1 + (len(docs) - n + 0.5) / (n + 0.5)) for w, n in df.items()}

    def score(self, query: str, name: str) -> float:
        tf, norm = self.tf[name], K1 * (1 - B + B * self.len[name] / self.avg)
        return sum(self.idf.get(w, 0.0) * tf[w] * (K1 + 1) / (tf[w] + norm) for w in tokens(query) if w in tf)

    def rank(self, query: str) -> list[tuple[str, float]]:
        """All documents, best first; ties by name, so the order is the same on every run."""
        return sorted(((n, self.score(query, n)) for n in self.tf), key=lambda x: (-x[1], x[0]))


def index(tools: list[dict]) -> BM25:
    return BM25({t["name"]: f"{t['name'].replace('_', ' ')} {t['description']}" for t in tools})


def evaluate(qs: list[dict] | None = None, tools: list[dict] | None = None) -> dict:
    """Per question: the expected tool's rank, the best accepted rank, the top three; and the totals."""
    qs = questions() if qs is None else qs
    bm = index(registry() if tools is None else tools)
    rows = []
    for q in qs:
        ranked = bm.rank(q["question"])
        order = [n for n, _ in ranked]
        ok = [q["expected"], *q.get("acceptable", [])]
        best = min(order.index(n) + 1 for n in ok)
        rows.append({"id": q["id"], "lang": q["lang"], "expected": q["expected"],
                     "rank": order.index(q["expected"]) + 1, "best": best, "top3": order[:3],
                     "score": round(dict(ranked)[q["expected"]], 3)})

    def share(rs, k):
        return round(sum(r["best"] <= k for r in rs) / len(rs), 3) if rs else 0.0

    totals = {lang: {"n": len(rs), "top1": share(rs, 1), "top3": share(rs, 3)}
              for lang, rs in (("all", rows), *((lg, [r for r in rows if r["lang"] == lg]) for lg in ("en", "sv")))}
    return {"rows": rows, "totals": totals}


def _print(result: dict) -> None:
    for r in result["rows"]:
        mark = "hit " if r["best"] <= 3 else "MISS"
        print(f"{mark} {r['id']:6} expected {r['expected']:22} rank {r['rank']:2} best {r['best']:2}  top3 {', '.join(r['top3'])}")
    print()
    for lang, t in result["totals"].items():
        print(f"{lang:3}  n={t['n']:2}  top-1 {t['top1']:.1%}  top-3 {t['top3']:.1%}")
    misses = sorted((r for r in result["rows"] if r["best"] > 3), key=lambda r: -r["best"])
    if misses:
        print("\nMisses, worst first (the expected tool's rank among all tools):")
        for r in misses:
            why = "shares no word with the question" if r["score"] == 0 else f"score {r['score']}"
            print(f"  {r['id']:6} {r['expected']:22} rank {r['rank']:2} ({why}); first three: {', '.join(r['top3'])}")


def ask_model(model: str, qs: list[dict], tools: list[dict]) -> list[dict]:
    """Manual only. One request per question; the first tool_use block is the model's choice. Nothing is executed."""
    import anthropic                  # not a dependency of the project: pip install anthropic, for this mode only
    client = anthropic.Anthropic()
    listing = [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]} for t in tools]
    out = []
    for q in qs:
        resp = client.beta.messages.create(
            model=model, max_tokens=4096, tools=listing, tool_choice={"type": "auto"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            system="You are connected to the Krusgraph MCP server for Microsoft Fabric. Answer the user's request by "
                   "calling the one tool you would call first.",
            messages=[{"role": "user", "content": q["question"]}])
        picked = next((b.name for b in resp.content if b.type == "tool_use"), None)
        ok = [q["expected"], *q.get("acceptable", [])]
        out.append({"id": q["id"], "expected": q["expected"], "picked": picked, "stop_reason": resp.stop_reason,
                    "model": resp.model, "hit": picked in ok})
        print(f"{'hit ' if picked in ok else 'MISS'} {q['id']:6} expected {q['expected']:22} picked {picked}")
    print(f"\n{sum(r['hit'] for r in out)}/{len(out)} first calls matched (one run, model {model})")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="print the offline result as JSON")
    ap.add_argument("--model", help="manual only: a Claude model ID to ask (costs money, needs a key and network)")
    ap.add_argument("--out", help="with --model: write the per-question answers to this JSON file")
    args = ap.parse_args(argv)
    if args.model:
        res = ask_model(args.model, questions(), registry())
        if args.out:
            Path(args.out).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    result = evaluate()
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
    else:
        _print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
