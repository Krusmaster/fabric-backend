// APPOL4: /app's log holds each thing once, in Chromium (tests/test_appol4_log_browser.py runs the hosted app of
// tests/test_appol1_app_browser.py). Walked: demo, Next: Check, Next: Decide, Accept with quarantine, Next: Dry run,
// Create ... (the dialog, cancelled, then opened again and confirmed), verify_build's card, Start over, a workspace and
// its check, Start over again. Read at each step: the log's own rows (who spoke, and the first words), what the person "said",
// each chip's icon; after Start over the folded row (its words, closed, what it holds once opened); with axe-core (the
// pinned copy) and the page's sideways overflow.
//
// Usage: node appol4_log_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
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
  const out = { errors: [], axe: {}, overflow: {}, rows: {}, icons: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  // the log's own rows: [who, the first 60 characters]; who is you, onto, thinker, builder or earlier
  const rows = () => page.evaluate(() => Array.from(document.querySelectorAll('#app-log > li')).map((li) => {
    const who = ['app-you', 'app-earlier', 'onto', 'thinker', 'builder'].find((c) => li.classList.contains(c)) || '';
    const body = li.querySelector('.app-bub') ? Array.from(li.querySelector('.app-bub').children).slice(1).map((x) => x.innerText).join(' ') : li.innerText;
    return [who.replace('app-', ''), body.replace(/\s+/g, ' ').trim().slice(0, 60)];
  }));
  const icons = () => page.evaluate(() => Object.fromEntries(Array.from(document.querySelectorAll('#app-input .app-chips .app-chip')).map((b) =>
    [b.querySelector('span').innerText, b.querySelector('svg.app-icon') ? b.querySelector('svg.app-icon').getAttribute('data-icon') : null])));
  async function audit(where) {
    await page.waitForTimeout(300);
    out.rows[where] = await rows();
    out.icons[where] = await icons();
    await settle(page); await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await shoot(page, page, { path: shot + '-' + where + '.png' });
  }
  const fold = () => page.evaluate(() => Array.from(document.querySelectorAll('#app-log > li.app-earlier')).map((li) => {
    const d = li.querySelector('details'), s = d.querySelector('summary'), r = s.getBoundingClientRect();
    return { open: d.open, words: s.querySelector('span').innerText, count: s.querySelector('small').innerText, height: Math.round(r.height),
      held: d.querySelectorAll('.app-earlier-log > li').length, links: d.querySelectorAll('a[href]').length,
      shown: Array.from(d.querySelectorAll('.app-earlier-log > li')).filter((x) => x.checkVisibility()).length,
      listed: d.querySelector('.app-earlier-log').tagName };
  }));

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await audit('check');
    await chip('Next: Decide').click();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 30000 });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await audit('decided');
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    await audit('dry-run');
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await audit('confirm');
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Cancel' }).click();
    await chip('Create these').waitFor({ timeout: 5000 });
    out.focusAfterCancel = await page.evaluate(() => (document.activeElement.innerText || '').trim());
    await audit('cancelled');
    await chip('Create these').click();
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await chip('Start over').waitFor({ timeout: 30000 });
    await audit('verified');
    out.busyLeft = await page.locator('#app-log .app-busy').count();
    await chip('Start over').click();
    await named('demo').waitFor({ timeout: 20000 });
    await audit('started-over');
    out.fold = await fold();
    out.greetingTop = await page.evaluate(() => {
      const li = document.querySelector('#app-log > li.app-msg:last-child'), r = li.getBoundingClientRect();
      return { top: Math.round(r.top), bottom: Math.round(r.bottom), view: window.innerHeight };
    });
    await page.locator('#app-log > li.app-earlier summary').first().focus();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Shift+Tab');                 // reached with the keyboard, so the focus ring is drawn
    out.foldFocused = await page.evaluate(() => document.activeElement.tagName);
    out.foldFocus = await page.evaluate(() => { const cs = getComputedStyle(document.activeElement); return cs.outlineStyle + ' ' + cs.outlineWidth; });
    await page.keyboard.press('Enter');
    await page.waitForTimeout(300);
    out.foldOpen = await fold();
    await audit('earlier-open');
    await page.keyboard.press('Enter');
    await named('demo').click();
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await chip('Start over').click();
    await named('demo').waitFor({ timeout: 20000 });
    await audit('started-over-twice');
    out.foldTwice = await fold();
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
