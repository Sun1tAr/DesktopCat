"""Local personality state. No model or OS calls needed for ordinary behavior."""
from dataclasses import dataclass
import random, math
EMOTIONS={'neutral':'idle','skeptic':'skeptic','happy':'happy','surprise':'surprise','sad':'sad','smug':'smug','angry':'angry','think':'think','proud':'proud','confused':'confused','shy':'shy','bored':'bored','laugh':'laugh','tired':'yawn','judge':'judge','affection':'purr','wait':'wait'}
PROPS={'laptop':'typing','book':'pages','coffee':'slurp','notes':'pencil','box':'box','play':'yarn','scratch':'scratch','groom':'groom','stretch':'stretch','roll':'roll','jump':'jump','peek':'curious'}
DIRS=('S','SE','E','NE','N','NW','W','SW')
def direction(dx,dy,previous='S'):
    if abs(dx)+abs(dy)<.01:return previous
    return DIRS[round(math.atan2(dx,dy)/(math.pi/4))%8]
def clamp(x):return max(0.,min(100.,x))
@dataclass
class Needs:
    energy:float=80.; boredom:float=35.; affection:float=55.; mood:float=75.; anger:float=0.
    def tick(self,dt,state):
        self.energy=clamp(self.energy+dt*(.9 if state=='sleep' else -.045 if state not in ('run','play') else -.24))
        self.boredom=clamp(self.boredom+dt*(.12 if state in ('idle','wait','sleep') else -.22))
        self.affection=clamp(self.affection-dt*.017); self.anger=clamp(self.anger-dt*.17)
        self.mood=clamp(self.mood+dt*(.025 if self.energy>30 else -.08))
    def pet(self):self.affection=clamp(self.affection+14);self.mood=clamp(self.mood+10);self.anger=0;self.boredom=clamp(self.boredom-10)
    def ignored(self):self.anger=clamp(self.anger+32); self.mood=clamp(self.mood-8)
    def describe(self):return f'энергия {self.energy:.0f}, скука {self.boredom:.0f}, настроение {self.mood:.0f}, привязанность {self.affection:.0f}, раздражение {self.anger:.0f} из 100'
    def choose(self,roam=True):
        if self.energy<23:return 'sleep'
        if self.boredom>65 and roam:return random.choice(['chase','run','play'])
        return random.choices(['walk','run','sleep','purr','idle','chase','perch',*PROPS],weights=[24 if roam else 0,7 if roam else 0,12,5,8,7 if roam else 0,6 if roam else 0]+[4]*len(PROPS))[0]
