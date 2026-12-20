// APFIX2 (2): the check's map says a holding link's rows, and the split view says the promise about Fabric once, in
// Chromium (tests/test_apfix2_map_browser.py runs the hosted app as tests/test_vl6_split_agent.py does, every switch on).
// Walked: demo, Next: Check; the map's links (each row's Rows cell) and the page's visible text with the map beside the
// chat. With axe-core (the pinned copy) after the finite animations, and the page's sideways overflow.
//
// Usage: node apfix2_map_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    const map = page.locator('#app-log details', { has: page.locator('summary', { hasText: /^The map: / }) }).last();
    await map.locator('summary').click();
    out.links = await map.locator('table').nth(1).locator('tbody tr').evaluateAll((trs) => trs.map((tr) =>
      Array.from(tr.querySelectorAll('td')).map((td) => td.innerText.trim())));
    out.keys = await map.locator('table').nth(0).locator('tbody tr').evaluateAll((trs) => trs.map((tr) =>
      Array.from(tr.querySelectorAll('td')).map((td) => td.innerText.trim())));
    await page.locator('#studio .studio-lede').waitFor({ state: 'attached', timeout: 20000 });
    await page.waitForTimeout(500);
    out.lede = await page.locator('#studio .studio-lede').innerText();
    out.studioShown = await page.locator('#studio').isVisible();
    // what the page says about writing to Fabric, where it can be seen (the head, the map beside the chat)
    out.promises = await page.evaluate(() => (document.body.innerText.match(/Nothing is written to Fabric/g) || []).length);
    await page.evaluate(() => Promise.race([
      Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => null))),
      new Promise((r) => setTimeout(r, 3000))]));
    await page.evaluate(AXE);
    out.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await page.screenshot({ path: shot + '-check.png', fullPage: false });
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
