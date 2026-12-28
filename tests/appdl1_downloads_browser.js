// APPDL1: "Download the drafts" in /app, in Chromium (tests/test_appdl1_app_downloads.py runs the hosted app on localhost
// with KRUSGRAPH_APP_DOWNLOADS on, the synthetic SAP demo and the in-memory Fabric of tests/ap2_support.py).
// Walked: the workspace, Check, Decide (Accept with quarantine), the dry run (the card at the end of its bubble), then the
// three buttons with Tab and Enter alone, each a download saved to <dir>. axe-core (the pinned copy) after settle(), the
// page's and the card's sideways overflow, the smallest target; last, a download after the session has ended.
//
// Usage: node appdl1_downloads_browser.js <origin> <width> <height> <scheme> <axe.min.js> <dir> [<shot prefix>]
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, dir, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme, acceptDownloads: true });
  const page = await context.newPage();
  const out = { errors: [], bodies: [], files: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/401|403|404/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.method() === 'POST' && new URL(r.url()).pathname === '/app/api/drafts') out.bodies.push(JSON.parse(r.postData())); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: ANSWER_MS });
    await chip('Next: Check').click({ timeout: ANSWER_MS });
    await chip('Next: Decide').click({ timeout: ANSWER_MS });
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click();
    const card = page.locator('#app-log > li.app-msg.builder .drafts-card').last();
    await card.waitFor({ timeout: ANSWER_MS });
    await settle(page);
    out.next = await page.evaluate(() => {               // the first next choice, in view under the card
      const r = document.querySelector('#app-input .app-chip').getBoundingClientRect();
      return r.top >= 0 && r.bottom <= window.innerHeight;
    });
    if (shot) await page.screenshot({ path: shot + '-arrives.png' });
    out.title = await card.locator('h3').textContent();
    out.place = await card.locator('.drafts-place').textContent();
    if (shot) await shoot(page, card, { path: shot + '-card.png' });
    const said = card.locator('.drafts-said');
    const n = await card.locator('.drafts-list button').count();
    await card.locator('.drafts-list button').first().focus();
    for (let i = 0; i < n; i++) {
      if (i) await page.keyboard.press('Tab');
      const [d] = await Promise.all([page.waitForEvent('download', { timeout: ANSWER_MS }), page.keyboard.press('Enter')]);
      const to = path.join(dir, width + scheme + '-' + d.suggestedFilename());
      await d.saveAs(to);
      await page.waitForFunction((name) => Array.from(document.querySelectorAll('.drafts-said')).some((x) => x.textContent.includes(name)) &&
        !document.querySelector('.drafts-list [aria-disabled]'), d.suggestedFilename(), { timeout: ANSWER_MS });
      out.files.push({ name: d.suggestedFilename(), head: fs.readFileSync(to, 'utf8').slice(0, 400), said: await said.textContent(),
        focus: await page.evaluate(() => document.activeElement.getAttribute('data-draft')) });
    }
    await settle(page);
    if (shot) {
      await shoot(page, card, { path: shot + '-downloaded.png' });
      await card.scrollIntoViewIfNeeded();
      await page.screenshot({ path: shot + '-page.png' });
    }
    await page.evaluate(AXE);
    out.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((k) => v.id + ' ' + k.target.join(' ')));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.cardOverflow = await page.evaluate(() => Math.max.apply(null, Array.from(document.querySelectorAll('.drafts-card')).map((c) =>
      Math.max.apply(null, Array.from(c.querySelectorAll('*')).map((k) => k.getBoundingClientRect().right)) - c.getBoundingClientRect().right)));
    await context.clearCookies();
    await page.keyboard.press('Enter');
    await said.locator('a').waitFor({ timeout: ANSWER_MS });
    out.ended = { text: await said.textContent(), href: await said.locator('a').getAttribute('href') };
    out.targetMin = await page.evaluate(() => Math.min.apply(null, Array.from(document.querySelectorAll('.drafts-card button, .drafts-card a'))
      .filter((k) => k.offsetParent).map((k) => k.getBoundingClientRect().height)));
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
