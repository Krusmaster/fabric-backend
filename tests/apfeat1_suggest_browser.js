// APFEAT1: the suggested questions in /app's agent pane, in Chromium (tests/test_apfeat1_suggest.py runs the hosted app
// as tests/test_vl6_split_agent.py does: the synthetic SAP demo, the studio view, the split and the agent pane on, and
// a fake data agent). The chat is driven by its own buttons up to the dry run (the plan is then held), the pane opened,
// a suggestion tapped; then the question is asked with the pane's own Ask.
//
// Usage: node apfeat1_suggest_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, violations, chips, heading, filled, focus, requestsOnTap, asked, overflow, minTarget, ...}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  let recording = null;
  page.on('request', (r) => { if (recording && r.url().includes('/app/api/')) recording.push({ url: r.url(), body: r.postData() }); });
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

  // the pane: the column's tab from 1100 px, the one control of three below
  await page.locator('.studio-tab:visible, .agent-tab:visible').filter({ hasText: /^Ask the data agent$/ }).first().click();
  await page.locator('.agent-form').waitFor({ state: 'visible', timeout: ANSWER_MS });
  await page.locator('.agent-chip').first().waitFor({ state: 'visible', timeout: ANSWER_MS });
  out.chips = await page.locator('.agent-chip').allInnerTexts();
  out.rules = await page.locator('.agent-chip').evaluateAll((ns) => ns.map((n) => n.getAttribute('data-rule')));
  out.heading = await page.locator('.agent-suggest-h').innerText();
  out.group = await page.evaluate(() => {
    const g = document.querySelector('.agent-chips');
    return { role: g.getAttribute('role'), label: document.getElementById(g.getAttribute('aria-labelledby')).textContent };
  });
  out.after = await page.evaluate(() => {         // APPOL4 (4): the suggestions sit under the question box and Ask, inside the pane's form
    const s = document.querySelector('.agent-suggest'), q = document.getElementById('agent-q');
    return !!(q.compareDocumentPosition(s) & Node.DOCUMENT_POSITION_FOLLOWING) && !!s.closest('.agent-form');
  });

  // a tap only fills the box: no request, the focus in the box
  recording = [];
  await page.locator('.agent-chip').last().click();
  await page.waitForTimeout(600);
  out.requestsOnTap = recording;
  out.filled = await page.locator('#agent-q').inputValue();
  out.focus = await page.evaluate(() => document.activeElement && document.activeElement.id);
  out.turnsOnTap = await page.locator('.agent-turn').count();
  out.violations = await (async () => {
    await settle(page); await page.evaluate(AXE);
    return page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
    }, TAGS);
  })();
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  out.minTarget = await page.evaluate(() => Math.min(...[...document.querySelectorAll('.agent-pane button, .agent-pane select, .agent-tabs button')]
    .filter((b) => b.offsetParent).map((b) => b.getBoundingClientRect().height)));
  out.chipsInside = await page.evaluate(() => {
    const p = document.querySelector('.agent-pane').getBoundingClientRect();
    return [...document.querySelectorAll('.agent-chip')].every((b) => { const r = b.getBoundingClientRect(); return r.left >= p.left - 1 && r.right <= p.right + 1; });
  });
  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    await page.locator('.agent-suggest').scrollIntoViewIfNeeded();
    await shoot(page, page, { path: path.join(shots, `APFEAT1-suggest-${W}-${scheme}.png`) });
  }

  // the person sends it with Ask: the data agent's answer, as before
  recording = [];
  await page.locator('.agent-send').click();
  await page.waitForFunction(() => { const t = document.querySelector('.agent-turn'); return t && t.getAttribute('data-kind'); }, null, { timeout: ANSWER_MS });
  out.asked = recording.map((r) => JSON.parse(r.body || '{}'));
  out.turn = (await page.locator('.agent-turn').first().innerText()).replace(/\s+/g, ' ');
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
