"""Map-first or direct reading: how much text each needs to answer join questions (round GRAPH1-M0, phase 0).

No model, no network, no Fabric. For four synthetic schemas, each join question in questions_<schema>.json is answered
in two arms by calling the hosted MCP tools' own Python functions (fabric_backend/server.py) offline, over the synthetic
rows in an in-memory SQLite database, and the characters of every tool answer are counted:

- direct, path: list_tables (detail="auto") once; then, per question, the columns of the tables on the answer key's
  path (list_tables with tables=[...], only when the first answer gave column counts instead of columns) and
  sample_rows (n=10, the tool's default) for each of those tables;
- direct, all tables (an upper bound): list_tables with every column of every table and sample_rows for every table,
  read once;
- map: plan_backend (detail="summary") once, then join_path per question. When that one answer is cut to fit the
  tool's answer limit (it says so under `truncated`; 300 tables), the map is also counted with the plan read in as many
  tables=[...] calls as it takes for none to be cut (map_with_untruncated_plan).

Each arm is counted two ways: per question as if the question were asked in a fresh session (the one-time read
included), and cumulatively over the questions of one session, where a table read once is not read again. join_path's
answer is compared with the hand-written answer key. The comparison is a rules check of join_path, not of a model.
Round JPATH1 re-ran it after changing join_path and the plan summary. A question whose words name a role (bill-to,
payer; its `role` field, the question's own words) is also asked once more with join_path(role=...), and that answer is
compared with the key as well (`first_with_role`); the map arm still counts the call without role.

    python examples/graph_map_measure/measure.py                 # all four schemas; writes results.json and results.csv
    python examples/graph_map_measure/measure.py --schema shop   # one schema, printed, nothing written
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import json
import math
import os
import random
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from fabric_backend import mill, sap_demo, server                    # noqa: E402
from fabric_backend.platforms.local import _sqlite_execute, sample_source   # noqa: E402
from fabric_backend.schema import Column, Schema, Table              # noqa: E402

SCHEMAS = ("shop", "mill", "sap", "synth300")
WORKSPACE, SOURCE = "offline", "synthetic_lh"
SAMPLE_N = 10                                                        # sample_rows' default
SYNTH_ROWS = 5                                                       # rows per table the harness writes for synth300
TOKENIZER = ("two local approximations, not a model's tokenizer: chars/4 rounded up (as examples/agent_benchmark "
             "uses), and pieces, the count of the regular expression \\w+|[^\\w\\s] (a word or one punctuation mark)")
_PIECES = re.compile(r"\w+|[^\w\s]")


# ------------------------------------------------------------------ the four synthetic schemas ----------------------

def synth(n: int, seed_value: int = 11) -> Schema:
    """The same generator as tests/test_compact_outputs.py::synth (tests/test_graph1_m0_measure.py checks that the two
    give the same tables and columns)."""
    rnd = random.Random(seed_value)
    areas = ["sales", "finance", "hr", "inventory", "crm", "web", "support"]
    nouns = ["order", "invoice", "customer", "product", "employee", "account", "ticket", "payment", "shipment", "contract",
             "vendor", "asset", "campaign", "lead", "region", "store", "device", "session", "event", "budget"]
    names = [f"{rnd.choice(areas)}_{nouns[i]}" if i < len(nouns) else f"{rnd.choice(areas)}_{rnd.choice(nouns)}_{i}" for i in range(n)]
    s = Schema(schema="dbo")
    for name in names:
        cols = [Column(f"{name}_id", "int")]
        for j in range(rnd.randint(4, 14)):
            if rnd.random() < 0.3:
                cols.append(Column(f"{rnd.choice(names)}_id", "int"))
            else:
                cols.append(Column(rnd.choice(["amount", "created_at", "status", "name", "qty", "note", "price", "code", "valid_from"]) + f"_{j}",
                                   rnd.choice(["int", "decimal", "varchar", "datetime"])))
        s.tables[name] = Table(name, cols, schema="dbo")
    return s


def _synth_source():
    """synth(300) in SQLite with SYNTH_ROWS rows per table. A column name that occurs twice in one table (8 of the 300
    tables draw the same reference twice) is kept once: SQLite cannot hold both. Ids run 1..SYNTH_ROWS, so every
    reference finds its row."""
    s = synth(300)
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS dbo")
    out = Schema(schema="dbo")
    for t in s:
        seen, cols = set(), []
        for c in t.columns:
            if c.name.lower() not in seen:
                seen.add(c.name.lower())
                cols.append(c)
        out.tables[t.name] = Table(t.name, cols, schema="dbo")
        con.execute(f"CREATE TABLE dbo.[{t.name}] ({', '.join(f'[{c.name}] {c.data_type}' for c in cols)})")

        def value(c, i):
            if c.name.endswith("_id"):
                return i
            return {"int": i * 10, "decimal": i * 2.5, "datetime": f"2026-10-{i:02d} 12:00:00"}.get(c.data_type, f"v{i}")
        con.executemany(f"INSERT INTO dbo.[{t.name}] VALUES ({','.join('?' * len(cols))})",
                        [tuple(value(c, i) for c in cols) for i in range(1, SYNTH_ROWS + 1)])
    return out, _sqlite_execute(con), con.close


def load(name: str):
    """(Schema, execute, close) over the synthetic rows of one schema."""
    if name == "shop":
        src = sample_source()
        return src.schema, src.execute, src.close
    if name == "mill":
        src = mill.source()
        return src.schema, src.execute, src.close
    if name == "sap":
        s, execute = sap_demo.sqlite()
        return s, execute, (lambda: None)
    if name == "synth300":
        return _synth_source()
    raise ValueError(f"unknown schema {name!r}; one of {', '.join(SCHEMAS)}")


# ------------------------------------------------------------------ the hosted tools, offline -----------------------

@contextlib.contextmanager
def offline(s: Schema, execute):
    """Point server.py's Fabric boundary at the SQLite rows: no sign-in, no workspace lookup, no OneLake, no network.
    Everything above the boundary (the plan, R5's counting, the compact answers, join_path) is the tools' own code."""
    def run(sql):
        return execute(sql)
    swaps = [
        (server, "_headers", lambda ctx: {}),
        (server, "_workspace_id", lambda workspace, headers: workspace),
        (server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "offline", "displayName": src,
                                                              "sql_host": "offline", "sql_db": src}),
        (server, "_lakehouse_csn", lambda *a, **k: None),
        (server, "_lakehouse_unused", lambda *a, **k: None),
        (server, "_source_schemas", lambda *a, **k: []),
        (server, "_table_gap_of", lambda *a, **k: None),              # DOCTRUE1: it lists the item's tables over REST
        (server, "_execute_factory", lambda item, token: run),
        (server.auth, "sql", lambda ctx: "offline"),
        (server._multi_schema, "read", lambda reader, ex, schema: s),
    ]
    saved = [(obj, attr, getattr(obj, attr)) for obj, attr, _ in swaps]
    log = os.environ.get("KRUSGRAPH_USAGE_LOG")
    os.environ["KRUSGRAPH_USAGE_LOG"] = "0"                          # no usage line per call on stdout
    try:
        for obj, attr, new in swaps:
            setattr(obj, attr, new)
        yield
    finally:
        for obj, attr, old in saved:
            setattr(obj, attr, old)
        if log is None:
            os.environ.pop("KRUSGRAPH_USAGE_LOG", None)
        else:
            os.environ["KRUSGRAPH_USAGE_LOG"] = log


class Tools:
    """The five tool calls the arms make, each answer kept as the text the tool returns."""

    def __init__(self, s: Schema):
        self.s, self.schema = s, s.schema

    def list_tables(self, tables=None, detail="auto") -> str:
        return server.list_tables(WORKSPACE, SOURCE, schema=self.schema, tables=tables, detail=detail)

    def sample_rows(self, table: str) -> str:
        return server.sample_rows(WORKSPACE, SOURCE, table, schema=self.schema, n=SAMPLE_N)

    def plan_summary(self, tables=None) -> str:
        return server.plan_backend(WORKSPACE, SOURCE, schema=self.schema, tables=tables, detail="summary")

    def plan_untruncated(self, tables: list[str]) -> list[str]:
        """The summary plan in as many calls with tables=[...] as it takes for no answer to be cut. A relationship
        between two calls' tables is in both answers, so the sum is an upper bound of a complete map's size."""
        text = self.plan_summary(tables=list(tables))
        if "truncated" not in json.loads(text) or len(tables) == 1:
            return [text]
        half = len(tables) // 2
        return self.plan_untruncated(tables[:half]) + self.plan_untruncated(tables[half:])

    def join_path(self, start: str, end: str, role: str | None = None) -> str:
        return server.join_path(WORKSPACE, SOURCE, start, end, schema=self.schema, role=role)

    def columns(self, tables: list[str]) -> list[str]:
        """Every column of `tables` with list_tables(detail="full"), in as many calls as it takes for no answer to be cut
        (an answer over MAX_RESULT_CHARS is cut and says so under `truncated`)."""
        if not tables:
            return []
        text = self.list_tables(tables=list(tables), detail="full")
        if "truncated" not in json.loads(text) or len(tables) == 1:
            return [text]
        half = len(tables) // 2
        return self.columns(tables[:half]) + self.columns(tables[half:])


# ------------------------------------------------------------------ answer key ----------------------------------------

def _hop(frm: str, to: str, on) -> tuple:
    return frm.lower(), to.lower(), frozenset((a.lower(), b.lower()) for a, b in on)


def key_path(q: dict) -> list[tuple]:
    return [_hop(h["from"], h["to"], h["on"]) for h in q["path"]]


def answered_path(p: dict) -> list[tuple]:
    return [_hop(st["from"], st["to"], [tuple(x.strip() for x in o.split(" = ", 1)) for o in st["on"]]) for st in p["steps"]]


def path_tables(q: dict) -> list[str]:
    out = [q["path"][0]["from"]]
    for h in q["path"]:
        out.append(h["to"])
    return list(dict.fromkeys(out))


def safest_of(jp: dict) -> dict | None:
    """join_path's safest path; since JPATH1 it can refer to the first path ({"same_as": "paths[0]"})."""
    s = jp.get("safest")
    if s and s.get("same_as") == "paths[0]":
        return jp["paths"][0] if jp.get("paths") else None
    return s or None


def describe(p: dict) -> str:
    return " -> ".join(f"{st['from']}({', '.join(st['on'])}){st['to']}" for st in p["steps"]) if p else ""


# ------------------------------------------------------------------ one schema ----------------------------------------

def measure(name: str) -> dict:
    qdoc = json.loads((HERE / f"questions_{name}.json").read_text(encoding="utf-8"))
    s, execute, close = load(name)
    try:
        with offline(s, execute):
            return _measure(name, qdoc, Tools(s))
    finally:
        close()


class Count:
    """Characters and pieces of the answers read (chars/4 is worked out from the characters)."""

    def __init__(self, chars: int = 0, pieces: int = 0):
        self.chars, self.pieces = chars, pieces

    @classmethod
    def of(cls, *texts: str) -> "Count":
        return cls(sum(len(t) for t in texts), sum(len(_PIECES.findall(t)) for t in texts))

    def __add__(self, other: "Count") -> "Count":
        return Count(self.chars + other.chars, self.pieces + other.pieces)

    def size(self) -> dict:
        return {"chars": self.chars, "tokens_chars_div_4": math.ceil(self.chars / 4), "tokens_pieces": self.pieces}


def parts(doc: dict) -> dict:
    """Characters per top-level key of an answer, each part serialised alone as the tool serialises the whole (indent 2);
    the parts add up to a little less than the answer (the outer braces and the keys' own indentation)."""
    return dict(sorted(((k, len(json.dumps(v, indent=2, default=str))) for k, v in doc.items()), key=lambda kv: -kv[1]))


def _measure(name: str, qdoc: dict, tools: Tools) -> dict:
    tables_all = [t.name for t in tools.s]
    real = {t.lower(): t for t in tables_all}

    first = tools.list_tables()
    gives_columns = json.loads(first).get("detail") != "summary"          # summary: column counts, no columns
    samples: dict[str, Count] = {}

    def sample(t: str) -> Count:
        if t not in samples:
            samples[t] = Count.of(tools.sample_rows(t))
        return samples[t]

    def columns(ts: list[str]) -> Count:
        return Count() if gives_columns or not ts else Count.of(*tools.columns(ts))

    def total(counts) -> Count:
        out = Count()
        for c in counts:
            out = out + c
        return out

    all_columns = tools.columns(tables_all)
    direct_all = Count.of(*all_columns) + total(sample(t) for t in tables_all)
    plan = tools.plan_summary()
    plan_doc = json.loads(plan)
    whole = tools.plan_untruncated(tables_all) if "truncated" in plan_doc else [plan]

    rows, read, jp_parts = [], set(), {}
    cum_direct, cum_map = Count.of(first), Count.of(plan)
    for q in qdoc["questions"]:
        pts = [real[t.lower()] for t in path_tables(q)]
        fresh_direct = Count.of(first) + columns(pts) + total(sample(t) for t in pts)
        new = [t for t in pts if t not in read]
        read.update(new)
        cum_direct = cum_direct + columns(new) + total(sample(t) for t in new)

        jp_text = tools.join_path(q["start"], q["end"])
        jp = json.loads(jp_text)
        cum_map = cum_map + Count.of(jp_text)
        for k, v in parts(jp).items():
            jp_parts[k] = jp_parts.get(k, 0) + v
        key = key_path(q)
        listed = [answered_path(p) for p in jp.get("paths", [])]
        best = safest_of(jp)
        safest = answered_path(best) if best else None
        with_role = None
        if q.get("role"):                                              # JPATH1: the question's own words for the role
            jr = json.loads(tools.join_path(q["start"], q["end"], role=q["role"]))
            with_role = {"role": q["role"], "chars": len(json.dumps(jr, indent=2)),
                         "first": describe(jr["paths"][0]) if jr.get("paths") else "",
                         "match": bool(jr.get("paths")) and answered_path(jr["paths"][0]) == key}
        rows.append({
            "id": q["id"], "start": q["start"], "end": q["end"], "key_hops": len(key), "path_tables": pts,
            "fresh_session": {"direct_path": fresh_direct.size(), "direct_all": direct_all.size(),
                              "map": (Count.of(plan, jp_text)).size()},
            "join_path_answer": Count.of(jp_text).size(),
            "cumulative": {"direct_path": cum_direct.size(), "direct_all": direct_all.size(), "map": cum_map.size()},
            "join_path": {"paths": len(listed), "hops": len(listed[0]) if listed else None,
                          "first": describe(jp["paths"][0]) if listed else "", "safest": describe(best or {}),
                          "note": jp.get("note", ""), "choose": bool(jp.get("choose")), "held_back": bool(jp.get("held_back")),
                          "conditional_first": bool(listed) and bool(jp["paths"][0].get("conditional"))},
            "with_role": with_role,
            "match": {"first": bool(listed) and listed[0] == key, "listed": key in listed, "safest": safest == key},
        })
    n = len(rows)

    def where_map_fits(other: str, block: str = "cumulative") -> list[str]:
        """The questions at which the map arm is not larger than the other arm (in characters)."""
        return [r["id"] for r in rows if r[block]["map"]["chars"] <= r[block][other]["chars"]]
    return {
        "schema": name, "data": qdoc["data"], "tables": len(tables_all), "questions": n,
        "one_time": {"list_tables_auto": Count.of(first).size(), "list_tables_auto_gives_columns": gives_columns,
                     "plan_summary": Count.of(plan).size(), "plan_summary_truncated": "truncated" in plan_doc,
                     "plan_summary_parts_chars": parts(plan_doc),
                     "plan_summary_untruncated": {**Count.of(*whole).size(), "calls": len(whole)},
                     "direct_all": direct_all.size(), "direct_all_list_tables_calls": len(all_columns)},
        "totals_one_session": {"direct_path": cum_direct.size(), "direct_all": direct_all.size(), "map": cum_map.size(),
                               "map_with_untruncated_plan": (cum_map + Count.of(*whole) + Count(-len(plan), -len(_PIECES.findall(plan)))).size()},
        "map_not_larger": {"one_session_vs_direct_path": where_map_fits("direct_path"),
                           "one_session_vs_direct_all": where_map_fits("direct_all"),
                           "fresh_session_vs_direct_path": where_map_fits("direct_path", "fresh_session"),
                           "fresh_session_vs_direct_all": where_map_fits("direct_all", "fresh_session")},
        "join_path_vs_answer_key": {"first_path": sum(r["match"]["first"] for r in rows),
                                    "among_listed_paths": sum(r["match"]["listed"] for r in rows),
                                    "safest_path": sum(r["match"]["safest"] for r in rows), "of": n,
                                    "first_path_with_role": sum((r["with_role"]["match"] if r["with_role"] else r["match"]["first"]) for r in rows),
                                    "asked_with_role": [r["id"] for r in rows if r["with_role"]],
                                    "says_choose": [r["id"] for r in rows if r["join_path"]["choose"]],
                                    "first_path_differs": [r["id"] for r in rows if not r["match"]["first"]]},
        "join_path_parts_chars_all_questions": dict(sorted(jp_parts.items(), key=lambda kv: -kv[1])),
        "per_question": rows,
    }


# ------------------------------------------------------------------ output ---------------------------------------------

def run(names=SCHEMAS) -> dict:
    return {"round": "GRAPH1-M0, re-run in JPATH1", "phase": 0, "model": None, "tokenizer": TOKENIZER,
            "sample_rows_n": SAMPLE_N, "schemas": [measure(n) for n in names]}


def write(result: dict, folder: Path = HERE) -> None:
    (folder / "results.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    arms = ("direct_path", "direct_all", "map")
    with (folder / "results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["schema", "tables", "question", "start", "end", "key_hops"]
                   + [f"fresh_{a}_chars" for a in arms] + [f"cum_{a}_chars" for a in arms] + [f"cum_{a}_pieces" for a in arms]
                   + ["join_path_chars", "join_path_paths", "match_first", "match_listed", "match_safest", "match_first_with_role"])
        for sch in result["schemas"]:
            for r in sch["per_question"]:
                w.writerow([sch["schema"], sch["tables"], r["id"], r["start"], r["end"], r["key_hops"]]
                           + [r["fresh_session"][a]["chars"] for a in arms] + [r["cumulative"][a]["chars"] for a in arms]
                           + [r["cumulative"][a]["tokens_pieces"] for a in arms]
                           + [r["join_path_answer"]["chars"], r["join_path"]["paths"], int(r["match"]["first"]),
                              int(r["match"]["listed"]), int(r["match"]["safest"]),
                              "" if r["with_role"] is None else int(r["with_role"]["match"])])


def summary_lines(result: dict) -> list[str]:
    out = []
    for sch in result["schemas"]:
        t, m, b, n = sch["totals_one_session"], sch["join_path_vs_answer_key"], sch["map_not_larger"], sch["questions"]
        out.append(f"{sch['schema']} ({sch['tables']} tables, {n} questions), characters over one session: direct path "
                   f"{t['direct_path']['chars']}, direct all {t['direct_all']['chars']}, map {t['map']['chars']}; map not larger "
                   f"than direct path at {len(b['one_session_vs_direct_path'])} of {n} questions, than direct all at "
                   f"{len(b['one_session_vs_direct_all'])}"
                   + (f"; plan summary cut, uncut in {sch['one_time']['plan_summary_untruncated']['calls']} calls: map "
                      f"{t['map_with_untruncated_plan']['chars']}" if sch['one_time']['plan_summary_truncated'] else "")
                   + f"; join_path's first path equals the key {m['first_path']}/{n}, "
                   f"the key is among its listed paths {m['among_listed_paths']}/{n}")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--schema", choices=SCHEMAS, help="one schema, printed; nothing is written")
    args = ap.parse_args(argv)
    if args.schema:
        print(json.dumps(run([args.schema]), indent=1))
        return
    result = run()
    write(result)
    print("\n".join(summary_lines(result)))


if __name__ == "__main__":
    main()
