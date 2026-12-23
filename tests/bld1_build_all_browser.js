// BLD1: the build screen in /app, in Chromium (tests/test_bld1_build_all.py runs the hosted app on localhost with
// KRUSGRAPH_BUILD_ALL on, the synthetic SAP demo and the in-memory Fabric of tests/ap2_support.py).
// Walked: the workspace, Next: Check; window.KrusgraphBuildAll.open (as the audit report would) with the decision still
// open, so the screen lists it under "Left out until you decide"; then Next: Decide, Accept with quarantine, Next: Dry
// run; "Build from this audit" at the end of the dry run's bubble; the screen (every item ticked, the lines before the
// button); untick the semantic model (the report goes with it); Create's confirm dialog; Yes, create them; the
// read-back; Get the receipt (two links). axe-core (the pinned copy) on each screen, on the dialog and at the end, the
// page's and the screen's sideways overflow, the smallest target.
//
// Usage: node bld1_build_all_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  async function axe() {
    await settle(page);
    await page.evaluate(AXE);
    const got = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.axe.push(...got);
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: ANSWER_MS });
    await chip('Next: Check').click({ timeout: ANSWER_MS });
    await page.locator('.check-kpis').first().waitFor({ timeout: ANSWER_MS });
    // from another place (the audit report), with the decision still open: the screen lists it
    await page.evaluate(() => window.KrusgraphBuildAll.open({ workspace: 'demo', source: 'demo_lh', schema: 'dbo' }));
    const first = page.locator('#app-log > li.ball-screen').last();
    await first.waitFor({ timeout: ANSWER_MS });
    out.held = await first.locator('.ball-held li strong').allTextContents();
    out.firstTicked = await first.locator('.ball-item input[type=checkbox]:checked').count();
    await settle(page);
    if (shot) await shoot(page, first, { path: shot + '-held.png' });
    await axe();
    // then the path: Decide, Accept with quarantine, the dry run, and the button at the end of its bubble
    await chip('Next: Decide').click({ timeout: ANSWER_MS });
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click({ timeout: ANSWER_MS });
    const dryLi = page.locator('#app-log > li.app-msg.builder', { has: page.locator('ul.app-items[aria-label="What the dry run would write"]') }).last();
    const offer = dryLi.locator('.ball-offer button');
    await offer.waitFor({ timeout: ANSWER_MS });
    out.offer = (await offer.textContent()).trim();
    await offer.click();
    const scr = page.locator('#app-log > li.ball-screen').last();
    await page.waitForFunction(() => document.querySelectorAll('li.ball-screen').length === 2, null, { timeout: ANSWER_MS });
    const go = scr.locator('.ball-row button.primary');
    out.heldAfter = await scr.locator('.ball-held p').allTextContents();
    out.kinds = await scr.locator('.ball-item').evaluateAll((ns) => ns.map((n) => n.getAttribute('data-kind')));
    out.ticked = await scr.locator('.ball-item').evaluateAll((ns) => ns.filter((n) => { const c = n.querySelector('input[type=checkbox]'); return c && c.checked; }).map((n) => n.getAttribute('data-kind')));
    out.experimental = await scr.locator('.app-badge.ball-exp').count();
    out.before = await scr.locator('.ball-before li').allTextContents();
    out.focusOnScreen = await page.evaluate(() => (document.activeElement || {}).className || '');
    await settle(page);
    if (shot) await shoot(page, scr, { path: shot + '-screen.png' });
    await axe();
    out.screenOverflow = await scr.evaluate((li) => Math.max.apply(null, Array.from(li.querySelectorAll('*')).filter((n) => !n.closest('pre')).map((n) => n.getBoundingClientRect().right)) - li.getBoundingClientRect().right);
    out.targetMin = await scr.evaluate((li) => Math.min.apply(null, Array.from(li.querySelectorAll('.app-chip, .ball-tick')).filter((n) => n.offsetParent).map((n) => n.getBoundingClientRect().height)));
    // untick the semantic model: the report goes with it, and the button says the new count once the server agrees
    await scr.locator('.ball-item[data-kind="semantic_model"] input[type=checkbox]').uncheck();
    await page.waitForFunction((n) => /these 6 items/.test(((document.querySelectorAll('li.ball-screen .ball-row button.primary')[1]) || {}).textContent || '') && !document.querySelectorAll('li.ball-screen .ball-row button.primary')[1].disabled, null, { timeout: ANSWER_MS });
    out.button = (await go.textContent()).trim();
    out.reportDisabled = await scr.locator('.ball-item[data-kind="report"] input[type=checkbox]').isDisabled();
    await go.click();
    const dlg = page.locator('dialog.app-dialog[open]');
    await dlg.waitFor({ timeout: 5000 });
    out.dialog = (await dlg.locator('h2').textContent()).trim();
    out.dialogNames = await dlg.locator('.app-confirm-list strong').allTextContents();
    out.yes = (await dlg.locator('button.primary').textContent()).trim();
    await axe();
    await dlg.locator('button.primary').click();
    const ver = page.locator('#app-log > li.ball-verify').last();
    await ver.waitFor({ timeout: 120000 });
    await ver.locator('button', { hasText: 'Get the receipt' }).click();
    await ver.locator('.app-saves a').first().waitFor({ timeout: ANSWER_MS });
    out.receipt = (await ver.locator('.app-saves a').allTextContents()).map((x) => x.trim());
    await settle(page);
    if (shot) await shoot(page, ver, { path: shot + '-receipt.png' });
    await axe();
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
