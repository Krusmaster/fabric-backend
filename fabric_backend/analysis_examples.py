"""ANALYS1 (1 January 2027): the two docs pages "Forecast the coming weeks" and "Group your customers".

The pages' numbers and figures are one run of the code the generated notebooks hold (advanced_stages.CORE: plain pandas,
numpy and scikit-learn) on the sales orders of the synthetic SAP demo (sap_demo36: VBAK with its items VBAP). The server
has neither pandas nor scikit-learn, so the run is kept as data:

    python -m fabric_backend.analysis_examples        writes analysis_examples_data.py (needs pandas and scikit-learn)

`compute()` is that run; tests/test_aa1_advanced_stages.py runs it again where the packages are installed and fails when
the kept data differs. `placeholders()` fills the pages' {{CONCEPT_ANALYS_...}} marks in DOCS.md and `figures()` draws the four
figures (inline SVG in the site's colour tokens, `.af-*` in site.css; a wide and a narrow drawing each). Nothing here is
typed by hand that the run gives: the thresholds come from advanced_stages, the sentences a notebook prints from the
functions that print them.
"""
from __future__ import annotations

import json
from html import escape as E
from pathlib import Path

from . import advanced_stages as A

DATA_FILE = Path(__file__).with_name("analysis_examples_data.py")
KEY = ["MANDT", "VBELN"]
SHORT_WEEKS = 30                      # "what if there were only 30 weeks": the model against the last week's number


# ------------------------------------------------------------------ the run (pandas and scikit-learn) ----------------

def compute() -> dict:
    """The example's numbers: every one comes out of advanced_stages.CORE on sap_demo36's sales orders."""
    import contextlib
    import io

    import pandas as pd

    from . import sap_demo36
    ns: dict = {}
    exec(A.CORE, ns)                                                                   # noqa: S102 - the notebooks' own functions
    tables = sap_demo36.tables()

    def frame(name):
        cols, kinds, rows = tables[name]
        df = pd.DataFrame(rows, columns=cols)
        for c, k in zip(cols, kinds):
            if k != "string":
                df[c] = df[c].astype(float)
        return df

    vbak, vbap = frame("VBAK"), frame("VBAP")
    per = vbap.groupby(KEY).agg(sap_vbap_rows=("VBELN", "size"), sap_vbap_NETWR_sum=("NETWR", "sum")).reset_index()
    orders = vbak.merge(per, on=KEY, how="left")                       # stage 1: one row per order, the items summed first
    joined = vbak.merge(vbap[KEY + ["POSNR"]], on=KEY)                 # the mistake: one row per item, the order repeated

    def weekly(df):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            w = ns["weekly_orders"](df, "ERDAT")
        return w, [line for line in said.getvalue().splitlines() if line]

    def forecast(w):
        bt = ns["backtest"](w, A.HORIZON)
        model = ns["fit_forecast"](w)
        future = ns["future_frame"](w, A.HORIZON)
        ahead = [max(0.0, float(x)) for x in model.predict(future[ns["FORECAST_INPUTS"]])]
        return bt, future, ahead

    # ---- forecast
    dates = ns["as_dates"](orders["ERDAT"])
    w, left_out = weekly(orders)
    bt, future, ahead = forecast(w)
    m = bt["metrics"]
    short = ns["backtest"](w.iloc[-SHORT_WEEKS:], A.HORIZON)
    wd, _ = weekly(joined)
    btd, _fd, ahead_d = forecast(wd)
    try:
        ns["check_grain"](joined, KEY)
        stop = ""
    except ValueError as e:
        stop = str(e)
    fc = {
        "orders": len(orders), "items": len(vbap), "date_column": ns["pick_date"](orders, KEY + ["KUNNR"]),
        "first_date": str(dates.min().date()), "last_date": str(dates.max().date()), "left_out": left_out,
        "weeks": len(w), "first_week": str(w.index[0].date()), "last_week": str(w.index[-1].date()),
        "series": [int(x) for x in w], "baseline": bt["baseline"],
        "held_out": [{"week": str(d.date()), "actual": int(a), "baseline": int(b), "model": round(float(r), 1)}
                     for d, a, b, r in zip(bt["test"].index, bt["test"], bt["naive"], bt["regression"])],
        "mae_baseline": round(m["mae_baseline"], 2), "mae_model": round(m["mae_regression"], 2),
        "ratio": round(m["mae_regression_vs_baseline"], 2),
        "next": [{"week": str(d.date()), "model": round(a, 1), "baseline": int(b)}
                 for d, a, b in zip(future["week_start"], ahead, future["baseline_orders"])],
        "next_total": round(sum(ahead)),
        "short": {"weeks": SHORT_WEEKS, "baseline": short["baseline"], "held_out": int(short["metrics"]["weeks_held_out"]),
                  "mae_baseline": round(short["metrics"]["mae_baseline"], 2), "mae_model": round(short["metrics"]["mae_regression"], 2),
                  "ratio": round(short["metrics"]["mae_regression_vs_baseline"], 2)},
        "doubled": {"rows": len(joined), "rows_per_order": round(len(joined) / len(orders), 2), "stop": stop,
                    "mean_per_week": round(float(wd.mean()), 1), "next_total": round(sum(ahead_d)),
                    "times": round(sum(ahead_d) / sum(ahead), 2), "ratio": round(btd["metrics"]["mae_regression_vs_baseline"], 2)},
        "mean_per_week": round(float(w.mean()), 1),
    }

    # ---- groups
    def groups(df, value):
        customer = ns["customer_column"](df, ["MANDT", "KUNNR"])
        seg = ns["rfm"](df, customer, "ERDAT", value, KEY)
        X = seg[ns["SEGMENT_INPUTS"]]
        k, scores = ns["choose_k"](X, A.K_RANGE, A.K_TIE)
        seg["cluster"] = ns["segment_pipeline"](k).fit(X).predict(X)
        seg["segment"] = ns["segment_names"](seg)
        return seg, k, scores

    def table(seg):
        out = []
        for name, g in sorted(seg.groupby("segment"), key=lambda x: x[0]):
            out.append({"name": name, "customers": len(g), "recency_days": round(float(g["recency_days"].median())),
                        "orders": round(float(g["frequency"].median()), 1), "value": round(float(g["monetary"].median()))})
        return out

    seg, k, scores = groups(orders.copy(), "sap_vbap_NETWR_sum")
    segd, kd, _ = groups(joined.copy(), "NETWR")                       # the order's own amount, once per item row
    both = seg.merge(segd, on="customer", suffixes=("", "_doubled"))
    rank = lambda name: int(name.split(" ")[1])                        # noqa: E731  "Segment 1 of 2: ..." -> 1
    gr = {
        "customers": len(seg), "k": k, "silhouettes": {str(kk): round(s, 3) for kk, s in scores.items()},
        "groups": table(seg), "value_column": "sap_vbap_NETWR_sum",
        "points": [[int(r.frequency), round(float(r.monetary)), int(r.recency_days), rank(r.segment), rank(r.segment_doubled),
                    round(float(r.monetary_doubled))] for r in both.itertuples()],
        "doubled": {"k": kd, "groups": table(segd), "moved": int((both["segment"] != both["segment_doubled"]).sum()),
                    "value": round(float(seg["monetary"].sum())), "value_doubled": round(float(segd["monetary"].sum())),
                    "times": round(float(segd["monetary"].sum() / seg["monetary"].sum()), 2)},
    }
    return {"source": "sap_demo36: VBAK (sales document headers) and VBAP (items), synthetic", "forecast": fc, "groups": gr}


def write() -> Path:
    text = ('"""Written by `python -m fabric_backend.analysis_examples`; do not edit by hand.\n'
            "One run of advanced_stages.CORE on the synthetic SAP demo's sales orders; tests/test_aa1_advanced_stages.py runs it\n"
            'again where pandas and scikit-learn are installed and fails when it differs."""\n'
            "DATA = " + json.dumps(compute(), indent=1, ensure_ascii=False) + "\n")
    DATA_FILE.write_text(text, encoding="utf-8")
    return DATA_FILE


def data() -> dict:
    from .analysis_examples_data import DATA
    return DATA


# ------------------------------------------------------------------ the pages' words ---------------------------------

def _n(x) -> str:
    return f"{x:,}".replace(",", " ") if isinstance(x, int) else f"{x:,.1f}".replace(",", " ")


def _r1(x: float) -> str:
    """One decimal, a half rounded up (8.25 -> 8.3), as a reader with a calculator rounds it."""
    import math
    return f"{math.floor(x * 10 + 0.5) / 10:.1f}"


def _day(iso: str) -> str:
    import datetime
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B')} {d.year}"


def _group_words(name: str) -> str:
    return name.split(": ", 1)[1]


def placeholders() -> dict:
    """{mark: a function that gives its text}, as concepts.fill() wants them."""
    return {k: (lambda v=v: v) for k, v in _words().items()}


def _words() -> dict[str, str]:
    d = data()
    f, g = d["forecast"], d["groups"]
    held = "\n".join(f"| {_day(h['week'])} | {h['actual']} | {h['baseline']} | {h['model']:.1f} |" for h in f["held_out"])
    ahead = "\n".join(f"| {_day(h['week'])} | {h['model']:.1f} | {h['baseline']} |" for h in f["next"])
    rows = "\n".join(f"| {x['name']} | {x['customers']} | {x['recency_days']} | {x['orders']:g} | {_n(x['value'])} |" for x in g["groups"])
    rows_d = "\n".join(f"| {x['name']} | {x['customers']} | {_n(x['value'])} |" for x in g["doubled"]["groups"])
    sil = ", ".join(f"{k}: {s:.3f}" for k, s in g["silhouettes"].items())
    big, small = g["groups"][0], g["groups"][-1]
    return {
        "CONCEPT_ANALYS_MIN_ORDERS": str(A.MIN_ORDERS), "CONCEPT_ANALYS_MIN_WEEKS": str(A.MIN_WEEKS), "CONCEPT_ANALYS_MIN_CUSTOMERS": str(A.MIN_CUSTOMERS),
        "CONCEPT_ANALYS_HORIZON": str(A.HORIZON), "CONCEPT_ANALYS_YEAR_WEEKS": str(52 + A.HORIZON),
        "CONCEPT_ANALYS_K_RANGE": f"{A.K_RANGE[0]} to {A.K_RANGE[-1]}", "CONCEPT_ANALYS_K_TIE": f"{A.K_TIE:g}",
        "CONCEPT_ANALYS_TOO_FEW": A.TOO_FEW.format(n=60, min=A.MIN_ORDERS),
        "CONCEPT_ANALYS_F_ORDERS": _n(f["orders"]), "CONCEPT_ANALYS_F_WEEKS": str(f["weeks"]),
        "CONCEPT_ANALYS_F_FIRST": _day(f["first_date"]), "CONCEPT_ANALYS_F_LAST": _day(f["last_date"]),
        "CONCEPT_ANALYS_F_LEFT_OUT": "\n".join("> " + line for line in f["left_out"]),
        "CONCEPT_ANALYS_F_HELD": held, "CONCEPT_ANALYS_F_NEXT": ahead, "CONCEPT_ANALYS_F_NEXT_TOTAL": _n(f["next_total"]),
        "CONCEPT_ANALYS_F_MAE_BASE": f"{_r1(f['mae_baseline'])}", "CONCEPT_ANALYS_F_MAE_MODEL": f"{_r1(f['mae_model'])}", "CONCEPT_ANALYS_F_RATIO": f"{f['ratio']:.2f}",
        "CONCEPT_ANALYS_F_MEAN": f"{f['mean_per_week']:.0f}",
        "CONCEPT_ANALYS_S_WEEKS": str(f["short"]["weeks"]),
        "CONCEPT_ANALYS_S_MAE_BASE": f"{_r1(f['short']['mae_baseline'])}", "CONCEPT_ANALYS_S_MAE_MODEL": f"{_r1(f['short']['mae_model'])}",
        "CONCEPT_ANALYS_S_RATIO": f"{f['short']['ratio']:.2f}",
        "CONCEPT_ANALYS_D_ROWS": _n(f["doubled"]["rows"]), "CONCEPT_ANALYS_D_PER": f"{f['doubled']['rows_per_order']:.1f}",
        "CONCEPT_ANALYS_D_NEXT_TOTAL": _n(f["doubled"]["next_total"]),
        "CONCEPT_ANALYS_D_RATIO": f"{f['doubled']['ratio']:.2f}", "CONCEPT_ANALYS_D_STOP": f["doubled"]["stop"],
        "CONCEPT_ANALYS_G_CUSTOMERS": str(g["customers"]), "CONCEPT_ANALYS_G_K": str(g["k"]), "CONCEPT_ANALYS_G_SILHOUETTES": sil, "CONCEPT_ANALYS_G_TABLE": rows,
        "CONCEPT_ANALYS_G_BIG": _group_words(big["name"]), "CONCEPT_ANALYS_G_BIG_N": str(big["customers"]),
        "CONCEPT_ANALYS_G_BIG_ORDERS": f"{big['orders']:g}", "CONCEPT_ANALYS_G_BIG_DAYS": str(big["recency_days"]),
        "CONCEPT_ANALYS_G_SMALL": _group_words(small["name"]), "CONCEPT_ANALYS_G_SMALL_N": str(small["customers"]),
        "CONCEPT_ANALYS_G_SMALL_ORDERS": f"{small['orders']:g}", "CONCEPT_ANALYS_G_SMALL_DAYS": str(small["recency_days"]),
        "CONCEPT_ANALYS_GD_TABLE": rows_d, "CONCEPT_ANALYS_GD_MOVED": str(g["doubled"]["moved"]), "CONCEPT_ANALYS_GD_TIMES": f"{g['doubled']['times']:.1f}",
        "CONCEPT_ANALYS_GD_VALUE": _n(g["doubled"]["value"]), "CONCEPT_ANALYS_GD_VALUE_DOUBLED": _n(g["doubled"]["value_doubled"]),
    }


# ------------------------------------------------------------------ the figures --------------------------------------

def _fig(ident: str, wide: str, narrow: str, caption: str, inner: str) -> str:
    return (f'<figure class="cx-fig" id="{ident}"><div class="cx-frame"><div class="cx-wide">{wide}</div>'
            f'<div class="cx-narrow">{narrow}</div></div><figcaption class="muted tiny">{E(caption)}</figcaption></figure>\n{inner}')


def _svg(width: int, height: float, said: str, parts: list[str]) -> str:
    return (f'<svg class="cx-svg af-svg" viewBox="0 0 {width} {height:.0f}" width="{width}" role="img" aria-label="{E(said)}">'
            + "".join(parts) + "</svg>")


def _line(points, cls: str) -> str:
    return f'<path class="af-l {cls}" d="M' + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) + '"/>'


SHOWN, SHOWN_NARROW = 60, 34          # weeks of history drawn before the coming weeks (the held-out ones are the last of them)


def _forecast_svg(narrow: bool) -> str:
    f = data()["forecast"]
    W, fs = (360, 12) if narrow else (760, 14)
    left, right, top, plot_h = (30, 8, 64 if narrow else 44, 170 if narrow else 220)
    hist = f["series"][-(SHOWN_NARROW if narrow else SHOWN):]
    held, nxt = f["held_out"], f["next"]
    n = len(hist) + len(nxt)
    top_v = max(max(hist), max(h["baseline"] for h in held), max(x["baseline"] for x in nxt), max(x["model"] for x in nxt))
    ymax = (int(top_v / 10) + 1) * 10
    X = lambda i: left + (W - left - right) * i / (n - 1)                       # noqa: E731
    Y = lambda v: top + plot_h * (1 - v / ymax)                                  # noqa: E731
    h0 = len(hist) - len(held)
    parts = []
    for v in range(0, ymax + 1, 10 if ymax <= 60 else 20):                      # the scale
        parts.append(f'<path class="af-grid" d="M{left} {Y(v):.1f} H{W - right}"/>'
                     f'<text class="af-tick" x="{left - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="{fs - 2}">{v}</text>')
    parts.append(f'<rect class="af-band" x="{X(h0 - .5):.1f}" y="{top}" width="{X(len(hist) - .5) - X(h0 - .5):.1f}" height="{plot_h}"/>')
    parts.append(f'<path class="af-now" d="M{X(len(hist) - .5):.1f} {top - 6} V{top + plot_h}"/>')
    now = X(len(hist) - .5)
    for x, anchor, words in ((now - 6, "end", f"{len(held)} weeks held out"), (now + 6, "start", f"next {len(nxt)}")):
        parts.append(f'<text class="af-w" x="{x:.1f}" y="{top - 10}" text-anchor="{anchor}" font-size="{fs - 1}">{E(words)}</text>')
    parts.append(_line([(X(i), Y(v)) for i, v in enumerate(hist)], "af-actual"))
    parts.append(_line([(X(h0 + i), Y(h["baseline"])) for i, h in enumerate(held)]
                       + [(X(len(hist) + i), Y(x["baseline"])) for i, x in enumerate(nxt)], "af-base"))
    parts.append(_line([(X(h0 + i), Y(h["model"])) for i, h in enumerate(held)]
                       + [(X(len(hist) + i), Y(x["model"])) for i, x in enumerate(nxt)], "af-model"))
    y = top + plot_h + 20
    parts.append(f'<text class="af-tick" x="{left}" y="{y}" font-size="{fs - 2}">week of {E(_day(_back(f["last_week"], len(hist) - 1)))}</text>'
                 f'<text class="af-tick" x="{W - right}" y="{y}" text-anchor="end" font-size="{fs - 2}">week of {E(_day(nxt[-1]["week"]))}</text>')
    # the legend, above the plot
    keys = (("af-actual", "orders per week"), ("af-base", "same week last year"), ("af-model", "the model"))
    x, ly = left, 14
    for cls, words in keys:
        parts.append(f'<path class="af-l {cls}" d="M{x} {ly - 4} h22"/><text x="{x + 28}" y="{ly}" font-size="{fs - 1}">{E(words)}</text>')
        if narrow:
            ly += 16
        else:
            x += 52 + int(len(words) * fs * 0.56)
    # the two errors, drawn to scale
    y += 34
    full = W - left - right - 64
    for words, v, cls in ((f"same week last year: off by {_r1(f['mae_baseline'])} orders a week", f["mae_baseline"], "af-b-base"),
                          (f"the model: off by {_r1(f['mae_model'])} orders a week", f["mae_model"], "af-b-model")):
        w = full * v / max(f["mae_baseline"], f["mae_model"])
        parts.append(f'<text class="af-w" x="{left}" y="{y:.0f}" font-size="{fs}">{E(words)}</text>'
                     f'<rect class="{cls}" x="{left}" y="{y + 8:.0f}" width="{w:.1f}" height="18" rx="5"/>')
        y += 52
    said = (f"A line chart of orders per week for the last {len(hist)} whole weeks and the next {len(nxt)}. Over the {len(held)} weeks "
            f"held out, the same week a year earlier was off by {_r1(f['mae_baseline'])} orders a week on average and the model by "
            f"{_r1(f['mae_model'])}. Two bars under the chart show the two errors to scale.")
    return _svg(W, y - 18, said, parts)


def _back(iso: str, weeks: int) -> str:
    import datetime
    return str(datetime.date.fromisoformat(iso) - datetime.timedelta(weeks=weeks))


def _bars_svg(narrow: bool, rows, said: str) -> str:
    """Two bars to scale: (words, number, its text, 'ok' | 'bad')."""
    W, fs = (360, 13) if narrow else (760, 15)
    pad = 2
    full = W - 2 * pad - (76 if narrow else 110)
    top = max(v for _w, v, _t, _c in rows)
    parts, y = [], 18
    for words, v, text, tone in rows:
        w = full * v / top
        parts.append(f'<g class="mp-{tone}"><text x="{pad}" y="{y}" class="mp-w" font-size="{fs}">{E(words)}</text>'
                     f'<rect x="{pad}" y="{y + 10}" width="{w:.1f}" height="28" rx="6"/>'
                     f'<text x="{pad + w + 10:.1f}" y="{y + 31}" class="mp-v" font-size="{fs + 5}">{E(text)}</text></g>')
        y += 74
    return (f'<svg class="cx-svg mp-svg" viewBox="0 0 {W} {y - 28}" width="{W}" role="img" aria-label="{E(said)}">' + "".join(parts) + "</svg>")


def _forecast_doubled(narrow: bool) -> str:
    f = data()["forecast"]
    d = f["doubled"]
    return _bars_svg(narrow, ((f"one row per order: orders in the next {A.HORIZON} weeks", f["next_total"], _n(f["next_total"]), "ok"),
                              ("orders joined to their items first: the same forecast", d["next_total"], _n(d["next_total"]), "bad")),
                     f"Two bars drawn to scale. The forecast for the next {A.HORIZON} weeks from one row per order: {f['next_total']} orders. "
                     f"The same forecast after the orders were joined to their items, {d['rows_per_order']:.1f} rows per order: {d['next_total']}.")


def _scatter_svg(narrow: bool, doubled: bool) -> str:
    import math
    g = data()["groups"]
    pts = g["points"]
    W, fs = (360, 12) if narrow else (760, 14)
    left, right, top, plot_h = (44 if narrow else 58, 10, 40 if narrow else 30, 230 if narrow else 300)
    xs = [p[0] for p in pts]
    ys = [p[5] if doubled else p[1] for p in pts]
    lx, hx = math.log10(max(1, min(xs)) * .85), math.log10(max(xs) * 1.15)
    ly, hy = math.log10(max(1, min(p[1] for p in pts)) * .8), math.log10(max(max(p[5] for p in pts), max(p[1] for p in pts)) * 1.2)
    X = lambda v: left + (W - left - right) * (math.log10(max(1, v)) - lx) / (hx - lx)      # noqa: E731
    Y = lambda v: top + plot_h * (1 - (math.log10(max(1, v)) - ly) / (hy - ly))              # noqa: E731
    parts = []
    for v in (100, 1000, 10000, 100000):
        if ly <= math.log10(v) <= hy:
            parts.append(f'<path class="af-grid" d="M{left} {Y(v):.1f} H{W - right}"/>'
                         f'<text class="af-tick" x="{left - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="{fs - 2}">{_n(v)}</text>')
    for v in (1, 2, 5, 10, 20, 50):
        if lx <= math.log10(v) <= hx:
            parts.append(f'<text class="af-tick" x="{X(v):.1f}" y="{top + plot_h + 16}" text-anchor="middle" font-size="{fs - 2}">{v}</text>')
    r = 3.2 if narrow else 4.2
    order = sorted(range(len(pts)), key=lambda i: (pts[i][3] != pts[i][4]) if doubled else 0)      # the moved ones on top
    for i in order:
        p = pts[i]
        group = p[4] if doubled else p[3]
        cls = "af-moved" if doubled and p[3] != p[4] else f"af-g{group}"
        parts.append(f'<circle class="af-p {cls}" cx="{X(p[0]):.1f}" cy="{Y(ys[i]):.1f}" r="{r}"/>')
    parts.append(f'<text class="af-tick" x="{(left + W - right) / 2:.0f}" y="{top + plot_h + 34}" text-anchor="middle" font-size="{fs - 1}">'
                 'orders per customer</text>')
    parts.append(f'<text class="af-tick" x="{left}" y="{top - 8}" font-size="{fs - 1}">value per customer</text>')
    names = {1: "group 1", 2: "group 2"}
    keys = [(f"af-g{i}", f"{names[i]}: {x['customers']} customers") for i, x in enumerate((g["doubled"] if doubled else g)["groups"], 1)]
    if doubled:
        keys.append(("af-moved", f"in another group than before: {g['doubled']['moved']}"))
    x, y = left, top + plot_h + (58 if not narrow else 56)
    for cls, words in keys:
        parts.append(f'<circle class="af-p {cls}" cx="{x + 6}" cy="{y - 4}" r="5"/><text x="{x + 18}" y="{y}" font-size="{fs - 1}">{E(words)}</text>')
        if narrow or doubled:
            y += 18
        else:
            x += 44 + int(len(words) * fs * 0.56)
    big, small = g["groups"][0], g["groups"][-1]
    said = ((f"The same {g['customers']} customers with each order's amount counted once per item row. {g['doubled']['groups'][0]['customers']} "
             f"customers are now in group 1, and {g['doubled']['moved']} customers are in another group than before.") if doubled else
            (f"Each of the {g['customers']} customers as a point: the number of orders across, the value up, both on a scale where each "
             f"step is ten times the one before. Group 1, {big['customers']} customers, sits up and to the right; group 2, "
             f"{small['customers']} customers, down and to the left."))
    return _svg(W, y + (2 if narrow or doubled else 8), said, parts)


def _forecast_figure(inner: str) -> str:
    return _fig("forecast-backtest", _forecast_svg(False), _forecast_svg(True),
                "The weeks held out, the same week a year earlier, the model, and the coming weeks. The two bars are drawn to scale.", inner)


def _forecast_doubled_figure(inner: str) -> str:
    return _fig("forecast-doubled-join", _forecast_doubled(False), _forecast_doubled(True),
                "The same code on the same orders, before and after a join that repeats each order. Drawn to scale.", inner)


def _groups_figure(inner: str) -> str:
    return _fig("customer-groups", _scatter_svg(False, False), _scatter_svg(True, False),
                "One point per customer. How recently each customer ordered is the third measure and is not drawn.", inner)


def _groups_doubled_figure(inner: str) -> str:
    return _fig("customer-groups-doubled-join", _scatter_svg(False, True), _scatter_svg(True, True),
                "The same customers after a join that repeats each order's amount once per item row.", inner)


def figures() -> dict:
    return {"analys-forecast": _forecast_figure, "analys-forecast-doubled": _forecast_doubled_figure,
            "analys-groups": _groups_figure, "analys-groups-doubled": _groups_doubled_figure}


if __name__ == "__main__":
    print(write())
