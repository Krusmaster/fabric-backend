"""Round APPDL1 (28 December 2026): "Download the drafts" in /app (fabric_backend/guided_drafts.py, behind
KRUSGRAPH_APP_DOWNLOADS). Invented names and ids only; the data is the synthetic SAP demo (tests/ap1_support.py) and the
in-memory Fabric of tests/ap2_support.py, so nothing reaches Microsoft.

Checked:
- off: the /app page is byte for byte the page without the round, POST /app/api/drafts and the files under
  /static/drafts/ are the site's 404;
- on: the page gains exactly its three parts; each file is the MCP tool's own text for the same plan, a link the person
  rejected or left open is in none of them, a column whose name looks personal is handled as the tool handles it, and
  nothing is written to Fabric or kept for the session;
- the locks: Origin, JSON, a session, another person's session and an earlier dry run's card get no file; no plan yet,
  a draft that is too large and a tool's refusal are said in plain words;
- the file's name is ASCII whatever the source is called, its media type is its own, and it is always an attachment.

In Chromium (tests/appdl1_downloads_browser.js) at 375 and 1280 px, light and dark, on the page as it is and on the calm
page (KRUSGRAPH_APP_CLEAN): the card, the three downloads with
the keyboard alone, the words after each, axe-core, the targets' height and no sideways scroll.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, guided_clean, server  # noqa: E402
from fabric_backend import guided_drafts as D  # noqa: E402
from live_server import ThreadServer  # noqa: E402

TESTS = Path(__file__).parent
CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
ITEM = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
TARGET = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
JSON_HEADERS = {"Origin": s.ORIGIN, "Content-Type": "application/json"}
NAMES = {"data_dictionary": "krusgraph-data-dictionary.demo-lh.dbo.md", "gold_views": "krusgraph-gold-views.demo-lh.dbo.sql",
         "dbt_sources": "krusgraph-dbt-sources.demo-lh.dbo.yml"}


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _page(monkeypatch, keys, on=False):
    if on:
        monkeypatch.setenv(D.ENV, "1")
    else:
        monkeypatch.delenv(D.ENV, raising=False)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, dict(r.headers), c


@pytest.fixture
def app(monkeypatch, keys):
    """Signed in, on the synthetic SAP demo with an in-memory build workspace; the switch on."""
    flow_state.clear()
    guided_build.BUILDS.clear()
    monkeypatch.setenv(D.ENV, "1")
    a, auth, fake = s.entra_app(monkeypatch, keys)
    fabric = s2.data(monkeypatch)
    token = s.tok(keys[0])
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, token).status_code == 302
    yield c, fabric, token, auth, fake
    c.__exit__(None, None, None)


def ask(c, body, **headers):
    return c.post(guided_app.DRAFTS, content=json.dumps(body), headers={**JSON_HEADERS, **headers})


def dry(c):
    r = c.post(guided_app.BUILD, content=json.dumps({"action": "dry_run", **CH, "target": TARGET}), headers=JSON_HEADERS)
    assert r.status_code == 200 and r.json()["stage"] == "dry_run", r.text
    return r.json()


def card(c) -> dict:
    r = ask(c, {"action": "card"})
    assert r.status_code == 200, r.text
    return r.json()["card"]


def file(c, draft, plan=None):
    return ask(c, {"action": "file", "draft": draft, "plan": plan or card(c)["plan"]})


def tool(app, name, **more) -> dict:
    """The MCP tool's own answer, with the same person's tokens."""
    _, _, token, auth, _ = app
    who = flow_state.who_of({"oid": "person-1", "tid": s.TID}, None)
    with server.workload_tokens(guided_app.SessionTokens(auth._obo, token, s.TID, who)):
        return json.loads(getattr(server, name)(**CH, **more))


# ------------------------------------------------------------------ 1. off: as before ------------------------------------

def test_off_the_page_is_byte_for_byte_as_without_the_round(monkeypatch, keys):
    off, h_off, c = _page(monkeypatch, keys)
    monkeypatch.setattr(D, "page_parts", lambda: None)
    without, h_without, _ = _page(monkeypatch, keys)
    assert off == without and h_off["content-security-policy"] == h_without["content-security-policy"]
    assert "drafts-root" not in off and D.TITLE not in off
    for path in ("/static/drafts/drafts.js", "/static/drafts/drafts.css"):
        r, other = c.get(path), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text
    for method in ("GET", "POST", "PUT", "DELETE"):
        r = c.request(method, guided_app.DRAFTS, content=b'{"action": "card"}', headers=JSON_HEADERS)
        assert r.status_code == 404 and r.text == "not found"


def test_on_the_page_gains_exactly_its_three_parts(monkeypatch, keys):
    off, h_off, _ = _page(monkeypatch, keys)
    on, h_on, c = _page(monkeypatch, keys, on=True)
    parts = D.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert h_on["content-security-policy"] == h_off["content-security-policy"]
    js = c.get("/static/drafts/drafts.js")
    assert js.status_code == 200 and c.get("/static/drafts/drafts.css").status_code == 200
    assert "innerHTML" not in js.text and guided_app.DRAFTS in parts["body"]


@pytest.mark.parametrize("value,want", [("1", True), ("true", True), ("on", True), ("", False), ("0", False), ("off", False), ("maybe", False)])
def test_the_switch(monkeypatch, value, want):
    monkeypatch.setenv(D.ENV, value)
    assert D.on() is want


# ------------------------------------------------------------------ 2. the files -----------------------------------------

def test_each_file_is_the_tools_own_text_for_the_dry_runs_plan(app):
    c, fabric, token, *_ = app
    # Accept in Decide confirms the link; the tools get the same confirmed link as an argument
    s.step(c, {**CH, "step": "decide"})
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}})
    dry(c)
    kept = dict(guided_build.BUILDS.get(guided_app._digest(c.cookies[guided_app.SESSION_COOKIE])))
    v = card(c)
    assert v["title"] == D.TITLE and v["place"] == "demo \u203a demo_lh \u203a dbo"
    assert [x["draft"] for x in v["drafts"]] == list(D.DRAFTS) and v["drafts"][0]["draft"] == "data_dictionary"
    from fabric_backend import review
    args = review.carried_arguments(review.read(kept["dry"]["rv"]))
    args = {"keys": args["keys"] or None, "confirmed": args["confirmed"] or None}
    got = {}
    for draft, d in D.DRAFTS.items():
        r = file(c, draft)
        assert r.status_code == 200, r.text
        assert r.headers["content-type"] == d["type"] + "; charset=utf-8"
        assert r.headers["content-disposition"] == f'attachment; filename="{NAMES[draft]}"'
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
        assert token not in r.text and s.TID not in r.text
        got[draft] = r.content.decode("utf-8")
    assert got["data_dictionary"] == tool(app, "data_dictionary", **args)["markdown"]
    assert got["dbt_sources"] == tool(app, "dbt_schema", **args)["yaml"]
    gold = tool(app, "gold_views_draft", **args)
    assert gold["views"] and [got["gold_views"].index(x["sql"]) for x in gold["views"]] == sorted(
        got["gold_views"].index(x["sql"]) for x in gold["views"])
    assert fabric.writes == []                                                            # nothing was written to Fabric
    after = guided_build.BUILDS.get(guided_app._digest(c.cookies[guided_app.SESSION_COOKIE]))
    assert dict(after) == kept                                                            # and nothing more is kept


@pytest.mark.parametrize("review", ["rejected", "skipped"])
def test_a_link_the_dry_run_left_out_is_in_no_file(app, review):
    c = app[0]
    dry(c)
    row = "| sap_vbap | MANDT+VBELN | sap_vbak |"
    first = card(c)["plan"]
    s.step(c, {**CH, "step": "decide"})
    s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": review}})
    dry(c)
    now = card(c)["plan"]
    assert now != first
    assert row in tool(app, "data_dictionary")["markdown"]                # the names alone still propose it
    assert row not in file(c, "data_dictionary", now).text
    assert "join sap_vbap.MANDT+VBELN -> sap_vbak" not in file(c, "gold_views", now).text


def test_columns_that_look_personal_are_handled_as_the_tools_handle_them(app):
    c = app[0]
    dry(c)
    notice = tool(app, "gold_views_draft")["personal_data"]
    flagged = [x["column"] for x in notice["omitted"]]
    assert flagged
    sql = file(c, "gold_views").text
    head, statements = sql.split("CREATE OR REPLACE MATERIALIZED LAKE VIEW", 1)
    assert "looks like personal data" in head and all(col in head for col in flagged)
    for x in notice["omitted"]:
        assert not re.search(rf"\.`{re.escape(x['column'])}` AS", statements), x
    text = file(c, "data_dictionary").text
    assert [x for x in flagged if f"| {x} |" not in text] == []                          # as data_dictionary names them


def test_after_create_the_same_card_still_gives_its_files(app):
    c = app[0]
    v = dry(c)
    plan = card(c)["plan"]
    r = c.post(guided_app.BUILD, content=json.dumps({"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}),
               headers=JSON_HEADERS)
    assert r.status_code == 200 and r.json().get("run"), r.text
    assert card(c)["plan"] == plan and file(c, "data_dictionary", plan).status_code == 200


# ------------------------------------------------------------------ 3. what gets no file ---------------------------------

def test_before_a_dry_run_there_is_no_card_and_the_answer_says_why(app):
    c = app[0]
    assert ask(c, {"action": "card"}).json() == {"card": None}
    s.step(c, {**CH, "step": "check"})
    assert ask(c, {"action": "card"}).json() == {"card": None}
    r = file(c, "data_dictionary", "0" * 24)
    assert r.status_code == 409 and r.json() == {"error": D.NO_PLAN, "kind": "no_plan", "hint": D.NO_PLAN_HINT}
    assert s.step(c, {"sample": True, "step": "dry_run"}).status_code == 200              # the sample shop keeps no plan here
    assert ask(c, {"action": "card"}).json() == {"card": None}


def test_the_address_has_ap1s_locks(app):
    c = app[0]
    dry(c)
    body = {"action": "file", "draft": "data_dictionary", "plan": card(c)["plan"]}
    assert ask(c, body, Origin="https://evil.example").status_code == 403
    assert ask(c, body, **{"Content-Type": "text/plain"}).status_code == 403
    assert ask(c, body, **{"Content-Type": "application/x-www-form-urlencoded"}).status_code == 403
    for bad in ({}, ["card"], {"action": "all"}, {"action": ["card"]}, {"action": "card", "workspace": "x"}, {**body, "draft": "review"},
                {**body, "draft": ["data_dictionary"]}, {**body, "plan": 1}, {**body, "workspace": "other"},
                {"action": "file", "draft": "data_dictionary"}):
        assert ask(c, bad).status_code == 400, bad
    assert c.post(guided_app.DRAFTS, content=b"not json", headers=JSON_HEADERS).status_code == 400
    assert c.get(guided_app.DRAFTS).status_code == 404
    other = TestClient(c.app, base_url=s.ORIGIN, follow_redirects=False)
    r = ask(other, body)
    assert r.status_code == 401 and r.json()["kind"] == "sign_in"


def test_another_persons_session_never_gets_this_plan(app, keys):
    c, _, _, _, fake = app
    dry(c)
    plan = card(c)["plan"]
    other = TestClient(c.app, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(other, fake, s.tok(keys[0], oid="person-2")).status_code == 302
    assert ask(other, {"action": "card"}).json() == {"card": None}
    r = file(other, "data_dictionary", plan)
    assert r.status_code == 409 and r.json()["kind"] == "no_plan"


def test_an_earlier_dry_runs_card_gets_no_file_of_the_later_one(app):
    c = app[0]
    dry(c)
    r = file(c, "data_dictionary", "0" * 24)
    assert r.status_code == 409 and r.json() == {"error": D.OLD_PLAN, "kind": "stale", "hint": D.OLD_PLAN_HINT}


def test_a_draft_past_the_limit_is_not_sent_in_part(app, monkeypatch):
    c = app[0]
    dry(c)
    whole = {k: len(file(c, k).text) for k in D.DRAFTS}
    for draft, n in whole.items():
        monkeypatch.setattr(D, "FILE_CHARS", n)
        assert file(c, draft).headers["content-disposition"]
        monkeypatch.setattr(D, "FILE_CHARS", n - 1)
        r = file(c, draft)
        assert r.json() == {"error": D.TOO_LARGE, "kind": "too_large", "hint": D.TOO_LARGE_HINT.format(tool=D.DRAFTS[draft]["tool"])}
        assert "content-disposition" not in r.headers
        monkeypatch.setattr(D, "FILE_CHARS", 200)                         # past the tool's own room too: it says truncated
        assert file(c, draft).json()["kind"] == "too_large"


def test_a_file_can_be_longer_than_a_chat_answer_and_the_tools_answers_stay_as_they_were(app, monkeypatch):
    c = app[0]
    dry(c)
    monkeypatch.setattr(server, "MAX_RESULT_CHARS", 3000)
    assert "truncated" in tool(app, "data_dictionary") and "truncated" in tool(app, "dbt_schema") and "truncated" in tool(app, "gold_views_draft")
    r = file(c, "data_dictionary")
    assert len(r.text) > 3000 and r.text.rstrip().splitlines()[-1].startswith("|")
    assert server.DRAFT_CHARS.get() is None
    assert "truncated" in tool(app, "data_dictionary")


def test_a_tools_refusal_and_an_error_are_said_in_its_own_words(app, monkeypatch):
    c = app[0]
    dry(c)
    monkeypatch.setattr(server, "gold_views_draft", lambda **k: json.dumps({"error": "Only a lakehouse.", "kind": "unsupported", "hint": "Choose one.", "x": 1}))
    r = file(c, "gold_views")
    assert r.json() == {"error": "Only a lakehouse.", "kind": "unsupported", "hint": "Choose one."}

    def boom(**k):
        raise RuntimeError("secret " + app[2])
    monkeypatch.setattr(server, "gold_views_draft", boom)
    r = file(c, "gold_views")
    assert r.json()["error"] and app[2] not in r.text and "content-disposition" not in r.headers


def test_the_rate_limit(app, monkeypatch):
    c = app[0]
    dry(c)
    plan = card(c)["plan"]
    monkeypatch.setattr(D, "make", lambda *a: {"error": "x", "kind": "y"})
    codes = [file(c, "data_dictionary", plan).status_code for _ in range(13)]
    assert codes == [200] * 12 + [429]


@pytest.mark.parametrize("source,want", [
    ("Försäljning lh", "forsaljning-lh"), ('a"; filename="x.exe', "a-filename-x-exe"), ("../../etc/passwd", "etc-passwd"),
    ("a\r\nSet-Cookie: x=1", "a-set-cookie-x-1"), ("\u58f2\u4e0a", "x"), ("", "x"), ("w" * 300, "w" * D.NAME_PART)])
def test_the_file_name_is_ascii_whatever_the_source_is_called(source, want):
    name = D.file_name("data_dictionary", {"source": source, "schema": "sap+crm"})
    assert name == f"krusgraph-data-dictionary.{want}.sap-crm.md" and re.fullmatch(r"[a-z0-9.-]+", name)


def test_no_name_reaches_the_log(app, capsys):
    c = app[0]
    dry(c)
    plan = card(c)["plan"]
    capsys.readouterr()
    file(c, "data_dictionary", plan)
    out = capsys.readouterr().out
    line = [json.loads(x) for x in out.splitlines() if "krusgraph.app.draft" in x][-1]
    assert line["draft"] == "data_dictionary" and line["chars"] > 1000 and set(line) == {"event", "draft", "chars"}


# ------------------------------------------------------------------ 4. the words and the docs ----------------------------

BANNED = ("works with", "integrated with", "seamless", "one-click", "proven", "verified", "certified", "validated",
          "partner", "official", "the only", "self-learning", "stores nothing", "faster", "saves", "minutes", "every tool")


def test_the_words_claim_nothing_the_rules_bar():
    js = (Path(D.__file__).parent / "static" / D.STATIC_SUB / "drafts.js").read_text(encoding="utf-8")
    words = " ".join([D.TITLE, D.LINE, D.NO_PLAN, D.NO_PLAN_HINT, D.OLD_PLAN, D.OLD_PLAN_HINT, D.TOO_LARGE, D.TOO_LARGE_HINT,
                      *(x for d in D.DRAFTS.values() for x in (d["label"], d["note"])), *re.findall(r"'([A-Z][^']+)'", js)]).lower()
    assert not [w for w in BANNED if w in words]


def test_the_switch_is_documented():
    root = TESTS.parent
    ops = (root / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    assert f"| `{D.ENV}` | `0` |" in ops
    for name in ("SWITCHES.md", "LIVE-TEST.md", "STUDIO-VIEW.md"):
        assert D.ENV in (root / "docs" / name).read_text(encoding="utf-8"), name
    assert D.ENV in (root / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ in Chromium ------------------------------------------

import test_vl4c_studio_view as vl4c  # noqa: E402
from test_clean1_app_shell import need_axe  # noqa: E402

SHOTS = os.environ.get("APPDL1_SHOTS", "")
RUNS = [(clean + str(w), w, h, scheme) for clean in ("", "clean-") for w, h in ((375, 812), (1280, 900)) for scheme in ("light", "dark")]


@pytest.fixture(scope="module")
def served():
    if not vl4c._browser_ready():
        if os.environ.get("CI"):
            pytest.fail("APPDL1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    need_axe()
    mp = pytest.MonkeyPatch()
    mp.setenv(D.ENV, "1")
    mp.setattr(D, "RATE", "100/minute")          # every walk is the same person here; the limit has its own test above
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app_, _, fake = s.entra_app(mp, (priv, priv.public_key()))
    s2.data(mp)
    token = s.tok(priv)

    def redeem(self, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, None, data)
    mp.setattr(guided_app.App, "_entra_post", redeem)
    srv = ThreadServer(app_, log_level="warning", lifespan="on")
    try:
        port = srv.start()
    except BaseException:
        mp.undo()                 # a server that did not start leaves no double behind
        raise
    try:
        yield f"http://localhost:{port}"
    finally:
        srv.stop()
        mp.undo()
        guided_app.SESSIONS.clear()


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served, tmp_path_factory):
    name, w, h, scheme = request.param
    with pytest.MonkeyPatch.context() as mp:                    # the calm page (CLEAN1) reads its switch on every request
        mp.setenv(guided_clean.ENV, "1" if name.startswith("clean-") else "0")
        out = _walk(served, name, w, h, scheme, tmp_path_factory)
    assert out["next"] or not name.startswith("clean-")         # there the choices scroll with the answer: the card keeps them in view
    return out


def _walk(served, name, w, h, scheme, tmp_path_factory):
    flow_state.clear()
    guided_build.BUILDS.clear()
    shot = str(Path(SHOTS) / f"appdl1-{name}-{scheme}") if SHOTS else ""
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["node", str(TESTS / "appdl1_downloads_browser.js"), served, str(w), str(h), scheme, str(vl4c.AXE_JS),
                        str(tmp_path_factory.mktemp("downloads")), shot], capture_output=True, text=True, timeout=400)
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    assert "fatal" not in out, out["fatal"]
    assert out["errors"] == []
    return out


def test_browser_three_files_are_downloaded_with_the_keyboard(run):
    assert run["title"] == D.TITLE and run["place"] == "demo \u203a demo_lh \u203a dbo"
    assert [x["name"] for x in run["files"]] == list(NAMES.values())
    heads = [x["head"] for x in run["files"]]
    assert heads[0].startswith("# Data dictionary: demo_lh / dbo") and heads[1].startswith("-- Draft of the gold views") and "version: 2" in heads[2]
    assert [x["said"] for x in run["files"]] == [f"Downloaded {n}. Nothing was written to Fabric." for n in NAMES.values()]
    assert [x["focus"] for x in run["files"]] == list(D.DRAFTS)                    # the focus stays on the button pressed
    assert run["bodies"] and all(set(b) <= {"action", "draft", "plan"} for b in run["bodies"])


def test_browser_an_ended_session_says_so_with_a_way_back(run):
    assert run["ended"] == {"text": "Sign in first. Sign in again", "href": guided_app.LOGIN}


def test_browser_no_axe_violation_no_sideways_scroll_and_targets(run):
    assert run["axe"] == [] and run["overflow"] <= 0 and run["cardOverflow"] <= 0.5 and run["targetMin"] >= 44
