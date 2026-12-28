/* CLEAN1 (28 December 2026, experimental): what the calm /app page (KRUSGRAPH_APP_CLEAN, guided_clean.py, clean.css) needs
   beyond a stylesheet. It runs after app.js, app_say.js, agent.js and studio.js and only arranges what they draw: it
   sends no request, takes no step and changes no word.
   - The account menu is a <details>: it opens and closes without this file; here Escape and a click elsewhere close it.
   - "Hide map" gives the chat the whole width; the choice is kept for the browser's session.
   - The map's stages stand under the drawing as one row; one is open at a time.
   - The next choices stand right under the latest answer, the primary one first, and are scrolled to after each answer.
     They are the chat's own buttons (#app-input), so there is one set of them and an old answer has none.
   - A decision card that a newer card replaced is not shown twice, nor is a mascot's opening line it said before, nor a
     question with the words of a disclosure right above it. */
(function () {
  'use strict';
  var talk = document.getElementById('clean-talk');
  var log = document.getElementById('app-log');
  var input = document.getElementById('app-input');
  var chat = document.querySelector('.app-chat');
  if (!talk || !log || !input || !chat) return;
  var wrap = chat.parentNode;
  function all(root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }
  function calm() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }

  // ---- the account menu
  var menu = document.getElementById('clean-menu');
  if (menu) {
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || !menu.open) return;
      var inside = menu.contains(document.activeElement);
      menu.open = false;
      if (inside) menu.querySelector('summary').focus();
    });
    document.addEventListener('click', function (e) { if (menu.open && !menu.contains(e.target)) menu.open = false; });
    menu.addEventListener('focusout', function (e) { if (menu.open && e.relatedTarget && !menu.contains(e.relatedTarget)) menu.open = false; });
  }

  // ---- the thin row over the chat: the two tabs of the agent pane (when it is on) and the map's button
  var map = document.getElementById('studio');
  if (map) {
    var KEY = 'krusgraph.app.map';
    var row = document.createElement('div');
    row.className = 'clean-row';
    var tabs = chat.querySelector('.agent-tabs');
    chat.insertBefore(row, talk);
    if (tabs) row.appendChild(tabs);
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'clean-map';
    b.setAttribute('aria-controls', 'studio');
    row.appendChild(b);
    var show = function (on) {
      wrap.classList.toggle('clean-nomap', !on);
      b.textContent = on ? 'Hide map' : 'Show map';
      b.setAttribute('aria-expanded', on ? 'true' : 'false');
    };
    var kept = null;
    try { kept = window.sessionStorage.getItem(KEY); } catch (e) { /* no storage: the map is shown */ }
    show(kept !== 'hidden');
    b.addEventListener('click', function () {
      var on = wrap.classList.contains('clean-nomap');
      show(on);
      try { window.sessionStorage.setItem(KEY, on ? 'shown' : 'hidden'); } catch (e) { /* the choice lasts for this page only */ }
    });

    var stages = map.querySelector('.studio-stages'), counted = map.querySelector('.studio-counted');
    if (stages && counted) map.insertBefore(stages, counted);
    if (stages) stages.addEventListener('click', function (e) {
      var node = e.target.closest ? e.target.closest('.studio-node') : null;
      if (!node || node.getAttribute('aria-expanded') !== 'true') return;      // studio.js has opened it already
      all(stages, '.studio-node[aria-expanded="true"]').forEach(function (x) { if (x !== node) x.click(); });
    });
  }

  // a stage's line ("7 tables read") is in its button; the slim row has no room for it, so the opened part says it first
  if (map && stages && window.MutationObserver) {
    var lines = function () {
      all(stages, '.studio-stage').forEach(function (li) {
        var line = li.querySelector('.studio-line');
        if (!line || li.querySelector('.clean-line')) return;
        var p = document.createElement('p');
        p.className = 'clean-line';
        p.textContent = line.textContent;
        li.insertBefore(p, li.querySelector('.studio-h3').nextSibling);
      });
    };
    new MutationObserver(lines).observe(stages, { childList: true });
    lines();
  }

  // ---- the conversation
  // the primary choice first: what stands before it moves behind it, so a focused button keeps the focus
  function lead() {
    all(input, '.app-chips').forEach(function (set) {
      var first = set.querySelector('.app-chip.primary');
      if (!first) return;
      var after = first.nextSibling;
      all(set, '.app-chip').some(function (c) {
        if (c === first) return true;
        set.insertBefore(c, after);
        return false;
      });
    });
  }
  function once() {
    var lis = Array.prototype.filter.call(log.children, function (li) { return li.classList.contains('app-msg'); });
    var li = lis[lis.length - 1];
    if (!li) return;
    lis.forEach(function (x) {                               // one answer can be two bubbles, so each is read
      var said = all(x, '.app-bub details > summary').map(function (d) { return d.textContent.trim(); });
      all(x, '.app-ask-q').forEach(function (q) { if (said.indexOf(q.textContent.trim()) >= 0) q.hidden = true; });
    });
    var whats = all(li, '.app-dec').map(function (d) { return d.getAttribute('data-what'); });
    lis.slice(0, -1).forEach(function (old) {
      if (!whats.length) return;
      all(old, '.app-dec.superseded').forEach(function (d) { if (whats.indexOf(d.getAttribute('data-what')) >= 0) d.hidden = true; });
      var ask = old.querySelector('.app-ask');               // its questions open the card that is not shown any more
      if (ask && old.querySelector('.app-dec') && !old.querySelector('.app-dec:not([hidden])')) ask.hidden = true;
    });
    var who = li.querySelector('.app-who'), p = who && who.nextElementSibling;
    if (!p || p.tagName !== 'P' || p.className || !p.nextElementSibling || !p.nextElementSibling.classList.contains('app-line')) return;
    if (lis.slice(0, -1).some(function (old) {
      var w = old.querySelector('.app-who'), q = w && w.nextElementSibling;
      return !!q && w.textContent === who.textContent && q.textContent === p.textContent;
    })) p.hidden = true;
  }
  var frame = 0;
  function follow() {
    frame = 0;
    if (input.hidden || input.getAttribute('aria-busy') === 'true' || !input.firstChild) return;
    var box = talk.scrollHeight > talk.clientHeight + 1 ? talk : null;
    if (!box) {                                              // nothing to scroll here, or the page scrolls instead of the chat
      if (log.children.length < 2 || document.documentElement.scrollHeight <= window.innerHeight + 1) return;
      var goal = log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts') || input;
      goal.scrollIntoView({ block: goal.getBoundingClientRect().height > window.innerHeight ? 'start' : 'nearest', behavior: calm() ? 'auto' : 'smooth' });
      return;
    }
    var to = box.scrollHeight - box.clientHeight;
    var opts = log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts');      // a card that waits comes first:
    var card = opts && opts.closest('.app-dec');                                            // its question with its answers
    if (card) {
      var from = card.getBoundingClientRect().height + 40 < box.clientHeight ? card : opts;
      to = Math.min(to, from.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - 24);
    }
    box.scrollTo({ top: Math.max(0, to), behavior: calm() ? 'auto' : 'smooth' });
  }
  function changed() {
    lead();
    once();
    var sofar = document.getElementById('app-sofar');
    if (sofar && sofar.previousElementSibling !== input) talk.insertBefore(sofar, input.nextSibling);
    if (!frame) frame = window.requestAnimationFrame(follow);
  }
  if (window.MutationObserver) {
    new MutationObserver(changed).observe(log, { childList: true });
    new MutationObserver(changed).observe(input, { childList: true, attributes: true, attributeFilter: ['aria-busy'] });
  }
  changed();
})();
