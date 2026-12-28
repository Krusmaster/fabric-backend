// SWALL2: /app with the split view, the agent pane, the data audit and the Clean up view on at once, in Chromium at
// 1280 x 900 (tests/test_swall2_app_together.py runs the hosted app on localhost). Prints JSON: where each part of the
// page is, first as the page opens (the audit) and then after "Step by step" (the chat beside the map).
//
// Usage: node swall2_app_together_browser.js <origin>
const { chromium } = require('playwright');
const origin = process.argv[2];

async function signIn(context, page) {
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
}

function boxes() {
  const of = (q) => {
    const n = document.querySelector(q);
    if (!n || !n.offsetParent) return null;
    const b = n.getBoundingClientRect();
    return { top: b.top + window.scrollY, bottom: b.bottom + window.scrollY, left: b.left, right: b.right, height: b.height };
  };
  return { modes: of('.audit-modes'), audit: of('.audit-root'), cleanup: of('.cleanup'), footer: of('footer.site-footer'), chat: of('.app-chat'), map: of('.studio'),
    input: of('#app-input'), chip: of('#app-input .app-chip'), sideways: document.documentElement.scrollWidth > window.innerWidth };
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  await signIn(context, page);
  await page.locator('.audit-root h1').waitFor({ timeout: 30000 });
  await page.locator('.cleanup select').waitFor({ timeout: 30000 });
  out.opens = await page.evaluate(boxes);
  await page.getByRole('button', { name: 'Step by step' }).click();
  await page.locator('#app-input .app-chip').first().waitFor({ timeout: 30000 });
  await page.locator('.studio-stage').first().waitFor({ timeout: 30000 });
  out.split = await page.evaluate(boxes);
  const logTab = () => page.evaluate(() => document.getElementById('app-log').getAttribute('tabindex'));
  out.logTab = [await logTab()];
  await page.setViewportSize({ width: 390, height: 800 });              // a phone: where the page scrolls a card to
  const clear = () => page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop));
  await page.waitForFunction(() => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) > 80, null,
    { timeout: 10000 }).catch(() => {});
  out.phoneChat = await clear();
  out.logTab.push(await logTab());
  await page.emulateMedia({ media: 'print' });                         // printed: nothing fixed or sticky lies over the text
  out.printed = await page.evaluate(() => ['.studio-bar', '.studio-jump', '.app-chat > .app-head'].map((q) => {
    const n = document.querySelector(q);
    return n && (getComputedStyle(n).display === 'none' ? 'left out' : getComputedStyle(n).position);
  }));
  await page.emulateMedia({ media: null });
  await page.locator('.audit-modes button').first().click();
  await page.locator('.app-wrap.audit-mode .audit-root h1').waitFor({ timeout: 30000 });
  await page.waitForFunction(() => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) === 80, null,
    { timeout: 10000 }).catch(() => {});                                // the test says what it was instead
  out.phoneAudit = await clear();
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
