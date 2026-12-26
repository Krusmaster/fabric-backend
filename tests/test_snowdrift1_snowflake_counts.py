"""SNOWDRIFT1 (26 December 2026): the Snowflake semantic view draft takes validate_plan's counts, as the Databricks
constraints draft does. A semantic view joins along every relationship it lists, so with the counts only a relationship
whose count held is written under `relationships:`; one that failed its count or was not counted is listed in a comment
block at the end of the YAML with its rule, the count and the reason. Without the counts every relationship is written
as before and marked "not counted", in the YAML and in the tool's note. Snowflake is mocked (tests/snowflake_support.py)."""
from __future__ import annotations

import inspect
import json
import pathlib

import pytest
import yaml

import snowflake_support as sx
from fabric_backend import databricks_drafts, evidence, mcp_server, seed, snowflake_drafts
from fabric_backend.infer import plan
from fabric_backend.platforms import snowflake as adapter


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


def names(doc) -> set[tuple[str, str]]:
    return {(r["left_table"], r["right_table"]) for r in doc.get("relationships") or []}


def shop():
    return plan(seed.schema("shop"))


def counted(p, bad: dict | None = None, drop: tuple = (), keys: dict | None = None) -> dict:
    """A validate answer in evidence.validate's shape: every key unique in 10 rows and every relationship holding for
    60 rows, except `bad` ((source, target) -> orphans), `drop` (not counted) and `keys` (table -> verdict)."""
    ks = []
    for t, (cols, rule) in p.keys.items():
        verdict = (keys or {}).get(t, evidence.key_verdict(10, 0, 10))
        ks.append({"table": t, "columns": cols, "rule": rule, "rows": 10, "nulls": 0,
                   "distinct": 10 if verdict.startswith("unique") else 8, "verdict": verdict})
    rels = []
    for r in p.relationships:
        if (r.source, r.target) in drop:
            continue
        orphans = (bad or {}).get((r.source, r.target), 0)
        rels.append({"source": r.source, "columns": r.source_cols, "target": r.target, "target_columns": r.target_cols,
                     "rule": r.rule, "rows_with_value": 60, "orphans": orphans, "verdict": evidence.relationship_verdict(60, orphans)})
    return {"keys": ks, "relationships": rels}


def tail_comments(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("#   ")]


# ------------------------------------------------------------------ the pure draft --------------------------------

def test_the_draft_takes_the_validation_result_as_the_databricks_draft_does():
    ours = inspect.signature(snowflake_drafts.semantic_view).parameters["validation"]
    theirs = inspect.signature(databricks_drafts.constraints).parameters["validation"]
    assert ours.default is None and theirs.default is None and ours.annotation == theirs.annotation


def test_counted_good_goes_in_and_counted_bad_and_uncounted_stay_out_with_comments():
    p = shop()
    before = snowflake_drafts.semantic_view(p, "ANALYTICS")
    every = names(yaml.safe_load(before["yaml"]))
    assert ("orders", "customers") in every and ("order_items", "orders") in every and len(every) >= 3
    v = counted(p, bad={("orders", "customers"): 25}, drop=(("order_items", "orders"),))
    out = snowflake_drafts.semantic_view(p, "ANALYTICS", validation=v)
    doc = yaml.safe_load(out["yaml"])                                        # the comment block leaves the YAML valid
    assert names(doc) == every - {("orders", "customers"), ("order_items", "orders")}
    assert out["validated"] is True and out["relationships"] == len(doc["relationships"]) == len(every) - 2
    held_back = {h["relationship"].split(" -> ")[0]: h for h in out["relationships_held_back"]}
    bad = held_back["orders.customer_id"]
    rule = next(r.rule for r in p.relationships if (r.source, r.target) == ("orders", "customers"))
    assert bad["count"] == "35 of 60" and bad["rule"] == rule and "25 of 60 rows with a value find no row in customers" in bad["why"]
    missing = held_back["order_items.order_id"]
    assert missing["count"] == "not counted" and "did not count" in missing["why"]
    assert out["relationships_not_counted"] == 1 and "1 counted and failed, 1 not counted" in out["counts"]
    comments = tail_comments(out["yaml"])
    assert len(comments) == 2 and out["yaml"].rstrip().endswith(comments[-1])   # the section is the end of the file
    assert any(c.startswith("#   orders.customer_id -> customers.customer_id | " + rule + " | 35 of 60 | ") for c in comments)
    assert any(" | not counted | " in c and c.startswith("#   order_items.order_id -> orders.order_id | ") for c in comments)
    assert all("\n" not in c and len(c.split(" | ")) == 4 for c in comments)
    assert "# counted: holds for all 60 rows with a value" in out["yaml"] and "NOT COUNTED" not in out["yaml"]
    for sql in (out["verify_sql"], out["create_sql"]):
        assert sql.count("$$") == 2 and "35 of 60" in sql


def test_a_relationship_that_holds_stays_out_when_the_key_it_points_at_is_not_unique_or_not_counted():
    p = shop()
    v = counted(p, keys={"customers": evidence.key_verdict(10, 0, 8)})
    out = snowflake_drafts.semantic_view(p, "ANALYTICS", validation=v)
    assert all(right != "customers" for _, right in names(yaml.safe_load(out["yaml"])))
    h = next(h for h in out["relationships_held_back"] if h["relationship"].startswith("orders.customer_id"))
    assert h["count"] == "60 of 60" and "not counted unique" in h["why"] and "not unique: 2 duplicate rows" in h["why"]
    v = counted(p)
    v["keys"] = [k for k in v["keys"] if k["table"] != "customers"]
    out = snowflake_drafts.semantic_view(p, "ANALYTICS", validation=v)
    h = next(h for h in out["relationships_held_back"] if h["relationship"].startswith("orders.customer_id"))
    assert "was not counted unique (not counted)" in h["why"]
    v = counted(p)
    next(r for r in v["relationships"] if (r["source"], r["target"]) == ("orders", "customers")).update(rows_with_value=0, orphans=0)
    out = snowflake_drafts.semantic_view(p, "ANALYTICS", validation=v)
    h = next(h for h in out["relationships_held_back"] if h["relationship"].startswith("orders.customer_id"))
    assert h["count"] == "0 of 0" and "nothing to count" in h["why"]


def test_a_declared_foreign_key_needs_a_count_too():
    s = seed.schema("shop")
    base = plan(s)
    r0 = next(r for r in base.relationships if (r.source, r.target) == ("orders", "customers"))
    r0.rule = "R0"
    out = snowflake_drafts.semantic_view(base, "ANALYTICS", validation=counted(base, bad={("orders", "customers"): 1}))
    assert ("orders", "customers") not in names(yaml.safe_load(out["yaml"]))
    assert any(" | R0 | 59 of 60 | " in c for c in tail_comments(out["yaml"]))
    out = snowflake_drafts.semantic_view(base, "ANALYTICS", validation=counted(base))
    assert ("orders", "customers") in names(yaml.safe_load(out["yaml"])) and not out["relationships_held_back"]
    assert not tail_comments(out["yaml"])


def test_without_validation_everything_is_written_and_marked_not_counted():
    p = shop()
    out = snowflake_drafts.semantic_view(p, "ANALYTICS")
    doc = yaml.safe_load(out["yaml"])
    n = len(doc["relationships"])
    assert out["validated"] is False and out["relationships"] == out["relationships_not_counted"] == n and n >= 3
    assert out["relationships_held_back"] == [] and out["counts"].startswith("not counted: ")
    text = out["yaml"]
    assert text.count("    # not counted\n") == n and "# counted:" not in text
    head = text[:text.index("\nrelationships:")]
    assert "# NOT COUNTED: no relationship below was counted against the rows." in head.splitlines()[-3]
    assert snowflake_drafts.semantic_view(p, "ANALYTICS", validation=None) == out


def test_a_comment_cannot_end_the_dollar_quoted_string_or_run_over_a_line():
    assert snowflake_drafts._comment("a$$b\nc") == "a$ $b c"


# ------------------------------------------------------------------ the tool --------------------------------------

def test_the_tool_without_validate_says_not_counted_and_runs_no_count(account):
    out = call("snowflake_semantic_view_draft", schema="shop")
    assert out["validated"] is False and out["note"].startswith("Relationships: not counted: ")
    assert "none was counted against the rows" in out["note"] and "validate=true" in out["note"]
    assert out["yaml"].count("# not counted") == out["relationships"] > 0
    assert not [s for s in account.statements if "orphans" in s or "distinct_keys" in s] and not account.ddl


def test_the_tool_with_validate_counts_and_keeps_only_what_held(account):
    good = call("snowflake_semantic_view_draft", schema="shop", validate=True)
    assert good["validated"] is True and good["relationships_held_back"] == [] and "# not counted" not in good["yaml"]
    assert [s for s in account.statements if "orphans" in s] and not account.ddl
    every = names(yaml.safe_load(good["yaml"]))
    assert ("orders", "customers") in every
    with_value = account.db.execute('SELECT COUNT(*) FROM shop."orders" WHERE customer_id IS NOT NULL').fetchone()[0]
    orphans = 3                                                              # three orders point at a customer that is not there
    account.db.execute('UPDATE shop."orders" SET customer_id = 987654 WHERE order_id IN '
                       '(SELECT order_id FROM shop."orders" WHERE customer_id IS NOT NULL LIMIT 3)')
    out = call("snowflake_semantic_view_draft", schema="shop", validate=True)
    assert names(yaml.safe_load(out["yaml"])) == every - {("orders", "customers")}
    (h,) = out["relationships_held_back"]
    assert h["relationship"] == "orders.customer_id -> customers.customer_id" and h["count"] == f"{with_value - orphans} of {with_value}"
    assert f" | {h['count']} | " in tail_comments(out["yaml"])[0]
    assert "1 left out and listed in a comment at the end of the YAML (1 counted and failed, 0 not counted)" in out["note"]
    assert not account.ddl                                                   # a draft still runs no DDL


def test_the_tool_lists_what_max_items_kept_from_being_counted(account):
    full = call("snowflake_semantic_view_draft", schema="shop", validate=True)
    cut = call("snowflake_semantic_view_draft", schema="shop", validate=True, max_items=1)
    assert cut["relationships"] < full["relationships"] and cut["relationships_not_counted"] >= 1
    assert all(h["count"] == "not counted" for h in cut["relationships_held_back"])
    assert len(tail_comments(cut["yaml"])) == len(cut["relationships_held_back"])


def test_the_tool_description_and_the_docs_say_it():
    doc = mcp_server.snowflake_semantic_view_draft.__doc__
    assert "validate=true" in doc and '"not counted"' in doc and "count held" in doc
    page = (pathlib.Path(__file__).resolve().parents[1] / "docs" / "SNOWFLAKE.md").read_text(encoding="utf-8")
    assert "validate=true" in page and "not counted" in page and "relationships_held_back" in page
    assert "https://docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec" in page
