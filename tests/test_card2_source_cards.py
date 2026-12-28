"""CARD2 (27 December 2026): seven source cards in fabric_backend/sources/cards2/ (SuperOffice, Pipedrive, Visma.net,
Spiris, Visma Business, Shopify, NetSuite) behind KRUSGRAPH_SOURCE_CARDS2, off by default (docs/SOURCE-CARDS-2.md).

Every table is invented from the cards' own names; no network, nothing called in Fabric."""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import card_masters, concept_masters, cross_match, id_checks, ingest_plan as ip, privacy
from fabric_backend import source_cards2 as S
from fabric_backend.multi_schema import combine
from fabric_backend.schema import Schema

NEW = ("netsuite", "pipedrive", "shopify", "spiris", "superoffice", "visma_business", "visma_net")
OLD = ("business_central", "dataverse", "file", "finance_supply_chain", "fortnox", "hubspot", "salesforce", "sap",
       "sql_server")
FLAGS = (S.FLAG, card_masters.FLAG, concept_masters.FLAG, id_checks.FLAG)


@pytest.fixture
def env(monkeypatch):
    for f in FLAGS:
        monkeypatch.delenv(f, raising=False)

    def set_(*flags):
        for f in FLAGS:
            monkeypatch.delenv(f, raising=False)
        for f in flags:
            monkeypatch.setenv(f, "1")
    return set_


def _raw() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(S.DIR.glob("*.json"))}


def _match_columns(m: dict) -> list[str]:
    out = []
    for x in [*m["key"], m["number"], m.get("name_column"), *m.get("identifier_columns", []),
              *m.get("domain_columns", []), *m.get("require_columns", [])]:
        if x and x not in out:
            out.append(x)
    return out


def _landed(tables: dict[str, dict[str, list[str]]]) -> Schema:
    """{schema: {table: columns}} as one combined plan, every column nvarchar."""
    return combine([Schema.from_information_schema(
        [(part, t, c, "nvarchar", i) for t, cols in ts.items() for i, c in enumerate(cols, 1)], schema=part)
        for part, ts in tables.items()])


def _master(cid: str) -> dict[str, dict[str, list[str]]]:
    m = _raw()[cid]["match"]
    return {cid: {m["table"]: _match_columns(m)}}


# ------------------------------------------------------------------------------------------------ the switch off
def test_off_by_default_the_cards_are_not_read(env):
    env()
    assert not S.on() and S.cards() == {}
    assert tuple(sorted(ip.cards())) == OLD
    assert ip.detect("Revenue per customer from Shopify, NetSuite, Spiris and SuperOffice") == []
    assert cross_match.identifier_of("CorporateIdentityNumber") is None
    assert cross_match.identifiers() is cross_match.IDENTIFIERS


@pytest.mark.parametrize("others", [(), (card_masters.FLAG,), (concept_masters.FLAG,), (id_checks.FLAG,),
                                    (card_masters.FLAG, concept_masters.FLAG, id_checks.FLAG)])
def test_off_the_other_switches_see_nothing_new(env, others):
    env(*others)
    assert all(m.get("card") not in NEW for m in card_masters.masters())
    assert all(m.get("card") not in NEW for c in concept_masters.CONCEPTS for m in concept_masters.masters(c))
    s = _landed({**_master("spiris"), **_master("visma_net"), **{"vn": {"customer": ["number", "internalId",
                                                                                          "mainContact"]}}})
    assert list(cross_match.sides(s)) == []
    assert not any(c.lower() == "maincontact" for _, c in privacy.personal_columns(s))


# ------------------------------------------------------------------------------------------------ the cards load
def test_each_card_loads_and_is_sound(env):
    env(S.FLAG)
    cs = ip.cards()
    assert tuple(sorted(cs)) == tuple(sorted(OLD + NEW))
    assert ip.problems() == []
    for cid in NEW:
        c = cs[cid]
        assert c["written"] == "2026-12-27, round CARD2" and c.get("updated", "2026-12-28, round SYSPAGE2") == "2026-12-28, round SYSPAGE2"
        assert c["card_path"] == f"sources/cards2/{cid}.json"
        for f in c["facts"].values():
            assert f["url"].startswith("https://")
            if f["read"] in ("third_party_file", "search_summary", "general"):
                assert f["unverified"] is True
            if f["read"] in ("vendor_file", "third_party_file"):
                assert re.search(r"2[78] December 2026", f["says"]) or "Same " in f["says"]


def test_a_third_party_read_must_be_unverified(env, monkeypatch):
    env(S.FLAG)
    bad = json.loads(json.dumps(S._load()))
    bad["spiris"]["facts"]["sp_customer"]["unverified"] = False
    monkeypatch.setattr(S, "_load", lambda: bad)
    assert "spiris: fact sp_customer is read third_party_file and must be unverified" in ip.problems()


def test_the_new_reads_are_only_for_cards2(env, monkeypatch):
    env(S.FLAG)
    real = ip._all()
    cards = json.loads(json.dumps(real[0]))
    cards["fortnox"]["facts"]["fx_objects"]["read"] = "vendor_file"
    monkeypatch.setattr(ip, "_all", lambda *a, **k: (cards, real[1]))
    assert "fortnox: fact fx_objects has no read" in ip.problems()


def _says(c: dict) -> str:
    return " ".join(f["says"] for f in c["facts"].values())


def _named(c: dict) -> set[str]:
    out = set()
    for o in c.get("objects") or []:
        out |= {*o.get("key", []), *o.get("change_columns", []), *o.get("personal_columns", []),
                *o.get("require_columns", []), *([o["number"]] if o.get("number") else [])}
    for m in filter(None, (c.get("match"), *c.get("match_also", []))):
        out |= set(_match_columns(m))
    return out


@pytest.mark.parametrize("cid", NEW)
def test_every_field_name_is_in_the_cards_sources(cid):
    """No guessed names: each column a card names is in the text of one of its facts (a `Prefix*` there covers the
    names that start with it)."""
    c = _raw()[cid]
    says = _says(c)
    stars = re.findall(r"([A-Za-z]+)\*", says)
    for name in _named(c):
        assert re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])", says) or any(name.startswith(s) for s in stars), \
            (cid, name)


def test_netsuite_is_third_party_only_and_names_no_field(env):
    env(S.FLAG)
    c = ip.cards()["netsuite"]
    assert c["third_party_only"] and c["objects"] == [] and "match" not in c and _named(c) == set()
    plain = ip.build("Revenue per customer from NetSuite")["systems"][0]
    assert plain["id"] == "netsuite" and plain["route"]["route"] == "file_export"
    assert plain["card"] == "sources/cards2/netsuite.json"
    tool = ip.build("Revenue per customer from NetSuite", has=["data_movement_tool"])["systems"][0]
    assert tool["route"]["route"] == "notebook_draft" and "Third party only" in tool["route"]["what"]


def test_the_visma_names_go_to_their_own_cards(env):
    env(S.FLAG)
    assert ip.detect("Visma.net, Visma Business and Visma eEkonomi") == ["visma_net", "visma_business", "spiris"]
    vb = ip.build("Order value per customer in Visma Business", has=["sql_on_premises"])["systems"][0]
    assert vb["route"]["route"] == "mirroring" and any(t["unverified"] for t in vb["traps"])


# ------------------------------------------------------------------------------------------------ match
MASTERS = {   # card: (table, number, name, {identifier column: kind})
    "superoffice": ("Contact", "ContactId", "Name", {"OrgNr": "organisation number"}),
    "pipedrive": ("organizations", "id", "name", {}),
    "visma_net": ("customer", "number", "name", {"corporateId": "organisation number", "vatRegistrationId": "vat id",
                                                 "gln": "GLN"}),
    "spiris": ("customers", "CustomerNumber", "Name", {"CorporateIdentityNumber": "organisation number",
                                                       "VatNumber": "vat id", "GLN": "GLN"}),
    "visma_business": ("Actor", "CustNo", "Nm", {}),
    "shopify": ("customers", "id", None, {}),
}


@pytest.mark.parametrize("cid", sorted(MASTERS))
def test_match_finds_the_right_columns_once_landed(env, cid):
    env(S.FLAG, card_masters.FLAG)
    table, number, name, idents = MASTERS[cid]
    side = cross_match.sides(_landed(_master(cid)))[cid]
    assert side["system"] == _raw()[cid]["system"] and side["table"].endswith("." + table)
    assert side["number"] == number and (side["name"][1] if side["name"] else None) == name
    assert {c: k for _, c, _, k in side["identifiers"]} == idents


@pytest.mark.parametrize("cid", ["pipedrive", "shopify", "spiris"])
def test_a_generic_table_name_without_the_cards_columns_is_not_taken(env, cid):
    env(S.FLAG, card_masters.FLAG)
    m = _raw()[cid]["match"]
    bare = [c for c in _match_columns(m) if c not in m.get("require_columns", [])]
    assert cross_match.sides(_landed({"x": {m["table"]: bare}})) == {}


def test_m1_pairs_the_organisation_number_across_the_nordic_cards(env):
    env(S.FLAG, card_masters.FLAG)
    s = _landed({**_master("superoffice"), **_master("spiris"), **_master("visma_net")})
    m1 = {(c["from"]["column"], c["to"]["column"], c["identifier"]) for c in cross_match.candidates(s) if c["rule"] == "M1"}
    assert ("OrgNr", "CorporateIdentityNumber", "organisation number") in m1
    assert ("OrgNr", "corporateId", "organisation number") in m1
    assert ("CorporateIdentityNumber", "corporateId", "organisation number") in m1


def test_before_landing_ingest_plan_names_the_same_m1(env):
    env(S.FLAG)
    x = ip.build("Revenue per customer in Spiris and SuperOffice")["cross_system"]
    assert any(c["rule"] == "M1" and c["from"].endswith("customers.CorporateIdentityNumber")
               and c["to"].endswith("Contact.OrgNr") for c in x["candidates"])


def test_no_key_candidate_points_at_a_row_id(env):
    env(S.FLAG, card_masters.FLAG)
    x = ip.build("Revenue per customer in Pipedrive, Shopify and Fortnox")["cross_system"]
    assert not any(c["class"] == "key" and c["to"].split(": ")[0] in ("Pipedrive", "Shopify") for c in x["candidates"])


PRODUCTS = {"shopify": ("variants", "sku"), "pipedrive": ("products", "code"), "spiris": ("articles", "Number"), "visma_net": ("inventory", "inventoryNumber")}


@pytest.mark.parametrize("cid", sorted(PRODUCTS))
def test_product_masters_with_concept_masters(env, cid):
    env(S.FLAG, concept_masters.FLAG)
    o = next(o for o in _raw()[cid]["objects"] if "product" in o["covers"])
    cols = list(dict.fromkeys([*o["key"], o.get("number") or o["key"][-1], *o.get("require_columns", [])]))
    side = cross_match.sides(_landed({cid: {o["id"]: cols}}), "product")[cid]
    assert (side["table"].split(".")[-1], side["number"]) == PRODUCTS[cid]
    env(concept_masters.FLAG)
    assert cross_match.sides(_landed({cid: {o["id"]: cols}}), "product") == {}


# ------------------------------------------------------------------------------------------------ personal data
@pytest.mark.parametrize("cid", [c for c in NEW if any(o.get("personal_columns") for o in _raw()[c]["objects"])])
def test_the_cards_personal_columns_are_masked(env, cid):
    env(S.FLAG)
    for o in _raw()[cid]["objects"]:
        if not o.get("personal_columns"):
            continue
        cols = list(dict.fromkeys([*o["key"], *o["personal_columns"], "status"]))
        s = _landed({cid: {o["id"]: cols}})
        flagged = privacy.personal_columns(s)
        t = next(iter(s)).name
        assert {c for (tt, c) in flagged if tt == t} == set(o["personal_columns"]), (cid, o["id"])
        rows, masked = privacy.mask_rows(t, [{c: "x" for c in cols}], flagged)
        assert set(masked) == set(o["personal_columns"]) and rows[0]["status"] == "x"
        assert all(rows[0][c] == privacy.MASK for c in o["personal_columns"])
        env()
        assert {c for (tt, c) in privacy.personal_columns(s) if tt == t} < set(o["personal_columns"]) or \
            all(privacy.classify(t, c) for c in o["personal_columns"])
        env(S.FLAG)


def test_a_rule_the_names_miss_is_the_cards(env):
    env(S.FLAG)
    s = _landed({"vn": {"customer": ["number", "mainContact"]}})
    f = privacy.personal_columns(s)
    (key, finding), = f.items()
    assert key[1] == "mainContact" and finding["rule"] == "P1" and "Visma.net ERP source card" in finding["why"]
