"""FV5-DE 'Kaffeepause' (2026-12-05, round FV5-DE): FV5's synthesized sound (2026-12-05-fv5-fika/source/sound.py, PR #309),
no samples, with a 1.0 s soft pad under the title card first; every cue after it is FV5's, shifted by OFF. Writes
sound.wav (48 kHz, stereo)."""
import numpy as np, wave, sys
OFF=1.0                                         # the title card, as in film.html
SR=48000; DUR=OFF+35.5; N=int(SR*DUR); t=np.arange(N)/SR-OFF   # t is the film time after the title card
T=[0,3.6,7.0,11.4,17.2,22.6,26.0,31.0,35.5]   # scene starts, as in film.html
BEAT=0.65                                       # about 92 bpm
def env(x,a,d): return np.where(x<0,0,np.minimum(x/a,1)*np.exp(-np.maximum(x-a,0)/d))
def note(f): return 440*2**((f-69)/12)
out=np.zeros(N)
# chord pad per scene: Am, F, C, G, Am, F, Cmaj7 (Kaffeepause), C (back), F -> C (end)
chords=[(-OFF,T[1],[57,60,64]),(T[1],T[2],[53,57,60]),(T[2],T[3],[48,55,60,64]),(T[3],T[4],[55,59,62]),
        (T[4],T[5],[57,60,64,69]),(T[5],T[6],[48,52,55,59]),(T[6],T[7],[48,52,55,60,64]),(T[7],33.4,[53,57,60,65]),
        (33.4,T[8],[48,55,60,64])]
for a,b,ns in chords:
    m=(t>=a)&(t<b+0.3); x=t[m]-a
    g=np.minimum(x/0.25,1)*np.clip((b+0.3-t[m])/0.3,0,1)
    for n in ns:
        f=note(n); s=np.sin(2*np.pi*f*x)+0.3*np.sin(2*np.pi*2*f*x)+0.12*np.sin(2*np.pi*3*f*x)
        out[m]+=0.045*g*s*(0.8+0.2*np.sin(2*np.pi*0.5*x))
def chord_at(st): return next(c[2] for c in chords if c[0]<=st<c[1]+1e-9)
# plucked arpeggio from scene 3, eighth notes; slower and softer in the Kaffeepause scene
i=0; st=T[2]
while st<T[8]-0.4:
    fika=T[5]<=st<T[6]
    if not (T[6]-0.15<st<T[6]+0.2):
        ns=chord_at(st); n=ns[i%len(ns)]+12; x=t-st; m=(x>=0)&(x<0.8)
        out[m]+=(0.035 if fika else 0.06)*np.sin(2*np.pi*note(n)*x[m])*env(x[m],0.004,0.3 if fika else 0.18)
    st+=BEAT if fika else BEAT/2; i+=1
# kick on beats from scene 3 (none in the Kaffeepause scene), hats from scene 4, louder after "Zurück."
rng=np.random.default_rng(1); noise=rng.standard_normal(N)
st=T[2]
while st<T[8]-1.2:
    if not (T[5]<=st<T[6]):
        x=t-st; m=(x>=0)&(x<0.4); k=0.55 if st>=T[6] else 0.35
        out[m]+=k*np.sin(2*np.pi*(50+90*np.exp(-x[m]*30))*x[m])*env(x[m],0.002,0.09)
        if st>=T[3]:
            h=st+BEAT/2; x=t-h; m=(x>=0)&(x<0.08)
            out[m]+=0.08*noise[m]*env(x[m],0.001,0.015)
    st+=BEAT
# taps: send, the three ticks of scene 4, "Yes, build", the three ticks of scene 7
taps=[(10.45,1200)]+[(15.0+0.5*i,1500) for i in range(3)]+[(21.1,1200)]+[(27.4+0.3*i,1500) for i in range(3)]
for st,f in taps:
    x=t-st; m=(x>=0)&(x<0.15)
    out[m]+=0.25*np.sin(2*np.pi*f*x[m])*env(x[m],0.001,0.02)
# typing ticks while the request is typed (8.0 to 10.1 s)
for k in range(30):
    st=8.0+k*0.07; x=t-st; m=(x>=0)&(x<0.03)
    out[m]+=0.05*noise[m]*env(x[m],0.0005,0.006)
# a cup clink at the Kaffeepause (two bell partials)
for st in (23.0,23.18):
    x=t-st; m=(x>=0)&(x<1.2)
    out[m]+=0.12*(np.sin(2*np.pi*2350*x[m])+0.6*np.sin(2*np.pi*3720*x[m]))*env(x[m],0.001,0.25)
# whoosh into a low boom at "Back. Done."
x=t-T[6]; m=(x>=0)&(x<1.6)
out[m]+=0.9*np.sin(2*np.pi*(45+110*np.exp(-x[m]*9))*x[m])*env(x[m],0.003,0.35)
w=(t>T[6]-0.8)&(t<T[6]); x=t[w]-(T[6]-0.8)
out[w]+=0.12*noise[w]*(x/0.8)**2
# a soft chime on "Passt." (33.4 s after the title card)
for k,n in enumerate([72,76,79]):
    x=t-(33.4+0.06*k); m=(x>=0)&(x<1.5)
    out[m]+=0.07*np.sin(2*np.pi*note(n)*x[m])*env(x[m],0.003,0.5)
# master: fade in and out, soft clip, normalise
out*=np.clip((T[8]-t)/1.6,0,1)*np.clip((t+OFF)/0.4,0,1)
out=np.tanh(out*1.2)/np.tanh(1.2)
out/=np.max(np.abs(out))*1.05
st=np.stack([out,out],1)
st[:,0]=out*0.96+0.04*np.roll(out,240); st[:,1]=out*0.96+0.04*np.roll(out,-240)
with wave.open(sys.argv[1] if len(sys.argv)>1 else 'sound.wav','wb') as wf:
    wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
    wf.writeframes((st*32767).astype('<i2').tobytes())
