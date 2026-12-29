"""TEXT1 (28 December 2026): the public pages say what Krusgraph does, not what nobody has tried yet.

The owner asked that what a visitor reads stops repeating that something is not tried, not run, not read or not verified.
`hits(text)` finds such a phrase (DISCLAIMER), and also the opposite of one (OPPOSITE): a removed limit must never come
back as a claim. ALLOWED lists the functional uses, each with why. tools/docs_lint.py runs it over every page the site
renders, and tests/test_text1_plain_pages.py over the guides, the README and the sketches.

What has not been tried is recorded in docs/LIVE-TEST.md. Statements to Microsoft, to a customer's security review and
about accessibility keep their limits (EXEMPT_PAGES, EXEMPT_GUIDES)."""
import re

DISCLAIMER = re.compile(
    r"\bnot (?:yet )?(?:been )?(?:tried|tested|verified|confirmed|proven)\b"
    r"|\bnot (?:yet )?(?:been )?run (?:in fabric|in a fabric|against|by us|live)\b"
    r"|\b(?:has|have|had) (?:not|never) (?:yet )?(?:been )?(?:run|tried|tested|read|opened|deployed)\b"
    r"|\bnever (?:been )?(?:run|tried|tested|read) (?:in|on|against|by|live)\b"
    r"|\bnot yet (?:tried|run|tested|verified|read|in fabric)\b"
    r"|\bun(?:tested|tried|verified|confirmed|proven)\b"
    r"|\bcould not be (?:opened|reached|fetched)\b"
    r"|\b(?:was|were) not (?:opened|read|tried|tested)\b"
    r"|\bnot read, not tried\b"
    r"|\b(?:nothing|none|nobody|no one)\b(?: [\w'’`-]+){0,8} (?:verified|tested|tried|run in fabric)\b"
    r"|\blive (?:run|test)\b[^.]{0,60}\bpending\b|\bpending (?:a |its )?live (?:run|test)\b"
    r"|\bunit[- ]test(?:s|ed) only\b", re.I)

# A limit that was removed must not read as its opposite. "Tested end to end" and "tested with unit tests" are the
# product's own status words and are kept apart by tool_status.
OPPOSITE = re.compile(
    r"\bworks with (?:every|all|any)\b|\b(?:fully|live|field)[- ]tested\b|\bproven (?:pack|in|on|by|live)\b|\bbattle[- ]tested\b"
    r"|\bverified (?:by us|in production|on a customer|live|against (?:a|an) (?:real|customer))\b"
    r"|\btested (?:by us|in production|on a customer|against (?:a|an) (?:real|customer))\b", re.I)

# (what the text around the hit must hold, why it is no disclaimer about Krusgraph)
ALLOWED = [
    (r"name is not verified|registered itself, name not verified|DCR names are unverified",
     "a security notice: a client that registered itself under a name of its own choice"),
    (r"`?ok`?, `?missing`? or `?not verified`?|is `?not verified`? until the first read",
     "a result word of the readiness check"),
    (r"documented in public sources, not verified against data", "a comment in a drafted model, quoted"),
    (r"not read: the system requirements were not opened", "a quoted answer of ingest_plan"),
    (r"check has not run|have not run a check on|site\.js has not run|has not been validated by",
     "what the reader has not done, or Microsoft's own validation"),
    (r"checks? that (?:was|were) not run|rows? (?:was|were) not read|not run that|the query was not run",
     "a result word of a check"),
    (r"`unverified`|the card \(unverified\)|\*\*unverified\*\*|says \"unverified\"|\"unverified\": true",
     "the flag a source card's fact carries in the answers"),
    (r"Accepted is not verified", "what Accept means in the review record"),
    (r"unverified workload items|not verified that domain", "Microsoft's words about workloads and domains, quoted"),
    (r"a UTF-16 file was not read", "an error that was corrected"),
    (r"have not run on Databricks SQL", "why a tool is not offered on Databricks"),
    (r"the rest is not tried, with that reason|An item that was not counted is not confirmed", "how the row check stops, and what it says"),
    (r"has not run from the hosted server", "which permission the hosted app does not have"),
]
ALLOW = [(re.compile(p, re.I), why) for p, why in ALLOWED]

EXEMPT_PAGES = ("/trust", "/accessibility", "/workload/attestation", "/terms", "/privacy", "/cookies", "/security")

# Guides the site links to that keep their limits, with the reason.
EXEMPT_GUIDES = {
    "status": {"LIVE-TEST.md", "LIVE-TEST-SAP.md", "MISSING-EVIDENCE.md", "SWITCHES.md", "OPERATIONS.md", "CHANGELOG.md"},
    "security, legal and statements to Microsoft": {
        "TRUST.md", "TRUST-PACK.md", "SECURITY-SUPPLIER.md", "ISO27001-SELF-ASSESSMENT.md", "BCDR.md",
        "BCDR-REHEARSAL.md", "INCIDENT-RESPONSE.md", "ACCESSIBILITY.md", "HUB-ATTESTATION.md",
        "HUB-READINESS.md", "PUBLISHING-READINESS.md", "CATALOG-READINESS.md", "CATALOG-WRITE-SCOPE.md", "MCP-REGISTRY.md",
        "AUTO-DEPLOY.md", "BILLING-MODEL.md"},
    "design documents and research": {
        "CONNECT-DESIGN.md", "M3-PACK-DESIGN.md", "QLIK-MIGRATION-PRODUCT.md", "CATALOG-ACCELERATOR.md",
        "NORDIC-PACK-SPIKE.md", "ECOSYSTEM-WATCHLIST.md"},
}


def hits(text: str) -> list:
    text = re.sub(r"\s+", " ", text)
    out = []
    for rx in (DISCLAIMER, OPPOSITE):
        for m in rx.finditer(text):
            around = text[max(0, m.start() - 80):m.end() + 80]
            if not any(p.search(around) for p, _ in ALLOW):
                out.append(around)
    return out


def exempt_page(path: str) -> bool:
    return any(path == p or path.startswith((p + ".", p + "/", p + "-")) for p in EXEMPT_PAGES)


def exempt_parts(page: str, body: str) -> str:
    """llms-full.txt holds every page: its text without the exempt pages. Every other body as it is."""
    if page != "/llms-full.txt":
        return body
    parts = re.split(r"(?=<!-- https?://\S+ -->)", body)
    return "".join(p for p in parts if not exempt_page((re.match(r"<!-- https?://[^/]+(\S*?) -->", p) or [None, ""])[1]))
