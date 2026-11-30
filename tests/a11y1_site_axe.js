// A11Y1 (30 November 2026, backlog X-12): axe-core on every site page, in Chromium. Run by tests/test_a11y1_axe.py.
//
//   node tests/a11y1_site_axe.js <base url> <pages as JSON> <axe.min.js> [chromium executable]
//
// Every page is opened at 375 and 1280 px wide, in the light and the dark colour scheme, and axe-core (the pinned copy
// in tests/fixtures/a11y1_axe, injected from disk, never from a CDN) runs its rules tagged wcag2a, wcag2aa, wcag21a and
// wcag21aa. Prints one JSON line: {pages, runs, violations: [{rule, impact, help, page, width, theme, target}], axe}.
// The exclusions are listed in EXCLUDE with the reason for each; they are reported in the JSON line, not hidden.
const fs = require('fs');
const { chromium } = require('playwright');

const [base, pagesJson, axePath, executablePath] = process.argv.slice(2);
const pages = JSON.parse(pagesJson);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
const WIDTHS = [375, 1280];
const THEMES = ['light', 'dark'];
// None today. An entry is {selector, rule, why}, narrow (one element, one rule) and named in docs/ACCESSIBILITY.md.
const EXCLUDE = [];

async function scan(context, path, width, theme) {
  const page = await context.newPage();
  try {
    await page.goto(/^[a-z]+:/.test(path) ? path : base + path, { waitUntil: 'load', timeout: 60000 });   // a site path, or a file: URL of an editor fixture
    await page.waitForTimeout(300);                       // the inline scripts that draw maps and mascots
    await page.evaluate(AXE);                             // through the debugger: the page's CSP stays as served
    const found = await page.evaluate(async ({ tags, exclude }) => {
      const r = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return { version: window.axe.version, violations: r.violations.flatMap((v) => v.nodes
        .filter((n) => !exclude.some((e) => e.rule === v.id && n.target.join(' ') === e.selector))
        .map((n) => ({ rule: v.id, impact: v.impact, help: v.help, target: n.target.join(' '), html: n.html.slice(0, 160) }))) };
    }, { tags: TAGS, exclude: EXCLUDE });
    return { version: found.version, violations: found.violations.map((v) => ({ ...v, page: path, width, theme })) };
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  const jobs = [];
  for (const theme of THEMES) for (const width of WIDTHS) for (const p of pages) jobs.push({ p, width, theme });
  const contexts = {};
  for (const theme of THEMES) for (const width of WIDTHS)
    contexts[`${theme}${width}`] = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, reducedMotion: 'reduce' });
  const violations = [];
  let version = '';
  let runs = 0;
  const errors = [];
  let next = 0;
  async function worker() {
    while (next < jobs.length) {
      const { p, width, theme } = jobs[next++];
      try {
        const r = await scan(contexts[`${theme}${width}`], p, width, theme);
        version = r.version; runs += 1; violations.push(...r.violations);
      } catch (e) {
        errors.push(`${p} ${width} ${theme}: ${String(e.message || e).split('\n')[0]}`);
      }
    }
  }
  await Promise.all([1, 2, 3, 4].map(worker));
  await browser.close();
  console.log(JSON.stringify({ pages: pages.length, runs, axe: version, tags: TAGS, excluded: EXCLUDE, errors, violations }));
})().catch((e) => { console.error(e); process.exit(2); });
