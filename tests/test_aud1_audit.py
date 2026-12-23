"""Round AUD1 (22 December 2026, experimental): the data audit (fabric_backend/audit_report.py) and its place in /app
(fabric_backend/guided_audit.py, static/audit/), behind KRUSGRAPH_AUDIT, off by default. Invented names only; the data
is the synthetic shop (seed.py) and the synthetic SAP demo (tests/wb15_fake.py).

- The composer is deterministic: the same review gives the same bytes; the same three sentences are chosen each time;
  the time is the caller's and is the only field that differs.
- No row value of seed.py is in the JSON, the Markdown or the endpoint's answer.
- What was not counted is "not checked", never passed.
- No banned word (tools/docs_lint.py BANNED, the rules' list and the site's claims tests, and "one-click", "hyper",
  "fast", "quick") in any text the audit writes.
- At most 25 words in each of the card's sentences; no weighted score anywhere.
- With the switch off: the /app page is byte for byte the page without the round, the route and the files are the
  site's 404, the asset version does not read the folder, and no Check is kept for the audit.
- With it on: the page gains one stylesheet, one empty place and one script; the route sits behind /app's locks
  (Origin, JSON, a session, the rate limit) and answers the report of the session's own Check, or of the sample.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from fabric_backend import audit_report as A, guided_audit as G, pages, review, seed

ROOT = Path(__file__).parent.parent
STATIC = pages.STATIC_DIR / G.STATIC_SUB
EXTRA_BANNED = (r"one[- ]click", r"\bhyper\w*", r"\bfast\w*", r"\bquick\w*", r"\bspeed\w*", r"\binstant\w*", r"seamless",
                r"in minutes", r"\bverified\b", r"\bofficial\b", r"\bvalidated\b", r"stores nothing",
                r"the only", r"self-learning", r"\bGA\b", r"works with", r"\bcertif\w*", r"\bscore\b", r"\bcompliance\b",
                r"\bguarantee\w*")


def banned_in(text: str) -> list[str]:
    """Every banned word or phrase found in `text`: docs_lint's BANNED and the list above."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import docs_lint
    out = []
    for b in list(docs_lint.BANNED) + list(EXTRA_BANNED):
        flags = 0 if b == r"\bGA\b" else re.I
        out += [m.group(0) for m in re.finditer(b, text, flags=flags)]
    return out


def seed_values() -> list[str]:
    """The text values of seed.py's shop rows (four characters or more) that are not a table or column name."""
    names = {t.name.lower() for t in seed.schema("shop")} | {c.lower() for t in seed.schema("shop") for c in t.column_names}
    vals = set()
    for rows in seed.rows().values():
        for r in rows:
            for v in r:
                if isinstance(v, str) and len(v) >= 4 and v.lower() not in names:
                    vals.add(v)
    return sorted(vals)


def _sample() -> dict:
    return G.sample_report()


# ------------------------------------------------------------------ the composer ----------------------------------

def test_the_same_review_gives_the_same_bytes_and_only_the_time_differs():
    a, b = A.dumps(_sample()), A.dumps(_sample())
    assert a == b
    one, two = G.sample_report("2026-12-22T09:00Z"), G.sample_report("2026-12-22T10:00Z")
    assert one["head"].pop("generated_at") != two["head"].pop("generated_at")
    assert A.dumps(one) == A.dumps(two)
    assert A.markdown(_sample()) == A.markdown(_sample())


def test_the_same_three_sentences_each_time_in_the_fixed_order():
    cards = [A.card(_sample()) for _ in range(3)]
    assert cards[0] == cards[1] == cards[2]
    s = cards[0]["sentences"]
    assert s == ["6 of your 6 links hold when I count the rows.",
                 "products.list_price repeats on every order_items row, so a sum over those rows counts it more than once.",
                 "1 thing needs you. It is one short question with answers to choose from."]
    assert _sample()["summary"]["sentences"]["finding_rule"] == "doubled_total"       # CARD_RULES: a total first
    assert all(len(x.split()) <= 25 for x in s)


def test_the_finding_rules_go_in_their_order():
    rv = G.sample_review()
    rv = json.loads(json.dumps(rv))
    rv["other_checks"] = {}                                          # no total counted as repeated
    assert A.compose(rv)["summary"]["sentences"]["finding_rule"] == "no_key"       # audit_log has none
    for it in rv["items"]:
        if it["id"] == "rel:order_items.order_id>orders":
            it["check"] = {"status": "failed", "result": {"rows_with_value": 134, "orphans": 3}, "verdict": "3 orphans"}
    rep = A.compose(rv)
    assert rep["summary"]["sentences"]["finding_rule"] == "link_fails"
    assert rep["summary"]["sentences"]["finding"] == "3 order_items rows point at nothing in orders, so that link does not hold yet."


def test_no_weighted_score_and_the_status_is_words():
    rep = _sample()
    assert rep["summary"]["status"] == {"id": "almost", "words": "Ready to build, with 1 question left"}
    text = A.dumps(rep) + A.markdown(rep)
    assert not re.search(r"\bscore\b|/100|\d+ ?%", A.markdown(rep).split("## Tables")[0])
    assert "score" not in text.lower()


def test_no_row_value_anywhere():
    rep = _sample()
    got = G.answer_of(rep)
    text = A.dumps(rep) + A.markdown(rep) + json.dumps(got)
    leaked = [v for v in seed_values() if v in text]
    assert seed_values() and leaked == []


def test_what_was_not_counted_is_not_checked_never_passed():
    rv = G.sample_review()
    for it in rv["items"]:
        if it["type"] == "relationship":
            it["check"] = {"status": "not_checked"}
    rv["counts"]["links"].update({"holds": 0, "not_counted": rv["counts"]["links"]["total"]})
    rep = A.compose(rv)
    assert {r["state"] for r in rep["sections"]["links"]} == {A.NOT_CHECKED}
    assert rep["summary"]["sentences"]["holds"] == "0 of your 6 links hold when I count the rows; 6 not checked."
    assert "passed" not in A.markdown(rep)
    assert rep["sections"]["tables"][1] == {"table": "audit_log", "role": "fact", "area": "customers area", "columns": 3,
                                            "rows": A.NOT_CHECKED}


def test_every_section_is_there_and_the_personal_columns_are_names_and_rules_only():
    rep = _sample()
    assert set(rep["sections"]) == {"sources", "tables", "keys", "links", "decisions", "totals", "personal", "not_read", "next"}
    assert rep["sections"]["personal"] == [{"table": "addresses", "column": "city", "rule": "P5", "what": "an address"},
                                           {"table": "customers", "column": "name", "rule": "P1", "what": "a person's name"}]
    assert rep["sections"]["keys"]["without_key"] == ["audit_log"]
    assert rep["sections"]["decisions"]["unlinked_columns"][0]["column"] == "ship_to_id"
    assert [n["kind"] for n in rep["sections"]["next"]] == ["amount_repeated", "ambiguous_target", "no_key"]
    assert all(n["owner"] == "" and n["status"] == "open" for n in rep["sections"]["next"])
    md = A.markdown(rep)
    for _, title in A.SECTION_TITLES:
        assert f"## {title}" in md or title == "Summary"
    assert A.DRAFT_LINE in md and A.NO_VALUES in md and A.NOT_KEPT in md


def test_what_can_be_built_in_everyday_words_with_the_fabric_term_small():
    rows = A.card(_sample())["build"]
    assert [(r["words"], r["term"]) for r in rows] == [(w, t) for _, w, t in A.BUILD_ROWS]
    assert {r["said"] for r in rows} == {"ready"}
    rv = G.sample_review()
    for it in rv["items"]:
        if it["id"] == "rel:order_items.order_id>orders":
            it["check"] = {"status": "failed", "result": {"rows_with_value": 134, "orphans": 3}}
    rows = A.card(A.compose(rv))["build"]
    assert rows[0]["said"] == "ready, with 1 link left out until you decide"
    assert rows[-1]["said"] == "ready"


def test_no_banned_word_in_any_text_the_audit_writes():
    rep = _sample()
    texts = [A.dumps(rep), A.markdown(rep), (STATIC / "audit.js").read_text(encoding="utf-8"),
             (ROOT / "docs" / "DATA-AUDIT.md").read_text(encoding="utf-8")]
    js = texts[2]
    strings = " ".join(re.findall(r"'([^'\\]*(?:\\.[^'\\]*)*)'", js))       # the page's words, not its code
    assert banned_in(texts[0] + texts[1] + strings + texts[3]) == []
    assert "Hyper" not in "".join(texts)


def test_the_names_are_data_audit_and_build_from_this_audit():
    assert A.TITLE == "Data audit" and A.BUILD_BUTTON == "Build from this audit"
    assert A.card(_sample())["button"] == "Build from this audit"


def test_the_file_name_is_made_of_safe_characters():
    assert G.file_base(_sample()) == "Sample_shop_shop_data_audit"
    assert G.file_base({"head": {"source": "../a b<c>", "schema": "dbo"}}) == "a_b_c_dbo_data_audit"


def test_the_script_sets_text_only():
    js = (STATIC / "audit.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "eval(" not in js and "outerHTML" not in js


def test_the_files_are_package_data():
    assert '"static/audit/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


# ------------------------------------------------------------------ /app, off and on --------------------------------

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, guided_studio  # noqa: E402

H = {"Origin": s.ORIGIN, "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _client(monkeypatch, keys, on: bool):
    if on:
        monkeypatch.setenv(G.ENV, "on")
    else:
        monkeypatch.delenv(G.ENV, raising=False)
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    return c


def test_off_the_page_route_and_files_are_as_without_the_round(monkeypatch, keys):
    c = _client(monkeypatch, keys, on=False)
    off = c.get(guided_app.PATH)
    monkeypatch.setattr(G, "page_parts", lambda: None)
    c2 = _client(monkeypatch, keys, on=False)
    without = c2.get(guided_app.PATH)
    assert off.text == without.text and off.headers["content-security-policy"] == without.headers["content-security-policy"]
    assert "audit" not in off.text.lower().replace("audit_log", "")
    for method in ("post", "get"):
        r = getattr(c, method)(guided_app.AUDIT, **({"content": json.dumps({"action": "report"}), "headers": H} if method == "post" else {}))
        other = getattr(c, method)(guided_app.PATH + "/api/no-such", **({"content": "{}", "headers": H} if method == "post" else {}))
        assert r.status_code == other.status_code == 404 and r.text == other.text
    for name in ("audit.js", "audit.css"):
        assert (STATIC / name).is_file()
        r, other = c.get(f"/static/{G.STATIC_SUB}/{name}"), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text


def test_off_no_check_is_kept_for_the_audit(monkeypatch, keys):
    s.data(monkeypatch)
    c = _client(monkeypatch, keys, on=False)
    guided_studio.STUDIO.clear()
    v = s.step(c, {"workspace": "demo"}).json()
    s.step(c, v["buttons"][0]["arguments"])
    assert len(guided_studio.STUDIO) == 0


def test_the_site_asset_version_does_not_read_the_folder():
    import hashlib
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]
    assert all(p.parent == STATIC for p in STATIC.glob("*"))


def test_on_the_page_gains_one_stylesheet_one_place_one_script(monkeypatch, keys):
    off = _client(monkeypatch, keys, on=False).get(guided_app.PATH).text
    c = _client(monkeypatch, keys, on=True)
    on = c.get(guided_app.PATH).text
    parts = G.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    v = G.audit_version()
    js, css = c.get(f"/static/audit/audit.js?v={v}"), c.get("/static/audit/audit.css")
    assert js.status_code == css.status_code == 200
    assert 'data-api="/app/api/audit"' in parts["body"] and " hidden>" in parts["body"]


def test_on_the_route_takes_the_locks_of_app(monkeypatch, keys):
    c = _client(monkeypatch, keys, on=True)
    body = json.dumps({"action": "report", "sample": True})
    cross = {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}
    assert c.post(guided_app.AUDIT, content=body, headers=cross).status_code == 403
    assert c.post(guided_app.AUDIT, content=body, headers={**H, "Origin": "https://evil.example"}).status_code == 403
    assert c.post(guided_app.AUDIT, content=body, headers={**H, "Content-Type": "text/plain"}).status_code == 403
    for bad in ({"action": "nope"}, {"action": "report", "sample": "yes"}, {"action": "report", "workspace": "demo"}, []):
        r = c.post(guided_app.AUDIT, content=json.dumps(bad), headers=H)
        assert r.status_code == 400 and r.json()["kind"] == "bad_request"
    anon = TestClient(c.app, base_url=s.ORIGIN, follow_redirects=False)
    assert anon.post(guided_app.AUDIT, content=body, headers=H).status_code == 401
    r = c.post(guided_app.AUDIT, content=body, headers=H)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    got = r.json()
    assert got["card"]["sample"] is True and got["file"] == "Sample_shop_shop_data_audit"
    assert json.loads(got["json"])["format"] == A.FORMAT and got["markdown"].startswith("# Data audit: Sample shop › shop")


def test_on_your_own_data_the_report_is_made_from_the_sessions_check(monkeypatch, keys):
    s.data(monkeypatch)
    c = _client(monkeypatch, keys, on=True)
    guided_studio.STUDIO.clear()
    r = c.post(guided_app.AUDIT, content=json.dumps({"action": "report"}), headers=H).json()
    assert r == {"error": "Choose the data first: the audit is made from a Check of your tables.", "kind": "not_found"}
    v = s.step(c, {"workspace": "demo"}).json()
    assert v["stage"] == "data"
    s.step(c, v["buttons"][0]["arguments"])
    calls = []
    from fabric_backend import server
    monkeypatch.setattr(server, "_execute_factory", lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(AssertionError))
    got = c.post(guided_app.AUDIT, content=json.dumps({"action": "report"}), headers=H).json()
    assert calls == []                                       # no count, no Fabric call: the session's own Check
    rep = got["report"]
    assert rep["head"]["workspace"] == "demo" and rep["head"]["source"] == "demo_lh" and rep["head"]["schema"] == "dbo"
    assert got["card"]["sentences"][0] == "32 of your 34 links hold when I count the rows."
    assert got["file"] == "demo_lh_dbo_data_audit"
    assert banned_in(got["json"] + got["markdown"]) == []
