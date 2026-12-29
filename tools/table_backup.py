#!/usr/bin/env python3
"""BCDR2 (4 December 2026): export the Azure Table Storage tables Krusgraph uses to JSON Lines, and restore them.

Run by the maintainer with his own credentials, or by .github/workflows/table-backup.yml with its own identity. No
credential is ever read from or written to the repository. docs/BCDR-REHEARSAL.md uses it to rebuild the service in a
second region; docs/BCDR.md says what it covers.

    python3 tools/table_backup.py list                          # the tables the code reads, and which are set here
    python3 tools/table_backup.py export --out DIR [--dry-run]  # every table that is set -> DIR/*.jsonl + manifest.json
    python3 tools/table_backup.py restore --from DIR [--dry-run] [--replace] [--create-table]
                                          [--table-url SETTING=https://<account>.table.core.windows.net/<table>]

Which tables. Not a list typed in here: `list` and `export` read the server's own source (every .py file under
fabric_backend/) for the environment variables it reads a table address from
(`os.environ.get("KRUSGRAPH_..._STORE" | "KRUSGRAPH_..._TABLE")`): today KRUSGRAPH_REGISTRATION_STORE (the client
registration's records, the editor's operations, the chat's flow state, the demo capacity's times, the usage counts),
KRUSGRAPH_ENTITLEMENTS_TABLE and KRUSGRAPH_MARKETPLACE_TABLE (the Marketplace subscriptions), and
KRUSGRAPH_MARKETPLACE_STORE, which is only ever `memory` and so never exported. Their values come from this shell's environment, the same names the container app has; a value
that is not a table address (`memory`, unset) is skipped. Two settings with the same address are exported once.

What is left out. The partitions in SKIP: the sign-in records that carry Microsoft's tokens (encrypted, but a backup
should not hold them at all; a sign-in replaces them), and short-lived state that is worthless after a restore (a
background operation lives two days, a chat's flow four hours). They are excluded in the query itself, so those rows
never leave the table. Everything else is exported, including a partition this file does not know.

Credentials, in this order:
  AZURE_STORAGE_CONNECTION_STRING  a connection string (AccountName, AccountKey, TableEndpoint or EndpointSuffix), used
                                   for the table whose account it names: an emulator, or an account with shared keys on.
                                   Krusgraph's own account has shared keys off, so it is not used there.
  azure.identity                   DefaultAzureCredential, when the package is installed.
  az                               `az account get-access-token --resource https://storage.azure.com` (Cloud Shell, or
                                   GitHub Actions after azure/login). The token is never printed.
Roles: "Storage Table Data Reader" on each table to export; "Storage Table Data Contributor" to restore (and to create a
missing table with --create-table).

Restore is idempotent. By default an entity is inserted only when the table has none with its keys (an existing one is
kept, so a newer record is never overwritten by an older backup); --replace overwrites instead. Records whose `exp` has
passed are not restored. Run it twice and the second run inserts nothing.

--dry-run makes no network call and needs no credential: it says what would be read or written.

Output names settings, tables and counts, never an account key, a token, an entity or a storage account's address, so
the GitHub Actions log of this public repository shows nothing of the data. Only the standard library.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from email.utils import formatdate
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "fabric_backend"
FORMAT = "krusgraph-table-backup/1"
STORAGE_RESOURCE = "https://storage.azure.com"
X_MS_VERSION = "2019-02-02"                  # the version registration_store.TableStore uses
PAGE = 1000                                  # Query Entities returns at most 1000 per page

# partition -> why it is not exported. Partition names are unique across Krusgraph's tables (registration_store.KINDS,
# usage_metrics.PARTITION, marketplace.PARTITION/OP_PARTITION, billing.PARTITION, entitlements' "tenant").
SKIP = {
    "txn": "a sign-in in progress with its PKCE verifier; 10 minutes",
    "code": "an authorization code with Microsoft's tokens, encrypted; 60 seconds",
    "used": "a redeemed code's marker; 10 minutes",
    "family": "a refresh token's line with Microsoft's refresh token, encrypted; a sign-in replaces it",
    "op": "a background operation of the editor; 2 days, and a lost Create is adopted through outputs.json",
    "flow": "the chat's guided-path state; 4 hours",
    "orglog": "the operator's row per organisation (org_log.py); left out so that a deleted row is not kept in a backup",
}
# partitions that are exported, and what they hold (tests check every partition the code writes is in one of the two)
KEEP = {
    "consent": "a user approved a client for a redirect address (keyed hash, client id and name, address, date); 180 days",
    "democap": "the demo capacity's last use and wake-ups; times only",
    "usage": "the usage counts per day; salted hashes and counts",
    "marketplace": "Marketplace subscriptions per tenant (off in the live configuration)",
    "marketplace-op": "Marketplace operations received (off in the live configuration)",
    "trial": "trial start and end per tenant (off in the live configuration)",
    "tenant": "entitlements per tenant (off in the live configuration)",
}
_SETTING = re.compile(r"""os\.environ(?:\.get\(\s*|\[\s*)["'](KRUSGRAPH_[A-Z0-9_]*(?:_STORE|_TABLE))["']""")
_DROP = ("odata.", "Timestamp")              # service metadata: the ETag, the type, Timestamp (the service sets it)


class BackupError(RuntimeError):
    """Something the person running the tool has to fix; the message says what, never a value of a credential."""


# ---- which tables -------------------------------------------------------------------------------------------------

def table_settings(source: Path = SOURCE) -> dict[str, list[str]]:
    """{environment variable: [modules that read it]} for every variable the server reads a table address from."""
    found: dict[str, list[str]] = {}
    for path in sorted(source.rglob("*.py")):
        for name in sorted(set(_SETTING.findall(path.read_text(encoding="utf-8")))):
            found.setdefault(name, []).append(path.relative_to(source).as_posix())
    return found


def parse_table_url(url: str) -> dict | None:
    """{"endpoint", "account", "table", "url"} for https://<account>.table.core.windows.net/<table>, or for an
    emulator's path-style http(s)://<host>:<port>/<account>/<table>; None for anything else (`memory`, empty)."""
    parts = urlsplit((url or "").strip().rstrip("/"))
    segments = [s for s in parts.path.split("/") if s]
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.query or parts.fragment:
        return None
    if parts.hostname.endswith(".table.core.windows.net") and parts.scheme == "https" and len(segments) == 1:
        account, table, endpoint = parts.hostname.split(".")[0], segments[0], f"https://{parts.netloc}"
    elif len(segments) == 2 and not parts.hostname.endswith(".core.windows.net"):
        account, table, endpoint = segments[0], segments[1], f"{parts.scheme}://{parts.netloc}/{segments[0]}"
    else:
        return None
    if not table.isalnum() or not account.isalnum():
        return None
    return {"endpoint": endpoint, "account": account, "table": table, "url": f"{endpoint}/{table}"}


def resolve(env, settings: dict[str, list[str]]) -> tuple[list[dict], list[str]]:
    """([{"settings": [...], **parse_table_url}], notes): the tables to export, one per distinct address."""
    tables: dict[str, dict] = {}
    notes = []
    for name in settings:
        raw = (env.get(name) or "").strip()
        parsed = parse_table_url(raw)
        if not raw:
            notes.append(f"{name}: not set here; skipped")
        elif not parsed:
            notes.append(f"{name}: not a table address ({'memory' if raw.lower() == 'memory' else 'unrecognised'}); skipped")
        elif parsed["url"].lower() in tables:
            tables[parsed["url"].lower()]["settings"].append(name)
        else:
            tables[parsed["url"].lower()] = {"settings": [name], **parsed}
    return list(tables.values()), notes


# ---- credentials and HTTP -----------------------------------------------------------------------------------------

def parse_connection_string(text: str) -> dict:
    parts = dict(p.split("=", 1) for p in (text or "").split(";") if "=" in p)
    if not parts.get("AccountName") or not parts.get("AccountKey"):
        raise BackupError("AZURE_STORAGE_CONNECTION_STRING needs AccountName and AccountKey")
    endpoint = parts.get("TableEndpoint") or (f"{parts.get('DefaultEndpointsProtocol', 'https')}://{parts['AccountName']}"
                                              f".table.{parts.get('EndpointSuffix', 'core.windows.net')}")
    return {"account": parts["AccountName"], "key": parts["AccountKey"], "endpoint": endpoint.rstrip("/")}


def shared_key_lite(account: str, key: str, date: str, url: str) -> str:
    """The Table service's SharedKeyLite header: HMAC-SHA256 over the date and /<account><path> (the path as sent,
    which for an emulator's path-style address begins with the account again)."""
    path = urlsplit(url).path or "/"
    signed = f"{date}\n/{account}{path}".encode("utf-8")
    digest = hmac.new(base64.b64decode(key), signed, hashlib.sha256).digest()
    return f"SharedKeyLite {account}:{base64.b64encode(digest).decode()}"


class Credentials:
    """Picks, per table, the connection string (when it names that table's account) or a bearer token."""

    def __init__(self, env=os.environ, run=subprocess.run, clock=time.time) -> None:
        self.env, self.run, self.clock = env, run, clock
        cs = (env.get("AZURE_STORAGE_CONNECTION_STRING") or "").strip()
        self.shared = parse_connection_string(cs) if cs else None
        self._token: tuple[str, float] = ("", 0.0)

    def headers(self, table: dict, url: str) -> dict:
        date = formatdate(self.clock(), usegmt=True)
        if self.shared and self.shared["account"].lower() == table["account"].lower():
            return {"x-ms-date": date, "Authorization": shared_key_lite(self.shared["account"], self.shared["key"], date, url)}
        return {"x-ms-date": date, "Authorization": f"Bearer {self._bearer()}"}

    def _bearer(self) -> str:
        token, until = self._token
        if token and until - 300 > self.clock():
            return token
        try:
            from azure.identity import DefaultAzureCredential  # optional; not a dependency of this repository
        except ImportError:
            DefaultAzureCredential = None
        if DefaultAzureCredential is not None:
            got = DefaultAzureCredential().get_token(STORAGE_RESOURCE + "/.default")
            self._token = (got.token, float(got.expires_on))
            return got.token
        try:
            done = self.run(["az", "account", "get-access-token", "--resource", STORAGE_RESOURCE, "--output", "json"],
                            capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise BackupError("no credential: install azure-identity, sign in with `az login`, or set "
                              f"AZURE_STORAGE_CONNECTION_STRING ({type(exc).__name__})") from exc
        if done.returncode != 0:
            raise BackupError("`az account get-access-token` failed; sign in with `az login` first")
        body = json.loads(done.stdout or "{}")
        self._token = (body["accessToken"], float(body.get("expires_on") or self.clock() + 1800))
        return self._token[0]


def urllib_http(method: str, url: str, headers: dict, body: bytes | None = None) -> tuple[int, dict, bytes]:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read() or b""
    except urllib.error.URLError as e:
        raise BackupError(f"the table service could not be reached ({type(e.reason).__name__})") from e


class Table:
    """The four Table service calls this tool needs, on one table."""

    def __init__(self, table: dict, creds: Credentials, http=urllib_http) -> None:
        self.t, self.creds, self.http = table, creds, http

    def _call(self, method: str, url: str, body: dict | None = None, **extra) -> tuple[int, dict, bytes]:
        headers = {"x-ms-version": X_MS_VERSION, "DataServiceVersion": "3.0;NetFx", "MaxDataServiceVersion": "3.0;NetFx",
                   "Accept": "application/json;odata=minimalmetadata", **self.creds.headers(self.t, url), **extra}
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        return self.http(method, url, headers, data)

    def _fail(self, what: str, status: int, headers: dict, raw: bytes) -> BackupError:
        code = headers.get("x-ms-error-code") or ""
        if not code:
            try:
                code = str(((json.loads(raw or b"{}").get("odata.error") or {}).get("code")) or "")
            except ValueError:
                code = ""
        return BackupError(f"table {self.t['table']}: HTTP {status} to {what}" + (f" ({code})" if code else ""))

    def query(self, skip=()) -> list[dict]:
        """Every entity outside the skipped partitions, page by page (x-ms-continuation-* headers)."""
        flt = " and ".join(f"PartitionKey ne '{p}'" for p in sorted(skip))
        params, out = ({"$filter": flt} if flt else {}), []
        for _ in range(100000):
            url = f"{self.t['url']}()" + ("?" + urlencode(params, quote_via=quote) if params else "")
            status, headers, raw = self._call("GET", url)
            if status != 200:
                raise self._fail("a query", status, headers, raw)
            for entity in json.loads(raw or b"{}").get("value") or []:
                if entity.get("PartitionKey") in skip:          # never a skipped partition, whatever the service sends
                    continue
                out.append({k: v for k, v in entity.items() if not k.startswith(_DROP)})
            npk, nrk = headers.get("x-ms-continuation-nextpartitionkey"), headers.get("x-ms-continuation-nextrowkey")
            if not npk:
                return out
            params = {**({"$filter": flt} if flt else {}), "NextPartitionKey": npk, **({"NextRowKey": nrk} if nrk else {})}
        raise BackupError(f"table {self.t['table']}: too many pages")

    def _entity_url(self, pk: str, rk: str) -> str:
        esc = lambda s: quote(s.replace("'", "''"), safe="")         # noqa: E731 — OData doubles a quote
        return f"{self.t['url']}(PartitionKey='{esc(pk)}',RowKey='{esc(rk)}')"

    def insert(self, entity: dict) -> bool:
        """Insert Entity; False when one with the same keys exists (it is left as it is)."""
        status, headers, raw = self._call("POST", self.t["url"], entity, Prefer="return-no-content")
        if status == 409:
            return False
        if status not in (201, 204):
            raise self._fail("an insert", status, headers, raw)
        return True

    def upsert(self, entity: dict) -> None:
        """Insert Or Replace Entity."""
        status, headers, raw = self._call("PUT", self._entity_url(entity["PartitionKey"], entity["RowKey"]), entity)
        if status not in (200, 201, 204):
            raise self._fail("a replace", status, headers, raw)

    def create(self) -> bool:
        """Create Table; False when it already exists."""
        status, headers, raw = self._call("POST", f"{self.t['endpoint']}/Tables", {"TableName": self.t["table"]},
                                          Prefer="return-no-content")
        if status == 409:
            return False
        if status not in (201, 204):
            raise self._fail("creating the table", status, headers, raw)
        return True


# ---- export and restore -------------------------------------------------------------------------------------------

def _stamp(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(out: Path, env=os.environ, creds: Credentials | None = None, http=urllib_http, dry_run=False,
           now: float | None = None, settings: dict | None = None, say=print) -> dict:
    """Write one <setting>.jsonl per table and manifest.json to `out`; return the manifest."""
    now = time.time() if now is None else now
    settings = table_settings() if settings is None else settings
    tables, notes = resolve(env, settings)
    for note in notes:
        say(note)
    if not tables:
        raise BackupError("no table address is set: export KRUSGRAPH_REGISTRATION_STORE (and the other settings "
                          "`list` shows) with the values the container app has")
    manifest = {"format": FORMAT, "exported": _stamp(now), "skipped_partitions": sorted(SKIP), "tables": []}
    if dry_run:
        for t in tables:
            say(f"would export {', '.join(t['settings'])} (table {t['table']}), all partitions except "
                f"{', '.join(sorted(SKIP))}, to {out / (t['settings'][0] + '.jsonl')}")
        return manifest
    creds = creds or Credentials(env)
    out.mkdir(parents=True, exist_ok=True)
    for t in tables:
        entities = Table(t, creds, http).query(skip=SKIP)
        entities.sort(key=lambda e: (e.get("PartitionKey", ""), e.get("RowKey", "")))
        path = out / f"{t['settings'][0]}.jsonl"
        with path.open("w", encoding="utf-8") as fh:
            for entity in entities:
                fh.write(json.dumps(entity, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
        partitions: dict[str, int] = {}
        for entity in entities:
            partitions[entity["PartitionKey"]] = partitions.get(entity["PartitionKey"], 0) + 1
        unknown = sorted(p for p in partitions if p not in KEEP)
        manifest["tables"].append({"file": path.name, "settings": t["settings"], "table": t["table"],
                                   "entities": len(entities), "partitions": partitions, "sha256": _sha256(path)})
        say(f"exported {len(entities)} entities from {', '.join(t['settings'])} (table {t['table']}): "
            + (", ".join(f"{p} {n}" for p, n in sorted(partitions.items())) or "empty")
            + (f"; partitions this tool does not know, exported anyway: {', '.join(unknown)}" if unknown else ""))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    say(f"manifest: {out / 'manifest.json'}")
    return manifest


def _expired(entity: dict, now: float) -> bool:
    try:
        exp = int(entity.get("exp") or 0)
    except (TypeError, ValueError):
        return False
    return 0 < exp <= now


def restore(src: Path, env=os.environ, creds: Credentials | None = None, http=urllib_http, dry_run=False, replace=False,
            create_table=False, overrides: dict | None = None, now: float | None = None, say=print) -> dict:
    """Write the entities of a backup back. Returns {setting: {"inserted", "replaced", "kept", "expired"}}."""
    now = time.time() if now is None else now
    try:
        manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError(f"{src / 'manifest.json'} is missing or not JSON") from exc
    if manifest.get("format") != FORMAT:
        raise BackupError(f"{src / 'manifest.json'} is not a {FORMAT} manifest")
    overrides = overrides or {}
    result, missing = {}, []
    for entry in manifest["tables"]:
        path = src / entry["file"]
        if not path.is_file() or _sha256(path) != entry["sha256"]:
            raise BackupError(f"{path.name} is missing or does not match the manifest's sha256; nothing was restored from it")
        entities = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(entities) != entry["entities"]:
            raise BackupError(f"{path.name} holds {len(entities)} entities, the manifest says {entry['entities']}")
        name = entry["settings"][0]
        raw = next((overrides[s] for s in entry["settings"] if s in overrides), None) \
            or next(((env.get(s) or "").strip() for s in entry["settings"] if (env.get(s) or "").strip()), "")
        target = parse_table_url(raw)
        if not target:
            missing.append(name)
            say(f"{name}: no target table (set {name} to the new table's address, or pass --table-url {name}=...); skipped")
            continue
        live = [e for e in entities if not _expired(e, now) and e.get("PartitionKey") not in SKIP]
        counts = {"inserted": 0, "replaced": 0, "kept": 0, "expired": len(entities) - len(live)}
        if dry_run:
            say(f"would restore {len(live)} entities of {name} into table {target['table']}"
                f" ({'replacing' if replace else 'keeping'} existing ones; {counts['expired']} expired left out)")
            result[name] = {**counts, "would_write": len(live)}
            continue
        table = Table(target, creds or Credentials(env), http)
        if create_table and table.create():
            say(f"created table {target['table']}")
        for entity in live:
            if replace:
                table.upsert(entity)
                counts["replaced"] += 1
            elif table.insert(entity):
                counts["inserted"] += 1
            else:
                counts["kept"] += 1
        result[name] = counts
        say(f"restored {name} into table {target['table']}: {counts['inserted']} inserted, {counts['replaced']} "
            f"replaced, {counts['kept']} already there and kept, {counts['expired']} expired left out")
    if missing and not dry_run:
        raise BackupError("no target for " + ", ".join(missing) + "; the other tables were restored")
    return result


def list_tables(env=os.environ, say=print) -> None:
    settings = table_settings()
    say("Table settings the server reads (from fabric_backend/**/*.py):")
    for name, modules in settings.items():
        raw = (env.get(name) or "").strip()
        parsed = parse_table_url(raw)
        state = f"set, table {parsed['table']}" if parsed else ("memory" if raw.lower() == "memory" else
                                                                 ("not set here" if not raw else "not a table address"))
        say(f"  {name:32} {state:28} read in {', '.join(modules)}")
    say("Partitions exported: " + ", ".join(sorted(KEEP)) + ", and any other the table holds.")
    say("Partitions never exported: " + "; ".join(f"{p} ({why})" for p, why in sorted(SKIP.items())))


# ---- the scheduled workflow's gate (.github/workflows/table-backup.yml) --------------------------------------------

GATE_REQUIRED = ("AZURE_BACKUP_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_SUBSCRIPTION_ID", "KRUSGRAPH_BACKUP_ACCOUNT",
                 "KRUSGRAPH_BACKUP_CONTAINER", "KRUSGRAPH_REGISTRATION_STORE")
GATE_SWITCH = "KRUSGRAPH_BACKUP"
GATE_CONFIG = ("KRUSGRAPH_BACKUP_CONFIG", "KRUSGRAPH_RESOURCE_GROUP", "KRUSGRAPH_APP")
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def gate(env) -> dict:
    """{"go": "true"|"false", ...cleaned values}. Dormant (go false, no error) until every variable in GATE_REQUIRED
    exists and KRUSGRAPH_BACKUP is "on". A value that cannot be right raises BackupError naming the variable, never its
    value. "config" is "true" when KRUSGRAPH_BACKUP_CONFIG is "on" and the app's resource group and name are set."""
    missing = [n for n in GATE_REQUIRED if not (env.get(n) or "").strip()]
    if missing:
        return {"go": "false", "reason": "The table backup is not set up (missing repository variables: "
                + ", ".join(missing) + "). Nothing was read. See docs/BCDR-REHEARSAL.md, part A."}
    switch = (env.get(GATE_SWITCH) or "").strip().lower()
    if switch != "on":
        return {"go": "false", "reason": f"The table backup is switched off ({GATE_SWITCH}={switch or 'unset'}). Nothing was read."}
    v = {n: (env.get(n) or "").strip() for n in GATE_REQUIRED + GATE_CONFIG}
    wrong = [f"{n} contains a space or line break" for n, text in v.items() if any(c.isspace() or not c.isprintable() for c in text)]
    wrong += [f"{n} is not a GUID" for n in ("AZURE_BACKUP_CLIENT_ID", "AZURE_TENANT_ID", "AZURE_SUBSCRIPTION_ID")
              if not _GUID.fullmatch(v[n])]
    if not re.fullmatch(r"[a-z0-9]{3,24}", v["KRUSGRAPH_BACKUP_ACCOUNT"]):
        wrong.append("KRUSGRAPH_BACKUP_ACCOUNT is not a storage account name (3-24 lower-case letters and digits)")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9]|-(?=[a-z0-9])){2,62}", v["KRUSGRAPH_BACKUP_CONTAINER"]):
        wrong.append("KRUSGRAPH_BACKUP_CONTAINER is not a container name (3-63 lower-case letters, digits and single hyphens)")
    if not parse_table_url(v["KRUSGRAPH_REGISTRATION_STORE"]):
        wrong.append("KRUSGRAPH_REGISTRATION_STORE is not https://<account>.table.core.windows.net/<table>")
    if wrong:
        raise BackupError("the table backup stopped before any Azure call: " + "; ".join(wrong)
                          + ". Edit the repository variable and paste the value again (docs/BCDR-REHEARSAL.md, part A).")
    config = v["KRUSGRAPH_BACKUP_CONFIG"].lower() == "on" and bool(v["KRUSGRAPH_RESOURCE_GROUP"] and v["KRUSGRAPH_APP"])
    return {"go": "true", "reason": "The table backup is on." + (" The configuration is copied too." if config else ""),
            "client_id": v["AZURE_BACKUP_CLIENT_ID"], "tenant_id": v["AZURE_TENANT_ID"],
            "subscription_id": v["AZURE_SUBSCRIPTION_ID"], "account": v["KRUSGRAPH_BACKUP_ACCOUNT"],
            "container": v["KRUSGRAPH_BACKUP_CONTAINER"], "config": "true" if config else "false",
            "app": v["KRUSGRAPH_APP"] if config else "", "resource_group": v["KRUSGRAPH_RESOURCE_GROUP"] if config else ""}


def _output(values: dict) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            for key, value in values.items():
                if key != "reason":
                    fh.write(f"{key}={value}\n")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the table settings the server reads, and which are set in this shell")
    sub.add_parser("gate", help="for .github/workflows/table-backup.yml: go or dormant, from the repository variables")
    p = sub.add_parser("export", help="the tables to DIR/*.jsonl and DIR/manifest.json")
    p.add_argument("--out", type=Path, default=None, help="default deploy/table-backup-<UTC time> (git-ignored)")
    p.add_argument("--dry-run", action="store_true", help="say what would be exported; no network call")
    p = sub.add_parser("restore", help="write a backup back; idempotent")
    p.add_argument("--from", dest="src", type=Path, required=True, help="the directory export wrote")
    p.add_argument("--dry-run", action="store_true", help="say what would be written; no network call")
    p.add_argument("--replace", action="store_true", help="overwrite entities that exist (default: keep them)")
    p.add_argument("--create-table", action="store_true", help="create the table when it is missing")
    p.add_argument("--table-url", action="append", default=[], metavar="SETTING=URL",
                   help="restore that setting's file into this table instead of the one the environment names")
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            list_tables()
        elif args.command == "gate":
            try:
                decision = gate(os.environ)
            except BackupError:
                _output({"go": "false"})
                raise
            print(decision["reason"])
            _output(decision)
        elif args.command == "export":
            out = args.out or ROOT / "deploy" / f"table-backup-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
            export(out, dry_run=args.dry_run)
        else:
            overrides = {}
            for item in args.table_url:
                name, _, url = item.partition("=")
                if not name or not parse_table_url(url):
                    raise BackupError(f"--table-url wants SETTING=https://<account>.table.core.windows.net/<table>, got {name or item!r}")
                overrides[name.strip()] = url.strip()
            restore(args.src, dry_run=args.dry_run, replace=args.replace, create_table=args.create_table, overrides=overrides)
    except BackupError as exc:
        print("STOP: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
