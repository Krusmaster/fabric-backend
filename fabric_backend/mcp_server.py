"""MCP server: let an app-building agent provision its own Fabric backend.

Microsoft's own GraphQL MCP server queries an API that already exists. This one makes the API.
Same functions as the library, over the one SQL connection in FABRIC_ODBC:

  list_tables(schema)                       what is in the lakehouse / warehouse
  plan_backend(schema, ...)                 inferred keys + relationships, Mermaid, nothing deployed
  validate_plan / sample_rows               the plan checked against the rows; a few rows of one table
  create_backend(..., dry_run=True)         create/update the GraphQLApi item, return endpoint + checklist
  rayfin_connector(connector, ...)          Rayfin (Fabric Apps) connector entity files from the same plan
  ontology_draft, semantic_model_draft      Fabric IQ ontology draft; Power BI model in TMDL (Direct Lake)
  join_path, data_dictionary, dbt_schema    how two tables connect (with T-SQL); hand-over Markdown; dbt sources
  analyze_schema, suggest_relationships     the plan as a graph; missing links checked against the data
  create_views(dry_run=True)                CREATE OR ALTER VIEW in a schema of its own (SQL, no Fabric REST)
  answer_query_draft                        a question (Swedish or English) as T-SQL over the safest join path
  silver_notebook_draft                     a PySpark notebook that builds silver tables (lakehouse; nothing created)
  analysis_plan, analysis_notebook_draft    which SAP order-to-cash analyses the data supports, by rules (AP2);
                                            a Fabric Data Science notebook for A7, A8 or A3 (nothing created or run)

The tools that need Fabric item ids (describe_backend, plan_drift, app_starter, create_semantic_model,
create_data_agent, the drift monitor, the creating notebook tools, GraphQL answers) live in the remote server only. Set FABRIC_SOURCE_KIND (Lakehouse, Warehouse, SQLDatabase, or
SQLServer for an on-prem or Azure SQL Server reached with Windows or SQL sign-in) and FABRIC_SCHEMAS_ENABLED=1 for a
lakehouse created with schemas when semantic_model_draft should write schemaName. With SQLServer the Fabric-only drafts
(semantic model in Direct Lake, Fabric IQ ontology) answer with an explanation; everything else works. docs/LOCAL.md.

CSN (round CDS2): KRUSGRAPH_CSN=<a CSN file or folder on this machine> (optionally KRUSGRAPH_CSN_PREFIX=dsp_) makes
every tool plan with the keys and associations the file declares, rule "CSN metadata"; validate_plan counts them.
docs/SAP-CSN.md.

Decisions (round L1): record_decision keeps a team's accept or reject of a proposed key or link in a local SQLite
file (KRUSGRAPH_DECISIONS, default ~/.krusgraph/decisions.sqlite; "off" turns it off; KRUSGRAPH_TENANT names the
tenant, default "local"), and every tool then plans with them as rules: accepted ones proposed directly with the rule
"decided", rejected ones not proposed, each with the decision it rests on (plan.decisions). docs/DECISION-RULES.md.

Databricks (round n13, Draft only): KRUSGRAPH_PLATFORM=databricks with DATABRICKS_HOST (or a profile),
DATABRICKS_WAREHOUSE_ID and DATABRICKS_CATALOG reads a Unity Catalog schema through platforms/databricks.py; the
databricks_* tools draft constraints, a Lakeflow pipeline, metric views and a bundle. docs/DATABRICKS.md.

Run:  fabric-backend-mcp            (stdio; `pip install "fabric-backend[mcp] @ git+https://github.com/Krusmaster/fabric-backend"`)
Auth: a Fabric token via `az login` (FABRIC_TOKEN env var overrides). The SQL side needs an ODBC
connection string in FABRIC_ODBC, e.g.
  Driver={ODBC Driver 18 for SQL Server};Server=<sql endpoint>.datawarehouse.fabric.microsoft.com;
  Database=<lakehouse>;Authentication=ActiveDirectoryInteractive   (or ...ServicePrincipal)
Add it to Lovable as a custom MCP connector, or to Claude Code / Cursor as an MCP server.
"""
from __future__ import annotations

import json
import os
import re
from contextlib import contextmanager

from . import create, plan_from
from . import errors as _errors
from .errors import safe
from .infer import check_tables
from .rayfin import rayfin_files
from .ontology import bindings as ontology_bindings, ontology_ttl, summary as ontology_summary
from .deploy import token_from_az
from .platforms import local as _local, databricks as _databricks, snowflake as _snowflake
from .dialects import TSQL as _TSQL, of as _dialect_of
from . import evidence as _evidence, semantic_model as _semantic_model, paths as _paths, dictionary as _dictionary
from . import dbt as _dbt, graphs as _graphs, views as _views, compact as _compact
from . import rule_ids as _rule_ids                     # RULES2: rule ranges read from infer.RULES
from . import switches as _switches                     # n123: both off unless the operator sets them
from . import tool_result as _tool_result               # MCPERR1: KRUSGRAPH_TOOL_IS_ERROR, KRUSGRAPH_PROGRESS

try:
    from mcp.server.mcpserver import MCPServer as _Server          # mcp >= 2
except ImportError:  # pragma: no cover
    try:
        from mcp.server.fastmcp import FastMCP as _Server          # mcp 1.x
    except ImportError as e:
        raise SystemExit("pip install 'fabric-backend[mcp] @ git+https://github.com/Krusmaster/fabric-backend'") from e

INSTRUCTIONS = (
    "Tables in one source behind this local server: a Fabric SQL analytics endpoint, warehouse or SQL database, or a SQL "
    "Server (FABRIC_ODBC), or Databricks Unity Catalog (KRUSGRAPH_PLATFORM=databricks, Draft only), or a Snowflake "
    "database (KRUSGRAPH_PLATFORM=snowflake, Draft only). plan_backend gives the "
    "keys and relationships with the rule behind each (" + _rule_ids.every("-") + "); validate_plan checks them against the rows; "
    "review_plan keeps the plan, the decisions and the checks as a file to read back later. The "
    "databricks_* tools draft informational constraints, a Lakeflow pipeline, metric views and a bundle from the same "
    "plan; create_databricks_constraints and create_databricks_pipeline are dry runs by default. A tool that does not "
    "apply to the source answers kind unsupported with the tool that does. Failures answer error, kind and hint. "
    "An answer holds no reason, source or name beyond what it states (for example where a key comes from). "
    + _switches.SENTENCE)
try:
    mcp = _Server("fabric-backend", instructions=INSTRUCTIONS)
except TypeError:  # pragma: no cover — an SDK without instructions
    mcp = _Server("fabric-backend")
MAX_RESULT_CHARS = 60000                                  # the same bound as the remote server

import contextvars as _contextvars  # noqa: E402
from . import repo_hints as _repo_hints  # noqa: E402  (SCAN2)

# SCAN2: the checked repo_hints of a plan_backend or validate_plan call, only while it runs and only with
# KRUSGRAPH_REPO_HINTS on; None otherwise, and every plan is made as before.
_REPO = _contextvars.ContextVar("krusgraph_local_repo_hints", default=None)
_list_every_tool = mcp.list_tools


async def _list_tools_scan2():
    from . import topic_drafts                               # TOPICS1: off, topics is not listed
    return topic_drafts.listing(_repo_hints.listing(await _list_every_tool()))     # SCAN2: off, repo_hints is not listed


mcp.list_tools = _list_tools_scan2
_tool_result.serve(mcp)                                # MCPERR1: isError on a failure, KRUSGRAPH_TOOL_IS_ERROR=1 only


@contextmanager
def _repo_scope(given):
    """SCAN2: the plans of this call with the repo's declarations (repo_hints.plan_with); off or not given, nothing."""
    if not _repo_hints.on() or not given:
        yield
        return
    mark = _REPO.set(_repo_hints.parse_hints(given))
    try:
        yield
    finally:
        _REPO.reset(mark)

try:
    from mcp.types import ToolAnnotations
    RO = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)
    WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=True)
    # L1: writes one row to the local decision file, nothing in the source or in Fabric
    LOCAL = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
except ImportError:  # pragma: no cover — an SDK without annotations: tools register without them
    RO = WRITE = LOCAL = None


def _tool(title: str, annotations):
    """Register with a title and hints when the SDK takes them (clients show read-only tools without a confirmation).
    n123: a tool the server-wide switches remove (switches.py) is not registered; with both off nothing changes.
    MCPERR1: the registered form goes through tool_result.registered (progress); the module's function stays the
    tool's own. isError is set on the finished result (tool_result.serve)."""
    def wrap(fn):
        fn = _switches.guard(fn, fn.__name__, annotations)
        if not _switches.register(fn.__name__, annotations):
            return fn
        shown = _tool_result.registered(fn)                # MCPERR1: progress, off by default
        try:
            (mcp.tool(title=title, annotations=annotations)(shown) if annotations is not None else mcp.tool(title=title)(shown))
        except TypeError:
            mcp.tool()(shown)
        return fn
    return wrap


LOCAL_SETUP_HINT = ("Add FABRIC_ODBC under \"env\" for this server in your MCP client's configuration and restart the client "
                    "(docs/LOCAL.md, section 3, has the full example), for instance Driver={ODBC Driver 18 for SQL Server};"
                    "Server=<server>;Database=<database>;Trusted_Connection=yes.")
LOCAL_DRIVER_HINT = ("Install Microsoft ODBC Driver 18 for SQL Server and the Python package pyodbc "
                     "(pip install \"fabric-backend[mcp] @ git+https://github.com/Krusmaster/fabric-backend\"), "
                     "then restart your MCP client (docs/LOCAL.md, section 1).")
USAGE = """fabric-backend-mcp: the local Krusgraph MCP server (stdio).

An MCP client (Claude Desktop, Claude Code, ...) starts this command and talks to it over stdin and stdout; run by
hand it waits silently for a client. It takes no arguments apart from --help and --version. Settings, as environment
variables in the client's configuration (docs/LOCAL.md):

  FABRIC_ODBC             the ODBC connection string of the database to read (required)
  FABRIC_SOURCE_KIND      SQLServer, Lakehouse (default), Warehouse or SQLDatabase
  FABRIC_SCHEMAS_ENABLED  1 for a lakehouse created with schemas
  FABRIC_TOKEN            a Fabric access token for create_backend; without it the Azure CLI (az login) is asked
  KRUSGRAPH_PLATFORM      databricks for the Databricks adapter (Draft only; docs/DATABRICKS.md), snowflake for the
                          Snowflake adapter (Draft only; docs/SNOWFLAKE.md)

Every tool reads; create_views and create_backend are dry runs until dry_run=false.
"""


def _token() -> str:
    return os.environ.get("FABRIC_TOKEN") or token_from_az()


def _execute_factory(schema: str):
    if _is_databricks() or _is_snowflake():
        return _platform().connect()
    dsn = os.environ.get("FABRIC_ODBC")
    if not dsn:
        # F1: locally the reader is the operator, so the hint says where the setting goes (it was "Contact the operator")
        raise _errors.PlatformError("server_config", "FABRIC_ODBC is not set: this local server needs an ODBC connection string "
                                    "for the database it reads.", LOCAL_SETUP_HINT)
    try:
        return _local.odbc_connection(dsn)
    except ImportError as e:
        raise _errors.PlatformError("server_config", "The ODBC driver could not be loaded on this machine: "
                                    + " ".join(str(e).split())[:200], LOCAL_DRIVER_HINT) from None


@contextmanager
def _connection(schema: str):
    """One connection per tool call, closed when the call ends (also on failure)."""
    execute = _execute_factory(schema)
    try:
        yield execute
    finally:
        getattr(execute, "close", lambda: None)()


def _decision_scope(schema: str) -> str:
    """Where a decision applies: the platform, the database (or catalog) and the schema."""
    from . import decisions as _decisions
    if _is_snowflake():                                       # PLAT1
        return _decisions.scope_of("snowflake", _platform().catalog or "", schema)
    db = (_platform().catalog or "") if _is_databricks() else _odbc_part("Database")
    return _decisions.scope_of("databricks" if _is_databricks() else "fabric-odbc", db, schema)


def _plan_on(execute, schema: str, keys=None, confirmed=None, decisions: bool = True):
    """The plan of one schema over an open connection, with the tenant's decision rules (L1) when the local decision
    file has any for this scope; decisions=False plans without them (record_decision looks items up in both)."""
    from . import decisions as _decisions
    store = _decisions.store_from_env() if decisions else None
    rules = store.active(_decisions.tenant_from_env(), _decision_scope(schema)) if store else []
    if store:
        store.close()
    if not rules:
        return _plan_raw(execute, schema, keys, confirmed)
    from .schema import Schema
    from .infer import plan as _make_plan
    if _is_databricks() or _is_snowflake():
        s = _platform().read_schema(execute, schema)
        planner = _make_plan
    elif os.environ.get("KRUSGRAPH_CSN"):
        from . import csn
        s, model = Schema.from_sql(execute, schema), csn.read(os.environ["KRUSGRAPH_CSN"])
        planner = lambda sch, k, c: csn.plan(sch, model, prefix=os.environ.get("KRUSGRAPH_CSN_PREFIX") or None,  # noqa: E731
                                             keys=k, confirmed=c)[0]
    else:
        s, planner = Schema.from_sql(execute, schema), _make_plan
    if _REPO.get():                                                # SCAN2: the decisions rank above the repo's declarations
        inner = planner
        planner = lambda sch, k, c: _repo_hints.plan_with(sch, _REPO.get(), lambda a, b, d, **kw: inner(a, b, d), k, c)  # noqa: E731
    return _decisions.plan(s, rules, planner, keys, confirmed)


def _plan_raw(execute, schema: str, keys=None, confirmed=None):
    """The plan of one schema over an open connection: INFORMATION_SCHEMA through plan_from, or the Databricks adapter's
    reader (Unity Catalog: declared constraints, column tags) when KRUSGRAPH_PLATFORM=databricks."""
    if _REPO.get():                             # SCAN2: the repo's declarations, below the CSN and above the pack
        return _plan_raw_repo(execute, schema, keys, confirmed)
    if _is_databricks() or _is_snowflake():
        from .infer import plan as _make_plan
        return _make_plan(_platform().read_schema(execute, schema), keys, confirmed)
    if os.environ.get("KRUSGRAPH_CSN"):         # CDS2: a CSN file or folder on this machine; its keys and links come first
        from . import csn
        from .schema import Schema
        p, _ = csn.plan(Schema.from_sql(execute, schema), csn.read(os.environ["KRUSGRAPH_CSN"]),
                        prefix=os.environ.get("KRUSGRAPH_CSN_PREFIX") or None, keys=keys, confirmed=confirmed)
        return p
    return plan_from(execute=execute, schema=schema, keys=keys, confirmed=confirmed)


def _plan_raw_repo(execute, schema: str, keys=None, confirmed=None):
    """_plan_raw with the call's repo hints: the same reader and planner, around repo_hints.plan_with."""
    from .infer import plan as _make_plan
    from .schema import Schema
    if _is_databricks() or _is_snowflake():
        s = _platform().read_schema(execute, schema)
        make = lambda sch, k, c, **kw: _make_plan(sch, k, c, **kw)  # noqa: E731
    elif os.environ.get("KRUSGRAPH_CSN"):
        from . import csn
        s, model = Schema.from_sql(execute, schema), csn.read(os.environ["KRUSGRAPH_CSN"])
        make = lambda sch, k, c, **kw: csn.plan(sch, model, prefix=os.environ.get("KRUSGRAPH_CSN_PREFIX") or None,  # noqa: E731
                                                keys=k, confirmed=c, **kw)[0]
    else:
        s = Schema.from_sql(execute, schema)
        make = lambda sch, k, c, **kw: _make_plan(sch, k, c, **{"declared": execute, **kw})  # noqa: E731
    return _repo_hints.plan_with(s, _REPO.get(), make, keys, confirmed)


def _plan(schema: str, keys=None, confirmed=None):
    with _connection(schema) as execute:
        return _plan_on(execute, schema, keys, confirmed)


def _odbc_parts(dsn: str) -> dict[str, str]:
    """key -> value of an ODBC connection string (platforms/local.py)."""
    return _local.odbc_parts(dsn)


def _odbc_part(key: str) -> str:
    return _local.odbc_part(os.environ.get("FABRIC_ODBC", ""), key)


_KINDS = _local.KINDS
FABRIC_ONLY = _local.FABRIC_ONLY


def _is_databricks() -> bool:
    return os.environ.get("KRUSGRAPH_PLATFORM", "").strip().lower() == "databricks"


def _is_snowflake() -> bool:
    """PLAT1: KRUSGRAPH_PLATFORM=snowflake reads a Snowflake database through platforms/snowflake.py (Draft only)."""
    return os.environ.get("KRUSGRAPH_PLATFORM", "").strip().lower() == "snowflake"


def _platform():
    """The local adapter: Databricks when KRUSGRAPH_PLATFORM=databricks (platforms/databricks.py), else the source behind
    FABRIC_ODBC with the kind FABRIC_SOURCE_KIND names (platforms/local.py)."""
    if _is_databricks():
        return _databricks.DatabricksPlatform.from_env()
    if _is_snowflake():
        return _snowflake.SnowflakePlatform.from_env()
    return _local.OdbcPlatform(_local.source_kind(os.environ.get("FABRIC_SOURCE_KIND", "Lakehouse")))


def _dialect():
    """The SQL the drafts are written in: Databricks SQL with the catalog bound, else T-SQL."""
    return _platform().dialect.with_catalog(_platform().catalog) if (_is_databricks() or _is_snowflake()) else _TSQL


def _databricks_only(tool: str) -> str | None:
    if _is_databricks():
        return None
    if _is_snowflake():
        return json.dumps({"error": f"{tool} is a Databricks tool, and this server reads Snowflake.", "kind": "unsupported",
                           "hint": "On Snowflake, create_views, dbt_schema and snowflake_semantic_view_draft draft from the same plan "
                                   "(docs/SNOWFLAKE.md)."}, indent=2)
    return json.dumps({"error": f"{tool} is a Databricks tool, and this server reads the source behind FABRIC_ODBC.", "kind": "unsupported",
                       "hint": "Set KRUSGRAPH_PLATFORM=databricks with DATABRICKS_HOST, DATABRICKS_WAREHOUSE_ID and DATABRICKS_CATALOG "
                               "(docs/DATABRICKS.md); the Fabric drafts (semantic_model_draft, silver_notebook_draft, create_views) "
                               "serve the same purpose on Fabric."}, indent=2)


def _snowflake_only(tool: str) -> str | None:
    if _is_snowflake():
        return None
    return json.dumps({"error": f"{tool} is a Snowflake tool, and this server does not read Snowflake.", "kind": "unsupported",
                       "hint": "Set KRUSGRAPH_PLATFORM=snowflake with SNOWFLAKE_ACCOUNT, SNOWFLAKE_DATABASE, SNOWFLAKE_WAREHOUSE and a "
                               "sign-in (docs/SNOWFLAKE.md)."}, indent=2)


def _fabric_only(tool: str, schema: str) -> str | None:
    """A tool the source cannot serve answers with an explanation (OdbcPlatform.unsupported): with SQLServer the drafts
    that only make sense for a Fabric item, and the silver notebook on anything but a lakehouse."""
    refused = _platform().unsupported(tool)
    return json.dumps(refused.answer(), indent=2) if refused else None


def _source_info(schema: str) -> dict:
    """What the drafts know about the source locally: host and database from the ODBC string, kind and the
    schemas flag from the environment; item ids are unknown here (the remote server has them)."""
    if _is_databricks():
        plat = _platform()
        return dict(workspace_id="", item_id="", item_name=plat.catalog or "", item_kind="Databricks", schema=schema,
                    sql_endpoint=plat.host or "", sql_db=plat.catalog or "", schemas_enabled=True)
    if _is_snowflake():
        plat = _platform()
        return dict(workspace_id="", item_id="", item_name=plat.database or "", item_kind="Snowflake", schema=schema,
                    sql_endpoint=plat.host or "", sql_db=plat.database or "", schemas_enabled=True)
    kind = _platform().kind
    flag = os.environ.get("FABRIC_SCHEMAS_ENABLED", "").strip().lower()
    schemas_enabled = True if kind != "Lakehouse" else (flag in ("1", "true", "yes") if flag else None)
    db = _odbc_part("Database")                               # empty when the string names none: the drafts keep their placeholder
    return dict(workspace_id="", item_id="", item_name=db, item_kind=kind, schema=schema,
                sql_endpoint=_odbc_part("Server"), sql_db=db, schemas_enabled=schemas_enabled)


# SCAN2: registered only with KRUSGRAPH_REPO_HINTS=1 (repo_hints.on, off by default); the function exists either way.
@safe
def analyze_repo(files: dict[str, str] | None = None, repo_path: str | None = None, schema: str | None = None) -> str:
    """Read a repository's dbt schema files (unique, not_null, relationships, accepted_values, sources, exposures) and
    TMDL relationships for the keys and links they declare, each with file and line. `files` as {path: text}, or
    `repo_path`, a folder on this machine (walked without following links; profiles.yml, .env, seeds/, target/, logs/,
    .git/ are never opened). With `schema`, the names are matched to the tables behind FABRIC_ODBC. Returns hints for
    plan_backend's and validate_plan's repo_hints. Runs nothing, renders no Jinja, keeps nothing; the answer holds names
    and line numbers, never file text."""
    if bool(files) == bool((repo_path or "").strip()):
        from .infer import PlanInputError
        raise PlanInputError("give files ({path: text}) or repo_path (a folder on this machine), one of them")
    reading = _repo_hints.read(files) if files else _repo_hints.read_dir(repo_path)
    s = None
    if (schema or "").strip():
        from .schema import Schema
        with _connection(schema) as execute:
            s = _platform().read_schema(execute, schema) if _is_databricks() else Schema.from_sql(execute, schema)
    return _compact.bounded(_repo_hints.analyze(reading, s), MAX_RESULT_CHARS, "Pass fewer files.")


if _repo_hints.on():
    analyze_repo = _tool("Read a repository's declared keys and links (nothing run)", RO)(analyze_repo)


@_tool("List tables", RO)
@safe
def list_tables(schema: str = "dbo", tables: list[str] | None = None, detail: str = "auto") -> str:
    """Tables and columns (with types) in the source behind FABRIC_ODBC. `tables` narrows the answer to names or
    patterns (["sales_*"]); `detail` is "auto" (full up to 60 tables, then the column count per table), "full" or "summary"."""
    p = _plan(schema)
    keep = _compact.match_tables(p.schema, tables)
    if _compact.pick_detail(detail, len(keep) if keep is not None else len(p.schema)) == "summary":
        return _compact.bounded(_compact.tables_summary(p.schema, keep), MAX_RESULT_CHARS, _compact.NARROW_HINT)
    return _compact.bounded(_compact.tables_full(p.schema, keep), MAX_RESULT_CHARS, _compact.NARROW_HINT)


@_tool("Plan keys and relationships", RO)
@safe
def plan_backend(schema: str = "dbo", keys: dict[str, list[str]] | None = None,
                 confirmed: list[dict] | None = None, tables: list[str] | None = None, detail: str = "auto",
                 repo_hints: dict | None = None) -> str:
    """Infer primary keys and relationships (foreign keys) without deploying. Returns summary, keys and relationships
    with the rule that produced each, ambiguous columns to confirm, names read through the synonym table, suggested
    composite keys and a Mermaid ER diagram. `tables` narrows the answer to names or patterns; `detail` is "auto" (full up to 60 tables,
    then one line per key and relationship), "full" or "summary"."""
    with _repo_scope(repo_hints):                                      # SCAN2: off or not given, nothing changes
        p = _plan(schema, keys=keys, confirmed=confirmed)
    keep = _compact.match_tables(p.schema, tables)
    shown = _compact.sub_plan(p, keep)
    suggested = [s for s in _evidence.suggest_composite_keys(p) if keep is None or s["table"] in keep]
    from . import coverage as _coverage                                # n226: evidence state and coverage
    from . import decisions as _decisions                              # L1: what came from your team's earlier decisions
    decided = _decisions.answer(p)
    repo = _repo_hints.digest(p)                                       # SCAN2: None without repo_hints
    if _compact.pick_detail(detail, len(shown.schema)) == "summary":
        body = _coverage.attach(_compact.plan_summary(shown, suggested, f"{len(shown.schema)} of {len(p.schema)} tables shown" if keep else ""),
                                p, first=_coverage.EVIDENCE_FIRST, keep=keep)
        return _compact.bounded(_with_repo(_with_decisions(body, decided), repo), MAX_RESULT_CHARS, _compact.NARROW_HINT)
    body = _coverage.attach(_compact.plan_full(shown, suggested, states=_coverage.entry_states(p)), p, per_item=False)
    return _compact.bounded(_with_repo(_with_decisions(body, decided), repo), MAX_RESULT_CHARS, _compact.NARROW_HINT, drop=("mermaid",))


def _with_repo(body, repo: dict | None):
    """SCAN2: the answer with the repo's declarations under `repo` (a JSON text or a dict in, the same kind out)."""
    if not repo:
        return body
    if isinstance(body, str):
        out = json.loads(body)
        out["repo"] = repo
        return json.dumps(out, indent=2, default=str)
    return {**body, "repo": repo}


def _with_decisions(body, decided: dict | None):
    """The answer with plan.decisions under `decisions` (a JSON text or a dict comes in; the same kind goes out)."""
    if not decided:
        return body
    if isinstance(body, str):
        out = json.loads(body)
        out["decisions"] = decided
        return json.dumps(out, indent=2, default=str)
    return {**body, "decisions": decided}


@_tool("Create or update the GraphQL API (dry run by default)", WRITE)
@safe
def create_backend(workspace: str, source: str, name: str, schema: str = "dbo", writable: bool = False,
                   keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                   tables: list[str] | None = None, dry_run: bool = True) -> str:
    """Create (or update in place) a Fabric API for GraphQL item over the source's tables with the
    inferred relationships. Returns the endpoint URL and the portal steps that remain. dry_run=true (default) changes
    nothing and returns whether the item exists and would be updated or created, the definition and what changes in
    it, and the checks that passed."""
    refused = _fabric_only("create_backend", schema)
    if refused:
        return refused
    with _connection(schema) as execute:
        out = create(workspace, source, name, execute=execute, schema=schema, keys=keys,
                     confirmed=confirmed, tables=tables, writable=writable, token_provider=_token, dry_run=dry_run)
    if dry_run:
        return _backend_dry_run(out, workspace, writable, tables, confirmed)
    answer = {"summary": out["plan"].summary(), "dry_run": False, "source": out["source"],
              "result": out.get("result"), "card": out.get("card"),
              "skipped_relationships": out["definition"].get("skipped_relationships", [])}
    if out["definition"].get("renamed_fields"):            # FINDFIX2: which column got which field
        answer["renamed_fields"] = out["definition"]["renamed_fields"]
    return json.dumps(answer, indent=2)


def _backend_dry_run(out: dict, workspace: str, writable: bool, tables, confirmed) -> str:
    """What create_backend with dry_run=false would send (the same envelope), and whether it would update the item of
    that name or create one: read-only (deploy.find_item, getDefinition), the same answer shape as the remote server."""
    from .deploy import FABRIC, _headers, find_item
    from .drift import preview
    from .lineage import rest_graphql_definition
    p, env, src = out["plan"], out["definition"], out["source"]
    headers = _headers(_token)
    existing_id = find_item(workspace, env["displayName"], headers)
    existing = None
    if existing_id:
        try:
            existing = rest_graphql_definition(workspace, existing_id, headers)
        except Exception:                              # noqa: BLE001 — the preview says what it could not read
            existing = None
    view = preview(p, env, existing_id, existing, workspace, src["id"], src["type"], writable=writable, tables=tables,
                   confirmed=confirmed)
    checks = [f"name {env['displayName']!r}: letters, digits and underscores", f"source found: {src['type']} {src['id']}",
              "tables: every name given is a table of the source" if tables else "tables: all tables of the source",
              f"keys and relationships planned: {p.summary().splitlines()[0]}"]
    if existing is not None:
        checks.append("the existing API's definition was read")
    rest = ({"method": "POST", "url": f"{FABRIC}/v1/workspaces/{workspace}/items/{existing_id}/updateDefinition"}
            if existing_id else {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{workspace}/graphQLApis"})
    answer = {"summary": p.summary(), "dry_run": True, "source": src, **view, "rest": {**rest, "parts": view["parts"]},
              "checks_passed": checks, "not_checked": "validate_plan (keys and relationships against the rows)",
              "skipped_relationships": env.get("skipped_relationships", [])}
    text = json.dumps(answer, indent=2)
    if len(text) > MAX_RESULT_CHARS:
        answer["definition"] = None
        answer["omitted"] = "definition: too long for one answer"
        text = json.dumps(answer, indent=2)
    return text


@_tool("Rayfin connector entities", RO)
@safe
def rayfin_connector(connector: str = "data", source_type: str = "SqlAnalyticsEndpoint", schema: str = "dbo",
                     keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                     tables: list[str] | None = None, relationships: bool = True, auth: str | None = None) -> str:
    """Generate Rayfin (Fabric Apps) connector entity classes + schema.ts for the source's tables, with
    inferred keys and @one/@many relationships. Returns {path: content}; write them under your app. auth: "delegated"
    (each viewer reads with own permissions) or "application" (every viewer reads as the app owner)."""
    refused = _fabric_only("rayfin_connector", schema)
    if refused:
        return refused
    p = _plan(schema, keys=keys, confirmed=confirmed)
    check_tables(p.schema, tables)
    return json.dumps(rayfin_files(p, connector, source_type, tables=tables, relationships=relationships, auth=auth), indent=2)


@_tool("Draft a Fabric IQ ontology (nothing created)", RO)
@safe
def ontology_draft(name: str = "ontology", schema: str = "dbo", keys: dict[str, list[str]] | None = None,
                   confirmed: list[dict] | None = None, tables: list[str] | None = None) -> str:
    """The inferred entity types, keys and relationships as a Fabric IQ ontology (preview) draft: summary, binding
    checklist and a Turtle file for the portal's Import ontology. The full item definition needs the Fabric item ids;
    use the remote server or `fabric_backend.ontology_files` for that."""
    refused = _fabric_only("ontology_draft", schema)
    if refused:
        return refused
    p = _plan(schema, keys=keys, confirmed=confirmed)
    check_tables(p.schema, tables)
    return json.dumps({"summary": ontology_summary(p, tables), "bindings": ontology_bindings(p, _source_info(schema)["item_name"] or "source", schema, tables),
                       "ttl": ontology_ttl(p, name, schema, tables)}, indent=2)


@_tool("Check the plan against the rows", RO)
@safe
def validate_plan(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                  max_items: int = 60, detail: str = "summary", profile: bool | dict = False,
                  tables: list[str] | None = None, resume_from: int = 0, query: str | None = None,
                  repo_hints: dict | None = None) -> str:
    """Check the plan's keys and relationships against the rows: is each key unique and free of NULLs, does every
    reference find its target (orphan count). One counting query per key and relationship, read-only. detail="summary"
    (default) gives the verdict line, totals, and every failing or not-counted check with its counts and rule, passing
    checks as a count; detail="full" lists every check. profile=true (n132) adds per column of the checked tables the
    NULL share, distinct count and whether number min/max are below/above zero ({"numbers": [lo, hi], "dates": [from,
    to]} states ranges): one query per table within max_items, never a value. n226: links are counted by importance,
    each after its target's key, within one time budget per call; tables= scopes the check and resume_from goes on
    where an answer cut by time or max_items stopped. Every item has an evidence state, and coverage one headline.
    query (AG1): one SELECT (T-SQL or Spark SQL) checked against the plan and these counts (query_check: each join and
    its relationship, rule and counts, or not covered by the plan; a header amount summed over a one-to-many join;
    unknown tables and columns); without tables=, the tables the query names are counted. The query is never run."""
    from . import coverage as _coverage, profile as _profile
    detail = _evidence.pick_detail(detail)
    _profile.options(profile)
    with _connection(schema) as execute:
        with _repo_scope(repo_hints):                                  # SCAN2: off or not given, nothing changes
            p = _plan_on(execute, schema, keys, confirmed)
        if query and not tables:                                        # AG1: count the tables the query names
            from . import query_check as _query_check
            tables = _query_check.tables_named(p, query) or None
        keep = _compact.match_tables(p.schema, tables)
        full, prof = _profile.validate_with_profile(p, execute, max(1, min(int(max_items), 200)), profile,
                                                    tables=sorted(keep) if keep is not None else None,
                                                    resume_from=max(0, int(resume_from or 0)))
        out = _evidence.summarize(full, p) if detail == "summary" else full
        out = _coverage.attach(out, p, full, first=_coverage.EVIDENCE_FIRST if detail == "summary" else None, keep=keep)
        if prof is not None:
            out["column_profile"] = prof
        out = _validated_decisions(out, p, full)
        if (warned := _graphs.confirmed_without_match(p, full)):      # BL63: a confirmed link with no match, said loudly
            out["confirmed_without_match"] = warned
        if (decided := _graphs.r3_targets(p, full)):            # E5 (XB1): several R3 targets, the counts decide
            out["r3_targets"] = {"rule": _graphs.R3_TARGETS_RULE, "groups": decided}
        from . import sap_flow as _sap_flow                            # SR3: the SAP process flow, F1 to F8, counted
        if not resume_from and _sap_flow.applies(p):
            flow = _sap_flow.check(p, execute)
            out["sap_flow"] = flow if detail != "summary" else _sap_flow.digest(flow)
        if getattr(p, "sap_terms", None):                               # SR4: counted when the plan was made
            from . import sap_terms as _sap_terms
            out["sap_terms"] = p.sap_terms if detail != "summary" else _sap_terms.digest(p.sap_terms)
        if query:                                                       # AG1: the query against the plan and these counts
            from . import query_check as _query_check
            out["query_check"] = _query_check.check(p, query, full)
        if getattr(p, "repo_hints", None):                              # SCAN2: code says, data says
            out = json.loads(out) if isinstance(out, str) else out
            out["repo"] = _repo_hints.compare(p, full)
        return json.dumps(out, indent=2, default=str)


def _validated_decisions(out, p, full: dict):
    """L1: a decided key or link the rows contradict is flagged, never trusted silently."""
    from . import decisions as _decisions
    decided = _decisions.answer(p)
    if not decided:
        return out
    out = json.loads(out) if isinstance(out, str) else out
    decided["contradicted_by_rows"] = _decisions.contradictions(p, full)
    out["decisions"] = decided
    return out


@_tool("Keep the reviewed plan as a file", RO)
@safe
def review_plan(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                decisions: list[dict] | None = None, previous: dict | str | None = None, validate: bool = False,
                tables: list[str] | None = None, max_items: int = 60) -> str:
    """The plan with the decisions made about it and its checks, as one JSON file to keep in your own repository,
    plus a short Markdown report and what needs attention first. Each key and relationship has a review status
    (proposed, accepted, rejected or open, with a reason, set through `decisions`: [{"item": "key:orders", "review":
    "accepted", "reason": "..."}]) and, separately, a check status (not_checked, passed, failed, stale). validate=true
    runs validate_plan's counting queries. `previous` takes an earlier file from this tool: its corrections are applied
    again, schema changes are listed, and a check on a table that changed becomes stale. Holds names, types, rules,
    decisions and counts, never row values or the connection string. Creates nothing."""
    from . import compact as _compact, review as _review
    prev = _review.read(previous) if previous else None
    k, c = _review.merge_arguments(_review.carried_arguments(prev), keys, confirmed) if prev else (keys, confirmed)
    with _connection(schema) as execute:
        p, base = _plan_on(execute, schema, k, c), _plan_on(execute, schema)
        keep = _compact.match_tables(p.schema, tables)
        checks = _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200))) if validate else None
        if checks is not None:                                         # SR5: the flow's findings for the review
            from . import sap_flow as _sap_flow
            if _sap_flow.applies(p):
                checks["sap_flow"] = _sap_flow.check(p, execute)
    rv = _review.build(p, base, {"platform": _platform().name, "schema": schema}, decisions=decisions, checks=checks,
                       previous=prev, tables=sorted(keep) if keep is not None else None,
                       checked_at=_review.now_minute())
    return _review.answer(rv, MAX_RESULT_CHARS)


@_tool("Record a decision on a proposed key or link", LOCAL)
@safe
def record_decision(schema: str = "dbo", decision: str = "accepted", item: str | None = None, key: dict | None = None,
                    link: dict | None = None, role: str = "reviewer", reason: str = "", count_rows: bool = True,
                    undo: int | None = None) -> str:
    """Keep your team's decision about one proposed key or link, so every later plan of this schema uses it as a rule:
    an accepted key or link is proposed directly (rule "decided", "decided by your team on <date>") and still counted
    by validate_plan; a rejected one is not proposed again, with the reason shown. item is an id from plan_backend or
    review_plan (key:orders, rel:orders.customer_id>customers; a proposed or ambiguous candidate too), or give key=
    {"table", "columns"} or link={"source", "source_cols", "target", "target_cols"}. decision: accepted or rejected.
    role: steward, owner, engineer, analyst or reviewer (a role, never a name). reason: short, no personal data.
    count_rows=true keeps what the rows say now (one counting query, counts only). undo=<id> undoes an earlier decision
    instead (list_decisions shows the ids). Writes one row to the local decision file; nothing in the source."""
    from . import decisions as _decisions
    tenant, scope = _decisions.tenant_from_env(), _decision_scope(schema)
    store = _decisions.store_from_env(create=True)
    if store is None:
        raise _decisions.DecisionError(f"Decisions are switched off on this server ({_decisions.ENV}=off).")
    try:
        if undo is not None:
            d = store.undo(tenant, int(undo), role)
            return json.dumps({"undone": d, "note": "No longer a rule: the next plan proposes by the other rules again. "
                               "The decision stays in list_decisions' history."}, indent=2, default=str)
        with _connection(schema) as execute:
            p = _plan_on(execute, schema, decisions=False)          # the item as the rules alone propose it
            kind, names = _decisions.names_for(p, item, key, link)
            ev = _decisions.evidence_now(p, execute, kind, names) if count_rows else None
        d = _decisions.record(store, tenant, scope, p, decision, role, key=names if kind == "key" else None,
                              link=names if kind == "link" else None, reason=reason, evidence=ev)
        out = {"recorded": d, "rule": _decisions.describe(d),
               "note": ("From now on every plan of this schema proposes it directly with the rule \"decided\"; validate_plan "
                        "still counts it and flags it when the rows contradict it." if decision == "accepted" else
                        "From now on no plan of this schema proposes it (nor the same link from a renamed table); "
                        "plan.decisions lists it with this reason.") + f" Undo with record_decision(undo={d['id']})."}
        if ev and decision == "accepted" and not ev["verdict"].startswith(("unique", "holds", "empty", "no rows")):
            out["warning"] = f"The rows do not support this {kind} now: {ev['verdict']}. It is recorded as your team decided."
        return json.dumps(out, indent=2, default=str)
    finally:
        store.close()


@_tool("List your team's decisions", RO)
@safe
def list_decisions(schema: str | None = None, include_undone: bool = True) -> str:
    """The decisions recorded with record_decision for this tenant: what was accepted or rejected, by which role, when,
    why, what the rows said then, and whether it was undone. schema limits the list to one schema of this source."""
    from . import decisions as _decisions
    store = _decisions.store_from_env()
    if store is None:
        return json.dumps({"decisions": [], "note": "No decision has been recorded on this machine yet."}, indent=2)
    try:
        tenant = _decisions.tenant_from_env()
        rows = store.history(tenant, _decision_scope(schema) if schema else None)
        rows = [d for d in rows if include_undone or not d["undone_at"]]
        return json.dumps({"decisions": [{**d, "rule": _decisions.describe(d)} for d in rows],
                           "not_undone": sum(1 for d in rows if not d["undone_at"])}, indent=2, default=str)
    finally:
        store.close()


@_tool("Sample rows of one table", RO)
@safe
def sample_rows(table: str, schema: str = "dbo", n: int = 10, show_personal_data: bool = False) -> str:
    """The first n rows (at most 20) of one table, to check what a column means. Binary columns come back as their
    size in bytes; SQL Server's hierarchyid, geography, geometry and sql_variant as text. Columns whose name looks like
    personal data come back masked with the rule; show_personal_data=true returns them as they are."""
    from . import privacy as _privacy
    with _connection(schema) as execute:
        p = _plan_on(execute, schema)
        check_tables(p.schema, [table])
        t = next(x for x in p.schema if x.name.lower() == table.lower())
        types = {c.name: c.data_type for c in t.columns}
        rows = execute(_evidence.sample_sql(schema, t.name, t.column_names, max(1, min(int(n), 20)), types, _dialect_of(execute)))
        flagged = _privacy.personal_columns(p.schema, [t.name])
        if not show_personal_data:
            rows, _ = _privacy.mask_rows(t.name, [dict(r) for r in rows], flagged)
        out = {"table": t.name, "rows": rows}
        found = _privacy.findings(flagged)
        if found:
            out["personal_data"] = {"columns": found, "masked": not show_personal_data, "notice": _privacy.notice(found, show_personal_data)}
        return json.dumps(out, indent=2, default=str)


@_tool("Draft a Power BI semantic model (TMDL, nothing created)", RO)
@safe
def semantic_model_draft(name: str = "semantic_model", schema: str = "dbo", keys: dict[str, list[str]] | None = None,
                         confirmed: list[dict] | None = None, tables: list[str] | None = None, validate: bool = False,
                         topics: bool = False) -> str:
    """The plan as a Power BI semantic model in TMDL: Direct Lake tables on the SQL endpoint in FABRIC_ODBC, one active
    relationship path per table pair (the rest inactive with the reason), suggested measures that sum at the right
    level (validate=true counts flat-table header amounts), README.generated.md with the decisions.
    Returns {path: content}; creates nothing."""
    refused = _fabric_only("semantic_model_draft", schema)
    if refused:
        return refused
    checked = None
    if validate:
        with _connection(schema) as execute:
            p = _plan_on(execute, schema, keys, confirmed)
            checked = _evidence.validate(p, execute)
    else:
        p = _plan(schema, keys=keys, confirmed=confirmed)
    check_tables(p.schema, tables)
    out = _semantic_model.draft(p, _source_info(schema), name, tables, validation=checked)
    from . import ai_reach                                       # COPREAD1: who can ask AI about the model, off by default
    if ai_reach.on():
        out["ai_reach"] = ai_reach.part(p, out["parts"], name)
    if topics:
        from . import topic_drafts                           # TOPICS1: ignored with KRUSGRAPH_TOPICS off
        if topic_drafts.on():
            return json.dumps(topic_drafts.draft(p, out, checked), indent=2)
    out["note"] = ("Drafted locally: the SQL endpoint host and database come from FABRIC_ODBC, the item kind from FABRIC_SOURCE_KIND. "
                   "Unit-tested against Microsoft's sample definitions; not yet created in a live workspace.")
    return json.dumps(out, indent=2)


@safe
def join_path(start: str, end: str, schema: str = "dbo", keys: dict[str, list[str]] | None = None,
              confirmed: list[dict] | None = None, role: str | None = None) -> str:
    """How two tables connect through the plan: the shortest chain of relationships with the rule per hop and a ready
    T-SQL SELECT … JOIN …, the safest chain by certainty, or which relationship is missing. role: words of your
    question naming which of several equally short paths you mean ("ship to")."""
    p = _plan(schema, keys=keys, confirmed=confirmed)
    return json.dumps(_paths.join_path(p, start, end, dialect=_dialect(), role=role, compact=True), indent=2)


# GRAPH2a: tables=[...] (the smallest join tree over three or more tables) only with KRUSGRAPH_JOIN_TREE=1, read at
# start; off by default, and off the function above is registered as it was, in the same place.
from . import join_tree as _join_tree  # noqa: E402
if _join_tree.on():
    @safe
    def join_path(start: str, end: str, schema: str = "dbo", keys: dict[str, list[str]] | None = None,
                  confirmed: list[dict] | None = None, role: str | None = None, tables: list[str] | None = None) -> str:
        """How two tables connect through the plan: the shortest chain of relationships with the rule per hop and a ready
        T-SQL SELECT … JOIN …, the safest chain by certainty, or which relationship is missing. role: words of your
        question naming which of several equally short paths you mean ("ship to"). tables: more tables to reach with
        start and end; the answer is then the smallest join tree, its grain and where rows repeat."""
        p = _plan(schema, keys=keys, confirmed=confirmed)
        return json.dumps(_join_tree.answer(p, start, end, tables, dialect=_dialect(), role=role, compact=True), indent=2)


join_path = _tool("How two tables connect", RO)(join_path)


@_tool("Data dictionary (Markdown)", RO)
@safe
def data_dictionary(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                    validate: bool = False, max_items: int = 60) -> str:
    """Hand-over documentation in Markdown: tables, columns and types, keys and relationships with rules, roles and
    subject areas, an empty Description column; validate=true adds the counts from validate_plan."""
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        checked = _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200))) if validate else None
    md = _dictionary.data_dictionary(p, _source_info(schema)["item_name"] or "source", schema, checked)
    return json.dumps({"path": f"docs/{schema}-data-dictionary.md", "markdown": md, "summary": p.summary()}, indent=2)


@_tool("dbt sources file", RO)
@safe
def dbt_schema(schema: str = "dbo", source_name: str | None = None, keys: dict[str, list[str]] | None = None,
               confirmed: list[dict] | None = None, tables: list[str] | None = None, arguments_block: bool = True) -> str:
    """A dbt sources file: unique and not_null on key columns, relationships on single-column relationships, in the
    syntax of the dbt documentation (arguments_block=false for dbt before 1.10.5)."""
    p = _plan(schema, keys=keys, confirmed=confirmed)
    check_tables(p.schema, tables)
    src = source_name or schema
    yml = _dbt.schema_yml(p, src, schema, database=_source_info(schema)["sql_db"], tables=tables, arguments_block=arguments_block)
    return json.dumps({"path": _dbt.sources_path(src), "yaml": yml, "summary": p.summary()}, indent=2)


@_tool("Analyze the schema as a graph", RO)
@safe
def analyze_schema(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                   tables: list[str] | None = None, detail: str = "auto") -> str:
    """The plan as a graph, metadata only: table roles with the numbers behind them, the most central tables,
    subject areas, cycles and multi-path pairs, and which relationships can be active at once. `tables` narrows
    the answer to names or patterns; `detail` is "auto" (full up to 60 tables, then a summary), "full" or "summary"."""
    p = _plan(schema, keys=keys, confirmed=confirmed)
    keep = _compact.match_tables(p.schema, tables)
    out = _graphs.analyze(p)
    out["summary"] = p.summary().splitlines()[0] + "; " + out["summary"]
    short = _compact.pick_detail(detail, len(keep) if keep is not None else len(p.schema)) == "summary"
    body = _compact.analysis_summary(out, keep) if short else _compact.analysis_filtered(out, keep)
    from . import critical as _critical
    if _critical.enabled():                                    # GRAPH2d: bearing tables and links (KRUSGRAPH_CRITICAL_TABLES)
        body["critical"] = _critical.analyze(p, out["roles"], keep=keep, summary=short)
    return _compact.bounded(body, MAX_RESULT_CHARS, _compact.NARROW_HINT)


@_tool("Suggest missing relationships", RO)
@safe
def suggest_relationships(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                          check: int = 15) -> str:
    """Columns that could point at another table's key but are in no relationship, ranked by name, type and
    triangular closure, the best `check` counted against the data (inclusion share). Suggestions only."""
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        out = _graphs.suggest(p, execute, check=max(0, min(int(check), 100)))
    out["summary"] = (p.summary().splitlines()[0] + f"; {len(out['candidates'])} candidate(s), {out['checked_against_data']} checked against the data"
                      + (f", {out['dropped_count']} dropped before counting (see dropped)" if out.get("dropped_count") else ""))
    return json.dumps(out, indent=2, default=str)


@_tool("Create wide views (dry run by default)", WRITE)
@safe
def create_views(schema: str = "dbo", views_schema: str = "krusgraph", keys: dict[str, list[str]] | None = None,
                 confirmed: list[dict] | None = None, dry_run: bool = True) -> str:
    """CREATE OR ALTER VIEW in a schema of its own (created if missing) over the connection in FABRIC_ODBC: a wide
    view per fact table with its dimensions, one per header table (orders, whose lines a fact table holds) with its
    dimensions, one per hard-to-read relationship. Never DROP, nothing outside that schema. dry_run=true (default)
    returns the SQL."""
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        if _is_databricks() or _is_snowflake():
            from .infer import PlanInputError
            if views_schema.lower() == schema.lower():
                raise PlanInputError(f"views_schema {views_schema!r} is the source schema; the views need a schema of their own")
        stmts = _views.statements(p, views_schema, _dialect())
        out = {"summary": p.summary(), "schema": views_schema, "dry_run": dry_run, "schema_sql": stmts["schema_sql"], "views": stmts["views"]}
        if stmts["personal_left_out"]:                           # n87: the same privacy rule as the hosted create_views
            out["personal_data"] = {"left_out": [f"{x['table']}.{x['column']} ({x['rule']}: {x['what']})" for x in stmts["personal_left_out"]],
                                    "notice": "left out of every view by name (privacy rules); the keys stay. Add such a column to a "
                                              "view by hand where you need it."}
        if stmts.get("true_totals"):                             # DRAFTSUM1: only with KRUSGRAPH_TRUE_TOTALS on
            out["true_totals"] = stmts["true_totals"]
        if dry_run or not stmts["views"]:
            if not stmts["views"]:
                out["note"] = "No fact table and no hard-to-read relationship in the plan: nothing to create."
            return json.dumps(out, indent=2)
        applied: list = []
        out["applied"] = applied
        try:
            _views.apply(stmts, getattr(execute, "statement", None) or execute, applied)
            out["result"] = {"status": "Succeeded", "views": len(stmts["views"]), "schema": views_schema}
        except Exception as e:  # noqa: BLE001 — explained, with the fallback the docs leave
            from .errors import explain
            out.update(explain(e, f"creating views in schema {views_schema!r}"))
            if _is_databricks():
                out["hint"] = (out.get("hint", "") + " Creating views needs USE CATALOG, USE SCHEMA and CREATE TABLE on the views' schema "
                               "(and CREATE SCHEMA on the catalog when it is new).").strip()
            elif _is_snowflake():
                out["hint"] = (out.get("hint", "") + " Creating views needs USAGE on the database, CREATE VIEW on the views' schema "
                               "(and CREATE SCHEMA on the database when it is new).").strip()
            else:
                out["hint"] = (out.get("hint", "") + " If this endpoint refuses CREATE VIEW (a mirrored or SQL database endpoint, or missing "
                               "rights), create the views in a warehouse in the same workspace instead: the SQL is unchanged.").strip()
        return json.dumps(out, indent=2, default=str)


@_tool("Suggest a T-SQL query for a question (runs nothing)", RO)
@safe
def answer_query_draft(question: str, tables: list[str], schema: str = "dbo", keys: dict[str, list[str]] | None = None,
                       confirmed: list[dict] | None = None, show_personal_data: bool = False) -> str:
    """A question in Swedish or English about the given tables as T-SQL over the safest join path of the plan, each
    step with the rule behind its relationship, plus what was read from the question and what was assumed. Columns that
    look like personal data by name are left out (the key stands in) unless show_personal_data=true. Runs nothing; the
    GraphQL form needs an API in Fabric and is in the remote server."""
    from . import answers as _answers
    refused = _fabric_only("answer_query_draft", schema)
    if refused:
        return refused
    p = _plan(schema, keys=keys, confirmed=confirmed)
    out = _answers.draft(p, question, tables, show_personal_data=show_personal_data)
    out["runs"] = "nothing: the T-SQL runs on the connection in FABRIC_ODBC (SQL analytics endpoint, warehouse or SQL Server)"
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Draft a PySpark notebook that builds silver tables (nothing created)", RO)
@safe
def silver_notebook_draft(schema: str = "dbo", silver_schema: str = "silver", order_by: dict[str, str] | None = None,
                          keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                          tables: list[str] | None = None) -> str:
    """The Fabric notebook (PySpark) that builds silver tables from a lakehouse's tables: de-duplicated on each key that was
    declared, given in `keys` or counted in the rows (the latest row by `order_by` {table: column} wins; a key guessed
    from names keeps every row), every relationship checked with the rows whose reference is
    missing in krusgraph_quarantine, Delta tables written only in `silver_schema`, each step commented with its rule.
    Returns the steps and the notebook source (notebook-content.py); creates nothing. FABRIC_SOURCE_KIND must be
    Lakehouse."""
    from . import silver as _silver
    info = _source_info(schema)
    refused = _fabric_only("silver_notebook_draft", schema)
    if refused:
        return refused
    if info["schemas_enabled"] is None:                       # not set: a schema other than dbo only exists on a lakehouse with schemas
        info["schemas_enabled"] = schema.lower() != "dbo"
    p = _plan(schema, keys=keys, confirmed=confirmed)
    spec = _silver.spec(p, info, silver_schema, order_by, tables)
    text = _silver.notebook_source(spec)
    out = {"summary": p.summary().splitlines()[0] + f"; the notebook writes {len(spec['tables'])} silver table(s) and {_silver.QUARANTINE}",
           "steps": _silver.steps(spec), "not_checked": spec["not_checked"],
           "notebook": {"path": "notebook-content.py", "format": "fabricGitSource", "content": text},
           "run": ["In Fabric: import the notebook (or paste the cells), attach it to the lakehouse, and Run all; the item ids are not "
                   "known here, so the notebook carries no default lakehouse.",
                   f"Lakehouse with schemas: {spec['source']['schemas_enabled']} (FABRIC_SCHEMAS_ENABLED; a schema other than dbo implies yes)."],
           "note": "Unit-tested; the generated notebook ran on a local PySpark 4.0.1 against the shop seed; not yet run in Fabric."}
    return _compact.bounded(out, MAX_RESULT_CHARS)


# LFD5: the change-by-chat tool, registered only with KRUSGRAPH_CHANGES=1 (off by default), as on the hosted server.
from . import tool_listing as _tool_listing  # noqa: E402

if _tool_listing.changes_on():
    @_tool("Propose a change to a data product and show the diff (nothing changes)", RO)
    @safe
    def propose_change(change: dict, schema: str = "dbo", applied: list[dict] | None = None,
                       keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None) -> str:
        """Checks one change (docs/CHANGES.md: filter_rows, add_column, add_link, add_measure, revert) against the plan by
        fixed rules and shows what it would change: a question or a denial, or the diff in three layers (plan; each
        item, update in place or unchanged, with its unified diff; numbers) and a confirm value for a later
        apply_change. `applied`: the changes applied so far, in order. Read-only: writes nothing."""
        from . import change_apply as _change_apply, change_diff as _change_diff
        info = _source_info(schema)
        if info["schemas_enabled"] is None:
            info["schemas_enabled"] = schema.lower() != "dbo"
        with _connection(schema) as execute:
            p = _plan_on(execute, schema, keys, confirmed)
            out = _change_diff.propose(change, p, info, applied, confirmed=confirmed,       # LFD6: the numbers, counted
                                       replan=lambda links: _plan_on(execute, schema, keys, links),
                                       numbers=_change_apply.numbers(execute))
        return _change_apply.answer(out, MAX_RESULT_CHARS)


@_tool("Which SAP analyses this data supports, by rules (read-only)", RO)
@safe
def analysis_plan(schema: str = "dbo", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                  profile: bool = True, weights: dict[str, float] | None = None, document_types: dict[str, list[str]] | None = None,
                  max_items: int = 20, area: str = "o2c") -> str:
    """Ranks ten SAP order-to-cash analyses (forecasting, RFM, ABC/XYZ, cohorts, margin, DSO, OTIF, price, credit risk,
    returns) by deterministic rules over the plan and counts of the rows (never a value; no AI). Each has readiness
    ready/partial/missing, a score, "Recommended because ...", what is missing, the tables and columns it uses and the
    next step; land_next says which tables unlock the most. profile=false: names only. weights {A1..A10: 0-5} replace
    Krusgraph's values. Read-only. docs/ANALYSIS-PLAN.md."""
    from . import analysis_plan as _ap
    refused = _fabric_only("analysis_plan", schema)
    if refused:
        return refused
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        out = _ap.recommend(p, execute if profile else None, weights, document_types, max(1, min(int(max_items), 60)), area, bool(profile))
    from . import late_payers as _late_payers
    if _late_payers.enabled():                                 # DSO1: which tables carry "who pays late" (KRUSGRAPH_LATE_PAYERS)
        out["late_payers"] = _late_payers.plan_part(p)
    from . import counting_notebooks as _counting
    out.update(_counting.plan_parts(p))                        # VALUE2: nothing unless one of its switches is on
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Draft a Fabric Data Science notebook for a recommended analysis (nothing created)", RO)
@safe
def analysis_notebook_draft(analysis: str, schema: str = "dbo", output_schema: str = "krusgraph_analysis",
                            keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                            weights: dict[str, float] | None = None, document_types: dict[str, list[str]] | None = None) -> str:
    """The PySpark notebook for A7 (forecasting), A8 (RFM segmentation) or A3 (ABC/XYZ), wired to this schema's SAP
    tables by analysis_plan: its reason, a data check against the plan's counts, and the analysis with Fabric's MLflow
    experiments (AutoML for A7, k-means for A8); writes one table in output_schema when you run it. Returns the steps
    and the notebook source; creates nothing and runs nothing. FABRIC_SOURCE_KIND must be Lakehouse."""
    from . import analysis_notebook as _an, analysis_plan as _ap
    refused = _fabric_only("analysis_notebook_draft", schema) or _fabric_only("silver_notebook_draft", schema)
    if refused:
        return refused
    info = _source_info(schema)
    if info["schemas_enabled"] is None:
        info["schemas_enabled"] = schema.lower() != "dbo"
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        from . import late_payers as _late_payers
        if _late_payers.asks_for(analysis):                    # DSO1: A2 has its own notebook, only with KRUSGRAPH_LATE_PAYERS on
            return _compact.bounded(_late_payers.draft(p, info, output_schema), MAX_RESULT_CHARS)
        from . import counting_notebooks as _counting
        if (counted := _counting.draft(analysis, p, info, output_schema)) is not None:   # VALUE2: only with its switch on
            return _compact.bounded(counted, MAX_RESULT_CHARS)
        result = _ap.recommend(p, execute, weights, document_types)
    return _compact.bounded(_an.draft(result, analysis, info, output_schema), MAX_RESULT_CHARS)


# ------------------------------------------------------------------ Databricks (KRUSGRAPH_PLATFORM=databricks) ------
# Draft only: unit-tested with Databricks mocked at its REST API, not yet run against a workspace (docs/DATABRICKS.md).

# Q2: Krusgraph Migrate (qlik_tools.py). The same three tools as the hosted server, their descriptions in
# qlik_tools.LOCAL_DOCS; here the load script, the expressions and the exported values stay on this machine.
from . import qlik_tools as _q  # noqa: E402


@_tool(_q.TITLES["qlik_plan"], RO)
@safe
@_q.bad_input
@_q.local_doc
def qlik_plan(script: _q.Script, schema: _q.LandedSchema = "dbo", count: _q.Count = False, tables: _q.TableNames = None,
              detail: _q.Detail = "summary") -> str:
    if not count:
        return _compact.bounded(_q.plan_answer(script, None, schema, tables, detail), MAX_RESULT_CHARS)
    with _connection(schema) as execute:
        return _compact.bounded(_q.plan_answer(script, execute, schema, tables, detail, dialect=_dialect()), MAX_RESULT_CHARS)


@_tool(_q.TITLES["qlik_measures_draft"], RO)
@safe
@_q.bad_input
@_q.local_doc
def qlik_measures_draft(measures: _q.Measures, script: _q.OptionalScript = None, tables: _q.TableNames = None,
                        tmdl: _q.Tmdl = False) -> str:
    return _compact.bounded(_q.measures_answer(measures, script, tables, tmdl), MAX_RESULT_CHARS)


@_tool(_q.TITLES["qlik_reconcile_draft"], RO)
@safe
@_q.bad_input
@_q.local_doc
def qlik_reconcile_draft(script: _q.Script, kpis: _q.Kpis, schema: _q.LandedSchema = "dbo", tolerance: _q.Tolerance = 0.005,
                         results: _q.Results = None, tables: _q.TableNames = None, confirmed: _q.Relationships = None) -> str:
    return _compact.bounded(_q.reconcile_answer(script, kpis, schema, tolerance, results, tables, confirmed), MAX_RESULT_CHARS)


def _validated(execute, p, max_items: int = 200) -> dict:
    return _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200)))


@_tool("Databricks: draft informational PRIMARY KEY / FOREIGN KEY constraints (nothing changed)", RO)
@safe
def databricks_constraints_draft(schema: str = "default", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                                 validate: bool = False, set_not_null: bool = False, max_items: int = 60) -> str:
    """The plan's keys and relationships as Unity Catalog informational constraints: ALTER TABLE ... ADD CONSTRAINT ...
    PRIMARY KEY / FOREIGN KEY for those not declared yet, each with its rule. validate=true runs validate_plan's counts
    first: RELY only where they hold, and a key the data contradicts is left out. A PRIMARY KEY needs NOT NULL columns;
    set_not_null=true adds ALTER COLUMN ... SET NOT NULL where the counts show no NULL. Returns the SQL; changes nothing."""
    refused = _databricks_only("databricks_constraints_draft")
    if refused:
        return refused
    from . import databricks_drafts as _dd
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        checked = _validated(execute, p, max_items) if validate else None
    out = _dd.constraints(p, _platform().catalog, checked, set_not_null=bool(set_not_null))
    out["summary"] = (f"{len([x for x in out['statements'] if x['kind'] != 'not_null'])} constraint(s) to add, {len(out['skipped'])} left out, "
                      f"{len(out['declared'])} already declared")
    out["note"] = "Draft only: unit-tested with Databricks mocked; not yet run against a workspace."
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Databricks: add informational constraints (dry run by default)", WRITE)
@safe
def create_databricks_constraints(schema: str = "default", keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                                  set_not_null: bool = False, dry_run: bool = True) -> str:
    """Add the informational PRIMARY KEY / FOREIGN KEY constraints of databricks_constraints_draft to the source tables
    through the SQL warehouse, after validate_plan's counts: RELY only where they hold, a key the data contradicts left
    out, SET NOT NULL only with set_not_null=true and only where there is no NULL. Only ADD; never DROP. dry_run=true
    (default) returns the statements. Needs ownership of each table."""
    refused = _databricks_only("create_databricks_constraints")
    if refused:
        return refused
    from . import databricks_drafts as _dd
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        out = _dd.constraints(p, _platform().catalog, _validated(execute, p), set_not_null=bool(set_not_null))
        out.pop("sql", None)
        out["dry_run"] = dry_run
        if dry_run or not out["statements"]:
            if not out["statements"]:
                out["note"] = "Nothing to add: every key and relationship is declared already, or left out with the reason."
            return _compact.bounded(out, MAX_RESULT_CHARS)
        applied: list = []
        out["applied"] = applied
        try:
            for st in out["statements"]:
                entry = {"statement": st["kind"], "table": st["table"], "name": st.get("name")}
                applied.append(entry)
                execute.statement(st["sql"])
                entry["status"] = "ok"
            out["result"] = {"status": "Succeeded", "statements": len(applied)}
        except Exception as e:  # noqa: BLE001 — explained, with what was applied before the failure
            from .errors import explain
            out.update(explain(e, "adding the constraints"))
        return _compact.bounded(out, MAX_RESULT_CHARS)


def _pipeline_draft(schema, silver_schema, gold_schema, order_by, keys, confirmed, tables, show_personal_data, name):
    from . import databricks_drafts as _dd
    p = _plan(schema, keys=keys, confirmed=confirmed)
    return _dd.pipeline(p, _platform().catalog, silver_schema, gold_schema, order_by, tables, bool(show_personal_data), name)


@_tool("Databricks: draft a Lakeflow pipeline for silver and gold (nothing created)", RO)
@safe
def databricks_pipeline_draft(schema: str = "default", silver_schema: str = "silver", gold_schema: str = "gold",
                              order_by: dict[str, str] | None = None, keys: dict[str, list[str]] | None = None,
                              confirmed: list[dict] | None = None, tables: list[str] | None = None, show_personal_data: bool = False,
                              name: str = "krusgraph") -> str:
    """The silver and gold rules of the Fabric notebooks as a Lakeflow pipeline in SQL (two notebooks in Databricks'
    source format): per table the latest row per key (by `order_by` {table: column}), the key and every reference as
    expectations that drop the row, clean tables in `silver_schema`, krusgraph_quarantine with each dropped row and its
    rule; one gold materialized view per fact table in `gold_schema` with the plan's keys and relationships as
    expectations. Never over a source table. Returns the notebooks and the pipeline settings; creates nothing."""
    refused = _databricks_only("databricks_pipeline_draft")
    if refused:
        return refused
    out = _pipeline_draft(schema, silver_schema, gold_schema, order_by, keys, confirmed, tables, show_personal_data, name)
    out["note"] = "Draft only: unit-tested, the SELECT logic run on SQLite; not yet run in Databricks."
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Databricks: create or update the Lakeflow pipeline (dry run by default)", WRITE)
@safe
def create_databricks_pipeline(name: str, schema: str = "default", silver_schema: str = "silver", gold_schema: str = "gold",
                               order_by: dict[str, str] | None = None, keys: dict[str, list[str]] | None = None,
                               confirmed: list[dict] | None = None, tables: list[str] | None = None, show_personal_data: bool = False,
                               dry_run: bool = True) -> str:
    """Write databricks_pipeline_draft's two notebooks to /Workspace/Users/<you>/krusgraph/<name> and create the pipeline
    `name` (serverless), or update the one of that name in place when all its code is in that folder. Starts no run and
    deletes nothing. dry_run=true (default) returns the notebooks and the REST calls it would make."""
    refused = _databricks_only("create_databricks_pipeline")
    if refused:
        return refused
    from .infer import PlanInputError
    if not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_-]{0,99}$", name or ""):
        raise PlanInputError("name: letters, digits, _ and -, up to 100 characters")
    out = _pipeline_draft(schema, silver_schema, gold_schema, order_by, keys, confirmed, tables, show_personal_data, name)
    out["dry_run"] = dry_run
    out["rest"] = ["GET /api/2.0/preview/scim/v2/Me (the folder under your user)", f"GET /api/2.0/pipelines?filter=name LIKE '{name}'",
                   "POST /api/2.0/workspace/mkdirs", "POST /api/2.0/workspace/import (silver, gold: SQL notebooks)",
                   "POST /api/2.0/pipelines, or PUT /api/2.0/pipelines/{id} for the pipeline of that name"]
    if dry_run:
        return _compact.bounded(out, MAX_RESULT_CHARS)
    plat = _platform()
    plat.check()
    out["result"] = _databricks.apply_pipeline(plat.rest(), name, out["settings"], out["files"])
    out["next"] = "Open the pipeline in Jobs & Pipelines and start an update; the first run builds silver, the quarantine and gold."
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Databricks: draft metric views (nothing created)", RO)
@safe
def databricks_metric_view_draft(schema: str = "default", metrics_schema: str = "krusgraph", keys: dict[str, list[str]] | None = None,
                                 confirmed: list[dict] | None = None, show_personal_data: bool = False, validate: bool = False) -> str:
    """One Unity Catalog metric view per fact table (CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML): the row
    count and the sums semantic_model_draft would suggest as measures, the fact's columns and those of the tables one
    many-to-one step away as fields (YAML key `fields`, formerly `dimensions`), those tables as joins. validate=true runs
    validate_plan's counts first: a join gets `rely: {at_most_one_match: true}` only where every reference finds a row
    and the referenced key is unique; every other join gets a comment with the reason (Databricks does not check that
    promise). Personal columns left out unless show_personal_data. Returns the YAML and the SQL; creates nothing."""
    refused = _databricks_only("databricks_metric_view_draft")
    if refused:
        return refused
    from . import databricks_drafts as _dd
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        checked = _validated(execute, p) if validate else None
    out = _dd.metric_views(p, _platform().catalog, metrics_schema, bool(show_personal_data), checked)
    out["note"] = "Draft only: unit-tested; not yet created in Databricks. Query with MEASURE(`<measure>`)."
    return _compact.bounded(out, MAX_RESULT_CHARS)


@_tool("Databricks: export a bundle (nothing created)", RO)
@safe
def export_databricks_bundle(schema: str = "default", name: str = "krusgraph", silver_schema: str = "silver", gold_schema: str = "gold",
                             views_schema: str = "krusgraph", metrics_schema: str = "krusgraph", keys: dict[str, list[str]] | None = None,
                             confirmed: list[dict] | None = None, validate: bool = False, show_personal_data: bool = False) -> str:
    """What the Databricks drafts would create, as a Declarative Automation Bundle (formerly Databricks Asset Bundle)
    folder for your own repository: databricks.yml, the pipeline and two jobs as resources, the pipeline notebooks, and
    the constraints, views and metric views as SQL files. validate=true runs the counts first, for RELY in the
    constraints and rely.at_most_one_match on the metric views' joins. Returns {path: content}; deploy it yourself with `databricks bundle deploy`."""
    refused = _databricks_only("export_databricks_bundle")
    if refused:
        return refused
    from . import databricks_drafts as _dd
    plat = _platform()
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        checked = _validated(execute, p) if validate else None
    pipe = _dd.pipeline(p, plat.catalog, silver_schema, gold_schema, None, None, bool(show_personal_data), name)
    cons = _dd.constraints(p, plat.catalog, checked)
    if views_schema.lower() == schema.lower():
        from .infer import PlanInputError
        raise PlanInputError(f"views_schema {views_schema!r} is the source schema; the views need a schema of their own")
    v = _views.statements(p, views_schema, _dialect())
    views_sql = "\n\n".join([v["schema_sql"] + ";"] + [f"-- {x['why']}\n{x['sql']};" for x in v["views"]]) + "\n"
    files = _dd.bundle(name, plat.catalog, pipe, cons, views_sql, _dd.metric_views(p, plat.catalog, metrics_schema, bool(show_personal_data), checked),
                       plat.host or "")
    return _compact.bounded({"files": files, "summary": p.summary().splitlines()[0] + f"; {len(files)} files",
                             "note": "Draft only: unit-tested; not yet deployed. `databricks bundle validate` checks it against your workspace."},
                            MAX_RESULT_CHARS)


@_tool("Databricks: lineage of a schema's tables from the system tables", RO)
@safe
def databricks_lineage(schema: str = "default", table: str | None = None, days: int = 90) -> str:
    """What read from or wrote to the schema's tables in the last `days` days, from system.access.table_lineage:
    source and target tables, and the notebook, job, pipeline, dashboard or query (entity_type, entity_id) behind each
    event. Needs access to the system catalog (an account admin enables and grants it). Read-only."""
    refused = _databricks_only("databricks_lineage")
    if refused:
        return refused
    plat = _platform()
    with _connection(schema) as execute:
        rows = _databricks.lineage(execute, plat.catalog, schema, max(1, min(int(days), 365)))
    full = f"{plat.catalog}.{schema}".lower()
    if table:
        t = f"{full}.{table}".lower()
        rows = [r for r in rows if str(r.get("source_table_full_name") or "").lower() == t or str(r.get("target_table_full_name") or "").lower() == t]
    downstream = sorted({str(r.get("target_table_full_name")) for r in rows
                         if str(r.get("source_table_full_name") or "").lower().startswith(full + ".") and r.get("target_table_full_name")})
    entities = sorted({f"{r.get('entity_type')} {r.get('entity_id')}" for r in rows if r.get("entity_type")})
    return _compact.bounded({"schema": full, "table": table, "days": days, "events": rows, "downstream_tables": downstream,
                             "entities": entities,
                             "note": "system.access.table_lineage holds a subset of read and write events (Databricks captures lineage "
                                     "where it can). Draft only: unit-tested; not yet run against a workspace."}, MAX_RESULT_CHARS)


# ------------------------------------------------------------------ Snowflake (KRUSGRAPH_PLATFORM=snowflake) -------
# PLAT1, Draft only: unit-tested with Snowflake mocked at its SQL API, never run against an account (docs/SNOWFLAKE.md).

@_tool("Snowflake: draft a semantic view as YAML (nothing created)", RO)
@safe
def snowflake_semantic_view_draft(schema: str = "PUBLIC", target_schema: str = "krusgraph", name: str | None = None,
                                  keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None,
                                  show_personal_data: bool = False, validate: bool = False, max_items: int = 60) -> str:
    """The plan as one Snowflake semantic view in YAML for SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML: every table with its
    key, columns as dimensions (dates as time dimensions), the sums semantic_model_draft would suggest as facts and
    metrics, a row count per fact table, and the relationships that point at a table's key, each with its rule. A
    semantic view joins along every relationship it lists. validate=true runs validate_plan's counts first and writes
    only the relationships whose count held (every row with a value found its row, the key it points at unique); the
    others are listed in a comment at the end of the YAML with rule, count and reason. Without it every relationship is
    written and marked "not counted". Personal columns left out unless show_personal_data. Returns the YAML,
    verify_sql (checks it, creates nothing) and create_sql; runs neither."""
    refused = _snowflake_only("snowflake_semantic_view_draft")
    if refused:
        return refused
    from . import snowflake_drafts as _sd
    with _connection(schema) as execute:
        p = _plan_on(execute, schema, keys, confirmed)
        checked = _validated(execute, p, max_items) if validate else None
    out = _sd.semantic_view(p, _platform().database or "", target_schema, name, bool(show_personal_data), validation=checked)
    out["summary"] = p.summary()
    out["note"] = ("Relationships: " + out["counts"] + ". Draft only: unit-tested with Snowflake mocked; never created in Snowflake. "
                   "Run verify_sql first: it checks the YAML against Snowflake's semantic view specification and creates nothing "
                   "(docs/SNOWFLAKE.md).")
    return _compact.bounded(out, MAX_RESULT_CHARS)


# ------------------------------------------------------------------ MG1: Snowflake or Databricks -> Fabric (dry run) ----
# Reads the source's metadata from files the customer exported on this machine; opens no Snowflake or Databricks
# connection. With fabric_schema it reads that schema over FABRIC_ODBC (read-only) for the after-landing checks.

@_tool("Plan a Snowflake or Databricks migration to Fabric (dry run)", RO)
@safe
def plan_migration(export: str, source: str, schema: str | None = None, target: str = "lakehouse",
                   fabric_schema: str | None = None, before: str | None = None, after: str | None = None,
                   detail: str = "summary", dry_run: bool = True) -> str:
    """A migration plan from Snowflake or Azure Databricks to Fabric, from metadata files the customer exported (the
    queries are in docs/MIGRATE-DATABRICKS-SNOWFLAKE.md): per table and view the Fabric target (Lakehouse or Warehouse),
    how it can land (mirroring, Copy job, rebuild, with the Microsoft page and its date), the column types that do not
    carry, and each view's SQL against Fabric T-SQL by fixed rules ("translated by rule", "no change needed" or
    "manual" with the construct and line). The declared PRIMARY/UNIQUE/FOREIGN KEY constraints become candidates with
    the rule "Snowflake metadata" or "Databricks metadata": declared, not enforced by the source, counted in the rows.
    export: a folder (or JSON file) on this machine; source: snowflake or databricks; fabric_schema: the landed schema
    in the FABRIC_ODBC source, to run validate_plan's checks and the after-landing counts there (read-only); before /
    after: saved results (metric,value CSV) of the counting queries. detail="full" adds the T-SQL drafts and the
    counting SQL. Creates nothing; dry_run=false is refused."""
    from . import migrate
    from .migrate import compare as _cmp
    from .schema import Schema
    if not dry_run:
        return json.dumps({"error": "plan_migration only plans: it creates nothing in Fabric, Snowflake or Databricks",
                           "kind": "unsupported", "hint": "call it with dry_run=true (the default)"})
    kw = {}
    if before and str(source).lower() not in ("snowflake", "databricks"):   # DBPATH1: before may be the counting script's result
        from pathlib import Path
        from .migrate import dbcount
        if Path(before).is_file() and b"krusgraph-count-" in Path(before).read_bytes().replace(b"\0", b""):
            kw, before = {"counts": Path(before)}, None
    kw.update(before=_cmp.read_results(before) if before else None, after=_cmp.read_results(after) if after else None)
    if fabric_schema and (_is_databricks() or _is_snowflake()):
        return json.dumps(_platform().unsupported("plan_migration").answer(), indent=2)
    if fabric_schema:
        with _connection(fabric_schema) as execute:
            out = migrate.plan_migration(export, source, schema, target, fabric_schema=Schema.from_sql(execute, fabric_schema),
                                         fabric_execute=execute, fabric_schema_name=fabric_schema,
                                         fabric_item=getattr(execute, "source_item", None), **kw)
    else:
        out = migrate.plan_migration(export, source, schema, target, **kw)
    r = dict(out["report"])
    if _evidence.pick_detail(detail) == "summary":
        from .migration_tools import summary_views                      # MIGHOST1: the hosted tools give the same summary
        r["views"] = summary_views(r["views"])
        r["after_landing"] = {k: v for k, v in r["after_landing"].items() if not k.endswith("_sql")} | {
            "sql": "detail=\"full\" returns the two counting queries"}
        r.pop("report_markdown", None)
        if "semantic_layer" in r:                                      # OSSMIG1: the draft's files are left to detail="full"
            r["semantic_layer"] = migrate.to_model.short(r["semantic_layer"], False)
        if "count_before_move" in r:                                   # DBPATH1 (KRUSGRAPH_DB_EXPORT)
            r["count_before_move"] = _counts_in_short(r["count_before_move"])
    return json.dumps(r, indent=2, default=str)


def _counts_in_short(c: dict) -> dict:
    """The counting script's text is left to detail="full"; what each part reads stays."""
    s = {k: v for k, v in c["script"].items() if k != "sql"}
    s["apart"] = [{k: v for k, v in x.items() if k != "sql"} for x in s["apart"]]
    return {**c, "script": {**s, "sql": "detail=\"full\" returns the script"}}


def main(argv: list[str] | None = None) -> None:
    """F1: --help and --version answer and return (docs/LOCAL.md's install step runs --help); they used to start the
    stdio server, which waits on stdin and prints nothing. Anything else starts the server as before."""
    import sys
    args = sys.argv[1:] if argv is None else argv
    if any(a in ("-h", "--help") for a in args):
        print(USAGE)
        return
    if any(a in ("-V", "--version") for a in args):
        from importlib.metadata import PackageNotFoundError, version
        try:
            print("fabric-backend-mcp", version("fabric-backend"))
        except PackageNotFoundError:
            print("fabric-backend-mcp (version unknown: not installed as a package)")
        return
    mcp.run()


if __name__ == "__main__":
    main()
