// FX1: the home page goes quiet on a slow line. Run by tests/test_fx1_home_idle.py.
// Usage: node tests/fx1_home_idle_browser.js <base url> [chromium path]
// The line is throttled to 2 Mbit/s (Chrome DevTools Protocol, Network.emulateNetworkConditions): the film under the
// headline then takes about ten seconds, longer than the six still seconds before the start page fetches /check's
// engine ahead. Before FX1 the engine (14 MB) started while the film was still coming in and goto('/', networkidle)
// timed out after 30 s. Prints one JSON object with what happened when.
const { chromium } = require('playwright');
const [base, exe] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  const bps = 2000 * 1024 / 8;
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 40, downloadThroughput: bps, uploadThroughput: bps });
  const t0 = Date.now(), at = () => (Date.now() - t0) / 1000;
  const inflight = new Map(), out = { errors: [], engine_started: [], film_done: null };
  const engine = (u) => /\/static\/pyodide\/|\/check\/engine\.zip/.test(u);
  const film = (u) => /\/static\/media\/krusgraph-overview-web(-4x5)?\.mp4/.test(u);
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('request', (r) => { inflight.set(r, at()); if (engine(r.url())) out.engine_started.push(at()); });
  page.on('requestfinished', (r) => { inflight.delete(r); if (film(r.url())) out.film_done = at(); });
  page.on('requestfailed', (r) => { inflight.delete(r); });
  try {
    await page.goto(base + '/', { waitUntil: 'networkidle', timeout: 30000 });
    out.idle = at();
  } catch (e) {
    out.idle = null;
    out.in_flight = [...inflight].map(([r, t]) => `${r.url().replace(base, '')} since ${t.toFixed(1)}s`);
  }
  // the page left still for long enough on a line that says 4g still fetches the engine ahead, once the film is in
  out.connection = await page.evaluate(() => navigator.connection ? { type: navigator.connection.effectiveType, save: navigator.connection.saveData } : null);
  for (let i = 0; i < 200 && !out.engine_started.length; i++) await page.waitForTimeout(100);
  console.log(JSON.stringify(out));
  await browser.close();
})();
