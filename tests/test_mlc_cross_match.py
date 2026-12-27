"""MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC; backlog B-30): links between four systems found by rules and
counted on the rows, measured against the ground truth of tests/fixtures/multi_system.py.

What must hold:
- the dataset: four schemas with each system's own names, deterministic, made-up values, no truth in the tables;
- recall 100 % for the key classes: every true pair whose rows share a key or identifier (after the documented
  normalisation) is found by the candidate of that rule and those columns;
- precision 100 % at Accept: every pair a candidate offered for Accept would join is the same company;
- Accept is offered only at 95 % or more; names and domains are review items with counts, never offered;
- a shared Customer exists only after Accept, and its gold is built from the accepted links only: every source row has
  exactly one customer key, and no customer key holds two companies;
- the result table in docs/MULTI-SYSTEM-DEMO.md is the one measured here.

Microsoft Dynamics 365, Dataverse, Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners;
Krusgraph is independent.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

import pytest
from fixtures import multi_system as F

from fabric_backend import cross_match as X
from fabric_backend import multi_system_demo as demo
from fabric_backend.notebook import parse

DOC = Path(__file__).resolve().parents[1] / "docs" / "MULTI-SYSTEM-DEMO.md"


@pytest.fixture(scope="module")
def counted():
    s, ex = demo.sqlite()
    return s, ex, X.sides(s), X.count(s, ex)


def _pairs(ex, c, sd, joined=False) -> list[tuple]:
    a, b = sd[c["from"]["schema"]], sd[c["to"]["schema"]]
    out = []
    for row in ex(X.pairs_sql(c, sd, joined_only=joined)):
        out.append(((c["from"]["schema"], tuple(F._key(row[f"a{i}"]) for i in range(len(a["key"])))),
                    (c["to"]["schema"], tuple(F._key(row[f"b{i}"]) for i in range(len(b["key"]))))))
    return out


def _by(result, rule, frm, to):
    """The candidate of a rule over two columns, in either orientation."""
    want = {frm, to}
    for c in result["candidates"]:
        if c["rule"] == rule and {f"{c['from']['schema']}.{c['from']['column']}", f"{c['to']['schema']}.{c['to']['column']}"} == want:
            return c
    return None


# ------------------------------------------------------------------------------------------------ the dataset
def test_four_schemas_with_each_systems_own_names_deterministic():
    t = demo.tables()
    assert list(t) == ["d365", "sfdc", "m3", "ebs"] and demo.SCHEMA == "d365+sfdc+m3+ebs"
    assert {s: sorted(v) for s, v in t.items()} == {
        "d365": ["account", "contact", "salesorder", "salesorderdetail"],
        "sfdc": ["Account", "Contact", "Opportunity", "OpportunityLineItem", "Order"],      # DL1: Order
        "m3": ["OCUSMA", "OOHEAD", "OOLINE"],
        "ebs": ["HZ_CUST_ACCOUNTS", "HZ_PARTIES", "OE_ORDER_HEADERS_ALL", "OE_ORDER_LINES_ALL"]}
    assert t["d365"]["account"][0][:3] == ["accountid", "name", "accountnumber"]
    assert t["sfdc"]["Account"][0][:3] == ["Id", "Name", "AccountNumber"]
    assert t["m3"]["OCUSMA"][0][:2] == ["CONO", "CUNO"] and "CUNO" in t["m3"]["OOHEAD"][0]
    assert t["ebs"]["HZ_CUST_ACCOUNTS"][0][:3] == ["CUST_ACCOUNT_ID", "PARTY_ID", "ACCOUNT_NUMBER"]
    assert all(len(r[0]) == 18 for r in t["sfdc"]["Account"][2])                              # 18-character Ids
    assert all(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-a[0-9a-f]{3}-[0-9a-f]{12}", r[0]) for r in t["d365"]["account"][2])
    assert demo.tables() == t and demo.tables(seed=31) != t                                  # the seed decides the rows
    assert {k: v for k, v in demo.counts().items() if k in F.EXPECTED_ROWS} == F.EXPECTED_ROWS


def test_every_value_is_made_up_and_the_truth_is_not_in_the_tables():
    text = json.dumps({s: {n: v[2] for n, v in ts.items()} for s, ts in demo.tables().items()}, default=str)
    hosts = set(re.findall(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+\.[a-z]+", text.lower()))
    assert hosts and all(h.endswith(".example") for h in hosts), [h for h in hosts if not h.endswith(".example")][:5]
    cols = {c.lower() for ts in demo.tables().values() for v in ts.values() for c in v[0]}
    assert not cols & {"entity", "truth", "match", "same_as", "golden_id"}


def test_the_notebook_is_a_dry_run_by_default_writes_only_the_four_schemas_and_says_the_trademarks():
    cells = demo.notebook_cells()
    assert [k for k, _ in cells] == ["markdown", "parameters", "code", "code"]
    assert demo.TRADEMARKS in cells[0][1] and "independent" in cells[0][1]
    assert "DRY_RUN = True" in cells[1][1] and json.dumps(list(demo.SCHEMAS)) in cells[1][1]
    assert cells[2][1].endswith(demo.GENERATOR)
    assert "_truth_not_written" in cells[3][1] and "ours_or_absent" in cells[3][1]
    for kind, text in parse(demo.notebook_source()):
        if kind != "markdown":
            compile(text, "notebook", "exec")
    ns: dict = {}
    exec(compile(demo.GENERATOR, "g", "exec"), ns)
    assert ns["generate"](demo.SEED)[0] == demo.tables()                                      # the same text, the same rows
    nb = demo.notebook_ipynb()
    assert nb["cells"][1]["metadata"]["tags"] == ["parameters"]


# ------------------------------------------------------------------------------------------------ the rules
def test_the_sides_are_the_four_customer_masters(counted):
    _, _, sd, _ = counted
    assert {k: (v["table"], v["key"], v["number"]) for k, v in sd.items()} == {
        "d365": ("d365.account", ["accountid"], "accountnumber"), "sfdc": ("sfdc.Account", ["Id"], "AccountNumber"),
        "m3": ("m3.OCUSMA", ["CONO", "CUNO"], "CUNO"), "ebs": ("ebs.HZ_CUST_ACCOUNTS", ["CUST_ACCOUNT_ID"], "ACCOUNT_NUMBER")}
    assert sd["ebs"]["parent"]["table"] == "ebs.HZ_PARTIES"
    assert [f["table"] for v in sd.values() for f in v["facts"]] == ["d365.salesorder", "sfdc.Opportunity", "m3.OOHEAD",
                                                                     "ebs.OE_ORDER_HEADERS_ALL"]


def test_every_candidate_names_its_rule_and_is_counted_in_one_query(counted):
    s, _, sd, r = counted
    assert all(c.get("counts") for c in r["candidates"]), [c["id"] for c in r["candidates"] if not c.get("counts")]
    assert all(c["rule"] in X.ORDER and c["why"] and c["norm"] for c in r["candidates"])
    assert r["queries"] == len(X.candidates(s, sd))                         # one statement each, before the one-way pick
    assert all(X.count_sql(c, sd).count("SELECT (SELECT") == 1 for c in r["candidates"])


def test_recall_is_100_percent_for_the_key_classes(counted):
    """Every true pair whose rows share a key or identifier after the documented normalisation is found by the
    candidate of that rule over those columns."""
    _, ex, sd, r = counted
    truth = F.truth()
    found = {}
    missed = []
    for t in truth:
        for w in t["why"]:
            rule, cols = w.split(":", 1)
            if rule not in X.KEY_RULES:
                continue
            frm, to = (f"{x.split('.')[0]}.{x.split('.')[-1]}" for x in cols.split("="))
            c = _by(r, rule, frm, to)
            assert c is not None, f"no {rule} candidate over {frm} and {to}"
            if c["id"] not in found:
                found[c["id"]] = {frozenset(p) for p in _pairs(ex, c, sd)}
            if frozenset((t["a"], t["b"])) not in found[c["id"]]:
                missed.append((w, t))
    assert missed == []
    keyed = [t for t in truth if any(w.split(":")[0] in X.KEY_RULES for w in t["why"])]
    assert len(truth) == 91 and len(keyed) == 71


def test_precision_is_100_percent_at_accept(counted):
    _, ex, sd, r = counted
    offered = [c for c in r["candidates"] if c["counts"]["offer"] == "accept"]
    assert sorted((c["rule"], c["id"]) for c in offered) == [
        ("M0", "match:sfdc.Account.M3_Customer_No__c>m3.OCUSMA.CUNO"),
        ("M1", "match:sfdc.Account.VAT_Number__c>ebs.HZ_PARTIES.TAX_REFERENCE"),
        ("M2", "match:d365.account.accountnumber>m3.OCUSMA.CUNO"),
        ("M2", "match:sfdc.Account.AccountNumber>ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER")]
    for c in offered:
        joined = _pairs(ex, c, sd, joined=True)
        assert len(joined) == c["counts"]["joined"] > 0
        assert [p for p in joined if not F.same(*p)] == [], c["id"]


def test_accept_only_at_95_percent_and_never_for_names_or_domains(counted):
    _, _, _, r = counted
    for c in r["candidates"]:
        k = c["counts"]
        if k["offer"] == "accept":
            assert c["class"] == "key" and k["share"] >= X.HOLDS
        if c["class"] == "review":
            assert k["offer"] == "review" and k["joined"] == 0
        if c["class"] == "key" and k["share"] < X.HOLDS:
            assert k["offer"] == "finding" and k["joined"] == 0


def test_the_traps(counted):
    _, ex, sd, r = counted
    vat = _by(r, "M1", "d365.new_vatnumber", "m3.VRNO")["counts"]          # the orgnr and the group VAT id
    assert (vat["a_filled"], vat["a_found"], vat["one_to_many"], vat["offer"]) == (13, 12, 2, "finding")
    assert any("more than one m3.OCUSMA" in w for w in vat["warnings"])
    m2 = _by(r, "M2", "d365.accountnumber", "m3.CUNO")["counts"]           # zeros, spaces, two accounts, one orphan
    assert (m2["a_filled"], m2["a_found"], m2["many_to_one"], m2["joined"], m2["offer"]) == (35, 34, 4, 34, "accept")
    ebs_vat = _by(r, "M1", "sfdc.VAT_Number__c", "ebs.TAX_REFERENCE")["counts"]   # one party, two accounts
    assert (ebs_vat["one_to_many"], ebs_vat["joined"]) == (2, 13)
    for frm, to in (("sfdc.AccountNumber", "m3.CUNO"), ("d365.accountnumber", "sfdc.AccountNumber")):
        c = _by(r, "M2", frm, to)                                          # the coincidences: found, never offered
        assert c["counts"]["offer"] == "finding" and not any(F.same(*p) for p in _pairs(ex, c, sd))
    name = _by(r, "M5", "d365.name", "ebs.PARTY_NAME")                     # Kilo Foods AB and Kilo Foods Ltd
    assert name["counts"]["pairs"] == 1 and not any(F.same(*p) for p in _pairs(ex, name, sd))


def test_review_items_are_counted_and_measured(counted):
    _, ex, sd, r = counted
    got = {}
    for c in r["candidates"]:
        if c["class"] == "review":
            ps = _pairs(ex, c, sd)
            got[c["id"]] = (len(ps), sum(F.same(*p) for p in ps))
    assert sum(n for n, _ in got.values()) == 103 and sum(t for _, t in got.values()) == 99
    only_review = [t for t in F.truth() if t["why"] and all(w.split(":")[0] in X.REVIEW_RULES for w in t["why"])]
    nothing = [t for t in F.truth() if not t["why"]]
    assert (len(only_review), len(nothing)) == (18, 2)


# ------------------------------------------------------------------------------------------------ decisions
def test_accept_is_refused_below_95_percent_and_for_review_items(counted):
    _, _, _, r = counted
    items = X.merge([X.card(c) for c in r["candidates"]], None)
    finding = next(m for m in items if m["offer"] == "finding")
    review = next(m for m in items if m["offer"] == "review")
    for m in (finding, review):
        with pytest.raises(X.MatchDecisionError):
            X.decide(items, [{"item": m["id"], "review": "accepted"}])
    kept = X.decide(items, [{"item": finding["id"], "review": "rejected", "reason": "keep apart"}])
    assert next(m for m in kept if m["id"] == finding["id"])["review"] == "rejected"
    assert X.shared_entity(items) is None and X.dry_run(items, None)["shared"] is None


def test_the_shared_customer_exists_only_after_accept_and_carries_over(counted):
    _, _, _, r = counted
    items = X.merge([X.card(c) for c in r["candidates"]], None)
    ids = [m["id"] for m in items if m["offer"] == "accept"]
    done = X.decide(items, [{"item": i, "review": "accepted"} for i in ids])
    se = X.shared_entity(done)
    assert se["systems"] == ["sfdc", "m3", "ebs", "d365"] and len(se["links"]) == 4
    again = X.merge([X.card(c) for c in r["candidates"]], done)
    assert [m["id"] for m in X.accepted(again)] == ids
    stale = [{**c, "counts": {**c["counts"], "offer": "finding"}} if c["id"] == ids[0] else c for c in r["candidates"]]
    later = X.merge([X.card(c) for c in stale], done)
    assert ids[0] not in [m["id"] for m in X.accepted(later)]
    assert "no longer hold" in next(m for m in later if m["id"] == ids[0])["reason"]


# ------------------------------------------------------------------------------------------------ the gold
def _lite(sql: str) -> str:
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _gold(ex, statements: dict[str, str]) -> sqlite3.Connection:
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for sql in statements.values():
        con.execute(_lite(sql))
    return con


def _inlined_copies(sql: str) -> int:
    """How many CTE bodies the statement holds once every CTE is copied in at each reference, as Spark (InlineCTE),
    SQL Server and SQLite may do."""
    lines = sql.split("\n")
    ctes = dict(re.match(r"^(?:WITH )?(\w+) AS \((.*)\),?$", ln).groups() for ln in lines[1:] if re.match(r"^(?:WITH )?\w+ AS \(", ln))
    final = "\n".join(ln for ln in lines[1:] if not re.match(r"^(?:WITH )?\w+ AS \(", ln))
    refs = lambda body: Counter(n for n in re.findall(r"(?:FROM|JOIN) (\w+)\b", body) if n in ctes)
    memo: dict = {}
    def copies(name):
        if name not in memo:
            memo[name] = 1 + sum(k * copies(n) for n, k in refs(ctes[name]).items())
        return memo[name]
    return sum(k * copies(n) for n, k in refs(final).items())


def test_the_label_steps_read_the_step_before_once_so_the_statement_grows_linearly():
    """FLAKE1: each label step read the step before twice, so a fully inlined xref_customer held 2^iterations copies of
    the first step: SQLite 3.55 refused it ("too many CTEs"), and Spark and SQL Server copy CTEs in the same way."""
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.decide(X.merge([X.card(c) for c in r["candidates"]], None),
                     [{"item": c["id"], "review": "accepted"} for c in r["candidates"] if c["counts"]["offer"] == "accept"])
    acc = X.accepted(items)
    n = {k: _inlined_copies(X.gold_sql(acc, s, iterations=k)["xref_customer"]) for k in (4, 8, 16)}
    assert n[16] - n[8] == 2 * (n[8] - n[4]), n          # linear in the steps, not doubling with each
    assert n[X.ITERATIONS] < 2000, n


def test_the_gold_is_built_from_the_accepted_links_only_one_key_per_row_one_company_per_key():
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.decide(X.merge([X.card(c) for c in r["candidates"]], None),
                     [{"item": c["id"], "review": "accepted"} for c in r["candidates"] if c["counts"]["offer"] == "accept"])
    with pytest.raises(ValueError):
        X.gold_sql([], s)
    sql = X.gold_sql(X.accepted(items), s)
    assert list(sql) == ["xref_customer", "dim_customer", "fact_d365_salesorder", "fact_d365_salesorderdetail",
                         "fact_sfdc_opportunity", "fact_sfdc_opportunitylineitem", "fact_m3_oohead", "fact_m3_ooline",
                         "fact_ebs_oe_order_headers_all", "fact_ebs_oe_order_lines_all"]   # MLC2: the lines too
    con = _gold(ex, sql)
    rows = con.execute("SELECT source_system, source_key, customer_key, settled FROM gold.xref_customer").fetchall()
    assert len(rows) == sum(F.EXPECTED_ROWS.values())                                         # every master row once
    assert len({(a, b) for a, b, _, _ in rows}) == len(rows) and all(st for *_, st in rows)   # one key each; settled
    ent = F.entity_of()
    by_key: dict = {}
    for sysname, key, ck, _ in rows:
        by_key.setdefault(ck, set()).add(ent[(sysname, tuple(key.split("|")))])
    mixed = {k: v for k, v in by_key.items() if len(v - {None}) > 1 or (None in v and len(v) > 1)}
    assert mixed == {}                                                                         # no key holds two companies
    dim = con.execute("SELECT COUNT(*), SUM(systems = 4), SUM(systems = 1) FROM gold.dim_customer").fetchone()
    cols = [x[1] for x in con.execute("PRAGMA gold.table_info(dim_customer)")]
    assert cols[:4] == ["customer_key", "source_system", "customer_name", "systems"]
    assert dim == (len(by_key), *EXPECTED_DIM)
    companies = {e for e in ent.values() if e is not None}
    assert (len(by_key), len(companies)) == (99, 88)        # 11 companies stay split: their evidence is review-only or below 95 %
    for name, (table, src) in {"fact_m3_oohead": ("OOHEAD", "m3"), "fact_ebs_oe_order_headers_all": ("OE_ORDER_HEADERS_ALL", "ebs")}.items():
        n = con.execute(f"SELECT COUNT(*), COUNT(customer_key) FROM gold.{name}").fetchone()
        assert n[0] == len(demo.tables()[src][table][2]) and n[1] <= n[0]                      # no fact row doubles
    one = X.gold_sql([X.accepted(items)[0]], s)
    assert list(one)[:2] == ["xref_customer", "dim_customer"] and "'d365'" not in one["xref_customer"]


EXPECTED_DIM = (0, 41)          # measured: customers in all four systems (none: no company is), in one system only


def test_the_dry_run_names_the_shared_customer_only_with_an_accepted_link():
    s, ex = demo.sqlite()
    r = X.count(s, ex)
    items = X.merge([X.card(c) for c in r["candidates"]], None)
    assert X.dry_run(items, s)["shared"] is None and "4 can be accepted" in X.dry_run(items, s)["line"]
    acc = X.decide(items, [{"item": "match:d365.account.accountnumber>m3.OCUSMA.CUNO", "review": "accepted"}])
    d = X.dry_run(acc, s)
    assert d["shared"]["systems"] == ["d365", "m3"] and d["builds"][:2] == ["gold.xref_customer", "gold.dim_customer"]
    assert d["model"]["fact_to_fact"] == [] and d["ontology"]["binding"] == "gold.dim_customer"
    assert "source_system" in d["model"]["dimension"]["columns"]
    assert len(d["line"].split()) <= 25


# ------------------------------------------------------------------------------------------------ the words and the docs
def test_the_lines_are_short_and_the_wording_is_honest(counted):
    _, _, _, r = counted
    for c in r["candidates"]:
        assert len(X.line(c).split()) <= 25, X.line(c)
    assert X.WORDING.startswith("If a link is in the rows, by a shared key or identifier, the check finds it and counts it")
    text = DOC.read_text(encoding="utf-8")
    assert X.WORDING in text and "always find" not in text.lower().replace("never \"we always find", "")
    assert demo.TRADEMARKS in text


def result_table(r, ex, sd) -> str:
    """The table docs/MULTI-SYSTEM-DEMO.md quotes: per candidate, the rule, the counts, the offer and the truth."""
    lines = ["| Rule | From | To | Filled | Found | Overlap (from / to) | Pairs (1:1, m:1, 1:m, m:m) | Offer | Joined on Accept | True pairs found |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for c in r["candidates"]:
        k = c["counts"]
        ps = _pairs(ex, c, sd)
        lines.append(f"| {c['rule']} | `{c['from']['table']}.{c['from']['column']}` | `{c['to']['table']}.{c['to']['column']}` "
                     f"| {k['a_filled']} | {k['a_found']} | {round(100 * k['share_ab'])} % / {round(100 * k['share_ba'])} % "
                     f"| {k['pairs']} ({k['one_to_one']}, {k['many_to_one']}, {k['one_to_many']}, {k['many_to_many']}) "
                     f"| {k['offer']} | {k['joined']} | {sum(F.same(*p) for p in ps)} of {len(ps)} |")
    return "\n".join(lines)


def test_the_docs_quote_the_measured_result_table(counted):
    _, ex, sd, r = counted
    table = result_table(r, ex, sd)
    assert table in DOC.read_text(encoding="utf-8"), "run: python -m pytest tests/test_mlc_cross_match.py -k table -s; " \
                                                     "paste the printed table into docs/MULTI-SYSTEM-DEMO.md\n" + table
    assert Counter(c["counts"]["offer"] for c in r["candidates"]) == {"accept": 4, "finding": 9, "review": 9}


# ------------------------------------------------------------------------------------------------ XSRC1: the cards' masters
# KRUSGRAPH_CARD_MASTERS (fabric_backend/card_masters.py): the masters the source cards name (Fortnox, HubSpot, Finance
# and Supply Chain) take part once their tables have landed, and Business Central's orders are facts. The fifth schema,
# fortnox, is asked for by name (demo.FIVE); the four schemas above are unchanged, with the switch on or off.
from fabric_backend import card_masters as CM  # noqa: E402
from fabric_backend import document_links as DL  # noqa: E402


@pytest.fixture
def cards_on(monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")


@pytest.fixture(scope="module")
def five():
    mp = pytest.MonkeyPatch()
    mp.setenv(CM.FLAG, "1")
    s, ex = demo.sqlite(data=demo.tables(schemas=demo.FIVE))
    sd = X.sides(s)
    r = X.count(s, ex, limit=100)              # 36 candidates: more than one Check counts (MAX_COUNTED)
    mp.undo()
    return s, ex, sd, r


def _entity5() -> dict:
    ent = dict(F.entity_of())
    t, w = demo.tables(schemas=demo.FIVE), demo.world(schemas=demo.FIVE)
    for row, e in zip(t["fortnox"]["customers"][2], w["fortnox"]["customers"]):
        ent[("fortnox", (row[0],))] = e
    return ent


def _same5(ent, a, b) -> bool:
    return ent.get(a) is not None and ent.get(a) == ent.get(b)


def test_the_fifth_schema_is_asked_for_by_name_and_the_four_stay_as_they_were():
    t = demo.tables(schemas=demo.FIVE)
    assert list(t) == ["d365", "sfdc", "m3", "ebs", "fortnox"] and {k: t[k] for k in demo.SCHEMAS} == demo.tables()
    assert t["fortnox"]["customers"][0] == ["CustomerNumber", "Name", "OrganisationNumber", "VATNumber", "Email"]
    card = json.loads((Path(X.__file__).with_name("sources") / "fortnox.json").read_text(encoding="utf-8"))["match"]
    assert set(t["fortnox"]["customers"][0]) == {*card["key"], card["name_column"], *card["identifier_columns"],
                                                 *card["domain_columns"]}       # only the names the card gives
    assert demo.counts(schemas=demo.FIVE)["fortnox.customers"] == 20
    text = json.dumps(t["fortnox"], default=str).lower()
    assert all(h.endswith(".example") for h in re.findall(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+\.[a-z]+", text))
    cells = demo.notebook_cells(schemas=demo.FIVE)
    assert demo.notebook_cells() == demo.notebook_cells(schemas=demo.SCHEMAS) and cells != demo.notebook_cells()
    assert json.dumps(list(demo.FIVE)) in cells[1][1] and cells[2][1].endswith(demo.FORTNOX_GENERATOR)
    assert "DRY_RUN = True" in cells[1][1] and "generate_fortnox(SEED)" in cells[3][1]
    ns: dict = {}
    exec(compile(cells[2][1], "g", "exec"), ns)
    data = ns["generate"](demo.SEED)[0]
    data.update(ns["generate_fortnox"](demo.SEED)[0])
    assert data == t                                                       # the notebook writes what is counted


def test_without_the_switch_fortnox_takes_no_part_and_the_four_count_the_same_either_way(monkeypatch, counted):
    monkeypatch.delenv(CM.FLAG, raising=False)
    s5, _ = demo.sqlite(data=demo.tables(schemas=demo.FIVE))
    assert list(X.sides(s5)) == ["d365", "sfdc", "m3", "ebs"] and CM.masters() is X.MASTERS
    s, ex = demo.sqlite()
    docs, links = DL.documents(s), DL.candidates(s)
    monkeypatch.setenv(CM.FLAG, "1")
    assert X.count(s, ex) == counted[3] and X.sides(s) == counted[2]       # no card master, no BC: the same answer
    assert (DL.documents(s), DL.candidates(s)) == (docs, links)


def test_with_the_switch_the_card_master_is_a_side_with_the_same_rules(five):
    _, _, sd, r = five
    assert (sd["fortnox"]["table"], sd["fortnox"]["key"], sd["fortnox"]["number"], sd["fortnox"]["system"]) == \
        ("fortnox.customers", ["CustomerNumber"], "CustomerNumber", "Fortnox")
    assert sd["fortnox"]["facts"] == [] and [k for *_, k in sd["fortnox"]["identifiers"]] == ["organisation number", "vat id"]
    ours = [c for c in r["candidates"] if "fortnox" in (c["from"]["schema"], c["to"]["schema"])]
    assert Counter(c["rule"] for c in ours) == {"M1": 4, "M2": 3, "M5": 4, "M6": 3}
    assert all(c["to"]["schema"] == "fortnox" for c in ours)                  # Fortnox is last in the plan's order


def test_the_fifth_schema_has_a_known_answer(five):
    """Right: Fortnox's VAT ids against M3's, offered and every joined pair the same company. Wrong: Fortnox's own
    numbers equal Dynamics 365's (M3's) numbers by coincidence: a finding, never offered, no pair the same company.
    Ambiguous: customer 9 twice in Fortnox (one-to-many, reported, never joined) and Kilo Foods AB against Kilo Foods
    Ltd (a name, review only)."""
    _, ex, sd, r = five
    ent = _entity5()
    offered = sorted(c["id"] for c in r["candidates"] if c["counts"]["offer"] == "accept")
    assert offered == sorted([
        "match:sfdc.Account.M3_Customer_No__c>m3.OCUSMA.CUNO", "match:sfdc.Account.VAT_Number__c>ebs.HZ_PARTIES.TAX_REFERENCE",
        "match:d365.account.accountnumber>m3.OCUSMA.CUNO", "match:sfdc.Account.AccountNumber>ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER",
        "match:m3.OCUSMA.VRNO>fortnox.customers.VATNumber"])
    for c in r["candidates"]:
        if c["counts"]["offer"] == "accept":
            joined = _pairs(ex, c, sd, joined=True)
            assert len(joined) == c["counts"]["joined"] > 0 and all(_same5(ent, *p) for p in joined), c["id"]
    vat = _by(r, "M1", "m3.VRNO", "fortnox.VATNumber")["counts"]
    assert (vat["b_filled"], vat["b_found"], vat["one_to_one"], vat["one_to_many"], vat["joined"]) == (18, 18, 16, 2, 16)
    assert any("more than one fortnox.customers" in w for w in vat["warnings"])
    m2 = _by(r, "M2", "d365.accountnumber", "fortnox.CustomerNumber")
    assert (m2["counts"]["a_found"], m2["counts"]["offer"]) == (22, "finding")
    assert not any(_same5(ent, *p) for p in _pairs(ex, m2, sd))
    kilo = _by(r, "M5", "ebs.PARTY_NAME", "fortnox.Name")
    assert kilo["counts"]["pairs"] == 1 and not any(_same5(ent, *p) for p in _pairs(ex, kilo, sd))
    d365_vat = _by(r, "M1", "d365.new_vatnumber", "fortnox.VATNumber")["counts"]     # the orgnr and the group VAT id
    assert (d365_vat["a_filled"], d365_vat["a_found"], d365_vat["offer"]) == (13, 11, "finding")


def test_recall_for_fortnox_every_pair_with_the_same_vat_id_is_found(five):
    _, ex, sd, r = five
    t, w = demo.tables(schemas=demo.FIVE), demo.world(schemas=demo.FIVE)
    m3 = {F.ident(row[3]): (row[0], row[1]) for row in t["m3"]["OCUSMA"][2]}
    want = {frozenset((("m3", m3[F.ident(row[3])]), ("fortnox", (row[0],))))
            for row in t["fortnox"]["customers"][2] if row[3] and F.ident(row[3]) in m3}
    got = {frozenset(p) for p in _pairs(ex, _by(r, "M1", "m3.VRNO", "fortnox.VATNumber"), sd)}
    assert want and want == got and len(want) == 18


def test_the_gold_over_five_schemas_holds_one_company_per_key(five, monkeypatch):
    monkeypatch.setenv(CM.FLAG, "1")
    s, ex, _, r = five
    items = X.decide(X.merge([X.card(c) for c in r["candidates"]], None),
                     [{"item": c["id"], "review": "accepted"} for c in r["candidates"] if c["counts"]["offer"] == "accept"])
    sql = X.gold_sql(X.accepted(items), s)
    assert "fact_fortnox_customers" not in sql and "'fortnox'" in sql["xref_customer"]
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    try:
        for q in sql.values():
            con.execute(_lite(q))
        rows = con.execute("SELECT source_system, source_key, customer_key FROM gold.xref_customer").fetchall()
        ent = _entity5()
        by_key: dict = {}
        for sysname, key, ck in rows:
            by_key.setdefault(ck, set()).add(ent[(sysname, tuple(key.split("|")))])
        assert {k: v for k, v in by_key.items() if len(v - {None}) > 1 or (None in v and len(v) > 1)} == {}
        assert sum(1 for x, *_ in rows if x == "fortnox") == 20
    finally:
        con.commit()
        con.execute("DETACH DATABASE gold")


# Business Central, invented rows (Alpha AB ...), the pack's names: Customer, SALES_HEADER, SALES_LINE,
# SALES_INVOICE_HEADER; Salesforce's Account, Opportunity and Order.
def _bc_data():
    s = "string"
    cust = [(f"C{i:04d}", f"{n} AB", f"info@{n.lower()}.example", None) for i, n in enumerate(("Alpha", "Bravo", "Charlie"))]
    head = [("1", f"SO{i:05d}", f"C{i % 3:04d}") for i in range(12)] + [("0", "SO00000", "C0001")]   # a quote, same No.
    line = [("1", f"SO{i:05d}", str(10 * k)) for i in range(12) for k in (1, 2)]
    inv = [(f"PSI{i:05d}", f"C{i % 3:04d}") for i in range(12)]
    acc = [(f"001{i:015d}", f"{n} AB", f"C{i:04d}") for i, n in enumerate(("Alpha", "Bravo", "Charlie"))]
    order = [(f"801{i:015d}", acc[i % 3][0], f"{i:08d}", f"SO{i:05d}") for i in range(12)]
    opp = [(f"006{i:015d}", acc[i % 3][0], f"SO{i:05d}", f"PSI{i:05d}") for i in range(12)]
    return {"bc": {"Customer": (["No", "Name", "E_Mail", "Home_Page"], [s] * 4, cust),
                   "SALES_HEADER": (["DOCUMENT_TYPE", "NO", "SELL_TO_CUSTOMER_NO"], [s] * 3, head),
                   "SALES_LINE": (["DOCUMENT_TYPE", "DOCUMENT_NO", "LINE_NO"], [s] * 3, line),
                   "SALES_INVOICE_HEADER": (["NO", "SELL_TO_CUSTOMER_NO"], [s] * 2, inv)},
            "sfdc": {"Account": (["Id", "Name", "AccountNumber"], [s] * 3, acc),
                     "Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber"], [s] * 4, order),
                     "Opportunity": (["Id", "AccountId", "BC_Order_No__c", "BC_Invoice_No__c"], [s] * 4, opp)}}


def test_business_central_orders_are_facts_and_its_headers_documents_only_with_the_switch(monkeypatch):
    s, ex = demo.sqlite(data=_bc_data())
    monkeypatch.delenv(CM.FLAG, raising=False)
    assert X.sides(s)["bc"]["facts"] == [] and "bc" not in DL.documents(s)
    monkeypatch.setenv(CM.FLAG, "1")
    bc = X.sides(s)["bc"]
    assert bc["facts"] == [{"table": "bc.SALES_HEADER", "cols": ["SELL_TO_CUSTOMER_NO"]}]
    assert [ln["table"] for ln in bc["lines"]] == ["bc.SALES_LINE"]
    assert [(d["table"], d["key"], d["concept"]) for d in DL.documents(s)["bc"]] == [
        ("bc.SALES_HEADER", ["DOCUMENT_TYPE", "NO"], "order"), ("bc.SALES_INVOICE_HEADER", ["NO"], "invoice")]
    links = {c["id"]: c["rule"] for c in DL.candidates(s)}
    assert links["dlink:sfdc.Order.OrderReferenceNumber>bc.SALES_HEADER.NO"] == "D1"
    assert links["dlink:sfdc.Opportunity.BC_Order_No__c>bc.SALES_HEADER.NO"] == "D0"
    assert links["dlink:sfdc.Opportunity.BC_Invoice_No__c>bc.SALES_INVOICE_HEADER.NO"] == "D0"
    r = DL.count(s, ex)
    head = next(c for c in r["candidates"] if c["id"] == "dlink:sfdc.Opportunity.BC_Order_No__c>bc.SALES_HEADER.NO")
    inv = next(c for c in r["candidates"] if c["id"] == "dlink:sfdc.Opportunity.BC_Invoice_No__c>bc.SALES_INVOICE_HEADER.NO")
    assert head["counts"]["offer"] != "accept"          # a quote and an order share SO00000: a duplicated number
    assert inv["counts"]["offer"] == "accept"           # 12 distinct values, every one found once: proposed, not assumed
    m = X.count(s, ex)
    acc = [c for c in m["candidates"] if c["counts"]["offer"] == "accept"]
    assert [c["id"] for c in acc] == ["match:sfdc.Account.AccountNumber>bc.Customer.No"]
    items = X.decide(X.merge([X.card(c) for c in m["candidates"]], None), [{"item": acc[0]["id"], "review": "accepted"}])
    sql = X.gold_sql(X.accepted(items), s)
    assert list(sql)[2:] == ["fact_bc_sales_header", "fact_bc_sales_line", "fact_sfdc_opportunity"]
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    try:
        for q in sql.values():
            con.execute(_lite(q))
        assert con.execute("SELECT COUNT(*), COUNT(customer_key) FROM gold.fact_bc_sales_header").fetchone() == (13, 13)
        assert con.execute("SELECT COUNT(*) FROM gold.fact_bc_sales_line").fetchone() == (24,)   # no line doubles
    finally:
        con.commit()
        con.execute("DETACH DATABASE gold")
