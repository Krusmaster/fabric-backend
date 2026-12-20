// APPOL4 (2): /app's decision cards, in Chromium (tests/test_appol4_cards_browser.py runs the hosted app of
// tests/test_appol1_app_browser.py). Walked: demo, Next: Check, Next: Decide (the card that waits, in full), Accept with
// quarantine (the earlier card and the answered one, each one row), the earlier row opened with the keyboard, the
// answered row opened and its other option taken (Reject), Back to the check. Read at each step: every card (folded
// or not, open or not, its row's words and badge, its height, its buttons), with axe-core (the pinned copy) and the
// page's sideways overflow.
//
// Usage: node appol4_cards_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], axe: {}, overflow: {}, cards: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const cards = () => page.evaluate(() => Array.from(document.querySelectorAll('#app-log .app-dec')).map((sec) => {
    const fold = sec.querySelector(':scope > details.app-dec-fold'), sum = fold && fold.querySelector('summary');
    const buttons = Array.from(sec.querySelectorAll('.app-dec-opts button'));
    const seen = (x) => !!x && x.checkVisibility();
    return { newest: !!sec.closest('#app-log > li:last-child'), cls: sec.className, label: sec.getAttribute('aria-label'), folded: !!fold, open: fold ? fold.open : null,
      what: sum ? sum.querySelector('.app-dec-what').innerText : '', badge: sum ? sum.querySelector('.app-badge').innerText : '',
      badgeCls: sum ? sum.querySelector('.app-badge').className : '', row: sum ? Math.round(sum.getBoundingClientRect().height) : 0,
      height: Math.round(sec.getBoundingClientRect().height), question: seen(sec.querySelector('.app-dec-q')), evidence: seen(sec.querySelector('ul')),
      note: sec.querySelector('.app-dec-old') ? sec.querySelector('.app-dec-old').textContent : '', noteSeen: seen(sec.querySelector('.app-dec-old')),
      buttons: buttons.length, enabled: buttons.filter((b) => !b.disabled).length, buttonsSeen: buttons.filter(seen).length,
      pressed: buttons.filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.querySelector('span').textContent) };
  }));
  async function audit(where) {
    await page.waitForTimeout(300);
    out.cards[where] = await cards();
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
  const bubble = () => page.evaluate(() => Math.round(document.querySelector('#app-log > li:last-child').getBoundingClientRect().height));

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').click({ timeout: 20000 });
    await chip('Next: Check').click({ timeout: 20000 });
    await chip('Next: Decide').click({ timeout: 30000 });
    await page.locator('.app-dec-opts .app-chip').first().waitFor({ timeout: 30000 });
    out.focusOnOpen = await page.evaluate(() => { const a = document.activeElement; return a && a.closest('.app-dec:not(.folded) .app-dec-opts') ? a.querySelector('span').innerText : ''; });
    out.bubbleOpen = await bubble();
    await audit('decide');
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click({ timeout: 30000 });
    await page.locator('#app-log > li:last-child .app-dec.decided').waitFor({ timeout: 30000 });
    out.bubbleDecided = await bubble();
    await audit('decided');
    // the earlier row, opened with the keyboard
    const earlier = page.locator('#app-log .app-dec.superseded summary').first();
    await earlier.focus();
    await page.keyboard.press('Tab');
    await page.keyboard.press('Shift+Tab');
    out.rowFocus = await page.evaluate(() => { const cs = getComputedStyle(document.activeElement); return document.activeElement.tagName + ' ' + cs.outlineStyle + ' ' + cs.outlineWidth; });
    await page.keyboard.press('Enter');
    await audit('earlier-open');
    const before = await page.locator('#app-log > li').count();
    await page.locator('#app-log .app-dec.superseded .app-dec-opts button').first().click({ force: true }).catch(() => {});
    await page.waitForTimeout(400);
    out.staleClickAdded = (await page.locator('#app-log > li').count()) - before;
    await earlier.click();                                   // closed again
    // the answered row, opened: the other option is there to change the answer
    await page.locator('#app-log > li:last-child .app-dec.decided summary').click();
    await audit('decided-open');
    await page.locator('#app-log > li:last-child .app-dec.decided .app-dec-opts .app-chip', { hasText: 'Reject' }).click();
    await page.locator('#app-log > li:last-child .app-dec.decided .app-badge', { hasText: 'Rejected' }).waitFor({ timeout: 30000 });
    await audit('changed');
    out.said = await page.locator('#app-log > li.app-you').allInnerTexts();
    await chip('Back to the check').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await audit('back');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
