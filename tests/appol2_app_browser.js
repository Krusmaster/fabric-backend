// APPOL2: four rough spots of /app's chat, in Chromium (tests/test_appol2_app_browser.py runs the hosted app with AP3's
// data product in an in-memory Fabric, as tests/test_ap3_care_browser.py does). Walked: the "Since last time" report,
// Update the build in place (the caretaker's dry run), Back to Decide, one decision, Decide's "Next: Dry run" (its first
// answer is a 502 with an HTML body, planted with page.route), Try again. Every dry run's request body is recorded.
//
// Usage: node appol2_app_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, dryRuns, busyAfterCare, busyLeft, cards, error, busyAfterError, violations, overflow}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], dryRuns: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/status of 502/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (!r.url().endsWith('/app/api/build') || r.method() !== 'POST') return;
    try { const b = JSON.parse(r.postData() || '{}'); if (b.action === 'dry_run') out.dryRuns.push(b); } catch (e) { /* not ours */ }
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const busyLines = () => page.locator('#app-log .app-msg.builder .app-bub > p:first-of-type').allInnerTexts();

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await chip('Start something new').waitFor({ timeout: 60000 });
    await chip('Update the build in place').click();
    await chip('Create these').waitFor({ timeout: 60000 });
    out.busyAfterCare = await busyLines();

    await chip('Back to Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.waitForTimeout(300);
    const live = page.locator('#app-log > li:last-child .app-dec-opts button:not([disabled])').first();
    out.decided = (await live.locator('span').innerText());
    await live.click();
    await page.locator('#app-log .app-msg', { hasText: 'Recorded your decision' }).waitFor({ timeout: ANSWER_MS });
    await page.locator('#app-log > li:last-child .app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.waitForTimeout(300);
    out.cards = await page.evaluate(() => [...document.querySelectorAll('#app-log .app-dec')].map((sec) => {
      const opts = sec.querySelector('.app-dec-opts');
      const note = opts && opts.getAttribute('aria-describedby') ? document.getElementById(opts.getAttribute('aria-describedby')) : null;
      return { newest: !!sec.closest('#app-log > li:last-child'), superseded: sec.classList.contains('superseded'),
        enabled: [...sec.querySelectorAll('.app-dec-opts button')].filter((b) => !b.disabled).length,
        ariaDisabled: [...sec.querySelectorAll('.app-dec-opts button')].filter((b) => b.getAttribute('aria-disabled') === 'true').length,
        buttons: sec.querySelectorAll('.app-dec-opts button').length, note: note ? note.textContent : '' };
    }));
    // a stale card's button does nothing: no new request, no new bubble
    const before = await page.locator('#app-log > li').count();
    await page.locator('#app-log .app-dec.superseded .app-dec-opts button').first().click({ force: true }).catch(() => {});
    await page.waitForTimeout(500);
    out.staleClickAdded = (await page.locator('#app-log > li').count()) - before;

    let failedOnce = false;
    await page.route('**/app/api/build', (route) => {
      const b = JSON.parse(route.request().postData() || '{}');
      if (b.action === 'dry_run' && !failedOnce) {
        failedOnce = true;
        return route.fulfill({ status: 502, contentType: 'text/html', body: '<html><body>502 Bad Gateway</body></html>' });
      }
      return route.continue();
    });
    await chip('Dry run').click();
    await chip('Try again').waitFor({ timeout: ANSWER_MS });
    out.error = await page.locator('#app-log .app-msg.error').last().innerText();
    out.busyAfterError = await busyLines();
    if (shot) await shoot(page, page, { path: shot + '-error.png', fullPage: false });
    await chip('Try again').click();
    await chip('Create these').waitFor({ timeout: 60000 });
    out.busyLeft = await page.locator('#app-log .app-busy').count();
    if (axePath) {
      // the newest bubble rises in from opacity .3; let every animation in the log end before axe reads the colours
      await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
      await settle(page); await page.evaluate(fs.readFileSync(axePath, 'utf8'));
      out.violations = await page.evaluate(async () => {
        const x = await window.axe.run('#app-log', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
        return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(', '));
      });
    } else out.violations = [];
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) {
      const old = page.locator('#app-log .app-dec.superseded').first();
      await old.scrollIntoViewIfNeeded();
      await shoot(page, old, { path: shot + '-superseded.png' });
    }
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
