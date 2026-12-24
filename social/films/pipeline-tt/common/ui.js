// 2026-12-01, round TT1 (Opus): helpers for the short tutorial films, on top of lib.js (DF2). Everything is drawn in our
// own style: simplified panels with real labels from the docs (krusgraph.com/start, start_guide.py), never a screenshot
// or a copy of Claude's or Microsoft's interface, and no logo but the Krusgraph mark and the Microsoft Fabric icon.
// FILM (film.js, written by make_timeline.py) holds the film's title, hook, glyph and colour.

const FM = window.FILM;
const MARK = s => `<svg width="${s}" height="${s}" viewBox="0 0 64 64" style="flex:none;display:block"><g stroke="#1B1B1F" stroke-width="2.4" opacity=".45" stroke-linecap="round"><line x1="28" y1="22" x2="20" y2="39"/><line x1="36" y1="22" x2="44" y2="39"/><line x1="24" y1="46" x2="40" y2="46"/></g><circle cx="32" cy="16" r="8" fill="#F2735C"/><circle cx="16" cy="46" r="8" fill="#9DB8A0"/><circle cx="48" cy="46" r="8" fill="#A99AD8"/></svg>`;
const FAB = s => `<img src="../../common/fabric.svg" width="${s}" height="${s}" style="flex:none;display:block">`;
const F0 = pick(28, 25, 17);                        // base font size of the panels

// a word's time, with alternatives (the speech-to-text may spell Cruisegraph several ways) and a fallback: a share of the line
function atw(k, words, frac = 0.5, end = false){
  for (const w of [].concat(words)) { try { return at(k, w, 0, end); } catch (e) {} }
  return VS[k] + frac*(VE[k] - VS[k]);
}

// the position of an element inside a panel root (offsets summed up to the root), unscaled CSS pixels
function relBox(root, e){ let x = 0, y = 0, n = e; while (n && n !== root){ x += n.offsetLeft; y += n.offsetTop; n = n.offsetParent; }
  return {x, y, w: e.offsetWidth, h: e.offsetHeight}; }

// rings: a coral rounded box that lands on a target inside a panel. list: [[selector, tOn, tOff], ...]
const RINGS = [];
function rings(o, list){
  const r = document.createElement('div');
  r.style.cssText = 'position:absolute;left:0;top:0;border:4.5px solid #F2735C;background:rgba(242,115,92,.08);pointer-events:none;opacity:0';
  o.d.appendChild(r);
  list.forEach(([, a]) => CUES.push([a, 'click']));
  RINGS.push({o, r, list});
}
function updRings(t){
  for (const R of RINGS){
    let best = null;
    for (const [sel, a, b] of R.list) if (t >= a - 0.05 && t < (b ?? 1e9) + 0.4) best = [sel, a, b];
    if (!best) { R.r.style.opacity = 0; continue; }
    const [sel, a, b] = best, e = R.o.d.querySelector(sel); if (!e) continue;
    const bx = relBox(R.o.d, e), g = 1 + 0.08*(1 - io((t - a)/0.6)), pad = 8*u;
    const w = (bx.w + 2*pad)*g, h = (bx.h + 2*pad)*g;
    R.r.style.left = (bx.x + bx.w/2 - w/2) + 'px'; R.r.style.top = (bx.y + bx.h/2 - h/2) + 'px';
    R.r.style.width = w + 'px'; R.r.style.height = h + 'px'; R.r.style.borderRadius = Math.min(h/2, 16*u) + 'px';
    R.r.style.opacity = Math.min(io((t - a)/0.3), 1 - io((t - (b ?? 1e9))/0.35)).toFixed(3);
  }
}

// typing: el's text grows letter by letter from t0 to t1, with a caret while typing (and a blink after, until tStop)
function typeText(e, text, t0, t1, t, tStop){
  const n = text.length, d = Math.max(0.3, t1 - t0);
  let c = 0; for (let i = 0; i < n; i++){ const r = Math.sin(i*12.9898)*43758.5453, v = r - Math.floor(r); if (t >= t0 + d*(i + 0.3*v)/n) c = i + 1; }
  const caret = t >= t0 - 0.4 && t < (tStop ?? t1 + 0.6) && ((t < t1 + 0.1) || ((t - t1) % 1.0) < 0.5);
  e.innerHTML = text.slice(0, c).replace(/ /g, '&nbsp;') + `<span style="display:inline-block;width:${2*u}px;height:1.05em;vertical-align:-0.15em;background:#1B1B1F;margin-left:1px;opacity:${caret ? 1 : 0}"></span>`;
}
function typeCues(text, t0, t1){ const n = text.length, d = Math.max(0.3, t1 - t0); for (let i = 0; i < n; i += 2) CUES.push([t0 + d*i/n, 'key']); }

// ---------- the step header at the top: the number in a coral circle and what the step does
function stepHead(n, label, a, b){
  const f = pick(30, 28, 22);
  return el(`<div style="display:flex;align-items:center;gap:${f*0.45}px;white-space:nowrap">
     <span style="flex:none;width:${f*1.55}px;height:${f*1.55}px;border-radius:50%;background:${n ? '#F2735C' : '#5F8A66'};color:#fff;display:flex;align-items:center;justify-content:center;font-family:Fredoka;font-weight:600;font-size:${f*0.9}px;border:${3*u}px solid #fff;box-shadow:0 6px 14px rgba(242,115,92,.28)">${n || '✓'}</span>
     <span class="h" style="font-size:${f}px">${label}</span></div>`, {at: [CX, CT + pick(46, 38, 26)], a, b, snd: null, dy: 6});
}

// ---------- a simple panel: white, rounded, soft shadow; the content is laid out inside (position:relative root)
const panel = (inner, w, opt = {}) => `<div class="pn" style="position:relative;width:${w}px;background:#fff;border:${2.5*u}px solid #E7E1DA;border-radius:${22*u}px;box-shadow:0 22px 50px rgba(27,27,31,.10),0 4px 12px rgba(27,27,31,.05);padding:${opt.pad ?? 26*u}px;display:flex;flex-direction:column;gap:${opt.gap ?? 14*u}px">${inner}</div>`;
const field = (label, cls, f) => `<div style="display:flex;flex-direction:column;gap:${f*0.3}px"><div style="font-size:${f*0.8}px;font-weight:800;color:#5B5660">${label}</div>
   <div style="border:${2*u}px solid #D9D2CA;border-radius:${f*0.45}px;padding:${f*0.45}px ${f*0.6}px;font-size:${f*0.92}px;font-weight:700;min-height:${f*2.2}px;white-space:nowrap;overflow:hidden"><span class="${cls}"></span></div></div>`;
const btn = (text, cls, f, primary) => `<span class="${cls}" style="display:inline-flex;align-items:center;justify-content:center;white-space:nowrap;border-radius:${f*0.5}px;padding:${f*0.4}px ${f*0.9}px;font-size:${f*0.85}px;font-weight:900;${primary ? 'background:#1B1B1F;color:#fff' : 'background:#fff;color:#1B1B1F;border:' + 2*u + 'px solid #D9D2CA'}">${text}</span>`;
const bar = (w, f, c = '#EFEBE6') => `<span style="display:block;height:${f*0.55}px;width:${w}px;border-radius:999px;background:${c}"></span>`;
// a message box like a chat app's, drawn plainly: + at the left, the text, a round send button
const inputBox = (f, w, cls) => `<div class="ib" style="display:flex;align-items:center;gap:${f*0.5}px;width:${w}px;background:#fff;border:${2.5*u}px solid #E2DBD3;border-radius:${f*1.1}px;padding:${f*0.55}px ${f*0.6}px;box-shadow:0 10px 26px rgba(27,27,31,.07)">
   <span class="plus" style="flex:none;width:${f*1.7}px;height:${f*1.7}px;border-radius:50%;border:${2*u}px solid #D9D2CA;display:flex;align-items:center;justify-content:center;font-size:${f*1.2}px;font-weight:700;color:#5B5660;line-height:1">+</span>
   <span class="${cls}" style="flex:1;font-size:${f}px;font-weight:700;white-space:nowrap;color:#1B1B1F;min-height:${f*1.3}px"></span>
   <span class="send" style="flex:none;width:${f*1.7}px;height:${f*1.7}px;border-radius:50%;background:#F2735C;display:flex;align-items:center;justify-content:center"><svg width="${f*0.9}" height="${f*0.9}" viewBox="0 0 20 20"><path d="M10 16 V4 M4.5 9.5 L10 4 L15.5 9.5" stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></span></div>`;

// ---------- the chat thread of the result: messages appear at their times and push the older ones up
// items: [{html, side: 'u' (the person, right), 'k' (Krusgraph's card), 'c' (Claude's plain text), t}]
const TW = pick(720, 700, 640);
function thread(items, a, b, opt = {}){
  const gap = pick(18, 16, 12), bottom = opt.bottom ?? CB - pick(12, 10, 6), top = opt.top ?? CT + pick(95, 80, 56);
  const objs = items.map(it => {
    const o = obj(`<div class="qo" style="width:${TW}px;display:flex;justify-content:${it.side === 'u' ? 'flex-end' : 'flex-start'}">${it.html}</div>`, TW, t => {
      const i = objs.indexOf(o); let y = bottom;
      // newest at the bottom; each later item that has arrived pushes this one up by its height
      for (let j = items.length - 1; j > i; j--) y -= (objs[j].h + gap)*io((t - items[j].t)/0.5);
      y -= o.h/2;
      const top_ = y - o.h/2, fadeTop = clamp((top_ - (top - 40*u))/(40*u));
      return {x: CX, y: y + (o.h + gap)*(1 - io((t - it.t)/0.5)), s: lerp(0.97, 1, io((t - it.t)/0.45)),
              o: io((t - it.t)/0.35)*fadeTop*(1 - io((t - b)/0.5))};
    });
    if (it.snd !== null) CUES.push([it.t, it.snd || 'pop']);
    if (it.upd) { const s = o.state; o.state = t => { it.upd(t, o); return s(t); }; }
    return o;
  });
  return objs;
}
const ububble = (text, f = F0, cls = '') => `<div class="${cls}" style="background:#EFEBE6;border-radius:${f*0.9}px ${f*0.9}px ${f*0.25}px ${f*0.9}px;padding:${f*0.5}px ${f*0.8}px;font-size:${f}px;font-weight:800;white-space:nowrap">${text}</div>`;
const ctext = (text, f = F0, w = TW*0.92) => `<div style="max-width:${w}px;font-size:${f*0.95}px;font-weight:700;color:#1B1B1F;line-height:1.35">${text}</div>`;
// Krusgraph's start card, in the house style: the mark, Start Krusgraph, the step, then rows
function kcard(step, rowsHtml, f = F0, opt = {}){
  return `<div style="width:${opt.w ?? TW}px;background:#fff;border:${3*u}px solid ${opt.border ?? '#E7E1DA'};border-radius:${f*0.8}px;box-shadow:0 14px 34px rgba(27,27,31,.08);padding:${f*0.6}px ${f*0.75}px;display:flex;flex-direction:column;gap:${f*0.45}px">
    <div style="display:flex;align-items:center;gap:${f*0.4}px;white-space:nowrap">${MARK(f*1.5)}<span class="h" style="font-size:${f*1.02}px">Start Krusgraph</span>
      <span style="margin-left:auto;font-size:${f*0.78}px;font-weight:900;color:#5B5660;background:#F4F0EB;border-radius:999px;padding:${f*0.15}px ${f*0.6}px">${step}</span></div>
    ${rowsHtml}</div>`;
}
const krow = (inner, f = F0, cls = '', bg = '#FAF7F3') => `<div class="${cls}" style="display:flex;align-items:center;gap:${f*0.45}px;background:${bg};border-radius:${f*0.45}px;padding:${f*0.32}px ${f*0.55}px;font-size:${f*0.86}px;font-weight:800;color:#1B1B1F;white-space:nowrap">${inner}</div>`;
const pillc = (text, cn, f = F0, cls = '') => `<span class="${cls}" style="display:inline-flex;align-items:center;gap:${f*0.3}px;white-space:nowrap;background:${TINT[cn]};color:${DARK[cn]};border:${2*u}px solid ${COL[cn]};border-radius:999px;padding:${f*0.12}px ${f*0.6}px;font-size:${f*0.8}px;font-weight:900">${text}</span>`;
const mono = (text, f = F0) => `<span class="mono" style="font-size:${f*0.8}px;font-weight:700">${text}</span>`;
// a created item, as a calm tile with a green tick (the connect film's result tiles)
const ITEMICON = {model: 'box', report: 'chart', api: 'api', onto: 'onto', agent: 'agent', pipeline: 'flow'};
const created = (name, type, ic, cn, f = F0, cls = '') => `<div class="${cls}" style="display:flex;align-items:center;gap:${f*0.6}px;width:${TW}px;background:#fff;border:${2.5*u}px solid #E7E1DA;border-radius:${f*0.8}px;padding:${f*0.5}px ${f*0.7}px;box-shadow:0 14px 30px rgba(27,27,31,.07)">
   <span style="flex:none;width:${f*2}px;height:${f*2}px;border-radius:${f*0.55}px;background:${TINT[cn]};display:flex;align-items:center;justify-content:center">${ICON(ITEMICON[ic], DARK[cn], f*1.35)}</span>
   <span style="flex:1;white-space:nowrap;font-size:${f}px"><span class="mono" style="font-weight:700">${name}</span><span style="color:#5B5660;font-weight:800"> · ${type}</span></span>${TICK(f*1.35, '#4F9160')}</div>`;
const inFabric = (f = F0) => `<div style="display:flex;align-items:center;gap:${f*0.4}px;font-weight:800;color:#4A4A55;font-size:${f*0.95}px;white-space:nowrap">Created in Microsoft Fabric ${FAB(f*1.3)}</div>`;

// ---------- the hook: the outcome icon, the question, "Here's how."
function hook(){
  const s = pick(200, 180, 120), b = OUT('h'), hw = TL.words.h, how = (() => { for (let i = hw.length - 1; i >= 0; i--) if (hw[i][0] === 'heres') return hw[i][1]; return VE.h - 0.8; })();
  el(`<div style="display:flex;flex-direction:column;align-items:center;gap:${s*0.14}px">
     <div style="width:${s}px;height:${s}px;border-radius:${s*0.26}px;background:${TINT[FM.col]};border:${4*u}px solid ${COL[FM.col]};display:flex;align-items:center;justify-content:center;box-shadow:0 18px 40px rgba(27,27,31,.10)">${ICON(FM.glyph, DARK[FM.col], s*0.62)}</div></div>`,
    {at: t => [CX, pick(330, 250, 150) + 4*u*Math.sin(2*Math.PI*t/3.4)], a: 0.05, b, sc: t => lerp(0.75, 1, back((t - 0.05)/0.8))});
  const hf = pick(62, 56, 46);
  el(`<div class="h" style="text-align:center;font-size:${hf}px;line-height:1.1;letter-spacing:-1px;white-space:nowrap">${FM.hook[0]}<br>${FM.hook[1]}</div>`, {at: [CX, pick(600, 480, 300)], a: 0.25, b, snd: null});
  el(`<div class="h" style="text-align:center;font-size:${hf*0.9}px;color:#F2735C;white-space:nowrap">Here's how.</div>`, {at: [CX, pick(790, 640, 410)], a: how - 0.15, b, snd: 'click'});
}

// ---------- pieces every result uses
// the person's first message, and Krusgraph's step 1 card: the workspace, the lakehouse (ringed when picked), the schema
const startMsg = t => ({html: ububble('Start Krusgraph'), side: 'u', t, snd: null});
const dataCard = (t, f = F0) => ({t, side: 'k', html: kcard('Step 1 of 5 · Your data',
  krow(`<span style="width:${f*5.2}px;color:#5B5660">Workspace</span>${pillc('demo', 'grey', f)}`, f) +
  krow(`<span style="width:${f*5.2}px;color:#5B5660">Lakehouse</span><span class="lk">${pillc('demo_lh', 'sage', f)}</span>${pillc('sales_lh', 'grey', f)}`, f) +
  krow(`<span style="width:${f*5.2}px;color:#5B5660">Schema</span>${pillc('shop · 7 tables', 'grey', f)}`, f), f)});
// a row of counted tiles
const tiles = (list, f = F0) => `<div style="display:flex;gap:${f*0.4}px">${list.map(([n, l, cn]) => `<div style="flex:1;background:${TINT[cn || 'sage']};border-radius:${f*0.5}px;padding:${f*0.35}px ${f*0.3}px;text-align:center;white-space:nowrap"><div class="h" style="font-size:${f*1.3}px;color:${DARK[cn || 'sage']}">${n}</div><div style="font-size:${f*0.68}px;font-weight:800;color:#5B5660">${l}</div></div>`).join('')}</div>`;
const nothingYet = (text = 'Dry run · nothing is created yet', f = F0) => `<div style="display:flex;align-items:center;gap:${f*0.4}px;font-size:${f*0.82}px;font-weight:900;color:${DARK.mus};white-space:nowrap">${ICON('dry', DARK.mus, f*1.2)}${text}</div>`;
// the ring on a thread item: rings(objs[i], [...])

// ---------- the build pattern of films 3-6: start, pick, check, ask, dry run, Claude's question, yes, created
const checkCard = (t, f = F0) => ({t, side: 'k', html: kcard('Step 2 of 5 · Check', tiles([['232', 'rows counted'], ['6 of 6', 'keys unique'], ['6 of 6', 'links hold'], ['0', 'orphans']], f), f)});
const dryCard = (t, rowsHtml, f = F0) => ({t, side: 'k', html: kcard('Dry run', rowsHtml + nothingYet(undefined, f), f, {border: '#E3A93B'})});
const itemRow = (name, type, ic, cn, f = F0) => krow(`<span style="flex:none;width:${f*1.6}px;height:${f*1.6}px;border-radius:${f*0.4}px;background:${TINT[cn]};display:flex;align-items:center;justify-content:center">${ICON(ITEMICON[ic], DARK[cn], f*1.1)}</span>${mono(name, f*1.05)}<span style="color:#5B5660">· ${type}</span>`, f);
const askYes = (names, t) => ({t, side: 'c', html: ctext(`Create ${names} in <b>demo</b>? Say yes to create exactly these.`), snd: null});
const yesMsg = t => ({t, side: 'u', html: ububble('Yes')});
const createdItem = (t, name, type, ic, cn, withFabric = true) => ({t, side: 'k', html: `<div style="display:flex;flex-direction:column;gap:${F0*0.4}px;align-items:center">${created(name, type, ic, cn)}${withFabric ? inFabric() : ''}</div>`});
