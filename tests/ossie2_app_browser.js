// OSSIE2: "Check an Ossie file" in /app, in Chromium (tests/test_ossie2_app.py runs the hosted app on localhost with
// KRUSGRAPH_APP_OSSIE on and the synthetic SAP demo). Walked: the card before a Check, the chat to Check, a file chosen in
// the card, its counts, the plan downloaded; then axe-core, the page's sideways overflow and the smallest target.
// Usage: node ossie2_app_browser.js <origin> <width> <height> <scheme> <axe.min.js> <document> <dir> [<shot prefix>]
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, doc, dir, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme, acceptDownloads: true });
  const page = await context.newPage();
  const out = { errors: [] };
  let sent = 0;
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/401|403|404|409/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => { if (new URL(r.url()).pathname === '/app/api/ossie') sent += 1; });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    const said = page.locator('#ossie-said');
    const says = (words) => page.waitForFunction((w) => document.getElementById('ossie-said').textContent.includes(w) &&
      !document.querySelector('#ossie-root [aria-disabled]'), words, { timeout: ANSWER_MS });
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('#ossie-root > summary').focus();
    await page.keyboard.press('Enter');
    await page.locator('#ossie-text').fill('version: 1');
    await page.locator('#ossie-check').click();
    await says('Check');
    out.before = await said.textContent();
    await page.locator('#ossie-root > summary').click();

    await page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: /^demo$/ }) }).first().click({ timeout: ANSWER_MS });
    await page.locator('#app-input .app-chip', { hasText: 'Next: Check' }).first().click({ timeout: ANSWER_MS });
    await page.locator('#app-input .app-chip', { hasText: 'Next: Decide' }).first().waitFor({ timeout: ANSWER_MS });
    await settle(page);
    if (shot) await page.screenshot({ path: shot + '-closed.png', fullPage: true });

    await page.locator('#ossie-root > summary').click();
    const was = sent;
    await page.locator('#ossie-pick').setInputFiles(doc);
    await says('in your browser');
    out.read = await said.textContent();
    out.sent_before_press = sent - was;
    await page.locator('#ossie-check').click();
    await says('Counted');
    out.result = await page.locator('#ossie-out').innerText();
    out.tags = await page.locator('#ossie-out b, #ossie-out img').count();
    await settle(page);
    if (shot) await page.locator('#ossie-root').screenshot({ path: shot + '-card.png' });
    await page.locator('#ossie-file').focus();
    const [d] = await Promise.all([page.waitForEvent('download', { timeout: ANSWER_MS }), page.keyboard.press('Enter')]);
    const to = path.join(dir, d.suggestedFilename());
    await d.saveAs(to);
    out.file = { name: d.suggestedFilename(), text: fs.readFileSync(to, 'utf8') };
    await settle(page);
    await page.evaluate(AXE);
    out.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((k) => v.id + ' ' + k.target.join(' ')));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.targetMin = await page.evaluate(() => Math.min.apply(null, Array.from(document.querySelectorAll('#ossie-root button, #ossie-root summary, #ossie-root input'))
      .filter((k) => k.offsetParent).map((k) => k.getBoundingClientRect().height)));
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('main').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
