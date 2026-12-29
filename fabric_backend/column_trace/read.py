"""Files -> units -> statements, for engine.py. Text only: nothing is run.

A unit is what runs from top to bottom: an SQL file, one stored procedure, or a notebook. Inside it a table written twice
has an order; between units it has none (engine.py). T-SQL is seldom written with semicolons, so its statements are found
from the words that can only start one."""
from __future__ import annotations

import ast
import json
import re
from bisect import bisect_left
from dataclasses import dataclass, field
from functools import lru_cache

LIMIT = 4_000_000                       # characters in all files together
MAX_FILES = 400
DEPTH = 60                              # brackets inside each other in one statement; more is not read (a browser's stack is small)
CHAIN = 400                             # set operators, or terms of one + - AND OR chain, in one statement


class Secret(ValueError):
    """The text holds something that looks like a password, a key or a token: `what` and `line`, never the text."""
    def __init__(self, what: str, line: int):
        super().__init__(what)
        self.what, self.line = what, line


_Q = r"""N?["']"""
SECRETS = (
    ("a password in a connection string", re.compile(r"(?:^|[;\s\"'])(?:password|pwd)\s*=\s*[^\s\"';=]{2,}\s*;|;\s*(?:password|pwd)\s*=\s*[^\s\"';@]", re.I)),
    ("a connection string with a password", re.compile(r"\b[a-z][a-z0-9+.-]{1,30}://[^\s/:@\"']+:[^\s/@\"']+@", re.I)),
    ("a password or a key written out", re.compile(
        rf"\b[\w.]*(?:password|passwd|pwd|secret|api_?key|access_?key|account_?key|access_?token|auth_?token|client_?secret|sas_?token)[\w.]*[\"'\]]*\s*(?:=|:|,)\s*{_Q}[^\"'\s]{{4,}}[\"']", re.I)),
    ("a storage key or a shared access signature", re.compile(r"\bAccountKey\s*=|\bSharedAccess(?:Key|Signature)\s*=|[?&;]sig=[A-Za-z0-9%+/]{16,}", re.I)),
    ("a token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|\bBearer\s+[A-Za-z0-9._~+/-]{20,}")),
    ("an access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bdapi[0-9a-f]{32}\b|\bsk-[A-Za-z0-9_-]{20,}|\bxox[abp]-[A-Za-z0-9-]{10,}|\bsb_secret_[A-Za-z0-9_-]{4,}|\bAIza[A-Za-z0-9_-]{35}")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


def refuse_secrets(text: str) -> None:
    for what, rx in SECRETS:
        m = rx.search(text)
        if m:
            raise Secret(what, text.count("\n", 0, m.start() + len(m.group()) - len(m.group().lstrip())) + 1)


@dataclass
class Piece:
    """One statement: the tokens, and the text they point into. `line0` is what a token's line is counted from."""
    unit: "Unit"
    where: str                          # the file, and the cell in a notebook
    dialect: str
    text: str
    tokens: list
    line0: int
    conditional: bool = False
    call: object = None                 # frames.py: a Python statement instead of tokens

    @property
    def line(self) -> int:
        return self.line0 + (self.tokens[0].line if self.tokens else self.call.lineno)


@dataclass
class Unit:
    file: str
    label: str                          # the file, or "procedure x"
    pieces: list = field(default_factory=list)


@dataclass
class Read:
    """What came out of the files: units in order, what was not read, what was passed over."""
    units: list = field(default_factory=list)
    files: list = field(default_factory=list)
    problems: list = field(default_factory=list)      # {file, line, what, why, fix}
    _told: set = field(default_factory=set)

    def problem(self, file, line, what, why, fix=""):
        p = {"file": file, "line": line, "what": what, "why": why, "fix": fix}
        if (key := (file, line, what, why)) not in self._told:
            self._told.add(key)
            self.problems.append(p)


# ------------------------------------------------------------------------------------------------ text helpers

def scan(text: str, dialect: str):
    """(kind, start, end, closed) of each stretch: code, comment or quote. An open quote or comment runs to the end."""
    i, n, code = 0, len(text), 0
    spark = dialect == "spark"
    closers = {"'": "'", '"': '"', "`": "`", **({} if spark else {"[": "]"})}
    while i < n:
        c, kind, closed = text[i], "", True
        if c == "-" and text.startswith("--", i):
            j = text.find("\n", i)
            kind, j = "comment", n if j < 0 else j
        elif c == "/" and text.startswith("/*", i):
            kind, depth, j = "comment", 1, i + 2
            while depth:
                m = _COMMENT.search(text, j)
                if not m:
                    j, closed = n, False
                    break
                depth, j = depth + (1 if m.group() == "/*" and not spark else -1 if m.group() == "*/" else 0), m.end()
        elif c in closers:
            kind, end, j = "quote", closers[c], i + 1
            while True:
                if j >= n:
                    j, closed = n, False
                    break
                if spark and c != "`" and text[j] == "\\":
                    j += 2
                elif text[j] != end:
                    j += 1
                elif text.startswith(end * 2, j):
                    j += 2
                else:
                    j += 1
                    break
        if not kind:
            i += 1
            continue
        if code < i:
            yield "code", code, i, True
        yield kind, i, j, closed
        i = code = j
    if code < n:
        yield "code", code, n, True


_COMMENT = re.compile(r"/\*|\*/")


def mask(text: str, dialect: str) -> str:
    """The text with what stands inside comments and quotes blanked, same length and lines."""
    blank = lambda x: re.sub(r"[^\n]", " ", x)                                         # noqa: E731
    return "".join(text[a:b] if kind == "code" else blank(text[a:b]) if kind == "comment" or b - a < 2 else text[a] + blank(text[a + 1:b - 1]) + text[b - 1]
                   for kind, a, b, _closed in scan(text, dialect))


@lru_cache(maxsize=16)
def _breaks(text: str) -> list[int]:
    return [m.start() for m in re.finditer("\n", text)]


def line_at(text: str, at: int) -> int:
    """How many line breaks stand before a place in a text."""
    return bisect_left(_breaks(text), at)


def one_line(text: str, dialect: str) -> str:
    """Code as one line, without its comments; what stands inside quotes keeps its spaces."""
    out = "".join(" " if kind == "comment" else text[a:b] if kind == "quote" else re.sub(r"\s+", " ", text[a:b]) for kind, a, b, _closed in scan(text, dialect))
    return out.strip()


_TSQL = re.compile(r"\[[^\]\n]+\]|^\s*GO\s*$|(?<![\w@])[@#]\w+|\bdbo\s*\.|\bTOP\s*\(?\s*\d|\b(?:GETDATE|ISNULL|CHARINDEX|DATEADD|LEN|IIF|TRY_CONVERT|SYSUTCDATETIME|OBJECT_ID)\s*\(|"
                   r"\b(?:CROSS|OUTER)\s+APPLY\b|\bNVARCHAR\b|\bNOCOUNT\b|\bWITH\s*\(\s*NOLOCK|\bCREATE\s+OR\s+ALTER\b|\bPROC(?:EDURE)?\b", re.I | re.M)
_SPARK = re.compile(r"`|\bUSING\s+(?:DELTA|PARQUET|CSV|JSON)\b|\bTBLPROPERTIES\b|\bLATERAL\s+VIEW\b|\bINSERT\s+OVERWRITE\b|\bCREATE\s+OR\s+REPLACE\b|\bTEMP(?:ORARY)?\s+VIEW\b|"
                    r"\b(?:NVL|TO_DATE|COLLECT_LIST|COLLECT_SET|EXPLODE|DATE_FORMAT|CURRENT_DATE)\s*\(|\bPARTITIONED\s+BY\b|\bAS\s+STRING\s*\)|->", re.I)


def guess_dialect(text: str) -> tuple[str, bool]:
    """(dialect, sure): by words only one of the two has. T-SQL when nothing tells."""
    m = mask(text, "tsql")                                  # [name] keeps its brackets, so names are still seen
    t, s = len(_TSQL.findall(re.sub(r"\[ *\]", "[x]", m))), len(_SPARK.findall(m))
    return ("spark", True) if s > t else ("tsql", t > s)


# ------------------------------------------------------------------------------------------------ statements

STARTERS = {"SELECT", "INSERT", "UPDATE", "DELETE", "MERGE", "CREATE", "ALTER", "DROP", "TRUNCATE", "DECLARE", "SET", "EXEC", "EXECUTE", "IF", "WHILE", "BEGIN",
            "END", "ELSE", "PRINT", "RETURN", "USE", "WITH", "COMMIT", "ROLLBACK", "RAISERROR", "THROW", "GRANT", "REVOKE", "DENY", "OPEN", "CLOSE", "FETCH",
            "DEALLOCATE", "BREAK", "CONTINUE", "GOTO", "WAITFOR", "DBCC", "COPY", "BULK", "SAVE", "RECONFIGURE", "CHECKPOINT"}
_MORE = {",", ".", "=", "+", "-", "*", "/", "(", "<", ">", "<>", "!=", ">=", "<=", "AS", "BY", "ON", "AND", "OR", "NOT", "IN", "LIKE", "FROM", "JOIN", "INTO", "WHERE", "IS"}
_QUOTED = {"STRING", "IDENTIFIER", "NATIONAL_STRING", "RAW_STRING", "UNICODE_STRING", "HEREDOC_STRING"}


def word(tok) -> str:
    """The token as an upper-case word; a quoted name or a string is never one."""
    return "\0" if tok.token_type.name in _QUOTED else tok.text.upper()


def _ends(words: list[str], i: int, head: str, state: dict) -> bool:
    """Whether words[i] starts the next T-SQL statement, given the statement that began with `head`."""
    w, prev = words[i], words[i - 1]
    nxt = words[i + 1] if i + 1 < len(words) else ""
    if w not in STARTERS:
        return False
    if w == "SELECT":
        if state["select"] or prev == "AS" or head == "MERGE":
            state["select"] = False
            return False
        return prev not in ("UNION", "ALL", "EXCEPT", "INTERSECT")
    if w == "WITH" and prev == "AS":                        # CREATE VIEW x AS WITH y AS (...) SELECT
        state["select"] = True
        return False
    if prev in _MORE and not (head == "SET" and prev == "ON"):         # SET NOCOUNT ON, then the next statement
        return False
    if w in ("INSERT", "UPDATE", "DELETE", "MERGE"):
        if prev in ("THEN", "FOR", "AFTER", "BEFORE", "OF"):
            return False
        if head == "WITH" and not state["main"]:
            state.update(main=True, select=w == "INSERT", set=w == "UPDATE")
            return False
        return True
    if w == "SET":
        if state["set"]:
            state["set"] = False
            return False
        return not (prev == "UPDATE" or head == "ALTER")
    if w == "WITH":
        after = words[i + 2] if i + 2 < len(words) else ""
        return nxt != "(" and not state["select"] and after in ("AS", "(")
    if w in ("DROP", "ALTER"):
        return not (head == "ALTER" and nxt in ("COLUMN", "CONSTRAINT"))
    if w == "IF":
        return not (head in ("DROP", "CREATE", "ALTER", "TRUNCATE") and nxt in ("EXISTS", "NOT"))
    if w in ("EXEC", "EXECUTE"):
        if state["select"] and head == "INSERT":
            state["select"] = False
            return False
        return prev != "WITH"
    if w == "FETCH":
        return prev not in ("ROWS", "ROW")
    return True


def _statement(words: list[str], i: int) -> int:
    """The index after the T-SQL statement that starts at i."""
    head, depth, case = words[i], 0, 0
    state = {"select": head in ("INSERT", "WITH"), "set": head == "UPDATE", "main": False}
    j = i + 1
    while j < len(words):
        w = words[j]
        if w == ";" and depth <= 0:
            return j
        if w == "(":
            depth += 1
        elif w == ")":
            depth -= 1
        elif w == "CASE":
            case += 1
        elif w == "END" and case:
            case -= 1
        elif w == "VALUES" and depth <= 0:
            state["select"] = False
        elif depth <= 0 and not case and _ends(words, j, head, state):
            return j
        if head == "WITH" and w == "SELECT" and depth <= 0:
            state["main"] = True
        j += 1
    return j


def _tokens(text: str, dialect: str) -> list:
    from sqlglot.dialects.dialect import Dialect
    return Dialect.get_or_raise(dialect).tokenize(text)


def _batch(out: Read, unit: Unit, where: str, text: str, line0: int, dialect: str) -> None:
    """One T-SQL batch (between two GO), or a whole Spark SQL text, into `unit`; a procedure becomes a unit of its own."""
    from sqlglot.errors import SqlglotError
    if not text.strip():
        return
    try:
        toks = _tokens(text, dialect)
    except (SqlglotError, RecursionError):
        at = next((a for _kind, a, _b, closed in scan(text, dialect) if not closed), 0)
        line = line0 + 1 + line_at(text, at)
        out.problem(where, line, "The text from about here", "a quote or a comment is opened and never closed, so where the statements end is not known"
                    + ("; nothing between the GO lines around it was read" if dialect == "tsql" else "; nothing in this part was read"), "Close the quote, or put GO on a line of its own after the faulty statement.")
        return
    words = [word(t) for t in toks]
    if dialect == "spark":
        i = 0
        for j in range(len(words) + 1):
            if j == len(words) or words[j] == ";":
                if j > i:
                    unit.pieces.append(Piece(unit, where, dialect, text, toks[i:j], line0))
                i = j + 1
        return
    i, pending, blocks = 0, False, []            # blocks: whether each open BEGIN is conditional
    while i < len(words):
        w, nxt = words[i], words[i + 1] if i + 1 < len(words) else ""
        cond = pending or any(blocks)
        if w == ";":
            i += 1
            continue
        if w == "BEGIN" and nxt not in ("TRAN", "TRANSACTION"):
            blocks.append(pending or nxt == "CATCH")
            pending = False
            i += 2 if nxt in ("TRY", "CATCH") else 1
            continue
        if w == "END":
            if blocks:
                blocks.pop()
            i += 2 if nxt in ("TRY", "CATCH") else 1
            continue
        if w in ("IF", "WHILE"):
            depth, i = 0, i + 1
            while i < len(words) and not (depth == 0 and words[i] in STARTERS):
                depth += {"(": 1, ")": -1}.get(words[i], 0)
                i += 1
            pending = True
            continue
        if w == "ELSE":
            pending, i = True, i + 1
            continue
        if w in ("CREATE", "ALTER"):
            k = i + 1
            while k < len(words) and k < i + 4 and words[k] in ("OR", "ALTER", "REPLACE", "EXTERNAL"):
                k += 1
            kind = words[k] if k < len(words) else ""
            if kind in ("FUNCTION", "TRIGGER"):
                out.problem(where, line0 + toks[i].line, f"{kind.capitalize()} {_name_text(toks, k + 1)}", f"what a {kind.lower()} does inside is not read", "")
                return
            if kind in ("PROC", "PROCEDURE"):
                depth, a = 0, k + 1
                while a < len(words) and not (depth == 0 and words[a] == "AS" and a + 1 < len(words) and words[a + 1] in STARTERS | {";"}):
                    depth += {"(": 1, ")": -1}.get(words[a], 0)
                    a += 1
                if a >= len(words):
                    out.problem(where, line0 + toks[i].line, f"Procedure {_name_text(toks, k + 1)}", "where its statements begin was not found", "")
                    return
                unit = Unit(unit.file, f"procedure {_name_text(toks, k + 1)}")
                out.units.append(unit)
                i, pending, blocks = a + 1, False, []
                continue
        j = _statement(words, i)
        unit.pieces.append(Piece(unit, where, dialect, text, toks[i:j], line0, cond))
        pending = False
        i = max(j, i + 1)


def _name_text(toks: list, i: int) -> str:
    out = []
    while i < len(toks) and (toks[i].text == "." or not out or out[-1] == "."):
        out.append(toks[i].text)
        i += 1
    return "".join(out)


_GO = re.compile(r"^[ \t]*GO(?:[ \t]+\d+)?[ \t]*;?[ \t]*$", re.I | re.M)


def read_sql(out: Read, unit: Unit, where: str, text: str, line0: int, dialect: str) -> None:
    if dialect == "spark":
        return _batch(out, unit, where, text, line0, dialect)
    m, at = mask(text, dialect), 0
    for g in [*_GO.finditer(m), None]:
        end = g.start() if g else len(text)
        _batch(out, unit, where, text[at:end], line0 + line_at(text, at), dialect)
        at = g.end() if g else end


# ------------------------------------------------------------------------------------------------ notebooks

@dataclass
class Cell:
    language: str                       # python, spark, tsql, or another language's name
    text: str
    line: int                           # the line before its first one: in the file, or 0 when lines are counted in the cell
    number: int = 0
    magic: bool = False
    parameters: bool = False            # a pipeline can put other values in this cell


_MAGIC = {"sql": "spark", "sparksql": "spark", "tsql": "tsql", "pyspark": "python", "python": "python", "spark": "scala", "sparkr": "R", "csharp": "C#",
          "configure": "", "sh": "shell", "bash": "shell", "html": "HTML", "md": "", "markdown": "", "run": "", "pip": "", "lakehouse": "", "time": None, "timeit": None, "capture": None}
_LANGUAGES = {"python": "python", "pyspark": "python", "synapse_pyspark": "python", "sparksql": "spark", "sql": "spark", "tsql": "tsql", "t-sql": "tsql",
              "scala": "scala", "synapse_spark": "scala", "r": "R", "sparkr": "R", "synapse_sparkr": "R"}


def _cell(text: str, line: int, default: str) -> Cell:
    """A cell with its language, from a %% line at its top or the notebook's own language."""
    lines = text.split("\n")
    for k, ln in enumerate(lines):
        if not ln.strip():
            continue
        m = re.match(r"\s*%%?(\w+)", ln)
        if m and (ln.lstrip().startswith("%%") or m.group(1).lower() == "sql"):
            lang = _MAGIC.get(m.group(1).lower(), m.group(1))
            if lang is None:
                return _cell("\n".join(lines[k + 1:]), line + k + 1, default)
            one = re.sub(r"^\s*%sql\b", "", ln) if not ln.lstrip().startswith("%%") else ""
            return Cell(lang, "\n".join([one, *lines[k + 1:]]), line + k)
        break
    return Cell(default, text, line)


def _ipynb(out: Read, name: str, text: str) -> list[Cell] | None:
    try:
        doc = json.loads(text)
        cells = doc["cells"] if "cells" in doc else [c for w in doc["worksheets"] for c in w["cells"]]
        assert isinstance(cells, list)
    except (ValueError, KeyError, TypeError, AssertionError, RecursionError):
        out.problem(name, 1, "The notebook", "the file is not a complete notebook: its JSON cannot be read", "Download the notebook again, or paste its cells.")
        return None
    meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
    ms = lambda m: (m.get("microsoft") if isinstance(m.get("microsoft"), dict) else {}).get("language")              # noqa: E731
    kernel = meta.get("kernelspec") if isinstance(meta.get("kernelspec"), dict) else {}
    info = meta.get("language_info") if isinstance(meta.get("language_info"), dict) else {}
    default = next((_LANGUAGES[str(x).lower()] for x in (ms(meta), kernel.get("name"), kernel.get("language"), info.get("name")) if str(x).lower() in _LANGUAGES), "python")
    got = []
    for n, c in enumerate(cells, 1):
        if not isinstance(c, dict) or c.get("cell_type") != "code":
            continue
        src = c.get("source") or c.get("input") or ""
        src = "".join(x for x in src if isinstance(x, str)) if isinstance(src, list) else str(src)
        own = c.get("metadata") if isinstance(c.get("metadata"), dict) else {}
        lang = _LANGUAGES.get(str(ms(own)).lower(), default)
        cell = _cell(src.replace("\r\n", "\n"), 0, lang)
        cell.number = n
        cell.parameters = "parameters" in (own.get("tags") if isinstance(own.get("tags"), list) else [])
        got.append(cell)
    return got


def _git(name: str, text: str) -> list[Cell]:
    """Fabric's Git format: notebook-content.py (or .sql), with `# CELL`, `# METADATA` and `# MAGIC` lines."""
    c = "--" if re.match(r"\s*-- Fabric notebook source", text) else "#"
    lines = text.split("\n")
    head = re.compile(rf"^{re.escape(c)} (CELL|METADATA|MARKDOWN|PARAMETERS CELL) \*{{5,}}\s*$")
    parts, kind, start = [], "", 0
    for k, ln in enumerate([*lines, f"{c} CELL ********************"]):
        m = head.match(ln)
        if m:
            parts.append((kind, start, lines[start:k]))
            kind, start = m.group(1), k + 1
    default, got = "tsql" if c == "--" else "python", []
    for kind, start, body in parts:
        if kind == "METADATA":
            meta = "\n".join(re.sub(rf"^{re.escape(c)} META ?", "", x) for x in body if x.startswith(f"{c} META"))
            try:
                doc = json.loads(meta)
            except (ValueError, RecursionError):
                continue
            if not isinstance(doc, dict):
                continue
            if isinstance(doc.get("kernel_info"), dict):
                default = _LANGUAGES.get(str(doc["kernel_info"].get("name")).lower(), default)
            elif got and str(doc.get("language")).lower() in _LANGUAGES and not got[-1].magic:
                got[-1].language = _LANGUAGES[str(doc["language"]).lower()]
        elif kind in ("CELL", "PARAMETERS CELL"):
            magic = re.compile(rf"^{re.escape(c)} MAGIC ?")
            code = [x for x in body if x.strip()]
            if code and all(magic.match(x) for x in code):
                body = [magic.sub("", x) for x in body]
            cell = _cell("\n".join(body), start, default)
            cell.parameters = kind == "PARAMETERS CELL"
            cell.magic = bool(code) and bool(re.match(r"\s*%%?\w", code[0] if not magic.match(code[0]) else magic.sub("", code[0])))
            got.append(cell)
    return got


def read_files(files: list[dict], dialect: str = "auto") -> Read:
    """[{name, text}] -> Read. A file with a password or a key in it is not read at all; the others are."""
    out, total = Read(), 0
    names = set()
    for f in files:
        name, text = str(f.get("name") or "pasted.sql"), f.get("text")
        base, n = name, 2
        while name in names:
            name, n = f"{base} ({n})", n + 1
        names.add(name)
        info = {"name": name, "kind": "", "dialect": "", "sure": True}
        out.files.append(info)
        text = (text if isinstance(text, str) else "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        total += len(text)
        if len(out.files) > MAX_FILES or total > LIMIT:
            out.problem(name, 1, "The file", f"together the files are over what one run takes ({MAX_FILES} files, {LIMIT // 1_000_000} million characters)", "Open fewer files at a time.")
            continue
        if "\0" in text[:4000]:
            out.problem(name, 1, "The file", "it is not a text file in UTF-8", "Save it as UTF-8 and open it again.")
            continue
        try:
            refuse_secrets(text)
        except Secret as e:
            info["refused"] = True
            out.problem(name, e.line, "The whole file", f"this line looks like {e.what}, so nothing in the file was read. It has not left this browser, and it is not repeated here",
                        "Take the value out of the file and open it again.")
            continue
        low = name.lower().split(" (")[0]
        try:
            if low.endswith(".ipynb") or text.lstrip()[:1] == "{" and '"cells"' in text:
                info["kind"], cells = "notebook", _ipynb(out, name, text)
            elif re.match(r"\s*(?:#|--) Fabric notebook source", text) or re.search(r"^(?:#|--) CELL \*{5,}", text, re.M):
                info["kind"], cells = "notebook", _git(name, text)
            elif low.endswith(".py"):
                info["kind"], cells = "Python file", [Cell("python", text, 0)]
            else:
                info["kind"], cells = "SQL file", None
                d, sure = guess_dialect(text) if dialect == "auto" else (dialect, True)
                info.update(dialect=d, sure=sure)
                unit = Unit(name, name)
                out.units.append(unit)
                read_sql(out, unit, name, text, 0, d)
        except RecursionError:
            out.problem(name, 1, "The file", "it is nested too deeply to be read", "")
            continue
        if cells:
            _notebook(out, info, name, cells)
    return out


def _notebook(out: Read, info: dict, name: str, cells: list[Cell]) -> None:
    unit = Unit(name, name)
    out.units.append(unit)
    other: dict[str, int] = {}
    seen = []
    for c in cells:
        where = f"{name}, cell {c.number}" if c.number else name
        if not c.text.strip() or c.language == "":
            continue
        if c.language in ("spark", "tsql"):
            seen.append("T-SQL" if c.language == "tsql" else "Spark SQL")
            read_sql(out, unit, where, c.text, c.line, c.language)
        elif c.language == "python":
            seen.append("PySpark")
            # a line that is a command for the notebook, not Python, is blanked so the rest can be parsed
            text = re.sub(r"^([ \t]*)[%!].*$", r"\1pass", c.text, flags=re.M)
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError, MemoryError) as e:
                out.problem(where, c.line + (getattr(e, "lineno", None) or 1), "A Python cell", "it is not complete Python, so nothing in it was read", "")
                continue
            for node in tree.body:
                unit.pieces.append(Piece(unit, where, "python", text, [], c.line, c.parameters, call=node))
        else:
            other[c.language] = other.get(c.language, 0) + 1
            out.problem(where, c.line + 1, f"A cell in {c.language}", "only SQL and Python cells are read", "")
    info["dialect"] = ", ".join(dict.fromkeys(seen))
