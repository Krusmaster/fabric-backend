// ERCLEAN1: a card's map under a fake host. Usage: node mcp_apps_erclean1_browser.js <card.html> <jobs.json>
// jobs.json: [{ sc, tool, theme, width }].
// Prints a JSON list, one answer per job.
const { chromium } = require('playwright');
const fs = require('fs');
const card = fs.readFileSync(process.argv[2], 'utf8'), jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

function read() {                                          // runs in the card
  const pic = [...document.querySelectorAll('.kg-pic')].pop(), svg = pic.querySelector('svg'), root = pic.parentNode;
  const css = (e, p, pseudo) => getComputedStyle(e, pseudo)[p];
  const rect = (g) => { const r = g.querySelector('rect'); return { x: +r.getAttribute('x'), y: +r.getAttribute('y'), w: +r.getAttribute('width'), h: +r.getAttribute('height') }; };
  const nodes = [...svg.querySelectorAll('.kgc-n')].map(g => {
    const b = rect(g), r = g.querySelector('rect'), texts = [...g.children].filter(x => x.localName === 'text'), key = g.querySelector('.kgc-key circle');
    return { t: g.getAttribute('data-table'), fill: css(r, 'fill'), stroke: css(r, 'stroke'), dash: css(r, 'strokeDasharray'),
      text: texts.map(x => x.textContent), title: g.querySelector('title') ? g.querySelector('title').textContent : '', key: key ? css(key, 'stroke') : '',
      noKey: g.querySelector('.kgc-nk') ? g.querySelector('.kgc-nk').textContent : '',
      spills: texts.some(x => { const q = x.getBBox(); return q.x < b.x || q.x + q.width > b.x + b.w || q.y + q.height > b.y + b.h + 1; }) };
  });
  const lines = [...svg.querySelectorAll('.kgc-e')].map(g => ({ id: g.getAttribute('data-id'), stroke: css(g.querySelector('line'), 'stroke'), dash: css(g.querySelector('line'), 'strokeDasharray') }));
  const labels = [...svg.querySelectorAll('.kgc-lab')].map(g => ({ id: g.getAttribute('data-id'), text: [...g.querySelectorAll('text')].map(x => x.textContent),
    ink: css(g.querySelector('text.r'), 'fill'), fill: css(g.querySelector('rect'), 'fill'), stroke: css(g.querySelector('rect'), 'stroke') }));
  return { nodes, lines, labels, desc: svg.getAttribute('aria-label'), bg: css(document.body, 'backgroundColor'),
    legend: [...root.querySelectorAll('.kg-legend .lg')].map(s => ({ text: s.textContent, colour: css(s, 'backgroundColor', '::before'), dash: css(s, 'backgroundImage', '::before') })),
    list: [...root.querySelectorAll('.kg-list li')].map(li => li.textContent), out: [...document.querySelectorAll('.kg-out')].map(e => e.textContent) };
}

(async () => {
  const browser = await chromium.launch(), answers = [];
  for (const { sc, tool, theme, width } of jobs) {
    const ctx = await browser.newContext({ colorScheme: theme, viewport: { width, height: 900 } });
    const page = await ctx.newPage(), errors = [], requests = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => { if (/^https?:/.test(r.url())) requests.push(r.url()); });
    await page.setContent('<body style="margin:0"><iframe id="f" sandbox="allow-scripts" style="border:0;width:' + width + 'px;height:600px"></iframe></body>');
    await page.evaluate(([card, sc, tool]) => {
      const f = document.getElementById('f'), send = (m) => f.contentWindow.postMessage(Object.assign({ jsonrpc: '2.0' }, m), '*');
      window.addEventListener('message', e => {
        const m = e.data;
        if (m.method === 'ui/initialize') send({ id: m.id, result: { protocolVersion: '2026-01-26', hostCapabilities: { serverTools: {} }, hostContext: { toolInfo: { tool: { name: tool } } } } });
        else if (m.method === 'ui/notifications/initialized') {
          send({ method: 'ui/notifications/tool-input', params: { arguments: {} } });
          send({ method: 'ui/notifications/tool-result', params: { content: [{ type: 'text', text: '{}' }], structuredContent: sc } });
        } else if (m.method === 'ui/notifications/size-changed') f.style.height = m.params.height + 'px';
      });
      f.srcdoc = card;
    }, [card, sc, tool]);
    await page.waitForTimeout(900);
    const fr = page.frames().find(x => x !== page.mainFrame());
    await fr.evaluate(() => { const d = document.querySelector('details.kg-full'); if (d) d.open = true; });
    await page.waitForTimeout(400);
    const out = await fr.evaluate(read);
    out.errors = errors; out.requests = requests; answers.push(out);
    await ctx.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify(answers));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
