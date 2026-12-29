// APPAR2: /app's question chips in Chromium (tests/test_appar2_ask.py runs the hosted app as
// tests/test_appol1_app_browser.py does: the synthetic SAP demo and an in-memory Fabric, so Create reaches nothing). The chat is driven by its own buttons
// through the check, Decide, the dry run, Create and verify_build; under each answer every question chip is pressed
// (with keys=1 by the keyboard only: focus, Enter) and what it opened, where the focus went and whether the target is
// in view is recorded. The SAP demo's links come from the SAP pack, whose rules have no words, so the check's answer
// is given two rule lines on its way to the page (page.route) to show the "rules behind the links" chip as well.
//
// Usage: node appar2_ask_browser.js <origin> <width> <height> <scheme> <reduced motion: 0|1> <keys: 0|1> <axe.min.js> [shots dir]
// Prints JSON {errors, failed, answers: {check, decide, dry, verify}: [{q, controls, kind, expanded, opened, focus,
// inView, belowHead, height}], bubbles: [before, after], reads, violations, overflow}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot } = require('./app_settle');
const [origin, width, height, scheme, reduce, keys, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);
const RULES = ['R1: the column is named after the table it points at', 'R2: the column has the same name as the other table\'s key'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme,
    deviceScaleFactor: W < 500 ? 2 : 1, reducedMotion: reduce === '1' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  const out = { errors: [], failed: [], answers: {}, bubbles: [], violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  page.on('response', (r) => { if (r.status() >= 400) out.failed.push(r.status() + ' ' + r.url()); });
  page.on('requestfailed', (r) => out.failed.push(r.url() + ' ' + ((r.failure() || {}).errorText || '')));
  await page.route('**/app/api/step', async (route) => {
    const r = await route.fetch();
    const v = await r.json();
    if (v.stage === 'check' && !(v.rules || []).length) v.rules = RULES;
    await route.fulfill({ response: r, json: v });
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const idle = () => page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 60000 });

  async function press(loc) {
    await loc.waitFor({ timeout: 60000 });
    if (keys === '1') { await loc.focus(); await page.keyboard.press('Enter'); } else await loc.click();
  }

  // every question chip of the bubble `bub`, pressed one after the other
  async function askAll(where, bub) {
    const qs = bub.locator('.app-ask .app-ask-q');
    const n = await qs.count();
    const got = [];
    for (let i = 0; i < n; i++) {
      const q = qs.nth(i);
      const before = await q.evaluate((b) => ({ q: b.textContent, controls: b.getAttribute('aria-controls'),
        expanded: b.getAttribute('aria-expanded'), height: b.getBoundingClientRect().height, type: b.getAttribute('type') }));
      await press(q);
      await page.waitForTimeout(reduce === '1' ? 150 : 900);
      const after = await q.evaluate((b) => {
        const t = document.getElementById(b.getAttribute('aria-controls'));
        const a = document.activeElement;
        const r = t ? t.getBoundingClientRect() : null;
        const head = document.querySelector('.app-head');
        const hb = head && getComputedStyle(head).position === 'sticky' ? head.getBoundingClientRect().bottom : 0;
        return {
          kind: t ? t.tagName.toLowerCase() : null, opened: t && t.tagName === 'DETAILS' ? t.open : null,
          expandedAfter: b.getAttribute('aria-expanded'),
          focus: a === t ? 'target' : (t && a && a.tagName === 'SUMMARY' && a.parentNode === t ? 'summary' : (a ? a.tagName + ' ' + (a.textContent || '').slice(0, 40) : null)),
          summary: t && t.tagName === 'DETAILS' ? t.querySelector('summary').textContent : null,
          text: t ? t.textContent.slice(0, 20000) : '',
          inView: !!r && r.top < window.innerHeight && r.bottom > 0,
          belowHead: !!r && r.top >= hb - 2,
          sameBubble: !!t && b.closest('.app-msg') === t.closest('.app-msg'),
        };
      });
      got.push(Object.assign(before, after));
    }
    out.answers[where] = got;
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await bub.locator('.app-ask').scrollIntoViewIfNeeded();
      await shoot(page, page, { path: path.join(shots, `APPAR2-ask-${where}-${W}-${scheme}.png`) });
    }
  }
  const audit = async () => {
    await settle(page); await page.evaluate(AXE);
    const v = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, target: n.target.join(' '), html: n.html.slice(0, 160) })));
    }, TAGS);
    out.violations.push(...v);
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await press(named('demo'));
    await press(chip('Next: Check'));
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await idle();
    const check = page.locator('#app-log > li.app-msg.thinker', { has: page.locator('.check-kpis') }).last();
    out.bubbles.push(await page.locator('#app-log > li').count());
    await askAll('check', check);
    out.bubbles.push(await page.locator('#app-log > li').count());
    out.reads = await check.locator('details.app-reads').innerText();
    await audit();
    await press(chip('Next: Decide'));
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await idle();
    await askAll('decide', page.locator('#app-log > li.app-msg', { has: page.locator('.app-dec') }).last());
    await press(page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last());
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await idle();
    await press(chip('Next: Dry run'));
    await page.locator('.app-target').first().waitFor({ timeout: 30000 });
    await idle();
    await askAll('dry', page.locator('#app-log > li.app-msg', { has: page.locator('.app-target') }).last());
    await audit();
    await press(chip('Change where to build'));
    await press(named('build'));
    await press(named('build_lh'));
    await page.waitForFunction(() => document.querySelectorAll('.app-target').length >= 2, null, { timeout: 30000 });
    await idle();
    await press(chip('Create these'));
    await page.locator('dialog.app-dialog[open]').waitFor({ timeout: 5000 });
    await press(page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }));
    await page.locator('.app-msg.verify').waitFor({ timeout: 90000 });
    await chip('Start over').waitFor({ timeout: 15000 });
    await askAll('verify', page.locator('.app-msg.verify').last());
    await audit();
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.small = await page.evaluate(() => [...document.querySelectorAll('.app-ask-q')].filter((b) => b.offsetParent)
      .map((b) => b.getBoundingClientRect()).filter((r) => r.height < 44 || r.width < 24).length);
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await page.unrouteAll({ behavior: 'wait' });                   // an answer that is still on its way through the route is waited for
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
