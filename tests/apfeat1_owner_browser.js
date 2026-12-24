// APFEAT1: each stage of /app's map says which mascot owns it, in Chromium (tests/test_apfeat1_owner.py runs the hosted
// app as tests/test_vl6_split_agent.py does: the synthetic SAP demo, the studio view, the split and the agent pane on).
// The chat is driven by its own buttons up to the dry run; then the map is shown (beside the chat from 1100 px, the
// Map choice below).
//
// Usage: node apfeat1_owner_browser.js <origin> <width> <height> <scheme> <reduced motion: 0|1> <axe.min.js> [shots dir]
// Prints JSON {errors, violations, stages: [{id, owner, text, hidden, bg, size, ink, accent, motion}], pictures, off, ...}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, reduce, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, deviceScaleFactor: 2,
    reducedMotion: reduce === '1' ? 'reduce' : 'no-preference' });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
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
  if (W < 1100) await page.locator('.studio-tab:visible').filter({ hasText: /^Map$/ }).first().click();
  await page.waitForFunction(() => [...document.querySelectorAll('.studio-word')].some((n) => n.textContent === 'Dry run ready'), null, { timeout: ANSWER_MS });
  await page.waitForTimeout(400);

  out.stages = await page.evaluate(() => [...document.querySelectorAll('.studio-stage')].map((li) => {
    const p = li.querySelector('.studio-owner'), f = p && p.querySelector('.studio-owner-fig');
    const cs = f && getComputedStyle(f), ps = p && getComputedStyle(p), ls = getComputedStyle(li);
    return {
      id: li.getAttribute('data-stage'), owner: p && p.getAttribute('data-owner'), text: p && p.textContent,
      hidden: f && f.getAttribute('aria-hidden'), bg: cs && cs.backgroundImage, size: f && [f.offsetWidth, f.offsetHeight],
      ink: ps && ps.color, accent: ls.borderTopColor, motion: cs && [cs.animationName, cs.transitionDuration],
      afterHeading: !!(p && p.previousElementSibling && p.previousElementSibling.tagName === 'H3'),
      inButton: !!(p && p.closest('button')),
    };
  }));
  out.nodeNames = await page.locator('.studio-node').evaluateAll((ns) => ns.map((n) => n.textContent.replace(/\s+/g, ' ').trim()));
  out.pictures = await page.evaluate(async () => {     // each picture the stylesheet names is served
    const urls = [...new Set([...document.querySelectorAll('.studio-owner-fig')].map((f) => (getComputedStyle(f).backgroundImage.match(/url\("?(.*?)"?\)/) || [])[1]))];
    const got = {};
    for (const u of urls) { const r = await fetch(u); got[new URL(u).pathname] = [r.status, r.headers.get('content-type')]; }
    return got;
  });
  out.violations = await (async () => {
    await settle(page); await page.evaluate(AXE);
    return page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
  })();
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  out.minTarget = await page.locator('.studio-node, .studio-tools .btn, .studio-tab').evaluateAll(
    (ns) => Math.min(...ns.filter((n) => n.offsetParent).map((n) => n.getBoundingClientRect().height)));
  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    await page.locator('.studio-stage').first().scrollIntoViewIfNeeded();
    await shoot(page, page, { path: path.join(shots, `APFEAT1-owner-${W}-${scheme}.png`) });
  }
  // the site's mascot switch off: the names stay, the pictures go
  out.off = await page.evaluate(() => {
    document.documentElement.setAttribute('data-mascots', 'off');
    const f = document.querySelector('.studio-owner-fig'), p = document.querySelector('.studio-owner');
    return { display: getComputedStyle(f).display, text: p.textContent, shown: p.offsetHeight > 0 };
  });
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
