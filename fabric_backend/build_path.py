"""DBTC1: "How do you build today?", an optional step in /app after the check (guided_app.py), off by default.

The person picks how the team builds: SQL and Git (dbt), Spark notebooks, views, or low-code (Dataflow Gen2). The answer
names the Krusgraph draft that fits and the section of docs/CHOOSE-DBT-OR-NOTEBOOKS.md that says when each path fits.
It only routes: it calls no tool, reads nothing from Fabric and creates nothing. The words below are fixed text chosen
by the button the person taps (or a typed name, matched by guided_app.match_choice's fixed rules); no AI model.

Switch: KRUSGRAPH_BUILD_PATH=1 (read on every request). Off, nothing changes: the check's answer has no new button, and
a request with step "build_path" gets the same refusal as any other step the endpoint does not take
(tests/test_dbtc1_build_path.py compares the answers byte for byte).
"""
from __future__ import annotations

import os

ENV = "KRUSGRAPH_BUILD_PATH"
STEP = "build_path"
QUESTION = "How do you build today?"
GUIDE = "https://github.com/Krusmaster/fabric-backend/blob/main/docs/CHOOSE-DBT-OR-NOTEBOOKS.md"
ONLY_ROUTES = ("This step only points to a draft. Nothing is read from Fabric and nothing is created here; every draft "
               "is built from the plan you just checked.")
_ON = {"1", "true", "yes", "on"}

# key: (button label, hint, the Builder's answer, the guide's section anchor). Tool names are the server's own.
PATHS: dict[str, tuple[str, str, str, str]] = {
    "sql_git": (
        "SQL and Git", "dbt, tests in CI",
        "dbt on a Fabric Warehouse. Ask Krusgraph for dbt_schema with project=true and check_rows=true: a dbt project "
        "for the dbt-fabric adapter, drafted from this checked plan, with staging models, marts only over links counted "
        "many-to-one, and tests from the checks (a header amount summed once, a key over several columns). Krusgraph "
        "writes the files and runs no dbt; you run it in your own repository. We have not run it against a Warehouse.",
        "dbt-on-a-fabric-warehouse"),
    "spark": (
        "Spark notebooks", "lakehouse Delta tables",
        "PySpark notebooks on the lakehouse. silver_notebook_draft drafts a notebook that writes silver Delta tables from "
        "this checked plan: one row per checked key, a broken reference to quarantine. gold_views_draft drafts the gold "
        "views over them. create_silver_notebook and create_gold_views show a dry run first and create only after your "
        "yes. A mixed path is in the guide: notebooks for silver, dbt for gold.",
        "pyspark-notebooks-on-a-lakehouse"),
    "views": (
        "Views", "a thin gold layer",
        "Views over the tables you have. create_views shows, as a dry run, wide T-SQL views from this checked plan for "
        "the SQL analytics endpoint or a warehouse: one per fact table with its dimensions, one per header table. "
        "On a lakehouse with silver tables, gold_views_draft drafts materialized lake views (Spark SQL) instead.",
        "views-for-a-thin-gold-layer"),
    "low_code": (
        "Low-code", "Dataflow Gen2",
        "Dataflow Gen2. Krusgraph drafts no dataflow. It gives the person who builds one the checked plan as a "
        "hand-over: data_dictionary (keys, links and the rules behind them), join_path (how two tables connect, with "
        "the SQL) and review_plan (the plan and your decisions as a file).",
        "dataflow-gen2-for-low-code-teams"),
}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(ENV, "").strip().lower() in _ON


def _place(chosen: dict) -> dict:
    return {k: str(chosen[k]) for k in ("workspace", "source", "schema") if isinstance(chosen.get(k), str) and chosen[k]}


def offer(v: dict) -> None:
    """The check's answer gains one secondary button, after the start tool's own Next."""
    place = _place(v.get("chosen") or {})
    v.setdefault("buttons", []).append({"label": QUESTION, "hint": "points to a draft; creates nothing",
                                        "arguments": {**place, "step": STEP}})


def _question(place: dict) -> dict:
    return {"stage": STEP, "who": "onto", "say": QUESTION, "line": ONLY_ROUTES, "chosen": place,
            "choices": [{"label": label, "hint": hint, "arguments": {**place, "step": STEP, "path": key}}
                        for key, (label, hint, _, _) in PATHS.items()],
            "buttons": [{"label": "Back to the check", "arguments": {**place, "step": "check"}}]}


def _route(place: dict, key: str) -> dict:
    label, _, text, anchor = PATHS[key]
    return {"stage": STEP, "who": "builder", "say": text, "line": f"When each path fits: {GUIDE}#{anchor}",
            "chosen": place, "path": key,
            "buttons": [{"label": "Next: Decide", "primary": True, "arguments": {**place, "step": "decide"}},
                        {"label": "Choose another way", "arguments": {**place, "step": STEP}},
                        {"label": "Back to the check", "arguments": {**place, "step": "check"}}]}


def answer(data: dict) -> dict:
    """The step's answer for {workspace?, source?, schema?, path?, text?}: the question, or the route for one path.
    A typed `text` is matched against the four labels by guided_app.match_choice's fixed rules."""
    from .guided_app import NAME_MAX, match_choice
    place = _place({k: str(data[k]).strip()[:NAME_MAX] for k in ("workspace", "source", "schema")
                    if isinstance(data.get(k), str) and data[k].strip()})
    key = data.get("path")
    if isinstance(key, str) and key in PATHS:
        return _route(place, key)
    text = str(data.get("text") or "").strip()[:NAME_MAX]
    if text:
        labels = {PATHS[k][0]: k for k in PATHS}
        hit, candidates = match_choice(text, list(labels))
        if hit:
            return _route(place, labels[hit])
        say = (f"More than one way matches “{text}”: {', '.join(candidates)}. Pick one."
               if candidates else f"No way here matches “{text}”. Pick one of the four.")
        return {**_question(place), "match": {"text": text, "candidates": candidates, "say": say}}
    return _question(place)
