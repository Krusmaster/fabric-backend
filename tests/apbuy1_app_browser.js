// APBUY1: a Create refused for want of a plan in /app, in Chromium (tests/test_apbuy1_app_browser.py runs the hosted
// app with the synthetic SAP demo and AP2's in-memory Fabric). Walked: sign in, the workspace, Next: Check, Next:
// Decide, Accept with quarantine, Next: Dry run, Create ..., Yes -> the step "Start the free month to build this" (the
// offer link, who can buy, the note to copy); Check again while the purchase is pending -> the step again with "not
// active yet"; Check again once it is active -> the same dry run with its Create button.
//
// Usage: node apbuy1_app_browser.js <origin> <width> <height>
// Prints JSON {errors, step, link, target, rel, note, buttons, pending, again, createAgain, overflow, html}.
const { chromium } = require('playwright');
const { ANSWER_MS } = require('./app_settle');
const [origin, width, height] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) } });
  const page = await context.newPage();
  const out = { errors: [], overflow: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/status of 402/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const labels = () => page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await named('demo').click();
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click();
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    const sec = page.locator('.app-subscribe').last();
    await sec.waitFor({ timeout: ANSWER_MS });
    out.step = await sec.innerText();
    const a = sec.locator('a.app-buy');
    out.link = await a.getAttribute('href');
    out.target = await a.getAttribute('target');
    out.rel = await a.getAttribute('rel');
    out.note = await sec.locator('pre.app-note').innerText();
    out.focus = await page.evaluate(() => document.activeElement && document.activeElement.textContent);
    out.buttons = await labels();
    out.overflow.push(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
    await chip('Check again').click();
    await page.waitForFunction(() => document.querySelectorAll('.app-subscribe').length >= 2, null, { timeout: ANSWER_MS });
    out.pending = await page.locator('.app-subscribe').last().innerText();
    await chip('Check again').click();
    await page.waitForFunction(() => /subscription is active/.test(document.querySelector('#app-log').innerText), null, { timeout: ANSWER_MS });
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    out.createAgain = await labels();
    out.again = await page.locator('#app-log').innerText();
    out.overflow.push(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
    out.html = await page.content();
  } catch (e) {
    out.fatal = e.message + ' text ' + (await page.locator('body').innerText()).slice(-2000);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
