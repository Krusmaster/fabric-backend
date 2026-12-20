// APFIX2: /app's Decide, dry run and Create say each thing once and say what happened, in Chromium
// (tests/test_apfix2_once_browser.py runs the hosted app of tests/test_appol1_app_browser.py). Walked: demo, Next:
// Check, Next: Decide, Accept with quarantine (the decided list under the cards), Next: Dry run (where it builds),
// Create ... -> Yes with every create answered by an error (page.route), the progress line and the Builder's words after.
// With axe-core (the pinned copy) after the finite animations, and the page's sideways overflow.
//
// Usage: node apfix2_once_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const lastBubble = () => page.evaluate(() => {
    const li = Array.from(document.querySelectorAll('#app-log > li.app-msg')).pop();
    return li ? li.querySelector('.app-bub').innerText.replace(/\s+/g, ' ').trim() : '';
  });
  async function audit(where) {
    // the finite animations end first (capped at 3 s), so axe reads the colours as they stay
    await page.evaluate(() => Promise.race([
      Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => null))),
      new Promise((r) => setTimeout(r, 3000))]));
    await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await page.screenshot({ path: shot + '-' + where + '.png' });
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').click({ timeout: 30000 });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 30000 });
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    const decide = page.locator('#app-log > li.app-msg', { has: page.locator('.app-dec') }).last();
    out.decide = { text: (await decide.innerText()).replace(/\s+/g, ' '), lists: await decide.locator('.app-decided').count(),
      badges: await decide.locator('.app-badge.mine').allInnerTexts(),
      sofar: await page.evaluate(() => Array.from(document.querySelectorAll('#app-sofar .app-sofar-l > li')).map((li) =>
        [li.querySelector('.app-sofar-k').textContent, li.querySelector('.app-sofar-v').textContent])) };
    await audit('decided');

    await chip('Next: Dry run').click();
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    const dry = page.locator('#app-log > li.app-msg', { has: page.locator('.app-target') }).last();
    out.dry = { line: await dry.locator('.app-line').first().innerText(), target: await dry.locator('.app-target').innerText(),
      text: await dry.locator('.app-bub').innerText() };
    await audit('dry-run');

    // every item's create is answered by an error: nothing is written
    await page.route('**/app/api/build', async (route) => {
      let body = {};
      try { body = JSON.parse(route.request().postData() || '{}'); } catch (e) { body = {}; }
      if (body.action !== 'create') return route.continue();
      return route.fulfill({ status: 200, contentType: 'application/json',
        body: JSON.stringify({ error: 'Fabric refused the item.', hint: 'Ask the workspace admin for the Contributor role.', kind: 'no_access' }) });
    });
    await chip('Create these').click();
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create' }).click();
    await chip('Dry run again').waitFor({ timeout: 60000 });
    out.status = await page.locator('.app-status').last().innerText();
    out.badges = await page.locator('#app-log > li.app-msg').filter({ has: page.locator('.app-status') }).last().locator('.app-badge').allInnerTexts();
    out.after = await lastBubble();
    out.phase = await page.locator('#app-phase').getAttribute('data-phase');
    await audit('none-written');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
