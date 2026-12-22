// MB2 (the founder, 7 December 2026, "kör mobilrundan"): every public page on a phone, 390 x 844 (touch, mobile). For each
// page: whether the page scrolls sideways, every element that runs past the screen's right edge (the site clips
// sideways overflow on <html>, so a page that would scroll shows as a cut-off element instead), and every diagram box
// (a sketch's .hs-scroll, a relationship map's .check-map) that scrolls sideways inside itself. On /demo, after the
// sample has run, the relationship map's smallest label in px. Usage: node mb2_mobile_browser.js <base> <pages.json> [chromium]
// Prints JSON {errors, pages: {path: {scrollWidth, width, cut: [...], diagramScroll: [...]}}, demoMap: {...}}.
const { chromium } = require('playwright');
const { open } = require('./page_ready');
const [base, pagesJson, exe] = process.argv.slice(2);
const paths = JSON.parse(pagesJson);

const measure = () => {
  const vw = document.documentElement.clientWidth;
  const name = (el) => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
    (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).join('.') : '');
  const cut = [], diagramScroll = [];
  for (const el of document.body.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || getComputedStyle(el).visibility === 'hidden') continue;
    let inBox = false;                     // inside a box that scrolls or clips on its own (a table, a code block)
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      if (getComputedStyle(a).overflowX !== 'visible') { inBox = true; break; }
    }
    if (!inBox && r.right > vw + 1) cut.push(name(el) + ' right=' + Math.round(r.right));
  }
  for (const el of document.querySelectorAll('.hs-scroll, .check-map, .cx-frame')) {
    if (el.getBoundingClientRect().width && el.scrollWidth > el.clientWidth + 1) diagramScroll.push(name(el) + ` ${el.scrollWidth}/${el.clientWidth}`);
  }
  return { scrollWidth: document.documentElement.scrollWidth, width: vw, cut: cut.slice(0, 10), diagramScroll };
};

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const errors = [], pages = {};
  for (const p of paths) {
    const page = await ctx.newPage();
    try {
      await open(page, base + p);
      pages[p] = await page.evaluate(measure);
    } catch (e) { errors.push(`${p}: ${e.message.slice(0, 300)}`); }
    await page.close();
  }
  // /demo runs the sample and draws the relationship map: on a phone it is drawn tall, its labels at 13 px or more
  const page = await ctx.newPage();
  let demoMap = null;
  try {
    await open(page, base + '/demo');
    await page.waitForSelector('.check-map svg .m-node', { timeout: 180000 });
    await page.waitForTimeout(800);
    demoMap = await page.evaluate(() => {
      const svg = document.querySelector('.check-map svg'), r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
      const sizes = [...svg.querySelectorAll('text')].map((t) => parseFloat(getComputedStyle(t).fontSize) * r.width / vb.width);
      const box = svg.parentElement;
      return { tall: svg.classList.contains('m-tall'), minFont: Math.min(...sizes), right: r.right, width: document.documentElement.clientWidth,
               scroll: box.scrollWidth - box.clientWidth, texts: sizes.length };
    });
  } catch (e) { errors.push(`/demo map: ${e.message.slice(0, 300)}`); }
  await browser.close();
  console.log(JSON.stringify({ errors, pages, demoMap }));
})().catch((e) => { console.error(e); process.exit(1); });
