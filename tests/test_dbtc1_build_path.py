"""Round DBTC1: "How do you build today?", an optional step in /app after the check (fabric_backend/build_path.py), behind
KRUSGRAPH_BUILD_PATH, off by default, and the guide docs/CHOOSE-DBT-OR-NOTEBOOKS.md it points to.

Off (unset, empty or "0"), every byte is as before: the /app page, each step's answer (the check's included), the answer
to a request for the new step (the same refusal as any step the endpoint does not take), the `start` tool's answers and
the site's pages. On, the check's answer gains one secondary button; the step answers with four ways to build, and each
way names the Krusgraph draft that fits and the guide's section. The step calls no tool, reads nothing from Fabric and
writes nothing: fixed text chosen by the tap (or a typed name, matched by match_choice's fixed rules). Invented names
only (the synthetic SAP demo of tests/wb15_fake.py, the test tenant of tests/ap1_support.py)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import build_path, guided_app, server, tool_status  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "CHOOSE-DBT-OR-NOTEBOOKS.md"
HTML = {"Accept": "text/html"}
PLACE = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
OFF = (None, "", "0", "off")


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def journey(monkeypatch, keys):
    app, a, fake = s.entra_app(monkeypatch, keys)
    s.data(monkeypatch)
    c = TestClient(app, base_url=s.ORIGIN, follow_redirects=False)
    with c:
        assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
        yield c


def _switch(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(build_path.ENV, raising=False)
    else:
        monkeypatch.setenv(build_path.ENV, value)


def _walk(c) -> list[tuple[int, bytes]]:
    """The read half of the path, as the page walks it, and a request for the new step: (status, body) each."""
    out = []
    for body in ({}, {"workspace": "demo"}, {**PLACE, "step": "check"}, {**PLACE, "step": build_path.STEP},
                 {**PLACE, "step": build_path.STEP, "path": "spark"}):
        r = s.step(c, body)
        out.append((r.status_code, r.content))
    return out


# ------------------------------------------------------------------ off: byte for byte as before --------------------

def test_off_every_answer_of_app_is_byte_identical(journey, monkeypatch):
    c = journey
    runs = {}
    for value in OFF:
        _switch(monkeypatch, value)
        guided_app.LAST.clear()          # APPOL1: "Continue with ..." follows the session's last check, not the switch
        page = c.get(guided_app.PATH, headers=HTML)
        runs[value] = [(page.status_code, page.content)] + _walk(c)
    first = runs[None]
    for value in OFF[1:]:
        assert runs[value] == first, value
    check = json.loads(first[3][1])
    assert check["stage"] == "check" and [b["label"] for b in check["buttons"]] == ["Next: Decide"]
    assert build_path.QUESTION.encode() not in b"".join(body for _, body in first)
    # the new step, switched off, is refused exactly as a step the endpoint does not take
    other = s.step(c, {**PLACE, "step": "no_such_step"})
    assert first[4] == first[5] == (other.status_code, other.content) and other.status_code == 400
    assert json.loads(other.content)["kind"] == "wrong_step"


def test_on_the_page_and_the_answers_before_the_check_are_unchanged(journey, monkeypatch):
    c = journey
    _switch(monkeypatch, None)
    guided_app.LAST.clear()              # APPOL1: as above, each walk starts without a place to continue with
    off = [c.get(guided_app.PATH, headers=HTML).content] + [b for _, b in _walk(c)[:3]]
    _switch(monkeypatch, "1")
    guided_app.LAST.clear()
    on = [c.get(guided_app.PATH, headers=HTML).content] + [b for _, b in _walk(c)[:3]]
    assert on[:3] == off[:3]                                   # the page itself, the first answers: no new byte
    a, b = json.loads(off[3]), json.loads(on[3])
    assert b["buttons"][:-1] == a["buttons"]                   # the check keeps its own buttons, in order ...
    assert {k: v for k, v in b.items() if k != "buttons"} == {k: v for k, v in a.items() if k != "buttons"}
    assert b["buttons"][-1] == {"label": build_path.QUESTION, "hint": "points to a draft; creates nothing",
                                "arguments": {**PLACE, "step": build_path.STEP}}       # ... and gains one, secondary


@pytest.mark.parametrize("value", ["1", "0"])
def test_the_start_tool_and_the_site_do_not_depend_on_the_switch(monkeypatch, value):
    import wb15_fake
    from fabric_backend import flow_state
    wb15_fake.install(monkeypatch)
    _switch(monkeypatch, None)
    flow_state.clear()                                         # the flow's own counter starts again for each run
    before = [server.start(workspace="demo", source="demo_lh", schema="dbo", step=st) for st in ("", "check")]
    _switch(monkeypatch, value)
    flow_state.clear()
    after = [server.start(workspace="demo", source="demo_lh", schema="dbo", step=st) for st in ("", "check")]
    assert after == before
    assert build_path.QUESTION not in "".join(after)


def test_the_site_is_byte_identical_on_and_off(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.delenv(guided_app.ENV, raising=False)
    with TestClient(server.build_app(), base_url="https://krusgraph.com") as c:
        urls = re.findall(r"<loc>https://[^/<]+(/[^<]*)</loc>", c.get("/sitemap.xml").text)
        paths = sorted(set(urls) | {"/", "/docs", "/llms.txt", "/llms-full.txt", "/robots.txt", "/sitemap.xml"})
        assert len(paths) > 20
        _switch(monkeypatch, None)
        off = {p: c.get(p).content for p in paths}
        _switch(monkeypatch, "1")
        on = {p: c.get(p).content for p in paths}
    assert [p for p in paths if on[p] != off[p]] == []


# ------------------------------------------------------------------ on: the step --------------------------------------

def test_on_the_step_asks_and_routes_and_calls_no_tool(journey, monkeypatch):
    import wb15_fake
    c = journey
    _switch(monkeypatch, "1")
    calls = []
    monkeypatch.setattr(server, "start", lambda **k: calls.append(k) or "{}")
    q = s.step(c, {**PLACE, "step": build_path.STEP}).json()
    assert q["stage"] == build_path.STEP and q["who"] == "onto" and q["say"] == build_path.QUESTION
    assert q["line"] == build_path.ONLY_ROUTES and q["chosen"] == PLACE
    assert [(x["label"], x["hint"]) for x in q["choices"]] == [("SQL and Git", "dbt, tests in CI"),
                                                               ("Spark notebooks", "lakehouse Delta tables"),
                                                               ("Views", "a thin gold layer"),
                                                               ("Low-code", "Dataflow Gen2")]
    assert [b["arguments"]["step"] for b in q["buttons"]] == ["check"]
    drafts = {"sql_git": ["dbt_schema"], "spark": ["silver_notebook_draft", "gold_views_draft"],
              "views": ["create_views", "gold_views_draft"], "low_code": ["data_dictionary", "join_path", "review_plan"]}
    for choice in q["choices"]:
        key = choice["arguments"]["path"]
        r = s.step(c, choice["arguments"]).json()
        assert r["stage"] == build_path.STEP and r["who"] == "builder" and r["path"] == key and r["chosen"] == PLACE
        for tool in drafts[key]:
            assert tool in r["say"], (key, tool)
        assert r["line"].startswith("When each path fits: " + build_path.GUIDE + "#")
        assert [b["label"] for b in r["buttons"]] == ["Next: Decide", "Choose another way", "Back to the check"]
        assert r["buttons"][0]["arguments"] == {**PLACE, "step": "decide"} and r["buttons"][0]["primary"]
    assert calls == [] and wb15_fake.WRITES == []             # no tool ran, nothing was read or written


def test_a_typed_way_is_matched_by_fixed_rules(journey, monkeypatch):
    c = journey
    _switch(monkeypatch, "1")
    hit = s.step(c, {**PLACE, "step": build_path.STEP, "text": " spark "}).json()
    assert hit["path"] == "spark"
    low = s.step(c, {**PLACE, "step": build_path.STEP, "text": "LOW-CODE"}).json()
    assert low["path"] == "low_code"
    none = s.step(c, {**PLACE, "step": build_path.STEP, "text": "cobol"}).json()
    assert "path" not in none and none["match"]["candidates"] == [] and len(none["choices"]) == 4
    two = s.step(c, {**PLACE, "step": build_path.STEP, "text": "s"}).json()            # several contain it: no guess
    assert "path" not in two and len(two["match"]["candidates"]) > 1
    bad = s.step(c, {**PLACE, "step": build_path.STEP, "path": "<script>"}).json()     # an unknown way: the question
    assert bad["say"] == build_path.QUESTION and "path" not in bad


def test_on_the_step_keeps_the_endpoints_locks(journey, monkeypatch):
    c = journey
    _switch(monkeypatch, "1")
    assert s.step(c, {"step": build_path.STEP}, Origin="https://evil.example").status_code == 403
    c.cookies.clear()
    assert s.step(c, {"step": build_path.STEP}).status_code == 401


def test_the_switch_is_read_on_every_request(monkeypatch):
    for value, want in ((None, False), ("", False), ("0", False), ("no", False), ("1", True), ("true", True), (" ON ", True)):
        _switch(monkeypatch, value)
        assert build_path.on() is want, value


# ------------------------------------------------------------------ the words and the guide ---------------------------

def _slug(heading: str) -> str:
    """GitHub's anchor for a Markdown heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_every_route_points_at_a_section_of_the_guide_and_names_real_tools():
    text = GUIDE.read_text(encoding="utf-8")
    anchors = {_slug(h) for h in re.findall(r"^#{2,3} (.+)$", text, re.M)}
    tools = set(tool_status.STATUS)
    for key, (label, hint, say, anchor) in build_path.PATHS.items():
        assert anchor in anchors, key
        named = set(re.findall(r"\b([a-z]+_[a-z_]+)\b", say)) - {"check_rows"}
        assert named and named <= tools, (key, named - tools)
    assert build_path.GUIDE.endswith("/docs/" + GUIDE.name)


BANNED = ("proven", "integrated with", "works with", "together with", "partner", "certified", "endorsed",
          "generally available", "the only", "seamless", "one-click", "self-learning", "faster", "saves", "saving",
          "cost", "cheaper", "minutes", "hours", "better than", "best", "hallucinat", "safer", "maker")


@pytest.mark.parametrize("where", ["guide", "app"])
def test_no_banned_claim_in_the_guide_or_the_step(where):
    if where == "guide":
        text = GUIDE.read_text(encoding="utf-8")
    else:
        text = " ".join([build_path.QUESTION, build_path.ONLY_ROUTES]
                        + [" ".join(v[:3]) for v in build_path.PATHS.values()])
    low = re.sub(r"<https?://[^>]+>", "", text).lower()
    found = [w for w in BANNED if re.search(r"(?<![\w-])" + re.escape(w), low)]
    assert found == []


def test_the_guide_is_linked_and_says_what_was_not_run():
    text = GUIDE.read_text(encoding="utf-8")
    for doc in ("docs/DBT.md", "README.md", "fabric_backend/page_templates/DOCS.md"):
        assert "CHOOSE-DBT-OR-NOTEBOOKS.md" in (ROOT / doc).read_text(encoding="utf-8"), doc
    assert "We have not run dbt on these files against a Fabric Warehouse" in text
    assert "Nested CTEs" in text and "dbt-utils" in text and "Read on 15 December 2026." in text
    for url in ("https://learn.microsoft.com/en-us/fabric/data-warehouse/tutorial-setup-dbt",
                "https://learn.microsoft.com/en-us/fabric/data-warehouse/tsql-surface-area",
                "https://github.com/microsoft/dbt-fabric"):
        assert url in text
    assert "not a ranking" in text
