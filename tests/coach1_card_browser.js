// COACH1: a card in Chromium under a fake host that takes messages for the chat. Reads what is visible, clicks the button
// with the label `click`, and returns what the card then asked the host to say.
// Usage: node coach1_card_browser.js <card.html> <data.json> [screenshot.png]
// data.json: {result, args, width, scheme, click}. Prints {buttons, visible, overflow, said, errors}.
const { chromium } = require('playwright');
const fs = require('fs');
const card = fs.readFileSync(process.argv[2], 'utf8');
const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
(async () => {
  const browser = await chromium.launch();
  const width = data.width || 390;
  const page = await browser.newPage({ colorScheme: data.scheme || 'light', deviceScaleFactor: 2, viewport: { width, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.setContent(`<body style="margin:0"><iframe id="f" sandbox="allow-scripts" style="border:0;width:${width}px;height:2400px"></iframe></body>`);
  await page.evaluate(([card, data]) => {
    const f = document.getElementById('f');
    window.said = [];
    window.addEventListener('message', e => {
      const m = e.data;
      const reply = r => f.contentWindow.postMessage({ jsonrpc: '2.0', id: m.id, result: r }, '*');
      if (m.method === 'ui/initialize') reply({ protocolVersion: '2026-01-26', hostCapabilities: { message: { text: {} } }, hostContext: { theme: data.scheme || 'light' } });
      else if (m.method === 'ui/notifications/initialized') {
        f.contentWindow.postMessage({ jsonrpc: '2.0', method: 'ui/notifications/tool-input', params: { arguments: data.args || {} } }, '*');
        f.contentWindow.postMessage({ jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: data.result }, '*');
      } else if (m.id != null) { if (m.method === 'ui/message') window.said.push(m.params); reply({}); }
    });
    f.srcdoc = card;
  }, [card, data]);
  await page.frameLocator('#f').locator('main').waitFor({ timeout: 10000 });
  await page.waitForTimeout(600);
  const frame = page.frames().find(x => x !== page.mainFrame());
  const out = await frame.evaluate(() => {
    const vis = e => !!e && !e.closest('[hidden]') && !(e.closest('details:not([open])') && !e.closest('summary')) && e.getClientRects().length > 0;
    const walker = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT), parts = [];
    while (walker.nextNode()) { const n = walker.currentNode; if (n.textContent.trim() && vis(n.parentElement)) parts.push(n.textContent.trim()); }
    return { buttons: Array.from(document.querySelectorAll('.nx-b, .st-acts button')).filter(vis).map(b => b.textContent.trim()),
             visible: parts.join(' '), overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
             height: Math.ceil(document.querySelector('main').getBoundingClientRect().bottom) };
  });
  if (process.argv[4]) await page.screenshot({ path: process.argv[4], clip: { x: 0, y: 0, width, height: Math.min(out.height + 16, 2400) }, fullPage: true });
  if (data.click) {
    await page.frameLocator('#f').locator('button.nx-b', { hasText: data.click }).first().click({ timeout: 10000 });
    await page.waitForTimeout(400);
  }
  out.said = await page.evaluate(() => window.said);
  console.log(JSON.stringify({ ...out, errors }));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
