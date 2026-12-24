// APPAR1: the box for a typed choice in /app (fabric_backend/static/app_say.js), in Chromium. tests/test_appar1_say.py
// runs the hosted app on localhost with the synthetic SAP demo and AP2's in-memory Fabric (tests/test_ap2_browser.py's
// `served`). The sign-in takes AP1's real path; then the path is typed instead of tapped: Next: Check, Next: Decide,
// the decision's answer, Next: Dry run, and "create", which opens the confirm dialog and creates nothing.
//
// Usage: node appar1_say_browser.js <origin> <width> <height> <scheme> <axe.min.js or ""> <screenshot prefix or "">
// Prints JSON {errors, atWorkspace, typed: [...], unknown, several, dialog, focusInDialog, focusAfter, writes, violations,
//   overflow, minTarget}.
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], typed: [], writes: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => { const b = r.postData() || ''; if (/"action":"(confirm|create)"/.test(b)) out.writes.push(b); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true' &&
    !document.getElementById('app-say').hidden, null, { timeout: ANSWER_MS });
  const type = async (text, then) => {
    await idle();
    await page.fill('#app-say-t', text);
    await page.press('#app-say-t', 'Enter');
    if (then) await then();
    out.typed.push([text, await page.locator('#app-log .app-you').last().innerText()]);
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: ANSWER_MS });
    // a list of names has its own box for a typed name: one box at a time
    out.atWorkspace = await page.evaluate(() => ({ sayHidden: document.getElementById('app-say').hidden, typeBox: !!document.querySelector('#app-input .app-type') }));
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: ANSWER_MS });
    await type('next: CHECK', () => chip('Next: Decide').waitFor({ timeout: ANSWER_MS }));
    await idle();
    out.focusAfter = await page.evaluate(() => document.activeElement && document.activeElement.id);
    // a text no button has: nothing is pressed, the line names the buttons
    const before = await page.locator('#app-log > li').count();
    await page.fill('#app-say-t', 'build me a dashboard');
    await page.press('#app-say-t', 'Enter');
    out.unknown = { note: await page.locator('.app-say-note').innerText(), pressed: (await page.locator('#app-log > li').count()) !== before };
    // two buttons that start with the same text: nothing is pressed
    await page.evaluate(() => {
      const f = document.createElement('fieldset'); f.className = 'app-chips'; f.id = 'appar1-two';
      ['Alpha one', 'Alpha two'].forEach((t) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'app-chip';
        const s = document.createElement('span'); s.textContent = t; b.appendChild(s); b.addEventListener('click', () => { window.__pressed = t; }); f.appendChild(b); });
      document.getElementById('app-input').appendChild(f);
    });
    await page.fill('#app-say-t', 'alpha');
    await page.press('#app-say-t', 'Enter');
    out.several = { note: await page.locator('.app-say-note').innerText(), pressed: await page.evaluate(() => window.__pressed || null) };
    await page.fill('#app-say-t', 'Alpha two');
    await page.press('#app-say-t', 'Enter');
    out.several.exact = await page.evaluate(() => window.__pressed || null);
    await page.evaluate(() => document.getElementById('appar1-two').remove());
    await type('Next: Decide', () => page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS }));
    await type('accept with quarantine', () => page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS }));
    await type('next: dry run', () => chip('Create these').waitFor({ timeout: ANSWER_MS }));
    if (shot) await shoot(page, page, { path: shot + '-dry-run.png' });
    await idle();
    await page.fill('#app-say-t', 'create');
    await page.press('#app-say-t', 'Enter');
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await page.waitForTimeout(300);
    out.dialog = await page.locator('dialog.app-dialog h2').innerText();
    out.focusInDialog = await page.evaluate(() => document.activeElement && document.activeElement.id);
    await page.keyboard.press('Escape');
    if (axePath) {
      await settle(page); await page.evaluate(fs.readFileSync(axePath, 'utf8'));
      out.violations = await page.evaluate(async () => {
        const x = await window.axe.run('#app-say', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] });
        return x.violations.map((v) => v.id);
      });
    } else out.violations = [];
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.minTarget = await page.evaluate(() => Math.min(...[...document.querySelectorAll('#app-say input, #app-say button')].map((n) => n.getBoundingClientRect().height)));
    if (shot) await shoot(page, page.locator('#app-say'), { path: shot + '-box.png' });
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
