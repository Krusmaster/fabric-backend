// APPOL1: /app after a reload in Chromium (tests/test_appol1_resume_browser.py runs AP1's hosted app). Walked: sign in,
// the workspace, Next: Check; then the page is opened again: the first button continues with the place last checked,
// and pressing it checks that place again; then Start over (no such button there). A second browser that signs in
// afresh is offered nothing to continue.
//
// Usage: node appol1_resume_browser.js <origin>
// Prints JSON {errors, firstButtons, afterReload, primary, resumed, afterStartOver, otherSession}.
const { chromium } = require('playwright');
const { ANSWER_MS } = require('./app_settle');
const [origin] = process.argv.slice(2);

async function signIn(context, page) {
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const labels = (p) => p.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));
  try {
    await signIn(context, page);
    await page.locator('.app-chip', { hasText: 'sales_archive' }).waitFor({ timeout: ANSWER_MS });
    out.firstButtons = await labels(page);
    await page.locator('.app-chip', { hasText: /^demo/ }).first().click();
    await chip('Next: Check').click();
    await page.locator('.check-kpis').waitFor({ timeout: ANSWER_MS });
    await page.reload();
    await page.locator('.app-chip', { hasText: 'sales_archive' }).waitFor({ timeout: ANSWER_MS });
    out.afterReload = await labels(page);
    out.primary = await page.locator('#app-input .app-chip').first().evaluate((n) => n.classList.contains('primary'));
    await page.locator('#app-input .app-chip').first().click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.resumed = await page.locator('#app-log').innerText();
    await chip('Start over').click();
    await page.locator('#app-input .app-chip', { hasText: 'sales_archive' }).waitFor({ timeout: ANSWER_MS });
    out.afterStartOver = await labels(page);

    const other = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const p2 = await other.newPage();
    await signIn(other, p2);
    await p2.locator('.app-chip', { hasText: 'sales_archive' }).waitFor({ timeout: ANSWER_MS });
    out.otherSession = await labels(p2);
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('body').innerText()).slice(0, 1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
