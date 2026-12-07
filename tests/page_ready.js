// CL1: open a page of the site in a browser test and wait until it is ready, not until the network is quiet.
//
// The browser tests opened pages with goto(url) until 'networkidle': no request in flight for 500 ms. On the
// home page that depends on how fast the film under the headline arrives, not on the page. When the 2.3 MB film does
// not come in at once, Chromium's media loader suspends its request half way (the video's networkState is IDLE, the
// request stays open), and Playwright counts that request as in flight for as long as the page lives; site.js then
// takes the film as settled and, six seconds later, fetches /check's engine ahead (14 MB). networkidle never comes and
// goto fails after 30 s, although the page was drawn within seconds. Reproduced on a line throttled to 1 Mbit/s (the
// page's load event at 3.5 s, the film's request still open at 30 s); on CI it hit the home page under
// `pytest -n auto`, in n217/n224, g1, connect_menu, n177, n161 and test_browser (21 November to 1 December 2026).
//
// What the tests need is a state of the page, and each part of it is an event:
//   - the load event: the HTML, the stylesheets, the scripts (deferred ones have run) and the images are in;
//   - document.fonts.ready: the self-hosted fonts are in, so sizes and overflow are measured with them;
//   - html[data-ready] on a page that runs site.js: site.js sets it once its start-up is done, the /demo/plan.json its
//     graphs are drawn from included, and a chat restored from the previous page (fabric_backend/static/site.js, "CL1");
//   - optionally the element the test reads.
// Playwright's own 30 s limit is kept. tests/fx1_home_idle_browser.js still waits for networkidle: measuring when the
// home page goes quiet is what that test is for.
//
// Usage: const { open, reload } = require('./page_ready');
//        await open(page, base + '/');  await open(page, base + '/start', { selector: '.connect-start summary' });
//        await reload(page);

async function ready(page, { selector } = {}, where = '') {
  try {
    await page.waitForLoadState('load');
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await page.waitForFunction(() => !document.querySelector('script[src*="/static/site.js"]') ||
                                     document.documentElement.dataset.ready === '1');
    if (selector) await page.waitForSelector(selector, { state: 'attached' });
  } catch (e) {
    throw new Error(`page not ready: ${where || page.url()}: ${e.message}`);
  }
}

async function open(page, url, opts = {}) {
  await page.goto(url, { waitUntil: 'load' });
  await ready(page, opts, url);
}

async function reload(page, opts = {}) {
  await page.reload({ waitUntil: 'load' });
  await ready(page, opts);
}

module.exports = { open, reload, ready };
