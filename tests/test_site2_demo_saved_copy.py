# 21 December 2026, round SITE2.
"""Round SITE2: the docs and the app page say what the demo (demo.krusgraph.com) shows when the Fabric capacity is
paused: a saved copy of the synthetic shop data, the rows fabric_backend.seed.rows(42) makes, with a banner and tags;
units, not money; Ask only with the live capacity. The counts in the paragraph are the seed's own."""
from __future__ import annotations

import re

from fabric_backend import pages, seed

NAMES = {"customers": "customers", "categories": "categories", "products": "products", "addresses": "addresses",
         "orders": "orders", "order_items": "order lines"}
BANNED = ("works with", "integrated with", "partner", "certified", "verified", "validated", "official", "proven",
          "the only", "seamless", "one-click", "self-learning", "always", "instant", "fast", "second", "minute", "faster",
          "saves", "general availability", "lovable")


def _paragraph(md: str) -> str:
    text = re.sub(r"\s+", " ", md)
    start = text.index("When the Fabric capacity of the demo workspace is paused")
    return text[start:text.index("saved copy.", start + 60) + len("saved copy.")]


def test_both_pages_carry_the_saved_copy_paragraph_with_the_seeds_counts():
    rows = seed.rows(42)
    for md in (pages.docs_md(), pages.lovable_md()):
        p = _paragraph(md)
        assert "`fabric_backend.seed.rows(42)`" in p
        for table, words in NAMES.items():
            assert f"{len(rows[table])} {words}" in p, (table, p)
        assert "banner and tags" in p and "units, not money" in p and "Ask needs the live capacity" in p


def test_the_paragraph_makes_no_claim_and_names_no_tool():
    for md in (pages.docs_md(), pages.lovable_md()):
        low = _paragraph(md).lower()
        for word in BANNED:
            assert word not in low, word
        assert not re.search(r"(€|\bsek|\beur|\busd|\bkr)\s?\d|\$\s?\d", low)
