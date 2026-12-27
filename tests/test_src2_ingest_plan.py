"""SRC2 (22 December 2026): ingest_plan_draft, the ingest plan from a need and the systems it names (docs/INGEST-PLAN.md).

A pure function by fixed rules: source cards (fabric_backend/sources/*.json), the route rules I1-I8, the packs, source_plan
for SAP, source_landing's table list and cross_match's customer rules. Golden answers for six needs, the same bytes for
the same input, no banned word, every fact from a search summary or general knowledge marked unverified, nothing to
create, and the tool registered only with KRUSGRAPH_INGEST_PLAN=1 (so the hosted listing's golden file is unchanged).

    KRUSGRAPH_UPDATE_GOLDEN=1 python -m pytest tests/test_src2_ingest_plan.py   # rewrites the golden answers
"""
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import ingest_plan as ip
from fabric_backend import source_landing, source_plan, tool_listing, tool_status

GOLDEN = Path(__file__).parent / "golden" / "src2_ingest_plan"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"

NEEDS = {
    "sap_salesforce_o2c": "Order-to-cash per customer and month on SAP plus Salesforce",
    "fortnox_finance": "Finance in Fortnox: the general ledger and revenue per customer",
    "hubspot_bc_crm": "Sales per customer and month, with the CRM in HubSpot and invoices in Business Central",
    "files_only": "Revenue per product per month from Excel files only",
    "fsc_orders": "Order value per customer per month in D365 F&SC",
    "fortnox_hubspot_sv": "Försäljning per kund från Fortnox och HubSpot",
}

# The banned claims of the repository's rules for public text, and speed or saving claims.
BANNED = [r"\bproven\b", r"integrated with", r"works with", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b",
          r"\bvalidated\b", r"\bthe only\b", r"seamless", r"one-click", r"self-learning", r"stores nothing",
          r"\bverified\b", r"\bofficial\b", r"\bmakers?\b", r"\bfaster\b", r"\bsaves\b", r"\bsavings?\b",
          r"\bquick(ly)?\b", r"generally available", r"\bendorsed\b"]


def _prose(text: str) -> str:
    return re.sub(r"https?://\S+", "", text)            # a link's path is not prose (Learn's /power-apps/maker/...)


@pytest.mark.parametrize("name", sorted(NEEDS))
def test_golden_answer(name):
    text = ip.dumps(ip.build(NEEDS[name]))
    path = GOLDEN / f"{name}.json"
    if UPDATE:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"no golden file {path.name}: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(NEEDS))
def test_the_same_input_gives_the_same_bytes(name):
    a = ip.dumps(ip.build(NEEDS[name], has=["no_sap_datasphere"]))
    ip._all.cache_clear()
    b = ip.dumps(ip.build(NEEDS[name], has=["no_sap_datasphere"]))
    assert a == b


def test_no_banned_word_in_any_answer_or_card():
    texts = [ip.dumps(ip.build(n)) for n in NEEDS.values()]
    texts += [p.read_text(encoding="utf-8") for p in sorted(ip.CARDS.glob("*.json"))]
    found = [(b, m.group(0)) for t in texts for b in BANNED for m in re.finditer(b, _prose(t), re.IGNORECASE)]
    assert not found


def test_the_cards_are_sound_and_every_summary_fact_is_unverified():
    assert ip.problems() == []
    cards = ip.cards()
    assert len(cards) == 9 and {"sap", "dataverse", "business_central", "finance_supply_chain", "salesforce", "hubspot",
                                "fortnox", "sql_server", "file"} == set(cards)
    for cid, c in cards.items():
        for fid, f in c["facts"].items():
            if f["read"] in ("search_summary", "general"):
                assert f["unverified"] is True, (cid, fid)
            if f["read"] == "learn":
                assert f["url"].startswith("https://learn.microsoft.com/"), (cid, fid)
            if f.get("url") and "learn.microsoft.com" not in f["url"]:
                assert f["unverified"] is True, (cid, fid)          # a vendor page was read only as a summary


def test_unverified_facts_are_carried_into_the_plan():
    p = ip.build(NEEDS["fortnox_hubspot_sv"])
    fx = next(s for s in p["systems"] if s["id"] == "fortnox")
    assert any("25 calls per 5 seconds" in x for x in p["unverified"])
    assert all(c["unverified"] for c in fx["credentials"])
    assert all(o["unverified"] and o["key_from"] == "source card (unverified)" for o in fx["objects"])
    assert fx["route"]["rule"] == "I7" and fx["facts"]["no_connector"]["unverified"] is False   # read on Learn


def test_nothing_is_created_and_no_credential_reaches_krusgraph():
    for n in NEEDS.values():
        p = ip.build(n)
        assert p["kind"] == "draft" and p["dry_run"]["would_create"] == []
        for s in p["systems"]:
            assert all(c["to_krusgraph"] == "never" for c in s["credentials"])
        keys = set()

        def walk(x):
            if isinstance(x, dict):
                keys.update(k.lower() for k in x)
                [walk(v) for v in x.values()]
            elif isinstance(x, list):
                [walk(v) for v in x]
        walk({k: v for k, v in p.items()})
        assert not keys & {"password", "secret", "token", "client_secret", "api_key"}     # no field for a secret


def test_personal_data_objects_are_never_proposed():
    p = ip.build("Deals and revenue per customer from Salesforce, HubSpot and Dataverse")
    for s in p["systems"]:
        names = {o["object"].lower() for o in s["objects"]}
        assert "contact" not in names and "contacts" not in names
        assert any(x["object"].lower() in ("contact", "contacts") for x in s["left_out"])


def test_route_rules_first_fit_wins_and_the_rules_ask_instead_of_guessing():
    sap = lambda **kw: next(s for s in ip.build("Revenue per customer from SAP", **kw)["systems"])["route"]
    assert sap()["rule"] == "I5" and sap()["route"] == "copy_job"
    assert any(a["rule"] == "I4" and "SAP Datasphere" in a["why_not"] for a in sap()["alternatives"])
    assert sap(has=["sap_datasphere"])["rule"] == "I4" and sap(has=["sap_datasphere"])["route"] == "mirroring"
    assert sap(has=["sap:delta_in_storage"])["rule"] == "I2"                    # said of this system only
    assert sap(has=["hubspot:delta_in_storage"])["rule"] == "I5"
    assert sap(landed=["SAP"])["rule"] == "I1" and sap(landed=["sap"])["route"] == "none"
    bc = lambda **kw: ip.build("Revenue per customer in Business Central", **kw)["systems"][0]
    assert bc()["route"]["rule"] == "I3" and bc()["route"]["status"] == "preview"
    assert any("online or on premises" in q for q in bc()["questions"])
    assert bc(has=["bc_on_premises"])["route"]["rule"] == "I4"
    assert not any("online or on premises" in q for q in bc(has=["bc_online"])["questions"])
    files = lambda **kw: ip.build("Revenue per product from files", **kw)["systems"][0]["route"]
    assert files()["rule"] == "I8" and files(has=["files_in_sharepoint"])["rule"] == "I2"
    only_dataflow = {"card": "x", "system": "X", "aliases": ["x"], "routes": [
        {"route": "dataflow", "rule": "I6", "status": "listed", "what": "Dataflow Gen2", "fact": "dataflow"}]}
    assert ip.route(only_dataflow, set(), False)["rule"] == "I6"
    hs = ip.build("Deals per company from HubSpot", has=["data_movement_tool"])["systems"][0]["route"]
    assert hs["rule"] == "I7" and hs["options"][0].startswith("a data-movement tool")


def test_sap_objects_come_from_source_plan_and_the_pack():
    p = ip.build("Revenue per customer per month from SAP")
    s = p["systems"][0]
    sp = source_plan.build("Revenue per customer per month")
    want = [o["id"] for o in sp["objects"] if o["role"] == "required"]
    assert [o["object"] for o in s["objects"]][:len(want)] == want
    assert next(o for o in s["objects"] if o["object"] == "VBRK")["key"] == ["MANDT", "VBELN"]
    assert any("S/4HANA or SAP ECC" in q for q in s["questions"])


def test_the_table_list_is_source_landings_format():
    s = ip.build(NEEDS["hubspot_bc_crm"])["systems"][1]
    assert s["id"] == "business_central"
    tl = s["table_list"]
    assert tl["format"] == source_landing.TABLE_LIST_FORMAT
    cust = next(t for t in tl["tables"] if t["object"] == "Customer")
    assert cust["keyColumns"] == ["COMPANY", "NO"] and "NAME" in cust["personal_columns"]


def test_the_customer_across_systems_uses_cross_match():
    x = ip.build(NEEDS["sap_salesforce_o2c"])["cross_system"]
    assert any(c["rule"] == "M2" and c["from"].endswith("Account.AccountNumber") and c["to"].endswith("KNA1.KUNNR")
               for c in x["candidates"])
    y = ip.build(NEEDS["fortnox_hubspot_sv"])["cross_system"]
    assert {c["rule"] for c in y["candidates"]} == {"M5", "M6"} and all(c["class"] == "review" for c in y["candidates"])
    assert any("organisation number" in q for q in y["questions"])
    assert ip.build(NEEDS["fortnox_finance"])["cross_system"] is None


def _landed(ids):
    """XSRC1: the cards' customer masters landed as the cards name them, one schema per card, as one combined plan."""
    from fabric_backend.multi_schema import combine
    from fabric_backend.schema import Schema
    cs = ip.cards()
    out = []
    for cid in ids:
        side = ip._side(cid, cs[cid])
        out.append(Schema.from_information_schema(
            [(cid, side["table"], c, "nvarchar", i) for i, c in enumerate(side["columns"], 1)], schema=cid))
    return combine(out)


def _before(ids):
    return {(c["rule"], c["from"].split(": ", 1)[1], c["to"].split(": ", 1)[1])
            for c in ip.cross_system(list(ids), ip.cards())["candidates"]}


def _after(ids):
    from fabric_backend import cross_match
    return {(c["rule"], c["from"]["table"].split(".", 1)[1] + "." + c["from"]["column"],
             c["to"]["table"].split(".", 1)[1] + "." + c["to"]["column"]) for c in cross_match.candidates(_landed(ids))}


MATCHED = ("business_central", "dataverse", "finance_supply_chain", "fortnox", "hubspot", "salesforce", "sap")


@pytest.mark.parametrize("ids", [*itertools.combinations(MATCHED, 2), MATCHED])
def test_the_same_candidates_before_and_after_landing(ids, monkeypatch):
    """XSRC1 (KRUSGRAPH_CARD_MASTERS): once the tables the cards name have landed, cross_match names the candidates
    ingest_plan named on the cards, rule for rule and column for column; counting them is validate_plan's."""
    from fabric_backend import card_masters
    assert [c for c in sorted(ip.cards()) if ip._side(c, ip.cards()[c])] == list(MATCHED)
    monkeypatch.setenv(card_masters.FLAG, "1")
    assert _after(ids) == _before(ids)


def test_without_the_switch_the_cards_masters_are_not_read_after_landing(monkeypatch):
    from fabric_backend import card_masters, cross_match
    monkeypatch.delenv(card_masters.FLAG, raising=False)
    assert list(cross_match.sides(_landed(("fortnox", "hubspot")))) == [] and _before(("fortnox", "hubspot"))
    monkeypatch.setenv(card_masters.FLAG, "1")
    assert list(cross_match.sides(_landed(("fortnox", "hubspot")))) == ["fortnox", "hubspot"]


def test_sales_means_two_things_and_salesforce_is_not_read_as_sales():
    assert ip.build(NEEDS["fortnox_hubspot_sv"])["need"]["traps"] == [ip.SALES_TRAP]
    assert ip.build("Order value per customer from Salesforce")["need"]["traps"] == []


def test_an_unclear_need_or_no_system_is_asked_not_guessed():
    p = ip.build("Help me with my data")
    assert p["systems"] == [] and len(p["questions"]) == 2 and p["dry_run"]["after_landing"] == []
    q = ip.build("Revenue per customer", systems=["Oracle EBS"])
    assert any("No source card for: Oracle EBS" in x for x in q["questions"])


def _listed(env: dict) -> dict:
    """tools/list in a fresh interpreter (registration is decided at import): name -> (read_only, properties)."""
    code = ("import asyncio, json; from fabric_backend import server; print(json.dumps({t.name: [t.annotations.read_only_hint, "
            "sorted(t.input_schema['properties'])] for t in asyncio.run(server.mcp.list_tools())}))")
    full = {k: v for k, v in os.environ.items() if k not in (ip.FLAG, tool_listing.ADVANCED)} | env
    out = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_registered_only_when_the_operator_switches_it_on_and_never_in_the_default_listing():
    assert "ingest_plan_draft" not in tool_listing.DEFAULT
    assert "ingest_plan_draft" not in _listed({tool_listing.ADVANCED: "1"})        # off by default: every count stays
    assert "ingest_plan_draft" not in _listed({ip.FLAG: "1"})
    on = _listed({ip.FLAG: "1", tool_listing.ADVANCED: "1"})
    assert on["ingest_plan_draft"] == [True, ["has", "landed", "need", "systems"]]
    assert "ingest_plan_draft" not in tool_status.STATUS and tool_status.experimental("ingest_plan_draft")
    assert ip.on({ip.FLAG: "yes"}) and not ip.on({})


def test_the_tool_answers_the_plan_and_an_empty_need_as_bad_input():
    from fabric_backend import server
    out = json.loads(server.ingest_plan_draft("Revenue per customer from Fortnox and HubSpot"))
    assert out == json.loads(json.dumps(ip.build("Revenue per customer from Fortnox and HubSpot")))
    assert json.loads(server.ingest_plan_draft("  "))["kind"] == "bad_input"
