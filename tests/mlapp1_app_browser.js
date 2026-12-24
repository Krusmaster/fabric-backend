// MLAPP1: several lakehouses and several schemas in /app, in Chromium, on invented names (tests/ap2b_support.py's
// build_ws with build_lh and out_lh; the shortcuts' dry run and Create behind doubles in tests/test_mlapp1_browser.py).
// The source step's tick boxes, the shortcuts' dry run (names, product, refused, permission), the confirm dialog, then
// the schema step over the product with its tick boxes and the request "a+b"; then the sample shop's same choice.
//
// Usage: node mlapp1_app_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
const { chromium } = require('playwright');
const fs = require('fs');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], violations: [], sent: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/status of 4\d\d/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.method() === 'POST' && /\/app\/api\/(step|build)$/.test(r.url())) out.sent.push(JSON.parse(r.postData() || '{}')); });
  const snap = async (name) => { if (shot) { await settle(page); await page.screenshot({ path: shot + '-' + name + '.png', fullPage: true }); } };
  const axe = async (where) => {
    if (!axePath) return;
    await settle(page);
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async () => {
      const x = await window.axe.run('.app-wrap', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    });
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };
  const sev = () => page.locator('#app-input .app-several').last();
  const ticksOf = () => sev().locator('.app-tick').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\s+/g, ' ').trim() + (n.querySelector('input').checked ? ' [x]' : '')));
  const go = () => sev().locator('.app-sev-go');
  const tick = (label) => sev().locator('.app-tick', { hasText: label }).first().locator('input').check();
  const last = () => page.locator('#app-log > li:last-child .app-bub');

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  await page.locator('.app-chip', { hasText: 'build_ws' }).waitFor({ timeout: ANSWER_MS });
  await page.locator('.app-chip', { hasText: 'build_ws' }).click();
  await sev().waitFor({ timeout: ANSWER_MS });
  // 1. the source step: the lakehouses as tick boxes
  out.sourceLegend = await sev().locator('legend').innerText();
  out.sourceLine = await sev().locator('p').innerText();
  out.sourceTicks = await ticksOf();
  out.sourceGoBefore = [await go().innerText(), await go().isDisabled()];
  await tick('build_lh');
  out.sourceGoOne = [await go().innerText(), await go().isDisabled()];
  await tick('out_lh');
  out.sourceGoTwo = [await go().innerText(), await go().isDisabled()];
  await axe('source');
  await snap('1-source');
  await go().click();
  // 2. the shortcuts' dry run
  await page.locator('.app-items[aria-label="The schema shortcuts"]').waitFor({ timeout: ANSWER_MS });
  out.dryText = await last().innerText();
  out.dryShortcuts = await last().locator('.app-items li').allInnerTexts();
  out.dryButtons = await page.locator('#app-input .app-chips .app-chip').allInnerTexts();
  out.pickTicks = await ticksOf();
  await axe('dry run');
  await snap('2-dry-run');
  // 3. Create: the confirm dialog, then the schema step over the product
  await page.locator('#app-input .app-chip', { hasText: /^Create these/ }).click();
  await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
  out.dialog = await page.locator('dialog.app-dialog').innerText();
  await axe('dialog');
  await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create the shortcuts' }).click();
  await page.locator('#app-input .app-chip', { hasText: 'Next: the schemas of' }).waitFor({ timeout: ANSWER_MS });
  out.madeText = await last().innerText();
  await page.locator('#app-input .app-chip', { hasText: 'Next: the schemas of' }).click();
  await sev().waitFor({ timeout: ANSWER_MS });
  // 4. the schema step: several schemas as tick boxes, one plan over N
  out.schemaLegend = await sev().locator('legend').innerText();
  out.schemaLine = await sev().locator('p').innerText();
  out.schemaTicks = await ticksOf();
  out.schemaChips = await page.locator('#app-input .app-chips .app-chip').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\s+/g, ' ').trim()));
  await tick('build_lh_dbo');
  await tick('out_lh_dbo');
  out.schemaGo = [await go().innerText(), await go().isDisabled()];
  await axe('schema');
  await snap('3-schema');
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  out.tickMin = await page.locator('.app-tick').evaluateAll((ns) => Math.min(...ns.map((n) => n.getBoundingClientRect().height)));
  const waitCheck = page.waitForResponse((r) => r.url().endsWith('/app/api/step') && r.request().postData().includes('build_lh_dbo+out_lh_dbo'), { timeout: ANSWER_MS });
  await go().click();
  await waitCheck;
  // 5. the sample shop: the same choice on invented names
  await page.goto(origin + '/app');
  await page.locator('.app-chip', { hasText: 'Try the sample' }).waitFor({ timeout: ANSWER_MS });
  await page.locator('.app-chip', { hasText: 'Try the sample' }).click();
  await page.locator('#app-input .app-chip', { hasText: 'Several lakehouses, on the sample' }).waitFor({ timeout: ANSWER_MS });
  await page.locator('#app-input .app-chip', { hasText: 'Several lakehouses, on the sample' }).click();
  await sev().waitFor({ timeout: ANSWER_MS });
  out.sampleMode = await page.getAttribute('#app-mode', 'data-mode');
  out.sampleSay = await last().innerText();
  out.sampleTicks = await ticksOf();
  await tick('shop_orders_lh');
  await tick('shop_crm_lh');
  await tick('shop_files_lh');
  await go().click();
  await page.locator('.app-items[aria-label="The schema shortcuts"]').last().waitFor({ timeout: ANSWER_MS });
  out.sampleDry = await last().innerText();
  out.sampleButtons = await page.locator('#app-input .app-chips .app-chip').allInnerTexts();
  await axe('sample dry run');
  await snap('4-sample');
  await page.locator('#app-input .app-chip', { hasText: 'Next: the schemas of shop_product_lh' }).click();
  await sev().waitFor({ timeout: ANSWER_MS });
  out.sampleSchemaTicks = await ticksOf();
  await tick('shop_orders_lh_sales');
  await tick('shop_crm_lh_crm');
  out.sampleSchemaGo = await go().innerText();
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
