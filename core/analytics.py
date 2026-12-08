from .database import connect

def type_stats(device_type) -> dict:
    with connect() as c:
        r = c.execute("SELECT COUNT(*) n, AVG(price) avg_price, MIN(price) min_price, MAX(price) max_price,"
                      " AVG(rating) avg_rating FROM devices WHERE type=?", (device_type,)).fetchone()
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in dict(r).items()}

def price_performance(devices) -> list:
    """Баллов производительности на 10 000 ₸ (больше — выгоднее)."""
    res = [{"id": d["id"], "name": f"{d['brand']} {d['model']}",
            "value": round(d["cpu_score"] / d["price"] * 10000, 3)}
           for d in devices if d.get("cpu_score") and d.get("price")]
    return sorted(res, key=lambda x: x["value"], reverse=True)

def chart_data(ranking) -> dict:
    """Данные для столбчатой диаграммы (интерфейс рисует виджетом Canvas)."""
    return {"labels": [f"{r['device']['brand']} {r['device']['model']}" for r in ranking],
            "scores": [r["score"] for r in ranking],
            "prices": [r["device"]["price"] for r in ranking]}

def summary(ranking) -> dict:
    prices = [r["device"]["price"] for r in ranking]
    return {"count": len(prices), "avg_price": round(sum(prices) / len(prices), 2),
            "min_price": min(prices), "max_price": max(prices),
            "best_score": ranking[0]["score"], "worst_score": ranking[-1]["score"]}
