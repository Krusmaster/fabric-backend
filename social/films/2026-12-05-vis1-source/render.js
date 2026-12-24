// VIS1 (2026-12-05): renders film.html to a silent MP4, one screenshot per frame (30 fps); FV5's render.js with the
// film, the language and the scene times as arguments. From the repository root:
//   node social/films/2026-12-05-vis1-source/render.js <vision|why|open> <de|ch|dk> out.mp4 [--vo]   the film
//   node social/films/2026-12-05-vis1-source/render.js <film> <lang> cover.png --cover               the cover
//   ... --still 12.5   one frame as PNG (for checks)
// --vo adds the line about the AI voice to the end card. Scene times come from timings.json when the film is in it.
// Needs Playwright with Chromium, and ffmpeg on the PATH.
const {chromium}=require('playwright');const {spawn}=require('child_process');const fs=require('fs');const path=require('path');
(async()=>{const [film,lang,out]=process.argv.slice(2);const a=process.argv;const vo=a.includes('--vo');
const tf=path.join(__dirname,'timings.json');const tm=fs.existsSync(tf)?JSON.parse(fs.readFileSync(tf))[film+'-'+lang]:null;
const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920},deviceScaleFactor:1});
await p.goto('file://'+__dirname+'/film.html');await p.evaluate(()=>document.fonts.ready);
await p.evaluate(([f,l,t,v])=>init(f,l,t,v),[film,lang,tm?tm.T:null,vo]);
await p.waitForFunction(()=>[...document.images].every(i=>i.complete&&i.naturalWidth>0));
if(a.includes('--cover')){await p.evaluate(()=>cover());await p.waitForTimeout(200);await p.screenshot({path:out,type:'png'});await b.close();console.log('cover',out);return;}
if(a.includes('--still')){await p.evaluate(t=>render(t),+a[a.indexOf('--still')+1]);await p.screenshot({path:out,type:'png'});await b.close();return;}
const dur=await p.evaluate(()=>DUR);const fps=30;const n=Math.round(dur*fps);
const ff=spawn('ffmpeg',['-v','error','-y','-f','image2pipe','-framerate',String(fps),'-c:v','mjpeg','-i','-','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',out],{stdio:['pipe','inherit','inherit']});
for(let i=0;i<n;i++){await p.evaluate(t=>render(t),i/fps);const buf=await p.screenshot({type:'jpeg',quality:100});if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));}
ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();console.log('frames',n,out);})();
