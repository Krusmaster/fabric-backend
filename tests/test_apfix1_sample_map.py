"""Round APFIX1 (2): the sample shop's map and its Check say the same links.

The start tool's sample (sample=true) drew its map from the names, with the one proposed link (orders.ship_to_id to
addresses, rule R5) among them, and no link carried what the check counted: /app's links table showed 7 links, each
"not counted", while the Check said "6 links" and "6 of 6 links hold". The sample map's links now carry the counts of
the same check the proof tiles come from (start_flow._sample_counted, seed.py's rows): each counted link passed with its
rows, the proposed link not_checked. /app says it "proposed, not counted" and its summary "6 links and 1 proposed". The
page offers the sample only once open PR #446 is merged, so this file checks the start tool's answer, /app's step
endpoint and app.js's words; no browser test yet.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from fabric_backend import start_flow as sf

PROPOSED = "orders.ship_to_id>addresses"


@pytest.mark.parametrize("step", ["check", "decide"])
def test_the_sample_maps_links_carry_the_checks_counts(step):
    out = sf._sample(step, {})
    rels = out["map"]["relationships"]
    counted = [r for r in rels if r["state"] == "passed"]
    proof = sf.sample_proof()
    assert len(counted) == proof["links_holding"] == proof["links"] == 6
    assert all(isinstance(r["rows_with_value"], int) and r["rows_with_value"] > 0 and r["orphans"] == 0 for r in counted)
    rest = [r for r in rels if r["state"] != "passed"]
    assert [(r["id"], r["state"], r["rule"]) for r in rest] == [(PROPOSED, "not_checked", "R5")]
    assert "orphans" not in rest[0] and out["map"]["checked"] is True


def test_the_sample_check_says_the_same_count_as_its_map():
    out = sf._sample("check", {})
    rels = out["map"]["relationships"]
    n = len([r for r in rels if r["state"] == "passed"])
    assert out["say"].startswith(f"7 tables, {n} links,")
    assert out["lines"][0] == f"{n} of {n} links hold."
    assert len(out["found"]["links"]) == n


def test_an_accepted_proposal_is_still_not_counted():
    c = {"decisions": [{"item": "rel:" + PROPOSED, "review": "accepted"}]}
    r = next(r for r in sf._sample("decide", c)["map"]["relationships"] if r["id"] == PROPOSED)
    assert r["review"] == "accepted" and r["state"] == "not_checked"


def test_app_says_a_proposed_link_apart():
    js = (Path(sf.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function linksTable"):js.index("function show(")]
    assert "'proposed, not counted'" in body and "' proposed'" in body
    assert re.search(r"r\.review === 'open' \|\| r\.review === 'proposed'", body)


def test_the_step_endpoint_answers_the_same_links(monkeypatch):
    """/app's step endpoint on the sample (APSAMPLE1): the map's links with their state, counts and review."""
    pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa
    from starlette.testclient import TestClient

    import ap1_support as s
    from fabric_backend import guided_app
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hosted, auth, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    v = s.step(c, {"sample": True}).json()
    assert v["stage"] == "check" and v["mode"] == "sample" and v["say"] == "7 tables, 6 links, 1 needs you."
    links = v["map"]["links"]
    assert sum(1 for r in links if r["state"] == "passed") == 6
    assert v["lines"][0] == "6 of 6 links hold."
    assert [(r["source"], r["state"], r["review"]) for r in links if r["state"] != "passed"] == [
        ("orders", "not_checked", "open")]
    assert all(r["rows_with_value"] for r in links if r["state"] == "passed")
