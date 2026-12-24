"""Round LC1 (20 December 2026): the caretaker in /app looks after the pipeline's code (docs/PIPELINE-CARE.md).

docs/LIFECYCLE-DESIGN.md sections 2 to 4, at level 0 (suggest only), for the issue classes that break a pipeline's
notebooks over time: a column gone, renamed, new or of another type in the source, a table gone or not found, an import
error, the pipeline's own drift step stopping the run, and a capacity limit (which no change to the code mends). No AI
model: each class is one fixed rule (CC1 to CC9 below) over what guided_care.py's readers already read, as the person:

  the last pipeline run   run_results.answer: the failed step, Fabric's own error text and run_results.classify's
                          category (a heuristic on that text, said as one)
  the source now          review.build's since_previous: drift.snapshot_diff of the plan's snapshot and the source now
  the plan                the product's review.json (its snapshot: tables, columns, types, keys)

Each issue says what is wrong in plain words, quotes Fabric's text where a run failed (a value in quotes after "value",
as a cast error gives it, is masked: never a row value), and proposes its fix:

  fix "update"   Update the build in place (guided_care's update_build): AP2's dry run on the product's review, which
                 re-plans the source now and rebuilds the pipeline's notebooks; the dry run shows each notebook's change
                 against the notebook in Fabric now (changes(), below), and nothing is written until the person
                 confirms the names, as for every Create.
  fix "wait"     No change to the code: the capacity was paused or busy. Resume it or wait, then run the pipeline once
                 (guided_care's run_pipeline, its own preview and confirm).

Nothing here calls Fabric: diagnose() is a pure function of what the readers gave, and changes() gets a reader for the
notebooks in Fabric from the dry run. A fix is never said to have worked until a later read shows it: after the update's
Create, the next report reads the pipeline's next run (held(): "succeeded" or "failed again", or "no run since").
"""
from __future__ import annotations

import difflib
import re

TITLE = "Pipeline code"
SOURCE = "from the last pipeline run and the source now, compared with the plan"
CHECKED_BY = "Checked by rules, not by AI"
QUOTE_MAX = 300                    # characters of Fabric's own text quoted on one issue
MAX_ISSUES = 8
MAX_DIFF_LINES = 120               # per notebook; the rest is counted, not shown
CODE_CATEGORIES = ("import_error", "table_not_found", "column_not_found", "cast_failed", "drift_stopped")
NOTEBOOK_OUTPUTS = ("pipeline", "silver_notebook", "gold_views")
FIX_WORDS = {
    "update": ("Update the build in place rebuilds the pipeline's notebooks from the source now. Its dry run shows each "
               "notebook's change against the one in Fabric; nothing is written until you confirm."),
    "wait": ("No change to the code mends this. A person resumes the capacity, or waits for its load to fall, and then "
             "runs the pipeline once."),
}
AFTER = ("Whether the fix works shows only in the next run: after Create, run the pipeline once and read the report "
         "again. Krusgraph says it held only when that run succeeds.")

# Type families for CC4 (a widening change keeps every value; any other change can lose some)
_INT = ("tinyint", "smallint", "int", "bigint")
_ALIAS = {"integer": "int", "long": "bigint", "short": "smallint", "byte": "tinyint", "real": "float",
          "nvarchar": "varchar", "nchar": "char", "text": "string", "datetime": "timestamp", "datetime2": "timestamp"}
_TEXT = ("string", "varchar", "char")
_VALUE = re.compile(r"(?i)(\bvalue\s+)('[^']*'|\"[^\"]*\")")
_COLUMN_NAMES = (re.compile(r"(?i)\bname\s+`([^`]+)`\s+cannot be resolved"),
                 re.compile(r"(?i)cannot resolve\s+'?`?([A-Za-z0-9_.`]+?)`?'?\s+given"),
                 re.compile(r"(?i)\bcolumn\s+[`'\"]([^`'\"]+)[`'\"]\s+does not exist"),
                 re.compile(r"(?i)invalid column name\s+'([^']+)'"))
_TABLE_NAMES = (re.compile(r"(?i)table or view\s+((?:`[^`]+`\.?)+)\s+cannot be found"),
                re.compile(r"(?i)table or view not found:\s*([A-Za-z0-9_.`]+)"),
                re.compile(r"(?i)invalid object name\s+'([^']+)'"),
                re.compile(r"(?i)\b(?:table|view)\s+`?([A-Za-z0-9_.`]+?)`?\s+(?:was\s+)?not\s+found"))


def masked(text) -> str:
    """Fabric's own text, cut to QUOTE_MAX, with a quoted value after the word "value" masked (a cast error names the
    row value it could not cast). Otherwise as Fabric wrote it."""
    t = " ".join(str(text or "").split())
    t = _VALUE.sub(lambda m: m.group(1) + m.group(2)[0] + "…" + m.group(2)[0], t)
    return t if len(t) <= QUOTE_MAX else t[: QUOTE_MAX - 1] + "…"


def _last(name: str) -> str:
    return name.replace("`", "").split(".")[-1].strip().lower()


def column_named(message) -> str | None:
    """The column Fabric's text says it cannot find, or None."""
    for rx in _COLUMN_NAMES:
        m = rx.search(str(message or ""))
        if m:
            return _last(m.group(1)) or None
    return None


def table_named(message) -> str | None:
    """The table or view Fabric's text says it cannot find (its last name part, lower case), or None."""
    for rx in _TABLE_NAMES:
        m = rx.search(str(message or ""))
        if m:
            return _last(m.group(1)) or None
    return None


def _family(t) -> str:
    t = str(t or "").lower().split("(")[0].strip()
    return _ALIAS.get(t, t)


def widens(old, new) -> bool:
    """CC4's fixed table: True when every value of `old` fits `new` (a larger integer, float to double, date to
    timestamp, anything to text, or a decimal to a larger one)."""
    a, b = _family(old), _family(new)
    if a == b:
        m_old, m_new = re.search(r"\((\d+)", str(old or "")), re.search(r"\((\d+)", str(new or ""))
        return not (m_old and m_new) or int(m_new.group(1)) >= int(m_old.group(1))
    if a in _INT and b in _INT:
        return _INT.index(b) > _INT.index(a)
    if b in _TEXT:
        return True
    return (a, b) in {("float", "double"), ("date", "timestamp")} or (a in _INT and b in ("bigint", "decimal", "double"))


def _issue(rule: str, cls: str, severity: str, what: str, fix: str, obj: str, fabric: str | None = None, **more) -> dict:
    out = {"rule": rule, "class": cls, "severity": severity, "object": obj, "what": what, "fix": fix,
           "fix_words": FIX_WORDS[fix]}
    if fabric:
        out["fabric_says"] = fabric
    return {**out, **more}


def _key_of(plan_tables: dict, table: str) -> list[str]:
    t = next((v for k, v in (plan_tables or {}).items() if k.lower() == str(table).lower()), None) or {}
    return [str(c).lower() for c in t.get("key") or []]


def _in_plan(plan_tables: dict, table: str) -> bool:
    return any(k.lower() == str(table).lower() for k in plan_tables or {})


def failed_steps(last_run: dict | None) -> list[dict]:
    """The failed steps of a pipeline run as run_results.answer gives it (the run's own failure when no step says one):
    [{step, notebook, message, error_code, category}]. Nothing for a run that did not fail."""
    if not last_run or last_run.get("status") != "Failed":
        return []
    out = []
    for a in last_run.get("activities") or []:
        if a.get("status") != "Failed":
            continue
        f = a.get("failure") or {}
        out.append({"step": str(a.get("activity") or ""), "notebook": str(a.get("notebook") or ""),
                    "message": str(f.get("message") or ""), "error_code": str(f.get("errorCode") or ""),
                    "category": str((a.get("diagnosis") or {}).get("category") or "unknown")})
    if not out and (last_run.get("failure") or {}).get("message"):
        f = last_run["failure"]
        out.append({"step": "", "notebook": "", "message": str(f.get("message") or ""), "error_code": str(f.get("errorCode") or ""),
                    "category": str((last_run.get("diagnosis") or {}).get("category") or "unknown")})
    return out


def _where(f: dict) -> str:
    return f" in the step {f['step']}" if f.get("step") else ""


def diagnose(failed: list[dict] | None, changes: dict | None, plan_tables: dict | None) -> list[dict]:
    """The pipeline's code issues, by rules CC1 to CC9, worst first. `failed` is failed_steps(); `changes` is
    drift.snapshot_diff of the plan and the source now (None when the source was not read); `plan_tables` the plan's
    snapshot tables. Pure: the same input gives the same issues."""
    ch = changes or {}
    issues: list[dict] = []
    removed = [x for x in ch.get("columns_removed") or [] if isinstance(x, dict)]
    added = [x for x in ch.get("columns_added") or [] if isinstance(x, dict)]
    gone_tables = {str(t).lower() for t in ch.get("tables_removed") or []}
    failed = [f for f in failed or [] if isinstance(f, dict)]
    quoted: set[int] = set()

    def quote_for(col: str | None = None, table: str | None = None, cats: tuple = ()) -> tuple[str | None, bool]:
        """Fabric's text of the first failed step that names this column or table, or is of these categories."""
        for i, f in enumerate(failed):
            msg = f.get("message") or ""
            hit = ((col and column_named(msg) == col.lower()) or (table and table_named(msg) == table.lower())
                   or f.get("category") in cats)
            if hit:
                quoted.add(i)
                return masked(msg), True
        return None, False

    # CC2: in one table exactly one column gone and one new of the same type: by rule, a rename
    renamed: set[tuple[str, str]] = set()
    by_table: dict[str, tuple[list, list]] = {}
    for x in removed:
        by_table.setdefault(str(x.get("table")), ([], []))[0].append(x)
    for x in added:
        by_table.setdefault(str(x.get("table")), ([], []))[1].append(x)
    for table, (gone, new) in sorted(by_table.items()):
        if len(gone) == 1 and len(new) == 1 and _family(gone[0].get("type")) == _family(new[0].get("type")):
            a, b = str(gone[0].get("column")), str(new[0].get("column"))
            renamed |= {(table.lower(), a.lower()), (table.lower(), b.lower())}
            fabric, _ = quote_for(col=a, cats=("column_not_found",))
            key = a.lower() in _key_of(plan_tables or {}, table)
            issues.append(_issue("CC2", "schema_drift.dropped_column", "red", f"{table}.{a} is gone from the source and "
                                 f"{table}.{b} is new, of the same type ({_family(new[0].get('type'))}). By rule CC2 that "
                                 "looks like a rename; Krusgraph does not know that it is one."
                                 + (" The column is part of the table's key." if key else ""), "update", f"{table}.{a}",
                                 fabric, renamed={"from": a, "to": b},
                                 person=f"A measure, a report visual or an API field that used {a} is not renamed by the "
                                        "update; a person changes it."))
    # CC1: a column gone (and no rename)
    for x in removed:
        table, col = str(x.get("table")), str(x.get("column"))
        if (table.lower(), col.lower()) in renamed:
            continue
        key = col.lower() in _key_of(plan_tables or {}, table)
        fabric, _ = quote_for(col=col, cats=("column_not_found",))
        issues.append(_issue("CC1", "schema_drift.dropped_column", "red" if key or fabric else "amber",
                             f"{table}.{col} is gone from the source; the pipeline's notebooks were built from a plan that "
                             "has it" + (", as part of the table's key." if key else "."), "update", f"{table}.{col}", fabric))
    # CC3: a new column
    for x in added:
        table, col = str(x.get("table")), str(x.get("column"))
        if (table.lower(), col.lower()) in renamed:
            continue
        issues.append(_issue("CC3", "schema_drift.added_column", "info",
                             f"{table}.{col} ({x.get('type')}) is new in the source. Silver copies every column of its "
                             "table, but the plan the notebooks' drift step and check were built from does not have it.",
                             "update", f"{table}.{col}"))
    # CC4: a column of another type
    for x in ch.get("types_changed") or []:
        if not isinstance(x, dict):
            continue
        table, col = str(x.get("table")), str(x.get("column"))
        wide = widens(x.get("from"), x.get("to"))
        fabric, _ = quote_for(col=col, cats=("cast_failed",))
        issues.append(_issue("CC4", "schema_drift.retyped_column", "amber" if wide and not fabric else "red",
                             f"{table}.{col} changed type from {x.get('from')} to {x.get('to')}: "
                             + ("a widening change, every value still fits (by CC4's fixed table)." if wide else
                                "not a widening change by CC4's fixed table, so some values may not fit."),
                             "update", f"{table}.{col}", fabric,
                             **({} if wide else {"person": "A person checks the rows that would not fit before the update; "
                                                           "the update does not change any value."})))
    # CC5: a table gone from the source
    for t in sorted(gone_tables):
        name = next((k for k in plan_tables or {} if k.lower() == t), t)
        fabric, _ = quote_for(table=t)
        issues.append(_issue("CC5", "schema_drift.dropped_table", "red",
                             f"The table {name} is gone from the source. The update takes it out of the plan, and so out of "
                             "every notebook, view and model the build makes from it.", "update", name, fabric,
                             person="A report or an app that reads this table loses it; a person decides whether that is meant."))
    # CC6 to CC9: failed steps not quoted above, by their category
    for i, f in enumerate(failed):
        if i in quoted:
            continue
        cat, msg = f.get("category"), f.get("message") or ""
        fabric = masked(msg)
        if cat == "table_not_found":
            t = table_named(msg)
            if t and t in gone_tables:
                continue                                    # said by CC5
            if changes is None:
                where = "Whether the source still has it was not read."
            elif t and _in_plan(plan_tables or {}, t):
                where = ("The source still has this table, so the cause is where the notebook looks: its default "
                         "lakehouse or schema.")
            else:
                where = ("It is not one of the plan's source tables, so it is one a step writes (silver or gold): an earlier "
                         "step did not write it, or the notebook looks in another lakehouse or schema.")
            issues.append(_issue("CC6", "failed_run", "red", f"The run failed{_where(f)}: a table it reads is not there "
                                 f"under that name{(' (' + t + ')') if t else ''}. {where}", "update", f.get("notebook") or f.get("step") or "",
                                 fabric, sub_class=cat))
        elif cat == "column_not_found":
            col = column_named(msg)
            issues.append(_issue("CC6", "failed_run", "red", f"The run failed{_where(f)}: a column it reads is not there"
                                 + (f" ({col})" if col else "") + ". The source now still has the plan's columns, so the "
                                 "notebook in Fabric reads one the plan does not have: it was changed outside Krusgraph, "
                                 "or built from another plan.", "update", f.get("notebook") or f.get("step") or "", fabric,
                                 sub_class=cat))
        elif cat == "cast_failed":
            issues.append(_issue("CC4", "schema_drift.retyped_column", "red", f"The run failed{_where(f)}: a value did not "
                                 "cast to the type the notebook expects, and the source now has the plan's types.", "update",
                                 f.get("notebook") or f.get("step") or "", fabric, sub_class=cat,
                                 person="A person looks at the rows that do not cast; the update does not change any value."))
        elif cat == "import_error":
            issues.append(_issue("CC7", "failed_run", "red", f"The run failed{_where(f)}: the notebook imports a module or a "
                                 "name its Spark environment does not have. The notebooks Krusgraph writes import only "
                                 "what Fabric's Spark runtime has.", "update", f.get("notebook") or f.get("step") or "",
                                 fabric, sub_class=cat))
        elif cat == "drift_stopped":
            issues.append(_issue("CC8", "failed_run", "red", f"The pipeline's own drift step stopped the run{_where(f)} "
                                 "before anything was written: the source no longer matches the plan it was built from.",
                                 "update", f.get("notebook") or f.get("step") or "", fabric, sub_class=cat))
        elif cat == "capacity_paused_or_throttled":
            issues.append(_issue("CC9", "capacity_limit", "amber", f"The run failed{_where(f)} because the capacity was "
                                 "paused or busy. That is not a problem in the code or the data.", "wait",
                                 f.get("notebook") or f.get("step") or "", fabric))
    rank = {"red": 0, "amber": 1, "info": 2}
    issues.sort(key=lambda x: rank[x["severity"]])
    for x in issues:
        x["from_run"] = "fabric_says" in x
    return issues[:MAX_ISSUES]


def needs_update(issues: list[dict]) -> bool:
    return any(i["fix"] == "update" for i in issues or [])


def run_broke_on_code(issues: list[dict]) -> bool:
    """The latest run failed on something the code's update mends (a re-run of the same code fails the same way)."""
    return any(i["fix"] == "update" and i.get("from_run") for i in issues or [])


def headline(issues: list[dict]) -> str:
    if not issues:
        return ""
    first = issues[0]
    more = len(issues) - 1
    return f"By rule {first['rule']}: {first['what']}" + (f" ({more} more below.)" if more else "")


def block(issues: list[dict], held_lines: list[str] | None = None) -> dict | None:
    """The report's "Pipeline code" card, or None when there is nothing to say."""
    if not issues and not held_lines:
        return None
    state = ("bad" if any(i["severity"] == "red" for i in issues) else "warn" if any(i["severity"] == "amber" for i in issues)
             else "ok" if not issues else "info")
    return {"key": "code", "title": TITLE, "source": SOURCE, "title_note": CHECKED_BY, "state": state,
            "issues": [{k: i[k] for k in ("rule", "class", "severity", "object", "what", "fabric_says", "fix", "fix_words",
                                          "person", "renamed") if k in i} for i in issues],
            "held": list(held_lines or []), "after": AFTER if needs_update(issues) else ""}


# ------------------------------------------------------------------ the dry run: each notebook's change ---------------

def _code_lines(source: str) -> list[str]:
    from .verify_build import _code_lines as lines
    return lines(source)


def notebook_change(name: str, new: str, now: str | None) -> dict:
    """One notebook's change: the dry run's code against the code in Fabric now, cell source by cell source (Fabric's
    markers and metadata blocks left out, as verify_build compares them). `now` None: not in Fabric."""
    if now is None:
        return {"name": name, "state": "new", "words": f"{name} is not in Fabric under that name; Create writes it new."}
    old_l, new_l = _code_lines(now), _code_lines(new)
    if old_l == new_l:
        return {"name": name, "state": "same", "added": 0, "removed": 0,
                "words": f"{name}: the dry run's code is the same as in Fabric now; the update changes no line of it."}
    diff = list(difflib.unified_diff(old_l, new_l, f"{name} (in Fabric now)", f"{name} (the dry run)", n=2, lineterm=""))
    added = sum(1 for ln in diff if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff if ln.startswith("-") and not ln.startswith("---"))
    shown = diff[:MAX_DIFF_LINES]
    out = {"name": name, "state": "changes", "added": added, "removed": removed, "diff": "\n".join(shown),
           "words": f"{name}: {added} line{'' if added == 1 else 's'} added, {removed} removed, against the code in Fabric now."}
    if len(diff) > MAX_DIFF_LINES:
        out["cut"] = f"the first {MAX_DIFF_LINES} of {len(diff)} diff lines are shown"
    return out


def changes(outputs: list[dict], read_now, texts: dict | None = None) -> dict:
    """{output kind: [notebook_change]} for each item the dry run updates in place whose definition is a notebook: the
    pipeline (its silver, gold and check notebooks) and a stand-alone silver or gold notebook. `read_now(name)` gives the
    notebook-content.py in Fabric, None when there is none of that name, and may raise (said on that notebook). `texts`
    are the notebooks' texts by name as the dry run built them (server.NOTEBOOK_TEXTS), for an answer that left a long
    one out."""
    from .errors import explain
    out: dict = {}
    for x in outputs or []:
        kind = x.get("output")
        if kind not in NOTEBOOK_OUTPUTS or (x.get("decision") or {}).get("action") != "update":
            continue
        a = x.get("answer") or {}
        nbs = a.get("notebooks") if kind == "pipeline" else [a.get("notebook")]
        rows = []
        for nb in nbs or []:
            if not isinstance(nb, dict) or not nb.get("name"):
                continue
            new = nb.get("content") if isinstance(nb.get("content"), str) else (texts or {}).get(str(nb["name"]))
            if not isinstance(new, str):
                rows.append({"name": str(nb["name"]), "state": "not_shown",
                             "words": f"{nb['name']}: the dry run did not keep its text, so its change is not shown."})
                continue
            try:
                rows.append(notebook_change(str(nb["name"]), new, read_now(str(nb["name"]))))
            except Exception as exc:                             # noqa: BLE001 — said on that notebook, never hidden
                got = explain(exc, f"reading the notebook {nb['name']}")
                rows.append({"name": str(nb["name"]), "state": "not_read",
                             "words": f"{nb['name']}: not read, so its change is not shown ({str(got.get('error') or type(exc).__name__)[:200]})."})
        if rows:
            out[kind] = rows
    return out


def held(record: dict | None, last_run: dict | None) -> list[str]:
    """After an update in place this session confirmed for the product: what the pipeline's runs since say. A fix is
    said to have held only when a run that started after the update succeeded."""
    if not record:
        return []
    at = str(record.get("at") or "")
    when = at[:16].replace("T", " ") + " UTC"
    rules = ", ".join(record.get("rules") or []) or "the code care's rules"
    first = f"An update in place for {rules} was confirmed here at {when}."
    start = str((last_run or {}).get("startTimeUtc") or "")[:19]
    if not last_run or not start or start < at[:19]:
        return [first, "No run of the pipeline has started since, so whether the fix holds is not known yet."]
    st = last_run.get("status")
    if st == "Completed":
        return [first, f"The run that started at {start[:16].replace('T', ' ')} UTC succeeded (from the last pipeline run): "
                       "the fix held in that run."]
    if st == "Failed":
        return [first, f"The run that started at {start[:16].replace('T', ' ')} UTC failed again (from the last pipeline run): "
                       "the fix did not hold. The issues below say why."]
    return [first, "A run started since is not finished yet; read the report again when it has ended."]
