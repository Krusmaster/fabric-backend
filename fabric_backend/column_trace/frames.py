"""PySpark DataFrame chains, read from Python's syntax tree. No cell is run, imported or evaluated.

Read are the plain forms, one top-level statement at a time: a table read by a written-out name, select, withColumn,
withColumnRenamed, drop, filter, join, groupBy with agg, union, SQL in spark.sql("..."), and a write to a written-out name.
A column expression becomes the same tree as in SQL and goes through the same rules (engine.column). Whatever is not one of
the forms is "not read: <reason>", and a variable that comes out of it is not certain from there on."""
from __future__ import annotations

import ast
import re

from .engine import Branch, Env, Local, Opaque, Out, Read, Scope, Source, Src, Star, Statement, norm
from .read import Piece, one_line

# which arguments of a function name a column when they are plain text; the others are formats, numbers and the like
_ALL = {"sum", "avg", "mean", "min", "max", "count", "countDistinct", "count_distinct", "sumDistinct", "sum_distinct", "collect_list", "collect_set", "coalesce", "concat", "greatest", "least",
        "upper", "lower", "trim", "ltrim", "rtrim", "length", "abs", "year", "month", "dayofmonth", "dayofweek", "dayofyear", "weekofyear", "quarter", "hour", "minute", "second", "datediff",
        "months_between", "floor", "ceil", "isnull", "isnan", "nanvl", "md5", "sha1", "hash", "xxhash64", "struct", "array", "initcap", "last_day", "size", "stddev", "stddev_samp", "stddev_pop",
        "variance", "var_samp", "var_pop", "median", "sqrt", "exp", "reverse", "desc", "asc", "desc_nulls_last", "desc_nulls_first", "asc_nulls_last", "asc_nulls_first", "nvl", "ifnull", "nullif", "row_number",
        "rank", "dense_rank", "percent_rank", "cume_dist", "monotonically_increasing_id", "current_timestamp", "current_date", "input_file_name", "uuid", "explode", "explode_outer", "to_json", "max_by", "min_by",
        "array_distinct", "crc32", "bin", "hex", "signum", "col", "column"}
_FIRST = {"approx_count_distinct", "approxCountDistinct", "first", "last", "to_date", "to_timestamp", "date_format", "date_add", "date_sub", "add_months", "trunc", "round", "bround", "substring", "regexp_replace",
          "regexp_extract", "split", "lag", "lead", "sha2", "lpad", "rpad", "next_day", "from_json", "get_json_object", "instr", "from_unixtime", "unix_timestamp", "percentile_approx", "array_join",
          "array_contains", "sort_array", "from_utc_timestamp", "to_utc_timestamp", "translate", "substring_index", "element_at", "repeat", "conv", "format_number", "any_value", "log", "pow", "ntile"}
_REST = {"concat_ws", "date_trunc", "format_string"}                    # the first is a format, the rest are columns
_NO_NAMES = {"ntile"}
_AGG = {"sum", "avg", "mean", "min", "max", "count", "countDistinct", "count_distinct", "sumDistinct", "sum_distinct", "collect_list", "collect_set", "stddev", "stddev_samp", "stddev_pop", "variance",
        "var_samp", "var_pop", "median", "approx_count_distinct", "approxCountDistinct", "first", "last", "percentile_approx", "max_by", "min_by", "any_value"}
_SORT = {"desc", "asc", "desc_nulls_last", "desc_nulls_first", "asc_nulls_last", "asc_nulls_first"}
_METHODS = {"isNull", "isNotNull", "isin", "like", "rlike", "ilike", "contains", "startswith", "endswith", "between", "substr", "eqNullSafe", "isNaN", "bitwiseAND", "bitwiseOR"} | _SORT
_SAME = {"cache", "persist", "unpersist", "repartition", "repartitionByRange", "coalesce", "hint", "checkpoint", "localCheckpoint", "orderBy", "sort", "sortWithinPartitions", "withWatermark"}
_LOOKS = {"show", "display", "printSchema", "count", "explain", "collect", "take", "head", "first", "toPandas", "describe", "summary", "isEmpty", "createOrReplaceTempView"}
_WRITES = {"saveAsTable", "insertInto", "createOrReplaceTempView", "createTempView", "createOrReplaceGlobalTempView", "createGlobalTempView", "writeTo", "synapsesql", "toTable"}
_DATA = _WRITES | {"sql", "table", "save", "forName", "forPath", "load", "merge", "executeInsert", "executeUpdate"}


class NotRead(Exception):
    def __init__(self, why: str, node=None):
        super().__init__(why)
        self.why, self.node = why, node


class Frame:
    def __init__(self, rel, aliases=None, members=(), past=()):
        self.rel, self.aliases = rel, dict(aliases or {})
        self.members = tuple(members)                       # a join's two sides, until its columns are chosen
        self.past = {id(rel): rel, **{id(p): p for p in past}}      # what df.x may point back to
        self.twice: set = set()                             # sides of a join that come from one DataFrame


class Python:
    """What the names mean from one statement to the next in one notebook."""
    def __init__(self):
        self.modules: set[str] = set()
        self.functions: dict[str, str] = {}
        self.window: set[str] = set()
        self.consts: dict[str, object] = {}
        self.vars: dict[str, tuple] = {}


def statement(engine, st: Statement) -> None:
    """The first half: imports, written-out values and the names of what is written. The columns wait for build()."""
    unit = st.piece.unit
    py = engine.__dict__.setdefault("python", {}).setdefault(id(unit), Python())
    node = st.piece.call
    st.what = "PySpark"
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return _imports(py, node)
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        name, value = node.targets[0].id, _const(node.value, py.consts)
        if value is not None and not st.piece.conditional:
            py.consts[name] = value
            return None
        py.consts.pop(name, None)
        for held in (py.modules, py.window):
            held.discard(name)
        py.functions.pop(name, None)
        if name == "spark" and "SparkSession" in ast.dump(node.value):
            return None
        if st.piece.conditional and isinstance(node.value, ast.Constant):
            return None                                     # a parameter cell: a pipeline can put another value there
    consts = dict(py.consts)
    calls = [c for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)]
    if not isinstance(node, (ast.Assign, ast.Expr, ast.AnnAssign)):
        hits = [c for c in calls if c.func.attr in _DATA]
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                py.consts.pop(n.id, None)
        if hits:
            word_ = {ast.For: "a loop", ast.While: "a loop", ast.If: "an if", ast.FunctionDef: "a function", ast.Try: "a try", ast.With: "a with block", ast.ClassDef: "a class"}.get(type(node), "a compound statement")
            why = f"tables that are read or written inside {word_} are not read"
            _unread(engine, st, hits, consts, why)
        names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        for d in ast.walk(node):
            if isinstance(d, (ast.FunctionDef, ast.ClassDef)):
                py.modules.discard(d.name)
                py.functions.pop(d.name, None)
        if not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            st.later = lambda: py.vars.update({n: ("lost", "it is given a value inside a loop, an if or another block, which is not read") for n in names})
        return None
    value = node.value
    if value is None:
        return None
    sql = _spark_sql(value)
    if sql is not None:
        text = _const(sql, consts)
        if isinstance(text, str) and not re.match(r"\s*(?:--[^\n]*\n\s*)*(?:SELECT|WITH|FROM|VALUES|TABLE|SHOW|DESCRIBE|DESC|EXPLAIN)\b", text, re.I):
            for s in _sql_statements(engine, st, sql, text, new=True):
                engine._sql(s)
            return None
        if text is None:
            return _unread(engine, st, [value], consts, "its SQL is put together while the notebook runs")
    writes = [c for c in calls if c.func.attr in _WRITES or c.func.attr in ("save", "parquet", "csv", "json", "orc") and _has(c.func.value, "write")]
    target = None
    if len(writes) > 1:
        return _unread(engine, st, writes, consts, "more than one write in one statement is not read")
    if writes and isinstance(node, ast.Expr) and writes[0] is value:
        try:
            target = _target(engine, st, value, consts)
        except NotRead as e:
            return _unread(engine, st, writes, consts, e.why)
    elif writes:
        return _unread(engine, st, writes, consts, "the write is part of a larger expression")
    if any(c.func.attr in ("merge", "forName", "forPath") for c in calls) and "DeltaTable" in ast.dump(value):
        return _unread(engine, st, [c for c in calls if c.func.attr in ("merge", "forName", "forPath")], consts, "DeltaTable operations are not read")
    st.later = lambda: _build(engine, st, py, consts, node, target)
    return None


def _spark_sql(value):
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "sql" and isinstance(value.func.value, ast.Name) and len(value.args) == 1:
        return value.args[0]
    return None


def _has(node, attr: str) -> bool:
    return any(isinstance(n, ast.Attribute) and n.attr == attr for n in ast.walk(node))


def _imports(py: Python, node) -> None:
    for a in node.names:
        name = a.asname or a.name
        if isinstance(node, ast.Import):
            if a.name == "pyspark.sql.functions" and a.asname:
                py.modules.add(name)
        elif node.module == "pyspark.sql" and a.name == "functions":
            py.modules.add(name)
        elif node.module == "pyspark.sql.functions":
            for n in _ALL | _FIRST | _REST | {"lit", "when", "expr"} if a.name == "*" else [a.name]:
                py.functions[n if a.name == "*" else name] = n
        elif node.module in ("pyspark.sql", "pyspark.sql.window") and a.name == "Window":
            py.window.add(name)
        elif node.module == "pyspark.sql.window" and a.name == "*":
            py.window.add("Window")


def _const(node, consts):
    """Text or a number the code writes out, also through a variable set once above, or None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            got = _const(v.value, consts) if isinstance(v, ast.FormattedValue) and v.conversion == -1 and v.format_spec is None else v.value if isinstance(v, ast.Constant) else None
            if got is None:
                return None
            parts.append(str(got))
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        a, b = _const(node.left, consts), _const(node.right, consts)
        return a + b if isinstance(a, str) and isinstance(b, str) else None
    return None


def _names(text: str) -> list[str]:
    return [p[1:-1].replace("``", "`") if p.startswith("`") else p for p in re.findall(r"`(?:[^`]|``)+`|[^.`]+", text)]


def _object(engine, st, text: str, file: bool = False):
    if file:
        return engine.obj(["file: " + text], st.piece.unit)
    parts = _names(text)
    if not parts or any(not p.strip() for p in parts):
        raise NotRead("the table's name cannot be read")
    if len(parts) == 1 and st.use:
        parts = [*st.use, *parts]
    return engine.find(parts, "", st)


def _unread(engine, st, calls, consts, why: str) -> None:
    """The statement goes to "Not read", and every table it names as written is not certain from here on."""
    engine.files.problem(st.where, st.line, one_line(ast.unparse(calls[0].func).split("(")[0], "python")[:80] or "PySpark", why, "")
    for c in calls:
        name = _const(c.args[0], consts) if c.args else None
        if c.func.attr in _WRITES | {"forName"} and isinstance(name, str):
            view = "TempView" in c.func.attr
            try:
                obj = engine.obj(_names(name), st.piece.unit, "view" if view else "")
            except NotRead:
                continue
            v = engine.write(st, obj, view)
            obj.kind = obj.kind or ("temporary view" if view else "table")
            v.why = f"the statement in {st.where}, line {st.line}, writes to it and was not read"
    name = st.piece.call.targets[0].id if isinstance(st.piece.call, ast.Assign) and isinstance(st.piece.call.targets[0], ast.Name) else None
    if name:
        py = engine.python[id(st.piece.unit)]
        st.later = lambda: py.vars.__setitem__(name, ("lost", why))


def _target(engine, st, call, consts):
    """(version, how) of the table a write chain ends in: how is name, position or view."""
    attr = call.func.attr
    args = {k.arg: k.value for k in call.keywords}
    first = call.args[0] if call.args else args.get("name") or args.get("tableName") or args.get("path")
    name = _const(first, consts) if first is not None else None
    if not isinstance(name, str):
        raise NotRead("the name it writes to is put together while the notebook runs")
    if attr in ("createOrReplaceTempView", "createTempView"):
        obj = engine.obj([name], st.piece.unit, "view")
        obj.kind, st.what = "temporary view", attr
        return engine.write(st, obj, True), "name"
    if "GlobalTempView" in attr:
        obj = engine.obj(["global_temp", name], st.piece.unit)
        obj.kind, st.what = "temporary view", attr
        return engine.write(st, obj, True), "name"
    if attr in ("writeTo", "synapsesql", "toTable"):
        raise NotRead(f"{attr} is not read")
    mode = _const(args["mode"], consts) if "mode" in args else None
    partial = False
    at = call.func.value
    while isinstance(at, (ast.Call, ast.Attribute)):
        if isinstance(at, ast.Call) and isinstance(at.func, ast.Attribute):
            if at.func.attr == "mode" and mode is None:
                mode = _const(at.args[0], consts) if at.args else None
                if mode is None:
                    raise NotRead("its mode is put together while the notebook runs")
            if at.func.attr in ("option", "options") and "replacewhere" in ast.unparse(at).lower():
                partial = True
            if at.func.attr == "write":
                break
            at = at.func.value
        elif isinstance(at, ast.Attribute):
            if at.attr == "write":
                break
            at = at.value
        else:
            break
    else:
        raise NotRead("this form of write is not read")
    mode = str(mode or "error").lower()
    st.what = attr + (f", mode {mode}" if mode != "error" else "") if attr != "insertInto" else "insertInto"
    if attr == "insertInto":
        over = args.get("overwrite") or (call.args[1] if len(call.args) > 1 else None)
        full = isinstance(over, ast.Constant) and over.value is True or mode == "overwrite"
        obj = _object(engine, st, name)
        obj.kind = obj.kind or "table"
        return engine.write(st, obj, full), "position"
    obj = _object(engine, st, name, attr != "saveAsTable")
    obj.kind = obj.kind or ("table" if attr == "saveAsTable" else "file")
    return engine.write(st, obj, mode in ("overwrite", "error", "errorifexists") and not partial), "name"


def _sql_statements(engine, st, node, text: str, new: bool) -> list[Statement]:
    """The SQL in spark.sql("..."), as statements of their own that know their lines."""
    from sqlglot.errors import SqlglotError
    from .read import _tokens, word
    try:
        toks = [t for t in _tokens(text, "spark")]
    except (SqlglotError, RecursionError):
        raise NotRead("its SQL has a quote that is never closed") from None
    while toks and word(toks[-1]) == ";":
        toks.pop()
    if not toks:
        raise NotRead("its SQL is empty")
    piece = Piece(st.piece.unit, st.where, "spark", text, toks, st.piece.line0 + node.lineno - 1, st.piece.conditional)
    s = Statement(engine, piece, st.number, st.at)
    s.use = st.use
    if new:
        engine.statements.append(s)
        s.number = len(engine.statements)
    else:
        s.reads, s.conditions = st.reads, st.conditions
    return [s]


# ------------------------------------------------------------------------------------------------ the second half

def _build(engine, st, py: Python, consts, node, target) -> None:
    for other in engine.statements:                          # the variables come from the statements above in this notebook
        if other.at < st.at and other.piece.unit is st.piece.unit and other.piece.call is not None and other is not st:
            other.build()
    b = Builder(engine, st, py, consts)
    name = node.targets[0].id if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) else node.target.id if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) else None
    value = node.value
    try:
        if target is not None:
            version, how = target
            at = value.func.value
            while how != "view" and _has(at, "write"):
                at = at.func if isinstance(at, ast.Call) else at.value
            frame = b.frame(at)
            local = b.over(frame, version.obj.label)
            if how == "position":
                cols = engine.target_columns(version.obj, st)
                if cols is None:
                    version.unnamed = True
                    engine.files.problem(st.where, st.line, f"insertInto {version.obj.label}", "it goes by position, and the table's columns are not in the files", f"Add the columns of {version.obj.label} in their order.")
                else:
                    flat = local.flats()
                    if flat is not None and any(len(f) != len(cols) for f in flat):
                        raise NotRead(f"it gives {len(flat[0])} columns, and the table takes {len(cols)}")
                    local.names = cols
            version._nodes.append(local)
            for c in st.conditions:
                c["in"] = version.obj.label if c["in"] == "this DataFrame" else c["in"]
            return
        if name is None:
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr in _LOOKS or isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in ("display", "print"):
                return
            if any(isinstance(c, ast.Attribute) and c.attr in _DATA for c in ast.walk(value)):
                raise NotRead("this form is not read")
            return
        kind = b.kind(value)
        if kind == "frame":
            frame = b.frame(value)
            if any(frame.rel is m for m in b.made):
                frame.rel.label = f"{name} (DataFrame)"
            py.vars[name] = ("frame", frame)
            for c in st.conditions:
                c["in"] = f"{name} (DataFrame)" if c["in"] == "this DataFrame" else c["in"]
        elif kind:
            py.vars[name] = (kind, value, dict(consts))
        else:
            py.vars[name] = ("other", "")
    except NotRead as e:
        line = st.piece.line0 + getattr(e.node, "lineno", node.lineno)
        engine.files.problem(st.where, line, f"DataFrame {name}" if name else st.what, e.why, "")
        if target is not None:
            target[0].why = f"the statement in {st.where}, line {st.line}, writes to it and was not read"
        if name:
            py.vars[name] = ("frame", Frame(Opaque(st, f"{name} (DataFrame)", f"{name} was made in a way that is not read ({e.why})")))


class Builder:
    def __init__(self, engine, st, py: Python, consts):
        self.engine, self.st, self.py, self.consts = engine, st, py, consts
        self.anon = f"a DataFrame at line {st.line}"
        self.subs: list = []
        self.at, self.made = st.line, []
        self.env = Env(st)

    # ------------------------------------------------------------------ what kind of value
    def kind(self, node) -> str:
        """frame, column, window, or "" for anything that is no part of a DataFrame chain."""
        root = node
        while isinstance(root, (ast.Call, ast.Attribute, ast.Subscript)):
            root = root.func if isinstance(root, ast.Call) else root.value
        if isinstance(root, ast.Name):
            if root.id == "spark":
                return "frame"
            if root.id in self.py.window:
                return "window"
            if root.id in self.py.modules or root.id in self.py.functions:
                return "column"
            var = self.py.vars.get(root.id)
            if var and var[0] in ("frame", "lost"):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("count", "collect", "toPandas", "head", "take", "first", "isEmpty") and not self._grouped(node):
                    return ""
                return "frame" if isinstance(node, (ast.Call, ast.Name)) else "column" if isinstance(node, ast.Subscript) else ""
            if var:
                return var[0] if var[0] != "other" else "frame" if self._uses_frame(node) else ""
        if isinstance(node, (ast.BinOp, ast.Compare, ast.UnaryOp, ast.BoolOp)):
            return "column" if any(self.kind(c) == "column" for c in ast.iter_child_nodes(node) if isinstance(c, ast.expr)) else ""
        return "frame" if self._uses_frame(node) else ""

    def _uses_frame(self, node) -> bool:
        """An unknown function or method that is given a DataFrame may give one back."""
        return isinstance(node, ast.Call) and any(isinstance(n, ast.Name) and self.py.vars.get(n.id, ("",))[0] in ("frame", "lost") for n in ast.walk(node))

    @staticmethod
    def _grouped(node) -> bool:
        at = node.func.value
        return isinstance(at, ast.Call) and isinstance(at.func, ast.Attribute) and at.func.attr in ("groupBy", "groupby")

    # ------------------------------------------------------------------ frames
    def over(self, frame: Frame, label: str) -> Local:
        """Every column of a frame as it is, under a new name: a step that nobody needs to see (Star.through)."""
        star = Star([frame.rel])
        star.through = True
        return self.local([star], label)

    def local(self, items, label: str = "") -> Local:
        out = Local(label or f"the DataFrame at line {self.at}", self.st)
        self.made.append(out)
        b = Branch(self.st, self.st.line)
        b.items = list(items)
        out.branches.append(b)
        return out

    def pass_star(self, frame: Frame, **k) -> Star:
        s = Star([frame.rel], **k)
        s.through = True
        return s

    def text(self, node) -> str:
        got = ast.get_source_segment(self.st.piece.text, node) or ast.unparse(node)
        return " ".join(re.sub(r"(?m)#.*$", "", got).split()) if "#" in got and "'" not in got and '"' not in got else " ".join(got.split())

    def string(self, node, what: str) -> str:
        v = _const(node, self.consts)
        if not isinstance(v, str):
            raise NotRead(f"{what} is put together while the notebook runs", node)
        return v

    def strings(self, args, what: str) -> list[str]:
        items = args[0].elts if len(args) == 1 and isinstance(args[0], (ast.List, ast.Tuple)) else args
        return [self.string(a, what) for a in items]

    def frame(self, node) -> Frame:
        chain = []
        at = node
        while isinstance(at, (ast.Call, ast.Attribute)):
            if isinstance(at, ast.Call) and isinstance(at.func, ast.Attribute):
                chain.append((at.func.attr, at))
                at = at.func.value
            elif isinstance(at, ast.Attribute):
                chain.append((at.attr, None))
                at = at.value
            else:
                raise NotRead(f"what {self.text(at.func)}() does to the DataFrame is not read", at)
        if not isinstance(at, ast.Name):
            raise NotRead("this form is not read", at)
        chain.reverse()
        if at.id == "spark" and at.id not in self.py.vars:
            f, chain = self.start(chain, node)
        else:
            var = self.py.vars.get(at.id)
            if var is None:
                raise NotRead(f"{at.id} is not made by a statement that was read", at)
            if var[0] == "lost":
                raise NotRead(f"{at.id}: {var[1]}", at)
            if var[0] != "frame":
                raise NotRead(f"{at.id} is not a DataFrame that was read", at)
            f = var[1]
        i = 0
        while i < len(chain):
            name, call = chain[i]
            if call is None:
                if name == "na" and i + 1 < len(chain):
                    i += 1
                    name, call = "na." + chain[i][0], chain[i][1]
                else:
                    raise NotRead(f".{name} is not read", node)
            if name in ("groupBy", "groupby", "agg"):
                then = chain[i + 1] if i + 1 < len(chain) and name != "agg" else ("agg", call)
                f = self.group(f, call if name != "agg" else None, then)
                i += 2 if name != "agg" else 1
                continue
            f = self.step(f, name, call)
            i += 1
        return f

    def start(self, chain, node) -> tuple[Frame, list]:
        for i, (name, call) in enumerate(chain):
            if name in ("table", "synapsesql") and call is not None and call.args:
                obj = _object(self.engine, self.st, self.string(call.args[0], "the table's name"))
                return Frame(self.engine.reading(obj, self.st, False)), chain[i + 1:]
            if name == "sql" and call is not None and call.args:
                if len(call.args) > 1 or call.keywords:
                    raise NotRead("spark.sql with parameters is not read", call)
                s = _sql_statements(self.engine, self.st, call.args[0], self.string(call.args[0], "its SQL"), new=False)[0]
                self.subs.append(s)
                return Frame(self.query(s)), chain[i + 1:]
            if name in ("load", "parquet", "csv", "json", "orc", "text") and call is not None and call.args:
                obj = _object(self.engine, self.st, self.string(call.args[0], "the file's path"), True)
                obj.kind = "file"
                return Frame(self.engine.reading(obj, self.st, False)), chain[i + 1:]
            if name not in ("read", "format", "option", "options", "schema"):
                break
        raise NotRead(f"spark.{'.'.join(n for n, _c in chain[:2])} is not read", node)

    def query(self, s) -> Local:
        from sqlglot import exp
        from sqlglot.errors import SqlglotError
        from .engine import _parser, _too_deep
        why = _too_deep(s.piece.tokens)
        if why:
            raise NotRead(f"its SQL is not read: {why}")
        try:
            tree = _parser("spark").parse(s.piece.tokens, s.piece.text)[0]
        except SqlglotError:
            raise NotRead("its SQL is not understood by the parser") from None
        if not isinstance(tree, exp.Query):
            raise NotRead("its SQL is not a query")
        for c in tree.find_all(exp.Column):
            self.engine.spelling.setdefault(norm(c.name), c.name)
        made = self.engine.query(tree, Env(s), None, self.anon, None)
        self.made.append(made)
        return made

    def scope(self, f: Frame) -> Scope:
        s = Scope()
        s.sources.append(Source("", [], f.rel, f.rel.label))
        s.sources += [Source(a, [], r, a, shown=False) for a, r in f.aliases.items()]
        return s

    def out(self, f: Frame, node, name: str | None = None) -> Out:
        """One column expression as an Out, through the same rules as SQL."""
        scope = self.scope(f)
        tree, given = self.tree(node, f, scope, True)
        o = self.engine.column(tree, scope, self.env, name or given)
        o.text, o.line = self.text(node), self.st.piece.line0 + node.lineno
        return o

    def items(self, f: Frame, args) -> list:
        if len(args) == 1 and isinstance(args[0], (ast.List, ast.Tuple)):
            args = args[0].elts
        out = []
        for a in args:
            text = _const(a, self.consts) if not isinstance(a, ast.Name) or a.id in self.consts else None
            if isinstance(text, str) and text.endswith("*"):
                if text == "*":
                    out.append(self.pass_star(f))
                    continue
                rel = f.aliases.get(norm(text[:-2]))
                if rel is None:
                    raise NotRead(f"no DataFrame is called {text[:-2]} here", a)
                out.append(Star([rel], text=text))
                continue
            if isinstance(a, (ast.Starred, ast.ListComp, ast.GeneratorExp)):
                raise NotRead("a list of columns that is built while the notebook runs is not read", a)
            if isinstance(a, ast.Subscript) and isinstance(a.slice, ast.Constant) and a.slice.value == "*":
                raise NotRead("this form of * is not read", a)
            out.append(self.out(f, a))
        return out

    def step(self, f: Frame, name: str, call) -> Frame:
        args, kw = call.args, {k.arg: k.value for k in call.keywords}
        at = self.at = self.st.piece.line0 + _line(call)
        keep = lambda rel, members=(): Frame(rel, f.aliases, members, f.past.values())                       # noqa: E731
        cond = lambda kind, text: self.st.conditions.append({"in": "this DataFrame", "type": kind, "with": "", "text": text, "line": at})          # noqa: E731
        if name in _SAME:
            return f
        if name in ("filter", "where"):
            v = _const(args[0], self.consts) if args else None
            cond("WHERE", v if isinstance(v, str) else self.text(args[0] if args else kw["condition"]))
            return f
        if name in ("distinct", "dropDuplicates", "drop_duplicates", "limit"):
            cond("DISTINCT" if name == "distinct" else "TOP or LIMIT" if name == "limit" else "DISTINCT", ", ".join(self.text(a) for a in args) or "each row once")
            return f
        if name in ("dropna", "na.drop"):
            cond("WHERE", "rows with an empty value are dropped" + (": " + ", ".join(self.text(a) for a in [*args, *kw.values()]) if args or kw else ""))
            return f
        if name == "alias":
            return Frame(f.rel, {norm(self.string(args[0], "the alias")): f.rel}, f.members, f.past.values())
        if name == "select":
            items = self.items(f, args)
            new = self.local(items)
            return Frame(new, _side(f, items, new, self.st), (), f.past.values())
        if name == "selectExpr":
            from sqlglot import exp
            items = []
            for text, node in zip(self.strings(args, "its text"), args[0].elts if len(args) == 1 and isinstance(args[0], ast.List) else args):
                s = _sql_statements(self.engine, self.st, node, "SELECT " + text, new=False)[0]
                self.subs.append(s)
                tree = self.parse(s)
                b = Branch(s, s.line)
                scope = self.scope(f)
                for e in tree.expressions if isinstance(tree, exp.Select) else []:
                    self.engine.project(e, b, scope, Env(s))
                items += b.items
            return Frame(self.local(items), {}, (), f.past.values())
        if name in ("withColumn", "withColumns"):
            if name == "withColumn":
                pairs = [(self.string(args[0], "the column's name"), args[1])]
            elif args and isinstance(args[0], ast.Dict) and all(k is not None for k in args[0].keys):
                pairs = [(self.string(k, "the column's name"), v) for k, v in zip(args[0].keys, args[0].values)]
            else:
                raise NotRead("withColumns without a written-out dictionary is not read", call)
            instead, more = {}, []
            for n, e in pairs:
                o = self.out(f, e, n)
                if f.rel.has(norm(n)) is True:
                    instead[norm(n)] = o
                else:
                    more.append(o)
            return keep(self.local([self.pass_star(f, instead=instead, without={norm(o.name) for o in more}), *more]))
        if name == "withColumnRenamed":
            a, b = self.string(args[0], "the column's name"), self.string(args[1], "the column's name")
            has = f.rel.has(norm(a))
            if has is False:
                return f
            o = Out(b, "column", self.text(call)[self.text(call).rfind("withColumnRenamed"):], [Src(f.rel, a)], st=self.st, line=at)
            return keep(self.local([self.pass_star(f, instead={norm(a): o})] if has else [self.pass_star(f, without={norm(a), norm(b)}), o]))
        if name == "drop":
            without, skip = set(), set()
            for a in args:
                v = _const(a, self.consts)
                if isinstance(v, str):
                    without.add(norm(v))
                    continue
                rel, col = self.direct(a, f)
                sides = [m for m in f.members if m is rel]
                if not sides:
                    raise NotRead("drop of a column of another DataFrame is read only straight after the join", a)
                skip.add((id(rel), norm(col)))
            if skip:
                old = next(i for i in f.rel.branches[0].items if isinstance(i, Star))
                s = Star(old.rels, old.using, {*old.without, *without}, old.instead)
                s.through, s.skip = True, {*old.skip, *skip}
                return keep(self.local([s]), f.members)
            return keep(self.local([self.pass_star(f, without=without)]))
        if name in ("fillna", "na.fill"):
            v = args[0] if args else kw.get("value")
            sub = kw.get("subset") or (args[1] if len(args) > 1 else None)
            if isinstance(v, ast.Dict):
                cols = [self.string(k, "the column's name") for k in v.keys]
            elif sub is not None:
                cols = self.strings([sub], "the column's name")
            else:
                raise NotRead("fillna without a list of columns depends on the columns' types, and is not read", call)
            instead, more = {}, []
            for c in cols:
                o = Out(c, "calculated", self.text(call)[self.text(call).rfind("fill"):], [Src(f.rel, c)], notes=["empty values are filled in"], st=self.st, line=at)
                (more.append(o) if f.rel.has(norm(c)) is not True else instead.update({norm(c): o}))
            return keep(self.local([self.pass_star(f, instead=instead, without={norm(o.name) for o in more}), *more]))
        if name in ("join", "crossJoin"):
            return self.join(f, args, kw, call)
        if name in ("union", "unionAll", "unionByName"):
            g = self.other(args[0])
            if name == "unionByName":
                if kw or len(args) > 1:
                    raise NotRead("unionByName with missing columns allowed is not read", call)
                rel = ByName(self.anon, self.st, [f.rel, g.rel])
            else:
                rel = self.local([self.pass_star(f)])
                b = Branch(self.st, at)
                b.items = [self.pass_star(g)]
                rel.branches.append(b)
            return Frame(rel, {}, (), [*f.past.values()])
        if name == "toDF":
            rel = self.local([self.pass_star(f)])
            rel.names = self.strings(args, "the column's name")
            return Frame(rel, {}, (), f.past.values())
        raise NotRead(f".{name}() is not read", call)

    def parse(self, s):
        from sqlglot.errors import SqlglotError
        from .engine import _parser
        try:
            return _parser("spark").parse(s.piece.tokens, s.piece.text)[0]
        except SqlglotError:
            raise NotRead("its SQL is not understood by the parser") from None

    def other(self, node) -> Frame:
        g = self.frame(node)
        return g

    def join(self, f: Frame, args, kw, call) -> Frame:
        g = self.other(args[0] if args else kw["other"])
        on = args[1] if len(args) > 1 else kw.get("on")
        how_node = args[2] if len(args) > 2 else kw.get("how")
        how = (self.string(how_node, "the kind of join") if how_node is not None else "inner").lower().replace("_", "")
        if g.rel is f.rel:                                   # the same DataFrame twice: each side needs its own columns
            g = Frame(self.over(g, g.rel.label), {a: r for a, r in g.aliases.items()}, (), g.past.values())
        using, text = [], ""
        shown = not how.replace("left", "").startswith(("semi", "anti"))
        if on is not None:
            lit = on.elts if isinstance(on, (ast.List, ast.Tuple)) else [on]
            names = [_const(x, self.consts) for x in lit]
            if all(isinstance(n, str) for n in names):
                text = "USING (" + ", ".join(names) + ")"
                for n in names:
                    pick = [g.rel] if how.startswith("right") else [f.rel, g.rel] if how in ("outer", "full", "fullouter") else [f.rel]
                    using.append((n, pick))
            else:
                text = self.text(on)
        self.st.conditions.append({"in": "this DataFrame", "type": how.upper() + " JOIN" if how != "inner" else "JOIN", "with": g.rel.label, "text": text, "line": self.st.piece.line0 + call.lineno})
        rels = [f.rel, g.rel] if shown else [f.rel]
        star = Star(rels, using if shown else ())
        star.through = True
        out = Frame(self.local([star]), {**f.aliases, **(g.aliases if shown else {})}, rels, [*f.past.values(), *(g.past.values() if shown else [])])
        out.twice = f.twice | g.twice | ({k for k in f.past if k in g.past} if shown else set())
        return out

    def group(self, f: Frame, by, then) -> Frame:
        name, call = then
        self.at = self.st.piece.line0 + _line(call or by)
        items = self.items(f, by.args) if by is not None else []
        if by is not None and by.args:
            self.st.conditions.append({"in": "this DataFrame", "type": "GROUP BY", "with": "", "text": ", ".join(self.text(a) for a in by.args), "line": self.st.piece.line0 + by.lineno})
        if any(isinstance(i, Star) for i in items):
            raise NotRead("groupBy of * is not read", by)
        if call is None:
            raise NotRead("this form of groupBy is not read", by)
        line = self.st.piece.line0 + call.lineno
        if name == "count" and not call.args:
            items.append(Out("count", "aggregated", "count()", notes=["counts rows"], st=self.st, line=line))
        elif name in ("sum", "avg", "mean", "min", "max"):
            for c, node in zip(self.strings(call.args, "the column's name"), call.args[0].elts if len(call.args) == 1 and isinstance(call.args[0], ast.List) else call.args):
                o = self.out(f, node, f"{'avg' if name == 'mean' else name}({_names(c)[-1]})")
                o.kind, o.text = "aggregated", f"{name}({c})"
                items.append(o)
        elif name == "agg":
            args = call.args[0].elts if len(call.args) == 1 and isinstance(call.args[0], (ast.List, ast.Tuple)) else call.args
            if len(args) == 1 and isinstance(args[0], ast.Dict):
                for k, v in zip(args[0].keys, args[0].values):
                    c, fn = self.string(k, "the column's name"), self.string(v, "the function")
                    o = Out("", "", "", [], st=self.st, line=line) if c == "*" else self.out(f, k)
                    o.name, o.kind, o.text = f"{fn}({_names(c)[-1]})", "aggregated", f"{fn}({c})"
                    items.append(o)
            else:
                items += [i for i in self.items(f, args)]
        else:
            raise NotRead(f"groupBy with .{name}() is not read", call)
        new = self.local(items)
        return Frame(new, _side(f, items, new, self.st), (), f.past.values())

    # ------------------------------------------------------------------ column expressions
    def direct(self, node, f: Frame):
        """(relation, column) of df.x or df["x"]."""
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            var, col = node.value.id, node.attr
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            var, col = node.value.id, _const(node.slice, self.consts)
        else:
            raise NotRead("this form of column is not read", node)
        got = self.py.vars.get(var)
        if not got or got[0] != "frame" or not isinstance(col, str):
            raise NotRead(f"{var} is not a DataFrame that was read", node)
        rel = got[1].rel
        if id(rel) not in f.past:
            raise NotRead(f"{var}.{col} belongs to another DataFrame than the one here", node)
        if id(rel) in f.twice:
            raise NotRead(f"{var} is on both sides of a join, so which side {var}.{col} means is not certain", node)
        return rel, col

    def tree(self, node, f: Frame, scope: Scope, names: bool):
        """(the expression as an SQL tree, its name). `names`: whether plain text here is a column's name."""
        from sqlglot import exp
        call = lambda fn, xs: exp.Anonymous(this=fn, expressions=xs)                             # noqa: E731
        sub = lambda n, as_name=False: self.tree(n, f, scope, as_name)[0]                               # noqa: E731
        lit = lambda v: exp.Literal.string(str(v))                                              # noqa: E731
        value = _const(node, self.consts) if not isinstance(node, ast.BinOp) else None
        if value is not None:
            if not isinstance(value, str) or not names:
                return lit(value), None
            if value == "*":
                return exp.Star(), None
            parts = _names(value)
            return self.named(parts), parts[-1]
        if isinstance(node, ast.Constant):
            return exp.Null() if node.value is None else exp.Boolean(this=bool(node.value)), None
        if isinstance(node, ast.Name):
            var = self.py.vars.get(node.id)
            if var and var[0] == "column":
                before, self.consts = self.consts, var[2]
                try:
                    return self.tree(var[1], f, scope, names)
                finally:
                    self.consts = before
            raise NotRead(f"{node.id} is not a column that was read", node)
        if isinstance(node, (ast.List, ast.Tuple)):
            return call("list", [sub(x, names) for x in node.elts]), None
        if isinstance(node, ast.BinOp):
            return call(type(node.op).__name__, [sub(node.left), sub(node.right)]), None
        if isinstance(node, ast.UnaryOp):
            inner = sub(node.operand)
            return exp.Neg(this=inner) if isinstance(node.op, ast.USub) else call("not", [inner]), None
        if isinstance(node, ast.BoolOp):
            raise NotRead("and/or between columns is not PySpark", node)
        if isinstance(node, ast.Compare):
            return call("compare", [sub(node.left), *(sub(c) for c in node.comparators)]), None
        if isinstance(node, (ast.Attribute, ast.Subscript)):
            if isinstance(node.value, ast.Name) and self.py.vars.get(node.value.id, ("",))[0] == "frame":
                rel, col = self.direct(node, f)
                key = f"\0{len(scope.sources)}"
                scope.sources.append(Source(key, [], rel, rel.label, shown=False))
                return self.named([key, col]), col
            if isinstance(node, ast.Subscript):
                return exp.Dot(this=sub(node.value), expression=exp.to_identifier("field")), None
            raise NotRead("this form of column is not read", node)
        if not isinstance(node, ast.Call):
            raise NotRead("this form of column is not read", node)
        if any(isinstance(a, ast.Starred) for a in node.args):
            raise NotRead("a list of columns that is built while the notebook runs is not read", node)
        fn = self.function(node.func)
        if fn:
            return self.call(fn, node, f, scope, call, sub)
        if not isinstance(node.func, ast.Attribute):
            raise NotRead(f"{self.text(node.func)}() is not a function that is read", node)
        m, base = node.func.attr, node.func.value
        if m in ("alias", "name"):
            return self.tree(base, f, scope, names)[0], self.string(node.args[0], "the alias")
        if m in ("cast", "astype"):
            e, n = self.tree(base, f, scope, names)
            return exp.Cast(this=e, to=exp.DataType.build("text")), n
        if m == "over":
            part, order = self.window(node.args[0])
            return exp.Window(this=sub(base), partition_by=[sub(p, True) for p in part], order=exp.Order(expressions=[sub(o, True) for o in order]) if order else None), None
        if m in ("when", "otherwise"):
            case = self.tree(base, f, scope, names)[0]
            if not isinstance(case, exp.Case):
                raise NotRead("this form of when is not read", node)
            if m == "when":
                case.append("ifs", exp.If(this=sub(node.args[0]), true=sub(node.args[1])))
            else:
                case.set("default", sub(node.args[0]))
            return case, None
        if m in ("getField", "getItem"):
            return exp.Dot(this=sub(base), expression=exp.to_identifier("field")), None
        if m in _METHODS:
            return call(m, [sub(base), *(sub(a) for a in node.args)]), None
        raise NotRead(f".{m}() on a column is not read", node)

    def named(self, parts: list[str]):
        from sqlglot import exp
        ids = [exp.to_identifier(p, quoted=True) for p in parts]
        for p in parts:
            if not p.startswith("\0"):
                self.engine.spelling.setdefault(norm(p), p)
        if len(ids) == 1:
            return exp.Column(this=ids[0])
        if len(ids) == 2:
            return exp.Column(this=ids[1], table=ids[0])
        if len(ids) == 3:
            return exp.Column(this=ids[2], table=ids[1], db=ids[0])
        raise NotRead("a column name with more than three parts is not read")

    def function(self, node) -> str:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in self.py.modules:
            return node.attr
        if isinstance(node, ast.Name) and node.id not in self.py.vars:
            return self.py.functions.get(node.id, "")
        return ""

    def call(self, fn: str, node, f, scope, call, sub):
        from sqlglot import exp
        args = node.args
        if fn in ("col", "column"):
            parts = _names(self.string(args[0], "the column's name"))
            return (exp.Star(), None) if parts == ["*"] else (self.named(parts), parts[-1])
        if fn == "lit":
            v = _const(args[0], self.consts)
            if v is None and not isinstance(args[0], ast.Constant):
                if isinstance(args[0], ast.Name) or isinstance(args[0], (ast.Call, ast.Attribute, ast.BinOp, ast.JoinedStr)):
                    return exp.Parameter(this=exp.Var(this="python")), None
                raise NotRead("what lit() is given is not read", node)
            return exp.Literal.string(str(v)), None
        if fn == "expr":
            s = _sql_statements(self.engine, self.st, args[0], "SELECT " + self.string(args[0], "its SQL"), new=False)[0]
            tree = self.parse(s)
            if not isinstance(tree, exp.Select) or len(tree.expressions) != 1 or tree.args.get("from_"):
                raise NotRead("the SQL in expr() is not one expression", node)
            e = tree.expressions[0]
            return (e.this, e.alias) if isinstance(e, exp.Alias) else (e, e.name if isinstance(e, exp.Column) else None)
        if fn == "when":
            return exp.Case(ifs=[exp.If(this=sub(args[0]), true=sub(args[1]))]), None
        if fn not in _ALL and fn not in _FIRST and fn not in _REST:
            raise NotRead(f"the function {fn}() is not one of those that are read", node)
        if node.keywords and any(k.arg not in ("ignorenulls", "asc", "format", "rsd", "offset", "default", "scale") for k in node.keywords):
            raise NotRead(f"{fn}() with named arguments is not read", node)
        xs = []
        flat = args[0].elts if len(args) == 1 and isinstance(args[0], (ast.List, ast.Tuple)) else args
        for i, a in enumerate(flat):
            as_name = fn in _ALL or fn in _FIRST and fn not in _NO_NAMES and i == 0 or fn in _REST and i > 0
            xs.append(sub(a, as_name))
        name = None
        if fn in _AGG and len(flat) == 1:
            c = flat[0]
            c = _const(c, self.consts) or (self.string(c.args[0], "the column's name") if isinstance(c, ast.Call) and self.function(c.func) in ("col", "column") else None)
            name = f"{fn}({c if c == '*' else _names(c)[-1]})" if isinstance(c, str) and fn in ("sum", "avg", "min", "max", "count", "collect_list", "collect_set") else None
        return (exp.AnonymousAggFunc(this=fn, expressions=xs) if fn in _AGG else xs[0] if fn in _SORT and xs else call(fn, xs)), name

    def window(self, node) -> tuple[list, list]:
        if isinstance(node, ast.Name):
            var = self.py.vars.get(node.id)
            if var and var[0] == "window":
                return self.window(var[1])
            raise NotRead(f"the window {node.id} was not read", node)
        part, order = [], []
        at = node
        while isinstance(at, ast.Call) and isinstance(at.func, ast.Attribute):
            args = at.args[0].elts if len(at.args) == 1 and isinstance(at.args[0], (ast.List, ast.Tuple)) else at.args
            if at.func.attr == "partitionBy":
                part = list(args)
            elif at.func.attr == "orderBy":
                order = list(args)
            elif at.func.attr not in ("rowsBetween", "rangeBetween"):
                raise NotRead("this form of window is not read", node)
            at = at.func.value
        if isinstance(at, ast.Name) and at.id not in self.py.window:
            p, o = self.window(at)
            return part or p, order or o
        if not isinstance(at, ast.Name):
            raise NotRead("this form of window is not read", node)
        return part, order


def _line(call) -> int:
    """The line of the method's name, not of where the chain begins."""
    return getattr(call.func, "end_lineno", None) or call.lineno


def _side(frame: Frame, items: list, new: Local, st) -> dict:
    """The names given with alias() after a select or groupBy: each still means the columns that came from it."""
    if len(items) == 1 and isinstance(items[0], Star):
        return frame.aliases
    out = {}
    for a, rel in frame.aliases.items():
        if any(isinstance(i, Star) for i in items):
            out[a] = Opaque(st, a, f"which columns still belong to {a} after this select is not certain")
        else:
            out[a] = Side(new, new.label, {norm(i.name) for i in items if i.name and i.kind == "column" and len(i.srcs) == 1 and norm(i.srcs[0].col) == norm(i.name) and _root(i.srcs[0].rel, i.name) is _root(rel, i.name)})
    return out


def _root(rel, name):
    """The relation a passed-on column really stands in."""
    while isinstance(rel, (Local, Side)):
        got = rel.get(norm(name))
        if len(got) != 1 or got[0].kind != "column" or len(got[0].srcs) != 1 or norm(got[0].srcs[0].col) != norm(name):
            break
        rel = got[0].srcs[0].rel
    return rel


class Side:
    """The part of a DataFrame that still answers to one alias."""
    def __init__(self, new: Local, label: str, names: set):
        self.new, self.label, self.names = new, label, names

    def columns(self):
        return [c for c in self.new.columns() or [] if norm(c) in self.names]

    def has(self, n):
        return n in self.names

    def get(self, n):
        return self.new.get(n) if n in self.names else []

    def need(self):
        return ""


class ByName(Local):
    """unionByName: each column from both sides, by its name."""
    def __init__(self, label, st, rels):
        super().__init__(label, st)
        self.rels = rels

    def flats(self):
        return None

    def columns(self):
        return self.rels[0].columns() or self.rels[1].columns()

    def has(self, n):
        got = [r.has(n) for r in self.rels]
        return True if any(got) else None if None in got else False

    def get(self, n):
        return [Out(n, "column", "unionByName", [Src(r, n)], st=self.st, line=self.st.line) for r in self.rels]

    def need(self):
        return ""

    def implied(self):
        return []


__all__ = ["Read", "statement"]
