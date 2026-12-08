import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from pathlib import Path
from core import auth, workspace, ai_engine
from core.database import init_db,set_db_path

@pytest.fixture
def database(tmp_path):
    set_db_path(tmp_path/"test.db");init_db();workspace.init_workspace()
    auth.logout()
    a=auth.register("Первый","first@example.kz","Passw0rd1","Passw0rd1")
    b=auth.register("Второй","second@example.kz","Passw0rd1","Passw0rd1")
    return a,b

def test_chat_and_favorites_isolation(database):
    a,b=database
    cid=workspace.new_chat(a,"Запрос")
    workspace.append_message(a,cid,"user","Вопрос")
    workspace.append_message(a,cid,"assistant","Ответ",{"ranking":[]})
    assert workspace.messages(a,cid)[1]["result"]=={"ranking":[]}
    assert not workspace.messages(b,cid)
    workspace.rename_chat(b,cid,"Подмена")
    assert workspace.list_chats(a)[0]["title"]=="Запрос"
    workspace.toggle_favorite(a,1)
    assert workspace.favorite_ids(a)==[1] and not workspace.favorite_ids(b)
    workspace.delete_chat(a,cid)
    assert not workspace.messages(a,cid)

def test_modern_chat_and_report(database,tmp_path,monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from ui.modern import Main,ReportDialog
    import time
    monkeypatch.delenv("GEMINI_API_KEY",raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY",raising=False)
    app=QApplication.instance() or QApplication([])
    auth.login("first@example.kz","Passw0rd1")
    main=Main();main.show();app.processEvents()
    main.input.setPlainText("Ноутбук до 300000");main.send()
    end=time.monotonic()+5
    while main.pending and time.monotonic()<end:
        app.processEvents();time.sleep(.02)
    assert not main.pending
    cid=main.cid
    result=workspace.messages(main.uid,cid)[-1]["result"]
    assert len(result["ranking"])==1
    main.new_chat();main.open_chat(cid)
    assert main.messages_layout.count()==2
    main.add_compare([1,2,3]);main.calculate()
    assert main.result and len(main.result["ranking"])==3
    dialog=ReportDialog(main,main.result)
    for fmt in ("pdf","xlsx","csv"):
        path=tmp_path/f"report.{fmt}";dialog.export(str(path),fmt);assert path.stat().st_size>100
    main.navigate("Каталог");main.navigate("Сравнение")
    assert main.result is not None
    main.close();app.processEvents()

def test_import_catalog(database,tmp_path):
    from openpyxl import Workbook
    from core import devices
    w=Workbook();w.active.append(["type","brand","model","price","ram"])
    w.active.append(["laptop","Test","Sample",200000,16])
    path=tmp_path/"import.xlsx";w.save(path)
    assert devices.import_xlsx(path)==1
    assert devices.search_devices(text="Sample")[0]["ram"]==16


def test_registration_button_creates_account(database, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QMessageBox, QDialog
    from ui.modern import Login

    app = QApplication.instance() or QApplication([])
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args[-1]))
    dialog = Login(app)
    dialog.tabs.setCurrentIndex(1)
    registration_page = dialog.tabs.widget(1)
    fields = registration_page.findChildren(QLineEdit)
    for field, value in zip(fields, ["Новый пользователь", "new@example.kz", "Passw0rd1", "Passw0rd1"]):
        field.setText(value)
    create = next(b for b in registration_page.findChildren(QPushButton) if b.text() == "Создать аккаунт")
    create.click()
    assert not messages
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert auth.session.current_user["email"] == "new@example.kz"
    auth.logout()


def test_login_button_authenticates_existing_account(database, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QMessageBox, QDialog
    from ui.modern import Login

    app = QApplication.instance() or QApplication([])
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args[-1]))
    dialog = Login(app)
    page = dialog.tabs.widget(0)
    fields = [field for field in page.findChildren(QLineEdit) if page.layout().indexOf(field) >= 0]
    for field, value in zip(fields, ["first@example.kz", "Passw0rd1"]):
        field.setText(value)
    next(b for b in page.findChildren(QPushButton) if b.text() == "Войти").click()
    assert not messages
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert auth.session.current_user["email"] == "first@example.kz"
    auth.logout()
