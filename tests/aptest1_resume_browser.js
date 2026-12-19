// APTEST1: /app opened again (a reload) at each step of the path, in Chromium (tests/test_aptest1_resume_browser.py
// runs AP2's hosted app: the synthetic SAP demo and an in-memory Fabric). Walked: the workspace, a source chosen,
// Next: Check, Next: Decide, one decision, Next: Dry run, Create -> Yes and verify_build. After each step the page is
// reloaded and what it offers is recorded: the status in the header, the first buttons, whether "Continue with ..."
// leads; then the path is taken up again from there (Continue, then the buttons back to the step) and what the server
// kept is recorded: the decision taken, the dry run's target and items. A reload never repeats a write: the requests
// sent by each reload are recorded too.
//
// Usage: node aptest1_resume_browser.js <origin> <width> <height> <scheme>
// Prints JSON {errors, steps: [{where, phase, buttons, primary, sent, ...}], ...}.
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], steps: [], writes: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  let sent = [];
  page.on('request', (r) => {
    if (r.method() !== 'POST' || !/\/app\/api\//.test(r.url())) return;
    let b = {};
    try { b = JSON.parse(r.postData() || '{}'); } catch (e) { /* not JSON */ }
    const what = r.url().replace(/^.*\/app\/api\//, '') + ':' + (b.action || b.step || (b.decide ? 'decide' : '') || '-');
    sent.push(what);
    if (/build:(confirm|create)/.test(what)) out.writes.push(what);
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const labels = () => page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true' &&
    document.querySelector('#app-input .app-chip'), null, { timeout: ANSWER_MS });

  // reload, wait for the first step, record what the page offers
  async function reload(where) {
    sent = [];
    await page.reload();
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: ANSWER_MS });
    await idle();
    await settle(page);
    const step = {
      where,
      phase: await page.getAttribute('#app-phase', 'data-phase'),
      buttons: await labels(),
      primary: await page.locator('#app-input .app-chip').first().evaluate((n) => n.classList.contains('primary')),
      bubbles: await page.locator('#app-log > li').count(),
      since: await page.locator('.care-card').count(),
      overflow: await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
    };
    step.sent = sent.slice();
    out.steps.push(step);
    return step;
  }
  // from the first step back to Decide: Continue with the place last checked, then Next: Decide
  async function backToDecide() {
    await page.locator('#app-input .app-chip').first().click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    await chip('Next: Decide').click();
    await page.locator('#app-log > li:last-child .app-dec').first().waitFor({ timeout: ANSWER_MS });
    await idle();
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await reload('workspace');

    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
    await reload('chosen');                              // nothing checked yet: nothing to continue with

    await named('demo').click();
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.checked = await page.locator('#app-log .check-kpis').last().innerText();
    await reload('check');
    await page.locator('#app-input .app-chip').first().click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.checkedAgain = await page.locator('#app-log .check-kpis').last().innerText();

    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    out.openBefore = await page.locator('#app-log > li:last-child .app-dec:not(.decided)').count();
    await reload('decide');
    await backToDecide();
    out.openAfter = await page.locator('#app-log > li:last-child .app-dec:not(.decided)').count();

    await page.locator('#app-log > li:last-child .app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).first().click();
    await page.locator('#app-log > li:last-child .app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    out.decided = await page.locator('#app-log > li:last-child .app-badge.mine').allInnerTexts();
    await reload('decided');
    await backToDecide();
    out.decidedAfter = await page.locator('#app-log > li:last-child .app-badge.mine').allInnerTexts();

    await chip('Next: Dry run').click();
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    const dry = async () => ({ target: await page.locator('.app-target').last().innerText(),
      items: await page.locator('.app-msg.builder').last().locator('.app-item-h strong').allInnerTexts() });
    out.dry = await dry();
    await reload('dry-run');
    await backToDecide();
    await chip('Next: Dry run').click();
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    out.dryAfter = await dry();

    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await chip('Start over').waitFor({ timeout: ANSWER_MS });
    out.writesBuilt = out.writes.length;
    await reload('verified');
    await page.waitForTimeout(1500);                    // a late request of the reload would be counted below
    out.writesAfter = out.writes.length;
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
