// APPAR1: the status in /app's header, in Chromium (tests/test_appar1_status.py runs the hosted app on localhost with
// the synthetic SAP demo and AP2's in-memory Fabric, tests/test_ap2_browser.py's `served`). The sign-in takes AP1's real
// path; the chat is driven by its own buttons: the workspace, Next: Check, Next: Decide, one decision, Next: Dry run,
// Create ..., Yes, and verify_build's card. Then one answer that fails (the step endpoint answered by the test) and
// the status says Stopped.
//
// Usage: node appar1_status_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, phases: [[where, data-phase, words]], differs (verify_build's tile), overflow, violations}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], phases: [], overflow: 0, violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/500|Internal Server Error/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const record = async (where) => out.phases.push([where, await page.getAttribute('#app-phase', 'data-phase'),
    await page.locator('#app-phase').innerText()]);
  const snap = async (name) => { if (shot) await shoot(page, page.locator('.app-head'), { path: shot + '-' + name + '.png' }); };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await record('start');
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    await record('check');
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: ANSWER_MS });
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    await record('dry run');
    await snap('dry-run');
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 90000 });
    await record('read back');
    out.differs = await page.locator('.app-msg.verify .check-kpis li').evaluateAll((ns) => {
      const n = ns.find((li) => li.querySelector('.check-kpi-l').textContent === 'differ');
      return n ? Number(n.querySelector('.check-kpi-v').textContent) : null;
    });
    await snap('read-back');
    if (axePath) {
      await settle(page); await page.evaluate(fs.readFileSync(axePath, 'utf8'));
      out.violations = await page.evaluate(async () => {
        const x = await window.axe.run('.app-head', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
        return x.violations.map((v) => v.id);
      });
    }
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    // an answer that fails: the status says Stopped, in words
    await page.route('**/app/api/step', (r) => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ error: 'The capacity is paused.', kind: 'capacity' }) }));
    await chip('Start over').click();
    await page.locator('.app-msg.error').first().waitFor({ timeout: ANSWER_MS });
    await record('error');
    await snap('stopped');
    await page.unroute('**/app/api/step');
    await chip('Start over').click();
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await record('again');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
