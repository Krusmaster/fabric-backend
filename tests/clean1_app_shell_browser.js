// CLEAN1: the calm /app page in Chromium. argv: origin, width, height, scheme, axe.min.js, mode, shots folder.
// It only looks and presses; the numbers and sentences go to the Python test as JSON.
//   mode "sample"  the sample path (Check, Decide, Accept, Dry run), measured at each stop
//   mode "low"     the sample's Check in a window too low for the frame
//   mode "own"     a person's own (invented) Fabric: a paused capacity at Decide, Try again, the dry run, Create with its
//                  confirmation, the read-back, then many tables and long names on the map
//   mode "long"    the sample with a very long table and column name put into every answer
//   mode "plans"   invented plans (from stdin) drawn into the map: which lines cross a table they do not touch
const { chromium } = require('playwright');
const fs = require('fs');
const [origin, w, h, scheme, axe, mode, shots] = process.argv.slice(2);
const out = { stops: {}, errors: [] };

async function enter(ctx, page) {
  const hop1 = await ctx.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await ctx.request.get(origin + hop1.headers().location, { maxRedirects: 0 });
  const state = new URL(hop2.headers().location).searchParams.get('state');
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(state));
}

function measure() {
  const seen = (e) => !!e && e.getClientRects().length > 0;
  const q = (s) => document.querySelector(s);
  const box = (e) => { const r = e.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height, width: r.width }; };
  const scrolls = (e) => /(auto|scroll)/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight + 1;
  const inside = (root) => (seen(root) ? [root, ...root.querySelectorAll('*')].filter((e) => seen(e) && scrolls(e)).map((e) => e.id || String(e.className)) : []);
  const own = (e) => { for (let a = e.parentElement; a && a.id !== 'clean-talk'; a = a.parentElement) if (/(auto|scroll)/.test(getComputedStyle(a).overflowX)) return true; return false; };   // in a sideways scroller of its own
  const chat = q('.app-chat'), talk = q('#clean-talk'), chips = [...document.querySelectorAll('#app-input .app-chip')].filter(seen);
  const t = seen(talk) ? box(talk) : null;
  return {
    page: { x: document.documentElement.scrollWidth - innerWidth, y: document.documentElement.scrollHeight - innerHeight },
    bar: box(q('.clean-bar')), chat: seen(chat) ? box(chat) : null, talk: t,
    scrollers: { chat: inside(chat), map: inside(q('#studio')) },
    chips: chips.map((c) => { const r = c.getBoundingClientRect(); return { text: c.querySelector('span') ? c.querySelector('span').textContent : c.textContent,
      primary: c.classList.contains('primary'), off: c.disabled, visible: !!t && r.top >= t.top - 1 && r.bottom <= t.bottom + 1, top: r.top, height: r.height,
      bg: getComputedStyle(c).backgroundColor }; }),
    inputs: [...document.querySelectorAll('.app-chat input')].filter(seen).length,
    cards: [...document.querySelectorAll('#app-log .app-dec')].filter(seen).map((e) => e.dataset.what),
    live: [...document.querySelectorAll('#app-log li:not(:last-child) .app-dec-opts button')].filter((b) => seen(b) && !b.disabled).length,
    lines: [...document.querySelectorAll('#app-log .app-bub > p')].filter(seen).map((p) => p.textContent),
    card: (() => { const c = [...document.querySelectorAll('#app-log li:last-child .app-dec')].find((x) => x.querySelector('.app-dec-opts button:not([disabled])'));
      return c && t ? { top: c.getBoundingClientRect().top - t.top, bottom: t.bottom - c.querySelector('.app-dec-opts').getBoundingClientRect().bottom } : null; })(),
    wide: [...document.querySelectorAll('.app-chat *')].filter((e) => seen(e) && e.checkVisibility() && !e.closest('.visually-hidden, label, .clean-head') && !own(e)).filter((e) => { const r = e.getBoundingClientRect(); return r.right > (seen(chat) ? box(chat).right : innerWidth) + 1; }).map((e) => e.className || e.tagName).slice(0, 5),
    asks: [...document.querySelectorAll('#app-log .app-ask-q, #app-log summary')].filter(seen).map((b) => b.textContent.trim()),
    header: seen(q('.site-header')), footer: seen(q('.site-footer')), note: seen(q('.clean-note')) && q('.clean-note').textContent,
    svg: seen(q('.studio-graph-svg')) ? box(q('.studio-graph-svg')) : null,
    stages: [...document.querySelectorAll('.studio-node')].filter(seen).map((b) => ({ top: b.getBoundingClientRect().top, h: b.getBoundingClientRect().height })),
  };
}

// each line of the drawing, walked every 3 units, against each table it does not belong to
function crossings() {
  const rects = [...document.querySelectorAll('.studio-graph-svg .g-table')].map((g) => { const r = g.querySelector('rect');
    return { name: g.querySelector('title').textContent.split(' (')[0], x: +r.getAttribute('x'), y: +r.getAttribute('y'), w: +r.getAttribute('width'), h: +r.getAttribute('height') }; });
  const bad = [], clash = [];
  const edges = [...document.querySelectorAll('.studio-graph-svg .g-edge')];
  edges.forEach((p) => {
    const m = p.querySelector('title').textContent.match(/^(.*?)\.\S* to (\S+) \(/);
    const n = p.getTotalLength();
    rects.forEach((r) => {
      if (r.name === m[1] || r.name === m[2]) return;
      for (let i = 0; i <= n; i += 3) {
        const c = p.getPointAtLength(i);
        if (c.x > r.x && c.x < r.x + r.w && c.y > r.y && c.y < r.y + r.h) { bad.push(m[1] + ' > ' + m[2] + ' behind ' + r.name); break; }
      }
    });
  });
  rects.forEach((a, i) => rects.slice(i + 1).forEach((b) => { if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h) clash.push(a.name + ' on ' + b.name); }));
  return { tables: rects.length, lines: edges.length, bad, clash };
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: +w, height: +h }, colorScheme: scheme, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  const chip = (t) => page.locator('#app-input .app-chip:not([disabled])', { hasText: t }).first();
  const settle = async () => { await page.waitForFunction(() => document.getElementById('app-input').getAttribute('aria-busy') !== 'true'); await page.waitForTimeout(400); };
  const shot = async (name) => { if (shots) await page.screenshot({ path: `${shots}/clean1-${w}-${scheme}-${name}.png` }); };
  const stop = async (name) => { await page.mouse.move(+w - 2, 2); await settle(); out.stops[name] = await page.evaluate(measure); await shot(name); };
  const check = async (name) => {
    await page.evaluate(fs.readFileSync(axe, 'utf8'));
    out['axe_' + name] = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] })).violations
      .map((v) => v.id + ': ' + v.nodes.slice(0, 4).map((n) => n.target.join(' ') + ' ' + n.failureSummary.slice(0, 200)).join(' | ')));
  };
  if (mode === 'long') {
    const names = JSON.parse(fs.readFileSync(0, 'utf8'));
    await page.route('**/app/api/**', async (route) => {
      let sent = route.request().postData() || '';
      names.forEach(([a, b]) => { sent = sent.split(b).join(a); });
      const r = await route.fetch(sent ? { postData: sent } : {});
      let text = await r.text();
      names.forEach(([a, b]) => { text = text.split(a).join(b); });
      await route.fulfill({ response: r, body: text });
    });
  }
  await enter(ctx, page);
  await chip('Try the sample').waitFor();
  if (mode === 'long') {
    await chip('Try the sample').click(); await chip('Next: Decide').waitFor(); await stop('check');
    await chip('Next: Decide').click(); await page.locator('.app-dec-opts button').first().waitFor(); await stop('decide'); await check('decide');
    await page.locator('.app-dec-opts button', { hasText: 'Accept' }).first().click(); await chip('Next: Dry run').waitFor(); await stop('answered');
    await page.unrouteAll({ behavior: 'wait' });                 // an answer that is still on its way through the route is waited for
    await browser.close(); process.stdout.write(JSON.stringify(out)); return;
  }
  if (mode === 'own') {
    const end = () => page.evaluate(() => { const t = document.getElementById('clean-talk').getBoundingClientRect(), b = [...document.querySelectorAll('#app-log > li')].pop().querySelector('.app-bub'), r = b.getBoundingClientRect();
      return { text: b.innerText, seen: r.top < t.bottom && r.bottom > t.top, whole: r.top >= t.top - 1 && r.bottom <= t.bottom + 1, phase: document.getElementById('app-phase').innerText }; });
    const own = async (name) => { await stop(name); out.stops[name].end = await end(); };
    await chip('demo').click(); await chip('Next: Check').waitFor(); await own('data');
    await chip('Next: Check').click(); await chip('Next: Decide').waitFor({ timeout: 60000 }); await own('check');
    await chip('Next: Decide').click(); await page.locator('#app-log > li:last-child .app-dec-opts button').first().waitFor(); await own('decide');
    let once = false;
    await page.route('**/app/api/step', (route) => { const b = JSON.parse(route.request().postData() || '{}');
      if (once || !b.decide) return route.continue();
      once = true;
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ error: 'The capacity is paused.', kind: 'capacity', hint: 'Resume the capacity in Fabric, then try again.' }) }); });
    await page.locator('#app-log > li:last-child .app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).first().click();
    await chip('Try again').waitFor(); await own('paused'); await check('paused');
    await chip('Try again').click(); await page.locator('#app-log > li:last-child .app-badge.mine').first().waitFor(); await own('decided');
    await chip('Next: Dry run').click(); await chip('Create these').waitFor({ timeout: 60000 }); await own('dryrun');
    out.gap = await page.evaluate(() => [...document.querySelectorAll("#app-log > li:last-child .app-bub > *")].map((e) => { const r = e.getBoundingClientRect(); return [e.tagName, e.className, Math.round(r.top), Math.round(r.height), e.innerText.slice(0, 30)]; }));
    await chip('Create these').click(); await page.locator('dialog.app-dialog[open]').waitFor(); await page.waitForTimeout(400);
    out.dialog = await page.evaluate(() => { const d = document.querySelector('dialog.app-dialog[open]'), r = d.getBoundingClientRect();
      return { text: d.innerText, top: r.top, bottom: r.bottom, left: r.left, right: r.right, inner: d.contains(document.activeElement), w: innerWidth, h: innerHeight,
        buttons: [...d.querySelectorAll('button')].map((b) => { const x = b.getBoundingClientRect(); return x.top >= 0 && x.bottom <= innerHeight; }) }; });
    await check('dialog'); await shot('dialog');
    await page.locator('dialog.app-dialog .app-chip', { hasText: 'Yes, create them' }).click();
    await page.locator('.app-msg.verify').waitFor({ timeout: 120000 }); await chip('Start over').waitFor({ timeout: 60000 }); await own('built'); await check('built');
    const tabm = page.locator('.studio-tab', { hasText: 'Map' });
    if (await tabm.isVisible()) await tabm.click();
    await page.waitForTimeout(600); await stop('map'); out.graph = await page.evaluate(crossings);
    const many = JSON.parse(fs.readFileSync(0, 'utf8')); out.many = {};
    for (const [name, st] of Object.entries(many)) {
      await page.evaluate((x) => window.KrusgraphStudio.draw(Object.assign(JSON.parse(JSON.stringify(window.KrusgraphStudio.state())), x)), st);
      await stop('map ' + name); out.many[name] = await page.evaluate(crossings);
      out.many[name].said = await page.evaluate(() => document.querySelector('.studio-graph').innerText);
      out.many[name].over = await page.evaluate(() => [...document.querySelectorAll('.g-table')].filter((g) => g.querySelector('text').getBBox().width > +g.querySelector('rect').getAttribute('width') - 11).length);
    }
    await check('many');
    await browser.close(); process.stdout.write(JSON.stringify(out)); return;
  }
  if (mode === 'plans') {
    out.plans = {};
    await chip('Try the sample').click(); await chip('Next: Decide').waitFor(); await settle();
    await page.waitForFunction(() => window.KrusgraphStudio.state());
    for (const [name, st] of Object.entries(JSON.parse(fs.readFileSync(0, 'utf8')))) {
      await page.evaluate((s) => window.KrusgraphStudio.draw(Object.assign(JSON.parse(JSON.stringify(window.KrusgraphStudio.state())), s)), st);
      out.plans[name] = await page.evaluate(crossings);
      await shot('plan-' + name.replace(/\W+/g, '-'));
    }
    await browser.close(); process.stdout.write(JSON.stringify(out)); return;
  }
  if (mode === 'low') {                                       // a window too low for the frame: the page scrolls, to the choices
    await chip('Try the sample').click(); await chip('Next: Decide').waitFor(); await stop('check');
    out.low = await page.evaluate(() => { const r = document.querySelector('#app-input .app-chip').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, h: innerHeight, y: scrollY }; });
    await browser.close(); process.stdout.write(JSON.stringify(out)); return;
  }
  await stop('start');
  await chip('Try the sample').click(); await chip('Next: Decide').waitFor(); await stop('check'); await check('check');
  await chip('Next: Decide').click(); await page.locator('.app-dec-opts button').first().waitFor(); await stop('decide');
  // a typed choice in the one box presses the card's own button
  await page.locator('#app-say input').fill('accept'); await page.keyboard.press('Enter');
  await chip('Next: Dry run').waitFor(); await stop('answered'); await check('answered');
  await chip('Next: Dry run').click(); await page.locator('.app-items').first().waitFor(); await stop('dryrun');

  // the account menu by keyboard
  const face = page.locator('#clean-menu > summary');
  await face.focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(100);
  out.menu = await page.evaluate(() => { const p = document.querySelector('.clean-panel'), r = p.getBoundingClientRect(); return { open: document.getElementById('clean-menu').open,
    name: document.querySelector('#clean-menu > summary').getAttribute('aria-label'), text: p.innerText,
    links: [...p.querySelectorAll('a')].filter((a) => a.getClientRects().length).map((a) => a.getAttribute('href')), fits: r.left >= 0 && r.bottom <= innerHeight }; });
  await check('menu'); await shot('menu');
  await page.keyboard.press('Tab');
  out.menu.tab = await page.evaluate(() => document.activeElement.textContent);
  await page.keyboard.press('Escape');
  out.menu.closed = await page.evaluate(() => !document.getElementById('clean-menu').open && document.activeElement === document.querySelector('#clean-menu > summary'));

  // the map: a stage opens, one at a time
  const tab = page.locator('.studio-tab', { hasText: 'Map' });
  if (await tab.isVisible()) await tab.click();
  await page.locator('.studio-node').first().waitFor();
  out.graph = await page.evaluate(crossings);
  const nodes = page.locator('.studio-node');
  await nodes.nth(1).focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(100);
  await nodes.nth(0).focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(100);
  out.stage = await page.evaluate(() => ({ open: [...document.querySelectorAll('.studio-node')].map((b) => b.getAttribute('aria-expanded')),
    text: document.querySelector('.studio-stage').innerText, plan: document.querySelectorAll('.studio-stage')[1].innerText }));
  await stop('map'); await check('map');

  // hide the map, load the page again: still hidden; and back
  const b = page.locator('.clean-map');
  if (await b.isVisible()) {
    const look = () => page.evaluate(() => { const m = document.querySelector('.clean-map');
      return { map: document.getElementById('studio').getClientRects().length > 0, chat: document.querySelector('.app-chat').getBoundingClientRect().width,
        word: m.textContent, said: m.getAttribute('aria-expanded'), focus: document.activeElement === m }; });
    await b.focus(); await page.keyboard.press('Enter');
    out.hide = { off: await look() };
    await page.reload(); await b.waitFor(); await page.waitForTimeout(300);
    out.hide.again = await look();
    await b.click();
    out.hide.back = await look();
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String((e && e.stack) || e)); process.exit(1); });
