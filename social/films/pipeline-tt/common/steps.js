// 2026-12-01, round TT1 (Opus): the four connect steps every short film shares, drawn in our own style. The labels are the
// ones krusgraph.com/start gives today (fabric_backend/start_guide.py, round CN1, main 47a0087f):
//   CLAUDE_PATH "+ → Plugins → Add → Add custom connector"; the dialog "Add custom connector" with a name and a URL,
//   then "Continue"; Krusgraph's page "Allow Claude to use Krusgraph as you?" with "Allow and sign in with Microsoft";
//   Microsoft's sign-in ("If Microsoft lists the permissions, read them and click Accept"); then "Start Krusgraph".
// Everything else on the panels is a grey placeholder bar, not an invented label.

const PW = pick(720, 680, 600);
const URL_ = 'https://krusgraph.com/mcp/connect';
const MSG = F0;

// ================= s1: + → Plugins → Add → Add custom connector
{ const f = MSG, k = 's1', a = VS.s1 - 0.25, plus = atw(k, 'plus', 0.25), plug = atw(k, 'plugins', 0.42),
      add1 = atw(k, 'add', 0.58), cust = atw(k, 'custom', 0.8), out = OUT(k);
  stepHead(1, 'Add the connector', a, out);
  const swap = add1 - 0.3;
  // A: the message box and its + menu
  const A = el(panel(`<div style="display:flex;flex-direction:column;gap:${f*0.6}px;align-items:flex-start">
       <div class="menu" style="width:${PW*0.62}px;background:#fff;border:${2*u}px solid #E7E1DA;border-radius:${f*0.7}px;box-shadow:0 12px 30px rgba(27,27,31,.10);padding:${f*0.5}px;display:flex;flex-direction:column;gap:${f*0.35}px">
         ${[0.55, 0.42, 0.62].map(w => `<div style="display:flex;align-items:center;gap:${f*0.5}px;padding:${f*0.35}px ${f*0.4}px"><span style="width:${f*1.1}px;height:${f*1.1}px;border-radius:${f*0.3}px;background:#EFEBE6"></span>${bar(PW*0.62*w, f)}</div>`).join('')}
         <div class="plugins" style="display:flex;align-items:center;gap:${f*0.5}px;padding:${f*0.35}px ${f*0.4}px;font-size:${f}px;font-weight:900;white-space:nowrap">${ICON('plug', '#1B1B1F', f*1.1)}Plugins</div></div>
       ${inputBox(f, PW - 52*u, 'tx')}</div>`, PW, {pad: 26*u}),
    {w: PW, at: [CX, CY], a, b: swap, upd: (t, o) => { const m = q$(o, '.menu'), p = io((t - plus - 0.25)/0.35);
      m.style.opacity = p.toFixed(3); m.style.transform = `translateY(${(10*u*(1 - p)).toFixed(1)}px)`; }});
  rings(A, [['.plus', plus, plus + 0.5], ['.plugins', plug, swap]]);
  CUES.push([plus + 0.25, 'pop']);
  // B: the Plugins page, its Add button and the menu with Add custom connector
  const B = el(panel(`<div style="display:flex;align-items:center;justify-content:space-between"><span class="h" style="font-size:${f*1.35}px">Plugins</span>${btn('Add', 'addb', f, true)}</div>
       <div class="dd" style="align-self:flex-end;width:${PW*0.6}px;background:#fff;border:${2*u}px solid #E7E1DA;border-radius:${f*0.7}px;box-shadow:0 12px 30px rgba(27,27,31,.10);padding:${f*0.45}px;display:flex;flex-direction:column;gap:${f*0.3}px">
         <div style="padding:${f*0.35}px ${f*0.4}px">${bar(PW*0.3, f)}</div>
         <div class="acc" style="padding:${f*0.35}px ${f*0.4}px;font-size:${f}px;font-weight:900;white-space:nowrap">Add custom connector</div></div>
       ${[0.7, 0.5, 0.62].map(w => `<div style="display:flex;align-items:center;gap:${f*0.6}px;padding:${f*0.4}px 0;border-top:${2*u}px solid #F2EEE9"><span style="width:${f*1.8}px;height:${f*1.8}px;border-radius:${f*0.45}px;background:#F4F0EB"></span>${bar((PW - 120*u)*w, f)}</div>`).join('')}`, PW),
    {w: PW, at: [CX, CY], a: swap, b: out, upd: (t, o) => { const m = q$(o, '.dd'), p = io((t - add1 - 0.2)/0.35);
      m.style.opacity = p.toFixed(3); m.style.transform = `translateY(${(-8*u*(1 - p)).toFixed(1)}px)`; }});
  rings(B, [['.addb', add1, add1 + 0.55], ['.acc', cust - 0.1, out]]);
  CUES.push([add1 + 0.2, 'pop']);
}

// ================= s2: the dialog: name Krusgraph, the URL, Continue; the address large underneath
{ const f = MSG, k = 's2', a = VS.s2 - 0.25, out = OUT(k), nm = atw(k, 'name', 0.05), nmEnd = atw(k, ['cruisegraph', 'cruise', 'krus', 'crews'], 0.25, true),
      paste = atw(k, 'paste', 0.35), done = VE.s2;
  stepHead(2, 'Paste the address', a, out);
  const D = el(panel(`<div class="h" style="font-size:${f*1.3}px">Add custom connector</div>
       ${field('Name', 'nm', f)}${field('URL', 'url', f)}
       <div style="display:flex;justify-content:flex-end;gap:${f*0.5}px">${btn('Cancel', 'cn', f, false)}${btn('Continue', 'cont', f, true)}</div>`, PW),
    {w: PW, at: [CX, CY - pick(40, 30, 30)], a, b: out, upd: (t, o) => {
      typeText(q$(o, '.nm'), 'Krusgraph', nm + 0.1, nmEnd, t, paste);
      typeText(q$(o, '.url'), URL_, paste + 0.2, done - 0.15, t, done + 0.3); }});
  typeCues('Krusgraph', nm + 0.1, nmEnd); typeCues(URL_, paste + 0.2, done - 0.15);
  rings(D, [['.cont', done + 0.05, out]]);
  const us = pick(36, 34, 26);
  el(`<div class="h" style="background:#fff;border:${2.5*u}px solid #F3C9BF;border-radius:999px;padding:${us*0.3}px ${us*0.75}px;font-size:${us}px;letter-spacing:-.3px;white-space:nowrap;box-shadow:0 10px 24px rgba(27,27,31,.06)">krusgraph.com<span style="color:#F2735C">/mcp/connect</span></div>`,
    {at: [CX, CB - pick(70, 60, 38)], a: paste + 0.3, b: out, snd: null});
}

// ================= s3: Allow and sign in with Microsoft, then Microsoft's sign-in with Accept
{ const f = MSG, k = 's3', a = VS.s3 - 0.25, out = OUT(k), allow = atw(k, 'allow', 0.05), sign = atw(k, 'sign', 0.45), ms = atw(k, 'microsoft', 0.75);
  stepHead(3, 'Sign in', a, out);
  const swap = sign + 0.15;
  const A = el(panel(`<div style="display:flex;align-items:center;gap:${f*0.5}px">${MARK(f*1.8)}<span class="h" style="font-size:${f*1.05}px">Krusgraph</span></div>
       <div class="h" style="font-size:${f*1.55}px;line-height:1.15">Allow Claude to use<br>Krusgraph as you?</div>
       ${bar(PW*0.7, f)}${bar(PW*0.5, f)}
       <div style="display:flex;gap:${f*0.5}px;align-items:center"><span class="al" style="display:inline-flex;white-space:nowrap;border-radius:999px;padding:${f*0.45}px ${f*0.9}px;background:#F2735C;color:#fff;font-size:${f*0.85}px;font-weight:900">Allow and sign in with Microsoft</span>${btn('Deny', 'dn', f, false)}</div>`, PW),
    {w: PW, at: [CX, CY], a, b: swap});
  rings(A, [['.al', allow, swap]]);
  const B = el(panel(`<div style="font-size:${f*0.95}px;font-weight:900;color:#5B5660">Microsoft sign-in</div>
       <div class="h" style="font-size:${f*1.3}px">Krusgraph</div>
       <div style="font-size:${f*0.85}px;font-weight:800;color:#5B5660">Your Microsoft work account · the permissions it asks for</div>
       ${bar(PW*0.75, f)}${bar(PW*0.6, f)}${bar(PW*0.68, f)}
       <div style="display:flex;justify-content:flex-end;gap:${f*0.5}px">${btn('Accept', 'acc', f, true)}</div>`, PW),
    {w: PW, at: [CX, CY], a: swap, b: out});
  rings(B, [['.acc', ms + 0.25, out]]);
}

// ================= s4: type Start Krusgraph and send
{ const f = MSG, k = 's4', a = VS.s4 - 0.25, out = OUT(k), ty = atw(k, 'type', 0.25), te = VE.s4;
  stepHead(4, 'Say it', a, out);
  const I = el(panel(`<div style="display:flex;flex-direction:column;gap:${f*0.6}px;align-items:center;padding:${f*1.2}px 0 ${f*0.4}px">
       ${ICON('chat', '#B4ACBC', f*2.6)}<div class="h" style="font-size:${f*1.15}px;color:#5B5660">A new chat</div></div>${inputBox(f, PW - 52*u, 'tx')}`, PW),
    {w: PW, at: [CX, CY], a, b: out, upd: (t, o) => typeText(q$(o, '.tx'), 'Start Krusgraph', ty + 0.25, te - 0.2, t, te + 0.15)});
  typeCues('Start Krusgraph', ty + 0.25, te - 0.2);
  rings(I, [['.send', te, out]]);
}
