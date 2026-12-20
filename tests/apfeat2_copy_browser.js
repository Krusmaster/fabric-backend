// APFEAT2 (3): "Copy definition" in /app's dry run, in Chromium (tests/test_apfeat2_copy.py runs AP2's hosted app with
// the synthetic SAP demo and an in-memory Fabric). Signed in as tests/ap2_app_browser.js does, then: the workspace, Next:
// Check, Next: Decide, Next: Dry run; the semantic model's "Show definition" is opened and copied (the clipboard read
// back), then the clipboard is made to refuse and the silver notebook's copy is pressed (the text is selected instead).
//
// Usage: node apfeat2_copy_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, names, copied, shown, status, word, wordLater, refused, selected, selectedOk, violations, ...}.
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
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme });
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 30000 });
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
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await idle();
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    await idle();
    const dry = page.locator('.app-msg.builder').last();
    out.names = await dry.locator('.app-copy').evaluateAll((ns) => ns.map((b) => b.textContent));
    const item = dry.locator('.app-item').nth(3);                       // the semantic model
    await item.locator('details summary', { hasText: 'Show definition' }).click();
    out.byRole = await item.getByRole('button', { name: /^Copy definition of demo_lh_model$/ }).count();
    await item.locator('.app-copy').click();
    await item.locator('.app-copy-s:not(:empty)').waitFor({ timeout: 5000 });
    out.copied = await page.evaluate(() => navigator.clipboard.readText());
    out.shown = await item.locator('.app-def').evaluate((p) => p.textContent);
    out.status = await item.locator('.app-copy-s').innerText();
    out.statusRole = await item.locator('.app-copy-s').getAttribute('role');
    out.word = await item.locator('.app-copy').textContent();
    out.minHeight = await item.locator('.app-copy').evaluate((b) => b.getBoundingClientRect().height);
    await settle(page); await page.evaluate(AXE);
    out.violations = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await item.scrollIntoViewIfNeeded();
      await item.screenshot({ path: path.join(shots, `APFEAT2-copy-${W}-${scheme}.png`) });
    }
    await page.waitForTimeout(2800);
    out.wordLater = await item.locator('.app-copy').textContent();
    // a browser that refuses: the text is selected and the line says so
    await page.evaluate(() => { navigator.clipboard.writeText = () => Promise.reject(new Error('no')); });
    const first = dry.locator('.app-item').nth(0);
    await first.locator('details summary', { hasText: 'Show definition' }).click();
    await first.locator('.app-copy').click();
    await first.locator('.app-copy-s:not(:empty)').waitFor({ timeout: 5000 });
    out.refused = await first.locator('.app-copy-s').innerText();
    out.selectedOk = await first.locator('.app-def').evaluate((p) => String(window.getSelection()) === p.textContent && document.activeElement === p);
  } catch (e) { await fail(e); }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
