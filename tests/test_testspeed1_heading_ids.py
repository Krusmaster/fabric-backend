"""TESTSPEED1 (26 December 2026): pages.docs_pages() keeps the heading ids of a page per Markdown text
(pages._heading_ids) and no longer renders every docs page on every docs request to read them. The ids it gives are
those of the page as it is rendered, with client registration off and on; a caller that changes its list changes
nothing kept; and tests/conftest.py's OnceClient makes a GET once per address, arguments and settings, no wider."""
import re

import pytest
from conftest import OnceClient, _settings

from fabric_backend import pages


@pytest.mark.parametrize("registration", ["", "1"])
def test_the_kept_ids_are_those_of_each_page_as_it_is_rendered(monkeypatch, registration):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    ps = pages.docs_pages()
    assert len(ps) > 100 and sum(len(x["ids"]) for x in ps) > 100
    for x in ps:
        assert x["ids"] == re.findall(r'<h[23] id="([^"]+)">', pages._md_to_html(x["md"])), x["path"]
    assert pages.docs_pages() == ps


def test_an_id_follows_the_text_and_a_callers_list_is_its_own():
    assert pages._heading_ids("# T\n\n## One part\n\ntext\n\n### A `code` name\n\n#### Deeper\n") == ("one-part", "a-code-name")
    assert pages._heading_ids("# T\n\n## Another part\n") == ("another-part",)
    assert pages._heading_ids("```\n## not a heading\n```\n") == ()
    first = pages.docs_pages()[0]["ids"]
    kept = list(first)
    first.append("added-by-a-caller")
    assert pages.docs_pages()[0]["ids"] == kept


class _Counting:
    def __init__(self):
        self.asked = []

    def get(self, path, **kw):
        self.asked.append((path, kw))
        return object()

    def post(self, path):
        return "posted " + path


def test_once_client_asks_again_when_the_address_the_arguments_or_a_setting_differ(monkeypatch):
    monkeypatch.setenv("TESTSPEED1_PROBE", "a")
    inner = _Counting()
    c = OnceClient(inner)
    first = c.get("/testspeed1-probe")
    assert c.get("/testspeed1-probe") is first and len(inner.asked) == 1                  # the same question: one request
    assert c.get("/testspeed1-probe-2") is not first and len(inner.asked) == 2            # another address
    assert c.get("/testspeed1-probe", follow_redirects=False) is not first and len(inner.asked) == 3   # other arguments
    monkeypatch.setenv("TESTSPEED1_PROBE", "b")
    assert c.get("/testspeed1-probe") is not first and len(inner.asked) == 4              # a setting of the request
    monkeypatch.setenv("TESTSPEED1_PROBE", "a")
    assert c.get("/testspeed1-probe") is first and len(inner.asked) == 4
    monkeypatch.setenv("TESTSPEED1_PROBE", "b")
    built_otherwise = OnceClient(inner)                                                    # an app built with other settings
    monkeypatch.setenv("TESTSPEED1_PROBE", "a")
    assert built_otherwise.get("/testspeed1-probe") is not first and len(inner.asked) == 5
    assert c.post("/x") == "posted /x" and c.client is inner                               # everything else: the client itself
    assert "PYTEST_CURRENT_TEST" not in dict(_settings())
