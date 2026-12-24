// A11Y1 (30 November 2026, backlog X-12): axe-core on the Krusgraph editor, in Chromium. Run by
// tests/test_a11y1_axe.py.
//
//   node tests/a11y1_editor_axe.js <out dir> <python with the test extras> <axe.min.js> [chromium executable]
//
// The editor is the W13 end-to-end harness (workload/scripts/e2e: the real ModelItemEditor with a stand-in Fabric host,
// bundled by bundle.js, served by engine.py on the Fabric and SQL doubles of tests/golden_support.py; synthetic shop
// rows, no tenant, no network). Each state a person reaches on the main path is scanned with axe-core's rules tagged
// wcag2a, wcag2aa, wcag21a and wcag21aa, at 1280 and 390 px, with the browser in the light and the dark colour scheme
// (the editor itself keeps Fabric's light theme): the empty state, the source picked, the review after Find keys and the
// check (U2: the map), Decide with its list and a rule's popover open, the dry run, Choose what to build (U1: the dry run's Change drawer, with More outputs open), the result with the next steps, the reopened Data
// product page, and, on the `forbidden` scenario, the no-access message. Prints one JSON line:
// {runs, states, violations: [{rule, impact, help, state, width, theme, target, html}], excluded, known, known_found,
// errors, axe}.
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { chromium } = require('playwright');

const [outDir, PY, axePath, executablePath] = process.argv.slice(2);
const ROOT = path.resolve(__dirname, '..');
const { bundle } = require(path.join(ROOT, 'workload', 'scripts', 'e2e', 'bundle.js'));
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];
// Fluent UI's focus manager (Tabster) puts <i data-tabster-dummy tabindex=0 aria-hidden> guards at the edges of tab
// lists and toolbars on purpose, for arrow-key navigation; axe reports them as aria-hidden-focus. The same narrow
// exclusion as workload/scripts/e2e/run.js (WB8), counted in the JSON line, named in docs/ACCESSIBILITY.md.
const EXCLUDE = '[data-tabster-dummy]';
// Findings left for another round, each one rule on one component, reported in the JSON line (known) and listed in
// docs/ACCESSIBILITY.md; the test fails on anything else. U1 fixed the one A11Y1 left (the data flow boxes' names,
// dataFlow.boxLabel), so there is none now.
const KNOWN = [];
const PORT = 8900 + Math.floor(Math.random() * 90);
const BASE = `http://127.0.0.1:${PORT}`;

const violations = [];
const knownFound = [];
const states = new Set();
const errors = [];
let runs = 0;
let excluded = 0;
let version = '';

async function scan(page, state, width, theme) {
  states.add(state);
  if (!(await page.evaluate(() => !!window.axe))) await page.evaluate(AXE);
  excluded = Math.max(excluded, await page.evaluate((sel) => document.querySelectorAll(sel).length, EXCLUDE));
  const r = await page.evaluate(async ({ tags, sel, known }) => {
    const res = await window.axe.run({ exclude: [[sel]] }, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'], elementRef: true });
    return { version: window.axe.version, v: res.violations.flatMap((v) => v.nodes.map((n) => ({
      rule: v.id, impact: v.impact, help: v.help, target: n.target.join(' '), html: n.html.slice(0, 160),
      known: (known.find((k) => k.rule === v.id && n.element && n.element.matches(k.selector)) || {}).owner || null }))) };
  }, { tags: TAGS, sel: EXCLUDE, known: KNOWN });
  version = r.version; runs += 1;
  for (const v of r.v) (v.known ? knownFound : violations).push({ ...v, state, width, theme });
}

const settle = (p, ms = 1500) => p.waitForTimeout(ms);
const button = (p, name, exact = false) => p.getByRole('button', { name, exact }).first();
const scenario = (name) => fetch(`${BASE}/e2e/scenario`, { method: 'POST', body: JSON.stringify({ name }) });

async function mainPath(browser, width, theme) {
  const ctx = await browser.newContext({ viewport: { width, height: width < 600 ? 844 : 860 }, colorScheme: theme, reducedMotion: 'reduce' });
  const step = async (state, fn) => {
    try { await fn(); } catch (e) { errors.push(`${state} ${width} ${theme}: ${String(e.message || e).split('\n')[0]}`); throw e; }
  };
  try {
    const p = await ctx.newPage();
    await p.goto(`${BASE}/index.html?fresh=1`); await settle(p, 1200);
    await step('empty state', async () => { await p.getByText('Choose a source').first().waitFor({ timeout: 15000 }); await scan(p, 'empty state', width, theme); });
    await step('source picked', async () => { await button(p, 'Choose a source').click(); await settle(p); await scan(p, 'source picked', width, theme); });
    await step('review and check', async () => {
      await button(p, 'Find keys and relationships').click();
      // U2: Find keys lands on the map (step 2, Check) once the check that runs on its own has answered
      await button(p, 'Next: Decide').waitFor({ timeout: 30000 }); await settle(p, 800);
      await scan(p, 'review and check', width, theme);
    });
    // U2 (backlog U-04): Decide, the evidence with Accept and Reject on each row (the list opened)
    await step('decide', async () => {
      await button(p, 'Next: Decide').click(); await settle(p, 600);
      await p.locator('.kg-decide-list > summary').click(); await settle(p, 400);
      await p.locator('.krusgraph-pill-button').first().click(); await settle(p, 400);   // the rule's popover, open
      await scan(p, 'decide', width, theme);
      await p.keyboard.press('Escape'); await settle(p, 300);
    });
    // U1: the dry run of the suggested set; Choose what to build is its Change drawer. U2: Decide's primary, Accept all 13
    // that passed, starts it
    await step('dry run', async () => {
      await button(p, /^Accept all \d+ that passed$/).click();
      await p.getByText(/Nothing was created or changed in Fabric/).first().waitFor({ timeout: 30000 }); await settle(p, 800);
      await scan(p, 'dry run', width, theme);
    });
    await step('choose what to build', async () => {
      await p.locator("[data-u1='change']").click(); await settle(p);
      await p.getByRole('dialog').getByText('Choose what to build').first().waitFor({ timeout: 15000 });
      await p.locator('details.kg-more-outputs > summary').first().click(); await settle(p, 400);
      await scan(p, 'choose what to build', width, theme);
      await p.keyboard.press('Escape'); await settle(p, 600);
    });
    // UX1: the dry run's Next: Create writes nothing; the Create step shows what it writes and asks first
    await step('create confirmation', async () => {
      await button(p, /^Next: Create$/).click(); await settle(p, 800);
      await p.getByText('This writes to Fabric.').first().waitFor({ timeout: 15000 });
      await scan(p, 'create confirmation', width, theme);
    });
    await step('result and next steps', async () => {
      await button(p, /^Create \d+ items?$/).click(); await settle(p, 7000);
      await scan(p, 'result and next steps', width, theme);
    });
    await step('data product page', async () => {
      const r = await ctx.newPage();
      await r.goto(`${BASE}/index.html`); await settle(r, 3000);
      if (!/Data product: /.test(await r.innerText('body'))) { await button(r, 'Data product', true).click(); await settle(r, 3000); }
      await scan(r, 'data product page', width, theme);
    });
  } catch { /* recorded in errors; the next variant runs */ } finally {
    await ctx.close();
  }
}

async function noAccess(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 860 }, reducedMotion: 'reduce' });
  try {
    await scenario('forbidden');
    const p = await ctx.newPage();
    await p.goto(`${BASE}/index.html?fresh=1`); await settle(p, 1200);
    await button(p, 'Choose a source').click(); await settle(p);
    await button(p, 'Find keys and relationships').click().catch(() => {});
    await p.getByText(/cannot open/).first().waitFor({ timeout: 20000 }); await settle(p, 500);
    await scan(p, 'no access (Fabric answers 403)', 1280, 'light');
  } catch (e) {
    errors.push(`no access: ${String(e.message || e).split('\n')[0]}`);
  } finally {
    await ctx.close();
    await scenario('shop');
  }
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const dist = path.join(outDir, 'dist');
  await bundle(dist);
  const engine = spawn(PY, [path.join(ROOT, 'workload', 'scripts', 'e2e', 'engine.py'), '--port', String(PORT), '--static', dist], { cwd: ROOT, stdio: ['ignore', 'ignore', 'pipe'] });
  let engineLog = '';
  engine.stderr.on('data', (d) => { engineLog += d; });
  let up = false;
  for (let i = 0; i < 120 && !up; i++) {
    try { up = (await fetch(`${BASE}/e2e/log`)).ok; } catch { await new Promise((r) => setTimeout(r, 250)); }
  }
  if (!up) { console.error(engineLog.slice(-2000)); engine.kill(); process.exit(2); }
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  try {
    for (const width of [1280, 390]) for (const theme of ['light', 'dark']) await mainPath(browser, width, theme);
    await noAccess(browser);
  } finally {
    await browser.close();
    engine.kill();
  }
  console.log(JSON.stringify({ runs, states: [...states], axe: version, tags: TAGS, excluded: { selector: EXCLUDE, why: 'Fluent UI Tabster focus guards', most_on_one_page: excluded }, known: KNOWN, known_found: knownFound, errors, violations }));
})().catch((e) => { console.error(e); process.exit(2); });
