"""Krusgraph (DEC1): the document links (fabric_backend/document_links.py, rounds DL1, DL2 and XL2) as the editor's
Decide step gets them in the review file, for the editor's unit tests.

Check writes each counted candidate into the review file's `document_links` (workload_api.with_document_links:
document_links.card, then document_links.merge). This script writes the same items, on synthetic rows only, to

    workload/Workload/app/items/ModelItem/dec1DocumentLinks.fixture.json

so dec1DocumentLinks.test.tsx renders exactly what the engine sends:
- `demo`: the multi-system demo (multi_system_demo.sqlite: one link to accept, five findings);
- `below`: a link whose total holds while one company with 10 or more values is below 95 % (XL2: no Accept);
- `few`: a link whose second company has fewer than 10 values (listed, does not decide: Accept is offered).

Run it from the repository root after document_links.py or multi_system_demo.py change:

    python workload/scripts/build_dlink_fixture.py           # writes the file
    python workload/scripts/build_dlink_fixture.py --check   # exit 1 when the file is stale

tests/test_dec1_document_link_card.py fails while the file differs from what this script writes.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = "workload/Workload/app/items/ModelItem/dec1DocumentLinks.fixture.json"
M3_LINK = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"


def _world(big: int, small_unique: int, small_shared: int):
    """Made-up rows: company XQ1 holds `big` order numbers; company ZZ9 holds `small_unique` of its own and
    `small_shared` that XQ1 holds too (ambiguous). A Salesforce order points at each number. The codes never reach a card."""
    from fabric_backend import multi_system_demo as demo
    refs = [f"{7000000 + i}" for i in range(1, big + small_unique + 1)]
    a, b = refs[:big], refs[big:]
    orders = [("XQ1", r) for r in a] + [("ZZ9", r) for r in b] + [("ZZ9", r) for r in a[:small_shared]]
    sf = {"Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber", "TotalAmount"], ["string"] * 4 + ["decimal(15,2)"],
                    [(f"8015g0000{i:09d}", "0015g0000aaaaaaaaa", f"{100 + i:08d}", r, Decimal("100.00"))
                     for i, r in enumerate(refs, 1)])}
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, [(co, no, "0000100100", "20260101") for co, no in orders])}
    return demo.sqlite(data={"sfdc": sf, "m3": m3})


def _filed(s, execute) -> tuple[list[dict], dict]:
    """The review file's document_links after Check (workload_api.count_document_links + with_document_links)."""
    from fabric_backend import cross_match as X, document_links as DL
    r = DL.count(X.dotted(s), execute)
    return DL.merge([DL.card(c) for c in r["candidates"]], []), DL.summary(r)


def render() -> str:
    sys.path.insert(0, str(ROOT))
    from fabric_backend import document_links as DL, multi_system_demo as demo
    items, summary = _filed(*demo.sqlite())
    below, _ = _filed(*_world(200, 8, 2))
    few, _ = _filed(*_world(400, 4, 5))
    out = {"wording": DL.WORDING, "summary_line": summary["line"], "demo": items,
           "below": next(m for m in below if m["id"] == M3_LINK), "few": next(m for m in few if m["id"] == M3_LINK)}
    return json.dumps(out, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    text, path = render(), ROOT / OUT
    if "--check" in argv:
        same = path.exists() and path.read_text(encoding="utf-8") == text
        print(f"{OUT}: {'current' if same else 'STALE: run python workload/scripts/build_dlink_fixture.py'}")
        return 0 if same else 1
    path.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
