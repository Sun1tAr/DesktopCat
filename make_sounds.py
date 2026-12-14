"""Recreate the bundled synthetic cat-like sounds using only stdlib."""
import math, random, wave, struct
from pathlib import Path
RATE=22050
OUT=Path(__file__).resolve().parent/'assets'; OUT.mkdir(exist_ok=True)

def make(name,duration,kind):
    rng=random.Random(42); phase=0; samples=[]; smooth=0
    for i in range(round(RATE*duration)):
        t=i/RATE; u=t/duration
        env=min(1,t/.09,(duration-t)/.15)
        if kind=='purr':
            smooth=.82*smooth+.18*rng.uniform(-1,1)
            pulse=(.5+.5*math.sin(2*math.pi*27*t))**1.7
            breath=.67+.33*math.sin(2*math.pi*.66*t)
            y=(.38*math.sin(2*math.pi*54*t)+.18*math.sin(2*math.pi*81*t)+.48*smooth)*pulse*breath
        else:
            if kind=='meow': f=380+230*math.sin(math.pi*u)-170*u
            else: f=720+350*math.sin(math.pi*u)-200*u
            f+=13*math.sin(2*math.pi*8*t); phase+=2*math.pi*f/RATE
            y=.49*math.sin(phase)+.20*math.sin(2*phase)+.12*math.sin(3*phase)+.045*rng.uniform(-1,1)
            if kind=='chirp': y*=.4+.6*(.5+.5*math.sin(2*math.pi*12*t))
        samples.append(round(32767*.7*max(0,env)*y))
    with wave.open(str(OUT/(name+'.wav')),'wb') as w:
        w.setparams((1,2,RATE,0,'NONE','not compressed')); w.writeframes(struct.pack('<'+'h'*len(samples),*samples))

if __name__=='__main__':
    make('purr',3.3,'purr'); make('meow',.82,'meow'); make('chirp',.42,'chirp')
