"""HARDEN1, faster planning for schemas with many tables: the work grows with the number of tables, not with its square.
Counted as Python function calls, never as seconds, so the machine's load does not matter; and the index answers what
asking table by table answers, in the same order."""
from __future__ import annotations

import random
import sys

import pytest

from fabric_backend import graphs, infer
from fabric_backend.name_index import NameIndex
from fabric_backend.schema import Column, Schema, Table

WORDS = ("alpha beta gamma delta order customer invoice item product region store plant vendor batch ledger asset route "
         "shift badge crate").split()


def _schema(tables: dict[str, list[str]]) -> Schema:
    s = Schema(schema="dbo")
    for name, cols in tables.items():
        s.tables[name] = Table(name, [Column(c, "int") for c in cols], schema="dbo")
    return s


def _word(i: int) -> str:
    return WORDS[i % 20] + WORDS[(i // 20) % 20]


SHAPES = {
    "without a key": lambda n: {f"t{i}": ["c"] for i in range(n)},
    "without a key, with a reference's name": lambda n: {f"{_word(i)}_{i}": [f"{WORDS[i % 20]}_key", "line_no", "amount"] for i in range(n)},
    "with a key and references": lambda n: {
        f"{_word(i)}{i}": [f"{_word(i)}{i}_id", f"{_word(i + 1)}{(i + 1) % n}_id", f"ship_{WORDS[i % 7]}_id", "status_code", "name"]
        for i in range(n)},
    "headers and lines": lambda n: {f"{_word(i)}{i}_{'lines' if i % 2 else 'head'}": [f"{_word(i)}{i - i % 2}_id", "line_no", "sku_code"]
                                    for i in range(n)},
    "junctions": lambda n: {**{f"{_word(i)}{i}": ["id", "x"] for i in range(n // 2)},
                            **{f"j_{i}": [f"{_word(i)}{i}_id", f"{_word((i + 1) % (n // 2))}{(i + 1) % (n // 2)}_id"] for i in range(n // 2)}},
    "abbreviations": lambda n: {f"customer_{i}": ["id", "cust_key", "name"] for i in range(n)},
}


def _calls(run) -> int:
    n = 0

    def count(frame, event, arg):
        nonlocal n
        n += event in ("call", "c_call")
    before = sys.getprofile()
    sys.setprofile(count)
    try:
        run()
    finally:
        sys.setprofile(before)
    return n


@pytest.mark.parametrize("shape", SHAPES)
def test_four_times_the_tables_take_about_four_times_the_work(shape):
    infer.plan(_schema(SHAPES[shape](8)))                             # the packs are read and cached before the count
    small, large = (_calls(lambda n=n: infer.plan(_schema(SHAPES[shape](n)))) for n in (100, 400))
    assert large < 6 * small, (shape, small, large)                   # 4 when it follows the tables, 16 when their square


def test_tables_without_a_link_cost_the_centrality_nothing_each():
    def run(n):
        names = [f"t{i}" for i in range(n)]
        graphs.betweenness(names, {v: [] for v in names})
    assert _calls(lambda: run(400)) < 6 * _calls(lambda: run(100))


@pytest.mark.parametrize("seed", range(40))
def test_the_index_answers_as_asking_every_table_does(seed):
    r = random.Random(seed)
    ends = ["", "s", "_header", "_lines", "Items", "_dim"]
    names = list(dict.fromkeys("_".join(r.sample(WORDS + ["cust", "kund", "sales"], r.choice([1, 1, 2]))) + r.choice(ends)
                               for _ in range(r.randint(1, 25))))
    index = NameIndex(names)
    asked = WORDS + ["cust", "custo", "kund", "inv", "prod", "salesorder", "orderitem", "nothing"]
    for w in asked:
        assert index.abbreviated(w) == [t for t in names if infer._abbreviates(w, t)], w
        assert index.answering([w]) == [t for t in names if w in infer._bases(t)], w
        for t in names[:5]:
            assert index.names_another(w, t, synonyms=False) == any(w in infer._bases(o) for o in names if o != t)
            assert index.names_another(w, t) == any(w in infer._bases(o) | infer._canon_bases(o) for o in names if o != t)


def test_the_first_table_named_still_wins_where_several_could():
    """The order of the schema decides between tables that answer to one word, as before."""
    a = {"customers": ["customer_id"], "kunder": ["customer_id", "namn"], "orders": ["order_id", "customer_id"]}
    for order in (["customers", "kunder", "orders"], ["orders", "kunder", "customers"]):
        p = infer.plan(_schema({t: a[t] for t in order}))
        assert [(r.source, r.target) for r in p.relationships if r.source == "orders"] == [("orders", "customers")]
