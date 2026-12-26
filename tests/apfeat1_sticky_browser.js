// APFEAT1: /app's chat head stays in view in a long chat below the split width, in Chromium (tests/test_apfeat1_sticky.py
// runs the hosted app as tests/test_vl6_split_agent.py does: the synthetic SAP demo, the studio view, the split and the
// agent pane on). The chat is driven by its own buttons up to the dry run, so the conversation is longer than the window.
//
// Usage: node apfeat1_sticky_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, violations, split, position, head, siteHeader, phase, focused, overflow, minTarget, longer, ...}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

async function axe(page) {
  await settle(page); await page.evaluate(AXE);
  return page.evaluate(async (tags) => {
    const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
    return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
  }, TAGS);
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));

  // the chat's first button each time, up to the dry run's Create
  for (let i = 0; i < 12; i++) {
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: ANSWER_MS });
    await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: ANSWER_MS });
    const labels = await page.locator('#app-input .app-chip').allInnerTexts();
    if (labels.some((l) => /^create/i.test(l))) break;
    const dry = labels.findIndex((l) => /dry run/i.test(l));
    await page.locator('#app-input .app-chip').nth(dry >= 0 ? dry : 0).click();
    await page.waitForTimeout(500);
  }
  await page.locator('#app-input .app-chip', { hasText: /^create/i }).first().waitFor({ timeout: ANSWER_MS });
  await page.waitForTimeout(600);

  const rect = (sel) => page.evaluate((s) => {
    const n = document.querySelector(s);
    if (!n || !n.getClientRects().length) return null;
    const r = n.getBoundingClientRect();
    return { top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height) };
  }, sel);
  out.split = await page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
  out.position = await page.evaluate(() => getComputedStyle(document.querySelector('.app-head')).position);
  out.headVar = await page.evaluate(() => document.documentElement.style.getPropertyValue('--app-head-h'));
  out.headHeight = (await rect('.app-head')).height;

  if (W < 1100) {
    // the conversation is longer than the window; scrolled to its end, the head is still at the top, under the site's header
    out.longer = await page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight * 1.5);
    const toEnd = () => page.evaluate(() => document.getElementById('app-input').scrollIntoView({ block: 'end', behavior: 'instant' }));
    await toEnd();
    await page.waitForTimeout(300);
    out.scrolled = await page.evaluate(() => Math.round(window.scrollY));
    out.siteHeader = await rect('.site-header');
    out.studioBar = await page.evaluate(() => {               // APPGAP1 PR 3: the view's tabs, sticky above the head
      const b = document.querySelector('.studio-bar');
      if (!b || b.hidden) return null;
      const r = b.getBoundingClientRect();
      return { top: Math.round(r.top), bottom: Math.round(r.bottom), height: Math.round(r.height) };
    });
    out.head = await rect('.app-head');
    out.phase = await rect('#app-phase');                     // APPAR1's status pill, when that round is in
    out.signOut = await rect('.app-out button');
    out.headCovered = await page.evaluate(() => {             // nothing is drawn over the head's middle
      const r = document.querySelector('.app-head h1').getBoundingClientRect();
      const n = document.elementFromPoint(r.left + 4, r.top + r.height / 2);
      return !(n && n.closest('.app-head'));
    });
    // a button high up in the conversation, focused from the end: the page scrolls it out from under the head
    out.focused = await page.evaluate(async () => {
      const b = [...document.querySelectorAll('#app-log summary, #app-log button:not([disabled])')].filter((n) => n.offsetParent)[0];
      if (!b) return null;
      b.focus();
      let y = -1;                                           // the page glides (scroll-behavior: smooth): wait until it stands
      for (let i = 0; i < 40 && y !== window.scrollY; i++) { y = window.scrollY; await new Promise((res) => setTimeout(res, 150)); }
      if (document.activeElement !== b) return { notFocused: true };
      const r = b.getBoundingClientRect();
      const h = document.querySelector('.app-head').getBoundingClientRect();
      return { top: Math.round(r.top), headBottom: Math.round(h.bottom) };
    });
    await toEnd();
    await page.waitForTimeout(200);
    if (shots) { fs.mkdirSync(shots, { recursive: true }); await shoot(page, page, { path: path.join(shots, `APFEAT1-sticky-${W}-${scheme}.png`) }); }
  } else {
    // the split: the log scrolls in its own column and the head is not sticky (no need)

    out.logScrolls = await page.evaluate(() => { const l = document.getElementById('app-log'); return getComputedStyle(l).overflowY; });
    await page.evaluate(() => { const l = document.getElementById('app-log'); l.scrollTop = l.scrollHeight; });
    out.head = await rect('.app-head');
    if (shots) { fs.mkdirSync(shots, { recursive: true }); await shoot(page, page, { path: path.join(shots, `APFEAT1-sticky-${W}-${scheme}.png`) }); }
  }
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  // the chat's buttons, and below the split width the head's own controls (from 1100 px the head is as before: its
  // Sign out and the disclosures in the bubbles are APPOL1's, #426)
  out.minTarget = await page.evaluate((w) => Math.min(...[...document.querySelectorAll(w < 1100 ? '.app-head button, .app-head a, #app-input button' : '#app-input button')]
    .filter((b) => b.offsetParent).map((b) => b.getBoundingClientRect().height)), W);
  out.violations = await axe(page);
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
