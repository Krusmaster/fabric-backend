// VL4c: the studio view in /app in Chromium (tests/test_vl4c_studio_view.py runs the hosted app on localhost with the
// synthetic SAP demo and KRUSGRAPH_STUDIO_VIEW on). The sign-in takes AP1's real path. Then: the chat's Check is run
// through /app/api/step from the page (the same request the chat sends), the map is opened with the keyboard, each
// fixture state (one per node state) is drawn and scanned by axe-core (the pinned copy, injected from disk) with the
// evidence closed and open, and the layout is measured at the given width.
//
// Usage: node vl4c_studio_browser.js <origin> <width> <height> <scheme> <fixtures.json> <axe.min.js> [block: 0|1]
// Prints JSON {errors, violations, nodes, keyboard, overflow, overflow320, minTarget, sameDom, unknown, markup, ...}.
// VL5: each fixture also carries the colours of its stages (contrast ratios as Chromium computes them) and the run
// ends with forced colours on (out.forced).
const fs = require('fs');
const { chromium } = require('playwright');
const { settle } = require('./app_settle');
const [origin, width, height, scheme, fixturesPath, axePath, block] = process.argv.slice(2);
const FIXTURES = JSON.parse(fs.readFileSync(fixturesPath, 'utf8'));
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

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

const DIAG = { console: [], http: [] };              // what the page saw, printed when a step fails
let PAGE = null;

// VL5: the colours as Chromium computes them, for each stage: the accent (number chip, top line), the state (left edge,
// mark, word) and the view's primary actions, selected tab and focus ring, each with the background it is drawn on
async function colours(page) {
  return page.evaluate(() => {
    const rgb = (c) => { const m = c.match(/[\d.]+/g).map(Number); return m.length > 3 && m[3] === 0 ? null : m.slice(0, 3); };
    const lum = (c) => { const v = c.map((x) => { x /= 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
      return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return Math.round((x + 0.05) / (y + 0.05) * 100) / 100; };
    const bgOf = (n) => { for (let e = n; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c) return c; }
      return rgb(getComputedStyle(document.body).backgroundColor) || [255, 255, 255]; };
    const out = { stages: [], primary: [], tab: null };
    document.querySelectorAll('.studio-stage').forEach((li) => {
      const cs = getComputedStyle(li), bg = bgOf(li), num = li.querySelector('.studio-n'), mark = li.querySelector('.studio-mark'),
        word = li.querySelector('.studio-word');
      out.stages.push({ id: li.getAttribute('data-stage'), status: li.className.replace(/.*st-/, ''),
        accent: getComputedStyle(num).backgroundColor, ink: cs.borderTopColor,
        number: ratio(rgb(getComputedStyle(num).color), bgOf(num)), top: ratio(rgb(cs.borderTopColor), bg),
        left: ratio(rgb(cs.borderLeftColor), bg), mark: ratio(rgb(getComputedStyle(mark).color), bgOf(mark)),
        word: ratio(rgb(getComputedStyle(word).color), bgOf(word)),
        titleLines: Math.round(li.querySelector('.studio-name').getBoundingClientRect().height / parseFloat(getComputedStyle(li.querySelector('.studio-name')).lineHeight)) });
    });
    document.querySelectorAll('.studio .btn.studio-read').forEach((b) => {
      if (b.offsetParent) out.primary.push(ratio(rgb(getComputedStyle(b).color), bgOf(b)));
    });
    const tab = document.querySelector('.studio-tab[aria-pressed="true"]');
    if (tab) out.tab = { text: ratio(rgb(getComputedStyle(tab).color), bgOf(tab)), edge: ratio(rgb(getComputedStyle(tab).borderTopColor), bgOf(tab.parentElement)) };
    const node = document.querySelector('.studio-node');
    node.focus();
    const fs = getComputedStyle(node);
    out.ring = { style: fs.outlineStyle, width: parseFloat(fs.outlineWidth), contrast: ratio(rgb(fs.outlineColor), bgOf(node.closest('.studio-stage'))) };
    node.blur();
    return out;
  });
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme });
  const page = await context.newPage();
  const out = { errors: [], violations: [] };
  PAGE = page;
  page.on('console', (m) => DIAG.console.push(m.type() + ': ' + m.text().slice(0, 300)));
  page.on('response', (r) => { if (r.status() >= 400) DIAG.http.push(r.status() + ' ' + r.request().method() + ' ' + r.url()); });
  page.on('requestfailed', (r) => DIAG.http.push('failed ' + r.url() + ' ' + (r.failure() || {}).errorText));
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  if (block === '1') await context.route('**/static/studio/studio.js*', (r) => r.abort());
  await signIn(context, page);
  await page.locator('.app-chip').first().waitFor({ timeout: 15000 });
  if (block === '1') {                                   // the script blocked: the chat as before, no map control
    out.bar = await page.locator('.studio-bar').count();
    out.chatVisible = await page.locator('.app-chat').isVisible();
    out.chips = await page.locator('.app-chip').count();
    await browser.close();
    process.stdout.write(JSON.stringify(out));
    return;
  }
  // the chat's own Check, sent as the chat sends it, so the session holds a review file
  out.check = await page.evaluate(async () => {
    const r = await fetch('/app/api/step', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace: 'demo', source: 'demo_lh', schema: 'dbo', step: 'check' }) });
    return r.status;
  });
  // the keyboard: Tab from the top reaches Chat, then Map; Enter opens the map
  // from the page's first focusable element (the skip link): body.focus() sets no starting point, so where Tab began
  // was left to the browser (in CI it began in the footer and never reached Map)
  await page.evaluate(() => document.querySelector('a[href], button, input, [tabindex="0"]').focus());
  let tabs = 0;
  DIAG.walk = [];
  while (tabs < 40) {
    await page.keyboard.press('Tab');
    tabs++;
    const t = await page.evaluate(() => document.activeElement && document.activeElement.textContent.trim().slice(0, 30));
    DIAG.walk.push(t);
    if (t === 'Map') break;
  }
  out.tabsToMap = tabs;
  await page.keyboard.press('Enter');
  await page.locator('.studio-stage').first().waitFor({ timeout: 15000 });
  await page.waitForTimeout(200);
  out.mapPressed = await page.locator('.studio-tab', { hasText: 'Map' }).getAttribute('aria-pressed');
  out.chatHidden = await page.locator('.app-chat').isHidden();
  out.live = await page.locator('#studio-live').getAttribute('aria-live');
  out.nodes = await page.locator('.studio-node').evaluateAll((ns) => ns.map((n) => {
    const name = n.textContent.replace(/\s+/g, ' ').trim();
    return { name, expanded: n.getAttribute('aria-expanded'), controls: n.getAttribute('aria-controls') };
  }));
  out.markHidden = await page.locator('.studio-mark').evaluateAll((ns) => ns.every((n) => n.getAttribute('aria-hidden') === 'true'));
  out.violations.push(...await axe(page, 'live state, closed'));
  // keyboard: Tab to the Plan node, Enter opens its evidence, Escape inside it closes it and returns focus
  await page.locator('#studio-node-plan').focus();
  await page.keyboard.press('Enter');
  out.keyboard = { opened: await page.locator('#studio-node-plan').getAttribute('aria-expanded') };
  out.planKeys = await page.locator('#studio-ev-plan caption').allInnerTexts();
  out.violations.push(...await axe(page, 'live state, plan open'));
  await page.locator('#studio-ev-plan summary').first().focus();
  await page.keyboard.press('Escape');
  out.keyboard.closed = await page.locator('#studio-node-plan').getAttribute('aria-expanded');
  out.keyboard.focus = await page.evaluate(() => document.activeElement && document.activeElement.id);
  // Read again: nothing changed, so nothing is said
  await page.locator('.studio-tools button', { hasText: 'Read again' }).click();
  await page.waitForTimeout(300);
  out.liveAfterSame = await page.locator('#studio-live').innerText();
  // VL4f: Read lineage, in the view: a read with the person's own sign-in, then the map is drawn again
  await page.locator('#studio-node-lineage').scrollIntoViewIfNeeded();
  await page.locator('[data-stage="lineage"] .studio-read').click();
  await page.waitForFunction(() => document.activeElement && document.activeElement.id === 'studio-node-lineage', null, { timeout: 15000 });
  out.lineageRead = { focus: await page.evaluate(() => document.activeElement.id),
                      word: await page.locator('[data-stage="lineage"] .studio-word').innerText() };
  out.violations.push(...await axe(page, 'live state, lineage read'));
  // VL4h: a pasted list in the Source stage, read by the source plan's word lists, then the map is drawn again
  if (await page.locator('#studio-node-source').getAttribute('aria-expanded') !== 'true') await page.locator('#studio-node-source').click();
  await page.locator('#studio-req').fill('Revenue per customer per month\nOpen orders not yet delivered');
  await page.locator('#studio-ev-source .studio-read').click();
  await page.waitForFunction(() => document.activeElement && document.activeElement.id === 'studio-node-source', null, { timeout: 15000 });
  out.requirementsRead = { focus: await page.evaluate(() => document.activeElement.id),
                           rows: await page.locator('#studio-ev-source caption', { hasText: 'Requirements read' }).count() };
  out.violations.push(...await axe(page, 'live state, requirements read'));
  // each fixture state, drawn by the page's own code, evidence closed then open
  out.fixtures = {};
  for (const [name, st] of Object.entries(FIXTURES)) {
    await page.evaluate((s) => window.KrusgraphStudio.draw(s), st);
    const words = await page.locator('.studio-word').allInnerTexts();
    out.violations.push(...await axe(page, name + ', closed'));
    await page.locator('.studio-node').evaluateAll((ns) => ns.forEach((n) => { if (n.getAttribute('aria-expanded') !== 'true') n.click(); }));
    out.violations.push(...await axe(page, name + ', open'));
    const html1 = await page.locator('.studio-stages').innerHTML();
    await page.evaluate((s) => window.KrusgraphStudio.draw(s), st);
    const html2 = await page.locator('.studio-stages').innerHTML();
    await page.keyboard.press('Shift');                  // a key press, so a focus by script shows the keyboard's ring
    const col = await colours(page);
    out.fixtures[name] = { words, sameDom: html1 === html2, colours: col, text: await page.locator('.studio-stages').innerText(),
                           imgs: await page.locator('.studio-stages img').count(), personal: await page.locator('.studio-badge').allInnerTexts() };
    out.overflow = Math.max(out.overflow || 0, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
    out.minTarget = Math.min(out.minTarget || 999, await page.locator('.studio-node, .studio-tools .btn, .studio-tab, .studio-ev .btn').evaluateAll(
      (ns) => Math.min(...ns.filter((n) => n.offsetParent).map((n) => n.getBoundingClientRect().height))));
    await page.evaluate(() => window.KrusgraphStudio.draw(window.KrusgraphStudio.state()));
    await page.locator('.studio-node').evaluateAll((ns) => ns.forEach((n) => { if (n.getAttribute('aria-expanded') === 'true') n.click(); }));
  }
  out.attack = await page.evaluate(() => window.__studio_attack === undefined);
  // VL5: forced colours: the system's colours replace the palette; the stages keep their borders and focus its outline
  await page.emulateMedia({ forcedColors: 'active' });
  await page.evaluate((s) => window.KrusgraphStudio.draw(s), FIXTURES.checked_waits);
  await page.keyboard.press('Shift');
  await page.locator('#studio-node-plan').focus();
  out.forced = await page.evaluate(() => {
    const n = document.activeElement, li = n.closest('.studio-stage'), cs = getComputedStyle(n), ls = getComputedStyle(li);
    return { focus: n.id, outline: cs.outlineStyle, outlineWidth: parseFloat(cs.outlineWidth),
             borders: [ls.borderTopStyle, ls.borderLeftStyle, ls.borderRightStyle, ls.borderBottomStyle],
             forced: matchMedia('(forced-colors: active)').matches };
  });
  out.violations.push(...await axe(page, 'forced colours'));
  await page.emulateMedia({ forcedColors: 'none' });
  await page.evaluate(() => window.KrusgraphStudio.draw(window.KrusgraphStudio.state()));
  await page.setViewportSize({ width: 320, height: 800 });
  await page.waitForTimeout(100);
  out.overflow320 = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  out.html = await page.content();
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch(async (e) => {
  let dom = null;
  try {
    dom = await PAGE.evaluate(() => ({ active: document.activeElement && (document.activeElement.id || document.activeElement.textContent.trim().slice(0, 40)),
      bar: !!document.querySelector('.studio-bar'), fail: (document.querySelector('.studio-fail') || {}).textContent || null,
      studio: !!document.querySelector('.studio'), scripts: [...document.scripts].map((x) => x.src).filter(Boolean),
      note: (document.querySelector('.studio-note') || {}).textContent || null }));
  } catch (x) { dom = String(x); }
  process.stderr.write(String(e && e.stack || e) + '\nDIAG ' + JSON.stringify({ ...DIAG, dom }));
  process.exit(1);
});
