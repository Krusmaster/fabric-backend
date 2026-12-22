/* APLLM2 (22 December 2026, experimental): "Continue in your assistant" in /app (guided_handoff.py), loaded only while
   KRUSGRAPH_APP_HANDOFF is on. It watches the chat log (#app-log) for the check's bubble (its counted tiles) and for the
   dry run's bubble (its list of items) on your own Fabric, asks POST /app/api/handoff for the card once per bubble and
   draws it at the end of that bubble. Every word, the prompt and each link are the server's, drawn with textContent and
   plain attributes, never as HTML. It changes no step of the chat, moves no focus, calls no model and sends nothing but
   {after} to this site's own address; the prompt goes to the clipboard only when the person taps Copy or Open Claude. */
(function () {
  'use strict';
  var root = document.getElementById('handoff-root');
  var log = document.getElementById('app-log');
  if (!root || !log || !window.fetch) return;
  var API = root.getAttribute('data-api') || '/app/api/handoff';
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

  function kindOf(li) {
    if (!li || li.nodeType !== 1 || !li.classList.contains('app-msg') || li.getAttribute('data-handoff')) return null;
    if (li.classList.contains('thinker') && li.querySelector('.check-kpis')) return 'check';
    if (li.classList.contains('builder') && li.querySelector('ul.app-items[aria-label="What the dry run would write"]')) return 'dry_run';
    return null;
  }

  function copy(text, said, done) {
    function select(pre) {
      try {
        var r = document.createRange();
        r.selectNodeContents(pre);
        var s = window.getSelection();
        s.removeAllRanges();
        s.addRange(r);
      } catch (e) { /* nothing to select */ }
      said.textContent = 'This browser did not allow copying: the prompt is selected, so copy it with the keyboard.';
    }
    return function (pre) {
      if (!navigator.clipboard || !navigator.clipboard.writeText) { select(pre); return; }
      navigator.clipboard.writeText(text).then(function () { said.textContent = done; }, function () { select(pre); });
    };
  }

  function card(c) {
    var id = 'handoff-h-' + (++n);
    var sec = el('section', { cls: 'handoff-card', 'aria-labelledby': id }, [
      el('h3', { id: id, cls: 'app-verify-h', text: c.title || '' }),
      el('p', { cls: 'muted', text: c.line || '' }),
      el('p', { cls: 'handoff-follows', text: c.follows || '' })]);
    var said = el('p', { cls: 'muted tiny handoff-said', role: 'status', 'aria-live': 'polite' });
    var pre = null;
    var put = null;
    if (c.prompt) {
      pre = el('pre', { cls: 'app-def handoff-prompt', tabindex: '0', 'aria-label': 'The prompt for your assistant', text: c.prompt });
      put = copy(c.prompt, said, 'Copied the prompt.');
      var b = el('button', { type: 'button', cls: 'app-chip handoff-copy', text: 'Copy the prompt' });
      b.addEventListener('click', function () { put(pre); });
      sec.appendChild(pre);
      sec.appendChild(el('div', { cls: 'app-copy-row' }, [b]));
    } else if (c.why) {
      sec.appendChild(el('p', { cls: 'handoff-why', text: c.why }));
    }
    var list = (c.clients || []).filter(function (x) { return x && /^(https:\/\/claude\.ai\/|vscode:)/.test(x.href || ''); });
    if (list.length) {
      sec.appendChild(el('ul', { cls: 'handoff-clients', 'aria-label': 'Your assistant' }, list.map(function (x) {
        var a = el('a', { cls: 'app-chip handoff-go', href: x.href, 'data-client': x.name, text: x.label });
        if (/^https:/.test(x.href)) { a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer'); }
        if (x.copies && put) {
          var copied = copy(c.prompt, said, 'Copied the prompt: paste it in the new chat.');
          a.addEventListener('click', function () { copied(pre); });
        }
        return el('li', null, [a, el('span', { cls: 'muted tiny', text: x.note || '' })]);
      })));
    }
    sec.appendChild(said);
    if (c.connect && /^\/start#/.test(c.connect.href || '')) {
      sec.appendChild(el('p', { cls: 'muted tiny' }, [el('a', { href: c.connect.href, text: c.connect.label }), ' ' + (c.connect.words || '')]));
    }
    return sec;
  }

  function ask(li, after) {
    li.setAttribute('data-handoff', 'asked');
    fetch(API, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ after: after }) })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (v) {
        if (!v || !v.card || !li.isConnected) return;
        var bub = li.querySelector('.app-bub');
        if (!bub) return;
        bub.appendChild(card(v.card));
        li.setAttribute('data-handoff', 'shown');
      })
      .catch(function () { /* the card is extra: without it the chat is as before */ });
  }

  new MutationObserver(function (changes) {
    if (sample()) return;
    changes.forEach(function (ch) {
      Array.prototype.forEach.call(ch.addedNodes, function (li) {
        var k = kindOf(li);
        if (k) ask(li, k);
      });
    });
  }).observe(log, { childList: true });
  window.KrusgraphHandoff = { card: card };
})();
