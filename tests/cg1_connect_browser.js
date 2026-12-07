// 2026-12-02, round CG1: /mcp/connect, "Connect an app or agent", in Chromium at 390 and 1280 px, light and dark.
// Usage: node tests/cg1_connect_browser.js <base url> [chromium path]. Prints one JSON line the Python test asserts on.
// By keyboard only: Tab from the top to the client list, the arrow keys through it (down at 1280 px, where it is a column;
// right at 390 px), each client's panel shown alone; every copy button pressed with Enter and the clipboard read back;
// the page never wider than the window.
const { chromium } = require('playwright');
const base = process.argv[2];
const exe = process.argv[3];
(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const out = { errors: [], runs: [] };
  for (const width of [390, 1280]) {
    for (const scheme of ['light', 'dark']) {
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: scheme,
                                             permissions: ['clipboard-read', 'clipboard-write'] });
      const page = await ctx.newPage();
      page.on('pageerror', e => out.errors.push(`${width} ${scheme}: pageerror ${e.message}`));
      page.on('console', m => { if (m.type() === 'error') out.errors.push(`${width} ${scheme}: console ${m.text()}`); });
      const resp = await page.goto(base + '/mcp/connect', { waitUntil: 'load' });
      const r = { width, scheme, status: resp.status(), clients: [], copies: [] };
      let n = 0;
      for (; n < 120; n++) {
        await page.keyboard.press('Tab');
        if (await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('cc-tab'))) break;
      }
      r.reachedByTab = n < 120;
      const state = () => page.evaluate(() => ({
        focused: document.activeElement.getAttribute('data-client'),
        selected: [...document.querySelectorAll('.cc-tab[aria-selected=true]')].map((t) => t.dataset.client),
        shown: [...document.querySelectorAll('.cc-panel')].filter((p) => !p.hidden && p.offsetHeight > 0).map((p) => p.dataset.client),
        wide: document.documentElement.scrollWidth, inner: window.innerWidth }));
      const total = await page.evaluate(() => document.querySelectorAll('.cc-tab').length);
      for (let i = 0; i < total; i++) {
        const s = await state();
        r.clients.push(s);
        // each visible copy button of the shown panel, pressed with Enter, and what it put on the clipboard
        if (scheme === 'light') {
          for (const b of await page.$$('.cc-panel:not([hidden]) [data-copy-text]')) {
            if (!(await b.isVisible())) continue;
            const want = await b.getAttribute('data-copy-text');
            await b.focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(80);
            r.copies.push({ client: s.selected[0], want, clip: await page.evaluate(() => navigator.clipboard.readText()) });
          }
          await page.focus('.cc-tab[aria-selected=true]');
        }
        await page.keyboard.press(width >= 900 ? 'ArrowDown' : 'ArrowRight'); await page.waitForTimeout(60);
      }
      r.wrapped = (await state()).selected;                        // past the last client, back to the first
      out.runs.push(r);
      await ctx.close();
    }
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
