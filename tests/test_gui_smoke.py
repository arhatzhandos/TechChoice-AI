"""Проверка окон и кнопок (п. 17 Frontend). Пропускается, если нет дисплея."""
import pytest
tk = pytest.importorskip("tkinter")
from tkinter import messagebox
from core import auth
from core.database import set_db_path

@pytest.fixture
def app(tmp_path, monkeypatch):
    for n in ("showinfo", "showwarning", "showerror"): monkeypatch.setattr(messagebox, n, lambda *a, **k: None)
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    set_db_path(tmp_path / "gui.db"); auth.logout()
    from ui.app import App
    try: a = App()
    except tk.TclError: pytest.skip("нет графического дисплея")
    yield a; a.destroy()

def test_full_user_flow(app):
    reg = app.frames["RegisterFrame"]; app.show("RegisterFrame")
    for e, v in zip((reg.name, reg.email, reg.pw, reg.pw2), ("Тест Студент", "s@t.kz", "Passw0rd1", "Passw0rd1")): e.insert(0, v)
    reg.submit(); app.update()
    login = app.frames["LoginFrame"]; login.pw.insert(0, "Passw0rd1"); login.submit(); app.update()
    assert auth.session.is_authenticated
    main = app.frames["MainFrame"]
    for key in main.pages: main.show_page(key); app.update()          # все разделы открываются
    dev = main.pages["devices"]; main.show_page("devices")
    assert len(dev.tree.get_children()) == 20
    dev.type_var.set("Ноутбуки"); dev.search(True); assert len(dev.tree.get_children()) == 10
    dev.tree.selection_set(dev.tree.get_children()[:3]); dev.to_compare()
    cmp_ = main.pages["compare"]; main.show_page("compare"); cmp_.run(); app.update()
    assert len(cmp_.rank_tree.get_children()) == 3 and app.last_result
    main.pages["ai"].text.insert("1.0", "ноутбук для учёбы до 400000"); main.pages["ai"].ask()
    for _ in range(100):
        app.update(); import time; time.sleep(0.05)
        if main.pages["ai"].result: break
    assert main.pages["ai"].result["ranking"]
    main.logout(); app.update()
    assert not auth.session.is_authenticated

def test_wrong_password_message(app):
    reg = auth.register("Аня", "a@b.kz", "Passw0rd1", "Passw0rd1")
    lf = app.frames["LoginFrame"]; lf.email.insert(0, "a@b.kz"); lf.pw.insert(0, "badpass111"); lf.submit()
    assert lf.msg.cget("text") == "Неверный пароль"
    lf.pw.delete(0, "end"); lf.submit(); assert "Заполните" in lf.msg.cget("text")


def test_followup_preserves_ranking_and_logout_clears_session(app, monkeypatch):
    from core import ai_engine, history
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    auth.register("Первый", "first@test.kz", "Passw0rd1", "Passw0rd1")
    second_id = auth.register("Второй", "second@test.kz", "Passw0rd1", "Passw0rd1")
    auth.login("first@test.kz", "Passw0rd1")
    app.show("MainFrame")
    main = app.frames["MainFrame"]
    cmp_page = main.pages["compare"]
    app.compare_ids = [1, 2, 3]
    main.show_page("compare")
    cmp_page.run()
    assert cmp_page.ranking and cmp_page.explanation.get("1.0", "end").strip()

    ai_page = main.pages["ai"]
    main.show_page("ai")
    res = ai_engine.recommend("Ноутбук до 500000")
    ai_page.done(res, None, "Ноутбук до 500000")
    previous_rows = ai_page.tree.get_children()
    previous_result = app.last_result
    ai_page.done({"parsed": None, "ranking": [], "explanation": "Ответ", "provider": "Gemini"},
                 None, "Почему?")
    assert ai_page.result is res
    assert ai_page.tree.get_children() == previous_rows
    assert app.last_result is previous_result
    assert "Почему?" in ai_page.expl.get("1.0", "end")
    ai_page.open_report()
    reports_page = main.pages["reports"]
    assert reports_page.to.get() == "first@test.kz"
    reports_page.to.delete(0, "end")
    reports_page.to.insert(0, "another@test.kz")

    # Начатый до выхода запрос не должен отобразиться у другого пользователя.
    queued = []
    monkeypatch.setattr(app, "run_bg", lambda work, done: queued.append(done))
    ai_page.text.insert("1.0", "ноутбук до 300000")
    ai_page.ask()
    main.logout()
    auth.login("second@test.kz", "Passw0rd1")
    app.show("MainFrame")
    queued[0](res, None)
    assert ai_page.result is None
    assert not ai_page.tree.get_children()
    assert not cmp_page.ranking and not cmp_page.rank_tree.get_children()
    assert not app.compare_ids and app.last_result is None
    main.show_page("compare")
    cmp_page.save()
    assert not history.get_history(second_id, action="compare")
    main.show_page("reports")
    assert reports_page.to.get() == "second@test.kz"


def test_new_chat_and_changed_weights_clear_obsolete_results(app, monkeypatch):
    from core import ai_engine
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    auth.register("Студент", "student@test.kz", "Passw0rd1", "Passw0rd1")
    auth.login("student@test.kz", "Passw0rd1")
    app.show("MainFrame")
    main = app.frames["MainFrame"]
    app.compare_ids = [1, 2, 3]
    main.show_page("compare")
    cmp_page = main.pages["compare"]
    cmp_page.run()
    assert app.last_result
    cmp_page.vars["price"].set(10)
    assert cmp_page.ranking is None and app.last_result is None
    assert cmp_page.save_btn.instate(["disabled"])
    main.show_page("ai")
    ai_page = main.pages["ai"]
    result = ai_engine.recommend("Ноутбук до 300000")
    ai_page.done(result, None, "Ноутбук до 300000")
    assert len(ai_page.tree.get_children()) == 1
    assert ai_page.tree.item(ai_page.tree.get_children()[0])["values"][3] == "—"
    ai_page.reset_chat()
    assert app.last_result is None and ai_page.result is None
    assert ai_page.reason.get("1.0", "end").strip() == ""
