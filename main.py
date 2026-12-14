"""DesktopCat v0.1. Run with Python 3.11+ and PySide6."""
import sys, os, math, random, time, threading, queue
from pathlib import Path
from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, QTimer, QUrl
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QIcon, QPixmap, QAction
from PySide6.QtWidgets import (QApplication, QWidget, QDialog, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QPlainTextEdit, QMenu, QSystemTrayIcon, QInputDialog, QMessageBox)
from PySide6.QtMultimedia import QSoundEffect
from brain import reply, local_models, load_json, save_json, load_history, MAX_MESSAGES
from movement import approach, contains, nearest_visible

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share'))) / 'DesktopCat'
CONFIG = DATA / 'config.json'; HISTORY = DATA / 'history.json'
DEFAULT = load_json(ROOT / 'config.json', {})
W,H = 154,122


def color(s): return QColor(s)

class Cat(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(W,H); self.setMouseTracking(True)
        custom = load_json(CONFIG, {})
        self.cfg = {**DEFAULT, **(custom if isinstance(custom,dict) else {})}
        self.history = load_history(HISTORY)
        self.responses = queue.Queue(); self.pending = False
        self.chat = None; self.bubble = None; self.tray = None
        self.state = 'idle'; self.face = 1; self.phase = 0.; self.target = None
        self.drag_origin = None; self.dragged = False; self.menu_open = False; self.hover = False
        self.last_pet = 0.; self.last_hover = None; self.last_sound = 0.
        self.next_action = time.monotonic()+3; self.next_phrase = time.monotonic()+random.uniform(55,100)
        self.last_tick = time.monotonic()
        self.sounds = {}
        for name in ('meow','purr','chirp'):
            effect = QSoundEffect(self); effect.setSource(QUrl.fromLocalFile(str(ROOT/'assets'/f'{name}.wav')))
            effect.setVolume(float(self.cfg.get('volume',.28))); self.sounds[name] = effect
        screen = QApplication.primaryScreen().availableGeometry()
        self.posf = (float(screen.right()-W-35), float(screen.bottom()-H-12))
        self.move(round(self.posf[0]),round(self.posf[1]))
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.response_timer = QTimer(self); self.response_timer.timeout.connect(self.poll); self.response_timer.start(100)
        self.make_tray()
        self.setToolTip('Двойной клик — разговор. ПКМ — меню. Перетащи или погладь мышью.')

    def persist(self):
        try: save_json(CONFIG,self.cfg)
        except OSError as e: self.say(f'Не удалось сохранить настройки: {e}')

    def make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable(): return
        icon=QPixmap(48,48); icon.fill(Qt.GlobalColor.transparent)
        p=QPainter(icon); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color('#e99b52')); p.drawEllipse(6,13,36,31)
        for coords in [[(7,22),(8,3),(22,15)],[(26,15),(40,3),(41,22)]]:
            path=QPainterPath(QPointF(*coords[0])); [path.lineTo(*pt) for pt in coords[1:]]; path.closeSubpath(); p.drawPath(path)
        p.setBrush(color('#402c26')); p.drawEllipse(15,24,5,7); p.drawEllipse(28,24,5,7); p.end()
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
        for key,label in [('roam','Гулять по мониторам'),('sound','Кошачьи звуки'),('spontaneous','Самостоятельные реплики')]:
            action=menu.addAction(label); action.setCheckable(True); action.setChecked(bool(self.cfg[key]))
            action.toggled.connect(lambda checked,k=key:self.toggle(k,checked))
            menu.aboutToShow.connect(lambda a=action,k=key:a.setChecked(bool(self.cfg[k])))
        menu.addSeparator(); menu.addAction('Выбрать модель Ollama', self.choose_model)
        menu.addAction('Вернуть на главный экран',self.home); menu.addAction('Очистить память', self.clear_memory)
        menu.addSeparator(); menu.addAction('Выход', QApplication.instance().quit)
        return menu

    def toggle(self,key,value):
        self.cfg[key]=value
        if key=='roam' and not value: self.target=None; self.state='idle'
        if key=='sound' and not value:
            for s in self.sounds.values(): s.stop()
        self.persist()

    def contextMenuEvent(self,event):
        menu=self.build_menu(); menu.exec(event.globalPos()); menu.deleteLater()

    def choose_model(self):
        if self.pending: self.say('Сначала дождись ответа.'); return
        current=str(self.cfg.get('model',''))
        name,ok=QInputDialog.getText(self,'Модель Ollama','Имя из ollama list (пусто — автоматический выбор):',text=current)
        if ok: self.cfg['model']=name.strip(); self.persist(); self.say('Модель: '+(name.strip() or 'авто'))

    def clear_memory(self):
        if self.pending: self.say('Сначала дождись ответа.'); return
        if QMessageBox.question(self,'Память','Удалить локальную историю разговоров?') == QMessageBox.StandardButton.Yes:
            self.history=[]
            try: save_json(HISTORY,[])
            except OSError as e: self.say(f'Ошибка сохранения: {e}'); return
            if self.chat: self.chat.refresh()
            self.say('Начнём с чистого листа.')

    def home(self):
        r=QApplication.primaryScreen().availableGeometry(); self.posf=(float(r.right()-W-20),float(r.bottom()-H-12))
        self.target=None; self.state='idle'; self.move(round(self.posf[0]),round(self.posf[1])); self.show()

    def play(self,name,force=False):
        now=time.monotonic()
        if not self.cfg['sound'] or (not force and now-self.last_sound<8): return
        effect=self.sounds[name]
        if not any(s.isPlaying() for s in self.sounds.values()): effect.play(); self.last_sound=now

    def pet(self):
        now=time.monotonic(); self.last_pet=now; self.target=None; self.state='purr'; self.next_action=now+4
        self.play('purr',True)
        if random.random()<.30: self.say(random.choice(['Мр-р-р…','Вот так, ещё немного.','Мур.']),2500)

    def say(self,text,ms=5500):
        if self.bubble: self.bubble.close(); self.bubble.deleteLater()
        self.bubble=QLabel(None,Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.bubble.setWordWrap(True); self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        text=str(text); self.bubble.setText(text[:320]+('…' if len(text)>320 else ''))
        self.bubble.setStyleSheet('QLabel {background: #fff6e6; color: #38291f; border: 1px solid #d6aa81; border-radius: 12px; padding: 10px 13px; font-size: 13px;}')
        self.bubble.setFixedWidth(min(310,max(125,len(text)*7))); self.bubble.adjustSize()
        self.place_bubble(); self.bubble.show()
        b=self.bubble; QTimer.singleShot(ms,b.hide)

    def place_bubble(self):
        if not self.bubble: return
        center=self.geometry().center(); screen=QApplication.screenAt(center) or QApplication.primaryScreen()
        r=screen.availableGeometry(); b=self.bubble
        x=max(r.left(),min(center.x()-b.width()//2,r.right()-b.width()+1))
        y=self.y()-b.height()+2
        if y<r.top(): y=self.y()+H-8
        y=max(r.top(),min(y,r.bottom()-b.height()+1)); b.move(x,y)

    def open_chat(self):
        self.target=None; self.state='idle'
        if not self.chat: self.chat=Chat(self)
        self.chat.show(); self.chat.raise_(); self.chat.activateWindow(); self.chat.entry.setFocus()

    def send(self,message):
        if self.pending: return
        self.pending=True; self.state='idle'; self.target=None
        snapshot=list(self.history); cfg=dict(self.cfg); mood='спокоен и готов поболтать'
        def work():
            try: self.responses.put(('reply',message,*reply(cfg['name'],cfg['personality'],cfg['model'],snapshot,message,mood)))
            except Exception as e: self.responses.put(('error',message,str(e)))
        threading.Thread(target=work,daemon=True).start()
        self.say('М-м-м… думаю.',3500)

    def poll(self):
        while True:
            try: item=self.responses.get_nowait()
            except queue.Empty: break
            if item[0]=='models':
                if self.chat: self.chat.model_status.setText(item[1])
                continue
            self.pending=False
            if item[0]=='reply':
                _,message,model,answer=item
                self.history=(self.history+[{'role':'user','content':message},{'role':'assistant','content':answer}])[-MAX_MESSAGES:]
                warning=''
                try: save_json(HISTORY,self.history)
                except OSError: warning=' • Не удалось записать историю на диск'
                if self.chat: self.chat.finish(f'Локально: {model}'+warning)
                self.state='purr' if 'мур' in answer.lower() else 'idle'; self.next_action=time.monotonic()+5
                if self.state=='purr': self.play('purr')
                self.say(answer,8500)
            else:
                _,message,error=item
                if self.chat: self.chat.finish('Ошибка: '+error, failed=message)
                self.say('Не могу связаться с мозгом. Подробности в чате.',6500)

    def screen_rects(self):
        return [(r.x(),r.y(),r.width(),r.height()) for r in (s.geometry() for s in QApplication.screens())]

    def new_target(self):
        screens=QApplication.screens(); current=QApplication.screenAt(self.geometry().center())
        others=[s for s in screens if s!=current]
        s=random.choice(others) if others and random.random()<.40 else (current or random.choice(screens))
        r=s.availableGeometry(); x=random.randint(r.left(),max(r.left(),r.right()-W+1))
        y=random.randint(r.top(),max(r.top(),r.bottom()-H+1))
        self.target=(float(x),float(y)); self.state=random.choice(['walk','walk','run']); self.face=1 if x>=self.posf[0] else -1

    def tick(self):
        now=time.monotonic(); dt=min(.12,now-self.last_tick); self.last_tick=now; self.phase+=dt
        rects=self.screen_rects(); center=(self.posf[0]+W/2,self.posf[1]+H/2)
        if rects and not any(contains(r,center) for r in rects) and not self.drag_origin: self.home()
        busy=self.drag_origin is not None or self.menu_open or (self.chat is not None and self.chat.isVisible()) or self.pending
        if not busy and not self.hover:
            if self.target and self.cfg['roam']:
                speed=245 if self.state=='run' else 120
                nxt,done=approach(self.posf,self.target,speed*dt)
                c=(nxt[0]+W/2,nxt[1]+H/2)
                if not any(contains(r,c) for r in rects):
                    # Monitor layouts with gaps cannot be traversed visibly. Hop to destination screen's nearest edge.
                    tc=(self.target[0]+W/2,self.target[1]+H/2)
                    dest=next((r for r in rects if contains(r,tc)),None)
                    if dest:
                        # One pixel inside the destination, allowing partial visibility at edges.
                        edge=nearest_visible([dest],c); nxt=(edge[0]-W/2,edge[1]-H/2)
                    else: done=True; nxt=self.posf
                self.posf=nxt; self.move(round(nxt[0]),round(nxt[1]))
                if done: self.target=None; self.state='idle'; self.next_action=now+random.uniform(4,12)
            elif now>=self.next_action:
                choice=random.random()
                if self.cfg['roam'] and choice<.60: self.new_target()
                elif choice<.75: self.state='sleep'; self.next_action=now+random.uniform(12,30)
                elif choice<.86: self.state='purr'; self.play('purr'); self.next_action=now+5
                else: self.state='idle'; self.play(random.choice(['meow','chirp'])); self.next_action=now+random.uniform(7,15)
            if now>=self.next_phrase:
                self.next_phrase=now+random.uniform(65,150)
                if self.cfg['spontaneous'] and self.state not in ('sleep','walk','run'):
                    self.say(random.choice(['Мяу. Просто проверяю, что ты здесь.','Пожалуй, пора вздремнуть.','На другом мониторе что-то интересное?','Мрр… Я тут.','У меня сегодня очень важные кошачьи дела.']))
        if self.bubble and self.bubble.isVisible(): self.place_bubble()
        self.update()

    def enterEvent(self,e):
        self.hover=True; self.last_hover=None
        if self.state=='sleep': self.state='idle'
    def leaveEvent(self,e): self.hover=False; self.last_hover=None
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            self.drag_origin=(e.globalPosition().toPoint(),self.pos()); self.dragged=False; self.target=None; self.state='idle'
    def mouseMoveEvent(self,e):
        if self.drag_origin is not None and e.buttons() & Qt.MouseButton.LeftButton:
            start,old=self.drag_origin; delta=e.globalPosition().toPoint()-start
            if delta.manhattanLength()>4: self.dragged=True
            if self.dragged:
                p=old+delta; self.posf=(float(p.x()),float(p.y())); self.move(p)
        elif self.hover:
            pt=e.position(); now=time.monotonic()
            if self.last_hover is not None and (pt-self.last_hover).manhattanLength()>4 and now-self.last_pet>3: self.pet()
            self.last_hover=pt
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            if self.drag_origin is not None and not self.dragged: self.pet()
            self.drag_origin=None; self.next_action=time.monotonic()+5
    def mouseDoubleClickEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton: self.drag_origin=None; self.open_chat()

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(48,28,20,45)); p.drawEllipse(QRectF(21,101,110,12))
        p.translate(W/2,0); p.scale(self.face,1); p.translate(-W/2,0)
        t=self.phase; walking=self.state in ('walk','run') and self.target is not None and not self.hover and not self.menu_open
        stride=math.sin(t*(17 if self.state=='run' else 10)) if walking else 0
        sleeping=self.state=='sleep'; happy=self.state=='purr'
        bob=abs(stride)*3 if walking else math.sin(t*2)*.7
        p.translate(0,-bob+(8 if sleeping else 0))
        outline='#805036'; orange='#e99a50'; cream='#ffe0b0'; dark='#4d3025'; stripe='#b96b35'
        def ellipse(x,y,w,h,fill,edge=outline,width=1.6):
            p.setBrush(color(fill)); p.setPen(QPen(color(edge),width) if edge else Qt.PenStyle.NoPen); p.drawEllipse(QRectF(x,y,w,h))
        def path(points,fill,edge=outline,width=1.6):
            q=QPainterPath(QPointF(*points[0])); [q.lineTo(*a) for a in points[1:]]; q.closeSubpath()
            p.setBrush(color(fill)); p.setPen(QPen(color(edge),width) if edge else Qt.PenStyle.NoPen); p.drawPath(q)
        def line(x1,y1,x2,y2,fill=dark,width=1.6):
            pen=QPen(color(fill),width); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen); p.drawLine(QPointF(x1,y1),QPointF(x2,y2))
        # Tail, drawn with a rounded stroke behind the body.
        wag=math.sin(t*(4 if happy else 2))*9
        tail=QPainterPath(QPointF(45,76)); tail.cubicTo(16,87,9,47+wag,24,37+wag); tail.cubicTo(35,29+wag,43,38+wag,34,45+wag)
        for c,w in [(outline,15),(orange,12)]:
            pen=QPen(color(c),w); pen.setCapStyle(Qt.PenCapStyle.RoundCap); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(tail)
        if sleeping:
            ellipse(32,61,81,38,orange); ellipse(43,75,46,22,cream,None)
        else:
            for x,shift in [(45, stride*9),(61,-stride*9),(89,-stride*9),(103,stride*9)]:
                ellipse(x+shift,78,15,23,orange); ellipse(x+shift-1,91,17,10,cream)
            ellipse(35,55,80,40,orange); ellipse(53,76,45,17,cream,None)
            for x in (49,61): line(x,59,x+5,70,stripe,4)
        # Head and ears.
        hy=57 if sleeping else 40
        path([(86,hy+10),(83,hy-19),(102,hy-4)],orange)
        path([(109,hy-4),(132,hy-19),(133,hy+12)],orange)
        path([(88,hy+1),(88,hy-11),(98,hy-2)],'#edaaa2',None)
        path([(117,hy-2),(129,hy-11),(128,hy+2)],'#edaaa2',None)
        ellipse(79,hy-3,58,47,orange)
        ellipse(91,hy+20,36,21,cream,None)
        for x in (102,109,116): line(x,hy,x-1,hy+7,stripe,3)
        blink=(t%5.1)<.12
        for x in (94,119):
            if sleeping or happy or blink:
                q=QPainterPath(QPointF(x-5,hy+17)); q.quadTo(x,hy+22 if sleeping else hy+12,x+5,hy+17)
                p.setPen(QPen(color(dark),2)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(q)
            else:
                ellipse(x-4,hy+10,9,12,'#fcf4da',None); ellipse(x-1,hy+11,5,10,'#46644b',None); ellipse(x,hy+12,3,7,dark,None)
        path([(104,hy+23),(114,hy+23),(109,hy+28)],'#ad655d',None)
        line(109,hy+28,109,hy+31); line(109,hy+31,104,hy+33); line(109,hy+31,114,hy+33)
        for side in (-1,1):
            for j in range(2): line(109+side*14,hy+26+j*4,109+side*30,hy+22+j*8,outline,1.3)
        if sleeping or happy:
            p.setPen(color('#8c684e')); font=p.font(); font.setPointSize(10); font.setBold(True); p.setFont(font)
            p.drawText(QRectF(45,8,50,24),Qt.AlignmentFlag.AlignCenter,'z Z' if sleeping else '♡')
        p.end()

class Chat(QDialog):
    def __init__(self,cat):
        super().__init__(None); self.cat=cat; self.setWindowTitle(f'{cat.cfg["name"]} • DesktopCat'); self.resize(450,480)
        self.setStyleSheet('QDialog {background:#fffaf1;} QLabel {color:#62452f;} QPlainTextEdit, QLineEdit {background:white;color:#35271f;border:1px solid #dfc5ad;border-radius:8px;padding:8px;} QPushButton {background:#e8a05d;color:#35271f;border:0;border-radius:8px;padding:9px;} QPushButton:disabled {background:#e4d8c8;color:#8f8276;}')
        layout=QVBoxLayout(self); title=QLabel(f'{cat.cfg["name"]}  /  локальный кот'); f=title.font(); f.setPointSize(15); f.setBold(True); title.setFont(f); layout.addWidget(title)
        self.model_status=QLabel('Ollama • проверка моделей…'); self.model_status.setWordWrap(True); layout.addWidget(self.model_status)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); layout.addWidget(self.log,1)
        row=QHBoxLayout(); self.entry=QLineEdit(); self.entry.setPlaceholderText('Напиши коту…'); self.entry.setMaxLength(3000); self.entry.returnPressed.connect(self.submit); row.addWidget(self.entry,1)
        self.button=QPushButton('Отправить'); self.button.clicked.connect(self.submit); row.addWidget(self.button); layout.addLayout(row)
        settings=QPushButton('Модель Ollama…'); settings.clicked.connect(self.change_model); layout.addWidget(settings)
        self.refresh(); self.button.setEnabled(not cat.pending)
        self.check_models()
    def change_model(self): self.cat.choose_model(); self.check_models()
    def check_models(self):
        cfg=dict(self.cat.cfg); self.model_status.setText('Проверяю локальные модели…')
        def work():
            try:
                models=local_models(); label='Выбор: '+(cfg['model'] or 'авто')+' • '+(', '.join(models) or 'нет локальных моделей')
            except Exception as e: label=str(e)
            self.cat.responses.put(('models',label))
        threading.Thread(target=work,daemon=True).start()
    def refresh(self):
        text='\n\n'.join(('Ты' if m['role']=='user' else self.cat.cfg['name'])+': '+m['content'] for m in self.cat.history)
        self.log.setPlainText(text or 'Мур. Привет!'); self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
    def submit(self):
        msg=self.entry.text().strip()
        if not msg or self.cat.pending: return
        self.entry.clear(); self.log.appendPlainText('\nТы: '+msg+'\n\n'+self.cat.cfg['name']+' думает…'); self.button.setEnabled(False); self.cat.send(msg)
    def finish(self,status,failed=None):
        self.refresh(); self.model_status.setText(status); self.button.setEnabled(True)
        if failed:
            self.log.appendPlainText('\nНе отправлено: '+failed)
            if not self.entry.text(): self.entry.setText(failed)
        self.entry.setFocus()

if __name__=='__main__':
    app=QApplication(sys.argv); app.setApplicationName('DesktopCat'); app.setQuitOnLastWindowClosed(False)
    cat=Cat(); cat.show(); QTimer.singleShot(800,lambda:cat.say('Мяу! Двойной клик — поболтать.',6500))
    sys.exit(app.exec())
