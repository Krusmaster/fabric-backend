// APTEST1: /app when an answer fails, at each kind of call, in Chromium (tests/test_aptest1_errors_browser.py runs AP2's
// hosted app: the synthetic SAP demo and an in-memory Fabric). Each failure is planted with page.route on one request,
// once, and the walk then takes the page's own way on:
//   check      the step call does not reach the server (aborted)           -> "Krusgraph could not be reached.", Try again
//   decide     recording a decision answers an error                        -> "That did not finish.", Try again
//   places     "Change where to build" answers a 500 with a JSON error       -> Try again, Back to Decide
//   create     every item's create answers an error                         -> "Not written", 0 of 6, Not created
//   verify     reading back answers a 502 page that is not JSON             -> "Reading back did not finish.", Try again
// At each stopped state, once the page has settled (tests/app_settle.js): the status in the header, the error bubble's
// words, the buttons offered, where the focus is, no busy line left, nothing sideways, and axe-core on the page.
//
// Usage: node aptest1_errors_browser.js <origin> <width> <height> <scheme> <axe.min.js> <shot prefix or "">
// Prints JSON {errors, states: [{where, phase, words, error, buttons, focus, busy, overflow, axe}], ...}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], states: [], requests: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  // the planted failures show in the console as failed loads; anything else is an error of the page
  page.on('console', (m) => { if (m.type() === 'error' && !/status of (500|502)|ERR_FAILED/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (r.method() !== 'POST' || !/\/app\/api\//.test(r.url())) return;
    let b = {};
    try { b = JSON.parse(r.postData() || '{}'); } catch (e) { /* not JSON */ }
    out.requests.push(r.url().replace(/^.*\/app\/api\//, '') + ':' + (b.action || (b.decide ? 'decide' : b.step) || '-'));
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: ANSWER_MS });

  // fail the next request to <url> whose body matches <test>, once, with <how> (a route.fulfill body or 'abort')
  async function failOnce(url, test, how) {
    let done = false;
    const handler = (route) => {
      let b = {};
      try { b = JSON.parse(route.request().postData() || '{}'); } catch (e) { /* not JSON */ }
      if (done || !test(b)) return route.continue();
      done = true;
      return how === 'abort' ? route.abort('failed') : route.fulfill(how);
    };
    await page.route(url, handler);
    return async () => { await page.unroute(url, handler); return done; };
  }
  async function stopped(where) {
    await chip('Try again').waitFor({ timeout: ANSWER_MS });
    await idle();
    await settle(page);
    const s = await page.evaluate(() => {
      const a = document.activeElement;
      const errs = document.querySelectorAll('#app-log .app-msg.error');
      return {
        phase: document.getElementById('app-phase').getAttribute('data-phase'),
        words: document.querySelector('#app-phase .app-phase-w').textContent,
        error: errs.length ? errs[errs.length - 1].querySelector('.app-bub').innerText : '',
        errorIsLast: !!document.querySelector('#app-log > li:last-child.app-msg.error'),
        buttons: [...document.querySelectorAll('#app-input .app-chip')].map((n) => (n.querySelector('span') || n).textContent),
        focus: a && a.closest('#app-input') ? (a.querySelector('span') || a).textContent : (a ? a.tagName : ''),
        busy: document.querySelectorAll('#app-log .app-busy').length,
        overflow: document.documentElement.scrollWidth - window.innerWidth,
        disabled: [...document.querySelectorAll('#app-input button')].filter((b) => b.disabled).length,
      };
    });
    await page.evaluate(AXE);
    s.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    s.where = where;
    out.states.push(s);
    if (shot) await shoot(page, page, { path: shot + '-' + where + '.png' });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });

    // check: the call never reaches the server
    let off = await failOnce('**/app/api/step', (b) => b.step === 'check', 'abort');
    await chip('Next: Check').click();
    await stopped('check');
    out.checkPlanted = await off();
    await chip('Try again').click();
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.afterCheck = await page.getAttribute('#app-phase', 'data-phase');

    // decide: recording the decision answers an error
    await chip('Next: Decide').click();
    await page.locator('#app-log > li:last-child .app-dec').first().waitFor({ timeout: ANSWER_MS });
    off = await failOnce('**/app/api/step', (b) => !!b.decide, { status: 200, contentType: 'application/json',
      body: JSON.stringify({ error: 'The capacity is paused.', kind: 'capacity', hint: 'Resume the capacity in Fabric, then try again.' }) });
    await page.locator('#app-log > li:last-child .app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).first().click();
    await stopped('decide');
    out.decidePlanted = await off();
    out.decideBusyWords = await page.locator('#app-log .app-msg.thinker .app-bub > p:first-of-type').allInnerTexts();
    await chip('Try again').click();
    await page.locator('#app-log > li:last-child .app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    out.decidedAfter = await page.locator('#app-log > li:last-child .app-badge.mine').allInnerTexts();

    // places: a 500 with a JSON error
    await chip('Next: Dry run').click();
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    off = await failOnce('**/app/api/build', (b) => b.action === 'places', { status: 500, contentType: 'application/json',
      body: JSON.stringify({ error: 'Fabric did not list the workspaces.', kind: 'server' }) });
    await chip('Change where to build').click();
    await stopped('places');
    out.placesPlanted = await off();
    await chip('Try again').click();
    await named('demo').waitFor({ timeout: ANSWER_MS });
    out.placesAfter = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).textContent));
    await named('demo').click();                         // the source's workspace: a fresh dry run
    await chip('Create these').waitFor({ timeout: ANSWER_MS });

    // create: every item's create answers an error -> nothing written, Not created
    const createErr = { status: 200, contentType: 'application/json',
      body: JSON.stringify({ error: 'Fabric refused the item.', kind: 'no_access', hint: 'Ask for Contributor on the workspace.' }) };
    const onCreate = (route) => {
      let b = {};
      try { b = JSON.parse(route.request().postData() || '{}'); } catch (e) { /* not JSON */ }
      return b.action === 'create' ? route.fulfill(createErr) : route.continue();
    };
    await page.route('**/app/api/build', onCreate);
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await chip('Dry run again').waitFor({ timeout: ANSWER_MS });
    await idle();
    await settle(page);
    await page.unroute('**/app/api/build', onCreate);
    out.notCreated = await page.evaluate(() => ({
      phase: document.getElementById('app-phase').getAttribute('data-phase'),
      words: document.querySelector('#app-phase .app-phase-w').textContent,
      badges: [...document.querySelectorAll('#app-log > li:nth-last-child(2) .app-item .app-badge')].map((n) => n.textContent),
      itemWords: [...document.querySelectorAll('#app-log > li:nth-last-child(2) .app-item p')].map((n) => n.textContent),
      status: (document.querySelector('#app-log > li:nth-last-child(2) .app-status') || {}).textContent,
      last: document.querySelector('#app-log > li:last-child .app-bub').innerText,
      buttons: [...document.querySelectorAll('#app-input .app-chip')].map((n) => (n.querySelector('span') || n).textContent),
      busy: document.querySelectorAll('#app-log .app-busy').length,
      overflow: document.documentElement.scrollWidth - window.innerWidth,
    }));
    out.verifyAfterNotCreated = out.requests.filter((r) => r === 'build:verify').length;
    if (shot) await shoot(page, page, { path: shot + '-not-created.png' });

    // verify: a 502 page that is not JSON, then Try again reads back
    await chip('Dry run again').click();
    await chip('Create these').waitFor({ timeout: ANSWER_MS });
    off = await failOnce('**/app/api/build', (b) => b.action === 'verify', { status: 502, contentType: 'text/html',
      body: '<html><body>502 Bad Gateway</body></html>' });
    await chip('Create these').click();
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 10000 });
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await stopped('verify');
    out.verifyPlanted = await off();
    out.verifyBusyWords = await page.locator('#app-log .app-msg.thinker .app-bub > p:first-of-type').allInnerTexts();
    await chip('Try again').click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await chip('Start over').waitFor({ timeout: ANSWER_MS });
    out.afterVerify = await page.getAttribute('#app-phase', 'data-phase');
    out.creates = out.requests.filter((r) => r === 'build:create').length;
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
