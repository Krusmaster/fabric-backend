/* DBSTART1 (27 December 2026): "My data is not in Fabric yet" on /app. Loaded only while KRUSGRAPH_OUTSIDE_FABRIC is on
   (guided_outside.page_parts). It draws the steps outside_fabric.py answers, one at a time, and holds what a file needs:
   - The export file is read in this browser first (its name, size, number of tables), and nothing of it is sent until
     the person presses the button that says Send. Then it goes to POST /app/api/outside, which plans it and keeps nothing.
   - It stays in this page's memory (`file`), never in the browser's storage, until the tab closes or "Forget the file".
   - The plan is drawn from the server's answer: a problem has a cross and its words, a key that holds a tick and its words.
   - After landing, the place is chosen with the start tool's own steps (POST /app/api/step), the landed tables can be set
     next to the plan, and "Go on with these tables" hands the place to the step-by-step chat.
   Every name comes from a customer's file or schema, so every text is set with textContent, never as markup. */
(function () {
  'use strict';
  var root = document.getElementById('out-root');
  var wrap = root && root.closest('.app-wrap');
  if (!root || !wrap || !document.querySelector('.app-chat')) return;
  var API = root.getAttribute('data-api'), STEP = root.getAttribute('data-step'), LABEL = root.getAttribute('data-label');
  var MAX = Number(root.getAttribute('data-max')), MAX_COUNTS = Number(root.getAttribute('data-max-counts'));
  var EXPORT = 'krusgraph-export.json', COUNTS = 'krusgraph-counts.txt';
  var ENGINE = { sqlserver: 'SQL Server', postgres: 'PostgreSQL' };

  var file = null, counts = null, schema = null, plan = null, system = null, place = null;   // this page's memory only
  var trail = [], busy = false, urls = [];

  function el(tag, cls, text, attrs) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function add(n) { for (var i = 1; i < arguments.length; i++) if (arguments[i]) n.appendChild(arguments[i]); return n; }
  function button(label, cls, act, hint) {
    var b = el('button', 'app-chip' + (cls ? ' ' + cls : ''), null, { type: 'button' });
    add(b, el('span', null, label), hint ? el('small', null, hint) : null);
    b.addEventListener('click', function () { if (!busy) act(b); });
    return b;
  }
  function row() { var d = el('div', 'app-chips'); for (var i = 0; i < arguments.length; i++) if (arguments[i]) d.appendChild(arguments[i]); return d; }
  function many(n, one, more) { return n.toLocaleString('en-GB') + ' ' + (n === 1 ? one : more); }
  function link(label, url) {
    var a = el('a', null, label, { href: url });
    if (!/^https:\/\//.test(url)) return el('span', null, label);
    if (url.indexOf(window.location.origin + '/') !== 0) { a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener'); }
    return a;
  }
  function post(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
        if (r.status === 413) return { error: 'The files are too large to send together.', hint: 'Export one schema at a time; the script says how.' };
        return r.json().catch(function () { return { error: 'The answer could not be read (status ' + r.status + ').', hint: 'Try again in a moment.' }; });
      }).catch(function () { return { error: 'Krusgraph could not be reached.', hint: 'Try again in a moment.' }; });
  }

  // ---- the way in, above the chat, and the frame
  var bar = el('div', 'out-bar');
  var open = el('button', 'btn ghost small', LABEL, { type: 'button', 'aria-controls': 'out-root', 'aria-expanded': 'false' });
  add(bar, el('span', 'out-bar-t', 'Tables in a database or in files?'), open);
  wrap.insertBefore(bar, wrap.firstChild);
  root.hidden = false;
  root.setAttribute('role', 'region');
  root.setAttribute('aria-labelledby', 'out-h');
  var head = add(el('div', 'out-head'), add(el('div'), el('h1', null, LABEL, { id: 'out-h' }),
    el('p', 'muted tiny', 'Nothing is sent before you press a button that says so. Nothing is created here.')));
  var leave = el('button', 'btn ghost small', 'Back to my Fabric data', { type: 'button' });
  add(head, leave);
  var path = el('ol', 'out-path', null, { 'aria-label': 'The way into Fabric' });
  var kept = el('div', 'out-kept', null, { hidden: '' });
  var card = el('section', 'out-card', null, { 'aria-labelledby': 'out-q' });
  var live = el('p', 'visually-hidden', null, { role: 'status', 'aria-live': 'polite' });
  add(root, head, path, kept, card, live);
  function show(on) {
    wrap.classList.toggle('out-mode', on);
    open.setAttribute('aria-expanded', on ? 'true' : 'false');
    if (on) { if (!trail.length) go('outside'); else focusQ(); } else open.focus();
  }
  open.addEventListener('click', function () { show(true); });
  leave.addEventListener('click', function () { show(false); });

  var STAGES = ['Where it is', 'Plan', 'Land', 'In Fabric'];
  function stage(i) {
    path.replaceChildren();
    STAGES.forEach(function (t, k) {
      add(path, el('li', k === i ? 'now' : k < i ? 'done' : '', t, k === i ? { 'aria-current': 'step' } : {}));
    });
  }
  function keptDraw() {
    kept.replaceChildren();
    kept.hidden = !file;
    if (!file) return;
    add(kept, el('p', null, 'In this tab: ' + file.name + (counts ? ' and ' + counts.name : '') + (counts ? '. They go' : '. It goes') + ' when you close the tab.'),
      button('Forget the file', '', function () {
        file = counts = schema = plan = null;
        keptDraw();
        live.textContent = 'The file is forgotten.';
        go(system ? 'outside:' + system + ':plan' : 'outside');
      }));
  }

  // ---- one card at a time: a heading that takes the focus, then what it says
  var q = null;
  function start(title, i) {
    urls.forEach(function (u) { URL.revokeObjectURL(u); });
    urls = [];
    stage(i);
    card.replaceChildren();
    q = el('h2', null, title, { id: 'out-q', tabindex: '-1' });
    add(card, q);
  }
  function focusQ() {
    if (!q) return;
    q.focus({ preventScroll: true });
    var top = root.getBoundingClientRect().top;
    if (top < 0) root.scrollIntoView({ block: 'start' });
  }
  function setBusy(on, words) {
    busy = on;
    card.setAttribute('aria-busy', on ? 'true' : 'false');
    if (words) live.textContent = words;
    root.classList.toggle('busy', on);
  }
  function problem(v, again) {
    var p = el('div', 'out-problem', null, { role: 'alert' });
    add(p, el('p', null, '✕ ' + v.error), v.hint ? el('p', null, v.hint) : null);
    if (again) add(p, row(button('Try again', '', again)));
    return p;
  }
  function backRow(here, first) {                 // `here`: back to the step this screen came from, not to the one before it
    if (trail.length < 2) return null;
    return row(button('Back', 'out-back', function () { if (first) first(); if (!here) trail.pop(); go(trail.pop()); }));
  }

  function save(name, text, type, label) {
    var u = URL.createObjectURL(new Blob([text], { type: type || 'text/plain;charset=utf-8' }));
    urls.push(u);
    return el('a', 'btn ghost small out-save', label || 'Download ' + name, { href: u, download: name });
  }
  var ids = 0;
  // a text to copy: a region of its own that scrolls and can be reached with the keyboard
  function copyBox(title, text, label, extra) {
    var id = 'out-c' + (++ids), box = el('div', 'out-copy');
    var pre = el('pre', null, text, { tabindex: '0', role: 'region', 'aria-labelledby': id });
    var b = el('button', 'btn ghost small', label, { type: 'button' });
    b.addEventListener('click', function () {
      function done() { b.textContent = 'Copied'; live.textContent = title + ': copied.'; setTimeout(function () { b.textContent = label; }, 2500); }
      function mark() {
        var r = document.createRange(); r.selectNodeContents(pre);
        var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); pre.focus();
        live.textContent = 'The text is marked. Copy it with your keyboard.';
      }
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, mark); else mark();
    });
    var acts = el('div', 'out-acts');
    add(acts, b);
    (extra || []).forEach(function (x) { add(acts, x); });
    return add(box, el('h3', null, title, { id: id }), pre, acts);
  }
  function details(title, inside) { return add(el('details', 'out-more'), el('summary', null, title), inside); }

  // ---- a step of the path, as the server answers it
  function reached(step) {                       // a step that was passed before is gone back to, so Back never repeats a screen
    if (trail.indexOf(step) >= 0) trail = trail.slice(0, trail.indexOf(step));
    trail.push(step);
  }
  function go(step) {
    setBusy(true);
    return post(API, { action: 'step', step: step }).then(function (v) {
      setBusy(false);
      if (v.error) { start('That did not work', 0); add(card, problem(v, function () { go(step); })); focusQ(); return; }
      reached(step);
      draw(v, step);
      focusQ();
    });
  }
  function lines(v, cls) {
    (v.lines || []).forEach(function (t) { add(card, el('p', cls || null, t)); });
  }
  function choices(v) {
    if (!v.choices || !v.choices.length) return;
    var d = el('div', 'app-chips out-choices');
    v.choices.forEach(function (c) { add(d, button(c.label, c.selected ? 'primary' : '', function () { go(c.step); }, c.hint)); });
    add(card, d);
  }
  function links(v) {
    if (!v.links || !v.links.length) return;
    var ul = el('ul', 'out-links');
    v.links.forEach(function (l) { add(ul, add(el('li'), link(l.label, l.url))); });
    add(card, ul);
  }
  function scriptBox(s) {
    var d = copyBox('The script: ' + s.file, s.sql, 'Copy the script', [save(s.file, s.sql)]);
    return add(d, el('p', 'muted tiny out-sha', 'SHA-256: ' + s.sha256));
  }
  function draw(v, step) {
    var part = step.split(':')[2] || '', at = { export: 1, plan: 1, count: 1, local: 1, land: 2 }[part] || 0;
    if (v.system && v.system !== system) {         // another database: the file of the first one does not follow
      system = v.system;
      file = counts = schema = plan = null;
      keptDraw();
    }
    if (['other', 'files', 'databricks', 'snowflake'].indexOf(v.system) >= 0) at = 2;
    if (v.stage === 'outside_plan') { if (plan && file) drawPlan(); else filePick(); return; }
    if (v.stage === 'outside_count') { countStep(); return; }
    start(v.say, at);
    lines(v);
    if (v.note) add(card, copyBox(v.note.title, v.note.text, 'Copy the note', v.script ? [save(v.script.file, v.script.sql)] : []));
    if (v.script) add(card, details('Read the script first', scriptBox(v.script)));
    (v.commands || []).forEach(function (c) { add(card, copyBox(c.title, c.text, 'Copy')); });
    if (v.count_commands) add(card, details(v.count_commands.title, copyBox(v.count_commands.title, v.count_commands.text, 'Copy')));
    if (v.landing) landing(v.landing);
    links(v);
    choices(v);
    var next = null;
    if (v.stage === 'outside_export') next = button('I have the file', 'primary', function () { go('outside:' + system + ':plan'); });
    else if (v.stage === 'outside_local') next = button('Next: land the tables', 'primary', function () { go('outside:' + system + ':land'); });
    else if (at === 2) next = button(v.system === 'files' ? 'The files are tables in Fabric now' : 'The tables are in Fabric now', 'primary', landed);
    if (next) add(card, row(next));
    add(card, backRow());
  }
  function landing(x) {
    if (plan) {
      var n = {};
      plan.tables.forEach(function (t) { n[t.lands.how] = (n[t.lands.how] || 0) + 1; });
      add(card, el('p', 'out-from', 'Your plan says: ' + Object.keys(n).map(function (k) { return k + ' for ' + n[k]; }).join('; ') + '.'));
    }
    x.routes.forEach(function (r) {
      var s = add(el('section', 'out-route'), el('h3', null, r.title), el('p', null, r.what + '.'));
      if (r.needs.length) {
        var ul = el('ul');
        r.needs.forEach(function (w) { add(ul, add(el('li'), el('span', null, w.what), el('small', null, w.who.charAt(0).toUpperCase() + w.who.slice(1)))); });
        add(s, el('p', 'out-lab', 'It needs'), ul);
      }
      if (r.page) add(s, add(el('p'), link(r.title + ' on Microsoft Learn', r.page)));
      add(card, s);
    });
    function list(items) { var ul = el('ul'); items.forEach(function (t) { add(ul, el('li', null, t)); }); return ul; }
    if (x.limits.length) add(card, details('Limits to know', list(x.limits.map(function (l) { return l.what + '.'; }))));
    if (x.ask.length) add(card, details('Questions to settle first', list(x.ask)));
  }

  // ---- the files: read here first, sent only on the button
  function size(n) { return n < 1024 ? n + ' bytes' : n < 1048576 ? Math.round(n / 1024) + ' KB' : (n / 1048576).toFixed(1) + ' MB'; }
  function readFile(f, max, done) {
    if (f.size > 2 * max + 2) { done({ error: 'The file is larger than ' + size(max) + '.', hint: 'Nothing was sent. Export one schema at a time; the script says how.' }); return; }
    f.arrayBuffer().then(function (b) {
      var u = new Uint8Array(b), t;
      try {
        t = u[0] === 0xFF && u[1] === 0xFE ? new TextDecoder('utf-16le').decode(b)
          : u[0] === 0xFE && u[1] === 0xFF ? new TextDecoder('utf-16be').decode(b) : new TextDecoder('utf-8', { fatal: true }).decode(b);
      } catch (e) {
        done({ error: 'The letters in this file cannot be read safely.', hint: 'Nothing was sent. Run the script again exactly as the note says, so that it writes UTF-8.' });
        return;
      }
      if (new Blob([t]).size > max) { done({ error: 'The file is larger than ' + size(max) + '.', hint: 'Nothing was sent. Export one schema at a time; the script says how.' }); return; }
      done({ name: f.name, size: f.size, text: t });
    }, function () { done({ error: 'The file could not be opened.', hint: 'Nothing was sent.' }); });
  }
  function checkExport(x) {
    var d = null;
    try { d = JSON.parse(x.text.replace(/^\ufeff/, '')); } catch (e) { /* said below */ }
    if (!d || d.format !== 'krusgraph-db-export' || !Array.isArray(d.tables)) {
      return { error: 'This is not the file the script printed.', hint: 'Nothing was sent. Choose ' + EXPORT + ', unchanged.' };
    }
    if (d.engine !== system) {
      return { error: 'This file is from ' + (ENGINE[d.engine] || 'another database') + ', and you chose ' + ENGINE[system] + '.', hint: 'Nothing was sent. Choose the other database, or the other file.' };
    }
    var names = {};
    d.tables.forEach(function (t) { if (t && typeof t.table_schema === 'string') names[t.table_schema] = 1; });
    x.tables = d.tables.length; x.database = typeof d.database === 'string' ? d.database : ''; x.schemas = Object.keys(names).length;
    return x;
  }
  function checkCounts(x) {
    if (x.text.indexOf('krusgraph-count-1|') >= 0) return { error: 'This result is from an earlier version of the counting script.', hint: 'Nothing was sent. Send the note and the script on this page again, and choose the new result.' };
    return x.text.indexOf('krusgraph-count-') >= 0 ? x : { error: 'This is not the result of the counting script.', hint: 'Nothing was sent. Choose ' + COUNTS + ', unchanged.' };
  }
  function together(all) {                       // several results as one text, one after the other
    if (all.length < 2) return all[0];
    return { name: all.map(function (x) { return x.name; }).join(', '), text: all.map(function (x) { return x.text; }).join('\n'),
      size: all.reduce(function (n, x) { return n + x.size; }, 0) };
  }
  function pick(label, accept, max, check, taken, several) {
    var id = 'out-f' + (++ids), box = el('div', 'out-pick');
    var input = el('input', null, null, { type: 'file', id: id, accept: accept });
    if (several) input.multiple = true;
    var said = el('div', 'out-said', null, { 'aria-live': 'polite' });
    input.addEventListener('change', function () {
      var list = Array.prototype.slice.call(input.files || []), read = [];
      said.replaceChildren();
      if (!list.length) { taken(null, said); return; }
      (function next() {
        readFile(list[read.length], max, function (x) {
          x = x.error ? x : check(x);
          if (x.error) { taken(null, said); add(said, problem(x)); return; }
          read.push(x);
          if (read.length < list.length) next(); else taken(together(read), said);
        });
      })();
    });
    return add(box, el('label', null, label, { for: id }), input, said);
  }
  function sentAndKept(more) {
    var dl = el('dl', 'out-dl');
    [['What is sent', 'The text of the file' + (more ? 's' : '') + ' you choose, when you press Send. Until then only this browser reads it.'],
      ['What is in it', more || 'Names of schemas, tables and columns, types, keys, and row counts the database estimates. No rows.'],
      ['What is kept', 'Nothing at Krusgraph: the plan is made in memory and the file is dropped. This tab keeps the file until you close it or press Forget the file.']
    ].forEach(function (x) { add(dl, el('dt', null, x[0]), el('dd', null, x[1])); });
    return dl;
  }
  function peek(x) {
    var cut = x.text.length > 20000;
    return details('See what will be sent', el('pre', 'out-peek', x.text.slice(0, 20000) + (cut ? '\n… (the first 20,000 of ' + x.text.length.toLocaleString('en-GB') + ' characters)' : ''),
      { tabindex: '0', role: 'region', 'aria-label': 'The first part of ' + x.name }));
  }
  function filePick() {
    start('Choose the file, and I make the plan.', 1);
    add(card, el('p', null, 'The plan says what identifies a row in each table, how the tables connect, and how each table can get into Fabric.'));
    add(card, sentAndKept());
    var chosen = null, send = button('Send and plan', 'primary', function () { file = chosen || file; counts = null; schema = null; keptDraw(); makePlan(); });
    send.disabled = !file;
    add(card, pick('The export file, ' + EXPORT, '.json,.txt,application/json,text/plain', MAX, checkExport, function (x, said) {
      chosen = x; send.disabled = !x && !file;
      if (!x) return;
      add(said, el('p', null, '✓ ' + x.name + ', ' + size(x.size) + ': ' + many(x.tables, 'table or view', 'tables and views') + ' in ' + many(x.schemas, 'schema', 'schemas') + (x.database ? ' of ' + x.database : '') + '. Not sent yet.'), peek(x));
    }));
    if (file) add(card, el('p', 'muted', file.name + ' is still in this tab.'));
    add(card, row(send, button('Do it on my own computer instead', '', function () { go('outside:' + system + ':local'); }, 'The file stays with you')), backRow());
  }

  // ---- the plan
  function body(action, more) {
    var b = { action: action, system: system, export: file.text };
    if (counts) b.counts = counts.text;
    if (schema) b.schema = schema;
    Object.keys(more || {}).forEach(function (k) { b[k] = more[k]; });
    return b;
  }
  function askSchema(list, then) {
    start('The file has several schemas. Which one shall I plan?', 1);
    add(card, el('p', null, 'A schema is a group of tables. I plan one at a time; you can come back for the next.'));
    var d = el('div', 'app-chips out-choices');
    list.forEach(function (s) { add(d, button(s.name, '', function () { schema = s.name; then(); }, many(s.tables, 'table or view', 'tables and views'))); });
    add(card, d, backRow(true));
    focusQ();
  }
  function waiting(words) {
    setBusy(true, words);
    add(card, el('p', 'out-wait', words));
  }
  function makePlan() {
    waiting('Reading the file and making the plan.');
    post(API, body('plan')).then(function (v) {
      setBusy(false);
      if (v.choose_schema) { askSchema(v.choose_schema, makePlan); return; }
      if (v.error) { start('The plan was not made', 1); add(card, problem(v, makePlan), backRow(true, function () { counts = null; keptDraw(); })); focusQ(); return; }
      plan = v.plan;
      reached('outside:' + system + ':plan');
      drawPlan();
    });
  }
  var MARK = { holds: ['✓', 'Holds'], broken: ['✕', 'Broken'], not_counted: ['–', 'Not counted'] };
  function pill(state) { return el('span', 'out-pill s-' + state, MARK[state][0] + ' ' + MARK[state][1]); }
  function drawPlan() {
    var p = plan;
    start('The plan for ' + p.schema + (p.database ? ' in ' + p.database : ''), 1);
    add(card, el('p', 'out-dry', 'A dry run: nothing is created or moved.'));
    var nums = el('ul', 'out-nums', null, { 'aria-label': 'In the plan' });
    [[p.counts.tables, 'table', 'tables'], [p.counts.keys, 'key', 'keys'], [p.counts.links, 'link', 'links']].forEach(function (x) {
      add(nums, add(el('li'), el('strong', null, x[0]), el('span', null, ' ' + (x[0] === 1 ? x[1] : x[2]))));
    });
    add(card, nums);
    if (p.incomplete) add(card, problem({ error: 'Tables may be missing from the file.', hint: 'The login that ran the script has no VIEW DEFINITION on the database. Ask the administrator to run it with a login that has.' }));
    add(card, el('p', null, p.says));
    if (p.broken.length) {
      var b = add(el('section', 'out-problem'), el('h3', null, '✕ ' + many(p.broken.length, 'thing to decide', 'things to decide')));
      var bl = el('ul');
      p.broken.forEach(function (t) { add(bl, el('li', null, t)); });
      add(card, add(b, bl, el('p', null, 'Repair each in the source, or land it as it is and leave that key or link out.')));
    }
    var out = el('div', 'out-acts');
    add(card, row(button('Next: land the tables', 'primary', function () { go('outside:' + system + ':land'); }),
      button(p.result === 'none' ? 'Count before the move' : 'Count again', '', function () { go('outside:' + system + ':count'); }, 'Optional; it reads the tables'),
      place ? button('Compare with the landed tables', '', compare) : null,
      file.schemas > 1 ? button('Plan another schema', '', function () { counts = null; schema = null; plan = null; keptDraw(); makePlan(); }) : null));
    function why(x) {                             // once something is counted: why this one is not
      return p.result !== 'none' && x.state === 'not_counted' && x.says ? el('small', 'out-why', x.says + '.') : null;
    }
    // the tables
    var ul = el('ul', 'out-list');
    p.tables.forEach(function (t) {
      var li = el('li'), n = t.rows !== null ? many(t.rows, 'row counted', 'rows counted') : t.estimated !== null ? 'about ' + many(t.estimated, 'row', 'rows') + ', estimated' : '';
      add(li, add(el('p', 'out-n'), el('strong', null, t.name), el('small', null, ' ' + (t.kind === 'table' ? '' : t.kind + (n ? ', ' : '')) + n)));
      if (t.key) add(li, add(el('p'), el('span', 'out-lab', 'Key: '), el('span', null, t.key.columns.join(' + ') + ' '), pill(t.key.state), el('small', null, ' ' + t.key.by)), why(t.key));
      else if (t.kind === 'table') add(li, el('p', null, 'No key found: a person says what identifies a row.'));
      add(li, add(el('p'), el('span', 'out-lab', 'Into Fabric: '), el('span', null, t.lands.how)));
      var w = el('div');
      if (t.lands.why) add(w, el('p', null, t.lands.why.charAt(0).toUpperCase() + t.lands.why.slice(1) + '.'));
      if (t.notes.length) { var nl = el('ul'); t.notes.forEach(function (x) { add(nl, el('li', null, x)); }); add(w, nl); }
      if (t.lands.page) add(w, add(el('p'), link('The rule on Microsoft Learn', t.lands.page)));
      add(li, details('Why, for ' + t.name, w));
      add(ul, li);
    });
    if (p.more.tables) add(ul, el('li', null, 'And ' + p.more.tables + ' more in the report.'));
    add(card, details('Each table: its key, and its way into Fabric', ul));
    // the links
    if (p.links.length) {
      var ll = el('ul', 'out-list');
      p.links.forEach(function (x) {
        add(ll, add(el('li'), add(el('p', 'out-n'), el('strong', null, x.source), el('span', null, ' (' + x.source_cols.join(', ') + ') → '), el('strong', null, x.target)),
          add(el('p'), pill(x.state), el('small', null, ' ' + x.by)), why(x)));
      });
      if (p.more.links) add(ll, el('li', null, 'And ' + p.more.links + ' more in the report.'));
      add(card, details('How the tables connect: ' + many(p.counts.links, 'link', 'links'), ll));
    }
    var hand = p.by_hand.concat(p.findings);
    if (hand.length) { var hl = el('ul'); hand.forEach(function (t) { add(hl, el('li', null, t)); }); add(card, details('Good to know', hl)); }
    add(card, out);
    var rep = el('button', 'btn ghost small', 'Make the plan as a file', { type: 'button' });
    rep.addEventListener('click', function () {
      if (busy) return;
      setBusy(true, 'Making the files.');
      post(API, body('report')).then(function (v) {
        setBusy(false);
        if (v.error) { add(card, problem(v)); return; }
        out.replaceChildren();
        v.files.forEach(function (f) { add(out, save(f.name, f.text)); });
        out.firstChild.focus();
        live.textContent = 'The files are ready to download.';
      });
    });
    add(out, rep);
    add(card, backRow());
    focusQ();
  }

  // ---- the optional count: the script made from the plan, then its result with the export
  function countStep() {
    if (!plan || !file) { trail.pop(); go('outside:' + system + ':plan'); return; }
    start('Do the keys and links hold? Count before the move.', 1);
    add(card, el('p', null, 'This is optional. The script is made for your tables. Unlike the first, it reads the tables from end to end, so the database administrator decides when, and which tables.'),
      el('p', null, 'It gives back numbers only, for example: 7 of 500 orders point at a customer that is not there.'));
    var s = plan.count_script, extra = [save(s.file, s.sql)];
    s.apart.forEach(function (x) { extra.push(save(x.file, x.sql)); });
    add(card, copyBox(plan.count_note.title, plan.count_note.text, 'Copy the note', extra));
    if (s.tried) add(card, el('p', 'muted tiny', 'Krusgraph has run this kind of script: ' + s.tried + '.'));
    if (s.apart.length) add(card, el('p', null, 'The largest tables have a file each: each gives a result of its own, and you can choose all the results at once below.'));
    add(card, details('Read the script first', copyBox('The script: ' + s.file, s.sql, 'Copy the script')));
    add(card, el('h3', null, 'When you have the result'), sentAndKept('The export again, and the counting result: part numbers and whole numbers. No names and no values from a row.'));
    var chosen = null, send = button('Send both and plan again', 'primary', function () { counts = chosen; keptDraw(); makePlan(); });
    send.disabled = true;
    add(card, pick('The result, ' + COUNTS, '.txt,text/plain', MAX_COUNTS, checkCounts, function (x, said) {
      chosen = x; send.disabled = !x;
      if (x) add(said, el('p', null, '✓ ' + x.name + ', ' + size(x.size) + '. Not sent yet.'), peek(x));
    }, true));
    add(card, row(send, button('Skip the count: land the tables', '', function () { go('outside:' + system + ':land'); })), backRow());
  }

  // ---- after landing: where the tables are (the start tool's own steps), the comparison, and the usual path
  function landed() { trail.push(trail[trail.length - 1]); choosePlace({ step: 'workspace' }); }
  function choosePlace(args) {
    setBusy(true, 'Reading the names in your Fabric.');
    post(STEP, args).then(function (v) {
      setBusy(false);
      start('Where in Fabric are the tables now?', 3);
      if (v.error || v.stopped) { add(card, problem({ error: v.error || v.stopped, hint: v.hint || v.say }, function () { choosePlace(args); }), backRow()); focusQ(); return; }
      var c = v.chosen || {}, at = ['workspace', 'source', 'schema'].filter(function (k) { return c[k]; }).map(function (k) { return c[k]; });
      if (at.length === 3 && !(v.choices || []).length) { place = { workspace: c.workspace, source: c.source, fabric_schema: c.schema }; there(); return; }
      if (at.length) add(card, el('p', 'out-n', at.join(' › ')));
      add(card, el('p', null, 'Choose the ' + (v.stage === 'source' ? 'lakehouse, warehouse or mirrored database' : v.stage || 'place') + '.'));
      var d = el('div', 'app-chips out-choices');
      (v.choices || []).forEach(function (x) {
        var b = button(x.label, x.selected ? 'suggested' : '', function () {
          var a = x.arguments || {};
          if (a.workspace && a.source && a.schema) { place = { workspace: a.workspace, source: a.source, fabric_schema: a.schema }; there(); } else choosePlace(a);
        }, x.disabled || x.hint);
        if (x.disabled) b.disabled = true;
        add(d, b);
      });
      if (!(v.choices || []).length) add(card, problem({ error: v.choices_error || 'There is nothing to choose here.', hint: v.say }));
      add(card, d, row(at.length ? button('Start over', '', function () { choosePlace({ step: 'workspace' }); }) : null), backRow());
      focusQ();
    });
  }
  function there() {
    start('The tables are here', 3);
    add(card, el('p', 'out-n', place.workspace + ' › ' + place.source + ' › ' + place.fabric_schema + ' ✓'));
    var can = !!plan && !!file;
    if (can) add(card, el('p', null, 'I can set them next to the plan from before the move: which tables arrived, and whether each key and link holds in Fabric. The file in this tab is sent again, and the tables are counted with your own sign-in.'));
    add(card, el('p', null, 'Going on opens the step-by-step path with these tables. Nothing is created until you say yes there.'));
    add(card, row(can ? button('Send and compare', 'primary', compare) : null, onButton(!can),
      button('Choose another place', '', function () { choosePlace({ step: 'workspace' }); })), backRow());
    focusQ();
  }
  function onButton(primary) {
    return button('Go on with these tables', primary ? 'primary' : '', function () {
      setBusy(true, 'Opening the step-by-step path.');
      post(API, { action: 'go', workspace: place.workspace, source: place.source, fabric_schema: place.fabric_schema }).then(function (v) {
        setBusy(false);
        if (v.error) { add(card, problem(v)); return; }
        window.location.assign('/app');
      });
    });
  }
  var before = null;
  function compare() {
    waiting('Counting the landed tables with your sign-in.');
    var more = { workspace: place.workspace, source: place.source, fabric_schema: place.fabric_schema };
    if (before) more.before = before.text;
    post(API, body('compare', more)).then(function (v) {
      setBusy(false);
      if (v.choose_schema) { askSchema(v.choose_schema, compare); return; }
      if (v.error) { start('The comparison was not made', 3); add(card, problem(v, compare), row(onButton(false)), backRow()); focusQ(); return; }
      drawCompare(v.compare);
    });
  }
  function drawCompare(c) {
    var bad = c.items.filter(function (x) { return x.state === 'broken'; }), t = c.tables;
    start(t.missing.length || bad.length ? 'Landed, with something to look at' : 'The landed tables match the plan', 3);
    add(card, el('p', 'out-n', c.place.workspace + ' › ' + c.place.source + ' › ' + c.place.fabric_schema));
    var nums = el('ul', 'out-nums', null, { 'aria-label': 'Compared' });
    [[t.landed + ' of ' + t.planned, 'tables arrived'], [c.state.holds, c.state.holds === 1 ? 'key or link holds' : 'keys and links hold'], [c.state.broken, 'broken'], [c.state.not_counted, 'not counted']].forEach(function (x) {
      add(nums, add(el('li'), el('strong', null, x[0]), el('span', null, ' ' + x[1])));
    });
    add(card, nums);
    if (t.missing.length) {
      var ml = el('ul');
      t.missing.forEach(function (x) { add(ml, el('li', null, x)); });
      add(card, add(el('section', 'out-problem'), el('h3', null, '✕ ' + many(t.missing.length, 'table is not in Fabric', 'tables are not in Fabric')), ml));
    }
    function counted(items) {
      var ul = el('ul', 'out-list');
      items.forEach(function (x) {
        add(ul, add(el('li'), el('p', 'out-n', x.name), add(el('p'), pill(x.state), el('small', null, ' ' + x.says + (x.before ? '. Before the move: ' + x.before + '.' : '')))));
      });
      return ul;
    }
    if (bad.length) add(card, add(el('section', 'out-sec'), el('h3', null, 'Broken in Fabric'), counted(bad)));
    add(card, row(onButton(true), button('Choose another place', '', function () { choosePlace({ step: 'workspace' }); })));
    var rest = c.items.filter(function (x) { return x.state === 'not_counted'; }).concat(c.items.filter(function (x) { return x.state === 'holds'; }));
    if (rest.length) add(card, details('What holds, and what was not counted', counted(rest)));
    if (c.more) add(card, el('p', 'muted tiny', 'And ' + c.more + ' more keys and links that are not shown here.'));
    if (c.totals) {
      var tl = el('ul');
      (c.totals.differences.length ? c.totals.differences : ['No difference in rows, keys, links or totals.']).forEach(function (x) { add(tl, el('li', null, x)); });
      add(card, add(el('section', c.totals.differences.length ? 'out-problem' : 'out-sec'), el('h3', null, c.totals.differences.length ? '✕ ' + many(c.totals.differences.length, 'difference', 'differences') + ' in the numbers' : '✓ The numbers are the same'), tl));
    } else if (plan) {
      var w = el('div'), chosen = null, send = button('Send and compare the totals', '', function () { before = chosen; compare(); });
      send.disabled = true;
      add(w, el('p', null, 'The database administrator runs this query in the source. It reads the tables. Save the result as a CSV file with the columns metric and value.'),
        add(el('div', 'out-acts'), save(plan.after_query.file, plan.after_query.sql)),
        pick('The result, a CSV file', '.csv,.txt,text/csv,text/plain', MAX_COUNTS, function (x) { return x; }, function (x, said) {
          chosen = x; send.disabled = !x;
          if (x) add(said, el('p', null, '✓ ' + x.name + ', ' + size(x.size) + '. Not sent yet.'));
        }), row(send));
      add(card, details('Compare rows and totals too', w));
    }
    add(card, el('p', 'muted tiny', 'Equal numbers do not mean that every value is equal.'));
    add(card, backRow());
    focusQ();
  }
})();
