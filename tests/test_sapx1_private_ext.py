"""Round SAPX1 (14 December 2026): the SAP pack is part of the hosted service and is not in this repository.

Without the private package `krusgraph_sap_pack` the SAP pack's rules do not fire, the plan is the generic rules'
alone, the tools that need the pack say it is not installed, and nothing crashes. With a plugin installed (here a fake
one with invented tables only, tests/fixtures/sapx1_fake_pack) its pack and its parts are used through
fabric_backend/private_ext.py. These tests must pass without the private package.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from fabric_backend import declared_rules, ddic, pack_manifest, private_ext as plugins, sap_pack, sap_terms
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table

FAKE = Path(__file__).parent / "fixtures" / "sapx1_fake_pack"


@pytest.fixture
def fake():
    sys.path.insert(0, str(FAKE))
    try:
        module = importlib.import_module("fake_sap_pack")
        with plugins.use(module):
            yield module
    finally:
        sys.path.remove(str(FAKE))
        for name in [n for n in sys.modules if n == "fake_sap_pack" or n.startswith("fake_sap_pack.")]:
            del sys.modules[name]


@pytest.fixture
def without():
    with plugins.use():
        yield


def _alpha() -> Schema:
    tables = [Table("alpha_head", [Column("ZCLI"), Column("ZDOC"), Column("ZNAME")]),
              Table("alpha_item", [Column("ZCLI"), Column("ZDOC"), Column("ZPOS"), Column("ZQTY")])]
    return Schema({t.name: t for t in tables})


def _shop() -> Schema:
    tables = [Table("customers", [Column("customer_id", "int"), Column("name")]),
              Table("orders", [Column("order_id", "int"), Column("customer_id", "int"), Column("amount", "decimal")])]
    return Schema({t.name: t for t in tables})


# ------------------------------------------------------------------ the fallback: no SAP pack in this build

def test_the_sap_pack_is_not_in_the_repository():
    assert not (sap_pack.PACKS / "sap").exists()
    assert "sap" not in {p.name for p in sap_pack.PACKS.iterdir() if p.is_dir()}


def test_without_the_plugin_the_sap_pack_is_not_available(without):
    assert not plugins.installed() and not plugins.sap_installed() and plugins.packages() == []
    assert "sap" not in sap_pack.available()
    assert not sap_pack.installed("sap")
    assert "sap" not in pack_manifest.available()
    assert {"salesforce", "dynamics365", "younium_salesforce"} <= set(sap_pack.available())    # the other packs stay


def test_without_the_plugin_the_sap_pack_loads_empty_and_matches_nothing(without):
    p = sap_pack.load("sap")
    assert p["installed"] is False and p["tables"] == {} and p["relationships"] == []
    assert plugins.NOT_INSTALLED in p["note"]
    assert sap_pack.match(_alpha(), "sap") is None
    assert sap_pack.match_any(_alpha()) is None
    assert sap_pack.pack_table("alpha_head") is None
    assert pack_manifest.header("sap") == {}


def test_without_the_plugin_the_generic_rules_alone_make_the_plan(without):
    p = plan(_shop())
    assert p.pack is None
    assert p.keys["customers"][1] != sap_pack.RULE and p.keys["orders"][1] != sap_pack.RULE
    assert [(r.source, r.target) for r in p.relationships] == [("orders", "customers")]
    assert all(r.rule != sap_pack.RULE for r in p.relationships)
    q = plan(_alpha())                                           # tables the fake pack would know: no pack rule fires
    assert q.pack is None
    assert all(rule != sap_pack.RULE for _, rule in q.keys.values())


def test_without_the_plugin_sap_pack_draft_says_it_is_not_installed(without):
    out = sap_pack.draft(plan(_alpha()))
    assert out["installed"] is False
    assert "not installed in this build" in out["summary"]
    assert out["note"] == plugins.NOT_INSTALLED
    assert "part of the hosted Krusgraph service" in out["note"]


def test_without_the_plugin_the_sap_rules_do_not_fire_and_say_why(without):
    s = _alpha()
    assert ddic.present(s) is False and sap_terms.present(s) is False
    assert ddic.digest(plan(s)) is None and sap_terms.digest(None) is None
    assert sap_terms.describe(plan(s), "alpha_head", "ZDOC") is None
    assert sap_terms.alt_label(plan(s), "alpha_head", "ZDOC") is None
    assert sap_terms.contract_rules(None) == [] and declared_rules.measures(None, {"alpha_head"}, set()) == []
    assert ddic.RULE == "SAP DDIC" and sap_terms.RULE == "SAP terms" and declared_rules.RULE == "declared rules file"
    for call in (lambda: ddic.plan(s, None), lambda: sap_terms.check(plan(s), s, None),
                 lambda: declared_rules.load({"format": "krusgraph-declared-rules", "version": 0})):
        with pytest.raises(plugins.NotInstalled, match="not installed in this build"):
            call()
    with pytest.raises(AttributeError, match="not installed in this build"):
        ddic.candidates_that_do_not_exist                                          # noqa: B018


def test_a_rules_file_without_the_plugin_is_a_plain_error(without):
    p = plan(_shop())
    with pytest.raises(ValueError, match="not installed in this build"):
        declared_rules.apply(p, lambda sql: [], {"format": "krusgraph-declared-rules", "version": 0})
    assert p.declared_rules is None


def test_switched_off_by_the_environment(monkeypatch):
    monkeypatch.setenv(plugins.OFF, "off")
    with plugins.use():
        plugins._state["loaded"] = False                      # read the environment again inside the block
        assert plugins.packages() == [] and plugins.errors() == {}


def test_an_absent_package_is_not_an_error():
    assert plugins._import("_sapx1_no_such_package") == (None, None)


# ------------------------------------------------------------------ the seam: an installed plugin is used

def test_a_plugin_adds_its_pack_and_the_pack_rule_fires(fake):
    assert plugins.installed("fake_sap_pack") and plugins.sap_installed() and "sap" in sap_pack.available()
    assert sap_pack.pack_dir("sap") == FAKE / "fake_sap_pack" / "packs" / "sap"
    assert sap_pack.problems(sap_pack.load("sap")) == []
    p = plan(_alpha())
    assert p.pack["pack"] == "sap" and p.pack["rule"] == sap_pack.RULE
    assert p.keys["alpha_item"] == (["ZCLI", "ZDOC", "ZPOS"], sap_pack.RULE)
    assert [(r.source, r.target, r.rule) for r in p.relationships] == [("alpha_item", "alpha_head", sap_pack.RULE)]
    assert sap_pack.draft(p)["summary"].startswith("2 SAP table(s) recognised, 1 pack relationship(s) apply")


def test_a_plugin_part_is_handed_on_and_a_missing_part_falls_back(fake):
    assert ddic.RULE == "fake dictionary"                     # the fake's own part
    assert sap_terms.RULE == "SAP terms" and sap_terms.present(_alpha()) is False    # not among its PARTS: the fallback


def test_after_a_plugin_block_the_build_is_as_before(without):
    assert "sap" not in sap_pack.available() and ddic.RULE == "SAP DDIC"


def test_the_other_packs_are_untouched_by_a_plugin(fake):
    assert {"salesforce", "dynamics365", "younium_salesforce", "sap"} <= set(sap_pack.available())
    assert sap_pack.pack_dir("salesforce") == sap_pack.PACKS / "salesforce"


def test_a_package_of_another_api_is_not_used(monkeypatch):
    class Old:
        API = 0
    monkeypatch.setitem(sys.modules, "_sapx1_old_api", Old)    # imported by name, like the real package
    monkeypatch.setattr(plugins, "PACKAGES", ("_sapx1_old_api",))
    with plugins.use():
        plugins._state["loaded"] = False
        assert plugins.packages() == [] and "API 0" in plugins.errors()["_sapx1_old_api"]


def test_more_than_one_private_package_each_with_its_parts(fake, monkeypatch):
    """ACC2 and later: a second private package's part is found by name; the first package that lists a part wins."""
    import types
    other = types.ModuleType("_sapx1_other")
    other.API, other.PARTS = 1, ("build_engine", "ddic")
    engine = types.ModuleType("_sapx1_other.build_engine")
    engine.NAME = "a second private part"
    monkeypatch.setitem(sys.modules, "_sapx1_other", other)
    monkeypatch.setitem(sys.modules, "_sapx1_other.build_engine", engine)
    with plugins.use(fake, other):
        assert [m.__name__ for m in plugins.packages()] == ["fake_sap_pack", "_sapx1_other"]
        assert plugins.part("build_engine").NAME == "a second private part"
        assert plugins.attr("ddic", "RULE", {}) == "fake dictionary"          # listed by both: the first package's
        assert plugins.part("not_a_part") is None
        assert plugins.plugin_packs() == {"sap": FAKE / "fake_sap_pack" / "packs" / "sap"}   # no PACKS: adds no pack


# ------------------------------------------------------------------ /check's in-browser engine

def _zip_names() -> list[str]:
    import io
    import zipfile
    from fabric_backend import browser_check
    browser_check._ZIP = None
    try:
        return zipfile.ZipFile(io.BytesIO(browser_check.engine_zip())).namelist()
    finally:
        browser_check._ZIP = None


def test_the_engine_zip_carries_a_private_package_only_when_it_opts_in(fake, monkeypatch):
    assert not any(n.startswith("fake_sap_pack/") for n in _zip_names())          # BROWSER unset: server only
    assert plugins.browser_files() == []
    monkeypatch.setattr(fake, "BROWSER", True, raising=False)
    names = _zip_names()
    assert {"fake_sap_pack/__init__.py", "fake_sap_pack/ddic.py", "fake_sap_pack/packs/sap/alpha.json"} <= set(names)
    assert not any(n.startswith("fake_sap_pack/") and n.endswith(".md") for n in names)


def test_without_the_pack_the_engine_zip_is_fabric_backend_alone(without):
    names = _zip_names()
    assert names and all(n.startswith("fabric_backend/") for n in names)
    assert not any(n.startswith("fabric_backend/packs/sap/") for n in names)


@pytest.mark.parametrize("style", ["upper", "lower", "prefix"])
def test_match_with_and_without_prefix(fake, style):
    """The engine (sap_pack.match, public) finds a pack's tables as ALPHA_HEAD, alpha_head and sap_alpha_head, with
    upper- or lower-case columns: shown on the fake pack's invented tables (evidence register E06)."""
    name = {"upper": str.upper, "lower": str.lower, "prefix": lambda n: "sap_" + n.lower()}[style]
    col = str.upper if style == "upper" else str.lower
    tables = [Table(name("alpha_head"), [Column(col("ZCLI")), Column(col("ZDOC")), Column(col("ZNAME"))]),
              Table(name("alpha_item"), [Column(col("ZCLI")), Column(col("ZDOC")), Column(col("ZPOS")), Column(col("ZQTY"))])]
    m = sap_pack.match(Schema({t.name: t for t in tables}))
    assert m is not None and sorted(m.tables.values()) == ["ALPHA_HEAD", "ALPHA_ITEM"]
    item = next(t for t, n in m.tables.items() if n == "ALPHA_ITEM")
    assert [c.upper() for c in m.keys[item]] == ["ZCLI", "ZDOC", "ZPOS"]
    assert {(m.tables[r["source"]], m.tables[r["target"]]) for r in m.relationships} == {("ALPHA_ITEM", "ALPHA_HEAD")}
