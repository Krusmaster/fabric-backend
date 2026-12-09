/* OB1: the copy buttons of the Marketplace getting-started guide (fabric_backend/marketplace.py, guide_html). The page
   allows scripts from this site only. Each button copies the read-only field its data-copy names to the clipboard; it
   sends nothing. Without this script the buttons stay hidden and the fields can be selected and copied by hand. */
(function () {
  document.querySelectorAll('button[data-copy]').forEach(function (b) {
    var field = document.getElementById(b.getAttribute('data-copy'));
    var status = b.closest('.guide-copy') && b.closest('.guide-copy').querySelector('.guide-copied');
    if (!field) return;
    b.hidden = false;
    var say = function (text) { if (status) { status.textContent = text; setTimeout(function () { status.textContent = ''; }, 4000); } };
    b.addEventListener('click', function () {
      var text = field.value;
      var fallback = function () { field.focus(); field.select(); say('Selected: press Ctrl+C (or Cmd+C) to copy.'); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { say('Copied.'); }, fallback);
      } else {
        fallback();
      }
    });
  });
})();
