"""TROUBLE1 (25 December 2026): the docs page "When a call fails" (/docs/reference/when-a-call-fails) and the error
kinds of the code are the same list.

The kinds of the code are collected here, not typed: the keys of `errors.HINTS` (the registry `errors._answer` reads),
plus every literal `kind` of a dict that also has an `error` key (the answer format) in the modules an MCP tool call
passes through: the tools themselves (server.py, mcp_server.py), `errors.safe`, and what the wrapper around every tool
answers with (limits, entitlements, billing, demo_capacity, switches, tenant_access). The page has one `#### `kind``
section per kind, each with a JSON example of that kind, and no section for a kind the code lacks.

KINDS2 (25 December 2026): the helper modules a tool calls are in MODULES too (HELPERS), each with the tool that
reaches its error answer, read from the call path. A kind given as a module constant (`"kind": KIND`) is collected.
The guard at the end: every module that server.py or mcp_server.py imports, directly or through other modules, and
that builds an {"error": ..., "kind": ...} answer is in MODULES or in EXCLUDED with its reason. EXCLUDED holds the
modules whose error answers go only to the web app (/app and the site's pages) or to the workload API
(/workload/v1, the Krusgraph item in Fabric): no tool function returns them, so their kinds are not on the page."""
import ast
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import errors, server

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "fabric_backend"
BASE = ("errors.py", "server.py", "mcp_server.py", "limits.py", "entitlements.py", "billing.py", "demo_capacity.py",
        "switches.py", "tenant_access.py")
# KINDS2: a helper module -> the tool whose answer its error answer is in, as the call path reads today.
HELPERS = {
    "hardening_c.py": "create_drift_monitor with dry_run=false (server._alert_guard -> refusal), KRUSGRAPH_ALERT_GUARD",
    "lineage.py": "lineage with table= (impact, under the answer's `impact`)",
    "linear_text.py": "compare_semantic_model and directlake_move_draft (server._model_tmdl -> tmdl_too_large)",
    "migrate/create_metrics.py": "create_semantic_model with metrics= and dry_run=false (server._create_model -> Work.refusal), KRUSGRAPH_MIGRATION_METRICS",
    "migration_tools.py": "migration_compare (table_not_found: no table of the export in the Fabric schema), KRUSGRAPH_MIGRATION_TOOLS",
    "platforms/base.py": "the local server's tools on a platform that lacks one (mcp_server: Unsupported.answer)",
    "rayfin_app.py": "rayfin_connector (first_check -> off_card)",
    "read_address.py": "any tool called at /mcp/read that the address does not serve (make -> refusal)",
    "record_match.py": "match_records (MatchInputError.answer; its kind is passed in, bad_input today)",
    "report.py": "create_report (conflict)",
    "run_results.py": "lineage with runs= (server._run_results -> answer)",
    "sweep_apply.py": "sweep_apply (run), KRUSGRAPH_SWEEP_APPLY",
    "sweep_readers.py": "cost_sweep (unsupported, no_access), KRUSGRAPH_SWEEP",
    "table_gap.py": "list_tables and start with sync_sql_endpoint=true (server._sql_sync -> sync, under `sql_endpoint_sync`)",
    "verify_build.py": "verify_build (result -> consent_answer, under the answer's `consent`)",
}
MODULES = BASE + tuple(HELPERS)
_APP = "answers the web app's own requests (/app or the site's pages); no tool function calls it"
_WORKLOAD = "answers the workload API (/workload/v1) and /app; no tool function calls the functions that build its error answers"
EXCLUDED = {
    "app_trial.py": _APP,
    "build_all.py": _APP,
    "care_fix.py": _WORKLOAD,
    "create_guard.py": _WORKLOAD,
    "demo_app.py": "the demo's browser session and the CLI; no tool function calls it",
    "folders.py": "tools use only with_folder, which builds no error answer; plan and ensure are the workload API's",
    "guided_agent.py": _APP,
    "guided_app.py": _APP,
    "guided_audit.py": _APP,
    "guided_build.py": _WORKLOAD,
    "guided_care.py": _WORKLOAD,
    "guided_cleanup.py": _WORKLOAD,
    "guided_drafts.py": _APP,
    "guided_handoff.py": _APP,
    "guided_lakehouses.py": _APP,
    "guided_ossie.py": _APP,
    "guided_outside.py": _APP,
    "guided_studio.py": "tools use only saw_review, which builds no error answer; the rest is /app's studio view",
    "invoice_entitlements.py": "tools use only revoked, decide and allows; its error answers are the admin route's (handle)",
    "keep_fresh.py": "tools use only propose and direct_lake_rows; schedule, pause, remove and refresh run from the "
                     "workload API (workload_api.run_keep_fresh) and /app",
    "operations.py": _WORKLOAD,
    "stuck.py": "COACH1: _said reads start's own answer as an error for the rules inside look(); that copy is never returned",
    "studio_state.py": _APP,
    "tenant_admin.py": _APP,
    "workload_api.py": "the workload API itself; tools use only its plan marker, token_scopes and count_document_links",
    "workload_limits.py": _WORKLOAD,
}
ROOTS = ("server.py", "mcp_server.py")
PATH = "/docs/reference/when-a-call-fails"
TITLE = "### When a call fails"


def _error_answers(tree: ast.Module) -> list[ast.expr]:
    """The `kind` value of each dict display that also has the key `error` (the answer format)."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
            if "kind" in keys and "error" in keys:
                out.append(node.values[keys.index("kind")])
    return out


def _literal_kinds(path: Path) -> set[str]:
    """Each literal `kind` of a dict display that also has the key `error`, and each one given as a module constant
    (`KIND = "..."` at the top level, then `"kind": KIND`). A kind passed on from elsewhere (`exc.kind`,
    `said.get("kind")`) names no new kind and is left out."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    constants = {target.id: node.value.value for node in tree.body
                 if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
                 for target in node.targets if isinstance(target, ast.Name)}
    out = set()
    for value in _error_answers(tree):
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            out.add(value.value)
        elif isinstance(value, ast.Name) and value.id in constants:
            out.add(constants[value.id])
    return out


def code_kinds() -> set[str]:
    kinds = set(errors.HINTS)
    for name in MODULES:
        kinds |= _literal_kinds(PKG / name)
    return kinds


def _section() -> str:
    text = (PKG / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    start = text.index(TITLE + "\n")
    end = re.search(r"^#{2,3} ", text[start + len(TITLE):], re.M)
    return text[start:start + len(TITLE) + end.start()] if end else text[start:]


def _parts() -> dict[str, str]:
    """kind -> the text of its section (from its `#### `kind`` heading to the next heading)."""
    pieces = re.split(r"^#### `([a-z_]+)`[^\n]*\n", _section(), flags=re.M)
    return dict(zip(pieces[1::2], pieces[2::2]))


def test_the_collector_finds_the_known_kinds():
    kinds = code_kinds()
    for known in ("not_found", "no_access", "capacity", "sign_in", "consent", "schema_not_found", "timeout",
                  "rate_limited", "time_limit", "schema_ambiguous", "switched_off", "capacity_starting", "upgrade",
                  "too_large", "outside_organisation", "nothing_named", "too_many", "network", "fabric_failed",
                  "not_available_here"):                       # the last seven: KINDS2, from the helper modules
        assert known in kinds, known
    assert len(kinds) >= len(errors.HINTS) and all(re.fullmatch(r"[a-z_]+", k) for k in kinds), sorted(kinds)


def test_every_kind_of_the_code_has_a_section_and_the_page_lists_no_other():
    headings = re.findall(r"^#### `([a-z_]+)`", _section(), flags=re.M)
    assert len(headings) == len(set(headings)), sorted(h for h in headings if headings.count(h) > 1)
    kinds = code_kinds()
    assert sorted(kinds - set(headings)) == [], "kinds of the code without a section on the page"
    assert sorted(set(headings) - kinds) == [], "sections for kinds the code does not answer with"


@pytest.mark.parametrize("kind", sorted(code_kinds()))
def test_each_section_has_an_example_answer_of_its_kind(kind):
    part = _parts()[kind]
    blocks = re.findall(r"```json\n(.*?)```", part, re.S)
    assert blocks, kind
    for block in blocks:
        answer = json.loads(block)
        assert answer["kind"] == kind and isinstance(answer["error"], str) and answer["error"], kind
    assert re.search(r"^\*\*When:\*\*", part, re.M) and re.search(r"^\*\*What to do:\*\*", part, re.M), kind


def test_a_hint_quoted_from_the_registry_is_the_registrys_own():
    """An example whose hint starts like the registry's hint for that kind carries it whole, so the page cannot drift
    from `errors.HINTS` in the middle of a sentence."""
    seen = 0
    for kind, part in _parts().items():
        for block in re.findall(r"```json\n(.*?)```", part, re.S):
            hint = json.loads(block).get("hint", "")
            base = errors.HINTS.get(kind, "")
            if base and hint[:40] == base[:40]:
                assert hint.startswith(base), kind
                seen += 1
    assert seen >= 15, seen


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def test_the_page_is_served_and_is_in_the_menu_the_sitemap_and_llms_txt(client):
    page = client.get(PATH)
    assert page.status_code == 200 and "When a call fails" in page.text and "{{" not in page.text
    assert f'href="{PATH}"' in client.get("/docs").text
    assert "https://krusgraph.test" + PATH in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    assert f"(https://krusgraph.test{PATH})" in client.get("/llms.txt").text
    md = client.get(PATH + ".md")
    assert md.status_code == 200 and "{{" not in md.text
    assert TITLE in client.get("/llms-full.txt").text
    for kind in code_kinds():
        assert f"<code>{kind}</code>" in page.text, kind


def test_every_internal_link_on_the_page_answers(client):
    page = client.get(PATH).text
    article = page[page.index('<article class="prose docs">'):page.index("</article>")]
    hrefs = set(re.findall(r'href="(/[^"]*)"', article))
    assert hrefs
    for href in sorted(hrefs):
        target, _, frag = href.partition("#")
        got = client.get(target or PATH)
        assert got.status_code == 200, href
        if frag:
            assert f'id="{frag}"' in got.text, href


def test_troubleshooting_and_first_time_errors_point_to_the_page(client):
    for path in ("/docs/troubleshooting", "/docs/get-started/first-time-errors"):
        assert f'href="{PATH}"' in client.get(path).text, path


# ------------------------------------------------------------------ KINDS2: the guard on the module list -------------

def _module_file(name: str) -> str | None:
    """`a.b` of the package as its file under fabric_backend, or None when there is no such module."""
    base = PKG.joinpath(*name.split("."))
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py").relative_to(PKG).as_posix()
    if (base / "__init__.py").is_file():
        return (base / "__init__.py").relative_to(PKG).as_posix()
    return None


def _imports(rel: str) -> set[str]:
    """The package's own modules that the file imports, anywhere in it (a function's own import counts)."""
    here = [] if "/" not in rel else rel.split("/")[:-1]
    out = set()
    for node in ast.walk(ast.parse((PKG / rel).read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.ImportFrom):
            if node.level:
                up = here[:len(here) - (node.level - 1)]
                base = ".".join(up + ([node.module] if node.module else []))
            elif (node.module or "").split(".")[0] == "fabric_backend":
                base = ".".join(node.module.split(".")[1:])
            else:
                continue
            names = [base] + [f"{base}.{a.name}" if base else a.name for a in node.names]
        elif isinstance(node, ast.Import):
            names = [a.name.partition(".")[2] for a in node.names if a.name.split(".")[0] == "fabric_backend"]
        for name in names:
            parts = name.split(".") if name else []
            for i in range(1, len(parts) + 1):               # a.b.c also loads a and a.b
                found = _module_file(".".join(parts[:i]))
                if found:
                    out.add(found)
    return out


def tool_modules() -> set[str]:
    """Every module of the package that the tool modules (ROOTS) import, directly or through other modules."""
    seen, todo = set(), list(ROOTS)
    while todo:
        rel = todo.pop()
        if rel not in seen:
            seen.add(rel)
            todo += sorted(_imports(rel) - seen)
    return seen


def _builds_error_answers(rel: str) -> bool:
    return bool(_error_answers(ast.parse((PKG / rel).read_text(encoding="utf-8"))))


def test_the_import_walk_reaches_the_helper_modules():
    reached = tool_modules()
    assert set(MODULES) <= reached, sorted(set(MODULES) - reached)
    assert {"platforms/base.py", "keep_fresh.py", "workload_api.py", "guided_app.py"} <= reached
    assert len(reached) > 100, len(reached)


def test_a_module_tools_import_that_builds_error_answers_is_listed_or_excluded_with_a_reason():
    """A new helper module with {"error", "kind"} answers fails here until someone reads its call path and puts it in
    HELPERS (then its kinds need sections on the page) or in EXCLUDED with the reason no tool answers with them."""
    building = {rel for rel in tool_modules() if _builds_error_answers(rel)}
    unlisted = sorted(building - set(MODULES) - set(EXCLUDED))
    assert unlisted == [], "modules with error answers that are in neither MODULES nor EXCLUDED: " + ", ".join(unlisted)


def test_the_lists_hold_only_modules_that_exist_and_build_error_answers_and_do_not_overlap():
    assert sorted(set(MODULES) & set(EXCLUDED)) == []
    assert len(MODULES) == len(set(MODULES))
    for rel in (*HELPERS, *EXCLUDED):
        assert (PKG / rel).is_file(), rel
        assert _builds_error_answers(rel), f"{rel} builds no error answer any more: take it off the list"
    for rel, why in {**HELPERS, **EXCLUDED}.items():
        assert isinstance(why, str) and len(why.strip()) >= 20, rel


def test_the_guard_notices_a_module_that_is_on_neither_list(monkeypatch):
    """The guard is not empty: with one helper taken off the list, it names that module."""
    import sys
    this = sys.modules[__name__]
    monkeypatch.setattr(this, "MODULES", tuple(m for m in MODULES if m != "linear_text.py"))
    with pytest.raises(AssertionError, match="linear_text.py"):
        test_a_module_tools_import_that_builds_error_answers_is_listed_or_excluded_with_a_reason()
