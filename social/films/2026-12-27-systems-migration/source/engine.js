// 2026-12-27, round FILMSYS1. The drawing engine of the three films in social/films/2026-12-27-systems-migration/.
// After the house style of the December films (one calm surface #FBF8F5, white cards, sage for the solution, coral only
// in the one problem scene, Fredoka and Nunito, the site's own mascots from static/mascots.js, unchanged).
// Every frame is a pure function of the time t (seconds). render.js builds the page; films.js calls KG.run(spec).
// One spec draws both formats: FMT is 'wide' (1920x1080, YouTube and the website) or 'tall' (1080x1920, Shorts).
//   spec = { scenes: [{ d, h, sub?, coral?, intro?, end?, el: [...], cap?, m?: {kind, pose, say?, at?} }] }
// No vendor logos and no Microsoft icons: static/fabric-icons/README.md keeps those out of films; names are text.
(function () {
  'use strict';
  const WIDE = FMT === 'wide', W = WIDE ? 1920 : 1080, H = WIDE ? 1080 : 1920, FPS = 25, XF = .45;
  const C = { bg: '#FBF8F5', card: '#FFFFFF', ink: '#1F2A24', muted: '#5C6660', line: '#E4DED7', sage: '#3F6A46', sageD: '#6F9775',
    sageSoft: '#E6EFE6', coral: '#B23A24', coralD: '#E2604A', coralSoft: '#FCE3DC', grey: '#A39C97', ph: '#F3EEE9',
    shadow: '0 14px 40px rgba(120,90,60,.10)' };
  const HEAD = "'Fredoka',sans-serif", BODY = "'Nunito',sans-serif", MONO = "'DejaVu Sans Mono',ui-monospace,Menlo,Consolas,monospace";
  // sizes per format: headline, body, small (never under 35 px wide, 44 px tall), mono
  const S = WIDE ? { h: 76, sub: 50, b: 48, s: 40, m: 40, cap: 42, num: 170, mas: 210, gap: 36 }
                 : { h: 92, sub: 60, b: 50, s: 44, m: 44, cap: 46, num: 150, mas: 230, gap: 30 };
  const TOP = WIDE ? 230 : 220, BOT = WIDE ? 920 : 1500;   // the content band; tall: TikTok and Shorts keep the rest
  const cl = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lin = (t, a, b) => cl((t - a) / (b - a));
  const eo = x => 1 - Math.pow(1 - x, 3), back = x => { const c = 1.70158, c3 = c + 1; return 1 + c3 * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const pop = (lt, a, d = .4) => { const p = lin(lt, a, a + d); return { o: cl(p * 2.5), s: .9 + .1 * back(p) }; };
  const box = (p, inner, extra = '') => `<div style="opacity:${p.o.toFixed(3)};transform:scale(${p.s.toFixed(4)});${extra}">${inner}</div>`;
  const T = (s, o = {}) => `<div data-t="1" style="font:${o.wt || 800} ${o.size || S.b}px ${o.fam || BODY};color:${o.col || C.ink};line-height:${o.lh || 1.28};` +
    `text-align:${o.align || 'left'};letter-spacing:${o.fam === HEAD ? '-.5px' : '0'};${o.nowrap ? 'white-space:nowrap;' : ''}${o.style || ''}">${o.raw ? s : esc(s)}</div>`;
  let CORAL = false;   // set per scene: coral marks are drawn only in the scene marked coral
  const mark = (kind, r) => {
    if (kind === 'cross' && CORAL) return `<svg width="${2 * r}" height="${2 * r}" viewBox="-1 -1 2 2" style="flex:none"><circle r="1" fill="${C.coral}"/><path d="M-.34 -.34 L.34 .34 M.34 -.34 L-.34 .34" stroke="#fff" stroke-width=".2" stroke-linecap="round"/></svg>`;
    if (kind === 'tick') return `<svg width="${2 * r}" height="${2 * r}" viewBox="-1 -1 2 2" style="flex:none"><circle r="1" fill="${C.sage}"/><path d="M-.42 .02 L-.1 .34 L.45 -.3" fill="none" stroke="#fff" stroke-width=".2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    if (kind === 'cross') return `<svg width="${2 * r}" height="${2 * r}" viewBox="-1 -1 2 2" style="flex:none"><circle r=".92" fill="#fff" stroke="${C.ink}" stroke-width=".1"/><path d="M-.32 -.32 L.32 .32 M.32 -.32 L-.32 .32" stroke="${C.ink}" stroke-width=".16" stroke-linecap="round"/></svg>`;
    if (kind === 'dot') return `<svg width="${2 * r}" height="${2 * r}" viewBox="-1 -1 2 2" style="flex:none"><circle r=".42" fill="${C.muted}"/></svg>`;
    if (kind === 'switch') return `<svg width="${2 * r}" height="${2 * r}" viewBox="-1 -1 2 2" style="flex:none"><rect x="-.95" y="-.5" width="1.9" height="1" rx=".5" fill="#fff" stroke="${C.muted}" stroke-width=".1"/><circle cx="-.45" r=".33" fill="${C.muted}"/></svg>`;
    return '';
  };
  const edge = tone => tone === 'coral' && CORAL ? C.coralD : tone === 'sage' ? C.sageD : tone === 'ink' ? C.ink : C.line;
  const card = (inner, o = {}) => `<div style="${o.w ? `width:${o.w}px;` : ''}box-sizing:border-box;border-radius:${o.r || 26}px;background:${C.card};` +
    `border:2px solid ${C.line};${o.tone ? `border-left:12px solid ${edge(o.tone)};` : ''}box-shadow:${C.shadow};padding:${o.pad || (WIDE ? '26px 34px' : '28px 36px')};${o.style || ''}">${inner}</div>`;
  const arrowR = (p, col = C.sage) => `<svg width="70" height="40" style="flex:none;opacity:${p > .02 ? 1 : 0}"><path d="M6 20 H${(6 + 50 * p).toFixed(1)}" stroke="${col}" stroke-width="6" stroke-linecap="round"/>` +
    (p > .95 ? `<path d="M44 8 L60 20 L44 32" fill="none" stroke="${col}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>` : '') + `</svg>`;
  const arrowD = (p, col = C.sage, h = 64) => `<svg width="40" height="${h}" style="flex:none;opacity:${p > .02 ? 1 : 0}"><path d="M20 4 V${(4 + (h - 22) * p).toFixed(1)}" stroke="${col}" stroke-width="6" stroke-linecap="round"/>` +
    (p > .95 ? `<path d="M8 ${h - 26} L20 ${h - 10} L32 ${h - 26}" fill="none" stroke="${col}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>` : '') + `</svg>`;

  // ---------- elements; each gets lt (seconds since the scene's content began, minus its own `at`)
  const EL = {
    // stages joined by arrows: steps [{t, s?, tone?, w?}] (a row when wide, a column when tall); every: seconds between
    flow(e, lt) {
      const row = WIDE && !e.column, ev = e.every || .45, parts = [];
      e.steps.forEach((st, i) => {
        if (i) parts.push(row ? arrowR(eo(lin(lt, i * ev - .2, i * ev + .1))) : arrowD(eo(lin(lt, i * ev - .2, i * ev + .1))));
        const p = pop(lt, i * ev, .4), lines = [].concat(st.t);
        parts.push(box(p, card(lines.map(l => T(l, { size: st.size || S.b, align: 'center' })).join('') +
          (st.s ? [].concat(st.s).map(l => T(l, { size: S.s, wt: 700, col: C.muted, align: 'center', style: 'margin-top:6px' })).join('') : ''),
          { w: st.w || (row ? e.w || 440 : e.w || 860), tone: st.tone, pad: row ? '24px 22px' : '24px 34px' })));
      });
      return `<div style="display:flex;flex-direction:${row ? 'row' : 'column'};align-items:center;gap:${row ? 10 : 6}px">${parts.join('')}</div>`;
    },
    // a fan-in: sources (left or top), a middle stage, a result: srcs [{t,s?}], mid {t,s?}, out {t,s?}
    fan(e, lt) {
      const col = (items, a, w) => `<div style="display:flex;flex-direction:column;gap:${WIDE ? 18 : 16}px">` + items.map((it, i) => box(pop(lt, a + i * .25),
        card(T(it.t, { size: it.size || S.b, align: 'center' }) + (it.s ? T(it.s, { size: S.s, wt: 700, col: C.muted, align: 'center', style: 'margin-top:4px' }) : ''), { w, tone: it.tone, pad: '18px 22px' }))).join('') + `</div>`;
      const n = e.srcs.length, a1 = n * .25 + .2, a2 = a1 + .7;
      const one = (it, a, w) => box(pop(lt, a), card([].concat(it.t).map(l => T(l, { size: it.size || S.b, align: 'center' })).join('') + (it.s ? [].concat(it.s).map(l => T(l, { size: S.s, wt: 700, col: C.muted, align: 'center', style: 'margin-top:6px' })).join('') : ''), { w, tone: it.tone, pad: '24px 24px' }));
      if (WIDE) return `<div style="display:flex;align-items:center;gap:12px">${col(e.srcs, 0, e.sw || 460)}${arrowR(eo(lin(lt, a1 - .3, a1)))}${one(e.mid, a1, e.mw || 540)}${arrowR(eo(lin(lt, a2 - .3, a2)))}${one(e.out, a2, e.ow || 420)}</div>`;
      return `<div style="display:flex;flex-direction:column;align-items:center;gap:6px"><div style="display:flex;flex-wrap:wrap;gap:16px;justify-content:center;width:940px">` +
        e.srcs.map((it, i) => box(pop(lt, i * .25), card(T(it.short || it.t, { size: S.s + 2, align: 'center' }), { w: 455, pad: '18px 14px', tone: it.tone }))).join('') + `</div>` +
        arrowD(eo(lin(lt, a1 - .3, a1))) + one(e.mid, a1, 860) + arrowD(eo(lin(lt, a2 - .3, a2))) + one(e.out, a2, 860) + `</div>`;
    },
    // white cards: items [{t, s?, icon, tone?, mono?}]; row: side by side when wide
    cards(e, lt) {
      const row = WIDE && e.row;
      return `<div style="display:flex;flex-direction:${row ? 'row' : 'column'};gap:${e.gap || (WIDE ? 24 : 26)}px;align-items:${row ? 'stretch' : 'center'}">` + e.items.map((it, i) => {
        const p = pop(lt, i * (e.every || .35), .4), r = WIDE ? 26 : 32;
        return box(p, card(`<div style="display:flex;align-items:center;gap:${WIDE ? 26 : 30}px">${mark(it.icon, r)}<div style="min-width:0">` +
          T(it.t, { size: it.size || S.b, fam: it.mono ? MONO : BODY, wt: it.mono ? 700 : 800 }) +
          (it.s ? [].concat(it.s).map(l => T(l, { size: S.s, wt: 700, col: C.muted, style: 'margin-top:4px' })).join('') : '') + `</div></div>`,
          { w: e.w || (row ? 680 : (WIDE ? 1240 : 900)), tone: it.tone, style: row ? 'height:100%' : '' }));
      }).join('') + `</div>`;
    },
    // names as chips: names [string | {t, tag?}]
    chips(e, lt) {
      return `<div style="width:${e.w || (WIDE ? 1500 : 940)}px;display:flex;flex-wrap:wrap;gap:${WIDE ? 22 : 20}px;justify-content:center">` + e.names.map((n, i) => {
        const it = typeof n === 'string' ? { t: n } : n, p = pop(lt, i * (e.every || .18), .35);
        return box(p, `<div style="padding:${WIDE ? '18px 30px' : '18px 28px'};border-radius:24px;background:${C.card};border:2px solid ${it.tone === 'sage' ? C.sageD : C.line};box-shadow:${C.shadow};display:flex;align-items:baseline;gap:14px">` +
          T(it.t, { size: e.size || S.b, fam: e.mono ? MONO : BODY, wt: e.mono ? 700 : 800, nowrap: true }) + (it.tag ? T(it.tag, { size: S.s, wt: 700, col: C.muted, nowrap: true }) : '') + `</div>`);
      }).join('') + `</div>`;
    },
    // big numbers: items [{n, l}]
    tiles(e, lt) {
      return `<div style="display:flex;gap:${WIDE ? 40 : 26}px;justify-content:center;flex-direction:${WIDE || e.row ? 'row' : 'column'};align-items:center">` + e.items.map((it, i) => {
        const p = pop(lt, i * .3, .45);
        return box(p, card(T(it.n, { fam: HEAD, wt: 600, size: it.size || S.num, lh: 1.05, align: 'center', col: it.coral && CORAL ? C.coral : C.ink }) +
          [].concat(it.l).map(l => T(l, { size: S.s + 4, col: C.muted, wt: 800, lh: 1.25, align: 'center', style: 'margin-top:20px' })).join(''),
          { w: e.w || (WIDE ? 640 : 860), pad: '36px 28px 32px', tone: it.tone }));
      }).join('') + `</div>`;
    },
    // lines of code on a card: lines [string | {s, c (comment), hl ('sage'|'coral')}], file?
    code(e, lt) {
      const p = pop(lt, 0, .45), show = e.every ? cl((lt - .3) / e.every + 1, 0, e.lines.length) : e.lines.length;
      const rows = e.lines.map((l, i) => {
        const r = typeof l === 'string' ? { s: l } : l, o = cl(show - i);
        const bar = r.hl ? `border-left:6px solid ${r.hl === 'coral' && CORAL ? C.coral : C.sageD};padding-left:16px;margin-left:-22px;` : '';
        return `<div style="opacity:${o.toFixed(3)};${bar}">` + T(r.s, { size: e.size || S.m, fam: MONO, wt: r.c ? 500 : 700, col: r.c ? C.muted : C.ink, lh: 1.5, style: 'white-space:pre' }) + `</div>`;
      }).join('');
      return box(p, card((e.file ? T(e.file, { size: S.s, fam: MONO, wt: 600, col: C.muted, style: `padding-bottom:12px;margin-bottom:14px;border-bottom:2px solid ${C.line}` }) : '') + rows,
        { w: e.w || (WIDE ? 1300 : 940), pad: WIDE ? '30px 44px' : '30px 38px', r: 16 }));
    },
    // two records joined by a rule: a {sys, lines}, b {sys, lines}, link {t, s?, icon}
    pair(e, lt) {
      const rec = (r, a, w) => box(pop(lt, a), card(T(r.sys, { size: S.s, wt: 800, col: C.muted, style: 'margin-bottom:8px' }) +
        r.lines.map(l => T(l, { size: S.b, fam: r.mono === false ? BODY : MONO, wt: 700, lh: 1.35, nowrap: true })).join(''), { w, pad: '24px 30px' }));
      const lk = e.link, lp = eo(lin(lt, .9, 1.3));
      const link = `<div style="opacity:${lp.toFixed(3)};display:flex;flex-direction:column;align-items:center;gap:10px;${WIDE ? 'width:500px' : 'width:900px'}">` +
        `<div style="display:flex;align-items:center;gap:16px">${mark(lk.icon, WIDE ? 26 : 30)}${T(lk.t, { size: S.b, align: 'center' })}</div>` +
        (lk.s ? [].concat(lk.s).map(l => T(l, { size: S.s, wt: 700, col: C.muted, align: 'center' })).join('') : '') + `</div>`;
      if (WIDE) return `<div style="display:flex;align-items:center;gap:18px">${rec(e.a, 0, e.w || 560)}${link}${rec(e.b, .3, e.w || 560)}</div>`;
      return `<div style="display:flex;flex-direction:column;align-items:center;gap:24px">${rec(e.a, 0, 860)}${link}${rec(e.b, .3, 860)}</div>`;
    },
    // a table: cols [..], rows [[..]], widths [px] (wide only; tall films use cards)
    table(e, lt) {
      const hd = `<div style="display:flex;gap:24px;padding:0 28px 14px;border-bottom:2px solid ${C.line}">` + e.cols.map((c, j) => `<div style="width:${e.widths[j]}px">${T(c, { size: S.s, wt: 800, col: C.muted })}</div>`).join('') + `</div>`;
      const rows = e.rows.map((r, i) => { const o = eo(lin(lt, .2 + i * (e.every || .35), .5 + i * (e.every || .35)));
        return `<div style="opacity:${o.toFixed(3)};display:flex;gap:24px;padding:16px 28px;border-bottom:${i < e.rows.length - 1 ? `2px solid ${C.line}` : '0'}">` +
          r.map((c, j) => `<div style="width:${e.widths[j]}px">${[].concat(c).map((l, k) => T(l, { size: j ? S.s : S.b, wt: j ? 700 : 800, col: j && k ? C.muted : C.ink, lh: 1.25 })).join('')}</div>`).join('') + `</div>`; }).join('');
      return box(pop(lt, 0), card(hd + rows, { pad: '24px 10px 10px', r: 18 }));
    },
    // a typed request and a send button: text
    chat(e, lt) {
      const p = pop(lt, 0, .4), n = Math.floor(cl((lt - .4) / .06, 0, e.text.length)), done = lt > .4 + e.text.length * .06 + .25, bs = WIDE ? 84 : 96;
      return box(p, card(`<div style="display:flex;align-items:center;gap:26px"><div style="flex:1;min-width:0">` +
        T(n ? e.text.slice(0, n) : '…', { size: S.b + 6, wt: 700, col: n ? C.ink : '#9a8f88' }) + `</div>` +
        `<div style="width:${bs}px;height:${bs}px;flex:none;border-radius:50%;background:${done ? C.ink : '#CFC6BE'};display:flex;align-items:center;justify-content:center">` +
        `<svg width="44" height="44" viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></div></div>`,
        { w: e.w || (WIDE ? 1000 : 900), pad: '24px 26px 24px 40px' }));
    },
    // a muted line or lines
    note(e, lt) {
      const o = eo(lin(lt, 0, .35));
      return `<div style="opacity:${o.toFixed(3)};max-width:${WIDE ? 1500 : 940}px">` + [].concat(e.text).map(s => T(s, { size: e.size || S.s + 2, wt: 700, col: e.ink ? C.ink : C.muted, align: 'center', lh: 1.34 })).join('') + `</div>`;
    },
  };

  window.KG = { C, S, W, H, WIDE, EL };
  window.KG.run = function (spec) {
    const SC = []; let t0 = 0;
    spec.scenes.forEach((s, i) => { SC.push(Object.assign({ i, a: t0, b: t0 + s.d }, s)); t0 += s.d; });
    const DUR = +t0.toFixed(2);
    const stage = document.getElementById('stage');
    stage.style.width = W + 'px'; stage.style.height = H + 'px';
    stage.innerHTML = `<div id="fg" style="position:absolute;inset:0"></div><div id="actors" style="position:absolute;inset:0"></div>`;
    const fg = document.getElementById('fg'), actors = document.getElementById('actors');
    const figs = SC.map(s => { if (!s.m) return null; const e = document.createElement('div'); e.className = 'actor'; const z = s.m.size || S.mas;
      e.style.width = e.style.height = z + 'px'; e.innerHTML = Mascots.svg(s.m.kind || 'onto', { pose: s.m.pose || 'rest', label: '', gaze: false }); actors.appendChild(e); return e; });
    const vis = (t, a, b) => (a === 0 ? 1 : eo(lin(t, a - XF / 2, a + XF / 2))) * (b >= DUR ? 1 : 1 - lin(t, b - XF / 2, b + XF / 2));
    const brand = WIDE ? `<div style="position:absolute;left:112px;top:40px;display:flex;align-items:center;gap:16px"><img src="${FAVICON}" width="58" height="58" style="border-radius:14px">` +
      T('Krusgraph', { fam: HEAD, wt: 600, size: 40 }) + `</div>` : '';
    function intro(s, lt) {
      const a = eo(lin(lt, .1, .6)), b = eo(lin(lt, .7, 1.2)), c = eo(lin(lt, 1.3, 1.8));
      const inner = `<div style="opacity:${a.toFixed(3)};transform:translateY(${(24 * (1 - a)).toFixed(1)}px);max-width:${WIDE ? 1500 : 940}px">` + T(s.h, { fam: HEAD, wt: 600, size: s.size || (WIDE ? 104 : 116), lh: 1.04, align: 'center', style: 'text-wrap:balance' }) + `</div>` +
        (s.sub ? `<div style="opacity:${b.toFixed(3)};max-width:${WIDE ? 1400 : 920}px">` + T(s.sub, { fam: HEAD, wt: 600, size: WIDE ? 60 : 72, lh: 1.1, align: 'center', col: s.coral ? C.coral : C.sage, style: 'text-wrap:balance' }) + `</div>` : '') +
        (s.note ? `<div style="opacity:${c.toFixed(3)};max-width:${WIDE ? 1400 : 920}px">` + T(s.note, { size: S.s + 4, wt: 700, align: 'center', col: C.muted, style: 'text-wrap:balance' }) + `</div>` : '');
      return `<div style="position:absolute;left:0;width:${W}px;top:${WIDE ? 150 : TOP}px;height:${WIDE ? 720 : BOT - TOP}px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${WIDE ? 34 : 50}px">${inner}</div>`;
    }
    function scene(s, lt) {
      const a = eo(lin(lt, 0, .35));
      const head = `<div style="opacity:${a.toFixed(3)};transform:translateY(${(20 * (1 - a)).toFixed(1)}px);${WIDE ? 'position:absolute;left:120px;top:128px;width:1680px' : 'width:960px'}">` +
        T(s.h, { fam: HEAD, wt: 600, size: s.hsize || S.h, lh: 1.04, align: WIDE ? 'left' : 'center', col: C.ink, style: 'text-wrap:balance' }) + `</div>`;
      const els = `<div style="display:flex;flex-direction:column;align-items:center;gap:${s.gap || S.gap}px">` + s.el.map(e => EL[e.type](e, lt - .35 - (e.at || 0))).join('') + `</div>`;
      const ca = s.cap ? eo(lin(lt, .5, .85)) : 0;
      const cap = s.cap ? `<div style="opacity:${ca.toFixed(3)};${WIDE ? `position:absolute;left:160px;right:160px;top:${[].concat(s.cap).length > 1 ? 916 : 952}px` : 'width:940px'}">` + [].concat(s.cap).map(l => T(l, { size: S.cap, wt: 700, col: C.muted, align: 'center', lh: 1.3 })).join('') + `</div>` : '';
      if (WIDE) return head + `<div style="position:absolute;left:0;width:${W}px;top:${TOP + (s.shift || 0)}px;height:${BOT - TOP}px;display:flex;flex-direction:column;align-items:center;justify-content:center">${els}</div>` + cap;
      return `<div style="position:absolute;left:0;width:${W}px;top:${TOP}px;height:${BOT - TOP}px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${s.hgap || 56}px;transform:translateY(${s.shift || 0}px)">${head}${els}${cap}</div>`;
    }
    function end(s, lt) {
      const p1 = pop(lt, .1, .5), o2 = eo(lin(lt, .4, .8)), o3 = eo(lin(lt, .8, 1.2)), o4 = eo(lin(lt, 1.2, 1.6));
      const inner = box(p1, `<img src="${FAVICON}" width="${WIDE ? 150 : 190}" height="${WIDE ? 150 : 190}" style="border-radius:36px;display:block;box-shadow:${C.shadow}">`) +
        `<div style="opacity:${o2.toFixed(3)}">` + T('Krusgraph', { fam: HEAD, wt: 600, size: WIDE ? 96 : 116, lh: 1, align: 'center' }) + `<div style="height:18px"></div>` +
        T(s.h, { fam: HEAD, wt: 600, size: WIDE ? 56 : 70, lh: 1.1, align: 'center', col: C.sage, style: `max-width:${WIDE ? 1400 : 940}px;text-wrap:balance` }) + `</div>` +
        `<div style="opacity:${o3.toFixed(3)}">` + T('krusgraph.com', { fam: HEAD, wt: 600, size: WIDE ? 64 : 80, align: 'center' }) + `</div>` +
        `<div style="opacity:${o4.toFixed(3)};display:flex;flex-direction:column;gap:6px;max-width:${WIDE ? 1500 : 960}px">` +
        (s.fine || []).map(f => T(f.t || f, { size: S.s, wt: f.ink ? 800 : 700, col: f.ink ? C.ink : C.muted, align: 'center' })).join('') + `</div>`;
      return `<div style="position:absolute;left:0;width:${W}px;top:${WIDE ? 60 : TOP}px;height:${WIDE ? 960 : BOT - TOP}px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:${WIDE ? 30 : 44}px">${inner}</div>`;
    }
    function seek(t) {
      let out = `<div style="position:absolute;inset:0;background:${C.bg}"></div>`;
      for (const s of SC) {
        if (t < s.a - XF || t > s.b + XF) continue; const o = vis(t, s.a, s.b); if (o < .004) continue;
        CORAL = !!s.coral; const lt = t - s.a;
        const body = s.intro ? intro(s, lt) : s.end ? end(s, lt) : scene(s, lt);
        out += `<div class="scene" data-scene="${s.i}" style="position:absolute;inset:0;opacity:${o.toFixed(3)}">${body}</div>`;
      }
      fg.innerHTML = out + (WIDE && !SC.some(s => s.end && t >= s.a - XF / 2) ? brand : '');
      SC.forEach(s => {
        const e = figs[s.i]; if (!e) return; const m = s.m, lt = t - s.a, a0 = m.at ?? .8, p = lin(lt, a0, a0 + .3);
        const o = cl(p * 3) * (1 - lin(t, s.b - XF / 2, s.b));
        if (t < s.a + a0 || t > s.b || o < .004) { e.style.display = 'none'; return; }
        const z = m.size || S.mas, left = m.side ? m.side === 'l' : !WIDE;
        const x = m.x ?? (WIDE ? (left ? 120 : W - 120 - z) : (left ? 50 : W - 50 - z)), y0 = m.y ?? (WIDE ? 920 - z : 1270);
        const bob = 3 * Math.sin(Math.max(0, lt - a0 - .3) * 2.4), y = y0 - 40 * (1 - eo(p)) + bob, k = .75 + .25 * back(p);
        e.style.display = ''; e.style.opacity = o.toFixed(3);
        e.style.transform = `translate(${x}px, ${y.toFixed(2)}px) scale(${((left ? 1 : -1) * k).toFixed(4)}, ${k.toFixed(4)})`;
      });
    }
    // layout check: text outside the frame's margins or the tall format's safe band, overlaps, small text, overflow,
    // a mascot over text or a card
    const opac = el => { let o = 1, n = el; while (n && n !== document.body) { const v = n.style && n.style.opacity; if (v !== '' && v !== undefined) o *= +v; n = n.parentElement; } return o; };
    function audit(t) {
      seek(t);
      const out = [], els = [...fg.querySelectorAll('[data-t]')].map(e => ({ e, o: opac(e), r: (() => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); })(), s: e.textContent.trim(), fs: parseFloat(getComputedStyle(e).fontSize) })).filter(x => x.o > .6 && x.s);
      const minSize = WIDE ? 35 : 44, mx = WIDE ? 100 : 40;
      for (const x of els) {
        const r = x.r;
        if (r.left < mx - 2 || r.right > W - mx + 2) out.push(`edge: "${x.s.slice(0, 50)}" ${r.left.toFixed(0)}..${r.right.toFixed(0)}`);
        if (!WIDE && (r.top < TOP - 2 || r.bottom > BOT + 2)) out.push(`zone: "${x.s.slice(0, 50)}" ${r.top.toFixed(0)}..${r.bottom.toFixed(0)}`);
        if (WIDE && r.bottom > H - 30) out.push(`bottom: "${x.s.slice(0, 50)}" ${r.bottom.toFixed(0)}`);
        if (!WIDE && r.bottom > 1100 && r.right > 940) out.push(`right rail: "${x.s.slice(0, 50)}"`);
        if (x.fs < minSize) out.push(`small: "${x.s.slice(0, 50)}" ${x.fs}px`);
        if (x.e.scrollWidth > x.e.clientWidth + 2 && x.e.clientWidth > 0) out.push(`overflow: "${x.s.slice(0, 50)}"`);
      }
      for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
        const a = els[i], b = els[j]; if (a.e.contains(b.e) || b.e.contains(a.e)) continue;
        const ix = Math.min(a.r.right, b.r.right) - Math.max(a.r.left, b.r.left), iy = Math.min(a.r.bottom, b.r.bottom) - Math.max(a.r.top, b.r.top);
        if (ix > 4 && iy > 6) out.push(`overlap: "${a.s.slice(0, 40)}" / "${b.s.slice(0, 40)}"`);
      }
      const cards = [...fg.querySelectorAll('div')].filter(d => d.style.borderRadius && d.style.background && opac(d) > .6).map(d => d.getBoundingClientRect());
      figs.forEach(f => {
        if (!f || f.style.display === 'none' || +f.style.opacity < .6) return; const m = f.getBoundingClientRect(), mr = { left: m.left + m.width * .12, right: m.right - m.width * .12, top: m.top + m.height * .2, bottom: m.bottom };
        for (const x of els) { const ix = Math.min(x.r.right, mr.right) - Math.max(x.r.left, mr.left), iy = Math.min(x.r.bottom, mr.bottom) - Math.max(x.r.top, mr.top); if (ix > 4 && iy > 4) out.push(`mascot over: "${x.s.slice(0, 40)}"`); }
        for (const r of cards) { const ix = Math.min(r.right, mr.right) - Math.max(r.left, mr.left), iy = Math.min(r.bottom, mr.bottom) - Math.max(r.top, mr.top); if (ix > 4 && iy > 4) { out.push(`mascot over a card ${r.top.toFixed(0)}..${r.bottom.toFixed(0)}`); break; } }
        if (!WIDE && mr.bottom > BOT + 10) out.push('mascot in the bottom zone');
      });
      return out;
    }
    function texts() {
      return SC.map(s => { seek(Math.min(s.b - .4, s.a + 4)); return { a: +s.a.toFixed(2), b: +s.b.toFixed(2), coral: !!s.coral,
        texts: [...fg.querySelectorAll(`[data-scene="${s.i}"] [data-t]`)].filter(e => opac(e) > .3).map(e => e.textContent.trim()).filter(Boolean),
        mascot: s.m ? `${s.m.kind || 'onto'} (${s.m.pose})` : '' }; });
    }
    window.seek = seek; window.audit = audit; window.texts = texts; window.DUR = DUR; window.FPS = FPS;
    window.TIMES = SC.map(s => +s.a.toFixed(3)).concat([DUR]); window.CUES = SC.map(s => s.coral ? 'low' : s.end ? 'end' : s.intro ? 'tap' : 'tick'); seek(0);
  };
})();
