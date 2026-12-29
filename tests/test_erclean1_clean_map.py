"""Round ERCLEAN1: the map on the cards is quiet, and no card has purple.

What is held here: a line that passed has no words on it and says its columns on hover, focus and tap; a link or a key
that failed has a colour, a sign and words; the legend's colour and dash are the line's; no table, label or line covers
another at 7, 15 and 24 tables, narrow and wide; and every colour on a card is outside the purple hues and readable.
All data is invented.
"""
from __future__ import annotations

import colorsys
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from fabric_backend import mcp_apps, mcp_apps_build, mcp_apps_change, mcp_apps_map, mcp_apps_pictures, mcp_apps_review, mcp_apps_start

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
    css = mcp_apps_map.PALETTE + mcp_apps_map.TOKENS
    tok = {n: (a, b) for n, a, b in re.findall(r"--kg-([\w-]+):[^;]*?light-dark\((#\w{6}), (#\w{6})\)", css)}
    for i in (0, 1):
        for ground in ("bg", "card"):
            for ink in ("ink", "muted", "ok", "warn", "bad"):
                assert _contrast(tok[ink][i], tok[ground][i]) >= 4.5, (ink, ground, i)
        for line in ("pic-edge", "warn", "bad", "ink"):                 # a line carries meaning: 3 to 1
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

@needs_browser
def test_colour_and_words_only_where_something_is_wrong(tmp_path):
    m = _map(7, BAD)
    m["tables"][1]["key_check"], m["tables"][3]["key_check"] = "passed", "failed"
    for o, theme in zip(_see(tmp_path, {"sc": _sc(m)}, {"sc": _sc(m), "theme": "dark"}), ("light", "dark")):
        words = {x["id"]: x["text"] for x in o["labels"]}
        assert words == {"orders.customers_id>customers": ["✕ 12 orphans", "customers_id"],
                         "invoices.orders_id>orders": ["! key not unique", "orders_id"],
                         "order_lines.products_id>products": ["not counted", "products_id"],
                         "customers.regions_id>regions": ["! open", "regions_id"]}, theme
        by = {x["id"]: x for x in o["lines"]}
        quiet = [x for x in o["lines"] if x["id"] not in BAD]
        grey = {x["stroke"] for x in quiet}
        assert len(quiet) >= 3 and len(grey) == 1 and {x["dash"] for x in quiet} == {"none"}
        r, g, b = map(int, re.findall(r"\d+", grey.pop())[:3])
        assert max(r, g, b) - min(r, g, b) <= 8                                    # grey
        assert by["order_lines.products_id>products"]["dash"] != "none"            # and not only by its colour
        # a table is a white box (the page's own ground) with a thin grey line; the key mark has the quiet text's colour
        nodes = {x["t"]: x for x in o["nodes"]}
        assert all(x["fill"] == o["bg"] for x in o["nodes"])
        assert nodes["customers"]["stroke"] == nodes["regions"]["stroke"] == nodes["event_log"]["stroke"] != nodes["orders"]["stroke"]
        assert nodes["orders"]["text"][-1] == "✕ orders_id failed" and nodes["event_log"]["text"][-1] == "no key"
        assert nodes["customers"]["keyMark"] and not nodes["event_log"]["keyMark"]
        assert "1 failed" in o["desc"] and "key failed: orders" in o["desc"] and "no key: event_log" in o["desc"]


@needs_browser
def test_the_legend_is_what_the_map_draws(tmp_path):
    states = {"orders.customers_id>customers": {"state": "failed", "orphans": 2}, "invoices.orders_id>orders": {"state": "warning"},
              "order_lines.products_id>products": {"state": "not_counted"}, "order_lines.orders_id>orders": {"state": "not_checked"},
              "customers.regions_id>regions": {"state": "stale"}, f"{LONG}.customers_id>customers": {"review": "rejected"},
              f"{LONG}.orders_id>orders": {"review": "open"}}
    m = _map(9, states)
    full, passed = _see(tmp_path, {"sc": {"summary": "s", "map": m}}, {"sc": _sc(_map(7))})
    by = {x["id"]: x for x in full["lines"]}
    legend = {x["text"]: x for x in full["legend"]}
    pairs = {"✕ failed (orphans)": "orders.customers_id>customers", "! holds, but the target key is not unique": "invoices.orders_id>orders",
             "not counted": "order_lines.products_id>products", "not checked": "order_lines.orders_id>orders", "! check is stale": "customers.regions_id>regions",
             "rejected": f"{LONG}.customers_id>customers", "! open: you decide": f"{LONG}.orders_id>orders"}
    assert set(legend) == {*pairs, "passed"}
    for text, line in pairs.items():
        assert [legend[text][k] for k in ("stroke", "dash", "width")] == [by[line][k] for k in ("stroke", "dash", "width")], text
    assert [x["text"] for x in passed["legend"]] == ["passed"]                      # only what is drawn


@needs_browser
def test_a_lines_columns_show_on_hover_focus_and_tap_and_are_always_in_the_list(tmp_path):
    [o] = _see(tmp_path, {"sc": _sc(_map(7)), "act": True})
    says = [x["say"] for x in o["lines"]]
    assert o["labels"] == [] and all("_id → " in s and "passed" in s for s in says)
    assert o["hover"] == o["tap"] == says[1] and o["left"] is None
    assert o["focus"] == says[0] and o["arrow"] == says[1] and o["escape"] is None and o["stops"] == 1
    for r in _map(7)["relationships"]:
        assert any(f"{r['source']}.{r['source_cols'][0]} → {r['target']}.{r['target_cols'][0]}" in x for x in o["list"]), r["id"]
    # a narrower card: drawn again for its width, with the classes a host page (the Fabric item) put on it
    assert o["narrow"]["width"] == o["narrow"]["room"] < o["width"] and o["narrow"]["scroll"] <= o["narrow"]["view"]
    assert all("mine" in x["cls"].split() for x in o["narrow"]["lines"] + o["narrow"]["nodes"])


@needs_browser
def test_7_15_and_24_tables_do_not_collide_at_any_width(tmp_path):
    jobs = [{"sc": _sc(_map(n, BAD)), "width": w} for n in (7, 15, 24) for w in (360, 680, 1100)]
    for job, o in zip(jobs, _see(tmp_path, *jobs)):
        what = (len(job["sc"]["map"]["tables"]), job["width"])
        assert len(o["nodes"]) == what[0] and len(o["lines"]) == len(job["sc"]["map"]["relationships"]), what
        assert o["overlaps"] == [], what
        assert [x["id"] for x in o["lines"] if x["through"]] == [], what               # no line runs through a table
        assert o["scroll"] <= o["view"] and o["width"] <= o["room"], what
        assert [x["t"] for x in o["nodes"] if x["spills"]] == [], what                   # a long name stays in its box
        long = next(x for x in o["nodes"] if x["t"] == LONG)
        assert long["title"].startswith(LONG) and len(long["text"]) == 3, what           # two lines; the whole name on hover
        used = max(x["box"]["x"] + x["box"]["w"] for x in o["nodes"]) - min(x["box"]["x"] for x in o["nodes"])
        if what != (24, 360):                                                             # there one column with its lines beside it
            assert used >= 0.6 * o["width"], what                                         # the width is used


@needs_browser
def test_a_small_map_says_when_what_is_wrong_is_not_on_it(tmp_path):
    m = _map(24)
    small = {r["id"] for r in mcp_apps_pictures.mini_map(m)["relationships"]}
    left = next(r for r in m["relationships"] if r["id"] not in small)
    left.update(state="failed", orphans=4)
    out = _see(tmp_path, {"sc": _sc(m)}, {"sc": _sc(_map(24))})
    assert out[0]["out"] == ["! 1 link that failed or needs a decision is in the whole map below."] and out[1]["out"] == []
