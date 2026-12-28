/* APPDL1 (28 December 2026): "Download the drafts" in /app (guided_drafts.py), loaded only while KRUSGRAPH_APP_DOWNLOADS
   is on. It watches the chat log (#app-log) for the dry run's bubble (its list of items) on your own Fabric, asks POST
   /app/api/drafts for the card once per bubble and draws it at the end of that bubble. A button asks the same address for
   one file and hands it to the browser as a download, under the name the server gave it. Every word is the server's or
   fixed here, drawn with textContent, never as HTML. It changes no step of the chat, moves no focus and keeps no file. */
(function () {
  'use strict';
  var root = document.getElementById('drafts-root');
  var log = document.getElementById('app-log');
  if (!root || !log || !window.fetch) return;
  var API = root.getAttribute('data-api') || '/app/api/drafts';
  var n = 0;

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

  function sample() {
    var m = document.getElementById('app-mode');
    return !!(m && m.getAttribute('data-mode') === 'sample');
  }

  function isDryRun(li) {
    return !!li && li.nodeType === 1 && li.classList.contains('app-msg') && li.classList.contains('builder') &&
      !li.getAttribute('data-drafts') && !!li.querySelector('ul.app-items[aria-label="What the dry run would write"]');
  }

  function post(body) {
    return fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }

  function nameOf(r) {
    var m = /filename="([A-Za-z0-9._-]+)"/.exec(r.headers.get('Content-Disposition') || '');
    return m ? m[1] : '';
  }

  function save(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = el('a', { href: url, download: name, hidden: '' });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
  }

  function card(c) {
    var id = 'drafts-h-' + (++n);
    var busy = false;
    var said = el('p', { cls: 'drafts-said', role: 'status', 'aria-live': 'polite' });
    function tell(words, login) {
      said.textContent = words;
      if (login && /^\/app\/login$/.test(login)) { said.appendChild(document.createTextNode(' ')); said.appendChild(el('a', { href: login, text: 'Sign in again' })); }
    }
    var buttons = [];
    function hold(on) {                 // aria-disabled, not disabled: the button keeps the keyboard's focus
      busy = on;
      buttons.forEach(function (b) { if (on) b.setAttribute('aria-disabled', 'true'); else b.removeAttribute('aria-disabled'); });
    }
    var list = el('ul', { cls: 'drafts-list', 'aria-label': 'The drafts' }, (c.drafts || []).map(function (d, i) {
      var note = id + '-n' + i;
      var b = el('button', { type: 'button', cls: 'app-chip', 'data-draft': d.draft, 'aria-describedby': note }, [
        el('span', { text: d.label + ' (' + d.ext + ')' })]);
      b.addEventListener('click', function () {
        if (busy) return;
        hold(true);
        tell('Making the file: ' + d.label + '\u2026');
        post({ action: 'file', draft: d.draft, plan: c.plan }).then(function (r) {
          var name = r.ok ? nameOf(r) : '';
          if (name) return r.blob().then(function (blob) { save(blob, name); tell('Downloaded ' + name + '. Nothing was written to Fabric.'); });
          return r.json().then(function (v) { tell([v.error, v.hint].filter(Boolean).join(' ') || 'The file could not be made.', v.login); });
        }).catch(function () { tell('The file could not be made just now. Nothing was changed; try again.'); }).then(function () { hold(false); });
      });
      buttons.push(b);
      return el('li', null, [b, el('span', { cls: 'muted tiny', id: note, text: d.note || '' })]);
    }));
    return el('section', { cls: 'drafts-card', 'aria-labelledby': id }, [
      el('h3', { id: id, cls: 'app-verify-h', text: c.title || '' }),
      el('p', { cls: 'muted', text: c.line || '' }),
      el('p', { cls: 'drafts-place', text: c.place || '' }), list, said]);
  }

  /* On the calm page (CLEAN1, .clean-talk) the next choices stand under the answer, and the card comes after the page has
     scrolled to them: in the chat's own box, or in the window where the audit, the Clean up view or "My data is not in
     Fabric yet" makes the page scroll (LEFT1). It waits for the scroll to end and keeps the choices in view, so the card
     never pushes them out of sight; a person who has scrolled up stays where they are. */
  function place(bub, node) {
    var talk = document.querySelector('.clean-talk'), next = document.getElementById('app-input');
    if (!talk) { bub.appendChild(node); return; }
    var last = '', tries = 0;
    (function settle() {
      var now = talk.scrollTop + ' ' + window.scrollY;
      if (now !== last && tries++ < 20) { last = now; setTimeout(settle, 100); return; }
      var atEnd = talk.scrollHeight - talk.clientHeight - talk.scrollTop < 4;
      var was = next && next.getBoundingClientRect();
      var seen = !!was && was.height > 0 && was.top < window.innerHeight && was.bottom > 0;
      bub.appendChild(node);
      if (atEnd) talk.scrollTop = talk.scrollHeight;
      if (!seen) return;
      var is = next.getBoundingClientRect(), pad = parseFloat(window.getComputedStyle(document.documentElement).scrollPaddingTop) || 16;
      var by = Math.min(is.bottom - window.innerHeight, is.top - pad);          // their end, but never past their beginning
      if (by > 0) window.scrollBy({ top: by, behavior: 'instant' });
    })();
  }

  function ask(li) {
    li.setAttribute('data-drafts', 'asked');
    post({ action: 'card' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (v) {
      var bub = li.querySelector('.app-bub');
      if (!v || !v.card || !li.isConnected || !bub) return;
      place(bub, card(v.card));
      li.setAttribute('data-drafts', 'shown');
    }).catch(function () { /* the card is extra: without it the chat is as before */ });
  }

  new MutationObserver(function (changes) {
    if (sample()) return;
    changes.forEach(function (ch) {
      Array.prototype.forEach.call(ch.addedNodes, function (li) { if (isDryRun(li)) ask(li); });
    });
  }).observe(log, { childList: true });
})();
