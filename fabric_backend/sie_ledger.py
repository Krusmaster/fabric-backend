"""E2E1 (27 December 2026): a SIE type 4 file against the ledger it was exported from: finding L7. With KRUSGRAPH_SIE4.

sie4.findings checks the file against itself (L2), so a file that lacks one whole voucher passes: the voucher is absent
from both sides of every sum. Here the ledger's own rows are the other side. Both are read as given and compared per
account and per voucher number; nothing is corrected, and which side is right is not said.

`compare(tables, ledger, columns)` -> the finding, or None when they agree. `compare_sql(...)` -> the per-account
difference as one statement for the landed tables (a draft: it is executed in the tests in SQLite, not in Fabric).
REPAMT1: `section(p, execute)` runs both comparisons in validate_plan when the plan holds the file's tables and the ledger."""
from __future__ import annotations

from decimal import Decimal

# Business Central's G/L Entry as the ledger: https://learn.microsoft.com/dynamics365/business-central/ (the pack's names).
BC = {"table": "G_L_ENTRY", "account": "G_L_ACCOUNT_NO", "voucher": "DOCUMENT_NO", "amount": "AMOUNT", "date": "POSTING_DATE"}
THEN = ("The SIE file and the ledger do not hold the same bookings. Look at the vouchers named, and ask for a new export "
        "if the file is the one that lacks them. Nothing is changed here.")


def _dec(v) -> Decimal:
    return Decimal(str(v)) if v not in (None, "") else Decimal(0)


def compare(tables: dict[str, list[dict]], ledger: list[dict], columns: dict = BC, year_no: int = 0) -> dict | None:
    """L7 for one company and one financial year. `tables`: sie4.read()'s tables; `ledger`: the ledger's rows. Only ledger
    rows inside the SIE year's dates are read when both sides have dates. A voucher is compared by its number as text;
    SIE's own series and number (A1, or 1 when the series is empty)."""
    from .sie4 import RULES
    years = [y for y in tables.get("SIE_YEAR", []) if y["YEAR_NO"] == year_no]
    lo, hi = ((str(years[0]["START_DATE"])[:10], str(years[0]["END_DATE"])[:10]) if len(years) == 1 else ("", ""))
    acc: dict[str, list] = {}
    vou: dict[str, list] = {}

    def add(side: int, account, voucher, amount):
        for d, k in ((acc, str(account)), (vou, str(voucher))):
            d.setdefault(k, [Decimal(0), Decimal(0), 0, 0])
            d[k][side] += _dec(amount) if d is acc else abs(_dec(amount))
            d[k][2 + side] += 1
    for t in tables.get("SIE_TRANSACTION", []):
        if t["YEAR_NO"] == year_no and t.get("COUNTS", True):      # a removed or added row (#BTRANS, #RTRANS) is not counted
            add(0, t["ACCOUNT_NO"], f"{t.get('SERIES') or ''}{t['VOUCHER_NO']}", t["AMOUNT"])
    for r in ledger:
        day = str(r.get(columns["date"]) or "")[:10]
        if day and lo and hi and not lo <= day <= hi:
            continue
        add(1, r[columns["account"]], r[columns["voucher"]], r[columns["amount"]])
    accounts = [{"account": k, "sie": v[0], "ledger": v[1], "difference": v[0] - v[1]} for k, v in sorted(acc.items()) if v[0] != v[1]]
    only_ledger = sorted(k for k, v in vou.items() if not v[2])
    only_sie = sorted(k for k, v in vou.items() if not v[3])
    differ = sorted(k for k, v in vou.items() if v[2] and v[3] and v[0] != v[1])
    if not (accounts or only_ledger or only_sie or differ):
        return None
    return {"rule": "L7", "what": RULES["L7"], "rows": len(accounts), "of": len(acc), "accounts": accounts,
            "vouchers_not_in_sie": only_ledger, "vouchers_not_in_ledger": only_sie, "vouchers_that_differ": differ,
            "then": THEN}


def _text(x: str, d) -> str:
    return f"CAST({x} AS STRING)" if d.name == "databricks" else f"CAST({x} AS NVARCHAR(50))"


def _accounts_sql(sie: str, ledger: str, columns: dict, d, year_no: int, counts: str, sie_where: str = "",
                  ledger_where: str = "") -> str:
    q = d.quote
    return (f"WITH s AS (\n  SELECT {_text(q('ACCOUNT_NO'), d)} AS account, SUM({q('AMOUNT')}) AS amount\n"
            f"  FROM {sie} WHERE {q('YEAR_NO')} = {int(year_no)} AND {counts}{sie_where} GROUP BY {_text(q('ACCOUNT_NO'), d)}\n"
            f"), l AS (\n  SELECT {_text(q(columns['account']), d)} AS account, SUM({q(columns['amount'])}) AS amount\n"
            f"  FROM {ledger}{ledger_where} GROUP BY {_text(q(columns['account']), d)}\n"
            f")\nSELECT COALESCE(s.account, l.account) AS account, COALESCE(s.amount, 0) AS sie, COALESCE(l.amount, 0) AS ledger,\n"
            f"       COALESCE(s.amount, 0) - COALESCE(l.amount, 0) AS difference\n"
            f"FROM s FULL OUTER JOIN l ON l.account = s.account\n"
            f"WHERE ROUND(COALESCE(s.amount, 0) - COALESCE(l.amount, 0), 2) <> 0")


def _vouchers_sql(sie: str, ledger: str, columns: dict, d, year_no: int, counts: str, sie_where: str = "",
                  ledger_where: str = "") -> str:
    """Per state (same, differ, only_sie, only_ledger): how many vouchers, and the first MAX_VOUCHERS by number. A voucher
    is its number as text; its amount is the sum of its rows' absolute amounts, as compare has it."""
    q = d.quote
    num = f"CONCAT(COALESCE({_text(q('SERIES'), d)}, ''), {_text(q('VOUCHER_NO'), d)})"
    doc = _text(q(columns["voucher"]), d)
    return (f"WITH s AS (\n  SELECT {num} AS voucher, SUM(ABS({q('AMOUNT')})) AS amount\n"
            f"  FROM {sie} WHERE {q('YEAR_NO')} = {int(year_no)} AND {counts}{sie_where} GROUP BY {num}\n"
            f"), l AS (\n  SELECT {doc} AS voucher, SUM(ABS({q(columns['amount'])})) AS amount\n  FROM {ledger}{ledger_where} GROUP BY {doc}\n"
            f"), v AS (\n  SELECT COALESCE(s.voucher, l.voucher) AS voucher, CASE WHEN l.voucher IS NULL THEN 'only_sie' "
            f"WHEN s.voucher IS NULL THEN 'only_ledger' WHEN ROUND(s.amount - l.amount, 2) <> 0 THEN 'differ' ELSE 'same' END AS state\n"
            f"  FROM s FULL OUTER JOIN l ON l.voucher = s.voucher\n"
            f"), n AS (\n  SELECT v.state, v.voucher, {d.count}(*) OVER (PARTITION BY v.state) AS n,\n"
            f"         ROW_NUMBER() OVER (PARTITION BY v.state ORDER BY v.voucher) AS rn FROM v\n"
            f")\nSELECT n.state, n.voucher, n.n FROM n WHERE n.rn <= {MAX_VOUCHERS} ORDER BY n.state, n.rn")


def compare_sql(ledger_table: str, d=None, sie_schema: str = "sie", columns: dict = BC, year_no: int = 0) -> str:
    """The accounts whose sums differ, as one statement: account, sie, ledger, difference. The caller limits the ledger to
    the same company and financial year (a view, or a WHERE added to the `l` part); `section` does both."""
    from .dialects import TSQL
    d = d or TSQL
    schema, name = ledger_table.split(".", 1) if "." in ledger_table else ("", ledger_table)
    return _accounts_sql(d.table(sie_schema, "SIE_TRANSACTION"), d.table(schema, name), columns, d, year_no,
                         f"{d.quote('COUNTS')} = {'TRUE' if d.name == 'databricks' else '1'}")


# ------------------------------------------------------------------------------------------------ REPAMT1: in validate_plan
MAX_ACCOUNTS, MAX_VOUCHERS, MAX_YEARS = 10, 10, 5
NOTE = ("Per account and voucher, the SIE file's counting rows against the ledger's rows inside the SIE financial year. This "
        "part names accounts with their sums, and voucher numbers; no text and no name. Which side is right is not said.")
NO_NAME = "a company without a name in the SIE file"   # its COMPANY_ID can be a sole trader's own number: never shown
_SIE_NEED = ("COMPANY_ID", "YEAR_NO", "SERIES", "VOUCHER_NO", "COUNTS", "ACCOUNT_NO", "AMOUNT")


def _joined(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def _bare(name: str) -> str:
    return str(name).split(".", 1)[-1]


def find(s) -> dict | None:
    """{sie: {role: Table}, ledgers: [(Table, columns)]} when the plan has a SIE file's transactions and years (sie4.py's
    tables) and at least one Business Central G/L Entry table, by their columns; None otherwise. A ledger's columns are
    BC's, with `company` when the table has the company column an export adds."""
    sie, ledgers = {}, []
    for t in sorted(s, key=lambda t: t.name.lower()):
        cols, name = {_joined(c.name): c.name for c in t.columns}, _joined(_bare(t.name))
        if name.endswith("sietransaction") and all(_joined(c) in cols for c in _SIE_NEED):
            sie.setdefault("transactions", t)
        elif name.endswith("sieyear") and all(_joined(c) in cols for c in ("COMPANY_ID", "YEAR_NO", "START_DATE", "END_DATE")):
            sie.setdefault("years", t)
        elif name.endswith("siecompany") and "companyid" in cols and "name" in cols:
            sie.setdefault("companies", t)
        elif "glentry" in name and all(_joined(BC[r]) in cols for r in ("account", "voucher", "amount", "date")):
            got = {r: cols[_joined(BC[r])] for r in ("account", "voucher", "amount", "date")}
            company = cols.get("company") or cols.get("companyname")
            ledgers.append((t, {**got, **({"company": company} if company else {})}))
    return {"sie": sie, "ledgers": ledgers} if "transactions" in sie and "years" in sie and ledgers else None


def _day(v) -> str:
    """'2027-01-01' from a date, an ISO text or SIE's own 20270101; '' for anything else."""
    from datetime import date
    t = "".join(ch for ch in str(v or "")[:10] if ch.isdigit())
    try:
        return date(int(t[:4]), int(t[4:6]), int(t[6:8])).isoformat() if len(t) == 8 else ""
    except ValueError:
        return ""


def _lit(v) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def _pl(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _one(p, execute, d, at: dict, t, columns: dict, y: dict, company) -> dict:
    """One company and one financial year against one ledger table."""
    from datetime import date, timedelta
    q = d.quote
    tx = at["sie"]["transactions"]
    of = {_joined(c.name): c for c in tx.columns}
    counts = q(of["counts"].name)
    if any(w in str(of["counts"].data_type).lower() for w in ("char", "text", "string")):
        counts = f"LOWER({_text(counts, d)}) IN ('true', '1')"
    else:
        counts += " = TRUE" if d.name == "databricks" else " = 1"
    end = (date.fromisoformat(y["end"]) + timedelta(days=1)).isoformat()      # an end day with a time of day is inside
    day = q(columns["date"])
    where = f" WHERE {day} >= {_lit(y['start'])} AND {day} < {_lit(end)}"
    if company is not None:
        where += f" AND {q(columns['company'])} = {_lit(company)}"
    args = (d.table(p.schema.schema, tx.name), d.table(p.schema.schema, t.name), columns, d, y["year_no"], counts,
            f" AND {q(of['companyid'].name)} = {_lit(y['company'])}", where)
    base = {"sie_company": y["name"] or NO_NAME, "financial_year": f"{y['start']} to {y['end']}", "ledger": t.name,
            **({"ledger_company": company} if company is not None and _joined(company) != _joined(y["company"]) else {})}
    accounts = [{"account": r["account"], **{k: Decimal(str(r[k])).quantize(Decimal("0.01")) for k in ("sie", "ledger", "difference")}}
                for r in execute(_accounts_sql(*args))]
    accounts.sort(key=lambda x: (-abs(x["difference"]), str(x["account"])))
    vouchers: dict[str, dict] = {}
    for r in execute(_vouchers_sql(*args)):
        v = vouchers.setdefault(str(r["state"]), {"count": int(r["n"]), "vouchers": []})
        v["vouchers"].append(str(r["voucher"]))
    n = {k: vouchers.get(k, {}).get("count", 0) for k in ("same", "differ", "only_sie", "only_ledger")}
    if not n["same"] + n["differ"] + n["only_ledger"]:
        return {**base, "compared": False, "why": f"{t.name} has no row inside the SIE financial year."}
    out = {**base, "compared": True, "agrees": not (accounts or n["differ"] or n["only_sie"] or n["only_ledger"])}
    shared = n["same"] + n["differ"]
    if not shared and accounts == []:
        out["agrees"] = True                       # the sums hold; the two number their vouchers differently
    if accounts:
        out["accounts_that_differ"] = len(accounts)
        out["accounts"] = accounts[:MAX_ACCOUNTS]
    if not shared:
        out["vouchers"] = "Not compared: no voucher number is in both, so the two number their vouchers differently."
    else:
        for state, key in (("only_ledger", "vouchers_not_in_sie"), ("only_sie", "vouchers_not_in_ledger"), ("differ", "vouchers_that_differ")):
            if n[state]:
                out[key] = {"count": n[state], "first": vouchers[state]["vouchers"]}
    if out["agrees"]:
        out["line"] = f"{base['sie_company']}: the SIE file and {t.name} agree on every account."
        return out
    parts = [f"{_pl(len(accounts), 'account')} with another sum"] if accounts else []
    if shared:
        parts += [f"{_pl(n[s], 'voucher')} {w}" for s, w in (("only_ledger", "only in the ledger"), ("only_sie", "only in the SIE file"),
                                                             ("differ", "with another amount")) if n[s]]
    return {**out, "rule": "L7", "line": f"{base['sie_company']}: " + ", ".join(parts) + ".", "then": THEN}


def section(p, execute) -> dict | None:
    """L7 for validate_plan, on a plan that holds both a SIE file's tables and the ledger (Business Central's G/L Entry):
    {rule, what, compared: [...], note}. None with KRUSGRAPH_SIE4 off or when a side is not in the plan. What cannot be
    paired (several companies without a company column, a company name that is on one side only) is said, not guessed."""
    from . import sie4
    if not sie4.on() or execute is None:
        return None
    at = find(p.schema)
    if at is None:
        return None
    from .dialects import of
    from .propose import error_text
    d = of(execute)
    q = d.quote
    out = {"rule": "L7", "what": sie4.RULES["L7"], "compared": [], "note": NOTE}
    try:
        yt, tt = at["sie"]["years"], at["sie"]["transactions"]
        col = lambda t, j: q({_joined(c.name): c.name for c in t.columns}[j])
        names = {}
        if "companies" in at["sie"]:
            ct = at["sie"]["companies"]
            names = {str(r["id"]): r["name"] for r in execute(
                f"SELECT {col(ct, 'companyid')} AS id, {col(ct, 'name')} AS name FROM {d.table(p.schema.schema, ct.name)}")}
        with_rows = {(str(r["id"]), int(r["y"])) for r in execute(
            f"SELECT DISTINCT {col(tt, 'companyid')} AS id, {col(tt, 'yearno')} AS y FROM {d.table(p.schema.schema, tt.name)}")}
        years = [{"company": str(r["id"]), "year_no": int(r["y"]), "name": names.get(str(r["id"])), "start": _day(r["a"]), "end": _day(r["b"])}
                 for r in execute(f"SELECT {col(yt, 'companyid')} AS id, {col(yt, 'yearno')} AS y, {col(yt, 'startdate')} AS a, "
                                  f"{col(yt, 'enddate')} AS b FROM {d.table(p.schema.schema, yt.name)}")]
        years = sorted((y for y in years if (y["company"], y["year_no"]) in with_rows), key=lambda y: (y["company"], -y["year_no"]))
        companies = {y["company"] for y in years}
        sides: list[tuple] = []                                        # (ledger table, columns, the company in it or None)
        for t, columns in at["ledgers"]:
            if "company" in columns:
                sides += [(t, columns, r["c"]) for r in execute(
                    f"SELECT DISTINCT {q(columns['company'])} AS c FROM {d.table(p.schema.schema, t.name)}") if r["c"] is not None]
            else:
                sides.append((t, columns, None))
        for y in years[:MAX_YEARS]:
            who = {"sie_company": y["name"] or NO_NAME, "financial_year": f"{y['start']} to {y['end']}"}
            mine = [x for x in sides if x[2] is not None and _joined(x[2]) in {_joined(y["name"] or ""), _joined(y["company"])} - {""}]
            if len(companies) == 1 and len(sides) == 1:
                mine = sides
            if not (y["start"] and y["end"]):
                out["compared"].append({**who, "compared": False, "why": "the SIE file gives no dates for the year."})
            elif len(mine) != 1:
                out["compared"].append({**who, "compared": False, "why": (
                    f"The SIE side has {_pl(len(companies), 'compan' + ('y' if len(companies) == 1 else 'ie'))} and the ledger side "
                    f"{len(sides)}, and which belong together is not clear from a company name that is the same on both.")})
            else:
                out["compared"].append(_one(p, execute, d, at, *mine[0][:2], y, mine[0][2]))
        if len(years) > MAX_YEARS:
            out["more"] = f"{len(years) - MAX_YEARS} more financial years were not compared; run validate_plan with fewer SIE files."
    except Exception as e:                                              # noqa: BLE001 - never breaks the check it sits in
        out["not_compared"] = error_text(e, p.schema)
    return out if out["compared"] or out.get("not_compared") else None
