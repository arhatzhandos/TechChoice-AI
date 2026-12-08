from core.config import load_env
load_env()
"""Демонстрация бэкенда TechChoice AI (консоль). Фронтенд вызывает те же функции из core/."""
from core import auth, ai_engine, compare, reports, history
from core.database import init_db
from core.exceptions import TechChoiceError

def demo():
    init_db()
    try:
        auth.register("Демо Пользователь", "demo@example.com", "Demo12345", "Demo12345")
    except TechChoiceError as e:
        print("Регистрация:", e)
    user = auth.login("demo@example.com", "Demo12345")
    print("Вошёл:", user["full_name"])
    q = "Нужен ноутбук для программирования до 500 000 ₸, лёгкий"
    res = ai_engine.recommend(q, user_id=user["id"])
    print("\nЗапрос:", q)
    print("Разбор:", res["parsed"])
    for r in res["ranking"]:
        d = r["device"]; print(f"{r['rank']}. {d['brand']} {d['model']:<20} {d['price']:>9,.0f} ₸  score={r['score']}")
    print("\n", res["explanation"])
    ids = [r["device"]["id"] for r in res["ranking"]]
    if len(ids) >= 2:
        cm = compare.compare_methods(ids, res["parsed"]["weights"])
        print("\nWSM и TOPSIS выбрали одного победителя:", cm["same_winner"])
        compare.save_comparison(user["id"], res["ranking"], res["parsed"]["weights"])
    if ids:
        print("Отчёт:", reports.export_report(res["ranking"], explanation=res["explanation"],
             method=res["method"], weights=res["weights"], candidate_count=res["candidate_count"]))
    print("История:", len(history.get_history(user["id"])), "записей")
    auth.logout()

if __name__ == "__main__":
    demo()
