// SUPA1: /check's panel for Supabase and PostgreSQL with KRUSGRAPH_CHECK_POSTGRES on, in Chromium: the whole path by
// keyboard on the recorded results of the invented shop, a refused connection string, wrong and hostile input, axe-core,
// no sideways scroll, and that the page asks for nothing but its own files and its two anonymous events.
// Usage: node supa1_postgres_browser.js <base> <width> <height> <scheme> <axe.min.js> <fixtures dir> [shots dir]
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const [base, width, height, scheme, axePath, fixtures, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, "utf8");
const read = (n) => fs.readFileSync(path.join(fixtures, n), "utf8");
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
  let n = 0;
  async function look(name, sel) {
    out.overflow.push({ name, px: await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth) });
    await page.evaluate(AXE);
    const v = await page.evaluate(async () => (await window.axe.run({ include: [["#postgres"]] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] }, resultTypes: ["violations"] }))
      .violations.flatMap((x) => x.nodes.map((y) => x.id + " " + y.target.join(" ") + " " + y.html.slice(0, 120))));
    out.violations.push(...v.map((x) => name + ": " + x));
    if (!shots) return;
    fs.mkdirSync(shots, { recursive: true });
    await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "start" }), sel);
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(shots, `supa1-${width}-${scheme}-${++n}-${name}.png`) });
  }

  await page.goto(base + "/check");
  out.closed = await page.evaluate(() => !document.getElementById("postgres").open);
  await look("choice", ".check-examples");
  await press("#postgres > summary");
  await until(() => document.getElementById("postgres").open);
  await press('[data-copy="#pg-sql1"]');
  await page.waitForTimeout(200);
  out.copied = await page.evaluate(() => navigator.clipboard.readText()).catch(() => null);
  out.sql1 = await text("#pg-sql1");
  await look("query", "#postgres");
  await until(() => /ready/.test(document.getElementById("check-status").textContent));
  page.on("request", (r) => out.requests.push(r.method() + " " + r.url().replace(base, "") + " " + (r.postData() || "")));

  async function refused(area, button, err, value) {
    await page.fill(area, value);
    await press(button);
    await until((s) => document.querySelector(s).textContent !== "", err);
    const r = { says: await text(err), left: await page.inputValue(area), focus: await page.evaluate(() => document.activeElement.id) };
    return r;
  }
  out.secret = await refused("#pg-paste1", "#pg-go1", "#pg-err1", "postgresql://postgres:hunter2@db.example.supabase.co:5432/postgres");
  await look("refused", "#pg-paste1");
  out.wrong = await refused("#pg-paste1", "#pg-go1", "#pg-err1", '{"a": 1}');
  out.empty = await refused("#pg-paste1", "#pg-go1", "#pg-err1", " ");
  await page.evaluate(() => { document.getElementById("pg-paste1").value = "x".repeat(3 * 1024 * 1024); });
  await press("#pg-go1");
  await until(() => /MB/.test(document.getElementById("pg-err1").textContent));
  out.big = await text("#pg-err1");

  const hostile = JSON.parse(read("export.json"));
  hostile.columns.forEach((c) => { if (c.table_name === "carts") c.table_name = "<img src=x onerror=alert(1)>"; });
  ["tables", "constraints"].forEach((k) => (hostile[k] || []).forEach((c) => { if (c.table_name === "carts") c.table_name = "<img src=x onerror=alert(1)>"; }));
  await page.fill("#pg-paste1", JSON.stringify(hostile));
  await press("#pg-go1");
  await until(() => !document.getElementById("pg-map-part").hidden);
  out.hostile = await page.evaluate(() => ({ shown: document.getElementById("pg-found").textContent.includes("<img src=x"), tags: document.querySelectorAll("#postgres img, #postgres script").length }));

  await page.fill("#pg-paste1", JSON.stringify([{ krusgraph_export: JSON.parse(read("export.json")) }], null, 2));
  await press("#pg-go1");
  await until(() => !document.getElementById("pg-said").textContent.includes("<") && !document.getElementById("pg-found").textContent.includes("<img") && document.activeElement.id === "pg-map-h");
  out.said = await text("#pg-said");
  out.found = await text("#pg-found");
  out.map = await page.evaluate(() => document.querySelectorAll("#pg-map svg text").length);
  await look("map", "#pg-map-h");
  await look("links", "#pg-found");
  out.ticked = await page.evaluate(() => [...document.querySelectorAll("#pg-choose input:checked")].map((i) => i.value));
  await look("choose", "#pg-count-h");
  await page.focus("#pg-choose input:not(:disabled)");
  await page.keyboard.press("Space"); await page.keyboard.press("Space");
  await press("#pg-go2");
  await until(() => !document.getElementById("pg-counting").hidden);
  out.sql2 = await text("#pg-sql2");
  await look("counting", "#pg-counting");
  out.swapped = await refused("#pg-paste2", "#pg-go3", "#pg-err3", read("export.json"));
  await page.fill("#pg-paste2", read("counts.txt"));
  await press("#pg-go3");
  await until(() => !document.getElementById("pg-result-part").hidden);
  out.focus = await page.evaluate(() => document.activeElement.id);
  out.result = await text("#pg-result");
  await look("result", "#pg-result-h");
  await look("map-counted", "#pg-map-h");
  await look("broken-rows", "#pg-look0");
  await look("keys-to-add", "#pg-add");
  await look("validate", "#pg-validate");
  out.stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }) + document.cookie);
  // the page's own check still runs on the same worker
  await page.click("#check-sample");
  await until(() => !!document.documentElement.dataset.checkMs);
  out.sample = await text("#check-verdict");
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
