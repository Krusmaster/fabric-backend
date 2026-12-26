"""RULES2: a rule-ID range in a tool text, the server's instructions, a generated file or a rendered docs page names
only rules that infer.RULES has, and a text that speaks of every rule leaves none out.

Two honest sets (fabric_backend/rule_ids.py, the same two as tools/docs_lint.py): every rule (K0–K6, R0–R6 today) and
the name rules, which read no rows (K0–K5, R0–R4 today). A range that starts at 0 is one of the two, and the K range and
the R range that follows it are of the same set: "K0-K5, R0-R5", which the instructions said until this round, is
neither. A range on its own ("R0-R3") is a part of the rules and only has to name rules that exist."""
import asyncio
import importlib.util
import re
import sys
from pathlib import Path

import pytest

from fabric_backend import infer, rule_ids

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("docs_lint_rules2", ROOT / "tools" / "docs_lint.py")
lint = importlib.util.module_from_spec(_spec)
sys.modules["docs_lint_rules2"] = lint
_spec.loader.exec_module(lint)

RANGE = re.compile(r"\b([KR])(\d+)(?:\s*(?:–|—|-|\.\.)\s*|\s+(?:to|through)\s+)(?:([KR])(\d+)|(\d+))\b")
SENTENCE = re.compile(r"(?<=[.;!?])\s+|\n\s*\n|\s*\|\s*")
PAIR_GAP = 60                    # characters between a K0 range and the R0 range that belongs to it


def problems(text: str) -> list[str]:
    """What is wrong with the rule ranges of a text, in words; empty when every range is honest.

    Read as the engine's rules: every K range, and an R range that starts at R0. Other parts of Krusgraph number their own
    rules from 1 (cost_sweep's R1 to R7), so an R range that starts later is not read here. A K0 range with an R0 range
    right after it is a pair, the way a text lists "the rules": the pair is every rule or the name rules, nothing else.
    A range on its own ("a link the names prove (R0-R3)") is a part of the rules and only has to name rules that exist."""
    have = set(rule_ids.codes())
    pairs = {tuple(rule_ids.every().split(", ")): "every rule", tuple(rule_ids.names().split(", ")): "the name rules"}
    out = []
    for sentence in SENTENCE.split(text):
        last = None                                              # the K0 range just read: (said, where it ends)
        for m in RANGE.finditer(sentence):
            letter, lo = m.group(1), int(m.group(2))
            if (m.group(3) and m.group(3) != letter) or (letter == "R" and lo != 0):
                last = None
                continue
            hi = int(m.group(4) or m.group(5))
            said = f"{letter}{lo}–{letter}{hi}"
            missing = [f"{letter}{n}" for n in range(lo, hi + 1) if f"{letter}{n}" not in have]
            if missing:
                out.append(f"{said} names {', '.join(missing)}, which infer.RULES does not have: {sentence.strip()[:160]}")
            elif letter == "R" and last and m.start() - last[1] <= PAIR_GAP and (last[0], said) not in pairs:
                out.append(f"{last[0]}, {said} is neither every rule ({rule_ids.every()}) nor the name rules "
                           f"({rule_ids.names()}), so it leaves rules out or mixes the two: {sentence.strip()[:160]}")
            last = (said, m.end()) if letter == "K" and lo == 0 and not missing else None
    return out


def says_every_rule(text: str, dash: str = "–") -> bool:
    """The text names the full set as one pair, in the engine's own numbers."""
    return rule_ids.every(dash) in text.replace("-", dash).replace("—", dash) or rule_ids.every("-") in text


# ------------------------------------------------------------------ the helper reads infer.RULES ---------------------

def test_the_two_sets_today():
    assert rule_ids.every() == "K0–K6, R0–R6" and rule_ids.names() == "K0–K5, R0–R4"       # infer.RULES today
    assert rule_ids.every("-") == "K0-K6, R0-R6" and rule_ids.span("K") == "K0–K6"
    names, every = lint.rule_ranges()                            # the same two sets as the docs lint
    assert set(rule_ids.names().split(", ")) == names and set(rule_ids.every().split(", ")) == every


def test_a_new_rule_in_the_engine_moves_the_range(monkeypatch):
    monkeypatch.setitem(infer.RULES, "K7", "counted in the rows: an invented rule for this test")
    monkeypatch.setitem(infer.RULES, "R5b", "no code of the K and R series")
    assert rule_ids.every() == "K0–K7, R0–R6" and rule_ids.names() == "K0–K5, R0–R4"
    assert "K7" in rule_ids.codes() and "R5b" not in rule_ids.codes() and "confirmed" not in rule_ids.codes()


# ------------------------------------------------------------------ the check finds what it is for --------------------

@pytest.mark.parametrize("text, word", [
    ("carries the rule that produced it (K0-K5, R0-R5, or SAP pack)", "neither every rule"),       # the text before RULES2
    ("rule (K0–K5, R0–R5, SAP pack), ambiguous columns", "neither every rule"),
    ("each with its rule (K0–K7, R0–R6)", "K7, which infer.RULES does not have"),
    ("the rule ids (K0 to K5, R0 to R9)", "R7, R8, R9"),
    ("rules R0..R8", "does not have"),
    ("every rule: K0–K6 for keys and R0–R4 for relationships", "leaves rules out"),
    ("keys K0–K4 and relationships R0–R6", "leaves rules out"),
    ("inference K0–K5/R0–R5, validation as counting queries", "neither every rule"),
    ("a key by one of K2–K9", "K7, K8, K9"),
])
def test_a_wrong_range_is_found(text, word):
    found = problems(text)
    assert found and any(word in f for f in found), found


@pytest.mark.parametrize("text", [
    "the rule (K0-K6, R0-R6, or SAP pack)", "rules K0–K5 and R0–R4 (R5, which counts rows, runs in the hosted tool)",
    "K0–K5 and R0–R4 read names only; R5, K6 and R6 count the rows.", "A link the names prove (R0-R3, the SAP pack)",
    "rules K0 to K6, the relationship rules R0 to R6", "R1–R2 through the synonym table", "from 2025-12 to 2026-01, 10-12 rows",
    "cost_sweep (rules R1 to R7) and its receipt", "the key rules K0 to K5 and what each one means",
    "The name rules are K0–K5, R0–R4. Every rule is K0–K6, R0–R6.",
])
def test_an_honest_range_passes(text):
    assert problems(text) == []


# ------------------------------------------------------------------ tool texts and server instructions ---------------

def _tool_texts(mcp) -> dict[str, str]:
    out = {}
    for t in asyncio.run(mcp.list_tools()):
        out[f"{t.name}: description"] = t.description or ""
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {}
        for name, p in (schema.get("properties") or {}).items():
            out[f"{t.name}.{name}"] = str(p.get("description", ""))
    return out


def _servers():
    from fabric_backend import mcp_server, server
    return {"hosted": server.mcp, "local": mcp_server.mcp}


@pytest.mark.parametrize("which", ["hosted", "local"])
def test_the_servers_instructions_name_every_rule(which):
    text = _servers()[which].instructions
    assert problems(text) == []
    assert says_every_rule(text), f"the {which} server's instructions do not name {rule_ids.every('-')}"
    assert "K0-K5, R0-R5" not in text


@pytest.mark.parametrize("which", ["hosted", "local"])
def test_no_tool_text_names_a_rule_the_engine_lacks(which):
    texts = _tool_texts(_servers()[which])
    assert len(texts) > 20
    found = {where: problems(text) for where, text in texts.items() if problems(text)}
    assert not found, found


def test_plan_backend_says_every_rule():
    """The one tool description that lists the rules a plan's key or link may carry: the full set, not a part of it."""
    text = _tool_texts(_servers()["hosted"])["plan_backend: description"]
    assert says_every_rule(text) and "R0–R5" not in text


# ------------------------------------------------------------------ files a tool generates from a plan ---------------

def test_generated_files_name_every_rule():
    """The ontology (Turtle), the silver notebook and the model's README say which rules their lines may name, and take
    the numbers from infer.RULES: with one more rule in the engine, the generated text names it."""
    from fabric_backend import ontology, seed, semantic_model, silver
    info = {"workspace_id": "ws-1", "item_id": "lh-1", "item_name": "src", "item_kind": "Lakehouse", "schema": "shop",
            "sql_endpoint": "x.datawarehouse.fabric.microsoft.com", "sql_db": "src", "schemas_enabled": True,
            "sql_endpoint_id": "ep-1"}

    def made() -> dict[str, str]:
        plan = infer.plan(seed.schema("shop"))
        model = semantic_model.draft(plan, info, "model")
        return {"ontology_ttl": ontology.ontology_ttl(plan, "onto", "shop"),
                "silver": silver.notebook_source(silver.spec(plan, info)),
                "semantic_model": "\n".join(str(v) for v in model["parts"].values())}

    now = made()
    assert says_every_rule(now["ontology_ttl"]) and says_every_rule(now["silver"])
    assert f"inferred keys (rules {rule_ids.span('K')})" in now["semantic_model"]
    for name, text in now.items():
        assert not [f for f in problems(text) if "does not have" in f or "neither" in f], name
    mp = pytest.MonkeyPatch()
    try:
        mp.setitem(infer.RULES, "K7", "counted in the rows: an invented rule for this test")
        later = made()
    finally:
        mp.undo()
    assert "K0-K7, R0-R6" in later["ontology_ttl"] and "K0–K7, R0–R6" in later["silver"]
    assert "inferred keys (rules K0–K7)" in later["semantic_model"]


# ------------------------------------------------------------------ rendered docs pages ------------------------------

def _pages():
    from fabric_backend import pages
    return list(dict.fromkeys(["/", "/docs.md", "/llms.txt", "/llms-full.txt"] + [x["path"] for x in pages.docs_pages()]))


@pytest.fixture(scope="module")
def site():
    import logging
    import os
    saved, levels = dict(os.environ), {n: logging.getLogger(n).level for n in lint.QUIET_LOGGERS}
    try:
        with lint.site_client("") as c:
            yield c
    finally:
        os.environ.clear()
        os.environ.update(saved)
        for n, level in levels.items():
            logging.getLogger(n).setLevel(level)


def test_no_rendered_docs_page_names_a_rule_the_engine_lacks(site):
    found, read, with_range = {}, 0, 0
    for path in _pages():
        r = site.get(path, follow_redirects=True)
        if r.status_code != 200:
            continue
        read += 1
        prose = lint.rendered_prose(r.text, "html" in r.headers.get("content-type", ""))
        with_range += bool(RANGE.search(prose))
        if problems(prose):
            found[path] = problems(prose)
    assert read > 20 and with_range >= 3, (read, with_range)     # the pages were read, and some of them name a range
    assert not found, found


def test_the_docs_files_in_the_repository():
    """docs/*.md and the page templates as files: the lint reads "K0–K5"; this also reads "K0 to K5" and "R0..R5"."""
    found = {}
    for p in lint.site_files() + lint.doc_files():
        if p.name == "DOCS-AUDIT-2026-12-04.md":                 # the audit quotes the wrong ranges it reports (lint ALLOW)
            continue
        text = "\n".join(lint.prose_lines(p)) if p.suffix in {".md", ".html"} else p.read_text(encoding="utf-8")
        if problems(text):
            found[lint.rel(p)] = problems(text)
    assert not found, found
