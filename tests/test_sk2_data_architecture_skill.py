"""SK2: the skill krusgraph-data-architecture. Its system files are generated from the packs (fabric_backend/skill_reference.py)
and must match them; its frontmatter and size follow Anthropic's Agent Skills rules; every generated file states the
pack's review status; the plugins and the marketplace that carry it are valid."""
import json
import re
from pathlib import Path

import pytest

from fabric_backend import pack_manifest, sap_pack
from fabric_backend import skill_reference as sr

ROOT = Path(__file__).resolve().parents[1]
SKILL = sr.SKILL
COPY = ROOT / "plugin" / "krusgraph" / "skills" / sr.NAME
PLUGIN = ROOT / "plugin" / "krusgraph-data-architecture"
MARKET = ROOT / ".claude-plugin" / "marketplace.json"
RESERVED = re.compile(r"claude|anthropic", re.I)


def frontmatter(path: Path) -> tuple[dict, str]:
    """(top-level key: value pairs, body), read without a YAML library."""
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), path
    head, _, body = text[4:].partition("\n---\n")
    data = {}
    for line in head.splitlines():
        if line.startswith((" ", "-")):                                  # the CLI skill's nested command list
            continue
        key, sep, value = line.partition(":")
        assert sep, (path, line)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        data[key.strip()] = value
    return data, body


def generated() -> dict[str, str]:
    """{file name: text} of the generated system files and cross-system.md, from disk."""
    names = [f"{e['file']}.md" for e in sr.files()] + [f"{sr.CROSS}.md"]
    return {n: (SKILL / sr.REFERENCE / n).read_text(encoding="utf-8") for n in names}


# ------------------------------------------------------------------ generator in sync -----------------------------

def test_regenerating_changes_nothing_and_the_copy_in_the_krusgraph_plugin_is_identical():
    assert sr.stale() == [], "run: python -m fabric_backend.skill_reference --write"
    mine = {p.relative_to(SKILL).as_posix(): p.read_bytes() for p in SKILL.rglob("*") if p.is_file()}
    copy = {p.relative_to(COPY).as_posix(): p.read_bytes() for p in COPY.rglob("*") if p.is_file()}
    assert mine == copy and "SKILL.md" in mine


def test_the_command_exits_one_when_a_file_is_stale_and_names_it(tmp_path, monkeypatch, capsys):
    assert sr.main([]) == 0
    target = SKILL / sr.REFERENCE / "salesforce.md"
    original = target.read_text(encoding="utf-8")
    try:
        target.write_text(original + "edited by hand\n", encoding="utf-8")
        assert sr.main([]) == 1
        assert "salesforce.md" in capsys.readouterr().out
    finally:
        target.write_text(original, encoding="utf-8")
    assert sr.stale() == []


def test_links_between_two_systems_are_in_cross_system_and_named_from_the_younium_file():
    cross = generated()[f"{sr.CROSS}.md"]
    assert "ACCOUNTS.EXTERNAL_CRM_ID -> ACCOUNT.ID" in cross and "(Salesforce and Younium)" in cross
    assert "Most links between systems are the organisation's own" in cross
    younium = generated()["younium.md"]
    assert "ACCOUNTS.EXTERNAL_CRM_ID -> ACCOUNT.ID" not in younium and "`cross-system.md`" in younium
    # the Salesforce objects the Younium pack reads with .include are described once, in salesforce.md
    assert "- **OPPORTUNITY**:" not in younium and "- **OPPORTUNITY**:" in generated()["salesforce.md"]


# ------------------------------------------------------------------ status and sources ----------------------------

def test_every_generated_system_file_states_the_review_status_of_its_pack():
    for e in sr.files():
        text = generated()[f"{e['file']}.md"]
        status = pack_manifest.load(e["pack"])["review_status"]
        head = "\n".join(text.splitlines()[:8])
        assert f"**Status: {status}.**" in head, e["file"]
        assert status == "proposed"                                      # all four packs today; the skill says so
        assert sr.NOT_VERIFIED in head and "Links counted on a real system: 0 of" in head
        assert "candidate from public documentation, not a fact about your data" in head
    assert "**Status: proposed.**" in generated()[f"{sr.CROSS}.md"]
    assert "Every pack below is `proposed`" in (SKILL / "NOTICE.md").read_text(encoding="utf-8")


def test_the_status_line_follows_the_manifest(monkeypatch):
    real = pack_manifest.load

    def reviewed(pack):
        return {**real(pack), "review_status": "reviewed"}
    monkeypatch.setattr(pack_manifest, "load", reviewed)
    text = sr.system_file(sr.files()[0])
    assert "**Status: reviewed.**" in text and "**Status: proposed.**" not in text


def test_no_source_that_was_not_opened_is_shown_as_read():
    lines = [line for text in generated().values() for line in text.splitlines() if line.startswith("- `")]
    seen = 0
    for pack in sap_pack.available():
        for sid, s in sap_pack.load(pack)["sources"].items():
            for line in (x for x in lines if x.startswith(f"- `{sid}`: ")):
                seen += 1
                if s.get("fetched"):
                    assert " Opened. " in line or line.endswith(" Opened."), line
                else:
                    assert " Not opened; cited from public knowledge and unverified." in line and " Opened." not in line, line
    assert seen > 100


# ------------------------------------------------------------------ Agent Skills rules ----------------------------

def test_frontmatter_follows_the_agent_skills_rules():
    fm, body = frontmatter(SKILL / "SKILL.md")
    assert set(fm) == {"name", "description"}
    name, desc = fm["name"], fm["description"]
    assert name == sr.NAME == SKILL.name and len(name) <= 64 and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)
    assert not RESERVED.search(name) and "<" not in name
    assert 0 < len(desc) <= 1024 and not re.search(r"<[^>]+>", desc)
    assert ": " not in desc                                              # a plain YAML scalar stays one string
    assert desc.startswith("Explains ") and "Use when" in desc               # third person, what and when
    assert not re.search(r"\b(I|you|You)\b", desc.split("Use when")[0])
    for word in ("grain", "keys", "SAP", "Dynamics 365", "Salesforce", "Younium", "star schema", "semantic model", "double"):
        assert word in desc, word
    yaml = pytest.importorskip("yaml")
    assert yaml.safe_load((SKILL / "SKILL.md").read_text(encoding="utf-8").split("---")[1]) == fm


def test_skill_md_is_within_the_size_guidance_and_links_every_file_one_level_deep():
    _, body = frontmatter(SKILL / "SKILL.md")
    assert len(body.splitlines()) < 500 and len(body) / 4 < 5000          # "under 500 lines", "under 5k tokens"
    linked = set(re.findall(r"\]\(([^)#]+)\)", body))
    files = {p.relative_to(SKILL).as_posix() for p in SKILL.rglob("*") if p.is_file()} - {"SKILL.md"}
    assert files == linked, (files - linked, linked - files)
    for p in (SKILL / sr.REFERENCE).glob("*.md"):
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"\]\([^)]*\.md\)", text), p.name                # reference files link nowhere further
        n = len(text.splitlines())
        assert n <= 400, (p.name, n)
        if n > 100:
            assert "\n## Contents\n" in text, p.name


def test_the_skill_is_markdown_only_and_names_only_tools_the_server_defines():
    assert {p.suffix for p in SKILL.rglob("*") if p.is_file()} == {".md"}   # v1 has no scripts
    from fabric_backend import server
    defined = {m.group(1) for m in re.finditer(r"^def (\w+)\(", Path(server.__file__).read_text(encoding="utf-8"), re.M)}
    named = set()
    for p in SKILL.rglob("*.md"):
        named |= set(re.findall(r"Krusgraph:(\w+)", p.read_text(encoding="utf-8")))
    assert {"plan_backend", "validate_plan", "join_path", "suggest_relationships"} <= named <= defined


def test_no_skill_or_plugin_name_contains_claude_or_anthropic():
    skills = list((ROOT / "plugin").glob("*/skills/*/SKILL.md")) + [ROOT / "fabric_backend" / "skills" / "SKILL.md"]
    assert len(skills) >= 4
    for p in skills:
        fm, _ = frontmatter(p)
        assert fm["name"] and not RESERVED.search(fm["name"]), p
        if p.parent.parent.name == "skills" and p.parents[2].name != "fabric_backend":
            assert not RESERVED.search(p.parent.name), p
    for p in (ROOT / "plugin").glob("*/.claude-plugin/plugin.json"):
        assert not RESERVED.search(json.loads(p.read_text(encoding="utf-8"))["name"]), p
    market = json.loads(MARKET.read_text(encoding="utf-8"))
    assert not RESERVED.search(market["name"]) and not market["name"].startswith("claudeai-")
    assert not any(RESERVED.search(e["name"]) for e in market["plugins"])


def test_the_three_skill_descriptions_name_their_boundaries():
    mine, _ = frontmatter(SKILL / "SKILL.md")
    backend, _ = frontmatter(ROOT / "plugin" / "krusgraph" / "skills" / "fabric-graph-backend" / "SKILL.md")
    cli, _ = frontmatter(ROOT / "fabric_backend" / "skills" / "SKILL.md")
    assert "Knowledge only" in mine["description"] and "reads no data" in mine["description"]
    assert "connector or command line is covered by their own skills" in mine["description"]
    assert "GraphQL" not in mine["description"] and "Fabric" not in mine["description"]
    assert "krusgraph-data-architecture" in backend["description"] and "connector" in backend["description"]
    assert "command-line" in cli["description"]


# ------------------------------------------------------------------ plugins and marketplace -----------------------

def test_the_plugin_manifests_and_the_marketplace_are_valid_json_with_matching_names():
    market = json.loads(MARKET.read_text(encoding="utf-8"))
    assert {"name", "owner", "plugins"} <= set(market) and market["owner"]["name"] and market["description"]
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", market["name"]) and ".." not in market["name"]
    entries = {e["name"]: e for e in market["plugins"]}
    assert set(entries) == {"krusgraph", "krusgraph-data-architecture"} and len(entries) == len(market["plugins"])
    for name, e in entries.items():
        assert e["source"].startswith("./") and ".." not in e["source"] and "\\" not in e["source"]
        root = ROOT / e["source"]
        manifest = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == name and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)
        assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]) and "version" not in e    # plugin.json wins
        assert manifest["license"] == "MIT" and manifest["author"]["name"] == "Kruse Consulting AB"
        assert (root / "skills" / sr.NAME / "SKILL.md").is_file()
        for key in ("icon", "documentationUrl", "supportUrl", "privacyPolicyUrl", "termsOfServiceUrl"):
            assert key not in e                                          # directory fields belong in plugin.json only
    json.loads((ROOT / "plugin" / "krusgraph" / ".mcp.json").read_text(encoding="utf-8"))


def test_the_skill_only_plugin_has_no_server_no_commands_and_no_executables():
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert "mcpServers" not in manifest and not (PLUGIN / ".mcp.json").exists()
    assert not (PLUGIN / "commands").exists() and not (PLUGIN / "bin").exists() and not (PLUGIN / "hooks").exists()
    assert {p.suffix for p in PLUGIN.rglob("*") if p.is_file()} == {".md", ".json"}
    assert "no connector" in manifest["description"].lower() or "No connector" in manifest["description"]


def test_the_docs_page_covers_the_three_surfaces_and_quotes_both_plan_lists():
    doc = (ROOT / "docs" / "DATA-ARCHITECTURE-SKILL.md").read_text(encoding="utf-8")
    for needle in ("### Claude Code", "### claude.ai", "### Claude API", "/plugin marketplace add Krusmaster/fabric-backend",
                   "/plugin install krusgraph-data-architecture@krusgraph", "~/.claude/skills/", "POST /v1/skills",
                   "code_execution_20250825", "Customize, Skills", "Free, Pro, Max, Ultra, Team and Enterprise",
                   "Pro, Max, Ultra, Team and Enterprise", "python -m fabric_backend.skill_reference --write", "nothing is published"):
        assert needle.lower() in doc.lower(), needle
    assert "Round SK2" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_every_pack_module_has_a_file_and_a_new_module_would_get_one(monkeypatch):
    covered = {(e["pack"], m) for e in sr.files() for m in e["modules"]}
    for pack in sr.public_packs():                                       # SAPX1: the packs in this repository
        merged = sap_pack.load(pack)
        own = {m["module"] for m in merged["modules"] if m["file"].startswith(f"packs/{pack}/")}
        assert {(pack, m) for m in own} <= covered, pack
    monkeypatch.setattr(sr, "FILES", tuple(f for f in sr.FILES if f[0] != "salesforce"))   # Salesforce no longer named
    extra = [e for e in sr.files() if e["pack"] == "salesforce" and e["modules"] == ["salesforce"]]
    assert extra and extra[0]["file"] == "salesforce-salesforce"


def test_every_table_relationship_and_trap_of_the_packs_is_in_exactly_one_file():
    texts = generated()
    tables = rels = traps = 0
    for pack in sr.public_packs():                                       # SAPX1: the packs in this repository
        merged = sap_pack.load(pack)
        own = {m["module"] for m in merged["modules"] if m["file"].startswith(f"packs/{pack}/")}
        for t in (t for t in merged["tables"].values() if t["module"] in own):
            line = sr.table_line(t)[0]
            assert sum(text.count(line + "\n") for text in texts.values()) == 1, (pack, t["name"])
            tables += 1
        for r in (r for r in merged["relationships"] if r["module"] in own):
            line = sr.relationship_line(r)
            assert sum(text.count(line + "\n") for text in texts.values()) == 1, (pack, line)
            rels += 1
        for t in (t for t in merged["traps"] if t["module"] in own):
            assert sum(text.count(f"(`{t['id']}`)") for text in texts.values()) == 1, (pack, t["id"])
            traps += 1
    assert (tables, rels, traps) == (69, 215, 37)       # Salesforce, Dynamics 365 and Younium (SAPX1: the SAP pack left)
