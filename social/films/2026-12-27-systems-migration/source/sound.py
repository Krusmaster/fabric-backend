"""2026-12-27, round FILMSYS1. The films' synthesized music and sound, no samples and no paid tool. After VIS1's
social/films/2026-12-05-vis1-source/sound.py (itself after FV5 and FV2): a soft pad with one chord per scene, a plucked
arpeggio, a light kick from the second scene on, a tap or tick at each scene's start, a low tone under the problem
scene and a chime on the end card. Scene times and cue kinds come from render.js (mode "times").
Writes a 48 kHz stereo WAV.

Usage (needs numpy):  node render.js FILM FMT times > t.json && python3 sound.py t.json sound.wav
"""
import json, sys, wave
import numpy as np

SR = 48000
CHORDS = [[48, 55, 60, 64], [45, 52, 57, 60], [53, 57, 60, 65], [55, 59, 62, 67], [48, 52, 55, 60], [53, 57, 60, 64],
          [50, 57, 62, 65], [55, 59, 62, 67]]
BEAT = 0.75   # 80 bpm


def env(x, a, d): return np.where(x < 0, 0, np.minimum(x / a, 1) * np.exp(-np.maximum(x - a, 0) / d))
def note(f): return 440 * 2 ** ((f - 69) / 12)


def make(T, cues):
    DUR = T[-1]; N = int(SR * DUR); t = np.arange(N) / SR; out = np.zeros(N)
    rng = np.random.default_rng(1); noise = rng.standard_normal(N)
    coral = [i for i, k in enumerate(cues) if k == 'low']
    for i, (a, b) in enumerate(zip(T, T[1:])):                       # pad; a minor colour under the problem scene
        m = (t >= a) & (t < b + 0.3); x = t[m] - a
        g = np.minimum(x / 0.3, 1) * np.clip((b + 0.3 - t[m]) / 0.3, 0, 1)
        ch = [45, 52, 57, 60] if i in coral else CHORDS[i % len(CHORDS)]
        for n in ch:
            f = note(n); s = np.sin(2 * np.pi * f * x) + 0.25 * np.sin(2 * np.pi * 2 * f * x) + 0.08 * np.sin(2 * np.pi * 3 * f * x)
            out[m] += 0.05 * g * s * (0.85 + 0.15 * np.sin(2 * np.pi * 0.4 * x))
    def chord_at(st):
        i = max(i for i, a in enumerate(T[:-1]) if a <= st + 1e-9)
        return [45, 52, 57, 60] if i in coral else CHORDS[i % len(CHORDS)]
    i = 0; st = 0.0
    while st < DUR - 0.6:                                            # plucked arpeggio, eighth notes
        ns = chord_at(st); n = ns[i % len(ns)] + 12; x = t - st; m = (x >= 0) & (x < 0.9)
        out[m] += 0.04 * np.sin(2 * np.pi * note(n) * x[m]) * env(x[m], 0.004, 0.22)
        st += BEAT / 2; i += 1
    st = np.ceil(T[1] / BEAT) * BEAT
    while st < T[-2]:                                                # light kick, from scene 2 to the end card
        x = t - st; m = (x >= 0) & (x < 0.4)
        out[m] += 0.24 * np.sin(2 * np.pi * (48 + 80 * np.exp(-x[m] * 30)) * x[m]) * env(x[m], 0.002, 0.08)
        h = st + BEAT / 2; x = t - h; m = (x >= 0) & (x < 0.08)
        out[m] += 0.03 * noise[m] * env(x[m], 0.001, 0.012)
        st += BEAT
    for a, kind in zip(T, cues):                                     # one cue at each scene's start
        st = a + 0.35; x = t - st
        if kind in ('tap', 'tick'):
            m = (x >= 0) & (x < 0.15)
            out[m] += (0.2 if kind == 'tap' else 0.13) * np.sin(2 * np.pi * (1200 if kind == 'tap' else 1500) * x[m]) * env(x[m], 0.001, 0.02)
        elif kind == 'low':
            m = (x >= 0) & (x < 1.2)
            out[m] += 0.45 * np.sin(2 * np.pi * (50 + 60 * np.exp(-x[m] * 9)) * x[m]) * env(x[m], 0.003, 0.3)
        elif kind == 'end':
            for k, n in enumerate([72, 79, 84]):
                y = t - (a + 0.3 + 0.07 * k); m = (y >= 0) & (y < 1.8)
                out[m] += 0.06 * np.sin(2 * np.pi * note(n) * y[m]) * env(y[m], 0.003, 0.6)
    out *= np.clip((DUR - t) / 1.6, 0, 1) * np.clip(t / 0.4, 0, 1)
    out = np.tanh(out * 1.2) / np.tanh(1.2); out /= np.max(np.abs(out)) * 1.12
    return np.stack([out * 0.96 + 0.04 * np.roll(out, 240), out * 0.96 + 0.04 * np.roll(out, -240)], 1)


if __name__ == '__main__':
    src, path = sys.argv[1:3]
    d = json.load(open(src, encoding='utf-8'))
    st = make(d['T'], d['cues'])
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((st * 32767).astype('<i2').tobytes())
