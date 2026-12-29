/* OSSIE2 (29 December 2026): "Check an Ossie file" in /app (guided_ossie.py), loaded only while KRUSGRAPH_APP_OSSIE is on.
   It reads a chosen file in the browser, sends its text when the button is pressed and draws the counts; or asks for the
   plan as an Ossie file and hands it to the browser as a download. Every word is the server's or fixed here, drawn with
   textContent, never as HTML. It changes no step of the chat and keeps nothing. */
(function () {
  'use strict';
  var root = document.getElementById('ossie-root');
  if (!root || !window.fetch) return;
  var API = root.getAttribute('data-api'), MAX = Number(root.getAttribute('data-max'));
  var pick = document.getElementById('ossie-pick'), text = document.getElementById('ossie-text');
  var said = document.getElementById('ossie-said'), out = document.getElementById('ossie-out');
  var go = document.getElementById('ossie-check'), save = document.getElementById('ossie-file');
  var busy = false;
  var MARK = { 'holds': '\u2713', 'does not hold': '\u2715', 'nothing to check': '\u2013', 'not counted': '?' };
  root.hidden = false;

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'cls') e.className = attrs[k];
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }

  function tell(words, login) {
    said.textContent = words;
    if (login && /^\/app\/login$/.test(login)) { said.appendChild(document.createTextNode(' ')); said.appendChild(el('a', { href: login, text: 'Sign in again' })); }
  }

  function hold(on) {                   // aria-disabled, not disabled: the button keeps the keyboard's focus
    busy = on;
    Array.prototype.forEach.call(root.querySelectorAll('button'), function (b) { if (on) b.setAttribute('aria-disabled', 'true'); else b.removeAttribute('aria-disabled'); });
  }

  function post(body, then) {
    hold(true);
    fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json(); })
      .then(function (v) { if (v.error) tell([v.error, v.hint].filter(Boolean).join(' '), v.login); else then(v); })
      .catch(function () { tell('That could not be done just now. Nothing was changed; try again.'); })
      .then(function () { hold(false); });
  }

  function item(x) {
    return el('li', null, [
      x.result ? el('span', { cls: 'ossie-pill r-' + x.result.split(' ').join('-'), text: (MARK[x.result] || '') + ' ' + x.result }) : null,
      el('span', { cls: 'ossie-what', text: x.what || x.name }),
      el('span', { cls: 'muted', text: x.says + (x.what && x.name ? ' (' + x.name + ')' : '') })]);
  }

  function part(title, items, open) {
    if (!items || !items.length) return null;
    var d = el('details', { cls: 'ossie-part' }, [el('summary', { text: title + ' (' + items.length + ')' }), el('ul', null, items.map(item))]);
    d.open = !!open;
    return d;
  }

  function draw(v, sent, more) {
    if (!more) out.textContent = '';
    var rest = null;
    if (v.left) {
      rest = el('button', { type: 'button', cls: 'app-chip', text: 'Count the rest (' + v.left.items + ')' });
      rest.addEventListener('click', function () {
        if (busy) return;
        tell('Counting the rest\u2026');
        post({ action: 'check', text: sent, resume_from: v.left.resume_from }, function (w) { rest.remove(); draw(w, sent, true); });
      });
    }
    var box = el('section', { cls: 'ossie-res', tabindex: '-1', 'aria-label': 'What the file declares, counted' }, [
      el('p', { cls: 'ossie-sum', text: v.format + ': ' + v.result }),
      part('Links', v.links, true), part('Keys', v.keys, v.links.length === 0),
      v.more ? el('p', { cls: 'muted', text: v.more + ' more are not drawn here.' }) : null,
      part('Metrics with no DAX equivalent', v.metrics, true), part('Metrics not looked at', v.metrics_not_read),
      part('Not understood or not used', v.not_read.items, true),
      v.not_read.total > v.not_read.items.length ? el('p', { cls: 'muted', text: 'Of ' + v.not_read.total + ' not understood, the first ' + v.not_read.items.length + ' are listed.' }) : null
    ].concat(v.notes.map(function (n) { return el('p', { cls: 'muted', text: n }); }), [rest]));
    out.appendChild(box);
    tell(v.left ? 'Counted in part.' : 'Counted. Nothing was written to Fabric.');
    box.focus({ preventScroll: true });
    box.scrollIntoView({ block: 'nearest' });
  }

  pick.addEventListener('change', function () {
    var f = pick.files && pick.files[0];
    if (!f) return;
    if (f.size > MAX) { pick.value = ''; tell('The file is too large: at most 512 KB is read.'); return; }
    var r = new FileReader();
    r.onload = function () { text.value = String(r.result); tell('Read ' + f.name + ' in your browser. Nothing is sent yet.'); };
    r.onerror = function () { tell('The file could not be read.'); };
    r.readAsText(f);
  });

  go.addEventListener('click', function () {
    if (busy) return;
    var sent = text.value;
    if (!sent.trim()) { tell('Choose a file or paste its text first.'); text.focus(); return; }
    tell('Counting its keys and links\u2026');
    post({ action: 'check', text: sent }, function (v) { draw(v, sent, false); });
  });

  save.addEventListener('click', function () {
    if (busy) return;
    tell('Making the file\u2026');
    post({ action: 'file' }, function (v) {
      var url = URL.createObjectURL(new Blob([v.file.text], { type: 'application/yaml' }));
      var a = el('a', { href: url, download: v.file.name, hidden: '' });
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
      tell('Downloaded ' + v.file.name + '.' + (v.left_out ? ' Left out by your decisions: ' + v.left_out + '.' : '') + ' Nothing was written to Fabric.');
    });
  });
})();
