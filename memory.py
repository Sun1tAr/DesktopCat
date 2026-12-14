"""Local SQLite memory, full-text retrieval and optional multilingual ONNX vectors."""
import json, sqlite3, time, re, math, struct, threading
from pathlib import Path
from contextlib import contextmanager, closing

MODEL='sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
class Memory:
    def __init__(self, path, legacy=(), cache=None):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        self.cache=Path(cache or self.path.parent/'models'); self.encoder=None; self.lock=threading.Lock(); self.semantic_error='' 
        with self.db() as c:
            version=c.execute('PRAGMA user_version').fetchone()[0]
            if version>1: raise RuntimeError('База создана более новой версией Марса.')
            if version==0 and self.path.stat().st_size>0:
                backup=self.path.with_name('before_v04.db')
                if not backup.exists():
                    with closing(sqlite3.connect(backup)) as b:c.backup(b)
            c.executescript('''
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT, provider TEXT);
            CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, text TEXT UNIQUE, importance REAL, source TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(text, content='memories', content_rowid='id', tokenize='unicode61');
            CREATE TRIGGER IF NOT EXISTS mem_insert AFTER INSERT ON memories BEGIN INSERT INTO memory_fts(rowid,text) VALUES(new.id,new.text); END;
            CREATE TRIGGER IF NOT EXISTS mem_delete AFTER DELETE ON memories BEGIN INSERT INTO memory_fts(memory_fts,rowid,text) VALUES('delete',old.id,old.text); END;
            CREATE TABLE IF NOT EXISTS embeddings(memory_id INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE, model TEXT, vec BLOB);
            CREATE TABLE IF NOT EXISTS goals(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS llm_usage(id INTEGER PRIMARY KEY, ts REAL, provider TEXT, model TEXT, purpose TEXT, status TEXT);
            PRAGMA user_version=1;
            ''')
            if not c.execute("SELECT 1 FROM settings WHERE key='legacy_imported'").fetchone():
                for m in legacy:
                    if m.get('role') in ('user','assistant') and isinstance(m.get('content'),str): self._message(c,m['role'],m['content'],'legacy')
                c.execute("INSERT INTO settings VALUES('legacy_imported','1')")
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=10); c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA journal_mode=WAL')
        try:
            with c:yield c
        finally:c.close()
    def _memory(self,c,text,kind,importance,source):
        text=str(text).strip()[:1800]
        if text:c.execute('INSERT OR IGNORE INTO memories(ts,kind,text,importance,source) VALUES(?,?,?,?,?)',(time.time(),kind,text,importance,source))
    def _message(self,c,role,text,provider):
        c.execute('INSERT INTO messages(ts,role,text,provider) VALUES(?,?,?,?)',(time.time(),role,text,provider))
        # Only user statements are indexed as user data; assistant output is history, not facts.
        if role=='user':self._memory(c,text,'conversation',.5,'user')
    def turn(self,message,result,provider,spontaneous=False):
        with self.db() as c:
            if not spontaneous:self._message(c,'user',message,provider)
            self._message(c,'assistant',result['text'],provider)
            if spontaneous:self._memory(c,result['text'],'episode',.25,'Mars (generated)')
            for fact in result.get('memories',[]):
                if not spontaneous:self._memory(c,fact,'candidate',.7,'LLM inference; unverified')
    def history(self,limit=40):
        with self.db() as c:rows=c.execute('SELECT role,text FROM messages ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        return [{'role':r,'content':t} for r,t in reversed(rows)]
    def add(self,text):
        with self.db() as c:self._memory(c,text,'fact',.95,'user confirmed')
    def list(self,limit=300):
        with self.db() as c:return c.execute('SELECT id,kind,text,source FROM memories ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
    def delete(self,id):
        with self.db() as c:c.execute('DELETE FROM memories WHERE id=?',(id,))
    def clear(self):
        with self.db() as c:
            for t in ('memories','messages','goals'):c.execute('DELETE FROM '+t)
    def event(self,text):
        with self.db() as c:self._memory(c,text,'episode',.3,'Mars local activity')
    def goal(self,data=None):
        with self.db() as c:
            if data is not None:c.execute('INSERT OR REPLACE INTO goals VALUES(1,?)',(json.dumps(data,ensure_ascii=False),))
            row=c.execute('SELECT data FROM goals WHERE id=1').fetchone()
        return json.loads(row[0]) if row else {}
    def usage(self,provider,model,purpose,status):
        with self.db() as c:return c.execute('INSERT INTO llm_usage(ts,provider,model,purpose,status) VALUES(?,?,?,?,?)',(time.time(),provider,model,purpose,status)).lastrowid
    def finish_usage(self,id,model,status):
        with self.db() as c:c.execute('UPDATE llm_usage SET model=?,status=? WHERE id=?',(model,status,id))
    def count(self,purpose,hours=24):
        with self.db() as c:return c.execute('SELECT count(*) FROM llm_usage WHERE purpose=? AND ts>=?',(purpose,time.time()-hours*3600)).fetchone()[0]
    def prepare_semantic(self):
        """Explicit first-time model download. No user text leaves the machine."""
        with self.lock:
            from fastembed import TextEmbedding
            self.encoder=TextEmbedding(model_name=MODEL,cache_dir=str(self.cache),threads=2,local_files_only=False)
            return len(next(self.encoder.embed(["Марс читает книгу."])))
    def _encode(self,texts):
        if self.encoder is None:
            from fastembed import TextEmbedding
            self.encoder=TextEmbedding(model_name=MODEL,cache_dir=str(self.cache),threads=2,local_files_only=True)
        return [list(map(float,v)) for v in self.encoder.embed(texts,batch_size=16)]
    def index(self):
        with self.lock:
            with self.db() as c:rows=c.execute('SELECT id,text FROM memories WHERE id NOT IN (SELECT memory_id FROM embeddings WHERE model=?) ORDER BY id DESC LIMIT 100',(MODEL,)).fetchall()
            if not rows:return 0
            vectors=self._encode([r[1] for r in rows])
            with self.db() as c:
                for (id,_),v in zip(rows,vectors):
                    c.execute('INSERT OR REPLACE INTO embeddings SELECT id,?,? FROM memories WHERE id=?',(MODEL,struct.pack(f'<{len(v)}f',*v),id))
            return len(rows)
    def retrieve(self,query,semantic=False,limit=6):
        tokens=list(dict.fromkeys(re.findall(r'[^\W_]+',query.casefold())))[:30]
        ranks={}
        with self.db() as c:
            if tokens:
                match=' OR '.join('"'+t+'"' for t in tokens if len(t)>2)
                if match:
                    for i,(id,) in enumerate(c.execute('SELECT rowid FROM memory_fts WHERE memory_fts MATCH ? ORDER BY rank LIMIT 30',(match,))):ranks[id]=1/(8+i)
            if semantic and query.strip():
                self.semantic_error=''
                try:
                    self.index()
                    with self.lock:q=self._encode([query])[0]
                    def sim(blob):
                        v=struct.unpack(f'<{len(blob)//4}f',blob)
                        return sum(a*b for a,b in zip(q,v))/(math.sqrt(sum(a*a for a in q)*sum(b*b for b in v)) or 1) if len(q)==len(v) else -1
                    rows=c.execute('SELECT memory_id,vec FROM embeddings WHERE model=?',(MODEL,)).fetchall()
                    for i,(id,s) in enumerate(sorted(((id,sim(b)) for id,b in rows),key=lambda x:-x[1])[:30]):
                        if s>.25:ranks[id]=ranks.get(id,0)+1/(8+i)
                except Exception as e: # FTS remains usable when model isn't installed.
                    self.semantic_error=type(e).__name__
            results=[]
            for id,score in ranks.items():
                row=c.execute('SELECT text,kind,source,importance,ts FROM memories WHERE id=?',(id,)).fetchone()
                if row:results.append((score*(.8+.4*row[3]+.15*math.exp(-(time.time()-row[4])/604800)),row[:3]))
        return [dict(text=r[0][:600],kind=r[1],source=r[2]) for _,r in sorted(results, key=lambda x:-x[0])[:limit]]
    def backup(self,path):
        with self.db() as c, closing(sqlite3.connect(path)) as b:c.backup(b)
