// APFIX2 (4): "Your choices so far" after another schema and back, in Chromium (tests/test_apfix2_sofar_browser.py runs
// the hosted app of tests/test_appol1_app_browser.py). Walked: demo, Next: Check, Next: Decide, Accept with quarantine
// (Decisions: 1 recorded), Change the schema (the chat asks for one again), then dbo again. Read: the rows of
// "Your choices so far" at each of those points. With axe-core (the pinned copy) after the finite animations.
//
// Usage: node apfix2_sofar_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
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
  const out = { errors: [], rows: {}, axe: {}, overflow: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 60000 });
  const rows = () => page.evaluate(() => {
    const d = document.getElementById('app-sofar');
    if (!d || d.hidden) return [];
    return Array.from(d.querySelectorAll('.app-sofar-l > li')).map((li) => [li.querySelector('.app-sofar-k').textContent, li.querySelector('.app-sofar-v').textContent]);
  });
  const schemas = () => page.locator('#app-input .app-chip:not([disabled]) span:first-child').allInnerTexts();   // a schema with tables
  async function audit(where) {
    await page.evaluate(() => Promise.race([
      Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => null))),
      new Promise((r) => setTimeout(r, 3000))]));
    await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await page.screenshot({ path: shot + '-' + where + '.png' });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 30000 });
    await chip('Next: Decide').click({ timeout: 60000 });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 60000 });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 60000 });
    await idle();
    out.rows.decided = await rows();

    // Change the schema: the chat asks for a schema again (no schema chosen, so no Decisions row), then dbo again
    await page.locator('#app-sofar > summary').click();
    await page.locator('#app-sofar').getByRole('button', { name: 'Change the schema', exact: true }).click();
    await idle();
    await page.waitForTimeout(300);
    out.schemas = await schemas();
    out.rows.other = await rows();
    await named('dbo').click();
    await idle();
    await page.waitForTimeout(300);
    out.rows.back = await rows();
    await audit('back');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
