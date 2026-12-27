// 2026-12-27, round FILMSYS1. Plays engine.js + films.js in Chromium (Playwright) and writes one film in one format.
// After the December films' render.js (frames as a pure function of t); here the frames go straight into ffmpeg's stdin,
// so no frame folder is written. No video model, no paid tool, no voice.
//   node render.js FILM FMT video OUT.mp4          FILM: migration | one-customer | systems; FMT: wide | tall (silent video)
//   node render.js FILM FMT stills DIR 3,12,40     one PNG per time in seconds
//   node render.js FILM FMT audit [STEP]           layout findings every STEP seconds (default 0.25)
//   node render.js FILM FMT texts                  every text on screen, scene by scene (for the README)
//   node render.js FILM FMT times                  scene start times and cue kinds as JSON (for sound.py)
// KG_FABRIC_BACKEND: the repository root (fonts, mascots.js, site.css, favicon.svg). Default: three folders up.
const fs = require('fs'), path = require('path'), { spawn } = require('child_process');
const { chromium } = require(process.env.KG_PLAYWRIGHT || 'playwright');
const ROOT = process.env.KG_FABRIC_BACKEND || path.resolve(__dirname, '..', '..', '..', '..');
const STATIC = path.join(ROOT, 'fabric_backend', 'static');
const css = fs.readFileSync(path.join(STATIC, 'site.css'), 'utf8');
const ra = css.indexOf(':root{'), rb = css.indexOf('}', ra) + 1, ma = css.indexOf('/* mascots */'), mb = css.indexOf('html[data-mascots=off]', ma);
if (ra < 0 || ma < 0 || mb < 0) throw new Error('mascot rules not found in site.css');
const b64 = f => fs.readFileSync(path.join(STATIC, 'fonts', f)).toString('base64');
const fav = fs.readFileSync(path.join(STATIC, 'favicon.svg')).toString('base64');
const [film, fmt, mode, a, b] = process.argv.slice(2);
if (!['wide', 'tall'].includes(fmt)) throw new Error('FMT is wide or tall');
const W = fmt === 'wide' ? 1920 : 1080, H = fmt === 'wide' ? 1080 : 1920;
const html = `<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:'Fredoka';src:url(data:font/woff2;base64,${b64('fredoka-var.woff2')}) format('woff2');font-weight:300 700}
@font-face{font-family:'Nunito';src:url(data:font/woff2;base64,${b64('nunito-var.woff2')}) format('woff2');font-weight:200 1000}
${css.slice(ra, rb)}
${css.slice(ma, mb)}
html,body{margin:0;background:#FBF8F5;overflow:hidden}
#stage{position:relative;overflow:hidden}
.actor{position:absolute;left:0;top:0;transform-origin:50% 90%;line-height:0}
.actor svg{width:100%;height:100%;overflow:visible}
</style></head><body><div id="stage"></div>
<script>var FAVICON='data:image/svg+xml;base64,${fav}', FMT='${fmt}', FILM='${film}';</script>
<script>${fs.readFileSync(path.join(STATIC, 'mascots.js'), 'utf8')}</script>
<script>${fs.readFileSync(path.join(__dirname, 'engine.js'), 'utf8')}</script>
<script>${fs.readFileSync(path.join(__dirname, 'films.js'), 'utf8')}</script></body></html>`;
(async () => {
  const browser = await chromium.launch(), page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1, reducedMotion: 'reduce' });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exitCode = 1; });
  await page.setContent(html); await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(200);
  const { DUR, FPS } = await page.evaluate(() => ({ DUR: window.DUR, FPS: window.FPS }));
  if (mode === 'stills') {
    fs.mkdirSync(a, { recursive: true });
    for (const t of b.split(',').map(Number)) { await page.evaluate(t => window.seek(t), t); await page.screenshot({ path: path.join(a, `${film}-${fmt}-${t.toFixed(1).padStart(5, '0')}.png`) }); }
  } else if (mode === 'audit') {
    const step = +(a || .25), seen = new Map();
    for (let t = 0; t < DUR; t += step) for (const m of await page.evaluate(t => window.audit(t), t)) if (!seen.has(m)) seen.set(m, t);
    for (const [m, t] of seen) console.log(`${t.toFixed(2)}s  ${m}`);
    console.log(`audit ${film} ${fmt}: ${seen.size} finding(s) over ${DUR} s`);
  } else if (mode === 'texts') {
    console.log(JSON.stringify(await page.evaluate(() => window.texts()), null, 1));
  } else if (mode === 'times') {
    console.log(JSON.stringify(await page.evaluate(() => ({ T: window.TIMES, cues: window.CUES }))));
  } else if (mode === 'video') {
    const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', process.env.KG_CRF || '23', '-g', '50', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', a], { stdio: ['pipe', 'inherit', 'inherit'] });
    const total = Math.round(DUR * FPS);
    for (let i = 0; i < total; i++) {
      await page.evaluate(t => window.seek(t), i / FPS);
      const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    }
    ff.stdin.end(); await new Promise((r, j) => ff.on('close', c => c ? j(new Error('ffmpeg ' + c)) : r()));
    console.log(`${film} ${fmt}: ${total} frames, ${DUR} s`);
  } else throw new Error('mode: video | stills | audit | texts | times');
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
