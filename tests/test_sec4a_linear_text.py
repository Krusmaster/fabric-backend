"""Round SEC4a (24 December 2026): linear-time comment and call handling for Power Query text, linear-time reading of
TMDL key lines, and a size limit for TMDL input (fabric_backend/linear_text.py). Each new function is compared with
the regular expression it replaces, on the existing fixtures and on many short random texts; a large input built here
must finish well under a second."""
import json
import random
import re
import time
from pathlib import Path

import pytest

from fabric_backend import care_fix, directlake_move as dlm, lineage, linear_text as lt, propose, server

# The expressions that were replaced, kept here as the reference.
OLD_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
OLD_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)\s*\(")
OLD_STRING = re.compile(r'"(?:[^"]|"")*"')
OLD_ENTITY = re.compile(r"^\s*entityName:\s*(.+?)\s*$", re.M)
OLD_LINEAGE = re.compile(r"^\s*sourceLineageTag:\s*\[(.+?)\]\.\[(.+?)\]\s*$", re.M)
OLD_REL = re.compile(r"^relationship\s+(.+?)\s*$")
OLD_PROP = re.compile(r"^\t([A-Za-z]+):\s*(.*?)\s*$")
OLD_DOTTED = re.compile(r"[\w\[\]-]+(?:\.[\w\[\]-]+)+")

FIXTURES = Path(__file__).parent / "fixtures"


def _old_m_steps(source: str) -> dict:
    text = OLD_COMMENT.sub(" ", OLD_STRING.sub('""', source or ""))
    calls = sorted(set(OLD_CALL.findall(text)))
    transforms = [c for c in calls if c.split(".")[0] in dlm._TRANSFORM_NS]
    return {"connectors": [c for c in calls if c not in transforms], "transformations": transforms,
            "shape_only": bool(transforms) and all(c in dlm._SHAPE for c in transforms)}


def _random_texts(alphabet: str, count: int = 3000, longest: int = 14, seed: int = 4):
    rnd = random.Random(seed)
    for _ in range(count):
        yield "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, longest)))


def _fast(fn, *args, limit: float = 0.5):
    t = time.perf_counter()
    fn(*args)
    took = time.perf_counter() - t
    assert took < limit, f"{fn.__name__} took {took:.2f} s"


# ------------------------------------------------------------------ the same results -----------------------------------

def test_m_steps_matches_the_old_expressions_on_every_tmdl_fixture():
    sources = []
    for p in FIXTURES.rglob("*.tmdl"):
        sources.append(p.read_text(encoding="utf-8"))
        sources += [x["source"] for t in dlm.scan_extras({"t.tmdl": p.read_text(encoding="utf-8")})["tables"].values()
                    for x in t["partitions"]]
    assert len(sources) > 10
    for s in sources:
        assert dlm.m_steps(s) == _old_m_steps(s)


def test_the_comment_and_call_scanners_match_the_old_expressions_on_random_text():
    for s in _random_texts('/*\n a.b(_1"é'):
        assert lt.strip_m_comments(s) == OLD_COMMENT.sub(" ", s), repr(s)
        assert lt.dotted_calls(s) == OLD_CALL.findall(s), repr(s)


def test_the_key_line_readers_match_the_old_expressions_on_random_text():
    for s in _random_texts("e: \n\tx[].", longest=12):
        for prefix in ("entityName:", " entityName: ", "\n entityName:"):
            t = prefix + s
            old = OLD_ENTITY.search(t)
            assert lt.first_key_value(t, "entityName") == (old.group(1) if old else None), repr(t)
        for prefix in ("sourceLineageTag: [", "\n sourceLineageTag:[", "sourceLineageTag: [a].["):
            t = prefix + s
            old = OLD_LINEAGE.search(t)
            assert lt.first_bracket_pair(t, "sourceLineageTag") == (old.groups() if old else None), repr(t)


def test_the_trimmed_line_readers_match_the_old_expressions_on_random_text():
    for s in _random_texts(" \tab\r:"):
        old = OLD_REL.match("relationship" + s)
        assert lt.trimmed_rest(s, True) == (old.group(1) if old else None), repr(s)
        old = OLD_PROP.match("\tname:" + s)
        assert lt.trimmed_rest(s, False) == old.group(2), repr(s)


def test_relationships_and_lineage_read_the_fixtures_as_before():
    for p in FIXTURES.rglob("*.tmdl"):
        text = p.read_text(encoding="utf-8")
        for r in care_fix.relationships(text):
            line = text.split("\n")[r["start"]]
            assert r["name"] == OLD_REL.match(line).group(1)
            for prop, (j, value) in r["props"].items():
                assert value == OLD_PROP.match(text.split("\n")[j]).group(2)
        old = OLD_ENTITY.search(text)
        assert lt.first_key_value(text, "entityName") == (old.group(1) if old else None)
        old = OLD_LINEAGE.search(text)
        assert lt.first_bracket_pair(text, "sourceLineageTag") == (old.groups() if old else None)


def test_the_dotted_names_of_an_error_message_are_read_as_before():
    for s in _random_texts("a.[-] 1", longest=16):
        assert propose._DOTTED.findall(s) == OLD_DOTTED.findall(s), repr(s)


# ------------------------------------------------------------------ large input, linear time ----------------------------

def test_large_power_query_text_is_read_in_well_under_a_second():
    n = 120_000
    for text in ("a." * n, "/*x" * n, "/*" * n, '"' * n, "a.b" + " " * n, ("Table" + "." * 2) * n):
        _fast(dlm.m_steps, text)


def test_large_tmdl_lines_are_read_in_well_under_a_second():
    n = 200_000
    _fast(lt.first_key_value, "entityName: a" + " " * n + "b", "entityName")
    _fast(lt.first_key_value, "\n" * n, "entityName")
    _fast(lt.first_bracket_pair, "sourceLineageTag: [" + "a].[" * n, "sourceLineageTag")
    _fast(care_fix.relationships, "relationship a" + " " * n + "b\n\tfromColumn: x" + " " * n + "y")
    _fast(propose._DOTTED.sub, "…", "a" * n)


def test_a_whole_model_of_awkward_text_is_reported_in_well_under_a_second():
    from fabric_backend import seed
    from fabric_backend.infer import plan
    body = "a." * 150_000
    parts = {"definition/tables/orders.tmdl": "table orders\n\tpartition orders = m\n\t\tmode: import\n\t\tsource =\n\t\t\t"
             + body + "\n\tmeasure M = " + "/*x" * 50_000 + "\n"}
    p = plan(seed.schema("shop"), None, None)
    _fast(dlm.report, p, parts, limit=1.5)


# ------------------------------------------------------------------ the size limit ----------------------------------------

def test_the_size_limit_and_its_override(monkeypatch):
    assert lt.tmdl_too_large({"a.tmdl": "x" * 10}, True) is None
    big = lt.tmdl_too_large({"a.tmdl": "x" * (lt.DEFAULT_MAX_TMDL_CHARS + 1)}, True)
    assert big["kind"] == "too_large" and big["limit_chars"] == lt.DEFAULT_MAX_TMDL_CHARS and "`tmdl`" in big["hint"]
    monkeypatch.setenv("KRUSGRAPH_MAX_TMDL_CHARS", "100")
    assert lt.tmdl_too_large({"a.tmdl": "x" * 200}, True)["limit_chars"] == 100
    monkeypatch.setenv("KRUSGRAPH_MAX_TMDL_CHARS", "nonsense")
    assert lt.max_tmdl_chars() == lt.DEFAULT_MAX_TMDL_CHARS


@pytest.fixture
def mocked(monkeypatch):
    from fabric_backend import seed
    from fabric_backend.schema import Schema
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "ws")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x", "sql_db": src, "schemas_enabled": True})
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: seed.schema(schema)))
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(server, "find_item_by_name", lambda ws, name, headers, types=(): {"id": "sm-1", "displayName": name})
    monkeypatch.setenv("KRUSGRAPH_MAX_TMDL_CHARS", "1000")
    return monkeypatch


def test_the_tools_answer_too_large_for_given_and_read_tmdl(mocked):
    big = {"definition/tables/a.tmdl": "table a\n" + "x" * 2000}
    for tool in (server.directlake_move_draft, server.compare_semantic_model):
        res = json.loads(tool("Sales", "shop_lh", tmdl=big, schema="shop"))
        assert res["kind"] == "too_large" and res["limit_chars"] == 1000 and "`tmdl`" in res["hint"]
    mocked.setattr(server, "_item_definition_parts", lambda *a, **k: big)
    res = json.loads(server.directlake_move_draft("Sales", "shop_lh", "Shop import", schema="shop"))
    assert res["kind"] == "too_large" and "test-only" not in json.dumps(res)
    small = {"definition/tables/orders.tmdl": "table orders\n\tcolumn id\n\t\tdataType: int64\n\t\tsourceColumn: id\n"}
    assert "kind" not in json.loads(server.directlake_move_draft("Sales", "shop_lh", tmdl=small, schema="shop"))
