"""The chooser "Where is your data?" and the panel under it on /check (round CHKSRC1). Static text only: what is pasted
there is read in the visitor's browser (fabric_backend/static/sources/sources.js and the page's own worker)."""
from __future__ import annotations

import hashlib
import html

from . import ENV, LABELS, common, databases, on

STATIC_SUB = "sources"                  # fabric_backend/static/sources/: pages.asset_version hashes the top level only
BOX_BEFORE = '\n    <div class="check-box" id="check-drop"'
POSTGRES_BEFORE = '\n    <details class="pg" id="postgres">'
SCRIPT_BEFORE = '<script type="module" src="/static/check.js'
WORKER_AT = '    if (kind === "build") {'
WORKER_JS = """    if (kind === "sources") {                // CHKSRC1: a pasted export or its counts (check_sources.answer)
      py.globals.set("src_ask", JSON.stringify(event.data.ask || {}));
      const said = py.runPython("import json\\nfrom fabric_backend.check_sources import answer\\njson.dumps(answer(json.loads(src_ask)), default=str)");
      py.globals.delete("src_ask");
      self.postMessage({ id, ok: true, result: JSON.parse(said) });
      return;
    }
"""
# what differs between the three in the panel's own words: where the query is run, what it reads, how the cell is copied,
# and what the count costs
GUIDE = {
    "snowflake": {
        "run": "In Snowsight, open a SQL file or a worksheet, choose a role, a warehouse, a database and a schema, then paste the query and run it. It returns one cell.",
        "reads": "It lists the names and types of tables and columns, the keys that are declared, and the number of rows Snowflake keeps for each table, in the schema you chose. It reads no row and changes nothing.",
        "copy": "Click the cell in the result and copy its whole content, or download the result as CSV and paste what the file holds.",
        "cost": "It reads the chosen tables from end to end, on your own warehouse, and a large table takes more of it.",
        "docs": "/docs/systems/snowflake-databricks#snowflake-without-fabric", "not": "Snowflake"},
    "databricks": {
        "run": "In the SQL editor, choose a compute resource, a catalog and a schema, then paste the query and run it. It returns one cell.",
        "reads": "It lists the names and types of tables and columns and the keys that are declared, in the schema you chose. It reads no row and changes nothing. The catalog has to be one in Unity Catalog: the old <code>hive_metastore</code> has no such list and keeps no keys.",
        "copy": "Copy the whole cell from the result table, or download the result as CSV and paste what the file holds.",
        "cost": "It reads the chosen tables from end to end, on your own compute, and a large table takes more of it.",
        "docs": "/docs/systems/snowflake-databricks#databricks-without-fabric", "not": "Databricks"},
    "mysql": {
        "run": "Open the tool you use, such as MySQL Workbench, phpMyAdmin or the mysql client, choose your database, then paste the query and run it. It returns one cell. It is the same query for MySQL (5.7.22 or later) and MariaDB (10.5 or later).",
        "reads": "It lists the names and types of tables and columns, the keys, and the server's own estimate of the number of rows, in the database you chose. It reads no row and changes nothing.",
        "copy": "Copy the whole cell. In MySQL Workbench, right-click it and choose <strong>Copy Field (unquoted)</strong>. In phpMyAdmin, open <strong>Extra options</strong>, choose <strong>Full texts</strong> and run it again first. In the mysql client, take all it printed.",
        "cost": "It reads the chosen tables from end to end, and the server works harder meanwhile. Choose a quiet hour, or a copy. A table stored with MyISAM keeps writers waiting until it is read.",
        "docs": "/docs/systems/mysql#mysql-and-mariadb-without-fabric", "not": "Oracle, MySQL or the MariaDB Foundation"},
}
_V: str | None = None


def version() -> str:
    """Short hash of this panel's own files and its worker branch, for their ?v=."""
    global _V
    if _V is None:
        from ..pages import STATIC_DIR
        h = hashlib.sha256(WORKER_JS.encode())
        for p in sorted((STATIC_DIR / STATIC_SUB).glob("*")):
            if p.suffix in (".css", ".js"):
                h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def worker_js(text: str) -> str:
    """/check/worker.js with this panel's branch in place, or unchanged while every switch is off."""
    return text.replace(WORKER_AT, WORKER_JS + WORKER_AT, 1) if on() else text


def _copy(target: str, words: str) -> str:
    return f'<button type="button" class="btn ghost small" data-copy="{target}">{words}</button>'


def _first(key: str, db) -> str:
    """Step 1 for one database: where to run the query, the query, and what it reads."""
    g = GUIDE[key]
    return f"""        <div class="src-one" data-db="{key}" hidden>
          <p>{g['run']}</p>
          <pre class="src-sql" tabindex="0" role="group" aria-label="The first query, for {LABELS[key]}"><code id="src-sql-{key}">{html.escape(db.export_sql(), quote=False)}</code></pre>
          {_copy(f"#src-sql-{key}", "Copy the query")}
          <p class="muted tiny">{g['reads']}</p>
        </div>"""


def panel_html(keys: tuple[str, ...], postgres: bool) -> str:
    dbs, limit = databases(), common.limit()
    choice = lambda value, words, checked="": (f'<label class="src-choice"><input type="radio" name="src-where" value="{value}"{checked}>'
                                               f'<span>{words}</span></label>')
    choices = [choice("files", "In files, or in Fabric", " checked")] + [choice(k, LABELS[k]) for k in keys] + \
              ([choice("postgres", "PostgreSQL or Supabase")] if postgres else [])
    more = " ".join(f'<span class="src-one" data-db="{k}" hidden><a href="{GUIDE[k]["docs"]}">How this works, and what it does not see</a>. '
                    f'{{{{PRODUCT}}}} is independent and not affiliated with {GUIDE[k]["not"]}.</span>' for k in keys)
    each = lambda what: "".join(f'<span class="src-one" data-db="{k}" hidden>{GUIDE[k][what]}</span>' for k in keys)
    first = "\n".join(_first(k, dbs[k]) for k in keys)
    return f"""    <div class="src" id="sources">
      <fieldset class="src-where"><legend>Where is your data?</legend>
        <div class="src-choices">{''.join(choices)}</div>
      </fieldset>
      <div class="src-in" id="src-in" hidden>
        <p>See the keys, the links and what is broken, with two queries you run yourself. No sign-in, and nothing to connect: {{{{PRODUCT}}}} never asks for a password, a key or a connection string.</p>
        <h2 class="h3" id="src-h1" tabindex="-1">1. Run this query</h2>
{first}
        <h2 class="h3">2. Paste the result</h2>
        <p id="src-paste1-help">{each("copy")}</p>
        <label for="src-paste1" class="check-paste-label">The result of the first query</label>
        <textarea id="src-paste1" rows="4" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="src-paste1-help src-err1" data-max="{limit}"></textarea>
        <p class="src-err" id="src-err1" role="alert"></p>
        <button type="button" class="btn primary small" id="src-go1">Show the map</button>
        <p class="src-private"><strong>Where it is read:</strong> in this browser tab, by the engine this page has downloaded. What you paste is not sent to {{{{DOMAIN}}}} or to anyone else, and it is not saved: reload the page and it is gone. The page's two anonymous events, described below, are the same with this panel.</p>
        <p class="src-status" id="src-status" role="status" aria-live="polite"></p>
        <section id="src-map-part" aria-labelledby="src-map-h" hidden>
          <h2 class="h3" id="src-map-h" tabindex="-1">The map</h2>
          <p id="src-said"></p>
          <div class="check-map" id="src-map" role="img" aria-labelledby="src-map-h src-said"></div>
          <p class="legend check-legend"><span><i class="l-key"></i> table with a key</span><span><i class="l-nokey"></i> no key</span><span><i class="l-bad"></i> a link that does not hold</span></p>
          <div id="src-found"></div>
        </section>
        <section id="src-count-part" aria-labelledby="src-count-h" hidden>
          <h2 class="h3" id="src-count-h">3. Count what holds</h2>
          <p>Names are a guess until the rows are counted. Choose what to count; the query returns numbers only. <strong>{each("cost")}</strong></p>
          <div id="src-choose"></div>
          <button type="button" class="btn primary small" id="src-go2">Write the counting query</button>
          <p class="src-err" id="src-err2" role="alert"></p>
          <div id="src-counting" hidden>
            <div id="src-queries"></div>
            <label for="src-paste2" class="check-paste-label" id="src-paste2-label">The result of the counting query</label>
            <textarea id="src-paste2" rows="4" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="src-err3" data-max="{limit}"></textarea>
            <p class="src-err" id="src-err3" role="alert"></p>
            <button type="button" class="btn primary small" id="src-go3">Read the counts</button>
          </div>
        </section>
        <section id="src-result-part" aria-labelledby="src-result-h" hidden>
          <h2 class="h3" id="src-result-h" tabindex="-1">4. What holds, what is broken, and SQL to review</h2>
          <div id="src-result"></div>
        </section>
        <p class="muted tiny">{more}</p>
      </div>
    </div>"""


def apply(body: str, head: str) -> tuple[str, str]:
    """/check's rendered body and head with the chooser in place, or both unchanged while every switch is off. Called
    after check_postgres.apply: when that panel is there, the chooser stands above it and opens it."""
    keys = on()
    if not keys or BOX_BEFORE not in body or SCRIPT_BEFORE not in body:
        return body, head
    from ..pages import _fill
    v, postgres = version(), POSTGRES_BEFORE in body
    at = POSTGRES_BEFORE if postgres else BOX_BEFORE
    body = body.replace(at, "\n" + _fill(panel_html(keys, postgres)) + at, 1)
    body = body.replace(SCRIPT_BEFORE, f'<script src="/static/{STATIC_SUB}/sources.js?v={v}" defer></script>\n' + SCRIPT_BEFORE, 1)
    body = body.replace('data-worker="/check/worker.js?', f'data-worker="/check/worker.js?cs={v}&amp;', 1)
    return body, (head + "\n" if head else "") + f'<link rel="stylesheet" href="/static/{STATIC_SUB}/sources.css?v={v}">'


assert set(GUIDE) == set(ENV)
