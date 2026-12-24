// FD1: "Use it in Foundry" in /app, in Chromium (tests/test_fd1_foundry_browser.py runs AP2's hosted app with the
// synthetic SAP demo and the in-memory Fabric). Signed in as tests/ap2_app_browser.js does. Path "built": the workspace,
// Next: Check, Next: Decide, Next: Dry run, Create these ..., Yes, the read-back, then "Use it in Foundry". Path
// "sample": Try the sample, Next: Decide, Next: Dry run, then "Use it in Foundry". At the card: its text, where the focus
// is, Tab to the instruction text's copy button and Enter (the clipboard read back), axe-core, no sideways scroll, the
// height of its buttons and links.
//
// Usage: node fd1_foundry_browser.js <origin> <width> <height> <scheme> <axe.min.js> <built|sample> [shots dir]
// Prints JSON {errors, card, sample, focus, tabbed, copied, instruction, ids, items, links, buttons, violations, ...}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, which, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme });
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin });
  const page = await context.newPage();
  const out = { errors: [], builds: 0 };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.url().endsWith('/app/api/build')) out.builds += 1; });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const labels = () => page.locator('#app-input .app-chips .app-chip').evaluateAll((ns) => ns.map((n) => (n.querySelector('span') || n).innerText));
  const fail = async (e) => { throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2500)); };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    if (which === 'sample') {
      await named('Try the sample').waitFor({ timeout: ANSWER_MS });
      await named('Try the sample').click();
      await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
      await chip('Next: Decide').click();
      await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
      await chip('Next: Dry run').click();
      await page.locator('ul[aria-label="What the dry run on the sample shop names"]').last().waitFor({ timeout: ANSWER_MS });
      await named('Use it in Foundry').waitFor({ timeout: 5000 });
    } else {
      await named('demo').waitFor({ timeout: ANSWER_MS });
      await named('demo').click();
      await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
      await chip('Next: Check').click();
      await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
      await chip('Next: Decide').click();
      await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
      await chip('Next: Dry run').click();
      await page.locator('.app-target').first().waitFor({ timeout: ANSWER_MS });
      await chip('Create these').click();
      await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
      await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
      await page.locator('.app-msg.verify').waitFor({ timeout: 90000 });
      await named('Use it in Foundry').waitFor({ timeout: 10000 });
    }
    out.before = await labels();
    // the keyboard: the chip is pressed with Enter
    await named('Use it in Foundry').focus();
    await page.keyboard.press('Enter');
    const card = page.locator('.app-msg.foundry .app-fdy').last();
    await card.waitFor({ timeout: 5000 });
    await settle(page);
    out.focus = await page.evaluate(() => { const a = document.activeElement; return a ? a.tagName + ':' + a.textContent : ''; });
    out.card = await card.innerText();
    out.sample = await card.locator('.app-sample-note').count();
    out.label = await card.evaluate((s) => document.getElementById(s.getAttribute('aria-labelledby')).textContent);
    out.items = await card.locator('.app-fdy-items li strong').evaluateAll((ns) => ns.map((n) => n.textContent));
    out.ids = await card.locator('pre.app-def').nth(0).textContent();
    out.instruction = await card.locator('pre.app-def').nth(1).textContent();
    out.steps = await card.locator('ol.app-next li').count();
    out.links = await card.locator('.app-links a').evaluateAll((ns) => ns.map((a) => [a.getAttribute('href'), a.getAttribute('target'), a.getAttribute('rel')]));
    out.after = await labels();
    // Tab from the heading: the first stop is the names-and-ids copy button, then its text, then the instruction's copy
    const stops = [];
    for (let i = 0; i < 3; i++) {
      await page.keyboard.press('Tab');
      stops.push(await page.evaluate(() => { const a = document.activeElement; return a ? a.tagName + ':' + (a.getAttribute('aria-label') || a.textContent) : ''; }));
    }
    out.tabbed = stops;
    await page.keyboard.press('Enter');
    await card.locator('.app-copy-s:not(:empty)').last().waitFor({ timeout: 5000 });
    out.copied = await page.evaluate(() => navigator.clipboard.readText());
    out.copyStatus = await card.locator('.app-copy-s').nth(1).innerText();
    out.minHeight = await card.locator('.app-copy, .app-links a').evaluateAll((ns) => Math.min(...ns.map((n) => n.getBoundingClientRect().height)));
    await settle(page); await page.evaluate(AXE);
    out.violations = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await card.screenshot({ path: path.join(shots, `FD1-${which}-${W}-${scheme}.png`) });
    }
  } catch (e) { await fail(e); }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
