// LEFT1: the next choices after the dry run with KRUSGRAPH_APP_CLEAN and KRUSGRAPH_APP_DOWNLOADS on, beside one of the switches
// that make the page scroll as a page (KRUSGRAPH_AUDIT, KRUSGRAPH_SWEEP, KRUSGRAPH_OUTSIDE_FABRIC). Walked as in
// appdl1_downloads_browser.js up to the download card. Prints JSON: where the choices are, whether something lies over them,
// the order of the page for a keyboard and a screen reader, and where the page stays for a person who has scrolled up.
//
// Usage: node left1_next_choice_browser.js <origin> <width> <height> <stay | up> [<shot>]
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, mode, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) } });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/401|403|404/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  const step = page.getByRole('button', { name: 'Step by step' });
  try {
    await page.locator('#app-input .app-chip').first().waitFor({ state: 'attached', timeout: ANSWER_MS });
    if (await step.count() && await step.isVisible()) await step.click();
    await named('demo').click({ timeout: ANSWER_MS });
    await chip('Next: Check').click({ timeout: ANSWER_MS });
    await chip('Next: Decide').click({ timeout: ANSWER_MS });
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    if (mode === 'up') {                                   // the person scrolls up while the card is on its way
      await page.route('**/app/api/drafts', async (r) => { await new Promise((ok) => setTimeout(ok, 3000)); await r.continue(); });
      await chip('Next: Dry run').click();
      await chip('Create these').waitFor({ timeout: ANSWER_MS });
      await page.waitForTimeout(1000);                     // the chat's own scroll to the choices is over
      const top = () => page.evaluate(() => { document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0, 0); document.querySelector('.clean-talk').scrollTop = 0; });
      await top();
      out.early = await page.locator('.drafts-card').count();
      await page.locator('.drafts-card').waitFor({ state: 'attached', timeout: ANSWER_MS });
      await settle(page);
      out.up = await page.evaluate(() => [window.scrollY, document.querySelector('.clean-talk').scrollTop]);
      await browser.close();
      process.stdout.write(JSON.stringify(out));
      return;
    }
    await chip('Next: Dry run').click();
    const card = page.locator('#app-log > li.app-msg.builder .drafts-card').last();
    await card.waitFor({ timeout: ANSWER_MS });
    await settle(page);
    const look = () => page.evaluate(() => {
      const chip = document.querySelector('#app-input .app-chip'), r = chip.getBoundingClientRect();
      const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return { top: r.top, bottom: r.bottom, window: window.innerHeight, said: chip.textContent.trim(), uncovered: !!top && chip.contains(top),
        pageScrolls: document.documentElement.scrollHeight > window.innerHeight + 1, y: window.scrollY,
        focus: document.activeElement === document.body ? 'body' : document.activeElement.className };
    });
    out.next = await look();
    if (shot) await page.screenshot({ path: shot });
    out.order = await page.evaluate(() => {                // the order of the page is the order of Tab and of a screen reader
      const card = Array.from(document.querySelectorAll('.drafts-card')).pop(), chip = document.querySelector('#app-input .app-chip');
      const stops = Array.from(document.querySelectorAll('a[href], button, input, summary, [tabindex="0"]')).filter((n) => n.offsetParent && !n.disabled);
      const last = Array.from(card.querySelectorAll('button')).pop();
      return { after: !!(card.compareDocumentPosition(chip) & Node.DOCUMENT_POSITION_FOLLOWING), positive: stops.filter((n) => n.tabIndex > 0).length,
        next: stops[stops.indexOf(last) + 1] === chip };
    });
    await page.locator('.drafts-card button').last().focus();
    await page.keyboard.press('Tab');
    out.tab = await page.evaluate(() => document.activeElement === document.querySelector('#app-input .app-chip'));
    await settle(page);
    out.tabbed = await look();
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
