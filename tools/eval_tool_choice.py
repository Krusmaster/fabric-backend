"""Rounds EVAL1 and EVALMERGE1 (26 December 2026): which tool a question leads to, measured on both tool-choice sets.

    python tools/eval_tool_choice.py                 # offline: BM25 rank of every question, the misses, the totals
    python tools/eval_tool_choice.py --set eval1     # one set only (eval1, agt2 or all; all is the default)
    python tools/eval_tool_choice.py --json          # the same as JSON
    python tools/eval_tool_choice.py --model MODEL   # manual only: ask a real model (needs `anthropic` and a key)

Offline mode is deterministic: no network, no AI model. Each tool is one document, its name (underscores as spaces)
and its description, read from the server's own registry with all tools listed (KRUSGRAPH_ADVANCED_TOOLS=1); each
question is a query, and the tools are ranked by Okapi BM25. A question is a hit at k when its expected tool, or one of
its acceptable alternatives, is among the first k. tests/test_eval1_tool_choice.py holds the floors.

The two sets keep their own files and formats. "eval1" is tests/data/tool_choice_eval.json (round EVAL1: id, lang,
question, expected, acceptable, reason). "agt2" is tests/data/tool_selection_eval.jsonl (round AGT2: id, lang, register,
prompt, expected_tool, listing), which tests/test_agt2_machine_discovery.py also reads for its own term check; it is
read here as it is and mapped to the same fields. Totals are given per set and for both together; a question that is
an exact duplicate of an earlier one (same words, same expected tool) is counted once.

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
AGT2 = ROOT / "tests" / "data" / "tool_selection_eval.jsonl"
SETS = ("eval1", "agt2")
K1, B = 1.2, 0.75                     # the usual Okapi BM25 constants, not tuned on this set
_WORD = re.compile(r"[a-z0-9åäöéü]+")


def questions(path: Path = EVAL) -> list[dict]:
    """Round EVAL1's set, as the file holds it."""
    return json.loads(path.read_text(encoding="utf-8"))["questions"]


def agt2_questions(path: Path = AGT2) -> list[dict]:
    """Round AGT2's set (one JSON object per line), mapped to EVAL1's field names; register and listing are kept."""
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [{"id": r["id"], "lang": r["lang"], "question": r["prompt"], "expected": r["expected_tool"],
             "register": r["register"], "listing": r["listing"]} for r in rows]


def all_questions() -> tuple[list[dict], int]:
    """Both sets, each question tagged with its set, exact duplicates dropped; and how many were dropped."""
    seen, out, dropped = set(), [], 0
    for name, qs in (("eval1", questions()), ("agt2", agt2_questions())):
        for q in qs:
            key = (q["question"], q["expected"])
            if key in seen:
                dropped += 1
                continue
            seen.add(key)
            out.append({**q, "set": name})
    return out, dropped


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
        rows.append({"id": q["id"], "set": q.get("set", "eval1"), "lang": q["lang"], "expected": q["expected"],
                     "rank": order.index(q["expected"]) + 1, "best": best, "top3": order[:3],
                     "score": round(dict(ranked)[q["expected"]], 3)})

    return {"rows": rows, "totals": totals(rows)}


def totals(rows: list[dict]) -> dict:
    """Share of questions with an accepted tool in the top 1 and top 3: all, then English and Swedish."""
    def share(rs, k):
        return round(sum(r["best"] <= k for r in rs) / len(rs), 3) if rs else 0.0

    return {lang: {"n": len(rs), "top1": share(rs, 1), "top3": share(rs, 3)}
            for lang, rs in (("all", rows), *((lg, [r for r in rows if r["lang"] == lg]) for lg in ("en", "sv")))}


def evaluate_all(tools: list[dict] | None = None) -> dict:
    """Both sets in one ranking: the rows, the totals per set and combined, and the exact duplicates dropped."""
    qs, dropped = all_questions()
    result = evaluate(qs, tools)
    per = {name: totals([r for r in result["rows"] if r["set"] == name]) for name in SETS}
    return {"rows": result["rows"], "sets": {**per, "combined": result["totals"]}, "duplicates_dropped": dropped}


def _print(result: dict) -> None:
    for r in result["rows"]:
        mark = "hit " if r["best"] <= 3 else "MISS"
        print(f"{mark} {r['set']:5} {r['id']:6} expected {r['expected']:22} rank {r['rank']:2} best {r['best']:2}  "
              f"top3 {', '.join(r['top3'])}")
    print()
    for name, tot in result["sets"].items():
        for lang, t in tot.items():
            print(f"{name:8} {lang:3}  n={t['n']:2}  top-1 {t['top1']:.1%}  top-3 {t['top3']:.1%}")
    print(f"exact duplicates dropped: {result['duplicates_dropped']}")
    misses = sorted((r for r in result["rows"] if r["best"] > 3), key=lambda r: -r["best"])
    if misses:
        print("\nMisses, worst first (the expected tool's rank among all tools):")
        for r in misses:
            why = "shares no word with the question" if r["score"] == 0 else f"score {r['score']}"
            print(f"  {r['set']:5} {r['id']:6} {r['expected']:22} rank {r['rank']:2} ({why}); first three: {', '.join(r['top3'])}")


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
    ap.add_argument("--set", choices=(*SETS, "all"), default="all", help="which set to score (default: both)")
    ap.add_argument("--model", help="manual only: a Claude model ID to ask (costs money, needs a key and network)")
    ap.add_argument("--out", help="with --model: write the per-question answers to this JSON file")
    args = ap.parse_args(argv)
    qs = all_questions()[0] if args.set == "all" else [q for q in all_questions()[0] if q["set"] == args.set]
    if args.model:
        res = ask_model(args.model, qs, registry())
        if args.out:
            Path(args.out).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    result = evaluate_all()
    if args.set != "all":
        rows = [r for r in result["rows"] if r["set"] == args.set]
        result = {"rows": rows, "sets": {args.set: result["sets"][args.set]},
                  "duplicates_dropped": result["duplicates_dropped"]}
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
    else:
        _print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
