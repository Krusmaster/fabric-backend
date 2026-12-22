// APLLM2: "Continue in your assistant" in /app, in Chromium (tests/test_apllm2_handoff.py runs the hosted app on
// localhost with KRUSGRAPH_APP_HANDOFF on, the synthetic SAP demo and the in-memory Fabric of tests/ap2_support.py).
// Walked: the workspace, Next: Check (the card at the end of the check's bubble), Copy the prompt, Open Claude (a new
// tab to claude.ai/new, answered here, never reached; the prompt on the clipboard), the keyboard order through the card,
// then Next: Decide, Accept with quarantine, Next: Dry run (the card at the end of the dry run's bubble). axe-core (the
// pinned copy) after settle() with both cards drawn, the page's and the card's sideways overflow, the smallest target.
//
// Usage: node apllm2_handoff_browser.js <origin> <width> <height> <scheme> <axe.min.js> [<shot prefix>]
const fs = require('fs');
const { chromium } = require('playwright');
const { settle, shoot, ANSWER_MS } = require('./app_settle');
const [origin, width, height, scheme, axePath, shot] = process.argv.slice(2);
const AXE = fs.readFileSync(axePath, 'utf8');
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'];

(async () => {
  const browser = await chromium.launch();
  const W = Number(width);
  const context = await browser.newContext({ viewport: { width: W, height: Number(height) }, deviceScaleFactor: W < 500 ? 2 : 1, colorScheme: scheme });
  await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin });
  await context.route('https://claude.ai/**', (r) => r.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>stand-in</title>' }));
  const page = await context.newPage();
  const out = { errors: [], requests: [], bodies: [] };
  page.on('pageerror', (e) => out.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/403|404/.test(m.text())) out.errors.push(m.text()); });
  page.on('request', (r) => {
    const u = new URL(r.url());
    if (r.method() === 'POST' && /handoff/.test(u.pathname)) { out.requests.push(u.pathname); out.bodies.push(r.postData()); }
  });
  const chip = (text) => page.locator('#app-input .app-chip', { hasText: text }).first();
  const named = (name) => page.locator('#app-input .app-chip').filter({ has: page.locator('span', { hasText: new RegExp('^' + name + '$') }) }).first();
  const read = (li) => li.evaluate((n) => {
    const c = n.querySelector('.handoff-card');
    const pre = c.querySelector('.handoff-prompt');
    return {
      title: c.querySelector('h3').textContent, follows: c.querySelector('.handoff-follows').textContent,
      prompt: pre ? pre.textContent : null, cards: n.querySelectorAll('.handoff-card').length,
      inBubble: ['thinker', 'builder'].find((k) => n.classList.contains(k)) || '',
      clients: Array.from(c.querySelectorAll('.handoff-go')).map((a) => ({ name: a.getAttribute('data-client'), href: a.getAttribute('href'),
        target: a.getAttribute('target'), rel: a.getAttribute('rel') }))
    };
  });

  const hop1 = await context.request.get(origin + '/app', { maxRedirects: 0 });
  const hop2 = await context.request.get(origin + hop1.headers()['location'], { maxRedirects: 0 });
  const entra = new URL(hop2.headers()['location']);
  await page.goto(origin + '/app/callback?code=browser&state=' + encodeURIComponent(entra.searchParams.get('state')), { timeout: 60000 });
  try {
    await named('demo').click({ timeout: ANSWER_MS });
    await chip('Next: Check').click({ timeout: ANSWER_MS });
    const checkLi = page.locator('#app-log > li.app-msg.thinker', { has: page.locator('.check-kpis') }).last();
    await checkLi.locator('.handoff-card').waitFor({ timeout: ANSWER_MS });
    out.focusAfterCheck = await page.evaluate(() => {
      const a = document.activeElement;
      const sp = a && a.querySelector && a.querySelector('span');
      return (sp ? sp.textContent : (a && a.textContent) || '').trim();
    });
    out.check = await read(checkLi);
    const card = checkLi.locator('.handoff-card');
    await card.locator('.handoff-copy').click();
    await page.waitForFunction(() => /Copied/.test((document.querySelector('.handoff-said') || {}).textContent || ''), null, { timeout: 5000 });
    out.said = await card.locator('.handoff-said').textContent();
    out.copied = await page.evaluate(() => navigator.clipboard.readText());
    await page.evaluate(() => navigator.clipboard.writeText(''));
    const [popup] = await Promise.all([context.waitForEvent('page'), card.locator('.handoff-go[data-client="Claude"]').click()]);
    await popup.waitForLoadState();
    out.popup = popup.url();
    await popup.close();
    await page.waitForFunction(() => /new chat/.test((document.querySelector('.handoff-said') || {}).textContent || ''), null, { timeout: 5000 });
    out.claudeSaid = await card.locator('.handoff-said').textContent();
    out.claudeCopied = await page.evaluate(() => navigator.clipboard.readText());
    // the keyboard order through the card, from its prompt
    await card.locator('.handoff-prompt').focus();
    out.tabOrder = [];
    for (let i = 0; i < 4; i++) {
      out.tabOrder.push(await page.evaluate(() => {
        const a = document.activeElement;
        return a.tagName.toLowerCase() + ':' + (a.getAttribute('aria-label') || a.textContent.trim());
      }));
      await page.keyboard.press('Tab');
    }
    if (shot) await shoot(page, card, { path: shot + '-check.png' });
    await chip('Next: Decide').click();
    await page.locator('.app-dec').first().waitFor({ timeout: ANSWER_MS });
    await page.locator('.app-dec-opts .app-chip', { hasText: 'Accept with quarantine' }).last().click();
    await page.locator('.app-badge.mine').first().waitFor({ timeout: ANSWER_MS });
    await chip('Next: Dry run').click();
    const dryLi = page.locator('#app-log > li.app-msg.builder', { has: page.locator('ul.app-items') }).last();
    await dryLi.locator('.handoff-card').waitFor({ timeout: ANSWER_MS });
    out.dry = await read(dryLi);
    await settle(page);
    if (shot) await shoot(page, dryLi.locator('.handoff-card'), { path: shot + '-dry-run.png' });
    await page.evaluate(AXE);
    out.axe = await page.evaluate(async (tags) => {
      const x = await window.axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
      return x.violations.flatMap((v) => v.nodes.map((n) => v.id + ' ' + n.target.join(' ')));
    }, TAGS);
    out.overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    out.cardOverflow = await page.evaluate(() => Math.max.apply(null, Array.from(document.querySelectorAll('.handoff-card')).map((c) =>
      Math.max.apply(null, Array.from(c.querySelectorAll('*')).map((n) => n.getBoundingClientRect().right)) - c.getBoundingClientRect().right)));
    out.targetMin = await page.evaluate(() => Math.min.apply(null, Array.from(document.querySelectorAll('.handoff-card .app-chip'))
      .filter((n) => n.offsetParent).map((n) => n.getBoundingClientRect().height)));
  } catch (e) {
    out.fatal = e.message.slice(0, 800) + ' text ' + (await page.locator('#app-log').innerText()).slice(-1500);
  }
  await browser.close();
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
