// LEFT1: the next choices after the dry run with KRUSGRAPH_APP_CLEAN and KRUSGRAPH_APP_DOWNLOADS on, beside one of the switches
// that make the page scroll as a page (KRUSGRAPH_AUDIT, KRUSGRAPH_SWEEP, KRUSGRAPH_OUTSIDE_FABRIC). Walked as in
// appdl1_downloads_browser.js up to the download card. Prints JSON: where the choices are, whether something lies over them,
// the order of the page for a keyboard and a screen reader, and where the page stays for a person who has scrolled up.
//
// Usage: node left1_next_choice_browser.js <origin> <width> <height> <stay | up | wheel | busy> [<shot>]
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
      const top = () => page.evaluate(() => { window.scrollTo({ top: 0, left: 0, behavior: 'instant' }); document.querySelector('.clean-talk').scrollTop = 0; });
      await top();
      out.early = await page.locator('.drafts-card').count();
      await page.locator('.drafts-card').waitFor({ state: 'attached', timeout: ANSWER_MS });
      await settle(page);
      out.up = await page.evaluate(() => [window.scrollY, document.querySelector('.clean-talk').scrollTop]);
      await browser.close();
      process.stdout.write(JSON.stringify(out));
      return;
    }
    const placed = page.locator('#app-log > li[data-drafts="shown"] .drafts-card');      // drawn, and drafts.js is done with the page
    if (mode === 'wheel') {                                // LEFT1b: the wheel, turned up while the page glides to the choices
      let send;
      const held = new Promise((ok) => { send = ok; });
      await page.route('**/app/api/drafts', async (r) => { await held; await r.continue(); });
      await page.mouse.move(Number(width) / 2, Number(height) / 2);
      const stood = await page.evaluate(() => window.scrollY + document.querySelector('.clean-talk').scrollTop);
      await chip('Next: Dry run').click();
      await chip('Create these').waitFor({ timeout: ANSWER_MS });
      await page.evaluate((y) => new Promise((ok) => {        // on its way: 200 px from where it stood
        const place = () => window.scrollY + document.querySelector('.clean-talk').scrollTop;
        const look = () => (place() > y + 200 ? ok() : requestAnimationFrame(look)); look();
      }), stood);
      const at = () => page.evaluate(() => [window.scrollY, document.querySelector('.clean-talk').scrollTop, document.querySelector('#app-input').getBoundingClientRect().top >= window.innerHeight - 1]);
      out.wheels = 0;
      do {                                                 // Chromium can let the glide end first: a person turns the wheel again
        await page.mouse.wheel(0, -900);
        out.wheels += 1;
        await settle(page);
      } while (!(await at())[2] && out.wheels < 5);
      out.before = await at();
      send();
      await placed.waitFor({ state: 'attached', timeout: ANSWER_MS });
      await settle(page);
      out.after = await at();
      await browser.close();
      process.stdout.write(JSON.stringify(out));
      return;
    }
    if (mode === 'busy') {
      // LEFT1b: a busy phone. The card's answer is there while the page still glides, and two readings of the place 100 ms
      // apart are the same, because no frame came between them. That is made here, not hoped for: a reading is kept 400 ms.
      await page.evaluate(() => {
        const real = Object.getOwnPropertyDescriptor(window, 'scrollY').get, from = real.call(window);
        let kept = 0, at = 0;
        Object.defineProperty(window, 'scrollY', { configurable: true, get: () => {
          if (performance.now() - at > 400) { kept = real.call(window); at = performance.now(); }
          return kept;
        } });
        window.__glides = new Promise((ok) => { const look = () => (window.pageYOffset > from + 200 ? ok() : requestAnimationFrame(look)); look(); });
      });
      await page.route('**/app/api/drafts', async (r) => {
        const answer = await r.fetch();
        await page.evaluate(() => window.__glides);
        await r.fulfill({ response: answer });
      });
    }
    await chip('Next: Dry run').click();
    const card = page.locator('#app-log > li.app-msg.builder .drafts-card').last();
    await placed.last().waitFor({ timeout: ANSWER_MS });
    await settle(page);
    const look = () => page.evaluate(() => {
      const chip = document.querySelector('#app-input .app-chip'), r = chip.getBoundingClientRect();
      const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return { top: r.top, bottom: r.bottom, window: window.innerHeight, said: chip.textContent.trim(), uncovered: !!top && chip.contains(top),
        under: window.innerHeight - document.querySelector('#app-input').getBoundingClientRect().bottom,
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
  await page.unrouteAll({ behavior: 'wait' });
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
