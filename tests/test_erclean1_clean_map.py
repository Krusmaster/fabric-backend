"""Round ERCLEAN1: no card has purple, and the map says what it draws.

What is held here: every colour on a card is outside the purple hues and readable; a table is a white box with a grey
line and a passed link is green with its columns; the legend names only what is drawn, in the line's colour, the amber
"!" too; a link whose target key repeats never says "0 orphans"; a long table name stays in its box; and a small map
says when a failed link is only on the whole map. All data is invented.
"""
from __future__ import annotations

import colorsys
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from fabric_backend import mcp_apps, mcp_apps_build, mcp_apps_change, mcp_apps_colours, mcp_apps_pictures, mcp_apps_review, mcp_apps_start

TESTS = Path(__file__).parent
CARDS = {"check": mcp_apps, "build": mcp_apps_build, "change": mcp_apps_change, "review": mcp_apps_review, "start": mcp_apps_start}


# ------------------------------------------------------------------ the colours -----------------------------------------

def _hue(hexa: str) -> tuple[float, float]:
    h = hexa.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h[:6]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, _, _ = colorsys.rgb_to_hls(r, g, b)
    return hue * 360, max(r, g, b) - min(r, g, b)


def _purple(html: str) -> list[str]:
    """Every colour in the page with a purple, indigo or lilac hue. The tint is measured as the spread of the channels:
    #1b1b1f (the ink) is grey to the eye, #f6f5fb (the old panel) is not."""
    out = []
    html = re.sub(r"/\*.*?\*/|<!--.*?-->|(?<!:)//[^\n]*", "", html, flags=re.S)         # "(#104)" in a comment is an issue, not a colour
    for c in set(re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", html)):
        hue, spread = _hue(c)
        if 225 <= hue <= 325 and spread > 0.02:
            out.append(c)
    return sorted(out)


@pytest.mark.parametrize("name", sorted(CARDS))
def test_no_card_has_purple(name):
    assert _purple(CARDS[name].card_html()) == []


def test_the_check_finds_the_old_purples():
    old = "#f6f5fb #d9d6e3 #3a3290 #b7b0ff #A99AD8 #D4CBF0 #9282C6 #b9b6c4"
    assert len(_purple(old)) == 8 and _purple("#ffffff #6F9775 #b23a24 #7f5404 #1b1b1f #85858a") == []


def _lum(h: str) -> float:
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_and_lines_are_readable_in_light_and_dark():
    css = mcp_apps_colours.PALETTE + mcp_apps_pictures.TOKENS
    tok = {n: (a, b) for n, a, b in re.findall(r"--kg-([\w-]+):[^;]*?light-dark\((#\w{6}), (#\w{6})\)", css)}
    for i in (0, 1):
        for ground in ("bg", "card"):
            for ink in ("ink", "muted", "ok", "warn", "bad"):
                assert _contrast(tok[ink][i], tok[ground][i]) >= 4.5, (ink, ground, i)
        for line in ("pic-edge", "pic-key", "ok", "warn", "bad"):                 # a line carries meaning: 3 to 1
            assert _contrast(tok[line][i], tok["bg"][i]) >= 3, (line, i)


# ------------------------------------------------------------------ the data --------------------------------------------

LONG = "customer_complaints_and_returns_from_the_previous_system"


def _map(n: int, states: dict | None = None) -> dict:
    """An invented plan of n tables: chains and stars, one table without a key, one without a link, one long name."""
    names = ["regions", "customers", "products", "orders", "order_lines", "invoices", LONG] + [f"table_{i}" for i in range(8, n)] + ["event_log"]
    refs = {"customers": ["regions"], "orders": ["customers"], "order_lines": ["orders", "products"], "invoices": ["orders"], LONG: ["customers", "orders"]}
    refs.update({f"table_{i}": [names[(i * 7) % 7], names[(i * 3 + 1) % 7]][: 1 + i % 2] for i in range(8, n)})
    tables = [{"name": t, "key": [] if t == "event_log" else [f"{t}_id"], "key_rule": "K2", "columns": 5} for t in names]
    rels = [{"id": f"{s}.{t}_id>{t}", "source": s, "source_cols": [f"{t}_id"], "target": t, "target_cols": [f"{t}_id"], "rule": "R1",
             "state": "passed", "orphans": 0, "rows_with_value": 90} for s in names for t in dict.fromkeys(refs.get(s, []))]
    for r in rels:
        r.update((states or {}).get(r["id"], {}))
    return {"tables": tables, "relationships": rels, "checked": True}


BAD = {"orders.customers_id>customers": {"state": "failed", "orphans": 12},
       "invoices.orders_id>orders": {"state": "failed", "orphans": 0},             # its target key repeats
       "order_lines.products_id>products": {"state": "not_counted"},
       "customers.regions_id>regions": {"state": "passed", "review": "open"}}


def _sc(m: dict) -> dict:
    small = mcp_apps_pictures.mini_map(m)
    return {"summary": "s", "map": m, **({"map_mini": small} if small else {})}


def _playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


needs_browser = pytest.mark.skipif(not _playwright(), reason="node + playwright not available")


def _see(tmp_path, *jobs) -> list[dict]:
    (tmp_path / "card.html").write_text(mcp_apps.card_html(), encoding="utf-8")
    (tmp_path / "jobs.json").write_text(json.dumps([{"tool": "validate_plan", "theme": "light", "width": 680, **j} for j in jobs]), encoding="utf-8")
    run = subprocess.run(["node", str(TESTS / "mcp_apps_erclean1_browser.js"), str(tmp_path / "card.html"), str(tmp_path / "jobs.json")],
                         capture_output=True, text=True, timeout=240)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout)
    assert all(o["errors"] == [] and o["requests"] == [] for o in out)
    return out


# ------------------------------------------------------------------ in Chromium -----------------------------------------

def _rgb(css: str) -> tuple[int, ...]:
    return tuple(int(float(x)) for x in re.findall(r"[\d.]+", css)[:3])


def _grey(css: str) -> bool:
    return max(_rgb(css)) - min(_rgb(css)) <= 8


@needs_browser
def test_the_map_is_the_known_one_without_purple(tmp_path):
    m = _map(7, BAD)
    for o, theme in zip(_see(tmp_path, {"sc": _sc(m)}, {"sc": _sc(m), "theme": "dark"}), ("light", "dark")):
        nodes = {x["t"]: x for x in o["nodes"]}
        assert all(x["fill"] == o["bg"] and _grey(x["stroke"]) for x in o["nodes"]), theme       # a white box, a grey line
        assert all(_grey(x["key"]) for x in o["nodes"] if x["key"]) and nodes["customers"]["key"]
        assert nodes["event_log"]["noKey"] == "no key" and nodes["event_log"]["dash"] != "none" and not nodes["event_log"]["key"]
        by, words = {x["id"]: x for x in o["lines"]}, {x["id"]: x for x in o["labels"]}
        assert all(x["fill"] == o["bg"] for x in o["labels"])
        passed = f"{LONG}.customers_id>customers"
        assert words[passed]["text"] == ["R1 \u2713", "customers_id"]                            # on every line: rule, state, columns
        r, g, b = _rgb(by[passed]["stroke"])
        assert g > r and g > b and words[passed]["ink"] == words[passed]["stroke"] == by[passed]["stroke"]
        assert words["orders.customers_id>customers"]["text"][0] == "R1 \u2715 12 orphans"
        repeats = words["invoices.orders_id>orders"]
        assert repeats["text"][0] == "R1 ! key repeats" and repeats["ink"] == by["invoices.orders_id>orders"]["stroke"]
        assert "1 failed, 0 not checked; 1 holds, but the target key is not unique" in o["desc"]
        assert not any(re.search(r"\b0 orphans", x) for x in o["list"] if "not unique" in x)


@needs_browser
def test_the_legend_is_what_the_map_draws(tmp_path):
    states = {"orders.customers_id>customers": {"state": "failed", "orphans": 2}, "invoices.orders_id>orders": {"state": "warning"},
              "order_lines.products_id>products": {"state": "not_counted"}, "order_lines.orders_id>orders": {"state": "not_checked"},
              "customers.regions_id>regions": {"state": "stale"}, f"{LONG}.customers_id>customers": {"review": "rejected"}}
    full, passed = _see(tmp_path, {"sc": {"summary": "s", "map": _map(7, states)}}, {"sc": _sc(_map(7))})
    by, legend = {x["id"]: x for x in full["lines"]}, {x["text"]: x for x in full["legend"]}
    solid = {"passed": f"{LONG}.orders_id>orders", "failed (orphans)": "orders.customers_id>customers",
             "! holds, but the target key is not unique": "invoices.orders_id>orders", "! check is stale": "customers.regions_id>regions"}
    dashed = {"not counted": "order_lines.products_id>products", "not checked": "order_lines.orders_id>orders", "dashed: rejected": f"{LONG}.customers_id>customers"}
    assert set(legend) == {*solid, *dashed}
    for text, line in solid.items():
        assert legend[text]["colour"] == by[line]["stroke"] and legend[text]["dash"] == "none" == by[line]["dash"], text
    for text, line in dashed.items():
        assert "gradient" in legend[text]["dash"] and by[line]["dash"] != "none", text
    for text in ("not counted", "not checked"):
        assert by[dashed[text]]["stroke"] in legend[text]["dash"], text
    assert [x["text"] for x in passed["legend"]] == ["passed"]                      # only what is drawn


@needs_browser
def test_a_finding_beside_the_pictures_edge_keeps_its_label(tmp_path):
    """The last column's vertical line, with a first line far too wide for the room to the edge: the sign stays."""
    m = _map(7)
    for r in m["relationships"]:
        r.update(state="failed", orphans=123456789, review="open")
    [o] = _see(tmp_path, {"sc": {"summary": "s", "map": m}})
    assert {x["id"] for x in o["labels"]} == {r["id"] for r in m["relationships"]} and all("\u2715" in x["text"][0] for x in o["labels"])


@needs_browser
def test_a_long_name_stays_in_its_box(tmp_path):
    m = _map(15, BAD)
    m["tables"][0]["key"] = ["company_code", "fiscal_year", "document_number"]
    for o in _see(tmp_path, {"sc": _sc(m)}, {"sc": _sc(m), "width": 360}):
        assert len(o["nodes"]) == 15 and [x["t"] for x in o["nodes"] if x["spills"]] == []
        nodes = {x["t"]: x for x in o["nodes"]}
        assert len(nodes[LONG]["text"]) == 3 and nodes[LONG]["title"].startswith(LONG)              # two lines; the whole name on hover
        assert nodes["regions"]["text"][1].endswith("\u2026") and nodes["regions"]["title"] == "regions: company_code + fiscal_year + document_number"
        assert nodes["orders"]["text"] == ["orders", "orders_id"] and nodes["orders"]["title"] == ""
        assert any("company_code + fiscal_year + document_number" in x for x in o["list"])


@needs_browser
def test_a_small_map_says_when_what_is_wrong_is_not_on_it(tmp_path):
    m = _map(24)
    small = {r["id"] for r in mcp_apps_pictures.mini_map(m)["relationships"]}
    left = next(r for r in m["relationships"] if r["id"] not in small)
    left.update(state="failed", orphans=4)
    out = _see(tmp_path, {"sc": _sc(m)}, {"sc": _sc(_map(24))})
    assert out[0]["out"] == ["! 1 link that failed or needs a decision is only in the whole map below."] and out[1]["out"] == []
