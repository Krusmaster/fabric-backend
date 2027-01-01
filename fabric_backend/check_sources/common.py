"""What /check's panels for a database have in common, whichever database it is (round CHKSRC1, taken out of SUPA1's
check_postgres.py without changing an answer): what a person pastes and what is refused, the reading of a tool's "copy
as", the map, which keys and links can be counted, and the words.

What differs per database is a Reading: check_postgres.py has PostgreSQL's, flow.py the one Snowflake, Databricks and
MySQL share, and snowflake.py, databricks.py and mysql.py what each of those says for itself.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re

ON = ("1", "true", "yes", "on")
MAP_TABLES = 24                         # the ring the map draws stays readable up to here
LIST_LIMIT = 100                        # rows the query that lists broken rows returns


def flag(env: str) -> bool:
    """An operator switch, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(env, "").strip().lower() in ON


# ------------------------------------------------------------------------------------------- what was pasted

class Refused(ValueError):
    """What was pasted is not taken; `kind` is secret, empty, wrong or too_big."""
    def __init__(self, kind: str, text: str):
        super().__init__(text)
        self.kind = kind


# Values, never names: a column called password, or a table called api_keys, is an ordinary part of an export.
SECRETS = (
    ("a connection string", re.compile(r"\bpostgres(?:ql)?(?:\+\w+)?://", re.I)),
    ("a connection string", re.compile(r"(?:^|[\s;'\"])(?:password|pwd)\s*=\s*[^\s,;)]", re.I)),
    ("a Supabase key", re.compile(r"\bsb_(?:secret|publishable)_[A-Za-z0-9_-]{4,}|\bsbp_[A-Za-z0-9_]{16,}")),
    ("a key or token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


def refuse_secret(text: str, more: tuple = ()) -> None:
    for what, rx in SECRETS + more:
        if rx.search(text):
            raise Refused("secret", f"This looks like {what}, so it was not read, and the box is emptied. It has not left this browser. "
                                    "Krusgraph never connects to your database and never needs a password, a key or a connection string: "
                                    "paste the result of the query instead.")


def limit() -> int:
    from ..migrate import dbexport
    return dbexport._limit()


def checked(text, more: tuple = ()) -> str:
    text = text if isinstance(text, str) else ""
    if len(text) > limit() or len(text.encode("utf-8", "replace")) > limit():
        raise Refused("too_big", f"That is over {limit() // (1024 * 1024)} MB, more than one schema's names and keys take. Paste the result of the query only.")
    refuse_secret(text, more)
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise Refused("empty", "Nothing is pasted yet. Run the query, copy its result and paste it here.")
    return text


def cells(text: str, column: str) -> list:
    """The result's cells, whatever the editor's copy put around them: the cell itself, "Copy as JSON" ([{column: ...}]),
    "Copy as CSV" (a header, then a quoted cell) or "Copy as Markdown" (| ... |, with <br> for a new line)."""
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        doc = None
        if text.startswith("[{") or text.startswith("[\n"):              # several results as JSON, one under another
            doc, at, read = [], 0, json.JSONDecoder()
            try:
                while at < len(text):
                    got, at = read.raw_decode(text, at)
                    doc += got if isinstance(got, list) else []
                    at += len(text[at:]) - len(text[at:].lstrip())
            except (ValueError, RecursionError):
                doc = None
    if isinstance(doc, dict):
        return [doc.get(column, doc)]
    if isinstance(doc, list):
        return [r[column] for r in doc if isinstance(r, dict) and column in r]
    if isinstance(doc, str):
        return [doc]
    lines = text.splitlines()
    if lines[0].strip().strip('"') == column and len(lines) > 1:
        old = csv.field_size_limit(limit() + 1)
        try:
            return [r[0] for r in list(csv.reader(io.StringIO(text)))[1:] if r]
        except csv.Error:
            return []
        finally:
            csv.field_size_limit(old)
    if lines[0].strip().startswith("|") and column in lines[0]:
        got = [ln.strip().strip("|").strip() for ln in lines[2:]]
        return [re.sub(r"\\([\\|])", r"\1", c.replace("<br>", "\n")) for c in got if c]
    return [text]


# ------------------------------------------------------------------------------------------- one export with its plan

# what a key's rule is, in a few words (infer.RULES at length); the links' words are start_flow.RULE_WORDS
KEY_WORDS = {"K2": "named as a key: id, or the table's own name with id, key, code or no", "K4": "a table between others: its references together",
             "K5": "the parent table's key and a line number"}


def says_rule(rule: str) -> str:
    from ..start_flow import RULE_WORDS
    if rule == "declared":
        return "in your database already"
    return KEY_WORDS.get(rule) or RULE_WORDS.get(rule) or "from a list of known tables and keys"


class Reading:
    """One pasted export with its plan and its parts; built again from the text at each step, so nothing is kept. A
    database's own class sets doc, m, p, cand and parts, and answers what differs."""
    big = 1_000_000                     # estimated rows from which a part is not ticked for the person
    ticked = 100                        # how many parts are ticked for the person at most

    def type_of(self, table: str, column: str) -> str:
        from ..migrate import dbexport
        t = self.m.table(table)
        return next((dbexport._base(c.data_type) for c in t.columns if c.name.lower() == column.lower()), "")

    def rule(self, rule: str | None, table: str | None = None) -> str:
        from ..migrate import metadata
        return "declared" if rule == metadata.rule(self.m.source) else self.p.label(rule or "K3", table)

    def settled(self, x) -> bool:
        """The database enforces the part itself for every row the count would read."""
        raise NotImplementedError

    def cost(self, x) -> str:
        """What counting the part reads, in a few words."""
        from ..migrate import dbcount
        return dbcount.cost(self.m, x)

    def outside_says(self, target: str) -> str:
        return "The key is in place, outside the schema you exported."

    def tick_first(self, parts: list[dict]) -> list[dict]:
        return parts


def outside(r: Reading) -> list[dict]:
    """The declared foreign keys that point into another schema: shown as such, not counted and not an error."""
    groups: dict = {}
    for c in r.doc.get("constraints") or []:
        if c.get("constraint_type") == "FOREIGN KEY" and c.get("table_schema") == r.m.schema and c.get("ref_schema") not in (None, "", r.m.schema):
            g = groups.setdefault((c["table_name"], c.get("constraint_name")), {
                "source": c["table_name"], "source_cols": [], "target": f"{c['ref_schema']}.{c.get('ref_table')}", "target_cols": []})
            g["source_cols"].append(c["column_name"])
            g["target_cols"].append(c.get("ref_column"))
    out = list(groups.values())
    for g in out:
        g["says"] = r.outside_says(g["target"])
    return out


def shown(r: Reading) -> list:
    """The parts a person can choose: every key and link, but not a second UNIQUE that the database enforces."""
    return [x for x in r.parts if x.kind != "rows" and not (x.id.startswith("k") and r.settled(x))]


def countable(r: Reading) -> list[dict]:
    out = []
    for x in shown(r):
        enforced = r.settled(x)
        out.append({"id": x.id, "kind": x.kind, "what": x.name, "table": x.table, "rule": r.rule(x.rule, x.table), "enforced": enforced,
                    "cost": r.cost(x), "why_not": x.left_out, "large": bool(x.estimate and x.estimate >= r.big),
                    "ticked": not (x.left_out or enforced or (x.estimate or 0) >= r.big)})
    for c in r.tick_first([c for c in out if c["ticked"]])[r.ticked:]:
        c["ticked"] = False
    return out


def drawn(tables: list[dict], links: list[dict]) -> list[str]:
    """The tables the map draws: all, or the ones with the most links when they are too many for one picture."""
    if len(tables) <= MAP_TABLES:
        return [t["name"] for t in tables]
    n = {t["name"]: 0 for t in tables}
    for x in links:
        for side in ("source", "target"):
            n[x[side]] = n.get(x[side], 0) + 1
    keep = set(sorted(n, key=lambda t: (-n[t], t))[:MAP_TABLES])
    return [t["name"] for t in tables if t["name"] in keep]


def map_answer(r: Reading) -> dict:
    p, m = r.p, r.m
    tables = []
    for t in p.schema:
        cols, rule = p.keys.get(t.name, ([], None))
        rule = r.rule(rule, t.name)
        tables.append({"name": t.name, "key": list(cols), "key_rule": rule, "says": says_rule(rule) if cols else "", "columns": len(t.column_names)})
    states = {x.id: x for x in r.parts}
    links = []
    for x in states.values():
        if x.kind == "link":
            rule = r.rule(x.rule, x.table)
            links.append({"id": x.id, "source": x.table, "source_cols": x.columns, "target": x.target, "target_cols": x.target_columns,
                          "rule": rule, "says": says_rule(rule), "declared": x.declared is not None, "state": x.state})
    out = outside(r)
    into = re.compile(r"points into schema ")
    left = [f"{i['what']}: {i['why']}" for i in m.ignored if not into.search(i["why"])]
    left += [f"{x['object']}: {x['why']}" for x in r.cand["not_applied"]]
    declared = sum(1 for x in links if x["declared"])
    views = sum(1 for t in m.tables.values() if t.kind == "view")
    count = countable(r)
    said = f"{len(tables)} table{'' if len(tables) == 1 else 's'} in schema {m.schema}, {sum(1 for t in tables if t['key'])} with a key. " \
           f"{len(links)} link{'' if len(links) == 1 else 's'} between them: {declared} declared in your database, {len(links) - declared} found by a rule."
    if out:
        said += f" {len(out)} more link{' points' if len(out) == 1 else 's point'} outside the schema."
    return {"ok": True, "step": "map", "schema": m.schema, "says": said, "tables": tables, "links": links, "outside": out,
            "unclear": [{"table": a["table"], "column": a["column"], "candidates": a["candidates"]} for a in p.ambiguous],
            "left_out": left, "views": views, "drawn": drawn(tables, links), "count": count, "nothing_open": all(x["enforced"] for x in count)}


# ------------------------------------------------------------------------------------------- words and names

def comment(text: str) -> str:
    """Text for a -- comment: a name can hold a line break, and what follows it would then be run."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text)


def count_of(n: int, word: str) -> str:
    return f"{n:,} {word}".replace(",", " ") + ("" if n == 1 else "s")


def fit(name: str, used: set[str], size: int) -> str:
    """A constraint name of at most `size` bytes, and that is not in `used` already."""
    def cut(s: str, n: int) -> str:
        return s.encode("utf-8")[:n].decode("utf-8", "ignore")
    out = name if len(name.encode("utf-8")) <= size else cut(name, size - 9) + "_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    base, i = out, 2
    while out in used:
        tail = f"_{i}"
        out, i = cut(base, size - len(tail)) + tail, i + 1
    used.add(out)
    return out


def guarded(steps: dict, ask: dict, cannot: str = "The result could not be read: it is not as the query wrote it. Run the query unchanged and copy its result again.") -> dict:
    """The answer of steps[ask.step](ask), or {ok: False, kind, says}. Never raises for what was pasted: the page shows `says`."""
    step = (ask or {}).get("step")
    try:
        if step in steps:
            return steps[step](ask)
        return {"ok": False, "kind": "wrong", "says": "step is map, count or result"}
    except Refused as e:
        return {"ok": False, "kind": e.kind, "says": str(e)}
    except ValueError as e:                                               # dbexport's and dbcount's own refusals
        return {"ok": False, "kind": "wrong", "says": f"The result could not be read: {e}."}
    except (KeyError, TypeError, AttributeError, IndexError, RecursionError):
        return {"ok": False, "kind": "wrong", "says": cannot}
