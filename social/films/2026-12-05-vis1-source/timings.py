"""VIS1 (2026-12-05, round VIS1): works out each film's scene times from its voice file and writes timings.json.

For each film and language: the voice (../2026-12-05-vis1-<film>-<lang>/vo-<lang>.mp3) is cut into one piece per scene
at the quietest 20 ms between two sentences (searched around the word times in spans.json), and silence at both ends
of a piece is trimmed. A scene lasts at least MIN seconds, and longer when its sentence needs it: the voice starts
LEAD seconds into the scene and the scene goes on for at least TAIL seconds after it. The tempo is never changed.
The silent version uses the same scene times, so both versions share one picture.

Usage (needs numpy and ffmpeg):  python3 timings.py
"""
import json, subprocess, pathlib, numpy as np

HERE = pathlib.Path(__file__).resolve().parent
SR = 48000
LEAD, TAIL = 0.35, 0.6
MIN = {'vision': [3.2, 4.0, 6.0, 5.0, 3.0, 5.6, 4.4],      # the last scene is the end card, without voice
       'why': [3.2, 3.8, 6.4, 4.4, 6.0, 3.4, 4.4],
       'open': [4.4, 4.4, 5.0, 5.4, 4.2, 4.4, 4.4]}        # scene 6 ("exists today") has no voice either


def decode(path, ch=1):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).astype(np.float64)


def rms(x, w=int(0.02 * SR)):
    c = np.cumsum(np.concatenate([[0], x * x]))
    return np.sqrt((c[w:] - c[:-w]) / w)


def pieces(vo, spans):
    r = rms(vo); cuts = [0.0]
    for (a0, b0), (a1, b1) in zip(spans, spans[1:]):
        lo, hi = int(max(b0 - 0.10, 0) * SR), int(min(a1 + 0.10, len(r) / SR) * SR)
        cuts.append((lo + int(np.argmin(r[lo:hi])) + int(0.01 * SR)) / SR)
    cuts.append(len(vo) / SR)
    thr = 10 ** (-42 / 20) * np.max(r); out = []
    for a, b in zip(cuts, cuts[1:]):
        seg = r[int(a * SR):max(int(b * SR) - int(0.02 * SR), int(a * SR) + 1)]
        loud = np.nonzero(seg > thr)[0]
        out.append([round(a + max(loud[0] / SR - 0.03, 0), 3), round(min(a + loud[-1] / SR + 0.07, b), 3)])
    return out


def main():
    spans = json.loads((HERE / 'spans.json').read_text())
    res = {}
    for key, sp in spans.items():
        if key.startswith('_'):
            continue
        film, lang = key.split('-')
        vo = decode(HERE.parent / f'2026-12-05-vis1-{film}-{lang}' / f'vo-{lang}.mp3')[:, 0]
        ps = pieces(vo, sp); T = [0.0]; voice = []
        for i, m in enumerate(MIN[film]):
            d = m
            if i < len(ps):
                n = ps[i][1] - ps[i][0]
                d = max(m, np.ceil((LEAD + n + TAIL) * 10) / 10)
                voice.append({'scene': i + 1, 'at': round(T[-1] + LEAD, 3), 'to': round(T[-1] + LEAD + n, 3), 'cut': ps[i]})
            T.append(round(T[-1] + d, 1))
        res[key] = {'T': T, 'voice': voice}
        print(key, 'length', T[-1], 'voice', round(sum(v['to'] - v['at'] for v in voice), 1), T)
    (HERE / 'timings.json').write_text(json.dumps(res, indent=1) + '\n')


if __name__ == '__main__':
    main()
