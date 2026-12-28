"""SYSDOC1 (27 December 2026): the "Systems" part of the docs and the CAS genesisWorld source card behind
KRUSGRAPH_CAS_GENESISWORLD (off by default: off, every card list and plan is as before)."""
import json
import re
from pathlib import Path

import pytest

from fabric_backend import card_masters, card_switches, concept_masters, ingest_plan as ip, pages, system_pages

ROOT = Path(__file__).resolve().parent.parent
FLAG = "KRUSGRAPH_CAS_GENESISWORLD"
MAIN_CARDS = {"sap", "dataverse", "business_central", "finance_supply_chain", "salesforce", "hubspot", "fortnox",
              "sql_server", "file"}
BANNED = [r"integrated with", r"works with", r"\bpartners?\b", r"\bcertified\b", r"\bverified\b", r"\bofficial\b",
          r"supported by", r"\bproven\b", r"seamless", r"one-click", r"\bthe only\b"]


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


def test_off_the_card_is_not_read(off):
    assert set(ip.cards()) == MAIN_CARDS
    assert ip.detect("revenue per customer in CAS genesisWorld") == []
    plan = ip.build("revenue per customer", systems=["CAS genesisWorld"])
    assert plan["systems"] == [] and any(q.startswith("No source card for: CAS genesisWorld") for q in plan["questions"])


def test_on_the_card_is_sound_and_asks_instead_of_guessing(on):
    assert set(ip.cards()) == MAIN_CARDS | {"cas_genesisworld"} and ip.problems() == []
    assert ip.detect("revenue per customer in CAS genesisWorld") == ["cas_genesisworld"]
    assert ip.detect("the CAS number of a substance") == []          # "CAS" alone means many things
    s = ip.build("revenue per customer", systems=["genesisworld"])["systems"][0]
    assert s["route"]["route"] == "file_export"                      # the database is not read: no mirroring by guess
    assert s["objects"] == [] and s["objects_note"].startswith("This card has no fixed object list")
    assert any("Which database" in q for q in s["questions"])
    assert any(f["unverified"] for f in s["facts"].values())
    s = ip.build("revenue per customer", systems=["genesisworld"], has=["cas_genesisworld:sql_on_premises"])["systems"][0]
    assert s["route"]["route"] == "mirroring" and s["route"]["rule"] == "I4"


def test_on_the_card_adds_no_master(monkeypatch, on):
    monkeypatch.setenv("KRUSGRAPH_CARD_MASTERS", "1")
    monkeypatch.setenv("KRUSGRAPH_CONCEPT_MASTERS", "1")
    with_card = (card_masters.masters(), concept_masters.masters("product"), concept_masters.masters("supplier"))
    monkeypatch.delenv(FLAG)
    assert with_card == (card_masters.masters(), concept_masters.masters("product"), concept_masters.masters("supplier"))


def test_only_listed_switches_are_honoured():
    assert card_switches.on(FLAG, {FLAG: "yes"}) and not card_switches.on(FLAG, {})
    assert not card_switches.on("KRUSGRAPH_INGEST_PLAN", {"KRUSGRAPH_INGEST_PLAN": "1"})
    assert not card_switches.readable({"switch": "PATH"}, {"PATH": "1"})
    assert card_switches.readable({}, {})
    card = json.loads((ip.CARDS / "cas_genesisworld.json").read_text(encoding="utf-8"))
    assert card["switch"] == FLAG and "match" not in card and card["category"] == "CRM"


def test_the_systems_part_lists_every_card_and_links_cas(monkeypatch):
    monkeypatch.setenv(FLAG, "1")
    monkeypatch.setenv("KRUSGRAPH_SERVICE_DESKS", "1")             # SVC1's cards are listed too
    monkeypatch.setenv("KRUSGRAPH_BANK_FILES", "1")                # and BANK1's
    monkeypatch.setenv("KRUSGRAPH_SIE4", "1")                      # and SIE1's
    ps = pages.docs_pages()
    assert pages.DOCS_GROUPS.index("Systems") == pages.DOCS_GROUPS.index("Choose what to build") + 1
    part = {x["path"]: x for x in ps if x["group"] == "Systems"}
    assert set(part) == {"/docs/systems"} | {f"/docs/systems/{f.stem}" for f in system_pages.DIR.glob("*.md")}   # SYSPAGE1
    assert len(part) >= 22 and "/docs/systems/cas-genesisworld" in part
    table = part["/docs/systems"]["md"]
    repo = (ROOT / "docs" / "SYSTEMS.md").read_text(encoding="utf-8")
    for c in ip.cards().values():
        names = [c["system"].split(" (")[0], c["system"].split(" (")[0].replace("Dynamics 365 ", "")] + c["aliases"]
        assert any(n.lower() in table.lower() for n in names), names
        assert any(n.lower() in repo.lower() for n in names), names
    assert "/docs/systems/cas-genesisworld" in table and "KRUSGRAPH_CAS_GENESISWORLD" in table


def test_no_banned_claim_in_the_new_text():
    texts = [x["md"] for x in pages.docs_pages() if x["group"] == "Systems"]
    texts += [(ROOT / "docs" / "SYSTEMS.md").read_text(encoding="utf-8")]
    texts += [p.read_text(encoding="utf-8") for p in sorted((ROOT / "docs" / "systems").glob("*.md"))]
    prose = [re.sub(r"https?://\S+|\([^)]*\.md[^)]*\)", "", t) for t in texts]
    found = [(b, m.group(0)) for t in prose for b in BANNED for m in re.finditer(b, t, re.IGNORECASE)]
    assert not found


def test_every_system_page_has_the_same_parts_and_flow():
    """SYSPAGE1: nine parts instead of four; the pages are written from page_templates/systems."""
    files = sorted((ROOT / "docs" / "systems").glob("*.md"))
    overview = (ROOT / "docs" / "SYSTEMS.md").read_text(encoding="utf-8")
    assert len(files) >= 21
    tail = ('  L --> K["Krusgraph: plan, check, decisions"]\n'
            '  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, '
            'data agent"]\n```')
    for f in files:
        t = f.read_text(encoding="utf-8")
        assert re.findall(r"^## (.+)$", t, flags=re.M) == [
            "From the system to Fabric items", "The way into Fabric", "Keys to expect", "What Krusgraph knows", "Traps",
            "Data products", "A first step", "Not read, not tried", "Sources"], f.name
        assert t.count("```mermaid\nflowchart LR\n") == 1 and tail in t and '--> L["OneLake: ' in t, f.name
        assert f"(systems/{f.name})" in overview, f.name
        way, sources = t.split("## The way into Fabric")[1].split("\n## ")[0], t.split("## Sources")[1]
        assert "https://" in way or "](" in way, f.name                       # the paths cite where they were read
        assert "2026" in sources or "not read" in sources, f.name             # and the sources carry a date
