"""Round WEBT1 (21 December 2026): the browser scripts scroll where they say they do.

site.css gives the site's pages `scroll-behavior: smooth` (auto under reduced motion), and Chromium's window.scrollTo then
returns a promise that settles when the smooth scroll ends. A page.evaluate that returns it waits for the whole scroll
(up to 1.5 s a call in tests/n154_browser.js); one that does not looks before the page is there: the "Try a demo" check
(tests/browser_src1_pill.js) asked for 900 px and looked at about 60, two frames into the scroll, so most of each page
went unchecked. So every scrollTo and scrollBy in a browser script names its behavior (`behavior: 'instant'` for a
look at a place), and the two scripts that scroll a page step by step report each step where the page was not at the
place asked (`off`), which their tests require to be empty."""
from __future__ import annotations

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = sorted(TESTS.glob("*.js"))
COMMENT = re.compile(r"(^|\s)//.*$")             # a line comment (a URL's // has a colon before it)


def _calls(text: str, name: str):
    """Each call of `name` in the code (not in a // comment), as the 120 characters from its opening parenthesis."""
    for line in text.splitlines():
        code = COMMENT.sub("", line)
        for m in re.finditer(r"\b" + name + r"\(", code):
            yield code[m.end() - 1:m.end() + 119]


def test_there_are_browser_scripts():
    assert len(SCRIPTS) >= 80 and any("scrollTo(" in p.read_text(encoding="utf-8") for p in SCRIPTS)


def test_every_scroll_to_or_by_names_its_behavior():
    bare = [(p.name, c) for p in SCRIPTS for name in ("scrollTo", "scrollBy")
            for c in _calls(p.read_text(encoding="utf-8"), name) if not re.match(r"\(\s*\{[^}]*\bbehavior\s*:", c)]
    assert bare == [], bare


def test_the_step_by_step_scripts_report_where_the_page_was():
    for script, test in (("browser_src1_pill.js", "test_src1_sources_page.py"), ("demobtn1_launch_browser.js", "test_demobtn1_floating_button.py")):
        js = (TESTS / script).read_text(encoding="utf-8")
        assert "const at = Math.round(window.scrollY)" in js and "run.off.push({ y, at: r.at })" in js, script
        assert 'assert r["off"] == []' in (TESTS / test).read_text(encoding="utf-8"), test
