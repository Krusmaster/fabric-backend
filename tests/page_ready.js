// FX2: open a page of the site and wait until it is ready, without waiting for a quiet network.
//
// The browser tests opened pages with goto(url, { waitUntil: 'networkidle' }): no request for 500 ms. On CI's runners,
// with four xdist workers each running a server and a Chromium, that sometimes took more than 30 s (n224's flow on
// PR #238's head, g1's legal pages under -n 4) although every page was drawn long before: the home page's film keeps
// fetching while it plays, and /check's engine (14 MB) is fetched ahead once the page is still. A quiet network is
// neither needed nor a sign that a page is drawn. What the tests need is deterministic:
//   - the load event: the HTML, the stylesheets, the scripts (deferred ones ran) and the images are in;
//   - document.fonts.ready: the self-hosted fonts are in, so sizes and overflow are measured with them;
//   - html[data-ready] on a page that runs site.js: site.js set it when its start-up work was done, including the
//     /demo/plan.json its graphs are drawn from (fabric_backend/static/site.js, "FX2").
// Requests to any host other than the test server's are aborted, so nothing outside can hold a test up; they still
// fire the page's 'request' event first, so tests/g1_site_browser.js still sees and reports each one.
//
// Usage: const { open } = require('./page_ready'); await open(page, base + '/');  (also for a reload: reload(page))

const TIMEOUT = 30000;

async function onlyLocal(page) {
  if (page.__fx2Routed) return;
  page.__fx2Routed = true;
  await page.route((url) => /^https?:$/.test(url.protocol) && !['127.0.0.1', 'localhost'].includes(url.hostname),
                   (route) => route.abort('blockedbyclient'));
}

async function ready(page, url) {
  try {
    await page.waitForLoadState('load', { timeout: TIMEOUT });
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await page.waitForFunction(() => !document.querySelector('script[src*="/static/site.js"]') ||
                                     document.documentElement.dataset.ready === '1', null, { timeout: TIMEOUT });
  } catch (e) {
    throw new Error(`page not ready: ${url || page.url()}: ${e.message}`);
  }
}

async function open(page, url) {
  await onlyLocal(page);
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: TIMEOUT });
  await ready(page, url);
}

async function reload(page) {
  await onlyLocal(page);
  await page.reload({ waitUntil: 'domcontentloaded', timeout: TIMEOUT });
  await ready(page);
}

module.exports = { open, reload, ready };
