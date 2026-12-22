"""SEAM1 (22 December 2026): the seam for private modules (fabric_backend/private_ext.py, docs/PRIVATE-MODULES.md).

Without a private package nothing changes: no pack is added or replaced, no part is found, /check's engine zip holds only
fabric_backend's own files. With one (a tiny fake package written to a tmp dir and put on sys.path; no network), its
packs join the registry, a private pack of a public pack's name wins and is logged once, its parts are found by name,
and BROWSER False keeps its files out of the engine zip."""
from __future__ import annotations

import importlib
import io
import json
import logging
import shutil
import sys
import textwrap
import zipfile

import pytest

from fabric_backend import browser_check, pack_manifest, private_ext, sap_pack, sources_page

FAKE = "seam1_fake_private_pkg"


def _public_packs() -> list[str]:
    return sorted(p.name for p in sap_pack.PACKS.iterdir() if p.is_dir())


def test_without_a_private_package_it_says_not_installed_and_changes_nothing():
    with private_ext.use():
        assert private_ext.status() == "not installed"
        assert private_ext.packages() == [] and not private_ext.installed() and private_ext.errors() == {}
        assert private_ext.plugin_packs() == {} and private_ext.shadowed() == []
        assert private_ext.part("build_engine") is None
        assert private_ext.browser_files() == []
        assert sap_pack.available() == _public_packs()
        for p in _public_packs():
            assert sap_pack.pack_dir(p) == sap_pack.PACKS / p
            for mod in sap_pack.load(p)["modules"]:
                assert sap_pack.module_path(mod["file"]) == sap_pack.PACKS.parent / mod["file"]
        assert pack_manifest.available() == sorted(p for p in _public_packs() if (sap_pack.PACKS / p / "manifest.yaml").is_file())
        names = zipfile.ZipFile(io.BytesIO(browser_check.engine_zip())).namelist()
        assert names and all(n.startswith("fabric_backend/") for n in names)


def test_an_absent_package_is_not_an_error():
    assert private_ext._import("seam1_no_such_package_anywhere") == (None, None)


def test_the_off_switch_ignores_installed_packages(monkeypatch):
    monkeypatch.setenv(private_ext.OFF, "off")
    monkeypatch.setattr(private_ext, "PACKAGES", ("json",))          # any importable module: still not looked at
    with private_ext.use():
        private_ext._state["loaded"] = False
        assert private_ext.packages() == [] and private_ext.status() == "not installed"


def _fake_package(root, browser: bool = False, api: int = 1):
    """A tiny private package: a new pack, a copy of the public salesforce pack with another title, and one part."""
    pkg = root / FAKE
    (pkg / "packs").mkdir(parents=True)
    shutil.copytree(sap_pack.PACKS / "dynamics365", pkg / "packs" / "seam1_private")
    shutil.copytree(sap_pack.PACKS / "salesforce", pkg / "packs" / "salesforce")
    f = pkg / "packs" / "salesforce" / "salesforce.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    doc["title"] = "Private copy of the Salesforce pack"
    f.write_text(json.dumps(doc), encoding="utf-8")
    (pkg / "__init__.py").write_text(textwrap.dedent(f"""
        from pathlib import Path
        API = {api}
        PACKS = Path(__file__).parent / "packs"
        PARTS = ("build_engine",)
        BROWSER = {browser}
    """), encoding="utf-8")
    (pkg / "build_engine.py").write_text("def hello():\n    return 'private part'\n", encoding="utf-8")
    return pkg


@pytest.fixture
def fake(tmp_path, monkeypatch):
    _fake_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in [n for n in sys.modules if n == FAKE or n.startswith(FAKE + ".")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    monkeypatch.setattr(private_ext, "PACKAGES", (FAKE,))
    with private_ext.use():
        private_ext._state["loaded"] = False                        # look for PACKAGES as a real start does
        yield importlib.import_module(FAKE)
    for name in [n for n in sys.modules if n == FAKE or n.startswith(FAKE + ".")]:
        del sys.modules[name]


def test_a_private_package_is_found_and_its_packs_join_the_registry(fake):
    assert private_ext.installed(FAKE) and private_ext.packages() == [fake]
    assert "seam1_private" in private_ext.status() and "build_engine" in private_ext.status()
    assert sap_pack.available() == sorted(set(_public_packs()) | {"seam1_private"})
    assert sap_pack.load("seam1_private")["tables"] == sap_pack.load("dynamics365")["tables"]
    assert sap_pack.pack_dir("seam1_private") == fake.PACKS / "seam1_private"
    assert "seam1_private" in pack_manifest.available()


def test_a_private_pack_with_a_public_name_wins_and_is_logged_once(fake, caplog):
    with caplog.at_level(logging.INFO, logger="fabric_backend.private_ext"):
        assert sap_pack.load("salesforce")["modules"][0]["title"] == "Private copy of the Salesforce pack"
        sap_pack.available(), sap_pack.pack_dir("salesforce"), private_ext.plugin_packs()
    lines = [r.getMessage() for r in caplog.records if "replaces the public pack" in r.getMessage()]
    assert lines == [f"private pack 'salesforce' replaces the public pack of the same name ({fake.PACKS / 'salesforce'})"]
    assert private_ext.shadowed() == ["salesforce"]
    assert pack_manifest.path("salesforce") == fake.PACKS / "salesforce" / "manifest.yaml"
    mod = sap_pack.load("salesforce")["modules"][0]
    assert sap_pack.module_path(mod["file"]) == fake.PACKS / "salesforce" / "salesforce.json"
    assert sources_page.pack_facts("salesforce")["pack"] == "salesforce"
    assert sap_pack.load("sap")["modules"] and sap_pack.pack_dir("sap") == sap_pack.PACKS / "sap"   # the rest stays public


def test_a_private_part_is_found_by_name(fake):
    engine = private_ext.part("build_engine")
    assert engine.__name__ == f"{FAKE}.build_engine" and engine.hello() == "private part"
    assert private_ext.part("no_such_part") is None


def test_browser_false_keeps_the_package_out_of_the_engine_zip(fake):
    assert fake.BROWSER is False and private_ext.browser_files() == []
    names = zipfile.ZipFile(io.BytesIO(browser_check.engine_zip())).namelist()
    assert all(n.startswith("fabric_backend/") for n in names) and not any(FAKE in n for n in names)


def test_browser_true_would_put_the_package_in_the_engine_zip(fake, monkeypatch):
    monkeypatch.setattr(fake, "BROWSER", True)
    browser_check._ZIP = None
    try:
        names = zipfile.ZipFile(io.BytesIO(browser_check.engine_zip())).namelist()
        assert f"{FAKE}/build_engine.py" in names and f"{FAKE}/packs/salesforce/salesforce.json" in names
        assert f"{FAKE}/packs/salesforce/manifest.yaml" not in names
    finally:
        browser_check._ZIP = None


def test_a_package_with_another_api_is_not_used(tmp_path, monkeypatch):
    _fake_package(tmp_path, api=2)
    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop(FAKE, None)
    importlib.invalidate_caches()
    monkeypatch.setattr(private_ext, "PACKAGES", (FAKE,))
    with private_ext.use():
        private_ext._state["loaded"] = False
        assert private_ext.packages() == [] and private_ext.status() == "not installed"
        assert private_ext.errors() == {FAKE: f"{FAKE} has API 2; this build reads API 1"}
        assert sap_pack.available() == _public_packs()
    sys.modules.pop(FAKE, None)
