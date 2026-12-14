"""Pure Python runtime: assemble a new cat utterance from replaceable WAV phonemes."""
import wave, random, math, sys, array, json
from pathlib import Path
PHONEMES=('MA','ME','MR','MRA','MAU','PRR','HRR','MPF','MIP','KRR','MRO','NYA','MRE','HMM','CHIRP','RR','MOW','MU','HA','PFF')
PHRASES={
 'greet':'MR MAU','attention':'ME ME MAU','ignored':'MA MA MA MA MA','annoyed':'MR MA MAU','disagree':'HMM MAU','approve':'MR MR','doubt':'MR MRE','think':'HMM MR HMM','idea':'MIP MA','explain':'MRA MAU MR MA MOW','argue':'MAU MA MA HRR MAU','impatient':'MA MA MA','sarcasm':'MAU HMM MPF','sad':'MOW MU','judging':'MR MPF','smug':'HMM PRR','laugh':'MR HA HA HA','suspect':'MR ME','offended':'MPF PFF','surprise':'MRE MA','happy':'PRR NYA MAU','shy':'MIP MU','tired':'MOW MR','affection':'MU PRR','win':'MRA MAU','triumph':'MRA RR MRA MAU','confused':'ME MIP MRE','bored':'HMM MOW','angry':'HRR MRA MA MA','rage_voice':'RR HRR MRA MAU','gossip':'MRA ME MR MAU','meeting':'MA MRA MAU MR MA','scold':'MA MAU MA MA HRR','inspect':'MR HMM ME','error':'MRE MAU','curious':'CHIRP ME','sleepy':'MU MR','sigh':'PFF MOW','proud':'MRA PRR','wait':'MA ME MA'}

def valid_phonemes(value):
    if not isinstance(value,list): return []
    return [x for x in value[:10] if isinstance(x,str) and x in PHONEMES]

def build_utterance(phonemes, root, destination, speed=1., intensity=.5):
    phonemes=valid_phonemes(phonemes) or ['MR','MAU']; root=Path(root); destination=Path(destination)
    speed=max(.65,min(1.5,float(speed))); intensity=max(0.,min(1.,float(intensity)))
    samples=array.array('h'); rate=22050
    for token in phonemes:
        with wave.open(str(root/f'phoneme_{token.lower()}_01.wav'),'rb') as f:
            if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,rate): raise ValueError('Phoneme must be mono PCM16 22050 Hz')
            raw=array.array('h'); raw.frombytes(f.readframes(f.getnframes()))
            if sys.byteorder!='little': raw.byteswap()
        ratio=speed*random.uniform(.91,1.09)*(1+.12*intensity)
        n=max(1,int(len(raw)/ratio)); gain=.65+.35*intensity
        for i in range(n):
            pos=min(len(raw)-1,i*ratio); j=int(pos); v=raw[j]+(raw[min(j+1,len(raw)-1)]-raw[j])*(pos-j)
            samples.append(int(max(-32767,min(32767,v*gain))))
        samples.extend([0]*int(rate*random.uniform(.025,.11)/speed))
    if sys.byteorder!='little': samples.byteswap()
    destination.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(destination),'wb') as f: f.setparams((1,2,rate,0,'NONE','not compressed')); f.writeframes(samples.tobytes())
    return destination
