// APFEAT2: "Download the review file" in /app, in Chromium (tests/test_apfeat2_review_file.py runs AP2's hosted app with
// the synthetic SAP demo and an in-memory Fabric). Signed in as tests/ap2_app_browser.js does, then: the workspace,
// Next: Check (the chip is offered), Next: Decide (offered), Accept with quarantine, Next: Dry run (offered), Download
// the review file -> two links; each is clicked and its download read back.
//
// Usage: node apfeat2_review_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, offered, downloads: [{name, text}], focus, chipsAfter, violations, overflow, saveMin, html}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle } = require('./app_settle');
const [origin, width, height, scheme, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, acceptDownloads: true });
  const page = await context.newPage();
  const out = { errors: [], offered: {}, downloads: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 30000 });
  const offered = async () => (await page.locator('#app-input .app-chip', { hasText: 'Download the review file' }).count()) === 1;
  const fail = async (e) => { throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2500)); };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: 15000 });
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: 15000 });
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await idle();
    out.offered.check = await offered();
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await idle();
    out.offered.decide = await offered();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await idle();
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    await idle();
    out.offered.dry_run = await offered();
    await chip('Download the review file').click();
    await page.locator('.app-msg.review-file a.app-save').first().waitFor({ timeout: 30000 });
    await idle();
    out.focus = await page.evaluate(() => (document.activeElement && document.activeElement.textContent) || '');
    out.chipsAfter = await page.locator('#app-input .app-chip span').allInnerTexts();
    const links = page.locator('.app-msg.review-file a.app-save');
    for (let i = 0; i < await links.count(); i++) {
      const [dl] = await Promise.all([page.waitForEvent('download'), links.nth(i).click()]);
      const file = await dl.path();
      out.downloads.push({ name: dl.suggestedFilename(), text: fs.readFileSync(file, 'utf8') });
    }
    out.saveMin = await links.evaluateAll((ns) => Math.min(...ns.map((n) => n.getBoundingClientRect().height)));
    await settle(page); await page.evaluate(AXE);
    out.violations = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.html = await page.content();
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      const bub = page.locator('.app-msg.review-file').last();
      await bub.scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(shots, `APFEAT2-review-file-${W}-${scheme}.png`) });
    }
  } catch (e) { await fail(e); }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
