// DBTC1: "How do you build today?" in /app, in Chromium (tests/test_dbtc1_browser.py runs the hosted app on localhost
// with the synthetic SAP demo behind the doubles, as tests/ap1_app_browser.js does). The person signs in, picks the demo
// workspace and runs the check with taps; then, from the keyboard only, starting at the page's first focusable element,
// tabs to "How do you build today?", opens it with Enter, tabs to "Spark notebooks" and opens that with Enter.
// With the switch off the run stops after the check and reports the buttons it found.
//
// Usage: node dbtc1_app_browser.js <origin> <width> <height> <scheme> <on: 0|1> <screenshot path or "">
// Prints JSON {errors, afterCheck, firstFocus, tabsToQuestion, question, choices, focusAfterQuestion, tabsToSpark,
// route, routeWho, buttonsAfter, overflow, chipMin}.
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, on, shot] = process.argv.slice(2);
const QUESTION = 'How do you build today?';
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  await page.locator('.app-chip', { hasText: 'sales_archive' }).waitFor({ timeout: ANSWER_MS });
  await page.locator('.app-chip', { hasText: /^demo/ }).first().click();
  await page.locator('.app-line', { hasText: 'demo_lh' }).waitFor({ timeout: ANSWER_MS });
  await page.locator('.app-chip', { hasText: 'Next: Check' }).click();
  await page.locator('.check-kpis').waitFor({ timeout: ANSWER_MS });
  await page.locator('.app-msg.builder').waitFor({ timeout: 5000 });
  await page.waitForTimeout(300);
  out.afterCheck = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.innerText.split('\n')[0].trim()));
  if (on === '1') {
    // The keyboard walk starts at the page's first focusable element, in document order, not at the button itself.
    out.firstFocus = await page.evaluate((sel) => {
      const visible = (n) => { const r = n.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(n).visibility !== 'hidden'; };
      const first = Array.from(document.querySelectorAll(sel)).find(visible);
      first.focus();
      return { tag: first.tagName.toLowerCase(), text: (first.innerText || first.getAttribute('aria-label') || '').trim().slice(0, 60), isActive: document.activeElement === first };
    }, FOCUSABLE);
    const tabTo = async (text, max) => {
      for (let i = 1; i <= max; i++) {
        await page.keyboard.press('Tab');
        const now = await page.evaluate(() => (document.activeElement && document.activeElement.innerText || '').trim());
        if (now.startsWith(text)) return i;
      }
      return -1;
    };
    out.tabsToQuestion = await tabTo(QUESTION, 400);
    if (out.tabsToQuestion < 0) throw new Error('the question was not reached by Tab');
    await page.keyboard.press('Enter');
    await page.locator('.app-chip', { hasText: 'Spark notebooks' }).waitFor({ timeout: ANSWER_MS });
    await page.waitForTimeout(200);
    out.question = await page.locator('#app-log > li:last-child').innerText();
    out.choices = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\s+/g, ' ').trim()));
    out.focusAfterQuestion = await page.evaluate(() => (document.activeElement && document.activeElement.innerText || '').trim());
    out.tabsToSpark = await tabTo('Spark notebooks', 20);
    if (out.tabsToSpark < 0) throw new Error('Spark notebooks was not reached by Tab');
    await page.keyboard.press('Enter');
    await page.locator('.app-msg.builder', { hasText: 'silver_notebook_draft' }).waitFor({ timeout: ANSWER_MS });
    await page.waitForTimeout(200);
    out.route = await page.locator('#app-log > li:last-child').innerText();
    out.routeWho = await page.locator('#app-log > li:last-child').getAttribute('class');
    out.buttonsAfter = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.innerText.split('\n')[0].trim()));
    out.focusAfterRoute = await page.evaluate(() => (document.activeElement && document.activeElement.innerText || '').trim());
  }
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  out.chipMin = await page.locator('.app-chip').evaluateAll((ns) => Math.min(...ns.map((n) => n.getBoundingClientRect().height)));
  if (shot) await shoot(page, page, { path: shot, fullPage: true });
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
