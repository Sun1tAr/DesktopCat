import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from memory import Memory
from living import Planner, decode, reply
from behavior import Needs
from providers import callback_values, read_sse, complete, ChatGPT

class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.mem=Memory(self.root/'mars.db',[{'role':'user','content':'Проект Марс'}, {'role':'assistant','content':'Слышал'}])
    def tearDown(self):self.tmp.cleanup()
    def test_import_only_once(self):
        self.assertEqual(len(Memory(self.root/'mars.db',[{'role':'user','content':'дубликат'}]).history()),2)
    def test_search_and_delete(self):
        self.mem.add('Люблю изумрудные глаза');res=self.mem.retrieve('изумрудные глаза');self.assertEqual(res[0]['source'],'user confirmed');self.mem.delete(next(i for i,k,t,s in self.mem.list() if k=='fact'));self.assertEqual(self.mem.retrieve('изумрудные глаза'),[])
    def test_turn_and_clear(self):
        self.mem.turn('Я программист',{'text':'Отлично','memories':['Пользователь программист']},'mock');self.assertEqual(len(self.mem.history()),4);self.assertTrue(any(x['kind']=='candidate' for x in self.mem.retrieve('программист')));self.mem.clear();self.assertEqual(self.mem.history(),[]);self.assertEqual(self.mem.list(),[])
    def test_vectors(self):
        self.mem.add('кот');self.mem.add('машина')
        with patch.object(self.mem,'_encode',side_effect=lambda xs:[[1.,0.] if x in ('кот','кошка') else [0.,1.] for x in xs]):
            self.assertEqual(self.mem.index(),3);self.assertEqual(self.mem.retrieve('кошка',True)[0]['text'],'кот')
    def test_fts_fallback(self):
        with patch.object(self.mem,'_encode',side_effect=ImportError):self.assertTrue(self.mem.retrieve('Марс',True));self.assertEqual(self.mem.semantic_error,'ImportError')
    def test_backup(self):
        self.mem.backup(self.root/'backup.db');self.assertEqual(Memory(self.root/'backup.db').history(),self.mem.history())
    def test_planner(self):
        p=Planner(self.mem);p.set({'intention':'test','plan':['walk','coffee','sleep']});self.assertEqual(p.choose(Needs(),False),'coffee');self.assertEqual(self.mem.goal()['plan'],['sleep']);self.assertEqual(Planner(self.mem).choose(Needs(),True),'sleep')
    def test_budget_and_privacy(self):
        cfg={'name':'Марс','personality':'кот','provider':'openrouter','daily_ai_limit':1}
        with patch('living.complete',return_value=('model','{"text":"Мур"}')) as mock:
            reply(cfg,self.root,self.mem,'привет','спокоен');args=mock.call_args.args;self.assertNotIn('Проект Марс',args[3]);self.assertEqual(args[4],[{'role':'user','content':'привет'}]);cfg['cloud_memory']=True;reply(cfg,self.root,self.mem,'Марс','спокоен');self.assertIn('Проект Марс',mock.call_args.args[3]);reply(cfg,self.root,self.mem,'','спокоен',True)
            with self.assertRaises(RuntimeError):reply(cfg,self.root,self.mem,'','спокоен',True)
    def test_untrusted_output(self):
        r=decode('```json\n{"text":"Привет", "action":"shell", "plan":["exec","walk",{"bad":true}], "intention":"test","memories":[1,"факт"]}\n```');self.assertIsNone(r['action']);self.assertEqual(r['goal']['plan'],['walk']);self.assertEqual(r['memories'],['факт'])
class ProviderTests(unittest.TestCase):
    def test_callback(self):
        self.assertEqual(callback_values('state=ok&code=c&client_id=oaiapp_x','ok','dynamic_agent_client'),('c','oaiapp_x'))
        for query in ['state=no&code=c&client_id=oaiapp_x','state=ok&code=c','state=ok&error=access_denied','state=ok&state=no&code=c&client_id=oaiapp_x']:
            with self.assertRaises((ValueError,RuntimeError)):callback_values(query,'ok','dynamic_agent_client')
        with self.assertRaises(ValueError):callback_values('state=ok&code=c&client_id=oaiapp_other','ok','oaiapp_x')
    def test_sse(self):
        data=[b'data: {"type":"response.output_text.delta","delta":"meow"}\n',b'data: {"type":"response.completed"}\n'];self.assertEqual(read_sse(data),'meow')
        with self.assertRaises(RuntimeError):read_sse(data[:1])
        with self.assertRaises(RuntimeError):read_sse([b'data: {"type":"response.failed"}\n'])
    def test_openrouter_request(self):
        with patch('providers.router_key',return_value='fake'),patch('providers.http_json',return_value={'choices':[{'message':{'content':'Мур'}}]}) as h:
            self.assertEqual(complete('openrouter',{'openrouter_model':'test/model'},'.','system',[{'role':'user','content':'hi'}]),('test/model','Мур'));self.assertEqual(h.call_args.args[0],'https://openrouter.ai/api/v1/chat/completions');self.assertEqual(h.call_args.args[2],'fake')
    def test_ollama_request(self):
        with patch('providers.local_models',return_value=['qwen2.5:3b']),patch('providers.request',return_value={'message':{'content':'Мур'}}):self.assertEqual(complete('ollama',{},'.','system',[]),('qwen2.5:3b','Мур'))
    def test_chatgpt_request(self):
        from io import BytesIO
        with patch.object(ChatGPT,'token',return_value='fake'),patch('providers.open_http',return_value=BytesIO(b'data: {"type":"response.output_text.delta","delta":"meow"}\ndata: {"type":"response.completed"}\n')) as h:
            self.assertEqual(ChatGPT('.').complete('model','instructions',[{'role':'user','content':'hi'}]),('model','meow'));self.assertFalse(h.call_args.args[1]['store']);self.assertTrue(h.call_args.args[1]['stream'])
    def test_no_scope(self):
        with patch.object(ChatGPT,'credentials',return_value={'scope':'openid','access_token':'fake','expires_at':99999999999}):
            with self.assertRaises(RuntimeError):ChatGPT('.').token()
