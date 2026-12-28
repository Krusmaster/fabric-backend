"""LEFT1: a semantic model draft that does not fit in one answer. The answer of a hosted tool has a limit of characters
(server.MAX_RESULT_CHARS); a model's table files, or its README, can pass it. The draft then lost its files one after
the other, down to one of them on a source of about 40 tables, without saying what the limit is or which tables to ask for.

fit(out, limit, redraft, plan) keeps the whole model's own files (relationships, expressions) and says under
`one_answer`: the limit, how many tables the model has, and a set of tables that is drafted here and found to fit (without
the README if it has to be), chosen by the roles the engine already gives (graphs.roles): the fact table with the most
links, then the tables it refers to, step by step, for as long as the draft of them fits. `start_from` names the other fact tables with what they
refer to, for the next call. Nothing is guessed about what the tables mean, and no table is said to be unimportant."""
from __future__ import annotations

import json
from typing import Callable

from . import graphs

README = "README.generated.md"
MAX_STARTS = 12         # other fact tables named in one answer
HINT = "Pass `tables` for fewer tables at a time."


def _links(plan) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {t.name: [] for t in plan.schema}
    for r in plan.relationships:
        if r.source != r.target and r.target not in out.setdefault(r.source, []):
            out[r.source].append(r.target)
    return out


def _reach(start: str, links: dict[str, list[str]], among: set[str]) -> list[str]:
    """start and the tables it refers to, nearest first."""
    seen = [start]
    for t in seen:                                               # grows while it is read: breadth first
        seen += [n for n in links.get(t, []) if n in among and n not in seen]
    return seen


def starts(plan, among: set[str]) -> list[str]:
    """The tables to start from: facts, the one with the most links first; without a fact, the most linked table."""
    links = _links(plan)
    es = graphs.edges(plan, None)
    _out, _in, und = graphs._adjacency(plan, es)
    role = graphs.roles(plan, es, graphs.betweenness(sorted(links), und))
    order = lambda ts: sorted(ts, key=lambda t: (-len([n for n in links[t] if n in among]), t.lower()))   # noqa: E731
    facts = order(t for t in among if role[t]["role"] == "fact")
    return facts or order(among)[:1]


def propose(plan, among: set[str], fits: Callable[[list[str]], bool]) -> dict | None:
    """The first start with as many of its nearest tables as a draft that fits has room for; None when not even one
    table fits. `fits` drafts the tables and measures the answer."""
    links = _links(plan)
    for first in starts(plan, among):
        reach = _reach(first, links, among)
        lo, hi = 0, len(reach)
        while lo < hi:                                           # the most leading tables whose draft fits
            mid = (lo + hi + 1) // 2
            if fits(reach[:mid]):
                lo = mid
            else:
                hi = mid - 1
        if lo:
            return {"start": first, "tables": reach[:lo], "left": reach[lo:]}
    return None


def _whole(out: dict, limit: int) -> str | None:
    """The answer with every table's file, or None: whole, else without the README, which says the summary in words."""
    text = json.dumps(out, indent=2)
    if len(text) <= limit or README not in out["parts"]:
        return text if len(text) <= limit else None
    text = json.dumps({"one_answer": {"limit_characters": limit, "why": f"One answer holds at most {limit:,} characters: {README} was left out. "
                                      "It lists in words what `summary` holds; the files of all the tables are here."},
                       **out, "parts": {k: v for k, v in out["parts"].items() if k != README}, "omitted": [README]}, indent=2)
    return text if len(text) <= limit else None


def fit(out: dict, limit: int, redraft: Callable[[list[str]], dict], plan, among: set[str], arguments: dict,
        bounded: Callable[..., str]) -> str:
    """`out` as JSON of at most `limit` characters. redraft(tables) is the same draft of those tables only."""
    whole = _whole(out, limit)
    if whole:
        return whole
    text = json.dumps(out, indent=2)
    got = propose(plan, among, lambda ts: _whole(redraft(ts), limit) is not None)
    parts = out["parts"]
    is_table = lambda k: k.startswith("definition/tables/")      # noqa: E731
    out["omitted"] = sorted(k for k in parts if is_table(k))
    out["parts"] = {k: v for k, v in parts.items() if not is_table(k)}
    said = {"limit_characters": limit, "tables_in_model": len(among),
            "why": f"One answer holds at most {limit:,} characters. The draft of these {len(among)} tables is {len(text):,}, so its table files are "
                   "left out here; `omitted` names them. The limit is on the answer, not on the model: create_semantic_model builds all of them."}
    if got:
        links = _links(plan)
        said["ask_for"] = {"tool": "semantic_model_draft", "arguments": {**arguments, "tables": got["tables"]},
                           "why": f"{got['start']} is a fact table by its links and columns; the others are the tables it refers to, nearest first. "
                                  "A draft of exactly these was made here and fits, with the file of every table."}
        if len(got["tables"]) == 1:
            said["ask_for"]["why"] = f"{got['start']} is the table with the most links to others. A draft of it was made here and fits, with the file of every table."
        if got["left"]:
            said["ask_for"]["no_room_for"] = got["left"]
        rest = [t for t in starts(plan, among) if t not in got["tables"]]
        if rest:
            said["start_from"] = [{"table": t, "refers_to": [n for n in links[t] if n in among]} for t in rest[:MAX_STARTS]]
            if len(rest) > MAX_STARTS:
                said["start_from_more"] = rest[MAX_STARTS:]
        said["how"] = ("`tables` takes names or patterns such as [\"sales_*\"]. Take one fact table with the tables it refers to per call"
                       + (": `start_from` lists the other fact tables." if rest else "."))
        out["note"] += (f" The files of the {len(among)} tables were left out: one answer holds at most {limit:,} characters. "
                        "Ask again with the tables under one_answer.ask_for, which fit.")
    else:
        said["how"] = "Not one table's draft fits in an answer; export_item_definitions gives the model's files another way."
        out["note"] += f" The table files were left out: one answer holds at most {limit:,} characters."
    out = {"one_answer": said, **out}
    text = json.dumps(out, indent=2)
    if len(text) > limit and README in out["parts"]:
        del out["parts"][README]                  # it repeats the summary in words
        out["omitted"].append(README)
        text = json.dumps(out, indent=2)
    if len(text) > limit:                                        # then the summary's lists, before a file goes
        summary = out["summary"]
        room = limit - (len(text) - len(json.dumps(summary, indent=2)))
        while room > 2000 and len(text) > limit:
            out["summary"] = json.loads(bounded(summary, room, HINT))
            text = json.dumps(out, indent=2)
            room = int(room * 0.9)
    while len(text) > limit and len(out["parts"]) > 1:           # then the largest remaining part, until it fits
        biggest = max(out["parts"], key=lambda k: len(out["parts"][k]))
        out["omitted"].append(biggest)
        del out["parts"][biggest]
        text = json.dumps(out, indent=2)
    return text if len(text) <= limit else bounded(out, limit, HINT)
