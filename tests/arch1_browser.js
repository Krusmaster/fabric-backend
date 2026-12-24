// ARCH1: the architecture docs page at 360 and 1280 px, light and dark: the picture that is shown fits its frame and the
// page does not scroll sideways. With a third argument, also writes screenshots (<dir>/arch1-<width>.png) at 1280 and 390.
// Usage: node tests/arch1_browser.js <base url> [screenshot dir]
const { chromium } = require('playwright');
const { open } = require('./page_ready');
const base = process.argv[2];
const shots = process.argv[3];
const PATH = '/docs/hosting-and-permissions/architecture';
(async () => {
  const browser = await chromium.launch();
  const out = { errors: [], sizes: {} };
  for (const [width, height] of [[360, 780], [1280, 800]]) for (const scheme of ['light', 'dark']) {
    const ctx = await browser.newContext({ viewport: { width, height }, colorScheme: scheme, reducedMotion: 'reduce' });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => out.errors.push(`${width}-${scheme}: ${e.message}`));
    await open(page, base + PATH);
    out.sizes[`${width}-${scheme}`] = await page.evaluate(() => {
      const W = document.documentElement.clientWidth;
      const shown = [...document.querySelectorAll('figure.cx-arch svg.cx-svg')].filter((s) => s.getBoundingClientRect().width > 0);
      const svg = shown[0];
      const r = svg ? svg.getBoundingClientRect() : null;
      const frame = svg ? svg.closest('.cx-frame').getBoundingClientRect() : null;
      // every text of the drawing inside the drawing's own box (nothing cut off at the right edge)
      const cut = svg ? [...svg.querySelectorAll('text')].filter((t) => { const b = t.getBoundingClientRect();
        return b.right > r.right + 1 || b.left < r.left - 1; }).map((t) => t.textContent) : [];
      const small = svg ? Math.min(...[...svg.querySelectorAll('text')].map((t) => t.getBoundingClientRect().height)) : 0;
      const bg = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number);
      return { shown: shown.length, overflow: document.documentElement.scrollWidth - innerWidth,
               left: r ? r.left : -1, right: r ? r.right : -1, page: W, inFrame: !!r && r.left >= frame.left - 1 && r.right <= frame.right + 1,
               cut, small, dark: (bg[0] + bg[1] + bg[2]) / 3 < 128 };
    });
    await ctx.close();
  }
  if (shots) for (const width of [1280, 390]) {
    const ctx = await browser.newContext({ viewport: { width, height: 900 }, deviceScaleFactor: 2, reducedMotion: 'reduce' });
    const page = await ctx.newPage();
    await open(page, base + PATH);
    await page.screenshot({ path: `${shots}/arch1-${width}.png`, fullPage: true });
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
