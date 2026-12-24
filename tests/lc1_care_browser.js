// LC1: the caretaker's "Pipeline code" card and the update's change against Fabric now, in Chromium
// (tests/test_lc1_care_browser.py runs the hosted app with AP3's data product, as tests/test_ap3_care_browser.py does,
// and gives its silver notebook in Fabric an import its Spark environment lacks; the last run failed on it).
// Walked: the "Since last time" report and its "Pipeline code" card, Update the build in place (AP2's dry run on the
// product), "What this update mends, by rules" and the pipeline's "Show the change against Fabric now". No Create.
//
// Usage: node lc1_care_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, code, issues, buttons, mends, changeSummary, change, diff, violations, overflow, html}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], overflow: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const overflow = async (where) => out.overflow.push([where, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)]);
  const axe = async () => {
    if (!axePath) return [];
    await settle(page); await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    return page.evaluate(async () => {
      const x = await window.axe.run('#app-log', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(', '));
    });
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await page.locator('.care-card .care-code').first().waitFor({ timeout: 60000 });
    await chip('Start something new').waitFor({ timeout: 60000 });
    out.code = await page.locator('.care-card .care-code').first().innerText();
    out.codeLabel = await page.locator('.care-card .care-code').first().getAttribute('aria-label');
    out.issues = await page.locator('.care-code .care-issues > li').allInnerTexts();
    out.quote = await page.locator('.care-code q.care-quote').first().innerText();
    out.sections = await page.locator('.care-card .care-sec').count();
    out.buttons = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.querySelector('span') ? n.querySelector('span').innerText : n.innerText));
    out.violations = await axe();
    await overflow('report');
    if (shot) await shoot(page, page.locator('.care-card .care-code').first(), { path: shot + '-code.png' });

    await chip('Update the build in place').click();
    await chip('Create these').waitFor({ timeout: 60000 });
    const dry = page.locator('.app-msg.builder').last();
    out.mends = await dry.locator('.app-care-fix').innerText();
    const box = dry.locator('li[data-kind="pipeline"] details.app-change');
    out.changeSummary = await box.locator('summary').innerText();
    await box.locator('summary').click();
    out.change = await box.innerText();
    out.diff = await box.locator('pre.app-diff').first().innerText();
    out.diffLabel = await box.locator('pre.app-diff').first().getAttribute('aria-label');
    out.diffFocusable = await box.locator('pre.app-diff').first().getAttribute('tabindex');
    out.violations = out.violations.concat(await axe());
    await overflow('update dry run');
    if (shot) await shoot(page, box, { path: shot + '-change.png' });
    out.html = await page.content();
  } catch (e) {
    out.fatal = e.message.slice(0, 600) + ' text ' + (await page.locator('#app-log').innerText()).slice(-2000);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
