"""Рисует макеты (wireframe) ключевых окон в docs/mockup/. Это исходник для переноса в Figma/Canva."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
OUT = Path(__file__).resolve().parent.parent / "docs" / "mockup"; OUT.mkdir(parents=True, exist_ok=True)
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f = lambda s, b=False: ImageFont.truetype(FB if b else F, s)
NAVY, BLUE, LINE, BG, TXT, MUTE = "#1b2540", "#3b5bdb", "#c5cbd8", "#f3f4fa", "#1b2540", "#6b7280"

def canvas(): im = Image.new("RGB", (1180, 720), BG); return im, ImageDraw.Draw(im)
def box(d, xy, fill="white", out=LINE): d.rounded_rectangle(xy, 6, fill=fill, outline=out)
def text(d, xy, s, size=14, b=False, c=TXT): d.text(xy, s, font=f(size, b), fill=c)
def btn(d, x, y, w, s, primary=True):
    box(d, (x, y, x + w, y + 36), BLUE if primary else "#e6e9f5", BLUE if primary else LINE)
    text(d, (x + 14, y + 9), s, 13, False, "white" if primary else TXT)
def field(d, x, y, w, label, val=""):
    text(d, (x, y), label, 11, False, MUTE); box(d, (x, y + 18, x + w, y + 50)); text(d, (x + 10, y + 27), val, 12)
def note(d, xy, s):  # аннотация макета
    d.ellipse((xy[0], xy[1], xy[0] + 24, xy[1] + 24), fill="#e8590c"); text(d, (xy[0] + 8, xy[1] + 4), s, 12, True, "white")
def sidebar(d, active):
    d.rectangle((0, 0, 195, 720), fill=NAVY); text(d, (20, 24), "TechChoice AI", 18, True, "white")
    for i, n in enumerate(["Каталог устройств", "Сравнение", "ИИ-консультант", "Статистика", "История действий", "Отчёты и почта", "Мой профиль"]):
        y = 70 + i * 47; d.rectangle((10, y, 185, y + 38), fill="#2a3560" if i == active else NAVY, outline="#3a4672")
        text(d, (22, y + 10), n, 13, False, "white")
    d.rectangle((10, 660, 185, 698), outline="#e03131"); text(d, (22, 670), "Выйти из аккаунта", 13, False, "#ff8787")
def head(d, title):
    d.rectangle((195, 0, 1180, 56), fill="white"); text(d, (215, 16), "☰", 18); text(d, (260, 16), title, 17, True)
    text(d, (900, 20), "Имя Фамилия · mail@example.kz", 11, False, MUTE)

# 1. вход
im, d = canvas(); box(d, (360, 110, 820, 610)); text(d, (400, 140), "Вход в приложение", 22, True)
text(d, (400, 178), "Войдите, чтобы подобрать устройство", 12, False, MUTE)
field(d, 400, 220, 380, "Электронная почта"); field(d, 400, 300, 380, "Пароль", "••••••••"); text(d, (400, 375), "Сообщение об ошибке (красным)", 11, False, "#e03131")
btn(d, 400, 410, 380, "Войти"); text(d, (400, 480), "Создать аккаунт", 12, False, BLUE); text(d, (680, 480), "Забыли пароль?", 12, False, BLUE)
note(d, (330, 300), "1"); note(d, (330, 410), "2"); note(d, (830, 480), "3"); im.save(OUT / "m1_login.png")
# 2. регистрация
im, d = canvas(); box(d, (360, 70, 820, 650)); text(d, (400, 100), "Регистрация", 22, True)
for i, (l, v) in enumerate([("Аты-жөні / Имя и фамилия", ""), ("Электронная почта", ""), ("Пароль", "••••••••"), ("Повторите пароль", "••••••••")]): field(d, 400, 150 + i * 80, 380, l, v)
text(d, (400, 478), "☐ Показать пароль", 12); btn(d, 400, 520, 380, "Зарегистрироваться"); text(d, (400, 580), "← Уже есть аккаунт? Войти", 12, False, BLUE)
note(d, (330, 150), "1"); note(d, (330, 310), "2"); note(d, (330, 520), "3"); im.save(OUT / "m2_register.png")
# 3. каталог
im, d = canvas(); sidebar(d, 0); head(d, "Каталог устройств"); box(d, (215, 75, 1160, 190))
for i, l in enumerate(["Поиск", "Тип", "Цена от", "Цена до", "Бренд", "Сортировка"]): field(d, 230 + i * 150, 85, 130, l)
btn(d, 230, 148, 110, "Найти"); btn(d, 350, 148, 110, "Сбросить", False)
box(d, (215, 205, 1160, 560))
for i, h in enumerate(["Бренд", "Модель", "Цена", "Баллы", "ОЗУ", "Батарея", "Рейтинг"]): text(d, (230 + i * 130, 215), h, 12, True)
for r in range(7):
    y = 250 + r * 38; d.line((225, y - 6, 1150, y - 6), fill=LINE)
    for i in range(7): d.rounded_rectangle((230 + i * 130, y + 4, 330 + i * 130, y + 16), 3, fill="#dde1ec")
btn(d, 215, 580, 220, "Добавить в сравнение"); btn(d, 450, 580, 130, "Добавить", False); btn(d, 595, 580, 130, "Изменить", False); btn(d, 740, 580, 130, "Удалить", False)
note(d, (1130, 90), "1"); note(d, (1130, 215), "2"); note(d, (880, 584), "3"); im.save(OUT / "m3_catalog.png")
# 4. сравнение
im, d = canvas(); sidebar(d, 1); head(d, "Сравнение"); box(d, (215, 75, 700, 400)); text(d, (230, 85), "Важность критериев (0–10)", 13, True)
for i, c in enumerate(["Цена", "Производительность", "ОЗУ", "Батарея", "Вес", "Рейтинг"]):
    y = 120 + i * 45; text(d, (230, y), c, 12); d.line((420, y + 9, 680, y + 9), fill=LINE, width=3); d.ellipse((500, y + 2, 516, y + 18), fill=BLUE)
btn(d, 230, 355, 120, "Сравнить"); text(d, (380, 363), "Метод: TOPSIS ▾", 12)
box(d, (720, 75, 1160, 400), "#eef3ff", BLUE); text(d, (735, 85), "Лучший вариант", 12, False, MUTE); text(d, (735, 110), "Бренд Модель", 18, True)
text(d, (735, 145), "Оценка: 0.00 · WSM и TOPSIS совпали", 12)
box(d, (215, 415, 1160, 690)); 
for i, t in enumerate(["Рейтинг", "Критерии", "График"]): text(d, (235 + i * 110, 425), t, 13, i == 0)
for i, h in enumerate([160, 120, 90, 60]): d.rectangle((250, 470 + i * 50, 250 + h * 3, 500 + i * 50), fill=BLUE if i == 0 else "#a5b4fc")
note(d, (680, 85), "1"); note(d, (1130, 85), "2"); note(d, (1130, 425), "3"); im.save(OUT / "m4_compare.png")
# 5. ИИ
im, d = canvas(); sidebar(d, 2); head(d, "ИИ-консультант"); box(d, (215, 75, 1160, 220))
text(d, (230, 85), "Опишите, что вам нужно — ИИ подберёт и объяснит выбор", 13, True); box(d, (230, 112, 1145, 170)); text(d, (240, 122), "Нужен ноутбук для программирования до 500 000 ₸", 12, False, MUTE)
btn(d, 230, 178, 110, "Подобрать"); [btn(d, 700 + i * 150, 178, 140, t, False) for i, t in enumerate(["Ноутбук для кода", "Смартфон с камерой", "Ноутбук для учёбы"])]
text(d, (215, 232), "Распознано: тип, бюджет, приоритеты · Режим: Claude API / правила", 11, False, MUTE)
box(d, (215, 260, 1160, 470)); [text(d, (230 + i * 150, 270), h, 12, True) for i, h in enumerate(["Место", "Устройство", "Цена", "Оценка", "ИИ-функции"])]
text(d, (215, 485), "Объяснение ИИ и ограничения", 13, True); box(d, (215, 512, 1160, 620)); text(d, (230, 525), "Лучший вариант… Сильные стороны… Ограничения: данные учебные…", 12, False, MUTE)
btn(d, 215, 640, 260, "Добавить результаты в сравнение", False); btn(d, 490, 640, 190, "Отчёт и отправка →", False)
note(d, (1130, 85), "1"); note(d, (1130, 265), "2"); note(d, (1130, 515), "3"); im.save(OUT / "m5_ai.png")
# 6. отчёты и почта
im, d = canvas(); sidebar(d, 5); head(d, "Отчёты и почта"); box(d, (215, 75, 1160, 210)); text(d, (235, 90), "Результат для отчёта", 14, True)
text(d, (235, 120), "Название результата: N устройств, лучший — …", 12, False, MUTE); text(d, (235, 158), "Формат: xlsx ▾", 12); btn(d, 380, 150, 150, "Сохранить как…"); btn(d, 545, 150, 160, "Просмотр отчёта", False)
box(d, (215, 230, 1160, 400)); text(d, (235, 245), "Отправить отчёт на электронную почту", 14, True); field(d, 235, 280, 400, "Адрес получателя"); btn(d, 235, 345, 170, "Отправить отчёт")
text(d, (430, 353), "Сообщение об успешной отправке / ошибке", 11, False, "#2b8a3e"); note(d, (1130, 150), "1"); note(d, (1130, 245), "2"); im.save(OUT / "m6_reports.png")
print("ok")
