// A11Y2 (25 December 2026): axe-core in the three ways the audit of that day opened the site. Run by
// tests/test_a11y2_axe.py: four key pages first, then (27 December 2026) every page the site serves.
//
//   node tests/a11y2_axe.js <base url> <pages as JSON> <axe.min.js> [chromium executable]
//
// <pages as JSON> is a list of paths, each expected to answer 200, or {"pages": [...], "missing": [...]}, where a path
// in "missing" is expected to answer 404 with the site's own page for an unknown address.
//
// Each page is opened light at 1280 px, dark at 1280 px (the system's colour scheme and the theme button's data-theme on
// <html>, both) and light at 390 px. axe-core (the pinned copy of tests/fixtures/a11y1_axe, read from disk, never from a
// CDN) runs its rules tagged wcag2a, wcag2aa, wcag21a and wcag21aa, and the two best practices this round fixed findings
// of: heading-order and landmark-unique. Also measured: whether the address in a .copy-row scrolls sideways.
// A11Y2_WORKERS (default 2) pages are open at once; one browser, one context per mode.
// Prints one JSON line: {runs, axe, errors, dark: [...], violations: [{rule, impact, wcag, page, mode, target, html}], scrolling: [...]}.
const fs = require('fs');
const { chromium } = require('playwright');

const [base, pagesJson, axePath, executablePath] = process.argv.slice(2);
const given = JSON.parse(pagesJson);
const pages = Array.isArray(given) ? given : given.pages.concat(given.missing || []);
const missing = new Set(Array.isArray(given) ? [] : given.missing || []);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const BEST = ['heading-order', 'landmark-unique'];
const MODES = { light: { width: 1280, scheme: 'light' }, dark: { width: 1280, scheme: 'dark' }, phone: { width: 390, scheme: 'light' } };
const WORKERS = Math.max(1, Number(process.env.A11Y2_WORKERS) || 2);

async function scan(context, path, mode, out) {
  const page = await context.newPage();
  try {
    const answer = await page.goto(base + path, { waitUntil: 'load', timeout: 60000 });
    const want = missing.has(path) ? 404 : 200;
    if (answer.status() !== want) throw new Error(`status ${answer.status()}, expected ${want}`);
    if (mode === 'dark') await page.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
    await page.waitForTimeout(300);                     // the inline scripts that draw maps and mascots
    if (mode === 'dark') out.dark.push(await page.evaluate(() => getComputedStyle(document.body).backgroundColor));
    await page.evaluate(AXE);                           // through the debugger: the page's CSP stays as served
    const found = await page.evaluate(async ({ tags, best }) => {
      const wcag = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      const bp = await window.axe.run(document, { runOnly: { type: 'rule', values: best }, resultTypes: ['violations'] });
      const rows = (r, isWcag) => r.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, impact: v.impact, wcag: isWcag,
        target: n.target.join(' '), html: n.html.slice(0, 160) })));
      const scrolling = [...document.querySelectorAll('.copy-row pre')].filter((p) => p.scrollWidth > p.clientWidth + 1 && !p.hasAttribute('tabindex'))
        .map((p) => p.textContent.slice(0, 80));
      return { version: window.axe.version, violations: rows(wcag, true).concat(rows(bp, false)), scrolling };
    }, { tags: TAGS, best: BEST });
    out.axe = found.version; out.runs += 1;
    out.violations.push(...found.violations.map((v) => ({ ...v, page: path, mode })));
    out.scrolling.push(...found.scrolling.map((text) => ({ page: path, mode, text })));
  } catch (e) {
    out.errors.push(`${path} ${mode}: ${String(e.message || e).split('\n')[0]}`);
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  const out = { runs: 0, axe: '', errors: [], dark: [], violations: [], scrolling: [] };
  for (const [mode, m] of Object.entries(MODES)) {
    const context = await browser.newContext({ viewport: { width: m.width, height: 900 }, colorScheme: m.scheme, reducedMotion: 'reduce' });
    let next = 0;
    const worker = async () => { while (next < pages.length) await scan(context, pages[next++], mode, out); };
    await Promise.all(Array.from({ length: WORKERS }, worker));
    await context.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(2); });
