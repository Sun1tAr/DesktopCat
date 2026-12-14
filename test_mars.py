import json, tempfile, unittest, wave, struct
from pathlib import Path
from unittest.mock import patch
from behavior import Needs,direction,DIRS,EMOTIONS,PROPS
from brain import normalize_response,expressive_reply
from voice import build_utterance,PHONEMES,PHRASES
ROOT=Path(__file__).parent
class MarsTests(unittest.TestCase):
    def test_directions(self):
        vectors=[(0,1),(1,1),(1,0),(1,-1),(0,-1),(-1,-1),(-1,0),(-1,1)]
        self.assertEqual(tuple(direction(*v) for v in vectors),DIRS)
        self.assertEqual(direction(0,0,'N'),'N')
    def test_needs(self):
        n=Needs();n.ignored();n.ignored();n.ignored();self.assertEqual(n.anger,96);n.pet();self.assertEqual(n.anger,0);n.tick(1000,'sleep');self.assertEqual(n.energy,100)
        n.energy=10;self.assertEqual(n.choose(),'sleep')
    def test_validation(self):
        r=normalize_response('{"text":"Мяу", "emotion":[1], "action":"shell", "intensity":99, "phonemes":["MA",{},"BAD","MR"]}')
        self.assertEqual(r,{'text':'Мяу','emotion':'neutral','action':None,'intensity':1.,'phonemes':['MA','MR']})
        self.assertEqual(normalize_response('Мур')['text'],'Мур')
        self.assertEqual(normalize_response('{"text":"Мур","intensity":NaN}')['intensity'],.5)
    def test_expressive_api(self):
        def fake(path,data=None,timeout=8):
            if path=='/api/tags':return {'models':[{'name':'qwen2.5:3b'}]}
            self.assertEqual(path,'/api/chat');self.assertEqual(data['format'],'json');self.assertFalse(data['stream']);self.assertEqual(data['messages'][-1]['content'],'Привет')
            return {'message':{'content':'{"text":"Привет, человек.","emotion":"smug","action":"coffee","phonemes":["MR","MAU"],"intensity":0.6}'}}
        with patch('brain.request',side_effect=fake):
            model,r=expressive_reply('Марс','саркастичный','','', 'Привет','спокоен'); self.assertEqual(model,'qwen2.5:3b');self.assertEqual(r['action'],'coffee')
    def test_sound_assets(self):
        root=ROOT/'assets'/'sounds';m=json.loads((root/'manifest.json').read_text()); files=[v for a in m.values() for v in a];self.assertEqual(len(files),175);self.assertEqual(len(set(files)),175)
        for name in files:
            with wave.open(str(root/name),'rb') as f:self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate()),(1,2,22050));self.assertGreater(f.getnframes(),100)
        for key in PHRASES:self.assertIn(key,m)
        with tempfile.TemporaryDirectory() as d:
            p=build_utterance(['MA']*5,root,Path(d)/'phrase.wav',speed=1.2,intensity=.9)
            with wave.open(str(p),'rb') as f:self.assertGreater(f.getnframes(),10000)
    def test_sprites(self):
        root=ROOT/'assets'/'sprites'; files=list(root.glob('*.png'));self.assertEqual(len(files),1872)
        for st in {*EMOTIONS.values(),*PROPS,'idle','walk','run','sleep','rage','stalk','meow','blink','grab','held','land'}:
            for d in DIRS:
                for n in range(6):
                    p=root/f'{st}_{d}_{n}.png';self.assertTrue(p.exists(),p)
                    with p.open('rb') as f:
                        h=f.read(26);self.assertEqual(h[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(struct.unpack('>II',h[16:24]),(176,144));self.assertEqual(h[25],6)
if __name__=='__main__':unittest.main()
