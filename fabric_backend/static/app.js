/* AP1: the guided chat at /app (fabric_backend/guided_app.py). Every answer is the start tool's, read with the person's
   own sign-in through POST /app/api/step; this file only draws it: a mascot's bubble per answer, the person's choice as
   their own bubble, the choices as buttons. No model, no free-form reply: a typed name is sent as `text` and matched on
   the server by fixed rules. Text from the server is set with textContent, never as markup. New bubbles are announced
   by the log's aria-live; after a tap the focus moves to the next buttons so the path works from the keyboard.
   AP2 (guided_build.py, POST /app/api/build): Decide as cards (the start tool's own buttons, recorded as taps), the dry
   run of each item with "Show definition" and the exact target, a confirm dialog that lists each item by name before
   Create, Create item by item with its progress and links, and verify_build's result ("Checked by rules, not by AI").
   AP3 (guided_care.py, POST /app/api/care): when the person has built data products, Onto greets with a "Since last
   time" report per product, each section naming its source, and at most three fixes as buttons; a fix that writes
   shows a preview, then a confirm dialog naming the item, and sends the preview's token back. "Update the build in
   place" is AP2's dry run with the product's id.
   APPAR1: the status in the header says, by fixed rules, where the path is: Draft, Stopped, Dry run ready, Created,
   Not created, Read back as the dry run or Differs from the dry run (phase()). It is drawn from the answers the page
   already has and asks the server nothing.
   APSAMPLE1: "Try the sample" at the first step walks the start tool's synthetic shop (sample=true) through the same
   step endpoint; the server runs it with no token for Fabric. A second pill beside the status says which data the chat
   is on, "Sample shop" or "Your Fabric" (mode(), from the answer's `mode`). On the shop the dry run is the start
   tool's own answer and Create is not offered: "This is the sample shop, not your Fabric: it builds nothing."
   APFEAT2: "Download the review file" after the check, at Decide and at the dry run: review_plan's own file (the plan,
   the decisions this path recorded, the checks counted) with its Markdown report, read once through /app/api/build
   {action: review_file} and saved by the person from two links (a Blob each); nothing is written or kept.
   APFEAT2 (2): "Your choices so far", a folded list between the chat and its buttons: the workspace, the source, the
   schema, the decisions recorded and where the dry run builds, each with Change, which goes back to that step by the
   start tool's own steps (the Change of each choosing step, Decide, Change where to build). It is drawn from the
   answers the page already has; Change asks for a step, as a button does, and never writes.
   APFEAT2 (3): "Copy definition" in each dry-run item's "Show definition": the text shown, to the clipboard, with a
   status line that says it was copied (or, where the browser does not allow it, selects the text and says so).
   APPAR2: under an answer, question chips ("What was counted?", "Why is this link unsure?", ...) that open the
   disclosure on the page that answers it, move the focus there and scroll it into view (asks()). The answer is the
   page's own fixed text or the start tool's facts; a chip asks the server nothing and adds no text of its own.
   FD1: "Use it in Foundry" after the read-back (and on the sample shop's dry run, marked as the sample), when the build
   has a data agent, a semantic model or an ontology: the server's fixed text (foundry_step.py) drawn as a card with
   the instruction text and the names and ids to copy, the steps in Foundry, the prerequisites and the Learn pages.
   Nothing is sent to Foundry; the page asks the server nothing more for it.
   LC1 (care_code.py): the report's "Pipeline code" card (each issue by its rule, Fabric's text quoted, the fix) and,
   in the caretaker's update dry run, "What this update mends" and "Show the change against Fabric now" per notebook.
   LC2 (lifecycle.py, guided_care.lifecycle_view): "Open the Lifecycle view" on each report: the proposals over time
   (open, approved, rejected, undone) with their rule, class, evidence and Fabric's text; Approve (the update's dry run,
   then the Create dialog, which asks for a reason), Reject (a dialog with the reason) and Undo (its own dry run, then a
   dialog naming the notebooks); the versions with a diff between any two; and the audit log with whether each fix held.
   Every write waits for one of those dialogs.
   APDL1 (docLinks()): on a plan over several schemas, Check shows the links between two systems' documents (rules D0
   and D1) read-only, in the engine's own sentences: the rule and the two documents, the line, whether Accept is
   offered with the bridge in gold or why not, and the lines per company (ranked, counts only). There is no Accept
   here: the page says Accept is in the Krusgraph item's Decide step in Fabric.
   APDL2 (docLinksDry()): the dry run says in one line which document links the plan holds and, for one accepted in
   the item's Decide step, the bridge table the build would add in gold; text only, nothing here accepts a link. */
(function () {
  'use strict';
  var log = document.getElementById('app-log');
  var input = document.getElementById('app-input');
  var data = document.getElementById('app-lines');
  if (!log || !input || !data) return;
  // APFEAT1: the chat's head is sticky below the split width (app.css); its height is the page's scroll padding, so a
  // new bubble or a focused button is never under it. Only a CSS variable is set; the layout is the stylesheet's.
  var head = log.parentNode && log.parentNode.querySelector('.app-head');
  if (head && window.ResizeObserver) {
    new window.ResizeObserver(function () {
      document.documentElement.style.setProperty('--app-head-h', head.offsetHeight + 'px');
    }).observe(head);
  }
  var LINES = {};
  try { LINES = JSON.parse(data.textContent || '{}'); } catch (e) { LINES = {}; }
  var NAMES = LINES.names || { onto: 'Onto', thinker: 'Thinker', builder: 'Builder' };
  var POSE = { onto: 'point', thinker: 'think', builder: 'explain' };
  var state = {};
  var busy = false;
  var greeted = false;        // AP2b: one greeting: the start tool's own "Hi! ...", else the coach's line before it
  var target = null;          // AP2: where to build ({workspace, lakehouse}); null: the source's workspace
  var update = [];            // AP2: items the person chose to update in place (a dry run first)
  var careProduct = null;     // AP3: the data product an update in place is for (its id, as the server gave it)
  var lifeApprove = false;    // LC2: the dry run was opened by the Lifecycle view's Approve: Create asks for a reason
  var onSample = false;       // APSAMPLE1: the chat is on the synthetic shop (the last answer's mode)

  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k === 'cls') n.className = attrs[k];
      else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) n.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return n;
  }

  function face(who, pose) {
    var f = el('span', { cls: 'app-face', 'aria-hidden': 'true' });
    if (window.Mascots && window.Mascots.svg) f.innerHTML = window.Mascots.svg(who, { pose: pose || POSE[who], label: '', gaze: false });
    return f;
  }

  // APPOL1: with prefers-reduced-motion the log jumps to a new bubble instead of gliding to it
  function still() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
  function scrollDown(node) {
    if (node && node.scrollIntoView) node.scrollIntoView({ block: 'nearest', behavior: still() ? 'auto' : 'smooth' });
  }

  // A mascot's bubble: the name, then each part (a string becomes a paragraph).
  function say(who, parts, extra) {
    who = NAMES[who] ? who : 'onto';
    retireDecisions();
    var bub = el('div', { cls: 'app-bub' }, [el('span', { cls: 'app-who', text: NAMES[who] })]);
    (parts || []).forEach(function (p) { if (p) bub.appendChild(typeof p === 'string' ? el('p', { text: p }) : p); });
    var li = el('li', { cls: 'app-msg ' + who + (extra ? ' ' + extra : '') }, [face(who), bub]);
    log.appendChild(li);
    scrollDown(li);
    return li;
  }

  // APPOL2: a decision card answers for the plan as it was when it was drawn. Once a newer bubble follows, its buttons
  // are off (disabled, said in words) so no one decides again from a stale card; the newest Decide has live ones.
  // APPOL4: an earlier card is also one row: what it asked about and what was answered on it (in the colours of the
  // person's own bubble; the green "Decided by you" badge is the newest Decide's alone); the row opens to the card.
  function retireDecisions() {
    log.querySelectorAll('.app-dec:not(.superseded)').forEach(function (sec) {
      sec.classList.add('superseded');
      sec.querySelectorAll('.app-dec-opts button').forEach(function (b) { b.disabled = true; b.setAttribute('aria-disabled', 'true'); });
      var note = el('p', { cls: 'muted tiny app-dec-old', text: 'An earlier card: decide in the newest one below.' });
      var opts = sec.querySelector('.app-dec-opts');
      opts.parentNode.insertBefore(note, opts);
      opts.setAttribute('aria-describedby', note.id = 'app-dec-old-' + (++retired));
      var fold = sec.querySelector('.app-dec-fold');
      var answer = sec.getAttribute('data-answer');         // what the person answered on this very card, if anything
      if (!fold) { foldCard(sec, sec.getAttribute('data-what') || '', answer || 'Earlier card', answer ? 'said' : ''); return; }
      fold.open = false;
      if (answer) { var b = fold.querySelector('summary .app-badge'); b.textContent = answer; b.className = 'app-badge said'; }
    });
  }
  var retired = 0;

  // APPOL4: a card that is answered, or that a newer one replaced, is one row (what it is about, then the answer as a
  // badge) that opens to the whole card: the question, the rule, the counts and the options. A card that still waits
  // for the person is drawn in full. So Decide stays short after two or three decisions.
  function foldCard(sec, what, word, cls) {
    var sum = el('summary', null, [el('span', { cls: 'app-dec-what', text: what }), ' ', badge(word, cls)]);
    var fold = el('details', { cls: 'app-dec-fold' }, [sum].concat(Array.prototype.slice.call(sec.children)));
    sec.classList.add('folded');
    sec.appendChild(fold);
  }

  // APPOL2: a busy line ("Preparing the dry run of each item…") ends in words once the answer is in, not as a
  // sentence without an end. APPOL4: when the answer came, the busy bubble goes (no words): the answer's own bubble
  // follows and says it, so the same mascot does not speak twice in a row; a failure keeps its words.
  function settle(li, words) {
    var p = li && li.querySelector('.app-busy');
    if (!p) return;
    if (!words) { li.remove(); return; }
    p.classList.remove('app-busy');
    p.textContent = words;
  }

  // APPOL2: an answer that is not JSON (a proxy's 502 page, say) says what happened and what to do, in plain words
  function unread(r) {
    var code = r && r.status ? r.status : 0;
    if (code >= 500) {
      return { error: 'Krusgraph had a problem on its side (status ' + code + ') and sent no answer this page can read.',
        hint: 'Try again in a moment.', kind: 'server' };
    }
    return { error: 'The answer could not be read' + (code ? ' (status ' + code + ')' : '') + '.', hint: 'Try again in a moment.' };
  }

  function you(text) {
    var li = el('li', { cls: 'app-you', text: text });
    log.appendChild(li);
    return li;
  }

  function clearInput() { input.replaceChildren(); }

  // APPOL4: Start over begins a new conversation. What was said before is folded into one closed row above it, named
  // by the path it was on, so the new greeting is the first thing in view and nothing is lost: the row opens to the
  // whole earlier conversation, its links to Fabric included. Closed, its text is not announced again.
  function foldEarlier() {
    var old = Array.prototype.filter.call(log.children, function (li) { return !li.classList.contains('app-earlier'); });
    if (!old.length) return;
    var path = [state.workspace, state.source, state.schema].filter(Boolean).join(' \u203a ');
    var n = old.length;
    var inner = el('ol', { cls: 'app-earlier-log', 'aria-label': 'The earlier conversation' }, old);
    log.appendChild(el('li', { cls: 'app-earlier' }, [el('details', null, [
      el('summary', null, [el('span', { text: 'Earlier' + (path ? ': ' + path : ' in this session') }),
        el('small', { text: n + (n === 1 ? ' message' : ' messages') })]), inner])]));
  }

  // APFEAT1: a small icon on a chip whose label starts a known kind of step, by fixed rules on the label (first match);
  // drawn as inline SVG with DOM calls, aria-hidden, in the chip's own text colour; the label stays the button's name.
  // APFIX2: a primary "Next: <step>" chip gets the icon of the step it goes to, by the same rules on the step's name
  // ("Next: Check" the tick, "Next: Decide" the fork, "Next: Dry run" the eye, "Next: Create" the plus); NEXT is
  // taken off first, so "Next: Your data" and "Next: what now?" have none.
  var NEXT = /^next:\s*/i;
  var ICON_RULES = [
    [/^(start over|start something new|try again|dry run again)\b|\bagain$/i, 'again'],
    [/^back\b/i, 'back'],
    [/^(create|yes, create)\b/i, 'create'],
    [/\bdry run\b|^update\b/i, 'dry_run'],
    [/^(check(?! another)|run a check|count)\b/i, 'check'],    // APPOL4: "Check another schema" is a step back, not a tick
    [/^decide\b/i, 'decide']
  ];
  var ICON_PATHS = {
    again: 'M13 4.5A6 6 0 1 0 14 9M13 1.5v3h-3',
    back: 'M9.5 3.5 5 8l4.5 4.5M5.5 8H14',
    create: 'M8 2.5v11M2.5 8h11',
    dry_run: 'M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8 12.1 12.5 8 12.5 1.5 8 1.5 8ZM8 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',
    check: 'M2.5 8.5 6 12l7.5-8',
    decide: 'M8 14.5V8.5M8 8.5 3.5 4M8 8.5 12.5 4M3 7V3.5h3.5M13 7V3.5H9.5'
  };
  function iconFor(label) {
    var text = String(label || '').trim().replace(NEXT, '');
    for (var i = 0; i < ICON_RULES.length; i++) if (ICON_RULES[i][0].test(text)) return ICON_RULES[i][1];
    return null;
  }
  function icon(kind) {
    var NS = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'app-icon');
    svg.setAttribute('viewBox', '0 0 16 16');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.setAttribute('data-icon', kind);
    var path = document.createElementNS(NS, 'path');
    path.setAttribute('d', ICON_PATHS[kind]);
    svg.appendChild(path);
    return svg;
  }

  // APPAR2: question chips under an answer. Each names a part of the page that answers it: a <details> disclosure
  // (opened; the chip says aria-expanded and follows the disclosure's own toggle) or a part shown already (focused
  // with tabindex -1). A tap scrolls it into view and moves the focus there; the chip never closes anything.
  var asked = 0;
  function asks(list) {
    var rows = (list || []).filter(function (x) { return x && x.target; });
    if (!rows.length) return null;
    var box = el('div', { cls: 'app-ask', role: 'group', 'aria-label': 'Questions about this answer' });
    rows.forEach(function (x) {
      var t = x.target, fold = t.tagName === 'DETAILS';
      if (!t.id) t.id = 'app-ask-' + (++asked);
      var b = el('button', { type: 'button', cls: 'app-ask-q', 'aria-controls': t.id }, [el('span', { text: x.q })]);
      if (fold) {
        var mark = function () { b.setAttribute('aria-expanded', t.open ? 'true' : 'false'); };
        mark();
        t.addEventListener('toggle', mark);
      }
      b.addEventListener('click', function () {
        if (fold) { t.open = true; b.setAttribute('aria-expanded', 'true'); } else if (!t.hasAttribute('tabindex')) t.setAttribute('tabindex', '-1');
        var to = fold ? t.querySelector('summary') : t;
        if (t.scrollIntoView) t.scrollIntoView({ block: 'start', behavior: still() ? 'auto' : 'smooth' });
        if (to && to.focus) to.focus({ preventScroll: true });
      });
      box.appendChild(b);
    });
    return box;
  }

  // APPAR2: what the check read, in words: the page's fixed line (LINES.reads) with the place the person chose
  function readsBox() {
    if (!LINES.reads) return null;
    var place = [state.workspace, state.source, state.schema].filter(Boolean).join(' \u203a ');
    return el('details', { cls: 'app-reads' }, [el('summary', { text: 'What I read' }),
      el('p', { text: LINES.reads.replace('{place}', place || 'the schema you chose') })]);
  }

  // APPAR1: the header's status, one word set per phase; anything else is Draft
  var PHASES = { draft: 'Draft', stopped: 'Stopped', dry_run: 'Dry run ready', built: 'Created', not_built: 'Not created',
    read_back: 'Read back as the dry run', differs: 'Differs from the dry run' };
  var phaseEl = document.getElementById('app-phase');
  function phase(p) {
    if (!phaseEl) return;
    p = PHASES[p] ? p : 'draft';
    phaseEl.setAttribute('data-phase', p);
    var w = phaseEl.querySelector('.app-phase-w');
    if (w) w.textContent = PHASES[p];
  }

  // APSAMPLE1: the mode pill, "Sample shop" or "Your Fabric"; the words only through textContent
  var MODES = { sample: 'Sample shop', fabric: 'Your Fabric' };
  var modeEl = document.getElementById('app-mode');
  function mode(m) {
    m = MODES[m] ? m : 'fabric';
    onSample = m === 'sample';
    if (!modeEl) return;
    modeEl.setAttribute('data-mode', m);
    var w = modeEl.querySelector('.app-mode-w');
    if (w) w.textContent = MODES[m];
  }
  // where the chat is: the shop, or the three names of your own data (what a step button sends back)
  function here() {
    return onSample ? { sample: true } : { workspace: state.workspace, source: state.source, schema: state.schema };
  }
  function at(step) { return Object.assign(here(), { step: step }); }
  var USE_MINE = { label: 'Use my own Fabric', hint: 'Your workspaces, with your own sign-in', arguments: { step: 'workspace' } };

  function chip(b, onPick) {
    var label = el('span', { text: b.label });
    var kind = iconFor(b.label);
    var btn = el('button', { type: 'button', cls: 'app-chip' + (b.primary ? ' primary' : '') + (b.selected ? ' suggested' : '') + (kind ? ' has-icon' : '') },
      [kind ? icon(kind) : null, label, b.hint ? el('small', { text: b.hint }) : null]);
    if (b.disabled) { btn.disabled = true; btn.setAttribute('aria-disabled', 'true'); btn.title = b.disabled; }
    btn.addEventListener('click', function () { onPick(b); });
    return btn;
  }

  // The buttons under the log: one group with a legend, and the box for a typed name where a list is long.
  var lastOffer = null;        // APFEAT2: the buttons on show, offered again after the review file's links
  // APPGAP3 (d6): `apart` is one more group under its own legend after the typed box (the sample shop at step 1).
  function offer(legend, buttons, typed, apart) {
    lastOffer = [legend, buttons, typed, apart];
    clearInput();
    var set = el('fieldset', { cls: 'app-chips' }, [el('legend', { text: legend })]);
    buttons.forEach(function (b) { set.appendChild(chip(b, pick)); });
    input.appendChild(set);
    if (typed) {
      var id = 'app-type-' + Date.now();
      var box = el('input', { id: id, type: 'text', autocomplete: 'off', spellcheck: 'false', enterkeyhint: 'go' });
      var go = el('button', { type: 'button', cls: 'app-chip', text: 'Use this name' });
      var send = function () {
        var t = box.value.trim();
        if (!t || busy) return;
        input.dataset.focus = '1';
        you(t);
        run(Object.assign({}, typed, { text: t }));
      };
      go.addEventListener('click', send);
      box.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); send(); } });
      input.appendChild(el('div', { cls: 'app-type' }, [el('label', { for: id, text: 'Or type the name, or its beginning' }), box, go]));
    }
    if (apart && apart.buttons && apart.buttons.length) {
      var other = el('fieldset', { cls: 'app-chips app-apart' }, [el('legend', { text: apart.legend })]);
      apart.buttons.forEach(function (b) { other.appendChild(chip(b, pick)); });
      input.appendChild(other);
    }
    var first = input.querySelector('button:not([disabled])');
    if (first && input.dataset.focus === '1') first.focus({ preventScroll: true });
  }

  function pick(b) {
    if (busy) return;
    input.dataset.focus = '1';
    if (/^start over$/i.test(String(b.label || '').trim())) foldEarlier();
    // APPOL4: a button that only opens a confirm dialog (quiet) is not something the person said; the dialog's yes is
    if (!b.quiet) you(b.label);
    if (b.act) { b.act(); return; }
    var a = b.arguments || {};
    if (a.step === 'dry_run' && !a.sample) { dryRun(); return; }   // APSAMPLE1: the shop's dry run is a step
    run(a);
  }

  function setBusy(on) {
    busy = on;
    input.setAttribute('aria-busy', on ? 'true' : 'false');
    input.querySelectorAll('button, input').forEach(function (b) { if (on) b.disabled = true; });
    if (sofar) sofar.querySelectorAll('button').forEach(function (b) { b.disabled = on; });
  }

  // ---------------------------------------------------------------- APFEAT2 (2): your choices so far ---------------
  var sofar = null;             // the folded list, made on the first choice
  var made = { key: '', decided: null, build: '' };   // decisions and the build place, for the current three names
  var madeFor = {};             // APFIX2: what was learnt for other names, kept so a step back to them shows it again
  function sofarKey() { return [state.workspace, state.source, state.schema].join('\u0001'); }
  function sofarRows() {
    var c = { workspace: state.workspace, source: state.source, schema: state.schema };
    if (made.key !== sofarKey()) {
      // APFIX2: after another schema and back, the Decisions and Builds in rows of these names come back at once (they
      // stayed hidden until Decide or a dry run was shown again); they are the answers this page already had
      if (made.key) madeFor[made.key] = made;
      made = madeFor[sofarKey()] || { key: sofarKey(), decided: null, build: '' };
    }
    var rows = [];
    if (c.workspace) rows.push(['Workspace', c.workspace, 'the workspace', function () { run({ step: 'workspace' }); }]);
    if (c.workspace && c.source) rows.push(['Source', c.source, 'the source', function () { run({ workspace: c.workspace, step: 'source' }); }]);
    if (c.workspace && c.source && c.schema) rows.push(['Schema', c.schema, 'the schema', function () { run({ workspace: c.workspace, source: c.source, step: 'schema' }); }]);
    if (c.schema && made.decided !== null) rows.push(['Decisions', made.decided === 0 ? 'none recorded' : made.decided + ' recorded', 'the decisions',
      function () { run({ workspace: c.workspace, source: c.source, schema: c.schema, step: 'decide' }); }]);
    if (c.schema && made.build) rows.push(['Builds in', made.build, 'where to build', places]);
    return rows;
  }
  function sofarDraw() {
    var rows = sofarRows();
    if (!sofar) {
      if (!rows.length) return;
      sofar = el('details', { cls: 'app-sofar', id: 'app-sofar' }, [el('summary', null, [el('span', { cls: 'app-sofar-t', text: 'Your choices so far' }), el('span', { cls: 'app-sofar-n muted' })]),
        el('ul', { cls: 'app-sofar-l' })]);
      input.parentNode.insertBefore(sofar, input);
    }
    sofar.hidden = !rows.length;
    sofar.querySelector('.app-sofar-n').textContent = rows.length ? ' (' + rows.length + ')' : '';
    sofar.querySelector('.app-sofar-l').replaceChildren.apply(sofar.querySelector('.app-sofar-l'), rows.map(function (r) {
      var b = el('button', { type: 'button', cls: 'app-sofar-c' }, ['Change', el('span', { cls: 'visually-hidden', text: ' ' + r[2] })]);
      if (busy) b.disabled = true;
      b.addEventListener('click', function () {
        if (busy) return;
        input.dataset.focus = '1';
        you('Change ' + r[2]);
        r[3]();
      });
      return el('li', null, [el('span', { cls: 'app-sofar-k muted', text: r[0] }), el('strong', { cls: 'app-sofar-v', text: r[1] }), b]);
    }));
  }

  function kpis(c) {
    var items = [
      [c.tables, 'tables read', ''],
      [c.links, 'links proposed', ''],
      [(c.hold || 0) + ' of ' + (c.checks || 0), 'checks hold against the rows', c.checks && c.hold === c.checks ? 'ok' : (c.checks ? 'bad' : '')],
      [c.open_decisions, c.open_decisions === 1 ? 'needs you' : 'need you', c.open_decisions ? 'bad' : 'ok'],
      [c.doubled_totals, 'totals would count twice', c.doubled_totals ? 'bad' : 'ok']
    ];
    var ul = el('ul', { cls: 'check-kpis', 'aria-label': 'The check, counted' });
    items.forEach(function (x) {
      if (x[0] === undefined || x[0] === null) return;
      ul.appendChild(el('li', { cls: x[2] }, [el('span', { cls: 'check-kpi-v', text: String(x[0]) }), el('span', { cls: 'check-kpi-l', text: x[1] })]));
    });
    return ul;
  }

  function linksTable(m) {
    var links = (m && m.links) || [];
    var tables = (m && m.tables) || [];
    // APFIX1: a link that waits for a decision and was not counted is said apart, so the map's links add up to the Check's
    function proposed(r) { return (r.review === 'open' || r.review === 'proposed') && r.state !== 'passed' && r.state !== 'failed' && r.state !== 'stale'; }
    var waiting = links.filter(proposed).length;
    var d = el('details', null, [el('summary', { text: 'The map: ' + tables.length + ' tables, ' + (links.length - waiting) + ' links' +
      (waiting ? ' and ' + waiting + ' proposed' : '') })]);
    var keys = el('table', { cls: 'check-list' }, [el('caption', { text: 'Keys' }),
      el('thead', null, [el('tr', null, [el('th', { scope: 'col', text: 'Table' }), el('th', { scope: 'col', text: 'Key' }), el('th', { scope: 'col', text: 'Rule' })])])]);
    var kb = el('tbody');
    tables.forEach(function (t) { kb.appendChild(el('tr', null, [el('td', { text: t.name }), el('td', { text: (t.key || []).join(' + ') || 'no key' }), el('td', { text: t.rule || '' })])); });
    keys.appendChild(kb);
    var rel = el('table', { cls: 'check-list' }, [el('caption', { text: 'Links, counted against the rows' }),
      el('thead', null, [el('tr', null, ['From', 'To', 'Rule', 'Rows'].map(function (h) { return el('th', { scope: 'col', text: h }); }))])]);
    var rb = el('tbody');
    links.forEach(function (r) {
      // APFIX2: a link that holds says the rows the check counted, as a failed one says the rows not found
      var n = typeof r.rows_with_value === 'number' ? r.rows_with_value : null;
      var state = r.state === 'passed' ? ['ok', n === null ? 'holds' : 'holds: ' + n + (n === 1 ? ' row' : ' rows') + ' with a value'] :
        r.state === 'failed' ? ['bad', (r.orphans || 0) + ' not found'] :
        proposed(r) ? ['', 'proposed, not counted'] : ['', 'not counted'];
      rb.appendChild(el('tr', null, [
        el('td', { text: r.source + '.' + (r.source_cols || []).join('+') }),
        el('td', { text: r.target + '.' + (r.target_cols || []).join('+') }),
        el('td', { text: r.rule || '' }),
        el('td', { cls: state[0], text: state[1] })]));
    });
    rel.appendChild(rb);
    // APPOL1: a table that scrolls sideways is a focusable, named region, so a keyboard can scroll it (axe: scrollable-region-focusable)
    d.appendChild(el('div', { cls: 'app-table', tabindex: '0', role: 'region', 'aria-label': 'Keys' }, [keys]));
    d.appendChild(el('div', { cls: 'app-table', tabindex: '0', role: 'region', 'aria-label': 'Links, counted against the rows' }, [rel]));
    return d;
  }

  // APDL1: the links between two systems' documents (D0, D1) on Check, read-only. Every sentence is the engine's
  // (document_links.check_view: line, evidence, company_lines, WORDING, WHERE); this only draws them. No link has a
  // button: Accept is only in the Krusgraph item's Decide step in Fabric. A link that can be accepted is drawn in full;
  // the findings are folded under one line. Without a link (one schema, the sample shop) nothing is drawn.
  var DOC_BADGE = { accept: 'create', finding: 'wait', not_counted: 'skip' };
  function docLink(m) {
    var li = el('li', { cls: 'app-dlink', 'data-dlink': m.id, 'data-offer': m.offer });
    li.appendChild(el('p', { cls: 'app-dlink-head' }, [badge(m.offer_words, DOC_BADGE[m.offer] || 'skip'), ' ',
      el('strong', { text: m.rule + (m.rule_name ? ' (' + m.rule_name + ')' : '') + ': ' + m.documents })]));
    li.appendChild(el('p', { cls: 'app-dlink-line', text: m.line }));
    if (m.bridge) li.appendChild(el('p', { cls: 'app-dlink-bridge' }, ['Bridge in gold: ', el('code', { text: m.bridge })]));
    if (m.said) li.appendChild(el('p', { cls: 'muted tiny', 'data-said': m.offer === 'accept' ? 'builds' : 'why-not', text: m.said }));
    if (m.companies && (m.companies.lines || []).length) {
      li.appendChild(el('p', { cls: 'muted tiny', text: 'Per ' + m.companies.column + (m.companies.rule_words ? ': ' + m.companies.rule_words : '') + '.' }));
      li.appendChild(el('ul', { cls: 'app-dlink-cos', 'aria-label': 'Per ' + m.companies.column }, m.companies.lines.map(function (x) {
        return el('li', x.below ? { 'data-below': 'yes', text: x.text } : { text: x.text });
      })));
    }
    if ((m.counts || []).length) li.appendChild(el('details', null, [el('summary', { text: 'The counts' }),
      el('ul', null, m.counts.map(function (x) { return el('li', { text: x }); }))]));
    return li;
  }
  function docLinks(d) {
    if (!d || !(d.items || []).length) return null;
    var sec = el('section', { cls: 'app-dlinks', 'aria-label': 'Links between documents' });
    sec.appendChild(el('p', { cls: 'app-line', text: d.line }));
    sec.appendChild(el('p', { cls: 'muted tiny', text: d.wording }));
    sec.appendChild(el('p', { cls: 'app-dlink-where', text: d.where + (d.note ? ' ' + d.note : '') }));
    var first = d.items.filter(function (m) { return m.offer === 'accept'; });
    var rest = d.items.filter(function (m) { return m.offer !== 'accept'; });
    if (first.length) sec.appendChild(el('ul', { cls: 'app-dlink-list', 'aria-label': 'Links that can be accepted in Decide' }, first.map(docLink)));
    if (rest.length) {
      var n = rest.length;
      sec.appendChild(el('details', { cls: 'app-dlink-more' }, [el('summary', { text: n + (n === 1 ? ' more candidate' : ' more candidates') + ', not offered' }),
        el('ul', { cls: 'app-dlink-list' }, rest.map(docLink))]));
    }
    return sec;
  }

  // APDL2: the dry run's line on the document links the plan holds, and per link its state; text only, no button
  function docLinksDry(d) {
    if (!d || !d.line) return null;
    var sec = el('section', { cls: 'app-dlinks', 'aria-label': 'Links between documents in this build' });
    sec.appendChild(el('p', { cls: 'app-line', text: d.line }));
    if ((d.links || []).length) {
      sec.appendChild(el('details', { cls: 'app-dlink-more' }, [el('summary', { text: 'The document links' }),
        el('ul', { cls: 'app-dlink-list' }, d.links.map(function (m) {
          return el('li', { text: m.rule + ': ' + m.documents + ' (' + m.state + (m.bridge ? '; bridge ' + m.bridge : '') + ')' });
        }))]));
    }
    return sec;
  }

  // TBL1: the engine's sentences on a lakehouse's tables that its SQL analytics endpoint does not show yet (or folders
  // and files under Tables/ that are not Delta tables), and how the Sync SQL endpoint the person pressed went. Text only;
  // the button itself is one of v.buttons, Check again with sync_sql_endpoint, sent only when pressed.
  function tableGap(v) {
    var g = v.table_gap, y = v.sql_endpoint_sync;
    if (!(g && (g.words || []).length) && !y) return null;
    var sec = el('section', { cls: 'app-table-gap', 'data-gap': g ? g.state : 'none', 'aria-label': 'Tables not visible yet' });
    if (y) sec.appendChild(el('p', { cls: y.error ? 'app-line error' : 'app-line', 'data-sync': y.state || '',
      text: y.error ? y.error + (y.hint ? ' ' + y.hint : '') : y.words }));
    ((g && g.words) || []).forEach(function (x) { sec.appendChild(el('p', { cls: 'app-line', text: x })); });
    return sec;
  }

  // CONSENT1: the organisation has not approved the app: Microsoft's approval page, the text to send to the administrator
  // (to select and copy; the page sends nothing) and, where the operator has one, the contact address
  function approvalNote(a) {
    return el('div', { cls: 'app-approval', role: 'group', 'aria-label': 'Approval by your administrator' }, [
      el('p', null, [el('a', { href: a.approval_link, target: '_blank', rel: 'noopener', text: 'Open the approval page (administrators)' })]),
      el('p', { text: 'Not an administrator? Send this text to yours. This page sends nothing.' }),
      el('textarea', { cls: 'oauth-note', readonly: '', rows: '20', 'aria-label': 'A text to your administrator', text: a.message_to_admin }),
      a.help ? el('p', { cls: 'muted', text: a.help }) : null]);
  }

  function show(v, sent) {
    if (!greeted) {
      greeted = true;
      if (!/^Hi\b/.test(v.say || '')) say('onto', [LINES.hello]);
    }
    if (v.error) {
      phase('stopped');
      say('thinker', [LINES.error || 'That did not work.', v.error, v.hint || ''], 'error');
      offer('What now?', [{ label: 'Try again', arguments: sent }, { label: 'Start over', arguments: {} }]);
      return;
    }
    phase(v.stopped ? 'stopped' : 'draft');
    mode(v.mode);
    state = Object.assign({}, v.chosen || {});
    sofarDraw();
    if (v.match) {
      say('onto', [v.match.say]);
    } else if (v.stage === 'check') {
      var parts = [LINES.check, el('p', { cls: 'app-line', text: v.say })];
      if (v.skipped_line) parts.push(el('p', { cls: 'app-sample-note', text: v.skipped_line }));   // APPGAP3 (d7)
      if (v.counts) parts.push(kpis(v.counts));
      var gap = tableGap(v);                       // TBL1: tables the SQL analytics endpoint does not show yet
      if (gap) parts.push(gap);
      if (v.lines && v.lines.length) parts.push(el('ul', null, v.lines.map(function (x) { return el('li', { text: x }); })));
      if (v.review_error) parts.push(v.review_error);
      var docs = docLinks(v.document_links);       // APDL1: read-only; null on one schema and on the sample shop
      if (docs) parts.push(docs);
      var map = v.map ? linksTable(v.map) : null;
      var rules = v.rules && v.rules.length ? el('details', null, [el('summary', { text: 'The rules behind the links' }),
        el('ul', null, v.rules.map(function (x) { return el('li', { text: x }); }))]) : null;
      var reads = readsBox();
      parts.push(map, rules, reads);
      parts.push(asks([{ q: 'What was counted?', target: map }, { q: 'The rules behind the links', target: rules },
        { q: 'What can you read?', target: reads },
        { q: 'Where do I accept a document link?', target: docs && docs.querySelector('.app-dlink-where') }]));
      say('thinker', parts);
      say('builder', [v.next || LINES.next, onSample ? el('p', { cls: 'app-sample-note', text: v.closing || LINES.sample }) : (v.closing || LINES.nothing)]);
      offer('What now?', (v.buttons || []).concat(onSample ? [SEVERAL_SAMPLE, USE_MINE] : [reviewChip(), { label: 'Check another schema', arguments: { workspace: state.workspace, source: state.source, step: 'schema' } },
        { label: 'Start over', arguments: { step: 'workspace' } }]));
      return;
    } else if (v.stage === 'dry_run' && onSample) {
      showSampleDry(v);
      return;
    } else if (v.stage === 'decide') {
      showDecide(v);
      return;
    } else if (v.stage === 'shortcuts') {           // MLAPP1: the sample's dry run of the shortcuts (invented names)
      showShortcuts(v);
      return;
    } else if (v.stage === 'several') {             // MLAPP1: the sample's lakehouses, ticked as on your own Fabric
      say(v.who, [el('p', { cls: 'app-sample-note', text: v.sample_line }), v.say]);
      offer('What now?', [{ label: 'Back to the sample check', arguments: { sample: true, step: 'check' } }, USE_MINE]);
      severalOn(v);
      return;
    } else {
      var p = [v.say];
      if (v.line) p.push(el('p', { cls: 'app-line', text: v.line }));
      if (v.own_line) p.push(el('p', { cls: 'muted', text: v.own_line }));
      if (v.choices_error) p.push(v.choices_error);
      if (v.approval) p.push(approvalNote(v.approval));
      say(v.who, p);
    }
    var buttons = ((v.match && v.match.go) || []).concat(v.choices || [], v.buttons || []);
    if (!buttons.length) buttons = [{ label: 'Start over', arguments: { step: 'workspace' } }];
    if (v.resume && v.stage === 'workspace') buttons = [v.resume].concat(buttons);   // APPOL1: continue after a reload
    // APSAMPLE1, APPGAP3 (d6): the sample is its own group under the workspaces, or first where none can be used
    var sampleFirst = v.sample && v.stage === 'workspace' && v.sample.first;
    var apart = v.sample && v.stage === 'workspace' && !sampleFirst ? { legend: v.sample.apart, buttons: [v.sample] } : null;
    if (sampleFirst) buttons = [v.sample].concat(buttons);
    var legend = v.stopped ? 'What now?' : v.stage === 'workspace' ? (sampleFirst ? 'Try the sample, or choose a workspace' : 'Choose a workspace') : v.stage === 'source' ? 'Choose a source' :
      v.stage === 'schema' ? 'Choose a schema' : 'Your answer';
    var typed = (v.choices && v.choices.length && !v.stopped) ? Object.assign({}, state, { step: v.stage }) : null;
    offer(legend, buttons, typed, apart);
    severalOn(v);                                   // MLAPP1: tick several schemas, or several lakehouses
  }

  // ---------------------------------------------------------------- MLAPP1: several schemas, several lakehouses ------
  // The schema step's tick boxes (two to four schemas, one plan) and the source step's (two or more lakehouses, through
  // schema shortcuts: a dry run, a confirm dialog, then the schema step over the product lakehouse). The words are the
  // server's (guided_lakehouses.WORDS); the button counts what is ticked. The sample shop does the same on invented names.
  function ticks(s, onGo, opts) {
    var id = 'app-sev-' + (++ticks.n);
    var boxes = [];
    var go = el('button', { type: 'button', cls: 'app-chip primary app-sev-go' });
    var set = el('fieldset', { cls: 'app-several', 'aria-describedby': id + '-d' }, [el('legend', { text: s.legend }),
      el('p', { id: id + '-d', cls: 'muted tiny', text: s.line })]);
    var list = el('div', { cls: 'app-ticks' });
    (opts || s.options || []).forEach(function (o, i) {
      var cb = el('input', { type: 'checkbox', id: id + '-' + i });
      cb.value = o.value || o.label;
      cb.checked = !!o.checked;
      boxes.push(cb);
      cb.addEventListener('change', mark);
      list.appendChild(el('label', { cls: 'app-tick', for: id + '-' + i }, [cb, el('span', { text: o.label }), o.hint ? el('small', { text: o.hint }) : null]));
    });
    function ticked() { return boxes.filter(function (b) { return b.checked; }).map(function (b) { return b.value; }); }
    function mark() {
      var n = ticked().length;
      var ok = n >= (s.min || 0) && n <= (s.max || 99);
      go.textContent = ok ? String(s.button).replace('{n}', n) : s.none;
      go.disabled = !ok;
      go.setAttribute('aria-disabled', ok ? 'false' : 'true');
    }
    go.addEventListener('click', function () {
      if (busy || go.disabled) return;
      input.dataset.focus = '1';
      you(go.textContent);
      onGo(ticked());
    });
    set.appendChild(list);
    set.appendChild(go);
    mark();
    input.appendChild(set);
    return set;
  }
  ticks.n = 0;
  var SEVERAL_SAMPLE = { label: 'Several lakehouses, on the sample', hint: 'Invented lakehouses: nothing is read or created', arguments: { sample: true, step: 'several' } };
  var lakeAsk = null;          // the ticked lakehouses (and schemas) of the dry run on show

  function severalOn(v) {
    var s = v.several;
    if (!s || v.stopped || !(s.options || []).length) return;
    if (s.kind === 'schemas') {
      ticks(s, function (names) {
        if (onSample) { run({ sample: true, step: 'check' }); return; }
        run({ workspace: state.workspace, source: state.source, schema: names.join('+'), step: 'check' });
      });
    } else {
      ticks(s, function (names) { shortcutsDry({ lakehouses: names }); });
    }
  }

  function shortcutsDry(ask) {
    lakeAsk = ask;
    if (onSample) { run(Object.assign({ sample: true, step: 'several' }, ask)); return; }
    var reading = say('builder', [el('p', { cls: 'app-busy', text: 'Preparing the dry run of the shortcuts' })]);
    setBusy(true);
    api(Object.assign({ action: 'shortcuts', workspace: state.workspace }, ask)).then(function (v) {
      settle(reading, v.error ? 'The dry run did not come back.' : '');
      setBusy(false);
      if (v.error) { lakesFailed(v, function () { shortcutsDry(ask); }); return; }
      showShortcuts(v);
    });
  }

  function lakesFailed(v, again) {
    phase('stopped');
    say('thinker', [LINES.error || 'That did not work.', v.error, v.consent ? el('p', { cls: 'app-consent', text: v.consent }) : null, v.hint || '', upgradeLink(v)], 'error');
    offer('What now?', [{ label: 'Try again', act: again }, backToSources()]);
  }

  function backToSources() {
    return onSample ? { label: 'Back to the lakehouses', arguments: { sample: true, step: 'several' } }
      : { label: 'Back to the sources', arguments: { workspace: state.workspace, step: 'source' } };
  }

  var STATE_WORDS = { create: ['New', 'create'], reused: ['Already there', 'mine'], in_place: ['Already a schema', 'mine'] };
  function showShortcuts(v) {
    phase('draft');
    var parts = [];
    if (v.sample_line) parts.push(el('p', { cls: 'app-sample-note', text: v.sample_line }));
    var p = v.product || {};
    parts.push(el('p', { cls: 'app-line', text: 'Dry run of the schema shortcuts' + (p.name ? ' into ' + p.name : '') + '. Nothing is created yet.' }));
    if (p.name) parts.push(el('p', { cls: 'muted', text: p.refused ? p.name + ': ' + p.refused : p.new ? p.name + ' is a new lakehouse with schemas, made on Create.' : p.suggested ? p.name + ' is suggested by its name: a lakehouse with schemas.' : '' }));
    if ((v.shortcuts || []).length) {
      parts.push(el('ul', { cls: 'app-items', 'aria-label': 'The schema shortcuts' }, v.shortcuts.map(function (e) {
        var w = STATE_WORDS[e.state] || ['', ''];
        return el('li', { cls: 'app-item' }, [el('div', { cls: 'app-item-h' }, [el('strong', { text: e.name }),
          el('span', { cls: 'muted', text: '\u2192 ' + e.lakehouse + ' / ' + e.schema + (e.tables !== null && e.tables !== undefined ? ' (' + e.tables + ' tables)' : '') }),
          e.clash ? badge('Clash', 'refuse') : badge(w[0], w[1])]), e.clash ? el('p', { cls: 'muted', text: e.clash }) : null]);
      })));
    }
    if ((v.refused || []).length) {
      parts.push(el('p', { cls: 'app-line', text: 'Refused' }));
      parts.push(el('ul', { cls: 'app-refused' }, v.refused.map(function (r) { return el('li', null, [el('strong', { text: r.lakehouse }), ': ' + r.reason]); })));
    }
    parts.push(el('p', { text: v.needs }));
    if (v.consent) parts.push(el('p', { cls: 'app-consent', text: v.consent }));
    parts.push(el('p', { cls: 'muted', text: v.links }));
    if ((v.lines || []).length) parts.push(el('details', null, [el('summary', { text: 'The dry run in full' }), el('ul', null, v.lines.map(function (x) { return el('li', { text: x }); }))]));
    if (!v.ready && (v.why || []).length && !v.sample_line) parts.push(el('p', { cls: 'muted', text: 'Create is off: ' + v.why.join(' ') }));
    say('builder', parts);
    var n = (v.shortcuts || []).filter(function (e) { return e.state === 'create' && !e.clash; }).length;
    var buttons = [];
    if (v.ready && v.confirm && n) buttons.push({ label: 'Create ' + (n === 1 ? 'this shortcut' : 'these ' + n + ' shortcuts') + '\u2026', primary: true, quiet: true, act: function () { confirmShortcuts(v); } });
    if (v.then) buttons.push({ label: 'Next: the schemas of ' + v.then.product, primary: true, act: function () { sampleSchemas(v.then); } });
    buttons.push(backToSources());
    if (onSample) buttons.push(USE_MINE);
    offer('What now?', buttons);
    if ((v.pick || []).length) {
      ticks({ legend: 'Change the schemas', line: 'Untick a schema to leave its shortcut out, then dry run again.', button: 'Dry run again with {n} schemas', none: 'Tick one schema or more', min: 1, max: 10 },
        function (vals) {
          var schemas = {};
          (lakeAsk && lakeAsk.lakehouses || v.lakehouses || []).forEach(function (l) { schemas[l] = []; });
          vals.forEach(function (x) { var i = x.indexOf('\u0001'); (schemas[x.slice(0, i)] = schemas[x.slice(0, i)] || []).push(x.slice(i + 1)); });
          shortcutsDry({ lakehouses: v.lakehouses, schemas: schemas });
        },
        v.pick.map(function (x) { return { label: x.lakehouse + ' / ' + x.schema, hint: x.tables + ' tables', value: x.lakehouse + '\u0001' + x.schema, checked: x.ticked }; }));
    }
  }

  function sampleSchemas(then) {
    say('onto', [el('p', { cls: 'app-sample-note', text: LINES.sample }), then.line]);
    offer('What now?', [backToSources(), USE_MINE]);
    ticks(then.several, function () { run({ sample: true, step: 'check' }); });
  }

  function confirmShortcuts(v) {
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var todo = (v.shortcuts || []).filter(function (e) { return e.state === 'create' && !e.clash; });
    var p = v.product || {};
    var h = el('h2', { id: 'app-confirm-h', tabindex: '-1', text: 'Create ' + todo.length + ' schema shortcut' + (todo.length === 1 ? '' : 's') + ' in ' + p.name + '?' });
    var cancel = el('button', { type: 'button', cls: 'app-chip', text: 'Cancel' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: 'Yes, create the shortcuts' });
    dialog = el('dialog', { cls: 'app-dialog', 'aria-labelledby': 'app-confirm-h', 'aria-describedby': 'app-confirm-d' }, [
      h,
      el('p', { id: 'app-confirm-d', text: (p.new ? 'First the lakehouse ' + p.name + ', with schemas. ' : '') + 'As you, with your own Microsoft sign-in. Nothing is copied, overwritten or deleted.' }),
      el('ol', { cls: 'app-confirm-list' }, todo.map(function (e) {
        return el('li', null, [el('strong', { text: e.name }), ' ', el('span', { cls: 'muted', text: '\u2192 ' + e.lakehouse + ' / ' + e.schema })]);
      })),
      el('div', { cls: 'app-dialog-b' }, [cancel, go])
    ]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', function () { close(); input.dataset.focus = '1'; showShortcuts(v); });
    dialog.addEventListener('cancel', function () { setTimeout(function () { if (opener && opener.focus) opener.focus(); }, 0); });
    go.addEventListener('click', function () {
      dialog.close();
      input.dataset.focus = '1';
      you('Yes, create ' + todo.map(function (e) { return e.name; }).join(', '));
      var busyLine = say('builder', [el('p', { cls: 'app-busy', text: 'Creating the shortcuts, as you' })]);
      setBusy(true);
      api(Object.assign({ action: 'shortcuts_create', workspace: state.workspace, confirm: v.confirm }, lakeAsk || { lakehouses: v.lakehouses })).then(function (got) {
        settle(busyLine, got.error ? 'That did not finish.' : '');
        setBusy(false);
        madeShortcuts(got);
      });
    });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  function madeShortcuts(got) {
    if (got.error && !(got.created || []).length) { lakesFailed(got, function () { shortcutsDry(lakeAsk); }); return; }
    var parts = (got.lines || []).map(function (x) { return el('p', { text: x }); });
    if (got.error) parts.push(el('p', { cls: 'muted', text: got.error }));
    if (got.next) parts.push(el('p', { cls: 'app-line', text: got.next }));
    if (got.links) parts.push(el('p', { cls: 'muted', text: got.links }));
    say('builder', parts);
    offer('What now?', [{ label: 'Next: the schemas of ' + got.product, primary: true, arguments: { workspace: state.workspace, source: got.product, step: 'schema' } },
      backToSources()]);
  }

  // ---------------------------------------------------------------- AP2: Decide ----------------------------------
  function badge(text, cls) { return el('span', { cls: 'app-badge' + (cls ? ' ' + cls : ''), text: text }); }

  function decisionCard(d) {
    var sec = el('section', { cls: 'app-dec' + (d.decided ? ' decided' : ''), 'aria-label': d.question, 'data-what': d.what || d.item || '' });
    sec.appendChild(el('p', { cls: 'app-dec-q', text: d.question }));
    if (d.rule) sec.appendChild(el('p', { cls: 'muted tiny', text: 'Proposed by the rule ' + d.rule + (d.rule_words ? ': ' + d.rule_words : '') + '.' }));
    if (d.evidence && d.evidence.length) sec.appendChild(el('ul', null, d.evidence.map(function (x) { return el('li', { text: x }); })));
    var opts = el('div', { cls: 'app-dec-opts', role: 'group', 'aria-label': 'Your answer' });
    (d.options || []).forEach(function (o) {
      var btn = el('button', { type: 'button', cls: 'app-chip' + (o.selected ? ' suggested' : '') }, [el('span', { text: o.label }), el('small', { text: o.words })]);
      if (o.selected) { btn.setAttribute('aria-pressed', 'true'); btn.disabled = true; }
      btn.addEventListener('click', function () {
        if (busy) return;
        input.dataset.focus = '1';
        sec.setAttribute('data-answer', o.label);
        you(o.label + ': ' + (d.what || d.item) + '.');
        run(Object.assign(at('decide'), { decide: { item: d.item, review: o.review } }));
      });
      opts.appendChild(btn);
    });
    sec.appendChild(opts);
    if (d.decided) foldCard(sec, d.what || d.item || '', d.decided, 'mine');
    return sec;
  }

  function showDecide(v) {
    if (made.key !== sofarKey()) sofarRows();
    // APFIX2: an answered decision is on its card, and v.decided lists only the ones without a card here
    made.decided = (v.decisions || []).filter(function (d) { return d.decided; }).length + (v.decided || []).length;
    sofarDraw();
    var parts = [LINES.decide || '', el('p', { cls: 'app-line', text: v.say })];
    var open = [];
    (v.decisions || []).forEach(function (d) { var c = decisionCard(d); parts.push(c); if (!d.decided) open.push(c); });
    // APPAR2: the evidence of the first open card (the counts and the rule), else its question
    if (open.length) parts.push(asks([{ q: open.length === 1 ? 'Why is this link unsure?' : 'Why are these links unsure?',
      target: open[0].querySelector('ul') || open[0].querySelector('.app-dec-q') }]));
    if (v.decided && v.decided.length) parts.push(el('ul', { cls: 'app-decided' }, v.decided.map(function (x) { return el('li', { text: x }); })));
    if (v.review_error) parts.push(v.review_error);
    say('thinker', parts);
    var buttons = (v.buttons || []).map(function (b) { return Object.assign({}, b, { hint: b.why || '' }); });
    if (!onSample) buttons.push(reviewChip());     // the review file is review_plan's on your own source; the shop has none
    buttons.push({ label: 'Back to the check', arguments: at('check') });
    if (onSample) buttons.push(USE_MINE);
    offer('What now?', buttons);
    if (!(v.decisions || []).length || !v.open) return;
    var first = log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts button:not([disabled])');   // APPOL4: a card that still waits
    if (first && input.dataset.focus === '1') first.focus({ preventScroll: true });
    // APPGAP1 PR 3: a card taller than the chat column showed its question and evidence with Accept and Reject cut off
    // below; the waiting card's answers are brought into view (the evidence stays above them, one scroll away)
    var opts = log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts');
    if (opts) scrollDown(opts);
  }

  // ---------------------------------------------------------------- AP2: the build API -----------------------------
  function api(body) {
    return fetch('/app/api/build', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    }).then(function (r) {
      if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
      return r.json().catch(function () { return unread(r); });
    }).catch(function () { return { error: 'Krusgraph could not be reached.' }; });
  }

  // APMKT1: a write refused by the trial or subscription (kind upgrade) also links to the Marketplace offer
  function upgradeLink(v) {
    return v.kind === 'upgrade' && /^https:\/\//.test(v.upgrade_url || '') ?
      el('p', {}, [el('a', { href: v.upgrade_url, rel: 'noopener' }, ['Subscribe through Microsoft Marketplace'])]) : null;
  }

  function failed(v, again) {
    if (v.kind === 'upgrade' && v.subscribe) { subscribeStep(v); return; }   // APBUY1: one step to the free month
    phase('stopped');
    say('thinker', [LINES.error || 'That did not work.', v.error, v.hint || '', upgradeLink(v)], 'error');
    offer('What now?', [{ label: 'Try again', act: again }, { label: 'Back to Decide', arguments: { workspace: state.workspace, source: state.source, schema: state.schema, step: 'decide' } }]);
  }

  // APBUY1: Create refused for want of a plan. One step: the free month in Microsoft Marketplace (the purchase is
  // Microsoft's, with the person's own work sign-in), who can buy, a note to copy for that person, and Check again,
  // which re-reads the subscription and, once it is active, shows the same dry run's Create step again.
  var subscribeN = 0;
  function subscribeSection(st, lead) {
    var id = 'app-sub-' + (++subscribeN);
    var h = el('h3', { id: id, cls: 'app-verify-h', tabindex: '-1', text: st.title });
    var sec = el('section', { cls: 'app-subscribe', 'aria-labelledby': id }, [h]);
    if (lead) sec.appendChild(lead);
    (st.lines || []).forEach(function (x) { sec.appendChild(el('p', { text: x })); });
    if (/^https:\/\//.test(st.buy_url || '')) {
      sec.appendChild(el('p', { cls: 'ctas' }, [el('a', { cls: 'btn primary app-buy', href: st.buy_url, target: '_blank', rel: 'noopener noreferrer', text: st.buy_label })]));
    }
    if (st.note) {
      sec.appendChild(el('h4', { text: st.note_label }));
      var pre = el('pre', { cls: 'app-def app-note', tabindex: '0', 'aria-label': st.note_label, text: st.note });
      sec.appendChild(copyButton(st.note, pre, 'Copy the note', 'for the person who can buy', 'the note'));
      sec.appendChild(pre);
    }
    return { sec: sec, h: h };
  }

  function subscribeStep(v) {
    phase('stopped');
    var st = v.subscribe;
    var lead = v.pending && v.say ? el('p', { cls: 'app-line', text: v.say }) : v.error ? el('p', { cls: 'muted', text: v.error }) : null;
    var got = subscribeSection(st, lead);
    say('thinker', [got.sec], 'subscribe');
    var buttons = [];
    if (st.trial) buttons.push({ label: st.trial.label, primary: true, quiet: true, act: function () { askTrial(v); } });
    buttons.push({ label: st.check_again || 'Check again', primary: !st.trial, act: function () { checkAgain('check_again'); } });
    buttons.push({ label: 'Back to Decide', arguments: { workspace: state.workspace, source: state.source, schema: state.schema, step: 'decide' } });
    offer('What now?', buttons);
    got.h.focus({ preventScroll: true });
  }

  // APBUY1 (app_trial.py, behind a switch): the organisation's trial, after a confirm dialog that says it is for
  // everyone in the organisation, one per organisation, and that nothing is bought
  function askTrial(v) {
    var t = v.subscribe.trial;
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var h = el('h2', { id: 'app-trial-h', tabindex: '-1', text: t.confirm_title });
    var cancel = el('button', { type: 'button', cls: 'app-chip', text: 'Cancel' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: t.yes });
    dialog = el('dialog', { cls: 'app-dialog', 'aria-labelledby': 'app-trial-h', 'aria-describedby': 'app-trial-d' }, [
      h, el('p', { id: 'app-trial-d', text: t.confirm }), el('div', { cls: 'app-dialog-b' }, [cancel, go])]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', function () { close(); input.dataset.focus = '1'; subscribeStep(v); });
    dialog.addEventListener('cancel', function () { setTimeout(function () { if (opener && opener.focus) opener.focus(); }, 0); });
    go.addEventListener('click', function () { dialog.close(); input.dataset.focus = '1'; you(t.yes); checkAgain('start_trial'); });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  // APBUY1: the trial's quiet line when /app opens (days left); near the end and after it, the step to buy as well
  function planLine() {
    // the server puts it in the page (id app-trial): opening /app, the sample shop included, asks no endpoint for it
    var node = document.getElementById('app-trial');
    var tr = null;
    try { tr = node ? JSON.parse(node.textContent) : null; } catch (e) { tr = null; }
    if (!tr) return;
    if (tr.subscribe) say('thinker', [subscribeSection(tr.subscribe, null).sec], 'subscribe');
    else say('thinker', [el('p', { cls: 'muted app-trial-line', text: tr.words })]);
  }

  function checkAgain(action) {
    var reading = say('builder', [el('p', { cls: 'app-busy', text: action === 'start_trial' ? 'Starting the trial and making the dry run again' : action === 'resume' ? 'Reading your subscription and making the dry run again' : 'Reading your subscription again' })]);
    setBusy(true);
    api({ action: action }).then(function (v) {
      settle(reading, '');
      setBusy(false);
      if (v.kind === 'upgrade' && v.subscribe) { subscribeStep(v); return; }
      if (v.error) { failed(v, function () { checkAgain(action); }); return; }
      if (v.expired) {
        say('builder', [el('p', { cls: 'app-line', text: v.say })]);
        offer('What now?', [Object.assign({ primary: true }, v.again)]);
        return;
      }
      if (v.say) say('builder', [el('p', { cls: 'app-line', text: v.say })]);
      if (v.dry) showDry(v.dry);
    });
  }

  // ---------------------------------------------------------------- AP2: the dry run -------------------------------
  function dryRun() {
    var reading = say('builder', [el('p', { cls: 'app-busy', text: 'Preparing the dry run of each item' })]);
    setBusy(true);
    var body = { action: 'dry_run', workspace: state.workspace, source: state.source, schema: state.schema, update: update };
    if (target) body.target = target;
    if (careProduct) body.product = careProduct;
    api(body).then(function (v) {
      settle(reading, v.error ? 'The dry run did not come back.' : '');
      setBusy(false);
      if (v.error) { failed(v, dryRun); return; }
      showDry(v);
    });
  }

  function itemRow(x) {
    var li = el('li', { cls: 'app-item a-' + x.action, 'data-kind': x.kind || '' });
    li.appendChild(el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: x.label }), badge(x.badge, x.action)]));
    if (x.words) li.appendChild(el('p', { text: x.words }));
    if (x.consent) {
      li.appendChild(el('p', { cls: 'warn', text: [x.consent.error, x.consent.hint].filter(Boolean).join(' ') }));
      if (x.consent.steps) li.appendChild(el('ol', null, x.consent.steps.map(function (s) { return el('li', { text: s }); })));
    }
    if (x.definition) {
      var pre = el('pre', { cls: 'app-def', tabindex: '0', text: x.definition });
      li.appendChild(el('details', null, [el('summary', { text: 'Show definition' }), copyButton(x.definition, pre, 'Copy definition', 'of ' + x.name, 'the definition of ' + x.name), pre]));
    }
    if (x.change && x.change.length) li.appendChild(changeBox(x));
    if (x.created && x.created.length) {
      li.appendChild(el('ul', { cls: 'app-links', 'aria-label': 'Open in Fabric' }, x.created.map(function (c) {
        return el('li', null, [el('a', { href: c.url, target: '_blank', rel: 'noopener noreferrer', text: 'Open ' + c.name + ' in Fabric' })]);
      })));
    }
    if (x.steps && x.steps.length) {
      li.appendChild(el('details', null, [el('summary', { text: 'Left to do in Fabric' }), el('ol', null, x.steps.map(function (s) { return el('li', { text: s }); }))]));
    }
    return li;
  }

  // LC1: an update in place from the caretaker shows each notebook's change against the notebook in Fabric now
  function changeBox(x) {
    var kids = [el('summary', { text: 'Show the change against Fabric now' })];
    x.change.forEach(function (n) {
      kids.push(el('p', { cls: 'app-change-w', text: n.words }));
      if (n.diff) kids.push(el('pre', { cls: 'app-def app-diff', tabindex: '0', 'aria-label': 'The change to ' + n.name, text: n.diff + (n.cut ? '\n… (' + n.cut + ')' : '') }));
    });
    return el('details', { cls: 'app-change' }, kids);
  }

  // APSAMPLE1: the dry run on the synthetic shop: the start tool's own answer, each item with its one line. Create is
  // shown as not available, with the reason in words; the way on is your own Fabric.
  function showSampleDry(v) {
    phase('dry_run');
    var parts = [el('p', { cls: 'app-line', text: v.say })];
    parts.push(el('ul', { cls: 'app-items', 'aria-label': 'What the dry run on the sample shop names' }, (v.dry_runs || []).map(function (x) {
      return el('li', { cls: 'app-item a-dry' }, [el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), badge('Dry run', '')]),
        el('p', { text: x.line })]);
    })));
    if (v.decided && v.decided.length) parts.push(el('ul', { cls: 'app-decided', 'aria-label': 'Decided by you' }, v.decided.map(function (x) { return el('li', { text: 'Decided by you: ' + x }); })));
    parts.push(el('p', { cls: 'app-sample-note', text: v.sample_line || LINES.sample }));
    say('builder', parts);
    var next = function () {
      return [{ label: 'Create', hint: 'Not on the sample shop', disabled: v.sample_line || LINES.sample },
        Object.assign({}, USE_MINE, { primary: true }),
        { label: 'Back to Decide', arguments: at('decide') },
        { label: 'Start the sample again', arguments: { sample: true } }];
    };
    offer('What now?', next().concat(v.foundry ? [foundryChip(v.foundry, next)] : []));   // FD1, marked as the sample
  }

  // APFEAT2 (3): a copy button with its own status line (role status, read out once); text is set with textContent only.
  // The button is named "Copy definition of <item>"; after a copy it says "Copied" for a moment and the line says what.
  function copyButton(text, pre, words, of, what) {
    var said = el('span', { cls: 'app-copy-s muted tiny', role: 'status' });
    var word = el('span', { text: words });
    var tail = el('span', { cls: 'visually-hidden', text: ' ' + of });
    var b = el('button', { type: 'button', cls: 'app-chip app-copy' }, [word, tail]);
    var timer = null;
    function tell(t, copied) {
      said.textContent = t;
      word.textContent = copied ? 'Copied' : words;
      tail.textContent = copied ? '' : ' ' + of;
      if (timer) clearTimeout(timer);
      if (copied) timer = setTimeout(function () { word.textContent = words; tail.textContent = ' ' + of; }, 2500);
    }
    function select() {
      try {
        var r = document.createRange();
        r.selectNodeContents(pre);
        var sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(r);
        pre.focus({ preventScroll: true });
      } catch (e) { /* nothing to select */ }
      tell('This browser did not allow copying: the text is selected, so copy it with the keyboard.', false);
    }
    b.addEventListener('click', function () {
      if (!navigator.clipboard || !navigator.clipboard.writeText) { select(); return; }
      navigator.clipboard.writeText(text).then(function () { tell('Copied ' + what + '.', true); }, select);
    });
    return el('div', { cls: 'app-copy-row' }, [b, said]);
  }

  // FD1: "Use it in Foundry". The card is the server's text only (textContent); the focus moves to its heading so a
  // keyboard reads it from the top and Tab reaches its copy buttons and links; the buttons below are `again` once more.
  var foundryN = 0;
  function foundryStep(f, again) {
    var id = 'app-fdy-' + (++foundryN);
    var h = el('h3', { id: id, cls: 'app-verify-h', tabindex: '-1', text: f.title });
    var sec = el('section', { cls: 'app-fdy', 'aria-labelledby': id }, [el('div', { cls: 'app-item-h' }, [h, badge('Preview', 'fdy')])]);
    if (f.sample) sec.appendChild(el('p', { cls: 'app-sample-note', text: f.sample_line || LINES.sample }));
    sec.appendChild(el('p', { text: f.preview + ' ' + f.tested }));
    sec.appendChild(el('p', { cls: 'muted', text: f.nothing }));
    sec.appendChild(el('h4', { text: 'What it uses' }));
    sec.appendChild(el('ul', { cls: 'app-fdy-items' }, (f.items || []).map(function (x) {
      return el('li', null, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: ' ' + x.label })]);
    })));
    var ids = el('pre', { cls: 'app-def', tabindex: '0', 'aria-label': 'Names and ids', text: f.ids });
    sec.appendChild(copyButton(f.ids, ids, 'Copy names and ids', 'of the built items', 'the names and ids'));
    sec.appendChild(ids);
    if (!f.sample) sec.appendChild(el('p', { cls: 'muted tiny', text: f.endpoint_note }));
    sec.appendChild(el('h4', { text: 'Instruction text for the Foundry agent' }));
    var text = el('pre', { cls: 'app-def', tabindex: '0', 'aria-label': 'Instruction text for the Foundry agent', text: f.instruction });
    sec.appendChild(copyButton(f.instruction, text, 'Copy instruction text', 'for the Foundry agent', 'the instruction text'));
    sec.appendChild(text);
    sec.appendChild(el('h4', { text: 'Steps in Foundry' }));
    sec.appendChild(el('ol', { cls: 'app-next' }, (f.steps || []).map(function (x) { return el('li', { text: x }); })));
    sec.appendChild(el('h4', { text: 'Before you start' }));
    sec.appendChild(el('ul', null, (f.prerequisites || []).map(function (x) { return el('li', { text: x }); })));
    sec.appendChild(el('p', { text: f.leaves }));
    sec.appendChild(el('h4', { text: 'Microsoft Learn, read ' + f.read_on }));
    sec.appendChild(el('ul', { cls: 'app-links' }, (f.learn || []).map(function (x) {
      return el('li', null, [el('a', { href: x.url, target: '_blank', rel: 'noopener noreferrer', text: x.label })]);
    })));
    say('builder', [sec], 'foundry');
    offer('What now?', again);
    h.focus({ preventScroll: true });
    if (h.scrollIntoView) h.scrollIntoView({ block: 'start', behavior: still() ? 'auto' : 'smooth' });
  }
  function foundryChip(f, again) {
    return { label: 'Use it in Foundry', hint: 'The steps and the text to copy', act: function () { foundryStep(f, again()); } };
  }

  var lastDry = null;
  function showDry(v) {
    lastDry = v;
    phase('dry_run');
    mode('fabric');
    var t = v.target || {};
    if (v.chosen) state = Object.assign({}, state, v.chosen);
    if (made.key !== sofarKey()) sofarRows();
    made.decided = (v.decided || []).length;
    made.build = t.line || '';
    sofarDraw();
    var parts = [LINES.build || '', el('p', { cls: 'app-line', text: v.say })];
    parts.push(el('p', null, [el('span', { cls: 'muted', text: 'Builds in: ' }), el('strong', { cls: 'app-target', text: t.line || '' })]));
    var where = t.words && t.words.length ? el('details', null, [el('summary', { text: 'Where exactly, and why' }), el('ul', null, t.words.map(function (x) { return el('li', { text: x }); }))]) : null;
    if (where) parts.push(where);
    var list = el('ul', { cls: 'app-items', 'aria-label': 'What the dry run would write' }, (v.items || []).map(itemRow));
    parts.push(list);
    // APPAR2: each question opens the item's own definition, as the dry run drew it
    var def = function (kind) { return list.querySelector('li[data-kind="' + kind + '"] details'); };
    var ask = asks([{ q: 'Where will it build, and why?', target: where }, { q: 'What is in the semantic model?', target: def('semantic_model') },
      { q: 'What can the data agent read?', target: def('data_agent') }]);
    if (v.decided && v.decided.length) parts.push(el('ul', { cls: 'app-decided', 'aria-label': 'Decided by you' }, v.decided.map(function (x) { return el('li', { text: 'Decided by you: ' + x }); })));
    if (v.left_out && v.left_out.length) parts.push('Left out by your decisions: ' + v.left_out.join('; ') + '.');
    var dl = docLinksDry(v.document_links);       // APDL2: one line, read-only; null on one schema and on the sample shop
    if (dl) parts.push(dl);
    if (v.care && (v.care.lines || []).length) {
      parts.push(el('section', { cls: 'app-care-fix', 'aria-label': v.care.title }, [el('p', { cls: 'app-line', text: v.care.title }),
        el('ul', null, v.care.lines.map(function (t) { return el('li', { text: t }); })), el('p', { cls: 'muted tiny', text: v.care.after })]));
    }
    var kf = keepFresh(v.keep_fresh);              // OPS1: keep it running and fresh, the server's own sentences
    if (kf) parts.push(kf);
    if (v.access) parts.push(el('p', { cls: 'muted tiny', text: v.access }));
    parts.push(el('p', { cls: 'muted', text: LINES.dry_run || v.note }));
    parts.push(ask);
    say('builder', parts);
    offer('What now?', dryButtons(v));
  }

  // The dry run's buttons; APPOL1: Cancel in the confirm dialog offers exactly these again (it offered a shorter list
  // without the count, "Change where to build" or "Update ... in place")
  function dryButtons(v) {
    var buttons = [];
    var n = (v.creates || []).length;
    if (n) buttons.push({ label: 'Create ' + (n === 1 ? 'this item' : 'these ' + n + ' items') + '…', primary: true, quiet: true, act: function () { askConfirm(v); } });
    (v.items || []).forEach(function (x) {
      if (x.action === 'choose') buttons.push({ label: 'Update ' + x.name + ' in place', hint: 'A dry run first', act: function () { if (update.indexOf(x.kind) < 0) update.push(x.kind); dryRun(); } });
    });
    buttons.push({ label: 'Change where to build', act: places });
    buttons.push(reviewChip());
    buttons.push({ label: 'Back to Decide', arguments: { workspace: state.workspace, source: state.source, schema: state.schema, step: 'decide' } });
    return buttons;
  }

  // ---------------------------------------------------------------- APFEAT2: the review file ----------------------
  function reviewChip() {
    // APPOL4 (4) with APFEAT2: no hint; the busy line says what the file holds, and a hint's second line cost the split
    // view's log a whole row of chips (382 px instead of 452 at 1280x900)
    return { label: 'Download the review file', act: reviewFile };
  }

  var saved = [];               // the Blob addresses of the last review file's links, let go when a new file is made
  function saveLink(name, text, type) {
    var url = URL.createObjectURL(new Blob([text], { type: type }));
    saved.push(url);
    return el('a', { cls: 'app-chip app-save', href: url, download: name }, [el('span', { text: 'Save ' + name })]);
  }

  function reviewFile() {
    var back = lastOffer;
    var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Preparing the review file: the plan, your decisions and the checks counted against the rows' })]);
    setBusy(true);
    api({ action: 'review_file', workspace: state.workspace, source: state.source, schema: state.schema }).then(function (v) {
      settle(reading, v.error ? 'The review file did not come back.' : '');
      setBusy(false);
      if (v.error) { failed(v, reviewFile); return; }
      saved.forEach(function (u) { URL.revokeObjectURL(u); });
      saved = [];
      var parts = [el('p', { cls: 'app-line', text: v.file_name ? 'The review file: the plan, ' + (v.decided === 1 ? 'the one decision' : (v.decided || 'no') + ' decisions') + ' recorded on this path and the checks.' : 'The review file is too large for one answer.' }),
        el('p', { text: v.summary || '' })];
      var first = null;
      if (v.file_name) {
        var links = el('div', { cls: 'app-saves', role: 'group', 'aria-label': 'Save the review file' }, [first = saveLink(v.file_name, v.file, 'application/json')]);
        if (v.report_file_name && v.report) links.appendChild(saveLink(v.report_file_name, v.report, 'text/markdown'));
        parts.push(links);
        if (v.attention && v.attention.length) parts.push(el('details', null, [el('summary', { text: 'What needs attention first' }),
          el('ul', null, v.attention.map(function (x) { return el('li', { text: x }); }))]));
      }
      parts.push(el('p', { cls: 'muted', text: v.note || '' }));
      say('thinker', parts, 'review-file');
      if (back) offer(back[0], back[1], back[2], back[3]);
      if (first && input.dataset.focus === '1') first.focus({ preventScroll: true });
    });
  }

  // ---------------------------------------------------------------- AP2: where to build ----------------------------
  function places() {
    setBusy(true);
    api({ action: 'places' }).then(function (v) {
      setBusy(false);
      if (v.error) { failed(v, places); return; }
      say('onto', ['Where shall I build? The source stays where it is; the build can go to another workspace.']);
      offer('Choose the build workspace', (v.workspaces || []).map(function (w) {
        var mine = w.name === state.workspace;
        return { label: w.name, hint: mine ? 'the source\'s workspace: builds into ' + state.source : '', act: function () {
          if (mine) { target = null; update = []; dryRun(); } else { lakehouses(w); }
        } };
      }));
    });
  }

  function lakehouses(w) {
    setBusy(true);
    api({ action: 'lakehouses', workspace: w.id }).then(function (v) {
      setBusy(false);
      if (v.error) { failed(v, function () { lakehouses(w); }); return; }
      say('onto', ['Which lakehouse in ' + w.name + ' gets the silver tables and the gold views?']);
      var b = (v.lakehouses || []).map(function (name) {
        return { label: name, act: function () { target = { workspace: w.id, lakehouse: name }; update = []; dryRun(); } };
      });
      b.push({ label: 'Let Krusgraph choose', hint: 'the first lakehouse by name, or one it makes (the dry run says which)', act: function () { target = { workspace: w.id }; update = []; dryRun(); } });
      offer('Choose the lakehouse', b);
    });
  }

  // ---------------------------------------------------------------- AP2: confirm, then Create ------------------------
  var dialog = null;
  function askConfirm(v) {
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var items = v.creates || [];
    var badges = {}, kinds = {};   // APPOL3: the dialog's badge has the colour it has in the dry run's list
    (v.items || []).forEach(function (x) { badges[x.name] = x.badge; kinds[x.name] = x.action; });
    var h = el('h2', { id: 'app-confirm-h', tabindex: '-1', text: 'Create ' + (items.length === 1 ? 'this item' : 'these ' + items.length + ' items') + ' in Fabric?' });
    var cancel = el('button', { type: 'button', cls: 'app-chip', text: 'Cancel' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: 'Yes, create them' });
    // LC2: an update for the caretaker's proposals is their approval; the reason goes to the Lifecycle record
    var why = v.care && (v.care.lines || []).length ? reasonField('app-confirm-r', lifeApprove ? 'Why you approve it (kept in the Lifecycle record)' : 'Why you approve it (optional, kept in the Lifecycle record)', lifeApprove) : null;
    dialog = el('dialog', { cls: 'app-dialog', 'aria-labelledby': 'app-confirm-h', 'aria-describedby': 'app-confirm-d' }, [
      h,
      el('p', { id: 'app-confirm-d', text: 'In ' + ((v.target || {}).line || '') + ', as you, with your own Microsoft sign-in. Krusgraph writes only these, in this order, and deletes nothing.' + (why && v.care.record ? ' ' + v.care.record : '') }),
      el('ol', { cls: 'app-confirm-list' }, items.map(function (x) {
        return el('li', null, [el('strong', { text: x.name }), ' ', el('span', { cls: 'muted', text: x.label }), ' ', badge(badges[x.name] || '', kinds[x.name] || '')]);
      })),
      why ? why.box : null,
      el('div', { cls: 'app-dialog-b' }, [cancel, go])
    ]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', function () { close(); input.dataset.focus = '1'; offer('What now?', dryButtons(v)); });
    dialog.addEventListener('cancel', function () { setTimeout(function () { if (opener && opener.focus) opener.focus(); }, 0); });
    go.addEventListener('click', function () {
      if (why && !why.ok()) return;
      dialog.close(); input.dataset.focus = '1'; you('Yes, create ' + items.map(function (x) { return x.name; }).join(', ')); create(v, items, why ? why.value() : '');
    });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  function create(v, items, reason) {
    setBusy(true);
    lifeApprove = false;
    api({ action: 'confirm', token: v.token, names: items.map(function (x) { return x.name; }), reason: reason || '' }).then(function (got) {
      if (got.error) { setBusy(false); failed(got, dryRun); return; }
      if (got.lifecycle) say('thinker', [el('p', { cls: 'life-recorded', text: 'Your approval is in the Lifecycle record: ' + (got.lifecycle.line || '') + '.' })].concat(
        (got.lifecycle.words || []).map(function (t) { return el('p', { cls: 'muted tiny', text: t }); })));
      var rows = {};
      var status = el('p', { cls: 'app-status', role: 'status', text: 'Starting.' });
      var list = el('ol', { cls: 'app-items' }, got.items.map(function (x) {
        rows[x.kind] = el('li', { cls: 'app-item a-wait' }, [el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: x.label }), badge('Waiting', 'wait')])]);
        return rows[x.kind];
      }));
      say('builder', ['Creating, one item after the other, as you.', status, list]);
      var results = [];
      var i = 0;
      function next() {
        if (i >= got.items.length) { status.textContent = tally(results); done(results); return; }
        var x = got.items[i];
        status.textContent = (i + 1) + ' of ' + got.items.length + ': creating ' + x.label.toLowerCase() + ' ' + x.name + '…';
        rows[x.kind].replaceChildren(el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: x.label }), badge('Creating…', 'busy')]));
        api({ action: 'create', run: got.run, kind: x.kind }).then(function (op) {
          if (op.error) { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'error', badge: 'Not written', words: [op.error, op.hint].filter(Boolean).join(' ') }); return; }
          poll(x, op.operation_id);
        });
      }
      function poll(x, id) {
        setTimeout(function () {
          api({ action: 'state', operation_id: id }).then(function (s) {
            if (s.error && s.kind !== 'rate_limited') { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'error', badge: 'Not known', words: s.error }); return; }
            if (s.status === 'done' && s.item) { finish(x, Object.assign({ name: x.name, label: x.label }, s.item)); return; }
            if (s.status === 'lost') { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'started', badge: 'Started', words: s.words || '' }); return; }
            if (s.words) status.textContent = (i + 1) + ' of ' + got.items.length + ': ' + s.words;
            poll(x, id);
          });
        }, 1500);
      }
      function finish(x, card) {
        results.push(card);
        rows[x.kind].replaceWith(rows[x.kind] = itemRow(card));
        i += 1;
        next();
      }
      next();
    });
  }

  // APFIX2: the progress line ends with what happened to the items, not with how many were sent: "Finished: 0 of 6
  // written; 6 not written." when every one failed (it said "Done: 6 of 6 sent." though nothing was written)
  function tally(results) {
    var n = results.length, c = { written: 0, already: 0, started: 0, failed: 0 };
    results.forEach(function (r) {
      c[r.action === 'create' || r.action === 'update' ? 'written' : r.action === 'skip' ? 'already' : r.action === 'started' ? 'started' : 'failed'] += 1;
    });
    var rest = [];
    if (c.already) rest.push(c.already + ' already built');
    if (c.started) rest.push(c.started + ' started, not known yet');
    if (c.failed) rest.push(c.failed + ' not written');
    return 'Finished: ' + c.written + ' of ' + n + ' written' + (rest.length ? '; ' + rest.join(', ') : '') + '.';
  }

  function done(results) {
    var made = results.filter(function (r) { return r.action === 'create' || r.action === 'update' || r.action === 'skip'; }).length;
    say('builder', [made + ' of ' + results.length + ' item' + (results.length === 1 ? '' : 's') + ' in Fabric. ' + (made ? 'Now I check what was built against the dry run.' : '')]);
    phase(made ? 'built' : 'not_built');
    if (!made) { setBusy(false); offer('What now?', [{ label: 'Dry run again', act: dryRun }, { label: 'Start over', arguments: { step: 'workspace' } }]); return; }
    verify();
  }

  // ---------------------------------------------------------------- AP2: verify_build ------------------------------
  function verify() {
    var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Reading back what was built' })]);
    setBusy(true);
    api({ action: 'verify' }).then(function (v) {
      settle(reading, v.error ? 'Reading back did not finish.' : '');
      setBusy(false);
      if (v.error) { failed(v, verify); return; }
      var c = v.counts || {};
      phase(c.differs ? 'differs' : 'read_back');
      var tiles = el('ul', { cls: 'check-kpis app-kpis-4', 'aria-label': 'What was built, checked' }, [
        [c.items, 'items read back', ''], [c.verified, 'match the dry run', 'ok'], [c.differs, 'differ', c.differs ? 'bad' : 'ok'], [c.not_checked, 'not checked', '']
      ].filter(function (x) { return x[0] !== undefined && x[0] !== null; }).map(function (x) {
        return el('li', { cls: x[2] }, [el('span', { cls: 'check-kpi-v', text: String(x[0]) }), el('span', { cls: 'check-kpi-l', text: x[1] })]);
      }));
      var parts = [el('h3', { cls: 'app-verify-h', text: v.title }), v.summary ? el('p', { text: v.summary }) : null, tiles];   // APPOL4 (3): only what the tiles do not say
      var byItem = null;
      if (v.lines && v.lines.length) {
        parts.push(byItem = el('details', null, [el('summary', { text: 'Item by item' }), el('ul', null, v.lines.map(function (x) {
          // APPOL1: verify_build's line already starts with the item and says its state ("demo_lh_model (semantic
          // model): verified. ..."): the name is drawn once, in bold, not as "demo_lh_model verified: demo_lh_model ..."
          var item = x.item || '', said = x.said || '';
          var words = item && said.indexOf(item) === 0 ? said.slice(item.length) : ' ' + [x.state, said].filter(Boolean).join(': ');
          return el('li', null, [el('strong', { text: item }), el('span', { text: words })].concat(
            (x.figures || []).length ? [el('ul', null, x.figures.map(function (f) { return el('li', { text: f }); }))] : []));
        }))]));
      }
      if (v.next_steps && v.next_steps.length) {
        parts.push(el('p', { cls: 'app-line', text: 'Next steps' }));
        // APPOL3: the step, then why on its own line (it ran on as "Run the pipeline once In Fabric, open ...")
        parts.push(el('ol', { cls: 'app-next' }, v.next_steps.map(function (s) {
          return el('li', null, [el('strong', { text: s.label || '' }), s.why ? el('span', { text: s.why }) : null]);
        })));
      }
      var kf = keepFresh(v.keep_fresh);            // OPS1: the same block as the dry run's, after Create
      if (kf) parts.push(kf);
      parts.push(el('p', { cls: 'muted', text: v.note }));
      parts.push(asks([{ q: 'What was compared?', target: byItem }]));     // APPAR2
      say('thinker', parts, 'verify');
      var next = [{ label: 'Dry run again', act: dryRun }, { label: 'Start over', arguments: { step: 'workspace' } }];
      // AP3b: the proposed refresh only refreshes: the caretaker's preview, confirm dialog naming the model, one token
      if (v.refresh && v.refresh.product) next.unshift({ label: v.refresh.label, hint: 'A preview first', primary: true,
        act: function () { careDo({ product: { id: v.refresh.product } }, { act: 'refresh_model', label: v.refresh.label }); } });
      // FD1: after the Foundry step, the same buttons without the step itself; OPS1: after the read, all of them again
      var fchip = null;
      if (v.foundry) { fchip = foundryChip(v.foundry, function () { return next.filter(function (x) { return x !== fchip; }); }); next.push(fchip); }
      if (v.keep_fresh) next.push({ label: 'Is it running?', hint: 'Reads only', act: function () { keepFreshStatus(next); } });   // OPS1
      offer('What now?', next);
    });
  }

  // OPS1: keep it running and fresh. The server writes every sentence (keep_fresh.py); the page only draws them.
  function keepFresh(k) {
    if (!k || !(k.lines || []).length) return null;
    return el('section', { cls: 'app-keep-fresh', 'aria-label': k.title }, [el('p', { cls: 'app-line', text: k.title }),
      el('ul', null, k.lines.map(function (t) { return el('li', { text: t }); }))]);
  }
  function keepFreshStatus(back) {
    var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Reading the schedule, the last run and the refresh' })]);
    setBusy(true);
    api({ action: 'keep_fresh', op: 'status' }).then(function (v) {
      settle(reading, v.error ? 'Reading did not finish.' : '');
      setBusy(false);
      if (v.error) { failed(v, function () { keepFreshStatus(back); }); return; }
      say('thinker', [el('ul', null, (v.said || []).map(function (t) { return el('li', { text: t }); })),
        el('p', { cls: 'muted', text: v.note || '' })], 'keep_fresh');
      offer('What now?', back);
    });
  }

  // ---------------------------------------------------------------- AP3: the caretaker -----------------------------
  // AP3b: no fetch waits forever. A report has a budget of 40 s on the server (guided_care.CARE_SECONDS); the page
  // waits a little longer and then says so; every other care call gets CARE_WAIT_MS.
  var REPORT_WAIT_MS = 50000;
  var CARE_WAIT_MS = 90000;
  function careApi(body, waitMs) {
    var ms = waitMs || CARE_WAIT_MS;
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = ctl ? setTimeout(function () { ctl.abort(); }, ms) : null;
    return fetch('/app/api/care', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      signal: ctl ? ctl.signal : undefined
    }).then(function (r) {
      if (timer) clearTimeout(timer);
      if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
      return r.json().catch(function () { return unread(r); });
    }).catch(function (e) {
      if (timer) clearTimeout(timer);
      if (e && e.name === 'AbortError') {
        return { error: 'Krusgraph did not answer within ' + Math.round(ms / 1000) + ' seconds, so the page stopped waiting. Nothing was changed.',
          kind: 'timeout', hint: 'Read it again in a moment.' };
      }
      return { error: 'Krusgraph could not be reached.' };
    });
  }

  var STATE_WORD = { ok: 'Fine', warn: 'Worth a look', bad: 'Needs a look', none: 'Nothing yet', unknown: 'Not read' };
  var care = { reports: [], done: {} };   // APPOL1: done: product|act of each write sent since the last report

  function careSection(x, again) {
    var sec = el('section', { cls: 'care-sec s-' + x.state, 'aria-label': x.title });
    sec.appendChild(el('div', { cls: 'care-sec-h' }, [el('h4', { text: x.title }), badge(STATE_WORD[x.state] || x.state, 'care-' + x.state)]));
    sec.appendChild(el('p', { cls: 'care-src muted tiny', text: (x.title_note ? x.title_note + ', ' : '') + x.source + '.' }));
    if ((x.lines || []).length) sec.appendChild(el('ul', null, x.lines.map(function (t) { return el('li', { text: t }); })));
    if (x.link) sec.appendChild(el('a', { href: x.link, target: '_blank', rel: 'noopener noreferrer', text: 'Open in Fabric' }));
    if (x.again && again) {
      var b = el('button', { type: 'button', cls: 'app-chip care-again', text: 'Read again' });
      b.addEventListener('click', function () { if (!busy) again(); });
      sec.appendChild(b);
    }
    return sec;
  }

  // LC1: "Pipeline code": each issue the code care's rules found, in plain words, Fabric's own text quoted, and its fix
  var SEVERITY_WORD = { red: 'Breaks the run', amber: 'Worth a look', info: 'Noted' };
  function careCode(x) {
    var sec = el('section', { cls: 'care-code s-' + x.state, 'aria-label': x.title });
    sec.appendChild(el('div', { cls: 'care-sec-h' }, [el('h4', { text: x.title }), badge(STATE_WORD[x.state] || 'Noted', 'care-' + (x.state === 'info' ? 'none' : x.state))]));
    sec.appendChild(el('p', { cls: 'care-code-src muted tiny', text: (x.title_note ? x.title_note + ', ' : '') + x.source + '.' }));
    if ((x.held || []).length) sec.appendChild(el('ul', { cls: 'care-held', 'aria-label': 'Since the last update' }, x.held.map(function (t) { return el('li', { text: t }); })));
    if ((x.issues || []).length) {
      var said = '';
      sec.appendChild(el('ol', { cls: 'care-issues' }, x.issues.map(function (i) {
        var li = el('li', null, [el('p', null, [el('strong', { text: i.rule + ' · ' + (SEVERITY_WORD[i.severity] || i.severity) + ': ' }), i.what])]);
        if (i.fabric_says) li.appendChild(el('p', null, [el('span', { cls: 'muted', text: 'Fabric says: ' }), el('q', { cls: 'care-quote', text: i.fabric_says })]));
        // a fix said once: the next issue with the same fix says so in four words
        li.appendChild(el('p', null, [el('span', { cls: 'muted', text: 'Fix: ' }), i.fix_words === said ? 'the same update as above.' : i.fix_words]));
        said = i.fix_words;
        if (i.person) li.appendChild(el('p', { cls: 'muted', text: i.person }));
        return li;
      })));
    }
    if ((x.rejected || []).length) sec.appendChild(el('ul', { cls: 'care-rejected', 'aria-label': 'Rejected by you' }, x.rejected.map(function (t) { return el('li', { text: t }); })));
    if (x.after) sec.appendChild(el('p', { cls: 'muted tiny', text: x.after }));
    return sec;
  }

  function careReport(v, again) {
    var p = v.product || {};
    var card = el('article', { cls: 'care-card', 'aria-label': 'Since last time: ' + (p.name || '') }, [
      el('h3', { cls: 'care-name', text: p.name || '' }),
      el('p', { cls: 'muted tiny', text: 'From ' + (p.from || '') + '. Source: ' + (p.source || '') + '.' }),
      el('p', { cls: 'app-line', text: v.say || '' })
    ]);
    (v.sections || []).forEach(function (x) { card.appendChild(careSection(x, again)); });
    if (v.code) card.appendChild(careCode(v.code));
    if ((v.fixes || []).length) card.appendChild(fixSection(v.fixes));   // FIX1: guided fixes of three issue classes
    if ((v.actions || []).length) {
      card.appendChild(el('p', { cls: 'app-line', text: 'What I propose, by rules' }));
      card.appendChild(el('ol', { cls: 'care-acts' }, v.actions.map(function (a) {
        return el('li', null, [el('strong', { text: a.label }), ' ', el('span', { text: a.why })]);
      })));
    }
    card.appendChild(el('p', { cls: 'muted tiny', text: v.note || '' }));
    if (p.id) {                                          // LC2: the proposals over time, versions and the audit log
      var lb = el('button', { type: 'button', cls: 'app-chip life-open', text: 'Open the Lifecycle view' });
      lb.addEventListener('click', function () { if (!busy) lifeOpen(p); });
      card.appendChild(lb);
    }
    return card;
  }

  function careStart() {
    careApi({ action: 'products' }).then(function (v) {
      var list = (v && v.products) || [];
      if (v.error || !list.length) { run({}); return; }   // AP2b: show() greets once, unless the start tool already does
      greeted = true;                                     // APPOL1: "Since last time" is the greeting; no "Hi!" later
      say('onto', [LINES.since || 'Since last time.']);
      care.done = {};                                     // a new report proposes afresh
      care.reports = list.map(function () { return null; });
      careAll(list);
    });
  }

  // AP3b: the products are read two at a time (each report reads its four parts at once on the server)
  var CARE_PARALLEL = 2;
  function careAll(list) {
    var next = 0, left = list.length;
    setBusy(true);
    function one() {
      if (next >= list.length) return;
      var i = next++;
      careRead(list[i], null, function (v) {
        care.reports[i] = v;
        left -= 1;
        if (left === 0) { setBusy(false); care.reports = care.reports.filter(Boolean); careOffer(); } else one();
      });
    }
    for (var k = 0; k < Math.min(CARE_PARALLEL, list.length); k++) one();
  }

  // One product's report: a busy line that names the parts still being read, with a tick for each part done.
  function careRead(p, li, done) {
    var line = el('p', { cls: 'app-busy', text: 'Reading ' + p.name });
    var parts = el('ul', { cls: 'care-parts', 'aria-label': 'Parts of the report' });
    var holder = el('div', { cls: 'care-reading' }, [line, parts]);
    if (li) li.querySelector('.app-bub').replaceChildren(el('span', { cls: 'app-who', text: NAMES.onto }), holder);
    else li = say('onto', [holder]);
    var finished = false;
    function draw(ps) {
      var todo = ps.filter(function (x) { return !x.done; }).map(function (x) { return x.part; });
      line.textContent = 'Reading ' + p.name + (todo.length ? ': ' + todo.join(', ') : '');
      parts.replaceChildren.apply(parts, ps.map(function (x) {
        return el('li', { cls: x.done ? 'done' : '' }, [el('span', { 'aria-hidden': 'true', text: x.done ? '\u2713 ' : '\u2026 ' }),
          x.part + (x.done ? ' (read)' : '')]);
      }));
    }
    draw([{ part: 'pipeline runs' }, { part: 'the health check' }, { part: 'verify_build' }, { part: 'the source' }]);
    function poll() {
      if (finished) return;
      careApi({ action: 'progress', product: p.id }, 8000).then(function (g) {
        if (finished) return;
        if (g && g.parts) draw(g.parts);
        setTimeout(poll, 1500);
      });
    }
    setTimeout(poll, 1000);
    careApi({ action: 'report', product: p.id }, REPORT_WAIT_MS).then(function (v) {
      finished = true;
      var bub = li.querySelector('.app-bub');
      if (v.error) {
        bub.replaceChildren(el('span', { cls: 'app-who', text: NAMES.onto }),
          el('p', { text: p.name + ': ' + v.error + (v.hint ? ' ' + v.hint : '') }), againButton(p, li));
        done(null);
        return;
      }
      bub.replaceChildren(el('span', { cls: 'app-who', text: NAMES.onto }), careReport(v, function () { careAgain(p, li); }));
      done(v);
    });
  }

  function againButton(p, li) {
    var b = el('button', { type: 'button', cls: 'app-chip care-again', text: 'Read again' });
    b.addEventListener('click', function () { if (!busy) careAgain(p, li); });
    return b;
  }

  // "Read again": this one product once more, in its own bubble; the others stay as they are.
  function careAgain(p, li) {
    setBusy(true);
    careRead(p, li, function (v) {
      setBusy(false);
      var pid = (p && p.id) || '';
      var kept = care.reports.filter(function (r) { return r && r.product && r.product.id !== pid; });
      if (v) kept.push(v);
      care.reports = kept;
      careOffer();
    });
  }

  function careOffer() {
    var many = care.reports.length > 1;
    var buttons = [];
    care.reports.forEach(function (v) {
      (v.actions || []).forEach(function (a) {
        if (care.done[v.product.id + '|' + a.act]) return;   // APPOL1: a run just started is not proposed again
        buttons.push({ label: a.label + (many ? ' (' + v.product.name + ')' : ''), hint: a.writes ? 'A preview first' : 'Reads only',
          primary: !buttons.length, act: function () { careDo(v, a); } });
      });
    });
    care.reports.forEach(function (v) {                   // FIX1: each guided fix's options, a dry run first
      (v.fixes || []).forEach(function (fx) {
        (fx.options || []).forEach(function (o) {
          buttons.push({ label: o.label + ' (' + fx.title + (many ? ', ' + v.product.name : '') + ')', hint: o.writes ? 'A dry run first' : 'Reads only',
            act: function () { fixDo(v, fx, o); } });
        });
      });
    });
    if (care.reports.length) buttons.push({ label: 'Read the report again', act: function () { careStart(); } });
    buttons.push({ label: 'Start something new', act: function () { say('onto', [LINES.fresh || LINES.hello]); run({}); } });
    offer('What now?', buttons);
  }

  function careDo(v, a) {
    var pid = v.product.id;
    if (a.act === 'update_build') {
      lifeApprove = false;                               // LC2: the report's own update; its reason is optional
      var b = a.build || {};
      state = { workspace: b.workspace, source: b.source, schema: b.schema };
      target = b.target || null;
      update = (b.update || []).slice();
      careProduct = b.product || pid;
      dryRun();
      return;
    }
    if (a.act === 'run_manual') {
      var parts = [a.why];
      if ((a.steps || []).length) parts.push(el('ol', null, a.steps.map(function (t) { return el('li', { text: t }); })));
      if (a.link) parts.push(el('a', { href: a.link, target: '_blank', rel: 'noopener noreferrer', text: 'Open ' + a.item + ' in Fabric' }));
      say('onto', parts);
      careOffer();
      return;
    }
    if (a.act === 'recheck_links') {
      var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Counting the keys and links against the rows again' })]);
      setBusy(true);
      careApi({ action: 'recheck', product: pid }).then(function (r) {
        settle(reading, r.error ? 'The count did not finish.' : '');
        setBusy(false);
        if (r.error) { say('thinker', [LINES.error || 'That did not work.', r.error, r.hint || ''], 'error'); careOffer(); return; }
        say('thinker', [el('h3', { cls: 'app-verify-h', text: r.title }),
          el('ul', null, (r.lines || []).map(function (t) { return el('li', { text: t }); })), el('p', { cls: 'muted', text: r.note })], 'verify');
        careOffer();
      });
      return;
    }
    setBusy(true);
    careApi({ action: 'preview', product: pid, act: a.act }).then(function (pv) {
      setBusy(false);
      if (pv.error) { say('thinker', [LINES.error || 'That did not work.', pv.error, pv.hint || ''], 'error'); careOffer(); return; }
      say('builder', [el('p', { cls: 'app-line', text: pv.label + ': ' + pv.item }), pv.say, el('p', { cls: 'muted', text: pv.note })]);
      offer('What now?', [{ label: pv.label + '…', primary: true, quiet: true, act: function () { careConfirm(pv, pid + '|' + a.act); } },
        { label: 'Not now', act: careOffer }]);
    });
  }

  function careConfirm(pv, key) {
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var h = el('h2', { id: 'app-confirm-h', tabindex: '-1', text: pv.label + '?' });
    var cancel = el('button', { type: 'button', cls: 'app-chip', text: 'Cancel' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: 'Yes, ' + pv.label.charAt(0).toLowerCase() + pv.label.slice(1) });
    dialog = el('dialog', { cls: 'app-dialog', 'aria-labelledby': 'app-confirm-h', 'aria-describedby': 'app-confirm-d' }, [
      h, el('p', { id: 'app-confirm-d', text: pv.say + ' Only this, once; nothing is deleted.' }),
      el('ol', { cls: 'app-confirm-list' }, [el('li', null, [el('strong', { text: pv.item })])]),
      el('div', { cls: 'app-dialog-b' }, [cancel, go])
    ]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', function () { close(); careOffer(); });
    dialog.addEventListener('cancel', function () { setTimeout(function () { if (opener && opener.focus) opener.focus(); }, 0); });
    go.addEventListener('click', function () {
      dialog.close(); input.dataset.focus = '1'; you('Yes, ' + pv.label.toLowerCase() + ': ' + pv.item);
      var status = el('p', { cls: 'app-status', role: 'status', text: 'Sending.' });
      say('builder', [status]);
      setBusy(true);
      careApi({ action: 'confirm', token: pv.token, names: [pv.item] }).then(function (got) {
        if (got.error) { setBusy(false); say('thinker', [LINES.error || 'That did not work.', got.error, got.hint || ''], 'error'); careOffer(); return; }
        if (key) care.done[key] = true;
        if (got.operation_id) { carePoll(got, status); return; }
        setBusy(false);
        status.textContent = got.words || 'Sent.';
        if (got.link) status.parentNode.appendChild(el('a', { href: got.link, target: '_blank', rel: 'noopener noreferrer', text: 'Follow the run in Fabric' }));
        careOffer();
      });
    });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  function carePoll(got, status) {
    status.textContent = got.item + ': refreshing once…';
    setTimeout(function () {
      careApi({ action: 'state', operation_id: got.operation_id }).then(function (s) {
        if (s.error && s.kind !== 'rate_limited') { setBusy(false); status.textContent = s.error; careOffer(); return; }
        if (s.status === 'done' || s.status === 'lost') { setBusy(false); status.textContent = got.item + ': ' + (s.words || s.status); careOffer(); return; }
        carePoll(got, status);
      });
    }, 1500);
  }

  // ---------------------------------------------------------------- LC2: the Lifecycle view ------------------------
  // A reason field for a dialog: a label and a one-line text box; required ones say so when left empty.
  function reasonField(id, label, required) {
    var box = el('input', { id: id, type: 'text', maxlength: '300', autocomplete: 'off', cls: 'life-reason' });
    if (required) box.setAttribute('aria-required', 'true');
    var said = el('p', { cls: 'life-reason-s warn tiny', id: id + '-s', role: 'status' });
    box.setAttribute('aria-describedby', id + '-s');
    var wrap = el('div', { cls: 'life-reason-w' }, [el('label', { for: id, text: label }), box, said]);
    return {
      box: wrap,
      value: function () { return box.value.trim(); },
      ok: function () {
        if (!required || box.value.trim()) return true;
        said.textContent = 'Write a reason first: it is kept with your decision.';
        box.focus();
        return false;
      }
    };
  }

  function lifeDialog(title, desc, names, reason, yes, onYes) {
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var h = el('h2', { id: 'app-confirm-h', tabindex: '-1', text: title });
    var cancel = el('button', { type: 'button', cls: 'app-chip', text: 'Cancel' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: yes });
    dialog = el('dialog', { cls: 'app-dialog life-dialog', 'aria-labelledby': 'app-confirm-h', 'aria-describedby': 'app-confirm-d' }, [
      h, el('p', { id: 'app-confirm-d', text: desc }),
      names && names.length ? el('ol', { cls: 'app-confirm-list' }, names.map(function (n) { return el('li', null, [el('strong', { text: n })]); })) : null,
      reason ? reason.box : null,
      el('div', { cls: 'app-dialog-b' }, [cancel, go])
    ]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', function () { close(); careOffer(); });
    dialog.addEventListener('cancel', function () { setTimeout(function () { if (opener && opener.focus) opener.focus(); }, 0); });
    go.addEventListener('click', function () {
      if (reason && !reason.ok()) return;
      dialog.close(); input.dataset.focus = '1';
      onYes(reason ? reason.value() : '');
    });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  function lifeOpen(p) {
    var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Reading the Lifecycle record of ' + (p.name || '') })]);
    setBusy(true);
    careApi({ action: 'lifecycle', product: p.id }).then(function (v) {
      settle(reading, v.error ? 'The Lifecycle record was not read.' : '');
      setBusy(false);
      if (v.error) { say('thinker', [LINES.error || 'That did not work.', v.error, v.hint || ''], 'error'); careOffer(); return; }
      lifeView(v);
      careOffer();
    });
  }

  var LIFE_KIND = { approve: 'Approved', reject: 'Rejected', undo: 'Undone' };
  function lifeWhen(t) { t = String(t || ''); return t.length >= 16 ? t.slice(0, 16).replace('T', ' ') + ' UTC' : t; }

  function lifeRow(v, r) {
    var li = el('li', { cls: 'life-prop s-' + r.state, 'data-state': r.state, 'data-rule': r.rule || '' });
    li.appendChild(el('div', { cls: 'life-prop-h' }, [el('strong', { text: (r.rule || '') + ' · ' + (r.severity_words || '') }),
      badge(r.state_words, 'life-' + r.state)]));
    li.appendChild(el('p', { text: r.what || '' }));
    li.appendChild(el('p', { cls: 'muted tiny', text: 'Issue class ' + (r.class || '') + (r.policy ? ' (' + r.policy + ')' : '') + '. Evidence ' + (r.evidence || '') + (r.current ? ', found by the report just read.' : ', from the record.') }));
    if (r.fabric_says) li.appendChild(el('p', null, [el('span', { cls: 'muted', text: 'Fabric says: ' }), el('q', { cls: 'care-quote', text: r.fabric_says })]));
    if (r.fix_words && r.state === 'open') li.appendChild(el('p', null, [el('span', { cls: 'muted', text: 'Fix: ' }), r.fix_words]));
    if (r.note) li.appendChild(el('p', { cls: 'muted', text: r.note }));
    if (r.decided) {
      li.appendChild(el('p', { cls: 'life-decided', text: (LIFE_KIND[r.decided.kind] || '') + ' by ' + (r.decided.who || 'someone') + ', ' + lifeWhen(r.decided.at) + (r.decided.reason ? ': ' + r.decided.reason.replace(/[.!?]$/, '') : ', no reason given') + '.' }));
    }
    if ((r.held || []).length) li.appendChild(el('ul', { cls: 'care-held', 'aria-label': 'Did the fix hold' }, r.held.map(function (t) { return el('li', { text: t }); })));
    var acts = [];
    if (r.can.indexOf('approve') >= 0 && v.approve) acts.push(['Approve…', function () { lifeApproveNow(v); }]);
    if (r.can.indexOf('reject') >= 0) acts.push(['Reject…', function () { lifeReject(v, r); }]);
    if (r.can.indexOf('undo') >= 0) acts.push(['Undo…', function () { lifeUndo(v, r); }]);
    if (acts.length) {
      li.appendChild(el('div', { cls: 'life-acts', role: 'group', 'aria-label': 'Decide on ' + (r.rule || '') + ' ' + (r.object || '') }, acts.map(function (a) {
        var b = el('button', { type: 'button', cls: 'app-chip' }, [el('span', { text: a[0] }), el('span', { cls: 'visually-hidden', text: ' ' + (r.rule || '') + ' on ' + (r.object || '') })]);
        b.addEventListener('click', function () { if (!busy) a[1](); });
        return b;
      })));
    }
    return li;
  }

  function lifeView(v) {
    var p = v.product || {};
    var w = v.where || {};
    var c = v.counts || {};
    var card = el('article', { cls: 'life-card', 'aria-label': 'Lifecycle: ' + (p.name || '') }, [
      el('h3', { cls: 'care-name', text: 'Lifecycle: ' + (p.name || '') }),
      el('p', { cls: 'muted tiny', text: v.title + '. ' + (c.open || 0) + ' open, ' + (c.approved || 0) + ' approved, ' + (c.rejected || 0) + ' rejected, ' + (c.undone || 0) + ' undone.' })
    ]);
    if (v.done) card.appendChild(el('p', { cls: 'app-line life-done', role: 'status', text: v.done }));
    var where = el('section', { cls: 'life-where s-' + (w.stored || ''), 'aria-label': 'Where the record is kept' }, [el('h4', { text: 'Where this record is kept' })]
      .concat((w.words || []).map(function (t) { return el('p', { text: t }); })));
    if (w.consent) {
      where.appendChild(el('p', { cls: 'warn', text: [w.consent.error, w.consent.hint].filter(Boolean).join(' ') }));
      if (w.consent.scope) where.appendChild(el('p', { cls: 'muted tiny', text: 'Permission: ' + w.consent.scope }));
    }
    card.appendChild(where);
    var props = v.proposals || [];
    var sec = el('section', { cls: 'life-props-s', 'aria-label': 'Proposals over time' }, [el('h4', { text: 'Proposals over time' })]);
    if (props.length) sec.appendChild(el('ol', { cls: 'life-props' }, props.map(function (r) { return lifeRow(v, r); })));
    else sec.appendChild(el('p', { text: 'No proposal yet: the report just read found nothing for the code care\'s rules, and the record names none.' }));
    if (v.approve_words) sec.appendChild(el('p', { cls: 'muted tiny', text: v.approve_words }));
    card.appendChild(sec);
    card.appendChild(lifeVersions(v));
    var logs = v.log || [];
    var ls = el('section', { cls: 'life-log-s', 'aria-label': 'Audit log' }, [el('h4', { text: 'Audit log' })]);
    if (logs.length) {
      ls.appendChild(el('ol', { cls: 'life-log' }, logs.map(function (e) {
        var li = el('li', null, [el('p', null, [el('strong', { text: e.when + ' · ' + (e.who || e.oid || 'someone') }), ' ', el('span', { text: e.what + (e.rules.length ? ' (' + e.rules.join(', ') + ')' : '') + '.' })])]);
        if (e.objects.length) li.appendChild(el('p', { cls: 'muted tiny', text: e.objects.join('; ') }));
        li.appendChild(el('p', { cls: 'tiny', text: 'Reason: ' + (e.reason || 'none given').replace(/[.!?]$/, '') + (e.notebooks.length ? '. Notebooks: ' + e.notebooks.join(', ') : '') + '.' }));
        if (e.held_word) li.appendChild(el('p', { cls: 'tiny life-held', text: 'Did the fix hold: ' + e.held_word + '. ' + (e.held[1] || '') }));
        if (e.failed) li.appendChild(el('p', { cls: 'warn tiny', text: 'Not written: ' + e.failed.join(', ') + '.' }));
        if (e.kept) li.appendChild(el('p', { cls: 'muted tiny', text: 'Kept for ' + e.kept + '.' }));
        return li;
      })));
    } else ls.appendChild(el('p', { text: 'No entry yet: an entry is written when you approve, reject or undo, after its dialog.' }));
    card.appendChild(ls);
    card.appendChild(el('p', { cls: 'muted tiny', text: v.note || '' }));
    say('thinker', [card], 'lifecycle');
  }

  function lifeVersions(v) {
    var vs = v.versions || [];
    var sec = el('section', { cls: 'life-versions', 'aria-label': 'Versions' }, [el('h4', { text: 'Versions' })]);
    if (vs.length < 2) {
      sec.appendChild(el('p', { text: 'No versions yet: each approval keeps the notebooks\' code from before and after the update.' }));
      return sec;
    }
    var uid = 'life-v-' + Date.now();
    function pick(id, label, n) {
      var s = el('select', { id: id }, vs.map(function (x, i) { var o = el('option', { value: x.id, text: x.label }); if (i === n) o.selected = true; return o; }));
      return [el('label', { for: id, text: label }), s];
    }
    var a = pick(uid + '-a', 'From', 1), b = pick(uid + '-b', 'To', 0);
    var out = el('div', { cls: 'life-diff', 'aria-live': 'polite' });
    var go = el('button', { type: 'button', cls: 'app-chip', text: 'Show the difference' });
    go.addEventListener('click', function () {
      if (busy) return;
      setBusy(true);
      careApi({ action: 'versions', product: (v.product || {}).id, a: a[1].value, b: b[1].value }).then(function (d) {
        setBusy(false);
        if (d.error) { out.replaceChildren(el('p', { cls: 'warn', text: d.error + (d.hint ? ' ' + d.hint : '') })); careOffer(); return; }
        out.replaceChildren.apply(out, [el('p', { cls: 'app-line', text: 'From ' + d.from + ' to ' + d.to })].concat((d.notebooks || []).map(function (n) {
          var kids = [el('p', { cls: 'app-change-w', text: n.words })];
          if (n.diff) kids.push(el('pre', { cls: 'app-def app-diff', tabindex: '0', 'aria-label': 'The difference in ' + n.name, text: n.diff + (n.cut ? '\n… (' + n.cut + ')' : '') }));
          return el('div', null, kids);
        })).concat([el('p', { cls: 'muted tiny', text: d.note || '' })]));
        careOffer();
      });
    });
    sec.appendChild(el('div', { cls: 'life-pick' }, [el('div', null, a), el('div', null, b), go]));
    sec.appendChild(out);
    return sec;
  }

  function lifeApproveNow(v) {
    lifeApprove = true;
    var b = v.approve || {};
    state = { workspace: b.workspace, source: b.source, schema: b.schema };
    target = b.target || null;
    update = (b.update || []).slice();
    careProduct = b.product || (v.product || {}).id;
    dryRun();
  }

  function lifeReject(v, r) {
    var why = reasonField('life-reject-r', 'Why you reject it (kept in the Lifecycle record)', true);
    lifeDialog('Reject ' + r.rule + ' on ' + r.object + '?',
      'Krusgraph records your reason in the Lifecycle record (' + ((v.where || {}).line || '') + ') and does not propose it again while its evidence stays the same. Nothing else is written; nothing is deleted.',
      null, why, 'Yes, reject it', function (reason) {
        you('Reject ' + r.rule + ' on ' + r.object + ': ' + reason);
        setBusy(true);
        careApi({ action: 'reject', product: (v.product || {}).id, proposal: r.id, reason: reason }).then(function (got) {
          setBusy(false);
          if (got.error) { say('thinker', [LINES.error || 'That did not work.', got.error, got.hint || ''], 'error'); careOffer(); return; }
          lifeView(got);
          careOffer();
        });
      });
  }

  function lifeUndo(v, r) {
    var reading = say('builder', [el('p', { cls: 'app-busy', text: 'Preparing the dry run of Undo' })]);
    setBusy(true);
    careApi({ action: 'undo_preview', product: (v.product || {}).id, change: r.change }).then(function (pv) {
      settle(reading, pv.error ? 'The dry run of Undo did not come back.' : '');
      setBusy(false);
      if (pv.error) { say('thinker', [LINES.error || 'That did not work.', pv.error, pv.hint || ''], 'error'); careOffer(); return; }
      var parts = [el('p', { cls: 'app-line', text: pv.say })];
      parts.push(el('ul', { cls: 'app-items life-undo', 'aria-label': 'What Undo would write' }, (pv.notebooks || []).map(function (n) {
        var li = el('li', { cls: 'app-item' }, [el('p', { text: n.words })]);
        if (n.changed_since) li.appendChild(el('p', { cls: 'warn', text: n.changed_since }));
        if (n.diff) li.appendChild(el('details', { cls: 'app-change' }, [el('summary', { text: 'Show the change against Fabric now' }),
          el('pre', { cls: 'app-def app-diff', tabindex: '0', 'aria-label': 'What Undo changes in ' + n.name, text: n.diff + (n.cut ? '\n… (' + n.cut + ')' : '') })]));
        return li;
      })));
      parts.push(el('p', { cls: 'muted', text: pv.note }));
      say('builder', parts, 'life-undo-dry');
      if (!pv.token) { careOffer(); return; }
      offer('What now?', [{ label: 'Undo…', primary: true, quiet: true, act: function () { lifeUndoConfirm(v, pv); } }, { label: 'Not now', act: careOffer }]);
    });
  }

  function lifeUndoConfirm(v, pv) {
    var why = reasonField('life-undo-r', 'Why you undo it (optional, kept in the Lifecycle record)', false);
    lifeDialog('Undo the update in ' + (pv.items.length === 1 ? 'this notebook' : 'these ' + pv.items.length + ' notebooks') + '?',
      'Writes the code from before the update of ' + pv.approved + ' back, as you, with your own Microsoft sign-in, and records it in the Lifecycle record. Only these notebooks; nothing is deleted or created.',
      pv.items, why, 'Yes, undo it', function (reason) {
        you('Yes, undo it: ' + pv.items.join(', '));
        var status = el('p', { cls: 'app-status', role: 'status', text: 'Writing back.' });
        say('builder', [status]);
        setBusy(true);
        careApi({ action: 'undo_confirm', token: pv.token, names: pv.items, reason: reason }).then(function (got) {
          setBusy(false);
          if (got.error) { status.textContent = got.error + (got.hint ? ' ' + got.hint : ''); careOffer(); return; }
          status.textContent = (got.written || []).length ? 'Written back: ' + got.written.join(', ') + '.' : 'Nothing was written.';
          if (got.proposals) lifeView(got); else say('builder', [got.done || '']);
          careOffer();
        });
      });
  }

  // ---------------------------------------------------------------- FIX1: guided fixes (care_fix.py) ------------
  // duplicate_keys, sums_mismatch and orphan_spike from the health check's latest run: counts only, never a row or key
  // value. A writing fix is a dry run (the definition's diff), then a dialog naming the item, then exactly that write.
  function fixSection(fixes) {
    var sec = el('section', { cls: 'care-fixes', 'aria-label': 'Guided fixes' }, [
      el('div', { cls: 'care-sec-h' }, [el('h4', { text: 'Guided fixes' }), badge('Dry run first', 'care-warn')]),
      el('p', { cls: 'care-src muted tiny', text: 'Proposed by rules from the health check\u2019s latest run; counts decide; every write comes after a dry run and your confirm.' })
    ]);
    sec.appendChild(el('ol', { cls: 'care-issues fix-list' }, fixes.map(function (fx) {
      var li = el('li', { cls: 'fix-card', 'data-class': fx['class'] }, [el('p', null, [el('strong', { text: fx.title + ': ' }), fx.object])]);
      (fx.lines || []).forEach(function (t) { li.appendChild(el('p', { text: t })); });
      if ((fx.joins || []).length) {
        li.appendChild(el('ul', { cls: 'fix-joins', 'aria-label': 'The joins of ' + (fx.view || '') }, fx.joins.map(function (j) {
          return el('li', { cls: j.repeats ? 'warn' : '' }, [j.from + ' \u2192 ' + j.to + ' on ' + j.on + ' (rule ' + j.rule + ')' + (j.repeats ? ': rows repeat here' : '')]);
        })));
      }
      if ((fx.options || []).length) {
        li.appendChild(el('ul', { cls: 'fix-opts', 'aria-label': 'What you can do' }, fx.options.map(function (o) {
          return el('li', null, [el('strong', { text: o.label }), ' ', el('span', { cls: 'muted', text: o.why })]);
        })));
      }
      return li;
    })));
    return sec;
  }

  function fixFail(got) { say('thinker', [LINES.error || 'That did not work.', got.error, got.hint || ''], 'error'); careOffer(); }

  function fixDo(v, fx, o) {
    if (o.option === 'other_key') { fixPickKey(v, fx, o); return; }
    if (o.option === 'dedup_step') { fixPickWinner(v, fx, o); return; }
    fixPreview(v, fx, o, {});
  }

  // A choice of columns: one checkbox each, in a fieldset with a legend, then the buttons
  function fixColumns(legend, cols, multi, id) {
    var set = el('fieldset', { cls: 'fix-cols', id: id }, [el('legend', { text: legend })]);
    cols.forEach(function (c, i) {
      var bid = id + '-' + i;
      var box = el('input', { type: multi ? 'checkbox' : 'radio', id: bid, name: id, value: c });
      set.appendChild(el('div', { cls: 'fix-col' }, [box, el('label', { for: bid, text: c })]));
    });
    return set;
  }
  function checked(set) { return Array.prototype.slice.call(set.querySelectorAll('input:checked')).map(function (b) { return b.value; }); }

  function fixPickKey(v, fx, o) {
    var id = 'fix-key-' + Date.now();
    var set = fixColumns('Which columns of ' + fx.table + ' should identify one row? Pick 1 to 6.', o.columns || [], true, id);
    var said = el('p', { cls: 'warn tiny', role: 'status' });
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: 'Count this key' });
    go.addEventListener('click', function () {
      var cols = checked(set);
      if (!cols.length || cols.length > 6) { said.textContent = 'Pick 1 to 6 columns.'; return; }
      you('Count ' + cols.join(' + ') + ' as the key of ' + fx.table);
      var reading = say('thinker', [el('p', { cls: 'app-busy', text: 'Counting ' + cols.join(' + ') + ' against the rows' })]);
      setBusy(true);
      careApi({ action: 'fix_recount', product: v.product.id, fix: fx.id, columns: cols }).then(function (got) {
        settle(reading, got.error ? 'The count did not come back.' : '');
        setBusy(false);
        if (got.error) { fixFail(got); return; }
        say('thinker', (got.lines || []).concat([el('p', { cls: 'muted', text: got.note || '' })]), 'fix-counts');
        careOffer();
      });
    });
    say('thinker', [el('p', { text: o.why }), set, said, go], 'fix-pick');
    clearInput();
  }

  function fixPickWinner(v, fx, o) {
    var id = 'fix-win-' + Date.now();
    var set = fixColumns('Of rows that share ' + (fx.key || []).join(' + ') + ', which stays? The latest by:', ['(a content hash: the same row on every run)'].concat(o.columns || []), false, id);
    var first = set.querySelector('input');
    var pre = o.winner ? set.querySelector('input[value="' + String(o.winner).replace(/"/g, '') + '"]') : null;
    (pre || first).checked = true;
    var go = el('button', { type: 'button', cls: 'app-chip primary', text: 'Show the dry run' });
    go.addEventListener('click', function () {
      var w = checked(set)[0];
      fixPreview(v, fx, o, { winner: w && w.charAt(0) !== '(' ? w : null });
    });
    say('thinker', [el('p', { text: o.why }), el('p', { cls: 'muted tiny', text: 'Proposed: ' + (o.winner || 'a content hash') + ' (' + o.winner_why + ').' }), set, go], 'fix-pick');
    clearInput();
  }

  function fixPreview(v, fx, o, extra) {
    you(o.label + ': show the dry run');
    var reading = say('builder', [el('p', { cls: 'app-busy', text: 'Preparing the dry run of ' + o.label.toLowerCase() })]);
    setBusy(true);
    careApi(Object.assign({ action: 'fix_preview', product: v.product.id, fix: fx.id, option: o.option }, extra)).then(function (pv) {
      settle(reading, pv.error ? 'The dry run did not come back.' : '');
      setBusy(false);
      if (pv.error) { fixFail(pv); return; }
      var parts = [el('p', { cls: 'app-line', text: pv.say || '' })];
      if ((pv.lines || []).length) parts.push(el('ul', { cls: 'fix-counts' }, pv.lines.map(function (t) { return el('li', { text: t }); })));
      if (pv.change) {
        parts.push(el('p', { text: pv.change.words || '' }));
        if (pv.change.diff) parts.push(el('details', { cls: 'app-change', open: '' }, [el('summary', { text: 'The change against the definition in Fabric now' }),
          el('pre', { cls: 'app-def app-diff', tabindex: '0', 'aria-label': 'The change to ' + (pv.item || ''), text: pv.change.diff + (pv.change.cut ? '\n\u2026 (' + pv.change.cut + ')' : '') })]));
      }
      if (pv.scope) parts.push(el('p', { cls: 'warn', text: pv.scope }));
      if (pv.after_words) parts.push(el('p', { cls: 'muted', text: pv.after_words }));
      parts.push(el('p', { cls: 'muted', text: pv.note || '' }));
      say('builder', parts, 'fix-dry');
      if (!pv.token) { careOffer(); return; }
      offer('What now?', [{ label: 'Apply this change\u2026', primary: true, quiet: true, act: function () { fixConfirm(v, pv); } },
        { label: 'Not now', act: careOffer }]);
    });
  }

  function fixConfirm(v, pv) {
    var why = reasonField('fix-r', 'Why you apply it (optional, kept in the Lifecycle record)', false);
    lifeDialog(pv.label + '?', 'Writes the definition of ' + pv.item + ' once, as you, with your own Microsoft sign-in: exactly the change in the dry run, nothing else. No item is created or deleted, and no row is deleted. Undo in the Lifecycle record writes the version before back.',
      [pv.item], why, 'Yes, apply it', function (reason) {
        you('Yes, apply it: ' + pv.item);
        var status = el('p', { cls: 'app-status', role: 'status', text: 'Writing the definition of ' + pv.item + '.' });
        say('builder', [status]);
        setBusy(true);
        careApi({ action: 'fix_confirm', token: pv.token, names: [pv.item], reason: reason }).then(function (got) {
          setBusy(false);
          if (got.error) { status.textContent = got.error + (got.hint ? ' ' + got.hint : ''); careOffer(); return; }
          status.textContent = got.done || '';
          if (got.after_words) say('builder', [got.after_words]);
          var buttons = [];
          if (got.undo) buttons.push({ label: got.undo.label, act: function () { fixUndo(v, got); } });
          buttons.push({ label: 'Back to the report', primary: true, act: careOffer });
          offer('What now?', buttons);
        });
      });
  }

  function fixUndo(v, got) {
    var reading = say('builder', [el('p', { cls: 'app-busy', text: 'Preparing the dry run of Undo' })]);
    setBusy(true);
    careApi({ action: 'fix_undo_preview', product: v.product.id, change: got.change }).then(function (pv) {
      settle(reading, pv.error ? 'The dry run of Undo did not come back.' : '');
      setBusy(false);
      if (pv.error) { fixFail(pv); return; }
      var d = pv.diff || {};
      var parts = [el('p', { cls: 'app-line', text: pv.say || '' }), el('p', { text: d.words || '' })];
      if (d.changed_since) parts.push(el('p', { cls: 'warn', text: d.changed_since }));
      if (d.diff) parts.push(el('details', { cls: 'app-change' }, [el('summary', { text: 'Show the change against Fabric now' }),
        el('pre', { cls: 'app-def app-diff', tabindex: '0', 'aria-label': 'What Undo changes in ' + pv.item, text: d.diff })]));
      parts.push(el('p', { cls: 'muted', text: pv.note || '' }));
      say('builder', parts, 'fix-undo-dry');
      if (!pv.token) { careOffer(); return; }
      offer('What now?', [{ label: 'Undo\u2026', primary: true, quiet: true, act: function () {
        var why = reasonField('fix-undo-r', 'Why you undo it (optional, kept in the Lifecycle record)', false);
        lifeDialog('Undo the fix in ' + pv.item + '?', 'Writes the version from before the fix back to ' + pv.item + ', as you, and records it. Only its definition; nothing is deleted or created.',
          [pv.item], why, 'Yes, undo it', function (reason) {
            you('Yes, undo it: ' + pv.item);
            var status = el('p', { cls: 'app-status', role: 'status', text: 'Writing back.' });
            say('builder', [status]);
            setBusy(true);
            careApi({ action: 'fix_undo_confirm', token: pv.token, names: [pv.item], reason: reason }).then(function (r) {
              setBusy(false);
              status.textContent = r.error ? r.error + (r.hint ? ' ' + r.hint : '') : (r.done || '');
              careOffer();
            });
          });
      } }, { label: 'Not now', act: careOffer }]);
    });
  }

  function run(args) {
    // APPOL2: the caretaker's update in place sets where to build, what to update and the product together; leaving it
    // (Back to Decide, Start over) clears all three, so a later dry run is a fresh one and says what it would do
    if (careProduct) { target = null; update = []; }
    careProduct = null;
    lifeApprove = false;
    var reading = null;
    var shopRead = args.sample && (!args.step || args.step === 'check');   // APSAMPLE1: the shop's own busy words
    if (args.sample && !onSample) say('onto', [LINES.sample_in || LINES.sample]);   // on the way into the shop, first
    if (args.sample && args.step === 'dry_run') reading = say('builder', [el('p', { cls: 'app-busy', text: LINES.sample_dry || 'Preparing the dry run' })]);
    else if (args.step === 'check' || args.decide || shopRead) reading = say('thinker', [el('p', { cls: 'app-busy', text: args.decide ? 'Recording your decision and counting again' : shopRead ? (LINES.sample_read || LINES.read) : LINES.read })]);
    setBusy(true);
    fetch('/app/api/step', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args)
    }).then(function (r) {
      if (r.status === 401) { window.location.assign('/app/login'); return null; }
      return r.json().catch(function () { return unread(r); });
    }).then(function (v) {
      if (!v) return;
      if (reading) settle(reading, ended(args, v));
      setBusy(false);
      show(v, args);
    }).catch(function () {
      var v = { error: 'Krusgraph could not be reached.' };
      // APTEST1: a call that never reached the server ends its busy line in words too (it kept its dots for good)
      if (reading) settle(reading, ended(args, v));
      setBusy(false);
      show(v, args);
    });
  }

  // The words a Check's or a decision's busy line ends in once its error is in; on an answer the busy bubble goes (APPOL4)
  function ended(args, v) {
    if (!v.error) return '';
    if (args.decide) return 'That did not finish.';
    // APSAMPLE1: the sample's own dry run says which step did not come back
    return args.sample && args.step === 'dry_run' ? 'The dry run did not come back.' : 'The check did not finish.';
  }

  // mascots.js is deferred after this file: start once every deferred script has run, so the first bubble has its figure
  var begun = false;
  function begin() {
    if (begun) return;
    begun = true;
    // APBUY1: back from Microsoft Marketplace (the landing page's "Back to Krusgraph and build"): the same dry run
    if (/[?&]back=build(&|$)/.test(window.location.search)) {
      try { window.history.replaceState(null, '', window.location.pathname); } catch (e) { /* the address stays */ }
      checkAgain('resume');
      return;
    }
    planLine();
    careStart();
  }
  if (window.Mascots || document.readyState === 'complete') begin();
  else { document.addEventListener('DOMContentLoaded', begin); window.addEventListener('load', begin); }
})();
