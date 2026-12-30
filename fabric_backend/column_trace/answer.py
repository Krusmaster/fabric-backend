"""trace(): files in, one JSON document out: the mapping, the objects in order, joins and filters, and what was not read.

It is called by the page's worker, in the visitor's browser. Nothing is kept between two calls."""
from __future__ import annotations

import base64
import csv
import io
import re

from .engine import Engine, Local, Out, Read, Star, follow, norm
from .read import MAX_FILES, read_files, scan

MAX_ROWS = 40_000                        # steps in one answer
HIDDEN = "(hidden)"
# what stands in quotes and looks like it is about a person is never shown or downloaded; docs/COLUMN-TRACE.md
_PERSONAL = re.compile(r"[^\s@]+@[^\s@]+\.\w+|\b(?:19|20)?\d{6}[-+ ]?\d{4}\b|\+?\d[\d ()-]{7,}\d|\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,}")
_DATE = re.compile(r"\d{4}-?\d{2}-?\d{2}(?:[T ].*)?")
_LONG = re.compile(r"(?<![\w.])\d{9,}(?![\w.])")


def shown_code(text: str, dialect: str, hide: bool, names=frozenset()) -> tuple[str, int]:
    """(code as it may be shown, how many values were hidden). `names`: what a quoted text may be in Python, a column."""
    out, hidden = [], 0
    for kind, a, b, _closed in scan(text, "spark" if dialect == "python" else dialect):
        part = text[a:b]
        string = kind == "quote" and (part[0] == "'" or part[0] == '"' and dialect != "tsql")
        if string and part[1:-1] and norm(part[1:-1]) not in names and (hide or _PERSONAL.search(part[1:-1]) and not _DATE.fullmatch(part[1:-1].strip())):
            out.append(part[0] + HIDDEN + part[0])
            hidden += 1
        elif kind == "code":
            new, n = (re.subn(r"(?<![\w.@#$])\d+(?:\.\d+)?(?![\w.])", HIDDEN, part) if hide else _LONG.subn(HIDDEN, part))
            out.append(new)
            hidden += n
        else:
            out.append(part)
    return "".join(out), hidden


def columns_given(text: str) -> tuple[dict[tuple, list[str]], list[int]]:
    """The person's own list of columns -> {table: columns}, and the lines that could not be read. It takes lines like
    dbo.orders.id, lines like dbo.orders: id, amount, and the result of a query on INFORMATION_SCHEMA.COLUMNS."""
    given: dict[tuple, list[str]] = {}
    odd: list[int] = []
    lines = (text or "").replace("\r", "").lstrip("\ufeff").split("\n")
    head = next((ln for ln in lines if ln.strip()), "")
    parts = lambda s: tuple(p for p in (x.strip().strip('[]`"') for x in re.findall(r"\[[^\]]*\]|`[^`]*`|\"[^\"]*\"|[^.]+", s)) if p)              # noqa: E731
    if re.search(r"\bcolumn_name\b", head, re.I):
        sep = max("\t;,|", key=head.count)
        rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=sep))
        at = {h.strip().lower(): i for i, h in enumerate(rows[0])}
        t, c = at.get("table_name"), at.get("column_name")
        lead = [at[k] for k in ("table_catalog", "table_schema") if k in at]
        for n, r in enumerate(rows[1:], 2):
            if not any(x.strip() for x in r):
                continue
            if t is None or len(r) <= max(t, c, *lead) or not r[t].strip() or not r[c].strip():
                odd.append(n)
                continue
            given.setdefault((*(r[i].strip() for i in lead if r[i].strip()), r[t].strip()), []).append(r[c].strip())
        return given, odd
    for n, ln in enumerate(lines, 1):
        s = ln.strip().rstrip(",;")
        if not s:
            continue
        m = re.fullmatch(r"([^:(,]+?)\s*[:(]\s*([^()]*?)\s*\)?", s)
        if m:
            got = [re.split(r"\s+", c.strip())[0].strip('[]`"') if not c.strip().startswith(("[", "`", '"')) else c.strip().strip('[]`"') for c in m.group(2).split(",") if c.strip()]
            key = parts(m.group(1))
            if key and got:
                given.setdefault(key, []).extend(got)
                continue
        key = parts(re.split(r"[\s,;\t]+", s)[0] if not re.search(r'[\["`]', s) else s)
        if len(key) > 1:
            given.setdefault(key[:-1], []).append(key[-1])
        else:
            odd.append(n)
    return given, odd


def trace(files: list[dict], columns: str = "", dialect: str = "auto", same: list | None = None, hide: bool = False) -> dict:
    """{ok, says, files, objects, conditions, not_read, questions, counts, hidden}. `same`: pairs of names the person has
    said are one object. `hide`: leave every written-out text and number out of the code that is shown."""
    if not files:
        return {"ok": False, "kind": "empty", "says": "Nothing is opened or pasted yet."}
    if dialect not in ("auto", "tsql", "spark"):
        dialect = "auto"
    read = read_files(files[:MAX_FILES + 1], dialect)
    from .read import Secret, refuse_secrets
    try:
        refuse_secrets(columns or "")
        given, odd = columns_given(columns)
    except Secret as e:
        given, odd = {}, []
        read.problem("the list of columns", e.line, "The whole list", f"this line looks like {e.what}, so the list was not read", "Take the value out.")
    if odd:
        read.problem("the list of columns", odd[0], f"{len(odd)} line{'s' if len(odd) > 1 else ''}", "not read as a table and a column", "Write one column a line, as schema.table.column.")
    pairs = [(tuple(a), tuple(b)) for a, b in (same or []) if a and b]
    engine = Engine(read, given, pairs)
    try:
        engine.run()
        a = _answer(engine, read, hide)
    except RecursionError:
        return {"ok": False, "kind": "deep", "says": "What these files build on each other goes too many levels down for one run. Open fewer files at a time."}
    a["faults"] = [[where, line, what.split("(")[0]] for where, line, what in engine.faults]
    return a


def _named(v) -> list[tuple[str, list[Out]]]:
    """The columns one state of a table has, with what each is made of, in order."""
    names: dict[str, str] = {}
    for c in v.columns() or []:
        names.setdefault(norm(c), c)
    at = v
    chain = []
    while at is not None:
        chain.append(at)
        at = at.prev
    for one in reversed(chain):
        if one.unnamed:
            continue
        for node in one.nodes:
            got = node.known()
            for c in got:
                names.setdefault(norm(c), c)
    return [(c, v.get(n)) for n, c in names.items()]


def _open_ends(v) -> list[Out]:
    """What the state has but cannot name: a SELECT * that is not spelled out, columns known by position only."""
    out = []
    while v is not None:
        if v.why and not v.nodes:
            out.append(Out("*", "not certain", "", probs=[v.why], st=v.st, line=v.st.line))
        for node in v.nodes:
            if v.unnamed:
                for f in node.flats() or []:
                    out += [Out(f"column {i}", "not certain" if o.kind == "column" else o.kind, o.text, o.srcs, [*o.probs, "the name of the target column is not known"], o.notes, o.st, o.line) for i, o in enumerate(f, 1)]
            if node.flats() is None and node.names is None:
                broken = next((i.broken for b in node.branches for i in b.items if isinstance(i, Star) and i.broken), "")
                need = node.need()
                if not broken:
                    st, line = node.branches[0].st, node.branches[0].line
                    who = ", ".join(dict.fromkeys(x for b in node.branches for x in b.unknown())) or "it"
                    word = "SELECT *" if v.st.piece.call is None else "it"
                    why = f"{word} takes every column of {who}, and those columns are not in the files" if who != "it" else f"{word} takes columns that are not known"
                    out.append(st.bad(f"SELECT * in {v.obj.label}" if v.st.piece.call is None else f"The other columns of {v.obj.label}", why + ". Columns that a later step asks for by name are followed through it", need, line))
                else:
                    out.append(Out(None, "not certain", "", probs=[broken], st=v.st, line=v.st.line))
                out[-1].name = "*"
                out[-1].text = "SELECT *" if v.st.piece.call is None else ""
        v = v.prev
    return out


def _answer(engine: Engine, read, hide: bool) -> dict:
    hidden = 0
    made = [o for o in engine.objects.values() if o.by_unit and any(v.content() for vs in o.by_unit.values() for v in vs)]
    order, state = [], {}
    needs = {id(o): list(dict.fromkeys(id(r) for vs in o.by_unit.values() for v in vs for r in v.st.reads if r is not o)) for o in made}
    by_id = {id(o): o for o in made}
    for o in made:                                          # sources first; a loop is cut where it is met
        stack = [(id(o), iter(needs[id(o)]))]
        while stack:
            me, it = stack[-1]
            if state.setdefault(me, 1) == 2:
                stack.pop()
                continue
            nxt = next((x for x in it if x in by_id and x not in state), None)
            if nxt is None:
                state[me] = 2
                order.append(by_id[me])
                stack.pop()
            else:
                stack.append((nxt, iter(needs[nxt])))
    shown = [o for o in order if not o.temp]
    cells: dict[int, dict] = {}
    total, cut = 0, False
    for _round in range(3):                                 # a column asked for further on can add one to a SELECT * before it
        before = {k: set(v) for k, v in cells.items()}
        for o in reversed(shown):
            got = cells.setdefault(id(o), {})
            for vs in o.by_unit.values():
                if not vs[-1].content():
                    continue
                try:
                    pairs = _named(vs[-1])
                except RecursionError:
                    v = vs[-1]
                    pairs = []
                    rows = follow(o.label, "*", [v.st.bad(f"The columns of {o.label}", "they go too many levels down to be followed")])
                    got.setdefault("*", []).extend(rows)
                for c, outs in pairs:
                    if _round and c in got:
                        continue
                    if total > MAX_ROWS:
                        cut = True
                        break
                    if not outs:
                        continue
                    rows = follow(o.label, c, outs)
                    total += len(rows)
                    got.setdefault(c, []).extend(rows)
                if not _round:
                    for w in _open_ends(vs[-1]):
                        rows = follow(o.label, w.name, [w], 1000)
                        total += len(rows)
                        got.setdefault(w.name, []).extend(rows)
        if {k: set(v) for k, v in cells.items()} == before:
            break
    if cut:
        read.problem("all files", 1, "The rest of the mapping", f"some columns are left out: one answer holds about {MAX_ROWS} steps, and there are more", "Open fewer files at a time.")

    def code(text: str, st, names=frozenset()) -> str:
        nonlocal hidden
        got, n = shown_code(text, "python" if st.piece.call is not None else st.dialect, hide, names)
        hidden += n
        return got if len(got) <= 4000 else got[:4000] + " … (cut)"
    kinds = {o.label: o.kind for o in engine.objects.values()}
    objects = []
    sure = unsure = 0
    for o in shown:
        cols = []
        for c, rows in cells[id(o)].items():
            out = []
            for r in rows:
                names = frozenset(norm(x) for x in (r["column"], r["source_column"], c) if x)
                out.append({"level": r["level"], "object": r["object"], "column": r["column"] or "", "source": r["source"], "source_column": r["source_column"], "kind": r["kind"], "role": r["role"],
                            "code": code(r["code"], r["st"], names), "statement": r["st"].number, "file": r["st"].where, "line": r["line"], "note": r["note"], "origin": bool(r["origin"]),
                            "open": bool(r.get("loop")) or r["source"] == "?"})
            certain = not any(x["open"] for x in out)
            sure, unsure = sure + certain, unsure + (not certain)
            cols.append({"name": c, "certain": certain, "rows": out, "origins": list(dict.fromkeys(f"{x['source']}.{x['source_column']}" for x in out if x["origin"]))})
        sts = list(dict.fromkeys(v.st for vs in o.by_unit.values() for v in vs if v.content()))
        others = [s for s in o.read_by if s not in [v.st for vs in o.by_unit.values() for v in vs]]
        objects.append({"name": o.label, "kind": o.kind or "table", "final": not others, "columns": cols,
                        "made_by": [{"what": s.what, "statement": s.number, "file": s.where, "line": s.line} for s in sts],
                        "reads": list(dict.fromkeys(r.label for s in sts for r in s.reads if r is not o))})
    steps = []
    for o in order:
        for v in dict.fromkeys(v for vs in o.by_unit.values() for v in vs if v.content()):
            steps.append({"object": o.label, "kind": kinds.get(o.label) or "table", "what": v.st.what, "statement": v.st.number, "file": v.st.where, "line": v.st.line,
                          "reads": list(dict.fromkeys(r.label for r in v.st.reads if r is not o))})
    conditions = [{**{k: c[k] for k in ("in", "type", "with", "line")}, "text": code(c["text"], s), "target": s.target.label if s.target else "", "statement": s.number, "file": s.where}
                  for s in engine.statements for c in s.conditions]
    questions = _questions(engine, read)
    sources = sorted({o.label for o in engine.objects.values() if o.read_by and not (o.by_unit and any(v.content() for vs in o.by_unit.values() for v in vs)) and not o.temp}, key=str.lower)
    problems = sorted(read.problems, key=lambda p: ([f["name"] for f in read.files] + [p["file"].split(", cell ")[0]]).index(p["file"].split(", cell ")[0]))
    for p in problems:
        p["what"] = p["what"][:300]
    counts = {"columns": sure + unsure, "certain": sure, "not_certain": unsure, "statements": len(engine.statements), "files": len(read.files), "not_read": len(problems), "steps": total}
    good = bool(objects)
    n = lambda k, w: f"{k} {w}{'' if k == 1 else 's'}"                                     # noqa: E731
    says = (f"{n(len(objects), 'object')} with {n(sure + unsure, 'column')}: {sure} traced all the way, {unsure} where a part is not certain." if good
            else "No table or view is made in what was read, so there is no column to trace.")
    if cut:
        says += " This is not all: some columns are left out, because one answer holds only so many steps."
    if any(f.get("refused") for f in read.files):
        says += " " + n(sum(bool(f.get("refused")) for f in read.files), "file") + " was not read, because a line in it looks like a password or a key." if sum(bool(f.get("refused")) for f in read.files) == 1 else " Some files were not read, because a line in them looks like a password or a key."
    return {"ok": True, "says": says, "files": read.files, "objects": objects, "steps": steps, "conditions": conditions, "sources": sources, "not_read": problems, "questions": questions,
            "passed_over": engine.passed, "counts": counts, "hidden": hidden, "hide": hide}


def _questions(engine: Engine, read) -> list[dict]:
    """Names that may be one object written with and without its schema. Asked, never decided."""
    keys = [o for o in engine.objects.values() if not o.temp and o.key[0] != "query"]
    out = []
    tails: dict[tuple, list] = {}
    for b in keys:
        for i in range(len(b.key)):
            tails.setdefault(b.key[i:], []).append(b)
    for a in keys:
        folder = re.search(r"(?:^|/)tables/((?:[^/]+/)?[^/]+)/?$", a.key[-1]) if a.key[-1].startswith("file: ") or a.key[0] == "delta" else None
        if folder:                                           # a lakehouse table opened by its folder
            tail = tuple(folder.group(1).removeprefix("file: ").split("/"))
            longer = [b for b in tails.get(tail[-1:], []) if b is not a and (len(tail) < 2 or len(b.key) < 2 or b.key[-2] == tail[-2])]
        else:
            longer = [b for b in tails[a.key] if len(b.key) > len(a.key)]
        if not longer or not (a.by_unit or any(b.by_unit for b in longer)):
            continue
        names = [b.label for b in longer]
        seen = (a.read_by or [v.st for vs in a.by_unit.values() for v in vs])[0]
        if len(longer) == 1:
            out.append({"a": list(a.key), "b": list(longer[0].key), "short": a.label, "long": names[0]})
        read.problem(seen.where, seen.line, f"The name {a.label}", f"it may be the same object as {' or '.join(names)}; the files do not say, so they are kept apart",
                     "Say that they are the same, under the question." if len(longer) == 1 else "Write the name in full in the files.")
    return out


# ------------------------------------------------------------------------------------------------ to take away

HEAD = ["Target object", "Target column", "Level", "Step: object", "Step: column", "Source object", "Source column", "Kind", "Part", "Expression", "First source", "Certain", "Note", "Statement", "File", "Line"]
_YES = {True: "yes", False: ""}


def sheets(a: dict) -> list:
    first = sorted(a["objects"], key=lambda o: not o["final"])
    rows = [[o["name"], c["name"], r["level"], r["object"], r["column"], r["source"], r["source_column"], r["kind"], r["role"], r["code"], _YES[r["origin"]], "no" if r["open"] else "yes", r["note"],
             r["statement"], r["file"], r["line"]] for o in first for c in o["columns"] for r in c["rows"]]
    ends = [[o["name"], o["kind"], c["name"], ", ".join(c["origins"]) or ("" if c["certain"] else "?"), ", ".join(dict.fromkeys(r["kind"] for r in sorted(c["rows"], key=lambda r: -r["level"]))),
             "yes" if c["certain"] else "no"] for o in first for c in o["columns"]]
    return [("Mapping", HEAD, rows, [26, 22, 7, 26, 22, 28, 22, 13, 11, 60, 9, 9, 40, 10, 26, 7]),
            ("First sources", ["Target object", "Type", "Target column", "First sources", "On the way, from the source", "Certain"], ends, [28, 14, 24, 70, 24, 9]),
            ("Objects in order", ["Order", "Object", "Type", "Made by", "Reads", "Statement", "File", "Line"],
             [[i, s["object"], s["kind"], s["what"], ", ".join(s["reads"]), s["statement"], s["file"], s["line"]] for i, s in enumerate(a["steps"], 1)], [7, 30, 16, 24, 60, 10, 30, 7]),
            ("Joins and filters", ["Target object", "In", "Type", "With", "Condition", "Statement", "File", "Line"],
             [[c["target"], c["in"], c["type"], c["with"], c["text"], c["statement"], c["file"], c["line"]] for c in a["conditions"]], [28, 28, 20, 28, 70, 10, 30, 7]),
            ("Not read", ["File", "Line", "What", "Why", "What to do"], [[p["file"], p["line"], p["what"], p["why"], p["fix"]] for p in a["not_read"]], [30, 7, 40, 70, 60])]


def as_xlsx(a: dict) -> bytes:
    from .xlsx import workbook
    return workbook(sheets(a))


def as_text(a: dict) -> str:
    """The same as plain text, to paste into a document or a ticket."""
    out = [a["says"], ""]
    for o in sorted(a["objects"], key=lambda o: not o["final"]):
        made = "; ".join(f"{m['what']}, {m['file']} line {m['line']}" for m in o["made_by"])
        out += [f"{o['name']} ({o['kind']}). {made}"]
        for c in o["columns"]:
            out.append(f"  {c['name']}" + ("" if c["certain"] else "  [a part is not certain]"))
            for r in c["rows"]:
                src = f"{r['source']}.{r['source_column']}" if r["source"] and r["source"] != "?" else "not certain" if r["source"] == "?" else "no column"
                tail = "; ".join(x for x in ("first source" if r["origin"] else "", r["note"]) if x)
                out.append(f"  {'  ' * r['level']}{r['level']}. {r['object']}.{r['column']} <- {src}: {r['kind']}" + (f", {r['code']}" if r["code"] and r["kind"] not in ("copied",) else "")
                           + (f" ({tail})" if tail else "") + f" [{r['file']}:{r['line']}]")
        cs = [c for c in a["conditions"] if c["target"] == o["name"]]
        if cs:
            out.append("  Joins and filters")
            out += [f"    {c['in']}: {c['type']}" + (f" {c['with']}" if c["with"] else "") + (f": {c['text']}" if c["text"] else "") + f" [{c['file']}:{c['line']}]" for c in cs]
        out.append("")
    if a["not_read"]:
        out.append("Not read, or not certain")
        out += [f"  {p['file']}:{p['line']}  {p['what']}: {p['why']}." + (f" {p['fix']}" if p["fix"] else "") for p in a["not_read"]]
    return "\n".join(out).rstrip() + "\n"


_LAST: list = []


def answer(ask: dict) -> dict:
    """The worker's one question. The answer is kept in the worker's memory so that take() can make its file."""
    _LAST.clear()
    a = trace(ask.get("files") or [], ask.get("columns") or "", ask.get("dialect") or "auto", ask.get("same") or [], bool(ask.get("hide")))
    if a["ok"]:
        a["text"] = as_text(a)
        _LAST.append(a)
    return a


def take() -> str:
    """The last answer as an .xlsx file, in base64."""
    return base64.b64encode(as_xlsx(_LAST[0])).decode() if _LAST else ""


__all__ = ["answer", "as_text", "as_xlsx", "columns_given", "sheets", "take", "trace", "Local", "Read"]
