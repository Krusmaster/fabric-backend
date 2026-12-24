/* AUD1 (22 December 2026, experimental): the data audit in /app. Loaded only while KRUSGRAPH_AUDIT is on
   (guided_audit.page_parts). It draws what the server answers and counts nothing itself:
   - "Where is your data?": the start tool's own choosing steps through POST /app/api/step; a level with one name is
     already chosen by the start tool and shows as one row ("demo › demo_lh › dbo ✓"), with Change. "Try the sample
     shop" walks the synthetic shop instead, which reads nothing of your Fabric.
   - "Reading your tables": the start tool's Check (the same step, the same count), then the map drawn from what was
     counted: the tables first, then each link, grey until its count is drawn, then in its state, in words as well as
     colour. With prefers-reduced-motion the map is drawn at once.
   - The result card: the status in words, three counted numbers, three sentences and "What you can build from this",
     all from POST /app/api/audit {action: report} (audit_report.py, fixed rules; no score).
   - The report: every section, a print stylesheet (the browser's "Save as PDF") and the .md and .json files, saved by
     the person from a Blob each; nothing is kept by Krusgraph.
   - "Build from this audit": today's dry run (POST /app/api/build {action: dry_run}, or the sample's dry run step); it
     writes nothing. Create stays in the step-by-step path, which is one tap away and works as before.
   Names come from a customer's schema, so every text is set with textContent, never as markup. */
(function () {
  'use strict';
  var root = document.getElementById('audit-root');
  var wrap = root && root.closest('.app-wrap');
  var chat = document.querySelector('.app-chat');
  if (!root || !wrap || !chat) return;
  var API = root.getAttribute('data-api'), STEP = root.getAttribute('data-step'), BUILD = root.getAttribute('data-build');
  var NS = 'http://www.w3.org/2000/svg';
  var still = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var LEVEL = { workspace: 'workspace', source: 'source', schema: 'schema' };

  function el(tag, cls, text, attrs) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function add(n) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) n.appendChild(arguments[i]); return n; }
  function button(label, cls, onClick, hint) {
    var b = el('button', 'app-chip' + (cls ? ' ' + cls : ''), null, { type: 'button' });
    add(b, el('span', null, label), hint ? el('small', null, hint) : null);
    b.addEventListener('click', onClick);
    return b;
  }
  function post(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
        return r.json().catch(function () { return { error: 'The answer could not be read (status ' + r.status + ').', hint: 'Try again in a moment.' }; });
      }).catch(function () { return { error: 'Krusgraph could not be reached.', hint: 'Try again in a moment.' }; });
  }

  // ---- the frame: Data audit | Step by step, above both
  var modes = el('div', 'audit-modes', null, { role: 'group', 'aria-label': 'View' });
  var bAudit = el('button', 'btn ghost small', 'Data audit', { type: 'button' });
  var bChat = el('button', 'btn ghost small', 'Step by step', { type: 'button' });
  add(modes, bAudit, bChat);
  wrap.insertBefore(modes, wrap.firstChild);
  function view(audit) {
    wrap.classList.toggle('audit-mode', audit);
    bAudit.setAttribute('aria-pressed', audit ? 'true' : 'false');
    bChat.setAttribute('aria-pressed', audit ? 'false' : 'true');
    try { window.sessionStorage.setItem('kg-audit-view', audit ? 'audit' : 'chat'); } catch (e) { /* private mode */ }
  }
  bAudit.addEventListener('click', function () { view(true); });
  bChat.addEventListener('click', function () { view(false); });

  root.hidden = false;
  var head = add(el('div', 'audit-head'), add(el('div'), el('h1', null, 'Data audit', { id: 'audit-h' }),
    el('p', 'audit-sub', 'what Krusgraph read, counted and could not see'),
    el('p', 'muted tiny', 'Read-only: nothing is written to Fabric while the audit reads.')));
  var form = el('form', 'app-out', null, { method: 'post', action: root.getAttribute('data-logout') || '/app/logout' });
  add(form, el('button', 'btn ghost small', 'Sign out', { type: 'submit' }));
  add(head, form);
  var where = el('section', 'audit-where', null, { 'aria-labelledby': 'audit-where-h' });
  var reading = el('section', 'audit-reading', null, { 'aria-labelledby': 'audit-reading-h', hidden: '' });
  var cardBox = el('div', 'audit-card-box');
  var reportBox = el('div', 'audit-report-box');
  var dryBox = el('div', 'audit-dry-box');
  var live = el('p', 'visually-hidden', null, { role: 'status', 'aria-live': 'polite' });
  add(root, head, where, reading, cardBox, dryBox, reportBox, live);
  root.setAttribute('aria-labelledby', 'audit-h');
  root.setAttribute('role', 'region');

  var busy = false, chosen = {}, onSample = false, last = null;

  // ---- 1. Where is your data?
  function whereDraw(v, sent) {
    where.replaceChildren(el('h2', null, 'Where is your data?', { id: 'audit-where-h' }));
    if (v.error) {
      add(where, el('p', 'audit-err', v.error + (v.hint ? ' ' + v.hint : '')),
        add(el('div', 'app-chips'), button('Try again', 'primary', function () { ask(sent || {}); }),
          button('Try the sample shop', '', sample, 'Invented tables; nothing of your Fabric is read')));
      return;
    }
    chosen = Object.assign({}, v.chosen || {});
    var path = ['workspace', 'source', 'schema'].filter(function (k) { return chosen[k]; });
    if (path.length) {
      var row = el('p', 'audit-path');
      path.forEach(function (k, i) {
        if (i) add(row, el('span', 'audit-sep', ' › ', { 'aria-hidden': 'true' }));
        add(row, add(el('span', 'audit-name'), el('span', null, chosen[k]), el('small', null, ' ' + LEVEL[k])));
      });
      add(row, el('span', 'audit-ok', ' ✓', { 'aria-hidden': 'true' }));
      add(where, row);
    }
    var set = el('div', 'app-chips');
    if (v.stopped) add(where, el('p', 'audit-err', v.stopped));
    var next = (v.buttons || []).filter(function (b) { return b.arguments && b.arguments.step === 'check'; })[0];
    if (next && !v.stopped) {
      add(set, button('Audit this data', 'primary', function () { audit(next.arguments); }, 'Reads names and counts rows with your sign-in'));
      add(set, button('Change', '', function () { ask({ step: 'workspace' }); }));
    } else {
      var level = LEVEL[v.stage] || 'name';
      if (v.say && !v.choices) add(where, el('p', null, v.say));
      if (v.choices && v.choices.length) add(where, el('p', 'muted', 'Choose the ' + level + ' your tables are in.'));
      (v.choices || []).forEach(function (c) {
        add(set, button(c.label, c.selected ? 'suggested' : '', function () { ask(c.arguments); }, c.hint || level));
      });
      (v.buttons || []).forEach(function (b) { add(set, button(b.label, b.primary ? 'primary' : '', function () { ask(b.arguments); })); });
      if (path.length) add(set, button('Start over', '', function () { ask({ step: 'workspace' }); }));
    }
    if (v.stage === 'workspace' || !path.length) add(set, button('Try the sample shop', '', sample, 'Invented tables; nothing of your Fabric is read'));
    add(where, set);
  }
  function setBusy(on) {
    busy = on;
    root.querySelectorAll('.audit-where button, .audit-card button').forEach(function (b) { b.disabled = on; });
  }
  function ask(args) {
    if (busy) return;
    setBusy(true);
    post(STEP, args).then(function (v) {
      setBusy(false);
      if (v.stage === 'check' && !v.error) { report(false); return; }
      whereDraw(v, args);
    });
  }
  function sample() { if (!busy) { onSample = true; read(true, null); } }
  function audit(args) { if (!busy) { onSample = false; read(false, args); } }

  // ---- 2. Reading your tables: the Check, then the map drawn from what was counted
  function read(isSample, args) {
    setBusy(true);
    cardBox.replaceChildren(); reportBox.replaceChildren(); dryBox.replaceChildren();
    reading.hidden = false;
    reading.replaceChildren(el('h2', null, 'Reading your tables', { id: 'audit-reading-h' }),
      el('p', 'audit-busy', isSample ? 'Reading the sample shop: invented tables, not your Fabric.' :
        'Counting each key and link against the rows, with your own sign-in. Nothing is changed.'));
    live.textContent = 'Reading your tables.';
    var counted = isSample ? Promise.resolve({ stage: 'check' }) : post(STEP, args);
    counted.then(function (v) {
      if (v.error || v.stage !== 'check') { setBusy(false); reading.hidden = true; whereDraw(v, args); return; }
      report(isSample);
    });
  }
  function report(isSample) {
    setBusy(true);
    reading.hidden = false;
    post(API, isSample ? { action: 'report', sample: true } : { action: 'report' }).then(function (got) {
      if (got.error) {
        setBusy(false);
        reading.replaceChildren(el('h2', null, 'Reading your tables', { id: 'audit-reading-h' }),
          el('p', 'audit-err', got.error + (got.hint ? ' ' + got.hint : '')));
        return;
      }
      last = got;
      var map = drawMap(got.report.map, true);
      var line = el('p', 'audit-progress');
      reading.replaceChildren(el('h2', null, 'Reading your tables', { id: 'audit-reading-h' }), map.svg, line);
      map.play(line, function () {
        setBusy(false);
        reading.hidden = true;
        showCard(got);
      });
    });
  }

  // The map: tables on an ellipse in the report's order, a line per link. States in words in the legend and the
  // accessible name; the colour only repeats them.
  var STATE = { 'holds': 'hold', 'does not hold': 'fail', 'not checked': 'open' };
  function drawMap(m, animate) {
    var tables = (m && m.tables) || [], links = (m && m.links) || [];
    var W = 360, H = 190, cx = W / 2, cy = H / 2, rx = W / 2 - 52, ry = H / 2 - 22;
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    svg.setAttribute('class', 'audit-map');
    svg.setAttribute('role', 'img');
    var n = { hold: 0, fail: 0, open: 0 };
    links.forEach(function (r) { n[STATE[r.state] || 'open'] += 1; });
    svg.setAttribute('aria-label', 'Map of ' + tables.length + ' tables and ' + links.length + ' links: ' + n.hold + ' hold, ' +
      n.fail + ' do not hold, ' + n.open + ' not checked.');
    var pos = {};
    tables.forEach(function (t, i) {
      var a = -Math.PI / 2 + 2 * Math.PI * i / Math.max(1, tables.length);
      pos[t.name] = [cx + rx * Math.cos(a), cy + ry * Math.sin(a)];
    });
    var gl = document.createElementNS(NS, 'g'), gn = document.createElementNS(NS, 'g');
    svg.appendChild(gl); svg.appendChild(gn);
    var lines = links.map(function (r) {
      var a = pos[r.from], b = pos[r.to];
      if (!a || !b) return null;
      var ln = document.createElementNS(NS, 'line');
      ln.setAttribute('x1', a[0]); ln.setAttribute('y1', a[1]); ln.setAttribute('x2', b[0]); ln.setAttribute('y2', b[1]);
      ln.setAttribute('class', 'audit-l s-wait');
      gl.appendChild(ln);
      return [ln, STATE[r.state] || 'open'];
    });
    var labels = tables.length <= 14;
    var nodes = tables.map(function (t) {
      var g = document.createElementNS(NS, 'g');
      g.setAttribute('class', 'audit-n' + (animate && !still ? ' s-hide' : ''));
      var p = pos[t.name], c = document.createElementNS(NS, 'circle');
      c.setAttribute('cx', p[0]); c.setAttribute('cy', p[1]); c.setAttribute('r', labels ? 6 : 4);
      g.appendChild(c);
      if (labels) {
        var tx = document.createElementNS(NS, 'text');
        tx.setAttribute('x', p[0]); tx.setAttribute('y', p[1] + (p[1] < cy ? -10 : 18));
        tx.setAttribute('text-anchor', 'middle');
        tx.textContent = t.name.length > 16 ? t.name.slice(0, 15) + '…' : t.name;
        g.appendChild(tx);
      }
      gn.appendChild(g);
      return g;
    });
    function paint(i) { var x = lines[i]; if (x) x[0].setAttribute('class', 'audit-l s-' + x[1]); }
    if (!animate) lines.forEach(function (x, i) { paint(i); });
    return {
      svg: svg,
      play: function (line, done) {
        var total = lines.length;
        function said(k) { line.textContent = 'Drawing what I counted: ' + k + ' of ' + total + (total === 1 ? ' link.' : ' links.'); }
        if (!animate || still || !total) {
          nodes.forEach(function (g) { g.setAttribute('class', 'audit-n'); });
          lines.forEach(function (x, i) { paint(i); });
          said(total);
          setTimeout(done, still ? 0 : 300);
          return;
        }
        nodes.forEach(function (g, i) { setTimeout(function () { g.setAttribute('class', 'audit-n'); }, 40 * i); });
        var step = Math.max(40, Math.min(160, 2400 / total)), k = 0;
        said(0);
        setTimeout(function tick() {
          paint(k); k += 1; said(k);
          if (k < total) setTimeout(tick, step); else setTimeout(done, 400);
        }, 40 * nodes.length + 100);
      }
    };
  }

  // ---- 3. The result card
  function showCard(got) {
    var c = got.card;
    var card = el('section', 'audit-card', null, { 'aria-labelledby': 'audit-card-h', tabindex: '-1' });
    var pills = add(el('p', 'audit-pills'), el('span', 'app-phase', 'Draft'), c.sample ? el('span', 'app-mode audit-sample', 'Sample shop') : null);
    add(card, add(el('div', 'audit-top'), el('h2', 'audit-status s-' + c.status.id, c.status.words, { id: 'audit-card-h' }), pills));
    add(card, drawMap(got.report.map, false).svg);
    var nums = el('ul', 'audit-nums', null, { 'aria-label': 'Counted' });
    c.numbers.forEach(function (x) { add(nums, add(el('li'), el('strong', null, x[0]), el('span', null, ' ' + x[1]))); });
    add(card, nums);
    var said = el('ul', 'audit-said');
    c.sentences.forEach(function (t) { add(said, el('li', null, t)); });
    add(card, said);
    var build = el('section', 'audit-build', null, { 'aria-labelledby': 'audit-build-h' });
    add(build, el('h3', null, 'What you can build from this', { id: 'audit-build-h' }));
    var ul = el('ul');
    c.build.forEach(function (b) {
      add(ul, add(el('li', 'b-' + b.state), add(el('span', 'audit-bw'), el('strong', null, b.words), document.createTextNode(' '),
        el('small', null, b.term)), el('span', 'audit-bs', b.said)));
    });
    add(card, add(build, ul));
    var btns = el('div', 'app-chips audit-btns');
    add(btns, button('See the whole audit', '', function () { showReport(got, true); }));
    var bb = button(c.button, 'primary audit-go', function () { buildDry(); }, 'A dry run first: nothing is created');
    var logo = el('img', 'audit-logo', null, { src: '/static/favicon.svg', alt: '', width: '20', height: '20' });
    bb.insertBefore(logo, bb.firstChild);
    add(btns, bb);
    add(card, btns);
    cardBox.replaceChildren(card);
    showReport(got, false);
    live.textContent = c.status.words + '. ' + c.sentences.join(' ');
    var top = document.querySelector('.site-header');      // a sticky header covers the top of the page on a phone
    var sticky = top && getComputedStyle(top).position === 'sticky' ? top.offsetHeight : 0;
    root.style.setProperty('--audit-top', sticky + 'px');
    card.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' });
    card.focus({ preventScroll: true });
  }

  // ---- 4. The report: every section, the print stylesheet, the .md and .json files
  var urls = [];
  function save(name, text, type) {
    var u = URL.createObjectURL(new Blob([text], { type: type }));
    urls.push(u);
    return el('a', 'btn ghost small', 'Download ' + name, { href: u, download: name });
  }
  function table(heads, rows) {
    var t = el('table', 'audit-t');
    var tr = el('tr');
    heads.forEach(function (h) { add(tr, el('th', null, h, { scope: 'col' })); });
    add(t, add(el('thead'), tr));
    var tb = el('tbody');
    rows.forEach(function (r) {
      var row = el('tr');
      r.forEach(function (cell) { add(row, cell instanceof Node ? add(el('td'), cell) : el('td', null, cell)); });
      add(tb, row);
    });
    return add(el('div', 'audit-tw', null, { tabindex: '0', role: 'group', 'aria-label': heads.join(', ') }), add(t, tb));
  }
  function rule(r, words) {
    if (!words) return document.createTextNode(r || '');
    return add(el('details', 'audit-rule'), el('summary', null, r || 'rule'), el('p', 'tiny', words));
  }
  function counted(d) {
    var k = Object.keys(d || {});
    return k.length ? k.map(function (x) { return x.replace(/_/g, ' ') + ' ' + d[x]; }).join(', ') : 'not checked';
  }
  function cols(c) { return (c || []).join(' + '); }
  function showReport(got, open) {
    if (reportBox.firstChild) {
      if (open) { reportBox.hidden = false; reportBox.querySelector('h2').scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' }); }
      return;
    }
    urls.forEach(function (u) { URL.revokeObjectURL(u); }); urls = [];
    var r = got.report, s = r.sections, h = r.head;
    var rep = el('article', 'audit-report', null, { 'aria-labelledby': 'audit-report-h' });
    var place = ['workspace', 'source', 'schema'].filter(function (k) { return h[k]; }).map(function (k) { return h[k]; }).join(' › ');
    add(rep, el('h2', null, r.title + ': ' + place, { id: 'audit-report-h' }), el('p', 'audit-sub', r.subtitle + '. Status: ' + r.status + '.'));
    if (r.sample) add(rep, el('p', 'app-sample-note', r.foot.sample));
    add(rep, el('p', 'muted tiny', 'Checked: ' + h.checked_at + ' · Made: ' + (h.generated_at || '—') + ' · ' + h.engine + ' · ' + h.plan_id));
    var acts = el('div', 'audit-actions');
    var pr = el('button', 'btn ghost small', 'Print or save as PDF', { type: 'button' });
    pr.addEventListener('click', function () { window.print(); });
    add(acts, pr, save(got.file + '.md', got.markdown, 'text/markdown'), save(got.file + '.json', got.json, 'application/json'));
    add(rep, acts);
    var toc = el('nav', 'audit-toc', null, { 'aria-label': 'Sections of the audit' });
    var ol = el('ol');
    add(toc, ol);
    add(rep, toc);
    function section(id, title, kids) {
      add(ol, add(el('li'), el('a', null, title, { href: '#audit-s-' + id })));
      var sec = el('section', 'audit-sec', null, { 'aria-labelledby': 'audit-s-' + id });
      add(sec, el('h3', null, title, { id: 'audit-s-' + id, tabindex: '-1' }));
      kids.forEach(function (k) { add(sec, typeof k === 'string' ? el('p', null, k) : k); });
      add(rep, sec);
    }
    var sm = r.summary;
    section('summary', 'Summary', [el('p', 'audit-status s-' + sm.status.id, sm.status.words + '.'),
      add.apply(null, [el('ul')].concat([sm.sentences.holds, sm.sentences.finding, sm.sentences.needs].map(function (t) { return el('li', null, t); }))),
      'Counted: ' + (sm.sentence || 'not checked'),
      table(['What', 'In everyday words', 'State'], sm.build.map(function (b) { return [b.term, b.words, b.said]; }))]);
    section('sources', 'Where the data is', [table(['Platform', 'Workspace', 'Source', 'Schema', 'Tables read'],
      [[s.sources.platform || '—', s.sources.workspace || '—', s.sources.source || '—', s.sources.schema || '—', String(s.sources.tables)]])]);
    section('tables', 'Tables and roles', [table(['Table', 'Role', 'Subject area', 'Columns', 'Rows counted'],
      s.tables.map(function (t) { return [t.table, t.role, t.area || '—', String(t.columns), String(t.rows)]; }))]);
    section('keys', 'What makes each row unique (keys)', [table(['Table', 'Key', 'Rule', 'State', 'Counted'],
      s.keys.rows.map(function (k) { return [k.table, cols(k.columns), rule(k.rule, k.rule_words), k.state, counted(k.counted)]; })),
      s.keys.without_key.length ? 'Without a key: ' + s.keys.without_key.join(', ') + '.' : null].filter(Boolean));
    section('links', 'Links between tables (relationships)', [table(['From', 'To', 'Rule', 'State', 'Counted'],
      s.links.map(function (x) { return [x.from + '.' + cols(x.columns), x.to + '.' + cols(x.target_columns), rule(x.rule, x.rule_words), x.state, counted(x.counted)]; }))]);
    var d = s.decisions, dl = el('ul');
    d.open.forEach(function (o) { add(dl, el('li', null, o.about + ' (' + o.rule + '): ' + o.why + ' ' + o.evidence.join(' '))); });
    d.questions.forEach(function (q) { add(dl, el('li', null, q.question)); });
    d.unlinked_columns.forEach(function (u) { add(dl, el('li', null, u.table + '.' + u.column + ': no rule links it (' + u.why + '; candidates: ' + u.candidates.join(', ') + ').')); });
    section('decisions', 'What needs a person', [dl.firstChild ? dl : 'Nothing.',
      el('p', 'muted tiny', 'Each is answered in the step-by-step path, at Decide; the audit itself records nothing.')]);
    var tl = el('ul');
    s.totals.rows.forEach(function (t) { add(tl, el('li', null, t.header + '.' + t.amounts.join(', ') + ' over ' + t.line + ' (' + t.join + ', ' + t.rule + ')')); });
    section('totals', 'Totals that a join repeats', [s.totals.rule, 'Counted: ' + s.totals.said + '.', tl.firstChild ? tl : 'None found.']);
    var pl = el('ul');
    s.personal.forEach(function (p) { add(pl, el('li', null, p.table + '.' + p.column + ': ' + p.rule + ' (' + p.what + ')')); });
    section('personal', 'Columns that look like personal data', ['By name and rule only; no value is read or shown.', pl.firstChild ? pl : 'None found.']);
    var nl = el('ul');
    s.not_read.forEach(function (t) { add(nl, el('li', null, t)); });
    section('not_read', 'What was not read or counted', [nl]);
    section('next', 'Next steps', [table(['About', 'Suggested action', 'Owner', 'Status'],
      s.next.map(function (x) { return [x.about, x.action, x.owner || '—', x.status]; }))]);
    add(rep, add(el('footer', 'audit-foot'), el('p', null, r.foot.draft), el('p', null, r.foot.values), el('p', null, r.foot.kept)));
    reportBox.replaceChildren(rep);
    reportBox.hidden = !open;
    if (open) rep.querySelector('h2').scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' });
  }

  // ---- 5. Build from this audit: today's dry run, which writes nothing
  function buildDry() {
    if (busy) return;
    setBusy(true);
    var box = el('section', 'audit-dry', null, { 'aria-labelledby': 'audit-dry-h', tabindex: '-1' });
    add(box, el('h2', null, 'Dry run: what would be built', { id: 'audit-dry-h' }), el('p', 'audit-busy', 'Preparing the dry run of each item. Nothing is created.'));
    dryBox.replaceChildren(box);
    box.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' });
    var asked = onSample ? post(STEP, { sample: true, step: 'dry_run' })
      : post(BUILD, { action: 'dry_run', workspace: chosen.workspace, source: chosen.source, schema: chosen.schema, update: [] });
    asked.then(function (v) {
      setBusy(false);
      box.replaceChildren(el('h2', null, 'Dry run: what would be built', { id: 'audit-dry-h' }));
      if (v.error) { add(box, el('p', 'audit-err', v.error + (v.hint ? ' ' + v.hint : ''))); return; }
      if (v.say) add(box, el('p', 'app-line', v.say));
      if (v.target && v.target.line) add(box, add(el('p'), el('span', 'muted', 'Builds in: '), el('strong', null, v.target.line)));
      var list = el('ul', 'app-items', null, { 'aria-label': 'What the dry run names' });
      (onSample ? v.dry_runs || [] : v.items || []).forEach(function (x) {
        var li = el('li', 'app-item');
        add(li, add(el('div', 'app-item-h'), el('strong', null, x.name), x.label ? el('span', 'muted', x.label) : null,
          el('span', 'app-badge', x.badge || 'Dry run')));
        if (x.line || x.words) add(li, el('p', null, x.line || x.words));
        add(list, li);
      });
      add(box, list);
      add(box, el('p', onSample ? 'app-sample-note' : 'muted', onSample ? (v.sample_line || 'This is the sample shop, not your Fabric: it builds nothing.')
        : 'Create is in the step-by-step path: it shows the dry run there, lists these names once more and asks.'));
      if (!onSample) add(box, add(el('div', 'app-chips'), button('Open the step-by-step path', '', function () { view(false); })));
      box.focus({ preventScroll: true });
    });
  }

  // the print: the report alone (audit.css), with every rule's words open
  window.addEventListener('beforeprint', function () {
    reportBox.querySelectorAll('details.audit-rule').forEach(function (d) { d.open = true; });
  });

  var kept = null;
  try { kept = window.sessionStorage.getItem('kg-audit-view'); } catch (e) { kept = null; }
  view(kept !== 'chat');
  ask({});
})();
