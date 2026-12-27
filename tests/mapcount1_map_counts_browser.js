// MAPCOUNT1: the map beside the chat at 1280 px counts the sample shop's links as the chat does (tests/
// test_mapcount1_map_counts.py runs the hosted app on localhost with KRUSGRAPH_STUDIO_VIEW and KRUSGRAPH_STUDIO_SPLIT
// on). Walked: "Try the sample" (Check), Next: Decide, Accept. At each stop: the chat's text so far, the Plan stage's
// line, "What was counted"'s brief, the drawn map's caption and legend, and the whole map's text.
//
// Usage: node mapcount1_map_counts_browser.js <origin> <width> <height> <scheme>
// Prints JSON {errors, split, stops: {where: {chat, plan, brief, caption, legend, map}}}.
const { chromium } = require('playwright');
const [origin, width, height, scheme] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], stops: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const waitLine = (re) => page.waitForFunction((src) => {
    const li = document.querySelector('#studio li.studio-stage[data-stage="plan"] .studio-line');
    return !!li && new RegExp(src).test(li.textContent);
  }, re, { timeout: 20000 });
  const waitStage = (id, status) => page.waitForFunction(([i, s]) => {
    const li = document.querySelector('#studio li.studio-stage[data-stage="' + i + '"]');
    return !!li && li.classList.contains('st-' + s);
  }, [id, status], { timeout: 20000 });
  const read = async (where) => {
    await page.waitForTimeout(500);
    out.stops[where] = await page.evaluate(() => {
      const f = document.querySelector('#studio figure.studio-graph');
      const log = document.getElementById('app-log');
      return {
        chat: log ? log.innerText : '',                 // the whole chat so far: its last entry can be a closing line
        plan: (document.querySelector('#studio li.studio-stage[data-stage="plan"] .studio-line') || {}).textContent || '',
        brief: (document.querySelector('#studio .studio-counted-brief') || {}).textContent || '',
        caption: f ? (f.querySelector('figcaption') || {}).textContent || '' : '',
        legend: f ? [...f.querySelectorAll('.studio-graph-legend li')].map((l) => l.textContent) : [],
        map: (document.getElementById('studio') || {}).innerText || '',
      };
    });
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('Try the sample').waitFor({ timeout: 20000 });
    out.split = await page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
    await named('Try the sample').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await waitStage('plan', 'checked');
    await read('check');

    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(900);
    await read('decide');

    await page.locator('.app-dec-opts .app-chip', { hasText: /^Accept/ }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await waitStage('decisions', 'checked');
    await waitLine('accepted by you');
    await read('accepted');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
