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

  /* On the calm page (CLEAN1, .clean-talk) the next choices stand under the answer, and the page glides to them: the
     chat's own box, or the window where the audit, the Clean up view or "My data is not in Fabric yet" makes the page
     scroll (LEFT1). The card comes after that and grows the answer above them, so the choices are put in view again,
     unless the person has gone elsewhere. A glide has no sure sign of being over: on a busy phone it stands still
     between two frames, and a glide that goes on ends where the choices were. So what decides is what the person did
     since the answer came, not where the page is just then (LEFT1b): turned a wheel, moved a finger or pressed a key, or
     went back up after the page had reached the choices. */
  function follow(li) {
    var talk = document.querySelector('.clean-talk'), next = document.getElementById('app-input');
    if (!talk || !next) return { place: function (bub, node, done) { bub.appendChild(node); done(); }, end: function () {} };
    var HANDS = ['wheel', 'touchmove', 'keydown'], quiet = { capture: true, passive: true };
    var reached = false, away = false, touched = false, y = window.scrollY, t = talk.scrollTop;
    function boxed() { return talk.scrollHeight > talk.clientHeight + 1; }
    function seen() {
      var r = next.getBoundingClientRect(), b = boxed() ? talk.getBoundingClientRect() : null;
      return r.height > 0 && r.top < (b ? Math.min(b.bottom, window.innerHeight) : window.innerHeight) && r.bottom > (b ? Math.max(b.top, 0) : 0);
    }
    function hands() { away = touched = true; }
    function moved() {
      var up = window.scrollY < y - 1 || talk.scrollTop < t - 1;
      y = window.scrollY;
      t = talk.scrollTop;
      if (seen()) { reached = true; away = false; } else if (up && reached) away = true;
    }
    function end() {
      HANDS.forEach(function (k) { window.removeEventListener(k, hands, quiet); });
      document.removeEventListener('scroll', moved, quiet);
    }
    HANDS.forEach(function (k) { window.addEventListener(k, hands, quiet); });
    document.addEventListener('scroll', moved, quiet);         // captured, so the chat's own box is heard too
    return { end: end, place: function (bub, node, done) {
      var last = '', tries = 0;
      (function settle() {                                     // the card waits, at most 2 s, for the glide to reach the choices
        var now = talk.scrollTop + ' ' + window.scrollY;
        if ((now !== last || !(seen() || away)) && tries++ < 20) { last = now; setTimeout(settle, 100); return; }
        moved();
        var go = seen() || (!away && li === log.lastElementChild);
        bub.appendChild(node);
        if (!go) { end(); done(); return; }
        if (boxed()) talk.scrollTo({ top: talk.scrollHeight, behavior: 'instant' });
        var is = next.getBoundingClientRect(), pad = parseFloat(window.getComputedStyle(document.documentElement).scrollPaddingTop) || 16;
        var by = Math.min(is.bottom - window.innerHeight, is.top - pad);          // their end, but never past their beginning
        if (is.height > 0 && by > 0) window.scrollBy({ top: by, behavior: 'instant' });
        touched = false;
        var stood = next.getBoundingClientRect().bottom;
        function over() {                                      // the last step of a glide that was stopped can land on top of this
          clearTimeout(late);
          document.removeEventListener('scrollend', over);
          end();
          var past = stood - next.getBoundingClientRect().bottom;
          if (!touched && past > 1) window.scrollBy({ top: -past, behavior: 'instant' });
          done();
        }
        var late = setTimeout(over, 1000);
        document.addEventListener('scrollend', over);
      })();
    } };
  }

  function ask(li) {
    li.setAttribute('data-drafts', 'asked');
    var way = follow(li);
    post({ action: 'card' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (v) {
      var bub = li.querySelector('.app-bub');
      if (!v || !v.card || !li.isConnected || !bub) { way.end(); return; }
      way.place(bub, card(v.card), function () { li.setAttribute('data-drafts', 'shown'); });      // drawn, and the page is where it stays
    }).catch(function () { way.end(); /* the card is extra: without it the chat is as before */ });
  }

  new MutationObserver(function (changes) {
    if (sample()) return;
    changes.forEach(function (ch) {
      Array.prototype.forEach.call(ch.addedNodes, function (li) { if (isDryRun(li)) ask(li); });
    });
  }).observe(log, { childList: true });
})();
