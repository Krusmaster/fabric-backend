"""krusgraph: Krusgraph's own capabilities as a read-only command for agents and people (round CL1, docs/CLI.md).

  krusgraph check                              what this install can do: version, sources, sign-in state, read-only
  krusgraph relationships --sample sap         keys and relationships, with the rule behind each (plan_backend)
  krusgraph plan --sample sap                  the keys and links checked against the rows, counts only (validate_plan)
  krusgraph receipt --sample sap               every number of plan with the SQL that counted it (receipt.py, BL1)
  krusgraph sap --sample sap                   the SAP tables and links the SAP pack recognises (sap_pack_draft)
  krusgraph analysis --sample sap36            which SAP analyses the data supports, by rules (analysis_plan)
  krusgraph skill                              the agent instructions (SKILL.md) this command ships with
  krusgraph demo faults                        the shop with five planted faults: what was planted, what Krusgraph
                                               found and the receipt SQL that proves it (BL21, docs/demo/PLANTED-FAULTS-WALK.md)
  krusgraph demo change [--sap]                the change-by-chat demo, scenario A on shop_lfd (B on sap_lfd with --sap),
                                               step by step as the chat shows it, against an in-memory Fabric
                                               (LFD9, docs/demo/CHANGE-BY-CHAT.md)

The structure follows HKUDS/CLI-Anything's harness conventions (read as documentation, no code copied): every command
answers JSON (`--json`, the default when stdout is not a terminal) or text for a person (`--human`), introspection
first, stable exit codes, and a SKILL.md for agents. It complements Microsoft's Fabric CLI (`fab`), which manages
workspaces and items; this command only runs Krusgraph's engine.

Safety (docs/CLI.md, "Safety model"): nothing here writes to Fabric, starts a process or sends anything anywhere. A
source is a sample in the package, local files, or the ODBC connection string in the FABRIC_ODBC environment variable
(the local server's sign-in, docs/LOCAL.md); a connection string or token is never accepted as an argument and never
printed. Only counting queries run against a connection. `--apply` is refused (exit 5).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

from . import __version__

SCHEMA_VERSION = "krusgraph-cli/1"
PROG = "krusgraph"

# Stable exit codes (docs/CLI.md and SKILL.md list them; tests/test_cl1_cli.py pins them).
OK, FAILED, USAGE, SOURCE, NEEDS_ROWS, REFUSED, CHECKS_FAILED, NOTHING_CHECKED, PARTLY_CHECKED = 0, 1, 2, 3, 4, 5, 6, 7, 8
EXIT_CODES = {
    OK: "ok",
    FAILED: "unexpected error inside Krusgraph (a bug: report it without customer data)",
    USAGE: "bad arguments or bad input (a typo, an unknown table, a file in the wrong shape)",
    SOURCE: "the source could not be opened (no such file or folder, FABRIC_ODBC not set, pyodbc missing, sign-in failed)",
    NEEDS_ROWS: "the command counts rows and the source has none (a columns list): use --sample, --folder or --odbc-from-env",
    REFUSED: "refused on purpose: this command does not write to Fabric (--apply)",
    CHECKS_FAILED: "plan --strict only: the answer is complete and a key or a link failed its check",
    NOTHING_CHECKED: "plan --strict only: the answer is complete and no key and no link was counted, so nothing passed",
    PARTLY_CHECKED: "plan --strict only: the answer is complete, nothing that was counted failed, and a key or a link could not be "
                    "counted (its query failed or timed out); result.validation.not_counted names it",
}

SAMPLES = {
    "sap": "the small synthetic SAP demo: 17 SAP-shaped tables, a few rows each (fabric_backend/sap_demo.py)",
    "sap36": "the 36-month synthetic SAP demo, about 130 000 rows, generated in memory (fabric_backend/sap_demo36.py)",
    "shop": "the synthetic shop schema: seven tables (fabric_backend/seed.py)",
}

ODBC_ENV = "FABRIC_ODBC"
MAX_FOLDER_BYTES = 512 * 1024 * 1024          # a folder of CSV/xlsx is read into memory; past this, say so instead
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_SCHEMA_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")

WRITE_REFUSAL = ("krusgraph does not write to Fabric: every command here reads and answers. Creating an API, a model, "
                 "views or notebooks goes through the Krusgraph MCP server's create_* tools, which run as a dry run first "
                 "and apply the server's own guards. Nothing was changed.")


class CliError(Exception):
    def __init__(self, code: int, kind: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.kind, self.message, self.hint = code, kind, message, hint


# ------------------------------------------------------------------ redaction -------------------------------------------

_SECRET_PAIRS = re.compile(r"(?i)\b(pwd|password|secret|client_?secret|token|access_?token|accountkey|sig)\s*=\s*('[^']*'|\"[^\"]*\"|\{[^}]*\}|[^;\s,]*)")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}")


def redact(text: str) -> str:
    """Whatever the source or a driver says goes through here before it is printed: the FABRIC_ODBC string itself,
    key=value secrets, bearer tokens and JWTs are replaced."""
    if not text:
        return text
    dsn = os.environ.get(ODBC_ENV) or ""
    if len(dsn) >= 8:
        text = text.replace(dsn, "[FABRIC_ODBC]")
    for name in ("FABRIC_TOKEN",):
        v = os.environ.get(name) or ""
        if len(v) >= 8:
            text = text.replace(v, "[redacted]")
    text = _SECRET_PAIRS.sub(lambda m: f"{m.group(1)}=[redacted]", text)
    text = _JWT.sub("[redacted]", text)
    return _BEARER.sub("Bearer [redacted]", text)


# ------------------------------------------------------------------ sources ---------------------------------------------

def _schema_arg(value: str | None) -> str | None:
    if value is None:
        return None
    if not _SCHEMA_NAME.match(value):
        raise CliError(USAGE, "bad_input", f"--schema {value!r} is not a plain schema name",
                       "letters, digits and _ only, starting with a letter or _ (dbo, sap, shop)")
    return value


def _existing(path: str, want_dir: bool) -> Path:
    if "\x00" in path:
        raise CliError(USAGE, "bad_input", "a path may not contain a NUL character")
    p = Path(path).expanduser()
    try:
        p = p.resolve(strict=True)
    except (OSError, RuntimeError):
        raise CliError(SOURCE, "not_found", f"{path} does not exist", "give the path to a local "
                       + ("folder of .csv/.xlsx files" if want_dir else "INFORMATION_SCHEMA.COLUMNS export (.csv)")) from None
    if want_dir and not p.is_dir():
        raise CliError(SOURCE, "not_found", f"{path} is not a folder")
    if not want_dir and not p.is_file():
        raise CliError(SOURCE, "not_found", f"{path} is not a file")
    return p


def _size_guard(files: list[Path], where: str) -> None:
    """Files are read into memory, and an .xlsx is a zip: count what it unpacks to, so a small file that expands to
    gigabytes is refused before it is opened."""
    import zipfile
    size = 0
    for f in files:
        if f.suffix.lower() == ".xlsx":
            try:
                with zipfile.ZipFile(f) as z:
                    size += sum(i.file_size for i in z.infolist())
            except (zipfile.BadZipFile, OSError):
                raise CliError(USAGE, "bad_input", f"{f.name} is not a readable .xlsx workbook") from None
        else:
            size += f.stat().st_size
    if size > MAX_FOLDER_BYTES:
        raise CliError(SOURCE, "too_large", f"the files at {where} hold {size // 2**20} MB unpacked, more than "
                       f"{MAX_FOLDER_BYTES // 2**20} MB", "point at a sample of the rows, or use --odbc-from-env")


def open_source(a):
    """(Source, label for the answer). Reads only; the only network use is the ODBC connection the user configured."""
    from .platforms import local
    schema = _schema_arg(a.schema)
    try:
        if a.sample:
            if a.sample == "shop":
                return local.sample_source()
            from . import sap_demo, sap_demo36
            s, execute = (sap_demo if a.sample == "sap" else sap_demo36).sqlite()
            return local.Source("sample", f"sample {a.sample}: {SAMPLES[a.sample]}", s, execute, "sqlite",
                                ["Synthetic SAP-shaped rows; every value is made up."])
        if a.folder:
            folder = _existing(a.folder, want_dir=True)
            _size_guard([f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in (".csv", ".xlsx")], str(folder))
            return local.folder_source(folder, schema or "data")
        if a.columns:
            path = _existing(a.columns, want_dir=False)
            _size_guard([path], str(path))
            return local.columns_source(path, schema or "dbo")
        if a.odbc_from_env:
            dsn = os.environ.get(ODBC_ENV, "")
            if not dsn.strip():
                raise CliError(SOURCE, "not_configured", f"{ODBC_ENV} is not set",
                               "set it in the environment the way docs/LOCAL.md says (the same string the local MCP server "
                               "uses); it is never accepted as an argument")
            return local.odbc_source(dsn, schema or "dbo")
    except CliError:
        raise
    except RuntimeError as e:                                       # pyodbc missing
        raise CliError(SOURCE, "not_installed", redact(str(e))) from None
    except (FileNotFoundError, PermissionError, IsADirectoryError) as e:
        raise CliError(SOURCE, "not_found", redact(str(e))) from None
    except ValueError as e:
        raise CliError(USAGE, "bad_input", redact(str(e))) from None
    except Exception as e:                                          # a driver's sign-in or network error, redacted
        raise CliError(SOURCE, "connection_failed", redact(f"{type(e).__name__}: {e}"),
                       "check the sign-in behind FABRIC_ODBC (docs/LOCAL.md)") from None
    raise CliError(USAGE, "no_source", "no source given",
                   "add one of --sample sap|sap36|shop, --folder DIR, --columns FILE or --odbc-from-env")


def _source_info(src) -> dict:
    return {"kind": src.kind, "label": redact(src.label), "schema": src.schema.schema, "tables": len(src.schema),
            "has_rows": src.has_data}


def _needs_rows(src, command: str) -> None:
    if not src.has_data:
        raise CliError(NEEDS_ROWS, "needs_rows", f"'{command}' counts rows and {src.label} has none",
                       "use --sample sap, --folder DIR (CSV files with rows) or --odbc-from-env")


def _plan(src, dataverse_metadata: str | None = None):
    from .infer import plan
    if dataverse_metadata:                       # BL42: the keys and lookups a Dataverse $metadata file declares
        from . import dataverse_meta
        if re.match(r"^[a-z][a-z0-9+.-]*://", dataverse_metadata, re.I):
            raise ValueError("--dataverse-metadata takes a local file, never a URL: save the $metadata page first")
        return dataverse_meta.plan(src.schema, dataverse_meta.read(Path(dataverse_metadata)))[0]
    return plan(src.schema)


# ------------------------------------------------------------------ commands --------------------------------------------

def cmd_check(a) -> dict:
    """Introspection, cheap and offline: nothing is opened, no sign-in is attempted, no token is read."""
    from . import analysis_plan
    return {
        "version": __version__,
        "python": sys.version.split()[0],
        "read_only": True,
        "writes_to_fabric": False,
        "network": f"none, except the ODBC connection in {ODBC_ENV} when --odbc-from-env is given",
        "telemetry": False,
        "samples": SAMPLES,
        "sources": {
            "sample": "--sample sap|sap36|shop (offline, in the package)",
            "folder": "--folder DIR: .csv/.xlsx files, one table each, read into memory",
            "columns": "--columns FILE: an INFORMATION_SCHEMA.COLUMNS export; names only, no rows",
            "odbc": f"--odbc-from-env: the connection string in {ODBC_ENV} (never as an argument)",
        },
        "sign_in": {
            f"{ODBC_ENV}_set": bool(os.environ.get(ODBC_ENV, "").strip()),
            "pyodbc_installed": _has_module("pyodbc"),
            "az_on_path": shutil.which("az") is not None,
            "note": "Only reported, never used to fetch a token here. The ODBC driver signs in as the string says.",
        },
        "commands": {name: spec["help"] for name, spec in COMMANDS.items()},
        "demos": {f"demo {k}": v for k, v in DEMOS.items()},
        "analysis_available": hasattr(analysis_plan, "recommend"),
        "exit_codes": {str(k): v for k, v in EXIT_CODES.items()},
        "skill": "krusgraph skill  (prints SKILL.md)",
    }


def _has_module(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


def cmd_relationships(a) -> dict:
    src = a._src
    p = _plan(src)
    a._label = p.label                             # SYSPAGE1: the text for a person names the pack; the JSON keeps "SAP pack"
    return {
        "summary": p.summary().splitlines()[0],
        "keys": [{"table": t, "columns": list(k), "rule": r} for t, (k, r) in p.keys.items()],
        "relationships": [{"source": r.source, "columns": list(r.source_cols), "target": r.target,
                           "target_columns": list(r.target_cols), "rule": r.rule} for r in p.relationships],
        "ambiguous": p.ambiguous,
        "mermaid": p.mermaid() if a.mermaid else None,
        "next": "krusgraph plan with the same source checks these against the rows",
    }


def cmd_plan(a) -> dict:
    from . import evidence
    src = a._src
    _needs_rows(src, "plan")
    p = _plan(src, getattr(a, "dataverse_metadata", None))
    out = evidence.validate(p, src.execute, max(1, min(int(a.max_items), 200)))
    keys_failed = [k for k in out["keys"] if str(k.get("verdict", "")).startswith(("not a key", "not unique"))]
    rels_failed = [r for r in out["relationships"] if r.get("orphans")]
    missed = out.get("not_counted") or []
    counted = any(_counted(out))
    status = ("failed" if keys_failed or rels_failed else "not_checked" if not counted else "partly_checked" if missed else "passed")
    return {
        "summary": out["summary"],
        "passed": status == "passed", "status": status,       # FIX7: true only when something was counted and all of it held
        "keys_failed": len(keys_failed), "relationships_with_orphans": len(rels_failed),
        "not_counted": len(missed),
        "links_in_plan": len(p.relationships) + len(getattr(p, "extended", None) or []),
        "validation": out,
        **({"dataverse": {k: p.dataverse[k] for k in ("files", "keys", "links", "filtered", "not_applied", "unmatched",
                                                       "unmapped_columns")}} if p.dataverse else {}),
        "note": "Counts and verdicts only, never a row value. Read-only.",
    }


def cmd_receipt(a) -> dict:
    """BL1: run the plan's checks as `plan` does, then list every number with the statement that counted it
    (receipt.py, docs/RECEIPTS.md). --human prints the Markdown receipt; this module writes no file, so a person
    redirects it: `krusgraph receipt --sample sap --human > krusgraph-receipt.md`."""
    from . import evidence, receipt
    from .dialects import of as dialect_of
    src = a._src
    _needs_rows(src, "receipt")
    p = _plan(src)
    out = evidence.validate(p, src.execute, max(1, min(int(a.max_items), 200)))
    dialect = "sqlite" if src.dialect == "sqlite" else dialect_of(src.execute)
    rows = receipt.build(p, out, dialect=dialect)
    text = receipt.markdown(rows, redact(src.label))
    result = {"summary": out["summary"], "numbers": sum(1 for r in rows if r["sql"]),
              "not_counted": sum(1 for r in rows if not r["sql"]), "rows": rows, "markdown": text,
              "note": "Counts and names only, never a row value. Each sql re-runs read-only to its counts (docs/RECEIPTS.md)."}
    return result


def cmd_sap(a) -> dict:
    from . import sap_pack
    src = a._src
    p = _plan(src)
    return sap_pack.draft(p, source_name=src.schema.schema, export="none")


def cmd_analysis(a) -> dict:
    from . import analysis_plan
    src = a._src
    _needs_rows(src, "analysis")
    p = _plan(src)
    return analysis_plan.recommend(p, src.execute, None, None, max(1, min(int(a.max_items), 60)), "o2c", True)


def cmd_skill(a) -> dict:
    return {"path": "fabric_backend/skills/SKILL.md", "text": skill_text()}


def cmd_topics(a) -> dict:
    """TOPICS1: the topic drafts and AI instructions for the semantic model drafted from this source (topic_drafts.py),
    counted first when the source has rows. --human prints the review file: `krusgraph topics --sample shop --human > topics.md`."""
    from . import evidence, semantic_model, topic_drafts
    src = a._src
    p = _plan(src)
    counts = evidence.validate(p, src.execute, 60) if src.has_data else None
    info = {"workspace_id": "", "item_id": "", "item_name": "source", "item_kind": "Lakehouse", "schema": src.schema.schema,
            "sql_endpoint": "", "sql_db": "source", "schemas_enabled": True}         # names only: no file of the model is shown
    result = topic_drafts.draft(p, semantic_model.draft(p, info, "semantic_model", validation=counts), counts)
    return {**result, "markdown": topic_drafts.markdown(result)}


# ------------------------------------------------------------------ demo (BL21) ----------------------------------------

DEMOS = {"faults": "the synthetic shop with five planted faults (fabric_backend/shop_faults.py, docs/PLANTED-FAULTS.md)",
         "change": "change by chat: scenario A on shop_lfd, or B on sap_lfd with --sap, through propose_change and "
                   "apply_change against an in-memory Fabric (fabric_backend/change_demo.py, docs/demo/CHANGE-BY-CHAT.md)"}


def _receipt_item(item: str) -> str:
    """shop_faults.flagged's item name -> receipt.build's item name for the same number."""
    kind, _, rest = item.partition(":")
    if kind == "key":
        return item
    if kind == "link":
        src, _, target = rest.partition(" -> ")
        return f"rel:{src}>{target}"
    if kind == "amount":
        header_col, _, line = rest.partition(" over ")
        return f"amount:{header_col.split('.')[0]}<{line}"
    if kind == "flat":
        col, _, header = rest.partition(" per ")
        return f"flat:{col}/{header}"
    return item


def cmd_demo(a) -> dict:
    """BL21 (backlog C-37, C-38): build shop_faults locally in SQLite, run the plan and validate_plan's counting checks,
    and per planted fault print what was planted, what Krusgraph said and the receipt SQL that counted it. What
    Krusgraph "found" is the tool's own answer (shop_faults.check's flagged items, receipt.build's rows), never an
    expected text: a fault the checks do not find is printed as "not found yet". Read-only, offline.
    LFD9: `demo change` runs the change-by-chat scenario instead (cmd_demo_change)."""
    if a.demo == "change":
        return cmd_demo_change(a)
    from . import receipt, shop_faults
    from .infer import plan as make_plan
    r = shop_faults.check()
    p = make_plan(shop_faults.schema())
    rows = receipt.build(p, r["validate"], dialect="sqlite")
    by_item: dict[str, list[dict]] = {}
    for row in rows:
        by_item.setdefault(row["item"], []).append(row)

    def proof(item: str) -> list[dict]:
        return [{"sentence": x["sentence"], "sql": x["sql"], "counts": x["counts"]}
                for x in by_item.get(_receipt_item(item), []) if x["sql"]]

    said = r["flagged"]
    faults = []
    for f in shop_faults.FAULTS:
        got = said.get(f["item"])
        faults.append({"id": f["id"], "table": f["table"], "item": f["item"], "planted": f["planted"],
                       "found": got is not None, "status": "found" if got is not None else "not found yet",
                       "krusgraph_said": got, "receipt": proof(f["item"]) if got is not None else []})
    planted = {f["item"] for f in shop_faults.FAULTS}
    also = [{"item": i, "krusgraph_said": said[i], "why": "the clean shop shows it too: not a planted fault "
             "(shop_faults.CLEAN_FINDINGS)", "receipt": proof(i)} for i in sorted(said) if i in shop_faults.CLEAN_FINDINGS]
    unexpected = [{"item": i, "krusgraph_said": said[i], "receipt": proof(i)} for i in sorted(said)
                  if i not in planted and i not in shop_faults.CLEAN_FINDINGS]
    found = sum(f["found"] for f in faults)
    return {
        "demo": a.demo, "sample": shop_faults.SCHEMA, "about": DEMOS[a.demo],
        "summary": r["summary"],
        "found": found, "not_found_yet": len(faults) - found, "planted": len(faults),
        "faults": faults, "also_flagged": also, "unexpected": unexpected,
        "receipt_dialect": "sqlite",
        "note": "Synthetic rows, built in memory. What Krusgraph found is the checks' own answer; each receipt sql "
                "re-runs read-only to its counts (docs/RECEIPTS.md). Nothing is written anywhere.",
    }


def cmd_demo_change(a) -> dict:
    """LFD9: scenario A on shop_lfd (B on sap_lfd with --sap) through the functions behind propose_change and
    apply_change, against change_demo's in-memory Fabric: no network, no tenant, nothing written outside this process.
    The answers are the tools' own; the text is what the chat shows of them."""
    from . import change_demo
    result = change_demo.run("sap_lfd" if getattr(a, "sap", False) else "shop_lfd")
    return {"demo": "change", "about": DEMOS["change"], **change_demo.summary(result), "chat": change_demo.lines(result)}


def _human_demo(r: dict) -> list[str]:
    if r.get("demo") == "change":
        return list(r["chat"])
    lines = [f"krusgraph demo {r['demo']}: {r['about']}", f"validate_plan: {r['summary']}",
             f"{r['found']} of {r['planted']} planted faults found, {r['not_found_yet']} not found yet", ""]
    for f in r["faults"]:
        lines.append(f"{f['id']}  {f['table']}: {f['status'].upper()}")
        lines.append(f"  planted:   {f['planted']}")
        lines.append(f"  Krusgraph: {f['krusgraph_said'] if f['found'] else 'not found yet: no check flags it today'}")
        for x in f["receipt"]:
            lines.append(f"  receipt:   {x['sentence']}")
            lines += ["    " + ln for ln in x["sql"].splitlines()]
        lines.append("")
    for x in r["also_flagged"]:
        lines.append(f"also flagged, not planted: {x['item']} ({x['why']})")
    if r["unexpected"]:
        lines += [f"UNEXPECTED: {x['item']}: {x['krusgraph_said']}" for x in r["unexpected"]]
    else:
        lines.append("nothing else flagged: every other key is unique and every other link holds")
    lines.append(r["note"])
    return lines


def skill_text() -> str:
    return (Path(__file__).parent / "skills" / "SKILL.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ human text ------------------------------------------

# FIX7: what `plan` says of the whole. A key or link whose query failed or timed out was not counted. These are no gap: an
# empty table and a link without a value (the query ran, and there was nothing to find), a table without a key and a
# proposed link (not in the plan), and what --max-items leaves out (the caller's own limit; the text names it).
STRICT_EXIT = {"passed": OK, "failed": CHECKS_FAILED, "not_checked": NOTHING_CHECKED, "partly_checked": PARTLY_CHECKED}


def _counted(v: dict) -> tuple[bool, bool]:
    """Whether any key, and any link, of validate's answer was counted in rows."""
    from .evidence import _key_status, _rel_status
    return any(_key_status(k) != "not_counted" for k in v["keys"]), any(_rel_status(x) != "not_counted" for x in v["relationships"])


def _plan_head(r: dict) -> str:
    """LEFT1: the verdict line of `plan` for a person. Nothing counted is not a pass: no key or link in the plan, only
    empty tables, or queries that failed. FIX6: nor do unique keys alone say that the links passed."""
    v = r["validation"]
    keys, links = _counted(v)
    if r["status"] != "not_checked":
        head, said = {"passed": "PASSED: ", "failed": "NEEDS A LOOK: ", "partly_checked": "ONLY PARTLY CHECKED: "}[r["status"]], r["summary"]
        if not links and r["passed"]:
            head = "ONLY THE KEYS PASSED: "
        if not r["links_in_plan"]:
            return head + said.replace(", 0 of 0 relationships hold without orphans", "") + ". No link was found between these tables, so no link was counted."
        return head + said + ("" if links else ". No link could be counted.")
    if v["keys"] or v["relationships"] or v.get("not_counted"):
        return "NOTHING WAS CHECKED: no key or link could be counted. " + r["summary"]
    return "NOTHING WAS CHECKED: no key and no link was found in these tables, so there was nothing to count."


def _not_counted_lines(v: dict) -> list[str]:
    """FIX7: each key and link that could not be counted, by name. The driver's own words can hold a value from a row, so the
    text gives the kind of error only."""
    out = []
    for x in v.get("not_counted") or []:
        kind, _, rest = x["id"].partition(":")
        source, _, target = rest.partition(">")
        name = f"key {rest}" if kind == "key" else f"{source} -> {target}"
        why = str(x["evidence"]).removeprefix("not counted: ")
        why = why.split(": ", 1)[0].rstrip(")") + ")" if "query failed (" in why else why
        out.append(f"  {name}: NOT COUNTED, {why}")
    return out


def _human(command: str, src_info: dict | None, r: dict, label=None) -> str:
    label = label or (lambda rule, table=None: rule)
    lines = []
    if src_info:
        lines.append(f"source: {src_info['label']} (schema {src_info['schema']}, {src_info['tables']} tables)")
    if command == "check":
        lines += [f"krusgraph {r['version']} (Python {r['python']}): read-only, no telemetry",
                  f"network: {r['network']}",
                  f"{ODBC_ENV} set: {'yes' if r['sign_in'][f'{ODBC_ENV}_set'] else 'no'}; pyodbc: "
                  f"{'yes' if r['sign_in']['pyodbc_installed'] else 'no'}; az on PATH: {'yes' if r['sign_in']['az_on_path'] else 'no'}",
                  "samples: " + ", ".join(r["samples"]), "commands:"]
        lines += [f"  {n:<14} {h}" for n, h in r["commands"].items()]
        lines.append("try: krusgraph plan --sample sap")
    elif command == "relationships":
        lines.append(r["summary"])
        lines += [f"  key {k['table']}({', '.join(k['columns'])})  [{label(k['rule'], k['table'])}]" for k in r["keys"]]
        lines += [f"  {x['source']}.{'+'.join(x['columns'])} -> {x['target']}.{'+'.join(x['target_columns'])}  [{label(x['rule'], x['source'])}]"
                  for x in r["relationships"]]
        lines += [f"  ? {x['table']}.{x['column']} could point at {x['candidates']}" for x in r["ambiguous"]]
        if r.get("mermaid"):
            lines.append(r["mermaid"])
        lines.append("next: " + r["next"])
    elif command == "plan":
        v = r["validation"]
        lines.append(_plan_head(r))
        lines += [f"  key {k['table']}({', '.join(k['columns'])}): {k.get('verdict', '')}" for k in v["keys"]]
        lines += [f"  {x.get('source')}.{'+'.join(x.get('columns', []))} -> {x.get('target')}: {x.get('verdict', '')}"
                  for x in v["relationships"]]
        lines += _not_counted_lines(v)
        lines.append(r["note"])
    elif command in ("receipt", "topics"):
        return r["markdown"]
    elif command == "sap":
        lines.append(r.get("summary", ""))
        lines.append("status: " + str(r.get("status", "")))
        for t in r.get("missing_tables", [])[:10]:
            lines.append(f"  missing: {t if isinstance(t, str) else t.get('table', t)}")
        for t in r.get("traps", [])[:10]:
            lines.append(f"  trap: {t if isinstance(t, str) else t.get('title', t)}")
    elif command == "analysis":
        lines.append(r.get("summary", ""))
        for e in r.get("recommendations", []):
            lines.append(f"  {e['analysis']} {e['name']}: {e['readiness']} (score {e['score']})")
    elif command == "skill":
        return r["text"]
    elif command == "demo":
        return "\n".join(_human_demo(r))
    return "\n".join(str(x) for x in lines)


# ------------------------------------------------------------------ the parser ------------------------------------------

COMMANDS = {
    "check": {"fn": cmd_check, "source": False, "help": "what this install can do: version, sources, sign-in state (offline)",
              "examples": ["krusgraph check", "krusgraph check --json"]},
    "relationships": {"fn": cmd_relationships, "source": True,
                      "help": "keys and relationships with the rule behind each, from names and types (plan_backend)",
                      "examples": ["krusgraph relationships --sample sap", "krusgraph relationships --columns columns.csv --human",
                                   "krusgraph relationships --sample shop --mermaid"]},
    "plan": {"fn": cmd_plan, "source": True,
             "help": "the keys and links checked against the rows: uniqueness, nulls, orphans; counts only (validate_plan)",
             "examples": ["krusgraph plan --sample sap", "krusgraph plan --folder ./csv_export --schema data",
                          "FABRIC_ODBC=... krusgraph plan --odbc-from-env --schema dbo"]},
    "receipt": {"fn": cmd_receipt, "source": True,
                "help": "every number plan states, with the exact SQL that counted it, to re-run without us (receipt.py)",
                "examples": ["krusgraph receipt --sample sap --human", "krusgraph receipt --sample shop --human > krusgraph-receipt.md",
                             "FABRIC_ODBC=... krusgraph receipt --odbc-from-env --schema dbo --human > krusgraph-receipt.md"]},
    "sap": {"fn": cmd_sap, "source": True,
            "help": "the SAP tables and links the SAP pack recognises, what is missing, the traps (sap_pack_draft)",
            "examples": ["krusgraph sap --sample sap", "krusgraph sap --columns sap_columns.csv"]},
    "analysis": {"fn": cmd_analysis, "source": True,
                 "help": "which SAP order-to-cash analyses the data supports, ranked by rules (analysis_plan)",
                 "examples": ["krusgraph analysis --sample sap36", "krusgraph analysis --sample sap --human"]},
    "skill": {"fn": cmd_skill, "source": False, "help": "print the agent instructions (SKILL.md)",
              "examples": ["krusgraph skill --human"]},
}

# Listed apart from COMMANDS so SKILL.md's command list (tests/test_cl1_cli.py pins it to COMMANDS) is unchanged.
EXTRA_COMMANDS = {
    "demo": {"fn": cmd_demo, "source": False,
             "help": "a demo on synthetic data: 'faults' finds the five planted faults with their receipt SQL (BL21); "
                     "'change' runs the change-by-chat scenario against an in-memory Fabric (LFD9)",
             "examples": ["krusgraph demo faults --human", "krusgraph demo faults --json > faults.json",
                          "krusgraph demo change --human", "krusgraph demo change --sap --human"]},
}


# TOPICS1: a command only with KRUSGRAPH_TOPICS on; off, the parser and the help are as before.
TOPIC_COMMANDS = {
    "topics": {"fn": cmd_topics, "source": True,
               "help": "topic drafts and AI instructions for Copilot on the drafted semantic model, for a person to review (preview)",
               "examples": ["krusgraph topics --sample shop --human > topics.md", "krusgraph topics --columns columns.csv --human"]},
}


def _extra() -> dict:
    from .topic_drafts import on
    return {**EXTRA_COMMANDS, **(TOPIC_COMMANDS if on() else {})}


def _spec(name: str) -> dict:
    return COMMANDS.get(name) or _extra()[name]


def _epilog(name: str) -> str:
    ex = "\n".join(f"  {e}" for e in _spec(name)["examples"])
    codes = "\n".join(f"  {k}  {v}" for k, v in EXIT_CODES.items())
    return f"examples:\n{ex}\n\nexit codes:\n{codes}\n\nRead-only: nothing is written to Fabric. docs/CLI.md"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=PROG, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Krusgraph's engine from a terminal, for agents and people. Read-only; JSON when piped.",
        epilog="examples:\n  krusgraph check\n  krusgraph plan --sample sap\n  krusgraph relationships --sample sap --human\n\n"
               "exit codes:\n" + "\n".join(f"  {k}  {v}" for k, v in EXIT_CODES.items()) + "\n\ndocs/CLI.md; agents: krusgraph skill")
    ap.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, spec in {**COMMANDS, **_extra()}.items():
        s = sub.add_parser(name, help=spec["help"], description=spec["help"], epilog=_epilog(name),
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        out = s.add_mutually_exclusive_group()
        out.add_argument("--json", dest="output", action="store_const", const="json",
                         help="JSON on stdout (the default when stdout is not a terminal)")
        out.add_argument("--human", dest="output", action="store_const", const="human", help="text for a person")
        s.add_argument("--apply", action="store_true",
                       help="refused: krusgraph does not write to Fabric (exit 5); writes go through the MCP create_* tools")
        if spec["source"]:
            g = s.add_mutually_exclusive_group()
            g.add_argument("--sample", choices=sorted(SAMPLES), help="a synthetic sample in the package (offline)")
            g.add_argument("--folder", help="a local folder of .csv/.xlsx files, one table each")
            g.add_argument("--columns", help="a local INFORMATION_SCHEMA.COLUMNS export (names only, no rows)")
            g.add_argument("--odbc-from-env", action="store_true",
                           help=f"read the source over the ODBC connection string in {ODBC_ENV} (never given as an argument)")
            s.add_argument("--schema", help="the schema to read (default: the sample's, data for --folder, dbo otherwise)")
        if name in ("plan", "analysis", "receipt"):
            s.add_argument("--max-items", type=int, default=60, help="the most checks or analyses listed (default 60)")
        if name == "plan":
            s.add_argument("--strict", action="store_true",
                           help="for CI jobs: exit 6 when a key is not unique or a link has orphans, 7 when nothing could be "
                                "counted, 8 when only part could (a query failed or timed out); the JSON is the same")
            s.add_argument("--dataverse-metadata", metavar="FILE",
                           help="a Dataverse $metadata file saved locally: its keys and lookups go into the plan as declared, "
                                "and are counted like any other (never a URL)")
        if name == "demo":
            s.add_argument("demo", choices=sorted(DEMOS), help="which demo: " + "; ".join(f"{k}: {v}" for k, v in DEMOS.items()))
            s.add_argument("--sap", action="store_true", help="demo change only: scenario B on sap_lfd instead of A on shop_lfd")
        if name == "relationships":
            s.add_argument("--mermaid", action="store_true", help="add the diagram in Mermaid")
        s.set_defaults(command=name)
    return ap


def _emit(payload: dict, mode: str, human: str | None = None, stream=None) -> None:
    stream = stream or sys.stdout
    if mode == "json":
        stream.write(redact(json.dumps(payload, indent=2, ensure_ascii=False, default=str)) + "\n")
    else:                                          # no terminal control characters from a file name or a value
        text = redact(human if human is not None else json.dumps(payload, indent=2, default=str))
        stream.write(_CONTROL.sub("?", text) + "\n")


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)            # argparse exits 2 on a usage error, with the usage on stderr
    mode = a.output or ("human" if sys.stdout.isatty() else "json")
    base = {"schema_version": SCHEMA_VERSION, "command": a.command, "read_only": True}
    src = None
    try:
        if a.apply:
            raise CliError(REFUSED, "refused_write", WRITE_REFUSAL,
                           "run the same command without --apply; to create something in Fabric use the MCP server's "
                           "create_* tools with dry_run=true first")
        spec = _spec(a.command)
        if spec["source"]:
            src = open_source(a)
            a._src = src
        try:
            result = spec["fn"](a)
        finally:
            if src is not None and callable(getattr(src, "close", None)):
                src.close()
        info = _source_info(src) if src is not None else None
        payload = {**base, "ok": True, **({"source": info} if info else {}), "result": result}
        _emit(payload, mode, _human(a.command, info, result, getattr(a, "_label", None)) if mode == "human" else None)
        return STRICT_EXIT[result["status"]] if getattr(a, "strict", False) else OK
    except CliError as e:
        err = {"kind": e.kind, "message": redact(e.message), "hint": redact(e.hint)}
        code = e.code
    except Exception as e:                         # the engine's own input errors are the user's to fix; the rest is ours
        from .infer import PlanInputError
        if isinstance(e, (PlanInputError, ValueError, KeyError)):
            err, code = {"kind": "bad_input", "message": redact(str(e)), "hint": "check the source's tables and the arguments"}, USAGE
        else:
            err, code = {"kind": "internal", "message": redact(f"{type(e).__name__}: {e}"),
                         "hint": "a bug in Krusgraph; report it without customer data"}, FAILED
    payload = {**base, "ok": False, "exit_code": code, "error": err}
    if mode == "json":
        _emit(payload, "json")
    else:
        _emit(payload, "human", f"{PROG} {a.command}: {err['message']}" + (f"\n  hint: {err['hint']}" if err["hint"] else ""),
              stream=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
