"""LINKCHK2 (27 December 2026): the links that show only with a switch on are checked too.

tools/docs_lint.py renders the site in a third mode (docs_lint.SWITCHED): client registration and the operator switches
that add a block to a public page (docs_lint.SWITCHES). Here: every switched block of a template that holds a link is
on in one of the lint's modes, the third mode reads what it is for, and the static links of /app's server-rendered page
(signed in, with its switches on) answer. Links built in JavaScript are not read. Invented ids only; no network.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import (build_all, guided_agent, guided_app, guided_audit, guided_drafts, guided_handoff, guided_ossie, guided_studio,  # noqa: E402
                            outside_fabric, pages, sweep_readers)

ROOT = Path(__file__).resolve().parent.parent
if "docs_lint" not in sys.modules:
    _spec = importlib.util.spec_from_file_location("docs_lint", ROOT / "tools" / "docs_lint.py")
    sys.modules["docs_lint"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["docs_lint"])
lint = sys.modules["docs_lint"]

_IF = re.compile(r"\{\{#IF ([A-Z_]+)\}\}(.*?)\{\{/IF\}\}", re.S)
_LINK = re.compile(r"""href=|src=|\]\((?:/|#|https?://)""")


def _vars_in(monkeypatch, env: dict) -> dict:
    with monkeypatch.context() as m:
        for k, v in env.items():
            m.setenv(k, v)
        return pages._vars()


def test_every_switched_block_with_a_link_is_on_in_one_mode_of_the_lint(monkeypatch):
    linked = {name for p in lint.site_files() for name, inner in _IF.findall(p.read_text(encoding="utf-8"))
              if _LINK.search(inner)}
    assert {"WELCOME_LIST", "MATCH_RECORDS_ON", "CLIENT_REGISTRATION"} <= linked      # the blocks this round is for
    base = {"PRODUCT_NAME": lint.PRODUCT, "MCP_PUBLIC_URL": "https://krusgraph.com/mcp"}
    for k in lint.SWITCHES:
        monkeypatch.delenv(k, raising=False)
    modes = [_vars_in(monkeypatch, {**base, lint.REGISTRATION: ""}),
             _vars_in(monkeypatch, {**base, lint.REGISTRATION: "1", "ENTRA_CLIENT_ID": "cid-123"}),
             _vars_in(monkeypatch, {**base, **lint.SWITCHES, lint.REGISTRATION: "1"})]
    never = sorted(n for n in linked if not any(v.get(n) for v in modes))
    assert never == [], f"a block with a link that no mode of tools/docs_lint.py renders: {never}"
    on = modes[2]
    assert on["WELCOME_LIST"] and on["MATCH_RECORDS_ON"] and on["PARTNER_SIGNIN"]


def test_the_switched_mode_is_a_mode_of_the_lint_and_its_settings_are_test_values():
    assert lint.MODES == ("", "1", lint.SWITCHED)
    for k, v in lint.SWITCHES.items():
        assert k.startswith(("KRUSGRAPH_", "PARTNER_", "MCP_PUBLIC_URL", "ENTRA_CLIENT_", "CONTACT_EMAIL")), k
        if "SECRET" in k or "SALT" in k:
            assert v.startswith("lint-only-"), k
    assert {"/welcome", "/marketplace/landing"} <= set(lint.SWITCH_PAGES)


def test_a_sign_in_redirect_counts_as_an_answer_and_is_not_followed():
    from starlette.applications import Starlette
    from starlette.responses import RedirectResponse, PlainTextResponse
    from starlette.routing import Route

    calls = []

    def where(request):
        calls.append(request.url.path)
        if request.url.path == "/in":
            return RedirectResponse("/next", 302)
        if request.url.path == "/next":
            return RedirectResponse("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?x=1", 302)
        return PlainTextResponse("not here", 404)
    app = Starlette(routes=[Route("/in", where), Route("/next", where), Route("/{p:path}", where)])
    lint._PAGE_CACHE.clear()
    try:
        with TestClient(app) as c:
            assert lint.site_link_problem(c, "/in") == ""
            assert calls == ["/in", "/next"]                          # Microsoft's page is never asked for
            assert lint.site_link_problem(c, "/gone") == "answers HTTP 404"
    finally:
        lint._PAGE_CACHE.clear()


# ------------------------------------------------------------------ /app, signed in --------------------------------

APP_SWITCHES = (guided_studio.ENV, guided_studio.SPLIT_ENV, guided_agent.ENV, guided_audit.ENV, guided_handoff.ENV, guided_drafts.ENV, guided_ossie.ENV,
                build_all.ENV, sweep_readers.FLAG, outside_fabric.ENV)


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _app_page(monkeypatch, keys, on: bool):
    for name in APP_SWITCHES:
        if on:
            monkeypatch.setenv(name, "1")
        else:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)          # as tests/test_swv1_cleanup_view.py: Auth() reads it
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return c, lint.page_refs(r.text, guided_app.PATH, True)


def test_the_static_links_of_app_answer_with_its_switches_off_and_on(monkeypatch, keys):
    off_refs = None
    for on in (False, True):
        c, refs = _app_page(monkeypatch, keys, on)
        lint._PAGE_CACHE.clear()
        try:
            with c:
                broken = {r: lint.site_link_problem(c, r) for r in sorted(set(refs))}
        finally:
            lint._PAGE_CACHE.clear()
        assert {r: m for r, m in broken.items() if m} == {}, f"/app with its switches {'on' if on else 'off'}"
        assert any(r.startswith("/static/app.js") for r in refs)
        if on:
            added = {r.split("?")[0] for r in refs} - {r.split("?")[0] for r in off_refs}
            for sub in ("studio", "audit", "handoff", "drafts", "ossie", "buildall", "cleanup"):      # each switch's own files were read
                assert any(r.startswith(f"/static/{sub}/") for r in added), (sub, sorted(added))
        off_refs = refs
    assert os.environ.get(guided_studio.ENV) == "1"                 # monkeypatch undoes it after the test
