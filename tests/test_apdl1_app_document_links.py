"""Round APDL1 (21 December 2026): /app's Check shows the links between two systems' documents (rules D0 and D1,
fabric_backend/document_links.py) read-only, with a pointer to the Krusgraph item's Decide step in Fabric, where Accept
happens (the owner's decision: Accept only in Decide).

What must hold, on synthetic rows only (the multi-system demo, multi_system_demo.py, and worlds built here from its
own sqlite(data=...); company codes and numbers invented):
- the start tool's Check on a plan over several schemas counts the document links as the item's Check does
  (workload_api.count_document_links) and answers them as document_links.check_view; /app's view passes them on;
- every sentence is the engine's: document_links.line, evidence, company_lines, WORDING and WHERE (the item's Decide
  step shows the same, workload documentLinkWords.ts); per link the rule, the two documents, whether Accept is offered
  with the bridge in gold or the engine's reason, and the lines per company by rank, never a company code;
- nothing in /app can accept one: no link carries a button or an argument, and a tap on a link id at /app's Decide is
  not offered;
- one schema, and the sample shop, have no document links: nothing is drawn, not an empty box.

Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is independent.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

import apdl1_fake
from fabric_backend import cross_match as X
from fabric_backend import document_links as DL
from fabric_backend import guided_app, server, start_flow
from fabric_backend import multi_system_demo as demo

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
M3_LINK = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
ALL = "d365+ebs+m3+sfdc"
# CLAUDE.md of the round: no claim words in what the person reads
BANNED = ("faster", "speed", "saving", "proven", "verified", "integrated with", "works with", "seamless", "one-click",
          "partner", "certified", "official", " ga ", "the only", "self-learning", "stores nothing")


def _cards(s, ex) -> list[dict]:
    r = DL.count(X.dotted(s), ex)
    return DL.merge([DL.card(c) for c in r["candidates"]], [])


def _world(big: int, small_unique: int, small_shared: int) -> dict:
    """Made-up rows: company XQ1 holds `big` order numbers, company ZZ9 `small_unique` of its own and `small_shared` that
    XQ1 holds too (ambiguous); a Salesforce order points at each number. The codes must never reach the page."""
    refs = [f"{7000000 + i}" for i in range(1, big + small_unique + 1)]
    a, b = refs[:big], refs[big:]
    orders = [("XQ1", r) for r in a] + [("ZZ9", r) for r in b] + [("ZZ9", r) for r in a[:small_shared]]
    sf = {"Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber", "TotalAmount"], ["string"] * 4 + ["decimal(15,2)"],
                    [(f"8015g0000{i:09d}", "0015g0000aaaaaaaaa", f"{100 + i:08d}", r, Decimal("100.00"))
                     for i, r in enumerate(refs, 1)])}
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, [(co, no, "0000100100", "20260101") for co, no in orders])}
    return {"sfdc": sf, "m3": m3}


def _engine_sentences(cards: list[dict]) -> set[str]:
    out = {DL.WORDING, DL.WHERE}
    for m in cards:
        out |= {m["line"], *m.get("evidence", []), *((m.get("companies") or {}).get("lines") or [])}
    return out


# ------------------------------------------------------------------ the view, pure ------------------------------------

def test_check_view_on_the_demo_puts_the_one_link_to_accept_first_with_its_bridge():
    cards = _cards(*demo.sqlite())
    v = DL.check_view(cards)
    assert v["line"] == "Between documents: 1 link to accept, 5 findings."
    assert v["wording"] == DL.WORDING and v["where"] == DL.WHERE
    first = v["items"][0]
    assert first["id"] == M3_LINK and first["offer"] == "accept" and first["offer_words"] == "Accept is offered"
    assert first["rule"] == "D1" and first["rule_name"] == "reference field"
    assert first["documents"] == "Salesforce sfdc.Order.OrderReferenceNumber \u2192 Infor M3 m3.OOHEAD"
    assert first["bridge"] == "gold.link_sfdc_order_m3_order"
    assert first["said"].startswith("Accept builds the bridge link_sfdc_order_m3_order")
    assert [x["offer"] for x in v["items"][1:]] == ["finding"] * 5
    assert all("bridge" not in x and x["said"].startswith("Not offered:") for x in v["items"][1:])
    cos = first["companies"]
    assert cos["column"] == "CONO" and cos["rule_words"] == DL.COMPANY_RULE_WORDS
    assert [x["text"].split(":")[0] for x in cos["lines"]] == ["CONO company 1", "CONO company 2"]
    assert "holds." in cos["lines"][0]["text"] and "too few values to judge alone" in cos["lines"][1]["text"]
    assert not any(x["below"] for x in cos["lines"])


def test_every_sentence_of_the_view_is_the_engines():
    cards = _cards(*demo.sqlite())
    v = DL.check_view(cards)
    said = _engine_sentences(cards)
    for m in v["items"]:
        assert m["line"] in said
        assert m.get("said") is None or m["said"] in said
        assert all(x in said for x in m["counts"])
        assert all(x["text"] in said for x in (m.get("companies") or {}).get("lines", []))
        card = next(c for c in cards if c["id"] == m["id"])
        shown = {m["line"], m.get("said"), *m["counts"], *[x["text"] for x in (m.get("companies") or {}).get("lines", [])]}
        assert set(card["evidence"]) <= shown                         # nothing of the engine's evidence is left out


def test_a_company_below_the_bar_takes_accept_away_and_is_marked_by_rank_never_by_code():
    s, ex = demo.sqlite(data=_world(200, 8, 2))
    v = DL.check_view(_cards(s, ex))
    m = next(x for x in v["items"] if x["id"] == M3_LINK)
    assert m["offer"] == "finding" and "bridge" not in m
    assert m["said"].startswith("Not offered:") and "although the total holds" in m["said"] and "CONO company 2" in m["said"]
    assert [x["below"] for x in m["companies"]["lines"]] == [False, True]
    text = json.dumps(v)
    assert "XQ1" not in text and "ZZ9" not in text and "7000001" not in text      # no company code, no row value


def test_a_company_with_too_few_values_is_listed_and_does_not_decide():
    s, ex = demo.sqlite(data=_world(400, 4, 5))
    m = next(x for x in DL.check_view(_cards(s, ex))["items"] if x["id"] == M3_LINK)
    assert m["offer"] == "accept" and m["bridge"] == "gold.link_sfdc_order_m3_order"
    assert "too few values to judge alone" in m["companies"]["lines"][1]["text"]


def test_no_link_no_view():
    assert DL.check_view(None) is None and DL.check_view([]) is None
    assert DL.check_view([{"type": "match", "id": "m:1"}]) is None
    assert guided_app.document_links_view(None) is None
    assert guided_app.document_links_view({"items": []}) is None


def test_validate_plans_hint_is_the_same_where():
    s, ex = demo.sqlite()
    assert DL.answer(DL.count(X.dotted(s), ex), True)["hint"] == DL.WHERE
    assert "Decide step" in DL.WHERE and "Krusgraph item" in DL.WHERE


def test_the_words_hold_no_claim():
    s, ex = demo.sqlite()
    v = DL.check_view(_cards(s, ex))
    for text in (v["line"], v["wording"], v["where"], v["note"], *DL.OFFER_WORDS.values()):
        low = f" {text.lower()} "
        assert not [w for w in BANNED if w in low], text


# ------------------------------------------------------------------ the start tool and /app's view ---------------------

@pytest.fixture
def fake(monkeypatch):
    apdl1_fake.install(monkeypatch)
    monkeypatch.setattr(server, "_flow_who", lambda ctx: "apdl1-test")


def _check(schema: str) -> dict:
    return json.loads(server.start(workspace="demo", source="demo_lh", schema=schema, step="check"))


def test_start_check_on_several_schemas_answers_the_document_links(fake):
    out = _check(ALL)
    assert out["stage"] == "check"
    d = out["document_links"]
    assert d["line"] == "Between documents: 1 link to accept, 5 findings."
    assert d["items"][0]["id"] == M3_LINK and d["items"][0]["bridge"] == "gold.link_sfdc_order_m3_order"
    v = guided_app.view(out)
    assert v["document_links"]["items"][0]["documents"] == d["items"][0]["documents"]
    assert v["document_links"]["where"] == DL.WHERE


def test_nothing_in_the_view_can_accept(fake):
    v = guided_app.view(_check(ALL))
    docs = v["document_links"]
    for m in docs["items"]:
        assert set(m) <= {"id", "rule", "rule_name", "documents", "offer", "offer_words", "line", "bridge", "said",
                          "counts", "companies"}
    text = json.dumps(docs)
    assert "arguments" not in text and "options" not in text and "review" not in text
    sent = json.dumps([v.get("buttons"), v.get("choices")])
    assert "dlink:" not in sent                                        # no button sends a document link anywhere


def test_a_tap_on_a_document_link_at_decide_is_not_offered(fake):
    out = json.loads(server.start(workspace="demo", source="demo_lh", schema=ALL, step="decide"))
    from fabric_backend.guided_build import decide_action
    assert decide_action(out, M3_LINK, "accepted") is None
    assert "document_links" not in out                                 # Decide in /app says nothing of them either


def test_one_schema_has_no_document_links(fake):
    out = _check("sfdc")
    assert out["stage"] == "check" and "document_links" not in out
    assert "document_links" not in guided_app.view(out)


def test_the_sample_shop_has_no_document_links():
    out = json.loads(server.start(sample=True, step="check"))
    assert "document_links" not in out
    assert "document_links" not in guided_app.view(out)


def test_a_failed_count_leaves_the_check_as_it_was(fake, monkeypatch):
    from fabric_backend import workload_api as W

    def boom(*a, **k):
        raise RuntimeError("the endpoint went away")
    monkeypatch.setattr(W, "count_document_links", boom)
    out = _check(ALL)
    assert out["stage"] == "check" and "document_links" not in out and out.get("counts")


def test_below_the_bar_end_to_end(monkeypatch):
    apdl1_fake.install(monkeypatch, data=_world(200, 8, 2))
    monkeypatch.setattr(server, "_flow_who", lambda ctx: "apdl1-test")
    v = guided_app.view(_check("m3+sfdc"))
    m = next(x for x in v["document_links"]["items"] if x["id"] == M3_LINK)
    assert m["offer"] == "finding" and "bridge" not in m and m["companies"]["lines"][1]["below"]
    assert "XQ1" not in json.dumps(v) and "ZZ9" not in json.dumps(v)


# ------------------------------------------------------------------ the page's code ------------------------------------

def _fn(name: str) -> str:
    return JS.split(f"function {name}(", 1)[1].split("\n  }\n", 1)[0]


def test_the_page_draws_the_links_as_text_with_no_button():
    for name in ("docLink", "docLinks"):
        body = _fn(name)
        assert "'button'" not in body and "addEventListener" not in body and "run(" not in body
        assert "innerHTML" not in body
    assert "if (!d || !(d.items || []).length) return null;" in _fn("docLinks")      # nothing drawn without a link
    check = JS.split("} else if (v.stage === 'check') {", 1)[1].split("return;", 1)[0]
    assert "docLinks(v.document_links)" in check


def test_start_flow_check_reads_the_review_files_links():
    rv = {"items": [], "document_links": _cards(*demo.sqlite())}
    out = start_flow._check({"workspace": "w", "source": "s", "schema": ALL}, rv)
    assert out["document_links"]["items"][0]["id"] == M3_LINK
    assert "document_links" not in start_flow._check({"workspace": "w", "source": "s", "schema": "dbo"}, {"items": []})


def test_the_reasons_are_the_engines_words_not_new_ones():
    # the only words of this round's own on the page: the pointer's note and the fold's summary
    assert DL.APP_NOTE == "Shown read-only here: this chat accepts no document link."
    assert re.search(r"' more candidate' : ' more candidates'\) \+ ', not offered'", JS)
