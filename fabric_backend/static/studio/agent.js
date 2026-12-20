/* VL6 (15 December 2026, experimental): the agent pane in /app's chat column. Loaded only while KRUSGRAPH_AGENT_PANE is
   on (guided_agent.page_parts). Next to the guided path (a second tab in the chat column), the person asks free-text
   questions of a Fabric data agent in the workspace the guided path chose. The answer is the data agent's own, from
   POST /app/api/agent, which calls the data agent's API in Fabric with the person's own sign-in (experimental: not yet
   tried live). Krusgraph hosts no model. The pane only asks and reads: it sends `agents` and `ask` to /app/api/agent and
   nothing else; changes to Fabric are made in the guided path. Text from the server is set as text, never as markup.
   Keyboard order: the chat column's tabs, the chat (or the pane), then the map. New answers are announced by the
   answers' own polite live region. Without this script the chat is as before. With the studio view on, below the split
   width the studio's one view control holds all three choices (Guided path, Ask the data agent, Map) and hides this
   column's own two tabs; it reads `asking` and hears `onchange` (studio.js).
   APFEAT1: by the question box (under it since APPOL4 (4)), up to four suggested questions built by fixed rules from the plan's table and measure
   names (`suggest` in the answer to `agents`); a tap only fills the box.
   APPAR2: a table the data agent writes in its answer (Markdown's pipe table: a header row, a separator row of dashes,
   then rows with as many cells) is drawn as a table, by fixed rules (parts()); every other line is text as before, and
   a block that breaks a rule stays text. Cells are set with textContent; the answer's words are not changed. */
(function () {
  'use strict';
  var root = document.getElementById('agent-root');
  var chat = document.querySelector('.app-chat');
  var log = document.getElementById('app-log');
  var input = document.getElementById('app-input');
  var head = chat && chat.querySelector('.app-head');
  if (!root || !chat || !log || !input || !head) return;
  var API = root.getAttribute('data-api') || '/app/api/agent';
  var agents = [];
  var workspace = null;
  var loading = false;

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
  function post(body) {
    return fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body) }).then(function (r) {
      if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
      return r.json().catch(function () { return { error: 'The answer could not be read.', kind: 'error' }; });
    }).catch(function () { return { error: 'Krusgraph could not be reached.', kind: 'error' }; });
  }

  // ---- the chat column's two tabs: the guided path (the chat as it is) and the pane
  var bar = el('div', 'agent-tabs');
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', 'In this column');
  var bGuided = el('button', 'agent-tab', 'Guided path');
  var bAsk = el('button', 'agent-tab', 'Ask the data agent');
  bGuided.type = bAsk.type = 'button';
  bGuided.setAttribute('aria-controls', 'app-log');
  bAsk.setAttribute('aria-controls', 'agent-pane');
  add(bar, bGuided, bAsk);
  head.parentNode.insertBefore(bar, head.nextSibling);

  // ---- the pane, after the chat's input row, so the keyboard reaches it after the chat and before the map
  var pane = el('section', 'agent-pane');
  pane.id = 'agent-pane';
  pane.setAttribute('aria-labelledby', 'agent-h');
  pane.hidden = true;
  var top = el('div', 'agent-top');
  var h2 = el('h2', null, 'Ask your data agent');
  h2.id = 'agent-h';
  add(top, h2, el('span', 'agent-badge', 'Experimental'));
  var lede = el('p', 'muted tiny agent-lede', 'Your question goes to the Fabric data agent in your workspace, with your own sign-in. Krusgraph hosts no model.');   // APPOL4 (4): two sentences; "asks and reads only" is said at the box
  var status = el('div', 'agent-status');
  var answers = el('ol', 'agent-answers');
  answers.setAttribute('aria-live', 'polite');           // a list with a live region (role="log" would hide the list)
  answers.setAttribute('aria-relevant', 'additions');
  answers.setAttribute('aria-label', 'Answers from the data agent');
  answers.tabIndex = 0;                                  // APPOL3: in the split view the answers scroll; a keyboard can scroll them
  var form = el('form', 'agent-form');
  form.hidden = true;
  form.noValidate = true;
  var pickWrap = el('div', 'agent-pick');
  // APFEAT1: questions built by fixed rules from the plan's names (guided_agent.suggestions); a tap puts one in the box
  var suggest = el('div', 'agent-suggest');
  suggest.hidden = true;
  var qId = 'agent-q';
  var qLab = el('label', null, 'Your question');
  qLab.htmlFor = qId;
  var q = el('textarea', 'agent-q');
  q.id = qId;
  q.rows = 3;
  q.maxLength = 1000;
  q.setAttribute('aria-describedby', 'agent-q-hint');
  var hint = el('p', 'muted tiny', 'Asks and reads only. Enter sends; Shift+Enter adds a line.');
  hint.id = 'agent-q-hint';
  var send = el('button', 'btn small agent-send', 'Ask');
  send.type = 'submit';
  // APPOL4 (4): the question box comes first and the suggested questions under it, so the box and Ask are in view
  // before the first question at 1280 x 720 too (the suggestions pushed them under the fold)
  add(form, pickWrap, qLab, q, add(el('div', 'agent-row'), hint, send), suggest);
  add(pane, top, lede, status, answers, form);
  input.parentNode.insertBefore(pane, input.nextSibling);
  root.remove();
  // the chat's log keeps its polite live region; its list semantics come back (role="log" on an <ol> hides them)
  if (log.getAttribute('role') === 'log') { log.removeAttribute('role'); log.setAttribute('aria-live', 'polite'); }

  function tab(ask) {
    bGuided.setAttribute('aria-pressed', ask ? 'false' : 'true');
    bAsk.setAttribute('aria-pressed', ask ? 'true' : 'false');
    log.hidden = !!ask;
    input.hidden = !!ask;
    pane.hidden = !ask;
    chat.classList.toggle('agent-on', !!ask);
    if (ask) load();
    if (api.onchange) api.onchange(!!ask);
  }
  var api = { bar: bar, onchange: null, asking: function () { return !pane.hidden; } };
  tab(false);
  bGuided.addEventListener('click', function () { tab(false); });
  bAsk.addEventListener('click', function () { tab(true); });

  // ---- which data agent answers: the ones in the workspace the guided path chose
  var select = null;
  function chosen() {
    var id = select ? select.value : (agents[0] && agents[0].id);
    return agents.filter(function (a) { return a.id === id; })[0] || null;
  }
  function toGuided() {
    tab(false);
    var chips = Array.prototype.slice.call(input.querySelectorAll('button:not([disabled])'));
    var dry = chips.filter(function (b) { return /dry run/i.test(b.textContent || ''); })[0];
    var target = dry || chips[0] || bGuided;
    target.focus();
  }
  function load() {
    if (loading) return;
    loading = true;
    status.textContent = '';
    status.appendChild(el('p', 'muted', 'Looking for data agents in your workspace.'));
    post({ action: 'agents' }).then(function (v) {
      loading = false;
      status.textContent = '';
      pickWrap.textContent = '';
      select = null;
      agents = v.agents || [];
      workspace = v.workspace || null;
      status.setAttribute('data-kind', v.kind || (v.error ? 'error' : 'ready'));
      if (v.error) {
        form.hidden = true;
        add(status, problem(v));
        return;
      }
      if (!agents.length) {
        form.hidden = true;
        var b = el('button', 'btn small agent-go', v.kind === 'no_agent' ? 'Go to the dry run in the guided path' : 'Go to the guided path');
        b.type = 'button';
        b.addEventListener('click', toGuided);
        add(status, el('p', null, v.say || 'There is no data agent to ask yet.'), b);
        return;
      }
      form.hidden = false;
      suggestions(v.suggest);
      if (agents.length === 1) {
        add(pickWrap, el('p', 'agent-who', 'Asks ' + agents[0].name + ' in ' + workspace + '.'));
      } else {
        var lab = el('label', null, 'Data agent in ' + workspace);
        lab.htmlFor = 'agent-pick';
        select = el('select', 'agent-select');
        select.id = 'agent-pick';
        agents.forEach(function (a) { var o = el('option', null, a.name); o.value = a.id; select.appendChild(o); });
        add(pickWrap, lab, select);
      }
    });
  }

  // APFEAT1: each suggestion fills the question box and moves the focus there; nothing is sent until the person asks
  function suggestions(list) {
    suggest.textContent = '';
    list = (list || []).filter(function (x) { return x && typeof x.question === 'string' && x.question; });
    suggest.hidden = !list.length;
    if (!list.length) return;
    var hId = 'agent-suggest-h';
    var sh = el('p', 'agent-suggest-h', 'Questions to start with');
    sh.id = hId;
    var row = el('div', 'agent-chips');
    row.setAttribute('role', 'group');
    row.setAttribute('aria-labelledby', hId);
    list.forEach(function (x) {
      var b = el('button', 'agent-chip', x.question);
      b.type = 'button';
      b.setAttribute('data-rule', String(x.rule || ''));
      b.addEventListener('click', function () {
        q.value = x.question;
        q.focus();
        if (q.setSelectionRange) q.setSelectionRange(q.value.length, q.value.length);
      });
      row.appendChild(b);
    });
    add(suggest, sh, row, el('p', 'muted tiny', 'Made by fixed rules from the names in your plan. A tap puts one in the box.'));
  }

  function problem(v) {
    var box = el('div', 'agent-problem');
    box.setAttribute('data-kind', v.kind || 'error');
    var title = v.kind === 'consent' ? 'A permission is missing' : v.kind === 'no_access' ? 'No access' : v.kind === 'not_found' ? 'Not found' : 'That did not work';
    add(box, el('p', 'agent-problem-h', title), el('p', null, v.error || 'The data agent did not answer.'), v.hint ? el('p', 'muted tiny', v.hint) : null);
    return box;
  }

  // APPAR2: the answer's text split into text and tables, by fixed rules: a table is a header line that starts and ends
  // with "|", then a separator line of dashes (":" for alignment allowed) with the same number of cells, then lines with
  // the same number of cells. Anything else, and a block that breaks a rule, is text. At most MAX_ROWS rows a table.
  var MAX_ROWS = 200;
  var SEP = /^:?-{3,}:?$/;
  function cells(line) {
    var t = line.trim();
    if (t.length < 2 || t.charAt(0) !== '|' || t.charAt(t.length - 1) !== '|') return null;
    return t.slice(1, -1).split('|').map(function (c) { return c.trim(); });
  }
  function parts(answer) {
    var lines = String(answer || '').split(/\r?\n/);
    var out = [], text = [];
    function flush() { if (text.length) { out.push({ text: text.join('\n') }); text = []; } }
    for (var i = 0; i < lines.length; i++) {
      var head = cells(lines[i]), sep = i + 1 < lines.length ? cells(lines[i + 1]) : null;
      if (head && sep && sep.length === head.length && sep.every(function (c) { return SEP.test(c); })) {
        var rows = [], j = i + 2;
        for (; j < lines.length; j++) {
          var r = cells(lines[j]);
          if (!r || r.length !== head.length) break;
          rows.push(r);
        }
        if (rows.length && rows.length <= MAX_ROWS) {
          // the text before the table, without its trailing blank lines; the table; the text after it
          while (text.length && !text[text.length - 1].trim()) text.pop();
          flush();
          out.push({ head: head, rows: rows });
          i = j - 1;
          while (i + 1 < lines.length && !lines[i + 1].trim()) i++;
          continue;
        }
      }
      text.push(lines[i]);
    }
    flush();
    return out;
  }
  var tables = 0;
  function drawAnswer(answer) {
    var got = answer ? parts(answer) : [];
    if (!got.length) return [el('p', 'agent-text', '(The data agent gave no text.)')];
    return got.map(function (x) {
      if (x.text !== undefined) return el('p', 'agent-text', x.text);
      tables += 1;
      var t = el('table', 'agent-table');
      var thead = el('thead'), tr = el('tr');
      x.head.forEach(function (c) { var th = el('th', null, c); th.setAttribute('scope', 'col'); tr.appendChild(th); });
      add(t, add(thead, tr));
      var tb = el('tbody');
      x.rows.forEach(function (r) { var row = el('tr'); r.forEach(function (c) { row.appendChild(el('td', null, c)); }); tb.appendChild(row); });
      t.appendChild(tb);
      // a table that scrolls sideways is a focusable, named region, so a keyboard can scroll it (as the chat's map)
      var wrap = el('div', 'agent-table-wrap');
      wrap.setAttribute('tabindex', '0');
      wrap.setAttribute('role', 'region');
      wrap.setAttribute('aria-label', 'Table ' + tables + ' in the data agent\'s answer');
      return add(wrap, t);
    });
  }

  // ---- one question, one answer, with who answered and that it ran with the person's sign-in
  function ask() {
    var text = q.value.trim();
    var a = chosen();
    if (!text || !a || send.disabled) return;
    send.disabled = true;
    form.setAttribute('aria-busy', 'true');
    var li = el('li', 'agent-turn');
    add(li, add(el('p', 'agent-you'), el('span', 'agent-label', 'You asked '), el('span', null, text)));
    var wait = el('p', 'muted agent-wait', 'Asking ' + a.name + '.');
    li.appendChild(wait);
    answers.appendChild(li);
    post({ action: 'ask', agent: a.id, question: text }).then(function (v) {
      send.disabled = false;
      form.removeAttribute('aria-busy');
      wait.remove();
      if (v.error) {
        li.setAttribute('data-kind', v.kind || 'error');
        li.appendChild(problem(v));
      } else {
        li.setAttribute('data-kind', 'answer');
        var ans = el('div', 'agent-answer');
        add(ans, el('p', 'agent-by', 'Answered by the data agent ' + (v.agent || a.name) + ' in ' + (v.workspace || workspace) +
          ', with your own sign-in.'));
        drawAnswer(v.answer).forEach(function (n) { ans.appendChild(n); });
        li.appendChild(ans);
        q.value = '';
      }
      if (li.scrollIntoView) li.scrollIntoView({ block: 'nearest' });
    });
  }
  form.addEventListener('submit', function (e) { e.preventDefault(); ask(); });
  q.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(); }
  });
  api.tab = tab;
  api.reload = function () { loading = false; load(); };
  window.KrusgraphAgent = api;
})();
