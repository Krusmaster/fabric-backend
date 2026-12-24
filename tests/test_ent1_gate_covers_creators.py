"""Round ENT1: the dormant paid-feature check (entitlements.py) covers every creating tool.

Before ENT1, create_gold_views, create_pipeline, create_report and publish_catalog were missing from FEATURES, so with
KRUSGRAPH_ENTITLEMENTS=1 they would have created items for free. create_backend stays free on purpose (one API per
workspace, docs/ENTITLEMENTS.md); every other creating tool must be paid with dry_run=false and free as a dry run.
"""
from fabric_backend import entitlements, server, switches

FREE_CREATORS = {"create_backend"}


def _creators():
    """The hosted server's creating tools. switches.KNOWN also holds the local server's tools (mcp_server.py: the
    Databricks tools, record_decision) once another test imports it; the check runs only on the hosted server."""
    hosted = set(server.mcp._tool_manager._tools)
    return {n for n in switches.KNOWN if n in hosted and switches.creates(n, switches.KNOWN.get(n))}


def test_every_creating_tool_but_create_backend_is_a_paid_feature():
    paid = set().union(*entitlements.FEATURES.values())
    creators = _creators()
    assert {"create_gold_views", "create_pipeline", "create_report", "publish_catalog"} <= creators
    assert sorted(creators - FREE_CREATORS - paid) == []


def test_the_new_ones_are_paid_only_when_they_write():
    for tool in ("create_gold_views", "create_pipeline", "create_report", "publish_catalog"):
        assert entitlements.feature_of(tool, False) == "create", tool
        assert entitlements.feature_of(tool, True) is None, tool


def test_create_backend_stays_free_without_marketplace(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    assert entitlements.feature_of("create_backend", False) is None
