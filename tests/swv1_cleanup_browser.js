// SWV1: /app's Clean up view in Chromium (tests/test_swv1_cleanup_browser.py runs the hosted app on localhost, the view's
// Fabric and Power BI faked by tests/swv1_support.py). Walked: the workspace, Read the workspace (the findings), Yes on
// both schedules, Dry run (one row can be sent, one needs a permission: its documented call opened), the typed confirm
// (a wrong word first), the receipt, Undo's dry run, its typed confirm, Undone. With <keys> = 1 every control is
// reached with Tab and pressed with Enter or Space, never clicked. At each step: the console's errors, the failed
// requests, the page's sideways overflow, axe-core's WCAG 2.1 A/AA violations (the pinned copy, from disk), and every
// visible control in the view at least 44 px high.
//
// Usage: node swv1_cleanup_browser.js <origin> <width> <height> <scheme> <keys: 0|1> <axe.min.js> <shot prefix or "">
// Prints JSON {errors, failed, steps: [{where, overflow, axe, small}], texts, fatal?}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle } = require('./app_settle');
const [origin, width, height, scheme, keys, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const WAIT = 30000;

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1,
    colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], failed: [], steps: [], texts: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('requestfailed', (r) => out.failed.push(r.url() + ' ' + ((r.failure() || {}).errorText || '')));
  page.on('response', (r) => { if (r.status() >= 400) out.failed.push(r.status() + ' ' + r.url()); });
  const view = page.locator('#cleanup');

  async function reach(loc) {
    await loc.waitFor({ timeout: WAIT });
    const h = await loc.elementHandle();
    for (let i = 0; i < 300; i++) {
      if (await page.evaluate((e) => document.activeElement === e, h)) return;
      await page.keyboard.press('Tab');
    }
    throw new Error('not reached with the keyboard: ' + (await loc.evaluate((e) => e.outerHTML.slice(0, 120))));
  }
  async function press(loc) {
    if (keys !== '1') { await loc.click(); return; }
    await reach(loc);
    await page.keyboard.press('Enter');
  }
  async function yesOn(fs) {                       // a radio group: Tab lands on No (checked), the arrow key picks Yes
    if (keys !== '1') { await fs.locator('input[value="yes"]').check(); return; }
    await reach(fs.locator('input[value="no"]'));
    await page.keyboard.press('ArrowRight');
  }
  async function type(loc, text) {
    if (keys === '1') { await reach(loc); await page.keyboard.press('Control+A'); await page.keyboard.type(text); return; }
    await loc.fill(text);
  }
  async function openAll(scope) {
    const closed = scope.locator('details:not([open]) > summary');
    for (let i = 0; i < 40 && await closed.count(); i++) await closed.first().click();
  }
  async function audit(where) {
    await settle(page);
    const r = await page.evaluate(() => {
      const res = { overflow: document.documentElement.scrollWidth - window.innerWidth, small: [] };
      document.querySelectorAll('#cleanup button, #cleanup summary, #cleanup input[type="text"], #cleanup select, #cleanup .cleanup-choice label')
        .forEach((e) => {
          if (!e.offsetParent) return;
          const b = e.getBoundingClientRect();
          if (!b.width) return;
          if (b.height < 43.9) res.small.push(e.tagName + ' "' + (e.innerText || e.value || '').trim().slice(0, 40) + '" ' + Math.round(b.height));
        });
      return res;
    });
    await page.evaluate(AXE);
    r.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ') + ' ' + n.html.slice(0, 120)));
    }, TAGS);
    r.where = where;
    out.steps.push(r);
    if (shot) await page.screenshot({ path: shot + '-' + String(out.steps.length).padStart(2, '0') + '-' + where + '.png', fullPage: true });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: WAIT });   // the chat's own first step
    await view.locator('select option').first().waitFor({ state: 'attached', timeout: WAIT });
    await audit('workspace');
    await press(view.getByRole('button', { name: 'Read the workspace' }));
    await view.locator('.cleanup-card').first().waitFor({ timeout: WAIT });
    out.texts.cards = await view.locator('.cleanup-card h3').allInnerTexts();
    out.texts.status = await view.locator('.cleanup-status').innerText();
    await openAll(view.locator('.cleanup-found'));
    await audit('findings');
    const groups = view.locator('fieldset.cleanup-choice');
    out.texts.choices = await view.locator('fieldset.cleanup-choice legend').allInnerTexts();
    for (let i = 0; i < await groups.count(); i++) await yesOn(groups.nth(i));
    out.texts.yes = await view.locator('fieldset.cleanup-choice input[value="yes"]:checked').count();
    await press(view.getByRole('button', { name: 'Dry run: what would change' }));
    await view.locator('.cleanup-dry').first().waitFor({ timeout: WAIT });
    out.texts.focusAfterDry = await page.evaluate(() => document.activeElement && document.activeElement.textContent);
    await openAll(view.locator('.cleanup-dryrun'));
    out.texts.dry = await view.locator('.cleanup-dryrun').innerText();
    await audit('dry-run');
    const box = view.locator('.cleanup-typed input[type="text"]');
    const go = view.locator('.cleanup-typed button');
    await type(box, 'yes please');
    await press(go);
    await view.locator('.cleanup-typed p[role="status"]', { hasText: 'Type switch off' }).waitFor({ timeout: WAIT });
    out.texts.wrong = await view.locator('.cleanup-typed p[role="status"]').innerText();
    await type(box, 'switch off');
    await press(go);
    await view.locator('.cleanup-receipt').first().waitFor({ timeout: WAIT });
    await openAll(view.locator('.cleanup-done'));
    out.texts.receipt = await view.locator('.cleanup-done').innerText();
    await audit('receipt');
    await press(view.getByRole('button', { name: 'Undo: switch it back on' }).first());
    await view.locator('.cleanup-typed input[type="text"]').waitFor({ timeout: WAIT });
    out.texts.undo = await view.locator('.cleanup-dryrun').innerText();
    await audit('undo-dry-run');
    await type(view.locator('.cleanup-typed input[type="text"]'), 'switch on');
    await press(view.locator('.cleanup-typed button'));
    await view.locator('.cleanup-done h3', { hasText: 'Undone' }).waitFor({ timeout: WAIT });
    out.texts.undone = await view.locator('.cleanup-done').innerText();
    await audit('undone');
  } catch (e) {
    out.fatal = String(e && e.stack || e).slice(0, 2000);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
