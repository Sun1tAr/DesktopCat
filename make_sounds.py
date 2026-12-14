"""Offline sound authoring tool (numpy). All generated WAVs ship in the ZIP."""
from pathlib import Path
import numpy as np, wave, json
from voice import PHONEMES, PHRASES
ROOT=Path(__file__).parent; OUT=ROOT/'assets'/'sounds'; OUT.mkdir(parents=True,exist_ok=True)
R=22050; rng=np.random.default_rng(42); manifest={}
def time(d): return np.arange(max(1,int(d*R)))/R
def env(t,attack=.025,release=.06):return np.minimum(1,t/attack)*np.minimum(1,(t[-1]-t)/release).clip(0,1)
def tone(t,f):return np.sin(2*np.pi*f*t)
def noise(t):return rng.uniform(-1,1,len(t))
def smooth(n,k):return np.convolve(n,np.ones(k)/k,mode='same')
def vocal(token,variant=0,emotion=.5):
    vowel={'MA':(730,1200),'ME':(480,2100),'MR':(350,800),'MRA':(700,1300),'MAU':(560,1100),'PRR':(300,750),'HRR':(450,850),'MPF':(380,850),'MIP':(380,2450),'KRR':(420,1050),'MRO':(420,900),'NYA':(850,1650),'MRE':(500,1800),'HMM':(300,850),'CHIRP':(900,2600),'RR':(350,800),'MOW':(500,1000),'MU':(310,820),'HA':(800,1500),'PFF':(600,1800)}
    f1,f2=vowel[token]; dur={'MA':.17,'ME':.24,'MR':.32,'MRA':.25,'MAU':.40,'PRR':.50,'HRR':.40,'MPF':.19,'MIP':.16,'KRR':.23,'MRO':.32,'NYA':.24,'MRE':.27,'HMM':.45,'CHIRP':.12,'RR':.48,'MOW':.57,'MU':.38,'HA':.16,'PFF':.18}[token]*rng.uniform(.90,1.12)
    t=time(dur); u=t/dur; f0=(250+85*emotion)*rng.uniform(.85,1.13); f0*=.58 if token in ('MR','HRR','RR','HMM','PRR') else 1
    contour=1+.22*np.sin(np.pi*u)+(.26*u if token in ('ME','MRE','MIP','CHIRP') else -.24*u)+.045*np.sin(2*np.pi*7*t)
    pitch=f0*contour; phase=2*np.pi*np.cumsum(pitch)/R; out=np.zeros(len(t))
    for h in range(1,16):
        hz=h*pitch; weight=(.17+np.exp(-((hz-f1)/300)**2)+.55*np.exp(-((hz-f2)/450)**2))/(h**.65); out+=weight*np.sin(h*phase)
    nasal=np.minimum(1,u*7); out*=.45+.55*nasal
    if token in ('MR','PRR','HRR','RR','KRR'):out*=.55+.45*tone(t,26); out+=.3*smooth(noise(t),6)
    if token in ('PFF','MPF','HRR'):out=.40*out+1.1*smooth(noise(t),4)
    return out*env(t,.018,.045)
def phrase(key):
    emotion=.9 if key in ('ignored','angry','argue','scold','rage_voice','impatient') else .35 if key in ('sad','tired','sleepy','think') else .55
    parts=[]
    for token in PHRASES[key].split():parts.extend([vocal(token,emotion=emotion),np.zeros(int(R*rng.uniform(.025,.09)))])
    return np.concatenate(parts)
def sfx(key):
    if key=='rage':
        t=time(4.5); u=t/t[-1]; rum=.6*tone(t,55)+.35*tone(t,58)+.3*tone(t,82.4); choir=sum(tone(t,f)*(1+.15*tone(t,3.2+i)) for i,f in enumerate((110,130.81,164.81,196,233.08)))*.12; fire=smooth(noise(t),4)*(.3+.7*u); 
        cat=vocal('HRR',emotion=.95);cat=np.interp(np.linspace(0,len(cat)-1,int(len(cat)*1.8)),np.arange(len(cat)),cat);layer=np.zeros(len(t));start=int(2.5*R);layer[start:start+len(cat)]=cat*.45
        return (rum+choir+fire+layer)*env(t,1.7,.7)*(.25+.75*u)
    if key.startswith('purr') or key=='snore':
        t=time(2.4); return (tone(t,47)+.4*tone(t,94)+.5*smooth(noise(t),12))*(.55+.45*tone(t,25 if key!='snore' else 1.1))*env(t,.2,.3)
    if key in ('meow','chirp','hiss','growl','yawn','trill','squeak','sniff','chatter','murmur'):
        return vocal({'meow':'MAU','chirp':'CHIRP','hiss':'PFF','growl':'HRR','yawn':'MOW','trill':'MRA','squeak':'MIP','sniff':'MPF','chatter':'KRR','murmur':'MR'}[key])
    if key in ('fanfare','dramatic','angel','violin','verdict','bell','error_beep','spy','success','drumroll','thunder','fire','whisper','impact'):
        t=time(1.1 if key not in ('fire','thunder') else 2.0); u=t/t[-1]; fs={'fanfare':(392,523,659),'dramatic':(110,116,165),'angel':(261,329,392),'violin':(220,277,330),'bell':(880,1320,2200),'error_beep':(220,233),'spy':(110,165,196),'success':(440,554,659)}.get(key,(65,98))
        if key in ('fire','thunder','whisper','drumroll','impact','verdict'):return (smooth(noise(t),9)*2+tone(t,fs[0])*.25)*env(t,.04,.5)*(np.exp(-u*2) if key!='fire' else 1)
        return sum(tone(t,f)*(.5+.5*np.sin(np.pi*u)) for f in fs)*env(t,.08,.35)
    # Foley: distinct time patterns and resonances for desk objects and footsteps.
    count={'typing':8,'pages':2,'pencil':6,'slurp':3,'scratch':7,'paw':1,'runstep':4,'jump':2,'land':1,'box':3,'yarn':3,'tap':2,'cup':1,'paper':4,'claws':5,'chair':3,'stamp':1,'drop':2,'book_close':1,'stretch':2,'roll':3,'groom':4}.get(key,2)
    freq={'typing':1050,'pages':1900,'pencil':1300,'slurp':260,'scratch':950,'paw':110,'runstep':150,'jump':280,'land':90,'box':250,'yarn':420,'tap':850,'cup':1500,'paper':1700,'claws':1800,'chair':160,'stamp':100,'drop':430,'book_close':140,'stretch':310,'roll':230,'groom':600}.get(key,350)
    t=time(.12*count+.18); a=np.zeros(len(t));
    for i in range(count):
        st=int((.025+i*.105+rng.uniform(0,.015))*R); seg=time(.10); z=(.5*tone(seg,freq*rng.uniform(.85,1.12))+.8*smooth(noise(seg),max(2,int(3000/freq))))*np.exp(-seg*40)*env(seg,.004,.03); a[st:st+len(z)]+=z
    return a

def write(key,idx,a):
    name=f'{key}_{idx:02d}.wav'; a=np.asarray(a); peak=max(1e-8,np.max(np.abs(a))); a=(a/peak*.69*32767).astype('<i2')
    with wave.open(str(OUT/name),'wb') as f:f.setparams((1,2,R,0,'NONE','not compressed')); f.writeframes(a.tobytes())
    manifest.setdefault(key,[]).append(name)
def main():
    for p in PHONEMES:write('phoneme_'+p.lower(),1,vocal(p))
    for k in PHRASES:
        for i in range(1,3):write(k,i,phrase(k))
    natural=['meow','chirp','hiss','growl','yawn','trill','squeak','sniff','chatter','murmur','snore','purr','purr_deep','purr_happy','purr_sleep']
    foley=['typing','pages','pencil','slurp','scratch','paw','runstep','jump','land','box','yarn','tap','cup','paper','claws','chair','stamp','drop','book_close','stretch','roll','groom']
    effects=['rage','fanfare','dramatic','angel','violin','verdict','bell','error_beep','spy','success','drumroll','thunder','fire','whisper','impact']
    for k in natural+foley+effects:write(k,1,sfx(k))
    # 175 actual replaceable samples; additional variants for common vocalizations.
    for k in (natural+foley+effects)[:23]:write(k,2,sfx(k))
    assert sum(map(len,manifest.values()))==175
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
if __name__=='__main__':main()
