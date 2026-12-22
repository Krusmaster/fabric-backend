/* BLD1 (22 December 2026, experimental): the build screen in /app, "Build from this audit" (fabric_backend/build_all.py),
   loaded only while KRUSGRAPH_BUILD_ALL is on. It watches the chat log (#app-log) for the dry run's bubble on your own
   Fabric and adds the button "Build from this audit" at its end; window.KrusgraphBuildAll.open({workspace, source,
   schema, target?}) opens the same screen from another place (the audit report). The screen is one bubble: where it
   builds, the trial or subscription and the capacity as the server read them, every item with a tick box (experimental
   ones marked, gated ones unticked with the reason and their own "Create anyway"), and "Left out until you decide".
   Its button opens Create's own confirm dialog ("Create these N items in Fabric?", the names in order); Create runs
   item by item through /app/api/build {confirm, create, state}, then verify_build, then the receipt to download (a
   Blob each). Every word is the server's or fixed here, set with textContent; nothing is sent but to this site. */
(function () {
  'use strict';
  var root = document.getElementById('ball-root');
  var log = document.getElementById('app-log');
  if (!root || !log || !window.fetch) return;
  var API = root.getAttribute('data-api') || '/app/api/build';
  var n = 0;
  var dialog = null;
  var saved = [];

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'cls') e.className = attrs[k];
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function badge(text, cls) { return el('span', { cls: 'app-badge' + (cls ? ' ' + cls : ''), text: text || '' }); }
  function button(text, cls) { return el('button', { type: 'button', cls: 'app-chip' + (cls ? ' ' + cls : ''), text: text }); }

  function sample() {
    var m = document.getElementById('app-mode');
    return !!(m && m.getAttribute('data-mode') === 'sample');
  }

  function api(body) {
    return fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.status === 401) { window.location.assign('/app/login'); return new Promise(function () {}); }
        return r.json().catch(function () { return { error: 'The answer could not be read (status ' + r.status + ').', hint: 'Try again in a moment.' }; });
      })
      .catch(function () { return { error: 'Krusgraph could not be reached.' }; });
  }

  // A builder's bubble of its own, at the end of the chat log (the chat's aria-live log announces it)
  function bubble(kids, extra) {
    var bub = el('div', { cls: 'app-bub' }, [el('span', { cls: 'app-who', text: 'Builder' })].concat(kids));
    var li = el('li', { cls: 'app-msg builder ball-msg' + (extra ? ' ' + extra : '') }, [el('span', { cls: 'app-face', 'aria-hidden': 'true' }), bub]);
    log.appendChild(li);
    if (li.scrollIntoView) li.scrollIntoView({ block: 'nearest' });
    return li;
  }
  function problem(v, again) {
    var b = button('Try again');
    var li = bubble([el('p', { text: v.error || 'That did not work.' }), v.hint ? el('p', { cls: 'muted', text: v.hint }) : null,
      v.kind === 'upgrade' && /^https:\/\//.test(v.upgrade_url || '') ? el('p', null, [el('a', { href: v.upgrade_url, rel: 'noopener' }, ['Subscribe through Microsoft Marketplace'])]) : null,
      el('div', { cls: 'ball-row' }, [b])], 'error');
    b.addEventListener('click', function () { li.remove(); again(); });
    b.focus({ preventScroll: true });
  }

  // ------------------------------------------------------------ the button under the dry run ----------------------
  function isDry(li) {
    return li && li.nodeType === 1 && li.classList.contains('app-msg') && li.classList.contains('builder') &&
      !li.classList.contains('ball-msg') && !li.getAttribute('data-ball') &&
      li.querySelector('ul.app-items[aria-label="What the dry run would write"]');
  }
  function offer(li) {
    li.setAttribute('data-ball', 'shown');
    var bub = li.querySelector('.app-bub');
    if (!bub) return;
    var id = 'ball-o-' + (++n);
    var b = button('Build from this audit', 'primary');
    b.addEventListener('click', function () { open({}); });
    bub.appendChild(el('section', { cls: 'ball-offer', 'aria-labelledby': id }, [
      el('h3', { id: id, cls: 'app-verify-h', text: 'Every item in one dry run' }),
      el('p', { cls: 'muted', text: 'One screen, one confirmation: every item in one dry run, created only when you confirm the names.' }),
      el('div', { cls: 'ball-row' }, [b])]));
  }

  // ------------------------------------------------------------ the screen ------------------------------------------
  function open(where) {
    var busy = bubble([el('p', { cls: 'app-busy', text: 'Preparing the dry run of every item' })]);
    api(Object.assign({ action: 'build_all' }, where || {})).then(function (v) {
      busy.remove();
      if (v.error) { problem(v, function () { open(where); }); return; }
      screen(v);
    });
  }

  function screen(v) {
    var s = v.build_all || {};
    var id = 'ball-h-' + (++n);
    var h = el('h3', { id: id, cls: 'app-verify-h', tabindex: '-1', text: s.title || 'Build from this audit' });
    var rows = {};
    var boxes = {};
    var sure = {};
    var list = el('ul', { cls: 'app-items ball-items', 'aria-label': 'Every item, in build order' });
    (s.items || []).forEach(function (x) {
      var li = el('li', { cls: 'app-item ball-item a-' + x.action, 'data-kind': x.kind });
      var head = el('div', { cls: 'app-item-h' });
      if (x.tickable) {
        var cb = el('input', { type: 'checkbox', id: 'ball-cb-' + n + '-' + x.kind, value: x.kind });
        cb.checked = !!x.ticked;
        boxes[x.kind] = cb;
        head.appendChild(el('label', { cls: 'ball-tick', for: cb.id }, [cb, el('strong', { text: x.name }), el('span', { cls: 'muted', text: ' ' + (x.label || '') })]));
      } else {
        head.appendChild(el('strong', { text: x.name }));
        head.appendChild(el('span', { cls: 'muted', text: x.label || '' }));
      }
      head.appendChild(badge(x.badge, x.action));
      if (x.experimental) head.appendChild(badge('Experimental', 'ball-exp'));
      li.appendChild(head);
      if (x.why) li.appendChild(el('p', { cls: x.gate ? 'warn' : 'muted', text: x.why }));
      if (x.gate) {
        if (x.gate.first) li.appendChild(el('p', { cls: 'muted tiny', text: 'First: ' + x.gate.first }));
        var any = el('input', { type: 'checkbox', id: 'ball-any-' + n + '-' + x.kind });
        sure[x.kind] = any;
        boxes[x.kind].disabled = true;
        any.addEventListener('change', function () { boxes[x.kind].disabled = !any.checked; if (!any.checked) boxes[x.kind].checked = false; changed(); });
        li.appendChild(el('label', { cls: 'ball-tick ball-anyway', for: any.id }, [any, el('span', { text: x.gate.anyway || 'Create anyway' })]));
      }
      var card = (v.items || []).filter(function (c) { return c.kind === x.kind; })[0] || {};
      if (card.consent) li.appendChild(el('p', { cls: 'warn', text: [card.consent.error, card.consent.hint].filter(Boolean).join(' ') }));
      if (card.definition) {
        li.appendChild(el('details', null, [el('summary', { text: 'Show definition' }), el('pre', { cls: 'app-def', tabindex: '0', text: card.definition })]));
      }
      rows[x.kind] = li;
      list.appendChild(li);
    });
    var t = v.target || {};
    var acc = s.access || {};
    var cap = s.capacity || {};
    var held = s.held || [];
    var go = button('', 'primary');
    var said = el('p', { cls: 'muted tiny ball-said', role: 'status' });
    var parts = [h, el('p', { cls: 'muted', text: s.line || '' }),
      el('p', null, [el('span', { cls: 'muted', text: 'Builds in: ' }), el('strong', { cls: 'app-target', text: t.line || '' })]),
      list,
      el('section', { cls: 'ball-held', 'aria-label': s.held_title || 'Left out until you decide' }, [
        el('h4', { text: (s.held_title || 'Left out until you decide') + ' (' + held.length + ')' }),
        held.length ? el('ul', null, held.map(function (x) { return el('li', null, [el('strong', { text: x.what }), el('span', { text: ': ' + x.why })]); }))
          : el('p', { cls: 'muted', text: 'Nothing: no decision is open.' })])];
    if ((s.rejected || []).length) {
      parts.push(el('details', null, [el('summary', { text: 'Left out by your decisions (' + s.rejected.length + ')' }),
        el('ul', null, s.rejected.map(function (x) { return el('li', { text: x.what + ': ' + x.why }); }))]));
    }
    var ul = el('ul', { cls: 'ball-before', 'aria-label': 'Before you build' }, [el('li', { text: acc.words || 'Trial or subscription: not checked.' }),
      el('li', { text: cap.words || 'Capacity: not checked.' })]);
    if (/^https:\/\//.test(acc.offer_url || '') && acc.state !== 'subscribed' && acc.state !== 'access') {
      ul.appendChild(el('li', null, [el('a', { href: acc.offer_url, rel: 'noopener' }, ['Subscribe through Microsoft Marketplace'])]));
    }
    parts.push(ul);
    parts.push(el('div', { cls: 'ball-row' }, [go]));
    parts.push(said);
    parts.push(el('p', { cls: 'muted tiny', text: v.note || '' }));
    var li = bubble(parts, 'ball-screen');
    var state = { token: v.token, creates: v.creates || [], target: t, items: v.items || [] };

    function ticked() { return Object.keys(boxes).filter(function (k) { return boxes[k].checked; }); }
    function label() {
      var k = state.creates.length;
      go.textContent = k ? 'Create ' + (k === 1 ? 'this item' : 'these ' + k + ' items') + '\u2026' : 'Tick one item or more';
      go.disabled = !k;
    }
    function changed() {
      var want = ticked();
      var model = boxes.semantic_model, report = boxes.report;
      if (model && report && !model.checked && report.checked) { report.checked = false; want = ticked(); }
      if (report && model) report.disabled = !model.checked;
      if (!want.length) { state.creates = []; label(); said.textContent = 'Nothing is ticked.'; return; }
      go.disabled = true;
      api({ action: 'build_pick', token: state.token, ticked: want, anyway: Object.keys(sure).filter(function (k) { return sure[k].checked; }) }).then(function (got) {
        if (got.error) { said.textContent = got.error + (got.hint ? ' ' + got.hint : ''); state.creates = []; label(); return; }
        state.creates = got.creates || [];
        said.textContent = got.say || '';
        label();
      });
    }
    Object.keys(boxes).forEach(function (k) { boxes[k].addEventListener('change', changed); });
    if (boxes.report && boxes.semantic_model) boxes.report.disabled = !boxes.semantic_model.checked || boxes.report.disabled;
    label();
    go.addEventListener('click', function () { confirm(state, li); });
    h.focus({ preventScroll: true });
  }

  // ------------------------------------------------------------ Create's confirm, unchanged in its words -----------
  function confirm(state, screenLi) {
    var opener = document.activeElement;
    if (dialog) dialog.remove();
    var items = state.creates;
    var badges = {};
    state.items.forEach(function (x) { badges[x.name] = [x.badge, x.action]; });
    var h = el('h2', { id: 'ball-confirm-h', tabindex: '-1', text: 'Create ' + (items.length === 1 ? 'this item' : 'these ' + items.length + ' items') + ' in Fabric?' });
    var cancel = button('Cancel');
    var yes = button('Yes, create them', 'primary');
    dialog = el('dialog', { cls: 'app-dialog', 'aria-labelledby': 'ball-confirm-h', 'aria-describedby': 'ball-confirm-d' }, [h,
      el('p', { id: 'ball-confirm-d', text: 'In ' + (state.target.line || '') + ', as you, with your own Microsoft sign-in. Krusgraph writes only these, in this order, and deletes nothing. Open decisions stay left out.' }),
      el('ol', { cls: 'app-confirm-list' }, items.map(function (x) {
        var b = badges[x.name] || ['', ''];
        return el('li', null, [el('strong', { text: x.name }), ' ', el('span', { cls: 'muted', text: x.label }), ' ', badge(b[0], b[1])]);
      })),
      el('div', { cls: 'app-dialog-b' }, [cancel, yes])]);
    document.body.appendChild(dialog);
    function close() { dialog.close(); if (opener && opener.focus) opener.focus(); }
    cancel.addEventListener('click', close);
    yes.addEventListener('click', function () {
      dialog.close();
      screenLi.querySelectorAll('input, button').forEach(function (b) { b.disabled = true; });
      create(state, items);
    });
    if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', '');
    h.focus();
  }

  function create(state, items) {
    api({ action: 'confirm', token: state.token, names: items.map(function (x) { return x.name; }) }).then(function (got) {
      if (got.error) { problem(got, function () { open({}); }); return; }
      var rows = {};
      var status = el('p', { cls: 'app-status', role: 'status', text: 'Starting.' });
      var list = el('ol', { cls: 'app-items' }, got.items.map(function (x) {
        rows[x.kind] = el('li', { cls: 'app-item a-wait' }, [el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: x.label }), badge('Waiting', 'wait')])]);
        return rows[x.kind];
      }));
      bubble([el('p', { text: 'Creating, one item after the other, as you.' }), status, list]);
      var results = [];
      var i = 0;
      function row(card) {
        var li = el('li', { cls: 'app-item a-' + card.action }, [el('div', { cls: 'app-item-h' }, [el('strong', { text: card.name }), el('span', { cls: 'muted', text: card.label || '' }), badge(card.badge, card.action)])]);
        if (card.words) li.appendChild(el('p', { text: card.words }));
        (card.created || []).forEach(function (c) {
          if (/^https:\/\//.test(c.url || '')) li.appendChild(el('a', { href: c.url, target: '_blank', rel: 'noopener noreferrer', text: 'Open ' + c.name + ' in Fabric' }));
        });
        return li;
      }
      function finish(x, card) {
        results.push(card);
        var li = row(card);
        rows[x.kind].replaceWith(li);
        rows[x.kind] = li;
        i += 1;
        next();
      }
      function poll(x, opId) {
        setTimeout(function () {
          api({ action: 'state', operation_id: opId }).then(function (st) {
            if (st.error && st.kind !== 'rate_limited') { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'error', badge: 'Not known', words: st.error }); return; }
            if (st.status === 'done' && st.item) { finish(x, Object.assign({ name: x.name, label: x.label }, st.item)); return; }
            if (st.status === 'lost') { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'started', badge: 'Started', words: st.words || '' }); return; }
            if (st.words) status.textContent = (i + 1) + ' of ' + got.items.length + ': ' + st.words;
            poll(x, opId);
          });
        }, 1500);
      }
      function next() {
        if (i >= got.items.length) {
          var made = results.filter(function (r) { return r.action === 'create' || r.action === 'update' || r.action === 'skip'; }).length;
          status.textContent = 'Finished: ' + made + ' of ' + results.length + ' in Fabric.';
          if (made) verify(); else bubble([el('p', { text: 'Nothing was created, so there is nothing to read back.' })]);
          return;
        }
        var x = got.items[i];
        status.textContent = (i + 1) + ' of ' + got.items.length + ': creating ' + String(x.label || '').toLowerCase() + ' ' + x.name + '\u2026';
        rows[x.kind].replaceChildren(el('div', { cls: 'app-item-h' }, [el('strong', { text: x.name }), el('span', { cls: 'muted', text: x.label }), badge('Creating\u2026', 'busy')]));
        api({ action: 'create', run: got.run, kind: x.kind }).then(function (op) {
          if (op.error) { finish(x, { kind: x.kind, name: x.name, label: x.label, action: 'error', badge: 'Not written', words: [op.error, op.hint].filter(Boolean).join(' ') }); return; }
          poll(x, op.operation_id);
        });
      }
      next();
    });
  }

  // ------------------------------------------------------------ verify_build, then the receipt ------------------------
  function verify() {
    var busy = bubble([el('p', { cls: 'app-busy', text: 'Reading back what was built' })]);
    api({ action: 'verify' }).then(function (v) {
      busy.remove();
      if (v.error) { problem(v, verify); return; }
      var c = v.counts || {};
      var get = button('Get the receipt', 'primary');
      var where = el('div', { cls: 'app-saves', role: 'group', 'aria-label': 'Save the receipt' });
      bubble([el('h3', { cls: 'app-verify-h', text: v.title || '' }), v.summary ? el('p', { text: v.summary }) : null,
        el('p', { text: (c.items || 0) + ' read back: ' + (c.verified || 0) + ' match the dry run, ' + (c.differs || 0) + ' differ, ' + (c.not_checked || 0) + ' not checked.' }),
        el('div', { cls: 'ball-row' }, [get]), where, el('p', { cls: 'muted tiny', text: v.note || '' })], 'ball-verify');
      get.addEventListener('click', function () { receipt(get, where); });
    });
  }

  function save(name, text, type) {
    var url = URL.createObjectURL(new Blob([text], { type: type }));
    saved.push(url);
    return el('a', { cls: 'app-chip app-save', href: url, download: name }, [el('span', { text: 'Save ' + name })]);
  }

  function receipt(get, where) {
    get.disabled = true;
    api({ action: 'receipt' }).then(function (v) {
      get.disabled = false;
      if (v.error) { where.replaceChildren(el('p', { cls: 'warn', text: v.error })); return; }
      saved.forEach(function (u) { URL.revokeObjectURL(u); });
      saved = [];
      var first = save(v.file_name, v.file, 'application/json');
      where.replaceChildren(first, save(v.report_file_name, v.report, 'text/markdown'), el('p', { cls: 'muted tiny', text: v.note || '' }));
      first.focus({ preventScroll: true });
    });
  }

  new MutationObserver(function (changes) {
    if (sample()) return;
    changes.forEach(function (ch) {
      Array.prototype.forEach.call(ch.addedNodes, function (li) { if (isDry(li)) offer(li); });
    });
  }).observe(log, { childList: true });
  window.KrusgraphBuildAll = { open: open };
})();
