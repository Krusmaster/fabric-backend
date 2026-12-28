/* APPAR1: a box under /app's buttons for a person who would rather type a choice than tap it. It matches the typed
   text to the buttons shown now, by fixed rules, and presses the one it matches; it sends nothing itself and adds no
   reply. The rules: the same label (case, accents, spaces and a trailing "..." do not count), else the one label that
   starts with the text. Several labels that start with it, or none: a line under the box names the buttons, and
   nothing is pressed. No model reads the text: the path follows its buttons, and a button that writes still opens its
   confirm dialog. The box is hidden while there is no button, while the chat is busy, where the chat already has its
   own box for a typed name, and while the agent pane hides the chat's buttons. Text is set with textContent only.
   CLEAN1: with data-composer on the form (KRUSGRAPH_APP_CLEAN) this is the chat's one box: it stays while the chat is
   busy, and where the chat has its own box for a typed name (.app-type, not drawn then) a text that matches no button
   is sent through that box, so the server matches it against every name as before. */
(function () {
  'use strict';
  var input = document.getElementById('app-input');
  var form = document.getElementById('app-say');
  if (!input || !form) return;
  var box = form.querySelector('input');
  var note = form.querySelector('.app-say-note');
  var refocus = false;
  var one = form.hasAttribute('data-composer');            // CLEAN1
  var words = form.querySelector('label');

  function fold(t) {
    var s = String(t || '').toLowerCase();
    if (s.normalize) s = s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
    return s.replace(/\u2026|\.\.\./g, '').replace(/\s+/g, ' ').replace(/[\s.!?:]+$/, '').trim();
  }
  function label(b) {
    var span = b.querySelector('span');
    return (span ? span.textContent : b.textContent || '').trim();
  }
  // the buttons under the log, and the answers of the decision cards in the newest bubble (Decide)
  function buttons() {
    var log = document.getElementById('app-log');
    var last = log && log.lastElementChild;
    var cards = last ? Array.prototype.slice.call(last.querySelectorAll('.app-dec-opts button.app-chip')) : [];
    return cards.concat(Array.prototype.slice.call(input.querySelectorAll('.app-chips button.app-chip')))
      .filter(function (b) { return !b.disabled; });
  }
  function names(list) {
    var seen = {};
    return list.map(label).filter(function (l) { if (seen[l]) return false; seen[l] = 1; return true; })
      .map(function (l) { return '\u201c' + l + '\u201d'; }).join(', ');
  }

  // which button a typed text means: {hit} or {many} or {none}
  function match(text, list) {
    var t = fold(text);
    if (!t) return { none: true };
    var same = list.filter(function (b) { return fold(label(b)) === t; });
    if (same.length === 1) return { hit: same[0] };
    var starts = list.filter(function (b) { return fold(label(b)).indexOf(t) === 0; });
    if (same.length > 1 || starts.length > 1) return { many: same.length > 1 ? same : starts };
    if (starts.length === 1) return { hit: starts[0] };
    return { none: true };
  }

  function sync() {
    var busy = input.getAttribute('aria-busy') === 'true';
    var list = buttons();
    form.hidden = !!input.hidden || (!one && (!list.length || !!input.querySelector('.app-type')));
    if (one) {
      var own = input.querySelector('.app-type label');
      box.placeholder = words.textContent = own ? own.textContent : 'Or type a choice';
    }
    box.disabled = busy;
    form.querySelector('button').disabled = busy;
    if (!busy && refocus && !form.hidden && !document.querySelector('dialog[open]')) {
      refocus = false;
      box.focus({ preventScroll: true });
    }
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (input.getAttribute('aria-busy') === 'true') return;
    var text = box.value.trim();
    if (!text) return;
    var list = buttons();
    var m = match(text, list);
    if (m.hit) {
      note.textContent = '';
      box.value = '';
      refocus = true;
      m.hit.click();
      return;
    }
    var typed = one ? input.querySelector('.app-type input') : null;
    if (typed) {
      typed.value = text;
      note.textContent = '';
      box.value = '';
      refocus = true;
      input.querySelector('.app-type button').click();
      return;
    }
    note.textContent = m.many
      ? 'Several buttons start with \u201c' + text + '\u201d: ' + names(m.many) + '. Type more of the one you mean.'
      : 'No button here is called \u201c' + text + '\u201d. This path follows its buttons: ' + names(list) + '.';
  });

  if (window.MutationObserver) {
    new MutationObserver(sync).observe(input, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-busy', 'hidden', 'disabled'] });
  }
  sync();
  window.KrusgraphSay = { match: function (text) { var m = match(text, buttons()); return m.hit ? label(m.hit) : m.many ? 'many' : null; }, fold: fold };
})();
