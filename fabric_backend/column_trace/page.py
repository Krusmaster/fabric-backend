"""The page /trace and what its worker loads. Off by default: without KRUSGRAPH_COLUMN_LINEAGE the page, its files and
the link on /check do not exist, and /check is as before.

A page of its own, not a panel on /check: the input is SQL files and notebooks instead of tables, the answer is a mapping
instead of a plan, and the SQL parser is loaded by the people who trace a column and nobody else."""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import zipfile
from pathlib import Path

ENV = "KRUSGRAPH_COLUMN_LINEAGE"
ON = ("1", "true", "yes", "on")
SUB = "trace"                                               # fabric_backend/static/trace/
WHEEL = "sqlglot-30.41.0-py3-none-any.whl"
DOCS = "/docs/explore-and-check/trace-a-column-back-to-its-source"
LINK_BEFORE = '\n    <div class="check-box" id="check-drop"'
TITLE = "Trace a column back to its source — {{PRODUCT}}"
ABOUT = ("Open SQL files and notebooks and see where every column of a table comes from, level by level, with the expression, "
         "the file and the line. The files are read in your browser and never uploaded. Download the mapping for Excel.")

# invented: a shop with an orders header, its lines and its customers (DOCS.md has the same example)
EXAMPLE = [
    {"name": "1_silver.sql", "text": """-- Silver: one name for each thing, types set, deleted lines left out
CREATE VIEW silver.orders AS
SELECT h.OrderNo AS order_id,
       h.CustNo  AS customer_id,
       CAST(h.OrderDate AS date) AS order_date
FROM bronze.sales_headers AS h;
GO
CREATE VIEW silver.order_lines AS
SELECT l.OrderNo AS order_id,
       l.ItemNo  AS item_id,
       l.Qty * l.UnitPrice * (1 - l.Discount) AS net_amount
FROM bronze.sales_lines AS l
WHERE l.IsDeleted = 0;
GO
"""},
    {"name": "2_gold.sql", "text": """-- Gold: sales for each customer and year
CREATE TABLE gold.customer_year AS
SELECT o.customer_id,
       YEAR(o.order_date)         AS order_year,
       SUM(l.net_amount)          AS net_sales,
       COUNT(DISTINCT o.order_id) AS orders
FROM silver.order_lines AS l
JOIN silver.orders      AS o ON o.order_id = l.order_id
GROUP BY o.customer_id, YEAR(o.order_date);
GO
CREATE VIEW report.top_customers AS
SELECT c.Name AS customer,
       g.order_year,
       g.net_sales,
       g.net_sales / NULLIF(g.orders, 0) AS net_sales_per_order
FROM gold.customer_year AS g
JOIN bronze.customers   AS c ON c.CustNo = g.customer_id;
"""},
]


def on() -> bool:
    """KRUSGRAPH_COLUMN_LINEAGE, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def _static() -> Path:
    from ..pages import STATIC_DIR
    return STATIC_DIR / SUB


_V: str | None = None
_ZIP: bytes | None = None


def engine_zip() -> bytes:
    """This package without the page, as `column_trace`: what the worker imports, next to the wheel."""
    global _ZIP
    if _ZIP is None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(Path(__file__).resolve().parent.glob("*.py")):
                if p.name != "page.py":
                    z.writestr(zipfile.ZipInfo("column_trace/" + p.name, (2026, 1, 1, 0, 0, 0)), p.read_bytes(), zipfile.ZIP_DEFLATED)
        _ZIP = buf.getvalue()
    return _ZIP


def version() -> str:
    """Short hash of the page's own files and its engine, for their ?v=."""
    global _V
    if _V is None:
        h = hashlib.sha256(engine_zip())
        for p in sorted(_static().glob("*")):
            h.update(p.name.encode() + p.read_bytes())
        _V = h.hexdigest()[:10]
    return _V


def worker_js() -> bytes:
    return (_static() / "worker.js").read_bytes()


def policy(host: str, theme_hash: str, worker: bool) -> str:
    """The Content-Security-Policy. The page may connect to nothing; its worker to the paths of what it loads."""
    host = host.strip()
    if not worker:
        return ("default-src 'self'; script-src 'self' " + theme_hash + "; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "font-src 'self'; connect-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
    own = " ".join(host + p for p in ("/static/pyodide/", f"/static/{SUB}/{WHEEL}", "/trace/engine.zip")) if host and all(c.isalnum() or c in ".-:[]" for c in host) else "'none'"
    return "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src " + own + "; base-uri 'none'"


def link(body: str) -> str:
    """/check's body with one line that leads here, or unchanged while the switch is off."""
    if not on():
        return body
    return body.replace(LINK_BEFORE, '\n    <p class="trace-link"><strong>SQL files or notebooks instead of tables?</strong> <a href="/trace">Trace a column back to its source</a></p>' + LINK_BEFORE, 1)


def page_html() -> bytes:
    from ..pages import _fill, _shell, strip_chat
    v = version()
    from .read import LIMIT, MAX_FILES
    head = f'<link rel="stylesheet" href="/static/{SUB}/trace.css?v={v}">'
    body = _fill(BODY.replace("{{DOCS_AT}}", DOCS).replace("{{MAX_FILES}}", str(MAX_FILES)).replace("{{MAX_MILLION}}", str(LIMIT // 1_000_000))).replace(
        "{{EXAMPLE}}", json.dumps(EXAMPLE).replace("<", "\\u003c")).replace("{{V}}", html.escape(v)).replace("{{LIMIT}}", str(LIMIT))
    return strip_chat(_shell(TITLE, ABOUT, body, page="trace", nav="check", head=head, path="/trace")).encode("utf-8")


BODY = """<section class="wrap tr" id="tr" data-worker="/trace/worker.js?v={{V}}" data-max="{{LIMIT}}" data-files="{{MAX_FILES}}">
  <h1>Trace a column back to its source</h1>
  <p class="lead">Open the SQL files and notebooks that build a table. You get every column with where it comes from, step by step back to the first source, and the whole mapping as an Excel file.</p>

  <div class="check-box" id="tr-drop">
    <input type="file" id="tr-files" class="visually-hidden" multiple accept=".sql,.ipynb,.py,.txt">
    <label class="check-box-drop" for="tr-files">
      <span class="check-box-big">Drop files or a folder here</span>
      <span class="muted">.sql, .ipynb and Fabric's notebook-content.py, in any order</span>
      <span class="btn primary small check-file-btn">Choose files</span>
    </label>
    <div class="check-box-paste">
      <label for="tr-paste" class="check-paste-label">Or paste SQL</label>
      <textarea id="tr-paste" rows="5" spellcheck="false" autocomplete="off" autocapitalize="off" placeholder="CREATE VIEW gold.sales AS&#10;SELECT ..."></textarea>
      <button type="button" class="btn secondary small" id="tr-example">Show me an example</button>
    </div>
  </div>
  <ul class="tr-files" id="tr-list" aria-label="Files to read"></ul>

  <details class="tr-more" id="tr-more"><summary>More to say about the files</summary>
    <p><label for="tr-dialect"><strong>The SQL is written for</strong></label>
      <select id="tr-dialect"><option value="auto">Work it out for each file</option><option value="tsql">T-SQL: warehouse, SQL database, SQL Server</option><option value="spark">Spark SQL: lakehouse, notebooks</option></select></p>
    <p><label for="tr-columns"><strong>Columns of the source tables</strong></label> <span class="muted" id="tr-columns-help">A <code>SELECT *</code>, or a column written without its table, is settled only when the tables' columns are known. Paste one column a line, as <code>schema.table.column</code>, or the result of this query with its headings:</span></p>
    <pre tabindex="0" role="group" aria-label="A query for the columns"><code id="tr-sql">SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME
FROM INFORMATION_SCHEMA.COLUMNS
ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION</code></pre>
    <button type="button" class="btn ghost small" data-copy="#tr-sql">Copy the query</button>
    <textarea id="tr-columns" rows="4" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="tr-columns-help"></textarea>
    <p class="tr-check"><input type="checkbox" id="tr-hide" aria-describedby="tr-hide-help"> <label for="tr-hide">Leave out every text and number that is written in the code</label><br>
      <span class="muted tiny" id="tr-hide-help">Without this, expressions are shown as they are written, except values in quotes that look like an e-mail address, a phone number, an account number or a personal identity number: those are always shown as (hidden), here and in the download.</span></p>
  </details>

  <p class="tr-go"><button type="button" class="btn primary" id="tr-run">Trace the columns</button> <button type="button" class="btn ghost" id="tr-stop" hidden>Stop</button> <button type="button" class="btn ghost" id="tr-clear" hidden>Clear everything</button></p>
  <p class="tr-err" id="tr-err" role="alert"></p>
  <p class="check-status" id="tr-status" role="status" aria-live="polite"></p>
  <noscript><p>This page needs JavaScript and WebAssembly.</p></noscript>
  <p class="tr-private"><strong>Everything is read in this browser tab.</strong> The page downloads its reader from {{DOMAIN}} once, and sends nothing back: not the files, their names, or what is found. Nothing is run and nothing is saved; reload the page and it is gone. A file with a password, a key or a connection string in it is not read.</p>

  <section id="tr-out" aria-labelledby="tr-out-h" hidden>
    <h2 id="tr-out-h" tabindex="-1">The mapping</h2>
    <p id="tr-says" class="tr-says"></p>
    <p class="tr-take"><button type="button" class="btn primary small" id="tr-xlsx">Download for Excel</button> <button type="button" class="btn secondary small" id="tr-text">Copy as text</button> <span id="tr-took" role="status" class="muted"></span></p>
    <p class="muted tiny" id="tr-hidden"></p>
    <div id="tr-ask"></div>
    <div class="tr-two" id="tr-pick">
      <div>
        <h3 id="tr-pick-h">Pick a column</h3>
        <p><label for="tr-object">Table or view</label><select id="tr-object"></select></p>
        <p><label for="tr-find">Find a column</label><input type="search" id="tr-find" autocomplete="off" spellcheck="false"></p>
        <ul id="tr-cols" class="tr-cols" aria-labelledby="tr-pick-h"></ul>
      </div>
      <div id="tr-way" aria-live="polite"></div>
    </div>
    <section aria-labelledby="tr-not-h"><h3 id="tr-not-h">Not read, or not certain</h3><div id="tr-not"></div></section>
    <details class="tr-part"><summary><h3>Tables and views, in the order they are built</h3></summary><div id="tr-order"></div></details>
    <details class="tr-part"><summary><h3>Joins and filters</h3></summary><p class="muted">These decide which rows are there. They are listed apart, because no column is made from them.</p><div id="tr-conds"></div></details>
  </section>
  <p class="muted tiny"><a href="{{DOCS_AT}}">What is read, what is not, and an example worked by hand</a>. One run takes {{MAX_FILES}} files and {{MAX_MILLION}} million characters.</p>
</section>
<script type="application/json" id="tr-example-files">{{EXAMPLE}}</script>
<script src="/static/trace/trace.js?v={{V}}" defer></script>
"""
