#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Part of the Fabric workload CI template. You may copy, change and redistribute this file under the MIT License;
# keep this header and the LICENSE file that comes with the template (templates/fabric-workload-ci/LICENSE).
# Derived from tools/workload_package.py, tools/workload_package_ci.py and workload/scripts/build_package.py in the
# MIT-licensed repository https://github.com/Krusmaster/fabric-backend, with every product-specific value removed.
"""Build, check and compare a Microsoft Fabric workload package (.nupkg), and write the GitHub issue that asks a
Fabric administrator to upload it. It never uploads anything and never calls Fabric, Entra or Azure.

Why no upload: Microsoft documents no API, CLI or PowerShell command that uploads or activates a workload package.
The Fabric REST API's Admin > Workloads group has only Create, Delete and List Workload Assignments and List
Workloads (https://learn.microsoft.com/en-us/rest/api/fabric/admin/workloads, updated 2026-04-13), and the upload is
described only as a portal step: "Go to OneLake catalog > Govern > Configurations > Workloads. Select Upload
workload." (https://learn.microsoft.com/en-us/fabric/extensibility-toolkit/tutorial-publish-workload, updated
2026-09-29). Both pages were read on 4 December 2026.

Subcommands (Python 3.10+, standard library only):

  package   --manifest DIR --name NAME --frontend-app-id GUID --frontend-url URL --out DIR
            [--version X.Y.Z | --bump patch|minor|major] [--min-version X.Y.Z] [--tag-prefix workload-pkg/]
            [--previous-ref REF] [--set KEY=VALUE ...] [--authors TEXT] [--summary-json FILE]
      builds <NAME>.<version>.nupkg from the manifest folder the way the Fabric Extensibility Toolkit's
      BuildManifestPackage.ps1 lays it out (*.xml -> BE/, *.json -> FE/, assets/** -> FE/assets/, items/<X>/ files
      moved to the root, {{PLACEHOLDERS}} filled), runs the manifest checks, picks a version that only grows, and prints
      what changes for Fabric against the manifest at --previous-ref.
  baseline  --issues FILE [--initial-ref REF]
      reads `gh issue list --json number,title,body,author` and prints, for $GITHUB_OUTPUT, what to compare with and
      which issue to update or close.
  title     --summary FILE
  outputs   --summary FILE
  body      --summary FILE --artifact-url URL --run-url URL --previous-ref REF --baseline-note TEXT
      the issue's title, the workflow outputs (name, version, file, changed) and the issue's Markdown body.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape as xml_escape

VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*\.[A-Za-z][A-Za-z0-9]*$")       # <Publisher>.<Workload> or Org.<Workload>
PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
FIXED_TIME = (2026, 1, 1, 0, 0, 0)       # every zip entry gets this time, so the same inputs give the same bytes
MAX_PACKAGE_BYTES = 20 * 1024 * 1024
MAX_PRODUCT_JSON_BYTES = 50 * 1024
DEFAULT_TAG_PREFIX = "workload-pkg/"
PORTAL_PATH = "OneLake catalog > Govern > Configurations > Workloads"
LEARN_PUBLISH = "https://learn.microsoft.com/en-us/fabric/extensibility-toolkit/tutorial-publish-workload"

TITLE_PREFIX = "New workload package ready:"
MARKER = "<!-- fabric-workload-package-issue -->"
BASELINE_MARKER = re.compile(r"<!-- fabric-workload-package baseline: ([^ ]+) -->")
UPLOADED_DONE = re.compile(r"^\s*-\s*\[[xX]\]\s*uploaded\b", re.M)
BOT_LOGINS = ("app/github-actions", "github-actions", "github-actions[bot]")


class StopError(RuntimeError):
    """A step that must not go on; the message says what to do."""


# ------------------------------------------------------------------ versions ------------------------------------------

def parse_version(v: str) -> tuple[int, int, int]:
    m = VERSION_RE.match(v or "")
    if not m:
        raise StopError(f"{v!r} is not a version like 1.0.12")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def bump(v: str, part: str = "patch") -> str:
    major, minor, patch = parse_version(v)
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    if part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise StopError(f"--bump must be patch, minor or major, not {part!r}")


def tag_versions(prefix: str = DEFAULT_TAG_PREFIX, run: Callable[[list[str]], str] | None = None,
                 cwd: Path | None = None) -> list[tuple[str, str]]:
    """(version, tag) for every <prefix><X.Y.Z> tag in the clone, lowest first; [] without git or tags."""
    run = run or (lambda cmd: subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout)
    try:
        out = run(["git", "tag", "--list", f"{prefix}*"])
    except (OSError, subprocess.CalledProcessError):
        return []
    found = [(t[len(prefix):], t) for t in (out or "").split() if t.startswith(prefix) and VERSION_RE.match(t[len(prefix):])]
    return sorted(found, key=lambda x: parse_version(x[0]))


def next_version(tags: list[tuple[str, str]], min_version: str | None, part: str = "patch",
                 explicit: str | None = None) -> str:
    """Versions only grow: one `part` above the highest tag, never below --min-version. An explicit --version must
    respect the same floor. Fabric refuses a version it already has ("This package has already been uploaded")."""
    floor_candidates = [min_version] if min_version else []
    if tags:
        floor_candidates.append(bump(tags[-1][0], "patch"))
    floor = max(floor_candidates, key=parse_version) if floor_candidates else None
    if explicit:
        parse_version(explicit)
        if floor and parse_version(explicit) < parse_version(floor):
            raise StopError(f"--version {explicit} is below {floor}, the lowest allowed (one above the last tag "
                            f"{tags[-1][1] if tags else '(none)'} and --min-version); versions must keep growing")
        return explicit
    candidates = [bump(tags[-1][0], part)] if tags else []
    if min_version:
        candidates.append(min_version)
    if not candidates:
        return "1.0.0"
    return max(candidates, key=parse_version)


# ------------------------------------------------------------------ building ------------------------------------------

def check_name(name: str) -> str:
    if not NAME_RE.match(name or ""):
        raise StopError(f"--name must look like Publisher.Workload or Org.Workload, not {name!r}")
    return name


def check_frontend_url(url: str) -> str:
    """https://<host>[/<one segment>] (Fabric's rule for a remote frontend: https, on the publisher's verified domain)."""
    url = (url or "").strip()
    if not re.fullmatch(r"https://[a-z0-9-]+(\.[a-z0-9-]+)+(/[A-Za-z0-9_-]+)?/?", url):
        raise StopError(f"--frontend-url must be https://<host>[/<one segment>], not {url!r}")
    if "localhost" in url:
        raise StopError("--frontend-url points at localhost; a package for upload needs the hosted frontend")
    return url.rstrip("/")


def placeholder_values(name: str, version: str, app_id: str, frontend_url: str, extra: dict[str, str]) -> dict[str, str]:
    check_name(name)
    if not GUID_RE.match(app_id or "") or app_id == "00000000-0000-0000-0000-000000000000":
        raise StopError("--frontend-app-id must be the workload's Microsoft Entra app's Application (client) ID, a GUID")
    parse_version(version)
    url = check_frontend_url(frontend_url)
    vals = {"WORKLOAD_NAME": name, "WORKLOAD_ID": name, "WORKLOAD_VERSION": version,
            "FRONTEND_APPID": app_id.lower(), "FRONTEND_URL": url, "FRONTEND_REDIRECT_URI": url + "/close",
            "WORKLOAD_HOSTING_TYPE": "FERemote", "ENVIRONMENT_DISPLAY_NAME_SUFFIX": ""}
    vals.update(extra)
    return vals


def fill(text: str, vals: dict[str, str], where: str) -> str:
    def sub(m):
        if m.group(1) not in vals:
            raise StopError(f"{where}: no value for {{{{{m.group(1)}}}}}; pass --set {m.group(1)}=<value>")
        return vals[m.group(1)]
    return PLACEHOLDER_RE.sub(sub, text)


def item_folders(manifest: Path) -> list[Path]:
    items = manifest / "items"
    return sorted(p for p in items.iterdir() if p.is_dir()) if items.is_dir() else []


def staged_files(vals: dict[str, str], manifest: Path) -> dict[str, bytes]:
    """{path in the package: bytes}, after the toolkit's rules. The nuspec is not in the result."""
    if not (manifest / "WorkloadManifest.xml").is_file():
        raise StopError(f"{manifest} has no WorkloadManifest.xml; pass the manifest folder with --manifest")
    vals = dict(vals)
    vals.setdefault("ITEM_NAMES", ",".join(re.sub(r"Item$", "", p.name) for p in item_folders(manifest)))
    root: dict[str, bytes] = {}
    for p in sorted(manifest.iterdir()):
        if p.is_file() and p.suffix in (".xml", ".json"):
            root[p.name] = p.read_bytes()
    for folder in item_folders(manifest):      # items/<X>Item/*.xml|json move to the root, as the toolkit's script does
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.suffix in (".xml", ".json"):
                if p.name in root:
                    raise StopError(f"Two manifest files named {p.name}")
                root[p.name] = p.read_bytes()
    out: dict[str, bytes] = {}
    for fname, data in root.items():
        target = ("BE/" if fname.endswith(".xml") else "FE/") + fname
        out[target] = fill(data.decode("utf-8-sig"), vals, fname).encode("utf-8")
    assets = manifest / "assets"
    if assets.is_dir():
        for p in sorted(assets.rglob("*")):
            if p.is_file():
                rel = "FE/assets/" + p.relative_to(assets).as_posix()
                data = p.read_bytes()
                if p.suffix == ".json":
                    data = fill(data.decode("utf-8-sig"), vals, rel).encode("utf-8")
                out[rel] = data
    return out


def nuspec(vals: dict[str, str], manifest: Path, authors: str) -> str:
    path = manifest / "ManifestPackage.nuspec"
    if path.is_file():
        text = path.read_text(encoding="utf-8-sig")
        text = re.sub(r"<files>.*?</files>", "", text, flags=re.S)       # this script places the files, not nuget
    else:
        text = ('<?xml version="1.0"?><package xmlns="http://schemas.microsoft.com/packaging/2010/07/nuspec.xsd">'
                "<metadata><id>{{WORKLOAD_NAME}}</id><version>{{WORKLOAD_VERSION}}</version><authors>author</authors>"
                "<owners>owner</owners><description>A NuGet package that holds the manifests for the {{WORKLOAD_NAME}} "
                "workload.</description><requireLicenseAcceptance>false</requireLicenseAcceptance></metadata></package>")
    who = xml_escape(authors)
    text = text.replace("<authors>author</authors>", f"<authors>{who}</authors>")
    text = text.replace("<owners>owner</owners>", f"<owners>{who}</owners>")
    return fill(text, vals, "ManifestPackage.nuspec")


def check(files: dict[str, bytes], vals: dict[str, str]) -> list[str]:
    """The manifest checks; raises StopError with every problem found. Returns what was checked, in words."""
    name = vals["WORKLOAD_NAME"]
    problems: list[str] = []
    try:
        wl = ET.fromstring(files["BE/WorkloadManifest.xml"])
    except (KeyError, ET.ParseError) as e:
        raise StopError(f"WorkloadManifest.xml is missing or not valid XML ({e})") from None
    workload = next((el for el in wl.iter() if el.tag.split("}")[-1] == "Workload" and el.get("WorkloadName")), None)
    if workload is None or workload.get("WorkloadName") != name:
        problems.append(f"WorkloadManifest.xml does not name the workload {name}")
    texts = {el.tag.split("}")[-1]: (el.text or "").strip() for el in wl.iter()}
    if texts.get("AppId") != vals["FRONTEND_APPID"]:
        problems.append("WorkloadManifest.xml does not carry the frontend app id")
    if texts.get("Version") not in (None, vals["WORKLOAD_VERSION"]):
        problems.append("WorkloadManifest.xml's <Version> is not the package version")
    types = []
    for path, data in sorted(files.items()):
        if path.startswith("BE/") and path != "BE/WorkloadManifest.xml" and path.endswith(".xml"):
            try:
                root = ET.fromstring(data)
            except ET.ParseError as e:
                problems.append(f"{path} is not valid XML ({e})")
                continue
            for el in root.iter():
                t = el.get("TypeName")
                if t:
                    types.append(t)
                    if not t.startswith(name + "."):
                        problems.append(f"{path}: item type {t} does not start with {name}.")
        if path.endswith(".json"):
            try:
                json.loads(data)
            except ValueError as e:
                problems.append(f"{path} is not valid JSON ({e})")
        if path.endswith((".xml", ".json")):
            if b"localhost" in data:
                problems.append(f"{path} still points at localhost")
            left = PLACEHOLDER_RE.search(data.decode("utf-8", "replace"))
            if left:
                problems.append(f"{path} still holds {left.group(0)}")
    if not types:
        problems.append("no item type found (an items/<X>Item/<X>Item.xml with TypeName=\"<name>.<Item>\")")
    if len(set(types)) != len(types):
        problems.append("an item type is registered twice")
    product = files.get("FE/Product.json")
    if product is None:
        problems.append("Product.json is missing")
    elif len(product) > MAX_PRODUCT_JSON_BYTES:
        problems.append("Product.json is over 50 KB")
    if problems:
        raise StopError("The manifest checks failed: " + "; ".join(problems))
    return [f"workload name {name}", f"item types {', '.join(sorted(types))}", "frontend app id and URL",
            "valid XML and JSON", "no localhost, no unfilled placeholder", "Product.json under 50 KB"]


def content_types(names) -> str:
    exts = sorted({n.rsplit(".", 1)[-1].lower() for n in names if "." in n.rsplit("/", 1)[-1]} | {"rels", "psmdcp"})
    kinds = {"rels": "application/vnd.openxmlformats-package.relationships+xml",
             "psmdcp": "application/vnd.openxmlformats-package.core-properties+xml"}
    defaults = "".join(f'<Default Extension="{e}" ContentType="{kinds.get(e, "application/octet")}" />' for e in exts)
    return ('<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            + defaults + "</Types>")


def write_package(files: dict[str, bytes], vals: dict[str, str], manifest: Path, out_dir: Path, authors: str) -> Path:
    """The .nupkg, laid out the way `nuget pack` lays it out; the same inputs give the same bytes."""
    wname, version = vals["WORKLOAD_NAME"], vals["WORKLOAD_VERSION"]
    spec_name = f"{wname}.nuspec"
    core_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{wname}/{version}").hex
    core_name = f"package/services/metadata/core-properties/{core_id}.psmdcp"
    rels = ('<?xml version="1.0" encoding="utf-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Type="http://schemas.microsoft.com/packaging/2010/07/manifest" Target="/{spec_name}" Id="R1" />'
            f'<Relationship Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
            f'Target="/{core_name}" Id="R2" /></Relationships>')
    core = ('<?xml version="1.0" encoding="utf-8"?><coreProperties xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">'
            f"<dc:creator>{xml_escape(authors)}</dc:creator><dc:description>A NuGet package that holds the manifests for the "
            f"{wname} workload.</dc:description><dc:identifier>{wname}</dc:identifier>"
            f"<version>{version}</version><keywords></keywords>"
            "<lastModifiedBy>fabric_workload_ci.py</lastModifiedBy></coreProperties>")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{wname}.{version}.nupkg"
    with tempfile.TemporaryDirectory() as tmp:
        partial = Path(tmp) / target.name
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as z:
            def put(n: str, data):
                info = zipfile.ZipInfo(n, FIXED_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
            put("_rels/.rels", rels)
            put(spec_name, nuspec(vals, manifest, authors))
            for n in sorted(files):
                put(n, files[n])
            put(core_name, core)
            put("[Content_Types].xml", content_types(list(files) + [spec_name]))
        if partial.stat().st_size > MAX_PACKAGE_BYTES:
            raise StopError("The package is over 20 MB")
        shutil.move(str(partial), target)
    return target


def files_at_ref(ref: str, manifest: Path, vals: dict[str, str], repo: Path) -> dict[str, bytes]:
    """The package's files as the manifest at a git ref builds them, with this build's values."""
    rel = manifest.resolve().relative_to(repo.resolve()).as_posix()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            # The folder's own tree (<ref>:<folder>), not the commit with a path. For a commit with a path, git archive
            # first reads every file of the commit into an index, and a partial clone (--filter=blob:none) then downloads
            # each file it lacks, however large. The tar holds the same files under the same paths. A manifest folder
            # that is the repository itself has no <ref>:<folder> form, and every file is read either way.
            cmd = ["git", "archive", ref, rel] if rel == "." else ["git", "archive", f"--prefix={rel}/", f"{ref}:{rel}"]
            archive = subprocess.run(cmd, cwd=repo, capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            raise StopError(f"--previous-ref {ref}: git could not read {rel} there ({e})") from None
        tar = Path(tmp) / "m.tar"
        tar.write_bytes(archive)
        with tarfile.open(tar) as t:
            try:
                t.extractall(tmp, filter="data")
            except TypeError:                                     # Python before 3.11.4: no extraction filters
                t.extractall(tmp)
        return staged_files(vals, Path(tmp) / rel)


# ------------------------------------------------------------------ the diff ------------------------------------------

def _xml_lines(data: bytes) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return {"(not valid XML)": hashlib.sha256(data).hexdigest()[:12]}

    def walk(el, path):
        here = f"{path}/{el.tag.split('}')[-1]}"
        for k, v in el.attrib.items():
            out[f"{here}@{k}"] = v
        text = (el.text or "").strip()
        if text and len(el) == 0:
            out[here] = text
        for child in el:
            walk(child, here)
    walk(root, "")
    return out


def _flat_json(value, path="") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(value, dict):
        for k, v in value.items():
            out.update(_flat_json(v, f"{path}.{k}" if path else k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(_flat_json(v, f"{path}[{i}]"))
    else:
        out[path] = json.dumps(value, ensure_ascii=False)
    return out


def _short(v: str | None, n: int = 70) -> str:
    if v is None:
        return "(none)"
    return v if len(v) <= n else v[: n - 1] + "…"


@dataclass
class Diff:
    lines: list[str] = field(default_factory=list)
    identity: bool = False         # the workload name or an item type changed

    @property
    def changed(self) -> bool:
        """False when an upload would only raise the version."""
        return any(not ln.startswith(("Version: ", "Nothing else changed")) for ln in self.lines)


LABELS = {"@WorkloadName": "Workload name", "@TypeName": "Item type", "/AppId": "Frontend Entra app",
          "/Url": "Frontend URL", "/Version": "Version (manifest)"}


def manifest_diff(old: dict[str, bytes] | None, new: dict[str, bytes]) -> Diff:
    """What changes for Fabric between two builds, in short lines a person reads before uploading."""
    d = Diff()
    if old is None:
        d.lines.append("No earlier package to compare with: everything is new.")
        return d
    for name in sorted(n for n in old.keys() | new.keys() if n.startswith("BE/") and n.endswith(".xml")):
        if name not in old:
            d.lines.append(f"{name}: new file")
        elif name not in new:
            d.lines.append(f"{name}: removed")
        a = _xml_lines(old[name]) if name in old else {}
        b = _xml_lines(new[name]) if name in new else {}
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) == b.get(key):
                continue
            what = next((v for k, v in LABELS.items() if key.endswith(k)), key)
            if what == "Version (manifest)":
                continue
            if what in ("Workload name", "Item type"):
                d.identity = True
            d.lines.append(f"{name.split('/')[-1]} {what}: {_short(a.get(key))} -> {_short(b.get(key))}")
    for name in sorted(n for n in old.keys() | new.keys() if n.endswith(".json")):
        try:
            a = _flat_json(json.loads(old.get(name, b"{}")))
            b = _flat_json(json.loads(new.get(name, b"{}")))
        except ValueError:
            d.lines.append(f"{name}: not valid JSON")
            continue
        changed = [k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k) and k != "version"]
        for k in changed[:12]:
            d.lines.append(f"{name.split('/')[-1]} {k}: {_short(a.get(k))} -> {_short(b.get(k))}")
        if len(changed) > 12:
            d.lines.append(f"{name.split('/')[-1]}: {len(changed) - 12} more changed fields")
    for n in sorted(n for n in old.keys() | new.keys() if n.startswith("FE/assets/") and not n.endswith(".json")):
        short = n[len("FE/assets/"):]
        if n not in old:
            d.lines.append(f"Asset added: {short}")
        elif n not in new:
            d.lines.append(f"Asset removed: {short}")
        elif hashlib.sha256(old[n]).digest() != hashlib.sha256(new[n]).digest():
            d.lines.append(f"Asset changed: {short}")
    if not d.lines:
        d.lines.append("Nothing else changed in the manifest: an upload would only raise the version.")
    return d


# ------------------------------------------------------------------ the issue -----------------------------------------

def _ours(issue: dict) -> bool:
    login = str((issue.get("author") or {}).get("login", ""))
    return (MARKER in (issue.get("body") or "") and str(issue.get("title", "")).startswith(TITLE_PREFIX)
            and login in BOT_LOGINS)


def baseline(issues: list[dict], tags: list[tuple[str, str]], initial_ref: str = "") -> dict[str, str]:
    """What the next package is compared with, and which issue to update or close.

    An open package issue whose box "uploaded" is not ticked: the new package replaces it there, compared with the same
    starting point. Ticked, or none: compare with the last tagged package (or --initial-ref before the first one)."""
    safe = re.compile(r"^(?:[0-9a-f]{7,40}|[A-Za-z0-9._/-]+/\d+\.\d+\.\d+)$")
    ours = sorted((i for i in issues if _ours(i)), key=lambda i: int(i["number"]))
    if tags:
        ref, note = tags[-1][1], f"{tags[-1][1]} (the last package this workflow offered)"
    elif initial_ref:
        ref, note = initial_ref, f"the manifest at {initial_ref} (FABRIC_WORKLOAD_BASELINE_REF)"
    else:
        ref, note = "", "nothing (the first package this workflow offers)"
    out = {"previous_ref": ref, "baseline_note": note, "issue": "", "close_issue": ""}
    if not ours:
        return out
    issue, body = ours[0], ours[0].get("body") or ""
    if UPLOADED_DONE.search(body):
        out["close_issue"] = str(issue["number"])
        return out
    m = BASELINE_MARKER.search(body)
    if m and safe.match(m.group(1)):
        kept = next((ln[len("**Compared with:**"):].strip() for ln in body.splitlines()
                     if ln.startswith("**Compared with:**")), m.group(1))
        out.update(previous_ref=m.group(1), baseline_note=kept)
    out["issue"] = str(issue["number"])
    return out


def title(summary: dict) -> str:
    return f"{TITLE_PREFIX} {summary['name']} {summary['version']}"


def body(summary: dict, *, artifact_url: str, run_url: str, previous_ref: str, baseline_note: str) -> str:
    name, version, file = summary["name"], summary["version"], summary["file"]
    diff = [ln.replace("```", "'''") for ln in summary.get("diff", [])]
    lines = [MARKER, f"<!-- fabric-workload-package baseline: {previous_ref or 'none'} -->",
             f"A new Fabric workload package was built: **{name} {version}** (`{file}`). Nothing was uploaded: "
             f"Microsoft documents no API for that, so it is a portal step ({LEARN_PUBLISH}).", "",
             f"**Compared with:** {baseline_note}", ""]
    if summary.get("identity"):
        lines += ["> [!WARNING]", "> **The workload name or an item type changes.** Fabric keeps a workload name once it "
                  "is uploaded. Upload only if that is intended.", ""]
    lines += ["### What changes for Fabric", "", "```text", *(diff or ["(no lines)"]), "```", "",
              "The manifest checks passed in the run: " + "; ".join(summary.get("checked", [])) + ".", "",
              "### Download", "",
              f"- The package and the diff: [the run's artifact]({artifact_url}) (a zip; unzip it to get `{file}`).",
              f"- The run: {run_url}", "",
              "### Upload it (as a Fabric administrator)", "",
              f"1. In Fabric, open **{PORTAL_PATH}**.",
              f"2. **Upload workload** > choose `{file}`. The dialog must name **{name}**; if it names anything else, cancel.",
              f"3. Select the workload > version **{version}** > **Add** (or **Edit** > version > **Add** for an update).",
              "4. Undo: activate the previous version again on the same page.", "",
              "When it is done, tick the box. The next package then starts a new issue and is compared with this one.", "",
              "- [ ] uploaded", "",
              "_Built by `.github/workflows/fabric-workload-package.yml`. A new package before the box is ticked "
              "replaces this one here, still compared with the same starting point._"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ the command ---------------------------------------

def package_files(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def cmd_package(a, out=print, tags=None) -> int:
    manifest = a.manifest.resolve()
    extra = {}
    for item in a.set or []:
        k, sep, v = item.partition("=")
        if not sep or not re.fullmatch(r"[A-Z0-9_]+", k):
            raise StopError(f"--set takes KEY=VALUE with an upper-case KEY, not {item!r}")
        extra[k] = v
    repo = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=manifest, capture_output=True, text=True)
                .stdout.strip() or manifest)
    tags = tag_versions(a.tag_prefix, cwd=repo) if tags is None else tags
    version = next_version(tags, a.min_version, a.bump, a.version)
    vals = placeholder_values(a.name, version, a.frontend_app_id, a.frontend_url, extra)
    files = staged_files(vals, manifest)
    checked = check(files, vals)
    path = write_package(files, vals, manifest, a.out, a.authors)
    out(f"Built {path} ({path.stat().st_size} bytes): {a.name} {version}.")
    out("Checked: " + "; ".join(checked) + ".")
    previous = files_at_ref(a.previous_ref, manifest, vals, repo) if a.previous_ref else None
    new = {k: v for k, v in package_files(path).items() if k.startswith(("BE/", "FE/"))}
    diff = manifest_diff(previous, new)
    if previous is not None:
        diff.lines.insert(0, f"Version: {a.previous_ref} -> {version}")
    out("")
    out(f"Changes against {('the manifest at ' + a.previous_ref) if a.previous_ref else 'nothing'}:")
    for line in diff.lines:
        out(f"  - {line}")
    if diff.identity:
        out("  ! The workload name or an item type changed; Fabric keeps a workload name once it is uploaded.")
    out("")
    out(f"Nothing was uploaded (no documented API). As a Fabric administrator: {PORTAL_PATH} > Upload workload > "
        f"{path.name}, then add version {version}.")
    if a.summary_json:
        a.summary_json.write_text(json.dumps({
            "name": a.name, "version": version, "file": path.name, "path": str(path), "diff": diff.lines,
            "identity": diff.identity, "changed": diff.changed, "checked": checked}, indent=2), encoding="utf-8")
    return 0


def main(argv=None, *, out=print, tags=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("package")
    p.add_argument("--manifest", type=Path, required=True, help="the manifest folder (WorkloadManifest.xml, items/, assets/)")
    p.add_argument("--name", required=True, help="the workload name, e.g. Org.MyWorkload or Publisher.Workload")
    p.add_argument("--frontend-app-id", required=True, help="the workload's Entra app, Application (client) ID")
    p.add_argument("--frontend-url", required=True, help="the hosted frontend, https://<host>[/<segment>]")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--version", help="this exact version (must be above the last tagged package)")
    p.add_argument("--bump", default="patch", choices=("patch", "minor", "major"))
    p.add_argument("--min-version", default=None, help="never build below this version (e.g. one above what Fabric has)")
    p.add_argument("--tag-prefix", default=DEFAULT_TAG_PREFIX)
    p.add_argument("--previous-ref", default="", help="git ref whose manifest the diff compares with")
    p.add_argument("--set", action="append", metavar="KEY=VALUE", help="a value for a {{KEY}} placeholder")
    p.add_argument("--authors", default="the workload publisher", help="the nuspec's authors and owners")
    p.add_argument("--summary-json", type=Path)
    b = sub.add_parser("baseline")
    b.add_argument("--issues", type=Path, required=True)
    b.add_argument("--initial-ref", default="")
    b.add_argument("--tag-prefix", default=DEFAULT_TAG_PREFIX)
    for c in ("title", "outputs"):
        sub.add_parser(c).add_argument("--summary", type=Path, required=True)
    bd = sub.add_parser("body")
    bd.add_argument("--summary", type=Path, required=True)
    for opt in ("--artifact-url", "--run-url", "--previous-ref", "--baseline-note"):
        bd.add_argument(opt, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "package":
            return cmd_package(a, out=out, tags=tags)
        if a.cmd == "baseline":
            found = tag_versions(a.tag_prefix) if tags is None else tags
            for k, v in baseline(json.loads(a.issues.read_text(encoding="utf-8") or "[]"), found, a.initial_ref).items():
                out(f"{k}={v.replace(chr(10), ' ')}")
            return 0
        summary = json.loads(a.summary.read_text(encoding="utf-8"))
        if not VERSION_RE.match(summary.get("version", "")) or not NAME_RE.match(summary.get("name", "")):
            raise StopError("the summary does not name a workload and a version")
        if a.cmd == "title":
            out(title(summary))
        elif a.cmd == "outputs":
            for k in ("name", "version", "file"):
                out(f"{k}={summary[k]}")
            out(f"changed={'true' if summary.get('changed') else 'false'}")
        else:
            out(body(summary, artifact_url=a.artifact_url, run_url=a.run_url, previous_ref=a.previous_ref,
                     baseline_note=a.baseline_note).rstrip("\n"))
        return 0
    except StopError as e:
        out(f"STOP: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
