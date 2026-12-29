"""NBDOC1 (27 December 2026): docs/USE-IN-A-NOTEBOOK.md, the site's /docs/get-started/your-own-notebook, and
fabric_backend/in_notebook.py. The page's PySpark cells run in tests/test_spark_notebooks.py; here, without Spark: every
block is marked, the %pip lines parse as pip reads them, the SQL cell and the wheel cell run and print what the page says,
the creating cells fit fb.create's own signature, and the site's cells are the guide's."""
import ast
import inspect
import re
import shlex
import socket
import sys
import types
import zipfile
from html import unescape
from importlib import metadata
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from starlette.testclient import TestClient

import notebook_guide as guide
import fabric_backend as fb
from fabric_backend import in_notebook, server

ROOT = Path(__file__).resolve().parent.parent
SITE = "/docs/get-started/your-own-notebook"
TEXT = guide.PAGE.read_text(encoding="utf-8")


def _of(kind):
    return [b for b in guide.blocks() if b["kind"] == kind]


def test_every_code_block_is_marked_and_the_marks_are_known():
    found = guide.blocks()
    assert len(found) == TEXT.count("\n```python\n") == 13
    assert {b["kind"] for b in found} == {"pip", "spark", "sql", "fabric", "wheel"}        # None: a block no test runs
    assert TEXT.count("<!-- output -->") == sum(b["output"] is not None for b in found) == TEXT.count("\n```text\n")
    for b in found:
        if b["kind"] != "pip":
            compile(b["code"], "page", "exec")


def test_the_runner_notices_a_stale_output(tmp_path):
    stale = guide.blocks('<!-- run: sql -->\n```python\nprint(1)\n```\n\n<!-- output -->\n```text\n2\n```\n')
    with pytest.raises(AssertionError, match="not what this prints"):
        guide.run(stale, {}, tmp_path)


def test_the_pip_lines_parse_and_name_the_extra():
    lines = [b["code"].strip() for b in _of("pip")]
    assert len(lines) == 2
    for line in lines:
        command, verb, *rest = shlex.split(line)
        assert (command, verb, len(rest)) == ("%pip", "install", 1)           # one argument: the quotes keep it together
        req = Requirement(rest[0])
        assert req.name == "fabric-backend" and req.extras == {"deploy"}
        assert req.url.removeprefix("git+").startswith("https://github.com/Krusmaster/fabric-backend")
        assert "<commit>" in req.url                                           # a chosen commit, never a moving branch
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for line in re.findall(r"^%pip install (.+)$", readme, re.M):
        assert Requirement(shlex.split(line)[0]).name == "fabric-backend", line


def test_the_page_says_the_python_the_package_asks_for():
    wants = re.search(r'requires-python = ">=([\d.]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)
    assert f"needs **Python {wants} or later**" in TEXT and f"not in '>={wants}'" in TEXT


def test_the_archive_a_notebook_installs_from_leaves_out_only_the_films():
    rules = [x.split() for x in (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]
    assert rules == [["/social", "export-ignore"]]


def test_the_sql_cell_runs_and_only_reads(tmp_path, monkeypatch):
    def no_network(*_a, **_k):
        raise AssertionError("the page says that nothing leaves the notebook but the queries")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    utils = guide.NotebookUtils()
    assert guide.run(_of("sql"), {"notebookutils": utils}, tmp_path) == 1
    assert utils.names == ["my_lakehouse"] and len(utils.connection.asked) > 6
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in utils.connection.asked)


def test_the_creating_cells_fit_the_function_they_call_and_the_dry_run_comes_first():
    dry, create = _of("fabric")
    calls = []
    for b in (dry, create):
        tree = ast.parse(b["code"])
        target = {k.arg for n in ast.walk(ast.parse(dry["code"])) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "dict" for k in n.keywords}
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "create")
        names = target | {k.arg for k in call.keywords if k.arg}
        inspect.signature(fb.create).bind(**dict.fromkeys(names))
        calls.append(names)
    assert "dry_run" in calls[0] and "dry_run" not in calls[1]
    assert inspect.signature(fb.create).parameters["dry_run"].default is False       # what the page says about leaving it out


def test_tsql_gives_none_for_an_empty_value():
    class Connection:
        def query(self, _sql):
            return guide.Frame(["n", "nulls"], [(0, None)])
    assert in_notebook.tsql(Connection())("SELECT 1") == [{"n": 0, "nulls": None}]


@pytest.mark.parametrize("name", ["../out.txt", "a/../../out.txt", "/etc/out.txt", "a\\..\\out.txt"])
def test_write_files_stays_in_the_folder(tmp_path, name):
    with pytest.raises(ValueError, match="not a path inside"):
        in_notebook.write_files({"ok.txt": "x", name: "y"}, tmp_path / "in")
    assert list(tmp_path.iterdir()) == []


def _installed(folder: Path, monkeypatch, editable=False):
    """A small installed fabric-backend in `folder`, as importlib.metadata sees one."""
    info = "fabric_backend-9.9.9.dist-info"
    files = {f"{info}/METADATA": "Metadata-Version: 2.1\nName: fabric-backend\nVersion: 9.9.9\n",
             f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
             f"{info}/licenses/LICENSE": "the licence", f"{info}/INSTALLER": "pip", f"{info}/direct_url.json": "{}",
             "../../bin/krusgraph": "#!"}
    if not editable:
        files |= {"fabric_backend/__init__.py": "x = 1\n", "fabric_backend/static/site.css": "a", "fabric_backend/__pycache__/a.pyc": "",
                  "fabric_backend/static/media/film.mp4": "film" * 1000}
    root = folder / "lib" / "site"
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    (root / info / "RECORD").write_text("".join(f"{n},,\n" for n in [*files, f"{info}/RECORD"]), encoding="utf-8")
    monkeypatch.setattr(metadata, "distribution", lambda _name: metadata.PathDistribution(root / info))


def test_the_wheel_cell_writes_an_installable_wheel_without_the_films(tmp_path, monkeypatch):
    _installed(tmp_path / "env", monkeypatch)
    guide.run(_of("wheel"), {}, tmp_path / "lh")
    path = tmp_path / "lh" / "Files" / "krusgraph" / "fabric_backend-9.9.9-py3-none-any.whl"
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        assert names == {"fabric_backend/__init__.py", "fabric_backend/static/site.css"} | {
            f"fabric_backend-9.9.9.dist-info/{n}" for n in ("METADATA", "WHEEL", "licenses/LICENSE", "RECORD")}
        record = z.read("fabric_backend-9.9.9.dist-info/RECORD").decode().splitlines()
        assert {r.split(",")[0] for r in record} == names
        assert "fabric_backend/__init__.py,sha256=" in "\n".join(record)


def test_small_wheel_says_so_on_an_editable_install(tmp_path, monkeypatch):
    _installed(tmp_path / "env", monkeypatch, editable=True)
    with pytest.raises(RuntimeError, match="not installed from a wheel"):
        in_notebook.small_wheel(tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_schema_given_alone_is_read_and_a_database_may_have_parts():
    """The Spark half of this runs in tests/test_spark_notebooks.py; this is the choice itself."""
    class Catalog:
        def __init__(self):
            self.listed, self.columns = [], []

        def currentDatabase(self):                                             # noqa: N802
            return "current"

        def listTables(self, db):                                              # noqa: N802
            self.listed.append(db)
            return [types.SimpleNamespace(name="orders", tableType="MANAGED")]

        def listColumns(self, name, db=None):                                  # noqa: N802
            self.columns.append(name)
            if name.startswith("`other.shop`"):
                raise ValueError("no schema with that name")
            return [types.SimpleNamespace(name="order_id", dataType="int")]
    spark = types.SimpleNamespace(catalog=Catalog())
    for kw, read in (({}, "current"), ({"schema": "shop"}, "shop"), ({"schema": "shop", "database": "other.shop"}, "other.shop"),
                     ({"schema": "dbo", "database": "sales"}, "sales")):
        p = fb.plan_from(spark=spark, **kw)
        assert spark.catalog.listed[-1] == read and p.schema.schema == kw.get("schema", "dbo")
        assert p.schema["orders"].column_names == ["order_id"]
    assert "other.shop.`orders`" in spark.catalog.columns


def test_an_empty_plan_says_what_to_try_and_create_stops_before_fabric(monkeypatch):
    catalog = types.SimpleNamespace(currentDatabase=lambda: "default", listTables=lambda _db: [])
    spark = types.SimpleNamespace(catalog=catalog, sql=lambda _q: types.SimpleNamespace(collect=lambda: [("dbo",), ("lh.shop",)]))
    said = fb.plan_from(spark=spark).summary()
    assert said.startswith("0 tables, 0 with keys, 0 relationships\nno tables were found in 'default'")
    assert "Spark sees these schemas: dbo, shop" in said
    over_sql = fb.plan_from(execute=in_notebook.tsql(guide.SqlEndpoint()), schema="nope").summary()
    assert "no tables were found in 'nope'" in over_sql and "Spark" not in over_sql
    assert "no tables were found" not in fb.plan_from(execute=in_notebook.tsql(guide.SqlEndpoint()), schema="shop").summary()
    fabric = guide.FakeFabric().install(monkeypatch)
    for dry_run in (True, False):
        with pytest.raises(ValueError, match="nothing to create: no tables were found in 'default'"):
            fb.create("<workspace id>", "my_lakehouse", "shop_api", spark=spark, dry_run=dry_run)
    assert not fabric.calls


def test_the_readme_example_shows_the_dry_run_before_the_create():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    example = next(c for c in re.findall(r"```python\n(.*?)```", readme, re.S) if "%pip install" in c)
    creates = re.findall(r"fb\.create\(([^)]*)\)", example)
    assert creates == ["**what, dry_run=True", "**what"]


@pytest.fixture(params=["", "1"], ids=["registration-off", "registration-on"])
def site(request, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield c


def test_the_site_page_has_the_guides_own_cells(site):
    html = site.get(SITE)
    assert html.status_code == 200
    art = html.text[html.text.index('<article class="prose docs">'):html.text.index("</article>")]
    cells = [unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<pre[^>]*>(.*?)</pre>", art, re.S)]
    ours = [b["code"].strip() for b in guide.blocks()] + [b["output"].strip() for b in guide.blocks() if b["output"]]
    assert len(cells) == 5 and all(c in ours for c in cells), [c for c in cells if c not in ours]
    wants = re.search(r'requires-python = ">=([\d.]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)
    assert f"needs Python {wants} or later" in art
    assert "blob/main/docs/USE-IN-A-NOTEBOOK.md" in art and "blob/main/docs/LICENSING.md" in art
    assert "in a Fabric workspace yet" not in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", art))
    assert f"{SITE}</loc>" in site.get("/sitemap.xml").text


def test_the_site_page_is_linked_from_the_pages_a_reader_starts_on(site):
    for page in ("/ways", "/support", "/getting-started"):
        assert f'href="{SITE}"' in site.get(page).text, page
    assert f"]({SITE})" in (ROOT / "docs" / "GETTING-STARTED.md").read_text(encoding="utf-8")


def test_the_guide_is_linked_from_the_other_pages_and_the_live_check():
    for page in ("README.md", "docs/NOTEBOOKS.md", "docs/LIVE-TEST.md"):
        assert "USE-IN-A-NOTEBOOK.md)" in (ROOT / page).read_text(encoding="utf-8"), page
    assert "USE-IN-A-NOTEBOOK" in (ROOT / "docs/LIVE-TEST.md").read_text(encoding="utf-8")
