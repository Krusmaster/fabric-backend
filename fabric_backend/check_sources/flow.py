"""The steps of /check's panel for Snowflake, Databricks, MySQL and MariaDB (round CHKSRC1). Each of those databases is
a Database: one small module that says how its names are quoted, what its catalog query is, which types compare, which
keys it enforces and what its SQL to add a key looks like. Everything else is here, once.

    map      the pasted export -> tables, keys and links, each with its rule or "declared", and what can be counted
    count    the parts the person ticked -> one or more queries that count them, numbers only
    result   the pasted counts -> each key and link: holds, broken (by how many rows) or not counted, and SQL to review

The plan is migrate/plan.model's (declared keys first, then the rules of infer.py) and the parts are
migrate/dbcount.parts', as for PostgreSQL. The export and the counts have a form of their own here: one cell each, short
enough to copy from a result grid, closed by an end mark so that a cut copy is seen.

How a link is counted: the pointing table LEFT JOIN the target's distinct keys with how many rows each has. So a row is
never counted twice, a row without a value is counted apart (empty), a composite value with a part missing too (partly),
a row that finds nothing is an orphan, and a row that finds more than one row is counted as many: a join would repeat it.
"""
from __future__ import annotations

import json
import re

from . import common
from .common import Refused, count_of

FORMAT = "krusgraph-check-export"
MARK = "krusgraph-check-1"
MAX_PARTS = 40                          # keys and links in one counting query: more are written as query 2, 3, ...
MAX_TICKED = 40                         # ticked for the person: one query to begin with
ROWS = {"tables": 4, "columns": 6, "keys": 6, "links": 7}      # the lists of the export and how long each row is
_START = re.compile(r'\{\s*"format"\s*:\s*"' + FORMAT + '"')
_LINE = re.compile(re.escape(MARK) + r"\|([0-9a-f]{8}-[0-9a-f]{12})\|([tkl][1-9]\d{0,5}|q[1-9]\d{0,3}of[1-9]\d{0,3})\|((?:[a-z]+=\d{1,19}\|)*)end=1(?!\d)", re.ASCII)
METRICS = {"key": ("rows", "nulls", "distinct"), "link": ("rows", "empty", "partly", "orphans", "many")}
MORE_SECRETS = (
    ("a connection string", re.compile(r"\b(?:mysql|mariadb|snowflake|databricks)(?:\+\w+)?://|\bjdbc:\w+:", re.I)),
    ("a Databricks token", re.compile(r"\bdapi[0-9a-f]{32}\b", re.I)),
)


class Database:
    """What one database says for itself. `r` is the Read of one export, `t` a migrate.metadata.SrcTable of it."""
    id = label = ""
    name_bytes = 255                    # the longest constraint name
    big = 1_000_000                     # rows by the database's own number from which a part is not ticked
    show_limit = None                   # how many rows a SHOW command returns at most, where the keys come from one
    choose = ""                         # what to do when no schema was chosen
    copy_hint = ""                      # how the whole cell is copied in this database's own tools
    bad_name = re.compile(r"(?!)")      # names a tool of this database would change before it runs the query
    errors: tuple = ()                  # (pattern, words): an error message pasted in place of a result
    mixed = ""                          # what the database does with two types that do not compare

    def called(self, r) -> str:
        return self.label

    def select(self, r) -> str:
        """How the counting query begins."""
        return "SELECT"

    def collation(self, column: dict) -> str:
        return column["collation"]

    def quote(self, name: str) -> str:
        raise NotImplementedError

    def table(self, m, name: str) -> str:
        return ".".join(self.quote(n) for n in (m.database, m.schema, name) if n)

    def export_sql(self) -> str:
        raise NotImplementedError

    def kind(self, raw: str, flags: list[str]) -> str | None:
        """table, view, materialized view, external or foreign; None: not a table at all."""
        raise NotImplementedError

    def family(self, raw: str) -> str | None:
        """What the type compares with, or None when its values are not compared as keys."""
        raise NotImplementedError

    def enforces(self, kind: str, flags: list[str]) -> tuple[bool, str]:
        """(whether a declared key of this kind holds for every row, the state in a few words)"""
        return False, "not enforced"

    def text(self, number: str) -> str:
        return number

    def no_key(self, r, x) -> str | None:
        raise NotImplementedError

    def no_link(self, r, x) -> str | None:
        raise NotImplementedError

    def add_key(self, r, x, name: str) -> str:
        return f"ALTER TABLE {self.table(r.m, x.table)}\n  ADD CONSTRAINT {self.quote(name)} PRIMARY KEY ({self.cols(x.columns)});"

    def add_link(self, r, x, columns: list[str], target_columns: list[str], name: str) -> str:
        return (f"ALTER TABLE {self.table(r.m, x.table)}\n  ADD CONSTRAINT {self.quote(name)} FOREIGN KEY ({self.cols(columns)})\n"
                f"  REFERENCES {self.table(r.m, x.target)} ({self.cols(target_columns)});")

    key_words = link_words = ""

    def cols(self, names, alias: str = "") -> str:
        return ", ".join(alias + self.quote(n) for n in names)

    def partial(self, r, rows: dict[str, int]) -> dict[str, str]:
        """{table: why}: the tables of which the counts did not see every row. rows: how many were counted."""
        return {}

    def findings(self, r, broken: list) -> list[str]:
        """What a person should know beside the counts, given the keys and links that do not hold."""
        return []


# ------------------------------------------------------------------------------------------- the pasted export

def _plain(text: str) -> str:
    """Text a client wrote with backslashes (mysql --batch, a value between quotes), read back."""
    return re.sub(r"\\(.)", lambda g: {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(g.group(1), g.group(1)), text, flags=re.S)


def _walk(doc, depth: int = 0):
    """Every export inside parsed JSON, however deep a tool's own JSON export has put it."""
    if depth > 6:
        return
    if isinstance(doc, dict):
        if doc.get("format") == FORMAT:
            yield doc
            return
        doc = list(doc.values())
    if isinstance(doc, list):
        for x in doc[:200]:
            yield from _walk(x, depth + 1)
    elif isinstance(doc, str) and FORMAT in doc[:200]:
        try:
            yield from _walk(json.loads(doc, strict=False), depth + 1)
        except (ValueError, RecursionError):
            return


def find_export(text: str) -> dict | None:
    """The export in what was pasted, whatever the tool put around it: nothing, a header, a CSV's doubled quotes, a
    table's bars, a value between quotes, a tool's own JSON."""
    try:
        for doc in _walk(json.loads(text, strict=False)):
            return doc
    except (ValueError, RecursionError):
        pass
    read = json.JSONDecoder(strict=False)
    for form in (lambda t: t, lambda t: t.replace('""', '"'), _plain):
        body = form(text)
        for g in _START.finditer(body):
            try:
                doc, _ = read.raw_decode(body, g.start())
            except (ValueError, RecursionError):
                continue
            if "end" in doc:
                return doc
    return None


def _word(v) -> str:
    """One cell of a list: text, or a number or nothing as text. Anything else is not what the query writes."""
    if v is None:
        return ""
    if isinstance(v, bool) or not isinstance(v, (str, int, float)):
        raise ValueError("it holds something the query does not write")
    return v if isinstance(v, str) else str(v)


def _whole(v, what: str) -> int | None:
    v = _word(v).strip()
    if not v:
        return None
    if not re.fullmatch(r"\d{1,19}(\.0+)?", v):
        raise ValueError(f"{what} is not a whole number")
    return int(v.split(".")[0])


def _export(db: Database, text, labels: dict[str, str]) -> dict:
    text = common.checked(text, MORE_SECRETS)
    doc = find_export(text)
    if doc is not None:
        if doc.get("engine") != db.id:
            name = labels.get(str(doc.get("engine")))
            raise Refused("wrong", f"This is the result of the {name} query. Choose {name} at the top, and paste it there." if name else
                          f"This result is from another kind of database. This step reads {db.label}.")
        return doc
    if MARK + "|" in text:
        raise Refused("wrong", "This is the result of the counting query. Paste it in step 3; this box takes the first query's result.")
    if "krusgraph-db-export" in text:
        raise Refused("wrong", f"This is the result of another query. Run the one in step 1 for {db.label} and paste what it returns.")
    if FORMAT in text:
        raise Refused("wrong", "The start of the result is here, but it is cut or changed. " + db.copy_hint)
    _refuse_error(db, text)
    raise Refused("wrong", "This is not the result of the query in step 1. Run that query unchanged and paste the one cell it returns.")


def _refuse_error(db: Database, text: str) -> None:
    if len(text) > 20_000:
        return
    for rx, says in db.errors:
        if rx.search(text):
            raise Refused("wrong", says)
    if re.search(r"\berror\b|\bSQLSTATE\b", text, re.I):
        raise Refused("wrong", "This looks like an error message from your tool, not a result. Read what it says, and check that the whole query was copied and run.")


class Read(common.Reading):
    """One pasted export with its plan and its parts."""
    ticked = MAX_TICKED

    def __init__(self, db: Database, text, labels: dict[str, str] | None = None):
        from ..migrate import dbcount, dbexport, plan
        from ..migrate import metadata as md
        self.db, self.big = db, db.big
        top = _export(db, text, labels or {})
        body = top.get("export")
        if set(top) != {"format", "version", "engine", "export", "end"} or not isinstance(body, dict) or \
                set(body) != {"at", "n", *ROWS} or not isinstance(body["at"], list) or len(body["at"]) != 3:
            raise ValueError("it does not have the entries the query writes")
        if top["version"] != 1:
            raise ValueError("it was made by another version of the query. Copy the query again and run it")
        lists = {}
        for name, size in ROWS.items():
            rows = body[name]
            if not isinstance(rows, list) or any(not isinstance(x, list) or len(x) != size for x in rows):
                raise ValueError(f"its list of {name} is not as the query writes it")
            lists[name] = [[_word(v) for v in x] for x in rows]
        said = body["n"]
        if not isinstance(said, list) or [_whole(v, "a count") for v in said] != [len(lists[k]) for k in ROWS]:
            raise Refused("wrong", "The result is not whole: the database counted more names than are in it. " + db.copy_hint)
        self.server, database, schema = (_word(v) for v in body["at"])
        if not schema:
            raise Refused("wrong", "No schema was chosen when the query ran. " + db.choose)
        most = max([0] + [sum(1 for k in lists["keys"] if k[2].upper() == kind) for kind in ("PRIMARY KEY", "UNIQUE")] + [len(lists["links"])])
        if db.show_limit and most >= db.show_limit:
            raise Refused("wrong", f"{db.label} returns at most {db.show_limit} rows of keys, so some may be missing. Run the query on a schema with fewer tables.")
        if not lists["tables"]:
            raise Refused("wrong", f"The query found no table in {schema}, or your role may not see them. " + db.choose)
        if why := md.too_many([{"table_name": t[0]} for t in lists["tables"]], [{"table_name": c[0]} for c in lists["columns"]]):
            raise ValueError(why)
        self.m = m = dbexport.ExportModel(source=db.id, schema=schema, files=list(ROWS), database=database or None)
        self._tables(m, lists, dbexport, md)
        self.p, self.cand = plan.model(m)
        planned = {t.name for t in self.p.schema}
        for t in m.tables.values():
            if t.kind != "view" and t.name not in planned:
                m.ignored.append({"what": f"table {t.name}", "why": "it has no columns in the result" if not t.columns else
                                  "its name holds a line break or another sign that cannot be planned with; look at it by hand"})
        self.parts = dbcount.parts(m, self.p)
        for x in self.parts:
            x.left_out = self._cannot(x)

    def _tables(self, m, lists, dbexport, md) -> None:
        db = self.db
        flags = {t[0]: [f for f in t[3].split(",") if f] for t in lists["tables"]}
        kinds = {t[0]: db.kind(t[1].upper(), flags[t[0]]) for t in lists["tables"]}
        tables = [{"table_name": t[0], "raw": t[1], "row_count": t[2]} for t in sorted(lists["tables"]) if kinds[t[0]]]
        columns = [{"table_name": c[0], "ordinal_position": _whole(c[1], "a column's place") or 0, "column_name": c[2], "data_type": c[3],
                    "nullable": c[4].upper() != "NO", "collation": c[5]} for c in lists["columns"] if kinds.get(c[0])]
        cons, skipped = [], set()
        for k in sorted(lists["keys"], key=lambda k: (k[0], k[1], k[2], _whole(k[3], "a key's place") or 0)):
            if not k[4]:                                                  # MySQL: a unique index on an expression
                skipped.add((k[0], k[1]))
            cons.append({"table_schema": m.schema, "table_name": k[0], "constraint_name": k[1], "constraint_type": k[2].upper(), "column_name": k[4],
                         "ordinal_position": _whole(k[3], "a key's place") or 0, "flag": k[5]})
        for table, name in sorted(skipped):
            m.ignored.append({"what": f"unique index {name} on {table}", "why": "it is built on an expression, not on columns alone, so it is not a key of them"})
        cons = [c for c in cons if (c["table_name"], c["constraint_name"]) not in skipped]
        for f in sorted(lists["links"], key=lambda f: (f[0], f[1], _whole(f[2], "a link's place") or 0)):
            cons.append({"table_schema": m.schema, "table_name": f[0], "constraint_name": f[1], "constraint_type": "FOREIGN KEY", "column_name": f[3],
                         "ordinal_position": _whole(f[2], "a link's place") or 0, "ref_schema": f[4] or None, "ref_table": f[5] or None,
                         "ref_column": f[6] or None, "flag": ""})
        m.layout, m.n_objects = columns, len(tables)
        tables, columns, cons = dbexport._one_spelling(m, tables, columns, cons)
        self.doc = {"constraints": cons}
        for t in tables:
            m.tables[t["table_name"]] = md.SrcTable(schema=m.schema, name=t["table_name"], raw_type=t["raw"], kind=kinds[t["table_name"]],
                                                    row_count=_whole(t["row_count"], "a number of rows"), flags=flags[t["table_name"]])
        self.types: dict = {}
        for c in sorted(columns, key=lambda c: (c["table_name"], c["ordinal_position"])):
            t = m.table(c["table_name"])
            if t is None:
                continue
            self.types[t.name, c["column_name"].lower()] = c
            t.columns.append(md.SrcColumn(c["column_name"], re.sub(r"\s+UNSIGNED\b", "", c["data_type"].upper()), c["nullable"]))
        self._constraints(m, cons, md)

    def _constraints(self, m, cons, md) -> None:
        groups: dict = {}
        for c in cons:
            groups.setdefault((c["table_name"], c["constraint_name"], c["constraint_type"]), []).append(c)
        for (table, name, kind), rows in groups.items():
            t = m.table(table)
            if t is None:
                m.ignored.append({"what": f"{kind} {name} on {table}", "why": "its table is not in the list of tables"})
                continue
            holds, state = self.db.enforces(kind, t.flags)
            cols = [c["column_name"] for c in rows]
            entry = {"table": t.name, "constraint": name or None, "type": kind, "columns": cols, "enforced": holds, "state": state,
                     "flag": next((c["flag"] for c in rows if c["flag"]), "")}
            m.constraints.append(entry)
            if kind == "FOREIGN KEY":
                ref, where = rows[0]["ref_table"], rows[0]["ref_schema"]
                entry.update(ref_table=ref, ref_columns=[c["ref_column"] for c in rows])
                md._add_fk(m, t.name, name, ref, where, [(c["ordinal_position"], c["column_name"], c["ref_column"]) for c in rows])
            elif kind == "PRIMARY KEY":
                t.primary_key = cols
            else:
                t.uniques.append(cols)

    def raw(self, table: str, column: str) -> dict:
        return self.types.get((self.m.table(table).name, column.lower())) or {"data_type": "", "nullable": True, "collation": ""}

    def settled(self, x) -> bool:
        return x.sure

    def tick_first(self, parts: list[dict]) -> list[dict]:
        return sorted(parts, key=lambda c: c["kind"] != "link")           # a link's count says the most

    def _cannot(self, x) -> str | None:
        """Why the part cannot be counted: in one query, one refusal by the database would stop them all."""
        from ..migrate import dbcount
        db, names = self.db, [self.m.schema, self.m.database or "", x.table, *x.columns, x.target or "", *x.target_columns]
        if any(ord(ch) < 32 or ord(ch) in (127, 0x85, 0x2028, 0x2029) for n in names for ch in n):
            return dbcount._bad_name("\n")
        if any(db.bad_name.search(n) for n in names):
            return f"a name in it holds signs that {db.label}'s own tools read as a parameter: count it by hand"
        for n in x.tables:
            t = self.m.table(n)
            if t.kind == "foreign":
                return "a foreign table: its rows are in another system; count it there"
            if "row filter" in t.flags:
                return f"{t.name} has a row filter: you may see only some of its rows, and the count would then be too low without saying so"
        for table, cols in ((x.table, x.columns), (x.target, x.target_columns)):
            for c in cols:
                if db.family(self.raw(table, c)["data_type"]) is None:
                    return f"{c} is of type {self.raw(table, c)['data_type'].lower() or 'unknown'}, which is not compared as a key"
        for a, b in zip(x.columns, x.target_columns):
            s, t = self.raw(x.table, a), self.raw(x.target, b)
            if db.family(s["data_type"]) != db.family(t["data_type"]):
                return f"{a} is {s['data_type'].lower()} and {b} is {t['data_type'].lower()}: {db.mixed}"
            s, t = db.collation(s), db.collation(t)
            if s and t and s != t:
                return f"{a} has the collation {s} and {b} has {t}: {self.called()} can refuse to compare the two, so count it by hand"
        return None

    def called(self) -> str:
        return self.db.called(self)

    def cost(self, x) -> str:
        def size(name: str) -> str:
            n = self.m.table(name).row_count
            return name if n is None else f"{name} (about {count_of(n, 'row')})"
        if x.kind == "key":
            return f"reads {size(x.table)} once"
        return f"reads {size(x.table)} twice" if x.target == x.table else f"reads {size(x.table)} and {size(x.target)}"


# ------------------------------------------------------------------------------------------- 2. the map

def map_step(db: Database, text, labels=None) -> dict:
    r = Read(db, text, labels)
    return {**common.map_answer(r), "label": r.called(), "max_parts": MAX_PARTS}


# ------------------------------------------------------------------------------------------- 3. the counting queries

def _c(text: str) -> str:
    """Words for a -- comment. Some clients look for quotes and semicolons inside comments too, so none is left."""
    return re.sub(r"[^\w\s().,>\-]", "_", re.sub(r"\s+", " ", common.comment(text)))


def _tag(r: Read) -> str:
    from ..migrate import dbcount
    return "-".join(dbcount.fingerprint(r.m, r.parts))


def _part_sql(r: Read, tag: str, x) -> str:
    db = r.db
    total = lambda test: f"COALESCE(SUM(CASE WHEN {test} THEN 1 ELSE 0 END), 0)"
    if x.kind == "key":
        keys = [f"k{i}" for i in range(1, len(x.columns) + 1)]
        null = " OR ".join(f"g.{k} IS NULL" for k in keys)
        inner = (f"SELECT COALESCE(SUM(g.n), 0) AS m1, COALESCE(SUM(CASE WHEN {null} THEN g.n ELSE 0 END), 0) AS m2,\n"
                 f"            {total(f'NOT ({null})')} AS m3\n"
                 f"       FROM (SELECT {', '.join(f't.{db.quote(c)} AS {k}' for c, k in zip(x.columns, keys))}, COUNT(*) AS n\n"
                 f"               FROM {db.table(r.m, x.table)} t GROUP BY {db.cols(x.columns, 't.')}) g")
    else:
        keys = [f"k{i}" for i in range(1, len(x.columns) + 1)]
        s = [f"s.{db.quote(c)}" for c in x.columns]
        full = " AND ".join(f"{c} IS NOT NULL" for c in s)
        none = " AND ".join(f"{c} IS NULL" for c in s)
        partly = total(f"NOT ({full}) AND NOT ({none})") if len(s) > 1 else "0"
        inner = (f"SELECT COUNT(*) AS m1, {total(none)} AS m2, {partly} AS m3,\n"
                 f"            {total(f'{full} AND p.n IS NULL')} AS m4, {total('p.n > 1')} AS m5\n"
                 f"       FROM {db.table(r.m, x.table)} s\n"
                 f"       LEFT JOIN (SELECT {', '.join(f't.{db.quote(c)} AS {k}' for c, k in zip(x.target_columns, keys))}, COUNT(*) AS n\n"
                 f"                    FROM {db.table(r.m, x.target)} t GROUP BY {db.cols(x.target_columns, 't.')}) p\n"
                 f"         ON {' AND '.join(f'{c} = p.{k}' for c, k in zip(s, keys))}")
    pairs = ", ".join(f"{chr(39)}|{m}={chr(39)}, {db.text(f'c.m{i}')}" for i, m in enumerate(METRICS[x.kind], 1))
    return f"(SELECT CONCAT('{MARK}|{tag}|{x.id}', {pairs}, '|end=1')\n     FROM ({inner}) c)"


def count_step(db: Database, text, chosen, labels=None) -> dict:
    """The ticked parts as SELECTs of one cell each, at most MAX_PARTS keys and links in one."""
    r = Read(db, text, labels)
    want = {str(c) for c in chosen or ()}
    use = [x for x in common.shown(r) if x.id in want and x.left_out is None]
    if not use:
        raise Refused("empty", "Tick at least one key or link to count.")
    tag, groups = _tag(r), [use[i:i + MAX_PARTS] for i in range(0, len(use), MAX_PARTS)]
    queries = []
    for n, group in enumerate(groups, 1):
        tables = list(dict.fromkeys(t for x in group for t in x.tables))
        arms = [f"'{MARK}|{tag}|q{n}of{len(groups)}|end=1'"]
        arms += [f"-- {x.id}, {x.kind}: {_c(x.name)}\n  --   {_c(r.cost(x))}\n  {_part_sql(r, tag, x)}" for x in group]
        which = f"query {n} of {len(groups)}" if len(groups) > 1 else "the counting query"
        sql = (f"-- Krusgraph, {which}. Only whole numbers come out: no name, and no value from a row.\n"
               f"-- One SELECT, so it changes nothing. It reads {len(tables)} table{'' if len(tables) == 1 else 's'} from end to end.\n"
               f"{db.select(r)} CONCAT_WS(' ',\n  " + ",\n  ".join(arms) + "\n) AS krusgraph_count;\n")
        queries.append({"n": n, "of": len(groups), "sql": sql, "parts": len(group), "tables": tables})
    return {"ok": True, "step": "count", "queries": queries, "parts": len(use), "chosen": [x.id for x in use]}


# ------------------------------------------------------------------------------------------- 4. the result

def _numbers(db: Database, r: Read, text) -> tuple[dict, set[int], int]:
    """({part: {metric: number}}, which queries are there, how many there are) from one or more pasted results."""
    text = common.checked(text, MORE_SECRETS)
    if MARK + "|" not in text:
        if find_export(text) is not None or FORMAT in text:
            raise Refused("wrong", "This is the result of the first query. Paste the result of the counting query here.")
        _refuse_error(db, text)
        raise Refused("wrong", "This is not the result of the query in step 3. Run that query unchanged and paste the one cell it returns.")
    tag, lines = _tag(r), _LINE.findall(text)
    if len(lines) != text.count(MARK + "|"):
        raise Refused("wrong", "The result is cut before its end. " + db.copy_hint)
    if any(t != tag for t, _, _ in lines):
        raise Refused("wrong", "These counts belong to another export: the tables, columns or keys are not the ones pasted in step 1. "
                               "Run the first query again, then count again.")
    kinds, got, seen, of = {x.id: x.kind for x in r.parts}, {}, set(), 1
    for _, part, pairs in lines:
        if part[0] == "q":
            n, of = (int(v) for v in part[1:].split("of"))
            seen.add(n)
            continue
        v = {k: int(n) for k, n in (p.split("=") for p in pairs.strip("|").split("|") if p)}
        want = METRICS.get(kinds.get(part, ""))
        if want is None or tuple(v) != want or v["rows"] < (v["nulls"] + v["distinct"] if "nulls" in v else
                                                              v["empty"] + v["partly"] + v["orphans"] + v["many"]):
            raise ValueError(f"part {part} does not have the numbers the query writes")
        if got.setdefault(part, v) != v:
            raise Refused("wrong", f"{part} is there twice, with different numbers: two runs are pasted. Keep the result of one run.")
    return got, seen, of


def _digits(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _says_key(x, v: dict) -> tuple[str, str]:
    extra, filled = v["rows"] - v["nulls"] - v["distinct"], v["rows"] - v["nulls"]
    if not v["rows"]:
        return "not_counted", "the table is empty, so nothing shows whether the key holds"
    if not extra and not v["nulls"]:
        return "holds", "unique and filled in " + ("its one row" if v["rows"] == 1 else f"all {count_of(v['rows'], 'row')}")
    if not extra and x.declared == "UNIQUE" and filled:                   # a unique key lets rows without a value in
        return "holds", f"unique in the {count_of(filled, 'row')} that ha{'s' if filled == 1 else 've'} a value; {count_of(v['nulls'], 'row')} ha{'s' if v['nulls'] == 1 else 've'} none, which a unique key allows"
    bits = [f"{count_of(extra, 'row')} repeat{'s' if extra == 1 else ''} a key another row already has"] if extra else []
    bits += [f"{count_of(v['nulls'], 'row')} ha{'s' if v['nulls'] == 1 else 've'} an empty key"] if v["nulls"] else []
    return "broken", f"{' and '.join(bits)}, of {count_of(v['rows'], 'row')} in {x.table}"


def _says_link(x, v: dict) -> tuple[str, str]:
    filled, apart = v["rows"] - v["empty"] - v["partly"], []
    if v["empty"]:
        apart.append(f"{count_of(v['empty'], 'row')} ha{'s' if v['empty'] == 1 else 've'} no value there, which is not an error in itself")
    if v["partly"]:
        apart.append(f"{count_of(v['partly'], 'row')} ha{'s' if v['partly'] == 1 else 've'} only a part of the value")
    tail = ". " + ", and ".join(apart) if apart else ""
    if not filled:
        return "not_counted", "no row has a whole value in it, so nothing shows whether the link holds" + tail
    bits = []
    if v["orphans"]:
        bits.append(f"{_digits(v['orphans'])} of {count_of(filled, 'row')} in {x.table} point{'s' if v['orphans'] == 1 else ''} at a row in {x.target} that is not there")
    if v["many"]:
        bits.append(f"{_digits(v['many'])} of {count_of(filled, 'row')} in {x.table} find{'s' if v['many'] == 1 else ''} more than one row in {x.target}, so a total is counted more than once")
    if bits:
        return "broken", "; ".join(bits) + tail
    return "holds", f"{'the one row' if filled == 1 else 'all ' + count_of(filled, 'row')} in {x.table} with a value find{'s its' if filled == 1 else ' their'} row in {x.target}{tail}"


def result_step(db: Database, text, counts, chosen=None, labels=None) -> dict:
    r = Read(db, text, labels)
    got, seen, of = _numbers(db, r, counts)
    want = [x.id for x in r.parts if x.id in {str(c) for c in chosen or ()} and x.left_out is None] or list(got)
    lacking = [i for i in want if i not in got]
    gone = [n for n in range(1, of + 1) if n not in seen]
    missing = None
    if gone:
        missing = f"The result of query {' and '.join(map(str, gone))} of {of} is not pasted yet. Paste it under the other{'s' if len(seen) > 1 else ''} and read the counts again."
    elif lacking:
        raise Refused("wrong", f"{count_of(len(lacking), 'count')} of {len(want)} {'is' if len(lacking) == 1 else 'are'} missing: the result is cut, or it is from before you changed what is ticked. " + db.copy_hint)
    items, by = [], {x.id: x for x in common.shown(r)}
    partial, broken = db.partial(r, {by[i].table: v["rows"] for i, v in got.items() if i in by}), []
    for x in by.values():
        v = got.get(x.id)
        if v is None:
            status, says = "not_counted", x.left_out or ("not in the counts; your database enforces it itself" if r.settled(x) else "not in the counts")
        else:
            status, says = (_says_key if x.kind == "key" else _says_link)(x, v)
            if status == "broken":
                broken.append(x)
            if status == "broken" and x.declared:
                says += f". It is declared, and {r.called()} " + ("has not checked the rows that were loaded while its checks were off" if x.state == "old rows not checked" else "does not enforce it")
            if status == "holds" and (unseen := sorted(set(partial) & set(x.tables))):
                status, says = "not_counted", f"{says}, but not every row of {' and '.join(unseen)} was seen"
        items.append({"id": x.id, "kind": x.kind, "what": x.name, "status": status, "says": says, "rule": r.rule(x.rule, x.table), "table": x.table,
                      "link": {"source": x.table, "source_cols": x.columns, "target": x.target} if x.kind == "link" else None, "counted": v})
    order = {"broken": 0, "holds": 1, "not_counted": 2}
    items.sort(key=lambda i: order[i["status"]])
    n = {s: sum(1 for i in items if i["status"] == s) for s in order}
    return {"ok": True, "step": "result", "says": f"{n['holds']} hold, {n['broken']} {'is' if n['broken'] == 1 else 'are'} broken, {n['not_counted']} {'is' if n['not_counted'] == 1 else 'are'} not counted.",
            "counts": n, "items": items, "findings": list(partial.values()) + db.findings(r, broken), "missing": missing, **_review(r, {i["id"]: i["status"] for i in items}, got)}


# ------------------------------------------------------------------------------------------- SQL to review

def name_for(r: Read, used: set[str], words: list[str], kind: str) -> str:
    base = "_".join(words + [kind])
    return common.fit(base.upper() if words[0].isupper() else base, used, r.db.name_bytes)


def _review(r: Read, status: dict[str, str], got: dict) -> dict:
    """{sql, look, not_proposed}: each statement is about one key or link that was counted. None deletes or changes a row."""
    db, low = r.db, lambda cs: tuple(sorted(c.lower() for c in cs))
    used = {c["constraint"] for c in r.m.constraints if c["constraint"]}
    keyed = {(c["table"], low(c["columns"])): c["columns"] for c in r.m.constraints if c["type"] != "FOREIGN KEY" and c["flag"] != "prefix"}
    keys, links, no, look = [], [], [], []
    for x in r.parts:
        if x.kind != "key" or status.get(x.id) != "holds" or x.declared:
            continue
        if why := db.no_key(r, x):
            no.append(f"{x.name}: {why}")
            continue
        keys.append(f"-- {_c(x.name)}: counted, unique and filled in every row\n" + db.add_key(r, x, name_for(r, used, [x.table], "pk")))
        keyed[x.table, low(x.columns)] = x.columns
    for x in r.parts:
        if x.kind != "link" or status.get(x.id) != "holds" or x.declared:
            continue
        why = db.no_link(r, x)
        if why is None and (x.target, low(x.target_columns)) not in keyed:
            why = f"it needs a primary key on {x.target}({', '.join(x.target_columns)}), and there is none that was counted and held"
        if why:
            no.append(f"{x.name}: {why}")
            continue
        place = {c.lower(): i for i, c in enumerate(keyed[x.target, low(x.target_columns)])}      # in the order of the key it points at
        pairs = sorted(zip(x.columns, x.target_columns), key=lambda p: place[p[1].lower()])
        links.append(f"-- {_c(x.name)}: counted, every value finds its row\n" + db.add_link(
            r, x, [a for a, _ in pairs], [b for _, b in pairs], name_for(r, used, [x.table, *x.columns], "fk")))
    sql = []
    if keys:
        sql.append({"heading": "First: add the keys" if links else "Add the keys", "words": db.key_words, "text": "\n\n".join(keys)})
    if links:
        sql.append({"heading": "Then: add the links" if keys else "Add the links", "words": db.link_words, "text": "\n\n".join(links)})
    repeats = set()
    for x in r.parts:
        v = got.get(x.id)
        if v is None:
            continue
        if x.kind == "key" and v["rows"] - v["distinct"]:
            look.append({"what": x.name, "sql": _repeats_sql(r, x.table, x.columns, v["nulls"] > 0)})
            repeats.add((x.table, low(x.columns)))
        if x.kind == "link" and v["orphans"]:
            mine = [c for c in (r.p.keys.get(x.table, ([], ""))[0]) if c not in x.columns]
            on = " AND ".join(f"t.{db.quote(b)} = s.{db.quote(a)}" for a, b in zip(x.columns, x.target_columns))
            look.append({"what": x.name, "sql": f"-- {_c(x.name)}: the rows that point at nothing\nSELECT {db.cols(mine + x.columns, 's.')}\n  FROM {db.table(r.m, x.table)} s\n"
                         f" WHERE {' AND '.join(f's.{db.quote(c)} IS NOT NULL' for c in x.columns)}\n"
                         f"   AND NOT EXISTS (SELECT 1 FROM {db.table(r.m, x.target)} t WHERE {on})\n LIMIT {common.LIST_LIMIT};"})
        if x.kind == "link" and v["many"] and (x.target, low(x.target_columns)) not in repeats:
            repeats.add((x.target, low(x.target_columns)))
            look.append({"what": f"{x.target}({', '.join(x.target_columns)})", "sql": _repeats_sql(r, x.target, x.target_columns, False)})
    return {"sql": sql, "look": look, "not_proposed": no}


def _repeats_sql(r: Read, table: str, columns: list[str], empty: bool) -> str:
    db = r.db
    null = " OR " + " OR ".join(f"{db.quote(c)} IS NULL" for c in columns) if empty else ""
    return (f"-- {_c(table)}: the keys that more than one row has{', or that are empty' if empty else ''}\nSELECT {db.cols(columns)}, COUNT(*) AS rows_with_it\n"
            f"  FROM {db.table(r.m, table)}\n GROUP BY {db.cols(columns)}\nHAVING COUNT(*) > 1{null}\n ORDER BY COUNT(*) DESC\n LIMIT {common.LIST_LIMIT};")
