// APPGAP4 (d12, VL4d): the map's next-step buttons in Chromium (tests/test_appgap4_map_buttons.py runs the hosted app on
// localhost with KRUSGRAPH_STUDIO_VIEW and KRUSGRAPH_STUDIO_SPLIT on). The sign-in takes AP1's real path; the chat walks
// the sample shop. A map button is pressed from the keyboard (Tab to it, its focus ring measured, Enter) and must only
// move the focus to the chat's own button for the step: no request to /app/api/step or /app/api/build, no new entry in
// the chat, no dialog. The person's own press in the chat then takes the step. A state with Create as its next step is
// drawn into the view (KrusgraphStudio.draw, the view's own entry) to press a button whose step writes.
//
// Usage: node appgap4_map_buttons_browser.js <origin> <width> <height> <scheme> <axe.min.js> [screenshot prefix]
// Prints JSON {errors, split, buttons, ring, decide, answers, dry, create, steps, builds, violations, overflow}.
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], steps: 0, builds: 0, violations: [], overflow: 0 };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (r.url().endsWith('/app/api/build')) out.builds += 1;
    if (r.url().endsWith('/app/api/step')) out.steps += 1;
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const split = () => page.evaluate(() => document.querySelector('.app-wrap').classList.contains('kg-split'));
  const snap = async (name) => { if (shot) await page.screenshot({ path: shot + '-' + name + '.png', fullPage: false }); };
  const tab = (name) => page.locator('.studio-tab:visible').filter({ hasText: new RegExp('^' + name + '$') }).first();
  const axe = async (where) => {
    if (!axePath) return;
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect && a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
    await page.evaluate(fs.readFileSync(axePath, 'utf8'));
    const got = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    }, TAGS);
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };
  const openMap = async () => { if (!out.split) { await tab('Map').click(); await page.waitForTimeout(300); } };
  const go = (stage) => page.locator('#studio li.studio-stage[data-stage="' + stage + '"] .studio-go').first();
  // the buttons the map offers, with their words, their note and their size
  const buttons = () => page.evaluate(() => [...document.querySelectorAll('#studio .studio-go')].map((b) => {
    const r = b.getBoundingClientRect();
    const li = b.closest('li.studio-stage');
    return { stage: li.getAttribute('data-stage'), action: b.getAttribute('data-action'), text: b.textContent,
             line: b.closest('p').textContent, h: Math.round(r.height), w: Math.round(r.width), type: b.type,
             right: Math.round(r.right - li.getBoundingClientRect().right) };
  }));
  // Tab to a map button from the stage's own node, as a keyboard user does; read its focus ring
  const tabTo = async (stage, between) => {
    await page.locator('#studio-node-' + stage).focus();
    const got = between ? await between() : null;                 // FLAKE2: what happens on the node before Tab
    for (let i = 0; i < 6; i++) {
      await page.keyboard.press('Tab');
      const on = await page.evaluate(() => !!document.activeElement && document.activeElement.classList.contains('studio-go'));
      if (on) break;
    }
    return page.evaluate(() => {
      const b = document.activeElement;
      const cs = getComputedStyle(b);
      return { on: b.classList.contains('studio-go'), stage: b.closest('li.studio-stage') && b.closest('li.studio-stage').getAttribute('data-stage'),
               visible: b.matches(':focus-visible'), style: cs.outlineStyle, width: parseFloat(cs.outlineWidth) };
    }).then((r) => Object.assign(r, { between: got }));
  };
  // where the focus is after a press, and whether the chat is shown: nothing else may have changed
  const after = () => page.evaluate(() => {
    const a = document.activeElement;
    const chat = document.querySelector('.app-chat');
    const r = a ? a.getBoundingClientRect() : null;
    const sp = a && a.querySelector('span');
    return { inChat: !!a && !!chat && chat.contains(a), inInput: !!a && !!a.closest('#app-input'), inCard: !!a && !!a.closest('.app-dec-opts'),
             words: a ? ((sp || a).textContent || '').trim() : '', chatShown: !!chat && !chat.hidden,
             inView: !!r && r.top >= 0 && r.bottom <= window.innerHeight, visible: !!a && a.matches(':focus-visible'),
             entries: document.querySelectorAll('#app-log > li').length, dialog: !!document.querySelector('dialog[open]'),
             live: (document.getElementById('studio-go-live') || {}).textContent || '' };
  });
  const entries = () => page.evaluate(() => document.querySelectorAll('#app-log > li').length);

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
    await page.waitForFunction(() => {
      const li = document.querySelector('#studio li.studio-stage[data-stage="decisions"]');
      return !!li && !!li.querySelector('.studio-go');
    }, null, { timeout: 20000 });
    await page.waitForTimeout(700);
    out.buttons = await buttons();
    await axe('check');
    await snap('check');

    // 1. Decide before the card is open: the map goes to the chat's own "Next: Decide", and sends nothing
    out.ring = await tabTo('decisions');
    let steps = out.steps, builds = out.builds, n = await entries();
    await page.keyboard.press('Enter');
    await page.waitForTimeout(900);
    out.decide = Object.assign(await after(), { steps: out.steps - steps, builds: out.builds - builds, added: (await entries()) - n });
    await snap('decide-chip');
    // the person's own press in the chat takes the step
    await page.keyboard.press('Enter');
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(900);

    // 2. Decide with the card open: the map opens its answers in the chat, the first focused
    await openMap();
    await page.waitForFunction(() => !!document.querySelector('#studio li.studio-stage[data-stage="decisions"] .studio-go'), null, { timeout: 20000 });
    await tabTo('decisions');
    steps = out.steps; builds = out.builds; n = await entries();
    await page.keyboard.press('Enter');
    await page.waitForTimeout(900);
    out.answers = Object.assign(await after(), { steps: out.steps - steps, builds: out.builds - builds, added: (await entries()) - n });
    await axe('answers');
    await snap('decide-answers');
    // FLAKE2: the map's first read after Accept is held (below the split it is Map's; in the split, the read after the
    // step), so the map still shows the state from before Accept when the dry run's stage is reached with the keyboard
    const held = [];
    let holding = true;
    await page.route('**/app/api/studio', async (route) => {
      const r = await route.fetch();
      if (holding) await new Promise((ok) => held.push(ok));
      await route.fulfill({ response: r });
    });
    await page.locator('.app-dec-opts .app-chip', { hasText: /^Accept/ }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await chip('Next: Dry run').waitFor({ timeout: 30000 });
    await page.waitForTimeout(600);

    // 3. The dry run's stage: the map goes to the chat's "Next: Dry run"; it runs only when the person presses it
    await openMap();
    await page.waitForFunction(() => {
      const b = document.querySelector('#studio li.studio-stage[data-stage="dry_runs"] .studio-go');
      return !!b && b.getAttribute('data-action') === 'dry_run';
    }, null, { timeout: 20000 });
    // FLAKE2: the held read's answer is drawn while the focus is on the stage's node, and only then is Tab pressed: the
    // drawing must leave the focus where it was, so Tab reaches this stage's button and not an earlier stage's
    const kept = await tabTo('dry_runs', async () => {
      await page.evaluate(() => document.querySelector('#studio li.studio-stage[data-stage="dry_runs"]').setAttribute('data-flake2', '1'));
      for (let i = 0; i < 100 && !held.length; i++) await page.waitForTimeout(100);
      const was = held.length;
      holding = false;
      held.splice(0).forEach((ok) => ok());
      await page.waitForFunction(() => !document.querySelector('#studio li.studio-stage[data-stage="dry_runs"]').hasAttribute('data-flake2'), null, { timeout: 20000 }).catch(() => null);
      return page.evaluate((w) => ({ held: w, redrawn: !document.querySelector('#studio li.studio-stage[data-stage="dry_runs"]').hasAttribute('data-flake2'),
                                     kept: (document.activeElement || {}).id || '' }), was);
    });
    steps = out.steps; builds = out.builds; n = await entries();
    await page.keyboard.press('Enter');
    await page.waitForTimeout(900);
    out.dry = Object.assign(await after(), kept.between, { pressed: kept.stage, steps: out.steps - steps, builds: out.builds - builds, added: (await entries()) - n });

    // 4. A step that writes: a state whose Built stage names Create, drawn by the view's own entry. The press focuses
    // the chat's buttons and says Create is not offered there now; no build request, no confirm dialog
    await openMap();
    out.create = await page.evaluate(() => {
      const st = JSON.parse(JSON.stringify(window.KrusgraphStudio.state()));
      st.stages.forEach((s) => { if (s.id === 'built') { s.next = { action: 'create', label: 'Create 3 items\u2026', writes: true }; s.why = null; } });
      window.KrusgraphStudio.draw(st);
      const b = document.querySelector('#studio li.studio-stage[data-stage="built"] .studio-go');
      return b ? { text: b.textContent, line: b.closest('p').textContent } : null;
    });
    await tabTo('built');
    steps = out.steps; builds = out.builds; n = await entries();
    await page.keyboard.press('Enter');
    await page.waitForTimeout(900);
    Object.assign(out.create || (out.create = {}), await after(), { steps: out.steps - steps, builds: out.builds - builds, added: (await entries()) - n });
    await axe('create');
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    await snap('create');
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await page.unrouteAll({ behavior: 'wait' });                   // an answer that is still on its way through the route is waited for
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
