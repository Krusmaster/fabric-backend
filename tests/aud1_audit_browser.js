// AUD1: the data audit in /app, in Chromium (tests/test_aud1_audit_browser.py runs AP2's hosted app on localhost with
// KRUSGRAPH_AUDIT on: the synthetic SAP demo and an in-memory Fabric). The sign-in takes AP1's real path.
// Walked: the audit opens first; "Try the sample shop" (one press) -> the map is drawn -> the result card; the card is
// measured (one screen, no scroll); "See the whole audit" -> the report, its two files read back from their Blob links;
// "Build from this audit" on the sample -> the sample's dry run (no request to /app/api/build). Then a reload, the
// workspace "demo" (the start tool chooses the rest), "Audit this data" -> the card on your own data, and "Build from
// this audit" -> today's dry run through /app/api/build. "Step by step" shows the chat. Presses and the time from the
// first press to the card are counted. axe-core runs on the audit at each stop.
//
// Usage: node aud1_audit_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme, acceptDownloads: true });
  const page = await context.newPage();
  const out = { errors: [], builds: [], audits: [], steps: 0, overflow: [], violations: [], presses: {}, ms: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (r.url().endsWith('/app/api/build')) out.builds.push(r.postData());
    if (r.url().endsWith('/app/api/audit')) out.audits.push(r.postData());
    if (r.url().endsWith('/app/api/step')) out.steps += 1;
  });
  const chip = (text) => page.locator('#audit-root .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + text + '$') }) }).first();
  const snap = async (name) => { if (shot) { await settle(page); await page.screenshot({ path: shot + '-' + name + '.png', fullPage: false }); } };
  const axe = async (where) => {
    if (!axePath) return;
    await settle(page);
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async () => {
      const x = await window.axe.run('#audit-root', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    });
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };
  const sideways = async (where) => out.overflow.push([where, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)]);
  const cardBox = () => page.evaluate(() => {
    const c = document.querySelector('.audit-card');
    const r = c.getBoundingClientRect();
    const hd = document.querySelector('.site-header');
    const under = hd && getComputedStyle(hd).position === 'sticky' ? hd.getBoundingClientRect().bottom : 0;
    return { top: r.top, under, bottom: r.bottom, height: r.height, inner: window.innerHeight, scroll: c.scrollHeight - c.clientHeight,
      sentences: [...c.querySelectorAll('.audit-said li')].map((n) => n.innerText), status: c.querySelector('.audit-status').innerText,
      build: [...c.querySelectorAll('.audit-build li')].map((n) => n.innerText.replace(/\s+/g, ' ')),
      buttons: [...c.querySelectorAll('.audit-btns .app-chip span')].map((n) => n.innerText),
      numbers: [...c.querySelectorAll('.audit-nums li')].map((n) => n.innerText.replace(/\s+/g, ' ')),
      small: [...c.querySelectorAll('.app-chip')].map((b) => b.getBoundingClientRect().height).filter((h) => h < 44).length,
      mapLabel: (c.querySelector('svg.audit-map') || { getAttribute: () => '' }).getAttribute('aria-label') };
  });

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    // ---- the sample shop
    await chip('Try the sample shop').waitFor({ timeout: ANSWER_MS });
    out.auditFirst = await page.evaluate(() => document.querySelector('.app-wrap').classList.contains('audit-mode'));
    out.chatShown = await page.locator('.app-chat').isVisible();
    out.whereText = await page.locator('.audit-where').innerText();
    await axe('where');
    await snap('where');
    let t0 = Date.now();
    await chip('Try the sample shop').click();
    out.presses.sample = 1;
    await page.locator('.audit-reading svg.audit-map').waitFor({ timeout: ANSWER_MS });
    out.readingText = await page.locator('.audit-reading').innerText();
    await page.locator('.audit-card').waitFor({ timeout: ANSWER_MS });
    out.ms.sample = Date.now() - t0;
    await settle(page);
    out.sampleCard = await cardBox();
    out.sampleProgress = await page.locator('.audit-progress').evaluate((n) => n.textContent).catch(() => '');
    await axe('card');
    await sideways('card');
    await snap('card');

    await chip('See the whole audit').click();
    await page.locator('.audit-report').waitFor({ timeout: 5000 });
    out.reportText = await page.locator('.audit-report').innerText();
    out.reportHeads = await page.locator('.audit-report h3').allInnerTexts();
    out.files = {};
    for (const a of await page.locator('.audit-actions a[download]').all()) {
      const [dl] = await Promise.all([page.waitForEvent('download'), a.click()]);
      out.files[dl.suggestedFilename()] = fs.readFileSync(await dl.path(), 'utf8');
    }
    await page.locator('.audit-rule summary').first().click();
    await axe('report');
    await sideways('report');
    await snap('report');
    await page.emulateMedia({ media: 'print' });
    out.print = await page.evaluate(() => ({
      report: !!document.querySelector('.audit-report') && getComputedStyle(document.querySelector('.audit-report-box')).display !== 'none',
      card: getComputedStyle(document.querySelector('.audit-card-box')).display, chat: getComputedStyle(document.querySelector('.app-chat')).display,
      header: getComputedStyle(document.querySelector('header')).display }));
    await page.emulateMedia({ media: 'screen' });

    await chip('Build from this audit').click();
    await page.locator('.audit-dry .app-items li').first().waitFor({ timeout: ANSWER_MS });
    out.sampleDry = await page.locator('.audit-dry').innerText();
    out.buildsOnSample = out.builds.length;
    await axe('sample dry run');
    out.pageText = await page.locator('#audit-root').innerText();

    // ---- your own data
    await page.goto(origin + '/app');
    await chip('demo').waitFor({ timeout: ANSWER_MS });
    t0 = Date.now();
    await chip('demo').click();
    await chip('Audit this data').waitFor({ timeout: ANSWER_MS });
    out.pathText = await page.locator('.audit-path').innerText();
    await axe('chosen');
    await chip('Audit this data').click();
    out.presses.own = 2;
    await page.locator('.audit-card').waitFor({ timeout: ANSWER_MS });
    out.ms.own = Date.now() - t0;
    await settle(page);
    out.ownCard = await cardBox();
    await axe('own card');
    await sideways('own card');
    await snap('own-card');
    await chip('Build from this audit').click();
    await page.locator('.audit-dry .app-items li').first().waitFor({ timeout: ANSWER_MS });
    out.ownDry = await page.locator('.audit-dry').innerText();
    await axe('own dry run');
    await sideways('own dry run');
    await snap('own-dry');
    out.pageText += '\n' + await page.locator('#audit-root').innerText();

    await page.locator('.audit-modes button', { hasText: 'Step by step' }).click();
    out.chatAfter = await page.locator('.app-chat').isVisible();
    out.auditAfter = await page.locator('#audit-root').isVisible();
  } catch (e) {
    out.fatal = String(e && e.stack || e).slice(0, 1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
