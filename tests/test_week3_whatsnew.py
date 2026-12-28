"""WEEK3 (26 December 2026): the section "25 December 2026" on /docs/whats-new also has the changes of that day that
WEEK2 left out (#583, #585, #589, #590, #593, #597, #598) and #610. Every pull request merged on 25 December 2026 (UTC)
is linked once in that section, except those that have their line in the first week's section and the two that are the
page itself. The list of the day is fixed here, read from GitHub on 26 December 2026; no test calls the network."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, sap_pack, server

PATH = "/docs/whats-new"
DAY = "25 December 2026"
FIRST_WEEK = "18–25 December 2026"
MERGED_ON_THE_DAY = list(range(583, 611))                           # #583 (00:13Z) to #610 (23:49Z), all 28 merged
IN_THE_FIRST_WEEK = [584, 586, 587, 588, 591, 592, 594, 595, 596]   # their lines were written with the first week
THE_PAGE_ITSELF = [599, 609]                                        # the page (WHATSNEW1) and this section (WEEK2)
IN_THE_DAY = sorted(set(MERGED_ON_THE_DAY) - set(IN_THE_FIRST_WEEK) - set(THE_PAGE_ITSELF))
ADDED = [583, 585, 589, 590, 593, 597, 598, 610]
SWITCHES = {589: "KRUSGRAPH_ONTOLOGY_HONEST_CHECK", 597: "KRUSGRAPH_ONTOLOGY_HONEST_CHECK",
            598: "KRUSGRAPH_TOKEN_SWEEP_TIMER"}
PULL = r"https://github\.com/Krusmaster/fabric-backend/pull/(\d+)"


@pytest.fixture(scope="module", params=["", "1"], ids=["registration-off", "registration-on"])
def sections(request):
    """The day's section and the first week's, as HTML."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
        with TestClient(server.build_app()) as c:
            text = c.get(PATH).text
    text = text[:text.index("</article>")]
    start = text.index(f'<h2 id="{pages._slug(DAY)}">{DAY}</h2>')
    end = text.index(f'<h2 id="{pages._slug(FIRST_WEEK)}">')
    return text[start:end], text[end:]


def _day_md() -> str:
    md = next(x for x in pages.docs_pages() if x["path"] == PATH)["md"]
    return md[md.index(f"#### {DAY}"):md.index(f"#### {FIRST_WEEK}")]


def test_the_fixed_list_is_whole():
    assert len(MERGED_ON_THE_DAY) == 28 and set(ADDED) <= set(IN_THE_DAY)
    assert len(IN_THE_DAY) == 17 and IN_THE_DAY == sorted(ADDED + list(range(600, 609)))


def test_every_change_merged_on_the_day_is_linked_once_in_the_section(sections):
    day, first_week = sections
    linked = [int(n) for n in re.findall(f'href="{PULL}"', day)]
    assert sorted(linked) == IN_THE_DAY                            # each once, and no other
    earlier = [int(n) for n in re.findall(f'href="{PULL}"', first_week)]
    for n in IN_THE_FIRST_WEEK:                                    # the rest of the day has its one line there
        assert earlier.count(n) == 1 and n not in linked, n
    for n in THE_PAGE_ITSELF:
        assert n not in linked + earlier, n


def test_a_line_behind_a_switch_names_it_and_says_off_by_default():
    lines = re.split(r"\n(?=- )", _day_md())
    for number, switch in SWITCHES.items():
        line = " ".join(next(x for x in lines if f"/pull/{number})" in x).split())
        assert f"`{switch}`" in line, number
        assert "off by default" in line.lower(), number
    assert "operator turns it on" in " ".join(_day_md().split())


def test_the_sap_line_links_the_list_and_its_numbers_are_the_packs(sections):
    assert 'href="/docs/concepts/sap-on-fabric#what-the-sap-pack-recognises"' in sections[0]
    pack = sap_pack.shipped("sap")      # the dated line is about the files, whichever switches are on
    rels = pack["relationships"]
    day = " ".join(_day_md().split())
    assert f"each of its {len(pack['tables'])} tables" in day
    made = re.search(r"holds (\d+) links between them, in \d+ parts\. (\d+) links are applied to a plan and (\d+) are "
                     r"listed only", pages.sap_pack_table_md())
    assert made and int(made.group(1)) == len(rels)
    assert f"each of its {made.group(1)} links, {made.group(2)} applied to a plan and {made.group(3)} listed only" in day
