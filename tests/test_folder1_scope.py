"""FOLDER1 (18 December 2026): the workload app asks for Workspace.ReadWrite.All to create the item's folder; the hosted
MCP app does not. Approved by the owner in chat on 18 December 2026."""
from __future__ import annotations

import importlib
from pathlib import Path

from fabric_backend import access, admin_steps, folders
from tests.test_site import client  # noqa: F401  (the site's test client)

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "Workspace.ReadWrite.All"


def test_the_workload_app_asks_for_it_and_the_hosted_app_does_not():
    assert folders.CREATE_SCOPE == SCOPE
    assert [g.scope for g in access.WORKLOAD_ONLY][:1] == [SCOPE]        # LC3 adds Azure Storage after it
    g = access.WORKLOAD_ONLY[0]
    assert g.since == "18 December 2026" and g.runs == "no"
    assert g.tools == ("creates workspace folders: the one the Krusgraph item's outputs go in and, when Archive is switched "
                       "on, `_Archive`; when Archive is switched on, moves Krusgraph's own items into `_Archive` and back; "
                       "nothing is deleted, and Krusgraph never renames, changes settings of or deletes a workspace")
    assert SCOPE not in access.scopes()                              # hosted app: GRANTED, the deploy check's set
    deploy = importlib.import_module("deploy.azure_containerapp")
    assert all(SCOPE not in s for s in deploy.REQUIRED_SCOPES.values())
    assert SCOPE in [s for s, _, _ in access.NOT_REQUESTED]


def test_the_sentence_is_honest_about_breadth_and_reconsent():
    s = access.WORKLOAD_SENTENCE
    for said in ("its own Entra app", "allows changing workspaces", "only to create folders and, with Archive on, to move its own items",
                 "into `_Archive` and back", "Nothing is deleted",
                 "grants it again", "top of the workspace", "hosted app in the table above does not ask for it"):
        assert said in s, said
    assert s in access.table_md()
    assert 'id="workload-folder"' in access.table_html() and "<code>Workspace.ReadWrite.All</code>" in access.table_html()


def test_the_admin_steps_list_it_for_the_workload_app_only():
    assert SCOPE in [p for p, _, _ in admin_steps.workload_permissions()]
    assert SCOPE not in [p for p, _, _ in admin_steps.app_permissions()]


def test_it_page_and_docs_say_it(client):
    page = client.get("/it").text
    assert 'id="workload-folder"' in page and "only to create folders and, with Archive on, to move its own items" in page
    assert "only to create that folder" not in page                     # PERM1: ARCH1's Archive moves items too
    for doc in ("docs/WORKLOAD-DEV.md", "docs/TRUST-PACK.md", "docs/PILOT-ONBOARDING.md",
                "fabric_backend/page_templates/WORKLOAD-ATTESTATION.md"):
        text = (ROOT / doc).read_text(encoding="utf-8")
        assert SCOPE in text and "18 December 2026" in text, doc
