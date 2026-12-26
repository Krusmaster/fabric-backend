"""WEEK2 (25 December 2026): the section "25 December 2026" on /docs/whats-new, above the first week. It names the three
docs pages of that day and links each, links each change on GitHub, and its numbers are the pages' own. The page-wide
checks (links answer, no banned word, the two sketches) are in tests/test_whatsnew1.py."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PATH = "/docs/whats-new"
DAY = "25 December 2026"
FIRST_WEEK = "18–25 December 2026"
GROUPS = ["New docs pages", "Wording that says what has been tested", "Accessibility",
          "The tools and the hosted service", "The site"]              # WEEK3: the last two
NEW_PAGES = ["/docs/reference/when-a-call-fails", "/docs/reference/example-calls", "/docs/reference/glossary"]
WEEK3 = [583, 585, 589, 590, 593, 597, 598, 610]                   # added by WEEK3; tests/test_week3_whatsnew.py
CHANGES = sorted([600, 601, 602, 603, 604, 605, 606, 607, 608] + WEEK3)


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        with TestClient(server.build_app()) as c:
            yield c


@pytest.fixture(scope="module")
def section(client):
    text = client.get(PATH).text
    start = text.index(f'<h2 id="{pages._slug(DAY)}">{DAY}</h2>')
    end = text.index(f'<h2 id="{pages._slug(FIRST_WEEK)}">')
    assert start < end                                             # the newest section first
    return text[start:end]


def test_the_day_is_the_first_section_of_the_page():
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    # WEEK4: newer days stand above it (tests/test_week4_whatsnew.py); the day stays right above the first week
    assert re.findall(r"^#### (.+)$", md, flags=re.M)[-2:] == [DAY, FIRST_WEEK]


def test_its_groups_come_in_order_and_each_new_page_is_linked(client, section):
    order = [section.index(f"<strong>{g}</strong>") for g in GROUPS]
    assert order == sorted(order)
    for path in NEW_PAGES:
        assert f'href="{path}"' in section, path
        assert client.get(path).status_code == 200, path
    assert "<figure" not in section                                # the page keeps its two sketches (ICON1)


def test_each_change_of_the_day_is_linked_once(section):
    linked = [int(n) for n in re.findall(r'href="https://github\.com/Krusmaster/fabric-backend/pull/(\d+)"', section)]
    assert sorted(linked) == CHANGES


def test_its_numbers_are_the_pages_own(client):
    md = {x["path"]: x["md"] for x in pages.docs_pages()}
    day = md[PATH][md[PATH].index(f"#### {DAY}"):md[PATH].index(f"#### {FIRST_WEEK}")]
    kinds = re.findall(r"^#### `?([a-z_]+)`?$", md["/docs/reference/when-a-call-fails"], flags=re.M)
    assert f"each of the {len(kinds)} error kinds" in " ".join(day.split()), len(kinds)
    examples = md["/docs/reference/example-calls"]
    count = int(re.search(r"(\d+) tools", examples).group(1))
    assert f"each of the {count} tools" in " ".join(day.split()), count
