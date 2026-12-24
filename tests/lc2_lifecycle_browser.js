// LC2: the Lifecycle view in Chromium (tests/test_lc2_lifecycle_browser.py runs the hosted app with AP3's data product,
// whose silver notebook in Fabric got an import its Spark environment lacks, as tests/test_lc1_care_browser.py does, and
// puts an in-memory OneLake behind the lakehouse's Files).
// Walked: "Open the Lifecycle view" on the report; Approve (the update's dry run, the Create dialog that asks for a
// reason and does not go on without one, Create); the view again (approved, the fix not known yet, the audit log, two
// versions and "Show the difference"); Undo (its dry run, the dialog naming the notebook, Yes); Reject (the dialog that
// asks for a reason, Yes). axe-core on the log after each view.
//
// Usage: node lc2_lifecycle_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, first, where, acts, dialog, reasonNeeded, recorded, second, log, versionDiff, undoDry, undone,
//              rejectNeeded, rejected, violations, overflow, html}.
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
  const axe = async () => {
    if (!axePath) return;
    await settle(page); await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async () => {
      const x = await window.axe.run('#app-log', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(', '));
    });
    out.violations = out.violations.concat(got);
  };
  const views = () => page.locator('.life-card');
  const nextView = async (n) => { await views().nth(n).waitFor({ timeout: 60000 }); await settle(page); return views().nth(n); };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await page.locator('.care-card .care-code').first().waitFor({ timeout: 60000 });
    await chip('Start something new').waitFor({ timeout: 60000 });
    out.openLabel = await page.locator('.care-card .life-open').first().innerText();

    // 1. the view: the open proposals, where the record is kept, the decisions offered
    await page.locator('.care-card .life-open').first().click();
    let v = await nextView(0);
    out.first = await v.innerText();
    out.firstLabel = await v.getAttribute('aria-label');
    out.where = await v.locator('.life-where').innerText();
    out.states = await v.locator('.life-prop').evaluateAll((ns) => ns.map((n) => n.dataset.rule + ':' + n.dataset.state));
    out.acts = await v.locator('li[data-rule="CC7"] .life-acts button').allInnerTexts();
    await axe();
    await overflow('view');
    if (shot) await shoot(page, v, { path: shot + '-view.png' });

    // 2. Approve: the update's dry run, then the Create dialog with the reason
    await v.locator('li[data-rule="CC7"] .life-acts button', { hasText: 'Approve' }).click();
    await chip('Create these').waitFor({ timeout: 60000 });
    await chip('Create these').click();
    const dlg = page.locator('dialog.app-dialog[open]');
    await dlg.waitFor({ timeout: 10000 });
    out.dialog = await dlg.innerText();
    out.reasonLabel = await dlg.locator('label[for="app-confirm-r"]').innerText();
    await dlg.locator('button', { hasText: 'Yes, create them' }).click();
    out.reasonNeeded = await dlg.locator('.life-reason-s').innerText();
    out.reasonFocused = await page.evaluate(() => document.activeElement && document.activeElement.id);
    if (shot) await shoot(page, dlg, { path: shot + '-approve.png' });
    await dlg.locator('#app-confirm-r').fill('The import is not one the notebook needs.');
    await dlg.locator('button', { hasText: 'Yes, create them' }).click();
    await page.locator('.life-recorded').waitFor({ timeout: 60000 });
    out.recorded = await page.locator('.life-recorded').innerText();
    await chip('Dry run again').waitFor({ timeout: 180000 });

    // 3. the view again: approved, the audit log, two versions and their difference
    await page.locator('.care-card .life-open').first().click();
    v = await nextView(1);
    out.second = await v.innerText();
    out.secondStates = await v.locator('.life-prop').evaluateAll((ns) => ns.map((n) => n.dataset.rule + ':' + n.dataset.state));
    out.log = await v.locator('.life-log > li').allInnerTexts();
    out.pickers = await v.locator('.life-pick label').allInnerTexts();
    await v.locator('.life-pick button', { hasText: 'Show the difference' }).click();
    await v.locator('.life-diff pre').first().waitFor({ timeout: 30000 });
    out.versionDiff = await v.locator('.life-diff').innerText();
    await axe();
    await overflow('view again');
    if (shot) await shoot(page, v, { path: shot + '-approved.png' });

    // 4. Undo: its dry run, then the dialog naming the notebook
    await v.locator('li[data-rule="CC7"][data-state="approved"] .life-acts button', { hasText: 'Undo' }).click();
    await chip('Undo…').waitFor({ timeout: 60000 });
    out.undoDry = await page.locator('.app-msg.life-undo-dry').last().innerText();
    await chip('Undo…').click();
    const udlg = page.locator('dialog.app-dialog[open]');
    await udlg.waitFor({ timeout: 10000 });
    out.undoDialog = await udlg.innerText();
    await udlg.locator('button', { hasText: 'Yes, undo it' }).click();
    v = await nextView(2);
    out.undone = await v.innerText();
    out.undoneStates = await v.locator('.life-prop').evaluateAll((ns) => ns.map((n) => n.dataset.rule + ':' + n.dataset.state));

    // 5. Reject: the dialog that asks for the reason
    await v.locator('li[data-rule="CC7"][data-state="open"] .life-acts button', { hasText: 'Reject' }).click();
    const rdlg = page.locator('dialog.app-dialog[open]');
    await rdlg.waitFor({ timeout: 10000 });
    out.rejectDialog = await rdlg.innerText();
    await rdlg.locator('button', { hasText: 'Yes, reject it' }).click();
    out.rejectNeeded = await rdlg.locator('.life-reason-s').innerText();
    await rdlg.locator('#life-reject-r').fill('We take the import out ourselves.');
    await rdlg.locator('button', { hasText: 'Yes, reject it' }).click();
    v = await nextView(3);
    out.rejected = await v.innerText();
    out.rejectedStates = await v.locator('.life-prop').evaluateAll((ns) => ns.map((n) => n.dataset.rule + ':' + n.dataset.state));
    await axe();
    await overflow('rejected');
    if (shot) await shoot(page, v, { path: shot + '-rejected.png' });
    out.html = await page.content();
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('#app-log').innerText()).slice(-2500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
