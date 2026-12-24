"""ADDR1 (24 December 2026): the site and the mails name only the cities, Uppsala and Bern, never a street address."""
import pytest
from starlette.testclient import TestClient

from fabric_backend import legal, mail_texts, server


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.delenv("COMPANY_ADDRESS", raising=False)
    with TestClient(server.build_app()) as c:
        yield c


def test_the_company_line_names_the_cities_and_no_street(monkeypatch):
    monkeypatch.delenv("COMPANY_ADDRESS", raising=False)
    line = legal.company_line()
    assert "Uppsala and Bern" in line
    for street in ("gatan", "753 12", "Svartmangatan"):
        assert street not in line and street not in mail_texts.sample_values()["company_line"]


def test_no_page_shows_the_street(client):
    for path in ("/", "/privacy", "/privacy.md", "/cookies", "/accessibility", "/support"):
        text = client.get(path).text
        assert "Svartmangatan" not in text and "753 12" not in text, path
