"""REPAMT1: the few DAX forms report_amounts draws, worked out over a fixture's rows, so that a visual's figure can be compared
with a known total. A reading of the documented semantics, not Power BI: filters go from the one side to the many side of the
active relationships, and VALUES has a blank row when a referenced key is missing (Microsoft Learn, VALUES and HASONEVALUE)."""
from __future__ import annotations

from decimal import Decimal

from fabric_backend import report_amounts as RA

BLANK = None


class Model:
    def __init__(self, model: dict, rows: dict[str, list[dict]]):
        self.model, self.rows = model, rows
        self.up = {}
        for r in model["relationships"]:
            if r.get("active", True) and r.get("from_cardinality", "many") == "many":
                self.up.setdefault(r["from_table"], []).append(r)
        self.index: dict = {}

    def value(self, table: str, row: dict, column: str):
        if column in row:
            return row[column]
        assert column.lower().endswith("_key"), (table, column)          # a combined key column (combined_keys.py)
        from fabric_backend.amounts import _spelled
        have = {c.lower(): c for c in row}
        parts = _spelled(column.lower()[:-4].split("_"), set(have))
        assert parts, (table, column)
        got = [row[have[p]] for p in parts]
        return None if None in got else "\x1f".join(str(x) for x in got)

    def parent(self, r: dict, row: dict) -> dict | None:
        k = (r["to_table"], r["to_column"])
        if k not in self.index:
            self.index[k] = {str(self.value(r["to_table"], x, r["to_column"])): x for x in self.rows[r["to_table"]]}
        return self.index[k].get(str(self.value(r["from_table"], row, r["from_column"])))

    def seen(self, table: str, row: dict, target: str):
        """The row of `target` that `row` belongs to: itself, its parent's parent, ...; {} for a missing one, None without a path."""
        if table == target:
            return row
        for r in self.up.get(table, []):
            if r["to_table"] == "Calendar":
                continue
            up = self.parent(r, row)
            if r["to_table"] == target:
                return up or {}
            if (got := self.seen(r["to_table"], up, target) if up else ({} if self.reaches(r["to_table"], target) else None)) is not None:
                return got
        return None

    def reaches(self, table: str, target: str) -> bool:
        return table == target or any(self.reaches(r["to_table"], target) for r in self.up.get(table, []) if r["to_table"] != "Calendar")

    def filtered(self, table: str, where: dict) -> list[dict]:
        """The rows of `table` in a filter {(table, column): value}: only filters that reach it have an effect."""
        out = []
        for row in self.rows[table]:
            for (t, c), v in where.items():
                at = self.seen(table, row, t)
                if at is not None and (at.get(c) if at else BLANK) != v:
                    break
            else:
                out.append(row)
        return out

    def values(self, table: str, column: str, where: dict) -> set:
        got = {r.get(column) for r in self.filtered(table, where)}
        if all(v is BLANK for (t, _c), v in where.items() if t == table):  # the blank row of a missing key
            for o, rs in self.up.items():
                for r in rs:
                    if r["to_table"] == table and any(self.value(o, x, r["from_column"]) is not None and self.parent(r, x) is None
                                                      for x in self.filtered(o, where)):
                        got.add(BLANK)
        return got

    def measure(self, m: dict, where: dict | None = None):
        s, where = RA.parse(m["expression"]), where or {}
        if any(len(self.values(t, c, where)) != 1 for t, c in s["guards"]):
            return BLANK
        rows, total = self.filtered(s["table"], where), Decimal(0)
        num = lambda x: Decimal(str(x)) if x is not None else Decimal(0)
        if s["form"] == "once":
            raise NotImplementedError
        for r in rows:
            x = num(r[s["column"]])
            if s["form"] == "signed":
                import re
                tail = m["expression"].split("] * ", 1)[1]
                if tail.startswith("IF("):
                    col, want, yes, no = re.search(r"\[(\w+)\] = (\"[^\"]*\"|TRUE\(\)), (-?\d+), (-?\d+)", tail).groups()
                    same = {"1": "true", "0": "false"}.get(str(r[col]), str(r[col])).lower() == want.strip('"').replace("TRUE()", "true").lower()
                    x *= int(yes if same else no)
                else:
                    x *= num(r[re.search(r"\[(\w+)\]", tail).group(1)])
            elif s["form"] == "product":
                import re
                t, c = re.search(r"RELATED\('([^']+)'\[([^\]]+)\]\)", m["expression"]).groups()
                x *= num((self.seen(s["table"], r, t) or {}).get(c))
            total += x
        return total if rows else BLANK

    def by(self, m: dict, categories: list[tuple[str, str]], where: dict | None = None) -> dict:
        """{category values: figure}, as a table or a bar chart shows them (blank figures left out)."""
        s = RA.parse(m["expression"])
        groups = {tuple((self.seen(s["table"], r, t) or {}).get(c) for t, c in categories) for r in self.filtered(s["table"], where or {})}
        out = {g: self.measure(m, {**(where or {}), **dict(zip(categories, g))}) for g in groups}
        return {g: v for g, v in out.items() if v is not BLANK}
