"""FV5-CH 'Kafipause' (2026-12-05, round FV5-VO): mixes the AI voiceover (vo-ch.mp3, ElevenLabs eleven_v4, library
voice "Lea Voss", synthetic; no real person is imitated) over the film's synthesized sound (sound.py).

Each sentence of the voice is cut out at its pauses (found with ffmpeg silencedetect, -40 dB, pauses >= 0.15 s) and
placed in its scene, shortly after the scene starts. Pauses inside a sentence are shortened where the sentence is
longer than the room in its scene; the tempo is never changed. The sound is ducked 11 dB under the voice, and the
whole mix is set to -16 LUFS integrated with a true peak of at most -1.5 dBFS (ffmpeg loudnorm, two passes, linear).

Usage (needs numpy and ffmpeg):  python3 mix_vo.py sound.wav vo-ch.mp3 mix.wav
"""
import json, subprocess, sys, numpy as np

SR = 48000
DUR = 35.5
T = [0, 3.6, 7.0, 11.4, 17.2, 22.6, 26.0, 31.0, 35.5]   # scene starts, as in film.html
DUCK_DB = -11.0          # the sound under the voice
BED_DB = -4.0            # the sound against the voice where nobody speaks (loudness, before ducking)
# sentence: (scene, voice onset on the film in s, longest pause kept inside it in s, pieces in vo-ch.mp3 in s)
SENTENCES = [
    (1, 0.25, None, [(0.02, 2.72)]),                                    # Welchem Kunden wurde welcher Termin zugesagt?
    (2, 3.85, None, [(3.23, 5.74)]),                                    # Kunden und Aufträge liegen schon in Fabric.
    (3, 7.25, None, [(5.98, 8.60)]),                                    # Fragen Sie einfach nach einem Power-BI-Bericht.
    (4, 11.65, None, [(9.02, 12.68)]),                                  # Krusgraph findet die Tabellen und prüft ...
    (5, 17.35, 0.22, [(13.17, 14.57), (14.92, 16.29), (16.65, 18.63)]),  # Zuerst ein Probelauf: ... sagen Ja.
    (6, 22.85, None, [(19.08, 19.40), (19.84, 20.65)]),                 # Dann: Kafipause.
    (7, 26.12, 0.20, [(21.57, 22.07), (22.40, 23.04), (23.36, 26.85)]),  # Zurück. Fertig. Pipeline, ... verglichen.
    (8, 31.70, None, [(27.20, 28.52), (28.89, 29.56)]),                 # Gerade genug Klicks. Gäbig.  ("Gäbig." with the word on screen)
]
PRE, POST, FADE = 0.04, 0.08, 0.01


def decode(path, ch):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).astype(np.float64)


def loudness(x):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ac', str(x.shape[1]), '-ar', str(SR), '-i', '-',
                        '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       input=x.astype(np.float32).tobytes(), capture_output=True, check=True).stderr.decode()
    return json.loads(p[p.rindex('{'):])


def place(vo):
    track = np.zeros(int(SR * DUR)); spans = []
    for k, (sc, onset, cap, pieces) in enumerate(SENTENCES):
        t = onset
        for i, (a, b) in enumerate(pieces):
            if i:
                gap = a - pieces[i - 1][1]
                t += min(gap, cap) if cap else gap
            a0 = max(a - PRE, 0)
            seg = vo[int(a0 * SR):int((b + POST) * SR)].copy()
            f = int(FADE * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
            s = int((t - (a - a0)) * SR); track[s:s + len(seg)] += seg
            t += b - a
        end = t
        # each sentence starts in its scene and ends before the next one, or at most 0.3 s into it
        assert T[sc - 1] < onset and end <= T[sc] + 0.3, (sc, onset, end)
        assert not spans or spans[-1][1] < onset, (sc, onset)
        spans.append((onset, end))
        print(f'scene {sc}: {onset:.2f}-{end:.2f} s (scene {T[sc-1]:.1f}-{T[sc]:.1f} s)', file=sys.stderr)
    return track, spans


def duck(spans, n):
    g = np.zeros(n); t = np.arange(n) / SR
    for a, b in spans:                    # 0.1 s down before the voice, 0.3 s back up after it
        g = np.maximum(g, np.clip((t - (a - 0.25)) / 0.1, 0, 1) * np.clip(((b + 0.2) + 0.3 - t) / 0.3, 0, 1))
    return 10 ** (DUCK_DB * g / 20)


def main(sound_path, vo_path, out_path):
    music = decode(sound_path, 2)[:int(SR * DUR)]
    vo, spans = place(decode(vo_path, 1)[:, 0])
    vo = np.stack([vo, vo], 1)
    lv, lm = float(loudness(vo)['input_i']), float(loudness(music)['input_i'])
    music *= 10 ** ((lv + BED_DB - lm) / 20)
    mix = vo + music * duck(spans, len(music))[:, None]
    m = loudness(mix)
    p = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', '-af',
                        'loudnorm=I=-16:TP=-1.5:LRA=11:linear=true:measured_I={input_i}:measured_TP={input_tp}:'
                        'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset},'
                        'aresample={sr}'.format(sr=SR, **m), '-c:a', 'pcm_s16le', out_path],
                       input=mix.astype(np.float32).tobytes(), check=True)
    print('written', out_path, file=sys.stderr)


if __name__ == '__main__':
    main(*sys.argv[1:4])
