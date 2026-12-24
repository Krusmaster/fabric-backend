"""BCDR2 (4 December 2026): tools/table_backup.py and .github/workflows/table-backup.yml.

Nothing here calls Azure. Azurite is not used by this repository's tests, so the Table service is a small fake that
answers the calls the tool makes (Query Entities with $filter and continuation headers, Insert Entity, Insert Or
Replace Entity, Create Table) the way the service documents them.
"""
import importlib.util
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("table_backup", ROOT / "tools" / "table_backup.py")
tb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tb)

REG = "https://acct1.table.core.windows.net/krusgraphoauth"
ENT = "https://acct1.table.core.windows.net/krusgraphentitlements"
NOW = 1_780_000_000


class FakeTables:
    """Tables per (account, table): {(pk, rk): entity}. Pages of `page` entities. Records every request."""

    def __init__(self, page=2):
        self.tables: dict[tuple[str, str], dict] = {}
        self.page, self.calls = page, []

    def _where(self, url):
        parts = urlsplit(url)
        account = parts.hostname.split(".")[0]
        return account, unquote(parts.path.strip("/"))

    def http(self, method, url, headers, body=None):
        self.calls.append((method, url, dict(headers)))
        assert headers["x-ms-version"] == "2019-02-02" and headers["Authorization"]
        account, path = self._where(url)
        if method == "POST" and path == "Tables":
            name = json.loads(body)["TableName"]
            if (account, name) in self.tables:
                return 409, {"x-ms-error-code": "TableAlreadyExists"}, b""
            self.tables[(account, name)] = {}
            return 204, {}, b""
        m = re.fullmatch(r"(\w+)(\(\)|\(PartitionKey='(.*)',RowKey='(.*)'\))?", path)
        name = m.group(1)
        rows = self.tables.get((account, name))
        if rows is None:
            return 404, {"x-ms-error-code": "TableNotFound"}, b""
        if method == "GET" and m.group(2) == "()":
            q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
            skip = re.findall(r"PartitionKey ne '([^']*)'", q.get("$filter", ""))
            keys = sorted(k for k in rows if k[0] not in skip)
            if "NextPartitionKey" in q:
                keys = [k for k in keys if k >= (q["NextPartitionKey"], q.get("NextRowKey", ""))]
            out, rest = keys[: self.page], keys[self.page:]
            value = [{"odata.etag": "W/\"x\"", "Timestamp": "2026-12-04T00:00:00Z",
                      "Timestamp@odata.type": "Edm.DateTime", **rows[k]} for k in out]
            h = {"x-ms-continuation-nextpartitionkey": rest[0][0], "x-ms-continuation-nextrowkey": rest[0][1]} if rest else {}
            return 200, h, json.dumps({"odata.metadata": "x", "value": value}).encode()
        entity = json.loads(body)
        key = (entity["PartitionKey"], entity["RowKey"])
        if method == "POST":
            if key in rows:
                return 409, {"x-ms-error-code": "EntityAlreadyExists"}, b""
            rows[key] = entity
            return 204, {}, b""
        if method == "PUT":
            assert (unquote(m.group(3)).replace("''", "'"), unquote(m.group(4)).replace("''", "'")) == key
            rows[key] = entity
            return 204, {}, b""
        raise AssertionError((method, url))


def _entity(pk, rk, exp=0, **data):
    return {"PartitionKey": pk, "RowKey": rk, "data": json.dumps(data), "exp": str(exp), "exp@odata.type": "Edm.Int64"}


@pytest.fixture
def fake():
    f = FakeTables()
    f.tables[("acct1", "krusgraphoauth")] = {(e["PartitionKey"], e["RowKey"]): e for e in [
        _entity("consent", "c1", client="Alpha"), _entity("consent", "c2", client="Beta"),
        _entity("consent", "c3", exp=NOW - 10, client="Gone"),                  # expired: exported, never restored
        _entity("family", "f1", exp=NOW + 999, token="ENCRYPTED"),               # tokens: never exported
        _entity("txn", "t1", exp=NOW + 60), _entity("code", "k1"), _entity("used", "u1"),
        _entity("op", "o1", items="shop_api"), _entity("flow", "fl1"),
        _entity("usage", "2026-12-03_r1", n=3), _entity("democap", "used", at=NOW),
    ]}
    return f


class Creds:
    def headers(self, table, url):
        return {"x-ms-date": "Fri, 04 Dec 2026 00:00:00 GMT", "Authorization": "Bearer FAKE-TOKEN-VALUE"}


def _export(fake, tmp_path, env=None, **kw):
    lines = []
    m = tb.export(tmp_path / "b", env=env or {"KRUSGRAPH_REGISTRATION_STORE": REG}, creds=Creds(), http=fake.http,
                  now=NOW, say=lines.append, **kw)
    return m, lines


# ---- which tables, which partitions ----------------------------------------------------------------------------------

def test_the_tables_come_from_the_servers_own_source():
    found = tb.table_settings()
    assert {"KRUSGRAPH_REGISTRATION_STORE", "KRUSGRAPH_ENTITLEMENTS_TABLE", "KRUSGRAPH_MARKETPLACE_TABLE"} <= set(found)
    assert "registration_store.py" in found["KRUSGRAPH_REGISTRATION_STORE"]
    assert "entitlements.py" in found["KRUSGRAPH_ENTITLEMENTS_TABLE"]
    # a settings name nobody reads is not invented
    assert all(n.startswith("KRUSGRAPH_") and n.endswith(("_STORE", "_TABLE")) for n in found)


def test_every_partition_the_code_writes_is_either_kept_or_skipped_on_purpose():
    from fabric_backend import billing, marketplace, registration_store, usage_metrics
    written = set(registration_store.KINDS) | {usage_metrics.PARTITION, marketplace.PARTITION, marketplace.OP_PARTITION,
                                               billing.PARTITION, "tenant"}
    assert written <= set(tb.SKIP) | set(tb.KEEP), written - set(tb.SKIP) - set(tb.KEEP)
    assert not set(tb.SKIP) & set(tb.KEEP)
    assert {"txn", "code", "used", "family"} <= set(tb.SKIP)      # the records that carry Microsoft's tokens
    assert "consent" in tb.KEEP


def test_table_addresses_are_parsed_strictly():
    assert tb.parse_table_url(REG)["table"] == "krusgraphoauth"
    assert tb.parse_table_url("http://127.0.0.1:10002/devstoreaccount1/t1") == {
        "endpoint": "http://127.0.0.1:10002/devstoreaccount1", "account": "devstoreaccount1", "table": "t1",
        "url": "http://127.0.0.1:10002/devstoreaccount1/t1"}
    for bad in ("memory", "", "http://acct1.table.core.windows.net/t", "https://acct1.table.core.windows.net/a/b",
                "https://acct1.blob.core.windows.net/t", f"{REG}?sv=x", "https://acct1.table.core.windows.net/t-1"):
        assert tb.parse_table_url(bad) is None, bad


# ---- export ---------------------------------------------------------------------------------------------------------

def test_export_writes_jsonl_and_a_manifest_without_tokens_or_service_metadata(fake, tmp_path):
    manifest, lines = _export(fake, tmp_path)
    [entry] = manifest["tables"]
    assert entry["settings"] == ["KRUSGRAPH_REGISTRATION_STORE"] and entry["table"] == "krusgraphoauth"
    assert entry["partitions"] == {"consent": 3, "usage": 1, "democap": 1} and entry["entities"] == 5
    rows = [json.loads(x) for x in (tmp_path / "b" / entry["file"]).read_text().splitlines()]
    assert {r["PartitionKey"] for r in rows} == {"consent", "usage", "democap"}
    assert not any(k.startswith(("odata.", "Timestamp")) for r in rows for k in r)
    assert rows[0]["exp@odata.type"] == "Edm.Int64"                       # types survive for the restore
    text = (tmp_path / "b" / entry["file"]).read_text()
    assert "ENCRYPTED" not in text and "shop_api" not in text
    on_disk = json.loads((tmp_path / "b" / "manifest.json").read_text())
    assert on_disk == manifest and on_disk["format"] == "krusgraph-table-backup/1"
    # the skipped partitions are excluded in the query itself, so their rows never leave the table
    flt = parse_qs(urlsplit(fake.calls[0][1]).query)["$filter"][0]
    assert all(f"PartitionKey ne '{p}'" in flt for p in tb.SKIP)
    assert len([c for c in fake.calls if c[0] == "GET"]) == 3              # 5 entities, pages of 2: paging followed


def test_export_says_settings_and_counts_never_an_address_or_a_token(fake, tmp_path):
    _, lines = _export(fake, tmp_path)
    said = "\n".join(lines)
    assert "acct1" not in said and "FAKE-TOKEN" not in said and "Alpha" not in said
    assert "exported 5 entities from KRUSGRAPH_REGISTRATION_STORE (table krusgraphoauth)" in said


def test_export_dry_run_makes_no_call(fake, tmp_path):
    manifest, lines = _export(fake, tmp_path, dry_run=True)
    assert fake.calls == [] and manifest["tables"] == [] and not (tmp_path / "b").exists()
    assert any(line.startswith("would export KRUSGRAPH_REGISTRATION_STORE") for line in lines)


def test_export_skips_memory_and_unset_and_reads_one_address_once(fake, tmp_path):
    fake.tables[("acct1", "krusgraphentitlements")] = {("trial", "t-1"): {"PartitionKey": "trial", "RowKey": "t-1"}}
    env = {"KRUSGRAPH_REGISTRATION_STORE": REG, "KRUSGRAPH_ENTITLEMENTS_TABLE": ENT, "KRUSGRAPH_MARKETPLACE_TABLE": ENT,
           "KRUSGRAPH_MARKETPLACE_STORE": "memory"}
    manifest, lines = _export(fake, tmp_path, env=env)
    assert [t["settings"] for t in manifest["tables"]] == [["KRUSGRAPH_REGISTRATION_STORE"],
                                                           ["KRUSGRAPH_ENTITLEMENTS_TABLE", "KRUSGRAPH_MARKETPLACE_TABLE"]]
    assert "KRUSGRAPH_MARKETPLACE_STORE: not a table address (memory); skipped" in lines


def test_export_without_any_table_stops(tmp_path):
    with pytest.raises(tb.BackupError, match="no table address is set"):
        tb.export(tmp_path / "b", env={"KRUSGRAPH_REGISTRATION_STORE": "memory"}, say=lambda _: None)


def test_a_service_error_names_the_code_not_the_request(fake, tmp_path):
    with pytest.raises(tb.BackupError, match=r"HTTP 404 to a query \(TableNotFound\)"):
        _export(fake, tmp_path, env={"KRUSGRAPH_REGISTRATION_STORE": "https://acct1.table.core.windows.net/nothere"})


# ---- restore --------------------------------------------------------------------------------------------------------

NEW = "https://acct2.table.core.windows.net/krusgraphoauth"


def _restore(fake, src, env=None, **kw):
    lines = []
    out = tb.restore(src, env=env or {"KRUSGRAPH_REGISTRATION_STORE": NEW}, creds=Creds(), http=fake.http, now=NOW,
                     say=lines.append, **kw)
    return out, lines


def test_restore_into_a_new_region_is_idempotent_and_leaves_expired_records_out(fake, tmp_path):
    _export(fake, tmp_path)
    fake.calls.clear()
    out, _ = _restore(fake, tmp_path / "b", create_table=True)
    assert out["KRUSGRAPH_REGISTRATION_STORE"] == {"inserted": 4, "replaced": 0, "kept": 0, "expired": 1}
    rows = fake.tables[("acct2", "krusgraphoauth")]
    assert set(rows) == {("consent", "c1"), ("consent", "c2"), ("usage", "2026-12-03_r1"), ("democap", "used")}
    assert rows[("consent", "c1")] == _entity("consent", "c1", client="Alpha")        # byte for byte, with its type
    again, _ = _restore(fake, tmp_path / "b", create_table=True)
    assert again["KRUSGRAPH_REGISTRATION_STORE"] == {"inserted": 0, "replaced": 0, "kept": 4, "expired": 1}
    assert len(rows) == 4


def test_restore_keeps_a_newer_record_unless_replace_is_asked(fake, tmp_path):
    _export(fake, tmp_path)
    newer = _entity("consent", "c1", client="Alpha", at="later")
    fake.tables[("acct2", "krusgraphoauth")] = {("consent", "c1"): newer}
    _restore(fake, tmp_path / "b")
    assert fake.tables[("acct2", "krusgraphoauth")][("consent", "c1")] == newer
    out, _ = _restore(fake, tmp_path / "b", replace=True)
    assert out["KRUSGRAPH_REGISTRATION_STORE"]["replaced"] == 4
    assert fake.tables[("acct2", "krusgraphoauth")][("consent", "c1")] == _entity("consent", "c1", client="Alpha")


def test_restore_dry_run_makes_no_call(fake, tmp_path):
    _export(fake, tmp_path)
    fake.calls.clear()
    out, lines = _restore(fake, tmp_path / "b", dry_run=True)
    assert fake.calls == [] and out["KRUSGRAPH_REGISTRATION_STORE"]["would_write"] == 4
    assert lines == ["would restore 4 entities of KRUSGRAPH_REGISTRATION_STORE into table krusgraphoauth "
                     "(keeping existing ones; 1 expired left out)"]


def test_restore_refuses_a_file_that_does_not_match_its_manifest(fake, tmp_path):
    _export(fake, tmp_path)
    f = tmp_path / "b" / "KRUSGRAPH_REGISTRATION_STORE.jsonl"
    f.write_text(f.read_text().replace("Alpha", "Mallory"))
    fake.calls.clear()
    with pytest.raises(tb.BackupError, match="sha256"):
        _restore(fake, tmp_path / "b")
    assert fake.calls == []


def test_restore_needs_a_target_and_takes_an_explicit_one(fake, tmp_path):
    _export(fake, tmp_path)
    with pytest.raises(tb.BackupError, match="no target for KRUSGRAPH_REGISTRATION_STORE"):
        _restore(fake, tmp_path / "b", env={"KRUSGRAPH_REGISTRATION_STORE": "memory"})
    fake.tables[("acct3", "other")] = {}
    out, _ = _restore(fake, tmp_path / "b", env={}, overrides={"KRUSGRAPH_REGISTRATION_STORE": "https://acct3.table.core.windows.net/other"})
    assert out["KRUSGRAPH_REGISTRATION_STORE"]["inserted"] == 4 and len(fake.tables[("acct3", "other")]) == 4


def test_restore_never_writes_a_skipped_partition_even_from_an_edited_backup(fake, tmp_path):
    _export(fake, tmp_path)
    d = tmp_path / "b"
    f = d / "KRUSGRAPH_REGISTRATION_STORE.jsonl"
    f.write_text(f.read_text() + json.dumps(_entity("family", "f9", token="x")) + "\n")
    m = json.loads((d / "manifest.json").read_text())
    m["tables"][0].update(entities=6, sha256=tb._sha256(f))
    (d / "manifest.json").write_text(json.dumps(m))
    fake.tables[("acct2", "krusgraphoauth")] = {}
    _restore(fake, d)
    assert ("family", "f9") not in fake.tables[("acct2", "krusgraphoauth")]


# ---- credentials ----------------------------------------------------------------------------------------------------

class Done:
    def __init__(self, code, out):
        self.returncode, self.stdout = code, out


def test_a_connection_string_is_used_only_for_its_own_account_and_az_for_the_rest():
    key = "a2V5LWZvci10ZXN0cy1vbmx5"                                     # base64 of an invented test value
    runs = []

    def run(cmd, **kw):
        runs.append(cmd)
        return Done(0, json.dumps({"accessToken": "TOKEN-FROM-AZ", "expires_on": NOW + 3600}))

    creds = tb.Credentials({"AZURE_STORAGE_CONNECTION_STRING": f"AccountName=devstoreaccount1;AccountKey={key};"
                            "TableEndpoint=http://127.0.0.1:10002/devstoreaccount1"}, run=run, clock=lambda: NOW)
    emu = tb.parse_table_url("http://127.0.0.1:10002/devstoreaccount1/t1")
    h = creds.headers(emu, emu["url"] + "()")
    assert h["Authorization"].startswith("SharedKeyLite devstoreaccount1:") and runs == []
    assert h["Authorization"] == tb.shared_key_lite("devstoreaccount1", key, h["x-ms-date"], emu["url"] + "()")
    h2 = creds.headers(tb.parse_table_url(REG), REG + "()")
    h3 = creds.headers(tb.parse_table_url(REG), REG + "()")
    assert h2["Authorization"] == h3["Authorization"] == "Bearer TOKEN-FROM-AZ" and len(runs) == 1   # cached
    assert runs[0][:3] == ["az", "account", "get-access-token"] and "https://storage.azure.com" in runs[0]


def test_shared_key_lite_signs_the_date_and_the_path():
    key = "a2V5LWZvci10ZXN0cy1vbmx5"
    a = tb.shared_key_lite("acct", key, "Fri, 04 Dec 2026 00:00:00 GMT", "https://acct.table.core.windows.net/t()?$filter=x")
    b = tb.shared_key_lite("acct", key, "Fri, 04 Dec 2026 00:00:00 GMT", "https://acct.table.core.windows.net/t()")
    c = tb.shared_key_lite("acct", key, "Fri, 04 Dec 2026 00:00:01 GMT", "https://acct.table.core.windows.net/t()")
    assert a == b != c                                                # the query is not signed; the date is


def test_without_az_sign_in_the_tool_says_so():
    creds = tb.Credentials({}, run=lambda cmd, **kw: Done(1, ""), clock=lambda: NOW)
    with pytest.raises(tb.BackupError, match="az login"):
        creds.headers(tb.parse_table_url(REG), REG)


# ---- the scheduled workflow -----------------------------------------------------------------------------------------

GUID = "00000000-0000-0000-0000-000000000001"
VARS = {"AZURE_BACKUP_CLIENT_ID": GUID, "AZURE_TENANT_ID": GUID, "AZURE_SUBSCRIPTION_ID": GUID,
        "KRUSGRAPH_BACKUP_ACCOUNT": "krusgraphbackupne", "KRUSGRAPH_BACKUP_CONTAINER": "table-backup",
        "KRUSGRAPH_REGISTRATION_STORE": REG, "KRUSGRAPH_BACKUP": "on"}


def test_gate_is_dormant_until_every_variable_is_set_and_the_switch_is_on():
    assert tb.gate({})["go"] == "false"
    assert tb.gate({**VARS, "KRUSGRAPH_BACKUP": "off"})["go"] == "false"
    on = tb.gate(VARS)
    assert on["go"] == "true" and on["account"] == "krusgraphbackupne" and on["config"] == "false"
    assert tb.gate({**VARS, "KRUSGRAPH_BACKUP_CONFIG": "on", "KRUSGRAPH_RESOURCE_GROUP": "rg", "KRUSGRAPH_APP": "a"})["config"] == "true"
    assert tb.gate({**VARS, "KRUSGRAPH_BACKUP_ACCOUNT": " krusgraphbackupne\n"})["account"] == "krusgraphbackupne"


@pytest.mark.parametrize("name,value", [("AZURE_TENANT_ID", "not-a-guid"), ("KRUSGRAPH_BACKUP_ACCOUNT", "Bad_Name"),
                                        ("KRUSGRAPH_BACKUP_CONTAINER", "a--b"), ("KRUSGRAPH_REGISTRATION_STORE", "memory"),
                                        ("KRUSGRAPH_APP", "two words")])
def test_gate_names_a_wrong_variable_never_its_value(name, value):
    with pytest.raises(tb.BackupError) as e:
        tb.gate({**VARS, name: value})
    assert name in str(e.value) and value not in str(e.value)


WF_PATH = ROOT / ".github" / "workflows" / "table-backup.yml"


def test_workflow_is_scheduled_least_privilege_and_never_uploads_an_artifact():
    text = WF_PATH.read_text()
    wf = yaml.safe_load(text)
    on = wf.get("on", wf.get(True))
    assert "schedule" in on and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read"}
    gate_job, backup = wf["jobs"]["gate"], wf["jobs"]["backup"]
    assert "id-token" not in gate_job.get("permissions", {})
    assert backup["permissions"] == {"contents": "read", "id-token": "write"}
    assert backup["if"] == "needs.gate.outputs.go == 'true'"
    assert "upload-artifact" not in text and "secrets." not in text         # the data never becomes a public artifact
    assert "AZURE_BACKUP_CLIENT_ID" in text                                 # its own identity, not the deploy one
    steps = " ".join(str(s.get("run", "")) for s in backup["steps"])
    assert "tools/table_backup.py export" in steps and "--auth-mode login" in steps
    assert "> /dev/null" in steps                                           # --from-azure prints ids; not in a public log


def test_no_job_env_uses_the_runner_context():
    # GitHub rejects a workflow whose job-level env reads ${{ runner.* }} (that context exists only inside steps): the
    # file then never runs, and every push shows a failed run with no jobs. Checked for every workflow in the repo.
    for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
        wf = yaml.safe_load(path.read_text())
        for name, job in (wf.get("jobs") or {}).items():
            for key, value in (job.get("env") or {}).items():
                assert "runner." not in str(value), f"{path.name}: jobs.{name}.env.{key} reads the runner context"
        for key, value in (wf.get("env") or {}).items():
            assert "runner." not in str(value), f"{path.name}: env.{key} reads the runner context"


# ---- the service notice (fabric_backend/pages.py) -------------------------------------------------------------------

def test_no_notice_by_default(monkeypatch):
    from fabric_backend import pages
    monkeypatch.delenv("KRUSGRAPH_SERVICE_NOTICE", raising=False)
    assert "service-notice" not in pages.render("/") and "service-notice" not in pages.render("/support")
    monkeypatch.setenv("KRUSGRAPH_SERVICE_NOTICE", "   ")
    assert "service-notice" not in pages.render("/support")


def test_the_notice_shows_on_home_and_support_only_escaped_and_short(monkeypatch):
    from fabric_backend import pages
    monkeypatch.setenv("KRUSGRAPH_SERVICE_NOTICE", "Sign-in for VS Code is down <b>{{CONTACT}}</b>\nsince 09:10 UTC.")
    for path in pages.NOTICE_PAGES:
        page = pages.render(path)
        assert 'role="status"' in page and "Service notice:" in page, path
        assert "Sign-in for VS Code is down &lt;b&gt;{{CONTACT}}&lt;/b&gt; since 09:10 UTC." in page, path
    assert "service-notice" not in pages.render("/start")
    monkeypatch.setenv("KRUSGRAPH_SERVICE_NOTICE", "x" * 1000)
    assert len(pages.service_notice()) == pages.NOTICE_MAX and pages.service_notice().endswith("…")
