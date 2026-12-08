"""Проверка ИИ-подключения: python check_ai.py  (читает .env, делает один тестовый запрос)."""
from core.config import load_env
load_env()
from core import ai_engine as ai

name = ai.provider_name()
if not name:
    print("Ключ не найден. Откройте файл .env и впишите GEMINI_API_KEY=... (см. docs/GEMINI_SETUP.md)")
    raise SystemExit(1)
print(f"Провайдер: {name}")
try:
    out = ai._call_llm("Отвечай одним словом.", "Скажи: работает", max_tokens=50)
    print("Ответ ИИ:", out.strip()[:100])
    if name == "Gemini": print("Модель:", ai._WORKING_GEMINI)
    p = ai.parse_query("ноутбук для программирования до 500 000 тенге, лёгкий")
    print("Разбор запроса:", p["type"], p["price_max"], p["weights"], "| режим:", p["source"])
    print("\nГОТОВО: ИИ подключён.")
except Exception as e:
    print("\nОШИБКА:", ai.LAST_ERROR or e)
    print("Подсказки: 401/403 или «API key not valid» — неверный ключ; 429 — лимит бесплатного тарифа, подождите минуту;"
          " ошибка сети — нет интернета или доступ к Google заблокирован.")
    raise SystemExit(1)
