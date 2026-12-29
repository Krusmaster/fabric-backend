"""MCP Apps, round ERCLEAN1: one quiet map (ER diagram) for every card and for the Model editor of the Fabric item.

The owner, 29 December 2026: "purple is not good-looking. can we have the ER diagram cleaner". So: a white ground, thin
grey right-angled lines, a table as a light box with a hairline, and colour only where something is wrong.

- A link that passed is a grey line with nothing on it. Its columns show when a person points at it, taps it or reaches it
  with the keyboard, and always in "The map as a list".
- A link that failed or needs a decision has a colour, a sign (\u2715 or !) and its label on the line, so its meaning does
  not rest on colour alone. A key that failed marks its table in the same way.
- A table without a key says "no key" in the quiet text; it is not an error.
- The legend is built from the states that are drawn and takes its colour and dash from the same CSS class as the line
  (`.st-*`), so the two cannot differ.

LAYOUT_JS is n138's erLayout (before: mcp_apps_review.py): tables in rows and columns, every line in the gaps between
them, so no line runs behind a table. SEARCH_JS moves tables between the cells while that gives fewer crossings, shorter
lines and a lower picture, for the width the card really has; the result is the same every time. DRAW_JS draws.
mcp_apps_pictures.py says what is drawn (the map, the ontology proposal, the data products).
"""
from __future__ import annotations

import re

# n138: the ER diagram's layout as a pure function (erLayout), placed into the card. tests/test_n138_card_polish.py
# checks its geometry in a browser for the shop and a 15-table fixture.
LAYOUT_JS = r"""
  // n138: the diagram's layout, pure (no DOM), so that it can be checked on its own. A layered grid: a table that
  // refers to nothing is on the top row, every other one row below the lowest table it refers to, so arrows point up.
  // Tables sit in fixed columns; between two columns, and left and right of them, is a corridor, and above and below
  // every row a channel. An edge leaves its table straight into the next channel, runs along a track of that channel
  // to a corridor, along a track of the corridor past the rows in between, and along a track of the target's channel
  // to the target: every part is in a channel or a corridor, where no table is, so no edge crosses a table. The label
  // sits on the edge's part in the target's channel, on a track of its own height; two labels on one track get
  // intervals that do not meet, so no label covers another or a table.
  // spec: { width, boxes: [{ h }], edges: [{ s, t, lw, lh }] } (s, t: indexes into boxes; lw 0: no label).
  // ERCLEAN1: spec.grid { cols, cell: [row * cols + col per box] } places the boxes instead of place(); whether
  // or not they fit (boxW says it). spec.maxW: the widest box. spec.spread: room that is left over goes between the columns.
  // Gives { width, height, cols, boxW, boxes: [{ x, y, w, h, row, col }], edges: [{ points, label }] }.
  function erLayout(spec) {
    var W = spec.width, N = spec.boxes.length, E = spec.edges;
    var MIN_W = 112, MAX_W = spec.maxW || 210, TRACK = 8, CPAD = 7, MIN_GAP = 22, MIN_EDGE = 10, CHPAD = 6, EMPTY_CH = 22;
    var i, j;
    var refs = [], nb = [];
    for (i = 0; i < N; i++) { refs.push([]); nb.push([]); }
    E.forEach(function (e) { if (e.s !== e.t) { refs[e.s].push(e.t); nb[e.s].push(e.t); nb[e.t].push(e.s); } });
    var level = []; for (i = 0; i < N; i++) level.push(0);
    for (var pass = 0; pass < N; pass++) {                 // the longest path upwards; a cycle stops at N - 1
      var moved = false;
      for (i = 0; i < N; i++) refs[i].forEach(function (t) {
        if (level[i] < level[t] + 1 && level[t] + 1 < N) { level[i] = level[t] + 1; moved = true; }
      });
      if (!moved) break;
    }
    var maxLevel = 0, perLevel = {};
    for (i = 0; i < N; i++) { maxLevel = Math.max(maxLevel, level[i]); perLevel[level[i]] = (perLevel[level[i]] || 0) + 1; }
    var widest = 1; Object.keys(perLevel).forEach(function (l) { widest = Math.max(widest, perLevel[l]); });

    function place(cols) {
      var rows = [];
      for (var l = 0; l <= maxLevel; l++) {
        var these = []; for (var b = 0; b < N; b++) if (level[b] === l) these.push(b);
        // a table with many references near the middle of its level; a level wider than the grid wraps
        these.sort(function (a, c) { return nb[c].length - nb[a].length || a - c; });
        for (var k = 0; k < these.length; k += cols) rows.push(these.slice(k, k + cols));
      }
      var row = [], col = [];
      rows.forEach(function (r, ri) {
        var off = Math.floor((cols - r.length) / 2);
        r.forEach(function (b, k) { row[b] = ri; col[b] = off + k; });
      });
      function sweep(order) {                              // each row towards the mean column of its neighbours
        order.forEach(function (ri) {
          var r = rows[ri], want = {};
          r.forEach(function (b) {
            var others = nb[b].filter(function (o) { return row[o] !== ri; });
            want[b] = others.length ? others.reduce(function (s, o) { return s + col[o]; }, 0) / others.length : col[b];
          });
          var sorted = r.slice().sort(function (a, c) { return want[a] - want[c] || col[a] - col[c] || a - c; });
          var prev = -1;
          sorted.forEach(function (b, k) {
            var slot = Math.max(prev + 1, Math.min(Math.round(want[b]), cols - (sorted.length - k)));
            col[b] = slot; prev = slot;
          });
        });
      }
      var down = rows.map(function (r, ri) { return ri; }), up = down.slice().reverse();
      for (var s = 0; s < 3; s++) { sweep(down); sweep(up); }
      return { rows: rows, row: row, col: col };
    }

    function gridOf(cols, cell) {                          // rows from the cells; an empty row is left out
      var rows = [], row = [], col = [];
      cell.map(function (c, b) { return [c, b]; }).sort(function (p, q) { return p[0] - q[0]; }).forEach(function (p) {
        var r = Math.floor(p[0] / cols), b = p[1];
        if (!rows.length || rows[rows.length - 1].r !== r) { rows.push([]); rows[rows.length - 1].r = r; }
        rows[rows.length - 1].push(b); row[b] = rows.length - 1; col[b] = p[0] % cols;
      });
      return { rows: rows, row: row, col: col };
    }

    function route(g, cols) {
      var load = []; for (var k = 0; k <= cols; k++) load.push(0);
      return E.map(function (e) {
        var sr = g.row[e.s], tr = g.row[e.t], sc = g.col[e.s], tc = g.col[e.t];
        var r = { e: e };
        if (sr > tr) { r.A = sr; r.B = tr + 1; r.sSide = "top"; r.tSide = "bottom"; }
        else if (sr < tr) { r.A = sr + 1; r.B = tr; r.sSide = "bottom"; r.tSide = "top"; }
        else { r.A = r.B = sr; r.sSide = r.tSide = "top"; }
        if (r.A !== r.B) {
          var cand = [];
          if (sc === tc) cand = [sc, sc + 1];
          else for (var c = Math.min(sc, tc) + 1; c <= Math.max(sc, tc); c++) cand.push(c);
          var mid = (sc + tc + 1) / 2;
          cand.sort(function (a, b) { return load[a] - load[b] || Math.abs(a - mid) - Math.abs(b - mid) || a - b; });
          r.corr = cand[0]; load[r.corr]++;
        }
        return r;
      });
    }

    function intervalTracks(items, lo, hi) {               // first fit by start: items on one track never meet
      var tracks = [];
      items.slice().sort(function (a, b) { return lo(a) - lo(b); }).forEach(function (it) {
        for (var k = 0; k < tracks.length; k++) {
          if (tracks[k].every(function (o) { return hi(o) < lo(it) || hi(it) < lo(o); })) { tracks[k].push(it); it.track = k; return; }
        }
        tracks.push([it]); it.track = tracks.length - 1;
      });
      return tracks;
    }

    // the tracks of one channel, top to bottom. A part whose end leaves the channel downwards under another part's room
    // goes below that part, one that leaves upwards above it, so its line does not cross the other's label (first for
    // the parts with a label, then for the rest where that makes no cycle); parts whose rooms meet get tracks of
    // their own.
    function channelTracks(list) {
      var n = list.length, after = [], k, m;
      for (k = 0; k < n; k++) after.push([]);
      function reaches(from, to) {
        var seen = {}, stack = [from];
        while (stack.length) { var x = stack.pop(); if (x === to) return true; if (seen[x]) continue; seen[x] = 1; after[x].forEach(function (y) { stack.push(y); }); }
        return false;
      }
      [true, false].forEach(function (labelled) {
        for (k = 0; k < n; k++) {
          if (!!list[k].label !== labelled) continue;
          for (m = 0; m < n; m++) {
            if (m === k) continue;
            list[m].ends.forEach(function (end) {
              if (end[0] < list[k].lo || end[0] > list[k].hi) return;
              var hi = end[1] === "down" ? k : m, lo = end[1] === "down" ? m : k;   // hi above lo
              if (after[hi].indexOf(lo) < 0 && !reaches(lo, hi)) after[hi].push(lo);
            });
          }
        }
      });
      var indeg = list.map(function () { return 0; });
      after.forEach(function (xs) { xs.forEach(function (y) { indeg[y]++; }); });
      var rank = [], done = [], tracks = [];
      for (var placed = 0; placed < n; placed++) {
        var pick = -1;
        for (k = 0; k < n; k++) if (!done[k] && indeg[k] === 0 && (pick < 0 || list[k].lo < list[pick].lo)) pick = k;
        done[pick] = true;
        var min = 0;
        for (k = 0; k < n; k++) if (done[k] && k !== pick && after[k].indexOf(pick) >= 0) min = Math.max(min, rank[k] + 1);
        for (var t = min; ; t++) {
          tracks[t] = tracks[t] || [];
          if (tracks[t].every(function (o) { return o.hi < list[pick].lo || list[pick].hi < o.lo; })) break;
        }
        rank[pick] = t; list[pick].track = t; tracks[t].push(list[pick]);
        after[pick].forEach(function (y) { indeg[y]--; });
      }
      return tracks.filter(function (t) { return t.length; }).map(function (t, i) { t.forEach(function (s) { s.track = i; }); return t; });
    }

    var cols, g, routes, cw, boxW;
    for (cols = spec.grid ? spec.grid.cols : Math.max(1, Math.min(spec.cols || widest, Math.floor((W + MIN_GAP) / (MIN_W + MIN_GAP)))); ; cols--) {
      g = spec.grid ? gridOf(cols, spec.grid.cell) : place(cols); routes = route(g, cols);
      cw = [];
      for (var k = 0; k <= cols; k++) {
        var inK = routes.filter(function (r) { return r.corr === k; });
        var n = intervalTracks(inK, function (r) { return Math.min(r.A, r.B); }, function (r) { return Math.max(r.A, r.B); }).length;
        inK.forEach(function (r) { r.ctrack = r.track; });
        cw.push(Math.max(k === 0 || k === cols ? MIN_EDGE : MIN_GAP, n ? n * TRACK + 2 * CPAD : 0));
        cw[k] = { w: cw[k], n: n };
      }
      boxW = Math.floor((W - cw.reduce(function (s, c) { return s + c.w; }, 0)) / cols);
      if (boxW >= MIN_W || cols === 1 || spec.grid) break;
    }
    boxW = Math.max(80, Math.min(MAX_W, boxW));
    var used = cw.reduce(function (s, c) { return s + c.w; }, 0) + cols * boxW;
    if (spec.spread && cols > 1 && W > used) {
      var more = Math.min(150, Math.floor((W - used) / (cols - 1)));
      for (k = 1; k < cols; k++) cw[k].w += more;
      used += more * (cols - 1);
    }
    var x0 = Math.max(0, Math.floor((W - used) / 2));
    var corrX = [], colX = [], x = x0;
    for (k = 0; k <= cols; k++) { corrX.push(x); x += cw[k].w; if (k < cols) { colX.push(x); x += boxW; } }
    function corrTrackX(k, t) { return corrX[k] + (cw[k].w - cw[k].n * TRACK) / 2 + TRACK * (t + 0.5); }
    function corrMid(k) { return corrX[k] + cw[k].w / 2; }

    var nRows = g.rows.length, boxes = [];
    for (i = 0; i < N; i++) boxes.push({ x: colX[g.col[i]], w: boxW, h: spec.boxes[i].h, row: g.row[i], col: g.col[i] });

    // ports: the ends on one side of a table, spread over it in the order of where each edge goes next
    var sides = {};
    routes.forEach(function (r, ri) {
      [["s", r.e.s, r.sSide, r.e.t], ["t", r.e.t, r.tSide, r.e.s]].forEach(function (p) {
        var key = p[1] + "|" + p[2];
        var toward = r.corr != null ? corrMid(r.corr) : boxes[p[3]].x + boxW / 2;
        (sides[key] = sides[key] || []).push({ r: r, end: p[0], toward: toward, ri: ri });
      });
    });
    Object.keys(sides).forEach(function (key) {
      var b = boxes[Number(key.split("|")[0])], list = sides[key];
      list.sort(function (a, c) { return a.toward - c.toward || (a.end === c.end ? a.ri - c.ri : (a.end === "s" ? -1 : 1)); });
      list.forEach(function (p, k) { p.r[p.end + "x"] = Math.round(b.x + b.w * (k + 1) / (list.length + 1)); });
    });

    // ERCLEAN1: a line between two boxes above each other, alone on its side of one of them, is one straight line
    routes.forEach(function (r) {
      if (r.A !== r.B || r.sSide === r.tSide || boxes[r.e.s].col !== boxes[r.e.t].col) return;
      if (sides[r.e.s + "|" + r.sSide].length === 1) r.sx = r.tx;
      else if (sides[r.e.t + "|" + r.tSide].length === 1) r.tx = r.sx;
    });

    // and an end from the table above never meets another line's end to the table below: two links would look like one
    var ends = [];
    routes.forEach(function (r) { ends.push({ r: r, k: "sx", ch: r.A, up: r.sSide === "bottom" }, { r: r, k: "tx", ch: r.B, up: r.tSide === "bottom" }); });
    ends.forEach(function (p) { ends.forEach(function (q) {
      if (!p.up || q.up || q.ch !== p.ch || q.r === p.r || Math.abs(p.r[p.k] - q.r[q.k]) > 6) return;
      var m = p.r.A === p.r.B && p.r.sx === p.r.tx ? q : p;
      m.r[m.k] += 9;
    }); });

    // channel tracks: each horizontal part, with room for its label where it has one
    // the label goes on the part in the target's channel, or, for an edge through a corridor, on the part in the
    // source's channel when that channel has fewer labels so far: a crowded channel would put lines under labels
    var segs = [], labelsIn = {};
    routes.forEach(function (r) { if (r.A === r.B && r.e.lw > 0) labelsIn[r.A] = (labelsIn[r.A] || 0) + 1; });
    routes.forEach(function (r) {
      var e = r.e;
      if (r.A === r.B) { segs.push({ r: r, ch: r.A, x1: r.sx, x2: r.tx, label: e.lw > 0, part: "B" }); return; }
      var cx = corrTrackX(r.corr, r.ctrack), onA = e.lw > 0 && (labelsIn[r.A] || 0) < (labelsIn[r.B] || 0);
      r.cx = cx;
      if (e.lw > 0) labelsIn[onA ? r.A : r.B] = (labelsIn[onA ? r.A : r.B] || 0) + 1;
      segs.push({ r: r, ch: r.A, x1: r.sx, x2: cx, label: onA, part: "A" });
      segs.push({ r: r, ch: r.B, x1: cx, x2: r.tx, label: e.lw > 0 && !onA, part: "B" });
    });
    segs.forEach(function (s) {
      // where each end of the part leaves the channel: "down" to the row (or corridor) below, "up" to the one above
      var r = s.r, sEnd = r.sSide === "top" ? "down" : "up", tEnd = r.tSide === "top" ? "down" : "up";
      if (r.A === r.B) s.ends = [[s.x1, sEnd], [s.x2, tEnd]];
      else if (s.part === "A") s.ends = [[s.x1, sEnd], [s.x2, r.B < r.A ? "up" : "down"]];
      else s.ends = [[s.x1, r.A > r.B ? "down" : "up"], [s.x2, tEnd]];
      var a = Math.min(s.x1, s.x2), b = Math.max(s.x1, s.x2);
      s.lo = a - 4; s.hi = b + 4; s.h = 9;
      if (s.label) {
        var lw = s.r.e.lw, lx = Math.max(2, Math.min(W - lw - 2, (a + b) / 2 - lw / 2));
        s.lx = lx; s.lo = Math.min(a, lx) - 5; s.hi = Math.max(b, lx + lw) + 5; s.h = s.r.e.lh + 8;
      }
    });
    var chans = [];
    for (var c = 0; c <= nRows; c++) {
      var inC = segs.filter(function (s) { return s.ch === c; });
      var tracks = channelTracks(inC);
      var hs = tracks.map(function (t) { return Math.max.apply(null, t.map(function (s) { return s.h; })); });
      var total = hs.reduce(function (s, h) { return s + h; }, 0);
      chans.push({ segs: inC, hs: hs, h: tracks.length ? total + 2 * CHPAD : (c === 0 || c === nRows ? 4 : EMPTY_CH) });
    }
    var rowH = g.rows.map(function (r) { return Math.max.apply(null, r.map(function (b) { return spec.boxes[b].h; })); });
    var y = 0, rowY = [];
    for (c = 0; c <= nRows; c++) {
      var ch = chans[c], acc = y + CHPAD;
      ch.y = y;
      ch.segs.forEach(function (s) {
        var before = 0; for (var t = 0; t < s.track; t++) before += ch.hs[t];
        s.y = Math.round(acc + before + ch.hs[s.track] / 2);
      });
      y += ch.h;
      if (c < nRows) { rowY.push(y); y += rowH[c]; }
    }
    boxes.forEach(function (b) { b.y = rowY[b.row]; });

    var edges = routes.map(function (r) {
      var sb = boxes[r.e.s], tb = boxes[r.e.t];
      var segA = segs.filter(function (s) { return s.r === r && s.part === "A"; })[0];
      var segB = segs.filter(function (s) { return s.r === r && s.part === "B"; })[0];
      var sy = r.sSide === "top" ? sb.y : sb.y + sb.h, ty = r.tSide === "top" ? tb.y : tb.y + tb.h;
      var pts = segA ? [[r.sx, sy], [r.sx, segA.y], [r.cx, segA.y], [r.cx, segB.y], [r.tx, segB.y], [r.tx, ty]]
                     : [[r.sx, sy], [r.sx, segB.y], [r.tx, segB.y], [r.tx, ty]];
      pts = pts.filter(function (p, k) { return k === 0 || p[0] !== pts[k - 1][0] || p[1] !== pts[k - 1][1]; });
      return { points: pts, seg: segA && segA.label ? segA : segB, label: null };
    });

    // labels: on the edge's part in the target's channel, slid along its own room to cover as few other lines as can be
    function cuts(rect, own) {
      var n = 0;
      edges.forEach(function (ed, k) {
        if (k === own) return;
        for (var m = 1; m < ed.points.length; m++) {
          var p = ed.points[m - 1], q = ed.points[m];
          var x1 = Math.min(p[0], q[0]), x2 = Math.max(p[0], q[0]), y1 = Math.min(p[1], q[1]), y2 = Math.max(p[1], q[1]);
          if (x1 <= rect.x + rect.w + 2 && x2 >= rect.x - 2 && y1 <= rect.y + rect.h + 2 && y2 >= rect.y - 2) n++;
        }
      });
      return n;
    }
    edges.forEach(function (ed, k) {
      var s = ed.seg, e = routes[k].e;
      if (!s.label) return;
      var lw = e.lw, lh = e.lh, a = Math.min(s.x1, s.x2), b = Math.max(s.x1, s.x2);
      var from = Math.max(s.lo + 5, a - lw + 6), to = Math.min(s.hi - 5 - lw, b - 6);
      var best = null;
      for (var lx = from; lx <= to + 0.01; lx += 3) {
        var rect = { x: Math.round(lx), y: s.y - lh / 2, w: lw, h: lh };
        var score = cuts(rect, k) * 1000 + Math.abs(lx - s.lx);
        if (!best || score < best.score) best = { rect: rect, score: score };
      }
      ed.label = best ? best.rect : { x: Math.round(s.lx), y: s.y - lh / 2, w: lw, h: lh };
    });
    edges.forEach(function (ed) { delete ed.seg; });
    return { width: W, height: y, cols: cols, boxW: boxW, boxes: boxes, edges: edges,
             cell: boxes.map(function (b) { return b.row * cols + b.col; }) };
  }
"""


SEARCH_JS = r"""
  // ERCLEAN1: how good a layout is (lower is better): lines that cross, lines that are long or turn, a line that points
  // down, the height, and a data product's rectangle that holds another table
  function kgScore(L, spec) {
    var v = [], h = [], cost = L.height * 0.7;
    L.edges.forEach(function (e, k) {
      var p = e.points;
      cost += (p.length - 2) * 5;
      for (var i = 1; i < p.length; i++) {
        var a = p[i - 1], b = p[i], up = a[0] === b[0], n = up ? 1 : 0;
        cost += (Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1])) * 0.3;
        (up ? v : h).push({ k: k, at: a[1 - n], lo: Math.min(a[n], b[n]), hi: Math.max(a[n], b[n]) });
      }
      var s = L.boxes[spec.edges[k].s].row, t = L.boxes[spec.edges[k].t].row;
      if (s <= t) cost += s < t ? 40 : 25;
    });
    v.forEach(function (a, i) { v.slice(i + 1).forEach(function (b) {              // two lines that would look like one
      if (a.k !== b.k && Math.abs(a.at - b.at) < 5 && a.lo < b.hi + 12 && b.lo < a.hi + 12) cost += 200;
    }); });
    L.edges.forEach(function (e, k) {                                              // a label on another line
      var r = e.label;
      if (r) [v, h].forEach(function (all, n) { all.forEach(function (a) {
        var p = n ? [r.y, r.h, r.x, r.w] : [r.x, r.w, r.y, r.h];
        if (a.k !== k && a.at > p[0] - 2 && a.at < p[0] + p[1] + 2 && a.lo < p[2] + p[3] && a.hi > p[2]) cost += 90;
      }); });
    });
    v.forEach(function (a) { h.forEach(function (b) {
      if (a.k !== b.k && a.at > b.lo && a.at < b.hi && b.at > a.lo && b.at < a.hi) cost += 70;
    }); });
    (spec.groups || []).forEach(function (g) { cost += kgStrangers(L, g).length * 400; });
    return cost;
  }
  function kgStrangers(L, g) {                     // the boxes in a group's rectangle that are not in the group
    var r = g.map(function (i) { return L.boxes[i].row; }), c = g.map(function (i) { return L.boxes[i].col; });
    var r0 = Math.min.apply(null, r), r1 = Math.max.apply(null, r), c0 = Math.min.apply(null, c), c1 = Math.max.apply(null, c);
    return L.boxes.filter(function (b, i) { return g.indexOf(i) < 0 && b.row >= r0 && b.row <= r1 && b.col >= c0 && b.col <= c1; });
  }
  function kgPlace(spec) {
    var best = null, tries = spec.boxes.length > 30 ? 0 : 900;
    function test(extra) {
      var L = erLayout(Object.assign({}, spec, extra));
      L.score = kgScore(L, spec) + (L.cols > 1 ? Math.max(0, 118 - L.boxW) * 60 : 0);
      return L;
    }
    function grid(cols, cell) { return test({ grid: { cols: cols, cell: cell } }); }
    var first = test({}), top = Math.max(first.cols, Math.min(spec.boxes.length, Math.floor(spec.width / 165)));
    for (var cols = top; cols >= Math.max(1, first.cols - 1); cols--) {
      var L = test({ cols: cols });
      if (L.cols !== cols) L = grid(cols, L.cell.map(function (c, k) { return k; }));     // the lines took the room: search from the plan's order
      for (var better = true; better && tries > 0;) {
        better = false;
        for (var i = 0; i < spec.boxes.length; i++) {
          var rows = L.boxes.reduce(function (m, b) { return Math.max(m, b.row); }, 0), r = L.boxes[i].row;
          for (var c = Math.max(0, r - 1) * cols; c < Math.min(rows + 1, r + 2) * cols && tries > 0; c++) {
            if (c === L.cell[i]) continue;
            var cell = L.cell.slice(), other = cell.indexOf(c);
            if (other >= 0) cell[other] = cell[i];
            cell[i] = c; tries--;
            var now = grid(cols, cell);
            if (now.score < L.score - 0.01) { L = now; better = true; }
          }
        }
      }
      // a column that ended up empty is taken out
      var used = L.boxes.map(function (b) { return b.col; }).filter(function (c, k, all) { return all.indexOf(c) === k; }).sort(function (a, b) { return a - b; });
      if (used.length < cols) L = grid(used.length, L.boxes.map(function (b) { return b.row * used.length + used.indexOf(b.col); }));
      if (!best || L.score < best.score) best = L;
      if (spec.boxes.length <= 30) tries = Math.max(tries, 300);
    }
    return best || first;
  }
"""


# kgDraw(box, spec) puts the picture in `box` and gives the figure. spec: { desc, kind, nodes: [{ t, label, sub, mark, cls }],
# edges: [{ id, s, t, cls, lines, say }], groups: [{ name, tables }] }. `lines` is the label on the line (none: a line
# that passed), `say` the sentence shown and read when a person reaches the line. Needs el().
DRAW_JS = r"""
  var KG_NS = "", KG_MEASURE = null;
  function kgWide(text, font) {
    if (!KG_MEASURE) KG_MEASURE = document.createElement("canvas").getContext("2d");
    if (!KG_MEASURE) return text.length * 7;       // no canvas (a test's document): about a letter's width
    KG_MEASURE.font = font + " " + (getComputedStyle(document.body).fontFamily || "sans-serif");
    return KG_MEASURE.measureText(text).width;
  }
  function kgCut(text, font, w) {
    if (kgWide(text, font) <= w) return text;
    while (text.length > 1 && kgWide(text + "\u2026", font) > w) text = text.slice(0, -1);
    return text + "\u2026";
  }
  function kgWrap(text, font, w) {                 // a long name on two lines, broken at _ . - or a space where it can be
    if (kgWide(text, font) <= w) return [text];
    var at = 0;
    for (var i = 1; i < text.length && kgWide(text.slice(0, i), font) <= w; i++) if (/[_.\s-]/.test(text[i - 1])) at = i;
    if (!at) at = Math.max(1, kgCut(text, font, w).length - 1);
    return [text.slice(0, at), kgCut(text.slice(at), font, w)];
  }
  function kgRound(p) {                            // right angles with a small round corner
    var d = "M" + p[0];
    for (var i = 1; i < p.length - 1; i++) {
      var a = p[i - 1], b = p[i], c = p[i + 1], la = Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]), lc = Math.abs(c[0] - b[0]) + Math.abs(c[1] - b[1]);
      var r = Math.min(6, la / 2, lc / 2);
      d += " L" + (b[0] + (a[0] - b[0]) * r / la) + "," + (b[1] + (a[1] - b[1]) * r / la) + " Q" + b + " " + (b[0] + (c[0] - b[0]) * r / lc) + "," + (b[1] + (c[1] - b[1]) * r / lc);
    }
    return d + " L" + p[p.length - 1];
  }
  function kgSv(tag, attrs, text, into) {
    // the SVG namespace, read from an inert document: the card's code names no address
    if (!KG_NS) KG_NS = new DOMParser().parseFromString("<svg>", "text/html").body.firstElementChild.namespaceURI;
    var e = document.createElementNS(KG_NS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    if (into) into.appendChild(e);
    return e;
  }
  var KG_NAME = "600 13px", KG_SUB = "400 11.5px", KG_LAB = "650 11.5px";
  function kgDraw(box, spec) {
    var fig = el("div", null, "kg-pic"), tip = el("div", null, "kg-tip"), at = {}, drawn = 0;
    tip.hidden = true; tip.setAttribute("aria-hidden", "true");         // the line's own name says the same
    spec.nodes.forEach(function (n, i) { at[n.t] = i; });
    var edges = spec.edges.filter(function (e) { return e.s in at && e.t in at; });
    box.appendChild(fig);
    function draw(width) {
      drawn = width;
      var before = Array.prototype.map.call(fig.querySelectorAll("[data-table], [data-id]"), function (x) { x.classList.remove("lit"); return x.getAttribute("class"); });
      var names = spec.nodes.map(function (n) { return [n.label]; });
      var req = { width: width, spread: true, maxW: 230, groups: (spec.groups || []).map(function (g) { return g.tables.map(function (t) { return at[t]; }).filter(function (i) { return i != null; }); }),
        boxes: spec.nodes.map(function (n) { return { h: n.sub ? 44 : 32 }; }),
        edges: edges.map(function (e) {
          var ls = e.shown = (e.lines || []).map(function (l) { return kgCut(l, KG_LAB, Math.min(200, width - 30)); });
          return { s: at[e.s], t: at[e.t], lh: ls.length * 14 + 3, lw: ls.length ? Math.ceil(Math.max.apply(null, ls.map(function (l) { return kgWide(l, KG_LAB); }))) + 12 : 0 };
        }) };
      var L = kgPlace(req);
      names = spec.nodes.map(function (n) { return kgWrap(n.label, KG_NAME, L.boxW - 22); });
      if (names.some(function (n) { return n.length > 1; })) {
        names.forEach(function (n, i) { req.boxes[i].h += (n.length - 1) * 15; });
        req.grid = { cols: L.cols, cell: L.cell };
        L = erLayout(req);
        names = spec.nodes.map(function (n) { return kgWrap(n.label, KG_NAME, L.boxW - 22); });
      }
      var svg = kgSv("svg", { "class": "kgc-svg " + spec.kind, width: L.width, height: L.height, viewBox: "0 0 " + L.width + " " + L.height, role: "group", "aria-label": spec.desc });
      (spec.groups || []).forEach(function (g, k) {
        var bs = req.groups[k].map(function (i) { return L.boxes[i]; });
        if (!bs.length || kgStrangers(L, req.groups[k]).length) return;      // then each table's own line names its product
        var x = Math.min.apply(null, bs.map(function (b) { return b.x; })) - 5, y = Math.min.apply(null, bs.map(function (b) { return b.y; })) - 5;
        kgSv("rect", { "class": "kgc-grp", x: x, y: y, rx: 10, width: Math.max.apply(null, bs.map(function (b) { return b.x + b.w; })) + 5 - x,
                       height: Math.max.apply(null, bs.map(function (b) { return b.y + b.h; })) + 5 - y }, null, svg);
      });
      edges.forEach(function (e, k) {
        var d = kgRound(L.edges[k].points);
        var g = kgSv("g", { "class": "kgc-e " + (e.cls || ""), "data-id": e.id, role: "img", "aria-label": e.say, tabindex: k ? -1 : 0 }, null, svg);
        kgSv("path", { "class": "hit", d: d }, null, g); kgSv("path", { "class": "line", d: d }, null, g);
        function show(on) {
          g.classList.toggle("lit", on);
          [e.s, e.t].forEach(function (t) { svg.querySelector('[data-table="' + kgCss(t) + '"]').classList.toggle("lit", on); });
          tip.hidden = !on;
          if (!on) return;
          tip.textContent = e.say;
          var p = L.edges[k].points, m = Math.floor(p.length / 2), x = (p[m - 1][0] + p[m][0]) / 2, y = (p[m - 1][1] + p[m][1]) / 2;
          tip.style.left = Math.max(0, Math.min(x - tip.offsetWidth / 2, L.width - tip.offsetWidth)) + "px";
          tip.style.top = (y + 10 + tip.offsetHeight > L.height ? Math.max(0, y - 10 - tip.offsetHeight) : y + 10) + "px";
        }
        g.addEventListener("mouseenter", function () { show(true); }); g.addEventListener("mouseleave", function () { if (document.activeElement !== g) show(false); });
        g.addEventListener("focus", function () { show(true); }); g.addEventListener("blur", function () { show(false); });
        g.addEventListener("click", function () { g.focus(); show(true); });
        g.addEventListener("keydown", function (ev) {                   // one stop for Tab; the arrows go from line to line
          var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key], all = svg.querySelectorAll(".kgc-e");
          if (ev.key === "Escape") show(false);
          if (!step) return;
          ev.preventDefault();
          var to = all[(k + step + all.length) % all.length];
          g.setAttribute("tabindex", "-1"); to.setAttribute("tabindex", "0"); to.focus();
        });
      });
      spec.nodes.forEach(function (n, i) {
        var b = L.boxes[i], bad = n.mark ? n.mark + " " : "";
        var g = kgSv("g", { "class": "kgc-n" + (n.key === false ? " nokey" : "") + (n.cls ? " " + n.cls : ""), "data-table": n.t, "aria-hidden": "true" }, null, svg);
        kgSv("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 6 }, null, g);
        names[i].forEach(function (line, j) { kgSv("text", { x: b.x + 11, y: b.y + 18 + j * 15 + (n.sub ? 0 : 3) }, line, g); });
        if (n.sub) {
          var y = b.y + 33 + (names[i].length - 1) * 15, x = b.x + 11;
          if (n.key && !bad) {                     // a small key in the text's own grey
            kgSv("path", { "class": "kgc-key", d: "M" + (x + 5) + " " + (y - 4) + "h6m-2 0v2.6M" + x + " " + (y - 4) + "a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0 -5 0" }, null, g);
            x += 16;
          }
          kgSv("text", { "class": "kgc-sub" + (n.key === false ? " kgc-nk" : ""), x: x, y: y }, kgCut(bad + n.sub, KG_SUB, b.x + b.w - 8 - x), g);
        }
        kgSv("title", {}, n.label + (n.sub ? ": " + bad + n.sub : ""), g);
      });
      edges.forEach(function (e, k) {
        var r = L.edges[k].label;
        if (!r || !e.shown.length) return;
        var g = kgSv("g", { "class": "kgc-lab " + (e.cls || ""), "data-id": e.id, "aria-hidden": "true" }, null, svg);
        kgSv("rect", { x: r.x, y: r.y, width: r.w, height: r.h }, null, g);
        e.shown.forEach(function (line, j) { kgSv("text", { x: r.x + r.w / 2, y: r.y + 12.5 + j * 14, "text-anchor": "middle", "class": j ? "" : "r" }, line, g); });
      });
      fig.textContent = ""; fig.appendChild(svg); fig.appendChild(tip); tip.hidden = true;
      Array.prototype.forEach.call(fig.querySelectorAll("[data-table], [data-id]"), function (x, i) { if (before[i]) x.setAttribute("class", before[i]); });
    }
    draw(Math.floor(fig.clientWidth) || 640);
    if (window.ResizeObserver) new ResizeObserver(function () {
      var w = Math.floor(fig.clientWidth);
      if (w && Math.abs(w - drawn) > 4) draw(w);
    }).observe(fig);
    return fig;
  }
  function kgCss(s) { return String(s).replace(/["\\]/g, "\\$&"); }
"""

# One class per state, for the line, its label and its place in the legend: --c the colour, --d the dash, --w the width.
CSS = """
.kg-pic { position: relative; width: 100%; min-width: 0 }
.kg-pic svg { display: block; max-width: 100%; height: auto; font-family: var(--kg-font) }
.kgc-n rect { fill: var(--kg-bg); stroke: var(--kg-pic-box); stroke-width: 1 }
.kgc-n text { fill: var(--kg-ink); font-size: 13px; font-weight: 600 }
.kgc-n .kgc-sub { fill: var(--kg-muted); font-size: 11.5px; font-weight: 400 }
.kgc-key { fill: none; stroke: var(--kg-muted); stroke-width: 1.2 }
.kgc-n.bad rect { stroke: var(--kg-bad); stroke-width: 1.6 } .kgc-n.bad .kgc-sub { fill: var(--kg-bad); font-weight: 650 }
.kgc-n.ask rect { stroke: var(--kg-warn); stroke-width: 1.6 } .kgc-n.ask .kgc-sub { fill: var(--kg-warn); font-weight: 650 }
.kgc-n.rejected rect { stroke-dasharray: 6 4 }
.kgc-e { outline: none; cursor: pointer }
.kgc-e path { fill: none; stroke: var(--c, var(--kg-pic-edge)); stroke-width: var(--w, 1.2); stroke-dasharray: var(--d, none) }
.kgc-e .hit { stroke: transparent; stroke-width: 16; stroke-dasharray: none; pointer-events: stroke }
.st-failed { --c: var(--kg-bad); --w: 2 }
.st-warning, .st-stale, .rv-open { --c: var(--kg-warn); --w: 2 }
.st-not_checked, .st-empty, .st-not_counted { --d: 2 4; --w: 1.6 }
.kgc-e.rejected, .kgc-e.off { --d: 7 4 }
.kgc-e.iface { --c: var(--kg-ink); --w: 1.8 }
.kgc-grp { fill: var(--kg-card) }
.kgc-lab { pointer-events: none }
.kgc-lab rect { fill: var(--kg-bg) }
.kgc-lab text { fill: var(--kg-ink); font-size: 11.5px }
.kgc-lab text.r { fill: var(--c, var(--kg-muted)); font-weight: 650 }
.kgc-n.lit rect { stroke: var(--kg-ink) } .kgc-e.lit .line { stroke: var(--c, var(--kg-ink)); stroke-width: 2.4 }
.kgc-e:focus-visible .line { stroke-width: 3.4 }
.kg-tip { position: absolute; z-index: 1; width: max-content; max-width: min(280px, 100%); pointer-events: none; background: var(--kg-bg); color: var(--kg-ink);
  border: 1px solid var(--kg-pic-edge); border-radius: 6px; padding: 4px 8px; font-size: 12.5px; line-height: 1.35; overflow-wrap: anywhere }
.kg-legend { display: flex; flex-wrap: wrap; gap: 4px 14px }
.kg-legend .lg { display: inline-flex; align-items: center; gap: 6px }
.kg-legend svg { width: 20px; height: 6px } .kg-legend path { stroke: var(--c, var(--kg-pic-edge)); stroke-width: var(--w, 1.2); stroke-dasharray: var(--d, none) }
.kg-legend .rejected { --d: 7 4 }
"""

# The colours of every card: the site's green, coral and mustard inks for a meaning, and greys without a tint for the
# rest. A host's own style variables still win where it sends them; the map's greys and reds do not depend on them.
PALETTE = """  --kg-bg: var(--color-background-primary, light-dark(#ffffff, #1b1b1f));
  --kg-card: var(--color-background-secondary, light-dark(#f7f7f6, #252527));
  --kg-ink: var(--color-text-primary, light-dark(#1b1b1f, #f3f3f2));
  --kg-muted: var(--color-text-secondary, light-dark(#57575c, #b8b8ba));
  --kg-line: var(--color-border-primary, light-dark(#dededc, #3d3d40));
  --kg-ok: var(--color-text-success, light-dark(#3f6a46, #bfdcc3));
  --kg-warn: var(--color-text-warning, light-dark(#7f5404, #f5d597));
"""
TOKENS = """
:root {
  --kg-bad: var(--color-text-danger, light-dark(#b23a24, #ffb2a2));
  --kg-pic-edge: light-dark(#85858a, #87878c);
  --kg-pic-box: light-dark(#c9c9c8, #55555a);
}
"""


def lean(js: str) -> str:
    """The script without its comment lines and indentation: the cards have a size limit, and this part is in all of them."""
    return "\n".join(x.strip() for x in js.splitlines() if x.strip() and not re.match(r"\s*//", x)) + "\n"


def js() -> str:
    return LAYOUT_JS + SEARCH_JS + DRAW_JS
