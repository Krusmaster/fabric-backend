"""Round APTEST1: a guard over every browser test of /app (each tests/*_browser.js that signs in through /app/callback),
read as text, no browser. /app draws each new bubble with a short rise from opacity .3 (app.css: app-rise); axe-core
reads the colours as drawn at that moment, so an axe run that catches a bubble mid-rise reports a colour-contrast
failure that is not there. That race failed CI more than once (tests/appol2_app_browser.js, then a sample walk), each
time patched in one file. tests/app_settle.js waits for it once for all: settle(page).

The rule: before each `axe.run(` the file settles the page (settle(page), or a wait on document.getAnimations()), and
between that wait and the axe run nothing acts on the page (no click, press, key, fill, navigation or reload). A new
browser test of /app that runs axe without it fails here, with the file and the line."""
from __future__ import annotations

import re
from pathlib import Path

TESTS = Path(__file__).parent
SETTLED = re.compile(r"\bsettle\(|getAnimations\(")
ACTS = re.compile(r"\.(click|dblclick|press|fill|type|tap|check|goto|reload|dispatchEvent|selectOption)\(|keyboard\.|\bpress\(|\bopenAll\(")


def _app_browser_tests() -> list[Path]:
    return [p for p in sorted(TESTS.glob("*_browser.js")) if "/app/callback" in p.read_text(encoding="utf-8")]


def unsettled(text: str) -> list[str]:
    """Each axe.run in <text> that is not preceded by a settle, or has an action between the settle and the run."""
    lines = text.split("\n")
    bad = []
    for i, line in enumerate(lines):
        if "axe.run(" not in line:
            continue
        j = next((k for k in range(i, -1, -1) if SETTLED.search(lines[k])), None)
        if j is None:
            bad.append(f"line {i + 1}: axe.run without settle(page) before it")
            continue
        between = [f"line {k + 1}: {lines[k].strip()[:80]}" for k in range(j + 1, i) if ACTS.search(lines[k])]
        if between:
            bad.append(f"line {i + 1}: the page is acted on after the settle on line {j + 1}: " + "; ".join(between))
    return bad


def test_the_guard_sees_the_app_browser_tests():
    names = [p.name for p in _app_browser_tests()]
    assert "appol1_app_browser.js" in names and "appol2_app_browser.js" in names and "aptest1_keys_browser.js" in names
    assert sum("axe.run(" in (TESTS / n).read_text(encoding="utf-8") for n in names) >= 8


def test_every_axe_run_in_an_app_browser_test_comes_after_settle():
    bad = {p.name: b for p in _app_browser_tests() if (b := unsettled(p.read_text(encoding="utf-8")))}
    assert bad == {}, "run `await settle(page)` (tests/app_settle.js) right before injecting and running axe: " + repr(bad)


def test_the_rule_catches_a_run_without_settle_and_an_action_after_it():
    assert unsettled("await page.evaluate(AXE);\nconst x = await window.axe.run(document);") != []
    late = "await settle(page);\nawait chip('Next').click();\nawait page.evaluate(AXE);\nawait window.axe.run(document);"
    assert "acted on" in unsettled(late)[0]
    ok = "await settle(page); await page.evaluate(AXE);\nconst x = await window.axe.run(document);"
    assert unsettled(ok) == []
