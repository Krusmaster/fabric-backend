"""Round REL081 (28 December 2026): what a version tag needs is in place before the tag is made.

- the version is one number everywhere, the newest section of CHANGELOG.md included;
- the SBOM workflow's own tag step, taken from the workflow file, passes on the repository's files for that version,
  and still stops a tag with another number or without a section;
- a tag starts that workflow only, and none of its steps sends a package or an image anywhere;
- the newest section starts with a summary that a later `tools/changelog.py --build` leaves alone, and the checklist's
  command takes out that summary, short enough for a GitHub release;
- the pages about a release point to the checklist.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from changelog_text import changelog_file, changelog_text, tool

import fabric_backend

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
CHECKLIST = (ROOT / "docs" / "RELEASE-CHECKLIST.md").read_text(encoding="utf-8")
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
DETAILS = "**Every change, newest first.**"


def newest_section() -> str:
    return "## " + changelog_text().split("\n## ")[1]


def test_the_version_is_one_number_and_the_newest_changelog_section_is_about_it():
    assert json.loads((ROOT / "server.json").read_text(encoding="utf-8"))["version"] == VERSION == fabric_backend.__version__
    assert newest_section().split()[1] == VERSION


def tag_step(folder: Path, tag: str, changelog: str) -> subprocess.CompletedProcess:
    """The step of sbom.yml that a tag runs, in `folder`, as the runner would run it (bash -e)."""
    steps = yaml.safe_load((WORKFLOWS / "sbom.yml").read_text(encoding="utf-8"))["jobs"]["sbom"]["steps"]
    step = next(s for s in steps if str(s.get("name", "")).startswith("Tag matches pyproject.toml"))
    assert step["if"] == "github.ref_type == 'tag'"
    shutil.copy(ROOT / "pyproject.toml", folder)
    (folder / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    (folder / "bin").mkdir(exist_ok=True)
    if not (folder / "bin" / "python").exists():
        (folder / "bin" / "python").symlink_to(sys.executable)
    env = {**os.environ, "GITHUB_REF_NAME": tag, "GITHUB_STEP_SUMMARY": str(folder / "summary.md"),
           "PATH": f"{folder / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(["bash", "-e", "-o", "pipefail", "-c", step["run"]], cwd=folder, env=env, capture_output=True, text=True)


def test_the_workflows_tag_step_passes_for_this_version(tmp_path):
    ran = tag_step(tmp_path, f"v{VERSION}", changelog_file())   # as the tag has it, no fragments
    assert ran.returncode == 0, ran.stdout + ran.stderr
    notes = (tmp_path / "release-notes.md").read_text(encoding="utf-8")
    assert notes.startswith(f"## {VERSION} ") and notes.count("\n## ") == 0 and DETAILS in notes
    assert (tmp_path / "summary.md").read_text(encoding="utf-8").startswith(f"# Krusgraph v{VERSION}\n")


@pytest.mark.parametrize("tag, changelog, said", [
    ("v0.0.1", "## 0.0.1\n\n- x\n", "but pyproject.toml has"),
    (f"v{VERSION}", "# Changelog\n\n## 0.0.1\n\n- x\n", f"has no '## {VERSION}' section")])
def test_the_workflows_tag_step_stops_a_wrong_tag_and_a_missing_section(tmp_path, tag, changelog, said):
    ran = tag_step(tmp_path, tag, changelog)
    assert ran.returncode == 1 and said in ran.stdout


def test_a_tag_starts_the_sbom_workflow_only_and_it_sends_no_package_or_image():
    started = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        on = yaml.safe_load(path.read_text(encoding="utf-8"))[True]                 # YAML 1.1 reads the key `on` as true
        on = on if isinstance(on, dict) else dict.fromkeys([on] if isinstance(on, str) else on)
        push = on.get("push") or {}
        if ("push" in on and ("tags" in push or "branches" not in push)) or {"create", "release", "registry_package"} & set(on):
            started.append(path.name)
    assert started == ["sbom.yml"]
    text = (WORKFLOWS / "sbom.yml").read_text(encoding="utf-8")
    for word in ("docker push", "docker login", "twine", "pypi-publish", "mcp-publisher", "az acr", "npm publish"):
        assert word not in text.replace("as az acr build would", ""), word


def test_a_later_build_leaves_the_summary_of_the_newest_section_alone():
    """tools/changelog.py puts a new line above the section's first "- " line: the summary may not have one."""
    log = changelog_file()
    summary = newest_section().split(DETAILS)[0]
    assert DETAILS in newest_section() and not re.search(r"^- ", summary, re.M)
    line = "- Round LATER: a line that is not there yet."
    built = tool.assemble(log, [line])
    assert log.split(DETAILS)[0] == built.split(DETAILS)[0] and line in built.split(DETAILS)[1].split("\n## ")[0]


def test_the_checklists_command_takes_out_the_summary_for_the_github_release(tmp_path):
    command = next(b for b in re.findall(r"```bash\n(.*?)\n```", CHECKLIST, re.S) if "notes.md" in b)
    version = re.search(r"git show v([\d.]+):CHANGELOG\.md \|", command).group(1)
    command = command.replace(f"git show v{version}:CHANGELOG.md", "cat CHANGELOG.md")
    shutil.copy(ROOT / "CHANGELOG.md", tmp_path)
    subprocess.run(["bash", "-e", "-c", command], cwd=tmp_path, check=True)
    notes = (tmp_path / "notes.md").read_text(encoding="utf-8")
    section = changelog_file().split(f"\n## {version} ")[1].split("\n", 1)[1]
    assert notes.strip() == section.split(DETAILS)[0].strip()
    assert 1_000 < len(notes) < 125_000                                              # GitHub's limit for a release's text


@pytest.mark.parametrize("page", ["OPERATIONS.md", "INDEXING.md", "MCP-REGISTRY.md", "PUBLISHING.md",
                                  "DIRECTORY-SUBMISSION.md", "FOUNDER-TODO.md", "NOTEBOOKS.md"])
def test_the_pages_about_a_release_point_to_the_one_checklist(page):
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    assert "(RELEASE-CHECKLIST.md)" in text
    assert not re.search(r"^\s*git (tag -a|tag v|push origin v)", text, re.M), "the tag's commands are in the checklist only"
