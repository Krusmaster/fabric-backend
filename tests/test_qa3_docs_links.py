"""QA3 (25 December 2026): every docs page as a reader gets it, with client registration off and on (production runs
with it on: eight more docs pages, which tools/docs_lint.py's own site does not render).

- every internal link on every docs page answers 200, or a 301 that ends on a 200, and its #anchor is an id on the page
  it lands on (/docs#x, an address from before the docs were split, counts when /docs's anchor map sends x to a page
  that has the id);
- none of the claim words the round rules ban is in the prose of a docs page. Code (<code>, <pre>) is not prose, as in
  tools/docs_lint.py. ALLOWED lists the uses that are not the claim the rule bans, each with its reason; an entry that
  matches nothing fails, so the list cannot outlive the text it excuses.
"""
import html as _html
import json
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

ORIGIN = "https://krusgraph.test"
SKIP = ("/mcp", "/oauth", "/.well-known/oauth", "/consent", "/check/event", "/admin", "/metrics")   # not pages: need a sign-in or a POST

# The round rules' list: time, speed and saving claims, and the claim words.
BANNED = re.compile(
    r"\b(?:faster|fastest|quicker|saves|savings?|time-saving|proven|integrated with|works with|partners?|certified|"
    r"generally available|validated|the only|seamless(?:ly)?|one-click|self-learning|stores nothing|verified|"
    r"official(?:ly)?)\b|\bGA\b", re.I)
GA = re.compile(r"\bga\b")                                   # "GA" is the status word; lower case is no word of the docs

# (a regex over the page's prose, the reason). What is left of the prose after these are taken out must hold no banned word.
ALLOWED = [
    # --- verify_build's own state name and what it means --------------------------------------------------------------
    (r"never \"verified\" for what it could not read", "verify_build's rule for its state name, a limit on the word."),
    (r"One line per item: verified, differs, or not checked", "The three state names verify_build answers with."),
    # --- denials: the page says something is not verified, not validated or not claimed ---------------------------------
    (r"\b(?:not|not yet|nor|never) (?:been )?verified\b|\bnot verified yet\b|\bis not\s+verified\b", "A denial: something has not been verified."),
    (r"(?:workloads )?not validated by Microsoft|has not been validated by Microsoft",
     "Fabric's own name for its tenant setting, and the statement that Microsoft has not validated the workload."),
    (r"claims? (?:a speed, a saving|no saving)", "A denial: the page says it claims no saving."),
    # --- another party's word or status ---------------------------------------------------------------------------------
    (r"Microsoft's status: (?:the data agent is )?GA\b|\bas GA, a feature of Microsoft Fabric|(?<=package )GA(?= Not tried)|"
     r"(?<=The data agent: )GA\b|(?<=Paste the link )GA\b",
     "Microsoft's own release status of a Microsoft feature, as Learn states it; no status of Krusgraph."),
    (r"generally available in Fabric since", "Fabric's release status of materialized lake views; no status of Krusgraph."),
    (r"partner API key|set up by you or your partner|business partner",
     "Monitor ERP's own name for its key, the reader's own supplier (tools/docs_lint.py ALLOW, audit DOCS4-14) and SAP's "
     "business-partner table; no partnership of Krusgraph."),
    (r"the partner, its roles|link from partner to customer|\(partner [12]\)|document flow, partners \(|Partners of sales, delivery|"
     r"holds the partners of deliveries|(?:item-level )?partner rows",
     "SAPDOC1: SAP's partner functions (VBPA) and business partner (BUT000, BUT050) in the SAP pack's own part titles, "
     "table names, link roles and reasons, as tools/sap_pack_table.py lists them; no partnership of Krusgraph."),
    (r"anyone who works with data engineering|how my team works with data engineering",
     "A user's quote: 'works with' as in 'does this work', no claim that two products fit."),
    # --- plain English, no claim ------------------------------------------------------------------------------------------
    (r"same official identifier", "A VAT or organisation number: an identifier an authority issued."),
    (r"the default and the only mode", "Says there is one mode; no comparison with another product."),
    (r"than the only one that exists", "The one schema spelling that exists."),
    (r"A validated decision is one you can follow back", "Defines the phrase as traceable, on a page about traceability; listed for the founder in QA3."),
    # --- known, left for the founder (tools/docs_lint.py ALLOW has the same entry: audit DOCS4-08) -----------------------
    (r"at the proven grain|from the proven keys and links|links are proven|fits what was proven",
     "'proven' as counted against the rows, in the item's own card texts; the reword needs the founder (DOCS4-08)."),
]


class _Site:
    def __init__(self, client):
        self._client, self._seen = client, {}

    def get(self, path):
        """(the status codes on the way, the final path, the body) for a site path; redirects are followed by hand."""
        if path not in self._seen:
            r = self._client.get(path, follow_redirects=False)
            chain = [r.status_code]
            while r.status_code in (301, 302, 303, 307, 308) and len(chain) < 6:
                r = self._client.get(re.sub(r"^https?://[^/]+", "", r.headers["location"]), follow_redirects=False)
                chain.append(r.status_code)
            kind = r.headers.get("content-type", "")
            self._seen[path] = (chain, r.url.path, r.text if "html" in kind or "text" in kind else "")
        return self._seen[path]


@pytest.fixture(scope="module", params=["", "1"], ids=["registration-off", "registration-on"])
def site(request):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", ORIGIN + "/mcp")
        mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
        mp.setenv("ENTRA_CLIENT_ID", "cid-123")
        mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
        with TestClient(server.build_app()) as c:
            yield _Site(c)


def _has_id(body: str, frag: str) -> bool:
    return f'id="{frag}"' in body or f"id='{frag}'" in body or f'name="{frag}"' in body


def _link_problem(site, href: str) -> str:
    path, _, frag = href.partition("#")
    chain, final, body = site.get(path.split("?")[0] or "/")
    if chain[-1] != 200 or any(code != 301 for code in chain[:-1]):
        return f"answers {' -> '.join(map(str, chain))}"
    if frag and not _has_id(body, frag):
        if final == "/docs":
            m = re.search(r'<script type="application/json" id="docs-anchors">(.*?)</script>', body, flags=re.S)
            to = json.loads(m.group(1)).get(frag) if m else None
            if to and site.get(to)[0] == [200] and _has_id(site.get(to)[2], frag):
                return ""
        return f"no id #{frag} on {final}"
    return ""


def _docs_paths():
    return [x["path"] for x in pages.docs_pages()]


def test_every_internal_link_and_anchor_on_every_docs_page_resolves(site):
    paths = _docs_paths()
    assert len(paths) > 100
    bad, checked = {}, set()
    for page in paths:
        chain, _final, body = site.get(page)
        assert chain == [200], (page, chain)
        for m in re.finditer(r'\bhref="([^"]+)"', body):
            href = _html.unescape(m.group(1))
            if href.startswith("#"):
                href = page + href
            elif href.startswith(ORIGIN + "/"):
                href = href[len(ORIGIN):]
            if not href.startswith("/") or href.startswith("//") or href.startswith(SKIP):
                continue
            if href not in checked:
                checked.add(href)
                problem = _link_problem(site, href)
                if problem:
                    bad[href] = (problem, page)
    assert len(checked) > 300                                # the menu alone links every docs page
    assert not bad, bad


def _prose(body: str) -> str:
    """What a reader reads on the page: <main> without scripts, code and the menus, as plain text."""
    m = re.search(r"<main\b.*?</main>", body, flags=re.S)
    main = re.sub(r"<script\b.*?</script>|<pre\b.*?</pre>|<code\b.*?</code>|<nav\b.*?</nav>", " ", m.group(0) if m else body, flags=re.S)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", main)))


def test_no_banned_claim_word_in_the_prose_of_a_docs_page(site):
    found, used = [], [False] * len(ALLOWED)
    for page in _docs_paths():
        prose = _prose(site.get(page)[2])
        assert len(prose) > 40, page
        for n, (rx, _why) in enumerate(ALLOWED):
            prose, hits = re.subn(rx, " ", prose, flags=re.I | re.M)
            used[n] = used[n] or bool(hits)
        for m in BANNED.finditer(prose):
            if GA.fullmatch(m.group(0)):
                continue
            found.append((page, m.group(0), prose[max(0, m.start() - 60):m.end() + 60]))
    assert not found, found
    assert all(used), [ALLOWED[n][0] for n, u in enumerate(used) if not u]


def test_the_banned_word_check_finds_a_claim_and_skips_code():
    page = '<main><p>It is seamless and one-click, GA today.</p><pre>seamless</pre><p><code>verified</code> is a state.</p></main>'
    assert [m.group(0) for m in BANNED.finditer(_prose(page))] == ["seamless", "one-click", "GA"]
    assert not BANNED.search(_prose("<main><p>It saves nothing: save the file, then check it.</p></main>").replace("saves", ""))
