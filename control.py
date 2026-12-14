"""Basic control center: providers, local memory and autonomous planning."""
import threading, time
from PySide6.QtCore import Signal, QObject, Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,QCheckBox,QSpinBox,QPushButton,QPlainTextEdit,QTabWidget,QWidget,QInputDialog,QMessageBox,QFileDialog,QListWidget,QListWidgetItem,QScrollArea)
from providers import ChatGPT, models, put_secret, del_secret
class Bridge(QObject):
    done=Signal(object,object)
class Control(QDialog):
    def __init__(self,cat):
        super().__init__(cat);self.cat=cat;self.setWindowTitle('Mars Control Center • 0.4');self.resize(660,500);self.running=False
        self.setStyleSheet('QDialog,QWidget{background:#211e2c;color:#e2e0e9} QLineEdit,QPlainTextEdit,QListWidget,QComboBox,QSpinBox{background:#171521;color:#71ed83;padding:5px;border:1px solid #554665} QPushButton{background:#375b45;color:white;padding:8px;border-radius:5px} QPushButton:disabled{background:#48434e}')
        self.bridge=Bridge(self);self.bridge.done.connect(self.finished)
        root=QVBoxLayout(self);tabs=QTabWidget();root.addWidget(tabs);self.status=QLabel('');self.status.setWordWrap(True);root.addWidget(self.status)
        ai=QWidget();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(ai);tabs.addTab(scroll,'AI / модели');f=QFormLayout(ai);self.provider=QComboBox();self.provider.addItems(['ollama','openrouter','chatgpt']);self.provider.setCurrentText(cat.cfg.get('provider','ollama'));f.addRow('Провайдер',self.provider)
        self.fields={}
        for k,title in [('model','Ollama model'),('openrouter_model','OpenRouter model'),('chatgpt_model','ChatGPT model')]:
            field=QLineEdit(str(cat.cfg.get(k,'')));self.fields[k]=field;f.addRow(title,field)
        self.key=QLineEdit();self.key.setEchoMode(QLineEdit.EchoMode.Password);self.key.setPlaceholderText('Новый ключ (пусто — не менять)');f.addRow('OpenRouter API key',self.key)
        self.btns=[]
        def button(label,fn):
            b=QPushButton(label);b.clicked.connect(fn);self.btns.append(b);f.addRow(b);return b
        button('Сохранить настройки',self.save)
        button('Получить список моделей выбранного провайдера',self.model_list)
        button('Continue with ChatGPT',lambda:self.task(lambda:ChatGPT(cat.data_dir).sign_in(),lambda v:self.status.setText('ChatGPT: '+str(v))))
        button('Выйти из ChatGPT',lambda:self.task(lambda:ChatGPT(cat.data_dir).sign_out(),lambda v:self.status.setText('Выход выполнен' if v else 'Локальные токены удалены; удалённый отзыв не подтверждён.')))
        button('Удалить сохранённый ключ OpenRouter',lambda:self.task(lambda:del_secret('openrouter'),lambda v:self.status.setText('Ключ удалён из хранилища.')))
        self.cloud=QCheckBox('Передавать релевантную память и недавний чат облачной модели');self.cloud.setChecked(bool(cat.cfg.get('cloud_memory',False)));f.addRow(self.cloud)
        self.semantic=QCheckBox('Локальные семантические embeddings (после установки модели)');self.semantic.setChecked(bool(cat.cfg.get('semantic_memory',False)));f.addRow(self.semantic)
        self.auto=QCheckBox('Самостоятельные запросы к выбранной LLM');self.auto.setChecked(bool(cat.cfg.get('spontaneous_ai',False)));f.addRow(self.auto)
        self.limit=QSpinBox();self.limit.setRange(0,100);self.limit.setValue(int(cat.cfg.get('daily_ai_limit',8)));f.addRow('Лимит авто-запросов / 24 ч',self.limit)
        button('Скачать локальную модель RAG',self.prepare_semantic)
        self.personality=QPlainTextEdit(cat.cfg['personality']);self.personality.setMaximumHeight(65);f.addRow('Характер',self.personality)
        mem=QWidget();tabs.addTab(mem,'Память / RAG');v=QVBoxLayout(mem);self.list=QListWidget();v.addWidget(self.list)
        row=QHBoxLayout();v.addLayout(row)
        for label,fn in [('Обновить',self.refresh),('Добавить факт',self.add),('Удалить запись',self.delete),('Найти',self.search),('Индексировать',self.index),('Резервная копия',self.backup)]:
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b);self.btns.append(b)
        mind=QWidget();tabs.addTab(mind,'Намерения');lay=QVBoxLayout(mind);self.goal=QLabel();self.goal.setWordWrap(True);lay.addWidget(self.goal);b=QPushButton('Обновить');b.clicked.connect(self.refresh);lay.addWidget(b);lay.addStretch()
        self.refresh()
    def reject(self):
        if not self.running:super().reject()
    def closeEvent(self,e):
        if self.running:e.ignore()
        else:super().closeEvent(e)
    def task(self,fn,callback):
        if self.running or self.cat.pending:self.status.setText('Сначала завершите текущий запрос.');return
        self.running=True;self.cat.control_busy=True;self.callback=callback;self.status.setText('Выполняется запрос…')
        for b in self.btns:b.setEnabled(False)
        def work():
            try:self.bridge.done.emit(fn(),None)
            except Exception as e:self.bridge.done.emit(None,str(e)[:250] if isinstance(e,(RuntimeError,ValueError)) and not type(e).__module__.startswith('jwt') else type(e).__name__)
        threading.Thread(target=work,daemon=True).start()
    def finished(self,result,error):
        self.running=False;self.cat.control_busy=False
        for b in self.btns:b.setEnabled(True)
        if error:self.status.setText('Ошибка: '+error)
        else:self.callback(result)
    def save(self):
        if self.cat.pending or self.running:return self.status.setText('Сначала завершите запрос.')
        key=self.key.text().strip()
        if key:
            try:put_secret('openrouter',key)
            except Exception:return self.status.setText('Не удалось сохранить ключ в защищённом хранилище.')
        self.key.clear();self.cat.cfg.update({k:v.text().strip() for k,v in self.fields.items()});self.cat.cfg.update(provider=self.provider.currentText(),cloud_memory=self.cloud.isChecked(),semantic_memory=self.semantic.isChecked(),spontaneous_ai=self.auto.isChecked(),daily_ai_limit=self.limit.value(),personality=self.personality.toPlainText().strip()[:1000] or self.cat.cfg['personality']);self.cat.persist();
        if self.cat.chat:self.cat.chat.model_status.setText('LLM: '+self.cat.cfg['provider'])
        self.status.setText('Настройки сохранены. Облачный провайдер получает текущее сообщение; память — только по разрешению.')
    def model_list(self):
        p=self.provider.currentText()
        def choose(items):
            if not items:return self.status.setText('Нет моделей.')
            m,ok=QInputDialog.getItem(self,'Модели',p,items,0,False)
            if ok:self.fields[{'ollama':'model','chatgpt':'chatgpt_model','openrouter':'openrouter_model'}[p]].setText(m)
            self.status.setText('Список получен. Нажмите «Сохранить настройки».')
        self.task(lambda:models(p,self.cat.data_dir),choose)
    def refresh(self):
        self.list.clear()
        for id,kind,text,src in self.cat.memory.list():
            item=QListWidgetItem(f'#{id} • {kind} • {src}\n{text}');item.setData(Qt.ItemDataRole.UserRole,id);self.list.addItem(item)
        g=self.cat.memory.goal();self.goal.setText('Намерение: '+str(g.get('intention','нет'))+'\nОставшиеся шаги: '+', '.join(g.get('plan',[]))+'\n'+self.cat.needs.describe()+f'\nАвтозапросы за 24 часа: {self.cat.memory.count("autonomous")}')
    def add(self):
        text,ok=QInputDialog.getMultiLineText(self,'Факт','Что Марс должен помнить?')
        if ok and text.strip():self.cat.memory.add(text);self.refresh()
    def delete(self):
        if self.cat.pending or self.running:return
        item=self.list.currentItem()
        if item and item.data(Qt.ItemDataRole.UserRole) is not None:self.cat.memory.delete(item.data(Qt.ItemDataRole.UserRole));self.refresh()
    def search(self):
        text,ok=QInputDialog.getText(self,'RAG','Запрос:')
        if ok and text:
            def show(items):
                self.list.clear();self.list.addItems([str(i) for i in items]);self.status.setText(f'Найдено: {len(items)}; удаление доступно в обычном списке.'+(' Векторный поиск недоступен, использован FTS5.' if self.semantic.isChecked() and self.cat.memory.semantic_error else ''))
            semantic=self.semantic.isChecked();self.task(lambda:self.cat.memory.retrieve(text,semantic),show)
    def prepare_semantic(self):
        if QMessageBox.question(self,'RAG','Загрузить модель embeddings из интернета? Тексты и воспоминания не отправляются.')!=QMessageBox.StandardButton.Yes:return
        def ready(n):
            self.semantic.setChecked(True);self.status.setText(f'Модель готова ({n} измерений). Сохрани настройки. Можно индексировать память.')
        self.task(self.cat.memory.prepare_semantic,ready)
    def index(self):self.task(self.cat.memory.index,lambda n:self.status.setText(f'Векторизовано записей: {n} (до 100 за запуск).'))
    def backup(self):
        path,_=QFileDialog.getSaveFileName(self,'Копия базы','mars_backup.db','SQLite (*.db)')
        if path:self.task(lambda:self.cat.memory.backup(path),lambda _:self.status.setText('База скопирована. Токены не входят в копию.'))
