"""Round SCAN2 (22 December 2026): keys and links a team's own repository declares, as candidates for the plan.

A dbt project's schema files and a Power BI model's TMDL files say what the team believes about its tables: a column is
unique and never empty (dbt's `unique` and `not_null` tests), a column points at another model (`relationships`), a
model table is related to another (a TMDL `relationship`). That is a declaration, not a count. This module reads those
files, matches the names to the source's tables and columns, and puts what matched into the plan with the rule
"repo declaration" (RULE), the file and the line on every key and link. validate_plan counts them like every other key
and link; nothing here gives a score, and a declaration that the rows contradict stays in the plan as "did not hold"
with its counts until a person decides.

What is read (and nothing else):

- dbt schema files (`*.yml`, `*.yaml` outside the folders below): on `sources` (with `schema`, `identifier`) and
  `models`, per column the generic tests `unique`, `not_null`, `relationships` (`to: ref('…')` or
  `to: source('…', '…')`, `field`) and `accepted_values`, written under `tests:` or `data_tests:`, with or without an
  `arguments:` block; `config: where`, `enabled` and `severity`; `exposures` with `depends_on`. `dbt_project.yml`
  gives the project's name and its `require-dbt-version`. A key is a column with both `unique` and `not_null`.
- TMDL files (`*.tmdl`) through `model_compare.from_tmdl`: relationships (both ends, cardinality, active) and columns
  marked `isKey`, mapped to the source table and column each model table and column is read from.

What is never done: no file is executed; Jinja is never rendered (a value is read only when it is a plain name or
exactly `ref('…')` / `source('…', '…')`, otherwise it is "not read" with its file and line); no model SQL, no
`manifest.json`; nothing is fetched and nothing is kept after the call. Never opened, by name: `profiles.yml` (dbt's
connection file can hold a password), `.env` and `.env.*`, key and certificate files, and anything under `seeds/`,
`target/`, `logs/`, `dbt_packages/` or `.git/`; files over MAX_FILE_BYTES; hidden folders. An answer holds names, paths,
line numbers, rules and counts, never a file's text (the values of `accepted_values` are counted, not repeated).

YAML: the package has no run dependencies and pyyaml is a test dependency only, so dbt files are read by a restricted
reader here (_Yaml): block mappings and sequences, plain and quoted scalars, one-line and multi-line flow lists and
maps, block text (`|`, `>`, skipped). Anchors, aliases, tags and several documents in one file are refused with the
line; the file is then listed as not read. The reader builds data, never objects, and runs nothing.

Where the rule sits (round SCAN1's design, decision 2), the upper one wins:
  1. what the database declares (K0, R0);
  2. the caller's keys and confirmed links (K1, confirmed) and the team's decisions ("decided");
  3. the system's own metadata: CSN, SAP DDIC, Dataverse, Snowflake and Databricks metadata;
  4. repo declaration (this module);
  5. a knowledge pack ("SAP pack");
  6. the name rules K2-K5, R1-R4, then the counted K6, R5, R6.
plan_with() makes the plan once by names to see what the upper rules say, then once more with the declarations that
are left as keys and links, as csn.plan does; a plan without hints is exactly the plan it was before.

    read(files)                        -> Reading: what each file declares, with file and line; what was not read
    read_dir(path)                     -> Reading of a local folder (the local stdio server only)
    hints(reading)                     -> the compact object analyze_repo answers and plan_backend takes (repo_hints)
    plan_with(schema, hints, make, …)  -> the plan with the declarations in it; plan.repo_hints is the report
    compare(plan, validation)          -> "code says" next to "data says", per declaration, with the counts
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

RULE = "repo declaration"
PROVENANCE = "declared in the repo, not counted"
STATUS = "declared in the team's own files, not counted: validate_plan counts each against the rows"
FORMAT = "krusgraph-repo-hints/1"
ENV = "KRUSGRAPH_REPO_HINTS"
_ON = {"1", "true", "yes", "on"}

MAX_FILE_BYTES = 512 * 1024            # a schema file larger than this is not opened
MAX_FILES = 2000                       # files looked at in one call
MAX_TOTAL_BYTES = 16 * 1024 * 1024     # text read in one call
MAX_ENTRIES = 5000                     # keys plus links a hints object may carry
MAX_LISTED = 200                       # entries per list in an answer

# The tools' parameters this round adds; off, tools/list leaves them out and the tools ignore them (as ignite.PARAMS).
PARAMS = {"plan_backend": ("repo_hints",), "validate_plan": ("repo_hints",)}

NEVER_NAMES = ("profiles.yml", "profiles.yaml")
NEVER_DIRS = ("seeds", "target", "logs", "dbt_packages", ".git")
NEVER_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".crt", ".cer", ".jks", ".keystore")
READ_SUFFIXES = (".yml", ".yaml", ".tmdl")
NOT_SCHEMA_FILES = ("packages.yml", "dependencies.yml", "selectors.yml", "package-lock.yml")


def on(environ=None) -> bool:
    """KRUSGRAPH_REPO_HINTS: registers analyze_repo and lists repo_hints on plan_backend and validate_plan. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def listing(tools: list, environ=None) -> list:
    """tools/list as before SCAN2 when the switch is off: the parameters in PARAMS are taken out of a copy of each
    tool's inputSchema (the registered tool is not changed)."""
    return tools if on(environ) else without(tools, PARAMS)


def without(tools: list, params: dict) -> list:
    """The tools with the parameters of `params` ({tool: names}) taken out of a copy of their inputSchema (also
    topic_drafts.listing)."""
    import copy
    out = []
    for t in tools:
        hide = params.get(getattr(t, "name", ""))
        field_name = "inputSchema" if hasattr(t, "inputSchema") else "input_schema"
        schema = getattr(t, field_name, None)
        if not hide or not isinstance(schema, dict) or not any(h in (schema.get("properties") or {}) for h in hide):
            out.append(t)
            continue
        schema = copy.deepcopy(schema)
        for h in hide:
            schema.get("properties", {}).pop(h, None)
            if h in (schema.get("required") or []):
                schema["required"] = [r for r in schema["required"] if r != h]
        out.append(t.model_copy(update={field_name: schema}))
    return out


# ------------------------------------------------------------------ which files are opened ---------------------------

def refused(path: str) -> str | None:
    """Why a file is never opened, or None. By its name only: the text is never looked at."""
    p = PurePosixPath(str(path).replace("\\", "/"))
    parts = [x for x in p.parts if x not in ("", "/", ".")]
    name = parts[-1].lower() if parts else ""
    if ".." in parts:
        return "a path that leaves the repository"
    if name in NEVER_NAMES or re.match(r"^profiles([._-].*)?\.ya?ml$", name):
        return "dbt's connection profile (it can hold a password); never opened"
    if name == ".env" or name.startswith(".env."):
        return "an environment file (it can hold secrets); never opened"
    if name.endswith(NEVER_SUFFIXES) or name.startswith("id_rsa") or name.startswith("id_ed25519"):
        return "a key or certificate file; never opened"
    for d in parts[:-1]:
        if d.lower() in NEVER_DIRS:
            return {"seeds": "dbt seeds are data files (they can hold personal data); never opened",
                    "target": "dbt's build output (compiled SQL, manifest); never opened",
                    "logs": "logs; never opened", "dbt_packages": "installed packages, not the team's own files; never opened",
                    ".git": "Git's own folder; never opened"}[d.lower()]
    return None


def _kind(path: str) -> str | None:
    low = str(path).lower()
    if low.endswith(".tmdl"):
        return "tmdl"
    if low.endswith((".yml", ".yaml")):
        name = PurePosixPath(low.replace("\\", "/")).name
        if name in ("dbt_project.yml", "dbt_project.yaml"):
            return "dbt_project"
        if name in NOT_SCHEMA_FILES:
            return None
        return "dbt"
    return None


# ------------------------------------------------------------------ the restricted YAML reader ----------------------

class YamlRefused(ValueError):
    def __init__(self, line: int, why: str):
        super().__init__(f"line {line}: {why}")
        self.line, self.why = line, why


class LMap(dict):
    """A mapping with the line of each key (line_of) and its own line."""
    def __init__(self, line: int = 0):
        super().__init__()
        self.line, self.line_of = line, {}


class LList(list):
    """A sequence with the line of each item (line_of) and its own line."""
    def __init__(self, line: int = 0):
        super().__init__()
        self.line, self.line_of = line, []


class BlockText(str):
    """The text of a `|` or `>` block: never read, only marked."""


_NULLS = {"", "~", "null", "Null", "NULL"}
_TRUE = {"true", "True", "TRUE", "yes", "Yes", "YES", "on", "On", "ON", "y", "Y"}
_FALSE = {"false", "False", "FALSE", "no", "No", "NO", "off", "Off", "OFF", "n", "N"}
_INT = re.compile(r"^[-+]?(0|[1-9][0-9_]*)$")
_FLOAT = re.compile(r"^[-+]?([0-9][0-9_]*)?\.[0-9_]+([eE][-+][0-9]+)?$")


def _plain(s: str):
    s = s.strip()
    if s in _NULLS:
        return None
    if s in _TRUE and s not in ("y", "Y", "n", "N"):
        return True
    if s in _FALSE and s not in ("y", "Y", "n", "N"):
        return False
    if _INT.match(s):
        return int(s.replace("_", ""))
    if _FLOAT.match(s):
        return float(s.replace("_", ""))
    return s


def _cut_comment(s: str) -> str:
    """A plain scalar without its trailing comment: `unique  # key, rule K2` -> `unique`."""
    if s.startswith("#"):
        return ""
    m = re.search(r"\s#", s)
    return (s[:m.start()] if m else s).rstrip()


def _quoted(s: str, i: int, line: int) -> tuple[str, int]:
    """The quoted scalar starting at s[i] and the index after it."""
    q = s[i]
    out, j = [], i + 1
    while j < len(s):
        c = s[j]
        if q == "'" and c == "'":
            if j + 1 < len(s) and s[j + 1] == "'":
                out.append("'")
                j += 2
                continue
            return "".join(out), j + 1
        if q == '"' and c == "\\" and j + 1 < len(s):
            e = s[j + 1]
            if e == "u" and j + 5 < len(s):
                out.append(chr(int(s[j + 2:j + 6], 16)))
                j += 6
                continue
            out.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "/": "/", "0": "\0", " ": " "}.get(e, "\\" + e))
            j += 2
            continue
        if q == '"' and c == '"':
            return "".join(out), j + 1
        out.append(c)
        j += 1
    raise YamlRefused(line, "a quoted text that does not end on its line")


def _scalar(s: str, line: int):
    s = s.strip()
    if not s:
        return None
    if s[0] in "&*!":
        raise YamlRefused(line, "anchors, aliases and tags are not read")
    if s[0] in "'\"":
        v, j = _quoted(s, 0, line)
        rest = s[j:].strip()
        if rest and not rest.startswith("#"):
            raise YamlRefused(line, "text after a quoted value")
        return v
    if s[0] in "|>":
        return BlockText("")
    return _plain(_cut_comment(s))


class _Flow:
    """A one-line (or joined) flow list or map: [a, 'b'] or {to: x, field: y}."""

    def __init__(self, s: str, line: int):
        self.s, self.i, self.line = s, 0, line

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\n":
            self.i += 1

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            raise YamlRefused(self.line, "a list or map that does not close")
        c = self.s[self.i]
        if c == "[":
            self.i += 1
            out = LList(self.line)
            self.ws()
            if self.s[self.i:self.i + 1] == "]":
                self.i += 1
                return out
            while True:
                out.append(self.value())
                out.line_of.append(self.line)
                self.ws()
                c = self.s[self.i:self.i + 1]
                self.i += 1
                if c == "]":
                    return out
                if c != ",":
                    raise YamlRefused(self.line, "a list that is not read")
                self.ws()
                if self.s[self.i:self.i + 1] == "]":
                    self.i += 1
                    return out
        if c == "{":
            self.i += 1
            out = LMap(self.line)
            self.ws()
            if self.s[self.i:self.i + 1] == "}":
                self.i += 1
                return out
            while True:
                k = self.value()
                self.ws()
                if self.s[self.i:self.i + 1] != ":":
                    raise YamlRefused(self.line, "a map that is not read")
                self.i += 1
                v = self.value()
                out[k] = v
                out.line_of[k] = self.line
                self.ws()
                c = self.s[self.i:self.i + 1]
                self.i += 1
                if c == "}":
                    return out
                if c != ",":
                    raise YamlRefused(self.line, "a map that is not read")
        if c in "'\"":
            v, self.i = _quoted(self.s, self.i, self.line)
            return v
        if c in "&*!":
            raise YamlRefused(self.line, "anchors, aliases and tags are not read")
        j = self.i
        while j < len(self.s) and self.s[j] not in ",]}" and not (self.s[j] == ":" and (j + 1 >= len(self.s) or self.s[j + 1] in " ,]}")):
            j += 1
        tok, self.i = self.s[self.i:j], j
        return _plain(tok)

    def parse(self):
        v = self.value()
        rest = self.s[self.i:].strip()
        if rest and not rest.startswith("#"):
            raise YamlRefused(self.line, "text after a list or map")
        return v


def _key_split(content: str, line: int):
    """(key, rest) when the line is `key: rest` or `key:`; None otherwise."""
    if content[0] in "'\"":
        k, j = _quoted(content, 0, line)
        rest = content[j:]
        if rest.startswith(":") and (len(rest) == 1 or rest[1] in " \t"):
            return k, rest[1:].strip()
        return None
    if content[0] in "[{":
        return None
    if content.startswith("? "):
        raise YamlRefused(line, "complex keys are not read")
    m = re.search(r"\s#", content)
    head = content[:m.start()] if m else content
    mm = re.search(r":(\s|$)", head)
    if mm and head[:mm.start()].strip():
        return head[:mm.start()].strip(), content[mm.end():].strip()
    return None


MAX_JOINED = 2_000_000                 # characters read again in one file for values that go on over several lines


class _Yaml:
    """The restricted reader. load(text) -> data whose maps and lists carry the line of every entry."""

    def __init__(self, text: str):
        self.lines = []
        for n, raw in enumerate(text.splitlines(), 1):
            if raw.rstrip() in ("---", "...") or raw.startswith("--- "):
                if self.lines and raw.rstrip() != "...":
                    raise YamlRefused(n, "several documents in one file are not read")
                if raw.startswith("--- ") and raw[4:].strip() and not raw[4:].strip().startswith("#"):
                    raise YamlRefused(n, "a value on the document line is not read")
                continue
            body = raw.rstrip()
            stripped = body.lstrip(" ")
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("%"):
                raise YamlRefused(n, "YAML directives are not read")
            lead = body[:len(body) - len(stripped)]
            if stripped.startswith("\t"):
                raise YamlRefused(n, "a tab in the indentation")
            self.lines.append([n, len(lead), stripped])
        self.i = 0
        self.left = MAX_JOINED               # characters this file may still have read again, value by value

    def load(self):
        if not self.lines:
            return None
        v = self.block(self.lines[0][1])
        if self.i < len(self.lines):
            raise YamlRefused(self.lines[self.i][0], "indentation this reader does not follow")
        return v

    @staticmethod
    def _item(content: str) -> bool:
        return content == "-" or content.startswith("- ")

    def block(self, ind: int):
        n, i2, content = self.lines[self.i]
        if i2 != ind:
            raise YamlRefused(n, "indentation this reader does not follow")
        if self._item(content):
            return self.seq(ind)
        if _key_split(content, n) is not None:
            return self.map(ind)
        self.i += 1
        return self.inline(content, n, ind)

    def inline(self, rest: str, n: int, ind: int):
        """A value on the key's or the dash's line. A flow list or map, a quoted text or a plain text may go on over
        the next lines that are indented deeper; a `|` or `>` block is skipped, never read."""
        if rest[:1] in "|>":
            while self.i < len(self.lines) and self.lines[self.i][1] > ind:
                self.i += 1
            return BlockText("")
        if rest[:1] in "[{'\"":
            text = rest
            while True:
                try:
                    return _Flow(text, n).parse() if text[:1] in "[{" else _scalar(text, n)
                except YamlRefused:
                    if self.i < len(self.lines) and self.lines[self.i][1] > ind and len(text) < 100_000:
                        # a line without the sign that can end the value cannot make it whole: joined, not tried
                        ends = "]}" if text[:1] in "[{" else text[:1]
                        more, size = [], len(text)
                        while self.i < len(self.lines) and self.lines[self.i][1] > ind and size < 100_000:
                            more.append(self.lines[self.i][2])
                            size += len(more[-1]) + 1
                            self.i += 1
                            if any(c in more[-1] for c in ends):
                                break
                        text += " " + " ".join(more)
                        self.left -= len(text)
                        if self.left < 0:
                            raise YamlRefused(n, "too many values over several lines")
                        continue
                    raise
        v = _scalar(rest, n)
        if isinstance(v, str) and self.i < len(self.lines) and self.lines[self.i][1] > ind:
            parts = [_cut_comment(rest)]                     # a plain text over several lines, folded with spaces
            while self.i < len(self.lines) and self.lines[self.i][1] > ind:
                parts.append(_cut_comment(self.lines[self.i][2]))
                self.i += 1
            return " ".join(x for x in parts if x)
        return v

    def seq(self, ind: int):
        out = LList(self.lines[self.i][0])
        while self.i < len(self.lines) and self.lines[self.i][1] == ind and self._item(self.lines[self.i][2]):
            n, _, content = self.lines[self.i]
            rest = content[1:].lstrip(" ")
            out.line_of.append(n)
            if not rest:
                self.i += 1
                out.append(self.block(self.lines[self.i][1]) if self.i < len(self.lines) and self.lines[self.i][1] > ind else None)
                continue
            if rest.startswith("#"):
                self.i += 1
                out.append(self.block(self.lines[self.i][1]) if self.i < len(self.lines) and self.lines[self.i][1] > ind else None)
                continue
            deeper = ind + (len(content) - len(rest))
            if self._item(rest) or _key_split(rest, n) is not None:
                self.lines[self.i] = [n, deeper, rest]       # `- key: v` is a map that starts on the dash's line
                out.append(self.block(deeper))
                continue
            self.i += 1
            out.append(self.inline(rest, n, ind))
        return out

    def map(self, ind: int):
        out = LMap(self.lines[self.i][0])
        while self.i < len(self.lines) and self.lines[self.i][1] == ind and not self._item(self.lines[self.i][2]):
            n, _, content = self.lines[self.i]
            ks = _key_split(content, n)
            if ks is None:
                raise YamlRefused(n, "a line that is not `key: value`")
            key, rest = ks
            self.i += 1
            out.line_of[key] = n
            if rest and not rest.startswith("#"):
                out[key] = self.inline(rest, n, ind)
                continue
            if self.i < len(self.lines) and self.lines[self.i][1] > ind:
                out[key] = self.block(self.lines[self.i][1])
            elif self.i < len(self.lines) and self.lines[self.i][1] == ind and self._item(self.lines[self.i][2]):
                out[key] = self.seq(ind)                    # a list at the key's own indentation
            else:
                out[key] = None
        return out


def load_yaml(text: str):
    """The restricted reader (_Yaml): data with lines, or YamlRefused with the line and why."""
    return _Yaml(text).load()


# ------------------------------------------------------------------ dbt ----------------------------------------------

_JINJA = re.compile(r"\{\{|\{%|\{#")
_REF = re.compile(r"""^\s*(?:\{\{\s*)?ref\(\s*(['"])([^'"]+)\1\s*(?:,\s*(['"])([^'"]+)\3\s*)?(?:,\s*v(?:ersion)?\s*=\s*[^)]*)?\)\s*(?:\}\})?\s*$""")
_SOURCE = re.compile(r"""^\s*(?:\{\{\s*)?source\(\s*(['"])([^'"]+)\1\s*,\s*(['"])([^'"]+)\3\s*\)\s*(?:\}\})?\s*$""")
_TESTS = ("data_tests", "tests")
TEST_KINDS = ("unique", "not_null", "relationships", "accepted_values")
_TOP_READ = ("version", "models", "sources", "exposures")


@dataclass
class Reading:
    """What the files declare, with file and line, and what was not read and why. Holds names, paths, lines and
    counts, never a file's text."""
    files_read: list = field(default_factory=list)       # paths opened and read
    kinds: dict = field(default_factory=dict)            # kind -> files
    refused: list = field(default_factory=list)          # {file, why}: never opened
    skipped: list = field(default_factory=list)          # {file, why}: not a kind this reader reads, or too large
    not_read: list = field(default_factory=list)         # {file, line, what, why}: inside a file that was read
    columns_tested: list = field(default_factory=list)   # {relation, column, test, file, line, where, enabled, severity}
    links: list = field(default_factory=list)            # declared links (dbt relationships, TMDL relationships)
    tmdl_keys: list = field(default_factory=list)        # TMDL isKey columns
    accepted_values: list = field(default_factory=list)
    exposures: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)          # "source.table" -> relation
    projects: list = field(default_factory=list)         # dbt_project.yml: name, require-dbt-version, file
    cut: bool = False                                    # MAX_FILES or MAX_TOTAL_BYTES reached


def _rel_label(r: dict) -> str:
    if r["kind"] == "source":
        return f"source {r['source']}.{r['name']}"
    if r["kind"] == "model":
        return f"model {r['name']}"
    return f"semantic model table {r['name']}" + (f" ({r['model']})" if r.get("model") else "")


def _text_value(v, file: str, line: int, what: str, reading: Reading):
    """A value read as a name, or None and listed as not read (Jinja, a block text, not a name)."""
    if isinstance(v, str) and not isinstance(v, BlockText) and not _JINJA.search(v):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)
    reading.not_read.append({"file": file, "line": line, "what": what,
                             "why": "Jinja is not rendered" if isinstance(v, str) and _JINJA.search(v) else "not a plain name"})
    return None


def _relation_of(to, file: str, line: int, reading: Reading) -> dict | None:
    """`ref('customers')` -> {kind model}; `source('shop', 'customers')` -> {kind source}; else None, listed."""
    if isinstance(to, str):
        m = _REF.match(to)
        if m:
            return {"kind": "model", "name": m.group(4) or m.group(2)}
        m = _SOURCE.match(to)
        if m:
            return {"kind": "source", "source": m.group(2), "name": m.group(4)}
    reading.not_read.append({"file": file, "line": line, "what": "relationships to",
                             "why": "not exactly ref('…') or source('…', '…'): Jinja is not rendered"})
    return None


def _tests_of(node: LMap) -> tuple:
    for k in _TESTS:
        if isinstance(node, dict) and isinstance(node.get(k), list):
            return node[k], k
    return None, None


def _read_test(item, line: int, relation: dict, column: str, file: str, reading: Reading) -> None:
    if isinstance(item, str):
        name, args, outer = item, LMap(line), LMap(line)
    elif isinstance(item, dict) and isinstance(item.get("test_name"), str):
        name, outer = item["test_name"], item                  # `- name: my_check` with `test_name: relationships`
        args = outer.get("arguments") if isinstance(outer.get("arguments"), dict) else outer
    elif isinstance(item, dict) and len(item) >= 1:
        name = next(iter(item))
        outer = item[name] if isinstance(item[name], dict) else LMap(line)
        args = outer.get("arguments") if isinstance(outer.get("arguments"), dict) else outer
    else:
        reading.not_read.append({"file": file, "line": line, "what": f"a test on {column}", "why": "not a test this reader reads"})
        return
    if not isinstance(name, str):
        reading.not_read.append({"file": file, "line": line, "what": f"a test on {column}", "why": "not a test this reader reads"})
        return
    if name not in TEST_KINDS:
        reading.not_read.append({"file": file, "line": line, "what": f"test {name} on {_rel_label(relation)}.{column}",
                                 "why": "a test this round does not read (a package or a custom generic test)"})
        return
    config = outer.get("config") if isinstance(outer.get("config"), dict) else {}
    where = config.get("where", outer.get("where", args.get("where") if isinstance(args, dict) else None))
    enabled = config.get("enabled", outer.get("enabled", True))
    severity = config.get("severity", outer.get("severity"))
    entry = {"relation": relation, "column": column, "test": name, "file": file, "line": line,
             "where": where is not None, "enabled": enabled is not False,
             **({"severity": str(severity).lower()} if isinstance(severity, str) else {})}
    if name == "relationships":
        to = args.get("to") if isinstance(args, dict) else None
        fld = args.get("field") if isinstance(args, dict) else None
        target = _relation_of(to, file, line, reading)
        fld = _text_value(fld, file, line, "relationships field", reading) if fld is not None else None
        if target is None or not fld:
            if target is not None:
                reading.not_read.append({"file": file, "line": line, "what": "relationships field", "why": "no field given"})
            return
        reading.links.append({"source": relation, "source_cols": [column], "target": target, "target_cols": [fld],
                              "declared": [{"kind": "dbt test relationships", "file": file, "line": line}],
                              "where": entry["where"], "enabled": entry["enabled"], **({"severity": entry["severity"]} if "severity" in entry else {})})
        return
    if name == "accepted_values":
        values = args.get("values") if isinstance(args, dict) else None
        reading.accepted_values.append({"relation": relation, "column": column, "values": len(values) if isinstance(values, list) else 0,
                                        "file": file, "line": line, "where": entry["where"], "enabled": entry["enabled"]})
        return
    reading.columns_tested.append(entry)


def _read_columns(node, relation: dict, file: str, reading: Reading) -> None:
    cols = node.get("columns") if isinstance(node, dict) else None
    if not isinstance(cols, list):
        return
    for i, c in enumerate(cols):
        line = cols.line_of[i] if i < len(cols.line_of) else cols.line
        if not isinstance(c, dict):
            continue
        name = _text_value(c.get("name"), file, c.line_of.get("name", line), "a column name", reading)
        if not name:
            continue
        tests, which = _tests_of(c)
        for j, t in enumerate(tests or []):
            _read_test(t, tests.line_of[j] if j < len(tests.line_of) else tests.line, relation, name, file, reading)
        if isinstance(c.get("constraints"), list):
            reading.not_read.append({"file": file, "line": c.line_of.get("constraints", line), "what": f"constraints on {name}",
                                     "why": "model constraints are not read in this round"})
    tests, which = _tests_of(node)
    for j, t in enumerate(tests or []):
        tl = tests.line_of[j] if j < len(tests.line_of) else tests.line
        tname = next(iter(t)) if isinstance(t, dict) and t else t
        reading.not_read.append({"file": file, "line": tl, "what": f"test {tname} on {_rel_label(relation)}",
                                 "why": "a test on the whole model or table is not read in this round"})


def _read_dbt(path: str, data, reading: Reading) -> None:
    if not isinstance(data, dict):
        return
    for top, line in data.line_of.items():
        if top not in _TOP_READ:
            reading.not_read.append({"file": path, "line": line, "what": str(top), "why": "not read in this round"})
    for i, s in enumerate(data.get("sources") or [] if isinstance(data.get("sources"), list) else []):
        if not isinstance(s, dict):
            continue
        sline = data["sources"].line_of[i]
        sname = _text_value(s.get("name"), path, sline, "a source name", reading)
        if not sname:
            continue
        sschema = _text_value(s.get("schema"), path, s.line_of.get("schema", sline), "a source schema", reading) if s.get("schema") is not None else sname
        tables = s.get("tables") if isinstance(s.get("tables"), list) else []
        for j, t in enumerate(tables):
            if not isinstance(t, dict):
                continue
            tline = tables.line_of[j]
            tname = _text_value(t.get("name"), path, tline, "a source table name", reading)
            if not tname:
                continue
            ident = _text_value(t.get("identifier"), path, t.line_of.get("identifier", tline), "an identifier", reading) \
                if t.get("identifier") is not None else tname
            rel = {"kind": "source", "source": sname, "name": tname, "identifier": ident or tname, "schema": sschema or sname,
                   "file": path, "line": tline}
            reading.sources[f"{sname}.{tname}".lower()] = rel
            _read_columns(t, {k: rel[k] for k in ("kind", "source", "name", "identifier", "schema")}, path, reading)
    models = data.get("models") if isinstance(data.get("models"), list) else []
    for i, m in enumerate(models):
        if not isinstance(m, dict):
            continue
        name = _text_value(m.get("name"), path, models.line_of[i], "a model name", reading)
        if name:
            _read_columns(m, {"kind": "model", "name": name}, path, reading)
    exposures = data.get("exposures") if isinstance(data.get("exposures"), list) else []
    for i, e in enumerate(exposures):
        if not isinstance(e, dict):
            continue
        line = exposures.line_of[i]
        deps = []
        for d in (e.get("depends_on") if isinstance(e.get("depends_on"), list) else []):
            r = _relation_of(d, path, line, reading)
            if r:
                deps.append(_rel_label(r))
        name = _text_value(e.get("name"), path, line, "an exposure name", reading)
        if name:
            reading.exposures.append({"name": name, "type": e.get("type") if isinstance(e.get("type"), str) else None,
                                      "depends_on": deps, "file": path, "line": line})


def _read_project(path: str, data, reading: Reading) -> None:
    if not isinstance(data, dict):
        return
    req = data.get("require-dbt-version")
    reading.projects.append({"file": path, "name": data.get("name") if isinstance(data.get("name"), str) else None,
                             "require_dbt_version": [str(x) for x in req] if isinstance(req, list) else (str(req) if req is not None else None)})


# ------------------------------------------------------------------ TMDL ---------------------------------------------

def _tmdl_group(path: str) -> str:
    """The semantic model a TMDL file belongs to: the folder holding `definition/` (a PBIP or Git `.SemanticModel`)."""
    parts = str(path).replace("\\", "/").split("/")
    if "definition" in parts:
        return "/".join(parts[:parts.index("definition")]) or "."
    return "/".join(parts[:-1]) or "."


def _find_line(texts: dict[str, str], pattern: re.Pattern) -> tuple[str | None, int]:
    for p in sorted(texts):
        for n, ln in enumerate(texts[p].splitlines(), 1):
            if pattern.match(ln):
                return p, n
    return None, 0


def _tmdl_name(n: str) -> str:
    return "'" + n.replace("'", "''") + "'" if re.search(r"[^A-Za-z0-9_]", n) else n


def _read_tmdl(texts: dict[str, str], reading: Reading) -> None:
    from . import model_compare
    groups: dict[str, dict[str, str]] = {}
    for p, t in texts.items():
        groups.setdefault(_tmdl_group(p), {})[p] = t
    for g, parts in sorted(groups.items()):
        model = model_compare.from_tmdl(parts)
        tables = model.get("tables") or {}

        def rel_of(tname: str) -> dict:
            t = tables.get(tname) or {}
            return {"kind": "tmdl", "model": g, "name": tname, "table": t.get("source") or tname}

        def col_of(tname: str, cname: str) -> tuple[str | None, str]:
            c = ((tables.get(tname) or {}).get("columns") or {}).get(cname)
            if c is None:
                return cname, ""
            if c.get("calculated"):
                return None, "a calculated column"
            return c.get("source_column") or cname, ""

        for tname, t in tables.items():
            for cname, c in (t.get("columns") or {}).items():
                if c.get("is_key"):
                    own = re.compile(r"^table\s+" + re.escape(_tmdl_name(tname)) + r"\s*$")
                    where = {p: x for p, x in parts.items() if any(own.match(ln) for ln in x.splitlines())} or parts
                    f, line = _find_line(where, re.compile(r"^\t+column\s+" + re.escape(_tmdl_name(cname)) + r"(\s|$|=)"))
                    src, why = col_of(tname, cname)
                    if src is None:
                        reading.not_read.append({"file": f, "line": line, "what": f"isKey on {tname}.{cname}", "why": why})
                        continue
                    reading.tmdl_keys.append({"relation": rel_of(tname), "columns": [src],
                                              "declared": [{"kind": "TMDL isKey", "file": f, "line": line}]})
        for r in model.get("relationships") or []:
            f, line = _find_line(parts, re.compile(r"^relationship\s+" + re.escape(r.get("name", "")) + r"\s*$"))
            fc, why1 = col_of(r["from_table"], r.get("from_column") or "")
            tc, why2 = col_of(r["to_table"], r.get("to_column") or "")
            what = f"relationship {r['from_table']}.{r.get('from_column')} -> {r['to_table']}.{r.get('to_column')}"
            if fc is None or tc is None:
                reading.not_read.append({"file": f, "line": line, "what": what, "why": why1 or why2})
                continue
            frm, to = r.get("from_cardinality", "many"), r.get("to_cardinality", "one")
            if frm == "many" and to == "many":
                reading.not_read.append({"file": f, "line": line, "what": what,
                                         "why": "many-to-many in the model: not a key join, not put in the plan"})
                continue
            src, scol, tgt, tcol = (r["from_table"], fc, r["to_table"], tc) if not (frm == "one" and to == "many") else \
                                   (r["to_table"], tc, r["from_table"], fc)
            note = "inactive in the model" if not r.get("active", True) else ""
            reading.links.append({"source": rel_of(src), "source_cols": [scol], "target": rel_of(tgt), "target_cols": [tcol],
                                  "declared": [{"kind": "TMDL relationship", "file": f, "line": line,
                                                "cardinality": f"{frm}-to-{to}", **({"note": note} if note else {})}],
                                  "where": False, "enabled": True})


# ------------------------------------------------------------------ reading files -----------------------------------

def read(files: dict[str, str]) -> Reading:
    """{path: text} as the caller gives them (analyze_repo's `files`). Refused paths are never parsed."""
    reading = Reading()
    if not isinstance(files, dict):
        from .infer import PlanInputError
        raise PlanInputError("files: give an object of path -> text")
    total = 0
    tmdl: dict[str, str] = {}
    given = {str(k).replace("\\", "/").lstrip("/"): v for k, v in files.items()}
    for n, path in enumerate(sorted(given)):
        if n >= MAX_FILES:
            reading.cut = True
            break
        why = refused(path)
        if why:
            reading.refused.append({"file": path, "why": why})
            continue
        if any(x.startswith(".") and x not in (".", "..") for x in path.split("/")[:-1]):
            reading.skipped.append({"file": path, "why": "inside a hidden folder; not opened"})
            continue
        kind = _kind(path)
        if kind is None:
            reading.skipped.append({"file": path, "why": "not a kind of file this round reads (dbt YAML, dbt_project.yml, TMDL)"})
            continue
        text = given[path]
        if not isinstance(text, str):
            reading.skipped.append({"file": path, "why": "not text"})
            continue
        size = len(text.encode("utf-8", errors="replace"))
        if size > MAX_FILE_BYTES:
            reading.skipped.append({"file": path, "why": f"larger than {MAX_FILE_BYTES // 1024} KB; not opened"})
            continue
        if total + size > MAX_TOTAL_BYTES:
            reading.cut = True
            break
        total += size
        _read_one(path, kind, text, reading, tmdl)
    if tmdl:
        _read_tmdl(tmdl, reading)
    return reading


def _read_one(path: str, kind: str, text: str, reading: Reading, tmdl: dict) -> None:
    reading.files_read.append(path)
    reading.kinds.setdefault(kind, []).append(path)
    if kind == "tmdl":
        tmdl[path] = text
        return
    try:
        data = load_yaml(text)
    except YamlRefused as e:
        reading.not_read.append({"file": path, "line": e.line, "what": "the whole file", "why": e.why})
        return
    except (ValueError, IndexError, RecursionError):
        reading.not_read.append({"file": path, "line": 0, "what": "the whole file", "why": "YAML this reader does not follow"})
        return
    (_read_project if kind == "dbt_project" else _read_dbt)(path, data, reading)


def read_dir(root: str) -> Reading:
    """A local folder (the local stdio server's repo_path): walked without following links; refused and hidden folders
    are never entered, a file is opened only when its kind is read and its size is under MAX_FILE_BYTES."""
    from .infer import PlanInputError
    base = os.path.realpath(os.path.expanduser(str(root)))
    if not os.path.isdir(base):
        raise PlanInputError(f"repo_path: {root!r} is not a folder on this machine")
    reading = Reading()
    tmdl: dict[str, str] = {}
    seen = total = 0
    for here, dirs, names in os.walk(base, followlinks=False):
        rel_here = os.path.relpath(here, base).replace("\\", "/")
        rel_here = "" if rel_here == "." else rel_here + "/"
        keep = []
        for d in sorted(dirs):
            why = refused(rel_here + d + "/x")
            if why:
                reading.refused.append({"file": rel_here + d + "/", "why": why})
            elif d.startswith("."):
                reading.skipped.append({"file": rel_here + d + "/", "why": "a hidden folder; not entered"})
            elif not os.path.islink(os.path.join(here, d)):
                keep.append(d)
        dirs[:] = keep
        for name in sorted(names):
            rel = rel_here + name
            why = refused(rel)
            if why:
                reading.refused.append({"file": rel, "why": why})
                continue
            kind = _kind(rel)
            if kind is None:
                continue                                   # not listed one by one: a repository holds many such files
            full = os.path.join(here, name)
            if os.path.islink(full) or not os.path.isfile(full):
                reading.skipped.append({"file": rel, "why": "a link; not followed"})
                continue
            seen += 1
            if seen > MAX_FILES:
                reading.cut = True
                break
            size = os.path.getsize(full)
            if size > MAX_FILE_BYTES:
                reading.skipped.append({"file": rel, "why": f"larger than {MAX_FILE_BYTES // 1024} KB; not opened"})
                continue
            if total + size > MAX_TOTAL_BYTES:
                reading.cut = True
                break
            total += size
            with open(full, encoding="utf-8", errors="replace") as fh:
                text = fh.read(MAX_FILE_BYTES + 1)
            _read_one(rel, kind, text, reading, tmdl)
        if reading.cut:
            break
    if tmdl:
        _read_tmdl(tmdl, reading)
    return reading


# ------------------------------------------------------------------ the hints object --------------------------------

def _resolve_source(rel: dict, reading: Reading) -> dict:
    """A source('a', 'b') named in a test, with the identifier and schema its source declares when it was read."""
    if rel.get("kind") != "source":
        return rel
    known = reading.sources.get(f"{rel['source']}.{rel['name']}".lower())
    if known:
        return {k: known[k] for k in ("kind", "source", "name", "identifier", "schema")}
    return {**rel, "identifier": rel.get("identifier") or rel["name"], "schema": rel.get("schema") or rel["source"]}


def hints(reading: Reading) -> dict:
    """The declarations that can go into a plan: keys (a column with unique and not_null, or a TMDL isKey) and links
    (dbt relationships, TMDL relationships), each with where it was declared. Conditional (`where`) and switched-off
    tests stay out and are listed by declarations(). No file text."""
    by_col: dict[tuple, dict] = {}
    for t in reading.columns_tested:
        if t["where"] or not t["enabled"]:
            continue
        key = (_rid(t["relation"]), t["column"].lower())
        e = by_col.setdefault(key, {"relation": t["relation"], "column": t["column"], "tests": {}})
        e["tests"].setdefault(t["test"], []).append({"kind": f"dbt test {t['test']}", "file": t["file"], "line": t["line"],
                                                     **({"severity": t["severity"]} if t.get("severity") else {})})
    keys = []
    for e in by_col.values():
        if "unique" in e["tests"] and "not_null" in e["tests"]:
            keys.append({"relation": _resolve_source(e["relation"], reading), "columns": [e["column"]],
                         "declared": e["tests"]["unique"] + e["tests"]["not_null"]})
    for k in reading.tmdl_keys:
        keys.append({"relation": k["relation"], "columns": list(k["columns"]), "declared": list(k["declared"])})
    links = []
    for ln in reading.links:
        if ln["where"] or not ln["enabled"]:
            continue
        links.append({"source": _resolve_source(ln["source"], reading), "source_cols": list(ln["source_cols"]),
                      "target": _resolve_source(ln["target"], reading), "target_cols": list(ln["target_cols"]),
                      "declared": list(ln["declared"])})
    return {"format": FORMAT, "keys": keys, "links": links,
            "files": len(reading.files_read), "provenance": PROVENANCE}


def declarations(reading: Reading) -> dict:
    """What analyze_repo lists: every key and link declaration, the ones left out of the hints with why (a `where`, a
    switched-off test, unique without not_null), accepted_values counted, exposures and dbt_project.yml."""
    h = hints(reading)
    left = []
    for t in reading.columns_tested:
        if t["where"] or not t["enabled"]:
            left.append({"declared": f"dbt test {t['test']} on {_rel_label(t['relation'])}.{t['column']}", "file": t["file"],
                         "line": t["line"], "why": "a conditional test (where): never applied as a plain key" if t["where"] else "switched off (enabled: false)"})
    for ln in reading.links:
        if ln["where"] or not ln["enabled"]:
            d = ln["declared"][0]
            left.append({"declared": f"{d['kind']} {_rel_label(ln['source'])}.{'+'.join(ln['source_cols'])} -> {_rel_label(ln['target'])}",
                         "file": d["file"], "line": d["line"],
                         "why": "a conditional test (where): a link that holds only for some rows is not put in the plan"
                                if ln["where"] else "switched off (enabled: false)"})
    tested: dict[tuple, set] = {}
    lines: dict[tuple, tuple] = {}
    for t in reading.columns_tested:
        if not t["where"] and t["enabled"]:
            k = (_rid(t["relation"]), t["column"].lower())
            tested.setdefault(k, set()).add(t["test"])
            lines.setdefault(k, (t["file"], t["line"], t["relation"], t["column"]))
    for k, tests in tested.items():
        if tests == {"unique"}:
            f, line, rel, col = lines[k]
            left.append({"declared": f"dbt test unique on {_rel_label(rel)}.{col}", "file": f, "line": line,
                         "why": "unique without not_null: not read as a key"})
    return {"keys": [{**_show(k["relation"]), "columns": k["columns"], "declared_in": k["declared"]} for k in h["keys"]],
            "links": [{"source": _rel_label(x["source"]), "source_cols": x["source_cols"], "target": _rel_label(x["target"]),
                       "target_cols": x["target_cols"], "declared_in": x["declared"]} for x in h["links"]],
            "left_out": left,
            "accepted_values": [{"declared_on": _rel_label(a["relation"]), "column": a["column"], "values": a["values"],
                                 "file": a["file"], "line": a["line"], "counted": False} for a in reading.accepted_values],
            "exposures": reading.exposures, "dbt_projects": reading.projects}


def _show(rel: dict) -> dict:
    return {"declared_on": _rel_label(rel)}


def _rid(rel: dict) -> str:
    if rel.get("kind") == "source":
        return f"source:{rel.get('source')}.{rel.get('name')}".lower()
    if rel.get("kind") == "tmdl":
        return f"tmdl:{rel.get('model')}:{rel.get('name')}".lower()
    return f"model:{rel.get('name')}".lower()


def parse_hints(obj) -> dict:
    """A hints object as analyze_repo answered it, checked: its shape, its size, and names that are text. Anything
    else is refused with why (PlanInputError, kind bad_input)."""
    from .infer import PlanInputError
    if isinstance(obj, str):
        import json
        try:
            obj = json.loads(obj)
        except ValueError:
            raise PlanInputError("repo_hints: not JSON; pass the hints object analyze_repo answered") from None
    if not isinstance(obj, dict) or obj.get("format") != FORMAT:
        raise PlanInputError(f"repo_hints: pass the hints object analyze_repo answered (format {FORMAT})")
    keys, links = obj.get("keys") or [], obj.get("links") or []
    if not isinstance(keys, list) or not isinstance(links, list) or len(keys) + len(links) > MAX_ENTRIES:
        raise PlanInputError(f"repo_hints: keys and links must be lists of at most {MAX_ENTRIES} entries together")

    def rel(r, where):
        if not isinstance(r, dict) or r.get("kind") not in ("source", "model", "tmdl") or not isinstance(r.get("name"), str):
            raise PlanInputError(f"repo_hints: {where} is not a relation analyze_repo writes")
        return {k: str(v)[:300] for k, v in r.items() if k in ("kind", "source", "name", "identifier", "schema", "model", "table")
                and isinstance(v, (str, int))}

    def cols(c, where):
        if not isinstance(c, list) or not c or not all(isinstance(x, str) and x for x in c) or len(c) > 16:
            raise PlanInputError(f"repo_hints: {where} must be a list of column names")
        return [x[:300] for x in c]

    def decl(d):
        out = []
        for x in (d if isinstance(d, list) else [])[:20]:
            if isinstance(x, dict):
                out.append({"kind": str(x.get("kind", ""))[:60], "file": str(x.get("file", ""))[:500],
                            "line": int(x["line"]) if isinstance(x.get("line"), int) else 0,
                            **{k: str(x[k])[:60] for k in ("cardinality", "note", "severity") if isinstance(x.get(k), str)}})
        return out or [{"kind": "repo declaration", "file": "", "line": 0}]
    return {"format": FORMAT,
            "keys": [{"relation": rel(k.get("relation") if isinstance(k, dict) else None, f"keys[{i}].relation"),
                      "columns": cols(k.get("columns"), f"keys[{i}].columns"), "declared": decl(k.get("declared"))}
                     for i, k in enumerate(keys)],
            "links": [{"source": rel(x.get("source") if isinstance(x, dict) else None, f"links[{i}].source"),
                       "source_cols": cols(x.get("source_cols"), f"links[{i}].source_cols"),
                       "target": rel(x.get("target"), f"links[{i}].target"),
                       "target_cols": cols(x.get("target_cols"), f"links[{i}].target_cols"), "declared": decl(x.get("declared"))}
                      for i, x in enumerate(links)]}


# ------------------------------------------------------------------ names: declarations to the source's tables -----

_KIND_WORDS = ("stg", "staging", "int", "intermediate", "base", "fct", "fact", "dim", "dimension", "mart", "rpt", "obt", "src", "raw",
               "bronze", "silver", "gold", "landing", "tbl", "vw")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _cleaned(name: str) -> str:
    """A dbt or model name without its kind and layer words: stg_shop__customers -> customers (dbt's
    `stg_<source>__<entity>`), fct_orders -> orders, dim_customer -> customer."""
    n = str(name).split(".")[-1]
    if "__" in n:
        n = n.rsplit("__", 1)[1]
    words = [w for w in re.split(r"[^A-Za-z0-9]+", n) if w]
    while len(words) > 1 and words[0].lower() in _KIND_WORDS:
        words = words[1:]
    return "_".join(words)


def _singular(n: str) -> set[str]:
    from .infer import _singulars
    return {_norm(x) for x in _singulars(n)} | {_norm(n)}


def _names_of(rel: dict) -> list[str]:
    if rel["kind"] == "source":
        return [x for x in (rel.get("identifier"), rel.get("name")) if x]
    if rel["kind"] == "tmdl":
        return [x for x in (rel.get("table"), rel.get("name")) if x]
    return [rel["name"]]


class _Matcher:
    """Which table of the schema a declared relation is, and which column a declared column is. Strongest first: the
    name as it is (no case), the name without separators, the name without kind and layer words (stg_, fct_, `shop__`),
    then singular and plural. Two tables at the same strength: not matched, listed."""

    def __init__(self, schema):
        self.schema = schema
        self.levels: list[dict[str, list[str]]] = [{}, {}, {}, {}]
        for t in schema:
            forms = [{t.name.lower()}, {_norm(t.name)}, {_norm(_cleaned(t.name))}, _singular(_cleaned(t.name))]
            for lvl, fs in enumerate(forms):
                for f in fs:
                    if f and t.name not in self.levels[lvl].setdefault(f, []):
                        self.levels[lvl][f].append(t.name)

    def table(self, rel: dict) -> tuple[str | None, str]:
        for lvl in range(4):
            hits: list[str] = []
            for n in _names_of(rel):
                forms = [{n.lower()}, {_norm(n)}, {_norm(_cleaned(n))}, _singular(_cleaned(n))][lvl]
                for f in forms:
                    hits += [h for h in self.levels[lvl].get(f, []) if h not in hits]
            if len(hits) == 1:
                return hits[0], ["the same name", "the same name without case or separators",
                                 "the name without its kind and layer words", "singular or plural of that name"][lvl]
            if len(hits) > 1:
                return None, f"{len(hits)} tables answer to {_rel_label(rel)} equally well ({', '.join(sorted(hits))}); not matched"
        return None, f"no table of schema {self.schema.schema} answers to {_rel_label(rel)}"

    def column(self, table: str, col: str) -> str | None:
        t = self.schema[table]
        for c in t.columns:
            if c.name.lower() == col.lower():
                return c.name
        hits = [c.name for c in t.columns if _norm(c.name) == _norm(col)]
        return hits[0] if len(hits) == 1 else None


def resolve(schema, h: dict) -> dict:
    """The hints in the schema's spelling: {keys: [{table, columns, declared, declared_on, how}], links: [...],
    unmatched: [{declared, declared_on, file, line, why}]}."""
    m = _Matcher(schema)
    out = {"keys": [], "links": [], "unmatched": []}

    def where(d):
        return {"file": d[0]["file"], "line": d[0]["line"]} if d else {}

    for k in h.get("keys", []):
        t, how = m.table(k["relation"])
        what = f"key {_rel_label(k['relation'])}.{'+'.join(k['columns'])}"
        if t is None:
            out["unmatched"].append({"declared": what, **where(k["declared"]), "why": how})
            continue
        cols = [m.column(t, c) for c in k["columns"]]
        if None in cols:
            miss = [c for c, x in zip(k["columns"], cols) if x is None]
            out["unmatched"].append({"declared": what, **where(k["declared"]), "table": t,
                                     "why": f"{t} has no column {', '.join(miss)} (renamed in a model? the model's SQL is not read)"})
            continue
        out["keys"].append({"table": t, "columns": cols, "declared": k["declared"], "declared_on": _rel_label(k["relation"]),
                            "same_name": _norm(_names_of(k["relation"])[0]) == _norm(t), "how": how})
    for x in h.get("links", []):
        s, how_s = m.table(x["source"])
        t, how_t = m.table(x["target"])
        what = f"link {_rel_label(x['source'])}.{'+'.join(x['source_cols'])} -> {_rel_label(x['target'])}.{'+'.join(x['target_cols'])}"
        if s is None or t is None:
            out["unmatched"].append({"declared": what, **where(x["declared"]), "why": how_s if s is None else how_t})
            continue
        sc = [m.column(s, c) for c in x["source_cols"]]
        tc = [m.column(t, c) for c in x["target_cols"]]
        if None in sc or None in tc:
            miss = [f"{s}.{c}" for c, v in zip(x["source_cols"], sc) if v is None] + [f"{t}.{c}" for c, v in zip(x["target_cols"], tc) if v is None]
            out["unmatched"].append({"declared": what, **where(x["declared"]),
                                     "why": f"no column {', '.join(miss)} (renamed in a model? the model's SQL is not read)"})
            continue
        if s == t and [c.lower() for c in sc] == [c.lower() for c in tc]:
            out["unmatched"].append({"declared": what, **where(x["declared"]), "why": "a column pointing at itself"})
            continue
        out["links"].append({"source": s, "source_cols": sc, "target": t, "target_cols": tc, "declared": x["declared"],
                             "declared_on": f"{_rel_label(x['source'])} -> {_rel_label(x['target'])}",
                             "same_name": _norm(_names_of(x["source"])[0]) == _norm(s) and _norm(_names_of(x["target"])[0]) == _norm(t)})
    return out


# ------------------------------------------------------------------ the plan -----------------------------------------

LOWER_KEY_RULES = ("K2", "K4", "K5", "K6")              # with the pack rule: what a repo declaration ranks above
LOWER_LINK_RULES = ("R1", "R2", "R3", "R4", "R5", "R6")
_ROWS = ("execute", "sample", "max_queries", "profile", "profile_queries")


def _merge(entries: list[dict], key) -> list[dict]:
    """Declarations of the same key or link from several files or kinds: one entry, every place it was declared."""
    out: dict = {}
    for e in entries:
        k = key(e)
        if k in out:
            out[k]["declared"] = out[k]["declared"] + [d for d in e["declared"] if d not in out[k]["declared"]]
            out[k]["declared_on"] = out[k]["declared_on"] if e["declared_on"] in out[k]["declared_on"] else out[k]["declared_on"] + "; " + e["declared_on"]
            out[k]["same_name"] = out[k]["same_name"] and e["same_name"]
        else:
            out[k] = dict(e)
    return list(out.values())


def _where(d: list[dict]) -> str:
    return "; ".join(f"{x['kind']} {x['file']}:{x['line']}" for x in d)


def plan_with(schema, h, make, keys=None, confirmed=None, **kwargs):
    """The plan with the repo's declarations at their place in the order (module docstring). `make(schema, keys,
    confirmed, **kwargs)` is the planner the tool uses anyway (infer.plan, or csn's and the decisions' around it).
    Without hints it is called once, as before. With hints: once by names only (no rows counted; SAP DDIC rows read
    when the schema holds them) to see what the upper rules say, then with the declarations that are left as keys and
    confirmed links. Every key and link from the repo carries RULE and its files and lines; plan.repo_hints is the
    report."""
    if not h:
        return make(schema, keys, confirmed, **kwargs)
    from .infer import PACK_RULE
    res = resolve(schema, h)
    first_kw = {k: v for k, v in kwargs.items() if k not in _ROWS}
    if kwargs.get("execute") is not None:
        from . import ddic
        if ddic.present(schema):
            first_kw["declared"] = kwargs["execute"]
    first = make(schema, keys, confirmed, **first_kw)
    lower_keys = LOWER_KEY_RULES + (PACK_RULE,)
    lower_links = LOWER_LINK_RULES + (PACK_RULE,)
    not_applied, agrees = [], []

    def label(rule: str) -> str:
        return first.label(rule) if hasattr(first, "label") else rule

    # keys
    by_table: dict[str, list[dict]] = {}
    for k in _merge(res["keys"], lambda e: (e["table"], tuple(c.lower() for c in e["columns"]))):
        by_table.setdefault(k["table"], []).append(k)
    repo_keys: dict[str, dict] = {}
    for t, cands in by_table.items():
        have = first.keys.get(t)
        if have and have[1] not in lower_keys:
            for k in cands:
                same = [c.lower() for c in k["columns"]] == [c.lower() for c in have[0]]
                (agrees if same else not_applied).append(
                    {"kind": "key", "table": t, "columns": k["columns"], "declared_in": k["declared"], "declared_on": k["declared_on"],
                     "why": (f"the plan's key comes from {label(have[1])} ({'+'.join(have[0])}), which ranks above a repo declaration"
                             + (" and says the same" if same else ""))})
            continue
        if len(cands) > 1:
            fits = [k for k in cands if have and [c.lower() for c in k["columns"]] == [c.lower() for c in have[0]]]
            if len(fits) != 1:
                for k in cands:
                    not_applied.append({"kind": "key", "table": t, "columns": k["columns"], "declared_in": k["declared"],
                                        "declared_on": k["declared_on"],
                                        "why": f"{len(cands)} different keys are declared for {t} "
                                               f"({', '.join('+'.join(x['columns']) for x in cands)}); which is the key is for a person to say"})
                continue
            cands = fits
        k = cands[0]
        if have:
            k = {**k, "replaces": f"{label(have[1])} {'+'.join(have[0])}"} if [c.lower() for c in k["columns"]] != [c.lower() for c in have[0]] else k
        repo_keys[t] = k
    final_key = {t: [c.lower() for c in v[0]] for t, v in first.keys.items()}
    final_key.update({t: [c.lower() for c in k["columns"]] for t, k in repo_keys.items()})

    # links
    upper_links = {}
    lower_by_cols = {}
    for r in first.relationships:
        k = (r.source, tuple(c.lower() for c in r.source_cols))
        if r.rule in lower_links:
            lower_by_cols.setdefault(k, []).append(r)
        else:
            upper_links.setdefault(k, []).append(r)
    merged = _merge(res["links"], lambda e: (e["source"], tuple(c.lower() for c in e["source_cols"]), e["target"],
                                             tuple(c.lower() for c in e["target_cols"])))
    per_cols: dict[tuple, list[dict]] = {}
    for x in merged:
        per_cols.setdefault((x["source"], tuple(c.lower() for c in x["source_cols"])), []).append(x)
    repo_links = []
    for cols_key, xs in per_cols.items():
        def entry(x, why):
            return {"kind": "link", "source": x["source"], "source_cols": x["source_cols"], "target": x["target"],
                    "target_cols": x["target_cols"], "declared_in": x["declared"], "declared_on": x["declared_on"], "why": why}
        if cols_key in upper_links:
            for x in xs:
                u = upper_links[cols_key][0]
                same = u.target == x["target"] and [c.lower() for c in u.target_cols] == [c.lower() for c in x["target_cols"]]
                (agrees if same else not_applied).append(entry(x, f"the plan links {u.source}.{'+'.join(u.source_cols)} by "
                                                                  f"{label(u.rule)} (-> {u.target}), which ranks above a repo declaration"
                                                                  + (" and says the same" if same else "")))
            continue
        if len(xs) > 1:
            for x in xs:
                not_applied.append(entry(x, f"the repo declares {x['source']}.{'+'.join(x['source_cols'])} to point at "
                                            f"{len(xs)} different tables or columns ({', '.join(y['target'] + '.' + '+'.join(y['target_cols']) for y in xs)}); "
                                            "which one is for a person to say"))
            continue
        x = xs[0]
        want = final_key.get(x["target"])
        if want is None or sorted(want) != sorted(c.lower() for c in x["target_cols"]):
            not_applied.append(entry(x, f"{'+'.join(x['target_cols'])} is not {x['target']}'s whole key in this plan "
                                        f"({'+'.join(want) if want else 'no key'}): not a key join; declare the key "
                                        "(unique and not_null) or confirm the link yourself"))
            continue
        order = [next(i for i, c in enumerate(x["target_cols"]) if c.lower() == w) for w in want]
        x = {**x, "source_cols": [x["source_cols"][i] for i in order], "target_cols": [x["target_cols"][i] for i in order]}
        low = lower_by_cols.get(cols_key)
        if low and not any(r.target == x["target"] for r in low):
            x["replaces"] = "; ".join(f"{label(r.rule)} -> {r.target}" for r in low)
        repo_links.append(x)

    given_keys = {str(t).lower() for t in (keys or {})}
    k2 = {**{t: k["columns"] for t, k in repo_keys.items() if t.lower() not in given_keys}, **(keys or {})}
    c2 = list(confirmed or []) + [{"source": x["source"], "source_cols": x["source_cols"], "target": x["target"],
                                   "target_cols": x["target_cols"]} for x in repo_links]
    p = make(schema, k2, c2, **kwargs)
    applied_keys, applied_links = [], []
    for t, k in repo_keys.items():
        if t in p.keys and p.keys[t][1] == "K1" and [c.lower() for c in p.keys[t][0]] == [c.lower() for c in k["columns"]]:
            p.keys[t] = (p.keys[t][0], RULE)
            applied_keys.append({"table": t, "columns": p.keys[t][0], "rule": RULE, "declared_in": k["declared"],
                                 "declared_on": k["declared_on"], "counted_on": f"{schema.schema}.{t}",
                                 **({"replaces": k["replaces"]} if k.get("replaces") else {})})
        else:
            not_applied.append({"kind": "key", "table": t, "columns": k["columns"], "declared_in": k["declared"],
                                "declared_on": k["declared_on"], "why": "a rule above it gave this table its key in the plan"})
    ours = {(x["source"], tuple(c.lower() for c in x["source_cols"]), x["target"]): x for x in repo_links}
    given = {(str(c.get("source", "")).lower(), tuple(str(s).lower() for s in c.get("source_cols") or [])) for c in confirmed or []}
    for rel in p.relationships:
        x = ours.get(rel.key)
        if x is not None and rel.rule == "confirmed" and (rel.source.lower(), tuple(c.lower() for c in rel.source_cols)) not in given:
            rel.rule = RULE
            rel.note = f"{PROVENANCE}: {_where(x['declared'])}" + (f" (declared on {x['declared_on']})" if not x["same_name"] else "")
            applied_links.append({"source": rel.source, "source_cols": rel.source_cols, "target": rel.target,
                                  "target_cols": rel.target_cols, "rule": RULE, "declared_in": x["declared"],
                                  "declared_on": x["declared_on"], "counted_on": f"{schema.schema}.{rel.source} -> {schema.schema}.{rel.target}",
                                  **({"replaces": x["replaces"]} if x.get("replaces") else {})})
            del ours[rel.key]
    for x in ours.values():
        not_applied.append({"kind": "link", "source": x["source"], "source_cols": x["source_cols"], "target": x["target"],
                            "target_cols": x["target_cols"], "declared_in": x["declared"], "declared_on": x["declared_on"],
                            "why": "a rule above it took this link out of the plan (a team decision, or a key given by the caller)"})
    p.repo_hints = {"rule": RULE, "provenance": PROVENANCE, "status": STATUS,
                    "keys": applied_keys, "links": applied_links, "agrees": agrees, "not_applied": not_applied,
                    "unmatched": res["unmatched"],
                    "order": "below the database's own keys, the caller's keys and confirmed links, the team's decisions and the "
                             "system's metadata (CSN, SAP DDIC, Dataverse, Snowflake and Databricks metadata); above the "
                             "knowledge packs and the name rules"}
    return p


def digest(p, limit: int = 60) -> dict | None:
    """plan_backend's `repo` section: what went into the plan from the repo, with file and line; None without hints."""
    r = getattr(p, "repo_hints", None)
    if not r:
        return None
    out = {"rule": r["rule"], "provenance": r["provenance"], "status": r["status"],
           "keys": r["keys"][:limit], "links": r["links"][:limit], "agrees": r["agrees"][:limit],
           "not_applied": r["not_applied"][:limit], "unmatched": r["unmatched"][:limit], "order": r["order"]}
    if any(len(r[k]) > limit for k in ("keys", "links", "agrees", "not_applied", "unmatched")):
        out["cut"] = f"the first {limit} of each list are shown"
    return out


def summary_line(p) -> str | None:
    r = getattr(p, "repo_hints", None)
    if not r:
        return None
    return (f"{len(r['keys'])} key(s) and {len(r['links'])} link(s) declared in the repo put in the plan (rule \"{RULE}\"; "
            f"declared, not counted: validate_plan counts them), {len(r['agrees'])} agreeing with a rule above, "
            f"{len(r['not_applied'])} not applied, {len(r['unmatched'])} not matched to a table — see repo")


# ------------------------------------------------------------------ code says, data says ----------------------------

NULL_NOTE = "dbt's relationships test leaves out rows where the column is empty (NULL), and so does this count"
AGE_NOTE = "the files' age is not known (given as files or a folder, with no commit)"


def compare(p, validation: dict) -> dict | None:
    """validate_plan's `repo` section: per declaration from the repo, what the code says next to what the rows say,
    with the counts, where it was declared and where it was counted. No score: held, did not hold, or not counted."""
    r = getattr(p, "repo_hints", None)
    if not r:
        return None
    keys = {k["table"]: k for k in validation.get("keys") or []}
    rels = {(x["source"], tuple(c.lower() for c in x["columns"]), x["target"]): x for x in validation.get("relationships") or []}
    rows, n_held, n_not, n_none = [], 0, 0, 0
    for k in r["keys"]:
        got = keys.get(k["table"])
        status = "not counted" if got is None or "verdict" not in got else (
            "held" if str(got["verdict"]).startswith("unique in all") else "did not hold")
        entry = {"item": f"key:{k['table']}", "code_says": f"{'+'.join(k['columns'])} is unique and never empty",
                 "declared_in": k["declared_in"], "declared_on": k["declared_on"], "counted_on": k["counted_on"],
                 "data_says": got.get("verdict") if got else "not counted in this call (see not_counted)",
                 "counts": {x: got[x] for x in ("rows", "distinct", "nulls") if got and x in got}, "status": status}
        rows.append(entry)
    for x in r["links"]:
        got = rels.get((x["source"], tuple(c.lower() for c in x["source_cols"]), x["target"]))
        status = "not counted" if got is None or "verdict" not in got else (
            "held" if str(got["verdict"]).startswith("holds for all") else "did not hold")
        entry = {"item": f"link:{x['source']}.{'+'.join(x['source_cols'])} -> {x['target']}",
                 "code_says": f"{x['source']}.{'+'.join(x['source_cols'])} points at {x['target']}.{'+'.join(x['target_cols'])}",
                 "declared_in": x["declared_in"], "declared_on": x["declared_on"], "counted_on": x["counted_on"],
                 "data_says": got.get("verdict") if got else "not counted in this call (see not_counted)",
                 "counts": {k2: got[k2] for k2 in ("rows_with_value", "orphans") if got and k2 in got}, "status": status}
        rows.append(entry)
    for e in rows:
        if e["status"] == "held":
            n_held += 1
        elif e["status"] == "did not hold":
            n_not += 1
            why = [f"declared on {e['declared_on']}, counted on {e['counted_on']}: a model can filter or de-duplicate rows "
                   "the table still holds", AGE_NOTE]
            if e["item"].startswith("link:") and any(d["kind"] == "dbt test relationships" for d in e["declared_in"]):
                why.append(NULL_NOTE)
            e["why_they_can_differ"] = why
        else:
            n_none += 1
    return {"rule": RULE, "status": STATUS,
            "counts": {"declarations": len(rows), "held": n_held, "did_not_hold": n_not, "not_counted": n_none},
            "differences": [e for e in rows if e["status"] == "did not hold"][:MAX_LISTED],
            "items": rows[:MAX_LISTED],
            "words": "\"Did not hold\" means the rows differ from what the files declare; it does not say which one is right."}


# ------------------------------------------------------------------ analyze_repo's answer ----------------------------

def analyze(reading: Reading, schema=None) -> dict:
    """analyze_repo's answer: what was read, every declaration with file and line, what was not read and why, the
    match to the source's tables when a schema is given, and the hints object for plan_backend and validate_plan."""
    h = hints(reading)
    out = {"read": {"files": len(reading.files_read), "dbt_files": len(reading.kinds.get("dbt", [])),
                    "dbt_project_files": len(reading.kinds.get("dbt_project", [])), "tmdl_files": len(reading.kinds.get("tmdl", [])),
                    **({"cut": f"stopped at {MAX_FILES} files or {MAX_TOTAL_BYTES // (1024 * 1024)} MB of text"} if reading.cut else {})},
           "status": STATUS, "provenance": PROVENANCE,
           "declarations": declarations(reading),
           "not_read": reading.not_read[:MAX_LISTED], "refused": reading.refused[:MAX_LISTED],
           "skipped": reading.skipped[:MAX_LISTED]}
    if schema is not None:
        res = resolve(schema, h)
        out["matched"] = {"schema": schema.schema,
                          "keys": [{"table": k["table"], "columns": k["columns"], "declared_on": k["declared_on"], "by": k["how"],
                                    "declared_in": k["declared"]} for k in res["keys"]][:MAX_LISTED],
                          "links": [{"source": x["source"], "source_cols": x["source_cols"], "target": x["target"],
                                     "target_cols": x["target_cols"], "declared_on": x["declared_on"], "declared_in": x["declared"]}
                                    for x in res["links"]][:MAX_LISTED]}
        out["unmatched"] = res["unmatched"][:MAX_LISTED]
    out["hints"] = h
    out["next"] = ("Pass hints as repo_hints to plan_backend (the plan with these declarations, rule \"repo declaration\") and to "
                   "validate_plan (each counted against the rows: code says, data says).")
    out["privacy"] = ("Names, paths and line numbers only, never a file's text; nothing was run, no Jinja rendered, and nothing "
                      "from these files is kept after this call.")
    return out


__all__ = ["RULE", "PROVENANCE", "FORMAT", "ENV", "PARAMS", "on", "listing", "refused", "load_yaml", "YamlRefused", "read",
           "read_dir", "hints", "declarations", "parse_hints", "resolve", "plan_with", "digest", "summary_line", "compare",
           "analyze", "Reading"]
