// SRC2: the chat's "Try a demo" button on /sources and its two source pages at 390, 768, 1280 and 1440 px: scrolled
// from top to bottom, wherever the button is visible its box intersects no card and no table (it steps aside over
// [data-kgc-avoid], site.js, as on /check). Usage: node browser_src1_pill.js <base> [chromium]
const { chromium } = require('playwright');
const [base, exe] = process.argv.slice(2);
(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const errors = [], runs = {}, jobs = [];
  for (const path of ['/sources', '/sources/salesforce', '/sources/dynamics365', '/sources/sap', '/sources/m3']) {
    for (const width of [390, 768, 1280, 1440]) jobs.push(async () => {
      const mobile = width === 390;
      const ctx = await browser.newContext({ viewport: { width, height: mobile ? 844 : 900 }, isMobile: mobile, hasTouch: mobile });
      const page = await ctx.newPage();
      page.on('pageerror', (e) => errors.push(`${path} ${width}: ${e.message}`));
      await page.goto(base + path, { waitUntil: 'load' });
      await page.waitForTimeout(300);
      const run = { pill: false, steps: 0, shown: 0, hits: [], off: [] };
      const total = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
      for (let y = 0; ; y = Math.min(y + 150, total)) {
        // one round trip per step (scroll, two frames, look): the system pages grew with SITE2, and three round trips
        // per 150 px took the 20 runs past the test's 300 s limit on CI. WEBT1: the scroll is instant: site.css scrolls
        // the page smoothly, so a plain scrollTo(0, top) is still on its way after two frames (it was some 60 px down
        // when it asked for 900) and the look was not where the step said; `at` is where the page is when it looks
        const r = await page.evaluate(async (top) => {
          window.scrollTo({ top, behavior: 'instant' });
          await new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(res)));
          const at = Math.round(window.scrollY);
          const b = document.getElementById('kgcLaunch');
          if (!b || b.hidden) return { at, pill: false };
          const s = getComputedStyle(b), p = b.getBoundingClientRect();
          if (s.visibility === 'hidden' || s.display === 'none' || s.opacity === '0') return { at, pill: true, shown: false };
          const hits = [...document.querySelectorAll('[data-page] .card, [data-page] table, [data-page] .table-wrap, [data-page] .src-mod')]
            .filter((el) => el.matches('details') || !el.closest('details:not([open])'))   // a closed <details>' content is not shown
            .filter((el) => { const q = el.getBoundingClientRect();
              return q.width && q.left < p.right && p.left < q.right && q.top < p.bottom && p.top < q.bottom; })
            .map((el) => el.tagName + '.' + el.className + (el.id ? '#' + el.id : ''));
          return { at, pill: true, shown: true, hits };
        }, y);
        run.steps++;
        if (Math.abs(r.at - y) > 1) run.off.push({ y, at: r.at });
        if (r.pill) run.pill = true;
        if (r.shown) { run.shown++; if (r.hits.length) run.hits.push({ y, hits: r.hits.slice(0, 3) }); }
        if (y >= total) break;
      }
      runs[`${path} ${width}`] = run;
      await ctx.close();
    });
  }
  // WEBT1: the 20 runs are independent (a context each) and mostly wait for frames: four at a time, in one browser
  let next = 0;
  await Promise.all([1, 2, 3, 4].map(async () => { while (next < jobs.length) await jobs[next++](); }));
  await browser.close();
  console.log(JSON.stringify({ errors, runs }));
})();
