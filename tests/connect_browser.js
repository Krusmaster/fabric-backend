// n80: the Connect menu in a browser, with client registration on (all four clients), at 375 and 1280 px.
// Usage: node tests/connect_browser.js <base url> [chromium path]. Prints one JSON object the Python test asserts on.
// CN1: on /start the chooser became the guide's client picker: its tabs by keyboard, each copy button's clipboard.
// Before that, n149: the chooser is on /start, step 3 ("Choose your client"). Everything by keyboard: Tab to it, Enter opens it; the Tab order through the panel; Enter on
// "Other clients"; each copy button pressed with the keyboard and the clipboard read back; Escape closes. n91: then Tab on
// to the hub, which has no Connect button: its node is a link to /start, opened with Enter. (n206: the hub left the home page.)
const { chromium } = require('playwright');
const { open } = require('./page_ready');   // CL1: a ready page, not a quiet network
const base = process.argv[2];
const exe = process.argv[3];
(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const out = { errors: [] };
  for (const width of [375, 1280]) {
    const ctx = await browser.newContext({ viewport: { width, height: 900 }, permissions: ['clipboard-read', 'clipboard-write'] });
    const page = await ctx.newPage();
    page.on('pageerror', e => out.errors.push(`${width}: pageerror ${e.message}`));
    page.on('console', m => { if (m.type() === 'error') out.errors.push(`${width}: console ${m.text()}`); });
    await open(page, base + '/start');
    const r = {};
    // CN1: the chooser on /start became the guide's client picker. Tab from the top until a tab of the picker has the focus
    let tabs = 0;
    for (; tabs < 150; tabs++) {
      await page.keyboard.press('Tab');
      if (await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('cg-tab'))) break;
    }
    r.reachedByTab = tabs < 150;
    r.focused = await page.evaluate(() => document.activeElement.getAttribute('data-client'));
    const state = () => page.evaluate(() => ({
      selected: [...document.querySelectorAll('.cg-tab[aria-selected=true]')].map((t) => t.dataset.client),
      shown: [...document.querySelectorAll('.cg-panel')].filter((p) => !p.hidden && p.offsetHeight > 0).map((p) => p.dataset.client),
      hash: location.hash, wide: document.documentElement.scrollWidth }));
    r.first = await state();
    // each copy button pressed from the keyboard, per tab, and what it put on the clipboard
    r.copies = {};
    const copyIn = async (sel, where) => {
      for (const b of await page.$$(sel + ' [data-copy-text], ' + sel + ' [data-copy]')) {
        if (!(await b.isVisible())) continue;
        const label = (await b.textContent()).trim();
        await b.focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(80);
        r.copies[where + ': ' + label] = { clip: await page.evaluate(() => navigator.clipboard.readText()), after: (await b.textContent()).trim() };
        await page.waitForTimeout(1700);                             // the label comes back ("Copied" for 1.6 s)
      }
    };
    await copyIn('#claude', 'Claude');
    for (const c of ['cursor', 'vscode']) {
      await page.focus('.cg-tab[aria-selected=true]');
      await page.keyboard.press('ArrowRight'); await page.waitForTimeout(100);
      r['after-' + c] = await state();
      await copyIn('#' + c, c);
    }
    await copyIn('#organisation', 'IT');                             // ONB1: the consent link and the e-mail are steps 1 and 2 at the top
    // n206: the hub left the home page (its node was n91's link to /start); the home page has no chooser of its own
    await open(page, base + '/');
    r.homeHubs = await page.evaluate(() => document.querySelectorAll('.hub').length);
    r.homeChoosers = await page.evaluate(() => document.querySelectorAll('details[data-connect]').length);
    out[width] = r;
    // /consent/done after a granted consent: the next step, and its copy button
    await open(page, base + '/consent/done?admin_consent=True');
    const q = await page.$('[data-copy-text]');
    await q.focus(); await page.keyboard.press('Enter'); await page.waitForTimeout(80);
    out['consent' + width] = { clip: await page.evaluate(() => navigator.clipboard.readText()), wide: await page.evaluate(() => document.documentElement.scrollWidth),
                               next: await page.evaluate(() => document.getElementById('next').textContent) };
    await ctx.close();
  }
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
