"""Mars v0.4. Run with Python 3.11+ and PySide6."""
import sys, os, math, random, time, threading, queue
from pathlib import Path
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, QTimer, QUrl, QLockFile
from PySide6.QtGui import QCursor, QColor, QPainter, QPainterPath, QPen, QIcon, QPixmap, QAction
from PySide6.QtWidgets import (QApplication, QWidget, QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QPlainTextEdit, QMenu, QSystemTrayIcon, QInputDialog, QMessageBox)
from PySide6.QtMultimedia import QSoundEffect
from brain import load_json, save_json, load_history, MAX_MESSAGES
from memory import Memory
from living import Planner, reply as living_reply
from control import Control
from movement import fits_desktop, safe_position, safe_target, step_on_desktop

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share'))) / 'MarsDesktopCat'
CONFIG = DATA / 'config.json'; HISTORY = DATA / 'history.json'
DEFAULT = load_json(ROOT / 'config.json', {})
W,H = 176,144
from behavior import Needs, direction, EMOTIONS, PROPS
from voice import build_utterance, PHRASES
from windows import foreground
from functools import lru_cache
from gestures import is_grab, release_action, DRAG_DISTANCE
from speech_bubble import SpeechBubble
from bubble_layout import place_bubble as bubble_position

@lru_cache(maxsize=256)
def pixmap(state,face,frame):
    return QPixmap(str(ROOT/'assets'/'sprites'/f'{state}_{face}_{frame}.png'))

class Dim(QWidget):
    def __init__(self,screen):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.setGeometry(screen.geometry()); self.alpha=0
    def paintEvent(self,e):
        p=QPainter(self); p.fillRect(self.rect(),QColor(0,0,0,self.alpha)); p.end()


def color(s): return QColor(s)

class Cat(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(W,H); self.setMouseTracking(True)
        custom = load_json(CONFIG, {})
        self.cfg = {**DEFAULT, **(custom if isinstance(custom,dict) else {})}
        self.data_dir=DATA
        self.memory=Memory(DATA/'mars.db',load_history(HISTORY))
        self.history=self.memory.history(MAX_MESSAGES)
        self.planner=Planner(self.memory)
        self.control=None;self.control_busy=False
        self.responses = queue.Queue(); self.pending = False
        self.chat = None; self.bubble = None; self.tray = None
        self.state = 'idle'; self.face = 'S'; self.phase = 0.; self.target = None
        self.drag_origin = None; self.dragged = False; self.grabbed = False; self.press_time = 0.; self.landing_until = 0.; self.menu_open = False; self.hover = False
        self.pet_timer=QTimer(self); self.pet_timer.setSingleShot(True); self.pet_timer.timeout.connect(self.click_pet)
        self.last_pet = 0.; self.last_hover = None; self.stroke_vector=None; self.stroke_count=0; self.stroke_start=0.; self.last_sound = 0.
        self.next_action = time.monotonic()+3; self.next_phrase = time.monotonic()+random.uniform(55,100)
        self.last_tick = time.monotonic()
        self.needs=Needs(); self.attention=0; self.attention_due=0.; self.rage_start=0.; self.rage_cooldown=0.; self.dimmers=[]; self.chasing=False; self.perching=False
        self.last_fullscreen_check=0.; self.quiet=False; self.paused=False; self.demo_mode=False; self.favorites=load_json(DATA/'favorites.json',{}); self.favorites=self.favorites if isinstance(self.favorites,dict) else {}
        self.soundroot=ROOT/'assets'/'sounds'; self.manifest=load_json(self.soundroot/'manifest.json',{})
        self.sounds={}; self.active_sound=QSoundEffect(self); self.active_sound.setVolume(float(self.cfg.get('volume',.28))); self.sounds['active']=self.active_sound
        self.utterance_id=0
        screen = QApplication.primaryScreen().availableGeometry()
        self.posf = (float(screen.right()-W-35), float(screen.bottom()-H-12))
        self.move_safe(self.posf)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.response_timer = QTimer(self); self.response_timer.timeout.connect(self.poll); self.response_timer.start(100)
        self.make_tray()
        self.setToolTip('Клик — погладить. Удержание/перетаскивание — схватить. Двойной клик — разговор.')

    def persist(self):
        try: save_json(CONFIG,self.cfg)
        except OSError as e: self.say(f'Не удалось сохранить настройки: {e}')

    def make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable(): return
        icon=pixmap('idle','S',2)
        self.tray=QSystemTrayIcon(QIcon(icon),self); self.tray.setToolTip(str(self.cfg['name']))
        self.tray.setContextMenu(self.build_menu()); self.tray.activated.connect(self.tray_activated); self.tray.show()

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick: self.open_chat()

    def build_menu(self):
        menu=QMenu(self)
        menu.aboutToShow.connect(lambda: setattr(self,'menu_open',True))
        menu.aboutToHide.connect(lambda: setattr(self,'menu_open',False))
        menu.addAction('Поговорить', self.open_chat); menu.addAction('Погладить', self.pet)
        menu.addAction('Мяукнуть', lambda: self.play('meow',True)); menu.addSeparator()
        for key,label in [('roam','Гулять по мониторам'),('sound','Кошачьи звуки'),('spontaneous','Самостоятельные реплики'),('spontaneous_ai','Реплики через LLM'),('rage_effect','Киноэффект ярости'),('fullscreen_quiet','Не беспокоить в полноэкранном режиме')]:
            action=menu.addAction(label); action.setCheckable(True); action.setChecked(bool(self.cfg[key]))
            action.toggled.connect(lambda checked,k=key:self.toggle(k,checked))
            menu.aboutToShow.connect(lambda a=action,k=key:a.setChecked(bool(self.cfg[k])))
        menu.addSeparator(); demo=menu.addMenu('Демонстрация Марса')
        demo.addAction('Гнев Марса (4,5 сек.)',lambda:self.start_rage(force=True))
        demo.addAction('Ма-ма-ма — возмущение',lambda:self.perform('angry','ignored',5))
        demo.addAction('Озвучить случайную фразу',lambda:self.play(random.choice(list(PHRASES)),True))
        demo.addAction('8 направлений',self.demo_directions)
        demo.addAction('Проверить читаемость текста',lambda:self.say('Марс докладывает: текст должен читаться на любом фоне. Даже на самом хаотичном рабочем столе.',12000))
        demo.addAction('Реакция на захват',lambda:self.perform('held','surprise',3))
        for state,sound in PROPS.items():demo.addAction(state,lambda checked=False,st=state,so=sound:self.perform(st,so,7))
        for em,st in EMOTIONS.items():demo.addAction('Эмоция: '+em,lambda checked=False,e=em,ss=st:self.perform(ss,e,5))
        bank=menu.addMenu('Прослушать звуки'); groups=[bank.addMenu(t) for t in ('А–Z / 1','А–Z / 2','А–Z / 3')]
        keys=sorted(self.manifest)
        for i,k in enumerate(keys):groups[min(2,i*3//max(1,len(keys)))].addAction(k,lambda checked=False,key=k:self.play(key,True))
        menu.addAction('Состояние Марса',lambda:self.say(self.needs.describe(),8000))
        menu.addAction('Громкость…',self.volume_dialog)
        menu.addAction('Размер текста Марса…',self.bubble_font_dialog)
        menu.addAction('Пауза / продолжить',self.pause)
        menu.addSeparator(); menu.addAction('Mars Control Center / AI и память', self.open_control)
        menu.addAction('Вернуть на главный экран',self.home); menu.addAction('Очистить память', self.clear_memory)
        menu.addSeparator(); menu.addAction('Выход', QApplication.instance().quit)
        return menu

    def toggle(self,key,value):
        self.cfg[key]=value
        if key=='spontaneous' and not value:self.attention=0;self.attention_due=0
        if key=='roam' and not value: self.target=None;self.chasing=False;self.perching=False;self.state='idle'
        if key=='sound' and not value:
            for s in self.sounds.values(): s.stop()
        if key=='rage_effect' and not value:self.stop_rage()
        self.persist()

    def contextMenuEvent(self,event):
        menu=self.build_menu(); menu.exec(event.globalPos()); menu.deleteLater()

    def open_control(self):
        if self.control is None:self.control=Control(self)
        self.control.refresh();self.control.show();self.control.raise_();self.control.activateWindow()

    def clear_memory(self):
        if self.pending or self.control_busy: self.say('Сначала дождись ответа.'); return
        if QMessageBox.question(self,'Память','Удалить всю историю, воспоминания и цели Марса? Резервные копии не удаляются.') == QMessageBox.StandardButton.Yes:
            self.history=[]
            try: self.memory.clear();save_json(HISTORY,[])
            except Exception as e: self.say(f'Ошибка сохранения: {e}'); return
            if self.chat: self.chat.refresh()
            self.say('Начнём с чистого листа.')

    def home(self):
        r=QApplication.primaryScreen().availableGeometry(); self.posf=(float(r.right()-W-20),float(r.bottom()-H-12))
        self.stop_rage();self.target=None;self.chasing=False;self.perching=False;self.state='idle';self.move_safe(self.posf);self.show()

    def volume_dialog(self):
        v,ok=QInputDialog.getInt(self,'Громкость','Громкость 0–100%',round(self.cfg['volume']*100),0,100)
        if ok:self.cfg['volume']=v/100;self.active_sound.setVolume(v/100);self.persist()

    def pause(self):
        self.paused=not self.paused;self.stop_rage();self.target=None;self.chasing=False;self.perching=False;self.attention=0;self.attention_due=0;self.state='idle';self.active_sound.stop()
        self.say('Перерыв.' if self.paused else 'Продолжаем.')

    def play_file(self,path,force=False):
        now=time.monotonic()
        if not self.cfg['sound'] or self.quiet or self.paused or (not force and (now-self.last_sound<6 or self.active_sound.isPlaying())):return
        self.active_sound.stop();self.active_sound.setSource(QUrl.fromLocalFile(str(path)));self.active_sound.play();self.last_sound=now

    def play(self,name,force=False):
        names=self.manifest.get(name) or self.manifest.get('meow',[])
        if names:self.play_file(self.soundroot/random.choice(names),force)

    def speak(self,result):
        if not result['phonemes']:
            self.play({'neutral':'explain','skeptic':'sarcasm','judge':'judging','affection':'affection'}.get(result['emotion'],result['emotion']),True);return
        if not self.cfg['sound'] or self.quiet or self.paused:return
        self.utterance_id=(self.utterance_id+1)%12
        try:
            p=build_utterance(result['phonemes'],self.soundroot,DATA/'voice'/f'utterance_{self.utterance_id}.wav',intensity=result['intensity']);self.play_file(p,True)
        except (OSError,ValueError):self.play('explain',True)

    def perform(self,state,sound=None,duration=5,force_sound=True):
        self.stop_rage();self.demo_mode=False; self.target=None;self.chasing=False;self.perching=False;self.state=state;self.face=random.choice(['S','SE','SW']); self.next_action=time.monotonic()+duration
        if sound:self.play(sound,force_sound)

    def demo_directions(self):
        self.stop_rage();self.target=None;self.demo_mode=True;self.demo_start=time.monotonic();self.next_action=self.demo_start+8;self.state='walk'

    def start_rage(self,force=False):
        now=time.monotonic()
        if self.quiet or self.paused or (not force and now<self.rage_cooldown):return
        self.stop_rage();self.demo_mode=False;self.target=None;self.chasing=False;self.perching=False;self.state='angry';self.face='S';self.rage_start=now;self.rage_cooldown=now+300;self.next_action=now+4.5;self.attention=0;self.attention_due=0
        if self.cfg['rage_effect']:
            for screen in QApplication.screens():
                d=Dim(screen);self.dimmers.append(d);d.show()
            self.raise_()
        self.play('rage',True)

    def stop_rage(self):
        was=bool(self.rage_start);self.rage_start=0
        for d in self.dimmers:d.close();d.deleteLater()
        self.dimmers=[]
        if was:self.active_sound.stop();self.state='idle';self.next_action=time.monotonic()+5

    def pet(self):
        now=time.monotonic();self.stop_rage();self.demo_mode=False;self.perching=False;self.needs.pet();self.attention=0;self.attention_due=0;self.last_pet=now;self.target=None;self.chasing=False;self.state='purr';self.face='S';self.next_action=now+4
        self.play('purr',True)
        if random.random()<.30:self.say(random.choice(['Одобряю.','Хм. Наконец-то.','Мрр. Продолжай.']),2500)

    def say(self,text,ms=5500):
        if self.quiet:return
        if self.bubble: self.bubble.close(); self.bubble.deleteLater()
        self.bubble=SpeechBubble(text, self.bubble_font_size())
        self.place_bubble(); self.bubble.show(); self.bubble.raise_()
        b=self.bubble; QTimer.singleShot(ms,lambda: b.hide() if self.bubble is b else None)

    def bubble_font_size(self):
        try: return max(14,min(24,int(self.cfg.get('bubble_font_size',16))))
        except (ValueError,TypeError,OverflowError): return 16

    def bubble_font_dialog(self):
        v,ok=QInputDialog.getInt(self,'Размер текста Марса','Размер текста (14–24):',self.bubble_font_size(),14,24)
        if ok:
            self.cfg['bubble_font_size']=v; self.persist()
            self.say('Так лучше видно?',6500)

    def place_bubble(self):
        if not self.bubble: return
        center=self.geometry().center(); screen=QApplication.screenAt(center) or QApplication.primaryScreen()
        if not screen:return
        r=screen.availableGeometry(); b=self.bubble
        b.fit_screen(r.width(),r.height())
        x,y=bubble_position((r.x(),r.y(),r.width(),r.height()),(self.x(),self.y(),W,H),(b.width(),b.height()))
        b.move(x,y)
        b.set_anchor(self.x()+W//2-x,self.y()+H//3-y)

    def open_chat(self):
        self.stop_rage(); self.demo_mode=False;self.chasing=False;self.perching=False;self.attention=0; self.attention_due=0; self.target=None; self.state='idle'
        if not self.chat: self.chat=Chat(self)
        self.chat.show(); self.chat.raise_(); self.chat.activateWindow(); self.chat.entry.setFocus()

    def send(self,message,spontaneous=False):
        if self.pending or self.control_busy:return
        if spontaneous and self.memory.count('autonomous')>=int(self.cfg.get('daily_ai_limit',8)):return
        self.pending=True;self.demo_mode=False;self.chasing=False;self.perching=False;self.state='think';self.target=None;self.face='S';self.attention=0;self.attention_due=0
        cfg=dict(self.cfg);mood=self.needs.describe()
        def work():
            try:self.responses.put(('reply',message,spontaneous,*living_reply(cfg,DATA,self.memory,message,mood,spontaneous)))
            except Exception as e:self.responses.put(('error',message,spontaneous,str(e)))
        threading.Thread(target=work,daemon=True).start()
        if not spontaneous:self.say('М-м-м… думаю.',3500);self.play('think',True)

    def poll(self):
        while True:
            try:item=self.responses.get_nowait()
            except queue.Empty:break
            if item[0]=='models':
                if self.chat:self.chat.model_status.setText(item[1])
                continue
            self.pending=False
            if item[0]=='reply':
                _,message,spontaneous,model,result=item;answer=result['text']
                warning=''
                try:
                    self.memory.turn(message,result,model,spontaneous);self.planner.set(result.get('goal'));self.history=self.memory.history(MAX_MESSAGES)
                except Exception:
                    warning=' • память не сохранена'
                    if not spontaneous:self.history.append({'role':'user','content':message})
                    self.history=(self.history+[{'role':'assistant','content':answer}])[-MAX_MESSAGES:]
                if self.chat:self.chat.finish(model+warning)
                if not self.quiet and not self.paused and self.drag_origin is None and not self.landing_until:
                    self.perform(result['action'] or EMOTIONS[result['emotion']],None,7);self.speak(result);self.say(answer,8500)
            else:
                _,message,spontaneous,error=item
                if self.drag_origin is None and not self.landing_until:self.state='idle'
                if not spontaneous:
                    if self.chat:self.chat.finish('Ошибка: '+error,failed=message)
                    self.say('Связь с мозгом потеряна. Подробности в чате.',6500)
                elif self.chat:self.chat.finish('LLM: '+error)

    def screen_rects(self):
        return [(r.x(),r.y(),r.width(),r.height()) for r in (s.geometry() for s in QApplication.screens())]

    def move_safe(self, pos):
        p=safe_position(self.screen_rects(),pos,(W,H))
        if p is None:return False
        self.posf=tuple(map(float,p));x,y=map(round,p)
        if (self.x(),self.y())!=(x,y):self.move(x,y)
        return True

    def new_target(self):
        screens=QApplication.screens(); current=QApplication.screenAt(self.geometry().center())
        others=[s for s in screens if s!=current]
        s=random.choice(others) if others and random.random()<.40 else (current or random.choice(screens))
        r=s.availableGeometry(); x=random.randint(r.left(),max(r.left(),r.right()-W+1))
        y=random.randint(r.top(),max(r.top(),r.bottom()-H+1))
        favorite=self.favorites.get(s.name())
        if isinstance(favorite,list) and len(favorite)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in favorite) and random.random()<.30:
            x=max(r.left(),min(r.right()-W+1,round(favorite[0])));y=max(r.top(),min(r.bottom()-H+1,round(favorite[1])))
        self.target=(float(x),float(y)); self.state=random.choice(['walk','walk','run']); self.face=direction(x-self.posf[0],y-self.posf[1],self.face)

    def tick(self):
        now=time.monotonic();dt=min(.12,now-self.last_tick);self.last_tick=now;self.phase+=dt;self.needs.tick(dt,self.state)
        if now-self.last_fullscreen_check>1:
            self.last_fullscreen_check=now; fg=foreground();quiet=False
            if self.cfg['fullscreen_quiet'] and fg:
                for screen in QApplication.screens():
                    r=screen.geometry()
                    if fg[0]<=r.left()+3 and fg[1]<=r.top()+3 and fg[2]>=r.right()-3 and fg[3]>=r.bottom()-3:quiet=True;break
            if quiet!=self.quiet:
                self.quiet=quiet
                if quiet:
                    self.stop_rage();self.active_sound.stop();self.hide()
                    if self.bubble:self.bubble.hide()
                else:self.show()
        if not self.move_safe(self.posf):
            self.hide()
            if self.bubble:self.bubble.hide()
            return
        if self.bubble and self.bubble.isVisible():self.place_bubble()
        if self.drag_origin is not None:
            if not self.grabbed and is_grab(now-self.press_time):self.begin_grab()
            self.update();return
        if self.landing_until:
            if now<self.landing_until:self.update();return
            self.landing_until=0.;self.state='idle';self.phase=0.;self.next_action=now+4
        if self.quiet or self.paused:return
        if self.rage_start:
            elapsed=now-self.rage_start
            if elapsed>=4.5:self.stop_rage();self.state='purr';self.needs.anger=0;self.play('purr',True);self.next_action=now+5
            else:
                self.state='angry' if elapsed<.8 else 'rage'
                alpha=round(120*min(1,elapsed/1.5,max(0,(4.5-elapsed)/.65)))
                for d in self.dimmers:d.alpha=alpha;d.update()
                self.update();return
        if self.demo_mode:
            elapsed=now-self.demo_start
            if elapsed<8:self.face=('S','SE','E','NE','N','NW','W','SW')[int(elapsed)];self.update();return
            self.demo_mode=False;self.state='idle';self.next_action=now+4
        rects=self.screen_rects()
        busy=self.drag_origin is not None or self.menu_open or (self.chat is not None and self.chat.isVisible()) or self.pending or self.control_busy or (self.control is not None and self.control.isVisible())
        if not busy and not self.hover:
            if self.attention_due and now>=self.attention_due:
                self.attention+=1;self.needs.ignored()
                if self.attention==1:self.perform('angry','ignored',5);self.attention_due=now+18
                elif self.attention==2:self.perform('judge','scold',5);self.attention_due=now+18
                else:
                    self.attention=0;self.attention_due=0
                    if self.cfg['rage_effect'] and now>=self.rage_cooldown:self.start_rage();return
                    self.perform('sad','offended',5)
            if self.chasing:
                c=QCursor.pos();self.target=safe_target(rects,(float(c.x()-W/2),float(c.y()-H/2)),(W,H));self.state='stalk'
                if now>=self.chase_until or self.target is None or math.dist(self.posf,self.target)<18:
                    self.chasing=False;self.target=None;self.perform('play','win',5)
            if self.target and self.cfg['roam']:
                speed=245 if self.state=='run' else 150 if self.state=='stalk' else 110
                old_pos=self.posf
                nxt,done=step_on_desktop(rects,self.posf,self.target,speed*dt,(W,H))
                if nxt is not None:
                    self.face=direction(nxt[0]-old_pos[0],nxt[1]-old_pos[1],self.face);self.move_safe(nxt)
                if done:
                    self.target=None;self.state='jump' if self.perching else 'idle';self.next_action=now+.9 if self.perching else now+random.uniform(4,12)
                    if self.perching:self.play('jump',True)
            elif now>=self.next_action:
                if self.perching and self.state=='jump':
                    self.perching=False;self.perform('peek','land',8);self.update();return
                action=self.planner.choose(self.needs,self.cfg['roam'])
                if action in ('walk','run'):self.new_target();self.state=action
                elif action=='chase':self.chasing=True;self.chase_until=now+6;self.state='stalk';self.next_action=now+7
                elif action=='perch':
                    fg=foreground()
                    if fg:
                        x=(fg[0]+fg[2])/2-W/2;y=fg[1]-132;self.target=safe_target(rects,(x,y),(W,H));self.state='run';self.perching=self.target is not None
                    else:self.new_target()
                elif action=='sleep':
                    self.state='sleep';self.next_action=now+random.uniform(15,35);self.play('purr_sleep')
                    sc=QApplication.screenAt(self.geometry().center())
                    if sc and (sc.name() not in self.favorites or random.random()<.2):
                        self.favorites[sc.name()]=list(self.posf)
                        try:save_json(DATA/'favorites.json',self.favorites)
                        except OSError:pass
                else:self.perform(action,PROPS.get(action,'purr' if action=='purr' else None),random.uniform(5,11),False)
            if now>=self.next_phrase:
                self.next_phrase=now+random.uniform(100,190)
                if self.cfg['spontaneous'] and self.state not in ('sleep','walk','run','stalk'):
                    if self.cfg['spontaneous_ai']:self.send('',True)
                    elif random.random()<.5:
                        self.perform('wait','attention',5);self.say('Человек. Есть минутка?',5000);self.attention=0;self.attention_due=now+18
                    else:self.say(random.choice(['Порядок на территории. Почти.','Я провёл аудит. Нужен сон.','Совещание отменяется.','Не мешай, я очень занят.']))
        if self.bubble and self.bubble.isVisible():self.place_bubble()
        self.update()

    def enterEvent(self,e):
        self.hover=True; self.reset_stroke()
    def leaveEvent(self,e): self.hover=False; self.reset_stroke()

    def reset_stroke(self):
        self.last_hover=None;self.stroke_vector=None;self.stroke_count=0;self.stroke_start=time.monotonic()

    def click_pet(self):
        if self.drag_origin is None and not self.landing_until:self.pet()

    def begin_grab(self):
        if self.grabbed:return
        self.pet_timer.stop();self.grabbed=True;self.state='held';self.face='SE';self.phase=0.
        self.needs.anger=min(100.,self.needs.anger+12);self.needs.mood=max(0.,self.needs.mood-3)
        self.active_sound.stop();self.play('surprise',True);self.update()

    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.pet_timer.stop();self.stop_rage();self.demo_mode=False;self.chasing=False;self.perching=False
            self.attention_due=0;self.attention=0;self.drag_origin=(e.globalPosition().toPoint(),self.pos());self.press_time=time.monotonic()
            self.dragged=False;self.grabbed=False;self.landing_until=0.;self.target=None;self.state='idle';self.reset_stroke()
            self.active_sound.stop()
            if self.bubble:self.bubble.hide()

    def mouseMoveEvent(self,e):
        if self.drag_origin is not None and e.buttons() & Qt.MouseButton.LeftButton:
            start,old=self.drag_origin; delta=e.globalPosition().toPoint()-start
            if delta.manhattanLength()>=DRAG_DISTANCE:
                self.dragged=True;self.begin_grab()
            if self.dragged:
                p=old+delta;self.move_safe((p.x(),p.y()));self.update()
        elif self.hover and not e.buttons() and not self.landing_until and not self.pet_timer.isActive():
            # Require several deliberate back-and-forth strokes. Simply moving
            # toward the cat before grabbing it no longer triggers purring.
            now=time.monotonic(); pt=e.position()
            if now-self.stroke_start>2.5:self.reset_stroke()
            if self.last_hover is not None:
                delta=pt-self.last_hover
                if delta.manhattanLength()>=7:
                    old=self.stroke_vector
                    if old is not None and old.x()*delta.x()+old.y()*delta.y()<0:self.stroke_count+=1
                    self.stroke_vector=delta;self.last_hover=pt
                    if self.stroke_count>=3 and now-self.last_pet>4:
                        self.reset_stroke();self.pet()
            else:self.last_hover=pt

    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.drag_origin is not None:
            was_grabbed=release_action(self.grabbed or self.dragged,time.monotonic()-self.press_time)=='land'
            if was_grabbed and not self.grabbed:self.begin_grab()
            self.drag_origin=None;self.grabbed=False;self.dragged=False;self.reset_stroke()
            self.move_safe(self.posf);now=time.monotonic();self.next_action=now+5
            if was_grabbed:
                self.state='land';self.face='SE';self.phase=0.;self.landing_until=now+.75;self.play('land',True);self.update()
            else:
                self.pet_timer.start(QApplication.instance().doubleClickInterval())

    def mouseDoubleClickEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.pet_timer.stop();self.drag_origin=None;self.grabbed=False;self.dragged=False;self.landing_until=0.;self.open_chat()

    def paintEvent(self,event):
        p=QPainter(self)
        state=self.state;fps=12 if state=='run' else 8 if state in ('walk','stalk','rage','play','jump','scratch','laptop','held','land') else 4
        frame=min(5,int(self.phase*fps)) if state=='land' else int(self.phase*fps)%6
        image=pixmap(state,self.face,frame)
        if image.isNull():image=pixmap('idle',self.face,frame)
        p.drawPixmap(0,0,W,H,image);p.end()


class Chat(QDialog):
    def __init__(self,cat):
        super().__init__(None); self.cat=cat; self.setWindowTitle(f'{cat.cfg["name"]} • DesktopCat'); self.resize(450,480)
        self.setStyleSheet('QDialog {background:#242331;} QLabel {color:#e6e5ec;} QPlainTextEdit, QLineEdit {background:#171722;color:#e5e8e9;border:1px solid #4d495e;border-radius:8px;padding:8px;} QPushButton {background:#5abb86;color:#14251e;border:0;border-radius:8px;padding:9px;} QPushButton:disabled {background:#3a394a;color:#a6a4b0;}')
        layout=QVBoxLayout(self); title=QLabel(f'{cat.cfg["name"]}  /  котоманагер'); f=title.font(); f.setPointSize(15); f.setBold(True); title.setFont(f); layout.addWidget(title)
        self.model_status=QLabel('LLM: '+cat.cfg.get('provider','ollama')); self.model_status.setWordWrap(True); layout.addWidget(self.model_status)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); layout.addWidget(self.log,1)
        row=QHBoxLayout(); self.entry=QLineEdit(); self.entry.setPlaceholderText('Напиши коту…'); self.entry.setMaxLength(3000); self.entry.returnPressed.connect(self.submit); row.addWidget(self.entry,1)
        self.button=QPushButton('Отправить'); self.button.clicked.connect(self.submit); row.addWidget(self.button); layout.addLayout(row)
        settings=QPushButton('Mars Control Center…'); settings.clicked.connect(cat.open_control); layout.addWidget(settings)
        self.refresh(); self.button.setEnabled(not cat.pending)
    def refresh(self):
        text='\n\n'.join(('Ты' if m['role']=='user' else self.cat.cfg['name'])+': '+m['content'] for m in self.cat.history)
        self.log.setPlainText(text or 'Мур. Привет!'); self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
    def submit(self):
        msg=self.entry.text().strip()
        if not msg or self.cat.pending or self.cat.control_busy: return
        self.entry.clear(); self.log.appendPlainText('\nТы: '+msg+'\n\n'+self.cat.cfg['name']+' думает…'); self.button.setEnabled(False); self.cat.send(msg)
    def finish(self,status,failed=None):
        self.refresh(); self.model_status.setText(status); self.button.setEnabled(True)
        if failed:
            self.log.appendPlainText('\nНе отправлено: '+failed)
            if not self.entry.text(): self.entry.setText(failed)
        self.entry.setFocus()

if __name__=='__main__':
    import multiprocessing, traceback
    multiprocessing.freeze_support()
    def report_error(typ,value,tb):
        try:
            DATA.mkdir(parents=True,exist_ok=True)
            with (DATA/'errors.log').open('a',encoding='utf-8') as f:f.write(time.strftime('%Y-%m-%d %H:%M:%S ')+''.join(traceback.format_exception(typ,value,tb))+'\n')
        except OSError:pass
        sys.__excepthook__(typ,value,tb)
    sys.excepthook=report_error
    app=QApplication(sys.argv); app.setApplicationName('MarsDesktopCat'); app.setQuitOnLastWindowClosed(False)
    DATA.mkdir(parents=True,exist_ok=True); lock=QLockFile(str(DATA/'mars.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None,'Mars','Марс уже запущен. Закрой предыдущий экземпляр.');sys.exit(1)
    cat=Cat(); cat.show(); QTimer.singleShot(800,lambda:cat.say('Марс на рабочем месте. Двойной клик — поговорить.',6500))
    sys.exit(app.exec())
