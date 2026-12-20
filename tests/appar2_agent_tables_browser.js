// APPAR2: a table in the data agent's answer, drawn as a table in /app's agent pane, in Chromium
// (tests/test_appar2_agent_tables.py runs the hosted app as tests/test_vl6_split_agent.py does, with a fake data agent
// whose answer the question picks). The chat is driven to the check, the pane is opened, and each question's answer is
// recorded: its text parts, its tables (caption-less: the region's name, the header cells, the rows), the focusable
// regions, and whether any element other than the pane's own came from the answer.
//
// Usage: node appar2_agent_tables_browser.js <origin> <width> <height> <scheme> <axe.min.js> <questions JSON> [shots dir]
// Prints JSON {errors, answers: [{q, texts, tables: [{label, tabindex, role, head, rows, scope}], tags, overflow}], violations, overflow}.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle } = require('./app_settle');
const [origin, width, height, scheme, axePath, questions, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, deviceScaleFactor: W < 500 ? 2 : 1 });
  const page = await context.newPage();
  const out = { errors: [], answers: [], violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  await page.addInitScript(() => { window.__attack = 0; });
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    for (let i = 0; i < 10; i++) {
      await page.locator('#app-input .app-chip').first().waitFor({ timeout: 20000 });
      await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 20000 });
      const labels = await page.locator('#app-input .app-chip').allInnerTexts();
      if (labels.some((l) => /^Next: Decide/.test(l))) break;
      await page.locator('#app-input .app-chip').first().click();
      await page.waitForTimeout(500);
    }
    await page.locator('.studio-tab:visible, .agent-tab:visible').filter({ hasText: /^Ask the data agent$/ }).first().click();
    await page.locator('.agent-form').waitFor({ state: 'visible', timeout: 15000 });
    for (const q of JSON.parse(questions)) {
      const n = await page.locator('.agent-turn').count();
      await page.locator('#agent-q').fill(q);
      await page.locator('.agent-send').click();
      await page.waitForFunction((k) => { const t = document.querySelectorAll('.agent-turn'); return t.length > k && t[k].getAttribute('data-kind'); }, n, { timeout: 15000 });
      const li = page.locator('.agent-turn').nth(n);
      const got = await li.evaluate((node) => {
        const ans = node.querySelector('.agent-answer');
        return {
          kind: node.getAttribute('data-kind'),
          texts: ans ? [...ans.querySelectorAll('p.agent-text')].map((p) => p.textContent) : [],
          tables: ans ? [...ans.querySelectorAll('.agent-table-wrap')].map((w) => ({
            label: w.getAttribute('aria-label'), tabindex: w.getAttribute('tabindex'), role: w.getAttribute('role'),
            head: [...w.querySelectorAll('thead th')].map((th) => th.textContent),
            scope: [...w.querySelectorAll('thead th')].map((th) => th.getAttribute('scope')),
            rows: [...w.querySelectorAll('tbody tr')].map((tr) => [...tr.children].map((td) => td.textContent)),
            wider: w.scrollWidth > w.clientWidth, fits: w.getBoundingClientRect().right <= window.innerWidth + 1,
          })) : [],
          // every element in the answer is one the pane draws: no element came from the answer's text
          tags: ans ? [...new Set([...ans.querySelectorAll('*')].map((e) => e.tagName.toLowerCase()))].sort() : [],
        };
      });
      got.q = q;
      out.answers.push(got);
    }
    out.attack = await page.evaluate(() => window.__attack || 0);
    if (shots) {
      fs.mkdirSync(shots, { recursive: true });
      await page.locator('.agent-turn').first().scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(shots, `APPAR2-agent-table-${W}-${scheme}.png`) });
    }
    await settle(page); await page.evaluate(AXE);
    out.violations = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, target: n.target.join(' '), html: n.html.slice(0, 160) })));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  } catch (e) {
    out.fatal = e.message.slice(0, 800);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
