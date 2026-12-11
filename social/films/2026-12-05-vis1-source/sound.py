"""VIS1 (2026-12-05, round VIS1): the films' synthesized sound, no samples. FV5's instruments (PR #309, from FV2's
few-taps/source/sound.py, PR #158), made calmer for the white theme: a soft pad with one chord per scene, a plucked
arpeggio, a light kick from scene 2 on, taps and ticks at the film's cues and a chime on the end card.
Scene times come from timings.json. Writes a 48 kHz stereo WAV.

Usage (needs numpy):  python3 sound.py <vision|why|open> <de|ch|dk> sound.wav
"""
import json, pathlib, sys, wave, numpy as np

SR = 48000
# cues: (scene index from 0, seconds into the scene, kind), as the picture in film.html
CUES = {'vision': [(0, 2.0, 'tap'), (2, 2.5, 'tick'), (2, 4.2, 'tick'), (4, 1.2, 'tap'), (5, .8, 'tick'), (5, 1.5, 'tick'),
                   (5, 2.2, 'tick'), (5, 3.2, 'chime')],
        'why': [(0, 1.2, 'tick'), (2, 2.5, 'low'), (3, 1.1, 'low'), (4, 2.8, 'tick'), (5, 1.5, 'tap'), (5, 1.9, 'tick')],
        'open': [(1, 1.2, 'tick'), (1, 2.0, 'tick'), (4, 1.2, 'low'), (5, .7, 'tick'), (5, 1.25, 'tick'), (5, 1.8, 'tick'),
                 (5, 2.35, 'tick')]}
CHORDS = [[48, 55, 60, 64], [53, 57, 60, 65], [57, 60, 64, 69], [55, 59, 62, 67], [53, 57, 60, 64], [48, 52, 55, 60],
          [53, 57, 60, 65], [48, 55, 60, 64]]
BEAT = 0.75   # 80 bpm


def env(x, a, d): return np.where(x < 0, 0, np.minimum(x / a, 1) * np.exp(-np.maximum(x - a, 0) / d))
def note(f): return 440 * 2 ** ((f - 69) / 12)


def make(film, T):
    DUR = T[-1]; N = int(SR * DUR); t = np.arange(N) / SR; out = np.zeros(N)
    rng = np.random.default_rng(1); noise = rng.standard_normal(N)
    for i, (a, b) in enumerate(zip(T, T[1:])):                       # pad
        m = (t >= a) & (t < b + 0.3); x = t[m] - a
        g = np.minimum(x / 0.3, 1) * np.clip((b + 0.3 - t[m]) / 0.3, 0, 1)
        for n in CHORDS[i % len(CHORDS)]:
            f = note(n); s = np.sin(2 * np.pi * f * x) + 0.25 * np.sin(2 * np.pi * 2 * f * x) + 0.08 * np.sin(2 * np.pi * 3 * f * x)
            out[m] += 0.05 * g * s * (0.85 + 0.15 * np.sin(2 * np.pi * 0.4 * x))
    def chord_at(st): return CHORDS[max(i for i, a in enumerate(T[:-1]) if a <= st + 1e-9) % len(CHORDS)]
    i = 0; st = 0.0
    while st < DUR - 0.6:                                            # plucked arpeggio, eighth notes
        ns = chord_at(st); n = ns[i % len(ns)] + 12; x = t - st; m = (x >= 0) & (x < 0.9)
        out[m] += 0.045 * np.sin(2 * np.pi * note(n) * x[m]) * env(x[m], 0.004, 0.22)
        st += BEAT / 2; i += 1
    st = np.ceil(T[1] / BEAT) * BEAT
    while st < T[-2]:                                                # light kick on the beat, from scene 2 to the end card
        x = t - st; m = (x >= 0) & (x < 0.4)
        out[m] += 0.28 * np.sin(2 * np.pi * (48 + 80 * np.exp(-x[m] * 30)) * x[m]) * env(x[m], 0.002, 0.08)
        h = st + BEAT / 2; x = t - h; m = (x >= 0) & (x < 0.08)
        out[m] += 0.035 * noise[m] * env(x[m], 0.001, 0.012)
        st += BEAT
    for sc, at, kind in CUES[film]:
        st = T[sc] + at; x = t - st
        if kind in ('tap', 'tick'):
            m = (x >= 0) & (x < 0.15)
            out[m] += (0.22 if kind == 'tap' else 0.16) * np.sin(2 * np.pi * (1200 if kind == 'tap' else 1500) * x[m]) * env(x[m], 0.001, 0.02)
        elif kind == 'low':
            m = (x >= 0) & (x < 1.2)
            out[m] += 0.5 * np.sin(2 * np.pi * (50 + 60 * np.exp(-x[m] * 9)) * x[m]) * env(x[m], 0.003, 0.3)
        else:
            for k, n in enumerate([72, 76, 79]):
                y = t - (st + 0.06 * k); m = (y >= 0) & (y < 1.5)
                out[m] += 0.06 * np.sin(2 * np.pi * note(n) * y[m]) * env(y[m], 0.003, 0.5)
    for k, n in enumerate([72, 79, 84]):                             # the end card
        y = t - (T[-2] + 0.3 + 0.07 * k); m = (y >= 0) & (y < 1.8)
        out[m] += 0.06 * np.sin(2 * np.pi * note(n) * y[m]) * env(y[m], 0.003, 0.6)
    out *= np.clip((DUR - t) / 1.6, 0, 1) * np.clip(t / 0.4, 0, 1)
    out = np.tanh(out * 1.2) / np.tanh(1.2); out /= np.max(np.abs(out)) * 1.05
    return np.stack([out * 0.96 + 0.04 * np.roll(out, 240), out * 0.96 + 0.04 * np.roll(out, -240)], 1)


if __name__ == '__main__':
    film, lang, path = sys.argv[1:4]
    T = json.loads((pathlib.Path(__file__).resolve().parent / 'timings.json').read_text())[f'{film}-{lang}']['T']
    st = make(film, T)
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((st * 32767).astype('<i2').tobytes())
