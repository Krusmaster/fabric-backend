"""DPROD1 (28 December 2026): suggestions of data products behind KRUSGRAPH_PRODUCT_SUGGESTIONS.

The answer keys below (BETA, MISLEADING, NOTHING) were worked out by hand from the rows and names, before the rules were
run on them. All data is synthetic, and every name is invented."""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from fabric_backend import (data_product_catalog as dpc, data_product_match as dpm, demo, domains, evidence, gated_pack_demos,
                            multi_system_demo as msd, plain_yaml, product_suggestions as PS, seed, semantic_model, server, start_flow)
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

ROOT = Path(__file__).resolve().parents[1]
PACK_SWITCHES = ("KRUSGRAPH_BANK_FILES", "KRUSGRAPH_FORTNOX_PAYMENTS", "KRUSGRAPH_PEPPOL", "KRUSGRAPH_SERVICE_DESKS", "KRUSGRAPH_SIE4",
                 "KRUSGRAPH_SOURCE_CARDS3")
MORE = (dpc.HERE / "catalog_more.yaml", dpc.HERE / "mapping_more.yaml")
BUILD, GAP = PS.BUILD, PS.GAP


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(PS.SWITCH, "1")


@pytest.fixture
def packs(monkeypatch, on):
    for name in PACK_SWITCHES:
        monkeypatch.setenv(name, "1")


def rows_of(tables: dict[str, tuple[list[str], list[tuple]]]):
    """(Schema, execute) over rows in SQLite. A column's type: int, decimal or nvarchar, by its values; date by its name."""
    from fabric_backend.dialects import sqlite_sql
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS dbo")
    info = []
    for t, (cols, rows) in tables.items():
        con.execute(f"CREATE TABLE dbo.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO dbo.[{t}] VALUES ({','.join('?' * len(cols))})", rows)
        for i, c in enumerate(cols):
            v = [r[i] for r in rows]
            kind = "date" if re.search("(?i)dat(e|um)$", c) else "int" if v and all(isinstance(x, int) for x in v) else \
                "decimal" if v and all(isinstance(x, (int, float)) for x in v) else "nvarchar"
            info.append(("dbo", t, c, kind, i + 1))

    def execute(sql):
        cur = con.execute(sqlite_sql(sql))
        return [dict(zip([x[0] for x in cur.description], r)) for r in cur.fetchall()]
    return Schema.from_information_schema(info, schema="dbo"), execute


def suggested(schema_execute, counted=True, keys=None):
    s, ex = schema_execute
    p = plan(s, keys=keys)
    v = evidence.validate(p, ex) if counted else None
    return p, v, dpm.suggest(p, v, ex if counted else None)["suggestions"]


def by_id(answer) -> dict[str, dict]:
    return {".".join(x for x in (s.get("source"), s["product"]) if x): s for s in answer["products"]}


# ------------------------------------------------------------------ the answer keys -----------------------------------
# Beta AB's own system, German names. By hand: 3 customers, 2 articles, 3 orders whose 4 lines all have an order; 3 deliveries with 3
# lines, one of them on delivery 99, which does not exist; 3 invoice rows with number 7002 twice, and no table of
# invoice lines; 2 payments, each on an invoice; and a copy of the orders.
BETA = {
    "Kunden": (["KundenNr", "Name", "Land"], [(1, "Alpha", "SE"), (2, "Gamma", "DE"), (3, "Delta", "SE")]),
    "Artikel": (["ArtikelNr", "Bezeichnung"], [(10, "Rohr"), (11, "Ventil")]),
    "Auftraege": (["AuftragsNr", "KundenNr", "AuftragsDatum", "Betrag"],
                  [(501, 1, "2026-01-02", 30.5), (502, 1, "2026-01-03", 10.5), (503, 2, "2026-02-01", 5.5)]),
    "Auftragspositionen": (["AuftragsNr", "PosNr", "ArtikelNr", "Menge", "Betrag"],
                           [(501, 1, 10, 2, 20.5), (501, 2, 11, 1, 10.0), (502, 1, 10, 1, 10.5), (503, 1, 11, 1, 5.5)]),
    "Lieferungen": (["LieferscheinNr", "KundenNr", "LieferDatum"], [(91, 1, "2026-01-05"), (92, 1, "2026-01-06"), (93, 2, "2026-02-03")]),
    "Lieferungspositionen": (["LieferscheinNr", "PosNr", "ArtikelNr", "Menge"], [(91, 1, 10, 2), (92, 1, 10, 1), (99, 1, 11, 1)]),
    "Rechnungen": (["RechnungsNr", "KundenNr", "RechnungsDatum", "Betrag"],
                   [(7001, 1, "2026-01-10", 30.5), (7002, 1, "2026-01-11", 10.5), (7002, 2, "2026-02-10", 5.5)]),
    "Zahlungen": (["ZahlungsNr", "RechnungsNr", "ZahlungsDatum", "Betrag"], [(1, 7001, "2026-01-20", 30.5), (2, 7002, "2026-01-21", 4.0)]),
    "Auftraege_Backup": (["AuftragsNr", "KundenNr", "AuftragsDatum", "Betrag"], [(501, 1, "2026-01-02", 30.5)]),
}
BETA_KEY = {
    "customer": (BUILD, []), "product": (BUILD, []), "sales_order": (BUILD, []), "payment": (BUILD, []),
    "delivery": (GAP, ["1 of 3 rows find no row in Lieferungen"]),
    "invoice": (GAP, ["no table with its lines", "the key RechnungsNr is not unique"]),
}


def test_the_answer_key_of_an_unknown_erp(on):
    p, _v, a = suggested(rows_of(BETA))
    got = by_id(a)
    assert {k: s["state"] for k, s in got.items()} == {k: state for k, (state, _) in BETA_KEY.items()}
    for k, (_, gaps) in BETA_KEY.items():
        assert len(got[k]["gaps"]) == len(gaps), (k, got[k]["gaps"])
        for said, want in zip(got[k]["gaps"], gaps):
            assert want in said, (k, said)
    order = got["sales_order"]
    assert order["checked"] == "counted" and order["tables"] == {"header": ["Auftraege"], "line": ["Auftragspositionen"]}
    assert order["key"] == {"Auftraege": ["AuftragsNr"], "Auftragspositionen": ["AuftragsNr", "PosNr"]}
    assert "Auftraege: the key AuftragsNr is unique in 3 rows" in order["counted"]
    assert "Auftragspositionen.AuftragsNr to Auftraege: each of 4 rows finds its row" in order["counted"]
    assert order["answers"][0] == "What is the order intake per customer and month?"
    # the plan reads these German names another way, so its keys and the link are offered for a yes before a draft
    assert p.keys["Auftraege"][0] == ["AuftragsNr", "KundenNr"] and "3 of its keys and links" in order["says"]
    assert order["next"]["tool"] == "plan_backend" and order["next"]["arguments"] == {
        "keys": {"Auftraege": ["AuftragsNr"], "Auftragspositionen": ["AuftragsNr", "PosNr"]},
        "confirmed": [{"source": "Auftragspositionen", "source_cols": ["AuftragsNr"], "target": "Auftraege", "target_cols": ["AuftragsNr"]}]}
    s, ex = rows_of(BETA)
    q = plan(s, **order["next"]["arguments"])
    then = by_id(dpm.suggest(q, evidence.validate(q, ex), ex)["suggestions"])["sales_order"]
    assert then["to_confirm"] == [] and then["next"]["tool"] == "semantic_model_draft"
    assert set(then["next"]["arguments"]["tables"]) == {"Auftraege", "Auftragspositionen", "Artikel", "Kunden"}
    assert "header" in order["traps"][0] and "repeats" in order["traps"][0]          # the double count is told
    assert got["delivery"]["next"]["tool"] == "validate_plan" and got["delivery"]["next"]["arguments"]["fixes"] is True
    assert "3 rows with a key, 2 different" in got["invoice"]["gaps"][1]
    # every payment finds an invoice number, but number 7002 stands twice: what is open would be wrong, so it is not suggested
    assert a["together"] == [] and "so a payment would be drawn from more than one invoice" in a["counted_not_suggested"][0]
    assert [x["table"] for x in a["left_out"]] == ["Auftraege_Backup"] and "backup" in a["left_out"][0]["why"]
    assert all(s["owner"].startswith("Nobody yet. A person has to appoint") for s in a["products"])
    assert a["line"].startswith("Suggested data products: 4 can be built (4 with keys and links counted), 2 with a named gap")


def test_nothing_is_called_counted_before_it_is(on):
    _p, _v, a = suggested(rows_of(BETA), counted=False)
    assert {k: s["state"] for k, s in by_id(a).items()} == {**{k: BUILD for k in BETA_KEY}, "invoice": GAP}      # no count, no orphan known
    order = by_id(a)["sales_order"]
    assert order["state"] == BUILD and order["checked"] == "not counted" and order["counted"] == []
    assert "once its keys and links are counted (validate_plan)" in order["says"]
    assert order["next"]["tool"] == "validate_plan"
    assert "(0 with keys and links counted)" in a["line"]


# Names that mislead. By hand: customer_accounts are customers (not ledger accounts), account with a website is a CRM
# company, bank_accounts are bank accounts, gl_accounts really are the chart of accounts; invoice_payments are payments,
# not lines of an invoice; work_orders and the log are no sales orders; order_types is a list.
MISLEADING = {
    "customer_accounts": (["customer_id", "account_name"], [(1, "Alpha"), (2, "Gamma")]),
    "account": (["account_id", "name", "website"], [(1, "Alpha", "alpha.example"), (2, "Gamma", "gamma.example")]),
    "bank_accounts": (["account_id", "iban"], [(1, "x"), (2, "y")]),
    "gl_accounts": (["account_no", "account_name"], [(3010, "Sales"), (4010, "Cost")]),
    "invoices": (["invoice_id", "customer_id", "invoice_date", "total"], [(1, 1, "2026-01-01", 5.5), (2, 2, "2026-01-02", 6.5)]),
    "invoice_payments": (["payment_id", "invoice_id", "payment_date", "amount"], [(1, 1, "2026-01-05", 2.5), (2, 1, "2026-01-09", 3.0)]),
    "work_orders": (["order_id", "machine", "order_date"], [(1, "Press", "2026-01-01")]),
    "order_log": (["order_id", "message"], [(1, "x")]),
    "order_types": (["order_type_id", "name"], [(1, "x")]),
}
MISLEADING_KEY = {"customer_accounts": {"customer"}, "account": {"crm_account"}, "gl_accounts": {"chart_of_accounts"},
                  "bank_accounts": {"bank_transaction"}, "invoices": {"invoice"}, "invoice_payments": {"payment"}}


def test_the_answer_key_of_misleading_names(on):
    s, ex = rows_of(MISLEADING)
    p = plan(s)
    a = dpm.suggest(p, evidence.validate(p, ex), ex)
    said: dict[str, set] = {}
    for x in a["tables"]:
        said.setdefault(x["table"], set()).add(x["product"])
    assert said == MISLEADING_KEY
    assert {x["table"] for x in a["suggestions"]["left_out"]} == {"work_orders", "order_log"}
    got = by_id(a["suggestions"])
    assert "sales_order" not in got
    bank = got["bank_transaction"]                                       # accounts without a single entry are no bank product
    assert bank["state"] == GAP and bank["gaps"][0] == "no table with one row per document was found"
    pair = a["suggestions"]["together"]
    assert [x["title"] for x in pair] == ["Open receivables, worked out from the invoices and their payments"]
    assert pair[0]["link"] == "invoice_payments.invoice_id to invoices: each of 2 rows finds its row"
    assert "repeated once per payment" in pair[0]["trap"]


NOTHING = {
    "sensor_readings": (["reading_id", "sensor", "celsius"], [(1, "a", 20.5), (2, "b", 21.5)]),
    "app_settings": (["setting", "val"], [("a", "b")]),
    "tmp_load_3": (["c1", "c2"], [("a", "b")]),
}


def test_the_right_answer_can_be_no_product_here(on):
    _p, _v, a = suggested(rows_of(NOTHING))
    assert a["products"] == [] and a["together"] == [] and a["not_from_these_tables"] == [] and a["only_a_name"] == []
    assert a["line"] == ("Suggested data products: none. No table reads as a data product by its pack, name, key and links.")
    assert PS.lines(PS.brief(a)) == [a["line"]]


def test_one_word_in_a_name_is_a_hint_and_never_a_suggestion(on):
    _p, _v, a = suggested(rows_of({"invoice_notes": (["txt", "who"], [("a", "b"), ("a", "b")])}))
    assert a["products"] == [] and [x["table"] for x in a["only_a_name"]] == ["invoice_notes"]


def test_a_missing_column_is_named(on):
    tables = {**BETA, "Auftraege": (["AuftragsNr", "KundenNr"], [(501, 1), (502, 1), (503, 2)]),
              "Auftragspositionen": (["AuftragsNr", "PosNr", "ArtikelNr"], [(501, 1, 10), (502, 1, 10), (503, 1, 11)])}
    order = by_id(suggested(rows_of(tables))[2])["sales_order"]
    assert order["state"] == GAP and [g.split(" was found")[0] for g in order["gaps"]] == [
        "no column that reads as a date", "no column that reads as an amount"]


def test_the_order_is_by_state_counts_gaps_and_questions(on):
    _p, _v, a = suggested(rows_of(BETA))
    states = [s["state"] for s in a["products"]]
    assert states == sorted(states, key=lambda x: x != BUILD)
    gaps = [len(s["gaps"]) for s in a["products"] if s["state"] == GAP]
    assert gaps == sorted(gaps)
    text = json.dumps(PS.brief(a))
    assert "score" not in text.replace("No score", "") and '"_rank"' not in text and '"_plan"' not in text and "%" not in a["line"]
    assert json.dumps(suggested(rows_of(BETA))[2]) == json.dumps(a)                   # the same rows give the same answer


# ------------------------------------------------------------------ the packs and the cards ---------------------------
# By hand from docs of the packs: which products each source's demo holds, and with what gap.
PACK_KEY = {
    "sie4": {"organisation": BUILD, "chart_of_accounts": BUILD, "cost_centre": BUILD, "gl_journal_entry": BUILD, "account_balance": BUILD},
    "bank_files": {"bank_transaction": BUILD, "payment": GAP},
    "peppol_bis3": {"customer": BUILD, "supplier": BUILD, "product": BUILD, "invoice": BUILD, "supplier_invoice": BUILD},
    "zendesk": {"case": BUILD, "crm_account": BUILD, "contact": BUILD},
    "fortnox": {"customer": BUILD, "supplier": BUILD, "payment": BUILD, "invoice": GAP, "supplier_invoice": GAP},
    # one table of moves and one of its lines are invoices, bills, entries and open items; the demo's payments name no invoice
    "odoo": {**{k: BUILD for k in ("customer", "supplier", "product", "organisation", "chart_of_accounts", "sales_order", "quote", "invoice",
                                   "supplier_invoice", "gl_journal_entry", "open_item")}, "payment": GAP},
    # charges, refunds, payouts and the balance are no payments of their own, and an intent names no invoice
    "stripe": {"customer": BUILD, "invoice": BUILD, "payment": GAP},
    "woocommerce": {"customer": BUILD, "product": BUILD, "sales_order": BUILD},
    "dolibarr": {k: BUILD for k in ("customer", "supplier", "product", "sales_order", "invoice", "payment")},
}


@pytest.mark.parametrize("pack", sorted(PACK_KEY))
def test_each_switched_pack_gives_its_products(packs, pack):
    a = suggested(getattr(gated_pack_demos, f"{pack}_sqlite")())[2]
    assert {k: s["state"] for k, s in by_id(a).items()} == PACK_KEY[pack]


def test_one_name_for_every_tables_own_number_links_nothing(packs):
    """Dolibarr calls every table's own number rowid. Equal numbers meet by accident; the payments reach their invoices
    through the table that says how much went where."""
    a = suggested(gated_pack_demos.dolibarr_sqlite())[2]
    assert [s["to_confirm"] for s in a["products"]] == [[]] * 6 and "rowid" not in json.dumps([s["watch"] for s in a["products"]])
    assert [x["link"] for x in a["together"]] == ["llx_paiement_facture.fk_facture to llx_facture: each of 10 rows finds its row"]


def test_every_pack_table_has_a_place(packs):
    """A pack that is new in this build (or a table added to one) fails here until it has rows in mapping_more.yaml."""
    assert PS.pack_gaps() == []
    assert PS.pack_gaps(["odoo_like"]) == ["odoo_like: no table is mapped"]


def test_the_added_files_are_well_formed(packs):
    more_c, more_m = PS._files()
    merged = {**dpc.load_catalog(), "products": list(PS.products().values())}
    assert dpc.catalog_problems(merged) == []
    assert not {p["id"] for p in more_c["products"]} & set(dpc.products(dpc.load_catalog()))
    prods = PS.products()
    assert set(more_c["question_needs"]) == set(prods)
    words = set(dpc.ROLES) | {"amount", "date", "quantity"}
    for pid, needs in more_c["question_needs"].items():
        assert len(needs) == len(prods[pid]["questions"]), pid
        for need in (n for q in needs for n in q):
            word, _, rest = need.partition(" ")
            assert need in words or word == "ask" and rest or word in ("product", "beside") and rest in prods, (pid, need)
    assert set(more_c["must_have"]) <= set(prods)
    only = {**more_m, "packs": more_m["packs"]}
    said = [x for x in dpc.mapping_problems(only, merged) if not x.startswith("packs [")]      # the packs of mapping.yaml are not in it
    assert said == []


def test_every_card_table_is_known_or_left_out_with_a_reason(packs):
    """The source cards' objects with a key, and the lists named by `named_in`, against known_tables."""
    from fabric_backend import concept_masters, cross_match
    more = PS._files()[1]
    cards = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in (ROOT / "fabric_backend" / "sources").rglob("*.json")}
    out = {(x["card"], x["table"]) for x in more["not_known_tables"]}
    known = {(x["named_in"], x["table"]): x for x in more["known_tables"]}
    for cid, card in cards.items():
        if card.get("pack") and cid not in ("fortnox",) or card.get("register") or card.get("generic"):
            continue                                                                         # its tables are the pack's, or reference data
        for o in card.get("objects") or []:
            if o.get("key"):
                assert ((cid, o["id"]) in known) != ((cid, o["id"]) in out), f"{cid}.{o['id']}: neither mapped nor left out"
    masters = {"cross_match": cross_match.__file__, "concept_masters": concept_masters.__file__}
    prods = PS.products()
    for (where, table), x in known.items():
        assert x["product"] in prods and x["role"] in dpc.ROLES and x["confidence"] == "medium"
        assert set(x["key"]) <= set(x["columns"])
        if where in cards:
            assert any(o["id"] == table for o in cards[where]["objects"]), table
        elif where in masters:
            assert f'"{table}"' in Path(masters[where]).read_text(encoding="utf-8")
        else:
            assert where == "pack dynamics365" and table.upper() in {t.upper() for t in dpc._entities("dynamics365")}


def test_a_known_table_needs_its_columns_as_well_as_its_name(on):
    right = rows_of({"OCUSMA": (["CONO", "CUNO", "CUNM"], [("1", "a", "Alpha"), ("1", "b", "Gamma")])})
    assert by_id(suggested(right)[2])["customer"]["key"] == {"OCUSMA": ["CONO", "CUNO"]}
    wrong = rows_of({"Actor": (["ActorNo", "Film"], [(1, "x")])})
    assert suggested(wrong)[2]["products"] == []


# ------------------------------------------------------------------ two sources together ------------------------------

def _two(tables_a, tables_b, names=("erp", "bank")):
    return msd.sqlite(data={names[0]: tables_a, names[1]: tables_b})


def test_invoices_with_bank_payments_only_where_the_references_meet(packs):
    bank = {t: v for t, v in gated_pack_demos.bank_files_tables().items()}
    cols, kinds, rows = bank["BANK_REFERENCE"]
    refs = [r[cols.index("REFERENCE")] for r in rows if r[cols.index("REFERENCE")]]
    fnx = dict(gated_pack_demos.fortnox_tables())
    icols, ikinds, irows = fnx["invoices"]
    at = icols.index("OCR")
    fnx["invoices"] = (icols, ikinds, [tuple(refs[0] if i == at and n == 0 else v for i, v in enumerate(r)) for n, r in enumerate(irows)])
    want = sum(1 for r in refs if r in {refs[0]} | {r[at] for r in irows[1:]})
    a = suggested(_two(fnx, bank))[2]
    pair = next(x for x in a["together"] if "fortnox.invoices" in x["title"] or "erp.invoices" in x["title"])
    assert f"{want} of {len(refs)} bank references equal an invoice's payment reference" in pair["link"]
    assert "repeated once per payment" in pair["trap"] and pair["next"]["switch"] == "KRUSGRAPH_PAYMENT_REFS"
    fnx["invoices"] = (icols, ikinds, [tuple("no such" if i == at else v for i, v in enumerate(r)) for r in irows])
    a = suggested(_two(fnx, bank))[2]
    assert not [x for x in a["together"] if "erp.invoices" in x["title"]]
    assert any("none of" in x and "erp.invoices" in x for x in a["counted_not_suggested"])


def test_orders_with_cases_follow_the_counted_customer_match(packs, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_CARD_MASTERS", "1")
    t = msd.tables(schemas=msd.SERVICE)
    a = suggested(msd.sqlite(data=t))[2]
    assert [x["title"] for x in a["together"]] == ["Orders with support cases per customer (m3 and zendesk)"]
    x = a["together"][0]
    assert "10 of 10 Zendesk customers found in Infor M3" in x["link"] and "3 of 68 rows find no row" in x["link"]
    assert "repeated once per case" in x["trap"]
    assert len(a["counted_not_suggested"]) == 3 and all("A finding, not a link" in x for x in a["counted_not_suggested"])
    names_only = suggested(msd.sqlite(data=t), counted=False)[2]
    assert names_only["together"] and all("not counted yet" in x["link"] for x in names_only["together"])


# ------------------------------------------------------------------ the next call and the contract --------------------
INFO = {"item_name": "demo_lh", "item_kind": "Lakehouse", "schema": "dbo", "sql_endpoint": "x.example", "sql_db": "demo_lh",
        "schemas_enabled": True}


def test_the_next_call_is_one_that_answers(packs):
    """Every suggested call names a tool that is registered, arguments it has and tables it finds, and a link offered for
    a person's yes is one the plan takes: with it confirmed, the next step is a draft."""
    tools = server.mcp._tool_manager._tools
    for made in (rows_of(BETA), rows_of(MISLEADING), msd.sqlite(data={"m3": msd.tables()["m3"]}), gated_pack_demos.sie4_sqlite(),
                 msd.sqlite(data={"ebs": msd.tables()["ebs"]})):
        s, ex = made
        p, v, a = suggested(made)
        for x in a["products"]:
            nxt = x["next"]
            assert set(nxt["arguments"]) <= set(tools[nxt["tool"]].parameters["properties"]), nxt
            if nxt["tool"] == "semantic_model_draft":
                assert semantic_model.draft(p, INFO, "m", nxt["arguments"]["tables"], validation=v)["parts"]
            given = {k: v for k, v in nxt["arguments"].items() if k in ("keys", "confirmed")}
            if given and nxt["tool"] == "plan_backend":
                q = plan(s, **given)
                again = by_id(dpm.suggest(q, evidence.validate(q, ex), ex)["suggestions"])[x["product"]]
                assert again["next"]["tool"] in ("semantic_model_draft", "gold_views_draft") or again["gaps"], again["next"]


def test_a_suggested_products_contract_is_valid_odcs_and_the_domains_are_unchanged(on):
    yaml, jsonschema = pytest.importorskip("yaml"), pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "tests" / "fixtures" / "odcs" / "odcs-json-schema-v3.1.0-20251208.json").read_text("utf-8"))
    p, v, a = suggested(rows_of(BETA))
    made = PS.contracts(p, "dbo", "demo_lh", v, a)
    assert set(made) == {k for k, (state, _) in BETA_KEY.items() if state == BUILD}
    for text in made.values():
        doc = yaml.safe_load(text)
        doc["apiVersion"] = "v3.1.0"
        errors = list(jsonschema.Draft201909Validator(schema).iter_errors(doc))
        assert not errors, [e.message for e in errors[:3]]
    doc = yaml.safe_load(made["sales_order"])
    assert [o["name"] for o in doc["schema"]] == ["Auftraege", "Auftragspositionen"]
    said = {c["property"]: c["value"] for c in doc["customProperties"]}
    assert said["owner"] == "not appointed" and said["grain"].startswith("one line of a sales order") and "trap.1" in said
    assert "team" not in doc and doc["status"] == "draft"
    lines = doc["schema"][1]                                                # the suggested key and link, not the plan's own reading
    assert [x["name"] for x in lines["properties"] if x.get("primaryKey")] == ["AuftragsNr", "PosNr"]
    assert {x["to"] for x in lines["relationships"] if isinstance(x["to"], str)} >= {"Auftraege.AuftragsNr", "Artikel.ArtikelNr"}
    assert said["to_confirm.1"].startswith("Auftraege: the key AuftragsNr; the plan has")


# ------------------------------------------------------------------ where a person meets it ---------------------------

def _install(monkeypatch):
    s, ex = rows_of(BETA)
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "11111111-1111-1111-1111-111111111111")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": src, "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": src})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: ex)
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: s))


def _answers():
    where = ("Sales", "beta_lh", "dbo")
    return {"plan": json.loads(server.plan_backend(*where, detail="summary")), "full": json.loads(server.plan_backend(*where, detail="full")),
            "check": json.loads(server.validate_plan(*where)), "domains": json.loads(server.domain_draft(*where, check_rows=True))}


def test_the_tools_carry_the_suggestions_and_nothing_else_changes(monkeypatch):
    _install(monkeypatch)
    monkeypatch.delenv(PS.SWITCH, raising=False)
    off = _answers()
    assert "uggest" not in json.dumps([off["plan"].get("data_products"), off["check"].get("data_products")])
    monkeypatch.setenv(PS.SWITCH, "1")
    on = _answers()
    assert on["plan"]["data_products"]["suggestions"][0].startswith("Suggested data products: 5 can be built (0 with keys and links counted)")
    assert any(x.startswith("Sales order: can be built from") for x in on["plan"]["data_products"]["suggestions"])
    full = {s["product"]: s for s in on["check"]["data_products"]["suggestions"]["products"]}
    assert full["sales_order"]["state"] == BUILD and full["sales_order"]["counted"]
    assert on["domains"]["product_suggestions"]["products"] and "sales_order" in on["domains"]["product_contracts"]
    assert on["domains"]["contracts"] == off["domains"]["contracts"]
    for name in off:                                                       # outside data_products and the added keys: the same
        a = {k: v for k, v in off[name].items() if k != "data_products"}
        b = {k: v for k, v in on[name].items() if k not in ("data_products", "product_suggestions", "product_contracts",
                                                            "product_contracts_left_out")}
        assert a == b, name
    assert all(len(json.dumps(x)) < server.MAX_RESULT_CHARS for x in on.values())


def test_a_large_schema_gets_the_sentences_before_the_line_alone(on):
    products = dpm.brief(dpm.suggest(*(lambda p, v, e: (p, v, e))(*_counted())), max_tables=25)
    body = {"x": "y" * (server.MAX_RESULT_CHARS - 2000 - len(json.dumps(products, indent=2)))}
    server._with_products(body, products)
    assert "products" not in body["data_products"] and body["data_products"]["suggestions"][0].startswith("Suggested")


def _counted():
    s, ex = rows_of(BETA)
    p = plan(s)
    return p, evidence.validate(p, ex), ex


def test_the_start_card_says_it_in_one_line_and_details(monkeypatch):
    monkeypatch.delenv(PS.SWITCH, raising=False)
    found: dict = {}
    before = start_flow.products_line(start_flow.sample_products(), found)
    assert len(before) == 1
    monkeypatch.setenv(PS.SWITCH, "1")
    more: dict = {}
    after = start_flow.products_line(start_flow.sample_products(), more)
    assert after[0] == before[0] and after[1].startswith("Suggested data products: 3 can be built (3 with keys and links counted)")
    assert more["data_products"][-len(found["data_products"]):] == found["data_products"]
    assert any("Sales order: can be built now, from order_items and orders" in x for x in more["data_products"])
    monkeypatch.delenv(PS.SWITCH)
    assert start_flow.products_line(start_flow.sample_products(), {}) == before        # the sample is not kept across the setting


def test_off_the_matcher_adds_nothing(monkeypatch):
    monkeypatch.delenv(PS.SWITCH, raising=False)
    p, v, ex = _counted()
    a = dpm.suggest(p, v, ex)
    assert "suggestions" not in a and "suggestions" not in dpm.brief(a) and not any("use" in x for x in a["tables"])
    for value in ("", "0", "off", "no"):
        assert not PS.on({PS.SWITCH: value})


# ------------------------------------------------------------------ read without PyYAML -------------------------------

def test_every_file_reads_as_a_yaml_library_reads_it():
    yaml = pytest.importorskip("yaml")
    for f in (dpc.CATALOG, dpc.MAPPING, *MORE):
        text = f.read_text(encoding="utf-8")
        assert plain_yaml.load(text) == yaml.safe_load(text), f.name
    for bad in ("a: b: c", "a: [1, 2", "a: 'x'", "a: |\n  x", "a: 1\na: 2", "- x\nb: 1", "a: {b: c} d"):
        with pytest.raises(ValueError):
            plain_yaml.load(bad)


@pytest.mark.parametrize("setting, found", [("", False), ("1", True)])
def test_the_server_image_has_no_yaml_library(setting, found):
    """The image installs no PyYAML. With the switch off the answer stands without data products, as before; with it on
    they are there."""
    code = ("import sys; sys.modules['yaml'] = None\n"
            "from fabric_backend import start_flow\nprint(bool(start_flow.sample_products()))")
    import os
    env = {k: v for k, v in os.environ.items() if k != PS.SWITCH} | {PS.SWITCH: setting}
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.stdout.strip() == str(found), run.stderr[-2000:]


def test_the_docs_show_what_the_code_answers(packs):
    text = (ROOT / "docs" / "DATA-PRODUCT-CATALOG.md").read_text(encoding="utf-8")
    assert text.split("<!-- systems:start -->\n")[1].split("\n<!-- systems:end -->")[0] == PS.systems_markdown()
    said = PS.lines(PS.brief(suggested(rows_of(BETA))[2]))
    for x in said:
        assert "> " + x in text, x
    site = " ".join((ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8").replace("\n> ", " ").split())
    for x in (y for y in said if y.startswith(("Sales order:", "Customer invoice:"))):
        assert x in site, x


def test_the_texts_promise_nothing(packs):
    text = " ".join([PS.__doc__, *(f.read_text(encoding="utf-8") for f in MORE), json.dumps(suggested(rows_of(BETA))[2])]).lower()
    for word in ("proven", "certified", "official", "validated", "seamless", "one-click", "guarantee", "faster", "partner", "compliant",
                 "self-learning"):
        assert not re.search(rf"\b{word}\b", text), word
