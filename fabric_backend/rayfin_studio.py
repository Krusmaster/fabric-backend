"""Round RAYF2 (22 December 2026, preview): the studio pages of the App (Rayfin, preview) package.

The package that `rayfin_app.package` writes shows the data product's data (an overview and a list page per table). With
KRUSGRAPH_RAYFIN_STUDIO_PAGES=1 it also shows the data product itself, read-only, inside the customer's own Fabric app:

- Sources: the tables that were read, their role and key, and the columns that look like personal data by name (never a
  value);
- Relationship map: every key and link of the reviewed plan with the rule that produced it, per table, links out and in;
- Checks: what was counted against the rows (holds, fails, no rows, not counted) and each open check with its reason;
- Decisions: what waits for a person (why, and the counted evidence), the plan's questions and the decisions made;
- Built items: what the Krusgraph item built for this data product, and what its read-back said when it was read;
- Lineage: what was built from the plan, and what else builds on the tables when the lineage tool was read.

Writes stay in the Krusgraph item. The pages have no button that writes: a page's next step is text that names the step
in the Krusgraph item (Check, Decide, Create), never a link or a call. The design (WS3 and WS4 of the studio app design)
keeps building, where the engine and the person's own sign-in are, apart from using, in the customer's Fabric.

What the pages read is a snapshot, not a live state: `snapshot()` projects the studio state version 2
(`studio_state.build(..., version=2)`, the one /app's studio view draws) onto a closed set of fields when the package is
made, and the package carries it twice, as `krusgraph-studio.json` (for a person or an agent to read) and as the typed
module `src/lib/studio-snapshot.ts` the pages import. Every page says when the snapshot was taken and that a new one
needs a new package. Nothing in it is a row value: names, rules, words and counts only. No URL, no GUID (item, workspace
or tenant id), no secret: `_clean` takes them out of every string, and the tests hold that.

Microsoft Learn, read 22 December 2026 (Fabric Apps):
- What is Fabric Apps? (updated 16 December 2026): "Your frontend uses the Rayfin client to access data APIs, invoke
  functions, manage files, and query connected data." "Static hosting - Build and serve your frontend application
  alongside your backend APIs." "Don't store secrets in frontend assets, regardless of the configured hosting access."
  The snapshot is a frontend asset: it holds no secret, and the README asks to keep `assetAccess: protected`.
- Static content hosting (updated 11 December 2026): `assetAccess: protected` "Requires users to sign in and have
  permission to view the Fabric app before they can retrieve hosted assets"; the strict Content-Security-Policy
  (preview) "Restricts browser requests to the app's own backend and supported service endpoints". The pages make no
  request at all: the snapshot is bundled. Deep links: "Deep-link support rolls out per tenant. Call `isSupported()`
  ... keep using your app's own routing"; the pages use the app's own state for navigation and write no deep-link
  state.
- Connect Fabric Apps to Fabric data (updated 16 December 2026): the data pages read through the read-only connector as
  before (round WS2 for the `--auth` choice); the studio pages read no connector.
Fabric Apps is treated as preview here, as in docs/RAYFIN-APP.md: the regions page still says "Fabric App (preview)".
"""
from __future__ import annotations

import datetime
import json
import os
import re

from .infer import Plan

SWITCH = "KRUSGRAPH_RAYFIN_STUDIO_PAGES"
FORMAT = "krusgraph-app-studio"
VERSION = 1
SNAPSHOT_JSON = "krusgraph-studio.json"
SNAPSHOT_TS = "src/lib/studio-snapshot.ts"
STUDIO_TSX = "src/components/kg-studio.tsx"
STUDIO_CSS = "src/krusgraph-studio.css"
DATA_GROUP = "Data"
STUDIO_GROUP = "Data product"
WHERE_WRITES = "in the Krusgraph item"

# (page id, title, component, the stage whose next step the page names, what it shows)
PAGES = (
    ("studio:sources", "Sources", "StudioSourcesPage", "source",
     "the tables read, their role and key, and the columns that look like personal data, by name"),
    ("studio:map", "Relationship map", "StudioMapPage", "plan",
     "every key and link of the plan with its rule, per table: links out and links in"),
    ("studio:checks", "Checks", "StudioChecksPage", "plan",
     "what was counted against the rows, and each open check with its reason"),
    ("studio:decisions", "Decisions", "StudioDecisionsPage", "decisions",
     "what waits for a person, the plan's questions and the decisions made"),
    ("studio:built", "Built items", "StudioBuiltPage", "built",
     "the items built for this data product and what the read-back said"),
    ("studio:lineage", "Lineage", "StudioLineagePage", "lineage",
     "what was built from the plan, and what else builds on its tables when lineage was read"),
)

CHECK_WORDS = {"passed": ("Holds", "ok"), "failed": ("Fails", "bad"), "stale": ("Counted before a change", "wait"),
               "not_checked": ("Not counted", "none"), "no_rows": ("No rows to check", "none"),
               "fails": ("Fails", "bad"), "not_counted": ("Not counted", "none")}
REVIEW_WORDS = {"proposed": "Proposed by a rule", "accepted": "Accepted", "rejected": "Rejected",
                "open": "Waits for a decision"}
READ_BACK_TONES = {"verified": "ok", "differs": "bad", "not checked": "none"}
ROLE_WORDS = {"fact": "Fact", "dimension": "Dimension", "bridge": "Bridge"}

_GUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_URL = re.compile(r"\b(?:https?|wss?|ftp)://\S+", re.I)


def on(environ=None) -> bool:
    """KRUSGRAPH_RAYFIN_STUDIO_PAGES: off (the default) leaves the package byte for byte as before this round."""
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def _clean(s) -> str:
    """A string the snapshot may carry: no URL and no GUID (item, workspace or tenant id), whatever the source said."""
    return _GUID.sub("<id>", _URL.sub("(link left out)", "" if s is None else str(s)))


def _when(at: str | None) -> str:
    """"2026-12-13T09:00Z" as "13 December 2026, 09:00 UTC"; text that is not a time stays as it was."""
    if not at:
        return ""
    try:
        d = datetime.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return _clean(at)
    if d.tzinfo is not None:
        d = d.astimezone(datetime.timezone.utc)
    return f"{d.day} {d:%B %Y, %H:%M} UTC"


def _check(status: str | None) -> tuple[str, str]:
    s = str(status or "not_checked")
    return CHECK_WORDS.get(s, (s.replace("_", " ").capitalize(), "none"))


def _counted(c: dict | None) -> str:
    """The counted numbers in words: a key's rows, distinct values and empties; a link's rows with a value and orphans."""
    c = c or {}
    if "rows_with_value" in c:
        o = int(c.get("orphans") or 0)
        return f"{int(c['rows_with_value'])} rows with a value, {o} {'points' if o == 1 else 'point'} at nothing"
    if "rows" in c:
        parts = [f"{int(c['rows'])} rows"]
        if "distinct" in c:
            parts.append(f"{int(c['distinct'])} distinct")
        if "nulls" in c:
            parts.append(f"{int(c['nulls'])} empty")
        return ", ".join(parts)
    return "Not counted"


def label(item_id: str | None) -> str:
    """A review item's id in words: "rel:orders.customer_id>customers" -> "orders.customer_id → customers"."""
    s = str(item_id or "")
    if s.startswith("rel:") and ">" in s:
        src, tgt = s[4:].split(">", 1)
        return _clean(f"{src} → {tgt}")
    if s.startswith("key:"):
        return _clean(f"Key of {s[4:]}")
    return _clean(s)


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _stage_rows(state: dict, built: list[dict], read_back: dict, lineage: dict) -> list[dict]:
    """The stages the pages name, in the app's words: the studio state's own line and next step for Source, Plan and
    Decisions (each next step is done in the Krusgraph item); Built items, Read-back and Lineage from the snapshot."""
    out = []
    by_id = {s["id"]: s for s in state.get("stages") or []}
    for sid in ("source", "plan", "decisions"):
        s = by_id.get(sid) or {}
        nxt = s.get("next") or None
        out.append({"id": sid, "name": _clean(s.get("name") or sid.capitalize()), "word": _clean(s.get("word")),
                    "line": _clean(s.get("line")), "next": _clean(nxt["label"]) if nxt and nxt.get("label") else None})
    out.append({"id": "built", "name": "Built items", "word": "Built" if built else "Not started",
                "line": f"{_plural(len(built), 'item')} built" if built else "Nothing built for this data product yet",
                "next": None if built else "Create"})
    rb = read_back["status"]
    out.append({"id": "read_back", "name": "Read-back", "word": {"read": "Read", "error": "Could not read"}.get(rb, "Not read"),
                "line": read_back["summary"] or ("Not read back yet" if built else "Nothing built yet"),
                "next": "Read back" if built and rb != "read" else None})
    out.append({"id": "lineage", "name": "Lineage", "word": "Read" if lineage["status"] == "read" else "Not read",
                "line": lineage["summary"], "next": "Read lineage" if lineage["status"] != "read" else None})
    return out


def snapshot(plan: Plan, review: dict, *, taken_at: str, validation: dict | None = None, created: list[dict] | None = None,
             product: str | None = None, verify: dict | None = None, lineage: dict | None = None) -> dict:
    """The studio pages' snapshot: the studio state version 2 of `plan` and its `review` file, projected onto a closed
    set of fields. `created`: the items the Krusgraph item built ({name, type, output}; ids are dropped); `verify`:
    verify_build's answer when it was read; `lineage`: the lineage tool's answer when it was read. Pure: `taken_at` is
    the caller's clock. Names, rules, words and counts only; never a row value, a URL or a GUID."""
    from . import studio_state as ss
    state = ss.build(plan, review, validation=validation, product=product, version=2, built=created, verify=verify,
                     lineage_answer=lineage)
    nodes = [n for n in state["graph"]["nodes"] if n.get("type") == "table"]
    tables = []
    for n in nodes:
        k = n.get("key")
        key = None
        if k:
            word, tone = _check(k.get("check"))
            key = {"columns": [_clean(c) for c in k.get("columns") or []], "rule": _clean(k.get("rule")),
                   "rule_words": _clean(k.get("rule_words")), "review": REVIEW_WORDS.get(k.get("review"), _clean(k.get("review"))),
                   "check": word, "tone": tone, "counted": _counted(k.get("counted"))}
        tables.append({"name": _clean(n["name"]), "role": ROLE_WORDS.get(str(n.get("role")), "Not said") if n.get("role") else "Not said",
                       "columns": int(n.get("columns") or 0), "key": key,
                       "personal": [{"column": _clean(p.get("column")), "rule": _clean(p.get("rule"))} for p in n.get("personal") or []]})
    links = []
    for e in state["graph"]["edges"]:
        if e.get("type") != "relationship":
            continue
        word, tone = _check(e.get("check"))
        links.append({"id": _clean(e["id"]), "label": label(e["id"]), "from": _clean(str(e["from"]).removeprefix("table:")),
                      "to": _clean(str(e["to"]).removeprefix("table:")), "columns": [_clean(c) for c in e.get("columns") or []],
                      "target_columns": [_clean(c) for c in e.get("target_columns") or []], "rule": _clean(e.get("rule")),
                      "rule_words": _clean(e.get("rule_words")),
                      "certainty": e.get("certainty") if isinstance(e.get("certainty"), (int, float)) else None,
                      "review": REVIEW_WORDS.get(e.get("review"), _clean(e.get("review"))), "check": word, "tone": tone,
                      "counted": _counted(e.get("counted")), "waits": bool(e.get("open"))})
    chk = state["checks"]
    opn = []
    for x in chk.get("open") or []:
        word, tone = _check(x.get("state"))
        opn.append({"id": _clean(x.get("id")), "label": label(x.get("id")), "kind": _clean(x.get("kind")), "state": word,
                    "tone": tone, "reason": _clean(x.get("reason"))})
    checks = {"sentence": _clean(chk.get("sentence")) or "Not counted against the rows yet.",
              "checked_at": _when(chk.get("checked_at")),
              "keys": f"Keys {_clean((chk.get('keys') or {}).get('sentence') or 'not counted')}.",
              "links": f"Links {_clean((chk.get('links') or {}).get('sentence') or 'not counted')}.",
              "parts": [{"name": _clean(p.get("name")), "said": _clean(p.get("said"))} for p in chk.get("link_parts") or []],
              "open": opn}
    dec = state["decisions"]
    decisions = {"open": [{"id": _clean(d.get("id")), "label": label(d.get("id")), "rule": _clean(d.get("rule")),
                           "why": _clean(d.get("why")), "evidence": [_clean(x) for x in d.get("evidence") or []]}
                          for d in dec.get("open") or []],
                 "made": [{"id": _clean(d.get("id")), "label": label(d.get("id")),
                           "review": REVIEW_WORDS.get(d.get("review"), _clean(d.get("review"))), "reason": _clean(d.get("reason"))}
                          for d in dec.get("made") or []],
                 "questions": [{"about": label(q.get("about")), "question": _clean(q.get("question"))}
                               for q in dec.get("questions") or [] if isinstance(q, dict)]}
    built = [{"name": _clean(b.get("name")), "type": _clean(b.get("type")), "kind": _clean(b.get("output"))}
             for b in state.get("built") or []]
    v = state.get("verify") or {}
    read_back = {"status": _clean(v.get("status") or "not_read"),
                 "summary": _clean(v.get("summary") or v.get("error") or ""),
                 "items": [{"item": _clean(x.get("item")), "kind": _clean(x.get("kind")), "state": _clean(x.get("state")),
                            "tone": READ_BACK_TONES.get(str(x.get("state")), "none"), "said": _clean(x.get("said"))}
                           for x in v.get("items") or []]}
    lin = state.get("lineage") or {}
    names = {n.get("id"): n.get("name") or n.get("id") for n in lin.get("nodes") or []}
    lineage_out = {"status": "read" if lin.get("status") == "read" else ("error" if lin.get("status") == "error" else "not_read"),
                   "summary": _clean(lin.get("summary") or lin.get("error") or "")
                   or "Not read: the lineage tool in the Krusgraph item reads what else builds on these tables.",
                   "edges": [{"from": _clean(names.get(e["from"], e["from"])), "to": _clean(names.get(e["to"], e["to"])),
                              "via": _clean(e.get("via"))} for e in lin.get("edges") or []]}
    src = (state.get("product") or {}).get("source") or {}
    snap = {"format": FORMAT, "version": VERSION, "read_only": True, "taken_at": _clean(taken_at), "taken_words": _when(taken_at),
            "state_id": _clean(state.get("state_id")), "plan_id": _clean((state.get("product") or {}).get("plan_id")),
            "product": {"name": _clean(product or (state.get("product") or {}).get("id") or src.get("schema") or "Data product"),
                        "platform": _clean(src.get("platform")), "source": _clean(src.get("source")),
                        "schema": _clean(src.get("schema"))},
            "tables": tables, "links": links, "checks": checks, "decisions": decisions, "built": built,
            "read_back": read_back, "lineage": lineage_out}
    snap["stages"] = _stage_rows(state, built, read_back, lineage_out)
    return snap


def dumps(snap: dict) -> str:
    return json.dumps(snap, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def pages() -> list[dict]:
    """The studio pages as `rayfin_app.package` lists its pages: id, title, component, group, what each shows."""
    return [{"id": i, "title": t, "component": c, "group": STUDIO_GROUP, "shows": [s], "stage": st} for i, t, c, st, s in PAGES]


# ------------------------------------------------------------------ the generated files -----------------------------

HEAD = ("// {path} — generated by Krusgraph (App, Rayfin preview) from the studio state of the Krusgraph item. Read-only:\n"
        "// it reads the snapshot bundled with the app and makes no request. Writes (Check, Decide, Create) stay in the\n"
        "// Krusgraph item. A new package from the Krusgraph item replaces this file.\n")

TYPES = """export type Tone = 'ok' | 'bad' | 'wait' | 'none';

export interface StudioStage {
  id: string;
  name: string;
  word: string;
  line: string;
  /** The next step, done in the Krusgraph item; null when there is nothing to do. */
  next: string | null;
}

export interface StudioKey {
  columns: string[];
  rule: string;
  rule_words: string;
  review: string;
  check: string;
  tone: Tone;
  counted: string;
}

export interface StudioTable {
  name: string;
  role: string;
  columns: number;
  key: StudioKey | null;
  /** Columns that look like personal data by their name: the column and the rule, never a value. */
  personal: { column: string; rule: string }[];
}

export interface StudioLink {
  id: string;
  label: string;
  from: string;
  to: string;
  columns: string[];
  target_columns: string[];
  rule: string;
  rule_words: string;
  certainty: number | null;
  review: string;
  check: string;
  tone: Tone;
  counted: string;
  waits: boolean;
}

export interface StudioOpenCheck {
  id: string;
  label: string;
  kind: string;
  state: string;
  tone: Tone;
  reason: string;
}

export interface StudioDecision {
  id: string;
  label: string;
  rule: string;
  why: string;
  evidence: string[];
}

export interface StudioSnapshot {
  format: string;
  version: number;
  read_only: boolean;
  taken_at: string;
  taken_words: string;
  state_id: string;
  plan_id: string;
  product: { name: string; platform: string; source: string; schema: string };
  stages: StudioStage[];
  tables: StudioTable[];
  links: StudioLink[];
  checks: {
    sentence: string;
    checked_at: string;
    keys: string;
    links: string;
    parts: { name: string; said: string }[];
    open: StudioOpenCheck[];
  };
  decisions: {
    open: StudioDecision[];
    made: { id: string; label: string; review: string; reason: string }[];
    questions: { about: string; question: string }[];
  };
  built: { name: string; type: string; kind: string }[];
  read_back: {
    status: string;
    summary: string;
    items: { item: string; kind: string; state: string; tone: Tone; said: string }[];
  };
  lineage: { status: string; summary: string; edges: { from: string; to: string; via: string }[] };
}
"""


def snapshot_ts(snap: dict) -> str:
    body = json.dumps(snap, indent=2, sort_keys=True, ensure_ascii=False)
    return (HEAD.format(path=SNAPSHOT_TS) + "// The same data as krusgraph-studio.json at the project's root.\n\n" + TYPES +
            "\nexport const SNAPSHOT: StudioSnapshot = " + body + ";\n")


STUDIO_COMPONENTS = """import type { ReactNode } from 'react';

import { SNAPSHOT, type Tone } from '../lib/studio-snapshot';

export type NavPage = { id: string; title: string; group: string };

/** The menu: the data pages, then the data product's pages, each group a labelled list. */
export function StudioNav(props: { pages: NavPage[]; current: string; onSelect: (id: string) => void }) {
  const groups = props.pages.map((p) => p.group).filter((g, i, all) => all.indexOf(g) === i);
  return (
    <nav className="kg-side" aria-label="Pages">
      {groups.map((g) => (
        <div key={g} className="kg-side-group">
          <p className="kg-side-title" id={`kg-group-${groups.indexOf(g)}`}>
            {g}
          </p>
          <ul aria-labelledby={`kg-group-${groups.indexOf(g)}`}>
            {props.pages
              .filter((p) => p.group === g)
              .map((p) => (
                <li key={p.id}>
                  <button type="button" aria-current={p.id === props.current ? 'page' : undefined} onClick={() => props.onSelect(p.id)}>
                    {p.title}
                  </button>
                </li>
              ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/** How old the snapshot is, on every page of the data product. */
export function SnapshotNote() {
  return (
    <p className="kg-note kg-snapshot">
      A snapshot of the Krusgraph item, taken {SNAPSHOT.taken_words}. It does not change by itself: a new snapshot comes
      with a new package from the Krusgraph item.
    </p>
  );
}

/** A stage's line and its next step. The step is done in the Krusgraph item; this app never writes. */
export function StageLine(props: { stage: string }) {
  const s = SNAPSHOT.stages.find((x) => x.id === props.stage);
  if (!s) {
    return null;
  }
  return (
    <div className="kg-card kg-stage">
      <p className="kg-stage-line">
        <span className="kg-stage-name">{s.name}:</span> {s.word}. {s.line}
      </p>
      <p className="kg-note">{s.next ? `Next step, __WHERE__: ${s.next}.` : 'Nothing to do here now.'}</p>
    </div>
  );
}

/** A word that carries the meaning, with a mark that only decorates it. */
export function Pill(props: { word: string; tone: Tone }) {
  return (
    <span className="kg-pill" data-tone={props.tone}>
      <span aria-hidden="true" className="kg-pill-mark" />
      {props.word}
    </span>
  );
}

export function Empty(props: { children: ReactNode }) {
  return <p className="kg-empty">{props.children}</p>;
}
""".replace("__WHERE__", WHERE_WRITES)


def studio_css() -> str:
    return """/* src/krusgraph-studio.css — generated by Krusgraph (App, Rayfin preview): the menu and the data product's pages.
   It builds on src/krusgraph-app.css (its colours and spacing). */
.kg-shell { display: grid; grid-template-columns: 240px minmax(0, 1fr); max-width: 1520px; margin: 0 auto; }
.kg-shell .kg-main { max-width: none; margin: 0; min-width: 0; }
.kg-side { padding: 16px 12px; border-right: 1px solid var(--kg-border); background: var(--kg-card); }
.kg-side-group + .kg-side-group { margin-top: 16px; }
.kg-side-title { margin: 0 0 4px; padding: 0 8px; color: var(--kg-muted); font-size: 12px; line-height: 16px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
.kg-side ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.kg-side button { width: 100%; min-height: 44px; padding: 8px; border: 0; border-left: 3px solid transparent; border-radius: 4px; background: none;
  color: var(--kg-text); font: inherit; text-align: left; cursor: pointer; }
.kg-side button:hover { background: var(--kg-subtle); }
.kg-side button[aria-current='page'] { font-weight: 600; border-left-color: var(--kg-accent); background: var(--kg-subtle); }
.kg-stage { display: flex; flex-direction: column; gap: 4px; }
.kg-stage-line { margin: 0; }
.kg-stage-name { font-weight: 600; }
.kg-snapshot { margin: 0; }
.kg-empty { margin: 0; color: var(--kg-muted); }
.kg-pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px; border: 1px solid var(--kg-border); border-radius: 999px;
  font-size: 12px; line-height: 16px; white-space: nowrap; color: var(--kg-text); }
.kg-pill-mark { width: 8px; height: 8px; border-radius: 50%; background: var(--kg-muted); }
.kg-pill[data-tone='ok'] .kg-pill-mark { background: #107c10; }
.kg-pill[data-tone='bad'] .kg-pill-mark { background: #c50f1f; }
.kg-pill[data-tone='wait'] .kg-pill-mark { background: #bc4b09; }
.kg-list { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; }
.kg-list ul { margin-top: 4px; }
.kg-map-table { display: flex; flex-direction: column; gap: 8px; }
.kg-map-table h3, .kg-studio h3 { margin: 0; font-size: 14px; line-height: 20px; font-weight: 600; }
.kg-rule { color: var(--kg-muted); font-size: 12px; line-height: 16px; }
details.kg-rule summary { cursor: pointer; min-height: 24px; }
.kg-studio { display: flex; flex-direction: column; gap: 16px; }
.kg-studio .kg-table td { white-space: normal; }
.kg-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
@media (max-width: 720px) {
  .kg-shell { grid-template-columns: minmax(0, 1fr); }
  .kg-side { border-right: 0; border-bottom: 1px solid var(--kg-border); padding: 8px 16px; }
  .kg-side ul { flex-direction: row; overflow-x: auto; }
  .kg-side button { width: auto; white-space: nowrap; border-left: 0; border-bottom: 3px solid transparent; border-radius: 0; }
  .kg-side button[aria-current='page'] { border-bottom-color: var(--kg-accent); }
  .kg-grid { grid-template-columns: minmax(0, 1fr); }
}
"""


def _page(component: str, title: str, stage: str, body: list[str], uses: tuple[str, ...] = ()) -> str:
    imports = ", ".join(sorted({"SnapshotNote", "StageLine", *uses}))
    return "\n".join([HEAD.format(path=f"src/pages/{component}.tsx").rstrip("\n"),
                      "import { Section } from '../components/kg-ui';",
                      f"import {{ {imports} }} from '../components/kg-studio';",
                      "import { SNAPSHOT } from '../lib/studio-snapshot';", "",
                      f"export function {component}() {{",
                      "  return (",
                      f"    <Section title={json.dumps(title)}>",
                      "      <div className=\"kg-studio\">",
                      "        <SnapshotNote />",
                      f"        <StageLine stage={json.dumps(stage)} />",
                      *["        " + ln if ln else "" for ln in body],
                      "      </div>",
                      "    </Section>",
                      "  );",
                      "}", "", f"export default {component};"]) + "\n"


SOURCES_BODY = """<p>
  {SNAPSHOT.product.platform} <strong>{SNAPSHOT.product.source}</strong>, schema <strong>{SNAPSHOT.product.schema}</strong>:{' '}
  {SNAPSHOT.tables.length} tables.
</p>
<div className="kg-card kg-table-wrap" tabIndex={0} role="region" aria-label="The tables read">
  <table className="kg-table">
    <caption className="kg-sr-only">The tables read</caption>
    <thead>
      <tr>
        <th scope="col">Table</th>
        <th scope="col">Role</th>
        <th scope="col" className="kg-num">Columns</th>
        <th scope="col">Key</th>
      </tr>
    </thead>
    <tbody>
      {SNAPSHOT.tables.map((t) => (
        <tr key={t.name}>
          <th scope="row">{t.name}</th>
          <td>{t.role}</td>
          <td className="kg-num">{t.columns}</td>
          <td>{t.key ? `${t.key.columns.join(' + ')} (${t.key.rule})` : 'No key: query only'}</td>
        </tr>
      ))}
    </tbody>
  </table>
</div>
<h3>Columns that look like personal data</h3>
<p className="kg-note">By the column's name, with the rule that flagged it. The app never shows their values here.</p>
{SNAPSHOT.tables.some((t) => t.personal.length > 0) ? (
  <ul className="kg-list">
    {SNAPSHOT.tables
      .filter((t) => t.personal.length > 0)
      .map((t) => (
        <li key={t.name}>
          {t.name}: {t.personal.map((p) => `${p.column} (${p.rule})`).join(', ')}
        </li>
      ))}
  </ul>
) : (
  <Empty>No column looks like personal data by its name.</Empty>
)}"""

MAP_BODY = """<p className="kg-note">
  Each key and link with the rule that produced it and what the rows said. A link that waits for a decision is marked so.
</p>
<div className="kg-grid">
  {SNAPSHOT.tables.map((t) => {
    const out = SNAPSHOT.links.filter((l) => l.from === t.name);
    const into = SNAPSHOT.links.filter((l) => l.to === t.name);
    return (
      <section key={t.name} className="kg-card kg-map-table" aria-label={`Table ${t.name}`}>
        <h3>{t.name}</h3>
        <p>
          {t.key ? (
            <>
              Key {t.key.columns.join(' + ')} <Pill word={t.key.check} tone={t.key.tone} />
              <br />
              <span className="kg-rule">
                {t.key.rule}. {t.key.review}. {t.key.counted}.
              </span>
              <details className="kg-rule">
                <summary>Rule {t.key.rule} in words</summary>
                {t.key.rule_words}
              </details>
            </>
          ) : (
            'No key: other tables cannot point at it.'
          )}
        </p>
        <p className="kg-stage-name">Links out</p>
        {out.length > 0 ? (
          <ul className="kg-list">
            {out.map((l) => (
              <li key={l.id}>
                {l.columns.join(' + ')} → {l.to}.{l.target_columns.join(' + ')} <Pill word={l.check} tone={l.tone} />
                {l.waits ? ' Waits for a decision.' : ''}
                <br />
                <span className="kg-rule">
                  {l.rule}. {l.review}. {l.counted}.
                </span>
                <details className="kg-rule">
                  <summary>Rule {l.rule} in words</summary>
                  {l.rule_words}
                </details>
              </li>
            ))}
          </ul>
        ) : (
          <Empty>None.</Empty>
        )}
        <p className="kg-stage-name">Links in</p>
        {into.length > 0 ? (
          <ul className="kg-list">
            {into.map((l) => (
              <li key={l.id}>
                {l.from}.{l.columns.join(' + ')} <Pill word={l.check} tone={l.tone} />
              </li>
            ))}
          </ul>
        ) : (
          <Empty>None.</Empty>
        )}
      </section>
    );
  })}
</div>"""

CHECKS_BODY = """<div className="kg-card">
  <p>{SNAPSHOT.checks.sentence}</p>
  <p>
    {SNAPSHOT.checks.keys} {SNAPSHOT.checks.links}
  </p>
  {SNAPSHOT.checks.parts.length > 0 && (
    <ul className="kg-list">
      {SNAPSHOT.checks.parts.map((p) => (
        <li key={p.name}>
          {p.name}: {p.said}.
        </li>
      ))}
    </ul>
  )}
  <p className="kg-note">{SNAPSHOT.checks.checked_at ? `Counted ${SNAPSHOT.checks.checked_at}.` : 'Not counted against the rows yet.'}</p>
</div>
<h3>Open checks</h3>
{SNAPSHOT.checks.open.length > 0 ? (
  <div className="kg-card kg-table-wrap" tabIndex={0} role="region" aria-label="Checks that do not hold">
    <table className="kg-table">
      <caption className="kg-sr-only">Checks that do not hold</caption>
      <thead>
        <tr>
          <th scope="col">Key or link</th>
          <th scope="col">What the rows said</th>
          <th scope="col">Why</th>
        </tr>
      </thead>
      <tbody>
        {SNAPSHOT.checks.open.map((x) => (
          <tr key={x.id}>
            <th scope="row">{x.label}</th>
            <td>
              <Pill word={x.state} tone={x.tone} />
            </td>
            <td>{x.reason}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
) : (
  <Empty>Every check that was counted holds.</Empty>
)}"""

DECISIONS_BODY = """<h3>Waits for a person</h3>
{SNAPSHOT.decisions.open.length > 0 ? (
  <ul className="kg-list">
    {SNAPSHOT.decisions.open.map((d) => (
      <li key={d.id}>
        <strong>{d.label}</strong> ({d.rule}). {d.why}
        <ul className="kg-list">
          {d.evidence.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      </li>
    ))}
  </ul>
) : (
  <Empty>Nothing waits for a decision.</Empty>
)}
<h3>Questions of the plan</h3>
{SNAPSHOT.decisions.questions.length > 0 ? (
  <ul className="kg-list">
    {SNAPSHOT.decisions.questions.map((q) => (
      <li key={q.about}>{q.question}</li>
    ))}
  </ul>
) : (
  <Empty>No question.</Empty>
)}
<h3>Decided</h3>
{SNAPSHOT.decisions.made.length > 0 ? (
  <ul className="kg-list">
    {SNAPSHOT.decisions.made.map((d) => (
      <li key={d.id}>
        {d.label}: {d.review}
        {d.reason ? `, ${d.reason}` : ''}.
      </li>
    ))}
  </ul>
) : (
  <Empty>Nothing decided yet.</Empty>
)}"""

BUILT_BODY = """{SNAPSHOT.built.length > 0 ? (
  <div className="kg-card kg-table-wrap" tabIndex={0} role="region" aria-label="The items built for this data product">
    <table className="kg-table">
      <caption className="kg-sr-only">The items built for this data product</caption>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Fabric type</th>
          <th scope="col">Output</th>
        </tr>
      </thead>
      <tbody>
        {SNAPSHOT.built.map((b) => (
          <tr key={b.name}>
            <th scope="row">{b.name}</th>
            <td>{b.type}</td>
            <td>{b.kind}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
) : (
  <Empty>Nothing built for this data product yet.</Empty>
)}
<StageLine stage="read_back" />
{SNAPSHOT.read_back.items.length > 0 && (
  <ul className="kg-list">
    {SNAPSHOT.read_back.items.map((x) => (
      <li key={x.item}>
        {x.item} <Pill word={x.state} tone={x.tone} /> {x.said}
      </li>
    ))}
  </ul>
)}
<p className="kg-note">The read-back compares what was built with its dry run by rules, not by AI.</p>"""

LINEAGE_BODY = """<ul className="kg-list">
  <li>
    {SNAPSHOT.product.source}.{SNAPSHOT.product.schema}: {SNAPSHOT.tables.length} tables
    <ul className="kg-list">
      <li>
        The plan ({SNAPSHOT.links.length} links)
        {SNAPSHOT.built.length > 0 ? (
          <ul className="kg-list">
            {SNAPSHOT.built.map((b) => (
              <li key={b.name}>
                {b.name} ({b.type})
              </li>
            ))}
          </ul>
        ) : (
          ': nothing built from it yet'
        )}
      </li>
    </ul>
  </li>
</ul>
<h3>What else builds on these tables</h3>
<p className="kg-note">{SNAPSHOT.lineage.summary}</p>
{SNAPSHOT.lineage.edges.length > 0 && (
  <ul className="kg-list">
    {SNAPSHOT.lineage.edges.map((e) => (
      <li key={`${e.from}>${e.to}`}>
        {e.from} builds on {e.to}
        {e.via ? ` (${e.via})` : ''}
      </li>
    ))}
  </ul>
)}"""

BODIES = {"StudioSourcesPage": (SOURCES_BODY, ("Empty",)), "StudioMapPage": (MAP_BODY, ("Empty", "Pill")),
          "StudioChecksPage": (CHECKS_BODY, ("Empty", "Pill")), "StudioDecisionsPage": (DECISIONS_BODY, ("Empty",)),
          "StudioBuiltPage": (BUILT_BODY, ("Empty", "Pill")), "StudioLineagePage": (LINEAGE_BODY, ())}


def files(snap: dict) -> dict[str, str]:
    """The studio files of the package: the snapshot (JSON and typed module), the menu and helpers, the CSS, the pages."""
    out = {SNAPSHOT_JSON: dumps(snap), SNAPSHOT_TS: snapshot_ts(snap),
           STUDIO_TSX: HEAD.format(path=STUDIO_TSX) + "\n" + STUDIO_COMPONENTS, STUDIO_CSS: studio_css()}
    for _id, title, comp, stage, _s in PAGES:
        body, uses = BODIES[comp]
        out[f"src/pages/{comp}.tsx"] = _page(comp, title, stage, body.split("\n"), uses)
    return out


def readme_section(snap: dict) -> str:
    """What KRUSGRAPH-APP.md says about the studio pages."""
    rows = "\n".join(f"- {t}: {s}" for _i, t, _c, _st, s in PAGES)
    return f"""## The data product's pages (snapshot)

The menu has a second group, "{STUDIO_GROUP}", with pages that show the data product as the Krusgraph item saw it:

{rows}

They read `{SNAPSHOT_JSON}` (bundled as `{SNAPSHOT_TS}`), a snapshot taken {snap['taken_words']} (studio state
`{snap['state_id']}`). It does not change by itself: a new snapshot comes with a new package from the Krusgraph item.
It holds names, rules, words and counts only: no row value, no URL, no item, workspace or tenant id, no secret. It is
a frontend asset, so keep `assetAccess: protected` in `rayfin/rayfin.yml` (only people who may open the app can fetch it).

These pages never write. Check, Decide and Create are done in the Krusgraph item; each page names its next step there.
The files `{SNAPSHOT_JSON}`, `{SNAPSHOT_TS}`, `{STUDIO_TSX}`, `{STUDIO_CSS}` and `src/pages/Studio*Page.tsx` are
Krusgraph's: a new package replaces them, so change the other files if you want your changes kept.

"""
