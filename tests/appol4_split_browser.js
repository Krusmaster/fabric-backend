// APPOL4 (4): /app's split view gives the conversation its column, the map says its time in words and the agent pane's
// own text is short, in Chromium (tests/test_appol4_split_browser.py runs the hosted app of
// tests/test_vl6_split_agent.py, every switch on). Walked: the workspace chips, demo, Next: Check, then the column's
// tab "Ask the data agent". Read: the heights of the head, the column's tabs, the log, the buttons and the typed-choice
// box; the head with its longest status; the buttons' row with forty names in it; every <time> of the map and any raw
// ISO time left in its text; the pane's two texts and where its question box ends; with axe-core (the pinned copy) and
// the page's sideways overflow. With the state's time answered in another form (mode "odd") the map draws it as it came.
//
// Usage: node appol4_split_browser.js <origin> <width> <height> <scheme> <axe.min.js> <mode: full|odd> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, mode, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {}, sizes: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  if (mode === 'odd') {
    await page.route('**/app/api/studio', async (route) => {
      const r = await route.fetch();
      const body = await r.json();
      if (body && body.checks && body.checks.checked_at) body.checks.checked_at = 'this morning';
      await route.fulfill({ response: r, json: body });
    });
  }
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const sizes = () => page.evaluate(() => {
    const box = (s) => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.getBoundingClientRect() : null; };
    const h = (s) => { const r = box(s); return r ? Math.round(r.height) : null; };
    const label = box('#app-say label'), field = box('#app-say input');
    return { split: !!document.querySelector('.app-wrap.kg-split'), chat: h('.app-chat'), head: h('.app-head'), tabs: h('.agent-tabs'), log: h('#app-log'), sofar: h('.app-sofar') || 0,
      input: h('#app-input'), say: h('#app-say'), out: h('.app-out button'), title: h('.app-head h1'), fig: h('.app-head .app-fig'),
      headLine: (document.querySelector('.app-head .app-title > p') || {}).innerText || '',
      sayBeside: label && field ? label.right <= field.left && label.top < field.bottom && label.bottom > field.top : null,
      small: Array.from(document.querySelectorAll('.app-chat button, .app-chat input, .app-chat summary')).filter((e) => e.checkVisibility() && e.getBoundingClientRect().height < 43.5)
        .map((e) => (e.innerText || e.id || e.tagName) + ' ' + Math.round(e.getBoundingClientRect().height)) };
  });
  async function audit(where) {
    await page.waitForTimeout(400);
    out.sizes[where] = await sizes();
    // the newest bubble rises in from opacity .3: let every finite animation end (3 s at most) before axe reads the colours
    await page.evaluate(() => Promise.all(document.getAnimations().filter((x) => x.effect && x.effect.getComputedTiming().iterations !== Infinity).map((x) => Promise.race([x.finished.catch(() => null), new Promise((ok) => setTimeout(ok, 3000))]))));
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
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: 20000 });
    await audit('workspace');
    await named('demo').click();
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    if (mode === 'odd') await page.locator('.studio-tab', { hasText: 'Map' }).first().click();     // below the split width the map is a tab
    await page.waitForFunction(() => /counted/.test((document.querySelector('.studio-when') || {}).textContent || '') && !/Nothing counted/.test(document.querySelector('.studio-when').textContent), null, { timeout: 30000 });
    await audit('check');
    // the map's times: each <time>, and any text of the map that still holds a raw ISO time
    out.times = await page.evaluate(() => Array.from(document.querySelectorAll('.studio time')).map((t) => ({ text: t.textContent, datetime: t.getAttribute('datetime'), sentence: t.parentNode.textContent, cls: t.parentNode.className })));
    out.raw = await page.evaluate(() => {
      const w = document.createTreeWalker(document.querySelector('.studio'), NodeFilter.SHOW_TEXT), hits = [];
      for (let n = w.nextNode(); n; n = w.nextNode()) if (/\d{4}-\d\d-\d\dT\d\d:\d\d/.test(n.nodeValue)) hits.push(n.nodeValue);
      return hits;
    });
    if (mode === 'full') {
      // the head with its longest status, as verify_build's card sets it
      out.longStatus = await page.evaluate(() => {
        const w = document.querySelector('#app-phase .app-phase-w'), was = w.textContent;
        w.textContent = 'Differs from the dry run';
        const head = document.querySelector('.app-head'), pill = document.getElementById('app-phase').getBoundingClientRect(), bye = document.querySelector('.app-out').getBoundingClientRect();
        const got = { head: Math.round(head.getBoundingClientRect().height), clear: pill.right <= bye.left + 1, inside: pill.left >= head.getBoundingClientRect().left };
        w.textContent = was;
        return got;
      });
      // forty names in the buttons' row: the row scrolls and the log keeps its room
      out.many = await page.evaluate(() => {
        const set = document.querySelector('#app-input .app-chips'), first = set.querySelector('.app-chip');
        const added = [];
        for (let i = 0; i < 40; i++) { const c = first.cloneNode(true); c.querySelector('span').textContent = 'alpha_workspace_' + i; set.appendChild(c); added.push(c); }
        const input = document.getElementById('app-input'), chat = document.querySelector('.app-chat'), log = document.getElementById('app-log'), sofar = document.querySelector('.app-sofar');
        const got = { input: Math.round(input.getBoundingClientRect().height), chat: Math.round(chat.getBoundingClientRect().height), log: Math.round(log.getBoundingClientRect().height), sofar: sofar && sofar.checkVisibility() ? Math.round(sofar.getBoundingClientRect().height) : 0,
          scrolls: input.scrollHeight > input.clientHeight + 1, overflowY: getComputedStyle(input).overflowY };
        added.forEach((c) => c.remove());
        return got;
      });
      await page.locator('.agent-tab', { hasText: 'Ask the data agent' }).click();
      await page.locator('.agent-suggest .agent-chip').first().waitFor({ timeout: 20000 });
      await audit('agent');
      out.pane = await page.evaluate(() => ({ lede: document.querySelector('.agent-lede').innerText, note: document.querySelector('.agent-suggest > p.muted').innerText,
        hint: document.getElementById('agent-q-hint').innerText, ledeHeight: Math.round(document.querySelector('.agent-lede').getBoundingClientRect().height),
        qBottom: Math.round(document.querySelector('.agent-q').getBoundingClientRect().bottom), askBottom: Math.round(document.querySelector('.agent-send').getBoundingClientRect().bottom),
        boxFirst: !!(document.querySelector('.agent-q').compareDocumentPosition(document.querySelector('.agent-suggest')) & Node.DOCUMENT_POSITION_FOLLOWING), view: window.innerHeight }));
    }
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-800);
  }
  await page.unrouteAll({ behavior: 'wait' });                   // an answer that is still on its way through the route is waited for
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
