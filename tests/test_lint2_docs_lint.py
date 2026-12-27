"""LINT2 (25 December 2026): tools/docs_lint.py reads what QA3 read by hand.

- its banned list is the round rules' whole list: every phrase is flagged in the prose of a site page, in Markdown and
  in HTML, also when a line break splits it, and never inside code (inline, a fenced block, <code>, <pre>);
- a bare "time", "save", "seconds" or a lower-case "ga" is no claim;
- an allowlist entry excuses the word it is for, and no other banned word on the same line;
- a banned word in a sentence that Python writes is found on the rendered page, once, and a sentence that a template
  holds is left to the template check;
- the real site passes with client registration off and on, and the pages that exist only with it on are read.
"""
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("docs_lint_lint2", ROOT / "tools" / "docs_lint.py")
lint = importlib.util.module_from_spec(_spec)
sys.modules["docs_lint_lint2"] = lint
_spec.loader.exec_module(lint)

# (a sentence with the claim, the words the lint names). The round rules' list, in its order.
CLAIMS = [
    ("It is faster than doing it by hand.", "faster"),
    ("The fastest route to a model.", "fastest"),
    ("A quicker start for the team.", "quicker"),
    ("A model in minutes.", "in minutes"),
    ("You have a model within minutes.", "within minutes"),
    ("The plan is there in a few seconds.", "in a few seconds"),
    ("You save time on every model.", "save time"),
    ("A time-saving tool.", "saving"),
    ("A real time-saver.", "time-saver"),
    ("The model is there in no time.", "in no time"),
    ("It saves the team a week.", "saves"),
    ("The savings are yours.", "savings"),
    ("What took a month we now build in an afternoon.", "an afternoon"),
    ("A proven method.", "proven"),
    ("It is integrated with the catalog.", "integrated with"),
    ("It works with every client.", "works with"),
    ("We are a partner of theirs.", "partner"),
    ("A certified workload.", "certified"),
    ("The workload is GA.", "GA"),
    ("The workload is generally available.", "generally available"),
    ("A validated model.", "validated"),
    ("It is the only tool for the job.", "the only"),
    ("A seamless hand-over.", "seamless"),
    ("A one-click install.", "one-click"),
    ("A self-learning engine.", "self-learning"),
    ("The service stores nothing.", "stores nothing"),
    ("Every link is verified.", "verified"),
    ("The official connector.", "official"),
    # BANNED1: the forms that slipped past the words above, and the claims in hours, days or weeks
    ("We are in a partnership with them.", "partnership"),
    ("It has their endorsement.", "endorsement"),
    ("It integrates with every catalog.", "integrates with"),
    ("It speeds up the work.", "speeds up"),
    ("A model in hours.", "in hours"),
    ("No more hours of manual work.", "hours of manual work"),
    ("Hours, not weeks.", "Hours, not weeks"),
    ("From weeks to minutes.", "From weeks to minutes"),
    ("We save you hours on each model.", "save you hours"),
]


def _plant(monkeypatch, tmp_path, name, text):
    """One file in place of the site's templates."""
    folder = tmp_path / "page_templates"
    folder.mkdir(exist_ok=True)
    p = folder / name
    p.write_text(text, encoding="utf-8")
    monkeypatch.setattr(lint, "ROOT", tmp_path)
    monkeypatch.setattr(lint, "TEMPLATES", folder)
    monkeypatch.setattr(lint, "site_files", lambda: [p])
    monkeypatch.setattr(lint, "_TEMPLATE_WORDS", [])
    monkeypatch.setattr(lint, "_IN_TEMPLATE", {})
    return p


def _words(findings):
    return [re.search(r"'(.*?)'", f.message).group(1) for f in findings]


def test_the_list_has_every_word_of_the_round_rules():
    said = " ".join(s for s, _ in CLAIMS)
    for b in lint.BANNED[lint.BANNED.index(r"\bfastest\b"):]:        # what LINT2 added
        assert re.search(b, said, flags=re.I), b
    for word in ("proven", "integrated with", "works with", "partner", "certified", "GA", "generally available", "validated",
                 "the only", "seamless", "one-click", "self-learning", "stores nothing", "verified", "official", "faster",
                 "in minutes", "save time", "an afternoon"):
        assert any(re.search(b, word, flags=re.I) for b in lint.BANNED), word


@pytest.mark.parametrize("sentence, word", CLAIMS, ids=[s for s, _ in CLAIMS])
def test_each_banned_phrase_is_flagged_on_a_page(monkeypatch, tmp_path, sentence, word):
    _plant(monkeypatch, tmp_path, "X.md", f"# A page\n\n{sentence}\n")
    out = lint.check_banned()
    assert [(f.line, f.message) for f in out] == [(3, f"banned in public text: '{word}'")], [str(f) for f in out]
    _plant(monkeypatch, tmp_path, "x.html", f"<main>\n<p>{sentence}</p>\n</main>\n")
    out = lint.check_banned()
    assert [(f.line, f.message) for f in out] == [(2, f"banned in public text: '{word}'")], [str(f) for f in out]


@pytest.mark.parametrize("sentence, word", CLAIMS, ids=[s for s, _ in CLAIMS])
def test_the_same_phrase_inside_code_is_not_flagged(monkeypatch, tmp_path, sentence, word):
    _plant(monkeypatch, tmp_path, "X.md", f"# A page\n\n```text\n{sentence}\n```\n\nThe answer says `{sentence}` there.\n\n"
                                          f"~~~\n{sentence}\n~~~\n\n<pre>\n{sentence}\n</pre>\n\nRead it.\n")
    assert lint.check_banned() == []
    _plant(monkeypatch, tmp_path, "x.html", f"<main>\n<pre>\nfirst line\n{sentence}\n</pre>\n<p>The answer says <code>{sentence}</code>.</p>\n"
                                            f"<script>\nvar s = \"{sentence}\";\n</script>\n<!-- {sentence} -->\n<p>Read it.</p>\n</main>\n")
    assert lint.check_banned() == []


def test_the_line_after_a_code_block_is_prose_again(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "X.md", "```\nseamless\n```\nA seamless start.\n")
    assert [(f.line, w) for f, w in zip(lint.check_banned(), ["seamless"])] == [(4, "seamless")]
    assert len(lint.check_banned()) == 1
    _plant(monkeypatch, tmp_path, "x.html", "<pre>\nseamless\n</pre>\n<p>A seamless start.</p>\n")
    assert [f.line for f in lint.check_banned()] == [4]


def test_a_phrase_that_the_line_break_splits_is_flagged_once(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "X.md", "intro\nThe workload is generally\navailable, and it works\nwith every client.\n")
    out = lint.check_banned()
    assert [(f.line, w) for f, w in zip(out, _words(out))] == [(2, "generally available"), (3, "works with")]
    assert out[0].text == "The workload is generally available, and it works"


def test_a_bare_time_word_a_save_button_and_a_lower_case_ga_are_no_claim(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "X.md", "The call has a time budget; the first time it reads the schema.\n"
                                          "`rate_limited` gives `retry_after` in seconds. The token lives for 60 minutes.\n"
                                          "Save the file, then compare it with the one saved last time.\n"
                                          "It was built one afternoon in May; the ga4 export is a source.\n"
                                          "Krusgraph is MIT licensed, open source under the MIT licence.\n"
                                          "Within the first 72 hours it can be cancelled; the hours with no invoice are counted.\n"
                                          "The chat keeps its decisions for 4 hours; a changed list takes 12–24 hours to show.\n")
    assert lint.check_banned() == []


def test_an_allowlisted_use_is_not_flagged_and_another_word_on_its_line_still_is(monkeypatch, tmp_path):
    p = _plant(monkeypatch, tmp_path, "X.md", "intro\nThat SAP S/4HANA uses the same values is not verified.\n"
                                              "The route is not verified, and it is seamless.\n")
    file = lint.rel(p)
    monkeypatch.setattr(lint, "ALLOW", [("banned", file, r"\bnot verified\b", "A denial: the page says what has not been verified."),
                                        ("banned", file, r"never a verified fact", "An entry that covers nothing on the page.")])
    found = lint.check_banned()
    assert _words(found) == ["verified", "seamless", "verified"]
    left, unused = lint.apply_allow(found)
    assert [(f.line, w) for f, w in zip(left, _words(left))] == [(3, "seamless")]
    assert [rx for _c, _f, rx, _w in unused] == [r"never a verified fact"]


def test_a_finding_that_both_modes_of_the_site_have_is_reported_once(monkeypatch):
    monkeypatch.setattr(lint, "ALLOW", [])
    a = lint.Finding("banned", "fabric_backend/x.py", 3, "banned in public text: 'seamless' (as rendered on /a: \"x\")", "a seamless x")
    b = lint.Finding("banned", "fabric_backend/x.py", 3, "banned in public text: 'seamless' (as rendered on /a, /b: \"x\")", "a seamless x")
    c = lint.Finding("banned", "fabric_backend/x.py", 3, "banned in public text: 'proven' (as rendered on /a: \"x\")", "a seamless x")
    assert lint.apply_allow([a, b, c])[0] == [a, c]


# ------------------------------------------------------------------ the rendered pages -----------------------------

PAGE = ('<html><body><nav><a href="/partners">Partners</a></nav><main><h1>Start</h1>'
        "<p>The engine is seamless, and it is not verified against a system.</p>"
        "<pre>seamless\none-click</pre><p>The state <code>verified</code> is a word of the tool.</p>"
        "<p>A page of the template says it is certified here.</p>"
        "</main><footer>Official site</footer></body></html>")


def test_the_prose_of_a_rendered_page_is_main_without_code_and_menus():
    prose = lint.rendered_prose(PAGE, True)
    assert prose.strip().startswith("Start The engine is seamless")
    assert "Partners" not in prose and "one-click" not in prose and "Official" not in prose and "state is a word" in prose
    assert [c[0] for c, _span in lint.rendered_claims(prose)] == ["seamless", "verified", "certified"]
    text = "It is seamless.\n\n```\nseamless\n```\n\nCall `verified`, see [the only page](/the-only/page).\n"
    assert [c[0] for c, _span in lint.rendered_claims(lint.rendered_prose(text, False))] == ["seamless", "the only"]


def test_a_rendered_claim_is_reported_unless_a_template_holds_it_or_an_entry_allows_it(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "X.md", "# Start\n\nA page of the template says it is\ncertified here.\n")
    monkeypatch.setattr(lint, "RENDERED_ALLOW", [(r"^/start$", r"\bnot verified\b", "A denial: not verified against a system."),
                                                 (r"^/other$", r"\bseamless\b", "An entry for another page.")])
    monkeypatch.setattr(lint, "RENDERED_USED", set())
    prose = lint.rendered_prose(PAGE, True)
    # "certified" is in the template (check_banned reports it there, with file and line); "not verified" is allowed
    assert [c[0] for c in lint.page_claims("/start", prose)] == ["seamless"]
    assert lint.RENDERED_USED == {0}
    assert [w for w in _words(lint.check_banned())] == ["certified"]
    # on a page no entry is for, the denial is reported too
    assert [c[0] for c in lint.page_claims("/elsewhere", prose)] == ["seamless", "verified"]


def test_a_rendered_claim_is_placed_in_the_python_file_that_wrote_it(monkeypatch, tmp_path):
    _plant(monkeypatch, tmp_path, "X.md", "# Start\n\nNothing of this.\n")
    (tmp_path / "fabric_backend").mkdir()
    (tmp_path / "fabric_backend" / "words.py").write_text('A = 1\nLEAD = ("The engine is seamless, and it is not verified "\n'
                                                          '        "against a system.")\n', encoding="utf-8")
    claims = {c: {"/start", "/again"} for c in lint.page_claims("/elsewhere", lint.rendered_prose(PAGE, True)) if c[0] == "seamless"}
    out = lint.locate_claims(claims)
    assert [(f.check, f.file, f.line) for f in out] == [("banned", "fabric_backend/words.py", 2)]
    assert out[0].message.startswith("banned in public text: 'seamless' (as rendered on /again, /start: ")
    # with no source that holds the words, the finding names the page
    (tmp_path / "fabric_backend" / "words.py").write_text("A = 1\n", encoding="utf-8")
    assert [f.file for f in lint.locate_claims(claims)] == ["<site /again>"]


def test_every_rendered_allow_entry_says_which_pages_what_and_why():
    assert len(lint.RENDERED_ALLOW) == len({(where, rx) for where, rx, _why in lint.RENDERED_ALLOW})
    for where, rx, why in lint.RENDERED_ALLOW:
        re.compile(where), re.compile(rx)
        assert len(why) > 20, (where, rx)
        assert not re.search(r"\b(MIT|licen[cs]e)\b", rx, flags=re.I), rx       # licence wording is no banned word
    for check, file, rx, why in lint.ALLOW:
        if check == "banned":
            assert not re.search(r"\b(MIT|licen[cs]e)\b", rx, flags=re.I), rx


# ------------------------------------------------------------------ the real site, in both modes ---------------------

@pytest.fixture(scope="module")
def real_run():
    findings, unused = lint.run(site=True)
    return findings, unused, {mode: list(pages) for mode, pages in lint.CRAWLED.items()}, set(lint.RENDERED_USED)


def test_the_real_site_passes_with_client_registration_off_and_on(real_run):
    findings, _unused, crawled, _used = real_run
    assert not findings, "\n".join(map(str, findings))
    assert set(crawled) == {"", "1", lint.SWITCHED}              # every mode was rendered
    off, on = set(crawled[""]), set(crawled["1"])
    switched = set(crawled[lint.SWITCHED])                       # LINKCHK2: the pages that exist only with a switch on
    assert set(lint.SWITCH_PAGES) <= switched and not set(lint.SWITCH_PAGES) & (off | on), sorted(switched - on)
    assert "/docs/explore-and-check/match-records-across-systems" in switched
    assert len([p for p in off if p.startswith("/docs")]) > 100
    only_on = sorted(p for p in on - off if p.startswith("/docs/") and not p.endswith(".md"))
    assert len(only_on) >= 8, only_on                            # QA3: the docs pages that exist only with registration on
    assert any(p.startswith("/docs/connect/") for p in only_on), only_on
    assert not [p for p in off - on if p.startswith("/docs")]    # and none exists only with it off


def test_no_allowlist_entry_of_the_real_site_is_for_nothing(real_run):
    """An entry another change made unused is printed by the tool and fails only with --strict (two docs changes can
    merge in either order); here: the entries are used today, apart from the ones a named open round removes."""
    _findings, unused, _crawled, used = real_run
    waits = [u for u in unused if "Remove this entry when" in u[3]]
    assert [u for u in unused if u not in waits] == [], unused
    assert used                                                  # the rendered pages needed their own entries


# ------------------------------------------------------------------ BANNED1: captions, diagrams, head, footer, JSON -----

def _plant_media(monkeypatch, tmp_path, name, text):
    static = tmp_path / "fabric_backend" / "static" / "media"
    static.mkdir(parents=True, exist_ok=True)
    p = static / name
    p.write_text(text, encoding="utf-8")
    _plant(monkeypatch, tmp_path, "X.md", "# Nothing here\n")
    return p


def test_a_claim_in_a_films_captions_is_found_with_its_line_and_the_timings_are_not_read(monkeypatch, tmp_path):
    p = _plant_media(monkeypatch, tmp_path, "film.en.vtt",
                     "WEBVTT\n\n1\n00:00:00.000 --> 00:00:02.500\nKrusgraph reads the tables.\n\n"
                     "2\n00:00:02.500 --> 00:00:05.000\nIt is seamless, and it works\nwith every client.\n")
    out = [f for f in lint.check_banned() if f.file == lint.rel(p)]
    assert [(f.line, w) for f, w in zip(out, _words(out))] == [(9, "seamless"), (9, "works with")]


def test_a_claim_drawn_in_a_diagram_is_found_but_not_its_attributes(monkeypatch, tmp_path):
    p = _plant_media(monkeypatch, tmp_path, "flow.svg",
                     '<svg xmlns="http://www.w3.org/2000/svg"><title>A flow</title>\n'
                     '<g id="seamless-route" class="verified"><text x="1" y="2">A one-click build</text></g>\n'
                     '<text><tspan>Not verified against data</tspan></text>\n</svg>\n')
    out = [f for f in lint.check_banned() if f.file == lint.rel(p)]
    assert [(f.line, w) for f, w in zip(out, _words(out))] == [(2, "one-click"), (3, "verified")]


def test_the_head_json_ld_attributes_and_footer_of_a_rendered_page_are_read():
    page = ('<html><head><title>A seamless start</title><meta name="description" content="The official guide.">'
            '<meta property="og:url" content="https://krusgraph.test/partners">'
            '<script type="application/ld+json">{"@type": "Article", "headline": "Proven keys", "url": "/the-only"}</script>'
            '</head><body><main><p>Plain words.</p><img src="/x.png" alt="A certified badge">'
            '<a href="/x" title="Integrated with the catalog">x</a><span data-x="validated">y</span></main>'
            '<footer>Official site</footer><script>var s = "one-click";</script></body></html>')
    extra = lint.rendered_extra(page, True)
    assert extra.split(" | ") == ["A seamless start", "The official guide.", "Proven keys", "A certified badge",
                                  "Integrated with the catalog", "Official site"]
    assert [c[0] for c, _span in lint.rendered_claims(extra)] == ["seamless", "official", "Proven", "certified",
                                                                  "Integrated with", "Official"]
    assert lint.rendered_extra("A seamless page in Markdown.", False) == ""


def test_the_server_cards_sentences_are_read_and_its_names_and_addresses_are_not():
    card = {"name": "com.example/seamless", "description": "A proven server.", "remotes": [{"url": "https://x.test/the-only"}],
            "tools": [{"name": "verify_build", "description": "Reads back what was built."}]}
    prose = lint.json_prose(card)
    assert prose == "A proven server. | Reads back what was built."
    assert [c[0] for c, _span in lint.rendered_claims(prose)] == ["proven"]
    assert "/mcp/server-card" in lint.JSON_PAGES


def test_the_real_captions_and_diagrams_are_read(real_run):
    files = {lint.rel(p) for p in lint.media_files()}
    assert "fabric_backend/static/media/krusgraph-cj-route.en.vtt" in files and "fabric_backend/static/cj-route.svg" in files
    assert not [f for f in files if "/fonts/" in f or "/katex/" in f]
    findings, _unused, crawled, _used = real_run
    assert not findings and all("/mcp/server-card" in pages for pages in crawled.values())
