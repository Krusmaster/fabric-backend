"""MLC2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC2; docs/MULTI-SYSTEM-DEMO.md): Create builds the customer shared
across the systems that the dry run showed, from the accepted links only, measured against the ground truth of
tests/fixtures/multi_system.py.

What must hold:
- the gold, built on SQLite from the four systems: exactly one customer key per group of rows the accepted links join
  (and only those), no key holds two companies, every source order and order line points at one customer key, and the
  totals per customer are the sums of the source orders, with no doubling;
- a row that matches several rows is never joined, and the dry run and the notebook say so; links not accepted stay apart;
- the gold notebook Create sends builds exactly the dry run's SQL; the semantic model and the ontology name the
  conformed tables; verify_build's read-back of the built gold agrees with the dry run, and sees a doubled row;
- accepting nothing builds each system apart, exactly as before (every output's answer is unchanged).

Nothing is written to Fabric: the fixture fails any POST, PATCH, PUT or DELETE; Create's writes are recorded by a double.
Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners;
Krusgraph is independent.
"""
from __future__ import annotations

import base64
import json
import sqlite3
from collections import defaultdict

import pytest
from fixtures import multi_system as F

from fabric_backend import cross_match as X
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import workload_api as W

BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
M2 = "match:d365.account.accountnumber>m3.OCUSMA.CUNO"
OUTPUTS = [{"kind": k, "name": f"mlc2_{k}"} for k in ("gold_views", "pipeline", "semantic_model", "ontology")]
# the amount of an order line, per system (a header amount where the system has one)
LINE_AMOUNT = {"fact_d365_salesorderdetail": "extendedamount", "fact_sfdc_opportunitylineitem": "TotalPrice",
               "fact_m3_ooline": "LNAM", "fact_ebs_oe_order_lines_all": "ORDERED_QUANTITY * UNIT_SELLING_PRICE"}
HEAD_AMOUNT = {"fact_d365_salesorder": "totalamount", "fact_sfdc_opportunity": "Amount"}


# ------------------------------------------------------------------------------------------------ helpers
def _lite(sql: str) -> str:
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _accepted(ids=None):
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.merge([X.card(c) for c in r["candidates"]], None)
    want = ids if ids is not None else [m["id"] for m in items if m["offer"] == "accept"]
    items = X.decide(items, [{"item": i, "review": "accepted"} for i in want])
    return s, ex, items, X.accepted(items)


def _build(ex, acc, s) -> sqlite3.Connection:
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for sql in X.gold_sql(acc, s).values():
        con.execute(_lite(sql))
    return con


def _node(schema: str, row: dict, prefix: str, n: int) -> tuple:
    return schema, "|".join(F._key(row[f"{prefix}{i}"]) for i in range(n))


def _groups(ex, acc, s) -> dict[tuple, tuple]:
    """Plain Python: every master row of the systems the accepted links join, grouped by those links' joined pairs
    (union-find); a row of a system no accepted link reaches is not here."""
    sd = X.sides(s)
    systems = [x for x in sd if any(x in (m["from"]["schema"], m["to"]["schema"]) for m in acc)]
    parent: dict = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    masters = F.masters()
    for x in systems:
        for r in masters[x]:
            find((x, "|".join(r["_key"])))
    for m in acc:
        a, b = sd[m["from"]["schema"]], sd[m["to"]["schema"]]
        for row in ex(X.pairs_sql(m, sd, joined_only=True)):
            ra, rb = find(_node(a["schema"], row, "a", len(a["key"]))), find(_node(b["schema"], row, "b", len(b["key"])))
            parent[ra] = rb
    return {n: find(n) for n in list(parent)}


# ------------------------------------------------------------------------------------------------ the gold, measured
@pytest.fixture(scope="module")
def built():
    s, ex, items, acc = _accepted()
    con = _build(ex, acc, s)
    return s, ex, items, acc, con


def test_one_key_per_accepted_group_and_no_key_holds_two_companies(built):
    s, ex, _, acc, con = built
    groups = _groups(ex, acc, s)
    xref = {(sysname, key): ck for sysname, key, ck in con.execute("SELECT source_system, source_key, customer_key FROM gold.xref_customer")}
    assert set(xref) == set(groups)                                            # every master row of the joined systems once
    by_key, by_group = defaultdict(set), defaultdict(set)
    for node, ck in xref.items():
        by_key[ck].add(groups[node])
        by_group[groups[node]].add(ck)
    assert all(len(v) == 1 for v in by_key.values()) and all(len(v) == 1 for v in by_group.values())   # one key, one group
    assert con.execute("SELECT COUNT(*) FROM gold.dim_customer").fetchone()[0] == len(by_group) == 99
    ent = F.entity_of()
    for ck in by_key:
        companies = {ent[(n[0], tuple(n[1].split("|")))] for n, k in xref.items() if k == ck}
        assert len(companies) == 1, (ck, companies)                            # no key holds two companies (nor a prospect)
    dup = con.execute("SELECT COUNT(*) - COUNT(DISTINCT customer_key) FROM gold.dim_customer").fetchone()[0]
    assert dup == 0


def test_every_source_order_and_line_points_at_one_customer_key(built):
    s, _, _, acc, con = built
    data = demo.tables()
    facts = X.facts_of(acc, s)
    assert [n for n, f in facts.items() if f["kind"] == "line"] == list(LINE_AMOUNT)
    for name, f in facts.items():
        schema, table = f["table"].split(".", 1)
        rows = con.execute(f"SELECT COUNT(*), COUNT(customer_key) FROM gold.{name}").fetchone()
        assert rows[0] == len(data[schema][table][2])                         # no order row lost or doubled
        assert rows[1] > 0.6 * rows[0]                                         # most orders reach a customer key
    # a header's key is its customer's key in the crosswalk
    for name, f in facts.items():
        if f["kind"] != "header":
            continue
        ref = " || '|' || ".join(f"CAST(h.[{c}] AS TEXT)" for c in f["cols"])
        bad = con.execute(f"SELECT COUNT(*) FROM gold.{name} AS h JOIN gold.xref_customer AS x ON x.source_system = '{f['schema']}' "
                          f"AND x.source_key = {ref} WHERE h.customer_key IS NOT x.customer_key").fetchone()[0]
        assert bad == 0, name
    # a line takes its header's key, and every header key is one customer key
    for name, f in facts.items():
        if f["kind"] != "line":
            continue
        on = " AND ".join(f"h.[{b}] = l.[{a}]" for a, b in zip(f["cols"], f["header_cols"]))
        bad = con.execute(f"SELECT COUNT(*) FROM gold.{name} AS l JOIN gold.{f['header_fact']} AS h ON {on} "
                          "WHERE l.customer_key IS NOT h.customer_key").fetchone()[0]
        assert bad == 0, name
        hk = ", ".join(f"[{c}]" for c in f["header_cols"])
        many = con.execute(f"SELECT COUNT(*) FROM (SELECT {hk} FROM gold.{f['header_fact']} GROUP BY {hk} "
                           "HAVING COUNT(DISTINCT customer_key) > 1)").fetchone()[0]
        assert many == 0


def test_totals_per_customer_are_the_sums_of_the_source_orders_no_doubling(built):
    s, ex, _, acc, con = built
    groups = _groups(ex, acc, s)
    sd = X.sides(s)
    key_of_group = {}
    for sysname, key, ck in con.execute("SELECT source_system, source_key, customer_key FROM gold.xref_customer"):
        key_of_group[groups[(sysname, key)]] = ck
    facts = X.facts_of(acc, s)
    for name, amount in {**HEAD_AMOUNT, **LINE_AMOUNT}.items():
        f = facts[name]
        schema, table = f["table"].split(".", 1)
        # plain Python from the source rows: each order's customer row, then its group's key
        cols, _, rows = demo.tables()[schema][table]
        if f["kind"] == "header":
            head_rows = [dict(zip(cols, r)) for r in rows]
            cust = {i: (schema, "|".join(F._key(r[c]) for c in f["cols"])) for i, r in enumerate(head_rows)}
            want: dict = defaultdict(float)
            for i, r in enumerate(head_rows):
                g = groups.get(cust[i])
                want[key_of_group.get(g) if g is not None else None] += float(r[amount] or 0)
        else:
            hcols, _, hrows = demo.tables()[schema][f["header"].split(".", 1)[1]]
            hf = facts[f["header_fact"]]
            head = {}
            for r in hrows:
                d = dict(zip(hcols, r))
                head.setdefault(tuple(F._key(d[c]) for c in f["header_cols"]), set()).add(
                    groups.get((schema, "|".join(F._key(d[c]) for c in hf["cols"]))))
            want = defaultdict(float)
            for r in rows:
                d = dict(zip(cols, r))
                gs = head.get(tuple(F._key(d[c]) for c in f["cols"]), {None})
                g = next(iter(gs)) if len(gs) == 1 else None
                value = eval(amount, {}, {k: float(v or 0) if isinstance(v, (int, float)) or v is None else v for k, v in d.items()})
                want[key_of_group.get(g) if g is not None else None] += float(value)
        got = {ck: total for ck, total in con.execute(f"SELECT customer_key, SUM({amount}) FROM gold.{name} GROUP BY customer_key")}
        assert set(got) == {k for k, v in want.items() if v or k in got}, name
        for k, v in want.items():
            assert abs(got.get(k, 0.0) - v) < 0.005, (name, k)
        src = con.execute(f"SELECT SUM({amount}) FROM [{schema}].[{table}]").fetchone()[0]
        assert abs(sum(got.values()) - src) < 0.005, name                        # no doubling in all
    assert sd                                                                  # the four masters were read


def test_a_row_that_matches_several_rows_is_never_joined_and_said(built):
    s, ex, items, acc, _ = built
    d = X.dry_run(items, s)
    said = d["never_joined"]
    assert said and all(w.endswith(": never joined.") for w in said)
    assert "1 Salesforce customer matches more than one Oracle E-Business Suite customer: never joined." in said
    sd = X.sides(s)
    m1 = next(m for m in acc if m["rule"] == "M1")
    a, b = sd[m1["from"]["schema"]], sd[m1["to"]["schema"]]
    multi = [r for r in ex(X.pairs_sql(m1, sd)) if r["na"] > 1 or r["nb"] > 1]
    assert multi                                                               # the party with two accounts
    joined = {(_node(a["schema"], r, "a", 1), _node(b["schema"], r, "b", 1)) for r in ex(X.pairs_sql(m1, sd, joined_only=True))}
    for r in multi:
        pa, pb = _node(a["schema"], r, "a", 1), _node(b["schema"], r, "b", 1)
        assert (pa, pb) not in joined
    assert d["survivorship"] == {"rule": "first system in schema order", "order": ["d365", "sfdc", "m3", "ebs"],
                                 "line": ("Survivorship: first system in schema order. The name and source_system come from the "
                                          "first of Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite that has a "
                                          "row for the customer.")}
    assert d["line"] == ("1 shared Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite, 4 accepted "
                         "links; 4 order tables and 4 line tables re-keyed to it.")


def test_links_not_accepted_stay_apart():
    s, ex, _, acc = _accepted([M2])
    con = _build(ex, acc, s)
    assert {r[0] for r in con.execute("SELECT DISTINCT source_system FROM gold.xref_customer")} == {"d365", "m3"}
    assert [n for n in X.gold_sql(acc, s)] == ["xref_customer", "dim_customer", "fact_d365_salesorder",
                                               "fact_d365_salesorderdetail", "fact_m3_oohead", "fact_m3_ooline"]
    groups = _groups(ex, acc, s)
    n = con.execute("SELECT COUNT(DISTINCT customer_key) FROM gold.xref_customer").fetchone()[0]
    assert n == len(set(groups.values()))
    spec = X.build_spec(acc, s)
    assert set(spec["replaces"]) == {"d365_salesorder", "d365_salesorderdetail", "m3_OOHEAD", "m3_OOLINE", "d365_account",
                                     "m3_OCUSMA"}


def test_verify_reads_the_built_gold_back_and_sees_a_doubled_row():
    s, ex, _, acc = _accepted()
    con = _build(ex, acc, s)
    got = X.readback(acc, s, ex)
    assert got["state"] == "verified" and got["differences"] == []
    assert got["counts"]["xref_customer"] == sum(F.EXPECTED_ROWS.values()) and got["counts"]["dim_customer"] == 99
    con.execute("INSERT INTO gold.fact_m3_ooline SELECT * FROM gold.fact_m3_ooline LIMIT 1")
    con.execute("INSERT INTO gold.dim_customer SELECT * FROM gold.dim_customer LIMIT 1")
    bad = X.readback(acc, s, ex)
    assert bad["state"] == "differs"
    assert any("fact_m3_ooline has another number of rows" in d for d in bad["differences"])
    assert any("more than one row of dim_customer" in d for d in bad["differences"])
    s2, ex2 = demo.sqlite()
    assert X.readback(acc, s2, ex2)["state"] == "not_checked"                # not built yet: said, not failed


# ------------------------------------------------------------------------------------------------ through the editor's build
@pytest.fixture(autouse=False)
def fixture_api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def _review(decide: str = "all") -> dict:
    rv = W.run_review(W.review_request(BASE))
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    ids = c["matches"]["accept"] if decide == "all" else [M2] if decide == "m2" else []
    if not ids:
        return c["review"]
    return W.run_review(W.review_request({**BASE, "previous": c["review"],
                                          "decisions": [{"item": i, "review": "accepted"} for i in ids]}))["review"]


def _dry(review: dict, outputs=OUTPUTS) -> dict:
    return W.run_build_many(W.build_request({**BASE, "review": review, "outputs": outputs, "dry_run": True}))


def _answer(out: dict, kind: str) -> dict:
    return next(c["answer"] for c in out["outputs"] if c["output"] == kind)


def _created(monkeypatch, review: dict, outputs) -> tuple[dict, dict[str, str]]:
    """Create (dry_run=false) with Fabric's item writes recorded by a double: (the answer, {notebook name: content})."""
    import importlib
    deploy = importlib.import_module("fabric_backend.deploy")
    sent: dict[str, str] = {}

    def create(route, typ, body, ws, **kw):
        if route == "notebooks":
            part = next(p["payload"] for p in body["definition"]["parts"] if p["path"] == "notebook-content.py")
            sent[body["displayName"]] = base64.b64decode(part).decode()
        return {"status": "Succeeded", "id": f"dddddddd-0000-0000-0000-{len(sent) + 100:012d}"}
    monkeypatch.setattr(deploy, "create_item_with_definition", create)
    monkeypatch.setattr(W, "mark_items", lambda *a, **k: 0)                   # the plan marker's PATCH: not this test's
    out = W.run_build_many(W.build_request({**BASE, "review": review, "outputs": outputs, "dry_run": False}))
    for c in out["outputs"]:
        assert not (c.get("answer") or {}).get("error"), c
    return out, sent


def _statements(src: str) -> list:
    from fabric_backend.notebook import parse
    code = "\n".join(t for k, t in parse(src) if k == "code")
    start = code.index("SHARED_STATEMENTS = ")
    return eval(code[start + len("SHARED_STATEMENTS = "):code.index("\nSHARED_CHECKS = ")])    # a Python literal


def test_create_builds_what_the_dry_run_showed(fixture_api, monkeypatch):
    rv = _review()
    outs = [{"kind": "pipeline", "name": "mlc2_pipeline"}]
    dry = _dry(rv, outs)
    sc = dry["shared_customer"]
    assert sc["builds_shared"] is True and sc["create"].startswith("Create builds the shared customer")
    assert "Builds the customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite" in \
        _answer(dry, "pipeline")["shared_customer"]["line"]
    made, sent = _created(monkeypatch, rv, outs)
    gold = sent[f"gold_{F.SCHEMA.replace('+', '_')}"]
    statements = _statements(gold)
    assert [n for n, _ in statements] == [b.split(".", 1)[1] for b in sc["builds"]]
    for n, sql in statements:                                                  # exactly the dry run's SQL
        assert sql.replace("`{GOLD_SCHEMA}`.", "`gold`.") == sc["gold_sql"][n]
    assert "never joined" in gold and "first system in schema order" in gold and "The shared customer breaks a rule" in gold
    writes = gold.split("WRITES = ", 1)[1].split("\n", 1)[0]
    assert all(f'"{b.split(".", 1)[1]}"' in writes for b in sc["builds"])    # the guard checks them before anything is made
    assert made["shared_customer"]["builds"] == sc["builds"]
    assert "SHARED_STATEMENTS" not in sent[f"silver_{F.SCHEMA.replace('+', '_')}"]


def test_the_model_and_the_ontology_name_the_conformed_tables(fixture_api, monkeypatch):
    # DL1 added sfdc.Order and two reference columns to the demo; the ontology's dry run then passes one answer's size and
    # leaves its entity parts out (said under `omitted`). This test reads the parts, so it lifts the size bound.
    from fabric_backend import server as _S
    monkeypatch.setattr(_S, "MAX_RESULT_CHARS", 200000)
    out = _dry(_review())
    m = _answer(out, "semantic_model")
    assert "dim_customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite" in m["shared_customer"]["line"]
    model = m["parts"]["definition/model.tmdl"]
    rels = m["parts"]["definition/relationships.tmdl"]
    facts = ["fact_d365_salesorder", "fact_d365_salesorderdetail", "fact_sfdc_opportunity", "fact_sfdc_opportunitylineitem",
             "fact_m3_oohead", "fact_m3_ooline", "fact_ebs_oe_order_headers_all", "fact_ebs_oe_order_lines_all"]
    assert "ref table dim_customer" in model and all(f"ref table {f}" in model for f in facts)
    for f in facts:
        assert f"fromColumn: {f}.customer_key\n\ttoColumn: dim_customer.customer_key" in rels
    for gone in ("d365_salesorder\n", "sfdc_Account\n", "ebs_HZ_CUST_ACCOUNTS\n"):     # replaced by the conformed tables
        assert f"ref table {gone}" not in model
    for f in facts:                                                            # no order table related to another
        assert not any(f"toColumn: {g}." in rels for g in facts)
    o = _answer(out, "ontology")
    cust = o["parts"]["tables/Customer.tmdl"]
    assert "entityName: dim_customer" in cust and "schemaName: gold" in cust
    assert "keyProperty: customer_key" in o["parts"]["entities/Customer.tmdl"]
    assert "entityName: fact_d365_salesorder" in o["parts"]["tables/D365Salesorder.tmdl"]
    assert "entityName: fact_ebs_oe_order_lines_all" in o["parts"]["tables/EbsOEORDERLINESALL.tmdl"]
    assert "entityRelationship D365SalesorderHasCustomer" in o["parts"]["entityRelationships.tmdl"]
    # each system's own record stays. CK1: the rows give M3 its composite keys (K6, CONO + ORNO) and R6 carries
    # OOLINE -> OOHEAD on them, so the ontology reads the silver layer, where the combined key columns are (n226), and
    # says so: the record is silver.d365_account, no longer the source table account
    account = o["parts"]["tables/D365Account.tmdl"]
    assert "entityName: d365_account" in account and "schemaName: silver" in account
    assert o["summary"]["reads"].startswith("Reads the silver layer")
    # MLC2FIX1: the summary is the definition's (Customer included); M3's order tables are bound to gold, which has no
    # combined key column, so they keep their composite keys CONO + ORNO (+ PONR) and are keyless, as the notes say
    assert o["summary"]["entity_types"] == o["parts"]["model.tmdl"].count("ref entity ") == 17
    assert o["summary"]["with_key"] == 15 and "keyProperty" not in o["parts"]["entities/M3OOHEAD.tmdl"]


def test_accepting_nothing_builds_each_system_apart_exactly_as_before(fixture_api):
    rv = _review("none")
    before = {k: v for k, v in rv.items() if k not in ("matches", "shared")}       # a review with no links counted at all
    nothing = _dry(rv)
    plain = _dry(before)
    assert nothing["shared_customer"]["shared"] is None and "shared_customer" not in plain
    strip = lambda o: json.dumps([{k: v for k, v in c.items()} for c in o["outputs"]], sort_keys=True, default=str)
    assert strip(nothing) == strip(plain)
    assert all("shared_customer" not in c["answer"] for c in nothing["outputs"])


def test_accepted_links_without_a_gold_step_build_apart_and_say_why(fixture_api):
    out = _dry(_review(), [{"kind": "semantic_model", "name": "mlc2_model"}, {"kind": "ontology", "name": "mlc2_ont"}])
    assert out["shared_customer"]["builds_shared"] is False and "tick Gold views or the Pipeline" in out["shared_customer"]["create"]
    assert all("shared_customer" not in c["answer"] for c in out["outputs"])
    assert "tables/Customer.tmdl" not in _answer(out, "ontology")["parts"]


def test_only_the_accepted_link_is_built(fixture_api):
    out = _dry(_review("m2"))
    sc = out["shared_customer"]
    assert sc["shared"]["systems"] == ["d365", "m3"] and sc["shared"]["names"] == {"d365": "Dynamics 365", "m3": "Infor M3"}
    assert sc["shared"]["line"] == "Customer across Dynamics 365 and Infor M3: 1 accepted link."
    model = _answer(out, "semantic_model")["parts"]["definition/model.tmdl"]
    assert "ref table fact_d365_salesorder" in model and "ref table fact_sfdc_opportunity" not in model
    assert "'sfdc'" not in json.dumps(sc["gold_sql"])


def test_verify_build_has_one_line_for_the_shared_customer():
    """server._verify_shared, as verify_build runs it after a Create with a pipeline: the built gold read back on the
    SQL endpoint (here SQLite) and compared with the dry run, one line named by the systems."""
    from types import SimpleNamespace

    from fabric_backend.multi_schema import flat
    from fabric_backend.schema import Schema, Table
    s, ex, items, acc = _accepted()
    _build(ex, acc, s)
    flat_schema = Schema(schema=s.schema)
    for t in s:
        flat_schema.tables[flat(t.name)] = Table(flat(t.name), list(t.columns), list(t.keys), [], schema=t.schema)
    token = S.SHARED_CUSTOMER.set({"matches": items, "gold_schema": "gold"})
    try:
        ln = S._verify_shared(SimpleNamespace(schema=flat_schema), "gold", ex, lambda what: None)
    finally:
        S.SHARED_CUSTOMER.reset(token)
    assert ln["kind"] == "shared_customer" and ln["state"] == "verified", ln
    assert ln["item"] == "Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite"
    assert ln["counts"]["dim_customer"] == 99
    assert S._verify_shared(SimpleNamespace(schema=flat_schema), "gold", ex, lambda what: None) is None   # no shared: no line
