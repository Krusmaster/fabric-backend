"""NBDOC1: reads the code blocks of docs/USE-IN-A-NOTEBOOK.md and runs them, so the page cannot go stale. A block is marked
by an HTML comment on the line above its fence:

    <!-- run: spark -->    run in a PySpark session (tests/test_spark_notebooks.py)
    <!-- run: fabric -->   the same, with invented answers from Fabric's REST API: nothing is sent
    <!-- run: sql -->      run over a local stand-in for the SQL analytics endpoint (tests/test_nbdoc1_notebook_guide.py)
    <!-- run: wheel -->    run against a small installed package (same file)
    <!-- check: pip -->    a %pip line: parsed as pip parses it (same file)
    <!-- output -->        what the block above it prints

Pure Python: the CI job that has PySpark has no server dependencies and runs without conftest."""
import contextlib
import io
import re
import sqlite3
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "docs" / "USE-IN-A-NOTEBOOK.md"
LAKEHOUSE = "/lakehouse/default"
_BLOCK = re.compile(r"(?:^<!-- (?P<mark>[^\n]*?) -->\n)?^```(?P<lang>\w*)\n(?P<code>.*?)^```$", re.M | re.S)


def blocks(text: str | None = None) -> list[dict]:
    """The page's fenced blocks in order: {kind, code, output}; `output` is the text of the output block that follows."""
    out: list[dict] = []
    for m in _BLOCK.finditer(PAGE.read_text(encoding="utf-8") if text is None else text):
        if m["mark"] == "output":
            assert out and out[-1]["output"] is None, "an output block with no code block above it"
            out[-1]["output"] = m["code"]
        else:
            out.append({"kind": (m["mark"] or "").split(": ")[-1] or None, "lang": m["lang"], "code": m["code"], "output": None})
    return out


def run(found: list[dict], ns: dict, folder) -> int:
    """Run the blocks one after another in one namespace, as a notebook does; each must print what the page says."""
    for b in found:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            exec(compile(b["code"].replace(LAKEHOUSE, str(folder)), str(PAGE), "exec"), ns)      # noqa: S102 - our own page
        got = said.getvalue().replace(str(folder), LAKEHOUSE)
        if b["output"] is not None:
            assert got.rstrip("\n") == b["output"].rstrip("\n"), f"the page's output is not what this prints:\n{b['code']}\n{got}"
    return len(found)


class Frame:
    """The four DataFrame methods in_notebook.tsql uses, with NaN for an empty value as pandas gives it (pandas is not
    among the test dependencies; tests/test_spark_notebooks.py runs the same on pandas)."""

    def __init__(self, columns, rows):
        self.columns, self.rows = columns, [[float("nan") if v is None else v for v in r] for r in rows]

    def astype(self, _):
        return self

    def notna(self):
        return [[v == v for v in r] for r in self.rows]

    def where(self, mask, other):
        out = Frame(self.columns, [])
        out.rows = [[v if keep else other for v, keep in zip(r, m)] for r, m in zip(self.rows, mask)]
        return out

    def to_dict(self, orient):
        assert orient == "records"
        return [dict(zip(self.columns, r)) for r in self.rows]


class SqlEndpoint:
    """A stand-in for `notebookutils.data.connect_to_artifact(...)`: the synthetic shop in SQLite, INFORMATION_SCHEMA
    beside it, and query(sql) -> a DataFrame. `asked` keeps the statements."""

    def __init__(self, frame=Frame):
        from fabric_backend import seed
        self.frame, self.asked = frame, []
        self.con = con = sqlite3.connect(":memory:")
        con.execute("ATTACH ':memory:' AS shop")
        con.execute("ATTACH ':memory:' AS INFORMATION_SCHEMA")
        con.execute("CREATE TABLE INFORMATION_SCHEMA.COLUMNS (TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, DATA_TYPE, ORDINAL_POSITION)")
        con.executemany("INSERT INTO INFORMATION_SCHEMA.COLUMNS VALUES (?,?,?,?,?)",
                        [tuple(r.values()) for r in seed.schema("shop").to_rows()])
        for name, rows in seed.rows().items():
            cols = [c.split()[0] for c in seed.SCHEMAS[name].split(", ")]
            con.execute(f"CREATE TABLE shop.[{name}] ({', '.join(cols)})")
            con.executemany(f"INSERT INTO shop.[{name}] VALUES ({','.join('?' * len(cols))})",
                            [tuple(str(v) if hasattr(v, "isoformat") else v for v in r) for r in rows])

    def query(self, sql: str):
        from fabric_backend.dialects import sqlite_sql
        self.asked.append(sql)
        cur = self.con.execute(sqlite_sql(sql))
        return self.frame([d[0] for d in cur.description], cur.fetchall())


class NotebookUtils:
    """The two parts of notebookutils the page and the library use."""

    def __init__(self, frame=Frame):
        self.connection, self.names = SqlEndpoint(frame), []
        self.data = self.credentials = self

    def connect_to_artifact(self, name: str, *_):
        self.names.append(name)
        return self.connection

    def getToken(self, _audience: str) -> str:                                 # noqa: N802 - Microsoft's name
        return "not-a-token"


class FakeFabric:
    """Fabric's REST API as the page's step 9 meets it, with invented ids. `writes` keeps what would have been created."""
    WORKSPACE, LAKEHOUSE_ID, ENDPOINT_ID, API_ID = "<workspace id>", "lh-1", "ep-1", "api-1"

    def __init__(self):
        self.calls, self.writes = [], []

    def answer(self, method: str, url: str, **kw):
        assert kw["headers"]["Authorization"] == "Bearer not-a-token"
        path = url.split(f"/v1/workspaces/{self.WORKSPACE}/", 1)[1]
        self.calls.append((method, path))
        if method == "POST":
            self.writes.append((path, kw["json"]))
            return Answer(201, {"id": self.API_ID, "displayName": kw["json"]["displayName"]})
        if path.startswith("lakehouses/"):
            return Answer(200, {"id": self.LAKEHOUSE_ID, "properties": {"sqlEndpointProperties": {"id": self.ENDPOINT_ID}}})
        return Answer(200, {"value": [{"id": self.LAKEHOUSE_ID, "displayName": "my_lakehouse", "type": "Lakehouse"}]
                            if path.startswith("items") else []})

    def install(self, monkeypatch) -> "FakeFabric":
        import requests
        monkeypatch.setattr(requests, "request", lambda m, url, **kw: self.answer(m.upper(), url, **kw))
        for m in ("get", "post"):
            monkeypatch.setattr(requests, m, lambda url, _m=m.upper(), **kw: self.answer(_m, url, **kw))
        return self


class Answer:
    headers: dict = {}
    text = ""

    def __init__(self, status: int, body: dict):
        self.status_code, self._body = status, body

    def json(self) -> dict:
        return self._body

    def raise_for_status(self) -> None:
        assert self.status_code < 400
