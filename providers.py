"""Explicit provider selection. No silent cloud fallback and no credentials in config."""
import json, os, time, secrets, hashlib, base64, webbrowser, threading
import protected
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from pathlib import Path
from brain import request, local_models, select_model, load_json, save_json, normalize_response
from behavior import EMOTIONS, PROPS
AUTH='https://auth.openai.com'; API='https://api.openai.com/v1'; OR='https://openrouter.ai/api/v1'
SCOPE='openid profile email offline_access resource.invoke chatgpt.tokens.use.direct'
SERVICE='MarsDesktopCat'; _lock=threading.RLock()
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
OPENER=build_opener(NoRedirect())
def open_http(url, data=None, token=None, form=False, timeout=90):
    headers={'Accept':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    if data is not None:
        headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
        data=(urlencode(data) if form else json.dumps(data)).encode()
    try:return OPENER.open(Request(url,data=data,headers=headers),timeout=timeout)
    except HTTPError as e:
        # Never surface arbitrary server bodies containing credentials or conversation data.
        raise RuntimeError(f'API HTTP {e.code}: проверь разрешения, модель, лимиты и подключение.') from None
    except (OSError,URLError):raise RuntimeError('Сетевой запрос не выполнен или истекло время ожидания.') from None
def http_json(*a,**kw):
    with open_http(*a,**kw) as r:return json.load(r)
def vault():
    import keyring
    if os.name=='nt':
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    return keyring.get_keyring()
def get_secret(name):return vault().get_password(SERVICE,name)
def put_secret(name,value):vault().set_password(SERVICE,name,value)
def del_secret(name):
    if get_secret(name) is not None:vault().delete_password(SERVICE,name)
def router_key():
    return os.environ.get('OPENROUTER_API_KEY','') or get_secret('openrouter') or ''
def _b64(b):return base64.urlsafe_b64encode(b).decode().rstrip('=')
def callback_values(query,state,client):
    p=parse_qs(query)
    def one(k):
        v=p.get(k,[]);return v[0] if len(v)==1 else ''
    if not secrets.compare_digest(one('state'),state):raise ValueError('OAuth state не совпадает.')
    if 'error' in p or not one('code'):raise RuntimeError('Вход отменён или не завершён.')
    issued=one('client_id') or (client if client!='dynamic_agent_client' else '')
    if not issued.startswith('oaiapp_') or (client!='dynamic_agent_client' and issued!=client):raise ValueError('Некорректный OAuth client ID.')
    return one('code'),issued
class ChatGPT:
    def __init__(self,data):self.data=Path(data);self.profile_file=self.data/'oauth_profile.json';self.secret_file=self.data/'oauth.dpapi'
    def profile(self):return load_json(self.profile_file,{})
    def credentials(self):
        raw=protected.read(self.secret_file) if os.name=='nt' else get_secret('chatgpt');return json.loads(raw) if raw else {}
    def sign_in(self):
        import jwt
        with _lock:
            profile=self.profile();old=self.credentials();client=profile.get('client_id') or old.get('client_id') or 'dynamic_agent_client'
            host=profile.get('host') or 'urn:uuid:'+str(__import__('uuid').uuid4())
            save_json(self.profile_file,{**profile,'host':host})
            state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);received=[]
            class Handler(BaseHTTPRequestHandler):
                def setup(self):
                    self.request.settimeout(3);super().setup()
                def log_message(self,*a):pass
                def do_GET(self):
                    parsed=urlsplit(self.path)
                    if parsed.path!='/auth/callback':self.send_error(404);return
                    try:result=callback_values(parsed.query,state,client)
                    except Exception as e:
                        if 'state' in str(e):self.send_error(400);return
                        result=e
                    received.append(result);self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8');self.end_headers();self.wfile.write('Возвращайтесь в Mars. Результат авторизации проверяется в приложении.'.encode())
            with HTTPServer(('127.0.0.1',0),Handler) as server:
                server.timeout=.5;redirect=f'http://127.0.0.1:{server.server_port}/auth/callback'
                params=dict(client_id=client,ext_agent_host_id=host,response_type='code',redirect_uri=redirect,scope=SCOPE,resource=API,state=state,nonce=nonce,code_challenge_method='S256',code_challenge=_b64(hashlib.sha256(verifier.encode()).digest()))
                if client=='dynamic_agent_client':params['agent_name_hint']='Mars Desktop Cat'
                if old.get('id_token'):params['id_token_hint']=old['id_token']
                if not webbrowser.open(AUTH+'/api/accounts/authorize?'+urlencode(params)):raise RuntimeError('Не удалось открыть браузер.')
                deadline=time.monotonic()+180
                while not received and time.monotonic()<deadline:server.handle_request()
            if not received:raise RuntimeError('Время входа истекло.')
            if isinstance(received[0],Exception):raise received[0]
            code,issued=received[0]
            tokens=http_json(AUTH+'/api/accounts/oauth/token',dict(grant_type='authorization_code',client_id=issued,code=code,code_verifier=verifier,redirect_uri=redirect,resource=API),form=True)
            identity=tokens.get('id_token',''); key=jwt.PyJWKClient(AUTH+'/.well-known/jwks.json',timeout=10).get_signing_key_from_jwt(identity)
            claims=jwt.decode(identity,key.key,algorithms=['RS256','ES256'],issuer=AUTH,audience=issued,options={'require':['sub','exp','iat','nonce']},leeway=5)
            if not secrets.compare_digest(str(claims['nonce']),nonce) or (profile.get('subject') and profile['subject']!=claims['sub']):raise RuntimeError('OIDC identity verification failed.')
            self._save(tokens,issued)
            save_json(self.profile_file,{'host':host,'client_id':issued,'subject':claims['sub'],'email':claims.get('email','')})
            return self.profile().get('email') or 'ChatGPT'
    def _save(self,tokens,client,old=None):
        old=old or {}; scope=tokens.get('scope',old.get('scope',''))
        if not tokens.get('access_token'):raise RuntimeError('OAuth: нет access token.')
        raw=json.dumps({**old,**tokens,'scope':scope,'client_id':client,'expires_at':time.time()+int(tokens.get('expires_in',3600))})
        if os.name=='nt':protected.write(self.secret_file,raw)
        else:put_secret('chatgpt',raw)
    def token(self):
        with _lock:
            c=self.credentials()
            if not c or 'chatgpt.tokens.use.direct' not in c.get('scope','').split():raise RuntimeError('Войди через ChatGPT и разреши использование плана.')
            if c.get('expires_at',0)<time.time()+90:
                if not c.get('refresh_token'):raise RuntimeError('Требуется повторный вход ChatGPT.')
                t=http_json(AUTH+'/api/accounts/oauth/token',dict(grant_type='refresh_token',client_id=c['client_id'],refresh_token=c['refresh_token'],resource=API),form=True)
                self._save(t,c['client_id'],c);c=self.credentials()
            if 'chatgpt.tokens.use.direct' not in c.get('scope','').split():raise RuntimeError('Разрешение плана отозвано.')
            return c['access_token']
    def sign_out(self):
        with _lock:
            c=self.credentials(); confirmed=True
            try:
                if c.get('refresh_token'):
                    endpoint=http_json(AUTH+'/.well-known/openid-configuration').get('revocation_endpoint','')
                    if not endpoint.startswith(AUTH+'/'):raise RuntimeError('Unexpected revocation endpoint')
                    with open_http(endpoint,dict(token=c['refresh_token'],token_type_hint='refresh_token',client_id=c['client_id']),form=True):pass
            except Exception:confirmed=False
            finally:
                if os.name=='nt':protected.delete(self.secret_file)
                else:del_secret('chatgpt')
            return confirmed
    def models(self):
        return [m['slug'] for m in http_json(API+'/models',token=self.token()).get('models',[]) if m.get('visibility')=='list' and m.get('slug')]
    def complete(self,model,system,messages):
        token=self.token();model=model or (self.models() or [''])[0]
        if not model:raise RuntimeError('Нет доступных моделей ChatGPT.')
        data=dict(model=model,instructions=system,input=messages,store=False,stream=True)
        with open_http(API+'/responses',data,token,timeout=120) as r:raw=read_sse(r)
        return model,raw

def read_sse(lines):
    text=[];completed=False
    for line in lines:
        if not line.startswith(b'data:'):continue
        raw=line[5:].strip()
        if raw==b'[DONE]':break
        event=json.loads(raw);typ=event.get('type')
        if typ=='response.output_text.delta':text.append(event.get('delta',''))
        elif typ=='response.completed':completed=True;break
        elif typ in ('response.failed','response.incomplete','error'):raise RuntimeError('ChatGPT: ответ не завершён (лимит или ошибка модели).')
    if not completed:raise RuntimeError('ChatGPT: поток оборвался.')
    return ''.join(text)

def models(provider,data):
    if provider=='ollama':return local_models()
    if provider=='chatgpt':return ChatGPT(data).models()
    if provider=='openrouter':return sorted(m['id'] for m in http_json(OR+'/models').get('data',[]) if m.get('id'))
    raise ValueError('Unknown provider')

def complete(provider,cfg,data,system,messages):
    model=cfg.get({'ollama':'model','chatgpt':'chatgpt_model','openrouter':'openrouter_model'}[provider],'')
    if provider=='ollama':
        model=select_model(local_models(),model)
        raw=request('/api/chat',{'model':model,'stream':False,'format':'json','messages':[{'role':'system','content':system},*messages],'options':{'temperature':.8,'num_predict':384,'num_ctx':8192}},timeout=180)['message']['content']
    elif provider=='openrouter':
        key=router_key()
        if not key or not model:raise RuntimeError('Укажи API-ключ и модель OpenRouter в настройках.')
        r=http_json(OR+'/chat/completions',dict(model=model,messages=[{'role':'system','content':system},*messages],max_tokens=450,stream=False),key,timeout=120)
        raw=r['choices'][0]['message']['content']
    else:return ChatGPT(data).complete(model,system,messages)
    return model,raw
