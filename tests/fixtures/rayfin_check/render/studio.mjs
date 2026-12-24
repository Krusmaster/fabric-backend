// Round RAYF2: builds the App package with the data product's pages (KRUSGRAPH_RAYFIN_STUDIO_PAGES) with Vite against
// the fake connector and checks every studio page in Chromium at 1280 x 720 and 375 x 812, light and dark: axe-core
// (WCAG 2.1 A and AA), no horizontal scroll, no console error, no request beyond the page, no create, update or delete,
// and the side menu by keyboard. Prints one JSON line.
//   node studio.mjs <project root> <screenshot dir> [chromium executable]
import { createRequire } from 'node:module';
import { createServer } from 'node:http';
import { copyFileSync, mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs';
import { extname, join, resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const [root, shots, executable] = process.argv.slice(2).map((a, i) => (i < 2 ? resolve(a) : a));
mkdirSync(shots, { recursive: true });

mkdirSync(join(root, 'kg-render'), { recursive: true });
for (const f of ['main.tsx', 'fake-connectors.js']) copyFileSync(join(here, f), join(root, 'kg-render', f));
const { build } = await import('vite');
writeFileSync(join(root, 'index.html'), '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Rayfin App check</title></head><body style="margin:0"><div id="root"></div><script type="module" src="/kg-render/main.tsx"></script></body></html>');
await build({
  root, logLevel: 'error', configFile: false, publicDir: false,
  resolve: {
    alias: [
      { find: /^.*\/lib\/app-connectors(\.ts)?$/, replacement: join(root, 'kg-render', 'fake-connectors.js') },
      { find: '@app', replacement: join(root, 'src') },
    ],
  },
  esbuild: { jsx: 'automatic' },
  build: { outDir: join(root, 'dist'), emptyOutDir: true, target: 'es2022', minify: false },
});

const dist = join(root, 'dist');
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
const server = createServer((req, res) => {
  const p = join(dist, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  const file = existsSync(p) && !p.endsWith('/') ? p : join(dist, 'index.html');
  res.writeHead(200, { 'content-type': types[extname(file)] ?? 'application/octet-stream' });
  res.end(readFileSync(file));
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;

const { chromium } = require('playwright');
const browser = await chromium.launch(executable ? { executablePath: executable } : {});
const axe = readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const out = { shots: [], axe: {}, overflow: {}, errors: [], external: [], mutations: [], checks: { pages: {} } };

async function settle(page) {
  await page.waitForFunction(() => !document.querySelector('.kg-loading'));
  await page.waitForTimeout(150);
}

async function open(viewport, theme) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1, colorScheme: theme });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => out.errors.push(String(e)));
  page.on('console', (m) => m.type() === 'error' && out.errors.push(m.text()));
  page.on('request', (r) => !r.url().startsWith(base) && !r.url().startsWith('data:') && out.external.push(r.url()));
  await page.goto(`${base}/?theme=${theme}`);
  await page.waitForSelector('.kg-app');
  await settle(page);
  return { ctx, page };
}

async function check(page, name) {
  await page.addScriptTag({ content: axe });
  out.axe[name] = await page.evaluate(async () => {
    const res = await window.axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] } });
    return res.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.slice(0, 3).map((n) => n.target.join(' ') + ' ' + (n.failureSummary || '').slice(0, 200)) }));
  });
  out.overflow[name] = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
}

const sizes = { desktop: { width: 1280, height: 720 }, phone: { width: 375, height: 812 } };
const groups = (page) => page.$$eval('.kg-side-group', (g) => g.map((x) => ({
  title: x.querySelector('.kg-side-title').textContent.trim(),
  pages: [...x.querySelectorAll('button')].map((b) => b.textContent.trim()),
})));

for (const [size, viewport] of Object.entries(sizes)) {
  for (const theme of ['light', 'dark']) {
    const { ctx, page } = await open(viewport, theme);
    out.checks.groups = await groups(page);
    const studio = out.checks.groups.find((g) => g.title === 'Data product')?.pages ?? [];
    for (const title of studio) {
      await page.click(`.kg-side button:text-is("${title}")`);
      await settle(page);
      const slug = title.toLowerCase().replace(/[^a-z]+/g, '-');
      await check(page, `${slug}-${size}-${theme}`);
      const path = join(shots, `studio-${slug}-${size}-${theme}.png`);
      await page.screenshot({ path, fullPage: true });
      out.shots.push(path);
      if (size === 'desktop' && theme === 'light') {
        out.checks.pages[title] = {
          heading: await page.textContent('.kg-main h2'),
          snapshot: await page.textContent('.kg-snapshot'),
          stage: await page.textContent('.kg-stage'),
          buttons: await page.$$eval('.kg-main button, .kg-main a, .kg-main input, .kg-main form', (b) => b.length),
          text: (await page.textContent('.kg-main')).slice(0, 20000),
        };
      }
    }
    out.mutations.push(...(await page.evaluate(() => window.__kgMutations || [])));
    await ctx.close();
  }
}

// keyboard: the skip link first, then the side menu; Enter opens a data product page
{
  const { ctx, page } = await open(sizes.desktop, 'light');
  await page.keyboard.press('Tab');
  out.checks.first_tab = await page.evaluate(() => document.activeElement?.textContent?.trim());
  await page.focus('.kg-side button:text-is("Relationship map")');
  await page.keyboard.press('Enter');
  await settle(page);
  out.checks.after_enter = await page.$eval('.kg-side button[aria-current=page]', (b) => b.textContent.trim());
  out.checks.target_heights = await page.$$eval('.kg-side button', (b) => b.map((x) => x.getBoundingClientRect().height));
  out.mutations.push(...(await page.evaluate(() => window.__kgMutations || [])));
  await ctx.close();
}

await browser.close();
server.close();
console.log(JSON.stringify(out));
