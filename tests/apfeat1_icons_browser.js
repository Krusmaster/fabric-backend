// APFEAT1: small icons on /app's chat chips, in Chromium (tests/test_apfeat1_icons.py runs the hosted app as
// tests/test_vl6_split_agent.py does). The chat is driven by its own buttons up to the dry run; every chip seen on the
// way is recorded with its icon.
//
// Usage: node apfeat1_icons_browser.js <origin> <width> <height> <scheme> <axe.min.js> [shots dir]
// Prints JSON {errors, violations, chips: [{label, icon, hidden, focusable, stroke, colour, height, named}], overflow, ...}.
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
  const out = { errors: [], chips: [], violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  const record = async () => {
    // the start tool's buttons (a label span each); the typed-choice box's own Send has no label span and no icon
    const got = await page.locator('#app-input .app-chip').evaluateAll((ns) => ns.filter((n) => n.offsetParent && n.querySelector('span')).map((n) => {
      const svg = n.querySelector('svg'), cs = getComputedStyle(n);
      return {
        label: n.querySelector('span').textContent, icon: svg && svg.getAttribute('data-icon'),
        hidden: svg && svg.getAttribute('aria-hidden'), focusable: svg && svg.getAttribute('focusable'),
        stroke: svg && getComputedStyle(svg).stroke, colour: cs.color, height: n.getBoundingClientRect().height,
        size: svg && [svg.getBoundingClientRect().width, svg.getBoundingClientRect().height],
        first: !svg || n.firstElementChild === svg, text: n.textContent,
      };
    }));
    for (const c of got) {
      if (out.chips.some((x) => x.label === c.label)) continue;
      // the button's accessible name starts with its label (a hint, when there is one, follows it)
      c.named = await page.getByRole('button', { name: new RegExp('^' + c.label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) }).count();
      out.chips.push(c);
    }
  };
  for (let i = 0; i < 12; i++) {
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: ANSWER_MS });
    await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: ANSWER_MS });
    await record();
    const labels = await page.locator('#app-input .app-chip').allInnerTexts();
    if (labels.some((l) => /^create/i.test(l))) break;
    const dry = labels.findIndex((l) => /dry run/i.test(l));
    await page.locator('#app-input .app-chip').nth(dry >= 0 ? dry : 0).click();
    await page.waitForTimeout(500);
  }
  await page.locator('#app-input .app-chip', { hasText: /^create/i }).first().waitFor({ timeout: ANSWER_MS });
  await page.waitForTimeout(300);
  await record();
  await settle(page); await page.evaluate(AXE);
  out.violations = await page.evaluate(async (tags) => {
    const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
    return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' ') })));
  }, TAGS);
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    await page.locator('#app-input').scrollIntoViewIfNeeded();
    await shoot(page, page.locator('#app-input'), { path: path.join(shots, `APFEAT1-icons-${W}-${scheme}.png`) });
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
