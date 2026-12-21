// APDL1: /app's Check shows the links between two systems' documents read-only, in Chromium
// (tests/test_apdl1_links_browser.py runs the hosted app on the synthetic multi-system demo, tests/apdl1_fake.py).
// Walked: demo, the four schemas as one plan, Check; the links section read in one round trip; the question chip
// "Where do I accept a document link?"; every disclosure of the section opened, then axe-core (the pinned copy) after
// settle() and the page's sideways overflow. Then Start over, Try the sample, and the sample's Check: no links section.
//
// Usage: node apdl1_links_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name.replace(/[+]/g, '\\+') + '$') }) }).first();

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: ANSWER_MS });
    await named('d365+ebs+m3+sfdc').click({ timeout: ANSWER_MS });
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    // the section as drawn, in one round trip
    out.links = await page.evaluate(() => {
      const secs = document.querySelectorAll('#app-log .app-dlinks');
      const sec = secs[secs.length - 1];
      if (!sec) return null;
      const text = (n) => (n ? n.textContent.trim() : null);
      const card = (li) => ({
        id: li.getAttribute('data-dlink'), offer: li.getAttribute('data-offer'),
        head: text(li.querySelector('.app-dlink-head')), line: text(li.querySelector('.app-dlink-line')),
        bridge: text(li.querySelector('.app-dlink-bridge code')), said: text(li.querySelector('[data-said]')),
        saidKind: li.querySelector('[data-said]') && li.querySelector('[data-said]').getAttribute('data-said'),
        companies: Array.from(li.querySelectorAll('.app-dlink-cos > li')).map((x) => ({ text: x.textContent, below: x.getAttribute('data-below') === 'yes' })),
        counts: Array.from(li.querySelectorAll('details li')).map((x) => x.textContent)
      });
      const more = sec.querySelector('.app-dlink-more');
      return {
        sections: secs.length,
        line: text(sec.querySelector('.app-line')), where: text(sec.querySelector('.app-dlink-where')),
        firstCards: Array.from(sec.querySelectorAll(':scope > .app-dlink-list > .app-dlink')).map(card),
        moreSummary: more ? text(more.querySelector('summary')) : null, moreOpen: more ? more.open : null,
        moreCards: more ? Array.from(more.querySelectorAll('.app-dlink')).map(card) : [],
        buttons: sec.querySelectorAll('button, input, a[href], [role="button"]').length,
        widest: Math.max.apply(null, Array.from(sec.querySelectorAll('*')).map((n) => n.getBoundingClientRect().right)) - window.innerWidth,
        // nothing in the section reaches past the section's own right edge (a card wider than its bubble is cut off)
        beyond: Math.max.apply(null, Array.from(sec.querySelectorAll('*')).map((n) => n.getBoundingClientRect().right)) - sec.getBoundingClientRect().right,
        ask: Array.from(document.querySelectorAll('#app-log .app-ask-q')).map((b) => b.textContent)
      };
    });
    await page.locator('#app-log .app-ask-q', { hasText: 'Where do I accept a document link?' }).last().click();
    out.askFocus = await page.evaluate(() => (document.activeElement && document.activeElement.className) || '');
    await page.evaluate(() => document.querySelectorAll('#app-log .app-dlinks details').forEach((d) => { d.open = true; }));
    await settle(page);
    await page.evaluate(AXE);
    out.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shot) await page.locator('#app-log .app-dlinks').last().screenshot({ path: shot + '-links.png' });
    // the sample shop: one schema, no document links, no section
    await chip('Start over').click();
    await named('Try the sample').click({ timeout: ANSWER_MS });
    await chip('Next: Decide').waitFor({ timeout: ANSWER_MS });
    out.sample = await page.evaluate(() => {
      const bubbles = document.querySelectorAll('#app-log > li');
      const last = Array.from(bubbles).filter((li) => li.classList.contains('thinker')).pop();     // the sample's Check
      return { mode: (document.getElementById('app-mode') || {}).textContent || '', check: !!last,
        earlier: !!(bubbles[0] && bubbles[0].classList.contains('app-earlier') && bubbles[0].querySelector('.app-dlinks')),
        sections: last ? last.querySelectorAll('.app-dlinks').length : -1,
        ask: last ? Array.from(last.querySelectorAll('.app-ask-q')).map((b) => b.textContent) : [] };
    });
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
