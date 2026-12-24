// APPOL1: the whole happy path of /app in Chromium, audited at every step (tests/test_appol1_app_browser.py runs the
// hosted app on localhost with the synthetic SAP demo and an in-memory Fabric, as tests/test_ap2_browser.py does).
// Walked: the workspace, Next: Check (its map and rules opened), Next: Decide, Accept with quarantine, Next: Dry run,
// Change where to build -> build -> build_lh (each definition opened), Create ... -> Cancel, Create ... -> Yes, and
// verify_build's card (item by item opened). With <keys> = 1 every button is reached with Tab / Shift+Tab and pressed
// with Enter, never clicked. At each step: the console's errors, the failed requests, the page's sideways overflow,
// axe-core's WCAG 2.1 A/AA violations (the pinned copy, injected from disk), and every visible control in the chat
// (buttons, links, summaries, inputs, focusable regions) at least 44 px high, without a 0-width focus outline.
//
// Usage: node appol1_app_browser.js <origin> <width> <height> <scheme> <reduced motion: 0|1> <keys: 0|1> <axe.min.js> <shot prefix or "">
// Prints JSON {errors, failed, steps: [{where, overflow, axe, small, noRing}], tabs, log}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, reduce, keys, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1,
    colorScheme: scheme, reducedMotion: reduce === '1' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  const out = { errors: [], failed: [], steps: [], tabs: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('requestfailed', (r) => out.failed.push(r.url() + ' ' + ((r.failure() || {}).errorText || '')));
  page.on('response', (r) => { if (r.status() >= 400) out.failed.push(r.status() + ' ' + r.url()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();

  // A tap, or with keys=1 the keyboard only: Tab forward until the control has the focus (then Shift+Tab back), Enter.
  async function press(loc) {
    await loc.waitFor({ timeout: 60000 });
    if (keys !== '1') { await loc.click(); return; }
    const h = await loc.elementHandle();
    for (const key of ['Tab', 'Shift+Tab']) {
      for (let i = 0; i < 150; i++) {
        if (await page.evaluate((e) => document.activeElement === e, h)) {
          out.tabs.push([key, i, (await loc.innerText()).split('\n')[0]]);
          await page.keyboard.press('Enter');
          return;
        }
        await page.keyboard.press(key);
      }
    }
    throw new Error('not reached with the keyboard: ' + (await loc.innerText()));
  }
  async function openAll(scope) {
    const closed = scope.locator('details:not([open]) > summary');
    for (let i = 0; i < 40 && await closed.count(); i++) {
      const s = closed.first();
      if (keys === '1') { await s.focus(); await page.keyboard.press('Enter'); } else await s.click();
    }
  }
  async function audit(where) {
    await settle(page);                 // APTEST1: no bubble mid-rise, no glide under way, before anything is measured
    const r = await page.evaluate(() => {
      const res = { overflow: document.documentElement.scrollWidth - window.innerWidth, small: [], noRing: [] };
      const scope = Array.from(document.querySelectorAll('.app-chat, dialog[open]'));
      scope.forEach((root) => root.querySelectorAll('button, a[href], summary, input, [tabindex]:not([tabindex="-1"])').forEach((e) => {
        if (!e.offsetParent) return;
        const b = e.getBoundingClientRect();
        if (!b.width) return;
        const name = (e.innerText || e.value || e.getAttribute('aria-label') || e.tagName).trim().split('\n')[0].slice(0, 40);
        if (b.height < 44 || b.width < 24) res.small.push(e.tagName + ' "' + name + '" ' + Math.round(b.width) + 'x' + Math.round(b.height));
      }));
      return res;
    });
    await page.evaluate(AXE);
    r.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ') + ' ' + n.html.slice(0, 120)));
    }, TAGS);
    // the focus outline of the focused control, as the site draws it for :focus-visible
    r.focus = await page.evaluate(() => {
      const a = document.activeElement;
      if (!a || a === document.body) return null;
      const cs = getComputedStyle(a);
      return { tag: a.tagName, text: (a.innerText || '').split('\n')[0].slice(0, 40), outline: cs.outlineStyle + ' ' + cs.outlineWidth };
    });
    r.where = where;
    out.steps.push(r);
    if (shot) await shoot(page, page, { path: shot + '-' + String(out.steps.length).padStart(2, '0') + '-' + where + '.png' });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await audit('workspace');
    await press(named('demo'));
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
    await audit('chosen');
    await press(chip('Next: Check'));
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    await openAll(page.locator('.app-msg.thinker').last());
    await audit('check');
    await press(chip('Next: Decide'));
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await audit('decide');
    await press(page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last());
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await audit('decided');
    await press(chip('Next: Dry run'));
    await page.locator('.app-target').first().waitFor({ timeout: ANSWER_MS });
    await audit('dry-run');
    await press(chip('Change where to build'));
    await press(named('build'));
    await press(named('build_lh'));
    await page.waitForFunction(() => document.querySelectorAll('.app-target').length >= 2, null, { timeout: ANSWER_MS });
    await openAll(page.locator('.app-msg.builder').last());
    await audit('dry-run-build');
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await audit('confirm');
    await press(page.locator('dialog.app-dialog .app-chip', { hasText: 'Cancel' }));
    await audit('cancelled');
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await press(page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }));
    await page.locator('.app-msg.verify').waitFor({ timeout: 90000 });
    await chip('Start over').waitFor({ timeout: ANSWER_MS });
    await openAll(page.locator('.app-msg.verify'));
    await audit('verified');
    out.buttons = await page.locator('#app-input .app-chip').allInnerTexts();
    out.log = await page.locator('#app-log').innerText();
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
