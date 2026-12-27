// APPGAP2 PR 2: the chat column's start in the split view and the fixed "Go to your next step" below it, in Chromium
// (tests/test_appgap2_chat.py runs the hosted app on localhost with KRUSGRAPH_STUDIO_VIEW and KRUSGRAPH_STUDIO_SPLIT on).
// The sign-in takes AP1's real path. At the first step: where Onto's question stands against the buttons. Then the
// sample's Check and Decide: with the page scrolled to its top, whether the fixed button shows, what it names, and where
// a press of it leaves the focus; with Map shown it is gone. After Accept, the same with the next step's primary button.
//
// Usage: node appgap2_chat_browser.js <origin> <width> <height> <scheme> <axe.min.js> [screenshot prefix]
// Prints JSON {errors, split, start: {...}, decide: {...}, pressed: {...}, onMap, decided: {...}, logTop, violations, overflow}.
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], builds: 0, violations: [], overflow: 0 };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => { if (r.url().endsWith('/app/api/build')) out.builds += 1; });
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
      const x = await window.axe.run('.app-wrap', { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ')).join(', '));
    }, TAGS);
    got.forEach((v) => out.violations.push(where + ' ' + v));
  };
  const frames = () => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  const toTop = async () => {                           // the page at its top, and the chat's log at its top too
    await page.evaluate(() => { window.scrollTo({ top: 0, behavior: 'instant' }); });
    await page.waitForTimeout(300);
    await frames();
  };
  const jump = () => page.evaluate(() => {
    const j = document.querySelector('.studio-jump');
    if (!j) return { exists: false };
    const shown = !j.hidden && getComputedStyle(j).display !== 'none';
    const b = j.querySelector('button');
    const r = b.getBoundingClientRect();
    const hit = shown ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
    return { exists: true, shown, text: shown ? b.innerText.replace(/\s+/g, ' ').trim() : '',
             hint: (j.querySelector('.studio-jump-hint') || {}).textContent || '', height: Math.round(r.height),
             top: Math.round(r.top), bottom: Math.round(r.bottom), inside: shown ? r.bottom <= window.innerHeight && r.top >= 0 : false,
             onTop: shown ? !!hit && !!hit.closest('.studio-jump') : false, tag: b.tagName, type: b.type };
  });

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('Try the sample').waitFor({ timeout: 20000 });
    await page.waitForTimeout(500);
    out.split = await split();
    out.start = await page.evaluate(() => {             // d4: Onto's question against the buttons it asks about
      const log = document.getElementById('app-log');
      const last = log.querySelector('li:last-child');
      const input = document.getElementById('app-input').getBoundingClientRect();
      const l = log.getBoundingClientRect(), b = last.getBoundingClientRect();
      return { items: log.children.length, gapToButtons: Math.round(input.top - b.bottom), gapAbove: Math.round(b.top - l.top),
               logHeight: Math.round(l.height), align: getComputedStyle(log).alignContent };
    });
    out.startJump = await jump();
    await axe('start');
    await snap('start');

    await named('Try the sample').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(900);                    // APPGAP1 PR 3's smooth scroll to the waiting card's answers ends
    out.atAnswers = await jump();                      // the answers are in view: no button
    await toTop();
    out.decide = await jump();
    out.decideOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (out.decide.shown) {
      await axe('decide');
      await snap('decide-top');
      out.stepsBefore = await page.evaluate(() => document.querySelectorAll('#app-log > li').length);
      await page.locator('.studio-jump button').click();
      await page.waitForTimeout(900);
      out.pressed = await page.evaluate(() => {
        const f = document.activeElement;
        const r = f.getBoundingClientRect();
        const j = document.querySelector('.studio-jump');
        return { focused: f.closest('.app-dec-opts') ? 'answer' : f.closest('#app-input') ? 'input' : f.className,
                 label: ((f.querySelector('span') || f).textContent || '').trim(), inView: r.top >= 0 && r.bottom <= window.innerHeight,
                 jumpHidden: j.hidden, steps: document.querySelectorAll('#app-log > li').length };
      });
      await toTop();
      await tab('Map').click();
      await page.waitForTimeout(300);
      await frames();
      out.onMap = await jump();
      await tab('Chat').click();
    }
    if (out.split) {                                   // a long conversation in the split view: its top is reachable
      out.logTop = await page.evaluate(() => {
        const log = document.getElementById('app-log');
        log.scrollTop = 0;
        const first = log.querySelector('li').getBoundingClientRect(), l = log.getBoundingClientRect();
        return { scrolls: log.scrollHeight > log.clientHeight + 1, firstTop: Math.round(first.top - l.top), scrollTop: log.scrollTop };
      });
    }

    await page.locator('.app-dec-opts .app-chip', { hasText: /^Accept/ }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: 30000 });
    await chip('Next: Dry run').waitFor({ timeout: 30000 });
    await page.waitForTimeout(600);
    await toTop();
    out.decided = await jump();
    if (out.decided.shown) {
      await page.locator('.studio-jump button').click();
      await page.waitForTimeout(900);
      out.pressedNext = await page.evaluate(() => {
        const f = document.activeElement;
        const r = f.getBoundingClientRect();
        return { label: ((f.querySelector('span:not(.app-icon)') || f).textContent || '').trim(), inView: r.top >= 0 && r.bottom <= window.innerHeight,
                 inInput: !!f.closest('#app-input') };
      });
    }
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  } catch (e) {
    throw new Error(e.message + ' errors ' + JSON.stringify(out.errors) + ' text ' + (await page.locator('body').innerText()).slice(-2000));
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
