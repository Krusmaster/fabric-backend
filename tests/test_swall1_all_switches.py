"""2026-12-27, round SWALL1: the switches that are off by default, turned on together.

Each switch has its own tests, mostly with the others off. These tests turn them on at once and hold what one switch must
not take from another: a pack behind a switch adds its keys, links and column notes and never replaces the ones the
schema had; the source cards stay sound; the ingest plan keeps every system it was asked for when several carry a
notebook draft; a payment account stays for review; the answers do not depend on the hash seed; and the server starts
and lists its tools. The list of switches is read from docs/OPERATIONS.md, so a new one is included by itself. No
network, no Fabric."""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import (bank_files, card_masters, catalog, compact, concept_masters, cross_match, dictionary,
                            infer, ingest_plan, packs_together, peppol, privacy, sap_pack, sie4)
from fabric_backend import multi_system_demo as demo
from fabric_backend.schema import Column, Schema, Table

ROOT = Path(__file__).resolve().parents[1]
OPERATIONS = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
OFF_BY_DEFAULT = tuple(re.findall(r"^\| `(KRUSGRAPH_[A-Z0-9_]+)` \| `0` \|", OPERATIONS, re.M))
# These two take tools out of the listing, so they are left out when it is measured.
NARROWING = {"KRUSGRAPH_READ_ONLY", "KRUSGRAPH_NO_ROW_VALUES"}
# These stop the start by design, and say why: the marketplace switch without its own identifiers, and self-hosted mode
# together with Krusgraph's own services.
STOPS_THE_START = {"KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_SELF_HOSTED"}
GATED = ("KRUSGRAPH_BANK_FILES", "KRUSGRAPH_PEPPOL", "KRUSGRAPH_SERVICE_DESKS", "KRUSGRAPH_SIE4")
CAP = 86_250                  # the read-only listing's cap with the switches off (tests/test_tool_descriptions.py)
NEED = "Revenue and unpaid invoices per customer and month"

SAP = {"KNA1": ["MANDT", "KUNNR", "NAME1", "ORT01", "STRAS", "TELF1", "ADRNR"],
       "VBAK": ["MANDT", "VBELN", "KUNNR", "NETWR", "WAERK", "ERDAT"],
       "VBAP": ["MANDT", "VBELN", "POSNR", "MATNR", "NETWR", "WAERK"],
       "ADR6": ["CLIENT", "ADDRNUMBER", "PERSNUMBER", "DATE_FROM", "CONSNUMBER", "SMTP_ADDR"]}


def _pack_tables(name: str) -> dict[str, list[str]]:
    """A gated pack's own tables with the columns its key, links and personal notes name."""
    p = sap_pack.load(name)
    cols = {t: list(dict.fromkeys([*x["key"], *(c["column"] for c in x.get("personal", []))])) for t, x in p["tables"].items()}
    for r in p["relationships"]:
        for t, names in ((r["source"], r["source_cols"]), (r["target"], r["target_cols"])):
            cols[t] = list(dict.fromkeys([*cols[t], *names]))
    return cols


def _schema(name: str, *parts: tuple[str, dict]) -> Schema:
    s = Schema(schema=name)
    for prefix, tables in parts:
        for t, cols in tables.items():
            s.tables[prefix + t] = Table(name=prefix + t, columns=[Column(name=c, data_type="nvarchar") for c in cols])
    return s


@pytest.fixture
def all_on(monkeypatch):
    for name in OFF_BY_DEFAULT:
        monkeypatch.setenv(name, "1")


@pytest.fixture
def all_off(monkeypatch):
    for name in OFF_BY_DEFAULT:
        monkeypatch.delenv(name, raising=False)


def _links(p) -> set:
    return {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols)) for r in p.relationships}


# ------------------------------------------------------------------ the packs side by side ---------------------------
def test_the_list_holds_the_switches_of_the_packs():
    assert set(GATED) <= set(OFF_BY_DEFAULT) and len(OFF_BY_DEFAULT) >= 80


def test_with_the_switches_off_no_pack_is_read_beside_another(all_off):
    s = _schema("silver", ("", SAP))
    p = infer.plan(s)
    assert packs_together.gated_packs() == [] and packs_together.gated_matches(s) == []
    assert p.pack["pack"] == "sap" and "also" not in p.pack and "beside it" not in p.summary()
    assert infer.rule_label(infer.PACK_RULE, p.pack) == infer.PACK_RULE


@pytest.mark.parametrize("pack", [bank_files.PACK, peppol.PACK, sie4.PACK])
def test_a_switched_on_pack_takes_nothing_from_the_sap_tables_beside_it(monkeypatch, all_on, pack):
    own = _pack_tables(pack)
    together, alone = _schema("silver", ("", SAP), ("", own)), _schema("silver", ("", own))
    p, q = infer.plan(together), infer.plan(alone)
    noted, noted_alone = privacy.personal_columns(together), privacy.personal_columns(alone)
    for name in OFF_BY_DEFAULT:
        monkeypatch.delenv(name)
    sap_only = _schema("silver", ("", SAP))
    r = infer.plan(sap_only)
    assert {t: p.keys[t] for t in r.keys} == r.keys and _links(r) <= _links(p)
    assert {t: p.keys[t] for t in q.keys} == q.keys and _links(q) <= _links(p)
    assert set(privacy.personal_columns(sap_only)) | set(noted_alone) <= set(noted)
    assert ("ADR6", "SMTP_ADDR") in noted and ("KNA1", "TELF1") in noted
    assert p.pack["pack"] == "sap" and p.pack["tables"] == r.pack["tables"] and set(p.pack["also"]) == {pack}
    assert p.pack["amounts"][:len(r.pack["amounts"])] == r.pack["amounts"]


def test_every_pair_of_switched_on_packs_is_read_whole(all_on):
    names = [bank_files.PACK, peppol.PACK, sie4.PACK]
    for a, b in itertools.combinations(names, 2):
        s = _schema("silver", ("", _pack_tables(a)), ("", _pack_tables(b)))
        p = infer.plan(s)
        for one in (a, b):
            q = infer.plan(_schema("silver", ("", _pack_tables(one))))
            assert {t: p.keys[t] for t in q.keys} == q.keys and _links(q) <= _links(p), (a, b, one)
        assert {n for n, _ in packs_together.every(p.pack)} == {a, b}


def test_in_a_combined_plan_the_sap_pack_leads_and_each_schema_keeps_its_own(all_on):
    s = _schema("sap+books", ("sap.", SAP), ("books.", _pack_tables(sie4.PACK)))
    p, noted = infer.plan(s), privacy.personal_columns(s)
    assert p.pack["pack"] == "sap" and p.pack["by_schema"] == {"sap": "sap", "books": sie4.PACK}
    assert {"sap.VBAK", "sap.VBAP"} <= {a["table"] for a in p.pack["amounts"]}
    assert ("sap.ADR6", "SMTP_ADDR") in noted and any(t.startswith("books.") for t, _ in noted)


def test_the_answers_name_every_pack_that_was_read(all_on):
    p = infer.plan(_schema("silver", ("", SAP), ("", _pack_tables(sie4.PACK))))
    assert f"recognised by the {sie4.PACK} pack, read beside it" in p.summary()
    assert catalog.pack_ids(p) == ["sap", sie4.PACK]
    assert set(compact.plan_full(p, [])["pack"]["also"]) == {sie4.PACK}
    text = dictionary.data_dictionary(p, "demo", "silver")
    assert "## Known from the sap pack" in text and f"## Known from the {sie4.PACK} pack" in text
    label = infer.rule_label(infer.PACK_RULE, p.pack)
    assert label.startswith("SAP pack / ") and label != "SAP pack / SAP pack"


def test_two_packs_that_share_a_table_never_both_read_it():
    class M:
        def __init__(self, pack, *tables):
            self.pack, self.tables = pack, dict.fromkeys(tables, "X")
    first, big, other = M("sap", "a", "b"), M("x", "b", "c", "d"), M("y", "e", "f")
    assert packs_together.matches(first, [big, other]) == [big, other]
    assert packs_together.matches(first, [other]) == [first, other]
    assert packs_together.matches(None, [other, big]) == [big, other]


# ------------------------------------------------------------------ the cards and the ingest plan --------------------
def test_the_cards_are_sound_and_no_two_share_a_name(all_on):
    cards = ingest_plan.cards()
    assert ingest_plan.problems() == []
    seen: dict[str, str] = {}
    for cid, c in cards.items():
        for a in c["aliases"]:
            assert seen.setdefault(a.lower(), cid) == cid, (a, cid, seen[a.lower()])


def test_each_master_table_is_taken_as_its_own_system(all_on):
    """Fortnox, Shopify and Spiris all have `customers`: the columns decide, whichever cards are read."""
    for concept, masters in (("customer", card_masters.masters()), *((c, concept_masters.masters(c)) for c in concept_masters.CONCEPTS)):
        for m in masters:
            cols = [x for x in dict.fromkeys([*m["key"], m["number"], m.get("name_column"), *m.get("domain", ()),
                                              *(m.get("require") or ())]) if x and "." not in x]
            s = _schema("a+b", ("a.", {m["table"]: cols}), ("b.", {"zz": ["x"]}))
            assert cross_match.sides(s, concept)["a"]["system"] == m["system"], (concept, m["system"])


def test_the_ingest_plan_for_every_pair_of_systems(all_on):
    ids = list(ingest_plan.cards())
    for pair in itertools.combinations(ids, 2):
        p = ingest_plan.build(NEED, systems=list(pair))
        assert [s["id"] for s in p["systems"]] == list(pair) and p["dry_run"]["would_create"] == []
        got = [(c["rule"], c["from"], c["to"]) for c in (p["cross_system"] or {}).get("candidates", [])]
        assert len(got) == len(set(got)), pair


def test_a_notebook_draft_does_not_push_another_system_out_of_the_answer(all_on):
    from fabric_backend import server
    asked = ["fortnox", "peppol_bis3", "bgmax"]
    out = json.loads(server.ingest_plan_draft(NEED, systems=asked))
    assert [s["id"] for s in out["systems"]] == asked and all(s["objects"] for s in out["systems"]) and "truncated" not in out
    drafts = {s["id"]: s["notebook_draft"] for s in out["systems"] if "notebook_draft" in s}
    assert set(drafts) == {"peppol_bis3", "bgmax"}
    assert all("source" not in d and len(d["source_sha256"]) == 64 and d["source_lines"] > 100 for d in drafts.values())


def test_the_two_bank_cards_carry_their_one_notebook_once(all_on):
    p = ingest_plan.build(NEED, systems=["bank_iso20022", "bgmax"])
    size = len(json.dumps(p, indent=2, ensure_ascii=False))
    first, second = (s["notebook_draft"] for s in packs_together.fit(p, size - 1)["systems"])
    assert "def parse(" in first["source"] and "source" not in second and second["same_as"] == "bank_iso20022"
    small = ingest_plan.build(NEED, systems=["bgmax"])
    assert packs_together.fit(json.loads(json.dumps(small)), 10**6) == small


@pytest.mark.parametrize("other,sources", [("fortnox", ("fortnox",)), ("peppol_bis3", ("peppol",)), ("sap", ("peppol",))])
def test_the_payment_match_draft_reads_the_plans_invoices_and_leaves_room_for_the_systems(monkeypatch, all_off, other, sources):
    """KRUSGRAPH_PAYMENT_REFS (D3, D4) with only the switches the pair needs: every system is still there, the T-SQL is
    in the answer in full (REPAMT1: 14,500 characters, 155,000 before), and a statement that does not fit is named by its
    digest."""
    from fabric_backend import payment_refs, server
    for name in ("KRUSGRAPH_PAYMENT_REFS", "KRUSGRAPH_BANK_FILES", "KRUSGRAPH_PEPPOL", "KRUSGRAPH_FORTNOX_PAYMENTS"):
        monkeypatch.setenv(name, "1")
    whole = ingest_plan.build(NEED, systems=[other, "bank_iso20022"])["payment_references"]["gold_view_draft"]
    assert whole["sql"] == payment_refs.gold_view_draft(sources=sources)["sql"]
    out = json.loads(server.ingest_plan_draft(NEED, systems=[other, "bank_iso20022"]))
    assert [s["id"] for s in out["systems"]] == [other, "bank_iso20022"] and "truncated" not in out
    draft = out["payment_references"]["gold_view_draft"]
    assert draft["sql"]["tsql"] == whole["sql"]["tsql"] and draft["sql"]["spark"][0] == whole["sql"]["spark"][0]
    spark = whole["sql"]["spark"][1]
    assert draft["sql"]["spark"][1] in (spark, {"view": "gold.payment_invoice_match", "characters": len(spark),
                                                "sha256": hashlib.sha256(spark.encode()).hexdigest()})
    assert set(out["payment_references"]["rules"]) == {"D3", "D4"} and "review only" in out["payment_references"]["rules"]["D4"]


# ------------------------------------------------------------------ the match across systems ------------------------
def test_a_payment_account_stays_for_review_and_no_candidate_comes_twice(all_on):
    s, execute = demo.sqlite(data={**demo.tables(schemas=demo.IDS, ids=True),
                                   "peppol": peppol.demo_tables()["peppol"]})
    got = cross_match.count(s, execute, concept="customer")["candidates"]
    assert got and len({c["id"] for c in got}) == len(got)
    accounts = [c for c in got if c.get("identifier") in ("IBAN", "bankgiro number", "plusgiro number")]
    assert accounts and all(c["class"] == "review" and c["counts"]["offer"] != "accept" for c in accounts)


# ------------------------------------------------------------------ the server with everything on -------------------
_RUN = r"""
import asyncio, hashlib, inspect, json
from starlette.testclient import TestClient
from fabric_backend import ingest_plan, server
tools = asyncio.run(server.mcp.list_tools())
ro = [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in tools if t.annotations and t.annotations.read_only_hint]
for t in ro:
    t["description"] = inspect.cleandoc(t.get("description", ""))
size = lambda x: len(json.dumps({"tools": x}, separators=(",", ":"), ensure_ascii=False))
with TestClient(server.build_app()) as c:
    health = c.get("/healthz").status_code
    r = c.post("/mcp/read", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
               headers={"accept": "application/json, text/event-stream", "host": "127.0.0.1:8000"})
    read = json.loads([x[5:] for x in r.text.splitlines() if x.startswith("data:")][-1])["result"]["tools"]
plan = ingest_plan.dumps(ingest_plan.build("Revenue and unpaid invoices per customer", systems=["sap", "spiris", "peppol_bis3", "sie4"]))
print(json.dumps({"names": [t.name for t in tools], "ro": size(ro), "read": size(read), "health": health,
                  "plan": hashlib.sha256(plan.encode()).hexdigest()}))
"""


def _server(seed: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env.update({n: "1" for n in OFF_BY_DEFAULT if n not in NARROWING | STOPS_THE_START})
    env.update({"KRUSGRAPH_ADVANCED_TOOLS": "1", "PYTHONPATH": str(ROOT), "PYTHONHASHSEED": seed})
    run = subprocess.run([sys.executable, "-c", _RUN], env=env, cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_the_server_starts_and_lists_its_tools_with_everything_on():
    a, b = _server("0"), _server("77")
    assert a == b and a["health"] == 200 and len(a["names"]) == len(set(a["names"]))
    # Each switched-on tool has its own allowance over the cap; together they passed it by 6 591 characters on
    # 27 December 2026 (92 841). The read address, as a client receives it, stays under the cap (85 334).
    assert a["ro"] <= CAP + 7_500 and a["read"] <= CAP
