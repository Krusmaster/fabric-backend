"""Round FIX6 (29 December 2026): a table's own row number (Dolibarr's rowid) is no link to another table's row number,
as a bare `id` is none. Every table and row is invented."""
import pytest

from fabric_backend import gated_pack_demos, server
from fabric_backend.browser_check import _sqlite_source
from fabric_backend.infer import _BARE_KEYS, _ROW_IDS, _ROW_NUMBERS, plan


def _rows(tables: dict):
    src = _sqlite_source("sample", "alpha", "data", tables, "made-up rows")
    return server._hosted_plan(src.schema, None, None, src.execute)


def _links(p):
    return {(r.source, "+".join(r.source_cols), r.target, r.rule) for r in p.relationships}


def _asked(p):
    return {(x["source"], "+".join(x["source_cols"]), x["target"]) for x in p.proposed if "target" in x}


def _two(name, few=3, many=6, value=lambda n: n):
    """Two unrelated tables, each numbered from 1 in a key called `name`."""
    return {"bricks": ([name, "colour"], [(value(n), f"c{n % 2}") for n in range(1, few + 1)]),
            "songs": ([name, "tone"], [(value(n), f"t{n % 2}") for n in range(1, many + 1)])}


def test_dolibarrs_rowid_links_nothing_and_every_other_key_and_link_is_as_before():
    s, execute = gated_pack_demos.dolibarr_sqlite()
    p = server._hosted_plan(s, None, None, execute)
    assert not [x for x in _links(p) if x[1] == "rowid"] and not [x for x in _asked(p) if x[1] == "rowid"]
    assert len(p.keys) == 9 and p.keys["llx_facture"] == (["rowid"], "K6")          # still each table's key


@pytest.mark.parametrize("name", sorted(_ROW_NUMBERS) + ["row_id", "RecId", "ROW_NO", "id"])
def test_equal_row_numbers_are_neither_linked_nor_proposed(name):
    p = _rows(_two(name))
    assert _links(p) == set() and _asked(p) == set() and len(p.keys) == 2


@pytest.mark.parametrize("name", sorted(_ROW_IDS))
def test_two_keys_named_as_a_row_in_whole_numbers_are_asked_about(name):
    p = _rows(_two(name))
    assert _links(p) == set() and ("bricks", name, "songs") in _asked(p)
    assert "a name any table's own number has" in next(x["reason"] for x in p.proposed if x["source"] == "bricks")


def test_one_id_for_a_row_in_two_tables_still_links_them():
    p = _rows(_two("sys_id", value=lambda n: f"{n:032x}"))                           # text, the same id wherever the row is
    assert ("bricks", "sys_id", "songs", "R6") in _links(p)


def test_a_named_reference_to_a_table_keyed_by_a_row_number_still_links():
    p = _rows({"customers": (["rowid", "city"], [(1, "x"), (2, "y"), (3, "x")]),
               "visits": (["rowid", "customer_id"], [(n, n % 3 + 1) for n in range(1, 7)])})
    assert _links(p) == {("visits", "customer_id", "customers", "R6")} or _links(p) == {("visits", "customer_id", "customers", "R1")}


def test_a_column_named_as_another_tables_key_still_links_when_it_is_no_row_number():
    p = _rows({"members": (["uid", "city"], [(1, "x"), (2, "y"), (3, "x")]),
               "posts": (["post_id", "uid"], [(n, n % 3 + 1) for n in range(1, 7)])})
    assert ("posts", "uid", "members") in {x[:3] for x in _links(p)}


def test_by_names_alone_a_row_number_points_nowhere():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("dbo", "bricks", "rowid", "int", 1), ("dbo", "songs", "song_id", "int", 1), ("dbo", "songs", "rowid", "int", 2)], schema="dbo")
    assert _links(plan(s, keys={"bricks": ["rowid"], "songs": ["song_id"]})) == set()


def test_the_three_lists_do_not_overlap():
    assert not _BARE_KEYS & _ROW_NUMBERS and not _ROW_IDS & (_BARE_KEYS | _ROW_NUMBERS)
