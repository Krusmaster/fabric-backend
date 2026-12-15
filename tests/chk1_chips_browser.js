// CHK1: /check's guided demo with KRUSGRAPH_CHECK_CHIPS on, in Chromium. The chips per step, what each chip's answer
// says, the card only after the dry run (the Power BI model draft) with its link to /app, the keyboard, no sideways
// scroll, axe-core on the guide, the chips and the card, reduced motion, and that the page makes no request of its own.
// Usage: node chk1_chips_browser.js <base> <width> <height> <scheme> <axe.min.js> [shots dir]
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [base, width, height, scheme, axePath, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, "utf8");
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const exe = process.env.PLAYWRIGHT_CHROMIUM || "";

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const W = Number(width);
  const ctx = await browser.newContext({ viewport: { width: W, height: Number(height) }, colorScheme: scheme, reducedMotion: "reduce", deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const out = { errors: [], violations: [], overflow: [], steps: {} };
  const requests = [];
  page.on("request", (r) => requests.push(r.method() + " " + r.url()));
  page.on("pageerror", (e) => out.errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  // waitForFunction evaluates a string in newer Playwright, which the page's CSP refuses: poll instead
  const until = async (fn, arg) => { for (let i = 0; i < 1800; i++) { if (await page.evaluate(fn, arg)) return; await page.waitForTimeout(100); } throw new Error("timeout: " + fn); };
  const chips = () => page.evaluate(() => [...document.querySelectorAll("#chk-chips .chk-chip")].map((b) => b.textContent));
  const overflow = async (where) => out.overflow.push({ where, px: await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth) });
  const cardShown = () => page.evaluate(() => !document.getElementById("check-own").hidden);
  async function axe(where) {
    await page.evaluate(AXE);
    const v = await page.evaluate(async (tags) => {
      const x = await window.axe.run({ include: [["#check-guide"], ["#check-own"]] }, { runOnly: { type: "tag", values: tags }, resultTypes: ["violations"] });
      return x.violations.flatMap((v) => v.nodes.map((n) => ({ rule: v.id, target: n.target.join(" "), html: n.html.slice(0, 160) })));
    }, TAGS);
    out.violations.push(...v.map((x) => ({ ...x, where })));
  }
  // a chip's click: what the log said for it (the visitor's words, then Onto's answer)
  async function ask(label) {
    const n = await page.evaluate(() => document.querySelectorAll("#chk-log .chk-msg").length);
    await page.click("#chk-chips .chk-chip >> text=" + JSON.stringify(label));
    await until((k) => document.querySelectorAll("#chk-log .chk-msg").length >= k + 2, n);
    return page.evaluate(() => { const m = [...document.querySelectorAll("#chk-log .chk-msg")].slice(-2); return { you: m[0].textContent, onto: m[1].textContent }; });
  }
  async function shot(name, sel) {
    if (!shots) return;
    fs.mkdirSync(shots, { recursive: true });
    await page.locator(sel).screenshot({ path: path.join(shots, name) });
  }

  await page.goto(base + "/check?example=sample&guide=1");
  await until(() => !!document.documentElement.dataset.checkMs && document.getElementById("check-guide").dataset.step === "1"
    && document.querySelectorAll("#chk-chips .chk-chip").length > 0);
  const atDone = requests.length;
  out.page = await page.evaluate(() => ({ title: document.getElementById("check-guide-h").textContent,
    summary: document.getElementById("check-map-summary").textContent,
    tables: [...document.querySelectorAll("#check-tables > p")].map((p) => p.textContent),
    buttons: [...document.querySelectorAll("#chk-chips .chk-chip")].every((b) => b.tagName === "BUTTON" && b.type === "button" && b.tabIndex === 0),
    row: getComputedStyle(document.getElementById("chk-chips")).overflowX,
    wrap: getComputedStyle(document.getElementById("chk-chips")).flexWrap,
    transition: getComputedStyle(document.querySelector("#chk-chips .chk-chip")).transitionDuration,
    focusIn: (() => { const b = document.querySelector("#chk-chips .chk-chip"); b.focus(); return document.activeElement === b; })(),
    keyLog: document.getElementById("chk-log").getAttribute("role") + "/" + document.getElementById("chk-log").getAttribute("aria-live") }));
  out.steps.map = { chips: await chips(), card: await cardShown() };
  out.steps.map.keys = await ask("Check the keys");
  out.steps.map.link = await ask("Explain this link");
  // the keyboard: Enter on a focused chip sends it
  await page.focus('#chk-chips .chk-chip[data-chip="keys"]');
  const before = await page.evaluate(() => document.querySelectorAll("#chk-log .chk-msg").length);
  await page.keyboard.press("Enter");
  await until((k) => document.querySelectorAll("#chk-log .chk-msg").length >= k + 2, before);
  out.steps.map.keyboard = true;
  await overflow("map, answers");
  await axe("map, answers");
  if (W === 1280 && scheme === "light") await shot("chk1-1280-light-chips.png", "#check-guide");

  await page.click("#check-guide-next");
  await until(() => document.getElementById("check-guide").dataset.step === "2");
  out.steps.total = { title: await page.textContent("#check-guide-h"), chips: await chips(), log: await page.evaluate(() => document.querySelectorAll("#chk-log .chk-msg").length) };
  out.steps.total.answer = await ask(out.steps.total.chips[0]);

  await page.click("#check-guide-next");
  await until(() => document.getElementById("check-guide").dataset.step === "3");
  out.steps.decide = { title: await page.textContent("#check-guide-h"), chips: await chips(), card: await cardShown() };
  out.steps.decide.answer = await ask(out.steps.decide.chips[0]);
  await overflow("decision");
  await axe("decision");

  out.steps.build = { answer: await ask("Show what would be built") };
  await until(() => !!document.querySelector("#check-model h3") && !document.getElementById("check-own").hidden);
  out.steps.build.card = await cardShown();
  out.steps.build.chips = await chips();
  out.card = await page.evaluate(() => { const c = document.getElementById("check-own");
    return { title: c.querySelector("h3").textContent, line: c.querySelector("p").textContent, links: [...c.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]),
             afterBuild: !!(document.getElementById("check-build").compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING) }; });
  await page.evaluate(() => document.getElementById("check-guide").scrollIntoView({ block: "start" }));
  out.steps.build.model = await ask("Explain the semantic model");
  out.steps.build.own = await ask("Try on my own tables");
  await page.waitForTimeout(50);
  out.steps.build.focus = await page.evaluate(() => document.activeElement && document.activeElement.id);
  await overflow("after the dry run");
  await axe("after the dry run");
  if (W === 390 && scheme === "dark") await shot("chk1-390-dark-chips.png", "#check-guide");
  if (W === 390 && scheme === "dark") await shot("chk1-390-dark-card.png", "#check-own");
  if (W === 1280 && scheme === "light") await shot("chk1-1280-light-card.png", "#check-own");

  await page.click("#check-guide-next");
  await until(() => document.getElementById("check-guide").dataset.step === "4");
  out.steps.last = { title: await page.textContent("#check-guide-h"), chips: await chips() };
  out.requests = requests.slice(atDone).filter((r) => !/\/check\/event\?/.test(r));
  out.allGet = requests.every((r) => r.startsWith("GET "));
  out.foreign = requests.filter((r) => !r.includes(new URL(base).host) && !/ (data|blob):/.test(r));
  process.stdout.write(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e.stack || String(e)); process.exit(1); });
