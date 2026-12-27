"""AUD1 (22 December 2026, experimental): the data audit, one JSON composed from what the session already holds.

    compose(review, *, source=None, sample=False, generated_at=None) -> dict      the report (FORMAT, VERSION)
    card(report) -> dict                                                         the result card's part of it
    markdown(report) -> str                                                      the same report for a person
    dumps(report) -> str                                                         the JSON as text, the same bytes each time

"Data audit: what Krusgraph read, counted and could not see." The report is put together from answers the engines
already gave; this module adds no rule and no number of its own. Where each part comes from:

- the review file of the session's Check (review.build: the snapshot, every key and link with its rule, its review and
  its counted check, the open questions, the counts of counts.summary, the header amounts other_checks counted);
- the studio state (studio_state.build, version 2) of the same review: each table's role (graphs.counted_roles), its
  counted rows, the rule of each key and link in words, and the columns privacy.py flags as personal data, by name and
  rule, never a value;
- graphs.analyze for the subject areas, graphs.unlinked_references for columns no rule links, plan.keyless for tables
  without a key;
- amounts.header_amounts for the totals a join repeats (the names), with the review's counted figure next to them;
- review.open_decisions, review.why_decide and review.decision_evidence for what needs a person;
- evidence_report.ACTIONS for the suggested action of each next step, owner empty, status "open";
- after_create.model_gate over semantic_model.draft's summary for the semantic model and the report on it.

The card's three sentences are chosen by fixed rules, in a fixed order (CARD_RULES), from those counts, and so is the
status in words. There is no weighted score. Whatever was not counted is "not checked", never passed. The report never
holds a row value: names, types, rules, decisions and counts only. It is never stored by Krusgraph: it is composed on
request from the session's memory, and the person saves the files themselves.

Pure and deterministic: no clock, no query, no Fabric call, no AI model. The same inputs give the same bytes;
`generated_at` is the caller's (the endpoint passes the time of the request; tests pass none).
"""
from __future__ import annotations

import json

from . import review as _review

FORMAT = "krusgraph-data-audit"
VERSION = 1
TITLE = "Data audit"
SUBTITLE = "what Krusgraph read, counted and could not see"
STATUS = "Draft"
NOT_CHECKED = "not checked"
DRAFT_LINE = ("A draft made by rules from names and counts. It does not replace a review by a person; the person who "
              "hands it on reads it and answers for it.")
SAMPLE_LINE = "The synthetic shop (fabric_backend/seed.py): invented tables, not your Fabric. Nothing is created."
NO_VALUES = "Names, types, rules and counts only: no row value is in this report."
NOT_KEPT = "Krusgraph keeps no copy of this report: it is put together when you ask, and the files are yours to save."
BUILD_BUTTON = "Build from this audit"
MAX_ROWS = 400                              # rows per section in the report; the counts are always whole
SECTION_TITLES = (("summary", "Summary"), ("sources", "Where the data is"), ("tables", "Tables and roles"),
                  ("keys", "What makes each row unique (keys)"), ("links", "Links between tables (relationships)"),
                  ("decisions", "What needs a person"), ("totals", "Totals that a join repeats"),
                  ("personal", "Columns that look like personal data"), ("not_read", "What was not read or counted"),
                  ("next", "Next steps"))
# the order in which the single most interesting finding is chosen for the card (design 3.2)
CARD_RULES = ("doubled_total", "link_fails", "no_key", "unlinked_column", "none")
# what can be built, in build order, in everyday words first and the Fabric term in small text (design 3.2)
BUILD_ROWS = (("silver_notebook", "A clean copy of your tables", "silver notebook"),
              ("gold_views", "Ready-made views for reporting", "gold views"),
              ("semantic_model", "A model your reports can share", "semantic model"),
              ("report", "A first report page", "Power BI report"),
              ("data_agent", "Something you can ask questions", "data agent, experimental"))
STATE_WORDS = {"ready": "ready", "left_out": "ready, with {n} left out until you decide",
               "step_first": "ready, but a step first: {step}", "waits": "waits for a decision",
               "nothing": "nothing to build yet: no table has a key that holds"}


def dumps(report: dict) -> str:
    """The report as text: the same report, the same bytes."""
    return json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _cols(cols) -> str:
    return " + ".join(str(c) for c in cols or [])


# ------------------------------------------------------------------ the sections -----------------------------------

def _tables(state: dict, areas: list[dict]) -> list[dict]:
    area_of = {t: a.get("name") for a in areas for t in a.get("tables") or []}
    out = []
    for n in state["graph"]["nodes"]:
        if n.get("type") != "table":
            continue
        k = n.get("key") or {}
        rows = (k.get("counted") or {}).get("rows")
        out.append({"table": n["name"], "role": n.get("role") or NOT_CHECKED, "area": area_of.get(n["name"]),
                    "columns": n.get("columns"), "rows": rows if isinstance(rows, int) else NOT_CHECKED})
    return out


def _check_word(status) -> str:
    return {"passed": "holds", "failed": "does not hold", "stale": "stale: counted before a change"}.get(status, NOT_CHECKED)


def _keys(state: dict, keyless: list[str]) -> dict:
    rows = []
    for n in state["graph"]["nodes"]:
        k = n.get("key") if n.get("type") == "table" else None
        if not k:
            continue
        c = k.get("counted") or {}
        rows.append({"table": n["name"], "columns": list(k.get("columns") or []), "rule": k.get("rule"),
                     "rule_words": k.get("rule_words"), "state": _check_word(k.get("check")),
                     "counted": {x: c[x] for x in ("rows", "nulls", "distinct") if isinstance(c.get(x), int)}})
    return {"rows": rows, "without_key": sorted(keyless, key=str.lower)}


def _links(state: dict) -> list[dict]:
    out = []
    for e in state["graph"]["edges"]:
        if e.get("type") != "relationship":
            continue
        c = e.get("counted") or {}
        out.append({"from": e["from"].removeprefix("table:"), "columns": list(e.get("columns") or []),
                    "to": e["to"].removeprefix("table:"), "target_columns": list(e.get("target_columns") or []),
                    "rule": e.get("rule"), "rule_words": e.get("rule_words"), "review": e.get("review"),
                    "state": _check_word(e.get("check")),
                    "counted": {x: c[x] for x in ("rows_with_value", "orphans") if isinstance(c.get(x), int)}})
    return out


def _decisions(rv: dict, unlinked: list[dict]) -> dict:
    items = []
    for it in _review.open_decisions(rv):
        items.append({"id": it["id"], "about": f"{it['source']}.{_cols(it.get('columns'))} → {it['target']}."
                                               f"{_cols(it.get('target_columns'))}",
                      "rule": it.get("rule"), "why": _review.why_decide(it), "evidence": _review.decision_evidence(it)})
    questions = [{"about": str(q.get("about") or ""), "question": str(q.get("question") or "")}
                 for q in rv.get("open_questions") or []]
    columns = [{"table": u["table"], "column": u["column"], "candidates": list(u.get("targets") or []),
                "why": str(u.get("why") or "")} for u in unlinked]
    return {"open": items, "questions": questions, "unlinked_columns": columns,
            "count": len(items) + len(questions)}


def _totals(plan, rv: dict) -> dict:
    from . import amounts
    found = amounts.header_amounts(plan)
    counted = (rv.get("other_checks") or {}).get("header_amounts") or {}
    checked, repeat = int(counted.get("checked") or 0), int(counted.get("repeat_on_every_line") or 0)
    rows = [{"header": f["header"], "line": f["line"], "amounts": list(f["amount_columns"]), "rule": f.get("rule"),
             "join": f"{f['line']}.{_cols(f['line_columns'])} → {f['header']}.{_cols(f['header_columns'])}"}
            for f in found]
    if not checked:
        said = NOT_CHECKED
    elif repeat == checked:
        said = f"{repeat} of {checked} counted: each repeats on every line row it joins"
    else:
        said = f"{repeat} of {checked} counted repeat on every line row they join"
    return {"rule": amounts.RULE, "rows": rows, "counted": {"checked": checked, "repeat": repeat}, "said": said,
            "doubles": repeat}


def _personal(state: dict) -> list[dict]:
    from . import privacy
    out = []
    for n in state["graph"]["nodes"]:
        for p in n.get("personal") or [] if n.get("type") == "table" else []:
            out.append({"table": n["name"], "column": p["column"], "rule": p.get("rule"),
                        "what": privacy.RULES.get(p.get("rule"), "")})
    return out


def _not_read(rv: dict, links: list[dict], keys: dict) -> list[str]:
    out = []
    c = rv.get("counts") or {}
    for what, part in (("keys", c.get("keys") or {}), ("links", c.get("links") or {})):
        n = int(part.get("not_counted") or 0)
        if n:
            out.append(f"{_plural(n, what[:-1])} {'was' if n == 1 else 'were'} not counted, so "
                       f"{'it is' if n == 1 else 'they are'} {NOT_CHECKED}.")
        if int(part.get("no_rows") or 0):
            out.append(f"{_plural(int(part['no_rows']), what[:-1])} had no rows to count, so not passed.")
    out += [f"{x}" for x in _review._open_counts(rv) if "not counted" in x]
    if keys["without_key"]:
        out.append(f"{_plural(len(keys['without_key']), 'table')} without a key: nothing can point at "
                   f"{'it' if len(keys['without_key']) == 1 else 'them'} until a key is given.")
    out.append("Row values: none were read for this report; the counts are over whole tables at the time of the check.")
    return list(dict.fromkeys(out))


def _next(rv: dict, decisions: dict, keys: dict, links: list[dict], totals: dict) -> list[dict]:
    from .evidence_report import ACTIONS, OPEN
    rows = []

    def row(kind: str, about: str, table: str = "") -> None:
        rows.append({"about": about, "table": table, "action": ACTIONS[kind], "owner": "", "status": OPEN, "kind": kind})
    for k in keys["rows"]:
        if k["state"] == "does not hold":
            row("key_not_unique", f"key of {k['table']}: {_cols(k['columns'])}", k["table"])
    for r in links:
        if r["state"] == "does not hold":
            row("orphans", f"{r['from']}.{_cols(r['columns'])} → {r['to']}", r["from"])
    if totals["doubles"]:
        for t in totals["rows"]:
            row("amount_repeated", f"{t['header']}.{', '.join(t['amounts'])} over {t['line']}", t["header"])
    for u in decisions["unlinked_columns"]:
        row("ambiguous_target", f"{u['table']}.{u['column']}", u["table"])
    for t in keys["without_key"]:
        row("no_key", f"key of {t}", t)
    for r in links:
        if r["state"] == NOT_CHECKED and r["review"] in ("proposed", "open"):
            row("proposed_not_applied", f"{r['from']}.{_cols(r['columns'])} → {r['to']}", r["from"])
    if any("not counted" in x for x in _review._open_counts(rv)):
        row("not_counted", "checks that were not counted")
    return rows


def _build(plan, rv: dict, keys: dict, decisions: dict, sample: bool) -> list[dict]:
    """What can be built, per kind: from the check (a key that holds, the links left open) and the semantic model's
    gate (after_create.model_gate over semantic_model.draft's summary). The dry run says the rest."""
    from . import after_create, semantic_model
    src = rv.get("source") or {}
    holds = [k for k in keys["rows"] if k["state"] == "holds"]
    open_links = len(decisions["open"])
    info = {"platform": "lakehouse", "database": src.get("source") or "source", "schema": src.get("schema") or "dbo"}
    gate = None
    if holds:
        summary = semantic_model.draft(plan, info)["summary"]
        gate = after_create.model_gate(summary, {"workspace": src.get("workspace") or "", "source": src.get("source") or "",
                                                 "schema": src.get("schema") or ""})
    out = []
    for kind, words, term in BUILD_ROWS:
        if not holds:
            state, n, step = "nothing", 0, ""
        elif kind in ("semantic_model", "report") and gate:
            state, n, step = "step_first", 0, str((gate.get("first") or {}).get("label") or "see the dry run")
        elif open_links and kind != "data_agent":
            state, n, step = "left_out", open_links, ""
        else:
            state, n, step = "ready", 0, ""
        said = STATE_WORDS[state].format(n=_plural(n, "link"), step=step[:1].lower() + step[1:] if step else "")
        row = {"kind": kind, "words": words, "term": term, "state": state, "said": said}
        if kind in ("semantic_model", "report") and gate:
            row["gate"] = {"gate": gate.get("gate"), "said": gate.get("said")}
        out.append(row)
    return out


# ------------------------------------------------------------------ the card ---------------------------------------

def _sentences(summary: dict, keys: dict, links: list[dict], totals: dict, decisions: dict) -> dict:
    """The card's three sentences, by fixed rules: what holds, the one most interesting finding (CARD_RULES, in that
    order), what needs a person. Each is a count or a named rule, at most 25 words."""
    lk, ky = summary["links"], summary["keys"]
    if lk["total"]:
        holds = f"{lk['holds']} of your {_plural(lk['total'], 'link')} hold when I count the rows."
        if lk["total"] == 1:
            holds = f"{lk['holds']} of your 1 link holds when I count the rows."
        if lk["not_counted"]:
            holds = holds[:-1] + f"; {lk['not_counted']} {NOT_CHECKED}."
    elif ky["total"]:
        holds = f"{ky['holds']} of your {_plural(ky['total'], 'table')} have a key that holds when I count the rows."
    else:
        holds = f"I read {_plural(summary['tables'], 'table')}; nothing could be counted yet."
    rule, finding = "none", ""
    failed = [r for r in links if r["state"] == "does not hold"]
    if totals["doubles"] and totals["rows"]:
        t = totals["rows"][0]
        rule = "doubled_total"
        finding = (f"{t['header']}.{t['amounts'][0]} repeats on every {t['line']} row, so a sum over those rows counts "
                   f"it more than once." if totals["doubles"] == totals["counted"]["checked"] else
                   f"{totals['doubles']} of {totals['counted']['checked']} header totals repeat on every line row they "
                   f"join, so a sum over those rows counts them more than once.")
    elif failed:
        r = failed[0]
        o = r["counted"].get("orphans")
        rule = "link_fails"
        finding = (f"{_plural(o, r['from'] + ' row') if isinstance(o, int) else 'Some ' + r['from'] + ' rows'} "
                   f"{'points' if o == 1 else 'point'} at nothing in {r['to']}, so that link does not hold yet.")
    elif keys["without_key"]:
        rule = "no_key"
        finding = f"{keys['without_key'][0]} has no column that makes each row unique, so nothing can point at it yet."
    elif decisions["unlinked_columns"]:
        u = decisions["unlinked_columns"][0]
        rule = "unlinked_column"
        finding = f"{u['table']}.{u['column']} looks like a link to {', '.join(u['candidates'][:2])}, but no rule links it."
    else:
        finding = "Nothing repeats a total, and every link I counted holds."
    n = decisions["count"]
    if n:
        needs = (f"{_plural(n, 'thing needs', 'things need')} you. "
                 + ("It is" if n == 1 else "Each is") + " one short question with answers to choose from.")
    elif lk["not_counted"] or ky["not_counted"]:
        needs = "Nothing needs you yet, but some checks were not counted: count again before you build."
    else:
        needs = "Nothing needs you before a build."
    return {"holds": holds, "finding": finding, "finding_rule": rule, "needs": needs}


def _status(summary: dict, decisions: dict) -> dict:
    """The status in words (design 3.2, C as the heading): from the counts, by fixed rules, never a score."""
    lk, ky = summary["links"], summary["keys"]
    counted = lk["total"] - lk["not_counted"] + ky["total"] - ky["not_counted"]
    fails = lk["fails"] + ky["fails"]
    n = decisions["count"]
    if not counted:
        return {"id": "not_counted", "words": "Not counted yet"}
    if not ky["holds"]:
        return {"id": "needs_you", "words": "Needs you first"}
    if n or fails:
        left = n + (fails if not n else 0)
        return {"id": "almost", "words": f"Ready to build, with {_plural(left, 'question')} left"}
    return {"id": "ready", "words": "Ready to build"}


def _part(c: dict) -> dict:
    return {k: int(c.get(k) or 0) for k in ("total", "holds", "fails", "no_rows", "not_counted")}


# ------------------------------------------------------------------ the report -------------------------------------

def compose(review: dict, *, source: dict | None = None, sample: bool = False, generated_at: str | None = None,
            checked: str | None = None) -> dict:
    """The data audit of one review file (review.build, as the session's Check made it, decisions laid over it).
    `source`: the names the person chose (workspace, source, schema); `sample`: the synthetic shop; `checked`: words
    for when the counts were made, where the review file has no time (the sample's counts on seed.py's rows)."""
    from . import __version__, graphs, studio_state as ss
    rv = _review.read(review)
    plan = ss.plan_of_review(rv)
    state = ss.build(plan, rv, version=2)
    src = dict(rv.get("source") or {})
    if source:
        src.update({k: str(v) for k, v in source.items() if k in ("workspace", "source", "schema") and v})
    areas = graphs.analyze(plan, None).get("areas") or []
    unlinked = graphs.unlinked_references(plan)
    tables = _tables(state, areas)
    keys = _keys(state, list(plan.keyless or []))
    links = _links(state)
    decisions = _decisions(rv, unlinked)
    totals = _totals(plan, rv)
    personal = _personal(state)
    c = rv.get("counts") or {}
    summary = {"tables": len(tables), "keys": _part(c.get("keys") or {}), "links": _part(c.get("links") or {}),
               "without_key": len(keys["without_key"]), "needs_you": decisions["count"],
               "doubled_totals": totals["doubles"], "personal_columns": len(personal),
               "personal_tables": len({p["table"] for p in personal}), "sentence": str(c.get("sentence") or "")}
    sentences = _sentences(summary, keys, links, totals, decisions)
    report = {
        "format": FORMAT, "version": VERSION, "experimental": True, "read_only": True, "status": STATUS,
        "title": TITLE, "subtitle": SUBTITLE, "sample": bool(sample),
        "head": {"platform": src.get("platform"), "workspace": src.get("workspace"), "source": src.get("source"),
                 "schema": src.get("schema"), "engine": f"Krusgraph {__version__}", "plan_id": rv.get("plan_id"),
                 "schema_fingerprint": rv.get("schema_fingerprint"),
                 "checked_at": state["checks"].get("checked_at") or checked or NOT_CHECKED,
                 "generated_at": generated_at},
        "summary": {**summary, "status": _status(summary, decisions), "sentences": sentences,
                    "build": _build(plan, rv, keys, decisions, sample)},
        "sections": {"sources": {"platform": src.get("platform"), "workspace": src.get("workspace"),
                                 "source": src.get("source"), "schema": src.get("schema"), "tables": len(tables),
                                 "scope": rv.get("scope")},
                     "tables": tables[:MAX_ROWS], "keys": {**keys, "rows": keys["rows"][:MAX_ROWS]},
                     "links": links[:MAX_ROWS], "decisions": decisions, "totals": totals,
                     "personal": personal[:MAX_ROWS], "not_read": _not_read(rv, links, keys),
                     "next": _next(rv, decisions, keys, links, totals)[:MAX_ROWS]},
        "map": {"tables": [{"name": t["table"], "role": t["role"]} for t in tables][:MAX_ROWS],
                "links": [{"from": r["from"], "to": r["to"], "state": r["state"]} for r in links][:MAX_ROWS]},
        "foot": {"draft": DRAFT_LINE, "values": NO_VALUES, "kept": NOT_KEPT, **({"sample": SAMPLE_LINE} if sample else {})},
    }
    return report


def card(report: dict) -> dict:
    """The result card: the status in words, the three sentences, the counted numbers and what can be built."""
    s = report["summary"]
    return {"status": s["status"], "sentences": [s["sentences"][k] for k in ("holds", "finding", "needs")],
            "numbers": [[f"{s['links']['holds']} of {s['links']['total']}", "links hold"],
                        [f"{s['keys']['holds']} of {s['keys']['total']}", "keys hold"],
                        [str(s["needs_you"]), "need you"]],
            "build": s["build"], "button": BUILD_BUTTON, "sample": report["sample"]}


# ------------------------------------------------------------------ Markdown ---------------------------------------

def _cell(x) -> str:
    return str(x if x is not None else "").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _counted_words(d: dict) -> str:
    return ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in d.items()) or NOT_CHECKED


def markdown(report: dict) -> str:
    """The report for a person: the same content as the JSON, section by section. No row value, ever."""
    h, s, x = report["head"], report["summary"], report["sections"]
    where = " › ".join(str(h[k]) for k in ("workspace", "source", "schema") if h.get(k))
    out = [f"# {report['title']}: {where or 'the source'}", "", f"_{report['subtitle']}._ Status: **{report['status']}**.", ""]
    if report["sample"]:
        out += [f"> {report['foot']['sample']}", ""]
    out += [f"- Checked: {h['checked_at']}", f"- Made: {h.get('generated_at') or '—'}", f"- Engine: {h['engine']}",
            f"- Plan: {h['plan_id']} (schema {h['schema_fingerprint']})", ""]
    out += ["## Summary", "", f"**{s['status']['words']}.**", ""]
    out += [f"- {s['sentences'][k]}" for k in ("holds", "finding", "needs")]
    out += ["", f"Counted: {s['sentence'] or NOT_CHECKED}", "", "### What you can build from this", ""]
    out += [f"- {b['words']} ({b['term']}): {b['said']}" for b in s["build"]]
    out += ["", f"{BUILD_BUTTON} opens a dry run first; nothing is created until you confirm the names.", ""]
    src = x["sources"]
    out += ["## Where the data is", "", f"- Platform: {src.get('platform') or NOT_CHECKED}",
            f"- Workspace: {src.get('workspace') or '—'}", f"- Source: {src.get('source') or '—'}",
            f"- Schema: {src.get('schema') or '—'}", f"- Tables read: {src['tables']}", ""]
    out += ["## Tables and roles", "", "| Table | Role | Subject area | Columns | Rows counted |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {_cell(t['table'])} | {_cell(t['role'])} | {_cell(t['area'] or '—')} | {_cell(t['columns'])} | {_cell(t['rows'])} |"
            for t in x["tables"]]
    out += ["", "## What makes each row unique (keys)", "", "| Table | Key | Rule | State | Counted |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {_cell(k['table'])} | {_cell(_cols(k['columns']))} | {_cell(k['rule'])} | {_cell(k['state'])} | {_cell(_counted_words(k['counted']))} |"
            for k in x["keys"]["rows"]]
    if x["keys"]["without_key"]:
        out += ["", "Without a key: " + ", ".join(x["keys"]["without_key"]) + "."]
    out += ["", "## Links between tables (relationships)", "", "| From | To | Rule | State | Counted |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {_cell(r['from'] + '.' + _cols(r['columns']))} | {_cell(r['to'] + '.' + _cols(r['target_columns']))} | "
            f"{_cell(r['rule'])} | {_cell(r['state'])} | {_cell(_counted_words(r['counted']))} |" for r in x["links"]]
    d = x["decisions"]
    out += ["", "## What needs a person", ""]
    if not d["count"] and not d["unlinked_columns"]:
        out.append("Nothing.")
    out += [f"- {o['about']} ({o['rule']}): {o['why']} " + " ".join(o["evidence"]) for o in d["open"]]
    out += [f"- {q['question']}" for q in d["questions"]]
    out += [f"- {u['table']}.{u['column']}: no rule links it ({u['why']}; candidates: {', '.join(u['candidates'])})."
            for u in d["unlinked_columns"]]
    t = x["totals"]
    out += ["", "## Totals that a join repeats", "", t["rule"], "", f"Counted: {t['said']}.", ""]
    out += [f"- {r['header']}.{', '.join(r['amounts'])} over {r['line']} ({r['join']}, {r['rule']})" for r in t["rows"]] or ["- None found."]
    out += ["", "## Columns that look like personal data", "", "By name and rule only; no value is read or shown.", ""]
    out += [f"- {p['table']}.{p['column']}: {p['rule']} ({p['what']})" for p in x["personal"]] or ["- None found."]
    out += ["", "## What was not read or counted", ""] + [f"- {n}" for n in x["not_read"]]
    out += ["", "## Next steps", "", "| About | Suggested action | Owner | Status |", "| --- | --- | --- | --- |"]
    out += [f"| {_cell(n['about'])} | {_cell(n['action'])} | {_cell(n['owner'])} | {_cell(n['status'])} |" for n in x["next"]]
    f = report["foot"]
    out += ["", "---", "", f["draft"], f["values"], f["kept"], ""]
    return "\n".join(out)
