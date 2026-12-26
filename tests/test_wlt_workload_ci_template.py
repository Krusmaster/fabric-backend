"""WLT (4 December 2026): templates/fabric-workload-ci, the reusable copy of our workload package automation.

Checked here, with no network, no Fabric and no GitHub:
- the folder holds nothing specific to this product: no product or company name, app id, host, GitHub or tenant id,
  version history or resource name; the source repository is named only in its attribution lines;
- the MIT notice: LICENSE in the folder and a header in every file;
- the workflow parses, runs only on main and by hand, has least-privilege permissions, pinned actions, no secrets and
  no Fabric, Entra or Azure call;
- the script on a synthetic manifest in a temporary git repository: the package, the checks, versions that only grow,
  the diff against a tag, the issue's baseline, title and body; and it lays out our own manifest the same way
  workload/scripts/build_package.py does.
"""
from __future__ import annotations
import codecs as _codecs

import importlib.util
import io
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest
import yaml

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "fabric-workload-ci"
WF_PATH = TEMPLATE / ".github" / "workflows" / "fabric-workload-package.yml"
SCRIPT = TEMPLATE / ".github" / "fabric-workload-ci" / "fabric_workload_ci.py"
APP = "11111111-2222-3333-4444-555555555555"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


fwci = _load("wlt_fabric_workload_ci", SCRIPT)


def _files():
    return sorted(p for p in TEMPLATE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


# ------------------------------------------------------------------ nothing product-specific

FORBIDDEN = [
    r"krusgraph", _r("xehfr") + r"\s+consulting", r"org\.krus", r"modeler",
    r"853a0cf0", r"44801570", r"1428587556",                        # the workload app, the GitHub owner and repo ids
    r"1\.0\.139[56]", r"3610190",                                   # our version history and first baseline
    r"workload\.krusgraph", r"krusgraph\.com", r"\.azurecontainerapps\.io", r"azurecr\.io",
    r"org-config/workloads/publish",                                # the portal link as seen in our tenant
    r"cloud shell", r"\bsweden", _r("thfgni"),
]


def test_the_template_has_the_expected_files():
    rel = {p.relative_to(TEMPLATE).as_posix() for p in _files()}
    assert rel == {"README.md", "LICENSE", ".github/workflows/fabric-workload-package.yml",
                   ".github/fabric-workload-ci/fabric_workload_ci.py"}


@pytest.mark.parametrize("pattern", FORBIDDEN)
def test_no_product_specific_strings(pattern):
    hits = []
    for p in _files():
        text = p.read_text(encoding="utf-8")
        if p.name == "LICENSE":                     # MIT requires the copyright line; nothing else may be specific
            text = re.sub(r"^Copyright \(c\) .*$", "", text, flags=re.M)
        if re.search(pattern, text, flags=re.I):
            hits.append(p.relative_to(TEMPLATE).as_posix())
    assert hits == [], (pattern, hits)


def test_the_source_repository_is_named_only_in_attribution():
    for p in _files():
        text = p.read_text(encoding="utf-8")
        rest = re.sub(r"(https://github\.com/)?Krusmaster/fabric-backend", "", text)
        assert "krusmaster" not in rest.lower(), p
        if p.name != "LICENSE":
            assert "Krusmaster/fabric-backend" in text, f"{p.name} lacks the attribution"


def test_no_guid_other_than_placeholders():
    guid = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
    for p in _files():
        found = set(guid.findall(p.read_text(encoding="utf-8"))) - {"00000000-0000-0000-0000-000000000000"}
        assert not found, (p, found)


def test_mit_header_and_license():
    lic = (TEMPLATE / "LICENSE").read_text(encoding="utf-8")
    # LIC1: the root LICENSE is the BSL; the template stays MIT, word for word the MIT text the repository had up to the
    # cutoff commit LICENSE names, kept in LICENSES/ (NOTICE lists the template as MIT).
    assert lic == (ROOT / "LICENSES" / "MIT-before-2026-12-24.txt").read_text(encoding="utf-8")
    assert lic.startswith("MIT License")
    for p in _files():
        if p.name != "LICENSE":
            head = p.read_text(encoding="utf-8")[:600]
            assert "SPDX-License-Identifier: MIT" in head, p
    readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
    assert "may be copied, changed and redistributed under the MIT License" in readme


def test_readme_covers_the_steps_and_the_manual_upload():
    readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
    for words in ("Builds the `.nupkg`", "Runs the manifest checks", "version that only grows", "Tags the commit",
                  "Opens or updates one issue", "documents no API", "read on 4 December 2026",
                  "https://learn.microsoft.com/en-us/rest/api/fabric/admin/workloads",
                  "https://learn.microsoft.com/en-us/fabric/extensibility-toolkit/tutorial-publish-workload",
                  "## Prerequisites", "## Repository variables", "## Permissions (least privilege)",
                  "## Adopt it in 10 minutes", "pattern"):
        assert words in readme, words
    for banned in ("certified", "endorsed", "partner", "generally available", "integrated with", "faster", "saves",
                   "proven", "nothing leaves fabric"):
        assert banned not in readme.lower(), banned


# ------------------------------------------------------------------ the workflow

WF_TEXT = WF_PATH.read_text(encoding="utf-8")
WF = yaml.safe_load(WF_TEXT)


def test_workflow_parses_and_runs_on_main_and_by_hand_only():
    on = WF.get("on", WF.get(True))
    assert set(on) == {"push", "workflow_dispatch"}
    assert on["push"]["branches"] == ["main"]
    assert "Workload/Manifest/**" in on["push"]["paths"]
    assert WF["concurrency"]["cancel-in-progress"] is False


def test_workflow_least_privilege():
    assert WF["permissions"] == {}
    jobs = WF["jobs"]
    assert set(jobs) == {"no-variable", "package"}
    assert jobs["no-variable"]["permissions"] == {}
    assert jobs["package"]["permissions"] == {"contents": "write", "issues": "write"}


def test_workflow_pins_actions_and_uses_no_secret_or_cloud_call():
    uses = re.findall(r"uses:\s*([^\s#]+)", WF_TEXT)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in uses), uses
    assert "secrets." not in WF_TEXT
    for word in ("azure/login", "id-token", "api.fabric.microsoft.com", "login.microsoftonline", "curl ", "az "):
        assert word not in WF_TEXT, word
    for var in ("FABRIC_WORKLOAD_NAME", "FABRIC_WORKLOAD_FRONTEND_APP_ID", "FABRIC_WORKLOAD_FRONTEND_URL"):
        assert f"vars.{var}" in WF_TEXT


def test_workflow_calls_the_script_it_ships():
    steps = " ".join(s.get("run", "") for s in WF["jobs"]["package"]["steps"])
    for cmd in ("baseline", "package", "outputs", "title", "body"):
        assert f'"$TOOL" {cmd}' in steps, cmd
    assert WF["jobs"]["package"]["env"]["TOOL"] == ".github/fabric-workload-ci/fabric_workload_ci.py"


# ------------------------------------------------------------------ the script on a synthetic manifest

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo,
                          capture_output=True, text=True, check=True).stdout


def _manifest(root: Path, display: str = "Contoso Sample") -> Path:
    m = root / "Workload" / "Manifest"
    (m / "items" / "HelloItem").mkdir(parents=True, exist_ok=True)
    (m / "assets" / "images").mkdir(parents=True, exist_ok=True)
    (m / "WorkloadManifest.xml").write_text(
        "<?xml version='1.0' encoding='utf-8'?><WorkloadManifestConfiguration SchemaVersion=\"2.0.0\">"
        "<Workload WorkloadName=\"{{WORKLOAD_NAME}}\" HostingType=\"FERemote\"><Version>{{WORKLOAD_VERSION}}</Version>"
        "<RemoteServiceConfiguration><CloudServiceConfiguration><Cloud>Public</Cloud><AADFEApp><AppId>{{FRONTEND_APPID}}"
        "</AppId></AADFEApp><Endpoints><ServiceEndpoint><Name>Frontend</Name><Url>{{FRONTEND_URL}}</Url>"
        "</ServiceEndpoint></Endpoints></CloudServiceConfiguration></RemoteServiceConfiguration></Workload>"
        "</WorkloadManifestConfiguration>", encoding="utf-8")
    (m / "items" / "HelloItem" / "HelloItem.xml").write_text(
        "<?xml version='1.0' encoding='utf-8'?><ItemManifestConfiguration SchemaVersion=\"2.0.0\">"
        "<Item TypeName=\"{{WORKLOAD_NAME}}.Hello\" Category=\"Data\"><Workload WorkloadName=\"{{WORKLOAD_NAME}}\" />"
        "</Item></ItemManifestConfiguration>", encoding="utf-8")
    (m / "items" / "HelloItem" / "HelloItem.json").write_text('{"name": "Hello"}', encoding="utf-8")
    (m / "Product.json").write_text(json.dumps({"name": "Product", "displayName": display}), encoding="utf-8")
    (m / "assets" / "images" / "icon.png").write_bytes(b"\x89PNG fake")
    return m


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    _manifest(r)
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "first")
    return r


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def _package(repo: Path, out: Path, *extra: str) -> subprocess.CompletedProcess:
    return _run("package", "--manifest", str(repo / "Workload" / "Manifest"), "--name", "Org.Contoso",
                "--frontend-app-id", APP, "--frontend-url", "https://app.example.com", "--out", str(out),
                "--summary-json", str(out / "summary.json"), *extra)


def test_first_package_builds_checks_and_lays_out_like_the_toolkit(repo, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    r = _package(repo, out, "--min-version", "1.0.8")
    assert r.returncode == 0, r.stdout + r.stderr
    pkg = out / "Org.Contoso.1.0.8.nupkg"
    with zipfile.ZipFile(pkg) as z:
        names = set(z.namelist())
        workload = z.read("BE/WorkloadManifest.xml").decode()
        spec = z.read("Org.Contoso.nuspec").decode()
    assert {"BE/WorkloadManifest.xml", "BE/HelloItem.xml", "FE/HelloItem.json", "FE/Product.json",
            "FE/assets/images/icon.png", "_rels/.rels", "[Content_Types].xml", "Org.Contoso.nuspec"} <= names
    assert f"<AppId>{APP}</AppId>" in workload and "<Url>https://app.example.com</Url>" in workload
    assert "<version>1.0.8</version>" in spec and "{{" not in spec
    summary = json.loads((out / "summary.json").read_text())
    assert summary["version"] == "1.0.8" and summary["changed"] is True
    assert "Nothing was uploaded" in r.stdout
    # the same inputs give the same bytes
    first = pkg.read_bytes()
    pkg.unlink()
    assert _package(repo, out, "--min-version", "1.0.8").returncode == 0
    assert pkg.read_bytes() == first


def test_versions_grow_from_the_last_tag_and_the_diff_names_the_change(repo, tmp_path):
    _git(repo, "tag", "workload-pkg/1.0.4")
    _manifest(repo, display="Contoso Sample 2")
    _git(repo, "commit", "-qam", "second")
    out = tmp_path / "out"
    out.mkdir()
    r = _package(repo, out, "--previous-ref", "workload-pkg/1.0.4", "--min-version", "1.0.2")
    assert r.returncode == 0, r.stdout + r.stderr
    summary = json.loads((out / "summary.json").read_text())
    assert summary["version"] == "1.0.5"
    assert any('displayName: "Contoso Sample" -> "Contoso Sample 2"' in ln for ln in summary["diff"])
    assert summary["changed"] is True and summary["identity"] is False
    # a version at or below the last tag is refused
    r = _package(repo, out, "--version", "1.0.4")
    assert r.returncode == 1 and "versions must keep growing" in r.stdout


def test_unchanged_manifest_offers_nothing(repo, tmp_path):
    _git(repo, "tag", "workload-pkg/1.0.4")
    out = tmp_path / "out"
    out.mkdir()
    assert _package(repo, out, "--previous-ref", "workload-pkg/1.0.4").returncode == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["changed"] is False
    assert _run("outputs", "--summary", str(out / "summary.json")).stdout.splitlines()[-1] == "changed=false"


# TPLARCH1 (26 December 2026): --previous-ref archives the manifest folder's own tree, not the commit with a path.

VALS = {"WORKLOAD_NAME": "Org.Contoso", "WORKLOAD_VERSION": "1.0.0", "FRONTEND_APPID": APP,
        "FRONTEND_URL": "https://app.example.com"}


def _tar_members(data: bytes) -> dict[str, tuple]:
    """{path: (type, mode, bytes)} of every file and link in a tar; folders are left out (extraction makes them)."""
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        return {m.name: (m.type, m.mode, m.linkname, t.extractfile(m).read() if m.isfile() else b"")
                for m in t.getmembers() if not m.isdir() and m.type != tarfile.XGLTYPE}


def test_previous_ref_archive_holds_the_same_files_modes_and_contents_as_before(repo, monkeypatch):
    m = repo / "Workload" / "Manifest"
    (m / "assets" / "run.sh").write_text("#!/bin/sh\n")
    (m / "assets" / "run.sh").chmod(0o755)
    (m / "assets" / "link.png").symlink_to("images/icon.png")
    (repo / "README.md").write_text("outside the manifest folder")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "second")
    _manifest(repo, display="Contoso Sample 3")
    (m / "assets" / "images" / "icon.png").unlink()
    (m / "assets" / "link.png").unlink()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "third")
    seen = []
    real = subprocess.run

    def run(cmd, **kw):
        seen.append(list(cmd))
        return real(cmd, **kw)
    for ref in ("HEAD~2", "HEAD~1", "HEAD"):
        before = real(["git", "archive", ref, "Workload/Manifest"], cwd=repo, capture_output=True, check=True).stdout
        monkeypatch.setattr(fwci.subprocess, "run", run)
        files = fwci.files_at_ref(ref, m, VALS, repo)
        monkeypatch.undo()
        cmd = seen.pop()
        assert cmd == ["git", "archive", "--prefix=Workload/Manifest/", f"{ref}:Workload/Manifest"] and not seen
        now = real(cmd, cwd=repo, capture_output=True, check=True).stdout
        members = _tar_members(now)
        assert members == _tar_members(before) and "Workload/Manifest/WorkloadManifest.xml" in members, ref
        assert all(name.startswith("Workload/Manifest/") for name in members)
        _git(repo, "checkout", "-q", "--detach", ref)
        assert files == fwci.staged_files(VALS, m), ref                 # what the files on disk at that commit give
        _git(repo, "checkout", "-q", "-")
    assert _tar_members(real(["git", "archive", "HEAD~1", "Workload/Manifest"], cwd=repo, capture_output=True,
                             check=True).stdout)["Workload/Manifest/assets/run.sh"][1] & 0o111      # the test has a mode


def test_previous_ref_reads_only_the_manifest_folder_in_a_partial_clone(tmp_path):
    """In a clone without some files (--filter=blob:none with a sparse checkout), --previous-ref downloads none of them."""
    def git(cwd, *args):
        return _git(cwd, "-c", "protocol.file.allow=always", *args)
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    origin.mkdir()
    _manifest(origin)
    (origin / "media").mkdir()
    (origin / "media" / "film.mp4").write_text("a large file outside the manifest folder")
    git(origin, "init", "-q", ".")
    git(origin, "config", "uploadpack.allowFilter", "true")
    git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    git(origin, "add", ".")
    git(origin, "commit", "-q", "-m", "one")
    film = git(origin, "rev-parse", "HEAD:media/film.mp4").strip()
    git(tmp_path, "clone", "-q", "--filter=blob:none", "--no-checkout", "--depth=1", origin.as_uri(), "clone")
    git(clone, "sparse-checkout", "set", "--no-cone", "/*", "!/media/**/*.mp4")
    git(clone, "checkout", "-q")

    def missing():
        return git(clone, "rev-list", "--objects", "--missing=print", "HEAD").split()
    assert f"?{film}" in missing() and not (clone / "media" / "film.mp4").exists()

    files = fwci.files_at_ref("HEAD", clone / "Workload" / "Manifest", VALS, clone)
    assert files == fwci.staged_files(VALS, origin / "Workload" / "Manifest") and "FE/assets/images/icon.png" in files
    assert f"?{film}" in missing()                              # the file outside the folder was not downloaded
    # the whole command, as the workflow calls it
    out = tmp_path / "out"
    r = _package(clone, out, "--previous-ref", "HEAD")
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((out / "summary.json").read_text())["changed"] is False
    assert f"?{film}" in missing()
    with pytest.raises(fwci.StopError, match="git could not read Workload/Manifest there"):
        fwci.files_at_ref("no-such-ref", clone / "Workload" / "Manifest", VALS, clone)


def test_previous_ref_when_the_manifest_folder_is_the_repository(tmp_path):
    r = tmp_path / "flat"
    r.mkdir()
    for p in sorted(_manifest(tmp_path / "src").rglob("*")):
        if p.is_file():
            target = r / p.relative_to(tmp_path / "src" / "Workload" / "Manifest")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(p.read_bytes())
    _git(r, "init", "-q")
    _git(r, "add", "-A")
    _git(r, "commit", "-qm", "first")
    assert fwci.files_at_ref("HEAD", r, VALS, r) == fwci.staged_files(VALS, r)


def test_previous_ref_and_export_attributes(repo, tmp_path):
    """README, "Git attributes": export-ignore applies from a .gitattributes inside the manifest folder, not outside it."""
    m = repo / "Workload" / "Manifest"
    (m / "assets" / "notes.txt").write_text("kept out of archives")
    (m / "assets" / "draft.txt").write_text("in the repository")
    (m / ".gitattributes").write_text("assets/notes.txt export-ignore\n")
    (repo / ".gitattributes").write_text("Workload/Manifest/assets/draft.txt export-ignore\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "attributes")
    files = fwci.files_at_ref("HEAD", m, VALS, repo)
    assert "FE/assets/notes.txt" not in files and "FE/assets/draft.txt" in files
    assert "FE/assets/images/icon.png" in files


def test_the_checks_stop_on_a_bad_manifest(repo, tmp_path):
    m = repo / "Workload" / "Manifest"
    item = m / "items" / "HelloItem" / "HelloItem.xml"
    item.write_text(item.read_text().replace("{{WORKLOAD_NAME}}.Hello", "Other.Hello"))
    (m / "Product.json").write_text('{"url": "http://localhost:3000"}')
    out = tmp_path / "out"
    r = _package(repo, out)
    assert r.returncode == 1
    assert "does not start with Org.Contoso." in r.stdout and "localhost" in r.stdout
    assert not list(out.glob("*.nupkg")) if out.exists() else True
    # an unknown placeholder names the --set to add
    item.write_text(item.read_text().replace("Other.Hello", "{{WORKLOAD_NAME}}.Hello{{ITEM_SUFFIX}}"))
    (m / "Product.json").write_text("{}")
    r = _package(repo, out)
    assert r.returncode == 1 and "--set ITEM_SUFFIX=" in r.stdout
    assert _package(repo, out, "--set", "ITEM_SUFFIX=X").returncode == 0


@pytest.mark.parametrize("args, message", [
    (["--name", "nodot"], "--name must look like"),
    (["--frontend-app-id", "00000000-0000-0000-0000-000000000000"], "Application (client) ID"),
    (["--frontend-url", "http://app.example.com"], "--frontend-url must be"),
])
def test_bad_values_stop(repo, tmp_path, args, message):
    base = {"--name": "Org.Contoso", "--frontend-app-id": APP, "--frontend-url": "https://app.example.com"}
    base.update(dict(zip(args[::2], args[1::2])))
    flat = [x for kv in base.items() for x in kv]
    r = _run("package", "--manifest", str(repo / "Workload" / "Manifest"), *flat, "--out", str(tmp_path / "o"))
    assert r.returncode == 1 and message in r.stdout


def test_version_rules():
    assert fwci.next_version([], None) == "1.0.0"
    assert fwci.next_version([], "1.0.8") == "1.0.8"
    assert fwci.next_version([("1.0.4", "workload-pkg/1.0.4")], "1.0.2") == "1.0.5"
    assert fwci.next_version([("1.0.4", "workload-pkg/1.0.4")], "1.0.9") == "1.0.9"
    assert fwci.next_version([("1.0.4", "workload-pkg/1.0.4")], None, "minor") == "1.1.0"
    with pytest.raises(fwci.StopError):
        fwci.next_version([("1.0.4", "workload-pkg/1.0.4")], None, explicit="1.0.4")


# ------------------------------------------------------------------ the issue

def _issue(number, body, *, ticked=False, login="github-actions"):
    text = body + ("\n- [x] uploaded\n" if ticked else "\n- [ ] uploaded\n")
    return {"number": number, "title": "New workload package ready: Org.Contoso 1.0.5", "body": text,
            "author": {"login": login}}


def test_baseline_rules():
    tags = [("1.0.4", "workload-pkg/1.0.4")]
    assert fwci.baseline([], [], "")["previous_ref"] == ""
    assert fwci.baseline([], [], "abc1234")["previous_ref"] == "abc1234"
    assert fwci.baseline([], tags)["previous_ref"] == "workload-pkg/1.0.4"
    body = f"{fwci.MARKER}\n<!-- fabric-workload-package baseline: workload-pkg/1.0.3 -->\n**Compared with:** the old one"
    open_one = fwci.baseline([_issue(7, body)], tags)
    assert open_one == {"previous_ref": "workload-pkg/1.0.3", "baseline_note": "the old one", "issue": "7",
                        "close_issue": ""}
    done = fwci.baseline([_issue(7, body, ticked=True)], tags)
    assert done["close_issue"] == "7" and done["issue"] == "" and done["previous_ref"] == "workload-pkg/1.0.4"
    # someone else's copy of the text is not ours
    assert fwci.baseline([_issue(7, body, login="someone")], tags)["issue"] == ""
    # a ref read back from an issue must look like a commit or a tag
    evil = body.replace("workload-pkg/1.0.3", "$(rm)")
    assert fwci.baseline([_issue(7, evil)], tags)["previous_ref"] == "workload-pkg/1.0.4"


def test_issue_title_and_body(repo, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    assert _package(repo, out).returncode == 0
    s = str(out / "summary.json")
    assert _run("title", "--summary", s).stdout.strip() == "New workload package ready: Org.Contoso 1.0.0"
    body = _run("body", "--summary", s, "--artifact-url", "https://example.com/a", "--run-url", "https://example.com/r",
                "--previous-ref", "", "--baseline-note", "nothing").stdout
    assert body.startswith(fwci.MARKER)
    for words in ("Nothing was uploaded", "OneLake catalog > Govern > Configurations > Workloads", "Upload workload",
                  "Org.Contoso.1.0.0.nupkg", "- [ ] uploaded", "https://example.com/a", "documents no API"):
        assert words in body, words


# ------------------------------------------------------------------ the same layout as our own build

def test_our_manifest_lays_out_the_same_as_build_package(tmp_path):
    bp = _load("wlt_build_package", ROOT / "workload" / "scripts" / "build_package.py")
    ours = bp.staged_files(bp.values("853a0cf0-7d35-42b7-b384-26178755a72a", "1.0.7", bp.FRONTEND_URL, bp.DEV_NAME))
    vals = fwci.placeholder_values(bp.DEV_NAME, "1.0.7", "853a0cf0-7d35-42b7-b384-26178755a72a", bp.FRONTEND_URL,
                                   {"ATTESTATION_URL": bp.ATTESTATION_URL, "ITEM_NAMES": ",".join(bp.ITEM_NAMES)})
    theirs = fwci.staged_files(vals, bp.MANIFEST)
    assert theirs == ours
    fwci.check(theirs, vals)
