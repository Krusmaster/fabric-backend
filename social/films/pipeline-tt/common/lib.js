// 2026-11-29, film round DF2 (Opus): shared pieces of the docs films, taken from film-vision4's film.js (brand pieces,
// easing, objects, render, QA) and made generic: word times by text (at), a factory for placed boxes (el), table
// blocks, chips, cards and an edge overlay. scenes.js holds one film's scenes; end.js the series' end card.
// Timing: timeline.js (prep/make_timeline.py, from the scribe word timings).

const P = new URLSearchParams(location.search);
const F = P.get('f') || '9x16';
const T = F==='9x16', S = F==='4x5', V = F==='16x9';
const pick = (t, s, v) => T ? t : S ? s : v;
const [W,H] = {'9x16':[800,1422],'4x5':[864,1080],'16x9':[1200,675]}[F];
const st = document.getElementById('stage'); st.style.width=W+'px'; st.style.height=H+'px';
const TL = window.TL, SC = TL.scenes, END = TL.end, VS = TL.voice, VE = TL.ends;
const KEYS = Object.keys(VS);
const u = pick(1, 0.94, 0.72);                       // size unit; burned captions sit below the content area
const CAPTOP = pick(1085, 945, 528);                 // the top of the caption area
const CT = pick(70, 46, 26), CB = CAPTOP - pick(24, 22, 14), CX = W/2, CY = (CT + CB)/2;

// ---------- brand pieces
const COL = {coral:'#F2735C', sage:'#9DB8A0', lav:'#A99AD8', mus:'#E3A93B', ink:'#1B1B1F', muted:'#5B5660', grey:'#B4ACBC'};
const TINT = {coral:'#FDE5DF', sage:'#E6EFE7', lav:'#EEEBF8', mus:'#FBEFD6', grey:'#EFEBE6', ink:'#EFEBE6', muted:'#EFEBE6'};
const DARK = {coral:'#C4523D', sage:'#5F8A66', lav:'#6F5FB0', mus:'#9A6A10', grey:'#5B5660', ink:'#1B1B1F', muted:'#5B5660'};
const TICK = (s, bg='#9DB8A0') => `<svg width="${s}" height="${s}" viewBox="0 0 30 30" style="flex:none"><circle cx="15" cy="15" r="13.5" fill="${bg}" stroke="#fff" stroke-width="2.5"/><path d="M8.5 15.5 L13 20 L21.5 10.5" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const WARN = s => `<svg width="${s}" height="${s}" viewBox="0 0 30 30" style="flex:none"><circle cx="15" cy="15" r="13.5" fill="#E3A93B" stroke="#fff" stroke-width="2.5"/><path d="M15 8.5 V16.5" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/><circle cx="15" cy="21.6" r="2.1" fill="#fff"/></svg>`;
const NO = (s, bg='#8E8794') => `<svg width="${s}" height="${s}" viewBox="0 0 30 30" style="flex:none"><circle cx="15" cy="15" r="13.5" fill="${bg}" stroke="#fff" stroke-width="2.5"/><path d="M10 10 L20 20 M20 10 L10 20" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/></svg>`;
const GLYPH = {
  code:  c => `<path d="M-4 -7 L-10 0 L-4 7 M4 -7 L10 0 L4 7" stroke="${c}" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`,
  gear:  c => `<circle r="6.6" fill="none" stroke="${c}" stroke-width="5" stroke-dasharray="3.3 2"/><circle r="2.6" fill="${c}"/>`,
  db:    c => `<g fill="none" stroke="${c}" stroke-width="2.6"><ellipse cy="-6" rx="8" ry="3.4"/><path d="M-8 -6 V6 A8 3.4 0 0 0 8 6 V-6 M-8 0 A8 3.4 0 0 0 8 0"/></g>`,
  chart: c => `<path d="M-7 8 V1 M0 8 V-8 M7 8 V-3" stroke="${c}" stroke-width="4" stroke-linecap="round"/>`,
  key:   c => `<g fill="none" stroke="${c}" stroke-width="3" stroke-linecap="round"><circle cx="-4" cy="0" r="5"/><path d="M1 0 H10 M7 0 V4"/></g>`,
  flow:  c => `<g fill="none" stroke="${c}" stroke-width="2.6" stroke-linejoin="round"><rect x="-10" y="-9" width="8" height="7" rx="2"/><rect x="2" y="2" width="8" height="7" rx="2"/><path d="M-6 -2 V5.5 H2"/></g>`,
  shield:c => `<path d="M0 -10 L8 -6 V1 C8 6 4 9 0 10 C-4 9 -8 6 -8 1 V-6 Z" fill="none" stroke="${c}" stroke-width="2.8" stroke-linejoin="round"/>`,
  box:   c => `<path d="M-8 -4 L0 -8 L8 -4 V5 L0 9 L-8 5 Z M-8 -4 L0 0 L8 -4 M0 0 V9" fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round"/>`,
  chat:  c => `<path d="M-9 -7 H9 V4 H-2 L-6 8 V4 H-9 Z" fill="none" stroke="${c}" stroke-width="2.6" stroke-linejoin="round"/>`,
  doc:   c => `<g fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"><path d="M-7 -10 H3 L8 -5 V10 H-7 Z M3 -10 V-5 H8"/><path d="M-3 -1 H4 M-3 3.5 H4"/></g>`,
  person:c => `<g fill="${c}"><circle cy="-4.5" r="4.6"/><path d="M-8.5 9.5 C-8.5 3 -4.5 1.5 0 1.5 C4.5 1.5 8.5 3 8.5 9.5 Z"/></g>`,
  graph: c => `<g stroke="${c}" stroke-width="2.4" fill="none"><path d="M-6 -5 L6 -5 M-6 -5 L0 6 M6 -5 L0 6"/></g><g fill="${c}"><circle cx="-6" cy="-5" r="3.2"/><circle cx="6" cy="-5" r="3.2"/><circle cx="0" cy="6" r="3.2"/></g>`,
  api:   c => `<g fill="none" stroke="${c}" stroke-width="2.6" stroke-linecap="round"><path d="M-9 -4 H-3 M3 -4 H9 M-9 4 H-3 M3 4 H9"/><circle r="3.4"/></g>`,
  view:  c => `<g fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round"><rect x="-9" y="-8" width="18" height="16" rx="2.5"/><path d="M-9 -2.5 H9 M-2 -2.5 V8"/></g>`,
  agent: c => `<path d="M0 -9 Q1.3 -1.3 9 0 Q1.3 1.3 0 9 Q-1.3 1.3 -9 0 Q-1.3 -1.3 0 -9 Z" fill="${c}"/>`,
  onto:  c => `<g fill="none" stroke="${c}" stroke-width="2.4"><circle cx="0" cy="-6" r="3.4"/><circle cx="-7" cy="6" r="3.4"/><circle cx="7" cy="6" r="3.4"/><path d="M-1.6 -3 L-5.4 3 M1.6 -3 L5.4 3 M-3.6 6 H3.6"/></g>`,
  lock:  c => `<g fill="none" stroke="${c}" stroke-width="2.6" stroke-linejoin="round"><rect x="-7.5" y="-2" width="15" height="11" rx="2.5"/><path d="M-4.5 -2 V-5 A4.5 4.5 0 0 1 4.5 -5 V-2"/></g>`,
  eye:   c => `<g fill="none" stroke="${c}" stroke-width="2.6"><path d="M-10 0 Q0 -9 10 0 Q0 9 -10 0 Z"/><circle r="3"/></g>`,
  cloud: c => `<path d="M-7 6 A5 5 0 0 1 -6 -3.5 A6.5 6.5 0 0 1 6 -4 A5 5 0 0 1 7 6 Z" fill="none" stroke="${c}" stroke-width="2.6" stroke-linejoin="round"/>`,
  plug:  c => `<g fill="none" stroke="${c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M-4 -10 V-5 M4 -10 V-5 M-7 -5 H7 V0 A7 7 0 0 1 -7 0 Z M0 7 V10"/></g>`,
  tool:  c => `<path d="M3 -9 A5.5 5.5 0 0 0 -2 -2 L-8 4 A2.4 2.4 0 0 0 -4.6 7.4 L1.4 1.4 A5.5 5.5 0 0 0 8.5 -3.5 L5 -1 L2 -2 L1.5 -5 Z" fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round"/>`,
  check: c => `<path d="M-7 0.5 L-2.5 5 L7 -5" fill="none" stroke="${c}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>`,
  dry:   c => `<g fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round"><rect x="-9" y="-9" width="18" height="18" rx="3" stroke-dasharray="3.2 2.6"/><path d="M-3.5 -4 L4 0 L-3.5 4 Z" fill="${c}" stroke="none"/></g>`,
  app:   c => `<g fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round"><rect x="-9" y="-8" width="18" height="16" rx="3"/><path d="M-9 -3 H9"/><circle cx="-5.5" cy="-5.5" r=".9" fill="${c}"/><path d="M-5 1.5 H1 M-5 4.5 H4"/></g>`,
  back:  c => `<g fill="none" stroke="${c}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 -2 A7.5 7.5 0 1 0 6 5"/><path d="M8.5 -7 V-1.5 H3"/></g>`,
};
const ICON = (g, c, s) => `<svg width="${s}" height="${s}" viewBox="-12 -12 24 24" style="flex:none;display:block">${GLYPH[g](c)}</svg>`;
// an abstract person: a round head, soft shoulders, a small badge for the role
const PERSON = (s, c, tint, g) => `<svg width="${s}" height="${s*1.1}" viewBox="0 0 100 110" style="display:block;overflow:visible">
  <path d="M12 104 C12 74 30 62 50 62 C70 62 88 74 88 104 Z" fill="${tint}" stroke="${c}" stroke-width="3.5" stroke-linejoin="round"/>
  <circle cx="50" cy="33" r="20" fill="${c}"/>
  <g transform="translate(78 84)"><circle r="18" fill="#fff" stroke="${c}" stroke-width="3"/>${GLYPH[g](c)}</g></svg>`;
const LOGOPTS = [[32,16],[16,46],[48,46]], LOGOCOL = [COL.coral, COL.sage, COL.lav];

// ---------- easing
const clamp = x => Math.max(0, Math.min(1, x));
const io = x => { x = clamp(x); return x < .5 ? 4*x*x*x : 1 - Math.pow(-2*x + 2, 3)/2; };
const back = x => { x = clamp(x); const c = 1.1, d = c + 1; return 1 + d*Math.pow(x-1,3) + c*Math.pow(x-1,2); };
const lerp = (a, b, x) => a + (b - a)*x;
const win = (t, a, b, fi=0.8, fo=0.8) => Math.min(io((t-a)/fi), 1 - io((t-b)/fo));
const pop = (t, a, d=0.6) => lerp(0.86, 1, back((t - a)/d));
const mixc = (a, b, f) => { const p = x => [1,3,5].map(i => parseInt(x.slice(i, i + 2), 16)); const A_ = p(a), B_ = p(b);
  return '#' + A_.map((v, i) => Math.round(lerp(v, B_[i], clamp(f))).toString(16).padStart(2, '0')).join(''); };
// keyframed position: [[t0,[x,y]], [t1,[x,y]], ...], eased between neighbours
const path = (t, kf) => { if (t <= kf[0][0]) return kf[0][1]; for (let i = 1; i < kf.length; i++) if (t < kf[i][0]) {
  const f = io((t - kf[i-1][0])/(kf[i][0] - kf[i-1][0])); return [lerp(kf[i-1][1][0], kf[i][1][0], f), lerp(kf[i-1][1][1], kf[i][1][1], f)]; }
  return kf[kf.length - 1][1]; };

// ---------- word times: at('v3', 'domains') = when that word starts (n: the n-th match); end of a line: VE[k]
const norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
function at(k, word, n=0, end=false){ const w = norm(word); let c = 0;
  for (const x of TL.words[k]) if (x[0].startsWith(w) && c++ === n) return end ? x[2] : x[1];
  throw new Error(`word "${word}" (${n}) not in ${k}`); }
const nextV = k => { const i = KEYS.indexOf(k); return i + 1 < KEYS.length ? VS[KEYS[i + 1]] : END; };
const OUT = k => nextV(k) - (KEYS[KEYS.indexOf(k) + 1] === 'vb' ? 0.75 : 0.3);   // when a line's scene fades out (earlier before the end card)

// ---------- objects
const OBJ = [];
function obj(html, w, state){ const d=document.createElement('div'); d.className='o'; d.innerHTML=html; if (w) d.style.width=w+'px'; st.appendChild(d); const o={d,state,w}; OBJ.push(o); return o; }
const CUES = [];   // sound cues for mix.sh: [t, 'pop'|'click']
const q$ = (o, s) => o.d.querySelector(s), qa$ = (o, s) => [...o.d.querySelectorAll(s)];
// a placed box: at = [x, y] or t => [x, y]; a/b = in/out; snd = the tick on entry; upd(t, o) for inner animation
function el(html, opt){
  const o = obj(opt.raw ? html : `<div class="${opt.cls ?? 'qa'}">${html}</div>`, opt.w, t => {
    const p = typeof opt.at === 'function' ? opt.at(t) : opt.at, a = opt.a, b = opt.b ?? END + 5;
    if (opt.upd) opt.upd(t, o);
    return {x: p[0], y: p[1] + (opt.dy ?? 10)*u*(1 - io((t - a)/0.6)), s: (opt.sc ? opt.sc(t) : (opt.nopop ? 1 : pop(t, a)))*(opt.k ?? 1),
            o: win(t, a, b, opt.fi ?? 0.45, opt.fo ?? 0.5)*(opt.op ? opt.op(t) : 1), r: opt.r ? opt.r(t) : 0};
  });
  if (opt.snd !== null) CUES.push([opt.a, opt.snd || 'pop']);
  o.pos = t => { const p = typeof opt.at === 'function' ? opt.at(t) : opt.at; return p; };
  return o;
}
// reveal parts of a box one after another: [[selector, t], ...]
const reveal = (o, t, list, dy=6) => list.forEach(([sel, w]) => qa$(o, sel).forEach(e => { const f = io((t - w)/0.35);
  e.style.opacity = f.toFixed(3); e.style.transform = `translateY(${(dy*u*(1 - f)).toFixed(2)}px)`; }));

// ---------- building blocks (HTML strings)
// a table block: an icon tile and the name; f = font size
const tnode = (name, g, cn, f, opt={}) => `<div class="tn" style="display:flex;align-items:center;gap:${f*0.45}px;background:#fff;border:${opt.bw ?? 2.5}px solid ${opt.border ?? COL[cn]};border-radius:${f*0.6}px;box-shadow:0 8px 20px rgba(27,27,31,.07);padding:${f*0.32}px ${f*0.65}px ${f*0.32}px ${f*0.32}px;white-space:nowrap${opt.w ? `;width:${opt.w}px` : ''}">
   <span style="flex:none;width:${f*1.7}px;height:${f*1.7}px;border-radius:${f*0.5}px;background:${TINT[cn]};display:flex;align-items:center;justify-content:center">${ICON(g, COL[cn] === COL.sage ? DARK.sage : COL[cn], f*1.2)}</span>
   <span style="display:flex;flex-direction:column;line-height:1.15"><span class="${opt.mono ? 'mono' : ''}" style="font-size:${f}px;font-weight:800;color:#1B1B1F">${name}</span>${opt.sub ? `<span class="sub" style="font-size:${f*0.72}px;font-weight:800;color:${DARK[cn]}">${opt.sub}</span>` : ''}</span></div>`;
const chip = (text, cn, f, opt={}) => `<div class="cp" style="display:inline-flex;align-items:center;gap:${f*0.35}px;background:${opt.bg ?? TINT[cn]};border:${opt.bw ?? 2}px solid ${opt.border ?? COL[cn]};border-radius:999px;padding:${f*0.2}px ${f*0.7}px ${f*0.2}px ${opt.icon ? f*0.35 : f*0.7}px;white-space:nowrap;font-size:${f}px;font-weight:900;color:${DARK[cn]}">${opt.icon || ''}${text}</div>`;
const card = (inner, f, opt={}) => `<div class="cd" style="${opt.w ? `width:${opt.w}px;` : ''}background:#fff;border:3px solid ${opt.border ?? '#E7E1DA'};border-radius:${f*0.75}px;box-shadow:0 14px 34px rgba(27,27,31,.08);padding:${f*0.65}px ${f*0.8}px;display:flex;flex-direction:column;gap:${f*(opt.gap ?? 0.45)}px">${inner}</div>`;
const head = (text, f, dot='#A99AD8', opt={}) => `<div class="h" style="display:flex;align-items:center;gap:${f*0.4}px;font-size:${f*1.05}px;color:#1B1B1F;white-space:nowrap">${opt.icon || `<span style="flex:none;width:${f*0.45}px;height:${f*0.45}px;border-radius:50%;background:${dot}"></span>`}${text}</div>`;
const row = (inner, f, cls='', opt={}) => `<div class="${cls}" style="display:flex;align-items:center;gap:${f*0.4}px;background:${opt.bg ?? '#FAF7F3'};border-radius:${f*0.45}px;padding:${f*0.3}px ${f*0.5}px;font-size:${f*0.88}px;font-weight:800;color:#1B1B1F;white-space:nowrap${opt.sb ? ';justify-content:space-between' : ''}">${inner}</div>`;
const big = (text, f, color='#1B1B1F') => `<div class="h" style="font-size:${f}px;letter-spacing:-1px;white-space:nowrap;text-align:center;color:${color};line-height:1.1">${text}</div>`;

// ---------- edges: one full-stage SVG. Each: {from, to (an object from el or [x,y]), t (draw start), d, b (out), col, w,
// dash, arrow, hl: t => 0..1 (highlight), bend (curve, px)}
const _sz = o => [o.w || o.wd || 0, o.h || 0];
const _clip = (c, o, toward, pad) => { if (!o.d) return c; const [w, h] = _sz(o); const s = o.state ? o.last || c : null;
  const dx = toward[0] - c[0], dy = toward[1] - c[1]; if (!dx && !dy) return c;
  const k = Math.min(Math.abs((w/2 + pad)/(dx || 1e-9)), Math.abs((h/2 + pad)/(dy || 1e-9)), 1); return [c[0] + dx*k, c[1] + dy*k]; };
function edges(list){
  const o = obj(`<svg width="${W}" height="${H}" style="display:block;overflow:visible">${list.map((e, i) => `<path class="e${i}" fill="none" stroke-linecap="round"/><path class="h${i}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>${e.label ? `<g class="l${i}"><rect rx="${9*u}" fill="#fff" stroke="${e.lcol || e.col || '#C9C1B8'}" stroke-width="${2*u}"/><text class="h" font-size="${(e.lf || 15)*u}" fill="${e.ltc || DARK.mus}" text-anchor="middle" dominant-baseline="central">${e.label}</text></g>` : ''}`).join('')}</svg>`, W, t => {
    list.forEach((e, i) => {
      const cen = x => x.d ? (() => { const s = x.state(t); x.last = [s.x, s.y]; return [s.x, s.y]; })() : (typeof x === 'function' ? x(t) : x);
      const A0 = cen(e.from), B0 = cen(e.to), pad = (e.pad ?? 4)*u;
      const a = _clip(A0, e.from, B0, pad), b = _clip(B0, e.to, A0, pad + (e.arrow === false ? 0 : 2*u));
      const p = io((t - e.t)/(e.d ?? 0.6)), op = (p > 0.01 ? 1 : 0)*(1 - io((t - (e.b ?? END + 5))/0.5))*(e.op ? e.op(t) : 1);
      const hl = e.hl ? e.hl(t) : 0, col = e.hcol ? mixc(e.col || '#C9C1B8', e.hcol, hl) : (e.col || '#C9C1B8');
      const m = [(a[0] + b[0])/2, (a[1] + b[1])/2], len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, nx = -(b[1] - a[1])/len, ny = (b[0] - a[0])/len, bend = (e.bend || 0)*u;
      const c = [m[0] + nx*bend, m[1] + ny*bend];
      const q = (s) => { const x = (1-s)*(1-s)*a[0] + 2*(1-s)*s*c[0] + s*s*b[0], y = (1-s)*(1-s)*a[1] + 2*(1-s)*s*c[1] + s*s*b[1]; return [x, y]; };
      const pe = q(p), cm = [lerp(a[0], c[0], p), lerp(a[1], c[1], p)];
      const ln = q$(o, '.e' + i); ln.setAttribute('d', `M${a[0].toFixed(1)} ${a[1].toFixed(1)} Q${cm[0].toFixed(1)} ${cm[1].toFixed(1)} ${pe[0].toFixed(1)} ${pe[1].toFixed(1)}`);
      ln.setAttribute('stroke', col); ln.setAttribute('stroke-width', ((e.w || 3) + 1.5*hl)*u); ln.setAttribute('opacity', op.toFixed(3));
      ln.setAttribute('stroke-dasharray', e.dash ? `${e.dash[0]*u} ${e.dash[1]*u}` : 'none');
      const hd = q$(o, '.h' + i);
      if (e.arrow !== false && p > 0.6) { const d0 = q(0.97), ang = Math.atan2(b[1] - d0[1], b[0] - d0[0]), L = 11*u*((e.w || 3)/3 + 0.3*hl), sp = 0.5;
        hd.setAttribute('d', `M${(b[0] - L*Math.cos(ang - sp)).toFixed(1)} ${(b[1] - L*Math.sin(ang - sp)).toFixed(1)} L${b[0].toFixed(1)} ${b[1].toFixed(1)} L${(b[0] - L*Math.cos(ang + sp)).toFixed(1)} ${(b[1] - L*Math.sin(ang + sp)).toFixed(1)}`);
        hd.setAttribute('stroke', col); hd.setAttribute('stroke-width', ((e.w || 3) + 1.5*hl)*u); hd.setAttribute('opacity', (op*io((p - 0.6)/0.4)).toFixed(3)); }
      else hd.setAttribute('opacity', 0);
      if (e.label) { const g = q$(o, '.l' + i), tx = g.querySelector('text'), rc = g.querySelector('rect'), lp = q(0.5), lo = io((t - (e.lt ?? e.t + 0.4))/0.4)*op;
        const lw = (e.label.length*0.56*(e.lf || 15) + 18)*u, lh = ((e.lf || 15) + 12)*u;
        tx.setAttribute('x', lp[0] + (e.lx || 0)*u); tx.setAttribute('y', lp[1] + (e.ly || 0)*u); rc.setAttribute('x', lp[0] + (e.lx || 0)*u - lw/2); rc.setAttribute('y', lp[1] + (e.ly || 0)*u - lh/2);
        rc.setAttribute('width', lw); rc.setAttribute('height', lh); g.setAttribute('opacity', lo.toFixed(3)); }
    });
    return {x: W/2, y: H/2, o: 1};
  });
  return o;
}
