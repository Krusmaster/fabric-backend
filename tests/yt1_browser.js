// YT1: the home page's YouTube demo film, click to load. At 375 and 1280 px: before the click nothing is requested from
// another host and there is no iframe; a plain click puts exactly one youtube-nocookie.com player in the facade's place
// (the player's request is answered here with an empty page, so the test needs no network); the replay plays on the
// docs page "What you can ask" and its Pause button works.
// Usage: node tests/yt1_browser.js <base url> [chromium path]. Prints one JSON object the Python test asserts on.
const { chromium } = require('playwright');
const base = process.argv[2], exe = process.argv[3];
(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const out = { errors: [] };
  for (const width of [375, 1280]) {
    const ctx = await browser.newContext({ viewport: { width, height: 800 } });
    const page = await ctx.newPage();
    page.on('pageerror', (e) => out.errors.push(`${width}: ${e.message}`));
    const foreign = [];
    page.on('request', (r) => { const u = new URL(r.url()); if (u.origin !== new URL(base).origin) foreign.push(u.origin + u.pathname); });
    await ctx.route('https://www.youtube-nocookie.com/**', (route) => route.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>player</title>' }));
    await page.goto(base + '/', { waitUntil: 'load' });
    await page.waitForTimeout(500);
    const before = await page.evaluate(() => {
      const f = document.querySelector('#demo-film'), a = f && f.querySelector('a.demo-yt-facade');
      const r = a ? a.getBoundingClientRect() : null;
      return { iframes: document.querySelectorAll('iframe').length, href: a && a.getAttribute('href'),
               width: r && r.width, height: r && r.height, overflow: document.documentElement.scrollWidth > innerWidth,
               note: f && f.querySelector('figcaption').textContent.trim() };
    });
    before.foreign = foreign.slice();
    // the iframe's request starts after it is inserted (and it is lazy): wait for that request, not only the element
    const player = page.waitForRequest((r) => r.url().startsWith('https://www.youtube-nocookie.com/'), { timeout: 10000 }).catch(() => {});
    await page.click('#demo-film a.demo-yt-facade');
    await page.waitForSelector('#demo-film iframe', { timeout: 5000 }).catch(() => {});
    await player;
    const after = await page.evaluate(() => {
      const fs = [...document.querySelectorAll('iframe')], f = fs[0];
      return { iframes: fs.length, url: location.pathname, facade: !!document.querySelector('#demo-film a.demo-yt-facade'),
               src: f && f.getAttribute('src'), title: f && f.getAttribute('title'), allow: f && f.getAttribute('allow'),
               allowfullscreen: !!f && f.hasAttribute('allowfullscreen'), loading: f && f.getAttribute('loading'),
               referrerpolicy: f && f.getAttribute('referrerpolicy'), focused: !!f && document.activeElement === f,
               width: f && f.getBoundingClientRect().width, height: f && f.getBoundingClientRect().height };
    });
    after.foreign = foreign.slice();
    out['home' + width] = { before, after };
    // the replay on its docs page: the turns animate, and Pause pauses them
    await page.goto(base + '/docs/get-started/what-you-can-ask', { waitUntil: 'load' });
    const state = () => page.evaluate(() => getComputedStyle(document.querySelector('.session-turn')).animationPlayState);
    const playing = await state();
    await page.click('.session-pause');
    out['replay' + width] = { playing, paused: await state(), button: (await page.textContent('.session-pause')).trim(),
                              pressed: await page.getAttribute('.session-pause', 'aria-pressed') };
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
