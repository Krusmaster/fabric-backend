"""E2E1 (27 December 2026): one invented company, Alpha AB, through the whole path, scored against the known answer that
was written first (tests/fixtures/one_company.py). Offline: SQLite holds the rows and runs the drafted SQL; nothing is
called in Fabric. docs/EXAMPLE-ONE-COMPANY.md quotes these numbers.

The second half holds one test per defect the path showed, so each stays fixed on its own."""
import json
import re
import sqlite3
from decimal import Decimal

import pytest

from fabric_backend import (bank_files, concept_masters as CM, cross_links as XL, cross_match as X, gold, infer,
                            ingest_plan, payment_refs as P, peppol, plan_matches, semantic_model, sie4, sie_ledger)
from fabric_backend.dialects import DATABRICKS, TSQL
from fixtures import one_company as O
from test_mlc2_shared_customer import _lite
from test_payref1_payment_refs import _canon, _run, _sqlite

D = Decimal


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in O.SWITCHES:
        monkeypatch.setenv(name, "1")


@pytest.fixture(scope="module")
def built():
    """The path once: the rows, the plan, the matches counted, those offered accepted, the shared gold built."""
    mp = pytest.MonkeyPatch()
    for name in O.SWITCHES:
        mp.setenv(name, "1")
    try:
        s, ex = O.sqlite()
        con = ex.connection
        con.execute("ATTACH DATABASE ':memory:' AS gold")
        counted = {"customer": X.count(s, ex), **CM.count(s, ex)}
        acc = {}
        for c, r in counted.items():
            items = X.merge([X.card(k) for k in r["candidates"]], None)
            taps = [{"item": m["id"], "review": "accepted"} for m in items if m["offer"] == "accept"]
            acc[c] = X.accepted(X.decide(items, taps), c)
            for sql in X.gold_sql(acc[c], s).values():
                con.execute(O.once(_lite(sql)))
        yield {"schema": s, "execute": ex, "con": con, "counted": counted, "accepted": acc, "plan": infer.plan(s, execute=ex, profile=True)}
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def bank():
    return bank_files.flatten(O.files()["bank"])["tables"]


def _links(p):
    return {f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}" for r in p.relationships}


# ------------------------------------------------------------------------------------------------ the path
def test_the_plan_has_a_key_for_every_table_and_the_links_inside_each_system(built):
    p = built["plan"]
    assert len(p.schema) == 37 and p.keyless == ["ref.GLEIF_RR"]
    got = _links(p)
    want = {"bc.SALES_HEADER.SELL_TO_CUSTOMER_NO -> bc.CUSTOMER", "bc.SALES_LINE.DOCUMENT_TYPE+DOCUMENT_NO -> bc.SALES_HEADER",
            "bc.G_L_ENTRY.G_L_ACCOUNT_NO -> bc.G_L_ACCOUNT", "fortnox.invoices.CustomerNumber -> fortnox.customers",
            "fortnox.invoicepayments.InvoiceNumber -> fortnox.invoices", "fortnox.supplierinvoices.SupplierNumber -> fortnox.suppliers",
            "crm.Opportunity.AccountId -> crm.Account"}
    assert want <= got
    # nothing else is drawn in the three business systems: the file tables have their packs' own links
    business = {x for x in got if x.split(".")[0] in ("bc", "fortnox", "crm")}
    assert business == want


def test_the_orphaned_order_line_is_the_only_broken_link(built):
    p, ex = built["plan"], built["execute"]
    broken = {}
    for r in p.relationships:
        on = " AND ".join(f"t.[{b}] = CAST(s.[{a}] AS TEXT)" if (r.source, a) == ("fortnox.invoicepayments", "InvoiceNumber")
                          else f"t.[{b}] = s.[{a}]" for a, b in zip(r.source_cols, r.target_cols))
        a, b = (".".join(f"[{x}]" for x in t.split(".", 1)) for t in (r.source, r.target))
        filled = " AND ".join(f"s.[{c}] IS NOT NULL" for c in r.source_cols)
        n = ex.connection.execute(f"SELECT COUNT(*) FROM {a} AS s WHERE {filled} "
                                  f"AND NOT EXISTS (SELECT 1 FROM {b} AS t WHERE {on})").fetchone()[0]
        if n:
            broken[f"{r.source} -> {r.target}"] = n
    assert broken == {"bc.SALES_LINE -> bc.SALES_HEADER": 1}


# concept: (pairs the accepted links join, right, false, missed)
SCORES = {"customer": (28, 28, 0, 4), "product": (15, 15, 0, 0), "supplier": (13, 13, 0, 0)}


@pytest.mark.parametrize("concept", SCORES)
def test_the_accepted_links_are_scored_against_the_known_pairs(built, concept):
    key = X._names(concept)[3]
    rows = built["con"].execute(f"SELECT {key}, source_system, source_key FROM gold.{X._names(concept)[1]}").fetchall()
    got = O.score(O.joined_pairs(rows), O.pairs(concept))
    assert (got["found"], got["right"], got["false"], got["missed"]) == SCORES[concept]
    for label, sql in X.checks(built["accepted"][concept], built["schema"], "gold", TSQL):
        assert next(iter(built["execute"](sql)))["broken"] == 0, label


def test_what_the_customer_match_leaves_out_is_said(built):
    """The four missed pairs are two rows: the second Fortnox card, and the CRM account without a customer number."""
    rows = built["con"].execute("SELECT customer_key, source_system, source_key FROM gold.xref_customer").fetchall()
    missed = O.pairs() - O.joined_pairs(rows)
    left = {("fortnox", O.F_DUPLICATE), ("crm", O.ACCOUNT[6])}
    assert missed and all(p & left for p in missed)
    said = X.never_joined(built["accepted"]["customer"])
    assert said == ["1 Business Central customer matches more than one Fortnox customer: never joined."]
    by = {c["id"]: X.line(c) for c in built["counted"]["customer"]["candidates"]}
    assert by["match:bc.CUSTOMER.E_MAIL~crm.Account.Website"].startswith("11 of 12 Business Central customers found in Salesforce (92 %)")


def test_the_totals_per_customer_are_the_known_ones(built):
    con, t = built["con"], O.truth()
    who = {k: O.entities()[("bc", key)] for k, key in con.execute("SELECT customer_key, source_key FROM gold.xref_customer WHERE source_system = 'bc'")}
    got = {who.get(k, "second card"): D(str(v)) for k, v in con.execute("SELECT customer_key, SUM(Net) FROM gold.fact_fortnox_invoices GROUP BY customer_key")}
    want = dict(t["invoiced_net_per_customer"])
    second = got.pop("second card")
    assert second == D(360) and got["C3"] + second == want["C3"]                 # the duplicate card, planted
    assert {k: v for k, v in got.items() if k != "C3"} == {k: v for k, v in want.items() if k != "C3"}
    one = lambda sql: D(str(con.execute(sql).fetchone()[0]))
    assert one("SELECT SUM(Net) FROM gold.fact_fortnox_invoices") == t["invoiced_net"]
    assert one("SELECT SUM(AMOUNT) FROM gold.fact_bc_sales_line WHERE customer_key IS NOT NULL") == t["order_net"]
    assert one("SELECT SUM(AMOUNT) FROM gold.fact_bc_sales_line WHERE customer_key IS NULL") == D(240)     # the orphaned line
    assert one("SELECT SUM(Amount) FROM gold.fact_crm_opportunity WHERE StageName = 'Closed Won'") == t["won"]


def test_the_shared_products_and_suppliers_have_a_name(built):
    for table, col in (("dim_product", "product_name"), ("dim_supplier", "supplier_name")):
        assert built["con"].execute(f"SELECT COUNT(*) FROM gold.{table} WHERE {col} IS NULL").fetchone()[0] == 0


def test_every_payment_finds_its_invoice_once(bank):
    inv, books = P.fortnox_invoices(O.records("fortnox", "invoices")), P.fortnox_bookings(O.records("fortnox", "invoicepayments"))
    r = P.match(bank, inv)
    status = {x["INVOICE_KEY"]: x["STATUS"] for x in r["rows"]}
    want = {n: "matched" for n, *_ in O.PAID} | {n: "unpaid" for n in O.UNPAID} | {"1002": "partly_paid", "1014": "credit_note"}
    assert status == want and len(r["rows"]) == len(want)
    assert sum(x["PAYMENT_AMOUNT"] or 0 for x in r["rows"]) == O.truth()["received"] and r["counts"]["read_twice"] == 4
    f = {x["rule"]: x for x in P.findings(r, inv, books)}
    assert set(f) == {"PR1", "PR5", "PR6", "PR8"} and f["PR1"]["rows"] == 1 and f["PR5"]["rows"] == 3
    assert f["PR6"]["in_words"] == ["750.00 is booked on invoice 1008; the bank's reference says it was paid for invoice 1007"]
    assert f["PR8"]["explains"] == ["1002 is paid 200.00 short, and credit note 1014 has the same amount; ask whether it is for this invoice"]


@pytest.mark.parametrize("d", (TSQL, DATABRICKS), ids=("tsql", "spark"))
@pytest.mark.parametrize("direction", ("in", "out"))
def test_the_payment_view_gives_the_same_rows_in_sql(bank, d, direction, monkeypatch):
    view = P.view_sql
    inv = (P.fortnox_invoices(O.records("fortnox", "invoices")) if direction == "in"
           else P.fortnox_supplier_invoices(O.records("fortnox", "supplierinvoices")))
    monkeypatch.setattr(P, "view_sql", lambda *a, **k: O.once(view(*a, **k)))
    assert _canon(_run(_sqlite(bank, inv), d, direction)) == _canon(P.match(bank, inv, direction)["rows"])


def test_the_supplier_side_agrees_from_the_e_invoices_and_from_the_ledger(bank):
    pep = peppol.flatten(O.files()["peppol"])["tables"]
    a = P.match(bank, P.peppol_invoices(pep), "out")
    inv = P.fortnox_supplier_invoices(O.records("fortnox", "supplierinvoices"))
    b = P.match(bank, inv, "out")
    paid = lambda r: sum(x["PAYMENT_AMOUNT"] for x in r["rows"] if x["MATCH_RULE"] == "D3")
    assert paid(a) == paid(b) == O.truth()["paid_out"]
    pr8 = next(x for x in P.findings(a, credits=P.peppol_credit_notes(pep)) if x["rule"] == "PR8")
    assert len(pr8["explains"]) == 1 and "PS-7001 is paid 250.00 short" in pr8["explains"][0] and pr8["explains"][0].endswith("CN-7001 names it")


def test_the_sie_file_lacks_one_voucher_and_only_the_ledger_shows_it():
    r = sie4.read(O.files()["sie"])
    assert sie4.findings(r) == []                                     # the file is sound on its own
    f = sie_ledger.compare(r["tables"], O.records("bc", "G_L_ENTRY"))
    assert f["rule"] == "L7" and f["vouchers_not_in_sie"] == ["A29"] and f["vouchers_not_in_ledger"] == f["vouchers_that_differ"] == []
    assert {x["account"]: -x["difference"] for x in f["accounts"]} == O.truth()["sie_missing"]
    whole = [x for x in O.records("bc", "G_L_ENTRY") if x["DOCUMENT_NO"] != "A29"]
    assert sie_ledger.compare(r["tables"], whole) is None


def test_the_sie_comparison_in_sql(built):
    sql = sie_ledger.compare_sql("bc.G_L_ENTRY")
    rows = built["con"].execute(sql.replace("NVARCHAR(50)", "TEXT")).fetchall()
    assert {a: D(str(-d)) for a, _, _, d in rows} == O.truth()["sie_missing"]
    assert "`COUNTS` = TRUE" in sie_ledger.compare_sql("bc.G_L_ENTRY", DATABRICKS)


def test_every_gold_view_of_the_order_system_runs_and_keeps_the_totals(built, monkeypatch):
    s, ex = O.sqlite(("bc",))
    p = infer.plan(s, execute=ex)
    spec = gold.spec(p, dict(workspace_id="w", item_id="l", item_name="alpha_lh", item_kind="Lakehouse", schema="bc", schemas_enabled=True))
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    for t, (cols, _, rows) in O.data(("bc",))["bc"].items():
        con.execute(f"CREATE TABLE silver.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO silver.[{t}] VALUES ({', '.join('?' * len(cols))})",
                        [tuple(float(v) if isinstance(v, D) else v for v in r) for r in rows])
    con.row_factory = sqlite3.Row
    run = lambda sql: [dict(r) for r in con.execute(sql)]
    rows = {v["fact"]: gold.run_select(v, spec, run) for v in spec["views"]}
    # the join rule leaves the orphaned order line out, so the view's sum is the order total
    assert len(rows["SALES_LINE"]) == 27
    amount = next(c for c in rows["SALES_LINE"][0] if c.upper().endswith("AMOUNT"))
    assert sum(D(str(r[amount])) for r in rows["SALES_LINE"]) == O.truth()["order_net"]


def test_all_seven_planted_errors_are_found_and_nothing_else(built, bank):
    """The list in ERRORS against what the path reports; a finding that names no planted error is listed as false."""
    found, other = set(), []
    for c, r in built["counted"].items():
        for k in r["candidates"]:
            for w in (k.get("counts") or {}).get("warnings") or []:
                if "one bankgiro number in" in w:
                    found.add("changed_bankgiro")
                elif "more than one" in w:
                    found.add("duplicate_customer")
                else:
                    other.append(w)
    inv, books = P.fortnox_invoices(O.records("fortnox", "invoices")), P.fortnox_bookings(O.records("fortnox", "invoicepayments"))
    for f in P.findings(P.match(bank, inv), inv, books):
        found |= {"PR6": {"wrong_invoice"}, "PR8": {"credit_notes"}}.get(f["rule"], set())
        if f["rule"] not in ("PR1", "PR5", "PR6", "PR8"):              # PR1 is the credited invoice, PR5 the unpaid three
            other.append(f["what"])
    if sie_ledger.compare(sie4.read(O.files()["sie"])["tables"], O.records("bc", "G_L_ENTRY")):
        found.add("sie_one_voucher")
    if built["con"].execute("SELECT COUNT(*) FROM gold.fact_bc_sales_line WHERE customer_key IS NULL").fetchone()[0] == 1:
        found.add("orphan_order_line")
    if "bankrupt" in json.dumps([X.card(k) for k in built["counted"]["customer"]["candidates"]], default=str).lower():
        found.add("bankrupt_customer")
    assert found == set(O.ERRORS) and other == []


# ------------------------------------------------------------------------------------------------ one test per defect
def test_a_statement_and_a_notification_of_one_booking_are_read_once(bank):
    twice = P.read_twice(bank)
    assert len(twice) == 4 and {k[0].split(":")[0] for k in twice} == {"camt.053"}
    no_ref = {**bank, "BANK_ENTRY": [{**e, "ACCT_SVCR_REF": None} for e in bank["BANK_ENTRY"]]}
    assert P.read_twice(no_ref) == set()                              # without the bank's own reference nothing is left out


def test_a_bare_number_column_is_no_link_to_another_table():
    s, _ = O.sqlite(("bc",))
    assert not [x for x in _links(infer.plan(s)) if ".NO -> " in x and "ITEM" not in x]


def test_two_number_series_are_not_one_table_and_its_subtype(built):
    assert not [x for x in _links(built["plan"]) if "payments.Number -> " in x]


def test_a_row_counter_inside_its_parent_is_never_offered(built):
    got = {c["id"]: c for c in XL.count(built["plan"], built["execute"], TSQL)["candidates"]}
    c = got["xlink:bank.BANK_ENTRY.ENTRY_NO>bc.G_L_ENTRY"]
    assert c["counts"]["offer"] == "finding" and any("only counts the rows inside its own parent" in w for w in c["counts"]["why_not"])
    assert got["xlink:bc.CUSTOMER.LEI>ref.GLEIF_LEI"]["counts"]["offer"] == "accept"


def test_a_filter_on_a_number_column_is_written_as_numbers(built):
    r = next(e for e in built["plan"].extended if e.source == "bc.SALES_LINE" and e.target == "bc.ITEM")
    sql = r.filter_sql("source", "s")[0]
    assert "Item" not in sql and re.search(r"IN \(2\)", sql)


def test_each_pack_link_is_named_after_its_own_pack(built):
    p = built["plan"]
    label = {r.source.split(".")[0]: p.label(r.rule, r.source) for r in p.relationships if r.rule == infer.PACK_RULE}
    assert len({label["bc"], label["fortnox"], label["bank"], label["peppol"], label["sie"]}) == 5
    assert "Fortnox" in label["fortnox"] and p.label(infer.PACK_RULE) == "knowledge pack"


def test_the_percent_is_the_counts_own(built):
    for r in built["counted"].values():
        for c in r["candidates"]:
            m = re.match(r"(\d+) of (\d+) .*\((\d+) %\)", X.line(c))
            assert m and int(m[3]) in (100 * int(m[1]) // int(m[2]), round(100 * int(m[1]) / int(m[2]))), X.line(c)


def test_the_company_itself_is_no_customer(built):
    r = built["counted"]["customer"]
    assert not [c for c in r["candidates"] if "PEPPOL" in c["id"]]
    assert "name one buyer, your own company" in X.summary(r)["line"]


def test_the_vat_number_is_compared_as_a_vat_number(built, monkeypatch):
    ids = {c["id"]: c for c in built["counted"]["customer"]["candidates"]}
    assert ids["match:bc.CUSTOMER.VAT_REGISTRATION_NO>fortnox.customers.VATNumber"]["counts"]["offer"] == "accept"
    monkeypatch.delenv("KRUSGRAPH_CARD_MASTERS")
    assert X.identifier_of("VAT_REGISTRATION_NO") is None


def test_the_ingest_plan_fits_one_answer_with_every_system():
    from fabric_backend import server as S
    names = ["Business Central", "Fortnox", "Salesforce", "bank files", "Peppol", "SIE 4", "GLEIF"]
    text = S.ingest_plan_draft("orders, invoices, payments and customers of one company in one report", names)
    out = json.loads(text)
    assert len(text) <= S.MAX_RESULT_CHARS and "truncated" not in out and len(out["systems"]) == 6
    assert len(out["systems_left_out"]) == 1 and any("Left out" in q for q in out["questions"])
    assert "Check step of the Krusgraph item" in out["cross_system"]["after_landing"]


def test_a_credit_note_is_taken_away_in_the_models_sums(monkeypatch):
    s, ex = O.sqlite(("peppol",))
    p = infer.plan(s, execute=ex, profile=True)
    info = dict(workspace_id="w", item_id="l", item_name="alpha_lh", item_kind="Lakehouse", schema="peppol", schemas_enabled=True)
    text = "\n".join(semantic_model.draft(p, info, "m")["parts"].values())
    names = re.findall(r"\tmeasure '([^']*)'", text)
    assert "'PEPPOL_INVOICE'[PAYABLE_AMOUNT] * 'PEPPOL_INVOICE'[SIGN]" in text and "SUM('PEPPOL_INVOICE'[PAYABLE_AMOUNT])" not in text
    assert "IF('PEPPOL_INVOICE_LINE'[DOCUMENT_KIND] = \"credit_note\", -1, 1)" in text
    assert not {"Total SIGN", "Total VAT_RATE", "Total PAYMENT_MEANS_COUNT"} & set(names)
    # what the measure adds up to, by hand over the same rows
    rows = O.records("peppol", "PEPPOL_INVOICE")
    assert sum(r["PAYABLE_AMOUNT"] * r["SIGN"] for r in rows) == sum(q["total"] for q in O.purchases()) == D("8925.00")
    monkeypatch.delenv("KRUSGRAPH_PEPPOL")
    same = [{"table": "PEPPOL_INVOICE", "column": "SIGN"}]
    assert peppol.signed_measures([], same) is same


def test_plan_matches_is_off_by_default_and_counts_when_on(built, monkeypatch):
    p, ex = built["plan"], built["execute"]
    monkeypatch.delenv(plan_matches.SWITCH, raising=False)
    assert plan_matches.section(p) is None and plan_matches.section(p, ex) is None
    monkeypatch.setenv(plan_matches.SWITCH, "1")
    named, counted = plan_matches.section(p), plan_matches.section(p, ex)
    assert named["counted"] is False and {m["concept"] for m in named["matches"]} == {"customer", "product", "supplier"}
    assert sum(m["offer"] == "accept" for m in counted["matches"]) == 11
    assert "validate_plan counts" in plan_matches.AFTER_LANDING[True]


def test_the_fixture_says_it_is_synthetic_and_carries_no_real_number():
    assert "SYNTHETIC" in O.__doc__ and all(O.orgnr(i + 1, "SE").startswith("9999") for i in range(12))
    assert ingest_plan.on() and all(len(v) > 20 for v in O.ERRORS.values())
