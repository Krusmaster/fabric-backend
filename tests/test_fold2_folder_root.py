"""Round FOLD2 (23 December 2026): the ways a Create's items could end up at the top of the workspace although the
Krusgraph item asked for its folder (FOLDER1). Each Create step is its own /build request (only: [kind]) in the editor;
these tests send the steps one by one, as the editor does, on the golden workspace with Fabric's Folders API faked.
Nothing here reaches Fabric."""
import pytest

pytest.importorskip("jwt")

import test_folder1_folders as unit  # noqa: E402
from test_folder1_folders import FOLDER, H, OTHER, WS, fake  # noqa: E402,F401
from test_folder1_workload_build import WRITE, _folder_posts, _post, make  # noqa: E402,F401
from test_workload_api import SRC, keys  # noqa: E402,F401
from fabric_backend import folders as F  # noqa: E402

STEPS = [{"kind": "silver_notebook", "name": "shop_silver"}, {"kind": "gold_views", "name": "shop_gold"},
         {"kind": "pipeline", "name": "shop_pipe"}, {"kind": "data_agent", "name": "shop_agent"},
         {"kind": "semantic_model", "name": "shop_sales"}, {"kind": "ontology", "name": "shop_onto"}]
CREATES = {"notebooks", "dataPipelines", "dataAgents", "semanticModels", "graphQLApis", "reports", "ontologies"}


def _steps(client, priv, steps=STEPS, **extra):
    rv = _post(client, "/review", {**SRC, "decisions": []}, priv).json()["review"]
    answers = {}
    for o in steps:
        r = _post(client, "/build", {**SRC, "review": rv, "outputs": steps, "only": [o["kind"]], "dry_run": False,
                                     "skip_built": True, **extra}, priv)
        assert r.status_code == 200, r.text
        answers[o["kind"]] = r.json()
    return answers


def test_every_step_of_a_create_puts_its_items_in_the_one_folder_but_the_ontology(make):
    client, fake_fabric, priv = make(scp=WRITE)
    _steps(client, priv, folder={"name": "krusgraph_cert"})
    made = [(route, body.get("folderId")) for route, body in fake_fabric.bodies if route in CREATES]
    assert {r for r, _ in made} >= {"notebooks", "dataPipelines", "dataAgents", "semanticModels", "ontologies"}
    assert all(fid == FOLDER for r, fid in made if r != "ontologies")
    assert [fid for r, fid in made if r == "ontologies"] == [None]
    assert len(_folder_posts(fake_fabric)) == 1                     # made by the first step, found by the others


def test_a_step_that_makes_only_the_ontology_says_it_stays_at_the_top(make):
    client, fake_fabric, priv = make(scp=WRITE, folders=[{"id": FOLDER, "displayName": "krusgraph_cert"}])
    onto = _steps(client, priv, steps=[{"kind": "ontology", "name": "shop_onto"}], folder={"name": "krusgraph_cert"})["ontology"]
    card = onto["outputs"][0]
    assert card["folder_note"] == F.NOT_IN_FOLDER and "top of the workspace" in card["folder_note"]
    assert not _folder_posts(fake_fabric)                           # read only: no folder made for a note


def test_the_ontology_step_says_nothing_of_a_folder_that_cannot_be_there(make):
    client, fake_fabric, priv = make(scp=WRITE.replace(" Workspace.ReadWrite.All", ""))
    onto = _steps(client, priv, steps=[{"kind": "ontology", "name": "shop_onto"}], folder={"name": "krusgraph_cert"})["ontology"]
    assert "folder_note" not in onto["outputs"][0] and not _folder_posts(fake_fabric)


def test_without_a_folder_asked_the_ontology_step_is_unchanged(make):
    client, fake_fabric, priv = make(scp=WRITE)
    onto = _steps(client, priv, steps=[{"kind": "ontology", "name": "shop_onto"}])["ontology"]
    assert "folder_note" not in onto["outputs"][0] and "folder" not in onto
    assert not [c for c in fake_fabric.calls if "/folders" in c[1]]


def test_a_name_taken_in_other_letter_case_is_that_folder_never_the_root(fake, monkeypatch):
    f = fake(folders=[{"id": OTHER, "displayName": "Krusgraph_Cert"}], create_status=409,
             create_body={"errorCode": "FolderDisplayNameAlreadyInUse", "message": "Folder display name is already used."})
    got = F.ensure(WS, "krusgraph_cert", None, H, None)
    assert got["action"] == "reused" and got["id"] == OTHER and len(f.posts()) == 1


def test_letter_case_alone_never_picks_a_folder_before_fabric_says_the_name_is_taken(fake):
    f = fake(folders=[{"id": OTHER, "displayName": "Krusgraph_Cert"}])
    assert F.plan(WS, "krusgraph_cert", None, H, None)["action"] == "create"
    got = F.ensure(WS, "krusgraph_cert", None, H, None)
    assert got["action"] == "created" and got["id"] == FOLDER and len(f.posts()) == 1


def test_same_name_prefers_the_exact_name():
    found = [{"id": OTHER, "displayName": "KRUSGRAPH_CERT"}, {"id": FOLDER, "displayName": "krusgraph_cert"}]
    assert F.same_name(found, "krusgraph_cert")["id"] == FOLDER
    assert F.same_name(found[:1], "krusgraph_cert")["id"] == OTHER
    assert F.same_name([], "krusgraph_cert") is None


@pytest.mark.parametrize("status, code, kind", [
    (403, "InsufficientPrivileges", "no_access"),
    (400, "InvalidFolderDisplayName", None),
    (400, "TooManyFolders", None),
    (400, "WorkspaceNotSupported", None),
])
def test_every_refused_folder_create_goes_to_the_root_with_a_reason_and_a_hint(fake, status, code, kind):
    fake(create_status=status, create_body={"errorCode": code, "message": code})
    got = F.ensure(WS, "krusgraph_cert", None, H, None)
    assert got["action"] == "root" and got["id"] is None and got["error"] and got["hint"]
    assert got["words"].startswith("The items go to the top of the workspace")
    if kind:
        assert got["kind"] == kind


def test_a_folders_api_that_is_not_there_leaves_the_build_at_the_root_with_a_reason(fake, monkeypatch):
    def missing(method, url, headers, write=False, json=None, **kw):
        return unit.Resp(404, {"errorCode": "EntityNotFound", "message": "no route"})
    monkeypatch.setattr(unit.D, "send", missing)
    got = F.ensure(WS, "krusgraph_cert", None, H, None)
    assert got["action"] == "root" and got["error"] and got["hint"]
