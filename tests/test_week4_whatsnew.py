"""WEEK4 (26 December 2026): the section "26 December 2026" on /docs/whats-new, above "25 December 2026". Every pull
request merged on 26 December 2026 (UTC) up to #621 is linked once in that section, except the one that is the page
itself (#612, WEEK3). The list is fixed here, read from GitHub on 26 December 2026 after #621 was merged; no test calls
the network. The lines about the repository's own checks stand in one group that says nothing on a page, a tool or an
answer changes, and no line of the section says how long anything takes."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import infer, pages, server

PATH = "/docs/whats-new"
DAY = "26 December 2026"
DAY_BEFORE = "25 December 2026"
FIRST_WEEK = "18–25 December 2026"
MERGED_ON_THE_DAY = list(range(611, 622))                           # #611 (01:16Z) to #621 (13:14Z), all 11 merged
THE_PAGE_ITSELF = [612]                                             # WEEK3: the rest of "25 December 2026"
IN_THE_DAY = sorted(set(MERGED_ON_THE_DAY) - set(THE_PAGE_ITSELF))
GROUPS = ["New docs pages", "Corrected texts", "Repository maintenance"]
MAINTENANCE = [611, 613, 615, 616, 619, 620, 621]                   # checks, tests and tools of the repository
PULL = r"https://github\.com/Krusmaster/fabric-backend/pull/(\d+)"
# the maintenance lines say what changed, never that anything is quicker or smaller for a user
NO_SPEED = [r"\bfast", r"\bquick", r"\bspeed", r"\bslow", r"\bsooner\b", r"\bseconds\b", r"\bminutes?\b", r"\bsav(e|es|ed|ing|ings)\b",
            r"\bshorter\b", r"\b\d+(\.\d+)? ?(s|ms|GB|MB|%)\b"]


@pytest.fixture(scope="module", params=["", "1"], ids=["registration-off", "registration-on"])
def sections(request):
    """The day's section and everything under it, as HTML."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
        with TestClient(server.build_app()) as c:
            text = c.get(PATH).text
            answers = {p: c.get(p).status_code for p in ("/docs/faq", "/trust", "/docs/reference/glossary")}
    assert set(answers.values()) == {200}, answers
    text = text[:text.index("</article>")]
    start = text.index(f'<h2 id="{pages._slug(DAY)}">{DAY}</h2>')
    end = text.index(f'<h2 id="{pages._slug(DAY_BEFORE)}">{DAY_BEFORE}</h2>')
    assert start < end                                              # the newest section first
    return text[start:end], text[end:]


def _day_md() -> str:
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    return md[md.index(f"#### {DAY}"):md.index(f"#### {DAY_BEFORE}")]


def _lines() -> list[str]:
    return [" ".join(x.split()) for x in re.split(r"\n(?=- |\*\*)", _day_md()) if x.startswith("- ")]


def test_the_fixed_list_is_whole():
    assert len(MERGED_ON_THE_DAY) == 11 and len(IN_THE_DAY) == 10
    assert set(MAINTENANCE) < set(IN_THE_DAY)


def test_the_day_is_the_first_section_and_the_older_ones_follow():
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    assert re.findall(r"^#### (.+)$", md, flags=re.M)[-3:] == [DAY, DAY_BEFORE, FIRST_WEEK]      # APPDL1: newer days stand above it


def test_every_change_merged_on_the_day_is_linked_once_in_the_section(sections):
    day, older = sections
    linked = [int(n) for n in re.findall(f'href="{PULL}"', day)]
    assert sorted(linked) == IN_THE_DAY                             # each once, and no other
    earlier = [int(n) for n in re.findall(f'href="{PULL}"', older)]
    assert not set(MERGED_ON_THE_DAY) & set(earlier)                # and none of them in an older section


def test_its_groups_come_in_order_and_the_pages_it_names_are_linked(sections):
    day = sections[0]
    order = [day.index(f"<strong>{g}</strong>") for g in GROUPS]
    assert order == sorted(order)
    for href in ("/docs/faq", "/trust", "/docs/reference/glossary#the-rules-one-by-one"):
        assert f'href="{href}"' in day, href
    assert "<figure" not in day                                     # the page keeps its two sketches (ICON1)


def test_the_maintenance_lines_stand_in_their_group_and_claim_nothing_for_a_user():
    md = _day_md()
    group = md[md.index("**Repository maintenance**"):]
    assert "Nothing in this group changes a page, a tool or an answer." in " ".join(group.split())
    above = md[:md.index("**Repository maintenance**")]
    for n in IN_THE_DAY:
        assert (f"/pull/{n})" in group) is (n in MAINTENANCE), n
        assert (f"/pull/{n})" in above) is (n not in MAINTENANCE), n
    words = re.sub(r"\]\([^)]*\)", "]", " ".join(md.split()))       # the words, without link targets
    for pattern in NO_SPEED:
        assert not re.search(pattern, words, flags=re.I), pattern


def test_the_rule_line_names_the_rules_the_engine_has():
    line = next(x for x in _lines() if "/pull/617)" in x)
    keys = sorted(int(r[1:]) for r in infer.RULES if re.fullmatch(r"K\d+", r))
    rels = sorted(int(r[1:]) for r in infer.RULES if re.fullmatch(r"R\d+", r))
    assert keys == list(range(keys[-1] + 1)) and rels == list(range(rels[-1] + 1))
    assert f"K0–K{keys[-1]} and R0–R{rels[-1]}" in line
    assert "no answer" in line


def test_the_backup_line_says_what_the_trust_page_says():
    line = next(x for x in _lines() if "/pull/618)" in x)
    assert re.search(r"no backup of \S+'s own records is taken today", line)      # the product's name is a setting
    assert '"Planned"' in line
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        with TestClient(server.build_app()) as c:
            trust = " ".join(re.sub(r"<[^>]+>", " ", c.get("/trust").text).split())
    row = (pages.HERE / "page_templates" / "TRUST.md").read_text(encoding="utf-8")
    assert re.search(r"\| Planned \| No backup of our own records [^|]*is taken today\.", row)   # the row and its status
    assert re.search(r"No backup of our own records [^.]*is taken today", trust)
