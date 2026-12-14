"""Local-only Ollama client and bounded, on-disk conversation history."""
import json
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

BASE = 'http://127.0.0.1:11434'
MAX_MESSAGES = 40

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())

def request(path, data=None, timeout=8):
    req = Request(BASE + path, data=None if data is None else json.dumps(data).encode('utf-8'),
                  headers={'Content-Type': 'application/json'})
    try:
        with OPENER.open(req, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as e:
        try: detail = json.loads(e.read()).get('error', str(e))
        except Exception: detail = str(e)
        raise RuntimeError(f'Ollama: {detail}') from e
    except (URLError, TimeoutError, OSError) as e:
        raise RuntimeError('Не удалось связаться с Ollama (127.0.0.1:11434) или истекло время ожидания. Проверь, запущена ли Ollama.') from e

def local_models():
    models = request('/api/tags').get('models', [])
    # Cloud entries may appear in the local registry, but do not use them.
    return sorted({m.get('name') or m.get('model') for m in models
                   if (m.get('name') or m.get('model')) and
                   'cloud' not in (m.get('name') or m.get('model')).lower() and
                   not m.get('remote_host') and not m.get('remote_model') and
                   not m.get('details', {}).get('remote_host')})

def select_model(models, preferred=''):
    if preferred:
        if preferred in models: return preferred
        if preferred + ':latest' in models: return preferred + ':latest'
        raise RuntimeError(f'Модель «{preferred}» не найдена среди локальных. Доступны: {", ".join(models) or "нет"}.')
    if not models:
        raise RuntimeError('Нет скачанных локальных моделей. Например, выполни в терминале: ollama pull qwen2.5:3b')
    return sorted(models, key=lambda x: (not x.lower().startswith('qwen2.5:3b'), not x.lower().startswith('qwen'), x))[0]

def reply(name, personality, preferred, history, message, mood):
    model = select_model(local_models(), preferred)
    system = (f'Ты виртуальный кот по имени {name}, живущий на рабочем столе. '
              f'Характер: {personality}. Сейчас состояние: {mood}. '
              'Ты собеседник и питомец, не системный ассистент. Отвечай на языке пользователя, '
              'обычно 1–3 короткими предложениями. Иногда мурлыкай или мяукай, но не в каждом ответе. '
              'Не утверждай, что видишь экран, слышишь человека или управляешь компьютером: у тебя нет такого доступа. '
              'Не описывай мысли и не добавляй служебные теги. Будь естественным.')
    data = {'model': model, 'stream': False, 'messages': [{'role':'system','content':system},
            *history[-24:], {'role':'user','content':message}],
            'options': {'temperature': 0.8, 'num_predict': 256, 'num_ctx': 4096}}
    result = request('/api/chat', data, timeout=180)
    answer = result.get('message', {}).get('content', '').strip()
    if not answer: raise RuntimeError('Модель вернула пустой ответ. Попробуй другую локальную модель.')
    return model, answer

def load_json(path, default):
    try: return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError): return default

def save_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)

def load_history(path):
    raw = load_json(path, [])
    if not isinstance(raw, list): return []
    return [m for m in raw if isinstance(m, dict) and m.get('role') in ('user','assistant') and isinstance(m.get('content'), str)][-MAX_MESSAGES:]

# Structured model output is treated as untrusted data, never as commands.
from behavior import EMOTIONS, PROPS
from voice import valid_phonemes
import math

def normalize_response(raw):
    try: obj=json.loads(raw)
    except (ValueError,TypeError): obj={'text':raw}
    if not isinstance(obj,dict):obj={'text':raw}
    text=obj.get('text',''); text=text.strip()[:1200] if isinstance(text,str) else ''
    emotion=obj.get('emotion'); emotion=emotion if isinstance(emotion,str) and emotion in EMOTIONS else 'neutral'
    action=obj.get('action'); action=action if isinstance(action,str) and action in PROPS else None
    intensity=obj.get('intensity',.5)
    if not isinstance(intensity,(int,float)) or not math.isfinite(intensity):intensity=.5
    return {'text':text,'emotion':emotion,'action':action,'intensity':max(0.,min(1.,intensity)),'phonemes':valid_phonemes(obj.get('phonemes'))}

def expressive_reply(name, personality, preferred, history, message, mood, spontaneous=False):
    model=select_model(local_models(),preferred)
    system=(f'Ты {name}, умный виртуальный кот-менеджер, без человеческого костюма. {personality}. Состояние: {mood}. '
      'Отвечай на языке пользователя, кратко, с сухим кошачьим юмором. Не выдумывай наблюдения за экраном или компьютером. '
      'Не выполняй команды ОС. Верни JSON: text (1–3 предложения), emotion (одно из '+', '.join(EMOTIONS)+'), '
      'intensity (0..1), action (null или '+', '.join(PROPS)+'), phonemes (0–6 кошачьих слогов из MA ME MR MRA MAU PRR HRR MPF MIP KRR MRO NYA MRE HMM CHIRP RR MOW MU HA PFF). '
      'Кошачья речь должна передавать интонацию, а не проговаривать текст. Не выбирай эмоцию angry без причины.')
    data={'model':model,'stream':False,'format':'json','messages':[{'role':'system','content':system},*history[-24:],{'role':'user','content':message if not spontaneous else '[Событие приложения: время редкой самостоятельной реплики. Скажи что-нибудь от себя; не выдумывай, что пользователь сказал.]'}], 'options':{'temperature':.85,'num_predict':300,'num_ctx':4096}}
    raw=request('/api/chat',data,timeout=180).get('message',{}).get('content','')
    result=normalize_response(raw)
    if not result['text']:raise RuntimeError('Модель не вернула текст ответа.')
    return model,result
