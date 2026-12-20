// APFEAT2 (2): "Your choices so far" in /app, in Chromium (tests/test_apfeat2_sofar.py runs AP2's hosted app with the
// synthetic SAP demo and an in-memory Fabric). Signed in as tests/ap2_app_browser.js does, then: the workspace, Next:
// Check, Next: Decide, Accept with quarantine, Next: Dry run; the folded list is opened and read; then each Change is
// pressed in turn and the step it brings back is read (the legend of the buttons, or the decision card).
//
// Usage: node apfeat2_sofar_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, early, rows, names, changes: {what: legend}, violations, overflow, minHeight, html}.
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
  const page = await context.newPage();
  const out = { errors: [], changes: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 30000 });
  const rows = () => page.locator('#app-sofar .app-sofar-l li').evaluateAll((ns) => ns.map((n) => [n.querySelector('.app-sofar-k').textContent, n.querySelector('.app-sofar-v').textContent]));
  const legend = () => page.locator('#app-input legend').first().innerText();
  const fail = async (e) => { throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2500)); };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: 15000 });
    out.before = await page.evaluate(() => { const d = document.getElementById('app-sofar'); return d ? !d.hidden : false; });
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: 15000 });
    await idle();
    out.early = await rows();
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await idle();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await idle();
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    await idle();
    out.openBefore = await page.locator('#app-sofar').evaluate((d) => d.open);
    await page.locator('#app-sofar > summary').click();
    out.summary = await page.locator('#app-sofar > summary').innerText();
    out.rows = await rows();
    out.names = await page.locator('#app-sofar button').evaluateAll((ns) => ns.map((b) => b.textContent));
    out.roleNames = [];
    for (const n of ['Change the workspace', 'Change the source', 'Change the schema', 'Change the decisions', 'Change where to build']) {
      out.roleNames.push(await page.locator('#app-sofar').getByRole('button', { name: n, exact: true }).count());
    }
    out.minHeight = await page.locator('#app-sofar button, #app-sofar > summary').evaluateAll((ns) => Math.min(...ns.map((n) => n.getBoundingClientRect().height)));
    await settle(page); await page.evaluate(AXE);
    out.violations = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await page.locator('#app-sofar').scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(shots, `APFEAT2-choices-${W}-${scheme}.png`) });
    }
    const change = async (name) => {
      await page.locator('#app-sofar').getByRole('button', { name, exact: true }).click();
      await page.waitForTimeout(200);
      await idle();
      await page.locator('#app-input legend').first().waitFor({ timeout: 30000 });
      out.changes[name] = { legend: await legend(), you: await page.locator('.app-you').last().innerText(),
        focus: await page.evaluate(() => (document.activeElement && document.activeElement.closest('#app-input')) ? 'buttons' : (document.activeElement || {}).tagName) };
    };
    await change('Change where to build');
    await change('Change the decisions');
    out.decideCard = await page.locator('.app-msg').last().locator('.app-dec').count();
    await change('Change the schema');
    await change('Change the source');
    await change('Change the workspace');
    out.html = await page.content();
  } catch (e) { await fail(e); }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
