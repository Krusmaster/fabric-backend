// APFIX2 (3): /app's chips, in Chromium (tests/test_apfix2_chips_browser.py runs the hosted app as
// tests/test_vl6_split_agent.py does, every switch on). The chat is driven by its own buttons up to the dry run (the
// "Next: ..." chip each time); each chip seen on the way is recorded with its icon. Then the agent pane: the suggested
// questions, how many rows they take and whether each stays inside the pane. With axe-core (the pinned copy) after the
// finite animations, and the page's sideways overflow.
//
// Usage: node apfix2_chips_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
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
  const out = { errors: [], chips: {}, axe: {}, overflow: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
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
  const record = () => page.locator('#app-input .app-chip').evaluateAll((ns) => ns.filter((n) => n.offsetParent && n.querySelector('span')).map((n) => {
    const svg = n.querySelector('svg.app-icon');
    return [n.querySelector('span').textContent, svg ? svg.getAttribute('data-icon') : null, !!(svg && n.firstElementChild === svg && svg.getAttribute('aria-hidden') === 'true')];
  }));

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    for (let i = 0; i < 12; i++) {
      await page.locator('#app-input .app-chip').first().waitFor({ timeout: 20000 });
      await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 30000 });
      for (const [label, icon, first] of await record()) if (!(label in out.chips)) out.chips[label] = { icon, first };
      const labels = await page.locator('#app-input .app-chip').allInnerTexts();
      if (labels.some((l) => /^create/i.test(l))) break;
      const next = labels.findIndex((l) => /^Next: /.test(l));
      await page.locator('#app-input .app-chip').nth(next >= 0 ? next : 0).click();
      await page.waitForTimeout(500);
    }
    await page.locator('#app-input .app-chip', { hasText: /^create/i }).first().waitFor({ timeout: 30000 });
    await audit('dry-run');

    await page.locator('.studio-tab:visible, .agent-tab:visible').filter({ hasText: /^Ask the data agent$/ }).first().click();
    await page.locator('.agent-chip').first().waitFor({ state: 'visible', timeout: 15000 });
    await page.locator('.agent-suggest').scrollIntoViewIfNeeded();
    out.suggest = await page.evaluate(() => {
      const pane = document.querySelector('.agent-pane').getBoundingClientRect();
      const box = document.querySelector('.agent-chips').getBoundingClientRect();
      const cs = [...document.querySelectorAll('.agent-chip')].map((b) => {
        const r = b.getBoundingClientRect();
        return { text: b.textContent, top: Math.round(r.top), left: Math.round(r.left), right: Math.round(r.right), height: Math.round(r.height), width: Math.round(r.width) };
      });
      return { chips: cs, rows: new Set(cs.map((c) => c.top)).size, column: Math.round(box.width),
               inside: cs.every((c) => c.left >= pane.left - 1 && c.right <= pane.right + 1), minHeight: Math.min(...cs.map((c) => c.height)) };
    });
    await audit('suggest');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
