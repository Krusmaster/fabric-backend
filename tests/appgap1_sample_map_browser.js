// APPGAP1: the studio view's map on the sample shop, in Chromium (tests/test_appgap1_sample_map.py runs the hosted app on
// localhost with KRUSGRAPH_STUDIO_VIEW and KRUSGRAPH_STUDIO_SPLIT on and the synthetic SAP demo behind "Use my own
// Fabric"). The sign-in takes AP1's real path. Walked: "Try the sample", its Check, one decision (Accept), Next: Dry run,
// then "Use my own Fabric". At each stop the map's stages are read (data-stage, its st-* class, "Now"), and whether the
// stage marked Now is inside the map's visible area. From 1100 px the map stands beside the chat and is read after
// every step; below it the map is read when Map is pressed.
//
// Usage: node appgap1_sample_map_browser.js <origin> <width> <height> <scheme> <axe.min.js> [screenshot prefix]
// Prints JSON {errors, split, stops: {where: {stages: {id: status}, now, nowVisible, when}}, builds, violations, overflow}.
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], stops: {}, builds: 0, violations: [], overflow: 0 };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.url().endsWith('/app/api/build')) out.builds += 1; });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const split = () => page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
  const snap = async (name) => { if (shot) await page.screenshot({ path: shot + '-' + name + '.png', fullPage: false }); };
  const openMap = async () => {
    if (await split()) return;
    await page.locator('.studio-tab:visible').filter({ hasText: /^Map$/ }).first().click();
  };
  const backToChat = async () => {
    if (await split()) return;
    await page.locator('.studio-tab:visible').filter({ hasText: /^Chat$/ }).first().click();
  };
  const waitStage = (id, status) => page.waitForFunction(([i, s]) => {
    const li = document.querySelector('#studio li.studio-stage[data-stage="' + i + '"]');
    return !!li && li.classList.contains('st-' + s);
  }, [id, status], { timeout: 20000 });
  const read = async (where) => {
    await page.waitForTimeout(700);                    // a smooth scroll ends
    out.stops[where] = await page.evaluate(() => {
      const sec = document.getElementById('studio');
      const stages = {};
      document.querySelectorAll('#studio li.studio-stage').forEach((li) => {
        const st = [...li.classList].find((c) => c.indexOf('st-') === 0);
        stages[li.getAttribute('data-stage')] = st ? st.slice(3) : '';
      });
      const now = document.querySelector('#studio li.studio-stage.is-current');
      let visible = false;
      if (now) {
        const a = now.getBoundingClientRect(), b = sec.getBoundingClientRect();
        const top = Math.max(b.top, 0), bottom = Math.min(b.bottom, window.innerHeight);
        visible = a.top >= top - 1 && a.top < bottom - 40;
      }
      const f = document.querySelector('#studio figure.studio-graph');
      let graphVisible = false;
      if (f && !f.hidden) {
        const a = f.getBoundingClientRect(), b = sec.getBoundingClientRect();
        graphVisible = a.top >= Math.max(b.top, 0) - 1 && a.top < Math.min(b.bottom, window.innerHeight) - 80;
      }
      return { graphVisible, stages, now: now ? now.getAttribute('data-stage') : null, nowCurrent: now ? now.getAttribute('aria-current') : null,
               nowTag: now ? (now.querySelector('.studio-now') || {}).textContent || '' : '', nowVisible: visible,
               when: (document.querySelector('#studio .studio-when') || {}).textContent || '',
               graph: (() => {                                   // APPGAP1 PR 2: the drawn map
                 const f = document.querySelector('#studio figure.studio-graph');
                 if (!f || f.hidden) return null;
                 const svg = f.querySelector('svg');
                 const sc = f.querySelector('.studio-graph-scroll');
                 return { boxes: f.querySelectorAll('.g-table').length, names: [...f.querySelectorAll('.g-table text')].map((t) => t.textContent),
                          edges: [...f.querySelectorAll('path.g-edge')].map((p) => p.getAttribute('class')),
                          caption: (f.querySelector('figcaption') || {}).textContent || '', label: svg ? svg.getAttribute('aria-label') : '',
                          legend: [...f.querySelectorAll('.studio-graph-legend li')].map((l) => l.textContent),
                          scrolls: sc ? sc.scrollWidth > sc.clientWidth + 1 : false, html: f.innerHTML.indexOf('<script') };
               })() };
    });
  };
  const axe = async (where) => {
    if (!axePath) return;
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async (tags) => {
      const x = await window.axe.run('#studio', { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    }, TAGS);
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('Try the sample').waitFor({ timeout: 20000 });
    out.split = await split();
    await named('Try the sample').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await openMap();
    await waitStage('plan', 'checked');
    await read('check');
    await axe('check');
    await snap('check');
    await backToChat();

    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(900);                    // PR 3: the smooth scroll to the waiting card's answers ends
    out.decideOpts = await page.evaluate(() => {
      const b = document.querySelector('#app-log li:last-child .app-dec:not(.folded) .app-dec-opts .app-chip');
      const log = document.getElementById('app-log');
      if (!b) return null;
      const r = b.getBoundingClientRect(), l = log.getBoundingClientRect();
      const top = Math.max(l.top, 0), bottom = Math.min(l.bottom, window.innerHeight);
      const input = document.getElementById('app-input').getBoundingClientRect();
      return { inLog: r.top >= top - 1 && r.bottom <= bottom + 1, aboveInput: r.bottom <= input.top + 1 || input.top >= window.innerHeight };
    });
    if (!(await split())) {                            // PR 3: scrolled down a long chat, the tabs stay in view above the chat's head
      await page.evaluate(() => { const c = document.querySelector('.app-chat').getBoundingClientRect(); window.scrollTo({ top: c.bottom + window.scrollY - window.innerHeight, behavior: 'instant' }); });
      await page.waitForTimeout(400);
      out.sticky = await page.evaluate(() => {
        const bar = document.querySelector('.studio-bar').getBoundingClientRect();
        const head = document.querySelector('.app-chat > .app-head').getBoundingClientRect();
        return { barTop: Math.round(bar.top), barBottom: Math.round(bar.bottom), headTop: Math.round(head.top), scrolled: window.scrollY };
      });
      await snap('decide-scrolled');
      // a tab pressed from far down the chat: the view it shows starts in view, not under the sticky tabs and head
      out.mapFromBelow = await page.evaluate(() => {    // measured in the click's own task, before the map is read and followed
        const tab = [...document.querySelectorAll('.studio-tab')].filter((b) => b.offsetParent && b.textContent === 'Map')[0];
        tab.click();
        const h = document.getElementById('studio-h').getBoundingClientRect();
        const bar = document.querySelector('.studio-bar').getBoundingClientRect();
        const e = document.elementFromPoint(h.left + 10, h.top + h.height / 2);
        return { below: h.top >= bar.bottom - 1, seen: !!e && !!e.closest('#studio-h') };
      });
      await page.locator('.studio-tab:visible').filter({ hasText: /^Chat$/ }).first().click();
    }
    await page.locator('.app-dec-opts .app-chip', { hasText: /^Accept/ }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await openMap();
    await waitStage('decisions', 'checked');
    await read('decided');
    await backToChat();

    await chip('Next: Dry run').click();
    await page.locator('ul[aria-label="What the dry run on the sample shop names"]').last().waitFor({ timeout: 30000 });
    await openMap();
    await waitStage('dry_runs', 'dry_run_ready');
    await read('dry run');
    await axe('dry run');
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await snap('dry-run');
    await backToChat();

    await chip('Use my own Fabric').click();
    await named('demo').waitFor({ timeout: 20000 });
    await openMap();
    await waitStage('plan', 'not_started');
    await read('mine');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
