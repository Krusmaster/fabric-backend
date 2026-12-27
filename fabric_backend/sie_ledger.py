"""E2E1 (27 December 2026): a SIE type 4 file against the ledger it was exported from: finding L7. With KRUSGRAPH_SIE4.

sie4.findings checks the file against itself (L2), so a file that lacks one whole voucher passes: the voucher is absent
from both sides of every sum. Here the ledger's own rows are the other side. Both are read as given and compared per
account and per voucher number; nothing is corrected, and which side is right is not said.

`compare(tables, ledger, columns)` -> the finding, or None when they agree. `compare_sql(...)` -> the per-account
difference as one statement for the landed tables (a draft: it is executed in the tests in SQLite, not in Fabric)."""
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


def compare_sql(ledger_table: str, d=None, sie_schema: str = "sie", columns: dict = BC, year_no: int = 0) -> str:
    """The accounts whose sums differ, as one statement: account, sie, ledger, difference. The caller limits the ledger to
    the same company and financial year (a view, or a WHERE added to the `l` part)."""
    from .dialects import TSQL
    d = d or TSQL
    q = d.quote
    text = (lambda x: f"CAST({x} AS STRING)") if d.name == "databricks" else (lambda x: f"CAST({x} AS NVARCHAR(50))")
    yes = "TRUE" if d.name == "databricks" else "1"
    schema, name = ledger_table.split(".", 1) if "." in ledger_table else ("", ledger_table)
    return (f"WITH s AS (\n  SELECT {text(q('ACCOUNT_NO'))} AS account, SUM({q('AMOUNT')}) AS amount\n"
            f"  FROM {d.table(sie_schema, 'SIE_TRANSACTION')} WHERE {q('YEAR_NO')} = {int(year_no)} AND {q('COUNTS')} = {yes} GROUP BY {text(q('ACCOUNT_NO'))}\n"
            f"), l AS (\n  SELECT {text(q(columns['account']))} AS account, SUM({q(columns['amount'])}) AS amount\n"
            f"  FROM {d.table(schema, name)} GROUP BY {text(q(columns['account']))}\n"
            f")\nSELECT COALESCE(s.account, l.account) AS account, COALESCE(s.amount, 0) AS sie, COALESCE(l.amount, 0) AS ledger,\n"
            f"       COALESCE(s.amount, 0) - COALESCE(l.amount, 0) AS difference\n"
            f"FROM s FULL OUTER JOIN l ON l.account = s.account\n"
            f"WHERE COALESCE(s.amount, 0) <> COALESCE(l.amount, 0)")
