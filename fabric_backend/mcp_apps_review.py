"""MCP Apps, second card (round n124): review_plan's answer as an ER diagram with the decisions still to make.

Behind the same flag as the n119 card (KRUSGRAPH_MCP_APPS, off unless "1"); with the flag off nothing here reaches the
server. It follows `mcp_apps.py` and the specification read there (modelcontextprotocol/ext-apps,
specification/2026-01-26/apps.mdx, Status: Stable): a `ui://` resource served as `text/html;profile=mcp-app` through the
SDK's `Apps` extension, the tool pointing at it with `_meta.ui.resourceUri` and the deprecated flat
`_meta["ui/resourceUri"]`, no `_meta.ui.csp` (the host's restrictive default applies), and the view talking to the host
with JSON-RPC 2.0 over postMessage (`ui/initialize`, `ui/notifications/initialized`, `ui/notifications/tool-input`,
`ui/notifications/tool-result`, `ui/notifications/size-changed`, `tools/call`). No code from that repository is copied.

What the card shows, all of it read from review_plan's answer (since n137 in every form a host may deliver it, see
mcp_apps.READ_JS: structuredContent, the text content as JSON, or either wrapped as {"result": "<JSON text>"}):

- the summary and the answer's `attention` lines;
- an ER diagram drawn as inline SVG from `review.snapshot`: one box per table with its key columns marked "key" and its
  referencing columns marked "ref", one arrow per relationship labelled with its rule and, when the item was checked,
  its counts (rows with a value, orphans); items with a failed or stale check, items left open, keyless tables and
  tables an open question is about are highlighted, rejected relationships are dashed. Since n138 (LAYOUT_JS) the
  tables a table refers to stand above it, and the edges run at right angles through the gaps between tables, so no
  edge crosses a table; each label sits on its own edge, on a track of its own, so no label covers another or a table;
- every key and relationship as text, with its review status and check verdict;
- since n136, the site's mascots (mcp_apps_mascots): Onto says the summary (the counts), the Thinker the first line of
  `attention`, the Builder the answer's `note` (what to do next with the file, also shown under "Next steps"); each
  word for word from the text answer and on the card; glad only when every item was checked, every check passed and
  nothing needs attention; a button on the card hides them;
- for each item still undecided (review "proposed" or "open") one button that asks the host to call review_plan again
  with that one decision. Nothing else can be called: the only tool the page names is review_plan, which builds the
  review file in its answer and creates nothing in Fabric.

The call a button asks for: the original call's workspace, source, schema, keys, confirmed and tables, plus `previous`
set to the review file of the answer on screen (so earlier decisions and checks are carried, the way the tool documents)
and `decisions` with the one item. `validate` and `max_items` are not carried: the checks travel in `previous`, so a
decision does not run the counting queries again.
"""
from __future__ import annotations

import json

from . import mcp_apps
from . import mcp_apps_map as card_map
from . import mcp_apps_mascots as mascots

CARD_URI = "ui://krusgraph/review-plan-card.html"
TOOL = "review_plan"
DECISIONS = ("accepted", "rejected", "open")      # what a button can record; review.REVIEW without "proposed"
UNDECIDED = ("proposed", "open")
# The arguments carried from the review_plan call into the call a button asks for; previous and decisions are the card's.
CARRIED = ("workspace", "source", "schema", "keys", "confirmed", "tables")
SVG_NS = "http://www.w3.org/2000/svg"             # a namespace name for createElementNS, not a location; nothing loads it


def tool_meta(on: bool | None = None) -> dict | None:
    """review_plan's `_meta` when the flag is on, else None (no `_meta` at all)."""
    if not (mcp_apps.enabled() if on is None else on):
        return None
    return {"ui": {"resourceUri": CARD_URI}, "ui/resourceUri": CARD_URI}


def add_to(apps) -> None:
    """Registers the card on the SDK's Apps extension that mcp_apps.extensions() builds."""
    apps.add_html_resource(CARD_URI, card_html(), name="review_plan_card", title="Plan review",
                           description="review_plan's answer as an ER diagram: each relationship with its rule and "
                                       "counts, keys marked, findings highlighted, and a button per undecided item "
                                       "that asks the host to call review_plan with that decision.",
                           prefers_border=True)


def card_html() -> str:
    """One self-contained HTML5 document: no src, href, url(), @import, fetch or other load. The diagram is SVG built in
    the page from the answer; every word on the card is in review_plan's text answer or is a label of the card itself."""
    allowed = json.dumps({TOOL: list(CARRIED)}, separators=(",", ":"))
    from . import mcp_apps_pictures as pictures              # n170: the map above the column diagram
    pic = pictures.html_parts()
    from . import mcp_apps_next as nxt                       # n218: next steps, Accept / Reject and Re-plan
    from .mcp_apps_size import SIZE_JS                   # WB13 (#89)
    from . import plain_states                           # WORD2: the card's label for the state, read at start
    return plain_states.card(_HTML.replace("__SIZE_JS__", SIZE_JS).replace("__ALLOWED__", allowed).replace("__PROTOCOL__", mcp_apps.PROTOCOL_VERSION).replace("__PICTURES__", pic["section"])
            .replace("__SVGNS__", SVG_NS).replace("__DECISIONS__", json.dumps(list(DECISIONS)))
            .replace("__UNDECIDED__", json.dumps(list(UNDECIDED)))
            .replace("__MASCOT_CSS__", mascots.CSS).replace("__RESULT_CSS__", mcp_apps.RESULT_CSS).replace("__MASCOT_TOGGLE__", mascots.TOGGLE)
            .replace("__MASCOTS__", mascots.section()).replace("__MASCOT_JS__", mascots.JS)
            .replace("__READ_JS__", mcp_apps.READ_JS + mcp_apps.call_js() + mcp_apps.RESULT_JS + nxt.js(links=False) + pic["js"])
            .replace("__PICTURE_CSS__", pic["css"] + nxt.NEXT_CSS))


# n138: the ER diagram's layout as a pure function (erLayout). ERCLEAN1: it lives in mcp_apps_map.py, because the map on
# every card uses it too. tests/test_n138_card_polish.py checks its geometry in a browser.
LAYOUT_JS = card_map.LAYOUT_JS


_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Plan review</title>
<style>
:root {
  color-scheme: light dark;
__PALETTE__  --kg-radius: var(--border-radius-lg, 14px);
  --kg-font: var(--font-sans, system-ui, -apple-system, "Segoe UI", sans-serif);
}
* { box-sizing: border-box }
[hidden] { display: none !important }
html, body { margin: 0; background: var(--kg-bg); color: var(--kg-ink); font: 15px/1.45 var(--kg-font) }
main { padding: 14px 16px; display: grid; gap: 12px; min-width: 0 }
h1 { margin: 0; font-size: 17px; font-weight: 650 }
h2 { margin: 0 0 4px; font-size: 13.5px; font-weight: 600; color: var(--kg-muted) }
p { margin: 0 }
.muted { color: var(--kg-muted); font-size: 13.5px }
ul { margin: 0; padding-left: 18px }
li { margin: 2px 0; overflow-wrap: anywhere }
.warn { color: var(--kg-warn) }
.ok { color: var(--kg-ok) }
#diagram { width: 100%; overflow-x: auto }
svg { display: block; font-family: var(--kg-font) }
svg .box > rect { fill: var(--kg-bg); stroke: var(--kg-pic-box); stroke-width: 1 }
svg .box.finding > rect { stroke: var(--kg-warn); stroke-width: 1.8 }
svg .box .name { fill: var(--kg-ink); font-size: 13px; font-weight: 650 }
svg .box .col { fill: var(--kg-ink); font-size: 12px }
svg .box .more { fill: var(--kg-muted); font-size: 11.5px }
svg .box .tag { fill: var(--kg-ink); font-size: 10.5px; font-weight: 650 }
svg .box .tag.ref { fill: var(--kg-muted) }
svg .box .tag.nokey { fill: var(--kg-muted); font-weight: 500 } svg .box.finding .tag.nokey { fill: var(--kg-warn); font-weight: 650 }
svg .box line { stroke: var(--kg-line) }
svg .rel path { fill: none; stroke: var(--kg-pic-edge); stroke-width: 1.2; stroke-linejoin: round }
svg .rel.finding path { stroke: var(--kg-warn); stroke-width: 2 }
svg .rel.rejected path { stroke-dasharray: 5 4; opacity: .7 }
svg .rel .head { fill: var(--kg-pic-edge); stroke: none }
svg .rel.finding .head { fill: var(--kg-warn) }
svg .label rect { fill: var(--kg-bg) }
svg .label text { fill: var(--kg-ink); font-size: 11px }
svg .label .rule { fill: var(--kg-warn); font-weight: 650 }
.items { display: grid; gap: 6px }
.item { border: 1px solid var(--kg-line); border-radius: 10px; padding: 6px 10px; display: grid; gap: 4px; min-width: 0 }
.item.finding { border-color: var(--kg-warn) }
.item .what { font-weight: 600; overflow-wrap: anywhere }
.decide { display: flex; flex-wrap: wrap; gap: 6px; align-items: center }
select, input, button { font: inherit; font-size: 14px; color: var(--kg-ink); background: var(--kg-card);
  border: 1px solid var(--kg-line); border-radius: 8px; padding: 3px 8px; min-width: 0 }
input { flex: 1 1 140px }
button { font-weight: 650; border-radius: 999px; padding: 3px 14px; cursor: pointer }
button:disabled { cursor: default; opacity: .6 }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important } }
__MASCOT_CSS__
__RESULT_CSS__
details.kg-fold > summary { cursor: pointer; color: var(--kg-muted); font-size: 13.5px }
__PICTURE_CSS__
</style>
</head>
<body>
<main>
  <div class="kg-head"><h1>Plan review</h1>__MASCOT_TOGGLE__</div>
  <p id="verdict" class="muted" role="status">Reading the review…</p>
  <section id="nextsteps" hidden></section>
  __MASCOTS__
  <section id="attention" hidden><h2>Needs attention</h2><ul id="attention-list"></ul></section>
  __PICTURES__
  <details id="er-fold" class="kg-fold" open><summary>The column diagram</summary>
  <section id="er" hidden><h2>Tables and relationships</h2><div id="diagram"></div>
    <p class="muted">Arrows point from the referencing table to the table it refers to. A line with words on it failed or needs a decision: its rule and, when checked, the counts. The list below has the rule and the counts of every link.</p></section>
  </details>
  <details id="list-fold" class="kg-fold" open><summary id="list-sum">Every key and link</summary>
  <section id="list" hidden><h2>Keys and relationships</h2><div id="items" class="items"></div>
    <div class="replan"><button type="button" id="replan" disabled>Re-plan with my decisions</button>
      <span id="staged" class="muted">Accept or reject keys and links above, then re-plan.</span></div></section>
  </details>
  <section id="next" hidden><h2>Next steps</h2><p id="note"></p></section>
  <p id="call" class="muted" role="status" hidden></p>
  <div id="call-result" hidden></div>
  <p class="muted">The same answer is in the text of the tool result. Accept and Reject only mark your decision on the card; Re-plan with my decisions asks the host to plan again with all of them (or sends that request to the chat). The review file is in the answer; nothing is created in Fabric.</p>
</main>
<script>
(function () {
  "use strict";
  var ALLOWED = __ALLOWED__;            // the one tool a button can ask for -> the arguments carried over from this call
  var TOOL = "review_plan";
  var DECISIONS = __DECISIONS__, UNDECIDED = __UNDECIDED__;
  var NS = "__SVGNS__";
  var input = {}, answer = null;
  var nextId = 1, pending = {};
  function send(msg) { window.parent.postMessage(msg, "*"); }
  function request(method, params) {
    var id = nextId++;
    send({ jsonrpc: "2.0", id: id, method: method, params: params });
    return new Promise(function (resolve, reject) { pending[id] = { resolve: resolve, reject: reject }; });
  }
  function notify(method, params) { send({ jsonrpc: "2.0", method: method, params: params || {} }); }
__MASCOT_JS__
  function el(tag, text, cls) { var e = document.createElement(tag); if (text != null) e.textContent = String(text); if (cls) e.className = cls; return e; }
  function sv(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = String(text);
    return e;
  }
__READ_JS__
  function lower(s) { return String(s).toLowerCase(); }

  // ---------------------------------------------------------------- what is a finding
  function itemFinding(it) {
    var c = (it.check || {}).status;
    return c === "failed" || c === "stale" || it.review === "open";
  }
  function checkText(it) {
    var c = it.check || {}, r = c.result || {};
    if (c.status === "passed" || c.status === "failed" || c.status === "stale") {
      var counts = it.type === "key"
        ? r.rows + " rows, " + r.nulls + " nulls, " + r.distinct + " distinct"
        : r.rows_with_value + " rows with a value, " + r.orphans + " orphans";
      return (c.status === "stale" ? "stale (was " + c.was + "): " : c.status + ": ") + counts;
    }
    return "not checked";
  }
  function whatOf(it) {
    if (it.type === "key") return "key of " + it.table + ": " + ((it.columns || []).join(" + ") || "none") + " (" + it.rule + ")";
    return it.source + "." + it.columns.join("+") + " → " + it.target + "." + (it.target_columns || []).join("+") + " (" + it.rule + ")";
  }

  // ---------------------------------------------------------------- the diagram
  function linesOf(rv, n) {
    var t = rv.snapshot.tables[n], cols = Object.keys(t.columns || {}), key = (t.key || []).map(lower);
    var refs = {};
    (rv.snapshot.relationships || []).forEach(function (r) { if (lower(r.source) === lower(n)) r.columns.forEach(function (c) { refs[lower(c)] = 1; }); });
    var marked = cols.filter(function (c) { return key.indexOf(lower(c)) >= 0 || refs[lower(c)]; });
    var other = cols.filter(function (c) { return marked.indexOf(c) < 0; });
    var shown = marked.concat(other.slice(0, Math.max(0, 6 - marked.length)));
    var lines = shown.map(function (c) {
      return { text: c, tag: key.indexOf(lower(c)) >= 0 ? "key" : (refs[lower(c)] ? "ref" : "") };
    });
    if (cols.length > shown.length) lines.push({ text: "+" + (cols.length - shown.length) + " more columns", more: true });
    return lines;
  }
  function cut(s, chars) { return s.length > chars ? s.slice(0, Math.max(1, chars - 1)) + "…" : s; }

  function drawDiagram(rv, findings) {
    var host = document.getElementById("diagram");
    var width = Math.max(200, Math.floor(host.clientWidth || 600));
    var names = Object.keys(rv.snapshot.tables), byLower = {};
    names.forEach(function (n, i) { byLower[lower(n)] = i; });
    var items = {}; (rv.items || []).forEach(function (it) { items[it.id] = it; });
    var svg = sv("svg", { width: width, height: 10, role: "group",
                          "aria-label": "ER diagram: " + names.length + " tables, " + (rv.snapshot.relationships || []).length + " relationships" });
    var edgesG = sv("g", { "class": "edges" }), tablesG = sv("g", { "class": "tables" }), labelsG = sv("g", { "class": "labels" });
    svg.appendChild(edgesG); svg.appendChild(tablesG); svg.appendChild(labelsG);
    host.textContent = "";
    host.appendChild(svg);

    // the relationships with their labels, measured in the page before the layout
    var rels = [];
    (rv.snapshot.relationships || []).forEach(function (r) {
      var s = byLower[lower(r.source)], t = byLower[lower(r.target)];
      if (s == null || t == null) return;
      var id = "rel:" + r.source + "." + r.columns.join("+") + ">" + r.target, it = items[id] || {};
      var c = it.check || {}, res = c.result || {};
      var line2 = (c.status === "passed" || c.status === "failed" || c.status === "stale")
        ? res.rows_with_value + " rows, " + res.orphans + " orphans" + (c.status === "stale" ? " (stale)" : "") : "";
      // ERCLEAN1: only a link that failed or needs a decision has words on its line; the counts of every link are in
      // the list under the diagram and in the line's own title
      var said = itemFinding(it) || it.review === "rejected";
      var line1 = (itemFinding(it) ? (c.status === "failed" && !(c.result && c.result.orphans === 0) ? "\u2715 " : "! ") : "") + r.rule + (it.review && it.review !== "proposed" ? " · " + it.review : "");
      if (!said) { rels.push({ r: r, id: id, it: it, s: s, t: t, counts: line2, lw: 0, lh: 0 }); return; }
      var lg = sv("g", { "class": "label" + (itemFinding(it) ? " finding" : ""), "data-for": id });
      var tx1 = sv("text", { "class": "rule", "text-anchor": "middle" }, line1);
      lg.appendChild(sv("rect", { rx: 5 })); lg.appendChild(tx1);
      var tx2 = null;
      if (line2) { tx2 = sv("text", { "text-anchor": "middle" }, line2); lg.appendChild(tx2); }
      labelsG.appendChild(lg);
      var lw = Math.ceil(Math.max(tx1.getComputedTextLength() || line1.length * 7,
                                  tx2 ? (tx2.getComputedTextLength() || line2.length * 7) : 0)) + 14;
      rels.push({ r: r, id: id, it: it, s: s, t: t, counts: line2, g: lg, tx1: tx1, tx2: tx2, lw: lw, lh: line2 ? 30 : 17 });
    });
    var lines = names.map(function (n) { return linesOf(rv, n); });
    var L = erLayout({ width: width, boxes: lines.map(function (ls) { return { h: 30 + ls.length * 18 + 6 }; }),
                       edges: rels.map(function (x) { return { s: x.s, t: x.t, lw: x.lw, lh: x.lh }; }) });
    svg.setAttribute("height", L.height); svg.setAttribute("viewBox", "0 0 " + width + " " + L.height);

    // tables
    names.forEach(function (n, i) {
      var b = L.boxes[i], t = rv.snapshot.tables[n], keyless = !(t.key || []).length;
      var g = sv("g", { "class": "box table" + (findings.tables[lower(n)] ? " finding" : ""), "data-table": n,
                        transform: "translate(" + b.x + "," + b.y + ")" });
      g.appendChild(sv("rect", { width: b.w, height: b.h, rx: 8 }));
      g.appendChild(sv("text", { "class": "name", x: 10, y: 19 }, cut(n, Math.floor((b.w - (keyless ? 64 : 18)) / 7.5))));
      if (keyless) g.appendChild(sv("text", { "class": "tag nokey", x: b.w - 8, y: 19, "text-anchor": "end" }, "no key"));
      g.appendChild(sv("line", { x1: 0, x2: b.w, y1: 27, y2: 27 }));
      var chars = Math.max(6, Math.floor((b.w - 46) / 7));
      lines[i].forEach(function (ln, k) {
        var yy = 27 + 16 + k * 18;
        g.appendChild(sv("text", { "class": ln.more ? "more" : "col", x: 10, y: yy }, ln.more ? ln.text : cut(ln.text, chars)));
        if (ln.tag) g.appendChild(sv("text", { "class": "tag " + ln.tag, x: b.w - 8, y: yy, "text-anchor": "end" }, ln.tag));
      });
      g.appendChild(sv("title", {}, n + (keyless ? ": no key" : ": key " + t.key.join(" + ") + " (" + t.key_rule + ")")));
      tablesG.appendChild(g);
    });

    // relationships: right-angled lines through the gaps, an arrow head into the table referred to
    rels.forEach(function (x, k) {
      var ed = L.edges[k], r = x.r, it = x.it, pts = ed.points;
      var g = sv("g", { "class": "rel" + (itemFinding(it) ? " finding" : "") + (it.review === "rejected" ? " rejected" : ""),
                        "data-id": x.id, "data-rule": r.rule, "data-source": names[x.s], "data-target": names[x.t] });
      g.appendChild(sv("path", { "class": "line", d: pts.map(function (p, m) { return (m ? "L" : "M") + p[0] + "," + p[1]; }).join(" ") }));
      var end = pts[pts.length - 1], prev = pts[pts.length - 2];
      var ang = Math.atan2(end[1] - prev[1], end[0] - prev[0]);
      var a = function (d, w) { return [end[0] - d * Math.cos(ang) + w * Math.sin(ang), end[1] - d * Math.sin(ang) - w * Math.cos(ang)]; };
      g.appendChild(sv("path", { "class": "head", d: "M" + end + " L" + a(9, 4.5) + " L" + a(9, -4.5) + " Z" }));
      var say = whatOf(it.id ? it : { type: "relationship", source: r.source, columns: r.columns, target: r.target,
                                                       target_columns: r.target_columns, rule: r.rule }) + "; " + checkText(it) + (x.counts ? "; " + x.counts : "");
      g.setAttribute("role", "img"); g.setAttribute("aria-label", say); g.appendChild(sv("title", {}, say));    // read by a screen reader and on hover
      edgesG.appendChild(g);
      if (!x.g) return;
      var lb = ed.label, rect = x.g.firstChild;
      rect.setAttribute("x", lb.x); rect.setAttribute("y", lb.y); rect.setAttribute("width", lb.w); rect.setAttribute("height", lb.h);
      x.tx1.setAttribute("x", lb.x + lb.w / 2); x.tx1.setAttribute("y", lb.y + 12.5);
      if (x.tx2) { x.tx2.setAttribute("x", lb.x + lb.w / 2); x.tx2.setAttribute("y", lb.y + 25.5); }
    });
  }

  // ---------------------------------------------------------------- the rest of the card
  function findingsOf(rv) {
    var f = { tables: {} };
    (rv.items || []).forEach(function (it) {
      if (it.type === "key" && itemFinding(it)) f.tables[lower(it.table)] = 1;
    });
    (rv.open_questions || []).forEach(function (q) {
      var m = /^key:(.+)$/.exec(q.about || "") || /^([^.]+)\./.exec(q.about || "");
      if (m) f.tables[lower(m[1])] = 1;
    });
    return f;
  }

  function render(data) {
    var verdict = document.getElementById("verdict");
    mascotsQuiet();
    if (!isObj(data)) { verdict.textContent = "The card could not read the review's answer; it is in the text of the tool result."; return; }
    if (data.error) { verdict.textContent = readable(data.error) + (readable(data.hint) ? " " + data.hint : "");
      var errBox = document.getElementById("nextsteps"); errBox.textContent = ""; errBox.hidden = !renderNext(data, errBox); return; }   // n220
    var rv = data.review;
    if (!isObj(rv) || !isObj(rv.snapshot) || !rv.snapshot.tables) { verdict.textContent = "The answer holds no review file; it is in the text of the tool result."; return; }
    answer = data;
    verdict.textContent = readable(data.summary);

    var list = document.getElementById("attention-list"); list.textContent = "";
    var attention = (Array.isArray(data.attention) ? data.attention : []).filter(function (a) { return !!readable(a); });
    attention.forEach(function (a) { list.appendChild(el("li", a)); });
    document.getElementById("attention").hidden = !list.children.length;

    document.getElementById("er").hidden = false;
    drawDiagram(rv, findingsOf(rv));
    drawPictures(data, isObj(input) ? input : null);                 // n170: the map, as in the chat demo

    var box = document.getElementById("items"); box.textContent = "";
    (rv.items || []).forEach(function (it) {
      var row = el("div", null, "item" + (itemFinding(it) ? " finding" : ""));
      row.setAttribute("data-item", it.id);
      row.appendChild(el("p", whatOf(it), "what"));
      var c = it.check || {};
      row.appendChild(el("p", "review: " + it.review + (it.reason ? " (" + it.reason + ")" : "") + "; check: " +
                              (c.verdict ? c.status + ", " + c.verdict : checkText(it)),
                         (c.status === "failed" || c.status === "stale") ? "muted warn" : "muted"));
      var holds = holdsText(it);
      if (holds) row.appendChild(el("p", holds, c.status === "failed" ? "warn" : "ok"));
      row.appendChild(decideRow(it));
      box.appendChild(row);
    });
    document.getElementById("list").hidden = !box.children.length;
    // WB13 (#93): a big schema's column diagram and its list of every key and link are folded on the card: the small
    // map, what needs attention and the next step come first; each opens with a click
    var big = Object.keys(rv.snapshot.tables).length > 8;
    document.getElementById("er-fold").open = !big; document.getElementById("list-fold").open = !big;
    document.getElementById("list-sum").textContent = big ? "Show every key and link (" + box.children.length + ")" : "Every key and link";
    document.querySelector("#er-fold > summary").textContent = big ? "Show the column diagram" : "The column diagram";
    staged = {}; showStaged();
    var ns = document.getElementById("nextsteps"); ns.textContent = ""; ns.hidden = !renderNext(data, ns);   // n218

    var note = readable(data.note);
    document.getElementById("note").textContent = note;
    document.getElementById("next").hidden = !note;

    // n136: Onto says the counts, the Thinker the first line that needs attention, the Builder what to do next; every
    // sentence is a string of the answer and is on the card. Glad only when every item was checked and passed and
    // nothing needs attention.
    var all = rv.items || [];
    var passed = all.length > 0 && !attention.length &&
                 all.every(function (it) { return (it.check || {}).status === "passed"; });
    mascots({ onto: [readable(data.summary), passed ? "celebrate" : "point"],
              thinker: [attention[0] || "", "think"],
              builder: [note, passed ? "heart" : "explain"] }, passed);
  }

  // n218: Accept / Reject per key and link only mark the decision on the card; "Re-plan with my decisions" sends them
  // all in one review_plan call (previous: the file on screen), or, when the host does not run tools from the card,
  // the same request as a message in the chat. Nothing is written anywhere: review_plan creates nothing in Fabric.
  var staged = {};
  function holdsText(it) {
    var c = it.check || {}, r = c.result || {};
    if (it.type === "key" || (c.status !== "passed" && c.status !== "failed")) return "";
    return "This link holds in the rows: " + (Number(r.orphans) || 0) + " of " + (Number(r.rows_with_value) || 0) + " point at nothing.";
  }
  function showStaged() {
    var ids = Object.keys(staged), b = document.getElementById("replan"), t = document.getElementById("staged");
    b.disabled = !ids.length;
    b.textContent = "Re-plan with my decisions" + (ids.length ? " (" + ids.length + ")" : "");
    t.textContent = ids.length ? ids.map(function (k) { return staged[k] + ": " + k; }).join("; ")
                               : "Accept or reject keys and links above, then re-plan.";
  }
  function decideRow(it) {
    var wrap = el("div", null, "dec"); wrap.setAttribute("role", "group"); wrap.setAttribute("aria-label", "Decision for " + it.id);
    [["accepted", "Accept"], ["rejected", "Reject"]].forEach(function (d) {
      var b = el("button", d[1]); b.type = "button"; b.setAttribute("data-item", it.id); b.setAttribute("data-review", d[0]);
      b.setAttribute("aria-pressed", it.review === d[0] ? "true" : "false");
      b.addEventListener("click", function () {
        var on = staged[it.id] !== d[0];
        if (on && it.review !== d[0]) staged[it.id] = d[0]; else delete staged[it.id];
        wrap.querySelectorAll("button").forEach(function (x) {
          var want = staged[it.id] || it.review;
          x.setAttribute("aria-pressed", x.getAttribute("data-review") === want ? "true" : "false");
        });
        showStaged();
      });
      wrap.appendChild(b);
    });
    return wrap;
  }
  function replanSay(list) {
    // n227: plain words, no tool's name; the model has the review file of the last answer in the conversation
    return "Re-plan " + (input.schema || input.source || "the source") + " with my decisions: " +
      list.map(function (d) { return (d.review === "accepted" ? "accept " : "reject ") + d.item; }).join(", ") +
      ". Use the review file of the last review as previous.";
  }
  function replan() {
    var list = Object.keys(staged).map(function (k) { return { item: k, review: staged[k] }; });
    if (!list.length || !answer) return;
    var args = {};
    (ALLOWED[TOOL] || []).forEach(function (k) { if (input[k] != null) args[k] = input[k]; });
    args.previous = answer.review;
    args.decisions = list;
    var note = document.getElementById("call"), button = document.getElementById("replan");
    runOrSay(TOOL, args, replanSay(list), note, button, function (r) {   // n227: the progress state names the step, see below
      var parsed = answerOf(r);
      if (parsed && isObj(parsed.review)) {
        document.getElementById("call-result").hidden = true;
        render(parsed);
        note.hidden = false;
        note.textContent = "Planned again with " + list.length + (list.length === 1 ? " decision" : " decisions") + ". " + (readable(parsed.note) || "");
      } else {
        note.textContent = "The answer came without a review file.";
        var shown = document.getElementById("call-result"); shown.textContent = ""; shown.appendChild(resultView(TOOL, r)); shown.hidden = false;
      }
    });
  }
  document.getElementById("replan").addEventListener("click", replan);

  window.addEventListener("message", function (event) {
    if (event.source !== window.parent) return;
    var m = event.data;
    if (!m || m.jsonrpc !== "2.0") return;
    if (m.id != null && !m.method && pending[m.id]) {
      var p = pending[m.id]; delete pending[m.id];
      if (m.error) p.reject(m.error); else p.resolve(m.result);
      return;
    }
    if (m.method === "ui/notifications/tool-input") input = (m.params && m.params.arguments) || {};
    else if (m.method === "ui/notifications/tool-result") {
      render(answerOf(m.params));
    }
    else if (m.method === "ui/notifications/tool-cancelled") { document.getElementById("verdict").textContent = "The review was cancelled."; mascotsQuiet(); }
    else if (m.method === "ui/resource-teardown" && m.id != null) send({ jsonrpc: "2.0", id: m.id, result: {} });
    else if (m.method === "ping" && m.id != null) send({ jsonrpc: "2.0", id: m.id, result: {} });
  });

__SIZE_JS__
  var lastWidth = 0;
  function onResize() {
    var w = document.getElementById("diagram").clientWidth;
    if (answer && Math.abs(w - lastWidth) > 4) { lastWidth = w; drawDiagram(answer.review, findingsOf(answer.review)); }
  }
  request("ui/initialize", {
    appInfo: { name: "Krusgraph plan review", version: "1" },
    appCapabilities: { availableDisplayModes: ["inline"] },
    protocolVersion: "__PROTOCOL__"
  }).then(function (r) {
    hostStarted(r);
    notify("ui/notifications/initialized");
    watchSize(onResize);
  }, function () { document.getElementById("verdict").textContent = "The host did not start the card; the answer is in the text of the tool result."; });
})();
</script>
</body>
</html>
""".replace("__PALETTE__", card_map.PALETTE)
