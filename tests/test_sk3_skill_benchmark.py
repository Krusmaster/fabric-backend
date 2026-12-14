"""Round SK3: the agent benchmark (examples/agent_benchmark/) compares no skill (A), the data architecture skill's text
(S) and the skill plus Krusgraph's map (T) on the same questions, offline; a coverage table reads off each arm's text,
by rules, which gold joins and which general rules it states; and the skill has the reference model-hygiene.md.

No network and no model: the client is the scripted replay, and the Anthropic SDK is never imported.
"""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "agent_benchmark"
SKILL = ROOT / "plugin" / "krusgraph-data-architecture" / "skills" / "krusgraph-data-architecture"


def _load():
    spec = importlib.util.spec_from_file_location("sk3_agent_benchmark", HERE / "agent_benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


ab = _load()
QS = ab.load_questions()["questions"]


@pytest.fixture(scope="module")
def con():
    c = ab.build_db()
    yield c
    c.close()


@pytest.fixture(scope="module")
def ctx(con):
    return ab.contexts(con)


def _cells(gold):
    if isinstance(gold, list):
        for row in gold:
            yield from row
    else:
        yield gold


# ---------------------------------------------------------------- the three arms ------------------------------------------

def test_the_skill_arms_nest_on_the_schema_and_differ_only_by_the_skill_and_the_map(con, ctx):
    assert ab.SKILL_ARMS == ("A", "S", "T") and set(ab.ARMS) == {"A", "B", "C", "S", "T"}
    skill, the_map = ab.skill_text(), ab.krusgraph_map(con)
    assert ctx["S"] == ctx["A"] + "\n" + skill
    assert ctx["T"] == ctx["S"] + "\n" + the_map and ctx["B"] == ctx["A"] + "\n" + the_map   # T adds what B adds
    assert ab.contexts(con) == ctx                                                           # deterministic


def test_arm_s_is_the_skill_files_as_they_are_in_the_repository():
    files = ab.skill_files()
    assert files == ["reference/doubled-totals.md", "reference/counting.md", "reference/grain-and-keys.md",
                     "reference/star-schema.md", "reference/medallion.md", "reference/semantic-models.md",
                     "reference/model-hygiene.md", "reference/cross-system.md"]
    text = ab.skill_text()
    for rel in files:
        assert (SKILL / rel).read_text(encoding="utf-8").strip() in text, rel
    body = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1].strip()
    assert body in text and "description: Explains" not in text          # the body, not the frontmatter
    # the system files (SAP, Dynamics 365, Salesforce, Younium) are not loaded: the shop is none of those systems
    assert "## File reference/sap-order-to-cash.md" not in text and "Generated from `fabric_backend/packs/sap/`" not in text


def test_the_skill_text_holds_nothing_of_this_database(ctx):
    """The skill is general knowledge. It names no table of the benchmark, none of its distinctive columns, no gold or
    trap SQL and no gold answer (small whole numbers apart: the text numbers its lists and counts characters)."""
    text = ab.skill_text()
    assert "shop." not in text and "amount_demo" not in text
    names = set()
    for schema in ab._schemas().values():
        for t in schema:
            names |= {t.name} | {c.name for c in t.columns}
    distinctive = {n for n in names if "_" in n} - {"customer_id"}          # v1 already used customer_id as an example
    assert {"order_items", "ship_to_id", "address_id", "list_price", "category_id", "audit_log"} <= distinctive
    for n in sorted(distinctive):
        assert not re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", text), n
    numbers = {float(x) for x in re.findall(r"(?<![\w.\-])\d+(?:\.\d+)?(?![\w\-]|\.\d)", text)}
    for q in QS:
        assert q["gold_sql"] not in text and q.get("trap_sql", "@@") not in text
        for c in _cells(q["gold"]):
            if isinstance(c, str):
                flags = 0 if len(c) <= 3 else re.I
                assert not re.search(r"(?<!\w)" + re.escape(c) + r"(?!\w)", text, flags), (q["id"], c)
            elif abs(float(c)) >= 10:
                assert float(c) not in numbers, (q["id"], c)
    assert not re.search(r"\b\d+ rows\b|\b\d+ of \d+\b", text)


def test_a_replay_run_of_the_three_skill_arms_offline(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    res = ab.run(["replay-gold"], list(ab.SKILL_ARMS), 1, only=["q01", "q09", "q16"])
    assert [r["arm"] for r in res["records"]] == ["A"] * 3 + ["S"] * 3 + ["T"] * 3 and all(r["correct"] for r in res["records"])
    s = res["summary"]["replay-gold"]
    assert s["A"]["mean_input_tokens"] < s["S"]["mean_input_tokens"] < s["T"]["mean_input_tokens"]
    assert set(res["config"]["context_sha"]) == {"A", "S", "T"} and res["config"]["harness"] == "sk3-1"
    assert "| replay-gold | S (schema + the data architecture skill's text) | 1.00 ± 0.00 |" in ab.markdown(res)
    assert "anthropic" not in sys.modules


def test_an_unknown_arm_is_refused(capsys):
    with pytest.raises(SystemExit):
        ab.main(["--model", "replay-gold", "--arms", "A,X"])
    assert "unknown arm(s) X" in capsys.readouterr().err


# ---------------------------------------------------------------- coverage, by rules --------------------------------------

def test_gold_joins_are_read_from_the_gold_sql_with_aliases_resolved():
    q09 = next(q for q in QS if q["id"] == "q09")
    assert ab.gold_joins(q09) == [("shop.products.product_id", "shop.order_items.product_id"),
                                  ("shop.orders.order_id", "shop.order_items.order_id"),
                                  ("shop.addresses.address_id", "shop.orders.ship_to_id")]
    for q in QS:                                                   # every JOIN of every gold query is read
        assert len(ab.gold_joins(q)) == len(re.findall(r"\bJOIN\b", q["gold_sql"])), q["id"]
    assert sum(len(ab.gold_joins(q)) for q in QS) == 43


def test_coverage_the_map_states_the_joins_and_the_skill_states_the_rules(ctx):
    cov = ab.coverage(ctx, QS)
    row = lambda a: (cov[a]["joins_stated"], cov[a]["questions_with_every_join_stated"], cov[a]["rules_stated"],  # noqa: E731
                     sum(cov[a]["kinds_covered"].values()))
    assert cov["A"]["joins"] == 43 and cov["A"]["questions_with_joins"] == 21 and cov["A"]["rules"] == len(ab.RULES) == 11
    assert row("A") == (0, 0, 0, 0)                                # the schema states no join and no rule
    assert row("B")[:2] == (43, 21) and row("B")[2] == 0           # the map: every gold join, no general rule
    assert row("S") == (0, 0, 11, 8)                               # the skill: every rule, no join of this database
    assert row("T") == (43, 21, 11, 8)
    assert cov["A"]["tokens_approx"] < cov["B"]["tokens_approx"] < cov["S"]["tokens_approx"] < cov["T"]["tokens_approx"]
    kinds = {k for q in QS for k in q["kinds"]} - {"single_table"}
    assert set(cov["S"]["kinds_covered"]) == kinds                 # every kind of trap in questions.json has a rule


def test_every_rule_names_the_reference_file_that_states_it_and_a_missing_rule_is_seen(tmp_path):
    sources = ab.rule_sources()
    for r in ab.RULES:
        assert [f for f in sources[r["id"]] if f.startswith("reference/")], r["id"]   # in a reference, not only SKILL.md
    # the same check on the skill as round SK2 shipped it (v1): seven rules were written nowhere
    v1 = tmp_path / "v1"
    (v1 / "reference").mkdir(parents=True)
    listed = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", "3ada8fea^{commit}"], capture_output=True)
    if listed.returncode != 0:
        pytest.skip("the SK2 commit is not in this clone (a shallow checkout)")
    base = "3ada8fea:plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture/"
    names = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "3ada8fea", base.split(":")[1]],
                           capture_output=True, text=True, check=True).stdout.split()
    for n in names:
        rel = n.split("krusgraph-data-architecture/skills/krusgraph-data-architecture/")[1]
        (v1 / rel).write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"3ada8fea:{n}"], capture_output=True,
                                              check=True).stdout)
    old = ab.rule_sources(v1)
    missing = sorted(k for k, v in old.items() if not v)
    assert missing == ["average_grain", "chain_of_hops", "count_distinct", "derived_amount", "keyless_table", "same_name",
                       "two_paths"]
    con = ab.build_db()
    cov = ab.coverage(ab.contexts(con, v1), QS, ["S"])["S"]
    con.close()
    assert (cov["rules_stated"], sum(cov["kinds_covered"].values()), cov["joins_stated"]) == (4, 1, 0)


def test_the_cli_prints_the_coverage_table_and_calls_nothing(capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ab.main(["--coverage"]) == 0
    out = capsys.readouterr().out
    assert "| S (schema + the data architecture skill's text) |" in out and "| 0 of 43 | 0 of 21 | 11 of 11 | 8 of 8 |" in out
    assert "| T (S + Krusgraph's checked plan) |" in out and "| 43 of 43 | 21 of 21 | 11 of 11 | 8 of 8 |" in out
    assert "no model was called and this is not an accuracy" in out and "nowhere in the skill" not in out
    assert ab.main(["--coverage", "--arms", "A,S,T"]) == 0
    assert "| B (" not in capsys.readouterr().out
    assert "anthropic" not in sys.modules


def test_the_readme_reports_the_table_the_harness_prints_and_claims_no_accuracy(capsys):
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    assert ab.main(["--coverage", "--arms", "A,B,S,T"]) == 0
    printed = capsys.readouterr().out.split("\n\n")[0].splitlines()
    assert len(printed) == 6
    for line in printed:                                           # the README's rows are the harness's own; the size
        cells = line.split(" | ")                                  # of a context moves with every edit of the skill
        pattern = re.escape(" | ").join(r"\d+" if i == 1 and c.isdigit() else re.escape(c) for i, c in enumerate(cells))
        assert re.search(pattern, readme), line
    assert "No model has answered these questions" in readme and "not an accuracy" in readme
    assert "--arms A,S,T" in readme and "not run in CI" in readme


# ---------------------------------------------------------------- the skill's references ----------------------------------

def test_model_hygiene_is_routed_from_skill_md_and_covers_what_was_asked():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "[reference/model-hygiene.md](reference/model-hygiene.md)" in skill and "model hygiene" in skill
    text = (SKILL / "reference" / "model-hygiene.md").read_text(encoding="utf-8")
    for heading in ('## What "unused" means', "## What an unused object costs", "## What not to remove",
                    "## How to remove safely", "## Before or after building from a plan", "## Sources"):
        assert heading in text, heading
    for needle in ("unused measures and columns", "distinct values", "Direct Lake", "**Before**", "**After**",
                   "Krusgraph does not read report usage"):
        assert needle in text, needle


def test_measure_killer_is_named_once_neutrally_with_no_partnership_or_endorsement():
    text = (SKILL / "reference" / "model-hygiene.md").read_text(encoding="utf-8")
    line = next(p for p in text.split("\n- ") if p.startswith("**With a tool.**"))
    assert "Measure Killer is one third-party tool" in line
    assert "analyses Power BI semantic models and reports" in line and "for unused measures and columns" in line
    assert "no partnership" in line and "does not" in line and "endorse it" in line and "have not tested it" in line
    for word in ("recommend", "best", "leading", "partner with", "certified", "official"):
        assert word not in text.lower().replace("no partnership", ""), word
    others = [p for p in SKILL.rglob("*.md") if p.name != "model-hygiene.md" and "Measure Killer" in p.read_text(encoding="utf-8")]
    assert others == []                                             # named in one file only


def test_direct_lake_and_filter_direction_are_stated_with_their_sources_and_their_limits():
    text = (SKILL / "reference" / "semantic-models.md").read_text(encoding="utf-8")
    assert "a model cannot add a calculated column" not in text                    # v1's sentence, too absolute
    for needle in ("cannot refer to\n  the columns of a Direct Lake table", "Direct Lake on SQL\n  endpoints",
                   "Direct Lake on OneLake has no fallback", "framing", "from the \"one\" side to the \"many\" side",
                   "USERELATIONSHIP", "## Sources", "unverified", "learn.microsoft.com"):
        assert needle in text, needle
    assert "counts once per header, as it should" not in text                      # v1: wrong for a filter through items
    counting = (SKILL / "reference" / "counting.md").read_text(encoding="utf-8")
    assert "TRIM(LEADING '0' FROM" in counting and "LTRIM(b.id, '0')" not in counting


def test_the_docs_and_the_changelog_name_the_round():
    assert "Round SK3" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    doc = (ROOT / "docs" / "DATA-ARCHITECTURE-SKILL.md").read_text(encoding="utf-8")
    assert "model-hygiene.md" in doc and "SK3" in doc and "--coverage" in doc
    manifest = json.loads((ROOT / "plugin" / "krusgraph-data-architecture" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "0.2.0"


def test_system_details_in_the_hand_written_files_point_at_a_trap_or_table_that_exists():
    """A Salesforce, Dynamics 365 or Younium detail in a general file names the system file and the trap or table
    where the pack states it with its source; a SAP detail names the SAP pack and its trap or table (SAPX1: the SAP pack
    is part of the hosted service and is not in this repository, so it has no file here)."""
    seen = sap = 0
    for name in ("grain-and-keys.md", "doubled-totals.md", "star-schema.md"):
        text = (SKILL / "reference" / name).read_text(encoding="utf-8")
        for file, kind, ident in re.findall(r"`([a-z0-9\-]+\.md)`,\s+(traps?|table)\s+`?([A-Za-z_0-9]+)`?", text):
            target = (SKILL / "reference" / file).read_text(encoding="utf-8")
            assert (f"(`{ident}`)" in target) if kind.startswith("trap") else (f"- **{ident}**:" in target), (name, file, ident)
            seen += 1
        sap += len(re.findall(r"the SAP pack,?\s+\(?(?:traps?|table)\s+`?[A-Za-z_0-9]+`?", text))
    assert seen >= 6 and sap >= 9 and not list((SKILL / "reference").glob("sap-*.md")), (seen, sap)
    for name, words in (("grain-and-keys.md", ("VBAK", "BKPF", "RCLNT", "leading")), ("doubled-totals.md", ("NETWR", "SHKZG", "ACDOCA"))):
        text = (SKILL / "reference" / name).read_text(encoding="utf-8")
        for w in words:
            para = next(p for p in re.split(r"\n(?=- |\n)", text) if w in p)
            assert re.search(r"`[a-z0-9\-]+\.md`|the SAP pack", para), (name, w)
