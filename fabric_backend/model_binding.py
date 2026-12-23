"""BIND1: does the model point where you think? Read-only, behind KRUSGRAPH_BIND1 (off by default).

After items are moved between workspaces (Dev, Test, Prod: a deployment pipeline, Git sync, fabric-cicd), the most
common error is a semantic model that still reads the tables of the workspace it came from, or a report still bound to
the model there. Both show numbers, just the wrong ones. This module reads, from the definitions alone, where a model
gets its tables and which model a report is bound to, and compares that with the workspace the item sits in. Nothing
here talks to Fabric; server.py hands in definitions it already reads for verify_build and plan_drift, with the
permission compare_semantic_model needs (getDefinition of a semantic model, docs/SCOPES.md).

What is read, from Microsoft Learn (read 22 December 2026):

- Direct Lake on OneLake: the shared expression calls `AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/
  <workspace-id>/<item-id>", [HierarchicalNavigation = true])`, also written with text parameters
  (`"https://onelake.dfs.fabric.microsoft.com/" & WorkspaceId & "/" & LakehouseId`, or one `OneLakeSourceUrl`), each
  `expression X = "<value>" meta [IsParameterQuery = true, ...]`
  (https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop, "Use M parameters with deployment
  pipelines"). The parameters are resolved here; an expression that is not one of these forms is "not told", never
  guessed.
- Direct Lake on SQL: `Sql.Database(<SQL analytics endpoint connection string>, "<lakehouse name or id>")`; "The first
  part of the SQL analytics endpoint connection string is always unique to a specific workspace"
  (https://learn.microsoft.com/en-us/fabric/fundamentals/understand-best-practices-fabric-cicd). The connection string
  is `<unique identifier>.datawarehouse.fabric.microsoft.com`
  (https://learn.microsoft.com/en-us/fabric/data-warehouse/how-to-connect). So a host is matched to a workspace only
  through a host Krusgraph already read for that workspace (the source's SQL endpoint); an unknown host differs from
  the model's workspace only when that workspace's host is known and is another one. direct-lake-develop also names a
  `OneLake.SqlAnalytics()` connector for Direct Lake on SQL without showing its arguments; it is not read here.
- A report's `definition.pbir`: `datasetReference.byPath.path` (a relative folder) or
  `datasetReference.byConnection.connectionString`, `Data Source="powerbi://api.powerbi.com/v1.0/myorg/[WorkspaceName]";
  initial catalog=[SemanticModelName];...;semanticmodelid=[SemanticModelId]`, or only `semanticmodelid=` through the
  REST API; version 1 adds `pbiModelDatabaseName` (the model's id). "When the semantic model and report share the same
  workspace, Fabric Git Integration always exports definitions with a byPath reference"
  (https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report), so byPath gives no line.

Workspace names are shown when the call already knows them (a workspace given by name); otherwise ids.
"""
from __future__ import annotations

import json
import os
import re

ENV = "KRUSGRAPH_BIND1"
_ON = {"1", "true", "yes", "on"}
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
DIFFERS, NOT_CHECKED = "differs", "not checked"
ONELAKE_HOST = "onelake.dfs.fabric.microsoft.com"


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(ENV, "0").strip().lower() in _ON


def is_id(value: str | None) -> bool:
    return bool(value) and bool(_GUID.match(str(value).strip()))


# ------------------------------------------------------------------ M text: literals, parameters, concatenation --------

_STR = r'"(?:[^"]|"")*"'
_NAME = r'(?:#"(?:[^"]|"")*"|[A-Za-z_][A-Za-z0-9_.]*)'
_TERM = rf"(?:{_STR}|{_NAME})"
_ARG = rf"{_TERM}(?:\s*&\s*{_TERM})*"
_PARAM = re.compile(r"^\s*expression\s+('(?:[^']|'')+'|[^\s=]+)\s*=\s*(" + _STR + r")\s*meta\s*\[([^\]]*)\]", re.M)
_EXPR = re.compile(r"^\s*expression\s+('(?:[^']|'')+'|[^\s=]+)\s*=", re.M)
_SQL_CALL = re.compile(r"\bSql\.Database\s*\(", re.I)
_LAKE_CALL = re.compile(r"\bAzureStorage\.DataLake\s*\(", re.I)
_SQL_ARGS = re.compile(rf"\s*({_ARG})\s*,\s*({_ARG})\s*[,)]")
_LAKE_ARGS = re.compile(rf"\s*({_ARG})\s*[,)]")


def _unq(name: str) -> str:
    name = name.strip()
    if name.startswith("'") and name.endswith("'"):
        return name[1:-1].replace("''", "'")
    if name.startswith('#"') and name.endswith('"'):
        return name[2:-1].replace('""', '"')
    return name


def parameters(text: str) -> dict[str, str]:
    """{name: value} of the text parameters (`expression X = "v" meta [IsParameterQuery = true, ...]`)."""
    out = {}
    for m in _PARAM.finditer(text):
        if re.search(r"IsParameterQuery\s*=\s*true", m.group(3), re.I):
            out[_unq(m.group(1))] = m.group(2)[1:-1].replace('""', '"')
    return out


def _value(arg: str, params: dict[str, str]) -> str | None:
    """The text an M argument comes to: literals and known parameters joined by &; None when a part is not known."""
    out = []
    for term in re.findall(_TERM, arg):
        if term.startswith('"'):
            out.append(term[1:-1].replace('""', '"'))
        elif _unq(term) in params:
            out.append(params[_unq(term)])
        else:
            return None
    return "".join(out)


def _expression_at(text: str, pos: int) -> str:
    name = ""
    for m in _EXPR.finditer(text):
        if m.start() > pos:
            break
        name = _unq(m.group(1))
    return name


def onelake_target(url: str) -> tuple[str, str] | None:
    """`https://onelake.dfs.fabric.microsoft.com/<workspace>/<item>[/...]` -> (workspace, item); None otherwise."""
    m = re.match(r"^\s*(?:abfss?|https?)://([^/]+)/([^/?#]+)/([^/?#]+)", url or "", re.I)
    if not m or m.group(1).lower().split("@")[-1] != ONELAKE_HOST:
        return None
    return m.group(2), m.group(3)


def model_sources(parts: dict[str, str]) -> list[dict]:
    """Where a model's Direct Lake expressions read: [{connector, expression, workspace, item, host, told}] from its TMDL
    files. `told` is False when the argument uses something other than literals and text parameters."""
    texts = [parts[p] for p in sorted(parts) if str(p).endswith(".tmdl") and isinstance(parts[p], str)]
    params: dict[str, str] = {}
    for t in texts:
        params.update(parameters(t))
    out = []
    for t in texts:
        for c in _LAKE_CALL.finditer(t):
            m = _LAKE_ARGS.match(t, c.end())
            url = _value(m.group(1), params) if m else None
            target = onelake_target(url) if url is not None else None
            out.append({"connector": "onelake", "expression": _expression_at(t, c.start()), "host": None,
                        "workspace": target[0] if target else None, "item": target[1] if target else None,
                        "told": target is not None, "text": t[c.start():c.start() + 160].split("\n")[0].strip()})
        for c in _SQL_CALL.finditer(t):
            m = _SQL_ARGS.match(t, c.end())
            host, db = (_value(m.group(1), params), _value(m.group(2), params)) if m else (None, None)
            out.append({"connector": "sql", "expression": _expression_at(t, c.start()), "workspace": None,
                        "host": (host or "").strip().lower() or None, "item": db, "told": bool(host),
                        "text": t[c.start():c.start() + 160].split("\n")[0].strip()})
    return out


# ------------------------------------------------------------------ a report's model ----------------------------------

def report_target(parts: dict[str, str]) -> dict | None:
    """The model a report's definition.pbir names: {by: "path", path} or {by: "connection", model_id, workspace, model};
    None without a definition.pbir."""
    for path in sorted(parts):
        if not str(path).endswith("definition.pbir"):
            continue
        try:
            body = json.loads(parts[path])
        except (TypeError, ValueError):
            return None
        ref = (body or {}).get("datasetReference") or {}
        if isinstance(ref.get("byPath"), dict):
            return {"by": "path", "path": str(ref["byPath"].get("path") or "")}
        conn = ref.get("byConnection") or {}
        text = str(conn.get("connectionString") or "")
        mid = re.search(r"semanticmodelid\s*=\s*([0-9a-fA-F-]{36})", text, re.I)
        model_id = mid.group(1) if mid else str(conn.get("pbiModelDatabaseName") or "")
        ws = re.search(r"powerbi://[^/\"';]+/v1\.0/[^/\"';]+/([^\"';]+)", text, re.I)
        cat = re.search(r"initial catalog\s*=\s*\"?([^\";]+)", text, re.I)
        return {"by": "connection", "model_id": model_id.lower() if is_id(model_id) else "",
                "workspace": ws.group(1).strip() if ws else "", "model": cat.group(1).strip() if cat else ""}
    return None


# ------------------------------------------------------------------ the checks ----------------------------------------

def _label(ws_id: str, names: dict[str, str]) -> str:
    return (names or {}).get(str(ws_id).lower()) or str(ws_id)


def _line(kind: str, item: str, state: str, said: str, **more) -> dict:
    return {"item": item, "kind": kind, "check": "binding", "state": state, "said": said, **more}


def check_model(name: str, workspace_id: str, parts: dict[str, str], names: dict[str, str] | None = None,
                hosts: dict[str, str] | None = None, allowed: set[str] | None = None) -> list[dict]:
    """Lines for a model whose expressions read another workspace than `workspace_id` (where the model sits).
    `names` {workspace id: name} as far as known; `hosts` {SQL endpoint host: workspace id} as far as read; `allowed`
    other workspace ids the call named as the source's (a build in another workspace, as Create makes it). A model that
    reads its own workspace gives no line; one whose source cannot be told gives a "not checked" line."""
    names = {str(k).lower(): v for k, v in (names or {}).items() if v}
    hosts = {str(k).strip().lower(): str(v).lower() for k, v in (hosts or {}).items() if k}
    home = str(workspace_id).lower()
    ok = {home} | {str(a).lower() for a in (allowed or set())}
    ok_names = {names[w].lower() for w in ok if w in names}
    where = _label(home, names)
    home_hosts = {h for h, w in hosts.items() if w == home}
    out = []
    for s in model_sources(parts):
        item = s.get("item") or "?"
        reads = {k: s[k] for k in ("connector", "expression", "workspace", "item", "host") if s.get(k)}
        if not s["told"]:
            out.append(_line("semantic_model", name, NOT_CHECKED,
                             f"Where the semantic model {name} in workspace {where} reads from could not be told: the "
                             f"expression {s['expression'] or '?'} is not a literal or text parameter form ({s['text'][:80]}).",
                             reads=reads))
            continue
        if s["connector"] == "onelake":
            ws = s["workspace"]
            if is_id(ws):
                if ws.lower() in ok:
                    continue
                other = _label(ws, names)
            else:
                if ws.lower() in ok_names:
                    continue
                if not ok_names:                 # the model's workspace name is not known: a name is not compared with an id
                    out.append(_line("semantic_model", name, NOT_CHECKED,
                                     f"The semantic model {name} reads from workspace {ws} (item {item}) by name, and the name "
                                     f"of workspace {where} is not known in this call; give the workspace by name to compare.",
                                     reads=reads))
                    continue
                other = ws
            out.append(_line("semantic_model", name, DIFFERS,
                             f"The semantic model {name} in workspace {where} reads from workspace {other} (item {item}).",
                             reads=reads))
            continue
        host = s["host"]
        if host in hosts:
            if hosts[host] in ok:
                continue
            out.append(_line("semantic_model", name, DIFFERS,
                             f"The semantic model {name} in workspace {where} reads from workspace {_label(hosts[host], names)} "
                             f"(item {item}).", reads=reads))
        elif home_hosts:
            out.append(_line("semantic_model", name, DIFFERS,
                             f"The semantic model {name} in workspace {where} reads from another workspace (item {item}): its "
                             f"SQL endpoint {host} is not the one of workspace {where} ({sorted(home_hosts)[0]}), and a SQL "
                             "endpoint's connection string belongs to one workspace.", reads=reads))
        else:
            out.append(_line("semantic_model", name, NOT_CHECKED,
                             f"The semantic model {name} reads from the SQL endpoint {host} (item {item}); which workspace "
                             f"that is could not be told, as no SQL endpoint of workspace {where} was read in this call.",
                             reads=reads))
    return out


def check_report(name: str, workspace_id: str, parts: dict[str, str], model_workspaces: dict[str, str],
                 names: dict[str, str] | None = None, model_names: dict[str, str] | None = None) -> list[dict]:
    """Lines for a report bound to a model outside its own workspace. `model_workspaces` {model id: workspace id} for the
    models known (at least the report's own workspace's)."""
    names = {str(k).lower(): v for k, v in (names or {}).items() if v}
    home = str(workspace_id).lower()
    where = _label(home, names)
    target = report_target(parts)
    if not target or target["by"] == "path":
        return []
    mid = target["model_id"]
    known = {str(k).lower(): str(v).lower() for k, v in (model_workspaces or {}).items()}
    model = (model_names or {}).get(mid) or target["model"] or mid or "?"
    bound = {k: target[k] for k in ("model_id", "workspace", "model") if target.get(k)}
    if mid and known.get(mid) == home:
        return []
    if mid and mid in known:
        other = _label(known[mid], names)
    elif target["workspace"] and target["workspace"].lower() != str(names.get(home) or "").lower():
        other = target["workspace"]
    elif mid:
        return [_line("report", name, DIFFERS, f"The report {name} in workspace {where} is bound to the semantic model {model}, "
                                               f"which is not in workspace {where}.", bound_to=bound)]
    else:
        return [_line("report", name, NOT_CHECKED, f"Which semantic model the report {name} is bound to could not be told "
                                                   "from its definition.pbir.", bound_to=bound)]
    return [_line("report", name, DIFFERS, f"The report {name} in workspace {where} is bound to the semantic model {model} "
                                           f"in workspace {other}.", bound_to=bound)]


def is_krusgraph_model(display_name: str, parts: dict[str, str]) -> bool:
    """A model Krusgraph built under this name: a lineageTag in it is the one semantic_model._tag gives its expression
    or one of its tables."""
    from . import semantic_model as _sm
    from . import model_compare as _mc
    if not display_name:
        return False
    text = "\n".join(v for v in parts.values() if isinstance(v, str))
    if f"lineageTag: {_sm._tag(display_name, 'expression')}" in text:
        return True
    tables = _mc.from_tmdl(parts).get("tables", {})
    return any(t.get("lineage_tag") == _sm._tag(display_name, "table", n) for n, t in tables.items())


def block(lines: list[dict]) -> dict:
    """The answer's `bindings` block."""
    bad = [ln for ln in lines if ln["state"] == DIFFERS]
    said = (f"{len(bad)} item(s) read from or are bound to another workspace." if bad else
            "Every model and report checked reads from its own workspace." if not lines else
            "No item was found reading from another workspace; some could not be told.")
    out = {"switch": ENV, "said": said, "lines": lines}
    if bad:
        out["fix"] = ("Change the binding yourself (a deployment rule, a text parameter, or the expression in TMDL view); "
                      "Krusgraph changes no binding.")
    return out
