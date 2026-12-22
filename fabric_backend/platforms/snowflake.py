"""The Snowflake adapter (round PLAT1, 22 December 2026). Draft only: unit-tested with Snowflake mocked at its SQL API
(tests/snowflake_support.py), never run against a Snowflake account. Used by the local stdio server only
(KRUSGRAPH_PLATFORM=snowflake); the hosted server and its Entra sign-in are unchanged and read Fabric.

1. Read: one database's INFORMATION_SCHEMA.COLUMNS for tables, columns and types, and the declared PRIMARY KEY and
   FOREIGN KEY constraints, which Snowflake records but does not enforce on standard tables. Snowflake's
   INFORMATION_SCHEMA has TABLE_CONSTRAINTS and REFERENTIAL_CONSTRAINTS but no view with a constraint's columns
   (no KEY_COLUMN_USAGE), so the columns come from SHOW PRIMARY KEYS and SHOW IMPORTED KEYS in the schema, turned into
   the rows schema.Schema.from_information_schema reads; declared keys become K0 and R0 exactly as a Fabric warehouse's.
   Because they are not enforced, validate_plan's counts are what says whether they hold.
2. Run SQL: the SQL API v2 (POST /api/v2/statements; a 202 answer is polled at its statementStatusUrl, a statement
   that runs longer than QUERY_TIMEOUT is cancelled at /api/v2/statements/{handle}/cancel; further partitions are read
   with ?partition=n), in Snowflake SQL (dialects.SNOWFLAKE). Plain HTTPS like the other adapters; no Snowflake driver.
   Values arrive as strings and are typed from resultSetMetaData.rowType.
3. Build, as drafts: views (views.py with dialects.SNOWFLAKE), the dbt sources file (database is the Snowflake
   database), and a semantic view as YAML for SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML (snowflake_drafts.py). Nothing is
   created except by create_views with dry_run=false.

Sign-in, from the environment or the operating system's keychain (the `keyring` package, service "krusgraph"), never
from a file in a repository:
  key-pair JWT  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PRIVATE_KEY_PATH (a PKCS#8 PEM file on this machine),
                SNOWFLAKE_PRIVATE_KEY_PASSPHRASE when the key is encrypted; the JWT is signed here (RS256) and renewed
                before its hour runs out. Header X-Snowflake-Authorization-Token-Type: KEYPAIR_JWT.
  OAuth         SNOWFLAKE_OAUTH_TOKEN, an access token got from the account's OAuth integration; X-...-Token-Type: OAUTH.
                Krusgraph does not refresh it.
SNOWFLAKE_DATABASE names the database, SNOWFLAKE_WAREHOUSE the warehouse that runs the queries, SNOWFLAKE_ROLE the role
(optional), SNOWFLAKE_HOST the account URL when it is not https://<account>.snowflakecomputing.com.

Snowflake's documentation could not be opened from the environment this was written in; what each piece rests on and
what is not confirmed is in docs/SNOWFLAKE.md. Krusgraph is independent and not affiliated with Snowflake.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import json
import os
import re
import time

from ..dialects import SNOWFLAKE
from ..errors import PlatformError
from ..schema import Schema
from .base import Builder, Platform, Unsupported, connection

QUERY_TIMEOUT = 120          # seconds a statement may take before it is cancelled (a resuming warehouse included)
POLL_SECONDS = 1.0
JWT_LIFETIME = 59 * 60       # Snowflake accepts a key-pair JWT for at most one hour
JWT_RENEW = 50 * 60
TOKEN_TYPE_HEADER = "X-Snowflake-Authorization-Token-Type"

COLUMNS_SQL = """
SELECT TABLE_SCHEMA AS table_schema, TABLE_NAME AS table_name, COLUMN_NAME AS column_name, DATA_TYPE AS data_type,
       NUMERIC_PRECISION AS numeric_precision, NUMERIC_SCALE AS numeric_scale, ORDINAL_POSITION AS ordinal_position,
       IS_NULLABLE AS is_nullable
FROM {database}.INFORMATION_SCHEMA.COLUMNS
WHERE UPPER(TABLE_SCHEMA) = UPPER('{schema}')
ORDER BY TABLE_NAME, ORDINAL_POSITION
"""
PRIMARY_KEYS_SQL = "SHOW PRIMARY KEYS IN SCHEMA {schema}"
IMPORTED_KEYS_SQL = "SHOW IMPORTED KEYS IN SCHEMA {schema}"

# Snowflake's DATA_TYPE in INFORMATION_SCHEMA.COLUMNS is the type's name (NUMBER, TEXT, FLOAT, DATE, TIMESTAMP_NTZ,
# BOOLEAN, ...); the engine's type families read the SQL spelling, so NUMBER gets its precision and scale.
_DATE_TYPES = {"date"}
_TS_TYPES = {"timestamp_ntz", "timestamp_ltz", "timestamp_tz", "timestamp"}


def type_spelling(data_type, precision=None, scale=None) -> str:
    t = str(data_type or "").strip().lower()
    if t in ("number", "decimal", "numeric") and precision is not None:
        return f"number({int(precision)},{int(scale or 0)})"
    return t or "unknown"


# ------------------------------------------------------------------ sign-in ----------------------------------------

def secret(name: str) -> str:
    """A setting that may be secret: the environment first, then the keychain (`keyring`, service "krusgraph", the
    setting's name as the user name). Empty when neither has it. Never read from or written to a file here."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    try:
        import keyring  # noqa: PLC0415 — optional
    except ImportError:
        return ""
    try:
        return (keyring.get_password("krusgraph", name) or "").strip()
    except Exception:  # noqa: BLE001 — a locked or missing keychain is the same as no value
        return ""


def account_for_jwt(account: str) -> str:
    """The account part of the JWT's claims: upper case; an account locator given with its region (xy12345.us-east-2.aws)
    is the locator alone; an organisation-account name (myorg-myaccount) stays as it is."""
    return str(account).strip().upper().split(".")[0]


def public_key_fingerprint(private_key) -> str:
    """SHA256:<base64 of the SHA-256 of the public key in DER SubjectPublicKeyInfo form>, the fingerprint Snowflake
    records in the user's RSA_PUBLIC_KEY_FP."""
    from cryptography.hazmat.primitives import serialization
    der = private_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return "SHA256:" + base64.b64encode(hashlib.sha256(der).digest()).decode()


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_jwt(account: str, user: str, private_key, now: float | None = None) -> str:
    """A key-pair JWT (RS256): iss = ACCOUNT.USER.SHA256:<fingerprint>, sub = ACCOUNT.USER, iat and exp (under an hour)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    now = int(time.time() if now is None else now)
    qualified = f"{account_for_jwt(account)}.{str(user).strip().upper()}"
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {"iss": f"{qualified}.{public_key_fingerprint(private_key)}", "sub": qualified, "iat": now, "exp": now + JWT_LIFETIME}
    signing = _b64url(json.dumps(header, separators=(",", ":")).encode()) + "." + _b64url(json.dumps(claims, separators=(",", ":")).encode())
    sig = private_key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
    return signing + "." + _b64url(sig)


def load_private_key(path: str, passphrase: str = ""):
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError as e:
        raise PlatformError("server_config", "Key-pair sign-in to Snowflake signs a JWT with the `cryptography` package, which is not "
                            "installed.", "pip install cryptography requests (docs/SNOWFLAKE.md), or sign in with SNOWFLAKE_OAUTH_TOKEN.") from e
    try:
        with open(os.path.expanduser(path), "rb") as fh:
            data = fh.read()
        return serialization.load_pem_private_key(data, password=passphrase.encode() if passphrase else None)
    except (OSError, ValueError, TypeError) as e:
        raise PlatformError("sign_in", f"The private key in SNOWFLAKE_PRIVATE_KEY_PATH could not be read: {type(e).__name__}.",
                            "Point SNOWFLAKE_PRIVATE_KEY_PATH at the PKCS#8 PEM file (rsa_key.p8) and set "
                            "SNOWFLAKE_PRIVATE_KEY_PASSPHRASE when it is encrypted.") from None


def env_auth():
    """headers() for the SQL API from the environment or the keychain: OAuth when SNOWFLAKE_OAUTH_TOKEN is there, else a
    key-pair JWT, renewed before it expires."""
    token = secret("SNOWFLAKE_OAUTH_TOKEN")
    if token:
        return lambda: {"Authorization": f"Bearer {token}", TOKEN_TYPE_HEADER: "OAUTH"}
    account, user = os.environ.get("SNOWFLAKE_ACCOUNT", "").strip(), os.environ.get("SNOWFLAKE_USER", "").strip()
    path = os.environ.get("SNOWFLAKE_PRIVATE_KEY_PATH", "").strip()
    missing = [n for n, v in (("SNOWFLAKE_ACCOUNT", account), ("SNOWFLAKE_USER", user), ("SNOWFLAKE_PRIVATE_KEY_PATH", path)) if not v]
    if missing:
        raise PlatformError("sign_in", f"No Snowflake sign-in: {', '.join(missing)} not set and no SNOWFLAKE_OAUTH_TOKEN.",
                            "Set SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER and SNOWFLAKE_PRIVATE_KEY_PATH for key-pair sign-in, or "
                            "SNOWFLAKE_OAUTH_TOKEN, in the MCP client's configuration or the keychain (docs/SNOWFLAKE.md).")
    key = load_private_key(path, secret("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE"))
    state = {"jwt": "", "at": 0.0}

    def headers() -> dict:
        if not state["jwt"] or time.time() - state["at"] > JWT_RENEW:
            state["at"] = time.time()
            state["jwt"] = make_jwt(account, user, key, state["at"])
        return {"Authorization": f"Bearer {state['jwt']}", TOKEN_TYPE_HEADER: "KEYPAIR_JWT"}
    return headers


# ------------------------------------------------------------------ the SQL API ------------------------------------

def _http_error(r, where: str) -> PlatformError:
    try:
        body = r.json() or {}
    except ValueError:
        body = {}
    code = str(body.get("code") or "")
    msg = str(body.get("message") or getattr(r, "text", "") or "")[:400]
    status = getattr(r, "status_code", 0)
    low = msg.lower()
    if status == 401:
        return PlatformError("sign_in", f"Snowflake did not accept the sign-in for {where} (HTTP 401{': ' + msg if msg else ''}).",
                             "Check SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER, that the user's RSA_PUBLIC_KEY matches the private key, or "
                             "get a new SNOWFLAKE_OAUTH_TOKEN.")
    if status == 403:
        return PlatformError("no_access", f"Snowflake refused {where} (HTTP 403{': ' + msg if msg else ''}).",
                             "The role needs USAGE on the warehouse, the database and the schema, and SELECT on the tables.")
    if status == 404:
        return PlatformError("not_found", f"Snowflake found nothing for {where} (HTTP 404).",
                             "Check SNOWFLAKE_ACCOUNT or SNOWFLAKE_HOST: the URL is https://<account identifier>.snowflakecomputing.com.")
    if status == 429:
        return PlatformError("throttled", f"Snowflake is rate-limiting {where} (HTTP 429).", "Wait a little and try again.")
    if status == 422 or code:
        if "does not exist or not authorized" in low:
            kind = "schema_not_found" if ("schema" in low or "database" in low) else "table_not_found"
            return PlatformError(kind, f"Snowflake has no such object, or the role may not see it, for {where}: {msg}",
                                 "list_tables shows the tables; check SNOWFLAKE_DATABASE, the schema name and SNOWFLAKE_ROLE.")
        if "invalid identifier" in low:
            return PlatformError("column_not_found", f"Snowflake has no such column for {where}: {msg}",
                                 "Check the column names: the keys you passed must exist in the table.")
        if "insufficient privileges" in low:
            return PlatformError("no_access", f"Snowflake refused {where}: {msg}",
                                 "The role needs SELECT on the tables; creating views needs CREATE VIEW on the views' schema.")
        if "warehouse" in low and ("no active" in low or "suspended" in low or "does not exist" in low):
            return PlatformError("server_config", f"Snowflake has no warehouse to run {where}: {msg}",
                                 "Set SNOWFLAKE_WAREHOUSE to a warehouse the role may use.")
        return PlatformError("sql_error", f"Snowflake answered with an error for {where}{' (' + code + ')' if code else ''}: {msg}",
                             "Check the message above.")
    if status >= 500:
        return PlatformError("unreachable", f"Snowflake answered HTTP {status} for {where}.", "Try again in a few minutes.")
    return PlatformError("sql_error", f"Snowflake answered HTTP {status} for {where}.", "Check the message above.")


def _typed(value, col: dict):
    """A JSON string from the SQL API as a Python value, by its rowType entry. FIXED with scale 0 is an int, with a
    scale a float; DATE is days since 1970-01-01; TIMESTAMP_* is seconds since 1970-01-01 with a fraction (and, for
    TIMESTAMP_TZ, an offset after a space), shown as ISO text."""
    if value is None:
        return None
    t = str(col.get("type") or "").lower()
    try:
        if t == "fixed":
            return int(value) if not col.get("scale") else float(value)
        if t == "real":
            return float(value)
        if t == "boolean":
            return str(value).lower() in ("true", "1")
        if t == "date":
            return (_dt.date(1970, 1, 1) + _dt.timedelta(days=int(value))).isoformat()
        if t.startswith("timestamp"):
            secs = float(str(value).split()[0])
            return (_dt.datetime(1970, 1, 1) + _dt.timedelta(seconds=secs)).isoformat()
    except (TypeError, ValueError, OverflowError):
        return value
    return value


_ALIAS = re.compile(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\b", re.I)


def result_names(sql: str, names: list[str]) -> list[str]:
    """Snowflake stores an unquoted alias in upper case (AS n comes back as N). The engine reads its own aliases as it
    wrote them, so a result column whose name is the upper case of an unquoted alias in the statement gets that alias
    back. Quoted names ("customer_id") come back as written and are left alone; so is the output of SHOW, which
    Snowflake names in lower case."""
    written = {}
    for a in _ALIAS.findall(sql):
        written.setdefault(a.upper(), a)
    return [written.get(n, n) if n == n.upper() else n for n in names]


class StatementClient:
    """One warehouse through the SQL API v2. `headers` returns the sign-in headers (env_auth)."""

    def __init__(self, host: str, headers, database: str | None, warehouse: str | None, role: str | None = None,
                 timeout: float = QUERY_TIMEOUT, poll_seconds: float = POLL_SECONDS):
        self.host, self.headers = host.rstrip("/"), headers
        self.database, self.warehouse, self.role = database, warehouse, role
        self.timeout, self.poll_seconds = timeout, poll_seconds

    def _headers(self) -> dict:
        return {**self.headers(), "Content-Type": "application/json", "Accept": "application/json", "User-Agent": "krusgraph"}

    def _get(self, url: str, where: str, params: dict | None = None):
        import requests
        return requests.get(url, headers=self._headers(), params=params, timeout=60)

    def run(self, sql: str, where: str = "the statement") -> list[dict]:
        import requests
        body = {"statement": sql, "timeout": int(self.timeout)}
        for key, value in (("database", self.database), ("warehouse", self.warehouse), ("role", self.role)):
            if value:
                body[key] = value
        r = requests.post(f"{self.host}/api/v2/statements", headers=self._headers(), json=body, timeout=60)
        started = time.monotonic()
        while getattr(r, "status_code", 200) == 202:
            resp = r.json() or {}
            handle = resp.get("statementHandle") or ""
            if time.monotonic() - started > self.timeout:
                try:
                    requests.post(f"{self.host}/api/v2/statements/{handle}/cancel", headers=self._headers(), timeout=30)
                finally:
                    raise PlatformError("timeout", f"Snowflake did not finish {where} in {int(self.timeout)} seconds; the statement was "
                                        "cancelled.", "A suspended warehouse takes a moment to resume: try again, or use a larger warehouse.")
            time.sleep(self.poll_seconds)
            url = resp.get("statementStatusUrl") or f"/api/v2/statements/{handle}"
            r = self._get(self.host + url if url.startswith("/") else url, where)
        if getattr(r, "status_code", 200) >= 400:
            raise _http_error(r, where)
        resp = r.json() or {}
        meta = resp.get("resultSetMetaData") or {}
        cols = meta.get("rowType") or []
        names = result_names(sql, [str(c.get("name")) for c in cols])
        rows = [{n: _typed(v, c) for n, c, v in zip(names, cols, values)} for values in resp.get("data") or []]
        handle = resp.get("statementHandle")
        for i in range(1, len(meta.get("partitionInfo") or [])):
            part = self._get(f"{self.host}/api/v2/statements/{handle}", where, params={"partition": i})
            if getattr(part, "status_code", 200) >= 400:
                raise _http_error(part, where)
            rows += [{n: _typed(v, c) for n, c, v in zip(names, cols, values)} for values in (part.json() or {}).get("data") or []]
        return rows


def connect(host: str, headers, database: str | None, warehouse: str | None, role: str | None = None, timeout: float = QUERY_TIMEOUT):
    """The engine's connection over one warehouse: rows as dicts, DDL through the same API (`.statement`, one statement
    per request), Snowflake SQL with the database bound for three-part names."""
    client = StatementClient(host, headers, database, warehouse, role, timeout)

    def execute(sql: str):
        return client.run(sql, "a query")

    def statement(sql: str) -> None:
        client.run(sql, "a statement")
    return connection(execute, dialect=SNOWFLAKE.with_catalog(database), statement=statement, client=client)


# ------------------------------------------------------------------ reading INFORMATION_SCHEMA ---------------------

_NAME = re.compile(r"^[A-Za-z0-9_$][A-Za-z0-9_$-]{0,254}$")


def _literal(text: str) -> str:
    from ..infer import PlanInputError
    if not _NAME.match(str(text)):
        raise PlanInputError(f"{text!r}: on Snowflake the tools take a schema name of letters, digits, _, $ and - (give the schema "
                             "without the database; the database is SNOWFLAKE_DATABASE)")
    return str(text)


def _lower_keys(row: dict) -> dict:
    return {str(k).lower(): v for k, v in row.items()}


def key_rows(primary: list[dict], imported: list[dict], schema: str, database: str) -> list[dict]:
    """SHOW PRIMARY KEYS / SHOW IMPORTED KEYS output as the rows schema.KEYS_SQL gives on Fabric. A foreign key whose
    parent is in another database or schema keeps that in ref_schema, so the reader leaves it out."""
    out = []
    for r in map(_lower_keys, primary):
        if str(r.get("schema_name") or schema) != schema:
            continue
        out.append({"table_name": r.get("table_name"), "constraint_type": "PRIMARY KEY", "column_name": r.get("column_name"),
                    "ordinal_position": int(r.get("key_sequence") or 0), "constraint_name": r.get("constraint_name") or "",
                    "ref_table": None, "ref_column": None, "ref_schema": None})
    for r in map(_lower_keys, imported):
        if str(r.get("fk_schema_name") or schema) != schema:
            continue
        same = str(r.get("pk_database_name") or database) == database
        ref_schema = r.get("pk_schema_name") if same else f"{r.get('pk_database_name')}.{r.get('pk_schema_name')}"
        out.append({"table_name": r.get("fk_table_name"), "constraint_type": "FOREIGN KEY", "column_name": r.get("fk_column_name"),
                    "ordinal_position": int(r.get("key_sequence") or 0),
                    "constraint_name": r.get("fk_name") or f"{r.get('fk_table_name')}_{r.get('pk_table_name')}_fk",
                    "ref_table": r.get("pk_table_name"), "ref_column": r.get("pk_column_name"), "ref_schema": ref_schema})
    out.sort(key=lambda r: (str(r["table_name"]), str(r["constraint_name"]), r["ordinal_position"]))
    return out


def read_schema(execute, schema: str, database: str) -> Schema:
    """Tables and columns of database.schema with the declared (not enforced) PRIMARY KEY / FOREIGN KEY constraints as
    K0/R0. When SHOW ... KEYS is refused the plan comes from names, as a lakehouse's does."""
    from ..errors import SchemaEmpty
    from ..infer import PlanInputError
    if "." in str(schema):
        raise PlanInputError(f"schema {schema!r}: give the schema without the database; the database is SNOWFLAKE_DATABASE ({database})")
    db = SNOWFLAKE.quote(database)
    columns = list(execute(COLUMNS_SQL.format(database=db, schema=_literal(schema))))
    if not columns:
        raise SchemaEmpty(f"Schema {schema!r} has no tables in database {database!r}, or none the role may see.")
    rows = []
    for row in map(_lower_keys, columns):
        rows.append({**row, "data_type": type_spelling(row.get("data_type"), row.get("numeric_precision"), row.get("numeric_scale"))})
    exact = next((str(r["table_schema"]) for r in rows if str(r["table_schema"]) == schema), str(rows[0]["table_schema"]))
    target = SNOWFLAKE.with_catalog(database).schema(exact)
    try:
        keys = key_rows(list(execute(PRIMARY_KEYS_SQL.format(schema=target))), list(execute(IMPORTED_KEYS_SQL.format(schema=target))),
                        exact, database)
    except PlatformError as e:
        if e.kind in ("sign_in", "timeout"):
            raise
        keys = []
    s = Schema.from_information_schema(rows, keys, schema=schema)
    nullable = {(str(r.get("table_name")).lower(), str(r.get("column_name")).lower()): str(r.get("is_nullable") or "").upper() for r in rows}
    for t in s:
        for c in t.columns:
            flag = nullable.get((t.name.lower(), c.name.lower()))
            c.nullable = None if flag not in ("YES", "NO") else flag == "YES"
    return s


# ------------------------------------------------------------------ the platform ------------------------------------

BUILDERS = (
    Builder("views in a schema of their own (Snowflake SQL)", "create_views", "create_views", "views.py with dialects.SNOWFLAKE",
            "USAGE on the database, CREATE SCHEMA when the views' schema is new, CREATE VIEW on it"),
    Builder("dbt sources file with tests", "dbt_schema", None, "dbt.py (database is the Snowflake database)"),
    Builder("semantic view (YAML for SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML)", "snowflake_semantic_view_draft", None, "snowflake_drafts.py",
            "CREATE SEMANTIC VIEW on the target schema, to create it yourself"),
)

TOOLS = {
    "list_tables": ("Draft only", "INFORMATION_SCHEMA.COLUMNS of SNOWFLAKE_DATABASE"),
    "plan_backend": ("Draft only", "inference on names; declared (not enforced) PRIMARY KEY / FOREIGN KEY constraints are K0 / R0"),
    "validate_plan": ("Draft only", "the counting queries in Snowflake SQL on SNOWFLAKE_WAREHOUSE"),
    "review_plan": ("Draft only", "the review file over the Snowflake plan; with validate=true the counts from the warehouse"),
    "sample_rows": ("Draft only", "LIMIT n in Snowflake SQL; personal columns by name are masked"),
    "join_path": ("Draft only", "the chain with Snowflake SQL (three-part names, LIMIT)"),
    "data_dictionary": ("Draft only", "as on Fabric, from the Snowflake schema"),
    "dbt_schema": ("Draft only", "database is the Snowflake database, as dbt-snowflake reads it"),
    "analyze_schema": ("Draft only", "as on Fabric"),
    "suggest_relationships": ("Draft only", "inclusion counts in Snowflake SQL"),
    "create_views": ("Draft only", "CREATE OR REPLACE VIEW ... COMMENT = in a schema of their own; dry run by default"),
    "snowflake_semantic_view_draft": ("Draft only", "a semantic view as YAML, with the call that checks it (verify only)"),
}
_MIRROR = "With the database mirrored into Fabric (a Fabric mirrored Snowflake database), the hosted server builds it there."
NOT_ON_SNOWFLAKE = {
    "create_backend": ("an API for GraphQL item is a Fabric object", _MIRROR),
    "rayfin_connector": ("Rayfin connectors read Fabric items", _MIRROR),
    "ontology_draft": ("a Fabric IQ ontology binds to tables of a Fabric item", _MIRROR),
    "semantic_model_draft": ("a Power BI semantic model in Direct Lake mode reads a Fabric SQL analytics endpoint",
                             "snowflake_semantic_view_draft gives Snowflake's own semantic view from the same plan."),
    "silver_notebook_draft": ("the silver notebook is a Fabric notebook for a lakehouse", _MIRROR),
    "analysis_plan": ("its counting statements are written for the Fabric SQL analytics endpoint and SQL Server", _MIRROR),
    "analysis_notebook_draft": ("the analysis notebook is a Fabric notebook for a lakehouse", _MIRROR),
    "answer_query_draft": ("the drafted query is T-SQL; a Snowflake SQL version is Planned",
                           "join_path gives the joins in Snowflake SQL for the same tables."),
    "plan_migration": ("its after-landing counts read the Fabric side, and this server reads Snowflake",
                       "Call plan_migration without fabric_schema here (it reads only the exported files)."),
}


class SnowflakePlatform(Platform):
    name = "snowflake"
    title = "Snowflake (INFORMATION_SCHEMA, SQL API v2)"
    dialect = SNOWFLAKE
    builders = BUILDERS

    def __init__(self, database: str | None = None, warehouse: str | None = None, account: str | None = None, host: str | None = None,
                 role: str | None = None):
        self.database, self.warehouse, self.account, self.role = database, warehouse, account, role
        self.host = host or (f"https://{account}.snowflakecomputing.com" if account else None)
        self.catalog = database                                  # the front ends read .catalog for three-part names

    @classmethod
    def from_env(cls) -> "SnowflakePlatform":
        def env(n):
            return os.environ.get(n, "").strip() or None
        return cls(env("SNOWFLAKE_DATABASE"), env("SNOWFLAKE_WAREHOUSE"), env("SNOWFLAKE_ACCOUNT"), env("SNOWFLAKE_HOST"), env("SNOWFLAKE_ROLE"))

    def check(self) -> None:
        missing = [n for n, v in (("SNOWFLAKE_DATABASE", self.database), ("SNOWFLAKE_WAREHOUSE", self.warehouse),
                                  ("SNOWFLAKE_ACCOUNT or SNOWFLAKE_HOST", self.host)) if not v]
        if missing:
            raise PlatformError("server_config", f"{' and '.join(missing)} {'is' if len(missing) == 1 else 'are'} not set: the Snowflake adapter "
                                "needs the account, the database to read and the warehouse that runs the queries.",
                                "Set them in the MCP client's configuration; docs/SNOWFLAKE.md has an example.")

    def connect(self, headers=None, host: str | None = None):
        self.check()
        return connect(host or self.host or "", headers or env_auth(), self.database, self.warehouse, self.role)

    def read_schema(self, execute, schema: str) -> Schema:
        return read_schema(execute, schema, self.database or "")

    def unsupported(self, tool: str) -> Unsupported | None:
        if tool in NOT_ON_SNOWFLAKE:
            why, hint = NOT_ON_SNOWFLAKE[tool]
            return Unsupported(f"{tool} does not apply on Snowflake: {why}.", hint)
        return None
