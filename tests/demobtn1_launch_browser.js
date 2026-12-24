// DEMOBTN1: the site's floating "Try a demo" button never covers something to read or press at a phone's width. Each
// page is scrolled from top to bottom (on /check after the sample's guided demo has run); at every step, wherever the
// button can be seen its box meets no heading, no control, no picture and no line of text. Also: its accessible name,
// that it is the mascot alone under 720 px and the pill with words at 1280, and that with the keyboard's focus it shows.
// Usage: node demobtn1_launch_browser.js <base> <width> <height> <scheme> [shots dir] [before|after]
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [base, width, height, scheme, shots, tag] = process.argv.slice(2);
const exe = process.env.PLAYWRIGHT_CHROMIUM || "";
const W = Number(width), H = Number(height);
const PAGES = ["/check?example=sample&guide=1", "/", "/sources", "/docs"];

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, colorScheme: scheme, reducedMotion: "reduce", deviceScaleFactor: 2,
                                         isMobile: W < 720, hasTouch: W < 720 });
  const page = await ctx.newPage();
  const out = { errors: [], pages: {} };
  page.on("pageerror", (e) => out.errors.push(e.message));
  const until = async (fn) => { for (let i = 0; i < 1800; i++) { if (await page.evaluate(fn)) return; await page.waitForTimeout(100); } throw new Error("timeout: " + fn); };
  const frames = () => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

  // what the button's box meets, measured independently of site.js: headings, controls and pictures by their box, text
  // by its own line boxes (every text node on the page)
  // WEBT1: one round trip per scroll step: with a `top`, the probe scrolls there (instantly, as reduced motion makes
  // site.css do anyway) and waits two frames first, what scrollTo, frames() and probe() did in three round trips; `at`
  // is where the page is when it looks
  const probe = (top) => page.evaluate(async (top) => {
    if (top !== undefined) {
      window.scrollTo({ top, behavior: "instant" });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
    }
    const at = Math.round(window.scrollY);
    const b = document.getElementById("kgcLaunch");
    if (!b || b.hidden) return { at, pill: false };
    const s = getComputedStyle(b), p = b.getBoundingClientRect();
    const shown = s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0.05;
    if (!shown) return { at, pill: true, shown: false };
    const meets = (r) => r.width > 1 && r.height > 1 && r.left < p.right && p.left < r.right && r.top < p.bottom && p.top < r.bottom;
    const skip = (el) => b.contains(el) || el.closest(".kgc, .site-header, [aria-hidden='true']") || el.closest("details:not([open]) > :not(summary)");
    const seen = (el) => { const c = getComputedStyle(el); return c.visibility !== "hidden" && c.display !== "none" && Number(c.opacity) > 0.05; };
    const name = (el) => el.tagName + (el.id ? "#" + el.id : "") + ":" + (el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 40);
    const hits = [];
    for (const el of document.querySelectorAll("h1,h2,h3,h4,h5,h6,button,a,input,select,textarea,summary,label,[role=button],img,video,canvas,[data-kgc-avoid]"))
      if (!skip(el) && seen(el) && meets(el.getBoundingClientRect())) hits.push(name(el));
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      if (!/\S/.test(t.nodeValue) || !t.parentElement || skip(t.parentElement) || !seen(t.parentElement)) continue;
      if (t.parentElement.closest("script,style,template,noscript")) continue;
      const range = document.createRange(); range.selectNodeContents(t);
      if ([...range.getClientRects()].some(meets)) hits.push("text:" + t.nodeValue.trim().slice(0, 40));
    }
    return { at, pill: true, shown: true, hits: [...new Set(hits)].slice(0, 4) };
  }, top);

  for (const p of PAGES) {
    await page.goto(base + p, { waitUntil: "load" });
    if (p.startsWith("/check")) {
      await until(() => !!document.documentElement.dataset.checkMs && document.getElementById("check-guide") && document.getElementById("check-guide").dataset.step === "1");
    }
    await page.waitForTimeout(300);
    const run = { steps: 0, shown: 0, hits: [], off: [] };
    run.button = await page.evaluate(() => {
      const b = document.getElementById("kgcLaunch"), r = b.getBoundingClientRect();
      return { name: b.innerText.trim() || b.textContent.trim(), w: Math.round(r.width), h: Math.round(r.height),
               words: getComputedStyle(b).fontSize !== "0px", fig: getComputedStyle(b.querySelector(".kgc-fig")).display };
    });
    const total = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
    for (let y = 0; ; y = Math.min(y + 90, total)) {
      const r = await probe(y);
      run.steps++;
      if (Math.abs(r.at - y) > 1) run.off.push({ y, at: r.at });
      if (r.shown) { run.shown++; if (r.hits.length) run.hits.push({ y, hits: r.hits }); }
      if (y >= total) break;
    }
    run.shownAtEnd = (await probe()).shown;
    out.pages[p] = run;
  }

  // the keyboard: with the focus the button shows, wherever the page is
  await page.goto(base + "/check?example=sample&guide=1", { waitUntil: "load" });
  await until(() => !!document.documentElement.dataset.checkMs && document.getElementById("check-guide") && document.getElementById("check-guide").dataset.step === "1");
  await page.evaluate(() => document.getElementById("check-guide").scrollIntoView({ block: "center" }));
  await frames();
  await page.keyboard.press("Tab");                                   // a keyboard interaction first, so :focus-visible applies
  await page.evaluate(() => document.getElementById("kgcLaunch").focus());
  await frames(); await page.waitForTimeout(250);
  out.focused = await page.evaluate(() => { const b = document.getElementById("kgcLaunch"), s = getComputedStyle(b);
    return { active: document.activeElement === b, opacity: Number(s.opacity), events: s.pointerEvents, visibility: s.visibility }; });

  // screenshots: /check with the heading under the guided panel ("Enough to start", or "We need your knowledge about" since LINK1) at the foot of the screen, where the
  // button sits; and the page's end
  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    const where = await page.evaluate(() => {
      const h = [...document.querySelectorAll("h2,h3,h4,p,strong,span")].find((e) => /^(Enough to start|We need your knowledge about)/.test(e.textContent.trim()) && e.offsetParent);
      if (!h) return false;
      const r = h.getBoundingClientRect();
      window.scrollTo({ top: window.scrollY + r.bottom - innerHeight + 40, behavior: "instant" });
      return true;
    });
    await frames(); await page.waitForTimeout(250);
    if (where) await page.screenshot({ path: path.join(shots, `demobtn1-${tag || "after"}-${W}-${scheme}-check.png`) });
    await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" }));
    await frames(); await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(shots, `demobtn1-${tag || "after"}-${W}-${scheme}-end.png`) });
  }
  process.stdout.write(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e.stack || String(e)); process.exit(1); });
