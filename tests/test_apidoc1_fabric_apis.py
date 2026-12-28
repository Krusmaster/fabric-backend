"""APIDOC1 (28 December 2026): docs/ARCHITECTURE.md, "The APIs Krusgraph calls in Fabric", names only what the code has.

Every host, every `METHOD /route` and every switch named there (and in the matching section of docs/SCOPES.md) is looked
up in fabric_backend/*.py. Comments and docstrings do not count: a route is found in the string constants of the code,
with each `{...}` part read as one unknown segment. A route the code puts together from parts is in BUILT, with the
file and the pieces that make it.
"""
import ast
import re
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CODE = ROOT / "fabric_backend"
HEAD = "## The APIs Krusgraph calls in Fabric"
SCOPES_HEAD = "## Calls that no MCP tool makes"

W = "/v1/workspaces/{}"
# route -> (file, the pieces of code that build it)
BUILT = {
    f"{W}/lakehouses/{{}}": ("server.py", ("ENDPOINT_ITEM_ROUTES", '"lakehouses"')),
    f"{W}/dataAgents/{{}}/staging/publish": ("data_agent.py", ("/dataAgents", "{base}/{agent_id}/staging", "{stage}/publish")),
    f"{W}/dataPipelines/{{}}/jobs/execute/instances": ("pipeline_jobs.py", ('JOB_TYPE = "execute"', "/jobs/{JOB_TYPE}", "/instances")),
    f"{W}/dataPipelines/{{}}/jobs/execute/schedules/{{}}": ("keep_fresh.py", ('fabric("delete", f"{J.base(workspace, pipeline_id)}/schedules/',)),
    f"{W}/items/{{}}/applyTags": ("catalog_publish/writes.py", ("/v1/workspaces/", 'url + "/applyTags"')),
    f"{W}/items/{{}}/shortcuts": ("shortcut_plan.py", ("/items/{item_id}/shortcuts",)),
    f"{W}/items/{{}}/jobs/{{}}/schedules": ("server.py", ("/items/{item['id']}/jobs/", "/schedules")),
    f"{W}/items/{{}}/jobs/{{}}/schedules/{{}}": ("sweep_apply.py", ("/jobs/", "/schedules/")),
}


def _section(name: str, head: str) -> str:
    text = (ROOT / "docs" / name).read_text(encoding="utf-8")
    assert text.count("\n" + head) == 1, f"docs/{name}: {head}"
    return text.split("\n" + head, 1)[1].split("\n## ", 1)[0]


ARCH, SCOPES = _section("ARCHITECTURE.md", HEAD), _section("SCOPES.md", SCOPES_HEAD)


def _norm(route: str) -> str:
    return re.sub(r"\{[^{}]*\}", "{}", route.split("?", 1)[0]).rstrip("/")


@lru_cache(maxsize=None)
def _strings() -> tuple:
    """Every string constant and f-string of the code, docstrings left out, each `{...}` as `{}`."""
    out = set()
    for path in CODE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.JoinedStr):
                out.add("".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values))
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                out.add(n.value)
    return tuple(out)


@lru_cache(maxsize=None)
def _urls() -> frozenset:
    """The strings that are an address, without what stands before /v1 or /groups."""
    out = set()
    for s in _strings():
        m = re.fullmatch(r"(?:\{\}|https://[\w.]+(?:/v1\.0/myorg)?)?((?:/v1/|/groups/)\S+)", s)
        if m:
            out.add(_norm(m.group(1)))
    return frozenset(out)


CALL = re.compile(r"`(?:GET|POST|PATCH|PUT|DELETE) (/[^`\s]+)`")
ROUTES = sorted({_norm(r) for text in (ARCH, SCOPES) for r in CALL.findall(text)})


def test_the_section_names_calls():
    assert len(CALL.findall(ARCH)) > 30 and len(CALL.findall(SCOPES)) > 8


@pytest.mark.parametrize("route", ROUTES)
def test_every_route_is_in_the_code(route):
    if route in BUILT:
        name, pieces = BUILT[route]
        code = (CODE / name).read_text(encoding="utf-8")
        assert [p for p in pieces if p not in code] == [], f"{route}: fabric_backend/{name} no longer builds it this way"
    else:
        generic = {re.sub(r"^(/v1/workspaces/\{\}/)[^/]+$", r"\1{}", route)} if route.count("/") == 4 else set()
        found = route in _urls() or (generic & _urls() and f"{route.rsplit('/', 1)[1]}" in _strings())
        assert found, f"{route} is in the docs, not in fabric_backend"


def test_a_built_route_is_still_named():
    assert sorted(set(BUILT) - set(ROUTES)) == []


def test_every_address_is_in_the_code():
    hosts = {h.rstrip("/") for h in re.findall(r"`(https://[^`\s]+)`", ARCH + SCOPES)}
    assert {"https://api.fabric.microsoft.com", "https://api.powerbi.com/v1.0/myorg", "https://onelake.dfs.fabric.microsoft.com",
            "https://login.microsoftonline.com"} <= hosts
    code = "\n".join(_strings())
    assert [h for h in sorted(hosts) if h not in code] == []


def test_every_switch_is_in_the_code():
    named = set(re.findall(r"KRUSGRAPH_[A-Z_]+", ARCH + SCOPES))
    assert len(named) >= 9
    assert sorted(named - set(_strings())) == []


def test_every_file_named_is_there():
    named = set(re.findall(r"`(?:fabric_backend/)?([a-z_]+\.py)`", ARCH + SCOPES))
    assert named and [n for n in sorted(named) if not (CODE / n).is_file()] == []


def test_what_the_sections_say_about_sending_again_and_deleting():
    import importlib
    from fabric_backend import product_life
    deploy = importlib.import_module("fabric_backend.deploy")      # the package also exports a function named deploy
    assert deploy.RETRY_STATUSES == (429, 503) and (deploy.WRITE_ATTEMPTS, deploy.READ_ATTEMPTS) == (3, 4)
    assert "at most three times in all, a read at most four" in ARCH
    assert {"Lakehouse", "Warehouse"} <= set(product_life.NEVER) and not set(product_life.NEVER) & set(product_life.DELETABLE)
    # hardDelete is named in the docs as never sent
    assert not any("hardDelete" in s and s.startswith(("{}", "https://", "/")) for s in _strings())


def test_the_picture_has_words_and_both_themes():
    svg = (ROOT / "docs" / "img" / "fabric-apis.svg").read_text(encoding="utf-8")
    assert 'role="img"' in svg and "aria-label=" in svg and "<title>" in svg and "prefers-color-scheme:dark" in svg
    assert re.search(r"!\[[^\]]{80,}\]\(img/fabric-apis\.svg\)", ARCH)
    assert "http" not in svg.replace("http://www.w3.org/2000/svg", "")
