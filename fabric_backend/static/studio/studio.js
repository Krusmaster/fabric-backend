/* VL4c (14 December 2026, experimental): the studio view in /app, read-only. Loaded only while KRUSGRAPH_STUDIO_VIEW
   is on (guided_studio.page_parts). It draws the studio state that POST /app/api/studio answers and computes nothing:
   every state, word, count and next step is a field of that JSON. The list is the page; on a wide screen CSS lays the
   same list out as a map. Names come from a customer's schema, so everything is set as text, never as markup.
   Every button here reads: Chat | Map, Read again, As list, a stage's evidence, Show definition. A stage's next step is
   a button that goes to it in the chat (APPGAP4, VL4d) and takes no step itself. Without this script, or when the state
   cannot be read, the chat is as before.
   VL6 (15 December 2026, experimental): with KRUSGRAPH_STUDIO_SPLIT on as well (data-split="1"), from 1100 px wide the
   chat sits on the left and the map on the right, both shown; the map is read again after every step the chat takes
   (a new entry in the chat's log), and "What was counted" shows the keys and links that hold or fail with the rule that
   produced each, from the state's own checks (the view counts nothing). Below 1100 px the Chat | Map tabs stay; with
   the agent pane on as well (agent.js, loaded first), they are one control of three: Guided path | Ask the data agent |
   Map, and the chat column's own two tabs are shown only in the split view. "What was counted" is a disclosure, open
   while a key or link fails or was not counted, closed when every one holds.
   APFEAT1: each stage says which mascot looks after it, by its id, as VL5's colours do (studio.css): Onto the Source,
   the Plan and Lineage, the Thinker the Decisions and the Dry runs, the Builder the Built items and the Read-back. The
   name is text; the figure is the site's own still picture (static/mascots), decoration, hidden with the mascots off. */
(function () {
  'use strict';
  var root = document.getElementById('studio-root');
  var chat = document.querySelector('.app-chat');
  if (!root || !chat) return;
  var API = root.getAttribute('data-api') || '/app/api/studio';
  var SPLIT = root.getAttribute('data-split') === '1';                       // VL6
  var wide = SPLIT && window.matchMedia ? window.matchMedia('(min-width: 1100px)') : null;
  var wrap = chat.parentNode;
  var broken = false;                                                       // the state could not be read: no split
  function splitNow() { return !!(wide && wide.matches) && !broken; }
  var KEY = 'krusgraph.studio.aslist';
  var state = null;
  var shown = {};

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
    return parent;
  }
  // APPOL4 (4): a time the state gives in ISO form ("2026-12-19T01:34Z") is drawn in words, "19 December 2026, 01:34
  // UTC", in a <time> whose datetime keeps the ISO value for a machine; a value in another form is drawn as it came.
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  function timeEl(iso) {
    var m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)(?::\d\d(?:\.\d+)?)?(?:Z|\+00:00)$/.exec(String(iso || ''));
    var ok = m && MONTHS[Number(m[2]) - 1];
    var t = el('time', null, ok ? Number(m[3]) + ' ' + MONTHS[Number(m[2]) - 1] + ' ' + m[1] + ', ' + m[4] + ':' + m[5] + ' UTC' : iso);
    if (ok) t.setAttribute('datetime', String(iso));
    return t;
  }
  // a sentence with a time in it: the words before, the <time> (when there is one), the words after
  function timed(p, before, iso, after) {
    p.replaceChildren(document.createTextNode(before));
    if (iso) p.appendChild(timeEl(iso));
    p.appendChild(document.createTextNode(after));
    return p;
  }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
  function store(get, value) {
    try {
      if (get) return window.localStorage.getItem(KEY) === '1';
      window.localStorage.setItem(KEY, value ? '1' : '0');
    } catch (e) { /* a private window: the choice is not kept */ }
    return false;
  }
  function post(body) {
    return fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body) }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok && !j.error) j.error = 'The map could not be read.'; return j; });
    });
  }

  // ---- the frame: Chat | Map, the map's header, the live region, the list
  var bar = el('div', 'studio-bar');
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'View');
  var bChat = el('button', 'btn ghost small studio-tab', 'Chat');
  var bMap = el('button', 'btn ghost small studio-tab', 'Map');
  bChat.type = bMap.type = 'button';
  var AG = window.KrusgraphAgent || null;                                    // VL6: the agent pane, one control of three
  var bAsk = null;
  if (AG) {
    bChat.textContent = 'Guided path';
    bAsk = el('button', 'btn ghost small studio-tab', 'Ask the data agent');
    bAsk.type = 'button';
    bChat.setAttribute('aria-controls', 'app-log');
    bAsk.setAttribute('aria-controls', 'agent-pane');
    bMap.setAttribute('aria-controls', 'studio');
    bar.classList.add('has-ask');
  }
  add(bar, bChat, bAsk, bMap);
  chat.parentNode.insertBefore(bar, chat);

  var sec = el('section', 'studio');
  sec.id = 'studio';
  sec.setAttribute('aria-labelledby', 'studio-h');
  sec.hidden = true;
  var head = el('div', 'studio-head');
  var h2 = el('h2', null, 'Map of this data product');
  h2.id = 'studio-h';
  // APFIX2: the promise about Fabric is said once, in /app's head ("Nothing is written to Fabric until you confirm a
  // Create."), which is in view beside the map in the split view; the lede says what the map is
  var lede = el('p', 'muted tiny studio-lede', 'Read-only: the map shows what this session has read.');
  var when = el('p', 'muted tiny studio-when');
  var tools = el('div', 'studio-tools');
  var bAgain = el('button', 'btn ghost small', 'Read again');
  var bList = el('button', 'btn ghost small', 'As list');
  bAgain.type = bList.type = 'button';
  add(tools, bAgain, bList);
  add(head, h2, lede, when, tools);
  var live = el('p', 'visually-hidden');
  live.setAttribute('aria-live', 'polite');
  live.id = 'studio-live';
  var note = el('p', 'studio-note');
  note.hidden = true;
  var list = el('ol', 'studio-stages');
  list.setAttribute('aria-label', 'The stages of this data product');
  var countBox = SPLIT ? el('section', 'studio-counted') : null;            // VL6: what was counted, as it arrives
  if (countBox) countBox.setAttribute('aria-labelledby', 'studio-counted-h');
  var graphBox = el('figure', 'studio-graph');                              // APPGAP1: the drawn map of tables and links
  graphBox.hidden = true;
  // APPGAP2 (d10): while the first state is read, a skeleton of the map in place of a blank column: a block for the
  // drawing, one for the counts and one card per stage, drawn from nothing (decoration, aria-hidden). The section says
  // it is busy and the head says in words what it reads; any answer, or an error, takes the skeleton away.
  var SKEL_STAGES = 7;
  var skel = el('div', 'studio-skel');
  skel.setAttribute('aria-hidden', 'true');
  skel.hidden = true;
  var skelStages = el('div', 'studio-skel-stages');
  for (var k = 0; k < SKEL_STAGES; k++) skelStages.appendChild(el('div', 'studio-skel-b studio-skel-stage'));
  add(skel, el('div', 'studio-skel-b studio-skel-graph'), el('div', 'studio-skel-b studio-skel-counted'), skelStages);
  function loading(on) {
    skel.hidden = !on;
    if (on) { sec.setAttribute('aria-busy', 'true'); when.textContent = 'Reading the map\u2026'; } else sec.removeAttribute('aria-busy');
  }
  add(sec, head, live, note, skel, graphBox, countBox, list);
  root.appendChild(sec);

  function view(map) {
    if (splitNow()) { chat.hidden = false; sec.hidden = false; return; }   // VL6: side by side, both shown
    var ask = !map && !!(AG && AG.asking());
    bChat.setAttribute('aria-pressed', map || ask ? 'false' : 'true');
    if (bAsk) bAsk.setAttribute('aria-pressed', ask ? 'true' : 'false');
    bMap.setAttribute('aria-pressed', map ? 'true' : 'false');
    chat.hidden = !!map;
    sec.hidden = !map;
  }
  function asList(on) {
    sec.classList.toggle('as-list', !!on);
    bList.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  view(false);
  asList(store(true));
  function bars() { if (AG) AG.bar.hidden = !splitNow(); }                // one control at a time
  bars();
  if (AG) AG.onchange = function () { if (!splitNow() && !sec.hidden) return; view(false); };

  // ---- the evidence of each stage, as text and small tables
  function table(caption, heads, rows) {
    var wrap = el('div', 'studio-table');
    var t = el('table', 'check-list');
    add(t, el('caption', 'studio-cap', caption));
    var tr = el('tr');
    heads.forEach(function (h) { var th = el('th', null, h); th.scope = 'col'; tr.appendChild(th); });
    add(t, add(el('thead'), tr));
    var tb = el('tbody');
    rows.forEach(function (r) {
      var row = el('tr');
      r.forEach(function (c) {
        var td = el('td');
        if (c && c.nodeType) td.appendChild(c); else td.textContent = c === undefined || c === null ? '' : String(c);
        row.appendChild(td);
      });
      tb.appendChild(row);
    });
    t.appendChild(tb);
    return add(wrap, t);
  }
  function personal(cols) {
    var ul = el('ul', 'studio-badges');
    (cols || []).forEach(function (p) {
      add(ul, el('li', 'studio-badge', p.column + ': personal data (' + p.rule + ')'));
    });
    return ul;
  }
  function rules(st) {
    var seen = {};
    st.graph.nodes.forEach(function (n) { if (n.key && n.key.rule_words) seen[n.key.rule] = n.key.rule_words; });
    st.graph.edges.forEach(function (e) { if (e.rule_words) seen[e.rule] = e.rule_words; });
    var names = Object.keys(seen).sort();
    if (!names.length) return null;
    var d = el('details', 'studio-rules');
    add(d, el('summary', null, 'The rules in words (' + names.length + ')'));
    var dl = el('dl');
    names.forEach(function (r) { add(dl, el('dt', null, r), el('dd', null, seen[r])); });
    return add(d, dl);
  }
  function counted(c, keys) {
    if (!c) return 'not counted';
    if (keys) return c.rows + ' rows, ' + c.distinct + ' distinct, ' + c.nulls + ' empty';
    return c.rows_with_value + ' rows with a value, ' + c.orphans + ' point at nothing';
  }
  function tableName(id) { return String(id || '').replace(/^table:/, ''); }

  var EVIDENCE = {
    source: function (st) {
      var box = el('div');
      var tables = st.graph.nodes.filter(function (n) { return n.type === 'table'; });
      var sp = st.source_plan;
      if (sp && sp.in_view) requirementsForm(box);
      if (sp && sp.status !== 'not_given') {
        if (sp.requirements && sp.requirements.length) {
          add(box, table('Requirements read (' + sp.requirements.length + ')', ['Id', 'Requirement', 'Read as', 'Needs', 'State'],
            sp.requirements.map(function (r) {
              return [r.id, r.text || '', r.understood || '', (r.needs || []).join(', '), r.state === 'not_counted' ? 'not counted against the rows' : r.state];
            })));
        }
        add(box, table('Objects of the requirements list', ['Object', 'State', 'Landed as', 'Missing columns'],
          sp.objects.map(function (o) { return [o.id, o.status, o.found_as || '', (o.missing_columns || []).join(', ')]; })));
        if (sp.questions && sp.questions.length) {
          var qs = el('ul');
          sp.questions.forEach(function (q) { add(qs, el('li', null, q)); });
          add(box, el('h4', null, 'Questions for you (' + sp.questions.length + ')'), qs);
        }
        if (sp.scope) add(box, el('p', 'muted tiny', sp.scope));
        if (sp.landing) landing(box, sp.landing);
      }
      if (tables.length) {
        add(box, table('Tables read (' + tables.length + ')', ['Table', 'Role', 'Columns', 'Personal data'],
          tables.map(function (n) { return [n.name, n.role || '', n.columns, n.personal ? personal(n.personal) : 'none flagged by name']; })));
        add(box, el('p', 'muted tiny', 'Personal data is recognised by column name, pack lists and catalog tags, never by reading values; no value is shown here.'));
      }
      return box;
    },
    plan: function (st) {
      var box = el('div');
      var keys = st.graph.nodes.filter(function (n) { return n.type === 'table' && n.key; });
      var links = st.graph.edges.filter(function (e) { return e.type === 'relationship'; });
      add(box, table('Keys (' + keys.length + ')', ['Table', 'Key', 'Rule', 'Counted', 'Check'],
        keys.map(function (n) { return [n.name, n.key.columns.join(', '), n.key.rule, counted(n.key.counted, true), n.key.check]; })));
      add(box, table('Links (' + links.length + ')', ['From', 'To', 'Rule', 'Counted', 'Check'],
        links.map(function (e) { return [tableName(e.from) + '.' + e.columns.join('+'), tableName(e.to), e.rule, counted(e.counted, false), e.check + (e.open ? ', waits for you' : '')]; })));
      add(box, rules(st));
      add(box, timed(el('p', 'muted tiny'), 'Checked by rules, not by AI. Counted against the rows' + (st.checks.checked_at ? ' ' : ''), st.checks.checked_at, '.'));
      return box;
    },
    decisions: function (st) {
      var box = el('div');
      var d = st.decisions;
      if (d.open.length) {
        var ul = el('ul', 'studio-list');
        d.open.forEach(function (x) {
          var li = add(el('li'), el('strong', null, x.id), el('span', null, ' (rule ' + x.rule + '). ' + (x.why || '')));
          if (x.evidence && x.evidence.length) {
            var ev = el('ul');
            x.evidence.forEach(function (t) { add(ev, el('li', null, t)); });
            li.appendChild(ev);
          }
          ul.appendChild(li);
        });
        add(box, el('h4', null, 'Waits for you (' + d.open.length + ')'), ul);
      }
      if (d.questions.length) {
        var q = el('ul', 'studio-list');
        d.questions.forEach(function (x) { add(q, el('li', null, x.question)); });
        add(box, el('h4', null, 'Questions (' + d.questions.length + ')'), q);
      }
      var m = el('ul', 'studio-list');
      d.made.forEach(function (x) { add(m, el('li', null, x.id + ': ' + x.review + ' by you' + (x.reason ? ' (' + x.reason + ')' : ''))); });
      add(box, el('h4', null, 'Decided (' + d.made.length + ')'), d.made.length ? m : el('p', 'muted', 'Nothing decided yet.'));
      return box;
    },
    dry_runs: function (st) {
      var box = el('div');
      var cards = st.dry_runs.filter(function (c) { return c.state !== 'draft'; });
      if (!cards.length) return add(box, el('p', 'muted', 'No dry run in this session yet. The dry run writes nothing.'));
      add(box, table('What a Create would do (' + cards.length + ')', ['Item', 'Type', 'Would', 'Why', 'Definition'],
        cards.map(function (c) {
          var cell = el('div');
          if (c.ref) {
            var b = el('button', 'btn ghost small');
            var bWord = el('span', null, 'Show definition');
            add(b, bWord, el('span', 'visually-hidden', ' of ' + c.name));
            b.type = 'button';
            var pre = el('pre', 'studio-def');
            pre.hidden = true;
            pre.tabIndex = 0;
            b.addEventListener('click', function () {
              if (!pre.hidden) { pre.hidden = true; bWord.textContent = 'Show definition'; return; }
              b.disabled = true;
              post({ action: 'definition', ref: c.ref.id, state_id: st.state_id }).then(function (j) {
                b.disabled = false;
                pre.textContent = j.text || j.error || 'Not read.';
                pre.hidden = false;
                bWord.textContent = 'Hide definition';
              }, function () { b.disabled = false; });
            });
            add(cell, b, pre);
          }
          return [c.name, c.type || c.kind, c.badge || c.action, c.words || (c.consent && c.consent.error) || '', cell];
        })));
      add(box, el('p', 'muted tiny', 'A dry run writes nothing. Create writes only the names you confirm, in the chat.'));
      preview(box, st.preview_answers);
      return box;
    },
    built: function (st) {
      var box = el('div');
      if (!st.built.length) return add(box, el('p', 'muted', 'Nothing was built in this session.'));
      var ul = el('ul', 'studio-list');
      st.built.forEach(function (b) {
        var li = add(el('li'), el('span', null, b.name + ' (' + (b.type || b.output || '') + ') '));
        if (b.url && /^https:\/\/app\.fabric\.microsoft\.com\//.test(b.url)) {
          var a = add(el('a', null, 'Open in Fabric'), el('span', 'visually-hidden', ': ' + b.name + ' (opens a new tab)'));
          a.href = b.url;
          a.rel = 'noopener noreferrer';
          a.target = '_blank';
          li.appendChild(a);
        }
        ul.appendChild(li);
      });
      return add(box, ul);
    },
    read_back: function (st) {
      var box = el('div');
      var v = st.verify;
      if (v.status !== 'read') return add(box, el('p', 'muted', v.status === 'error' ? (v.error || 'Not read back.') : 'Not read back yet.'));
      add(box, table('Read back by verify_build (' + v.items.length + ')', ['Item', 'State', 'What was read'],
        v.items.map(function (x) {
          var said = el('div', null, x.said);
          if (x.differences) {
            var ul = el('ul');
            x.differences.forEach(function (t) { add(ul, el('li', null, t)); });
            said.appendChild(ul);
          }
          return [x.item, x.state, said];
        })));
      add(box, el('p', 'muted tiny', 'Checked by rules, not by AI.'));
      return box;
    },
    lineage: function (st) {
      var box = el('div');
      var lin = st.lineage;
      var items = st.graph.nodes.filter(function (n) { return n.type === 'item'; });
      if (lin && lin.status === 'error') return add(box, el('p', 'muted', 'Lineage was not read: ' + (lin.error || 'an error')));
      if (!items.length) {
        add(box, el('p', 'muted', lin ? 'Nothing in the workspace builds on these tables yet.' : 'Lineage has not been read in this session.'));
        if (lin && lin.skipped) add(box, el('p', 'muted tiny', plural(lin.skipped, 'item') + ' could not be read.'));
        return box;
      }
      if (lin && lin.summary) add(box, el('p', null, lin.summary));
      var ul = el('ul', 'studio-list');
      items.forEach(function (n) {
        var li = add(el('li'), el('span', null, (n.name || n.id) + ' builds on:'));
        var inner = el('ul');
        st.graph.edges.filter(function (e) { return e.type === 'builds_on' && e.to === n.id; })
          .forEach(function (e) { add(inner, el('li', null, tableName(e.from) + (e.via ? ' (' + e.via + ')' : ''))); });
        li.appendChild(inner);
        ul.appendChild(li);
      });
      add(box, ul);
      if (lin && lin.unused_tables && lin.unused_tables.length) {
        add(box, el('p', 'muted tiny', 'Used by nothing we can see: ' + lin.unused_tables.join(', ') + '.'));
      }
      if (lin && lin.skipped) add(box, el('p', 'muted tiny', plural(lin.skipped, 'item') + ' could not be read.'));
      add(box, el('p', 'muted tiny', 'Read by the lineage tool with your own sign-in. It reads table and item names and writes nothing.'));
      return box;
    }
  };

  // ---- VL4h: a pasted requirements list, read by the source plan's fixed word lists (no AI), and the landing drafts
  var reqText = '';
  function requirementsForm(box) {
    var id = 'studio-req';
    var lab = el('label', null, 'Requirements list, one per line');
    lab.htmlFor = id;
    var ta = el('textarea', 'studio-req');
    ta.id = id;
    ta.rows = 5;
    ta.maxLength = 3000;
    ta.value = reqText;
    ta.setAttribute('aria-describedby', id + '-hint');
    var hint = el('p', 'muted tiny', 'Read by fixed word lists, no AI. The lists cover SAP order-to-cash only. Nothing is read from the rows and nothing is written.');
    hint.id = id + '-hint';
    var b = el('button', 'btn ghost small studio-read', 'Read the list');
    b.type = 'button';
    b.addEventListener('click', function () {
      reqText = ta.value;
      b.disabled = true;
      post({ action: 'requirements', text: reqText }).then(function (j) {
        b.disabled = false;
        return read().then(function () {
          var node = document.getElementById('studio-node-source');
          if (node) node.focus();
          if (j.error) { note.textContent = 'The list was not read: ' + j.error; note.hidden = false; }
        });
      }, function () { b.disabled = false; });
    });
    add(box, add(el('div', 'studio-form'), lab, ta, hint, b));
  }

  function landing(box, ld) {
    add(box, el('h4', null, 'Landing drafts'));
    if (!ld.applies) return add(box, el('p', 'muted', ld.why || 'No landing drafts for this list.'));
    var pre = el('pre', 'studio-def', ld.text);
    pre.tabIndex = 0;
    pre.setAttribute('aria-label', 'Landing drafts, text to copy');
    var b = el('button', 'btn ghost small', 'Copy the drafts');
    b.type = 'button';
    b.addEventListener('click', function () {
      try {
        navigator.clipboard.writeText(ld.text).then(function () { live.textContent = 'The drafts were copied.'; },
          function () { live.textContent = 'Copying was not allowed; select the text instead.'; });
      } catch (e) { live.textContent = 'Copying was not allowed; select the text instead.'; }
    });
    add(box, el('p', 'muted tiny', 'Drafts, not run: a person runs each step with their own sign-in.'), b, pre);
    return box;
  }

  // ---- VL3's preview answers in the dry run: numbers only, never a group's label
  function preview(box, pa) {
    add(box, el('h4', null, 'Preview answers'));
    if (!pa || pa.status !== 'given') {
      return add(box, el('p', 'muted', 'No preview answers in this session. They come with the dry run of a semantic model.'));
    }
    if (pa.said) add(box, el('p', 'muted tiny', pa.said));
    if (pa.items.length) {
      add(box, table('What each measure would answer on the rows now (' + pa.items.length + ')',
        ['Measure', 'Rows', 'Answer', 'Path', 'Fan-out'],
        pa.items.map(function (x) {
          var path = el('div');
          if (x.path.length) {
            var ol = el('ol', 'studio-path');
            x.path.forEach(function (p) { add(ol, el('li', null, p.from + ' to ' + p.to + ' (' + p.rule + (p.rule_words ? ': ' + p.rule_words : '') + ')')); });
            path.appendChild(ol);
          } else {
            path.textContent = 'one table';
          }
          var fo = el('div', null, x.fan_out.verdict || '');
          if (x.fan_out.trap) add(fo, el('p', 'tiny', x.fan_out.trap));
          var value = x.value === null || x.value === undefined ? (x.said || 'not shown') : String(x.value);
          return [x.measure + (x.table ? ' (' + x.table + ')' : ''), x.rows === null || x.rows === undefined ? '' : String(x.rows), value, path, fo];
        })));
    }
    if (pa.not_previewed && pa.not_previewed.length) {
      var np = el('ul');
      pa.not_previewed.forEach(function (x) { add(np, el('li', null, x.measure + ': ' + x.why)); });
      add(box, el('h5', null, 'Not previewed (' + pa.not_previewed.length + ')'), np);
    }
    if (pa.excluded_columns && pa.excluded_columns.length) {
      var ex = el('ul');
      pa.excluded_columns.forEach(function (x) { add(ex, el('li', null, x.column + ': ' + (x.rule || '') + (x.why ? ', ' + x.why : ''))); });
      add(box, el('h5', null, 'Left out by strict mode (' + pa.excluded_columns.length + ')'), ex);
    }
    if (pa.rules && pa.rules.length) {
      var d = el('details');
      add(d, el('summary', null, 'Strict mode rules'));
      var ru = el('ul');
      pa.rules.forEach(function (r) { add(ru, el('li', null, r)); });
      add(box, add(d, ru));
    }
    add(box, el('p', 'muted tiny', 'Numbers only: the view never shows a group\'s label.'));
    return box;
  }

  // ---- VL4f: lineage is read in the view itself (read-only); every other next step is taken in the chat (VL4d)
  function readLineage(b) {
    b.disabled = true;
    live.textContent = 'Reading lineage.';
    return post({ action: 'lineage' }).then(function (j) {
      b.disabled = false;
      return read().then(function () {
        var node = document.getElementById('studio-node-lineage');
        if (node) node.focus();               // the map was drawn again: keep the place on its stage
        if (j.error) {
          note.textContent = 'Lineage could not be read: ' + j.error;
          note.hidden = false;
        }
      });
    }, function () {
      b.disabled = false;
      note.textContent = 'Lineage could not be read.';
      note.hidden = false;
    });
  }

  // ---- APPGAP4 (d12, VL4d): a stage's next step as a button that goes to it in the chat. It never takes the step and
  // sends nothing: Decide opens the waiting card's answers in the chat (the first one focused), every other step brings
  // the chat's own buttons into view with the one for that step focused, found by its words (a fixed list per action of
  // the state's closed list); where the chat does not offer that step now, the first of its buttons is focused and a
  // polite line says so. /app has no message box, so no button fills one. A step that writes (Create, Update in place,
  // a refresh or a pipeline run) still goes through the chat's dry run and its confirm dialog: the map only points there.
  var GO_WORDS = { choose_data: /workspace|sample|source|schema|fabric/i, check: /check|count/i, recheck: /check|count/i,
                   decide: /decide/i, dry_run: /dry run/i, choose_update: /in place|new name/i, create: /^create\b/i,
                   verify: /read back/i, update_in_place: /in place/i, refresh_model: /refresh/i, run_pipeline: /pipeline/i };
  var goLive = el('p', 'visually-hidden');
  goLive.setAttribute('aria-live', 'polite');
  goLive.id = 'studio-go-live';
  wrap.appendChild(goLive);
  function chipWords(b) { var sp = b.querySelector('span:not(.app-icon)'); return ((sp || b).textContent || '').trim(); }
  function chatPlace(next) {
    var log = document.getElementById('app-log');
    if (next.action === 'decide') {
      var dec = log && log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts');
      var ans = dec && dec.querySelector('button:not([disabled])');
      if (ans) return { box: dec, first: ans, hit: true, said: 'The Decide answers are in the chat. Nothing is sent until you press one.' };
    }
    var inp = document.getElementById('app-input');
    if (!inp) return null;
    if (inp.getAttribute('aria-busy') === 'true') return { box: inp, first: null, hit: false, said: 'The chat is still answering; its buttons come when it is done.' };
    var chips = [].slice.call(inp.querySelectorAll('button:not([disabled])'));
    var re = GO_WORDS[next.action];
    var hit = re ? chips.filter(function (c) { return re.test(chipWords(c)); })[0] : null;
    var first = hit || inp.querySelector('.app-chip.primary:not([disabled])') || chips[0] || null;
    return { box: inp, first: first, hit: !!hit,
             said: hit ? 'In the chat: ' + chipWords(hit) + '. Nothing is sent until you press it.'
                       : 'The chat does not offer ' + next.label + ' now. Its buttons for the step it is on are shown.' };
  }
  function goChat(next) {
    var at = chatPlace(next);
    if (AG) AG.tab(false);
    view(false);                                          // below the split: the chat; in the split both stay shown
    if (!at) return;
    var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    at.box.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
    if (at.first && at.first.focus) at.first.focus({ preventScroll: true });
    goLive.textContent = '';
    goLive.textContent = at.said;
  }
  function goButton(next) {
    var p = el('p', 'studio-next studio-go-p');
    var decide = next.action === 'decide';
    var b = el('button', 'btn ghost small studio-go', decide ? 'Open the Decide answers' : 'Go to the chat: ' + next.label);
    b.type = 'button';
    b.setAttribute('data-action', next.action);
    var tip = el('span', 'muted tiny studio-go-note',
      next.writes ? ' Takes you to the chat\u2019s button. It writes only after the dry run and your confirm there.'
                  : ' Takes you to the chat\u2019s ' + (decide ? 'answers' : 'button') + '; nothing happens until you press ' + (decide ? 'one' : 'it') + ' there.');
    b.addEventListener('click', function () { goChat(next); });
    return add(p, el('span', null, 'Next step: ' + (decide ? next.label + '. ' : '')), b, tip);
  }

  // APFEAT1: the mascot that owns each stage (the same mapping as studio.css's accents); anything else is Onto's
  var OWNER = { decisions: 'thinker', dry_runs: 'thinker', built: 'builder', read_back: 'builder' };
  var OWNER_NAME = { onto: 'Onto', thinker: 'Thinker', builder: 'Builder' };
  function owner(id) {
    var who = OWNER[id] || 'onto';
    var p = el('p', 'studio-owner');
    p.setAttribute('data-owner', who);
    var fig = el('span', 'studio-owner-fig');
    fig.setAttribute('aria-hidden', 'true');
    return add(p, fig, el('span', null, OWNER_NAME[who] + '\u2019s stage'));
  }

  // ---- one stage: its heading button (the node), its state in words, its reason, its next step in words, its evidence
  function stage(st, s) {
    var li = el('li', 'studio-stage st-' + String(s.status).replace(/[^a-z_]/g, ''));
    li.setAttribute('data-stage', s.id);
    var h = el('h3', 'studio-h3');
    var b = el('button', 'studio-node');
    b.type = 'button';
    b.id = 'studio-node-' + s.id;
    var evId = 'studio-ev-' + s.id;
    b.setAttribute('aria-controls', evId);
    b.setAttribute('aria-expanded', shown[s.id] ? 'true' : 'false');
    var mark = el('span', 'studio-mark', s.mark || '');
    mark.setAttribute('aria-hidden', 'true');
    add(b, el('span', 'visually-hidden', 'Stage ' + s.n + ' of ' + s.of + ', '),
        add(el('span', 'studio-name'), el('span', 'studio-n', s.n + ' '), el('span', null, s.name)),
        el('span', 'visually-hidden', '. '),
        add(el('span', 'studio-state'), mark, el('span', 'studio-word', s.word || s.status)),
        el('span', 'visually-hidden', '. '),
        el('span', 'studio-line', s.line));
    h.appendChild(b);
    li.appendChild(h);
    li.appendChild(owner(s.id));
    if (s.reason) add(li, el('p', 'studio-reason', 'Why: ' + s.reason));
    if (s.next && s.next.action === 'read_lineage') {
      var rb = el('button', 'btn ghost small studio-read', s.next.label);
      rb.type = 'button';
      rb.addEventListener('click', function () { readLineage(rb); });
      add(li, add(el('p', 'studio-next'), rb, el('span', 'muted tiny', ' Reads table and item names with your sign-in; writes nothing.')));
    } else if (s.next && GO_WORDS[s.next.action]) add(li, goButton(s.next));
    else if (s.next) add(li, el('p', 'studio-next', 'Next step, in the chat: ' + s.next.label + (s.next.writes ? ' (writes, after a dry run and your confirm)' : '')));
    else if (s.why) add(li, el('p', 'studio-next muted', s.why));
    var ev = el('div', 'studio-ev');
    ev.id = evId;
    ev.setAttribute('role', 'region');
    ev.setAttribute('aria-labelledby', b.id);
    ev.hidden = !shown[s.id];
    var draw = EVIDENCE[s.id];
    ev.appendChild(draw ? draw(st) : el('p', null, 'No evidence for this stage.'));
    li.appendChild(ev);
    b.addEventListener('click', function () {
      shown[s.id] = ev.hidden;
      ev.hidden = !ev.hidden;
      b.setAttribute('aria-expanded', ev.hidden ? 'false' : 'true');
    });
    ev.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { shown[s.id] = false; ev.hidden = true; b.setAttribute('aria-expanded', 'false'); b.focus(); }
    });
    return li;
  }

  // ---- VL6: what was counted, from the state's own checks and the rule of each key and link (the view counts nothing)
  var CHECK_WORDS = { passed: 'holds', failed: 'fails', not_checked: 'not counted', no_rows: 'no rows to count' };
  function checkRows(st) {
    var rows = [];
    st.graph.nodes.forEach(function (n) {
      if (n.type === 'table' && n.key) rows.push({ id: n.key.id || ('key:' + n.name), kind: 'Key', name: n.name + ' (' + n.key.columns.join(', ') + ')',
        rule: n.key.rule, check: n.key.check, counted: n.key.counted ? counted(n.key.counted, true) : '' });
    });
    st.graph.edges.forEach(function (e) {
      // MAPCOUNT1: a link proposed apart from the check is said as its decision, with the count the rule made
      var dec = e.decision;
      if (e.type === 'relationship') rows.push({ id: e.id, kind: 'Link', name: tableName(e.from) + '.' + e.columns.join('+') + ' to ' + tableName(e.to),
        rule: e.rule, check: dec ? (dec.state === 'to_decide' ? 'to_decide' : 'decided') : e.check, said: dec ? dec.said : '',
        counted: e.counted ? counted(e.counted, false) : (dec && dec.count ? dec.count : '') });
    });
    var order = { failed: 0, to_decide: 1, not_checked: 2, decided: 3, passed: 3 };
    return rows.sort(function (a, b) { return (order[a.check] === undefined ? 1 : order[a.check]) - (order[b.check] === undefined ? 1 : order[b.check]); });
  }
  function tally(c) {
    if (!c || !c.total) return null;
    var rest = [];
    if (c.fails) rest.push(c.fails + ' fail');
    if (c.not_counted) rest.push(c.not_counted + ' not counted');
    if (c.no_rows) rest.push(c.no_rows + ' without rows');
    if (c.to_decide) rest.push(c.to_decide + ' to decide');            // MAPCOUNT1: said apart, as the chat does
    if (c.accepted) rest.push(c.accepted + ' accepted by you');
    if (c.rejected) rest.push(c.rejected + ' rejected by you');
    return { big: c.holds + ' of ' + c.total, small: 'hold' + (rest.length ? '; ' + rest.join(', ') : ''), bad: !!c.fails };
  }
  // APFIX1: the counts as the map says them. With joins a pack lists with a condition the links come in two parts, the
  // plan's own and the pack's, in the Plan stage's words (checks.link_parts, set by the state); else one per kind.
  function tallies(c) {
    var out = [{ name: 'Keys', t: tally(c.keys), brief: null }];
    var parts = c.link_parts || [];
    if (!parts.length) { out.push({ name: 'Links', t: tally(c.links_counted || c.links), brief: null }); return out; }
    parts.forEach(function (p) {
      var big = p.holds + ' of ' + p.total;
      var said = String(p.said || '');
      out.push({ name: p.name, brief: p.name + ': ' + said,
                 t: { big: big, small: said.indexOf(big + ' ') === 0 ? said.slice(big.length + 1) : said, bad: !!p.fails } });
    });
    return out;
  }
  function tallyLine(x) { return x.t ? (x.brief || (x.name + ' ' + x.t.big + ' ' + x.t.small)) : null; }
  var seenChecks = null;
  var everyOpen = false;
  var userOpen = null;                                      // the person's own open or close, kept while the verdict stays
  function drawCounted(st, before) {
    if (!countBox) return '';
    countBox.textContent = '';
    var c = st.checks || {};
    var rows = checkRows(st);
    // open while a key or link fails or was not counted (or nothing was counted yet); closed when every one holds
    var attention = !rows.length || rows.some(function (r) { return r.check !== 'passed' && r.check !== 'decided'; }) ||
      [c.keys, c.links_counted || c.links].some(function (x) { return !!(x && (x.fails || x.not_counted || x.no_rows || x.to_decide)); });
    if (userOpen && userOpen.attention !== attention) userOpen = null;
    var box = el('details', 'studio-counted-box');
    box.open = userOpen ? userOpen.open : attention;
    box.setAttribute('data-attention', attention ? 'true' : 'false');
    var sum = el('summary', 'studio-counted-sum');
    var h = el('h3', 'studio-counted-h', 'What was counted');
    h.id = 'studio-counted-h';
    var brief = tallies(c).map(tallyLine).filter(Boolean).join('. ');
    add(sum, h, el('span', 'studio-counted-brief', brief ? brief + '.' : 'Nothing counted yet.'));
    sum.addEventListener('click', function () { userOpen = { attention: attention, open: !box.open }; });
    add(box, sum);
    countBox.appendChild(box);
    var kpis = el('ul', 'studio-kpis');
    kpis.setAttribute('aria-label', 'Keys and links, counted against the rows');
    tallies(c).forEach(function (x) {
      var t = x.t;
      var li = el('li', 'studio-kpi' + (t && t.bad ? ' bad' : '') + (t ? '' : ' none'));
      add(li, el('span', 'studio-kpi-l', x.name), el('span', 'studio-kpi-v', t ? t.big : 'not counted yet'), t ? el('span', 'studio-kpi-s', t.small) : null);
      kpis.appendChild(li);
    });
    box.appendChild(kpis);
    var was = seenChecks;
    seenChecks = {};
    rows.forEach(function (r) { seenChecks[r.id] = r.check; });
    if (!rows.length) {
      add(box, el('p', 'muted tiny', 'Nothing counted in this session yet: the chat\'s Check counts the keys and links against the rows.'));
      return '';
    }
    function rowsTable(caption, rs) {
      var t = table(caption, ['Key or link', 'Rule', 'Result'], rs.map(function (r) {
        var cell = add(el('div'), add(el('span', 'studio-ck-name'), el('span', 'studio-ck-kind', r.kind + ' '), el('span', null, r.name)),
                       r.counted ? el('span', 'studio-ck-counted', r.counted) : null);
        return [cell, r.rule, r.said || CHECK_WORDS[r.check] || r.check];
      }));
      var trs = t.querySelectorAll('tbody tr');
      rs.forEach(function (r, i) {
        trs[i].className = 'ck-' + String(r.check).replace(/[^a-z_]/g, '') + (was && was[r.id] !== r.check ? ' is-new' : '');
      });
      return t;
    }
    var needs = rows.filter(function (r) { return r.check !== 'passed' && r.check !== 'decided'; });
    var asks = needs.some(function (r) { return r.check === 'to_decide'; });
    if (needs.length) add(box, rowsTable((asks ? 'Fail, not counted or to decide (' : 'Fail or not counted (') + needs.length + ')', needs));
    else add(box, el('p', 'studio-ck-all', 'Every key and link that was counted holds.'));
    var all = el('details', 'studio-ck-every');
    all.open = everyOpen;
    all.addEventListener('toggle', function () { everyOpen = all.open; });
    add(all, el('summary', null, 'Every key and link, with the rule that produced it (' + rows.length + ')'), rowsTable('Every key and link (' + rows.length + ')', rows));
    add(box, all, rules(st),
        timed(el('p', 'muted tiny'), 'Counted against the rows by fixed rules in the chat\'s Check' + (c.checked_at ? ', ' : ''), c.checked_at, '. The map counts nothing itself.'));
    if (!before) return '';
    var said = [];
    var thenAll = tallies(before.checks || {});
    tallies(c).forEach(function (x) {
      var now = x.t, prev = thenAll.filter(function (y) { return y.name === x.name; })[0];
      var then = prev && prev.t;
      if (now && (!then || now.big !== then.big || now.small !== then.small)) said.push(x.brief ? x.brief + '.' : x.name + ': ' + now.big + ' ' + now.small + '.');
    });
    return said.length ? 'Counted. ' + said.join(' ') : '';
  }

  // ---- APPGAP1: the drawn map. One box per table and one line per link, from the state's own graph (the view counts
  // nothing and guesses no link). A table that points at others stands left of the tables it points at (a fixed rule:
  // its column is how many links deep the chain beyond it goes). A line's look says its check: solid green holds, red
  // fails, dashed amber waits for you (thicker while Decide asks), long-dashed green accepted by you (MAPCOUNT1), dotted
  // grey not counted. Names are text, never markup.
  var SVG = 'http://www.w3.org/2000/svg';
  var GRAPH_MAX = 24, BW = 120, BH = 30, CG = 40, RG = 14, PAD = 8, LANE = 11;
  function svg(tag, attrs) {
    var n = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function edgeLook(e) {
    if (e.check === 'failed') return 'fail';
    if (e.open) return 'open';
    if (e.decision && e.decision.state === 'accepted') return 'decided';   // MAPCOUNT1: your decision, with its count
    if (e.check === 'passed') return 'pass';
    return 'not';
  }
  // CLEAN1: where each table stands and how each link runs, so that no link passes behind a table it does not touch. (A
  // link over several columns was one curve from end to end, drawn behind whatever stood between: in the sample shop
  // orders to customers looked as if it belonged to addresses and audit_log.) The column is the table's depth, as before.
  // A link that crosses a column gets a lane of its own there, between two tables; it bends only in the empty space
  // between two columns and runs straight through a lane. The rows are ordered so that few links cross (a fixed number
  // of passes, the names first, so the same plan always gives the same drawing), and the links of one table leave and
  // arrive a few pixels apart.
  function arrange(tables, edges, depth, maxD) {
    var cols = [], item = {}, chains = [];
    for (var c = 0; c <= maxD; c++) cols.push([]);
    tables.slice().sort(function (a, b) { return String(a.name).localeCompare(String(b.name)); }).forEach(function (n) {
      var c = maxD - depth[n.id];
      cols[c].push(item[n.id] = { c: c, h: BH, y: 0, near: [[], []], ports: [[], []] });      // near and ports: left, right
    });
    edges.forEach(function (e) {
      var a = item[e.from], b = item[e.to];
      if (!a || !b || a === b) return;
      var one = { e: e, to: b };
      if (a.c === b.c) { one.stops = [a, b]; one.loop = true; chains.push(one); return; }
      var stops = a.c < b.c ? [a] : [b], last = a.c < b.c ? b : a;
      for (var c = stops[0].c + 1; c < last.c; c++) {
        var lane = { c: c, h: 0, y: 0, lane: true, near: [[], []] };
        cols[c].push(lane);
        stops.push(lane);
      }
      stops.push(last);
      for (var i = 1; i < stops.length; i++) { stops[i - 1].near[1].push(stops[i]); stops[i].near[0].push(stops[i - 1]); }
      one.stops = stops;
      chains.push(one);
    });
    function number() { cols.forEach(function (col) { col.forEach(function (x, i) { x.i = i; }); }); }
    function mean(list, key) { return list.reduce(function (t, x) { return t + x[key]; }, 0) / list.length; }
    function crossings() {
      var n = 0;
      cols.forEach(function (col) {
        var seg = [];
        col.forEach(function (x) { x.near[1].forEach(function (y) { seg.push([x.i, y.i]); }); });
        for (var i = 0; i < seg.length; i++) for (var j = 0; j < i; j++) if ((seg[i][0] - seg[j][0]) * (seg[i][1] - seg[j][1]) < 0) n++;
      });
      return n;
    }
    number();
    var best = null, fewest = Infinity;
    for (var pass = 0; pass <= 8; pass++) {
      if (pass) {
        var side = pass % 2 ? 0 : 1;
        (side ? cols.slice().reverse() : cols).forEach(function (col) {
          col.forEach(function (x) { x.want = x.near[side].length ? mean(x.near[side], 'i') : x.i; });
          col.sort(function (a, b) { return a.want - b.want || a.i - b.i; });
          col.forEach(function (x, i) { x.i = i; });
        });
      }
      var now = crossings();
      if (now < fewest) { fewest = now; best = cols.map(function (col) { return col.slice(); }); }
    }
    cols = best;
    number();
    // the heights: each row as near its neighbours' middle as the order and the distances allow
    function apart(a, b) { return a.lane && b.lane ? LANE : (a.h + b.h) / 2 + (a.lane || b.lane ? LANE : RG); }
    function settle(col) {
      var off = 0, runs = [];
      col.forEach(function (x, i) {
        if (i) off += apart(col[i - 1], x);
        x.off = off;
        var run = { sum: x.want - off, n: 1, last: i };
        while (runs.length && runs[runs.length - 1].sum / runs[runs.length - 1].n > run.sum / run.n) {
          var up = runs.pop();
          run.sum += up.sum;
          run.n += up.n;
        }
        runs.push(run);
      });
      var at = 0;
      runs.forEach(function (run) { for (; at <= run.last; at++) col[at].y = run.sum / run.n + col[at].off; });
    }
    cols.forEach(function (col) { col.forEach(function (x) { x.want = 0; }); settle(col); });
    for (var k = 0; k < 16; k++) {
      (k % 2 ? cols.slice().reverse() : cols).forEach(function (col) {
        col.forEach(function (x) { var by = x.near[0].concat(x.near[1]); x.want = by.length ? mean(by, 'y') : x.y; });
        settle(col);
      });
    }
    var top = Infinity, bottom = -Infinity, right = false;
    cols.forEach(function (col) { col.forEach(function (x) { top = Math.min(top, x.y - x.h / 2); bottom = Math.max(bottom, x.y + x.h / 2); }); });
    cols.forEach(function (col, c) { col.forEach(function (x) { x.y = Math.round((x.y - top + PAD) * 10) / 10; x.x = PAD + c * (BW + CG); }); });
    // the links of one side of a table, in the order of where they go, a few pixels apart
    function port(x, side, one, other) { x.ports[side].push({ one: one, y: other.y, x: x }); }
    chains.forEach(function (one) {
      var s = one.stops, n = s.length - 1;
      if (one.loop) { port(s[0], 1, one, s[1]); port(s[1], 1, one, s[0]); right = right || s[0].c === maxD; return; }
      port(s[0], 1, one, s[1]);
      port(s[n], 0, one, s[n - 1]);
    });
    Object.keys(item).forEach(function (id) {
      item[id].ports.forEach(function (list) {
        list.sort(function (a, b) { return a.y - b.y; });
        var step = list.length > 1 ? Math.min(7, (BH - 10) / (list.length - 1)) : 0;
        list.forEach(function (p, i) { p.at = p.x.y + (i - (list.length - 1) / 2) * step; });
      });
    });
    function portOf(x, side, one) { return x.ports[side].filter(function (p) { return p.one === one; })[0].at; }
    function xy(x, y) { return Math.round(x * 10) / 10 + ' ' + Math.round(y * 10) / 10; }
    var at = {};
    Object.keys(item).forEach(function (id) { at[id] = { x: item[id].x, y: item[id].y - BH / 2 }; });
    return {
      at: at,
      W: PAD * 2 + cols.length * BW + (cols.length - 1) * CG + (right ? CG / 2 : 0),
      H: Math.round(bottom - top) + PAD * 2,
      route: function (e) {
        var one = chains.filter(function (x) { return x.e === e; })[0];
        if (!one) return null;
        var s = one.stops, n = s.length - 1, y1 = portOf(s[0], 1, one), x1 = s[0].x + BW;
        if (one.loop) {                                        // the same column: round the right side
          var y2 = portOf(s[1], 1, one), bend = x1 + CG / 2;
          return { d: 'M' + xy(x1, y1) + ' C' + xy(bend, y1) + ' ' + xy(bend, y2) + ' ' + xy(x1, y2), end: { x: x1, y: y2 } };
        }
        var d = 'M' + xy(x1, y1), y = y1, first = { x: x1, y: y1 };
        for (var i = 1; i <= n; i++) {
          var to = i < n ? s[i].y : portOf(s[n], 0, one), x2 = s[i].x, mx = (x1 + x2) / 2;
          d += ' C' + xy(mx, y) + ' ' + xy(mx, to) + ' ' + xy(x2, to);
          y = to;
          x1 = x2 + BW;
          if (i < n) d += ' H' + x1;                           // straight through its lane
        }
        return { d: d, end: one.to === s[n] ? { x: s[n].x, y: y } : first };
      }
    };
  }
  function drawGraph(st, cur) {
    graphBox.textContent = '';
    var tables = ((st.graph || {}).nodes || []).filter(function (n) { return n.type === 'table'; });
    var edges = ((st.graph || {}).edges || []).filter(function (e) { return e.type === 'relationship' && e.review !== 'rejected'; });
    graphBox.hidden = !tables.length;
    if (!tables.length) return;
    var cap = el('figcaption', 'studio-graph-cap');
    var looks = { pass: 0, fail: 0, open: 0, decided: 0, not: 0 };
    edges.forEach(function (e) { looks[edgeLook(e)] += 1; });
    var said = [plural(tables.length, 'table')];
    function verb(n, one, many) { return n === 1 ? one : many; }
    if (looks.pass) said.push(plural(looks.pass, 'link') + ' that ' + verb(looks.pass, 'holds', 'hold'));
    if (looks.fail) said.push(looks.fail + ' that ' + verb(looks.fail, 'fails', 'fail'));
    if (looks.open) said.push(looks.open + ' that ' + verb(looks.open, 'waits', 'wait') + ' for you');
    if (looks.decided) said.push(looks.decided + ' accepted by you');
    if (looks.not) said.push(looks.not + ' not counted');
    add(cap, el('span', 'studio-graph-h', 'Tables and links'), el('span', 'studio-graph-sum', said.join(', ') + '.'));
    if (tables.length > GRAPH_MAX) {
      add(graphBox, cap, el('p', 'muted tiny', 'Too many tables to draw here; the Plan stage lists every key and link.'));
      return;
    }
    var name = {}, out = {};
    tables.forEach(function (n) { name[n.id] = n.name; out[n.id] = []; });
    edges.forEach(function (e) { if (out[e.from] && name[e.to] !== undefined && e.from !== e.to) out[e.from].push(e.to); });
    var depth = {};
    function deep(id, seen) {                                  // how many links deep the chain beyond this table goes
      if (depth[id] !== undefined) return depth[id];
      if (seen[id]) return 0;                                  // a cycle: stop here
      seen[id] = true;
      var d = 0;
      out[id].forEach(function (t) { d = Math.max(d, 1 + deep(t, seen)); });
      seen[id] = false;
      depth[id] = d;
      return d;
    }
    var maxD = 0;
    tables.forEach(function (n) { maxD = Math.max(maxD, deep(n.id, {})); });
    var plan = arrange(tables, edges, depth, maxD), at = plan.at, W = plan.W, H = plan.H;
    var pic = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, 'class': 'studio-graph-svg', role: 'img',
                           'aria-label': 'Drawn map: ' + said.join(', ') + '.', focusable: 'false' });
    pic.style.width = W + 'px';
    pic.style.setProperty('--g-w', W + 'px');                 // CLEAN1: clean.css draws it larger, up to 1.6 times
    var lines = svg('g', { 'class': 'g-lines' });
    edges.forEach(function (e) {
      var route = plan.route(e);
      if (!route) return;
      var look = edgeLook(e), d = route.d;
      var p = svg('path', { d: d, 'class': 'g-edge g-' + look + (look === 'open' && cur === 'decisions' ? ' is-asked' : '') });
      var t = svg('title');
      t.textContent = name[e.from] + '.' + (e.columns || []).join('+') + ' to ' + name[e.to] + ' (' + e.rule + ', ' +
        (look === 'open' ? 'waits for you' : look === 'decided' ? e.decision.said + (e.decision.count ? ', ' + e.decision.count : '')
         : CHECK_WORDS[e.check] || e.check) + ')';
      p.appendChild(t);
      lines.appendChild(p);
      lines.appendChild(svg('circle', { cx: route.end.x, cy: route.end.y, r: 3, 'class': 'g-end g-' + look }));
    });
    pic.appendChild(lines);
    tables.forEach(function (n) {
      var p = at[n.id];
      var g = svg('g', { 'class': 'g-table' + (n.key ? '' : ' g-keyless') });
      g.appendChild(svg('rect', { x: p.x, y: p.y, width: BW, height: BH, rx: 6 }));
      var label = String(n.name);
      var tx = svg('text', { x: p.x + 10, y: p.y + BH / 2 + 4 });
      tx.textContent = label.length > 15 ? label.slice(0, 14) + '\u2026' : label;
      var tt = svg('title');
      tt.textContent = label + (n.key ? ' (key: ' + n.key.columns.join(', ') + ')' : ' (no key)');
      add(g, tt, tx);
      pic.appendChild(g);
    });
    var legend = el('ul', 'studio-graph-legend');
    legend.setAttribute('aria-label', 'What the lines mean');
    [['pass', 'holds'], ['fail', 'fails'], ['open', 'waits for you'], ['decided', 'accepted by you'], ['not', 'not counted']].forEach(function (x) {
      if (!looks[x[0]]) return;
      var li = el('li', 'studio-graph-key g-' + x[0]);
      var sw = el('span', 'g-swatch');
      sw.setAttribute('aria-hidden', 'true');
      add(legend, add(li, sw, el('span', null, x[1])));
    });
    var scroll = el('div', 'studio-graph-scroll');            // wider than the column: it scrolls on its own, not the page
    scroll.tabIndex = 0;
    scroll.setAttribute('role', 'group');
    scroll.setAttribute('aria-label', 'Drawn map of tables and links');
    add(graphBox, cap, add(scroll, pic), legend, el('p', 'muted tiny studio-graph-hint', 'On a narrow screen the drawing scrolls sideways; the Plan stage lists every table and link.'));
  }

  // APPGAP1: the stage the chat has reached is the furthest one that has started (fixed rule, the view counts nothing);
  // it is marked "Now" and, when it changes, scrolled into view in the map's own column
  var nowId = null;
  function currentStage(st) {
    var got = null;
    (st.stages || []).forEach(function (s) { if (s.status !== 'not_started') got = s.id; });
    return got;
  }
  function follow(li) {
    if (!li || sec.hidden) return;
    if (document.body.classList.contains('clean')) return;   // CLEAN1: the drawing and the slim row of stages stand at the map's top
    var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (splitNow()) {
      var top = li.getBoundingClientRect().top - sec.getBoundingClientRect().top + sec.scrollTop - 8;
      if (sec.scrollTo) sec.scrollTo({ top: Math.max(0, top), behavior: calm ? 'auto' : 'smooth' }); else sec.scrollTop = Math.max(0, top);
    } else if (li.scrollIntoView) li.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
  }

  // FLAKE2: drawing the stages again replaces their elements. Where the focus was on one of them (a stage's node, its
  // next-step button, a control in its evidence), the same place in the new drawing takes it back: the stage, and the
  // n-th element of its kind there, else the stage's node. Before, the focus fell to the page, and the next Tab started
  // at the top of the map, so a keyboard user who was on a later stage reached an earlier stage's button instead.
  var FOCUSABLE = 'button, a[href], input, select, textarea, summary, [tabindex]';
  function placeOf(a) {
    var li = a && a !== document.body && list.contains(a) ? a.closest('li.studio-stage') : null;
    if (!li) return null;
    var kind = kindOf(a);
    var same = [].slice.call(li.querySelectorAll(FOCUSABLE)).filter(function (x) { return x === a || kindOf(x) === kind; });
    return { stage: li.getAttribute('data-stage'), kind: kind, i: same.indexOf(a) };
  }
  function kindOf(x) { var c = (x.getAttribute('class') || '').trim(); return x.id ? '#' + x.id : x.tagName.toLowerCase() + (c ? '.' + c.split(/\s+/).join('.') : ''); }
  function refocus(at) {
    if (!at) return;
    var li = list.querySelector('li.studio-stage[data-stage="' + at.stage + '"]');
    if (!li) return;
    var to = [].slice.call(li.querySelectorAll(FOCUSABLE)).filter(function (x) { return kindOf(x) === at.kind; })[at.i];
    if (!to || !to.getClientRects().length) to = li.querySelector('.studio-node');
    if (to && to.focus) to.focus({ preventScroll: true });
  }

  function draw(st) {
    var before = state;
    var at = placeOf(document.activeElement);              // FLAKE2: where the keyboard was, before the stages go
    state = st;
    list.textContent = '';
    var cur = currentStage(st), curLi = null;
    (st.stages || []).forEach(function (s) {
      var li = stage(st, s);
      if (s.id === cur) {
        li.classList.add('is-current');
        li.setAttribute('aria-current', 'step');
        var name = li.querySelector('.studio-name');
        if (name) add(name, el('span', 'studio-now', 'Now'));
        curLi = li;
      }
      list.appendChild(li);
    });
    refocus(at);
    if (st.sample) when.textContent = 'The sample shop: counted on its synthetic rows, not your Fabric.';
    else if (st.checks && st.checks.checked_at) timed(when, 'Keys and links counted ', st.checks.checked_at, '.');
    else when.textContent = 'Nothing counted in this session yet.';
    drawGraph(st, cur);
    var countedSaid = drawCounted(st, before);
    // at the Plan and Decide stages the drawing is the evidence (the asked link is drawn thicker): it is what comes into view
    if (cur !== nowId) { nowId = cur; follow((cur === 'plan' || cur === 'decisions') && !graphBox.hidden ? graphBox : curLi); }                      // after every part is drawn: heights are final
    if (before && before.stages) {
      var said = [];
      st.stages.forEach(function (s, i) {
        var o = before.stages[i] || {};
        if (o.status !== s.status || o.line !== s.line) said.push(s.name + ': ' + (s.word || s.status) + '. ' + s.line + (s.reason ? ' Why: ' + s.reason : ''));
      });
      if (countedSaid) said.unshift(countedSaid);
      live.textContent = said.join(' ');
    }
  }

  // FLAKE1: one read of the state at a time. Map, Read again, the split view and a step in the chat each ask for a read;
  // a read asked for while one is on its way runs once after it (with the state that one drew), so two first reads never
  // race: an older answer cannot draw over a newer one, and the skeleton leaves on the answer to the read that showed it.
  var inflight = null, queued = null;
  function read() {
    if (inflight) {
      if (!queued) queued = inflight.then(function (ok) { queued = null; return ok || state ? read() : false; });
      return queued;
    }
    inflight = readOnce().then(function (ok) { inflight = null; return ok; });
    return inflight;
  }
  function readOnce() {
    note.hidden = true;
    bAgain.disabled = true;
    if (!state) loading(true);                                             // APPGAP2: the first read shows the skeleton
    return post(state ? { action: 'state', since: state.state_id } : { action: 'state' }).then(function (j) {
      bAgain.disabled = false;
      if (j.error || (!j.unchanged && !j.stages)) throw new Error(j.error || 'no state');
      loading(false);
      if (!j.unchanged) draw(j);
      return true;
    }).catch(function () {
      bAgain.disabled = false;
      if (!skel.hidden) { loading(false); if (!state) when.textContent = ''; }
      if (!state) {
        if (splitNow()) { broken = true; layout(); }                       // VL6: back to the chat alone
        bars();
        view(false);
        var p = el('p', 'muted tiny studio-fail', 'The map could not be shown; the chat works as before.');
        bar.parentNode.insertBefore(p, chat);
        bMap.disabled = true;
      } else {
        note.textContent = 'The map could not be read again; it shows what was read before.';
        note.hidden = false;
      }
      return false;
    });
  }

  // ---- VL6: the split view from 1100 px, and a read after every step the chat takes
  function height() {                                        // the two columns fill the window below the header
    var top = wrap.getBoundingClientRect().top + (window.scrollY || 0);
    wrap.style.setProperty('--kg-split-h', Math.max(560, Math.round(window.innerHeight - top - 12)) + 'px');
  }
  function barHeight() {                                     // APPGAP1 PR 3: the sticky bar's height, for the chat head under it
    var b = bar.hidden ? 0 : bar.offsetHeight;
    var head = chat.querySelector('.app-head');
    document.documentElement.style.setProperty('--studio-bar-h', b + 'px');
    document.documentElement.style.setProperty('--studio-pad-h', (b + (head ? head.offsetHeight : 0)) + 'px');
  }
  function layout() {
    var on = splitNow();
    wrap.classList.toggle('kg-split', on);
    bar.hidden = on;
    bars();
    if (chatLog && on) chatLog.tabIndex = 0;                 // SWALL2: beside the map the log scrolls in its own box, also from the keyboard
    else if (chatLog) chatLog.removeAttribute('tabindex');
    if (on) {
      height();
      view(true);
      if (!state && !inflight) read();
    } else {
      wrap.style.removeProperty('--kg-split-h');
      view(bMap.getAttribute('aria-pressed') === 'true');
    }
    barHeight();
  }
  var pending = null;
  function afterStep() {
    if (pending) clearTimeout(pending);
    pending = setTimeout(function () {
      pending = null;
      if (!splitNow() && sec.hidden) return;                 // the map is not shown: it is read when Map is pressed
      read();                                                // FLAKE1: after a read on its way, not beside it
    }, 300);
  }
  var chatLog = document.getElementById('app-log');
  if (SPLIT && chatLog && chatLog.getAttribute('role') === 'log') {      // the log stays a polite live region, and a list
    chatLog.removeAttribute('role');
    chatLog.setAttribute('aria-live', 'polite');
  }
  if (SPLIT && chatLog && window.MutationObserver) new MutationObserver(afterStep).observe(chatLog, { childList: true });
  if (wide) {
    if (wide.addEventListener) wide.addEventListener('change', layout); else if (wide.addListener) wide.addListener(layout);
    window.addEventListener('resize', function () { if (splitNow()) height(); });
    layout();
  }

  barHeight();
  window.addEventListener('resize', barHeight);
  if (window.ResizeObserver && chat.querySelector('.app-head')) new ResizeObserver(barHeight).observe(chat.querySelector('.app-head'));
  // APPGAP1 PR 3: the tabs are sticky below the split, so one can be pressed from far down a long chat; the view it
  // shows then starts at its top, under the site's header, the tabs and the chat's head (the page's scroll padding),
  // not hidden under them
  function toTop() {
    if (splitNow() || bar.hidden) return;
    if (wrap.getBoundingClientRect().top < 0) wrap.scrollIntoView({ block: 'start', behavior: 'instant' });   // not the site's smooth scroll: a tab is a jump
  }
  bChat.addEventListener('click', function () { if (AG) AG.tab(false); view(false); toTop(); });
  if (bAsk) bAsk.addEventListener('click', function () { AG.tab(true); view(false); toTop(); });
  bMap.addEventListener('click', function () {                            // APPGAP1: opens on the stage the chat reached
    view(true);
    toTop();
    read().then(function () {
      var cur = list.querySelector('.is-current');
      var id = cur && cur.getAttribute('data-stage');
      follow((id === 'plan' || id === 'decisions') && !graphBox.hidden ? graphBox : cur);
    });
  });
  bAgain.addEventListener('click', function () { read(); });
  bList.addEventListener('click', function () {
    var on = bList.getAttribute('aria-pressed') !== 'true';
    asList(on);
    store(false, on);
  });
  // APPGAP2 (d5): below the split width a long answer (a Decide card, Onto's explanations) pushes the step's buttons far
  // below the window. A fixed button at the bottom, "Go to your next step", names the step's buttons (the waiting card's
  // answers, else the primary button or the group's legend) and brings them into view with the first one focused. It
  // takes no step itself, and shows only while the chat is shown and its buttons are below the window.
  var narrow = window.matchMedia ? window.matchMedia('(max-width: 1099px)') : null;
  var jump = el('div', 'studio-jump');
  jump.hidden = true;
  var jumpB = el('button', 'btn small studio-jump-b');
  jumpB.type = 'button';
  var jumpArrow = el('span', 'studio-jump-arrow', '\u2193');
  jumpArrow.setAttribute('aria-hidden', 'true');
  var jumpHint = el('small', 'studio-jump-hint');
  add(jumpB, add(el('span', 'studio-jump-t'), el('span', null, 'Go to your next step'), jumpHint), jumpArrow);
  add(wrap, add(jump, jumpB));
  function enabled(box) { return box ? box.querySelector('button:not([disabled]), input:not([disabled])') : null; }
  function words(b) { var sp = b.querySelector('span:not(.app-icon)'); return ((sp || b).textContent || '').trim(); }
  function nextPlace() {
    var dec = chatLog && chatLog.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts');
    if (dec && enabled(dec) && dec.getClientRects().length) {
      var names = [].slice.call(dec.querySelectorAll('button:not([disabled])')).map(words).filter(Boolean);
      var said = names.length > 1 ? names.slice(0, -1).join(', ') + ' or ' + names[names.length - 1] : (names[0] || 'Your answer');
      return { box: dec, first: enabled(dec), hint: said };
    }
    var inp = document.getElementById('app-input');
    if (!inp || inp.getAttribute('aria-busy') === 'true' || !enabled(inp) || !inp.getClientRects().length) return null;
    var lead = inp.querySelector('.app-chip.primary:not([disabled])');
    var legend = inp.querySelector('legend');
    return { box: inp, first: lead || enabled(inp), hint: lead ? words(lead) : (legend ? legend.textContent.trim() : 'Your answer') };
  }
  var jumpAt = null, jumpFrame = 0;
  function placeJump() {
    jumpFrame = 0;
    var at = (narrow && narrow.matches && !splitNow() && !chat.hidden) ? nextPlace() : null;
    var below = !!at && at.box.getBoundingClientRect().top > window.innerHeight - 72;
    jumpAt = below ? at : null;
    if (below && jumpHint.textContent !== at.hint) jumpHint.textContent = at.hint;
    if (jump.hidden === below) jump.hidden = !below;
  }
  function soon() { if (!jumpFrame) jumpFrame = window.requestAnimationFrame(placeJump); }
  jumpB.addEventListener('click', function () {
    var at = jumpAt || nextPlace();
    if (!at) return;
    var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    at.box.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
    if (at.first && at.first.focus) at.first.focus({ preventScroll: true });
    jump.hidden = true;
  });
  window.addEventListener('scroll', soon, { passive: true });
  window.addEventListener('resize', soon);
  if (narrow) { if (narrow.addEventListener) narrow.addEventListener('change', soon); else if (narrow.addListener) narrow.addListener(soon); }
  if (window.MutationObserver) new MutationObserver(soon).observe(chat, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'disabled', 'aria-busy', 'class'] });
  [bChat, bMap, bAsk].forEach(function (b) { if (b) b.addEventListener('click', soon); });
  soon();

  window.KrusgraphStudio = { draw: function (st) { view(true); draw(st); }, state: function () { return state; } };
})();
