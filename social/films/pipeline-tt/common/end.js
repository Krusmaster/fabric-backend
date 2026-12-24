// 2026-12-01, round TT1 (Opus): the short films' end card, from the DF2 series' end card (film-docs2 end.js), timed on the
// last line "Try it at Cruisegraph dot com." (e): the mark draws and fills, krusgraph.com, Built for Microsoft Fabric,
// and the small lines (not affiliated; Made with AI. Synthetic data.). Then render, cues and the layout check.
{
const A7 = VS.e - 0.3, KB = atw('e', ['cruisegraph', 'cruise', 'krus', 'crews'], 0.5) - 0.15;
const E = pick({ly:400, ls:210, wy:620, wf:84, by:780, bs:30, fi:58, d1:960, ds:21},
               {ly:270, ls:170, wy:450, wf:74, by:585, bs:27, fi:50, d1:760, ds:19},
               {ly:140, ls:130, wy:285, wf:62, by:385, bs:22, fi:42, d1:478, ds:15});
const seg = (a, b, r) => { const dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy), k = r/d; return [a[0] + dx*k, a[1] + dy*k, b[0] - dx*k, b[1] - dy*k]; };
const LK = E.ls/64, LP = LOGOPTS.map(([x, y]) => [W/2 + (x - 32)*LK, E.ly + (y - 32)*LK]);
const mark = obj(`<svg width="${W}" height="${H}" style="display:block;overflow:visible">
   ${[[0,1],[0,2],[1,2]].map(([i, j]) => `<line class="ml" ${(([x1, y1, x2, y2]) => `x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"`)(seg(LP[i], LP[j], 7.5*LK))} stroke="#1B1B1F" stroke-width="${2.4*LK}" stroke-linecap="round" pathLength="100" stroke-dasharray="100"/>`).join('')}
   ${LOGOCOL.map((c, i) => `<circle class="mc" cx="${LP[i][0]}" cy="${LP[i][1]}" r="${8*LK}" fill="${c}" stroke="${c}" stroke-width="${2*LK}" pathLength="100"/>`).join('')}</svg>`, W, t => {
  qa$(mark, '.mc').forEach((c, i) => { const f = io((t - (A7 + 0.12*i))/0.5);
    c.setAttribute('fill-opacity', f.toFixed(3)); c.setAttribute('stroke-dasharray', f > 0.5 ? '100' : '6 5'); c.setAttribute('stroke-opacity', f > 0.97 ? '0' : '1');
    c.setAttribute('r', (8*LK*(1 + 0.12*win(t, A7 + 0.12*i, A7 + 0.12*i + 0.5, 0.2, 0.3)) - (1 - f)*LK).toFixed(2)); });
  qa$(mark, '.ml').forEach((l, k) => { const full = io((t - (A7 + 0.3 + 0.12*k))/0.6);
    l.setAttribute('stroke-dashoffset', (100*(1 - full)).toFixed(2)); l.setAttribute('opacity', (full > 0.01 ? lerp(0.4, 0.5, full) : 0).toFixed(3)); });
  const a = A7 - 0.3;
  return {x: W/2, y: H/2, o: io((t - a)/0.5), hide: t < a - 0.05};
});
CUES.push([A7, 'pop']);
obj(`<div class="qa h" style="font-size:${E.wf}px;letter-spacing:-1.5px;white-space:nowrap;text-align:center;color:#F2735C">krusgraph.com</div>`, null, t =>
  ({x: W/2, y: E.wy + 12*(1 - io((t - KB)/0.7)), o: io((t - KB)/0.6)}));
const te = A7 + 0.4;
obj(`<div class="qa" style="display:flex;align-items:center;gap:${E.bs*0.45}px;font-weight:800;font-size:${E.bs}px;white-space:nowrap">
   <span style="color:#5B5660">Built for</span><img src="../../common/fabric.svg" width="${E.fi}" height="${E.fi}"><span style="color:#1B1B1F">Microsoft Fabric</span></div>`, null, t =>
  ({x: W/2, y: E.by + 10*(1 - io((t - te)/0.8)), o: io((t - te)/0.8)}));
obj(`<div class="qa" style="text-align:center;font-size:${E.ds}px;font-weight:700;color:#5B5660;line-height:1.5;white-space:nowrap">Krusgraph is independent and not affiliated<br>with Microsoft or Anthropic. Claude is a trademark of Anthropic.<br>Made with AI. Synthetic data.</div>`, null, t =>
  ({x: W/2, y: E.d1, o: io((t - te - 0.3)/0.8)}));
}

// ---------- render
function place(o, s){
  const h = o.h || (o.h = o.d.offsetHeight), w = o.w || o.wd;
  o.d.style.transform = `translate(${(s.x - w/2).toFixed(2)}px, ${(s.y - h/2).toFixed(2)}px) scale(${(s.s ?? 1).toFixed(4)})` + (s.r ? ` rotate(${s.r.toFixed(2)}deg)` : '');
  o.d.style.transformOrigin = 'center center';
  const op = s.hide ? 0 : Math.max(0, Math.min(1, s.o ?? 1));
  o.d.style.opacity = op.toFixed(3);
  o.d.style.visibility = op <= 0.001 ? 'hidden' : 'visible';
}
window.render = function(t){ for (const o of OBJ) place(o, o.state(t)); updRings(t); };
window.CUES = CUES.filter(c => c[0] >= 0 && c[0] < END).sort((a, b) => a[0] - b[0]).map(([t, k]) => [+t.toFixed(3), k]);
// QA at time t: visible .qa/.qo boxes leaving the stage or, while captions run, the area above them; overlapping .qa boxes
window.overflow = t => {
  if (t !== undefined) window.render(t);
  const out = [];
  const opa = e => { let o = 1, x = e; while (x && x !== document.body){ const s = getComputedStyle(x); if (s.visibility === 'hidden') return 0; o *= +s.opacity; x = x.parentElement; } return o; };
  const capOn = t < VE.e + 0.1;
  OBJ.forEach((o, i) => { if (o.d.style.visibility === 'hidden') return;
    [...o.d.querySelectorAll('.qa, .qo')].forEach(e => { if (opa(e) < 0.05) return; const b = e.getBoundingClientRect();
      if (b.left < -1 || b.top < -1 || b.right > W+1 || b.bottom > (capOn ? CAPTOP : H) + 1) out.push(['out', i, e.textContent.trim().slice(0,20), Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]); }); });
  const qa = [...document.querySelectorAll('.qa')].filter(e => opa(e) > 0.3).map(e => [e, e.getBoundingClientRect()]);
  for (let i = 0; i < qa.length; i++) for (let j = i+1; j < qa.length; j++){
    const [a, ra] = qa[i], [c, rb] = qa[j]; if (a.contains(c) || c.contains(a)) continue;
    const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left), oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
    if (ox > 1 && oy > 1) out.push(['overlap', a.textContent.trim().slice(0,20), c.textContent.trim().slice(0,20)]);
  }
  return out;
};
window.ready = Promise.all([document.fonts.ready, ...[...document.images].map(im => im.complete ? 1 : new Promise(r => { im.onload = im.onerror = r; }))]).then(() => {
  OBJ.forEach(o => { o.h = o.d.offsetHeight; if (!o.w) o.wd = o.d.offsetWidth; });
  window.fontsOk = document.fonts.check('600 40px Fredoka') && document.fonts.check('800 20px Nunito');
  render(+(P.get('t')||0)); return true;
});
