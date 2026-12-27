"""REPAMT1: the amounts on the report draft (report_amounts.py, KRUSGRAPH_REPORT_AMOUNTS), checked against known totals: the
synthetic Alpha AB (fixtures/one_company.py), the shop and the SAP demos. The visuals' figures are worked out from the drafted
DAX by fixtures/dax_eval.py over the fixture's rows; Power BI is not run and no Fabric endpoint is called."""
import json
from collections import defaultdict
from decimal import Decimal as D

import pytest

from fabric_backend import infer, model_compare, report, report_amounts as RA, semantic_model
from fabric_backend.dialects import TSQL
from fixtures import one_company as O
from fixtures.dax_eval import Model
from test_create_report import _fields, schema_errors


def _model(s, execute, schema):
    p = infer.plan(s, execute=execute, profile=True)
    info = dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema=schema, schemas_enabled=True)
    return model_compare.from_tmdl(semantic_model.draft(p, info, "m")["parts"])


def _rows(s, execute):
    return {t.name: list(execute(f"SELECT * FROM {TSQL.table(s.schema, t.name)}")) for t in s}


@pytest.fixture(scope="module")
def alpha():
    """{schema: (model, evaluator)} of Alpha AB's sources, with the packs of the example switched on."""
    mp = pytest.MonkeyPatch()
    for name in O.SWITCHES:
        mp.setenv(name, "1")
    out = {}
    try:
        for schema in ("fortnox", "bc", "crm", "bank", "peppol", "sie"):
            s, ex = O.sqlite((schema,))
            m = _model(s, ex, schema)
            out[schema] = (m, Model(m, _rows(s, ex)))
    finally:
        mp.undo()
    return out


def _cards(m, ev):
    return {v["title"]: ev.measure(v["measure"]) for v in RA.page(m)["visuals"] if v["type"] == "card"}


def _table(m, ev, title):
    v = next(v for v in RA.page(m)["visuals"] if v["type"] == "tableEx" and v["title"].startswith(title))
    return [ev.by(x, v["categories"]) for x in v["measures"]]


# ------------------------------------------------------------------------------------------------ Alpha AB
def test_fortnox_invoices_and_payments_have_their_known_totals_credits_taken_away(alpha):
    m, ev = alpha["fortnox"]
    t = O.truth()
    cards = _cards(m, ev)
    assert cards["Invoices, Net"] == t["invoiced_net"] and cards["Invoicepayments, Amount"] == t["received"]
    assert cards["Supplierinvoicepayments, Amount"] == t["paid_out"] and cards["Supplierinvoices, Total"] == D("8925.00")
    net, vat, total = _table(m, ev, "Invoices: Net")
    assert net == {("SEK",): t["invoiced_net"]} and total[("SEK",)] == net[("SEK",)] + vat[("SEK",)]
    bar = next(v for v in RA.page(m)["visuals"] if v["type"] == "clusteredBarChart")
    got = {f"C{k[0]}": v for k, v in ev.by(bar["measure"], [bar["category"]]).items()}
    got["C3"] += got.pop("C11")                                        # the planted duplicate: one customer on two numbers
    assert got == t["invoiced_net_per_customer"]                       # no total repeated by the join


def test_business_central_order_lines_have_their_known_total_and_the_line_without_an_order_is_apart(alpha):
    """SALES_HEADER.CURRENCY_CODE is '' for the company's own currency, as in Business Central. One line (240.00) has no
    order, so its currency is not known: the card has no figure until that currency is chosen, and the page says why."""
    m, ev = alpha["bc"]
    page = RA.page(m)
    card = next(v for v in page["visuals"] if v["type"] == "card")
    assert card["title"] == "Sales line, AMOUNT" and card["measure"]["spec"]["guards"] == [("SALES_HEADER", "CURRENCY_CODE")]
    assert ev.measure(card["measure"], {("SALES_HEADER", "CURRENCY_CODE"): ""}) == O.truth()["order_net"]
    assert ev.measure(card["measure"]) is None and any("a line's header is missing" in n for n in page["notes"])
    bar = next(v for v in page["visuals"] if v["type"] == "clusteredBarChart")
    by = ev.by(bar["measure"], [bar["category"]])
    assert by.pop((None,)) == D("240.00") and sum(by.values()) == O.truth()["order_net"]


def test_lines_of_orders_in_two_currencies_are_never_one_figure(alpha):
    """The guard the line's amount lacked before: its currency is on the order, whose key has another name there (NO)."""
    m, ev = alpha["bc"]
    rows = {**ev.rows, "SALES_HEADER": [{**r, "CURRENCY_CODE": "EUR"} if i < 2 else r for i, r in enumerate(ev.rows["SALES_HEADER"])]}
    two = Model(m, rows)
    card = next(v for v in RA.page(m)["visuals"] if v["type"] == "card")["measure"]
    eur = two.measure(card, {("SALES_HEADER", "CURRENCY_CODE"): "EUR"})
    assert two.measure(card) is None and eur == sum(D(str(r["AMOUNT"])) for r in rows["SALES_LINE"]
                                                    if r["DOCUMENT_NO"] in {h["NO"] for h in rows["SALES_HEADER"][:2]})


def test_a_ledger_is_shown_per_account_and_never_as_one_total(alpha):
    for schema, title, table in (("bc", "G l entry", "G_L_ENTRY"), ("sie", "Sie transaction", "SIE_TRANSACTION")):
        m, ev = alpha[schema]
        page = RA.page(m)
        assert not [v for v in page["visuals"] if v["type"] == "card" and v["measure"]["table"] == table]
        assert any("sums to zero" in n for n in page["notes"])
        want = defaultdict(D)
        for r in ev.rows[table]:
            want[r["G_L_ACCOUNT_NO" if schema == "bc" else "ACCOUNT_NO"]] += D(str(r["AMOUNT"])).quantize(D("0.01"))
        (got,) = _table(m, ev, title)
        assert {k[0]: v for k, v in got.items()} == dict(want) and sum(got.values()) == 0
        assert all(k[1] for k in got)                                  # the account's name beside its number


def test_salesforce_shows_the_amount_per_stage(alpha):
    m, ev = alpha["crm"]
    (by,) = _table(m, ev, "Opportunity")
    assert by[("Closed Won",)] == O.truth()["won"] and _cards(m, ev) == {"Opportunity, Amount": sum(by.values())}
    assert "Opportunity: the total covers every Opportunity.StageName." in RA.page(m)["notes"]
    assert not report.visuals(m)["visuals"]                            # the first page is empty on this model


def test_the_bank_files_are_never_added_together(alpha):
    m, ev = alpha["bank"]
    page = RA.page(m)
    assert not [v for v in page["visuals"] if v["type"] in ("card", "clusteredBarChart")]
    (by,) = _table(m, ev, "Bank entry: SIGNED_AMOUNT")
    assert sorted(by.values()) == [D("11931.25"), D("12387.50"), D("21418.75")]
    plain = m["tables"]["BANK_ENTRY"]["measures"]["Total SIGNED_AMOUNT"]
    assert ev.measure({"expression": plain["expression"]}) is None     # three files of the same bookings: no figure at all


def test_peppol_credit_notes_are_taken_away_and_five_amounts_are_not_ranked(alpha):
    m, ev = alpha["peppol"]
    cards = _cards(m, ev)
    assert cards["TAX_INCLUSIVE_AMOUNT"] == D("8925.00") and len(cards) == 4
    assert "TAX_AMOUNT" not in cards
    assert any("which one a report should use is yours to say" in n for n in RA.page(m)["notes"])
    assert not [v for v in RA.page(m)["visuals"] if "PEPPOL_INVOICE_LINE" in json.dumps(v["fields"])]


def test_no_dimension_is_an_organisation_number_a_check_or_personal_data(alpha, monkeypatch):
    from fabric_backend import privacy
    from fabric_backend.cross_match import identifier_of
    monkeypatch.setenv("KRUSGRAPH_SIE4", "1")
    monkeypatch.setenv("KRUSGRAPH_BANK_FILES", "1")
    pack = {("SIE_TRANSACTION", "COMPANY_ID"), ("SIE_TRANSACTION", "TEXT"), ("SIE_VOUCHER", "TEXT"), ("SIE_COMPANY", "ORGNR"),
            ("BANK_COUNTERPARTY", "ORG_NUMBER"), ("BANK_TRANSACTION", "REMITTANCE_TEXT"), ("BANK_ENTRY", "ADDITIONAL_INFO")}
    assert pack <= RA._personal(alpha["sie"][0]) | RA._personal(alpha["bank"][0])      # what the packs name (round HARDEN1)
    for m, _ev in alpha.values():
        page, private = RA.page(m), RA._personal(m)
        for v in page["visuals"]:
            for f in v["fields"]:
                if f not in ("G_L_ACCOUNT[NAME]", "SIE_ACCOUNT[NAME]"):       # "account" + "name": the chart of accounts, not a person
                    assert not any(f == f"{t}[{c}]" for t, c in private), f
            for t, c in [v["category"]] if v["type"] in ("clusteredBarChart",) else []:
                assert not identifier_of(c) and privacy.classify(t, c) is None and "CHECK" not in c.upper(), (t, c)


# ------------------------------------------------------------------------------------------------ the demos
def _demo(name):
    from fabric_backend import browser_check, sap_demo, sap_demo36
    from fabric_backend.platforms.local import sample_source
    if name in ("sap_sd", "sap_mm"):
        s, _ = browser_check._source(name, None, "")
        return s.schema, s.execute
    if name == "shop":
        s = sample_source()
        return s.schema, s.execute
    got = {"sap_demo": sap_demo, "sap_demo36": sap_demo36}[name].sqlite()
    return got[0], got[1]


@pytest.fixture(params=["sap_sd", "sap_mm", "sap_demo", "sap_demo36"])
def sap(request, monkeypatch):
    for name in O.SWITCHES:
        monkeypatch.delenv(name, raising=False)
    s, ex = _demo(request.param)
    m = _model(s, ex, "sap")
    return request.param, m, Model(m, _rows(s, ex))


def test_each_sap_amount_is_its_own_tables_sum_per_currency(sap):
    name, m, ev = sap
    page = RA.page(m)
    amounts = [v for v in page["visuals"] if v["type"] == "tableEx"]
    assert amounts
    for v in amounts:
        for x in v["measures"]:
            s = x["spec"]
            (ct, cc), = s["guards"]                                    # one currency column each
            want = defaultdict(D)
            for r in ev.rows[s["table"]]:
                if r[s["column"]] is not None:
                    want[(ev.seen(s["table"], r, ct) or {}).get(cc)] += D(str(r[s["column"]]))
            for cur, total in want.items():
                assert ev.measure(x, {(ct, cc): cur}) == total, (name, s, cur)
                at = v["categories"].index((ct, cc))                   # and the table's rows of that currency add up to it
                assert sum(f for k, f in ev.by(x, v["categories"]).items() if k[at] == cur) == total
            if len(want) > 1:
                assert ev.measure(x) is None                           # several currencies are never one figure


def test_the_sap_header_amount_is_drawn_once(sap):
    name, m, _ev = sap
    drawn = {x["measure"]["table"].upper().split("_")[-1] for x in RA.page(m)["visuals"] if x["type"] == "card"}
    assert not {"VBAP", "VBRP"} & drawn
    if name == "sap_mm":
        assert any("EKBE.VGABE are not added" in n for n in RA.page(m)["notes"]) and "EKBE" not in drawn


def test_the_shop_order_amount(monkeypatch):
    s, ex = _demo("shop")
    m = _model(s, ex, "shop")
    ev = Model(m, _rows(s, ex))
    want = sum(D(str(r["a"])) for r in ex("SELECT i.quantity * p.list_price AS a FROM shop.order_items i JOIN shop.products p ON p.product_id = i.product_id")).quantize(D("0.01"))
    assert _cards(m, ev) == {"Order amount": want} and want > 0
    page = RA.page(m)
    assert [v["type"] for v in page["visuals"]] == ["card", "clusteredColumnChart", "clusteredBarChart", "tableEx"]
    for v in page["visuals"][2:]:
        assert sum(ev.by(v["measure"], [v["category"]]).values()) == want
    assert page["notes"] == ["No currency column was found for order_items: the amounts are added as stored."]


# ------------------------------------------------------------------------------------------------ the parts
def _parts(m, monkeypatch, on):
    monkeypatch.setenv(RA.SWITCH, "1") if on else monkeypatch.delenv(RA.SWITCH, raising=False)
    return report.definition_parts(m, "11111111-1111-1111-1111-111111111111", model_name="alpha_model", created="27 December 2026")


def test_off_the_report_is_as_before_and_on_the_first_page_is_the_same(alpha, monkeypatch):
    for schema, (m, _ev) in alpha.items():
        off, on = _parts(m, monkeypatch, False), _parts(m, monkeypatch, True)
        assert "amounts" not in off and "pages" not in off and len(json.loads(off["parts"]["definition/pages/pages.json"])["pageOrder"]) == 1
        first = {k: v for k, v in off["parts"].items() if k != "definition/pages/pages.json"}
        if off["visuals"]:
            assert first.items() <= on["parts"].items() and on["pages"] == 2 and on["visuals"][:len(off["visuals"])] == off["visuals"]
        else:
            assert on["pages"] == 1 and on["visuals"], schema          # bank files and Salesforce: the page is not empty


def test_every_part_follows_microsofts_schemas_and_names_only_what_the_model_has(alpha, monkeypatch):
    for m, _ev in alpha.values():
        on = _parts(m, monkeypatch, True)
        for path, text in on["parts"].items():
            if not path.startswith("StaticResources/"):
                assert schema_errors(json.loads(text)) == [], path
        for path, text in on["parts"].items():
            for kind, table, name in _fields(json.loads(text)) if path.endswith("visual.json") else []:
                assert name in m["tables"][table]["measures" if kind == "Measure" else "columns"], (path, table, name)
        order = json.loads(on["parts"]["definition/pages/pages.json"])
        assert order["activePageName"] == order["pageOrder"][0] and {p.split("/")[2] for p in on["parts"] if p.endswith("page.json")} == set(order["pageOrder"])


def test_the_page_stays_inside_its_frame_and_no_text_is_cut(alpha):
    for m, _ev in alpha.values():
        vs = [{"type": "title", "title": "Amounts", "text": "Amounts", "fields": []}, *RA.page(m)["visuals"], {"type": "footnote", "text": "x", "fields": []}]
        at = RA.positions(vs)
        boxes = [(p["x"], p["y"], p["x"] + p["width"], p["y"] + p["height"]) for p in at]
        assert all(x >= 0 and y >= 0 and r <= report.PAGE_W and b <= report.PAGE_H for x, y, r, b in boxes)
        for i, a in enumerate(boxes):
            assert not [b for b in boxes[i + 1:] if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
        assert [p for v, pos in zip(vs, at) for p in report.text_problems(v, pos)] == []


def test_a_model_without_an_amount_says_so(monkeypatch):
    m = {"tables": {"t": {"columns": {"id": {"name": "id", "data_type": "int64", "is_key": True}},
                          "measures": {"Rows in t": {"expression": "COUNTROWS('t')", "format_string": "#,0"}}}}, "relationships": []}
    on = _parts(m, monkeypatch, True)
    assert on["amounts"] == {"drawn": 0, "left_out": [], "notes": ["The model has no amount measure that can be drawn."]}


def test_a_measure_someone_wrote_is_not_guessed_at():
    for e in ("SUM('a'[x]) / 2", "CALCULATE(SUM('a'[x]), 'a'[y] = 1)", "IF(HASONEVALUE('a'[c]), AVERAGE('a'[x]))", ""):
        assert RA.parse(e) is None
    assert RA.parse("IF(HASONEVALUE('a b'[c]) && HASONEVALUE('d'[e]]f]), SUM('it''s'[x]))") == {
        "form": "sum", "table": "it's", "column": "x", "guards": [("a b", "c"), ("d", "e]f")]}


def test_the_build_drafts_the_same_page_and_the_read_back_agrees_with_it(monkeypatch):
    """workload_api._report_on_draft (a report on the model of the same build), and verify_build's comparison of two pages."""
    from fabric_backend import verify_build, workload_api
    s, ex = _demo("shop")
    p = infer.plan(s, execute=ex, profile=True)
    answer = semantic_model.draft(p, dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema="shop", schemas_enabled=True), "m")
    monkeypatch.delenv(RA.SWITCH, raising=False)
    off = workload_api._report_on_draft(answer, "m", "r")["report"]
    monkeypatch.setenv(RA.SWITCH, "1")
    on = workload_api._report_on_draft(answer, "m", "r")["report"]
    assert off["pages"] == 1 and "amounts" not in off and on["pages"] == 2 and on["amounts"]["drawn"] == 4
    assert on["visuals"][:len(off["visuals"])] == off["visuals"] and all(v["page"] == RA.PAGE for v in on["visuals"][len(off["visuals"]):])
    parts = report.definition_parts(model_compare.from_tmdl(answer["parts"]), "id")["parts"]
    assert verify_build.compare_report(parts, parts)["differences"] == []
