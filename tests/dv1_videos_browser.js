// DV1: the docs page "Videos" and the pages that carry a tutorial or a Krusgraph for Fabric film, in Chromium.
// At 390 x 844 (touch, mobile) and 1280 x 800: no sideways scroll; no request to another host; no film fetched and none
// playing before a play (only the posters load); each player has controls, no autoplay, a captions track and a poster
// that loads; Tab reaches every player (it is focusable and comes in the reading order); the transcript opens.
// Usage: node tests/dv1_videos_browser.js <base url> <pages as JSON> [chromium]. Prints one JSON line.
const { chromium } = require('playwright');
const { open } = require('./page_ready');   // CL1: a ready page, not a quiet network
const [base, pagesJson, exe] = process.argv.slice(2);
const PAGES = JSON.parse(pagesJson);

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const out = { errors: [], pages: {} };
  const host = new URL(base).host;
  for (const [w, h, mobile] of [[390, 844, true], [1280, 800, false]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: mobile, hasTouch: mobile });
    for (const path of PAGES) {
      const page = await ctx.newPage();
      const foreign = [], media = [];
      page.on('pageerror', (e) => out.errors.push(`${w} ${path}: ${e.message}`));
      page.on('console', (m) => { if (m.type() === 'error') out.errors.push(`${w} ${path}: ${m.text()}`); });
      page.on('request', (r) => {
        const u = new URL(r.url());
        if (u.protocol.startsWith('http') && u.host !== host) foreign.push(r.url());
        if (/\.(mp4|vtt)(\?|$)/.test(u.pathname)) media.push(u.pathname);
      });
      await open(page, base + path);
      const s = await page.evaluate(() => {
        const vids = [...document.querySelectorAll('.dv-film video')];
        return {
          width: innerWidth, scrollWidth: document.documentElement.scrollWidth,
          players: vids.map((v) => {
            const r = v.getBoundingClientRect(), t = v.querySelector('track');
            return { id: v.closest('.dv-film').id, controls: v.controls, autoplay: v.autoplay || v.hasAttribute('autoplay'),
                     paused: v.paused, preload: v.preload, poster: v.getAttribute('poster'), track: !!t && t.kind === 'captions',
                     left: r.left, right: r.right, ratio: r.width / r.height };
          }),
          posters: vids.map((v) => v.getAttribute('poster')),
        };
      });
      s.postersLoaded = await page.evaluate(async (urls) => Promise.all(urls.map((u) => new Promise((ok) => {
        const i = new Image(); i.onload = () => ok(i.naturalWidth > 0); i.onerror = () => ok(false); i.src = u;
      }))), s.posters);
      // the keyboard: Tab until each player has had the focus
      const want = new Set(s.players.map((p) => p.id));
      const reached = [];
      for (let i = 0; i < 400 && reached.length < want.size; i++) {
        await page.keyboard.press('Tab');
        const id = await page.evaluate(() => { const a = document.activeElement; const f = a && a.tagName === 'VIDEO' && a.closest('.dv-film'); return f ? f.id : ''; });
        if (id && !reached.includes(id)) reached.push(id);
      }
      s.keyboard = reached;
      // the transcript, where there is one, opens from the keyboard
      const sum = await page.$('.dv-film-tr summary');
      if (sum) {
        await sum.focus(); await page.keyboard.press('Enter');
        s.transcriptOpen = await page.evaluate(() => document.querySelector('.dv-film-tr').open);
      }
      s.foreign = foreign; s.media = media;
      out.pages[`${path} ${w}`] = s;
      await page.close();
    }
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
