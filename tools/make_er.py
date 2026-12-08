"""Рисует ER-диаграмму базы данных (PIL) -> docs/er_diagram.png"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
F = lambda s, b=False: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if b else ""), s)
T = {  # name: (x, y, fields)
 "users": (40, 40, ["id (PK)", "full_name", "email (UNIQUE)", "password_hash", "salt", "created_at"]),
 "reset_codes": (40, 330, ["id (PK)", "user_id (FK)", "code_hash", "expires_at", "used"]),
 "history": (420, 40, ["id (PK)", "user_id (FK)", "action", "query", "result", "created_at"]),
 "comparisons": (420, 330, ["id (PK)", "user_id (FK)", "method", "weights_json", "result_json", "created_at"]),
 "comparison_items": (800, 330, ["comparison_id (PK, FK)", "device_id (PK, FK)", "score"]),
 "devices": (800, 20, ["id (PK)", "type (laptop/phone)", "brand, model", "price", "cpu_score, ram, storage", "display, battery, camera", "weight, has_ai, rating"]),
 "criteria": (1180, 330, ["id (PK)", "name (UNIQUE)", "label", "direction (max/min)"]),
}
W, H, RH = 1500, 620, 26
img = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(img)
box = {}
for n, (x, y, fs) in T.items():
    w = 300; h = 36 + RH * len(fs); box[n] = (x, y, w, h)
    d.rectangle([x, y, x + w, y + h], fill="#f7f8fd", outline="#3b5bdb", width=2)
    d.rectangle([x, y, x + w, y + 34], fill="#3b5bdb"); d.text((x + 12, y + 7), n, font=F(15, True), fill="white")
    for i, f in enumerate(fs): d.text((x + 12, y + 42 + i * RH), f, font=F(13), fill="#1f2937")
def mid(n, side):
    x, y, w, h = box[n]
    return {"l": (x, y + h // 2), "r": (x + w, y + h // 2), "t": (x + w // 2, y), "b": (x + w // 2, y + h)}[side]
def rel(a, sa, b, sb, label):
    p, q = mid(a, sa), mid(b, sb); d.line([p, q], fill="#6b7280", width=2)
    d.text(((p[0] + q[0]) // 2 - 8, (p[1] + q[1]) // 2 - 16), label, font=F(12, True), fill="#d64545")
rel("users", "b", "reset_codes", "t", "1 : N"); rel("users", "r", "history", "l", "1 : N")
rel("users", "b", "comparisons", "l", "1 : N"); rel("comparisons", "r", "comparison_items", "l", "1 : N")
rel("devices", "b", "comparison_items", "t", "1 : N")
d.text((1180, 520), "criteria — справочник критериев\n(связь логическая: имена\nсовпадают с полями devices)", font=F(12), fill="#6b7280")
img.save(Path(__file__).resolve().parent.parent / "docs" / "er_diagram.png")
