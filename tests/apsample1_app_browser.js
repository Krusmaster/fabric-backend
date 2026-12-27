// APSAMPLE1: "Try the sample" in /app, in Chromium (tests/test_apsample1_browser.py runs AP2's hosted app on localhost
// with the synthetic SAP demo and AP2's in-memory Fabric). The sign-in takes AP1's real path. Walked: the first step
// offers "Try the sample" next to the workspaces; the sample's Check, one decision (Accept), Next: Dry run; on the
// shop's dry run Create is not available and says why; a reload offers "Continue with the sample shop", which comes
// back to the shop in its mode; "Use my own Fabric" goes back to the workspaces. The mode pill is read at each stop, and
// every request to the build endpoint (/app/api/build) is counted: none may be made on the sample.
//
// Usage: node apsample1_app_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, modes: [[where, data-mode, words]], firstButtons, legend, checkText, dryText, createChip,
//   dryButtons, afterReload, resumedText, mineButtons, afterMineReload, builds, steps, overflow, violations}.
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], modes: [], builds: 0, steps: [], overflow: 0, violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (r.url().endsWith('/app/api/build')) out.builds += 1;
    if (r.url().endsWith('/app/api/step')) out.steps.push(r.postData());
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const labels = () => page.locator('#app-input .app-chips .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));
  const record = async (where) => out.modes.push([where, await page.getAttribute('#app-mode', 'data-mode'),
    await page.locator('#app-mode .app-mode-w').innerText()]);
  const snap = async (name) => { if (shot) await page.screenshot({ path: shot + '-' + name + '.png', fullPage: false }); };
  const axe = async (where) => {
    if (!axePath) return;
    // the newest bubbles rise in from opacity .3; let every finite animation end before axe reads the colours
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async () => {
      const x = await window.axe.run('.app-wrap', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    });
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('Try the sample').waitFor({ timeout: 20000 });
    await record('start');
    out.firstButtons = await labels();
    out.legend = await page.locator('#app-input legend').first().innerText();
    out.apartLegend = await page.locator('#app-input fieldset.app-apart legend').innerText();   // APPGAP3 (d6)
    out.apartButtons = await page.locator('#app-input fieldset.app-apart .app-chip span').allInnerTexts();
    await axe('start');
    await snap('start');

    await named('Try the sample').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await record('check');
    out.checkText = await page.locator('#app-log').innerText();
    out.checkButtons = await labels();
    await axe('check');
    await snap('check');

    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await record('decide');
    await page.locator('.app-dec-opts .app-chip', { hasText: /^Accept/ }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await chip('Next: Dry run').click();
    // the Decide step offers "Use my own Fabric" too: wait for the dry run's own list and its Create chip
    await page.locator('ul[aria-label="What the dry run on the sample shop names"]').last().waitFor({ timeout: 30000 });
    await named('Create').waitFor({ timeout: 5000 });
    await record('dry run');
    out.phase = await page.getAttribute('#app-phase', 'data-phase');
    out.dryText = await page.locator('#app-log li.app-msg:last-child').innerText();
    out.dryButtons = await labels();
    out.createChip = await named('Create').evaluate((n) => ({ disabled: n.disabled, title: n.title, text: n.innerText }));
    await axe('dry run');
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await snap('dry-run');
    if (shot) await page.locator('#app-input').screenshot({ path: shot + '-dry-run-buttons.png' });

    await page.reload();
    await chip('Continue with the sample shop').waitFor({ timeout: 20000 });
    await record('reload');
    out.afterReload = await labels();
    out.resumePrimary = await page.locator('#app-input .app-chip').first().evaluate((n) => n.classList.contains('primary'));
    await chip('Continue with the sample shop').click();
    await named('Create').waitFor({ timeout: 30000 });
    await record('resumed');
    out.resumedText = await page.locator('#app-log li.app-msg:last-child').innerText();
    await snap('resumed');

    await chip('Use my own Fabric').click();
    await named('demo').waitFor({ timeout: 20000 });
    await record('mine');
    out.mineButtons = await labels();
    await page.reload();
    await named('demo').waitFor({ timeout: 20000 });
    out.afterMineReload = await labels();
    await record('mine reload');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
