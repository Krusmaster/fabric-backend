"""OSSIE2 (29 December 2026): YAML from somebody else, read without a YAML library and without YAML's sharp edges.

The hosted server's image has no PyYAML (tests/test_src3_no_yaml.py), and plain_yaml.py reads only the layout of this
repository's own files. An Ossie document or a Fabric semantic view a person gives is written by another tool, so this
reads what such files hold: block maps and lists, flow maps and lists (over several lines too), plain, single-quoted and
double-quoted scalars (over several lines too), literal and folded text, comments and one `---` line.

What it refuses, with the line and never the line's text:
- anchors, aliases and merge keys (`&x`, `*x`, `<<`), so no document can grow when it is read;
- tags (`!!python/object`, `!x`), directives (`%YAML`), explicit keys (`? `) and more than one document;
- a tab as indentation, a key given twice in one map, and control characters;
- more than MAX_BYTES bytes, MAX_NODES values or MAX_DEPTH levels.

Every plain scalar is text: `0.2.0.dev0`, `2026`, `yes` and `NO` stay what was written, because what is read here are
names. Only nothing, `~` and `null` are None. A document that starts with `{` is read as JSON, under the same limits.
Nothing is executed, fetched or looked up. tests/test_ossie2_safe_yaml.py compares it with PyYAML's BaseLoader."""
from __future__ import annotations

import json
import re

MAX_BYTES = 512 * 1024
MAX_NODES = 50_000
MAX_DEPTH = 30

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]")
_NONE = ("", "~", "null", "Null", "NULL")
_REFUSED = {"&": "an anchor (&)", "*": "an alias (*)", "!": "a tag (!)", "%": "a directive (%)", "@": "a reserved sign (@)",
            "`": "a reserved sign (`)"}
_ESCAPES = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r", "e": "\x1b",
            " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}
_HEX = {"x": 2, "u": 4, "U": 8}
_BLOCK_TEXT = re.compile(r"([|>])(?:([+-])([1-9])?|([1-9])([+-])?)?(?:[ \t]+#.*|[ \t]*)\Z")


class SafeYamlError(ValueError):
    """The document is not read; str() says why and on which line, and quotes nothing of the document."""


def load(text: str | bytes, max_bytes: int = MAX_BYTES):
    """The document as dicts, lists, text and None (JSON: numbers and booleans too)."""
    if isinstance(text, bytes):
        if len(text) > max_bytes:
            raise SafeYamlError(_too_long(len(text), max_bytes))
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError:
            raise SafeYamlError("the document is not UTF-8 text") from None
    if len(text) > max_bytes or (size := len(text.encode("utf-8", "surrogatepass"))) > max_bytes:
        raise SafeYamlError(_too_long(len(text) if len(text) > max_bytes else size, max_bytes))
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if (m := _CONTROL.search(text)):
        raise SafeYamlError(f"line {text.count(chr(10), 0, m.start()) + 1}: a control character")
    if text.lstrip().startswith("{") and (found := _json(text)) is not None:
        return found
    return _Reader(text).document()


def _too_long(n: int, most: int) -> str:
    return f"the document is {n:,} bytes or more; at most {most:,} are read"


def _json(text: str) -> dict | None:
    """The document as JSON; None when it is not JSON (a YAML map in braces is read as YAML)."""
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise SafeYamlError("a key is given twice in one object")
            out[k] = v
        return out
    depth = deepest = 0                                   # before json.loads, which recurses
    for part in re.finditer(r'"(?:[^"\\]|\\.)*(?:"|\\?\Z)|[\[{]|[\]}]', text, re.S):
        if part[0] in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif part[0] in "]}":
            depth -= 1
    if deepest > MAX_DEPTH:
        raise SafeYamlError(f"more than {MAX_DEPTH} levels")
    if text.count(",") + text.count(":") > 2 * MAX_NODES:
        raise SafeYamlError(f"more than {MAX_NODES:,} values")
    try:
        return json.loads(text, object_pairs_hook=pairs)
    except SafeYamlError:
        raise
    except (ValueError, RecursionError):
        return None


class _Reader:
    def __init__(self, text: str):
        self.lines = text.split("\n")
        self.i = 0                                         # the line, and in a flow or quoted value the column too
        self.c = 0
        self.nodes = 0

    def stop(self, why: str, line: int | None = None):
        raise SafeYamlError(f"line {(self.i if line is None else line) + 1}: {why}")

    def node(self, depth: int) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            self.stop(f"more than {MAX_NODES:,} values")
        if depth > MAX_DEPTH:
            self.stop(f"more than {MAX_DEPTH} levels")

    # -------------------------------------------------------------- lines

    def skip(self) -> bool:
        """Forward to the next line with something on it; False at the end."""
        while self.i < len(self.lines):
            s = self.lines[self.i].strip(" \t")
            if s and not s.startswith("#"):
                return True
            self.i += 1
        return False

    def indent(self) -> int:
        line = self.lines[self.i]
        n = len(line) - len(line.lstrip(" "))
        if line[n:n + 1] == "\t":
            self.stop("a tab is used as indentation")
        return n

    def marker(self, i: int) -> bool:
        return self.lines[i][:3] in ("---", "...") and self.lines[i][3:4] in ("", " ", "\t")

    def document(self):
        if not self.skip():
            return None
        if self.lines[self.i].startswith("%"):
            self.stop("a directive (%) is not read")
        if self.marker(self.i):
            if self.lines[self.i][:3] == "...":
                self.stop("a document end without a document")
            rest = self.lines[self.i][3:].strip(" \t")
            if rest[:1] in ("{", "[") and rest:
                self.lines[self.i] = "   " + self.lines[self.i][3:]
            elif rest and not rest.startswith("#"):
                self.stop("text after --- is not read; begin the document on the next line")
            else:
                self.i += 1
        value = self.block(-1, 0) if self.skip() and not self.marker(self.i) else None
        if self.skip():
            if self.lines[self.i][:3] == "..." and self.marker(self.i):
                self.i += 1
                if not self.skip():
                    return value
            if self.marker(self.i):
                self.stop("a second document begins here; give one document at a time")
            self.stop("this line does not fit the indentation above it")
        return value

    # -------------------------------------------------------------- blocks

    def block(self, parent: int, depth: int):
        """The value that starts on the current line, indented more than `parent`."""
        self.node(depth)
        at = self.indent()
        rest = self.lines[self.i][at:]
        if rest == "-" or rest.startswith(("- ", "-\t")):
            return self.sequence(at, depth)
        if self.key_at(at) is not None:
            return self.mapping(at, depth)
        self.c = at
        return self.inline(parent, depth)

    def sequence(self, at: int, depth: int) -> list:
        out = []
        while self.skip() and not self.marker(self.i) and self.indent() == at:
            line = self.lines[self.i]
            if not (line[at:] == "-" or line[at:].startswith(("- ", "-\t"))):
                break
            rest = line[at + 1:].strip(" \t")
            if not rest or rest.startswith("#"):
                self.i += 1
                out.append(self.block(at, depth + 1) if self.deeper(at) else self.nothing(depth))
                continue
            if "\t" in line[at + 1:len(line) - len(line[at + 1:].lstrip(" \t"))]:
                self.stop("a tab is used as indentation")
            self.lines[self.i] = " " * (at + 1) + line[at + 1:]     # "- name: x" is a map that begins where its key does
            out.append(self.block(at, depth + 1))
        return out

    def nothing(self, depth: int) -> None:
        self.node(depth)

    def deeper(self, at: int) -> bool:
        return self.skip() and not self.marker(self.i) and self.indent() > at

    def mapping(self, at: int, depth: int) -> dict:
        out: dict = {}
        while self.skip() and not self.marker(self.i) and self.indent() == at:
            found = self.key_at(at)
            if found is None:
                rest = self.lines[self.i][at:]
                if rest == "-" or rest.startswith("- "):
                    break
                self.stop("not a key with its value")
            key, end = found
            if key == "<<":
                self.stop("a merge key (<<) is not read")
            if key in out:
                self.stop("a key is given twice in one map")
            rest = self.lines[self.i][end:].strip(" \t")
            if not rest or rest.startswith("#"):
                self.i += 1
                if self.deeper(at):
                    out[key] = self.block(at, depth + 1)
                elif self.i < len(self.lines) and not self.marker(self.i) and self.indent() == at and \
                        (self.lines[self.i][at:] == "-" or self.lines[self.i][at:].startswith("- ")):
                    self.node(depth + 1)                             # a list may stand on its key's own column
                    out[key] = self.sequence(at, depth + 1)
                else:
                    out[key] = self.nothing(depth)
                continue
            self.node(depth + 1)
            self.c = len(self.lines[self.i]) - len(self.lines[self.i][end:].lstrip(" \t"))
            out[key] = self.inline(at, depth + 1)
        return out

    def key_at(self, at: int) -> tuple[str, int] | None:
        """(key, the column after its colon) when the line from `at` is `key:` or `key: value`; else None."""
        line = self.lines[self.i]
        first = line[at:at + 1]
        if first in _REFUSED:
            self.stop(f"{_REFUSED[first]} is not read")
        if first == "?" and line[at + 1:at + 2] in ("", " "):
            self.stop("an explicit key (?) is not read")
        if first in "[{|>#,]}":
            return None
        if first in "\"'":
            save = self.i, self.c
            try:
                self.c = at
                key = self.quoted(one_line=True)
                end = self.c
            except SafeYamlError:
                return None
            finally:
                self.i, self.c = save
            after = line[end:].lstrip(" \t")
            if after.startswith(":") and after[1:2] in ("", " ", "\t"):
                return key, len(line) - len(after) + 1
            return None
        m = re.compile(r":(?=[ \t]|\Z)|[ \t]#").search(line, at)
        if m is None or m[0] != ":" or m.start() == at:
            return None
        return line[at:m.start()].rstrip(" \t"), m.end()

    # -------------------------------------------------------------- values on a key's line

    def inline(self, parent: int, depth: int):
        line = self.lines[self.i]
        first = line[self.c]
        if first in _REFUSED:
            self.stop(f"{_REFUSED[first]} is not read")
        if first in "|>":
            return self.block_text(parent)
        if first in "\"'":
            value = self.quoted(parent=parent)
            self.line_end()
            return value
        if first in "[{":
            value = self.flow(depth, parent)
            self.line_end()
            return value
        if first in ",]}#" or (first in "-?:" and line[self.c + 1:self.c + 2] in ("", " ", "\t")):
            self.stop("a value starts with a sign that must be quoted")
        return self.plain(parent)

    def line_end(self) -> None:
        rest = self.lines[self.i][self.c:]
        if rest.strip(" \t") and not re.match(r"[ \t]+#", rest):
            self.stop("text after the end of a value")
        self.i += 1

    def plain(self, parent: int):
        parts, blank = [], 0
        line = self.lines[self.i][self.c:]
        while True:
            m = re.search(r"[ \t]#", line)
            text = (line[:m.start()] if m else line).strip(" \t")
            if re.search(r":(?:[ \t]|\Z)", text):
                self.stop("a colon followed by a space inside a value that is not quoted")
            parts.append(("\n" * blank if blank else " " if parts else "") + text)
            blank = 0
            self.i += 1
            if m:
                break
            k = self.i
            while k < len(self.lines) and not self.lines[k].strip(" \t"):
                k += 1
            if k >= len(self.lines) or self.marker(k) or self.lines[k].lstrip(" \t").startswith("#"):
                break
            if len(self.lines[k]) - len(self.lines[k].lstrip(" ")) <= parent:
                break
            blank, self.i = k - self.i, k
            line = self.lines[k]
        value = "".join(parts)
        return None if value in _NONE else value

    def block_text(self, parent: int) -> str:
        m = _BLOCK_TEXT.match(self.lines[self.i][self.c:])
        if not m:
            self.stop("a block of text (| or >) has a header that is not read")
        style, keep = m[1], m[2] or m[5] or ""
        given = m[3] or m[4]
        self.i += 1
        at = max(parent, 0) + int(given) if given else None
        rows: list[str] = []
        while self.i < len(self.lines):
            line = self.lines[self.i]
            if at is None and line.strip(" "):
                at = len(line) - len(line.lstrip(" "))
                if at <= parent or any(len(r) > at for r in rows):
                    if at <= parent:
                        break
                    self.stop("a block of text begins with a line indented more than its first text")
            if line.strip(" ") and (len(line) - len(line.lstrip(" ")) < (at or 0) or (at == 0 and self.marker(self.i))):
                break
            rows.append(line if at is None else line[at:] if line.strip(" ") or len(line) > at else "")
            self.i += 1
        if at is None or not any(r.strip(" ") for r in rows):
            rows = ["" if at is None else r for r in rows]
        tail = 0
        while rows and not rows[-1]:
            rows.pop()
            tail += 1
        if self.i >= len(self.lines) and tail and self.lines[-1] == "":
            tail -= 1                                                # the file's own last line break is no blank line
        if at is None:
            rows = []
        body = "\n".join(rows) if style == "|" else _folded(rows)
        ends = self.i < len(self.lines) or self.lines[-1] == "" or tail
        if keep == "-":
            return body
        if keep == "+":
            return body + ("\n" * (tail + 1) if rows and ends else "\n" * tail)
        return body + ("\n" if rows and ends else "")

    # -------------------------------------------------------------- quoted and flow values, by character

    def quoted(self, one_line: bool = False, parent: int = -1) -> str:
        start, q = self.i, self.lines[self.i][self.c]
        self.c += 1
        out: list[str] = []
        while True:
            line = self.lines[self.i]
            joined = False
            while self.c < len(line):
                ch = line[self.c]
                if ch == q:
                    if q == "'" and line[self.c + 1:self.c + 2] == "'":
                        out.append("'")
                        self.c += 2
                        continue
                    self.c += 1
                    return "".join(out)
                if ch == "\\" and q == '"':
                    nxt = line[self.c + 1:self.c + 2]
                    if not nxt:
                        joined = True
                        self.c += 1
                        break
                    if nxt in _HEX:
                        n = _HEX[nxt]
                        code = line[self.c + 2:self.c + 2 + n]
                        if not re.fullmatch(r"[0-9A-Fa-f]{%d}" % n, code) or int(code, 16) > 0x10FFFF or 0xD800 <= int(code, 16) < 0xE000:
                            self.stop("an escape in a quoted value is not readable")
                        out.append(chr(int(code, 16)))
                        self.c += 2 + n
                        continue
                    if nxt not in _ESCAPES:
                        self.stop("an escape in a quoted value is not readable")
                    out.append(_ESCAPES[nxt])
                    self.c += 2
                    continue
                run = re.compile(r"[^\\\"]+|\\" if q == '"' else r"[^']+").match(line, self.c)
                out.append(run[0])
                self.c = run.end()
            if one_line:
                self.stop("a quoted value does not end on its line")
            if not joined:                                            # spaces before a line break are not part of the text
                while out and out[-1] != "" and out[-1][-1:] in (" ", "\t") and not self._escaped_space(out):
                    out[-1] = out[-1].rstrip(" \t")
                    if not out[-1]:
                        out.pop()
            blank = 0
            self.i += 1
            while self.i < len(self.lines) and not self.lines[self.i].strip(" \t"):
                blank += 1
                self.i += 1
            if self.i >= len(self.lines) or self.marker(self.i):
                self.stop("a quoted value has no end", start)
            if len(self.lines[self.i]) - len(self.lines[self.i].lstrip(" \t")) <= parent:
                self.stop("a quoted value goes on without indentation")
            out.append("\n" * blank if blank else "" if joined else " ")
            self.c = len(self.lines[self.i]) - len(self.lines[self.i].lstrip(" \t"))

    def _escaped_space(self, out: list[str]) -> bool:
        """The last piece is an escape's own space or tab, which a line break does not take away."""
        line = self.lines[self.i]
        return len(out[-1]) == 1 and line[-2:-1] == "\\" and line[-1:] in " \tt"

    def space(self) -> None:
        """Over spaces, comments and line breaks inside [ ] or { }."""
        while True:
            line = self.lines[self.i]
            while line[self.c:self.c + 1] in (" ", "\t"):
                self.c += 1
            if self.c < len(line) and not (line[self.c] == "#" and (self.c == 0 or line[self.c - 1] in " \t")):
                return
            self.i += 1
            self.c = 0
            if self.i >= len(self.lines) or self.marker(self.i):
                self.i = min(self.i, len(self.lines) - 1)
                self.stop("a list or map in brackets has no end")

    def peek(self) -> str:
        return self.lines[self.i][self.c:self.c + 1]

    def flow(self, depth: int, parent: int):
        ch = self.peek()
        if ch in _REFUSED:
            self.stop(f"{_REFUSED[ch]} is not read")
        if ch in "?-|>" and (ch in "|>" or self.lines[self.i][self.c + 1:self.c + 2] in ("", " ", "\t")):
            self.stop("a value starts with a sign that must be quoted")
        if ch in "\"'":
            return self.quoted(parent=parent)
        if ch not in "[{":
            return self.flow_plain()
        self.c += 1
        close = "]" if ch == "[" else "}"
        items: list = []
        pairs: dict = {}
        while True:
            self.space()
            if self.peek() == close:
                self.c += 1
                return items if ch == "[" else pairs
            if self.peek() == ",":
                self.stop("a comma without a value before it")
            self.node(depth + 1)
            value = self.flow(depth + 1, parent)
            self.space()
            if self.peek() == ":":
                if ch == "[":
                    self.stop("a pair inside [ ] is not read; write it in { }")
                if not isinstance(value, str):
                    self.stop("a key in { } is not text")
                if value == "<<":
                    self.stop("a merge key (<<) is not read")
                if value in pairs:
                    self.stop("a key is given twice in one map")
                self.c += 1
                self.space()
                if self.peek() in ",}":
                    pairs[value] = None
                else:
                    self.node(depth + 1)
                    pairs[value] = self.flow(depth + 1, parent)
                    self.space()
            elif ch == "{":
                self.stop("a key in { } has no value")
            else:
                items.append(value)
            if self.peek() == ",":
                self.c += 1
            elif self.peek() != close:
                self.stop("a comma or the end of the list or map is missing")

    def flow_plain(self):
        parts: list[str] = []
        while True:
            line = self.lines[self.i]
            start = self.c
            m = re.compile(r"[,\[\]{}]|:(?=[ \t,\[\]{}]|\Z)|[ \t]#").search(line, start)
            self.c = m.start() if m else len(line)
            text = line[start:self.c].strip(" \t")
            if text:
                parts.append(text)
            if m and m[0].strip():
                break
            self.space()
            if self.peek() in ",[]{}" or (self.peek() == ":" and self.lines[self.i][self.c + 1:self.c + 2] in ("", " ", "\t")):
                break
            if m:
                self.stop("a comment inside a value")
        value = " ".join(parts)
        if not value or value in ("-", "?"):
            self.stop("a value in [ ] or { } is not readable")
        return None if value in _NONE else value


def _folded(rows: list[str]) -> str:
    """`>`: a line break between two lines of text is a space; blank lines and lines indented more keep theirs."""
    out, blank, last_more = "", 0, True
    for n, r in enumerate(rows):
        if not r:
            blank += 1
            continue
        more = r[0] in " \t"
        if n == blank:                                               # the first text: its blank lines stay
            out += "\n" * blank
        elif more or last_more:
            out += "\n" * (blank + 1)
        else:
            out += "\n" * blank if blank else " "
        out += r
        blank, last_more = 0, more
    return out
