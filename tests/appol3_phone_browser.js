// APPOL3: /app on a phone, in Chromium (tests/test_appol3_phone_browser.py runs the hosted app of
// tests/test_appol1_app_browser.py with two long workspace names added). Read at the first step: the sticky head (its
// height, where the title, the status, the line under them, the figure and Sign out are, their order in the document),
// the workspace chips (radius, height, lines) and the typed-name label; after demo is chosen: the "Send" button of the
// typed-choice box; after Next: Check, scrolled to the chat's buttons: the head still at the top and the bubbles' figure.
// With axe-core (the pinned copy) and the page's sideways overflow at each step.
//
// Usage: node appol3_phone_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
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
  const out = { errors: [], axe: {}, overflow: {} };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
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
  const head = () => page.evaluate(() => {
    const r = (s) => { const n = document.querySelector(s); if (!n || !n.getClientRects().length) return null;
      const b = n.getBoundingClientRect(); return { left: Math.round(b.left), top: Math.round(b.top), right: Math.round(b.right), bottom: Math.round(b.bottom), width: Math.round(b.width), height: Math.round(b.height) }; };
    const h = document.querySelector('.app-head');
    const order = Array.from(h.querySelectorAll('h1, .app-phase, .app-title > p, .app-out button')).map((n) => n.tagName === 'SPAN' ? 'status' : n.tagName.toLowerCase());
    return { head: r('.app-head'), h1: r('.app-head h1'), pill: r('.app-phase'), note: r('.app-title > p'), fig: r('.app-fig'), out: r('.app-out button'),
      order: order, position: getComputedStyle(h).position, headVar: document.documentElement.style.getPropertyValue('--app-head-h'),
      lineHeight: parseFloat(getComputedStyle(h.querySelector('h1')).lineHeight) };
  });

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    await named('demo').waitFor({ timeout: 20000 });
    // the longest status the head shows, so the measured head is the tallest one
    await page.evaluate(() => { document.querySelector('.app-phase-w').textContent = 'Differs from the dry run'; });
    await page.waitForTimeout(300);
    out.first = await head();
    out.chips = await page.evaluate(() => Array.from(document.querySelectorAll('#app-input .app-chips .app-chip')).map((b) => {
      const cs = getComputedStyle(b), span = b.querySelector('span'), r = b.getBoundingClientRect();
      return { label: span.innerText, radius: cs.borderTopLeftRadius, height: Math.round(r.height), right: Math.round(r.right),
        lines: Math.round(span.getBoundingClientRect().height / parseFloat(getComputedStyle(span).lineHeight)) };
    }));
    out.typeLabel = await page.locator('.app-type label').innerText();
    await audit('workspace');
    await named('demo').click();
    await chip('Next: Check').waitFor({ timeout: 20000 });
    out.send = await page.evaluate(() => {
      const b = document.querySelector('.app-say-row button'), r = b.getBoundingClientRect(), i = document.querySelector('.app-say-row input').getBoundingClientRect();
      return { text: b.innerText, width: Math.round(r.width), height: Math.round(r.height), scroll: b.scrollWidth - b.clientWidth, input: Math.round(i.width), sameRow: Math.abs(r.top - i.top) < 4 };
    });
    await audit('chosen');
    await chip('Next: Check').click();
    await chip('Next: Decide').waitFor({ timeout: 30000 });
    await page.evaluate(() => document.getElementById('app-input').scrollIntoView({ block: 'end' }));
    await page.waitForTimeout(500);
    out.scrolled = await head();
    out.scrollY = await page.evaluate(() => Math.round(window.scrollY));
    out.site = await page.evaluate(() => { const h = document.querySelector('body > header, header.site-header, header'); return h ? Math.round(h.getBoundingClientRect().bottom) : 0; });
    out.face = await page.evaluate(() => { const f = document.querySelector('.app-msg .app-face').getBoundingClientRect(), b = document.querySelector('.app-msg .app-bub').getBoundingClientRect();
      return { width: Math.round(f.width), height: Math.round(f.height), text: getComputedStyle(document.querySelector('.app-msg .app-bub p')).fontSize, bubble: Math.round(b.width), chat: Math.round(document.querySelector('.app-log').getBoundingClientRect().width) }; });
    await audit('check');
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1200);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
