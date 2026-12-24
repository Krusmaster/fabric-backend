"""VIS1 (2026-12-05, round VIS1): the two sound tracks of a film, after FV5-VO's mix_vo.py.

  voiced: the AI voice (vo-<lang>.mp3, ElevenLabs eleven_v4, AI-generated) over the synthesized sound (sound.py).
          Each sentence is placed in its scene where timings.json says; the tempo is never changed. The sound is
          ducked 11 dB under the voice.
  silent version: the synthesized sound alone.
Both are set to -16 LUFS integrated with a true peak of at most -1.5 dBTP (ffmpeg loudnorm, two passes, linear).

Usage (needs numpy and ffmpeg):  python3 mix_vo.py <film> <lang> sound.wav vo.mp3 voiced.wav silent.wav
"""
import json, pathlib, subprocess, sys, numpy as np

SR = 48000
DUCK_DB = -11.0     # the sound under the voice
BED_DB = -5.0       # the sound against the voice where nobody speaks (loudness, before ducking)
FADE = 0.008


def decode(path, ch):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, ch).astype(np.float64)


def loudness(x):
    p = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-',
                        '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                       input=x.astype(np.float32).tobytes(), capture_output=True, check=True).stderr.decode()
    return json.loads(p[p.rindex('{'):])


def write(x, path):
    m = loudness(x)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-i', '-', '-af',
                    'loudnorm=I=-16:TP=-1.5:LRA=11:linear=true:measured_I={input_i}:measured_TP={input_tp}:'
                    'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset},'
                    'aresample={sr}'.format(sr=SR, **m), '-c:a', 'pcm_s16le', str(path)],
                   input=x.astype(np.float32).tobytes(), check=True)


def main(film, lang, sound_path, vo_path, out_vo, out_silent):
    tm = json.loads((pathlib.Path(__file__).resolve().parent / 'timings.json').read_text())[f'{film}-{lang}']
    T = tm['T']; n = int(SR * T[-1])
    music = decode(sound_path, 2)[:n]
    write(music, out_silent)
    vo = decode(vo_path, 1)[:, 0]; track = np.zeros(n); spans = []
    for v in tm['voice']:
        a, b = v['cut']; seg = vo[int(a * SR):int(b * SR)].copy(); f = int(FADE * SR)
        seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
        s = int(v['at'] * SR); track[s:s + len(seg)] += seg
        assert T[v['scene'] - 1] < v['at'] and v['to'] <= T[v['scene']], v     # each sentence inside its own scene
        spans.append((v['at'], v['to']))
    g = np.zeros(n); t = np.arange(n) / SR
    for a, b in spans:                    # 0.1 s down before the voice, 0.3 s back up after it
        g = np.maximum(g, np.clip((t - (a - 0.25)) / 0.1, 0, 1) * np.clip(((b + 0.2) + 0.3 - t) / 0.3, 0, 1))
    vo2 = np.stack([track, track], 1)
    lv, lm = float(loudness(vo2)['input_i']), float(loudness(music)['input_i'])
    music = music * 10 ** ((lv + BED_DB - lm) / 20)
    write(vo2 + music * (10 ** (DUCK_DB * g / 20))[:, None], out_vo)


if __name__ == '__main__':
    main(*sys.argv[1:7])
