"""SKILLS1 (28 December 2026): the thirteen job skills in plugin/krusgraph/skills, for the person who builds reports.

Three things are tested. The skill files: only tools and arguments the server has, a way to go on when a tool is not
listed, the shared rules. The tool sequences: each skill's calls run on the synthetic demos (skill_jobs_fake.py, no
network) against an answer key worked out by hand from the demo rows. And the sentence set in
tests/data/skill_triggers.json, in form only: which skill a model picks was judged by reading and is not measured here."""
import json
import re

import pytest
import requests
from skill_jobs_fake import WHERE, call, fabric
from test_plugin import PLUGIN, ROOT, frontmatter

from fabric_backend import errors, multi_schema, server, tool_listing

JOBS = ("wrong-total", "connect-tables", "what-can-i-answer", "review-power-bi-model", "suggest-data-products",
        "prepare-data-meeting", "prepare-report-tables", "explain-model", "what-changed", "match-customers",
        "handover-documentation", "check-before-create", "ready-for-copilot")
OLDER = {"fabric-graph-backend", "krusgraph-data-architecture"}
RULES = PLUGIN / "reference" / "ground-rules.md"
SHOP, SAP, MULTI = WHERE["shop"], WHERE["sap"], WHERE["multi"]


def text(name: str) -> str:
    return (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def section(name: str, title: str) -> str:
    return text(name).split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]


def registered() -> dict[str, set[str]]:
    """Every tool the server can register, with its arguments; match_records is registered only with its switch on."""
    import inspect
    tools = {t.name: set(t.parameters["properties"]) for t in server.mcp._tool_manager.list_tools()}
    tools.setdefault("match_records", set(inspect.signature(server.match_records).parameters))
    return tools


def calls(md: str) -> list[tuple[str, list[str]]]:
    """(tool, argument names) of every `tool(a, b=1)` in a Markdown text; line breaks inside a call are allowed."""
    out = []
    for name, inner in re.findall(r"`([a-z][a-z_]+)\(([^`]*)\)`", md):
        args = re.sub(r"\[[^\]]*\]", "[]", re.sub(r'"[^"]*"', '""', inner))
        out.append((name, [a.split("=")[0].strip() for a in args.split(",") if a.strip()]))
    return out


# --- the files --------------------------------------------------------------------------------------------------------

def test_the_plugin_has_the_thirteen_jobs_and_the_two_older_skills():
    assert {p.parent.name for p in (PLUGIN / "skills").glob("*/SKILL.md")} == set(JOBS) | OLDER


@pytest.mark.parametrize("name", JOBS)
def test_frontmatter_is_what_every_claude_surface_accepts(name):
    fm = frontmatter(PLUGIN / "skills" / name / "SKILL.md")
    assert set(fm) == {"name", "description"} and fm["name"] == name and len(name) <= 64
    d = fm["description"]
    assert len(d) <= 1024 and "Use when" in d or "Use right before" in d
    assert "Not for" in d and "<" not in d and ": " not in d                     # its border to the others; plain YAML
    assert "Fabric" in d or "Power BI" in d                                     # never general SQL or data help
    assert len(re.findall(r'"[^"]+"', d)) >= 5 and re.search("[åäö]", d)        # what people say, Swedish and German too
    assert len(text(name).splitlines()) < 100


def test_no_two_descriptions_share_an_example_sentence():
    seen = {}
    for name in JOBS:
        for phrase in re.findall(r'"([^"]+)"', frontmatter(PLUGIN / "skills" / name / "SKILL.md")["description"]):
            assert seen.setdefault(phrase.lower(), name) == name, phrase


def test_every_job_carries_the_same_ground_rules_and_the_shared_file_exists():
    blocks = {section(n, "Ground rules") for n in JOBS}
    assert len(blocks) == 1
    block = blocks.pop()
    assert "${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md" in block and RULES.is_file()
    for words in ("Read only", "own sign-in", "before a dry run", "names the item", "row values only when the user asks", "was not counted",
                  "one next step"):
        assert words in block.replace("\n  ", " "), words
    for name in JOBS:
        for title in ("Steps", "If a tool is not in your list", "Stop and ask", "The answer", "Try it without Fabric"):
            assert section(name, title).strip(), (name, title)


def test_skills_name_only_tools_and_arguments_that_exist():
    tools = registered()
    for label, md in [(n, text(n)) for n in JOBS] + [("ground-rules", RULES.read_text(encoding="utf-8"))]:
        found = calls(md)
        assert found, label
        for tool, args in found:
            assert tool in tools, (label, tool)
            for a in args:
                if re.fullmatch(r"[a-z_]+", a):
                    assert a in tools[tool], (label, tool, a)
                else:
                    raise AssertionError((label, tool, a))
        # a bare `name` that reads like a tool is one, or a field of an answer
        verbs = r"(?:create|list|suggest|compare|validate|review|verify|describe|query|publish|match|analyze)_[a-z_]+|[a-z_]+_(?:draft|path|drift|schema|dictionary)"
        for bare in re.findall(rf"`({verbs})`", md):
            assert bare in tools, (label, bare)


def test_a_name_that_does_not_exist_is_caught():
    assert calls("`plan_backend(workspace, sauce)`") == [("plan_backend", ["workspace", "sauce"])]
    assert "sauce" not in registered()["plan_backend"] and "plan_backends" not in registered()


@pytest.mark.parametrize("name", JOBS)
def test_a_tool_that_may_be_missing_has_a_way_on(name):
    """tools/list shows only the default tools unless the operator lists more, and the read-only address has no
    creating tool: the skill says what it does without each of them."""
    used = {t for t, _ in calls(text(name))} - {"start"}
    without = section(name, "If a tool is not in your list")
    for tool in used - set(tool_listing.DEFAULT):
        assert f"Without `{tool}`" in without, (name, tool)
    if any(t.startswith("create_") for t in used):
        assert "Without the creating tools (the read-only address" in without
    if "publish_catalog" in used:
        assert "Without `publish_catalog`" in without


def test_creating_calls_wait_for_a_yes_that_names_the_item():
    for name in JOBS:
        md = text(name)
        assert "dry_run=false" not in section(name, "Steps") or "After a yes" in section(name, "Steps"), name
        for tool, args in calls(md):
            assert "dry_run" not in args and "confirm" not in args, (name, tool)      # the calls as written create nothing
    for name in ("prepare-report-tables", "check-before-create", "suggest-data-products"):
        assert "yes" in section(name, "Stop and ask").lower() and "name" in section(name, "Stop and ask")


def test_the_error_table_names_kinds_the_server_answers():
    rules = RULES.read_text(encoding="utf-8")
    table = [ln.split("|")[1] for ln in rules.splitlines() if ln.startswith("| `")]
    kinds = {k for cell in table for k in re.findall(r"`([a-z_]+)`", cell)}
    assert {"capacity", "sign_in", "consent", "no_access", "mfa", "timeout", "not_available_here"} <= kinds
    source = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "fabric_backend").glob("*.py"))
    for k in kinds:
        assert k in errors.HINTS or f'"{k}"' in source, k


# --- the sequences, with an answer key worked by hand from the demo rows ----------------------------------------------

def test_wrong_total():
    sql = "SELECT p.name, SUM(p.list_price) FROM shop.order_items oi JOIN shop.products p ON p.product_id = oi.product_id GROUP BY p.name"
    with fabric("shop") as f:
        v = call("validate_plan", tables=["order_items", "products"], query=sql, **SHOP)
        level = v["attention"]["amount_levels"][0]
        assert (level["header"], level["line"], level["amount_columns"]) == ("products", "order_items", ["list_price"])
        assert level["rows_per_header"]["avg_lines"] == 134 / 8 and "per products" in level["do_instead"]        # 134 lines, 8 products
        assert v["query_check"]["fan_out"][0]["aggregate"] == "SUM(p.list_price)"
        q = call("answer_query_draft", question="Total quantity per product", tables=["order_items", "products"], **SHOP)
        assert q["runs"].startswith("nothing") and "SUM(t0.[quantity])" in q["tsql"]
        assert not f.writes()
    with fabric("sap") as f:
        v = call("validate_plan", **SAP)
        fails = {(a["header"], a["line"]): a["rows_per_header"]["avg_lines"] for a in v["attention"]["amount_levels"]}
        assert fails[("sap_vbrk", "sap_vbrp")] == 2 and len(fails) == 3           # every invoice has exactly two items


def test_connect_tables():
    with fabric("shop") as f:
        p = call("plan_backend", **SHOP)
        assert len(p["relationships"]) == 6 and p["keyless"] == ["audit_log"]
        assert [(x["source_cols"], x["target"]) for x in p["proposed"]] == [(["ship_to_id"], "addresses")]     # a question, not a link
        v = call("validate_plan", tables=["orders", "customers"], **SHOP)
        assert v["totals"]["relationships"]["failed"] == 0
        j = call("join_path", start="customers", end="categories", **SHOP)
        assert j["paths"][0]["tables"] == ["customers", "orders", "order_items", "products", "categories"]
        r = call("review_plan", validate=True, **SHOP)
        assert "attention" in r and "ambiguous" in p
        c = call("suggest_relationships", **SHOP)["candidates"][0]
        assert (c["source_cols"], c["target"]) == (["ship_to_id"], "addresses")
        assert (c["evidence"]["matched"], c["evidence"]["rows_with_value"]) == (60, 60)
        assert not f.writes()


def test_what_can_i_answer():
    s = call("requirements_draft", requirements="Order value per customer\nMargin per product", sample=True)
    assert [r["state"] for r in s["requirements"]] == ["answerable", "missing"]
    with fabric("shop") as f:
        r = call("requirements_draft", requirements="Quantity per product\nSum of quantity per product", **SHOP)["requirements"]
        assert [x["understood"] for x in r] == ["sum of order_items.quantity by products"] * 2      # what step 2 reads back
        assert all("SUM(" in x["query"] for x in r)
        line = call("validate_plan", **SHOP)["data_products"]["processes"][0]
        assert line["can_answer"] and line["missing"] and not f.writes()
    with fabric("sap"):
        a = call("analysis_plan", **SAP)
        assert len(a["recommendations"]) == 10 and all(x["missing"] for x in a["recommendations"] if x["readiness"] == "missing")


def test_review_power_bi_model():
    tmdl = {"model.tmdl": (PLUGIN / "skills/review-power-bi-model/sample/model.tmdl").read_text(encoding="utf-8")}
    with fabric("shop") as f:
        c = call("compare_semantic_model", tmdl=tmdl, check_data=True, **SHOP)
        assert [(x["from"], x["to"]) for x in c["contradicted"]] == [("products.category_id", "Customer.customer_id")]
        assert "products.category_id -> categories.id" in [m["plan"] for m in c["missing_in_model"]]
        assert [s["column"] for s in c["summarization"]] == ["orders.ship_to_id"]
        assert [m["measure"] for m in c["measures"]["questionable"]] == ["orders[Total order id]"]
        for field in ("cardinality_differences", "direction_differences", "active_differences", "not_in_plan"):
            assert field in c and field in text("review-power-bi-model")
        assert not f.writes()
    # by reading, on the sample: the plan's link that the model has at another table
    links = call("start", sample=True, step="check")["found"]["links"]
    assert "products.category_id → categories (R1)" in links
    assert re.search(r"fromColumn: products\.category_id\n\ttoColumn: Customer\.customer_id", tmdl["model.tmdl"])


def test_suggest_data_products():
    with fabric("shop") as f:
        assert {"present", "partial", "missing", "can_answer"} <= set(call("validate_plan", **SHOP)["data_products"]["processes"][0])
        d = call("domain_draft", check_rows=True, **SHOP)
        assert {x["name"] for x in d["domains"]} == {"customers", "products"} and d["contracts"] and "interfaces" in d
        p = call("publish_catalog", **SHOP)
        assert [x["name"] for x in p["products"]] == ["customers", "products"] and p["products"][0]["owner"] == "not chosen yet"
        assert not f.writes()                                                    # a dry run
    assert call("start", sample=True, step="check")["found"]["data_products"][0].startswith("Order to cash: 3 of 7 products present")


@pytest.mark.parametrize("on", [False, True])
def test_suggest_data_products_with_the_operators_suggestions_off_and_on(on, monkeypatch):
    """DPROD1's switch: off, the answer has no suggestions and the skill groups by process; on, it uses their fields."""
    from fabric_backend import product_suggestions
    monkeypatch.delenv(product_suggestions.SWITCH, raising=False)
    if on:
        monkeypatch.setenv(product_suggestions.SWITCH, "1")
    md = text("suggest-data-products")
    with fabric("sap") as f:
        dp = call("validate_plan", **SAP)["data_products"]
        assert ("suggestions" in dp) is on and dp["processes"]
        assert ("product_suggestions" in call("domain_draft", check_rows=True, **SAP)) is on and not f.writes()
    if on:
        by = {p["product"]: p for p in dp["suggestions"]["products"]}
        assert by["product"]["state"] == "can be built now" and by["quote"]["state"] == "can be built with a gap"
        assert "1 of 6 rows" in by["quote"]["gaps"][0] and by["quote"]["to_confirm"]     # one order line without its order
        for p in by.values():
            assert f'"{p["state"]}"' in " ".join(md.split()) and p["next"]["tool"] in registered()
        for field in ("state", "gaps", "answers", "traps", "to_confirm", "next", "not_from_these_tables"):
            assert f"`{field}`" in md and (field == "not_from_these_tables" or any(field in p for p in by.values())), field
        assert "not_from_these_tables" in dp["suggestions"]


def test_prepare_data_meeting():
    with fabric("sap") as f:
        r = call("review_plan", validate=True, **SAP)
        assert any("sap_vbap" in a and "point at nothing" in a for a in r["attention"])          # one order line without its order
        assert "open_questions" in r["review"] and not f.writes()
    d = call("start", sample=True, step="decide")["found"]["decisions"][0]
    assert "ship_to_id" in d["question"] and d["count"] == "60 of 60 found (100%)."


def test_prepare_report_tables():
    with fabric("shop") as f:
        assert call("validate_plan", fixes=True, **SHOP)["totals"]["keys"] == {"checked": 6, "passed": 6, "failed": 0}
        pipe = call("create_pipeline", name="shop_pipeline", **SHOP)
        model = call("create_semantic_model", name="shop_model", preview=True, **SHOP)
        assert pipe["dry_run"] is True and model["dry_run"] is True and model["summary"]["tables"] == 7
        assert call("create_report", workspace="demo", model="shop_model", name="shop_report")["kind"] == "not_found"   # needs the model first
        assert call("verify_build", items={"semantic_model": "shop_model"}, **SHOP)
        assert not f.writes()
    built = call("start", sample=True, step="dry_run")["found"]["would_build"]
    assert {"create_pipeline", "create_semantic_model", "create_report"} <= {b["tool"] for b in built}


def test_explain_model():
    with fabric("shop") as f:
        a = call("analyze_schema", **SHOP)
        assert a["roles"]["order_items"]["role"] == "fact" and a["roles"]["customers"]["role"] == "dimension"
        assert a["centrality"]["top"][0]["table"] == "customers" and a["areas"]
        assert call("plan_backend", **SHOP)["mermaid"].startswith("erDiagram") and not f.writes()


def test_what_changed():
    last = json.loads((PLUGIN / "skills/what-changed/sample/last-time.json").read_text(encoding="utf-8"))
    with fabric("shop") as f:
        r = call("review_plan", previous=last, validate=True, **SHOP)
        ch = r["review"]["since_previous"]["changes"]
        assert ch["tables_added"] == ["audit_log"] and ch["tables_removed"] == []
        assert [(c["table"], c["column"]) for c in ch["columns_added"]] == [("addresses", "customer_id")]
        assert {x["source"] for x in ch["relationships_added"]} >= {"addresses", "audit_log"}
        assert r["review"]["since_previous"]["decisions_no_longer_in_plan"] == []
        first = call("review_plan", validate=True, **SHOP)
        assert first["file_name"].startswith("krusgraph-review.") and first["review"]["format"] == "krusgraph-review"
        again = call("review_plan", previous=first["review"], validate=True, **SHOP)
        assert again["review"]["since_previous"]["changes"]["changed"] is False
        assert call("plan_drift", api="shop_api", **SHOP)["kind"] == "not_found" and not f.writes()
    # by reading, on the sample: two links more than last time, both from what is new
    now = call("start", sample=True, step="check")["found"]["links"]
    then = [i for i in last["items"] if i["id"].startswith("rel:")]
    assert len(now) - len(then) == 2 and "audit_log" not in last["snapshot"]["tables"]


def test_match_customers():
    m = call("match_records", sample=True)
    assert m["counts"]["summary"].startswith("Customer keys in CRM, ERP and MDM") and "8 in all 3" in m["counts"]["summary"]
    stored = (PLUGIN / "skills/match-customers/sample/answer.md").read_text(encoding="utf-8")
    assert m["counts"]["summary"] in stored and all(p["sentence"] in stored for p in m["counts"]["pairs"])
    for p in m["counts"]["pairs"]:
        assert not any(v in stored for v in p["examples"]["matched"])             # the stored answer has no key from a row
    with fabric("multi") as f:                                                    # without the tool
        v = call("validate_plan", **MULTI)
        assert v["totals"]["keys"]["failed"] == 0
        assert v["document_links"]["candidates"][0]["from"] == "sfdc.Opportunity.M3_Order_No__c" and not f.writes()


def test_handover_documentation():
    with fabric("shop") as f:
        d = call("data_dictionary", validate=True, **SHOP)
        assert d["path"].endswith(".md") and "audit_log" in d["markdown"] and "134" in d["markdown"]
        r = call("review_plan", validate=True, **SHOP)
        assert r["file_name"] and r["report_file_name"] and r["report"].startswith("# Review of")
        assert set(r["review"]["snapshot"]["tables"]["categories"]["columns"]) == {"id", "name"}
        y = call("dbt_schema", source_name="shop", **SHOP)
        assert "relationships" in y["yaml"] and not f.writes()


def test_check_before_create():
    with fabric("sap") as f:                                                      # not yet: a link in the plan fails
        v = call("validate_plan", **SAP)
        assert v["totals"]["relationships"]["failed"] == 1 and v["attention"]
        assert call("create_semantic_model", name="sap_model", **SAP)["dry_run"] is True
        assert not f.writes()
    with fabric("shop") as f:
        assert call("validate_plan", **SHOP)["totals"]["relationships"]["failed"] == 0
        assert call("review_plan", **SHOP)["review"]["open_questions"]
        assert call("create_backend", name="shop_api", **SHOP)["dry_run"] is True and not f.writes()
    assert len(call("start", sample=True, step="dry_run")["found"]["would_build"]) == 6


def test_ready_for_copilot(monkeypatch):
    """TOPICS1: with the operator's switch the drafts come with their questions; without it the answer has no topics, as the
    skill says. The stored sample is what the generator writes for the shop."""
    from fabric_backend import topic_drafts
    ask = {"validate": True, "topics": True, **SHOP}
    with fabric("shop") as f:
        assert call("validate_plan", **SHOP)["totals"]["relationships"]["failed"] == 0
        assert call("app_readiness", workspace="demo", semantic_model="shop_model")["kind"] == "not_found"      # no model yet
        monkeypatch.delenv(topic_drafts.SWITCH, raising=False)
        assert "topics" not in call("semantic_model_draft", **ask)
        monkeypatch.setenv(topic_drafts.SWITCH, "1")
        a = call("semantic_model_draft", **ask)
        assert len(a["topics"]) == 5 and len(a["to_decide"]) == 9 and a["counted"] is True and not f.writes()
        assert all(x["state"] for t in a["topics"] for x in t["sources"])
    md = text("ready-for-copilot")
    for field in ("topics", "ai_instructions", "to_decide", "prompt_to_paste", "before_you_save"):
        assert field in a and f"`{field}`" in md, field
    stored = (PLUGIN / "skills/ready-for-copilot/sample/topics.md").read_text(encoding="utf-8")
    assert stored.rstrip() == topic_drafts.markdown(topic_drafts.shop()).rstrip()


@pytest.mark.parametrize("tool,extra", [("validate_plan", {}), ("review_plan", {"validate": True}), ("plan_backend", {})])
def test_a_paused_capacity_is_said_and_nothing_is_counted(tool, extra):
    def paused(execute, name):
        answer = requests.models.Response()
        answer.status_code = 403
        answer._content = b'{"errorCode": "CapacityNotActive", "message": "Capacity is not active"}'
        raise requests.exceptions.HTTPError(response=answer)
    with fabric("shop", read_schema=paused) as f:
        a = call(tool, **SHOP, **extra)
        assert a["kind"] == "capacity" and a["fixes"] and "summary" not in a and not f.writes()


def test_the_demo_leaves_the_server_as_it_was():
    def seams():
        return (server._fabric.PLATFORM.read_schema, server._execute_factory, server.R5_MAX_QUERIES, server._workspace_id,
                multi_schema.read, requests.get, requests.post)
    before = seams()
    for kind in ("shop", "sap", "multi"):
        with fabric(kind):
            assert seams() != before
        assert seams() == before, kind


def test_when_no_check_could_be_counted_the_answer_says_so():
    def refuse(sql, *a, **k):
        raise RuntimeError("the counting query failed")
    with fabric("shop", execute=refuse):
        v = call("validate_plan", **SHOP)
        assert "6 not counted" in v["summary"] and v["coverage"]["links"]["counted"] == 0
        assert "not counted" in " ".join(call("review_plan", validate=True, **SHOP)["attention"])


# --- the docs page and the sentences ----------------------------------------------------------------------------------

def test_the_docs_page_lists_every_job_and_its_example_is_the_engines_answer():
    from fabric_backend import pages
    page = next(p for p in pages.docs_pages() if p["path"] == "/docs/get-started/work-in-claude")
    rows = [ln for ln in page["md"].splitlines() if ln.startswith('| *"')]
    readme = (PLUGIN / "README.md").read_text(encoding="utf-8")
    assert len(rows) == len(JOBS) and all(f"| `{n}` |" in readme for n in JOBS)
    assert call("start", sample=True, step="check")["found"]["doubled"][0].replace("\u202f", " ") in page["md"]
    start = next(p for p in pages.docs_pages() if p["path"] == "/docs/get-started")
    assert "/docs/get-started/work-in-claude" in start["md"]


def test_the_sentence_set_covers_every_skill_and_says_how_it_was_judged():
    data = json.loads((ROOT / "tests/data/skill_triggers.json").read_text(encoding="utf-8"))
    rows = data["sentences"]
    none = [r for r in rows if r["skill"] is None]
    assert len(rows) >= 60 and len(none) >= 15 and all(r["why"] for r in none)
    assert len({r["id"] for r in rows}) == len({r["say"] for r in rows}) == len(rows)
    for name in JOBS:
        langs = {r["lang"] for r in rows if r["skill"] == name}
        assert langs == {"en", "sv", "de"}, name
    assert {r["skill"] for r in rows if r["skill"]} == set(JOBS) | OLDER
    assert "By reading" in data["how_judged"] and "not what was measured" in data["how_judged"]
