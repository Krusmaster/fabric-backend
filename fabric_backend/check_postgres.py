"""SUPA1 (29 December 2026): /check for a Supabase project or any PostgreSQL database, without Fabric and without a
sign-in, behind KRUSGRAPH_CHECK_POSTGRES (off by default: /check is then byte for byte as before).

The person runs a query in their own SQL editor and pastes its one result; nothing here opens a connection, and this
module runs in the visitor's browser (static/postgres/postgres.js asks /check's own worker, which calls answer()):

    step "map"     the pasted export -> tables, keys and links, each with its rule or "declared", and what can be counted
    step "count"   the parts the person ticked -> one query that counts them, numbers only
    step "result"  the pasted counts -> each key and link: holds, broken (by how many rows) or not counted, and SQL to
                   review: the keys that are missing, counted and held, and a query that lists what is broken

There is no second reader, planner or counter here. The export script, its reader and its limits are
migrate/dbexport.py's, the plan is migrate/plan.model's (declared keys first, then the rules of infer.py), and the
counts, their lines, their binding to this very export and their words are migrate/dbcount.py's. New here: the export as
one SELECT without its transaction, the parts as one SELECT with one cell (an SQL editor shows the last result only),
what an editor's "copy as" wraps around that cell, and the SQL to review.

The SQL to review never deletes and never changes a row. PostgreSQL's ALTER TABLE page (the "NOT VALID" notes, read 29
December 2026 for versions 17 and 18): a foreign key added NOT VALID is applied to new rows without a scan of the old
ones, and VALIDATE CONSTRAINT then checks those under a lock that lets writers go on; up to version 17 a partitioned
table does not take NOT VALID. docs/CHECK-POSTGRES.md has the sources and what was run.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re

ENV = "KRUSGRAPH_CHECK_POSTGRES"
ON = ("1", "true", "yes", "on")
STATIC_SUB = "postgres"                 # fabric_backend/static/postgres/: pages.asset_version hashes the top level only
DOCS = "/docs/systems/postgresql#supabase-and-postgresql-without-fabric"
BIG = 1_000_000                         # estimated rows from which a part is not ticked for the person
MAX_PARTS = 100                         # parts in one counting query: about 1.3 KB of SQL each, and one query has to finish
MAP_TABLES = 24                         # the ring the map draws stays readable up to here
LIST_LIMIT = 100                        # rows the query that lists broken rows returns
HIDDEN = "krusgraph-hidden-1"
_HIDDEN = re.compile(r"^krusgraph-hidden-1\|([tkl]\d+(?:,[tkl]\d+)*)?$", re.ASCII)
NAME_BYTES = 63                         # PostgreSQL cuts a longer name


def on() -> bool:
    """KRUSGRAPH_CHECK_POSTGRES, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


# ------------------------------------------------------------------------------------------- the page

BOX_BEFORE = '\n    <div class="check-box" id="check-drop"'
SCRIPT_BEFORE = '<script type="module" src="/static/check.js'
WORKER_AT = '    if (kind === "build") {'
# the worker's branch for this panel; it is added to /check/worker.js while the switch is on, so check-worker.js (and with
# it the site's asset version) is the same with the switch off
WORKER_JS = """    if (kind === "postgres") {               // SUPA1: a pasted PostgreSQL export or its counts (check_postgres.answer)
      py.globals.set("pg_ask", JSON.stringify(event.data.ask || {}));
      const said = py.runPython("import json\\nfrom fabric_backend.check_postgres import answer\\njson.dumps(answer(json.loads(pg_ask)), default=str)");
      py.globals.delete("pg_ask");
      self.postMessage({ id, ok: true, result: JSON.parse(said) });
      return;
    }
"""
_V: str | None = None


def version() -> str:
    """Short hash of this panel's own files and its worker branch, for their ?v=."""
    global _V
    if _V is None:
        from .pages import STATIC_DIR
        h = hashlib.sha256(WORKER_JS.encode())
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def worker_js(text: str) -> str:
    """/check/worker.js with this panel's branch in place, or unchanged while the switch is off."""
    return text.replace(WORKER_AT, WORKER_JS + WORKER_AT, 1) if on() else text


def panel_html() -> str:
    copy = lambda target, words: f'<button type="button" class="btn ghost small" data-copy="{target}">{words}</button>'
    return f"""    <details class="pg" id="postgres">
      <summary><strong>Supabase or PostgreSQL?</strong> <span>See the keys, the links and what is broken, with two queries you run yourself</span></summary>
      <div class="pg-in">
        <p>No sign-in, and nothing to connect: {{{{PRODUCT}}}} never asks for a password, a key or a connection string. It also reads the database behind a Lovable app, when you can open that database's SQL editor.</p>
        <h2 class="h3">1. Run this query</h2>
        <p>In Supabase, open <strong>SQL Editor</strong>, paste it and run it. It returns one cell. In another editor, or psql, it is the same query.</p>
        <pre class="pg-sql" tabindex="0" role="group" aria-label="The first query"><code id="pg-sql1">{html.escape(export_sql(), quote=False)}</code></pre>
        {copy("#pg-sql1", "Copy the query")}
        <p class="muted tiny">It reads names and types of tables and columns, the keys you have declared, and PostgreSQL's own estimate of the number of rows, in the schema <code>public</code>. It reads no row and changes nothing.</p>
        <h2 class="h3">2. Paste the result</h2>
        <p id="pg-paste1-help">Copy the result with the editor's own button (in Supabase: <strong>Export</strong>, then <strong>Copy as JSON</strong>) and paste it here.</p>
        <label for="pg-paste1" class="check-paste-label">The result of the first query</label>
        <textarea id="pg-paste1" rows="4" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="pg-paste1-help pg-err1" data-max="{_limit()}"></textarea>
        <p class="pg-err" id="pg-err1" role="alert"></p>
        <button type="button" class="btn primary small" id="pg-go1">Show the map</button>
        <p class="pg-private"><strong>Where it is read:</strong> in this browser tab, by the engine this page has downloaded. What you paste is not sent to {{{{DOMAIN}}}} or to anyone else, and it is not saved: reload the page and it is gone. The page's two anonymous events, described below, are the same with this panel.</p>
        <p class="pg-status" id="pg-status" role="status" aria-live="polite"></p>
        <section id="pg-map-part" aria-labelledby="pg-map-h" hidden>
          <h2 class="h3" id="pg-map-h" tabindex="-1">The map</h2>
          <p id="pg-said"></p>
          <div class="check-map" id="pg-map" role="img" aria-labelledby="pg-map-h pg-said"></div>
          <p class="legend check-legend"><span><i class="l-key"></i> table with a key</span><span><i class="l-nokey"></i> no key</span><span><i class="l-bad"></i> rows that point at nothing</span></p>
          <div id="pg-found"></div>
        </section>
        <section id="pg-count-part" aria-labelledby="pg-count-h" hidden>
          <h2 class="h3" id="pg-count-h">3. Count what holds</h2>
          <p>Names are a guess until the rows are counted. Choose what to count; the query returns numbers only. <strong>It reads the chosen tables from end to end, and on a large table that can take time and load.</strong> An editor stops a query that runs too long: then choose fewer, and count the rest in a second query.</p>
          <div id="pg-choose"></div>
          <button type="button" class="btn primary small" id="pg-go2">Write the counting query</button>
          <p class="pg-err" id="pg-err2" role="alert"></p>
          <div id="pg-counting" hidden>
            <pre class="pg-sql" tabindex="0" role="group" aria-label="The counting query"><code id="pg-sql2"></code></pre>
            {copy("#pg-sql2", "Copy the counting query")}
            <label for="pg-paste2" class="check-paste-label">The result of the counting query</label>
            <textarea id="pg-paste2" rows="4" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="pg-err3" data-max="{_limit()}"></textarea>
            <p class="pg-err" id="pg-err3" role="alert"></p>
            <button type="button" class="btn primary small" id="pg-go3">Read the counts</button>
          </div>
        </section>
        <section id="pg-result-part" aria-labelledby="pg-result-h" hidden>
          <h2 class="h3" id="pg-result-h" tabindex="-1">4. What holds, what is broken, and SQL to review</h2>
          <div id="pg-result"></div>
        </section>
        <p class="muted tiny"><a href="{DOCS}">How this works, and what it does not see</a>. {{{{PRODUCT}}}} is independent and not affiliated with Supabase, Lovable or the PostgreSQL project.</p>
      </div>
    </details>"""


def apply(body: str, head: str) -> tuple[str, str]:
    """/check's rendered body and head with the panel in place, or both unchanged while the switch is off. The script
    stands before check.js: it takes hold of the worker check.js starts, so the engine is loaded once."""
    if not on() or BOX_BEFORE not in body or SCRIPT_BEFORE not in body:
        return body, head
    from .pages import _fill
    v = version()
    body = body.replace(BOX_BEFORE, "\n" + _fill(panel_html()) + BOX_BEFORE, 1)
    body = body.replace(SCRIPT_BEFORE, f'<script src="/static/{STATIC_SUB}/postgres.js?v={v}" defer></script>\n' + SCRIPT_BEFORE, 1)
    body = body.replace('data-worker="/check/worker.js?', f'data-worker="/check/worker.js?pg={v}&amp;', 1)
    return body, (head + "\n" if head else "") + f'<link rel="stylesheet" href="/static/{STATIC_SUB}/postgres.css?v={v}">'


# ------------------------------------------------------------------------------------------- 1. the query to run

def export_sql(schema: str = "public") -> str:
    """dbexport's PostgreSQL export as one SELECT for one schema: an SQL editor shows the last statement's result only,
    so its READ ONLY transaction is left out. The statement itself is dbexport's, unchanged."""
    from .migrate import dbcount, dbexport
    body = dbexport.POSTGRES_SQL.split("BEGIN TRANSACTION READ ONLY;\n", 1)[1].rsplit("COMMIT;", 1)[0].strip()
    head = ("-- Names and types of tables and columns, declared keys, and the row estimates PostgreSQL keeps. No row is read.\n"
            "-- It is one SELECT over PostgreSQL's own catalogs: it changes nothing. Another schema: change 'public' below.\n")
    return head + body.replace("CAST(NULL AS text) AS only_schema", f"CAST({dbcount._lit('postgres', schema).strip()} AS text) AS only_schema")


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


def refuse_secret(text: str) -> None:
    for what, rx in SECRETS:
        if rx.search(text):
            raise Refused("secret", f"This looks like {what}, so it was not read, and the box is emptied. It has not left this browser. "
                                    "Krusgraph never connects to your database and never needs a password, a key or a connection string: "
                                    "paste the result of the query instead.")


def _limit() -> int:
    from .migrate import dbexport
    return dbexport._limit()


def _checked(text) -> str:
    text = text if isinstance(text, str) else ""
    if len(text) > _limit() or len(text.encode("utf-8", "replace")) > _limit():
        raise Refused("too_big", f"That is over {_limit() // (1024 * 1024)} MB, more than one schema's names and keys take. Paste the result of the query only.")
    refuse_secret(text)
    text = text.lstrip("\ufeff").strip()
    if not text:
        raise Refused("empty", "Nothing is pasted yet. Run the query, copy its result and paste it here.")
    return text


def _cells(text: str, column: str) -> list:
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
        old = csv.field_size_limit(_limit() + 1)
        try:
            return [r[0] for r in list(csv.reader(io.StringIO(text)))[1:] if r]
        except csv.Error:
            return []
        finally:
            csv.field_size_limit(old)
    if lines[0].strip().startswith("|") and column in lines[0]:
        cells = [ln.strip().strip("|").strip() for ln in lines[2:]]
        return [re.sub(r"\\([\\|])", r"\1", c.replace("<br>", "\n")) for c in cells if c]
    return [text]


def _export(text) -> dict:
    """The export's one object, or Refused with what to do."""
    text = _checked(text)
    if "krusgraph-count-" in text[:4000] and "krusgraph-db-export" not in text:
        raise Refused("wrong", "This is the result of the second query, the counts. Paste it in step 3; this box takes the first query's result.")
    for cell in _cells(text, "krusgraph_export"):
        if isinstance(cell, str):
            try:
                cell = json.loads(cell)
            except (ValueError, RecursionError):
                continue
        if isinstance(cell, dict) and cell.get("format") == "krusgraph-db-export":
            return cell
    if "krusgraph-db-export" in text:
        raise Refused("wrong", "The start of the result is here, but it is cut or changed. Copy it again with the editor's own copy or export button "
                               "(in Supabase: Export, Copy as JSON), not by marking the text on the screen.")
    raise Refused("wrong", "This is not the result of the query in step 1. Run that query unchanged and paste the one cell it returns.")


# ------------------------------------------------------------------------------------------- 2. the map

_INTS = frozenset(("SMALLINT", "INTEGER", "BIGINT"))
_TEXTS = frozenset(("TEXT", "CHARACTER VARYING"))
_NO_EQUAL = frozenset(("JSON", "XML", "POINT", "POLYGON", "BOX", "LINE", "LSEG", "PATH", "CIRCLE", "TXID_SNAPSHOT", "PG_SNAPSHOT"))


class _Read:
    """One pasted export with its plan and its parts; built again from the text at each step, so nothing is kept."""
    def __init__(self, text):
        from .migrate import dbcount, dbexport, plan
        self.doc = _export(text)
        if self.doc.get("engine") != "postgres":
            raise Refused("wrong", "This export is from another kind of database. This check reads PostgreSQL.")
        if self.doc.get("tables") == []:
            raise Refused("wrong", "The query found no table in that schema. If your tables are in another schema, change 'public' in the query and run it again.")
        self.m = dbexport.read(self.doc, "postgres")
        self.p, self.cand = plan.model(self.m)
        self.parts = dbcount.parts(self.m, self.p)
        for x in self.parts:
            x.left_out = x.left_out or self._cannot(x)

    def type_of(self, table: str, column: str) -> str:
        from .migrate import dbexport
        t = self.m.table(table)
        return next((dbexport._base(c.data_type) for c in t.columns if c.name.lower() == column.lower()), "")

    def _cannot(self, x) -> str | None:
        """Why PostgreSQL would refuse to count the part: in one query, one refusal would stop them all."""
        for c in x.columns:
            if self.type_of(x.table, c) in _NO_EQUAL:
                return f"PostgreSQL does not compare values of type {self.type_of(x.table, c).lower()}"
        for a, b in zip(x.columns, x.target_columns):
            s, t = self.type_of(x.table, a), self.type_of(x.target, b)
            if not (s == t or {s, t} <= _INTS | {"NUMERIC"} or {s, t} <= _TEXTS):
                return f"{a} is {s.lower()} and {b} is {t.lower()}: PostgreSQL does not compare them as they are"
        return None

    def rule(self, rule: str | None, table: str | None = None) -> str:
        from .migrate import metadata
        return "declared" if rule == metadata.rule("postgres") else self.p.label(rule or "K3", table)


# what a key's rule is, in a few words (infer.RULES at length); the links' words are start_flow.RULE_WORDS
KEY_WORDS = {"K2": "named as a key: id, or the table's own name with id, key, code or no", "K4": "a table between others: its references together",
             "K5": "the parent table's key and a line number"}


def _says(rule: str) -> str:
    from .start_flow import RULE_WORDS
    if rule == "declared":
        return "in your database already"
    return KEY_WORDS.get(rule) or RULE_WORDS.get(rule) or "from a list of known tables and keys"


def _outside(r: _Read) -> list[dict]:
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
        g["says"] = ("Supabase keeps the people who sign in there. The key is in place, outside the schema you exported."
                     if g["target"] == "auth.users" else "The key is in place, outside the schema you exported.")
    return out


def _settled(r: _Read, x) -> bool:
    """The database enforces it itself for every row the count would read."""
    return x.state == "enforced" and "inheritance parent" not in r.m.table(x.table).flags


def _shown(r: _Read) -> list:
    """The parts a person can choose: every key and link, but not a second UNIQUE that the database enforces."""
    return [x for x in r.parts if x.kind != "rows" and not (x.id.startswith("k") and _settled(r, x))]


def _countable(r: _Read) -> list[dict]:
    from .migrate import dbcount
    out = []
    for x in _shown(r):
        enforced = _settled(r, x)
        out.append({"id": x.id, "kind": x.kind, "what": x.name, "table": x.table, "rule": r.rule(x.rule, x.table), "enforced": enforced,
                    "cost": dbcount.cost(r.m, x), "why_not": x.left_out, "large": bool(x.estimate and x.estimate >= BIG),
                    "ticked": not (x.left_out or enforced or (x.estimate or 0) >= BIG)})
    for c in [c for c in out if c["ticked"]][MAX_PARTS:]:
        c["ticked"] = False
    return out


def _drawn(tables: list[dict], links: list[dict]) -> list[str]:
    """The tables the map draws: all, or the ones with the most links when they are too many for one picture."""
    if len(tables) <= MAP_TABLES:
        return [t["name"] for t in tables]
    n = {t["name"]: 0 for t in tables}
    for x in links:
        for side in ("source", "target"):
            n[x[side]] = n.get(x[side], 0) + 1
    keep = set(sorted(n, key=lambda t: (-n[t], t))[:MAP_TABLES])
    return [t["name"] for t in tables if t["name"] in keep]


def _map(text) -> dict:
    r = _Read(text)
    p, m = r.p, r.m
    tables = []
    for t in p.schema:
        cols, rule = p.keys.get(t.name, ([], None))
        rule = r.rule(rule, t.name)
        tables.append({"name": t.name, "key": list(cols), "key_rule": rule, "says": _says(rule) if cols else "", "columns": len(t.column_names)})
    states = {x.id: x for x in r.parts}
    links = []
    for x in states.values():
        if x.kind == "link":
            rule = r.rule(x.rule, x.table)
            links.append({"id": x.id, "source": x.table, "source_cols": x.columns, "target": x.target, "target_cols": x.target_columns,
                          "rule": rule, "says": _says(rule), "declared": x.declared is not None, "state": x.state})
    outside = _outside(r)
    into = re.compile(r"points into schema ")
    left = [f"{i['what']}: {i['why']}" for i in m.ignored if not into.search(i["why"])]
    left += [f"{x['object']}: {x['why']}" for x in r.cand["not_applied"]]
    declared = sum(1 for x in links if x["declared"])
    views = sum(1 for t in m.tables.values() if t.kind == "view")
    drawn = _drawn(tables, links)
    unenforced = [x for x in _countable(r) if not x["enforced"]]
    said = f"{len(tables)} table{'' if len(tables) == 1 else 's'} in schema {m.schema}, {sum(1 for t in tables if t['key'])} with a key. " \
           f"{len(links)} link{'' if len(links) == 1 else 's'} between them: {declared} declared in your database, {len(links) - declared} found by a rule."
    if outside:
        said += f" {len(outside)} more link{' points' if len(outside) == 1 else 's point'} outside the schema."
    return {"ok": True, "step": "map", "schema": m.schema, "says": said, "tables": tables, "links": links, "outside": outside,
            "unclear": [{"table": a["table"], "column": a["column"], "candidates": a["candidates"]} for a in p.ambiguous],
            "left_out": left, "views": views, "drawn": drawn, "count": _countable(r), "nothing_open": not unenforced}


# ------------------------------------------------------------------------------------------- 3. the counts

def _c(text: str) -> str:
    """Text for a -- comment: a name can hold a line break, and what follows it would then be run."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text)


def _count(text, chosen) -> dict:
    """The ticked parts as one SELECT with one cell: each part is dbcount's own SELECT, and one more line names the
    parts whose rows row-level security hides from the role, so a part is never counted on fewer rows in silence."""
    from .migrate import dbcount as dc
    r = _Read(text)
    want = {str(c) for c in chosen or ()}
    use = [x for x in r.parts if x.id in want and x.left_out is None]
    if not use:
        raise Refused("empty", "Tick at least one key or link to count.")
    if len(use) > MAX_PARTS:
        raise Refused("too_big", f"{len(use)} are ticked, and one query counts at most {MAX_PARTS}. Count them in turns: paste each result under the one before.")
    tag, layouts, done = "-".join(dc.fingerprint(r.m, r.parts)), dc._layouts(r.m), {}
    name = lambda t: dc._Q["postgres"](r.m.schema) + "." + dc._Q["postgres"](t)
    pick = lambda n, sql: f"SELECT {n} AS n, x.krusgraph_count FROM (\n{sql}\n) x"
    arms = [pick(0, dc._header_sql(r.m, tag))]
    for i, x in enumerate(use, 1):
        arms.append(f"-- {x.id}: {x.kind} {_c(x.name)}\n--   {_c(dc.cost(r.m, x))}\n" + pick(i, dc._part_sql(r.m, tag, x, layouts, done)))
    rls = ",\n    ".join("({}, {})".format(f"'{x.id}'", " OR ".join(f"row_security_active({dc._lit('postgres', name(t)).strip()})" for t in x.tables)) for x in use)
    arms.append(f"SELECT {len(use) + 1}, '{HIDDEN}|' || COALESCE(string_agg(h.part, ',' ORDER BY h.part), '')\n  FROM (VALUES\n    {rls}) h(part, hidden) WHERE h.hidden")
    sql = ("-- Counts only: rows, empty values, repeated keys, and rows that point at nothing. The result holds part numbers and whole numbers,\n"
           "-- no name and no value from a row. One SELECT: it changes nothing, but it reads the tables named below from end to end.\n"
           "SELECT string_agg(r.krusgraph_count, E'\\n' ORDER BY r.n) AS krusgraph_count\nFROM (\n" + "\nUNION ALL\n".join(arms) + "\n) r;\n")
    return {"ok": True, "step": "count", "sql": sql, "parts": len(use)}


def _counted(text: str) -> tuple[str, set[str]]:
    """(dbcount's lines, the parts row-level security hides) from the pasted result or several of them one after another."""
    if "krusgraph-db-export" in text:
        raise Refused("wrong", "This is the result of the first query. Paste the result of the second one, the counts, here.")
    if "krusgraph-count-" not in text:
        raise Refused("wrong", "This is not the result of the query in step 3. Run that query unchanged and paste the one cell it returns.")
    cells = [c for c in _cells(text, "krusgraph_count") if isinstance(c, str)]
    lines, hidden, seen = [], set(), False
    for raw in "\n".join(cells).replace("\\n", "\n").splitlines():
        g = _HIDDEN.match(raw.strip().strip('"'))
        if g:
            seen = True
            hidden |= {x for x in (g.group(1) or "").split(",") if x}
        else:
            lines.append(raw)
    if not seen:
        raise Refused("wrong", "The result is cut before its end. Copy it again with the editor's own copy or export button.")
    return "\n".join(lines), hidden


def _n(n: int, word: str) -> str:
    return f"{n:,} {word}".replace(",", " ") + ("" if n == 1 else "s")


def _result(text, counts) -> dict:
    from .migrate import dbcount
    r = _Read(text)
    lines, hidden = _counted(_checked(counts))
    st = dbcount.status(r.m, r.p, lines)
    if st["result"] != "read":
        raise Refused("wrong", "These counts belong to another export: the tables, columns or keys are not the ones pasted in step 1. "
                               "Run the first query again, then count again.")
    got = {k[2] for k in dbcount.read(lines).lines}
    by = {x.id: x for x in _shown(r)}
    items = []
    for e in st["keys"] + st["links"]:
        x = by.get(e["part"])
        if x is None:
            continue
        e["rule_shown"] = r.rule(x.rule, x.table)
        if x.id in hidden:
            e.pop("counted", None)
            e.update(status="not_counted", says="row-level security hides rows of it from the role that ran the query. Run it as the tables' owner")
        elif e["status"] == "not_counted" and x.id not in got:
            e["says"] = x.left_out or ("not in the counts; your database enforces it itself" if _settled(r, x) else "not in the counts")
        elif x.kind == "link" and "counted" in e and e["counted"]["rows_with_value"]:
            c = e["counted"]
            total = _n(c["rows_with_value"], "row")
            e["says"] = (f"{c['orphans']:,} of {total} in {x.table} point at a row in {x.target} that is not there".replace(",", " ") if c["orphans"]
                         else f"all {total} in {x.table} with a value find their row in {x.target}")
        elif x.kind == "key" and e["status"] == "broken":
            c, bits = e["counted"], []
            if c["duplicates"]:
                bits.append(f"{_n(c['duplicates'], 'row')} repeat a key another row already has")
            if c["nulls"]:
                bits.append(f"{_n(c['nulls'], 'row')} have an empty key")
            e["says"] = f"{' and '.join(bits)}, of {_n(c['rows'], 'row')} in {x.table}"
        elif x.kind == "key" and e["status"] == "holds":
            e["says"] = f"unique and filled in all {_n(e['counted']['rows'], 'row')}"
        items.append({"id": x.id, "kind": x.kind, "what": x.name, "status": e["status"], "says": e["says"], "rule": e["rule_shown"],
                      "link": {"source": x.table, "source_cols": x.columns, "target": x.target} if x.kind == "link" else None, "table": x.table})
    order = {"broken": 0, "holds": 1, "not_counted": 2}
    items.sort(key=lambda i: order[i["status"]])
    n = {s: sum(1 for i in items if i["status"] == s) for s in order}
    return {"ok": True, "step": "result", "says": f"{n['holds']} hold, {n['broken']} are broken, {n['not_counted']} are not counted.", "counts": n,
            "items": items, "findings": st["findings"], **_review(r, {i["id"]: i["status"] for i in items})}


# ------------------------------------------------------------------------------------------- 4. SQL to review

def _fit(name: str, used: set[str]) -> str:
    """A constraint name PostgreSQL does not cut, and that the export does not have already."""
    def cut(s: str, n: int) -> str:
        return s.encode("utf-8")[:n].decode("utf-8", "ignore")
    out = name if len(name.encode("utf-8")) <= NAME_BYTES else cut(name, NAME_BYTES - 9) + "_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    base, i = out, 2
    while out in used:
        tail = f"_{i}"
        out, i = cut(base, NAME_BYTES - len(tail)) + tail, i + 1
    used.add(out)
    return out


def _review(r: _Read, status: dict[str, str]) -> dict:
    """{add, validate, look, not_proposed}: SQL texts (or None), each statement about one key or link that was counted."""
    from .migrate import dbcount
    q = dbcount._Q["postgres"]
    full = lambda t: f"{q(r.m.schema)}.{q(t)}"
    cols = lambda cs, a="": ", ".join(a + q(c) for c in cs)
    low = lambda cs: sorted(c.lower() for c in cs)
    used = {c["constraint"] for c in r.m.constraints if c["constraint"]} | set(r.m.tables)
    enforced = {(c["table"], tuple(low(c["columns"]))) for c in r.m.constraints
                if c["type"] != "FOREIGN KEY" and c.get("enforced") and not c.get("deferrable")}
    keys, links, validate, look, no = [], [], [], [], []
    plain = lambda t: t.kind == "table" and not {"inheritance parent", "inheritance child"} & set(t.flags)
    odd = lambda t: ("it is not an ordinary table" if t.kind != "table" else "other tables inherit from it, or it from another; write it by hand")
    old = (r.m.server_version or 0) < 180000

    for x in r.parts:
        t = r.m.table(x.table)
        if x.kind != "key" or status.get(x.id) != "holds" or x.declared:
            continue
        if not plain(t):
            no.append(f"{x.name}: {odd(t)}")
        elif "partitioned" in t.flags:
            no.append(f"{x.name}: a partitioned table's primary key has to hold every column it is partitioned by; write it by hand")
        else:
            keys.append(f"-- {_c(x.name)}: counted, unique and filled in every row\n"
                        f"ALTER TABLE {full(x.table)}\n  ADD CONSTRAINT {q(_fit(f'{x.table}_pkey', used))} PRIMARY KEY ({cols(x.columns)});")
            enforced.add((t.name, tuple(low(x.columns))))
    for x in r.parts:
        if x.kind != "link" or status.get(x.id) != "holds" or x.state == "enforced":
            continue
        s, t = r.m.table(x.table), r.m.table(x.target)
        if x.declared:                                                    # there already, NOT VALID: only the check is missing
            name = next((c["constraint"] for c in r.m.constraints if c["type"] == "FOREIGN KEY" and c["table"] == s.name
                         and low(c["columns"]) == low(x.columns) and str(c.get("ref_table")).lower() == t.name.lower()), None)
            if name:
                validate.append(f"-- {_c(x.name)}: declared NOT VALID; counted, every value finds its row\nALTER TABLE {full(s.name)} VALIDATE CONSTRAINT {q(name)};")
            continue
        types = [{r.type_of(s.name, a), r.type_of(t.name, b)} for a, b in zip(x.columns, x.target_columns)]
        if not plain(s) or not plain(t):
            no.append(f"{x.name}: {odd(t if plain(s) else s)}")
        elif (t.name, tuple(low(x.target_columns))) not in enforced:
            no.append(f"{x.name}: a foreign key needs a primary key or a unique constraint on {x.target}({', '.join(x.target_columns)}), "
                      "and there is none that was counted and held")
        elif any(len(k) > 1 and not (k <= _INTS or k <= _TEXTS) for k in types):
            no.append(f"{x.name}: the columns have different types; make them the same first")
        else:
            name = q(_fit(f"{s.name}_{'_'.join(x.columns)}_fkey", used))
            later = not ("partitioned" in s.flags and old)
            links.append(f"-- {_c(x.name)}: counted, every value finds its row" + ("" if later else ". Partitioned: up to PostgreSQL 17 it is checked at once") +
                         f"\nALTER TABLE {full(s.name)}\n  ADD CONSTRAINT {name} FOREIGN KEY ({cols(x.columns)})\n"
                         f"  REFERENCES {full(t.name)} ({cols(x.target_columns)}){' NOT VALID' if later else ''};")
            if later:
                validate.append(f"ALTER TABLE {full(s.name)} VALIDATE CONSTRAINT {name};")
    for x in r.parts:
        if status.get(x.id) != "broken":
            continue
        if x.kind == "key":
            null = " OR ".join(f"{q(c)} IS NULL" for c in x.columns)
            look.append({"what": x.name, "sql": f"-- {_c(x.name)}: the keys that are empty, or that more than one row has\nSELECT {cols(x.columns)}, COUNT(*) AS rows_with_it\n"
                         f"  FROM {full(x.table)}\n GROUP BY {cols(x.columns)}\nHAVING COUNT(*) > 1 OR {null}\n ORDER BY COUNT(*) DESC\n LIMIT {LIST_LIMIT};"})
        else:
            mine = [c for c in (r.p.keys.get(x.table, ([], ""))[0]) if c not in x.columns]
            on = " AND ".join(f"p.{q(b)} = s.{q(a)}" for a, b in zip(x.columns, x.target_columns))
            look.append({"what": x.name, "sql": f"-- {_c(x.name)}: the rows that point at nothing\nSELECT {cols(mine + x.columns, 's.')}\n  FROM {full(x.table)} s\n"
                         f" WHERE {' AND '.join(f's.{q(c)} IS NOT NULL' for c in x.columns)}\n"
                         f"   AND NOT EXISTS (SELECT 1 FROM {full(x.target)} p WHERE {on})\n LIMIT {LIST_LIMIT};"})
    return {"add": "\n\n".join(keys + links) or None, "validate": "\n\n".join(validate) or None, "look": look, "not_proposed": no}


# ------------------------------------------------------------------------------------------- the worker's one call

def answer(ask: dict) -> dict:
    """{step: map | count | result, text, chosen, counts} -> the step's answer, or {ok: False, kind, says}. Never raises
    for what was pasted: the page shows `says`."""
    step = (ask or {}).get("step")
    try:
        if step == "map":
            return _map(ask.get("text"))
        if step == "count":
            return _count(ask.get("text"), ask.get("chosen"))
        if step == "result":
            return _result(ask.get("text"), ask.get("counts"))
        return {"ok": False, "kind": "wrong", "says": "step is map, count or result"}
    except Refused as e:
        return {"ok": False, "kind": e.kind, "says": str(e)}
    except ValueError as e:                                               # dbexport's and dbcount's own refusals
        return {"ok": False, "kind": "wrong", "says": f"The result could not be read: {e}."}
    except (KeyError, TypeError, AttributeError, IndexError, RecursionError):
        return {"ok": False, "kind": "wrong", "says": "The result could not be read: it is not as the query wrote it. Run the query unchanged and copy its result again."}
