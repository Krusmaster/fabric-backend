"""Every docs page's head tags hold well-formed attribute values: a quote or angle bracket in a page's own text is escaped."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages


@pytest.fixture(scope="module")
def client():
    from fabric_backend import server
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
        mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
        mp.setenv("ENTRA_CLIENT_ID", "cid-123")
        with TestClient(server.build_app()) as c:
            yield c


def test_every_docs_page_has_clean_meta_attributes(client):
    bad = []
    for pg in pages.docs_pages():
        path = pg["path"]
        r = client.get(path)
        if r.status_code != 200:
            continue
        head = r.text.split("</head>", 1)[0]
        for tag in re.findall(r'<meta (?:name|property)="(?:description|og:description|twitter:description)"[^>]*>', head):
            if not re.fullmatch(r'<meta (?:name|property)="[^"]+" content="[^"<>]*">', tag):
                bad.append((path, tag[:120]))
    assert not bad, bad


def test_a_quote_in_the_first_paragraph_is_escaped(client):
    r = client.get("/docs/why/business-value")
    assert r.status_code == 200
    head = r.text.split("</head>", 1)[0]
    d = re.search(r'<meta name="description" content="([^"]*)">', head)
    assert d and "&quot;" in d.group(1)
