"""TechChoice desktop interface."""
import os, sys, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from html import escape
from PySide6.QtCore import Qt, Signal, QObject, QSize
from PySide6.QtGui import QTextDocument, QFont
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPushButton, QLineEdit, QTextEdit, QTextBrowser, QListWidget, QListWidgetItem,
    QScrollArea, QFrame, QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox, QFileDialog, QInputDialog,
    QSplitter, QStackedWidget, QTabWidget, QMenu, QGridLayout, QSizePolicy
)
from core import auth, ai_engine, devices, compare, reports, history, mailer, workspace, config
from core.database import init_db, CRITERIA

LIGHT = dict(bg="#f7f8fc", panel="#ffffff", ink="#20283b", muted="#657087", line="#dce2ed", accent="#4166d5", soft="#e8eefc", hover="#f0f3fa")
DARK = dict(bg="#161b26", panel="#222938", ink="#e8edf8", muted="#a9b3c7", line="#374154", accent="#819dff", soft="#303e62", hover="#2d3546")

def stylesheet(c):
    return f"""
    QWidget {{ background:{c['bg']}; color:{c['ink']}; font-family:'Segoe UI','DejaVu Sans'; font-size:13px; }}
    QFrame#panel,QFrame#bubble {{background:{c['panel']};border:1px solid {c['line']};border-radius:14px;}}
    QLabel {{background:transparent;}} QLabel#title {{font-size:26px;font-weight:700;}}
    QLabel#muted {{color:{c['muted']};}} QLabel#brand {{font-size:21px;font-weight:750;}}
    QPushButton {{background:{c['panel']};color:{c['ink']};border:1px solid {c['line']};border-radius:9px;padding:9px 13px;}}
    QPushButton:hover {{background:{c['hover']};}} QPushButton:disabled {{color:{c['muted']};}}
    QPushButton#primary {{background:{c['accent']};color:#fff;border:none;font-weight:600;}}
    QPushButton#nav {{text-align:left;border:none;background:transparent;padding:12px;}}
    QPushButton#nav:checked {{background:{c['soft']};font-weight:700;}}
    QLineEdit,QTextEdit,QTextBrowser,QComboBox,QSpinBox,QDoubleSpinBox {{background:{c['panel']};border:1px solid {c['line']};border-radius:9px;padding:8px;selection-background-color:{c['soft']};}}
    QListWidget,QTableWidget {{background:{c['panel']};border:1px solid {c['line']};border-radius:10px;outline:none;}}
    QListWidget::item {{padding:10px;border-radius:7px;}} QListWidget::item:selected {{background:{c['soft']};color:{c['ink']};}}
    QHeaderView::section {{background:{c['soft']};border:0;padding:9px;font-weight:600;}}
    QTableWidget::item {{padding:8px;}} QTableWidget::item:selected {{background:{c['soft']};color:{c['ink']};}}
    QScrollArea {{border:none;}}
    QScrollBar:vertical {{background:{c['bg']};width:9px;margin:0;}}
    QScrollBar::handle:vertical {{background:{c['line']};border-radius:4px;min-height:24px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}} QTabWidget::pane {{border:1px solid {c['line']};border-radius:8px;}}
    QTabBar::tab {{padding:10px 16px;background:{c['panel']};}} QTabBar::tab:selected {{border-bottom:3px solid {c['accent']};}}
    """

def label(text, kind=""):
    w=QLabel(text); w.setTextFormat(Qt.TextFormat.PlainText); w.setWordWrap(True)
    if kind: w.setObjectName(kind)
    return w

def button(text, fn, primary=False):
    b=QPushButton(text)
    if primary:b.setObjectName("primary")
    b.clicked.connect(fn); return b

def panel(layout_type=QVBoxLayout):
    w=QFrame();w.setObjectName("panel");l=layout_type(w);l.setContentsMargins(18,18,18,18);l.setSpacing(10);return w,l

def money(v):return f"{v:,.0f}".replace(","," ")+" ₸"
def name(d):return f"{d['brand']} {d['model']}"
def score(v):return "—" if v is None else f"{v:.4f}"

class Tasks(QObject):
    finished=Signal(object,object,object)
    def __init__(self):
        super().__init__();self.pool=ThreadPoolExecutor(max_workers=4);self.finished.connect(self.deliver)
    def run(self,fn,done):
        future=self.pool.submit(fn)
        def finish(f):
            try:r,e=f.result(),None
            except Exception as exc:r,e=None,exc
            self.finished.emit(done,r,e)
        future.add_done_callback(finish)
    def deliver(self,callback,result,error):callback(result,error)

class MessageText(QTextBrowser):
    def __init__(self, markdown):
        super().__init__()
        self.setMarkdown(markdown)
        self.setOpenExternalLinks(False)
        self.setStyleSheet("border:0;background:transparent;")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)
    def fit(self,*args):
        height=int(self.document().size().height())+25
        if self.height()!=height:self.setFixedHeight(max(45,height))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()

class Composer(QTextEdit):
    submitted=Signal()
    def keyPressEvent(self,e):
        if e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit();return
        super().keyPressEvent(e)

class Login(QDialog):
    def __init__(self,app):
        super().__init__();self.setWindowTitle("TechChoice AI");self.resize(440,450)
        l=QVBoxLayout(self);l.setContentsMargins(32,32,32,32)
        l.addWidget(label("TechChoice AI","brand"));l.addWidget(label("Личный помощник в выборе техники","muted"))
        self.tabs=QTabWidget();l.addWidget(self.tabs)
        for register in (False,True):
            w=QWidget();f=QFormLayout(w);n=QLineEdit();e=QLineEdit();p=QLineEdit();p.setEchoMode(QLineEdit.EchoMode.Password)
            if register:f.addRow("Имя",n)
            f.addRow("Электронная почта",e);f.addRow("Пароль",p)
            repeat=QLineEdit();repeat.setEchoMode(QLineEdit.EchoMode.Password)
            if register:f.addRow("Повтор пароля",repeat)
            def submit(reg=register,n=n,e=e,p=p,repeat=repeat):
                try:
                    if reg:auth.register(n.text(),e.text(),p.text(),repeat.text())
                    auth.login(e.text(),p.text());self.accept()
                except Exception as exc:QMessageBox.warning(self,"Проверьте данные",str(exc))
            f.addRow(button("Создать аккаунт" if register else "Войти", lambda checked=False, action=submit: action(), True))
            p.returnPressed.connect(submit)
            if not register:f.addRow(button("Забыли пароль?",lambda:self.reset()))
            self.tabs.addTab(w,"Регистрация" if register else "Вход")
    def reset(self):
        email,ok=QInputDialog.getText(self,"Восстановление","Электронная почта")
        if not ok:return
        try:
            code=auth.request_reset_code(email)
            try:mailer.send_reset_code(email,code)
            except Exception:
                if os.getenv("TECHCHOICE_DEMO")!="1":raise
                QMessageBox.information(self,"Демонстрация",f"Код восстановления: {code}")
            value,ok=QInputDialog.getText(self,"Восстановление","Код из письма")
            if not ok:return
            pw,ok=QInputDialog.getText(self,"Восстановление","Новый пароль",QLineEdit.EchoMode.Password)
            if ok:auth.reset_password(email,value,pw);QMessageBox.information(self,"Готово","Пароль изменён.")
        except Exception as exc:QMessageBox.warning(self,"Восстановление",str(exc))

class ReportDialog(QDialog):
    def __init__(self,main,result):
        super().__init__(main);self.main=main;self.result=result;self.resize(880,650);self.setWindowTitle("Отчёт TechChoice AI")
        l=QVBoxLayout(self);l.addWidget(label("Отчёт по подбору","title"))
        self.doc=QTextDocument(self);self.doc.setHtml(self.html())
        view=QTextBrowser();view.setDocument(self.doc);l.addWidget(view,1)
        row=QHBoxLayout();l.addLayout(row)
        for title,fmt in [("PDF","pdf"),("Excel","xlsx"),("CSV","csv")]:row.addWidget(button("Сохранить "+title,lambda _,f=fmt:self.save(f)))
        row.addStretch();row.addWidget(button("Отправить на почту",self.send,True))
        self.status=label("","muted");l.addWidget(self.status)
    def html(self):
        r=self.result; rows=""
        for entry in r["ranking"]:
            d=entry["device"];rows+=f"<tr><td>{entry['rank']}</td><td>{escape(name(d))}</td><td>{money(d['price'])}</td><td>{score(entry['score'])}</td></tr>"
        bars="".join(f"<p>{escape(name(e['device']))} &nbsp; <span style='color:#4166d5'>{'▰'*max(1,round(15*e['score']))}</span> {score(e['score'])}</p>" for e in r["ranking"] if e["score"] is not None)
        return f"""<html><style>body{{font-family:Arial;color:#20283b}}td,th{{padding:8px;border-bottom:1px solid #d5dce9}}th{{background:#e7edfc}}p{{line-height:140%}}</style><h1>TechChoice AI</h1><h2>Результаты подбора техники</h2><table width="100%" cellspacing="0"><tr><th>Место</th><th>Устройство</th><th>Цена</th><th>Оценка</th></tr>{rows}</table>{bars}<h2>Объяснение</h2><p>{escape(r['explanation']).replace(chr(10),'<br>')}</p></html>"""
    def export(self,path,fmt):
        if fmt=="pdf":
            printer=QPrinter(QPrinter.PrinterMode.HighResolution);printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat);printer.setOutputFileName(path);self.doc.print_(printer)
        else:
            fn=reports.export_xlsx if fmt=="xlsx" else reports.export_csv
            fn(self.result["ranking"],path=path,**{k:self.result[k] for k in ("explanation","method","weights","candidate_count")})
    def save(self,fmt):
        path,_=QFileDialog.getSaveFileName(self,"Сохранить отчёт",f"TechChoice_report.{fmt}",f"Файл (*.{fmt})")
        if not path:return
        try:self.export(path,fmt);self.status.setText("Отчёт сохранён.")
        except Exception as exc:self.status.setText(str(exc))
    def send(self):
        if not os.environ.get("SMTP_USER") or not os.environ.get("SMTP_PASSWORD"):
            if QMessageBox.question(self,"Настройка почты","Для отправки настройте почту. Открыть настройки?")==QMessageBox.StandardButton.Yes:
                self.close();self.main.navigate("Настройки")
            return
        to,ok=QInputDialog.getText(self,"Отправка отчёта","Адрес получателя",text=auth.session.current_user["email"])
        if not ok:return
        folder=tempfile.TemporaryDirectory();path=str(Path(folder.name)/"TechChoice.pdf")
        try:self.export(path,"pdf")
        except Exception as exc:self.status.setText(str(exc));folder.cleanup();return
        self.status.setText("Отправка…")
        def work():
            try:mailer.send_email(to,"Отчёт TechChoice AI","Ваш отчёт во вложении.",path)
            finally:folder.cleanup()
        self.main.tasks.run(work,lambda r,e:self.status.setText(str(e) if e else "Отчёт отправлен."))

class Main(QMainWindow):
    def __init__(self):
        super().__init__();self.uid=auth.session.current_user["id"];self.tasks=Tasks();self.cid=None;self.pending=set();self.selected=[];self.result=None;self.dark=False
        self.setWindowTitle("TechChoice AI");self.resize(1280,820);self.setMinimumSize(980,650)
        root=QWidget();self.setCentralWidget(root);layout=QHBoxLayout(root);layout.setContentsMargins(12,12,12,12)
        sidebar=QFrame();sidebar.setObjectName("panel");sidebar.setFixedWidth(224);side=QVBoxLayout(sidebar);side.addWidget(label("TechChoice AI","brand"));side.addWidget(label("Выбор техники","muted"));layout.addWidget(sidebar)
        self.nav={};self.stack=QStackedWidget();layout.addWidget(self.stack,1)
        self.pages={}
        for title,fn in [("ИИ-консультант",self.chat_page),("Каталог",lambda:self.catalog_page(False)),("Сравнение",self.compare_page),("Избранное",lambda:self.catalog_page(True)),("История",self.history_page)]:
            self.pages[title]=fn()
            self.stack.addWidget(self.pages[title]);b=button(title,lambda _,t=title:self.navigate(t));b.setObjectName("nav");b.setCheckable(True);side.addWidget(b);self.nav[title]=b
        side.addStretch()
        self.pages["Настройки"]=self.settings_page();self.stack.addWidget(self.pages["Настройки"])
        b=button("Настройки",lambda:self.navigate("Настройки"));b.setObjectName("nav");b.setCheckable(True);side.addWidget(b);self.nav["Настройки"]=b
        side.addWidget(label(auth.session.current_user["full_name"],"muted"));side.addWidget(button("Выйти",self.logout))
        self.navigate("ИИ-консультант");self.refresh_chats();self.render_chat()
    def error(self,e):QMessageBox.warning(self,"TechChoice AI",str(e))
    def logout(self):
        self.closing=True;auth.logout();self.close()
    def closeEvent(self,event):
        self.closing=True;super().closeEvent(event)
    def navigate(self,title):
        self.stack.setCurrentWidget(self.pages[title])
        for k,b in self.nav.items():b.setChecked(k==title)
        if title in ("Каталог","Избранное"):self.refresh_catalog(title=="Избранное")
        if title=="Сравнение":self.refresh_selection()
        if title=="История":self.refresh_history()
    def chat_page(self):
        w=QWidget();l=QHBoxLayout(w);l.setContentsMargins(0,0,0,0)
        split=QSplitter();l.addWidget(split)
        left,ls=panel();ls.addWidget(label("Чаты","brand"));ls.addWidget(button("＋ Новый чат",self.new_chat,True))
        self.chat_list=QListWidget();self.chat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);ls.addWidget(self.chat_list,1);self.chat_list.itemClicked.connect(lambda item:self.open_chat(item.data(Qt.ItemDataRole.UserRole)))
        self.chat_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.chat_list.customContextMenuRequested.connect(self.chat_menu)
        split.addWidget(left)
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(12,8,8,8);self.chat_title=label("Чем помочь?","title");rl.addWidget(self.chat_title)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.message_area=QWidget();self.messages_layout=QVBoxLayout(self.message_area);self.messages_layout.setAlignment(Qt.AlignmentFlag.AlignTop);self.messages_layout.setSpacing(14);self.scroll.setWidget(self.message_area);rl.addWidget(self.scroll,1)
        self.status=label("","muted");rl.addWidget(self.status)
        compose,cl=panel();self.input=Composer();self.input.setPlaceholderText("Спросите о ноутбуках, смартфонах или задайте любой вопрос…");self.input.setFixedHeight(86);cl.addWidget(self.input);row=QHBoxLayout();row.addWidget(label("Enter — отправить · Shift+Enter — новая строка","muted"));row.addStretch();self.send_btn=button("Отправить ↑",self.send,True);row.addWidget(self.send_btn);cl.addLayout(row);rl.addWidget(compose);self.input.submitted.connect(self.send)
        split.addWidget(right);split.setSizes([235,760]);return w
    def refresh_chats(self):
        self.chat_list.clear()
        for chat in workspace.list_chats(self.uid):
            item=QListWidgetItem(chat["title"]);item.setToolTip(chat["title"]);item.setData(Qt.ItemDataRole.UserRole,chat["id"]);self.chat_list.addItem(item)
            if chat["id"]==self.cid:self.chat_list.setCurrentItem(item)
    def new_chat(self):
        self.cid=None;self.chat_title.setText("Чем помочь?");self.render_chat();self.refresh_chats()
    def open_chat(self,cid):
        self.cid=cid;self.render_chat()
    def chat_menu(self,pos):
        item=self.chat_list.itemAt(pos)
        if not item:return
        cid=item.data(Qt.ItemDataRole.UserRole);menu=QMenu(self);rename=menu.addAction("Переименовать");delete=menu.addAction("Удалить");action=menu.exec(self.chat_list.mapToGlobal(pos))
        if action==rename:
            title,ok=QInputDialog.getText(self,"Название чата","Название",text=item.text())
            if ok:workspace.rename_chat(self.uid,cid,title);self.refresh_chats();self.render_chat()
        elif action==delete and QMessageBox.question(self,"Удалить чат","Удалить эту переписку?")==QMessageBox.StandardButton.Yes:
            if cid in self.pending:self.error("Дождитесь ответа.");return
            workspace.delete_chat(self.uid,cid)
            if self.cid==cid:self.new_chat()
            else:self.refresh_chats()
    def render_chat(self):
        while self.messages_layout.count():
            item=self.messages_layout.takeAt(0)
            widget=item.widget()
            if widget:
                widget.hide();widget.setParent(None);widget.deleteLater()
        if self.cid is None:
            self.chat_title.setText("Чем помочь?")
            self.messages_layout.addWidget(label("Подберите подходящую технику","title"))
            self.messages_layout.addWidget(label("Опишите бюджет и задачи. Я сравню модели из каталога и объясню выбор.","muted"))
            for q in ("Ноутбук для учёбы до 400 000 ₸","Смартфон с хорошей камерой до 300 000 ₸","Ноутбук для программирования до 500 000 ₸"):
                self.messages_layout.addWidget(button(q,lambda _,q=q:self.input.setPlainText(q)))
        else:
            chats=workspace.list_chats(self.uid);self.chat_title.setText(next((c["title"] for c in chats if c["id"]==self.cid),"Чат"))
            for message in workspace.messages(self.uid,self.cid):self.bubble(message)
        busy=self.cid in self.pending;self.send_btn.setEnabled(not busy);self.status.setText("Готовлю ответ…" if busy else "")
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))
    def bubble(self,m):
        box,l=panel();box.setObjectName("bubble");l.setAlignment(Qt.AlignmentFlag.AlignTop);box.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum);l.addWidget(label("Вы" if m["role"]=="user" else "TechChoice AI","muted"))
        if m["role"]=="user":
            box.setStyleSheet("QFrame#bubble {background:"+ (DARK if self.dark else LIGHT)["soft"] +";}")
            l.addWidget(label(m["content"]))
        else:
            content=m["content"]
            if m.get("result") and m["result"].get("parsed") is not None:
                content=content.replace("\n","  \n")
            text=MessageText(content);l.addWidget(text)
            text.fit()
            row=QHBoxLayout();row.addWidget(button("Копировать",lambda _,t=m["content"]:QApplication.clipboard().setText(t)))
            if self.cid is not None:
                recent=workspace.messages(self.uid,self.cid)
                if recent and m["id"]==recent[-1]["id"] and len(recent)>=2 and recent[-2]["role"]=="user":
                    row.addWidget(button("Повторить запрос",lambda _,q=recent[-2]["content"]:self.repeat(q)))
            row.addStretch();l.addLayout(row)
            result=m.get("result")
            if result and result.get("ranking"):
                for entry in result["ranking"]:
                    d=entry["device"];r=QHBoxLayout();r.addWidget(label(f"{entry['rank']}. {name(d)}  ·  {money(d['price'])}  ·  {score(entry['score'])}"),1);r.addWidget(button("＋",lambda _,d=d:self.add_compare([d["id"]])));l.addLayout(r)
                row=QHBoxLayout();row.addWidget(button("Сравнить модели",lambda _,r=result:self.add_compare([e["device"]["id"] for e in r["ranking"]])));row.addWidget(button("Отчёт",lambda _,r=result:self.report(r)));l.addLayout(row)
        self.messages_layout.addWidget(box,0,Qt.AlignmentFlag.AlignTop)
    def repeat(self,prompt):
        self.input.setPlainText(prompt);self.send()
    def send(self):
        prompt=self.input.toPlainText().strip()
        if not prompt or self.cid in self.pending:return
        if self.cid is None:self.cid=workspace.new_chat(self.uid,prompt[:60])
        cid=self.cid;context=[];previous=None
        for m in workspace.messages(self.uid,cid):
            if m["role"]=="user":previous=m["content"]
            elif previous is not None and m["role"]=="assistant":context.append({"user":previous,"assistant":m["content"]});previous=None
        workspace.append_message(self.uid,cid,"user",prompt);self.input.clear();self.pending.add(cid);self.refresh_chats();self.render_chat()
        def work():return ai_engine.converse(prompt,context,user_id=self.uid)
        def done(result,error):
            self.pending.discard(cid)
            try:
                answer=("Не удалось получить ответ. Проверьте интернет и настройки Gemini." if ai_engine.provider_name() else "Для свободного диалога подключите Gemini в настройках.") if error else result["explanation"]
                workspace.append_message(self.uid,cid,"assistant",answer,result if not error else None)
            except Exception:return
            if getattr(self,"closing",False):return
            self.refresh_chats()
            if self.cid==cid:self.render_chat()
        self.tasks.run(work,done)
    def report(self,result):
        ReportDialog(self,result).exec()
    def catalog_page(self,fav):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(label("Избранное" if fav else "Каталог устройств","title"));l.addWidget(label("Учебный каталог · цены в тенге","muted"))
        row=QHBoxLayout();q=QLineEdit();q.setPlaceholderText("Поиск по бренду или модели");typ=QComboBox();typ.addItems(["Все","Ноутбуки","Смартфоны"]);budget=QSpinBox();budget.setRange(0,10000000);budget.setSingleStep(50000);budget.setSpecialValueText("Любая цена")
        sort=QComboBox();sort.addItems(["По цене","По рейтингу","Цена/производительность"])
        row.addWidget(q,1);row.addWidget(typ);row.addWidget(budget);row.addWidget(sort);l.addLayout(row)
        table=QTableWidget(0,7);table.setHorizontalHeaderLabels(["Устройство","Цена","ОЗУ","Память","Производительность","Батарея","Рейтинг"]);table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);table.verticalHeader().hide();l.addWidget(table,1)
        row=QHBoxLayout();row.addWidget(button("Сравнить выбранные",lambda:self.add_compare(self.table_ids(table)),True));row.addWidget(button("★ Избранное",lambda:self.favorite(table,fav)));row.addStretch()
        if not fav:
            row.addWidget(button("Импорт Excel",self.import_catalog))
            row.addWidget(button("Добавить",lambda:self.edit_device(None)))
            row.addWidget(button("Изменить",lambda:self.edit_device(self.table_ids(table)[0]) if self.table_ids(table) else None))
            row.addWidget(button("Удалить",lambda:self.delete_devices(table)))
        l.addLayout(row);setattr(self,"fav_controls" if fav else "catalog_controls",(q,typ,budget,table,sort))
        q.textChanged.connect(lambda:self.refresh_catalog(fav));typ.currentIndexChanged.connect(lambda:self.refresh_catalog(fav));budget.valueChanged.connect(lambda:self.refresh_catalog(fav));sort.currentIndexChanged.connect(lambda:self.refresh_catalog(fav));return w
    def table_ids(self,table):
        return [table.item(i.row(),0).data(Qt.ItemDataRole.UserRole) for i in table.selectionModel().selectedRows()]
    def refresh_catalog(self,fav):
        q,t,b,table,sort=self.fav_controls if fav else self.catalog_controls
        rows=devices.search_devices(text=q.text() or None,type=[None,"laptop","phone"][t.currentIndex()],price_max=b.value() or None,limit=-1)
        if fav:
            favorites=set(workspace.favorite_ids(self.uid));rows=[d for d in rows if d["id"] in favorites]
        if sort.currentIndex()==1:rows.sort(key=lambda d:d.get("rating") or 0,reverse=True)
        if sort.currentIndex()==2:rows.sort(key=lambda d:(d.get("cpu_score") or 0)/d["price"],reverse=True)
        table.setRowCount(len(rows))
        for i,d in enumerate(rows):
            vals=[name(d),money(d["price"]),d["ram"],d["storage"],d["cpu_score"],d["battery"],d["rating"]]
            for j,v in enumerate(vals):
                item=QTableWidgetItem(str(v) if v is not None else "—");item.setData(Qt.ItemDataRole.UserRole,d["id"]);table.setItem(i,j,item)
            table.setRowHeight(i,44)
    def import_catalog(self):
        path,_=QFileDialog.getOpenFileName(self,"Выберите Excel с каталогом","","Excel (*.xlsx)")
        if not path:return
        try:
            count=devices.import_xlsx(path);self.invalidate_comparison();self.refresh_catalog(False)
            QMessageBox.information(self,"Импорт",f"Добавлено устройств: {count}")
        except Exception as exc:self.error(exc)
    def favorite(self,table,fav):
        for did in self.table_ids(table):workspace.toggle_favorite(self.uid,did)
        self.refresh_catalog(fav)
    def edit_device(self,did):
        d=devices.get_devices([did])[0] if did else {};dialog=QDialog(self);dialog.setWindowTitle("Устройство");form=QFormLayout(dialog);typ=QComboBox();typ.addItems(["Ноутбук","Смартфон"]);typ.setCurrentIndex(1 if d.get("type")=="phone" else 0);form.addRow("Тип",typ);fields={}
        for key,title in [("brand","Бренд"),("model","Модель")]+[(k,title) for k,title,_ in CRITERIA]:
            e=QLineEdit(str(d.get(key) if d.get(key) is not None else ""));fields[key]=e;form.addRow(title,e)
        has=QCheckBox();has.setChecked(bool(d.get("has_ai")));form.addRow("ИИ-функции",has)
        def save():
            try:
                data={k:(v.text().strip() if k in ("brand","model") else float(v.text().replace(",",".")) if v.text().strip() else None) for k,v in fields.items()};data.update(type=["laptop","phone"][typ.currentIndex()],has_ai=has.isChecked())
                from core.validators import require_fields,validate_price
                require_fields(brand=data["brand"],model=data["model"],price=data["price"])
                data["price"]=validate_price(data["price"])
                if did:devices.update_device(did,**data)
                else:devices.add_device(**data)
                dialog.accept();self.invalidate_comparison();self.refresh_catalog(False)
            except Exception as exc:self.error(exc)
        form.addRow(button("Сохранить",save,True));dialog.exec()
    def delete_devices(self,table):
        ids=self.table_ids(table)
        if ids and QMessageBox.question(self,"Удаление","Удалить выбранные устройства?")==QMessageBox.StandardButton.Yes:
            for did in ids:devices.delete_device(did)
            self.selected=[did for did in self.selected if did not in ids];self.invalidate_comparison();self.refresh_catalog(False)
    def add_compare(self,ids):
        combined=list(dict.fromkeys(self.selected+ids));rows=devices.get_devices(combined)
        if len({d["type"] for d in rows})>1:
            if len({d["type"] for d in devices.get_devices(ids)})>1:self.error("Выберите устройства одного типа.");return
            if QMessageBox.question(self,"Сравнение","Заменить предыдущий список?")!=QMessageBox.StandardButton.Yes:return
            combined=ids
        self.selected=combined;self.invalidate_comparison();self.navigate("Сравнение")
    def compare_page(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(label("Сравнение устройств","title"));split=QSplitter();l.addWidget(split,1)
        left,lc=panel();self.selection=QListWidget();lc.addWidget(label("Выбранные модели","brand"));lc.addWidget(self.selection);lc.addWidget(button("Очистить список",self.clear_selected));self.method=QComboBox();self.method.addItems(["TOPSIS","WSM"]);lc.addWidget(self.method);self.weights={}
        for k,title,_ in CRITERIA:
            row=QHBoxLayout();row.addWidget(label(title),1);spin=QSpinBox();spin.setRange(0,10);spin.setValue(3 if k in ("price","cpu_score") else 1);row.addWidget(spin);lc.addLayout(row);self.weights[k]=spin
        lc.addWidget(button("Рассчитать рейтинг",self.calculate,True));split.addWidget(left)
        right,rc=panel();self.compare_text=QTextBrowser();rc.addWidget(self.compare_text,1);row=QHBoxLayout();row.addWidget(button("Сохранить в истории",self.save_comparison));row.addWidget(button("Отчёт",lambda:self.report(self.result) if self.result else self.error("Сначала рассчитайте рейтинг."),True));rc.addLayout(row);split.addWidget(right);split.setSizes([340,650])
        for spin in self.weights.values():spin.valueChanged.connect(self.invalidate_comparison)
        self.method.currentIndexChanged.connect(self.invalidate_comparison);return w
    def invalidate_comparison(self):
        self.result=None;self.compare_text.setPlainText("Настройте критерии и рассчитайте рейтинг.")
    def refresh_selection(self):
        self.selection.clear()
        for d in devices.get_devices(self.selected):self.selection.addItem(name(d))
        if self.result is None:self.invalidate_comparison()
    def clear_selected(self):self.selected=[];self.invalidate_comparison();self.refresh_selection()
    def calculate(self):
        try:
            method=self.method.currentText().lower();weights={k:s.value() for k,s in self.weights.items()};ranking=compare.rank_devices(self.selected,weights,method);applied=compare.effective_weights([r["device"] for r in ranking],weights);explanation=compare.explain_ranking(ranking,applied,method)+"\n"+ai_engine.LIMITS
            self.result=dict(ranking=ranking,weights=applied,method=method,candidate_count=len(ranking),explanation=explanation)
            rows="".join(f"<tr><td>{r['rank']}</td><td>{escape(name(r['device']))}</td><td>{money(r['device']['price'])}</td><td>{score(r['score'])}</td></tr>" for r in ranking)
            comparison=compare.compare_methods(self.selected,weights)
            other="wsm" if method=="topsis" else "topsis"
            alternative=f"Первый по {other.upper()}: {name(comparison[other][0]['device'])}."
            headers="".join(f"<th>{escape(name(r['device']))}</th>" for r in ranking)
            specs=""
            for k,title,direction in CRITERIA:
                values=[r["device"].get(k) for r in ranking]
                known=[v for v in values if v is not None]
                best=(min(known) if direction=="min" else max(known)) if known else None
                specs+=f"<tr><td>{escape(title)}</td>"+"".join(f"<td style='color:#29824c;font-weight:bold'>{v:g}</td>" if v is not None and v==best else f"<td>{v if v is not None else '—'}</td>" for v in values)+"</tr>"
            self.compare_text.setHtml(f"<h2>Рейтинг</h2><table width='100%' cellpadding='7'><tr><th>Место</th><th>Модель</th><th>Цена</th><th>Оценка</th></tr>{rows}</table><p>{escape(alternative)}</p><h3>Характеристики</h3><table cellpadding='5'><tr><th>Критерий</th>{headers}</tr>{specs}</table><h3>Объяснение</h3><p>{escape(explanation).replace(chr(10),'<br>')}</p>")
        except Exception as exc:self.error(exc)
    def save_comparison(self):
        if not self.result:self.error("Сначала рассчитайте рейтинг.");return
        try:compare.save_comparison(self.uid,self.result["ranking"],self.result["weights"],self.result["method"]);QMessageBox.information(self,"Готово","Сравнение сохранено.")
        except Exception as exc:self.error(exc)
    def history_page(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(label("История действий","title"));self.history_list=QListWidget();l.addWidget(self.history_list,1);l.addWidget(button("Очистить историю",self.clear_history));return w
    def clear_history(self):
        if QMessageBox.question(self,"История","Очистить историю действий?")==QMessageBox.StandardButton.Yes:
            history.clear_history(self.uid);self.refresh_history()
    def refresh_history(self):
        self.history_list.clear()
        for r in history.get_history(self.uid):
            self.history_list.addItem(f"{r['created_at']} · {r['query']}\n{r['result']}")
    def set_theme(self,checked):
        self.dark=checked;QApplication.instance().setStyleSheet(stylesheet(DARK if checked else LIGHT));self.render_chat()
    def settings_page(self):
        w=QWidget();l=QVBoxLayout(w);l.addWidget(label("Настройки","title"));tabs=QTabWidget();l.addWidget(tabs,1)
        mail=QWidget();f=QFormLayout(mail);host=QLineEdit(os.getenv("SMTP_HOST","smtp.gmail.com"));port=QSpinBox();port.setRange(1,65535);port.setValue(int(os.getenv("SMTP_PORT","587")));user=QLineEdit(os.getenv("SMTP_USER",""));pwd=QLineEdit(os.getenv("SMTP_PASSWORD",""));pwd.setEchoMode(QLineEdit.EchoMode.Password)
        f.addRow(label("Укажите SMTP-сервер и пароль приложения почтового аккаунта. Для Gmail: smtp.gmail.com, порт 587.","muted"))
        for title,control in [("Сервер",host),("Порт",port),("Адрес отправителя",user),("Пароль приложения",pwd)]:f.addRow(title,control)
        status=label("","muted");f.addRow(status)
        def save():
            try:config.save_mail(host.text(),port.value(),user.text(),pwd.text());status.setText("Настройки сохранены.")
            except Exception as exc:status.setText(str(exc))
        def test():
            args=(host.text(),port.value(),user.text(),pwd.text());status.setText("Проверка подключения…");self.tasks.run(lambda:mailer.test_connection(*args),lambda r,e:status.setText(str(e) if e else "Подключение успешно."))
        f.addRow(button("Проверить подключение",test));f.addRow(button("Сохранить",save,True));tabs.addTab(mail,"Почта")
        gem=QWidget();g=QFormLayout(gem);key=QLineEdit(os.getenv("GEMINI_API_KEY",""));key.setEchoMode(QLineEdit.EchoMode.Password);model=QComboBox();model.setEditable(True);model.addItems(ai_engine.GEMINI_FALLBACKS);model.setCurrentText(os.getenv("GEMINI_MODEL",ai_engine.GEMINI_FALLBACKS[0]));gst=label("","muted")
        g.addRow("API-ключ",key);g.addRow("Модель",model);g.addRow(gst)
        def models():
            k=key.text();gst.setText("Загрузка моделей…")
            def done(r,e):
                if e:gst.setText("Не удалось загрузить модели. Проверьте ключ и интернет.");return
                model.clear();model.addItems(r);gst.setText("Модели загружены.")
            self.tasks.run(lambda:ai_engine.list_gemini_models(k),done)
        def save_ai():
            try:config.save_gemini(key.text(),model.currentText());gst.setText("Настройки сохранены.")
            except Exception as exc:gst.setText(str(exc))
        g.addRow(button("Загрузить модели",models))
        def test_ai():
            k,m=key.text(),model.currentText();gst.setText("Проверка…")
            self.tasks.run(lambda:ai_engine.test_gemini(k,m),lambda r,e:gst.setText("Не удалось подключиться. Проверьте ключ и модель." if e else "Подключение успешно."))
        g.addRow(button("Проверить подключение",test_ai));g.addRow(button("Сохранить",save_ai,True));tabs.addTab(gem,"Gemini")
        profile=QWidget();pf=QFormLayout(profile);n=QLineEdit(auth.session.current_user["full_name"]);e=QLineEdit(auth.session.current_user["email"]);pf.addRow("Имя",n);pf.addRow("Почта",e)
        def save_profile():
            try:auth.update_profile(n.text(),e.text());QMessageBox.information(self,"Профиль","Сохранено.")
            except Exception as exc:self.error(exc)
        pf.addRow(button("Сохранить профиль",save_profile))
        def change_password():
            old,ok=QInputDialog.getText(self,"Смена пароля","Текущий пароль",QLineEdit.EchoMode.Password)
            if not ok:return
            new,ok=QInputDialog.getText(self,"Смена пароля","Новый пароль",QLineEdit.EchoMode.Password)
            if ok:
                try:auth.change_password(old,new);QMessageBox.information(self,"Готово","Пароль изменён.")
                except Exception as exc:self.error(exc)
        pf.addRow(button("Сменить пароль",change_password));theme=QCheckBox("Тёмная тема");theme.toggled.connect(self.set_theme);pf.addRow(theme);tabs.addTab(profile,"Профиль и оформление");return w

def run():
    init_db();workspace.init_workspace()
    app=QApplication(sys.argv);app.setStyle("Fusion");app.setStyleSheet(stylesheet(LIGHT))
    while Login(app).exec()==QDialog.DialogCode.Accepted:
        main=Main();main.show();app.exec()
        if auth.session.is_authenticated:break

if __name__=="__main__":run()
