"""FV5-DE 'Kaffeepause' (2026-12-05, round FV5-VO): mixes the AI voiceover (vo-de.mp3, ElevenLabs eleven_v4, library
voice "Bertil", a Swedish narrator voice reading the German with a Swedish accent on purpose; synthetic, no real person
is imitated) over the film's synthesized sound (sound.py). The same method as FV5-CH's mix_vo.py.

Each sentence of the voice is cut out at its pauses (found with ffmpeg silencedetect, -40 dB, pauses >= 0.15 s) and
placed in its scene, shortly after the scene starts; the voice starts after the 1.0 s title card. Pauses inside a
sentence are shortened where the sentence is longer than the room in its scene; the tempo is never changed. The sound
is ducked 11 dB under the voice, and the whole mix is set to -16 LUFS integrated with a true peak of at most -1.5 dBFS
(ffmpeg loudnorm, two passes, linear).

Usage (needs numpy and ffmpeg):  python3 mix_vo.py sound.wav vo-de.mp3 mix.wav
"""
import json, subprocess, sys, numpy as np

SR = 48000
OFF = 1.0                # the title card, as in film.html
DUR = OFF + 35.5
T = [OFF + x for x in (0, 3.6, 7.0, 11.4, 17.2, 22.6, 26.0, 31.0, 35.5)]   # scene starts on the film, as in film.html
DUCK_DB = -11.0          # the sound under the voice
BED_DB = -4.0            # the sound against the voice where nobody speaks (loudness, before ducking)
# sentence: (scene, voice onset on the film in s, longest pause kept inside it in s, pieces in vo-de.mp3 in s)
SENTENCES = [
    (1, 1.25, None, [(0.04, 2.97)]),                                    # Welchem Kunden wurde welcher Liefertermin zugesagt?
    (2, 4.85, None, [(3.51, 5.81)]),                                    # Kunden und Auftraege liegen schon in Fabric.
    (3, 8.25, None, [(6.16, 8.57)]),                                    # Fragen Sie einfach nach einem Power-BI-Bericht.
    (4, 12.65, None, [(9.02, 12.53)]),                                  # Krusgraph findet die Tabellen und prueft ...
    (5, 18.45, 0.25, [(13.02, 14.25), (14.60, 15.89), (16.27, 18.20)]),  # Zuerst ein Probelauf: ... sagen Ja.
    (6, 23.85, None, [(18.65, 18.93), (19.35, 20.10)]),                 # Dann: Kaffeepause.
    (7, 27.20, 0.22, [(21.29, 21.70), (22.03, 22.55), (22.97, 26.15)]),  # Zurueck. Fertig. Pipeline, ... verglichen.
    (8, 32.62, None, [(26.52, 27.92), (28.30, 28.80)]),                 # Nicht mehr Klicks als noetig. Passt.  ("Passt." with the word on screen)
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
