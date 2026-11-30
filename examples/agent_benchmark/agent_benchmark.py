"""Round MB1: does Krusgraph's map help an AI agent answer business questions? (examples/agent_benchmark/README.md)

The same questions on the synthetic shop (fabric_backend/seed.py, plus the doubled-total example seed.AMOUNT_DEMO) go to
an agent whose only tool runs SQL against a local SQLite copy of the rows. Three arms differ only in what the system
prompt says about the data:

  A  schema only: schemas, tables, columns and their types
  B  A + Krusgraph's checked plan: keys and grain, relationships with their rules and counts, join paths,
     the amount levels that a join doubles, the order amount measure, same-named columns the plan does not link
  C  B + the semantic model draft's relationships and measures (TMDL)

Round SK3 adds two arms for the data architecture skill (plugin/krusgraph-data-architecture), so that "no skill"
(A), "the skill's text" (S) and "the skill plus the map" (T) run on the same questions:

  S  A + the skill krusgraph-data-architecture as text: SKILL.md and the general reference files it routes to
  T  S + Krusgraph's checked plan (the same text arm B adds)

Each answer is scored against a gold answer computed by gold SQL (questions.json); the harness also counts tool calls,
SQL errors, turns, input and output tokens as the API reports them, and wall time.

Offline (no network, no key):
    python examples/agent_benchmark/agent_benchmark.py --estimate            # contexts' sizes and the cost of a full run
    python examples/agent_benchmark/agent_benchmark.py --model replay-gold   # the whole pipeline with a scripted client
    python examples/agent_benchmark/agent_benchmark.py --show-context B      # what arm B's agent is told
    python examples/agent_benchmark/agent_benchmark.py --coverage            # what each arm's text holds, by rules; no model
For real (needs ANTHROPIC_API_KEY and `pip install anthropic`; spends money):
    python examples/agent_benchmark/agent_benchmark.py --model claude-opus-5-5 --repeats 3 --out runs/mb1
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from fabric_backend import amounts as _amounts, evidence, paths as _paths, semantic_model as _semantic_model   # noqa: E402
from fabric_backend.infer import plan as make_plan                                                              # noqa: E402
from fabric_backend.platforms.local import _sqlite_execute                                                       # noqa: E402
from fabric_backend.schema import Column, Schema, Table                                                          # noqa: E402
from fabric_backend.seed import AMOUNT_DEMO, SCHEMAS, rows                                                       # noqa: E402

QUESTIONS_PATH = HERE / "questions.json"
ARMS = ("A", "B", "C", "S", "T")
ARM_NAMES = {"A": "schema only", "B": "schema + Krusgraph's checked plan", "C": "B + semantic model draft",
             "S": "schema + the data architecture skill's text", "T": "S + Krusgraph's checked plan"}
SKILL_ARMS = ("A", "S", "T")                                     # round SK3: no skill, the skill, the skill and the map
SKILL_DIR = HERE.parents[1] / "plugin" / "krusgraph-data-architecture" / "skills" / "krusgraph-data-architecture"
SYSTEMS_MARK = "<!-- generated: systems begin -->"
HARNESS_VERSION = "sk3-1"
MAX_TURNS = 12
MAX_ROWS = 50
QUESTIONS_ABOUT = ("Round MB1: business questions on the synthetic shop (fabric_backend/seed.py) and on seed.AMOUNT_DEMO "
                   "(schema amount_demo). Each gold answer is what gold_sql returns on seed.rows() in SQLite; "
                   "tests/test_mb1_agent_benchmark.py runs every gold_sql again. trap_sql is the plausible wrong query a "
                   "question is built around, and trap_answer what it returns. Written by the same round that built the "
                   "harness; see the README for what that means for the result.")

# $ per million tokens, from the claude-api skill's model table (cached 2026-11-03); cache read and write as factors of
# the input price. Check https://platform.claude.com/docs/en/about-claude/pricing before quoting a cost.
PRICES = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}
DEFAULT_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")


# ---------------------------------------------------------------- the local database ---------------------------------------

def _cell(v):
    return v.isoformat() if isinstance(v, (_dt.date, _dt.datetime)) else v


def build_db() -> sqlite3.Connection:
    """The shop's seven tables in schema `shop` and seed.AMOUNT_DEMO in schema `amount_demo`, in memory, read-only after
    loading. Dates are ISO text (SQLite has no date type)."""
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS shop")
    con.execute("ATTACH DATABASE ':memory:' AS amount_demo")
    data = rows()
    for name, ddl in SCHEMAS.items():
        con.execute(f"CREATE TABLE shop.[{name}] ({ddl})")
        con.executemany(f"INSERT INTO shop.[{name}] VALUES ({','.join('?' * len(data[name][0]))})",
                        [tuple(_cell(v) for v in r) for r in data[name]])
    for name, (ddl, demo_rows) in AMOUNT_DEMO.items():
        con.execute(f"CREATE TABLE amount_demo.[{name}] ({ddl})")
        con.executemany(f"INSERT INTO amount_demo.[{name}] VALUES ({','.join('?' * len(demo_rows[0]))})", demo_rows)
    con.commit()
    con.execute("PRAGMA query_only = ON")
    return con


def run_sql(con: sqlite3.Connection, sql: str, max_rows: int = MAX_ROWS) -> dict:
    """The agent's one tool: run a read-only SQLite query, return columns and up to max_rows rows, or the error."""
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        got = cur.fetchmany(max_rows + 1)
    except Exception as e:                                               # noqa: BLE001 - the agent sees every error
        return {"error": f"{type(e).__name__}: {e}"}
    return {"columns": cols, "rows": [list(r) for r in got[:max_rows]], "truncated": len(got) > max_rows}


def gold_answer(con: sqlite3.Connection, q: dict):
    """What gold_sql returns, shaped by answer_type: number and text take the first cell, rows every row."""
    got = con.execute(q["gold_sql"]).fetchall()
    if q["answer_type"] == "rows":
        return [[_round(v) for v in r] for r in got]
    v = got[0][0] if got else None
    return _round(v) if q["answer_type"] == "number" else v


def _round(v):
    return round(v, 6) if isinstance(v, float) else v


def load_questions(path: Path = QUESTIONS_PATH) -> dict:
    return json.loads(path.read_text())


# ---------------------------------------------------------------- the three contexts --------------------------------------

def _schema(name: str, tables: dict[str, str]) -> Schema:
    s = Schema(schema=name)
    for table, cols in tables.items():
        s.tables[table] = Table(table, [Column(c.split()[0], c.split()[1].lower()) for c in cols.split(", ")], schema=name)
    return s


def _schemas() -> dict[str, Schema]:
    return {"shop": _schema("shop", SCHEMAS), "amount_demo": _schema("amount_demo", {k: v[0] for k, v in AMOUNT_DEMO.items()})}


def schema_text() -> str:
    """Arm A: every schema, table, column and type, nothing else."""
    out = ["# The database", "", "SQLite. Address a table as schema.table (for example shop.orders). Dates are ISO text "
           "(YYYY-MM-DD), timestamps ISO text too.", ""]
    for name, s in _schemas().items():
        out.append(f"## Schema {name}")
        for t in s:
            out.append(f"- {name}.{t.name}(" + ", ".join(f"{c.name} {c.data_type.upper()}" for c in t.columns) + ")")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


@dataclass
class Checked:
    """Krusgraph's plan of one schema and validate_plan's counts of it, on the local copy."""
    schema: Schema
    plan: object
    validation: dict


def checked_plans(con: sqlite3.Connection) -> dict[str, Checked]:
    execute = _sqlite_execute(con)
    out = {}
    for name, s in _schemas().items():
        p = make_plan(s, execute=execute)
        out[name] = Checked(s, p, evidence.validate(p, execute, max_items=200))
    return out


def _key_line(name: str, table: str, p, validation: dict) -> str:
    key = p.keys.get(table)
    if not key:
        return (f"- {name}.{table}: no key (rule: no column or column set is a key by name and the rows). Each row is one "
                f"event or record; it can point at other tables but nothing points at it.")
    cols, rule = key
    counted = next((k for k in validation["keys"] if k["table"].lower() == table.lower()), None)
    state = ""
    if counted:
        state = "; counted in the rows: unique, no NULLs" if counted["verdict"].startswith("unique") else \
                "; counted in the rows: NOT unique, rows repeat this key"
    return f"- {name}.{table}: one row per {' + '.join(cols)} (key, rule {rule}{state})"


def _rel_line(name: str, r, validation: dict) -> str:
    counted = next((x for x in validation["relationships"] if x["source"].lower() == r.source.lower()
                    and [c.lower() for c in x["columns"]] == [c.lower() for c in r.source_cols]
                    and x["target"].lower() == r.target.lower()), None)
    on = " AND ".join(f"{name}.{r.source}.{a} = {name}.{r.target}.{b}" for a, b in zip(r.source_cols, r.target_cols))
    state = ""
    if counted:
        state = ("; counted in the rows: every value finds its row" if not counted.get("orphans") else
                 "; counted in the rows: some values point at nothing")
    return f"- {on} (many {r.source} rows to one {r.target} row, rule {r.rule}{state})"


def _unlinked_same_names(name: str, s: Schema, p) -> list[str]:
    linked = {(r.source.lower(), c.lower()) for r in p.relationships for c in r.source_cols} | \
             {(r.target.lower(), c.lower()) for r in p.relationships for c in r.target_cols}
    by_name: dict[str, list[str]] = {}
    for t in s:
        for c in t.columns:
            by_name.setdefault(c.name.lower(), []).append(t.name)
    out = []
    for col, tables in sorted(by_name.items()):
        free = [t for t in tables if (t.lower(), col) not in linked]
        if len(tables) > 1 and len(free) == len(tables):
            out.append(f"- `{col}` is a column of {', '.join(f'{name}.{t}' for t in tables)}: the plan links none of them; "
                       f"they mean different things in each table.")
    return out


def _path_lines(name: str, p) -> list[str]:
    tables = [t.name for t in p.schema]
    out = []
    for i, a in enumerate(tables):
        for b in tables[i + 1:]:
            jp = _paths.join_path(p, a, b)
            best = jp.get("safest") or (jp["paths"][0] if jp["paths"] else None)
            if not best or best["hops"] < 2:
                continue
            steps = "; ".join(f"{s['from']} -> {s['to']} on {' AND '.join(s['on'])} ({s['direction']}, {s['rule']})"
                              for s in best["steps"])
            out.append(f"- {name}.{a} to {name}.{b}: {steps}")
    return out


def krusgraph_map(con: sqlite3.Connection) -> str:
    """Arm B's addition: the checked plan, rendered from the engine's own answers (plan, validate_plan, join_path, the
    amount checks). Nothing in it is written by hand for these questions, and it carries no row values."""
    out = ["# Krusgraph's map of the database",
           "", "Inferred by Krusgraph's rules and checked against the rows (validate_plan). Every key and relationship "
           "names the rule that produced it.", ""]
    for name, c in checked_plans(con).items():
        p, v = c.plan, c.validation
        out += [f"## Schema {name}", "", "### Tables and their grain"]
        out += [_key_line(name, t.name, p, v) for t in c.schema]
        out += ["", "### Relationships (join on exactly these columns)"]
        out += [_rel_line(name, r, v) for r in p.relationships] or ["- none"]
        paths = _path_lines(name, p)
        if paths:
            out += ["", "### Join paths of two or more hops (the shortest, safest chain)"] + paths
        findings = v["amount_levels"]["findings"]
        out += ["", "### Amounts that a join repeats (the total that doubles)"]
        for f in findings:
            for col in f["amount_columns"]:
                rph = f["rows_per_header"]
                spread = (f"counted: {f['line']} has more than one row per {f['header']} row"
                          if isinstance(rph, dict) and rph.get("max_lines", 0) > 1 else "not counted in the rows")
                out.append(f"- {name}.{f['header']}.{col} is at the level of {f['header']}; in a join with {name}.{f['line']} "
                           f"it is repeated on every {f['line']} row ({spread}), so SUM({f['header']}.{col}) over the "
                           f"joined rows is too large. {f['do_instead']}")
        if not findings:
            out.append("- none found")
        measures = _amounts.order_amount_measures(p)["measures"]
        if measures:
            out += ["", "### Amounts that are not stored"]
            for m in measures:
                out.append(f"- {m['name']}: SUM({name}.{m['table']}.{m['column']} * {name}.{m['dimension']}.{m['price']}) over "
                           f"the {m['table']} rows, the price reached through {m['table']}.{m['via']} -> {m['dimension']} "
                           f"(rule {m['rule']}). {m['price_note']}")
        same = _unlinked_same_names(name, c.schema, p)
        if same:
            out += ["", "### Same column name, no relationship"] + same
        out.append("")
    return "\n".join(out).rstrip() + "\n"


# Row counts are left out of every context: "unique in all 10 rows" would answer "how many customers?" by itself.
_ROW_COUNTS = re.compile(r"\b\d+ of \d+ rows with a value match\b")
_BACKLOG = re.compile(r"\s*\(BL\d+ rule \d+\)")                  # the project's own backlog numbers mean nothing here
_TMDL_NOISE = re.compile(r"^\s*(lineageTag|sourceLineageTag|formatString|annotation)\b")


def semantic_model_excerpt(con: sqlite3.Connection) -> str:
    """Arm C's addition: from semantic_model_draft (TMDL) of the shop, the relationships file, every measure with the
    note Krusgraph writes above it, and why a relationship is inactive. Lineage tags and formats are left out."""
    c = checked_plans(con)["shop"]
    info = dict(workspace_id="", item_id="", item_name="shop", item_kind="Lakehouse", schema="shop", sql_endpoint="",
                sql_db="shop", schemas_enabled=True)
    draft = _semantic_model.draft(c.plan, info, "shop_model", validation=c.validation)
    out = ["# Krusgraph's semantic model draft of schema shop (TMDL excerpt)", "",
           "Relationships as the model draft has them (an inactive one is not used by default), and the measures it "
           "suggests, each with the note Krusgraph writes above it. The model reads the same tables as the SQL above.", ""]
    rel = [ln for ln in draft["parts"]["definition/relationships.tmdl"].splitlines() if not _TMDL_NOISE.match(ln)]
    out += ["## relationships.tmdl", "```", *[ln.rstrip() for ln in rel if ln.strip()], "```", ""]
    for why in draft["summary"].get("inactive", []):
        reason = _BACKLOG.sub("", _ROW_COUNTS.sub("every row with a value matches", why["why"]))
        out.append(f"- inactive: {why['source']}.{', '.join(why['columns'])} -> {why['target']} ({why['rule']}): {reason}")
    out += ["", "## Measures"]
    for path, text in draft["parts"].items():
        if not path.startswith("definition/tables/"):
            continue
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            if ln.strip().startswith("measure "):
                note = lines[i - 1].strip().removeprefix("///").strip() if i and lines[i - 1].strip().startswith("///") else ""
                out.append(f"- {ln.strip()}" + (f"  -- {note}" if note else ""))
    return "\n".join(out).rstrip() + "\n"


def skill_files(skill_dir: Path = SKILL_DIR) -> list[str]:
    """The reference files SKILL.md routes a general question to: the links of its body before the generated table of
    system files, in the order SKILL.md names them. The system files (SAP, Dynamics 365, Salesforce, Younium) are left
    out: the shop is none of those systems, and a skill-using agent would not open them for these questions."""
    body = (skill_dir / "SKILL.md").read_text(encoding="utf-8").split(SYSTEMS_MARK)[0]
    return list(dict.fromkeys(re.findall(r"\]\((reference/[\w\-]+\.md)\)", body)))


def skill_text(skill_dir: Path = SKILL_DIR) -> str:
    """Arm S's addition: the skill as an agent that has loaded it reads it. SKILL.md without its frontmatter, then each
    general reference file under a heading with its path. Nothing is written for these questions; the text is the
    files in the repository, byte for byte."""
    md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    body = md.split("\n---\n", 1)[1] if md.startswith("---\n") else md
    out = ["# The skill krusgraph-data-architecture (reference knowledge, loaded as text)", "",
           "General knowledge about tables, keys and joins. It was not written for this database and knows nothing "
           "about its tables.", "", "## File SKILL.md", "", body.strip(), ""]
    for rel in skill_files(skill_dir):
        out += [f"## File {rel}", "", (skill_dir / rel).read_text(encoding="utf-8").strip(), ""]
    return "\n".join(out).rstrip() + "\n"


def contexts(con: sqlite3.Connection, skill_dir: Path = SKILL_DIR) -> dict[str, str]:
    a = schema_text()
    the_map = krusgraph_map(con)
    b = a + "\n" + the_map
    s = a + "\n" + skill_text(skill_dir)
    return {"A": a, "B": b, "C": b + "\n" + semantic_model_excerpt(con), "S": s, "T": s + "\n" + the_map}


# ---------------------------------------------------------------- coverage: what an arm's text holds, by rules ------------
#
# Round SK3. No model is called. Two things are read off each arm's text:
#   joins  the share of the join conditions in the questions' gold SQL that the text states (schema.table.column =
#          schema.table.column, either way round). Read from gold_sql by rule; a fact about this database.
#   rules  which of the general rules below the text states. Each rule is one thing an analyst must know to avoid one
#          kind of trap in questions.json, with a pattern for its wording. The patterns are a checklist written by round
#          SK3; they say whether a rule is written down, not whether a model follows it.
# Neither is an accuracy. Accuracy needs a model: --model with --arms A,S,T.

RULES = (
    {"id": "join_repeats", "kinds": ("fan_out",), "rule": "a join that matches more than one row repeats the amount",
     "pattern": r"join that matches more than one row|matches several rows per reference"},
    {"id": "header_over_items", "kinds": ("doubled_total",), "rule": "a header amount summed over item rows counts once per item",
     "pattern": r"header amount summed over item rows|counts the header amount once per item"},
    {"id": "sum_at_own_grain", "kinds": ("doubled_total", "fan_out"), "rule": "sum each amount at its own grain, then join",
     "pattern": r"sum each amount at its own grain first"},
    {"id": "price_not_amount", "kinds": ("doubled_total", "amount_definition"), "rule": "a price is not an amount and is not summed",
     "pattern": r"prices?,? not amounts?|a price is not an amount"},
    {"id": "derived_amount", "kinds": ("amount_definition",), "rule": "an amount that is not stored is quantity times price per line, then summed",
     "pattern": r"quantity (?:×|x|\*|times) (?:the )?(?:unit |list )?price,? (?:worked out |computed |calculated )?per (?:item|line)"},
    {"id": "count_distinct", "kinds": ("distinct_count",), "rule": "count the thing by its key, not the joined rows",
     "pattern": r"COUNT\(DISTINCT"},
    {"id": "average_grain", "kinds": ("grain",), "rule": "an average or ratio is taken at the grain of the thing averaged",
     "pattern": r"average (?:over|of) (?:the )?(?:item|line)s? (?:rows )?is not (?:an|the) average"},
    {"id": "keyless_table", "kinds": ("keyless_table",), "rule": "a table without a key can point at others; nothing can point at it",
     "pattern": r"table without a key can point at|nothing can point at it"},
    {"id": "same_name", "kinds": ("ambiguous_column",), "rule": "the same column name in two tables is not a link",
     "pattern": r"same (?:column )?name in two tables"},
    {"id": "two_paths", "kinds": ("ambiguous_column", "fan_out"), "rule": "with two paths to a table, follow the row's own reference",
     "pattern": r"two (?:paths|roads|ways) to (?:the same|one|a) table"},
    {"id": "chain_of_hops", "kinds": ("multi_hop",), "rule": "a chain of joins is checked hop by hop, each for its direction",
     "pattern": r"hop by hop|each hop"},
)
_JOIN = re.compile(r"\b(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)\b")
_ALIAS = re.compile(r"\b(?:FROM|JOIN)\s+(\w+)\.(\w+)(?:\s+(?:AS\s+)?(?!ON\b|WHERE\b|GROUP\b|JOIN\b|ORDER\b)(\w+))?", re.I)


def gold_joins(q: dict) -> list[tuple[str, str]]:
    """The join conditions of a question's gold SQL as (schema.table.column, schema.table.column), aliases resolved."""
    sql = q["gold_sql"]
    alias = {}
    for schema, table, a in _ALIAS.findall(sql):
        alias[(a or table).lower()] = f"{schema}.{table}"
    out = []
    for a, x, b, y in _JOIN.findall(sql):
        if a.lower() in alias and b.lower() in alias:
            out.append((f"{alias[a.lower()]}.{x}", f"{alias[b.lower()]}.{y}"))
    return out


def _states_join(text: str, pair: tuple[str, str]) -> bool:
    return f"{pair[0]} = {pair[1]}" in text or f"{pair[1]} = {pair[0]}" in text


def rule_sources(skill_dir: Path = SKILL_DIR) -> dict[str, list[str]]:
    """{rule id: the skill files that state it}, so a missing rule shows which file to mend."""
    names = ["SKILL.md"] + skill_files(skill_dir)
    texts = {n: (skill_dir / n).read_text(encoding="utf-8") for n in names}
    return {r["id"]: [n for n, t in texts.items() if re.search(r["pattern"], t, re.I)] for r in RULES}


def coverage(ctx: dict[str, str], questions: list[dict], arms=ARMS) -> dict:
    """Per arm: approximate tokens, gold join conditions stated, general rules stated, and per kind of question whether
    every rule of that kind is stated. By rules on the text; no model, no accuracy."""
    kinds = sorted({k for r in RULES for k in r["kinds"]})
    joins = [(q["id"], j) for q in questions for j in gold_joins(q)]
    out = {}
    for arm in arms:
        text = ctx[arm]
        has = {r["id"]: bool(re.search(r["pattern"], text, re.I)) for r in RULES}
        stated = [j for _, j in joins if _states_join(text, j)]
        with_joins = sorted({i for i, _ in joins})
        full = [i for i in with_joins if all(_states_join(text, j) for k, j in joins if k == i)]
        out[arm] = {"tokens_approx": math.ceil(len(text) / 4),
                    "joins_stated": len(stated), "joins": len(joins),
                    "questions_with_every_join_stated": len(full), "questions_with_joins": len(with_joins),
                    "rules_stated": sum(has.values()), "rules": len(RULES), "rule": has,
                    "kinds_covered": {k: all(has[r["id"]] for r in RULES if k in r["kinds"]) for k in kinds}}
    return out


def coverage_markdown(cov: dict, sources: dict[str, list[str]] | None = None) -> str:
    lines = ["| Arm | Context (about, tokens) | Gold join conditions stated | Questions with every join stated | "
             "General rules stated | Kinds of trap with every rule stated |", "| --- | --- | --- | --- | --- | --- |"]
    for arm, c in cov.items():
        k = c["kinds_covered"]
        lines.append(f"| {arm} ({ARM_NAMES[arm]}) | {c['tokens_approx']} | {c['joins_stated']} of {c['joins']} | "
                     f"{c['questions_with_every_join_stated']} of {c['questions_with_joins']} | "
                     f"{c['rules_stated']} of {c['rules']} | {sum(k.values())} of {len(k)} |")
    if sources is not None:
        lines += ["", "| Rule | Kinds | Stated in |", "| --- | --- | --- |"]
        for r in RULES:
            where = ", ".join(sources[r["id"]]) or "**nowhere in the skill**"
            lines.append(f"| {r['rule']} (`{r['id']}`) | {', '.join(r['kinds'])} | {where} |")
    lines += ["", "Read off each arm's text by rules; no model was called and this is not an accuracy."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- the prompt ----------------------------------------------

INSTRUCTIONS = """You answer business questions about a shop's data. Your only tool is execute_sql, which runs one \
read-only SQLite query against the database described below and returns at most 50 rows. Run as many queries as you \
need, then give the answer.

End your final message with one line of the form
ANSWER: <JSON>
where <JSON> is a JSON number, a JSON string, or a JSON list of rows (each row a JSON list), in the shape the question \
asks for. Give numbers unrounded or to at least two decimals, without units or thousands separators. Nothing may follow \
that line.
"""

TOOL = {
    "name": "execute_sql",
    "description": "Run one read-only SQLite query against the shop database and return its columns and up to 50 rows, "
                   "or the error message.",
    "input_schema": {"type": "object", "properties": {"sql": {"type": "string", "description": "One SQLite SELECT statement."}},
                     "required": ["sql"], "additionalProperties": False},
    "strict": True,
}


def system_prompt(context: str) -> str:
    return INSTRUCTIONS + "\n" + context


def user_prompt(q: dict) -> str:
    return f"{q['question']}\n\nAnswer with {q['answer_format']}."


# ---------------------------------------------------------------- model clients -------------------------------------------

@dataclass
class Turn:
    """One model response: content blocks as plain dicts (text, tool_use), the content to send back as the assistant
    turn unchanged (the SDK's blocks, thinking included), the stop reason and the usage the API reported."""
    blocks: list[dict]
    raw: object
    stop_reason: str
    usage: dict = field(default_factory=dict)


class AnthropicClient:
    """The Claude Messages API through the official SDK. Thinking is left to the model (adaptive; it cannot be turned off
    on the 5.5 models, and temperature is not accepted there), depth is set with effort, and no server-side fallback is
    asked for: a fallback would answer some questions with another model and spoil the comparison, so a refusal is
    recorded as a failed answer instead."""

    def __init__(self, model: str, effort: str = "medium", max_tokens: int = 16000):
        import anthropic                                                # only for a real run; tests never import it
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self.client = anthropic.Anthropic()

    def create(self, system: str, messages: list, tools: list) -> Turn:
        resp = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            tools=tools, messages=messages, output_config={"effort": self.effort})
        blocks = []
        for b in resp.content:
            if b.type == "text":
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
        u = resp.usage
        usage = {k: int(getattr(u, k, 0) or 0) for k in
                 ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
        return Turn(blocks, resp.content, resp.stop_reason or "", usage)


class ReplayClient:
    """A scripted client for tests and offline runs. script maps a question id to its steps, each {"sql": ...} (a tool
    call) or {"answer": ...} (the final text); usage is a made-up four characters per token, so the metrics have numbers."""

    def __init__(self, script: dict[str, list[dict]]):
        self.script = script

    def create(self, system: str, messages: list, tools: list) -> Turn:
        qid = re.search(r"\[(q\d+)\]", messages[0]["content"]).group(1)
        step = self.script[qid][sum(1 for m in messages if m["role"] == "assistant")]
        sent = len(system) + sum(len(json.dumps(m["content"], default=str)) for m in messages)
        if "sql" in step:
            blocks = [{"type": "tool_use", "id": f"t{len(messages)}", "name": "execute_sql", "input": {"sql": step["sql"]}}]
            stop = "tool_use"
        else:
            blocks, stop = [{"type": "text", "text": step["answer"]}], "end_turn"
        out = len(json.dumps(blocks))
        return Turn(blocks, blocks, stop, {"input_tokens": sent // 4, "output_tokens": out // 4,
                                           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})


def gold_script(questions: list[dict]) -> dict[str, list[dict]]:
    """replay-gold: each question answered with its own gold SQL, one call. Tests the plumbing, not a model."""
    out = {}
    for q in questions:
        out[q["id"]] = [{"sql": q["gold_sql"]}, {"answer": "Done.\nANSWER: " + json.dumps(q["gold"])}]
    return out


def make_client(model: str, questions: list[dict], effort: str):
    if model == "replay-gold":
        return ReplayClient(gold_script(questions))
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(f"--model {model} calls the Claude API and needs ANTHROPIC_API_KEY; nothing was run. "
                         "Use --model replay-gold or --estimate offline.")
    return AnthropicClient(model, effort)


# ---------------------------------------------------------------- the agent loop ------------------------------------------

def tag(q: dict) -> str:
    """The question as the agent sees it. The id in brackets lets the replay client find its script; a real model sees
    it too, in every arm alike."""
    return f"[{q['id']}] " + user_prompt(q)


def run_question(client, system: str, q: dict, con: sqlite3.Connection, max_turns: int = MAX_TURNS) -> dict:
    messages: list = [{"role": "user", "content": tag(q)}]
    rec = {"id": q["id"], "tool_calls": 0, "sql_errors": 0, "turns": 0, "input_tokens": 0, "output_tokens": 0,
           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "stop_reason": "", "answer_text": "",
           "sql": [], "error": None}
    t0 = time.monotonic()
    try:
        while rec["turns"] < max_turns:
            turn = client.create(system, messages, [TOOL])
            rec["turns"] += 1
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                rec[k] += int(turn.usage.get(k, 0) or 0)
            rec["stop_reason"] = turn.stop_reason
            messages.append({"role": "assistant", "content": turn.raw})
            calls = [b for b in turn.blocks if b["type"] == "tool_use"]
            if turn.stop_reason == "pause_turn":
                continue
            if not calls:
                rec["answer_text"] = "\n".join(b["text"] for b in turn.blocks if b["type"] == "text")
                break
            results = []
            for b in calls:
                rec["tool_calls"] += 1
                sql = (b.get("input") or {}).get("sql", "")
                rec["sql"].append(sql)
                res = run_sql(con, sql) if b["name"] == "execute_sql" else {"error": f"unknown tool {b['name']}"}
                if "error" in res:
                    rec["sql_errors"] += 1
                results.append({"type": "tool_result", "tool_use_id": b["id"], "content": json.dumps(res, default=str),
                                **({"is_error": True} if "error" in res else {})})
            messages.append({"role": "user", "content": results})
        else:
            rec["error"] = f"no answer within {max_turns} turns"
    except Exception as e:                                               # noqa: BLE001 - recorded, the run goes on
        rec["error"] = f"{type(e).__name__}: {e}"
    rec["wall_s"] = round(time.monotonic() - t0, 3)
    return rec


# ---------------------------------------------------------------- scoring -------------------------------------------------

_ANSWER = re.compile(r"ANSWER:\s*(.+?)\s*$", re.S)


def parse_answer(text: str):
    """The JSON after the last 'ANSWER:'; (True, value) or (False, None)."""
    if not text or "ANSWER:" not in text:
        return False, None
    raw = text[text.rindex("ANSWER:") + len("ANSWER:"):].strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    try:
        return True, json.loads(raw)
    except ValueError:
        return False, None


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace(",", "").strip())
        except ValueError:
            return None
    return None


def same_value(got, want, tol: dict) -> bool:
    w = _num(want) if not isinstance(want, str) else None
    if w is not None:
        g = _num(got)
        return g is not None and math.isclose(g, w, rel_tol=tol["rel"], abs_tol=tol["abs"])
    if want is None:
        return got is None
    return isinstance(got, (str, int, float)) and str(got).strip().casefold() == str(want).strip().casefold()


def _same_row(g, w, tol) -> bool:
    g = g if isinstance(g, list) else [g]
    return len(g) == len(w) and all(same_value(a, b, tol) for a, b in zip(g, w))


def score(got, q: dict, tol: dict) -> bool:
    """Exact match with a numeric tolerance (relative and absolute, from questions.json); text without case; rows as a
    multiset unless the question is ordered. A one-cell rows answer may come as a bare value."""
    want = q["gold"]
    if q["answer_type"] != "rows":
        if isinstance(got, list) and len(got) == 1:
            got = got[0][0] if isinstance(got[0], list) and len(got[0]) == 1 else got[0]
        return same_value(got, want, tol)
    if not isinstance(got, list):
        got = [[got]]
    if len(want) == 1 and got and not isinstance(got[0], list):
        got = [got]                                                    # one row given flat: [1000, 2]
    if len(got) != len(want):
        return False
    if q.get("ordered"):
        return all(_same_row(g, w, tol) for g, w in zip(got, want))
    left = list(want)
    for g in got:
        hit = next((i for i, w in enumerate(left) if _same_row(g, w, tol)), None)
        if hit is None:
            return False
        left.pop(hit)
    return True


# ---------------------------------------------------------------- the run -------------------------------------------------

def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def run(models: list[str], arms: list[str], repeats: int, effort: str = "medium", only: list[str] | None = None,
        client_factory=None, progress=None, skill_dir: Path = SKILL_DIR) -> dict:
    """Every model x repeat x arm x question, in the questions file's order for every arm (the same order each time).
    Arms alternate within a repeat, so drift in the API over the run falls on all arms alike."""
    doc = load_questions()
    questions = [q for q in doc["questions"] if not only or q["id"] in only]
    tol = doc["tolerance"]
    con = build_db()
    ctx = contexts(con, skill_dir)
    factory = client_factory or (lambda m: make_client(m, questions, effort))
    records = []
    for model in models:
        client = factory(model)
        for rep in range(repeats):
            for arm in arms:
                system = system_prompt(ctx[arm])
                for q in questions:
                    rec = run_question(client, system, q, con)
                    ok, val = parse_answer(rec["answer_text"])
                    rec.update(model=model, arm=arm, repeat=rep, kinds=q["kinds"], parsed=ok, answer=val,
                               correct=bool(ok and score(val, q, tol)))
                    records.append(rec)
                    if progress:
                        progress(rec)
    con.close()
    return {"config": {"harness": HARNESS_VERSION, "models": models, "arms": arms, "repeats": repeats, "effort": effort,
                       "questions": [q["id"] for q in questions], "questions_sha": sha(QUESTIONS_PATH.read_text()),
                       "context_sha": {a: sha(ctx[a]) for a in arms}, "context_chars": {a: len(ctx[a]) for a in arms},
                       "max_turns": MAX_TURNS, "tolerance": tol,
                       "started": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")},
            "records": records, "summary": summarize(records, questions)}


def _mean_sd(xs: list[float]) -> tuple[float, float]:
    if not xs:
        return 0.0, 0.0
    return round(statistics.fmean(xs), 4), round(statistics.stdev(xs), 4) if len(xs) > 1 else 0.0


def summarize(records: list[dict], questions: list[dict]) -> dict:
    """Per model and arm: accuracy per repeat (mean and standard deviation over repeats), accuracy per kind, and the
    mean per question of tool calls, SQL errors, turns, tokens and wall time."""
    out: dict = {}
    for model in dict.fromkeys(r["model"] for r in records):
        out[model] = {}
        for arm in dict.fromkeys(r["arm"] for r in records if r["model"] == model):
            rs = [r for r in records if r["model"] == model and r["arm"] == arm]
            reps = sorted({r["repeat"] for r in rs})
            acc = [statistics.fmean(r["correct"] for r in rs if r["repeat"] == k) for k in reps]
            kinds = sorted({k for q in questions for k in q["kinds"]})
            per_kind = {}
            for k in kinds:
                hit = [r["correct"] for r in rs if k in r["kinds"]]
                if hit:
                    per_kind[k] = round(statistics.fmean(hit), 4)
            m, sd = _mean_sd(acc)
            row = {"n": len(rs), "accuracy": m, "accuracy_sd": sd, "accuracy_per_repeat": [round(a, 4) for a in acc],
                   "per_kind": per_kind, "unparsed": sum(1 for r in rs if not r["parsed"]),
                   "errors": sum(1 for r in rs if r["error"])}
            for k in ("tool_calls", "sql_errors", "turns", "input_tokens", "output_tokens", "cache_read_input_tokens",
                      "cache_creation_input_tokens", "wall_s"):
                row[f"mean_{k}"], row[f"sd_{k}"] = _mean_sd([float(r[k]) for r in rs])
            out[model][arm] = row
    return out


def markdown(res: dict) -> str:
    cfg = res["config"]
    lines = [f"# MB1 agent benchmark: results ({cfg['started']})", "",
             f"Harness {cfg['harness']}, questions {cfg['questions_sha']} ({len(cfg['questions'])}), effort {cfg['effort']}, "
             f"{cfg['repeats']} repeat(s), at most {cfg['max_turns']} turns per question. Context hashes: "
             + ", ".join(f"{a} {h}" for a, h in cfg["context_sha"].items()) + ".", "",
             "| Model | Arm | Accuracy (mean ± sd over repeats) | Tool calls / question | SQL errors / question | "
             "Input tokens / question | Output tokens / question | Cache reads / question | Wall s / question | Unparsed | Errors |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for model, arms in res["summary"].items():
        for arm, s in arms.items():
            lines.append(f"| {model} | {arm} ({ARM_NAMES[arm]}) | {s['accuracy']:.2f} ± {s['accuracy_sd']:.2f} | "
                         f"{s['mean_tool_calls']:.1f} | {s['mean_sql_errors']:.2f} | {s['mean_input_tokens']:.0f} | "
                         f"{s['mean_output_tokens']:.0f} | {s['mean_cache_read_input_tokens']:.0f} | {s['mean_wall_s']:.1f} | "
                         f"{s['unparsed']} | {s['errors']} |")
    kinds = sorted({k for arms in res["summary"].values() for s in arms.values() for k in s["per_kind"]})
    lines += ["", "Accuracy per kind of question (all repeats):", "",
              "| Model | Arm | " + " | ".join(kinds) + " |", "| --- | --- | " + " | ".join("---" for _ in kinds) + " |"]
    for model, arms in res["summary"].items():
        for arm, s in arms.items():
            lines.append(f"| {model} | {arm} | " + " | ".join(f"{s['per_kind'].get(k, 0):.2f}" for k in kinds) + " |")
    lines += ["", "Measured on synthetic data (fabric_backend/seed.py) with questions written by the same project that "
              "built the map; see examples/agent_benchmark/README.md, *What may be claimed*."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- cost estimate -------------------------------------------

# Assumptions for the estimate (not measurements): turns per question, tokens of the question, of each tool result and of
# the model's output per turn (thinking at medium effort included). Replace them with the first real run's means.
EST = {"turns": 4.0, "question_tokens": 60, "tool_result_tokens": 350, "output_tokens_per_turn": 700}


def estimate(models: list[str], arms: list[str], repeats: int, n_questions: int, context_tokens: dict[str, int]) -> dict:
    """A full run's cost per model: for each question, every turn sends the system prompt (cached after the first
    question of an arm) and the growing conversation. Upper bound: nothing cached."""
    out = {}
    t, qt, rt, ot = EST["turns"], EST["question_tokens"], EST["tool_result_tokens"], EST["output_tokens_per_turn"]
    history = sum(qt + k * (rt + ot) for k in range(int(t)))           # conversation tokens sent over the turns
    for m in models:
        pr = PRICES.get(m)
        if not pr:
            continue
        cached = uncached = 0.0
        for a in arms:
            sys_t = context_tokens[a] + 450                                # instructions and the tool definition
            per_q_out = t * ot
            n = n_questions * repeats
            uncached += n * ((t * sys_t + history) * pr["input"] + per_q_out * pr["output"]) / 1e6
            cached += (sys_t * pr["cache_write"] * repeats + (n * t - repeats) * sys_t * pr["cache_read"]
                       + n * (history * pr["input"] + per_q_out * pr["output"])) / 1e6
        out[m] = {"usd_with_cache": round(cached, 2), "usd_without_cache": round(uncached, 2),
                  "requests": int(n_questions * repeats * len(arms) * t)}
    return out


def context_tokens(ctx: dict[str, str]) -> dict[str, int]:
    """About four characters per token; count_tokens on the real model gives the exact figure."""
    return {a: math.ceil(len(t) / 4) for a, t in ctx.items()}


# ---------------------------------------------------------------- CLI -----------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", action="append", help="a Claude model id (repeatable), or replay-gold for an offline run")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--arms", default="A,B,C")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--questions", help="comma-separated question ids (default: all)")
    ap.add_argument("--out", default=str(HERE / "runs"), help="directory for results.json and report.md")
    ap.add_argument("--estimate", action="store_true", help="print context sizes and the cost of a full run, call nothing")
    ap.add_argument("--show-context", choices=ARMS, help="print what an arm's agent is told, call nothing")
    ap.add_argument("--coverage", action="store_true",
                    help="print what each arm's text holds (gold joins stated, general rules stated), call nothing")
    ap.add_argument("--skill-dir", default=str(SKILL_DIR), help="the skill folder arms S and T read (default: the repository's)")
    args = ap.parse_args(argv)
    arms = [a.strip().upper() for a in args.arms.split(",") if a.strip()]
    unknown = [a for a in arms if a not in ARMS]
    if unknown:
        ap.error(f"unknown arm(s) {', '.join(unknown)}; the arms are {', '.join(ARMS)}")
    con = build_db()
    skill_dir = Path(args.skill_dir)
    ctx = contexts(con, skill_dir)
    if args.coverage:
        shown = arms if args.arms != "A,B,C" else list(ARMS)
        print(coverage_markdown(coverage(ctx, load_questions()["questions"], shown), rule_sources(skill_dir)))
        return 0
    if args.show_context:
        print(system_prompt(ctx[args.show_context]))
        return 0
    n_q = len(load_questions()["questions"])
    if args.estimate:
        toks = context_tokens(ctx)
        print(json.dumps({"context_tokens_approx": toks, "questions": n_q, "repeats": args.repeats, "arms": arms,
                          "assumptions": EST, "cost": estimate(args.model or list(DEFAULT_MODELS), arms, args.repeats, n_q, toks)},
                         indent=2))
        return 0
    if not args.model:
        ap.error("--model is required (or --estimate / --show-context)")
    only = [x.strip() for x in args.questions.split(",")] if args.questions else None
    res = run(args.model, arms, args.repeats, args.effort, only, skill_dir=skill_dir,
              progress=lambda r: print(f"{r['model']} {r['arm']} r{r['repeat']} {r['id']}: "
                                       f"{'ok' if r['correct'] else 'wrong'} ({r['tool_calls']} calls)", file=sys.stderr))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    (out / "report.md").write_text(markdown(res))
    print(markdown(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
