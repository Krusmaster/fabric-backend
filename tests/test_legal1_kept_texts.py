"""Round LEGAL1: what the pages say is kept of names and counts, against the code that keeps it (operations.py,
flow_state.py, file_links.py, registration_store.py)."""
from pathlib import Path

import pytest

from fabric_backend import file_links, flow_state, operations, pages, registration_store

ROOT = Path(__file__).resolve().parents[1]
SECTION = "Background operations and the guided path"
PAGES = ["fabric_backend/page_templates/" + n for n in ("PRIVACY.md", "TRUST.md", "DOCS.md", "it.html", "home.html", "start.html")]
DOCS = ["SECURITY.md", "README.md", "docs/TRUST.md", "docs/TRUST-PACK.md", "docs/DPA-DRAFT.md", "docs/SELF-HOSTING.md"]


def flat(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_the_times_in_the_privacy_page_are_the_codes():
    assert (operations.TTL, flow_state.TTL, file_links.TTL) == (2 * 24 * 3600, 4 * 3600, 600)
    assert registration_store.PURGE_EVERY == 600
    text = flat(PAGES[0])
    for part in ("**Background operations, two days.**", "**The guided path, four hours after the latest change.**",
                 "**A file you download from the Krusgraph item, ten minutes at most.**", "at most every ten minutes",
                 "an expired record can remain in the table"):
        assert part in text, part


@pytest.mark.parametrize("name", PAGES + DOCS)
def test_no_page_says_that_nothing_is_kept(name):
    text = flat(name)
    for old in ("none of what Fabric returns is ever stored", "only for the duration of the request", "Nothing is kept after the request",
                "keeps none of it", "counts, sample rows and query results pass through", "Metadata, counts, requested samples",
                "No customer data is stored", "in transit."):
        assert old not in text, (name, old)


def test_the_pages_link_a_section_that_exists():
    slug = pages._slug(SECTION)
    assert f"## {SECTION}\n" in (ROOT / PAGES[0]).read_text(encoding="utf-8")
    for name in PAGES[1:]:
        assert f"/privacy#{slug}" in flat(name), name
