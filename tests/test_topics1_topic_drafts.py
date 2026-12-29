"""TOPICS1 (29 December 2026): drafts of topics for a semantic model, from the plan and the counts. What may go wrong is
tested one by one: a name the model does not have, a question written as a fact, a value from a row, a personal column, a
link nobody counted, a text that changes from run to run, and a switch that changes something when it is off."""
import asyncio
import json
import re

import pytest
from skill_jobs_fake import WHERE, call, fabric

from fabric_backend import (demo, evidence, krusgraph_cli, mcp_server, model_compare, pages, privacy, sap_demo, seed, semantic_model,
                            server, shop_faults, tool_listing, topic_drafts as td)
from fabric_backend.infer import plan as make_plan
from fabric_backend.schema import Column, Schema, Table

SOURCES = ("shop", "shop, not counted", "sap", "sap, not counted", "faults")
TICK = re.compile(r"`([^`]+)`")


def parts(kind: str):
    """(plan, drafted model, counts, rows by table) of a synthetic source."""
    if kind == "faults":
        p, counts = make_plan(shop_faults.schema()), shop_faults.check()["validate"]
    else:
        s, ex = (seed.schema("shop"), demo._demo_db()) if kind.startswith("shop") else sap_demo.sqlite()
        p = make_plan(s)
        counts = None if "not counted" in kind else evidence.validate(p, ex, 60)
    return p, semantic_model.draft(p, demo.FLOW_INFO, "m", validation=counts), counts


@pytest.fixture(scope="module")
def drafted():
    out = {}
    for kind in SOURCES:
        p, model, counts = parts(kind)
        out[kind] = (p, model, counts, td.draft(p, model, counts))
    return out


def texts(a: dict) -> str:
    """Everything a person may paste: titles, summaries, keywords, bodies and instructions."""
    return "\n".join([*(x for t in a["topics"] for x in (t["title"], t["summary"], *t["keywords"], t["body"])), a["ai_instructions"]["text"]])


def topic(a: dict, id: str) -> dict:
    return next(t for t in a["topics"] if t["id"] == id)


# --- what a topic is ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", SOURCES)
def test_a_small_set_with_the_fields_microsoft_documents(drafted, kind):
    a = drafted[kind][3]
    assert 3 <= len(a["topics"]) <= 7 and len({t["id"] for t in a["topics"]}) == len(a["topics"])
    for t in a["topics"]:
        assert re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", t["id"]) and t["title"] and t["keywords"] and t["body"].startswith("## ")
        assert "\n" not in t["summary"] and t["summary"].startswith("Use ") and "Not for " in t["summary"]     # when, and when not
        assert t["title"].lower() not in t["summary"].lower() and " and " not in t["title"]                    # one subject
        said = [ln[2:] for ln in t["body"].splitlines() if ln.startswith("- ")]
        assert sorted(said) == sorted(x["says"] for x in t["sources"]) and len(said) <= td.MAX_LINES           # each line has its source
        assert all(x["source"] and x["state"] in (td.COUNTED, td.PLANNED, td.MODEL, td.CARD) for x in t["sources"])


@pytest.mark.parametrize("kind", SOURCES)
def test_every_name_is_in_the_drafted_model(drafted, kind):
    _, model, _, a = drafted[kind]
    got = model_compare.from_tmdl(model["parts"])["tables"]
    names = set(got) | {f"{t}[{c}]" for t, x in got.items() for c in x["columns"]} | {f"[{m}]" for x in got.values() for m in x["measures"]}
    found = TICK.findall(texts(a) + "".join(q["question"] for q in a["to_decide"]))
    assert len(found) > 10 and not set(found) - names


def test_a_line_with_an_invented_name_is_dropped(drafted):
    p, model, counts, _ = drafted["shop"]
    t = td._Topic(td._World(p, model, counts), "x", "x")
    assert not t.say("S", "Use `[Net margin]`.", "x", td.MODEL) and not t.say("S", "See `orders[margin]`.", "x", td.MODEL)
    assert not t.say("S", "See `invoices`.", "x", td.MODEL) and not t.say("S", "See `customers[name]`.", "x", td.MODEL)      # and a personal one
    t.ask("Is `orders[margin]` right?")
    assert t.say("S", "See `orders[order_id]`.", "x", td.MODEL) and len(t.lines) == 1 and not t.questions


# --- facts, questions, counts -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", SOURCES)
def test_a_question_is_never_a_line_of_a_topic(drafted, kind):
    a = drafted[kind][3]
    assert a["to_decide"] and all(q["question"].endswith("?") for q in a["to_decide"])
    for t in a["topics"]:
        assert "?" not in t["body"] and not set(t["to_decide"]) & {x["says"] for x in t["sources"]}
    pasted = texts(a).lower()
    for unknown in ("fiscal", "last year", "year-over-year", "previous period", "threshold", "target"):        # nothing the plan cannot know
        assert unknown not in pasted, unknown
    asked = " ".join(q["question"] for q in a["to_decide"])
    assert "compared with" in asked and "fiscal year" in asked


def test_what_nobody_counted_says_so_and_what_was_counted_does_not(drafted):
    a, b = drafted["shop, not counted"][3], drafted["shop"][3]
    assert a["counted"] is False and "validate=true" in a["count_first"] and b["counted"] is True and "count_first" not in b
    for t in a["topics"]:
        for x in t["sources"]:
            assert x["state"] != td.COUNTED
            if re.search(r"rule (R|K)\d", x["source"]) and x["state"] == td.PLANNED:
                assert "not been counted" in x["says"] or "not counted" in x["says"], x
    assert "not been counted" not in texts(b) and "not counted" not in texts(b)


def test_the_repeated_total_and_what_to_use_instead(drafted):
    t = topic(drafted["shop"][3], "totals-that-repeat-rows")
    line = t["sources"][0]
    assert "`products[list_price]`" in line["says"] and "`order_items`" in line["says"] and line["state"] == td.COUNTED
    assert "R1" in line["source"] and "16.75" in line["source"] and "134 of 134" in line["source"]             # the counts are in the source
    assert "16.75" not in t["body"] and "`[Order amount]`" in t["body"]
    a = drafted["sap"][3]
    once = [x for x in topic(a, "totals-that-repeat-rows")["sources"] if "at most 1 sap_lips row" in x["source"]]
    assert once and "did not show" in once[0]["says"] and "more than once" not in once[0]["says"]               # counted at most one: no claim


def test_a_key_that_is_not_unique_and_a_link_that_fails(drafted):
    a = drafted["faults"][3]
    grain = topic(a, "what-one-row-means")["body"]
    assert "`customers[customer_id]` is not unique" in grain and "One row of `customers`" not in grain
    open_ = topic(a, "fields-not-agreed")["body"]
    assert "No row of `newsletter_signups` finds its row in `customers`" in open_ and "Some rows of `order_items`" in open_


def test_sap_currency_status_dates_and_the_packs_own_words(drafted):
    a = drafted["sap"][3]
    assert {t["id"] for t in a["topics"]} >= {"currency-or-unit-of-a-total", "rows-a-total-includes", "which-date-to-use"}
    assert "`sap_vbak[WAERK]` next to `[Total NETWR (sap_vbak)]`" in topic(a, "currency-or-unit-of-a-total")["body"]
    status = topic(a, "rows-a-total-includes")
    assert "`sap_vbak[AUART]`" in status["body"] and any(x["state"] == td.CARD and "VBAK" in x["source"] for x in status["sources"])
    assert any("`sap_vbak[AUART]`" in q for q in status["to_decide"])
    assert "calendar" in topic(a, "which-date-to-use")["body"]
    assert "currency column for" not in texts(a) and "currency-or-unit-of-a-total" not in {t["id"] for t in drafted["shop"][3]["topics"]}


def test_a_flat_table_names_the_amount_and_not_its_header():
    p, _, counts = parts("faults")
    model = semantic_model.draft(p, demo.FLOW_INFO, "m", validation=counts)
    name = next(iter(model_compare.from_tmdl(model["parts"])["tables"]["orders"]["measures"]))
    w = td._World(p, model, counts)
    w.measures[name] = "SUMX(VALUES('orders'[order_id]), CALCULATE(MAX('orders'[order_amount])))"
    assert td._summed(w, name) == ("orders", "order_amount")
    w.measures[name] = "DIVIDE([A], [B])"
    assert td._summed(w, name) is None                                            # a form nobody read is not explained


def test_a_model_without_measures_or_links_gives_no_empty_topic():
    s = Schema({"notes": Table("notes", [Column("note_id", "int"), Column("body", "nvarchar")])}, "dbo")
    p = make_plan(s)
    a = td.draft(p, semantic_model.draft(p, demo.FLOW_INFO, "m"))
    assert all(t["body"].strip() for t in a["topics"]) and "totals-that-repeat-rows" not in {t["id"] for t in a["topics"]}
    assert a["ai_instructions"]["text"]


def test_a_salesforce_link_is_not_called_an_sap_link():
    from fabric_backend import multi_system_demo
    s, _ = multi_system_demo.sqlite()
    p = make_plan(s)
    a = td.draft(p, semantic_model.draft(p, demo.FLOW_INFO, "m"))
    said = [x["source"] for t in a["topics"] for x in t["sources"] if "sfdc." in x["source"]]
    assert said and not [x for x in said if "SAP" in x] and any("alesforce pack" in x for x in said)


# --- people, values, repeatability --------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", SOURCES)
def test_no_personal_column_and_no_value_from_a_row(drafted, kind):
    p, _, _, a = drafted[kind]
    left = set(a["personal_data"]["left_out"])
    flagged = {(t, c) for t, c in privacy.personal_columns(p.schema)}
    assert left and left == {f"{t}.{c}" for t, c in flagged}
    pasted = texts(a) + " ".join(q["question"] for q in a["to_decide"])
    for t, c in flagged:
        assert f"{t}[{c}]" not in pasted
    values = ({str(v) for rows in demo.rows().values() for r in rows for v in r if isinstance(v, str)} if not kind.startswith("sap") else
              {str(v) for t in p.schema for r in sap_demo.sqlite()[1](f"SELECT * FROM [{p.schema.schema}].[{t.name}]") for v in dict(r).values()
               if isinstance(v, str)})
    everything = json.dumps({k: v for k, v in a.items() if k in ("topics", "to_decide", "ai_instructions")}, ensure_ascii=False)
    words = set(re.findall(r"\w+", everything))
    names = {n.lower() for t in p.schema for n in (t.name, *t.column_names)}
    hits = {v for v in values if len(v) >= 4 and v.lower() not in names and (v in everything if " " in v else v in words)}
    assert len(values) > 20 and not hits


@pytest.mark.parametrize("kind", ["shop", "sap"])
def test_the_same_input_gives_the_same_text(drafted, kind):
    again = parts(kind)
    assert json.dumps(td.draft(*again)) == json.dumps(drafted[kind][3])


def test_the_split_the_warning_and_the_prompt(drafted):
    a = drafted["shop"][3]
    assert "every question" in a["split"]
    every = a["ai_instructions"]["text"]
    assert "measures for totals" in every and "ask before you answer" in every and "Never add amounts" not in every   # the shop has no currency
    assert "Never add amounts" in drafted["sap"][3]["ai_instructions"]["text"]
    warned = " ".join(a["before_you_save"])
    assert "Contributor" in warned and "Row-level" in warned and "do not give report readers that role" in warned
    assert "context-authoring skill" in a["prompt_to_paste"] and "only after I approve" in a["prompt_to_paste"]
    assert "writes nothing" in a["status"] and "preview" in a["status"]
    assert all(u.startswith("https://learn.microsoft.com/en-us/") or u.startswith("https://github.com/microsoft/") for u in a["microsoft"]["pages"].values())
    md = td.markdown(a)
    assert all(q["question"] in md for q in a["to_decide"]) and all(t["title"] in md for t in a["topics"]) and "Not part of any topic" in md


# --- the switch, the server, the command line, the page -----------------------------------------------------------------

def _tool(tools, name="semantic_model_draft"):
    return next((t for t in tools if t.name == name), None)


def _props(t) -> dict:
    return (getattr(t, "inputSchema", None) or getattr(t, "input_schema", None))["properties"]


def test_off_nothing_is_listed_and_the_answer_is_the_same(monkeypatch):
    monkeypatch.delenv(td.SWITCH, raising=False)
    assert tool_listing.default_names() == tool_listing.default_names({}) and "semantic_model_draft" not in tool_listing.DEFAULT
    monkeypatch.setenv(tool_listing.ADVANCED, "1")
    assert "topics" not in _props(_tool(asyncio.run(server.mcp.list_tools())))
    assert "topics" not in _props(_tool(asyncio.run(mcp_server.mcp.list_tools())))
    with fabric("shop") as f:
        plain = server.semantic_model_draft(**WHERE["shop"])
        assert server.semantic_model_draft(topics=True, **WHERE["shop"]) == plain and not f.writes()
    with pytest.raises(SystemExit):
        krusgraph_cli.main(["topics", "--sample", "shop"])


def test_on_the_tool_is_listed_with_its_option_and_drafts(monkeypatch):
    monkeypatch.delenv(tool_listing.ADVANCED, raising=False)
    monkeypatch.setenv(td.SWITCH, "1")
    listed = asyncio.run(server.mcp.list_tools())
    assert "topics" in _props(_tool(listed)) and tool_listing.default_names()[-1] == "semantic_model_draft"
    assert "topics" in _props(_tool(asyncio.run(mcp_server.mcp.list_tools())))
    with fabric("shop") as f:
        plain = json.loads(server.semantic_model_draft(**WHERE["shop"]))
        a = call("semantic_model_draft", topics=True, validate=True, **WHERE["shop"])
        assert "parts" in plain and "topics" not in plain and "parts" not in a and not f.writes()
        ids = [t["id"] for t in a["topics"]]
        assert ids == [t["id"] for t in td.shop()["topics"]] and a["counted"] is True
        one = call("semantic_model_draft", topics=True, tables=["orders", "customers"], **WHERE["shop"])
        assert "products" not in texts(one) and "order_items" not in texts(one) and one["counted"] is False


def test_with_the_switch_on_the_read_only_listing_is_under_its_ceiling(monkeypatch):
    monkeypatch.setenv(td.SWITCH, "1")
    monkeypatch.setenv(tool_listing.ADVANCED, "1")
    ro = [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in asyncio.run(server.mcp.list_tools())
          if (t.annotations.model_dump(by_alias=True) or {}).get("readOnlyHint")]
    assert len(ro) > 20 and len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False)) <= 86_250


def test_the_command_prints_the_file(monkeypatch, capsys):
    monkeypatch.setenv(td.SWITCH, "1")
    assert krusgraph_cli.main(["topics", "--sample", "shop", "--human"]) == 0
    assert capsys.readouterr().out.rstrip() == td.markdown(td.shop()).rstrip()
    assert krusgraph_cli.main(["topics", "--sample", "shop", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["result"]["topics"]) == 5


def test_the_docs_page_shows_what_the_generator_writes():
    page = next(p for p in pages.docs_pages() if p["title"] == "Check the model before you ask Copilot")
    assert page["path"] == "/docs/explore-and-check/check-the-model-before-you-ask-copilot" and page["group"] == "Check"
    t = topic(td.shop(), td.EXAMPLE)
    assert re.sub(r"^## (.*)$", r"**\1**", t["body"], flags=re.M).rstrip() in page["md"] and t["summary"] in page["md"] and all(x["source"] in page["md"] for x in t["sources"])
    assert td.shop()["ai_instructions"]["text"].rstrip() in page["md"] and "{{" not in page["md"]
    assert "**preview**" in page["md"] and "Contributor" in page["md"] and "off by default" in page["md"]
    assert page["md"].count("read 29 December 2026") + page["md"].count("read\n29 December 2026") == 3
