// ERCLEAN1: a card's map under a fake host. Usage: node mcp_apps_erclean1_browser.js <card.html> <jobs.json>
// jobs.json: [{ sc, tool, theme, width, act }]; act: true also points at, focuses and taps lines and changes the width.
// Prints a JSON list, one answer per job.
const { chromium } = require('playwright');
const fs = require('fs');
const card = fs.readFileSync(process.argv[2], 'utf8'), jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

function read() {                                          // runs in the card
  const pic = [...document.querySelectorAll('.kg-pic')].pop(), svg = pic.querySelector('svg'), root = pic.parentNode;
  const css = (e, p) => getComputedStyle(e)[p];
  const rect = (g) => { const r = g.querySelector('rect'); return { x: +r.getAttribute('x'), y: +r.getAttribute('y'), w: +r.getAttribute('width'), h: +r.getAttribute('height') }; };
  const texts = (g) => [...g.querySelectorAll('text')];
  const nodes = [...svg.querySelectorAll('.kgc-n')].map(g => {
    const b = rect(g);
    return { t: g.getAttribute('data-table'), cls: g.getAttribute('class'), box: b, fill: css(g.querySelector('rect'), 'fill'), stroke: css(g.querySelector('rect'), 'stroke'),
      text: texts(g).map(x => x.textContent), title: g.querySelector('title').textContent,
      keyMark: g.querySelector('.kgc-key') ? css(g.querySelector('.kgc-key'), 'stroke') : '', ink: css(texts(g)[0], 'fill'),
      spills: texts(g).some(x => { const r = x.getBBox(); return r.x + r.width > b.x + b.w || r.y + r.height > b.y + b.h + 1; }) };
  });
  const lines = [...svg.querySelectorAll('.kgc-e')].map(g => {
    const p = g.querySelector('.line'), pts = [];
    for (let d = 0; d <= p.getTotalLength(); d += 2) { const q = p.getPointAtLength(d); pts.push([q.x, q.y]); }
    const inside = (b, pad) => pts.some(q => q[0] > b.x + pad && q[0] < b.x + b.w - pad && q[1] > b.y + pad && q[1] < b.y + b.h - pad);
    return { id: g.getAttribute('data-id'), cls: g.getAttribute('class'), say: g.getAttribute('aria-label'), stroke: css(p, 'stroke'), dash: css(p, 'strokeDasharray'), width: css(p, 'strokeWidth'),
      through: nodes.filter(n => inside(n.box, 1)).map(n => n.t) };
  });
  const labels = [...svg.querySelectorAll('.kgc-lab')].map(g => ({ id: g.getAttribute('data-id'), box: rect(g), text: texts(g).map(x => x.textContent), ink: css(texts(g)[0], 'fill') }));
  const meet = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  const all = nodes.concat(labels), overlaps = [];
  all.forEach((a, i) => all.slice(i + 1).forEach(b => { if (meet(a.box, b.box)) overlaps.push([a.t || a.id, b.t || b.id]); }));
  return { nodes, lines, labels, overlaps, width: +svg.getAttribute('width'), height: +svg.getAttribute('height'), room: pic.clientWidth,
    scroll: document.documentElement.scrollWidth, view: document.documentElement.clientWidth, desc: svg.getAttribute('aria-label'),
    legend: [...root.querySelectorAll('.kg-legend .lg')].map(s => ({ text: s.textContent, cls: s.className, stroke: css(s.querySelector('path'), 'stroke'), dash: css(s.querySelector('path'), 'strokeDasharray'), width: css(s.querySelector('path'), 'strokeWidth') })),
    list: [...root.querySelectorAll('.kg-list li')].map(li => li.textContent), out: [...document.querySelectorAll('.kg-out')].map(e => e.textContent),
    tip: pic.querySelector('.kg-tip').hidden ? null : pic.querySelector('.kg-tip').textContent, bg: css(document.body, 'backgroundColor') };
}

(async () => {
  const browser = await chromium.launch(), answers = [];
  for (const { sc, tool, theme, width, act } of jobs) {
    const ctx = await browser.newContext({ colorScheme: theme, viewport: { width, height: 900 }, hasTouch: true });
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
    if (act) {
      const tip = async () => (await fr.evaluate(read)).tip;
      // a point on the second line's own path, on the page
      const spot = await fr.evaluate(() => {
        const l = document.querySelectorAll('.kgc-e')[1].querySelector('.line'), p = l.getPointAtLength(l.getTotalLength() * 0.3), m = l.getScreenCTM();
        return { x: p.x * m.a + m.e + 4, y: p.y * m.d + m.f + 0.5 };          // 4 px beside it: the line is wide to the hand
      });
      const f = await page.locator('#f').boundingBox();
      await page.mouse.move(f.x + spot.x, f.y + spot.y); out.hover = await tip();
      await page.mouse.move(1, 1); out.left = await tip();
      await fr.evaluate(() => document.querySelector('.kgc-e[tabindex="0"]').focus()); out.focus = await tip();
      await page.keyboard.press('ArrowRight'); out.arrow = await tip();
      out.stops = await fr.evaluate(() => document.querySelectorAll('.kgc-e[tabindex="0"]').length);
      await page.keyboard.press('Escape'); out.escape = await tip();
      await fr.evaluate(() => document.activeElement.blur());
      await page.touchscreen.tap(f.x + spot.x, f.y + spot.y); out.tap = await tip();
      await fr.evaluate(() => { document.activeElement.blur(); document.querySelectorAll('.kgc-e, .kgc-n').forEach(g => g.classList.add('mine')); });
      await page.evaluate(() => { document.getElementById('f').style.width = '380px'; });
      await page.waitForTimeout(500);
      out.narrow = await fr.evaluate(read);
    }
    out.errors = errors; out.requests = requests; answers.push(out);
    await ctx.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify(answers));
})().catch(e => { process.stderr.write(String(e && e.stack || e)); process.exit(1); });
