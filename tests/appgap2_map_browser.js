// APPGAP2 PR 1: the studio view's skeleton while the map is read, and the map's words for someone who has only /app, in
// Chromium (tests/test_appgap2_map.py runs the hosted app on localhost with KRUSGRAPH_STUDIO_VIEW and
// KRUSGRAPH_STUDIO_SPLIT on and the synthetic SAP demo behind "Use my own Fabric"). The sign-in takes AP1's real path.
// The first read of the map's state is held back by the browser until the skeleton has been measured: from 1100 px it
// is the read the split view makes at once; below it the read Map makes. Then the sample's Check, and the Source and
// Lineage stages' words are read from the map.
//
// Usage: node appgap2_map_browser.js <origin> <width> <height> <scheme> <axe.min.js> [screenshot prefix]
// While it is held, Map is pressed again below 1100 px (and the chat's own read comes from 1100 px): nothing is sent
// beside the held read and the skeleton still stands (FLAKE1).
//
// Prints JSON {errors, split, held, besideHeld, loading: {...}, stillLoading: {...}, loaded: {...}, words: {...}, builds,
// violations, overflow}.
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], builds: 0, violations: [], overflow: 0, held: 0 };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.url().endsWith('/app/api/build')) out.builds += 1; });
  let release = null;
  const released = new Promise((r) => { release = r; });
  let heldOne = false, holding = false;
  out.besideHeld = 0;
  await page.route('**/app/api/studio', async (route) => {
    const body = route.request().postData() || '';
    if (body.indexOf('"state"') >= 0 && holding) out.besideHeld += 1;   // FLAKE1: a read sent while the first is held
    if (!heldOne && body.indexOf('"state"') >= 0 && body.indexOf('since') < 0) {   // the first read of the map: held
      heldOne = true;
      holding = true;
      out.held += 1;
      await released;
    }
    await route.continue();
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const split = () => page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
  const snap = async (name) => { if (shot) await page.screenshot({ path: shot + '-' + name + '.png', fullPage: false }); };
  const tab = (name) => page.locator('.studio-tab:visible').filter({ hasText: new RegExp('^' + name + '$') }).first();
  const axe = async (where, done) => {
    if (!axePath) return;
    if (done) await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async (tags) => {
      const x = await window.axe.run('#studio', { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    }, TAGS);
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };
  const look = () => page.evaluate(() => {
    const sec = document.getElementById('studio');
    const sk = sec.querySelector('.studio-skel');
    const r = sk ? sk.getBoundingClientRect() : null;
    const blocks = sk ? [...sk.querySelectorAll('.studio-skel-b')] : [];
    return { busy: sec.getAttribute('aria-busy'), skel: !!sk && !sk.hidden && getComputedStyle(sk).display !== 'none',
             skelHidden: sk ? sk.getAttribute('aria-hidden') : null, skelHeight: r ? Math.round(r.height) : 0,
             blocks: blocks.length, stagesBlocks: sk ? sk.querySelectorAll('.studio-skel-stage').length : 0,
             blocksDrawn: blocks.filter((b) => b.getBoundingClientRect().height >= 40).length,
             skelText: sk ? sk.textContent : null, when: (sec.querySelector('.studio-when') || {}).textContent || '',
             stages: sec.querySelectorAll('li.studio-stage').length, seen: !sec.hidden };
  });

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('Try the sample').waitFor({ timeout: 20000 });
    out.split = await split();
    if (!out.split) await tab('Map').click();           // below 1100 px the map is read when Map is pressed
    await page.waitForFunction(() => { const s = document.querySelector('#studio .studio-skel'); return !!s && !s.hidden; }, null, { timeout: 20000 });
    out.loading = await look();
    await axe('loading', false);
    await snap('loading');
    // FLAKE1: a step in the chat (from 1100 px) or Map pressed again (below it) asks for a read while the first is held:
    // it waits for that one instead of answering beside it and taking the skeleton away
    if (!out.split) { await tab('Chat').click(); await tab('Map').click(); }
    await page.waitForTimeout(400);                       // past the chat's 300 ms wait before its read
    out.stillLoading = await look();
    holding = false;
    release();
    await page.waitForFunction(() => document.querySelectorAll('#studio li.studio-stage').length === 7, null, { timeout: 20000 });
    out.loaded = await look();
    out.readAgain = await page.evaluate(() => {           // a read with a state already drawn keeps the map, no skeleton
      const b = [...document.querySelectorAll('#studio .studio-tools button')].filter((x) => x.textContent === 'Read again')[0];
      b.click();
      const sk = document.querySelector('#studio .studio-skel');
      return { skel: !sk.hidden, stages: document.querySelectorAll('#studio li.studio-stage').length };
    });
    if (!out.split) await tab('Chat').click();

    await named('Try the sample').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    if (!out.split) await tab('Map').click();
    await page.waitForFunction(() => {
      const li = document.querySelector('#studio li.studio-stage[data-stage="plan"]');
      return !!li && li.classList.contains('st-checked');
    }, null, { timeout: 20000 });
    await page.waitForTimeout(700);
    out.words = await page.evaluate(() => {
      const next = (id) => ((document.querySelector('#studio li.studio-stage[data-stage="' + id + '"] .studio-next') || {}).textContent || '');
      return { source: next('source'), lineage: next('lineage'), text: document.getElementById('studio').innerText };
    });
    await axe('check', true);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await snap('check');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
