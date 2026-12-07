"""Round PP1 (2 December 2026): the website and docs say "public preview" for Krusgraph for Fabric, as the films and posts
do. The founder in chat, 2 December 2026: "ja till public preview".

The label changes, the technical state stays true: the workload is not yet listed in Fabric's Workload Hub, it is
published to each organisation's tenant, and the administrator turns on a tenant setting. /pilot/fabric stays (the
administrator's steps) but is no longer the main call to action. "Pilot" as a consulting engagement (/partners, Try a
pilot) is a different offer and is not changed here."""
import re
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, offering, server
from fabric_backend.workload_api import tenant_refusal

PREVIEW = "Krusgraph for Fabric is in public preview."
CTA = "Ask at krusgraph.com, or your Microsoft sales representative."
ONLY_OURS = "only in Kruse Consulting AB's own tenant"


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    with TestClient(server.build_app()) as c:
        yield c


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


def test_no_page_says_pilot_for_selected_organisations_and_the_fabric_page_says_public_preview(site):
    for path in discovery.sitemap_paths() + ["/pilot/fabric", "/choose.md", "/llms.txt"]:
        r = site.get(path)
        assert r.status_code == 200, path
        low = _plain(r.text).lower()
        assert "pilot for selected organisations" not in low, path
        assert "selected organisations" not in low and "pilot (preview)" not in low, path
    fabric = _plain(site.get(offering.FABRIC_DOCS).text)
    assert PREVIEW in fabric and CTA in fabric
    assert "Workload Hub is planned and not available" in fabric      # the label, not a claim of a listing
    # DOCS4: the name was registered on 3 December 2026 (PV2, docs/WORKLOAD-PUBLISH.md); the docs say so, as /pilot/fabric does
    assert ONLY_OURS not in fabric and "Krusgraph.Modeler is registered with Microsoft" in fabric


def test_the_label_does_not_claim_a_listing_and_keeps_the_technical_steps(site):
    assert offering.PREVIEW == PREVIEW and offering.CTA == CTA
    status = offering.val(offering.way("fabric"), "status")
    assert status.startswith("Public preview. " + CTA) and "planned, not available" in status
    pilot = _plain(site.get("/pilot/fabric").text)
    assert PREVIEW in pilot and CTA in pilot and "not yet listed in the Workload Hub" in pilot
    # PV2, 3 Dec 2026: Krusgraph.Modeler 1.0.1987 was uploaded and the name is registered, so the pilot page no longer
    # says "until Microsoft registers the name"; the guest trial in Kruse Consulting AB's own tenant stays
    lede, guest = pilot.split("Try it as a guest", 1)
    assert "is registered with Microsoft" in lede and "until microsoft registers" not in pilot.lower()
    assert "has not been validated by Microsoft" in lede and "in Kruse Consulting AB’s own tenant" in guest and "as Microsoft Entra B2B guests" in guest
    assert "is registered with Microsoft" in offering.val(offering.way("fabric"), "status")             # DOCS4
    assert ONLY_OURS not in offering.val(offering.way("fabric"), "status")
    for path in ("/", "/choose", "/start", "/partners", "/pilot/fabric", offering.FABRIC_DOCS):
        low = _plain(site.get(path).text).lower()
        for claim in ("available in the workload hub", "listed in the workload hub", "listed by microsoft",
                      "generally available"):
            assert not re.search(r"(?<!not )(?<!not yet )" + claim, low), (path, claim)
    for path in ("/choose", "/partners"):        # still reachable, as the administrator's steps, after the call to action
        page = site.get(path).text
        assert CTA in _plain(page) and '<a href="/pilot/fabric">' in page
        assert _plain(page).index(CTA) < _plain(page).index("what your administrator does")


def test_the_editor_refusal_says_public_preview_and_who_to_ask():
    hint = tenant_refusal("11111111-2222-3333-4444-555555555555")["hint"]
    assert hint.startswith(PREVIEW[:-1]) and "krusgraph.com, or your Microsoft sales representative" in hint
    assert "pilot" not in hint.replace("/pilot/fabric", "") and ONLY_OURS in hint
