"""OSSMIG2 (1 January 2027): CREATE SEMANTIC VIEW, the SQL form of a Snowflake semantic view, read as the same shape as its
YAML. Behind KRUSGRAPH_MIGRATION_METRICS (metrics.py).

The grammar is the one on docs.snowflake.com/en/sql-reference/sql/create-semantic-view (no date on the page; read 1 January
2027): TABLES, RELATIONSHIPS, FACTS, DIMENSIONS and METRICS in that order, each entry with its synonyms and comment; GET_DDL
gives a view in this form. The statement is read, never run. The result goes through semantic._from_snowflake, so both forms
give the same answer. A clause this reader has no use for (a tag, instructions for AI, verified queries) is skipped and counted
under `not_used`; an import from another view is refused, since its tables are not in the file."""
from __future__ import annotations

import re

MAX_TOKENS = 60_000
_TOKEN = re.compile(r"""(?P<skip>\s+|--[^\n]*|//[^\n]*|/\*.*?\*/)|(?P<str>'(?:[^'\\]|''|\\.)*'|\$\$.*?\$\$)|(?P<quoted>"(?:[^"]|"")+")
    |(?P<word>[A-Za-z_][\w$]*)|(?P<num>\d+(?:\.\d+)?)|(?P<sign>.)""", re.X | re.S)
_START = re.compile(r"(?:\s+|--[^\n]*\n|//[^\n]*\n|/\*.*?\*/)*CREATE\s+(?:OR\s+(?:REPLACE|ALTER)\s+)?SEMANTIC\s+VIEW\b", re.I | re.S)
_ESCAPE = {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}


class DdlError(ValueError):
    pass


def looks(text: str) -> bool:
    return bool(_START.match(text[:20_000].lstrip("\ufeff")))


def _text(token: str) -> str:
    if token.startswith("$$"):
        return token[2:-2]
    return re.sub(r"''|\\(.)", lambda m: "'" if m.group(0) == "''" else _ESCAPE.get(m.group(1), m.group(1)), token[1:-1], flags=re.S)


class _Reader:
    def __init__(self, text: str):
        self.text, self.t, self.i = text, [], 0
        for m in _TOKEN.finditer(text):
            if m.lastgroup != "skip":
                self.t.append((m.lastgroup, m.group(), m.start(), m.end()))
                if len(self.t) > MAX_TOKENS:
                    raise DdlError("the statement is too long")

    def line(self) -> int:
        at = self.t[self.i][2] if self.i < len(self.t) else len(self.text)
        return self.text.count("\n", 0, at) + 1

    def fail(self, want: str):
        raise DdlError(f"line {self.line()}: {want} was expected")

    def peek(self, n: int = 0) -> tuple[str, str]:
        return (self.t[self.i + n][0], self.t[self.i + n][1]) if self.i + n < len(self.t) else ("", "")

    def is_(self, *words: str) -> bool:
        return all(self.peek(n)[1].upper() == w and self.peek(n)[0] in ("word", "sign") for n, w in enumerate(words))

    def take(self, *words: str) -> bool:
        if self.is_(*words):
            self.i += len(words)
            return True
        return False

    def need(self, *words: str) -> None:
        if not self.take(*words):
            self.fail(" ".join(words))

    def name(self) -> str:
        kind, text = self.peek()
        if kind not in ("word", "quoted"):
            self.fail("a name")
        self.i += 1
        return text[1:-1].replace('""', '"') if kind == "quoted" else text

    def dotted(self) -> list[str]:
        parts = [self.name()]
        while self.take("."):
            parts.append(self.name())
        return parts

    def names(self) -> list[str]:
        self.need("(")
        out = [self.name()]
        while self.take(","):
            out.append(self.name())
        self.need(")")
        return out

    def string(self) -> str:
        kind, text = self.peek()
        if kind != "str":
            self.fail("a text in quotes")
        self.i += 1
        return _text(text)

    def skip_group(self) -> None:
        """Over a ( ... ) whose content is not used."""
        self.need("(")
        depth = 1
        while depth:
            if self.i >= len(self.t):
                self.fail(")")
            depth += {"(": 1, ")": -1}.get(self.peek()[1], 0) if self.peek()[0] == "sign" else 0
            self.i += 1

    def each(self, one) -> list:
        self.need("(")
        out = []
        while not self.take(")"):
            out.append(one())
            if not self.is_(")"):
                self.need(",")
        return out

    # ---- what stands after an entry: synonyms, a comment, a tag

    def about(self) -> dict:
        out: dict = {}
        while True:
            if self.take("WITH", "SYNONYMS"):
                self.take("=")
                self.need("(")
                out["synonyms"] = [self.string()]
                while self.take(","):
                    out["synonyms"].append(self.string())
                self.need(")")
            elif self.take("COMMENT"):
                self.need("=")
                out["description"] = self.string()
            elif self.take("WITH", "TAG") or self.take("TAG"):
                self.skip_group()
                out["tag"] = True
            elif self.take("WITH", "CORTEX", "SEARCH", "SERVICE"):
                self.dotted()
                if self.take("USING"):
                    self.name()
                out["cortex_search_service"] = True
            else:
                return out

    def expression(self) -> str:
        """The SQL up to the entry's end or the first clause after it, as written."""
        start, depth, last = self.t[self.i][2] if self.i < len(self.t) else 0, 0, None
        while self.i < len(self.t):
            if depth == 0 and (self.is_(",") or self.is_(")") or self.is_("WITH", "SYNONYMS") or self.is_("WITH", "TAG") or self.is_("TAG", "(")
                               or self.is_("COMMENT", "=") or self.is_("WITH", "CORTEX")):
                break
            kind, text = self.peek()
            depth += {"(": 1, ")": -1}.get(text, 0) if kind == "sign" else 0
            last = self.t[self.i][3]
            self.i += 1
        if last is None:
            self.fail("an expression")
        return self.text[start:last]

    # ---- the clauses

    def table(self) -> dict:
        first = self.dotted()
        alias = None
        if self.take("AS"):
            alias, first = first[-1], self.dotted()
        out = {"name": alias or first[-1], "base_table": dict(zip(("database", "schema", "table")[-len(first):], first)),
               "dimensions": [], "facts": [], "metrics": [], "unique_keys": []}
        while True:
            if self.take("PRIMARY", "KEY"):
                out["primary_key"] = {"columns": self.names()}
            elif self.take("UNIQUE"):
                out["unique_keys"].append({"columns": self.names()})
            elif self.take("CONSTRAINT"):
                if not self.is_("DISTINCT"):
                    self.name()
                self.need("DISTINCT", "RANGE", "BETWEEN")
                self.name(), self.need("AND"), self.name(), self.need("EXCLUSIVE")
                out["constraints"] = True
            else:
                break
        return {**out, **self.about()}

    def relationship(self) -> dict:
        name, left = None, self.name()
        if self.take("AS"):
            name, left = left, self.name()
        mine = self.names()
        self.need("REFERENCES")
        right, theirs, kind = self.name(), None, None
        if self.take("("):
            if self.take("BETWEEN"):
                theirs, kind = [self.name()], "range"
                self.need("AND"), self.name(), self.need("EXCLUSIVE")
            else:
                theirs = []
                while True:
                    if self.take("ASOF"):
                        kind = "asof"
                    theirs.append(self.name())
                    if not self.take(","):
                        break
            self.need(")")
        return {"name": name or f"{left}_to_{right}", "left_table": left, "right_table": right, "left": mine, "right": theirs, "kind": kind}

    def entry(self) -> tuple[str | None, dict]:
        """A fact, a dimension or a metric: (its table's alias, what the YAML has)."""
        out: dict = {}
        if self.peek()[1].upper() in ("PRIVATE", "PUBLIC") and self.peek(1)[0] in ("word", "quoted"):
            out["access_modifier"] = f"{self.peek()[1].lower()}_access"
            self.i += 1
        parts = self.dotted()
        if len(parts) > 2:
            raise DdlError(f"line {self.line()}: {'.'.join(parts)} has more than a table and a name")
        while not self.take("AS"):
            if self.take("LABELS"):
                self.need("=")
                self.skip_group()
                out["labels"] = True
            elif self.take("USING"):
                out["using_relationships"] = self.names()
            elif self.take("NON", "ADDITIVE", "BY"):
                out["non_additive_dimensions"] = []
                self.need("(")
                while True:
                    out["non_additive_dimensions"].append({"dimension": ".".join(self.dotted())})
                    while self.peek()[0] == "word":
                        self.i += 1
                    if not self.take(","):
                        break
                self.need(")")
            else:
                self.fail("AS")
        out.update({"name": parts[-1], "expr": self.expression()})
        return (parts[0] if len(parts) == 2 else None), {**out, **self.about()}


def read(text: str) -> dict:
    """The statement as the YAML's own shape (semantic view YAML specification), or DdlError."""
    text = text.lstrip("\ufeff")
    if not looks(text):
        raise DdlError("it does not start with CREATE SEMANTIC VIEW")
    r = _Reader(text)
    while not r.take("SEMANTIC", "VIEW"):
        r.i += 1
    r.take("IF", "NOT", "EXISTS")
    doc: dict = {"name": r.dotted()[-1], "tables": [], "relationships": [], "metrics": []}
    if r.is_("IMPORTS"):
        raise DdlError("it imports from another semantic view, whose tables are not in this file")
    if r.take("TABLES"):
        doc["tables"] = r.each(r.table)
    by = {}
    for t in doc["tables"]:
        if t["name"].lower() in by:
            raise DdlError(f"two tables are named {t['name']}")
        by[t["name"].lower()] = t
    if not by:
        raise DdlError("it names no TABLES")
    if r.take("RELATIONSHIPS"):
        for x in r.each(r.relationship):
            right = by.get(x["right_table"].lower()) or {}
            theirs = x["right"] if x["right"] is not None else (right.get("primary_key") or {}).get("columns") or []
            pairs = [{"left_column": a, "right_column": b} for a, b in zip(x["left"], theirs)] if len(theirs) == len(x["left"]) or x["kind"] else []
            if x["kind"] and pairs:
                pairs[-1]["type"] = x["kind"]
            doc["relationships"].append({"name": x["name"], "left_table": (by.get(x["left_table"].lower()) or {"name": x["left_table"]})["name"],
                                         "right_table": right.get("name") or x["right_table"], "relationship_columns": pairs})
    for clause, key in (("FACTS", "facts"), ("DIMENSIONS", "dimensions"), ("METRICS", "metrics")):
        if not r.take(clause):
            continue
        for alias, e in r.each(r.entry):
            if alias is None:
                if key != "metrics":
                    raise DdlError(f"{e['name']} in {clause} names no table")
                doc["metrics"].append(e)
            elif alias.lower() not in by:
                raise DdlError(f"{alias}.{e['name']} names a table that is not in TABLES")
            else:
                by[alias.lower()][key].append(e)
    while r.i < len(r.t) and not r.take(";"):
        if r.take("COMMENT"):
            r.need("=")
            doc["description"] = r.string()
        elif r.take("WITH", "TAG") or r.take("TAG"):
            r.skip_group()
            doc["tag"] = True
        elif r.take("AI_VERIFIED_QUERIES"):
            r.skip_group()
            doc["ai_verified_queries"] = True
        elif r.take("AI_SQL_GENERATION") or r.take("AI_QUESTION_CATEGORIZATION"):
            doc[r.peek(-1)[1].lower()] = True
            r.string()
        elif r.take("MAX_STALENESS"):
            r.need("=")
            r.string()
        elif r.take("EXECUTE", "AS"):
            r.name()
        elif not r.take("COPY", "GRANTS"):
            r.fail("a clause of CREATE SEMANTIC VIEW or the end")
    if r.i < len(r.t):
        raise DdlError(f"line {r.line()}: one statement per file")
    return doc
