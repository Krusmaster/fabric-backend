// WAYS1: /ways, and its entries on the home page and /pricing, at 390 and 1280 px: no sideways scroll, three cards shown,
// one column on a phone and three on a wide screen. One page.evaluate per page.
// Usage: node tests/ways1_browser.js <base url> [screenshot dir]
const { chromium } = require('playwright');
const { open } = require('./page_ready');
const base = process.argv[2];
const shots = process.argv[3];
(async () => {
  const browser = await chromium.launch();
  const out = { errors: [], pages: {} };
  for (const [width, height] of [[390, 844], [1280, 800]]) {
    const ctx = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => out.errors.push(`${width}: ${e.message}`));
    for (const path of ['/ways', '/', '/pricing']) {
      await open(page, base + path);
      out.pages[`${width}${path}`] = await page.evaluate(() => {
        const cards = [...document.querySelectorAll('.way-card')].map((c) => c.getBoundingClientRect());
        const entry = document.querySelector('#ways-in a[href="/ways"]');
        const e = entry ? entry.getBoundingClientRect() : null;
        return { overflow: document.documentElement.scrollWidth - innerWidth, cards: cards.length,
                 columns: new Set(cards.map((r) => Math.round(r.left))).size,
                 inside: cards.every((r) => r.left >= 0 && r.right <= innerWidth + 1 && r.width > 200),
                 entry: !!e && e.width > 0 && e.left >= 0 && e.right <= innerWidth + 1 };
      });
      if (shots && path === '/ways') await page.screenshot({ path: `${shots}/ways1-${width}.png`, fullPage: true });
    }
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
