// APPOL3: the check's and verify's cards in /app, in Chromium (tests/test_appol3_cards_browser.py runs the hosted app
// of tests/test_appol1_app_browser.py). Walked: demo, Next: Check, Next: Decide, Accept with quarantine, Next: Dry
// run, Create ... -> Yes, verify_build's card. Read: the check card's tiles and the lines under them; the verify
// card's tiles (how many rows they take) and each next step (its name, its reason, and whether the reason starts on
// the line under the name); with axe-core (the pinned copy) and the page's sideways overflow at both cards.
//
// Usage: node appol3_cards_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  async function audit(where, target) {
    await page.waitForTimeout(300);
    if (target) await target.scrollIntoViewIfNeeded();
    await settle(page); await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await shoot(page, page, { path: shot + '-' + where + '.png' });
  }
  const tiles = (sel) => page.evaluate((s) => Array.from(document.querySelectorAll(s + ' .check-kpis > li')).map((li) => ({
    value: li.querySelector('.check-kpi-v').innerText, label: li.querySelector('.check-kpi-l').innerText, top: Math.round(li.getBoundingClientRect().top) })), sel);

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    out.check = { tiles: await tiles('.app-msg.thinker:nth-last-child(2)'),
      line: await page.locator('.app-msg.thinker:nth-last-child(2) .app-line').innerText(),
      lines: await page.locator('.app-msg.thinker:nth-last-child(2) .app-bub > ul:not(.check-kpis) > li').allInnerTexts() };
    await audit('check', page.locator('.app-msg.thinker:nth-last-child(2) .check-kpis'));
    await chip('Next: Decide').click();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 30000 });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await chip('Next: Dry run').click();
    await chip('Create these').click({ timeout: 30000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click({ timeout: 5000 });
    await page.locator('.app-msg.verify').waitFor({ timeout: 90000 });
    await chip('Start over').waitFor({ timeout: 15000 });
    out.verify = { tiles: await tiles('.app-msg.verify'),
      steps: await page.evaluate(() => Array.from(document.querySelectorAll('.app-msg.verify ol.app-next > li')).map((li) => {
        const a = li.querySelector('strong'), b = li.querySelector('span');
        const ra = a.getBoundingClientRect(), rb = b ? b.getBoundingClientRect() : null;
        return { name: a.innerText, why: b ? b.innerText : '', under: !!rb && rb.top >= ra.bottom - 1, left: !!rb && Math.abs(rb.left - ra.left) < 2,
          text: li.innerText, ink: getComputedStyle(a).color, muted: b ? getComputedStyle(b).color : '' };
      })),
      marker: await page.evaluate(() => getComputedStyle(document.querySelector('.app-msg.verify ol.app-next > li')).display) };
    await audit('verify', page.locator('.app-msg.verify .check-kpis'));
    await audit('next-steps', page.locator('.app-msg.verify ol.app-next'));
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
