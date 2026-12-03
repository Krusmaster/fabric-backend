// 2026-12-01, round TT1 (Opus), from film-docs2 render.js (DF2). Frames go straight to ffmpeg through a pipe (no PNG files).
// node render.js <work dir> <format> pipe            -> PNG frames on stdout, 30 fps (assemble.sh pipes them into ffmpeg)
// node render.js <work dir> <format> stills t1,t2,.. -> <work dir>/st/<format>/t<t>.png
// node render.js <work dir> cues                     -> <work dir>/cues.json
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
const [,, WD, F, MODE, LIST] = process.argv;
const fmt = F === 'cues' ? '9x16' : F;
const [SZ,DSF] = {'9x16':[[800,1422],1.35],'4x5':[[864,1080],1.25],'16x9':[[1200,675],1.6]}[fmt];
const TL = JSON.parse(fs.readFileSync(path.join(WD, 'timeline.json'), 'utf8'));
const DUR = TL.end, FPS = 30;
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({viewport:{width:SZ[0],height:SZ[1]}, deviceScaleFactor:DSF});
  p.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exitCode = 1; });
  p.on('console', m => { if (m.type() === 'error') console.error('CONSOLE', m.text()); });
  await p.goto('file://' + path.join(path.resolve(WD), 'film.html') + '?f=' + fmt);
  await p.evaluate(() => window.ready);
  if (F === 'cues') { fs.writeFileSync(path.join(WD, 'cues.json'), JSON.stringify(await p.evaluate(() => window.CUES))); await b.close(); return; }
  const over = [];
  for (let t = 0; t < DUR; t += 0.25) { const r = await p.evaluate(t => window.overflow(t), t); if (r.length) over.push([t, r]); }
  console.error(F, 'fonts', await p.evaluate(() => window.fontsOk), 'overflow', JSON.stringify(over));
  if (MODE === 'stills') {
    const out = path.join(WD, 'st', F); fs.mkdirSync(out, {recursive:true});
    for (const t of LIST.split(',').map(Number)) { await p.evaluate(t => window.render(t), t); await p.screenshot({path: path.join(out, `t${t.toFixed(1)}.png`), type:'png'}); }
  } else {
    const n = Math.round(DUR*FPS);
    for (let i = 0; i < n; i++) {
      await p.evaluate(t => window.render(t), i/FPS);
      const buf = await p.screenshot({type:'png'});
      if (!process.stdout.write(buf)) await new Promise(r => process.stdout.once('drain', r));
    }
    console.error(F, 'frames', n);
  }
  await b.close();
})();
