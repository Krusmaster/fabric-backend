// A11Y1 (25 December 2026): what the audit of 25 December 2026 looked at in a browser beyond axe-core's WCAG 2.0 and 2.1
// rules (tests/a11y1_site_axe.js): axe-core's WCAG 2.2 AA rules (target size), the height of the "On this page" links,
// a visible focus indicator on every Tab stop, no sideways scroll at 640 px (a 1280 px window at 200 % zoom) and at
// 320 px (WCAG 1.4.10), and nothing moving under prefers-reduced-motion. Run by tests/test_a11y1.py.
//
//   node tests/a11y1_audit.js <base url> <pages as JSON> <axe.min.js> [chromium executable]
//
// Prints one JSON line: {runs, errors, findings: [{check, page, width, theme, what}]}.
const fs = require('fs');
const { chromium } = require('playwright');

const [base, pagesJson, axePath, executablePath] = process.argv.slice(2);
const pages = JSON.parse(pagesJson);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
const MAX_TABS = 400;

async function open(context, path) {
  const page = await context.newPage();
  await page.goto(base + path, { waitUntil: 'load', timeout: 60000 });
  await page.waitForTimeout(300);                         // the inline scripts that draw maps and mascots
  return page;
}

async function tabStops(page) {
  const out = [];
  let last = null, same = 0;
  for (let i = 0; i < MAX_TABS; i++) {
    await page.keyboard.press('Tab');
    const f = await page.evaluate(() => {
      const e = document.activeElement;
      if (!e || e === document.body) return null;
      if (!e.dataset.a11y1) e.dataset.a11y1 = String(document.querySelectorAll('[data-a11y1]').length + 1);
      const s = getComputedStyle(e), r = e.getBoundingClientRect();
      return { id: e.dataset.a11y1, html: e.outerHTML.slice(0, 120), shown: r.width > 0 && r.height > 0,
               ring: (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2) || s.boxShadow !== 'none' };
    });
    if (!f) { if (out.length) break; continue; }          // past the last stop: the browser's own UI
    if (f.id === last) { if (++same > 12) break; continue; }   // a <video>'s own controls keep the video focused
    if (out.some((o) => o.id === f.id)) break;            // back at the top
    last = f.id; same = 0; out.push(f);
  }
  return out;
}

(async () => {
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  const findings = [], errors = [];
  let runs = 0;
  const add = (check, path, width, theme, what) => findings.push({ check, page: path, width, theme, what });
  for (const theme of ['light', 'dark']) for (const width of [390, 1280]) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, reducedMotion: 'reduce' });
    for (const path of pages) {
      let page;
      try {
        page = await open(context, path);
        await page.evaluate(AXE);                         // through the debugger: the page's CSP stays as served
        const axe = await page.evaluate(async (tags) => {
          const r = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
          return r.violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(' ')}`));
        }, TAGS);
        axe.forEach((a) => add('axe', path, width, theme, a));
        const low = await page.evaluate(() => [...document.querySelectorAll('.docs-otp a')]
          .filter((a) => a.getBoundingClientRect().height > 0 && a.getBoundingClientRect().height < 24)
          .map((a) => `${a.textContent.trim()}: ${a.getBoundingClientRect().height.toFixed(1)} px`));
        low.forEach((a) => add('on-this-page link under 24 px', path, width, theme, a));
        const moving = await page.evaluate(() => ({
          running: document.getAnimations().filter((a) => a.playState === 'running').length,
          playing: [...document.querySelectorAll('video')].filter((v) => !v.paused).length,
          scroll: getComputedStyle(document.documentElement).scrollBehavior }));
        if (moving.running || moving.playing || moving.scroll !== 'auto') add('moves under reduced motion', path, width, theme, JSON.stringify(moving));
        if (theme === 'light') {                          // the focus ring's width and style are the same in both themes
          const stops = await tabStops(page);
          if (stops.length < 5 || !/class="skip"|Skip to content/.test(stops[0].html)) add('first Tab stop is not the skip link', path, width, theme, stops[0] ? stops[0].html : 'none');
          stops.filter((s) => !s.ring || !s.shown).forEach((s) => add('Tab stop without a visible focus indicator', path, width, theme, s.html));
        }
        runs += 1;
      } catch (e) {
        errors.push(`${path} ${width} ${theme}: ${String(e.message || e).split('\n')[0]}`);
      } finally {
        if (page) await page.close();
      }
    }
    await context.close();
  }
  for (const width of [640, 320]) {                       // 200 % zoom of a 1280 px window; WCAG 1.4.10's 320 px
    const context = await browser.newContext({ viewport: { width, height: 450 }, colorScheme: 'light', reducedMotion: 'reduce' });
    for (const path of pages) {
      let page;
      try {
        page = await open(context, path);
        const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (over > 0) add('sideways scroll', path, width, 'light', `${over} px`);
        runs += 1;
      } catch (e) {
        errors.push(`${path} ${width}: ${String(e.message || e).split('\n')[0]}`);
      } finally {
        if (page) await page.close();
      }
    }
    await context.close();
  }
  await browser.close();
  console.log(JSON.stringify({ pages: pages.length, runs, errors, findings }));
})().catch((e) => { console.error(e); process.exit(2); });
