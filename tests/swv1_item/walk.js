// SWV1: the item's Clean up tab in Chromium (tests/test_swv1_cleanup_browser.py serves tests/swv1_item's bundle and
// answers POST /cleanup with guided_cleanup.act on the doubles). Walked: Read this workspace, Yes on both schedules,
// Dry run, the typed confirm, the receipt, Undo's dry run, "switch on", Undone. At each step: console errors, failed
// requests (none expected), sideways overflow, axe-core's WCAG 2.1 A/AA violations and the view's buttons, summaries and
// radios at least 44 px high (the radio's label row).
//
// Usage: node walk.js <origin> <width> <height> <axe.min.js> <shot prefix or "">
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const [origin, width, height, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const WAIT = 20000;

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const page = await browser.newPage({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1 });
  const out = { errors: [], failed: [], steps: [], texts: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('requestfailed', (r) => out.failed.push(r.url()));
  page.on('response', (r) => { if (r.status() >= 400) out.failed.push(r.status() + ' ' + r.url()); });
  const view = page.locator('.kg-cleanup');
  async function openAll() {
    const closed = view.locator('details:not([open]) > summary');
    for (let i = 0; i < 60 && await closed.count(); i++) await closed.first().click();
  }
  async function audit(where) {
    await page.waitForTimeout(150);
    const r = await page.evaluate(() => {
      const res = { overflow: document.documentElement.scrollWidth - window.innerWidth, small: [] };
      document.querySelectorAll('.kg-cleanup button, .kg-cleanup summary, .kg-cleanup .fui-Radio').forEach((e) => {
        if (!e.offsetParent) return;
        const b = e.getBoundingClientRect();
        if (b.width && b.height < 43.9) res.small.push(e.tagName + ' "' + (e.innerText || '').trim().slice(0, 40) + '" ' + Math.round(b.height));
      });
      return res;
    });
    await page.evaluate(AXE);
    r.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ') + ' ' + n.html.slice(0, 120)));
    }, TAGS);
    r.where = where;
    out.steps.push(r);
    if (shot) await page.screenshot({ path: shot + '-' + String(out.steps.length).padStart(2, '0') + '-' + where + '.png', fullPage: true });
  }
  try {
    await page.goto(origin + '/');
    await page.getByRole('button', { name: 'Read this workspace' }).waitFor({ timeout: WAIT });
    await audit('open');
    await page.getByRole('button', { name: 'Read this workspace' }).click();
    await view.locator('.kg-cu-card').first().waitFor({ timeout: WAIT });
    await openAll();
    await audit('findings');
    const yes = view.getByRole('radio', { name: 'Yes' });
    for (let i = 0; i < await yes.count(); i++) await yes.nth(i).check();
    await page.getByRole('button', { name: 'Dry run: what would change' }).click();
    await view.locator('.kg-cu-dry').waitFor({ timeout: WAIT });
    await openAll();
    out.texts.dry = await view.locator('.kg-cu-dry').innerText();
    await audit('dry-run');
    const box = view.locator('.kg-cu-typed input');
    await box.fill('switch off');
    await page.getByRole('button', { name: /^Switch off \d schedule/ }).click();
    await view.getByRole('heading', { name: 'Receipt' }).waitFor({ timeout: WAIT });
    await openAll();
    out.texts.receipt = await view.locator('section').last().innerText();
    await audit('receipt');
    await page.getByRole('button', { name: 'Undo: switch it back on' }).first().click();
    await view.locator('.kg-cu-typed input').waitFor({ timeout: WAIT });
    await view.locator('.kg-cu-typed input').fill('switch on');
    await audit('undo-dry-run');
    await page.getByRole('button', { name: /^Switch on \d schedule/ }).click();
    await view.getByRole('heading', { name: 'Undone' }).waitFor({ timeout: WAIT });
    out.texts.undone = await view.locator('section').last().innerText();
    await audit('undone');
  } catch (e) {
    out.fatal = String(e && e.stack || e).slice(0, 2000);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
