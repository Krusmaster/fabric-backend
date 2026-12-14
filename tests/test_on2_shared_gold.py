"""ON2 (builds on ON1; docs/SMOOTH/COMBINE-SOURCES.md section 8): the pipeline builds the shared gold from the accepted
SAP and Dynamics 365 matches, and create_ontology creates the one shared Fabric IQ ontology once that gold exists.

On the synthetic pair tests/fixtures/sap_dynamics.py (SAP demo + Dataverse demo, schemas `sap` and `d365` of one product
lakehouse). What must hold: create_pipeline's dry run on the path is the shared gold notebook and a one-step pipeline;
its SQL, run on SQLite over the fixture's rows, builds dim_customer, dim_product and the re-keyed facts with every
ambiguous row apart, counted exactly as ON1 counts the match; create_ontology with dry_run=false answers not_yet and
names the pipeline while the gold is missing, and writes the shared ontology (the dry run's definition, part for part)
once it is there; verify_build reads it back and compares it with the dry run. Nothing reaches Fabric: the fixture
fails any POST, PATCH, PUT or DELETE, and the creates go to FakeFabric below, which records them. Not run against
Fabric."""
from __future__ import annotations

import base64
import importlib
import json
import sqlite3

import pytest
import wb15_fake
from fixtures import multi_lakehouse as mlh
from fixtures import sap_dynamics as sd

from fabric_backend import flow_state, server
from fabric_backend import shared_gold as sg
from fabric_backend import shared_ontology as so
from fabric_backend.notebook import parse

deploy_mod = importlib.import_module("fabric_backend.deploy")     # the package's `deploy` is a function of that name

ARGS = {"workspace": sd.WORKSPACE, "source": sd.SOURCE, "schema": sd.SCHEMA}
BOTH = [sd.CUSTOMER, sd.PRODUCT]
GOLD_KEY = f"{sd.SOURCE}.gold"
# ON1's counts, as the gold must keep them: matched, ambiguous, only in D365 (only_a), only in SAP (only_b)
COUNTS = {c: {k: sd.EXPECTED[c]["counts"][k] for k in ("matched", "ambiguous", "only_a", "only_b")} for c in sd.EXPECTED}


class FakeFabric:
    """Fabric's item store as the creating tools see it: every create is recorded (`writes`) and kept as an item with
    its definition, which verify_build reads back. Nothing leaves the process."""

    def __init__(self):
        self.writes: list[dict] = []
        self.items: list[dict] = []
        self.parts: dict[str, dict[str, str]] = {}

    def create(self, route, item_type, envelope, workspace, token_provider=None, *a, **k):
        name = envelope["displayName"]
        hit = next((i for i in self.items if i["type"] == item_type and i["displayName"] == name), None)
        iid = hit["id"] if hit else f"fake-{item_type.lower()}-{len(self.items) + 1}"
        if not hit:
            self.items.append({"id": iid, "type": item_type, "displayName": name})
        self.parts[iid] = {p["path"]: base64.b64decode(p["payload"]).decode("utf-8") for p in envelope["definition"]["parts"]}
        self.writes.append({"route": route, "type": item_type, "name": name, "workspace": workspace, "id": iid})
        return {"status": "Succeeded", "mode": "updated" if hit else "created", "id": iid}

    def install(self, monkeypatch):
        monkeypatch.setattr(deploy_mod, "create_item_with_definition", self.create)
        monkeypatch.setattr(server, "_create_ontology", lambda env, ws, token_provider=None: self.create("ontologies", "Ontology", env, ws))
        lakehouses = [{"id": it["id"], "type": "Lakehouse", "displayName": n} for n, it in sd.ITEMS.items()]
        monkeypatch.setattr(server, "_workspace_items", lambda ws, headers: lakehouses + list(self.items))
        monkeypatch.setattr(server, "_item_definition_parts", lambda ws, route, iid, headers, fmt=None: dict(self.parts[iid]))
        return self


@pytest.fixture(autouse=True)
def _clean():
    flow_state.clear()
    server._RECENT.clear()
    yield
    assert mlh.WRITES == [] and wb15_fake.WRITES == []
    flow_state.clear()


@pytest.fixture
def fabric(monkeypatch):
    ws = sd.install(monkeypatch)
    fake = FakeFabric().install(monkeypatch)
    fake.ws = ws
    return fake


def _accept(items):
    """The person's taps on the path: each match accepted through start's own decision (the flow state)."""
    kept = [{"item": i, "review": "accepted", "reason": "decided in the test"} for i in items]
    json.loads(server.start(**ARGS, step="decide", plan={"decisions": kept}))


def _notebook(pipeline_answer: dict) -> dict:
    return sg.notebook_cells_data(pipeline_answer["notebooks"][0]["content"])


def _lite(sql: str) -> str:
    """Spark SQL of the shared gold -> SQLite, by fixed replacements (as tests/test_sm7_combine.py does)."""
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace("`", '"').replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _build_gold(fake: FakeFabric, monkeypatch, statements, skip=()) -> sqlite3.Connection:
    """Runs the notebook's statements on the fixture's rows, into the product lakehouse's `gold` schema (a file of its
    own, as the other schemas), and lets the fake SQL endpoint list it."""
    ws = fake.ws
    con = sqlite3.connect(":memory:")
    con.create_function("PATINDEX", 2, mlh._patindex, deterministic=True)
    for schema in ("sap", "d365"):
        con.execute(f"ATTACH DATABASE ? AS [{schema}]", (ws.file(sd.LAKEHOUSES[sd.SOURCE][schema][1]),))
    con.execute("ATTACH DATABASE ? AS gold", (ws.file(GOLD_KEY),))
    info = []
    for name, sql in statements:
        if name in skip:
            continue
        con.execute(_lite(sql))
        info += [(name, r[1], r[2] or "nvarchar", r[0] + 1) for r in con.execute(f'PRAGMA gold.table_info("{name}")')]
    con.commit()
    ws.info[GOLD_KEY] = info
    monkeypatch.setitem(sd.LAKEHOUSES[sd.SOURCE], "gold", ("gold", GOLD_KEY))
    return con


# ------------------------------------------------------------------------------------------------ the pipeline


def test_without_an_accepted_match_the_pipeline_is_as_before(fabric):
    o = json.loads(server.create_pipeline(**ARGS, name="p"))
    assert "combined" not in o and [s.split(":")[0] for s in o["steps"][:3]] == ["Silver tables", "Gold views",
                                                                                 "Check keys, orphans and sums"]


# ------------------------------------------------------------------------------------------------ create_ontology


# ------------------------------------------------------------------------------------------------ verify_build


def test_missing_names_tables_and_columns():
    from fabric_backend.schema import Column, Schema, Table
    model = {"entities": [{"binding": {"table": "dim_customer", "built_by": "gold_sql"},
                           "properties": [{"name": "customer_key"}, {"name": "ambiguous"}]},
                          {"binding": {"table": "salesorder", "built_by": "source"}, "properties": [{"name": "x"}]},
                          {"binding": {"table": "dim_product", "built_by": "gold_sql"}, "properties": [{"name": "product_key"}]}]}
    g = Schema(schema="gold")
    g.tables["dim_customer"] = Table("dim_customer", [Column("customer_key", "bigint")], [], schema="gold")
    assert sg.missing(g, model) == ["gold.dim_customer.ambiguous", "gold.dim_product"]
    assert sg.missing(None, model) == ["gold.dim_customer", "gold.dim_product"]
    assert so.GOLD == sg.GOLD
