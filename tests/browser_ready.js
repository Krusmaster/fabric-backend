// n244: open a page in a browser test without waiting for the network to go quiet.
// goto(..., { waitUntil: 'networkidle' }) waits for 500 ms with no request in flight. The home page's film downloads
// itself and /check's engine is fetched ahead once the page is still (site.js, FX1), so how soon the page goes quiet
// depends on the machine's load: under `pytest -n 4` on CI it sometimes never did within 30 s (n224_chat_flow_browser.js
// on PR #238, g1_site_browser.js). What these tests need is deterministic: the document parsed, its scripts, styles and
// images loaded (the load event, which a film or a fetch started by a script does not hold back), the fonts in, a
// selector present and one frame painted. A request to any host other than the test server is aborted, so nothing
// outside can keep a test waiting; a page's 'request' listener still sees it (g1 reports it as third-party).
// Usage: const { open } = require('./browser_ready'); await open(page, url, { selector: 'main' });
const routed = new WeakSet();
async function hermetic(target, base) {
  if (routed.has(target)) return;
  routed.add(target);
  const origin = new URL(base).origin;
  await target.route((u) => u.protocol.startsWith('http') && u.origin !== origin, (r) => r.abort('blockedbyclient'));
}

async function settle(page, selector) {
  await page.waitForLoadState('load');
  if (selector) await page.waitForSelector(selector, { state: 'attached' });
  await page.evaluate(() => Promise.resolve(document.fonts && document.fonts.ready)
    .then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))));
}

async function open(page, url, { selector = 'body' } = {}) {
  await hermetic(page, url);
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  await settle(page, selector);
}

module.exports = { open, settle, hermetic };
