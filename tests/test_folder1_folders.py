"""Round FOLDER1 (18 December 2026): one workspace folder per Krusgraph item, holding what its build creates
(fabric_backend/folders.py, workload_api.build_folder). Fabric's Folders API is faked; nothing here reaches Fabric."""
import json

import pytest

import importlib

from fabric_backend import folders as F

D = importlib.import_module("fabric_backend.deploy")

WS = "11111111-2222-3333-4444-555555555555"
FOLDER = "ffffffff-0000-0000-0000-000000000001"
OTHER = "ffffffff-0000-0000-0000-000000000002"
H = {"Authorization": "Bearer x"}


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body
        self.text = json.dumps(body) if body is not None else ""
        self.headers = {}

    def json(self):
        if self._body is None:
            raise ValueError("no body")
        return self._body


class FakeFolders:
    """GET /folders (root, recursive=false), GET /folders/{id}, POST /folders, as Fabric documents them."""

    def __init__(self, folders=(), create_status=201, create_body=None):
        self.folders = [dict(f) for f in folders]
        self.create_status, self.create_body = create_status, create_body
        self.calls: list[tuple[str, str, dict | None]] = []

    def __call__(self, method, url, headers, write=False, json=None, **kw):
        self.calls.append((method.upper(), url, json))
        path = url.split("?")[0]
        base = f"{F.FABRIC}/v1/workspaces/{WS}/folders"
        if method == "get" and path == base:
            return Resp(200, {"value": self.folders})
        if method == "get" and path.startswith(base + "/"):
            fid = path.rsplit("/", 1)[1]
            hit = next((f for f in self.folders if f["id"] == fid), None)
            return Resp(200, hit) if hit else Resp(404, {"errorCode": "FolderNotFound", "message": "not found"})
        if method == "post" and path == base:
            if self.create_status in (200, 201):
                made = {"id": FOLDER, "displayName": json["displayName"], "workspaceId": WS}
                self.folders.append(made)
                return Resp(self.create_status, made)
            return Resp(self.create_status, self.create_body or {"errorCode": "Forbidden", "message": "no"})
        return Resp(404, {"errorCode": "NotFound", "message": url})

    def posts(self):
        return [c for c in self.calls if c[0] == "POST"]


@pytest.fixture
def fake(monkeypatch):
    def install(**kw):
        f = FakeFolders(**kw)
        monkeypatch.setattr(D, "send", f)
        return f
    return install


# ------------------------------------------------------------------ the name rule ------------------------------------

@pytest.mark.parametrize("raw, want", [
    ("Krusgraph1", "Krusgraph1"),
    ("  Alpha AB sales  ", "Alpha AB sales"),
    ("Sales v1.2: Q4/EU?", "Sales v1_2_ Q4_EU_"),
    ('a~b"c#d.e&f*g:h<i>j?k/l{m|n}o', "a_b_c_d_e_f_g_h_i_j_k_l_m_n_o"),
    ("tab\there\x85", "tabhere"),
    ("recycled", "Krusgraph recycled"),
    ("RECYCLER", "Krusgraph RECYCLER"),
    ("", "Krusgraph"),
    ("   ", "Krusgraph"),
    (None, "Krusgraph"),
])
def test_the_folder_name_follows_fabrics_folder_name_rules(raw, want):
    assert F.folder_name(raw) == want


def test_a_long_name_is_cut_at_255_and_never_ends_in_a_space():
    got = F.folder_name("x" * 254 + " yyyy")
    assert len(got) <= 255 and got == got.strip() and got == "x" * 254


def test_the_rule_is_written_down():
    for part in ("control characters", "~", "255", "$recycle.bin", "Krusgraph"):
        assert part in F.NAME_RULE


# ------------------------------------------------------------------ create bodies -----------------------------------

def test_without_a_build_folder_create_bodies_are_unchanged():
    body = {"displayName": "shop_sales"}
    assert F.with_folder(body, "SemanticModel") is body


@pytest.mark.parametrize("typ", ["SemanticModel", "Report", "GraphQLApi", "Notebook", "DataPipeline", "DataAgent",
                                 "Lakehouse", "AppBackend"])
def test_inside_a_build_every_type_that_takes_a_folder_gets_its_id(typ):
    with F.use(FOLDER):
        assert F.with_folder({"displayName": "x"}, typ) == {"displayName": "x", "folderId": FOLDER}


def test_the_ontology_stays_at_the_root_because_create_ontology_takes_no_folder():
    with F.use(FOLDER):
        assert "folderId" not in F.with_folder({"displayName": "shop_onto"}, "Ontology")
    assert "Ontology" in F.NO_FOLDER_ID and "Create Ontology" in F.NOT_IN_FOLDER


def test_write_and_wait_adds_the_folder_to_a_create_and_never_to_an_update(monkeypatch):
    sent = []

    def send(method, url, headers, write=False, json=None, **kw):
        sent.append((url, json))
        return Resp(201, {"id": "new"})
    monkeypatch.setattr(D, "send", send)
    with F.use(FOLDER):
        D.write_and_wait(f"{D.FABRIC}/v1/workspaces/{WS}/notebooks", {"displayName": "n"}, H, mode="created", item_type="Notebook")
        D.write_and_wait(f"{D.FABRIC}/v1/workspaces/{WS}/notebooks/abc/updateDefinition", {"definition": {"parts": []}}, H,
                         mode="updated", item_type="Notebook", item_id="abc")
    assert sent[0][1]["folderId"] == FOLDER
    assert "folderId" not in sent[1][1]


def test_the_report_create_carries_the_folder(monkeypatch):
    import requests
    from fabric_backend import report
    got = {}

    def post(url, headers=None, json=None, timeout=None):
        got.update(json)
        return Resp(201, {"id": "r1"})
    monkeypatch.setattr(requests, "post", post)
    with F.use(FOLDER):
        report.create(report.payload("shop_report", "m1", WS), WS, token_provider=lambda: "t")
    assert got["folderId"] == FOLDER


# ------------------------------------------------------------------ find or create ----------------------------------

def test_the_folder_is_created_once_then_reused_by_its_stored_id(fake):
    f = fake()
    first = F.ensure(WS, "Krusgraph1", None, H, None)
    assert first["action"] == "created" and first["id"] == FOLDER and first["name"] == "Krusgraph1"
    assert f.posts() == [("POST", f"{F.FABRIC}/v1/workspaces/{WS}/folders", {"displayName": "Krusgraph1"})]
    again = F.ensure(WS, "Krusgraph1", FOLDER, H, None)
    assert again["action"] == "reused" and again["how"] == "stored_id" and again["id"] == FOLDER
    assert len(f.posts()) == 1


def test_a_renamed_krusgraph_item_keeps_its_stored_folder(fake):
    f = fake(folders=[{"id": FOLDER, "displayName": "Krusgraph1"}])
    got = F.ensure(WS, "Krusgraph1 renamed", FOLDER, H, None)
    assert got["id"] == FOLDER and got["name"] == "Krusgraph1" and not f.posts()


def test_a_folder_of_that_name_at_the_root_is_reused_without_the_write_permission(fake):
    f = fake(folders=[{"id": OTHER, "displayName": "Krusgraph1", "parentFolderId": FOLDER},   # nested: not this one
                      {"id": FOLDER, "displayName": "Krusgraph1"}])
    got = F.ensure(WS, "Krusgraph1", None, H, {"Workspace.Read.All", "Item.ReadWrite.All"})
    assert got["action"] == "reused" and got["how"] == "name" and got["id"] == FOLDER and not f.posts()


def test_a_stored_id_that_is_gone_falls_back_to_the_name(fake):
    f = fake(folders=[{"id": FOLDER, "displayName": "Krusgraph1"}])
    got = F.ensure(WS, "Krusgraph1", OTHER, H, None)
    assert got["id"] == FOLDER and got["how"] == "name" and not f.posts()


def test_without_workspace_readwrite_no_folder_is_created_and_the_reason_is_said(fake):
    f = fake()
    got = F.ensure(WS, "Krusgraph1", None, H, {"Workspace.Read.All", "Item.ReadWrite.All"})
    assert got["action"] == "root" and got["id"] is None and got["kind"] == "consent"
    assert "Workspace.ReadWrite.All" in got["error"] and "create a folder named Krusgraph1" in got["hint"]
    assert "admin consent" in got["hint"] and "18 December 2026" in got["error"]          # a tenant that consented earlier
    assert "top of the workspace" in got["words"] and not f.posts()


def test_a_refused_create_goes_to_the_root_with_fabrics_reason(fake):
    fake(create_status=403, create_body={"errorCode": "InsufficientPrivileges", "message": "The caller is not allowed"})
    got = F.ensure(WS, "Krusgraph1", None, H, None)
    assert got["action"] == "root" and got["id"] is None and got["kind"] == "no_access"
    assert "Workspace.ReadWrite.All" in got["hint"] and "Krusgraph1" in got["hint"]


def test_a_name_taken_meanwhile_is_reused_never_a_second_folder(fake, monkeypatch):
    f = fake(create_status=409, create_body={"errorCode": "FolderDisplayNameAlreadyInUse", "message": "in use"})
    real = f.__call__

    def racing(method, url, headers, write=False, json=None, **kw):
        r = real(method, url, headers, write=write, json=json, **kw)
        if method == "post":                                   # another step made it a moment ago
            f.folders.append({"id": OTHER, "displayName": "Krusgraph1"})
        return r
    monkeypatch.setattr(D, "send", racing)
    got = F.ensure(WS, "Krusgraph1", None, H, None)
    assert got["action"] == "reused" and got["id"] == OTHER and len(f.posts()) == 1


def test_a_folder_listing_that_fails_leaves_the_build_at_the_root(fake, monkeypatch):
    def broken(method, url, headers, write=False, json=None, **kw):
        return Resp(500, {"errorCode": "InternalError", "message": "boom"})
    monkeypatch.setattr(D, "send", broken)
    got = F.plan(WS, "Krusgraph1", None, H, None)
    assert got["action"] == "root" and got["kind"] == "fabric_unavailable" and got["id"] is None


def test_the_build_folder_is_resolved_on_the_first_create_only(fake):
    f = fake()
    b = F.BuildFolder(WS, "Krusgraph1", None, H, None)
    assert not f.calls                                         # nothing read before an item is created
    with F.use(b):
        one = F.with_folder({"displayName": "a"}, "Notebook")
        two = F.with_folder({"displayName": "b"}, "SemanticModel")
        F.with_folder({"displayName": "c"}, "Ontology")
    assert one["folderId"] == two["folderId"] == FOLDER and len(f.posts()) == 1 and b.result["action"] == "created"


def test_folder_events_carry_ids_and_never_names(fake):
    fake()
    lines = []
    F.ensure(WS, "Alpha AB Krusgraph1", None, H, None, log=lambda event, **kw: lines.append((event, kw)))
    assert lines == [("folder_created", {"folder_id": FOLDER})]
    assert "Alpha" not in json.dumps(lines)


# ------------------------------------------------------------------ the dry run -------------------------------------

def test_the_dry_run_names_the_folder_and_writes_nothing(fake):
    f = fake()
    got = F.plan(WS, "Krusgraph1", None, H, None)
    assert got["action"] == "create" and got["words"] == "Create makes the folder Krusgraph1 and puts the items in it."
    f.folders.append({"id": FOLDER, "displayName": "Krusgraph1"})
    got = F.plan(WS, "Krusgraph1", None, H, None)
    assert got["action"] == "reuse" and got["words"] == "Create puts the items in the folder Krusgraph1 (exists)."
    assert not f.posts()
