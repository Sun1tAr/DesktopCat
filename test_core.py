import json, tempfile, threading, unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
import brain
from movement import approach, contains, nearest_visible

class Handler(BaseHTTPRequestHandler):
    seen=None
    def log_message(self,*a): pass
    def send_json(self,obj,status=200):
        body=json.dumps(obj).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path=='/api/tags': self.send_json({'models':[{'name':'qwen2.5:3b'},{'name':'other:latest'},{'name':'model:cloud'},{'name':'alias:latest','remote_host':'example.com'}]})
        else: self.send_json({'error':'not found'},404)
    def do_POST(self):
        Handler.seen=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_json({'message':{'content':'Мур, привет!'}})

class CoreTests(unittest.TestCase):
    def test_api(self):
        server=HTTPServer(('127.0.0.1',0),Handler); thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start(); old=brain.BASE
        try:
            brain.BASE=f'http://127.0.0.1:{server.server_port}'
            self.assertEqual(brain.local_models(),['other:latest','qwen2.5:3b'])
            model,answer=brain.reply('Мурзик','ленивый','',[{'role':'user','content':'Помни меня'}],'Привет','сонный')
            self.assertEqual((model,answer),('qwen2.5:3b','Мур, привет!'))
            self.assertEqual(Handler.seen['messages'][1]['content'],'Помни меня'); self.assertFalse(Handler.seen['stream'])
            with self.assertRaises(RuntimeError): brain.select_model(brain.local_models(),'model:cloud')
            with self.assertRaises(RuntimeError): brain.request('/missing')
        finally: brain.BASE=old; server.shutdown(); server.server_close(); thread.join()
    def test_history(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'history.json'; data=[{'role':'user','content':str(i)} for i in range(60)]
            brain.save_json(p,data); self.assertEqual(len(brain.load_history(p)),40); self.assertEqual(brain.load_history(p)[0]['content'],'20')
    def test_movement(self):
        p,done=approach((0,0),(3,4),2); self.assertEqual(p,(1.2,1.6)); self.assertFalse(done)
        self.assertEqual(approach((0,0),(3,4),10),((3,4),True))
        self.assertTrue(contains((-1920,0,1920,1080),(-100,300)))
        self.assertEqual(nearest_visible([(0,0,100,100),(200,0,100,100)],(185,30)),(200,30))
    def test_select(self):
        self.assertEqual(brain.select_model(['a:latest'],'a'),'a:latest')
        with self.assertRaises(RuntimeError): brain.select_model([])

if __name__=='__main__': unittest.main()
