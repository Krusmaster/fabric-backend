"""PERM1 (22 December 2026, approved by the owner): the permission texts after ARCH1 and TBL1.

1. Workspace.ReadWrite.All (the workload's own app): the words say folders and, when Archive is switched on, moving
   Krusgraph's own items into `_Archive` and back; nothing is deleted (tests/test_folder1_scope.py pins the exact text).
2. Lakehouse.Read.All and OneLake.Read.All: opt-in, off by default, behind one switch (table_compare); the default
   sign-in, the consent link and the deploy check's base set ask for nothing more than before.
3. IGF1's refresh_metadata: no longer documented (tests/test_igf1_ignite.py checks the alias itself).
"""
from __future__ import annotations

import importlib
from pathlib import Path

from fabric_backend import access, admin_steps, entra, schedules, start_guide

ROOT = Path(__file__).resolve().parents[1]
NEW = ("Lakehouse.Read.All", "OneLake.Read.All")


def _opt(scope: str) -> access.OptIn:
    return next(o for o in access.OPT_IN if o.scope == scope)


def test_both_read_scopes_are_opt_in_and_off_by_default(monkeypatch):
    monkeypatch.delenv(access.TABLE_COMPARE_ENV, raising=False)
    assert access.OPT_IN[0].scope == "DataPipeline.Execute.All"          # pipeline_execute_on() reads the first one
    for scope in NEW:
        o = _opt(scope)
        assert o.resource == access.FABRIC and o.switch == "table_compare" and o.variable == access.TABLE_COMPARE_ENV
        assert o.since == access.TABLE_COMPARE_SINCE == "22 December 2026" and o.runs == "no: it only reads"
        assert not access.opt_in_on(o)
        assert scope not in access.scopes()                              # not what the deploy check always demands
        assert schedules._scope(scope)["krusgraph_app"] == "opt-in, off unless the operator turns it on"
    assert not access.pipeline_execute_on()


def test_no_default_request_asks_for_more_than_before(monkeypatch):
    monkeypatch.delenv(access.TABLE_COMPARE_ENV, raising=False)
    assert entra.FABRIC_SCOPE == "https://api.fabric.microsoft.com/.default"
    assert entra.SQL_SCOPE == "https://database.windows.net/.default"
    deploy = importlib.import_module("deploy.azure_containerapp")
    fabric_id = access.RESOURCE_IDS[access.FABRIC]
    for scope in NEW:
        assert scope not in deploy.required_scopes({})[fabric_id]
        assert all(scope not in s for s in deploy.REQUIRED_SCOPES.values())
    listed = [s for s, _ in start_guide.scopes_listed()]                 # the IT e-mail and step 1 of /start
    assert not set(NEW) & set(listed)
    assert "scope=" not in admin_steps.consent_link("cid")               # admin consent names no scope at all


def test_the_switch_turns_them_on_for_it_and_start(monkeypatch):
    monkeypatch.setenv(access.TABLE_COMPARE_ENV, "1")
    assert all(access.opt_in_on(_opt(s)) for s in NEW) and not access.pipeline_execute_on()
    assert set(NEW) <= {s for s, _ in start_guide.scopes_listed()}
    md = access.table_md()
    assert md.count("on for this server") == 2


def test_it_table_and_admin_steps_say_what_each_is_for(monkeypatch):
    monkeypatch.delenv(access.TABLE_COMPARE_ENV, raising=False)
    md = access.table_md()
    for scope in NEW:
        assert f"Opt-in: `{scope}` (Fabric), opt-in since 22 December 2026; off for this server until the operator turns on `table_compare`" in md
    assert "Tables - List Tables" in md and "OneLake Shortcuts - List Shortcuts" in md and "could not compare" in md
    assert "<code>Lakehouse.Read.All</code>" in access.table_html()
    optional = [p for p, _, note in admin_steps.app_permissions() if note.startswith("optional")]
    assert set(NEW) <= set(optional)


def test_scopes_md_documents_them_with_learn_and_the_fallback():
    doc = (ROOT / "docs/SCOPES.md").read_text(encoding="utf-8")
    sec = doc.split("## Comparing a lakehouse's tables", 1)[1].split("\n## ", 1)[0]
    for said in ("opt-in and off by default", "`table_compare`", "KRUSGRAPH_TABLE_COMPARE=1",
                 "https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/tables/list-tables",
                 "https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/list-shortcuts",
                 "Path - List", "could not compare", "no default sign-in asks for more than before"):
        assert said in sec, said
    assert "| `Lakehouse.Read.All` **or** `Lakehouse.ReadWrite.All` | **opt-in, off by default**" in doc
    assert "| `OneLake.Read.All` **or** `OneLake.ReadWrite.All` | **opt-in, off by default**" in doc


def test_refresh_metadata_is_no_longer_documented():
    for path in [*(ROOT / "docs").rglob("*.md"), ROOT / "README.md", *(ROOT / "fabric_backend/page_templates").rglob("*")]:
        if path.is_file():
            assert "refresh_metadata" not in path.read_text(encoding="utf-8", errors="ignore"), path
