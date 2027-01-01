// CHKSRC1: /check's "Where is your data?" in Chromium, for one database of the three: the chooser, the whole path by
// keyboard on the recorded results of the invented shop, a refused connection string, hostile names, many tables with more
// than one counting query, axe-core, no sideways scroll, and that the page asks for nothing but its two anonymous events.
// Usage: node chksrc1_sources_browser.js <base> <width> <height> <scheme> <axe.min.js> <database> <dir with export.json, counts.txt, many.json> [shots dir]
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const [base, width, height, scheme, axePath, db, dir, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, "utf8");
const read = (n) => fs.readFileSync(path.join(dir, n), "utf8");
const exe = process.env.PLAYWRIGHT_CHROMIUM || "";

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const ctx = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme, reducedMotion: "reduce" });
  await ctx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base }).catch(() => {});
  const page = await ctx.newPage();
  const out = { errors: [], violations: [], overflow: [], requests: [] };
  page.on("pageerror", (e) => out.errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  page.on("dialog", (d) => { out.errors.push("dialog"); d.dismiss(); });
  const until = async (fn, arg) => { for (let i = 0; i < 1800; i++) { if (await page.evaluate(fn, arg)) return; await page.waitForTimeout(100); } throw new Error("timeout: " + fn); };
  const text = (sel) => page.evaluate((s) => document.querySelector(s).textContent, sel);
  const press = async (sel) => { await page.focus(sel); await page.keyboard.press("Enter"); };
  const seen = () => page.evaluate(() => ({
    panel: !document.getElementById("src-in").hidden, files: !document.getElementById("check-drop").hidden,
    postgres: !document.getElementById("postgres").hidden && document.getElementById("postgres").open,
    queries: [...document.querySelectorAll("div.src-one")].filter((n) => !n.hidden).map((n) => n.dataset.db) }));
  let n = 0;
  async function look(name, sel) {
    out.overflow.push({ name, px: await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth) });
    await page.evaluate(AXE);
    const v = await page.evaluate(async () => (await window.axe.run({ include: [["#sources"]] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] }, resultTypes: ["violations"] }))
      .violations.flatMap((x) => x.nodes.map((y) => x.id + " " + y.target.join(" ") + " " + y.html.slice(0, 120))));
    out.violations.push(...v.map((x) => name + ": " + x));
    if (!shots) return;
    fs.mkdirSync(shots, { recursive: true });
    await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "start" }), sel);
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(shots, `chksrc1-${db}-${width}-${scheme}-${++n}-${name}.png`) });
  }

  await page.goto(base + "/check");
  out.start = await seen();
  await look("choice", "#sources");
  await page.focus('input[value="files"]');
  out.walk = [];
  for (let i = 0; i < 4; i++) { await page.keyboard.press("ArrowDown"); out.walk.push(await seen()); }
  await page.check(`input[value="${db}"]`);
  await press(`[data-copy="#src-sql-${db}"]`);
  await page.waitForTimeout(200);
  out.copied = await page.evaluate(() => navigator.clipboard.readText()).catch(() => null);
  out.sql1 = await text("#src-sql-" + db);
  await look("query", "#sources");
  await look("paste", "#src-paste1-help");
  await until(() => /ready/.test(document.getElementById("check-status").textContent));
  page.on("request", (r) => out.requests.push(r.method() + " " + r.url().replace(base, "") + " " + (r.postData() || "")));

  async function refused(area, button, err, value) {
    await page.fill(area, value);
    await press(button);
    await until((s) => document.querySelector(s).textContent !== "", err);
    return { says: await text(err), left: await page.inputValue(area), focus: await page.evaluate(() => document.activeElement.id) };
  }
  out.secret = await refused("#src-paste1", "#src-go1", "#src-err1", "mysql://shop:hunter2@db.example.com:3306/shop");
  await look("refused", "#src-paste1");
  out.cut = await refused("#src-paste1", "#src-go1", "#src-err1", read("export.json").slice(0, 900));

  // names with markup in them, and 200 tables: every name is text, and the count is more than one query
  await page.fill("#src-paste1", read("many.json"));
  await press("#src-go1");
  await until(() => !document.getElementById("src-map-part").hidden && document.activeElement.id === "src-map-h");
  out.hostile = await page.evaluate(() => ({ shown: document.getElementById("src-found").textContent.includes("<img src=x"), tags: document.querySelectorAll("#sources img, #sources script").length }));
  out.manySaid = await text("#src-said");
  out.manyTicked = await page.evaluate(() => document.querySelectorAll("#src-choose input:checked").length);
  await page.evaluate(() => document.querySelectorAll("#src-choose input:not(:disabled)").forEach((i) => { i.checked = true; }));
  await press("#src-go2");
  await until(() => !document.getElementById("src-counting").hidden);
  out.manyQueries = await page.evaluate(() => [...document.querySelectorAll("#src-queries pre")].map((p) => p.textContent.slice(0, 60)));
  await look("many-queries", "#src-queries");

  await page.fill("#src-paste1", read("export.json"));
  await press("#src-go1");
  await until(() => !document.getElementById("src-found").textContent.includes("<img") && document.activeElement.id === "src-map-h");
  out.said = await text("#src-said");
  out.map = await page.evaluate(() => document.querySelectorAll("#src-map svg text").length);
  await look("map", "#src-map-h");
  await look("links", "#src-found");
  out.ticked = await page.evaluate(() => [...document.querySelectorAll("#src-choose input:checked")].map((i) => i.value));
  await look("choose", "#src-count-h");
  await page.evaluate(() => document.querySelectorAll("#src-choose input:not(:disabled)").forEach((i) => { i.checked = true; }));
  await press("#src-go2");
  await until(() => !document.getElementById("src-counting").hidden && document.querySelectorAll("#src-queries pre").length === 1);
  out.sql2 = await text("#src-queries code");
  await look("counting", "#src-counting");
  out.swapped = await refused("#src-paste2", "#src-go3", "#src-err3", read("export.json"));
  await page.fill("#src-paste2", read("counts.txt"));
  await press("#src-go3");
  await until(() => !document.getElementById("src-result-part").hidden);
  out.focus = await page.evaluate(() => document.activeElement.id);
  out.result = await text("#src-result");
  await look("result", "#src-result-h");
  await look("map-counted", "#src-map-h");
  await look("broken-rows", "#src-look0");
  await look("keys-to-add", "#src-add0");
  await look("links-to-add", "#src-add1");
  out.stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }) + document.cookie);
  // another database starts from nothing, and the page's own check still runs on the same worker
  await page.check(`input[value="${db === "mysql" ? "snowflake" : "mysql"}"]`);
  out.cleared = await page.evaluate(() => ({ paste: document.getElementById("src-paste1").value, map: document.getElementById("src-map-part").hidden, result: document.getElementById("src-result-part").hidden }));
  await page.click("#check-sample");
  await until(() => !!document.documentElement.dataset.checkMs);
  out.sample = await text("#check-verdict");
  // PostgreSQL's own panel, opened from the chooser, uses the same worker too
  await page.check('input[value="postgres"]');
  await page.fill("#pg-paste1", '{"a": 1}');
  await press("#pg-go1");
  await until(() => document.getElementById("pg-err1").textContent !== "");
  out.postgres = await text("#pg-err1");
  page.removeAllListeners("request");
  await page.goto("about:blank");
  await page.goto(base + "/check#" + db);
  out.linked = await seen();
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
