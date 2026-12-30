// COLLIN1: /trace with KRUSGRAPH_COLUMN_LINEAGE on, in Chromium: the whole path by keyboard, a file that is opened, a
// refused password, hostile and broken input, the question about one table under two names, the download, axe-core, no
// sideways scroll, and every request the page and its worker make.
// Usage: node collin1_trace_browser.js <base> <width> <height> <scheme> <axe.min.js> <files dir> [shots dir]
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");
const [base, width, height, scheme, axePath, files, shots] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, "utf8");
const exe = process.env.PLAYWRIGHT_CHROMIUM || "";

(async () => {
  const browser = await chromium.launch(exe ? { executablePath: exe } : {});
  const ctx = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme, reducedMotion: "reduce", acceptDownloads: true });
  await ctx.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base }).catch(() => {});
  const page = await ctx.newPage();
  const out = { errors: [], violations: [], overflow: [], requests: [] };
  page.on("pageerror", (e) => out.errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") out.errors.push(m.text()); });
  page.on("dialog", (d) => { out.errors.push("dialog"); d.dismiss(); });
  ctx.on("request", (r) => out.requests.push(r.method() + " " + r.url().replace(base, "") + " " + (r.postData() || "")));
  const until = async (fn, arg) => { for (let i = 0; i < 1800; i++) { if (await page.evaluate(fn, arg)) return; await page.waitForTimeout(100); } throw new Error("timeout: " + fn); };
  const text = (sel) => page.evaluate((s) => document.querySelector(s).textContent, sel);
  const press = async (sel) => { await page.focus(sel); await page.keyboard.press("Enter"); };
  let n = 0;
  async function look(name, sel) {
    out.overflow.push({ name, px: await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth) });
    await page.evaluate(AXE);
    const v = await page.evaluate(async () => (await window.axe.run({ include: [["#tr"]] }, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] }, resultTypes: ["violations"] }))
      .violations.flatMap((x) => x.nodes.map((y) => x.id + " " + y.target.join(" ") + " " + y.html.slice(0, 160))));
    out.violations.push(...v.map((x) => name + ": " + x));
    if (!shots) return;
    fs.mkdirSync(shots, { recursive: true });
    await page.evaluate((s) => document.querySelector(s).scrollIntoView({ block: "start" }), sel);
    await page.waitForTimeout(150);
    await page.screenshot({ path: path.join(shots, `collin1-${width}-${scheme}-${++n}-${name}.png`) });
  }
  const done = async () => until(() => document.getElementById("tr").getAttribute("aria-busy") === "false");
  const go = async () => { await press("#tr-run"); await done(); };

  await page.goto(base + "/check");
  out.link = await page.evaluate(() => (document.querySelector('a[href="/trace"]') || {}).textContent);
  if (shots) await page.screenshot({ path: path.join(shots, `collin1-${width}-${scheme}-0-check.png`) });
  await page.goto(base + "/trace");
  await page.waitForLoadState("networkidle");
  out.before = out.requests.length;
  await look("start", "h1");
  await press("#tr-run");
  out.empty = await text("#tr-err");

  const t0 = Date.now();
  await press("#tr-example");
  await done();
  out.first_ms = Date.now() - t0;
  out.says = await text("#tr-says");
  out.focus = await page.evaluate(() => document.activeElement.id);
  await look("example", "#tr-out-h");
  // pick a column by keyboard
  out.objects = await page.evaluate(() => [...document.querySelectorAll("#tr-object option")].map((o) => o.textContent));
  await page.focus("#tr-cols li:last-child button");
  await page.keyboard.press("Enter");
  out.picked = await text("#tr-cols button[aria-pressed=true]");
  out.way = await text("#tr-way");
  await look("column", "#tr-pick");
  await page.fill("#tr-find", "YEAR");
  out.found = await page.evaluate(() => document.querySelectorAll("#tr-cols button").length);
  await page.fill("#tr-find", "");
  await page.evaluate(() => document.querySelectorAll("#tr-out details").forEach((d) => { d.open = true; }));
  await look("order", "#tr-not-h");
  await look("joins", "#tr-conds");
  await press("#tr-text");
  await until(() => document.getElementById("tr-took").textContent !== "");
  out.copied = await page.evaluate(() => navigator.clipboard.readText()).catch(() => null);
  const [dl] = await Promise.all([page.waitForEvent("download"), press("#tr-xlsx")]);
  out.download = dl.suggestedFilename();
  if (shots) await dl.saveAs(path.join(shots, `column-mapping-example-${width}-${scheme}.xlsx`));
  out.xlsx = fs.readFileSync(await dl.path()).toString("base64");

  // opened files: a notebook in Fabric's format, an .ipynb, a password, a broken notebook, a name that is markup
  await press("#tr-clear");
  out.cleared = await page.evaluate(() => document.getElementById("tr-out").hidden && !document.getElementById("tr-way").textContent && !document.querySelectorAll("#tr-list li").length);
  await page.setInputFiles("#tr-files", fs.readdirSync(files).sort().map((f) => path.join(files, f)));
  await until(() => document.querySelectorAll("#tr-list li").length > 0);
  await page.waitForTimeout(200);
  out.listed = await page.evaluate(() => [...document.querySelectorAll("#tr-list li span")].map((x) => x.textContent));
  out.passed = await text("#tr-status");
  await go();
  out.files_says = await text("#tr-says");
  out.not_read = await text("#tr-not");
  await look("files", "#tr-out-h");
  await look("not-read", "#tr-not-h");
  out.html = await page.evaluate(() => document.getElementById("tr").innerHTML.includes("hunter2") );
  out.markup = await page.evaluate(() => ({ shown: document.getElementById("tr").textContent.includes("<img src=x"), tags: document.querySelectorAll("#tr img, #tr script").length }));

  // one table under two names
  await press("#tr-clear");
  await page.fill("#tr-paste", "CREATE TABLE dbo.orders AS SELECT r.No AS id FROM raw.o AS r;\nGO\nCREATE VIEW dbo.v AS SELECT id FROM orders;");
  await page.evaluate(() => { document.getElementById("tr-more").open = true; });
  await look("options", "#tr-more");
  await go();
  out.ask = await text("#tr-ask");
  await look("question", "#tr-ask");
  await press("#tr-ask li button");
  await done();
  out.asked = { left: await text("#tr-ask"), way: await text("#tr-way") };

  // values that can be about a person, and leaving out what is written
  await page.fill("#tr-paste", "CREATE VIEW dbo.v AS SELECT CASE WHEN s.mail = 'anna@example.com' THEN 'A17' ELSE s.code END AS x FROM dbo.s AS s;");
  await go();
  out.hidden = { way: await text("#tr-way"), said: await text("#tr-hidden") };
  await page.focus("#tr-hide"); await page.keyboard.press("Space");
  await go();
  out.hide = await text("#tr-way");
  await page.focus("#tr-hide"); await page.keyboard.press("Space");

  // deep, long and stopped
  await page.fill("#tr-paste", "SELECT " + "(".repeat(4000) + "1" + ")".repeat(4000) + " AS x INTO dbo.b FROM dbo.c;\nSELECT d.y INTO dbo.e FROM dbo.d AS d;");
  await go();
  out.deep = { err: await text("#tr-err"), says: await text("#tr-says"), not: await text("#tr-not") };
  await page.evaluate(() => { document.getElementById("tr-paste").value = Array.from({ length: 700 }, (_, i) => `CREATE VIEW dbo.v${i + 1} AS SELECT * FROM dbo.v${i};`).join("\nGO\n") + "\nGO\nCREATE VIEW dbo.z AS SELECT q FROM dbo.v700;"; });
  await go();
  out.levels = { err: await text("#tr-err"), says: await text("#tr-says") };
  await page.evaluate(() => { document.getElementById("tr-paste").value = Array.from({ length: 20000 }, (_, i) => `INSERT INTO dbo.t${i % 50} (a, b) SELECT s.a, s.b FROM dbo.s${i} AS s;`).join("\n"); });
  await press("#tr-run");
  await until(() => !document.getElementById("tr-stop").hidden);
  await press("#tr-stop");
  await done();
  out.stopped = await text("#tr-status");
  await page.fill("#tr-paste", "CREATE VIEW dbo.v AS SELECT s.a FROM dbo.s AS s;");
  await go();
  out.again = await text("#tr-says");
  out.stored = await page.evaluate(async () => JSON.stringify({ ...localStorage, ...sessionStorage }) + document.cookie + (await (window.indexedDB.databases ? indexedDB.databases() : [])).length);
  console.log(JSON.stringify(out));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
