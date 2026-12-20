// APPOL3: the agent pane's answers can be read in the split view, in Chromium (tests/test_appol3_pane_browser.py runs
// the hosted app as tests/test_vl6_split_agent.py does: the synthetic SAP demo, the studio view, the split and the
// agent pane on, a fake data agent). Walked: demo, Next: Check (the plan is then held, so the pane has its suggested
// questions), the pane opened, a suggestion tapped and asked, then three typed questions. After each answer: how much
// of the newest answer is in view and under nothing (elementFromPoint at its corners and middle), where the question
// box is, whether the suggestions show; with the keyboard: the answers list takes the focus and scrolls; axe-core.
//
// Usage: node appol3_pane_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {}, turns: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  async function audit(where) {
    await page.waitForTimeout(300);
    await settle(page); await page.evaluate(AXE);
    out.axe[where] = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow[where] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await shoot(page, page, { path: shot + '-' + where + '.png' });
  }
  // the newest answer: its box, how many of five points on it show the answer itself (nothing lies over it), the pane
  const look = () => page.evaluate(() => {
    const turns = document.querySelectorAll('.agent-turn');
    const last = turns[turns.length - 1];
    const box = last.querySelector('.agent-answer, .agent-problem');
    const b = box.getBoundingClientRect(), pane = document.querySelector('.agent-pane').getBoundingClientRect();
    const q = document.getElementById('agent-q').getBoundingClientRect(), s = document.querySelector('.agent-suggest');
    const pts = [[b.left + 8, b.top + 6], [b.right - 8, b.top + 6], [(b.left + b.right) / 2, (b.top + b.bottom) / 2], [b.left + 8, b.bottom - 6], [b.right - 8, b.bottom - 6]];
    const seen = pts.filter((p) => { const e = document.elementFromPoint(p[0], p[1]); return !!e && box.contains(e); }).length;
    const list = document.querySelector('.agent-answers');
    return { turns: turns.length, kind: last.getAttribute('data-kind'), seen: seen, top: Math.round(b.top), bottom: Math.round(b.bottom),
      paneTop: Math.round(pane.top), paneBottom: Math.round(pane.bottom), boxTop: Math.round(q.top), boxBottom: Math.round(q.bottom),
      suggest: !!(s && s.getClientRects().length), listScrolls: list.scrollHeight > list.clientHeight + 1,
      listOverflow: getComputedStyle(list).overflowY, form: getComputedStyle(document.querySelector('.agent-form')).position, window: window.innerHeight };
  });
  async function ask(text) {
    if (text) await page.locator('#agent-q').fill(text);
    const n = await page.locator('.agent-turn[data-kind]').count();
    await page.locator('.agent-send').click();
    await page.waitForFunction((k) => document.querySelectorAll('.agent-turn[data-kind]').length > k, n, { timeout: 15000 });
    await page.waitForTimeout(400);
    out.turns.push(await look());
  }

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    out.split = await page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
    await page.locator('.studio-tab:visible, .agent-tab:visible').filter({ hasText: /^Ask the data agent$/ }).first().click();
    await page.locator('.agent-chip').first().waitFor({ state: 'visible', timeout: 15000 });
    out.empty = await page.evaluate(() => {
      const l = document.querySelector('.agent-lede').getBoundingClientRect(), s = document.querySelector('.agent-suggest'), list = document.querySelector('.agent-answers');
      const e = document.elementFromPoint(l.left + 20, l.bottom - 4);
      return { ledeSeen: !!e && !!e.closest('.agent-lede'), suggest: !!s.getClientRects().length, chips: document.querySelectorAll('.agent-chip').length,
        listHeight: Math.round(list.getBoundingClientRect().height), tabindex: list.getAttribute('tabindex'), label: list.getAttribute('aria-label') };
    });
    await audit('empty');
    await page.locator('.agent-chip').first().click();
    await ask('');
    await audit('answer');
    await ask('What about a consent that is missing?');
    await ask('Second question for Alpha AB');
    await ask('Third question for Alpha AB');
    await audit('four');
    // the keyboard: the answers take the focus and, where they scroll, the arrow keys move them
    await page.locator('#agent-q').focus();
    for (let i = 0; i < 8 && !(await page.evaluate(() => document.activeElement.classList.contains('agent-answers'))); i++) await page.keyboard.press('Shift+Tab');
    out.focus = await page.evaluate(() => { const a = document.activeElement, cs = getComputedStyle(a); return { cls: a.className, outline: cs.outlineStyle + ' ' + cs.outlineWidth }; });
    const before = await page.evaluate(() => document.querySelector('.agent-answers').scrollTop);
    await page.keyboard.press('Home');
    await page.waitForTimeout(400);
    out.keys = { before: before, after: await page.evaluate(() => document.querySelector('.agent-answers').scrollTop) };
  } catch (e) {
    out.fatal = e.message.slice(0, 800);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
