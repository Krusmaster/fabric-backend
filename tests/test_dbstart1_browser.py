"""Round DBSTART1 (27 December 2026): "My data is not in Fabric yet" on /app clicked through in Chromium
(tests/dbstart1_outside_browser.js), at 390 and 1280 px, light and dark, with the synthetic exports for PostgreSQL and SQL
Server. The landed side is an in-memory SQLite database (tests/dbstart1_support.py); nothing reaches Microsoft.

Set DBSTART1_SHOTS to a folder to keep the screenshots, and DBSTART1_SCALE to 2 for a sharper picture."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

import dbstart1_support as d  # noqa: E402
from fabric_backend import guided_app, server  # noqa: E402
from fabric_backend.migrate import dbexport  # noqa: E402
from test_ap2_browser import TESTS, served  # noqa: E402,F401  (served: AP2's hosted app, reused)

AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("390", 390, 800, "light"), ("390", 390, 800, "dark"), ("1280", 1280, 900, "light"), ("1280", 1280, 900, "dark")]


def _before() -> str:
    """The after-landing query's result in the source, where one more order was counted."""
    from fabric_backend.migrate import compare
    from fabric_backend.migration_tools import _counts, _plan
    export, counts = _counts({"krusgraph-export.json": d.POSTGRES}, "postgres")
    schema, execute = d.landed()
    spec = _plan(export, "postgres", None, fabric_schema=schema, **counts)["spec"]
    have = {t.lower() for t in schema.tables}
    spec = {"tables": {t: v for t, v in spec["tables"].items() if t in have}, "links": [x for x in spec["links"] if {x["source"].lower(), x["target"].lower()} <= have]}
    rows = compare.run(execute, compare.counting_sql(spec, "sqlite", "dbo"))
    out = "metric,value\n" + "".join(f'"{k}",{int(v) + (1 if "orders" in k and "rows" in k else 0) if str(v).isdigit() else v}\n' for k, v in rows.items())
    return out


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    f = tmp_path_factory.mktemp("dbstart1")
    (f / "postgres.json").write_text(d.POSTGRES, encoding="utf-8")
    (f / "sqlserver.json").write_text(d.SQLSERVER, encoding="utf-8")
    (f / "sqlserver-utf16.json").write_text(d.SQLSERVER, encoding="utf-16")
    (f / "latin1.json").write_bytes(b'{"format": "krusgraph-db-export", "database": "F\xf6rs"}')
    (f / "wrong.json").write_text('{"a": 1}', encoding="utf-8")
    (f / "counts.txt").write_text(d.COUNTS, encoding="utf-8")
    (f / "counts-old.txt").write_text(d.COUNTS.replace("krusgraph-count-2|", "krusgraph-count-1|"), encoding="utf-8")
    erp = (d.DBRUN3 / "counts2022erp.txt").read_text(encoding="utf-8").splitlines(keepends=True)
    (f / "counts-erp-1.txt").write_text("".join(erp[:12]), encoding="utf-8")
    (f / "counts-erp-2.txt").write_text("".join(erp[12:]), encoding="utf-8")
    (f / "markup.json").write_text(d.with_markup(), encoding="utf-8")
    mp = pytest.MonkeyPatch()
    mp.setenv(dbexport.ENV, "1")                                # the reader takes the PostgreSQL export only while it is on
    try:
        (f / "before.csv").write_text(_before(), encoding="utf-8")
    finally:
        mp.undo()
    return f


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served, files):  # noqa: F811
    name, w, h, scheme = request.param
    mp = pytest.MonkeyPatch()
    for k in d.SWITCHES:
        mp.setenv(k, "1")
    mp.setenv("KRUSGRAPH_APP_OPEN", "off")
    from fabric_backend import guided_outside
    mp.setattr(guided_outside, "RATE", "200/minute")
    served["fresh"]()
    guided_app.LAST.clear()
    mp.setattr(server, "_connected", lambda *a, **k: d.landed())
    shots = os.environ.get("DBSTART1_SHOTS", "")
    if shots:
        os.makedirs(shots, exist_ok=True)
    prefix = os.path.join(shots, f"DBSTART1-{name}-{scheme}") if shots else ""
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    try:
        r = subprocess.run(["node", str(TESTS / "dbstart1_outside_browser.js"), served["origin"], str(w), str(h), scheme,
                            os.environ.get("DBSTART1_SCALE", "1"), axe, str(files), prefix],
                           capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    finally:
        mp.undo()
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_the_walk_has_no_console_error_and_asks_no_other_site(run):
    assert run["errors"] == [] and run["elsewhere"] == []


def test_the_chat_stays_first_and_the_path_is_one_press_away(run):
    assert run["closed"] == {"root": False, "chat": True, "sent": 0} and run["opened"] == {"root": True, "chat": False}
    assert run["back"] == {"chat": True, "focus": "My data is not in Fabric yet"}


def test_the_keyboard_lands_on_each_question_and_the_first_choice_is_next(run):
    assert [x for x in run["focus"] if not x[1]] == []
    assert run["firstTab"].startswith("SQL Server")


def test_nothing_of_a_file_is_sent_before_the_button(run):
    assert run["sentBefore"] == 0 and run["sendOff"] is True
    assert "Nothing was sent" in run["wrong"] and "Nothing was sent" in run["other"]
    assert [x for x in run["sent"] if x[0] in ("step", "go") and (x[2] or x[3])] == []
    assert [x[0] for x in run["sent"] if x[2]][:5] == ["plan", "report", "plan", "compare", "compare"]


def test_the_page_says_what_is_sent_and_what_is_kept(run):
    t = run["text"]["04-file"]
    assert "What is sent" in t and "What is kept" in t and "No rows." in t and "Not sent yet" in t


def test_the_plan_says_what_holds_and_what_is_broken_in_words(run):
    assert "Not counted" in run["text"]["05b-tables"] and "✕ Broken" not in run["text"]["05b-tables"]
    assert "4 things to decide" in run["text"]["07-plan-counted"]
    t = run["text"]["07c-plan-open"]
    assert "has no line in the result" in t                        # why one was not counted
    assert "Kund's Rader" in t and "✕ Broken" in t and "✓ Holds" in t
    assert len(run["reports"]) == 2 and run["script"] == {"name": dbexport.FILE_NAMES["postgres"], "text": dbexport.script("postgres")}


def test_after_landing_the_tables_are_compared_and_the_usual_path_goes_on(run):
    t = run["text"]["11-compare"]
    assert "7 of 10" in t and "3 tables are not in Fabric" in t and "Before the move: 7 rows without a match." in t
    assert "✓ Holds" in run["text"]["11b-compare-open"] and "Kund's Rader" in t
    assert "in the numbers" in run["text"]["13-differences"]
    assert "demo_lh" in run["goOn"] and run["fileAfterReload"] is False


def test_the_sql_server_file_is_read_as_windows_saves_it_and_asks_for_a_schema(run):
    assert "in 4 schemas" in run["localRead"]
    assert "Försäljning" in run["text"]["21-schemas"] and "about" in run["text"]["22-sqlserver-plan"]
    note, t = run["text"]["22b-sqlserver-count"], run["text"]["22c-sqlserver-counted"]
    assert "VIEW DEFINITION on the database" in note and "on SQL Server 2022" in note
    assert "Counted in the source" in t and "✓ Holds" in t
    assert "Nothing was sent" in run["old"] and "earlier version" in run["old"]
    assert run["forgotten"] == {"kept": False, "send": True}


def test_oracle_has_one_way_and_the_page_says_so(run):
    assert "one way today" in run["text"]["24-oracle"] and "It needs" in run["text"]["25-oracle-land"]


def test_names_that_are_markup_are_drawn_as_text(run):
    assert run["markup"] == {"pwned": False, "imgs": 0, "text": True}
    assert "order_lines" not in run["storage"] and "krusgraph-db-export" not in run["storage"]


def test_it_fits_the_screen_with_buttons_a_thumb_can_press(run):
    assert [x for x in run["overflow"] if x[1] > 0] == [] and run["small"] == []


def test_axe_finds_nothing(run):
    if not AXE_JS.is_file():
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == []
