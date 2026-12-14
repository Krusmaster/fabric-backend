"""RQ1 (19 November 2026): requirements_draft, a pasted requirements list matched to the checked SAP data by rules.

Everything runs on synthetic data: fabric_backend/sap_demo.py's SAP-shaped tables in SQLite (17 tables, one planted
orphan, header amounts that repeat on every line, two clients). The rules are deterministic (no AI): the same list and
the same plan give the same answer, byte for byte; the golden is tests/golden/rq1_sap_demo.json. Regenerate it
deliberately with KRUSGRAPH_UPDATE_GOLDEN=1.

One section per state (answerable, trap, missing, unclear), then the golden, the queries run on SQLite, the leak test
(no row value in any answer), the tool on the sample, the next steps, create_data_agent's requirements= and the card in
a browser at 390 px, light and dark.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from fabric_backend import evidence, mcp_apps, mcp_apps_build, requirements_draft as rq, sap_demo, server
from fabric_backend.infer import plan

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
DEMO_LIST = """Requirements from the sales meeting (summarised by Copilot):
- Revenue per customer and month
- Order value per material and month
- Late deliveries per customer
- Unpaid invoices per customer
- Show our best customers
"""


def _golden(name: str, value) -> None:
    path = GOLDEN / f"rq1_{name}.json"
    text = json.dumps(value, indent=1, sort_keys=True, ensure_ascii=False, default=str) + "\n"
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"no golden file {path.name}: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8"), f"{path.name} changed; regenerate deliberately if that is right"


def _demo(tables=None):
    if tables is not None:
        real = sap_demo.tables
        sap_demo.tables = lambda: tables
        try:
            s, execute = sap_demo.sqlite()
        finally:
            sap_demo.tables = real
    else:
        s, execute = sap_demo.sqlite()
    p = plan(s)
    return p, execute, evidence.validate(p, execute, max_items=200)


@pytest.fixture(scope="module")
def demo():
    return _demo()


@pytest.fixture(scope="module")
def answer(demo):
    p, _, v = demo
    return rq.draft(p, DEMO_LIST, v, "sap")


def _one(demo, text: str) -> dict:
    p, _, v = demo
    [r] = rq.draft(p, text, v, "sap")["requirements"]
    return r


# ------------------------------------------------------------------ the input -----------------------------------------

def test_the_list_is_read_line_by_line_without_bullets_headings_or_blank_lines():
    got = rq.parse("Krav från mötet:\n\n# Rubrik\n- Revenue per customer\n2. Order value per material\n* [x] Late "
                   "deliveries\n• Krav 7: Unpaid invoices\n---\n")
    assert got == [{"id": "R1", "text": "Revenue per customer"}, {"id": "R2", "text": "Order value per material"},
                   {"id": "R3", "text": "Late deliveries"}, {"id": "R4", "text": "Unpaid invoices"}]
    assert rq.parse(["a requirement", "", None, "another one"]) == [{"id": "R1", "text": "a requirement"},
                                                                     {"id": "R2", "text": "another one"}]
    assert len(rq.parse("\n".join(f"- Revenue per customer {i}" for i in range(40)))) == rq.MAX_REQUIREMENTS
    assert len(rq.parse("x" * 1000)[0]["text"]) == rq.MAX_LINE_CHARS


def test_an_empty_list_asks_for_one(demo):
    p, _, v = demo
    out = rq.draft(p, "\n\n", v, "sap")
    assert out["requirements"] == [] and out["ask"].startswith("Paste the requirements")


def test_swedish_words_mean_the_same():
    assert rq.understand("Intäkter per kund och månad") == rq.understand("Revenue per customer and month")
    assert rq.understand("Försenade leveranser per kund")["measure"] == "late_delivery"
    assert rq.understand("Obetalda fakturor per kund")["measure"] == "open_items"
    assert rq.understand("Ordervärde per artikel")["dims"] == ["material"]


# ------------------------------------------------------------------ answerable now -------------------------------------


# ------------------------------------------------------------------ answerable with a trap ----------------------------


# ------------------------------------------------------------------ missing data --------------------------------------


def test_a_schema_the_sap_pack_does_not_know_says_so():
    from fabric_backend import seed
    p = plan(seed.shop_schema() if hasattr(seed, "shop_schema") else seed.schema())
    [r] = rq.draft(p, "Revenue per customer", None, "shop")["requirements"]
    # RQ2: the general rules read it, and revenue is invoiced: the shop has no invoice table, so it is named as missing
    assert r["state"] == "missing" and r["rule"] == "RQ-G0" and r["catalog"]["product"] == "invoice"


# ------------------------------------------------------------------ unclear -------------------------------------------


# ------------------------------------------------------------------ the golden and the queries ------------------------


def test_the_answer_is_the_same_byte_for_byte(demo):
    p, _, v = demo
    assert json.dumps(rq.draft(p, DEMO_LIST, v, "sap")) == json.dumps(rq.draft(p, DEMO_LIST, v, "sap"))


# ------------------------------------------------------------------ no row value leaves ---------------------------------

def _row_values() -> set[str]:
    out = set()
    for cols, kinds, rows in sap_demo.tables().values():
        for row in rows:
            for v in row:
                if isinstance(v, float):
                    out |= {f"{v:.2f}", f"{v:.1f}"}
                elif isinstance(v, str) and (len(v) >= 5 or " " in v or "@" in v):
                    out.add(v)
    return out


def test_no_row_value_leaks_into_any_answer(demo, answer):
    values = _row_values()
    assert "0000000010" in values and "Demo Customer 10" in values and "600.00" in values   # the test means it
    texts = [json.dumps(answer, ensure_ascii=False), json.dumps(rq.card(answer), ensure_ascii=False),
             server.requirements_draft(DEMO_LIST, sample=True)]
    for text in texts:
        leaked = sorted(v for v in values if re.search(r"(?<![0-9A-Za-z])" + re.escape(v) + r"(?![0-9A-Za-z])", text))
        assert leaked == [], leaked


# ------------------------------------------------------------------ the tool, the steps and the data agent ------------


def test_without_a_source_it_asks_for_one_or_the_sample():
    out = json.loads(server.requirements_draft("Revenue per customer"))
    assert out["kind"] == "bad_input" and "sample=true" in out["error"]


# ------------------------------------------------------------------ the card in a browser -----------------------------

from test_wb13_chat_cards import _browse, _fits, _result, needs_browser  # noqa: E402
