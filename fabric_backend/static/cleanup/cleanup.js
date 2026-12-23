/* SWV1 (22 December 2026, experimental): the Clean up view under /app's chat (guided_cleanup.py), loaded only while
   KRUSGRAPH_SWEEP is on. It lists what runs in a workspace with no use Krusgraph can see: per finding the reason, the
   evidence counted and what Krusgraph cannot see; for a schedule, Yes or No to "switch it off" (only with
   KRUSGRAPH_SWEEP_APPLY, data-apply="1"). Then the dry run (each schedule as it is now, the exact request, a missing
   permission in plain words with the documented call to copy), a typed confirm, and a receipt with Undo.
   Every answer is the server's (POST /app/api/cleanup); this script decides nothing and writes nothing itself. Text from
   the server is set with textContent, never as markup. The view's status line is a polite live region. */
(function () {
  'use strict';
  var root = document.getElementById('cleanup');
  var body = document.getElementById('cleanup-body');
  if (!root || !body) return;
  var API = root.getAttribute('data-api') || '/app/api/cleanup';
  var APPLY = root.getAttribute('data-apply') === '1';
  var uid = 0;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null && text !== '') n.textContent = String(text);
    return n;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
    return parent;
  }
  function button(text, cls) {
    var b = el('button', 'btn ' + (cls || 'secondary'), text);
    b.type = 'button';
    return b;
  }
  function post(data) {
    return fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(data) }).then(function (r) {
      if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
      return r.json().catch(function () { return { error: 'The answer could not be read.', kind: 'error' }; });
    }).catch(function () { return { error: 'Krusgraph could not be reached.', kind: 'error' }; });
  }
  function labelled(label, text) {
    var p = el('p');
    return add(p, el('span', 'cleanup-label', label + ' '), document.createTextNode(String(text || '')));
  }
  function list(items, cls, tag) {
    var ul = el(tag || 'ul', cls || 'cleanup-evidence');
    (items || []).forEach(function (x) { ul.appendChild(el('li', null, x)); });
    return ul;
  }
  function disclose(summary, child) {
    var d = el('details');
    add(d, el('summary', null, summary), child);
    return d;
  }
  function problem(v) {
    var box = el('div', 'cleanup-problem');
    box.setAttribute('role', 'alert');
    add(box, labelled('Stopped:', v.error), v.hint ? el('p', 'muted tiny', v.hint) : null);
    return box;
  }

  // ---- the parts, in order: the workspace, the status, the findings, the dry run, the receipts
  var pick = el('div', 'cleanup-pick');
  var status = el('p', 'muted tiny cleanup-status');
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  var found = el('div', 'cleanup-found');
  var dry = el('div', 'cleanup-dryrun');
  var done = el('div', 'cleanup-done');
  add(body, pick, status, found, dry, done);

  var select = null;
  var readBtn = null;
  function say(text) { status.textContent = text || ''; }

  function workspaces() {
    say('Reading the names of your workspaces.');
    post({ action: 'workspaces' }).then(function (v) {
      pick.textContent = '';
      if (v.error) { say(''); pick.appendChild(problem(v)); return; }
      say('');
      var id = 'cleanup-ws';
      var lab = el('label', null, 'Workspace to read');
      lab.htmlFor = id;
      select = el('select');
      select.id = id;
      (v.workspaces || []).forEach(function (w) {
        var o = el('option', null, w.name || w.id);
        o.value = w.id;
        select.appendChild(o);
      });
      readBtn = button('Read the workspace', 'cleanup-go');
      readBtn.addEventListener('click', read);
      var costs = el('p', 'muted tiny', v.costs);
      add(pick, lab, add(el('div', 'cleanup-row'), select, readBtn), costs);
      if (!(v.workspaces || []).length) { readBtn.disabled = true; costs.textContent = 'No workspace can be read with your sign-in.'; }
    });
  }

  function card(c) {
    var li = el('li', 'cleanup-card');
    li.setAttribute('data-rule', c.rule || '');
    var h = el('h3', null, c.rank + '. ' + c.title);
    h.id = 'cleanup-c' + (++uid);
    li.setAttribute('aria-labelledby', h.id);
    add(li, h, el('p', 'cleanup-meta', c.rule + ' · class ' + c['class'] + ' · ' + c.basis), labelled('Item:', c.item),
        el('p', null, c.says), labelled('Why:', c.why), labelled('Load:', c.load + ' ' + c.money));
    if ((c.evidence || []).length) add(li, el('p', 'cleanup-label', 'What was counted'), list(c.evidence));
    if ((c.cannot_see || []).length) li.appendChild(disclose('What Krusgraph cannot see', list(c.cannot_see)));
    if (c.next) li.appendChild(labelled('What you can do:', c.next));
    if (c.apply_off) li.appendChild(el('p', 'muted tiny', c.apply_off));
    (c.schedules || []).forEach(function (s) {
      var fs = el('fieldset', 'cleanup-choice');
      fs.setAttribute('data-target', s.target);
      var name = 'cleanup-s' + (++uid);
      var row = el('div', 'cleanup-row');
      ['no', 'yes'].forEach(function (val) {
        var lab = el('label');
        var r = el('input');
        r.type = 'radio'; r.name = name; r.value = val; r.checked = val === 'no';
        add(lab, r, el('span', null, val === 'yes' ? 'Yes' : 'No'));
        row.appendChild(lab);
      });
      add(fs, el('legend', null, s.what), row);
      li.appendChild(fs);
    });
    return li;
  }

  function read() {
    if (!select) return;
    readBtn.disabled = true;
    found.textContent = ''; dry.textContent = '';
    say('Reading the workspace by fixed rules. This can take a minute; nothing is changed.');
    post({ action: 'read', workspace: select.value }).then(function (v) {
      readBtn.disabled = false;
      if (v.error) { say(''); found.appendChild(problem(v)); return; }
      say('Read ' + (v.cards || []).length + ' finding(s). ' + v.writes);
      var h = el('h3', null, 'What runs with no use in ' + (v.workspace || 'this workspace'));
      add(found, h, el('p', 'muted tiny', v.read), v.ranking ? el('p', 'muted tiny', v.ranking) : null);
      if (v.empty) found.appendChild(el('p', null, v.empty));
      var ol = el('ol', 'cleanup-cards');
      ol.setAttribute('aria-label', 'Findings, ranked by evidence');
      (v.cards || []).forEach(function (c) { ol.appendChild(card(c)); });
      found.appendChild(ol);
      var more = [].concat(v.cannot_see || [], v.not_read || [], v.not_checked || []);
      if (more.length) found.appendChild(disclose('What this read could not see or conclude', list(more)));
      if (v.choose && APPLY) {
        var go = button('Dry run: what would change', 'cleanup-go');
        go.addEventListener('click', dryRun);
        add(found, el('p', null, v.choose), go);
      }
    });
  }

  function chosen() {
    var out = [];
    found.querySelectorAll('fieldset.cleanup-choice').forEach(function (fs) {
      var yes = fs.querySelector('input[value="yes"]');
      if (yes && yes.checked) out.push(fs.getAttribute('data-target'));
    });
    return out;
  }

  function rowView(r) {
    var li = el('li', 'cleanup-dry');
    li.setAttribute('data-status', r.status || '');
    add(li, el('h3', null, r.item));
    if (r.would) li.appendChild(el('p', null, r.would));
    if (r.says) li.appendChild(el('p', null, r.says));
    if (r.why) li.appendChild(labelled('Not sent:', r.why));
    if (r.request && !r.consent) li.appendChild(disclose('The request Krusgraph would send', el('pre', null, r.request.method + ' ' + r.request.url + '\n' + r.request.body)));
    if (r.needs && !r.consent) li.appendChild(el('p', 'muted tiny', 'Permission it needs: ' + r.needs + '.'));
    if (r.consent) {
      var c = r.consent;
      var box = el('div', 'cleanup-consent');
      add(box, labelled('Missing permission:', c.says), el('p', null, 'What an administrator does: ' + c.admin));
      if ((c.steps || []).length) box.appendChild(disclose('The steps in Entra', list(c.steps, 'cleanup-steps', 'ol')));
      if (c.manual) box.appendChild(labelled('Or yourself, now:', c.manual));
      if (c.call) box.appendChild(disclose('The documented call to copy', add(el('div'), el('p', 'muted tiny', c.call_says + ' ' + (c.operation || '')),
        el('pre', null, c.call.method + ' ' + c.call.url + '\n' + c.call.body))));
      li.appendChild(box);
    }
    if (r.keeps) li.appendChild(el('p', 'muted tiny', r.keeps));
    if (r.check) li.appendChild(el('p', null, r.check));
    return li;
  }

  function typedConfirm(v, action, onDone) {
    var wrap = el('div', 'cleanup-typed');
    var id = 'cleanup-t' + (++uid);
    var lab = el('label', null, 'Type ' + v.typed + ' to confirm');
    lab.htmlFor = id;
    var input = el('input');
    input.type = 'text'; input.id = id; input.autocomplete = 'off'; input.spellcheck = false;
    input.setAttribute('aria-describedby', id + '-h');
    var hint = el('p', 'muted tiny', v.confirm_says);
    hint.id = id + '-h';
    var go = button(action === 'confirm' ? 'Switch off ' + v.count + ' schedule(s)' : 'Switch on ' + v.count + ' schedule(s)', 'cleanup-go');
    var note = el('p', 'muted tiny');
    note.setAttribute('role', 'status');
    go.addEventListener('click', function () {
      go.disabled = true;
      post({ action: action, token: v.token, typed: input.value }).then(function (got) {
        go.disabled = false;
        if (got.typed) { note.textContent = got.error; input.focus(); return; }
        onDone(got);
      });
    });
    add(wrap, lab, hint, add(el('div', 'cleanup-row'), input, go), note);
    return wrap;
  }

  function dryRun() {
    var targets = chosen();
    dry.textContent = '';
    if (!targets.length) { say('Answer Yes on at least one schedule first; nothing was read.'); return; }
    say('Reading each schedule you said yes to, as it is now. Nothing is changed.');
    post({ action: 'dry_run', targets: targets }).then(function (v) { showDry(v, 'confirm'); });
  }

  function showDry(v, action) {
    dry.textContent = '';
    if (v.error) { say(''); dry.appendChild(problem(v)); return; }
    say(v.writes);
    var h = el('h3', null, action === 'confirm' ? 'Dry run: switching off' : 'Dry run of Undo: switching back on');
    h.tabIndex = -1;
    var ol = el('ol', 'cleanup-rows');
    (v.rows || []).forEach(function (r) { ol.appendChild(rowView(r)); });
    add(dry, h, el('p', 'muted tiny', v.writes), ol);
    if (v.token) dry.appendChild(typedConfirm(v, action, showDone));
    else if (v.nothing) dry.appendChild(el('p', null, v.nothing));
    h.focus();
  }

  function receipt(rc) {
    var li = el('li', 'cleanup-receipt');
    li.setAttribute('data-receipt', rc.receipt);
    add(li, el('h3', null, (rc.action === 'switch_off' ? 'Switched off: ' : 'Switched on: ') + rc.item),
        el('p', null, rc.what), labelled('When (UTC):', rc.at), labelled('By:', rc.by), el('p', null, rc.read_back),
        labelled('Receipt:', rc.receipt), disclose('The schedule before', el('pre', null, rc.previous)));
    if (rc.undo) {
      var b = button('Undo: switch it back on');
      b.addEventListener('click', function () {
        say('Reading the schedule for Undo. Nothing is changed yet.');
        post({ action: 'undo_preview', receipt: rc.receipt }).then(function (v) { showDry(v, 'undo_confirm'); });
      });
      li.appendChild(b);
    }
    return li;
  }

  function showDone(v) {
    dry.textContent = '';
    if (v.error) { done.appendChild(problem(v)); say(''); return; }
    say(v.writes);
    var h = el('h3', null, v.stage === 'undone' ? 'Undone' : 'Receipt');
    h.tabIndex = -1;
    var ol = el('ol', 'cleanup-receipts');
    (v.receipts || []).forEach(function (rc) { ol.appendChild(receipt(rc)); });
    var rows = el('ol', 'cleanup-rows');
    (v.rows || []).filter(function (r) { return !r.receipt; }).forEach(function (r) { rows.appendChild(rowView(r)); });
    done.textContent = '';
    add(done, h, el('p', 'muted tiny', v.writes), ol, rows.childNodes.length ? rows : null);
    if (v.keep) done.appendChild(el('p', 'muted tiny', v.keep));
    if (v.receipt_markdown) done.appendChild(disclose('The receipt as a Markdown row, to keep', el('pre', null, v.receipt_markdown)));
    h.focus();
  }

  workspaces();
})();
