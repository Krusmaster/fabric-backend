"""SYSPAGE1 (28 December 2026): every system of the table at /docs/systems has a page of its own, written once in
fabric_backend/page_templates/systems/<slug>.md. The page on the site, the table, the menu, the sitemap and the page in
docs/systems/ follow from that file, and the answer shown under "A first step" is the one the engine gives.

The browser tests need node and Playwright's Chromium, and the pinned axe-core; without them they are skipped (in CI
they fail)."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, krusgraph_cli, pages, system_pages as sp
from live_server import live_server

ROOT = Path(__file__).resolve().parents[1]
AXE_JS = ROOT / "tests" / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
CHROMIUM = os.environ.get("PLAYWRIGHT_CHROMIUM") or ""
SYSTEMS = sp.systems()
SLUGS = [s["slug"] for s in SYSTEMS]
IN_BROWSER = ["/docs/systems", "/docs/systems/sap", "/docs/systems/fortnox", "/docs/systems/db2",
              "/docs/systems/snowflake-databricks"]
BANNED = [r"integrated with", r"works with", r"\bpartners?\b", r"\bcertified\b", r"\bverified\b", r"\bvalidated\b",
          r"\bofficial\b", r"supported by", r"\bproven\b", r"seamless", r"one-click", r"\bthe only\b", r"self-learning",
          r"stores nothing", r"every tool", r"without a dry run", r"\bGA\b", r"\bmaker\b", r"\b(?:SEK|EUR|USD) ?\d", r"\bfaster\b",
          r"saves? time", r"in minutes"]


def _tool():
    spec = importlib.util.spec_from_file_location("system_pages_tool", ROOT / "tools" / "system_pages.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _tool()


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    from fabric_backend import server
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


@pytest.fixture(scope="module")
def docs():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    out = {p["path"]: p for p in pages.docs_pages()}
    mp.undo()
    return out


# ------------------------------------------------------------------ one source ---------------------------------------

def test_the_first_21_systems_are_there_and_cas_keeps_its_address():
    assert {"sap", "business-central", "finance-supply-chain", "fortnox", "infor-m3", "oracle-ebs", "dataverse", "salesforce",
            "hubspot", "cas-genesisworld", "zendesk", "servicenow", "sql-server", "postgresql", "oracle", "mysql", "db2",
            "files", "bank-files", "sie4", "snowflake-databricks"} <= set(SLUGS)
    assert len(set(SLUGS)) == len(SLUGS) and len({s["repo"] for s in SYSTEMS}) == len(SYSTEMS)


def test_the_repository_pages_and_table_are_written_from_the_same_files():
    """A page edited by hand in docs/systems, or one there without a source, fails here: run tools/system_pages.py."""
    assert T.differs() == []


def test_a_source_without_a_part_or_a_field_is_refused():
    text = (sp.DIR / "db2.md").read_text(encoding="utf-8")
    assert sp.parse("db2", text)["slug"] == "db2"
    with pytest.raises(ValueError):
        sp.parse("db2", text.replace("#### Traps\n", "#### Trap\n"))
    with pytest.raises(ValueError):
        sp.parse("db2", re.sub(r"^kind:.*\n", "", text, flags=re.M))
    with pytest.raises(ValueError):
        sp.parse("db2", re.sub(r"^kind:.*\n", "kind: nothing\n", text, flags=re.M))


# ------------------------------------------------------------------ the pages ----------------------------------------

@pytest.mark.parametrize("s", SYSTEMS, ids=SLUGS)
def test_a_system_has_a_page_with_every_part(client, docs, s):
    r = client.get(s["path"])
    assert r.status_code == 200, s["path"]
    main = r.text.split("<main", 1)[1].split("</main>")[0]
    assert re.search(rf"<h1[^>]*>\s*{re.escape(pages.html.escape(s['name'], quote=False))}\s*</h1>", main)
    heads = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<h2[^>]*>(.*?)</h2>", main, flags=re.S)]
    want = [sp.FLOW_PART] + [p.replace("{{PRODUCT}}", "Krusgraph") for p in sp.PARTS]
    assert [h for h in heads if h in want] == want, heads
    flow = main.split('<figure class="sys-flow"', 1)[1].split("</figure>")[0]
    assert flow.count("<li>") == 5 and "<ol" in flow and "<img" not in flow          # a list a screen reader reads in order
    md = docs[s["path"]]["md"]
    assert "not affiliated with" in md and "ot yet tried live" in md, s["slug"]
    assert re.search(r"2[0-9] December 2026", md.split("Sources")[-1]), s["slug"]
    twin = client.get(s["path"] + ".md")
    assert twin.status_code == 200 and "A first step" in twin.text


@pytest.mark.parametrize("s", SYSTEMS, ids=SLUGS)
def test_the_first_step_answers_what_the_page_says(s, monkeypatch, tmp_path):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    ran = T.run(s)
    assert ran, f"{s['slug']}: no example"
    for call, got, shown in ran:
        assert T.same(got, shown), f"{s['slug']}: {call}\n--- the engine\n{got}\n--- the page\n{shown}"


def test_same_wants_the_whole_answer_or_a_mark_where_lines_are_left_out():
    assert T.same("a\nb\nc", "a\nb\nc") and T.same("a\nb\nc", "a\n…") and T.same("a\nb\nc", "…\nb\n…")
    assert not T.same("a\nb\nc", "a\nc") and not T.same("a\nb", "a") and not T.same("a", "")


def test_no_banned_word_on_a_system_page(docs):
    for path, p in docs.items():
        if p["group"] == sp.GROUP:
            prose = re.sub(r"```.*?```|https?://\S+", "", p["md"], flags=re.S)
            assert not [m.group(0) for b in BANNED for m in re.finditer(b, prose, flags=re.I if b != r"\bGA\b" else 0)], path


def test_every_link_on_a_system_page_resolves(client, docs):
    """A site link answers 200 and its #part exists; a link into the repository names a file that is there."""
    seen: dict[str, str] = {}
    for path, p in docs.items():
        if p["group"] != sp.GROUP:
            continue
        for href in re.findall(r"\]\(([^)\s]+)\)", p["md"]):
            repo = re.match(r"https://github\.com/Krusmaster/fabric-backend/(?:blob|tree)/main/([^#?]+)", href)
            if repo:
                assert (ROOT / repo.group(1)).exists(), (path, href)
            elif href.startswith("/"):
                page, _, part = href.partition("#")
                if page not in seen:
                    r = client.get(page)
                    assert r.status_code == 200, (path, href)
                    seen[page] = r.text
                assert not part or f'id="{part}"' in seen[page], (path, href)
            else:
                assert href.startswith("https://"), (path, href)


# ------------------------------------------------------------------ where the pages are listed -----------------------

def test_the_table_links_every_system_on_the_site(docs):
    table = docs["/docs/systems"]["md"]
    for s in SYSTEMS:
        assert f"]({s['path']})" in table, s["slug"]
    assert "github.com/Krusmaster/fabric-backend/blob/main/docs/systems/" not in table
    kinds = [label for key, label in sp.KINDS if any(s["kind"] == key for s in SYSTEMS)]
    assert re.findall(r"^#{3,4} (.+)$", table, flags=re.M)[-len(kinds) - 1:-1] == kinds


def test_the_menu_groups_the_systems_by_kind_and_opens_the_current_one(client):
    page = client.get("/docs/systems/hubspot").text
    menu = page.split('class="docs-menu"', 1)[-1].split("</nav>")[0]
    kinds = re.findall(r'<details class="docs-kind"( open)?><summary>([^<]+) <span', menu)
    shown = [label for key, label in sp.KINDS if any(s["kind"] == key for s in SYSTEMS)]
    assert [k for _, k in kinds][:len(shown)] == shown
    assert {k for o, k in kinds if o} == {"CRM"}
    assert 'href="/docs/systems/hubspot" aria-current="page"' in menu
    for s in SYSTEMS:
        assert f'href="{s["path"]}"' in menu, s["slug"]
    assert " open" not in "".join(o for o, _ in re.findall(
        r'<details class="docs-kind"( open)?><summary>([^<]+) <span', client.get("/docs/concepts/sap-on-fabric").text))


def test_sitemap_and_agent_files_carry_every_system(client):
    sitemap, llms = client.get("/sitemap.xml").text, client.get("/llms.txt").text
    full = client.get("/llms-full.txt").text
    for s in SYSTEMS:
        assert s["path"] in discovery.sitemap_paths() and f"{s['path']}</loc>" in sitemap, s["slug"]
        assert s["path"] in llms and s["name"] in full, s["slug"]


def test_cas_genesisworld_keeps_its_address_and_anchor(client):
    r = client.get("/docs/systems/cas-genesisworld")
    assert r.status_code == 200 and 'id="cas-genesisworld"' in r.text


def test_the_sources_are_in_the_package():
    import tomllib
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["package-data"]
    assert "page_templates/systems/*.md" in data["fabric_backend"]


def test_human_text_names_the_pack_that_was_used(tmp_path, capsys):
    """The text said "SAP pack" for every pack; the JSON keeps its rule name."""
    page = (sp.DIR / "salesforce.md").read_text(encoding="utf-8")
    (tmp_path / "columns.csv").write_text(page.split("```csv columns.csv\n")[1].split("```")[0], encoding="utf-8")
    assert krusgraph_cli.main(["relationships", "--columns", str(tmp_path / "columns.csv"), "--human"]) in (0, None)
    out = capsys.readouterr().out
    assert "Salesforce pack" in out and "SAP pack" not in out


# ------------------------------------------------------------------ in a browser -------------------------------------

def _need(why: str):
    """In CI a missing browser or axe-core fails the test; elsewhere it is skipped with the reason."""
    if os.environ.get("CI") == "true":
        pytest.fail(why)
    pytest.skip(why)


def _node():
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=ROOT, capture_output=True).returncode:
        _need("node + playwright not available")


def test_no_sideways_scroll_on_a_phone_and_the_flow_fits():
    _node()
    js = """const { chromium } = require('playwright'); const [base, list, exe] = process.argv.slice(1);
(async () => { const b = await chromium.launch(exe ? { executablePath: exe } : {}); const out = [];
  for (const width of [390, 1280]) { const p = await b.newPage({ viewport: { width, height: 844 } });
    for (const path of JSON.parse(list)) { await p.goto(base + path, { waitUntil: 'load' });
      out.push(await p.evaluate(([path, width]) => ({ path, width, scroll: document.documentElement.scrollWidth,
        tops: [...document.querySelectorAll('.sys-flow li')].map((l) => Math.round(l.getBoundingClientRect().top)),
        cut: [...document.querySelectorAll('.sys-flow li')].filter((l) => l.scrollWidth > l.clientWidth + 1).length,
        kinds: [...document.querySelectorAll('.docs-kind > summary')].map((s) => s.getBoundingClientRect().height).filter((h) => h && h < 24).length,
      }), [path, width])); } }
  await b.close(); console.log(JSON.stringify(out)); })().catch((e) => { console.error(e); process.exit(2); });"""
    with live_server() as base:
        r = subprocess.run(["node", "-e", js, base, json.dumps(IN_BROWSER)] + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT,
                           capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    seen = json.loads(r.stdout.strip().splitlines()[-1])
    assert len(seen) == 2 * len(IN_BROWSER)
    for x in seen:
        assert x["scroll"] <= x["width"] and not x["cut"] and not x["kinds"], x
        if x["path"] != "/docs/systems":
            assert len(x["tops"]) == 5 and len(set(x["tops"])) == (5 if x["width"] == 390 else 1), x   # a column; a row


def test_axe_finds_nothing_on_the_system_pages():
    _node()
    if not AXE_JS.is_file():
        if not shutil.which("npm"):
            _need("npm is needed to install the pinned axe-core")
        r = subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=AXE_JS.parents[2],
                           capture_output=True, text=True, timeout=300)
        if r.returncode or not AXE_JS.is_file():
            _need(f"npm ci in {AXE_JS.parents[2]} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    with live_server() as base:
        r = subprocess.run(["node", str(ROOT / "tests" / "a11y1_site_axe.js"), base, json.dumps(IN_BROWSER), str(AXE_JS)]
                           + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-2000:]
    report = json.loads(r.stdout.strip().splitlines()[-1])
    assert report["errors"] == [] and report["runs"] == 4 * len(IN_BROWSER)
    assert report["violations"] == [], report["violations"][:10]
