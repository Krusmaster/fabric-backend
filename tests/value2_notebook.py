"""Round VALUE2: a stand-in for spark.sql on SQLite, and a runner for a drafted notebook's cells (no Spark, no network)."""
from __future__ import annotations

import contextlib
import hashlib
import io
import sqlite3

from fabric_backend import notebook as NB

INFO = dict(workspace_id="w", item_id="lh-1", item_name="lh", schema="erp", schemas_enabled=False)


class _Row(dict):
    def asDict(self):
        return dict(self)

    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)


class _Frame:
    def __init__(self, rows):
        self.rows = rows

    def count(self):
        return len(self.rows)

    def collect(self):
        return self.rows


class FakeSpark:
    """spark.sql on SQLite: the notebooks' statements are plain SELECTs with backticks; sha2 and a Unicode lower are added."""

    def __init__(self, tables):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.create_function("lower", 1, lambda v: None if v is None else str(v).lower())
        self.db.create_function("sha2", 2, lambda v, n: None if v is None else hashlib.sha256(str(v).encode()).hexdigest())
        self.asked = []
        for name, rows in tables.items():
            cols = list(rows[0])
            self.db.execute(f"CREATE TABLE `{name}` ({', '.join('`' + c + '`' for c in cols)})")
            self.db.executemany(f"INSERT INTO `{name}` VALUES ({', '.join('?' for _ in cols)})", [tuple(x[c] for c in cols) for x in rows])

    def sql(self, q):
        self.asked.append(q)
        return _Frame([_Row(x) for x in map(dict, self.db.execute(q.replace("AS STRING)", "AS TEXT)")).fetchall())])


def run(source: str, tables: dict, more: str = ""):
    """Every cell of a drafted notebook as written, with WRITE_OUTPUT off. Returns (its names, what it printed, the stand-in)."""
    spark, ns, said = FakeSpark(tables), {}, io.StringIO()
    ns["spark"] = spark
    with contextlib.redirect_stdout(said):
        for kind, code in NB.parse(source):
            if kind == "parameters":
                code += "\nWRITE_OUTPUT = False\n" + more
            if kind != "markdown":
                exec(code, ns)                                                     # noqa: S102 - the drafted notebook's own cells
    return ns, said.getvalue(), spark


def text(html: str) -> str:
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&#x27;", "'").replace("&quot;", '"').replace("&gt;", ">")
