"""DOCS4 (4 December 2026): tools/docs_lint.py runs in CI. The public docs pass it today (with its commented allowlist),
and each check catches the error it is for, named with file and line."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("docs_lint", ROOT / "tools" / "docs_lint.py")
lint = importlib.util.module_from_spec(_spec)
sys.modules["docs_lint"] = lint
_spec.loader.exec_module(lint)


@pytest.fixture(scope="module")
def client():
    # LINTPAR1: the server is imported before the site's settings, as docs_lint.site_client does. Its import builds the
    # sign-in from the environment, and MCP_PUBLIC_URL without ENTRA_CLIENT_ID refuses to start; a module fixture is set
    # up before conftest's autouse fixtures, so on an xdist worker whose first test used this fixture the import failed
    # here. The settings are undone also when the setup fails: left set, they failed the server import of every later
    # test on the worker (the lint2 setup errors under -n 2).
    from starlette.testclient import TestClient
    from fabric_backend import server
    mp = pytest.MonkeyPatch()
    try:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.com/mcp")
        with TestClient(server.build_app()) as c:
            yield c
    finally:
        mp.undo()


def test_the_public_docs_pass_the_lint():
    import logging
    levels = {name: logging.getLogger(name).level for name in lint.QUIET_LOGGERS}
    findings, unused = lint.run(site=True)
    assert not findings, "\n".join(map(str, findings))
    # CL1: the run leaves the log levels as it found them; the "krusgraph" logger left at WARNING emptied the log that
    # tests/test_n204_marketplace_personal_accounts.py reads when both ran on one xdist worker, this one first
    assert {name: logging.getLogger(name).level for name in lint.QUIET_LOGGERS} == levels
    # an entry another docs change made unused is printed by the tool (--strict fails on it), not failed here, so two
    # docs changes can merge in either order without turning main red


def test_every_allowlist_entry_says_why():
    for check, file, rx, why in lint.ALLOW:
        assert (ROOT / file).exists(), file
        assert check in {"links", "tools", "kinds", "variables", "status", "env", "banned", "alt", "stale", "rules"}, check
        assert rx and len(why) > 20, (file, rx)


def _plant(monkeypatch, tmp_path, name, text, site=True):
    """One file in place of the docs: in the templates' folder (a site page) or in docs/."""
    folder = tmp_path / ("page_templates" if site else "docs")
    folder.mkdir(exist_ok=True)
    p = folder / name
    p.write_text(text, encoding="utf-8")
    monkeypatch.setattr(lint, "ROOT", tmp_path)
    monkeypatch.setattr(lint, "TEMPLATES", tmp_path / "page_templates")
    monkeypatch.setattr(lint, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(lint, "site_files", lambda: [p] if site else [])
    monkeypatch.setattr(lint, "doc_files", lambda: [] if site else [p])
    return p


def test_a_tool_that_does_not_exist_is_named_with_file_and_line(monkeypatch, tmp_path):
    registry = lint.tool_registry()
    assert {"plan_backend", "create_report", "match_records", "plan_migration"} <= registry   # hosted, conditional, local
    _plant(monkeypatch, tmp_path, "DOCS.md", "intro\nCall `plan_backend`, then `create_widget`.\n")
    out = lint.check_tools(registry, set())
    assert [str(f) for f in out] == ["page_templates/DOCS.md:2: [tools] `create_widget` is not a tool of the server"]


def test_docs_may_name_a_function_of_the_code_but_the_site_may_not(monkeypatch, tmp_path):
    registry = lint.tool_registry()
    _plant(monkeypatch, tmp_path, "X.md", "`create_item_with_definition` never deletes\n", site=False)
    assert lint.check_tools(registry, {"create_item_with_definition"}) == []
    _plant(monkeypatch, tmp_path, "x.html", "<p><code>x</code> `create_item_with_definition`</p>\n")
    assert len(lint.check_tools(registry, {"create_item_with_definition"})) == 1


def test_an_error_kind_the_code_does_not_know(monkeypatch, tmp_path):
    kinds = lint.error_kinds()
    assert {"consent", "no_access", "rate_limited", "capacity_starting", "would_remove"} <= kinds
    _plant(monkeypatch, tmp_path, "X.md", "| `kind` | What |\n| --- | --- |\n| `consent` | ok |\n| `no_such_kind` | x |\n"
                                          "\nanswers `kind: also_missing`\n", site=False)
    assert [(f.line, f.message) for f in lint.check_kinds(kinds)] == [
        (4, "error kind `no_such_kind` is not in the code"), (6, "error kind `also_missing` is not in the code")]


def test_an_env_var_the_code_does_not_read(monkeypatch, tmp_path):
    code = lint.code_text()
    _plant(monkeypatch, tmp_path, "X.md", "Set `KRUSGRAPH_READ_ONLY=1`, `KRUSGRAPH_RATE_*` or `KRUSGRAPH_NOT_A_SETTING`.\n",
           site=False)
    out = lint.check_env(code)
    assert [f.message for f in out] == ["KRUSGRAPH_NOT_A_SETTING is not read anywhere in the code"]


def test_a_status_word_that_differs_from_tool_status(monkeypatch, tmp_path):
    from fabric_backend import tool_status as ts
    drafted = next(t for t in ts.STATUS if ts.plain(t) == "draft")
    registry = lint.tool_registry()
    _plant(monkeypatch, tmp_path, "DOCS.md", f"`{drafted}` (draft) is fine.\n`{drafted}` (experimental) is not.\n"
                                             f"| Tool | Status |\n| --- | --- |\n| `{drafted}` | Planned |\n")
    out = lint.check_status(registry)
    assert [f.line for f in out] == [2, 5] and all(drafted in f.message for f in out)


def test_banned_words_in_prose_but_not_in_addresses_or_code(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "x.html", '<a href="/partners">Try a pilot</a> <code>cost_sweep</code>\n'
                                            "<p>It is safer and saves time.</p>\n<p>From €49 a month.</p>\n")
    out = lint.check_banned()
    assert [(f.line, f.message) for f in out] == [(2, "banned in public text: 'safer'"), (2, "banned in public text: 'saves'"),
                                                  (3, "banned in public text: '€4'")]


def test_an_undefined_template_variable(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "x.html", "<p>{{PRODUCT}} at {{DOMAIN}}, {{NO_SUCH_VARIABLE}}</p>\n")
    out = lint.check_template_variables()
    assert [str(f) for f in out] == ["page_templates/x.html:1: [variables] {{NO_SUCH_VARIABLE}} is not defined in "
                                     "pages._vars() or the code"]


def test_links_in_docs_to_a_missing_file_heading_or_site_page(monkeypatch, tmp_path, client):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "OTHER.md").write_text("# Other\n\n## A heading, with commas\n", encoding="utf-8")
    _plant(monkeypatch, tmp_path, "X.md", "[ok](OTHER.md#a-heading-with-commas) [file](NOPE.md) [head](OTHER.md#nope)\n"
                                          "[site](https://krusgraph.com/docs/no-such-page) [page](/start)\n", site=False)
    out = lint.check_doc_links(client)
    assert [(f.line, f.message) for f in out] == [
        (1, "NOPE.md: no such file"), (1, "OTHER.md#nope: no heading #nope in OTHER.md"),
        (2, "https://krusgraph.com/docs/no-such-page: answers HTTP 404")]


def test_site_links_and_anchors_resolve_as_a_browser_would(client):
    assert lint.site_link_problem(client, "/docs/reference/test-status#test-status") == ""
    assert lint.site_link_problem(client, "/docs#test-status") == ""          # through /docs's anchor map (docs.js)
    assert lint.site_link_problem(client, "/docs#no-such-heading").startswith("no id #no-such-heading on /docs")
    assert lint.site_link_problem(client, "/start#no-such-id") == "no id #no-such-id on /start"
    assert lint.site_link_problem(client, "/no-such-page") == "answers HTTP 404"


def test_a_bare_url_before_a_semicolon_links_without_it():
    from fabric_backend import pages
    out = pages._md_to_html("reported as described at https://krusgraph.com/security; customers are told")
    assert '<a href="https://krusgraph.com/security">' in out


def test_a_retired_statement_on_a_rendered_page_is_found(monkeypatch, client):
    monkeypatch.setattr(lint, "RETIRED", [(r"is in public preview", "a planted phrase for this test")])
    lint._PAGE_CACHE.clear()
    out = [f for f in lint.check_site(client) if f.check == "stale"]
    assert out and all("a planted phrase for this test" in f.message for f in out)
    assert any(f.file == "fabric_backend/page_templates/DOCS.md" and f.line > 0 for f in out)


def test_a_rule_range_that_mixes_the_two_honest_ranges(monkeypatch, tmp_path):
    names, every = lint.rule_ranges()
    assert names == {"K0–K5", "R0–R4"} and every == {"K0–K6", "R0–R6"}       # infer.RULES today
    _plant(monkeypatch, tmp_path, "X.md", "rules K0–K5, R0–R4\nrules K0–K6, R0–R6\nrules K0–K5, R0–R5\n", site=False)
    assert [f.line for f in lint.check_rule_ranges()] == [3]
