"""HEALTH1: /healthz shows the git commit next to the build id when the image carries KRUSGRAPH_COMMIT
(fabric_backend/build_commit.py), and is byte for byte as before without it. The deploy script passes the checkout's
HEAD to `az acr build` as a build argument; nothing here calls Azure or git on a network."""
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import build_commit, server  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHA = "0123456789abcdef0123456789abcdef01234567"


def healthz(monkeypatch, **env):
    for name in ("KRUSGRAPH_BUILD", "KRUSGRAPH_COMMIT"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with TestClient(server.build_app()) as client:
        return client.get("/healthz")


def test_without_the_variable_healthz_is_byte_for_byte_as_before(monkeypatch):
    plain = healthz(monkeypatch)
    assert plain.status_code == 200 and "commit" not in plain.json() and "build" not in plain.json()
    built = healthz(monkeypatch, KRUSGRAPH_BUILD="src-abcdef0123456789")
    assert list(built.json()) == ["ok", "auth", "mode", "build"] and built.json()["build"] == "src-abcdef0123456789"
    for junk in ("", "   ", "main", SHA[:39], SHA + "0", "g" * 40, "src-abcdef0123456789", SHA[:20] + " " + SHA[20:39]):
        assert healthz(monkeypatch, KRUSGRAPH_COMMIT=junk).content == plain.content, junk
        assert healthz(monkeypatch, KRUSGRAPH_BUILD="src-abcdef0123456789", KRUSGRAPH_COMMIT=junk).content == built.content, junk


def test_with_a_commit_healthz_adds_it_and_keeps_build(monkeypatch):
    built = healthz(monkeypatch, KRUSGRAPH_BUILD="src-abcdef0123456789")
    both = healthz(monkeypatch, KRUSGRAPH_BUILD="src-abcdef0123456789", KRUSGRAPH_COMMIT=SHA)
    assert list(both.json()) == ["ok", "auth", "mode", "build", "commit"]
    assert both.json()["commit"] == SHA and {k: v for k, v in both.json().items() if k != "commit"} == built.json()
    assert healthz(monkeypatch, KRUSGRAPH_COMMIT=SHA).json()["commit"] == SHA           # also without a build id
    assert healthz(monkeypatch, KRUSGRAPH_COMMIT=f" {SHA.upper()}\n").json()["commit"] == SHA     # trimmed, lower case


def test_health_stays_silent_about_the_commit(monkeypatch):
    for name, value in (("KRUSGRAPH_BUILD", "src-abcdef0123456789"), ("KRUSGRAPH_COMMIT", SHA)):
        monkeypatch.setenv(name, value)
    with TestClient(server.build_app()) as client:
        assert client.get("/health").json() == {"status": "ok"}


def test_commit_is_forty_hex_characters_or_nothing():
    assert build_commit.commit({}) == "" and build_commit.commit({"KRUSGRAPH_COMMIT": None}) == ""
    assert build_commit.commit({"KRUSGRAPH_COMMIT": SHA}) == SHA
    assert build_commit.commit({"KRUSGRAPH_COMMIT": "A" * 40}) == "a" * 40
    for junk in ("a" * 39, "a" * 41, "a" * 64, "z" * 40, "<script>" + "a" * 32, "a" * 20 + "\n" + "a" * 20):
        assert build_commit.commit({"KRUSGRAPH_COMMIT": junk}) == "", junk
    assert build_commit.add_to({"ok": True}, {}) == {"ok": True}
    assert build_commit.add_to({"ok": True}, {"KRUSGRAPH_COMMIT": SHA}) == {"ok": True, "commit": SHA}


def test_the_image_takes_the_commit_as_a_build_argument_after_every_other_layer():
    lines = (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
    arg, env = lines.index("ARG KRUSGRAPH_COMMIT="), lines.index("ENV KRUSGRAPH_COMMIT=$KRUSGRAPH_COMMIT")
    assert arg < env and not any(re.match(r"(RUN|COPY|FROM) ", line) for line in lines[arg:])
    assert lines[-1] == 'CMD ["fabric-backend-server"]'


def deploy_module():
    spec = importlib.util.spec_from_file_location("azure_containerapp_health1", ROOT / "deploy" / "azure_containerapp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeAz:
    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append(args)
        return {"digest": "sha256:new"} if args[:3] == ("acr", "repository", "show") else None


def acr_build(d, monkeypatch, commit):
    monkeypatch.setattr(d, "source_commit", lambda *a: commit)
    az = FakeAz()
    image = d.build_image(az, {"registry": "reg"}, {"loginServer": "reg.azurecr.io"}, "src-new")
    assert image == "reg.azurecr.io/krusgraph@sha256:new"
    return next(c for c in az.calls if c[:2] == ("acr", "build"))


def test_the_deploy_script_passes_head_to_the_image_build_and_nothing_when_it_has_none(monkeypatch, capsys):
    d = deploy_module()
    call = acr_build(d, monkeypatch, SHA)
    assert call[call.index("--build-arg") + 1] == f"KRUSGRAPH_COMMIT={SHA}" and call[-1] == str(d.ROOT)
    assert "krusgraph:src-new" in call                                   # the tag, and so /healthz's "build", is as before
    without = acr_build(d, monkeypatch, "")
    assert "--build-arg" not in without and without == tuple(x for x in call if x not in ("--build-arg", f"KRUSGRAPH_COMMIT={SHA}"))


def test_source_commit_reads_head_without_a_git_command_and_is_empty_outside_a_repository(tmp_path, monkeypatch):
    d = deploy_module()
    assert d.source_commit(tmp_path) == ""                                # not a repository
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    run = subprocess.run

    def head():
        return run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    run([*git, "init", "-q", "-b", "main"], check=True)
    assert d.source_commit(tmp_path) == ""                                # a repository without a commit
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
        run([*git, "add", name], check=True)
        run([*git, "commit", "-q", "-m", name], check=True)
    first = run([*git, "rev-parse", "HEAD~1"], capture_output=True, text=True, check=True).stdout.strip()
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **k: pytest.fail("source_commit must not start a process"))
    assert re.fullmatch(r"[0-9a-f]{40}", head()) and d.source_commit(tmp_path) == head()          # a branch's ref file
    run([*git, "pack-refs", "--all"], check=True)
    assert not (tmp_path / ".git" / "refs" / "heads" / "main").exists() and d.source_commit(tmp_path) == head()   # packed-refs
    run([*git, "checkout", "-q", "--detach", first], check=True)
    assert d.source_commit(tmp_path) == first == head()                   # detached, as the deploy workflow checks out
    run([*git, "checkout", "-q", "main"], check=True)
    linked = tmp_path.parent / (tmp_path.name + "-linked")
    run([*git, "worktree", "add", "-q", "-b", "side", str(linked), first], check=True)
    assert (linked / ".git").is_file() and d.source_commit(linked) == first                        # a linked worktree
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/nowhere\n", encoding="utf-8")
    assert d.source_commit(tmp_path) == ""                                # a branch that does not exist
    (tmp_path / ".git" / "HEAD").write_text("not a commit\n", encoding="utf-8")
    assert d.source_commit(tmp_path) == ""
    assert d.source_commit() == run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
