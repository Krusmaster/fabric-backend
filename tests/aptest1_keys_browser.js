// APTEST1: the whole path of /app with the keyboard only, at 360 px, in Chromium (tests/test_aptest1_keys_browser.py runs
// AP2's hosted app: the synthetic SAP demo and an in-memory Fabric). Nothing is clicked and nothing is focused by the
// script: every control is reached with Tab / Shift+Tab from where the focus is and pressed with Enter (a disclosure
// too). Walked: the workspace, Next: Check (the map opened), Next: Decide, Accept with quarantine, Next: Dry run,
// Change where to build -> build -> build_lh (one definition opened), Create ... -> Escape, Create ... -> Cancel,
// Create ... -> Yes, verify_build (item by item opened), Start over.
// At each step, once the page has settled (tests/app_settle.js): where the focus is after the answer (the page moves
// it to the next buttons), the page's sideways overflow, and every visible box in the chat that reaches past either
// edge of the window (a table or a definition scrolls inside its own region, which must fit itself).
//
// Usage: node aptest1_keys_browser.js <origin> <width> <height> <scheme> <reduced motion: 0|1> <shot prefix or "">
// Prints JSON {errors, failed, steps: [{where, focus, overflow, outside, rising, running}], presses: [[label, key, tabs, tag]], dialog, log}.
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, reduce, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, deviceScaleFactor: 2,
    colorScheme: scheme, reducedMotion: reduce === '1' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  const out = { errors: [], failed: [], steps: [], presses: [], dialog: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('requestfailed', (r) => out.failed.push(r.url() + ' ' + ((r.failure() || {}).errorText || '')));
  page.on('response', (r) => { if (r.status() >= 400) out.failed.push(r.status() + ' ' + r.url()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: ANSWER_MS });
  const focused = () => page.evaluate(() => {
    const a = document.activeElement;
    if (!a || a === document.body) return { where: 'body' };
    const where = a.closest('#app-input') ? 'input' : a.closest('.app-dec-opts') ? 'decision' : a.closest('dialog') ? 'dialog' :
      a.closest('#app-log') ? 'log' : 'page';
    return { where, tag: a.tagName, text: (a.innerText || a.value || '').split('\n')[0].slice(0, 60) };
  });

  // Tab forward from where the focus is until the control has it (then Shift+Tab back), and press Enter
  async function press(loc) {
    await loc.waitFor({ timeout: ANSWER_MS });
    const h = await loc.elementHandle();
    const label = (await loc.innerText()).split('\n')[0];
    for (const key of ['Tab', 'Shift+Tab']) {
      for (let i = 0; i < 200; i++) {
        if (await page.evaluate((e) => document.activeElement === e, h)) {
          out.presses.push([label, key, i, await page.evaluate((e) => e.tagName, h)]);
          await page.keyboard.press('Enter');
          return;
        }
        await page.keyboard.press(key);
      }
    }
    throw new Error('not reached with the keyboard: ' + label);
  }
  async function openAll(scope, text) {
    const closed = scope.locator('details:not([open]) > summary', text ? { hasText: text } : {});
    const most = text ? 1 : 40;
    for (let i = 0; i < most && await closed.count(); i++) await press(closed.first());
  }
  async function step(where) {
    await idle();
    // how many bubbles a read right now would catch mid-rise (recorded, not asserted: it depends on timing)
    const early = await page.evaluate(() => [...document.querySelectorAll('#app-log > li')].filter((li) => Number(getComputedStyle(li).opacity) < 1).length);
    await settle(page);
    const r = await page.evaluate(() => {
      const W = window.innerWidth;
      const res = { overflow: document.documentElement.scrollWidth - W, outside: [],
        // settled: no bubble is still rising in (app-rise starts at opacity .3), no finite animation runs
        rising: [...document.querySelectorAll('#app-log > li')].filter((li) => Number(getComputedStyle(li).opacity) < 1).length,
        running: document.getAnimations().filter((a) => a.playState === 'running' && a.effect.getComputedTiming().iterations !== Infinity).length };
      const scrolls = (n) => n.closest('.app-table, pre');
      document.querySelectorAll('.app-chat *, dialog[open] *').forEach((n) => {
        if (!n.getClientRects().length || (scrolls(n) && !n.matches('.app-table, pre'))) return;
        const b = n.getBoundingClientRect();
        if (!b.width || !b.height) return;
        if (b.left < -0.5 || b.right > W + 0.5) {
          res.outside.push(n.tagName.toLowerCase() + (n.className && typeof n.className === 'string' ? '.' + n.className.split(' ')[0] : '') +
            ' ' + Math.round(b.left) + '..' + Math.round(b.right) + ' "' + (n.innerText || '').split('\n')[0].slice(0, 30) + '"');
        }
      });
      return res;
    });
    r.where = where;
    r.early = early;
    r.focus = await focused();
    out.steps.push(r);
    if (shot) await shoot(page, page, { path: shot + '-' + String(out.steps.length).padStart(2, '0') + '-' + where + '.png' });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await step('workspace');
    await press(named('demo'));
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
    await step('chosen');
    await press(chip('Next: Check'));
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    await step('check');
    await openAll(page.locator('#app-log .app-msg.thinker').last());
    out.mapOpen = await page.locator('#app-log .app-msg.thinker').last().locator('details[open]').count();
    out.mapDetails = await page.locator('#app-log .app-msg.thinker').last().locator('details').count();
    await step('check-open');
    await press(chip('Next: Decide'));
    await page.locator('#app-log > li:last-child .app-dec').first().waitFor({ timeout: ANSWER_MS });
    await step('decide');
    await press(page.locator('#app-log > li:last-child .app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).first());
    await page.locator('#app-log > li:last-child .app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await step('decided');
    await press(chip('Next: Dry run'));
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    await step('dry-run');
    await press(chip('Change where to build'));
    await named('build').waitFor({ timeout: ANSWER_MS });
    await step('places');
    await press(named('build'));
    await named('build_lh').waitFor({ timeout: ANSWER_MS });
    await step('lakehouses');
    await press(named('build_lh'));
    await page.waitForFunction(() => document.querySelectorAll('.app-target').length >= 2, null, { timeout: ANSWER_MS });
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    await step('dry-run-build');
    await openAll(page.locator('#app-log .app-msg.builder').last(), 'Show definition');
    out.definitionOpen = await page.locator('#app-log .app-msg.builder').last().locator('details[open] pre').count();
    await step('definition');

    // the confirm dialog: the focus is on its heading; Escape closes it and gives the focus back to Create
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await settle(page);
    out.dialog.first = await focused();
    out.dialog.tabs = [];
    for (let i = 0; i < 4; i++) { await page.keyboard.press('Tab'); out.dialog.tabs.push(await focused()); }
    await step('confirm');
    await page.keyboard.press('Escape');
    await page.waitForFunction(() => !document.querySelector('dialog.app-dialog[open]'), null, { timeout: 10000 });
    await page.waitForTimeout(50);
    out.dialog.afterEscape = await focused();
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await press(page.locator('dialog.app-dialog .app-chip', { hasText: 'Cancel' }));
    await page.waitForFunction(() => !document.querySelector('dialog.app-dialog[open]'), null, { timeout: 10000 });
    await step('cancelled');
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await press(page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }));
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await chip('Start over').waitFor({ timeout: ANSWER_MS });
    await step('verified');
    await openAll(page.locator('#app-log .app-msg.verify'));
    out.verifyOpen = await page.locator('#app-log .app-msg.verify details[open]').count();
    await step('verified-open');
    out.log = await page.locator('#app-log').innerText();        // before Start over, which folds the conversation (APPOL4)
    await press(chip('Start over'));
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await step('again');
    out.buttons = await page.locator('#app-input .app-chip').allInnerTexts();
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
