// APPOL3: the dry run's cards in /app, in Chromium (tests/test_appol3_rows_browser.py runs the hosted app of
// tests/test_appol1_app_browser.py). Walked: demo, Next: Check, Next: Decide, Accept with quarantine, Next: Dry run,
// then Create ... (the confirm dialog, read and cancelled). Read at the check and at the dry run: every <details> in a
// bubble (its border, padding, background and its summary's font and height), each item of the dry run (its text, its
// badge and its height while closed), the list's left edge against the bubble's, and in the dialog each badge's class
// and colours next to the same badge in the list; with axe-core (the pinned copy) and the page's sideways overflow.
//
// Usage: node appol3_rows_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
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
  async function audit(where) {
    await page.waitForTimeout(300);
    await settle(page); await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await shoot(page, page, { path: shot + '-' + where + '.png' });
  }
  const rows = () => page.evaluate(() => Array.from(document.querySelectorAll('.app-bub details')).map((d) => {
    const cs = getComputedStyle(d), s = d.querySelector('summary'), ss = getComputedStyle(s);
    return { text: s.innerText.trim(), border: cs.borderTopWidth, padding: cs.paddingTop + ' ' + cs.paddingLeft, background: cs.backgroundColor,
      margin: cs.marginTop, size: ss.fontSize, weight: ss.fontWeight, family: ss.fontFamily.split(',')[0].replace(/"/g, ''),
      height: Math.round(s.getBoundingClientRect().height), body: getComputedStyle(document.body).fontFamily.split(',')[0].replace(/"/g, '') };
  }));

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').click({ timeout: ANSWER_MS });
    await chip('Next: Check').click({ timeout: ANSWER_MS });
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.check = await rows();
    await audit('check');
    await chip('Next: Decide').click();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: ANSWER_MS });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-msg.builder').last().scrollIntoViewIfNeeded();
    out.dry = await rows();
    out.items = await page.evaluate(() => {
      const bub = document.querySelector('.app-msg.builder:last-child .app-bub');
      const list = bub.querySelector('.app-items');
      const pad = parseFloat(getComputedStyle(bub).paddingLeft) + parseFloat(getComputedStyle(bub).borderLeftWidth);
      return { indent: Math.round(list.getBoundingClientRect().left - bub.getBoundingClientRect().left - pad),
        tag: list.tagName,
        rows: Array.from(list.children).map((li) => {
          const b = li.querySelector('.app-badge'), cs = getComputedStyle(b);
          return { text: li.innerText.replace(/\s+/g, ' ').trim(), name: li.querySelector('strong').innerText, badge: b.innerText, cls: b.className,
            bg: cs.backgroundColor, ink: cs.color, height: Math.round(li.getBoundingClientRect().height),
            summary: li.querySelector('details > summary') ? li.querySelector('details > summary').innerText.trim() : '' };
        }) };
    });
    await audit('dry-run');
    await page.locator('.app-msg.builder:last-child .app-item details > summary').first().click();
    out.open = await page.evaluate(() => {
      const d = document.querySelector('.app-msg.builder:last-child .app-item details[open]');
      return { pre: d.querySelector('pre').innerText.length, summary: Math.round(d.querySelector('summary').getBoundingClientRect().height) };
    });
    await audit('definition');
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    out.dialog = await page.evaluate(() => Array.from(document.querySelectorAll('dialog.app-dialog .app-confirm-list li')).map((li) => {
      const b = li.querySelector('.app-badge'), cs = getComputedStyle(b);
      return { name: li.querySelector('strong').innerText, badge: b.innerText, cls: b.className, bg: cs.backgroundColor, ink: cs.color };
    }));
    await audit('confirm');
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Cancel' }).click();
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
