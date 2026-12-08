import pytest
from core import auth, compare, ai_engine, history, reports, mailer
from core.exceptions import MailError
from core.database import init_db, set_db_path
from core.devices import search_devices, add_device
from core.exceptions import AuthError, ValidationError

@pytest.fixture(autouse=True)
def db(tmp_path):
    set_db_path(tmp_path / "t.db"); init_db(); auth.logout(); yield

def reg(email="a@b.com"): return auth.register("Alice", email, "Passw0rd1", "Passw0rd1")

def test_register_and_duplicate():
    reg()
    with pytest.raises(ValidationError): reg()

def test_password_rules_and_mismatch():
    with pytest.raises(ValidationError): auth.register("Al", "x@y.com", "short", "short")
    with pytest.raises(ValidationError): auth.register("Al", "x@y.com", "Passw0rd1", "Other0000")

def test_login_wrong_password_and_unknown():
    reg()
    with pytest.raises(AuthError): auth.login("a@b.com", "wrongpass1")
    with pytest.raises(AuthError): auth.login("none@b.com", "Passw0rd1")

def test_protected_requires_login_and_logout():
    reg()
    with pytest.raises(AuthError): auth.get_profile()
    auth.login("a@b.com", "Passw0rd1"); assert auth.get_profile()["email"] == "a@b.com"
    auth.logout()
    with pytest.raises(AuthError): auth.get_profile()

def test_change_password():
    reg(); auth.login("a@b.com", "Passw0rd1")
    with pytest.raises(AuthError): auth.change_password("bad", "NewPass123")
    auth.change_password("Passw0rd1", "NewPass123"); auth.logout()
    auth.login("a@b.com", "NewPass123")

def test_reset_code():
    reg(); code = auth.request_reset_code("a@b.com")
    with pytest.raises(AuthError): auth.reset_password("a@b.com", "000000x", "NewPass123")
    auth.reset_password("a@b.com", code, "NewPass123"); auth.login("a@b.com", "NewPass123")
    with pytest.raises(AuthError): auth.reset_password("a@b.com", code, "Another123")  # код одноразовый

def test_search_filters_and_injection_safe():
    r = search_devices(type="laptop", price_max=450000, ram_min=16)
    assert r and all(d["type"] == "laptop" and d["price"] <= 450000 and d["ram"] >= 16 for d in r)
    assert search_devices(text="'; DROP TABLE devices;--") == []
    assert search_devices(type="laptop")  # таблица жива
    with pytest.raises(ValidationError): search_devices(sort_by="price; DROP TABLE users")

def test_add_device_validation():
    with pytest.raises(ValidationError): add_device(type="laptop", brand="X", model="Y", price=-5)

def _mk(price, cpu, ram):
    return add_device(type="laptop", brand="T", model=f"m{price}", price=price, cpu_score=cpu, ram=ram)

def test_dominant_device_wins_both_methods():
    good, bad = _mk(100, 1000, 32), _mk(200, 500, 8)
    w = {"price": 1, "cpu_score": 1, "ram": 1}
    for m in ("wsm", "topsis"):
        assert compare.rank_devices([bad, good], w, m)[0]["device"]["id"] == good

def test_wsm_manual_example():
    a, b = _mk(100, 10, 8), _mk(200, 20, 16)
    r = compare.rank_devices([a, b], {"price": 1, "cpu_score": 1}, "wsm")
    assert {x["device"]["id"]: x["score"] for x in r} == {a: 0.5, b: 0.5}
    r = compare.rank_devices([a, b], {"price": 1, "cpu_score": 3}, "wsm")
    assert r[0]["device"]["id"] == b and r[0]["score"] == 0.75

def test_rank_errors():
    with pytest.raises(ValidationError): compare.rank_devices([1], {"price": 1})
    with pytest.raises(ValidationError): compare.rank_devices([1, 11], {"price": 1})  # laptop + phone

def test_budget_parsing():
    p = ai_engine.parse_query_rules
    assert p("ноутбук до 500 000 ₸")["price_max"] == 500000
    assert p("смартфон до 200к")["price_max"] == 200000
    assert p("телефон до 1.5 млн")["price_max"] == 1500000
    assert p("смартфон для фото")["type"] == "phone"

def test_recommend_fallback_without_api(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False); monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = ai_engine.recommend("Нужен ноутбук для программирования до 500 000 ₸, лёгкий")
    assert res["parsed"]["source"] == "rules"
    assert res["ranking"] and all(r["device"]["price"] <= 500000 for r in res["ranking"])
    assert "Ограничения" in res["explanation"]

def test_recommend_no_results():
    assert ai_engine.recommend("ноутбук до 1000")["ranking"] == []

def test_history_and_report(tmp_path):
    uid = reg(); ai_engine.recommend("смартфон для камеры до 400000", user_id=uid)
    assert history.get_history(uid, action="ai_query")
    res = ai_engine.recommend("смартфон для камеры до 400000")
    assert reports.export_csv(res["ranking"], out_dir=tmp_path).endswith(".csv")

def test_kazakh_query_parsing():
    p = ai_engine.parse_query_rules
    r = p("500 000 теңгеге дейін жеңіл ноутбук")
    assert r["type"] == "laptop" and r["price_max"] == 500000 and "weight" in r["weights"]
    assert p("смартфон 200к дейін, камера жақсы")["price_max"] == 200000

def test_offline_explanation_has_strengths():
    res = ai_engine.recommend("ноутбук для учёбы до 400000")
    assert res["ranking"] and "Ограничения" in res["explanation"]


# ---- расчёты: ручной пример из отчёта (раздел 6) ----
def test_topsis_manual_example_from_report():
    ids = [_mk_full(329000, 11500, 1.77), _mk_full(649000, 18000, 1.2), _mk_full(549000, 17500, 2.4)]
    w = {"price": 0.4, "cpu_score": 0.4, "weight": 0.2}
    t = {x["device"]["id"]: x["score"] for x in compare.rank_devices(ids, w, "topsis")}
    assert [t[i] for i in ids] == [0.5917, 0.4611, 0.4433]
    wsm = compare.rank_devices(ids, w, "wsm")
    assert wsm[0]["device"]["id"] == ids[1] and t[ids[0]] > t[ids[1]]   # методы расходятся, как в отчёте

def _mk_full(price, cpu, weight):
    return add_device(type="laptop", brand="T", model=f"x{price}", price=price, cpu_score=cpu, weight=weight)

# ---- база данных ----
def test_device_update_and_delete():
    from core.devices import update_device, delete_device, get_devices
    i = _mk(100, 10, 8); update_device(i, price=150, rating=4.5)
    assert get_devices([i])[0]["price"] == 150
    delete_device(i); assert get_devices([i]) == []

def test_history_text_filter_and_clear():
    uid = reg()
    history.add_entry(uid, "ai_query", "ноутбук для кода", "HP"); history.add_entry(uid, "compare", "wsm", "Acer")
    assert len(history.get_history(uid, text="кода")) == 1 and len(history.get_history(uid, action="compare")) == 1
    history.clear_history(uid); assert history.get_history(uid) == []

def test_xlsx_export(tmp_path):
    res = ai_engine.recommend("ноутбук до 500000")
    p = reports.export_xlsx(res["ranking"], out_dir=tmp_path, explanation="тест")
    from openpyxl import load_workbook
    assert load_workbook(p).active.max_row >= len(res["ranking"]) + 1

# ---- почта ----
def test_mail_not_configured(monkeypatch):
    for k in ("SMTP_USER", "SMTP_PASSWORD"): monkeypatch.delenv(k, raising=False)
    with pytest.raises(MailError): mailer.send_email("a@b.com", "t", "b")

def test_mail_bad_address_and_missing_attachment(monkeypatch):
    monkeypatch.setenv("SMTP_USER", "u@x.com"); monkeypatch.setenv("SMTP_PASSWORD", "p")
    with pytest.raises(MailError): mailer.send_email("не-почта", "t", "b")
    with pytest.raises(MailError): mailer.send_email("a@b.com", "t", "b", attachment="/нет/файла.xlsx")

def test_mail_sent_with_attachment(monkeypatch, tmp_path):
    sent = []
    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, u, p): pass
        def send_message(self, m): sent.append(m)
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("SMTP_USER", "u@x.com"); monkeypatch.setenv("SMTP_PASSWORD", "p")
    f = tmp_path / "r.csv"; f.write_text("a;b")
    mailer.send_email("a@b.com", "Отчёт", "текст", attachment=str(f))
    assert sent and sent[0]["To"] == "a@b.com" and list(sent[0].iter_attachments())


# ---- Gemini (сеть подменена) ----
import io, json as _json, urllib.error as _ue

class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False

def _gem(text): return _Resp(_json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode())

def test_gemini_used_when_key_set(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    answers = iter(['{"type":"phone","price_max":200000,"weights":{"camera":5,"price":2}}', "Лучший — тест. Ограничения: данные учебные."])
    seen = []
    def fake(req, timeout=0):
        seen.append(req.full_url); assert req.headers["X-goog-api-key"] == "k"; return _gem(next(answers))
    monkeypatch.setattr(ai_engine.urllib.request, "urlopen", fake)
    res = ai_engine.recommend("смартфон с хорошей камерой")
    assert res["parsed"]["source"] == "llm" and res["parsed"]["provider"] == "Gemini"
    assert all(r["device"]["type"] == "phone" and r["device"]["price"] <= 200000 for r in res["ranking"])
    assert "generativelanguage.googleapis.com" in seen[0]

def test_gemini_tries_next_model_on_404(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setattr(ai_engine, "_WORKING_GEMINI", None)
    calls = []
    def fake(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) == 1: raise _ue.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b'{"error":{"message":"not found"}}'))
        return _gem("ok")
    monkeypatch.setattr(ai_engine.urllib.request, "urlopen", fake)
    assert ai_engine._call_gemini("s", "u") == "ok" and len(calls) == 2 and calls[0] != calls[1]

def test_gemini_error_falls_back_to_rules(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    def fake(req, timeout=0): raise _ue.HTTPError(req.full_url, 429, "limit", {}, io.BytesIO(b'{"error":{"message":"quota"}}'))
    monkeypatch.setattr(ai_engine.urllib.request, "urlopen", fake)
    res = ai_engine.recommend("ноутбук для учёбы до 400000")
    assert res["parsed"]["source"] == "rules" and res["ranking"] and "429" in ai_engine.LAST_ERROR


def test_single_candidate_and_offline_question(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    res = ai_engine.converse("Ноутбук до 300 000")
    assert len(res["ranking"]) == 1
    assert res["ranking"][0]["device"]["model"] == "IdeaPad Slim 3 15"
    assert res["ranking"][0]["score"] is None
    assert res["method"] is None and res["weights"] == {}
    assert "Рейтинг TOPSIS не рассчитывался" in res["explanation"]
    res = ai_engine.converse("Какой ноутбук до 500 000 посоветуешь?")
    assert len(res["ranking"]) == 5
    assert max(row["device"]["price"] for row in res["ranking"]) <= 500000
    with pytest.raises(RuntimeError):
        ai_engine.converse("Что такое ноутбук?")
    assert not ai_engine.converse("Ноутбук до 1000")["ranking"]


def test_offline_budget_units():
    parse = ai_engine.parse_query_rules
    assert parse("ноутбук до 350 тыс. тенге")["price_max"] == 350000
    assert parse("500 мың теңгеге дейін жеңіл ноутбук")["price_max"] == 500000
    assert parse("500 теңгеге дейін ноутбук")["price_max"] == 500
    assert parse("ноутбук до 0 ₸")["price_max"] == 0


def test_converse_falls_back_on_api_failure(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    def unavailable(*args, **kwargs):
        raise RuntimeError("Gemini timeout")
    monkeypatch.setattr(ai_engine, "_call_llm", unavailable)
    result = ai_engine.converse("Какой ноутбук до 300000 посоветуешь?")
    assert len(result["ranking"]) == 1
    assert result["parsed"]["source"] == "rules"
    assert "Gemini timeout" == result["parsed"]["error"]
    with pytest.raises(RuntimeError):
        ai_engine.converse("5+5")


def test_report_contains_applied_weights_and_real_camera_data(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    import csv
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = ai_engine.recommend("Смартфон с хорошей камерой до 400000")
    assert result["candidate_count"] == 7
    assert result["weights"]["camera"] == pytest.approx(5 / 6)
    assert "200 / 64 Мп" in result["explanation"]
    assert "лучшая камера" not in result["explanation"]
    options = {k: result[k] for k in ("explanation", "weights", "method", "candidate_count")}
    path = reports.export_xlsx(result["ranking"], out_dir=tmp_path, **options)
    workbook = load_workbook(path)
    rows = list(workbook["Сравнение"].values)
    assert "Камера, Мп" in rows[0] and "Экран, дюйм." in rows[0]
    assert rows[1][rows[0].index("Камера, Мп")] == 200
    assert ("Разрешение камеры", "83.33%") in list(workbook["Объяснение"].values)
    csv_path = reports.export_csv(result["ranking"], out_dir=tmp_path, **options)
    with open(csv_path, encoding="utf-8-sig", newline="") as file:
        csv_rows = list(csv.reader(file, delimiter=";"))
    assert ["Разрешение камеры", "83.33%"] in csv_rows


def test_identical_candidates_and_invalid_weights():
    first, second = _mk(100, 10, 8), _mk(100, 10, 8)
    ranking = compare.rank_devices([first, second], {"price": 1}, "topsis")
    assert [row["score"] for row in ranking] == [0.5, 0.5]
    assert "одинаковую оценку" in compare.explain_ranking(ranking, {"price": 1})
    with pytest.raises(ValidationError):
        compare.rank_devices([first, second], {"price": float("nan")})


def test_single_result_excel_score_empty(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = ai_engine.recommend("Ноутбук до 300000")
    path = reports.export_xlsx(result["ranking"], out_dir=tmp_path, weights=result["weights"],
                               method=result["method"], candidate_count=result["candidate_count"])
    workbook = load_workbook(path)
    assert workbook["Сравнение"].cell(2, 14).value is None
    assert any("Подбор по фильтрам" in str(row) for row in workbook["Объяснение"].values)
