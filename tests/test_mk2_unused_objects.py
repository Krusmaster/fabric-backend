"""MK2 (backlog I-47): a list of unused measures and columns, read from the lakehouse's Files like a CSN file, proposed
for leaving out of the semantic model, the T-SQL views and the gold views, and left out only when the person confirms it
in `confirmed`. Keys and link columns are refused. Measure Killer's own format is pending: its adapter recognises
nothing. OneLake is faked; the rows are the synthetic shop (fabric_backend/seed.py) of the golden tests. Nothing
reaches the network."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest

import golden_support as gs
from fabric_backend import csn_onelake as co, server, unused_objects as uo
from test_golden import SRC, fabric  # noqa: F401  (the synthetic shop workspace)

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "Files/krusgraph/unused"
LIST_CSV = (b"table;column_or_measure;kind;source_tool;reason\n"
            b"customers;country;column;Measure Killer;in no visual of any report\n"
            b"audit_log;happened_at;column;by hand;\n"
            b"orders;customer_id;column;Measure Killer;in no visual\n"
            b"order_items;line_no;column;Measure Killer;in no visual\n"
            b"products;colour;column;by hand;gone\n"
            b"audit_log;Rows in audit_log;measure;Measure Killer;no report uses it\n"
            b"orders;Old margin;measure;Measure Killer;no report uses it\n"
            b"orders;order_date;table;by hand;a typo in kind\n")


class _Resp:
    def __init__(self, status: int, body: bytes = b"", js=None) -> None:
        self.status_code, self._body, self._js = status, body, js

    def json(self):
        return self._js

    def iter_content(self, n):
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]

    def close(self):
        pass


class FakeOneLake:
    """files: {path under the item: bytes}; every call is recorded with its method (only GET exists here)."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files, self.calls = files, []

    def get(self, url, headers=None, timeout=None, stream=False):
        self.calls.append(("GET", url))
        assert headers["Authorization"] == "Bearer lake-token"
        u = urlparse(url)
        q = parse_qs(u.query)
        if q.get("resource") == ["filesystem"]:
            folder = unquote(q["directory"][0])[len(gs.LH) + 1:]
            inside = [p for p in self.files if p.rsplit("/", 1)[0] == folder]
            if not inside:
                return _Resp(404)
            return _Resp(200, js={"paths": [{"name": f"{gs.LH}/{p}", "contentLength": str(len(self.files[p])),
                                             "isDirectory": "false"} for p in inside]})
        rel = unquote(u.path)[len(f"/{gs.WS}/{gs.LH}/"):]
        return _Resp(200, self.files[rel]) if rel in self.files else _Resp(404)


@pytest.fixture
def lake(fabric, monkeypatch):  # noqa: F811
    fake = FakeOneLake({f"{FOLDER}/unused.csv": LIST_CSV, f"{FOLDER}/notes.txt": b"x"})
    monkeypatch.setattr(co, "_http_get", fake.get)
    monkeypatch.setattr(server.auth, "onelake", lambda ctx: "lake-token")
    return fake


def _items(out: dict) -> dict:
    return {x["id"]: x for x in out["left_out_proposed"]["items"]}


# ------------------------------------------------------------------ the input format and the adapters -----------------

def test_the_generic_csv_and_json_forms_read_the_same_rows():
    csv_entries, skipped, why = uo.parse("Files/krusgraph/unused/a.csv", LIST_CSV)
    assert why is None and len(csv_entries) == 7
    assert skipped == [{"file": "Files/krusgraph/unused/a.csv", "row": 8, "why": "kind is table; it is column, measure or model"}]
    rows = [{"table": "customers", "column_or_measure": "country", "kind": "column", "source_tool": "Measure Killer"},
            {"table": "orders", "column_or_measure": "Old margin", "kind": "measure"}]
    for raw in (json.dumps(rows), json.dumps({"adapter": "generic", "objects": rows})):
        entries, skipped, why = uo.parse("Files/krusgraph/unused/a.json", raw.encode())
        assert why is None and not skipped
        assert [e.id for e in entries] == ["customers.country", "orders[Old margin]"]
    comma = b"table,column_or_measure,kind\ncustomers,country,column\n"
    assert [e.id for e in uo.parse("x.csv", comma)[0]] == ["customers.country"]


def test_measure_killer_s_format_is_pending_and_never_guessed():
    mk = uo.ADAPTERS["measure_killer"]
    assert mk.pending and not mk.recognises(["Table", "Measure", "Column", "Name", "Type", "Used"])
    with pytest.raises(NotImplementedError, match="pending"):
        mk.rows("x.csv", [])
    entries, _, why = uo.parse("x.json", json.dumps({"adapter": "measure_killer", "objects": []}).encode())
    assert not entries and "pending" in why
    entries, _, why = uo.parse("x.csv", b"Object;Status\norders;unused\n")
    assert not entries and "not the generic unused-objects format" in why and "pending" in why
    assert "not known" in uo.parse("x.json", b'{"adapter": "other", "objects": []}')[2]


def test_leave_out_entries_are_taken_out_of_confirmed():
    rel = gs.SHIP_TO
    assert uo.split_confirmed(None) == (None, None)
    assert uo.split_confirmed([rel]) == ([rel], None)
    assert uo.split_confirmed([rel, {"leave_out": "all"}]) == ([rel], "all")
    assert uo.split_confirmed([{"leave_out": ["Customers.Country", "orders[Old margin]"]}]) == (None, {"customers.country", "orders[old margin]"})


# ------------------------------------------------------------------ the dry runs --------------------------------------

def test_create_views_lists_the_objects_and_leaves_nothing_out_without_a_yes(lake):
    out = json.loads(server.create_views(**SRC))
    lo = out["left_out_proposed"]
    assert lo["heading"] == "Left out (proposed)" and lo["looked_in"] == FOLDER
    items = _items(out)
    assert set(items) == {"customers.country", "audit_log.happened_at", "audit_log[Rows in audit_log]", "orders[Old margin]"}
    assert {x["status"] for x in items.values()} == {"proposed_exclusion"}
    assert {"file": f"{FOLDER}/unused.csv", "row": 1, "source_tool": "Measure Killer",
            "why": "in no visual of any report"}.items() <= items["customers.country"].items()
    assert items["audit_log.happened_at"]["why"] == "named as unused in the list"
    refused = {x["id"]: x["why"] for x in lo["refused"]}
    assert refused["orders.customer_id"].endswith("needed for a link") and "link" in refused["orders.customer_id"]
    assert refused["order_items.line_no"].startswith("line_no is the key of order_items") and \
        refused["order_items.line_no"].endswith("needed for a link")
    assert [x["id"] for x in lo["not_found"]] == ["products.colour"]
    assert {"file": f"{FOLDER}/notes.txt", "why": "not a .csv or .json file; not opened"} in lo["skipped"]
    assert lo["confirm"]["confirmed"] == [{"leave_out": "all"}]
    sql = json.dumps(out["views"])
    assert "[customers_country]" in sql                                   # nothing left out yet
    assert all(m == "GET" for m, _ in lake.calls)


def test_confirmed_the_columns_leave_the_views_and_the_keys_stay(lake):
    out = json.loads(server.create_views(**SRC, confirmed=[{"leave_out": "all"}]))
    items = _items(out)
    assert items["customers.country"]["status"] == "left_out" and "confirm" not in out["left_out_proposed"]
    sql = json.dumps(out["views"])
    assert "country" not in sql and "customer_id" in sql and "line_no" in sql


def test_only_the_ids_chosen_are_left_out_and_an_unknown_id_is_said(lake):
    out = json.loads(server.create_views(**SRC, confirmed=[gs.SHIP_TO, {"leave_out": ["customers.country", "orders.order_date"]}]))
    items = _items(out)
    assert items["customers.country"]["status"] == "left_out"
    assert items["audit_log.happened_at"]["status"] == "proposed_exclusion"
    assert out["left_out_proposed"]["not_in_list"]["ids"] == ["orders.order_date"]
    sql = json.dumps(out["views"])
    assert "country" not in sql and "[order_date]" in sql


def test_create_gold_views_lists_them_and_leaves_them_out_when_confirmed(lake):
    dry = json.loads(server.create_gold_views(**SRC, name="shop_gold"))
    assert _items(dry)["customers.country"]["status"] == "proposed_exclusion"
    assert "country" in json.dumps(dry["views"])
    yes = json.loads(server.create_gold_views(**SRC, name="shop_gold", confirmed=[{"leave_out": "all"}]))
    assert _items(yes)["customers.country"]["status"] == "left_out"
    assert "country" not in json.dumps(yes["views"]) and "country" not in yes["notebook"]["content"]


def test_create_semantic_model_leaves_out_the_columns_and_the_measure(lake):
    dry = json.loads(server.create_semantic_model(**SRC, name="shop_model_v2"))
    assert "Rows in audit_log" in {m["name"] for m in dry["summary"]["measures"]}
    assert "left_out_measures" not in dry["summary"]
    assert "in_this_model" not in _items(dry)["audit_log[Rows in audit_log]"] and _items(dry)["orders[Old margin]"]["in_this_model"] is False
    chosen = ["audit_log[Rows in audit_log]", "orders[Old margin]", "customers.country"]
    yes = json.loads(server.create_semantic_model(**SRC, name="shop_model_v2", confirmed=[{"leave_out": chosen}]))
    assert "Rows in audit_log" not in {m["name"] for m in yes["summary"]["measures"]}
    assert yes["summary"]["left_out_measures"] == [{"table": "audit_log", "measure": "Rows in audit_log"}]
    items = _items(yes)
    assert items["audit_log[Rows in audit_log]"]["status"] == "left_out" and "in_this_model" not in items["audit_log[Rows in audit_log]"]
    assert items["orders[Old margin]"]["in_this_model"] is False                  # not a measure Krusgraph drafts
    tmdl = "\n".join(v for k, v in yes["parts"].items() if k.startswith("definition/tables/"))
    assert "column country" not in tmdl and "column happened_at" in tmdl and "column customer_id" in tmdl


def test_without_a_list_or_switched_off_the_answers_are_as_before(lake, monkeypatch):
    lake.files.clear()
    assert "left_out_proposed" not in json.loads(server.create_views(**SRC))
    lake.files[f"{FOLDER}/unused.csv"] = LIST_CSV
    monkeypatch.setenv(uo.SWITCH, "0")
    before = len(lake.calls)
    assert "left_out_proposed" not in json.loads(server.create_views(**SRC))
    assert not any(FOLDER in unquote(u) for _, u in lake.calls[before:])


def test_a_leave_out_without_a_list_says_so_and_changes_nothing(lake):
    lake.files.clear()
    out = json.loads(server.create_views(**SRC, confirmed=[{"leave_out": ["customers.country"]}]))
    assert out["left_out_proposed"]["items"] == [] and out["left_out_proposed"]["not_in_list"]["ids"] == ["customers.country"]
    assert "country" in json.dumps(out["views"])


def test_the_tool_listing_did_not_change():
    """No tool and no parameter was added: the read is a file in Files, and the yes goes in `confirmed`."""
    golden = json.loads((ROOT / "tests" / "golden" / "hosted_listing.json").read_text(encoding="utf-8"))["tools"]
    for t in golden:
        assert "leave_out" not in json.dumps(t) and "unused" not in t["name"]


# ------------------------------------------------------------------ the docs ------------------------------------------

def test_the_docs_describe_the_format_and_claim_nothing():
    doc = (ROOT / "docs" / "MODEL-HYGIENE.md").read_text(encoding="utf-8")
    for word in ("column_or_measure", "source_tool", "Files/krusgraph/unused/", "Left out (proposed)", '"leave_out"',
                 "pending", "not been tested with Measure Killer", "needed for a link"):
        assert word in doc, word
    low = doc.lower()
    assert "partner" not in low.replace("no partnership", "") and "endorsed by" not in low.replace("not endorsed by", "")
    for ref in ("plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture/reference/model-hygiene.md",
                "plugin/krusgraph/skills/krusgraph-data-architecture/reference/model-hygiene.md"):
        assert "docs/MODEL-HYGIENE.md" in (ROOT / ref).read_text(encoding="utf-8"), ref
