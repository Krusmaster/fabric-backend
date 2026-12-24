/* Krusgraph site behaviours: navigation, the graph renderer and per-page wiring. No external resources (YT1: the home
   page's YouTube player is inserted only when the visitor presses play). */
(function () {
  'use strict';
  var M = window.Mascots;

  /* ------------------------------------------------------------------ CL1: the page says when its start-up is done
     html[data-ready] is set once this script has run, each /demo/plan.json its graphs start from has been drawn or has
     failed, and a chat that was open on the previous page is back (or could not come back). The browser tests wait for
     it (tests/page_ready.js) instead of a quiet network: the film and /check's engine, fetched ahead, can keep a request
     open for longer than a test should wait, and say nothing about whether the page is drawn. */
  var starting = 1;
  var started = function () { if (--starting === 0) document.documentElement.dataset.ready = '1'; };

  /* ------------------------------------------------------------------ the guided demo's old anchors on the start page */
  // The guided demo moved from the start page to /demo (round n17). Links into it there (#guide from the old "Try the
  // guided demo" button, #demo, a step's heading, the graph) go on to the same anchor on /demo. Without JavaScript, #demo
  // and #guide land on the start page's way in to the demo, which links to /demo.
  if (document.querySelector('[data-page=home]') && /^#(demo|demo-h|guide|guide-h[1-4]|home-graph|home-why|rel-list-h)$/.test(location.hash)) {
    location.replace('/check?example=sample&guide=1');      // n55: the guided demo is on /check now
    return;
  }

  /* ------------------------------------------------------------------ n55: light or dark theme */
  // The first visit follows the system; a click switches and the choice is kept in this browser (restored by the inline
  // script in <head> before the stylesheet loads). The map, the mascots and the charts take their colours from CSS.
  var themeBtn = document.querySelector('[data-theme-toggle]');
  if (themeBtn) {
    var root = document.documentElement, sys = window.matchMedia('(prefers-color-scheme: dark)');
    var current = function () { return root.dataset.theme || (sys.matches ? 'dark' : 'light'); };
    var showTheme = function () {
      var dark = current() === 'dark';
      themeBtn.setAttribute('aria-pressed', dark ? 'true' : 'false');
      themeBtn.setAttribute('aria-label', 'Dark theme');
      themeBtn.title = dark ? 'Dark theme is on: switch to light' : 'Light theme is on: switch to dark';
      document.querySelectorAll('meta[name=theme-color]').forEach(function (m) { m.content = dark ? '#1F1B19' : '#FBF8F5'; });
    };
    themeBtn.addEventListener('click', function () {
      var next = current() === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next;
      try { localStorage.setItem('theme', next); } catch (e) { /* the choice lasts for this page only */ }
      showTheme();
    });
    if (sys.addEventListener) sys.addEventListener('change', function () { if (!root.dataset.theme) showTheme(); });
    showTheme();
  }

  /* ------------------------------------------------------------------ nav */
  var toggle = document.querySelector('.nav-toggle'), nav = document.getElementById('site-nav');
  if (toggle && nav) {
    var setNav = function (open) { nav.classList.toggle('open', open); document.body.classList.toggle('nav-open', open); toggle.setAttribute('aria-expanded', open ? 'true' : 'false'); };
    toggle.addEventListener('click', function () { setNav(!nav.classList.contains('open')); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && nav.classList.contains('open')) { setNav(false); toggle.focus(); } });
    nav.addEventListener('click', function (e) { if (e.target.closest && e.target.closest('a')) setNav(false); });   // n148: a link, in-page too, closes the menu
    document.addEventListener('click', function (e) { if (nav.classList.contains('open') && !nav.contains(e.target) && !toggle.contains(e.target)) setNav(false); });
  }
  // <details data-open-wide>: open by default where there is room (the permissions table on /start)
  if (window.matchMedia('(min-width: 720px)').matches) document.querySelectorAll('details[data-open-wide]').forEach(function (d) { d.open = true; });

  /* ------------------------------------------------------------------ graph */
  /* Tables are cards (coloured table icon, key fields marked with a key icon); connections are soft bezier wires in the
     source table's colour with a dot at each end, the rule on a chip mid-curve and the cardinality as text.
     Wide: left to right along customers → orders → order_items → products → categories, with audit_log and addresses on
     a second row under customers. Narrow: one column of full-width cards in chain order; wires between cards that are not
     neighbours run in lanes beside the cards (the longest on the left, the rest nested on the right, so none cross). */
  var CHAIN = ['customers', 'orders', 'order_items', 'products', 'categories'];
  var ROW2 = [['audit_log', 0], ['addresses', 1]];
  var STACK = ['customers', 'orders', 'order_items', 'products', 'categories', 'addresses', 'audit_log'];
  var PAINT_ORDER = ['customers', 'orders', 'order_items', 'products', 'categories', 'addresses', 'audit_log'];
  var COLORS = ['coral', 'sage', 'lav', 'mustard'];
  var CW = 200, GX = 86, GY = 100, NARROW_AT = 700;
  var NS = 'http://www.w3.org/2000/svg';
  var ICON_TABLE = '<svg class="g-ico" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><rect x="1.5" y="2.5" width="13" height="11" rx="2.6" fill="currentColor" fill-opacity=".22" stroke="currentColor" stroke-width="1.5"/><path d="M1.5 6.5h13M6.2 6.5v7" stroke="currentColor" stroke-width="1.5"/></svg>';
  var ICON_KEY = '<svg class="g-key" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><circle cx="5" cy="8" r="3" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M8 8h6.2M12.2 8v2.6M14.2 8v2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>';
  function el(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function colorOf(name, i) { var k = PAINT_ORDER.indexOf(name); return COLORS[(k >= 0 ? k : i) % COLORS.length]; }
  function keyText(t) { return !t.key.length ? 'no key' : t.key.length > 1 ? 'composite key' : 'key'; }
  function keyTip(t, rules) { var code = t.key.length ? t.key_rule : 'K3'; return 'Rule ' + code + (rules && rules[code] ? ': ' + rules[code].replace(/`/g, '') : ''); }

  function Graph(container, data, opts) {
    opts = opts || {};
    var self = this;
    this.container = container; this.data = data; this.opts = opts;
    this.handlers = {}; this.selected = null; this.accepted = {}; this.zoom = null;
    container.classList.add('graph');
    container.setAttribute('role', 'group');
    container.setAttribute('aria-label', opts.label || 'Data graph: tables and the connections between them');
    var sizer = this.sizer = document.createElement('div'); sizer.className = 'g-sizer';
    var scene = this.scene = document.createElement('div'); scene.className = 'g-scene';
    var svg = this.svg = el('svg', { 'class': 'g-edges', 'aria-hidden': 'false' });
    sizer.appendChild(scene); container.appendChild(sizer);
    this.nodes = {};
    var tables = opts.tables ? data.tables.filter(function (t) { return opts.tables.indexOf(t.name) >= 0; }) : data.tables;
    var maxFields = opts.maxFields || 5;
    tables.forEach(function (t, i) {
      var color = colorOf(t.name, i);
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'g-node c-' + color + (t.key.length ? '' : ' keyless'); b.setAttribute('data-table', t.name);
      // A11Y1: named by its content, the visible table name first, then the key and rule as hidden text (WCAG 2.5.3,
      // label in name: an aria-label replaced the visible column list that a voice-control user reads off the card)
      var cols = t.columns.slice(0, maxFields);
      b.innerHTML = '<span class="g-node-head">' + ICON_TABLE + '<span class="g-node-name">' + esc(t.name) + '</span>' +
        '<span class="visually-hidden">, ' + esc(t.key.length ? keyText(t) + ' ' + t.key.join(' + ') + ', rule ' + t.key_rule : 'no key, rule K3') +
        ', ' + t.columns.length + ' fields</span></span>' +
        '<span class="g-node-cols" aria-hidden="true">' + cols.map(function (c) {
          return '<span class="g-col' + (c.key ? ' key' : '') + (c.linked && !c.key ? ' linked' : '') + '">' + (c.key ? ICON_KEY : '<i class="g-pad"></i>') +
            '<span class="n">' + esc(c.name) + '</span><span class="t">' + esc(c.type) + '</span></span>';
        }).join('') + (t.columns.length > cols.length ? '<span class="g-col more">+' + (t.columns.length - cols.length) + ' more</span>' : '') + '</span>' +
        (t.key.length ? '' : '<span class="g-node-foot" title="' + esc(keyTip(t, data.rules)) + '">no key · query only</span>');
      scene.appendChild(b);
      self.nodes[t.name] = { el: b, table: t, i: i, color: color };
      b.addEventListener('mouseenter', function () { self.highlightTable(t.name); });
      b.addEventListener('mouseleave', function () { self.rehighlight(); });
      b.addEventListener('focus', function () { self.highlightTable(t.name); self.emit('focus', { type: 'table', table: t, el: b }); });
      b.addEventListener('blur', function () { self.rehighlight(); });
      b.addEventListener('click', function () { self.select({ type: 'table', table: t, el: b }); });
    });
    scene.appendChild(svg);                                   // after the cards: tables come first in tab order (z-index keeps wires under cards)
    this.edges = [];
    data.relationships.forEach(function (r) { if (self.nodes[r.source] && self.nodes[r.target]) self.edges.push({ rel: r, kind: 'rel' }); });
    (opts.suggest || []).forEach(function (s) { if (self.nodes[s.source] && self.nodes[s.target]) self.edges.push({ rel: s, kind: 'suggested' }); });
    this.edges.forEach(function (e) { self.makeEdge(e); });
    this.mascotEls = (opts.mascots || []).map(function (m) {
      var d = document.createElement('div'); d.className = 'g-mascot'; d.setAttribute('aria-hidden', 'true'); d.setAttribute('data-on', m.edge);
      if (m.near) d.setAttribute('data-near', m.near);
      if (m.near) d.style.setProperty('--gaze-x', '-1.4px');
      d.innerHTML = M.svg(m.kind, { pose: m.pose || 'rest', idle: m.idle, label: '' }); scene.appendChild(d); d.kind = m.kind; return d;
    });
    container.addEventListener('keydown', function (e) { if (e.key === 'Escape') { self.clearSelection(); } });
    this.layout();
    var lastW = container.clientWidth;
    var relayout = function () { if (container.clientWidth !== lastW) { lastW = container.clientWidth; self.layout(); } };
    if (window.ResizeObserver) new ResizeObserver(relayout).observe(container); else window.addEventListener('resize', relayout);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { self.layout(); });
  }
  Graph.prototype.on = function (ev, fn) { (this.handlers[ev] = this.handlers[ev] || []).push(fn); return this; };
  Graph.prototype.emit = function (ev, arg) { (this.handlers[ev] || []).forEach(function (f) { f(arg); }); };
  Graph.prototype.edgeId = function (r) { return r.source + '.' + r.source_cols.join('+') + '>' + r.target; };
  Graph.prototype.edgeLabel = function (e) {
    var r = e.rel, from = r.source + '.' + r.source_cols.join(', '), to = r.target + '.' + r.target_cols.join(', ');
    if (e.kind === 'suggested') return this.accepted[e.id] ? 'Accepted in this demo: ' + from + ' to ' + to + (r.check ? '. ' + r.check : ', not checked.')
                                                            : 'Needs your decision: ' + from + ' to ' + to + ', suggested by suggest_relationships, not linked by a naming rule.';
    return from + ' points at ' + to + ', rule ' + r.rule + ', many ' + r.source + ' to one ' + r.target;
  };
  Graph.prototype.makeEdge = function (e) {
    var self = this, r = e.rel, id = this.edgeId(r);
    var src = this.nodes[r.source];
    var g = el('g', { 'class': 'g-edge c-' + src.color + ' rule-' + r.rule + (e.kind === 'suggested' ? ' suggested' : ''), tabindex: '0', role: 'button', 'data-id': id });
    e.id = id; e.el = g;
    e.hit = el('path', { 'class': 'hit' }); e.wire = el('path', { 'class': 'wire' });
    e.dotA = el('circle', { 'class': 'dot', r: 3.6 }); e.dotB = el('circle', { 'class': 'dot', r: 3.6 });
    e.card = el('text', { 'class': 'card-n', 'text-anchor': 'middle' });
    e.tag = el('g', { 'class': 'tag' }); e.tagRect = el('rect', { height: 20, rx: 10 }); e.tagText = el('text', { 'text-anchor': 'middle' });
    e.tag.appendChild(e.tagRect); e.tag.appendChild(e.tagText);
    // A11Y1: a space between the ends and the rule chip (not drawn in SVG), so the shown words read apart, as in the name
    [e.hit, e.wire, e.dotA, e.dotB, e.card, document.createTextNode(' '), e.tag].forEach(function (x) { g.appendChild(x); });
    this.setTag(e); this.nameEdge(e);
    this.svg.appendChild(g);
    g.addEventListener('mouseenter', function () { self.highlightEdge(e); });
    g.addEventListener('mouseleave', function () { self.rehighlight(); });
    g.addEventListener('focus', function () { self.highlightEdge(e); self.emit('focus', { type: 'edge', edge: e, el: g }); });
    g.addEventListener('blur', function () { self.rehighlight(); });
    g.addEventListener('click', function () { self.select({ type: 'edge', edge: e, el: g }); });
    g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); self.select({ type: 'edge', edge: e, el: g }); } });
  };
  // A11Y1: an edge's name starts with the text it shows (its ends, such as "many — 1", and its rule chip), then the
  // sentence, so the visible label is part of the name (WCAG 2.5.3); route() renames it, since layout and Accept change that text
  Graph.prototype.nameEdge = function (e) {
    var shown = [e.card.textContent, e.tagText.textContent].filter(Boolean).join(' ');
    e.el.setAttribute('aria-label', (shown ? shown + ': ' : '') + this.edgeLabel(e));
  };
  Graph.prototype.setTag = function (e) {
    var t = e.kind === 'suggested' ? (this.accepted[e.id] ? 'Accepted in this demo' : this.opts.autoLayout ? 'suggested' : 'Needs review') : e.rel.rule;
    e.tagText.textContent = t; e.tagW = Math.round(t.length * (e.kind === 'suggested' ? 6.6 : 7.4) + 18);
    e.tagRect.setAttribute('width', e.tagW); e.tagRect.setAttribute('x', -e.tagW / 2); e.tagRect.setAttribute('y', -10);
    e.tagText.setAttribute('y', 4);
  };
  Graph.prototype.size_ = function (name) { var n = this.nodes[name]; return { w: n.el.offsetWidth || CW, h: n.el.offsetHeight || 120 }; };
  Graph.prototype.rect = function (name) { var n = this.nodes[name]; return { x: n.x, y: n.y, w: n.w, h: n.h }; };
  /* Any schema (the local demo): rows by depth. Tables nothing points from sit on the first row, a table goes one row
     below the tables it points at, tables with no connection at all go last; within a row, by the average position of
     the neighbours above (fewer crossings); rows wider than the view wrap. */
  Graph.prototype.autoRows = function (perRow) {
    var self = this, names = Object.keys(this.nodes), outs = {}, level = {}, deg = {};
    names.forEach(function (n) { outs[n] = []; deg[n] = 0; });
    this.edges.forEach(function (e) { if (e.kind === 'rel') { outs[e.rel.source].push(e.rel.target); deg[e.rel.source]++; deg[e.rel.target]++; } });
    function lv(n, seen) {
      if (level[n] !== undefined) return level[n];
      if (seen[n]) return 0;
      seen[n] = true; var m = 0;
      outs[n].forEach(function (t) { if (t !== n) m = Math.max(m, lv(t, seen) + 1); });
      level[n] = m; return m;
    }
    names.forEach(function (n) { lv(n, {}); });
    var maxL = 0; names.forEach(function (n) { maxL = Math.max(maxL, level[n]); });
    names.forEach(function (n) { if (!deg[n]) level[n] = maxL + 1; });
    var rows = []; names.forEach(function (n) { (rows[level[n]] = rows[level[n]] || []).push(n); });
    rows = rows.filter(Boolean);
    var pos = {};
    rows.forEach(function (row, i) {
      if (i === 0) row.sort(function (a, b) { return deg[b] - deg[a] || a.localeCompare(b); });
      else {
        var bary = function (n) { var ps = outs[n].filter(function (t) { return pos[t] !== undefined; }).map(function (t) { return pos[t]; }); return ps.length ? ps.reduce(function (x, y) { return x + y; }, 0) / ps.length : 1e6; };
        row.sort(function (a, b) { return bary(a) - bary(b) || deg[b] - deg[a] || a.localeCompare(b); });
      }
      row.forEach(function (n, j) { pos[n] = j; });
    });
    if (!perRow) return rows;
    var wrapped = []; rows.forEach(function (r) { for (var k = 0; k < r.length; k += perRow) wrapped.push(r.slice(k, k + perRow)); });
    return wrapped;
  };
  Graph.prototype.layout = function () {
    var self = this, cw = this.container.clientWidth || 800, names = Object.keys(this.nodes);
    var narrow = this.narrow = cw < NARROW_AT;
    this.container.classList.toggle('narrow', narrow);
    var onWire = this.mascotEls.some(function (d) { return !d.getAttribute('data-near'); });   // a mascot sitting on a top-row chip needs headroom
    var top = this.mascotEls.length && (narrow || onWire) ? (narrow ? 76 : 64) : 22, maxX = 0, maxY = 0;
    var auto = this.opts.autoLayout;
    if (narrow) {
      var order = auto ? [].concat.apply([], this.autoRows()) : STACK.filter(function (n) { return self.nodes[n]; }).concat(names.filter(function (n) { return STACK.indexOf(n) < 0; }));
      var span = function (e) { return Math.abs(order.indexOf(e.rel.source) - order.indexOf(e.rel.target)); };
      var lanes = this.edges.filter(function (e) { return span(e) > 1; }).sort(function (a, b) { return span(b) - span(a); });
      var right = lanes.length > 1 ? lanes.slice(1) : lanes, left = lanes.length > 1 ? [lanes[0]] : [];
      this.edges.forEach(function (e) { e.laneSide = null; });
      left.forEach(function (e) { e.laneSide = 'l'; e.depth = 0; });
      right.forEach(function (e, i) { e.laneSide = 'r'; e.depth = right.length - 1 - i; });   // longest = outermost
      var LW = 26, leftW = left.length ? 30 : 0, rightW = right.length ? 8 + LW * right.length : 0;
      this.lane = { l: leftW, r: rightW };
      var w = Math.min(cw - 24 - leftW - rightW, 420), y = top;
      order.forEach(function (n, i) {
        var node = self.nodes[n]; node.el.style.width = w + 'px'; node.el.style.minHeight = '';
        var s = self.size_(n); node.x = 12 + leftW; node.y = y; node.w = w; node.h = s.h; node.slot = i;
        y += s.h + 68;
      });
    } else if (auto) {
      var y0 = top, perRow = Math.max(2, Math.floor((cw - 32 + GX) / (CW + GX)));
      this.autoRows(perRow).forEach(function (row, ri) {
        var rh = 0;
        row.forEach(function (n, j) {
          var node = self.nodes[n]; node.el.style.width = CW + 'px'; node.el.style.minHeight = ''; var s = self.size_(n);
          node.x = 16 + j * (CW + GX); node.y = y0; node.w = CW; node.h = s.h; node.row = ri + 1; node.slot = j; rh = Math.max(rh, s.h);
        });
        row.forEach(function (n) { self.nodes[n].el.style.minHeight = rh + 'px'; self.nodes[n].h = rh; });
        y0 += rh + GY;
      });
    } else {
      var col = 0, rowH = 0;
      var row1 = CHAIN.filter(function (n) { return self.nodes[n]; }).concat(names.filter(function (n) { return CHAIN.indexOf(n) < 0 && !ROW2.some(function (r) { return r[0] === n; }); }));
      row1.forEach(function (n) {
        var node = self.nodes[n]; node.el.style.width = CW + 'px'; node.el.style.minHeight = ''; var s = self.size_(n);
        node.x = 16 + col * (CW + GX); node.y = top; node.w = CW; node.h = s.h; node.row = 1; node.slot = col++; rowH = Math.max(rowH, s.h);
      });
      row1.forEach(function (n) { self.nodes[n].el.style.minHeight = rowH + 'px'; self.nodes[n].h = rowH; });
      ROW2.forEach(function (p) {
        var node = self.nodes[p[0]]; if (!node) return;
        node.el.style.width = CW + 'px'; var s = self.size_(p[0]);
        node.x = 16 + p[1] * (CW + GX); node.y = top + rowH + GY; node.w = CW; node.h = s.h; node.row = 2;
      });
    }
    names.forEach(function (n) {
      var node = self.nodes[n]; node.el.style.left = node.x + 'px'; node.el.style.top = node.y + 'px';
      maxX = Math.max(maxX, node.x + node.w); maxY = Math.max(maxY, node.y + node.h);
    });
    this.size = { w: maxX + (narrow ? 12 + this.lane.r : 16), h: maxY + 18 + (narrow ? (this.opts.padBottom || 0) : 0) };
    this.scene.style.width = this.size.w + 'px'; this.scene.style.height = this.size.h + 'px';
    this.svg.setAttribute('width', this.size.w); this.svg.setAttribute('height', this.size.h);
    this.ports();
    this.edges.forEach(function (e) { self.route(e); });
    var floor = 0; names.forEach(function (n) { if (self.nodes[n].row === 2) floor = Math.max(floor, self.nodes[n].y + self.nodes[n].h); });
    this.mascotEls.forEach(function (d, i) {
      var e = self.edges.filter(function (x) { return x.id === d.getAttribute('data-on'); })[0], near = self.nodes[d.getAttribute('data-near')];
      if (!e && !near) { d.style.display = 'none'; return; }
      d.style.display = '';
      if (!narrow && near && floor) { // stands on the floor of the empty corner, under its table
        var sf = 104; d.style.width = d.style.height = sf + 'px';
        d.style.left = (near.x + near.w / 2 - sf / 2) + 'px'; d.style.top = (floor - sf * 0.93) + 'px';
      } else if (!narrow && e && e.horizontal) { // sits on the rule chip of a top-row wire
        var sz = d.kind === 'onto' ? 104 : 100;   // n164: Onto is the wide, low figure d.style.width = d.style.height = sz + 'px';
        d.style.left = (e.mid.x - sz / 2) + 'px'; d.style.top = (e.mid.y - 9 - sz * 0.9 + 1) + 'px';
      } else { // narrow: a small row above the first card, clear of its border
        var first = self.nodes[(auto ? [] : STACK).filter(function (n) { return self.nodes[n]; })[0]] || self.nodes[Object.keys(self.nodes)[0]];
        var s2 = 60; d.style.width = d.style.height = s2 + 'px';
        d.style.left = (first.x + first.w * (0.2 + 0.3 * i) - s2 / 2) + 'px'; d.style.top = (first.y - 7 - s2 * 0.95) + 'px';
      }
    });
    this.fit();
  };
  // Spread the wires that leave the same side of a card, ordered by where their other end is, so they never cross.
  Graph.prototype.ports = function () {
    var self = this, sides = {};
    this.edges.forEach(function (e) {
      var S = self.nodes[e.rel.source], T = self.nodes[e.rel.target];
      e.horizontal = !self.narrow && S.row === T.row && (S.row === 1 || self.opts.autoLayout);
      e.lane = !!(self.narrow && e.laneSide);
      if (e.lane) {
        var U = S.y < T.y ? S : T, D = S.y < T.y ? T : S;
        e.up = U; e.down = D;
        [[U, 'u'], [D, 'd']].forEach(function (p) { var k = p[0].table.name + ':' + e.laneSide; (sides[k] = sides[k] || []).push({ e: e, end: p[1], lane: true }); });
        return;
      }
      if (e.horizontal) return;
      var up = S.y < T.y ? S : T, down = S.y < T.y ? T : S;
      e.up = up; e.down = down;
      [[up, 'b', down], [down, 't', up]].forEach(function (p) {
        var k = p[0].table.name + ':' + p[1]; (sides[k] = sides[k] || []).push({ e: e, other: p[2], end: p[1] });
      });
    });
    Object.keys(sides).forEach(function (k) {
      if (sides[k][0].lane) { // lane ends: at the upper card the outer wire leaves highest, at the lower card it arrives lowest
        var ls = sides[k].sort(function (a, b) { return (a.end === 'u' ? b.e.depth - a.e.depth : a.e.depth - b.e.depth); });
        ls.forEach(function (it, i) { it.e['y' + it.end] = 19 + 15 * i; });
        return;
      }
      var list = sides[k].sort(function (a, b) { return (a.other.x + a.other.w / 2) - (b.other.x + b.other.w / 2); });
      list.forEach(function (it, i) { it.e['f' + it.end] = (i + 1) / (list.length + 1); });
    });
  };
  Graph.prototype.route = function (e) { this.route_(e); this.nameEdge(e); };
  Graph.prototype.route_ = function (e) {
    var r = e.rel, S = this.nodes[r.source], T = this.nodes[r.target], a, b, c1, c2, many, one;
    var headY = function (n) { return n.y + 21; };
    if (e.horizontal) {
      var L = S.x < T.x ? S : T, R = S.x < T.x ? T : S;
      a = { x: L.x + L.w, y: headY(L) }; b = { x: R.x, y: headY(R) };
      var k = (b.x - a.x) * 0.42;
      c1 = { x: a.x + k, y: a.y + 12 }; c2 = { x: b.x - k, y: b.y + 12 };
      e.card.textContent = (L === T ? '1' : 'many') + ' — ' + (R === T ? '1' : 'many');
    } else if (e.lane) {
      var U = e.up, D = e.down, rs = e.laneSide === 'r';
      var sx = rs ? U.x + U.w : U.x, lx = rs ? sx + 18 + 26 * e.depth : sx - 18;
      a = { x: sx, y: U.y + e.yu }; b = { x: sx, y: D.y + e.yd };
      var dl = 'M' + a.x + ' ' + a.y + ' Q' + lx + ' ' + a.y + ' ' + lx + ' ' + (a.y + 16) + ' L' + lx + ' ' + (b.y - 16) + ' Q' + lx + ' ' + b.y + ' ' + b.x + ' ' + b.y;
      e.wire.setAttribute('d', dl); e.hit.setAttribute('d', dl);
      e.dotA.setAttribute('cx', a.x); e.dotA.setAttribute('cy', a.y); e.dotB.setAttribute('cx', b.x); e.dotB.setAttribute('cy', b.y);
      var my = a.y + (b.y - a.y) * (e.depth ? 0.38 : 0.6);
      e.mid = { x: lx, y: my };
      e.card.textContent = ''; e.card.removeAttribute('transform');
      if (e.kind === 'suggested') { // the wide label sits in the gap just above the lower card, ending at its lane
        var gy = D.y - 34;
        e.tag.setAttribute('transform', 'translate(' + (rs ? lx + 10 - e.tagW / 2 : lx - 10 + e.tagW / 2) + ',' + gy + ')');
      } else {
        e.tag.setAttribute('transform', 'translate(' + lx + ',' + my.toFixed(1) + ')');
        var cx = lx + (rs ? 11 : -11), cy = my + 52;
        e.card.textContent = (U === T ? '1' : 'many') + ' — ' + (D === T ? '1' : 'many');
        e.card.setAttribute('x', cx); e.card.setAttribute('y', cy); e.card.setAttribute('text-anchor', 'middle');
        e.card.setAttribute('transform', 'rotate(90 ' + cx + ' ' + cy + ')');
      }
      return;
    } else {
      a = { x: e.up.x + e.up.w * e.fb, y: e.up.y + e.up.h }; b = { x: e.down.x + e.down.w * e.ft, y: e.down.y };
      var kk = (b.y - a.y) * 0.5;
      c1 = { x: a.x, y: a.y + kk }; c2 = { x: b.x, y: b.y - kk };
      e.card.textContent = (e.up === T ? '1' : 'many') + ' — ' + (e.down === T ? '1' : 'many');
    }
    e.card.removeAttribute('transform');
    if (e.kind === 'suggested') e.card.textContent = '';
    var d = 'M' + a.x + ' ' + a.y + ' C' + c1.x + ' ' + c1.y + ' ' + c2.x + ' ' + c2.y + ' ' + b.x + ' ' + b.y;
    e.wire.setAttribute('d', d); e.hit.setAttribute('d', d);
    e.dotA.setAttribute('cx', a.x); e.dotA.setAttribute('cy', a.y); e.dotB.setAttribute('cx', b.x); e.dotB.setAttribute('cy', b.y);
    var m = bez(a, c1, c2, b, 0.5); e.mid = m;
    var shift = (e.kind === 'suggested' && !e.horizontal && !this.narrow) ? e.tagW / 2 - 14 : 0; // wide label hangs to the right of its wire
    e.tag.setAttribute('transform', 'translate(' + (m.x + shift).toFixed(1) + ',' + m.y.toFixed(1) + ')');
    if (e.horizontal) { e.card.setAttribute('x', m.x); e.card.setAttribute('y', m.y + 26); e.card.setAttribute('text-anchor', 'middle'); }
    else if (this.narrow) { e.card.setAttribute('x', m.x + e.tagW / 2 + 8); e.card.setAttribute('y', m.y + 4); e.card.setAttribute('text-anchor', 'start'); }
    else { e.card.setAttribute('x', m.x); e.card.setAttribute('y', m.y + 26); e.card.setAttribute('text-anchor', 'middle'); }
  };
  function bez(p0, p1, p2, p3, t) { var u = 1 - t; return { x: u * u * u * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * p3.x, y: u * u * u * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * p3.y }; }
  // Fit: the whole graph at the container's width (never above 1:1). Zoom: a larger scale, the panel then scrolls.
  Graph.prototype.fit = function () { this.zoom = null; this.applyScale(); };
  Graph.prototype.zoomBy = function (f) { this.zoom = Math.max(0.4, Math.min(1.6, (this.zoom || this.fitScale || 1) * f)); this.applyScale(); };
  Graph.prototype.applyScale = function () {
    var cw = this.container.clientWidth; if (!cw) return;
    var fs = this.fitScale = Math.min(1, (cw - 4) / this.size.w), s = this.zoom || fs;
    this.scale = s;
    this.sizer.style.width = Math.ceil(this.size.w * s) + 'px'; this.sizer.style.height = Math.ceil(this.size.h * s) + 'px';
    this.container.style.height = Math.ceil(this.size.h * fs) + 2 + 'px';
    this.container.classList.toggle('zoomed', s > fs + 0.001);
    this.scene.style.transform = 'scale(' + s.toFixed(3) + ')';
  };
  Graph.prototype.setFields = function () { this.layout(); };
  Graph.prototype.clearHighlight = function () {
    this.container.classList.remove('has-focus');
    this.container.querySelectorAll('.on').forEach(function (x) { x.classList.remove('on'); });
  };
  Graph.prototype.highlightTable = function (name) {
    var self = this; this.clearHighlight(); this.container.classList.add('has-focus');
    this.nodes[name].el.classList.add('on');
    this.edges.forEach(function (e) { if (e.rel.source === name || e.rel.target === name) { e.el.classList.add('on'); self.nodes[e.rel.source].el.classList.add('on'); self.nodes[e.rel.target].el.classList.add('on'); } });
  };
  Graph.prototype.highlightEdge = function (e) {
    this.clearHighlight(); this.container.classList.add('has-focus');
    e.el.classList.add('on'); this.nodes[e.rel.source].el.classList.add('on'); this.nodes[e.rel.target].el.classList.add('on');
  };
  Graph.prototype.rehighlight = function () {
    if (!this.selected) return this.clearHighlight();
    if (this.selected.type === 'table') this.highlightTable(this.selected.table.name); else this.highlightEdge(this.selected.edge);
  };
  Graph.prototype.select = function (sel) {
    this.container.querySelectorAll('.selected').forEach(function (x) { x.classList.remove('selected'); });
    this.selected = sel; sel.el.classList.add('selected'); this.rehighlight(); this.emit('select', sel);
  };
  Graph.prototype.selectTable = function (name) { var n = this.nodes[name]; if (n) this.select({ type: 'table', table: n.table, el: n.el }); };
  Graph.prototype.clearSelection = function () {
    this.container.querySelectorAll('.selected').forEach(function (x) { x.classList.remove('selected'); });
    this.selected = null; this.clearHighlight(); this.emit('select', null);
  };
  Graph.prototype.setAccepted = function (e, on) {
    this.accepted[e.id] = !!on; e.el.classList.toggle('accepted', !!on);
    this.setTag(e); this.route(e);
  };
  Graph.prototype.reset = function () { var self = this; this.clearSelection(); this.edges.forEach(function (e) { if (e.kind === 'suggested') self.setAccepted(e, false); }); this.fit(); };

  function loadPlan(cb) {
    starting++;
    fetch('/demo/plan.json', { credentials: 'omit' }).then(function (r) { return r.json(); }).then(cb).catch(function (err) {
      document.querySelectorAll('[data-plan-error]').forEach(function (x) { x.hidden = false; }); console.error(err);
    }).then(started);
  }
  function suggestions(data) {
    // Dashed wires: what suggest_relationships proposes, on the demo's rows, for a column no naming rule links, with its data
    // check (plan.json carries both). Accepting one decides what the column means, as confirmed=[...] does in the tools.
    return (data.suggestions || []).map(function (s) {
      var u = (data.unlinked || []).filter(function (x) { return x.table === s.table && x.column === s.column; })[0];
      return { source: s.table, source_cols: [s.column], target: s.target, target_cols: s.target_cols, rule: 'suggested', note: u ? u.note : '', why: s.why, origin: s.source, check: s.evidence ? s.check : '' };
    });
  }


  function singular(n) { return /ies$/.test(n) ? n.slice(0, -3) + 'y' : /sses$/.test(n) ? n.slice(0, -2) : /s$/.test(n) ? n.slice(0, -1) : n; }
  function article(w) { return /^[aeiou]/.test(w) ? 'an' : 'a'; }
  function colOf(data, table, name) {
    var t = data.tables.filter(function (x) { return x.name === table; })[0];
    return t ? t.columns.filter(function (c) { return c.name === name; })[0] : null;
  }
  // A plain-language reason for a connection the engine made, from its rule. The wording follows infer.RULES.
  function reason(r) {
    var s = singular(r.source), t = singular(r.target), col = r.source_cols.join(' + '), key = r.target_cols.join(' + ');
    var lead = 'Each ' + s.replace(/_/g, ' ') + ' belongs to one ' + t.replace(/_/g, ' ') + '. ';
    if (r.rule === 'R1') return lead + 'The column ' + col + ' is named after the ' + r.target + ' table, and ' + r.target + ' has a single key, ' + key + '.';
    if (r.rule === 'R2') return lead + 'The column ' + col + ' has exactly the same name as the key of ' + r.target + '.';
    if (r.rule === 'R3') return lead + 'All of the composite key columns of ' + r.target + ' appear in ' + r.source + '.';
    if (r.rule === 'R0') return lead + 'The source declares this foreign key.';
    return lead;
  }
  function tableIcon(name, i) { return '<span class="t-ico c-' + colorOf(name, i) + '">' + ICON_TABLE + '</span>'; }

  /* ------------------------------------------------------------------ copy buttons ([data-copy] names the element to copy; n68: [data-copy-text] holds the text) */
  document.querySelectorAll('[data-copy],[data-copy-text]').forEach(function (b) {
    b.addEventListener('click', function () {
      var src = b.getAttribute('data-copy') ? document.querySelector(b.getAttribute('data-copy')) : null;
      var text = b.getAttribute('data-copy-text') || (src ? src.textContent.trim() : ''), label = b.textContent;
      var done = function (ok) { b.textContent = ok ? 'Copied' : 'Copy failed'; setTimeout(function () { b.textContent = label; }, 1600); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      else done(false);
    });
  });

  /* ------------------------------------------------------------------ n170: Try in Claude */
  // The link opens claude.ai/new in a new tab by itself; the click also copies the first question, because claude.ai has
  // no documented way to fill a chat in from a link (Claude Desktop has: the link next to it). The note says what happened.
  document.querySelectorAll('[data-try-claude]').forEach(function (a) {
    a.addEventListener('click', function () {
      var q = a.getAttribute('data-question') || '', note = a.closest('.try-claude') && a.closest('.try-claude').querySelector('.try-claude-note');
      var said = function (ok) {
        if (!note) return;
        note.textContent = ok ? 'Copied the question. Paste it in the new Claude chat (Ctrl+V or Cmd+V) and send it.'
                              : 'Could not copy. Type this in the new Claude chat: ' + q;
      };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(q).then(function () { said(true); }, function () { said(false); });
        else said(false);
      } catch (e) { said(false); }
    });
  });

  /* ------------------------------------------------------------------ n68: the Connect chooser (a <details>; open and close work without JS) */
  // Escape closes it and puts the focus back on its button; a click outside closes it; one open at a time.
  var choosers = document.querySelectorAll('details[data-connect]');
  if (choosers.length) {
    var closeAll = function (except) { choosers.forEach(function (d) { if (d !== except) d.open = false; }); };
    choosers.forEach(function (d) {
      d.addEventListener('toggle', function () { if (d.open) closeAll(d); });
      d.addEventListener('keydown', function (e) { if (e.key === 'Escape' && d.open) { e.preventDefault(); d.open = false; d.querySelector('summary').focus(); } });
    });
    document.addEventListener('click', function (e) { if (!e.target.closest('details[data-connect]')) closeAll(null); });
    // n73: every "Connect" link on the site points at #connect, the hero's chooser: opened on arrival, its button focused
    // (after the load event: the browser's own jump to the fragment would otherwise take the focus back)
    if (location.hash === '#connect') {
      var openConnect = function () { choosers[0].open = true; choosers[0].querySelector('summary').focus(); };
      if (document.readyState === 'complete') setTimeout(openConnect, 0); else window.addEventListener('load', function () { setTimeout(openConnect, 0); });
    }
  }

  /* ------------------------------------------------------------------ CN1: /start, the connect guide's client picker
     Tabs are links to #claude, #cursor and #vscode, so without JS every panel shows and the links jump to them. With JS one
     panel shows at a time, the hash remembers the choice (no cookie, no storage), arrow keys move between the tabs, and the
     old anchors keep working: #step-3 is Claude, #step-1 opens the box for the IT admin. */
  var startPage = document.querySelector('[data-page=start]');
  var guide = document.querySelector('[data-guide]');
  if (startPage || guide) document.documentElement.classList.add('js');     // CG1: /mcp/connect's guide too
  if (guide) {
    var tabs = Array.prototype.slice.call(guide.querySelectorAll('[role=tab]'));
    var tabPanels = guide.querySelectorAll('[role=tabpanel]');
    var clients = tabs.map(function (t) { return t.getAttribute('data-client'); });
    var current = clients[0];
    var showClient = function (c, focus) {
      current = c;
      tabs.forEach(function (t) {
        var on = t.getAttribute('data-client') === c;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        if (on && focus) t.focus();
      });
      tabPanels.forEach(function (p) { p.hidden = p.getAttribute('data-client') !== c; });
    };
    var fromGuideHash = function () {
      var h = window.location.hash.slice(1);
      if (h === 'step-3') h = 'claude';
      if (clients.indexOf(h) >= 0) { showClient(h); return true; }
      if (h === 'step-1' || h === 'it-admin') { var it = document.getElementById('it-admin'); if (it) it.open = true; }
      showClient(current);
      return false;
    };
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function (e) {
        e.preventDefault();
        showClient(t.getAttribute('data-client'));
        history.replaceState(null, '', '#' + t.getAttribute('data-client'));
      });
      t.addEventListener('keydown', function (e) {
        // CG1: /mcp/connect's list is vertical (aria-orientation), so the up and down arrows move along it too
        var vert = t.parentNode.getAttribute('aria-orientation') === 'vertical';
        var next = e.key === 'ArrowRight' || (vert && e.key === 'ArrowDown'), prev = e.key === 'ArrowLeft' || (vert && e.key === 'ArrowUp');
        var j = next ? i + 1 : prev ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : null;
        if (j === null) return;
        e.preventDefault();
        j = (j + tabs.length) % tabs.length;
        showClient(clients[j], true);
        history.replaceState(null, '', '#' + clients[j]);
      });
    });
    fromGuideHash();
    window.addEventListener('hashchange', function () {
      var h = window.location.hash.slice(1);
      fromGuideHash();
      var target = document.getElementById(h);
      if (target && (h === 'step-1' || h === 'it-admin' || h === 'step-3' || clients.indexOf(h) >= 0)) target.scrollIntoView({ block: 'start' });
    });
  }

  /* ------------------------------------------------------------------ partner workspace */
  var ws = document.querySelector('[data-page=workspace]');
  if (ws) loadPlan(function (data) {
    var g = new Graph(document.getElementById('ws-graph'), data, { label: 'Example graph for the illustrative workspace', tables: ['customers', 'orders', 'order_items', 'products', 'categories'] });
    var out = document.getElementById('ws-why'), dflt = out.textContent;
    g.on('select', function (sel) {
      if (!sel) { out.textContent = dflt; return; }
      if (sel.type === 'table') out.textContent = sel.table.name + ': ' + (sel.table.key.length ? 'key ' + sel.table.key.join(' + ') + ' (' + sel.table.key_rule + ')' : 'no key (K3)');
      else out.textContent = sel.edge.rel.source + '.' + sel.edge.rel.source_cols.join('+') + ' → ' + sel.edge.rel.target + ' (' + sel.edge.rel.rule + ': ' + data.rules[sel.edge.rel.rule] + ')';
    });
  });

  /* ------------------------------------------------------------------ n49: /check's engine, fetched ahead
     On the start page only, and only when a pointer or the focus reaches a link to /check, or when the page has been
     still for a while on a fast connection (navigator.connection says 4g and no data saver; without that API, never).
     Low priority, the same URLs and credentials mode as /check's worker, so the browser's cache (immutable, one year)
     answers the worker later. Nothing is sent: plain GETs for public files, the bodies are read and dropped.
     FX1: the still counts only once the page has what it shows. The film under the headline plays on its own and downloads
     itself (2.3 MB); on a slower line that took longer than the six seconds, so the 14 MB engine started while the film was
     still coming in, the two shared the line and the page never went quiet (the flaky networkidle in CI, reproduced at
     3 Mbit/s or less). Now the six seconds start when no film on the page is still fetching (its networkState is not
     NETWORK_LOADING: buffered, suspended or failed), and then wait for the browser's idle time (at most 2 s more). A
     visitor who asks for less data (Save-Data, or prefers-reduced-data) gets nothing ahead unless they point at /check. */
  var pre = document.querySelector('[data-check-prefetch]');
  if (pre && window.fetch) {
    var urls = (pre.getAttribute('data-check-prefetch') || '').split(' ').filter(Boolean), fetched = false, still = null;
    var conn = navigator.connection;
    var lessData = window.matchMedia && window.matchMedia('(prefers-reduced-data: reduce)');
    var saving = function () { return !!(conn && conn.saveData); };
    var fast = function () { return !!conn && !conn.saveData && conn.effectiveType === '4g' && !(lessData && lessData.matches); };
    var films = [].slice.call(document.querySelectorAll('video'));
    var filmsLoading = function () { return films.some(function (v) { return v.networkState === 2; }); };   // HTMLMediaElement.NETWORK_LOADING
    var idle = function (fn) { if (window.requestIdleCallback) requestIdleCallback(fn, { timeout: 2000 }); else fn(); };
    var fetchAhead = function () {
      if (fetched || saving()) return;
      fetched = true; clearTimeout(still);
      urls.forEach(function (u) {
        try {
          fetch(u, { credentials: 'same-origin', priority: 'low' }).then(function (r) {
            if (!r.body) return r.arrayBuffer();
            var rd = r.body.getReader();
            var drain = function () { return rd.read().then(function (x) { if (!x.done) return drain(); }); };
            return drain();
          }).catch(function () { /* /check loads it itself */ });
        } catch (e) { /* idem */ }
      });
    };
    var toCheck = function (e) { var a = e.target.closest && e.target.closest('a[href]'); if (a && /^\/check(?:[?#]|$)/.test(a.getAttribute('href'))) fetchAhead(); };
    document.addEventListener('pointerover', toCheck, { passive: true });
    document.addEventListener('focusin', toCheck);
    var loaded = false;
    var rest = function () {
      clearTimeout(still);
      if (!loaded || fetched || !fast()) return;
      if (filmsLoading()) { still = setTimeout(rest, 1000); return; }   // look again; 'suspend' below is only the quick way
      still = setTimeout(function () { idle(function () { if (!filmsLoading()) fetchAhead(); else rest(); }); }, 6000);
    };
    ['scroll', 'pointermove', 'keydown', 'touchstart'].forEach(function (t) { window.addEventListener(t, rest, { passive: true }); });
    // a film that stops fetching (all of it buffered, the browser suspended it, or it failed) starts the still at once
    films.forEach(function (v) { ['suspend', 'error', 'abort'].forEach(function (t) { v.addEventListener(t, rest); }); });
    var start = function () { loaded = true; rest(); };
    if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
  }

  /* ------------------------------------------------------------------ mascot review page */
  var mp = document.querySelector('[data-page=mascots]');
  if (mp) {
    var poses = ['rest', 'look', 'listen', 'point', 'celebrate', 'heart', 'notice', 'think', 'explain', 'aside', 'working', 'failure', 'calm'];
    ['onto', 'thinker', 'builder'].forEach(function (k) {
      var grid = document.getElementById('grid-' + k);
      grid.innerHTML = poses.map(function (p) { return '<div class="m-cell">' + M.svg(k, { pose: p, label: M.KINDS[k].name + ', ' + p }) + '<span class="lbl">' + p + '</span></div>'; }).join('');
    });
    loadPlan(function (data) {
      var area = document.getElementById('m-follow');
      var g = new Graph(area, data, { tables: ['customers', 'orders', 'order_items'], label: 'Small graph for the follower demo' });
      var st = document.getElementById('m-follow-state');
      var f = M.follower(area, { text: 'Explore this table.', onState: function (s) { st.textContent = 'state: ' + s; } });
      if (!f) st.textContent = 'state: still (touch or no hover: Onto helps on tap instead)';
      g.on('select', function (sel) { if (sel && !f) M.say(area, sel.el, 'Explore this table.', { dx: 8 }); });
    });
    // Thinker: notice → consider → explain → your choice
    var tk = document.getElementById('m-think'), tkState = document.getElementById('m-think-state'), wire = document.getElementById('m-wire');
    var seq = [['notice', 'notice'], ['think', 'consider'], ['explain', 'explain: "Accept this example relationship, or leave it unlinked."']], i = 0;
    function stepThinker() { if (i < seq.length) { M.setPose(tk, seq[i][0]); tkState.textContent = 'state: ' + seq[i][1]; i++; setTimeout(stepThinker, M.motionOK() ? 900 : 0); } else { tkState.textContent = 'state: your choice'; document.getElementById('m-choice').hidden = false; } }
    document.getElementById('m-think-start').addEventListener('click', function () { i = 0; document.getElementById('m-choice').hidden = true; wire.setAttribute('class', 'wire-demo'); stepThinker(); });
    document.getElementById('m-accept').addEventListener('click', function () { wire.setAttribute('class', 'wire-demo accepted'); tkState.textContent = 'accepted in this demo (thin green line); the data has not been checked.'; M.setPose(tk, 'rest'); });
    document.getElementById('m-skip').addEventListener('click', function () { wire.setAttribute('class', 'wire-demo'); tkState.textContent = 'left unlinked (stays dashed).'; M.setPose(tk, 'rest'); });
    // Builder: ready → you start → working → success | failure → calm. Demo states only; no Fabric call is made.
    var bd = document.getElementById('m-build'), bdState = document.getElementById('m-build-state'), ok = document.getElementById('m-ok'), err = document.getElementById('m-err'), cancel = null;
    function run(outcome) {
      if (cancel) cancel(); ok.classList.remove('show'); err.classList.remove('show'); bdState.textContent = 'state: you start';
      cancel = M.build(bd, outcome, { onState: function (s) {
        bdState.textContent = 'state: ' + s + (s === 'calm' ? ' (the status below stays)' : '');
        if (s === 'success') ok.classList.add('show'); if (s === 'failure') err.classList.add('show');
      } });
    }
    document.getElementById('m-sim-ok').addEventListener('click', function () { run('success'); });
    document.getElementById('m-sim-err').addEventListener('click', function () { run('failure'); });
    document.getElementById('m-retry').addEventListener('click', function () { run('success'); });
    document.getElementById('m-details').addEventListener('click', function () { document.getElementById('m-detail-text').hidden = false; });
  }

  // the played session under the hero heading (n47): a button stops and restarts it, for keyboards as well as the mouse
  document.querySelectorAll('.session-pause').forEach(function (b) {
    b.addEventListener('click', function () {
      var paused = b.closest('.session').classList.toggle('is-paused');
      b.setAttribute('aria-pressed', paused ? 'true' : 'false');
      b.textContent = paused ? 'Play' : 'Pause';
    });
  });
  // n48: a tap or click in the box (not on the button) shows two links and the replay keeps playing; Escape hides them
  document.querySelectorAll('.session').forEach(function (box) {
    box.addEventListener('click', function (e) {
      if (!e.target.closest('.session-pause, .session-links a')) box.classList.add('show-links');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      box.classList.remove('show-links');
      if (box.querySelector('.session-links').contains(document.activeElement)) box.querySelector('.session-pause').focus();
    });
  });

  // YT1: the home page's demo film on YouTube. The page has a local poster that links to youtube.com; only a click (a
  // plain one: a modified click opens the link as usual) puts the youtube-nocookie.com player in its place, so nothing
  // loads from YouTube before the visitor presses play. The home page's frame-src allows that host and no other.
  document.querySelectorAll('.demo-yt[data-yt-id]').forEach(function (box) {
    var id = box.getAttribute('data-yt-id'), link = box.querySelector('.demo-yt-facade');
    if (!link || !/^[A-Za-z0-9_-]{11}$/.test(id)) return;
    link.addEventListener('click', function (e) {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1';
      f.title = box.getAttribute('data-yt-title') || 'Demo film';
      f.setAttribute('allow', 'autoplay; encrypted-media; picture-in-picture');
      f.setAttribute('allowfullscreen', '');
      f.setAttribute('loading', 'lazy');
      f.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
      f.className = 'demo-yt-player';
      link.replaceWith(f);
      f.focus();
    });
  });

  // n53: /it's print button (the page has a print stylesheet; no PDF is made here)
  document.querySelectorAll('[data-print]').forEach(function (b) { b.addEventListener('click', function () { window.print(); }); });

  /* ------------------------------------------------------------------ n92: the chat demo's button (every ordinary page, n93) */
  // Only the button comes with the page. A click loads chat-demo.css and chat-demo.js (which fetch /demo/plan.json and
  // nothing else); so does a chat that was open on the previous page in this tab (n93: the one sessionStorage key the
  // chat writes, read here only for "was it open"; chat-demo.js checks the rest), which comes back without animation and
  // without taking the focus, except under 560 px, where it would cover the page. The chat never opens by itself on a
  // first visit. If the script cannot load, a click goes on to the check page's example instead.
  var kgc = document.getElementById('kgcLaunch');
  if (kgc) {
    var kgcFace = kgc.querySelector('.kgc-fig');
    if (kgcFace && M) kgcFace.innerHTML = M.svg('onto', { pose: 'rest', label: '', gaze: false });
    kgc.hidden = false;
    document.body.classList.add('has-kgc');
    // n154: the button stays in its corner on every page, and steps aside while it would cover an area marked
    // data-kgc-avoid (/check's drop area, which fills a phone's width); it comes back once that area has scrolled past.
    // DEMOBTN1: under 720 px, where the page's text runs to the screen's edge, it also steps aside while it would cover
    // a heading, a line of text, a picture or a control (a link or a control by its whole box, where it takes a tap), so
    // it never sits over something to read or press; wider, the page has room beside its column and n154 applies. It
    // stays while it has the focus, so the keyboard reaches it (site.css: stepped aside it is transparent, not removed).
    var kgcNarrow = window.matchMedia ? window.matchMedia('(max-width: 719px)') : null;
    var KGC_BOX = 'h1,h2,h3,h4,h5,h6,a[href],button,input,select,textarea,summary,label,[role=button],img,svg,video,canvas,iframe,[data-kgc-avoid]';
    var KGC_TEXT = 'p,li,dt,dd,th,td,caption,figcaption,blockquote,pre,legend';
    var KGC_LOOSE = 'div,span,small,strong,em,b,i,code,kbd,mark,time,output';
    var kgcTick = 0;
    var kgcMeets = function (b, r) { return r.width > 1 && r.height > 1 && r.left < b.right && b.left < r.right && r.top < b.bottom && b.top < r.bottom; };
    var kgcLines = function (b, node) {               // a text's own line boxes, not the block around it
      var range = document.createRange();
      range.selectNodeContents(node);
      var rs = range.getClientRects();
      for (var i = 0; i < rs.length; i++) if (kgcMeets(b, rs[i])) return true;
      return false;
    };
    var kgcCovers = function (b) {
      // not the chat, the header or a decoration; nor what a closed <details> holds (Chromium still gives it a box)
      var mine = function (el) { return kgc.contains(el) || !!el.closest('.kgc,.site-header,[aria-hidden="true"],details:not([open])>:not(summary)'); };
      var all = document.querySelectorAll('[data-kgc-avoid]'), i, el;
      for (i = 0; i < all.length; i++) if (kgcMeets(b, all[i].getBoundingClientRect()) && !all[i].closest('details:not([open])>:not(summary)')) return true;
      if (!kgcNarrow || !kgcNarrow.matches) return false;
      all = document.querySelectorAll(KGC_BOX);
      for (i = 0; i < all.length; i++) {
        el = all[i];
        if (mine(el)) continue;
        if (kgcMeets(b, el.getBoundingClientRect())) return true;
        // a heading's line boxes can reach past its own box (line-height under the font's height): its lines too
        if (/^H[1-6]$/.test(el.tagName) && kgcLines(b, el)) return true;
      }
      all = document.querySelectorAll(KGC_TEXT);
      for (i = 0; i < all.length; i++) { el = all[i]; if (kgcMeets(b, el.getBoundingClientRect()) && !mine(el) && kgcLines(b, el)) return true; }
      // text straight in a <div> or a <span> (no paragraph around it): its own lines, not those of what it holds
      all = document.querySelectorAll(KGC_LOOSE);
      for (i = 0; i < all.length; i++) {
        el = all[i];
        if (!kgcMeets(b, el.getBoundingClientRect()) || mine(el)) continue;
        for (var k = el.firstChild; k; k = k.nextSibling) if (k.nodeType === 3 && /\S/.test(k.nodeValue) && kgcLines(b, k)) return true;
      }
      return false;
    };
    var kgcPlace = function () {
      kgcTick = 0;
      var b = kgc.getBoundingClientRect();
      if (!b.width) return;
      kgc.classList.toggle('kgc-aside', document.activeElement !== kgc && kgcCovers(b));
    };
    var kgcSoon = function () { if (!kgcTick) kgcTick = window.requestAnimationFrame(kgcPlace); };
    window.addEventListener('scroll', kgcSoon, { passive: true });
    window.addEventListener('resize', kgcSoon);
    kgc.addEventListener('focus', kgcSoon);
    kgc.addEventListener('blur', kgcSoon);
    if (window.MutationObserver) new MutationObserver(kgcSoon).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'open'] });
    kgcPlace();
    // SYS1: the layout can still move after this first look (the load event, web fonts), with no scroll or resize to
    // say so; at the top of a page the button could then sit on a table until the reader scrolled
    window.addEventListener('load', kgcSoon);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(kgcSoon);
    var kgcState = 0, kgcThen = [];                  // 0 not loaded, 1 loading, 2 loaded, 3 failed
    var kgcLoad = function (then) {
      if (kgcState === 2) { then(true); return; }
      kgcThen.push(then);
      if (kgcState === 1) return;
      kgcState = 1;
      kgc.setAttribute('aria-busy', 'true');
      var css = document.createElement('link'), js = document.createElement('script'), left = 2;
      var end = function (ok) {
        kgc.removeAttribute('aria-busy');
        kgcState = ok ? 2 : 3;
        var all = kgcThen; kgcThen = [];
        all.forEach(function (f) { f(ok); });
      };
      var ready = function () { if (kgcState === 1 && !--left) end(!!window.KrusgraphChat); };
      var fail = function () { if (kgcState === 1) end(false); };
      css.rel = 'stylesheet'; css.href = kgc.getAttribute('data-css'); css.onload = ready; css.onerror = fail;
      js.src = kgc.getAttribute('data-js'); js.onload = ready; js.onerror = fail;
      document.head.appendChild(css); document.body.appendChild(js);
    };
    kgc.addEventListener('click', function () {
      if (kgcState === 3) { location.href = kgc.getAttribute('data-fallback'); return; }
      kgcLoad(function (ok) { if (ok) window.KrusgraphChat.open(kgc); else location.href = kgc.getAttribute('data-fallback'); });
    });
    var kgcWasOpen = false;
    try {
      var kgcRaw = window.sessionStorage.getItem('krusgraph.chat');
      var kgcWas = kgcRaw && kgcRaw.length <= 400 ? JSON.parse(kgcRaw) : null;
      kgcWasOpen = !!kgcWas && typeof kgcWas === 'object' && kgcWas.open === true && Array.isArray(kgcWas.steps);
    } catch (e) { kgcWasOpen = false; }
    if (kgcWasOpen && !window.matchMedia('(max-width: 560px)').matches) {
      starting++;                                    // CL1: a chat restored at start-up is part of the start-up
      kgcLoad(function (ok) { if (ok) window.KrusgraphChat.restore(kgc, started); else started(); });
    }
  }

  /* ------------------------------------------------------------------ n86b: the question mark next to a concept */
  // A small button next to "ontology" and "data products" in the chat demo and on /check. It opens two sentences in
  // place and links to the concept page; a button, so a tap, a click, Enter and Space all work, and Escape closes it.
  // Nothing is sent or stored. The sentences are the server's (concepts.TIPS, as JSON in the page).
  var tipData = null, tipN = 0;
  function tipText(name) {
    if (tipData === null) {
      var el = document.getElementById('kg-tips');
      try { tipData = el ? JSON.parse(el.textContent) : {}; } catch (e) { tipData = {}; }
    }
    return Object.prototype.hasOwnProperty.call(tipData, name) ? tipData[name] : null;
  }
  function tipEsc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  // parts(name): the button (in a span.kg-tip, to sit next to the word) and the two sentences (a block, placed after the
  // heading or line that holds the button, so an open tip never splits the words around it)
  function tipParts(name) {
    var t = tipText(name);
    if (!t || !/^\/docs\/[a-z0-9\/-]+$/.test(t.href)) return null;
    var id = 'kg-tip-' + (++tipN);
    return {
      button: '<span class="kg-tip"><button type="button" class="kg-tip-q" aria-expanded="false" aria-controls="' + id + '" aria-label="' +
              tipEsc(t.label) + '"></button></span>',             // the "?" is drawn by CSS, so the text around it reads as before
      body: '<span class="kg-tip-body" id="' + id + '" role="note" hidden>' + tipEsc(t.text) + ' <a href="' + tipEsc(t.href) + '">' + tipEsc(t.more) + '</a></span>'
    };
  }
  function tipEls(name) {
    var p = tipParts(name);
    if (!p) return null;
    var tpl = document.createElement('template');
    tpl.innerHTML = p.button + p.body;          // built from escaped text above
    return { button: tpl.content.firstChild, body: tpl.content.lastChild };
  }
  function tipToggle(b, open) {
    var body = document.getElementById(b.getAttribute('aria-controls'));
    if (!body) return;
    b.setAttribute('aria-expanded', String(open));
    body.hidden = !open;
  }
  document.addEventListener('click', function (e) {
    var b = e.target && e.target.closest ? e.target.closest('.kg-tip-q') : null;
    if (!b) return;
    e.preventDefault();
    tipToggle(b, b.getAttribute('aria-expanded') !== 'true');
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || !e.target || !e.target.closest) return;
    var b = e.target.closest('.kg-tip-q'), body = e.target.closest('.kg-tip-body');
    if (!b && body) b = document.querySelector('.kg-tip-q[aria-controls="' + body.id + '"]');
    if (b && b.getAttribute('aria-expanded') === 'true') { tipToggle(b, false); b.focus(); e.stopPropagation(); }
  }, true);
  window.KGTip = { parts: tipParts, els: tipEls };

  /* ------------------------------------------------------------------ n177: the film in full screen */
  // The founder, 8 November 2026: on a phone the film in full screen was cropped. site.css letterboxes it (contain);
  // here the file follows the orientation while in full screen: landscape the 16:9 film, portrait the 4:5 one, at the
  // same second and playing if it played. Outside full screen the <source media> choice made at load stays.
  function filmFile(v) {
    var fs = document.fullscreenElement || document.webkitFullscreenElement;
    if (fs !== v) return null;
    return window.matchMedia('(orientation: landscape)').matches ? v.getAttribute('data-film-wide') : v.getAttribute('data-film-tall');
  }
  function filmFit(v) {
    var want = filmFile(v);
    if (!want || !v.currentSrc || v.currentSrc.indexOf(want) >= 0) return;
    var t = v.currentTime, playing = !v.paused;
    v.src = want;                                         // an explicit src wins over the <source> children
    v.addEventListener('loadedmetadata', function once() {
      v.removeEventListener('loadedmetadata', once);
      try { v.currentTime = t; } catch (e) { /* not seekable yet: start from the top */ }
      if (playing) { var p = v.play(); if (p && p.catch) p.catch(function () {}); }
    });
    v.load();
  }
  document.querySelectorAll('video[data-film-wide]').forEach(function (v) {
    var fit = function () { filmFit(v); };
    v.addEventListener('fullscreenchange', fit);
    v.addEventListener('webkitfullscreenchange', fit);
    window.addEventListener('orientationchange', fit);
    window.matchMedia('(orientation: landscape)').addEventListener('change', fit);
  });
  window.KGFilm = { file: filmFile, fit: filmFit };

  /* ------------------------------------------------------------------ n196: the film under the home page's headline */
  // Muted and looping. It starts on its own unless the visitor prefers reduced motion: then the poster stays and nothing
  // plays until the button or the film's controls ask. The button says what it will do and works by keyboard.
  document.querySelectorAll('video[data-film-hero]').forEach(function (v) {
    var b = v.parentNode.querySelector('.film-toggle'), text = b && b.querySelector('.film-toggle-text');
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    v.muted = true;
    var show = function () {
      if (!b) return;
      b.classList.toggle('is-playing', !v.paused);
      text.textContent = v.paused ? 'Play the film' : 'Pause the film';
    };
    v.addEventListener('play', show);
    v.addEventListener('pause', show);
    if (b) {
      b.hidden = false;
      b.addEventListener('click', function () {
        if (v.paused) { var p = v.play(); if (p && p.catch) p.catch(show); } else v.pause();
      });
    }
    if (!still) { var p = v.play(); if (p && p.catch) p.catch(show); }
    show();
  });

  /* ------------------------------------------------------------------ W7: the docs menu keeps its place */
  // From 960 px the docs menu is sticky with its own scroll (site.css). A page opened from it used to show the menu from
  // the top, so a link far down meant scrolling the menu again on every page (the founder, 24 November 2026). The menu now
  // scrolls itself, and only itself, so that the current page's link is in view: its scrollTop changes, never the
  // window's scroll, so a #hash still lands where it did. Nothing is stored. Under 960 px the menu is the closed
  // "Docs menu" above the text, as before.
  var docsMenu = document.querySelector('nav.docs-menu');
  if (docsMenu && docsMenu.scrollHeight > docsMenu.clientHeight) {
    var docsCur = docsMenu.querySelector('a[aria-current=page]');
    if (docsCur) {
      var dm = docsMenu.getBoundingClientRect(), da = docsCur.getBoundingClientRect();
      // the part of the menu on screen: its own height, or less while the header still pushes its bottom off the screen
      var dView = Math.min(docsMenu.clientHeight, window.innerHeight - Math.max(dm.top, 0));
      var dTop = da.top - dm.top;
      if (dTop < 0 || dTop + da.height > dView) docsMenu.scrollTop += dTop - Math.max(0, (dView - da.height) / 2);
    }
  }

  window.KrusGraph = { Graph: Graph, loadPlan: loadPlan };
  started();
})();
