// APPOL1: the rough spots of /app's existing flows, in Chromium (tests/test_appol1_flow_browser.py runs the hosted app
// with AP3's data product in an in-memory Fabric, as tests/test_ap3_care_browser.py does). Walked: the "Since last time"
// report, Run the pipeline once (preview, confirm, Yes), then Update the build in place (AP2's dry run), Create ->
// Cancel, Create -> Yes, and verify_build's card; then the page is opened again and Update the build in place -> Back
// to Decide. Every scrollIntoView call is recorded with its behaviour.
//
// Usage: node appol1_flow_browser.js <origin> <width> <height> <scheme> <reduced motion: 0|1>
// Prints JSON {errors, afterRun, beforeCancel, afterCancel, verifyLines, verifyNote, hello, scrolls}.
const { chromium } = require('playwright');
const { ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, reduce] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme,
    reducedMotion: reduce === '1' ? 'reduce' : 'no-preference' });
  await context.addInitScript(() => {
    window.__scrolls = [];
    const orig = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (o) { window.__scrolls.push(o && typeof o === 'object' ? o.behavior || '' : String(o)); return orig.call(this, o); };
  });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const labels = () => page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await chip('Start something new').waitFor({ timeout: 60000 });
    out.beforeRun = await labels();
    await chip('Run the pipeline once').click();
    await chip('Run the pipeline once…').click();
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, run' }).click();
    await page.locator('.app-status', { hasText: 'queued' }).waitFor({ timeout: ANSWER_MS });
    await chip('Start something new').waitFor({ timeout: ANSWER_MS });
    out.afterRun = await labels();

    await chip('Update the build in place').click();
    await chip('Create these').waitFor({ timeout: 60000 });
    out.beforeCancel = await labels();
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Cancel' }).click();
    await page.waitForTimeout(200);
    out.afterCancel = await labels();
    out.focusAfterCancel = await page.evaluate(() => (document.activeElement && document.activeElement.innerText || '').split('\n')[0]);
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await page.waitForTimeout(300);
    const card = page.locator('.app-msg.verify').last();
    out.verifyLines = await card.locator('details > ul > li').evaluateAll((ns) => ns.map((n) => (n.firstChild ? n.firstChild.textContent : '') + (n.children[1] ? n.children[1].textContent : '')));
    out.verifyNote = await card.locator('.app-bub > p.muted').last().innerText();

    await page.reload();
    await chip('Update the build in place').waitFor({ timeout: 60000 });
    await chip('Update the build in place').click();
    await chip('Back to Decide').waitFor({ timeout: 60000 });
    await chip('Back to Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.waitForTimeout(300);
    out.bubbles = await page.locator('#app-log > li.app-msg').evaluateAll((ns) => ns.map((n) => n.className.replace('app-msg ', '') + ': ' + n.innerText.split('\n').slice(1, 3).join(' ').trim()));
    out.scrolls = await page.evaluate(() => window.__scrolls);
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
