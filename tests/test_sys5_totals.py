"""SYS5: the suggested sums of the five systems against an answer key, on invented rows with planted errors (card3_demos).
The measures are the engine's own (semantic_model.draft, and draft_on_gold over the rows its gold views give in SQLite); the
answer key is worked out from the story, not from the engine. The DAX is read by the small evaluator below, not by Fabric."""
from __future__ import annotations

import re
from decimal import Decimal as D

import pytest

from fabric_backend import card3_demos as demo, evidence, gold, ingest_plan as ip, multi_system_demo, semantic_model as sm, source_cards3 as S
from fabric_backend.infer import plan as infer_plan

INFO = {"item_kind": "Lakehouse", "item_name": "invented"}
COLUMN = r"'([^']+)'\[([^\]]+)\]"


@pytest.fixture(autouse=True)
def switched(monkeypatch):
    monkeypatch.setenv(S.FLAG, "1")


def _short(t: str) -> str:
    return t.rsplit(".", 1)[-1]


class Dax:
    """IF, SWITCH, SUM, SUMX, RELATED, HASONEVALUE, UPPER, COUNTROWS, && and comparisons: the forms these measures have."""

    def __init__(self, rows: dict, links: list[tuple]):
        self.rows, self.links = rows, links

    def _related(self, row: dict, table: str, target: str, column: str, seen=()):
        for src, cols, tgt, keys in self.links:
            if src == table and tgt not in seen:
                hit = next((r for r in self.rows[tgt] if all(r[k] == row[c] for c, k in zip(cols, keys))), None)
                if hit is not None:
                    got = (hit[column],) if tgt == target else self._related(hit, tgt, target, column, (*seen, table))
                    if got:
                        return got
        return ()

    def value(self, expression: str, table: str, where: dict):
        text = re.sub(rf"HASONEVALUE\({COLUMN}\)", r'ONE("\1", "\2")', expression)
        text = re.sub(rf"\bSUM\({COLUMN}\)", r'TOTAL("\1", lambda r: V(r, "\1", "\2"))', text)
        text = re.sub(r"\bSUMX\('([^']+)',", r'TOTAL("\1", lambda r:', text)
        text = re.sub(rf"RELATED\({COLUMN}\)", r'REL(r, "\1", "\2")', text)
        text = re.sub(COLUMN, r'V(r, "\1", "\2")', text)
        text = re.sub(r"\bIF\(", "IF_(", text).replace("&&", " and ").replace("<>", "!=")
        text = re.sub(r"(?<![<>!=])=(?!=)", "==", text)
        here = lambda t: [r for r in self.rows[t] if t != table or all(r[k] == v for k, v in where.items())]
        num = lambda v: D(v) if isinstance(v, int) and not isinstance(v, bool) else v

        def switch(x, *rest):
            for k, v in zip(rest[::2], rest[1::2]):
                if x == k:
                    return v
            return rest[-1] if len(rest) % 2 else None
        return eval(text, {"__builtins__": {},                               # the engine's own text over invented rows
            "ONE": lambda t, c: len({r[c] for r in here(t)}) == 1,
            "TOTAL": lambda t, f: sum((x for r in here(t) if (x := f(r)) is not None), D(0)),
            "V": lambda r, t, c: num(r[c]) if r[c] is not None else (D(0) if re.search(r"amount|total|net|fee|qty|debit|credit", c, re.I) else None),
            "REL": lambda r, t, c: num((self._related(r, table, t, c) or (None,))[0]),
            "IF_": lambda a, b, c=None: b if a else c, "SWITCH": switch, "UPPER": lambda s: str(s).upper()})


def _source(schema: str):
    s, execute = demo.sqlite(schema)
    p = infer_plan(s)
    v = evidence.validate(p, execute)
    m = sm.draft(p, INFO, validation=v)["summary"]["measures"]
    rows = {t: [dict(zip(cols, r)) for r in rs] for t, (cols, _, rs) in demo.BUILD[schema]().items()}
    links = [(_short(r.source), r.source_cols, _short(r.target), r.target_cols) for r in p.relationships]
    return m, Dax(rows, links)


def _gold(schema: str):
    s, execute = demo.sqlite(schema)
    p = infer_plan(s)
    g = gold.spec(p, INFO, dimensions=True)
    m = sm.draft_on_gold(p, INFO, g, validation=evidence.validate(p, execute))["summary"]["measures"]
    silver = multi_system_demo.sqlite(data={"silver": demo.BUILD[schema]()})[1]                # as if silver held the rows unchanged
    rows = {}
    for view in g["views"]:
        got = gold.run_select(view, g, silver)
        kinds = {c["as"]: next(x.data_type for x in p.schema[c["table"]].columns if x.name == c["column"]) for c in view["columns"]}
        rows[_short(view["name"])] = [{k: D(str(x)) if x is not None and kinds.get(k, "").startswith("decimal") else x for k, x in r.items()} for r in got]
    return m, Dax(rows, [])


def _of(measures: list[dict], table: str, column: str) -> dict:
    hit = [m for m in measures if _short(m["table"]) == table and f"[{column}]" in m["expression"].split("*")[0].split("/")[0]
           and not m["expression"].startswith("CALCULATE") and " by " not in m["name"]]
    assert len(hit) == 1, (table, column, [(m["name"], m["expression"][:80]) for m in measures if _short(m["table"]) == table])
    return hit[0]


@pytest.mark.parametrize("schema,build", [(s, _source) for s in demo.SCHEMAS] + [(s, _gold) for s in demo.SCHEMAS if s != "adyen"],
                         ids=lambda x: getattr(x, "__name__", x))
def test_every_total_is_the_answer_keys(schema, build):
    measures, dax = build(schema)
    for s, table, column, where, want in demo.ANSWER:
        if s == schema:
            m = _of(measures, table, column)
            assert dax.value(m["expression"], table, where) == want, (table, column, where, m["expression"][:400])


def test_adyens_two_tables_give_no_gold_view_and_the_answer_says_why():
    g = gold.spec(infer_plan(demo.sqlite("adyen")[0]), INFO, dimensions=True)
    why = g["no_fact"]
    assert g["views"] == [] and g["dimension_views"] == [] and (why["tables"], why["keyed"], why["links"]) == (2, 0, 0)
    assert "Gold will hold 0 views: no table has a key" in why["words"] and why["why"] and why["fix"]


@pytest.mark.parametrize("schema", demo.SCHEMAS)
def test_the_plain_sum_is_wrong_and_no_measure_is_it(schema):
    measures, _ = _source(schema)
    for s, table, column, wrong, why in demo.TRAPS:
        if s == schema:
            cols, _, rows = demo.BUILD[s]()[table]
            assert sum(r[cols.index(column)] or 0 for r in rows) == wrong, why
            assert _of(measures, table, column)["expression"] != f"SUM('{table}'[{column}])"


@pytest.mark.parametrize("schema,table,column", [("odoo", "account_move", "amount_untaxed"), ("stripe", "charges", "amount"),
                                                 ("adyen", "notification_items", "amount_value")])
def test_two_currencies_give_no_total(schema, table, column):
    measures, dax = _source(schema)
    assert dax.value(_of(measures, table, column)["expression"], table, {}) is None


@pytest.mark.parametrize("schema", ["odoo", "dolibarr"])
def test_the_header_joined_to_its_lines_doubles(schema):
    """The mistake a hand-written join makes: the invoice's total once per line."""
    t = demo.BUILD[schema]()
    head, line, key, total = {"odoo": ("account_move", "account_move_line", "move_id", "amount_untaxed"),
                              "dolibarr": ("llx_facture", "llx_facturedet", "fk_facture", "total_ht")}[schema]
    amount = {r[0]: r[t[head][0].index(total)] for r in t[head][2]}
    joined = sum(amount[r[t[line][0].index(key)]] for r in t[line][2])
    assert abs(joined) > abs(sum(amount.values()))


def test_a_payout_is_the_net_of_its_balance_transactions_and_of_no_single_invoice():
    t = demo.stripe()
    cols, _, rows = t["balance_transactions"]
    net = {k: sum(r[cols.index("net")] for r in rows if (r[cols.index("type")] == "payout") == k) for k in (True, False)}
    payout = t["payouts"][2][0][1]
    assert net[False] == payout == -net[True] and payout not in {r[6] for r in t["invoices"][2]} | {r[1] for r in t["charges"][2]}


def test_minor_units_per_provider():
    assert [S.decimals("stripe", c) for c in ("sek", "JPY", "KWD", "ISK")] == [2, 0, 3, 2]
    assert [S.decimals("adyen", c) for c in ("EUR", "jpy", "CLP", "IDR")] == [2, 0, 2, 0]


def test_no_code_or_rank_is_offered_as_a_sum():
    for schema in demo.SCHEMAS:
        for m in _source(schema)[0] + ([] if schema == "adyen" else _gold(schema)[0]):
            assert not re.search(r"SUM\('[^']+'\[(\w*_)?(fk_\w+|entity|customer_rank|supplier_rank|is_company|active|rounding|decimal_places|created|arrival_date|"
                                 r"available_on)\]\)", m["expression"]), m["expression"]


@pytest.mark.parametrize("build", [_source, _gold], ids=lambda f: f.__name__)
def test_the_sum_says_which_way_dolibarrs_deposits_count(build):
    """A setting in the installation decides, so nothing is assumed in silence: the sum says it counts them, and the card asks."""
    measures, dax = build("dolibarr")
    for table in ("llx_facture", "llx_facturedet"):
        assert "(type 3) are counted as revenue" in (why := _of(measures, table, "total_ht")["why"]) and "FACTURE_DEPOSITS_ARE_JUST_PAYMENTS" in why
    m = _of(measures, "llx_facture", "total_ht")["expression"]
    assert dax.value(m, "llx_facture", {}) - dax.value(m, "llx_facture", {"type": 3}) == D(9750)      # the answer where the setting is on
    asked = ip.build("Revenue per customer from Dolibarr")["systems"][0]["questions"]
    assert any("FACTURE_DEPOSITS_ARE_JUST_PAYMENTS" in str(q) for q in asked)
