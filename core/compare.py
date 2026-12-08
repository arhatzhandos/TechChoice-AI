"""Методы принятия решений: взвешенная сумма (WSM) и TOPSIS."""
import json
from math import isfinite, sqrt
from .database import connect, CRITERIA
from .devices import get_devices
from .exceptions import ValidationError
from . import history

DIRECTION = {"price": "min", "cpu_score": "max", "ram": "max", "storage": "max",
             "display": "max", "battery": "max", "camera": "max", "weight": "min", "rating": "max"}

def effective_weights(devices, weights):
    """Нормализованные веса критериев, доступных у всех сравниваемых устройств."""
    if len(devices) < 2:
        raise ValidationError("Для сравнения нужно минимум 2 устройства")
    if len({d["type"] for d in devices}) > 1:
        raise ValidationError("Сравнивать можно только устройства одного типа")
    used = {}
    for k, w in weights.items():
        if k not in DIRECTION: raise ValidationError(f"Неизвестный критерий: {k}")
        if not isinstance(w, (int, float)) or not isfinite(w) or w < 0:
            raise ValidationError("Вес должен быть конечным неотрицательным числом")
        if w > 0 and all(isinstance(d.get(k), (int, float)) and isfinite(d[k]) for d in devices):
            used[k] = w
    total = sum(used.values())
    if total <= 0:
        raise ValidationError("Нет применимых критериев с ненулевым весом")
    return {k: w / total for k, w in used.items()}

def normalize_minmax(values, direction):
    lo, hi = min(values), max(values)
    if hi == lo: return [1.0] * len(values)
    return [(v - lo) / (hi - lo) if direction == "max" else (hi - v) / (hi - lo) for v in values]

def wsm_scores(devices, weights) -> list:
    """S_i = sum_j w_j * x_ij_norm"""
    w = effective_weights(devices, weights)
    scores = [0.0] * len(devices)
    for k, wk in w.items():
        for i, n in enumerate(normalize_minmax([d[k] for d in devices], DIRECTION[k])):
            scores[i] += wk * n
    return scores

def topsis_scores(devices, weights) -> list:
    """C_i = d-_i / (d+_i + d-_i)"""
    w = effective_weights(devices, weights)
    cols = {}
    for k, wk in w.items():
        vals = [float(d[k]) for d in devices]
        norm = sqrt(sum(v * v for v in vals)) or 1.0
        cols[k] = [wk * v / norm for v in vals]
    best, worst = {}, {}
    for k, col in cols.items():
        best[k], worst[k] = (max(col), min(col)) if DIRECTION[k] == "max" else (min(col), max(col))
    out = []
    for i in range(len(devices)):
        dp = sqrt(sum((cols[k][i] - best[k]) ** 2 for k in cols))
        dm = sqrt(sum((cols[k][i] - worst[k]) ** 2 for k in cols))
        out.append(dm / (dp + dm) if (dp + dm) else 0.5)
    return out

METHODS = {"wsm": wsm_scores, "topsis": topsis_scores}

def rank_candidates(devices, weights, method="topsis") -> list:
    """Ранжирование снимка данных каталога."""
    if method not in METHODS: raise ValidationError("Метод: wsm или topsis")
    scores = METHODS[method](devices, weights)
    order = sorted(zip(scores, devices), key=lambda t: t[0], reverse=True)
    return [{"rank": i + 1, "score": round(s, 4), "device": d} for i, (s, d) in enumerate(order)]

def rank_devices(device_ids, weights, method="topsis") -> list:
    """Возвращает список [{rank, score, device}] от лучшего к худшему."""
    return rank_candidates(get_devices(list(dict.fromkeys(device_ids))), weights, method)


def explain_ranking(ranking, weights, method="topsis"):
    """Пояснение из фактических характеристик и применённых весов."""
    labels = {name: label.lower() for name, label, _ in CRITERIA}
    labels["camera"] = "разрешение камеры"
    labels["cpu_score"] = "условный балл производительности"
    best = ranking[0]
    device = best["device"]
    name = f"{device['brand']} {device['model']}"
    price = f"{device['price']:,.0f}".replace(",", " ")
    if len(ranking) == 1:
        return f"Подходит одна модель: {name} за {price} ₸. Рейтинг TOPSIS не рассчитывался."

    second = ranking[1]
    other = second["device"]
    other_name = f"{other['brand']} {other['model']}"
    equal = best["score"] == second["score"]
    intro = (
        f"{name} и {other_name} имеют одинаковую оценку с точностью до 4 знаков ({best['score']:.4f})."
        if equal else
        f"Первое место по {method.upper()}: {name} ({price} ₸, оценка {best['score']:.4f}). "
        f"Следующий вариант — {other_name} ({second['score']:.4f})."
    )
    ordered = sorted(weights.items(), key=lambda item: item[1], reverse=True)
    priorities = ", ".join(f"{labels[k]} — {weight:.1%}" for k, weight in ordered)
    units = {
        "price": "₸", "cpu_score": "баллов", "ram": "ГБ", "storage": "ГБ",
        "display": "дюйм.", "battery": "Вт·ч" if device["type"] == "laptop" else "мА·ч",
        "camera": "Мп", "weight": "кг", "rating": "из 5",
    }
    advantages, disadvantages, matches = [], [], []
    for key, _ in ordered:
        a, b = device[key], other[key]
        first_value = f"{a:,.4f}".rstrip("0").rstrip(".").replace(",", " ")
        second_value = f"{b:,.4f}".rstrip("0").rstrip(".").replace(",", " ")
        detail = f"{labels[key]}: {first_value} / {second_value} {units[key]}"
        if a == b:
            matches.append(detail)
        elif (a > b) == (DIRECTION[key] == "max"):
            advantages.append(detail)
        else:
            disadvantages.append(detail)
    parts = [intro, "", f"Применённые веса: {priorities}.", "",
             f"Сравнение с {other_name} (первая и вторая модель):"]
    if "price" not in weights:
        other_price = f"{other['price']:,.0f}".replace(",", " ")
        parts.append(f"Цена: {price} / {other_price} ₸ (веса цены в этом сравнении нет).")
    if advantages:
        parts.append("Преимущества первой модели")
        parts.extend("• " + item for item in advantages)
    if disadvantages:
        parts.append("Уступает второй модели")
        parts.extend("• " + item for item in disadvantages)
    if matches:
        parts.append("Одинаковые характеристики")
        parts.extend("• " + item for item in matches)
    return "\n".join(parts)


def best_device(device_ids, weights, method="topsis"):
    return rank_devices(device_ids, weights, method)[0]

def compare_methods(device_ids, weights) -> dict:
    """Результаты обоих методов + совпадает ли победитель."""
    candidates = get_devices(list(dict.fromkeys(device_ids)))
    r = {m: rank_candidates(candidates, weights, m) for m in METHODS}
    r["same_winner"] = r["wsm"][0]["device"]["id"] == r["topsis"][0]["device"]["id"]
    return r

def save_comparison(user_id, ranking, weights, method="topsis") -> int:
    with connect() as c:
        cid = c.execute("INSERT INTO comparisons(user_id,method,weights_json,result_json) VALUES(?,?,?,?)",
                        (user_id, method, json.dumps(weights), json.dumps(ranking, default=str, ensure_ascii=False))).lastrowid
        c.executemany("INSERT INTO comparison_items(comparison_id,device_id,score) VALUES(?,?,?)",
                      [(cid, r["device"]["id"], r["score"]) for r in ranking])
    history.add_entry(user_id, "compare", f"{method}: {[r['device']['model'] for r in ranking]}",
                      f"Лучший: {ranking[0]['device']['brand']} {ranking[0]['device']['model']}")
    return cid
