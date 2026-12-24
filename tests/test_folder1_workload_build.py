"""Round FOLDER1 (18 December 2026): the Krusgraph item's build puts what it creates in the item's folder, through
/workload/v1/build (workload_api.run_build_many), on the golden workspace of tests/golden_support.py with Fabric's
Folders API added. The MCP tools, called without a folder, are unchanged."""
import sys

import pytest

jwt = pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

import golden_support as gs  # noqa: E402
from test_workload_api import FABRIC_ORIGIN, SRC, WL, FakeJWKS, keys, tok  # noqa: E402,F401
from test_workload_build import EVERY_SCOPE, Fabric, ScopedOBO  # noqa: E402
from fabric_backend import server, workload_api  # noqa: E402
from fabric_backend.entra import Validator  # noqa: E402

FOLDER = "ffffffff-0000-0000-0000-000000000001"
WRITE = EVERY_SCOPE + " Workspace.ReadWrite.All"
OUTPUTS = [{"kind": "silver_notebook", "name": "shop_silver"}, {"kind": "semantic_model", "name": "shop_sales"},
           {"kind": "report", "name": "shop_report"}, {"kind": "ontology", "name": "shop_onto"}]


class FolderFabric(Fabric):
    """The golden workspace, with Folders - List, Get and Create."""

    def __init__(self, folders=(), create_status=201):
        super().__init__()
        self.folders, self.create_status, self.bodies = [dict(f) for f in folders], create_status, []

    def _route(self, method, url, body=None):
        path = url.split("?")[0]
        base = f"https://api.fabric.microsoft.com/v1/workspaces/{gs.WS}/folders"
        if path == base and method == "GET":
            self.calls.append((method, path))
            return gs.Response(200, {"value": self.folders})
        if path.startswith(base + "/") and method == "GET":
            self.calls.append((method, path))
            hit = next((f for f in self.folders if f["id"] == path.rsplit("/", 1)[1]), None)
            return gs.Response(200, hit) if hit else gs.Response(404, {"errorCode": "FolderNotFound", "message": "no"})
        if path == base and method == "POST":
            self.calls.append((method, path))
            if self.create_status != 201:
                return gs.Response(self.create_status, {"errorCode": "InsufficientPrivileges", "message": "not allowed"})
            made = {"id": FOLDER, "displayName": body["displayName"], "workspaceId": gs.WS}
            self.folders.append(made)
            return gs.Response(201, made)
        if method == "POST" and body is not None:
            self.bodies.append((path.rsplit("/", 1)[1], body))
        return super()._route(method, url, body)


@pytest.fixture
def make(keys, monkeypatch):
    import requests
    from starlette.applications import Starlette
    priv, pub = keys

    def build(scp=None, **kw):
        fake = FolderFabric(**kw)
        for verb in ("get", "post", "patch"):
            monkeypatch.setattr(requests, verb, getattr(fake, verb))
        monkeypatch.setitem(sys.modules, "pyodbc", gs.fake_pyodbc())
        monkeypatch.setattr(server, "limiter", None)
        app = Starlette(routes=workload_api.routes(WL, Validator(WL, FakeJWKS(pub)), ScopedOBO(scp)))
        return TestClient(app), fake, priv
    return build


def _post(client, path, body, priv):
    return client.post(workload_api.PREFIX + path, json=body, headers={"Authorization": f"Bearer {tok(priv)}", "Origin": FABRIC_ORIGIN})


def _build(client, priv, **extra):
    rv = _post(client, "/review", {**SRC, "decisions": []}, priv).json()["review"]
    r = _post(client, "/build", {**SRC, "review": rv, "outputs": OUTPUTS, **extra}, priv)
    assert r.status_code == 200, r.text
    return r.json()


def _creates(fake):
    return {route: body for route, body in fake.bodies if route in ("notebooks", "semanticModels", "reports", "ontologies")}


def _folder_posts(fake):
    return [c for c in fake.calls if c[0] == "POST" and c[1].endswith("/folders")]


def test_create_makes_the_folder_once_and_every_item_but_the_ontology_goes_in_it(make):
    client, fake, priv = make(scp=WRITE)
    out = _build(client, priv, dry_run=False, folder={"name": "Krusgraph1"})
    assert out["refused"] == 0, [c.get("refusal") or c["answer"].get("error") for c in out["outputs"]]
    made = _creates(fake)
    assert {r: b.get("folderId") for r, b in made.items()} == {"notebooks": FOLDER, "semanticModels": FOLDER, "reports": FOLDER,
                                                               "ontologies": None}
    assert len(_folder_posts(fake)) == 1
    assert out["folder"]["id"] == FOLDER and out["folder"]["action"] == "created" and out["folder"]["name"] == "Krusgraph1"
    onto = next(c for c in out["outputs"] if c["output"] == "ontology")
    assert "Create Ontology" in onto["folder_note"]


def test_a_second_create_with_the_stored_id_makes_no_second_folder(make):
    client, fake, priv = make(scp=WRITE, folders=[{"id": FOLDER, "displayName": "Krusgraph1"}])
    out = _build(client, priv, dry_run=False, folder={"name": "Krusgraph1", "id": FOLDER})
    assert not _folder_posts(fake) and out["folder"]["action"] == "reused" and out["folder"]["how"] == "stored_id"


def test_without_the_write_permission_a_folder_made_by_hand_is_used(make):
    client, fake, priv = make(scp=EVERY_SCOPE, folders=[{"id": FOLDER, "displayName": "Krusgraph1"}])
    out = _build(client, priv, dry_run=False, folder={"name": "Krusgraph1"})
    assert not _folder_posts(fake) and _creates(fake)["semanticModels"]["folderId"] == FOLDER


def test_without_the_write_permission_and_no_folder_the_items_go_to_the_root_and_the_answer_says_why(make):
    client, fake, priv = make(scp=EVERY_SCOPE)
    out = _build(client, priv, dry_run=False, folder={"name": "Krusgraph1"})
    assert out["refused"] == 0
    assert not _folder_posts(fake) and all("folderId" not in b for b in _creates(fake).values())
    f = out["folder"]
    assert f["action"] == "root" and f["kind"] == "consent" and "Workspace.ReadWrite.All" in f["error"]


def test_a_refused_folder_create_falls_back_to_the_root_with_the_reason(make):
    client, fake, priv = make(scp=None, create_status=403)
    out = _build(client, priv, dry_run=False, folder={"name": "Krusgraph1"})
    assert out["refused"] == 0 and len(_folder_posts(fake)) == 1
    assert all("folderId" not in b for b in _creates(fake).values())
    assert out["folder"]["action"] == "root" and out["folder"]["kind"] == "no_access" and out["folder"]["hint"]


def test_the_dry_run_names_the_folder_and_creates_nothing(make):
    client, fake, priv = make(scp=WRITE)
    out = _build(client, priv, folder={"name": "Krusgraph1"})
    assert out["dry_run"] is True and not _folder_posts(fake) and not _creates(fake)
    assert out["folder"]["words"] == "Create makes the folder Krusgraph1 and puts the items in it."
    client2, fake2, priv2 = make(scp=WRITE, folders=[{"id": FOLDER, "displayName": "Krusgraph1"}])
    out2 = _build(client2, priv2, folder={"name": "Krusgraph1"})
    assert out2["folder"]["words"] == "Create puts the items in the folder Krusgraph1 (exists)."


def test_without_a_folder_in_the_request_nothing_changes(make):
    client, fake, priv = make(scp=WRITE)
    out = _build(client, priv, dry_run=False)
    assert "folder" not in out and not [c for c in fake.calls if "/folders" in c[1]]
    assert all("folderId" not in b for b in _creates(fake).values())


def test_a_bad_folder_request_is_refused():
    with pytest.raises(workload_api.BadRequest):
        workload_api.folder_request({"name": "Krusgraph1", "id": "not-a-guid"})
    with pytest.raises(workload_api.BadRequest):
        workload_api.folder_request({"name": " "})
    assert workload_api.folder_request(None) is None
    assert workload_api.folder_request({"name": " Krusgraph1 ", "id": FOLDER.upper()}) == {"name": "Krusgraph1", "id": FOLDER}
