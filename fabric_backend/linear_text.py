"""Linear-time text handling for text a caller passes in or a workspace holds (round SEC4a).

Written 24 December 2026 by round SEC4a. Each function here gives the same result as the regular expression it
replaces (named in its docstring), in time that grows in step with the length of the text, and the tests compare the
two on the existing fixtures. Also the size limit for TMDL text passed to directlake_move_draft and
compare_semantic_model, or read from a model for them.
"""
from __future__ import annotations

import os
import re

# ------------------------------------------------------------------ the TMDL size limit -----------------------------

DEFAULT_MAX_TMDL_CHARS = 2_000_000      # the same bound as a Qlik load script (migration_read.MAX_CHARS)


def max_tmdl_chars() -> int:
    """KRUSGRAPH_MAX_TMDL_CHARS overrides the bound; 0 or a value that is not a number keeps the default."""
    try:
        n = int(os.environ.get("KRUSGRAPH_MAX_TMDL_CHARS", "") or 0)
    except ValueError:
        n = 0
    return n if n > 0 else DEFAULT_MAX_TMDL_CHARS


def tmdl_too_large(parts, given: bool) -> dict | None:
    """{error, kind: too_large, hint} when the TMDL files hold more characters than the bound, else None."""
    limit = max_tmdl_chars()
    size = sum(len(str(k)) + len(str(v)) for k, v in dict(parts or {}).items())
    if size <= limit:
        return None
    hint = ("Pass fewer TMDL files in `tmdl`: the files of the tables you want checked and relationships.tmdl."
            if given else "Pass the TMDL files of the tables you want checked as `tmdl` (from a PBIP folder or the "
                          "workspace's Git repository), with relationships.tmdl.")
    return {"error": f"The model's TMDL files hold {size} characters, more than the {limit} this tool reads in one call; "
                     "nothing was read.", "kind": "too_large", "limit_chars": limit, "hint": hint}


# ------------------------------------------------------------------ Power Query comments and calls ------------------

def strip_m_comments(text: str) -> str:
    """re.sub(r"//[^\\n]*|/\\*.*?\\*/", " ", text, flags=re.S): each // comment (to the end of its line) and each closed
    /* */ comment becomes one space; a /* that never closes is kept as it is."""
    out, i, n, closes = [], 0, len(text), True
    while True:
        j = text.find("/", i)
        if j < 0 or j + 1 >= n:
            break
        c = text[j + 1]
        if c == "/":
            e = text.find("\n", j)
            out.append(text[i:j])
            out.append(" ")
            i = n if e < 0 else e
            continue
        if c == "*" and closes:
            e = text.find("*/", j + 2)
            if e >= 0:
                out.append(text[i:j])
                out.append(" ")
                i = e + 2
                continue
            closes = False                  # no */ after this point: no later /* closes either
        out.append(text[i:j + 1])
        i = j + 1
    out.append(text[i:])
    return "".join(out)


_CHAIN = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_OPEN = re.compile(r"\s*\(")


def dotted_calls(text: str) -> list[str]:
    """re.findall(r"\\b([A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)+)\\s*\\(", text): each dotted name that is
    called. A dotted name is read once, as far as it goes; it is a call when it holds a dot and a ( follows."""
    out = []
    for m in _CHAIN.finditer(text):
        if "." in m.group(0) and _OPEN.match(text, m.end()):
            out.append(m.group(0))
    return out


# ------------------------------------------------------------------ a value after a key, trimmed --------------------

def first_key_value(text: str, key: str) -> str | None:
    """re.search(r"^\\s*" + key + r":\\s*(.+?)\\s*$", text, re.M).group(1), or None: the value after the first line
    that starts with key: (after blanks), without blanks around it. When nothing follows on that line, the value is
    read from the next line that holds something, as the expression does."""
    start = re.compile(r"^[^\S\n]*" + re.escape(key) + ":", re.M)
    nonblank = re.compile(r"\S")
    for m in start.finditer(text):
        p = m.end()
        q = nonblank.search(text, p)
        if q is not None:
            e = text.find("\n", q.start())
            return text[q.start():len(text) if e < 0 else e].rstrip()
        tail = text[p:].replace("\n", "")
        if tail:
            return tail[-1]                 # only blanks follow: the expression keeps the last one
    return None


def trimmed_rest(rest: str, at_least_one: bool) -> str | None:
    """The group of r"\\s*(.*?)\\s*$" (at_least_one False) or r"\\s+(.+?)\\s*$" (True) matched on rest, a text with no
    line break, or None when the expression does not match."""
    if not at_least_one:
        return rest.strip()
    if not rest or not rest[0].isspace():
        return None
    v = rest.strip()
    if v:
        return v
    return rest[-1] if len(rest) >= 2 else None


def first_bracket_pair(text: str, key: str) -> tuple[str, str] | None:
    """re.search(r"^\\s*" + key + r":\\s*\\[(.+?)\\]\\.\\[(.+?)\\]\\s*$", text, re.M).groups(), or None: on the first
    line starting with key: whose value is [a].[b] with only blanks after it, a and b (a as short as it can be)."""
    start = re.compile(r"^[^\S\n]*" + re.escape(key) + ":", re.M)
    nonblank = re.compile(r"\S")
    for m in start.finditer(text):
        q = nonblank.search(text, m.end())
        if q is None or text[q.start()] != "[":
            continue
        e = text.find("\n", q.start())
        line = text[q.start() + 1:len(text) if e < 0 else e].rstrip()
        if not line.endswith("]"):
            continue
        inner = line[:-1]
        i = inner.find("].[", 1)
        if i < 0 or i + 3 >= len(inner):
            continue
        return inner[:i], inner[i + 3:]
    return None
