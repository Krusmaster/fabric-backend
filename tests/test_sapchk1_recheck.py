"""Round SAPCHK1 (1 January 2027): the five oldest modules of the SAP pack re-read against pages of SAP Help Portal.

What the round changed and what it did not, as tests:
- no key and no link changed: the digest below is the one of the files before the round (keys, unique keys, every
  relationship with its columns, cardinality, filter and whether it is applied);
- one sentence was wrong and is corrected (the VBUP note named VBRP; SAP's Simplification List names VBAP and LIPS for
  the item status and VBRK for billing documents), and the BSID note now says what that list says of S/4HANA;
- a claim cites an opened page only where the round's ledger says the page states it; everything else still cites the
  entry for the documentation as a whole, which says in its note that no page was found;
- the numbers docs/SAP.md gives are the numbers of the files.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from fabric_backend import sap_pack

ROOT = Path(__file__).resolve().parent.parent
MODULES = ("order_to_cash", "procure_to_pay", "finance", "pricing", "business_partner")
GENERIC = ("sap_help_sd", "sap_help_mm", "sap_help_fi_gl", "sap_help_co", "sap_help_pricing", "sap_help_bp", "sap_help_cvi", "sap_help_address")
READ = "Read 1 January 2027. "
# (tables, relationships, traps) whose own claim a page read in the round states, per module; docs/SAP.md prints them
CONFIRMED = {"order_to_cash": (9, 15, 1), "procure_to_pay": (6, 14, 0), "finance": (1, 11, 0), "pricing": (2, 1, 0), "business_partner": (0, 0, 1)}
TOTAL = {"order_to_cash": (20, 51, 8), "procure_to_pay": (12, 25, 6), "finance": (11, 39, 6), "pricing": (5, 11, 5), "business_partner": (9, 15, 9)}
STRUCTURE = "27bfb2e7409a5ae5d5e32670ff8805c55ea98d363ddf305a026a4addbf989394"


def _module(name: str) -> dict:
    return json.loads((ROOT / "fabric_backend" / "packs" / "sap" / f"{name}.json").read_text(encoding="utf-8"))


def _structure() -> str:
    out = []
    for m in MODULES:
        d = _module(m)
        out.append([[t["name"], t["key"], t.get("unique_keys", []), t.get("variants", [])] for t in d["tables"]])
        out.append([[r["source"], r["source_cols"], r["target"], r["target_cols"], r["cardinality"], r.get("apply", True), r.get("kind", ""),
                     r.get("where", []), r.get("valid_on", {}), r.get("variants", []), r.get("optional", False)] for r in d["relationships"]])
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()


def test_no_key_and_no_link_changed_in_the_round():
    assert _structure() == STRUCTURE


def test_the_vbup_note_names_the_tables_the_simplification_list_names():
    t = {x["name"]: x for x in _module("order_to_cash")["tables"]}
    assert "VBRP" not in t["VBUP"]["note"]                       # before: "... moved into VBAP, LIPS and VBRP."
    assert all(w in t["VBUP"]["note"] for w in ("VBAP", "LIPS", "VBRK"))
    assert all(w in t["VBUK"]["note"] for w in ("VBAK", "LIKP", "VBRK"))
    for name in ("VBUK", "VBUP"):
        assert "sap_help_s4_simplification" in t[name]["sources"] and t[name]["variants"] == ["ecc"]
    said = _module("order_to_cash")["sources"]["sap_help_s4_simplification"]["note"]
    assert "VBAK and VBAP for sales documents, LIKP and LIPS for deliveries and VBRK for billing documents" in said


def test_the_open_item_tables_say_what_they_are_in_s4hana():
    d = _module("finance")
    t = {x["name"]: x for x in d["tables"]}
    assert "not asserted" not in t["BSID"]["note"] and "compatibility view of the same name" in t["BSID"]["note"]
    for name in ("BSID", "BSAD", "BSIK", "BSAK"):
        assert t[name]["variants"] == ["ecc"] and "sap_help_s4_simplification" in t[name]["sources"]
        assert any(g in t[name]["sources"] for g in GENERIC)     # their key is not on a page that was read


def test_an_opened_page_is_a_page_with_its_read_date_and_the_rest_says_how_it_stands():
    seen = 0
    for m in MODULES:
        for sid, s in _module(m)["sources"].items():
            if s["note"].startswith(READ):
                seen += 1
                assert s["fetched"] is True and s["publisher"] == "SAP", sid
                assert re.fullmatch(r"https://help\.sap\.com/(docs/[^/]+/.+\.html|doc/.+\.pdf)", s["url"]), sid
            if sid in GENERIC:
                assert s["fetched"] is False and "no page that states them was found" in s["note"] and "1 January 2027" in s["note"], sid
            if "to be re-checked" in s["note"]:
                assert s["fetched"] is False, sid
    assert seen == 38                                            # source entries over the five files; some pages serve two modules
    one = {sid: json.dumps(s, sort_keys=True) for m in MODULES for sid, s in _module(m)["sources"].items() if s["note"].startswith(READ)}
    assert len(one) == 32                                        # pages
    for m in MODULES:                                            # the same page reads the same in every module
        for sid, s in _module(m)["sources"].items():
            if sid in one:
                assert json.dumps(s, sort_keys=True) == one[sid], sid


def _confirmed(d: dict, kind: str) -> list[dict]:
    """The claims that no longer cite the documentation as a whole and cite a page read in the round."""
    new = {sid for sid, s in d["sources"].items() if s["note"].startswith(READ)}
    return [x for x in d[kind] if set(x["sources"]) & new and not set(x["sources"]) & set(GENERIC)]


def test_the_counts_are_the_ones_the_docs_give():
    doc = (ROOT / "docs" / "SAP.md").read_text(encoding="utf-8")
    label = {"order_to_cash": "Order to cash", "procure_to_pay": "Procure to pay", "finance": "Finance", "pricing": "Pricing", "business_partner": "Business partner"}
    got_all, total_all = [0, 0, 0], [0, 0, 0]
    for m in MODULES:
        d = _module(m)
        got = tuple(len(_confirmed(d, k)) for k in ("tables", "relationships", "traps"))
        total = tuple(len(d[k]) for k in ("tables", "relationships", "traps"))
        assert got == CONFIRMED[m] and total == TOTAL[m], (m, got, total)
        row = f"| {label[m]} | " + " | ".join(f"{g} of {t}" for g, t in zip(got, total)) + f" | {sum(total) - sum(got)} |"
        assert row in doc, row
        got_all, total_all = [a + b for a, b in zip(got_all, got)], [a + b for a, b in zip(total_all, total)]
    assert f"| All five | " + " | ".join(f"{g} of {t}" for g, t in zip(got_all, total_all)) + f" | {sum(total_all) - sum(got_all)} |" in doc
    assert sum(got_all) == 61 and sum(total_all) == 232


def test_a_confirmed_link_points_at_a_table_whose_key_a_page_states_or_shows_the_join_itself():
    shown = {("EKKO", "T024E"), ("EKPO", "EBAN")}                # the page gives the check table, or the comparison of the two tables
    keyed = {t["name"] for m in MODULES for t in _confirmed(_module(m), "tables")}
    for m in MODULES:
        for r in _confirmed(_module(m), "relationships"):
            assert r["target"] in keyed or (r["source"], r["target"]) in shown, (m, r["source"], r["target"])


def test_the_pack_still_loads_whole_and_the_public_page_gives_the_read_date():
    pack = sap_pack.shipped("sap")
    assert sap_pack.problems(pack) == []
    from fabric_backend import pages
    assert "Read 1 January 2027." in pages.sap_vars()["SAP_SOURCES"]
