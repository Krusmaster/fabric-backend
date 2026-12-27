// DBSTART1: "My data is not in Fabric yet" on /app, in Chromium (tests/test_dbstart1_browser.py runs AP2's hosted app on
// localhost with the three switches on). Walked with the synthetic exports:
//   PostgreSQL: the way in with the keyboard -> the export note -> a wrong file is refused in the browser -> the file is
//   chosen (nothing is sent) -> Send and plan -> the report files -> the count's result -> the plan with what is broken ->
//   landing -> the workspace, source and schema -> Send and compare -> Go on with these tables -> the chat offers them.
//   SQL Server: the file with several schemas -> the question -> the plan of one. Then Oracle, files, and a file whose
//   names are markup. axe-core runs at each stop; every button is measured; nothing scrolls sideways.
// Usage: node dbstart1_outside_browser.js <origin> <width> <height> <scheme> <scale> <axe.min.js or ""> <folder with the files> <screenshot prefix or "">
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const { settle, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, scale, axePath, files, shot] = process.argv.slice(2);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: Number(width), height: Number(height) }, colorScheme: scheme, deviceScaleFactor: Number(scale), acceptDownloads: true });
  const page = await context.newPage();
  const out = { errors: [], sent: [], overflow: [], small: [], violations: [], focus: [], text: {}, elsewhere: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') out.errors.push(m.text()); });
  page.on('request', (r) => {
    if (r.url().startsWith('blob:')) return;
    if (!r.url().startsWith(origin)) out.elsewhere.push(r.url());
    if (r.url().endsWith('/app/api/outside')) { const b = JSON.parse(r.postData()); out.sent.push([b.action, b.system || b.step || '', 'export' in b, 'counts' in b]); }
  });
  const chip = (text) => page.locator('#out-root .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + text + '$') }) }).first();
  const q = page.locator('#out-q');
  const at = async (re) => {
    await page.waitForFunction((x) => { const n = document.getElementById('out-q'); return n && new RegExp(x).test(n.textContent) && document.querySelector('.out-card').getAttribute('aria-busy') !== 'true'; }, re, { timeout: ANSWER_MS });
    out.focus.push([re, await page.evaluate(() => document.activeElement && document.activeElement.id === 'out-q')]);
  };
  const look = async (name, full) => {
    await settle(page);
    out.text[name] = await page.locator('.out-card').innerText();
    out.overflow.push([name, await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)]);
    out.small.push(...(await page.evaluate((n) => [...document.querySelectorAll('#out-root button, #out-root .btn, #out-root input, .out-bar button')]
      .filter((b) => b.checkVisibility()).filter((b) => b.getBoundingClientRect().height < 43.5).map((b) => n + ': ' + b.textContent), name)));
    if (axePath) {
      await page.evaluate(fs.readFileSync(axePath, 'utf8'));
      const got = await page.evaluate(async () => {
        const x = await window.axe.run('#out-root', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'] }, resultTypes: ['violations'] });
        return x.violations.map((v) => v.id + ': ' + v.nodes.map((n) => n.target.join(' ') + ' ' + (n.failureSummary || '').slice(0, 200)).join(', '));
      });
      got.forEach((v) => out.violations.push(name + ' ' + v));
    }
    if (shot) {
      if (full) await page.locator('#out-root').screenshot({ path: shot + '-' + name + '.png' });
      else await page.screenshot({ path: shot + '-' + name + '.png' });
    }
  };
  const f = (n) => path.join(files, n);
  const last = () => out.sent.length;

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')));
  try {
    // ---- the way in, with the keyboard
    const way = page.getByRole('button', { name: 'My data is not in Fabric yet' }).first();
    await way.waitFor({ timeout: ANSWER_MS });
    out.closed = { root: await page.locator('#out-root').isVisible(), chat: await page.locator('.app-chat').isVisible(), sent: last() };
    if (shot) { await settle(page); await page.screenshot({ path: shot + '-00-app.png' }); }
    await way.focus();
    await page.keyboard.press('Enter');
    await at('Where is your data today');
    out.opened = { root: await page.locator('#out-root').isVisible(), chat: await page.locator('.app-chat').isVisible() };
    await look('01-which');
    // the first choice is reached with Tab from the question
    await page.keyboard.press('Tab');
    out.firstTab = await page.evaluate(() => document.activeElement.textContent);
    // close and open again: the chat is back, then the same question
    await page.getByRole('button', { name: 'Back to my Fabric data' }).click();
    out.back = { chat: await page.locator('.app-chat').isVisible(), focus: await page.evaluate(() => document.activeElement.textContent) };
    await way.click();

    // ---- PostgreSQL
    await chip('PostgreSQL').focus();
    await page.keyboard.press('Enter');
    await at('PostgreSQL');
    await look('02-ways');
    await chip('.*[Ee]xport.*').click();
    await at('.');
    await page.locator('.out-copy').first().waitFor({ timeout: ANSWER_MS });
    await look('03-export', true);
    const [dl] = await Promise.all([page.waitForEvent('download'), page.locator('.out-save').first().click()]);
    out.script = { name: dl.suggestedFilename(), text: fs.readFileSync(await dl.path(), 'utf8') };
    await chip('I have the file').click();
    await at('Choose the file');
    out.sendOff = await chip('Send and plan').isDisabled();
    let n = last();
    const input = page.locator('.out-pick input');
    await input.setInputFiles(f('wrong.json'));
    await page.locator('.out-said .out-problem').waitFor();
    out.wrong = await page.locator('.out-said').innerText();
    await input.setInputFiles(f('sqlserver.json'));
    await page.locator('.out-said .out-problem', { hasText: 'SQL Server' }).waitFor();
    out.other = await page.locator('.out-said').innerText();
    await input.setInputFiles(f('latin1.json'));
    await page.locator('.out-said .out-problem', { hasText: 'letters' }).waitFor();
    await input.setInputFiles(f('postgres.json'));
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    out.sentBefore = last() - n;
    await look('04-file');
    await chip('Send and plan').click();
    await at('The plan for shop');
    await look('05-plan', true);
    await page.locator('summary', { hasText: 'Each table' }).click();
    await look('05b-tables', true);
    await page.getByRole('button', { name: 'Make the plan as a file' }).click();
    await page.locator('.out-acts .out-save').first().waitFor({ timeout: ANSWER_MS });
    out.reports = await page.locator('.out-acts .out-save').evaluateAll((x) => x.map((a) => a.download));
    await chip('Count before the move').click();
    await at('Do the keys and links hold');
    await look('06-count', true);
    n = last();
    await page.locator('.out-pick input').setInputFiles(f('counts-old.txt'));
    await page.locator('.out-said .out-problem').waitFor();
    out.old = await page.locator('.out-said').innerText();
    await page.locator('.out-pick input').setInputFiles(f('counts.txt'));
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    out.sentBefore += last() - n;
    await chip('Send both and plan again').click();
    await at('The plan for shop');
    await look('07-plan-counted', true);
    await page.locator('summary', { hasText: 'Each table' }).click();
    await page.locator('summary', { hasText: 'How the tables connect' }).click();
    await look('07c-plan-open', true);
    await page.setViewportSize({ width: Number(width), height: Number(height) });
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
    if (shot) { await settle(page); await page.screenshot({ path: shot + '-07b-plan-top.png' }); }
    await chip('Next: land the tables').click();
    await at('.*land.*|.*Fabric.*');
    await page.locator('.out-route').first().waitFor({ timeout: ANSWER_MS });
    await look('08-land', true);
    n = last();
    await chip('The tables are in Fabric now').click();
    await at('Where in Fabric');
    await look('09-where');
    for (let i = 0; i < 4 && (await q.textContent()).startsWith('Where in Fabric'); i++) {
      const c = page.locator('.out-choices .app-chip:not([disabled])').first();
      await c.click();
      await page.waitForFunction(() => document.querySelector('.out-card').getAttribute('aria-busy') !== 'true', null, { timeout: ANSWER_MS });
    }
    await at('The tables are here');
    out.sentBefore += last() - n;
    await look('10-here');
    await chip('Send and compare').click();
    await at('Landed');
    await look('11-compare', true);
    await page.locator('summary', { hasText: 'What holds' }).click();
    await look('11b-compare-open', true);
    await page.locator('summary', { hasText: 'Compare rows and totals too' }).click();
    await look('12-totals', true);
    await page.locator('.out-pick input').setInputFiles(f('before.csv'));
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    await chip('Send and compare the totals').click();
    await page.locator('h3', { hasText: 'in the numbers' }).waitFor({ timeout: ANSWER_MS });
    await look('13-differences', true);
    await chip('Go on with these tables').click();
    await page.locator('.app-chat').waitFor({ timeout: ANSWER_MS });
    await page.locator('#app-log .app-chip, .app-chat .app-chip').filter({ hasText: 'demo_lh' }).first().waitFor({ timeout: ANSWER_MS });
    out.goOn = await page.locator('.app-chat').innerText();
    out.fileAfterReload = await page.locator('.out-kept').isVisible();

    // ---- SQL Server
    await way.click();
    await at('Where is your data today');
    await chip('SQL Server').click();
    await at('SQL Server');
    await chip('.*[Ee]xport.*').click();
    await page.locator('.out-copy').first().waitFor({ timeout: ANSWER_MS });
    await look('20-sqlserver-export', true);
    await chip('I have the file').click();
    await at('Choose the file');
    await page.locator('.out-pick input').setInputFiles(f('sqlserver-utf16.json'));      // as a tool in Windows may save it
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    out.localRead = await page.locator('.out-said p').first().innerText();
    await chip('Send and plan').click();
    await at('several schemas');
    await look('21-schemas');
    await chip('Försäljning').click();
    await at('The plan for Försäljning');
    await chip('Plan another schema').click();
    await at('several schemas');
    await chip('sales').click();
    await at('The plan for sales');
    await page.locator('summary', { hasText: 'Each table' }).click();
    await look('22-sqlserver-plan', true);
    await chip('Count before the move').click();
    await at('Do the keys and links hold');
    await look('22b-sqlserver-count', true);
    await page.locator('.out-pick input').setInputFiles([f('counts-erp-1.txt'), f('counts-erp-2.txt')]);      // two parts run apart
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    await chip('Send both and plan again').click();
    await at('The plan for sales');
    await page.locator('summary', { hasText: 'Each table' }).click();
    await look('22c-sqlserver-counted', true);
    await page.getByRole('button', { name: 'Forget the file' }).click();
    await at('Choose the file');
    out.forgotten = { kept: await page.locator('.out-kept').isVisible(), send: await chip('Send and plan').isDisabled() };

    // ---- the local way, one way only, files
    await chip('Do it on my own computer instead').click();
    await at('own computer');
    await look('23-local', true);
    const home = async (name) => {
      while (await chip('Back').count() && !/Where is your data/.test(await q.textContent())) { const t = await q.textContent(); await chip('Back').click(); await page.waitForFunction((x) => document.getElementById('out-q').textContent !== x, t, { timeout: ANSWER_MS }); }
      await chip(name).click();
      await page.waitForFunction(() => !/Where is your data/.test(document.getElementById('out-q').textContent), null, { timeout: ANSWER_MS });
    };
    await home('Oracle');
    await look('24-oracle');
    await page.locator('.out-choices .app-chip').first().click();
    await page.locator('.out-route').first().waitFor({ timeout: ANSWER_MS });
    await look('25-oracle-land', true);
    await home('Files');
    await look('26-files');
    await home('Another database');
    await look('27-other');
    await home('Snowflake');
    await look('28-snowflake', true);

    // ---- names that are markup
    await home('PostgreSQL');
    await chip('.*[Ee]xport.*').click();
    await page.locator('.out-copy').first().waitFor({ timeout: ANSWER_MS });
    await chip('I have the file').click();
    await at('Choose the file');
    await page.locator('.out-pick input').setInputFiles(f('markup.json'));
    await page.locator('.out-said', { hasText: 'Not sent yet' }).waitFor();
    await chip('Send and plan').click();
    await at('The plan for <img');
    await look('30-markup', true);
    out.markup = await page.evaluate(() => ({ pwned: !!window.pwned, imgs: document.querySelectorAll('#out-root img').length, text: document.querySelector('.out-list').textContent.includes('<img src=x onerror=') }));
    out.storage = await page.evaluate(() => JSON.stringify(Object.entries(localStorage)) + JSON.stringify(Object.entries(sessionStorage)));
  } catch (e) {
    out.fatal = String(e.stack || e) + '\nat: ' + (await page.locator('#out-root').innerText().catch(() => ''))+ JSON.stringify(out.errors);
    if (shot) await page.screenshot({ path: shot + '-fatal.png' }).catch(() => null);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})();
