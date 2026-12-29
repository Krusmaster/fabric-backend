"""Round COACH1 (29 December 2026): the coach notices that a person does not get further, and offers up to three ways on.

coach.py reads the latest answer only, so the third "not found" got the same coaching as the first. With
KRUSGRAPH_STUCK_COACH=1 (off by default; it needs KRUSGRAPH_MCP_APPS, which is what adds the Coach block) this module
remembers, for a short while, that the same thing happened before. The Coach block then says so and offers A, B and C:
a label, one line on why, and a prompt in the person's own words. The cards show the same as buttons that put the prompt
in the chat. Fixed rules and fixed texts, no AI. The block states facts and options, never instructions to the model
(directory.py).

WHEN (`decide`), first match wins:
  waiting   rate_limited, throttled, capacity_starting, source_not_ready, or a create Fabric is still working on: a
            retry is the right thing, so the block says what to wait for and offers nothing else. A call with `check`
            (reading how a create went) or `resume_from` (the next part of a long check) is not counted at all.
  error     the same error kind from the same tool on the same target. The 2nd time when a repeat cannot help (a name, a
            permission, a capacity: nothing changes until somebody changes something); the 3rd time for the kinds that
            can pass by themselves (LATER: timeout, unreachable, ...), where one more try is reasonable. The target is as
            wide as the error (LEVEL): not_found counts per workspace, so three guessed source names are one problem.
            The tool succeeding on that target starts the count again.
  same_check  the same keys or links failed again with the same keys and confirmed links passed. The 2nd time for the very
            same call, the 3rd otherwise: a check and then its proposed fixes is the normal way.
  no_check  plans or drafts of one schema and no check against the rows: 4, or 3 when one of them was made twice.
  listing   5 listings without a source or schema being used, at least 2 of them seen before. Reading many workspaces
            once each is looking, not going round.
  repeat    the same call with the same answer the 3rd time, with nothing else done in between.

WHAT IS KEPT, and only in this process's memory: per person at most MAX_EVENTS entries for TTL seconds, at most
MAX_PEOPLE persons. The person is HMAC-SHA256 over tenant id and object id, as in usage_metrics.py, with a key drawn when
the process starts and never written down. An entry holds the time, the tool's name, the kind, and hashes with the same
key of the target, the arguments and the outcome. No name of a workspace, table or column, no argument, no answer. Nothing
goes to a store or a log. Two replicas count separately: the offer may come later, never wrongly.

Without a signed-in caller (stdio, the library, a server without sign-in) nothing is counted: such a process cannot tell
two people apart, and one person's trouble must not be told to another.

Names in a prompt come from the call or the answer and are untrusted: `name` keeps a short, plain one and gives up on
any other, so the prompt then says "this lakehouse".
"""
from __future__ import annotations

import contextvars
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from collections import OrderedDict

SWITCH = "KRUSGRAPH_STUCK_COACH"
TTL = 30 * 60
MAX_PEOPLE = 1000
MAX_EVENTS = 40
OPTIONS = 3
TEXT_MAX = 2000
NAME_MAX = 60

WAIT = ("rate_limited", "throttled", "capacity_starting", "source_not_ready")
LATER = ("timeout", "unreachable", "fabric_unavailable", "fabric_error", "sql_error", "unexpected", "time_limit")
# An answer that asks a person to decide, or that is about the plan of the operator: not a failure to coach.
NOT_COUNTED = ("upgrade", "trial_refused", "would_remove", "schema_ambiguous", "needs_confirmation", "switched_off")
# How wide the target of an error is: 0 the whole sign-in, 1 the workspace, 2 the source, 3 the schema (the default).
LEVEL = {"sign_in": 0, "mfa": 0, "consent": 0, "server_config": 0, "no_access": 1, "capacity": 1, "not_found": 1,
         "schema_not_found": 2, "unsupported": 1, "no_source": 1}
LISTING = ("list_workspaces", "list_sources", "list_tables")
DRAFTS = ("plan_backend", "ontology_draft", "semantic_model_draft", "gold_views_draft", "silver_notebook_draft",
          "domain_draft", "dbt_schema", "data_dictionary")
CHECKED_STEPS = ("check", "decide", "totals", "dry_run", "create", "done")
NOT_REPEATED = ("query_graphql", "verify_build", "cost_sweep")      # reading the same thing again is their use
VOLATILE = ("seq", "confirm_token", "confirm_expires", "confirm", "generated_at", "as_of", "seconds")

READ_ADDRESS: contextvars.ContextVar = contextvars.ContextVar("krusgraph_read_address", default=False)
identity = None                    # server._identity: the signed-in person of a call's context, or None

_KEY = secrets.token_bytes(32)
_ON = {"1", "true", "yes", "on"}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ the short memory ----------------------------------

def _hash(what: str, value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, default=str, ensure_ascii=False)
    return hmac.new(_KEY, f"{what}|{text}".encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:16]


def person(ctx) -> str | None:
    """The keyed hash of the call's signed-in person; None without one (nothing is counted then)."""
    who = identity(ctx) if identity is not None else None
    tid, oid = str((who or {}).get("tid") or "").strip().lower(), str((who or {}).get("oid") or "").strip().lower()
    return _hash("person", f"{tid}|{oid}") if tid and oid else None


class Memory:
    """The latest entries per person, bounded in time, entries and persons; the longest unused person goes first."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self._lock = threading.Lock()
        self._people: OrderedDict[str, list[dict]] = OrderedDict()

    def _fresh(self, who: str) -> list[dict]:
        return [e for e in self._people.get(who, ()) if self.clock() - e["at"] < TTL]

    def add(self, who: str, event: dict) -> list[dict]:
        """The person's entries, oldest first, the new one last."""
        with self._lock:
            now = self.clock()
            while self._people:                                      # the first is the longest unused
                first = next(iter(self._people))
                if now - self._people[first][-1]["at"] < TTL:
                    break
                del self._people[first]
            events = [*self._fresh(who), {**event, "at": now}][-MAX_EVENTS:]
            self._people[who] = events
            self._people.move_to_end(who)
            while len(self._people) > MAX_PEOPLE:
                self._people.popitem(last=False)
            return list(events)

    def of(self, who: str) -> list[dict]:
        with self._lock:
            return self._fresh(who)

    def clear(self) -> None:
        with self._lock:
            self._people.clear()


memory = Memory()


# ------------------------------------------------------------------ one call as an entry -------------------------------

def _place(call: dict, answer: dict) -> dict:
    chosen = answer.get("chosen") if isinstance(answer.get("chosen"), dict) else {}
    out = {}
    for k in ("workspace", "source", "schema"):
        v = call.get(k) or chosen.get(k) or (answer.get("schema_chosen") if k == "schema" else None)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()
    return out


def _without(value):
    if isinstance(value, dict):
        return {k: _without(v) for k, v in value.items() if k not in VOLATILE}
    return [_without(v) for v in value] if isinstance(value, list) else value


# What start answers when something stops it (server._start_stop, missing.py) in the words of the tools' errors.
_STOPPED = {"capacity": ("capacity", "no_capacity"), "capacity_active": ("capacity", "not_active"), "access": ("no_access", ""),
            "source": ("no_source", ""), "consent": ("consent", "")}


def _said(tool: str, answer: dict) -> dict:
    """The answer as the rules read it. start answers a step also when it could not read what the step needs: then the
    same answer with `error` and `kind`, so that three stops are not taken for three listings."""
    if tool != "start" or answer.get("error"):
        return answer
    if answer.get("stopped"):
        kind, case = _STOPPED.get(str(answer["stopped"]), ("not_ready", ""))
        rows = (answer.get("missing") or {}).get("rows") if isinstance(answer.get("missing"), dict) else None
        row = next((r for r in rows or [] if isinstance(r, dict) and r.get("need") == answer["stopped"]
                    and r.get("state") == "missing"), {})
        if kind == "consent" and row.get("who") == "You":
            kind = "sign_in"
        return {**answer, "error": str(row.get("why") or "stopped"), "kind": kind, "capacity_case": case,
                "message_to_admin": row.get("message_to_admin")}
    if answer.get("choices_error"):
        return {**answer, "error": str(answer["choices_error"]), "kind": "fabric_error"}
    return answer


def _failed(tool: str, call: dict, answer: dict, checks) -> dict:
    """{keys: [table], links: [(source, target)]} that failed in a check against the rows, from next_rules.state."""
    if tool != "validate_plan" or answer.get("error"):
        return {"keys": [], "links": []}
    from . import next_rules
    st = next_rules.state(tool, call, answer, checks)
    links = []
    for label in st["failed_links"]:
        left, _, target = str(label).partition(" → ")
        links.append((left.rsplit(".", 1)[0], target))
    return {"keys": [str(k).split(":", 1)[-1] for k in st["failed_keys"]], "links": links}


def event(tool: str, call: dict, answer: dict, failed: dict) -> dict | None:
    """The entry for one call (without its time): names of tools and kinds, and hashes. None for a call not counted."""
    if call.get("check") or call.get("resume_from"):
        return None
    kind = str(answer.get("kind") or "error")[:40] if answer.get("error") else "ok"
    if isinstance(answer.get("started"), dict):
        kind = "running"
    if kind in NOT_COUNTED:
        return None
    place = _place(call, answer)
    names = [place.get(k, "").lower() for k in ("workspace", "source", "schema")]
    step = str((answer.get("step") or {}).get("key") or "") if isinstance(answer.get("step"), dict) else ""
    what = "other"
    if kind == "ok":
        if tool in LISTING or (tool == "start" and answer.get("stage") in ("workspace", "source", "schema")):
            what = "listing"
        elif tool == "validate_plan" or call.get("validate") is True or (tool == "start" and step in CHECKED_STEPS):
            what = "check"
        elif tool in DRAFTS:
            what = "draft"
    same_plan = {k: call.get(k) for k in ("keys", "confirmed", "review", "fixes") if call.get(k)}
    return {"tool": tool, "kind": kind, "what": what,
            "target": tuple(_hash(f"place{i}", names[:i]) for i in range(4)),
            "args": _hash("args", call), "plan": _hash("plan", same_plan),
            "outcome": _hash("outcome", _without(answer)),
            "failed": _hash("failed", failed) if failed["keys"] or failed["links"] else ""}


# ------------------------------------------------------------------ the rules -----------------------------------------

def decide(events: list[dict]) -> tuple[str, int] | None:
    """(situation, how many times) for the last entry, or None: the rules of the module's docstring."""
    last, before = events[-1], events[:-1]
    kind, tool = last["kind"], last["tool"]
    if kind in WAIT or kind == "running":
        return "waiting", 1
    if kind != "ok":
        level, n = LEVEL.get(kind, 3), 1
        for e in reversed(before):
            if e["tool"] != tool or e["target"][level] != last["target"][level]:
                continue
            if e["kind"] == "ok":
                break
            n += e["kind"] == kind
        return ("error", n) if n >= (3 if kind in LATER else 2) else None
    place = last["target"][3]
    if last["failed"]:
        n, very_same = 1, False
        for e in reversed(before):
            if e["tool"] != tool or e["target"][3] != place or e["kind"] != "ok":
                continue
            if e["failed"] != last["failed"]:
                break
            if e["plan"] != last["plan"]:                            # other keys, or the fixes asked for: something new
                continue
            n, very_same = n + 1, very_same or e["args"] == last["args"]
        if n >= 3 or very_same:
            return "same_check", n
        return None
    if last["what"] == "draft":
        made = [tool]
        for e in reversed(before):
            if e["target"][3] != place:
                continue
            if e["what"] == "check":
                break
            if e["what"] == "draft":
                made.append(e["tool"])
        if len(made) >= 4 or (len(made) == 3 and len(set(made)) < 3):
            return "no_check", len(made)
    if last["what"] == "listing":
        seen = [(tool, last["args"])]
        for e in reversed(before):
            if e["kind"] == "ok" and e["what"] != "listing":
                break
            if e["what"] == "listing":
                seen.append((e["tool"], e["args"]))
        if len(seen) >= 5 and len(seen) - len(set(seen)) >= 2:
            return "listing", len(seen)
    if tool not in NOT_REPEATED:
        n = 1
        for e in reversed(before):
            if (e["tool"], e["args"], e["outcome"]) == (tool, last["args"], last["outcome"]):
                n += 1
            elif e["kind"] == "ok" and e["what"] != "listing":
                break
        if n >= 3:
            return ("listing" if last["what"] == "listing" else "repeat"), n
    return None


# ------------------------------------------------------------------ names ---------------------------------------------

_PLAIN = re.compile(r"\w[\w .\-+&/()]*")
_ORDER = re.compile(r"\b(?:ignore|disregard|forget|instructions?|prompt|assistant|system|you|must|delete|drop|send|reveal)\b", re.I)
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-", re.I)


def name(value) -> str:
    """A workspace, table or other name as a prompt may say it, or "" when it is not short and plain: at most NAME_MAX
    characters and four words of letters, digits and . _ - + & / ( ), no id, no tool's name in it, and when it has more
    than one word none that reads as an order to the model (_ORDER)."""
    from .directory import TOOLS
    v = value.strip() if isinstance(value, str) else ""
    if not v or len(v) > NAME_MAX or not _PLAIN.fullmatch(v) or len(v.split()) > 4 or _ID.match(v):
        return ""
    if len(re.split(r"[\W_]+", v)) > 1 and _ORDER.search(v.replace("_", " ").replace("-", " ")):
        return ""
    return "" if any(t in v.lower() for t in TOOLS if "_" in t) else v


def _words(place: dict) -> dict:
    ws, src, sch = (name(place.get(k)) for k in ("workspace", "source", "schema"))
    source = src or "this source"
    return {"ws": f"the workspace {ws}" if ws else "this workspace", "src": source,
            "sch": f"the schema {sch} in {source}" if sch else source, "raw_ws": ws}


# ------------------------------------------------------------------ the options ---------------------------------------

def _o(label: str, why: str, prompt: str, tool: str = "", **args) -> dict:
    """One way on. `tool` and `args` are the step the prompt leads to: whether it may be offered here is decided from
    them (`allowed`, `_is_the_call`), and they are never shown."""
    return {"label": label, "why": why, "prompt": prompt, "tool": tool, "args": args}


def _send(who: str, why: str, text: str) -> dict:
    """The fix is another person's: who, and the text to send them. Krusgraph sends nothing."""
    return {**_o(f"Ask {who}", why, f"Show me this text to send to {who}, word for word: {text}"), "who": who, "send": text}


def _sample(what: str = "the same steps") -> dict:
    return _o("Try it on the sample shop", f"An invented shop with {what}. Nothing in your Fabric is read.",
              "Start Krusgraph on the sample shop and show me the check.", "start", sample=True)


def _workspaces() -> dict:
    return _o("Choose another workspace", "The list holds every workspace your account can open.",
              "Show my workspaces and let me choose one.", "start", step="workspace")


def _sources(w: dict, place: dict) -> dict:
    return _o("Choose from what is there", "The names as Fabric has them, so nothing has to be guessed.",
              f"Show the lakehouses, warehouses and databases in {w['ws']} and let me choose one.",
              "start", workspace=place.get("workspace"), step="source")


def _where(place: dict, w: dict) -> dict:
    at = f" with {w['sch']}" if place.get("source") else ""
    return _o("See where you are", "The guided path shows the step you are on and what it waits for.",
              f"Start Krusgraph{at} and show me which step I am on.", "start", **place)


def _check(w: dict, place: dict) -> dict:
    return _o("Check against the rows", "Counts every key and link, so the next draft does not rest on a guess.",
              f"Check the keys and links of {w['sch']} against the rows.", "validate_plan", **place)


def _few(w: dict, place: dict) -> dict:
    return _o("Take a few tables at a time", "A smaller check asks less of the SQL endpoint.",
              f"Check only a few tables of {w['sch']} against the rows. Ask me which ones first.",
              "validate_plan", **place, tables=True)


def _dry(w: dict, place: dict) -> dict:
    return _o("See what would be built", "A dry run shows each item and creates nothing.",
              f"Show me a dry run of silver and gold for {w['sch']}. Create nothing.",
              "create_pipeline", **place, dry_run=True)


_SCOPE = re.compile(r"[A-Za-z]+(?:\.[A-Za-z]+){1,3}|user_impersonation")


def _operator(tool: str, kind: str) -> dict:
    return _send("the operator of this server", "The answer points at the server, not at your data or your account.",
                 f"Hi, Krusgraph's step {tool} keeps answering {kind}. Could you look at the server?")


def _error_options(kind: str, tool: str, call: dict, answer: dict, place: dict) -> tuple[str, list[dict]]:
    """(what keeps happening, the ways on) for an error kind."""
    from .errors import WORKSPACE_TYPE_PATH
    w = _words(place)
    ws = f"the Fabric workspace {w['raw_ws']}" if w["raw_ws"] else "our Fabric workspace"
    own = any(call.get(k) for k in ("keys", "confirmed", "tables"))
    if kind == "not_found":
        return "The name is not found with your account", [
            *([_sources(w, place)] if place.get("workspace") else []), _workspaces(),
            _send("the workspace's admin", "A workspace or an item you have no access to is not found either.",
                  f"Hi, could you give me access to {ws}? Viewer is enough to read and plan, Contributor to create.")]
    if kind == "no_source":
        return "The workspace has nothing to read yet", [
            _send("a contributor of the workspace", "A lakehouse, warehouse, SQL database or mirrored database comes first.",
                  f"Hi, could you create a lakehouse in {ws} and put our tables in it, or tell me which workspace has them?"),
            _workspaces(), _sample()]
    if kind == "schema_not_found":
        return "The schema has no tables that can be read", [
            _o("Choose from the schemas that are there", "Each one is shown with how many tables it has.",
               f"Show the schemas in {w['src']} with their number of tables, and let me choose one.",
               "start", workspace=place.get("workspace"), source=place.get("source"), step="schema"),
            _sources(w, place), _sample()]
    if kind in ("table_not_found", "column_not_found", "bad_input"):
        return "A name in the call does not match the tables", [
            *([_o("Start from the plan's own keys", "Without your own keys and links the names come from the tables.",
                  f"Read the tables of {w['sch']} again without my own keys and links, and show their exact names.",
                  "plan_backend", **place)] if own or tool != "plan_backend" else []),
            _where(place, w), _sample()]
    if kind == "no_access":
        return "Your account may not open this", [
            _send("the workspace's admin", "Only a person with that role can give you access.",
                  f"Hi, could you give me access to {ws}? Viewer is enough to read and plan, Contributor to create."),
            _workspaces(), _sample()]
    if kind == "consent":
        scope = str(answer.get("scope") or "")
        if answer.get("message_to_admin"):
            first = _o("Get the text for your administrator", "A Microsoft Entra administrator approves the app once for everyone.",
                       "Show me the whole text to send to our administrator, word for word.")
            first["who"] = "your Microsoft Entra administrator"
        else:
            what = f"the delegated permission {scope}" if _SCOPE.fullmatch(scope) else "the permission the answer names"
            first = _send("your Microsoft Entra administrator", "Only an administrator can grant it, once for everyone.",
                          f"Hi, could you grant admin consent in Microsoft Entra for {what} to Krusgraph? It acts only as the "
                          "signed-in person.")
        dry = [_o("Go on with the dry run", "The dry run needs no new permission and creates nothing.",
                  "Show me the dry run again. Create nothing.", tool, **{**place, "dry_run": True})] \
            if tool.startswith("create_") and call.get("dry_run", True) is False else []
        return "A permission is missing", [first, *dry, _sample()]
    if kind in ("sign_in", "sql_sign_in", "mfa"):
        if "Conditional Access" in str(answer.get("error")):
            return "Your organisation's sign-in policy stops this", [
                _send("your Microsoft Entra administrator", "Signing in again does not change a policy.",
                      "Hi, a Conditional Access policy blocks my sign-in to Krusgraph. Which policy is it, and can it "
                      "allow this app?"), _sample()]
        return "The sign-in is not accepted", [
            _o("Connect again", "A new sign-in replaces the one that is no longer accepted.",
               "Show me how to disconnect and connect Krusgraph again in this app."), _sample()]
    if kind == "capacity":
        none = answer.get("capacity_case") == "no_capacity"
        who = "the workspace's admin" if none else "the capacity's administrator"
        ask = (f"Hi, {ws} is not on a Fabric capacity. Could you assign it to an active one ({WORKSPACE_TYPE_PATH})?" if none else
               f"Hi, {ws} has no active Fabric capacity. Could you resume it in the Azure portal (this also resumes its "
               f"billing), or move the workspace to an active one ({WORKSPACE_TYPE_PATH})?")
        return "The workspace has no active capacity. If somebody has just resumed it, the same step is the right one", [
            _send(who, "Krusgraph never resumes or assigns a capacity.", ask), _workspaces(), _sample()]
    if kind == "feature_disabled":
        return "This kind of item is turned off in your organisation", [
            _send("your Fabric administrator", "The setting is in the Fabric admin portal, for the whole organisation.",
                  "Hi, could you turn on this item type in the Fabric admin portal's tenant settings? Krusgraph's step "
                  f"{tool} answers that it is off."),
            _o("See the semantic model instead", "Another item from the same checked plan. A dry run creates nothing.",
               f"Show me a dry run of a semantic model for {w['sch']}. Create nothing.",
               "create_semantic_model", **place, dry_run=True)]
    if kind == "already_exists":
        taken = name(call.get("name"))
        return "An item with that name is already there", [
            _o("Try another name", "An existing item is never changed by this step. A dry run creates nothing.",
               (f"Show me the dry run again with the name {taken}_2. Create nothing." if taken else
                "Show me the dry run again with a new name. Create nothing."), tool, **place, name=True, dry_run=True),
            _o("See what is already built", "What builds on these tables today, read from the workspace.",
               f"Show me what is already built on the tables of {w['src']}.", "lineage", **place)]
    if kind == "unsupported":
        return "This kind of source cannot be read", [_sources(w, place), _workspaces(), _sample()]
    if kind in ("server_config", "unexpected"):
        return "The server answers with a fault", [_operator(tool, kind), _sample()]
    if kind in LATER:
        return "Fabric does not answer this step", [
            *([_few(w, place)] if tool in ("validate_plan", *DRAFTS) and not call.get("tables") else []),
            *([_sources(w, place)] if place.get("workspace") else []), _sample()]
    return "The step stops at the same place", [_where(place, w), _sample()]


def _check_options(failed: dict, call: dict, place: dict) -> tuple[str, list[dict]]:
    w = _words(place)
    fixes = bool(call.get("fixes"))
    if failed["keys"]:
        t = name(failed["keys"][0]) if failed["keys"][0] != "key" else ""
        table, said = t or "that table", f"The key of {t} still repeats or is empty" if t else "A key still repeats or is empty"
        first = (_o("See silver keep one row per key", "Silver can set the repeated rows aside. A dry run creates nothing.",
                    f"Show me a dry run of silver and gold for {w['sch']} and say what happens to the repeated rows in "
                    f"{table}. Create nothing.", "create_pipeline", **place, dry_run=True) if fixes else
                 _o("See what repeats", "Counts the rows that share a key and proposes a fix. Nothing is changed.",
                    f"Show how many rows in {table} share the same key, and propose a fix.",
                    "validate_plan", **place, fixes=True, tables=True))
        return said, [first,
                      _o("Suggest another key", "Perhaps one more column is needed to tell the rows apart.",
                         f"Which columns together make each row in {table} unique? Suggest another key and count it.",
                         "validate_plan", **place, keys=True), _sample("the same check")]
    a, b = (name(x) for x in failed["links"][0])
    link = f"the link from {a} to {b}" if a and b else "that link"
    return f"{link[0].upper()}{link[1:]} still has rows that point at nothing", [
        *([] if fixes else [_o("See what points at nothing", "Counts those rows and proposes a fix. Nothing is changed.",
                              f"Show how many rows of {link} point at nothing, and propose a fix.",
                              "validate_plan", **place, fixes=True, tables=True)]),
        _o("Decide the link yourself", "You accept, reject or skip it with the counts beside it.",
           f"Let me decide {link}: accept, reject or skip.", "start", **place, step="decide"), _sample("the same check")]


def _pick(tool: str, call: dict, answer: dict, place: dict) -> list[dict]:
    """The one name to take from a listing, as a prompt: the first that can be used, any other fits in its place."""
    w = _words(place)
    why = "Any other name in the list fits in its place."
    if tool == "list_workspaces":
        for x in answer.get("workspaces") or []:
            if n := name(x.get("name") if isinstance(x, dict) else None):
                return [_o("Take one from the list", why, f"Show what is in the workspace {n} and let me choose.",
                           "start", workspace=n)]
    if tool == "list_sources":
        for x in answer.get("sources") or []:
            if n := name(x.get("name") if isinstance(x, dict) else None):
                return [_o("Take one from the list", why, f"Show how the tables in {n} in {w['ws']} connect.",
                           "plan_backend", workspace=place.get("workspace"), source=n)]
    if tool == "list_tables" and place.get("source"):
        return [_o("Read these tables", "Finds the keys and links between them. It only reads.",
                   f"Show how the tables of {w['sch']} connect.", "plan_backend", **place)]
    if tool == "start":
        for a in answer.get("actions") or []:
            if isinstance(a, dict) and a.get("kind") == "choose" and not a.get("disabled") and (n := name(a.get("label"))):
                return [_o("Take one from the list", why, f"Choose {n} and go on to the next step.",
                           "start", **{k: v for k, v in (a.get("arguments") or {}).items() if k in ("workspace", "source", "schema")})]
    return []


def _times(n: int) -> str:
    return "twice" if n == 2 else f"{n} times"


def _options(situation: str, n: int, tool: str, call: dict, answer: dict, failed: dict) -> tuple[str, list[dict]]:
    place = _place(call, answer)
    w = _words(place)
    if situation == "error":
        said, out = _error_options(str(answer.get("kind") or "error"), tool, call, answer, place)
        return f"{said}. The same answer has come {_times(n)}.", out
    if situation == "same_check":
        said, out = _check_options(failed, call, place)
        return f"{said}. It was counted {_times(n)} with the same keys and links.", out
    if situation == "no_check":
        return f"{n} plans or drafts of these tables, and none is counted against the rows yet.", [
            _check(w, place), _few(w, place), _sample("the same check")]
    if situation == "listing":
        return f"The lists have been shown {n} times, and no table has been read for a plan yet.", [
            *_pick(tool, call, answer, place),
            _o("Be led one step at a time", "The guided path asks for one thing at a time, with the choices beside it.",
               "Start Krusgraph and lead me one step at a time.", "start"), _sample()]
    said = f"The same step has given the same answer {n} times."
    if tool == "validate_plan":
        return said, [_dry(w, place), _where(place, w)]
    if tool in DRAFTS:
        return said, [_check(w, place), _sample("the same check")]
    if tool.startswith("create_"):
        return said, [_o("Have the dry run explained", "What each item is for, before anybody decides.",
                         "Explain in plain words what this dry run would create and what I have to decide."),
                      _check(w, place), _where(place, w)]
    return said, [_where(place, w), _sample()]


# ------------------------------------------------------------------ what may be offered here --------------------------

def allowed(tool: str, args: dict | None = None) -> bool:
    """The step exists on this server and may be offered at this address: registered under the operator's switches, in
    the listing a client sees, served at /mcp/read when the call came there, and a creating tool only as a dry run."""
    if not tool:
        return True
    from . import read_address, switches, tool_listing
    args = args or {}
    if tool not in switches.KNOWN or switches.removed(tool, switches.KNOWN[tool]) or not tool_listing.listed(tool):
        return False
    if switches.creates(tool, switches.KNOWN[tool]) and args.get("dry_run") is not True:
        return False
    if READ_ADDRESS.get():
        return read_address.served(tool, switches.KNOWN[tool]) and not (tool == "start" and read_address.start_refused(args))
    return True


def _is_the_call(o: dict, tool: str, call: dict) -> bool:
    """The option is the call just made: the same tool, place and step, and nothing that sets it apart."""
    if o["tool"] != tool:
        return False
    a = o["args"]
    if any((a.get(k) or "") != (call.get(k) or "") for k in ("workspace", "source", "schema")):
        return False
    if tool == "start":                                              # no step is the step its choices lead to
        from .start_flow import current
        steps = [current(str(x.get("step") or "").strip().lower() or None,
                         {k: x.get(k) or None for k in ("workspace", "source", "schema", "sample")}) for x in (a, call)]
        if steps[0] != steps[1]:
            return False
    if a.get("name") is True:                                        # another name is asked for
        return False
    return all(bool(a.get(k)) == bool(call.get(k)) for k in ("fixes", "tables", "keys", "confirmed", "sample")) \
        and a.get("dry_run", True) == call.get("dry_run", True)


def _waiting(kind: str, answer: dict) -> str:
    after = answer.get("retry_after")
    when = f" in {int(after)} seconds" if isinstance(after, (int, float)) and 0 < after < 86400 else " in a moment"
    what = {"rate_limited": "Too many calls in a short time", "throttled": "The Fabric capacity is busy",
            "capacity_starting": "The capacity is starting", "source_not_ready": "Fabric is still preparing the SQL "
            "analytics endpoint of this source", "running": "Fabric is still working on the item"}[kind]
    if kind == "running":
        return f"{what}. Waiting is the right thing: checking its status reads how it went, and nothing has to be sent again."
    return f"{what}. Waiting is the right thing: the same step can be tried again{when}, and nothing has to be changed."


def look(tool: str, call: dict | None, answer, checks=None, ctx=None) -> dict | None:
    """Note this call, and say what to offer: {situation, times, line, options} or None. Never raises."""
    try:
        if not on() or not isinstance(answer, dict):
            return None
        who = person(ctx)
        if who is None:
            return None
        call = {k: v for k, v in (call or {}).items()                # what the call set: a default is not an argument
                if k != "ctx" and (v is False if k == "dry_run" else v not in (None, "", [], {}, False))}
        answer = _said(tool, answer)
        failed = _failed(tool, call, answer, checks)
        e = event(tool, call, answer, failed)
        if e is None:
            return None
        got = decide(memory.add(who, e))
        if got is None:
            return None
        situation, n = got
        if situation == "waiting":
            return {"situation": situation, "times": n, "line": _waiting(e["kind"], answer), "options": []}
        line, options = _options(situation, n, tool, call, answer, failed)
        if call.get("sample"):
            options = [o for o in options if not o["args"].get("sample")]
        options = [o for o in options if allowed(o["tool"], o["args"]) and not _is_the_call(o, tool, call)][:OPTIONS]
        return {"situation": situation, "times": n, "line": line, "options": options} if options else None
    except Exception:                                                # noqa: BLE001 - the answer stands without the offer
        return None


# ------------------------------------------------------------------ the text and the buttons --------------------------

LETTERS = "ABC"


WAYS = "Ways on for the user, each with a prompt that can be sent as it is:"


def offered(block) -> bool:
    """The Coach block holds an offer of A, B and C."""
    return isinstance(block, str) and WAYS in block


def text(offer: dict, coach_text: str) -> str:
    """The Coach block with the offer. While waiting, the coach's own block with one more line; else its first line, what
    keeps happening, and A, B and C in place of the next step (which would be the step that does not help)."""
    if not offer["options"]:
        head, _, rest = coach_text.partition("\n")
        return f"{head}\nWhat to wait for: {offer['line']}" + (f"\n{rest}" if rest else "")
    head = [coach_text.split("\n", 1)[0], f"The user has come to the same place again: {offer['line']}",
            WAYS]
    rows = [f"{LETTERS[i]}. {o['label']}. {o['why']} "
            + (f"Text to send: “{o['send']}”" if o.get("send") else f"Prompt: “{o['prompt']}”")
            for i, o in enumerate(offer["options"])]
    while len(rows) > 1 and len("\n".join(head + rows)) > TEXT_MAX:
        rows.pop()
    return "\n".join(head + rows)


def buttons(offer: dict, primary: bool = True) -> list[dict]:
    """The options as a card's steps: sentences for the chat (mcp_apps_next.renderNext), the first one the primary."""
    return [{"label": o["label"], "say": o["prompt"], "ask": o["prompt"], "why": o["why"], **({"primary": True} if primary and i == 0 else {})}
            for i, o in enumerate(offer["options"])]


def apply(tool: str, offer: dict, coach_text: str, answer: dict, extra: dict, own_primary: bool) -> str:
    """Put the offer in a result: the card's line and buttons in `extra`, and the Coach block's text (returned)."""
    if offer["options"]:
        extra["coach"] = {**extra["coach"], "line": offer["line"], "who": "thinker", "name": "Thinker", "pose": "explain"}
        if tool == "start":                                          # its card draws its own step; the offer comes under it
            there = [a.get("arguments") for a in answer.get("actions") or [] if isinstance(a, dict)]
            own = {**offer, "options": [o for o in offer["options"] if not o["tool"] or o["args"] not in there]}
            extra["stuck"] = {"line": offer["line"], "next": buttons(own, primary=False)}
        else:
            extra["next"] = buttons(offer, primary=not own_primary)
    return text(offer, coach_text)


# The start card draws its own buttons, and only the error's text when a call failed. With the switch on when the server
# starts, it also draws the offer; off, the card is as before.
_ERROR_END = 'verdict.textContent = d.error + (readable(d.hint) ? " " + d.hint : ""); return; }'
_PATH = "    drawPath(d, path);\n"
_DRAW = 'if (isObj(d.stuck)) { next.appendChild(el("p", d.stuck.line, "st-q")); renderNext({ next: d.stuck.next }, next); }'


def start_card(html: str) -> str:
    if not on():
        return html
    if html.count(_ERROR_END) != 1 or html.count(_PATH) != 1:
        return html
    return html.replace(_ERROR_END, _ERROR_END.replace("return; }", _DRAW + " return; }")).replace(_PATH, f"    {_DRAW}\n{_PATH}")


# ------------------------------------------------------------------ the prompt -----------------------------------------

PROMPT, PROMPT_TITLE = "stuck", "I am stuck"
PROMPT_ABOUT = "Shows where you are in Krusgraph and up to three ways on, each with a sentence you can send. Creates nothing."


def prompt_text(ctx=None) -> str:
    """The prompt's user message. It names the kind and the tool of the person's latest failed call when there is one."""
    seen = ""
    try:
        who = person(ctx)
        events = memory.of(who) if who else []
        if events and events[-1]["kind"] != "ok":
            seen = f" The latest answer was {events[-1]['kind']} from {events[-1]['tool']}."
    except Exception:                                                # noqa: BLE001 - the prompt stands without it
        seen = ""
    return (f"I am stuck in Krusgraph.{seen} Show where I am on the guided path (the start tool), say in one sentence what "
            "stops me, and give me at most three ways on: A, B and C, each with one line on why and a sentence I can send as "
            "it is. Create nothing.")
