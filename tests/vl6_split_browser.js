// VL6: the split view and the agent pane in /app, in Chromium (tests/test_vl6_split_agent.py runs the hosted app on
// localhost with the synthetic SAP demo, KRUSGRAPH_STUDIO_VIEW, KRUSGRAPH_STUDIO_SPLIT and KRUSGRAPH_AGENT_PANE on, and
// a fake data agent). The sign-in takes AP1's real path; the chat is driven by its own buttons up to the dry run.
//
// Usage: node vl6_split_browser.js <origin> <width> <height> <scheme> <fixtures.json> <axe.min.js> <mode: full|none> [shots dir]
// Prints JSON {errors, violations, split, counted, order, pane, overflow, minTarget, reducedMotion, control, countedOpen, ...}.
// Below 1100 px the view is one control of three (Guided path | Ask the data agent | Map); from 1100 px the chat column
// has its own two tabs and the map stands beside it.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, fixturesPath, axePath, mode, shots] = process.argv.slice(2);
const FIXTURES = JSON.parse(fs.readFileSync(fixturesPath, 'utf8'));
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const W = Number(width);

async function signIn(context, page) {
  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
}

async function axe(page, where) {
  await settle(page); await page.evaluate(AXE);
  const r = await page.evaluate(async (tags) => {
    const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
    return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, target: n.target.join(' '), html: n.html.slice(0, 160) })));
  }, TAGS);
  return r.map((v) => ({ ...v, where }));
}

async function shot(page, name) {
  if (!shots) return;
  fs.mkdirSync(shots, { recursive: true });
  await shoot(page, page, { path: path.join(shots, name) });
}

// a choice in whichever view control is shown: the one control of three below 1100 px, the chat column's tabs above
async function choose(page, label) {
  await page.locator('.studio-tab:visible, .agent-tab:visible').filter({ hasText: new RegExp('^' + label + '$') }).first().click();
}
const pressed = (page) => page.evaluate(() => [...document.querySelectorAll('.studio-tab, .agent-tab')]
  .filter((b) => b.offsetParent && b.getAttribute('aria-pressed') === 'true').map((b) => b.textContent));

// the chat's own buttons, the first one each time, until a button whose label matches `stop` (clicked when `click`)
async function drive(page, stop, click, onStep) {
  for (let i = 0; i < 10; i++) {
    await page.locator('#app-input .app-chip').first().waitFor({ timeout: 20000 });
    await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true', null, { timeout: 20000 });
    const labels = await page.locator('#app-input .app-chip').allInnerTexts();
    const hit = labels.findIndex((l) => stop.test(l));
    if (hit >= 0) {
      if (click) await page.locator('#app-input .app-chip').nth(hit).click();
      return labels[hit];
    }
    await page.locator('#app-input .app-chip').first().click();
    await page.waitForTimeout(600);
    if (onStep) await onStep(labels[0]);
  }
  throw new Error('the chat never offered ' + stop);
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, deviceScaleFactor: 2 });
  const page = await context.newPage();
  const out = { errors: [], violations: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  let recording = null;
  page.on('request', (r) => { if (recording && r.url().includes('/app/api/')) recording.push(r.url()); });
  await signIn(context, page);
  await page.locator('.app-chip').first().waitFor({ timeout: 15000 });

  if (mode === 'none') {                              // no data agent in the workspace: the pane offers the dry run
    await drive(page, /dry run/i, false);
    await choose(page, 'Ask the data agent');
    await page.waitForFunction(() => { const s = document.querySelector('.agent-status'); return s && s.getAttribute('data-kind') && s.getAttribute('data-kind') !== 'ready' && s.querySelector('button'); }, null, { timeout: 15000 });
    const status = page.locator('.agent-status');
    out.none = { kind: await status.getAttribute('data-kind'), text: await status.innerText(), button: await status.locator('button').innerText() };
    out.violations.push(...await axe(page, 'pane, no agent'));
    await shot(page, `agent-none-${W}-${scheme}.png`);
    // "Go to the dry run" only moves the focus: no request, no new entry in the chat, the same buttons offered
    const chips = () => page.locator('#app-input .app-chip').evaluateAll((ns) => ns.map((n) => n.textContent.replace(/\s+/g, ' ').trim()));
    const logCount = () => page.locator('#app-log > *').count();
    const before = { log: await logCount(), chips: await chips() };
    recording = [];
    await status.locator('button').click();
    await page.waitForTimeout(1200);
    out.none.requestsAfterGo = recording;
    recording = null;
    out.none.logSame = (await logCount()) === before.log;
    out.none.chipsSame = JSON.stringify(await chips()) === JSON.stringify(before.chips);
    out.none.focusAfter = await page.evaluate(() => (document.activeElement && document.activeElement.textContent || '').replace(/\s+/g, ' ').trim());
    await browser.close();
    process.stdout.write(JSON.stringify(out));
    return;
  }

  // the chat's own steps, up to the dry run; at 1100 px and up the map is read again after each step
  out.redrawnAfterStep = false;
  await drive(page, /dry run/i, true, async (label) => {
    if (W < 1100 || !/check/i.test(label)) return;
    // APTEST1: wait for the map to be read again (a fixed 900 ms was too short on a busy runner), then record it
    out.redrawnAfterStep = await page.locator('.studio-counted .studio-kpi:not(.none)').first()
      .waitFor({ timeout: ANSWER_MS }).then(() => true, () => false);
  });
  await page.locator('#app-input .app-chip', { hasText: /create/i }).first().waitFor({ timeout: 30000 });
  if (W >= 1100) await page.waitForFunction(() => [...document.querySelectorAll('.studio-word')].some((n) => n.textContent === 'Dry run ready'), null, { timeout: 15000 });
  await page.waitForTimeout(500);

  const box = (sel) => page.evaluate((s) => { const n = document.querySelector(s); if (!n) return null; const r = n.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, height: r.height }; }, sel);
  out.split = await page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
  out.barHidden = await page.evaluate(() => document.querySelector('.studio-bar').hidden);
  out.chatVisible = await page.locator('.app-chat').isVisible();
  out.mapVisible = await page.locator('#studio').isVisible();
  const chat = await box('.app-chat'), input = await box('#app-input'), map = await box('#studio');
  out.chatRight = chat.right; out.chatBottom = chat.bottom; out.chatHeight = chat.height;
  // APPAR1: the input row is the buttons and, under them while shown, the box for a typed choice (#app-say)
  const say = await page.evaluate(() => { const n = document.getElementById('app-say'); return n && !n.hidden ? n.getBoundingClientRect().bottom : 0; });
  out.inputBottom = input ? Math.max(input.bottom, say) : 0; out.mapRight = map ? map.right : 0;
  out.counted = await page.evaluate(() => ({
    kpis: [...document.querySelectorAll('.studio-kpi')].map((n) => n.innerText.replace(/\s+/g, ' ').trim()),
    brief: (document.querySelector('.studio-counted-brief') || {}).textContent || '',
    rows: document.querySelectorAll('.studio-ck-every tbody tr').length,
    rules: [...document.querySelectorAll('.studio-ck-every tbody td:nth-child(2)')].map((n) => n.textContent).filter(Boolean),
    results: [...new Set([...document.querySelectorAll('.studio-ck-every tbody td:nth-child(3)')].map((n) => n.textContent))],
  }));
  out.chatLive = await page.locator('#app-log').getAttribute('aria-live');
  if (W >= 1100) {
    out.violations.push(...await axe(page, 'split, dry run ready'));
    await shot(page, `split-${W}-${scheme}-dry-run-ready.png`);
  } else {
    out.violations.push(...await axe(page, 'chat tab, dry run ready'));
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    await shot(page, `chat-${W}-${scheme}.png`);
  }

  // below 1100 px: one control of three, before the chat, the pane and the map; the column's own tabs are hidden
  if (W < 1100) {
    out.control = await page.evaluate(() => {
      const bar = document.querySelector('.studio-bar');
      const pos = (a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
      const ids = ['app-log', 'agent-pane', 'studio'].map((i) => document.getElementById(i));
      return {
        buttons: [...bar.querySelectorAll('button')].map((b) => b.textContent),
        controls: [...bar.querySelectorAll('button')].map((b) => b.getAttribute('aria-controls')),
        role: bar.getAttribute('role'), label: bar.getAttribute('aria-label'),
        agentTabsHidden: document.querySelector('.agent-tabs').hidden && !document.querySelector('.agent-tabs').offsetParent,
        visibleControls: [...document.querySelectorAll('.studio-bar, .agent-tabs')].filter((n) => n.offsetParent).length,
        first: pos(bar, ids[0]) && pos(ids[0], ids[1]) && pos(ids[1], ids[2]),
      };
    });
    out.control.pressed = { start: await pressed(page) };
  }

  // the pane: a second tab in the chat column (from 1100 px), the second choice of the one control (below)
  recording = [];
  await choose(page, 'Ask the data agent');
  await page.locator('.agent-form').waitFor({ state: 'visible', timeout: 15000 });
  out.answersLive = await page.locator('.agent-answers').getAttribute('aria-live');
  // keyboard order: from the column's first tab, Tab walks the chat, then the pane, then the map
  if (W >= 1100) {
    await page.locator('.agent-tab').first().focus();
    const seq = [];
    for (let i = 0; i < 60; i++) {
      const where = await page.evaluate(() => {
        const a = document.activeElement;
        if (!a) return 'other';
        if (a.closest('#agent-pane')) return 'pane';
        if (a.closest('#studio')) return 'map';
        if (a.closest('.app-chat')) return 'chat';
        return 'other';
      });
      if (where !== 'other' && seq[seq.length - 1] !== where) seq.push(where);
      if (where === 'map') break;
      await page.keyboard.press('Tab');
    }
    out.order = seq;
  } else {
    out.order = await page.evaluate(() => {
      const parts = [['chat', document.getElementById('app-log')], ['pane', document.getElementById('agent-pane')], ['map', document.getElementById('studio')]];
      return parts.sort((a, b) => (a[1].compareDocumentPosition(b[1]) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1)).map((x) => x[0]);
    });
  }
  async function askIt(q, how) {
    const n = await page.locator('.agent-turn').count();
    await page.locator('#agent-q').fill(q);
    if (how === 'enter') { await page.locator('#agent-q').focus(); await page.keyboard.press('Enter'); } else await page.locator('.agent-send').click();
    await page.waitForFunction((k) => { const t = document.querySelectorAll('.agent-turn'); return t.length > k && t[k].getAttribute('data-kind'); }, n, { timeout: 15000 });
    const li = page.locator('.agent-turn').nth(n);
    return { kind: await li.getAttribute('data-kind'), text: (await li.innerText()).replace(/\s+/g, ' ') };
  }
  out.pane = {};
  out.pane.answer = await askIt('How many open orders does Alpha AB have?', 'enter');
  if (W >= 1100 && scheme === 'light') await shot(page, `agent-answer-${W}-${scheme}.png`);
  out.pane.consent = await askIt('consent please', 'click');
  out.pane.error = await askIt('an error now', 'click');
  out.pane.requests = recording;
  recording = null;
  out.violations.push(...await axe(page, 'pane with answers'));
  if (W < 1100) {
    out.control.pressed.ask = await pressed(page);
    out.control.askShows = { log: await page.locator('#app-log').isVisible(), pane: await page.locator('#agent-pane').isVisible(), map: await page.locator('#studio').isVisible() };
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    await shot(page, `agent-${W}-${scheme}.png`);
  }
  out.minTarget = await page.locator('.agent-tab, .studio-tab, .agent-pane .btn, .agent-q, .studio-tools .btn, .studio-ck-every summary, .studio-counted-sum').evaluateAll(
    // a box's height read back from fractional positions can come out a float hair under its CSS size (43.99997 for
    // 44): round to Chromium's layout unit, 1/64 px, before comparing
    (ns) => Math.min(...ns.filter((n) => n.offsetParent).map((n) => Math.round(n.getBoundingClientRect().height * 64) / 64)));
  out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  if (W < 1100) {                                     // the third choice: the map, with what was counted
    await choose(page, 'Map');
    await page.locator('.studio-stage').first().waitFor({ state: 'visible', timeout: 15000 });
    await page.waitForTimeout(400);
    out.control.pressed.map = await pressed(page);
    out.control.mapShows = { log: await page.locator('#app-log').isVisible(), pane: await page.locator('#agent-pane').isVisible(), map: await page.locator('#studio').isVisible() };
    out.violations.push(...await axe(page, 'map choice'));
    out.overflow = Math.max(out.overflow, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    await shot(page, `map-${W}-${scheme}.png`);
  }
  await choose(page, 'Guided path');
  if (W < 1100) out.control.pressed.guided = await pressed(page);

  // reduced motion: a newly counted row is marked without an animation
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.evaluate((f) => { window.KrusgraphStudio.draw(f.checked_waits); window.KrusgraphStudio.draw(f.failed); }, FIXTURES);
  out.reducedMotion = await page.evaluate(() => { const n = document.querySelector('.studio-counted tr.is-new'); return n ? getComputedStyle(n).animationName : 'no new row'; });
  out.overflow = Math.max(out.overflow, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));

  // "What was counted" opens itself while a key or link fails or was not counted and closes when every one holds;
  // the person's own open or close is kept until that verdict changes
  const openNow = () => page.evaluate(() => { const d = document.querySelector('.studio-counted-box'); return { open: d.open, attention: d.getAttribute('data-attention') }; });
  out.countedOpen = {};
  for (const name of ['dry_run_ready', 'failed']) {
    await page.evaluate((st) => window.KrusgraphStudio.draw(st), FIXTURES[name]);
    out.countedOpen[name] = await openNow();
  }
  await page.locator('.studio-counted-sum').click();            // the person closes it while a link fails
  await page.evaluate((st) => window.KrusgraphStudio.draw(st), FIXTURES.failed);
  out.countedOpen.closedByHand = await openNow();
  await page.evaluate((st) => window.KrusgraphStudio.draw(st), FIXTURES.dry_run_ready);
  await page.evaluate((st) => window.KrusgraphStudio.draw(st), FIXTURES.failed);
  out.countedOpen.failsAgain = await openNow();
  out.html = await page.content();
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch(async (e) => {
  process.stderr.write(String(e && e.stack || e));
  process.exit(1);
});
