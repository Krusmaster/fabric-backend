"""2026-11-26, film round film-connect. python3 sheet.py <dir> <out.png> [cols]: contact sheet of the PNGs in <dir>, labelled."""
import sys, glob, subprocess, re, os
d, out = sys.argv[1], sys.argv[2]; cols = int(sys.argv[3]) if len(sys.argv) > 3 else 6
key = lambda p: float(re.search(r'([\d.]+)\.(png|jpg)$', os.path.basename(p).lstrip('tf_')).group(1))
fs = sorted(glob.glob(os.path.join(d, '*.png')) + glob.glob(os.path.join(d, '*.jpg')), key=key)
w = 300
args = []; [args.extend(["-i", p]) for p in fs]
lab = lambda p: os.path.basename(p).rsplit('.', 1)[0].replace(':', '')
fc = "".join(f"[{i}:v]scale={w}:-2,drawtext=text='{lab(p)}':x=6:y=6:fontsize=18:fontcolor=red[v{i}];" for i, p in enumerate(fs))
n = len(fs)
fc += "".join(f"[v{i}]" for i in range(n)) + f"xstack=inputs={n}:layout=" + "|".join(f"{'+'.join(['w0']*(i%cols)) or 0}_{'+'.join(['h0']*(i//cols)) or 0}" for i in range(n)) + ":fill=gray"
subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", fc, out], check=True)
