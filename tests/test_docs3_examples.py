"""DOCS3 (22 December 2026): the examples in the public docs run, and the facts they state match the code.

What is checked, on /docs as it is rendered (client registration on and off) and on the docs/*.md files the site links to:

- every ```json block parses, and each MCP client snippet names the server once, at the connect address;
- the JSON body of the `curl` registration example parses and uses a redirect address the server accepts;
- every ```yaml block parses, and every ```sql block parses as T-SQL;
- the synthetic SQL examples on the answer pages run (in SQLite, offline) and give the numbers the page states;
- every tool call in an example names a tool of the server, with argument names from that tool's schema, and a
  `step` the start tool takes;
- the Arguments column of the tool table is each tool's schema, no more and no less;
- the numbers in Known limitations, the five steps and the rule ranges are the code's;
- tools/docs_lint.py finds a link into the repository that names a missing file or heading.
"""
import asyncio
import importlib.util
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
FENCE = re.compile(r"^[ \t]*```(\w*)[ \t]*\n(.*?)^[ \t]*```", re.S | re.M)


def _lint():
    if "docs_lint" not in sys.modules:
        spec = importlib.util.spec_from_file_location("docs_lint", ROOT / "tools" / "docs_lint.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["docs_lint"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["docs_lint"]


@pytest.fixture(scope="module")
def schemas() -> dict[str, set[str]]:
    """Every registered tool (conftest lists them all) and the argument names of its input schema."""
    from fabric_backend import server
    return {t.name: set((t.input_schema or {}).get("properties", {})) for t in asyncio.run(server.mcp.list_tools())}


def _docs(monkeypatch, registration: bool) -> str:
    from fabric_backend import pages
    monkeypatch.setattr(pages, "_registration_on", lambda: registration)
    return pages.docs_md()


@pytest.fixture(params=[True, False], ids=["registration", "no-registration"])
def docs(request, monkeypatch) -> str:
    return _docs(monkeypatch, request.param)


def _linked_repo_docs() -> dict[str, str]:
    """docs/*.md that a site page or the code that writes one links to."""
    found: set[str] = set()
    for f in list((ROOT / "fabric_backend" / "page_templates").iterdir()) + list((ROOT / "fabric_backend").glob("*.py")):
        if f.is_file():
            found |= set(re.findall(r"/(?:blob|tree)/main/(docs/[A-Za-z0-9_.-]+\.md)", f.read_text(encoding="utf-8")))
    return {d: (ROOT / d).read_text(encoding="utf-8") for d in sorted(found)}


def _blocks(text: str, lang: str) -> list[str]:
    return [body for tag, body in FENCE.findall(text) if tag == lang]


# ------------------------------------------------------------------ JSON, YAML, SQL ---------------------------------

def test_every_json_block_parses_and_the_mcp_snippets_point_at_the_connect_address(docs):
    from fabric_backend import pages
    v = pages._vars()
    blocks = _blocks(docs, "json")
    snippets = 0
    for body in blocks:
        data = json.loads(body)
        if "mcpServers" in data:
            snippets += 1
            servers = data["mcpServers"]
            assert list(servers) == [v["PRODUCT_LOWER"]], body
            entry = servers[v["PRODUCT_LOWER"]]
            assert (entry.get("url") or entry.get("httpUrl")) == v["CONNECT_URL"], body
            assert entry.get("type", "http") == "http", body
    if "Connect Krusgraph to Cursor" in docs:          # the client pages are on the site only with registration on
        assert snippets >= 4


def test_every_json_block_in_the_linked_repo_docs_parses():
    for name, text in _linked_repo_docs().items():
        for body in _blocks(text, "json"):
            if "<" in body and ">" in body and re.search(r"<[a-z][^>]*>", body):
                continue                                  # a placeholder such as <your workspace> is not JSON by design
            try:
                json.loads(body)
            except ValueError as e:
                raise AssertionError(f"{name}: a json block does not parse ({e}): {body[:120]}") from e


def test_the_curl_registration_example_sends_json_the_server_accepts(monkeypatch):
    md = _docs(monkeypatch, True)
    curls = [b for b in _blocks(md, "") if b.lstrip().startswith("curl ")]
    assert curls, "the Cursor page's registration example"
    for body in curls:
        payload = json.loads(re.search(r"-d '(\{.*\})'", body).group(1))
        assert payload["client_name"] and payload["redirect_uris"]
        for uri in payload["redirect_uris"]:
            # the page says: only https and local (http://localhost, http://127.0.0.1) redirect addresses
            assert uri.startswith(("https://", "http://localhost", "http://127.0.0.1")), uri
        assert "/register" in body


def test_every_yaml_block_parses(docs):
    for body in _blocks(docs, "yaml"):
        yaml.safe_load(body)


def test_every_sql_block_parses_as_tsql(docs):
    sqlglot = pytest.importorskip("sqlglot")
    blocks = _blocks(docs, "sql")
    assert len(blocks) >= 10
    for body in blocks:
        sqlglot.parse(body, read="tsql")


def _page(monkeypatch, title: str) -> str:
    from fabric_backend import pages
    monkeypatch.setattr(pages, "_registration_on", lambda: True)
    return next(p["md"] for p in pages.docs_pages() if p["title"].startswith(title))


def _run(db: sqlite3.Connection, sql: str) -> dict:
    cur = db.execute(sql)
    return dict(zip([d[0] for d in cur.description], cur.fetchone()))


def test_the_doubled_total_example_gives_the_numbers_the_page_states(monkeypatch):
    page = _page(monkeypatch, "Why is my Power BI total doubled")
    setup, doubled, confirm, fixed = _blocks(page, "sql")
    db = sqlite3.connect(":memory:")
    db.executescript(setup)
    assert _run(db, "SELECT COUNT(*) AS n, SUM(invoice_amount) AS s FROM invoices") == {"n": 3, "s": 600}
    assert _run(db, "SELECT COUNT(*) AS n, SUM(line_amount) AS s FROM invoice_lines") == {"n": 6, "s": 600}
    assert "`invoices` has 3 rows and `invoice_amount` sums to 600" in page and "`invoice_lines` has 6 rows" in page
    assert _run(db, doubled) == {"total": 1300} and "it returns 1300, not 600" in page
    assert _run(db, confirm) == {"join_rows": 6, "invoices": 3} and "6 rows, 3 invoices" in page
    assert _run(db, fixed) == {"total": 600} and "give 600 too" in page


def test_the_keys_example_gives_the_numbers_the_page_states(monkeypatch):
    page = _page(monkeypatch, "How do I find primary and foreign keys in a Fabric lakehouse")
    setup, key, orphans = _blocks(page, "sql")
    db = sqlite3.connect(":memory:")
    db.executescript(setup)
    assert _run(db, key) == {"row_count": 3, "distinct_values": 3, "null_values": 0}
    assert "3 rows, 3 distinct values, 0 NULLs" in page
    assert _run(db, orphans) == {"orphans": 1} and "here 1, order 13" in page
    assert db.execute("SELECT order_id FROM orders WHERE customer_id NOT IN (SELECT customer_id FROM customers)").fetchall() == [(13,)]
    # the pages that reuse these tables state their own counts
    onto = _page(monkeypatch, "How do I create a Fabric IQ ontology")
    (with_customer,) = _blocks(onto, "sql")
    assert _run(db, with_customer) == {"orders": 4, "with_customer": 3} and "Here 3 of 4 do" in onto
    mcp = _page(monkeypatch, "What is an MCP server for Microsoft Fabric")
    (join,) = _blocks(mcp, "sql")
    assert len(db.execute(join).fetchall()) == 3 and "4 orders, 3 with a customer, 1 orphan" in mcp
    from fabric_backend import pages
    rel = next(p["md"] for p in pages.docs_pages() if "of the 3 distinct `customer_id` values in `orders`, 2 are found" in p["md"])
    (found,) = _blocks(rel, "sql")
    assert _run(db, found) == {"distinct_values": 3, "found": 2}


# ------------------------------------------------------------------ tool calls --------------------------------------

_CALL = re.compile(r"(?<![\w.`/])([a-z][a-z0-9_]+)\(")


def _calls(text: str, tools: set[str]):
    """Each `tool(...)` in the text, as (name, the call's source), with balanced brackets."""
    for m in _CALL.finditer(text):
        if m.group(1) not in tools:
            continue
        depth, end = 0, None
        for j in range(m.end() - 1, min(len(text), m.end() + 4000)):
            depth += text[j] in "([{"
            depth -= text[j] in ")]}"
            if depth == 0:
                end = j + 1
                break
        assert end, text[m.start():m.start() + 120]
        yield m.group(1), text[m.start():end]


def _check_call(name: str, src: str, schemas: dict[str, set[str]], where: str):
    import ast
    from fabric_backend import start_flow
    node = ast.parse(src.replace("...", "Ellipsis"), mode="eval").body
    assert isinstance(node, ast.Call), (where, src)
    unknown = [k.arg for k in node.keywords if k.arg not in schemas[name]]
    assert not unknown, f"{where}: {name}() has no argument {unknown}: {src[:160]}"
    for k in node.keywords:
        if name == "start" and k.arg == "step":
            assert ast.literal_eval(k.value) in start_flow.STAGE, (where, src)


def test_every_tool_call_in_the_docs_names_a_tool_and_its_arguments(docs, schemas):
    seen = 0
    for name, src in _calls(docs, set(schemas)):
        _check_call(name, src, schemas, "/docs")
        seen += 1
    assert seen >= 5


def test_every_tool_call_in_the_linked_repo_docs_names_a_tool_and_its_arguments(schemas):
    for doc, text in _linked_repo_docs().items():
        for name, src in _calls(text, set(schemas)):
            _check_call(name, src, schemas, doc)


def _tool_table() -> dict[str, list[str]]:
    lines = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8").splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("| Tool | Status |"))
    rows: dict[str, list[str]] = {}
    for ln in lines[i + 2:]:
        if ln.startswith("{{"):
            continue
        if not ln.startswith("|"):
            break
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln)[1:-1]]
        args = [re.sub(r"\s*\(.*", "", a.strip()).strip("`") for a in cells[-1].split(",")]
        rows[cells[0].strip("`")] = [a for a in args if a and a != "—"]
    return rows


def test_the_tool_tables_arguments_are_each_tools_schema(schemas):
    table = _tool_table()
    for name, args in table.items():
        if name not in schemas:                        # match_records: registered only with KRUSGRAPH_MATCH_RECORDS=1
            from fabric_backend import tool_status
            assert name in tool_status.STATUS, name
            continue
        assert len(args) == len(set(args)), (name, args)
        assert set(args) == schemas[name], (f"{name}: the docs list {sorted(set(args) - schemas[name])} that the tool "
                                            f"does not take and leave out {sorted(schemas[name] - set(args))}")
    assert set(schemas) <= set(table), sorted(set(schemas) - set(table))


# ------------------------------------------------------------------ facts -------------------------------------------

def test_the_known_limitations_numbers_are_the_codes(monkeypatch):
    from fabric_backend import budget, limits, server, tool_params
    page = _page(monkeypatch, "Known limitations")
    seconds = int(budget.CALL_SECONDS)
    assert f"**{seconds} seconds per reading call.**" in page
    assert f"{server.MAX_RESULT_CHARS:,}".replace(",", " ") in page          # "60 000 characters"
    top = int(re.search(r"1[–-](\d+)", tool_params.SampleN.__metadata__[0].description).group(1))
    assert f"at most {top} rows of one table per call" in page
    per_min, per_hour = (x.split("/")[0] for x in limits.DEFAULT_USER.split(","))
    org_min, org_hour = (x.split("/")[0] for x in limits.DEFAULT_ORG.split(","))
    assert f"{per_min} tool calls a minute and {per_hour} an hour per person" in page
    assert f"{org_min} a minute and\n  {org_hour} an hour per organisation" in page or \
        f"{org_min} a minute and {org_hour} an hour per organisation" in page


def test_the_five_steps_and_the_start_rows_step_values_are_the_codes():
    from fabric_backend import start_flow
    md = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    words = {5: "five"}
    assert f"its {words[len(start_flow.STEPS)]} steps ran live" in md
    names = ", ".join(f"**{start_flow.SHORT[k]}**" for k in start_flow.KEYS[:-1]) + f" and **{start_flow.SHORT['create']}**"
    assert names in md
    start_row = next(ln for ln in md.splitlines() if ln.startswith("| `start` |"))
    said = re.search(r"`step` is (.*?)\)", start_row).group(1)
    assert set(re.findall(r"`([a-z_]+)`", said)) == set(start_flow.KEYS) | {"done"}
    assert set(start_flow.KEYS) | {"done"} <= set(start_flow.STAGE)


def test_the_glossary_rule_ranges_are_the_engines():
    names, every = _lint().rule_ranges()
    md = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert f"- **Rule ({', '.join(sorted(every))}):**" in md
    assert f"{' and '.join(sorted(names))} read names only; R5, K6 and R6 count the rows." in md


def test_the_lint_finds_a_repository_link_to_a_missing_file_or_heading(monkeypatch, tmp_path):
    lint = _lint()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "REAL.md").write_text("# Real\n\n## A heading\n", encoding="utf-8")
    page = tmp_path / "docs" / "PAGE.md"
    page.write_text("[ok](https://github.com/Krusmaster/fabric-backend/blob/main/docs/REAL.md#a-heading)\n"
                    "[gone](https://github.com/Krusmaster/fabric-backend/blob/main/docs/GONE.md)\n"
                    "[bad anchor]({{GITHUB}}/blob/main/docs/REAL.md#no-such-heading)\n", encoding="utf-8")
    (tmp_path / "fabric_backend").mkdir()
    monkeypatch.setattr(lint, "ROOT", tmp_path)
    monkeypatch.setattr(lint, "site_files", lambda: [])
    monkeypatch.setattr(lint, "doc_files", lambda: [page])
    found = lint.check_repo_links()
    assert [(f.line, "GONE.md" in f.message, "no-such-heading" in f.message) for f in found] == [(2, True, False), (3, False, True)]
