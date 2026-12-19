// APPOL4 (3): /app says its promise once, in Chromium (tests/test_appol4_once_browser.py runs the hosted app of
// tests/test_appol1_app_browser.py). Walked: the workspace chips, demo, Next: Check, Next: Decide, Accept with
// quarantine, Next: Dry run, Create ... -> Yes, verify_build's card. Read: the head's line; at the check, the dry run
// and the verify card every sentence of the log that makes the promise again; the Builder's bubble after the check
// and the dry run's bubble; the verify card's paragraph above its tiles and the tiles; the height and the middle of
// each chip in the workspace row; with axe-core (the pinned copy) and the page's sideways overflow.
//
// Usage: node appol4_once_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
// the promise, however it is worded: nothing is written or created (yet, until a yes)
const PROMISE = 'nothing (is|was|has been|would be) (written|created)|nothing is created until|until you (confirm|say yes)';

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {}, promise: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  async function audit(where) {
    await page.waitForTimeout(300);
    out.promise[where] = await page.evaluate((rx) => Array.from(document.querySelectorAll('#app-log p, #app-log li:not(.app-msg)'))
      .filter((n) => !n.querySelector('p, li') && new RegExp(rx, 'i').test(n.textContent)).map((n) => n.textContent.trim()), PROMISE);
    // the newest bubble rises in from opacity .3: let every finite animation end (3 s at most) before axe reads the colours
    await page.evaluate(() => Promise.all(document.getAnimations().filter((x) => x.effect && x.effect.getComputedTiming().iterations !== Infinity).map((x) => Promise.race([x.finished.catch(() => null), new Promise((ok) => setTimeout(ok, 3000))]))));
    await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await page.screenshot({ path: shot + '-' + where + '.png' });
  }
  const last = (who) => page.evaluate((w) => {
    const all = document.querySelectorAll('#app-log .app-msg.' + w + ' .app-bub');
    return Array.from(all[all.length - 1].children).slice(1).filter((x) => x.tagName === 'P').map((x) => x.innerText.trim());
  }, who);

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: 20000 });
    out.head = await page.locator('.app-head .app-title > p').innerText();
    out.chips = await page.evaluate(() => Array.from(document.querySelectorAll('#app-input .app-chips .app-chip')).map((b) => {
      const r = b.getBoundingClientRect();
      return { label: b.querySelector('span').innerText, hint: !!b.querySelector('small'), height: Math.round(r.height), top: Math.round(r.top), middle: Math.round(r.top + r.height / 2) };
    }));
    await audit('workspace');
    await named('demo').click();
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    out.afterCheck = await last('builder');
    await audit('check');
    await chip('Next: Decide').click();
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 30000 });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    out.dry = await last('builder');
    await audit('dry-run');
    await chip('Create these').click();
    out.dialog = await page.locator('dialog.app-dialog #app-confirm-d').innerText();
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 });
    await page.locator('.app-msg.verify').scrollIntoViewIfNeeded();
    out.verify = await page.evaluate(() => {
      const bub = document.querySelector('.app-msg.verify .app-bub'), tiles = bub.querySelector('.check-kpis');
      const before = [];
      for (let n = bub.querySelector('.app-verify-h').nextElementSibling; n && n !== tiles; n = n.nextElementSibling) before.push({ tag: n.tagName, text: n.innerText.trim(), height: Math.round(n.getBoundingClientRect().height) });
      return { before, tiles: Array.from(tiles.children).map((li) => li.innerText.replace(/\s+/g, ' ').trim()) };
    });
    await audit('verified');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
