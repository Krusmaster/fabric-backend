"""PLAT1 (22 December 2026): the Snowflake adapter, Draft only, with Snowflake mocked at its SQL API
(tests/snowflake_support.py). The shop seed in INFORMATION_SCHEMA gives the same plan as on Fabric; declared (not
enforced) keys are K0/R0 and are then counted like any other; the counting queries run in Snowflake SQL; the drafts
(views, dbt, semantic view) come from the same plan; Fabric-only tools explain themselves; sign-in comes only from the
environment; the hosted server is untouched."""
from __future__ import annotations

import json
import os
import pathlib
import re

import pytest

import snowflake_support as sx
from fabric_backend import mcp_server, seed
from fabric_backend.dialects import SNOWFLAKE
from fabric_backend.infer import plan
from fabric_backend.platforms import snowflake as adapter

ROOT = pathlib.Path(__file__).resolve().parents[1]
HEADERS = lambda: {"Authorization": f"Bearer {sx.TOKEN}", adapter.TOKEN_TYPE_HEADER: "OAUTH"}  # noqa: E731


@pytest.fixture
def account(monkeypatch):
    import requests
    fake = sx.FakeSnowflake()
    monkeypatch.setattr(requests, "get", fake.get)
    monkeypatch.setattr(requests, "post", fake.post)
    monkeypatch.setattr(adapter.time, "sleep", lambda s: None)
    monkeypatch.setenv("KRUSGRAPH_PLATFORM", "snowflake")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", sx.ACCOUNT)
    monkeypatch.setenv("SNOWFLAKE_DATABASE", sx.DATABASE)
    monkeypatch.setenv("SNOWFLAKE_WAREHOUSE", sx.WAREHOUSE)
    monkeypatch.setenv("SNOWFLAKE_OAUTH_TOKEN", sx.TOKEN)
    for var in ("FABRIC_ODBC", "SNOWFLAKE_HOST", "SNOWFLAKE_ROLE", "SNOWFLAKE_USER", "SNOWFLAKE_PRIVATE_KEY_PATH"):
        monkeypatch.delenv(var, raising=False)
    return fake


def call(tool, **kw):
    return json.loads(getattr(mcp_server, tool)(**kw))


# ------------------------------------------------------------------ read ------------------------------------------

def test_the_shop_seed_in_snowflake_gives_the_same_plan_as_on_fabric(account):
    out = call("plan_backend", schema="shop")
    fabric = plan(seed.schema("shop"))
    assert out["summary"] == fabric.summary()
    assert {t: [v["columns"], v["rule"]] for t, v in out["keys"].items()} == {t: [c, r] for t, (c, r) in fabric.keys.items()}
    assert [(r["source"], r["source_cols"], r["target"], r["rule"]) for r in out["relationships"]] == \
           [(r.source, r.source_cols, r.target, r.rule) for r in fabric.relationships]
    cols = [s for s in account.statements if "INFORMATION_SCHEMA.COLUMNS" in s][0]
    assert '"ANALYTICS".INFORMATION_SCHEMA.COLUMNS' in cols
    assert 'SHOW PRIMARY KEYS IN SCHEMA "ANALYTICS"."shop"' in account.statements
    assert 'SHOW IMPORTED KEYS IN SCHEMA "ANALYTICS"."shop"' in account.statements
    body = account.bodies[0]
    assert body["database"] == sx.DATABASE and body["warehouse"] == sx.WAREHOUSE and body["timeout"] == adapter.QUERY_TIMEOUT
    assert account.headers[0][adapter.TOKEN_TYPE_HEADER] == "OAUTH"
    tables = call("list_tables", schema="shop")
    assert ["order_date", "date"] in tables["orders"] and ["customer_id", "number(38,0)"] in tables["orders"]


def test_declared_keys_are_k0_and_r0_and_a_key_into_another_schema_is_left_out(account):
    account.primary = sx.pk("customers", ["customer_id"]) + sx.pk("order_items", ["order_id", "line_no"]) + sx.pk("addresses", ["address_id"])
    account.imported = (sx.fk("orders", ["ship_to_id"], "addresses", ["address_id"])
                        + sx.fk("orders", ["customer_id"], "customers", ["customer_id"], ref_schema="other"))
    out = call("plan_backend", schema="shop")
    assert out["keys"]["customers"]["rule"] == "K0"
    assert out["keys"]["order_items"]["columns"] == ["order_id", "line_no"] and out["keys"]["order_items"]["rule"] == "K0"
    rels = {(r["source"], tuple(r["source_cols"])): r for r in out["relationships"]}
    assert rels[("orders", ("ship_to_id",))]["rule"] == "R0" and rels[("orders", ("ship_to_id",))]["target"] == "addresses"
    assert rels[("orders", ("customer_id",))]["rule"] == "R1"


def test_declared_keys_snowflake_does_not_enforce_are_counted_like_any_other(account):
    """A declared key that does not hold: K0 from the metadata, and validate_plan's counts say it is not unique."""
    account.primary = sx.pk("order_items", ["order_id"])
    out = call("validate_plan", schema="shop", detail="full")
    item = [k for k in out["keys"] if k["table"] == "order_items"][0]
    assert item["rule"] == "K0" and item["distinct"] < item["rows"]


def test_refused_show_keys_still_plans_from_names(account):
    account.fail['SHOW PRIMARY KEYS IN SCHEMA "ANALYTICS"."shop"'] = (422, {"code": "003001", "message": "SQL access control error: "
                                                                            "Insufficient privileges to operate on schema 'shop'"})
    assert call("plan_backend", schema="shop")["summary"] == plan(seed.schema("shop")).summary()


def test_an_unknown_schema_and_a_catalog_qualified_schema_explain_themselves(account):
    assert call("plan_backend", schema="nope")["kind"] == "schema_not_found"
    out = call("plan_backend", schema="ANALYTICS.shop")
    assert "without the database" in out["error"]
    assert call("plan_backend", schema="x'; drop")["kind"] in ("bad_input", "schema_not_found")


# ------------------------------------------------------------------ run SQL: plan -> validate ----------------------

def test_validate_plan_counts_in_snowflake_sql_and_agrees_with_fabric(account):
    out = call("validate_plan", schema="shop", detail="full")
    assert out["summary"].startswith("6 of 6 keys unique, 6 of 6 relationships hold")
    counts = [s for s in account.statements if "distinct_keys" in s or "orphans" in s]
    assert counts and all("COUNT_BIG" not in s and "[" not in s and "`" not in s and '"ANALYTICS"."shop".' in s for s in counts)
    from fabric_backend.demo import demo_validation
    fabric = {k["table"]: (k["rows"], k["distinct"]) for k in demo_validation()["keys"] if k["table"] != "order_items"}
    assert {k["table"]: (k["rows"], k["distinct"]) for k in out["keys"] if k["table"] in fabric} == fabric
    sugg = call("suggest_relationships", schema="shop")
    best = [c for c in sugg["candidates"] if c["source"] == "orders" and c["source_cols"] == ["ship_to_id"] and c["target"] == "addresses"][0]
    assert best["evidence"]["inclusion"] == 1.0


def test_upper_case_aliases_partitions_and_a_slow_statement(account):
    account.pending, account.partition = 2, 3
    rows = call("sample_rows", table="orders", schema="shop", n=7)
    assert len(rows["rows"]) == 7 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", rows["rows"][0]["order_date"])
    assert ("GET", "/api/v2/statements/01b-1") in account.calls
    assert sum(1 for m, p in account.calls if m == "GET") >= 2
    assert [s for s in account.statements if s.startswith('SELECT "order_id"')][0].endswith('FROM "ANALYTICS"."shop"."orders" LIMIT 7')
    # the engine's lower-case aliases come back as written although Snowflake answers N, NULLS, DISTINCT_KEYS
    assert adapter.result_names("SELECT COUNT(*) AS n, x AS distinct_keys", ["N", "DISTINCT_KEYS"]) == ["n", "distinct_keys"]
    assert adapter.result_names('SELECT "CUSTOMER_ID" FROM t', ["CUSTOMER_ID"]) == ["CUSTOMER_ID"]


def test_a_429_with_a_status_is_still_running_and_gzipped_partitions_are_read(account):
    """Handling responses: "202 or 429 with a QueryStatus" while running; further partitions come gzip-compressed."""
    account.pending, account.still_running, account.partition, account.gzipped = 1, 429, 2, True
    rows = call("sample_rows", table="customers", schema="shop", n=5)
    assert len(rows["rows"]) == 5 and "error" not in rows


def test_a_statement_that_never_finishes_is_cancelled(account, monkeypatch):
    account.pending = 10 ** 6
    ticks = iter(range(0, 10 ** 6, 100))
    monkeypatch.setattr(adapter.time, "monotonic", lambda: next(ticks))
    out = call("list_tables", schema="shop")
    assert out["kind"] == "timeout" and ("POST", "/api/v2/statements/01b-1/cancel") in account.calls


def test_typed_values_follow_the_row_type():
    assert adapter._typed("42", {"type": "fixed", "scale": 0}) == 42
    assert adapter._typed("4.20", {"type": "fixed", "scale": 2}) == 4.2
    assert adapter._typed("1", {"type": "date"}) == "1970-01-02"
    assert adapter._typed("86400.500000000", {"type": "timestamp_ntz"}) == "1970-01-02T00:00:00.500000"
    # TIMESTAMP_TZ: seconds, a space, the offset in minutes plus 1440 (1500 is +01:00)
    assert adapter._typed("1616173619.000000000 1500", {"type": "timestamp_tz"}) == "2021-03-19T18:06:59+01:00"
    assert adapter._typed("3661.000000000", {"type": "TIME"}) == "01:01:01"
    assert adapter._typed("false", {"type": "boolean"}) is False and adapter._typed(None, {"type": "text"}) is None


# ------------------------------------------------------------------ drafts -----------------------------------------

def test_views_dbt_join_path_and_dictionary_in_snowflake(account):
    v = call("create_views", schema="shop")
    assert v["dry_run"] is True and v["schema_sql"] == 'CREATE SCHEMA IF NOT EXISTS "ANALYTICS"."krusgraph"'
    first = v["views"][0]["sql"]
    assert first.startswith('CREATE OR REPLACE VIEW "ANALYTICS"."krusgraph"."vw_') and " COMMENT = '" in first
    assert not account.ddl
    assert call("create_views", schema="shop", views_schema="shop")["kind"] == "bad_input"
    done = call("create_views", schema="shop", dry_run=False)
    assert done["result"]["status"] == "Succeeded" and account.ddl[0] == v["schema_sql"]
    assert not any(re.match(r"\s*DROP\b", s, re.I) for s in account.ddl)
    assert call("dbt_schema", schema="shop")["yaml"].count("database: ANALYTICS") == 1
    jp = call("join_path", start="customers", end="categories", schema="shop")
    assert '"ANALYTICS"."shop"."orders"' in jp["paths"][0]["sql"] and jp["paths"][0]["sql"].endswith("\nLIMIT 100")
    assert "ANALYTICS" in call("data_dictionary", schema="shop")["markdown"]


def test_the_semantic_view_draft_parses_and_only_joins_to_keys(account):
    yaml = pytest.importorskip("yaml")
    out = call("snowflake_semantic_view_draft", schema="shop")
    doc = yaml.safe_load(out["yaml"])
    assert doc["name"] == "shop_semantic_view" and len(doc["tables"]) == 7
    by = {t["name"]: t for t in doc["tables"]}
    assert by["orders"]["base_table"] == {"database": "ANALYTICS", "schema": "shop", "table": "orders"}
    assert by["orders"]["primary_key"]["columns"] == ["order_id"]
    assert "primary_key" not in by["audit_log"]
    keyed = {t["name"]: [c.lower() for c in t["primary_key"]["columns"]] for t in doc["tables"] if "primary_key" in t}
    for r in doc["relationships"]:
        assert [c["right_column"].lower() for c in r["relationship_columns"]] == keyed[r["right_table"]]
    assert {m["name"] for m in by["order_items"]["metrics"]} >= {"rows_in_order_items"}
    assert "name" not in {d["expr"].strip('"') for d in by["customers"].get("dimensions", [])}   # personal (P1) left out
    assert out["personal_data"]["omitted"]
    assert out["verify_sql"].startswith("CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML('ANALYTICS.krusgraph', $$")
    assert out["verify_sql"].rstrip().endswith("$$, TRUE)") and out["create_sql"].rstrip().endswith("$$, FALSE)")
    assert not account.ddl                                                   # a draft runs nothing


def test_fabric_only_and_databricks_tools_answer_unsupported_on_snowflake(account):
    for tool, kw, word in (("create_backend", {"workspace": "w", "source": "s", "name": "n", "schema": "shop"}, "mirrored Snowflake"),
                           ("semantic_model_draft", {"schema": "shop"}, "snowflake_semantic_view_draft"),
                           ("silver_notebook_draft", {"schema": "shop"}, "Fabric"),
                           ("ontology_draft", {"schema": "shop"}, "Fabric"),
                           ("answer_query_draft", {"question": "orders per customer", "tables": ["orders"], "schema": "shop"}, "join_path")):
        out = call(tool, **kw)
        assert out["kind"] == "unsupported" and word in out["hint"], tool
    assert not account.statements
    out = call("databricks_metric_view_draft", schema="shop")
    assert out["kind"] == "unsupported" and "snowflake_semantic_view_draft" in out["hint"]


def test_the_snowflake_tool_refuses_elsewhere(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_PLATFORM", raising=False)
    out = call("snowflake_semantic_view_draft")
    assert out["kind"] == "unsupported" and "KRUSGRAPH_PLATFORM=snowflake" in out["hint"]


# ------------------------------------------------------------------ sign-in ---------------------------------------

def test_missing_settings_and_missing_sign_in_are_explained(account, monkeypatch):
    monkeypatch.delenv("SNOWFLAKE_WAREHOUSE")
    out = call("plan_backend", schema="shop")
    assert out["kind"] == "server_config" and "SNOWFLAKE_WAREHOUSE" in out["error"]
    monkeypatch.setenv("SNOWFLAKE_WAREHOUSE", sx.WAREHOUSE)
    monkeypatch.delenv("SNOWFLAKE_OAUTH_TOKEN")
    monkeypatch.setattr(adapter, "secret", lambda name: os.environ.get(name, ""))
    out = call("plan_backend", schema="shop")
    assert out["kind"] == "sign_in" and "SNOWFLAKE_PRIVATE_KEY_PATH" in out["error"]
    assert not account.statements


def test_a_401_is_a_sign_in_answer(account):
    account.fail[adapter.COLUMNS_SQL.format(database='"ANALYTICS"', schema="shop")] = (401, {"code": "390303", "message": "Invalid OAuth access token."})
    assert call("plan_backend", schema="shop")["kind"] == "sign_in"


def test_the_key_pair_jwt_has_snowflakes_claims_and_verifies(tmp_path):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    import base64
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = adapter.make_jwt("xy12345.eu-west-1", "someone", key, now=1_000_000)
    head, claims, sig = token.split(".")
    pad = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))  # noqa: E731
    c = json.loads(pad(claims))
    assert json.loads(pad(head)) == {"alg": "RS256", "typ": "JWT"}
    assert c["sub"] == "XY12345.SOMEONE" and c["iss"].startswith("XY12345.SOMEONE.SHA256:")
    assert c["exp"] - c["iat"] < 3600
    key.public_key().verify(pad(sig), f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    pem = tmp_path / "rsa_key.p8"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    assert adapter.public_key_fingerprint(adapter.load_private_key(str(pem))) == adapter.public_key_fingerprint(key)
    # "Authenticating to the server": upper case; a locator without its region; other periods become hyphens
    assert adapter.account_for_jwt("myorg-myaccount") == "MYORG-MYACCOUNT"
    assert adapter.account_for_jwt("myorg.myaccount") == "MYORG-MYACCOUNT"
    assert adapter.account_for_jwt("xy12345.us-east-2.aws") == "XY12345"
    assert adapter.account_for_jwt("https://myorg-myaccount.snowflakecomputing.com") == "MYORG-MYACCOUNT"


def test_key_pair_headers_from_the_environment(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = tmp_path / "rsa_key.p8"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    monkeypatch.setattr(adapter, "secret", lambda name: os.environ.get(name, ""))
    monkeypatch.delenv("SNOWFLAKE_OAUTH_TOKEN", raising=False)
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "myorg-myaccount")
    monkeypatch.setenv("SNOWFLAKE_USER", "someone")
    monkeypatch.setenv("SNOWFLAKE_PRIVATE_KEY_PATH", str(pem))
    h = adapter.env_auth()()
    assert h[adapter.TOKEN_TYPE_HEADER] == "KEYPAIR_JWT" and h["Authorization"].startswith("Bearer ey")


# ------------------------------------------------------------------ boundaries -------------------------------------

def test_the_dialect_and_the_engine_stay_apart():
    from fabric_backend import evidence
    assert SNOWFLAKE.with_catalog("DB").table("shop", 'o"dd') == '"DB"."shop"."o""dd"'
    assert evidence.key_sql("shop", "t", ["a"], SNOWFLAKE.with_catalog("DB")).endswith('FROM "DB"."shop"."t"')
    from fabric_backend.dialects import DATABRICKS
    assert DATABRICKS.view_comment("x") == " COMMENT 'x'" and SNOWFLAKE.view_comment("x") == " COMMENT = 'x'"


def test_the_hosted_server_does_not_import_the_snowflake_adapter():
    for name in ("server.py", "access.py", "entra.py"):
        text = (ROOT / "fabric_backend" / name).read_text(encoding="utf-8")
        assert "snowflake_drafts" not in text and "platforms.snowflake" not in text and "snowflake as _snowflake" not in text, name


def test_no_credential_in_the_repository():
    for p in (ROOT / "fabric_backend" / "platforms" / "snowflake.py", ROOT / "fabric_backend" / "snowflake_drafts.py", ROOT / "docs" / "SNOWFLAKE.md"):
        text = p.read_text(encoding="utf-8")
        assert "BEGIN PRIVATE KEY" not in text and "BEGIN RSA PRIVATE KEY" not in text


def test_docs_give_every_snowflake_tool_its_line_with_the_code_status():
    md = (ROOT / "docs" / "SNOWFLAKE.md").read_text(encoding="utf-8")
    rows = {}
    for r in md.splitlines():
        if r.startswith("| `"):
            cells = [c.strip() for c in r.split("|")[1:-1]]
            for name in re.findall(r"`([a-z_]+)`", cells[0]):
                rows[name] = cells[1]
    for tool, (status, _note) in adapter.TOOLS.items():
        assert rows.get(tool) == status, tool
    for tool in adapter.NOT_ON_SNOWFLAKE:
        assert rows.get(tool) in ("Not on Snowflake", "Planned"), tool
    assert "never run against a Snowflake account" in md and "not affiliated with Snowflake" in md
    low = md.lower()
    assert "partner" not in low and "integrated with" not in low and "works with" not in low


def test_snowflakes_upper_case_names_plan_as_the_lower_case_seed(account):
    """Unquoted names are stored in upper case (CUSTOMERS.CUSTOMER_ID); the name rules read them the same way."""
    account.columns = [{**r, "TABLE_SCHEMA": "SHOP", "TABLE_NAME": r["TABLE_NAME"].upper(), "COLUMN_NAME": r["COLUMN_NAME"].upper()}
                       for r in sx.columns_rows()]
    out = call("plan_backend", schema="shop")
    fabric = plan(seed.schema("shop"))
    assert out["summary"].lower() == fabric.summary().lower()
    assert 'SHOW PRIMARY KEYS IN SCHEMA "ANALYTICS"."SHOP"' in account.statements
    assert {t.lower(): v["rule"] for t, v in out["keys"].items()} == {t: r for t, (_, r) in fabric.keys.items()}


def test_a_refused_show_imported_keys_keeps_the_declared_primary_keys(account):
    """SHOW IMPORTED KEYS has no reference page; when it fails, SHOW PRIMARY KEYS still gives K0."""
    account.primary = sx.pk("customers", ["customer_id"])
    account.fail['SHOW IMPORTED KEYS IN SCHEMA "ANALYTICS"."shop"'] = (422, {"code": "001003", "message": "SQL compilation error: syntax error"})
    out = call("plan_backend", schema="shop")
    assert out["keys"]["customers"]["rule"] == "K0"
