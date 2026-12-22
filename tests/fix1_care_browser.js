// FIX1: a guided fix from the caretaker's report, in Chromium (tests/test_fix1_care_browser.py runs the hosted app with
// AP3's data product, as tests/test_ap3_care_browser.py does; its silver notebook in Fabric does not de-duplicate
// sap_vbak, the source has a copied sap_vbak row, and the health check's latest run says the key does not hold).
// Walked: the report's "Guided fixes" card, "Add a de-duplication step to silver", the column choice, the dry run with
// the notebook's diff, the confirm dialog naming the notebook, the write, then Undo's dry run and its confirm.
//
// Usage: node fix1_care_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, fixes, buttons, dry, diff, dialog, done, undoDry, undone, violations, overflow, html}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], overflow: [], violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const overflow = async (where) => out.overflow.push([where, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)]);
  const axe = async (scope) => {
    if (!axePath) return [];
    await settle(page);
    if (!(await page.evaluate(() => !!window.axe))) await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    return page.evaluate(async (sel) => {
      const x = await window.axe.run(sel, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(', '));
    }, scope);
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await page.locator('.care-card .care-fixes').first().waitFor({ timeout: 60000 });
    await chip('Start something new').waitFor({ timeout: 60000 });
    out.fixes = await page.locator('.care-card .care-fixes').first().innerText();
    out.fixesLabel = await page.locator('.care-card .care-fixes').first().getAttribute('aria-label');
    out.buttons = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.querySelector('span') ? n.querySelector('span').innerText : n.innerText));
    out.violations = out.violations.concat(await axe('#app-log'));
    await overflow('report');
    if (shot) await shoot(page, page.locator('.care-card .care-fixes').first(), { path: shot + '-card.png' });

    await chip('Add a de-duplication step to silver').click();
    const pick = page.locator('.app-msg.fix-pick').last();
    await pick.waitFor({ timeout: 30000 });
    out.legend = await pick.locator('fieldset.fix-cols legend').innerText();
    out.checked = await pick.locator('fieldset.fix-cols input:checked').getAttribute('value');
    out.violations = out.violations.concat(await axe('#app-log'));
    await overflow('winner');
    await pick.locator('button', { hasText: 'Show the dry run' }).click();
    const dry = page.locator('.app-msg.fix-dry').last();
    await dry.waitFor({ timeout: 60000 });
    await chip('Apply this change').waitFor({ timeout: 30000 });
    out.dry = await dry.innerText();
    out.diff = await dry.locator('pre.app-diff').first().innerText();
    out.diffLabel = await dry.locator('pre.app-diff').first().getAttribute('aria-label');
    out.violations = out.violations.concat(await axe('#app-log'));
    await overflow('dry run');
    if (shot) await shoot(page, dry, { path: shot + '-dry.png' });

    await chip('Apply this change').click();
    const dlg = page.locator('dialog.life-dialog[open]');
    await dlg.waitFor({ timeout: 10000 });
    out.dialog = await dlg.innerText();
    out.dialogFocus = await page.evaluate(() => document.activeElement && document.activeElement.id);
    out.violations = out.violations.concat(await axe('dialog.life-dialog'));
    await overflow('dialog');
    await dlg.locator('button', { hasText: 'Yes, apply it' }).click();
    await chip('Undo this fix').waitFor({ timeout: 60000 });
    out.done = await page.locator('.app-msg.builder .app-status').last().innerText();

    await chip('Undo this fix').click();
    const undo = page.locator('.app-msg.fix-undo-dry').last();
    await undo.waitFor({ timeout: 60000 });
    await chip('Undo…').waitFor({ timeout: 30000 });
    out.undoDry = await undo.innerText();
    await chip('Undo…').click();
    const dlg2 = page.locator('dialog.life-dialog[open]');
    await dlg2.waitFor({ timeout: 10000 });
    await dlg2.locator('button', { hasText: 'Yes, undo it' }).click();
    await page.waitForFunction(() => {
      const s = [...document.querySelectorAll('.app-msg.builder .app-status')].pop();
      return s && /Undo wrote|did not|Make Undo/.test(s.textContent);
    }, null, { timeout: 60000 });
    out.undone = await page.locator('.app-msg.builder .app-status').last().innerText();
    out.violations = out.violations.concat(await axe('#app-log'));
    await overflow('undone');
    out.html = await page.content();
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('#app-log').innerText()).slice(-2500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
