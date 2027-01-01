"""OSSMIG2 (1 January 2027): create_semantic_model's `metrics`: another platform's semantic files, whose metrics become
measures of the model. Behind KRUSGRAPH_MIGRATION_METRICS (metrics.py); off, the argument is not listed and is ignored.

    metrics={"sales.yaml": "<the file's text>", "replace": ["Revenue"], "skip": ["Old margin"]}

What happens, in the signed-in user's own connection and with their permissions, reads only until dry_run=false:

1. the files are read as in migration_compare (semantic.py), and their keys and relationships are counted on the landed rows;
   the ones that hold are added to the plan, as if given in `keys` and `confirmed`, and a key or link given in the call wins;
2. each metric is translated or held back (metric_dax.py), and what it needs from the rows is counted;
3. the measures join the ones Krusgraph suggests. A suggested measure with the same name or the same DAX gives way, and is listed;
4. the dry run lists every measure with its source text, DAX, table, format and description, apart from them every metric
   that is not carried over, with the reason, and the measures the model in the workspace already has by the same name.

A measure of the same name with other DAX is never replaced in silence: dry_run=false is refused until its name stands in
`replace` (the file's metric takes its place) or `skip` (the file's metric is left out). An update sends the model's whole
definition, as it did before this argument; `replaces` lists what leaves the model."""
from __future__ import annotations

from . import metrics, semantic
from .metadata import SourceModel

MAX_LISTED = 200
OPTIONS = ("replace", "skip")


def check(given) -> dict | None:
    """{files, replace, skip, readings}, or None when nothing is given. ValueError says what is wrong with it."""
    if given in (None, {}, ""):
        return None
    if not isinstance(given, dict):
        raise ValueError('metrics: give {file name: text}, for example {"sales.yaml": "..."}')
    opts = {}
    for k in OPTIONS:
        v = given.get(k) if not isinstance(given.get(k), dict) else None
        if k in given and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            raise ValueError(f"metrics: {k} is a list of measure names")
        opts[k] = {x.strip().lower() for x in v or []}
    files = {str(k): v for k, v in given.items() if k not in OPTIONS}
    rest, found = semantic.split(files)
    left = sorted(set(rest) if rest is not files else set(files)) if not found or rest is not files else []
    if left:
        raise ValueError(f"metrics: {', '.join(x[:80] for x in left[:5])} is not a semantic file: give a Snowflake semantic view (YAML or CREATE SEMANTIC "
                         "VIEW), a Databricks metric view, an Apache Ossie document or dbt's semantic_manifest.json as text")
    if not found:
        raise ValueError("metrics: no semantic file was given")
    readings = semantic.read_all(found)
    if not any(r.get("read") for r in readings):
        raise ValueError("metrics: " + "; ".join(f"{r['file']}: {r.get('why')}" for r in readings)[:800])
    return {**opts, "readings": readings}


class Work:
    """One call's work: from the files and the landed tables to the measures of the draft."""

    def __init__(self, asked: dict, schema, execute, make_plan, keys=None, confirmed=None, dialect: str = "tsql"):
        from .. import evidence
        self.asked, self.execute, self.dialect = asked, execute, dialect
        readings = asked["readings"]
        fd = semantic.feed(readings, SourceModel("", schema.schema), schema, keys, [c for c in confirmed or [] if "source" in c])
        k, c = semantic.arguments(fd, keys, confirmed)
        p = make_plan(k, c)
        tables = sorted({x["table"] for x in fd["datasets"] if "table" in x})
        v = evidence.validate(p, execute, max_items=200, tables=tables) if tables else {}
        self.layer = semantic.status(readings, fd, v, "not counted")
        self.datasets = fd["datasets"]
        holds = {e["plan"]["table"] for e in self.layer["keys"] if e["declared_status"] == "holds"}
        kept = [e["plan"] for e in self.layer["links"] if e["declared_status"] == "holds"]
        same = lambda a, b: (a["source"], tuple(a["source_cols"]), a["target"]) == (b["source"], tuple(b["source_cols"]), b["target"])   # noqa: E731
        self.keys = {**{t: cols for t, cols in fd["keys"].items() if t in holds}, **(keys or {})} or None
        self.confirmed = ([x for x in fd["confirmed"] if any(same(x, y) for y in kept)] + list(confirmed or [])) or None
        self.got: dict = {}

    def draft(self, p, tables, draft) -> dict:
        """The model's draft with the measures in it. draft(measures) -> semantic_model.draft's answer."""
        def one(good: list[dict]) -> dict:
            good = [m for m in good if m["name"].lower() not in self.asked["skip"]]
            return draft([{"table": m["table"], "column": m["column"], "name": m["name"], "expression": m["dax"], "format": m["format"],
                           "why": f"metric {m['metric']} in {m['file']}", "said": m["said"]} for m in good])
        only = {t.lower() for t in tables} if tables else None
        g = metrics.for_model(self.asked["readings"], self.layer, self.datasets, p, self.execute, one, self.dialect, None, only)
        self.skipped = [m for m in g["good"] if m["name"].lower() in self.asked["skip"]]
        g["good"] = [m for m in g["good"] if m not in self.skipped]
        g["bad"] += [{**{k: m[k] for k in ("file", "metric", "expression")}, "why": "left out: its name is in skip", "dax": m["dax"]} for m in self.skipped]
        metrics.add_texts(g["drafted"]["parts"], *metrics.texts(self.asked["readings"], self.datasets, p.schema))
        self.got = g
        return g["drafted"]

    def clashes(self, live: dict) -> tuple[list[dict], str | None]:
        """(the model's measures with a metric's name and other DAX, why that is not known). live: server._live_model."""
        from ..model_compare import from_tmdl
        if live.get("item") is None and live.get("listed", True):
            return [], None
        if live.get("parts") is None:
            return [], "the model in the workspace could not be read, so whether it has measures with these names is not known"
        plain = lambda x: " ".join(str(x).split())   # noqa: E731
        now = {name.lower(): (t, name, m["expression"]) for t, tt in from_tmdl(live["parts"])["tables"].items() for name, m in (tt.get("measures") or {}).items()}
        out = []
        for m in self.got["good"]:
            hit = now.get(m["name"].lower())
            if hit and plain(hit[2]) != plain(m["dax"]):
                out.append({"measure": hit[1], "table": hit[0], "in_the_model_now": hit[2][:2000], "from_the_file": m["dax"],
                            "decided": "replace" if m["name"].lower() in self.asked["replace"] else None})
        return out, None

    def answer(self, clashes: list[dict], unknown: str | None) -> dict:
        g = self.got
        good, bad, links = g["good"], g["bad"], self.layer["links"]
        open_ = [c for c in clashes if not c["decided"]]
        out = {
            "says": f"{len(good)} of {len(good) + len(bad)} metrics become measures; {len(bad)} are not carried over, each with the reason."
                    + (f" {len(open_)} have the name of a measure the model has with other DAX: see same_name." if open_ else ""),
            "files": [{k: r.get(k) for k in ("file", "label", "version", "why") if r.get(k)} for r in self.asked["readings"]],
            "measures": [{"name": m["name"], "metric": m["metric"], "file": m["file"], "table": m["table"], "source_text": m["expression"], "dax": m["dax"],
                          "format": m["format"], "description": m["said"], **({"note": m["note"]} if m.get("note") else {})} for m in good[:MAX_LISTED]],
            "not_carried_over": bad[:MAX_LISTED],
            "links": [{"relationship": e["relationship"], "from": e["from"], "to": e["to"], "status": e["declared_status"], "says": e.get("says") or e.get("reason")}
                      for e in links[:MAX_LISTED]],
            "checked_on_the_rows": g["counted"],
            "suggested_left_out": g["drafted"]["summary"].get("suggested_left_out") or [],
            "after": "migration_compare, with the same files in `export`, gives the queries that compare each measure with its source.",
        }
        for k, n in (("measures", len(good)), ("not_carried_over", len(bad))):
            if n > MAX_LISTED:
                out[f"{k}_not_listed"] = n - MAX_LISTED
        if clashes or unknown:
            out["same_name"] = {"measures": clashes, "says": unknown or (
                "An update sends the whole definition, so these measures would get the file's DAX. Put a name in metrics.replace to accept that, or in "
                "metrics.skip to leave the file's metric out; to keep the model as it is, build under another name.")}
        return {k: v for k, v in out.items() if v not in ([], None)}

    @staticmethod
    def fit(out: dict, fits) -> None:
        """The two lists of metrics within the answer's size: what is not listed is counted, never left out in silence."""
        m = out["metrics"]
        for k in ("not_carried_over", "measures"):
            n = len(m.get(k) or []) + m.get(f"{k}_not_listed", 0)
            while len(m.get(k) or []) > 5 and not fits(out):
                m[k] = m[k][:len(m[k]) // 2]
                m[f"{k}_not_listed"] = n - len(m[k])
                m["too_long"] = "the answer has room for these only; give a file with fewer metrics, or some of them in skip, to read every one"

    def refusal(self, clashes: list[dict], unknown: str | None, name: str) -> dict | None:
        """Why dry_run=false stops here, or None."""
        open_ = [c["measure"] for c in clashes if not c["decided"]]
        if unknown and not all(m["name"].lower() in self.asked["replace"] for m in self.got["good"]):
            return {"error": f"Nothing was sent: {unknown}.", "kind": "already_exists",
                    "hint": "Build under another name, or put every metric's name in metrics.replace to accept that a measure of that name is replaced."}
        if open_:
            return {"error": f"Nothing was sent: {name} already has {len(open_)} measure(s) with a metric's name and other DAX: {', '.join(open_[:20])}.",
                    "kind": "already_exists", "same_name": clashes,
                    "hint": "Put each name in metrics.replace (the file's metric takes its place) or metrics.skip (the metric is left out), and make the dry run again."}
        return None


